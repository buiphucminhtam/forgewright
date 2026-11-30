"""Deterministic unit & CLI tests for scripts/art-direction/read-check.py."""

from __future__ import annotations

import importlib.util
import json
import struct
import subprocess
import sys
import zlib
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "art-direction" / "read-check.py"

_QC_SPEC = importlib.util.spec_from_file_location(
    "sprite_anim_qc", ROOT / "scripts" / "art-direction" / "sprite-anim-qc.py"
)
assert _QC_SPEC and _QC_SPEC.loader
qc = importlib.util.module_from_spec(_QC_SPEC)
sys.modules[_QC_SPEC.name] = qc
_QC_SPEC.loader.exec_module(qc)


def _make_canvas(width: int, height: int, rgba: tuple[int, int, int, int]) -> Any:
    px = bytearray(width * height * 4)
    r, g, b, a = rgba
    for off in range(0, len(px), 4):
        px[off] = r
        px[off + 1] = g
        px[off + 2] = b
        px[off + 3] = a
    return qc.RGBAImage(width, height, px)


def _fill_rect(
    img: Any,
    x: int,
    y: int,
    w: int,
    h: int,
    rgba: tuple[int, int, int, int],
) -> None:
    for py in range(y, y + h):
        for px in range(x, x + w):
            img.set_rgba(px, py, *rgba)


