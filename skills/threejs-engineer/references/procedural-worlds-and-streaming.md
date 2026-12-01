# Procedural Worlds, Streaming, Spatial Culling & 3D Analytic IK

Clean-room, strict-TypeScript (`tsc --strict`), zero-GC patterns for streamed
open worlds, procedural generation, spatial culling, fixed-timestep simulation,
and stylized 3D motion. Patterns distilled from `kevintngo/procedural-rpg`
(`941a4008`, MIT — see [brushwild-recipe-map.md](brushwild-recipe-map.md))
with Brushwild's known simulation shortcuts replaced (O(1) spatial hash
replacing `O(N^2)` separation; fixed-timestep accumulator replacing variable
`dt`).

> **Coordinate precision:** For worlds extending beyond ~10 km from the origin,
> combine these recipes with floating-origin rebasing
> (`docs/guides/floating-origin.md`) or snapped world anchors (e.g., 64 m grid)
> to avoid IEEE-754 `float32` vertex jitter.

---

## 1. Toroidal Rolling Clipmap Textures (`gl.REPEAT` + Budgeted `texSubImage2D`)

An `8x8` chunk window of `32x32` texel tiles fits in a single `256x256`
`gl.REPEAT` texture (`gl.CLAMP_TO_EDGE` breaks toroidal wrap). When the camera
crosses chunk boundaries, overwrite only newly entered chunks in place via
`texSubImage2D` — **constant VRAM, zero texture allocation/churn, infinite world
scroll**. Limit per-frame uploads to `budget = 1..2` nearest-first chunks (raise
the budget only during teleport/load screens).

```typescript
export interface ClipmapTileData {
  readonly cx: number;
  readonly cz: number;
  /** RGBA8 (or RGBA16F via Uint16Array) tile payload of size tileSize * tileSize * 4. */
  readonly pixels: Uint8Array;
}

export class ToroidalClipmapTexture {
  public readonly texture: WebGLTexture;
  private readonly slotChunkX: Int32Array;
  private readonly slotChunkZ: Int32Array;
  private readonly neededOrder: Int32Array;
  private disposed = false;

  constructor(
    private readonly gl: WebGL2RenderingContext,
    public readonly gridChunks: number, // e.g. 8 (must be power-of-2 for fast bitmask wrap)
    public readonly tileSize: number,   // e.g. 32 -> 256x256 texture
  ) {
    if ((gridChunks & (gridChunks - 1)) !== 0 || gridChunks <= 0) {
      throw new RangeError('gridChunks must be a positive power of two');
    }
    const tex = gl.createTexture();
    if (!tex) throw new Error('Failed to allocate WebGLTexture');
    this.texture = tex;

    const totalSize = gridChunks * tileSize;
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA8, totalSize, totalSize);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.bindTexture(gl.TEXTURE_2D, null);

    const slotCount = gridChunks * gridChunks;
    this.slotChunkX = new Int32Array(slotCount).fill(0x7fffffff);
    this.slotChunkZ = new Int32Array(slotCount).fill(0x7fffffff);

    // Precompute spiral / nearest-first chunk offsets once at construction (zero per-frame sort).
    const half = gridChunks >> 1;
    const offsets: Array<{ dx: number; dz: number; d2: number }> = [];
    for (let dz = -half; dz < half; dz++) {
      for (let dx = -half; dx < half; dx++) {
        offsets.push({ dx, dz, d2: dx * dx + dz * dz });
      }
    }
    offsets.sort((a, b) => a.d2 - b.d2);
    this.neededOrder = new Int32Array(offsets.length * 2);
    for (let i = 0; i < offsets.length; i++) {
      this.neededOrder[i * 2] = offsets[i].dx;
      this.neededOrder[i * 2 + 1] = offsets[i].dz;
    }
  }

  /**
   * Streams up to `uploadBudget` missing chunks nearest to `(centerCx, centerCz)`.
   * Use budget=2 during gameplay and budget=16 during teleport/loading.
   */
  public streamAround(
    centerCx: number,
    centerCz: number,
    fetchTile: (cx: number, cz: number) => ClipmapTileData | null,
    uploadBudget = 2,
  ): number {
    if (this.disposed) return 0;
    const mask = this.gridChunks - 1;
    let uploaded = 0;
    let bound = false;

    for (let i = 0; i < this.neededOrder.length && uploaded < uploadBudget; i += 2) {
      const cx = centerCx + this.neededOrder[i];
      const cz = centerCz + this.neededOrder[i + 1];
      const tx = cx & mask;
      const tz = cz & mask;
      const slot = tz * this.gridChunks + tx;

      if (this.slotChunkX[slot] === cx && this.slotChunkZ[slot] === cz) continue;
      const tile = fetchTile(cx, cz);
      if (!tile) continue; // Async worker tile not ready yet.

      if (!bound) {
        this.gl.bindTexture(this.gl.TEXTURE_2D, this.texture);
        bound = true;
      }
      this.gl.texSubImage2D(
        this.gl.TEXTURE_2D,
        0,
        tx * this.tileSize,
        tz * this.tileSize,
        this.tileSize,
        this.tileSize,
        this.gl.RGBA,
        this.gl.UNSIGNED_BYTE,
        tile.pixels,
      );
      this.slotChunkX[slot] = cx;
      this.slotChunkZ[slot] = cz;
      uploaded++;
    }
    if (bound) this.gl.bindTexture(this.gl.TEXTURE_2D, null);
    return uploaded;
  }

  public dispose(): void {
    if (this.disposed) return;
    this.disposed = true;
    this.gl.deleteTexture(this.texture);
  }
}
```

