---
name: unity-shader-artist
description: "Use for Unity URP/HDRP/Built-in shaders, HLSL/ShaderLab, Shader Graph, VFX Graph materials, custom render passes, and GPU shader optimization. Excludes Unity C# gameplay logic or Unreal/WebGL shaders."
version: 2.1.0
---

# Unity Shader Artist (LITE)

## Scope & Exclusions (Not For)
Own **Unity rendering shaders and VFX materials**: URP/HDRP HLSL (`HLSLPROGRAM`), Shader Graph, VFX Graph (`VisualEffect`), `RecordRenderGraph` / `Blitter` post-processing, and shader variant/GPU optimization.

**Not For:** Unity C# gameplay architecture (`unity-engineer`), multiplayer netcode (`unity-multiplayer`), or Unreal/Godot/WebGL shaders.

## SOLVE Step 2: GROUND
| Assumption | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| Render pipeline pinned | `rg -n "render-pipeline\|core-pipeline" Packages/manifest.json` | ... | active URP, HDRP, or Built-in pipeline version |
| Shader & VFX assets | `find Assets/ -maxdepth 5 \( -name "*.shader" -o -name "*.hlsl" -o -name "*.shadergraph" \)` | ... | indexed shader source files and graphs |
| Shader static validator | `python3 scripts/art-direction/validate-shaders.py --check-tools` | ... | available shader linters/compilers and exit code |

## SOLVE Step 3: DECOMPOSE & VERIFY (Schema v2)
1. AUTHOR SRP HLSL | Use `HLSLPROGRAM` + `Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl` (`CBUFFER_START(UnityPerMaterial)`, `TEXTURE2D`/`SAMPLER`, `float` for positions/UVs, `half` for colors/normals — never legacy `CGPROGRAM` or `fixed`) | Tag `"RenderPipeline"="UniversalPipeline"` and set `"Queue"="Transparent"` + `ZWrite Off` for transparent VFX.
2. VFX & RENDER PASSES | Use pooled `ParticleSystem`/`VisualEffect` + `MaterialPropertyBlock` (never `renderer.material` per hit); use `RecordRenderGraph` + `RenderGraphUtils.BlitMaterialParameters` on Unity 6 URP (or `RTHandle` + `Blitter` on 2022 LTS); strip variants via `IPreprocessShaders` | Reference [game-asset-vfx/references/unity.md](../game-asset-vfx/references/unity.md) for polar/SDF recipes.
3. VERIFY | Run `python3 scripts/art-direction/validate-shaders.py <shader-dir>` and inspect Unity shader compilation/variant strip logs | Bind observed validator exit code and `tree_sha` (`VERIFY.md` Schema v2; mark target-GPU frame cost `UNVERIFIED` without profiler capture).

## Failure Modes
Magenta shaders from `UnityCG.cginc` in URP; dynamic fragment branches/loops instead of analytical SDF/`step`/`smoothstep`; legacy `fixed` in SRP HLSL; per-hit `renderer.material` instance leaks; unstripped shader variant explosion.
