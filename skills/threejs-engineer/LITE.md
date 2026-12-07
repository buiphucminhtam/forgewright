---
name: threejs-engineer
description: "Use when building Three.js browser games or interactive 3D scenes, camera/input systems, custom shaders, GLB/glTF asset loading, or WebGL2/WebGPU lifecycle optimizations. Excludes 2D Phaser games, Unity/Unreal, or GDD authorship."
version: 2.2.0
---

# Three.js Engineer (LITE)

## Scope & Exclusions (Not For)
Own **Three.js 3D browser rendering, scene/camera/input wiring, GLB/glTF loading, shaders, and GPU resource lifecycle**.

**Not For:** 2D browser games (`phaser4-engineer`), native engines (`unity-engineer`/`unreal-engineer`/`godot-engineer`), or designing core game mechanics (`game-designer`).

## SOLVE Step 2: GROUND
| Material assumption | Check | Result | Script-produced evidence |
|---|---|---|---|
| Engine & toolchain pins | Inspect `package.json`/lockfile (preserve existing pins; fixture uses Three 0.183.2) | ... | verified Three.js version and build/test scripts |
| Rendering & target context | Inspect canvas, renderer, camera, input, asset ownership, and named hardware budgets | ... | inspected renderer, camera, input, and target budget context |
| Studio handoff & visual basis | Read Visual Basis/Style DNA, screen wireframes, character/env/UI concepts, and asset IDs | ... | verified handoff refs and accepted contract IDs |

## SOLVE Step 3: DECOMPOSE & VERIFY (Schema v2)
1. RULES | Keep serializable simulation outside rendering; apply elapsed `dt` once (match project architecture, no forced ECS).
2. PRESENT | Align coordinates, frustum, and responsive aspect; GLB/glTF uses consistent meters/Y-up/pivots/clips/LOD; load and animate before claiming integration.
3. INPUT & UI | Menus gate camera/keyboard/pointer-lock and restore focus; reuse existing UI or [UI handoff](../ui-designer/references/game-ui-kit.md) (no forced React/world-space HUD). For feel changes follow the [action card](../game-designer/references/game-feel.md).
4. VERIFY | Run lowest-layer simulation/import tests + live browser checks via `runGameTest`/`createGameBrowser` (`VERIFY.md` Schema v2 `tree_sha`/rendered evidence); counters alone do not prove GPU bytes or mobile FPS (mark unmeasured budgets `UNVERIFIED`).
5. CLEANUP & RUNTIME | Cancel loops/listeners/loaders; dispose owned geometry/material/texture/mixer once after final use (preserve borrowed assets). Launch long-running servers via `bash scripts/runtime/dev-run.sh --role <role> -- <command>` and close with the runtime ledger ([ADR-010](../../docs/adr/ADR-010-runtime-lifecycle-guard.md)).

## Load On Demand
- Web3D batching/shadows/governor/FBO/zero-GC & custom WebGL2/WebGPU rubric: [web3d-optimization-and-batching.md](references/web3d-optimization-and-batching.md) (use lightweight custom WebGL2/WebGPU only when zero-dep/bundle size or specialized shader pipelines warrant it; never force an engine rewrite).
- Streaming, clipmaps, frustum/spatial culling, hysteresis LOD & 3D IK: [procedural-worlds-and-streaming.md](references/procedural-worlds-and-streaming.md); provenance map: [brushwild-recipe-map.md](references/brushwild-recipe-map.md).
- Voxel greedy meshing + 4-corner AO, `KTX2`/Basis, `InstancedMesh`/`BatchedMesh`, VAO leak disposer (`<= 8` VAOs), and bundle caps: [voxel-and-mobile-perf-kit.md](references/voxel-and-mobile-perf-kit.md); feel/audio/haptics: [game-juice-recipes.md](../game-designer/references/game-juice-recipes.md).

## Failure Modes
WebGL1 NPOT dogma applied to WebGL2 (`r163+`); uncancelled `requestAnimationFrame`/late loaders; disposing shared/borrowed textures; missing reduced-motion vs low-quality separation; claiming FPS without target hardware measurement.
