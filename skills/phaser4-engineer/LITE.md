---
name: phaser4-engineer
description: Use when building Phaser 4 2D browser games, sprite animations, Beam renderer effects, scene input, physics, or lifecycle; excludes legacy Phaser 3 pins (phaser3-engineer) and 3D WebGL (threejs-engineer).
version: 1.1.0
---

# Phaser 4 Engineer (LITE)

## Scope & Exclusions (Not For)
- **Owns:** Phaser 4 (`phaser@4.x`, reference pin `4.2.1`) 2D browser games, thin Scenes, Arcade/Matter physics, sprite-atlas animation, Beam renderer Filters/RenderNodes, input mapping, and shutdown cleanup.
- **Not For:** Existing Phaser 3 projects (`phaser3-engineer` — do not auto-upgrade), 3D WebGL (`threejs-engineer`), or GDD/art direction (`game-designer`, `art-director`).

## Domain Actions & Verifiers
1. GROUND | Inspect `package.json`/lockfile, camera/input, and studio handoff | Compile against the actual Phaser 4 pin (`4.2.1`); never assume v3 snippets work in v4.
2. DECOMPOSE | Keep serializable gameplay state outside thin Scenes | Map screens/states to approved wireframes, Style DNA, UI components, and asset IDs; prototypes cannot certify production art.
3. IMPLEMENT | Arcade integrates velocity (do not multiply by delta twice); reset pooled bodies; menus own focus | Load trimmed atlases (`this.load.atlas`/`aseprite`) with locked foot anchors + 1–2px bleed; guard `this.anims.exists(key)`; never grant rewards inside `ANIMATION_COMPLETE` or tweens.
4. VFX & PERF | Pool emitters with active caps; use Phaser 4 RenderNode/Filters and [phaser4-perf-kit.md](references/phaser4-perf-kit.md) (`SpriteGPULayer`/`TilemapGPULayer`, `<= 2.0` DPR, `<= 8/20 MB` bundle) | Pair with [animation-engineer](../animation-engineer/LITE.md), [game-asset-vfx](../game-asset-vfx/LITE.md), and [juice recipes](../game-designer/references/game-juice-recipes.md).
5. FEEL & VERIFY | Consume the [action card](../game-designer/references/game-feel.md); verify pointer mapping after resize, raw elapsed pacing (not smoothed delta), exact listener/timer cleanup on `SHUTDOWN`, `python3 scripts/art-direction/sprite-anim-qc.py` for sprites, and `runGameTest`/`createGameBrowser` under the admission governor | Record `VERIFY.md` Schema v2 evidence; missing telemetry or cleanup proof stays `UNVERIFIED`.
