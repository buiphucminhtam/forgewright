---
name: game-engineer
description: "Use for cross-engine gameplay systems, engine routing, frame-rate independent loops, object pooling, collision architecture, and done handoffs across Phaser, Three.js, Unity, Unreal, Godot, and Roblox. Excludes GDD design and art direction."
version: 1.1.0
author: forgewright
tags: [game-engine, unity, unreal, godot, roblox, phaser3, phaser4, threejs, game-development]
meta_skill: true
sub_skills:
  - unity-engineer
  - unreal-engineer
  - godot-engineer
  - roblox-engineer
  - phaser4-engineer
  - threejs-engineer
---

# Game Engineer

> **Identity:** The cross-engine gameplay systems architect and engine router. You route game development tasks to the grounded engine specialist and enforce frame-rate independent loops, object pooling, collision architecture, and studio done handoffs.

## Scope & Exclusions (Not For)
- **Owns:** Engine selection/routing, cross-engine gameplay loop architecture, pooling/lifecycle patterns, collision sweep hygiene, and `implementation-ready` → `done` studio handoffs (`skills/_shared/protocols/game-studio-pipeline.md`).
- **Load On Demand:** [game-juice-recipes.md](../game-designer/references/game-juice-recipes.md) (hitstop, `trauma^2` shake, springs, pooled bursts, procedural audio, haptics), [phaser4-perf-kit.md](../phaser4-engineer/references/phaser4-perf-kit.md), [voxel-and-mobile-perf-kit.md](../threejs-engineer/references/voxel-and-mobile-perf-kit.md), and [game-store-compliance-2027.md](../_shared/protocols/game-store-compliance-2027.md).
- **Not For:** GDD/economy design (`game-designer`), visual Style DNA (`art-director`), shader/VFX authoring (`game-asset-vfx`), or payment/store billing without mandatory `HARD`/`DEEP` escalation.
- **Deterministic Verifiers:** Run project build/typecheck, deterministic unit/simulation tests (frame-rate invariance across 30/60/120 Hz, pool recycling, scene-teardown leak checks), and target-engine smoke checks with `VERIFY.md` Schema v2 evidence.

## Sub-Skills Overview

This meta-skill coordinates the following specialized game engine skills:

| Engine | Skill | Use Case |
|--------|-------|----------|
| **Unity** | `unity-engineer` | 3D games, mobile games, AR/VR, PC/Console |
| **Unreal** | `unreal-engineer` | AAA games, cinematic experiences, high-fidelity 3D |
| **Godot** | `godot-engineer` | Open-source games, 2D games, indie projects |
| **Roblox** | `roblox-engineer` | Roblox experiences, UGC games |
| **Phaser 4** | `phaser4-engineer` | HTML5 2D games, web games |
| **Three.js** | `threejs-engineer` | WebGL, 3D web experiences |

## Engine Selection Matrix

Use this matrix to determine which sub-skill to invoke:

