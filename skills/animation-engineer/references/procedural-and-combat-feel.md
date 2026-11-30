# Procedural Animation Math & Combat Frame-Data Architecture

Code-driven procedural animation delivers responsive weight, overshoot, secondary follow-through, and exact combat timing without bloated asset libraries. Every TypeScript block below is written to compile under `tsc --strict` with zero external dependencies.

---

## 1. Second-Order Spring Dynamics (`f, zeta, r` — t3ssel8r Method)

Use Second-Order Dynamics for **overshoot, squash-and-stretch, weapon recoil, character lean/tilt, camera follow, and loose secondary attachments** (hats, tails, bags). It is parameterized intuitively:
- `f` (Hz): Natural frequency — stiffness / speed of response (higher = snappier).
- `zeta` (damping ratio): `0` = endless bounce, `0.2–0.6` = lively overshoot, `1.0` = critically damped (no bounce).
- `r` (initial response): `0` = smooth lag-in, `1` = immediate tracking, `>1` = eager overshoot, `<0` = **built-in anticipation** (briefly dips opposite to motion before launching!).

To guarantee **unconditional numerical stability and framerate invariance across 30Hz / 60Hz / 120Hz**, clamp the pole coefficient `k2_stable` (or substep with fixed max `dt`).

```typescript
export interface Vec2 {
  x: number;
  y: number;
}

export class SecondOrderDynamics {
  private xp: number;
  private y: number;
  private yd: number;
  private readonly k1: number;
  private readonly k2: number;
  private readonly k3: number;
  private readonly tCrit: number;

  constructor(f: number, zeta: number, r: number, x0 = 0) {
    if (f <= 0 || zeta < 0) {
      throw new RangeError('SecondOrderDynamics requires f > 0 and zeta >= 0');
    }
    const pi = Math.PI;
    const w = 2 * pi * f;
    this.k1 = zeta / (pi * f);
    this.k2 = 1 / (w * w);
    this.k3 = (r * zeta) / w;
    // Maximum stable explicit substep
    this.tCrit = 0.8 * (Math.sqrt(4 * this.k2 + this.k1 * this.k1) - this.k1);
    this.xp = x0;
    this.y = x0;
    this.yd = 0;
  }

  public get value(): number {
    return this.y;
  }

  public get velocity(): number {
    return this.yd;
  }

  public reset(x0: number): void {
    this.xp = x0;
    this.y = x0;
    this.yd = 0;
  }

  public update(dt: number, x: number, xd?: number): number {
    if (dt <= 0 || !Number.isFinite(dt)) return this.y;
    const targetVel = xd !== undefined ? xd : (x - this.xp) / dt;
    this.xp = x;

    // Substep when dt exceeds stability bound so 30/60/120Hz converge consistently
    const steps = Math.max(1, Math.ceil(dt / Math.max(this.tCrit, 1e-4)));
    const h = dt / steps;
    for (let i = 0; i < steps; i++) {
      this.y += h * this.yd;
      this.yd +=
        (h * (x + this.k3 * targetVel - this.y - this.k1 * this.yd)) / this.k2;
    }
    return this.y;
  }
}
```

---

## 2. Analytical 2-Bone IK Solver (Law of Cosines)

Never assign a bone's world position directly to a raycast hit point. Use exact analytical 2-bone IK for 2D/3D limbs (foot placement, weapon grips, aiming arms) with clamped reach and explicit bend direction (`+1` or `-1`):

```typescript
export interface TwoBoneIKResult {
  joint: Vec2;
  effector: Vec2;
  upperAngleRad: number;
  lowerAngleRad: number;
  clamped: boolean;
}

export function solveTwoBoneIK2D(
  root: Vec2,
  target: Vec2,
  len1: number,
  len2: number,
  bendSign: 1 | -1 = 1,
): TwoBoneIKResult {
  if (len1 <= 0 || len2 <= 0) {
    throw new RangeError('Bone lengths must be positive');
  }
  const dx = target.x - root.x;
  const dy = target.y - root.y;
  const rawDist = Math.hypot(dx, dy);
  const eps = 1e-5;
  const minReach = Math.abs(len1 - len2) + eps;
  const maxReach = len1 + len2 - eps;
  const clamped = rawDist < minReach || rawDist > maxReach;
  const dist = Math.min(maxReach, Math.max(minReach, rawDist));

  const baseAngle = rawDist > eps ? Math.atan2(dy, dx) : 0;
  const cosUpper = Math.max(
    -1,
    Math.min(1, (len1 * len1 + dist * dist - len2 * len2) / (2 * len1 * dist)),
  );
  const upperAngleRad = baseAngle + bendSign * Math.acos(cosUpper);

  const joint: Vec2 = {
    x: root.x + Math.cos(upperAngleRad) * len1,
    y: root.y + Math.sin(upperAngleRad) * len1,
  };
  const effector: Vec2 = {
    x: root.x + Math.cos(baseAngle) * dist,
    y: root.y + Math.sin(baseAngle) * dist,
  };
  const lowerAngleRad = Math.atan2(effector.y - joint.y, effector.x - joint.x);

  return { joint, effector, upperAngleRad, lowerAngleRad, clamped };
}
```

