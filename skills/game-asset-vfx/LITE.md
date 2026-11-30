---
name: game-asset-vfx
description: >
  Real-time game VFX: particles, procedural VFX shaders, flipbooks, slash
  trails/ribbons, decals, combat impacts, game feel, combo feedback, level-win
  celebration, environment animation and VFX optimization; hiệu ứng game, hiệu
  ứng VFX, hiệu ứng chiêu thức, cảm giác thao tác, hiệu ứng combo, ăn mừng
  thắng màn, hoạt ảnh môi trường, tối ưu VFX. Excludes video editing, video
  ads/trailers and standalone image/photo editing.
version: 5.0.0
---

# Game Asset & VFX (LITE)

## Domain grounding

- Verify the actual engine/version/renderer, camera, target device and existing
  effect manager from project files. Capacitor alone does not identify a renderer.
- Consume `PIPELINE_CONTEXT.visual_basis`; missing production art grounding
  returns `NEEDS_PIPELINE_GROUNDING`. Recipes are exploratory starting points.
- Trace committed events, board/entity revision, scene generation, restart and
  reward authority. Gameplay/reward must not depend on effect completion.
- Consume the designer's [action card](../game-designer/references/game-feel.md)
  and coordinate combat markers/hitstop with [animation-engineer](../animation-engineer/LITE.md)
  via `schemas/game-motion-vfx-contract.schema.json`.
- Inspect palette/silhouette, protected board/UI areas, overlapping effects,
  motion preferences and measured CPU/GPU baseline before selecting technology.

## Domain actions

1. SPECIFY | effect meaning, 3-phase timeline (Anticipation → Impact → Erosion) and 6-layer priority | shape, timing and value hierarchy before particle count; anchor additive highlights on dark alpha-backed layers when daylight readability requires it.
2. AUTHOR | select atlas/flipbook/SDF/ribbon/mesh or procedural shader | stay with the actual renderer; clear trails on reuse; never allocate materials per hit; GPU particles are not always faster on mobile.
3. INTEGRATE | reuse/reset plus independent active admission cap | fixed-size collection or `Unity ObjectPool.maxSize` is not an active cap.
4. GUARD | event revision, scene generation and per-play token | stale callbacks, cancellation, restart, background and duplicate reward remain harmless.
5. ADAPT | reduced-motion/no-flash treatment and persistent result cue | essential information remains perceivable; review XAG 103/117/118 combined overlap.
6. VERIFY | run `validate-shaders.py`, `sprite-anim-qc.py` (flipbooks), temporal `vision-review.sh --type vfx`, and real-device p95/p99/overdraw/thermal profiling | proposed counts/ms are unbenchmarked; report untested limits as `UNVERIFIED`.

## Load only as needed

Read [SKILL.md](SKILL.md), then load only the needed slice:
[VFX craft & anti-slop](references/vfx-craft-and-antislop.md),
[procedural shaders & flipbooks](references/procedural-shaders-and-flipbooks.md),
[puzzle & combat recipes](references/art-and-recipes.md),
[Web/Three/Phaser 4/PixiJS/Canvas](references/web-rendering.md),
[Unity](references/unity.md), [Godot](references/godot.md),
[Unreal](references/unreal.md), [Roblox](references/roblox.md),
[lifecycle/accessibility](references/lifecycle-and-accessibility.md),
[profiling/acceptance](references/profiling-and-acceptance.md),
[sources](references/sources.md).

## Common mistakes

Avoid soft-circle confetti spam, linear constant-velocity bursts, un-cleared
trails on pool reuse, per-hit material clones/dynamic lights, guessed `@shared`
imports, pool-retention limits mistaken for active caps, completion-driven
rewards, background catch-up bursts and stacked full-screen flashes.
