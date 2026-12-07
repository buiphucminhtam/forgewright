---
title: Zero-Dependency Game Juice & Tactile Craft Recipes
status: active
owner: Game Designer and Engine maintainers
scope: Copyable strict-TypeScript game feel, procedural audio, haptics, tactile onboarding, and anti-slop hierarchy recipes for Phaser 4, PixiJS, and Three.js
last_reviewed: 2026-12-07
canonical: true
---

# Game Juice & Tactile Craft Recipes (Zero-Dep TypeScript)

Use these copyable recipes **after** diagnosing the action with [game-feel.md](game-feel.md). Presentation observes committed gameplay events: score, rewards, and state transitions MUST commit deterministically even when audio, haptics, or animations are skipped or muted.

---

## 1. Dual-Clock Hitstop & Trauma^2 Directional Screenshake

- Separate `simDt` (paused during hitstop) from `uiDt` (camera decay, floating popups, HUD remain alive so input never feels frozen).
- Always compute `shake = trauma * trauma`, clamp `trauma` to `[0, 1]`, and bypass translation/rotation offsets when `prefers-reduced-motion: reduce` is active (replace with a subtle 1-frame rim/color pulse if needed).

```typescript
export interface ShakeOffset {
  x: number;
  y: number;
  angleRad: number;
}

export class JuiceClockAndShake {
  private hitstopSec = 0;
  private trauma = 0;
  private dirX = 0;
  private dirY = 0;
  private phase = 0;

  constructor(
    private readonly maxOffsetPx = 14,
    private readonly maxAngleRad = 0.025,
    private readonly decayPerSec = 2.4,
  ) {}

  triggerHitstop(durationSec: number): void {
    // Cap hitstop to avoid multi-second freezes on overlapping hits.
    this.hitstopSec = Math.min(0.14, Math.max(this.hitstopSec, durationSec));
  }

  addTrauma(amount: number, impulseX = 0, impulseY = 0): void {
    this.trauma = Math.min(1, Math.max(0, this.trauma + amount));
    const len = Math.hypot(impulseX, impulseY);
    if (len > 1e-5) {
      this.dirX = impulseX / len;
      this.dirY = impulseY / len;
    } else {
      this.dirX = 0;
      this.dirY = 0;
    }
  }

  step(rawDtSec: number, reducedMotion: boolean, out: ShakeOffset): number {
    const uiDt = Math.min(0.05, Math.max(0, rawDtSec));
    let simDt = uiDt;
    if (this.hitstopSec > 0) {
      const consumed = Math.min(this.hitstopSec, uiDt);
      this.hitstopSec -= consumed;
      simDt = Math.max(0, uiDt - consumed);
    }

    if (this.trauma > 0) {
      this.trauma = Math.max(0, this.trauma - this.decayPerSec * uiDt);
    }

    if (reducedMotion || this.trauma <= 0.001) {
      out.x = 0;
      out.y = 0;
      out.angleRad = 0;
      return simDt;
    }

    this.phase += uiDt * 62;
    const mag = this.trauma * this.trauma;
    const jx = Math.sin(this.phase * 1.7) * 0.65 + Math.cos(this.phase * 3.1) * 0.35;
    const jy = Math.cos(this.phase * 2.3) * 0.65 + Math.sin(this.phase * 2.9) * 0.35;
    const kick = mag * this.maxOffsetPx * 0.45;
    out.x = (jx * mag * this.maxOffsetPx) + this.dirX * kick;
    out.y = (jy * mag * this.maxOffsetPx) + this.dirY * kick;
    out.angleRad = Math.sin(this.phase * 2.1) * mag * this.maxAngleRad;
    return simDt;
  }
}
```

---

## 2. Volume-Preserving Squash-and-Stretch & Symplectic Spring

- Volume preservation keeps `sx * sy = 1` in 2D (or `along * across * across = 1` in 3D) so impacts look elastic instead of shrinking or bloating.
- Integrate springs via **Semi-Implicit (Symplectic) Euler** (`v += a * dt; x += v * dt`) with sub-step clamping (`<= 1/60s`) so high stiffness never explodes on frame spikes.

