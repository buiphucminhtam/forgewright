---
id: game-test-protocol
title: Game Test Protocol
summary: Core protocol for game test protocol.
status: active
version: 1.1.0
owners: [core]
triggers: []
used_by: [all]
related: []
supersedes: []
superseded_by: null
---
# Game Test Protocol

**Game-specific testing pipeline integrated with the universal Quality Gate and Task Validator.** Applies to ALL game engines (Unity, Unreal, Godot, Roblox) and Game Build mode.

---

## When to Run

| Phase | Protocol | When |
|-------|----------|------|
| After Game Designer | Testability Review | Before engine implementation begins |
| After Unity/Unreal/Godot Engineer | Game Build Verification | Each engine skill completes |
| After Level Designer | Level Validation | Each level/encounter is built |
| After Technical Artist | VFX/Audio Verification | Visual/audio assets are implemented |
| After QA Engineer (Game) | Gameplay Systems Test | All mechanics are integrated |
| At Build Gate | Full Game Test Suite | Before build approval |
| Merge/Deploy | Regression + Contract | Parallel workers merge |

## Managed browser and emulator resources

For ad-hoc game playtests, use the managed entrypoints under
`scripts/runtime/game-test-session.mjs`; do not repeatedly launch raw browsers,
background an emulator with `&`, or auto-open Simulator.app/report windows.
Read [Guardrail Rule 15](guardrail.md)
for the authoritative admission, ownership, cleanup and external-tool limits.
Existing project-owned bounded CI runners retain their own concurrency and
teardown contracts.

```bash
# One admitted browser/context, one reused page for gameplay and viewport checks.
npm --prefix tests/game/fixtures/threejs-lifecycle run test:browser
# Local Android SDK/emulator setup (generates project-local managed launcher; Ctrl-C requests owned cleanup).
bash scripts/testing/setup-local-emulators.sh
# On macOS, select an existing available Shutdown device by its exact UUID.
node scripts/testing/run-local-simulator.mjs --udid <device-UUID>
```

The Android setup script generates the managed launcher for the current project;
run it from that project's root. Simulator discovery is read-only; already
Booted devices are refused and preserved. No launcher creates a cloud VM or
deletes/erases simulator devices. Standalone emulator sessions time out after
30 minutes; the browser fixture defaults to two minutes. Waiting for admission
is bounded, and a queued/cancelled invocation may not create resources later.

For custom trusted tests, call `runGameTest(options, async session => ...)`,
`createGameBrowser(session, browserType, contextOptions)`, or
`createGameSimulator(session, udid)`. Use `resourceKind: 'combined'` for one
browser plus one emulator in a single session; do not acquire nested heavy
slots. Register every owned server with `session.own({close, isClosed})`.
Validate actual teardown before emitting PASS. A resolved harness interrupt
only proves session interruption, not browser/VM quiescence. Missing provider
ownership/list/close support is BLOCKED; never fabricate it from a URL match.

---

## Integration with Universal Protocols

### Quality Gate Integration

Game tests feed into the universal Quality Gate at Level 3 (Quality Standards):

```
Level 1 (Build):    Game builds successfully (Unity: Editor.Log, Unreal: UAT, Godot: godot --headless --quit)
Level 2 (Regression): Existing gameplay tests pass
Level 3 (Standards): Game-specific test results (see below)
Level 4 (Trace):    Gameplay coverage traced to GDD acceptance criteria
```

### Task Validator Integration

Game deliveries are validated against Task Contracts:

```
1. Contract Compliance — Does build match mechanic spec?
2. Boundary Check — Engine-specific output structure respected?
3. Required Artifacts — Build artifact, balance report, test results?
4. Forbidden Patterns — No hardcoded values, no TODO stubs?
5. Build Check — Does the game actually run?
6. Test Check — Do gameplay tests pass?
7. Anti-Hallucination — Mechanic specs match implementation?
```

---

## Game Test Categories

### Category 1 — Mechanics Validation

**What it tests:** Each gameplay mechanic from Game Designer specs.

**Engine-specific test frameworks:**

| Engine | Framework | Command |
|--------|-----------|---------|
| Unity | Unity Test Framework (UTF) + NUnit | Unity Editor `-runTests` with the project-pinned UTF |
| Unreal | Automation System + Functional Testing Plugin | `RunUAT RunUnreal` or Editor |
| Godot | GDScript tests + `godot --test` | `godot --headless --test` |
| Roblox | Roblox Test Runner + LuaUnit | Studio or CLI |
| **Phaser 4 / pinned legacy 3** | **Vitest/Jest + logic extraction** | `npm test` (unit) + `npx playwright test` (E2E) |
| **Three.js** | **Vitest + ECS system tests** | `npm test` (unit) + `npx playwright test` (E2E) |

> **Phaser 3 & Three.js Testing Strategy:** Unlike Unity/Unreal/Godot, web engines don't have built-in test frameworks. The standard approach is **logic extraction + unit testing** — extract game logic (damage formulas, state machines, economy) into pure TypeScript classes without Phaser/Three.js dependencies, then test with Vitest/Jest. E2E testing via Playwright for browser-based flows.