---

## 2. Chunk Streaming & LRU GPU Disposal

For mesh-based open worlds (Three.js terrain chunks, instanced foliage chunks,
prop groups), pair a packed integer chunk key with an **LRU eviction policy**
that deterministically disposes GPU resources (`BufferGeometry`, chunk-local
textures) without ever touching shared materials.

```typescript
export interface ResidentChunk<T> {
  readonly key: number;
  readonly cx: number;
  readonly cz: number;
  readonly payload: T;
  lastTouchedFrame: number;
}

export function packChunkKey(cx: number, cz: number): number {
  // Exact safe integer range for cx, cz in [-32768, 32767].
  return (cx + 32768) * 65536 + (cz + 32768);
}

export class ChunkLruStreamer<T> {
  private readonly resident = new Map<number, ResidentChunk<T>>();
  private readonly spiralOffsets: Int32Array;
  private frameCounter = 0;

  constructor(
    public readonly loadRadius: number,
    public readonly keepRadius: number,
    public readonly maxResident: number,
    private readonly buildChunk: (cx: number, cz: number) => T | null,
    private readonly disposeChunk: (payload: T, cx: number, cz: number) => void,
  ) {
    if (keepRadius < loadRadius) {
      throw new RangeError('keepRadius must be >= loadRadius to prevent boundary thrash');
    }
    const coords: Array<{ dx: number; dz: number; d2: number }> = [];
    const r2 = loadRadius * loadRadius;
    for (let dz = -loadRadius; dz <= loadRadius; dz++) {
      for (let dx = -loadRadius; dx <= loadRadius; dx++) {
        const d2 = dx * dx + dz * dz;
        if (d2 <= r2) coords.push({ dx, dz, d2 });
      }
    }
    coords.sort((a, b) => a.d2 - b.d2);
    this.spiralOffsets = new Int32Array(coords.length * 2);
    for (let i = 0; i < coords.length; i++) {
      this.spiralOffsets[i * 2] = coords[i].dx;
      this.spiralOffsets[i * 2 + 1] = coords[i].dz;
    }
  }

  public get size(): number {
    return this.resident.size;
  }

  public get(cx: number, cz: number): T | undefined {
    const entry = this.resident.get(packChunkKey(cx, cz));
    if (entry) entry.lastTouchedFrame = this.frameCounter;
    return entry?.payload;
  }

  public update(centerCx: number, centerCz: number, buildBudget = 2): void {
    this.frameCounter++;
    let built = 0;

    for (let i = 0; i < this.spiralOffsets.length; i += 2) {
      const cx = centerCx + this.spiralOffsets[i];
      const cz = centerCz + this.spiralOffsets[i + 1];
      const key = packChunkKey(cx, cz);
      const existing = this.resident.get(key);
      if (existing) {
        existing.lastTouchedFrame = this.frameCounter;
        continue;
      }
      if (built >= buildBudget) continue;
      const payload = this.buildChunk(cx, cz);
      if (payload === null) continue;
      this.resident.set(key, { key, cx, cz, payload, lastTouchedFrame: this.frameCounter });
      built++;
    }

    this.evictOutside(centerCx, centerCz);
  }

  public disposeAll(): void {
    for (const entry of this.resident.values()) {
      this.disposeChunk(entry.payload, entry.cx, entry.cz);
    }
    this.resident.clear();
  }

  private evictOutside(centerCx: number, centerCz: number): void {
    const keepR2 = this.keepRadius * this.keepRadius;
    for (const [key, entry] of this.resident) {
      const dx = entry.cx - centerCx;
      const dz = entry.cz - centerCz;
      if (dx * dx + dz * dz > keepR2) {
        this.disposeChunk(entry.payload, entry.cx, entry.cz);
        this.resident.delete(key);
      }
    }

    // Hard cap LRU fallback if teleporting leaves excess chunks near threshold.
    while (this.resident.size > this.maxResident) {
      let oldestKey = -1;
      let oldestFrame = Infinity;
      for (const [key, entry] of this.resident) {
        if (entry.lastTouchedFrame < oldestFrame) {
          oldestFrame = entry.lastTouchedFrame;
          oldestKey = key;
        }
      }
      if (oldestKey < 0) break;
      const victim = this.resident.get(oldestKey);
      if (victim) {
        this.disposeChunk(victim.payload, victim.cx, victim.cz);
        this.resident.delete(oldestKey);
      }
    }
  }
}
```

