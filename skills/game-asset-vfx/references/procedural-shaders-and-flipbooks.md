# Procedural VFX Shaders & Flipbook Primitives

Procedural SDF, polar-coordinate, noise-erosion, and flipbook shaders produce razor-sharp, resolution-independent VFX with tiny memory footprints. Always run `python3 scripts/art-direction/validate-shaders.py` after authoring shaders.

---

## 1. Cross-Engine Dialect Quick Map

| Concept | WebGL2 / Three.js (GLSL) | WebGPU (WGSL) | Godot 4 (GDShader) | Unity URP (HLSL) | Unreal 5 (HLSL) |
|---|---|---|---|---|---|
| Fragment UVs | `vUv` | `in.uv` | `UV` | `input.uv` | `GetDefaultSceneTextureUV` / `TexCoord` |
| Texture sample | `texture(uTex, uv)` | `textureSample(t, s, uv)` | `texture(u_tex, UV)` | `SAMPLE_TEXTURE2D(t, s, uv)` | `Texture2DSample(t, s, uv)` |
| Fractional part | `fract(x)` | `fract(x)` | `fract(x)` | `frac(x)` | `frac(x)` |
| Linear blend | `mix(a, b, t)` | `mix(a, b, t)` | `mix(a, b, t)` | `lerp(a, b, t)` | `lerp(a, b, t)` |
| Discard pixel | `discard;` | `discard;` | `discard;` | `clip(val);` | `clip(val);` |
| Time uniform | `uniform float uTime;` | `uniforms.time` | `TIME` | `_Time.y` | `View.GameTime` |

---

## 2. Recipe 1: Noise Erosion / Alpha Dissolve with Emissive Burn Edge (GLSL 300 es)

Replaces abrupt particle pop-out and handles death/spawn dissolves cleanly. Note: the burn edge strictly sits inside surviving pixels (`clipVal >= 0`), never discarded by `discard`/`clip`.

```glsl
#version 300 es
precision highp float;

in vec2 vUv;
out vec4 fragColor;

uniform sampler2D uBaseTex;
uniform sampler2D uNoiseTex;
uniform float uProgress;   // 0.0 = solid, 1.0 = fully eroded
uniform float uEdgeWidth;  // e.g. 0.06
uniform vec3 uEdgeColor;   // HDR-calibrated burn tint

void main() {
  vec4 baseCol = texture(uBaseTex, vUv);
  float noise = texture(uNoiseTex, vUv).r;
  float diff = noise - uProgress;
  if (diff < 0.0 || baseCol.a < 0.01) {
    discard;
  }
  float edgeBand = 1.0 - smoothstep(0.0, max(uEdgeWidth, 0.0001), diff);
  float edgeActive = step(0.001, uProgress) * step(uProgress, 0.999);
  vec3 finalRgb = mix(baseCol.rgb, uEdgeColor, edgeBand * edgeActive);
  fragColor = vec4(finalRgb, baseCol.a);
}
```

---

## 3. Recipe 2: Analytical 2D SDF Slash Arc & Expanding AOE Shockwave (GLSL 300 es)

Zero texture required — crisp silhouette at any camera zoom for melee swings, shockwave rings, and boss AoE telegraphs.

```glsl
#version 300 es
precision highp float;

in vec2 vUv;
out vec4 fragColor;

uniform float uProgress;   // 0..1 normalized lifetime
uniform float uArcHalfRad; // e.g. 1.15 rad (~130 deg total swing)
uniform float uThickness;  // e.g. 0.14
uniform vec3 uCoreColor;
uniform vec3 uEdgeColor;

void main() {
  vec2 p = vUv * 2.0 - 1.0;
  float r = length(p);
  float ang = atan(p.y, p.x); // -PI..PI

  // Tapered arc mask along angle + radial band
  float sweepCenter = mix(-uArcHalfRad, uArcHalfRad, uProgress);
  float angDist = abs(ang - sweepCenter);
  float angularMask = 1.0 - smoothstep(uArcHalfRad * 0.45, uArcHalfRad, angDist);

  float targetRadius = mix(0.45, 0.85, uProgress);
  float bandWidth = uThickness * (1.0 - 0.6 * uProgress) * angularMask;
  float radialDist = abs(r - targetRadius);
  // Multiply by angularMask and guard bandWidth > 0 so no 360-degree hairline ring leaks behind the swing
  float alpha = (1.0 - smoothstep(bandWidth * 0.35, max(bandWidth, 0.001), radialDist));
  alpha *= angularMask * step(0.001, bandWidth) * (1.0 - smoothstep(0.75, 1.0, uProgress));

  float core = (1.0 - smoothstep(0.0, max(bandWidth * 0.4, 0.001), radialDist)) * angularMask;
  vec3 col = mix(uEdgeColor, uCoreColor, core);
  fragColor = vec4(col * alpha, alpha); // Premultiplied alpha prevents additive blowout
}
```