---

## 3. Verlet Secondary Chain (Capes, Scarves, Hair, Tails, Ropes)

Lightweight fixed-iteration Verlet constraints give fluid trailing cloth/hair without heavy rigid-body physics overhead. Run `step()` on a **fixed simulation timestep** (e.g., `1/60s`) so damping and inertia remain framerate-independent, and always reset chain points on teleport/respawn to prevent screen-spanning stretch streaks.

```typescript
export interface VerletNode {
  x: number;
  y: number;
  prevX: number;
  prevY: number;
  pinned: boolean;
}

export class VerletChain {
  public readonly nodes: VerletNode[];
  public readonly segmentLength: number;

  constructor(count: number, segmentLength: number, origin: Vec2) {
    if (count < 2 || segmentLength <= 0) {
      throw new RangeError('VerletChain requires count >= 2 and segmentLength > 0');
    }
    this.segmentLength = segmentLength;
    this.nodes = Array.from({ length: count }, (_, i) => ({
      x: origin.x,
      y: origin.y + i * segmentLength,
      prevX: origin.x,
      prevY: origin.y + i * segmentLength,
      pinned: i === 0,
    }));
  }

  public reset(origin: Vec2): void {
    for (let i = 0; i < this.nodes.length; i++) {
      const n = this.nodes[i];
      n.x = origin.x;
      n.y = origin.y + i * this.segmentLength;
      n.prevX = n.x;
      n.prevY = n.y;
    }
  }

  public step(
    dt: number,
    anchor: Vec2,
    gravity: Vec2 = { x: 0, y: 980 },
    damping = 0.96,
    iterations = 4,
  ): void {
    if (dt <= 0) return;
    const dt2 = dt * dt;
    this.nodes[0].x = anchor.x;
    this.nodes[0].y = anchor.y;
    this.nodes[0].prevX = anchor.x;
    this.nodes[0].prevY = anchor.y;

    for (let i = 1; i < this.nodes.length; i++) {
      const n = this.nodes[i];
      if (n.pinned) continue;
      const vx = (n.x - n.prevX) * damping;
      const vy = (n.y - n.prevY) * damping;
      n.prevX = n.x;
      n.prevY = n.y;
      n.x += vx + gravity.x * dt2;
      n.y += vy + gravity.y * dt2;
    }

    for (let iter = 0; iter < iterations; iter++) {
      this.nodes[0].x = anchor.x;
      this.nodes[0].y = anchor.y;
      for (let i = 0; i < this.nodes.length - 1; i++) {
        const a = this.nodes[i];
        const b = this.nodes[i + 1];
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const dist = Math.hypot(dx, dy) || 1e-6;
        const diff = (dist - this.segmentLength) / dist;
        if (a.pinned) {
          b.x -= dx * diff;
          b.y -= dy * diff;
        } else {
          a.x += dx * diff * 0.5;
          a.y += dy * diff * 0.5;
          b.x -= dx * diff * 0.5;
          b.y -= dy * diff * 0.5;
        }
      }
    }
  }
}
```

---

## 4. Fixed-Tick Combat Frame-Data & Hitstop Machine

Keep **gameplay state, hitboxes, cancel windows, and input buffering** strictly deterministic on integer fixed-step ticks (aligning with `schemas/game-motion-vfx-contract.schema.json`). Animation and VFX subscribe to emitted cosmetic markers — **never vice versa**.

