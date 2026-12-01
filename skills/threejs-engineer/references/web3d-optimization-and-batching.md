# Web3D Optimization, Batching & Zero-GC Frame Loops

Clean-room, strict-TypeScript (`tsc --strict`), zero-GC patterns for Three.js
and raw WebGL2/WebGPU 3D browser games. Techniques adapted from production
mobile Web3D workloads and `kevintngo/procedural-rpg` (`941a4008`, MIT — see
[brushwild-recipe-map.md](brushwild-recipe-map.md)).

> **Evidence boundary:** Code patterns here reduce draw calls, GPU fill, and GC
> pauses by construction, but **never claim mobile FPS, thermal stability, or
> VRAM budgets are met until measured on representative target hardware** (see
> [realtime-3d-profiling-and-budgets.md](../../performance-engineer/references/realtime-3d-profiling-and-budgets.md)).

---

## 1. Static Draw-Call Collapse: `mergeGeometries` + Vertex-Color Baking

When dozens of static props share PBR roughness/metalness and differ only by
albedo tint, bake each part's linear color into a vertex `color` attribute and
merge into one `BufferGeometry` + one shared `MeshStandardMaterial({ vertexColors: true })`.
Always normalize indexed/non-indexed topology and dispose intermediate clones.

```typescript
import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';

export interface StaticBatchPart {
  readonly geometry: THREE.BufferGeometry;
  readonly matrix: THREE.Matrix4;
  readonly colorHex: number;
}

const _tmpColor = new THREE.Color();

export function bakeVertexColorGeometry(
  source: THREE.BufferGeometry,
  matrix: THREE.Matrix4,
  colorHex: number,
): THREE.BufferGeometry {
  // Convert to non-indexed so merged parts share identical attribute layout.
  const geo = source.index ? source.toNonIndexed() : source.clone();
  geo.applyMatrix4(matrix);

  const pos = geo.getAttribute('position');
  const colors = new Float32Array(pos.count * 3);
  _tmpColor.setHex(colorHex); // Three.js converts sRGB hex to linear working space.
  for (let i = 0; i < pos.count; i++) {
    const o = i * 3;
    colors[o] = _tmpColor.r;
    colors[o + 1] = _tmpColor.g;
    colors[o + 2] = _tmpColor.b;
  }
  geo.setAttribute('color', new THREE.BufferAttribute(colors, 3));

  // Strip optional attributes that do not exist across every merged part.
  if (!geo.getAttribute('normal')) geo.computeVertexNormals();
  geo.deleteAttribute('uv1');
  geo.deleteAttribute('tangent');
  return geo;
}

export function buildStaticMergedMesh(
  parts: readonly StaticBatchPart[],
  sharedMaterial: THREE.MeshStandardMaterial,
): THREE.Mesh {
  if (parts.length === 0) {
    throw new RangeError('buildStaticMergedMesh requires at least one part');
  }
  const baked: THREE.BufferGeometry[] = [];
  try {
    for (let i = 0; i < parts.length; i++) {
      const p = parts[i];
      baked.push(bakeVertexColorGeometry(p.geometry, p.matrix, p.colorHex));
    }
    const merged = mergeGeometries(baked, false);
    if (!merged) {
      throw new Error('mergeGeometries failed: mismatched vertex attributes across parts');
    }
    merged.computeBoundingSphere();
    sharedMaterial.vertexColors = true;
    const mesh = new THREE.Mesh(merged, sharedMaterial);
    mesh.matrixAutoUpdate = false;
    mesh.updateMatrix();
    return mesh;
  } finally {
    // Caller retains ownership of source geometries and sharedMaterial; dispose baked intermediates.
    for (let i = 0; i < baked.length; i++) baked[i].dispose();
  }
}
```

---

## 2. Dynamic `InstancedMesh` Swap-Remove & `BatchedMesh` Culling

### 2.1 O(1) Swap-Remove `DynamicInstancedPool`

Append-only `InstancedMesh` wrappers leak slots on despawn. Track stable
integer handles with parallel `handleToSlot` / `slotToHandle` `Int32Array`
tables so removal swaps the last active slot into the vacated slot in O(1) with
zero heap allocation.

```typescript
import * as THREE from 'three';

export class DynamicInstancedPool {
  public readonly mesh: THREE.InstancedMesh;
  private readonly capacity: number;
  private readonly handleToSlot: Int32Array;
  private readonly slotToHandle: Int32Array;
  private readonly freeHandles: Int32Array;
  private freeTop: number;
  private activeCount = 0;
  private dirty = false;
  private disposed = false;

  private readonly _mat = new THREE.Matrix4();
  private readonly _swapMat = new THREE.Matrix4();
  private readonly _pos = new THREE.Vector3();
  private readonly _quat = new THREE.Quaternion();
  private readonly _scale = new THREE.Vector3();

  constructor(
    geometry: THREE.BufferGeometry,
    material: THREE.Material,
    capacity: number,
  ) {
    if (!Number.isInteger(capacity) || capacity <= 0) {
      throw new RangeError('capacity must be a positive integer');
    }
    this.capacity = capacity;
    this.mesh = new THREE.InstancedMesh(geometry, material, capacity);
    this.mesh.count = 0;
    this.mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    // Keep frustumCulled=false only if instances scatter widely across the world;
    // otherwise maintain an explicit boundingSphere around the active region.
    this.mesh.frustumCulled = false;

    this.handleToSlot = new Int32Array(capacity).fill(-1);
    this.slotToHandle = new Int32Array(capacity).fill(-1);
    this.freeHandles = new Int32Array(capacity);
    for (let i = 0; i < capacity; i++) this.freeHandles[i] = capacity - 1 - i;
    this.freeTop = capacity;
  }

  public get count(): number {
    return this.activeCount;
  }

  public spawn(
    px: number, py: number, pz: number,
    rotY = 0,
    sx = 1, sy = sx, sz = sx,
  ): number {
    if (this.freeTop === 0) return -1;
    const handle = this.freeHandles[--this.freeTop];
    const slot = this.activeCount++;
    this.handleToSlot[handle] = slot;
    this.slotToHandle[slot] = handle;
    this.writeSlot(slot, px, py, pz, rotY, sx, sy, sz);
    this.mesh.count = this.activeCount;
    return handle;
  }

  public update(
    handle: number,
    px: number, py: number, pz: number,
    rotY = 0,
    sx = 1, sy = sx, sz = sx,
  ): void {
    if (handle < 0 || handle >= this.capacity) return;
    const slot = this.handleToSlot[handle];
    if (slot < 0) return;
    this.writeSlot(slot, px, py, pz, rotY, sx, sy, sz);
  }

  public remove(handle: number): boolean {
    if (handle < 0 || handle >= this.capacity) return false;
    const slot = this.handleToSlot[handle];
    if (slot < 0) return false;

    const lastSlot = --this.activeCount;
    if (slot !== lastSlot) {
      const movedHandle = this.slotToHandle[lastSlot];
      this.mesh.getMatrixAt(lastSlot, this._swapMat);
      this.mesh.setMatrixAt(slot, this._swapMat);
      this.slotToHandle[slot] = movedHandle;
      this.handleToSlot[movedHandle] = slot;
    }
    this.slotToHandle[lastSlot] = -1;
    this.handleToSlot[handle] = -1;
    this.freeHandles[this.freeTop++] = handle;
    this.mesh.count = this.activeCount;
    this.dirty = true;
    return true;
  }

  public commit(): void {
    if (!this.dirty) return;
    this.mesh.instanceMatrix.needsUpdate = true;
    this.dirty = false;
  }

  public dispose(): void {
    if (this.disposed) return;
    this.disposed = true;
    this.mesh.dispose(); // Borrowed geometry/material stay owned by caller.
  }

  private writeSlot(
    slot: number,
    px: number, py: number, pz: number,
    rotY: number,
    sx: number, sy: number, sz: number,
  ): void {
    this._pos.set(px, py, pz);
    this._quat.setFromAxisAngle(THREE.Object3D.DEFAULT_UP, rotY);
    this._scale.set(sx, sy, sz);
    this._mat.compose(this._pos, this._quat, this._scale);
    this.mesh.setMatrixAt(slot, this._mat);
    this.dirty = true;
  }
}
```