---

## 3. View-Projection Frustum-Plane Extraction & Sphere Culling

Extract the 6 normalized frustum planes directly from any column-major
`viewProjection` 16-float matrix (Gribb-Hartmann method — works with
`camera.projectionMatrix * camera.matrixWorldInverse` in Three.js or raw WebGL2
`mat4`) into a single preallocated `Float32Array(24)`. Zero allocations per
frame.

```typescript
export class FastFrustumCuller {
  /** 6 planes * 4 floats (nx, ny, nz, d), inward-facing normals. */
  private readonly planes = new Float32Array(24);

  /** Extracts normalized frustum planes from column-major 4x4 VP matrix `m`. */
  public setFromViewProjection(m: ArrayLike<number>): void {
    // Left:   row3 + row0
    this.setPlane(0, m[3] + m[0], m[7] + m[4], m[11] + m[8], m[15] + m[12]);
    // Right:  row3 - row0
    this.setPlane(1, m[3] - m[0], m[7] - m[4], m[11] - m[8], m[15] - m[12]);
    // Bottom: row3 + row1
    this.setPlane(2, m[3] + m[1], m[7] + m[5], m[11] + m[9], m[15] + m[13]);
    // Top:    row3 - row1
    this.setPlane(3, m[3] - m[1], m[7] - m[5], m[11] - m[9], m[15] - m[13]);
    // Near:   row3 + row2 (OpenGL/WebGL NDC z in [-1, 1]; for WebGPU [0, 1] use row2 directly)
    this.setPlane(4, m[3] + m[2], m[7] + m[6], m[11] + m[10], m[15] + m[14]);
    // Far:    row3 - row2
    this.setPlane(5, m[3] - m[2], m[7] - m[6], m[11] - m[10], m[15] - m[14]);
  }

  public intersectsSphere(cx: number, cy: number, cz: number, radius: number): boolean {
    const p = this.planes;
    for (let i = 0; i < 24; i += 4) {
      if (p[i] * cx + p[i + 1] * cy + p[i + 2] * cz + p[i + 3] < -radius) {
        return false;
      }
    }
    return true;
  }

  public intersectsAabb(
    minX: number, minY: number, minZ: number,
    maxX: number, maxY: number, maxZ: number,
  ): boolean {
    const p = this.planes;
    for (let i = 0; i < 24; i += 4) {
      const nx = p[i];
      const ny = p[i + 1];
      const nz = p[i + 2];
      const px = nx >= 0 ? maxX : minX;
      const py = ny >= 0 ? maxY : minY;
      const pz = nz >= 0 ? maxZ : minZ;
      if (nx * px + ny * py + nz * pz + p[i + 3] < 0) return false;
    }
    return true;
  }

  private setPlane(idx: number, nx: number, ny: number, nz: number, d: number): void {
    const invLen = 1 / (Math.hypot(nx, ny, nz) || 1);
    const o = idx * 4;
    this.planes[o] = nx * invLen;
    this.planes[o + 1] = ny * invLen;
    this.planes[o + 2] = nz * invLen;
    this.planes[o + 3] = d * invLen;
  }
}
```

---

## 4. O(1) Spatial Hash Grid (Fixing `O(N^2)` Separation & Broadphase)

