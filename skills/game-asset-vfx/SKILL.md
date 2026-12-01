---
name: game-asset-vfx
description: "Use for real-time game VFX: particles, shaders, flipbooks, trails, combat impacts, game feel, combo/win celebrations, and VFX optimization (hiệu ứng game/VFX/combo). Excludes video editing, ads/trailers, and photo editing."
version: 5.0.0
author: forgewright
tags: [game-assets, vfx, particles, shaders, flipbook, game-feel, combo, celebration, mobile, accessibility]
---

# Game Asset & VFX

## Scope & Exclusions (Not For)
- **Owns:** Real-time game particles, procedural VFX shaders, flipbooks, slash ribbons/trails, decals, combat impacts, combo/win celebrations, and VFX performance budgets across Three.js/WebGL/WebGPU, Canvas, Capacitor web games, Phaser 4/3, PixiJS, Unity, Unreal, Godot, and Roblox.
- **Not For:** Video editing, video ads/trailers, footage compositing, standalone photo editing, core game rules/economy (`game-designer`), or full engine migration.
- **Deterministic Verifiers:** Run `validate-shaders.py`, `sprite-anim-qc.py` (flipbooks), temporal `vision-review.sh --type vfx`, and real-device p95/p99/overdraw/thermal profiling (`VERIFY.md` Schema v2); keep untested device limits `UNVERIFIED`.

## Domain Authority

Own the real-time visual feedback contract: readability, art/timing translation,
representation, effect lifecycle and measured rendering cost. Consume
`PIPELINE_CONTEXT.visual_basis` and the validated Visual Evidence Card binding
from the pipeline; use the shared [visual foundations](../_shared/game-visual-foundations.md)
and [visual grounding](../_shared/protocols/visual-grounding.md) as analysis lenses.
If a production art decision lacks a GROUNDED basis, return
`NEEDS_PIPELINE_GROUNDING`; original exploratory prototypes may be labeled
hypotheses for review. Do not treat training prior or these recipes as visual evidence.

Game rules, economy, reward authority and renderer migration belong to their
existing owners. Keep sprite/asset polish in scope when it supports the game's
visual language. A silent ambient effect or a flat sprite can be intentional;
there is no mandatory particle count, layer count, palette or audio pairing.

## Specialist Inputs

For a material feel change, consume the designer's
[action card](../game-designer/references/game-feel.md): intended action,
commit/contact, recovery, cue hierarchy and proposed ablation. Preserve this
skill's effect/event/lifecycle authority; return input, camera or rule findings
to their owners instead of covering them with more effects.

Before selecting an effect implementation, inspect the actual project:

- Engine/version, renderer, render pipeline, camera, canvas/webview and target
  devices from manifests, scene code and installed packages. Capacitor is a
  host wrapper, not evidence that a game uses Three.js. Verify uncertain APIs
  against documentation for the installed version.
- Existing effect manager, event source, board/entity identity, scene lifetime,
  pause/restart/background handling and reward transaction owner.
- Art direction: approved silhouettes, palette/value hierarchy, materials,
  motion language, gameplay region and UI/safe areas that must stay readable.
- Worst expected event overlap, device evidence, motion settings, asset
  provenance and current performance baseline. Missing measurements stay
  `UNVERIFIED`; do not substitute desktop/emulator FPS.

## Specialist Heuristics

1. **Readability → art/timing → representation → density.** Show the action's
   origin, direction, outcome and importance. Preserve targets and board state
   at the peak. Fix an unclear silhouette or monotonous timing before adding
   particles. A grounded multi-layer timeline can use shape, light, motion,
   text and optional sound without turning every layer into an emitter.
2. **Palette roles and silhouette serve gameplay.** Separate focal accents
   from ambient values; test light/dark backgrounds, grayscale and small
   screens. Reinforce color with shape, icon/text or another available channel.
   Do not impose universal hue bans, palette ratios or shape meanings.
