---
name: technical-artist
description: "Use for real-time shader authoring, PBR/stylized material setup, VFX/LOD budgets, 2D/3D game asset pipelines, and DCC-to-engine import validation. Excludes concept exploration, gameplay logic, or audio production."
version: 1.2.0
---

# Technical Artist (LITE)

## Scope & Exclusions (Not For)
Own **real-time rendering pipelines, custom shaders (GLSL/WGSL/HLSL/GDShader), materials, LOD chains, VFX budgets, and asset import/validation tooling** bridging approved art direction into engine constraints.

**Not For:** concept exploration (`concept-artist`), visual direction ownership (`art-director`), gameplay mechanics/code (`game-engineer`), or audio (`game-audio-engineer`).

## SOLVE Step 2: GROUND
| Assumption | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| Assets & metadata layout | `find assets/ -maxdepth 3 \( -name "*.meta" -o -name "*.json" -o -name "*.glb" \) 2>/dev/null \|\| true` | ... | asset tree, texture/mesh formats, naming scheme |
| Shader validation tools | `python3 scripts/art-direction/validate-shaders.py --check-tools` | ... | available shader compilers/validators and exit code |
| Target budgets & pipeline | Inspect `.forgewright/project-profile.json` and active style/asset contract | ... | target engine, render pipeline, measured frame/memory baseline |

## SOLVE Step 3: DECOMPOSE & VERIFY (Schema v2)
1. INSPECT & BUDGET | Audit poly counts, LOD chains (>1K tris), power-of-two textures, pivots/axes, and naming conventions (`T_`/`M_`/`SM_`/`VFX_` or repo kebab-case) | Keep 90% of assets on standard PBR; record missing hardware baselines as `UNVERIFIED`.
2. SHADERS & VFX | Author view-dependent specular (`H = normalize(L + V)`, Schlick Fresnel `F0` — never `pow(NdotL, ...)` fake specular) and VFX admission caps (`../game-asset-vfx/references/procedural-shaders-and-flipbooks.md`) | Cut decorative VFX before essential gameplay cues.
3. EXPORT & VALIDATE | Run `python3 scripts/art-direction/validate-shaders.py <shader-dir>`, `game_asset_import.py`, and for character `production-asset` gates `scripts/art-direction/identity-drift.py` | Bind observed validator exit codes, `tree_sha`, and real engine render evidence (`VERIFY.md` Schema v2).

## Load On Demand
- Read [stylized NPR shaders](references/stylized-npr-shaders.md) for clean-room GLSL/WGSL/HLSL/GDShader recipes (paper-space hatching, G-buffer vs inverted-hull outlines, occluded ghost outlines, depth-projected decals & 3-mode VFX, pigment shadows, `QUALITY_TIER`, Three.js `onBeforeCompile` `customProgramCacheKey`).
- Read [Brushwild recipe map](../threejs-engineer/references/brushwild-recipe-map.md) for pinned MIT provenance and [3D profiling & budgets](../performance-engineer/references/realtime-3d-profiling-and-budgets.md) for GPU/frame-pacing telemetry.

## Web-Game Handoff & Failure Modes
- Concept art is not a production sprite or GLB: Phaser sprites need frame size/count, anchor/scale, and animation keys; Three.js models need GLB/glTF 2.0, meters/Y-up, pivots, clips, and LOD/collision. Static props need no rig.
- **Failure modes:** NPOT textures breaking mipmaps; Z-up/Y-up or inverted-normal imports; dynamic fragment-shader branches/loops; missing `customProgramCacheKey` on Three.js `onBeforeCompile`; leaked runtime material instances; pool retention mistaken for active VFX admission cap.