```typescript
export function volumePreservingScale2D(stretchAmount: number): { sx: number; sy: number } {
  // stretchAmount > 0 stretches Y and squashes X; < 0 squashes Y and widens X.
  const clamped = Math.max(-0.45, Math.min(0.55, stretchAmount));
  const sy = 1 + clamped;
  const sx = 1 / Math.max(0.45, sy);
  return { sx, sy };
}

export class DampedSpring1D {
  position: number;
  velocity = 0;
  target: number;

  constructor(
    initial = 0,
    public stiffness = 360,
    public damping = 22,
    public mass = 1,
  ) {
    this.position = initial;
    this.target = initial;
  }

  /** Anticipation impulse pushes briefly backward before snapping forward. */
  impulse(velocityDelta: number): void {
    this.velocity += velocityDelta;
  }

  step(rawDtSec: number): number {
    let remaining = Math.min(0.05, Math.max(0, rawDtSec));
    const maxStep = 1 / 60;
    while (remaining > 1e-6) {
      const dt = Math.min(remaining, maxStep);
      const accel = (-this.stiffness * (this.position - this.target) - this.damping * this.velocity) / this.mass;
      this.velocity += accel * dt;
      this.position += this.velocity * dt;
      remaining -= dt;
    }
    return this.position;
  }

  snap(value: number): void {
    this.position = value;
    this.target = value;
    this.velocity = 0;
  }
}
```

---

## 3. GC-Zero Pooled Particle Ring & Floating Score Popups

- Never allocate `{ x, y, ... }` or DOM nodes inside gameplay bursts. Pre-allocate typed/object slots; when full, reclaim the oldest decorative celebration slot first (inspired by `prism-exit/src/rendering/motion.ts`).
- Drive floating score/combo popups via pooled DOM nodes using `transform: translate3d(...)` and `font-variant-numeric: tabular-nums` outside React/VDOM reconciliation.

```typescript
export interface ParticleSlot {
  active: boolean;
  celebration: boolean;
  bornSec: number;
  ageSec: number;
  lifeSec: number;
  x: number;
  y: number;
  vx: number;
  vy: number;
  size: number;
  color: number;
}

export class PooledParticleRing {
  readonly slots: ParticleSlot[];
  private clockSec = 0;

  constructor(capacity = 96) {
    this.slots = Array.from({ length: capacity }, () => ({
      active: false,
      celebration: false,
      bornSec: 0,
      ageSec: 0,
      lifeSec: 0.4,
      x: 0,
      y: 0,
      vx: 0,
      vy: 0,
      size: 4,
      color: 0xffffff,
    }));
  }

  private acquireSlot(celebration: boolean): ParticleSlot | null {
    let oldestCel = -1;
    let oldestAny = -1;
    for (let i = 0; i < this.slots.length; i++) {
      const s = this.slots[i];
      if (!s.active) return s;
      if (s.celebration && (oldestCel < 0 || s.bornSec < this.slots[oldestCel].bornSec)) {
        oldestCel = i;
      }
      if (oldestAny < 0 || s.bornSec < this.slots[oldestAny].bornSec) {
        oldestAny = i;
      }
    }
    if (celebration) return null; // Never evict gameplay impact sparks for ambient confetti.
    return oldestCel >= 0 ? this.slots[oldestCel] : this.slots[oldestAny];
  }

  spawnBurst(
    x: number,
    y: number,
    count: number,
    color: number,
    speed = 220,
    celebration = false,
  ): void {
    for (let i = 0; i < count; i++) {
      const slot = this.acquireSlot(celebration);
      if (!slot) break;
      const angle = (Math.PI * 2 * i) / Math.max(1, count) + (i % 3) * 0.17;
      const spd = speed * (0.55 + ((i * 37) % 10) * 0.07);
      slot.active = true;
      slot.celebration = celebration;
      slot.bornSec = this.clockSec;
      slot.ageSec = 0;
      slot.lifeSec = 0.28 + ((i * 19) % 7) * 0.04;
      slot.x = x;
      slot.y = y;
      slot.vx = Math.cos(angle) * spd;
      slot.vy = Math.sin(angle) * spd - 45;
      slot.size = celebration ? 5 : 4;
      slot.color = color;
    }
  }

  step(dtSec: number, gravityY = 520): void {
    this.clockSec += dtSec;
    for (let i = 0; i < this.slots.length; i++) {
      const s = this.slots[i];
      if (!s.active) continue;
      s.ageSec += dtSec;
      if (s.ageSec >= s.lifeSec) {
        s.active = false;
        continue;
      }
      s.vy += gravityY * dtSec;
      s.x += s.vx * dtSec;
      s.y += s.vy * dtSec;
    }
  }
}
```

---

## 4. Hit-Flash Shaders (Zero `material.clone()` Leaks)