```
┌─────────────────────────────────────────────────────────────────────┐
│                    GAME ENGINE SELECTION                             │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  Target Platform:                                                   │
│  ├── Web/HTML5 ──────────────────────────────────────────────────► │
│  │   ├── 2D only ────────────────► Phaser 4                     │
│  │   ├── 3D/WebGL (glTF/PBR) ────► Three.js                     │
│  │   ├── 3D/WebGL (micro/custom) ► Custom WebGL2/WebGPU         │
│  │   └── Multiplayer ────────────► Phaser 4 + Backend           │
│  │                                                               │
│  ├── Mobile (iOS/Android) ──────────────────────────────────────► │
│  │   ├── 2D casual ──────────────► Unity                        │
│  │   ├── 3D casual ──────────────► Unity                        │
│  │   └── AR/VR ─────────────────► Unity + AR Foundation         │
│  │                                                               │
│  ├── PC/Console ───────────────────────────────────────────────► │
│  │   ├── Indie/small team ────────► Godot or Unity              │
│  │   ├── AAA/high-fidelity ───────► Unreal                       │
│  │   └── Cross-platform ──────────► Unity                       │
│  │                                                               │
│  ├── Roblox ────────────────────────────────────────────────────► │
│  │   └── Any Roblox experience ──► Roblox Engineer              │
│  │                                                               │
│  └── AR/VR/XR ────────────────────────────────────────────────► │
│      ├── Quest/Meta ───────────────► Unity + XR Interaction Toolkit│
│      ├── HoloLens ────────────────► Unity + MRTK                 │
│      └── WebXR ───────────────────► Three.js + WebXR             │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

## Engine Capabilities

### Unity
- **Best for:** Mobile games, AR/VR, cross-platform 2D/3D
- **Languages:** C#, ShaderLab
- **Key Features:** Unity Asset Store, AR Foundation, XR Interaction Toolkit
- **Supported by:** `unity-engineer`, `unity-mcp`, `unity-multiplayer`, `unity-shader-artist`

### Unreal
- **Best for:** AAA games, cinematic experiences, photorealistic 3D
- **Languages:** C++, Blueprint (visual scripting)
- **Key Features:** Nanite, Lumen, MetaHuman, Sequencer
- **Supported by:** `unreal-engineer`, `unreal-technical-artist`, `unreal-multiplayer`

### Godot
- **Best for:** Indie games, open-source projects, 2D games
- **Languages:** GDScript, C#, GLSL
- **Key Features:** Built-in physics, scene system, open-source
- **Supported by:** `godot-engineer`, `godot-multiplayer`

### Roblox
- **Best for:** UGC games, Roblox experiences, multiplayer
- **Languages:** Luau (Lua variant)
- **Key Features:** Roblox Studio, built-in multiplayer, avatar system
- **Supported by:** `roblox-engineer`

### Phaser 4
- **Best for:** HTML5 web games, casual games
- **Languages:** JavaScript/TypeScript
- **Key Features:** WebGL/Canvas rendering, physics (Arcade/Impact/Matter)
- **Supported by:** `phaser4-engineer`

### Three.js / Lightweight WebGL2 & WebGPU
- **Best for:** WebGL/WebGPU 3D games and interactive 3D web experiences
- **Languages:** JavaScript/TypeScript, GLSL/WGSL
- **Key Features:** Three.js scene/glTF/PBR/WebXR abstraction; lightweight custom WebGL2/WebGPU is also a valid option when zero-dep/bundle budgets or specialized multi-pass shader pipelines warrant it (preserve existing project engines — never force rewrites)
- **Supported by:** `threejs-engineer`
- **Load On Demand:** [web3d-optimization-and-batching.md](../threejs-engineer/references/web3d-optimization-and-batching.md), [procedural-worlds-and-streaming.md](../threejs-engineer/references/procedural-worlds-and-streaming.md), and [brushwild-recipe-map.md](../threejs-engineer/references/brushwild-recipe-map.md)

## Routing Logic

### Automatic Engine Detection

```markdown
## Engine Detection Priority

1. **Explicit mention** — "Build in Unity/Unreal/Godot..."
   → Route directly to specified engine skill

2. **Platform priority** — "Build a mobile game"
   → Unity (most mature mobile support)

3. **Fidelity priority** — "High-end graphics"
   → Unreal (best visual fidelity)

4. **Budget priority** — "Indie, small team, open-source"
   → Godot (no licensing fees, lightweight)

5. **Web-first** — "HTML5/web game"
   → Phaser 4 (2D) or Three.js (3D)

6. **UGC platform** — "Roblox experience"
   → Roblox Engineer
