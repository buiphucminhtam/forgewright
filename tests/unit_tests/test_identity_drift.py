"""Deterministic unit tests for scripts/art-direction/identity-drift.py."""

from __future__ import annotations

import importlib.util
import json
import math
import struct
import subprocess
import sys
import zlib
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = ROOT / "scripts" / "art-direction" / "identity-drift.py"

SPEC = importlib.util.spec_from_file_location("identity_drift", SCRIPT_PATH)
assert SPEC and SPEC.loader
drift = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = drift
SPEC.loader.exec_module(drift)

RGBAImage = drift.RGBAImage
decode_png = drift.decode_png
encode_png = drift.encode_png


def _blank_image(w: int, h: int, bg: tuple[int, int, int, int] = (0, 0, 0, 0)) -> Any:
    px = bytearray(w * h * 4)
    r, g, b, a = bg
    for i in range(w * h):
        off = i * 4
        px[off] = r
        px[off + 1] = g
        px[off + 2] = b
        px[off + 3] = a
    return RGBAImage(w, h, px)


def _fill_rect(
    img: Any,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    rgba: tuple[int, int, int, int],
) -> None:
    for y in range(max(0, y0), min(img.height, y1)):
        for x in range(max(0, x0), min(img.width, x1)):
            img.set_rgba(x, y, *rgba)


def _draw_character(
    canvas_w: int,
    canvas_h: int,
    *,
    ox: int,
    oy: int,
    scale_x: float = 1.0,
    scale_y: float = 1.0,
    bg: tuple[int, int, int, int] = (0, 0, 0, 0),
    head_rgba: tuple[int, int, int, int] = (235, 200, 165, 255),
    torso_rgba: tuple[int, int, int, int] = (195, 45, 45, 255),
    belt_rgba: tuple[int, int, int, int] = (230, 185, 45, 255),
    legs_rgba: tuple[int, int, int, int] = (45, 55, 75, 255),
) -> Any:
    """Draw a recognizable multi-part character silhouette (base 24x48) with clear value & color roles."""
    img = _blank_image(canvas_w, canvas_h, bg=bg)

    def box(
        rx0: float, ry0: float, rx1: float, ry1: float, rgba: tuple[int, int, int, int]
    ) -> None:
        _fill_rect(
            img,
            ox + round(rx0 * scale_x),
            oy + round(ry0 * scale_y),
            ox + round(rx1 * scale_x),
            oy + round(ry1 * scale_y),
            rgba,
        )

    # Narrow head (width 10, height 10)
    box(7, 0, 17, 10, head_rgba)
    # Broad shoulders / torso (width 24, height 14)
    box(0, 10, 24, 24, torso_rgba)
    # Waist / belt (width 14, height 4)
    box(5, 24, 19, 28, belt_rgba)
    # Left and right legs with negative space gap (width 6 each, height 20)
    box(4, 28, 10, 48, legs_rgba)
    box(14, 28, 20, 48, legs_rgba)
    return img


def _write_png(path: Path, img: Any) -> Path:
    path.write_bytes(encode_png(img))
    return path


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT_PATH), *args],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def test_identical_images_pass_and_emit_valid_three_panel_png(tmp_path: Path) -> None:
    char = _draw_character(64, 64, ox=20, oy=8)
    ref_path = _write_png(tmp_path / "ref.png", char)
    cand_path = _write_png(tmp_path / "cand.png", char)
    out_path = tmp_path / "identity-check.png"
    report_path = tmp_path / "report.json"

    proc = _run_cli(
        "--reference",
        str(ref_path),
        "--candidate",
        str(cand_path),
        "--out",
        str(out_path),
        "--report-out",
        str(report_path),
    )
    assert proc.returncode == 0, f"stderr: {proc.stderr}\nstdout: {proc.stdout}"
    assert proc.stderr == ""

    report = json.loads(proc.stdout)
    assert report == json.loads(report_path.read_text(encoding="utf-8"))
    assert report["schema_version"] == "identity-drift/v1"
    assert report["verdict"] == "PASS"
    assert report["findings"] == []

    # Honesty & scope disclaimers must be explicit in the report
    combined_notes = f"{report['scope_note']} {report['disclaimer']}".lower()
    assert "pre-filter" in combined_notes
    assert "art-director" in combined_notes
    assert "vision-review" in combined_notes
    assert "side-by-side" in combined_notes
    assert "starting values" in report["thresholds"]["note"].lower()
    assert "not universal aesthetic defaults" in report["thresholds"]["note"].lower()

    metrics = report["metrics"]
    assert metrics["silhouette_iou"] == 1.0
    assert metrics["aspect_ratio_ref"] == 2.0
    assert metrics["aspect_ratio_cand"] == 2.0
    assert metrics["aspect_ratio_drift"] == 0.0
    assert len(metrics["proportion_profile"]["reference"]) == 16
    assert metrics["proportion_profile_drift"] == 0.0
    assert metrics["palette_delta_e"] == 0.0
    assert metrics["value_correlation"] == 1.0

    # Side-by-side output must be a valid 3-panel PNG
    assert out_path.is_file()
    out_img = decode_png(out_path)
    panel_w = report["outputs"]["panel_width"]
    panel_h = report["outputs"]["panel_height"]
    assert panel_w == panel_h >= 64
    assert out_img.width == 3 * panel_w + 4 * 8
    assert out_img.height == panel_h + 2 * 8
    assert report["outputs"]["panels"] == ["reference", "candidate", "overlay_diff"]