def _write_png(path: Path, img: Any) -> Path:
    path.write_bytes(qc.encode_png(img))
    return path


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def test_high_contrast_hazard_passes_and_emits_bt709_grayscale_squint_and_histogram(
    tmp_path: Path,
) -> None:
    # Mid-gray (128, 128, 128) capture with a bright yellow hazard box,
    # pure green patch, pure blue patch, and a high-frequency checkerboard patch.
    img = _make_canvas(64, 64, (128, 128, 128, 255))
    # Bright hazard (L ~= 0.896 vs mid-gray 0.502 -> contrast ~= 0.394)
    _fill_rect(img, 24, 24, 16, 16, (255, 240, 40, 255))
    # Pure green vs pure blue patches to prove BT.709 luminance (NOT RGB average 85)
    _fill_rect(img, 2, 2, 6, 6, (0, 255, 0, 255))
    _fill_rect(img, 10, 2, 6, 6, (0, 0, 255, 255))
    # High-frequency 1px checkerboard in bottom-left for squint blur verification
    for y in range(48, 64):
        for x in range(0, 16):
            v = 240 if (x + y) % 2 == 0 else 20
            img.set_rgba(x, y, v, v, v, 255)

    png_path = _write_png(tmp_path / "capture.png", img)
    regions_path = tmp_path / "regions.json"
    regions_path.write_text(
        json.dumps(
            {
                "regions": [
                    {
                        "id": "lava-hazard",
                        "role": "hazard",
                        "x": 24,
                        "y": 24,
                        "width": 16,
                        "height": 16,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    gray_out = tmp_path / "out" / "grayscale.png"
    squint_out = tmp_path / "out" / "squint.png"
    report_out = tmp_path / "out" / "report.json"

    proc = _run_cli(
        str(png_path),
        "--regions",
        str(regions_path),
        "--grayscale-out",
        str(gray_out),
        "--squint-out",
        str(squint_out),
        "--report-out",
        str(report_out),
    )
    assert proc.returncode == 0, f"stderr: {proc.stderr}\nstdout: {proc.stdout}"
    assert proc.stderr == ""

    report = json.loads(proc.stdout)
    assert report == json.loads(report_out.read_text(encoding="utf-8"))
    assert report["schema_version"] == "read-check/v1"
    assert report["verdict"] == "PASS"
    assert report["width"] == 64
    assert report["height"] == 64
    assert report["findings"] == []
    assert "not universal aesthetic defaults" in report["thresholds"]["note"].lower()

    # Region contrast assertions
    assert len(report["regions"]) == 1
    hazard = report["regions"][0]
    assert hazard["id"] == "lava-hazard"
    assert hazard["role"] == "hazard"
    assert hazard["verdict"] == "PASS"
    assert hazard["contrast"] > 0.35
    assert hazard["region_luminance"] > 0.85
    assert 0.45 < hazard["ring_luminance"] < 0.55

    # Value histogram assertions (default 5 bands)
    hist = report["value_histogram"]
    assert len(hist) == 5
    assert sum(b["count"] for b in hist) == 64 * 64
    assert abs(sum(b["ratio"] for b in hist) - 1.0) < 1e-4

    # Grayscale PNG uses ITU-R BT.709 (green=182, blue=18), NOT average (85)
    gray_img = qc.decode_png(gray_out)
    assert (gray_img.width, gray_img.height) == (64, 64)
    gr, gg, gb, ga = gray_img.get_rgba(4, 4)
    br, bg, bb, ba = gray_img.get_rgba(12, 4)
    assert gr == gg == gb == 182 and ga == 255
    assert br == bg == bb == 18 and ba == 255
    assert gr != 85 and br != 85 and (gr - br) > 150

    # Squint PNG preserves dimensions and suppresses 1px checkerboard contrast
    squint_img = qc.decode_png(squint_out)
    assert (squint_img.width, squint_img.height) == (64, 64)
    orig_diffs = [
        abs(img.get_rgba(x, 56)[0] - img.get_rgba(x + 1, 56)[0]) for x in range(2, 13)
    ]
    squint_diffs = [
        abs(squint_img.get_rgba(x, 56)[0] - squint_img.get_rgba(x + 1, 56)[0])
        for x in range(2, 13)
    ]
    assert sum(orig_diffs) / len(orig_diffs) == 220.0
    assert sum(squint_diffs) / len(squint_diffs) < 25.0


def test_near_background_and_isoluminant_hazards_fail_with_exit_1(
    tmp_path: Path,
) -> None:
    # Mid-gray (128, 128, 128) has BT.709 luminance 128/255 = 0.5020.
    # Pure green (0, 179, 0) ALSO has BT.709 luminance 0.7152*179/255 = 0.5020!
    img = _make_canvas(80, 64, (128, 128, 128, 255))
    _fill_rect(img, 10, 20, 16, 16, (132, 128, 124, 255))  # muted near-gray
    _fill_rect(img, 48, 20, 16, 16, (0, 179, 0, 255))  # chromatic isoluminant trap

    png_path = _write_png(tmp_path / "low_contrast.png", img)
    # Also exercise bare top-level list [...] regions format
    regions_path = tmp_path / "regions_list.json"
    regions_path.write_text(
        json.dumps(
            [
                {"role": "hazard", "x": 10, "y": 20, "width": 16, "height": 16},
                {
                    "id": "isoluminant-slime",
                    "role": "enemy",
                    "x": 48,
                    "y": 20,
                    "width": 16,
                    "height": 16,
                },
            ]
        ),
        encoding="utf-8",
    )

    proc = _run_cli(str(png_path), "--regions", str(regions_path))
    assert proc.returncode == 1, f"stderr: {proc.stderr}\nstdout: {proc.stdout}"
    assert proc.stderr == ""

    report = json.loads(proc.stdout)
    assert report["verdict"] == "FAIL"
    assert len(report["regions"]) == 2
    assert all(r["verdict"] == "FAIL" for r in report["regions"])
    assert all(r["contrast"] < 0.02 for r in report["regions"])
    assert len(report["findings"]) == 2
    assert {f["code"] for f in report["findings"]} == {"LOW_REGION_CONTRAST"}
    assert {f["role"] for f in report["findings"]} == {"hazard", "enemy"}


def test_silhouette_alpha_and_corner_keyed_output_exact_target_height(
    tmp_path: Path,
) -> None:
    # 1. Alpha-transparent sprite: T-shaped character bbox 40x80 inside 128x128 canvas
    alpha_img = _make_canvas(128, 128, (0, 0, 0, 0))
    _fill_rect(alpha_img, 44, 24, 40, 20, (210, 90, 60, 255))  # top bar (y=24..43)
    _fill_rect(alpha_img, 58, 44, 12, 60, (190, 70, 50, 255))  # stem (y=44..103)
    alpha_path = _write_png(tmp_path / "sprite_alpha.png", alpha_img)
    alpha_sil_out = tmp_path / "scale_alpha.png"

    proc_alpha = _run_cli(
        str(alpha_path),
        "--silhouette",
        "--target-height",
        "40",
        "--silhouette-out",
        str(alpha_sil_out),
    )
    assert proc_alpha.returncode == 0, f"stderr: {proc_alpha.stderr}"
    rep_alpha = json.loads(proc_alpha.stdout)
    assert rep_alpha["verdict"] == "PASS"
    assert rep_alpha["outputs"]["silhouette_height"] == 40
    assert rep_alpha["outputs"]["silhouette_width"] == 20
    assert rep_alpha["outputs"]["silhouette_method"] == "alpha"

    sil_img = qc.decode_png(alpha_sil_out)
    assert sil_img.height == 40
    assert sil_img.width == 20
    # Top bar pixels are solid black; bottom-left empty cutout is clean white canvas
    assert sil_img.get_rgba(10, 4) == (0, 0, 0, 255)
    assert sil_img.get_rgba(10, 35) == (0, 0, 0, 255)
    assert sil_img.get_rgba(1, 35) == (255, 255, 255, 255)

    # 2. Opaque image: corner-keyed fallback with --bg-tolerance
    opaque_img = _make_canvas(96, 96, (180, 185, 190, 255))
    _fill_rect(opaque_img, 30, 18, 30, 60, (45, 55, 80, 255))
    opaque_path = _write_png(tmp_path / "sprite_opaque.png", opaque_img)
    opaque_sil_out = tmp_path / "scale_opaque.png"

    proc_opaque = _run_cli(
        str(opaque_path),
        "--silhouette",
        "--target-height",
        "30",
        "--silhouette-out",
        str(opaque_sil_out),
        "--bg-tolerance",
        "15.0",
    )
    assert proc_opaque.returncode == 0, f"stderr: {proc_opaque.stderr}"
    rep_opaque = json.loads(proc_opaque.stdout)
    assert rep_opaque["outputs"]["silhouette_method"] == "corner-keyed"
    assert rep_opaque["outputs"]["silhouette_height"] == 30
    sil_opaque = qc.decode_png(opaque_sil_out)
    assert sil_opaque.height == 30
    assert sil_opaque.width == 15
    assert sil_opaque.get_rgba(7, 15) == (0, 0, 0, 255)


def test_custom_min_contrast_ring_px_and_bands_3(tmp_path: Path) -> None:
    # Center box L ~= 0.70 on immediate ring L ~= 0.50 (contrast ~= 0.20),
    # surrounded further out by dark border L ~= 0.10.
    img = _make_canvas(80, 80, (26, 26, 26, 255))
    _fill_rect(img, 18, 18, 44, 44, (128, 128, 128, 255))  # mid-gray surround
    _fill_rect(img, 30, 30, 20, 20, (179, 179, 179, 255))  # target box (L ~= 0.702)
    png_path = _write_png(tmp_path / "banded.png", img)

    regions_path = tmp_path / "regions.json"
    regions_path.write_text(
        json.dumps(
            [{"role": "interactable", "x": 30, "y": 30, "width": 20, "height": 20}]
        ),
        encoding="utf-8",
    )

    # With --ring-px 8, ring stays inside mid-gray (contrast ~= 0.20):
    # PASS at --min-contrast 0.15, FAIL at --min-contrast 0.25.
    proc_pass = _run_cli(
        str(png_path),
        "--regions",
        str(regions_path),
        "--ring-px",
        "8",
        "--min-contrast",
        "0.15",
        "--bands",
        "3",
    )
    assert proc_pass.returncode == 0, f"stderr: {proc_pass.stderr}"
    rep_pass = json.loads(proc_pass.stdout)
    assert rep_pass["verdict"] == "PASS"
    assert rep_pass["thresholds"]["bands"] == 3
    assert rep_pass["thresholds"]["min_contrast"] == 0.15
    assert rep_pass["thresholds"]["ring_px"] == 8
    assert [b["label"] for b in rep_pass["value_histogram"]] == [
        "dark",
        "midtone",
        "light",
    ]
    assert sum(b["count"] for b in rep_pass["value_histogram"]) == 80 * 80
    assert abs(sum(b["ratio"] for b in rep_pass["value_histogram"]) - 1.0) < 1e-4

    proc_fail = _run_cli(
        str(png_path),
        "--regions",
        str(regions_path),
        "--ring-px",
        "8",
        "--min-contrast",
        "0.25",
        "--bands",
        "3",
    )
    assert proc_fail.returncode == 1
    rep_fail = json.loads(proc_fail.stdout)
    assert rep_fail["verdict"] == "FAIL"
    assert rep_fail["regions"][0]["verdict"] == "FAIL"

    # Widening --ring-px to 24 includes the dark outer frame, raising contrast above 0.25.
    proc_wide = _run_cli(
        str(png_path),
        "--regions",
        str(regions_path),
        "--ring-px",
        "24",
        "--min-contrast",
        "0.25",
    )
    assert proc_wide.returncode == 0
    rep_wide = json.loads(proc_wide.stdout)
    assert rep_wide["regions"][0]["ring_pixels"] > rep_pass["regions"][0]["ring_pixels"]
    assert rep_wide["regions"][0]["contrast"] > 0.25


def _assert_exit_2_clean(proc: subprocess.CompletedProcess[str]) -> None:
    assert proc.returncode == 2, (
        f"expected exit 2, got {proc.returncode}; stdout={proc.stdout!r} stderr={proc.stderr!r}"
    )
    assert proc.stderr.strip(), "expected non-empty error message on stderr"
    assert "Traceback" not in proc.stderr
    assert "Traceback" not in proc.stdout


def test_negative_paths_exit_2_without_traceback(tmp_path: Path) -> None:
    valid_img = _make_canvas(32, 32, (128, 128, 128, 255))
    _fill_rect(valid_img, 8, 8, 16, 16, (240, 240, 240, 255))
    valid_png = _write_png(tmp_path / "valid.png", valid_img)

    # 1. Missing input PNG
    _assert_exit_2_clean(_run_cli(str(tmp_path / "does_not_exist.png")))

    # 2. Malformed PNG (not a PNG header)
    bad_header = tmp_path / "bad_header.png"
    bad_header.write_bytes(b"not a png payload")
    _assert_exit_2_clean(_run_cli(str(bad_header)))

    # 3. Malformed PNG (valid header + corrupt zlib IDAT)
    def _chunk(kind: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(kind + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", crc)

    corrupt_png = tmp_path / "corrupt.png"
    corrupt_png.write_bytes(
        qc.PNG_SIG
        + _chunk(b"IHDR", struct.pack(">IIBBBBB", 4, 4, 8, 6, 0, 0, 0))
        + _chunk(b"IDAT", b"corrupt-zlib-data")
        + _chunk(b"IEND", b"")
    )
    _assert_exit_2_clean(_run_cli(str(corrupt_png)))

    # 4. Bad regions JSON: syntax error, empty list, bad types, missing fields, out-of-bounds, full-frame
    bad_region_payloads = [
        "{not valid json",
        "[]",
        json.dumps({"regions": []}),
        json.dumps([{"x": 0, "y": 0, "width": 8, "height": 8}]),  # missing role
        json.dumps(
            [{"role": "hazard", "x": True, "y": 0, "width": 8, "height": 8}]
        ),  # bool int
        json.dumps(
            [{"role": "hazard", "x": 1.5, "y": 0, "width": 8, "height": 8}]
        ),  # float
        json.dumps(
            [{"role": "hazard", "x": 0, "y": 0, "width": 0, "height": 8}]
        ),  # zero width
        json.dumps(
            [{"role": "hazard", "x": 28, "y": 0, "width": 8, "height": 8}]
        ),  # out of bounds x
        json.dumps(
            [{"role": "hazard", "x": 0, "y": 28, "width": 8, "height": 8}]
        ),  # out of bounds y
        json.dumps(
            [{"role": "hazard", "x": 0, "y": 0, "width": 32, "height": 32}]
        ),  # no ring pixels
    ]
    for i, payload in enumerate(bad_region_payloads):
        rpath = tmp_path / f"bad_regions_{i}.json"
        rpath.write_text(payload, encoding="utf-8")
        _assert_exit_2_clean(_run_cli(str(valid_png), "--regions", str(rpath)))

    # Missing regions file
    _assert_exit_2_clean(
        _run_cli(str(valid_png), "--regions", str(tmp_path / "missing.json"))
    )

    # 5. Invalid silhouette flags
    sil_out = tmp_path / "sil.png"
    _assert_exit_2_clean(_run_cli(str(valid_png), "--silhouette"))
    _assert_exit_2_clean(
        _run_cli(str(valid_png), "--silhouette", "--target-height", "24")
    )
    _assert_exit_2_clean(
        _run_cli(str(valid_png), "--silhouette", "--silhouette-out", str(sil_out))
    )
    _assert_exit_2_clean(
        _run_cli(
            str(valid_png),
            "--silhouette",
            "--target-height",
            "0",
            "--silhouette-out",
            str(sil_out),
        )
    )
    _assert_exit_2_clean(
        _run_cli(
            str(valid_png),
            "--silhouette",
            "--target-height",
            "-8",
            "--silhouette-out",
            str(sil_out),
        )
    )
    _assert_exit_2_clean(_run_cli(str(valid_png), "--target-height", "24"))
    _assert_exit_2_clean(_run_cli(str(valid_png), "--silhouette-out", str(sil_out)))

    # 6. Silhouette on blank transparent OR solid uniform opaque image exits 2
    blank_alpha = _write_png(
        tmp_path / "blank_alpha.png", _make_canvas(16, 16, (0, 0, 0, 0))
    )
    _assert_exit_2_clean(
        _run_cli(
            str(blank_alpha),
            "--silhouette",
            "--target-height",
            "16",
            "--silhouette-out",
            str(sil_out),
        )
    )
    solid_opaque = _write_png(
        tmp_path / "solid_opaque.png", _make_canvas(16, 16, (100, 100, 100, 255))
    )
    _assert_exit_2_clean(
        _run_cli(
            str(solid_opaque),
            "--silhouette",
            "--target-height",
            "16",
            "--silhouette-out",
            str(sil_out),
        )
    )

    # 7. Invalid numeric CLI flags
    _assert_exit_2_clean(_run_cli(str(valid_png), "--bands", "4"))
    _assert_exit_2_clean(_run_cli(str(valid_png), "--ring-px", "0"))
    _assert_exit_2_clean(_run_cli(str(valid_png), "--min-contrast", "1.5"))
    _assert_exit_2_clean(_run_cli(str(valid_png), "--min-contrast", "nan"))
    _assert_exit_2_clean(_run_cli(str(valid_png), "--bg-tolerance", "-1"))
    _assert_exit_2_clean(_run_cli(str(valid_png), "--unknown-flag"))

    # Negative x in regions JSON
    neg_x = tmp_path / "neg_x.json"
    neg_x.write_text(
        json.dumps([{"role": "player", "x": -1, "y": 0, "width": 8, "height": 8}]),
        encoding="utf-8",
    )
    _assert_exit_2_clean(_run_cli(str(valid_png), "--regions", str(neg_x)))

    # Bare invocation without optional flags still succeeds and returns PASS + histogram
    bare_proc = _run_cli(str(valid_png))
    assert bare_proc.returncode == 0
    bare_rep = json.loads(bare_proc.stdout)
    assert bare_rep["verdict"] == "PASS"
    assert bare_rep["regions"] == []
    assert bare_rep["outputs"]["silhouette_height"] is None
    assert sum(b["count"] for b in bare_rep["value_histogram"]) == 32 * 32

    # --help exits 0 cleanly
    help_proc = _run_cli("--help")
    assert help_proc.returncode == 0
    assert "--grayscale-out" in help_proc.stdout
    assert "--silhouette" in help_proc.stdout


def test_value_histogram_exact_bt709_band_counts_for_3_and_5_bands(
    tmp_path: Path,
) -> None:
    # 20x10 image (200 px) with 5 equal 4x10 strips (40 px each) chosen so BT.709
    # luminance lands one strip per 5-band bucket while channel average (R+G+B)/765
    # shifts pure blue (0.0722 vs 0.3333), pure red (0.2126 vs 0.3333), pure green
    # (0.7152 vs 0.3333), and yellow (0.9278 vs 0.6667) into wrong bands.
    img = _make_canvas(20, 10, (0, 0, 0, 255))
    strips = [
        (0, (0, 0, 255, 255)),  # BT.709 0.0722 -> 5-band 0, 3-band 0 (avg -> 1, 1)
        (4, (255, 0, 0, 255)),  # BT.709 0.2126 -> 5-band 1, 3-band 0 (avg -> 1, 1)
        (8, (128, 128, 128, 255)),  # BT.709 0.5020 -> 5-band 2, 3-band 1
        (12, (0, 255, 0, 255)),  # BT.709 0.7152 -> 5-band 3, 3-band 2 (avg -> 1, 1)
        (16, (255, 255, 0, 255)),  # BT.709 0.9278 -> 5-band 4, 3-band 2 (avg -> 3, 2)
    ]
    for x0, rgba in strips:
        _fill_rect(img, x0, 0, 4, 10, rgba)
    png_path = _write_png(tmp_path / "bt709_strips.png", img)

    proc5 = _run_cli(str(png_path), "--bands", "5")
    assert proc5.returncode == 0, f"stderr: {proc5.stderr}"
    hist5 = json.loads(proc5.stdout)["value_histogram"]
    assert [b["count"] for b in hist5] == [40, 40, 40, 40, 40]
    assert [b["ratio"] for b in hist5] == [0.2, 0.2, 0.2, 0.2, 0.2]

    proc3 = _run_cli(str(png_path), "--bands", "3")
    assert proc3.returncode == 0, f"stderr: {proc3.stderr}"
    hist3 = json.loads(proc3.stdout)["value_histogram"]
    assert [b["label"] for b in hist3] == ["dark", "midtone", "light"]
    assert [b["count"] for b in hist3] == [80, 40, 80]
    assert [b["ratio"] for b in hist3] == [0.4, 0.2, 0.4]


def test_squint_requires_both_downscale_and_blur_on_step_edge_and_stripes(
    tmp_path: Path,
) -> None:
    # 1. Hard vertical step edge at x=32 on 64x64 (left=0, right=255).
    # With factor=4 downscale (16x16) + 2-pass 3x3 blur + bilinear upscale, the
    # transition spans ~14px (x=25..38). Removing EITHER blur (blurred=small) OR
    # downscale (factor=1.0) shrinks the transition to only 4px (x=30..33),
    # leaving x=27 at 0 and x=36 at 255.
    step_img = _make_canvas(64, 64, (0, 0, 0, 255))
    _fill_rect(step_img, 32, 0, 32, 64, (255, 255, 255, 255))
    step_path = _write_png(tmp_path / "step_edge.png", step_img)
    step_squint_out = tmp_path / "step_squint.png"

    proc_step = _run_cli(str(step_path), "--squint-out", str(step_squint_out))
    assert proc_step.returncode == 0, f"stderr: {proc_step.stderr}"
    squint_step = qc.decode_png(step_squint_out)
    assert (squint_step.width, squint_step.height) == (64, 64)

    mid_row = [squint_step.get_rgba(x, 32)[0] for x in range(64)]
    transition_xs = [x for x, v in enumerate(mid_row) if 10 < v < 245]
    assert len(transition_xs) >= 10, f"transition too narrow: {transition_xs}"
    assert mid_row[27] > 15, (
        f"expected downscale+blur spread at x=27, got {mid_row[27]}"
    )
    assert mid_row[36] < 240, (
        f"expected downscale+blur spread at x=36, got {mid_row[36]}"
    )
    assert mid_row[0] == 0 and mid_row[63] == 255

    # 2. 2px alternating vertical stripes: 4x area downscale collapses each 4px cell
    # to uniform mid-gray (ripple < 10), whereas blur-only (factor=1.0) leaves > 80 ripple.
    stripe_img = _make_canvas(64, 64, (0, 0, 0, 255))
    for x in range(64):
        v = 255 if (x // 2) % 2 == 0 else 0
        for y in range(64):
            stripe_img.set_rgba(x, y, v, v, v, 255)
    stripe_path = _write_png(tmp_path / "stripes_2px.png", stripe_img)
    stripe_squint_out = tmp_path / "stripes_squint.png"

    proc_stripe = _run_cli(str(stripe_path), "--squint-out", str(stripe_squint_out))
    assert proc_stripe.returncode == 0, f"stderr: {proc_stripe.stderr}"
    squint_stripe = qc.decode_png(stripe_squint_out)
    interior = [squint_stripe.get_rgba(x, 32)[0] for x in range(8, 56)]
    assert max(interior) - min(interior) < 10, (
        f"expected 4x downscale to collapse 2px stripes, got range {min(interior)}..{max(interior)}"
    )


def test_silhouette_bg_tolerance_keys_out_within_tolerance_noise_and_respects_zero(
    tmp_path: Path,
) -> None:
    # Opaque 96x96 image: base background (180, 185, 190) at corners, subtle noise
    # patches (184, 188, 193) at Euclidean distance sqrt(34) ~= 5.83 near opposite
    # margins, and a 30x60 dark subject centered at (30, 18).
    img = _make_canvas(96, 96, (180, 185, 190, 255))
    _fill_rect(img, 4, 4, 4, 4, (184, 188, 193, 255))
    _fill_rect(img, 88, 88, 4, 4, (184, 188, 193, 255))
    _fill_rect(img, 30, 18, 30, 60, (45, 55, 80, 255))
    png_path = _write_png(tmp_path / "noisy_bg.png", img)

    # With --bg-tolerance 15.0 (> 5.83), noise is keyed out -> exact 15x30 silhouette.
    sil_tol = tmp_path / "sil_tol15.png"
    proc_tol = _run_cli(
        str(png_path),
        "--silhouette",
        "--target-height",
        "30",
        "--silhouette-out",
        str(sil_tol),
        "--bg-tolerance",
        "15.0",
    )
    assert proc_tol.returncode == 0, f"stderr: {proc_tol.stderr}"
    rep_tol = json.loads(proc_tol.stdout)
    assert rep_tol["outputs"]["silhouette_method"] == "corner-keyed"
    assert rep_tol["outputs"]["silhouette_width"] == 15
    assert rep_tol["outputs"]["silhouette_height"] == 30
    dec_tol = qc.decode_png(sil_tol)
    assert (dec_tol.width, dec_tol.height) == (15, 30)
    assert dec_tol.get_rgba(0, 0) == (0, 0, 0, 255)
    assert dec_tol.get_rgba(14, 29) == (0, 0, 0, 255)

    # With --bg-tolerance 0, noise patches at (4,4) and (88,88) stay foreground ->
    # bbox widens to 88x88, changing silhouette_width from 15 to 30.
    sil_zero = tmp_path / "sil_tol0.png"
    proc_zero = _run_cli(
        str(png_path),
        "--silhouette",
        "--target-height",
        "30",
        "--silhouette-out",
        str(sil_zero),
        "--bg-tolerance",
        "0",
    )
    assert proc_zero.returncode == 0, f"stderr: {proc_zero.stderr}"
    rep_zero = json.loads(proc_zero.stdout)
    assert rep_zero["outputs"]["silhouette_width"] == 30
    assert rep_zero["outputs"]["silhouette_height"] == 30
    dec_zero = qc.decode_png(sil_zero)
    assert (dec_zero.width, dec_zero.height) == (30, 30)
    # Gap between top-right empty corner and subject is white canvas
    assert dec_zero.get_rgba(28, 1) == (255, 255, 255, 255)

    # Subtle subject at RGB distance 10.0 from corners: detected at tolerance 5.0,
    # keyed out completely (exit 2) at tolerance 15.0.
    subtle_img = _make_canvas(32, 32, (180, 185, 190, 255))
    _fill_rect(subtle_img, 10, 6, 12, 20, (190, 185, 190, 255))
    subtle_path = _write_png(tmp_path / "subtle_subject.png", subtle_img)
    sil_subtle = tmp_path / "sil_subtle.png"

    proc_keep = _run_cli(
        str(subtle_path),
        "--silhouette",
        "--target-height",
        "20",
        "--silhouette-out",
        str(sil_subtle),
        "--bg-tolerance",
        "5.0",
    )
    assert proc_keep.returncode == 0, f"stderr: {proc_keep.stderr}"
    assert json.loads(proc_keep.stdout)["outputs"]["silhouette_width"] == 12

    _assert_exit_2_clean(
        _run_cli(
            str(subtle_path),
            "--silhouette",
            "--target-height",
            "20",
            "--silhouette-out",
            str(sil_subtle),
            "--bg-tolerance",
            "15.0",
        )
    )
