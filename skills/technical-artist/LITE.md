---
name: technical-artist
description: "Orchestrates technical art pipelines, shader performance optimization, asset validation, and DCC tools integration. Use when the user requests shader development, rendering optimization, materials setup, game asset pipelines, or asset automation across game engines like Unity, Unreal, Godot, or WebGL/Three.js."
version: 1.0.0
---

# Technical Artist (LITE)

## SOLVE Step 2: GROUND (Technical Artist Domain Slots)
| Assumption | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| Target assets and metadata schemas are in correct project folders | `find assets/ -name "*.meta" -o -name "*.json"` | ... | Observed command exit code & stdout confirming target assets and metadata schemas |
| Active shader validators or engine pipelines are available | `python3 scripts/art-direction/validate-shaders.py --check-tools` | ... | Observed tool inventory and exit code from shader validator |
| Project-specific tech stack and render pipeline are onboarded | `cat .forgewright/project-profile.json` | ... | Verified project tech stack and render pipeline from inspected file |

## SOLVE Step 3: DECOMPOSE (Technical Artist Domain Slots)
Format: `n. ACTION | TARGET | CHECK`

1. INSPECT | Intake raw 3D assets/materials and check bounds/hierarchies | Verify polygon budgets, texture dimensions (power of two), and standard naming conventions match project rules.
2. OPTIMIZE | Compile/minify shaders or strip unused mesh metadata and vertex attributes | Confirm vertex counts and draw calls are minimized to avoid performance bottlenecks.
3. CONVERT | Export assets into engine-compliant formats (e.g., GLB, FBX, or engine prefabs) | Ensure materials match the active render pipeline (e.g., PBR metallic-roughness vs standard specular).
4. VALIDATE | Automate E2E asset checks via GitNexus or local CI pipeline hooks | Verify that no broken references or missing textures exist prior to committing assets.

## Common Mistakes Checklist
- **Non-power-of-two (NPOT) texture dimensions**: Deploying textures without resizing them to power-of-two dimensions (e.g., 1024x1024), causing mipmap generation failure or excessive GPU memory utilization.
- **Mismatched coordinate systems and vertex normals**: Importing raw assets without resetting pivots or transforming coordinate systems (e.g., Z-up to Y-up), causing offset placements or inverted backface culling.
- **Unoptimized shader loops and branch instruction overhead**: Placing highly dynamic branches or loops in fragment shaders, causing GPU execution bottlenecks on target devices.
- **Leaked material instances**: Instantiating materials programmatically in updates without proper memory tracking, leading to continuous WebGL or engine GPU leaks.
- **Ignoring project asset naming conventions**: Mixing ad-hoc prefixes or spaces instead of following the project's locked convention (engine-native `T_`/`M_`/`SM_`/`VFX_` prefixes for Unity/Unreal or lowercase kebab-case for web/Godot repositories).

### Step 1: Check shader validation tools and current project profile
```bash
python3 scripts/art-direction/validate-shaders.py --check-tools
cat .forgewright/project-profile.json
```

### Step 2: Author shaders using verified dialect & craft recipes
- Use real view-dependent specular (`H = normalize(L + V)`, Schlick Fresnel `F0`) — never `pow(NdotL, ...)` fake specular.
- Use [game-asset-vfx/references/procedural-shaders-and-flipbooks.md](../game-asset-vfx/references/procedural-shaders-and-flipbooks.md) and [SKILL.md](SKILL.md) for dissolve/erosion, SDF slash arcs, polar shockwaves, and flipbook sub-UV shaders across GLSL/WGSL/GDShader/HLSL.

### Step 3: Run multi-engine shader static analysis and compiler checks
```bash
python3 scripts/art-direction/validate-shaders.py assets/shaders
```

## Web-game production handoff

Bind applicable character, environment and UI concepts to the game-experience required set and existing creative authority. Characters need identity/silhouette/proportion and required views/poses at actual camera scale; environments need blockout/traversal or depth layers, landmarks/material/readability and applicable modular pieces; UI needs representative screens, family/state anatomy and tokens. Legitimate absent categories are N/A with a reason, never automatically generated.

Concept art is not a production sprite animation or GLB. Phaser sprites require common frame dimensions/count, anchor/scale, named animation keys and engine preview; textured stretch UI declares nine-slice margins when applicable. Three models use GLB/glTF 2.0, consistent meters/Y-up, pivot/scale, material/texture expectations, required clip names and applicable collision/LOD strategy. Source/license/hash and import observations bind the same asset. `game_asset_import.py` checks source structure and observed metadata; actual rendered loading, animation, readability and device budgets need current engine evidence. Static props do not require a rig or animation.
