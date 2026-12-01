# Real-Time 3D Profiling, Frame Pacing & Budgets (WebGL2 / Three.js / WebGPU)

Quantitative performance engineering guide for interactive 3D scenes and web/hybrid games. Complements core web/API/DB profiling in [SKILL.md](../SKILL.md) and physical-phone VFX acceptance in [profiling-and-acceptance.md](../../game-asset-vfx/references/profiling-and-acceptance.md).

## Provenance & Cross-References

- **Adaptive GPU timer & Futility Guard provenance:** Sections 2 and 5 include clean-room TypeScript re-derivations of the non-stalling `EXT_disjoint_timer_query_webgl2` sampler and CPU-fallback Futility Guard analyzed in [`kevintngo/procedural-rpg`](https://github.com/kevintngo/procedural-rpg) (Brushwild, commit `941a4008cf7bc64f50de5932458c148a7cbf927d`, MIT License `Copyright (c) 2026 kevintngo`, `src/gfx/renderer.js:43-47, 71-125`).
- **Related references (load on demand):**
  - Batching, instancing, blob shadows, and zero-GC rendering architecture: [Web3D Optimization & Batching](../../threejs-engineer/references/web3d-optimization-and-batching.md) & [Brushwild Recipe Map](../../threejs-engineer/references/brushwild-recipe-map.md).
  - Shader quality tiers (`QUALITY_TIER 0/1/2`) and `onBeforeCompile` cache hygiene: [Stylized NPR Shaders](../../technical-artist/references/stylized-npr-shaders.md).
  - Physical-phone VFX overlap/overdraw acceptance checklist: [Real-Phone Profiling & Acceptance](../../game-asset-vfx/references/profiling-and-acceptance.md).

---

## 1. Real-Time 3D Frame Pacing (Rolling `Float32Array` p50 / p95 / p99)

**Never judge 3D smoothness by average FPS.** A scene averaging `58 FPS` while suffering a `65 ms` GC pause or shader-compile hitch every 2 seconds feels broken. Measure **frame time in milliseconds** against the display refresh deadline (`16.67 ms` @ 60 Hz, `8.33 ms` @ 120 Hz, `33.33 ms` @ 30 Hz) and always separate three clocks:

| Clock | How Measured | What It Exposes |
|---|---|---|
| **Wall `rAF` delta** | `now - prevRafNow` | True presentation cadence, vsync drops, compositor backpressure, tab throttling |
| **Active CPU frame** | `endTickMs - startTickMs` inside `rAF` | JS simulation, physics, scene traversal, draw-call submission, synchronous GC inside tick |
| **GPU elapsed time** | Async timer query (Section 2) | Fragment fill-rate, vertex/shadow passes, post-process bandwidth, overdraw |

### Zero-GC Rolling Percentile Window (`Float32Array`)

Pre-allocate both the ring buffer and scratch sort buffer once so telemetry itself causes **0 bytes/frame** of heap allocation. Drop `dtMs > 100` (tab backgrounding, debugger breakpoints, OS app switch) from pacing stats while counting them separately.

```ts
export interface PacingSnapshot {
  sampleCount: number;
  p50Ms: number;
  p95Ms: number;
  p99Ms: number;
  maxMs: number;
  missedRatio: number; // fraction of samples exceeding targetMs * 1.15
  pausedDrops: number; // frames ignored due to dtMs > maxValidMs
}

export class FramePacingWindow {
  private readonly ring: Float32Array;
  private readonly scratch: Float32Array;
  private readonly capacity: number;
  private cursor = 0;
  private count = 0;
  private pausedDrops = 0;

  constructor(capacity = 256) {
    this.capacity = capacity;
    this.ring = new Float32Array(capacity);
    this.scratch = new Float32Array(capacity);
  }

  record(dtMs: number, maxValidMs = 100): void {
    if (!Number.isFinite(dtMs) || dtMs <= 0) return;
    if (dtMs > maxValidMs) {
      this.pausedDrops++;
      return;
    }
    this.ring[this.cursor] = dtMs;
    this.cursor = (this.cursor + 1) % this.capacity;
    if (this.count < this.capacity) this.count++;
  }

  /** Computes percentiles into a caller-provided output object (zero allocation). */
  snapshot(targetMs: number, out: PacingSnapshot): PacingSnapshot {
    const n = this.count;
    if (n === 0) {
      out.sampleCount = 0;
      out.p50Ms = out.p95Ms = out.p99Ms = out.maxMs = out.missedRatio = 0;
      out.pausedDrops = this.pausedDrops;
      return out;
    }

    const view = this.scratch.subarray(0, n);
    let missed = 0;
    const deadline = targetMs * 1.15;
    for (let i = 0; i < n; i++) {
      const v = this.ring[i];
      view[i] = v;
      if (v > deadline) missed++;
    }
    view.sort(); // TypedArray.prototype.sort is in-place numeric sort

    out.sampleCount = n;
    out.p50Ms = view[Math.min(n - 1, Math.floor(n * 0.50))];
    out.p95Ms = view[Math.min(n - 1, Math.floor(n * 0.95))];
    out.p99Ms = view[Math.min(n - 1, Math.floor(n * 0.99))];
    out.maxMs = view[n - 1];
    out.missedRatio = missed / n;
    out.pausedDrops = this.pausedDrops;
    return out;
  }

  reset(): void {
    this.cursor = 0;
    this.count = 0;
    this.pausedDrops = 0;
  }
}
```

---

## 2. Async GPU Timing vs CPU / Vsync Bottlenecks & The Futility Guard

*Brushwild provenance: `src/gfx/renderer.js:43-47, 71-125`.*

### 2.1 Non-Stalling Async GPU Timer (`EXT_disjoint_timer_query_webgl2`)

**Never call `gl.finish()` or read `QUERY_RESULT` synchronously in the frame loop** — forcing a CPU-GPU pipeline drain destroys frame pacing and invalidates the measurement itself. Instead, poll `QUERY_RESULT_AVAILABLE` asynchronously across frames, verify `GPU_DISJOINT_EXT` is `false` (drivers flag disjoint intervals on thermal clock shifts or context switches), and delete queries cleanly on disposal or `webglcontextlost`.

```ts
interface ExtDisjointTimerQueryWebGL2 {
  readonly TIME_ELAPSED_EXT: number;
  readonly GPU_DISJOINT_EXT: number;
}

export class AsyncGpuTimer {
  private readonly gl: WebGL2RenderingContext;
  private readonly ext: ExtDisjointTimerQueryWebGL2 | null;
  private pendingQuery: WebGLQuery | null = null;
  private active = false;
  emaMs = 0;
  lastSampleMs = 0;
  sampleCount = 0;

  constructor(gl: WebGL2RenderingContext) {
    this.gl = gl;
    this.ext = gl.getExtension('EXT_disjoint_timer_query_webgl2') as ExtDisjointTimerQueryWebGL2 | null;
  }

  get available(): boolean {
    return this.ext !== null;
  }

  beginFrame(): void {
    const ext = this.ext;
    if (!ext) return;

    // Non-blocking poll of previous frame's query; if still in flight, skip starting a new one
    if (this.pendingQuery) {
      const ready = this.gl.getQueryParameter(this.pendingQuery, this.gl.QUERY_RESULT_AVAILABLE) as boolean;
      if (!ready) return;

      const disjoint = this.gl.getParameter(ext.GPU_DISJOINT_EXT) as boolean;
      if (!disjoint) {
        const ns = this.gl.getQueryParameter(this.pendingQuery, this.gl.QUERY_RESULT) as number;
        const ms = ns / 1e6;
        this.lastSampleMs = ms;
        this.emaMs = this.sampleCount === 0 ? ms : this.emaMs + (ms - this.emaMs) * 0.15;
        this.sampleCount++;
      }
      this.gl.deleteQuery(this.pendingQuery);
      this.pendingQuery = null;
    }

    const q = this.gl.createQuery();
    if (!q) return;
    this.pendingQuery = q;
    this.gl.beginQuery(ext.TIME_ELAPSED_EXT, q);
    this.active = true;
  }

  endFrame(): void {
    if (!this.active || !this.ext) return;
    this.gl.endQuery(this.ext.TIME_ELAPSED_EXT);
    this.active = false;
  }

  dispose(): void {
    if (this.active && this.ext) {
      this.gl.endQuery(this.ext.TIME_ELAPSED_EXT);
      this.active = false;
    }
    if (this.pendingQuery) {
      this.gl.deleteQuery(this.pendingQuery);
      this.pendingQuery = null;
    }
  }
}
```

- **WebGPU equivalent:** Request the optional `'timestamp-query'` feature on `GPUDevice`, attach `timestampWrites` to render/compute pass descriptors, resolve into a `QUERY_RESOLVE` buffer, copy to a double-buffered `MAP_READ` staging buffer, and read back asynchronously (`mapAsync`) 2–3 frames later without awaiting in the render loop.
- **Availability caveat:** Safari/WebKit and many mobile WebViews disable `EXT_disjoint_timer_query_webgl2` (or quantize timestamps for fingerprinting resistance). When unavailable, report GPU pass time as **`UNVERIFIED (GPU timer unavailable)`** and engage the Futility Guard below.

### 2.2 Bottleneck Triage Matrix

| Wall `rAF` Delta | Active CPU Time | GPU Elapsed Time | Dominant Bottleneck | Effective Remedy |
|---|---|---|---|---|
| High (`> target`) | Low (`< 5 ms`) | High (`> 0.75 × target`) | **GPU fragment / fill / bandwidth** | Lower render scale/DPR, simplify shaders (`QUALITY_TIER`), cut transparent overdraw, throttle shadow Hz |
| High (`> target`) | High (`> 0.75 × target`) | Low (`< 6 ms`) | **CPU / JS / draw-call submission** | Merge static meshes, instancing (`InstancedMesh`/`BatchedMesh`), eliminate per-frame GC, O(1) spatial hash; **do NOT downscale resolution** |
| Flat `33.3 ms` or `16.7 ms` | Low (`< 5 ms`) | Low (`< 6 ms`) | **Vsync / compositor / 30 Hz power cap** | Respect display refresh; **do NOT downscale resolution** (triggers blurry visuals for 0 ms gain) |
| Periodic `40–120 ms` spikes | Mostly low, spikes on hitches | Low | **Shader compile or Major GC hitch** | Incremental shader warmup (1/frame), pre-allocate scratch pools, fix `onBeforeCompile` cache keys |

### 2.3 The Futility Guard Pattern (CPU-Fallback Adaptive Scaling)

When `EXT_disjoint_timer_query_webgl2` is unavailable, adaptive resolution controllers must rely on `rAF` EMA. Without a **Futility Guard**, a CPU-bound or 30 Hz vsync-capped device will step resolution all the way down to `0.45×` (turning the game into soup) while frame time never improves!

**Rule:** Record `lastDownEmaMs` before each resolution step-down. On the next evaluation interval, if EMA improved by `< minGainMs` (e.g. `< 1.0 ms`), increment `futileCount`. At `futileCount >= 2`, **snap `scale` back to `scaleStart`, enter a long `holdIntervals` cooldown (e.g. `30` intervals ≈ 21 seconds), and mark `suspectedCpuOrVsyncBound = true`** so telemetry exposes the real bottleneck.

```ts
export interface AdaptiveScaleConfig {
  scaleMin: number;       // e.g. 0.45
  scaleStart: number;     // e.g. 1.0
  scaleMax: number;       // e.g. 1.5
  intervalMs: number;     // e.g. 700
  gpuHighMs: number;      // e.g. 13.0
  gpuSevereMs: number;    // e.g. 19.0
  gpuLowMs: number;       // e.g. 8.5
  cpuHighMs: number;      // e.g. 21.5
  cpuCalmMs: number;      // e.g. 17.6
  futileMinGainMs: number;// e.g. 1.0
  futileHoldIntervals: number; // e.g. 30
}

export class AdaptiveScaleGovernor {
  scale: number;
  qualityTier: 0 | 1 | 2 = 2;
  suspectedCpuOrVsyncBound = false;

  private emaMs = 16.7;
  private accumMs = 0;
  private calmIntervals = 0;
  private futileCount = 0;
  private lastDownEmaMs = 0;
  private holdIntervals = 0;

  private readonly cfg: AdaptiveScaleConfig;

  constructor(cfg: AdaptiveScaleConfig) {
    this.cfg = cfg;
    this.scale = cfg.scaleStart;
  }

  /** Returns true if scale or qualityTier changed and render targets should resize. */
  tick(dtMs: number, gpuTimerAvailable: boolean, gpuEmaMs: number): boolean {
    if (dtMs <= 0 || dtMs > 100) return false;
    this.emaMs += (dtMs - this.emaMs) * 0.08;
    this.accumMs += dtMs;
    if (this.accumMs < this.cfg.intervalMs) return false;
    this.accumMs = 0;

    let nextScale = this.scale;
    let nextTier = this.qualityTier;

    if (this.holdIntervals > 0) {
      this.holdIntervals--;
      return false;
    }

    if (gpuTimerAvailable) {
      this.suspectedCpuOrVsyncBound = false;
      if (gpuEmaMs > this.cfg.gpuSevereMs && this.scale <= this.cfg.scaleMin + 0.001 && nextTier > 0) {
        nextTier = (nextTier - 1) as 0 | 1;
      }
      if (gpuEmaMs > this.cfg.gpuHighMs) {
        nextScale -= gpuEmaMs > this.cfg.gpuSevereMs ? 0.12 : 0.05;
        this.calmIntervals = 0;
      } else if (gpuEmaMs > 0 && gpuEmaMs < this.cfg.gpuLowMs && ++this.calmIntervals >= 5) {
        nextScale += 0.05;
        this.calmIntervals = 0;
      }
    } else if (this.emaMs > this.cfg.cpuHighMs) {
      this.calmIntervals = 0;
      let tripped = false;
      if (this.lastDownEmaMs > 0 && this.lastDownEmaMs - this.emaMs < this.cfg.futileMinGainMs) {
        if (++this.futileCount >= 2) {
          // Futility Guard tripped: downscaling gave no gain -> restore crisp scale & hold
          nextScale = this.cfg.scaleStart;
          this.holdIntervals = this.cfg.futileHoldIntervals;
          this.futileCount = 0;
          this.lastDownEmaMs = 0;
          this.suspectedCpuOrVsyncBound = true;
          tripped = true;
        }
      } else {
        this.futileCount = 0;
        this.suspectedCpuOrVsyncBound = false;
        nextScale -= 0.06;
        if (this.emaMs > 30 && this.scale <= this.cfg.scaleMin + 0.001 && nextTier > 0) {
          nextTier = (nextTier - 1) as 0 | 1;
        }
      }
      if (!tripped) {
        this.lastDownEmaMs = this.emaMs;
      }
    } else if (this.emaMs < this.cfg.cpuCalmMs && ++this.calmIntervals >= 5) {
      nextScale += 0.05;
      this.calmIntervals = 0;
      this.lastDownEmaMs = 0;
      this.futileCount = 0;
    }

    nextScale = Math.min(this.cfg.scaleMax, Math.max(this.cfg.scaleMin, nextScale));
    const changed = Math.abs(nextScale - this.scale) > 0.001 || nextTier !== this.qualityTier;
    this.scale = nextScale;
    this.qualityTier = nextTier;
    return changed;
  }
}
```

---

## 3. Tiered 3D Budgets (Proposed Starting Hypotheses)

> **IMPORTANT (`kernel/VERIFY.md`):** Every number below is a **Proposed Starting Hypothesis** for scoping and early guardrail checks — **NOT** a certified hardware benchmark. Replace hypotheses with measured project-approved budgets on named physical devices, browsers, and peak-overlap scenes; keep unmeasured tiers explicitly tagged `UNVERIFIED`.

| Dimension | Tier 0 — Entry Mobile / Low-Power WebView *(Hypothesis)* | Tier 1 — Midrange Mobile / Integrated GPU *(Hypothesis)* | Tier 2 — Desktop / Flagship Mobile *(Hypothesis)* |
|---|---|---|---|
| **Frame budget (p95 / p99)** | `<= 30 ms` / `<= 33.3 ms` (30 Hz) or `<= 16.0 ms` (light 60 Hz) | `<= 15.0 ms` / `<= 16.6 ms` (60 Hz) | `<= 14.0 ms` / `<= 16.6 ms` (60 Hz) or `<= 8.0 ms` (120 Hz) |
| **Draw calls / frame** | `<= 55–80` | `<= 100–150` | `<= 200–350` |
| **Visible triangles / frame** | `<= 45K–75K` | `<= 100K–200K` | `<= 300K–600K` |
| **Render DPR cap** | `1.0` (adaptive down to `0.55–0.75`) | `1.5` (adaptive down to `0.75`) | `2.0` (cap at `2.0`; 3× mobile DPR wastes 2.25× fill!) |
| **Shadow strategy** | **0 shadow maps** → 1-draw blob shadows or analytical sphere contact AO | Single `1024×1024` shadow map updated @ `20–30 Hz` | `2048×2048` shadow map @ `60 Hz` (or cascaded) |
| **Texture & Geometry VRAM (est.)** | `<= 28–64 MiB` | `<= 96–192 MiB` | `<= 256–512 MiB` |
| **Max texture dim & format** | `512–1024 px`; KTX2/Basis → ASTC 6×6 / ETC2 | `1024–2048 px`; KTX2/Basis → ASTC 4×4 / BC7 | `2048–4096 px`; BC7 / ASTC 4×4 |
| **Shader `QUALITY_TIER`** | `0` (flat pigment/basic PBR, no multi-pass blur) | `1` (single-basis hatch, 1-tap ink) | `2` (full NPR/post stack, dual-basis crossfade) |
| **Initial Web JS/WASM payload** | Custom WebGL2: `< 200 KB gz`; Three.js core: `< 250 KB gz` (defer GLB/audio/KTX2) | Same initial boot shell; lazy-stream world chunks | Same initial boot shell; preload high-tier assets lazily |

### VRAM & Render-Target Accounting Formulas

Never rely on `.png`/`.jpg`/`.glb` file size on disk — compressed JPEG/PNG decodes to full uncompressed RGBA8 in GPU memory unless transcoded to GPU-compressed KTX2 (ASTC/ETC2/BC7):

- **Uncompressed RGBA8 texture (with mipmaps):** `W × H × 4 × 1.333` bytes (`2048×2048` = `22.37 MiB`!).
- **ASTC 4×4 / BC7 (with mipmaps):** `W × H × 1.0 × 1.333` bytes (`2048×2048` = `5.59 MiB` — 4× smaller!).
- **ASTC 6×6 (with mipmaps):** `W × H × 0.444 × 1.333` bytes (`2048×2048` = `2.48 MiB`).
- **MRT Framebuffer Attachment:**
  - `RGBA8`: `4 B/px` · `RGBA16F`: `8 B/px` · `RGBA32F`: `16 B/px` · `DEPTH24_STENCIL8`: `4 B/px`.
  - Example: `1920×1080` × (`2× RGBA16F` + `2× RGBA32F` + `DEPTH24`) = `2.07M × 52 B ≈ 108 MiB` at full res, versus `~27 MiB` at `0.5×` adaptive scene scale (one reason Dual-Resolution FBOs pay huge mobile bandwidth savings!).
- **Three.js `renderer.info` inspection:**
  ```ts
  // Log after renderer.render(scene, camera) — set renderer.info.autoReset = false if rendering multiple passes
  const { render, memory, programs } = renderer.info;
  // render.calls, render.triangles, memory.geometries, memory.textures, programs?.length
  ```
  > **Warning:** `renderer.info.memory` reports **live Three.js wrapper handle counts**, NOT exact driver VRAM bytes (and misses raw WebGL buffers/FBOs or driver-retained allocations). Report it alongside calculated texture/FBO byte totals and native GPU profiler captures where available.

---

## 4. Zero-GC Allocation & Heap-Snapshot Profiling for 60 Hz / 120 Hz Loops

Allocating `200 KB/frame` at 60 Hz generates `12 MB/s` of short-lived garbage, triggering frequent V8 Scavenger pauses (`1–4 ms`) and periodic Major Mark-Sweep pauses (`8–25 ms`) that blow `p99`.

### 4.1 4-Step Heap & Leak Audit Protocol

1. **Warm up past cold-start:** Boot the scene, finish incremental shader warmup and initial asset decode, trigger manual GC (`Chrome DevTools → Memory → Collect garbage` or CDP `HeapProfiler.collectGarbage`), and capture **Heap Snapshot 1**.
2. **Run deterministic peak workload:** Replay a fixed-seed 60-second camera orbit + combat/VFX burst + chunk stream/unload sequence (using identical input cadence across baseline and candidate).
3. **Inspect Allocation Timeline & Snapshot Diff:**
   - Capture **Allocation instrumentation on timeline** over 10 seconds of steady gameplay — steady-state gameplay ticks should show a **flat baseline** (near-zero blue allocation bars per frame).
   - Force GC and capture **Heap Snapshot 2** → compare `Objects allocated between Snapshot 1 and Snapshot 2` sorted by `# Delta` / `Size Delta`. Hunt down monotonically growing `Detached HTMLElement`, un-disposed `BufferGeometry`/`Texture`/`Material`, arrow-function closures created per frame, and leaked event listeners.
4. **Scene Reload / Chunk-Cycle Plateau Test (5–10 Cycles):**
   - Load → play 10 s → dispose/unload → repeat 5–10 times.
   - Pass condition: `renderer.info.memory.geometries`, `renderer.info.memory.textures`, `renderer.info.programs.length`, and post-GC JS `usedJSHeapSize` plateau within **`±5%`** after cycle 2 (never stair-stepping upward).

### 4.2 Hot-Loop Zero-GC Ban List (Inside `update(dt)` & `render()`)

| Anti-Pattern in 60 Hz Loop | Hidden Allocation Cost | Zero-GC Replacement |
|---|---|---|
| `vec.clone()`, `new THREE.Vector3()`, `mat.clone()` | Heap object + GC header per call | Module/class scratch `_v0`, `_v1`, `_m0` with `.copy()` / `.set()` |
| `[...arr]`, `arr.map()`, `arr.filter()`, `Object.keys()` | New JS array + iterator closure every frame | Indexed `for (let i = 0; i < count; i++)` + in-place swap-remove |
| `new Float32Array(n)` per upload | Large typed-array churn + driver upload stall | Pre-allocated Structure-of-Arrays (SoA) pool + `gl.bufferSubData` / `addUpdateRange` |
| `el.getBoundingClientRect()` every frame for 3D labels | Forced synchronous DOM layout/reflow (`2–8 ms`!) | Cache HUD rects on `ResizeObserver` or throttled `>= 250 ms` timer; move labels with `transform: translate3d(...)` |
| `material.clone()` on hit-flash or hover | Leaks WebGL program + uniform buffers | Shared material + per-instance attribute or in-place `uniforms.uFlash.value` |
| Inline `glsl` / JSON string concatenation per frame | Short-lived string churn | Pre-build lookup tables, bitfields, and cached text nodes (`textContent` only when integer value changes) |

---

## 5. Thermal Soak & Asymmetric Recovery Hysteresis

A 30-second run on a cool phone or laptop hides **thermal throttling**: mobile SoCs routinely cut GPU/CPU clocks by 30–50% after 3–10 minutes of sustained rendering. A symmetric step-down / step-up threshold causes visible **quality ping-pong** (oscillating DPR/shadows every few seconds).

### 5.1 Asymmetric Thermal Hysteresis Contract

1. **Fast degrade:** Step down 1 quality level when sustained `p95Ms > degradeThresholdMs` (e.g., `1.12 × targetMs`) for `2–3` consecutive evaluation windows (`1.5–3 s`), or immediately on severe frames (`p95Ms > 1.5 × targetMs`).
2. **Slow clean recovery:** Require **`30–60 seconds`** of uninterrupted clean headroom (`p95Ms < 0.72 × targetMs` AND `p99Ms < 0.90 × targetMs`) before stepping back up 1 level.
3. **Thermal latch / re-promotion cap:** If a device degrades twice within 3 minutes after recovering, cap maximum tier for the rest of the session (prevents endless heat-cool oscillation).
4. **Gameplay-first degradation order:**
   1. Internal render scale / DPR cap (keep foreground UI/HUD and hero silhouettes crisp via dual-res split).
   2. Post-process cost & shader `QUALITY_TIER` (disable double-stroke ink, multi-octave hatch crossfade, heavy bloom/DOF).
   3. Shadow update cadence (`60 Hz → 30 Hz → 20 Hz`) and distance LOD bias.
   4. Decorative VFX admission cap (never drop essential combat telegraphs, hit feedback, or occluded hero ghost outlines).
   5. Shadow maps → Tier-0 1-draw blob / analytical sphere contact shadows.

### 5.2 Thermal Soak Test Protocol

Capture three distinct phases on identical seeded camera + peak-event workload (matching screen brightness, power mode, charge state, and ambient temperature across runs):
- **Phase A — Cold Boot & Warmup (0–30 s):** Measure time-to-first-frame, shader compile hitches (`maxMs`), and peak warmup memory.
- **Phase B — Warmed Steady Play (1–3 min):** Establish cool-silicon `p50 / p95 / p99`, draw calls, triangles, and active tier.
- **Phase C — Sustained Thermal Soak (10–20 min or actual product session length):** Record `p50 / p95 / p99` drift, total governor tier transitions, whether thermal latch prevented oscillation, and platform thermal state when accessible (Android ADPF thermal headroom / iOS `ProcessInfo.thermalState`).

---

## 6. Strict `UNVERIFIED` Boundaries & Schema v2 Receipt

Never extrapolate measured desktop or headless results into mobile claims. Use this exact boundary table in every performance report:

| Observed Environment / Tool | What It **VERIFIES** | What Remains Strictly **`UNVERIFIED`** |
|---|---|---|
| **Headless Chromium / Playwright (SwiftShader / ANGLE software)** | Lifecycle teardown, reload memory plateau, JS draw-call/triangle counts, bundle size, zero-GC CPU loop hygiene | GPU frame time, real FPS, fill-rate, overdraw, shader ALU cost, thermal behavior |
| **Desktop GPU (Apple M-series / discrete RTX/AMD)** | Named desktop target pacing, draw/tri/VRAM behavior on that desktop driver | Mobile phone FPS, tile-based GPU bandwidth, mobile DPR fill-rate, phone thermal soak |
| **Android AVD / iOS Simulator** | Functional rendering compatibility, lifecycle pause/resume, WebView wiring | Physical phone GPU frame times, real VRAM pressure, thermal throttling |
| **WebGL2 without `EXT_disjoint_timer_query_webgl2` (or `GPU_DISJOINT_EXT == true`)** | Wall `rAF` delta, active CPU tick ms, Futility Guard activation | Isolated GPU pass ms |
| **`renderer.info.memory` counters only** | JS handle disposal and non-leaking reload plateau | Exact driver VRAM byte residency (requires RenderDoc / Xcode Metal GPU Capture / AGI / `chrome://gpu`) |

### Schema v2 Performance Measurement Receipt Template

Attach alongside before/after diffs per `kernel/VERIFY.md`:

```json
{
  "schema_version": "2",
  "target": {
    "device": "Exact model / CPU / GPU (or UNVERIFIED)",
    "os_browser": "OS version + Browser/WebView version",
    "webgl_renderer": "UNMASKED_RENDERER_WEBGL or UNVERIFIED",
    "viewport_css": "WxH",
    "dpr_and_scale": "dpr=2.0, sceneScale=0.75, qualityTier=1",
    "build_commit": "<git_sha>"
  },
  "workload": {
    "scene_and_seed": "Named scene + deterministic seed + camera path",
    "phase": "cold_start | warmed_2m | thermal_soak_15m | reload_5x",
    "sample_count": 256
  },
  "metrics": {
    "baseline": { "p50_ms": 0, "p95_ms": 0, "p99_ms": 0, "gpu_ema_ms": "UNVERIFIED", "draw_calls": 0, "triangles": 0, "heap_mb_post_gc": 0 },
    "candidate": { "p50_ms": 0, "p95_ms": 0, "p99_ms": 0, "gpu_ema_ms": "UNVERIFIED", "draw_calls": 0, "triangles": 0, "heap_mb_post_gc": 0 }
  },
  "limitations": [
    "Explicit list of every untested device tier, unavailable GPU timer, or estimated VRAM bound"
  ]
}
```
