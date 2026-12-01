#!/usr/bin/env python3
"""Local-first multi-engine shader static anti-slop linter and optional native compiler gate.

Supports standalone shaders — GLSL (.glsl/.vert/.frag/.comp), WGSL (.wgsl),
Godot 4 (.gdshader), Unity ShaderLab/HLSL (.shader/.hlsl), and Unreal HLSL
(.ush/.usf) — plus inline GLSL template blocks and Three.js `onBeforeCompile`
hygiene checks inside JS/TS shader modules (.glsl.js/.glsl.mjs/.glsl.ts/.js/.ts).

Never claims a verified compiler PASS when the corresponding native compiler binary is absent,
and fails closed if target paths do not exist or contain zero shader files.
"""

from __future__ import annotations

import argparse
import bisect
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, NamedTuple


SHADER_EXTENSIONS = {
    ".glsl",
    ".vert",
    ".frag",
    ".comp",
    ".wgsl",
    ".gdshader",
    ".shader",
    ".hlsl",
    ".ush",
    ".usf",
}

JS_TS_EXTENSIONS = {".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx"}
JSX_EXTENSIONS = {".tsx", ".jsx"}
MAX_JS_TS_BYTES = 2 * 1024 * 1024  # 2 MiB safety cap against giant minified bundles
_LOOKBACK_WINDOW = 160
_CLAUSE_WINDOW = 512

INLINE_SHADER_DOUBLE_SUFFIXES = (
    ".glsl.js",
    ".glsl.mjs",
    ".glsl.cjs",
    ".glsl.ts",
    ".glsl.tsx",
    ".glsl.jsx",
)

IGNORED_SCAN_DIRS = {
    ".git",
    "node_modules",
    "dist",
    "build",
    ".venv",
    "__pycache__",
    ".forgewright",
    "coverage",
}

_REGEX_PREFIX_CHARS = set("(=[,;:!&|?~^+-*%<>{") | {"=>"}
_EXPR_OPEN_BRACE_CHARS = set("(=[,:?&|!~^+-*%<>")
_REGEX_PREFIX_WORDS = {
    "return",
    "case",
    "throw",
    "typeof",
    "void",
    "delete",
    "in",
    "of",
    "new",
    "yield",
    "await",
    "else",
}
_EXPR_OPEN_BRACE_WORDS = {
    "return",
    "throw",
    "yield",
    "await",
    "case",
    "of",
    "in",
    "typeof",
    "void",
    "delete",
}
_CONTROL_KEYWORDS = {"if", "for", "while", "catch", "switch", "with"}
_CONTROL_BARE_KEYWORDS = {"else", "do", "try", "finally", "catch"}

_FAST_PLAIN_RE = re.compile(r"[^'\"`/{}]+")
_TAIL_WORD_RE = re.compile(r"(?<![A-Za-z0-9_$])[A-Za-z_$][A-Za-z0-9_$]*$")
_SQ_STRING_RE = re.compile(r"'(?:\\[\s\S]|[^'\\\n])*'")
_DQ_STRING_RE = re.compile(r'"(?:\\[\s\S]|[^"\\\n])*"')
_REGEX_LIT_RE = re.compile(
    r"/(?:\\[^\n]|\[(?:\\[^\n]|[^\]\\\n])*\]|[^/\\\[\n])+/[A-Za-z]*"
)
_TPL_PLAIN_RE = re.compile(r"[^\\`$]+")
_BRACKET_RE = re.compile(r"[(){}]")

_QUICK_JS_SHADER_HINT_RE = re.compile(
    r"(?i)\b(?:glsl|vertexShader|fragmentShader|vertShader|fragShader|"
    r"VERTEX_SHADER|FRAGMENT_SHADER|onBeforeCompile)\b|#version\s+\d+|#include\s+<"
)
_GLSL_TAG_RE = re.compile(r"(?i)(?:^|[^A-Za-z0-9_$])glsl$")
_SHADER_ASSIGN_RE = re.compile(
    r"(?:\b(?:vertex|fragment|vert|frag)Shader|\b(?:VERTEX|FRAGMENT)_SHADER)"
    r"(?:\s*:\s*string)?\s*(?:\+=|[:=])$"
)
_REPLACE_CALL_RE = re.compile(r"\.replace(?:All)?\s*$")
_GLSL_BODY_VERSION_RE = re.compile(r"(?m)^\s*#version\s+(?:300\s+es|\d{3}\b)")
_GLSL_BODY_MAIN_RE = re.compile(r"\bvoid\s+main\s*\(\s*\)")
_GLSL_BODY_MARKERS_RE = re.compile(
    r"\b(?:gl_FragColor|gl_Position|gl_FragCoord)\b|"
    r"\bprecision\s+(?:lowp|mediump|highp)\s+float\b|"
    r"\buniform\s+(?:float|int|uint|bool|vec[234]|mat[234]|sampler\w+)\b|"
    r"\blayout\s*\(\s*location\s*="
)
_GLSL300_VERSION_RE = re.compile(r"(?m)^\s*#version\s+300\s+es\b")
_GLSL300_LEGACY_RE = re.compile(
    r"(?m)^\s*(?:attribute|varying)\s+(?:(?:lowp|mediump|highp)\s+)?"
    r"(?:float|int|uint|bool|vec[234]|ivec[234]|uvec[234]|bvec[234]|mat[234](?:x[234])?)\b|"
    r"\b(?:gl_FragColor|gl_FragData)\b|"
    r"\btexture(?:2D|Cube)\s*\("
)
_TARGET_EXPR_PAT = (
    r"[A-Za-z_$][\w$]*(?:\s*(?:\.\s*[A-Za-z_$][\w$]*|\[[^\[\]\n;{}]*\]))*"
)
_OBC_WORD_RE = re.compile(r"\bonBeforeCompile\b")
_OBC_TARGET_TAIL_RE = re.compile(rf"(?P<target>{_TARGET_EXPR_PAT})\s*\.\s*$")
_OBC_ASSIGN_RHS_RE = re.compile(r"\s*=\s*(?!=)(?!null\b|undefined\b)")
_OBC_PROP_RHS_RE = re.compile(r"\s*:\s*(?!null\b|undefined\b)")
_OBC_METHOD_RHS_RE = re.compile(r"\s*\([^)]*\)\s*(?::\s*(?:\{[^}]*\}|[^{;]+))?\s*\{")
_UNBOUND_CACHE_KEY_RE = re.compile(
    r"(?<!\.)\bcustomProgramCacheKey\s*:\s*(?!null\b|undefined\b)|"
    r"(?<!\.)\bcustomProgramCacheKey\s*\([^)]*\)\s*(?::\s*(?:\{[^}]*\}|[^{;]+))?\s*\{|"
    r"(?<!\.)\bcustomProgramCacheKey\s*=\s*(?!=)(?!null\b|undefined\b)"
)
_COMMENT_FRAG_RE = re.compile(r"(?i)\bfrag(?:ment)?\b")
_COMMENT_VERT_RE = re.compile(r"(?i)\bvert(?:ex)?\b")


