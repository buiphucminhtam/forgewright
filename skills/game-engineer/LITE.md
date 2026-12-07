---
name: game-engineer
description: "Use for cross-engine gameplay systems, engine routing, frame-rate independent loops, object pooling, collision architecture, and done handoffs across Phaser, Three.js, Unity, Unreal, Godot, and Roblox. Excludes GDD design and art direction."
version: 1.1.0
---

# Game Engineer (LITE)

## Scope & Exclusions (Not For)
- **Owns:** Engine selection, frame-rate independent loops, entity pooling, collision sweep hygiene, and `done` handoffs across Phaser, Three.js, Unity, Unreal, Godot, and Roblox.
- **Not For:** GDD/economy design (`game-designer`), art direction (`art-director`), or VFX authoring (`game-asset-vfx`).

## Domain Grounding & Engine Selection
- Inspect `package.json`, engine manifests (`project.godot`, `ProjectSettings/`, `*.uproject`), and `.forgewright/project-profile.json` to confirm the installed engine/version.
- New 2D web games use `phaser4-engineer`; 3D uses `threejs-engineer` (lightweight custom WebGL2/WebGPU is an explicit option when zero-dep/bundle or specialized shader pipelines warrant it — never force engine rewrites). Preserve existing package pins (`phaser3-engineer` for v3). Pass `--game-engine phaser4|threejs|phaser3` to the router; a missing/disabled specialist is an error, never silent substitution.
- Load on demand: [web3d-optimization-and-batching.md](../threejs-engineer/references/web3d-optimization-and-batching.md), [voxel-and-mobile-perf-kit.md](../threejs-engineer/references/voxel-and-mobile-perf-kit.md), [phaser4-perf-kit.md](../phaser4-engineer/references/phaser4-perf-kit.md), [game-juice-recipes.md](../game-designer/references/game-juice-recipes.md), and [game-store-compliance-2027.md](../_shared/protocols/game-store-compliance-2027.md).

## Game Studio Control Plane
Follow `../_shared/protocols/game-studio-pipeline.md`. Require an **implementation-ready handoff** (design, ADRs, path ownership, budgets, tests, rollback) before production edits, and close with a **done handoff** mapping acceptance criteria to `VERIFY.md` Schema v2 evidence. Apply engine role lenses locally unless delegation is requested.

## Domain Actions & Verifiers
1. INTEGRATE | Apply delta once for manual integration; keep engine physics APIs in native units (Arcade velocity = px/s) | Test invariant displacement at 30/60/120 Hz.
2. POOL | Pre-allocate reusable object pools for high-frequency entities; disable/reset bodies on recycle | Verify zero per-shot allocations and clean body reuse.
3. HARNESS | Use spatial hashing/broadphase sweeps instead of O(n^2) loops; unsubscribe input/scene listeners on teardown | Verify build, unit/simulation checks (`VERIFY.md` Schema v2), and `dev-run.sh --role <role> -- <cmd>` lease cleanup ([ADR-010](../../docs/adr/ADR-010-runtime-lifecycle-guard.md)).

```typescript
import Phaser from 'phaser';

export class ProjectileManager {
  private group: Phaser.Physics.Arcade.Group;
  constructor(scene: Phaser.Scene) {
    this.group = scene.physics.add.group({
      classType: Phaser.Physics.Arcade.Image,
      defaultKey: 'bullet-texture',
      maxSize: 50,
      runChildUpdate: true
    });
  }
  public fireBullet(x: number, y: number, speed: number) {
    const bullet = this.group.get(x, y) as Phaser.Physics.Arcade.Image | null;
    if (bullet) {
      bullet.enableBody(true, x, y, true, true);
      bullet.setVelocityY(-speed);
    }
  }
  public update() {
    this.group.getChildren().forEach((object) => {
      const bullet = object as Phaser.Physics.Arcade.Image;
      if (bullet.active && bullet.y < 0) bullet.disableBody(true, true);
    });
  }
}
```
*Arcade API example only; rendered collisions and device frame time require real engine tests.*

## Common Mistakes
- **Double-delta velocity scaling**, **per-frame allocations (GC spikes)**, **dangling scene/input listeners**.