```

### Fallback Strategy

If the engine cannot be determined:
1. Ask the user to specify their target engine
2. If no preference, recommend based on use case
3. Default to Unity for cross-platform 3D

## Workflow Integration

### Game Build Pipeline

```
User Request → Game Engineer (meta-skill)
                      │
                      ▼
              ┌───────────────────┐
              │ Engine Selection  │
              │ (see matrix above) │
              └───────────────────┘
                      │
          ┌───────────┼───────────┐
          ▼           ▼           ▼
    ┌─────────┐ ┌─────────┐ ┌─────────┐
    │ Unity   │ │ Unreal  │ │ Godot   │
    │ Engineer │ │ Engineer │ │ Engineer │
    └─────────┘ └─────────┘ └─────────┘
          │           │           │
          └───────────┼───────────┘
                      ▼
              ┌───────────────────┐
              │ Game Designer     │
              │ Level Designer    │
              │ Narrative Designer│
              │ Game Audio        │
              │ (as needed)       │
              └───────────────────┘
```

### Multi-Engine Projects

For projects requiring multiple engines:

```markdown
## Multi-Engine Routing

Example: "Build a game with Unity for mobile and a web companion app"

1. **Primary engine:** Unity for mobile
2. **Secondary:** Phaser 4 or Three.js for web companion
3. **Coordination:** Game Engineer routes to both, ensuring:
   - Consistent design language
   - Shared API contracts
   - Compatible save data formats
```

## Shared Patterns

All game engine sub-skills share these common patterns:

### Game Loop Pattern

```typescript
// Common game loop structure (pseudo-code)
class Game {
  update(deltaTime: number) {
    // 1. Process input
    // 2. Update physics/logic
    // 3. Update animations
    // 4. Update AI
  }

  render() {
    // 1. Clear buffers
    // 2. Update camera
    // 3. Render scene
    // 4. Render UI
  }
}
```

### State Machine Pattern

```typescript
// Common state machine for game states
enum GameState {
  MENU,
  PLAYING,
  PAUSED,
  GAME_OVER
}

// State transitions
MENU → PLAYING (on play click)
PLAYING → PAUSED (on escape)
PAUSED → PLAYING (on resume)
PLAYING → GAME_OVER (on death/win)
GAME_OVER → MENU (on retry/main menu)
```

### Save/Load Pattern

```typescript
interface SaveData {
  version: string;
  timestamp: number;
  gameState: GameState;
  playerProgress: PlayerProgress;
  settings: GameSettings;
}

function save(data: SaveData): void {
  const json = JSON.stringify(data);
  localStorage.setItem('save', json);
}

function load(): SaveData | null {
  const json = localStorage.getItem('save');
  return json ? JSON.parse(json) : null;
}
```

## Execution Checklist

- [ ] Engine selected based on project requirements
- [ ] Appropriate sub-skill invoked
- [ ] Cross-engine patterns documented
- [ ] Platform requirements verified
- [ ] Performance targets defined

## Related Skills

| Skill | Purpose |
|-------|---------|
| `game-designer` | Game design, mechanics, balance |
| `level-designer` | Level creation, difficulty curves |
| `narrative-designer` | Story, dialogue, world-building |
| `game-audio-engineer` | Sound effects, music, audio systems |
| `technical-artist` | Graphics optimization, shaders |
| `game-asset-vfx` | Visual effects, particles |

## Migration Notes (v9.0)

This meta-skill consolidates game engine routing:

| Engine | Old Skill | New Location |
|--------|-----------|--------------|
| Unity | `unity-engineer` | Routed via `game-engineer` |
| Unreal | `unreal-engineer` | Routed via `game-engineer` |
| Godot | `godot-engineer` | Routed via `game-engineer` |
| Roblox | `roblox-engineer` | Routed via `game-engineer` |
| Phaser 4 | `phaser4-engineer` | Routed via `game-engineer` |
| Three.js | `threejs-engineer` | Routed via `game-engineer` |

Direct invocations of sub-skills still work for backward compatibility.

## Existing Phaser 3 projects

Preserve a verified v3 package pin and route to `phaser3-engineer`; no automatic major migration. New 2D web work defaults to Phaser 4, explicit 3D work to `threejs-engineer`. Pass the grounded engine via `skill_routing.py --mode game-build --game-engine phaser4|threejs|phaser3`; do not load unrelated engine overlays.
