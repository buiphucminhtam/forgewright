import json
import os
import subprocess
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
ESCALATE = ROOT / "scripts" / "lite" / "escalate.sh"


def _write_executable(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
    path.chmod(0o755)


def _base_project(
    tmp_path: Path, *, enabled: bool = True
) -> tuple[Path, Path, dict[str, str]]:
    project = tmp_path / "project"
    project.mkdir()
    enabled_str = "true" if enabled else "false"
    (project / ".production-grade.yaml").write_text(
        f"""expertMode:
  enabled: {enabled_str}
  activeCli: "codex"
  fallbackCli: null
  budget:
    maxExpertCallsPerRun: 12
    requireConfirmationAbove: 3
""",
        encoding="utf-8",
    )

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    lease_log = tmp_path / "lease.log"
    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{fake_bin}:{env['PATH']}",
            "PROJECT_ROOT": str(project),
            "FORGEWRIGHT_ESCALATION_TIMEOUT_SECS": "1",
            "FORGEWRIGHT_RUNTIME_LEASE_CLI": str(fake_bin / "runtime-lease.sh"),
            "LEASE_LOG": str(lease_log),
            "FW_RUN_ID": "runtime-test",
        }
    )
    return project, fake_bin, env


def test_escalation_times_out_provider_and_releases_lease(tmp_path: Path) -> None:
    project, fake_bin, env = _base_project(tmp_path)
    _write_executable(fake_bin / "codex", "#!/usr/bin/env bash\nsleep 10\n")
    _write_executable(
        fake_bin / "runtime-lease.sh",
        """#!/usr/bin/env bash
printf '%s\n' "$*" >> "$LEASE_LOG"
if [[ "$1" == "acquire" ]]; then
  printf 'rlg-test-timeout\n'
fi
""",
    )

    started = time.monotonic()
    result = subprocess.run(
        ["bash", str(ESCALATE), "bounded provider test"],
        cwd=project,
        env=env,
        text=True,
        capture_output=True,
        check=False,
        timeout=6,
    )
    elapsed = time.monotonic() - started

    assert result.returncode == 124, result.stdout + result.stderr
    assert elapsed < 5
    assert "timed out after 1s" in result.stderr
    lease_calls = Path(env["LEASE_LOG"]).read_text(encoding="utf-8")
    assert "acquire" in lease_calls
    assert "release --lease rlg-test-timeout" in lease_calls


def test_escalation_does_not_start_provider_without_lease(tmp_path: Path) -> None:
    project, fake_bin, env = _base_project(tmp_path)
    provider_started = tmp_path / "provider-started"
    _write_executable(
        fake_bin / "codex",
        f"#!/usr/bin/env bash\nprintf started > '{provider_started}'\n",
    )
    _write_executable(
        fake_bin / "runtime-lease.sh",
        """#!/usr/bin/env bash
printf '%s\n' "$*" >> "$LEASE_LOG"
exit 1
""",
    )

    result = subprocess.run(
        ["bash", str(ESCALATE), "lease failure test"],
        cwd=project,
        env=env,
        text=True,
        capture_output=True,
        check=False,
        timeout=6,
    )

    assert result.returncode == 125, result.stdout + result.stderr
    assert "Runtime Lifecycle Guard lease acquisition failed" in result.stderr
    assert not provider_started.exists()


def test_escalation_refuses_when_expert_mode_disabled(tmp_path: Path) -> None:
    project, fake_bin, env = _base_project(tmp_path, enabled=False)
    provider_started = tmp_path / "provider-started"
    _write_executable(
        fake_bin / "codex",
        f"#!/usr/bin/env bash\nprintf started > '{provider_started}'\n",
    )
    _write_executable(
        fake_bin / "runtime-lease.sh",
        "#!/usr/bin/env bash\nprintf 'rlg-disabled\n'\n",
    )

    result = subprocess.run(
        ["bash", str(ESCALATE), "disabled mode refusal test"],
        cwd=project,
        env=env,
        text=True,
        capture_output=True,
        check=False,
        timeout=6,
    )

    assert result.returncode == 125, result.stdout + result.stderr
    assert "expertMode.enabled is not true" in result.stderr
    assert not provider_started.exists()