def test_shifted_and_uniformly_rescaled_copy_passes_and_is_deterministic(
    tmp_path: Path,
) -> None:
    # Alpha-masked character shifted + uniformly scaled 1.5x onto a different canvas
    ref = _draw_character(64, 64, ox=4, oy=4, scale_x=1.0, scale_y=1.0)
    cand = _draw_character(120, 128, ox=46, oy=38, scale_x=1.5, scale_y=1.5)
    ref_path = _write_png(tmp_path / "ref.png", ref)
    cand_path = _write_png(tmp_path / "cand.png", cand)
    out1 = tmp_path / "side1.png"
    out2 = tmp_path / "side2.png"

    p1 = _run_cli(
        "--reference",
        str(ref_path),
        "--candidate",
        str(cand_path),
        "--out",
        str(out1),
    )
    p2 = _run_cli(
        "--reference",
        str(ref_path),
        "--candidate",
        str(cand_path),
        "--out",
        str(out2),
    )
    assert p1.returncode == 0, p1.stdout + p1.stderr
    assert p2.returncode == 0
    # Zero randomness: reports and PNG bytes must match bit-for-bit
    report1 = json.loads(p1.stdout)
    report2 = json.loads(p2.stdout)
    report1["outputs"]["side_by_side"] = "NORMALIZED"
    report2["outputs"]["side_by_side"] = "NORMALIZED"
    assert report1 == report2
    assert out1.read_bytes() == out2.read_bytes()

    m = report1["metrics"]
    assert m["silhouette_iou"] >= 0.90
    assert m["aspect_ratio_drift"] <= 0.03
    assert m["proportion_profile_drift"] <= 0.03
    assert m["palette_delta_e"] <= 2.0
    assert m["value_correlation"] >= 0.90

    # Opaque corner-keyed background fallback also normalizes shift + uniform rescale
    opaque_bg = (220, 224, 230, 255)
    opaque_ref = _draw_character(64, 64, ox=6, oy=6, bg=opaque_bg)
    opaque_cand = _draw_character(
        112, 112, ox=40, oy=16, scale_x=1.5, scale_y=1.5, bg=opaque_bg
    )
    op_proc = _run_cli(
        "--reference",
        str(_write_png(tmp_path / "op_ref.png", opaque_ref)),
        "--candidate",
        str(_write_png(tmp_path / "op_cand.png", opaque_cand)),
        "--out",
        str(tmp_path / "op_out.png"),
    )
    assert op_proc.returncode == 0, op_proc.stdout + op_proc.stderr
    op_report = json.loads(op_proc.stdout)
    assert op_report["inputs"]["ref_mask_mode"] == "corner_key"
    assert op_report["inputs"]["cand_mask_mode"] == "corner_key"
    assert op_report["metrics"]["silhouette_iou"] >= 0.90