class InlineShaderBlock(NamedTuple):
    """Extracted GLSL template literal block from a JS/TS shader module."""

    source: str
    start_line: int
    stage: str
    kind: str


class _ObcHook(NamedTuple):
    pos: int
    raw_target: str | None
    masked_target: str | None


class _BracketIndex(NamedTuple):
    raw_spans: list[tuple[int, int]]
    brace_end_for_open: dict[int, int]
    brace_open_for_close: dict[int, int]
    paren_open_for_close: dict[int, int]
    kind_cache: dict[int, str]


class _InterpFrame:
    __slots__ = (
        "brace_depth",
        "pending_comment",
        "last_sig_char",
        "last_sig_word",
        "expr_brace_stack",
        "last_brace_was_expr",
        "saw_newline",
    )

    def __init__(self) -> None:
        self.brace_depth = 1
        self.pending_comment = ""
        self.last_sig_char = "{"
        self.last_sig_word = ""
        self.expr_brace_stack: list[bool] = []
        self.last_brace_was_expr = False
        self.saw_newline = False


class _ScanState:
    __slots__ = (
        "masked_chunks",
        "templates",
        "expr_brace_stack",
        "line",
        "pending_comment",
        "last_sig_char",
        "last_sig_word",
        "last_brace_was_expr",
        "saw_newline",
    )

    def __init__(self) -> None:
        self.masked_chunks: list[str] = []
        self.templates: list[dict[str, Any]] = []
        self.expr_brace_stack: list[bool] = []
        self.line = 1
        self.pending_comment = ""
        self.last_sig_char = ""
        self.last_sig_word = ""
        self.last_brace_was_expr = False
        self.saw_newline = False


def detect_tools() -> dict[str, str | None]:
    return {
        "glslangValidator": shutil.which("glslangValidator"),
        "naga": shutil.which("naga"),
        "godot": shutil.which("godot") or shutil.which("godot4"),
    }


def _strip_comments(code: str) -> str:
    def _blank_block(match: re.Match[str]) -> str:
        newlines = match.group(0).count("\n")
        return "\n" * newlines if newlines else " "

    code = re.sub(r"/\*[\s\S]*?\*/", _blank_block, code)
    code = re.sub(r"//[^\n]*", "", code)
    return code


def _line_at(text: str, offset: int, base_line: int = 1) -> int:
    return base_line + text.count("\n", 0, offset)


def _build_newline_index(text: str) -> list[int]:
    offsets: list[int] = []
    pos = text.find("\n")
    while pos != -1:
        offsets.append(pos)
        pos = text.find("\n", pos + 1)
    return offsets


def _line_from_index(newline_offsets: list[int], offset: int) -> int:
    return bisect.bisect_left(newline_offsets, offset) + 1


def _make_finding(
    code: str,
    severity: str,
    path: Path,
    line: int,
    detail: str,
    fix: str,
) -> dict[str, Any]:
    return {
        "code": code,
        "severity": severity,
        "file": str(path),
        "line": line,
        "detail": detail,
        "fix": fix,
    }


def _lint_unity_shader(
    path: Path, ext: str, clean: str, base_line: int
) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    is_urp = "UniversalPipeline" in clean or "render-pipelines.universal" in clean
    if ext in (".shader", ".hlsl") and is_urp:
        cg_match = re.search(r"\bCGPROGRAM\b|\bUnityCG\.cginc\b", clean)
        if cg_match:
            findings.append(
                _make_finding(
                    "URP_MIXED_CGPROGRAM",
                    "HIGH",
                    path,
                    _line_at(clean, cg_match.start(), base_line),
                    "Built-in CGPROGRAM / UnityCG.cginc mixed into a URP shader.",
                    "Use HLSLPROGRAM with Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl.",
                )
            )
        fixed_match = re.search(r"\bfixed[234]?\b", clean)
        if fixed_match:
            findings.append(
                _make_finding(
                    "URP_LEGACY_FIXED_PRECISION",
                    "HIGH",
                    path,
                    _line_at(clean, fixed_match.start(), base_line),
                    "Legacy Built-in 'fixed' precision type used in URP HLSL.",
                    "Replace 'fixed*' with 'half*' for colors/normals or 'float*' for positions/UVs.",
                )
            )

    if ext == ".shader":
        uses_blit = "Utilities/Blit.hlsl" in clean
        seen_missing: set[str] = set()
        for vert_match in re.finditer(r"#pragma\s+vertex\s+(\w+)", clean):
            vert_name = vert_match.group(1)
            if vert_name in seen_missing or (uses_blit and vert_name == "Vert"):
                continue
            if not re.search(rf"\b{re.escape(vert_name)}\s*\(", clean):
                seen_missing.add(vert_name)
                findings.append(
                    _make_finding(
                        "MISSING_VERTEX_ENTRY",
                        "HIGH",
                        path,
                        _line_at(clean, vert_match.start(), base_line),
                        f"#pragma vertex {vert_name} declared, but no '{vert_name}(...)' definition found.",
                        f"Implement the '{vert_name}' vertex entry point or include URP Blit.hlsl for 'Vert'.",
                    )
                )
    return findings


def _lint_godot_unreal_shader(
    path: Path, ext: str, clean: str, base_line: int
) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    if ext == ".gdshader":
        tex_match = re.search(r"\btexture_size\s*\(", clean)
        if tex_match:
            findings.append(
                _make_finding(
                    "GODOT4_INVALID_TEXTURE_SIZE",
                    "HIGH",
                    path,
                    _line_at(clean, tex_match.start(), base_line),
                    "Invalid Godot 4 built-in 'texture_size(...)' call.",
                    "Use built-in TEXTURE_PIXEL_SIZE (reciprocal texel size) or textureSize(TEXTURE, 0).",
                )
            )

    if ext in (".ush", ".usf"):
        yup_match = re.search(
            r"\bworldpos\.xz\b|\bWorldPosition\.xz\b", clean, re.IGNORECASE
        )
        if yup_match:
            findings.append(
                _make_finding(
                    "UNREAL_Y_UP_COORDINATE_BUG",
                    "HIGH",
                    path,
                    _line_at(clean, yup_match.start(), base_line),
                    "Unreal shader uses '.xz' as horizontal ground plane, assuming Y-up instead of Unreal's Z-up.",
                    "Use '.xy' for the horizontal ground plane and '.z' for vertical height in Unreal Engine.",
                )
            )
    return findings


