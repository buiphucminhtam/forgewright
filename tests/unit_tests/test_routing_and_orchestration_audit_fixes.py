"""Audit regression tests for routing, orchestration policy, and overlay tooling (H-8, H-9, L-3, P0.4, P0.5)."""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path
from types import MappingProxyType

import pytest

from scripts.runtime import local_routing, orchestration_policy, skill_routing

ROOT = Path(__file__).resolve().parents[2]


def _load_script(module_name: str, rel_path: str):
    path = ROOT / rel_path
    spec = importlib.util.spec_from_file_location(module_name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


upgrade_skills = _load_script("upgrade_skills_audit", "scripts/lite/upgrade-skills.py")
validate_overlays = _load_script(
    "validate_overlays_audit", "scripts/lite/validate-overlays.py"
)


# ---------------------------------------------------------------------------
# 1. local_routing.py & .forgewright/skills-config.json (P0.4 / H-8)
# ---------------------------------------------------------------------------


def test_skills_config_registers_all_93_skills_and_debug_mode() -> None:
    cfg = json.loads((ROOT / ".forgewright" / "skills-config.json").read_text("utf-8"))
    disk_skills = sorted(
        entry.name
        for entry in os.scandir(ROOT / "skills")
        if entry.is_dir() and entry.name not in {"_shared", "_test", "generated"}
    )
    registered = sorted(k for k in cfg["skills"] if not k.startswith("_"))

    assert len(disk_skills) == 93
    assert registered == disk_skills
    assert "3d-spatial-engineer" in registered
    assert local_routing.valid_name("3d-spatial-engineer") is True
    assert local_routing.valid_name("42") is False
    assert local_routing.valid_name("../escape") is False

    mode_map = cfg["auto_detect_rules"]["mode_skill_map"]
    assert "debug" in mode_map
    assert "debugger" in mode_map["debug"]
    assert len(mode_map["debug"]) <= 3


def test_all_configured_modes_are_reachable_in_local_routing() -> None:
    cfg = json.loads((ROOT / ".forgewright" / "skills-config.json").read_text("utf-8"))
    mode_map = cfg["auto_detect_rules"]["mode_skill_map"]
    missing_rules = sorted(set(mode_map) - set(local_routing._RULES))
    assert missing_rules == []


@pytest.mark.parametrize(
    ("prompt", "expected_mode"),
    [
        # Debug mode (H-8 / Section 3.2C)
        ("fix login crash stack trace", "debug"),
        ("debug why pytest fails on timeout", "debug"),
        ("fix this bug in auth.py", "debug"),
        ("debug crash on startup", "debug"),
        # Newly reachable configured modes
        ("harden security and run owasp audit", "harden"),
        ("explore this unfamiliar domain and compare options", "explore"),
        ("improve onboarding funnel and conversion rate growth", "grow"),
        ("run mobile maestro tests on android app", "mobile-test"),
        ("publish ios app to testflight and google play", "auto-publish"),
        # Generic full-build creation verb suppression
        ("build a mobile ios app", "mobile"),
        ("create a landing page for our marketing campaign", "marketing"),
        ("build an AI agent with LLM", "ai-build"),
        ("build a new feature for search", "feature"),
        ("create unit tests for login", "test"),
        ("Create a website", "full-build"),
        ("Build a web application", "full-build"),
        ("Scaffold a new project", "full-build"),
        # Over-broad "or" / "not" abstention fixed for clear non-negated intents
        ("Write unit tests for login or signup", "test"),
        ("Implement auth handler so it does not leak tokens", "feature"),
        # Design + unslop without xr-build hijack
        ("design ui dashboard and unslop it", "design"),
        # Review & optimize still route cleanly
        ("review my rust cargo clippy unsafe code", "review"),
        ("write postgres migration and optimize sql index", "optimize"),
        # Multi-intent prompts still fail closed (ambiguous)
        ("build a feature and add unit tests", None),
        ("Create a website and write tests", None),
        # Out-of-scope / unmapped prompts never hijack to xr-build
        ("audit wcag accessibility keyboard navigation", None),
        ("generate an excel xlsx financial report", None),
        ("design rest api openapi schema for payments", None),
        ("scar", None),
        ("My radio is broken", None),
    ],
)
def test_audit_29_realistic_prompts_route_cleanly_with_zero_xr_false_matches(
    prompt: str, expected_mode: str | None
) -> None:
    result = skill_routing.route_skills(prompt=prompt, project_root=ROOT)
    assert result["status"] == "ok", result
    assert result["mode"] == expected_mode, (prompt, result["routing"])
    assert result["mode"] != "xr-build", f"False xr-build match on {prompt!r}"
    if expected_mode == "debug":
        assert "debugger" in [s["name"] for s in result["skills"]]
    if expected_mode == "design" and "unslop" in prompt.lower():
        assert "unslop" in [s["name"] for s in result["skills"]]


@pytest.mark.parametrize(
    "prompt",
    [
        "Do NOT change the UI design",
        "Do NOT change the UI design or wireframes",
        "Don't touch the UI design or motion transitions",
    ],
)
def test_negation_never_forces_design_or_unslop(prompt: str) -> None:
    result = skill_routing.route_skills(prompt=prompt, project_root=ROOT)
    assert result["status"] == "ok"
    assert result["mode"] is None
    assert result["skills"] == []
    assert result["routing"]["status"] == "abstain"
    assert result["routing"]["reason"] == "uncertain-or-policy-language"


def test_explicit_mode_with_negated_ui_clause_does_not_inject_unslop() -> None:
    result = skill_routing.route_skills(
        prompt="Review auth middleware, do NOT change the UI design or wireframes",
        mode="review",
        project_root=ROOT,
    )
    assert result["status"] == "ok"
    names = [s["name"] for s in result["skills"]]
    assert names == ["code-reviewer"]
    assert "unslop" not in names
    assert "motion-director" not in names


def test_legacy_classify_mode_carries_deprecation_note_and_preserves_oracle() -> None:
    doc = skill_routing.classify_mode.__doc__ or ""
    assert "Deprecated" in doc
    assert "route_skills" in doc
    assert skill_routing.classify_mode("scar") == "xr-build"


# ---------------------------------------------------------------------------
# 2. skill_routing.py game-build & macOS /tmp workspace fixes (P0.4 / H-8)
# ---------------------------------------------------------------------------


def test_game_build_without_engine_loads_engine_agnostic_core_without_conflicts() -> (
    None
):
    for kwargs in (
        {"mode": "game-build"},
        {"prompt": "Design a puzzle game"},
    ):
        result = skill_routing.route_skills(project_root=ROOT, **kwargs)
        assert result["status"] == "ok", result
        assert result["mode"] == "game-build"
        names = [s["name"] for s in result["skills"]]
        assert names[:3] == ["game-designer", "concept-artist", "art-director"]
        assert "game-engineer" in names
        assert not (set(names) & skill_routing.ENGINE_SKILLS), names
        assert not (set(names) & skill_routing.ALL_COMPANION_SKILLS), names


@pytest.mark.parametrize(
    ("prompt", "expected_specialist"),
    [
        (
            "Design a boss arena level layout and encounter pacing for our game",
            "level-designer",
        ),
        (
            "Write a branching dialogue tree and quest design lore for our game",
            "narrative-designer",
        ),
        (
            "Design FMOD spatial audio and adaptive music SFX for our game",
            "game-audio-engineer",
        ),
        (
            "Set up LOD asset pipeline and draw call budget for our Unity game",
            "technical-artist",
        ),
        (
            "Run vision review and visual inspection for reference fidelity on our game",
            "vision-review",
        ),
    ],
)
def test_game_specialist_keyword_boosts_survive_context_budget(
    prompt: str, expected_specialist: str
) -> None:
    result = skill_routing.route_skills(
        prompt=prompt, mode="game-build", project_root=ROOT
    )
    assert result["status"] == "ok", result
    names = [s["name"] for s in result["skills"]]
    assert expected_specialist in names, (prompt, names, result["context_budget"])


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS /tmp symlink alias check")
def test_macos_tmp_workspace_is_accepted_while_user_symlink_is_rejected() -> None:
    with tempfile.TemporaryDirectory(prefix="fw-routing-macos-", dir="/tmp") as raw_dir:
        tmp_workspace = Path("/tmp") / Path(raw_dir).name
        cfg_dir = tmp_workspace / ".forgewright"
        cfg_dir.mkdir(parents=True)
        (cfg_dir / "skills-config.json").write_text(
            json.dumps(
                {
                    "auto_detect": True,
                    "auto_detect_rules": {"mode_skill_map": {"test": ["qa-engineer"]}},
                    "skills": {"qa-engineer": {"enabled": "auto"}},
                }
            ),
            encoding="utf-8",
        )
        ok_res = skill_routing.route_skills(
            prompt="Run the unit tests", project_root=tmp_workspace
        )
        assert ok_res["status"] == "ok", ok_res
        assert ok_res["mode"] == "test"

        # A user-created symlink inside /tmp must still fail closed.
        user_symlink = tmp_workspace / "linked-skills"
        user_symlink.symlink_to(ROOT / "skills", target_is_directory=True)
        bad_res = skill_routing.route_skills(
            mode="test", project_root=tmp_workspace, skills_root=user_symlink
        )
        assert bad_res["status"] == "error"
        assert "symlink" in " ".join(bad_res["errors"]).lower()


# ---------------------------------------------------------------------------
# 3. orchestration_policy.py (H-9 + World Research 3.1 / 3.3)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "signal",
    ["payment", "billing", "iap", "migration", "release", "security", "checkout"],
)
def test_high_risk_signals_route_to_expert_and_resist_mechanical_downgrade(
    signal: str,
) -> None:
    assert signal in orchestration_policy.HIGH_RISK

    parallel_req = {
        "task_id": f"hr-{signal}",
        "task_size": "large",
        "serial": False,
        "scopes": [
            {
                "id": "sensitive",
                "paths": ["src/billing"],
                "independent": True,
                "risk_signals": [signal],
            },
            {
                "id": "other",
                "paths": ["src/docs"],
                "independent": True,
                "risk_signals": [],
            },
        ],
        "limits": {"concurrency": 2, "deadline_ms": 30_000},
    }
    decision = orchestration_policy.decide_orchestration(parallel_req)
    assert decision["workers"][0]["role"] == "expert"
    assert decision["workers"][1]["role"] == "builder"

    mechanical_req = {
        "task_id": f"mech-{signal}",
        "task_size": "medium",
        "mechanical_inventory": True,
        "scopes": [
            {
                "id": "sensitive-scan",
                "paths": ["src/billing"],
                "independent": True,
                "risk_signals": [signal],
            }
        ],
        "limits": {"concurrency": 1, "deadline_ms": 30_000},
    }
    mech_decision = orchestration_policy.decide_orchestration(mechanical_req)
    assert mech_decision["worker_count"] == 1
    assert mech_decision["workers"][0]["role"] == "expert"