### 2.2 `BatchedMesh` Multi-Geometry Collapse & Per-Instance Culling

When distinct prop silhouettes share one material (for example, 12 rock/crate
variants using one atlas/vertex-color material), `THREE.BatchedMesh` renders
all variants in **one draw call** while allowing per-instance visibility and
built-in per-instance frustum culling (`perObjectFrustumCulled = true`).

```typescript
import * as THREE from 'three';

export interface BatchedPropEntry {
  readonly instanceId: number;
  readonly cx: number;
  readonly cy: number;
  readonly cz: number;
  readonly maxDistSq: number;
}

export class DistanceCulledPropBatch {
  public readonly mesh: THREE.BatchedMesh;
  private readonly entries: BatchedPropEntry[] = [];
  private disposed = false;

  constructor(
    maxInstances: number,
    maxVertices: number,
    maxIndices: number,
    material: THREE.Material,
  ) {
    this.mesh = new THREE.BatchedMesh(maxInstances, maxVertices, maxIndices, material);
    this.mesh.perObjectFrustumCulled = true;
    this.mesh.sortObjects = false; // Opaque props benefit from front-to-back or disabled sort.
  }

  public registerGeometry(geometry: THREE.BufferGeometry): number {
    return this.mesh.addGeometry(geometry);
  }

  public addProp(
    geometryId: number,
    matrix: THREE.Matrix4,
    cx: number, cy: number, cz: number,
    maxDistance: number,
  ): number {
    const instanceId = this.mesh.addInstance(geometryId);
    this.mesh.setMatrixAt(instanceId, matrix);
    this.entries.push({ instanceId, cx, cy, cz, maxDistSq: maxDistance * maxDistance });
    return instanceId;
  }

  public updateDistanceCulling(camX: number, camY: number, camZ: number): void {
    for (let i = 0; i < this.entries.length; i++) {
      const e = this.entries[i];
      const dx = e.cx - camX;
      const dy = e.cy - camY;
      const dz = e.cz - camZ;
      const visible = dx * dx + dy * dy + dz * dz <= e.maxDistSq;
      this.mesh.setVisibleAt(e.instanceId, visible);
    }
  }

  public dispose(): void {
    if (this.disposed) return;
    this.disposed = true;
    this.mesh.dispose(); // Caller disposes shared material separately.
  }
}
```

---

## 3. Tier-0 Shadows & Shadow-Hz Throttling

Real-time shadow maps are often the #1 mobile draw-call and fill-rate budget
breaker (every shadow-casting object renders twice). Use a 3-tier ladder:

1. **Tier 0 (Ultra-Low / Mobile Low):** Disable `renderer.shadowMap.enabled`;
   use either **analytical ray-sphere soft shadows + disc contact AO** or a
   **1-draw `BlobShadowBatch`**.
2. **Tier 1 (Mobile Medium):** Single `1024px` directional shadow map with
   **Shadow-Hz Throttling** (`autoUpdate = false`, refresh at 15–30 Hz or when
   a caster/sun moves).
3. **Tier 2 (Desktop / High):** `2048px` directional shadow map with tight
   camera-snapped orthographic frustum (snapped to texel increments to prevent
   shadow-edge swimming).

### 3.1 Analytical Ray-Sphere Soft Shadows + Disc Contact AO (Zero Shadow Map)

Pack the top `N <= 24` nearest dynamic entities into a preallocated `vec4`
uniform array (`xyz = center, w = radius`). Evaluate soft directional shadow
and ground contact AO directly in the ground fragment shader — zero extra
shadow passes.

