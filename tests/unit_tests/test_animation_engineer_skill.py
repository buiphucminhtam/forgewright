"""Routing, link integrity, and executable TypeScript recipe verification for animation-engineer & game-asset-vfx."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from scripts.runtime.skill_routing import route_skills


ROOT = Path(__file__).resolve().parents[2]
ANIM_SKILL = ROOT / "skills" / "animation-engineer"
VFX_SKILL = ROOT / "skills" / "game-asset-vfx"
EVALS = json.loads((ANIM_SKILL / "evals" / "routing.json").read_text(encoding="utf-8"))


def _names(result: dict) -> list[str]:
    assert result["status"] == "ok", result
    return [skill["name"] for skill in result["skills"]]


@pytest.mark.parametrize("case", EVALS["positive"], ids=lambda c: c["id"])
def test_animation_engineer_routes_positive_en_vi_prompts(case: dict) -> None:
    result = route_skills(prompt=case["prompt"], mode="game-build", project_root=ROOT)
    assert "animation-engineer" in _names(result)
    if case.get("auto_game_mode"):
        auto = route_skills(prompt=case["prompt"], project_root=ROOT)
        assert auto["mode"] == "game-build"
        assert "animation-engineer" in _names(auto)


@pytest.mark.parametrize("case", EVALS["negative"], ids=lambda c: c["id"])
def test_web_ui_and_video_prompts_do_not_load_game_animation_engineer(
    case: dict,
) -> None:
    result = route_skills(prompt=case["prompt"], project_root=ROOT)
    assert "animation-engineer" not in _names(result)


@pytest.mark.parametrize(
    "prompt,expected_engine,expected_companion,excluded_engines",
    [
        (
            "Build a Unity URP combat VFX shader and blend tree animation",
            "unity-engineer",
            "unity-shader-artist",
            ("unreal-engineer", "godot-engineer", "roblox-engineer"),
        ),
        (
            "Build an Unreal Engine 5 Niagara impact VFX and AnimMontage",
            "unreal-engineer",
            "unreal-technical-artist",
            ("unity-engineer", "godot-engineer", "roblox-engineer"),
        ),
        (
            "Build a Godot 4 GPUParticles slash VFX and AnimationTree",
            "godot-engineer",
            None,
            ("unity-engineer", "unreal-engineer", "roblox-engineer"),
        ),
        (
            "Build a Roblox sword trail VFX and Animator combat loop",
            "roblox-engineer",
            None,
            ("unity-engineer", "unreal-engineer", "godot-engineer"),
        ),
        (
            "Build a PixiJS 2D sprite sheet attack animation and shockwave filter",
            "game-engineer",
            None,
            ("unity-engineer", "unreal-engineer", "godot-engineer", "roblox-engineer"),
        ),
    ],
)
def test_native_and_pixijs_engine_aware_routing_loads_right_companions(
    prompt: str,
    expected_engine: str,
    expected_companion: str | None,
    excluded_engines: tuple[str, ...],
) -> None:
    result = route_skills(prompt=prompt, project_root=ROOT)
    assert result["mode"] == "game-build"
    loaded = _names(result)
    assert expected_engine in loaded
    if expected_companion:
        assert expected_companion in loaded
    for other in excluded_engines:
        assert other not in loaded


def test_animation_engineer_links_and_lite_budget() -> None:
    lite_bytes = (ANIM_SKILL / "LITE.md").stat().st_size
    assert lite_bytes <= 4800, f"animation-engineer/LITE.md too large: {lite_bytes}B"
    for md in ANIM_SKILL.rglob("*.md"):
        for link in re.findall(r"\]\(([^)]+)\)", md.read_text(encoding="utf-8")):
            if "://" not in link and not link.startswith("#"):
                target = md.parent / link.split("#")[0]
                assert target.is_file(), f"Broken link {link} in {md}"


def test_engine_inference_handles_bare_pixi_and_guards_english_collocations(
    tmp_path: Path,
) -> None:
    from scripts.runtime.skill_routing import infer_game_engine

    assert infer_game_engine("Build a Pixi 2D game", tmp_path) == "pixijs"
    assert infer_game_engine("Build a 2D game with visual unity", tmp_path) == "phaser4"
    assert (
        infer_game_engine("Build a Three.js 3D game with unreal visuals", tmp_path)
        == "threejs"
    )
    (tmp_path / "package.json").write_text(
        json.dumps({"dependencies": {"phaser": "^4.2.1", "pixi.js": "^8.0.0"}}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="hybrid"):
        infer_game_engine("Build a 2D browser game", tmp_path)


def test_procedural_animation_and_vfx_admission_ts_recipes_compile_and_pass(
    tmp_path: Path,
) -> None:
    tsc = ROOT / "node_modules" / "typescript" / "bin" / "tsc"
    if not tsc.is_file():
        pytest.skip("local TypeScript compiler unavailable")

    proc_md = (
        ANIM_SKILL / "references" / "procedural-and-combat-feel.md"
    ).read_text(encoding="utf-8")
    vfx_md = (
        VFX_SKILL / "references" / "vfx-craft-and-antislop.md"
    ).read_text(encoding="utf-8")

    anim_blocks = re.findall(r"```typescript\n([\s\S]*?)```", proc_md)
    vfx_blocks = re.findall(r"```typescript\n([\s\S]*?)```", vfx_md)
    assert len(anim_blocks) == 4
    assert len(vfx_blocks) == 1

    (tmp_path / "package.json").write_text('{"type":"module"}\n', encoding="utf-8")
    (tmp_path / "anim.ts").write_text("\n\n".join(anim_blocks), encoding="utf-8")
    (tmp_path / "vfx.ts").write_text(vfx_blocks[0], encoding="utf-8")
    (tmp_path / "runner.ts").write_text(
        """