def test_validate_dispatch_packet_preserves_normalized_mapping_and_artifact_refs() -> (
    None
):
    proxy_req = MappingProxyType({"reason": "need schema", "max_files": 2})
    packet = {
        "mode": "review",
        "skill_name": "security-engineer",
        "skill_path": "skills/security-engineer/LITE.md",
        "supplemental_context_request": proxy_req,
        "artifact_refs": [
            {
                "uri": "artifact://audit-1/report.json",
                "sha256": "a" * 64,
                "media_type": "application/json",
            }
        ],
    }
    normalized = orchestration_policy.validate_dispatch_packet(packet)
    assert normalized is not None
    assert type(normalized["supplemental_context_request"]) is dict
    assert normalized["supplemental_context_request"] == {
        "reason": "need schema",
        "max_files": 2,
    }
    assert normalized["artifact_refs"] == packet["artifact_refs"]
    assert normalized["artifact_refs"] is not packet["artifact_refs"]


def test_scaling_admission_and_cache_boundary_helpers() -> None:
    policy_meta = orchestration_policy.SCALING_AND_CACHE_POLICY
    assert policy_meta["default_topology"] == "single-agent-sequential"
    assert policy_meta["decentralized_mutating_mesh_allowed"] is False
    assert (
        policy_meta["cache_boundary_routing"]["mid_thread_provider_swap_allowed"]
        is False
    )

    overlapping = orchestration_policy.evaluate_fanout_admission(
        {
            "task_size": "large",
            "scopes": [
                {"id": "a", "paths": ["src/api"], "independent": True},
                {"id": "b", "paths": ["src/api/auth.py"], "independent": True},
            ],
            "limits": {"concurrency": 2},
        }
    )
    assert overlapping["admit_parallel"] is False
    assert overlapping["topology"] == "single-agent-sequential"
    assert overlapping["reason"] == "overlapping_file_ownership"
    assert len(overlapping["overlapping_paths"]) == 1

    disjoint = orchestration_policy.evaluate_fanout_admission(
        {
            "task_size": "large",
            "scopes": [
                {"id": "a", "paths": ["src/api"], "independent": True},
                {
                    "id": "b",
                    "paths": ["src/billing"],
                    "independent": True,
                    "risk_signals": ["payment"],
                },
            ],
            "limits": {"concurrency": 2},
        }
    )
    assert disjoint["admit_parallel"] is True
    assert disjoint["topology"] == "centralized-fanout"
    assert disjoint["high_risk_scopes"] == ["b"]

    warm_swap = orchestration_policy.evaluate_cache_boundary_switch(
        same_thread_warm=True, current_tier="builder", target_tier="scout"
    )
    assert warm_swap["allowed"] is False
    assert warm_swap["requires_fresh_context"] is True
    assert warm_swap["prefer_intra_model_effort"] is True

    fresh_switch = orchestration_policy.evaluate_cache_boundary_switch(
        same_thread_warm=False,
        current_tier="builder",
        target_tier="scout",
        risk_signals=["payment"],
    )
    assert fresh_switch["allowed"] is True
    assert fresh_switch["effective_tier"] == "expert"


