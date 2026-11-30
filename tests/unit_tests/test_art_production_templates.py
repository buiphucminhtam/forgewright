"""Stage prompt templates stay bound to the art production tracks and skills."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ROOT / "skills" / "art-director" / "prompt-templates" / "game-production"
TRACKS = (
    ROOT
    / "skills"
    / "art-director"
    / "contracts"
    / "game-art-production-tracks.v1.json"
)
PROTOCOL = ROOT / "skills" / "_shared" / "protocols" / "game-art-production-pipeline.md"

STAGE_RE = re.compile(r"^- \*\*Asset Card stage:\*\* `([a-z-]+)/([a-z-]+)`$", re.M)
KINDS_RE = re.compile(r"^- \*\*Evidence kinds:\*\* (.+)$", re.M)
EXPECTED = {
    "character-model-sheet.md",
    "character-expression-sheet.md",
    "environment-paintover.md",
    "environment-modular-kit.md",
    "environment-tileset.md",
}


def _stage_kinds() -> dict[tuple[str, str], set[str]]:
    tracks = json.loads(TRACKS.read_text(encoding="utf-8"))["tracks"]
    return {
        (track, stage["id"]): {item["kind"] for item in stage.get("evidence", [])}
        for track, body in tracks.items()
        for stage in body["stages"]
    }


def _binding(path: Path) -> tuple[str, str, list[str]]:
    text = path.read_text(encoding="utf-8")
    stage = STAGE_RE.findall(text)
    kinds = KINDS_RE.findall(text)
    assert len(stage) == 1 and len(kinds) == 1, f"{path.name} needs one binding"
    return stage[0][0], stage[0][1], re.findall(r"`([a-z-]+)`", kinds[0])


def test_expected_stage_templates_exist() -> None:
    assert {p.name for p in TEMPLATES.glob("*.md")} == EXPECTED


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_template_binding_matches_track_contract(name: str) -> None:
    track, stage, kinds = _binding(TEMPLATES / name)
    known = _stage_kinds()
    assert (track, stage) in known, f"{name}: unknown stage {track}/{stage}"
    assert kinds, f"{name}: no evidence kinds"
    assert set(kinds) <= known[(track, stage)], f"{name}: kinds not in {stage}"


def test_protocol_table_lists_every_template_with_its_binding() -> None:
    protocol = PROTOCOL.read_text(encoding="utf-8")
    section = protocol.split("## Stage Prompt Templates", 1)[1].split("\n## ", 1)[0]
    rows = [line for line in section.splitlines() if line.startswith("| `")]
    by_template = {}
    for row in rows:
        cells = [cell.strip() for cell in row.strip("|").split("|")]
        stage = re.match(r"`([a-z-]+/[a-z-]+)`", cells[0]).group(1)
        by_template[cells[1].strip("`")] = (stage, re.findall(r"`([a-z-]+)`", cells[2]))
    assert set(by_template) == EXPECTED
    for name, (stage, kinds) in by_template.items():
        track, stage_id, template_kinds = _binding(TEMPLATES / name)
        assert stage == f"{track}/{stage_id}", name
        assert kinds == template_kinds, name


def _norm(text: str) -> str:
    return " ".join(text.split())


def _template(name: str) -> str:
    return _norm((TEMPLATES / name).read_text(encoding="utf-8"))


def test_environment_templates_consume_level_metrics() -> None:
    for name in EXPECTED:
        if name.startswith("environment-"):
            assert "[ENVIRONMENT_METRICS]" in _template(name), name
    # The lineup height unit comes from the level metrics.
    assert "units from the environment metrics" in _template("character-model-sheet.md")


@pytest.mark.parametrize(
    ("name", "needles"),
    [
        (
            "character-model-sheet.md",
            [
                "This sheet becomes the identity anchor.",
                "conditioned on it as the SUBJECT reference role",
                "`identity-check` compares output against it",
                "Do not start it before the `resolve` gate passed",
                "Light the sheet by `[SHEET_LIGHTING_RULE]`",
            ],
        ),
        (
            "character-expression-sheet.md",
            [
                "**Reviewed turnaround (same stage):** [REVIEWED_TURNAROUND]",
                "turnaround of this same stage, used as the SUBJECT reference role",
                "turnaround, scale lineup and expression sheet are all approved together",
            ],
        ),
        (
            "environment-paintover.md",
            [
                "**Greybox capture (source image):** [GREYBOX_CAPTURE]",
                "The greybox must already have passed its gate",
                "never new walkable space or blockers",
                "**Camera:** the greybox capture's gameplay camera, unchanged",
            ],
        ),
    ],
)
def test_templates_keep_identity_and_greybox_rules(
    name: str, needles: list[str]
) -> None:
    text = _template(name)
    for needle in needles:
        assert needle in text, f"{needle!r} missing from {name}"


def test_protocol_section_binds_model_sheet_as_identity_anchor() -> None:
    protocol = PROTOCOL.read_text(encoding="utf-8")
    section = _norm(
        protocol.split("## Stage Prompt Templates", 1)[1].split("\n## ", 1)[0]
    )
    for needle in (
        "it is the `SUBJECT` reference for every later prompt for that character",
        "`identity-check` is a side-by-side against it at the same view and scale",
        "level-designer's `blockout-specs/metrics.md`",
    ):
        assert needle in section, needle


METRIC_ROWS = (
    "| Character height (and in tiles for 2D) |",
    "| Door, corridor and opening widths |",
    "| Storey / ceiling height, cover height |",
    "| Jump height and gap distance |",
    "| Gameplay camera (height, angle, FOV or zoom) |",
    "| Grid or tile unit |",
)


@pytest.mark.parametrize(
    ("path", "needles"),
    [
        (
            "skills/concept-artist/SKILL.md",
            [
                "prompt-templates/game-production/",
                "the approved sheet becomes the identity anchor for every later generation",
                "paint over the passed greybox capture from the gameplay camera",
                "never over an untested layout",
                "Record each approved sheet with `asset-card.py advance`",
            ],
        ),
        (
            "skills/concept-artist/LITE.md",
            [
                "prompt-templates/game-production/",
                "the environment paintover over the passed greybox",
            ],
        ),
        (
            "skills/art-director/SKILL.md",
            [
                "[stage prompt templates](prompt-templates/game-production/)",
                "every character prompt binds it as the `SUBJECT` reference role",
                "`identity-check` evidence is a side-by-side of the new asset",
            ],
        ),
        (
            "skills/art-director/LITE.md",
            [
                "prompt-templates/game-production/",
                "bind the passed model sheet as `SUBJECT` reference",
                "require a side-by-side `identity-check`",
            ],
        ),
        (
            "skills/level-designer/SKILL.md",
            [
                "is also the `metrics` evidence for each environment Asset Card's "
                "`brief-metrics` stage",
                "| Art-facing metric | Used by |",
                *METRIC_ROWS,
                "record a gameplay-camera capture as `greybox-capture`",
                "the playtest result as `playtest-note`",
            ],
        ),
        (
            "skills/level-designer/LITE.md",
            [
                "record it as `brief-metrics` `metrics` evidence",
                "the playtested greybox as `greybox-capture` + `playtest-note`",
                "gameplay camera and grid unit",
            ],
        ),
    ],
)
def test_skills_route_stage_sheets_to_templates(path: str, needles: list[str]) -> None:
    text = _norm((ROOT / path).read_text(encoding="utf-8"))
    for needle in needles:
        assert needle in text, f"{needle!r} missing from {path}"


# --------------------------------------------------- templates drive the gates


def _card_tool():
    import importlib.util
    import sys

    spec = importlib.util.spec_from_file_location(
        "asset_card_for_templates",
        ROOT / "scripts" / "art-direction" / "asset-card.py",
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _template_kinds_by_stage() -> dict[tuple[str, str], list[set[str]]]:
    """Group template kinds per stage; alternatives (2D/3D) stay separate."""
    grouped: dict[tuple[str, str], list[set[str]]] = {}
    for name in sorted(EXPECTED):
        track, stage, kinds = _binding(TEMPLATES / name)
        grouped.setdefault((track, stage), []).append(set(kinds))
    return grouped


def _walk(tool, root: Path, track: str, stop: str, cli) -> Path:
    from tests.unit_tests.test_style_contract import valid_contract

    contract = root / "contract.json"
    contract.write_text(json.dumps(valid_contract()), encoding="utf-8")
    card = root / "card.json"
    assert (
        cli(
            "init",
            "--card",
            str(card),
            "--asset-id",
            f"{track}/hero",
            "--track",
            track,
            "--representation",
            "3d",
            "--tier",
            "production",
            "--contract",
            str(contract),
        )
        == 0
    )
    stages = {s["id"]: s for s in tool.track_stages(tool.load_tracks(), track)}
    while (current := json.loads(card.read_text(encoding="utf-8"))["stage"]) != stop:
        kinds = tool.required_kinds(stages[current], "production", "3d")
        assert _advance(root, card, current, kinds, cli) == 0, current
    return card


def _advance(root: Path, card: Path, stage: str, kinds, cli) -> int:
    args = ["advance", "--card", str(card), "--stage", stage, "--verdict", "PASS"]
    args += ["--reviewer", "art-director", "--root", str(root)]
    for kind in sorted(kinds):
        path = root / "ev" / f"{stage}-{kind}.txt"
        path.parent.mkdir(exist_ok=True)
        path.write_text(f"{stage} {kind}", encoding="utf-8")
        args += ["--evidence", f"{kind}=ev/{path.name}"]
    return cli(*args)


def _check_templates_drive_gates(tmp_path: Path, cli) -> None:
    tool = _card_tool()
    for (track, stage), alternatives in sorted(_template_kinds_by_stage().items()):
        merged = set().union(*alternatives)
        # Alternatives that declare the same kinds (2D tileset vs 3D kit) must
        # each pass alone; complementary sheets (turnaround + expression) pass
        # together.
        options = (
            alternatives if len({frozenset(a) for a in alternatives}) == 1 else [merged]
        )
        for index, kinds in enumerate(options):
            root = tmp_path / f"{track}-{stage}-{index}"
            root.mkdir()
            card = _walk(tool, root, track, stage, cli)
            missing = set(
                tool.required_kinds(
                    {s["id"]: s for s in tool.track_stages(tool.load_tracks(), track)}[
                        stage
                    ],
                    "production",
                    "3d",
                )
            ) - set(kinds)
            assert not missing, f"{track}/{stage} templates miss {missing}"
            assert _advance(root, card, stage, kinds, cli) == 0, f"{track}/{stage}"
            assert json.loads(card.read_text(encoding="utf-8"))["stage"] != stage


def test_template_evidence_passes_asset_card_gates_in_process(tmp_path: Path) -> None:
    tool = _card_tool()
    _check_templates_drive_gates(tmp_path, lambda *argv: tool.main(list(argv)))


def test_template_evidence_passes_asset_card_gates_via_cli(tmp_path: Path) -> None:
    import subprocess
    import sys

    script = ROOT / "scripts" / "art-direction" / "asset-card.py"

    def cli(*argv: str) -> int:
        return subprocess.run(
            [sys.executable, str(script), *argv], capture_output=True, check=False
        ).returncode

    _check_templates_drive_gates(tmp_path, cli)
