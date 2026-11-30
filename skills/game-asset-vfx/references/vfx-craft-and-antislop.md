# Real-Time Game VFX Craft & Anti-Slop Redline

Real-time VFX exists to **communicate gameplay state at speed** while reinforcing the approved Style DNA. Visual spectacle that obscures hitboxes, telegraphs, or player silhouettes is a gameplay defect.

---

## 1. The VFX Craft Grammar (Shape → Timing → Value → Color)

Work in this exact priority order — never try to rescue weak shape or flat timing by cranking up particle counts or bloom:

1. **Silhouette & Shape Language:** Design outer silhouettes to read instantly at gameplay camera distance and in grayscale. Align AoE/hazard visual edges faithfully to authoritative mechanical boundaries so players never experience "phantom hits."
2. **3-Phase VFX Timeline:**
   - **Anticipation / Telegraph:** Inward gather, ground boundary trace, or eye/weapon glint before contact (tight 16–50ms for snappy player attacks; extended readable wind-up for dangerous enemy/boss strikes).
   - **Impact / Apex (The Punch):** Crisp 1–2 frame high-contrast flash/core burst + silhouette scale punch locked to the authoritative contact tick (and paired with `animation-engineer` hitstop/smear when applicable).
   - **Erosion / Dissipation:** Organic edge dissolution via noise erosion or shrinking embers rather than abrupt linear alpha-popping; lingering residue must clear fast enough not to pollute the next gameplay beat.
3. **Value & Emissive Hierarchy:** Reserve peak near-white/HDR values exclusively for the highest-priority impact focal point and danger telegraphs. Subordinate ambient smoke, dust, and secondary embers to lower luminance so overlapping combat never blows out into an unreadable white blob.
4. **Blend-Mode Stacking Discipline:** Pure **Additive** blending washes out on bright daylight/snow/pastel backgrounds. Anchor bright additive sparks/cores on top of darker **Alpha-Blended or Premultiplied-Alpha** smoke/ink/backdrop layers so focal highlights remain legible on both bright and dark terrain.

---

## 2. Modular 6-Layer "Onion Anatomy"

Treat complex hero/combat effects as decoupled layers that degrade gracefully under saturation, low-tier quality presets, and reduced-motion settings (drop outer decorative layers first while keeping essential gameplay signifiers):

| Layer | Job | Scalability / Reduced-Motion Behavior |
|---|---|---|
| **1. Core Flash / Impact Signifier** | Instantaneous 1–2f read of hit/commit location | Essential; replace bright full-screen pulse with crisp bounded shape/icon under no-flash/XAG 118. |
| **2. Core Body / Volumetric / SDF** | Primary spell/slash/explosion silhouette & AoE boundary | Essential; preserve boundary clarity at all quality tiers. |
| **3. Ribbons & Trails** | Motion vector of weapon swings, dashes, projectiles | Secondary; shorten trail history on low tier; **always call `Clear()`/`reset()` on pool reuse/teleport**. |
| **4. Debris & Mesh Particles** | Physical grit (sparks, shards, splinters) with bounce/gravity | Decorative; first candidate to coalesce or halve under admission cap. |
| **5. Surface Decals & Scorches** | Grounded aftermath (cracks, scorch rings, footprints) | Decorative; enforce strict decal cap and fade-out lifetime to avoid draw-call bloat. |
| **6. Ambient World Interaction** | Dust kick-up, foliage bend, subtle dynamic light pulse | Decorative; disable dynamic point-light spawn on mobile/forward-plus congestion. |

---

## 3. VFX Anti-Slop Redline (Symptom → Cause → Exact Fix)