**Test coverage targets:**

```
┌─ Mechanics Coverage ────────────────────────────────┐
│ Combat System:     ████████████████████ 100%         │
│ Movement System:   ████████████████████ 100%         │
│ Progression/XP:    ████████████████░░░  80%         │
│ Economy:           ████████████████░░░░  78%         │
│ AI Behavior:       ██████████████░░░░░░  65%         │
│ UI/UX Interactions: ████████████████████ 100%         │
└────────────────────────────────────────────────────┘
```

**Test examples per mechanic:**

```csharp
// Unity: Combat System Tests (NUnit)
[Test] public void Combat_DamageCalculation_MatchesFormula()
{
    var damage = DamageCalculator.Calculate(
        attackerATK: 50,
        defenderDEF: 20,
        skillMultiplier: 1.5f,
        isCritical: true
    );
    Assert.AreEqual(130f, damage); // (50 * 1.5 - 20 * 0.5) * 2 = 130
}

[Test] public void Combat_CriticalHit_10PercentChance()
{
    int crits = 0;
    for (int i = 0; i < 10000; i++)
        if (DamageCalculator.IsCriticalHit()) crits++;
    Assert.IsTrue(crits >= 800 && crits <= 1200); // ~10% ± 20%
}

[Test] public void Combat_IFrames_DuringDodgeRoll()
{
    player.DodgeRoll();
    Assert.IsTrue(player.IsInvulnerable);
    Assert.IsTrue(player.invulnerableTimer > 0);
}
```

```gdscript
# Godot: Movement System Tests
func test_movement_speed_matches_design():
    var player = Player.new()
    assert_eq(player.max_speed, 5.0)  # From GDD: 5 m/s

func test_jump_height_formula():
    var player = Player.new()
    var jump_height = calculate_jump_height(player.jump_force, 60)
    assert_almost_eq(jump_height, 2.5, 0.1)  # From GDD: 2.5m
```

### Category 2 — Balance Validation

**What it tests:** Economy, progression curves, difficulty scaling against GDD balance tables.

**Balance test matrix:**

| Test | Expected | Tolerance | Priority |
|------|----------|-----------|----------|
| Level 1 player vs Level 1 enemy | 3-5 hits to kill | ±1 | Critical |
| Time to level 1→2 | 30-60 seconds | ±10s | High |
| Gold per session | 500-800 gold | ±50 | Medium |
| Enemy difficulty curve | +15% per 5 levels | ±5% | High |

**Automated balance tests:**

```csharp
// Unity: Balance Tests
[Test] public void Balance_EnemyScaling_MatchesFormula()
{
    var enemy1 = EnemyFactory.Create("Goblin", level: 1);
    var enemy5 = EnemyFactory.Create("Goblin", level: 5);
    var enemy10 = EnemyFactory.Create("Goblin", level: 10);

    float ratio5 = enemy5.HP / enemy1.HP;
    float ratio10 = enemy10.HP / enemy1.HP;

    // Expected: 15% increase per 5 levels = 1.15^1 and 1.15^2
    Assert.AreEqual(1.15f, ratio5, 0.05f); // ±5% tolerance
    Assert.AreEqual(1.32f, ratio10, 0.07f);
}
```

### Category 3 — State Machine Validation

**What it tests:** All mechanic state machines match GDD state diagrams.

**Validation approach:**

1. Map every state from GDD spec to engine implementation
2. Verify all transitions exist and are correct
3. Test edge cases: simultaneous inputs, interrupts, dead states

```csharp
// Unity: Combat State Machine Tests
```

### Phaser 3 Mechanics Tests

```typescript
// tests/gameplay/DamageCalculator.test.ts
// Extract business logic from Phaser Scene → testable TypeScript
import { DamageCalculator } from '../../src/gameplay/combat/DamageCalculator';

describe('DamageCalculator', () => {
    it('should apply crit multiplier correctly', () => {
        const damage = DamageCalculator.calculate({
            attackerATK: 50,
            defenderDEF: 20,
            skillMultiplier: 1.5,
            isCritical: true,
        });
        expect(damage).toBe(130); // (50 * 1.5 - 20 * 0.5) * 2 = 130
    });

    it('should never deal less than 1 damage', () => {
        const damage = DamageCalculator.calculate({
            attackerATK: 5,
            defenderDEF: 100,
            skillMultiplier: 1.0,
            isCritical: false,
        });
        expect(damage).toBe(1);
    });
});

// tests/gameplay/StateMachine.test.ts
describe('StateMachine', () => {
    it('should transition through valid states', () => {
        const sm = new StateMachine()
            .addState('idle', mockState('idle'))
            .addState('walk', mockState('walk'))
            .setTransitions({ idle: 'walk', walk: 'idle' })
            .transitionTo('idle');
        sm.update(16);
        expect(sm.currentStateName).toBe('idle');
    });
});

// tests/gameplay/EnemyFactory.test.ts
describe('EnemyFactory', () => {
    it('should spawn enemy with correct stats', () => {
        const factory = new EnemyFactory(scene, pool);
        const enemy = factory.spawn('goblin', 100, 200);
        expect(enemy.health).toBe(50);
        expect(enemy.speed).toBe(3.0);
        expect(enemy.scoreValue).toBe(10);
    });
});
```