Brushwild's monster-monster separation is `O(N^2)` (only viable because
`MAX_MONSTERS = 26`). For scalable crowds, projectiles, and melee broadphase,
use a **fixed-memory intrusive-linked-list spatial hash** (`Int32Array` bucket
heads + `Int32Array` next links): zero `Map`/`Set`/array allocations per frame
and O(1) clear/insert/radius-query.

```typescript
export class SpatialHashGrid2D {
  private readonly invCellSize: number;
  private readonly bucketMask: number;
  private readonly bucketHead: Int32Array;
  private readonly nextLink: Int32Array;
  private readonly entityIds: Int32Array;
  private readonly cellX: Int32Array;
  private readonly cellZ: Int32Array;
  private readonly posX: Float32Array;
  private readonly posZ: Float32Array;
  private readonly stamp: Int32Array;
  private count = 0;
  private currentStamp = 1;

  constructor(
    cellSize: number,
    maxEntities: number,
    bucketCountPow2 = 2048,
  ) {
    if (cellSize <= 0) throw new RangeError('cellSize must be positive');
    if (!Number.isInteger(maxEntities) || maxEntities < 0) {
      throw new RangeError('maxEntities must be a non-negative integer');
    }
    if (bucketCountPow2 < 1 || (bucketCountPow2 & (bucketCountPow2 - 1)) !== 0) {
      throw new RangeError('bucketCountPow2 must be a positive power of two');
    }
    this.invCellSize = 1 / cellSize;
    this.bucketMask = bucketCountPow2 - 1;
    this.bucketHead = new Int32Array(bucketCountPow2).fill(-1);
    this.stamp = new Int32Array(bucketCountPow2);
    this.nextLink = new Int32Array(maxEntities).fill(-1);
    this.entityIds = new Int32Array(maxEntities);
    this.cellX = new Int32Array(maxEntities);
    this.cellZ = new Int32Array(maxEntities);
    this.posX = new Float32Array(maxEntities);
    this.posZ = new Float32Array(maxEntities);
  }

  /** O(1) logical clear via generation stamp (falls back to fill only on wrap). */
  public clear(): void {
    this.count = 0;
    this.currentStamp++;
    if (this.currentStamp >= 0x7fffffff) {
      this.stamp.fill(0);
      this.bucketHead.fill(-1);
      this.currentStamp = 1;
    }
  }

  public insert(entityId: number, x: number, z: number): boolean {
    if (this.count >= this.entityIds.length) return false;
    const slot = this.count++;
    const cx = Math.floor(x * this.invCellSize);
    const cz = Math.floor(z * this.invCellSize);
    this.entityIds[slot] = entityId;
    this.cellX[slot] = cx;
    this.cellZ[slot] = cz;
    this.posX[slot] = x;
    this.posZ[slot] = z;

    const b = this.hashCell(cx, cz);
    const head = this.stamp[b] === this.currentStamp ? this.bucketHead[b] : -1;
    this.nextLink[slot] = head;
    this.bucketHead[b] = slot;
    this.stamp[b] = this.currentStamp;
    return true;
  }

  public queryRadius(
    x: number,
    z: number,
    radius: number,
    visit: (entityId: number, ex: number, ez: number, distSq: number) => void,
  ): void {
    const r2 = radius * radius;
    const minCx = Math.floor((x - radius) * this.invCellSize);
    const maxCx = Math.floor((x + radius) * this.invCellSize);
    const minCz = Math.floor((z - radius) * this.invCellSize);
    const maxCz = Math.floor((z + radius) * this.invCellSize);

    for (let cz = minCz; cz <= maxCz; cz++) {
      for (let cx = minCx; cx <= maxCx; cx++) {
        const b = this.hashCell(cx, cz);
        if (this.stamp[b] !== this.currentStamp) continue;
        let slot = this.bucketHead[b];
        while (slot !== -1) {
          // Verify exact cell coords so hash-bucket collisions never double-visit an entity.
          if (this.cellX[slot] === cx && this.cellZ[slot] === cz) {
            const ex = this.posX[slot];
            const ez = this.posZ[slot];
            const dx = ex - x;
            const dz = ez - z;
            const d2 = dx * dx + dz * dz;
            if (d2 <= r2) visit(this.entityIds[slot], ex, ez, d2);
          }
          slot = this.nextLink[slot];
        }
      }
    }
  }

  private hashCell(cx: number, cz: number): number {
    // Large primes mix negative and positive grid coordinates cleanly.
    return ((Math.imul(cx, 73856093) ^ Math.imul(cz, 19349663)) >>> 0) & this.bucketMask;
  }
}
```

