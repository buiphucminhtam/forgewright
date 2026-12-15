import json
import re
from pathlib import Path

import jsonschema
import yaml


ROOT = Path(__file__).resolve().parents[2]
PROTOCOL_SCHEMA = ROOT / "schemas" / "protocol.schema.json"
COMMERCIAL_FACTORY = (
    ROOT / "skills" / "_shared" / "protocols" / "commercial-game-factory.md"
)
STUDIO_PIPELINE = ROOT / "skills" / "_shared" / "protocols" / "game-studio-pipeline.md"
EVALUATION_RUBRIC = (
    ROOT / "skills" / "_shared" / "protocols" / "game-evaluation-rubric.md"
)
STORE_COMPLIANCE = (
    ROOT / "skills" / "_shared" / "protocols" / "game-store-compliance-2027.md"
)
LEVEL_DESIGNER_LITE = ROOT / "skills" / "level-designer" / "LITE.md"
LEVEL_DESIGNER_SKILL = ROOT / "skills" / "level-designer" / "SKILL.md"
GAME_DESIGNER_LITE = ROOT / "skills" / "game-designer" / "LITE.md"
PROTOCOL_CATALOG = ROOT / "docs" / "reference" / "protocol-catalog.md"
DOCS_MANIFEST = ROOT / ".forgewright" / "docs-manifest.json"
INSTRUCTION_INVENTORY = ROOT / "product-factory" / "instruction-inventory.v1.json"

FORBIDDEN_DASHES = ("\u2014", "\u2013")


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _parse_frontmatter(path: Path) -> dict:
    text = _read(path)
    match = re.match(r"^---\n(.*?)\n---\n", text, flags=re.DOTALL)
    assert match is not None, f"missing YAML frontmatter in {path}"
    data = yaml.safe_load(match.group(1))
    assert isinstance(data, dict), f"frontmatter must be a mapping in {path}"
    return data


def _between(text: str, start: str, end: str | None = None) -> str:
    start_idx = text.index(start)
    if end is None:
        return text[start_idx:]
    end_idx = text.index(end, start_idx + len(start))
    return text[start_idx:end_idx]


def test_commercial_game_factory_frontmatter_matches_protocol_schema() -> None:
    schema = json.loads(_read(PROTOCOL_SCHEMA))
    frontmatter = _parse_frontmatter(COMMERCIAL_FACTORY)
    jsonschema.validate(instance=frontmatter, schema=schema)

    assert frontmatter["id"] == "commercial-game-factory"
    assert frontmatter["status"] == "active"
    assert frontmatter["version"] == "1.0.0"
    assert frontmatter["supersedes"] == []
    assert frontmatter["superseded_by"] is None
    assert {"game-designer", "level-designer", "growth-marketer"} <= set(
        frontmatter["owners"]
    )
    assert {
        "commercial game",
        "profitable game",
        "store featuring",
        "level generator",
        "level solver",
        "difficulty evaluator",
        "golden demo level",
    } <= set(frontmatter["triggers"])
    assert {
        "game-designer",
        "level-designer",
        "art-director",
        "growth-marketer",
        "game-engineer",
        "qa-engineer",
        "liveops-engineer",
        "auto-publish",
    } <= set(frontmatter["used_by"])
    assert {
        "game-studio-pipeline",
        "game-art-production-pipeline",
        "game-evaluation-rubric",
        "game-test-protocol",
        "mobile-monetization",
        "game-store-compliance-2027",
    } <= set(frontmatter["related"])