```typescript
import * as THREE from 'three';

export const MAX_ANALYTIC_CASTERS = 24;

export interface ShadowCasterSource {
  readonly x: number;
  readonly y: number;
  readonly z: number;
  readonly radius: number;
  readonly active: boolean;
}

export class AnalyticShadowPacker {
  /** Packed as vec4(x, y, z, radius) * MAX_ANALYTIC_CASTERS. */
  public readonly uniformData: THREE.Vector4[];
  public activeCount = 0;
  private readonly distSqScratch = new Float32Array(MAX_ANALYTIC_CASTERS);
  private readonly idxScratch = new Int32Array(MAX_ANALYTIC_CASTERS);

  constructor() {
    this.uniformData = Array.from(
      { length: MAX_ANALYTIC_CASTERS },
      () => new THREE.Vector4(0, -9999, 0, 0),
    );
  }

  /** Selects up to MAX_ANALYTIC_CASTERS nearest to focus point with zero allocations. */
  public packNearest(
    sources: readonly ShadowCasterSource[],
    focusX: number,
    focusZ: number,
    maxDist: number,
  ): number {
    const maxDistSq = maxDist * maxDist;
    let count = 0;
    let worstSlot = 0;
    let worstDistSq = -1;

    for (let i = 0; i < sources.length; i++) {
      const s = sources[i];
      if (!s.active || s.radius <= 0) continue;
      const dx = s.x - focusX;
      const dz = s.z - focusZ;
      const d2 = dx * dx + dz * dz;
      if (d2 > maxDistSq) continue;

      if (count < MAX_ANALYTIC_CASTERS) {
        this.distSqScratch[count] = d2;
        this.idxScratch[count] = i;
        if (d2 > worstDistSq) {
          worstDistSq = d2;
          worstSlot = count;
        }
        count++;
      } else if (d2 < worstDistSq) {
        this.distSqScratch[worstSlot] = d2;
        this.idxScratch[worstSlot] = i;
        worstDistSq = -1;
        for (let k = 0; k < MAX_ANALYTIC_CASTERS; k++) {
          if (this.distSqScratch[k] > worstDistSq) {
            worstDistSq = this.distSqScratch[k];
            worstSlot = k;
          }
        }
      }
    }

    for (let k = 0; k < count; k++) {
      const s = sources[this.idxScratch[k]];
      this.uniformData[k].set(s.x, s.y, s.z, s.radius);
    }
    this.activeCount = count;
    return count;
  }
}

/**
 * Injects analytical ray-sphere soft shadow + disc contact AO into a ground
 * MeshStandardMaterial with a deterministic customProgramCacheKey.
 */
export function attachAnalyticGroundShadows(
  material: THREE.MeshStandardMaterial,
  packer: AnalyticShadowPacker,
  sunDirUniform: { value: THREE.Vector3 },
): { uCasterCount: { value: number } } {
  const uCasterCount = { value: 0 };
  material.customProgramCacheKey = () => `analytic-ground-shadows-v1-${MAX_ANALYTIC_CASTERS}`;
  material.onBeforeCompile = (shader) => {
    shader.uniforms.uCasters = { value: packer.uniformData };
    shader.uniforms.uCasterCount = uCasterCount;
    shader.uniforms.uSunDir = sunDirUniform;

    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', `#include <common>\nvarying vec3 vAnalyticWorldPos;`)
      .replace(
        '#include <worldpos_vertex>',
        `#include <worldpos_vertex>\nvAnalyticWorldPos = (modelMatrix * vec4(transformed, 1.0)).xyz;`,
      );

    shader.fragmentShader = shader.fragmentShader
      .replace(
        '#include <common>',
        `#include <common>
        uniform vec4 uCasters[${MAX_ANALYTIC_CASTERS}];
        uniform int uCasterCount;
        uniform vec3 uSunDir;
        varying vec3 vAnalyticWorldPos;

        float evalSphereSoftShadow(vec3 p, vec3 sunDir, vec3 center, float radius, float softness) {
          vec3 oc = center - p;
          float t = dot(oc, sunDir);
          if (t <= 0.0) return 1.0;
          vec3 closest = oc - sunDir * t;
          float d = length(closest);
          float penumbra = radius * softness * (0.25 + t * 0.12);
          return smoothstep(radius - penumbra, radius + penumbra, d);
        }

        float evalContactDiscAO(vec3 p, vec3 center, float radius) {
          vec2 d = p.xz - center.xz;
          float h = max(center.y - p.y, 0.0);
          float reach = radius * 1.35;
          float r2 = dot(d, d) / max(reach * reach, 1e-4);
          float heightFade = exp(-h * 1.4);
          return 1.0 - 0.42 * heightFade * exp(-r2 * 2.2);
        }`,
      )
      .replace(
        '#include <dithering_fragment>',
        `float analyticVis = 1.0;
        float contactAo = 1.0;
        vec3 sDir = normalize(uSunDir);
        for (int i = 0; i < ${MAX_ANALYTIC_CASTERS}; i++) {
          if (i >= uCasterCount) break;
          vec4 c = uCasters[i];
          analyticVis = min(analyticVis, evalSphereSoftShadow(vAnalyticWorldPos, sDir, c.xyz, c.w, 0.45));
          contactAo = min(contactAo, evalContactDiscAO(vAnalyticWorldPos, c.xyz, c.w));
        }
        // Hue-shift shadow tint slightly cool instead of crushing to dead black.
        vec3 shadowTint = mix(vec3(0.58, 0.62, 0.72), vec3(1.0), analyticVis);
        gl_FragColor.rgb *= shadowTint * contactAo;
        #include <dithering_fragment>`,
      );
  };
  material.needsUpdate = true;
  return { uCasterCount };
}
```

### 3.2 1-Draw `BlobShadowBatch` & Shadow-Hz Throttling

For ultra-low tiers where even a 24-caster ground loop is over fragment budget,
render soft radial contact quads in **1 instanced draw call** (`depthWrite: false`,
`polygonOffset: true`). When real shadow maps *are* enabled on Tier 1+, throttle
updates instead of re-rendering shadow maps every frame when the scene is static.

```typescript
import * as THREE from 'three';

export class BlobShadowBatch {
  public readonly mesh: THREE.InstancedMesh;
  private readonly ownedGeo: THREE.PlaneGeometry;
  private readonly ownedMat: THREE.ShaderMaterial;
  private readonly _mat = new THREE.Matrix4();
  private readonly _pos = new THREE.Vector3();
  private readonly _quat = new THREE.Quaternion().setFromAxisAngle(
    new THREE.Vector3(1, 0, 0),
    -Math.PI / 2,
  );
  private readonly _scale = new THREE.Vector3();
  private count = 0;
  private disposed = false;