| # | VFX Slop Symptom | Root Cause | Concrete Fix |
|---|---|---|---|
| **1** | **Soft-Circle Confetti Spam** | Default untextured radial gradient circles sprayed uniformly | Author distinct directional silhouettes (stretched sparks, sharp ink shards, SDF arcs, eroded smoke flipbooks). |
| **2** | **Flat Constant-Velocity Spray** | Linear particle velocity, constant size, identical lifetimes | Apply fast-out drag curves (high initial burst velocity → rapid exponential drag), asymmetric size-over-life (snap-in, slow erode), and randomized lifetime/rotation variance. |
| **3** | **Hard Alpha Pop-Out** | Particles abruptly disappear at `age == lifetime` | Drive alpha erosion via noise texture + `smoothstep(dissolve, dissolve + edgeWidth, noise)` over normalized age. |
| **4** | **Daylight Additive Washout** | All layers use Additive blending against bright ground | Place an alpha-blended/premultiplied dark under-layer (smoke/shadow/ink) beneath additive core highlights. |
| **5** | **Teleport Trail Streak** | Pooled projectile/weapon `TrailRenderer` / ribbon reused without clearing history | Call `Clear()` / reset vertex ring buffer on both pool release AND pre-activation after transform teleport. |
| **6** | **Bloom White-Out Blob** | Uncalibrated HDR emissive stacking (`intensity > 5` on overlapping quads) | Calibrate emissive intensity relative to post-process Bloom threshold and clamp overlapping additive luminance; test peak overlap in grayscale. |
| **7** | **Per-Hit Dynamic Point Lights** | Spawning a realtime Unity/Unreal/Godot `PointLight` per spark/bullet hit | Replace with baked/fake additive ground-glow quad decals or cap/pool a single prioritized focal light. |
| **8** | **Overdraw Choke on Mobile** | Dozens of huge 80%-transparent overlapping smoke billboards | Trim sprite geometry tightly (mesh cutout polygons), cap concurrent transparent coverage, and inspect GPU overdraw view. |
| **9** | **Pool Retention Mistaken for Active Cap** | Treating `ObjectPool.maxSize` as concurrency limit | Enforce an independent **VfxAdmissionController** with priority tiers (`essential > secondary > ambient`) and deterministic drop/coalesce policy. |
| **10** | **Lingering Visual Clutter** | 3-second smoke cloud hiding a 0.3-second parry/dodge window | Lock VFX dissipation duration to gameplay cadence and clear/accelerate decay during rapid combat overlap. |

---

## 4. Executable TypeScript Pattern: Admission Cap & Stale Play-Token Guard

Use this strict, zero-dependency pattern across Phaser, PixiJS, Three.js, or Canvas (and mirror it in C#/GDScript/C++) so reuse pools, concurrent admission caps, and stale callback cancellation stay strictly decoupled:

```typescript
export type VfxPriority = 'essential' | 'secondary' | 'ambient';

export interface ActiveVfxHandle {
  readonly id: number;
  readonly family: string;
  readonly priority: VfxPriority;
  readonly playToken: number;
  readonly sceneGeneration: number;
  cancelled: boolean;
}

export class VfxAdmissionController {
  private readonly maxConcurrent: number;
  private readonly active = new Map<number, ActiveVfxHandle>();
  private nextId = 1;
  private sceneGeneration = 1;

  constructor(maxConcurrent: number) {
    if (maxConcurrent <= 0) {
      throw new RangeError('maxConcurrent must be positive');
    }
    this.maxConcurrent = maxConcurrent;
  }

  public get activeCount(): number {
    return this.active.size;
  }

  public get currentSceneGeneration(): number {
    return this.sceneGeneration;
  }

  public isHandleValid(handle: ActiveVfxHandle): boolean {
    return (
      !handle.cancelled &&
      handle.sceneGeneration === this.sceneGeneration &&
      this.active.get(handle.id)?.playToken === handle.playToken
    );
  }

  public tryAdmit(family: string, priority: VfxPriority): ActiveVfxHandle | null {
    if (this.active.size >= this.maxConcurrent) {
      // Never evict essential cues for decorative ambient particles; coalesce/evict lowest priority first.
      if (priority === 'ambient') return null;
      const victim = this.findEvictable(priority);
      if (!victim) return null;
      this.cancel(victim);
    }

    const id = this.nextId++;
    const handle: ActiveVfxHandle = {
      id,
      family,
      priority,
      playToken: id * 1000 + this.sceneGeneration,
      sceneGeneration: this.sceneGeneration,
      cancelled: false,
    };
    this.active.set(id, handle);
    return handle;
  }

  public release(handle: ActiveVfxHandle): boolean {
    const existing = this.active.get(handle.id);
    if (!existing || existing.playToken !== handle.playToken) return false;
    existing.cancelled = true;
    this.active.delete(handle.id);
    return true;
  }

  public cancel(handle: ActiveVfxHandle): void {
    this.release(handle);
  }

  public advanceSceneGeneration(): void {
    this.sceneGeneration += 1;
    for (const handle of this.active.values()) {
      handle.cancelled = true;
    }
    this.active.clear();
  }

  private findEvictable(incoming: VfxPriority): ActiveVfxHandle | null {
    const rank: Record<VfxPriority, number> = { ambient: 0, secondary: 1, essential: 2 };
    let candidate: ActiveVfxHandle | null = null;
    for (const handle of this.active.values()) {
      if (rank[handle.priority] < rank[incoming]) {
        if (!candidate || rank[handle.priority] < rank[candidate.priority]) {
          candidate = handle;
        }
      }
    }
    return candidate;
  }
}
```
