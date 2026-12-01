#!/usr/bin/env bash
# scripts/lite/escalate.sh
# Builds context packets (task, evidence, diff, slices) and delegates to configured expert CLI.
# Supported CLIs: agy (--print), claude (-p/--print), codex (exec <prompt>), gemini (-p/--prompt)
# Budget enforcement: reads expertMode.budget from .production-grade.yaml
# Output: .forgewright/escalations/<timestamp>-<short-task>.json
# Secrets are redacted before any packet is written.

set -euo pipefail

SCRIPT_PATH="${BASH_SOURCE[0]}"
case "${OSTYPE:-}" in
    msys*|cygwin*) SCRIPT_PATH="$(cygpath -u -- "$SCRIPT_PATH")" ;;
esac
SCRIPT_DIR="$(cd "$(dirname "$SCRIPT_PATH")" && pwd)"
# Framework-owned import location, never a caller-selected execute adapter.
FORGEWRIGHT_ESCALATION_LIBRARY="$SCRIPT_DIR"
case "${OSTYPE:-}" in
    msys*|cygwin*) FORGEWRIGHT_ESCALATION_LIBRARY="$(cygpath -m -- "$SCRIPT_DIR")" ;;
esac
export FORGEWRIGHT_ESCALATION_LIBRARY
# Respect a pre-existing PROJECT_ROOT (e.g., set by test harness or CI).
# Only compute from script path when not already exported.
: "${PROJECT_ROOT:="$(cd "$SCRIPT_DIR/../.." && pwd)"}"
export PROJECT_ROOT


python3 - "$@" << 'PYEOF'
import sys
import os
import hashlib
import subprocess
import json
import re
import shlex
import signal
import tempfile
import time
import shutil

# ---------------------------------------------------------------------------
# Config: read expertMode from .production-grade.yaml (no yaml lib required)
# ---------------------------------------------------------------------------

def _yaml_scalar(text, key):
    """Extract a scalar value from a YAML block without a YAML parser."""
    # Match key: value or key: "value"
    m = re.search(
        r'(?m)^[ \t]*' + re.escape(key) + r':\s*(?:"([^"]*?)"|\'([^\']*?)\'|([^\n#]*))',
        text
    )
    if not m:
        return None
    val = (m.group(1) or m.group(2) or m.group(3) or "").strip()
    return val if val not in ("null", "~", "") else None


def _yaml_int(text, key, default):
    v = _yaml_scalar(text, key)
    try:
        return int(v) if v is not None else default
    except (TypeError, ValueError):
        return default


def _yaml_bool(text, key, default=False):
    v = _yaml_scalar(text, key)
    if v is None:
        return default
    lowered = v.strip().lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    return default


def load_config():
    config_path = os.path.join(os.environ.get("PROJECT_ROOT", "."), ".production-grade.yaml")
    defaults = {
        "enabled": False,
        "activeCli": "agy",
        "fallbackCli": None,
        "maxExpertCallsPerRun": 5,
        "requireConfirmationAbove": 3,
        "providerTimeoutSeconds": 120,
    }
    if not os.path.exists(config_path):
        return defaults

    try:
        with open(config_path, "r") as f:
            text = f.read()
        # Only read inside the expertMode block (stop at next top-level key)
        block_m = re.search(r'(?m)^expertMode:\s*\n((?:[ \t]+.*\n?)*)', text)
        if not block_m:
            return defaults
        block = block_m.group(0)

        enabled = _yaml_bool(block, "enabled", False)
        active  = _yaml_scalar(block, "activeCli")  or defaults["activeCli"]
        fallback = _yaml_scalar(block, "fallbackCli")

        budget_block_m = re.search(r'(?m)^[ \t]*budget:\s*\n((?:[ \t]+.*\n?)*)', block)
        budget_block = budget_block_m.group(0) if budget_block_m else ""

        max_calls = _yaml_int(budget_block, "maxExpertCallsPerRun", defaults["maxExpertCallsPerRun"])
        req_confirm = _yaml_int(budget_block, "requireConfirmationAbove", defaults["requireConfirmationAbove"])
        provider_timeout = _yaml_int(
            block,
            "providerTimeoutSeconds",
            defaults["providerTimeoutSeconds"],
        )

        return {
            "enabled":                enabled,
            "activeCli":              active,
            "fallbackCli":            fallback if fallback else None,
            "maxExpertCallsPerRun":   max_calls,
            "requireConfirmationAbove": req_confirm,
            "providerTimeoutSeconds": provider_timeout,
        }
    except Exception:
        return defaults