def test_commercial_game_factory_defines_all_eight_stages_and_gates() -> None:
    text = _read(COMMERCIAL_FACTORY)

    assert "does not add an eighth studio phase" in text
    assert "PASS | CONCERNS | FAIL" in text

    stage_headings = [f"## Stage {idx} - " for idx in range(1, 9)]
    positions = [text.index(heading) for heading in stage_headings]
    assert positions == sorted(positions)

    # Stage 1: 6-column competitor teardown of 3-5 competitors
    stage1 = _between(text, "## Stage 1 - ", "## Stage 2 - ")
    assert "3-5" in stage1
    for col in (
        "30s Core Hook",
        "Game Feel Benchmark",
        "Difficulty Curve",
        "Retention Loop",
        "Monetization Mix",
        "3-Second Marketability / CPI Video Hook",
    ):
        assert col in stage1

    # Stage 2: Concept Hook & Original IP Lock
    stage2 = _between(text, "## Stage 2 - ", "## Stage 3 - ")
    assert "Core Memorable Hook" in stage2
    assert "4.1(a)" in stage2

    # Stage 3: Art Style Lock & Core Assets First
    stage3 = _between(text, "## Stage 3 - ", "## Stage 4 - ")
    assert "game-art-production-pipeline.md" in stage3
    assert "1 Home Screen + 1 Golden Demo Level" in stage3
    assert "NEVER use flat SVG" in stage3

    # Stage 4: Golden Demo Level Hard Stop
    stage4 = _between(text, "## Stage 4 - ", "## Stage 5 - ")
    assert "ONLY 1 Home Screen + 1 Golden Demo Level" in stage4
    assert "PASS | ITERATE | PIVOT | KILL" in stage4
    assert "<= 10s" in stage4
    assert "3-30" in stage4
    assert "Grayscale Peak-Overlap Readability" in stage4
    assert "3-5s Gameplay Clip Marketability" in stage4

    # Stage 5: Core Feel & Tactile Polish
    stage5 = _between(text, "## Stage 5 - ", "## Stage 6 - ")
    assert "input buffering" in stage5
    assert "coyote time" in stage5
    assert "hitstop" in stage5
    assert "60fps" in stage5
    assert "16.67ms" in stage5

    # Stage 6: Content Factory Trio before >= 10 levels
    stage6 = _between(text, "## Stage 6 - ", "## Stage 7 - ")
    assert ">= 10" in stage6
    assert "VERIFY.md" in stage6
    assert "Parametric Generator" in stage6
    assert "Deterministic Solver" in stage6
    assert "Automated Difficulty Evaluator" in stage6
    assert "100% solvability" in stage6
    assert "0% softlock rate" in stage6
    for metric in ("min_moves", "win_margin", "dead_end_rate"):
        assert metric in stage6
    assert "sawtooth pacing" in stage6
    assert "churn-cliff" in stage6

    # Stage 7: Autonomous Agent Playtest & Visual Anomaly Sweep
    stage7 = _between(text, "## Stage 7 - ", "## Stage 8 - ")
    assert (
        "Boot -> Home -> FTUE -> Mid -> Hard -> Lose/Retry -> Rewarded Ad Return -> Pause/Resume"
        in stage7
    )
    assert "Multi-State & Multi-Resolution Screenshot Capture" in stage7
    for check in (
        "Frame hangs",
        "Black screens",
        "Clipped HUD/text",
        "Unclickable controls",
        "Low contrast",
        "FPS drops",
        "memory growth",
    ):
        assert check in stage7

    # Stage 8: $0 Web Validation Funnel, Soft Launch Decision Matrix, Store Featuring Loop
    stage8 = _between(text, "## Stage 8 - ")
    assert "$0" in stage8
    for portal in ("Poki", "CrazyGames", "itch.io", "MS Store PWA"):
        assert portal in stage8
    for decision in ("`SCALE`", "`ITERATE CORE/LEVELS`", "`MONETIZE-TUNE`", "`SUNSET`"):
        assert decision in stage8
    assert "2 failed iterate cycles" in stage8
    assert "game-store-compliance-2027.md" in stage8
    assert "6-8 weeks pre-launch" in stage8


def test_commercial_game_factory_labels_unmeasured_kpis_as_target_hypothesis() -> None:
    factory_text = _read(COMMERCIAL_FACTORY)
    rubric_section5 = _between(
        _read(EVALUATION_RUBRIC), "## 5. Commercial & Store Featuring Gate Signals"
    )
    designer_lite = _read(GAME_DESIGNER_LITE)

    for text in (factory_text, rubric_section5, designer_lite):
        assert "target/hypothesis" in text

    for kpi in ("D1", "D7", "D30", "ARPDAU", "CPI", "LTV"):
        assert kpi in factory_text

    # Guard against fabricated numeric retention/ARPDAU/CPI/LTV thresholds.
    kpi_line_re = re.compile(r"\b(?:D1|D7|D30|ARPDAU|CPI|LTV)\b")
    numeric_threshold_re = re.compile(r"(?:\$\s*\d+|\d+(?:\.\d+)?\s*%)")
    for source_name, text in (
        ("commercial-game-factory.md", factory_text),
        ("game-evaluation-rubric.md#5", rubric_section5),
        ("game-designer/LITE.md", designer_lite),
    ):
        for line_no, line in enumerate(text.splitlines(), 1):
            sanitized = line.replace("`$0`", "")
            if kpi_line_re.search(sanitized) and numeric_threshold_re.search(sanitized):
                assert "target/hypothesis" in line, (
                    f"{source_name}:{line_no} states a numeric KPI threshold without "
                    f"'target/hypothesis' label: {line}"
                )


