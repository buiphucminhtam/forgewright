"""Regressions for stop-gate friction fixes without weakening HARD or code gates."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
LITE_DIR = ROOT / "scripts" / "lite"
sys.path.insert(0, str(LITE_DIR))

from evidence_common import changed_files, hard_signal  # noqa: E402
from turn_scope import files_changed_this_turn  # noqa: E402


def _git(cwd: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=cwd, text=True).strip()


def _init_repo(repo: Path, *, governed: bool = False) -> None:
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "test@example.invalid")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "commit.gpgsign", "false")
    _git(repo, "config", "core.hooksPath", str(repo / "no-hooks"))
    (repo / "README.md").write_text("baseline\n", encoding="utf-8")
    _git(repo, "add", "--", "README.md")
    if governed:
        (repo / ".forgewright").mkdir(exist_ok=True)
        (repo / ".forgewright" / "execution-policy.yaml").write_text(
            "mode: strict\n", encoding="utf-8"
        )
        _git(repo, "add", "--", ".forgewright/execution-policy.yaml")
    _git(repo, "commit", "-qm", "init")


def _clean_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    blocked = {
        "FORGEWRIGHT_WORKSPACE",
        "FORGEWRIGHT_PROJECT_ROOT",
        "FORGEWRIGHT_RULE_LEDGER",
        "FORGEWRIGHT_DOCS_CONTINUITY_MODE",
        "FORGEWRIGHT_STOP_DIAGNOSTICS",
    }
    env = {k: v for k, v in os.environ.items() if k not in blocked}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if extra:
        env.update(extra)
    return env


def test_non_forgewright_workspace_allows_without_writing_ledger(
    tmp_path: Path,
) -> None:
    _init_repo(tmp_path)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.ts").write_text("export const x = 1;\n", encoding="utf-8")

    result = subprocess.run(
        [
            sys.executable,
            str(LITE_DIR / "stop_gate.py"),
            "--platform",
            "CLAUDE",
            "--typed-stop-decision",
        ],
        cwd=tmp_path,
        input=json.dumps({"response_content": "Checked repo layout."}),
        text=True,
        capture_output=True,
        env=_clean_env(),
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "Non-Forgewright workspace" in result.stdout
    assert not (tmp_path / ".forgewright" / "rule-ledger.jsonl").exists()


def test_non_forgewright_bypass_emits_unverified_never_verified(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "plain"
    repo.mkdir()
    _init_repo(repo)
    (repo / "app.py").write_text("x = 1\n", encoding="utf-8")

    result = subprocess.run(
        [
            sys.executable,
            str(LITE_DIR / "stop_gate.py"),
            "--platform",
            "CODEX",
            "--typed-stop-decision",
        ],
        cwd=repo,
        input=json.dumps({"response_content": "Done."}),
        text=True,
        capture_output=True,
        env=_clean_env(
            {"FORGEWRIGHT_GOVERNANCE_STATE_DIR": str(tmp_path / "gov-state")}
        ),
        check=False,
    )
    assert result.returncode == 0, result.stderr
    parsed = json.loads(result.stdout)
    assert parsed["continue"] is True
    assert parsed["forgewright"]["reason_code"] == "non_forgewright_workspace"
    assert parsed["forgewright"]["completion_state"] == "unverified"
    assert parsed["forgewright"]["completion_state"] != "verified"


def test_removed_tracked_markers_mid_turn_stay_governed(tmp_path: Path) -> None:
    repo = tmp_path / "tracked-tamper"
    repo.mkdir()
    _init_repo(repo, governed=True)
    # Remove tracked marker directory mid-turn to simulate bypass attempt.
    (repo / ".forgewright").rename(repo / ".moved-fw")
    (repo / "feature.py").write_text("value = 42\n", encoding="utf-8")

    result = subprocess.run(
        [
            sys.executable,
            str(LITE_DIR / "stop_gate.py"),
            "--platform",
            "CLAUDE",
            "--typed-stop-decision",
        ],
        cwd=repo,
        input=json.dumps({"response_content": "Done."}),
        text=True,
        capture_output=True,
        env=_clean_env(
            {
                "FORGEWRIGHT_STOP_STATE_DIR": str(repo / "stop-state"),
                "FORGEWRIGHT_GOVERNANCE_STATE_DIR": str(tmp_path / "gov-state"),
            }
        ),
        check=False,
    )
    assert result.returncode == 2, f"stdout={result.stdout}\nstderr={result.stderr}"


def test_removed_untracked_markers_after_before_agent_stay_governed(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "untracked-tamper"
    repo.mkdir()
    _init_repo(repo, governed=False)
    policy = repo / ".forgewright" / "execution-policy.yaml"
    policy.parent.mkdir()
    policy.write_text("mode: strict\n", encoding="utf-8")
    gov_dir = str(tmp_path / "gov-state")

    payload = {"session_id": "s-tamper", "turn_id": "t-1", "cwd": str(repo)}
    hook_res = subprocess.run(
        [
            sys.executable,
            str(LITE_DIR / "rule-context-hook.py"),
            "--platform",
            "GEMINI",
            "--event",
            "BeforeAgent",
            "--workspace",
            str(ROOT),
        ],
        cwd=repo,
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        env=_clean_env({"FORGEWRIGHT_GOVERNANCE_STATE_DIR": gov_dir}),
        check=False,
    )
    assert hook_res.returncode == 0, hook_res.stderr

    # Delete all untracked .forgewright markers and turn-scope state mid-turn.
    (repo / ".forgewright").rename(tmp_path / "removed-fw")
    (repo / "feature.py").write_text("value = 99\n", encoding="utf-8")

    stop_res = subprocess.run(
        [
            sys.executable,
            str(LITE_DIR / "stop_gate.py"),
            "--platform",
            "GEMINI",
            "--typed-stop-decision",
        ],
        cwd=repo,
        input=json.dumps({**payload, "response_content": "Done."}),
        text=True,
        capture_output=True,
        env=_clean_env(
            {
                "FORGEWRIGHT_STOP_STATE_DIR": str(repo / "stop-state"),
                "FORGEWRIGHT_GOVERNANCE_STATE_DIR": gov_dir,
            }
        ),
        check=False,
    )
    assert stop_res.returncode == 2, (
        f"stdout={stop_res.stdout}\nstderr={stop_res.stderr}"
    )


def test_worktree_and_nested_repo_of_governed_project_stay_governed(
    tmp_path: Path,
) -> None:
    primary = tmp_path / "primary"
    primary.mkdir()
    _init_repo(primary, governed=False)
    # Untracked governance marker only present in primary worktree.
    (primary / ".forgewright").mkdir()
    (primary / ".forgewright" / "execution-policy.yaml").write_text(
        "mode: strict\n", encoding="utf-8"
    )
    worktree = tmp_path / "linked-wt"
    _git(primary, "worktree", "add", "-q", "-b", "wt-branch", str(worktree))
    (worktree / "mod.py").write_text("x = 1\n", encoding="utf-8")
    gov_dir = str(tmp_path / "gov-state")

    wt_res = subprocess.run(
        [
            sys.executable,
            str(LITE_DIR / "stop_gate.py"),
            "--platform",
            "CLAUDE",
            "--typed-stop-decision",
        ],
        cwd=worktree,
        input=json.dumps({"response_content": "Done."}),
        text=True,
        capture_output=True,
        env=_clean_env(
            {
                "FORGEWRIGHT_STOP_STATE_DIR": str(worktree / "stop-state"),
                "FORGEWRIGHT_GOVERNANCE_STATE_DIR": gov_dir,
            }
        ),
        check=False,
    )
    assert wt_res.returncode == 2, f"stdout={wt_res.stdout}\nstderr={wt_res.stderr}"

    nested = primary / "nested-repo"
    nested.mkdir()
    _init_repo(nested, governed=False)
    (nested / "nested.py").write_text("y = 2\n", encoding="utf-8")
    nested_res = subprocess.run(
        [
            sys.executable,
            str(LITE_DIR / "stop_gate.py"),
            "--platform",
            "CLAUDE",
            "--typed-stop-decision",
        ],
        cwd=nested,
        input=json.dumps({"response_content": "Done."}),
        text=True,
        capture_output=True,
        env=_clean_env(
            {
                "FORGEWRIGHT_STOP_STATE_DIR": str(nested / "stop-state"),
                "FORGEWRIGHT_GOVERNANCE_STATE_DIR": gov_dir,
            }
        ),
        check=False,
    )
    assert nested_res.returncode == 2, (
        f"stdout={nested_res.stdout}\nstderr={nested_res.stderr}"
    )


def test_governed_workspace_without_env_still_blocks_unverified_code(
    tmp_path: Path,
) -> None:
    _init_repo(tmp_path, governed=True)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "game.ts").write_text(
        "export const score = 10;\n", encoding="utf-8"
    )

    result = subprocess.run(
        [
            sys.executable,
            str(LITE_DIR / "stop_gate.py"),
            "--platform",
            "CLAUDE",
            "--typed-stop-decision",
        ],
        cwd=tmp_path,
        input=json.dumps({"response_content": "Implemented scoring."}),
        text=True,
        capture_output=True,
        env=_clean_env({"FORGEWRIGHT_STOP_STATE_DIR": str(tmp_path / "stop-state")}),
        check=False,
    )
    assert result.returncode == 2, (
        f"expected exit 2 block, got {result.returncode}\n{result.stderr}"
    )


@pytest.mark.parametrize(
    "response_text, permission_mode, expected_exit",
    [
        ("## Verification\nChecked logs cleanly.", "default", 0),
        ("## Verify\nRead-only status summary.", "default", 0),
        ("VERIFY: no code changed\nStatus only.", "plan", 0),
        ("VERIFY: still prose only.", "read_only", 0),
        ("CLAIM: incomplete", "default", 2),
    ],
)
def test_bare_headings_and_read_only_turns_do_not_false_block(
    tmp_path: Path, response_text: str, permission_mode: str, expected_exit: int
) -> None:
    _init_repo(tmp_path, governed=True)

    payload = {
        "response_content": response_text,
        "permission_mode": permission_mode,
        "files": [],
    }
    result = subprocess.run(
        [
            sys.executable,
            str(LITE_DIR / "stop_gate.py"),
            "--platform",
            "CLAUDE",
            "--typed-stop-decision",
        ],
        cwd=tmp_path,
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        env=_clean_env(
            {
                "FORGEWRIGHT_WORKSPACE": str(tmp_path),
                "FORGEWRIGHT_STOP_STATE_DIR": str(tmp_path / "stop-state"),
            }
        ),
        check=False,
    )
    assert result.returncode == expected_exit, (
        f"stdout={result.stdout}\nstderr={result.stderr}"
    )


def test_plan_mode_with_actual_code_change_still_blocks(tmp_path: Path) -> None:
    _init_repo(tmp_path, governed=True)
    (tmp_path / "billing.py").write_text(
        "def verify_iap(): return True\n", encoding="utf-8"
    )

    result = subprocess.run(
        [
            sys.executable,
            str(LITE_DIR / "stop_gate.py"),
            "--platform",
            "CLAUDE",
            "--typed-stop-decision",
        ],
        cwd=tmp_path,
        input=json.dumps({"response_content": "Done.", "permission_mode": "plan"}),
        text=True,
        capture_output=True,
        env=_clean_env(
            {
                "FORGEWRIGHT_WORKSPACE": str(tmp_path),
                "FORGEWRIGHT_STOP_STATE_DIR": str(tmp_path / "stop-state"),
            }
        ),
        check=False,
    )
    assert result.returncode == 2, result.stderr


def test_prose_docs_with_iap_do_not_trigger_hard_signal_but_code_does(
    tmp_path: Path,
) -> None:
    _init_repo(tmp_path)
    growth_doc = tmp_path / "docs" / "growth-us" / "2026-12-01.md"
    growth_doc.parent.mkdir(parents=True)
    growth_doc.write_text(
        "Explore IAP bundle offers and StoreKit pricing copy.\n", encoding="utf-8"
    )

    assert not hard_signal(tmp_path, changed_files(tmp_path))

    code_file = tmp_path / "src" / "iap.ts"
    code_file.parent.mkdir(parents=True)
    code_file.write_text("export const purchaseSku = 'remove_ads';\n", encoding="utf-8")
    assert hard_signal(tmp_path, changed_files(tmp_path))


@pytest.mark.parametrize(
    "filename, content",
    [
        ("requirements.txt", "stripe-payment==10.0.0\n"),
        ("requirements-dev.txt", "billing-client==1.2.3\n"),
        ("constraints.txt", "payment-sdk==2.0.0\n"),
        ("CMakeLists.txt", "add_library(checkout_billing STATIC src/pay.cpp)\n"),
    ],
)
def test_txt_manifests_trigger_hard_signal(
    tmp_path: Path, filename: str, content: str
) -> None:
    _init_repo(tmp_path)
    (tmp_path / filename).write_text(content, encoding="utf-8")
    assert hard_signal(tmp_path, changed_files(tmp_path))


def test_before_agent_captures_turn_scope_for_governed_global_hook(
    tmp_path: Path,
) -> None:
    _init_repo(tmp_path, governed=True)
    tracked = tmp_path / "preexisting.py"
    tracked.write_text("value = 1\n", encoding="utf-8")
    _git(tmp_path, "add", "--", "preexisting.py")
    _git(tmp_path, "commit", "-qm", "add code")
    # Pre-existing dirty code change before Gemini BeforeAgent starts.
    tracked.write_text("value = 2\n", encoding="utf-8")

    payload = {
        "session_id": "gemini-sess-1",
        "turn_id": "gemini-turn-1",
        "cwd": str(tmp_path),
    }
    # Simulate global hook: --workspace points to framework ROOT while cwd is target repo.
    hook_res = subprocess.run(
        [
            sys.executable,
            str(LITE_DIR / "rule-context-hook.py"),
            "--platform",
            "GEMINI",
            "--event",
            "BeforeAgent",
            "--workspace",
            str(ROOT),
        ],
        cwd=tmp_path,
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        env=_clean_env(),
        check=False,
    )
    assert hook_res.returncode == 0, hook_res.stderr
    assert files_changed_this_turn(tmp_path, payload) == []

    stop_res = subprocess.run(
        [
            sys.executable,
            str(LITE_DIR / "stop_gate.py"),
            "--platform",
            "GEMINI",
            "--typed-stop-decision",
        ],
        cwd=tmp_path,
        input=json.dumps(
            {**payload, "response_content": "Answered read-only question."}
        ),
        text=True,
        capture_output=True,
        env=_clean_env({"FORGEWRIGHT_STOP_STATE_DIR": str(tmp_path / "stop-state")}),
        check=False,
    )
    assert stop_res.returncode == 0, (
        f"stdout={stop_res.stdout}\nstderr={stop_res.stderr}"
    )