def test_stretched_proportion_copy_fails_proportion_aspect_and_iou(
    tmp_path: Path,
) -> None:
    ref = _draw_character(80, 80, ox=20, oy=12, scale_x=1.0, scale_y=1.0)
    # Stretch width by 1.8x while keeping height 1.0x -> drastically wider proportions
    stretched = _draw_character(80, 80, ox=12, oy=12, scale_x=1.8, scale_y=1.0)
    proc = _run_cli(
        "--reference",
        str(_write_png(tmp_path / "ref.png", ref)),
        "--candidate",
        str(_write_png(tmp_path / "stretched.png", stretched)),
        "--out",
        str(tmp_path / "stretched_out.png"),
    )
    assert proc.returncode == 1
    report = json.loads(proc.stdout)
    assert report["verdict"] == "FAIL"
    codes = {f["code"] for f in report["findings"]}
    assert "ASPECT_RATIO_DRIFT" in codes
    assert "PROPORTION_PROFILE_DRIFT" in codes
    assert "SILHOUETTE_IOU_LOW" in codes
    assert report["metrics"]["aspect_ratio_drift"] > 0.35
    assert report["metrics"]["proportion_profile_drift"] > 0.15
    assert report["metrics"]["silhouette_iou"] < 0.70

    # Same outer bbox (24x48) but deformed internal proportions (huge head, skinny torso)
    deformed = _blank_image(80, 80)
    _fill_rect(deformed, 20, 12, 44, 34, (235, 200, 165, 255))  # giant 24x22 head
    _fill_rect(deformed, 29, 34, 35, 60, (195, 45, 45, 255))  # tiny 6x26 body
    def_proc = _run_cli(
        "--reference",
        str(tmp_path / "ref.png"),
        "--candidate",
        str(_write_png(tmp_path / "deformed.png", deformed)),
        "--out",
        str(tmp_path / "deformed_out.png"),
    )
    assert def_proc.returncode == 1
    def_report = json.loads(def_proc.stdout)
    assert def_report["metrics"]["aspect_ratio_drift"] == 0.0
    def_codes = {f["code"] for f in def_report["findings"]}
    assert "PROPORTION_PROFILE_DRIFT" in def_codes
    assert "SILHOUETTE_IOU_LOW" in def_codes


def test_recolored_copy_fails_palette_delta_e_and_highlights_diff_panel(
    tmp_path: Path,
) -> None:
    ref = _draw_character(64, 64, ox=20, oy=8)
    # Same exact silhouette, recolored tunic/belt/head from warm crimson+gold to bright cyan+magenta
    recolored = _draw_character(
        64,
        64,
        ox=20,
        oy=8,
        head_rgba=(165, 225, 235, 255),
        torso_rgba=(35, 145, 220, 255),
        belt_rgba=(215, 55, 205, 255),
        legs_rgba=(45, 55, 75, 255),
    )
    ref_path = _write_png(tmp_path / "ref.png", ref)
    rec_path = _write_png(tmp_path / "recolored.png", recolored)
    same_out = tmp_path / "same_out.png"
    rec_out = tmp_path / "recolored_out.png"

    assert (
        _run_cli(
            "--reference",
            str(ref_path),
            "--candidate",
            str(ref_path),
            "--out",
            str(same_out),
        ).returncode
        == 0
    )

    proc = _run_cli(
        "--reference",
        str(ref_path),
        "--candidate",
        str(rec_path),
        "--out",
        str(rec_out),
    )
    assert proc.returncode == 1
    report = json.loads(proc.stdout)
    assert report["verdict"] == "FAIL"
    assert report["metrics"]["silhouette_iou"] == 1.0
    assert report["metrics"]["aspect_ratio_drift"] == 0.0
    assert report["metrics"]["proportion_profile_drift"] == 0.0
    assert report["metrics"]["palette_delta_e"] > 18.0
    assert any(f["code"] == "PALETTE_DELTA_E_HIGH" for f in report["findings"])

    # Panel 3 (overlay/diff) must visibly differ between identical and recolored outputs
    same_img = decode_png(same_out)
    rec_img = decode_png(rec_out)
    pw = report["outputs"]["panel_width"]
    p3_x0 = 3 * 8 + 2 * pw
    diff_pixels = 0
    for y in range(8, 8 + pw):
        for x in range(p3_x0, p3_x0 + pw):
            if same_img.get_rgba(x, y) != rec_img.get_rgba(x, y):
                diff_pixels += 1
    assert diff_pixels > 100


