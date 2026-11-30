---
name: unity-shader-artist
description: "Orchestrates Unity-specific graphics rendering pipelines, HLSL/Cg shader scripting, Shader Graph configurations, and GPU performance optimizations. Use when the user requests custom visual effects, post-processing filters, vertex/fragment shaders, procedural material designs, or lighting model integrations for URP, HDRP, or Built-in Render Pipelines."
version: 1.0.0
---

# Unity Shader Artist (LITE)

## SOLVE Step 2: GROUND (Unity Shader Artist Domain Slots)
| Assumption | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| Target render pipeline (URP, HDRP, or Built-in) is defined in dependencies | `cat Packages/manifest.json \| grep -E "(render-pipeline\|core-pipeline)"` | ... | Observed command exit code & stdout confirming target render pipeline (urp, hdrp, or |
| Existing shader assets, HLSL libraries, or Shader Graphs are indexed | `find Assets/ -name "*.shader" -o -name "*.hlsl" -o -name "*.shadergraph"` | ... | Observed command exit code & stdout confirming existing shader assets, hlsl libraries, |

## SOLVE Step 3: DECOMPOSE (Unity Shader Artist Domain Slots)
Format: `n. ACTION | TARGET | CHECK`

1. AUDIT | Analyze shader property mappings, rendering passes, and blending states | Verify properties exist in the inspector, subshader tags match the target pipeline queue (e.g., Transparent), and fallbacks are set.
2. COMPILE | Implement vertex and fragment shading operations in HLSL/ShaderLab | Ensure math calculations use optimized GPU operations and avoid dynamic branch conditions inside the fragment kernel.
3. OPTIMIZE | Reduce register pressure and multi-pass draw overhead via precision scoping | Confirm URP HLSL uses `float` for world/clip positions & UVs and `half` for colors/normals/directions (never legacy `fixed` in URP/HDRP HLSL).

## Common Mistakes Checklist
- **Magenta Shader Fallback Failure**: Attempting to compile legacy Built-in Multi-pass (`CGPROGRAM`/`UnityCG.cginc`) shaders in Universal Render Pipeline (URP), resulting in immediate renderer failures and magenta materials.
- **Dynamic Branching in Pixel Shaders**: Overusing conditional loops (`for`) or dynamic branching (`if`) inside fragment functions instead of analytical polar/SDF math or `step`/`lerp`/`smoothstep`, stalling GPU threads.
- **Precision Misuse (`fixed` in URP / all-`float` bloat)**: Using legacy `fixed` (unsupported in SRP HLSL) or storing every color/normal as 32-bit `float` instead of `half` (16-bit) on mobile/XR GPUs.
- **Ignoring Depth Testing & Queue Sorting**: Omitting `"Queue"="Transparent"` or `"RenderPipeline"="UniversalPipeline"` tags and `ZWrite Off` on transparent VFX materials, producing depth sorting bugs.
- **Per-Hit Material Allocation**: Calling `renderer.material.SetFloat(...)` per hit (leaking material instances) instead of `MaterialPropertyBlock` or pooled `VisualEffect` / `ParticleSystem` instances.

### Step 1: Ground active rendering pipeline & shader assets
```bash
grep -E "render-pipeline" Packages/manifest.json
python3 scripts/art-direction/validate-shaders.py Assets/Shaders
```

### Step 2: Author URP-compliant HLSL / VFX & verify variants
- Use `HLSLPROGRAM` + `Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl` (`CBUFFER_START(UnityPerMaterial)`, `TEXTURE2D`/`SAMPLER`, `half` for colors/normals, `float` for positions/UVs).
- Use `UnityEngine.VFX.VisualEffect` or pooled Shuriken `ParticleSystem` + Custom Vertex Streams + `MaterialPropertyBlock` (never `Unity.VFXToolbox`, never `renderer.material` per hit).
- For post-processing on Unity 6 URP, use `RecordRenderGraph` + `RenderGraphUtils.BlitMaterialParameters` (or `RTHandle` + `Blitter` on Unity 2022 LTS); strip unused variants via `IPreprocessShaders` and warm critical shaders via `ShaderVariantCollection`.
- Read [SKILL.md](SKILL.md) and [game-asset-vfx/references/unity.md](../game-asset-vfx/references/unity.md) for full HLSL, O(1) polar speed lines, and pooling recipes.