def test_escalation_redacts_secrets_filters_env_and_omits_raw_prompt_from_logs(
    tmp_path: Path,
) -> None:
    project, fake_bin, env = _base_project(tmp_path, enabled=True)
    verify_dir = project / ".forgewright" / "verify"
    verify_dir.mkdir(parents=True)

    # Build synthetic secret fixtures dynamically so commit/push secret scanners
    # never match literal token prefixes in git blobs while testing identical runtime inputs.
    openai_val = "-".join(["sk", "proj", "LiveSecretKeyValue1234567890"])
    anthropic_val = "-".join(["sk", "ant", "AnthropicSecret9876543210"])
    gh_pat = "_".join(["github", "pat", "11ABCDEF0123456789", "SecretValue"])
    gh_classic = "_".join(["ghp", "0123456789abcdefghijKLMNOPQRST"])
    aws_key_id = "".join(["AKIA", "IOSFODNN7EXAMPLE"])
    aws_secret_val = "/".join(["wJalrXUtnFEMI", "K7MDENG", "bPxRfiCYEXAMPLEKEY"])
    pem_header = "".join(["-----BEGIN ", "RSA PRIVATE KEY-----"])
    pem_footer = "".join(["-----END ", "RSA PRIVATE KEY-----"])
    pem_body = "".join(["MIIEvQIBADANBgkqhkiG", "9w0BAQEFAASCBKcwggSj"])
    valid_sha256 = "a" * 64
    env_secret_val = "-".join(["super", "secret", "env", "token", "value", "999"])

    (verify_dir / "turn-secret.json").write_text(
        "\n".join(
            [
                f"OPENAI_KEY={openai_val}",
                f"AWS_SECRET_ACCESS_KEY={aws_secret_val}",
                f"AWS_ACCESS_KEY_ID={aws_key_id}",
                f"anthropic_key={anthropic_val}",
                f"gh_new={gh_pat}",
                f"gh_old={gh_classic}",
                pem_header,
                pem_body,
                pem_footer,
                f'output_sha256="{valid_sha256}"',
            ]
        ),
        encoding="utf-8",
    )

    captured_prompt = tmp_path / "captured-prompt.txt"
    captured_env = tmp_path / "captured-env.txt"
    _write_executable(
        fake_bin / "codex",
        f"""#!/usr/bin/env bash
printf '%s' "$2" > '{captured_prompt}'
env > '{captured_env}'
printf 'expert-ok\\n'
""",
    )
    _write_executable(
        fake_bin / "runtime-lease.sh",
        """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$LEASE_LOG"
if [[ "$1" == "acquire" ]]; then
  printf 'rlg-secret-test\\n'
fi
""",
    )

    env["OPENAI_API_KEY"] = env_secret_val
    env["ANTHROPIC_API_KEY"] = anthropic_val
    env["GITHUB_TOKEN"] = env_secret_val
    env["SAFE_DIAGNOSTIC_VAR"] = "visible-ok"

    task_with_secret = f"investigate leak OPENAI_KEY={openai_val} and {gh_classic}"
    result = subprocess.run(
        ["bash", str(ESCALATE), task_with_secret],
        cwd=project,
        env=env,
        text=True,
        capture_output=True,
        check=False,
        timeout=6,
    )

    assert result.returncode == 0, result.stdout + result.stderr

    prompt_text = captured_prompt.read_text(encoding="utf-8")
    provider_env_text = captured_env.read_text(encoding="utf-8")
    lease_text = Path(env["LEASE_LOG"]).read_text(encoding="utf-8")

    records = list((project / ".forgewright" / "escalations").glob("*.json"))
    assert len(records) == 1
    record_raw = records[0].read_text(encoding="utf-8")
    record = json.loads(record_raw)

    all_secrets = [
        openai_val,
        anthropic_val,
        gh_pat,
        gh_classic,
        aws_key_id,
        aws_secret_val,
        pem_body,
        env_secret_val,
    ]
    for secret in all_secrets:
        assert secret not in prompt_text, (
            f"Secret leaked into provider prompt: {secret}"
        )
        assert secret not in record_raw, f"Secret leaked into escalation log: {secret}"
        assert secret not in lease_text, f"Secret leaked into lease log: {secret}"
        assert secret not in result.stdout
        assert secret not in result.stderr

    # Legitimate 64-char SHA-256 hex digest must NOT be corrupted by redaction
    assert valid_sha256 in prompt_text

    # Provider env must preserve ONLY the selected provider's own credential (codex -> OPENAI_API_KEY)
    # while stripping other providers' credentials and unrelated secrets
    assert f"OPENAI_API_KEY={env_secret_val}" in provider_env_text
    assert "ANTHROPIC_API_KEY=" not in provider_env_text
    assert "GITHUB_TOKEN=" not in provider_env_text
    assert "SAFE_DIAGNOSTIC_VAR=visible-ok" in provider_env_text

    # Escalation JSON record stores prompt SHA-256 + bounded redacted summary, never raw prompt
    assert len(record["prompt_sha256"]) == 64
    assert "prompt_summary" in record
    assert len(record["prompt_summary"]) <= 240
    assert prompt_text not in record["argv"]
    assert any(arg.startswith("<prompt:sha256=") for arg in record["argv"])