  constructor(private readonly capacity: number, opacity = 0.42) {
    this.ownedGeo = new THREE.PlaneGeometry(2, 2);
    this.ownedMat = new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      polygonOffset: true,
      polygonOffsetFactor: -1,
      uniforms: { uOpacity: { value: opacity } },
      vertexShader: /* glsl */ `
        varying vec2 vUv;
        void main() {
          vUv = uv;
          gl_Position = projectionMatrix * modelViewMatrix * instanceMatrix * vec4(position, 1.0);
        }
      `,
      fragmentShader: /* glsl */ `
        uniform float uOpacity;
        varying vec2 vUv;
        void main() {
          vec2 d = vUv * 2.0 - 1.0;
          float r2 = dot(d, d);
          if (r2 > 1.0) discard;
          float a = uOpacity * (1.0 - smoothstep(0.15, 1.0, r2));
          gl_FragColor = vec4(0.08, 0.10, 0.16, a);
        }
      `,
    });
    this.mesh = new THREE.InstancedMesh(this.ownedGeo, this.ownedMat, capacity);
    this.mesh.count = 0;
    this.mesh.frustumCulled = false;
    this.mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
  }

  public beginFrame(): void {
    this.count = 0;
  }

  public push(x: number, groundY: number, z: number, radius: number, heightAboveGround = 0): void {
    if (this.count >= this.capacity) return;
    const scale = radius * (1 + Math.min(heightAboveGround, 4) * 0.12);
    this._pos.set(x, groundY + 0.02, z);
    this._scale.set(scale, scale, 1);
    this._mat.compose(this._pos, this._quat, this._scale);
    this.mesh.setMatrixAt(this.count++, this._mat);
  }

  public commit(): void {
    this.mesh.count = this.count;
    this.mesh.instanceMatrix.needsUpdate = true;
  }

  public dispose(): void {
    if (this.disposed) return;
    this.disposed = true;
    this.mesh.dispose();
    this.ownedGeo.dispose();
    this.ownedMat.dispose();
  }
}

export class ShadowMapThrottle {
  private accumulator = 0;
  private forceNext = true;

  constructor(
    private readonly renderer: THREE.WebGLRenderer,
    private updateHz = 30,
  ) {
    this.renderer.shadowMap.autoUpdate = false;
  }

  public setUpdateHz(hz: number): void {
    this.updateHz = Math.max(0, hz);
  }

  public markDirty(): void {
    this.forceNext = true;
  }

  public tick(deltaSeconds: number, hasMovingCasters: boolean): void {
    if (!this.renderer.shadowMap.enabled) return;
    if (this.forceNext) {
      this.renderer.shadowMap.needsUpdate = true;
      this.accumulator = 0;
      this.forceNext = false;
      return;
    }
    if (!hasMovingCasters || this.updateHz <= 0) return;
    this.accumulator += deltaSeconds;
    const interval = 1 / this.updateHz;
    if (this.accumulator >= interval) {
      this.accumulator %= interval;
      this.renderer.shadowMap.needsUpdate = true;
    }
  }
}
```

---

## 4. Adaptive Resolution Governor (Async GPU Timer + Futility Guard + Thermal Hysteresis)

Naive resolution scalers destroy sharpness whenever a game is **CPU-bound or
vsync-capped**: frame time stays at 16.7 ms or 33.3 ms even at `0.5x` scale,
so the scaler keeps ratcheting downward to the floor. Combine three guards:

1. **Async WebGL2 GPU Timer (`EXT_disjoint_timer_query_webgl2`):** Read
   completed queries 2–4 frames later without stalling (`QUERY_RESULT_AVAILABLE`
   + `!GPU_DISJOINT_EXT`).
2. **CPU EMA Fallback + Futility Guard:** When GPU timer queries are absent
   (Safari / mobile webviews), fall back to wall `rAF` frame-time EMA compared
   against **frame-time** thresholds (`targetFrameHighMs = 18.5 ms`,
   `targetFrameLowMs = 17.2 ms`, ignoring tab-pause spikes `> 100 ms`) — never
   GPU-only `13.0 ms`, which would clash with smooth 60 Hz vsync (`16.67 ms`).
   Track consecutive futile downscales (`futileSteps >= 2` where frame time
   fails to drop by `>= 6%`); when futility trips, **snap scale back to
   baseline** and hold for a cooldown window (`holdIntervals = 30`).
3. **Thermal Hysteresis (Rolling `Float32Array(256)` p95):** Track p95 wall
   frame times in a ring buffer; drop quality tier quickly on sustained spikes
   (`> dropTierFloorMs`), and require a clean recovery window (e.g., `45 s` at
   `<= recoverTierCeilingMs`) before stepping back up so mobile SoCs do not
   oscillate thermally.

```typescript
export interface GovernorConfig {
  readonly minScale: number;
  readonly maxScale: number;
  readonly startScale: number;
  /** Async GPU timer thresholds (used when EXT_disjoint_timer_query_webgl2 is active). */
  readonly targetGpuLowMs: number;
  readonly targetGpuHighMs: number;
  /** Wall rAF frame-time thresholds (used when GPU timers are absent, e.g. Safari/iOS). */
  readonly targetFrameLowMs: number;
  readonly targetFrameHighMs: number;
  /** Rolling wall p95 frame-time thresholds for thermal quality-tier hysteresis. */
  readonly dropTierFloorMs: number;
  readonly recoverTierCeilingMs: number;
  /** Ignore tab-switch / background-resume frame spikes above this duration (ms). */
  readonly maxValidFrameMs: number;
  readonly futileLimit: number;
  readonly holdIntervals: number;
  readonly recoverySeconds: number;
  readonly sampleWindow: number;
}

export const DEFAULT_GOVERNOR_CONFIG: GovernorConfig = {
  minScale: 0.5,
  maxScale: 1.5,
  startScale: 1.0,
  targetGpuLowMs: 8.5,
  targetGpuHighMs: 13.0,
  targetFrameLowMs: 17.2,
  targetFrameHighMs: 18.5,
  dropTierFloorMs: 19.0,
  recoverTierCeilingMs: 17.2,
  maxValidFrameMs: 100.0,
  futileLimit: 2,
  holdIntervals: 30,
  recoverySeconds: 45,
  sampleWindow: 256,
};

export interface GovernorStepResult {
  scaleChanged: boolean;
  tierChanged: boolean;
}

interface DisjointTimerExt {
  readonly TIME_ELAPSED_EXT: number;
  readonly GPU_DISJOINT_EXT: number;
}

export class AdaptiveResolutionGovernor {
  public scale: number;
  public qualityTier: 0 | 1 | 2 = 2;

  private readonly gl: WebGL2RenderingContext;
  private readonly timerExt: DisjointTimerExt | null;
  private readonly pendingQueries: WebGLQuery[] = [];
  private activeQuery: WebGLQuery | null = null;

  private readonly frameRing: Float32Array;
  private readonly sortScratch: Float32Array;
  private readonly stepResult: GovernorStepResult = { scaleChanged: false, tierChanged: false };
  private ringHead = 0;
  private ringFilled = 0;

  private gpuEmaMs = 0;
  private cpuEmaMs = 16.67;
  private prevDownscaleMs = 0;
  private futileCount = 0;
  private holdCounter = 0;
  private evalAccumulatorSec = 0;
  private cleanRecoverySec = 0;