---

## 5. Hysteresis LOD Switching

Switching LODs at a single distance causes distracting silhouette popping when
the camera oscillates across the boundary. Use distinct **exit (demote)** and
**enter (promote)** squared distances with a deadband margin (e.g., 15–20%):

```typescript
export interface LodBand {
  /** Promote to higher detail (lower index) when distSq < enterSq. */
  readonly enterSq: number;
  /** Demote to lower detail (higher index) when distSq > exitSq. */
  readonly exitSq: number;
}

export function buildHysteresisBands(
  switchDistances: readonly number[],
  marginRatio = 0.15,
): LodBand[] {
  return switchDistances.map((d) => {
    const enter = d * (1 - marginRatio);
    const exit = d * (1 + marginRatio);
    return { enterSq: enter * enter, exitSq: exit * exit };
  });
}

export function evaluateHysteresisLod(
  currentLod: number,
  distSq: number,
  bands: readonly LodBand[],
): number {
  let lod = Math.max(0, Math.min(bands.length, currentLod));
  while (lod < bands.length && distSq > bands[lod].exitSq) lod++;
  while (lod > 0 && distSq < bands[lod - 1].enterSq) lod--;
  return lod;
}
```

---

## 6. Headless Deterministic World/Dungeon Generation + Coarse-to-Fine Climate

Enforce a strict **one-way dependency boundary**:

```text
core/rng (pure math) <- world/ (pure terrain, biomes, dungeons) <- gfx/ (WebGL/Three) <- game/
```

Because `world/` imports zero DOM or WebGL APIs, generation tests run in
Node/Vitest in milliseconds and chunk building can move directly into a Web
Worker without refactoring.

### 6.1 Deterministic PRNG, Quintic Gradient Noise & Coarse-to-Fine Climate Grid

Sampling 5–6 multi-octave biome noise fields per texel on a `32x32` chunk
(1,024 samples) is unnecessary because climate changes smoothly. Sample on a
coarse `(N/Q + 1) x (N/Q + 1)` grid (for `N = 32, Q = 4`: only `9x9 = 81`
samples — **>12x fewer noise evaluations**) and bilinearly interpolate per cell:

```typescript
export function fnv1aHash(seed: string): number {
  let h = 0x811c9dc5;
  for (let i = 0; i < seed.length; i++) {
    h ^= seed.charCodeAt(i);
    h = Math.imul(h, 0x01000193);
  }
  return h >>> 0;
}

export function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function hash2i(ix: number, iz: number, seed: number): number {
  let h = Math.imul(ix, 374761393) ^ Math.imul(iz, 668265263) ^ Math.imul(seed, 1442695041);
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return (h ^ (h >>> 16)) >>> 0;
}

export function valueNoise2D(x: number, z: number, seed: number): number {
  const ix = Math.floor(x);
  const iz = Math.floor(z);
  const fx = x - ix;
  const fz = z - iz;
  const ux = fx * fx * fx * (fx * (fx * 6 - 15) + 10); // Quintic C2 smoothstep
  const uz = fz * fz * fz * (fz * (fz * 6 - 15) + 10);

  const a = hash2i(ix, iz, seed) / 4294967295;
  const b = hash2i(ix + 1, iz, seed) / 4294967295;
  const c = hash2i(ix, iz + 1, seed) / 4294967295;
  const d = hash2i(ix + 1, iz + 1, seed) / 4294967295;
  return a + (b - a) * ux + (c - a) * uz + (a - b - c + d) * ux * uz;
}

export function fbm2D(x: number, z: number, seed: number, octaves = 4): number {
  let sum = 0;
  let amp = 0.5;
  let freq = 1;
  let norm = 0;
  for (let i = 0; i < octaves; i++) {
    sum += valueNoise2D(x * freq, z * freq, seed + i * 1013) * amp;
    norm += amp;
    amp *= 0.5;
    freq *= 2;
  }
  return sum / norm;
}

/**
 * Evaluates a coarse `(Math.ceil(chunkSize / step) + 1)^2` climate field and
 * bilinearly interpolates into caller-owned `outField` (`chunkSize * chunkSize`).
 * Safe for both divisible and non-divisible `chunkSize / step` ratios.
 */
export function fillCoarseToFineField(
  originX: number,
  originZ: number,
  chunkSize: number,
  step: number,
  coarseScratch: Float32Array,
  outField: Float32Array,
  sampleFn: (wx: number, wz: number) => number,
): void {
  if (!Number.isInteger(chunkSize) || chunkSize <= 0) {
    throw new RangeError('chunkSize must be a positive integer');
  }
  if (!Number.isInteger(step) || step <= 0) {
    throw new RangeError('step must be a positive integer');
  }
  const gw = Math.ceil(chunkSize / step) + 1;
  if (coarseScratch.length < gw * gw) {
    throw new RangeError(`coarseScratch requires at least ${gw * gw} floats`);
  }
  if (outField.length < chunkSize * chunkSize) {
    throw new RangeError(`outField requires at least ${chunkSize * chunkSize} floats`);
  }
  for (let gz = 0; gz < gw; gz++) {
    const wz = originZ + gz * step;
    for (let gx = 0; gx < gw; gx++) {
      coarseScratch[gz * gw + gx] = sampleFn(originX + gx * step, wz);
    }
  }
  const invStep = 1 / step;
  for (let z = 0; z < chunkSize; z++) {
    const gz = Math.floor(z / step);
    const fz = (z - gz * step) * invStep;
    const row0 = gz * gw;
    const row1 = (gz + 1) * gw;
    for (let x = 0; x < chunkSize; x++) {
      const gx = Math.floor(x / step);
      const fx = (x - gx * step) * invStep;
      const v00 = coarseScratch[row0 + gx];
      const v10 = coarseScratch[row0 + gx + 1];
      const v01 = coarseScratch[row1 + gx];
      const v11 = coarseScratch[row1 + gx + 1];
      const top = v00 + (v10 - v00) * fx;
      const bot = v01 + (v11 - v01) * fx;
      outField[z * chunkSize + x] = top + (bot - top) * fz;
    }
  }
}
```