### Three.js ECS Systems Tests

```typescript
// tests/systems/CombatSystem.test.ts
// ECS systems are pure logic — testable without Three.js
import { CombatSystem } from '../../src/systems/gameplay/CombatSystem';

describe('CombatSystem', () => {
    let combat: CombatSystem;

    beforeEach(() => { combat = new CombatSystem(); });

    it('damage formula matches GDD specification', () => {
        // (50 * 1.5 - 20 * 0.5) * 2 = 130
        const damage = combat.calculateDamage(50, 20, 1.5, true);
        expect(damage).toBe(130);
    });

    it('minimum damage is 1', () => {
        const damage = combat.calculateDamage(5, 100, 1.0, false);
        expect(damage).toBe(1);
    });
});

// tests/ecs/World.test.ts
describe('ECS World', () => {
    it('should return entities with required components', () => {
        const world = new World();
        const e = world.createEntity();
        world.addComponent(e, 'Health', { current: 100, max: 100 });
        world.addComponent(e, 'Transform', {
            position: { x: 0, y: 0, z: 0 },
            rotation: { x: 0, y: 0, z: 0 },
        });

        const found = world.getEntitiesWithComponents('Health', 'Transform');
        expect(found).toContain(e);
    });
});

// tests/systems/MovementSystem.test.ts
describe('MovementSystem', () => {
    it('should normalize diagonal movement', () => {
        const speed = 5.0;
        const diagonal = Math.sqrt(2); // ~1.414
        expect(speed / diagonal).toBeCloseTo(3.54, 1);
    });
});
```
[Test] public void CombatStateMachine_IdleToAttack1_Valid()
{
    fsm.SetState<IdleState>();
    fsm.ReceiveInput(InputType.Attack);
    Assert.IsInstanceOfType(fsm.CurrentState, typeof(Attack1State));
}

[Test] public void CombatStateMachine_Attack2CancelIntoDodge()
{
    fsm.SetState<Attack2State>();
    fsm.AdvanceTime(0.1f); // Within cancel window
    fsm.ReceiveInput(InputType.Dodge);
    Assert.IsInstanceOfType(fsm.CurrentState, typeof(DodgeRollState));
}

[Test] public void CombatStateMachine_RecoveryBlocksInput()
{
    fsm.SetState<RecoveryState>();
    fsm.ReceiveInput(InputType.Attack);
    Assert.IsInstanceOfType(fsm.CurrentState, typeof(RecoveryState)); // Still recovering
}
```

### Category 4 — Performance Validation

**What it tests:** Game meets performance targets (frame rate, memory, load times).

**Historical illustrative targets, not acceptance criteria:**

The numbers below are unvalidated examples. Replace them with the approved
named hardware/browser/renderer, build and representative workload contract,
including measured baseline and regression tolerance, before authoring a test.
Preserve a real project's approved limits and protected reference tolerances.
Neither a platform label nor a user-agent string establishes a performance
budget; missing target evidence is UNVERIFIED.

| Platform | Target FPS | Min FPS | Memory | Load Time |
|----------|-----------|---------|--------|-----------|
| PC High | 60 fps | 50 fps | 4 GB | < 5s |
| PC Low | 30 fps | 24 fps | 2 GB | < 8s |
| Mobile | 30 fps | 24 fps | 1 GB | < 10s |
| Console | 60 fps | 50 fps | 8 GB | < 8s |
| WebGL | 30 fps | 24 fps | 512 MB | < 15s |
| **Phaser 3 (Web)** | **60 fps** | **50 fps** | **< 200 MB** | **< 5s** |
| **Three.js (WebGPU)** | **60 fps** | **50 fps** | **< 512 MB** | **< 8s** |
| **Three.js (WebGL)** | **30 fps** | **24 fps** | **< 512 MB** | **< 8s** |

**Automated performance tests:**

The legacy sketches below require project-owned fixtures and imports; they are
not executed evidence. Example thresholds must be replaced by the target
contract. `approvedWorkload` denotes that project's fixture-supplied budget,
not a helper shipped by Forgewright. Use the existing lifecycle fixtures for
executed ownership/state checks; counts alone cannot certify memory or feel.

```csharp
// Unity: Performance Tests

### Phaser 3 Performance Tests

