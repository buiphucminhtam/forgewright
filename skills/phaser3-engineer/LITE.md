---
name: phaser3-engineer
description: "Use when maintaining existing Phaser 3 HTML5 games: TypeScript scenes, Arcade/Matter physics, sprite animations, object pooling, and WebGL/Canvas pipelines. Excludes new 2D browser projects (phaser4-engineer) and 3D WebGL (threejs-engineer)."
version: 2.0.0
---

# Phaser 3 Engineer (LITE)

## Scope & Exclusions (Not For)
- **Owns:** Maintaining existing Phaser 3 (`phaser@3.x`) scenes, TypeScript architecture, Arcade/Matter physics, asset loaders, sprite animations, and object pools.
- **Not For:** New 2D web games (`phaser4-engineer`), 3D WebGL (`threejs-engineer`), or GDD/art direction (`game-designer`, `art-director`). Do not auto-upgrade v3 to v4 without explicit approval.

## Domain Grounding
- Read `package.json` / lockfile to confirm the pinned Phaser 3 version (`phaser@^3.x`), bundler, and test scripts.
- Inspect scene registry, `Phaser.Types.Core.GameConfig` (scale mode, physics, pixelArt), asset paths, and existing event buses.

## Domain Actions & Verifiers
1. AUDIT | `GameConfig`, asset preload paths, and scene lifecycles | Confirm relative asset paths resolve cleanly, animations check `this.anims.exists(key)`, and no circular scene references exist.
2. CONSTRUCT | Separate pure gameplay rules from thin Phaser Scenes | Keep Arcade velocities in native px/s (never multiply Arcade velocity by delta); use delta once for manual updates.
3. POOL | Pre-allocate `Phaser.Physics.Arcade.Group` pools with `maxSize` | Reset bodies via `enableBody(true, x, y, true, true)` and recycle with `disableBody(true, true)` (not just `killAndHide`).
4. CLEANUP & VERIFY | Remove exact keyboard, pointer, and event-bus listeners on `shutdown` | Run `tsc --noEmit`, build/unit/lifecycle tests, and browser playtest smoke checks with `VERIFY.md` Schema v2 evidence. Manage dev servers via `bash scripts/runtime/dev-run.sh --role <role> -- <cmd>` ([ADR-010](../../docs/adr/ADR-010-runtime-lifecycle-guard.md)).

## Common Mistakes
- **Dangling Listeners:** Leaving `this.input.keyboard.on(...)` or global event listeners bound across scene restarts, firing duplicate handlers.
- **Zombie Physics Bodies:** Calling `killAndHide()` without `disableBody(true, true)`, leaving invisible active hitboxes.
- **Per-Frame Sprite Allocation:** Spawning sprites in `update()` instead of recycling pooled Groups, triggering GC stutter.
