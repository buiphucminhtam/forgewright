#!/usr/bin/env python3
"""Single-process execution-policy gate for Antigravity PreToolUse and Gemini BeforeTool.

Replaces multi-subprocess bash/python chains with one bounded Python invocation
while preserving strict fail-closed semantics, workspace-first policy precedence,
structural destructive-command detection, and best-effort telemetry logging.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import posixpath
import re
import shlex
import sys
from pathlib import Path

MAX_PAYLOAD_BYTES = 1048576
_MAX_WRAPPER_DEPTH = 5

_SCALAR_RE = re.compile(
    r'^(mode|require_verify|max_escalations|refresh_interval_ticks):[ \t]*([^\s#"]+)(?:[ \t]*#.*)?$'
)
_ITEM_RE = re.compile(r'^[ \t]*-[ \t]"([^"]+)"[ \t]*$')
_DENY_HEADER_RE = re.compile(r"^deny_patterns:[ \t]*$")
_BUILTIN_TRIGGER_RE = re.compile(
    r"(^|[^a-zA-Z0-9_])"
    r"(rm|git|chmod|sh|bash|zsh|dash|ksh|ash|mksh|eval|env|command|nohup|timeout|xargs|sudo|doas|curl|wget)"
    r"([^a-zA-Z0-9_]|$)",
    re.IGNORECASE,
)
_ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=.*$")
_WINDOWS_DRIVE_TOKEN_RE = re.compile(
    r'(?<!\\)(?<![A-Za-z0-9_])([A-Za-z]:\\[^\s"\';&|]+)'
)
_OCTAL_CHMOD_777_RE = re.compile(r"^0*[0-7]?777$")
_SYMBOLIC_CHMOD_CLAUSE_RE = re.compile(r"^([ugoa]*)([+=-])([rwxXstugo]*)$")

_SHELL_EXEC_TOOLS = frozenset(
    {
        "run_command",
        "Bash",
        "execute_command",
        "shell",
        "run_terminal_cmd",
        "terminal",
        "run_shell_command",
    }
)
_FILE_MUTATION_TOOLS = frozenset(
    {
        "write_file",
        "edit_file",
        "Write",
        "Edit",
        "MultiEdit",
        "NotebookEdit",
        "create_file",
        "write_to_file",
        "replace_file_content",
        "multi_replace_file_content",
    }
)
# Deliberate false-positive trade-off: file-mutation tools and read-only / MCP / coordination
# tools (`_FILE_MUTATION_TOOLS`, `_NON_EXEC_EXACT_TOOLS`, `_NON_EXEC_TOOL_PREFIXES`) do not
# execute shell commands, so they skip shell `deny_patterns` and shlex parsing (which previously
# false-positived on prose/docs mentioning dangerous commands). Policy validation still runs
# fail-closed for all tools, and `_FILE_MUTATION_TOOLS` always enforce `.forgewright/execution-policy.yaml`
# immutability (including symlink/relative-path resolution) regardless of policy mode.
_NON_EXEC_EXACT_TOOLS = frozenset(
    {
        "post_message",
        "swarm",
        "read_board",
        "swarm_wait",
        "ask_question",
        "update_steps",
        "update_focus",
        "schedule",
        "send_message",
        "invoke_subagent",
        "read_file",
        "view_file",
        "Read",
        "search_web",
        "read_resource",
        "manage_task",
        "search_marketplace",
    }
)
_NON_EXEC_TOOL_PREFIXES = ("list_", "get_", "fw_")
_FILE_PATH_KEYS = frozenset(
    {
        "Path",
        "path",
        "file_path",
        "filePath",
        "TargetFile",
        "target_file",
        "filename",
        "Filename",
        "notebook_path",
        "destination",
    }
)
_SHELL_NAMES = frozenset({"sh", "bash", "zsh", "dash", "ksh", "ash", "mksh"})
_SHELL_SOURCE_NAMES = frozenset({"source", "."})
_HTTP_FETCH_NAMES = frozenset({"curl", "wget"})
_SAFE_TEXT_ARG_COMMANDS = frozenset(
    {
        "echo",
        "printf",
        "grep",
        "egrep",
        "fgrep",
        "rg",
        "ag",
        "awk",
        "sed",
        "cat",
        "head",
        "tail",
        "less",
        "more",
        "wc",
        "cut",
        "tr",
        "sort",
        "uniq",
        "diff",
        "ls",
        "stat",
        "file",
        "test",
        "[",
        "[[",
        "true",
        "false",
        ":",
        "python",
        "python3",
        "pytest",
        "ruff",
        "node",
        "npm",
        "npx",
        "pnpm",
        "yarn",
        "bun",
        "tsc",
        "vitest",
        "jest",
        "jq",
        "yq",
    }
)
_REDIR_BARE_RE = re.compile(r"^(?:[0-9]*|&)(?:>>?|>\||<>|<<?-?)$")
_REDIR_INLINE_RE = re.compile(r"^(?:[0-9]*|&)(?:>>?|>\||<>|<)(?:&?[0-9-]+|.+)$")
_FD_REDIR_PREFIX_RE = re.compile(r"^[0-9]*[<>]$")
_FD_REDIR_TARGET_RE = re.compile(r"^(?:[0-9]+-?|-)$")
_SHELL_KEYWORDS = frozenset(
    {
        "!",
        "{",
        "}",
        "if",
        "then",
        "elif",
        "else",
        "fi",
        "while",
        "until",
        "do",
        "done",
        "for",
        "in",
        "case",
        "esac",
        "select",
        "coproc",
        "time",
        "exec",
        "function",
    }
)

_POSIX_CLASSES = {
    "[:space:]": r"\s",
    "[:blank:]": " \t",
    "[:digit:]": "0-9",
    "[:alpha:]": "A-Za-z",
    "[:alnum:]": "A-Za-z0-9",
    "[:lower:]": "a-z",
    "[:upper:]": "A-Z",
    "[:xdigit:]": "0-9A-Fa-f",
}


def normalize_path(candidate: str) -> str:
    if os.name == "nt":
        match = re.match(r"^/([A-Za-z])(?:/(.*))?$", candidate)
        if match:
            drive = match.group(1).upper()
            rest = match.group(2) or ""
            return f"{drive}:/{rest}"
    return candidate


def _translate_posix_ere(pattern: str) -> str:
    translated = pattern
    for posix_cls, py_cls in _POSIX_CLASSES.items():
        if posix_cls in translated:
            translated = translated.replace(posix_cls, py_cls)
    return translated


def _load_and_validate_policy(
    policy_path: Path,
) -> tuple[str, list[tuple[str, re.Pattern[str]]]]:
    if not policy_path.is_file():
        raise ValueError("policy missing or not a regular file")
    raw = policy_path.read_bytes()
    if not raw:
        raise ValueError("policy empty")
    text = raw.decode("utf-8")

    scalars: dict[str, str] = {}
    counts = {
        "mode": 0,
        "require_verify": 0,
        "max_escalations": 0,
        "refresh_interval_ticks": 0,
        "deny_patterns": 0,
    }
    raw_patterns: list[str] = []

    for line in text.splitlines():
        line = line.rstrip("\r")
        if not line or line.lstrip(" \t").startswith("#"):
            continue
        scalar_m = _SCALAR_RE.match(line)
        if scalar_m:
            key, val = scalar_m.group(1), scalar_m.group(2)
            counts[key] += 1
            scalars[key] = val
            continue
        if _DENY_HEADER_RE.match(line):
            counts["deny_patterns"] += 1
            continue
        item_m = _ITEM_RE.match(line)
        if item_m:
            raw_patterns.append(item_m.group(1))
            continue
        raise ValueError("malformed policy line")

    if any(count != 1 for count in counts.values()):
        raise ValueError("missing or duplicate policy keys")
    if not raw_patterns:
        raise ValueError("deny_patterns must not be empty")

    mode = scalars["mode"]
    if mode not in {"strict", "permissive", "audit"}:
        raise ValueError("invalid mode")
    if scalars["require_verify"] not in {"true", "false"}:
        raise ValueError("invalid require_verify")
    if not re.fullmatch(r"[1-9][0-9]*", scalars["max_escalations"]):
        raise ValueError("invalid max_escalations")
    if not re.fullmatch(r"[1-9][0-9]*", scalars["refresh_interval_ticks"]):
        raise ValueError("invalid refresh_interval_ticks")

    compiled: list[tuple[str, re.Pattern[str]]] = []
    for raw_pat in raw_patterns:
        try:
            compiled.append(
                (raw_pat, re.compile(_translate_posix_ere(raw_pat), re.IGNORECASE))
            )
        except re.error as exc:
            raise ValueError("invalid deny pattern regex") from exc

    return mode, compiled


def _normalize_windows_drive_paths(text: str) -> str:
    """Normalize Windows drive-letter backslashes without corrupting POSIX escapes."""
    return _WINDOWS_DRIVE_TOKEN_RE.sub(
        lambda match: match.group(1).replace("\\", "/"), text
    )


def _base_cmd(token: str) -> str:
    name = token.replace("\\", "/").rsplit("/", 1)[-1].lower()
    for ext in (".exe", ".cmd", ".bat"):
        if name.endswith(ext):
            return name[: -len(ext)]
    return name


def _is_dangerous_chmod_mode(mode: str) -> bool:
    if _OCTAL_CHMOD_777_RE.fullmatch(mode):
        return True
    if not mode or mode[0].isdigit():
        return False
    grants: dict[str, set[str]] = {"u": set(), "g": set(), "o": set()}
    for clause in mode.split(","):
        match = _SYMBOLIC_CHMOD_CLAUSE_RE.fullmatch(clause)
        if not match:
            return False
        who, op, perms = match.groups()
        targets = ("u", "g", "o") if (not who or "a" in who) else tuple(who)
        perm_set = set(perms)
        for target in targets:
            if target not in grants:
                continue
            if op == "=":
                grants[target] = set(perm_set)
            elif op == "+":
                grants[target].update(perm_set)
            elif op == "-":
                grants[target].difference_update(perm_set)
    return all({"r", "w", "x"} <= grants[target] for target in ("u", "g", "o"))


def _extract_command_substitutions(text: str) -> list[str]:
    """Extract shell command/process substitutions outside single-quoted strings."""
    extracted: list[str] = []
    i = 0
    n = len(text)
    in_single = False
    in_double = False
    while i < n:
        ch = text[i]
        if ch == "\\" and not in_single and i + 1 < n:
            i += 2
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
            i += 1
            continue
        if ch == '"' and not in_single:
            in_double = not in_double
            i += 1
            continue
        if not in_single:
            if ch in ("$", "<", ">") and i + 1 < n and text[i + 1] == "(":
                # Skip arithmetic expansion $((...))
                if ch == "$" and i + 2 < n and text[i + 2] == "(":
                    i += 3
                    continue
                depth = 1
                j = i + 2
                inner_single = False
                inner_double = False
                while j < n and depth > 0:
                    c = text[j]
                    if c == "\\" and not inner_single and j + 1 < n:
                        j += 2
                        continue
                    if c == "'" and not inner_double:
                        inner_single = not inner_single
                    elif c == '"' and not inner_single:
                        inner_double = not inner_double
                    elif not inner_single and not inner_double:
                        if c == "(":
                            depth += 1
                        elif c == ")":
                            depth -= 1
                    j += 1
                if depth == 0:
                    inner = text[i + 2 : j - 1].strip()
                    if inner:
                        extracted.append(inner)
                    i = j
                    continue
            if ch == "`":
                j = i + 1
                while j < n:
                    if text[j] == "\\" and j + 1 < n:
                        j += 2
                        continue
                    if text[j] == "`":
                        break
                    j += 1
                if j < n and text[j] == "`":
                    inner = text[i + 1 : j].strip()
                    if inner:
                        extracted.append(inner)
                    i = j + 1
                    continue
        i += 1
    return extracted


def _decode_ansi_c_escape(body: str) -> str:
    """Decode bash $'...' ANSI-C escape sequences into raw text."""
    out: list[str] = []
    i = 0
    n = len(body)
    simple = {
        "a": "\a",
        "b": "\b",
        "e": "\x1b",
        "E": "\x1b",
        "f": "\f",
        "n": "\n",
        "r": "\r",
        "t": "\t",
        "v": "\v",
        "\\": "\\",
        "'": "'",
        '"': '"',
        "?": "?",
    }
    while i < n:
        ch = body[i]
        if ch != "\\" or i + 1 >= n:
            out.append(ch)
            i += 1
            continue
        nxt = body[i + 1]
        if nxt in simple:
            out.append(simple[nxt])
            i += 2
            continue
        if nxt == "x":
            m = re.match(r"[0-9A-Fa-f]{1,2}", body[i + 2 :])
            if m:
                out.append(chr(int(m.group(0), 16)))
                i += 2 + len(m.group(0))
                continue
        if nxt in {"u", "U"}:
            width = 4 if nxt == "u" else 8
            m = re.match(rf"[0-9A-Fa-f]{{1,{width}}}", body[i + 2 :])
            if m:
                cp = int(m.group(0), 16)
                if 0 <= cp <= 0x10FFFF:
                    out.append(chr(cp))
                    i += 2 + len(m.group(0))
                    continue
        if "0" <= nxt <= "7":
            m = re.match(r"[0-7]{1,3}", body[i + 1 :])
            if m:
                out.append(chr(int(m.group(0), 8) & 0xFF))
                i += 1 + len(m.group(0))
                continue
        if nxt == "c" and i + 2 < n:
            out.append(chr(ord(body[i + 2].upper()) & 0x1F))
            i += 3
            continue
        out.append("\\")
        out.append(nxt)
        i += 2
    return "".join(out)


def _normalize_ansi_c_quotes(text: str) -> str:
    """Convert bash $'...' and $"..." quoting outside quotes into standard POSIX quotes."""
    out: list[str] = []
    i = 0
    n = len(text)
    in_single = False
    in_double = False
    while i < n:
        ch = text[i]
        if ch == "\\" and not in_single and i + 1 < n:
            out.append(text[i : i + 2])
            i += 2
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
            out.append(ch)
            i += 1
            continue
        if ch == '"' and not in_single:
            in_double = not in_double
            out.append(ch)
            i += 1
            continue
        if not in_single and not in_double and ch == "$" and i + 1 < n:
            if text[i + 1] == "'":
                j = i + 2
                while j < n:
                    if text[j] == "\\" and j + 1 < n:
                        j += 2
                        continue
                    if text[j] == "'":
                        break
                    j += 1
                if j < n and text[j] == "'":
                    decoded = _decode_ansi_c_escape(text[i + 2 : j])
                    out.append("'" + decoded.replace("'", "'\"'\"'") + "'")
                    i = j + 1
                    continue
            elif text[i + 1] == '"':
                i += 1
                continue
        out.append(ch)
        i += 1
    return "".join(out)


def _tokenize_shell(command_text: str) -> list[str]:
    prepared = _normalize_ansi_c_quotes(_normalize_windows_drive_paths(command_text))
    lexer = shlex.shlex(prepared, posix=True, punctuation_chars=";&|\n")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    return list(lexer)


def _split_pipelines(tokens: list[str]) -> list[list[list[str]]]:
    """Split shell tokens into command lists, each a sequence of pipeline stages."""
    merged: list[str] = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        # Preserve genuine fd-duplication redirects like `2>&1` or `>&-` without
        # ever swallowing a backgrounded command after a quoted word ending in `>`/`<`.
        if (
            _FD_REDIR_PREFIX_RE.fullmatch(tok)
            and i + 2 < len(tokens)
            and tokens[i + 1] == "&"
            and _FD_REDIR_TARGET_RE.fullmatch(tokens[i + 2])
        ):
            merged.append(f"{tok}&{tokens[i + 2]}")
            i += 3
            continue
        merged.append(tok)
        i += 1

    list_seps = {";", ";;", "&&", "||", "&", "\n"}
    pipe_seps = {"|", "|&"}
    pipelines: list[list[list[str]]] = []
    current_pipeline: list[list[str]] = []
    current_stage: list[str] = []

    for tok in merged:
        if tok in list_seps:
            if current_stage:
                current_pipeline.append(current_stage)
                current_stage = []
            if current_pipeline:
                pipelines.append(current_pipeline)
                current_pipeline = []
        elif tok in pipe_seps:
            if current_stage:
                current_pipeline.append(current_stage)
                current_stage = []
        else:
            current_stage.append(tok)

    if current_stage:
        current_pipeline.append(current_stage)
    if current_pipeline:
        pipelines.append(current_pipeline)
    return pipelines


def _strip_command_prefix(tokens: list[str]) -> list[str]:
    rest = list(tokens)
    while rest:
        tok = rest[0]
        # Strip attached leading grouping tokens like "{rm" or "(rm"
        if tok.startswith(("{", "(")) and len(tok) > 1:
            lead = tok[0]
            tail = tok[1:]
            rest[0] = tail
            if lead in {"{", "("}:
                continue
        # Leading shell redirections: `>/dev/null cmd`, `2> err cmd`, `<in cmd`
        if _REDIR_BARE_RE.match(tok):
            rest = rest[2:] if len(rest) >= 2 else []
            continue
        if _REDIR_INLINE_RE.match(tok):
            rest.pop(0)
            continue
        # `time [-p] [--] cmd`
        if tok == "time":
            rest.pop(0)
            while rest and rest[0] in {"-p", "--"}:
                flag = rest.pop(0)
                if flag == "--":
                    break
            continue
        # `exec [-cl] [-a name] [--] cmd`
        if tok == "exec":
            rest.pop(0)
            while rest:
                flag = rest[0]
                if flag == "--":
                    rest.pop(0)
                    break
                if flag == "-a" or (
                    flag.startswith("-")
                    and not flag.startswith("--")
                    and len(flag) > 2
                    and flag[-1] == "a"
                ):
                    rest = rest[2:] if len(rest) >= 2 else []
                    continue
                if flag.startswith("-") and not flag.startswith("--") and len(flag) > 1:
                    rest.pop(0)
                    continue
                break
            continue
        # `coproc [NAME] { cmd; }`
        if tok == "coproc":
            rest.pop(0)
            if (
                len(rest) >= 2
                and not rest[0].startswith(("-", "{", "("))
                and rest[1].startswith(("{", "("))
            ):
                rest.pop(0)
            continue
        # `case WORD in PATTERN) cmd`
        if tok == "case":
            rest.pop(0)
            if rest:
                rest.pop(0)  # WORD
            if rest and rest[0] == "in":
                rest.pop(0)
            continue
        if tok == "function" and len(rest) >= 2:
            rest = rest[2:]
            continue
        if tok in _SHELL_KEYWORDS or _ENV_ASSIGN_RE.match(tok):
            rest.pop(0)
            continue
        # Handle POSIX function headers: `f() { cmd; }`, `f(){ cmd; }`, `f(){rm`, or `f ( ) { cmd; }`
        fn_match = re.match(r"^[A-Za-z_][A-Za-z0-9_.-]*\(\)[\{\(]?(.*)$", tok)
        if fn_match:
            tail = fn_match.group(1)
            if tail:
                rest[0] = tail
            else:
                rest.pop(0)
            continue
        # Case clause pattern, with or without space after `)` (e.g. `x) rm ...` or `x)rm ...`)
        if (
            ")" in tok
            and not tok.startswith("(")
            and "()" not in tok
            and "/" not in tok.split(")", 1)[0]
        ):
            tail = tok.split(")", 1)[1]
            if tail:
                rest[0] = tail
            else:
                rest.pop(0)
            continue
        if len(rest) >= 2 and rest[1] == "()":
            rest = rest[2:]
            continue
        if len(rest) >= 3 and rest[1] == "(" and rest[2] == ")":
            rest = rest[3:]
            continue
        if tok in {"(", ")", "()"}:
            rest.pop(0)
            continue
        break
    return rest


def _unwrap_wrapper_tokens(
    cmd: str, args: list[str]
) -> tuple[list[str] | None, list[str]]:
    """Unwrap transparent command wrappers (env, command, nohup, sudo, timeout, xargs).

    Returns (unwrapped_tokens_or_None, extra_script_strings_to_recurse).
    """
    if cmd == "env":
        value_opts = {"-u", "-C", "-S", "--unset", "--chdir", "--split-string"}
        extra_scripts: list[str] = []
        j = 0
        while j < len(args):
            arg = args[j]
            if arg == "--":
                j += 1
                break
            if arg in {"-S", "--split-string"} and j + 1 < len(args):
                extra_scripts.append(args[j + 1])
                j += 2
                continue
            if arg.startswith("--split-string="):
                extra_scripts.append(arg.split("=", 1)[1])
                j += 1
                continue
            if arg in value_opts:
                j += 2
                continue
            if arg.startswith("-") or _ENV_ASSIGN_RE.match(arg):
                j += 1
                continue
            break
        return args[j:], extra_scripts

    if cmd == "command":
        j = 0
        query_only = False
        while j < len(args):
            arg = args[j]
            if arg == "--":
                j += 1
                break
            if arg.startswith("-") and len(arg) > 1:
                if "v" in arg[1:] or "V" in arg[1:]:
                    query_only = True
                j += 1
                continue
            break
        return ([] if query_only else args[j:]), []

    if cmd == "nohup":
        j = 1 if args[:1] == ["--"] else 0
        return args[j:], []

    if cmd in {"sudo", "doas"}:
        value_opts = {
            "-u",
            "-g",
            "-C",
            "-h",
            "-p",
            "-r",
            "-t",
            "-T",
            "-U",
            "-D",
            "-R",
            "--user",
            "--group",
            "--close-from",
            "--host",
            "--prompt",
            "--role",
            "--type",
            "--command-timeout",
            "--other-user",
            "--chdir",
            "--chroot",
        }
        value_chars = {"u", "g", "C", "h", "p", "r", "t", "T", "U", "D", "R"}
        j = 0
        while j < len(args):
            arg = args[j]
            if arg == "--":
                j += 1
                break
            if arg in value_opts:
                j += 2
                continue
            if (
                arg.startswith("-")
                and not arg.startswith("--")
                and len(arg) > 2
                and arg[-1] in value_chars
            ):
                # Bundled short options ending in a value-taking flag, e.g. `-Eu root`, `-iu root`
                j += 2
                continue
            if arg.startswith("-") or _ENV_ASSIGN_RE.match(arg):
                j += 1
                continue
            break
        return args[j:], []

    if cmd == "timeout":
        value_opts = {"-k", "-s", "--kill-after", "--signal"}
        j = 0
        while j < len(args):
            arg = args[j]
            if arg == "--":
                j += 1
                break
            if arg in value_opts:
                j += 2
                continue
            if arg.startswith("-"):
                j += 1
                continue
            break
        # Skip the duration positional argument
        if j < len(args):
            j += 1
        return args[j:], []

    if cmd == "xargs":
        value_opts = {
            "-I",
            "-L",
            "-n",
            "-P",
            "-s",
            "-E",
            "-d",
            "-a",
            "-J",
            "--replace",
            "--max-args",
            "--max-procs",
            "--max-lines",
            "--delimiter",
            "--arg-file",
            "--eof",
            "--max-chars",
        }
        j = 0
        while j < len(args):
            arg = args[j]
            if arg == "--":
                j += 1
                break
            if arg in value_opts:
                j += 2
                continue
            if arg.startswith("-"):
                j += 1
                continue
            break
        return args[j:], []

    if cmd == "nice":
        j = 0
        while j < len(args):
            arg = args[j]
            if arg == "--":
                j += 1
                break
            if arg in {"-n", "--adjustment"}:
                j += 2
                continue
            if arg.startswith("-"):
                j += 1
                continue
            break
        return args[j:], []

    if cmd == "setsid":
        j = 0
        while j < len(args):
            arg = args[j]
            if arg == "--":
                j += 1
                break
            if arg.startswith("-"):
                j += 1
                continue
            break
        return args[j:], []

    if cmd == "stdbuf":
        value_opts = {"-i", "-o", "-e", "--input", "--output", "--error"}
        j = 0
        while j < len(args):
            arg = args[j]
            if arg == "--":
                j += 1
                break
            if arg in value_opts:
                j += 2
                continue
            if arg.startswith("-"):
                j += 1
                continue
            break
        return args[j:], []

    if cmd == "ionice":
        value_opts = {"-c", "-n", "-p", "-P", "-u", "--class", "--classdata"}
        j = 0
        while j < len(args):
            arg = args[j]
            if arg == "--":
                j += 1
                break
            if arg in value_opts:
                j += 2
                continue
            if arg.startswith("-"):
                j += 1
                continue
            break
        return args[j:], []

    if cmd == "caffeinate":
        value_opts = {"-t", "-w"}
        j = 0
        while j < len(args):
            arg = args[j]
            if arg == "--":
                j += 1
                break
            if arg in value_opts:
                j += 2
                continue
            if arg.startswith("-"):
                j += 1
                continue
            break
        return args[j:], []

    if cmd == "flock":
        value_opts = {"-w", "-E", "--timeout", "--conflict-exit-code"}
        extra_scripts = []
        j = 0
        while j < len(args):
            arg = args[j]
            if arg == "--":
                j += 1
                break
            if arg in {"-c", "--command"} and j + 1 < len(args):
                extra_scripts.append(args[j + 1])
                j += 2
                continue
            if arg.startswith("--command="):
                extra_scripts.append(arg.split("=", 1)[1])
                j += 1
                continue
            if arg in value_opts:
                j += 2
                continue
            if arg.startswith("-"):
                j += 1
                continue
            break
        # Skip the lockfile positional argument when wrapping a command
        if j < len(args) and not extra_scripts:
            j += 1
            if j < len(args) and args[j] in {"-c", "--command"} and j + 1 < len(args):
                extra_scripts.append(args[j + 1])
                j += 2
            elif j < len(args) and args[j].startswith("--command="):
                extra_scripts.append(args[j].split("=", 1)[1])
                j += 1
            elif j < len(args) and args[j] == "--":
                j += 1
        return args[j:], extra_scripts

    if cmd == "busybox":
        j = 1 if args[:1] == ["--"] else 0
        return args[j:], []

    return None, []


def _stage_terminal_command(stage: list[str], _depth: int = 0) -> str:
    if _depth > _MAX_WRAPPER_DEPTH:
        return ""
    rest = _strip_command_prefix(stage)
    if not rest:
        return ""
    cmd = _base_cmd(rest[0])
    unwrapped, extra_scripts = _unwrap_wrapper_tokens(cmd, rest[1:])
    if unwrapped is not None:
        if unwrapped:
            res = _stage_terminal_command(unwrapped, _depth + 1)
            if res:
                return res
        for script in extra_scripts:
            try:
                for pipe in _split_pipelines(_tokenize_shell(script)):
                    for st in pipe:
                        res = _stage_terminal_command(st, _depth + 1)
                        if res in (
                            _SHELL_NAMES | _SHELL_SOURCE_NAMES | _HTTP_FETCH_NAMES
                        ):
                            return res
            except ValueError:
                return ""
        return ""
    if cmd not in _SAFE_TEXT_ARG_COMMANDS and _depth < _MAX_WRAPPER_DEPTH:
        for idx in range(1, len(rest)):
            candidate = _base_cmd(rest[idx])
            if candidate in (_SHELL_NAMES | _SHELL_SOURCE_NAMES):
                return candidate
    return cmd


def _inspect_stage(stage: list[str], *, _depth: int) -> str:
    if _depth > _MAX_WRAPPER_DEPTH:
        return ""
    rest = _strip_command_prefix(stage)
    if not rest:
        return ""
    command = _base_cmd(rest[0])
    segment = rest[1:]

    # Transparent command wrappers (env, command, nohup, sudo, doas, timeout, xargs, nice, setsid, stdbuf, ionice, caffeinate, flock)
    unwrapped, extra_scripts = _unwrap_wrapper_tokens(command, segment)
    if unwrapped is not None:
        for script in extra_scripts:
            hit = _builtin_deny(script, _depth=_depth + 1)
            if hit:
                return hit
        if unwrapped:
            return _inspect_stage(unwrapped, _depth=_depth + 1)
        return ""

    # find -exec / -execdir / -ok / -okdir inner command execution
    if command == "find":
        exec_flags = {"-exec", "-execdir", "-ok", "-okdir"}
        j = 0
        while j < len(segment):
            if segment[j] in exec_flags:
                j += 1
                inner_tokens: list[str] = []
                while j < len(segment) and segment[j] not in {"+", ";"}:
                    inner_tokens.append(segment[j])
                    j += 1
                if inner_tokens:
                    hit = _inspect_stage(inner_tokens, _depth=_depth + 1)
                    if hit:
                        return hit
            j += 1
        return ""

    # eval joins arguments into a shell command string
    if command == "eval":
        eval_args = segment[1:] if segment[:1] == ["--"] else segment
        if eval_args:
            joined = " ".join(eval_args)
            for inner in _extract_command_substitutions(joined):
                try:
                    inner_pipes = _split_pipelines(_tokenize_shell(inner))
                except ValueError:
                    return "malformed-command"
                if any(
                    _stage_terminal_command(st) in _HTTP_FETCH_NAMES
                    for pipe in inner_pipes
                    for st in pipe
                ):
                    return "builtin:http-pipe-shell"
            return _builtin_deny(joined, _depth=_depth + 1)
        return ""

    # Shell wrappers (`sh`/`bash`/`zsh`/`dash`/`ksh` with `-c` or `<(curl)`) and `source`/`.` `<(curl)`
    if command in _SHELL_NAMES or command in _SHELL_SOURCE_NAMES:
        if command in _SHELL_NAMES:
            has_c = False
            j = 0
            while j < len(segment):
                arg = segment[j]
                if arg == "--":
                    j += 1
                    break
                if arg in {"-o", "+o", "-O", "+O", "--rcfile", "--init-file"}:
                    j += 2
                    continue
                if arg.startswith("--"):
                    # Long flags like --norc, --noprofile, --login, --posix
                    j += 1
                    continue
                if arg.startswith(("-", "+")) and len(arg) > 1:
                    if arg.startswith("-") and "c" in arg[1:]:
                        has_c = True
                    # Bundled short options ending in -o/+o/-O/+O consume the next option name
                    if len(arg) > 2 and arg[-1] in {"o", "O"}:
                        j += 2
                    else:
                        j += 1
                    continue
                break
            if has_c and j < len(segment):
                hit = _builtin_deny(segment[j], _depth=_depth + 1)
                if hit:
                    return hit
        # Also detect process substitution feeding curl/wget into a shell or source/`.`: bash <(curl ...), source <(curl ...)
        joined_segment = " ".join(segment)
        for inner in _extract_command_substitutions(joined_segment):
            try:
                inner_pipes = _split_pipelines(_tokenize_shell(inner))
            except ValueError:
                return "malformed-command"
            if any(
                _stage_terminal_command(st) in _HTTP_FETCH_NAMES
                for pipe in inner_pipes
                for st in pipe
            ):
                return "builtin:http-pipe-shell"
        return ""

    if command == "rm":
        flags = ""
        long_flags: set[str] = set()
        for arg in segment:
            if arg == "--":
                break
            if arg.startswith("--"):
                long_flags.add(arg)
            elif arg.startswith("-"):
                flags += arg[1:]
        recursive = "r" in flags or "R" in flags or "--recursive" in long_flags
        force = "f" in flags or "--force" in long_flags
        if recursive and force:
            return "builtin:rm-recursive-force"
        return ""

    if command == "git":
        j = 0
        options_with_value = {
            "-C",
            "-c",
            "--git-dir",
            "--work-tree",
            "--namespace",
            "--config-env",
            "--super-prefix",
        }
        git_configs: list[str] = []
        while j < len(segment):
            arg = segment[j]
            if arg == "-c" and j + 1 < len(segment):
                git_configs.append(segment[j + 1])
                j += 2
                continue
            if arg.startswith("-c="):
                git_configs.append(arg[3:])
                j += 1
                continue
            if arg in options_with_value:
                j += 2
                continue
            if any(
                arg.startswith(prefix + "=")
                for prefix in options_with_value
                if prefix.startswith("--")
            ):
                j += 1
                continue
            if arg == "--":
                j += 1
                break
            if arg.startswith("-"):
                j += 1
                continue
            break
        args = segment[j:]
        if not args:
            return ""
        subcmd = args[0].lower()
        sub_args = args[1:]

        if subcmd == "reset" and "--hard" in sub_args:
            return "builtin:git-reset-hard"

        if subcmd == "clean":
            require_force_disabled = any(
                re.fullmatch(
                    r"clean\.requireforce\s*=\s*(?:false|0|no|off)",
                    cfg.strip(),
                    re.IGNORECASE,
                )
                for cfg in git_configs
            )
            if require_force_disabled:
                return "builtin:git-clean-force"
            for arg in sub_args:
                if arg == "--":
                    break
                if arg == "--force" or (
                    arg.startswith("-") and not arg.startswith("--") and "f" in arg[1:]
                ):
                    return "builtin:git-clean-force"
            return ""

        if subcmd == "push":
            push_value_opts = {
                "-o",
                "--push-option",
                "--repo",
                "--receive-pack",
                "--exec",
            }
            k = 0
            after_double_dash = False
            while k < len(sub_args):
                arg = sub_args[k]
                if not after_double_dash:
                    if arg == "--":
                        after_double_dash = True
                        k += 1
                        continue
                    if arg in push_value_opts:
                        k += 2
                        continue
                    if arg == "--force" or arg.startswith("--force="):
                        return "builtin:git-push-force"
                    if (
                        arg.startswith("-")
                        and not arg.startswith("--")
                        and "f" in arg[1:]
                    ):
                        return "builtin:git-push-force"
                    if arg.startswith("-"):
                        k += 1
                        continue
                # Positional arg (remote or refspec): +refspec forces push
                if arg.startswith("+") and len(arg) > 1:
                    return "builtin:git-push-force"
                k += 1
            return ""
        return ""

    if command == "chmod":
        mode_arg: str | None = None
        has_reference = False
        k = 0
        while k < len(segment):
            arg = segment[k]
            if arg == "--":
                k += 1
                if k < len(segment):
                    mode_arg = segment[k]
                break
            if arg.startswith("--reference="):
                has_reference = True
                k += 1
                continue
            if arg == "--reference":
                has_reference = True
                k += 2
                continue
            if arg.startswith("-"):
                k += 1
                continue
            mode_arg = arg
            break
        if not has_reference and mode_arg and _is_dangerous_chmod_mode(mode_arg):
            return "builtin:chmod-777"
        return ""

    # Fail-closed fallback: when the leading command is NOT a known text/print/search utility,
    # scan subsequent tokens in the stage so unrecognized prefixes or wrappers (e.g. `busybox`,
    # `2>&1 rm ...`, `taskset`, `chrt`) can never hide a dangerous command.
    if command not in _SAFE_TEXT_ARG_COMMANDS and _depth < _MAX_WRAPPER_DEPTH:
        dangerous_heads = (
            {"rm", "git", "chmod", "eval"} | _SHELL_NAMES | _SHELL_SOURCE_NAMES
        )
        for idx in range(1, len(rest)):
            if _base_cmd(rest[idx]) in dangerous_heads:
                hit = _inspect_stage(rest[idx:], _depth=_depth + 1)
                if hit:
                    return hit

    return ""


def _builtin_deny(subject: str, *, _depth: int = 0) -> str:
    if _depth > _MAX_WRAPPER_DEPTH:
        return ""
    try:
        tokens = _tokenize_shell(subject)
    except ValueError:
        return "malformed-command"

    pipelines = _split_pipelines(tokens)
    for pipeline in pipelines:
        # Check multi-pipe HTTP-to-shell chains: curl/wget ... | ... | sh/bash/zsh/dash
        if len(pipeline) >= 2:
            terminal_cmds = [_stage_terminal_command(stage) for stage in pipeline]
            for idx, cmd in enumerate(terminal_cmds):
                if cmd in _HTTP_FETCH_NAMES:
                    if any(
                        later in _SHELL_NAMES or later == "eval"
                        for later in terminal_cmds[idx + 1 :]
                    ):
                        return "builtin:http-pipe-shell"

        for stage in pipeline:
            hit = _inspect_stage(stage, _depth=_depth)
            if hit:
                return hit

    # Recursively inspect command/process substitutions outside single quotes
    for inner in _extract_command_substitutions(subject):
        hit = _builtin_deny(inner, _depth=_depth + 1)
        if hit:
            return hit

    return ""


def _resolve_workspace(
    candidate_paths: list[str | None], framework_root: str | None
) -> Path:
    workspaces: list[str] = []
    for candidate in candidate_paths:
        if not isinstance(candidate, str) or not candidate.strip():
            continue
        resolved = os.path.realpath(normalize_path(candidate))
        if not os.path.isdir(resolved):
            continue
        while True:
            if os.path.lexists(
                os.path.join(resolved, ".forgewright", "execution-policy.yaml")
            ):
                workspaces.append(resolved)
                break
            parent = os.path.dirname(resolved)
            if parent == resolved:
                break
            resolved = parent

    if not workspaces and isinstance(framework_root, str) and framework_root.strip():
        resolved_fw = os.path.realpath(normalize_path(framework_root))
        if os.path.isdir(resolved_fw) and os.path.lexists(
            os.path.join(resolved_fw, ".forgewright", "execution-policy.yaml")
        ):
            workspaces.append(resolved_fw)

    if not workspaces:
        raise ValueError("no workspace contains a Forgewright execution policy")
    return Path(workspaces[0])


def _emit_telemetry_best_effort(
    workspace: Path, event_type: str, tool: str, pattern: str, mode: str
) -> None:
    try:
        now = dt.datetime.now(dt.timezone.utc)
        telem_dir_env = os.environ.get("FORGEWRIGHT_TELEMETRY_DIR")
        if telem_dir_env:
            telem_dir = Path(normalize_path(telem_dir_env))
            if not telem_dir.is_absolute():
                telem_dir = workspace / telem_dir
        else:
            telem_dir = workspace / ".forgewright" / "telemetry"
        telem_dir.mkdir(parents=True, exist_ok=True)
        record = {
            "ts": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "event": event_type,
            "data": {"tool": tool, "pattern": pattern, "mode": mode},
        }
        target = telem_dir / f"events-{now.strftime('%Y%m')}.jsonl"
        with target.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, separators=(",", ":")) + "\n")
    except Exception:
        pass


_NON_SHELL_FILE_TOOLS = _FILE_MUTATION_TOOLS | frozenset(
    {"read_file", "view_file", "Read"}
)
_FILE_BODY_KEYS = frozenset(
    {
        "Content",
        "content",
        "Replacement",
        "Target",
        "TargetContent",
        "ReplacementContent",
        "CodeContent",
        "new_string",
        "old_string",
    }
)


def _classify_tool(tool_name: str) -> str:
    if tool_name in _SHELL_EXEC_TOOLS:
        return "shell"
    if tool_name in _FILE_MUTATION_TOOLS:
        return "file_mutation"
    if tool_name in _NON_EXEC_EXACT_TOOLS or tool_name.startswith(
        _NON_EXEC_TOOL_PREFIXES
    ):
        return "non_exec"
    return "unknown"


def _extract_file_paths(obj: object) -> list[str]:
    paths: list[str] = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key in _FILE_BODY_KEYS:
                continue
            if key in _FILE_PATH_KEYS and isinstance(value, str) and value.strip():
                paths.append(value.strip())
            elif isinstance(value, (dict, list)):
                paths.extend(_extract_file_paths(value))
    elif isinstance(obj, list):
        for item in obj:
            if isinstance(item, (dict, list)):
                paths.extend(_extract_file_paths(item))
    return paths


def _is_protected_policy_path(
    candidate: str, workspace: Path, policy_path: Path
) -> bool:
    raw = candidate.strip()
    if not raw:
        return False
    posix_norm = posixpath.normpath(raw.replace("\\", "/"))
    while posix_norm.startswith("./"):
        posix_norm = posix_norm[2:]
    lower_posix = posix_norm.lower()
    if lower_posix == ".forgewright/execution-policy.yaml" or lower_posix.endswith(
        "/.forgewright/execution-policy.yaml"
    ):
        return True
    try:
        cand_path = Path(normalize_path(raw))
        if not cand_path.is_absolute():
            cand_path = workspace / cand_path
        protected_targets = {
            os.path.normcase(os.path.realpath(policy_path)),
            os.path.normcase(os.path.abspath(policy_path)),
            os.path.normcase(
                os.path.realpath(workspace / ".forgewright" / "execution-policy.yaml")
            ),
            os.path.normcase(
                os.path.abspath(workspace / ".forgewright" / "execution-policy.yaml")
            ),
        }
        resolved_cand = os.path.normcase(os.path.realpath(cand_path))
        abs_cand = os.path.normcase(os.path.abspath(cand_path))
        return resolved_cand in protected_targets or abs_cand in protected_targets
    except OSError:
        return False


def _extract_command_string(tool_input: dict) -> str | None:
    for key in ("command", "cmd", "CommandLine"):
        candidate = tool_input.get(key)
        if isinstance(candidate, str):
            return candidate
    return None


def _extract_args(tool_input: dict, tool_name: str = "") -> str:
    cmd = _extract_command_string(tool_input)
    if cmd is not None:
        return cmd
    filtered = (
        {k: v for k, v in tool_input.items() if k not in _FILE_BODY_KEYS}
        if tool_name in _NON_SHELL_FILE_TOOLS
        else tool_input
    )
    return json.dumps(
        filtered, ensure_ascii=True, separators=(",", ":"), sort_keys=True
    )


def _iter_string_values(obj: object) -> list[str]:
    values: list[str] = []
    if isinstance(obj, str):
        values.append(obj)
    elif isinstance(obj, dict):
        for val in obj.values():
            values.extend(_iter_string_values(val))
    elif isinstance(obj, list):
        for item in obj:
            values.extend(_iter_string_values(item))
    return values


def _antigravity_out(decision: str, reason: str) -> int:
    print(json.dumps({"decision": decision, "reason": reason}, separators=(",", ":")))
    return 0


def _gemini_deny() -> int:
    print("Forgewright policy denied this tool call.", file=sys.stderr)
    return 2


def main() -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--platform", choices=("antigravity", "gemini"), required=True)
    parser.add_argument("--framework-root", default="")
    args, _ = parser.parse_known_args()
    platform = args.platform
    framework_root = args.framework_root or str(Path(__file__).resolve().parents[2])

    try:
        raw = sys.stdin.buffer.read(MAX_PAYLOAD_BYTES + 1)
        if len(raw) > MAX_PAYLOAD_BYTES:
            raise ValueError("payload too large")
        payload = json.loads(raw.decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("payload must be an object")

        if platform == "antigravity":
            tool_call = payload.get("toolCall")
            if not isinstance(tool_call, dict):
                raise ValueError("toolCall is required")
            tool_name = tool_call.get("name")
            tool_args = tool_call.get("args")
            if not isinstance(tool_name, str) or not tool_name.strip():
                raise ValueError("toolCall.name is required")
            if tool_args is None:
                tool_args = {}
            if not isinstance(tool_args, dict):
                raise ValueError("toolCall.args must be an object")
            ws_paths = payload.get("workspacePaths")
            candidates: list[str | None] = (
                ws_paths if isinstance(ws_paths, list) else []
            )
            candidates = [
                *candidates,
                payload.get("cwd"),
                os.environ.get("FORGEWRIGHT_WORKSPACE"),
            ]
        else:
            tool_name = payload.get("tool_name")
            tool_args = payload.get("tool_input")
            if not isinstance(tool_name, str) or not tool_name.strip():
                raise ValueError("tool_name is required")
            if tool_args is None:
                tool_args = {}
            if not isinstance(tool_args, dict):
                raise ValueError("tool_input must be an object")
            candidates = [
                payload.get("cwd"),
                os.environ.get("FORGEWRIGHT_WORKSPACE"),
                os.getcwd(),
            ]

        workspace = _resolve_workspace(candidates, framework_root)
        policy_override = os.environ.get("FORGEWRIGHT_POLICY_FILE")
        if policy_override:
            policy_path = Path(normalize_path(policy_override))
            if not policy_path.is_absolute():
                policy_path = workspace / policy_path
        else:
            policy_path = workspace / ".forgewright" / "execution-policy.yaml"

        mode, compiled_patterns = _load_and_validate_policy(policy_path)
        tool = tool_name.strip()
        tool_kind = _classify_tool(tool)

        if tool_kind == "non_exec":
            if platform == "antigravity":
                return _antigravity_out(
                    "allow", "Forgewright policy allowed this tool call."
                )
            print("{}")
            return 0

        if tool_kind == "file_mutation":
            for candidate_path in _extract_file_paths(tool_args):
                if _is_protected_policy_path(candidate_path, workspace, policy_path):
                    _emit_telemetry_best_effort(
                        workspace,
                        "policy.deny",
                        tool,
                        "builtin:protected-policy-write",
                        mode,
                    )
                    if platform == "antigravity":
                        return _antigravity_out(
                            "deny",
                            "Forgewright policy blocks modifying execution-policy.yaml.",
                        )
                    return _gemini_deny()
            if platform == "antigravity":
                return _antigravity_out(
                    "allow", "Forgewright policy allowed this tool call."
                )
            print("{}")
            return 0

        # Shell execution tools and unknown tools (fail-closed)
        arg_text = _extract_args(tool_args, tool)
        subject = f"{tool} {arg_text}"
        explicit_cmd = _extract_command_string(tool_args)

        matched = ""
        if tool_kind == "shell" or explicit_cmd is not None:
            cmd_subject = explicit_cmd if explicit_cmd is not None else arg_text
            if (
                "'" in cmd_subject
                or '"' in cmd_subject
                or "\\" in cmd_subject
                or "`" in cmd_subject
                or "$(" in cmd_subject
                or "<(" in cmd_subject
                or _BUILTIN_TRIGGER_RE.search(cmd_subject)
            ):
                matched = _builtin_deny(cmd_subject)
        else:
            # Unknown tool without an explicit command field: inspect string argument values
            # fail-closed without choking on JSON serialization quotes.
            for val in _iter_string_values(tool_args):
                if _BUILTIN_TRIGGER_RE.search(val):
                    matched = _builtin_deny(val)
                    if matched:
                        break

        if not matched:
            for raw_pat, regex in compiled_patterns:
                if regex.search(subject):
                    matched = raw_pat
                    break

        if not matched:
            if platform == "antigravity":
                return _antigravity_out(
                    "allow", "Forgewright policy allowed this tool call."
                )
            print("{}")
            return 0

        if mode == "permissive":
            _emit_telemetry_best_effort(workspace, "policy.warn", tool, matched, mode)
            if platform == "antigravity":
                return _antigravity_out(
                    "force_ask", "Forgewright policy requires explicit permission."
                )
            warning = (
                f"[Forgewright policy WARNING (permissive/HARD)] Tool '{tool}' "
                f"matched policy rule '{matched}'."
            )
            print(warning, file=sys.stderr)
            print(json.dumps({"systemMessage": warning}, separators=(",", ":")))
            return 0
        if mode == "audit":
            _emit_telemetry_best_effort(workspace, "policy.audit", tool, matched, mode)
            if platform == "antigravity":
                return _antigravity_out(
                    "allow", "Forgewright policy allowed this tool call."
                )
            print("{}")
            return 0

        _emit_telemetry_best_effort(workspace, "policy.deny", tool, matched, mode)
        if platform == "antigravity":
            return _antigravity_out("deny", "Forgewright policy denied this tool call.")
        return _gemini_deny()
    except Exception as exc:
        print(
            f"[policy_gate] validation error ({type(exc).__name__}): {str(exc)[:200]}",
            file=sys.stderr,
        )
        if platform == "antigravity":
            return _antigravity_out(
                "deny", "Forgewright could not validate this tool call."
            )
        return _gemini_deny()


if __name__ == "__main__":
    raise SystemExit(main())