```typescript
// tests/performance/ParticleBudget.test.ts
describe('Particle Budget', () => {
    it('respects the approved workload active-particle limit', () => {
        const budget = approvedWorkload.activeParticleLimit;

        // Simulate particle spawning
        const activeParticles = simulateGameLoop();
        expect(activeParticles).toBeLessThanOrEqual(budget);
    });

    it('should dispose all tweens on scene shutdown', () => {
        const tweensCreated = countActiveTweens();
        expect(tweensCreated).toBeGreaterThan(0);
        scene.scene.stop();
        // Zero leaked tweens should survive scene shutdown
        expect(countActiveTweens()).toBe(0);
    });
});

// tests/performance/MemoryLeak.test.ts
describe('Object Pool', () => {
    it('should not leak objects on repeated spawn/release', () => {
        const pool = new PoolManager(createEnemy, resetEnemy, 10);
        for (let i = 0; i < 1000; i++) {
            const e = pool.acquire();
            pool.release(e);
        }
        expect(pool.availableCount).toBeLessThanOrEqual(10 + 1000);
    });
});
```

### Three.js Performance Tests

```typescript
// tests/performance/DrawCallBudget.test.ts
describe('Draw Call Budget', () => {
    it('should stay under 100 draw calls per frame', async () => {
        // Example project budget, not a universal device capability.
        const MAX_DRAW_CALLS = 100;
        const renderer = new WebGPURenderer();
        const scene = setupScene();

        await renderer.init();
        await renderer.renderAsync(scene, camera);
        const info = renderer.info;

        expect(info.render.calls).toBeLessThanOrEqual(MAX_DRAW_CALLS);
    });

    it('should dispose geometry and material on mesh removal', () => {
        const geometry = new THREE.BoxGeometry(1, 1, 1);
        const material = new THREE.MeshStandardMaterial();
        const mesh = new THREE.Mesh(geometry, material);

        scene.add(mesh);
        scene.remove(mesh);

        const geometryDisposed = vi.fn();
        const materialDisposed = vi.fn();
        geometry.addEventListener('dispose', geometryDisposed);
        material.addEventListener('dispose', materialDisposed);
        geometry.dispose();
        material.dispose();
        expect(geometryDisposed).toHaveBeenCalledTimes(1);
        expect(materialDisposed).toHaveBeenCalledTimes(1);
        // These events prove API calls, not physical GPU-memory reclamation.
    });
});

// Runnable, bounded pooling/disposal and damage contracts:
// tests/game/fixtures/threejs-lifecycle/unit.test.mjs
// Compile the paired TypeScript first, then run npm test in that fixture.
// Count factory calls and assert object identity reuse. Browser GPU memory is
// not exposed by a portable GPU.memory.allocate API. Renderer resource counts
// are diagnostics, not GPU byte measurements or mobile performance proof.
```
[Test] public void Performance_60FPS_OnMainMenu()
{
    StartProfiling();
    LoadScene("MainMenu");
    Wait(2f); // Let scene settle
    float avgFPS = GetAverageFPS();
    StopProfiling();
    Assert.IsTrue(avgFPS >= 58f, $"FPS dropped to {avgFPS}");
}

[Test] public void Performance_MemoryUnder_2GB_PC()
{
    var initialMemory = GetTotalAllocatedMemoryMB();
    LoadAllGameScenes();
    var peakMemory = GetPeakAllocatedMemoryMB();
    Assert.IsTrue(peakMemory - initialMemory < 2000f,
        $"Memory exceeded 2GB: {peakMemory - initialMemory}MB");
}
```

### Category 5 — Build Verification

**What it tests:** Game builds without errors on target platforms.

**Build test pipeline:**

```
1. Syntax Check — All scripts compile
2. Reference Check — No missing ScriptableObject references
3. Scene Validation — All required scenes exist and load
4. Asset Validation — All required assets are present
5. Platform Build — Build succeeds for target platforms
6. Boot Test — Game launches and reaches main menu
```

```csharp
// Unity: Build Validation Tests

### Phaser 3 Build Tests

```typescript
// tests/build/ViteBuild.test.ts
describe('Build Verification', () => {
    it('should compile TypeScript without errors', async () => {
        const result = await exec('npx tsc --noEmit');
        expect(result.exitCode).toBe(0);
    });

    it('should produce valid bundle with no missing imports', async () => {
        const result = await exec('npx vite build');
        expect(result.exitCode).toBe(0);
        expect(fs.existsSync('dist/index.html')).toBe(true);
        expect(fs.existsSync('dist/assets/')).toBe(true);
    });

    it('should have no missing shared lib references', () => {
        const bundle = fs.readFileSync('dist/assets/*.js', 'utf8');
        // Verify shared libs are bundled
        expect(bundle).not.toContain('undefined');
    });
});
```

### Three.js Build Tests

