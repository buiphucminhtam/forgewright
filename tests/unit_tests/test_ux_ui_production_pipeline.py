"""Contract tests for Forgewright's 9-stage UX/UI Production Pipeline."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PIPELINE = ROOT / "skills" / "_shared" / "protocols" / "ux-ui-production-pipeline.md"
DOCS_MANIFEST = ROOT / ".forgewright" / "docs-manifest.json"
INVENTORY = ROOT / "product-factory" / "instruction-inventory.v1.json"
PROTOCOL_CATALOG = ROOT / "docs" / "reference" / "protocol-catalog.md"

TEN_UX_UI_SKILLS = (
    "ux-researcher",
    "ui-designer",
    "interaction-designer",
    "frontend-engineer",
    "unslop",
    "motion-director",
    "accessibility-engineer",
    "emil-design-eng",
    "frontend-design",
    "ui-ux-pro-max",
)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_ux_ui_pipeline_defines_all_9_stages_in_order_with_proportional_scaling() -> (
    None
):
    text = _read(PIPELINE)
    stage_headings = [f"### Stage {i} —" for i in range(9)]
    positions = [text.index(h) for h in stage_headings]
    assert positions == sorted(positions), "Stages 0..8 must appear in canonical order"

    for tier in ("`QUICK`", "`STANDARD`", "`DEEP`"):
        assert tier in text
    for standard in (
        "W3C DTCG 2025.10",
        "oklch",
        "@container",
        "WCAG 2.2 Level AA",
        "LCP <= 2500ms",
        "INP <= 200ms",
        "CLS <= 0.1",
        "toMatchAriaSnapshot",
        "@axe-core/playwright",
    ):
        assert standard in text, f"Missing modern UX/UI standard: {standard}"


def test_ux_ui_pipeline_maps_all_10_skills_and_cites_real_verifiers() -> None:
    text = _read(PIPELINE)
    for skill in TEN_UX_UI_SKILLS:
        assert f"**`{skill}`**" in text, f"{skill} missing from 10-skill role map"
    assert "can_ground_without_card: false" in text

    for script_rel in (
        "scripts/art-direction/ui-dom-probe.mjs",
        "scripts/art-direction/unslop-snapshot.mjs",
        "scripts/art-direction/ui_style_profile.py",
        "scripts/runtime/verify_motion_drawer_artifact.mjs",
    ):
        assert script_rel in text, f"Verifier script not cited: {script_rel}"
        assert (ROOT / script_rel).is_file(), (
            f"Cited verifier script missing: {script_rel}"
        )


def test_ux_ui_pipeline_does_not_introduce_rigid_aesthetic_rules() -> None:
    text = _read(PIPELINE)
    assert "zero universal aesthetic rules" in text.lower()
    assert "used_as_evidence=false" in text

    forbidden = (
        re.compile(r"#000000", re.IGNORECASE),
        re.compile(r"\b(?:avoid|not|never use)\s+inter\b", re.IGNORECASE),
        re.compile(
            r"\b(?:maximum|max(?:imum)?|no more than)\s+\d+\s+colors?\b", re.IGNORECASE
        ),
        re.compile(r"Max 3 font sizes per screen", re.IGNORECASE),
        re.compile(r'Implement "Dark-First"', re.IGNORECASE),
        re.compile(r"Spacing system \(8px grid\)", re.IGNORECASE),
        re.compile(r"60-30-10 rule", re.IGNORECASE),
        re.compile(r"\bauto[- ]reject\b", re.IGNORECASE),
    )
    for rule in forbidden:
        assert not rule.search(text), (
            f"Forbidden rigid aesthetic rule found: {rule.pattern}"
        )


def test_accessibility_and_interaction_and_emil_skill_bugs_are_fixed() -> None:
    a11y = _read(ROOT / "skills" / "accessibility-engineer" / "SKILL.md")
    assert "| 2.5.7 Dragging Movements | AA |" in a11y
    assert "| 2.5.7 Dragging Movements | AAA |" not in a11y

    ixd = _read(ROOT / "skills" / "interaction-designer" / "SKILL.md")
    assert "Every interactive component has exactly **10 states**" not in ixd
    assert "Specify Only Reachable States" in ixd

    emil = _read(ROOT / "skills" / "emil-design-eng" / "SKILL.md")
    assert "## Initial Response" not in emil
    assert (
        "Do not provide any other information until the user asks a question."
        not in emil
    )


def test_all_10_ux_ui_skills_point_to_canonical_pipeline() -> None:
    for skill in TEN_UX_UI_SKILLS:
        skill_md = _read(ROOT / "skills" / skill / "SKILL.md")
        assert "skills/_shared/protocols/ux-ui-production-pipeline.md" in skill_md, (
            f"{skill}/SKILL.md must point to ux-ui-production-pipeline.md"
        )


def test_ux_ui_pipeline_is_registered_in_manifest_inventory_and_catalog() -> None:
    rel = "skills/_shared/protocols/ux-ui-production-pipeline.md"
    manifest = json.loads(_read(DOCS_MANIFEST))
    assert any(s.get("path") == rel for s in manifest["sources"]), (
        "Missing from docs-manifest sources"
    )
    assert rel in manifest["truth"], "Missing from docs-manifest truth"
    assert rel in manifest["privacy"]["allow"], (
        "Missing from docs-manifest privacy.allow"
    )

    inventory = json.loads(_read(INVENTORY))
    assert any(s.get("path") == rel for s in inventory["sources"]), (
        "Missing from instruction-inventory"
    )

    catalog = _read(PROTOCOL_CATALOG)
    assert "`ux-ui-production-pipeline`" in catalog, "Missing from protocol-catalog.md"
