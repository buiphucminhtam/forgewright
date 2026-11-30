"""Deterministic tests for scripts/art-direction/sprite-anim-qc.py."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "sprite_anim_qc", ROOT / "scripts" / "art-direction" / "sprite-anim-qc.py"
)
assert SPEC and SPEC.loader
qc = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = qc
SPEC.loader.exec_module(qc)


def _make_frame(
    w: int,
    h: int,
    rect: tuple[int, int, int, int],
    rgba: tuple[int, int, int, int] = (200, 120, 60, 255),
    *,
    extrude_bleed: bool = True,
    bg_rgb: tuple[int, int, int] = (0, 0, 0),
) -> object:
    px = bytearray(w * h * 4)
    for y in range(h):
        for x in range(w):
            idx = (y * w + x) * 4
            px[idx] = bg_rgb[0]
            px[idx + 1] = bg_rgb[1]
            px[idx + 2] = bg_rgb[2]
            px[idx + 3] = 0
    img = qc.RGBAImage(w, h, px)
    x0, y0, x1, y1 = rect
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            img.set_rgba(x, y, *rgba)
    if extrude_bleed:
        for y in range(max(0, y0 - 1), min(h, y1 + 2)):
            for x in range(max(0, x0 - 1), min(w, x1 + 2)):
                _, _, _, a = img.get_rgba(x, y)
                if a == 0:
                    img.set_rgba(x, y, rgba[0], rgba[1], rgba[2], 0)
    return img


def _pack_horizontal(frames: list[object], dest: Path) -> Path:
    fw, fh = frames[0].width, frames[0].height
    sheet = qc.RGBAImage(fw * len(frames), fh, bytearray(fw * len(frames) * fh * 4))
    for i, frame in enumerate(frames):
        for y in range(fh):
            for x in range(fw):
                sheet.set_rgba(i * fw + x, y, *frame.get_rgba(x, y))
    dest.write_bytes(qc.encode_png(sheet))
    return dest


def test_clean_loop_passes_and_emits_contact_sheet_and_temporal_strip(
    tmp_path: Path,
) -> None:
    frames = [
        _make_frame(24, 24, (7, 6, 15, 20)),
        _make_frame(24, 24, (8, 5, 16, 20)),
        _make_frame(24, 24, (9, 6, 17, 20)),
        _make_frame(24, 24, (8, 6, 16, 20)),
    ]
    sheet_path = _pack_horizontal(frames, tmp_path / "walk.png")
    contact = tmp_path / "contact.png"
    strip = tmp_path / "strip.png"

    exit_code = qc.main(
        [
            str(sheet_path),
            "--cols",
            "4",
            "--rows",
            "1",
            "--loop",
            "--contact-sheet",
            str(contact),
            "--temporal-strip",
            str(strip),
        ]
    )
    assert exit_code == 0
    assert contact.is_file() and qc.decode_png(contact).width > 0
    assert strip.is_file() and qc.decode_png(strip).width > 0

    loaded, meta = qc.load_frames(sheet_path, cols=4, rows=1)
    report = qc.analyze_sequence(loaded, meta, loop=True)
    assert report["status"] == "PASS"
    assert report["findings"] == []
    assert report["telemetry"]["foot_drift_px"] == 0.0


def test_detects_pivot_foot_drift_and_border_clipping(tmp_path: Path) -> None:
    frames = [
        _make_frame(24, 24, (7, 6, 15, 20)),
        _make_frame(24, 24, (7, 2, 15, 15)),  # 5px foot jump
        _make_frame(24, 24, (0, 6, 15, 20)),  # touches left border x=0
        _make_frame(24, 24, (7, 6, 15, 20)),
    ]
    sheet_path = _pack_horizontal(frames, tmp_path / "jitter.png")
    loaded, meta = qc.load_frames(sheet_path, cols=4, rows=1)
    report = qc.analyze_sequence(loaded, meta, loop=False, max_foot_drift_px=1.0)
    codes = {f["code"] for f in report["findings"]}
    assert report["status"] == "FAIL"
    assert "PIVOT_FOOT_DRIFT" in codes
    assert "BORDER_CLIPPING" in codes


def test_detects_loop_seam_pop_and_duplicate_wrap_frame(tmp_path: Path) -> None:
    pop_frames = [
        _make_frame(32, 32, (4, 10, 10, 26)),
        _make_frame(32, 32, (6, 10, 12, 26)),
        _make_frame(32, 32, (8, 10, 14, 26)),
        _make_frame(32, 32, (20, 10, 28, 26)),  # huge jump back to frame 0
    ]
    pop_sheet = _pack_horizontal(pop_frames, tmp_path / "pop.png")
    loaded, meta = qc.load_frames(pop_sheet, cols=4, rows=1)
    pop_report = qc.analyze_sequence(loaded, meta, loop=True)
    assert pop_report["status"] == "FAIL"
    assert any(f["code"] == "LOOP_SEAM_POP" for f in pop_report["findings"])

    dup_frames = [
        _make_frame(24, 24, (6, 6, 14, 20)),
        _make_frame(24, 24, (9, 6, 17, 20)),
        _make_frame(24, 24, (11, 6, 19, 20)),
        _make_frame(24, 24, (6, 6, 14, 20)),  # exact duplicate of frame 0
    ]
    dup_sheet = _pack_horizontal(dup_frames, tmp_path / "dup.png")
    loaded_dup, meta_dup = qc.load_frames(dup_sheet, cols=4, rows=1)
    dup_report = qc.analyze_sequence(loaded_dup, meta_dup, loop=True)
    assert any(
        f["code"] == "DUPLICATE_LOOP_WRAP_FRAME" for f in dup_report["findings"]
    )


def test_detects_alpha_bleed_halo_and_flash_advisory(tmp_path: Path) -> None:
    halo_frames = [
        _make_frame(
            24,
            24,
            (6, 6, 17, 17),
            rgba=(240, 240, 240, 255),
            extrude_bleed=False,
            bg_rgb=(0, 0, 0),
        ),
        _make_frame(
            24,
            24,
            (2, 2, 21, 21),
            rgba=(255, 255, 255, 255),
            extrude_bleed=False,
            bg_rgb=(0, 0, 0),
        ),
    ]
    sheet = _pack_horizontal(halo_frames, tmp_path / "halo.png")
    loaded, meta = qc.load_frames(sheet, cols=2, rows=1)
    report = qc.analyze_sequence(loaded, meta, mode="vfx")
    codes = {f["code"] for f in report["findings"]}
    assert "ALPHA_BLEED_HALO" in codes
    assert "FLASH_LUMINANCE_ADVISORY" in codes


def test_supports_trimmed_json_atlas_and_frame_directory(tmp_path: Path) -> None:
    f0 = _make_frame(16, 16, (4, 4, 11, 13))
    f1 = _make_frame(16, 16, (5, 4, 12, 13))
    sheet = _pack_horizontal([f0, f1], tmp_path / "atlas.png")
    atlas_json = tmp_path / "atlas.json"
    atlas_json.write_text(
        json.dumps(
            {
                "frames": [
                    {
                        "filename": "idle_0",
                        "frame": {"x": 4, "y": 4, "w": 8, "h": 10},
                        "spriteSourceSize": {"x": 4, "y": 4, "w": 8, "h": 10},
                        "sourceSize": {"w": 16, "h": 16},
                    },
                    {
                        "filename": "idle_1",
                        "frame": {"x": 21, "y": 4, "w": 8, "h": 10},
                        "spriteSourceSize": {"x": 5, "y": 4, "w": 8, "h": 10},
                        "sourceSize": {"w": 16, "h": 16},
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    loaded, meta = qc.load_frames(sheet, atlas_path=atlas_json)
    report = qc.analyze_sequence(loaded, meta)
    assert meta["source_kind"] == "atlas"
    assert report["status"] == "PASS"

    frames_dir = tmp_path / "seq"
    frames_dir.mkdir()
    (frames_dir / "00.png").write_bytes(qc.encode_png(f0))
    (frames_dir / "01.png").write_bytes(qc.encode_png(f1))
    dir_loaded, dir_meta = qc.load_frames(frames_dir)
    assert dir_meta["source_kind"] == "directory"
    assert qc.analyze_sequence(dir_loaded, dir_meta)["status"] == "PASS"


def test_rejects_png_bomb_out_of_range_palette_and_negative_grid(
    tmp_path: Path,
) -> None:
    import struct
    import zlib

    def chunk(kind: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(kind + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", crc)

    # 1. Oversized IHDR dimensions (PNG bomb)
    bomb = tmp_path / "bomb.png"
    bomb.write_bytes(
        qc.PNG_SIG
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 20000, 20000, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(b"\x00"))
        + chunk(b"IEND", b"")
    )
    assert qc.main([str(bomb), "--cols", "1", "--rows", "1"]) == 2

    # 2. Out-of-range indexed PLTE pixel index must fail cleanly, never shrink buffer
    bad_pal = tmp_path / "bad_pal.png"
    bad_pal.write_bytes(
        qc.PNG_SIG
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 1, 8, 3, 0, 0, 0))
        + chunk(b"PLTE", bytes([255, 0, 0]))  # only 1 palette entry (index 0)
        + chunk(b"IDAT", zlib.compress(bytes([0, 0, 5])))  # index 5 out of range
        + chunk(b"IEND", b"")
    )
    assert qc.main([str(bad_pal), "--cols", "1", "--rows", "1"]) == 2

    # 3. Negative --cols must fail cleanly (never return 0 frames PASS)
    valid = _pack_horizontal([_make_frame(16, 16, (4, 4, 10, 12))], tmp_path / "ok.png")
    assert qc.main([str(valid), "--cols", "-2", "--rows", "1"]) == 2

    # 4. Corrupt zlib IDAT caught cleanly with exit code 2
    corrupt = tmp_path / "corrupt.png"
    corrupt.write_bytes(
        qc.PNG_SIG
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 4, 4, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", b"not-valid-zlib")
        + chunk(b"IEND", b"")
    )
    assert qc.main([str(corrupt), "--cols", "1", "--rows", "1"]) == 2
