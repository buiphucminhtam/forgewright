"""Unit tests for scripts/art-direction/postprocess-gen-asset.py."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "art-direction" / "postprocess-gen-asset.py"

SPEC = importlib.util.spec_from_file_location("postprocess_gen_asset", SCRIPT)
assert SPEC and SPEC.loader
pp = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = pp
SPEC.loader.exec_module(pp)


def _make_rgba(w: int, h: int, fill: tuple[int, int, int, int]) -> pp.RGBAImage:
    px = bytearray(w * h * 4)
    r, g, b, a = fill
    for i in range(0, len(px), 4):
        px[i] = r
        px[i + 1] = g
        px[i + 2] = b
        px[i + 3] = a
    return pp.RGBAImage(w, h, px)


def _fill_rect(
    img: pp.RGBAImage,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    rgba: tuple[int, int, int, int],
) -> None:
    r, g, b, a = rgba
    for y in range(max(0, y0), min(img.height, y1)):
        for x in range(max(0, x0), min(img.width, x1)):
            img.set_rgba(x, y, r, g, b, a)


def _write_png(path: Path, img: pp.RGBAImage) -> Path:
    path.write_bytes(pp.encode_png(img))
    return path


def _run_cli(*argv: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *argv],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def test_sprite_floodfill_cuts_exterior_white_and_preserves_interior_white_eye(
    tmp_path: Path,
) -> None:
    # Solid white background, red character body, white interior eye
    img = _make_rgba(48, 48, (255, 255, 255, 255))
    _fill_rect(img, 10, 8, 38, 40, (200, 40, 40, 255))
    _fill_rect(img, 20, 18, 28, 26, (255, 255, 255, 255))
    src = _write_png(tmp_path / "raw-sprite.png", img)
    out = tmp_path / "clean-sprite.png"
    receipt_path = tmp_path / "receipt.json"

    # Raw opaque white sprite must fail `check --preset sprite`
    chk_before = _run_cli("check", str(src), "--preset", "sprite")
    assert chk_before.returncode == 1
    assert "OPAQUE_BACKGROUND_DETECTED" in chk_before.stdout

    proc = _run_cli(
        "process",
        str(src),
        "-o",
        str(out),
        "--preset",
        "sprite",
        "--size",
        "64x64",
        "--pad-px",
        "4",
        "--pivot",
        "bottom-center",
        "--json-out",
        str(receipt_path),
    )
    assert proc.returncode == 0, proc.stderr
    report = json.loads(receipt_path.read_text(encoding="utf-8"))
    assert report["status"] == "PASS"
    assert report["output_dimensions"] == [64, 64]
    assert report["transparent_border_ok"] is True
    assert report["alpha_removed_pct"] > 30.0

    # Verify interior white pixel survived intact (alpha == 255) and exterior corners are alpha == 0
    cleaned, _ = pp.load_image(out)
    assert cleaned.get_rgba(0, 0)[3] == 0
    assert cleaned.get_rgba(63, 0)[3] == 0
    # Center of body contains white eye -> opaque white pixel must exist inside bbox
    bbox = pp.opaque_bbox(cleaned)
    assert bbox is not None
    # bottom-center pivot lands feet at height - pad_px (60)
    assert bbox[3] == 60
    cx = (bbox[0] + bbox[2]) // 2
    cy = (bbox[1] + bbox[3]) // 2
    r, g, b, a = cleaned.get_rgba(cx, cy)
    assert a == 255 and r > 230 and g > 230 and b > 230

    # Processed output must pass `check --preset sprite`
    chk_after = _run_cli("check", str(out), "--preset", "sprite", "--size", "64x64")
    assert chk_after.returncode == 0, chk_after.stdout


def test_chroma_mode_removes_enclosed_holes(tmp_path: Path) -> None:
    # Green screen frame with an enclosed green window inside
    img = _make_rgba(40, 40, (0, 255, 0, 255))
    _fill_rect(img, 6, 6, 34, 34, (140, 90, 40, 255))
    _fill_rect(img, 14, 14, 26, 26, (0, 255, 0, 255))
    src = _write_png(tmp_path / "frame.png", img)
    out = tmp_path / "frame-clean.png"

    proc = _run_cli(
        "process",
        str(src),
        "-o",
        str(out),
        "--preset",
        "ui-frame",
        "--bg",
        "chroma",
        "--bg-color",
        "#00FF00",
        "--pad-px",
        "2",
    )
    assert proc.returncode == 0, proc.stderr
    cleaned, _ = pp.load_image(out)
    # Center hole must now be transparent
    assert cleaned.get_rgba(cleaned.width // 2, cleaned.height // 2)[3] == 0


def test_edge_bleed_fixes_zero_alpha_halo_risk(tmp_path: Path) -> None:
    # Bright yellow icon on transparent canvas whose zero-alpha pixels store black (0,0,0,0)
    img = _make_rgba(32, 32, (0, 0, 0, 0))
    _fill_rect(img, 8, 8, 24, 24, (250, 220, 40, 255))
    src = _write_png(tmp_path / "unbled-icon.png", img)
    out = tmp_path / "bled-icon.png"

    # Before bleed: check detects ZERO_ALPHA_HALO_RISK
    chk_before = _run_cli("check", str(src), "--preset", "icon")
    assert chk_before.returncode == 1
    assert "ZERO_ALPHA_HALO_RISK" in chk_before.stdout

    proc = _run_cli(
        "process",
        str(src),
        "-o",
        str(out),
        "--preset",
        "icon",
        "--bleed-px",
        "4",
        "--pot",
    )
    assert proc.returncode == 0, proc.stderr
    bled, _ = pp.load_image(out)
    # Power-of-two canvas check
    assert (bled.width & (bled.width - 1)) == 0
    assert (bled.height & (bled.height - 1)) == 0
    bbox = pp.opaque_bbox(bled)
    assert bbox is not None
    # Zero-alpha pixel just left of the yellow icon must inherit warm yellow RGB while staying alpha==0
    fringe_r, fringe_g, fringe_b, fringe_a = bled.get_rgba(
        bbox[0] - 1, (bbox[1] + bbox[3]) // 2
    )
    assert fringe_a == 0
    assert fringe_r > 200 and fringe_g > 180 and fringe_b < 80

    chk_after = _run_cli("check", str(out), "--preset", "icon", "--pot")
    assert chk_after.returncode == 0, chk_after.stdout


def test_banner_preset_enforces_zero_alpha_opaque_and_cover_crop(
    tmp_path: Path,
) -> None:
    # Square image with semi-transparent top band -> banner 128x64 cover crop must be 100% opaque
    img = _make_rgba(80, 80, (40, 80, 140, 128))
    _fill_rect(img, 10, 20, 70, 60, (220, 150, 60, 255))
    src = _write_png(tmp_path / "raw-banner.png", img)
    out = tmp_path / "store-banner.png"

    chk_before = _run_cli("check", str(src), "--preset", "banner")
    assert chk_before.returncode == 1
    assert "ALPHA_PRESENT_ON_OPAQUE_PRESET" in chk_before.stdout

    proc = _run_cli(
        "process",
        str(src),
        "-o",
        str(out),
        "--preset",
        "banner",
        "--size",
        "128x64",
        "--flatten-bg",
        "#101820",
    )
    assert proc.returncode == 0, proc.stderr
    report = json.loads(proc.stdout)
    assert report["zero_alpha_opaque"] is True
    assert report["output_dimensions"] == [128, 64]
    # PNG IHDR color_type at byte offset 25 must be 2 (true 24-bit RGB, no alpha channel)
    assert out.read_bytes()[25] == 2

    chk_after = _run_cli("check", str(out), "--preset", "banner", "--size", "128x64")
    assert chk_after.returncode == 0, chk_after.stdout


def test_background_and_splash_presets_enforce_opaque_rgb(tmp_path: Path) -> None:
    img = _make_rgba(64, 64, (20, 40, 70, 180))
    _fill_rect(img, 8, 8, 56, 56, (180, 110, 50, 255))
    src = _write_png(tmp_path / "raw-scene.png", img)

    for preset, size in (("background", "96x64"), ("splash", "128x72")):
        out = tmp_path / f"{preset}.png"
        proc = _run_cli(
            "process",
            str(src),
            "-o",
            str(out),
            "--preset",
            preset,
            "--size",
            size,
            "--flatten-bg",
            "#121418",
        )
        assert proc.returncode == 0, proc.stderr
        report = json.loads(proc.stdout)
        assert report["status"] == "PASS"
        assert report["zero_alpha_opaque"] is True
        assert report["bg_mode"] == "flatten-opaque"
        assert out.read_bytes()[25] == 2

        chk = _run_cli("check", str(out), "--preset", preset, "--size", size)
        assert chk.returncode == 0, chk.stdout


def test_fit_stretch_and_no_trim_behavior(tmp_path: Path) -> None:
    # --fit stretch maps subject directly to target dimensions without aspect letterboxing
    img = _make_rgba(24, 24, (255, 255, 255, 255))
    _fill_rect(img, 4, 8, 20, 16, (50, 160, 220, 255))
    src = _write_png(tmp_path / "stretch-src.png", img)
    out_stretch = tmp_path / "stretched.png"

    res_stretch = _run_cli(
        "process",
        str(src),
        "-o",
        str(out_stretch),
        "--preset",
        "sprite",
        "--size",
        "64x16",
        "--fit",
        "stretch",
    )
    assert res_stretch.returncode == 0, res_stretch.stderr
    stretched, _ = pp.load_image(out_stretch)
    assert (stretched.width, stretched.height) == (64, 16)
    bbox = pp.opaque_bbox(stretched)
    assert bbox == (0, 0, 64, 16)

    # --no-trim preserves original placement inside untrimmed canvas
    offcenter = _make_rgba(40, 40, (255, 255, 255, 255))
    _fill_rect(offcenter, 4, 4, 12, 12, (200, 60, 40, 255))
    src_off = _write_png(tmp_path / "offcenter.png", offcenter)
    out_notrim = tmp_path / "notrim.png"

    res_notrim = _run_cli(
        "process",
        str(src_off),
        "-o",
        str(out_notrim),
        "--preset",
        "sprite",
        "--no-trim",
        "--pad-px",
        "0",
    )
    assert res_notrim.returncode == 0, res_notrim.stderr
    untrimmed, _ = pp.load_image(out_notrim)
    assert (untrimmed.width, untrimmed.height) == (40, 40)
    assert pp.opaque_bbox(untrimmed) == (4, 4, 12, 12)

    # --no-trim on an empty/all-transparent image must still fail with EMPTY_FOREGROUND and write nothing
    empty_alpha = _make_rgba(24, 24, (0, 0, 0, 0))
    src_empty = _write_png(tmp_path / "empty-alpha.png", empty_alpha)
    out_empty = tmp_path / "empty-notrim-out.png"
    res_empty = _run_cli(
        "process",
        str(src_empty),
        "-o",
        str(out_empty),
        "--preset",
        "sprite",
        "--bg",
        "none",
        "--no-trim",
    )
    assert res_empty.returncode == 1
    assert "EMPTY_FOREGROUND" in res_empty.stdout
    assert not out_empty.exists()


def test_empty_foreground_and_budget_failure_and_bad_inputs(tmp_path: Path) -> None:
    blank = _make_rgba(24, 24, (255, 255, 255, 255))
    src = _write_png(tmp_path / "blank.png", blank)
    out = tmp_path / "should-not-exist.png"

    res_blank = _run_cli("process", str(src), "-o", str(out), "--preset", "sprite")
    assert res_blank.returncode == 1
    assert "EMPTY_FOREGROUND" in res_blank.stdout
    assert not out.exists()

    # Budget failure (--max-kb 0) must NOT leave any output file on disk
    sprite = _make_rgba(32, 32, (255, 255, 255, 255))
    _fill_rect(sprite, 8, 8, 24, 24, (80, 160, 220, 255))
    src2 = _write_png(tmp_path / "ok-sprite.png", sprite)
    over_budget = tmp_path / "over-budget.png"
    res_budget = _run_cli(
        "process",
        str(src2),
        "-o",
        str(over_budget),
        "--preset",
        "sprite",
        "--max-kb",
        "0",
    )
    assert res_budget.returncode == 1
    assert "OVERSIZED_FILE_BYTES" in res_budget.stdout
    assert not over_budget.exists()
    assert not over_budget.with_suffix(".webp").exists()

    # Bad CLI args & malformed PNG -> exit 2, clean JSON on stderr, no traceback
    bad_size = _run_cli(
        "process", str(src2), "-o", str(tmp_path / "x.png"), "--size", "abc"
    )
    assert bad_size.returncode == 2
    assert "Traceback" not in bad_size.stderr
    assert json.loads(bad_size.stderr)["status"] == "ERROR"

    corrupt = tmp_path / "corrupt.png"
    corrupt.write_bytes(b"\x89PNG\r\n\x1a\nbad-bytes")
    bad_png = _run_cli("check", str(corrupt), "--preset", "sprite")
    assert bad_png.returncode == 2
    assert "Traceback" not in bad_png.stderr


def test_oversized_pad_px_with_size_rejected(tmp_path: Path) -> None:
    sprite = _make_rgba(32, 32, (255, 255, 255, 255))
    _fill_rect(sprite, 8, 8, 24, 24, (200, 80, 40, 255))
    src = _write_png(tmp_path / "pad-src.png", sprite)
    out = tmp_path / "pad-fail.png"

    for size_arg, pad_arg in (("64x64", "32"), ("64x128", "40")):
        res = _run_cli(
            "process",
            str(src),
            "-o",
            str(out),
            "--preset",
            "sprite",
            "--size",
            size_arg,
            "--pad-px",
            pad_arg,
        )
        assert res.returncode == 2
        assert "Traceback" not in res.stderr
        assert json.loads(res.stderr)["status"] == "ERROR"
        assert not out.exists()


def test_extreme_aspect_cover_precrop_avoids_huge_allocation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 2x200 vertical strip with bright orange band in the middle (rows 96..104)
    strip = _make_rgba(2, 200, (30, 60, 140, 255))
    _fill_rect(strip, 0, 96, 2, 104, (240, 120, 20, 255))
    src = _write_png(tmp_path / "tall-strip.png", strip)
    out = tmp_path / "cover-64.png"

    calls: list[tuple[int, int, int, int]] = []
    real_resize = pp.resize_rgba

    def spy_resize(img: pp.RGBAImage, tw: int, th: int) -> pp.RGBAImage:
        calls.append((img.width, img.height, tw, th))
        return real_resize(img, tw, th)

    monkeypatch.setattr(pp, "resize_rgba", spy_resize)
    rc = pp.main(
        [
            "process",
            str(src),
            "-o",
            str(out),
            "--preset",
            "banner",
            "--size",
            "64x64",
            "--fit",
            "cover",
        ]
    )
    assert rc == 0
    assert calls == [(2, 2, 64, 64)]
    result, _ = pp.load_image(out)
    assert (result.width, result.height) == (64, 64)
    r, g, b, a = result.get_rgba(32, 32)
    assert a == 255 and r > 220 and 100 < g < 140 and b < 40


def test_canvas_dimension_and_pixel_caps_and_stat_check_before_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sprite = _make_rgba(32, 32, (255, 255, 255, 255))
    _fill_rect(sprite, 8, 8, 24, 24, (100, 180, 90, 255))
    src = _write_png(tmp_path / "cap-src.png", sprite)
    out = tmp_path / "cap-out.png"

    # --pad-px pushes canvas past MAX_PNG_DIM (8192)
    res_dim = _run_cli(
        "process", str(src), "-o", str(out), "--preset", "sprite", "--pad-px", "5000"
    )
    assert res_dim.returncode == 2
    assert json.loads(res_dim.stderr)["status"] == "ERROR"
    assert not out.exists()

    # --pad-px keeps dim <= 8192 (6016x6016) but exceeds MAX_PNG_PIXELS (33,554,432)
    res_px = _run_cli(
        "process", str(src), "-o", str(out), "--preset", "sprite", "--pad-px", "3000"
    )
    assert res_px.returncode == 2
    assert json.loads(res_px.stderr)["status"] == "ERROR"
    assert not out.exists()

    # --pot pushes 4116x4116 (~16.9M px) to 8192x8192 (~67.1M px > MAX_PNG_PIXELS)
    res_pot = _run_cli(
        "process",
        str(src),
        "-o",
        str(out),
        "--preset",
        "sprite",
        "--pad-px",
        "2050",
        "--pot",
    )
    assert res_pot.returncode == 2
    assert json.loads(res_pot.stderr)["status"] == "ERROR"
    assert not out.exists()

    # load_image must stat-check file size BEFORE calling Path.read_bytes()
    monkeypatch.setattr(pp, "MAX_INPUT_BYTES", 16)

    def _forbid_read_bytes(self: Path) -> bytes:
        raise AssertionError(f"read_bytes() must not run on oversized file: {self}")

    monkeypatch.setattr(Path, "read_bytes", _forbid_read_bytes)
    with pytest.raises(pp.PostprocessError, match="safety cap"):
        pp.load_image(src)


def test_numeric_nan_inf_and_conflicting_sizing_flags_rejected(tmp_path: Path) -> None:
    sprite = _make_rgba(32, 32, (255, 255, 255, 255))
    _fill_rect(sprite, 8, 8, 24, 24, (90, 120, 210, 255))
    src = _write_png(tmp_path / "num-src.png", sprite)
    out = tmp_path / "num-out.png"

    bad_process_cases = [
        ["--tolerance", "nan"],
        ["--tolerance", "inf"],
        ["--tolerance", "-1"],
        ["--feather", "nan"],
        ["--feather", "-inf"],
        ["--feather", "-0.5"],
        ["--pad-ratio", "nan"],
        ["--pad-ratio", "inf"],
        ["--pad-ratio", "-0.1"],
        ["--pad-ratio", "0.41"],
        ["--max-kb", "-1"],
        ["--pad-px", "-2"],
        ["--max-dim", "0"],
        ["--max-dim", str(pp.MAX_PNG_DIM + 1)],
        ["--size", "64x64", "--pot"],
        ["--size", "64x64", "--max-dim", "128"],
        # Subject is 16x16; with --pad-px 10 canvas is 36x36; next POT is 64 > --max-dim 40
        ["--pad-px", "10", "--max-dim", "40", "--pot"],
    ]
    for extra in bad_process_cases:
        res = _run_cli(
            "process", str(src), "-o", str(out), "--preset", "sprite", *extra
        )
        assert res.returncode == 2, f"expected exit 2 for {extra}, got {res.returncode}"
        assert "Traceback" not in res.stderr
        assert json.loads(res.stderr)["status"] == "ERROR"
        assert not out.exists()

    # Positive check: --max-dim 64 --pot succeeds when next POT (64) <= max_dim
    res_pot_ok = _run_cli(
        "process",
        str(src),
        "-o",
        str(out),
        "--preset",
        "sprite",
        "--pad-px",
        "10",
        "--max-dim",
        "64",
        "--pot",
    )
    assert res_pot_ok.returncode == 0, res_pot_ok.stderr
    assert out.is_file()

    # Invalid numeric flags on `check` must also exit 2 with clean ERROR JSON
    bad_check_cases = [
        ["--max-dim", "0"],
        ["--max-dim", "-5"],
        ["--max-dim", str(pp.MAX_PNG_DIM + 1)],
        ["--max-kb", "-1"],
    ]
    for extra in bad_check_cases:
        res = _run_cli("check", str(out), "--preset", "sprite", *extra)
        assert res.returncode == 2, f"expected exit 2 for check {extra}"
        assert "Traceback" not in res.stderr
        assert json.loads(res.stderr)["status"] == "ERROR"


def test_faint_border_pixel_alpha_zeroed_before_edge_bleed() -> None:
    # 32x32 opaque white background (124 border pixels), red foreground, and 1 faint
    # bright-green pixel (alpha=8 < ALPHA_VISIBLE_THRESHOLD) on the top-left border.
    # Ratio 1/124 (< 0.02) triggers border flood-fill in auto mode.
    img = _make_rgba(32, 32, (255, 255, 255, 255))
    _fill_rect(img, 10, 10, 22, 22, (220, 40, 40, 255))
    img.set_rgba(0, 0, 0, 255, 0, 8)

    cleaned, removed_pct, _ = pp.remove_background(
        img, mode="auto", tolerance=32.0, feather=14.0, bg_rgb_override=None
    )
    assert removed_pct > 50.0
    # Faint border seed must have its alpha explicitly zeroed
    assert cleaned.get_rgba(0, 0)[3] == 0

    # Because (0,0) has alpha == 0, rgb_edge_bleed must NOT treat it as a valid foreground seed
    bled = pp.rgb_edge_bleed(cleaned, 4)
    r1, g1, b1, a1 = bled.get_rgba(1, 0)
    assert a1 == 0
    assert (r1, g1, b1) == (255, 255, 255)


def test_pure_stdlib_resampling_and_mixed_axis_without_pillow(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pp, "_try_import_pil", lambda: None)

    # Test both downscale (>1.5x box area) and slight rescale (bilinear) with PIL disabled
    big = _make_rgba(64, 64, (250, 250, 250, 255))
    _fill_rect(big, 12, 12, 52, 52, (30, 130, 210, 255))
    src = _write_png(tmp_path / "big.png", big)
    out_small = tmp_path / "small.png"
    out_mid = tmp_path / "mid.png"

    rc1 = pp.main(
        [
            "process",
            str(src),
            "-o",
            str(out_small),
            "--preset",
            "icon",
            "--size",
            "24x24",
        ]
    )
    assert rc1 == 0
    small, _ = pp.load_image(out_small)
    assert (small.width, small.height) == (24, 24)
    assert small.get_rgba(12, 12)[3] == 255

    rc2 = pp.main(
        ["process", str(src), "-o", str(out_mid), "--preset", "icon", "--size", "56x56"]
    )
    assert rc2 == 0
    mid, _ = pp.load_image(out_mid)
    assert (mid.width, mid.height) == (56, 56)

    # Mixed-axis resampling: upscale X (2 -> 6, scale_x=0.33) while downscaling Y (60 -> 12, scale_y=5.0)
    # Must linearly interpolate X (smooth ramp) instead of degrading to nearest-neighbor.
    mixed = _make_rgba(2, 60, (0, 0, 0, 255))
    _fill_rect(mixed, 1, 0, 2, 60, (200, 100, 50, 255))
    resized = pp.resize_rgba(mixed, 6, 12)
    assert (resized.width, resized.height) == (6, 12)
    r_left = resized.get_rgba(0, 6)[0]
    r_m1 = resized.get_rgba(2, 6)[0]
    r_m2 = resized.get_rgba(3, 6)[0]
    r_right = resized.get_rgba(5, 6)[0]
    assert r_left == 0 and r_right == 200
    assert 40 <= r_m1 <= 95
    assert 105 <= r_m2 <= 160
    assert r_m1 < r_m2


def test_missing_pillow_errors_cleanly_without_partial_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(pp, "_try_import_pil", lambda: None)

    sprite = _make_rgba(40, 40, (255, 255, 255, 255))
    _fill_rect(sprite, 10, 10, 30, 30, (190, 90, 40, 255))
    src = _write_png(tmp_path / "no-pil-sprite.png", sprite)
    out_png = tmp_path / "no-pil-out.png"
    out_jpg = tmp_path / "no-pil-banner.jpg"
    out_webp = tmp_path / "no-pil-out.webp"

    # --emit-webp must fail with exit 2 BEFORE writing out_png or sibling .webp
    rc_emit = pp.main(
        ["process", str(src), "-o", str(out_png), "--preset", "sprite", "--emit-webp"]
    )
    cap_emit = capsys.readouterr()
    assert rc_emit == 2
    assert "Pillow" in cap_emit.err
    assert "Traceback" not in cap_emit.err
    assert not out_png.exists()
    assert not out_png.with_suffix(".webp").exists()

    # Direct WebP output fails with exit 2 and writes nothing
    rc_webp = pp.main(["process", str(src), "-o", str(out_webp), "--preset", "icon"])
    cap_webp = capsys.readouterr()
    assert rc_webp == 2
    assert "Pillow" in cap_webp.err
    assert not out_webp.exists()

    # JPEG output fails with exit 2 and writes nothing
    rc_jpg = pp.main(
        [
            "process",
            str(src),
            "-o",
            str(out_jpg),
            "--preset",
            "banner",
            "--size",
            "64x32",
        ]
    )
    cap_jpg = capsys.readouterr()
    assert rc_jpg == 2
    assert "Pillow" in cap_jpg.err
    assert not out_jpg.exists()


def test_pillow_webp_and_jpeg_cli(tmp_path: Path) -> None:
    sprite = _make_rgba(40, 40, (255, 255, 255, 255))
    _fill_rect(sprite, 10, 10, 30, 30, (190, 90, 40, 255))
    src = _write_png(tmp_path / "pil-sprite.png", sprite)
    out_png = tmp_path / "pil-out.png"
    out_jpg = tmp_path / "pil-banner.jpg"

    if pp._try_import_pil() is None:
        # Subprocess CLI verification when Pillow is absent in this interpreter (0 skips)
        res_webp = _run_cli(
            "process", str(src), "-o", str(out_png), "--preset", "sprite", "--emit-webp"
        )
        assert res_webp.returncode == 2
        assert "Pillow" in res_webp.stderr
        assert "Traceback" not in res_webp.stderr
        assert not out_png.exists()
        assert not out_png.with_suffix(".webp").exists()

        res_jpg = _run_cli(
            "process",
            str(src),
            "-o",
            str(out_jpg),
            "--preset",
            "banner",
            "--size",
            "64x32",
        )
        assert res_jpg.returncode == 2
        assert "Pillow" in res_jpg.stderr
        assert not out_jpg.exists()
        return

    res_sprite = _run_cli(
        "process", str(src), "-o", str(out_png), "--preset", "sprite", "--emit-webp"
    )
    assert res_sprite.returncode == 0, res_sprite.stderr
    report = json.loads(res_sprite.stdout)
    assert report["status"] == "PASS"
    assert out_png.is_file()
    webp_sibling = out_png.with_suffix(".webp")
    assert webp_sibling.is_file()
    assert report["webp_output_path"] == str(webp_sibling)
    assert report["webp_file_bytes"] == webp_sibling.stat().st_size

    # Budget failure with --emit-webp must NOT leave either .png or .webp on disk
    over_png = tmp_path / "pil-over.png"
    res_over = _run_cli(
        "process",
        str(src),
        "-o",
        str(over_png),
        "--preset",
        "sprite",
        "--emit-webp",
        "--max-kb",
        "0",
    )
    assert res_over.returncode == 1
    assert "OVERSIZED_FILE_BYTES" in res_over.stdout
    assert not over_png.exists()
    assert not over_png.with_suffix(".webp").exists()

    res_banner = _run_cli(
        "process",
        str(src),
        "-o",
        str(out_jpg),
        "--preset",
        "banner",
        "--size",
        "64x32",
    )
    assert res_banner.returncode == 0, res_banner.stderr
    assert out_jpg.is_file()
    loaded, _ = pp.load_image(out_jpg)
    assert (loaded.width, loaded.height) == (64, 32)
    assert pp.count_alpha_stats(loaded)["zero_alpha_opaque"] is True

    chk_jpg = _run_cli("check", str(out_jpg), "--preset", "banner", "--size", "64x32")
    assert chk_jpg.returncode == 0, chk_jpg.stdout


def test_game_art_protocols_and_skills_wire_host_image_gen_and_postprocess() -> None:
    targets = [
        ROOT / "skills/_shared/protocols/game-art-production-pipeline.md",
        ROOT / "skills/_shared/protocols/game-studio-pipeline.md",
        ROOT / "skills/art-director/SKILL.md",
        ROOT / "skills/art-director/LITE.md",
        ROOT / "skills/concept-artist/SKILL.md",
        ROOT / "skills/concept-artist/LITE.md",
        ROOT / "skills/ui-designer/SKILL.md",
        ROOT / "skills/ui-designer/LITE.md",
        ROOT / "skills/game-asset-vfx/SKILL.md",
        ROOT / "skills/game-asset-vfx/LITE.md",
        ROOT / "scripts/art-direction/art-pipeline.sh",
    ]
    for path in targets:
        text = path.read_text(encoding="utf-8")
        assert "image-generator" in text, (
            f"{path} missing host image-generator guidance"
        )
        assert "autosprite" not in text.lower(), f"{path} must not reference autosprite"
        if path.name != "LITE.md" or path.parent.name != "concept-artist":
            assert "postprocess-gen-asset.py" in text, (
                f"{path} missing postprocess-gen-asset.py"
            )