# ---------------------------------------------------------------------------
# 4. upgrade-skills.py & validate-overlays.py (P0.5 / Section 1.6)
# ---------------------------------------------------------------------------


def test_upgrade_skills_template_has_no_verified_column_and_passes_validator(
    tmp_path: Path,
) -> None:
    prompt = upgrade_skills.build_upgrade_prompt("sample-skill")
    template = upgrade_skills.build_lite_template("sample-skill")
    assert "VERIFIED?" not in prompt
    assert "VERIFIED?" not in template
    assert "Script-produced evidence" in template

    skill_dir = tmp_path / "sample-skill"
    skill_dir.mkdir()
    lite_file = skill_dir / "LITE.md"
    lite_file.write_text(template + "\n", encoding="utf-8")

    errors = validate_overlays.validate_file(str(lite_file))
    assert errors == [], errors


def test_validate_overlays_rejects_corruption_leaks_mismatch_and_oversize(
    tmp_path: Path,
) -> None:
    def _write(dir_name: str, body: str) -> Path:
        skill_dir = tmp_path / dir_name
        skill_dir.mkdir(exist_ok=True)
        path = skill_dir / "LITE.md"
        path.write_text(body, encoding="utf-8")
        return path

    # 1. Unclosed backtick in table row
    unclosed = _write(
        "unclosed-tick",
        """---
name: unclosed-tick
description: "Use when checking unclosed backticks."
version: 1.0.0
---
## SOLVE Step 2: GROUND
| Assumption | Check command | Result | Script-produced evidence |
|---|---|---|---|
| Index ready | `gitnexus status || Observed command exit code | ... | stdout output |
""",
    )
    assert any(
        "unclosed backticks" in err.lower()
        for err in validate_overlays.validate_file(str(unclosed))
    )

    # 2. Truncated mid-sentence evidence cell (and/or/is/are/with)
    for word in ("and", "or", "is", "are", "with"):
        trunc = _write(
            f"trunc-{word}",
            f"""---
name: trunc-{word}
description: "Use when checking truncation."
version: 1.0.0
---
## SOLVE Step 2: GROUND
| Assumption | Check command | Result | Script-produced evidence |
|---|---|---|---|
| Check | `ls` | ... | Observed command exit code confirming files {word} |
""",
        )
        errs = validate_overlays.validate_file(str(trunc))
        assert any("truncated mid-sentence" in err.lower() for err in errs), (
            word,
            errs,
        )

    # Valid evidence ending with inline code after "with" must NOT false-positive
    valid_with_code = _write(
        "valid-with-code",
        """---
name: valid-with-code
description: "Use when checking valid inline code."
version: 1.0.0
---
## SOLVE Step 2: GROUND
| Assumption | Check command | Result | Script-produced evidence |
|---|---|---|---|
| Tests pass | `pytest -q` | ... | Verify schema with `pytest` |
""",
    )
    assert validate_overlays.validate_file(str(valid_with_code)) == []

    # 3. Frontmatter name mismatch with skill directory name
    mismatch = _write(
        "real-skill-dir",
        """---
name: wrong-skill-name
description: "Use when checking name match."
version: 1.0.0
---
Body.
""",
    )
    assert any(
        "mismatches skill directory name" in err
        for err in validate_overlays.validate_file(str(mismatch))
    )

    # 4. Legacy Claude-only !`cat` shell macro
    cat_macro = _write(
        "cat-macro",
        """---
name: cat-macro
description: "Use when checking macro."
version: 1.0.0
---
!`cat skills/_shared/protocols/ux-protocol.md`
""",
    )
    assert any(
        "!`cat`" in err for err in validate_overlays.validate_file(str(cat_macro))
    )

    # 5. Host-tool leaks
    for tool_name in (
        "notify_user",
        "write_to_file",
        "task_boundary",
        "replace_file_content",
    ):
        leak = _write(
            f"leak-{tool_name.replace('_', '-')}",
            f"""---
name: leak-{tool_name.replace("_", "-")}
description: "Use when checking host tool leak."
version: 1.0.0
---
Call `{tool_name}` before finishing.
""",
        )
        errs = validate_overlays.validate_file(str(leak))
        assert any(
            "host-specific tool leaks" in err and tool_name in err for err in errs
        )

    # 6. Tighter 6144-byte cap
    oversized = _write(
        "oversized-skill",
        """---
name: oversized-skill
description: "Use when checking size limit."
version: 1.0.0
---
"""
        + ("a" * 6200),
    )
    assert any(
        "6144 bytes" in err for err in validate_overlays.validate_file(str(oversized))
    )
