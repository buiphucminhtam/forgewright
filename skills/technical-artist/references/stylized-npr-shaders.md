# Stylized NPR Shaders — Clean-Room Multi-Dialect Reference

Production-ready, clean-room non-photorealistic rendering (NPR) shader techniques portable across **GLSL ES 3.00** (WebGL2 / Three.js), **WGSL** (WebGPU), **HLSL** (Unity URP / Unreal 5), and **GDShader** (Godot 4).

## Provenance & Scope

- **Technique provenance:** Patterns in Sections 2–7 are clean-room re-derivations of portable rendering techniques analyzed in [`kevintngo/procedural-rpg`](https://github.com/kevintngo/procedural-rpg) (Brushwild) at pinned commit `941a4008cf7bc64f50de5932458c148a7cbf927d` (MIT License, `Copyright (c) 2026 kevintngo`). All shader code and TypeScript controllers below are freshly authored with zero verbatim source copying; if you ever copy verbatim code from Brushwild, preserve its MIT license notice per the recipe map.
- **Cross-references (avoid duplication):**
  - Full technique map, source line citations, and do-not-copy boundaries: [Brushwild Recipe Map](../../threejs-engineer/references/brushwild-recipe-map.md).
  - Combat VFX primitives (dissolve, 2D SDF slash, polar vortex, flipbook sub-UV, soft-particle fade, Fresnel): [Procedural VFX Shaders & Flipbooks](../../game-asset-vfx/references/procedural-shaders-and-flipbooks.md).
  - Real-time GPU timing, frame pacing, thermal tiering, and `UNVERIFIED` hardware limits: [Real-Time 3D Profiling & Budgets](../../performance-engineer/references/realtime-3d-profiling-and-budgets.md).
- **Mandatory shader verification:** Validate authored shaders with `python3 scripts/art-direction/validate-shaders.py <shader-dir>` and verify readability in grayscale (`uDebugMode == 1` luma check). Never claim frame-time budgets from ALU counts alone — mark unmeasured target-hardware timings `UNVERIFIED`.

---

## 1. Multi-Dialect NPR Mapping Table

Extends the base map in [procedural-shaders-and-flipbooks.md](../../game-asset-vfx/references/procedural-shaders-and-flipbooks.md) with derivatives, integer texel loads, and coordinate conventions critical for NPR passes:

| Operation | GLSL ES 3.00 (WebGL2 / Three.js) | WGSL (WebGPU) | HLSL (Unity URP / Unreal 5) | GDShader (Godot 4) |
|---|---|---|---|---|
| Clamp `[0, 1]` | `clamp(x, 0.0, 1.0)` | `saturate(x)` | `saturate(x)` | `clamp(x, 0.0, 1.0)` |
| Screen-space derivative | `fwidth(uv)` | `fwidth(uv)` | `fwidth(uv)` | `fwidth(uv)` |
| Unfiltered integer fetch | `texelFetch(tex, ivec2(xy), 0)` | `textureLoad(tex, vec2<i32>(xy), 0)` | `tex.Load(int3(xy, 0))` / `LOAD_TEXTURE2D` | `texelFetch(tex, ivec2(xy), 0)` |
| Non-negative modulo | `mod(a, b)` | `a - b * floor(a / b)` (`%` keeps sign!) | `a - b * floor(a / b)` (`fmod` keeps sign!) | `mod(a, b)` |
| Matrix × vector | `M * v` (column-major) | `M * v` (column-major) | `mul(M, v)` (check packing order) | `M * v` (column-major) |
| Fragment discard | `discard;` | `discard;` | `clip(x);` (discards if `x < 0`) | `discard;` |
| Ground plane / Up axis | `.xz` ground / `.y` up | `.xz` ground / `.y` up | Unity: `.xz` / `.y`; **Unreal: `.xy` ground / `.z` up** | `.xz` ground / `.y` up |
| Texel size uniform | `uniform vec2 uTexel;` (`1.0 / res`) | `uniforms.texel_size` | `_Tex_TexelSize.xy` (URP) | `TEXTURE_PIXEL_SIZE` (never `texture_size()`) |
| Reduced-precision float | `mediump float` (avoid for world pos!) | `f16` (if enabled) / `f32` | `half` (URP — never legacy `fixed`!) | `lowp` / `mediump` |

> **Critical Portability Hazards:**
> 1. **WGSL `%` and HLSL `fmod` preserve the dividend's sign** for negative numbers. For hatching indices and tiled noise, use `a - b * floor(a / b)` or `fract(a / b) * b`.
> 2. **Unreal Engine is Z-up**: always map ground-plane projections and disc contact AO to `.xy` and vertical height to `.z` in `.ush`/`.usf` files (enforced by `validate-shaders.py`).
> 3. **Unity URP**: use `HLSLPROGRAM`, `Core.hlsl`, and `half`/`float` — never Built-in `CGPROGRAM`, `UnityCG.cginc`, or `fixed*`.

---

## 2. Zero-Swim Paper-Space Hatching

*Brushwild provenance: `src/gfx/renderer.js:141-190`, `src/gfx/glsl/pencil.js:28-82`, `src/gfx/passes/post.js:60-71, 102-145`.*

Naive screen-space hatching suffers from the **shower-door effect** (strokes stick to the monitor while 3D geometry slides underneath). Naive object-UV hatching stretches on non-uniform scale and shimmers into moire noise at distance.

Combine three mechanisms to lock strokes to 3D space while preserving hand-drawn screen density:

1. **64m Snapped World Anchor (`uPaperAnchor`):** Quantize the focal point (`floor(focus / 64.0) * 64.0`) and project `worldPos - uPaperAnchor`. Because coordinates stay bounded near the camera, FP32 precision jitter never appears even kilometers from world origin.
2. **Held Camera Basis + Velocity-Led Crossfade:** Freeze an orthonormal projection plane (`uPaperRightA/UpA/FwdA`) so small camera translations move across a stationary sheet of paper. Only when camera rotation drifts past `~0.3 rad` (or settles still for `> 0.3s` while slightly off-axis) crossfade over `0.2–0.45s` (`uPaperMix`) into a velocity-led target basis (`uPaperRightB/UpB/FwdB`). Skip evaluating basis B whenever `uPaperMix <= 0.004`.
3. **Nested Power-of-2 Stroke LOD via `log2(viewDepth)`:** Compute a continuous octave `l = max(log2(worldPxAtDepth / basePitch), 0.0)` split into `octave = floor(l)` and `blend = fract(l)`. As `blend` goes `0 → 1`, strokes widen from `1×` to `2×` while **odd-indexed strokes fade to zero** (`1.0 - mod(idx, 2.0) * smoothstep(0.2, 0.95, blend)`). At `blend == 1.0`, every surviving even stroke maps seamlessly onto the next octave's spacing with zero pop.

### Zero-GC TypeScript Basis Controller (Host Side)

Fixes per-frame array allocations by reusing pre-allocated `Float32Array(3)` scratch buffers:

```ts
export interface CameraBasis {
  right: Float32Array;
  up: Float32Array;
  fwd: Float32Array;
}

function copyVec3(dst: Float32Array, src: ArrayLike<number>): void {
  dst[0] = src[0]; dst[1] = src[1]; dst[2] = src[2];
}
function dot3(a: ArrayLike<number>, b: ArrayLike<number>): number {
  return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
}
function angleBetween(a: ArrayLike<number>, b: ArrayLike<number>): number {
  return Math.acos(Math.min(1, Math.max(-1, dot3(a, b))));
}
function normalizeInPlace(v: Float32Array): void {
  const inv = 1 / Math.max(Math.hypot(v[0], v[1], v[2]), 1e-6);
  v[0] *= inv; v[1] *= inv; v[2] *= inv;
}

export class HeldPaperBasis {
  readonly basisA: CameraBasis = { right: new Float32Array(3), up: new Float32Array(3), fwd: new Float32Array(3) };
  readonly basisB: CameraBasis = { right: new Float32Array(3), up: new Float32Array(3), fwd: new Float32Array(3) };
  readonly anchor = new Float32Array(3);
  private readonly prevFwd = new Float32Array(3);
  private initialized = false;
  private fading = false;
  private fadeDuration = 0.25;
  private stillSec = 0;
  mix = 0;

  update(cam: CameraBasis, focusPos: ArrayLike<number>, dtSec: number, turnThresholdRad = 0.3): void {
    // 64m snapped anchor prevents FP32 drift in large worlds
    this.anchor[0] = Math.floor(focusPos[0] / 64) * 64;
    this.anchor[1] = 0;
    this.anchor[2] = Math.floor(focusPos[2] / 64) * 64;

    if (!this.initialized) {
      copyVec3(this.basisA.right, cam.right);
      copyVec3(this.basisA.up, cam.up);
      copyVec3(this.basisA.fwd, cam.fwd);
      copyVec3(this.basisB.right, cam.right);
      copyVec3(this.basisB.up, cam.up);
      copyVec3(this.basisB.fwd, cam.fwd);
      copyVec3(this.prevFwd, cam.fwd);
      this.initialized = true;
      return;
    }

    const angularSpeed = angleBetween(cam.fwd, this.prevFwd) / Math.max(dtSec, 1e-4);
    copyVec3(this.prevFwd, cam.fwd);
    this.stillSec = angularSpeed < 0.03 ? this.stillSec + dtSec : 0;

    if (this.fading) {
      this.mix += dtSec / this.fadeDuration;
      if (this.mix >= 1) {
        copyVec3(this.basisA.right, this.basisB.right);
        copyVec3(this.basisA.up, this.basisB.up);
        copyVec3(this.basisA.fwd, this.basisB.fwd);
        this.fading = false;
        this.mix = 0;
      }
      return;
    }

    const drift = Math.max(angleBetween(cam.fwd, this.basisA.fwd), angleBetween(cam.right, this.basisA.right));
    if (drift > turnThresholdRad) {
      // Velocity-led basis anticipates ongoing orbit so crossfade stays ahead of camera
      const lead = Math.min(turnThresholdRad * 0.6, angularSpeed * 0.3);
      const gain = lead / Math.max(drift, 1e-4);
      for (let i = 0; i < 3; i++) {
        this.basisB.fwd[i] = cam.fwd[i] + (cam.fwd[i] - this.basisA.fwd[i]) * gain;
        this.basisB.right[i] = cam.right[i] + (cam.right[i] - this.basisA.right[i]) * gain;
      }
      normalizeInPlace(this.basisB.fwd);
      // Gram-Schmidt re-orthonormalize right against fwd, then derive up = right x fwd (adjust handedness to match camera)
      const proj = dot3(this.basisB.right, this.basisB.fwd);
      for (let i = 0; i < 3; i++) this.basisB.right[i] -= this.basisB.fwd[i] * proj;
      normalizeInPlace(this.basisB.right);
      const r = this.basisB.right;
      const f = this.basisB.fwd;
      this.basisB.up[0] = r[1] * f[2] - r[2] * f[1];
      this.basisB.up[1] = r[2] * f[0] - r[0] * f[2];
      this.basisB.up[2] = r[0] * f[1] - r[1] * f[0];
      if (dot3(this.basisB.up, cam.up) < 0) {
        this.basisB.up[0] = -this.basisB.up[0];
        this.basisB.up[1] = -this.basisB.up[1];
        this.basisB.up[2] = -this.basisB.up[2];
      }
      this.fading = true;
      this.mix = 0;
      this.fadeDuration = 0.2;
    } else if (drift > 0.012 && this.stillSec > 0.3) {
      copyVec3(this.basisB.right, cam.right);
      copyVec3(this.basisB.up, cam.up);
      copyVec3(this.basisB.fwd, cam.fwd);
      this.fading = true;
      this.mix = 0;
      this.fadeDuration = 0.45;
    }
  }
}
```

### Shader Core — GLSL ES 3.00

```glsl
#version 300 es
precision highp float;

// uHatchParams = vec4(worldPxPerMeter, targetStrokePx, boilSeed, dpr)
// worldPxPerMeter = 2.0 * tan(fovY * 0.5) / viewportHeightPx
// boilSeed = uSteadyLines > 0.5 ? 0.0 : floor(uTime * 6.0)
uniform vec4 uHatchParams;
uniform vec3 uPaperAnchor;
uniform vec3 uPaperRightA, uPaperUpA;
uniform vec3 uPaperRightB, uPaperUpB;
uniform float uPaperMix;

const float BASE_PITCH = 1.0 / 64.0;

float hash11(float p) {
  p = fract(p * 0.1031);
  p *= p + 33.33;
  return fract(p * (p + p));
}

float hash12(vec2 p) {
  vec3 q = fract(vec3(p.xyx) * 0.1031);
  q += dot(q, q.yzx + 33.33);
  return fract((q.x + q.y) * q.z);
}

float valueNoise(vec2 p) {
  vec2 i = floor(p);
  vec2 f = fract(p);
  vec2 u = f * f * (3.0 - 2.0 * f);
  return mix(
    mix(hash12(i), hash12(i + vec2(1.0, 0.0)), u.x),
    mix(hash12(i + vec2(0.0, 1.0)), hash12(i + vec2(1.0, 1.0)), u.x),
    u.y
  );
}

vec2 projectPaperPlane(vec3 worldPos, vec3 basisRight, vec3 basisUp) {
  vec3 rel = worldPos - uPaperAnchor;
  return vec2(dot(rel, basisRight), dot(rel, basisUp));
}

vec2 computeStrokeLod(float viewDepth) {
  float targetWorldPitch = max(uHatchParams.x * uHatchParams.y * viewDepth, 1e-5);
  float oct = max(log2(targetWorldPitch / BASE_PITCH), 0.0);
  return vec2(floor(oct), fract(oct));
}

float evaluateHatchCoverage(vec2 paperUv, vec2 lod, float density, float angleRad, float layerSeed) {
  if (density < 0.015) return 0.0;

  float octaveScale = exp2(lod.x);
  float pitch = BASE_PITCH * octaveScale;
  float frac = lod.y;
  float widthMult = mix(1.0, 2.0, frac);

  // Two-octave paper tooth crossfaded across LOD fraction prevents grain aliasing
  float grainFine = mix(
    valueNoise(paperUv / (pitch * 0.45) + layerSeed * 3.1),
    valueNoise(paperUv / (pitch * 0.90) + layerSeed * 3.1),
    frac
  );
  float grainMicro = mix(
    valueNoise(paperUv / (pitch * 0.19) + 7.7),
    valueNoise(paperUv / (pitch * 0.38) + 7.7),
    frac
  );
  float paperTooth = 0.6 * grainFine + 0.4 * grainMicro;

  // Hand-drawn wander; zero boilSeed when reduced-motion steadyLines is enabled
  float boil = uHatchParams.z * 0.17;
  vec2 wander = (vec2(valueNoise(paperUv * 1.3 + layerSeed + boil),
                      valueNoise(paperUv * 1.3 + layerSeed + 31.7 + boil)) - 0.5) * 0.022;

  vec2 strokeDir = vec2(cos(angleRad), sin(angleRad));
  vec2 perpDir = vec2(-strokeDir.y, strokeDir.x);
  float along = dot(paperUv + wander, strokeDir) / pitch;
  float across = (dot(paperUv + wander, perpDir) + layerSeed * 0.37) / pitch;

  float stripeIdx = floor(across + 0.5);
  float distFromCenter = across - stripeIdx;
  float globalId = stripeIdx * octaveScale;
  float isOdd = mod(stripeIdx, 2.0);

  // Odd stripes thin and fade out smoothly across frac in [0.2, 0.95]
  float oddKeep = 1.0 - isOdd * smoothstep(0.20, 0.95, frac);
  float jitter = hash11(globalId * 0.317 + layerSeed * 11.0);
  float halfWidth = 0.5 * mix(0.60, 1.45, density) * widthMult * (1.0 - 0.45 * isOdd * frac);
  float centerOffset = (jitter - 0.5) * 0.28 * widthMult;

  float strokeMask = 1.0 - smoothstep(halfWidth - 0.30 * widthMult, halfWidth, abs(distFromCenter - centerOffset));
  float pressureNoise = mix(
    valueNoise(vec2(along * 0.06, globalId * 0.37 + layerSeed)),
    valueNoise(vec2(along * 0.03, globalId * 0.37 + layerSeed)),
    frac
  );
  float pressure = mix(0.45, 1.0, density) * mix(0.75, 1.10, pressureNoise) * oddKeep;
  return max(strokeMask, 0.28 * step(0.60, density)) * smoothstep(paperTooth - 0.34, paperTooth + 0.22, pressure * 0.88);
}

// Bilateral depth-aware upsample when hatching composites an adaptive sub-res depth/sheet target at full DPR.
// Clamps 2x2 taps whose depth deviates > 4% from nearest texel to prevent stroke-depth bleeding across silhouettes.
vec2 bilateralUpsampleSheet(sampler2D uSheetTex, vec2 uv, vec2 innerRes) {
  vec2 st = uv * innerRes - 0.5;
  ivec2 base = ivec2(floor(st));
  ivec2 hi = ivec2(innerRes) - 1;
  vec2 f = fract(st);

  vec2 t00 = texelFetch(uSheetTex, clamp(base, ivec2(0), hi), 0).rg;
  vec2 t10 = texelFetch(uSheetTex, clamp(base + ivec2(1, 0), ivec2(0), hi), 0).rg;
  vec2 t01 = texelFetch(uSheetTex, clamp(base + ivec2(0, 1), ivec2(0), hi), 0).rg;
  vec2 t11 = texelFetch(uSheetTex, clamp(base + ivec2(1, 1), ivec2(0), hi), 0).rg;

  vec2 nearest = (f.x < 0.5) ? ((f.y < 0.5) ? t00 : t01) : ((f.y < 0.5) ? t10 : t11);
  float tol = nearest.x * 0.04;
  t00 = abs(t00.x - nearest.x) > tol ? nearest : t00;
  t10 = abs(t10.x - nearest.x) > tol ? nearest : t10;
  t01 = abs(t01.x - nearest.x) > tol ? nearest : t01;
  t11 = abs(t11.x - nearest.x) > tol ? nearest : t11;
  return mix(mix(t00, t10, f.x), mix(t01, t11, f.x), f.y);
}
```

### Multi-Dialect Equivalents (Nested LOD & Odd-Stripe Fade)

- **WGSL:**
  ```wgsl
  fn compute_stroke_lod(view_depth: f32, world_px_per_m: f32, target_px: f32) -> vec2<f32> {
    let oct = max(log2(max(world_px_per_m * target_px * view_depth, 1e-5) / (1.0 / 64.0)), 0.0);
    return vec2<f32>(floor(oct), fract(oct));
  }
  fn odd_keep(stripe_idx: f32, lod_frac: f32) -> f32 {
    let is_odd = stripe_idx - 2.0 * floor(stripe_idx * 0.5); // sign-safe modulo
    return 1.0 - is_odd * smoothstep(0.20, 0.95, lod_frac);
  }
  ```
- **HLSL (Unity URP / Unreal):**
  ```hlsl
  float2 ComputeStrokeLod(float viewDepth, float worldPxPerMeter, float targetStrokePx) {
    float oct = max(log2(max(worldPxPerMeter * targetStrokePx * viewDepth, 1e-5) * 64.0), 0.0);
    return float2(floor(oct), frac(oct));
  }
  float OddStripeKeep(float stripeIdx, float lodFrac) {
    float isOdd = stripeIdx - 2.0 * floor(stripeIdx * 0.5); // avoid fmod() sign bug
    return 1.0 - isOdd * smoothstep(0.20, 0.95, lodFrac);
  }
  ```
- **GDShader (Godot 4):** Replace `uniform vec4` with `uniform vec4 hatch_params;`, `texelFetch` is identical, `mod(stripe_idx, 2.0)` is already sign-safe, and derive `view_depth = -VERTEX.z` in `fragment()`.

---

## 3. G-Buffer Ink Outlines vs Inverted-Hull Outlines

*Brushwild provenance: `src/gfx/glsl/common.js:101-112`, `src/gfx/passes/post.js:6-46, 147-158`.*

### Selection Matrix

| Criterion | G-Buffer Screen-Space Ink Outlines | Inverted-Hull Outlines |
|---|---|---|
| **Best for** | Full-world NPR scenes, terrains, architecture, foliage creases, concave interior folds | Hero characters, interactive props, mobile low-tier GPUs without MRT G-buffers |
| **Draw-call / geometry cost** | Fixed 1 fullscreen pass regardless of mesh count (requires normal+depth+ID MRT) | Doubles vertex count & draw calls for outlined meshes |
| **Hard edges / split normals** | Handled naturally via normal discontinuity | Breaks open unless mesh ships baked smooth normals (`aSmoothNormal`) |
| **Interior creases & material seams** | Captures creases, overhangs, and object-ID silhouettes | Outer convex silhouette only (no interior creases) |
| **Hybrid pattern (recommended)** | Use G-buffer ink for world/environment + optional inverted-hull or aux-edge pass for native-DPR heroes | Avoid double-outlining heroes by tagging hero pixels out of the world G-buffer |

### 3.1 Octahedral Normal Packing (Single-MRT G-Buffer)

Pack `[octNormal.xy, linearDepth, objectId]` into one `RGBA32F` (or `RGBA16F` when depth `< 2048m`) target so normal + depth + ID edges need only 5 texture taps total:

```glsl
// GLSL ES 3.00 (Y-up; swap .xz/.y for .xy/.z in Z-up Unreal HLSL)
vec2 octEncode(vec3 n) {
  n /= (abs(n.x) + abs(n.y) + abs(n.z) + 1e-6);
  vec2 signs = vec2(n.x >= 0.0 ? 1.0 : -1.0, n.z >= 0.0 ? 1.0 : -1.0);
  return (n.y >= 0.0) ? n.xz : (1.0 - abs(n.zx)) * signs;
}

vec3 octDecode(vec2 e) {
  vec3 n = vec3(e.x, 1.0 - abs(e.x) - abs(e.y), e.y);
  float t = max(-n.y, 0.0);
  n.x += (n.x >= 0.0) ? -t : t;
  n.z += (n.z >= 0.0) ? -t : t;
  return normalize(n);
}
```

- **WGSL:** Replace ternary `cond ? a : b` with `select(b, a, cond)`.
- **HLSL (Unreal Z-up `.ush`/`.usf`):** Pack `n.xy` with `n.z >= 0.0` instead of `n.xz` with `n.y >= 0.0`.
- **GDShader:** Identical to GLSL ES 3.00.

### 3.2 G-Buffer Ink Pass (`family(id)` + Depth Crease + Normal Fold + Wobbled Double Stroke)

Key insight: grouping terrain and shallow-water IDs below a threshold inside `silhouetteFamily(id)` prevents harsh black outlines where water meets dirt, while the depth tie-breaker (`neighborCloser || (coplanar && famN > famC)`) ensures a silhouette stroke renders **1 pixel wide on one side** instead of 2 pixels wide across both objects.

```glsl
#version 300 es
precision highp float;

in vec2 vUv;
out vec4 oEdge; // r = ink mask, g = per-object pressure seed, b = distance fade

uniform sampler2D uGbuf;     // xy = octNormal, z = linearDepth, w = objectId
uniform vec2 uTexel;         // 1.0 / gbufResolution
uniform float uFarClip;      // e.g. 120.0
uniform float uSkySentinel;  // e.g. 4000.0 (depth > uSkySentinel means sky)

// Sky uses objId == 0.0 (maps to family 0.0) so it never merges with terrain.
// Merge terrain (0.01) & shoreline water (0.04) into family 0.02 (< 0.08) to suppress water/ground seams.
// Distinct props/buildings/characters use IDs >= 0.08.
float silhouetteFamily(float objId) {
  return (objId < 0.08) ? step(0.001, objId) * 0.02 : objId;
}

vec3 octDecode(vec2 e) {
  vec3 n = vec3(e.x, 1.0 - abs(e.x) - abs(e.y), e.y);
  float t = max(-n.y, 0.0);
  n.x += (n.x >= 0.0) ? -t : t;
  n.z += (n.z >= 0.0) ? -t : t;
  return normalize(n);
}

void main() {
  vec4 center = texture(uGbuf, vUv);
  vec4 taps[4];
  taps[0] = texture(uGbuf, vUv - vec2(uTexel.x, 0.0));
  taps[1] = texture(uGbuf, vUv + vec2(uTexel.x, 0.0));
  taps[2] = texture(uGbuf, vUv - vec2(0.0, uTexel.y));
  taps[3] = texture(uGbuf, vUv + vec2(0.0, uTexel.y));

  float famC = silhouetteFamily(center.w);
  vec3 normC = octDecode(center.xy);

  float meanDepth = 0.0;
  float minNeighborDepth = 1e9;
  float silEdge = 0.0;
  float normalFold = 0.0;

  for (int i = 0; i < 4; i++) {
    float nd = taps[i].z;
    meanDepth += nd * 0.25;
    minNeighborDepth = min(minNeighborDepth, nd);

    float famN = silhouetteFamily(taps[i].w);
    bool diffFamily = abs(famN - famC) > 0.004;
    bool neighborCloser = nd < center.z * 0.985;
    bool coplanar = abs(nd - center.z) <= center.z * 0.015;
    if (diffFamily && (neighborCloser || (coplanar && famN > famC))) {
      silEdge = 1.0;
    }
    normalFold = max(normalFold, 1.0 - dot(normC, octDecode(taps[i].xy)));
  }

  // Relative depth crease avoids thick foreground blobs and vanishing far edges
  float depthCrease = smoothstep(0.02, 0.06, abs(meanDepth - center.z) * 4.0 / max(center.z, 1.0))
                    * step(meanDepth, center.z);
  // Restrict normal folds to structured props (ID >= 0.08) so rolling terrain hills stay clean
  float foldEdge = smoothstep(0.35, 0.80, normalFold) * step(0.08, center.w);

  float ink = max(max(depthCrease, silEdge), foldEdge * 0.85);
  // Skip only pure-sky interior pixels; preserve 1-px outer silhouettes on sky pixels bordering geometry
  if (center.z > uSkySentinel && minNeighborDepth > uSkySentinel) {
    ink = 0.0;
  }

  float minDepth = min(center.z, minNeighborDepth);
  float distFade = 1.0 - 0.55 * smoothstep(uFarClip * 0.30, uFarClip * 0.95, minDepth);
  oEdge = vec4(ink, fract(center.w * 37.0), distFade, 1.0);
}
```

**Domain-Wobbled Stochastic Double-Stroke Composite (in Final Pass):**
Sample `uEdge` with a small low-frequency UV wobble (disabled when `uSteadyLines > 0.5`), average a `2×2` half-texel box for anti-aliased line weight, and optionally add a displaced faint secondary stroke (`offset = vec2(1.9, -1.4) * dpr / uRes`) gated by coarse noise (`step(0.74, valueNoise(...))`) for hand-inked double-nib variation:

```glsl
vec2 wobble = (1.0 - uSteadyLines)
  * (vec2(valueNoise(px * 0.045 / dpr), valueNoise(px * 0.045 / dpr + 9.0)) - 0.5)
  * 2.4 * dpr / uRes;
vec2 halfTex = 0.5 / uInnerRes;
vec4 edgeTap = 0.25 * (
  texture(uEdge, vUv + wobble + vec2( halfTex.x,  halfTex.y)) +
  texture(uEdge, vUv + wobble + vec2(-halfTex.x,  halfTex.y)) +
  texture(uEdge, vUv + wobble + vec2( halfTex.x, -halfTex.y)) +
  texture(uEdge, vUv + wobble + vec2(-halfTex.x, -halfTex.y))
);
float primaryStroke = smoothstep(0.30, 0.50, edgeTap.r);
#if QUALITY_TIER >= 2
  vec2 nibOffset = vec2(1.9, -1.4) * dpr / uRes;
  float secondStroke = smoothstep(0.30, 0.50, texture(uEdge, vUv + wobble * 1.7 + nibOffset).r)
                     * step(0.74, valueNoise(px * 0.011 / dpr + 3.0)) * 0.40;
  float strokeMask = max(primaryStroke, secondStroke);
#else
  float strokeMask = primaryStroke;
#endif
float nibPressure = mix(0.55, 0.95, valueNoise(px * 0.028 / dpr + edgeTap.g * 40.0));
col = mix(col, uInkColor, strokeMask * nibPressure * edgeTap.b);
```

### 3.3 Inverted-Hull Outlines (Smooth Normals + Clamped Screen Thickness)

Use when targeting low-tier hardware without G-buffer MRTs or for selective hero-character outlines. Always bake averaged smooth normals into `aSmoothNormal` (or vertex color/tangent channel) so hard-edged boxes do not split open at corners, and render with **front-face culling** (`THREE.BackSide` / `Cull Front` / `cull_front`).

```glsl
// GLSL ES 3.00 Vertex Shader (Three.js / WebGL2)
in vec3 position;
in vec3 aSmoothNormal; // Pre-averaged vertex normal; fallback to normal only on watertight smooth meshes
in vec4 aColor;        // .r = per-vertex outline weight (0 hides outline inside eyes/mouth)

uniform mat4 modelViewMatrix;
uniform mat4 projectionMatrix;
uniform vec2 uViewportSize;
uniform float uOutlinePx;     // Desired outline thickness in physical pixels (e.g. 2.0)
uniform float uMaxWorldWidth; // Clamp prevents giant silhouettes at extreme far distance

void main() {
  vec4 viewPos = modelViewMatrix * vec4(position, 1.0);
  vec4 clipPos = projectionMatrix * viewPos;
  vec3 viewNormal = normalize(mat3(modelViewMatrix) * aSmoothNormal);
  vec2 clipNormal = normalize((projectionMatrix * vec4(viewNormal, 0.0)).xy + vec2(1e-5));

  float pxWidth = uOutlinePx * aColor.r;
  vec2 ndcOffset = clipNormal * (pxWidth * 2.0 / uViewportSize);
  // Clamp clip-space scale so distant characters do not balloon into solid ink blobs
  float wScale = min(clipPos.w, uMaxWorldWidth * abs(projectionMatrix[1][1]));
  clipPos.xy += ndcOffset * wScale;
  gl_Position = clipPos;
}
```

- **Unity URP HLSL (`SH_ToonOutline`):** Replace `modelViewMatrix`/`projectionMatrix` with `TransformObjectToHClip(IN.positionOS.xyz)` and `TransformObjectToWorldNormal(IN.smoothNormalOS)` → `mul((float3x3)UNITY_MATRIX_VP, worldN).xy`; use `Cull Front`, `HLSLPROGRAM`, `#include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"`, and `half4` fragment output.
- **Godot 4 GDShader (`spatial`):** Set `render_mode cull_front, unshaded;` and expand `POSITION = PROJECTION_MATRIX * MODELVIEW_MATRIX * vec4(VERTEX, 1.0);` along `normalize((PROJECTION_MATRIX * vec4(mat3(MODELVIEW_MATRIX) * NORMAL, 0.0)).xy)` using `VIEWPORT_SIZE`.
- **WebGPU WGSL:** Multiply `clip_pos.xy += ndc_offset * w_scale;` and configure render pipeline `primitive.cullMode = 'front'`.

---

## 4. Depth-Dilated Occluded Hero Ghost Outline

*Brushwild provenance: `src/gfx/passes/post.js:160-171`.*

When the player ducks behind trees, walls, or cliffs, naive depth testing hides the character completely; naive single-sample depth comparison causes flickering halo edges when the world G-buffer runs at lower adaptive resolution than the native-DPR entity pass.

### Architecture
1. Render foreground characters into a native-DPR entity pass outputting two attachments:
   - `uEntColor`: premultiplied shaded character RGBA.
   - `uEntAux`: `r = heroLinearDepth`, `g = heroSilhouetteEdge (0..1)`, `b = ghostEnabledMask (1 for player/key interactables, 0 for generic props)`.
2. In the final composite pass, **dilate the lower-resolution scene G-buffer depth** across a 5-tap cross (`max` of center and `±1` G-buffer texel) so thin foreground edges never trigger false occlusion.
3. Compare `heroLinearDepth` against `dilatedSceneDepth + absBias + relBias * dilatedSceneDepth` (distance-proportional bias suppresses grazing-angle Z-fighting).
4. Where occluded (`hidden == 1.0`), composite only the crisp soft-ink ghost outline (`uEntAux.g * uEntAux.b`).

```glsl
// GLSL ES 3.00 Final Composite Fragment Snippet
vec4 ent = texture(uEntColor, vUv);
if (ent.a > 0.003) {
  vec4 aux = texture(uEntAux, vUv); // r=linearDepth, g=silhouetteMask, b=ghostFlag
  vec2 gbufTexel = 1.0 / uGbufRes;

  // 5-tap max depth dilation aligns sub-res scene G-buffer with native-DPR hero pass
  float sd = texture(uGbuf, vUv).z;
  sd = max(sd, texture(uGbuf, vUv + vec2( gbufTexel.x, 0.0)).z);
  sd = max(sd, texture(uGbuf, vUv + vec2(-gbufTexel.x, 0.0)).z);
  sd = max(sd, texture(uGbuf, vUv + vec2(0.0,  gbufTexel.y)).z);
  sd = max(sd, texture(uGbuf, vUv + vec2(0.0, -gbufTexel.y)).z);

  float occluded = step(sd + 0.05 + 0.006 * sd, aux.r);
  vec3 visibleComposite = col * (1.0 - ent.a) + ent.rgb; // premultiplied over
  vec3 ghostComposite = mix(col, uGhostInkColor, aux.g * aux.b * 0.80);
  col = mix(visibleComposite, ghostComposite, occluded);
}
```

- **WGSL / HLSL / GDShader porting:** Use `step(threshold, aux.r)` identically across all four dialects (note: in HLSL/WGSL reverse-Z hardware depth buffers, linearize both scene and entity depths into positive meters before applying `sd + 0.05 + 0.006 * sd`).
- **Accessibility note:** Ghost outlines preserve player spatial awareness behind canopy/architecture even on `QUALITY_TIER == 0`; never strip `ghostEnabledMask` during quality degradation.

---

## 5. Deferred Depth-Projected Ground Decals + 1-Draw 3-Mode Instanced VFX Uber-Shader

*Brushwild provenance: `src/gfx/passes/fx.js:16-105, 371-420`, `src/game/fx.ts:45-155`.*

Collapse billboards, slope-conforming combat telegraphs/ground rings, and velocity-aligned beams into **one instanced quad draw call** (`16` floats = `4 × vec4` per instance, zero custom decal geometry, zero Z-fighting).

### Instance Attribute Packing (`divisor = 1`)

| Attribute | Layout | Meaning |
|---|---|---|
| `iPosSize` (`vec4`) | `(worldX, worldY, worldZ, radius)` | Anchor position & base scale |
| `iParams` (`vec4`) | `(effectId, life01, seed, yawOrRollRad)` | Dispatch index, normalized age, random seed, angle |
| `iColor` (`vec4`) | `(r, g, b, alpha)` | Tint & opacity |
| `iMore` (`vec4`) | `(mode, aspect, animSteps, pitchRad)` | `mode`: `0` billboard, `1` ground decal, `2` axial beam |

### Vertex + Fragment Core (GLSL ES 3.00)

```glsl
// --- VERTEX SHADER (bufferless 4-vertex TRIANGLE_STRIP or shared quad) ---
#version 300 es
precision highp float;

layout(location = 0) in vec4 iPosSize;
layout(location = 1) in vec4 iParams;
layout(location = 2) in vec4 iColor;
layout(location = 3) in vec4 iMore;

uniform mat4 uViewProj;
uniform vec3 uCamPos, uCamRight, uCamUp;

out vec2 vUv;
out vec3 vWorldPos;
out float vCamDist;
flat out vec4 vPosSize, vParams, vColor, vMore;

vec2 rotate2D(vec2 p, float a) {
  float c = cos(a), s = sin(a);
  return vec2(c * p.x - s * p.y, s * p.x + c * p.y);
}

void main() {
  vec2 corner = vec2(float(gl_VertexID & 1), float(gl_VertexID >> 1)) * 2.0 - 1.0;
  float mode = iMore.x;
  vec3 wp;

  if (mode > 1.5) {
    // Mode 2: Axial / velocity-aligned beam billboard
    float cp = cos(iMore.w);
    vec3 axis = vec3(sin(iParams.w) * cp, sin(iMore.w), cos(iParams.w) * cp);
    vec3 side = cross(axis, uCamPos - iPosSize.xyz);
    side = (dot(side, side) > 1e-8) ? normalize(side) : uCamRight;
    wp = iPosSize.xyz + (side * corner.x + axis * (corner.y * iMore.y)) * iPosSize.w;
  } else if (mode > 0.5) {
    // Mode 1: Oversized horizontal proxy quad (1.35x) for deferred ground-decal projection
    vec2 localXZ = rotate2D(corner * vec2(1.35, 1.35 * iMore.y), iParams.w);
    wp = iPosSize.xyz + vec3(localXZ.x, 0.0, localXZ.y) * iPosSize.w;
  } else {
    // Mode 0: Camera-facing billboard
    vec2 localXY = rotate2D(corner * vec2(1.0, iMore.y), iParams.w);
    wp = iPosSize.xyz + (uCamRight * localXY.x + uCamUp * localXY.y) * iPosSize.w;
  }

  vUv = corner;
  vWorldPos = wp;
  vCamDist = length(wp - uCamPos);
  vPosSize = iPosSize; vParams = iParams; vColor = iColor; vMore = iMore;
  gl_Position = uViewProj * vec4(wp, 1.0);
}
```

```glsl
// --- FRAGMENT SHADER ---
#version 300 es
precision highp float;

in vec2 vUv;
in vec3 vWorldPos;
in float vCamDist;
flat in vec4 vPosSize, vParams, vColor, vMore;
out vec4 oColor;

uniform sampler2D uGbuf; // .z = linear scene depth along view ray
uniform vec2 uInvRes;
uniform vec3 uCamPos;
uniform float uDpr;
uniform float uSmoothAnim; // 1.0 when reduced-motion disables stepped-on-twos quantization

void main() {
  float sceneDist = texture(uGbuf, gl_FragCoord.xy * uInvRes).z;
  float softFade = clamp((sceneDist - vCamDist) * 1.6 + 0.7, 0.0, 1.0);
  vec2 uv = vUv;

  // Mode 1: Reconstruct scene surface position from linear depth -> slope-conforming decal
  if (vMore.x > 0.5 && vMore.x < 1.5) {
    vec3 rayDir = normalize(vWorldPos - uCamPos);
    vec3 surfacePos = uCamPos + rayDir * sceneDist;
    vec2 deltaXZ = surfacePos.xz - vPosSize.xz;

    // Vertical projection slab prevents decals bleeding onto overhead bridges or cliffs
    if (abs(surfacePos.y - vPosSize.y) > 0.9 + 0.6 * length(deltaXZ)) {
      discard;
    }
    float c = cos(vParams.w), s = sin(vParams.w);
    // Inverse-rotate into decal local space (note: swap .xz/.y -> .xy/.z in Unreal Z-up HLSL)
    uv = vec2(c * deltaXZ.x + s * deltaXZ.y, -s * deltaXZ.x + c * deltaXZ.y)
       / (vPosSize.w * vec2(1.0, max(vMore.y, 1e-4)));
    if (max(abs(uv.x), abs(uv.y)) > 1.0) {
      discard;
    }
    softFade = 1.0;
  }
  if (softFade <= 0.001) discard;

  // Screen-consistent anti-aliased stroke width via fwidth(uv), clamped for grazing slopes
  vec2 fw = min(fwidth(uv) * uDpr, vec2(0.12));
  float px = min(length(fw) * 0.70, 0.09);

  // Optional stepped-on-twos lifetime quantization (disabled under uSmoothAnim)
  float steps = max(vMore.z * 12.0, 2.0);
  float life = mix(floor(vParams.y * steps) / steps, vParams.y, uSmoothAnim);

  // Example procedural AoE telegraph ring (effectId == 0): crisp ink ring + inner fill
  float r = length(uv);
  float outerDist = abs(r - mix(0.25, 0.92, life));
  float stroke = 1.0 - smoothstep(1.1 * px, 2.1 * px, outerDist);
  float fill = (1.0 - smoothstep(-px, px, r - 0.92)) * (0.22 * (1.0 - life));

  float alpha = clamp(max(stroke, fill) * vColor.a * softFade, 0.0, 1.0);
  if (alpha < 0.01) discard;
  oColor = vec4(vColor.rgb * alpha, alpha); // premultiplied alpha
}
```

### Multi-Dialect Instanced Uber-Shader Notes
- **Three.js:** Use `InstancedBufferGeometry` backed by a 4-vertex quad + `InstancedBufferAttribute` (`setUsage(THREE.DynamicDrawUsage)`), updating only `instanceCount` each frame with zero array reallocations.
- **WGSL:** Bind a storage buffer `array<FxInstance>` indexed by `@builtin(instance_index)` and `@builtin(vertex_index)`; `fwidth(uv)` works identically.
- **Unity URP (HLSL):** Use `Graphics.DrawMeshInstancedProcedural` + `StructuredBuffer<FxInstance>` (`SV_InstanceID`), reconstruct `surfacePos` from `_CameraDepthTexture` (`ComputeWorldSpacePosition`), and use `clip()` in place of `discard`.
- **Godot 4 (GDShader):** Pack into `MultiMeshInstance3D` (`INSTANCE_CUSTOM` + `COLOR`) and sample `hint_depth_texture` to reconstruct world position via `INV_PROJECTION_MATRIX` and `INV_VIEW_MATRIX`.

---

## 6. Paper-as-Light / Hue-Shifted Pigment Shadows + Non-Black Contact AO

*Brushwild provenance: `src/gfx/glsl/pencil.js:84-105`, `src/gfx/glsl/lighting.js:75-104`, `src/gfx/passes/world.js:32-67`.*

Multiplying stylized albedos by flat gray/black (`albedo * shadow`) produces muddy shadows and kills visual vibrancy. Instead, treat the **warm paper surface as the brightest value** and shift shadow hues chromatically:

1. **Paper-as-Light Energy Model:** Key light and local point-light pools *reduce* pigment `cover` and `shade` rather than adding HDR bloom, exposing bare paper on lit planes and pools of light.
2. **Hue-Shifted Pigment Shadow (`computeShadowPigment`):**
   - Measure chroma saturation `sat = (maxC - minC) / max(maxC, 1e-3)`.
   - Compute warmth indicator `warm = clamp((r - b) * 2.4 - max(g - r, 0.0) * 6.0, 0.0, 1.0)`.
   - Neutral/desaturated colors shift toward **cool slate-blue** (`vec3(0.50, 0.55, 0.69)`).
   - Warm saturated colors deepen quadratically and shift toward **terracotta/brick** (`vec3(0.74, 0.33, 0.24)`).
   - Night lighting shifts unlit pigments toward **cool indigo** (`vec3(0.16, 0.20, 0.50)`).
3. **2-Band Stepped Terminator (No Fake `pow(NdotL, ...)` Specular):** Use wrap-diffuse `i = clamp((dot(N, L) + wrap) / (1.0 + wrap), 0.0, 1.0) * shadow` fed into two crisp `smoothstep` bands. If specular highlights are ever required, compute true view-dependent half-vector `H = normalize(L + V)` with Schlick Fresnel `F0` — never `pow(NdotL, k)`.
4. **Non-Black Contact AO + Tier-0 Analytical Sphere Shadows:** Compute grounded contact occlusion as a horizontal disc × vertical slab around dynamic entities (`MAX_CASTERS <= 24`, staying well below static-lint heavy-loop thresholds) and feed it into `shade` so contact shadows inherit the hue-shifted pigment tint instead of black circles.

```glsl
// GLSL ES 3.00 — Paper-as-Light, Hue-Shifted Shadow, Non-Black Contact AO & Tier-0 Sphere Shadow
#define MAX_CASTERS 24

uniform vec3 uSunDir;
uniform vec3 uPaperColor;        // e.g. vec3(0.91, 0.89, 0.83)
uniform vec3 uCoolShadowTint;    // e.g. vec3(0.50, 0.55, 0.69)
uniform vec3 uWarmShadowAnchor;  // e.g. vec3(0.74, 0.33, 0.24)
uniform vec3 uNightIndigo;       // e.g. vec3(0.16, 0.20, 0.50)
uniform float uNightFactor;      // 0..1
uniform vec4 uCasters[MAX_CASTERS]; // xyz = center, w = radius
uniform int uCasterCount;

vec3 computeShadowPigment(vec3 baseRgb) {
  float hi = max(baseRgb.r, max(baseRgb.g, baseRgb.b));
  float lo = min(baseRgb.r, min(baseRgb.g, baseRgb.b));
  float sat = (hi - lo) / max(hi, 1e-3);
  vec3 deepened = mix(baseRgb, baseRgb * baseRgb * 1.15, 0.62);
  float warm = clamp((baseRgb.r - baseRgb.b) * 2.4 - max(baseRgb.g - baseRgb.r, 0.0) * 6.0, 0.0, 1.0);
  deepened = mix(deepened, uWarmShadowAnchor * (0.62 + 0.45 * hi), warm * 0.50);
  float ownHueWeight = mix(smoothstep(0.12, 0.34, sat), smoothstep(0.30, 0.55, sat), warm);
  return mix(uCoolShadowTint, deepened, ownHueWeight);
}

// Analytical soft ray-sphere shadow (0 extra shadow-map passes for Tier-0 mobile)
float analyticalSphereShadow(vec3 worldPos, vec3 lightDir, vec4 sphere, float softness) {
  vec3 oc = worldPos - sphere.xyz;
  float b = dot(oc, lightDir);
  float c = dot(oc, oc) - sphere.w * sphere.w;
  float h = b * b - c;
  return (b > 0.0) ? step(-1e-4, c) : smoothstep(0.0, 1.0, h * softness / min(b, -1e-4));
}

// Non-black contact AO fed into the chromatic shade channel (swap .xz/.y -> .xy/.z in Unreal Z-up!)
float entityContactAo(vec3 worldPos) {
  float occ = 0.0;
  int count = min(uCasterCount, MAX_CASTERS);
  for (int i = 0; i < MAX_CASTERS; i++) {
    if (i >= count) break;
    vec4 c = uCasters[i];
    float radial = 1.0 - smoothstep(0.35 * c.w, 1.15 * c.w, length(worldPos.xz - c.xz));
    float vertical = 1.0 - smoothstep(0.0, 1.30 * c.w, abs(worldPos.y - (c.y - c.w)));
    occ = max(occ, radial * vertical);
  }
  return 1.0 - occ; // 1 = unoccluded, 0 = full contact occlusion
}

vec3 shadePaperPigment(vec3 baseRgb, float baseCover, vec3 N, float shadow, float contactAo, float localLightPool, float wrap) {
  float ndl = dot(N, uSunDir);
  float irradiance = clamp((ndl + wrap) / (1.0 + wrap), 0.0, 1.0) * shadow;
  float litBand = 0.45 * smoothstep(0.015, 0.075, irradiance)
                + 0.55 * smoothstep(0.30, 0.38, irradiance);

  // Contact AO merges into shade -> hue-shifted shadow pigment, never pure black
  float shade = max(1.0 - litBand, (1.0 - contactAo) * 0.85);
  shade *= (1.0 - localLightPool);

  // Paper-as-light: strong direct light and local light pools thin pigment coverage
  float facingSun = smoothstep(0.55, 0.95, ndl) * (1.0 - shade);
  float cover = baseCover * (1.0 - 0.28 * facingSun) * (1.0 - 0.88 * localLightPool);

  vec3 pigment = mix(baseRgb, mix(uNightIndigo * 1.15, baseRgb * vec3(0.62, 0.72, 0.95), 0.42), uNightFactor * (1.0 - localLightPool));
  vec3 laid = mix(uPaperColor, pigment, clamp(cover, 0.0, 1.0));
  return laid * mix(vec3(1.0), computeShadowPigment(pigment), clamp(shade, 0.0, 1.0));
}
```

- **WGSL / HLSL / GDShader porting:** Keep `MAX_CASTERS <= 24` as a compile-time constant so drivers unroll cleanly without dynamic register spills; replace `mix` with `lerp` in HLSL and `clamp(x, 0.0, 1.0)` with `saturate(x)` in WGSL/HLSL.

---

## 7. `QUALITY_TIER` Degradation & Three.js `onBeforeCompile` Discipline

### 7.1 Compile-Time `QUALITY_TIER` Shader Ladder

Compile shaders with a static `#define QUALITY_TIER` (`0`, `1`, or `2`) matched to the adaptive governor in [realtime-3d-profiling-and-budgets.md](../../performance-engineer/references/realtime-3d-profiling-and-budgets.md). Never put runtime `if (uQuality == ...)` around expensive inner noise loops — branch elimination at compile time trims registers and boosts GPU occupancy.

| Feature | `QUALITY_TIER 2` (High) | `QUALITY_TIER 1` (Medium) | `QUALITY_TIER 0` (Low / Thermal Fallback) |
|---|---|---|---|
| **Paper-space hatching** | Dual-basis crossfade + 2-octave tooth + shadow cross-hatch | Single held basis (skip B crossfade) + 1-octave tooth | Disabled or pre-baked 1-tap tileable grain LUT |
| **Outlines** | G-buffer ink + 2×2 wobble + stochastic double stroke | G-buffer ink, 1-tap un-wobbled (or inverted hull on heroes only) | Hero inverted hull / essential silhouette only |
| **Occluded hero ghost** | Enabled (native DPR + 5-tap depth dilation) | Enabled (essential gameplay readability) | Enabled (essential gameplay readability) |
| **Shadows & AO** | Shadow map (`2048` @ 60 Hz) + chromatic contact AO | Throttled shadow map (`1024` @ 20–30 Hz) + contact AO | Zero shadow map → analytical sphere / 1-draw blob + contact AO |
| **Instanced VFX** | Full 3-mode + `fwidth` strokes + stepped animation | Full 3-mode + `fwidth` strokes (reduced decorative cap) | Essential telegraphs/decals preserved; decorative sparks culled |

### 7.2 Three.js `onBeforeCompile` & `customProgramCacheKey` Discipline

When injecting NPR hatching, pigment shadows, or contact AO into Three.js built-in materials (`MeshStandardMaterial`, `MeshLambertMaterial`, `MeshToonMaterial`), follow four non-negotiable rules:

1. **Always set a deterministic `customProgramCacheKey`:** Three.js caches compiled WebGL programs by material type + `customProgramCacheKey()`. Omitting `customProgramCacheKey` when using `onBeforeCompile` causes **silent shader cache collisions** (unrelated materials inherit your patched fragment shader) or breaks shader deduplication across clones. Include hook ID, schema version, and every compile-time `#define` / `QUALITY_TIER`!
2. **Guard every `#include` string replacement:** Assert that the target `#include <...>` chunk exists before patching so a Three.js minor upgrade fails fast instead of silently emitting an unpatched shader.
3. **Never clone materials per entity for dynamic state:** Store uniform handles on `material.userData.nprUniforms` and mutate `.value` in place (or pass per-instance state via `InstancedBufferAttribute`).
4. **Never trigger per-frame `material.needsUpdate = true`:** Switch `QUALITY_TIER` only on discrete governor tier transitions (never continuously), and warm up tier variants incrementally (1 shader/frame) to prevent compile hitches.

```ts
import * as THREE from 'three';

export interface NprPatchOptions {
  qualityTier: 0 | 1 | 2;
  enableHatching: boolean;
  paperColor: THREE.Color;
  coolShadowTint: THREE.Color;
}

function replaceChunkOrThrow(source: string, anchor: string, replacement: string, label: string): string {
  if (!source.includes(anchor)) {
    throw new Error(`[NPR onBeforeCompile] Missing Three.js chunk "${anchor}" in ${label}`);
  }
  return source.replace(anchor, replacement);
}

export function applyNprPigmentPatch(material: THREE.MeshLambertMaterial, opts: NprPatchOptions): void {
  const cacheKey = `npr-pigment-v1:q${opts.qualityTier}:h${opts.enableHatching ? 1 : 0}`;

  // Shared mutable uniform holders updated in-place each frame (zero allocation, zero recompile)
  const uniforms = {
    uPaperColor: { value: opts.paperColor.clone() },
    uCoolShadowTint: { value: opts.coolShadowTint.clone() },
    uPaperAnchor: { value: new THREE.Vector3() },
  };
  material.userData.nprUniforms = uniforms;

  // MANDATORY: Deterministic cache key prevents program collisions & redundant recompiles
  material.customProgramCacheKey = () => cacheKey;

  material.onBeforeCompile = (shader) => {
    shader.defines = {
      ...(shader.defines ?? {}),
      QUALITY_TIER: opts.qualityTier,
      USE_NPR_HATCHING: opts.enableHatching ? 1 : 0,
    };
    Object.assign(shader.uniforms, uniforms);

    shader.fragmentShader = replaceChunkOrThrow(
      shader.fragmentShader,
      '#include <common>',
      /* glsl */ `
        #include <common>
        uniform vec3 uPaperColor;
        uniform vec3 uCoolShadowTint;
        uniform vec3 uPaperAnchor;
      `,
      `${cacheKey}:fragment:common`,
    );

    shader.fragmentShader = replaceChunkOrThrow(
      shader.fragmentShader,
      '#include <dithering_fragment>',
      /* glsl */ `
        // Hue-shifted pigment lift: blend deep shadow toward cool slate instead of black
        float lumaVal = dot(gl_FragColor.rgb, vec3(0.2126, 0.7152, 0.0722));
        float shadowMask = 1.0 - smoothstep(0.08, 0.35, lumaVal);
        gl_FragColor.rgb = mix(gl_FragColor.rgb, gl_FragColor.rgb * uCoolShadowTint + uPaperColor * 0.05, shadowMask * 0.65);
        #include <dithering_fragment>
      `,
      `${cacheKey}:fragment:dithering`,
    );
  };
  material.needsUpdate = true;
}
```

### Verification Checklist (Schema v2)
- [ ] Run `python3 scripts/art-direction/validate-shaders.py <shader-dir>` — zero `HIGH`/`CRITICAL` findings; confirm zero `FRAGMENT_HEAVY_LOOP`, zero URP `fixed`/`CGPROGRAM`, zero Unreal `.xz` bugs, and valid `customProgramCacheKey` on every `onBeforeCompile`.
- [ ] Capture grayscale value check (`uDebugMode = 1` or luminance conversion) verifying silhouettes, occluded hero ghost outlines, and AoE telegraphs remain legible without color.
- [ ] Verify `uSteadyLines = 1.0` / `uSmoothAnim = 1.0` disables stroke boil, outline wobble, and stepped quantization under reduced-motion settings.
- [ ] Profile actual target hardware across `QUALITY_TIER 0/1/2` per [realtime-3d-profiling-and-budgets.md](../../performance-engineer/references/realtime-3d-profiling-and-budgets.md); record any untested device/GPU timings as `UNVERIFIED`.
