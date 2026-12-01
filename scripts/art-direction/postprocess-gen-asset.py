#!/usr/bin/env python3
"""Deterministic game-ready post-processor and hygiene checker for generated raster assets.

Zero external dependencies for PNG inputs and outputs: reuses the stdlib PNG codec
(`decode_png`, `encode_png`, `RGBAImage`) from `scripts/art-direction/sprite-anim-qc.py`.
Optional Pillow (`PIL`) is used automatically when reading/writing WebP or JPEG
(or when `--emit-webp` is requested).

Subcommands:
- `process`: turn a raw generated image into a game-ready sprite, icon, UI frame,
  banner, background, or splash asset (background cutout, fringe decontamination,
  RGB edge-bleed, tight trim + safe margin + pivot framing, resize/POT, 0-alpha
  flattening for opaque presets, and machine-readable JSON receipt).
- `check`: read-only hygiene audit of an existing raster asset against a preset.

Exit codes: 0 PASS, 1 check/budget/foreground FAIL, 2 CLI/input/codec error (no traceback).
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import io
import json
import math
import re
import struct
import sys
import zlib
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any


SCHEMA_VERSION = "postprocess-gen-asset/v1"
MAX_INPUT_BYTES = 50 * 1024 * 1024
ALPHA_VISIBLE_THRESHOLD = 16
DEFAULT_BG_TOLERANCE = 32.0
DEFAULT_FEATHER = 14.0
DEFAULT_BLEED_PX = 4
DEFAULT_QUALITY = 90
HEX_COLOR_RE = re.compile(r"^#?([0-9a-fA-F]{6})$")
SIZE_RE = re.compile(r"^(\d+)x(\d+)$")

TRANSPARENT_PRESETS = frozenset({"sprite", "icon", "ui-frame"})
OPAQUE_PRESETS = frozenset({"banner", "background", "splash"})
ALL_PRESETS = TRANSPARENT_PRESETS | OPAQUE_PRESETS

PRESET_DEFAULTS: dict[str, dict[str, Any]] = {
    "sprite": {
        "bg": "auto",
        "bleed_px": DEFAULT_BLEED_PX,
        "trim": True,
        "pad_ratio": 0.06,
        "pivot": "bottom-center",
        "fit": "contain",
        "opaque": False,
    },
    "icon": {
        "bg": "auto",
        "bleed_px": DEFAULT_BLEED_PX,
        "trim": True,
        "pad_ratio": 0.06,
        "pivot": "center",
        "fit": "contain",
        "opaque": False,
    },
    "ui-frame": {
        "bg": "auto",
        "bleed_px": DEFAULT_BLEED_PX,
        "trim": True,
        "pad_ratio": 0.02,
        "pivot": "center",
        "fit": "contain",
        "opaque": False,
    },
    "banner": {
        "bg": "none",
        "bleed_px": 0,
        "trim": False,
        "pad_ratio": 0.0,
        "pivot": "center",
        "fit": "cover",
        "opaque": True,
    },
    "background": {
        "bg": "none",
        "bleed_px": 0,
        "trim": False,
        "pad_ratio": 0.0,
        "pivot": "center",
        "fit": "cover",
        "opaque": True,
    },
    "splash": {
        "bg": "none",
        "bleed_px": 0,
        "trim": False,
        "pad_ratio": 0.0,
        "pivot": "center",
        "fit": "cover",
        "opaque": True,
    },
}


class PostprocessError(ValueError):
    """Raised on invalid CLI arguments, malformed inputs, or missing optional codecs."""


class _StrictArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> Any:
        raise PostprocessError(message)


@dataclass(frozen=True)
class _ProcessConfig:
    preset: str
    bg_mode: str
    bleed_px: int
    trim: bool
    pad_ratio: float
    pad_px: int | None
    pivot: str
    fit: str
    opaque_preset: bool
    tolerance: float
    feather: float
    target_size: tuple[int, int] | None
    max_dim: int | None
    pot: bool
    bg_rgb_override: tuple[int, int, int] | None
    flatten_bg: tuple[int, int, int]
    in_path: Path
    out_path: Path
    out_fmt: str
    quality: int
    emit_webp: bool
    max_kb: int | None
    json_out: str | None


def _load_png_codec() -> Any:
    codec_path = Path(__file__).resolve().parent / "sprite-anim-qc.py"
    existing = sys.modules.get("sprite_anim_qc")
    if existing is not None and getattr(existing, "__file__", None):
        if Path(existing.__file__).resolve() == codec_path:
            return existing
    spec = importlib.util.spec_from_file_location("sprite_anim_qc", codec_path)
    if spec is None or spec.loader is None:
        raise PostprocessError(f"cannot load PNG codec module from {codec_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


_CODEC = _load_png_codec()
RGBAImage = _CODEC.RGBAImage
decode_png = _CODEC.decode_png
encode_png = _CODEC.encode_png
PNG_SIG = _CODEC.PNG_SIG
MAX_PNG_DIM = int(_CODEC.MAX_PNG_DIM)
MAX_PNG_PIXELS = int(_CODEC.MAX_PNG_PIXELS)


def _try_import_pil() -> Any | None:
    try:
        from PIL import Image  # type: ignore[import-not-found]

        return Image
    except ImportError:
        return None


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _validate_canvas_dims(w: int, h: int, label: str = "output canvas") -> None:
    if w <= 0 or h <= 0 or w > MAX_PNG_DIM or h > MAX_PNG_DIM:
        raise PostprocessError(
            f"{label} dimensions {w}x{h} outside allowed range 1..{MAX_PNG_DIM}"
        )
    if w * h > MAX_PNG_PIXELS:
        raise PostprocessError(
            f"{label} dimensions {w}x{h} ({w * h} pixels) exceed max pixel cap ({MAX_PNG_PIXELS})"
        )


def _validate_finite_range(
    name: str, value: float, min_val: float, max_val: float | None = None
) -> None:
    if not math.isfinite(value) or value < min_val:
        raise PostprocessError(f"{name} must be a finite number >= {min_val}")
    if max_val is not None and value > max_val:
        raise PostprocessError(f"{name} must be between {min_val} and {max_val}")


def _validate_int_range(
    name: str, value: int, min_val: int, max_val: int | None = None
) -> None:
    if value < min_val:
        raise PostprocessError(f"{name} must be >= {min_val}")
    if max_val is not None and value > max_val:
        raise PostprocessError(f"{name} must be between {min_val} and {max_val}")


def _parse_hex_color(value: str) -> tuple[int, int, int]:
    match = HEX_COLOR_RE.match(value.strip())
    if not match:
        raise PostprocessError(
            f"invalid hex color {value!r}; expected #RRGGBB (e.g. #FFFFFF)"
        )
    raw = match.group(1)
    return (int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16))


def _parse_size(value: str) -> tuple[int, int]:
    match = SIZE_RE.match(value.strip().lower())
    if not match:
        raise PostprocessError(
            f"invalid --size {value!r}; expected WxH (e.g. 512x512 or 1024x500)"
        )
    w, h = int(match.group(1)), int(match.group(2))
    _validate_canvas_dims(w, h, "--size")
    return (w, h)


def _next_pot(value: int) -> int:
    if value <= 1:
        return 1
    p = 1
    while p < value:
        p <<= 1
    return p


def _clamp_u8(val: float) -> int:
    if val <= 0.0:
        return 0
    if val >= 255.0:
        return 255
    return int(round(val))


def _decode_via_pillow(path: Path, raw: bytes) -> RGBAImage:
    pil_image = _try_import_pil()
    if pil_image is None:
        raise PostprocessError(
            f"input {path} is not a PNG and Pillow (PIL) is not installed; "
            "pass a PNG input or install Pillow to decode JPEG/WebP"
        )
    try:
        pil_image.MAX_IMAGE_PIXELS = MAX_PNG_PIXELS
        with pil_image.open(io.BytesIO(raw)) as loaded:
            w, h = loaded.size
            _validate_canvas_dims(w, h, "image")
            rgba = loaded.convert("RGBA")
            return RGBAImage(w, h, bytearray(rgba.tobytes()))
    except PostprocessError:
        raise
    except Exception as exc:
        raise PostprocessError(f"failed to decode image {path}: {exc}") from exc


def load_image(path: Path) -> tuple[RGBAImage, bytes]:
    if not path.is_file():
        raise PostprocessError(f"input file not found: {path}")
    try:
        file_size = path.stat().st_size
    except OSError as exc:
        raise PostprocessError(f"cannot stat input file {path}: {exc}") from exc
    if file_size == 0:
        raise PostprocessError(f"input file is empty: {path}")
    if file_size > MAX_INPUT_BYTES:
        raise PostprocessError(
            f"input file exceeds {MAX_INPUT_BYTES} byte safety cap: {path}"
        )

    raw = path.read_bytes()
    if len(raw) == 0:
        raise PostprocessError(f"input file is empty: {path}")
    if len(raw) > MAX_INPUT_BYTES:
        raise PostprocessError(
            f"input file exceeds {MAX_INPUT_BYTES} byte safety cap: {path}"
        )
    if raw.startswith(PNG_SIG):
        try:
            img = decode_png(path)
        except Exception as exc:
            raise PostprocessError(f"failed to decode PNG {path}: {exc}") from exc
        return img, raw
    return _decode_via_pillow(path, raw), raw


def _infer_format(out_path: Path, explicit_fmt: str | None) -> str:
    if explicit_fmt:
        fmt = explicit_fmt.lower()
    else:
        ext = out_path.suffix.lower().lstrip(".")
        if ext in ("jpg", "jpeg"):
            fmt = "jpeg"
        elif ext == "webp":
            fmt = "webp"
        else:
            fmt = "png"
    if fmt == "jpg":
        fmt = "jpeg"
    if fmt not in ("png", "webp", "jpeg"):
        raise PostprocessError(f"unsupported output format: {fmt!r}")
    return fmt


def _png_chunk(kind: bytes, payload: bytes) -> bytes:
    crc = zlib.crc32(kind + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", crc)


def _encode_rgb_png(img: RGBAImage) -> bytes:
    """Encode an opaque 24-bit RGB PNG (color_type=2, no alpha channel)."""
    ihdr = struct.pack(">IIBBBBB", img.width, img.height, 8, 2, 0, 0, 0)
    rows = bytearray()
    px = img.pixels
    w = img.width
    for y in range(img.height):
        rows.append(0)
        row_off = y * w * 4
        for x in range(w):
            idx = row_off + x * 4
            rows.append(px[idx])
            rows.append(px[idx + 1])
            rows.append(px[idx + 2])
    idat = zlib.compress(bytes(rows), level=6)
    return (
        PNG_SIG
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


def encode_image(
    img: RGBAImage,
    fmt: str,
    *,
    quality: int = DEFAULT_QUALITY,
    opaque: bool = False,
) -> bytes:
    """Encode an RGBAImage into bytes in memory without touching disk."""
    if fmt == "png":
        return _encode_rgb_png(img) if opaque else encode_png(img)

    pil_image = _try_import_pil()
    if pil_image is None:
        raise PostprocessError(
            f"output format {fmt!r} requires Pillow (PIL), which is not installed; "
            "use PNG output or install Pillow"
        )
    pil_img = pil_image.frombytes("RGBA", (img.width, img.height), bytes(img.pixels))
    buf = io.BytesIO()
    if fmt == "jpeg":
        pil_img.convert("RGB").save(buf, format="JPEG", quality=quality, optimize=True)
    elif fmt == "webp":
        target = pil_img.convert("RGB") if opaque else pil_img
        target.save(buf, format="WEBP", quality=quality, method=6)
    else:
        raise PostprocessError(f"unsupported output format: {fmt!r}")
    return buf.getvalue()


def save_image(
    img: RGBAImage,
    out_path: Path,
    fmt: str,
    *,
    quality: int = DEFAULT_QUALITY,
    opaque: bool = False,
) -> bytes:
    encoded = encode_image(img, fmt, quality=quality, opaque=opaque)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(encoded)
    return encoded


# --------------------------------------------------------------- pixel analysis


def _border_coords(w: int, h: int) -> list[tuple[int, int]]:
    coords: list[tuple[int, int]] = []
    for x in range(w):
        coords.append((x, 0))
        if h > 1:
            coords.append((x, h - 1))
    for y in range(1, h - 1):
        coords.append((0, y))
        if w > 1:
            coords.append((w - 1, y))
    return coords


def _neighbors8(x: int, y: int, w: int, h: int) -> list[int]:
    y0 = max(0, y - 1)
    y1 = min(h, y + 2)
    x0 = max(0, x - 1)
    x1 = min(w, x + 2)
    center = y * w + x
    result: list[int] = []
    for ny in range(y0, y1):
        row = ny * w
        for nx in range(x0, x1):
            np = row + nx
            if np != center:
                result.append(np)
    return result


def border_transparent_ratio(img: RGBAImage) -> float:
    coords = _border_coords(img.width, img.height)
    if not coords:
        return 0.0
    px = img.pixels
    w = img.width
    transparent = 0
    for x, y in coords:
        if px[(y * w + x) * 4 + 3] < ALPHA_VISIBLE_THRESHOLD:
            transparent += 1
    return transparent / len(coords)


def estimate_border_rgb(img: RGBAImage) -> tuple[int, int, int]:
    coords = _border_coords(img.width, img.height)
    px = img.pixels
    w = img.width
    rs: list[int] = []
    gs: list[int] = []
    bs: list[int] = []
    for x, y in coords:
        idx = (y * w + x) * 4
        if px[idx + 3] >= ALPHA_VISIBLE_THRESHOLD:
            rs.append(px[idx])
            gs.append(px[idx + 1])
            bs.append(px[idx + 2])
    if not rs:
        return (255, 255, 255)
    rs.sort()
    gs.sort()
    bs.sort()
    mid = len(rs) // 2
    return (rs[mid], gs[mid], bs[mid])


def opaque_bbox(
    img: RGBAImage, alpha_threshold: int = ALPHA_VISIBLE_THRESHOLD
) -> tuple[int, int, int, int] | None:
    """Return inclusive-exclusive (x0, y0, x1, y1) bbox of pixels with alpha >= threshold."""
    w, h = img.width, img.height
    px = img.pixels
    min_x, min_y = w, h
    max_x, max_y = -1, -1
    for y in range(h):
        row_off = y * w * 4
        for x in range(w):
            if px[row_off + x * 4 + 3] >= alpha_threshold:
                if x < min_x:
                    min_x = x
                if x > max_x:
                    max_x = x
                if y < min_y:
                    min_y = y
                if y > max_y:
                    max_y = y
    if max_x < min_x:
        return None
    return (min_x, min_y, max_x + 1, max_y + 1)


def count_alpha_stats(img: RGBAImage) -> dict[str, Any]:
    total = img.width * img.height
    px = img.pixels
    opaque_full = 0
    visible = 0
    zero_alpha = 0
    semi = 0
    for i in range(3, len(px), 4):
        a = px[i]
        if a == 255:
            opaque_full += 1
            visible += 1
        elif a == 0:
            zero_alpha += 1
        else:
            semi += 1
            if a >= ALPHA_VISIBLE_THRESHOLD:
                visible += 1
    return {
        "total_pixels": total,
        "fully_opaque_pixels": opaque_full,
        "visible_pixels": visible,
        "semi_transparent_pixels": semi,
        "zero_alpha_pixels": zero_alpha,
        "opaque_coverage_pct": round((visible / total) * 100.0, 2) if total else 0.0,
        "zero_alpha_opaque": (opaque_full == total),
    }


def detect_halo_risk(img: RGBAImage) -> dict[str, Any]:
    """Detect zero-alpha pixels adjacent to opaque pixels that hold unbled black/white RGB."""
    w, h = img.width, img.height
    px = img.pixels
    adjacent_zero = 0
    high_contrast_unbled = 0
    for y in range(h):
        for x in range(w):
            idx = (y * w + x) * 4
            if px[idx + 3] != 0:
                continue
            fg_r = fg_g = fg_b = fg_n = 0
            for np in _neighbors8(x, y, w, h):
                nidx = np * 4
                if px[nidx + 3] >= ALPHA_VISIBLE_THRESHOLD:
                    fg_r += px[nidx]
                    fg_g += px[nidx + 1]
                    fg_b += px[nidx + 2]
                    fg_n += 1
            if fg_n == 0:
                continue
            adjacent_zero += 1
            dr = px[idx] - (fg_r / fg_n)
            dg = px[idx + 1] - (fg_g / fg_n)
            db = px[idx + 2] - (fg_b / fg_n)
            if (dr * dr + dg * dg + db * db) > (60.0 * 60.0):
                high_contrast_unbled += 1
    ratio = (high_contrast_unbled / adjacent_zero) if adjacent_zero else 0.0
    return {
        "adjacent_zero_alpha_pixels": adjacent_zero,
        "unbled_fringe_pixels": high_contrast_unbled,
        "unbled_fringe_ratio": round(ratio, 4),
    }


# --------------------------------------------------------------- pixel transforms


def _try_mark_bg_pixel(
    out: bytearray,
    bg_mask: bytearray,
    p: int,
    bg_rgb: tuple[int, int, int],
    tol_sq: float,
) -> tuple[bool, bool]:
    """Check pixel p for background membership; returns (marked_bg, counted_removed)."""
    if bg_mask[p]:
        return False, False
    idx = p * 4
    if out[idx + 3] < ALPHA_VISIBLE_THRESHOLD:
        bg_mask[p] = 1
        out[idx + 3] = 0
        return True, False
    dr = out[idx] - bg_rgb[0]
    dg = out[idx + 1] - bg_rgb[1]
    db = out[idx + 2] - bg_rgb[2]
    if (dr * dr + dg * dg + db * db) <= tol_sq:
        bg_mask[p] = 1
        out[idx + 3] = 0
        return True, True
    return False, False


def _chroma_key_pixels(
    out: bytearray,
    total_pixels: int,
    bg_rgb: tuple[int, int, int],
    tol_sq: float,
    bg_mask: bytearray,
) -> int:
    bg_r, bg_g, bg_b = bg_rgb
    removed = 0
    for p in range(total_pixels):
        idx = p * 4
        if out[idx + 3] == 0:
            bg_mask[p] = 1
            continue
        dr = out[idx] - bg_r
        dg = out[idx + 1] - bg_g
        db = out[idx + 2] - bg_b
        if (dr * dr + dg * dg + db * db) <= tol_sq:
            bg_mask[p] = 1
            out[idx + 3] = 0
            removed += 1
    return removed


def _flood_fill_border(
    out: bytearray,
    w: int,
    h: int,
    bg_rgb: tuple[int, int, int],
    tol_sq: float,
    bg_mask: bytearray,
) -> int:
    """4-neighbor BFS background flood-fill seeded from image border pixels."""
    queue: deque[int] = deque()
    removed = 0
    for x, y in _border_coords(w, h):
        p = y * w + x
        marked, inc = _try_mark_bg_pixel(out, bg_mask, p, bg_rgb, tol_sq)
        if marked:
            queue.append(p)
            if inc:
                removed += 1

    while queue:
        p = queue.popleft()
        x = p % w
        y = p // w
        neighbors: list[int] = []
        if x > 0:
            neighbors.append(p - 1)
        if x + 1 < w:
            neighbors.append(p + 1)
        if y > 0:
            neighbors.append(p - w)
        if y + 1 < h:
            neighbors.append(p + w)
        for np in neighbors:
            marked, inc = _try_mark_bg_pixel(out, bg_mask, np, bg_rgb, tol_sq)
            if marked:
                queue.append(np)
                if inc:
                    removed += 1
    return removed


def _touches_bg4(bg_mask: bytearray, p: int, w: int, h: int) -> bool:
    x = p % w
    y = p // w
    return (
        (x > 0 and bool(bg_mask[p - 1]))
        or (x + 1 < w and bool(bg_mask[p + 1]))
        or (y > 0 and bool(bg_mask[p - w]))
        or (y + 1 < h and bool(bg_mask[p + w]))
    )


def _feather_silhouette(
    out: bytearray,
    bg_mask: bytearray,
    w: int,
    h: int,
    bg_rgb: tuple[int, int, int],
    tolerance: float,
    feather: float,
    tol_sq: float,
) -> None:
    """Apply soft alpha ramp and color decontamination on 1-px silhouette frontier."""
    bg_r, bg_g, bg_b = bg_rgb
    max_dist = tolerance + feather
    max_dist_sq = max_dist * max_dist
    for p in range(w * h):
        if bg_mask[p] or not _touches_bg4(bg_mask, p, w, h):
            continue
        idx = p * 4
        orig_a = out[idx + 3]
        if orig_a == 0:
            continue
        dr = out[idx] - bg_r
        dg = out[idx + 1] - bg_g
        db = out[idx + 2] - bg_b
        d_sq = dr * dr + dg * dg + db * db
        if tol_sq < d_sq < max_dist_sq:
            dist = math.sqrt(d_sq)
            ratio = max(0.05, min(1.0, (dist - tolerance) / feather))
            new_a = _clamp_u8(orig_a * ratio)
            out[idx + 3] = new_a
            if new_a > 0:
                inv = 1.0 - ratio
                out[idx] = _clamp_u8((out[idx] - inv * bg_r) / ratio)
                out[idx + 1] = _clamp_u8((out[idx + 1] - inv * bg_g) / ratio)
                out[idx + 2] = _clamp_u8((out[idx + 2] - inv * bg_b) / ratio)


def remove_background(
    img: RGBAImage,
    *,
    mode: str,
    tolerance: float,
    feather: float,
    bg_rgb_override: tuple[int, int, int] | None,
) -> tuple[RGBAImage, float, tuple[int, int, int] | None]:
    """Remove exterior (corner flood-fill) or global (chroma) solid background."""
    if mode == "none":
        return RGBAImage(img.width, img.height, bytearray(img.pixels)), 0.0, None
    if mode == "auto" and border_transparent_ratio(img) >= 0.02:
        return RGBAImage(img.width, img.height, bytearray(img.pixels)), 0.0, None

    w, h = img.width, img.height
    out = bytearray(img.pixels)
    bg_rgb = (
        bg_rgb_override if bg_rgb_override is not None else estimate_border_rgb(img)
    )
    tol_sq = tolerance * tolerance
    bg_mask = bytearray(w * h)

    if mode == "chroma":
        removed = _chroma_key_pixels(out, w * h, bg_rgb, tol_sq, bg_mask)
    else:
        removed = _flood_fill_border(out, w, h, bg_rgb, tol_sq, bg_mask)

    if feather > 0.0 and removed > 0:
        _feather_silhouette(out, bg_mask, w, h, bg_rgb, tolerance, feather, tol_sq)

    pct = round((removed / (w * h)) * 100.0, 2) if (w * h) else 0.0
    return RGBAImage(w, h, out), pct, bg_rgb


def _seed_bleed_frontier(valid: bytearray, w: int, h: int) -> set[int]:
    frontier: set[int] = set()
    for y in range(h):
        row = y * w
        for x in range(w):
            p = row + x
            if valid[p]:
                continue
            if any(valid[np] for np in _neighbors8(x, y, w, h)):
                frontier.add(p)
    return frontier


def _bleed_iteration(
    out: bytearray,
    valid: bytearray,
    frontier: set[int],
    w: int,
    h: int,
) -> set[int]:
    updates: list[tuple[int, int, int, int]] = []
    next_frontier: set[int] = set()
    for p in frontier:
        sr = sg = sb = cnt = 0
        for np in _neighbors8(p % w, p // w, w, h):
            if valid[np]:
                nidx = np * 4
                sr += out[nidx]
                sg += out[nidx + 1]
                sb += out[nidx + 2]
                cnt += 1
            else:
                next_frontier.add(np)
        if cnt > 0:
            updates.append((p, sr // cnt, sg // cnt, sb // cnt))
    for p, r, g, b in updates:
        idx = p * 4
        out[idx] = r
        out[idx + 1] = g
        out[idx + 2] = b
        out[idx + 3] = 0
        valid[p] = 1
    return {p for p in next_frontier if not valid[p]}


def rgb_edge_bleed(img: RGBAImage, bleed_px: int) -> RGBAImage:
    """Dilate foreground RGB outward into zero-alpha pixels to eliminate bilinear fringes."""
    if bleed_px <= 0:
        return RGBAImage(img.width, img.height, bytearray(img.pixels))

    w, h = img.width, img.height
    out = bytearray(img.pixels)
    valid = bytearray(w * h)
    for p in range(w * h):
        if out[p * 4 + 3] > 0:
            valid[p] = 1

    frontier = _seed_bleed_frontier(valid, w, h)
    for _ in range(bleed_px):
        if not frontier:
            break
        frontier = _bleed_iteration(out, valid, frontier, w, h)

    return RGBAImage(w, h, out)


def flatten_opaque(img: RGBAImage, bg_rgb: tuple[int, int, int]) -> RGBAImage:
    """Alpha-composite RGBA over a solid RGB background and set every alpha to 255."""
    br, bg, bb = bg_rgb
    out = bytearray(img.pixels)
    for i in range(0, len(out), 4):
        a = out[i + 3]
        if a == 255:
            continue
        if a == 0:
            out[i] = br
            out[i + 1] = bg
            out[i + 2] = bb
            out[i + 3] = 255
        else:
            af = a / 255.0
            inv = 1.0 - af
            out[i] = _clamp_u8(out[i] * af + br * inv)
            out[i + 1] = _clamp_u8(out[i + 1] * af + bg * inv)
            out[i + 2] = _clamp_u8(out[i + 2] * af + bb * inv)
            out[i + 3] = 255
    return RGBAImage(img.width, img.height, out)


def _build_axis_taps(src_len: int, dst_len: int) -> list[list[tuple[int, float]]]:
    """Build normalized 1D resampling taps (box-area when scale >= 1.5, else linear)."""
    scale = src_len / dst_len
    taps: list[list[tuple[int, float]]] = []
    if scale >= 1.5:
        for t in range(dst_len):
            s0 = t * scale
            s1 = (t + 1) * scale
            i0 = max(0, int(math.floor(s0)))
            i1 = min(src_len - 1, int(math.ceil(s1)) - 1)
            row: list[tuple[int, float]] = []
            wsum = 0.0
            for s in range(i0, i1 + 1):
                wt = min(s1, s + 1.0) - max(s0, float(s))
                if wt > 0.0:
                    row.append((s, wt))
                    wsum += wt
            if wsum > 0.0:
                taps.append([(s, wt / wsum) for s, wt in row])
            else:
                taps.append([(min(src_len - 1, i0), 1.0)])
        return taps

    for t in range(dst_len):
        f = (t + 0.5) * scale - 0.5
        i0 = max(0, min(src_len - 1, int(math.floor(f))))
        i1 = min(src_len - 1, i0 + 1)
        d = max(0.0, min(1.0, f - i0))
        if i0 == i1 or d == 0.0:
            taps.append([(i0, 1.0)])
        elif d == 1.0:
            taps.append([(i1, 1.0)])
        else:
            taps.append([(i0, 1.0 - d), (i1, d)])
    return taps


def _resample_horizontal(img: RGBAImage, target_w: int) -> RGBAImage:
    sw, sh = img.width, img.height
    src = img.pixels
    out = bytearray(target_w * sh * 4)
    x_taps = _build_axis_taps(sw, target_w)
    for y in range(sh):
        src_row = y * sw * 4
        dst_row = y * target_w * 4
        for tx, row_taps in enumerate(x_taps):
            pr = pg = pb = pa = 0.0
            for sx, wt in row_taps:
                idx = src_row + sx * 4
                a = src[idx + 3] / 255.0
                aw = a * wt
                pr += src[idx] * aw
                pg += src[idx + 1] * aw
                pb += src[idx + 2] * aw
                pa += aw
            oidx = dst_row + tx * 4
            if pa > 1e-6:
                out[oidx] = _clamp_u8(pr / pa)
                out[oidx + 1] = _clamp_u8(pg / pa)
                out[oidx + 2] = _clamp_u8(pb / pa)
                out[oidx + 3] = _clamp_u8(pa * 255.0)
            else:
                out[oidx : oidx + 4] = b"\x00\x00\x00\x00"
    return RGBAImage(target_w, sh, out)


def _resample_vertical(img: RGBAImage, target_h: int) -> RGBAImage:
    sw, sh = img.width, img.height
    src = img.pixels
    out = bytearray(sw * target_h * 4)
    y_taps = _build_axis_taps(sh, target_h)
    row_stride = sw * 4
    for ty, col_taps in enumerate(y_taps):
        dst_row = ty * row_stride
        for x in range(sw):
            x_off = x * 4
            pr = pg = pb = pa = 0.0
            for sy, wt in col_taps:
                idx = sy * row_stride + x_off
                a = src[idx + 3] / 255.0
                aw = a * wt
                pr += src[idx] * aw
                pg += src[idx + 1] * aw
                pb += src[idx + 2] * aw
                pa += aw
            oidx = dst_row + x_off
            if pa > 1e-6:
                out[oidx] = _clamp_u8(pr / pa)
                out[oidx + 1] = _clamp_u8(pg / pa)
                out[oidx + 2] = _clamp_u8(pb / pa)
                out[oidx + 3] = _clamp_u8(pa * 255.0)
            else:
                out[oidx : oidx + 4] = b"\x00\x00\x00\x00"
    return RGBAImage(sw, target_h, out)


def resize_rgba(img: RGBAImage, target_w: int, target_h: int) -> RGBAImage:
    """Premultiplied-alpha high-quality resize (Pillow LANCZOS if present, else separable 1D box/linear)."""
    _validate_canvas_dims(target_w, target_h, "target resize")
    if target_w == img.width and target_h == img.height:
        return RGBAImage(img.width, img.height, bytearray(img.pixels))

    pil_image = _try_import_pil()
    if pil_image is not None:
        pil_img = pil_image.frombytes(
            "RGBA", (img.width, img.height), bytes(img.pixels)
        )
        resized = pil_img.resize((target_w, target_h), pil_image.Resampling.LANCZOS)
        return RGBAImage(target_w, target_h, bytearray(resized.tobytes()))

    # Separable two-pass resampling ordered to minimize intermediate pixel area.
    cur = img
    if target_w * img.height <= img.width * target_h:
        if target_w != cur.width:
            cur = _resample_horizontal(cur, target_w)
        if target_h != cur.height:
            cur = _resample_vertical(cur, target_h)
    else:
        if target_h != cur.height:
            cur = _resample_vertical(cur, target_h)
        if target_w != cur.width:
            cur = _resample_horizontal(cur, target_w)
    return cur


def paste_onto_canvas(
    subject: RGBAImage,
    canvas_w: int,
    canvas_h: int,
    offset_x: int,
    offset_y: int,
) -> RGBAImage:
    _validate_canvas_dims(canvas_w, canvas_h, "output canvas")
    out = bytearray(canvas_w * canvas_h * 4)
    for sy in range(subject.height):
        dy = offset_y + sy
        if dy < 0 or dy >= canvas_h:
            continue
        for sx in range(subject.width):
            dx = offset_x + sx
            if dx < 0 or dx >= canvas_w:
                continue
            sidx = (sy * subject.width + sx) * 4
            didx = (dy * canvas_w + dx) * 4
            out[didx : didx + 4] = subject.pixels[sidx : sidx + 4]
    return RGBAImage(canvas_w, canvas_h, out)


def _frame_to_target_size(
    subject: RGBAImage,
    target_size: tuple[int, int],
    *,
    pad_ratio: float,
    pad_px: int | None,
    pivot: str,
    fit: str,
) -> RGBAImage:
    tw, th = target_size
    _validate_canvas_dims(tw, th, "target size")

    if fit == "cover":
        sw, sh = subject.width, subject.height
        if sw * th > tw * sh:
            crop_h = sh
            crop_w = max(1, min(sw, int(round(sh * (tw / th)))))
        elif sw * th < tw * sh:
            crop_w = sw
            crop_h = max(1, min(sh, int(round(sw * (th / tw)))))
        else:
            crop_w, crop_h = sw, sh
        if crop_w != sw or crop_h != sh:
            cx = (sw - crop_w) // 2
            cy = (sh - crop_h) // 2
            subject = subject.crop(cx, cy, crop_w, crop_h)
        return resize_rgba(subject, tw, th)

    if fit == "stretch":
        return resize_rgba(subject, tw, th)

    # contain inside target canvas with safe padding
    px_pad = (
        pad_px
        if pad_px is not None
        else int(round(min(tw, th) * max(0.0, min(0.4, pad_ratio))))
    )
    if 2 * px_pad >= min(tw, th):
        raise PostprocessError(
            f"padding ({px_pad}px per side) leaves no room inside --size {tw}x{th}"
        )
    inner_w = tw - 2 * px_pad
    inner_h = th - 2 * px_pad
    scale = min(inner_w / subject.width, inner_h / subject.height)
    rw = max(1, min(inner_w, int(round(subject.width * scale))))
    rh = max(1, min(inner_h, int(round(subject.height * scale))))
    scaled = resize_rgba(subject, rw, rh)
    ox = (tw - rw) // 2
    oy = (th - px_pad - rh) if pivot == "bottom-center" else ((th - rh) // 2)
    return paste_onto_canvas(scaled, tw, th, ox, oy)


def _frame_unbounded(
    subject: RGBAImage,
    *,
    pad_ratio: float,
    pad_px: int | None,
    pivot: str,
    max_dim: int | None,
    pot: bool,
) -> RGBAImage:
    px_pad = (
        pad_px
        if pad_px is not None
        else int(
            round(max(subject.width, subject.height) * max(0.0, min(0.4, pad_ratio)))
        )
    )
    cw = subject.width + 2 * px_pad
    ch = subject.height + 2 * px_pad

    if max_dim is not None and max(cw, ch) > max_dim:
        scale = max_dim / max(cw, ch)
        new_cw = max(1, int(round(cw * scale)))
        new_ch = max(1, int(round(ch * scale)))
        new_pad = max(0, int(round(px_pad * scale)))
        if 2 * new_pad >= min(new_cw, new_ch):
            new_pad = max(0, (min(new_cw, new_ch) - 1) // 2)
        inner_w = max(1, new_cw - 2 * new_pad)
        inner_h = max(1, new_ch - 2 * new_pad)
        sub_scale = min(inner_w / subject.width, inner_h / subject.height)
        rw = max(1, min(inner_w, int(round(subject.width * sub_scale))))
        rh = max(1, min(inner_h, int(round(subject.height * sub_scale))))
        subject = resize_rgba(subject, rw, rh)
        cw, ch, px_pad = new_cw, new_ch, new_pad

    if pot:
        cw = _next_pot(cw)
        ch = _next_pot(ch)
        if max_dim is not None and max(cw, ch) > max_dim:
            raise PostprocessError(
                f"--pot canvas {cw}x{ch} exceeds --max-dim {max_dim}"
            )

    _validate_canvas_dims(cw, ch, "output canvas")
    if cw == subject.width and ch == subject.height:
        return subject

    ox = (cw - subject.width) // 2
    oy = (
        (ch - px_pad - subject.height)
        if pivot == "bottom-center"
        else ((ch - subject.height) // 2)
    )
    return paste_onto_canvas(subject, cw, ch, ox, oy)


def frame_and_resize(
    img: RGBAImage,
    *,
    trim: bool,
    pad_ratio: float,
    pad_px: int | None,
    pivot: str,
    target_size: tuple[int, int] | None,
    max_dim: int | None,
    pot: bool,
    fit: str,
) -> tuple[RGBAImage, bool]:
    """Trim, apply safe padding & pivot alignment, and fit into target canvas.

    Returns (result_image, has_foreground).
    """
    if target_size is not None and pot:
        raise PostprocessError("--size cannot be combined with --pot")
    if target_size is not None and max_dim is not None:
        raise PostprocessError("--size cannot be combined with --max-dim")

    subject = img
    if trim:
        bbox = opaque_bbox(img)
        if bbox is None:
            return img, False
        x0, y0, x1, y1 = bbox
        subject = img.crop(x0, y0, x1 - x0, y1 - y0)

    if target_size is not None:
        return (
            _frame_to_target_size(
                subject,
                target_size,
                pad_ratio=pad_ratio,
                pad_px=pad_px,
                pivot=pivot,
                fit=fit,
            ),
            True,
        )
    return (
        _frame_unbounded(
            subject,
            pad_ratio=pad_ratio,
            pad_px=pad_px,
            pivot=pivot,
            max_dim=max_dim,
            pot=pot,
        ),
        True,
    )


# --------------------------------------------------------------- commands


def _resolve_process_config(args: argparse.Namespace) -> _ProcessConfig:
    defaults = PRESET_DEFAULTS[args.preset]
    bg_mode = args.bg if args.bg is not None else defaults["bg"]
    bleed_px = args.bleed_px if args.bleed_px is not None else defaults["bleed_px"]
    trim = defaults["trim"] if args.trim is None else args.trim
    pad_ratio = args.pad_ratio if args.pad_ratio is not None else defaults["pad_ratio"]
    pivot = args.pivot if args.pivot is not None else defaults["pivot"]
    fit = args.fit if args.fit is not None else defaults["fit"]

    _validate_finite_range("--tolerance", args.tolerance, 0.0)
    _validate_finite_range("--feather", args.feather, 0.0)
    _validate_finite_range("--pad-ratio", pad_ratio, 0.0, 0.4)
    _validate_int_range("--bleed-px", bleed_px, 0, 32)
    _validate_int_range("--quality", args.quality, 1, 100)
    if args.pad_px is not None:
        _validate_int_range("--pad-px", args.pad_px, 0)
    if args.max_dim is not None:
        _validate_int_range("--max-dim", args.max_dim, 1, MAX_PNG_DIM)
    if args.max_kb is not None:
        _validate_int_range("--max-kb", args.max_kb, 0)
    if args.size is not None and args.pot:
        raise PostprocessError("--size cannot be combined with --pot")
    if args.size is not None and args.max_dim is not None:
        raise PostprocessError("--size cannot be combined with --max-dim")

    out_path = Path(args.output)
    return _ProcessConfig(
        preset=args.preset,
        bg_mode=bg_mode,
        bleed_px=bleed_px,
        trim=trim,
        pad_ratio=pad_ratio,
        pad_px=args.pad_px,
        pivot=pivot,
        fit=fit,
        opaque_preset=bool(defaults["opaque"]),
        tolerance=args.tolerance,
        feather=args.feather,
        target_size=_parse_size(args.size) if args.size else None,
        max_dim=args.max_dim,
        pot=bool(args.pot),
        bg_rgb_override=_parse_hex_color(args.bg_color) if args.bg_color else None,
        flatten_bg=_parse_hex_color(args.flatten_bg),
        in_path=Path(args.input),
        out_path=out_path,
        out_fmt=_infer_format(out_path, args.format),
        quality=args.quality,
        emit_webp=bool(args.emit_webp),
        max_kb=args.max_kb,
        json_out=args.json_out,
    )


def _run_image_pipeline(
    img: RGBAImage, cfg: _ProcessConfig
) -> tuple[RGBAImage, bool, float, tuple[int, int, int] | None]:
    if cfg.opaque_preset:
        working = flatten_opaque(img, cfg.flatten_bg)
        working, has_fg = frame_and_resize(
            working,
            trim=False,
            pad_ratio=0.0,
            pad_px=0,
            pivot=cfg.pivot,
            target_size=cfg.target_size,
            max_dim=cfg.max_dim,
            pot=cfg.pot,
            fit=cfg.fit,
        )
        # Re-flatten after resize to guarantee strict 0-alpha (A=255 everywhere)
        return flatten_opaque(working, cfg.flatten_bg), has_fg, 0.0, None

    working, removed_pct, detected_bg = remove_background(
        img,
        mode=cfg.bg_mode,
        tolerance=cfg.tolerance,
        feather=cfg.feather,
        bg_rgb_override=cfg.bg_rgb_override,
    )
    working, has_fg = frame_and_resize(
        working,
        trim=cfg.trim,
        pad_ratio=cfg.pad_ratio,
        pad_px=cfg.pad_px,
        pivot=cfg.pivot,
        target_size=cfg.target_size,
        max_dim=cfg.max_dim,
        pot=cfg.pot,
        fit=cfg.fit,
    )
    if not has_fg or opaque_bbox(working) is None:
        return working, False, removed_pct, detected_bg
    if cfg.bleed_px > 0:
        working = rgb_edge_bleed(working, cfg.bleed_px)
    return working, True, removed_pct, detected_bg


def _build_empty_foreground_report(
    cfg: _ProcessConfig,
    in_sha: str,
    in_dims: list[int],
    removed_pct: float,
    detected_bg: tuple[int, int, int] | None,
) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "command": "process",
        "preset": cfg.preset,
        "status": "FAIL",
        "input_path": str(cfg.in_path),
        "output_path": str(cfg.out_path),
        "input_sha256": in_sha,
        "input_dimensions": in_dims,
        "alpha_removed_pct": removed_pct,
        "detected_bg_rgb": list(detected_bg) if detected_bg else None,
        "findings": ["EMPTY_FOREGROUND"],
        "warnings": [
            "Background removal or framing left zero visible foreground pixels; "
            "lower --tolerance or specify --bg-color / --bg none."
        ],
    }


def _encode_and_commit_outputs(
    working: RGBAImage, cfg: _ProcessConfig, findings: list[str]
) -> tuple[bytes, str | None, int | None]:
    """Encode all requested outputs in memory, verify budgets, then write atomically."""
    out_bytes = encode_image(
        working, cfg.out_fmt, quality=cfg.quality, opaque=cfg.opaque_preset
    )
    webp_path: Path | None = None
    webp_encoded: bytes | None = None
    if cfg.emit_webp and cfg.out_fmt != "webp":
        webp_path = cfg.out_path.with_suffix(".webp")
        webp_encoded = encode_image(
            working, "webp", quality=cfg.quality, opaque=cfg.opaque_preset
        )

    if cfg.max_kb is not None and len(out_bytes) > cfg.max_kb * 1024:
        findings.append(
            f"OVERSIZED_FILE_BYTES: {len(out_bytes)} bytes exceeds --max-kb {cfg.max_kb}"
        )

    if findings:
        return out_bytes, None, None

    cfg.out_path.parent.mkdir(parents=True, exist_ok=True)
    cfg.out_path.write_bytes(out_bytes)
    if webp_path is not None and webp_encoded is not None:
        webp_path.write_bytes(webp_encoded)
        return out_bytes, str(webp_path), len(webp_encoded)
    return out_bytes, None, None


def _is_border_clear(
    working: RGBAImage, bbox: tuple[int, int, int, int] | None, opaque_preset: bool
) -> bool:
    if opaque_preset:
        return True
    if bbox is None:
        return False
    return (
        bbox[0] > 0
        and bbox[1] > 0
        and bbox[2] < working.width
        and bbox[3] < working.height
    )


def cmd_process(args: argparse.Namespace) -> int:
    cfg = _resolve_process_config(args)
    img, raw_in = load_image(cfg.in_path)
    in_dims = [img.width, img.height]
    in_sha = _sha256_bytes(raw_in)

    working, has_fg, removed_pct, detected_bg = _run_image_pipeline(img, cfg)
    if not has_fg:
        report = _build_empty_foreground_report(
            cfg, in_sha, in_dims, removed_pct, detected_bg
        )
        _emit_report(report, cfg.json_out)
        return 1

    findings: list[str] = []
    warnings: list[str] = []
    out_bytes, webp_path_str, webp_bytes = _encode_and_commit_outputs(
        working, cfg, findings
    )

    stats = count_alpha_stats(working)
    bbox = opaque_bbox(working)
    border_clear = _is_border_clear(working, bbox, cfg.opaque_preset)
    if not cfg.opaque_preset and not border_clear:
        warnings.append(
            "Foreground touches image edge (may clip in sprite atlases); increase --pad-ratio or --pad-px."
        )

    status = "FAIL" if findings else "PASS"
    report = {
        "schema_version": SCHEMA_VERSION,
        "command": "process",
        "preset": cfg.preset,
        "status": status,
        "input_path": str(cfg.in_path),
        "output_path": str(cfg.out_path),
        "output_format": cfg.out_fmt,
        "input_sha256": in_sha,
        "output_sha256": _sha256_bytes(out_bytes),
        "input_dimensions": in_dims,
        "output_dimensions": [working.width, working.height],
        "file_bytes": len(out_bytes),
        "webp_output_path": webp_path_str,
        "webp_file_bytes": webp_bytes,
        "bg_mode": "flatten-opaque" if cfg.opaque_preset else cfg.bg_mode,
        "detected_bg_rgb": list(detected_bg) if detected_bg else None,
        "alpha_removed_pct": removed_pct,
        "edge_bleed_px": 0 if cfg.opaque_preset else cfg.bleed_px,
        "pivot": cfg.pivot,
        "opaque_bbox": list(bbox) if bbox else None,
        "opaque_coverage_pct": stats["opaque_coverage_pct"],
        "zero_alpha_opaque": stats["zero_alpha_opaque"],
        "transparent_border_ok": border_clear,
        "findings": findings,
        "warnings": warnings,
    }
    _emit_report(report, cfg.json_out)
    return 0 if status == "PASS" else 1


def _validate_check_args(args: argparse.Namespace) -> tuple[int, int] | None:
    expected_size = _parse_size(args.size) if args.size else None
    if args.max_dim is not None:
        _validate_int_range("--max-dim", args.max_dim, 1, MAX_PNG_DIM)
    if args.max_kb is not None:
        _validate_int_range("--max-kb", args.max_kb, 0)
    return expected_size


def _audit_preset_pixels(
    img: RGBAImage,
    opaque_preset: bool,
    stats: dict[str, Any],
    bbox: tuple[int, int, int, int] | None,
    border_ratio: float,
    findings: list[str],
    warnings: list[str],
) -> None:
    if opaque_preset:
        if not stats["zero_alpha_opaque"]:
            non_opaque = img.width * img.height - stats["fully_opaque_pixels"]
            findings.append(
                f"ALPHA_PRESENT_ON_OPAQUE_PRESET: {non_opaque} non-opaque pixels"
            )
        return

    if bbox is None:
        findings.append("EMPTY_FOREGROUND")
        return

    if border_ratio < 0.02:
        findings.append(
            "OPAQUE_BACKGROUND_DETECTED: image border has <2% transparent pixels (raw generator output not cut out)"
        )
    elif bbox[0] == 0 or bbox[1] == 0 or bbox[2] == img.width or bbox[3] == img.height:
        warnings.append("BORDER_CLIPPING: visible foreground touches outer image edge")
    halo = detect_halo_risk(img)
    if halo["adjacent_zero_alpha_pixels"] > 0 and halo["unbled_fringe_ratio"] > 0.25:
        findings.append(
            f"ZERO_ALPHA_HALO_RISK: {halo['unbled_fringe_pixels']}/{halo['adjacent_zero_alpha_pixels']} "
            f"border zero-alpha pixels ({halo['unbled_fringe_ratio'] * 100:.1f}%) have unbled fringe RGB"
        )


def _audit_check_constraints(
    img: RGBAImage,
    raw_len: int,
    expected_size: tuple[int, int] | None,
    max_dim: int | None,
    pot: bool,
    max_kb: int | None,
    findings: list[str],
) -> None:
    if expected_size is not None:
        exp_w, exp_h = expected_size
        if img.width != exp_w or img.height != exp_h:
            findings.append(
                f"DIMENSION_MISMATCH: got {img.width}x{img.height}, expected {exp_w}x{exp_h}"
            )
    if max_dim is not None and max(img.width, img.height) > max_dim:
        findings.append(
            f"EXCEEDS_MAX_DIM: {img.width}x{img.height} exceeds --max-dim {max_dim}"
        )
    if pot:
        is_pot = (img.width & (img.width - 1) == 0) and (
            img.height & (img.height - 1) == 0
        )
        if not is_pot:
            findings.append(
                f"NON_POT_DIMENSIONS: {img.width}x{img.height} is not power-of-two"
            )
    if max_kb is not None and raw_len > max_kb * 1024:
        findings.append(
            f"OVERSIZED_FILE_BYTES: {raw_len} bytes exceeds --max-kb {max_kb}"
        )


def cmd_check(args: argparse.Namespace) -> int:
    expected_size = _validate_check_args(args)
    preset = args.preset
    opaque_preset = preset in OPAQUE_PRESETS
    in_path = Path(args.input)
    img, raw = load_image(in_path)
    stats = count_alpha_stats(img)
    bbox = opaque_bbox(img)
    border_ratio = border_transparent_ratio(img)

    findings: list[str] = []
    warnings: list[str] = []
    _audit_preset_pixels(
        img, opaque_preset, stats, bbox, border_ratio, findings, warnings
    )
    _audit_check_constraints(
        img, len(raw), expected_size, args.max_dim, args.pot, args.max_kb, findings
    )

    status = "FAIL" if findings else "PASS"
    report = {
        "schema_version": SCHEMA_VERSION,
        "command": "check",
        "preset": preset,
        "status": status,
        "input_path": str(in_path),
        "input_sha256": _sha256_bytes(raw),
        "dimensions": [img.width, img.height],
        "file_bytes": len(raw),
        "border_transparent_ratio": round(border_ratio, 4),
        "opaque_bbox": list(bbox) if bbox else None,
        "opaque_coverage_pct": stats["opaque_coverage_pct"],
        "zero_alpha_opaque": stats["zero_alpha_opaque"],
        "findings": findings,
        "warnings": warnings,
    }
    _emit_report(report, args.json_out)
    return 0 if status == "PASS" else 1


def _emit_report(report: dict[str, Any], json_out: str | None) -> None:
    payload = json.dumps(report, indent=2, sort_keys=False)
    print(payload)
    if json_out:
        out = Path(json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(payload + "\n", encoding="utf-8")


def build_parser() -> _StrictArgumentParser:
    parser = _StrictArgumentParser(
        prog="postprocess-gen-asset.py",
        description="Game-ready post-processor and hygiene checker for AI-generated raster assets.",
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_proc = sub.add_parser(
        "process", help="Post-process a raw generated asset into game-ready output."
    )
    p_proc.add_argument(
        "input",
        help="Path to raw generated image (PNG, or JPEG/WebP when Pillow is installed).",
    )
    p_proc.add_argument(
        "-o",
        "--output",
        required=True,
        help="Output file path (.png, .webp, or .jpg/.jpeg).",
    )
    p_proc.add_argument(
        "--preset",
        choices=sorted(ALL_PRESETS),
        default="sprite",
        help="Asset preset: sprite|icon|ui-frame (transparent) or banner|background|splash (0-alpha opaque).",
    )
    p_proc.add_argument(
        "--bg",
        choices=("auto", "corner", "chroma", "none"),
        default=None,
        help="Background cutout mode for transparent presets (default: auto).",
    )
    p_proc.add_argument(
        "--bg-color",
        default=None,
        help="Explicit background color hex (#RRGGBB) to key out.",
    )
    p_proc.add_argument(
        "--tolerance",
        type=float,
        default=DEFAULT_BG_TOLERANCE,
        help=f"Euclidean RGB background distance tolerance (default: {DEFAULT_BG_TOLERANCE}).",
    )
    p_proc.add_argument(
        "--feather",
        type=float,
        default=DEFAULT_FEATHER,
        help=f"Soft silhouette edge feather ramp width in RGB distance (default: {DEFAULT_FEATHER}).",
    )
    p_proc.add_argument(
        "--bleed-px",
        type=int,
        default=None,
        help=f"RGB edge-bleed dilation radius into zero-alpha pixels (default: {DEFAULT_BLEED_PX} for transparent presets, 0 for opaque).",
    )
    p_proc.add_argument(
        "--trim",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Trim transparent margin to tight subject bbox before padding/framing.",
    )
    p_proc.add_argument(
        "--pad-ratio",
        type=float,
        default=None,
        help="Safe margin ratio around trimmed subject (0.0..0.4).",
    )
    p_proc.add_argument(
        "--pad-px", type=int, default=None, help="Explicit safe margin in pixels."
    )
    p_proc.add_argument(
        "--pivot",
        choices=("center", "bottom-center"),
        default=None,
        help="Subject placement pivot inside canvas (default: bottom-center for sprite, center otherwise).",
    )
    p_proc.add_argument(
        "--size",
        default=None,
        help="Exact output canvas dimensions WxH (e.g. 512x512, 1024x500).",
    )
    p_proc.add_argument(
        "--max-dim",
        type=int,
        default=None,
        help="Maximum width/height bound (aspect-preserving).",
    )
    p_proc.add_argument(
        "--pot",
        action="store_true",
        help="Pad output dimensions up to next power-of-two.",
    )
    p_proc.add_argument(
        "--fit",
        choices=("contain", "cover", "stretch"),
        default=None,
        help="Resize fit mode when --size is set (default: contain for transparent, cover for opaque).",
    )
    p_proc.add_argument(
        "--flatten-bg",
        default="#000000",
        help="Background hex color for opaque preset flattening (default: #000000).",
    )
    p_proc.add_argument(
        "--format",
        choices=("png", "webp", "jpeg", "jpg"),
        default=None,
        help="Explicit output format override.",
    )
    p_proc.add_argument(
        "--quality",
        type=int,
        default=DEFAULT_QUALITY,
        help=f"Lossy quality 1..100 for WebP/JPEG (default: {DEFAULT_QUALITY}).",
    )
    p_proc.add_argument(
        "--emit-webp",
        action="store_true",
        help="Also emit a sibling .webp file alongside PNG output (requires Pillow).",
    )
    p_proc.add_argument(
        "--max-kb",
        type=int,
        default=None,
        help="Fail (exit 1) if output file exceeds this size in KiB.",
    )
    p_proc.add_argument(
        "--json-out",
        default=None,
        help="Write JSON receipt to this file path in addition to stdout.",
    )

    p_chk = sub.add_parser(
        "check", help="Run read-only game-readiness hygiene checks on an image."
    )
    p_chk.add_argument("input", help="Path to image to inspect.")
    p_chk.add_argument(
        "--preset",
        choices=sorted(ALL_PRESETS),
        default="sprite",
        help="Asset preset rules to audit against.",
    )
    p_chk.add_argument("--size", default=None, help="Required exact WxH dimensions.")
    p_chk.add_argument(
        "--max-dim", type=int, default=None, help="Maximum allowed width or height."
    )
    p_chk.add_argument(
        "--pot", action="store_true", help="Require power-of-two dimensions."
    )
    p_chk.add_argument(
        "--max-kb", type=int, default=None, help="Maximum allowed file size in KiB."
    )
    p_chk.add_argument(
        "--json-out",
        default=None,
        help="Write JSON report to this file path in addition to stdout.",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
        if args.subcommand == "process":
            return cmd_process(args)
        if args.subcommand == "check":
            return cmd_check(args)
        raise PostprocessError(f"unknown subcommand: {args.subcommand}")
    except PostprocessError as exc:
        print(
            json.dumps(
                {
                    "schema_version": SCHEMA_VERSION,
                    "status": "ERROR",
                    "error": str(exc),
                },
                indent=2,
            ),
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