### 6.2 Unified-Schema Dungeon Graph (Prim MST + Loops + BFS Boss Tagging)

Build dungeons headlessly and pack rooms/corridors into the **exact same chunk
height/material/prop buffers** used by overworld terrain so the renderer needs
zero dungeon-specific shaders:

```typescript
export interface DungeonRoom {
  readonly id: number;
  readonly cx: number;
  readonly cz: number;
  readonly radius: number;
  kind: 'start' | 'normal' | 'boss' | 'hoard';
}

export interface DungeonLayout {
  readonly rooms: DungeonRoom[];
  readonly edges: Array<readonly [number, number]>;
}

export function generateDungeonGraph(seed: number, roomCount = 12, spread = 48): DungeonLayout {
  const rng = mulberry32(seed);
  const rooms: DungeonRoom[] = [];
  for (let attempt = 0; attempt < roomCount * 12 && rooms.length < roomCount; attempt++) {
    const radius = 5 + Math.floor(rng() * 5);
    const cx = (rng() - 0.5) * 2 * spread;
    const cz = (rng() - 0.5) * 2 * spread;
    let overlaps = false;
    for (let i = 0; i < rooms.length; i++) {
      const minSep = rooms[i].radius + radius + 5;
      if (Math.hypot(rooms[i].cx - cx, rooms[i].cz - cz) < minSep) {
        overlaps = true;
        break;
      }
    }
    if (!overlaps) {
      rooms.push({ id: rooms.length, cx, cz, radius, kind: rooms.length === 0 ? 'start' : 'normal' });
    }
  }
  if (rooms.length < 2) return { rooms, edges: [] };

  // Prim's MST guarantees 100% reachability from room 0.
  const inTree = new Uint8Array(rooms.length);
  inTree[0] = 1;
  const edges: Array<readonly [number, number]> = [];
  const adj: number[][] = Array.from({ length: rooms.length }, () => []);

  for (let added = 1; added < rooms.length; added++) {
    let bestU = -1;
    let bestV = -1;
    let bestD2 = Infinity;
    for (let u = 0; u < rooms.length; u++) {
      if (!inTree[u]) continue;
      for (let v = 0; v < rooms.length; v++) {
        if (inTree[v]) continue;
        const dx = rooms[u].cx - rooms[v].cx;
        const dz = rooms[u].cz - rooms[v].cz;
        const d2 = dx * dx + dz * dz;
        if (d2 < bestD2) {
          bestD2 = d2;
          bestU = u;
          bestV = v;
        }
      }
    }
    if (bestU < 0 || bestV < 0) break;
    inTree[bestV] = 1;
    edges.push([bestU, bestV]);
    adj[bestU].push(bestV);
    adj[bestV].push(bestU);
  }

  // Add ~20% extra short loop corridors to prevent pure backtracking.
  const extraLoops = Math.max(1, Math.floor(rooms.length * 0.2));
  for (let k = 0; k < extraLoops; k++) {
    const u = Math.floor(rng() * rooms.length);
    const v = Math.floor(rng() * rooms.length);
    if (u !== v && !adj[u].includes(v)) {
      edges.push([u, v]);
      adj[u].push(v);
      adj[v].push(u);
    }
  }

  // BFS from start room to place boss at farthest node and hoard at second farthest.
  const dist = new Int32Array(rooms.length).fill(-1);
  const queue: number[] = [0];
  dist[0] = 0;
  for (let q = 0; q < queue.length; q++) {
    const u = queue[q];
    for (const v of adj[u]) {
      if (dist[v] === -1) {
        dist[v] = dist[u] + 1;
        queue.push(v);
      }
    }
  }
  const byDist = rooms
    .filter((r) => r.id !== 0 && dist[r.id] > 0)
    .sort((a, b) => dist[b.id] - dist[a.id]);
  if (byDist[0]) byDist[0].kind = 'boss';
  if (byDist[1]) byDist[1].kind = 'hoard';
  return { rooms, edges };
}
```