- Never call `material.clone()` per enemy hit; inject a uniform (`uHitFlash` in `[0, 1]`) via shared material / `onBeforeCompile` (Three.js, with deterministic `customProgramCacheKey`) or a reusable Phaser 4 Filter uniform, or per-instance attribute (`instanceColor` / instanced attribute) on `InstancedMesh`.

```glsl
// Shared GLSL fragment snippet for hit flash without texture swaps or material cloning:
uniform float uHitFlash; // 0.0 normal, 1.0 peak white/warm flash
uniform vec3 uFlashColor; // e.g. vec3(1.0, 0.96, 0.86)
// Apply right before tone mapping / output:
// color.rgb = mix(color.rgb, uFlashColor, clamp(uHitFlash, 0.0, 1.0) * 0.85);
```

---

## 5. Procedural Web Audio SFX, iOS `interrupted` Recovery & Equal-Power Ducking

- Zero MP3/WAV wait time for tactile UI/wood/hit/combo cues (`ZzFX` / Web Audio synthesis).
- **Critical mobile WebKit rules:**
  1. Set `navigator.audioSession.type = 'playback'` (iOS 16.4+) if foreground game audio should respect playback routing; still check mute preference before scheduling nodes.
  2. iOS transitions `AudioContext.state` to `'interrupted'` or `'suspended'` on backgrounding, phone calls, or Siri. Attach `visibilitychange`, `statechange`, and passive pointer unlock listeners to call `.resume()`, and avoid queuing dozens of overlapping buffered SFX while stopped (`queuedWhileStopped` guard).
  3. Use WebKit-safe equal-power ramps (`setValueCurveAtTime` -> fallback `linearRampToValueAtTime` -> `setTargetAtTime`) and a master `DynamicsCompressorNode` ceiling (`threshold: -12dB`, `ratio: 6`) so stacked combos never clip phone speakers.

```typescript
const PENTATONIC_HZ = [523.25, 587.33, 659.25, 783.99, 880.0, 1046.5, 1174.66, 1318.51, 1567.98, 1760.0] as const;

export function comboPentatonicHz(comboLevel: number): number {
  const idx = Math.max(0, Math.min(PENTATONIC_HZ.length - 1, Math.trunc(comboLevel) - 1));
  return PENTATONIC_HZ[idx];
}

export class ProceduralAudioBus {
  private ctx: AudioContext | null = null;
  private masterGain: GainNode | null = null;
  private musicGain: GainNode | null = null;
  private noiseBuffer: AudioBuffer | null = null;
  private muted = false;
  private backgrounded = false;
  private resumeInFlight: Promise<void> | null = null;

  ensureContext(): AudioContext | null {
    const AudioCtor = globalThis.AudioContext ?? (globalThis as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!AudioCtor) return null;
    if (!this.ctx) {
      const nav = globalThis.navigator as { audioSession?: { type: string } } | undefined;
      if (nav?.audioSession) nav.audioSession.type = "playback";
      const ctx = new AudioCtor();
      const compressor = ctx.createDynamicsCompressor();
      compressor.threshold.value = -12;
      compressor.knee.value = 12;
      compressor.ratio.value = 6;
      compressor.attack.value = 0.003;
      compressor.release.value = 0.14;
      const master = ctx.createGain();
      master.gain.value = this.muted ? 0 : 0.7;
      const music = ctx.createGain();
      music.gain.value = 0.25;
      music.connect(master);
      master.connect(compressor);
      compressor.connect(ctx.destination);
      ctx.addEventListener("statechange", () => {
        if (!this.backgrounded && (ctx.state === "suspended" || (ctx.state as string) === "interrupted")) {
          void this.recover();
        }
      });
      this.ctx = ctx;
      this.masterGain = master;
      this.musicGain = music;
    }
    return this.ctx;
  }

  async recover(): Promise<void> {
    const ctx = this.ctx;
    if (!ctx || this.backgrounded || ctx.state === "closed" || ctx.state === "running") return;
    if (this.resumeInFlight) return this.resumeInFlight;
    this.resumeInFlight = ctx.resume().catch(() => undefined).finally(() => {
      this.resumeInFlight = null;
    });
    return this.resumeInFlight;
  }

  setBackground(hidden: boolean): void {
    this.backgrounded = hidden;
    const ctx = this.ctx;
    if (!ctx || ctx.state === "closed") return;
    if (hidden) void ctx.suspend().catch(() => undefined);
    else void this.recover();
  }

  playComboChime(comboLevel: number): void {
    if (this.muted || this.backgrounded) return;
    const ctx = this.ensureContext();
    if (!ctx || !this.masterGain || ctx.state !== "running") {
      void this.recover();
      return;
    }
    const now = ctx.currentTime;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "triangle";
    osc.frequency.setValueAtTime(comboPentatonicHz(comboLevel), now);
    gain.gain.setValueAtTime(0.0001, now);
    gain.gain.linearRampToValueAtTime(0.18, now + 0.008);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.16);
    osc.connect(gain);
    gain.connect(this.masterGain);
    osc.start(now);
    osc.stop(now + 0.17);
  }

  playFilteredNoise(cutoffHz = 1400, durationSec = 0.06, peakGain = 0.12): void {
    if (this.muted || this.backgrounded) return;
    const ctx = this.ensureContext();
    if (!ctx || !this.masterGain || ctx.state !== "running") return;
    if (!this.noiseBuffer) {
      const len = Math.floor(ctx.sampleRate * 0.25);
      const buf = ctx.createBuffer(1, len, ctx.sampleRate);
      const ch = buf.getChannelData(0);
      for (let i = 0; i < len; i++) ch[i] = Math.random() * 2 - 1;
      this.noiseBuffer = buf;
    }
    const now = ctx.currentTime;
    const src = ctx.createBufferSource();
    src.buffer = this.noiseBuffer;
    const filter = ctx.createBiquadFilter();
    filter.type = "bandpass";
    filter.frequency.setValueAtTime(cutoffHz, now);
    filter.Q.value = 1.8;
    const gain = ctx.createGain();
    gain.gain.setValueAtTime(peakGain, now);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + durationSec);
    src.connect(filter);
    filter.connect(gain);
    gain.connect(this.masterGain);
    src.start(now);
    src.stop(now + durationSec + 0.01);
  }

  duckMusic(targetGain = 0.08, holdSec = 0.45, restoreGain = 0.25): void {
    const ctx = this.ctx;
    const music = this.musicGain;
    if (!ctx || !music || ctx.state !== "running") return;
    const now = ctx.currentTime;
    music.gain.cancelScheduledValues(now);
    music.gain.setValueAtTime(Math.max(0.0001, music.gain.value), now);
    music.gain.linearRampToValueAtTime(targetGain, now + 0.05);
    music.gain.linearRampToValueAtTime(restoreGain, now + 0.05 + holdSec);
  }
}
```