  constructor(
    gl: WebGL2RenderingContext,
    private readonly cfg: GovernorConfig = DEFAULT_GOVERNOR_CONFIG,
  ) {
    this.gl = gl;
    this.scale = cfg.startScale;
    this.timerExt = gl.getExtension('EXT_disjoint_timer_query_webgl2') as DisjointTimerExt | null;
    this.frameRing = new Float32Array(cfg.sampleWindow);
    this.sortScratch = new Float32Array(cfg.sampleWindow);
  }

  public beginGpuFrame(): void {
    if (!this.timerExt || this.pendingQueries.length >= 6) return;
    const q = this.gl.createQuery();
    if (!q) return;
    this.gl.beginQuery(this.timerExt.TIME_ELAPSED_EXT, q);
    this.activeQuery = q;
  }

  public endGpuFrame(): void {
    if (!this.timerExt || !this.activeQuery) return;
    this.gl.endQuery(this.timerExt.TIME_ELAPSED_EXT);
    this.pendingQueries.push(this.activeQuery);
    this.activeQuery = null;
  }

  /** Zero-GC per-frame update; writes into `out` (or internal reusable scratch struct). */
  public pollAndUpdate(
    frameMs: number,
    out: GovernorStepResult = this.stepResult,
  ): GovernorStepResult {
    out.scaleChanged = false;
    out.tierChanged = false;

    const gpuSample = this.pollCompletedGpuMs();
    if (gpuSample !== null) {
      this.gpuEmaMs = this.gpuEmaMs === 0 ? gpuSample : this.gpuEmaMs * 0.85 + gpuSample * 0.15;
    }

    // Discard invalid or tab-pause/background-resume frame spikes before touching EMA/p95.
    if (!Number.isFinite(frameMs) || frameMs <= 0 || frameMs > this.cfg.maxValidFrameMs) {
      return out;
    }

    this.recordFrameSample(frameMs);
    this.cpuEmaMs = this.cpuEmaMs * 0.9 + frameMs * 0.1;

    this.evalAccumulatorSec += frameMs * 0.001;
    if (this.evalAccumulatorSec < 0.5) {
      return out;
    }
    const elapsedSec = this.evalAccumulatorSec;
    this.evalAccumulatorSec = 0;

    const prevScale = this.scale;
    const prevTier = this.qualityTier;
    const usingGpu = gpuSample !== null || this.gpuEmaMs > 0;
    const metricMs = usingGpu ? this.gpuEmaMs : this.cpuEmaMs;
    const highThresholdMs = usingGpu ? this.cfg.targetGpuHighMs : this.cfg.targetFrameHighMs;
    const lowThresholdMs = usingGpu ? this.cfg.targetGpuLowMs : this.cfg.targetFrameLowMs;
    // Without GPU timing, recover back up to startScale without blindly supersampling past vsync.
    const upscaleCap = usingGpu ? this.cfg.maxScale : this.cfg.startScale;

    if (this.holdCounter > 0) {
      this.holdCounter--;
    } else if (metricMs > highThresholdMs) {
      if (!usingGpu && this.prevDownscaleMs > 0) {
        const improved = metricMs < this.prevDownscaleMs * 0.94;
        this.futileCount = improved ? 0 : this.futileCount + 1;
        if (this.futileCount >= this.cfg.futileLimit) {
          // CPU or vsync bottleneck detected: restore baseline scale and pause scaling.
          this.scale = this.cfg.startScale;
          this.futileCount = 0;
          this.prevDownscaleMs = 0;
          this.holdCounter = this.cfg.holdIntervals;
        }
      }
      if (this.holdCounter === 0 && this.scale > this.cfg.minScale) {
        this.prevDownscaleMs = metricMs;
        this.scale = Math.max(this.cfg.minScale, Number((this.scale - 0.1).toFixed(2)));
      }
    } else if (metricMs <= lowThresholdMs && this.scale < upscaleCap) {
      this.futileCount = 0;
      this.prevDownscaleMs = 0;
      this.scale = Math.min(upscaleCap, Number((this.scale + 0.05).toFixed(2)));
    }

    // Thermal hysteresis on quality tier using wall p95 frame time.
    const p95 = this.computeP95Ms();
    if (this.scale <= this.cfg.minScale + 0.01 && p95 > this.cfg.dropTierFloorMs) {
      this.cleanRecoverySec = 0;
      if (this.qualityTier > 0) this.qualityTier = (this.qualityTier - 1) as 0 | 1 | 2;
    } else if (p95 <= this.cfg.recoverTierCeilingMs) {
      this.cleanRecoverySec += elapsedSec;
      if (this.cleanRecoverySec >= this.cfg.recoverySeconds && this.qualityTier < 2) {
        this.qualityTier = (this.qualityTier + 1) as 0 | 1 | 2;
        this.cleanRecoverySec = 0;
      }
    } else {
      this.cleanRecoverySec = 0;
    }

    out.scaleChanged = this.scale !== prevScale;
    out.tierChanged = this.qualityTier !== prevTier;
    return out;
  }

  public dispose(): void {
    if (this.activeQuery && this.timerExt) {
      this.gl.endQuery(this.timerExt.TIME_ELAPSED_EXT);
      this.gl.deleteQuery(this.activeQuery);
      this.activeQuery = null;
    }
    for (let i = 0; i < this.pendingQueries.length; i++) {
      this.gl.deleteQuery(this.pendingQueries[i]);
    }
    this.pendingQueries.length = 0;
  }

  private pollCompletedGpuMs(): number | null {
    if (!this.timerExt || this.pendingQueries.length === 0) return null;
    let latestMs: number | null = null;
    const disjoint = Boolean(this.gl.getParameter(this.timerExt.GPU_DISJOINT_EXT));

    while (this.pendingQueries.length > 0) {
      const q = this.pendingQueries[0];
      const ready = Boolean(this.gl.getQueryParameter(q, this.gl.QUERY_RESULT_AVAILABLE));
      if (!ready) break;
      this.pendingQueries.shift();
      if (!disjoint) {
        const ns = Number(this.gl.getQueryParameter(q, this.gl.QUERY_RESULT));
        latestMs = ns * 1e-6;
      }
      this.gl.deleteQuery(q);
    }
    return latestMs;
  }

  private recordFrameSample(frameMs: number): void {
    this.frameRing[this.ringHead] = frameMs;
    this.ringHead = (this.ringHead + 1) % this.frameRing.length;
    if (this.ringFilled < this.frameRing.length) this.ringFilled++;
  }