```typescript
// tests/build/BundleValidation.test.ts
describe('Build Verification', () => {
    it('should bundle under 2MB (main bundle)', async () => {
        const result = await exec('npx vite build');
        expect(result.exitCode).toBe(0);

        const stats = JSON.parse(fs.readFileSync('dist/stats.json'));
        const mainBundle = stats.assets.find(a => a.name === 'index.js');
        expect(mainBundle.size).toBeLessThan(2 * 1024 * 1024);
    });

    it('should load WebGPU renderer without errors', async () => {
        const page = await browser.newPage();
        await page.goto('http://localhost:4173/');
        await page.waitForTimeout(2000);

        // Check for WebGPU initialization
        const hasRenderer = await page.evaluate(() => {
            return window.__HAS_WEBGPU__ || window.__HAS_WEBGL2__;
        });
        expect(hasRenderer).toBe(true);
    });

    it('should load compressed textures (Draco + KTX2)', async () => {
        const page = await browser.newPage();
        const requests = [];
        page.on('request', req => requests.push(req.url()));

        await page.goto('http://localhost:4173/');
        await page.waitForTimeout(3000);

        const compressed = requests.filter(r =>
            r.endsWith('.glb') || r.endsWith('.ktx2') || r.endsWith('.drc')
        );
        // Should load compressed assets, not raw GLTF
        expect(compressed.length).toBeGreaterThan(0);
    });
});
```
[Test] public void Build_NoMissingReferences()
{
    var guids = AssetDatabase.FindAssets("t:Object");
    int missingCount = 0;
    foreach (var guid in guids)
    {
        var path = AssetDatabase.GUIDToAssetPath(guid);
        var obj = AssetDatabase.LoadAssetAtPath<Object>(path);
        if (obj == null) missingCount++;
    }
    Assert.AreEqual(0, missingCount, "Found missing references");
}

[Test] public void Build_AllScenesLoadable()
{
    var scenes = EditorBuildSettings.scenes;
    foreach (var scene in scenes)
    {
        var result = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene);
        var loadResult = EditorSceneManager.LoadSceneInPlayMode(scene.path);
        Assert.IsTrue(loadResult.Result == null, $"Failed to load: {scene.path}");
    }
}
```

### Category 6 — Integration/Regression Validation

**What it tests:** When systems are combined, no regressions occur.

**Integration test scenarios:**

| Scenario | Systems Involved | Test Focus |
|----------|------------------|-------------|
| Combat + Inventory | Player attacks consume item | Resource tracking |
| Economy + Progression | Earn XP via combat | Correct XP distribution |
| AI + Environment | Enemy pathfinding in level | No stuck states |
| Save + Load | Progression persists | State restoration |
| UI + Gameplay | Damage affects HUD | Real-time sync |

```csharp
// Unity: Integration Tests
[Test] public void Integration_CombatPlusInventory_ConsumesResource()
{
    var player = CreateTestPlayer();
    var initialPotions = player.inventory.GetItemCount("HealthPotion");
    var initialHP = player.currentHP;

    player.TakeDamage(50); // Below threshold for auto-potion
    player.UsePotion(); // Should consume 1 potion
    player.TakeDamage(50); // This should trigger auto-potion

    var newPotions = player.inventory.GetItemCount("HealthPotion");
    Assert.AreEqual(initialPotions - 1, newPotions); // One consumed
}
```

### Category 7 — Platform-Specific Validation

**What it tests:** Game functions correctly on each target platform.

| Platform | Validation Points |
|----------|------------------|
| iOS | Touch input, resolution scaling, battery usage |
| Android | Touch input, memory limits, fragment lifecycle |
| PC | Keyboard/mouse, multiple monitors, different GPUs |
| Console | Controller input, achievement integration |
| WebGL | Browser compatibility, WebGL version, input capture |

---

### Category 7b — Game UI Visual Regression (Midscene Vision)

**What it tests:** Game UI overlays (menus, HUD elements, settings screens) — rendered as DOM/HTML layers.

> **⚠️ Critical Caveat: What Midscene CANNOT Test**
>
> Midscene is **vision-based but NOT scene-aware**. It sees pixels, not game state.
>
> | What | Status | Reason |
> |------|--------|--------|
> | Unity/Unreal 3D game scene | ❌ Cannot test | No DOM access; game state lives in engine memory |
> | Canvas/WebGL pixel rendering | ✅ Visual checks | Can observe visible score/HP/positions from pixels; cannot inspect hidden simulation state |
> | Game 3D objects / physics | ❌ Cannot test | No collision/physics engine access |
> | Godot web export HTML UI | ✅ Can test | Godot HTML5 export renders UI as DOM elements |
> | Roblox web UI overlays | ✅ Can test | Roblox web surfaces HTML-based UI layers |
> | Unity/Unreal web export UI (if DOM-based) | ✅ Can test | Only if the UI layer is HTML/DOM, not engine-rendered |
>
> **Rule of thumb:** Midscene can interact with visible DOM or canvas targets through pixels and assert visual state. Hidden engine state, deterministic rules and performance need their corresponding instrumented/runtime oracles.

#### When to Run

| Phase | Use Case |
|-------|----------|
| Pre-flight | Before approving a UI-heavy build |
| Regression (smoke only) | 3-5 critical UI flows, ≤60s total |
| On-demand | After menu/HUD redesigns |

#### CI Run Strategy

> ⚠️ Midscene is **not a CI regression tool** — it is too slow for that.

| When to run | When to SKIP |
|-------------|--------------|
| ✅ Pre-flight smoke (≤10 actions, <60s) | ❌ Full regression (100+ steps = 10+ minutes) |
| ✅ Visual regression on UI changes | ❌ Every PR push (use Playwright selector-based instead) |
| ✅ Canvas/WebGL visual state checks | ❌ Performance benchmarking (non-deterministic timing) |

**Speed targets:**
- Smoke suite: ≤10 actions → <60s
- Full visual suite: ≤50 actions → <5 min
- Warning threshold: >5 min → split into smaller suites

#### Integration Points

| Tool | Role | Engine Coverage |
|------|------|----------------|
| `@midscene/web` + Playwright | Web-based game UI testing | Godot web export, Roblox web, Unity/Unreal web (DOM layer only) |
| `@midscene/android` | Android game UI testing | Godot Android export, Roblox Android |
| `@midscene/ios` | iOS game UI testing | Godot iOS export, Roblox iOS |

For mobile device testing, see `mobile-tester/SKILL.md` — dual modality (Midscene vision + Appium selectors).

#### Output

Visual replay reports auto-generated at `midscene_run/report/`. Each step shows: screenshot → AI action → result.

#### Example

```typescript
// Godot web export visual test
import { PlaywrightAiFixture } from '@midscene/web/playwright';
import { test as base } from '@playwright/test';

