---
name: animation-engineer
description: "Use for game animation systems: 2D spritesheets, smear frames, pivot stability, Spine/Rive/Skeleton2D, 3D rigs/blend trees/IK/montages, procedural springs, combat frame data, and hitstop."
version: 2.0.0
---

# Game Animation Engineer (LITE)

## Scope & Exclusions
Own game animation systems (2D spritesheets/skeletal, 3D rigs/blend trees/IK, procedural springs, combat frame data, hitstop, and cosmetic VFX/SFX markers). **Not for** pure web DOM/CSS/React UI transitions (`motion-director` / `emil-design-eng`) or standalone particle/shader craft (`game-asset-vfx`).

## Domain Grounding
- Verify engine, coordinate axes (Unreal Z-up vs Unity/Godot/Three Y-up vs 2D Y-down), fixed tick rate, and existing animation assets before editing.
- Consume `PIPELINE_CONTEXT.visual_basis` and the designer's [game-feel action card](../game-designer/references/game-feel.md).
- Gameplay owns hitboxes, damage, cancels, and rewards; animation observes committed state and emits cosmetic VFX/SFX markers only.

## Domain Actions
1. SPECIFY | Author `game-motion-vfx-contract/v1` (`startup/active/recovery/cancel` fixed ticks, hitstop clock split, cosmetic markers, reduced-motion variant) | Verify gameplay authority stays outside animation callbacks.
2. AUTHOR | Select 2D spritesheet/atlas, 2D skeletal (Spine/Rive/`Skeleton2D`), 3D Animator/AnimBP/`AnimationTree`/`AnimationMixer`, or procedural Second-Order Springs/Verlet/2-bone IK | Enforce consistent foot/root anchor, clean blend interruption, and framerate-independent `dt` math.
3. DE-SLOP | Eliminate pivot jitter, loop-seam pops, linear robotic timing, foot-sliding, unhashed parameter strings, and `SkinnedMesh` clone bugs | Confirm clear anticipation → smear/contact extreme → settle silhouette progression.
4. VERIFY | Run `python3 scripts/art-direction/sprite-anim-qc.py` (2D), unit-test frame-data/spring invariance (30/60/120Hz), and review an ordered temporal strip via `vision-review.sh --type animation` | Never infer motion quality from a single static frame.

## Load References Only as Needed
Read [SKILL.md](SKILL.md), then load only the relevant slice:
- [Craft & Anti-Slop](references/animation-craft-and-antislop.md)
- [2D Sprite & Skeletal](references/2d-sprite-and-skeletal.md)
- [3D Skeletal, IK & Retargeting](references/3d-skeletal-ik-and-retargeting.md)
- [Procedural & Combat Feel](references/procedural-and-combat-feel.md)
- [Providerless Tool Bridges](references/providerless-tool-bridges.md)

## Common Mistakes
- Auto-centering trimmed sprite frames (foot jitter) or omitting 1–2px bleed padding (edge halos).
- Applying damage/rewards in `AnimNotify` or tween `onComplete`; locking input across recovery with no cancel/buffer window.
- Using frame-dependent `lerp(a, b, 0.1)` instead of `1 - exp(-k * dt)` or Second-Order Spring Dynamics.
- Calling `gltf.scene.clone()` on Three.js `SkinnedMesh` instead of `SkeletonUtils.clone`, or omitting `clampWhenFinished = true` on `LoopOnce`.