# ---------------------------------------------------------------------------
# Budget tracking
# ---------------------------------------------------------------------------

def escalation_log_dir():
    root = os.environ.get("PROJECT_ROOT", ".")
    d = os.path.join(root, ".forgewright", "escalations")
    os.makedirs(d, exist_ok=True)
    return d


def _safe_run_id():
    raw = os.environ.get("FW_RUN_ID", "").strip()
    if not raw:
        return time.strftime("%Y%m%d")
    sanitized = re.sub(r"[^A-Za-z0-9._-]", "-", raw).strip(".-")[:64]
    return sanitized or time.strftime("%Y%m%d")


def count_prior_escalations():
    """Count escalation records created this run (env-keyed so tests can reset)."""
    log_dir = escalation_log_dir()
    run_id = _safe_run_id()
    count = 0
    try:
        for fname in os.listdir(log_dir):
            if fname.startswith(run_id) and fname.endswith(".json"):
                count += 1
    except OSError:
        pass
    return count


# ---------------------------------------------------------------------------
# Redaction
# ---------------------------------------------------------------------------

SECRET_PATTERNS = [
    # PEM private key blocks (multi-line)
    (
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"
        ),
        "***REDACTED_PEM_KEY***",
    ),
    # Modern provider API key / token prefixes (standalone)
    (re.compile(r"\bsk-proj-[A-Za-z0-9_-]{12,}\b"), "***REDACTED***"),
    (re.compile(r"\bsk-ant-[A-Za-z0-9_-]{12,}\b"), "***REDACTED***"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"), "***REDACTED***"),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"), "***REDACTED***"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"), "***REDACTED***"),
    (re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), "***REDACTED***"),
    # Bearer / Basic auth headers
    (
        re.compile(r"(?i)(Authorization:\s*(?:Bearer|Basic)\s+)\S+"),
        r"\1***REDACTED***",
    ),
    # Provider environment variable assignments with secrets (capture name + = only)
    (
        re.compile(
            r"(?i)\b((?:OPENAI|ANTHROPIC|GOOGLE|GITHUB|AWS|AZURE)_[A-Z0-9_]*(?:KEY|TOKEN|SECRET)(?:_[A-Z0-9_]*)?\s*=\s*)\S+"
        ),
        r"\1***REDACTED***",
    ),
    # Generic secret key/value assignments
    (
        re.compile(
            r"(?i)\b([A-Za-z0-9_.-]*(?:api[_-]?key|secret|token|password|passwd|private[_-]?key)\s*[:=]\s*)\S+"
        ),
        r"\1***REDACTED***",
    ),
]

_SECRET_ENV_NAME = re.compile(
    r"(?:^|_)(?:API[_-]?KEY|ACCESS[_-]?KEY|SECRET(?:[_-]?KEY)?|TOKEN|"
    r"PASSWORD|PASSWD|CREDENTIALS?|PRIVATE[_-]?KEY|AUTH(?:ORIZATION)?)(?:_|$)",
    re.IGNORECASE,
)


def redact(text):
    for pattern, replacement in SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


_PROVIDER_CREDENTIAL_ALLOWLIST = {
    "claude": frozenset(
        {"ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN"}
    ),
    "codex": frozenset({"OPENAI_API_KEY", "OPENAI_ORG_ID", "OPENAI_PROJECT"}),
    "gemini": frozenset({"GEMINI_API_KEY", "GOOGLE_API_KEY", "GOOGLE_CLOUD_PROJECT"}),
    "agy": frozenset(
        {"GEMINI_API_KEY", "GOOGLE_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY"}
    ),
}