def _lint_glsl_and_common(
    path: Path, ext: str, clean: str, base_line: int
) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    if ext in (".frag", ".gdshader", ".shader", ".glsl"):
        for match in re.finditer(r"\bfor\s*\(([^;]*);([^;]*);([^)]*)\)", clean):
            cond = match.group(2)
            step_expr = match.group(3)
            num_bound = re.search(r"<\s*=?\s*(\d+)", cond)
            if (num_bound and int(num_bound.group(1)) >= 32) or re.search(
                r"/\s*_\w+", step_expr
            ):
                findings.append(
                    _make_finding(
                        "FRAGMENT_HEAVY_LOOP",
                        "MEDIUM",
                        path,
                        _line_at(clean, match.start(), base_line),
                        (
                            f"High-iteration or uniform-step loop in fragment shader: "
                            f"'for ({match.group(1).strip()}; {cond.strip()}; {step_expr.strip()})'."
                        ),
                        "Replace radial/pattern fragment loops with O(1) polar coordinates, SDFs, or lookup textures.",
                    )
                )

    if ext in (".glsl", ".vert", ".frag", ".comp") and _GLSL300_VERSION_RE.search(
        clean
    ):
        legacy_match = _GLSL300_LEGACY_RE.search(clean)
        if legacy_match:
            token = legacy_match.group(0).strip()
            findings.append(
                _make_finding(
                    "GLSL300_LEGACY_SYNTAX",
                    "HIGH",
                    path,
                    _line_at(clean, legacy_match.start(), base_line),
                    f"GLSL ES 3.00 (#version 300 es) shader uses legacy GLSL ES 1.00 syntax '{token}'.",
                    "Replace 'attribute'/'varying' with 'in'/'out', 'texture2D'/'textureCube' with 'texture', and 'gl_FragColor' with an explicit 'out vec4' declaration.",
                )
            )

    edge_assign = re.search(r"\b(?:float|half)\s+(edge)\s*=\s*smoothstep\s*\(", clean)
    if edge_assign and len(re.findall(r"\bedge\b", clean)) <= 1:
        findings.append(
            _make_finding(
                "UNUSED_DISSOLVE_EDGE_BAND",
                "HIGH",
                path,
                _line_at(clean, edge_assign.start(), base_line),
                "Computed dissolve 'edge' band is never used in color blending.",
                "Blend emissive edge color inside surviving pixels before clip()/discard.",
            )
        )
    return findings


def lint_shader_source(
    path: Path,
    source: str,
    *,
    ext_override: str | None = None,
    base_line: int = 1,
) -> list[dict[str, Any]]:
    ext = (ext_override or path.suffix).lower()
    clean = _strip_comments(source)
    findings: list[dict[str, Any]] = []
    findings.extend(_lint_unity_shader(path, ext, clean, base_line))
    findings.extend(_lint_godot_unreal_shader(path, ext, clean, base_line))
    findings.extend(_lint_glsl_and_common(path, ext, clean, base_line))
    return findings


def _is_js_ts_file(path: Path) -> bool:
    return path.suffix.lower() in JS_TS_EXTENSIONS


def _is_jsx_file(path: Path) -> bool:
    return path.suffix.lower() in JSX_EXTENSIONS


def _is_glsl_js_module(path: Path) -> bool:
    lower_name = path.name.lower()
    return any(lower_name.endswith(s) for s in INLINE_SHADER_DOUBLE_SUFFIXES)


def _blank_preserving_newlines(text: str) -> str:
    if "\n" not in text:
        return " " * len(text)
    return "\n".join(" " * len(seg) for seg in text.split("\n"))


def _skip_quoted_string(source: str, idx: int) -> int:
    """Advance past a single/double-quoted JS string; stop safely on unescaped newlines."""
    regex = _SQ_STRING_RE if source[idx] == "'" else _DQ_STRING_RE
    match = regex.match(source, idx)
    return match.end() if match is not None else idx + 1


def _skip_regex_literal(source: str, idx: int) -> int:
    match = _REGEX_LIT_RE.match(source, idx)
    return match.end() if match is not None else idx + 1


def _can_start_regex(
    last_sig_char: str,
    last_sig_word: str,
    *,
    last_brace_was_expr: bool = False,
    saw_newline: bool = False,
) -> bool:
    if not last_sig_char:
        return True
    if last_sig_char == "}":
        return (not last_brace_was_expr) or saw_newline
    if last_sig_char in _REGEX_PREFIX_CHARS:
        return True
    return last_sig_word in _REGEX_PREFIX_WORDS


def _is_expr_open_brace(last_sig_char: str, last_sig_word: str) -> bool:
    if last_sig_char in _EXPR_OPEN_BRACE_CHARS:
        return True
    return last_sig_word in _EXPR_OPEN_BRACE_WORDS


def _update_last_sig_from_chunk(st: _ScanState | _InterpFrame, chunk: str) -> None:
    stripped = chunk.rstrip()
    if not stripped:
        if "\n" in chunk:
            st.saw_newline = True
        return
    st.pending_comment = ""
    st.saw_newline = "\n" in chunk[len(stripped) :]
    if len(stripped) >= 2 and stripped[-2:] in ("++", "--", "=>"):
        st.last_sig_char = stripped[-2:]
        st.last_sig_word = ""
        return
    ch = stripped[-1]
    if ch.isalnum() or ch in ("_", "$"):
        m = _TAIL_WORD_RE.search(stripped[-64:])
        st.last_sig_char = ch
        st.last_sig_word = m.group(0) if m is not None else ""
    else:
        st.last_sig_char = ch
        st.last_sig_word = ""


def _step_interp_slash(source: str, i: int, n: int, frame: _InterpFrame) -> int:
    two = source[i : i + 2]
    if two == "//":
        nl = source.find("\n", i + 2)
        if nl == -1:
            return n
        frame.saw_newline = True
        return nl + 1
    if two == "/*":
        end_pos = source.find("*/", i + 2)
        end = n if end_pos == -1 else end_pos + 2
        if "\n" in source[i:end]:
            frame.saw_newline = True
        return end
    if _can_start_regex(
        frame.last_sig_char,
        frame.last_sig_word,
        last_brace_was_expr=frame.last_brace_was_expr,
        saw_newline=frame.saw_newline,
    ):
        end = _skip_regex_literal(source, i)
        frame.last_sig_char = "/"
        frame.last_sig_word = ""
        frame.saw_newline = False
        return end
    frame.last_sig_char = "/"
    frame.last_sig_word = ""
    frame.saw_newline = False
    return i + 1


