---
title: Three.js Voxel, KTX2, GPU Leak Audit & Mobile Performance Kit
status: active
owner: Three.js and Performance maintainers
scope: InstancedMesh vs BatchedMesh, chunked greedy meshing + smooth AO + Web Worker, shader compileAsync warmup, strict GPU/VAO disposer, KTX2/Basis textures, DPR/DRS, GC-zero loops, and portal bundle gates
last_reviewed: 2026-12-07
canonical: true
---

# Three.js Voxel, KTX2 & Mobile Performance Kit

Complements `skills/threejs-engineer/references/web3d-optimization-and-batching.md` and `skills/threejs-engineer/references/procedural-worlds-and-streaming.md`. Use this kit when shipping mobile/web Three.js, voxel worlds, or portal-constrained 3D titles.

---

## 1. `InstancedMesh` vs `BatchedMesh` Decision Rule

- **Mobile draw-call budget:** Keep total draw calls `<= 60` (WebGL2) or `<= 100` (WebGPU), visible triangles `<= 100k-150k`, and **max 1 shadow-casting directional light** (`<= 1024px` shadow map or analytical blob shadow on low-tier mobile).
- **`InstancedMesh` (Default for homogeneous clones):** Use for trees, grass, bullets, voxel blocks, or identical props. Collapses thousands of instances into **1 draw call** with negligible CPU overhead; remove in `O(1)` via swap-remove.
- **`BatchedMesh` (Heterogeneous modular props only):** Packs distinct geometries into one draw call, **but shifts indirect matrix and texture management to the CPU** (watch CPU usage when animating tens of thousands of sub-parts on budget mobile cores). If a scene uses only 2-4 unique shapes, separate `InstancedMesh` pools outperform `BatchedMesh`.

---

## 2. Chunked Greedy Meshing + 4-Corner Smooth AO + Web Worker

Pattern adapted from `0fps.net` and verified studio `worldweaver-voxel` (`src/voxel/`):

1. **Flat Typed-Array Storage:** Store chunk IDs in flat `Uint8Array` or `Uint16Array` (`idx = x + sx * (z + sz * y)`), avoiding nested JS arrays.
2. **Hidden Face Culling + 4-Corner Smooth AO:** Before merging, skip interior neighbor faces. For each exposed quad corner `(side1, side2, corner)`:
   - `computeCornerAO(s1, s2, c) = (s1 && s2) ? 0 : (3 - (s1 + s2 + c))`
   - Flip quad diagonal when `ao0 + ao2 < ao1 + ao3` (`shouldFlipAODiagonal`) so crevice shadows stay symmetric without anisotropic dark streaks.
   - Tint occluded crevices with cool hue shift (e.g. `[0.58, 0.54, 0.82]`) instead of muddy grey/black.
3. **Greedy Merge Key:** Merge coplanar adjacent faces ONLY when `(blockId, ao0, ao1, ao2, ao3, diagFlip)` match identically.
4. **Zero-GC Scratch & Web Worker Transferables:** Reuse a `VoxelScratchPool` (`Int32Array` mask, `Float32Array` positions/normals/colors/uvs, `Uint32Array` indices) in the worker and return trimmed views via `postMessage(result, [positions.buffer, normals.buffer, colors.buffer, uvs.buffer, indices.buffer])`.

```typescript
export function computeCornerAO(side1: number, side2: number, corner: number): 0 | 1 | 2 | 3 {
  const s1 = side1 ? 1 : 0;
  const s2 = side2 ? 1 : 0;
  if (s1 && s2) return 0;
  return (3 - (s1 + s2 + (corner ? 1 : 0))) as 0 | 1 | 2 | 3;
}

export function shouldFlipAODiagonal(ao0: number, ao1: number, ao2: number, ao3: number): boolean {
  return ao0 + ao2 < ao1 + ao3;
}
```

---

## 3. Shader Warmup & Strict GPU / VAO Leak Disposer (`<= 8` Live VAOs)

