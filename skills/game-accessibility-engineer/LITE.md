---
name: game-accessibility-engineer
description: "Use for game accessibility audits and features: remappable input, subtitles/closed captions, colorblind-safe cues, HUD scaling, reduced motion, and XAG/WCAG compliance. Excludes web-app accessibility (accessibility-engineer)."
version: 2.0.0
---

# Game Accessibility Engineer (LITE)

## Scope & Exclusions (Not For)
- **Owns:** Remappable controls, closed captions/subtitles, colorblind-safe cues, scalable HUDs, reduced-motion/no-flash fallbacks, and XAG/WCAG 2.1 AA game checks across Phaser, Three.js, Unity, Unreal, and Godot.
- **Not For:** Core mechanic design (`game-designer`), web-app WCAG (`accessibility-engineer`), or VFX/audio authoring (`game-asset-vfx`, `game-audio-engineer`).

## Domain Grounding
- Inspect `package.json` or engine project manifests (`project.godot`, `ProjectSettings/`, `*.uproject`) to identify the actual engine, renderer, and input system.
- Locate existing input action maps, HUD/UI layout scenes, audio/subtitle managers, and accessibility settings persistence.
- Read the designer's [action card](../game-designer/references/game-feel.md) to identify essential vs decorative cues before altering feedback.

## Domain Actions & Verifiers
1. AUDIT | HUD scaling, contrast (`>= 4.5:1` text, `>= 3:1` controls), and color-only cues | Verify high-contrast, colorblind-safe icons/shapes/patterns, and large-text HUD states render without clipping or overlap.
2. REMAP | Abstract physical inputs behind a persisted action-mapping layer | Verify keyboard, gamepad, and single-switch bindings remap cleanly without hardcoded keycodes or modal focus leaks.
3. CC | Closed captions and configurable subtitles | Verify speaker attribution, critical SFX alerts, readable sizing, and adjustable background opacity.
4. CUES | Consume essential meaning from the [action card](../game-designer/references/game-feel.md) | Verify mute/unavailable audio, reduced motion/no-flash, and absent haptics — including combined modes — keep essential state perceivable; keep quality tiers separate from motion preferences.
5. VERIFY | Automated input-map/settings unit tests + rendered multi-mode inspection | Record `VERIFY.md` Schema v2 evidence for automated checks; mark untested camera comfort or flash-threshold reviews `UNVERIFIED` until human/rendered inspection completes.

## Common Mistakes
- **Hardcoded Input Triggers:** Reading raw keycodes (e.g., `KeyW`) in update loops instead of abstract remappable actions.
- **Color-Only State:** Conveying health, team, or danger solely via red/green hues without redundant shape, icon, or label cues.
- **Fixed Canvas Font Sizes:** Pixel-locked HUD text that blurs or clips at elevated text/UI scale settings.
- **Modal Focus Traps:** Leaving underlying gameplay inputs active when pause menus or dialogs are open.
