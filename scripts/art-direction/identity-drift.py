#!/usr/bin/env python3
"""Deterministic identity-drift pre-filter comparing a candidate render against a model-sheet view.

Zero external dependencies: loads ``decode_png``, ``encode_png``, and ``RGBAImage`` from
``scripts/art-direction/sprite-anim-qc.py`` via ``importlib.util`` and relies solely on
Python's standard library.

Scope & honesty:
- These metrics (silhouette IoU, aspect-ratio drift, width-per-height proportion profile,
  CIELAB dominant-palette Delta E, and BT.709 luminance correlation) are a deterministic
  **pre-filter** for gross drift such as wrong proportions, recoloring, missing major shapes,
  or inverted value structure.
- They do **not** replace art-director or vision-review visual judgment. The emitted
  three-panel side-by-side PNG (``reference | candidate | overlay/diff``) is the primary
  artifact a reviewer inspects for likeness and style fidelity.
- CLI thresholds are documented starting values, not universal aesthetic defaults.

Exit codes:
- 0: PASS (all active pre-filter checks within configured thresholds)
- 1: FAIL (one or more drift findings exceeded configured thresholds)
- 2: Input or usage error (missing file, malformed PNG, invalid crop/flags, or no subject)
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
from dataclasses import dataclass
from pathlib import Path
from typing import Any


SCHEMA_VERSION = "identity-drift/v1"
ALPHA_THRESHOLD = 16
CANONICAL_GRID_SIZE = 64
PROFILE_BANDS = 16
PROFILE_SUBSAMPLES_PER_BAND = 4
DEFAULT_BG_TOLERANCE = 12.0
DEFAULT_MIN_IOU = 0.70
DEFAULT_MAX_ASPECT_DRIFT = 0.15
DEFAULT_MAX_PROFILE_DRIFT = 0.15
DEFAULT_MAX_PALETTE_DELTA_E = 18.0
DEFAULT_MIN_VALUE_CORR = 0.65
DEFAULT_CLUSTERS = 4

SCOPE_NOTE = (
    "Deterministic pixel-math pre-filter for gross identity drift (wrong proportions, "
    "recolor, missing major shapes, or inverted value structure). These metrics do NOT "
    "replace art-director or vision-review judgment; the side-by-side PNG is the primary "
    "artifact the reviewer inspects."
)
DISCLAIMER = (
    "CLI thresholds are documented starting values, not universal aesthetic defaults. "
    "Tune them per project or asset family and verify likeness visually on the "
    "side-by-side image."
)


class IdentityDriftError(ValueError):
    """Raised on invalid inputs, malformed PNGs, invalid crops, or empty subjects."""


def _load_sprite_qc() -> Any:
    module_name = "_forgewright_sprite_anim_qc"
    existing = sys.modules.get(module_name)
    if existing is not None:
        return existing
    qc_path = Path(__file__).resolve().parent / "sprite-anim-qc.py"
    spec = importlib.util.spec_from_file_location(module_name, qc_path)
    if spec is None or spec.loader is None:
        raise IdentityDriftError(f"cannot load PNG codec from {qc_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


_QC = _load_sprite_qc()
RGBAImage = _QC.RGBAImage
decode_png = _QC.decode_png
encode_png = _QC.encode_png


@dataclass(frozen=True)
class SubjectExtraction:
    image: Any  # RGBAImage cropped to tight subject bounding box
    mask: bytearray  # len == image.width * image.height, values 0 or 1
    mask_mode: str  # "alpha" or "corner_key"
    bbox: tuple[int, int, int, int]  # (x, y, w, h) in cropped-input coords
    subject_pixels: int


@dataclass(frozen=True)
class NormalizedGrid:
    size: int
    image: Any  # RGBAImage of size x size
    mask: bytearray  # len == size * size, values 0 or 1


@dataclass(frozen=True)
class ColorCluster:
    lab: tuple[float, float, float]
    rgb: tuple[int, int, int]
    weight: float

    def to_dict(self) -> dict[str, Any]:
        r, g, b = self.rgb
        return {
            "rgb": [r, g, b],
            "hex": f"#{r:02x}{g:02x}{b:02x}",
            "lab": [
                round(self.lab[0], 3),
                round(self.lab[1], 3),
                round(self.lab[2], 3),
            ],
            "weight": round(self.weight, 4),
        }


# ----------------------------------------------------------------- validation


def _require_finite(
    name: str, value: float, *, low: float | None = None, high: float | None = None
) -> float:
    if not math.isfinite(value):
        raise IdentityDriftError(f"{name} must be a finite number, got {value!r}")
    if low is not None and value < low:
        raise IdentityDriftError(f"{name} must be >= {low}, got {value}")
    if high is not None and value > high:
        raise IdentityDriftError(f"{name} must be <= {high}, got {value}")
    return float(value)


def parse_crop(
    raw: str | None, img_width: int, img_height: int, flag: str
) -> tuple[int, int, int, int] | None:
    if raw is None:
        return None
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) != 4 or any(not p for p in parts):
        raise IdentityDriftError(f"{flag} must be 'x,y,w,h' of 4 integers, got {raw!r}")
    try:
        x, y, w, h = (int(p) for p in parts)
    except ValueError as error:
        raise IdentityDriftError(
            f"{flag} must contain integers, got {raw!r}"
        ) from error
    if x < 0 or y < 0 or w <= 0 or h <= 0:
        raise IdentityDriftError(
            f"{flag} requires x>=0, y>=0, w>0, h>0, got ({x},{y},{w},{h})"
        )
    if x + w > img_width or y + h > img_height:
        raise IdentityDriftError(
            f"{flag} box ({x},{y},{w},{h}) exceeds image bounds {img_width}x{img_height}"
        )
    return (x, y, w, h)


def load_image(path: Path, label: str) -> Any:
    if not path.exists():
        raise IdentityDriftError(f"{label} PNG not found: {path}")
    if not path.is_file():
        raise IdentityDriftError(f"{label} path is not a file: {path}")
    try:
        return decode_png(path)
    except (OSError, ValueError, struct.error, zlib.error) as error:
        raise IdentityDriftError(
            f"failed to decode {label} PNG {path}: {error}"
        ) from error


# ------------------------------------------------------------- mask & warping


def extract_subject(img: Any, *, bg_tolerance: float, label: str) -> SubjectExtraction:
    w, h = img.width, img.height
    px = img.pixels
    total = w * h

    has_transparency = False
    for i in range(total):
        if px[i * 4 + 3] <= ALPHA_THRESHOLD:
            has_transparency = True
            break

    mask = bytearray(total)
    if has_transparency:
        mask_mode = "alpha"
        for i in range(total):
            if px[i * 4 + 3] > ALPHA_THRESHOLD:
                mask[i] = 1
    else:
        mask_mode = "corner_key"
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
            dr = px[off] - bg_r
            dg = px[off + 1] - bg_g
            db = px[off + 2] - bg_b
            if dr * dr + dg * dg + db * db > tol_sq:
                mask[i] = 1

    min_x, min_y = w, h
    max_x, max_y = -1, -1
    subject_pixels = 0
    for y in range(h):
        row_off = y * w
        for x in range(w):
            if mask[row_off + x]:
                subject_pixels += 1
                if x < min_x:
                    min_x = x
                if x > max_x:
                    max_x = x
                if y < min_y:
                    min_y = y
                if y > max_y:
                    max_y = y

    if subject_pixels == 0:
        raise IdentityDriftError(
            f"{label} image has no subject pixels detected (mask_mode={mask_mode})"
        )

    bw = max_x - min_x + 1
    bh = max_y - min_y + 1
    cropped_img = img.crop(min_x, min_y, bw, bh)
    cropped_mask = bytearray(bw * bh)
    for row in range(bh):
        src_start = (min_y + row) * w + min_x
        dst_start = row * bw
        cropped_mask[dst_start : dst_start + bw] = mask[src_start : src_start + bw]

    return SubjectExtraction(
        image=cropped_img,
        mask=cropped_mask,
        mask_mode=mask_mode,
        bbox=(min_x, min_y, bw, bh),
        subject_pixels=subject_pixels,
    )


def normalize_to_square_grid(
    subject: SubjectExtraction, grid_size: int
) -> NormalizedGrid:
    """Aspect-preserving normalization into a centered grid_size x grid_size square."""
    img = subject.image
    mask = subject.mask
    bw, bh = img.width, img.height
    px = img.pixels
    max_dim = max(bw, bh)
    scale = max_dim / float(grid_size)
    scaled_w = bw / scale
    scaled_h = bh / scale
    offset_x = (grid_size - scaled_w) / 2.0
    offset_y = (grid_size - scaled_h) / 2.0

    out_pixels = bytearray(grid_size * grid_size * 4)
    out_mask = bytearray(grid_size * grid_size)
    cell_area = scale * scale

    for gy in range(grid_size):
        sy0 = (gy - offset_y) * scale
        sy1 = (gy + 1.0 - offset_y) * scale
        cy0 = max(0.0, sy0)
        cy1 = min(float(bh), sy1)
        if cy1 <= cy0:
            continue
        row_out = gy * grid_size
        for gx in range(grid_size):
            sx0 = (gx - offset_x) * scale
            sx1 = (gx + 1.0 - offset_x) * scale
            cx0 = max(0.0, sx0)
            cx1 = min(float(bw), sx1)
            if cx1 <= cx0:
                continue

            area_frac = ((cx1 - cx0) * (cy1 - cy0)) / cell_area
            if scale <= 1.0:
                fx = 0.5 * (cx0 + cx1) - 0.5
                fy = 0.5 * (cy0 + cy1) - 0.5
                x0 = max(0, min(bw - 1, math.floor(fx)))
                y0 = max(0, min(bh - 1, math.floor(fy)))
                x1 = min(bw - 1, x0 + 1)
                y1 = min(bh - 1, y0 + 1)
                tx = max(0.0, min(1.0, fx - x0))
                ty = max(0.0, min(1.0, fy - y0))
                samples = (
                    (x0, y0, (1.0 - tx) * (1.0 - ty)),
                    (x1, y0, tx * (1.0 - ty)),
                    (x0, y1, (1.0 - tx) * ty),
                    (x1, y1, tx * ty),
                )
                fg_weight = 0.0
                r_acc = g_acc = b_acc = a_acc = 0.0
                for sx, sy, wgt in samples:
                    if wgt <= 0.0:
                        continue
                    s_idx = sy * bw + sx
                    if mask[s_idx]:
                        p_off = s_idx * 4
                        fg_weight += wgt
                        r_acc += px[p_off] * wgt
                        g_acc += px[p_off + 1] * wgt
                        b_acc += px[p_off + 2] * wgt
                        a_acc += px[p_off + 3] * wgt
                cov = area_frac * fg_weight
                if cov >= 0.5 and fg_weight > 0.0:
                    g_idx = row_out + gx
                    out_mask[g_idx] = 1
                    o_off = g_idx * 4
                    out_pixels[o_off] = min(255, max(0, round(r_acc / fg_weight)))
                    out_pixels[o_off + 1] = min(255, max(0, round(g_acc / fg_weight)))
                    out_pixels[o_off + 2] = min(255, max(0, round(b_acc / fg_weight)))
                    out_pixels[o_off + 3] = min(255, max(1, round(a_acc / fg_weight)))
            else:
                nx = min(4, max(2, math.ceil(cx1 - cx0)))
                ny = min(4, max(2, math.ceil(cy1 - cy0)))
                step_x = (cx1 - cx0) / nx
                step_y = (cy1 - cy0) / ny
                fg_count = 0
                r_sum = g_sum = b_sum = a_sum = 0
                for iy in range(ny):
                    sy = min(bh - 1, max(0, int(cy0 + (iy + 0.5) * step_y)))
                    s_row = sy * bw
                    for ix in range(nx):
                        sx = min(bw - 1, max(0, int(cx0 + (ix + 0.5) * step_x)))
                        s_idx = s_row + sx
                        if mask[s_idx]:
                            p_off = s_idx * 4
                            fg_count += 1
                            r_sum += px[p_off]
                            g_sum += px[p_off + 1]
                            b_sum += px[p_off + 2]
                            a_sum += px[p_off + 3]
                cov = area_frac * (fg_count / (nx * ny))
                if cov >= 0.5 and fg_count > 0:
                    g_idx = row_out + gx
                    out_mask[g_idx] = 1
                    o_off = g_idx * 4
                    out_pixels[o_off] = min(255, max(0, round(r_sum / fg_count)))
                    out_pixels[o_off + 1] = min(255, max(0, round(g_sum / fg_count)))
                    out_pixels[o_off + 2] = min(255, max(0, round(b_sum / fg_count)))
                    out_pixels[o_off + 3] = min(255, max(1, round(a_sum / fg_count)))

    # Fallback for extreme thin slivers that might drop below 0.5 cell coverage
    if not any(out_mask):
        accum: dict[int, list[int]] = {}
        for y in range(bh):
            row_off = y * bw
            for x in range(bw):
                if mask[row_off + x]:
                    gx = min(grid_size - 1, max(0, int(offset_x + (x + 0.5) / scale)))
                    gy = min(grid_size - 1, max(0, int(offset_y + (y + 0.5) / scale)))
                    g_idx = gy * grid_size + gx
                    p_off = (row_off + x) * 4
                    bucket = accum.get(g_idx)
                    if bucket is None:
                        accum[g_idx] = [
                            px[p_off],
                            px[p_off + 1],
                            px[p_off + 2],
                            px[p_off + 3],
                            1,
                        ]
                    else:
                        bucket[0] += px[p_off]
                        bucket[1] += px[p_off + 1]
                        bucket[2] += px[p_off + 2]
                        bucket[3] += px[p_off + 3]
                        bucket[4] += 1
        for g_idx, (rs, gs, bs, as_, cnt) in accum.items():
            out_mask[g_idx] = 1
            o_off = g_idx * 4
            out_pixels[o_off] = round(rs / cnt)
            out_pixels[o_off + 1] = round(gs / cnt)
            out_pixels[o_off + 2] = round(bs / cnt)
            out_pixels[o_off + 3] = max(1, round(as_ / cnt))

    return NormalizedGrid(
        size=grid_size,
        image=RGBAImage(grid_size, grid_size, out_pixels),
        mask=out_mask,
    )


# ------------------------------------------------------------------- metrics


def compute_silhouette_iou(
    ref_grid: NormalizedGrid, cand_grid: NormalizedGrid
) -> float:
    inter = 0
    union = 0
    for rm, cm in zip(ref_grid.mask, cand_grid.mask):
        if rm or cm:
            union += 1
            if rm and cm:
                inter += 1
    return (inter / union) if union > 0 else 0.0


def compute_proportion_profile(
    subject: SubjectExtraction, *, bands: int = PROFILE_BANDS
) -> list[float]:
    bw, bh = subject.image.width, subject.image.height
    mask = subject.mask
    max_dim = float(max(bw, bh))
    profile: list[float] = []
    for band in range(bands):
        band_sum = 0.0
        for sub in range(PROFILE_SUBSAMPLES_PER_BAND):
            frac = (band + (sub + 0.5) / PROFILE_SUBSAMPLES_PER_BAND) / bands
            y = min(bh - 1, int(frac * bh))
            row_off = y * bw
            min_x = -1
            max_x = -1
            for x in range(bw):
                if mask[row_off + x]:
                    if min_x == -1:
                        min_x = x
                    max_x = x
            if min_x != -1:
                band_sum += (max_x - min_x + 1) / max_dim
        profile.append(round(band_sum / PROFILE_SUBSAMPLES_PER_BAND, 6))
    return profile


def _srgb_channel_to_linear(c_8bit: float) -> float:
    v = max(0.0, min(1.0, c_8bit / 255.0))
    if v <= 0.04045:
        return v / 12.92
    return ((v + 0.055) / 1.055) ** 2.4


def srgb_to_lab(r: float, g: float, b: float) -> tuple[float, float, float]:
    """Exact IEC 61966-2-1 sRGB -> CIE XYZ (D65) -> CIELAB (CIE 1976)."""
    rl = _srgb_channel_to_linear(r)
    gl = _srgb_channel_to_linear(g)
    bl = _srgb_channel_to_linear(b)

    x = 0.4124564 * rl + 0.3575761 * gl + 0.1804375 * bl
    y = 0.2126729 * rl + 0.7151522 * gl + 0.0721750 * bl
    z = 0.0193339 * rl + 0.1191920 * gl + 0.9503041 * bl

    xn, yn, zn = 0.95047, 1.00000, 1.08883
    delta = 6.0 / 29.0
    delta3 = delta * delta * delta
    factor = 1.0 / (3.0 * delta * delta)
    offset = 4.0 / 29.0

    def _f(t: float) -> float:
        return t ** (1.0 / 3.0) if t > delta3 else factor * t + offset

    fx = _f(x / xn)
    fy = _f(y / yn)
    fz = _f(z / zn)
    return (116.0 * fy - 16.0, 500.0 * (fx - fy), 200.0 * (fy - fz))


def lab_dist_sq(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    dl = a[0] - b[0]
    da = a[1] - b[1]
    db = a[2] - b[2]
    return dl * dl + da * da + db * db


def lab_delta_e(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return math.sqrt(lab_dist_sq(a, b))


def extract_dominant_clusters(subject: SubjectExtraction, k: int) -> list[ColorCluster]:
    """Deterministic dominant color clustering in CIELAB with zero randomness."""
    img = subject.image
    mask = subject.mask
    bw, bh = img.width, img.height
    px = img.pixels

    total_box = bw * bh
    stride = max(1, int(math.sqrt(total_box / 16384))) if total_box > 16384 else 1

    def _collect(step: int) -> dict[tuple[int, int, int], int]:
        hist: dict[tuple[int, int, int], int] = {}
        for y in range(0, bh, step):
            row_off = y * bw
            for x in range(0, bw, step):
                if mask[row_off + x]:
                    p_off = (row_off + x) * 4
                    rgb = (px[p_off], px[p_off + 1], px[p_off + 2])
                    hist[rgb] = hist.get(rgb, 0) + 1
        return hist

    counts = _collect(stride)
    if not counts and stride > 1:
        counts = _collect(1)

    # Quantize to 5-bit buckets with exact weighted mean RGB when many distinct tones exist
    if len(counts) > 512:
        q_acc: dict[tuple[int, int, int], list[int]] = {}
        for (r, g, b), cnt in counts.items():
            key = (r >> 3, g >> 3, b >> 3)
            bucket = q_acc.get(key)
            if bucket is None:
                q_acc[key] = [r * cnt, g * cnt, b * cnt, cnt]
            else:
                bucket[0] += r * cnt
                bucket[1] += g * cnt
                bucket[2] += b * cnt
                bucket[3] += cnt
        points: list[
            tuple[tuple[float, float, float], int, tuple[float, float, float]]
        ] = []
        for rs, gs, bs, cnt in q_acc.values():
            mr, mg, mb = rs / cnt, gs / cnt, bs / cnt
            points.append((srgb_to_lab(mr, mg, mb), cnt, (mr, mg, mb)))
    else:
        points = [
            (srgb_to_lab(r, g, b), cnt, (float(r), float(g), float(b)))
            for (r, g, b), cnt in counts.items()
        ]

    # Canonical deterministic ordering: heaviest first, then RGB ascending
    points.sort(key=lambda item: (-item[1], item[2]))
    total_weight = float(sum(item[1] for item in points))
    actual_k = min(k, len(points))

    if actual_k <= 1:
        lab, _, (mr, mg, mb) = points[0]
        return [
            ColorCluster(
                lab=lab,
                rgb=(round(mr), round(mg), round(mb)),
                weight=1.0,
            )
        ]

    # Deterministic weighted furthest-point seeding (no randomness)
    centroids: list[tuple[float, float, float]] = [points[0][0]]
    chosen = {0}
    while len(centroids) < actual_k:
        best_idx = -1
        best_key: tuple[float, int, int] = (-1.0, -1, -1)
        for i, (lab, wgt, _) in enumerate(points):
            if i in chosen:
                continue
            min_d2 = min(lab_dist_sq(lab, c) for c in centroids)
            score = min_d2 * math.sqrt(wgt)
            cand_key = (score, wgt, -i)
            if cand_key > best_key:
                best_key = cand_key
                best_idx = i
        if best_idx < 0:
            break
        chosen.add(best_idx)
        centroids.append(points[best_idx][0])

    # Deterministic Lloyd iterations
    assignments = [-1] * len(points)
    for _ in range(25):
        changed = False
        for i, (lab, _, _) in enumerate(points):
            best_c = 0
            best_d2 = lab_dist_sq(lab, centroids[0])
            for c_idx in range(1, len(centroids)):
                d2 = lab_dist_sq(lab, centroids[c_idx])
                if d2 < best_d2:
                    best_d2 = d2
                    best_c = c_idx
            if assignments[i] != best_c:
                assignments[i] = best_c
                changed = True
        if not changed:
            break

        sums = [[0.0, 0.0, 0.0, 0.0] for _ in range(len(centroids))]
        for (lab, wgt, _), c_idx in zip(points, assignments):
            s = sums[c_idx]
            s[0] += lab[0] * wgt
            s[1] += lab[1] * wgt
            s[2] += lab[2] * wgt
            s[3] += wgt

        for c_idx, s in enumerate(sums):
            if s[3] > 0.0:
                centroids[c_idx] = (s[0] / s[3], s[1] / s[3], s[2] / s[3])
            else:
                # Deterministic re-seed to highest weighted residual point
                worst_i = max(
                    range(len(points)),
                    key=lambda i: (
                        lab_dist_sq(points[i][0], centroids[assignments[i]])
                        * points[i][1],
                        -i,
                    ),
                )
                centroids[c_idx] = points[worst_i][0]

    # Summarize final non-empty clusters
    final_acc = [[0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0] for _ in range(len(centroids))]
    for (lab, wgt, rgb), c_idx in zip(points, assignments):
        acc = final_acc[c_idx]
        acc[0] += lab[0] * wgt
        acc[1] += lab[1] * wgt
        acc[2] += lab[2] * wgt
        acc[3] += rgb[0] * wgt
        acc[4] += rgb[1] * wgt
        acc[5] += rgb[2] * wgt
        acc[6] += wgt

    clusters: list[ColorCluster] = []
    for acc in final_acc:
        w_sum = acc[6]
        if w_sum <= 0.0:
            continue
        clusters.append(
            ColorCluster(
                lab=(acc[0] / w_sum, acc[1] / w_sum, acc[2] / w_sum),
                rgb=(
                    min(255, max(0, round(acc[3] / w_sum))),
                    min(255, max(0, round(acc[4] / w_sum))),
                    min(255, max(0, round(acc[5] / w_sum))),
                ),
                weight=w_sum / total_weight,
            )
        )

    clusters.sort(key=lambda c: (-c.weight, c.lab[0], c.lab[1], c.lab[2]))
    return clusters


def _quantize_weights(weights: list[float], scale: int = 1_000_000) -> list[int]:
    caps = [max(1, round(w * scale)) for w in weights]
    diff = scale - sum(caps)
    max_idx = max(range(len(caps)), key=lambda i: caps[i])
    caps[max_idx] += diff
    return caps


def compute_palette_delta_e(
    ref_clusters: list[ColorCluster], cand_clusters: list[ColorCluster]
) -> float:
    """Exact optimal-transport (Earth Mover's Distance) CIELAB Delta E between cluster weights."""
    m = len(ref_clusters)
    n = len(cand_clusters)
    scale = 1_000_000
    r_caps = _quantize_weights([c.weight for c in ref_clusters], scale)
    c_caps = _quantize_weights([c.weight for c in cand_clusters], scale)

    num_nodes = m + n + 2
    src = 0
    sink = m + n + 1

    # Adjacency list of [to, rev_idx, cap, cost]
    graph: list[list[list[Any]]] = [[] for _ in range(num_nodes)]

    def _add_edge(u: int, v: int, cap: int, cost: float) -> None:
        graph[u].append([v, len(graph[v]), cap, cost])
        graph[v].append([u, len(graph[u]) - 1, 0, -cost])

    for i, cap in enumerate(r_caps):
        _add_edge(src, 1 + i, cap, 0.0)
    for j, cap in enumerate(c_caps):
        _add_edge(1 + m + j, sink, cap, 0.0)
    for i, rc in enumerate(ref_clusters):
        for j, cc in enumerate(cand_clusters):
            _add_edge(1 + i, 1 + m + j, scale, lab_delta_e(rc.lab, cc.lab))

    total_cost = 0.0
    eps = 1e-9
    inf = float("inf")

    while True:
        dist = [inf] * num_nodes
        parent_node = [-1] * num_nodes
        parent_edge = [-1] * num_nodes
        dist[src] = 0.0

        for _ in range(num_nodes - 1):
            updated = False
            for u in range(num_nodes):
                du = dist[u]
                if du == inf:
                    continue
                for e_idx, (v, _, cap, cost) in enumerate(graph[u]):
                    if cap > 0 and du + cost + eps < dist[v]:
                        dist[v] = du + cost
                        parent_node[v] = u
                        parent_edge[v] = e_idx
                        updated = True
            if not updated:
                break

        if parent_node[sink] == -1:
            break

        push = scale
        cur = sink
        while cur != src:
            pu = parent_node[cur]
            pe = parent_edge[cur]
            push = min(push, graph[pu][pe][2])
            cur = pu

        cur = sink
        while cur != src:
            pu = parent_node[cur]
            pe = parent_edge[cur]
            edge = graph[pu][pe]
            rev = graph[cur][edge[1]]
            edge[2] -= push
            rev[2] += push
            cur = pu

        total_cost += push * dist[sink]

    return max(0.0, total_cost / scale)


def _bt709_luminance(r: int, g: int, b: int) -> float:
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0


def compute_value_correlation(
    ref_grid: NormalizedGrid, cand_grid: NormalizedGrid
) -> tuple[float, str | None]:
    """Pearson correlation of BT.709 luminance on overlapping normalized foreground cells.

    Handles constant-luminance and non-overlapping edge cases cleanly without NaN or
    division by zero.
    """
    ref_px = ref_grid.image.pixels
    cand_px = cand_grid.image.pixels
    xs: list[float] = []
    ys: list[float] = []

    for i, (rm, cm) in enumerate(zip(ref_grid.mask, cand_grid.mask)):
        if rm and cm:
            off = i * 4
            xs.append(_bt709_luminance(ref_px[off], ref_px[off + 1], ref_px[off + 2]))
            ys.append(
                _bt709_luminance(cand_px[off], cand_px[off + 1], cand_px[off + 2])
            )

    n = len(xs)
    if n == 0:
        return 0.0, "no_overlapping_foreground_pixels"

    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    var_x = sum((x - mean_x) ** 2 for x in xs)
    var_y = sum((y - mean_y) ** 2 for y in ys)
    eps = 1e-12

    if n < 2 or (var_x < eps and var_y < eps):
        # Both images have flat luminance across overlap: score by luminance agreement
        score = max(-1.0, min(1.0, 1.0 - 2.0 * abs(mean_x - mean_y)))
        return score, "flat_luminance_agreement_fallback"

    if var_x < eps or var_y < eps:
        # One side carries value structure while the other is completely flat
        return 0.0, "zero_variance_on_one_side"

    cov = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    corr = cov / math.sqrt(var_x * var_y)
    return max(-1.0, min(1.0, corr)), None


# --------------------------------------------------------------- side-by-side


def _draw_rect_outline(
    img: Any, x0: int, y0: int, x1: int, y1: int, rgba: tuple[int, int, int, int]
) -> None:
    for x in range(x0, x1 + 1):
        img.set_rgba(x, y0, *rgba)
        img.set_rgba(x, y1, *rgba)
    for y in range(y0, y1 + 1):
        img.set_rgba(x0, y, *rgba)
        img.set_rgba(x1, y, *rgba)


def _blend_over(img: Any, x: int, y: int, r: int, g: int, b: int, a: int) -> None:
    if a <= 0 or not (0 <= x < img.width and 0 <= y < img.height):
        return
    if a >= 255:
        img.set_rgba(x, y, r, g, b, 255)
        return
    br, bg, bb, _ = img.get_rgba(x, y)
    af = a / 255.0
    img.set_rgba(
        x,
        y,
        round(r * af + br * (1.0 - af)),
        round(g * af + bg * (1.0 - af)),
        round(b * af + bb * (1.0 - af)),
        255,
    )


def render_side_by_side(
    ref_subject: SubjectExtraction,
    cand_subject: SubjectExtraction,
    *,
    verdict: str,
) -> tuple[Any, dict[str, Any]]:
    """Render 3 equal-height panels: [reference | candidate | overlay/diff]."""
    subject_max = max(
        ref_subject.image.width,
        ref_subject.image.height,
        cand_subject.image.width,
        cand_subject.image.height,
    )
    panel_size = max(64, min(256, subject_max))
    ref_panel = normalize_to_square_grid(ref_subject, panel_size)
    cand_panel = normalize_to_square_grid(cand_subject, panel_size)

    pad = 8
    out_w = 3 * panel_size + 4 * pad
    out_h = panel_size + 2 * pad
    canvas = RGBAImage(out_w, out_h, bytearray(out_w * out_h * 4))

    for y in range(out_h):
        for x in range(out_w):
            canvas.set_rgba(x, y, 26, 28, 34, 255)

    panel_origins = (
        pad,
        2 * pad + panel_size,
        3 * pad + 2 * panel_size,
    )

    # Neutral dark checkerboard behind each panel so light & dark subjects read clearly
    for ox in panel_origins:
        for y in range(panel_size):
            for x in range(panel_size):
                dark = ((x // 8) + (y // 8)) % 2 == 0
                v = 40 if dark else 52
                canvas.set_rgba(ox + x, pad + y, v, v, v + 4, 255)

    # Panel 0: normalized reference
    ox0 = panel_origins[0]
    ref_px = ref_panel.image.pixels
    for y in range(panel_size):
        row_off = y * panel_size
        for x in range(panel_size):
            idx = row_off + x
            if ref_panel.mask[idx]:
                off = idx * 4
                _blend_over(
                    canvas,
                    ox0 + x,
                    pad + y,
                    ref_px[off],
                    ref_px[off + 1],
                    ref_px[off + 2],
                    ref_px[off + 3],
                )
    _draw_rect_outline(
        canvas,
        ox0 - 1,
        pad - 1,
        ox0 + panel_size,
        pad + panel_size,
        (110, 155, 225, 255),
    )

    # Panel 1: normalized candidate
    ox1 = panel_origins[1]
    cand_px = cand_panel.image.pixels
    for y in range(panel_size):
        row_off = y * panel_size
        for x in range(panel_size):
            idx = row_off + x
            if cand_panel.mask[idx]:
                off = idx * 4
                _blend_over(
                    canvas,
                    ox1 + x,
                    pad + y,
                    cand_px[off],
                    cand_px[off + 1],
                    cand_px[off + 2],
                    cand_px[off + 3],
                )
    cand_border = (95, 205, 145, 255) if verdict == "PASS" else (235, 95, 85, 255)
    _draw_rect_outline(
        canvas, ox1 - 1, pad - 1, ox1 + panel_size, pad + panel_size, cand_border
    )

    # Panel 2: silhouette overlap/mismatch + interior RGB diff heatmap
    ox2 = panel_origins[2]
    for y in range(panel_size):
        row_off = y * panel_size
        for x in range(panel_size):
            idx = row_off + x
            rm = ref_panel.mask[idx]
            cm = cand_panel.mask[idx]
            if rm and cm:
                off = idx * 4
                rr, rg, rb = ref_px[off], ref_px[off + 1], ref_px[off + 2]
                cr, cg, cb = cand_px[off], cand_px[off + 1], cand_px[off + 2]
                diff = (abs(rr - cr) + abs(rg - cg) + abs(rb - cb)) / (3.0 * 255.0)
                lum = _bt709_luminance(rr, rg, rb)
                # Muted green-neutral where RGB agrees; amber->hot-orange where RGB diverges
                base_r = 45.0 + lum * 115.0
                base_g = 75.0 + lum * 135.0
                base_b = 55.0 + lum * 115.0
                heat_t = min(1.0, diff * 2.5)
                if diff <= 0.4:
                    heat_r, heat_g, heat_b = 255.0, 175.0, 40.0
                else:
                    hi = min(1.0, (diff - 0.4) / 0.4)
                    heat_r = 255.0
                    heat_g = 175.0 * (1.0 - hi) + 55.0 * hi
                    heat_b = 40.0 * (1.0 - hi) + 35.0 * hi
                out_r = round(base_r * (1.0 - heat_t) + heat_r * heat_t)
                out_g = round(base_g * (1.0 - heat_t) + heat_g * heat_t)
                out_b = round(base_b * (1.0 - heat_t) + heat_b * heat_t)
                canvas.set_rgba(ox2 + x, pad + y, out_r, out_g, out_b, 255)
            elif rm:
                # Reference-only (missing in candidate): cyan-blue
                canvas.set_rgba(ox2 + x, pad + y, 55, 155, 245, 255)
            elif cm:
                # Candidate-only (extra in candidate): magenta-red
                canvas.set_rgba(ox2 + x, pad + y, 245, 70, 120, 255)
    _draw_rect_outline(
        canvas,
        ox2 - 1,
        pad - 1,
        ox2 + panel_size,
        pad + panel_size,
        (240, 195, 70, 255),
    )

    meta = {
        "width": out_w,
        "height": out_h,
        "panel_width": panel_size,
        "panel_height": panel_size,
        "panels": ["reference", "candidate", "overlay_diff"],
    }
    return canvas, meta


# --------------------------------------------------------------- orchestration


def compare_identity(
    reference_path: Path,
    candidate_path: Path,
    out_path: Path,
    *,
    ref_crop_raw: str | None = None,
    cand_crop_raw: str | None = None,
    bg_tolerance: float = DEFAULT_BG_TOLERANCE,
    min_iou: float = DEFAULT_MIN_IOU,
    max_aspect_drift: float = DEFAULT_MAX_ASPECT_DRIFT,
    max_profile_drift: float = DEFAULT_MAX_PROFILE_DRIFT,
    max_palette_delta_e: float = DEFAULT_MAX_PALETTE_DELTA_E,
    min_value_corr: float = DEFAULT_MIN_VALUE_CORR,
    clusters: int = DEFAULT_CLUSTERS,
    report_out: Path | None = None,
) -> dict[str, Any]:
    bg_tolerance = _require_finite("--bg-tolerance", bg_tolerance, low=0.0)
    min_iou = _require_finite("--min-iou", min_iou, low=0.0, high=1.0)
    max_aspect_drift = _require_finite("--max-aspect-drift", max_aspect_drift, low=0.0)
    max_profile_drift = _require_finite(
        "--max-profile-drift", max_profile_drift, low=0.0
    )
    max_palette_delta_e = _require_finite(
        "--max-palette-delta-e", max_palette_delta_e, low=0.0
    )
    min_value_corr = _require_finite(
        "--min-value-corr", min_value_corr, low=-1.0, high=1.0
    )
    if clusters < 1 or clusters > 32:
        raise IdentityDriftError(
            f"--clusters must be an integer in [1, 32], got {clusters}"
        )
    if out_path.exists() and out_path.is_dir():
        raise IdentityDriftError(
            f"--out path is a directory, expected file path: {out_path}"
        )
    if report_out is not None and report_out.exists() and report_out.is_dir():
        raise IdentityDriftError(
            f"--report-out path is a directory, expected file path: {report_out}"
        )

    ref_img = load_image(reference_path, "reference")
    cand_img = load_image(candidate_path, "candidate")

    ref_crop = parse_crop(ref_crop_raw, ref_img.width, ref_img.height, "--ref-crop")
    cand_crop = parse_crop(
        cand_crop_raw, cand_img.width, cand_img.height, "--cand-crop"
    )

    if ref_crop is not None:
        ref_img = ref_img.crop(*ref_crop)
    if cand_crop is not None:
        cand_img = cand_img.crop(*cand_crop)

    ref_subject = extract_subject(ref_img, bg_tolerance=bg_tolerance, label="reference")
    cand_subject = extract_subject(
        cand_img, bg_tolerance=bg_tolerance, label="candidate"
    )

    ref_grid = normalize_to_square_grid(ref_subject, CANONICAL_GRID_SIZE)
    cand_grid = normalize_to_square_grid(cand_subject, CANONICAL_GRID_SIZE)

    silhouette_iou = compute_silhouette_iou(ref_grid, cand_grid)

    aspect_ratio_ref = ref_subject.image.height / float(ref_subject.image.width)
    aspect_ratio_cand = cand_subject.image.height / float(cand_subject.image.width)
    aspect_ratio_drift = abs(aspect_ratio_cand - aspect_ratio_ref) / aspect_ratio_ref

    profile_ref = compute_proportion_profile(ref_subject, bands=PROFILE_BANDS)
    profile_cand = compute_proportion_profile(cand_subject, bands=PROFILE_BANDS)
    proportion_profile_drift = sum(
        abs(a - b) for a, b in zip(profile_ref, profile_cand)
    ) / len(profile_ref)

    clusters_ref = extract_dominant_clusters(ref_subject, clusters)
    clusters_cand = extract_dominant_clusters(cand_subject, clusters)
    palette_delta_e = compute_palette_delta_e(clusters_ref, clusters_cand)

    value_corr, value_corr_note = compute_value_correlation(ref_grid, cand_grid)

    findings: list[dict[str, Any]] = []
    if silhouette_iou < min_iou:
        findings.append(
            {
                "code": "SILHOUETTE_IOU_LOW",
                "metric": "silhouette_iou",
                "observed": round(silhouette_iou, 4),
                "threshold": min_iou,
                "detail": (
                    f"Normalized silhouette IoU {silhouette_iou:.4f} is below "
                    f"starting threshold {min_iou:.4f}."
                ),
            }
        )
    if aspect_ratio_drift > max_aspect_drift:
        findings.append(
            {
                "code": "ASPECT_RATIO_DRIFT",
                "metric": "aspect_ratio_drift",
                "observed": round(aspect_ratio_drift, 4),
                "threshold": max_aspect_drift,
                "detail": (
                    f"Subject height:width ratio drifted from {aspect_ratio_ref:.4f} to "
                    f"{aspect_ratio_cand:.4f} (relative drift {aspect_ratio_drift:.4f} > "
                    f"{max_aspect_drift:.4f})."
                ),
            }
        )
    if proportion_profile_drift > max_profile_drift:
        findings.append(
            {
                "code": "PROPORTION_PROFILE_DRIFT",
                "metric": "proportion_profile_drift",
                "observed": round(proportion_profile_drift, 4),
                "threshold": max_profile_drift,
                "detail": (
                    f"Mean width-per-height band profile drift {proportion_profile_drift:.4f} "
                    f"exceeds starting threshold {max_profile_drift:.4f}."
                ),
            }
        )
    if palette_delta_e > max_palette_delta_e:
        findings.append(
            {
                "code": "PALETTE_DELTA_E_HIGH",
                "metric": "palette_delta_e",
                "observed": round(palette_delta_e, 4),
                "threshold": max_palette_delta_e,
                "detail": (
                    f"Dominant palette CIELAB Delta E {palette_delta_e:.2f} exceeds "
                    f"starting threshold {max_palette_delta_e:.2f}."
                ),
            }
        )
    if value_corr < min_value_corr:
        findings.append(
            {
                "code": "VALUE_CORRELATION_LOW",
                "metric": "value_correlation",
                "observed": round(value_corr, 4),
                "threshold": min_value_corr,
                "detail": (
                    f"Normalized luminance Pearson correlation {value_corr:.4f} is below "
                    f"starting threshold {min_value_corr:.4f}."
                ),
            }
        )

    verdict = "PASS" if not findings else "FAIL"
    side_by_side_img, side_meta = render_side_by_side(
        ref_subject, cand_subject, verdict=verdict
    )

    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(encode_png(side_by_side_img))
    except OSError as error:
        raise IdentityDriftError(
            f"cannot write output PNG {out_path}: {error}"
        ) from error

    report: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "verdict": verdict,
        "scope_note": SCOPE_NOTE,
        "disclaimer": DISCLAIMER,
        "inputs": {
            "reference": str(reference_path),
            "candidate": str(candidate_path),
            "ref_crop": list(ref_crop) if ref_crop is not None else None,
            "cand_crop": list(cand_crop) if cand_crop is not None else None,
            "ref_size": [ref_img.width, ref_img.height],
            "cand_size": [cand_img.width, cand_img.height],
            "ref_mask_mode": ref_subject.mask_mode,
            "cand_mask_mode": cand_subject.mask_mode,
            "ref_subject_bbox": list(ref_subject.bbox),
            "cand_subject_bbox": list(cand_subject.bbox),
            "ref_subject_pixels": ref_subject.subject_pixels,
            "cand_subject_pixels": cand_subject.subject_pixels,
        },
        "thresholds": {
            "note": "Documented CLI starting values, not universal aesthetic defaults.",
            "bg_tolerance": bg_tolerance,
            "min_iou": min_iou,
            "max_aspect_drift": max_aspect_drift,
            "max_profile_drift": max_profile_drift,
            "max_palette_delta_e": max_palette_delta_e,
            "min_value_corr": min_value_corr,
            "clusters": clusters,
        },
        "metrics": {
            "canonical_grid_size": CANONICAL_GRID_SIZE,
            "silhouette_iou": round(silhouette_iou, 4),
            "aspect_ratio_ref": round(aspect_ratio_ref, 4),
            "aspect_ratio_cand": round(aspect_ratio_cand, 4),
            "aspect_ratio_drift": round(aspect_ratio_drift, 4),
            "proportion_profile": {
                "bands": PROFILE_BANDS,
                "normalization": "max_bbox_dim",
                "reference": profile_ref,
                "candidate": profile_cand,
            },
            "proportion_profile_drift": round(proportion_profile_drift, 4),
            "palette_delta_e": round(palette_delta_e, 4),
            "palette_clusters_ref": [c.to_dict() for c in clusters_ref],
            "palette_clusters_cand": [c.to_dict() for c in clusters_cand],
            "value_correlation": round(value_corr, 4),
            "value_correlation_note": value_corr_note,
        },
        "outputs": {
            "side_by_side": str(out_path),
            "report_out": str(report_out) if report_out is not None else None,
            **side_meta,
        },
        "findings": findings,
    }

    if report_out is not None:
        try:
            report_out.parent.mkdir(parents=True, exist_ok=True)
            report_out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        except OSError as error:
            raise IdentityDriftError(
                f"cannot write report JSON {report_out}: {error}"
            ) from error

    return report


# ------------------------------------------------------------------------ CLI


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Deterministic identity-drift pre-filter comparing a candidate render "
            "against an approved model-sheet view and emitting a 3-panel side-by-side PNG."
        )
    )
    parser.add_argument(
        "--reference",
        type=Path,
        required=True,
        help="Path to the approved model-sheet view PNG.",
    )
    parser.add_argument(
        "--candidate",
        type=Path,
        required=True,
        help="Path to the candidate render PNG at the same view.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        required=True,
        help="Output path for the 3-panel side-by-side PNG (reference | candidate | overlay/diff).",
    )
    parser.add_argument(
        "--ref-crop",
        default=None,
        metavar="x,y,w,h",
        help="Optional crop box on reference PNG before subject normalization.",
    )
    parser.add_argument(
        "--cand-crop",
        default=None,
        metavar="x,y,w,h",
        help="Optional crop box on candidate PNG before subject normalization.",
    )
    parser.add_argument(
        "--bg-tolerance",
        type=float,
        default=DEFAULT_BG_TOLERANCE,
        help=(
            "RGB Euclidean tolerance for corner-keyed background fallback when an image "
            f"is opaque (default: {DEFAULT_BG_TOLERANCE})."
        ),
    )
    parser.add_argument(
        "--min-iou",
        type=float,
        default=DEFAULT_MIN_IOU,
        help=f"Minimum normalized silhouette IoU starting threshold (default: {DEFAULT_MIN_IOU}).",
    )
    parser.add_argument(
        "--max-aspect-drift",
        type=float,
        default=DEFAULT_MAX_ASPECT_DRIFT,
        help=(
            "Maximum relative height:width aspect ratio drift starting threshold "
            f"(default: {DEFAULT_MAX_ASPECT_DRIFT})."
        ),
    )
    parser.add_argument(
        "--max-profile-drift",
        type=float,
        default=DEFAULT_MAX_PROFILE_DRIFT,
        help=(
            "Maximum mean abs width-per-height band profile drift starting threshold "
            f"(default: {DEFAULT_MAX_PROFILE_DRIFT})."
        ),
    )
    parser.add_argument(
        "--max-palette-delta-e",
        type=float,
        default=DEFAULT_MAX_PALETTE_DELTA_E,
        help=(
            "Maximum dominant-cluster CIELAB Delta E starting threshold "
            f"(default: {DEFAULT_MAX_PALETTE_DELTA_E})."
        ),
    )
    parser.add_argument(
        "--min-value-corr",
        type=float,
        default=DEFAULT_MIN_VALUE_CORR,
        help=(
            "Minimum normalized BT.709 luminance Pearson correlation starting threshold "
            f"(default: {DEFAULT_MIN_VALUE_CORR})."
        ),
    )
    parser.add_argument(
        "--clusters",
        type=int,
        default=DEFAULT_CLUSTERS,
        help=f"Number of deterministic dominant color clusters in CIELAB (default: {DEFAULT_CLUSTERS}).",
    )
    parser.add_argument(
        "--report-out",
        type=Path,
        default=None,
        help="Optional path to also write the JSON report.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        report = compare_identity(
            args.reference,
            args.candidate,
            args.out,
            ref_crop_raw=args.ref_crop,
            cand_crop_raw=args.cand_crop,
            bg_tolerance=args.bg_tolerance,
            min_iou=args.min_iou,
            max_aspect_drift=args.max_aspect_drift,
            max_profile_drift=args.max_profile_drift,
            max_palette_delta_e=args.max_palette_delta_e,
            min_value_corr=args.min_value_corr,
            clusters=args.clusters,
            report_out=args.report_out,
        )
    except IdentityDriftError as error:
        print(f"IDENTITY DRIFT ERROR: {error}", file=sys.stderr)
        return 2

    print(json.dumps(report, indent=2))
    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