- **Incremental Pre-Warming:** Call `await renderer.compileAsync(scene, camera)` during splash/loading (never synchronously on frame 0 gameplay input) so first-encounter shader compilation does not stutter.
- **Protected Shared Cache Rule:** Never dispose shared environment maps or LUTs during chunk/scene unloads. Mark shared resources with `userData.__sharedCache = true` (or `envTextureKey` / `isSharedEnvTexture`) and skip them in teardown registries (`VoxelDisposer`).
- **Automated WebGL Leak Audit (`<= 8` VAOs):** In Playwright E2E, wrap `HTMLCanvasElement.prototype.getContext` via `addInitScript` to intercept `createBuffer`/`deleteBuffer`, `createTexture`/`deleteTexture`, `createProgram`/`deleteProgram`, `createShader`/`deleteShader`, `createFramebuffer`/`deleteFramebuffer`, and `createVertexArray`/`deleteVertexArray`. Across repeated scene enter/exit cycles, assert bounded live VAOs (`<= 8`), zero `webglcontextlost` events, and non-growing live buffer/texture counts.

```typescript
import type * as THREE from "three";

export function isProtectedSharedResource(resource: { userData?: Record<string, unknown> } | null | undefined): boolean {
  const ud = resource?.userData;
  return Boolean(ud && (ud.__sharedCache === true || typeof ud.envTextureKey === "string" || ud.isSharedEnvTexture === true));
}

export class ScopedResourceDisposer {
  private readonly geometries = new Set<THREE.BufferGeometry>();
  private readonly materials = new Set<THREE.Material>();
  private readonly textures = new Set<THREE.Texture>();

  trackMeshSubtree(root: THREE.Object3D): void {
    root.traverse((obj) => {
      const mesh = obj as THREE.Mesh;
      if (!mesh.isMesh) return;
      if (mesh.geometry && !isProtectedSharedResource(mesh.geometry)) this.geometries.add(mesh.geometry);
      const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
      for (let i = 0; i < mats.length; i++) {
        const mat = mats[i];
        if (!mat || isProtectedSharedResource(mat)) continue;
        this.materials.add(mat);
        for (const val of Object.values(mat)) {
          if (val && typeof val === "object" && (val as THREE.Texture).isTexture && !isProtectedSharedResource(val as THREE.Texture)) {
            this.textures.add(val as THREE.Texture);
          }
        }
      }
    });
  }

  disposeAll(): void {
    for (const g of this.geometries) g.dispose();
    for (const m of this.materials) m.dispose();
    for (const t of this.textures) t.dispose();
    this.geometries.clear();
    this.materials.clear();
    this.textures.clear();
  }
}
```

---

## 4. `KTX2` / Basis Universal Textures, DPR, Dynamic Resolution & Bundle Gates

- **KTX2 Texture Compression (`gltf-transform` + `KTX2Loader`):** Standard PNG/JPEG textures balloon into massive raw RGBA VRAM bitmaps on mobile WebViews. Transcode textures into hardware-native ASTC (iOS) / ETC2 (Android) directly in VRAM:
  - **`ETC1S`:** Albedo, emissive, roughness/AO (`gltf-transform etc1s in.glb out.glb --quality 128`).
  - **`UASTC`:** Normal maps and hero textures (`gltf-transform uastc in.glb out.glb --level 4 --rdo 1`).
- **DPR & Dynamic Resolution Scaling:** Cap base DPR at `<= 2.0` (`Math.min(window.devicePixelRatio || 1, 2)`), disable MSAA (`antialias: false`) when using dynamic resolution scaling (`0.5..min(dpr, 2)`), and step down shadow/post-FX presets if scaling drops hit CPU-bound futility (`>= 2` drops without frame-time improvement).
- **GC-Zero Hot Loops:** Pre-allocate `Vector3`, `Quaternion`, `Matrix4`, and `Color` scratch objects at module/system scope; use `Int32Array`/`Float32Array` pools and write-pointer compaction instead of `.splice()` or per-frame object allocations.
- **Bundle Size Gates:**
  - **Poki:** `<= 5 MB` initial download advised (`<= 8 MB` ceiling).
  - **CrazyGames & Mobile WebView (`dist/`):** `<= 20 MB` recommended initial payload (`<= 50 MB` hard CrazyGames init cap, progressive asset streaming for larger worlds).