def _step_interp_token(
    source: str,
    i: int,
    n: int,
    frame: _InterpFrame,
    stack: list[str | _InterpFrame],
) -> tuple[int, bool]:
    """Advance one token inside `${...}`. Returns (new_i, closed_interp)."""
    plain = _FAST_PLAIN_RE.match(source, i)
    if plain is not None:
        _update_last_sig_from_chunk(frame, plain.group(0))
        return plain.end(), False

    ch = source[i]
    if ch == "/":
        return _step_interp_slash(source, i, n, frame), False
    if ch in ("'", '"'):
        end = _skip_quoted_string(source, i)
        frame.last_sig_char = ch
        frame.last_sig_word = ""
        frame.saw_newline = False
        return end, False
    if ch == "`":
        stack.append("tpl")
        return i + 1, False
    if ch == "{":
        frame.expr_brace_stack.append(
            _is_expr_open_brace(frame.last_sig_char, frame.last_sig_word)
        )
        frame.brace_depth += 1
        frame.last_sig_char = "{"
        frame.last_sig_word = ""
        frame.saw_newline = False
        return i + 1, False
    if ch == "}":
        frame.brace_depth -= 1
        if frame.brace_depth == 0:
            stack.pop()
            return i + 1, True
        frame.last_brace_was_expr = (
            frame.expr_brace_stack.pop() if frame.expr_brace_stack else False
        )
        frame.last_sig_char = "}"
        frame.last_sig_word = ""
        frame.saw_newline = False
        return i + 1, False
    return i + 1, False


def _read_template_literal(source: str, idx: int) -> tuple[str, int]:
    """Iteratively read a JS template literal with arbitrary `${...}` nesting depth."""
    outer_parts: list[str] = []
    stack: list[str | _InterpFrame] = ["tpl"]
    top_interp_start = -1
    i = idx + 1
    n = len(source)

    while i < n and stack:
        top = stack[-1]
        if top == "tpl":
            ch = source[i]
            if ch == "\\":
                end = min(n, i + 2)
                if len(stack) == 1:
                    outer_parts.append(source[i:end])
                i = end
            elif source[i : i + 2] == "${":
                if len(stack) == 1:
                    top_interp_start = i
                stack.append(_InterpFrame())
                i += 2
            elif ch == "`":
                stack.pop()
                i += 1
                if stack and isinstance(stack[-1], _InterpFrame):
                    stack[-1].last_sig_char = "`"
                    stack[-1].last_sig_word = ""
                    stack[-1].saw_newline = False
            elif ch == "$":
                if len(stack) == 1:
                    outer_parts.append("$")
                i += 1
            else:
                plain = _TPL_PLAIN_RE.match(source, i)
                end = plain.end() if plain is not None else i + 1
                if len(stack) == 1:
                    outer_parts.append(source[i:end])
                i = end
        else:
            i, closed = _step_interp_token(source, i, n, top, stack)
            if closed and len(stack) == 1 and top_interp_start >= 0:
                newlines = source.count("\n", top_interp_start, i)
                outer_parts.append(("\n" * newlines) + " /*__JS_INTERP__*/ ")
                top_interp_start = -1

    return "".join(outer_parts), i


def _is_jsx_contraction_quote(
    source: str, i: int, ch: str, last_sig_word: str, is_jsx: bool
) -> bool:
    if not is_jsx or ch != "'" or i == 0:
        return False
    return source[i - 1].isalnum() and last_sig_word not in _REGEX_PREFIX_WORDS


def _handle_scan_slash(source: str, i: int, n: int, st: _ScanState) -> int:
    two = source[i : i + 2]
    if two == "//":
        nl = source.find("\n", i + 2)
        end = n if nl == -1 else nl
        chunk = source[i:end]
        st.pending_comment = (
            f"{st.pending_comment}\n{chunk}" if st.pending_comment else chunk
        )
        st.masked_chunks.append(" " * (end - i))
        return end
    if two == "/*":
        end_pos = source.find("*/", i + 2)
        end = n if end_pos == -1 else end_pos + 2
        chunk = source[i:end]
        nl_count = chunk.count("\n")
        st.line += nl_count
        if nl_count:
            st.saw_newline = True
        st.pending_comment = (
            f"{st.pending_comment}\n{chunk}" if st.pending_comment else chunk
        )
        st.masked_chunks.append(_blank_preserving_newlines(chunk))
        return end
    if _can_start_regex(
        st.last_sig_char,
        st.last_sig_word,
        last_brace_was_expr=st.last_brace_was_expr,
        saw_newline=st.saw_newline,
    ):
        end = _skip_regex_literal(source, i)
        chunk = source[i:end]
        st.line += chunk.count("\n")
        st.masked_chunks.append(_blank_preserving_newlines(chunk))
        st.pending_comment = ""
        st.last_sig_char = "/"
        st.last_sig_word = ""
        st.saw_newline = False
        return end
    st.masked_chunks.append("/")
    st.pending_comment = ""
    st.last_sig_char = "/"
    st.last_sig_word = ""
    st.saw_newline = False
    return i + 1


def _handle_scan_special(
    source: str, i: int, n: int, st: _ScanState, is_jsx: bool
) -> int:
    ch = source[i]
    if ch == "/":
        return _handle_scan_slash(source, i, n, st)
    if ch in ("'", '"') and not _is_jsx_contraction_quote(
        source, i, ch, st.last_sig_word, is_jsx
    ):
        end = _skip_quoted_string(source, i)
        chunk = source[i:end]
        st.line += chunk.count("\n")
        st.masked_chunks.append(_blank_preserving_newlines(chunk))
        st.pending_comment = ""
        st.last_sig_char = ch
        st.last_sig_word = ""
        st.saw_newline = False
        return end
    if ch == "`":
        tpl_line = st.line
        content, end = _read_template_literal(source, i)
        chunk = source[i:end]
        st.line += chunk.count("\n")
        st.templates.append(
            {
                "start": i,
                "end": end,
                "start_line": tpl_line,
                "content": content,
                "preceding_comment": st.pending_comment,
            }
        )
        st.masked_chunks.append(_blank_preserving_newlines(chunk))
        st.pending_comment = ""
        st.last_sig_char = "`"
        st.last_sig_word = ""
        st.saw_newline = False
        return end
    st.masked_chunks.append(ch)
    st.pending_comment = ""
    if ch == "{":
        st.expr_brace_stack.append(
            _is_expr_open_brace(st.last_sig_char, st.last_sig_word)
        )
    elif ch == "}":
        st.last_brace_was_expr = (
            st.expr_brace_stack.pop() if st.expr_brace_stack else False
        )
    st.last_sig_char = ch
    st.last_sig_word = ""
    st.saw_newline = False
    return i + 1


def _scan_js_ts(
    source: str, *, is_jsx: bool = False
) -> tuple[str, list[dict[str, Any]]]:
    """Scan JS/TS source in O(N), returning masked code and template records."""
    st = _ScanState()
    i = 0
    n = len(source)

    while i < n:
        plain = _FAST_PLAIN_RE.match(source, i)
        if plain is not None:
            chunk = plain.group(0)
            st.masked_chunks.append(chunk)
            st.line += chunk.count("\n")
            _update_last_sig_from_chunk(st, chunk)
            i = plain.end()
        else:
            i = _handle_scan_special(source, i, n, st, is_jsx)

    return "".join(st.masked_chunks), st.templates


