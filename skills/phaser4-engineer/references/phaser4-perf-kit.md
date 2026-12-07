---
title: Phaser 4 & 2D Mobile Performance Engineering Kit
status: active
owner: Phaser 4 and Performance maintainers
scope: Phaser 4.2.1 RenderNode batching, SpriteGPULayer/TilemapGPULayer, PixiJS v8 parity, DPR/GC caps, lifecycle teardown, and portal bundle gates
last_reviewed: 2026-12-07
canonical: true
---

# Phaser 4 & 2D Mobile Performance Engineering Kit

Load on demand when optimizing 2D browser/mobile games (`phaser@4.2.1` or `pixijs@8.x`). Always measure real draw calls, frame P95/P99, and 10-minute heap delta on representative devices before claiming budget compliance.

---

## 1. Phaser 4 RenderNode Architecture & Unified Filters

- **Render Nodes replace v3 Pipelines:** Phaser 4 isolates WebGL state inside `RenderNode` passes (`BatchHandler`, `BatchHandlerQuadSingle`), preventing mask/FX state corruption and automating WebGL context-loss recovery.
- **Unified Filters:** Apply Phaser 4 Filters cleanly instead of mixing legacy Phaser 3 `PostFXPipeline` classes or nested geometry masks. Keep full-screen blur/glow passes disabled or optional on low-tier mobile presets.
- **Texture Atlas Discipline:** Pack sprites into `<= 2048x2048` WebP or KTX2 atlases with `1-2px` extruded bleed padding so shared-atlas draws stay inside a single batch. Alternating textures, blend modes, or text objects interleaved between sprites splits batches.

---

## 2. Static GPU Batch Layers (`SpriteGPULayer` / `TilemapGPULayer`) vs PixiJS v8

| Engine Feature | Best Workload | Critical Allocation / Mutation Rule |
|---|---|---|
| **Phaser 4 `SpriteGPULayer`** | Dense static/tweened sprites, background props, large bullet/particle fields (up to ~1M quads in 1 draw call) | Data lives in a static GPU buffer. Never splice/add/remove items every frame (forces full buffer re-upload); hide pooled entries by setting scale to `0`. |
| **Phaser 4 `TilemapGPULayer`** | Large tilemaps (`up to 4096x4096` tiles) using one tileset | Renders layer in a single draw call; avoid per-tile alpha/tint jitter that forces dynamic CPU rebuilds. |
| **PixiJS v8 `ParticleContainer`** | Pure PixiJS 2D particle/sprite streams | Partition `dynamicProperties` (`position`, `rotation`) from static `texture`/`uvs`/`color` so unchanged attributes skip GPU upload. |

---

## 3. Draw-Call, DPR, GC-Zero & Lifecycle Budgets

| Metric | Mobile Target | Guardrail |
|---|---|---|
| **Draw calls** | `<= 25-60` | Group HUD text into BitmapText or a dedicated overlay layer; never interleave DOM/Text between board sprites. |
| **DPR cap** | `<= 2.0` (`Math.min(dpr, 2)`) | Avoid `3x` Retina/Android fill-rate burn; expose 30/60 FPS cap option for battery/thermal health. |
| **Hot-loop GC** | `0` per-frame allocations | Pre-allocate sprite/particle pools, reuse `Phaser.Math.Vector2` scratch objects, avoid `.filter()`/`.map()`/`[]` inside `update()`. |
| **10-min Heap Delta** | `<= 5 MB` | Register exact listener functions and call `off()` + `anims`/timer/tween cleanup inside `Phaser.Scenes.Events.SHUTDOWN`. |
| **Bundle Payload** | `<= 5 MB` init / `<= 8 MB` Poki; `<= 20 MB` CrazyGames & mobile | Lazy-load secondary mode assets and non-critical audio banks after first playable frame (`< 1.8s` interactive). |

### Safe Phaser 4 Scene Lifecycle Teardown Pattern

```typescript
import Phaser from "phaser";

export class PooledBoardScene extends Phaser.Scene {
  private readonly onResize = (size: Phaser.Structs.Size): void => this.layoutBoard(size.width, size.height);
  private readonly onShutdown = (): void => this.cleanupOwnedResources();
  private timers: Phaser.Time.TimerEvent[] = [];

  create(): void {
    this.scale.on(Phaser.Scale.Events.RESIZE, this.onResize);
    this.events.once(Phaser.Scenes.Events.SHUTDOWN, this.onShutdown);
  }

  private layoutBoard(_w: number, _h: number): void {
    // Recompute responsive camera & safe-area bounds without allocating textures.
  }

  private cleanupOwnedResources(): void {
    this.scale.off(Phaser.Scale.Events.RESIZE, this.onResize);
    for (let i = 0; i < this.timers.length; i++) this.timers[i].remove(false);
    this.timers.length = 0;
    this.tweens.killAll();
  }
}
```