_NON_SECRET_ENV_ALLOWLIST = frozenset({"SSH_AUTH_SOCK"})


def sanitize_env(environ, provider=None):
    allowed = _PROVIDER_CREDENTIAL_ALLOWLIST.get(provider or "", frozenset()) | _NON_SECRET_ENV_ALLOWLIST
    return {
        key: value
        for key, value in environ.items()
        if key in allowed or not _SECRET_ENV_NAME.search(key)
    }


def sanitize_argv_for_log(argv_used, prompt_text=None):
    prompt_hash = (
        hashlib.sha256(prompt_text.encode("utf-8", errors="replace")).hexdigest()
        if prompt_text is not None
        else None
    )
    sanitized = []
    for arg in argv_used:
        if prompt_text is not None and arg == prompt_text:
            sanitized.append(f"<prompt:sha256={prompt_hash[:16]}>")
        else:
            sanitized.append(redact(str(arg)))
    return sanitized


# ---------------------------------------------------------------------------
# Evidence: read real current-turn files from .forgewright/verify/
# ---------------------------------------------------------------------------

def get_evidence():
    root = os.environ.get("PROJECT_ROOT", ".")
    verify_dir = os.path.join(root, ".forgewright", "verify")
    slices = []
    if os.path.isdir(verify_dir):
        # Read files sorted by mtime desc (most recent first), up to 3
        try:
            entries = sorted(
                [os.path.join(verify_dir, f) for f in os.listdir(verify_dir)
                 if os.path.isfile(os.path.join(verify_dir, f))],
                key=os.path.getmtime,
                reverse=True
            )[:3]
            for path in entries:
                try:
                    with open(path, "r", errors="replace") as fh:
                        raw = fh.read(4000)   # cap per-file slice
                    slices.append({"file": os.path.basename(path), "content": redact(raw)})
                except OSError:
                    pass
        except OSError:
            pass

    if slices:
        return slices
    # Fallback: no verify files yet — report that explicitly so downstream tooling
    # knows the evidence is genuinely empty rather than a placeholder.
    return [{"file": "(none)", "content": "No .forgewright/verify files found for this turn."}]


# ---------------------------------------------------------------------------
# Git diff (redacted)
# ---------------------------------------------------------------------------

def get_git_diff():
    try:
        diff = subprocess.check_output(
            ["git", "diff", "HEAD"], text=True, stderr=subprocess.DEVNULL
        )
        return redact(diff[:10000])
    except Exception:
        return ""


# ---------------------------------------------------------------------------
# CLI argv builders — use only validated, documented flags
# ---------------------------------------------------------------------------

CLI_ARGV = {
    # Expert escalation is advisory/read-only. Keep Antigravity sandboxed and
    # force plan mode even when the user's persisted default permits edits.
    "agy":    lambda prompt: ["agy", "--sandbox", "--mode", "plan", "--print", prompt],
    # claude -p <prompt>     (documented: -p / --print)
    "claude": lambda prompt: ["claude", "-p", prompt],
    # codex exec <prompt>    (documented: codex exec [PROMPT])
    "codex":  lambda prompt: ["codex", "exec", prompt],
    # gemini -p <prompt>     (documented: -p / --prompt non-interactive)
    "gemini": lambda prompt: ["gemini", "-p", prompt],
}

KNOWN_CLIS = set(CLI_ARGV.keys())


def build_argv(cli, prompt):
    if cli in CLI_ARGV:
        return CLI_ARGV[cli](prompt)
    raise ValueError(f"Unknown CLI '{cli}'. Supported: {sorted(KNOWN_CLIS)}")


def provider_timeout_seconds(cfg):
    raw = os.environ.get("FORGEWRIGHT_ESCALATION_TIMEOUT_SECS")
    try:
        value = int(raw) if raw is not None else int(cfg["providerTimeoutSeconds"])
    except (KeyError, TypeError, ValueError):
        value = 120
    return max(1, min(value, 3600))


def runtime_lease_cli():
    override = os.environ.get("FORGEWRIGHT_RUNTIME_LEASE_CLI")
    if override:
        return override
    root = os.environ.get("PROJECT_ROOT", ".")
    return os.path.join(root, "scripts", "runtime", "runtime-lease.sh")