def test_value_inverted_copy_fails_value_correlation_and_flat_luminance_is_nan_free(
    tmp_path: Path,
) -> None:
    # Equal-area bright upper body + dark lower body, then swapped spatially:
    # silhouette IoU == 1.0, aspect/profile drift == 0.0, palette Delta E == 0.0,
    # so ONLY value_correlation catches the dark-vs-light value inversion!
    ref = _blank_image(64, 64)
    _fill_rect(ref, 16, 8, 48, 32, (235, 235, 235, 255))  # bright top half
    _fill_rect(ref, 16, 32, 48, 56, (30, 30, 30, 255))  # dark bottom half

    inverted = _blank_image(64, 64)
    _fill_rect(inverted, 16, 8, 48, 32, (30, 30, 30, 255))  # dark top half
    _fill_rect(inverted, 16, 32, 48, 56, (235, 235, 235, 255))  # bright bottom half

    proc = _run_cli(
        "--reference",
        str(_write_png(tmp_path / "val_ref.png", ref)),
        "--candidate",
        str(_write_png(tmp_path / "val_inv.png", inverted)),
        "--out",
        str(tmp_path / "val_out.png"),
    )
    assert proc.returncode == 1
    report = json.loads(proc.stdout)
    assert report["verdict"] == "FAIL"
    m = report["metrics"]
    assert m["silhouette_iou"] == 1.0
    assert m["aspect_ratio_drift"] == 0.0
    assert m["proportion_profile_drift"] == 0.0
    assert m["palette_delta_e"] == 0.0
    assert m["value_correlation"] <= -0.95
    assert [f["code"] for f in report["findings"]] == ["VALUE_CORRELATION_LOW"]

    # Constant-luminance edge cases: never produce NaN or divide-by-zero
    flat_bright = _blank_image(48, 48)
    _fill_rect(flat_bright, 12, 8, 36, 40, (220, 220, 220, 255))
    flat_dark = _blank_image(48, 48)
    _fill_rect(flat_dark, 12, 8, 36, 40, (30, 30, 30, 255))

    fb_path = _write_png(tmp_path / "flat_bright.png", flat_bright)
    fd_path = _write_png(tmp_path / "flat_dark.png", flat_dark)

    same_flat = _run_cli(
        "--reference",
        str(fb_path),
        "--candidate",
        str(fb_path),
        "--out",
        str(tmp_path / "f1.png"),
    )
    assert same_flat.returncode == 0
    sf_rep = json.loads(same_flat.stdout)
    assert math.isfinite(sf_rep["metrics"]["value_correlation"])
    assert sf_rep["metrics"]["value_correlation"] == 1.0

    flip_flat = _run_cli(
        "--reference",
        str(fb_path),
        "--candidate",
        str(fd_path),
        "--out",
        str(tmp_path / "f2.png"),
    )
    assert flip_flat.returncode == 1
    ff_rep = json.loads(flip_flat.stdout)
    assert math.isfinite(ff_rep["metrics"]["value_correlation"])
    assert ff_rep["metrics"]["value_correlation"] < 0.0
    assert any(f["code"] == "VALUE_CORRELATION_LOW" for f in ff_rep["findings"])

    # Shaded reference vs completely flattened candidate -> 0.0 (no NaN), fails value_correlation
    one_flat = _run_cli(
        "--reference",
        str(tmp_path / "val_ref.png"),
        "--candidate",
        str(fb_path),
        "--out",
        str(tmp_path / "f3.png"),
    )
    assert one_flat.returncode == 1
    of_rep = json.loads(one_flat.stdout)
    assert math.isfinite(of_rep["metrics"]["value_correlation"])
    assert of_rep["metrics"]["value_correlation"] == 0.0
    assert any(f["code"] == "VALUE_CORRELATION_LOW" for f in of_rep["findings"])