const test = base.extend<PlaywrightAiFixture>(PlaywrightAiFixture());

test('main menu renders correctly', async ({ page, ai, aiAssert }) => {
  await page.goto('http://localhost:8080/'); // Godot HTML5 export URL

  await aiAssert('main menu is displayed with Play, Options, Quit buttons');
  await aiAssert('game logo is visible at top center');

  await ai('click "Play" button');
  await aiAssert('level select screen appears with at least 3 level cards');
});

// Roblox web UI test
test('inventory UI is accessible', async ({ page, ai, aiAssert }) => {
  await page.goto('https://www.roblox.com/games/{placeId}');

  await aiAssert('game has loaded and main HUD is visible');
  await ai('click the inventory button in the top-right corner');
  await aiAssert('inventory panel slides in from the right');
});
```

---

## Game Test Execution Pipeline

### Pipeline Flow

```
┌──────────────────────────────────────────────────────┐
│              GAME TEST PIPELINE                       │
│                                                       │
│  1. Mechanics Validation (per mechanic, engine-       │
│     specific tests)                                    │
│  2. Balance Validation (economy, XP, difficulty)       │
│  3. State Machine Validation (all transitions)          │
│  4. Performance Validation (p95/p99 frame time, 1% lows,│
│     overdraw, GC hitch, PSO/shader stutter, memory)     │
│  5. Build Verification (compile, reference, platform)   │
│  6. Integration Validation (cross-system)               │
│  7. Platform Validation (per target platform)           │
│  7b. Game UI Visual Regression (Midscene DOM vision)    │
│  8. VFX & Shader Safety (validate-shaders.py, pools vs  │
│     active admission cap, play-token cancel, VFX-off    │
│     reward survival, XAG 118 overlap, temporal strip)   │
│  9. Animation & Motion Integrity (sprite-anim-qc.py,    │
│     glTF/atlas import, fixed-tick frame data, 30/60/120 │
│     spring invariance, vision-review --type animation)  │
│                                                         │
│  ↓ All pass → Quality Gate → Merge/Deploy               │
└─────────────────────────────────────────────────────────┘
```

### Category 8: VFX & Shader Safety Gates
- **Static & Native Shader Validation:** Run `python3 scripts/art-direction/validate-shaders.py <shader-dir>` (checks URP/Built-in mixing, `fixed` precision, Godot 4 `TEXTURE_PIXEL_SIZE`, Unreal Z-up axes, fragment loops, and invokes installed `glslangValidator`/`naga` compilers; reports `UNVERIFIED_TOOL_UNAVAILABLE` rather than fake PASS when a compiler binary is absent).
- **Lifecycle & Admission Determinism:** Unit-test `VfxAdmissionController` (or engine equivalent) verifying that active concurrency caps stay independent of pool retention (`ObjectPool.maxSize`), stale play-tokens/scene generations drop late callbacks, background resume emits zero catch-up burst, and disabling/cancelling VFX never alters committed score/damage/rewards.
- **Temporal VFX Readability & XAG 118 Overlap:** Capture ordered `Anticipation | Impact Peak | Peak Overlap | Dissipation | Grayscale Peak` strips (`sprite-anim-qc.py --mode vfx` or `capture-motion-strip.mjs`) and review via `vision-review.sh --type vfx` alongside reduced-motion/no-flash captures.

### Category 9: Animation & Motion Integrity Gates
- **2D Sprite / Flipbook Pixel QC:** Run `python3 scripts/art-direction/sprite-anim-qc.py <sheet-or-dir> --loop --contact-sheet <out.png> --temporal-strip <strip.png>` to verify zero border clipping, bounded foot/pivot drift, smooth loop seams, and clean alpha bleed margins.
- **Asset Import & Rig Verification:** Validate multi-engine sprites, flipbooks, trimmed JSON atlases, and glTF 2.0 animation clips with `scripts/art-direction/game_asset_import.py`.
- **Behavioral Timing & Framerate Invariance:** Unit-test fixed-tick combat frame data (`startup / active / recovery / cancel`, hitstop clock splits, interrupt cancellation) and verify procedural springs/cameras converge identically across `30 / 60 / 120 Hz`.
- **Temporal Animation Review:** Run `vision-review.sh review <strip-or-dir> --type animation`; never certify animation quality from a single static frame.

### Parallel Execution

Game Build mode allows parallel execution of engine-specific skills. Each parallel worker produces:

```
<worktree>/
├── src/                       # Engine-specific implementation
├── tests/
│   └── game/
│       ├── mechanics/         # Mechanic-specific tests
│       ├── balance/          # Balance tests
│       ├── performance/      # Performance tests
│       ├── integration/      # Integration tests
│       └── visual/           # Midscene vision tests (Godot/Roblox web)
├── build/                     # Build artifacts
└── DELIVERY.json             # Worker delivery report
```

After all workers complete:
1. Task Validator runs on each worktree
2. Merge Arbiter combines all builds
3. Integration tests run on merged build
4. Quality Gate evaluates final score

---

## Test Reporting

### Game Test Report Format

After each game test run, produce a report at `.forgewright/game-tests/report-{timestamp}.json`:

```json
{
  "session_id": "session-20260407-1424",
  "engine": "unity",
  "game_tests": {
    "mechanics": {
      "total": 50,
      "passed": 48,
      "failed": 2,
      "coverage": 95
    },
    "balance": {
      "total": 20,
      "passed": 20,
      "failed": 0,
      "coverage": 100
    },
    "performance": {
      "fps": { "avg": 61.2, "min": 54, "target": 60 },
      "memory_mb": { "peak": 1850, "limit": 2000 },
      "load_time_s": { "actual": 4.2, "target": 5 }
    },
    "build": {
      "status": "success",
      "platforms": ["pc", "mac"],
      "warnings": 3
    }
  },
  "quality_score": 92,
  "grade": "A",
  "blockers": [
    {
      "category": "mechanics",
      "test": "Combat_CriticalHit_10PercentChance",
      "message": "Crit rate is 15%, expected 10% ± 2%",
      "severity": "high"
    }
  ]
}
```

---

## Integration with Existing Protocols

### Plan Quality Loop

Before implementing any game mechanic, run Plan Quality Loop with game-specific criteria:

| Criterion | Game-Specific Focus |
|-----------|---------------------|
| Completeness | All GDD mechanics covered? Edge cases? |
| Specificity | Exact timing values, state transitions defined? |
| Feasibility | Engine supports required features? |
| Risk awareness | Platform performance? Edge cases? |
| Scope control | Mechanic scope matches GDD? |
| Dependency ordering | Core framework → mechanics → integration? |
| Testability | How to verify each mechanic? Automated tests defined? |
| Impact assessment | How does mechanic affect other systems? |

### Graceful Failure for Games

When game tests fail:

```
1. PRESERVE — Record every failure with its seed, inputs and build identity
2. ISOLATE — Investigate with the same test and unchanged acceptance criteria
3. STOP — If the same step fails twice, follow the SOLVE Stuck rule
4. REPORT — A passing retry does not erase a failure or prove flaky acceptance
5. ROLLBACK — Restore a known-good state only within the authorized owned scope
```

### Self-Healing for Games

Common game build errors and auto-fix strategies:

| Error | Auto-Fix Strategy |
|-------|------------------|
| Missing reference | Diagnose and bind the intended asset; undeclared defaults do not satisfy acceptance |
| Null reference on SO | Diagnose missing binding; temporary placeholder stays explicitly non-production |
| Shader not found | Use an approved equivalent fallback or report degraded rendering; verify essential cues |
| Build failure (PC) | Clear cache, rebuild |
| Performance regression | Measure on target; propose scoped quality changes preserving approved intent and essential cues |
| **Phaser 3/4 — Additional** | |
| `this.add.existing` on destroyed object | Wrap in `if (!obj.destroyed)` before add |
| Texture not found | Approved procedural fallback may keep runtime available; required missing texture still blocks its acceptance |
| Audio file 404 | Record missing cue; optional approved fallback may continue, required audio remains a failure |
| Canvas resize mismatch | Re-scale game canvas via `this.scale.resize()` |
| **Three.js — Additional** | |
| `webglcontextlost` event | Save state, wait for `webglcontextrestored`, re-upload textures |
| Suspected GPU resource leak | Compare `renderer.info.memory` allocation counts across the same lifecycle. Counts are not GPU bytes or proof of a leak. |
| WebGPU not available | Auto-fallback to `WebGLRenderer` — no game logic change |
| Geometry not disposed | Check ownership. Dispose owned resources once after their final user releases them. Preserve borrowed resources until their owner releases them. |

---

## Brownfield Safety for Games

When modifying existing games:

```
1. BASELINE — Capture current gameplay test results before changes
2. REGRESSION CHECK — All previously-passing gameplay tests must still pass
3. SCOPE BOUNDARY — New mechanics in new folders, don't modify existing
4. PERFORMANCE BASELINE — Apply approved target budgets and preregistered regression tolerances; preserve existing protected reference tolerances
5. SAVE COMPATIBILITY — If save format changes, migration must be tested