def _trailing_nonspace_slice(masked: str, pos: int, max_chars: int) -> str:
    end = pos
    while end > 0 and masked[end - 1].isspace():
        end -= 1
    return masked[max(0, end - max_chars) : end]


def _find_enclosing_replace_arg(masked: str, pos: int) -> int | None:
    """If `pos` is the 2nd+ argument of a `.replace(...)` call, return its `(` index."""
    depth = 0
    saw_comma = False
    i = pos - 1
    while i >= 0:
        ch = masked[i]
        if ch == ")":
            depth += 1
        elif ch == "(":
            if depth == 0:
                prefix = _trailing_nonspace_slice(masked, i, 64)
                if saw_comma and _REPLACE_CALL_RE.search(prefix):
                    return i
                return None
            depth -= 1
        elif ch == "," and depth == 0:
            saw_comma = True
        elif ch in (";", "{", "}") and depth == 0:
            return None
        i -= 1
    return None


def _statement_prefix(masked: str, pos: int) -> str:
    boundary = max(
        masked.rfind(";", 0, pos),
        masked.rfind("{", 0, pos),
        masked.rfind("}", 0, pos),
    )
    return masked[boundary + 1 : pos]


def _infer_inline_stage(stmt_prefix: str, comment: str, body: str) -> str:
    if re.search(r"(?i)\b(?:fragment|frag)Shader\b|\bFRAGMENT_SHADER\b", stmt_prefix):
        return ".frag"
    if re.search(r"(?i)\b(?:vertex|vert)Shader\b|\bVERTEX_SHADER\b", stmt_prefix):
        return ".vert"
    if _COMMENT_FRAG_RE.search(comment):
        return ".frag"
    if _COMMENT_VERT_RE.search(comment):
        return ".vert"
    if re.search(r"#include\s+<[^>]*_fragment>|\bgl_FragColor\b|\bdiscard\s*;", body):
        return ".frag"
    if re.search(r"#include\s+<[^>]*_vertex>|\bgl_Position\b", body):
        return ".vert"
    return ".glsl"


def _looks_like_glsl_body(body: str) -> bool:
    if "#version" in body and _GLSL_BODY_VERSION_RE.search(body):
        return True
    if "main" not in body:
        return False
    return bool(_GLSL_BODY_MAIN_RE.search(body) and _GLSL_BODY_MARKERS_RE.search(body))


def _classify_template_block(
    source: str, masked: str, tpl: dict[str, Any]
) -> InlineShaderBlock | None:
    start = tpl["start"]
    content = tpl["content"]
    comment = tpl["preceding_comment"]
    before_trimmed = _trailing_nonspace_slice(masked, start, _LOOKBACK_WINDOW)
    before_lower = before_trimmed.lower()
    stmt_prefix: str | None = None

    kind: str | None = None
    if before_lower.endswith("glsl") and _GLSL_TAG_RE.search(before_trimmed):
        kind = "tagged_glsl"
    elif comment and "glsl" in comment.lower() and re.search(r"(?i)\bglsl\b", comment):
        kind = "comment_glsl"
    elif "shader" in before_lower and _SHADER_ASSIGN_RE.search(before_trimmed):
        kind = "shader_assignment"
    else:
        stmt_prefix = _statement_prefix(masked, start)
        if ".replace" in stmt_prefix:
            lparen = _find_enclosing_replace_arg(masked, start)
            if lparen is not None:
                raw_arg_prefix = source[lparen:start]
                if (
                    "#include <" in raw_arg_prefix
                    or "#include <" in content
                    or re.search(r"(?i)\b(?:fragment|vertex)Shader\b", stmt_prefix)
                ):
                    kind = "shader_replace"

    if kind is None and _looks_like_glsl_body(content):
        kind = "glsl_signature"

    if kind is None:
        return None

    if stmt_prefix is None:
        stmt_prefix = _statement_prefix(masked, start)
    stage = _infer_inline_stage(stmt_prefix, comment, content)
    return InlineShaderBlock(
        source=content,
        start_line=tpl["start_line"],
        stage=stage,
        kind=kind,
    )


def extract_inline_glsl_blocks(
    source: str,
    *,
    _scanned: tuple[str, list[dict[str, Any]]] | None = None,
    is_jsx: bool = False,
) -> list[InlineShaderBlock]:
    masked, templates = (
        _scanned if _scanned is not None else _scan_js_ts(source, is_jsx=is_jsx)
    )
    blocks: list[InlineShaderBlock] = []
    for tpl in templates:
        block = _classify_template_block(source, masked, tpl)
        if block is not None:
            blocks.append(block)
    return blocks


def _trailing_ident(masked: str, end_pos: int) -> str:
    k = end_pos
    while k > 0 and masked[k - 1].isspace():
        k -= 1
    start = k
    while start > 0 and (
        masked[start - 1].isalnum() or masked[start - 1] in ("_", "$")
    ):
        start -= 1
    return masked[start:k]


def _has_ts_return_type_before_brace(
    masked: str,
    j: int,
    brace_open_for_close: dict[int, int],
    paren_open_for_close: dict[int, int],
) -> bool:
    """Detect TS return type annotations (including `{ ok: boolean }`) between `)` and `{`."""
    if masked[j] == ":":
        return False
    floor = max(0, j - _CLAUSE_WINDOW)
    k = j
    while k >= floor:
        ch = masked[k]
        if ch == "}" and k in brace_open_for_close:
            k = brace_open_for_close[k] - 1
            continue
        if ch in (";", "{", "="):
            return False
        if ch == ":":
            p = k - 1
            while p >= 0 and masked[p].isspace():
                p -= 1
            if p >= 0 and masked[p] == ")":
                lparen = paren_open_for_close.get(p, -1)
                if lparen < 0:
                    return False
                return _trailing_ident(masked, lparen) not in _CONTROL_KEYWORDS
        k -= 1
    return False


def _classify_brace_kind(
    masked: str,
    open_idx: int,
    brace_open_for_close: dict[int, int],
    paren_open_for_close: dict[int, int],
) -> str:
    j = open_idx - 1
    while j >= 0 and masked[j].isspace():
        j -= 1
    if j < 0:
        return "object"
    if j >= 1 and masked[j - 1 : j + 1] == "=>":
        return "func"

    win_start = max(0, j + 1 - _CLAUSE_WINDOW)
    clause_start = max(
        masked.rfind(";", win_start, j + 1),
        masked.rfind("{", win_start, j + 1),
        masked.rfind("}", win_start, j + 1),
        masked.rfind("=", win_start, j + 1),
    )
    clause = masked[max(win_start, clause_start + 1) : j + 1]
    if "class" in clause and re.search(r"\bclass\b", clause):
        return "class"

    if masked[j] != ")":
        word = _trailing_ident(masked, j + 1)
        if word in _CONTROL_BARE_KEYWORDS:
            return "control"
        if _has_ts_return_type_before_brace(
            masked, j, brace_open_for_close, paren_open_for_close
        ):
            return "func"
        return "object"

    lparen = paren_open_for_close.get(j, -1)
    if lparen < 0:
        return "object"
    if _trailing_ident(masked, lparen) in _CONTROL_KEYWORDS:
        return "control"
    return "func"