def test_ref_and_cand_crops_isolate_views_and_invalid_crops_exit_2(
    tmp_path: Path,
) -> None:
    # Build a 2-view model sheet: left half = hero view, right half = unrelated wide decoy box
    sheet = _draw_character(128, 64, ox=16, oy=8)
    _fill_rect(sheet, 72, 16, 124, 48, (40, 220, 90, 255))

    # Candidate render sits inside the right half of a 128x64 frame with a left decoy
    cand_frame = _draw_character(128, 64, ox=84, oy=8)
    _fill_rect(cand_frame, 6, 4, 42, 60, (230, 50, 210, 255))

    sheet_path = _write_png(tmp_path / "sheet.png", sheet)
    cand_path = _write_png(tmp_path / "cand_frame.png", cand_frame)

    # Without crop, decoys cause gross drift failure
    uncropped = _run_cli(
        "--reference",
        str(sheet_path),
        "--candidate",
        str(cand_path),
        "--out",
        str(tmp_path / "uncropped.png"),
    )
    assert uncropped.returncode == 1

    # With exact view crops, both views isolate the hero and pass cleanly
    cropped = _run_cli(
        "--reference",
        str(sheet_path),
        "--candidate",
        str(cand_path),
        "--ref-crop",
        "0,0,64,64",
        "--cand-crop",
        "64,0,64,64",
        "--out",
        str(tmp_path / "cropped.png"),
    )
    assert cropped.returncode == 0, cropped.stdout + cropped.stderr
    rep = json.loads(cropped.stdout)
    assert rep["inputs"]["ref_crop"] == [0, 0, 64, 64]
    assert rep["inputs"]["cand_crop"] == [64, 0, 64, 64]
    assert rep["metrics"]["silhouette_iou"] == 1.0

    # Invalid crops must exit 2 with clean stderr error and zero traceback
    bad_crops = [
        ("--ref-crop", "0,0,64"),
        ("--ref-crop", "a,0,10,10"),
        ("--ref-crop", "-1,0,10,10"),
        ("--ref-crop", "0,0,0,10"),
        ("--ref-crop", "100,0,40,40"),  # exceeds 128px width
        ("--cand-crop", "0,40,32,32"),  # exceeds 64px height
    ]
    for flag, spec in bad_crops:
        proc = _run_cli(
            "--reference",
            str(sheet_path),
            "--candidate",
            str(cand_path),
            flag,
            spec,
            "--out",
            str(tmp_path / "bad_crop.png"),
        )
        assert proc.returncode == 2, (
            f"expected exit 2 for {flag}={spec}, got {proc.returncode}"
        )
        assert proc.stderr.strip() != ""
        assert "Traceback" not in proc.stderr
        assert "Traceback" not in proc.stdout


