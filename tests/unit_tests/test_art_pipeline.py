from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from tests.unit_tests.test_style_contract import valid_contract
from tests.unit_tests.test_visual_evidence import (
    evidence_card,
    visual_basis,
    write_bundle,
)


ROOT = Path(__file__).resolve().parents[2]
PIPELINE = ROOT / "scripts" / "art-direction" / "art-pipeline.sh"
REVIEWER = ROOT / "scripts" / "art-direction" / "vision-review.sh"


def find_bash() -> str:
    discovered = shutil.which("bash")
    if discovered:
        return discovered
    if os.name == "nt":
        for base in dict.fromkeys(
            filter(
                None,
                (
                    os.environ.get("ProgramFiles"),
                    os.environ.get("ProgramW6432"),
                    os.environ.get("ProgramFiles(x86)"),
                ),
            )
        ):
            candidate = Path(base) / "Git" / "bin" / "bash.exe"
            if candidate.is_file():
                return str(candidate)
    return "/bin/bash" if os.name != "nt" else "bash"


BASH = find_bash()


def write_contract(tmp_path: Path, *, approved: bool = True) -> Path:
    value = valid_contract()
    if not approved:
        value["approval"] = {"status": "draft"}
    path = tmp_path / "contract.json"
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def add_evidence_env(tmp_path: Path, env: dict[str, str]) -> None:
    cards = [evidence_card(f"product-{index}") for index in range(1, 4)]
    basis = visual_basis([str(card["id"]) for card in cards])
    basis_path, cards_dir = write_bundle(tmp_path, cards, basis)
    env["VISUAL_BASIS_PATH"] = basis_path.as_posix()
    env["VISUAL_EVIDENCE_CARDS_DIR"] = cards_dir.as_posix()
    env["PYTHONIOENCODING"] = "utf-8"