def _build_bracket_index(masked: str) -> _BracketIndex:
    """Build matched paren/brace maps in one O(N) pass; brace kinds are classified lazily."""
    paren_stack: list[int] = []
    paren_open_for_close: dict[int, int] = {}
    brace_stack: list[int] = []
    brace_end_for_open: dict[int, int] = {}
    brace_open_for_close: dict[int, int] = {}
    raw_spans: list[tuple[int, int]] = []

    for match in _BRACKET_RE.finditer(masked):
        i = match.start()
        ch = match.group(0)
        if ch == "(":
            paren_stack.append(i)
        elif ch == ")" and paren_stack:
            paren_open_for_close[i] = paren_stack.pop()
        elif ch == "{":
            brace_stack.append(i)
        elif ch == "}" and brace_stack:
            open_idx = brace_stack.pop()
            brace_end_for_open[open_idx] = i
            brace_open_for_close[i] = open_idx
            raw_spans.append((open_idx, i))

    return _BracketIndex(
        raw_spans=raw_spans,
        brace_end_for_open=brace_end_for_open,
        brace_open_for_close=brace_open_for_close,
        paren_open_for_close=paren_open_for_close,
        kind_cache={},
    )


def _span_kind(masked: str, bracket_idx: _BracketIndex, open_idx: int) -> str:
    cached = bracket_idx.kind_cache.get(open_idx)
    if cached is not None:
        return cached
    kind = _classify_brace_kind(
        masked,
        open_idx,
        bracket_idx.brace_open_for_close,
        bracket_idx.paren_open_for_close,
    )
    bracket_idx.kind_cache[open_idx] = kind
    return kind


def _scope_text_excluding_nested_funcs(
    masked: str,
    bracket_idx: _BracketIndex,
    scope_start: int,
    scope_end: int,
) -> str:
    nested = sorted(
        (s, e)
        for s, e in bracket_idx.raw_spans
        if s > scope_start
        and e < scope_end
        and _span_kind(masked, bracket_idx, s) in ("func", "class")
    )
    if not nested:
        return masked[scope_start:scope_end]
    parts: list[str] = []
    cursor = scope_start
    for s, e in nested:
        if s + 1 <= cursor:
            continue
        parts.append(masked[cursor : s + 1])
        parts.append(_blank_preserving_newlines(masked[s + 1 : e]))
        cursor = e
    parts.append(masked[cursor:scope_end])
    return "".join(parts)


def _find_enclosing_scope(
    masked: str, bracket_idx: _BracketIndex, pos: int
) -> tuple[int, int]:
    best: tuple[int, int] | None = None
    for s, e in bracket_idx.raw_spans:
        if s < pos < e and _span_kind(masked, bracket_idx, s) != "control":
            if best is None or (e - s) < (best[1] - best[0]):
                best = (s, e)
    return best if best is not None else (0, len(masked))


def _find_enclosing_class_scope(
    masked: str, bracket_idx: _BracketIndex, pos: int
) -> tuple[int, int] | None:
    best: tuple[int, int] | None = None
    for s, e in bracket_idx.raw_spans:
        if s < pos < e and _span_kind(masked, bracket_idx, s) == "class":
            if best is None or (e - s) < (best[1] - best[0]):
                best = (s, e)
    return best


def _normalize_target(expr: str) -> str:
    return re.sub(r"\s+", "", expr)


def _target_pattern(masked_target: str) -> str:
    parts = re.split(r"(\.|\[|\])", masked_target)
    out: list[str] = []
    for part in parts:
        if not part:
            continue
        if part == ".":
            out.append(r"\s*\.\s*")
        elif part == "[":
            out.append(r"\s*\[")
        elif part == "]":
            out.append(r"\]")
        elif part.isspace():
            out.append(r"\s+")
        else:
            out.append(re.escape(part))
    return "".join(out)


def _find_on_before_compile_hooks(source: str, masked: str) -> list[_ObcHook]:
    hooks: list[_ObcHook] = []
    for match in _OBC_WORD_RE.finditer(masked):
        pos = match.start()
        after = match.end()
        win_start = max(0, pos - _LOOKBACK_WINDOW)
        prefix = masked[win_start:pos]
        suffix = masked[after : after + _LOOKBACK_WINDOW]

        target_m = _OBC_TARGET_TAIL_RE.search(prefix)
        if target_m is not None:
            if _OBC_ASSIGN_RHS_RE.match(suffix):
                t_start = win_start + target_m.start("target")
                t_end = win_start + target_m.end("target")
                hooks.append(
                    _ObcHook(
                        pos=t_start,
                        raw_target=_normalize_target(source[t_start:t_end]),
                        masked_target=target_m.group("target").strip(),
                    )
                )
            continue

        if prefix.rstrip().endswith("."):
            continue
        if _OBC_PROP_RHS_RE.match(suffix) or _OBC_METHOD_RHS_RE.match(suffix):
            hooks.append(_ObcHook(pos=pos, raw_target=None, masked_target=None))
    return hooks


def _has_define_property_cache_key(
    scope_masked: str, scope_raw: str, raw_target: str | None
) -> bool:
    for match in re.finditer(r"\bObject\.defineProperty\s*\(", scope_masked):
        snippet = scope_raw[match.start() : match.start() + 180]
        if raw_target is not None:
            target_pat = _target_pattern(raw_target)
            if re.match(
                rf"Object\.defineProperty\s*\(\s*{target_pat}\s*,\s*['\"]customProgramCacheKey['\"]",
                snippet,
            ):
                return True
        elif re.match(
            r"Object\.defineProperty\s*\([^,]+,\s*['\"]customProgramCacheKey['\"]",
            snippet,
        ):
            return True
    return False