  private computeP95Ms(): number {
    if (this.ringFilled === 0) return this.cpuEmaMs;
    for (let i = 0; i < this.ringFilled; i++) this.sortScratch[i] = this.frameRing[i];
    const view = this.sortScratch.subarray(0, this.ringFilled);
    view.sort();
    const idx = Math.min(this.ringFilled - 1, Math.floor(this.ringFilled * 0.95));
    return view[idx];
  }
}
```

---

## 5. Dual-Resolution FBO Split + Bilateral Depth-Aware Upsampling

Run expensive world lighting, foliage, or NPR passes into an adaptive low-res
`WebGLRenderTarget` (`0.45–1.0x`), while keeping foreground characters, crisp
outlines, and UI at native DPR (capped at `<= 2`). Standard bilinear upsampling
bleeds background color across foreground silhouettes; use a 4-tap **bilateral
depth-aware upsample** that rejects samples whose relative depth differs by
more than ~4%.

```typescript
import * as THREE from 'three';

export class DualResRenderTargets {
  public readonly colorType: THREE.TextureDataType;
  public readonly worldTarget: THREE.WebGLRenderTarget;
  public readonly foregroundTarget: THREE.WebGLRenderTarget;
  private disposed = false;

  constructor(
    renderer: THREE.WebGLRenderer,
    cssWidth: number,
    cssHeight: number,
    worldScale: number,
    maxDpr = 2,
  ) {
    const dpr = Math.min(window.devicePixelRatio || 1, maxDpr);
    const fullW = Math.max(1, Math.round(cssWidth * dpr));
    const fullH = Math.max(1, Math.round(cssHeight * dpr));
    const lowW = Math.max(1, Math.round(cssWidth * worldScale));
    const lowH = Math.max(1, Math.round(cssHeight * worldScale));

    // Gate HalfFloatType on actual render-target extension support (fallback to UnsignedByteType).
    const supportsHalfFloat =
      renderer.extensions.has('EXT_color_buffer_half_float') ||
      renderer.extensions.has('EXT_color_buffer_float');
    this.colorType = supportsHalfFloat ? THREE.HalfFloatType : THREE.UnsignedByteType;

    this.worldTarget = new THREE.WebGLRenderTarget(lowW, lowH, {
      type: this.colorType,
      minFilter: THREE.LinearFilter,
      magFilter: THREE.LinearFilter,
      depthTexture: new THREE.DepthTexture(lowW, lowH, THREE.UnsignedIntType),
    });

    this.foregroundTarget = new THREE.WebGLRenderTarget(fullW, fullH, {
      type: this.colorType,
      minFilter: THREE.LinearFilter,
      magFilter: THREE.LinearFilter,
      depthTexture: new THREE.DepthTexture(fullW, fullH, THREE.UnsignedIntType),
    });
  }

  public resize(cssWidth: number, cssHeight: number, worldScale: number, maxDpr = 2): void {
    const dpr = Math.min(window.devicePixelRatio || 1, maxDpr);
    this.worldTarget.setSize(
      Math.max(1, Math.round(cssWidth * worldScale)),
      Math.max(1, Math.round(cssHeight * worldScale)),
    );
    this.foregroundTarget.setSize(
      Math.max(1, Math.round(cssWidth * dpr)),
      Math.max(1, Math.round(cssHeight * dpr)),
    );
  }

  public dispose(): void {
    if (this.disposed) return;
    this.disposed = true;
    this.worldTarget.depthTexture?.dispose();
    this.worldTarget.dispose();
    this.foregroundTarget.depthTexture?.dispose();
    this.foregroundTarget.dispose();
  }
}
```

GLSL ES 3.00 bilateral depth-aware upsample helper (run in the native-DPR
composite pass; linearizes hardware perspective `THREE.DepthTexture` `[0, 1]`
samples into eye-space units `[uNear, uFar]` before bilateral comparison):

```glsl
// Convert WebGL perspective hardware depth [0, 1] to linear eye-space depth [uNear, uFar].
float linearizeDepth(float rawDepth, float uNear, float uFar) {
  float zNdc = rawDepth * 2.0 - 1.0;
  return (2.0 * uNear * uFar) / max(uFar + uNear - zNdc * (uFar - uNear), 1e-5);
}

// Sample low-res world color using nearest-depth bilateral weights (4% rel clamp).
// Pass fullLinearDepth = linearizeDepth(texture(fullDepth, uv).r, uNear, uFar).
vec4 bilateralUpsample(
  sampler2D lowColor,
  sampler2D lowDepth,
  vec2 uv,
  vec2 lowTexelSize,
  float fullLinearDepth,
  float uNear,
  float uFar
) {
  vec2 base = (floor(uv / lowTexelSize - 0.5) + 0.5) * lowTexelSize;
  vec2 f = clamp((uv - base) / lowTexelSize, 0.0, 1.0);

  vec2 offs[4];
  offs[0] = vec2(0.0, 0.0);
  offs[1] = vec2(lowTexelSize.x, 0.0);
  offs[2] = vec2(0.0, lowTexelSize.y);
  offs[3] = lowTexelSize;

  float bWeights[4];
  bWeights[0] = (1.0 - f.x) * (1.0 - f.y);
  bWeights[1] = f.x * (1.0 - f.y);
  bWeights[2] = (1.0 - f.x) * f.y;
  bWeights[3] = f.x * f.y;

  vec4 sum = vec4(0.0);
  float wSum = 0.0;
  float eps = max(fullLinearDepth * 0.04, 1e-3);

  for (int i = 0; i < 4; i++) {
    vec2 sUv = base + offs[i];
    float d = linearizeDepth(texture(lowDepth, sUv).r, uNear, uFar);
    float depthW = 1.0 / (1.0 + abs(d - fullLinearDepth) / eps);
    float w = bWeights[i] * depthW;
    sum += texture(lowColor, sUv) * w;
    wSum += w;
  }
  return wSum > 1e-5 ? sum / wSum : texture(lowColor, uv);
}
```

---

## 6. Incremental Shader Warmup, `#include` Assembler & Vite GLSL Slimmer

### 6.1 Incremental Per-Frame Shader Warmup

Compiling every enemy/biome shader on frame 1 causes 300–1500 ms mobile hitches.
Queue archetypes and compile **1 item per frame** after the playable shell boots.

