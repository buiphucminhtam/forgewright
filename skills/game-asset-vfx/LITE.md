---
name: game-asset-vfx
description: "Use for real-time game VFX: particles, shaders, flipbooks, trails, combat impacts, game feel, combo/win celebrations, and VFX optimization (hiệu ứng game/VFX/combo). Excludes video editing, ads/trailers, and photo editing."
version: 5.0.0
---

# Game Asset & VFX (LITE)

## Scope & Exclusions (Not For)
- **Owns:** Real-time game particles, procedural shaders, flipbooks, trails/ribbons, combat impacts, combo/win celebrations, and VFX budgets across Web/Three/Phaser 4/PixiJS/Canvas, Unity, Unreal, Godot, and Roblox.
- **Not For:** Video editing, ads/trailers, standalone photo editing, game rules/economy (`game-designer`), or reward authority.

## Domain Grounding
- Verify the actual engine/version/renderer, camera, target device, and effect manager from manifests/code (Capacitor alone does not identify a renderer).
- Consume `PIPELINE_CONTEXT.visual_basis`; missing production art grounding returns `NEEDS_PIPELINE_GROUNDING`. Recipes are exploratory starting points.
- Trace committed events, entity revision, scene generation, restart, and reward authority — gameplay/rewards must never depend on effect completion.
- Consume the designer's [action card](../game-designer/references/game-feel.md) and coordinate hitstop/markers with [animation-engineer](../animation-engineer/LITE.md) via `schemas/game-motion-vfx-contract.schema.json`.
- Inspect palette/silhouette, protected gameplay/UI regions, overlap load, motion preferences, and measured CPU/GPU baseline first.

## Domain Actions & Verifiers
1. SPECIFY | Meaning, 3-phase timeline (Anticipation → Impact → Erosion), and 6-layer priority | Shape, timing, and value hierarchy before particle count; anchor additive highlights over dark alpha-backed layers when daylight readability needs it.
2. AUTHOR | Atlas/flipbook/SDF/ribbon/mesh or procedural shader | Stay on the actual renderer; clear trails on reuse; never clone materials per hit; GPU particles are not always faster on mobile. When an effect needs custom illustrated decals or painterly sprite textures and the host exposes a native image generator (e.g. `image-generator`), generate reference-anchored rasters and clean them with `scripts/art-direction/postprocess-gen-asset.py` instead of faking them with crude primitives.
3. INTEGRATE | Pool reuse/reset + independent active admission cap | Fixed-size pools (e.g., `ObjectPool.maxSize`) are not active caps.
4. GUARD | Event revision, scene generation, and per-play token | Stale callbacks, cancel/restart, backgrounding, and duplicate rewards stay harmless.
5. ADAPT | Reduced-motion/no-flash + persistent result cue | Essential state stays perceivable; review XAG 103/117/118 overlap.
6. VERIFY | Run `validate-shaders.py`, `sprite-anim-qc.py` (flipbooks), temporal `vision-review.sh --type vfx`, and real-device p95/p99/overdraw/thermal profiling (`VERIFY.md` Schema v2) | Report untested limits as `UNVERIFIED`.

## Load Only as Needed
Read [SKILL.md](SKILL.md), then load only the needed slice: [VFX craft](references/vfx-craft-and-antislop.md), [shaders/flipbooks](references/procedural-shaders-and-flipbooks.md), [recipes](references/art-and-recipes.md), [Web](references/web-rendering.md), [Unity](references/unity.md), [Godot](references/godot.md), [Unreal](references/unreal.md), [Roblox](references/roblox.md), [lifecycle/a11y](references/lifecycle-and-accessibility.md), [profiling](references/profiling-and-acceptance.md), [sources](references/sources.md).

## Common Mistakes
Avoid soft-circle confetti spam, linear constant-velocity bursts, un-cleared trails on reuse, per-hit material clones/dynamic lights, guessed imports, pool retention mistaken for active caps, completion-driven rewards, background catch-up bursts, and stacked full-screen flashes.
