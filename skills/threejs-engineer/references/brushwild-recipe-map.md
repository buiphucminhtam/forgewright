# Brushwild (`kevintngo/procedural-rpg`) Recipe Map

`kevintngo/procedural-rpg` ("Brushwild", live at `https://kevintngo.github.io/procedural-rpg/`)
is an MIT-licensed, zero-3D-dependency WebGL2 procedural open-world ARPG built
around a 4-pass dual-resolution MRT pipeline (~5–14 draw calls/frame) with
headless deterministic world/dungeon generation and stylized colored-pencil NPR
rendering. Use it as a **technique catalog and architecture study** — never as
a drop-in engine replacement.

- **Repository:** `https://github.com/kevintngo/procedural-rpg`
- **Pinned commit (`main`):** `941a4008cf7bc64f50de5932458c148a7cbf927d`
  (2026-11-25, *"No faint box around the cyborg's head"*). Deployed `gh-pages`
  bundle audited at `3268e90d95e64f78daedb03f3460b0e1a4f39e5d`. Cite the pinned
  commit in any recipe card or ADR and re-audit before moving the pin.
- **License & attribution:** MIT (`LICENSE:1-21`, `Copyright (c) 2026 kevintngo`).
  - **Default workflow — Clean-room recipe extraction:** Re-implement the
    portable math and architecture in strict TypeScript / target shader dialect
    (matching the `skills/game-asset-vfx/references/glsl-studies-recipe-map.md`
    precedent) while fixing Brushwild's known simulation/GC shortcuts. This
    carries zero downstream license-propagation friction while honoring OSS
    provenance.
  - **If copying or closely adapting verbatim code/shaders:** Preserve
    `Copyright (c) 2026 kevintngo` and the MIT permission notice in the file
    header and project `THIRD_PARTY_NOTICES.md`.
- **Measured footprint (at `3268e90`, for scale context only — not a universal
  target):** `assets/index-*.js` 557.7 KB raw / 184.7 KB gzip (engine + world/
  dungeon gen + shaders + UI; zero 3D/math/physics/audio npm deps; runtime deps
  are `preact`, `@preact/signals`, and 3 font packs), lazy `audio-*.js` 23.4 KB
  raw / 8.7 KB gzip.

## Explicit Exclusions (Do NOT Copy)

1. **Bundled fonts (`@fontsource/*`, `README.md:193`):** Licensed under SIL OFL
   (distinct from MIT). Never copy font files or font packs from Brushwild.
2. **Baked binary art assets (`public/static/cyborg-head.bin` 794 KB,
   `public/static/cyborg-head.jpg` 61.7 KB):** Project-specific baked head
   volume and cubemap strip. Extract only the *narrow-band R8 `TEXTURE_3D` +
   cubemap* rendering technique; never copy the binaries.
3. **Full-screen raymarched SDF world & entity engine
   (`src/gfx/passes/world.js`, `src/gfx/glsl/terrain.js`,
   `src/gfx/passes/entities.js`):** Purpose-built for a zero-asset shader RPG.
   Incompatible with standard glTF, skinned meshes, PBR asset pipelines, and
   Three.js / Godot / Unity scene graphs; enforces a ~108 m view ceiling
   (`WORLD.VIEW = 108`), `PROP_HMAX` height envelope, and 1-prop-per-4 m-cell
   packing. Never replace a rasterized triangle scene graph with it.
4. **Monolithic 32-prop `switch` & hardcoded SDF bodies
   (`src/world/props.js:14-895`, `src/gfx/archetypes/humanoid.js`,
   `critters.js`, `missiles.js`):** Bespoke art code with GPU branch
   divergence; do not copy as generic game assets.