def _has_object_assign_cache_key(
    masked: str,
    bracket_idx: _BracketIndex,
    scope_start: int,
    scope_masked: str,
    scope_raw: str,
    raw_target: str,
    masked_target: str,
) -> bool:
    pat = _target_pattern(masked_target)
    assign_re = re.compile(rf"\bObject\.assign\s*\(\s*(?P<t>{pat})\s*,\s*\{{")
    for match in assign_re.finditer(scope_masked):
        t_start, t_end = match.span("t")
        if _normalize_target(scope_raw[t_start:t_end]) != raw_target:
            continue
        abs_open = scope_start + match.end() - 1
        abs_close = bracket_idx.brace_end_for_open.get(abs_open)
        if abs_close is None:
            continue
        obj_masked = _scope_text_excluding_nested_funcs(
            masked, bracket_idx, abs_open, abs_close + 1
        )
        if _UNBOUND_CACHE_KEY_RE.search(obj_masked):
            return True
    return False


def _has_named_target_cache_key(
    masked: str,
    bracket_idx: _BracketIndex,
    scope_start: int,
    scope_masked: str,
    scope_raw: str,
    hook: _ObcHook,
) -> bool:
    assert hook.raw_target is not None and hook.masked_target is not None
    pat = _target_pattern(hook.masked_target)
    direct_re = re.compile(
        rf"(?<![A-Za-z0-9_$])(?P<t>{pat})\s*\.\s*customProgramCacheKey\s*=\s*(?!=)(?!null\b|undefined\b)"
    )
    for match in direct_re.finditer(scope_masked):
        t_start, t_end = match.span("t")
        if _normalize_target(scope_raw[t_start:t_end]) == hook.raw_target:
            return True
    if _has_define_property_cache_key(scope_masked, scope_raw, hook.raw_target):
        return True
    if _has_object_assign_cache_key(
        masked,
        bracket_idx,
        scope_start,
        scope_masked,
        scope_raw,
        hook.raw_target,
        hook.masked_target,
    ):
        return True
    if hook.raw_target == "this":
        class_scope = _find_enclosing_class_scope(masked, bracket_idx, hook.pos)
        if class_scope is not None:
            cs, ce = class_scope
            class_masked = _scope_text_excluding_nested_funcs(
                masked, bracket_idx, cs, ce
            )
            if _UNBOUND_CACHE_KEY_RE.search(class_masked):
                return True
    return False


def _lint_on_before_compile(
    path: Path, source: str, masked: str
) -> list[dict[str, Any]]:
    hooks = _find_on_before_compile_hooks(source, masked)
    if not hooks:
        return []
    bracket_idx = _build_bracket_index(masked)
    newline_offsets = _build_newline_index(source)
    hooks_by_scope: dict[tuple[int, int], list[_ObcHook]] = {}
    for hook in hooks:
        scope = _find_enclosing_scope(masked, bracket_idx, hook.pos)
        hooks_by_scope.setdefault(scope, []).append(hook)

    findings: list[dict[str, Any]] = []
    for (scope_start, scope_end), scope_hooks in hooks_by_scope.items():
        scope_masked = _scope_text_excluding_nested_funcs(
            masked, bracket_idx, scope_start, scope_end
        )
        scope_raw = source[scope_start:scope_end]
        for hook in scope_hooks:
            if hook.raw_target is not None:
                ok = _has_named_target_cache_key(
                    masked, bracket_idx, scope_start, scope_masked, scope_raw, hook
                )
            else:
                ok = bool(_UNBOUND_CACHE_KEY_RE.search(scope_masked)) or (
                    _has_define_property_cache_key(scope_masked, scope_raw, None)
                )
            if not ok:
                label = (
                    f"{hook.raw_target}.onBeforeCompile"
                    if hook.raw_target
                    else "onBeforeCompile"
                )
                findings.append(
                    _make_finding(
                        "THREEJS_MISSING_PROGRAM_CACHE_KEY",
                        "HIGH",
                        path,
                        _line_from_index(newline_offsets, hook.pos),
                        f"Three.js '{label}' hook defined without a matching 'customProgramCacheKey' in the same scope.",
                        "Set 'material.customProgramCacheKey = () => \"<stable-unique-key>\"' (or override customProgramCacheKey()) alongside onBeforeCompile to prevent shader cache collisions and redundant recompiles.",
                    )
                )
    return findings


def lint_js_ts_shader_source(path: Path, source: str) -> list[dict[str, Any]]:
    is_jsx = _is_jsx_file(path)
    scanned = _scan_js_ts(source, is_jsx=is_jsx)
    masked, _ = scanned
    findings: list[dict[str, Any]] = []
    for block in extract_inline_glsl_blocks(source, _scanned=scanned, is_jsx=is_jsx):
        findings.extend(
            lint_shader_source(
                path,
                block.source,
                ext_override=block.stage,
                base_line=block.start_line,
            )
        )
    findings.extend(_lint_on_before_compile(path, source, masked))
    findings.sort(key=lambda item: (item.get("line", 0), item["code"]))
    return findings


def _js_ts_has_shader_signal(source: str, *, is_jsx: bool = False) -> bool:
    if not _QUICK_JS_SHADER_HINT_RE.search(source):
        return False
    scanned = _scan_js_ts(source, is_jsx=is_jsx)
    masked, _ = scanned
    if _find_on_before_compile_hooks(source, masked):
        return True
    return bool(extract_inline_glsl_blocks(source, _scanned=scanned, is_jsx=is_jsx))


def _find_godot_project_root(shader_path: Path) -> Path | None:
    resolved = shader_path.resolve()
    for parent in (resolved.parent, *resolved.parents):
        if (parent / "project.godot").is_file():
            return parent
    return None