```typescript
export type ActionPhase = 'idle' | 'startup' | 'active' | 'recovery';

export interface CancelWindow {
  targetAction: string;
  startFrame: number;
  endFrame: number;
  condition: 'always' | 'on_hit' | 'on_commit';
}

export interface CosmeticMarker {
  markerId: string;
  frame: number;
  channel: 'vfx' | 'sfx' | 'camera' | 'trail';
}

export interface ActionFrameSpec {
  actionId: string;
  startupFrames: number;
  activeFrames: number;
  recoveryFrames: number;
  cancelWindows: CancelWindow[];
  markers: CosmeticMarker[];
}

export interface TickOutput {
  actionId: string | null;
  phase: ActionPhase;
  frame: number;
  hitboxActive: boolean;
  hitstopFrozen: boolean;
  emittedMarkers: CosmeticMarker[];
}

export class FrameDataActionMachine {
  private readonly specs: Map<string, ActionFrameSpec>;
  private current: ActionFrameSpec | null = null;
  private frame = 0;
  private hitConfirmed = false;
  private hitstopRemaining = 0;
  private bufferedAction: { actionId: string; ttlFrames: number } | null = null;
  private playToken = 0;

  constructor(specs: ActionFrameSpec[]) {
    this.specs = new Map(specs.map((s) => [s.actionId, s]));
  }

  public get activePlayToken(): number {
    return this.playToken;
  }

  public requestAction(actionId: string, bufferFrames = 6): boolean {
    if (!this.specs.has(actionId)) return false;
    // Never switch actions mid-hitstop freeze; buffer the input until freeze ends
    if (this.hitstopRemaining === 0 && this.canStartOrCancel(actionId)) {
      this.startAction(actionId);
      return true;
    }
    this.bufferedAction = { actionId, ttlFrames: Math.max(0, bufferFrames) };
    return false;
  }

  public commitAuthoritativeHit(hitstopFrames: number): void {
    this.hitConfirmed = true;
    this.hitstopRemaining = Math.max(this.hitstopRemaining, Math.max(0, hitstopFrames));
  }

  public interrupt(): void {
    this.current = null;
    this.frame = 0;
    this.hitConfirmed = false;
    this.hitstopRemaining = 0;
    this.bufferedAction = null;
    this.playToken += 1;
  }

  public stepFixedTick(): TickOutput {
    if (this.hitstopRemaining > 0) {
      // Freeze attacker pose & cancel transitions while preserving newly buffered inputs for post-hitstop execution
      this.hitstopRemaining -= 1;
      return {
        actionId: this.current ? this.current.actionId : null,
        phase: this.computePhase(),
        frame: this.frame,
        hitboxActive: false,
        hitstopFrozen: true,
        emittedMarkers: [],
      };
    }

    if (this.bufferedAction) {
      if (this.canStartOrCancel(this.bufferedAction.actionId)) {
        const nextId = this.bufferedAction.actionId;
        this.bufferedAction = null;
        this.startAction(nextId);
      } else {
        this.bufferedAction.ttlFrames -= 1;
        if (this.bufferedAction.ttlFrames <= 0) this.bufferedAction = null;
      }
    }

    if (!this.current) {
      return {
        actionId: null,
        phase: 'idle',
        frame: 0,
        hitboxActive: false,
        hitstopFrozen: false,
        emittedMarkers: [],
      };
    }

    const total =
      this.current.startupFrames +
      this.current.activeFrames +
      this.current.recoveryFrames;
    const emittedMarkers = this.current.markers.filter((m) => m.frame === this.frame);
    const phase = this.computePhase();
    const out: TickOutput = {
      actionId: this.current.actionId,
      phase,
      frame: this.frame,
      hitboxActive: phase === 'active',
      hitstopFrozen: false,
      emittedMarkers,
    };

    this.frame += 1;
    if (this.frame >= total) {
      this.current = null;
      this.frame = 0;
      this.hitConfirmed = false;
    }
    return out;
  }

  private startAction(actionId: string): void {
    this.current = this.specs.get(actionId) ?? null;
    this.frame = 0;
    this.hitConfirmed = false;
    this.playToken += 1;
  }

  private computePhase(): ActionPhase {
    if (!this.current) return 'idle';
    if (this.frame < this.current.startupFrames) return 'startup';
    if (this.frame < this.current.startupFrames + this.current.activeFrames) {
      return 'active';
    }
    return 'recovery';
  }

  private canStartOrCancel(targetAction: string): boolean {
    if (!this.current) return true;
    return this.current.cancelWindows.some((w) => {
      if (w.targetAction !== targetAction && w.targetAction !== '*') return false;
      if (this.frame < w.startFrame || this.frame > w.endFrame) return false;
      if (w.condition === 'on_hit') return this.hitConfirmed;
      if (w.condition === 'on_commit') return this.frame >= this.current!.startupFrames;
      return true;
    });
  }
}
```