---

## 7. Fixed-Timestep Accumulator + Render Interpolation

Brushwild steps simulation with clamped variable `dt`. For deterministic
physics, combat hitboxes, and refresh-rate invariance across 30 / 60 / 120 /
144 Hz displays, drive simulation with a **fixed-timestep accumulator** and pass
interpolation factor `alpha` (`0..1`) to the renderer. Always call
`resetTimeOrigin()` on tab visibility resume or pause exit.

```typescript
export class FixedTimestepLoop {
  private accumulator = 0;
  private lastTimestampMs = -1;

  constructor(
    public readonly fixedDt = 1 / 60,
    public readonly maxFrameDt = 0.1,
    public readonly maxSubsteps = 5,
  ) {}

  public resetTimeOrigin(): void {
    this.lastTimestampMs = -1;
    this.accumulator = 0;
  }

  public tick(
    nowMs: number,
    stepSim: (dt: number) => void,
    renderFrame: (alpha: number, frameDt: number) => void,
  ): void {
    if (this.lastTimestampMs < 0) {
      this.lastTimestampMs = nowMs;
      renderFrame(0, 0);
      return;
    }
    const rawDt = Math.max(0, (nowMs - this.lastTimestampMs) * 0.001);
    this.lastTimestampMs = nowMs;
    const frameDt = Math.min(rawDt, this.maxFrameDt);
    this.accumulator += frameDt;

    let steps = 0;
    while (this.accumulator >= this.fixedDt && steps < this.maxSubsteps) {
      stepSim(this.fixedDt);
      this.accumulator -= this.fixedDt;
      steps++;
    }
    // Discard overflow if simulation fell permanently behind to avoid spiral-of-death.
    if (steps === this.maxSubsteps && this.accumulator > this.fixedDt) {
      this.accumulator = 0;
    }

    const alpha = this.accumulator / this.fixedDt;
    renderFrame(alpha, frameDt);
  }
}
```

---

## 8. 3D Analytic 2-Bone IK Solver (Zero-GC, Pole-Vector Plane)

Complements `animation-engineer/references/procedural-and-combat-feel.md`
(which covers 2D `solveTwoBoneIK2D`). Solves any 3D two-segment limb (legs on
uneven terrain, reaching arms, mech linkages) analytically via Law of Cosines
projected onto the plane spanned by `(target - root)` and a **pole vector**
(knee/elbow hint). Writes directly into caller-owned output structs with zero
allocations.