import assert from 'node:assert/strict';
import {
  SecondOrderDynamics,
  solveTwoBoneIK2D,
  VerletChain,
  FrameDataActionMachine,
} from './anim.js';
import { VfxAdmissionController } from './vfx.js';

// 1. SecondOrderDynamics framerate invariance (30 / 60 / 120 Hz) + anticipation
function simulateSpring(hz: number, f: number, z: number, r: number): number[] {
  const s = new SecondOrderDynamics(f, z, r, 0);
  const dt = 1 / hz;
  const totalSteps = Math.round(0.4 * hz);
  const trace: number[] = [];
  for (let i = 0; i < totalSteps; i++) {
    trace.push(s.update(dt, 1.0, 0));
  }
  return trace;
}
const s30 = simulateSpring(30, 3.0, 0.5, 0.0);
const s60 = simulateSpring(60, 3.0, 0.5, 0.0);
const s120 = simulateSpring(120, 3.0, 0.5, 0.0);
assert.ok(Math.abs(s30.at(-1)! - s60.at(-1)!) < 0.03);
assert.ok(Math.abs(s60.at(-1)! - s120.at(-1)!) < 0.015);
assert.ok(Math.max(...s60) > 1.05, 'underdamped spring should overshoot');

const anticipate = new SecondOrderDynamics(3.0, 0.6, -2.0, 0);
anticipate.update(1 / 60, 1.0, 20.0);
assert.ok(anticipate.velocity < 0, 'negative r should create negative anticipation velocity');
assert.ok(anticipate.update(1 / 60, 1.0, 0) < 0, 'negative r should dip negative before rising');

// 2. Analytical 2-Bone IK accuracy & safe clamping
const ik = solveTwoBoneIK2D({ x: 0, y: 0 }, { x: 3, y: 4 }, 4, 3, 1);
assert.equal(ik.clamped, false);
assert.ok(Math.hypot(ik.effector.x - 3, ik.effector.y - 4) < 1e-4);
assert.ok(Math.abs(Math.hypot(ik.joint.x, ik.joint.y) - 4) < 1e-4);
assert.ok(Math.abs(Math.hypot(ik.effector.x - ik.joint.x, ik.effector.y - ik.joint.y) - 3) < 1e-4);
const clamped = solveTwoBoneIK2D({ x: 0, y: 0 }, { x: 100, y: 0 }, 3, 3, 1);
assert.equal(clamped.clamped, true);
assert.ok(Number.isFinite(clamped.joint.x) && Number.isFinite(clamped.effector.x));

