---
name: 3d-spatial-engineer
description: "Use for 3D spatial layouts, scene-graph coordinate transforms, greybox blockouts, culling volumes, static batching, and LOD optimization across 3D game engines."
version: 1.0.0
---

# 3D Spatial Engineer (LITE)

## Scope & Exclusions
Own 3D scene hierarchy, coordinate-space math, spatial metrics/blockouts, culling, and LOD budgets. **Not for** 2D UI layout (`ui-designer`), shader/VFX authoring (`technical-artist` / `game-asset-vfx`), skeletal rigging (`animation-engineer`), or gameplay progression (`game-designer`).

## SOLVE Step 2: GROUND
| Assumption | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| Target engine & coordinate convention | Inspect engine project manifest (Unity Y-up LHS, Godot Y-up RHS, Unreal Z-up LHS, Three.js Y-up RHS) | ... | Recorded engine type, axis handedness, and unit scale |
| Scene assets, prefabs, and metrics exist | List scene/prefab directories and level metric docs | ... | Verified asset paths and humanoid/camera metrics |
| Draw-call & LOD budget targets | Read project performance contract or profiler capture | ... | Cited target platform budget or `UNVERIFIED` |

## SOLVE Step 3: DECOMPOSE
Format: `n. ACTION | TARGET | CHECK`

1. BLOCKOUT | Construct primitive spatial layout aligned to project character/camera metrics (default humanoid reference 1.75m, door 2.2m, corridor 3.0m) | Verify clearance, sightlines, and traversal in target camera.
2. TRANSFORMS | Recompute parent-child transforms via inverse parent matrix ($T'_L = T_G^{-1} \cdot T_{world}$) on reparenting | Confirm world-space position/rotation/scale stay invariant.
3. OPTIMIZE | Configure frustum/occlusion culling, mesh/material batching, and LOD screen-size cutoffs | Measure draw-call count and frame time before/after in engine profiler or headless scene check.

## Common Mistakes & Verifiers
- **Matrix Order Mismatch:** Keep clip projection order aligned to engine column/row-major convention ($V_{clip} = M_{proj} \cdot M_{view} \cdot M_{model} \cdot V_{local}$).
- **Disjointed Scene Graph:** Reparenting without inverse-parent recalculation snaps children to wrong world offsets.
- **Draw-Call Fragmentation:** Splitting shared geometry into unique materials breaks instancing/batching; atlas shared surfaces.
- **Unverified Performance Claims:** Never claim FPS/draw-call gains without observed profiler or engine test output (`UNVERIFIED` otherwise).