def test_cross_file_wiring_across_protocols_and_skill_overlays() -> None:
    # 1. game-studio-pipeline.md preserves 7 phases and wires commercial-game-factory
    pipeline_text = _read(STUDIO_PIPELINE)
    pipeline_fm = _parse_frontmatter(STUDIO_PIPELINE)
    assert "commercial-game-factory" in pipeline_fm["related"]
    for idx, phase in enumerate(
        (
            "Concept",
            "Systems Design",
            "Technical Setup",
            "Pre-Production",
            "Production",
            "Polish",
            "Release & Sustain",
        ),
        1,
    ):
        assert f"| {idx} | {phase} |" in pipeline_text
    verification_stack = _between(
        pipeline_text, "## Verification Stack", "### Commercial 8-Stage Stop-Gates"
    )
    assert "skills/_shared/protocols/commercial-game-factory.md" in verification_stack
    stop_gates = _between(
        pipeline_text, "### Commercial 8-Stage Stop-Gates", "## Session Close"
    )
    assert "1 Home + 1 Golden Demo Level" in stop_gates
    assert "PASS | ITERATE | PIVOT | KILL" in stop_gates
    assert "Content Factory Trio" in stop_gates
    assert ">= 10" in stop_gates

    # 2. level-designer/LITE.md and level-designer/SKILL.md wire Stage 6 Content Factory Trio
    level_lite = _read(LEVEL_DESIGNER_LITE)
    assert "commercial-game-factory.md" in level_lite
    assert "CONTENT FACTORY TRIO" in level_lite
    assert "Parametric level generator" in level_lite
    assert "deterministic solver" in level_lite
    assert "difficulty curve evaluator" in level_lite
    assert ">= 10 levels" in level_lite
    assert "100% solvability" in level_lite
    assert "0% softlock rate" in level_lite

    level_skill = _read(LEVEL_DESIGNER_SKILL)
    assert "skills/_shared/protocols/commercial-game-factory.md" in level_skill
    assert "### Phase 5 - Mass Production Content Factory Trio (Stage 6)" in level_skill
    assert "Parametric Generator" in level_skill
    assert "Deterministic Solver" in level_skill
    assert "Automated Difficulty Evaluator" in level_skill
    assert ">= 10` levels" in level_skill or ">= 10 levels" in level_skill

    # 3. game-designer/LITE.md wires Stage 1, Stage 2, and Stage 4 hooks
    designer_lite = _read(GAME_DESIGNER_LITE)
    assert "commercial-game-factory.md" in designer_lite
    assert "Stage 1 Teardown" in designer_lite
    assert "Stage 2 Original IP & Hook" in designer_lite
    assert "4.1(a)" in designer_lite
    assert "1 Home + 1 Golden Demo Level" in designer_lite
    assert "PASS | ITERATE | PIVOT | KILL" in designer_lite

    # 4. game-evaluation-rubric.md preserves 8 angles + Section 5 commercial gate signals
    rubric_text = _read(EVALUATION_RUBRIC)
    rubric_fm = _parse_frontmatter(EVALUATION_RUBRIC)
    assert "commercial-game-factory" in rubric_fm["related"]
    for idx in range(1, 9):
        assert f"| **{idx}** |" in rubric_text
    assert "## 4. Evidence-Bound Scorecard Scale & Template" in rubric_text
    section5 = _between(
        rubric_text,
        "## 5. Commercial & Store Featuring Gate Signals (Stage 4 & Stage 8)",
    )
    assert "commercial-game-factory.md" in section5
    assert "game-store-compliance-2027.md" in section5
    assert "1 Home + 1 Golden Demo Level" in section5
    assert "4.1(a)" in section5
    assert "$0" in section5
    assert "target/hypothesis" in section5

    # 5. game-store-compliance-2027.md adds Section 7 Store Featuring Readiness
    compliance_text = _read(STORE_COMPLIANCE)
    compliance_fm = _parse_frontmatter(STORE_COMPLIANCE)
    assert "commercial-game-factory" in compliance_fm["related"]
    section7 = _between(
        compliance_text,
        "## 7. Store Featuring Readiness & Original IP Guard (Apple & Google Editorial)",
    )
    assert "4.1(a)" in section7
    assert "Never ship flat SVG" in section7
    assert "UIScene" in section7
    assert "UIApplicationSceneManifest" in section7
    assert "iOS 26/27" in section7
    assert "16 KB ELF" in section7
    assert "Crash `< 0.5%`" in section7
    assert "ANR `< 0.47%`" in section7
    assert ">= 5" in section7
    assert "6-8 weeks pre-launch" in section7