---

## 6. `@capacitor/haptics` Tactile Choreography & Throttling

- Map gameplay weight cleanly: `selectionChanged()` on tile drag snap, `ImpactStyle.Light` on tap/pickup, `ImpactStyle.Medium` on line clear / merge, `ImpactStyle.Heavy` on boss smash / guard break, `NotificationType.Success` / `Error` on win / blocked invalid action.
- **Prevent iOS `CHHapticEngine` thread stall:** throttle selection cues (`>= 60ms` gap) and impact cues (`>= 160ms` gap), never fire haptics from continuous per-frame loops, honor user settings toggle, and always preserve visible/audible redundancy when haptics are off or unavailable on web.

---

## 7. 5-Year-Old-Proof Tactile Onboarding & Anti-Slop Visual Hierarchy

- **First 5 seconds rule:** Launch straight into playable space or 1-tap start with an animated hand/finger trajectory cue and target highlight (`0` multi-sentence modals, `0` lecture tooltips). Offset draggable pieces above the finger (`+48..72px` visual lift) so the thumb never covers the landing cell preview.
- **HUD & Ad Dock Discipline:** Keep `>= 16px` breathing clearance above bottom native banner regions; render active HUD badges/buttons at `>= 44x44px` tap targets with WCAG AA contrast (`>= 4.5:1` for text) and inline SVG icons (zero raw literal emoji in production UI).
- **3-Tier Value & Silhouette Hierarchy:**
  1. **Background / Ground:** Low-to-mid saturation & luminance; keep `HemisphereLight` intensity `<= 1.15` in 3D so bright sky + sand never wash out above BT.709 `0.6`.
  2. **Interactive Playfield / Hero / Hazards:** Crisp value separation (`>= 30%` luminance delta vs ground) plus distinct silhouette sockets or cool shadow tints (`[0.58, 0.54, 0.82]` crevice tint + warm rim light).
  3. **Locked / Preview States:** Never apply `filter: grayscale(1)` onto flat color swatches (makes all locked items identical grey squares). Use offscreen 3D/2D silhouette thumbnails or tinted outlines with clean SVG lock badges.