// 3. VerletChain length stability & reset
const cape = new VerletChain(5, 10, { x: 0, y: 0 });
for (let i = 0; i < 15; i++) cape.step(1 / 60, { x: i * 2, y: 0 });
for (let i = 0; i < cape.nodes.length - 1; i++) {
  const seg = Math.hypot(
    cape.nodes[i + 1].x - cape.nodes[i].x,
    cape.nodes[i + 1].y - cape.nodes[i].y,
  );
  assert.ok(Math.abs(seg - 10) < 0.5, `Verlet segment drifted: ${seg}`);
}
cape.reset({ x: 500, y: 500 });
assert.equal(cape.nodes[0].x, 500);
assert.equal(cape.nodes[4].y, 540);

// 4. FrameDataActionMachine: fixed-tick phases, hitstop, on_hit cancel, interrupt token
const fsm = new FrameDataActionMachine([
  {
    actionId: 'slash',
    startupFrames: 2,
    activeFrames: 2,
    recoveryFrames: 3,
    cancelWindows: [{ targetAction: 'dash', startFrame: 3, endFrame: 6, condition: 'on_hit' }],
    markers: [{ markerId: 'vfx_slash', frame: 2, channel: 'vfx' }],
  },
  {
    actionId: 'dash',
    startupFrames: 1,
    activeFrames: 1,
    recoveryFrames: 1,
    cancelWindows: [],
    markers: [],
  },
]);
assert.equal(fsm.requestAction('slash'), true);
const t0 = fsm.stepFixedTick();
assert.equal(t0.phase, 'startup');
assert.equal(t0.hitboxActive, false);
const t1 = fsm.stepFixedTick();
assert.equal(t1.phase, 'startup');
const t2 = fsm.stepFixedTick();
assert.equal(t2.phase, 'active');
assert.equal(t2.hitboxActive, true);
assert.equal(t2.emittedMarkers[0]?.markerId, 'vfx_slash');
fsm.commitAuthoritativeHit(2);
// Requesting cancel mid-hitstop must buffer, never cancel while still frozen!
assert.equal(fsm.requestAction('dash'), false, 'must not cancel mid-hitstop');
const frozen = fsm.stepFixedTick();
assert.equal(frozen.hitstopFrozen, true);
assert.equal(frozen.hitboxActive, false);
assert.equal(frozen.actionId, 'slash', 'action must remain frozen during hitstop');
fsm.stepFixedTick(); // second hitstop tick
const postHitstop = fsm.stepFixedTick();
assert.equal(postHitstop.actionId, 'dash', 'buffered on_hit cancel should fire right after hitstop');
const prevToken = fsm.activePlayToken;
fsm.interrupt();
assert.notEqual(fsm.activePlayToken, prevToken);

// 5. VfxAdmissionController: active cap, priority eviction, stale play-token invalidation
const vfx = new VfxAdmissionController(2);
const amb1 = vfx.tryAdmit('dust', 'ambient')!;
const amb2 = vfx.tryAdmit('leaf', 'ambient')!;
assert.equal(vfx.tryAdmit('spark', 'ambient'), null);
const ess = vfx.tryAdmit('boss_telegraph', 'essential')!;
assert.ok(ess !== null);
assert.equal(vfx.isHandleValid(amb1), false, 'ambient should be evicted for essential');
assert.equal(vfx.isHandleValid(amb2), true);
assert.equal(vfx.isHandleValid(ess), true);
vfx.advanceSceneGeneration();
assert.equal(vfx.isHandleValid(ess), false);
assert.equal(vfx.activeCount, 0);
console.log('ALL_PROCEDURAL_AND_VFX_CHECKS_PASS');
""",
        encoding="utf-8",
    )

    compile_proc = subprocess.run(
        [
            "node",
            str(tsc),
            "--strict",
            "--target",
            "ES2022",
            "--module",
            "NodeNext",
            "--moduleResolution",
            "NodeNext",
            "--skipLibCheck",
            "--outDir",
            str(tmp_path / "dist"),
            str(tmp_path / "anim.ts"),
            str(tmp_path / "vfx.ts"),
            str(tmp_path / "runner.ts"),
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert compile_proc.returncode == 0, compile_proc.stdout + compile_proc.stderr

    run_proc = subprocess.run(
        ["node", str(tmp_path / "dist" / "runner.js")],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert run_proc.returncode == 0, run_proc.stdout + run_proc.stderr
    assert "ALL_PROCEDURAL_AND_VFX_CHECKS_PASS" in run_proc.stdout