def test_catalog_manifest_and_inventory_registration() -> None:
    catalog_text = _read(PROTOCOL_CATALOG)
    assert (
        "[Commercial AI Game Factory (8-Stage Gated Workflow, Profitability and Store Featuring)]"
        "(../../skills/_shared/protocols/commercial-game-factory.md)"
    ) in catalog_text
    assert "| `commercial-game-factory` |" in catalog_text

    manifest = json.loads(_read(DOCS_MANIFEST))
    source_entries = {entry["path"]: entry["type"] for entry in manifest["sources"]}
    assert (
        source_entries.get("skills/_shared/protocols/commercial-game-factory.md")
        == "operations"
    )
    assert (
        "skills/_shared/protocols/commercial-game-factory.md"
        in manifest["privacy"]["allow"]
    )

    inventory = json.loads(_read(INSTRUCTION_INVENTORY))
    inventory_entries = {
        entry["path"]: entry["authority"] for entry in inventory["sources"]
    }
    assert (
        inventory_entries.get("skills/_shared/protocols/commercial-game-factory.md")
        == "shared_protocol"
    )


def test_zero_em_or_en_dashes_in_new_commercial_factory_surfaces() -> None:
    surfaces = {
        "skills/_shared/protocols/commercial-game-factory.md": _read(
            COMMERCIAL_FACTORY
        ),
        "tests/unit_tests/test_commercial_game_factory.py": _read(Path(__file__)),
        "skills/_shared/protocols/game-store-compliance-2027.md#Section6": _between(
            _read(STORE_COMPLIANCE),
            "## 6. Regional & 2026-2027 Mandatory Compliance Checks",
            "## 7. Store Featuring Readiness & Original IP Guard",
        ),
        "skills/_shared/protocols/game-store-compliance-2027.md#Section7": _between(
            _read(STORE_COMPLIANCE),
            "## 7. Store Featuring Readiness & Original IP Guard",
        ),
        "skills/_shared/protocols/game-evaluation-rubric.md#Section5": _between(
            _read(EVALUATION_RUBRIC),
            "## 5. Commercial & Store Featuring Gate Signals",
        ),
        "skills/_shared/protocols/game-studio-pipeline.md#StopGates": _between(
            _read(STUDIO_PIPELINE),
            "### Commercial 8-Stage Stop-Gates",
            "## Session Close",
        ),
    }

    for label, text in surfaces.items():
        for dash in FORBIDDEN_DASHES:
            assert dash not in text, f"forbidden dash {dash!r} found in {label}"


def test_permanent_google_play_vietnam_exclusion_clause() -> None:
    compliance_section6 = _between(
        _read(STORE_COMPLIANCE),
        "## 6. Regional & 2026-2027 Mandatory Compliance Checks",
        "## 7. Store Featuring Readiness & Original IP Guard",
    )
    for token in (
        "2026-12-09",
        "VN",
        "Production -> Countries/regions",
        "Publishing overview",
        "Send changes for review",
        "all live and future",
        "Decree 147/2024/ND-CP",
    ):
        assert token in compliance_section6

    factory_section8_4 = _between(
        _read(COMMERCIAL_FACTORY),
        "### 8.4 Store Featuring Loop",
    )
    for token in (
        "2026-12-09",
        "VN",
        "Production -> Countries/regions",
        "Publishing overview",
        "all live and future",
        "game-store-compliance-2027.md",
    ):
        assert token in factory_section8_4
