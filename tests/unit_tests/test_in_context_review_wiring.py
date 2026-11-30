"""Contract and Asset Card gate-walk tests for the P3 in-context review harness."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from tests.unit_tests.test_style_contract import valid_contract

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = ROOT / "skills" / "_shared" / "protocols" / "game-art-production-pipeline.md"
TRACKS = (
    ROOT
    / "skills"
    / "art-director"
    / "contracts"
    / "game-art-production-tracks.v1.json"
)
ASSET_CARD = ROOT / "scripts" / "art-direction" / "asset-card.py"
READ_CHECK = ROOT / "scripts" / "art-direction" / "read-check.py"
IDENTITY_DRIFT = ROOT / "scripts" / "art-direction" / "identity-drift.py"
SPRITE_QC = ROOT / "scripts" / "art-direction" / "sprite-anim-qc.py"


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _norm(text: str) -> str:
    return " ".join(text.split())


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run_py(
    script: Path, *argv: str, cwd: Path | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(script), *argv],
        cwd=cwd or ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def _fill_rect(
    img, x0: int, y0: int, w: int, h: int, rgba: tuple[int, int, int, int]
) -> None:
    r, g, b, a = rgba
    for y in range(y0, y0 + h):
        for x in range(x0, x0 + w):
            img.set_rgba(x, y, r, g, b, a)


def _make_character_png(qc, path: Path, *, shift_x: int = 0) -> Path:
    """Synthetic transparent character figure with asymmetric silhouette and value contrast."""
    img = qc.RGBAImage(64, 96, bytearray(64 * 96 * 4))
    # Head (light gold)
    _fill_rect(img, 24 + shift_x, 10, 16, 16, (230, 195, 95, 255))
    # Torso (cobalt blue)
    _fill_rect(img, 18 + shift_x, 26, 28, 34, (45, 95, 190, 255))
    # Asymmetric shield on left arm (crimson)
    _fill_rect(img, 8 + shift_x, 30, 10, 24, (195, 55, 65, 255))
    # Legs (dark slate)
    _fill_rect(img, 20 + shift_x, 60, 10, 26, (50, 55, 70, 255))
    _fill_rect(img, 34 + shift_x, 60, 10, 26, (50, 55, 70, 255))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(qc.encode_png(img))
    return path


def _make_scene_png(qc, path: Path, *, accent: tuple[int, int, int, int]) -> Path:
    """Synthetic opaque gameplay/lineup scene with clear foreground/background separation."""
    img = qc.RGBAImage(128, 96, bytearray(128 * 96 * 4))
    _fill_rect(img, 0, 0, 128, 96, (95, 100, 105, 255))
    _fill_rect(img, 44, 20, 40, 56, accent)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(qc.encode_png(img))
    return path


def _advance(
    root: Path,
    card: Path,
    stage: str,
    reviewer: str,
    evidence_map: dict[str, str],
    *,
    verdict: str = "PASS",
    extra: tuple[str, ...] = (),
) -> subprocess.CompletedProcess[str]:
    args = [
        "advance",
        "--card",
        str(card),
        "--stage",
        stage,
        "--verdict",
        verdict,
        "--reviewer",
        reviewer,
        "--root",
        str(root),
    ]
    for kind, rel_path in sorted(evidence_map.items()):
        args += ["--evidence", f"{kind}={rel_path}"]
    args.extend(extra)
    return _run_py(ASSET_CARD, *args, cwd=root)


def _walk_slice_character_to(
    root: Path,
    stop: str,
    *,
    overrides: dict[str, dict[str, str]] | None = None,
) -> Path:
    card_mod = _load_module("asset_card_p3_wiring", ASSET_CARD)
    contract = root / "contract.json"
    contract.write_text(json.dumps(valid_contract()), encoding="utf-8")
    card = root / "card.json"
    init_res = _run_py(
        ASSET_CARD,
        "init",
        "--card",
        str(card),
        "--asset-id",
        "character/knight",
        "--track",
        "character",
        "--representation",
        "2d",
        "--tier",
        "slice",
        "--contract",
        str(contract),
        cwd=root,
    )
    assert init_res.returncode == 0, init_res.stderr

    stages = {
        s["id"]: s for s in card_mod.track_stages(card_mod.load_tracks(), "character")
    }
    stage_overrides = overrides or {}
    while (current := json.loads(card.read_text(encoding="utf-8"))["stage"]) != stop:
        if current == "rig":
            res = _advance(
                root,
                card,
                current,
                "animation-engineer",
                {},
                verdict="N/A",
                extra=("--rationale", "frame-by-frame 2d sprite"),
            )
            assert res.returncode == 0, res.stderr
            continue
        kinds = card_mod.required_kinds(stages[current], "slice", "2d")
        ev_map: dict[str, str] = {}
        for kind in kinds:
            if current in stage_overrides and kind in stage_overrides[current]:
                ev_map[kind] = stage_overrides[current][kind]
            else:
                stub = root / "ev" / f"{current}-{kind}.txt"
                stub.parent.mkdir(parents=True, exist_ok=True)
                stub.write_text(f"{current} {kind}", encoding="utf-8")
                ev_map[kind] = f"ev/{stub.name}"
        res = _advance(root, card, current, "art-director", ev_map)
        assert res.returncode == 0, f"{current}: {res.stderr}"
    return card


def test_in_context_tools_walk_slice_character_card_to_verified_in_engine_review(
    tmp_path: Path,
) -> None:
    qc = _load_module("sprite_anim_qc_p3_wiring", SPRITE_QC)
    ev_dir = tmp_path / "ev"
    ev_dir.mkdir()

    # 1. Generate real scale-read PNG via read-check.py --silhouette --target-height
    source_char = _make_character_png(qc, ev_dir / "hero-concept.png")
    scale_read = ev_dir / "scale-read.png"
    scale_res = _run_py(
        READ_CHECK,
        str(source_char),
        "--silhouette",
        "--target-height",
        "48",
        "--silhouette-out",
        str(scale_read),
    )
    assert scale_res.returncode == 0, scale_res.stderr
    assert scale_read.is_file()
    assert qc.decode_png(scale_read).height == 48

    # 2. Generate real identity-check side-by-side PNG via identity-drift.py
    model_sheet = _make_character_png(qc, ev_dir / "model-sheet-front.png", shift_x=0)
    candidate_render = _make_character_png(qc, ev_dir / "render-front.png", shift_x=2)
    identity_check = ev_dir / "identity-check.png"
    drift_res = _run_py(
        IDENTITY_DRIFT,
        "--reference",
        str(model_sheet),
        "--candidate",
        str(candidate_render),
        "--out",
        str(identity_check),
    )
    assert drift_res.returncode == 0, drift_res.stderr
    assert identity_check.is_file()
    drift_img = qc.decode_png(identity_check)
    assert drift_img.width > drift_img.height

    # 3. Generate gameplay-camera.png, lineup.png, and real grayscale-capture PNG via read-check.py
    gameplay_png = _make_scene_png(
        qc, ev_dir / "gameplay-camera.png", accent=(235, 225, 80, 255)
    )
    lineup_png = _make_scene_png(qc, ev_dir / "lineup.png", accent=(220, 140, 70, 255))
    grayscale_png = ev_dir / "gameplay-camera-grayscale.png"
    squint_png = ev_dir / "gameplay-camera-squint.png"
    gray_res = _run_py(
        READ_CHECK,
        str(gameplay_png),
        "--grayscale-out",
        str(grayscale_png),
        "--squint-out",
        str(squint_png),
    )
    assert gray_res.returncode == 0, gray_res.stderr
    assert grayscale_png.is_file()
    assert qc.decode_png(grayscale_png).width == 128

    # 4. Walk slice-tier character Asset Card through silhouette, production-asset, and in-engine-review
    card = _walk_slice_character_to(
        tmp_path,
        "in-engine-review",
        overrides={
            "silhouette": {"scale-read": "ev/scale-read.png"},
            "production-asset": {"identity-check": "ev/identity-check.png"},
        },
    )
    review_res = _advance(
        tmp_path,
        card,
        "in-engine-review",
        "vision-review",
        {
            "gameplay-camera-capture": "ev/gameplay-camera.png",
            "grayscale-capture": "ev/gameplay-camera-grayscale.png",
            "lineup-capture": "ev/lineup.png",
        },
    )
    assert review_res.returncode == 0, review_res.stderr

    card_data = json.loads(card.read_text(encoding="utf-8"))
    assert card_data["stage"] == "lock"

    # Every tool-generated artifact is recorded with its exact SHA-256 digest.
    recorded = {
        (gate["stage"], item["kind"]): item["sha256"]
        for gate in card_data["gates"]
        for item in gate.get("evidence", [])
    }
    assert recorded[("silhouette", "scale-read")] == _sha256(scale_read)
    assert recorded[("production-asset", "identity-check")] == _sha256(identity_check)
    assert recorded[("in-engine-review", "gameplay-camera-capture")] == _sha256(
        gameplay_png
    )
    assert recorded[("in-engine-review", "grayscale-capture")] == _sha256(grayscale_png)
    assert recorded[("in-engine-review", "lineup-capture")] == _sha256(lineup_png)

    # 5. asset-card.py verify exits 0 against the contract and hashed artifacts
    verify_res = _run_py(
        ASSET_CARD,
        "verify",
        "--card",
        str(card),
        "--root",
        str(tmp_path),
        "--contract",
        str(tmp_path / "contract.json"),
        cwd=tmp_path,
    )
    assert verify_res.returncode == 0, verify_res.stderr
    assert json.loads(verify_res.stdout)["ok"] is True


@pytest.mark.parametrize(
    ("stage", "present", "missing_kind"),
    [
        ("silhouette", {"thumbnails": "ev/thumbnails.txt"}, "scale-read"),
        (
            "production-asset",
            {"source-asset": "ev/source.txt", "import-receipt": "ev/import.json"},
            "identity-check",
        ),
        (
            "in-engine-review",
            {
                "gameplay-camera-capture": "ev/gameplay-camera.png",
                "lineup-capture": "ev/lineup.png",
            },
            "grayscale-capture",
        ),
        (
            "in-engine-review",
            {
                "gameplay-camera-capture": "ev/gameplay-camera.png",
                "grayscale-capture": "ev/gameplay-camera-grayscale.png",
            },
            "lineup-capture",
        ),
    ],
)
def test_missing_in_context_evidence_kind_fails_asset_card_advance(
    tmp_path: Path,
    stage: str,
    present: dict[str, str],
    missing_kind: str,
) -> None:
    card = _walk_slice_character_to(tmp_path, stage)
    for rel in present.values():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("evidence", encoding="utf-8")

    before = card.read_text(encoding="utf-8")
    res = _advance(tmp_path, card, stage, "vision-review", present)
    assert res.returncode != 0
    assert f"missing evidence: ['{missing_kind}']" in res.stderr
    assert card.read_text(encoding="utf-8") == before


# --------------------------------------------------------------- docs contract

PROTOCOL_EVIDENCE_NEEDLES = (
    "`scale-read` | Solid black silhouette scaled to gameplay pixel height via `scripts/art-direction/read-check.py --silhouette --target-height`",
    "`identity-check` | Side-by-side `reference \\| candidate \\| overlay/diff` pre-filter PNG from `scripts/art-direction/identity-drift.py` (visual review of the side-by-side image still governs)",
    "`gameplay-camera-capture`, `lineup-capture` | Still captures (`gameplay-camera.png`, `lineup.png`) from `scripts/art-direction/capture-motion-strip.mjs --mode still --shots gameplay,lineup`",
    "`grayscale-capture` | ITU-R BT.709 luminance grayscale capture from `scripts/art-direction/read-check.py --grayscale-out` (also callable via `capture-motion-strip.mjs --mode still --read-check`)",
)

PROTOCOL_HARNESS_NEEDLES = (
    "Five in-context review evidence kinds have repository tools so gates check reproducible artifacts instead of ad-hoc screenshots:",
    "`scale-read` | `scripts/art-direction/read-check.py <image.png> --silhouette --target-height <px> --silhouette-out <path>`",
    "`grayscale-capture` | `scripts/art-direction/read-check.py <capture.png> --grayscale-out <path> [--squint-out <path>] [--regions <json>]` (also callable via `capture-motion-strip.mjs --mode still --read-check`)",
    "`identity-check` | `scripts/art-direction/identity-drift.py --reference <model-sheet.png> --candidate <render.png> --out <path>`",
    "`gameplay-camera-capture` | `scripts/art-direction/capture-motion-strip.mjs --url <local-url> --out-dir <dir> --mode still --shots gameplay,lineup` | `gameplay-camera.png`",
    "`lineup-capture` | `scripts/art-direction/capture-motion-strip.mjs --url <local-url> --out-dir <dir> --mode still --shots gameplay,lineup` | `lineup.png`",
    "`scripts/art-direction/identity-drift.py` is a deterministic pre-filter for gross drift (wrong proportions, recolor, missing major shapes, or value inversion). It does not replace `art-director` or `vision-review` visual judgment of the side-by-side image, which still governs the gate.",
    "CLI thresholds in `read-check.py` and `identity-drift.py` (`--min-contrast`, `--min-iou`, `--max-aspect-drift`, `--max-profile-drift`, `--max-palette-delta-e`, `--min-value-corr`) are documented starting values, not universal aesthetic rules.",
    "if `window.__forgewrightCapture.setShot` is absent and no explicit `--shot-fallback query|hash` is passed, it exits `2` (`UNVERIFIED`).",
    "python3 scripts/art-direction/asset-card.py advance --card art/cards/knight.json \\ --stage silhouette --verdict PASS --reviewer concept-artist \\ --evidence thumbnails=art/knight/thumbnails.png \\ --evidence scale-read=art/knight/scale-read.png",
    "python3 scripts/art-direction/asset-card.py advance --card art/cards/knight.json \\ --stage production-asset --verdict PASS --reviewer art-director \\ --evidence source-asset=art/knight/knight.png \\ --evidence identity-check=art/knight/identity-check.png \\ --evidence import-receipt=art/knight/import-receipt.json",
    "python3 scripts/art-direction/asset-card.py advance --card art/cards/knight.json \\ --stage in-engine-review --verdict PASS --reviewer vision-review \\ --evidence gameplay-camera-capture=art/knight/review/gameplay-camera.png \\ --evidence grayscale-capture=art/knight/review/gameplay-camera-grayscale.png \\ --evidence lineup-capture=art/knight/review/lineup.png",
)

SKILL_POINTER_CASES = [
    (
        "skills/vision-review/SKILL.md",
        [
            "`node scripts/art-direction/capture-motion-strip.mjs --url <local-url> --out-dir <shots> --mode still --shots gameplay,lineup [--read-check]` (produces `gameplay-camera-capture` as `gameplay-camera.png`, `lineup-capture` as `lineup.png`, and optional `grayscale-capture` + squint reads)",
            "`python3 scripts/art-direction/read-check.py <capture.png> --grayscale-out <gray.png> --squint-out <squint.png> [--regions <regions.json>]` (produces `grayscale-capture`, squint/value histogram, and `--silhouette --target-height <px> --silhouette-out <scale.png>` for `scale-read`; CLI thresholds are documented starting values, not universal aesthetic rules)",
            "`python3 scripts/art-direction/identity-drift.py --reference <model-sheet-view.png> --candidate <render.png> --out <identity-check.png>` (deterministic pre-filter for gross drift emitting the side-by-side `identity-check` artifact; visual judgment of the side-by-side image still governs)",
        ],
    ),
    (
        "skills/vision-review/LITE.md",
        [
            "`sprite-anim-qc.py` / `validate-shaders.py` / `capture-motion-strip.mjs --mode still` / `read-check.py` / `identity-drift.py` (game animation, VFX, and in-context review)",
        ],
    ),
    (
        "skills/art-director/SKILL.md",
        [
            "Generate that deterministic `identity-check` side-by-side pre-filter with `scripts/art-direction/identity-drift.py` (visual review of the side-by-side image still governs; see [game-art-production-pipeline.md](../_shared/protocols/game-art-production-pipeline.md#in-context-review-harness)).",
        ],
    ),
    (
        "skills/technical-artist/SKILL.md",
        [
            "For character `production-asset` gates, generate the side-by-side `identity-check` pre-filter against the approved model sheet with `scripts/art-direction/identity-drift.py` (see [game-art-production-pipeline.md](../_shared/protocols/game-art-production-pipeline.md#in-context-review-harness)).",
        ],
    ),
    (
        "skills/concept-artist/SKILL.md",
        [
            "For the character `silhouette` gate, generate `scale-read` evidence at gameplay pixel height with `scripts/art-direction/read-check.py --silhouette --target-height <px> --silhouette-out <path>` (see [game-art-production-pipeline.md](../_shared/protocols/game-art-production-pipeline.md#in-context-review-harness)).",
        ],
    ),
]


def test_protocol_in_context_review_harness_maps_all_five_evidence_kinds() -> None:
    text = PROTOCOL.read_text(encoding="utf-8")
    assert re.search(r"^version:\s*1\.2\.0$", text, re.M), (
        "protocol version not bumped to 1.2.0"
    )

    evidence_section = _norm(text.split("## Evidence Kinds", 1)[1].split("\n## ", 1)[0])
    for needle in PROTOCOL_EVIDENCE_NEEDLES:
        assert needle in evidence_section, f"{needle!r} missing from ## Evidence Kinds"

    harness_raw = text.split("## In-Context Review Harness", 1)[1].split("\n## ", 1)[0]
    harness_section = _norm(harness_raw)
    for needle in PROTOCOL_HARNESS_NEEDLES:
        assert needle in harness_section, (
            f"{needle!r} missing from ## In-Context Review Harness"
        )

    # Verify every evidence kind in the harness table matches the tracks contract.
    tracks = json.loads(TRACKS.read_text(encoding="utf-8"))["tracks"]
    known_kinds = {
        item["kind"]
        for track in tracks.values()
        for stage in track["stages"]
        for item in stage.get("evidence", [])
    }
    table_kinds = {
        re.match(r"^\|\s*`([a-z-]+)`\s*\|", line).group(1)
        for line in harness_raw.splitlines()
        if line.startswith("| `")
    }
    assert table_kinds == {
        "scale-read",
        "grayscale-capture",
        "identity-check",
        "gameplay-camera-capture",
        "lineup-capture",
    }
    assert table_kinds <= known_kinds


@pytest.mark.parametrize(("rel_path", "needles"), SKILL_POINTER_CASES)
def test_vision_review_and_owner_skills_wire_in_context_review_tools(
    rel_path: str, needles: list[str]
) -> None:
    text = _norm((ROOT / rel_path).read_text(encoding="utf-8"))
    for needle in needles:
        assert needle in text, f"{needle!r} missing from {rel_path}"