```typescript
export interface Vec3Mutable {
  x: number;
  y: number;
  z: number;
}

export interface Vec3Readonly {
  readonly x: number;
  readonly y: number;
  readonly z: number;
}

/**
 * Solves 3D 2-bone IK in place. Writes knee/elbow into `outJoint` and clamped
 * wrist/ankle into `outEffector`. Returns true if target reach was clamped.
 */
export function solveTwoBoneIK3D(
  root: Vec3Readonly,
  target: Vec3Readonly,
  poleHint: Vec3Readonly,
  len1: number,
  len2: number,
  outJoint: Vec3Mutable,
  outEffector: Vec3Mutable,
): boolean {
  if (len1 <= 0 || len2 <= 0) {
    throw new RangeError('Bone lengths must be positive');
  }
  const eps = 1e-5;
  const dx = target.x - root.x;
  const dy = target.y - root.y;
  const dz = target.z - root.z;
  const rawDist = Math.hypot(dx, dy, dz);

  const minReach = Math.abs(len1 - len2) + eps;
  const maxReach = len1 + len2 - eps;
  const clamped = rawDist < minReach || rawDist > maxReach;
  const dist = Math.min(maxReach, Math.max(minReach, rawDist));

  // Primary axis `a` from root toward target (fallback to +Y if degenerate).
  let ax = 0;
  let ay = 1;
  let az = 0;
  if (rawDist > eps) {
    const inv = 1 / rawDist;
    ax = dx * inv;
    ay = dy * inv;
    az = dz * inv;
  }

  // Orthogonalize bend axis `b` from (poleHint - root) against `a`.
  const px = poleHint.x - root.x;
  const py = poleHint.y - root.y;
  const pz = poleHint.z - root.z;
  const proj = px * ax + py * ay + pz * az;
  let bx = px - ax * proj;
  let by = py - ay * proj;
  let bz = pz - az * proj;
  let bLen = Math.hypot(bx, by, bz);

  // Fallback orthogonal vector if poleHint is collinear with limb axis.
  if (bLen <= eps) {
    const ux = Math.abs(ay) < 0.9 ? 0 : 1;
    const uy = Math.abs(ay) < 0.9 ? 1 : 0;
    const uz = 0;
    bx = uy * az - uz * ay;
    by = uz * ax - ux * az;
    bz = ux * ay - uy * ax;
    bLen = Math.hypot(bx, by, bz) || 1;
  }
  const invB = 1 / bLen;
  bx *= invB;
  by *= invB;
  bz *= invB;

  // Law of cosines: projection `along` and perpendicular `perp` along bend plane.
  const along = (len1 * len1 + dist * dist - len2 * len2) / (2 * dist);
  const perp = Math.sqrt(Math.max(0, len1 * len1 - along * along));

  outJoint.x = root.x + ax * along + bx * perp;
  outJoint.y = root.y + ay * along + by * perp;
  outJoint.z = root.z + az * along + bz * perp;

  outEffector.x = root.x + ax * dist;
  outEffector.y = root.y + ay * dist;
  outEffector.z = root.z + az * dist;
  return clamped;
}
```

> **GLSL/WGSL port note:** The exact same 9-line `along` + `perp` law-of-cosines
> formula runs directly in vertex/fragment shaders for procedural limbs without
> matrix inversions.

---

## 9. Stepped-on-Twos Animation & Reduced-Motion Accessibility Toggles

Stylized NPR games often quantize character animation to **12 Hz** ("animated on
twos") and shader ink/hatch boil to **6 Hz** for a crisp hand-drawn silhouette.
Always expose independent accessibility opt-outs — **never couple
`prefers-reduced-motion` to low graphics quality tiers**:

```typescript
export interface StylizedMotionSettings {
  /** Quantize character skeletal/procedural pose clock to 12 Hz when false. */
  smoothFigures: boolean;
  /** Disable 6 Hz ink/hatch line boil when true (reduces visual flicker). */
  steadyLines: boolean;
  /** Respect OS reduced-motion preference on startup unless user explicitly overrides. */
  reducedMotion: boolean;
}

export function createDefaultMotionSettings(): StylizedMotionSettings {
  const reducedMotion =
    typeof window !== 'undefined' &&
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  return {
    smoothFigures: reducedMotion,
    steadyLines: reducedMotion,
    reducedMotion,
  };
}

export function sampleFigureAnimTime(
  continuousTimeSec: number,
  settings: Readonly<StylizedMotionSettings>,
  stepHz = 12,
): number {
  if (settings.smoothFigures || settings.reducedMotion) return continuousTimeSec;
  return Math.floor(continuousTimeSec * stepHz) / stepHz;
}

export function sampleBoilPhase(
  continuousTimeSec: number,
  settings: Readonly<StylizedMotionSettings>,
  boilHz = 6,
): number {
  if (settings.steadyLines || settings.reducedMotion) return 0;
  return Math.floor(continuousTimeSec * boilHz);
}
```