def test_no_subject_malformed_png_missing_file_and_bad_flags_exit_2_no_traceback(
    tmp_path: Path,
) -> None:
    valid_path = _write_png(
        tmp_path / "valid.png", _draw_character(48, 56, ox=12, oy=4)
    )
    transparent_path = _write_png(
        tmp_path / "transparent.png", _blank_image(48, 56, (0, 0, 0, 0))
    )
    uniform_path = _write_png(
        tmp_path / "uniform.png", _blank_image(48, 56, (128, 128, 128, 255))
    )

    bad_bytes_path = tmp_path / "not_a_png.png"
    bad_bytes_path.write_bytes(b"definitely-not-a-png")

    def _chunk(kind: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(kind + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", crc)

    corrupt_idat_path = tmp_path / "corrupt_idat.png"
    corrupt_idat_path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", struct.pack(">IIBBBBB", 8, 8, 8, 6, 0, 0, 0))
        + _chunk(b"IDAT", b"corrupt-zlib-stream")
        + _chunk(b"IEND", b"")
    )

    missing_path = tmp_path / "does_not_exist.png"
    out_path = tmp_path / "err_out.png"

    error_invocations = [
        # No subject: fully transparent reference or candidate
        [
            "--reference",
            str(transparent_path),
            "--candidate",
            str(valid_path),
            "--out",
            str(out_path),
        ],
        [
            "--reference",
            str(valid_path),
            "--candidate",
            str(transparent_path),
            "--out",
            str(out_path),
        ],
        # No subject: solid uniform opaque background
        [
            "--reference",
            str(uniform_path),
            "--candidate",
            str(valid_path),
            "--out",
            str(out_path),
        ],
        [
            "--reference",
            str(valid_path),
            "--candidate",
            str(uniform_path),
            "--out",
            str(out_path),
        ],
        # Malformed PNG inputs
        [
            "--reference",
            str(bad_bytes_path),
            "--candidate",
            str(valid_path),
            "--out",
            str(out_path),
        ],
        [
            "--reference",
            str(valid_path),
            "--candidate",
            str(corrupt_idat_path),
            "--out",
            str(out_path),
        ],
        # Missing files
        [
            "--reference",
            str(missing_path),
            "--candidate",
            str(valid_path),
            "--out",
            str(out_path),
        ],
        [
            "--reference",
            str(valid_path),
            "--candidate",
            str(missing_path),
            "--out",
            str(out_path),
        ],
        # Invalid numeric CLI flags
        [
            "--reference",
            str(valid_path),
            "--candidate",
            str(valid_path),
            "--out",
            str(out_path),
            "--clusters",
            "0",
        ],
        [
            "--reference",
            str(valid_path),
            "--candidate",
            str(valid_path),
            "--out",
            str(out_path),
            "--min-iou",
            "1.5",
        ],
        [
            "--reference",
            str(valid_path),
            "--candidate",
            str(valid_path),
            "--out",
            str(out_path),
            "--bg-tolerance",
            "-5",
        ],
        [
            "--reference",
            str(valid_path),
            "--candidate",
            str(valid_path),
            "--out",
            str(out_path),
            "--min-iou",
            "nan",
        ],
        [
            "--reference",
            str(valid_path),
            "--candidate",
            str(valid_path),
            "--out",
            str(out_path),
            "--max-palette-delta-e",
            "inf",
        ],
        # Directory passed where file is required
        [
            "--reference",
            str(tmp_path),
            "--candidate",
            str(valid_path),
            "--out",
            str(out_path),
        ],
        [
            "--reference",
            str(valid_path),
            "--candidate",
            str(valid_path),
            "--out",
            str(tmp_path),
        ],
    ]

    for argv in error_invocations:
        proc = _run_cli(*argv)
        assert proc.returncode == 2, (
            f"expected exit 2 for {argv}, got {proc.returncode}"
        )
        assert proc.stderr.strip() != "", f"expected stderr message for {argv}"
        assert "Traceback" not in proc.stderr, (
            f"unexpected traceback for {argv}:\n{proc.stderr}"
        )
        assert "Traceback" not in proc.stdout, (
            f"unexpected stdout traceback for {argv}:\n{proc.stdout}"
        )


def test_cielab_math_cross_scale_gradient_and_thin_sliver_edge_cases(
    tmp_path: Path,
) -> None:
    # Verify exact sRGB -> XYZ (D65) -> CIELAB reference points
    l0, a0, b0 = drift.srgb_to_lab(0, 0, 0)
    assert abs(l0) < 1e-6 and abs(a0) < 1e-6 and abs(b0) < 1e-6
    lw, aw, bw = drift.srgb_to_lab(255, 255, 255)
    assert abs(lw - 100.0) < 0.01 and abs(aw) < 0.02 and abs(bw) < 0.02
    lr, ar, br = drift.srgb_to_lab(255, 0, 0)
    assert abs(lr - 53.23) < 0.1 and abs(ar - 80.11) < 0.1 and abs(br - 67.22) < 0.1
    lb, ab, bb = drift.srgb_to_lab(0, 0, 255)
    assert abs(lb - 32.30) < 0.1 and abs(ab - 79.20) < 0.1 and abs(bb - (-107.86)) < 0.1

    # Cross-scale 0.5x vs 2.0x (4x resolution difference spanning upscale & downscale paths)
    small = _draw_character(40, 40, ox=10, oy=6, scale_x=0.5, scale_y=0.5)
    large = _draw_character(128, 128, ox=20, oy=16, scale_x=2.0, scale_y=2.0)
    cross = _run_cli(
        "--reference",
        str(_write_png(tmp_path / "small.png", small)),
        "--candidate",
        str(_write_png(tmp_path / "large.png", large)),
        "--out",
        str(tmp_path / "cross.png"),
    )
    assert cross.returncode == 0, cross.stdout + cross.stderr
    cross_rep = json.loads(cross.stdout)
    assert cross_rep["metrics"]["silhouette_iou"] >= 0.85
    assert cross_rep["metrics"]["palette_delta_e"] <= 2.0

    # Smooth gradient with >512 unique colors exercises 5-bit quantization path cleanly
    grad = _blank_image(48, 48)
    for y in range(6, 42):
        for x in range(10, 38):
            grad.set_rgba(x, y, (x * 6) % 256, (y * 6) % 256, ((x + y) * 3) % 256, 255)
    grad_path = _write_png(tmp_path / "grad.png", grad)
    grad_proc = _run_cli(
        "--reference",
        str(grad_path),
        "--candidate",
        str(grad_path),
        "--clusters",
        "6",
        "--out",
        str(tmp_path / "grad_out.png"),
    )
    assert grad_proc.returncode == 0, grad_proc.stdout + grad_proc.stderr
    grad_rep = json.loads(grad_proc.stdout)
    assert len(grad_rep["metrics"]["palette_clusters_ref"]) == 6
    assert grad_rep["metrics"]["palette_delta_e"] == 0.0

    # Extreme thin vertical sliver (1x160 spear) must not vanish on 64x64 grid
    sliver = _blank_image(24, 180)
    _fill_rect(sliver, 11, 10, 12, 170, (210, 180, 90, 255))
    sliver_path = _write_png(tmp_path / "sliver.png", sliver)
    sliver_proc = _run_cli(
        "--reference",
        str(sliver_path),
        "--candidate",
        str(sliver_path),
        "--out",
        str(tmp_path / "sliver_out.png"),
    )
    assert sliver_proc.returncode == 0, sliver_proc.stdout + sliver_proc.stderr
    assert json.loads(sliver_proc.stdout)["metrics"]["silhouette_iou"] == 1.0


def test_custom_thresholds_and_bg_tolerance_control_verdict(tmp_path: Path) -> None:
    # Subtle opaque subject (RGB distance ~26 from neutral backdrop)
    bg = (120, 120, 120, 255)
    subtle = _draw_character(
        64,
        64,
        ox=20,
        oy=8,
        bg=bg,
        head_rgba=(135, 135, 135, 255),
        torso_rgba=(105, 105, 105, 255),
        belt_rgba=(135, 135, 135, 255),
        legs_rgba=(105, 105, 105, 255),
    )
    subtle_path = _write_png(tmp_path / "subtle.png", subtle)

    # Default bg_tolerance=12.0 detects subject (dist = sqrt(3*15^2) = 25.98 > 12)
    ok_proc = _run_cli(
        "--reference",
        str(subtle_path),
        "--candidate",
        str(subtle_path),
        "--bg-tolerance",
        "12.0",
        "--out",
        str(tmp_path / "sub_ok.png"),
    )
    assert ok_proc.returncode == 0

    # Raising bg_tolerance above 26 keys out the subject -> exit 2 (no subject)
    keyed_out = _run_cli(
        "--reference",
        str(subtle_path),
        "--candidate",
        str(subtle_path),
        "--bg-tolerance",
        "30.0",
        "--out",
        str(tmp_path / "sub_gone.png"),
    )
    assert keyed_out.returncode == 2
    assert "Traceback" not in keyed_out.stderr

    # Relaxing drift thresholds turns a mildly recolored copy from FAIL to PASS
    ref = _draw_character(64, 64, ox=20, oy=8)
    mild_recolor = _draw_character(64, 64, ox=20, oy=8, torso_rgba=(150, 95, 55, 255))
    ref_p = _write_png(tmp_path / "m_ref.png", ref)
    cand_p = _write_png(tmp_path / "m_cand.png", mild_recolor)

    strict_proc = _run_cli(
        "--reference",
        str(ref_p),
        "--candidate",
        str(cand_p),
        "--max-palette-delta-e",
        "5.0",
        "--out",
        str(tmp_path / "m_strict.png"),
    )
    assert strict_proc.returncode == 1
    assert any(
        f["code"] == "PALETTE_DELTA_E_HIGH"
        for f in json.loads(strict_proc.stdout)["findings"]
    )

    relaxed_proc = _run_cli(
        "--reference",
        str(ref_p),
        "--candidate",
        str(cand_p),
        "--max-palette-delta-e",
        "60.0",
        "--out",
        str(tmp_path / "m_relaxed.png"),
    )
    assert relaxed_proc.returncode == 0
