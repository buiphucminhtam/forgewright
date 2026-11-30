#!/usr/bin/env python3
"""Deterministic pixel-level QC and diagnostic contact-sheet generator for 2D spritesheets, flipbooks, and frame sequences.

Zero external dependencies: decodes and encodes standard 8-bit PNGs using Python's stdlib
(struct + zlib) so it runs reliably in minimal local-first CI environments.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any


PNG_SIG = b"\x89PNG\r\n\x1a\n"
MAX_PNG_DIM = 8192
MAX_PNG_PIXELS = 33_554_432  # 32 megapixels cap against PNG decompression bombs
MAX_ATLAS_BYTES = 10 * 1024 * 1024


@dataclass
class RGBAImage:
    width: int
    height: int
    pixels: bytearray  # len == width * height * 4 (R, G, B, A)

    def get_rgba(self, x: int, y: int) -> tuple[int, int, int, int]:
        idx = (y * self.width + x) * 4
        return (
            self.pixels[idx],
            self.pixels[idx + 1],
            self.pixels[idx + 2],
            self.pixels[idx + 3],
        )

    def set_rgba(self, x: int, y: int, r: int, g: int, b: int, a: int) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            idx = (y * self.width + x) * 4
            self.pixels[idx] = r
            self.pixels[idx + 1] = g
            self.pixels[idx + 2] = b
            self.pixels[idx + 3] = a

    def crop(self, x0: int, y0: int, w: int, h: int) -> RGBAImage:
        out = bytearray(w * h * 4)
        for row in range(h):
            src_start = ((y0 + row) * self.width + x0) * 4
            dst_start = row * w * 4
            out[dst_start : dst_start + w * 4] = self.pixels[
                src_start : src_start + w * 4
            ]
        return RGBAImage(w, h, out)


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _unfilter_scanlines(
    raw: bytes, width: int, height: int, bpp: int
) -> bytearray:
    stride = width * bpp
    expected = (stride + 1) * height
    if len(raw) < expected:
        raise ValueError("decompressed PNG payload shorter than expected scanlines")
    out = bytearray(stride * height)
    pos = 0
    for y in range(height):
        flt = raw[pos]
        pos += 1
        row_start = y * stride
        prev_start = (y - 1) * stride
        for x in range(stride):
            val = raw[pos + x]
            left = out[row_start + x - bpp] if x >= bpp else 0
            up = out[prev_start + x] if y > 0 else 0
            up_left = out[prev_start + x - bpp] if (y > 0 and x >= bpp) else 0
            if flt == 0:
                recon = val
            elif flt == 1:
                recon = (val + left) & 0xFF
            elif flt == 2:
                recon = (val + up) & 0xFF
            elif flt == 3:
                recon = (val + ((left + up) >> 1)) & 0xFF
            elif flt == 4:
                recon = (val + _paeth(left, up, up_left)) & 0xFF
            else:
                raise ValueError(f"unsupported PNG filter type: {flt}")
            out[row_start + x] = recon
        pos += stride
    return out


def decode_png(path: Path) -> RGBAImage:
    data = path.read_bytes()
    if not data.startswith(PNG_SIG):
        raise ValueError(f"{path} is not a PNG file")
    cursor = 8
    width = height = bit_depth = color_type = interlace = 0
    ihdr_seen = False
    idat_chunks: list[bytes] = []
    palette: bytes = b""
    trns: bytes = b""
    iend_seen = False

    while cursor + 12 <= len(data):
        length = struct.unpack(">I", data[cursor : cursor + 4])[0]
        kind = data[cursor + 4 : cursor + 8]
        end = cursor + 12 + length
        if end > len(data):
            raise ValueError("truncated PNG chunk")
        payload = data[cursor + 8 : cursor + 8 + length]
        crc = struct.unpack(">I", data[cursor + 8 + length : end])[0]
        if (zlib.crc32(kind + payload) & 0xFFFFFFFF) != crc:
            raise ValueError("PNG CRC mismatch")
        if kind == b"IHDR":
            if ihdr_seen or length != 13:
                raise ValueError("invalid or duplicate PNG IHDR chunk")
            width, height, bit_depth, color_type, comp, flt, interlace = (
                struct.unpack(">IIBBBBB", payload)
            )
            if comp != 0 or flt != 0 or interlace != 0:
                raise ValueError("interlaced or non-standard PNG is unsupported")
            if bit_depth != 8:
                raise ValueError(f"only 8-bit PNG is supported (got {bit_depth}-bit)")
            if (
                width <= 0
                or height <= 0
                or width > MAX_PNG_DIM
                or height > MAX_PNG_DIM
                or width * height > MAX_PNG_PIXELS
            ):
                raise ValueError(
                    f"PNG dimensions {width}x{height} exceed safe limits ({MAX_PNG_DIM}px / {MAX_PNG_PIXELS} pixels)"
                )
            ihdr_seen = True
        elif kind == b"PLTE":
            palette = payload
        elif kind == b"tRNS":
            trns = payload
        elif kind == b"IDAT":
            idat_chunks.append(payload)
        elif kind == b"IEND":
            if length != 0:
                raise ValueError("non-empty PNG IEND chunk")
            iend_seen = True
            break
        cursor = end

    if not ihdr_seen or not idat_chunks or not iend_seen or width <= 0 or height <= 0:
        raise ValueError("incomplete PNG structure")

    bpp_map = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
    if color_type not in bpp_map:
        raise ValueError(f"unsupported PNG color type: {color_type}")
    bpp = bpp_map[color_type]
    expected_raw = (width * bpp + 1) * height
    decompressor = zlib.decompressobj()
    raw = decompressor.decompress(b"".join(idat_chunks), expected_raw + 1)
    if len(raw) > expected_raw or decompressor.unconsumed_tail:
        raise ValueError("PNG IDAT payload exceeds declared dimensions")
    unfiltered = _unfilter_scanlines(raw, width, height, bpp)

    if color_type == 6:
        return RGBAImage(width, height, unfiltered)

    rgba = bytearray(width * height * 4)
    total = width * height
    if color_type == 2:
        for i in range(total):
            s = i * 3
            d = i * 4
            rgba[d : d + 3] = unfiltered[s : s + 3]
            rgba[d + 3] = 255
    elif color_type == 0:
        for i in range(total):
            v = unfiltered[i]
            d = i * 4
            rgba[d] = rgba[d + 1] = rgba[d + 2] = v
            rgba[d + 3] = 255
    elif color_type == 4:
        for i in range(total):
            v = unfiltered[i * 2]
            a = unfiltered[i * 2 + 1]
            d = i * 4
            rgba[d] = rgba[d + 1] = rgba[d + 2] = v
            rgba[d + 3] = a
    elif color_type == 3:
        if len(palette) < 3 or len(palette) % 3 != 0:
            raise ValueError("indexed PNG missing valid PLTE chunk")
        max_entries = len(palette) // 3
        for i in range(total):
            idx = unfiltered[i]
            if idx >= max_entries:
                raise ValueError(f"indexed PNG palette index {idx} out of range ({max_entries})")
            p = idx * 3
            d = i * 4
            rgba[d : d + 3] = palette[p : p + 3]
            rgba[d + 3] = trns[idx] if idx < len(trns) else 255
    return RGBAImage(width, height, rgba)


def encode_png(img: RGBAImage) -> bytes:
    def chunk(kind: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(kind + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", img.width, img.height, 8, 6, 0, 0, 0)
    stride = img.width * 4
    rows = bytearray()
    for y in range(img.height):
        rows.append(0)
        start = y * stride
        rows.extend(img.pixels[start : start + stride])
    idat = zlib.compress(bytes(rows), level=6)
    return PNG_SIG + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def load_frames(
    source: Path,
    *,
    cols: int | None = None,
    rows: int | None = None,
    frame_width: int | None = None,
    frame_height: int | None = None,
    atlas_path: Path | None = None,
) -> tuple[list[RGBAImage], dict[str, Any]]:
    if source.is_dir():
        pngs = sorted(p for p in source.iterdir() if p.suffix.lower() == ".png")
        if not pngs:
            raise ValueError(f"no PNG files found in {source}")
        frames = [decode_png(p) for p in pngs]
        w0, h0 = frames[0].width, frames[0].height
        if any(f.width != w0 or f.height != h0 for f in frames):
            raise ValueError("all frame PNGs in directory must share dimensions")
        return frames, {
            "source_kind": "directory",
            "frame_width": w0,
            "frame_height": h0,
            "frame_count": len(frames),
        }

    sheet = decode_png(source)
    if atlas_path is not None:
        return _slice_from_atlas(sheet, atlas_path)

    if cols is not None or rows is not None:
        if not cols or not rows or cols <= 0 or rows <= 0:
            raise ValueError("--cols and --rows must both be positive integers")
        if sheet.width % cols != 0 or sheet.height % rows != 0:
            raise ValueError(
                f"sheet {sheet.width}x{sheet.height} is not evenly divisible by {cols}x{rows}"
            )
        fw, fh = sheet.width // cols, sheet.height // rows
    elif frame_width is not None or frame_height is not None:
        if not frame_width or not frame_height or frame_width <= 0 or frame_height <= 0:
            raise ValueError(
                "--frame-width and --frame-height must both be positive integers"
            )
        if sheet.width % frame_width != 0 or sheet.height % frame_height != 0:
            raise ValueError(
                f"sheet {sheet.width}x{sheet.height} is not evenly divisible by {frame_width}x{frame_height}"
            )
        fw, fh = frame_width, frame_height
        cols, rows = sheet.width // fw, sheet.height // fh
    else:
        raise ValueError(
            "spritesheet input requires --cols/--rows, --frame-width/--frame-height, or --atlas"
        )

    frames = []
    for r in range(rows):
        for c in range(cols):
            frames.append(sheet.crop(c * fw, r * fh, fw, fh))
    return frames, {
        "source_kind": "spritesheet",
        "sheet_width": sheet.width,
        "sheet_height": sheet.height,
        "cols": cols,
        "rows": rows,
        "frame_width": fw,
        "frame_height": fh,
        "frame_count": len(frames),
    }


def _slice_from_atlas(
    sheet: RGBAImage, atlas_path: Path
) -> tuple[list[RGBAImage], dict[str, Any]]:
    raw_bytes = atlas_path.read_bytes()
    if len(raw_bytes) > MAX_ATLAS_BYTES:
        raise ValueError(f"atlas JSON exceeds {MAX_ATLAS_BYTES} byte limit")
    doc = json.loads(raw_bytes.decode("utf-8"))
    raw_frames = doc.get("frames")
    entries: list[dict[str, Any]]
    if isinstance(raw_frames, list):
        entries = raw_frames
    elif isinstance(raw_frames, dict):
        entries = [raw_frames[k] for k in sorted(raw_frames)]
    else:
        raise ValueError("atlas JSON missing frames list or map")
    if not entries:
        raise ValueError("atlas JSON contains zero frames")

    canvas_w = max(int(e.get("sourceSize", e["frame"])["w"]) for e in entries)
    canvas_h = max(int(e.get("sourceSize", e["frame"])["h"]) for e in entries)
    if (
        canvas_w <= 0
        or canvas_h <= 0
        or canvas_w > MAX_PNG_DIM
        or canvas_h > MAX_PNG_DIM
        or canvas_w * canvas_h * len(entries) > MAX_PNG_PIXELS * 4
    ):
        raise ValueError(
            f"atlas frame canvas {canvas_w}x{canvas_h} x {len(entries)} exceeds safe pixel budget"
        )

    frames: list[RGBAImage] = []
    for entry in entries:
        rect = entry["frame"]
        dst_rect = entry.get("spriteSourceSize", {"x": 0, "y": 0})
        rotated = bool(entry.get("rotated", False))
        rx, ry, rw, rh = int(rect["x"]), int(rect["y"]), int(rect["w"]), int(rect["h"])
        if rw <= 0 or rh <= 0:
            raise ValueError("atlas frame width/height must be positive")
        canvas = RGBAImage(canvas_w, canvas_h, bytearray(canvas_w * canvas_h * 4))
        ox, oy = int(dst_rect.get("x", 0)), int(dst_rect.get("y", 0))
        if rotated:
            # TexturePacker rotates 90 deg CW on sheet (sheet rect is rh wide x rw tall); unrotate 90 deg CCW
            for y in range(rh):
                for x in range(rw):
                    sx, sy = rx + (rh - 1 - y), ry + x
                    if 0 <= sx < sheet.width and 0 <= sy < sheet.height:
                        canvas.set_rgba(ox + x, oy + y, *sheet.get_rgba(sx, sy))
        else:
            # Preserve 1px atlas bleed margin around trimmed sprite when present on sheet
            for y in range(-1, rh + 1):
                for x in range(-1, rw + 1):
                    sx, sy = rx + x, ry + y
                    dx, dy = ox + x, oy + y
                    if not (0 <= sx < sheet.width and 0 <= sy < sheet.height):
                        continue
                    if not (0 <= dx < canvas_w and 0 <= dy < canvas_h):
                        continue
                    r, g, b, a = sheet.get_rgba(sx, sy)
                    if 0 <= x < rw and 0 <= y < rh:
                        canvas.set_rgba(dx, dy, r, g, b, a)
                    elif a == 0:
                        canvas.set_rgba(dx, dy, r, g, b, 0)
        frames.append(canvas)

    return frames, {
        "source_kind": "atlas",
        "sheet_width": sheet.width,
        "sheet_height": sheet.height,
        "frame_width": canvas_w,
        "frame_height": canvas_h,
        "frame_count": len(frames),
    }


def _analyze_frame(frame: RGBAImage, alpha_threshold: int = 16) -> dict[str, Any]:
    w, h = frame.width, frame.height
    min_x, min_y = w, h
    max_x, max_y = -1, -1
    opaque_count = 0
    semi_transparent_count = 0
    sum_x = sum_y = sum_a = 0.0
    lum_sum = 0.0
    peak_lum = 0.0
    bleed_edges = 0
    total_boundary_pairs = 0
    border_clipped = False

    px = frame.pixels
    for y in range(h):
        row_off = y * w
        for x in range(w):
            idx = (row_off + x) * 4
            r, g, b, a = px[idx], px[idx + 1], px[idx + 2], px[idx + 3]
            lum = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0
            if a >= alpha_threshold:
                opaque_count += 1
                if a < 245:
                    semi_transparent_count += 1
                if x < min_x:
                    min_x = x
                if x > max_x:
                    max_x = x
                if y < min_y:
                    min_y = y
                if y > max_y:
                    max_y = y
                if x == 0 or y == 0 or x == w - 1 or y == h - 1:
                    border_clipped = True
                sum_x += x * a
                sum_y += y * a
                sum_a += a
                lum_sum += lum * (a / 255.0)
                if lum > peak_lum:
                    peak_lum = lum

            if a >= 128:
                for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                    if 0 <= nx < w and 0 <= ny < h:
                        nidx = (ny * w + nx) * 4
                        if px[nidx + 3] == 0:
                            total_boundary_pairs += 1
                            nr, ng, nb = px[nidx], px[nidx + 1], px[nidx + 2]
                            # Flag dark/contrasting RGB stored in transparent neighbor pixels
                            if max(abs(r - nr), abs(g - ng), abs(b - nb)) > 64:
                                bleed_edges += 1

    total_pixels = max(1, w * h)
    empty = opaque_count == 0
    return {
        "empty": empty,
        "border_clipped": border_clipped,
        "opaque_pixels": opaque_count,
        "opaque_coverage": round(opaque_count / total_pixels, 4),
        "translucent_coverage": round(semi_transparent_count / total_pixels, 4),
        "bbox": None if empty else [min_x, min_y, max_x, max_y],
        "centroid": None
        if empty or sum_a == 0
        else [round(sum_x / sum_a, 2), round(sum_y / sum_a, 2)],
        "foot_y": None if empty else max_y,
        "mean_luminance": round(lum_sum / total_pixels, 4),
        "peak_luminance": round(peak_lum, 4),
        "bleed_edge_ratio": round(
            bleed_edges / max(1, total_boundary_pairs), 4
        ),
        "boundary_pairs": total_boundary_pairs,
    }


def _frame_delta(a: RGBAImage, b: RGBAImage) -> float:
    n = len(a.pixels)
    if n == 0:
        return 0.0
    total = sum(abs(x - y) for x, y in zip(a.pixels, b.pixels))
    return total / (n * 255.0)


def analyze_sequence(
    frames: list[RGBAImage],
    metadata: dict[str, Any],
    *,
    loop: bool = False,
    mode: str = "animation",
    max_foot_drift_px: float | None = None,
    allow_border_touch: bool = False,
    bleed_threshold: float = 0.25,
) -> dict[str, Any]:
    frame_stats = [_analyze_frame(f) for f in frames]
    fw = int(metadata["frame_width"])
    fh = int(metadata["frame_height"])
    foot_tol = (
        max_foot_drift_px
        if max_foot_drift_px is not None
        else max(2.0, round(fh * 0.04, 2))
    )

    findings: list[dict[str, Any]] = []
    empty_indices = [i for i, s in enumerate(frame_stats) if s["empty"]]
    clipped_indices = [i for i, s in enumerate(frame_stats) if s["border_clipped"]]
    bleed_indices = [
        i
        for i, s in enumerate(frame_stats)
        if s["boundary_pairs"] >= 8 and s["bleed_edge_ratio"] > bleed_threshold
    ]

    if empty_indices and mode == "animation":
        findings.append(
            {
                "code": "EMPTY_FRAMES",
                "severity": "HIGH",
                "frames": empty_indices,
                "detail": f"Found {len(empty_indices)} completely transparent animation frame(s).",
                "fix": "Remove dead padding cells or adjust frame_count/sheet dimensions.",
            }
        )
    if clipped_indices and not allow_border_touch:
        findings.append(
            {
                "code": "BORDER_CLIPPING",
                "severity": "HIGH",
                "frames": clipped_indices,
                "detail": f"Opaque pixels touch cell borders on frame(s) {clipped_indices}.",
                "fix": "Increase cell padding (>=2px) or expand canvas so silhouettes/smears are not sliced.",
            }
        )
    if bleed_indices:
        findings.append(
            {
                "code": "ALPHA_BLEED_HALO",
                "severity": "MEDIUM",
                "frames": bleed_indices,
                "detail": (
                    f"Transparent edge neighbors hold contrasting RGB on frame(s) {bleed_indices} "
                    f"(threshold > {bleed_threshold})."
                ),
                "fix": "Extrude opaque edge RGB into adjacent alpha=0 pixels (alpha bleed) and add >=2px atlas padding.",
            }
        )

    foot_ys = [s["foot_y"] for s in frame_stats if s["foot_y"] is not None]
    centroids = [s["centroid"] for s in frame_stats if s["centroid"] is not None]
    foot_drift = float(max(foot_ys) - min(foot_ys)) if len(foot_ys) >= 2 else 0.0
    cx_drift = (
        round(max(c[0] for c in centroids) - min(c[0] for c in centroids), 2)
        if len(centroids) >= 2
        else 0.0
    )
    cy_drift = (
        round(max(c[1] for c in centroids) - min(c[1] for c in centroids), 2)
        if len(centroids) >= 2
        else 0.0
    )

    if mode == "animation" and len(foot_ys) >= 2 and foot_drift > foot_tol:
        findings.append(
            {
                "code": "PIVOT_FOOT_DRIFT",
                "severity": "HIGH",
                "detail": f"Foot baseline shifts by {foot_drift:.1f}px across frames (tolerance {foot_tol:.1f}px).",
                "fix": "Lock all frames to a shared ground-contact foot pivot instead of per-frame bbox centering.",
            }
        )

    step_deltas = [
        _frame_delta(frames[i], frames[i + 1]) for i in range(len(frames) - 1)
    ]
    wrap_delta = _frame_delta(frames[-1], frames[0]) if len(frames) >= 2 else 0.0
    median_step = statistics.median(step_deltas) if step_deltas else 0.0
    loop_ratio = round(wrap_delta / max(median_step, 1e-4), 3) if loop else None

    if loop and len(frames) >= 3:
        if median_step > 0.005 and wrap_delta < 0.001:
            findings.append(
                {
                    "code": "DUPLICATE_LOOP_WRAP_FRAME",
                    "severity": "MEDIUM",
                    "detail": "Last frame duplicates frame 0, creating a visible 2-frame stutter on loop wrap.",
                    "fix": "Drop the duplicated final frame so the cycle wraps cleanly from N-1 to 0.",
                }
            )
        elif median_step > 0.002 and loop_ratio is not None and loop_ratio > 2.2:
            findings.append(
                {
                    "code": "LOOP_SEAM_POP",
                    "severity": "HIGH",
                    "detail": (
                        f"Wrap delta {wrap_delta:.4f} is {loop_ratio:.2f}x the median inter-frame delta "
                        f"({median_step:.4f}), causing a visible loop pop."
                    ),
                    "fix": "Smooth pose and velocity transition from the last frame back into frame 0.",
                }
            )

    lum_deltas = [
        abs(frame_stats[i + 1]["mean_luminance"] - frame_stats[i]["mean_luminance"])
        for i in range(len(frame_stats) - 1)
    ]
    max_flash_delta = round(max(lum_deltas), 4) if lum_deltas else 0.0
    max_overdraw = round(
        max((s["translucent_coverage"] for s in frame_stats), default=0.0), 4
    )
    if max_flash_delta >= 0.25:
        findings.append(
            {
                "code": "FLASH_LUMINANCE_ADVISORY",
                "severity": "LOW",
                "detail": (
                    f"Adjacent frame global luminance swing reached {max_flash_delta:.2f} "
                    "(advisory XAG 118 review signal, not formal certification)."
                ),
                "fix": "Verify combined-overlap flash area/rate against XAG 118 and provide a no-flash variant.",
            }
        )

    severities = {f["severity"] for f in findings}
    if "CRITICAL" in severities or "HIGH" in severities:
        status = "FAIL"
    elif "MEDIUM" in severities:
        status = "WARN"
    else:
        status = "PASS"

    return {
        "schema_version": "sprite-anim-qc/v1",
        "status": status,
        "mode": mode,
        "loop": loop,
        "metadata": metadata,
        "telemetry": {
            "frame_width": fw,
            "frame_height": fh,
            "foot_drift_px": round(foot_drift, 2),
            "foot_drift_tolerance_px": foot_tol,
            "centroid_drift_px": [cx_drift, cy_drift],
            "median_step_delta": round(median_step, 5),
            "loop_wrap_delta": round(wrap_delta, 5),
            "loop_seam_ratio": loop_ratio,
            "max_flash_luminance_delta": max_flash_delta,
            "max_translucent_coverage": max_overdraw,
        },
        "findings": findings,
        "frames": frame_stats,
    }


def _draw_rect_outline(
    img: RGBAImage, x0: int, y0: int, x1: int, y1: int, rgba: tuple[int, int, int, int]
) -> None:
    for x in range(x0, x1 + 1):
        img.set_rgba(x, y0, *rgba)
        img.set_rgba(x, y1, *rgba)
    for y in range(y0, y1 + 1):
        img.set_rgba(x0, y, *rgba)
        img.set_rgba(x1, y, *rgba)


def _blend_pixel(img: RGBAImage, x: int, y: int, r: int, g: int, b: int, a: int) -> None:
    if a == 0 or not (0 <= x < img.width and 0 <= y < img.height):
        return
    br, bg, bb, ba = img.get_rgba(x, y)
    af = a / 255.0
    out_r = int(r * af + br * (1.0 - af))
    out_g = int(g * af + bg * (1.0 - af))
    out_b = int(b * af + bb * (1.0 - af))
    out_a = min(255, int(a + ba * (1.0 - af)))
    img.set_rgba(x, y, out_r, out_g, out_b, out_a)


def build_contact_sheet(
    frames: list[RGBAImage],
    report: dict[str, Any],
    *,
    include_onion_skin: bool = True,
) -> RGBAImage:
    fw = int(report["metadata"]["frame_width"])
    fh = int(report["metadata"]["frame_height"])
    total_cells = len(frames) + (1 if include_onion_skin else 0)
    cols = min(8, max(1, math.ceil(math.sqrt(total_cells))))
    rows = math.ceil(total_cells / cols)
    pad = 4
    cell_w = fw + pad * 2
    cell_h = fh + pad * 2
    out = RGBAImage(cols * cell_w, rows * cell_h, bytearray(cols * cell_w * rows * cell_h * 4))

    # Checkerboard neutral dark background so both bright & dark sprites read cleanly
    for y in range(out.height):
        for x in range(out.width):
            dark = ((x // 8) + (y // 8)) % 2 == 0
            v = 36 if dark else 48
            out.set_rgba(x, y, v, v, v, 255)

    for i, frame in enumerate(frames):
        ox = (i % cols) * cell_w + pad
        oy = (i // cols) * cell_h + pad
        for y in range(fh):
            for x in range(fw):
                _blend_pixel(out, ox + x, oy + y, *frame.get_rgba(x, y))
        stat = report["frames"][i]
        if stat["bbox"]:
            bx0, by0, bx1, by1 = stat["bbox"]
            box_color = (240, 64, 64, 255) if stat["border_clipped"] else (64, 220, 128, 255)
            _draw_rect_outline(out, ox + bx0, oy + by0, ox + bx1, oy + by1, box_color)
        if stat["foot_y"] is not None:
            fy = oy + int(stat["foot_y"])
            for x in range(ox, ox + fw):
                out.set_rgba(x, fy, 64, 210, 245, 255)
        _draw_rect_outline(out, ox - 1, oy - 1, ox + fw, oy + fh, (110, 110, 125, 255))

    if include_onion_skin and frames:
        idx = len(frames)
        ox = (idx % cols) * cell_w + pad
        oy = (idx // cols) * cell_h + pad
        alpha_scale = max(0.18, min(0.55, 1.5 / len(frames)))
        for frame in frames:
            for y in range(fh):
                for x in range(fw):
                    r, g, b, a = frame.get_rgba(x, y)
                    if a > 0:
                        _blend_pixel(out, ox + x, oy + y, r, g, b, int(a * alpha_scale))
        _draw_rect_outline(out, ox - 1, oy - 1, ox + fw, oy + fh, (250, 200, 60, 255))

    return out


def build_temporal_strip(frames: list[RGBAImage], report: dict[str, Any]) -> RGBAImage:
    """Build a horizontal 4-beat + grayscale-peak strip for temporal vision-review."""
    if not frames:
        raise ValueError("cannot build temporal strip from zero frames")
    fw = frames[0].width
    fh = frames[0].height
    stats = report["frames"]
    peak_idx = max(
        range(len(frames)),
        key=lambda i: stats[i]["opaque_coverage"] + stats[i]["peak_luminance"],
    )
    mid_idx = min(len(frames) - 1, max(0, len(frames) // 2))
    # Keep temporal keyframes strictly in ascending chronological order
    chosen = sorted([0, peak_idx, mid_idx, len(frames) - 1])
    pad = 4
    panels = len(chosen) + 1  # final panel = grayscale of peak frame
    out_w = panels * (fw + pad) + pad
    out_h = fh + pad * 2
    out = RGBAImage(out_w, out_h, bytearray(out_w * out_h * 4))
    for y in range(out_h):
        for x in range(out_w):
            out.set_rgba(x, y, 28, 28, 34, 255)

    for slot, frame_idx in enumerate(chosen):
        ox = pad + slot * (fw + pad)
        oy = pad
        frame = frames[frame_idx]
        for y in range(fh):
            for x in range(fw):
                _blend_pixel(out, ox + x, oy + y, *frame.get_rgba(x, y))
        _draw_rect_outline(out, ox - 1, oy - 1, ox + fw, oy + fh, (130, 140, 160, 255))

    # Grayscale readability panel of the peak frame
    ox = pad + len(chosen) * (fw + pad)
    oy = pad
    peak_frame = frames[peak_idx]
    for y in range(fh):
        for x in range(fw):
            r, g, b, a = peak_frame.get_rgba(x, y)
            if a > 0:
                gray = int(0.2126 * r + 0.7152 * g + 0.0722 * b)
                _blend_pixel(out, ox + x, oy + y, gray, gray, gray, a)
    _draw_rect_outline(out, ox - 1, oy - 1, ox + fw, oy + fh, (245, 205, 70, 255))
    return out


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Spritesheet PNG or directory of frame PNGs")
    parser.add_argument("--cols", type=int, help="Number of grid columns")
    parser.add_argument("--rows", type=int, help="Number of grid rows")
    parser.add_argument("--frame-width", type=int, help="Frame width in pixels")
    parser.add_argument("--frame-height", type=int, help="Frame height in pixels")
    parser.add_argument("--atlas", type=Path, help="Optional Aseprite/TexturePacker JSON atlas")
    parser.add_argument("--loop", action="store_true", help="Enable loop-seam continuity check")
    parser.add_argument("--mode", choices=["animation", "vfx"], default="animation")
    parser.add_argument("--max-foot-drift", type=float, default=None)
    parser.add_argument("--allow-border-touch", action="store_true")
    parser.add_argument("--contact-sheet", type=Path, help="Write annotated diagnostic contact sheet PNG")
    parser.add_argument("--temporal-strip", type=Path, help="Write ordered keyframe + grayscale strip PNG")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        frames, meta = load_frames(
            args.source,
            cols=args.cols,
            rows=args.rows,
            frame_width=args.frame_width,
            frame_height=args.frame_height,
            atlas_path=args.atlas,
        )
        report = analyze_sequence(
            frames,
            meta,
            loop=args.loop,
            mode=args.mode,
            max_foot_drift_px=args.max_foot_drift,
            allow_border_touch=args.allow_border_touch,
        )
        if args.contact_sheet:
            args.contact_sheet.parent.mkdir(parents=True, exist_ok=True)
            args.contact_sheet.write_bytes(encode_png(build_contact_sheet(frames, report)))
            report["contact_sheet"] = str(args.contact_sheet)
        if args.temporal_strip:
            args.temporal_strip.parent.mkdir(parents=True, exist_ok=True)
            args.temporal_strip.write_bytes(encode_png(build_temporal_strip(frames, report)))
            report["temporal_strip"] = str(args.temporal_strip)
    except (OSError, ValueError, KeyError, json.JSONDecodeError, struct.error, zlib.error) as error:
        print(json.dumps({"schema_version": "sprite-anim-qc/v1", "status": "ERROR", "error": str(error)}, indent=2))
        return 2

    print(json.dumps(report, indent=2))
    return 0 if report["status"] in ("PASS", "WARN") else 1


if __name__ == "__main__":
    raise SystemExit(main())
