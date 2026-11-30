#!/usr/bin/env python3
"""Deterministic value, squint, and scale-read checker for game art captures.

Zero external dependencies: reuses the stdlib PNG codec (`decode_png`,
`encode_png`, `RGBAImage`) from `scripts/art-direction/sprite-anim-qc.py`.

Outputs:
- Grayscale PNG (`--grayscale-out`): ITU-R BT.709 luminance (`0.2126*R +
  0.7152*G + 0.0722*B`), NOT channel average, for `grayscale-capture` evidence.
- Squint PNG (`--squint-out`): area downscale + separable Gaussian blur +
  bilinear rescale back to the original capture dimensions for massing reads.
- Silhouette PNG (`--silhouette --target-height <px> --silhouette-out <path>`):
  solid black (0, 0, 0) silhouette on an opaque white (255, 255, 255) canvas
  cropped to the subject's tight bounding box and scaled aspect-preserving to
  exact `--target-height` pixels for `scale-read` evidence.
- JSON report on stdout (and optional `--report-out`): value-group histogram
  (3 or 5 bands), optional per-region surrounding-ring luminance contrast, and
  overall PASS/FAIL verdict.

CLI threshold flags carry documented starting values, NOT universal aesthetic
defaults; adjust them to match the project's approved Style DNA and inspect
rendered evidence visually.

Exit codes: 0 PASS, 1 findings FAIL, 2 input/usage error (no traceback).
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import statistics
import struct
import sys
import zlib
from pathlib import Path
from typing import Any


SCHEMA_VERSION = "read-check/v1"
ALPHA_THRESHOLD = 16
MAX_REGIONS_BYTES = 10 * 1024 * 1024
DEFAULT_RING_PX = 12
DEFAULT_MIN_CONTRAST = 0.15
DEFAULT_BANDS = 5
DEFAULT_BG_TOLERANCE = 12.0

SILHOUETTE_CANVAS_DESC = (
    "solid black (0, 0, 0) silhouette on opaque white (255, 255, 255) canvas"
)
THRESHOLDS_NOTE = (
    "CLI starting thresholds for deterministic contrast checks, not universal "
    "aesthetic defaults; tune per project Style DNA and inspect rendered images."
)
LUMINANCE_FORMULA = "ITU-R BT.709 (0.2126*R + 0.7152*G + 0.0722*B)"

BAND_LABELS: dict[int, tuple[str, ...]] = {
    3: ("dark", "midtone", "light"),
    5: ("deep-dark", "dark-mid", "midtone", "light-mid", "highlight"),
}


class ReadCheckError(ValueError):
    """Raised on invalid CLI arguments, malformed inputs, or unusable images."""


class _StrictArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that converts CLI usage errors into ReadCheckError."""

    def error(self, message: str) -> Any:
        raise ReadCheckError(message)