5. **Non-scalable simulation & GC shortcuts:** Brushwild uses `O(N^2)` monster
   separation (`src/game/systems/ai.ts:111-116`, safe only at
   `MAX_MONSTERS = 26`), variable-`dt` simulation (`src/game/game.ts:206`),
   synchronous main-thread chunk generation (~3 ms/chunk), and minor per-frame
   array allocations (`src/core/math.js:19-29`, `camera.js:41-86`,
   `view.ts:67,82,153-154`, `renderer.js:143,194,204`). Always substitute the
   O(1) spatial hash, fixed-timestep accumulator, and zero-GC scratch-pool
   recipes below.
6. **ARPG domain & browser-DOM art utilities (`src/game/content/`, `rules/`,
   `save/`, `systems/`, `ui/App.tsx`, `panels.tsx`, `skilltree.tsx`,
   `ui/art.ts:416-441`):** Tightly coupled to Brushwild's RPG mechanics;
   `ui/art.ts` depends on hidden DOM `SVGPathElement.getPointAtLength` and is
   not a headless utility.

## Portable Technique Map (11 Techniques)

All 11 entries below were verified at commit
`941a4008cf7bc64f50de5932458c148a7cbf927d`.

| # | Need | Brushwild source (`file:line`) | Portable technique | Target engines | Do-not-copy / adaptation rules |
|---|---|---|---|---|---|
| 1 | Adaptive resolution without CPU-bound thrashing | `src/gfx/renderer.js:43-47, 71-125` | Async `EXT_disjoint_timer_query_webgl2` GPU timer driving render scale (`0.45–1.5x`) + CPU EMA fallback with **Futility Guard** (`futile >= 2` snaps scale back and holds 30 intervals when downscaling fails to cut frame time) | Three.js, WebGL2, WebGPU, Unity, Godot | Do not assume timer-query availability (Safari/mobile webviews often omit it); pair with rolling `Float32Array` p95 window + 45 s thermal recovery hysteresis. See [web3d-optimization-and-batching.md](web3d-optimization-and-batching.md) & [realtime-3d-profiling-and-budgets.md](../../performance-engineer/references/realtime-3d-profiling-and-budgets.md). |
| 2 | Cheap heavy background + crisp foreground/UI | `src/gfx/renderer.js:33-37, 57-69`, `src/gfx/passes/post.js:60-71` | **Dual-Resolution FBO Split** (world pass at adaptive `0.45–1.0x`, entities/FX/composite at native DPR capped `<= 2`) + **bilateral depth-aware upsample** (4% relative depth clamp prevents stroke/color bleed across silhouettes) | WebGL2, WebGPU, Three.js (`WebGLRenderTarget` / `EffectComposer`), Unity, Godot | Do not copy SDF world pass; apply the dual-res split to rasterized opaque world + foreground/character passes. Verify `EXT_color_buffer_half_float` / float FBO support before requesting `RGBA16F`. See [web3d-optimization-and-batching.md](web3d-optimization-and-batching.md). |
| 3 | Non-swimming stylized hatching / pencil shading | `src/gfx/renderer.js:141-190`, `src/gfx/glsl/pencil.js:28-82` | **Zero-Swim Paper-Space Hatching**: snap world anchor (`uPaperAnchor`) to 64 m grid, project onto a held camera basis (`uPaperRight/Up/Fwd`), crossfade (`uPaperMix`) only when camera turns `> 0.3 rad` or rests `> 0.3 s`, and compute `log2(viewDepth)` nested power-of-2 stroke LOD (`pencilLod`) | GLSL ES 3.00, WGSL, HLSL, GDShader, Three.js `onBeforeCompile` | Do not hardcode Brushwild's cream-paper palette unless approved by Art Director; costs 2x hatch evaluation only during brief `0.2–0.45 s` turn crossfades. See [stylized-npr-shaders.md](../../technical-artist/references/stylized-npr-shaders.md). |
| 4 | Single-draw particles + slope-conforming ground telegraphs | `src/gfx/passes/fx.js:16-105, 371-420`, `src/game/fx.ts:45-155` | **3-Mode Single-Draw Instanced VFX Uber-Shader** (camera billboard, deferred depth-projected ground decal reconstructing world pos from scene depth, axial velocity beam) with `fwidth(uv)` screen-consistent strokes and pooled typed-array instance staging | WebGL2, Three.js (`InstancedBufferGeometry`), WebGPU, Godot, Unity | Requires a readable linear scene-depth texture for ground decals; keep bounded active cap and in-place swap/compaction without per-particle heap objects. See [stylized-npr-shaders.md](../../technical-artist/references/stylized-npr-shaders.md) & [web-rendering.md](../../game-asset-vfx/references/web-rendering.md). |
| 5 | Constant-VRAM open-world streaming + fast biome noise | `src/gfx/worldTextures.js:4-77`, `src/world/worldgen.js:165-176`, `src/world/world.js:18-50` | **Toroidal Rolling Clipmap Textures** (`gl.REPEAT` + nearest-first budgeted `texSubImage2D`, `budget = 2` chunks/frame, burst on teleport) + **Coarse-to-Fine Climate Interpolation** (`9x9` grid bilinearly interpolated across `32x32` chunk, ~10x fewer noise evals) | WebGL2, WebGPU, Three.js (`DataTexture` + sub-tex upload), Godot, Unity | Do not copy main-thread synchronous chunk gen for heavy worlds (move generation off-thread/worker if `> 2 ms`/chunk); pair with mesh clipmaps or chunked terrain + LRU GPU disposal instead of SDF raymarch. See [procedural-worlds-and-streaming.md](procedural-worlds-and-streaming.md). |
| 6 | Zero-shadow-map soft shadows on Tier-0 mobile | `src/gfx/glsl/lighting.js:98-104`, `src/gfx/passes/world.js:32-49`, `src/game/view.ts:78-83` | **Analytical Ray-Sphere Soft Shadows** (`sphereShadow`) + **flat disc contact AO** (`casterContact`) for top `N <= 24` nearest dynamic casters with zero extra shadow render passes | Three.js (`onBeforeCompile` + `customProgramCacheKey`), WebGL2, WebGPU, Godot, Unity | Strictly cap active caster loop (`N <= 24`) to bound fragment ALU on mobile tile GPUs; combine with 1-draw `BlobShadowBatch` on ultra-low tiers. See [web3d-optimization-and-batching.md](web3d-optimization-and-batching.md). |
| 7 | Clean stylized ink outlines + behind-wall hero readability | `src/gfx/glsl/common.js:101-112`, `src/gfx/passes/post.js:6-46, 147-171` | **G-Buffer Ink Outlines** (4-neighbor depth crease + `family(id)` material-group silhouette to suppress water/ground seams + octahedral normal fold `1 - dot` + 2x2 wobbled double stroke) + **depth-dilated occluded hero ghost outline** | Three.js, WebGL2, WebGPU, Godot, Unity | Works identically on rasterized triangle G-buffers; do not copy SDF-only normal/depth generation. Keep `family(id)` table project-specific. See [stylized-npr-shaders.md](../../technical-artist/references/stylized-npr-shaders.md). |
| 8 | Eliminate frame-1 compile stutter + shrink GLSL bundle | `src/gfx/renderer.js:97-103`, `tools/vite-plugin-glsl-slim.ts:1-24`, `src/gfx/shaderlib.js:1-43` | **Incremental Per-Frame Shader Warmup** (1 archetype/material per frame post-boot) + **Deduplicated `#include` Assembler** + **Build-Time Vite GLSL Whitespace Stripper** | Any Vite + WebGL2 / Three.js / WebGPU project | Preserve `#` preprocessor lines and newlines in the whitespace stripper so GLSL error line directives remain valid; verify `customProgramCacheKey` on Three.js `onBeforeCompile` hooks. See [web3d-optimization-and-batching.md](web3d-optimization-and-batching.md). |
| 9 | Zero-VDOM 3D nameplates & damage numbers | `src/ui/plates.ts:17-215` | **Imperative Pooled DOM Nameplates/Floaters** driven via `translate3d` / `scaleX`, **250 ms throttled HUD bounding-rect cache**, and vertical **AABB stacking** to avoid HUD/label overlap | Any Web 3D engine (Three.js, Babylon, WebGL2/WebGPU) + React / Preact / Vue / Vanilla | Never run `getBoundingClientRect()` inside the 60 Hz frame loop; throttle HUD measurement and clean up all pooled DOM nodes + `ResizeObserver` on unmount/dispose. See [web3d-optimization-and-batching.md](web3d-optimization-and-batching.md). |
| 10 | Stylized frame-stepped motion, accessibility & analytic 3D IK | `src/game/view.ts:46-49`, `src/gfx/archetypes/cyborg.js:15-63, 85-93, 113-120` | **Stepped-on-Twos Animation** (12 Hz pose / 6 Hz boil) with WCAG/reduced-motion opt-outs (`smoothFigures`, `steadyLines`), **Analytic 2-Bone 3D IK**, and **Narrow-Band R8 `TEXTURE_3D` SDF + Cubemap** hybrid | Stylized 3D games across Three.js, WebGL2/WebGPU, Unity, Godot | Never tie reduced-motion toggles to low-graphics quality tiers; never copy `cyborg-head.bin/.jpg`. Keep analytic IK zero-GC with pole-vector bend control. See [procedural-worlds-and-streaming.md](procedural-worlds-and-streaming.md). |
| 11 | Fast unit-testable, Worker-ready world/dungeon gen | `src/world/dungeon.js:24-219`, `src/core/rng.js:1-59`, `src/engine/rng.ts:1-58` | **Headless Deterministic World/Dungeon Architecture** (`core/rng <- world <- gfx <- game` one-way boundary, Murmur3/mulberry32/FNV-1a RNG, Prim-MST + loops + BFS boss/hoard dungeon emitting identical chunk schema) | All JS/TS engines (and conceptual blueprint for C#/GDScript/C++) | Enforce zero DOM/WebGL imports inside `core/` and `world/` via lint/unit tests; replace Brushwild's variable-`dt` loop and `O(N^2)` separation with fixed-timestep accumulator and spatial hash. See [procedural-worlds-and-streaming.md](procedural-worlds-and-streaming.md). |

## Porting & Verification Rules

1. **Extract clean-room first; never blind-copy.** Port the algorithm into the
   project's existing engine and strict TypeScript / shader architecture rather
   than importing Brushwild's SDF world renderer or RPG domain code.
2. **Fix known Brushwild runtime limits during adaptation.** Replace variable
   `dt` with a fixed-timestep accumulator + render interpolation, replace
   `O(N^2)` neighbor loops with an O(1) spatial hash grid, and eliminate
   per-frame vector/array allocations using pre-allocated scratch buffers.
3. **Adapt shader dialect & cache keys.** When porting GLSL ES 3.00 patterns to
   Three.js `onBeforeCompile`, always set a deterministic
   `material.customProgramCacheKey`; for WGSL / HLSL / GDShader dialect
   differences (`mod` vs `fmod`, `fract` vs `frac`, column-major `mat2`/`mat3`),
   follow [procedural-shaders-and-flipbooks.md](../../game-asset-vfx/references/procedural-shaders-and-flipbooks.md).
4. **Validate statically and measure on target hardware.** Run
   `python3 scripts/art-direction/validate-shaders.py` on standalone and inline
   `.glsl.js`/`.ts` shaders. Brushwild's bundle size and frame times come from
   its bespoke SDF shader scene and are **not** evidence for a glTF/Three.js
   project; mark unmeasured target-device GPU/FPS budgets `UNVERIFIED` until
   profiled on representative hardware.