def test_generate_uses_contract_compiler_and_has_no_placeholders(
    tmp_path: Path,
) -> None:
    contract = write_contract(tmp_path)
    env = os.environ.copy()
    env["PROJECT_STYLE_GUIDE"] = contract.as_posix()
    add_evidence_env(tmp_path, env)
    if os.name != "nt":
        env["PATH"] = "/usr/bin:/bin"

    result = subprocess.run(
        [BASH, PIPELINE.as_posix(), "generate", "character", "clockwork-fox"],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "clockwork-fox" in result.stdout
    assert "#123456" in result.stdout
    assert "[HEAD_BODY_RATIO]" not in result.stdout


def test_generate_rejects_draft_contract(tmp_path: Path) -> None:
    contract = write_contract(tmp_path, approved=False)
    env = os.environ.copy()
    env["PROJECT_STYLE_GUIDE"] = contract.as_posix()
    add_evidence_env(tmp_path, env)

    result = subprocess.run(
        [BASH, PIPELINE.as_posix(), "generate", "icon", "coin"],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode != 0
    assert "approval.status must be approved" in result.stderr


def test_reviewer_parses_style_guide_and_type_flags(tmp_path: Path) -> None:
    contract = write_contract(tmp_path)
    image = tmp_path / "asset.png"
    image.write_bytes(b"not-a-real-png")
    scores = tmp_path / "scores"
    argv_log = tmp_path / "claude-argv.txt"
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_claude = fake_bin / "claude"
    fake_claude.write_text(
        "#!/usr/bin/env bash\n"
        'printf \'%s\\n\' "$@" > "$FAKE_CLAUDE_ARGV_LOG"\n'
        'printf \'%s\\n\' \'{"scores":{"palette_adherence":9,"anatomy":9,"style_consistency":9,"reference_fidelity":9,"silhouette":9,"engine_readiness":9},"issues":[],"strengths":[],"regeneration_hints":[],"summary":"ok"}\'\n',
        encoding="utf-8",
    )
    fake_claude.chmod(0o755)
    env = os.environ.copy()
    env["PATH"] = (
        f"{fake_bin}{os.pathsep}{env.get('PATH', '')}"
        if os.name == "nt"
        else f"{fake_bin}:/usr/bin:/bin"
    )
    env["FAKE_CLAUDE_ARGV_LOG"] = argv_log.as_posix()
    env["ART_REVIEW_SCORES_DIR"] = scores.as_posix()
    add_evidence_env(tmp_path, env)

    result = subprocess.run(
        [
            BASH,
            REVIEWER.as_posix(),
            "review",
            image.as_posix(),
            "--style-guide",
            contract.as_posix(),
            "--type",
            "game-2d",
        ],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    logged = argv_log.read_text(encoding="utf-8")
    assert "#123456" in logged
    assert "2D game asset" in logged
    report = scores / f"{image.name}.review.json"
    assert report.is_file()
    assert json.loads(report.read_text(encoding="utf-8"))["verdict"] == "APPROVE"


def test_reviewer_supports_temporal_animation_and_vfx_types_without_score_override(
    tmp_path: Path,
) -> None:
    contract = write_contract(tmp_path)
    image = tmp_path / "slash-strip.png"
    image.write_bytes(b"strip-placeholder")
    scores = tmp_path / "scores"
    argv_log = tmp_path / "adapter-argv.txt"
    fake_adapter = tmp_path / "reviewer.sh"
    fake_adapter.write_text(
        "#!/usr/bin/env bash\n"
        'cat > "$FAKE_CLAUDE_ARGV_LOG"\n'
        'printf \'%s\\n\' \'{"scores":{"gameplay_readability":3,"temporal_progression":8,"value_and_contrast":8,"overlap_and_clutter":8,"style_consistency":8,"reference_fidelity":8},"issues":[],"strengths":["clear silhouette"],"regeneration_hints":[],"summary":"ok"}\'\n',
        encoding="utf-8",
    )
    fake_adapter.chmod(0o755)
    env = os.environ.copy()
    env["FORGEWRIGHT_VISION_REVIEWER_CMD"] = fake_adapter.as_posix()
    env["FAKE_CLAUDE_ARGV_LOG"] = argv_log.as_posix()
    env["ART_REVIEW_SCORES_DIR"] = scores.as_posix()
    add_evidence_env(tmp_path, env)

    result = subprocess.run(
        [
            BASH,
            REVIEWER.as_posix(),
            "review",
            image.as_posix(),
            "--style-guide",
            contract.as_posix(),
            "--type",
            "vfx",
        ],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    prompt_text = argv_log.read_text(encoding="utf-8")
    assert "temporal game VFX strip" in prompt_text
    report = json.loads((scores / f"{image.name}.review.json").read_text(encoding="utf-8"))
    # Scores are telemetry only: a raw score <=3 with zero findings must NOT auto-REJECT.
    assert report["verdict"] == "APPROVE"


def test_reviewer_preserves_unverified_and_handles_opaque_frame_directory(
    tmp_path: Path,
) -> None:
    import struct
    import zlib

    def make_opaque_png(dest: Path, r: int, g: int, b: int) -> None:
        def chunk(kind: bytes, payload: bytes) -> bytes:
            crc = zlib.crc32(kind + payload) & 0xFFFFFFFF
            return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", crc)

        row = b"\x00" + bytes([r, g, b, 255]) * 16
        dest.write_bytes(
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", 16, 16, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(row * 16))
            + chunk(b"IEND", b"")
        )

    contract = write_contract(tmp_path)
    frames_dir = tmp_path / "opaque_frames"
    frames_dir.mkdir()
    make_opaque_png(frames_dir / "f0.png", 40, 60, 120)
    make_opaque_png(frames_dir / "f1.png", 80, 100, 160)

    scores = tmp_path / "scores"
    fake_adapter = tmp_path / "reviewer_unverified.sh"
    fake_adapter.write_text(
        "#!/usr/bin/env bash\n"
        'cat >/dev/null\n'
        'printf \'%s\\n\' \'{"scores":{"silhouette_progression":0,"pivot_stability":0,"timing_and_smear":0,"loop_and_continuity":0,"style_consistency":0,"reference_fidelity":0},"verdict":"UNVERIFIED","issues":[],"strengths":[],"regeneration_hints":[],"summary":"missing basis context"}\'\n',
        encoding="utf-8",
    )
    fake_adapter.chmod(0o755)
    env = os.environ.copy()
    env["FORGEWRIGHT_VISION_REVIEWER_CMD"] = fake_adapter.as_posix()
    env["ART_REVIEW_SCORES_DIR"] = scores.as_posix()
    add_evidence_env(tmp_path, env)

    result = subprocess.run(
        [
            BASH,
            REVIEWER.as_posix(),
            "review",
            frames_dir.as_posix(),
            "--style-guide",
            contract.as_posix(),
            "--type",
            "animation",
        ],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert (scores / "opaque_frames.temporal-strip.png").is_file()
    assert (scores / "opaque_frames.qc.json").is_file()
    report = json.loads(
        (scores / "opaque_frames.temporal-strip.png.review.json").read_text(
            encoding="utf-8"
        )
    )
    assert report["verdict"] == "UNVERIFIED"


def test_style_contract_and_asset_lifecycle_support_new_vfx_types_and_engines(
    tmp_path: Path, monkeypatch
) -> None:
    import importlib.util
    from pathlib import PurePosixPath

    monkeypatch.syspath_prepend(str(ROOT / "scripts" / "art-direction"))
    sc_spec = importlib.util.spec_from_file_location(
        "style_contract_ext", ROOT / "scripts/art-direction/style-contract.py"
    )
    assert sc_spec and sc_spec.loader
    sc_mod = importlib.util.module_from_spec(sc_spec)
    sc_spec.loader.exec_module(sc_mod)

    al_spec = importlib.util.spec_from_file_location(
        "asset_lifecycle_ext", ROOT / "scripts/art-direction/asset-lifecycle.py"
    )
    assert al_spec and al_spec.loader
    al_mod = importlib.util.module_from_spec(al_spec)
    al_spec.loader.exec_module(al_mod)

    contract = valid_contract()
    cards = [evidence_card(f"product-{i}") for i in range(1, 4)]
    basis = visual_basis([str(c["id"]) for c in cards])
    basis_path, cards_dir = write_bundle(tmp_path, cards, basis)
    for asset_type in ("animation", "decal", "flipbook", "rig", "spritesheet", "trail", "vfx"):
        compiled = sc_mod.compile_prompt(
            contract,
            asset_type,
            f"hero-{asset_type}",
            visual_basis=basis_path,
            cards_dir=cards_dir,
        )
        assert f"hero-{asset_type}" in compiled

    assert al_mod.engine_uri("pixijs", PurePosixPath("art/hero.png")) == "assets/art/hero.png"
    assert al_mod.engine_uri("roblox", PurePosixPath("art/hero.png")) == "ReplicatedStorage/Art/hero.png"