def _load_png_codec() -> Any:
    codec_path = Path(__file__).resolve().parent / "sprite-anim-qc.py"
    existing = sys.modules.get("sprite_anim_qc")
    if existing is not None and getattr(existing, "__file__", None):
        if Path(existing.__file__).resolve() == codec_path:
            return existing
    spec = importlib.util.spec_from_file_location("sprite_anim_qc", codec_path)
    if spec is None or spec.loader is None:
        raise ReadCheckError(f"cannot load PNG codec module from {codec_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


_CODEC = _load_png_codec()
RGBAImage = _CODEC.RGBAImage
decode_png = _CODEC.decode_png
encode_png = _CODEC.encode_png
MAX_PNG_DIM = int(_CODEC.MAX_PNG_DIM)
MAX_PNG_PIXELS = int(_CODEC.MAX_PNG_PIXELS)


# --------------------------------------------------------------- luminance ops


def bt709_luma_255(r: int, g: int, b: int) -> float:
    """ITU-R BT.709 luminance on [0.0, 255.0]."""
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def pixel_luminance(r: int, g: int, b: int, a: int = 255) -> float:
    """ITU-R BT.709 luminance on [0.0, 1.0], alpha-weighted for transparent px."""
    lum = bt709_luma_255(r, g, b) / 255.0
    if a < 255:
        lum *= a / 255.0
    return lum


def build_grayscale_image(img: Any) -> Any:
    """Convert RGBAImage to BT.709 luminance grayscale, preserving alpha."""
    w, h = img.width, img.height
    src = img.pixels
    out = bytearray(w * h * 4)
    for off in range(0, len(src), 4):
        gray = max(
            0, min(255, round(bt709_luma_255(src[off], src[off + 1], src[off + 2])))
        )
        out[off] = gray
        out[off + 1] = gray
        out[off + 2] = gray
        out[off + 3] = src[off + 3]
    return RGBAImage(w, h, out)


def compute_value_histogram(
    img: Any, bands: int = DEFAULT_BANDS
) -> list[dict[str, Any]]:
    """Compute a 3-band or 5-band BT.709 luminance histogram over all pixels."""
    if bands not in BAND_LABELS:
        raise ReadCheckError(f"--bands must be 3 or 5, got {bands}")
    counts = [0] * bands
    src = img.pixels
    total = img.width * img.height
    for off in range(0, len(src), 4):
        lum = pixel_luminance(src[off], src[off + 1], src[off + 2], src[off + 3])
        idx = min(bands - 1, int(lum * bands))
        counts[idx] += 1

    labels = BAND_LABELS[bands]
    histogram: list[dict[str, Any]] = []
    for i in range(bands):
        lo = round(i / bands, 4)
        hi = round((i + 1) / bands, 4)
        histogram.append(
            {
                "band": i,
                "label": labels[i],
                "min_luminance": lo,
                "max_luminance": hi,
                "count": counts[i],
                "ratio": round(counts[i] / total, 6) if total > 0 else 0.0,
            }
        )
    return histogram


# --------------------------------------------------------------- squint image


def _downscale_area(img: Any, dst_w: int, dst_h: int) -> Any:
    src_w, src_h = img.width, img.height
    src = img.pixels
    out = bytearray(dst_w * dst_h * 4)
    for dy in range(dst_h):
        sy0 = (dy * src_h) // dst_h
        sy1 = min(src_h, max(sy0 + 1, ((dy + 1) * src_h) // dst_h))
        for dx in range(dst_w):
            sx0 = (dx * src_w) // dst_w
            sx1 = min(src_w, max(sx0 + 1, ((dx + 1) * src_w) // dst_w))
            sr = sg = sb = sa = 0
            count = 0
            for sy in range(sy0, sy1):
                row_off = sy * src_w
                for sx in range(sx0, sx1):
                    off = (row_off + sx) * 4
                    sr += src[off]
                    sg += src[off + 1]
                    sb += src[off + 2]
                    sa += src[off + 3]
                    count += 1
            doff = (dy * dst_w + dx) * 4
            out[doff] = round(sr / count)
            out[doff + 1] = round(sg / count)
            out[doff + 2] = round(sb / count)
            out[doff + 3] = round(sa / count)
    return RGBAImage(dst_w, dst_h, out)


def _blur_separable_3x3(img: Any, passes: int = 2) -> Any:
    w, h = img.width, img.height
    cur = bytearray(img.pixels)
    for _ in range(passes):
        tmp = bytearray(w * h * 4)
        for y in range(h):
            row_off = y * w
            for x in range(w):
                xl = x - 1 if x > 0 else 0
                xr = x + 1 if x + 1 < w else w - 1
                ol = (row_off + xl) * 4
                oc = (row_off + x) * 4
                or_ = (row_off + xr) * 4
                for c in range(4):
                    tmp[oc + c] = (
                        cur[ol + c] + (cur[oc + c] << 1) + cur[or_ + c] + 2
                    ) >> 2
        nxt = bytearray(w * h * 4)
        for y in range(h):
            yu = y - 1 if y > 0 else 0
            yd = y + 1 if y + 1 < h else h - 1
            ru = yu * w
            rc = y * w
            rd = yd * w
            for x in range(w):
                ou = (ru + x) * 4
                oc = (rc + x) * 4
                od = (rd + x) * 4
                for c in range(4):
                    nxt[oc + c] = (
                        tmp[ou + c] + (tmp[oc + c] << 1) + tmp[od + c] + 2
                    ) >> 2
        cur = nxt
    return RGBAImage(w, h, cur)


def _upscale_bilinear(img: Any, dst_w: int, dst_h: int) -> Any:
    src_w, src_h = img.width, img.height
    src = img.pixels
    out = bytearray(dst_w * dst_h * 4)

    x_map: list[tuple[int, int, float, float]] = []
    for dx in range(dst_w):
        sx = (dx + 0.5) * src_w / dst_w - 0.5
        if sx <= 0.0:
            x_map.append((0, 0, 1.0, 0.0))
        elif sx >= src_w - 1:
            x_map.append((src_w - 1, src_w - 1, 1.0, 0.0))
        else:
            x0 = int(sx)
            fx = sx - x0
            x_map.append((x0, x0 + 1, 1.0 - fx, fx))

    for dy in range(dst_h):
        sy = (dy + 0.5) * src_h / dst_h - 0.5
        if sy <= 0.0:
            y0, y1, wy0, wy1 = 0, 0, 1.0, 0.0
        elif sy >= src_h - 1:
            y0, y1, wy0, wy1 = src_h - 1, src_h - 1, 1.0, 0.0
        else:
            y0 = int(sy)
            fy = sy - y0
            y1, wy0, wy1 = y0 + 1, 1.0 - fy, fy

        row0 = y0 * src_w
        row1 = y1 * src_w
        drow = dy * dst_w
        for dx, (x0, x1, wx0, wx1) in enumerate(x_map):
            o00 = (row0 + x0) * 4
            o10 = (row0 + x1) * 4
            o01 = (row1 + x0) * 4
            o11 = (row1 + x1) * 4
            doff = (drow + dx) * 4
            w00 = wx0 * wy0
            w10 = wx1 * wy0
            w01 = wx0 * wy1
            w11 = wx1 * wy1
            for c in range(4):
                val = (
                    src[o00 + c] * w00
                    + src[o10 + c] * w10
                    + src[o01 + c] * w01
                    + src[o11 + c] * w11
                )
                out[doff + c] = max(0, min(255, round(val)))
    return RGBAImage(dst_w, dst_h, out)


def build_squint_image(img: Any) -> Any:
    """Create a squint read image: area downscale -> blur -> bilinear rescale."""
    w, h = img.width, img.height
    factor = max(4.0, max(w, h) / 160.0)
    down_w = max(1, round(w / factor))
    down_h = max(1, round(h / factor))
    small = _downscale_area(img, down_w, down_h)
    blurred = _blur_separable_3x3(small, passes=2)
    return _upscale_bilinear(blurred, w, h)


# --------------------------------------------------------------- silhouette


def extract_foreground_mask(
    img: Any, *, bg_tolerance: float = DEFAULT_BG_TOLERANCE
) -> tuple[bytearray, str]:
    """Extract binary foreground mask via alpha or corner-keyed fallback."""
    w, h = img.width, img.height
    src = img.pixels
    total = w * h
    mask = bytearray(total)

    has_transparency = False
    for off in range(3, len(src), 4):
        if src[off] < ALPHA_THRESHOLD:
            has_transparency = True
            break

    if has_transparency:
        for i in range(total):
            if src[i * 4 + 3] >= ALPHA_THRESHOLD:
                mask[i] = 1
        return mask, "alpha"

    corners = (
        img.get_rgba(0, 0),
        img.get_rgba(w - 1, 0),
        img.get_rgba(0, h - 1),
        img.get_rgba(w - 1, h - 1),
    )
    bg_r = statistics.median(c[0] for c in corners)
    bg_g = statistics.median(c[1] for c in corners)
    bg_b = statistics.median(c[2] for c in corners)
    tol_sq = bg_tolerance * bg_tolerance

    for i in range(total):
        off = i * 4
        dr = src[off] - bg_r
        dg = src[off + 1] - bg_g
        db = src[off + 2] - bg_b
        if dr * dr + dg * dg + db * db > tol_sq:
            mask[i] = 1
    return mask, "corner-keyed"


def build_silhouette_image(
    img: Any,
    target_height: int,
    *,
    bg_tolerance: float = DEFAULT_BG_TOLERANCE,
) -> tuple[Any, dict[str, Any]]:
    """Render tight-cropped black silhouette on white canvas at exact target_height."""
    if (
        not isinstance(target_height, int)
        or isinstance(target_height, bool)
        or target_height <= 0
    ):
        raise ReadCheckError("--target-height must be a positive integer")
    if target_height > MAX_PNG_DIM:
        raise ReadCheckError(
            f"--target-height {target_height} exceeds maximum supported PNG dimension ({MAX_PNG_DIM})"
        )

    w, h = img.width, img.height
    mask, method = extract_foreground_mask(img, bg_tolerance=bg_tolerance)

    min_x, min_y = w, h
    max_x, max_y = -1, -1
    for y in range(h):
        row_off = y * w
        for x in range(w):
            if mask[row_off + x]:
                if x < min_x:
                    min_x = x
                if x > max_x:
                    max_x = x
                if y < min_y:
                    min_y = y
                if y > max_y:
                    max_y = y

    if max_x < min_x or max_y < min_y:
        raise ReadCheckError(
            f"no foreground subject pixels detected for silhouette (method={method})"
        )

    bw = max_x - min_x + 1
    bh = max_y - min_y + 1
    out_h = target_height
    out_w = max(1, round(bw * (out_h / bh)))
    if out_w > MAX_PNG_DIM or out_w * out_h > MAX_PNG_PIXELS:
        raise ReadCheckError(
            f"scaled silhouette dimensions {out_w}x{out_h} exceed safe PNG limits"
        )

    # Compute area coverage per output pixel when downscaling, nearest when upscaling.
    out_mask = bytearray(out_w * out_h)
    has_any = False
    for dy in range(out_h):
        sy_start = (dy * bh) / out_h
        sy_end = ((dy + 1) * bh) / out_h
        iy0 = min(bh - 1, int(math.floor(sy_start)))
        iy1 = min(bh, max(iy0 + 1, int(math.ceil(sy_end))))
        for dx in range(out_w):
            sx_start = (dx * bw) / out_w
            sx_end = ((dx + 1) * bw) / out_w
            ix0 = min(bw - 1, int(math.floor(sx_start)))
            ix1 = min(bw, max(ix0 + 1, int(math.ceil(sx_end))))
            fg = 0
            total = (iy1 - iy0) * (ix1 - ix0)
            for sy in range(iy0, iy1):
                row_off = (min_y + sy) * w + min_x
                for sx in range(ix0, ix1):
                    if mask[row_off + sx]:
                        fg += 1
            if fg * 2 >= total:
                out_mask[dy * out_w + dx] = 1
                has_any = True

    if not has_any:
        # Sparse sub-pixel subject fallback so a non-empty subject stays visible.
        for dy in range(out_h):
            sy = min_y + min(bh - 1, (dy * bh) // out_h)
            for dx in range(out_w):
                sx = min_x + min(bw - 1, (dx * bw) // out_w)
                if mask[sy * w + sx]:
                    out_mask[dy * out_w + dx] = 1

    pixels = bytearray(out_w * out_h * 4)
    for i, is_fg in enumerate(out_mask):
        off = i * 4
        if is_fg:
            pixels[off] = 0
            pixels[off + 1] = 0
            pixels[off + 2] = 0
            pixels[off + 3] = 255
        else:
            pixels[off] = 255
            pixels[off + 1] = 255
            pixels[off + 2] = 255
            pixels[off + 3] = 255

    return RGBAImage(out_w, out_h, pixels), {
        "silhouette_width": out_w,
        "silhouette_height": out_h,
        "silhouette_method": method,
        "silhouette_canvas": SILHOUETTE_CANVAS_DESC,
        "source_bbox": [min_x, min_y, max_x, max_y],
    }


# ------------------------------------------------------------ regions & ring


def _reject_non_finite(token: str) -> Any:
    raise ReadCheckError(f"regions JSON contains non-finite value: {token}")


def _require_int(entry: dict[str, Any], key: str, idx: int) -> int:
    if key not in entry:
        raise ReadCheckError(f"region[{idx}] missing required integer field '{key}'")
    value = entry[key]
    if not isinstance(value, int) or isinstance(value, bool):
        raise ReadCheckError(
            f"region[{idx}].{key} must be an integer, got {type(value).__name__}"
        )
    return value


def load_and_validate_regions(
    path: Path, img_width: int, img_height: int
) -> list[dict[str, Any]]:
    """Load and strictly validate gameplay-critical region boxes."""
    if not path.exists():
        raise ReadCheckError(f"regions file not found: {path}")
    if not path.is_file():
        raise ReadCheckError(f"regions path is not a file: {path}")
    raw_bytes = path.read_bytes()
    if len(raw_bytes) > MAX_REGIONS_BYTES:
        raise ReadCheckError(f"regions JSON exceeds {MAX_REGIONS_BYTES} byte limit")
    try:
        doc = json.loads(raw_bytes.decode("utf-8"), parse_constant=_reject_non_finite)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
        raise ReadCheckError(f"invalid regions JSON in {path}: {error}") from error

    if isinstance(doc, list):
        raw_regions = doc
    elif isinstance(doc, dict) and isinstance(doc.get("regions"), list):
        raw_regions = doc["regions"]
    else:
        raise ReadCheckError(
            "regions JSON must be a non-empty list or an object with a 'regions' list"
        )

    if not raw_regions:
        raise ReadCheckError("regions list must not be empty")

    validated: list[dict[str, Any]] = []
    for idx, entry in enumerate(raw_regions):
        if not isinstance(entry, dict):
            raise ReadCheckError(f"region[{idx}] must be a JSON object")
        role = entry.get("role")
        if not isinstance(role, str) or not role.strip():
            raise ReadCheckError(f"region[{idx}].role must be a non-empty string")
        role_clean = role.strip()

        label = entry.get("id", entry.get("label"))
        if label is not None:
            if not isinstance(label, str) or not label.strip():
                raise ReadCheckError(
                    f"region[{idx}] optional 'id'/'label' must be a non-empty string"
                )
            region_id = label.strip()
        else:
            region_id = f"{role_clean}-{idx}"

        x = _require_int(entry, "x", idx)
        y = _require_int(entry, "y", idx)
        width = _require_int(entry, "width", idx)
        height = _require_int(entry, "height", idx)
        if x < 0 or y < 0 or width <= 0 or height <= 0:
            raise ReadCheckError(
                f"region[{idx}] ({region_id}) must have x>=0, y>=0, width>0, height>0"
            )
        if x + width > img_width or y + height > img_height:
            raise ReadCheckError(
                f"region[{idx}] ({region_id}) box ({x},{y},{width}x{height}) "
                f"exceeds image bounds {img_width}x{img_height}"
            )

        min_contrast_override: float | None = None
        if "min_contrast" in entry:
            mc = entry["min_contrast"]
            if (
                isinstance(mc, bool)
                or not isinstance(mc, (int, float))
                or not math.isfinite(float(mc))
                or not (0.0 <= float(mc) <= 1.0)
            ):
                raise ReadCheckError(
                    f"region[{idx}].min_contrast must be a finite float in [0.0, 1.0]"
                )
            min_contrast_override = float(mc)

        validated.append(
            {
                "index": idx,
                "id": region_id,
                "role": role_clean,
                "x": x,
                "y": y,
                "width": width,
                "height": height,
                "min_contrast": min_contrast_override,
            }
        )
    return validated


def evaluate_regions(
    img: Any,
    regions: list[dict[str, Any]],
    *,
    ring_px: int = DEFAULT_RING_PX,
    min_contrast: float = DEFAULT_MIN_CONTRAST,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Measure luminance contrast of each region against its surrounding ring."""
    w, h = img.width, img.height
    src = img.pixels
    region_reports: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []

    for reg in regions:
        rx, ry, rw, rh = reg["x"], reg["y"], reg["width"], reg["height"]
        rx1, ry1 = rx + rw, ry + rh
        ox0 = max(0, rx - ring_px)
        oy0 = max(0, ry - ring_px)
        ox1 = min(w, rx1 + ring_px)
        oy1 = min(h, ry1 + ring_px)

        reg_sum = 0.0
        reg_count = 0
        ring_sum = 0.0
        ring_count = 0

        for y in range(oy0, oy1):
            row_off = y * w
            in_y = ry <= y < ry1
            for x in range(ox0, ox1):
                off = (row_off + x) * 4
                lum = pixel_luminance(
                    src[off], src[off + 1], src[off + 2], src[off + 3]
                )
                if in_y and rx <= x < rx1:
                    reg_sum += lum
                    reg_count += 1
                else:
                    ring_sum += lum
                    ring_count += 1

        if ring_count == 0:
            raise ReadCheckError(
                f"region[{reg['index']}] ({reg['id']}) covers the entire image; "
                "no surrounding ring pixels exist to measure contrast"
            )

        reg_lum = reg_sum / reg_count
        ring_lum = ring_sum / ring_count
        contrast = abs(reg_lum - ring_lum)
        threshold = (
            reg["min_contrast"] if reg["min_contrast"] is not None else min_contrast
        )
        verdict = "PASS" if contrast >= threshold else "FAIL"

        region_reports.append(
            {
                "index": reg["index"],
                "id": reg["id"],
                "role": reg["role"],
                "box": {"x": rx, "y": ry, "width": rw, "height": rh},
                "region_luminance": round(reg_lum, 4),
                "ring_luminance": round(ring_lum, 4),
                "contrast": round(contrast, 4),
                "min_contrast": round(threshold, 4),
                "ring_pixels": ring_count,
                "verdict": verdict,
            }
        )
        if verdict == "FAIL":
            findings.append(
                {
                    "code": "LOW_REGION_CONTRAST",
                    "severity": "HIGH",
                    "region_index": reg["index"],
                    "region_id": reg["id"],
                    "role": reg["role"],
                    "region_luminance": round(reg_lum, 4),
                    "ring_luminance": round(ring_lum, 4),
                    "contrast": round(contrast, 4),
                    "min_contrast": round(threshold, 4),
                    "detail": (
                        f"Region '{reg['id']}' (role '{reg['role']}') luminance contrast "
                        f"{contrast:.4f} against {ring_px}px surrounding ring is below "
                        f"threshold {threshold:.4f}."
                    ),
                }
            )
    return region_reports, findings


# ---------------------------------------------------------------------- CLI


def build_parser() -> argparse.ArgumentParser:
    parser = _StrictArgumentParser(
        description=(
            "Deterministic value, squint, and scale-read checker for game art captures. "
            "Thresholds are documented CLI starting values, not universal aesthetic defaults."
        )
    )
    parser.add_argument("image", type=Path, help="Input PNG capture path")
    parser.add_argument(
        "--grayscale-out",
        type=Path,
        help="Write ITU-R BT.709 luminance grayscale PNG (grayscale-capture evidence)",
    )
    parser.add_argument(
        "--squint-out",
        type=Path,
        help="Write squint PNG (downscale + blur + rescale to original dimensions)",
    )
    parser.add_argument(
        "--silhouette",
        action="store_true",
        help=(
            "Render tight-cropped solid black silhouette on opaque white canvas at "
            "exact --target-height pixels (scale-read evidence)"
        ),
    )
    parser.add_argument(
        "--target-height",
        type=int,
        help="Exact output height in pixels for --silhouette (required with --silhouette)",
    )
    parser.add_argument(
        "--silhouette-out",
        type=Path,
        help="Output PNG path for --silhouette (required with --silhouette)",
    )
    parser.add_argument(
        "--bg-tolerance",
        type=float,
        default=DEFAULT_BG_TOLERANCE,
        help=(
            f"Corner-keyed RGB distance tolerance when opaque (default: {DEFAULT_BG_TOLERANCE})"
        ),
    )
    parser.add_argument(
        "--regions",
        type=Path,
        help="Optional JSON file listing gameplay-critical boxes ({regions:[...]} or [...])",
    )
    parser.add_argument(
        "--ring-px",
        type=int,
        default=DEFAULT_RING_PX,
        help=f"Surrounding ring width in px for region contrast (default: {DEFAULT_RING_PX})",
    )
    parser.add_argument(
        "--min-contrast",
        type=float,
        default=DEFAULT_MIN_CONTRAST,
        help=(
            f"Starting luminance contrast threshold on [0, 1] (default: {DEFAULT_MIN_CONTRAST}; "
            "CLI starting value, not a universal aesthetic rule)"
        ),
    )
    parser.add_argument(
        "--bands",
        type=int,
        default=DEFAULT_BANDS,
        help=f"Value-group histogram band count: 3 or 5 (default: {DEFAULT_BANDS})",
    )
    parser.add_argument(
        "--report-out",
        type=Path,
        help="Optional path to also write the JSON report",
    )
    return parser


def _validate_args(args: argparse.Namespace) -> None:
    if args.bands not in BAND_LABELS:
        raise ReadCheckError(f"--bands must be 3 or 5, got {args.bands}")
    if args.ring_px <= 0:
        raise ReadCheckError(
            f"--ring-px must be a positive integer, got {args.ring_px}"
        )
    if not math.isfinite(args.min_contrast) or not (0.0 <= args.min_contrast <= 1.0):
        raise ReadCheckError(
            f"--min-contrast must be a finite float in [0.0, 1.0], got {args.min_contrast}"
        )
    if not math.isfinite(args.bg_tolerance) or args.bg_tolerance < 0.0:
        raise ReadCheckError(
            f"--bg-tolerance must be a finite float >= 0.0, got {args.bg_tolerance}"
        )
    if args.silhouette:
        if args.target_height is None or args.target_height <= 0:
            raise ReadCheckError(
                "--silhouette requires a positive integer --target-height"
            )
        if args.silhouette_out is None:
            raise ReadCheckError("--silhouette requires --silhouette-out <path>")
    else:
        if args.target_height is not None:
            raise ReadCheckError("--target-height requires --silhouette")
        if args.silhouette_out is not None:
            raise ReadCheckError("--silhouette-out requires --silhouette")


def _write_bytes(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)


def run(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    _validate_args(args)
    if not args.image.exists():
        raise ReadCheckError(f"input PNG not found: {args.image}")
    if not args.image.is_file():
        raise ReadCheckError(f"input path is not a file: {args.image}")

    img = decode_png(args.image)
    regions = (
        load_and_validate_regions(args.regions, img.width, img.height)
        if args.regions is not None
        else []
    )

    histogram = compute_value_histogram(img, bands=args.bands)
    region_reports, findings = evaluate_regions(
        img,
        regions,
        ring_px=args.ring_px,
        min_contrast=args.min_contrast,
    )

    gray_img = build_grayscale_image(img) if args.grayscale_out is not None else None
    squint_img = build_squint_image(img) if args.squint_out is not None else None
    silhouette_img = None
    silhouette_meta: dict[str, Any] = {
        "silhouette_width": None,
        "silhouette_height": None,
        "silhouette_method": None,
        "silhouette_canvas": None,
    }
    if args.silhouette:
        silhouette_img, meta = build_silhouette_image(
            img, args.target_height, bg_tolerance=args.bg_tolerance
        )
        silhouette_meta = {
            "silhouette_width": meta["silhouette_width"],
            "silhouette_height": meta["silhouette_height"],
            "silhouette_method": meta["silhouette_method"],
            "silhouette_canvas": meta["silhouette_canvas"],
        }

    # Write outputs only after all validation and computation succeed.
    if gray_img is not None and args.grayscale_out is not None:
        _write_bytes(args.grayscale_out, encode_png(gray_img))
    if squint_img is not None and args.squint_out is not None:
        _write_bytes(args.squint_out, encode_png(squint_img))
    if silhouette_img is not None and args.silhouette_out is not None:
        _write_bytes(args.silhouette_out, encode_png(silhouette_img))

    verdict = "FAIL" if findings else "PASS"
    report: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "verdict": verdict,
        "input": str(args.image),
        "width": img.width,
        "height": img.height,
        "luminance_formula": LUMINANCE_FORMULA,
        "thresholds": {
            "min_contrast": round(args.min_contrast, 4),
            "ring_px": args.ring_px,
            "bands": args.bands,
            "bg_tolerance": round(args.bg_tolerance, 4),
            "note": THRESHOLDS_NOTE,
        },
        "value_histogram": histogram,
        "regions": region_reports,
        "outputs": {
            "grayscale_out": str(args.grayscale_out) if args.grayscale_out else None,
            "squint_out": str(args.squint_out) if args.squint_out else None,
            "silhouette_out": str(args.silhouette_out) if args.silhouette_out else None,
            **silhouette_meta,
            "report_out": str(args.report_out) if args.report_out else None,
        },
        "findings": findings,
    }

    if args.report_out is not None:
        _write_bytes(
            args.report_out,
            (json.dumps(report, indent=2) + "\n").encode("utf-8"),
        )

    return report, 0 if verdict == "PASS" else 1


def main(argv: list[str] | None = None) -> int:
    try:
        args = build_parser().parse_args(argv)
        report, exit_code = run(args)
    except (
        ReadCheckError,
        OSError,
        UnicodeError,
        ValueError,
        KeyError,
        struct.error,
        zlib.error,
        RecursionError,
    ) as error:
        print(f"READ-CHECK ERROR: {error}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