---

## 4. Recipe 3: Polar Coordinates Vortex / Radial Shockwave (O(1), Zero Fragment Loops)

Converts Cartesian UVs `(x, y)` to `(angle01, radius)` for swirling portals, charge-up telegraphs, and radial speed bursts without expensive pixel loops:

```glsl
vec2 toPolar(vec2 uv) {
  vec2 centered = uv * 2.0 - 1.0;
  float radius = length(centered);
  float angle01 = atan(centered.y, centered.x) / 6.2831853 + 0.5;
  return vec2(angle01, radius);
}
// Twist by radius and scroll inward (anticipation charge) or outward (explosion burst):
// vec2 polar = toPolar(vUv);
// vec2 sampleUv = vec2(fract(polar.x + polar.y * uTwist), polar.y - uTime * uScrollSpeed);
```
> **Seam Tip:** Because `atan` wraps from `1.0` back to `0.0`, either use a horizontally tileable seamless noise texture or compute explicit derivatives (`textureGrad`) to prevent the 1-pixel mipmap seam along `-X`.

---

## 5. Recipe 4: Flipbook Sub-UV Frame Blending + Color-Ramp LUT

Smoothly interpolates between adjacent flipbook cells (`4×4`, `8×8`) so a 16-frame smoke/fire sheet plays smoothly even during hitstop slow-motion, while driving color-over-life via a 1D gradient ramp instead of baking fixed colors into RGBA sheets:

```glsl
vec4 sampleFlipbookBlended(sampler2D sheet, vec2 uv, vec2 grid, float progress01) {
  float totalFrames = grid.x * grid.y;
  float f = clamp(progress01, 0.0, 0.9999) * (totalFrames - 1.0);
  float idx0 = floor(f);
  float idx1 = min(idx0 + 1.0, totalFrames - 1.0);
  float blend = fract(f);

  // Top-to-bottom row ordering: for WebGL default flipY=true (bottom-left UV origin),
  // invert row index via (grid.y - 1.0 - row). For top-left UV engines (WebGPU/DX/Godot/Unreal), use row directly.
  vec2 cell0 = vec2(mod(idx0, grid.x), (grid.y - 1.0) - floor(idx0 / grid.x));
  vec2 cell1 = vec2(mod(idx1, grid.x), (grid.y - 1.0) - floor(idx1 / grid.x));
  vec2 uv0 = (uv + cell0) / grid;
  vec2 uv1 = (uv + cell1) / grid;

  return mix(texture(sheet, uv0), texture(sheet, uv1), blend);
}
// Map grayscale mask intensity `m = sample.r` through a 1D LUT color ramp:
// vec3 tinted = texture(uColorRampLut, vec2(m, 0.5)).rgb;
```

---

## 6. Recipe 5: Soft-Particle Depth Fade & Screen-Space Distortion

- **Soft-Particle Depth Fade:** Compare scene linear depth against particle fragment linear depth: `float fade = saturate((sceneDepth - particleDepth) / max(uFadeDistance, 0.001)); alpha *= fade;`. Eliminates ugly razor-hard intersections where explosion/smoke cards clip into floors and walls.
- **Screen-Space Heat/Impact Refraction:** Perturb screen UVs slightly by a scrolling normal/ripple texture (`screenUv + normal.xy * uDistortionStrength * mask`), clamp UVs inside `[0, 1]`, and disable/zero `uDistortionStrength` under `reduced_motion` or low-spec mobile tiers (extra screen copy pass costs bandwidth!).

---

## 7. Recipe 6: Zero-Allocation Hit-Flash & Fresnel Shield (Per-Instance Uniforms)

- **Hit-Flash:** Drive a single `uHitFlash` scalar (`0..1`) via per-instance attribute / `MaterialPropertyBlock` (Unity) / `instance uniform` (Godot 4) / `CustomPrimitiveData` (Unreal) — **never allocate a new material on every hit**.
- **Fresnel Rim / Energy Shield:** `float fresnel = pow(1.0 - max(dot(normalize(N), normalize(V)), 0.0), uPower);` paired with intersection depth highlight and scrolling hex/Voronoi pattern for readable shields.