For Phaser 3 web games:
  1. BASELINE — Capture FPS, memory, particle count, pool sizes
  2. REGRESSION CHECK — Run Playwright smoke test on every commit
  3. SCOPE BOUNDARY — New scenes/classes in new files, existing scenes untouched
  4. PERFORMANCE BASELINE — Measure the approved frame-time/memory budgets on the named target and workload
  5. SAVE COMPATIBILITY — LocalStorage format versioning, migration on load

For Three.js web games:
  1. BASELINE — Capture draw calls, triangles and resource counts from renderer.info
  2. REGRESSION CHECK — Run Playwright smoke test on every commit
  3. SCOPE BOUNDARY — New ECS systems in new files, existing systems untouched
  4. PERFORMANCE BASELINE — Measure the approved frame-time/FPS and draw-call budgets on named target hardware
  5. SAVE COMPATIBILITY — LocalStorage format versioning, migration on load
```

---

## Game Test Quality Requirements

Select checks from changed behavior, credible failure and declared architecture. No blanket coverage percentage proves game quality; do not add tautological tests to meet a quota. Reuse existing oracles before adding a focused regression. Never skip/comment a failure, weaken assertions or change acceptance merely to obtain green output.

| Applicable boundary | Required evidence |
|---|---|
| Core rules and state transitions | Inputs, expected player-visible outcome, failure/recovery and unchanged protected reference rules |
| UI/input/feedback | Reachable component states, keyboard/touch/focus and current rendered screenshots; missing required cues remain findings |
| Phaser 4 (legacy Phaser 3 when pinned) | Actual package/version build, scene/physics/input behavior, required sprite import/animation and restart cleanup |
| Three.js | Actual chosen renderer/camera/input, GLB asset/animation integration, ownership-aware disposal and target-derived budgets |
| Architecture/capability | ECS, pooling, WebGPU fallback and cross-system checks only when the project uses/requires them; no forced architecture |
| Performance/release | Named hardware/browser and declared targets, reproducible build identity and representative current public-input playtest |

Missing required runtime or physical-device evidence stays UNVERIFIED. Desktop touch emulation and DOM tests do not certify mobile performance or human game feel.

### Game-feel hypotheses and verdicts

For changed feel behavior, consume the existing GDD's
[action card and conditional checklist](../../game-designer/references/game-feel.md).
Select only relevant rows. Freeze reference/oracle, build/input/device and
acceptance before comparing baseline, one causal variant and applicable
ablations. Exercise invalid/repeated input, recovery, retry/pause and combined
mute/motion modes where relevant. A busy variant hiding a telegraph must fail;
a restrained variant can satisfy the brief.

Technical tests establish input/state/timing/event/cleanup contracts. Current
rendered public-input runs establish observed presentation; named physical
targets establish measured workload behavior. Human task observation is needed
for comfort, failure understanding, mastery and repeated-use fatigue. Record
order/learning/novelty confounds and sample limits; small formative tests do not
establish population-wide enjoyment, retention or revenue. Keep/change/kill
must cite the corresponding evidence; missing evidence remains UNVERIFIED and
the existing studio gate determines readiness. No universal timing, effect
count, new joy score or replay-based model uplift claim.

---

## Tools Reference

| Engine | Test Framework | CI Integration |
|--------|----------------|----------------|
| Unity | Unity Test Framework (UTF) | Unity Cloud Build / Custom CI |
| Unreal | Unreal Automation System | Unreal Build Graph / UAT |
| Godot | GDScript tests | GitHub Actions custom runner |
| Roblox | Roblox Test Runner | Roblox Studio CLI |
| **Phaser 4 / pinned legacy 3** | **Vitest/Jest (unit) + Playwright (E2E)** | **GitHub Actions: `npm test && npx playwright test`** |
| **Three.js** | **Vitest (unit/ECS systems) + Playwright (E2E)** | **GitHub Actions: `npm test && npx playwright test`** |

---

> **Derived from:** QA Engineer Skill, Quality Gate Protocol, Task Validator Protocol, Plan Quality Loop Protocol, Self-Healing Execution Protocol.

## Maintained Three.js fixture

The executable reference is [threejs-lifecycle](../../../tests/game/fixtures/threejs-lifecycle/README.md). It locks damage arithmetic, bounded typed pooling, fixed-step state transitions and public input playtests. Engine-specific snippets above still require their project systems and test imports. They are templates, not standalone passing test evidence.
