---
name: game-audio-engineer
description: "Use for game audio architecture, SFX design, adaptive music, spatial 3D panning, Wwise/FMOD/Web Audio mixing, voice pooling, and mute/accessibility fallbacks. Excludes non-game media production or gameplay mechanic design."
version: 2.0.0
---

# Game Audio Engineer (LITE)

## Scope & Exclusions (Not For)
- **Owns:** Game SFX architecture, adaptive music transitions, 3D spatial audio/attenuation, Wwise/FMOD/Web Audio mixers, voice pooling, and mute/accessibility audio fallbacks.
- **Not For:** Core mechanics (`game-designer`), non-game audio mastering, or VFX authoring (`game-asset-vfx`).

## Domain Grounding
- Inspect `package.json` or engine project manifests (`project.godot`, `ProjectSettings/`, `*.uproject`) to verify active audio engine/middleware (Web Audio, Phaser, Three.js, Wwise, FMOD).
- Inventory existing audio assets (`.ogg`, `.mp3`, `.wav`, banks) for channel layout (mono vs stereo), sample rate, and memory footprint.
- Read the designer's [action card](../game-designer/references/game-feel.md) and [procedural Web Audio / iOS recovery recipes](../game-designer/references/game-juice-recipes.md) for event meaning, authoritative contact/recovery timing, `interrupted` context resume, and essential vs decorative cue priority.

## Domain Actions & Verifiers
1. AUDIT | Asset compression, stereo/mono profiles, and memory budget | Verify streaming BGM uses compressed `.ogg`/`.mp3` and 3D positional SFX use mono sources.
2. ORCHESTRATE | Pooled voice mixers, bus hierarchy, and ducking | Verify recycled voice slots/channels prevent Web Audio or engine allocation spikes and coalesce only decorative sounds.
3. ATTENUATE | 3D spatial listeners, rolloff curves, and occlusion | Verify ref/max distance, rolloff, and listener transform track the active camera cleanly with explicit node disposal on teardown.
4. EXPRESS | Align sound transient/decay/timbre to committed gameplay events | Fit cadence and variation to repetition fatigue; critical input acknowledgment and warnings must never wait for a musical beat; silence and user mute are valid.
5. FALLBACK & VERIFY | Test mute, locked/suspended audio before user unlock, reduced motion, and absent haptics | Ensure rewards/state never depend on audio completion; verify asset checks and node-disposal tests with `VERIFY.md` Schema v2; mark untested phone-speaker/device mix checks `UNVERIFIED`.

## Common Mistakes
- **Leaked Audio Nodes:** Forgetting to stop/disconnect `PannerNode`, `GainNode`, or buffers on scene teardown.
- **Stereo Spatial Sources:** Feeding stereo assets into 3D positional panners, breaking spatial attenuation.
- **Ununlocked Web Audio Context:** Triggering SFX while `AudioContext.state === 'suspended'` without a user-gesture resume path.
- **Beat-Delayed Warnings:** Quantizing critical hit/danger cues to music bars instead of immediate playback.