```typescript
import * as THREE from 'three';

export interface WarmupTask {
  readonly label: string;
  readonly object: THREE.Object3D;
}

export class ShaderWarmupQueue {
  private readonly queue: WarmupTask[] = [];
  private cursor = 0;
  private readonly scratchScene = new THREE.Scene();

  public enqueue(task: WarmupTask): void {
    this.queue.push(task);
  }

  public get done(): boolean {
    return this.cursor >= this.queue.length;
  }

  /** Compiles at most `budgetPerFrame` entries per frame (default 1). */
  public step(
    renderer: THREE.WebGLRenderer,
    camera: THREE.Camera,
    budgetPerFrame = 1,
  ): number {
    let compiled = 0;
    while (compiled < budgetPerFrame && this.cursor < this.queue.length) {
      const task = this.queue[this.cursor++];
      const prevParent = task.object.parent;
      const prevVisible = task.object.visible;
      task.object.visible = true;
      if (!prevParent) this.scratchScene.add(task.object);
      renderer.compile(prevParent ? task.object : this.scratchScene, camera);
      if (!prevParent) this.scratchScene.remove(task.object);
      task.object.visible = prevVisible;
      compiled++;
    }
    return compiled;
  }
}
```

### 6.2 Deduplicated `#include` Shader Assembler

```typescript
export function assembleGlsl(
  entrySource: string,
  chunks: Readonly<Record<string, string>>,
  defines: Readonly<Record<string, string | number>> = {},
): string {
  const included = new Set<string>();
  const resolve = (src: string, stack: Set<string>): string =>
    src.replace(/^\s*#include\s+<([a-zA-Z0-9_./-]+)>\s*$/gm, (_m, name: string) => {
      if (included.has(name)) return '';
      if (stack.has(name)) throw new Error(`Circular GLSL include: ${name}`);
      const chunk = chunks[name];
      if (chunk === undefined) throw new Error(`Missing GLSL chunk: ${name}`);
      included.add(name);
      stack.add(name);
      const out = resolve(chunk, stack);
      stack.delete(name);
      return out;
    });

  const headerLines = Object.entries(defines).map(([k, v]) => `#define ${k} ${v}`);
  const body = resolve(entrySource, new Set<string>());
  if (headerLines.length === 0) return body;
  const versionMatch = /^#version\s+[^\n]+\n/.exec(body);
  if (versionMatch) {
    return `${versionMatch[0]}${headerLines.join('\n')}\n${body.slice(versionMatch[0].length)}`;
  }
  return `${headerLines.join('\n')}\n${body}`;
}
```

### 6.3 Build-Time Vite GLSL Whitespace Stripper Plugin Pattern

Trim leading indentation, blank lines, and `//` line comments inside tagged
``glsl`...` `` template literals during production builds without disturbing
`#` preprocessor directives or `${...}` interpolations:

```typescript
// tools/vite-plugin-glsl-slim.ts (clean-room pattern inspired by Brushwild)
export interface MinimalVitePlugin {
  readonly name: string;
  readonly apply?: 'build' | 'serve';
  transform(code: string, id: string): { code: string; map: null } | null;
}

export function glslSlimPlugin(): MinimalVitePlugin {
  return {
    name: 'forgewright-glsl-slim',
    apply: 'build',
    transform(code: string, id: string) {
      if (!/\.(?:[cm]?[jt]s|tsx|jsx)$/.test(id) || !code.includes('glsl`')) {
        return null;
      }
      const slimmed = code.replace(
        /\bglsl`([^`\\]*(?:\\.[^`\\]*)*)`/g,
        (_full, body: string) => {
          const lines = body
            .split('\n')
            .map((line) => line.replace(/\/\/[^\n]*$/, '').trim())
            .filter((line) => line.length > 0);
          return `glsl\`${lines.join('\n')}\``;
        },
      );
      return slimmed === code ? null : { code: slimmed, map: null };
    },
  };
}
```

---

## 7. Zero-GC Scratch Pools & SoA Typed-Array Staging

- **Rule:** Never call `.clone()`, `new THREE.Vector3()`, `new Float32Array()`,
  or `[a, b, c]` inside `update()` or `render()`.
- **Non-aliasing contract:** Scratch vectors/matrices are strictly internal to a
  leaf calculation and must **never** be returned to callers or stored across
  frame boundaries.
- **SoA Staging:** Pack per-instance GPU uniforms/attributes (positions, radii,
  color tints, phase) into fixed-capacity `Float32Array` slices once at boot and
  upload only the active sub-range (`gl.bufferSubData` or `addUpdateRange` in
  Three.js) each frame.

```typescript
import * as THREE from 'three';

export class ScratchMath {
  public readonly v0 = new THREE.Vector3();
  public readonly v1 = new THREE.Vector3();
  public readonly v2 = new THREE.Vector3();
  public readonly q0 = new THREE.Quaternion();
  public readonly m0 = new THREE.Matrix4();
}

export class DynamicFloatStaging {
  public readonly data: Float32Array;
  public count = 0;

  constructor(
    public readonly maxItems: number,
    public readonly strideFloats: number,
  ) {
    this.data = new Float32Array(maxItems * strideFloats);
  }

  public reset(): void {
    this.count = 0;
  }

  public push4(a: number, b: number, c: number, d: number): boolean {
    if (this.count >= this.maxItems || this.strideFloats < 4) return false;
    const o = this.count * this.strideFloats;
    this.data[o] = a;
    this.data[o + 1] = b;
    this.data[o + 2] = c;
    this.data[o + 3] = d;
    this.count++;
    return true;
  }

  public activeSubarray(): Float32Array {
    return this.data.subarray(0, this.count * this.strideFloats);
  }
}
```

---

## 8. Imperative Pooled DOM Nameplates & Floaters w/ Throttled HUD Avoidance

Mounting React/Preact/Vue components for 30+ 3D-projected enemy health bars or
damage floaters triggers VDOM reconciliation every frame. Drive a fixed DOM pool
imperatively via GPU-composited `transform: translate3d(...)` and `scaleX(...)`,
throttle HUD safe-zone `getBoundingClientRect()` reads to 250 ms, and resolve
vertical label overlaps with a zero-allocation AABB sweep.

```typescript
import * as THREE from 'three';

export interface NameplateTarget {
  readonly id: number;
  readonly worldX: number;
  readonly worldY: number;
  readonly worldZ: number;
  readonly label: string;
  readonly hpRatio: number; // 0..1
}

interface PlateSlot {
  readonly root: HTMLDivElement;
  readonly title: HTMLSpanElement;
  readonly fill: HTMLDivElement;
  visible: boolean;
  lastLabel: string;
  lastHpBucket: number;
  x: number;
  y: number;
  w: number;
  h: number;
}