3. **Use the current renderer first.** Prefer existing sprites/tweens/native
   particle systems for bounded effects. Compare atlas/flipbook, ribbon/trail,
   mesh and instanced representations only where they solve a measured or
   visible problem. Avoid an engine rewrite for a confetti burst.
4. **Reuse and admission are separate.** A fixed-size collection is not proof
   of an object reuse pool. Pool instances/resources with a reset contract;
   independently cap active effects, particles, emitters and transparent
   coverage. GPU particles are not always faster on mobile: simulation savings
   can lose to fill-rate, blending, bandwidth or synchronization cost.
5. **Effects observe committed gameplay events.** Gameplay/reward must not
   depend on effect completion. Event revision and scene generation guard
   against stale callbacks, reused objects, duplicate delivery and restart.
6. **Reduce decoration before essential information.** Drop/coalesce ambient
   and repeated flourish at saturation; retain an inexpensive action/result
   cue. Support cancellation, disabled VFX, reduced motion and no-flash
   treatments without changing the game's result.

## Workflow and Domain Artifacts

### 1. Ground and specify

Inspect the smallest affected scene and effect/event path. Write an effect spec
in the project's existing design/task format (do not create a second framework):

| Spec field | Required decision |
|---|---|
| Event and authority | committed event kind, event ID/revision, scene generation, reward owner |
| Meaning and priority | what the player learns; focal/secondary/ambient; protected gameplay/UI regions |
| Art contract | silhouette, palette roles, materials, reference binding, prohibited drift |
| Timeline | anticipation, impact, travel, settle; per-layer start/end, curves and overlap policy |
| Representation | sprite/atlas/flipbook/ribbon/mesh; blend/depth; texture ownership |
| Resource policy | reuse/reset, active cap, admission/drop/coalesce policy, cleanup owner |
| Lifecycle | cancellation/restart/background, stale callback guards, accessibility variants |
| Evidence | rendered readability review, event/lifecycle checks, device baseline and profiling plan |

Read [VFX craft & anti-slop](references/vfx-craft-and-antislop.md) for the
Shape → Timing → Value → Color craft grammar, 6-layer onion anatomy, blend-mode
stacking discipline (dark alpha-backed layers under bright additive accents),
VFX anti-slop redline, and the strict `VfxAdmissionController` pattern. Read
[procedural shaders & flipbooks](references/procedural-shaders-and-flipbooks.md)
for portable SDF slash arcs, polar shockwaves, noise erosion/dissolve, flipbook
sub-UV blending, soft-particle depth fade, and zero-allocation hit-flash recipes.
For spells, weapons and impacts upgraded as a set, apply section 5 of the
craft reference (five beats, one silhouette per effect, soft particles,
bloom only on the hottest cores, draw-call budget, motion verification) and
track each effect through the VFX track of the
[Game Art Production Pipeline](../_shared/protocols/game-art-production-pipeline.md).
Keep real-time emitters, trails, glow, and erosion in engine shaders/code, while
using the host's native image generator (e.g. `image-generator`, anchored to the
approved Style DNA) plus `scripts/art-direction/postprocess-gen-asset.py` when
an effect or prop requires custom painterly decals, crafted sprite textures, or
illustrated emblem art rather than geometric primitives.
Use the [glsl-studies recipe map](references/glsl-studies-recipe-map.md) to find
a pinned, MIT-licensed technique reference and the rules for porting it.
Read [art, puzzle & combat recipes](references/art-and-recipes.md) for original
worked specs (counts and milliseconds are **proposed starting points, not
benchmarks or universal quality standards**). Obtain playtest/art review before
calling a treatment accepted; do not claim improved retention or “best” visuals.

Sync combat VFX markers, fixed-tick timing, and hitstop clocks with
[animation-engineer](../animation-engineer/SKILL.md) using
`schemas/game-motion-vfx-contract.schema.json`.

### 2. Select only the relevant engine reference

