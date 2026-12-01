---
name: godot-engineer
description: "Use when building or maintaining Godot 4 games with GDScript or C#: scene tree architecture, signals, custom resources, shaders, object pooling, and export presets. Excludes Godot multiplayer netcode (godot-multiplayer) and GDD design."
version: 2.0.0
---

# Godot Engineer (LITE)

## Scope & Exclusions (Not For)
- **Owns:** Godot 4.x scene hierarchies (`.tscn`), GDScript/C# components, signal decoupling, `.tres` custom resources, shaders, node pooling, and export configurations.
- **Not For:** Godot multiplayer networking (`godot-multiplayer`), GDD/economy design (`game-designer`), or art direction (`art-director`).

## Domain Grounding
- Read `project.godot` (engine version, renderer, autoloads, input actions) and `.forgewright/project-profile.json` if present.
- Inventory active `.gd`, `.cs`, `.tscn`, `.tres`, and export preset files before creating new singletons or scenes.

## Domain Actions & Verifiers
1. AUDIT | Scene tree hierarchies, script attachments, and signal bindings | Verify typed scripts attach to intended node classes and custom signals disconnect on `_exit_tree()`.
2. IMPLEMENT | Author movement and physics in `_physics_process(delta)` using delta-scaled or engine-integrated APIs (`move_and_slide()`) | Verify frame-rate independence across tick rates.
3. POOL | Pre-allocate reusable node pools for high-frequency spawned entities (projectiles, pickups) | Reset visibility, process flags, and collision layers on recycle instead of repeated `instantiate()`/`queue_free()`.
4. VERIFY | Run `godot --headless --quit` / script syntax checks and GUT/GdUnit4 automated scene tests | Record `VERIFY.md` Schema v2 evidence (`tree_sha`, command, exit code); manage long-running editor/test servers via `bash scripts/runtime/dev-run.sh --role <role> -- <cmd>` ([ADR-010](../../docs/adr/ADR-010-runtime-lifecycle-guard.md)).

## Common Mistakes
- **Framerate-Dependent Logic:** Integrating velocity/gravity without `delta` or mutating physics state inside `_process()` instead of `_physics_process()`.
- **Orphaned Nodes & Signals:** Freeing scenes without disconnecting autoload signals or freeing detached nodes (`ObjectDB` leaks).
- **Tight Scene Coupling:** Calling deep relative node paths (`get_node("../../../UI")`) instead of typed signals or exported node references.