def _run_native_compiler(
    path: Path,
    source: str,
    tools: dict[str, str | None],
    godot_checked: dict[Path, dict[str, Any]],
) -> dict[str, Any]:
    ext = path.suffix.lower()
    if _is_js_ts_file(path):
        return {
            "status": "UNVERIFIED_NO_STANDALONE_COMPILER",
            "tool": None,
            "detail": "Inline JS/TS shader module; static lint only.",
        }
    safe_path = str(path.resolve())
    if ext in (".vert", ".frag", ".comp"):
        binary = tools.get("glslangValidator")
        if not binary:
            return {"status": "UNVERIFIED_TOOL_UNAVAILABLE", "tool": "glslangValidator"}
        is_vulkan = bool(
            re.search(r"\blayout\s*\([^)]*\bset\s*=|\bsubpassInput\b", source)
        )
        cmd = [binary, "-V", safe_path] if is_vulkan else [binary, safe_path]
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=30, check=False
        )
        return {
            "status": "PASS" if proc.returncode == 0 else "FAIL",
            "tool": "glslangValidator",
            "mode": "vulkan" if is_vulkan else "opengl-webgl",
            "exit_code": proc.returncode,
            "stderr": (proc.stdout + proc.stderr).strip()[:1000],
        }
    if ext == ".wgsl":
        binary = tools.get("naga")
        if not binary:
            return {"status": "UNVERIFIED_TOOL_UNAVAILABLE", "tool": "naga"}
        proc = subprocess.run(
            [binary, safe_path], capture_output=True, text=True, timeout=30, check=False
        )
        return {
            "status": "PASS" if proc.returncode == 0 else "FAIL",
            "tool": "naga",
            "exit_code": proc.returncode,
            "stderr": (proc.stdout + proc.stderr).strip()[:1000],
        }
    if ext == ".gdshader":
        binary = tools.get("godot")
        if not binary:
            return {"status": "UNVERIFIED_TOOL_UNAVAILABLE", "tool": "godot"}
        project_root = _find_godot_project_root(path)
        if project_root is None:
            return {
                "status": "UNVERIFIED_NO_GODOT_PROJECT",
                "tool": "godot",
                "detail": "Standalone .gdshader outside a project.godot root; static lint only.",
            }
        if project_root not in godot_checked:
            proc = subprocess.run(
                [
                    binary,
                    "--headless",
                    "--path",
                    str(project_root),
                    "--import",
                    "--quit",
                ],
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            combined = (proc.stdout + "\n" + proc.stderr).strip()
            has_shader_err = "SHADER ERROR" in combined or proc.returncode != 0
            godot_checked[project_root] = {
                "status": "FAIL" if has_shader_err else "PASS",
                "tool": "godot",
                "project_root": str(project_root),
                "exit_code": proc.returncode,
                "stderr": combined[:1000],
            }
        return dict(godot_checked[project_root])
    return {"status": "UNVERIFIED_NO_STANDALONE_COMPILER", "tool": None}


def _file_exceeds_js_cap(path: Path) -> bool:
    try:
        return path.stat().st_size > MAX_JS_TS_BYTES
    except OSError:
        return True


def _collect_from_dir(target: Path) -> tuple[list[Path], list[str]]:
    found: list[Path] = []
    skipped_oversized: list[str] = []
    for p in sorted(target.rglob("*")):
        if not p.is_file():
            continue
        rel_parts = p.relative_to(target).parts[:-1]
        if any(part in IGNORED_SCAN_DIRS for part in rel_parts):
            continue
        if p.suffix.lower() in SHADER_EXTENSIONS:
            found.append(p)
        elif _is_js_ts_file(p):
            if _file_exceeds_js_cap(p):
                skipped_oversized.append(str(p))
                continue
            if _is_glsl_js_module(p):
                found.append(p)
            else:
                source = p.read_text(encoding="utf-8", errors="replace")
                if _js_ts_has_shader_signal(source, is_jsx=_is_jsx_file(p)):
                    found.append(p)
    return found, skipped_oversized


def collect_shader_files(targets: list[Path]) -> tuple[list[Path], list[str]]:
    files, missing, _, _ = _collect_shader_targets(targets)
    return files, missing


def _collect_shader_targets(
    targets: list[Path],
) -> tuple[list[Path], list[str], list[str], list[str]]:
    files: list[Path] = []
    missing: list[str] = []
    oversized_explicit: list[str] = []
    skipped_oversized: list[str] = []
    for target in targets:
        if not target.exists():
            missing.append(str(target))
            continue
        if target.is_file():
            if target.suffix.lower() in SHADER_EXTENSIONS:
                files.append(target)
            elif _is_js_ts_file(target):
                if _file_exceeds_js_cap(target):
                    oversized_explicit.append(str(target))
                else:
                    files.append(target)
        elif target.is_dir():
            dir_files, dir_skipped = _collect_from_dir(target)
            files.extend(dir_files)
            skipped_oversized.extend(dir_skipped)
    return files, missing, oversized_explicit, skipped_oversized


def _error_report(tools: dict[str, str | None], message: str) -> dict[str, Any]:
    return {
        "schema_version": "shader-validation/v1",
        "status": "ERROR",
        "error": message,
        "tools": tools,
        "files_checked": 0,
        "findings": [],
        "compiler_checks": [],
    }


def validate_paths(
    targets: list[Path], *, run_compilers: bool = True
) -> dict[str, Any]:
    tools = detect_tools()
    files, missing, oversized_explicit, skipped_oversized = _collect_shader_targets(
        targets
    )
    if missing:
        return _error_report(tools, f"target path(s) not found: {', '.join(missing)}")
    if oversized_explicit:
        return _error_report(
            tools,
            f"JS/TS target(s) exceed {MAX_JS_TS_BYTES} byte safety cap: "
            f"{', '.join(oversized_explicit)}",
        )
    if not files:
        return _error_report(tools, "no supported shader files found in target path(s)")

    all_findings: list[dict[str, Any]] = []
    compiler_results: list[dict[str, Any]] = []
    godot_checked: dict[Path, dict[str, Any]] = {}

    for path in files:
        source = path.read_text(encoding="utf-8", errors="replace")
        if _is_js_ts_file(path):
            all_findings.extend(lint_js_ts_shader_source(path, source))
        else:
            all_findings.extend(lint_shader_source(path, source))
        if run_compilers:
            comp = _run_native_compiler(path, source, tools, godot_checked)
            comp["file"] = str(path)
            compiler_results.append(comp)
            if comp["status"] == "FAIL":
                all_findings.append(
                    {
                        "code": "SHADER_COMPILE_ERROR",
                        "severity": "HIGH",
                        "file": str(path),
                        "detail": comp.get("stderr")
                        or "Native shader compiler returned non-zero exit.",
                        "fix": "Resolve compiler diagnostics and re-run validate-shaders.py.",
                    }
                )

    severities = {f["severity"] for f in all_findings}
    if "CRITICAL" in severities or "HIGH" in severities:
        status = "FAIL"
    elif "MEDIUM" in severities:
        status = "WARN"
    else:
        status = "PASS"

    report: dict[str, Any] = {
        "schema_version": "shader-validation/v1",
        "status": status,
        "tools": tools,
        "files_checked": len(files),
        "findings": all_findings,
        "compiler_checks": compiler_results,
    }
    if skipped_oversized:
        report["skipped_oversized_files"] = skipped_oversized
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "targets", nargs="*", type=Path, help="Shader files or directories"
    )
    parser.add_argument(
        "--check-tools",
        action="store_true",
        help="Report installed shader compilers and exit",
    )
    parser.add_argument(
        "--static-only",
        action="store_true",
        help="Run static anti-slop rules without invoking native compilers",
    )
    args = parser.parse_args(argv)

    if args.check_tools:
        print(
            json.dumps(
                {"schema_version": "shader-validation/v1", "tools": detect_tools()},
                indent=2,
            )
        )
        return 0

    if not args.targets:
        parser.error("provide at least one shader file/directory or --check-tools")

    report = validate_paths(args.targets, run_compilers=not args.static_only)
    print(json.dumps(report, indent=2))
    if report["status"] == "ERROR":
        return 2
    return 0 if report["status"] in ("PASS", "WARN") else 1


if __name__ == "__main__":
    raise SystemExit(main())