| Observed runtime | Load on demand |
|---|---|
| Three.js (WebGL2/WebGPU TSL), Phaser 4, PixiJS v8, Canvas, Capacitor | [Web rendering](references/web-rendering.md) |
| Unity (URP/HDRP/Built-in, Shuriken & VFX Graph) | [Unity](references/unity.md) + [Unity Shader Artist](../unity-shader-artist/SKILL.md) |
| Godot 4 (`GPUParticles2D/3D`, `GDShader`, Glow) | [Godot](references/godot.md) |
| Unreal Engine 5 (Niagara, GAS `GameplayCue`, PSOs) | [Unreal](references/unreal.md) + [Unreal Technical Artist](../unreal-technical-artist/SKILL.md) |
| Roblox (`ParticleEmitter`, `Beam`, `Trail`, `PartCache`) | [Roblox](references/roblox.md) |
| Engine not yet identified | Inspect runtime first; do not invent file paths, helper imports or dependencies |

There is no assumed `@shared` VFX library. Reuse project helpers only when present
and appropriate. Do not add a renderer or a heavy dependency by default.

### 3. Integrate safe event and resource lifetimes

Apply [lifecycle and accessibility](references/lifecycle-and-accessibility.md).
Trace commit → presentation, with a token per play invocation rather than only a
scene check. Test delayed work after cancellation and instance reuse. Reward
idempotency belongs to the gameplay transaction layer, not the particle pool.

### 4. Review, validate shaders/flipbooks and profile

1. **Deterministic Shader & Flipbook Checks:** Run
   `python3 scripts/art-direction/validate-shaders.py` on custom VFX shaders and
   `python3 scripts/art-direction/sprite-anim-qc.py` on authored VFX flipbooks
   (border clipping, pivot drift, alpha bleed, luminance flash telemetry).
2. **Temporal Visual Review:** Capture an ordered keyframe strip
   (`Anticipation | Impact Peak | Peak Overlap | Dissipation | Grayscale Peak`)
   and review with `bash scripts/art-direction/vision-review.sh review <strip.png> --type vfx`.
3. **Profile Real Overlap:** Review the effect inside actual play, including
   overlap, rather than just in a showcase. Use
   [mobile profiling and acceptance](references/profiling-and-acceptance.md)
   to separate CPU/GPU time, frame p95/p99, thermal behavior and overdraw.
   Structural checks prove integration; they do not prove beauty, phone
   performance or photosensitivity safety. Report untested limits explicitly.

## Domain Failure Modes

| Evidence/sign | Correction |
|---|---|
| More particles obscure targets or score | simplify silhouette, palette/value and timeline; reduce coverage |
| Flat timing despite many layers | vary onset/acceleration/decay according to the action meaning |
| New objects/materials on every event | inspect allocation; reuse/reset where worthwhile; verify disposal |
| Pool size interpreted as active cap | add independent admission accounting and deterministic overload policy |
| Callback mutates next board or reused instance | guard generation/revision/play token and cancel owned tasks |
| Win replay gives another reward | move idempotency to committed gameplay transaction; VFX is an observer |
| Resume dumps missed emissions | pause/cancel cosmetics and reset the time origin; do not catch up bursts |
| GPU solution regresses a phone | compare same-art workload; inspect fill-rate, passes, bandwidth and heat |
| Reduced motion erases success information | keep persistent icon/text/state and optional sensory alternatives |

## Domain Verifiers and Handoff Contract

Deliver the effect spec, asset provenance, implementation/cleanup ownership,
normal and reduced-motion rendered evidence, event saturation/restart/background
checks, and device profiling results with configuration and limitations. Hand the
engine specialist exact integration facts; return scope-changing findings as
`DOMAIN_FINDING` to the pipeline. Do not certify gameplay, rewards, accessibility,
aesthetics or mobile performance from a successful build alone.

Primary sources and their precise scope are listed in
[sources](references/sources.md); read the linked source when its API or criteria
matter. These sources support technical constraints and design lenses, not
copied assets, exact production recipes or business outcome claims.