interface HudRect {
  left: number;
  top: number;
  right: number;
  bottom: number;
}

export class PooledNameplateOverlay {
  private readonly slots: PlateSlot[] = [];
  private readonly hudRects: HudRect[] = [];
  private readonly projScratch = new THREE.Vector3();
  private lastHudMeasureMs = -Infinity;
  private disposed = false;

  constructor(
    private readonly container: HTMLElement,
    private readonly hudObstacles: readonly HTMLElement[],
    capacity = 32,
  ) {
    for (let i = 0; i < capacity; i++) {
      const root = document.createElement('div');
      root.style.position = 'absolute';
      root.style.left = '0';
      root.style.top = '0';
      root.style.willChange = 'transform';
      root.style.pointerEvents = 'none';
      root.style.display = 'none';

      const title = document.createElement('span');
      const bar = document.createElement('div');
      const fill = document.createElement('div');
      fill.style.transformOrigin = 'left center';
      bar.appendChild(fill);
      root.append(title, bar);
      this.container.appendChild(root);

      this.slots.push({
        root,
        title,
        fill,
        visible: false,
        lastLabel: '',
        lastHpBucket: -1,
        x: 0,
        y: 0,
        w: 96,
        h: 24,
      });
    }
  }

  public update(
    nowMs: number,
    viewportW: number,
    viewportH: number,
    camera: THREE.Camera,
    targets: readonly NameplateTarget[],
  ): void {
    if (this.disposed) return;
    if (nowMs - this.lastHudMeasureMs >= 250) {
      this.measureHudObstacles();
      this.lastHudMeasureMs = nowMs;
    }

    let used = 0;
    for (let i = 0; i < targets.length && used < this.slots.length; i++) {
      const t = targets[i];
      this.projScratch.set(t.worldX, t.worldY, t.worldZ).project(camera);
      // Skip targets behind the camera or outside NDC clip range.
      if (this.projScratch.z < -1 || this.projScratch.z > 1) continue;
      if (Math.abs(this.projScratch.x) > 1.05 || Math.abs(this.projScratch.y) > 1.05) continue;

      const slot = this.slots[used];
      let sx = (this.projScratch.x * 0.5 + 0.5) * viewportW - slot.w * 0.5;
      let sy = (-this.projScratch.y * 0.5 + 0.5) * viewportH - slot.h;

      // Push above overlapping HUD panels and earlier placed nameplates (AABB stacking).
      sy = this.resolveVerticalOverlap(sx, sy, slot.w, slot.h, used);
      slot.x = sx;
      slot.y = sy;

      if (!slot.visible) {
        slot.root.style.display = 'block';
        slot.visible = true;
      }
      if (slot.lastLabel !== t.label) {
        slot.title.textContent = t.label;
        slot.lastLabel = t.label;
      }
      const hpBucket = Math.round(Math.max(0, Math.min(1, t.hpRatio)) * 100);
      if (slot.lastHpBucket !== hpBucket) {
        slot.fill.style.transform = `scaleX(${hpBucket * 0.01})`;
        slot.lastHpBucket = hpBucket;
      }
      slot.root.style.transform = `translate3d(${Math.round(sx)}px,${Math.round(sy)}px,0)`;
      used++;
    }

    for (let i = used; i < this.slots.length; i++) {
      const slot = this.slots[i];
      if (slot.visible) {
        slot.root.style.display = 'none';
        slot.visible = false;
      }
    }
  }

  public dispose(): void {
    if (this.disposed) return;
    this.disposed = true;
    for (let i = 0; i < this.slots.length; i++) this.slots[i].root.remove();
    this.slots.length = 0;
    this.hudRects.length = 0;
  }

  private measureHudObstacles(): void {
    this.hudRects.length = 0;
    for (let i = 0; i < this.hudObstacles.length; i++) {
      const r = this.hudObstacles[i].getBoundingClientRect();
      if (r.width > 0 && r.height > 0) {
        this.hudRects.push({ left: r.left, top: r.top, right: r.right, bottom: r.bottom });
      }
    }
  }

  private resolveVerticalOverlap(
    x: number, y: number, w: number, h: number, placedCount: number,
  ): number {
    let curY = y;
    for (let pass = 0; pass < 4; pass++) {
      let shifted = false;
      for (let i = 0; i < this.hudRects.length; i++) {
        const r = this.hudRects[i];
        if (x < r.right && x + w > r.left && curY < r.bottom && curY + h > r.top) {
          curY = r.top - h - 4;
          shifted = true;
        }
      }
      for (let i = 0; i < placedCount; i++) {
        const p = this.slots[i];
        if (x < p.x + p.w && x + w > p.x && curY < p.y + p.h && curY + h > p.y) {
          curY = p.y - h - 4;
          shifted = true;
        }
      }
      if (!shifted) break;
    }
    return curY;
  }
}
```

---

## 9. Raw WebGL2 / WebGPU vs Three.js Selection Rubric

Preserve the project's existing renderer unless an approved ADR explicitly
authorizes a migration. For greenfield 3D web projects, use this engineering
rubric instead of defaulting blindly to either side:

| Criterion | Choose **Three.js** (`WebGLRenderer` / `WebGPURenderer`) | Choose **Lightweight Custom WebGL2 / WebGPU** |
|---|---|---|
| **Asset pipeline** | glTF/GLB meshes, skeletal skinning, KTX2/Draco textures, PBR/PMREM IBL | Purely procedural / SDF / voxel / instanced-atlas scenes with minimal or zero external meshes |
| **Bundle budget** | Standard web app/game (`>= 200 KB` gzip acceptable) | Strict micro-bundle (`< 100 KB` gzip) or zero-3D-dependency embed / playable ad |
| **Render pipeline** | Standard forward PBR + occasional `onBeforeCompile` / post passes | Bespoke multi-pass MRT G-buffer, custom dual-res NPR/SDF passes, or raw compute shaders where Three.js abstractions fight you |
| **Team & schedule** | Fast iteration, broad ecosystem (`OrbitControls`, loaders, `BatchedMesh`, WebXR) | Graphics engineer owns VAO/UBO/FBO state, context-loss recovery, and shader reflection directly |
| **Hybrid middle ground** | **Three.js + raw `ShaderMaterial`/`RawShaderMaterial` + `WebGLRenderTarget` MRTs** — gets glTF loading & scene lifecycle while running custom passes cleanly | Avoid rebuilding a partial scene graph or glTF loader from scratch once assets grow beyond a few primitives |
