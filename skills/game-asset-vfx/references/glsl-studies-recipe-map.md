# glsl-studies Recipe Map

`gokayfem/glsl-studies` is an MIT-licensed gallery of procedural GLSL ES 3.00
(WebGL2) studies with a rendered preview per study. Use it as a look reference
and a technique source for the VFX track's `recipe` stage
([Game Art Production Pipeline](../../_shared/protocols/game-art-production-pipeline.md)).

- Repository: https://github.com/gokayfem/glsl-studies
- Pinned commit: `f5bfb61914e9eb20db411891d9414ac0b6b24b83` (2026-11-30). The
  repository was days old at pinning and its study count was still changing;
  cite this commit in a `recipe-card` and re-check before moving the pin.
- License: MIT, © 2026 Gökay Aydoğan. `THIRD_PARTY_NOTICES.md` lists MIT/CC0
  helpers it adapts (Hoskins hash, Hill/Narkowicz ACES, Quilez SDF/smin/
  Voronoi). Copying code into a project means carrying the MIT notice and the
  applicable third-party notices.
- Provenance gap: the two VFX collections (`vfx_palette`, `vfx_stylized`) have
  no per-file credit header and no entry in `credit.md` at the pinned commit.
  Treat them as reference until provenance is confirmed; prefer re-deriving the
  technique over copying those files.

## Layout and uniform contract

Studies live at `<collection>/lib/NN_name.glsl` with a preview at
`previews/<collection>/NN_name.jpg`. A standalone study draws a full-screen
triangle and reads:

| Uniform | Meaning | Use in review |
|---|---|---|
| `uResolution` | Required viewport size | — |
| `uTime` | Seconds; VFX studies loop with `fract(uTime / period)` | Sample several times across one loop for a temporal strip, or bake a flipbook |
| `uOpen` | 0..1 intensity/state | Sweep it to see buildup → peak |
| `uLightMode` | 0 hero light, 1 grayscale "clay", 2/3 alternate keys | Mode 1 is a ready-made grayscale value check |
| `uCamMode` | 0 hero, 1 macro | Check silhouette at distance vs detail up close |

Adopt the same idea in project shaders: an intensity/state uniform and a
grayscale debug mode make the `grayscale-capture` evidence cheap to produce.

## Effect need → study

Studies marked *read* were inspected at the pinned commit; the rest are mapped
by title only. Open them and check the technique before writing the recipe card.

| Effect need | Study | Technique to extract |
|---|---|---|
| Melee slash / cleave | `vfx_stylized/lib/01_crimson_oni_blade_cleave.glsl` (read), `vfx_palette/lib/01_arcane_slash_arc.glsl` | SDF arc body, cel bands (`smoothstep` steps), ink outline from Fresnel/edge |
| Shield / barrier | `vfx_palette/lib/02_arcane_shield_hex_barrier.glsl` (read) | Analytic sphere shell, hex/Voronoi cell lattice, Fresnel rim `pow(1 - n·v, k)`, impact shockwave ring |
| Portal / rift | `vfx_palette/lib/10_arcane_portal_rift_vortex.glsl` (read) | Ellipse SDF rim with sparks, polar-coordinate vortex layer |
| Black hole / pull | `vfx_stylized/lib/04_violet_void_blackhole_pull.glsl` | Polar swirl, inward radial motion |
| Ice spikes / nova | `vfx_stylized/lib/05_frost_teal_ice_nova_spikes.glsl` | Radial cone eruption, frost palette |
| Holy pillar / smite | `vfx_stylized/lib/03_solar_gold_holy_smite_pillar.glsl` | Vertical beam column, starburst rays |
| Ground slam / fissure | `vfx_palette/lib/04_arcane_ground_slam_sigil.glsl`, `vfx_stylized/lib/06_amber_earth_seismic_fissure.glsl` | Rune SDFs drawn on, crack masks |
| Meteor impact | `vfx_palette/lib/08_arcane_meteor_impact_dome.glsl` | Impact dome, shockwave ring |
| Chain lightning / plasma | `vfx_palette/lib/09_arcane_chain_lightning_arc.glsl`, `vfx_stylized/lib/08_neon_magenta_plasma_grenade.glsl` | Jittered arc segments, plasma core |
| Projectile trail | `vfx_palette/lib/05_arcane_homing_orb_trail.glsl` | Orb core plus trailing falloff |
| Beam / channel | `vfx_palette/lib/06_arcane_channeling_beam.glsl` | Scrolling noise along a beam axis |
| Buff aura | `vfx_palette/lib/07_arcane_buff_aura_vortex.glsl` | Vortex ring around the character |
| Teleport / blink | `vfx_palette/lib/03_arcane_blink_teleport_burst.glsl` | Burst plus dissolve |
| Acid / poison splash | `vfx_stylized/lib/02_emerald_venom_acid_splash.glsl` | Splash shape, toxic palette |
| Heal | `vfx_stylized/lib/07_sakura_pink_healing_blossom.glsl` | Petal/blossom burst |
| Wind / tornado | `vfx_stylized/lib/09_jade_wind_tornado_ribbons.glsl` | Helical ribbons |
| Smoke decoy | `vfx_stylized/lib/10_indigo_shadow_smoke_decoy.glsl` | Noise smoke volume |
| Fire, embers, lava | `thermal/lib/04_laminar_to_turbulent_candle_flame.glsl` (read), `volumes/lib/14_soot_flame.glsl` (read), other `thermal/` studies | fbm flame, blackbody ember color, volume march (bake it; too costly live) |
| Water surfaces | `liquids/lib/14_rain_rings_on_a_pond.glsl` (read), other `liquids/` studies | Ring ripples, wake, swell |

## Porting rules

These studies are full-screen fragment shaders that build their own camera and
floor. A game effect is a mesh, ribbon or particle shader driven by vertex/UV
data with alpha or additive blending. So:

1. **Extract, don't copy.** Take the shape function, noise, palette ramp or
   rim term, and drive it with particle age/UV instead of screen coordinates.
2. **Port the dialect.** GLSL ES → HLSL / Unity Shader Graph / Godot shading
   language / Unreal material nodes: check `mat2` constructor order, `mod` vs
   `fmod` (sign differs for negatives), `fract` vs `frac`, and `texture` vs
   `tex2D`/`SampleTexture2D`. See the dialect map in
   [procedural shaders & flipbooks](procedural-shaders-and-flipbooks.md).
3. **Bake what is expensive.** Raymarch and volume studies loop 48–128 steps
   with several noise octaves. That is far over a mobile VFX budget; render them
   to a looping flipbook (`fract(uTime / period)` gives a seamless loop) and
   play the flipbook instead.
4. **Validate.** Run `python3 scripts/art-direction/validate-shaders.py` on the
   ported shader and attach the receipt as `shader-qc`.

The studies' own performance numbers came from one Apple M4 / ANGLE Metal
setup; they say nothing about phones.
