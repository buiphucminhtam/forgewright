---
name: xr-engineer
description: "Use when building VR, AR, or MR spatial experiences — WebXR, OpenXR, Quest, Vision Pro, hand/gaze/controller input, spatial UI, and stereoscopic comfort optimization. Excludes flat 2D web apps or non-XR game loops."
version: 2.1.0
---

# XR Engineer (LITE)

## Scope & Exclusions (Not For)
Own **immersive VR/AR/MR engineering**: WebXR/OpenXR sessions, stereoscopic single-pass rendering, spatial UI legibility, hand/eye/controller interaction, locomotion comfort, and Quest/Vision Pro/PCVR performance.

**Not For:** flat 2D web/mobile UI (`ui-designer`/`frontend-engineer`), non-XR desktop Three.js scenes (`threejs-engineer`), or backend APIs (`software-engineer`).

## SOLVE Step 2: GROUND
| Assumption | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| XR runtime & SDK pins | Inspect `package.json` (`three`/`@react-three/xr`/`webxr`), Unity `Packages/manifest.json` (`openxr`), or UE `.uproject` | ... | verified XR SDK versions and target headset platform |
| Comfort & frame-rate targets | Read target device spec (Quest/Vision Pro/PCVR 72–120Hz, stereo pass, IPD/scale) | ... | documented frame-time budget and locomotion comfort constraints |
| Local build/test runner | Run project typecheck/unit test command (`vitest`/`tsc`/UTF/UBT) | ... | observed baseline exit code (mark headset-only checks `UNVERIFIED`) |

## SOLVE Step 3: DECOMPOSE & VERIFY (Schema v2)
1. SPATIAL & INPUT | Keep real-world meter scale (`1 unit = 1m`), correct matrix multiplication order (local rotation vs world translation), and comfortable spatial UI placement (1.2–2.5m, angular text legibility) | Support hand/gaze/controller fallbacks and teleport/snap-turn comfort options.
2. STEREO PERFORMANCE | Enable single-pass instanced/multiview rendering; eliminate per-frame `Vector3`/`Matrix4` GC allocations inside render loops; avoid world-locked camera acceleration that triggers motion sickness | Separate reduced-motion comfort from visual quality tiers.
3. VERIFY | Run deterministic transform/raycast/interaction unit tests and build checks; test in WebXR emulator or target headset when available | Bind observed test/build outputs and `tree_sha` (`VERIFY.md` Schema v2; mark unmeasured headset FPS/comfort checks `UNVERIFIED`).

## Failure Modes
Incorrect matrix transform order causing orbital drift; skipping single-pass instanced stereo rendering; per-frame `Vector3`/`Matrix4` GC spikes causing reprojection stutter; head-locked UI or forced smooth camera acceleration causing motion sickness.