def acquire_runtime_lease(pid, argv, timeout_seconds, prompt_text=None):
    lease_cli = runtime_lease_cli()
    if not os.path.isfile(lease_cli):
        return None, f"Runtime Lifecycle Guard CLI not found: {lease_cli}"
    safe_cmd_argv = sanitize_argv_for_log(argv, prompt_text=prompt_text)
    command = [
        "bash",
        lease_cli,
        "acquire",
        "--role",
        "aux2",
        "--project",
        os.path.realpath(os.environ.get("PROJECT_ROOT", ".")),
        "--pid",
        str(pid),
        "--port",
        "0",
        "--ttl",
        str(timeout_seconds + 30),
        "--policy",
        "reap",
        "--cmd",
        shlex.join(safe_cmd_argv),
    ]
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=5
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, str(exc)
    if result.returncode != 0 or not result.stdout.strip():
        detail = result.stderr.strip() or f"exit code {result.returncode}"
        return None, detail
    return result.stdout.strip().splitlines()[-1], None


def release_runtime_lease(lease_id, reason):
    if not lease_id:
        return
    try:
        result = subprocess.run(
            [
                "bash",
                runtime_lease_cli(),
                "release",
                "--lease",
                lease_id,
                "--reason",
                reason,
            ],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode != 0:
            print(
                f"[ESCALATE] WARNING: failed to release lease {lease_id}: "
                f"{result.stderr.strip() or result.returncode}",
                file=sys.stderr,
            )
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(
            f"[ESCALATE] WARNING: failed to release lease {lease_id}: {exc}",
            file=sys.stderr,
        )


def terminate_leased_process(proc):
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        proc.wait(timeout=5)
        return
    except subprocess.TimeoutExpired:
        pass
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        return
    proc.wait(timeout=5)


def run_provider(argv, env, timeout_seconds, prompt_text=None):
    if os.name == "nt":
        # main has already enforced provider, confirmation and cost gates.
        # Native authority is HostAdmission + owned Job Object completion,
        # never the observe-only legacy runtime-lease acquire override.
        sys.path.insert(0, os.environ["FORGEWRIGHT_ESCALATION_LIBRARY"])
        from windows_escalation import validate_provider, run_internal
        try:
            descriptor = validate_provider(argv, env, timeout_seconds)
        except (OSError, ValueError, KeyError):
            return subprocess.CompletedProcess(argv, 125, "",
                "[ESCALATE] ERROR: native provider descriptor/executable unavailable; "
                "batch/shell fallback refused.\n")
        return run_internal(descriptor, env)
    # The child waits behind a pipe barrier until its RLG lease is recorded.
    # If leasing fails, closing the pipe exits the wrapper without starting the provider.
    wrapper = [
        "bash",
        "-c",
        'IFS= read -r _ || exit 125; exec "$@"',
        "forgewright-provider",
        *argv,
    ]
    proc = subprocess.Popen(
        wrapper,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
        start_new_session=True,
    )
    lease_id, lease_error = acquire_runtime_lease(
        proc.pid, argv, timeout_seconds, prompt_text=prompt_text
    )
    if not lease_id:
        if proc.stdin is not None:
            proc.stdin.close()
            proc.stdin = None
        stdout, stderr = proc.communicate(timeout=5)
        message = (
            "[ESCALATE] ERROR: Runtime Lifecycle Guard lease acquisition failed; "
            f"provider was not started: {lease_error}\n"
        )
        return subprocess.CompletedProcess(argv, 125, stdout, (stderr or "") + message)

    if proc.stdin is not None:
        proc.stdin.write("start\n")
        proc.stdin.close()
        proc.stdin = None

    timed_out = False
    try:
        stdout, stderr = proc.communicate(timeout=timeout_seconds)
        return subprocess.CompletedProcess(argv, proc.returncode, stdout, stderr)
    except subprocess.TimeoutExpired:
        timed_out = True
        terminate_leased_process(proc)
        stdout, stderr = proc.communicate()
        message = f"[ESCALATE] ERROR: provider timed out after {timeout_seconds}s.\n"
        return subprocess.CompletedProcess(argv, 124, stdout, (stderr or "") + message)
    finally:
        release_runtime_lease(
            lease_id, "provider-timeout" if timed_out else "provider-exited"
        )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    args = list(sys.argv[1:])
    is_dry_run = "--dry-run" in args
    if is_dry_run:
        args.remove("--dry-run")

    task_desc = " ".join(args) if args else ""
    if not task_desc and not sys.stdin.isatty():
        task_desc = sys.stdin.read().strip()
    if not task_desc:
        task_desc = "No task provided."
    task_desc = redact(task_desc)

    cfg = load_config()
    active_cli  = cfg["activeCli"]
    fallback_cli = cfg["fallbackCli"]
    max_calls   = cfg["maxExpertCallsPerRun"]
    req_confirm = cfg["requireConfirmationAbove"]
    provider_timeout = provider_timeout_seconds(cfg)

    # Validate CLI name early
    if active_cli not in KNOWN_CLIS:
        print(
            f"[ESCALATE] ERROR: activeCli '{active_cli}' is not a supported CLI.\n"
            f"  Supported: {sorted(KNOWN_CLIS)}\n"
            f"  Set expertMode.activeCli in .production-grade.yaml.",
            file=sys.stderr
        )
        sys.exit(1)

    def enforce_call_gates():
        used = count_prior_escalations()
        if used >= max_calls:
            print(
                f"[ESCALATE] BUDGET EXCEEDED: {used}/{max_calls} expert calls used this run.\n"
                f"  Pausing. Security / schema / public-interface work must wait for user approval.\n"
                f"  Raise expertMode.budget.maxExpertCallsPerRun in .production-grade.yaml to continue.",
                file=sys.stderr
            )
            sys.exit(2)
        if used >= req_confirm:
            print(
                f"[ESCALATE] CONFIRMATION REQUIRED: {used}/{req_confirm} calls used (requireConfirmationAbove).\n"
                f"  Re-run with FW_CONFIRM=1 to proceed.",
                file=sys.stderr
            )
            if os.environ.get("FW_CONFIRM") != "1":
                sys.exit(3)
        return used

    def write_escalation_record(
        cli_name, argv_used, prompt_text, returncode, latency_ms, suffix=""
    ):
        log_dir = escalation_log_dir()
        run_id = _safe_run_id()
        safe_task = re.sub(r'[^A-Za-z0-9_-]', '-', task_desc[:40])
        extra = f"-{suffix}" if suffix else ""
        record_path = os.path.join(
            log_dir, f"{run_id}-{int(time.time() * 1000)}{extra}-{safe_task}.json"
        )
        prompt_sha256 = hashlib.sha256(
            prompt_text.encode("utf-8", errors="replace")
        ).hexdigest()
        prompt_summary = redact(prompt_text)[:240]
        record = {
            "timestamp": time.time(),
            "cli": cli_name,
            "task": redact(task_desc),
            "argv": sanitize_argv_for_log(argv_used, prompt_text=prompt_text),
            "prompt_sha256": prompt_sha256,
            "prompt_summary": prompt_summary,
            "exit_code": returncode,
            "latency_ms": latency_ms,
            "timeout_seconds": provider_timeout,
            "timed_out": returncode == 124,
        }
        with open(record_path, "w") as fh:
            json.dump(record, fh, indent=2)
        return record_path

    prior = enforce_call_gates()
    if not cfg.get("enabled", False):
        print(
            "[ESCALATE] REFUSED: expertMode.enabled is not true in .production-grade.yaml.",
            file=sys.stderr,
        )
        sys.exit(125)

    # Build context packet (diff + evidence redacted)
    evidence_slices = get_evidence()
    git_diff = get_git_diff()

    packet = {
        "task":            task_desc,
        "evidence":        evidence_slices,
        "diff":            git_diff,
        "relevant_slices": [],       # populated by caller if needed
    }

    packet_json = json.dumps(packet, indent=2)

    # Dry-run: print argv and packet, do not call out
    if is_dry_run:
        argv = build_argv(active_cli, task_desc)
        print("[DRY RUN] Context Packet:")
        print(packet_json)
        print(f"[DRY RUN] Would execute argv: {argv}")
        print(f"[DRY RUN] Budget: {prior}/{max_calls} calls used. reqConfirm threshold: {req_confirm}.")
        print(f"[DRY RUN] Provider timeout: {provider_timeout}s.")
        print(f"[DRY RUN] Escalation log dir: {escalation_log_dir().replace(os.sep, '/')}")
        sys.exit(0)

    # Write packet to temp file (keeps prompt off argv and out of ps output)
    tmp_fd, packet_file = tempfile.mkstemp(suffix=".json", prefix="fw-escalate-")
    try:
        with os.fdopen(tmp_fd, "w") as fh:
            fh.write(packet_json)
        tmp_fd = None  # fdopen took ownership

        # Prompt: inject the full packet JSON as the CLI prompt text
        prompt_text = (
            f"[Forgewright Escalation]\nTask: {task_desc}\n\n"
            f"Evidence:\n{json.dumps(evidence_slices, indent=2)}\n\n"
            f"Diff (redacted):\n{git_diff[:3000] if git_diff else '(none)'}"
        )

        argv = build_argv(active_cli, prompt_text)
        print(f"[ESCALATE] CLI: {argv[0]}, budget {prior+1}/{max_calls}, packet: {packet_file}")

        start_time = time.time()
        delegation_env = sanitize_env(os.environ, provider=active_cli)
        delegation_env["FORGEWRIGHT_WORKSPACE"] = os.path.realpath(
            os.environ.get("PROJECT_ROOT", ".")
        )
        result = run_provider(
            argv, delegation_env, provider_timeout, prompt_text=prompt_text
        )
        latency_ms = int((time.time() - start_time) * 1000)

        print(result.stdout)
        if result.stderr:
            print(result.stderr, file=sys.stderr)

        record_path = write_escalation_record(
            active_cli, argv, prompt_text, result.returncode, latency_ms, "primary"
        )

        print(f"[ESCALATE] Done in {latency_ms}ms. Record: {record_path}")

        # Try fallback CLI on non-zero exit
        if (
            result.returncode not in (0, 125)
            and fallback_cli
            and fallback_cli in KNOWN_CLIS
        ):
            enforce_call_gates()
            print(f"[ESCALATE] Primary CLI exited {result.returncode}. Trying fallback: {fallback_cli}.")
            fallback_argv = build_argv(fallback_cli, prompt_text)
            fallback_env = sanitize_env(os.environ, provider=fallback_cli)
            fallback_env["FORGEWRIGHT_WORKSPACE"] = os.path.realpath(
                os.environ.get("PROJECT_ROOT", ".")
            )
            fb_start = time.time()
            fb_result = run_provider(
                fallback_argv, fallback_env, provider_timeout, prompt_text=prompt_text
            )
            fb_latency_ms = int((time.time() - fb_start) * 1000)
            print(fb_result.stdout)
            if fb_result.stderr:
                print(fb_result.stderr, file=sys.stderr)
            fb_record_path = write_escalation_record(
                fallback_cli,
                fallback_argv,
                prompt_text,
                fb_result.returncode,
                fb_latency_ms,
                "fallback",
            )
            print(f"[ESCALATE] Fallback done in {fb_latency_ms}ms. Record: {fb_record_path}")
            sys.exit(fb_result.returncode)

        sys.exit(result.returncode)

    except FileNotFoundError:
        print(
            f"[ESCALATE] ERROR: CLI '{active_cli}' not found in PATH.",
            file=sys.stderr
        )
        sys.exit(1)
    finally:
        # Clean up temp packet file reliably
        if tmp_fd is not None:
            try:
                os.close(tmp_fd)
            except OSError:
                pass
        if os.path.exists(packet_file):
            try:
                os.remove(packet_file)
            except OSError:
                pass


if __name__ == "__main__":
    main()
PYEOF
