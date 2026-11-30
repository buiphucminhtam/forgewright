# Unreal Engine 5 VFX Integration (Niagara, GAS `GameplayCue`, PSOs)

Read only for an observed Unreal Engine project (`*.uproject`). Pair with [unreal-technical-artist](../../unreal-technical-artist/SKILL.md) for Master Materials, MPCs, and HLSL details. Remember Unreal is **Z-up, left-handed, `1 unit = 1 cm`**.

## 1. Layered Niagara Architecture
- **Combine Specialized Renderers Instead of Particle Spam:**
  - *Sprite Renderer* + Sub-UV blending (`4×4`/`8×8`) for authored smoke/explosion silhouettes.
  - *Ribbon Renderer* for weapon slashes, dash wakes, and projectile arcs (enable ribbon facing + UV tiling + clean link-ID reset on reuse).
  - *Mesh Renderer* for crisp 3D shrapnel/rock/magic-crystal bursts (prefer low-poly meshes over flat cards for tumbling solids).
  - *Decal / Light Renderer* sparingly (cap active dynamic VFX lights; prefer additive ground-glow decals on dense scenes).
- **Sim Target Discipline:** Use **CPU simulation** for small bursts (<150 particles) or mobile/low-end targets; use **GPU simulation** for large fields and **always author explicit Fixed Bounds** so GPU emitters never cull erroneously.
- **Scratch Pads & Data Interfaces:** Use Niagara Scratch Pad modules for custom math/curves and Data Interfaces (Skeletal Mesh, Static Mesh, Collision, Audio) to feed gameplay state cleanly.

## 2. Pooling, Scalability & GAS Authority
- **Never allocate unpooled `NewObject<UNiagaraComponent>` per hit.** Spawn via `UNiagaraFunctionLibrary::SpawnSystemAtLocation(..., ENCPoolMethod::AutoRelease, bPreCullCheck=true)`.
- **Bind Every System to a `UNiagaraEffectType`:** Configure max instance limits, distance culling, visibility culling, and `fx.NiagaraQualityLevel` overrides so chaotic fights degrade ambient layers automatically.
- **GAS `GameplayCue` Ownership:** Trigger combat VFX from `UGameplayCueNotify_Burst` / `AGameplayCueNotify_Actor` (`ExecuteGameplayCue`) driven by committed `GameplayAbility` / `GameplayEffect` events — never grant damage inside `AnimNotify` or Niagara finish callbacks.
- **Per-Entity Hit-Flash Without Material Clones:** Drive flash/dissolve parameters via **`SetCustomPrimitiveDataFloat`** (zero `MaterialInstanceDynamic` allocation per hit).

## 3. PSO Precaching & Profiling
- Enable `r.PSOPrecaching=1` and `r.ShaderPipelineCache.Enabled=1` in `DefaultEngine.ini` to eliminate DX12/Vulkan first-hit shader stutters.
- Profile on target hardware with `Stat Unit`, `Stat Niagara`, `Stat RHI`, **Shader Complexity** overdraw view, and **Unreal Insights**; never treat desktop editor FPS as console/mobile proof.
