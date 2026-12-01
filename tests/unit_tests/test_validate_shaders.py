"""Deterministic tests for scripts/art-direction/validate-shaders.py."""

from __future__ import annotations

import importlib.util
import time
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "validate_shaders", ROOT / "scripts" / "art-direction" / "validate-shaders.py"
)
assert SPEC and SPEC.loader
validator = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(validator)


def test_catches_broken_urp_speedlines_and_legacy_fixed(tmp_path: Path) -> None:
    bad = tmp_path / "BadSpeedLines.shader"
    bad.write_text(
        'Shader "Hidden/Bad" {\n'
        "  SubShader {\n"
        '    Tags { "RenderPipeline"="UniversalPipeline" }\n'
        "    Pass {\n"
        "      CGPROGRAM\n"
        "      #pragma vertex vert\n"
        "      #pragma fragment frag\n"
        '      #include "UnityCG.cginc"\n'
        "      fixed4 frag() : SV_Target {\n"
        "        for (float a = 0; a < 6.28; a += 6.28 / _LineCount) {}\n"
        "        return fixed4(1,1,1,1);\n"
        "      }\n"
        "      ENDCG\n"
        "    }\n"
        "  }\n"
        "}\n",
        encoding="utf-8",
    )
    report = validator.validate_paths([bad], run_compilers=False)
    codes = {f["code"] for f in report["findings"]}
    assert report["status"] == "FAIL"
    assert "URP_MIXED_CGPROGRAM" in codes
    assert "URP_LEGACY_FIXED_PRECISION" in codes
    assert "MISSING_VERTEX_ENTRY" in codes
    assert "FRAGMENT_HEAVY_LOOP" in codes


def test_catches_godot_texture_size_unreal_yup_and_unused_dissolve_edge(
    tmp_path: Path,
) -> None:
    bad_gd = tmp_path / "outline.gdshader"
    bad_gd.write_text(
        "shader_type canvas_item;\n"
        "void fragment() {\n"
        "  vec2 t = 1.0 / vec2(texture_size(TEXTURE));\n"
        "  COLOR = vec4(t, 0.0, 1.0);\n"
        "}\n",
        encoding="utf-8",
    )
    bad_ue = tmp_path / "Wind.ush"
    bad_ue.write_text(
        "float3 Wind(float3 worldpos) { return float3(sin(worldpos.xz), 0.0); }\n",
        encoding="utf-8",
    )
    bad_dissolve = tmp_path / "Dissolve.hlsl"
    bad_dissolve.write_text(
        "float3 Dissolve(float noise, float _DissolveAmount, float _EdgeWidth) {\n"
        "  float edge = smoothstep(_DissolveAmount, _DissolveAmount + _EdgeWidth, noise);\n"
        "  return float3(1.0, 1.0, 1.0);\n"
        "}\n",
        encoding="utf-8",
    )

    report = validator.validate_paths([tmp_path], run_compilers=False)
    codes = {f["code"] for f in report["findings"]}
    assert report["status"] == "FAIL"
    assert "GODOT4_INVALID_TEXTURE_SIZE" in codes
    assert "UNREAL_Y_UP_COORDINATE_BUG" in codes
    assert "UNUSED_DISSOLVE_EDGE_BAND" in codes


def test_repaired_cross_engine_shaders_pass_static_lint(tmp_path: Path) -> None:
    good_gd = tmp_path / "outline_ok.gdshader"
    good_gd.write_text(
        "shader_type canvas_item;\n"
        "void fragment() {\n"
        "  vec2 t = TEXTURE_PIXEL_SIZE;\n"
        "  COLOR = texture(TEXTURE, UV + t);\n"
        "}\n",
        encoding="utf-8",
    )
    good_ue = tmp_path / "Wind_ok.ush"
    good_ue.write_text(
        "float3 Wind(float3 InWorldPos, float2 DirXY) {\n"
        "  float wave = sin(dot(InWorldPos.xy, DirXY) * 0.01);\n"
        "  return float3(DirXY.x * wave, DirXY.y * wave, 0.0);\n"
        "}\n",
        encoding="utf-8",
    )
    good_urp = tmp_path / "SpeedLines_ok.shader"
    good_urp.write_text(
        'Shader "Hidden/Custom/URPSpeedLines" {\n'
        "  SubShader {\n"
        '    Tags { "RenderPipeline"="UniversalPipeline" }\n'
        "    Pass {\n"
        "      HLSLPROGRAM\n"
        "      #pragma vertex Vert\n"
        "      #pragma fragment Frag\n"
        '      #include "Packages/com.unity.render-pipelines.core/Runtime/Utilities/Blit.hlsl"\n'
        "      half4 Frag(Varyings input) : SV_Target { return half4(1,1,1,1); }\n"
        "      ENDHLSL\n"
        "    }\n"
        "  }\n"
        "}\n",
        encoding="utf-8",
    )
    report = validator.validate_paths([tmp_path], run_compilers=False)
    assert report["status"] == "PASS", report
    assert report["findings"] == []
    assert report["files_checked"] == 3


def test_fails_closed_on_missing_or_empty_and_checks_multipass_and_comments(
    tmp_path: Path,
) -> None:
    # Missing path must ERROR (exit 2), never silent PASS
    missing = validator.validate_paths(
        [tmp_path / "does-not-exist"], run_compilers=False
    )
    assert missing["status"] == "ERROR"
    assert validator.main(["--static-only", str(tmp_path / "does-not-exist")]) == 2

    # Empty dir must ERROR (exit 2)
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    assert validator.main(["--static-only", str(empty_dir)]) == 2

    # Comment mentioning UniversalPipeline must not false-positive Built-in CGPROGRAM
    builtin = tmp_path / "LegacyBuiltin.shader"
    builtin.write_text(
        "// Built-in only; not for UniversalPipeline\n"
        'Shader "Legacy/Ok" { SubShader { Pass { CGPROGRAM\n'
        "#pragma vertex vert\n#pragma fragment frag\n"
        "void vert() {}\nvoid frag() {}\nENDCG } } }\n",
        encoding="utf-8",
    )
    rep_builtin = validator.validate_paths([builtin], run_compilers=False)
    assert rep_builtin["status"] == "PASS", rep_builtin

    # Second pass missing vertex entry must be caught
    multipass = tmp_path / "MultiPass.shader"
    multipass.write_text(
        'Shader "Custom/Multi" { SubShader { '
        "Pass { HLSLPROGRAM #pragma vertex v1\nvoid v1() {} ENDHLSL } "
        "Pass { HLSLPROGRAM #pragma vertex missing_v2\n ENDHLSL } "
        "} }\n",
        encoding="utf-8",
    )
    rep_multi = validator.validate_paths([multipass], run_compilers=False)
    assert rep_multi["status"] == "FAIL"
    assert any(f["code"] == "MISSING_VERTEX_ENTRY" for f in rep_multi["findings"])


def test_standalone_glsl_and_wgsl_validation_and_line_numbers(tmp_path: Path) -> None:
    good_glsl = tmp_path / "clean.glsl"
    good_glsl.write_text(
        "#version 300 es\n"
        "precision highp float;\n"
        "in vec2 vUv;\n"
        "out vec4 fragColor;\n"
        "uniform sampler2D uTex;\n"
        "void main() {\n"
        "  fragColor = texture(uTex, vUv);\n"
        "}\n",
        encoding="utf-8",
    )
    good_wgsl = tmp_path / "clean.wgsl"
    good_wgsl.write_text(
        "@fragment\n"
        "fn fs_main(@location(0) uv: vec2<f32>) -> @location(0) vec4<f32> {\n"
        "  return vec4<f32>(uv, 0.0, 1.0);\n"
        "}\n",
        encoding="utf-8",
    )
    rep_ok = validator.validate_paths([good_glsl, good_wgsl], run_compilers=False)
    assert rep_ok["status"] == "PASS", rep_ok
    assert rep_ok["findings"] == []
    assert rep_ok["files_checked"] == 2

    bad_glsl = tmp_path / "legacy_es3.frag"
    bad_glsl.write_text(
        "#version 300 es\n"
        "precision highp float;\n"
        "varying vec2 vUv;\n"
        "void main() {\n"
        "  for (int i = 0; i < 64; i++) {}\n"
        "  gl_FragColor = vec4(vUv, 0.0, 1.0);\n"
        "}\n",
        encoding="utf-8",
    )
    rep_bad = validator.validate_paths([bad_glsl], run_compilers=False)
    assert rep_bad["status"] == "FAIL"
    by_code = {f["code"]: f for f in rep_bad["findings"]}
    assert by_code["GLSL300_LEGACY_SYNTAX"]["line"] == 3
    assert by_code["FRAGMENT_HEAVY_LOOP"]["line"] == 5


def test_inline_glsl_tagged_comment_assignment_and_replace_with_exact_lines(
    tmp_path: Path,
) -> None:
    tagged_ts = tmp_path / "dissolve.glsl.ts"
    tagged_ts.write_text(
        "const glsl = (s: TemplateStringsArray) => s[0];\n"
        "export const frag = glsl`\n"
        "  uniform float uCutoff;\n"
        "  void main() {\n"
        "    float edge = smoothstep(uCutoff, uCutoff + 0.1, 0.5);\n"
        "    gl_FragColor = vec4(1.0);\n"
        "  }\n"
        "`;\n",
        encoding="utf-8",
    )
    comment_js = tmp_path / "ripple.glsl.js"
    comment_js.write_text(
        "const NOISE = 'float n() { return 0.5; }';\n"
        "export const mat = {\n"
        "  fragmentShader: /* glsl */ `\n"
        "    ${\n"
        "      NOISE\n"
        "    }\n"
        "    void main() {\n"
        "      for (int i = 0; i < 48; i++) {}\n"
        "      gl_FragColor = vec4(1.0);\n"
        "    }\n"
        "  `,\n"
        "};\n",
        encoding="utf-8",
    )
    replace_ts = tmp_path / "patch.ts"
    replace_ts.write_text(
        "export function patch(mat: any) {\n"
        "  mat.customProgramCacheKey = () => 'patch-v1';\n"
        "  mat.onBeforeCompile = (shader: any) => {\n"
        "    shader.fragmentShader = shader.fragmentShader\n"
        "      .replace(\n"
        "        '#include <common>',\n"
        "        `#include <common>\n"
        "         uniform float uAmt;`,\n"
        "      )\n"
        "      .replace(\n"
        "        '#include <dithering_fragment>',\n"
        "        `float edge = smoothstep(0.1, 0.2, uAmt);\n"
        "         for (int k = 0; k < 64; k++) {}\n"
        "         #include <dithering_fragment>`,\n"
        "      );\n"
        "  };\n"
        "}\n",
        encoding="utf-8",
    )

    report = validator.validate_paths([tmp_path], run_compilers=False)
    assert report["status"] == "FAIL"
    assert report["files_checked"] == 3
    findings = {
        (Path(f["file"]).name, f["code"], f["line"]) for f in report["findings"]
    }
    assert ("dissolve.glsl.ts", "UNUSED_DISSOLVE_EDGE_BAND", 5) in findings
    assert ("ripple.glsl.js", "FRAGMENT_HEAVY_LOOP", 8) in findings
    assert ("patch.ts", "UNUSED_DISSOLVE_EDGE_BAND", 12) in findings
    assert ("patch.ts", "FRAGMENT_HEAVY_LOOP", 13) in findings
    assert not any(
        f["code"] == "THREEJS_MISSING_PROGRAM_CACHE_KEY" for f in report["findings"]
    )


def test_inline_glsl_valid_threejs_shader_material_and_vertex_assignment_pass(
    tmp_path: Path,
) -> None:
    shader_js = tmp_path / "water.glsl.mjs"
    shader_js.write_text(
        "export const vertexShader = `\n"
        "  attribute vec3 instanceTint;\n"
        "  varying vec2 vUv;\n"
        "  void main() {\n"
        "    vUv = uv;\n"
        "    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);\n"
        "  }\n"
        "`;\n"
        "export const fragmentShader = /* glsl */ `\n"
        "  varying vec2 vUv;\n"
        "  void main() {\n"
        "    float edge = smoothstep(0.2, 0.4, vUv.x);\n"
        "    gl_FragColor = vec4(vec3(edge), 1.0);\n"
        "  }\n"
        "`;\n",
        encoding="utf-8",
    )
    report = validator.validate_paths([shader_js], run_compilers=True)
    assert report["status"] == "PASS", report
    assert report["findings"] == []
    assert report["files_checked"] == 1
    assert report["compiler_checks"][0]["status"] == "UNVERIFIED_NO_STANDALONE_COMPILER"
    assert report["compiler_checks"][0]["tool"] is None


def test_on_before_compile_catches_missing_cache_key_and_passes_when_present(
    tmp_path: Path,
) -> None:
    missing_key = tmp_path / "missing_cache_key.ts"
    missing_key.write_text(
        "export function applyTint(material: any) {\n"
        "  const prev = material.onBeforeCompile;\n"
        "  material.onBeforeCompile = (shader: any, renderer: any) => {\n"
        "    if (typeof prev === 'function') prev(shader, renderer);\n"
        "    shader.fragmentShader = shader.fragmentShader.replace(\n"
        "      '#include <dithering_fragment>',\n"
        "      `gl_FragColor.rgb *= 0.9;\n"
        "       #include <dithering_fragment>`,\n"
        "    );\n"
        "  };\n"
        "}\n",
        encoding="utf-8",
    )
    rep_bad = validator.validate_paths([missing_key], run_compilers=False)
    assert rep_bad["status"] == "FAIL"
    assert len(rep_bad["findings"]) == 1
    assert rep_bad["findings"][0]["code"] == "THREEJS_MISSING_PROGRAM_CACHE_KEY"
    assert rep_bad["findings"][0]["line"] == 3
    assert validator.main(["--static-only", str(missing_key)]) == 1

    with_key_after = tmp_path / "with_cache_key.glsl.js"
    with_key_after.write_text(
        "export function applyTint(material, tier = 1) {\n"
        "  const prev = material.onBeforeCompile;\n"
        "  material.onBeforeCompile = (shader, renderer) => {\n"
        "    if (typeof prev === 'function') prev(shader, renderer);\n"
        "    shader.fragmentShader = shader.fragmentShader.replace(\n"
        "      '#include <dithering_fragment>',\n"
        "      `gl_FragColor.rgb *= 0.9;\n"
        "       #include <dithering_fragment>`,\n"
        "    );\n"
        "  };\n"
        "  material.customProgramCacheKey = () => `tint-t${tier}`;\n"
        "}\n",
        encoding="utf-8",
    )
    rep_ok = validator.validate_paths([with_key_after], run_compilers=False)
    assert rep_ok["status"] == "PASS", rep_ok
    assert rep_ok["findings"] == []
    assert validator.main(["--static-only", str(with_key_after)]) == 0


def test_on_before_compile_scope_isolation_class_methods_and_late_assignment(
    tmp_path: Path,
) -> None:
    scoped = tmp_path / "scoped_hooks.ts"
    scoped.write_text(
        "export function goodHook(mat: any) {\n"
        "  mat.customProgramCacheKey = () => 'good-v1';\n"
        "  mat.onBeforeCompile = (shader: any) => {};\n"
        "}\n"
        "\n"
        "export function badHook(mat: any) {\n"
        "  const existing = mat.customProgramCacheKey();\n"
        "  mat.onBeforeCompile = (shader: any) => {\n"
        "    mat.customProgramCacheKey = () => 'too-late';\n"
        "  };\n"
        "  return existing;\n"
        "}\n"
        "\n"
        "export function twoMaterials(matA: any, matB: any) {\n"
        "  matA.customProgramCacheKey = () => 'mat-a';\n"
        "  matA.onBeforeCompile = (shader: any) => {};\n"
        "  matB.onBeforeCompile = (shader: any) => {};\n"
        "}\n"
        "\n"
        "export class GoodCustomMat {\n"
        "  customProgramCacheKey(): string {\n"
        "    return 'custom-mat-v1';\n"
        "  }\n"
        "  onBeforeCompile(shader: any): void {\n"
        "    shader.uniforms.uA = { value: 1 };\n"
        "  }\n"
        "}\n"
        "\n"
        "export class BadCustomMat {\n"
        "  onBeforeCompile(shader: any): void {\n"
        "    shader.uniforms.uB = { value: 1 };\n"
        "  }\n"
        "}\n",
        encoding="utf-8",
    )
    report = validator.validate_paths([scoped], run_compilers=False)
    assert report["status"] == "FAIL"
    flagged_lines = [
        f["line"]
        for f in report["findings"]
        if f["code"] == "THREEJS_MISSING_PROGRAM_CACHE_KEY"
    ]
    assert flagged_lines == [8, 17, 30], report["findings"]


def test_zero_false_positives_on_ordinary_non_shader_js_ts_files(
    tmp_path: Path,
) -> None:
    ordinary_dir = tmp_path / "app"
    ordinary_dir.mkdir()
    ordinary_js = ordinary_dir / "utils.js"
    ordinary_js.write_text(
        "// Docs note: Three.js uses `onBeforeCompile` and `fragmentShader`.\n"
        "export function computeTotals(items) {\n"
        "  let sum = 0;\n"
        "  for (let i = 0; i < 500; i++) { sum += i; }\n"
        "  const hasBacktick = /`/.test('hello');\n"
        "  const greeting = `total=${sum} (${hasBacktick})`;\n"
        "  return greeting.replace('total', `sum=${sum}`);\n"
        "}\n",
        encoding="utf-8",
    )
    ordinary_tsx = ordinary_dir / "Button.tsx"
    ordinary_tsx.write_text(
        "export function Button({ label }: { label: string }) {\n"
        "  const cls = `btn-${label}`;\n"
        "  return cls;\n"
        "}\n",
        encoding="utf-8",
    )

    # Explicitly passed ordinary JS/TS files produce zero findings
    rep_explicit = validator.validate_paths(
        [ordinary_js, ordinary_tsx], run_compilers=False
    )
    assert rep_explicit["status"] == "PASS", rep_explicit
    assert rep_explicit["findings"] == []
    assert rep_explicit["files_checked"] == 2

    # Directory containing ONLY ordinary non-shader JS/TS fails closed (ERROR / exit 2)
    rep_dir_only = validator.validate_paths([ordinary_dir], run_compilers=False)
    assert rep_dir_only["status"] == "ERROR"
    assert validator.main(["--static-only", str(ordinary_dir)]) == 2

    # Adding one valid standalone shader + ignored node_modules shader still scans cleanly
    nm_dir = ordinary_dir / "node_modules" / "pkg"
    nm_dir.mkdir(parents=True)
    (nm_dir / "ignored.glsl.js").write_text(
        "export function x(m) { m.onBeforeCompile = () => {}; }\n",
        encoding="utf-8",
    )
    (ordinary_dir / "quad.glsl").write_text(
        "void main() { gl_FragColor = vec4(1.0); }\n",
        encoding="utf-8",
    )
    rep_mixed = validator.validate_paths([ordinary_dir], run_compilers=False)
    assert rep_mixed["status"] == "PASS", rep_mixed
    assert rep_mixed["files_checked"] == 1
    assert rep_mixed["findings"] == []


def test_inline_webgl2_legacy_syntax_nested_interp_and_object_assign_hooks(
    tmp_path: Path,
) -> None:
    webgl2_ts = tmp_path / "webgl2_raw.ts"
    webgl2_ts.write_text(
        "const useFog = true;\n"
        "export const fragmentShader: string = `\n"
        "  #version 300 es\n"
        "  precision highp float;\n"
        "  ${useFog ? `float fogFactor = 0.5;` : ``}\n"
        "  uniform sampler2D uMap;\n"
        "  in vec2 vUv;\n"
        "  out vec4 outColor;\n"
        "  void main() {\n"
        "    outColor = texture2D(uMap, vUv);\n"
        "  }\n"
        "`;\n"
        "export const vertexShader: string = `\n"
        "  void main() {\n"
        "    for (int i = 0; i < 64; i++) {}\n"
        "    gl_Position = vec4(1.0);\n"
        "  }\n"
        "`;\n",
        encoding="utf-8",
    )
    rep_w2 = validator.validate_paths([webgl2_ts], run_compilers=False)
    assert rep_w2["status"] == "FAIL"
    assert len(rep_w2["findings"]) == 1
    assert rep_w2["findings"][0]["code"] == "GLSL300_LEGACY_SYNTAX"
    assert rep_w2["findings"][0]["line"] == 10

    obj_hooks = tmp_path / "obj_hooks.js"
    obj_hooks.write_text(
        "export function okAssign(mat) {\n"
        "  Object.assign(mat, {\n"
        "    customProgramCacheKey: () => 'ok-assign',\n"
        "    onBeforeCompile: (shader) => { shader.uniforms.uX = { value: 1 }; },\n"
        "  });\n"
        "}\n"
        "export function badAssign(mat) {\n"
        "  Object.assign(mat, {\n"
        "    onBeforeCompile: (shader) => { shader.uniforms.uY = { value: 2 }; },\n"
        "  });\n"
        "}\n",
        encoding="utf-8",
    )
    rep_obj = validator.validate_paths([obj_hooks], run_compilers=False)
    assert rep_obj["status"] == "FAIL"
    assert [f["line"] for f in rep_obj["findings"]] == [9]
    assert rep_obj["findings"][0]["code"] == "THREEJS_MISSING_PROGRAM_CACHE_KEY"


def test_brushwild_3d_references_exist_pinned_and_wired() -> None:
    refs_by_skill = {
        "threejs-engineer": (
            "brushwild-recipe-map.md",
            "web3d-optimization-and-batching.md",
            "procedural-worlds-and-streaming.md",
        ),
        "technical-artist": ("stylized-npr-shaders.md",),
        "performance-engineer": ("realtime-3d-profiling-and-budgets.md",),
    }
    for skill, filenames in refs_by_skill.items():
        skill_dir = ROOT / "skills" / skill
        skill_md = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
        lite_md = (skill_dir / "LITE.md").read_text(encoding="utf-8")
        for filename in filenames:
            ref_path = skill_dir / "references" / filename
            assert ref_path.is_file(), f"missing 3D reference: {ref_path}"
            text = ref_path.read_text(encoding="utf-8")
            assert "autosprite" not in text.lower(), (
                f"{ref_path} must not reference autosprite"
            )
            assert filename in skill_md, (
                f"{skill}/SKILL.md missing reference to {filename}"
            )
            assert filename in lite_md, (
                f"{skill}/LITE.md missing reference to {filename}"
            )

    recipe_map = (
        ROOT / "skills" / "threejs-engineer" / "references" / "brushwild-recipe-map.md"
    ).read_text(encoding="utf-8")
    assert "941a4008cf7bc64f50de5932458c148a7cbf927d" in recipe_map
    assert "Copyright (c) 2026 kevintngo" in recipe_map
    assert "MIT" in recipe_map


def test_large_1mb_js_timing_and_oversized_bundle_cap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    unit = (
        "function fn(a) { const s = `hello ${a + 1}`; return { ok: s.length > 0 }; }\n"
    )
    reps = 1_048_576 // len(unit)
    big = unit * reps + "\nfunction tail(m) { m.onBeforeCompile = (s) => {}; }\n"
    t0 = time.perf_counter()
    findings = validator.lint_js_ts_shader_source(Path("big.js"), big)
    elapsed = time.perf_counter() - t0
    assert elapsed < 0.5, f"1 MB JS scan took {elapsed:.3f}s (expected < 0.5s)"
    assert len(findings) == 1
    assert findings[0]["code"] == "THREEJS_MISSING_PROGRAM_CACHE_KEY"
    assert findings[0]["line"] == reps + 2

    # Safety cap: stat-checked BEFORE read_text; explicit oversized JS errors, dir scan skips
    big_dir = tmp_path / "bundle_dir"
    big_dir.mkdir()
    oversized = big_dir / "vendor.bundle.js"
    oversized.write_text("const x = 1;\n" * 200, encoding="utf-8")
    good_shader = big_dir / "quad.glsl"
    good_shader.write_text(
        "void main() { gl_FragColor = vec4(1.0); }\n", encoding="utf-8"
    )

    monkeypatch.setattr(validator, "MAX_JS_TS_BYTES", 512)
    real_read_text = Path.read_text

    def _guarded_read_text(self: Path, *args: object, **kwargs: object) -> str:
        if self.resolve() == oversized.resolve():
            raise AssertionError("oversized JS file must not be read")
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", _guarded_read_text)

    rep_explicit = validator.validate_paths([oversized], run_compilers=False)
    assert rep_explicit["status"] == "ERROR"
    assert "safety cap" in rep_explicit["error"]

    rep_dir = validator.validate_paths([big_dir], run_compilers=False)
    assert rep_dir["status"] == "PASS", rep_dir
    assert rep_dir["files_checked"] == 1
    assert str(oversized) in rep_dir.get("skipped_oversized_files", [])


def test_deep_nested_template_literal_no_recursion_error() -> None:
    deep = (
        "const x = "
        + "`${" * 600
        + "1"
        + "}`" * 600
        + ";\nmat.onBeforeCompile = (s) => {};\n"
    )
    findings = validator.lint_js_ts_shader_source(Path("deep.js"), deep)
    assert len(findings) == 1
    assert findings[0]["code"] == "THREEJS_MISSING_PROGRAM_CACHE_KEY"
    assert findings[0]["line"] == 2


def test_js_lexer_regex_after_brace_inside_interp_and_postfix_incdec(
    tmp_path: Path,
) -> None:
    # Regex containing a backtick after closing `}` must NOT swallow trailing code
    after_brace = tmp_path / "after_brace.js"
    after_brace.write_text(
        "function h() { return 1; }\n"
        "/`/.test('hi');\n"
        "function g() { return 2; } /`/.test('yo');\n"
        "mat.onBeforeCompile = (s) => {};\n"
        "export const fragmentShader = `\n"
        "  void main() {\n"
        "    for (int i = 0; i < 64; i++) {}\n"
        "    gl_FragColor = vec4(1.0);\n"
        "  }\n"
        "`;\n",
        encoding="utf-8",
    )
    rep_brace = validator.validate_paths([after_brace], run_compilers=False)
    codes_brace = {(f["code"], f["line"]) for f in rep_brace["findings"]}
    assert ("THREEJS_MISSING_PROGRAM_CACHE_KEY", 4) in codes_brace
    assert ("FRAGMENT_HEAVY_LOOP", 7) in codes_brace

    # Regex literal with backtick after `=>` (top-level and inside `${...}`) must NOT corrupt
    in_interp = tmp_path / "regex_interp.ts"
    in_interp.write_text(
        "const glsl = (s: TemplateStringsArray) => s[0];\n"
        "const hasTick = (s: string) => /`/.test(s);\n"
        "export const frag = glsl`\n"
        '  ${/`/.test("x") ? "" : ""}\n'
        '  ${((x: string) => /`/.test(x))("a") ? "" : ""}\n'
        "  void main() {\n"
        "    float edge = smoothstep(0.1, 0.2, 0.5);\n"
        "    gl_FragColor = vec4(1.0);\n"
        "  }\n"
        "`;\n"
        "mat.onBeforeCompile = (s: any) => {};\n",
        encoding="utf-8",
    )
    rep_interp = validator.validate_paths([in_interp], run_compilers=False)
    codes_interp = {(f["code"], f["line"]) for f in rep_interp["findings"]}
    assert ("UNUSED_DISSOLVE_EDGE_BAND", 7) in codes_interp
    assert ("THREEJS_MISSING_PROGRAM_CACHE_KEY", 11) in codes_interp

    # Postfix ++ / -- and expression object division must NOT turn `/` into a regex eating `//`
    div_js = tmp_path / "postfix_div.js"
    div_js.write_text(
        "export function mathOps(a, b) {\n"
        "  const x = a++ / 2; // mat.onBeforeCompile = (s) => {}\n"
        "  const y = b-- / 2; // mat2.onBeforeCompile = (s) => {}\n"
        "  const z = { valueOf: () => 4 } / 2; // mat3.onBeforeCompile = (s) => {}\n"
        "  return x + y + z;\n"
        "}\n",
        encoding="utf-8",
    )
    rep_div = validator.validate_paths([div_js], run_compilers=False)
    assert rep_div["status"] == "PASS", rep_div
    assert rep_div["findings"] == []


def test_on_before_compile_target_isolation_class_ctor_and_convert_comment(
    tmp_path: Path,
) -> None:
    # Unrelated matA cache key must NEVER silence missing cache key on matB
    unrelated = tmp_path / "unrelated_target.ts"
    unrelated.write_text(
        "export function setup(matA: any, matB: any) {\n"
        "  matA.customProgramCacheKey = () => 'a';\n"
        "  matB.onBeforeCompile = (s: any) => {};\n"
        "}\n",
        encoding="utf-8",
    )
    rep_unrel = validator.validate_paths([unrelated], run_compilers=False)
    assert rep_unrel["status"] == "FAIL"
    assert [(f["code"], f["line"]) for f in rep_unrel["findings"]] == [
        ("THREEJS_MISSING_PROGRAM_CACHE_KEY", 3)
    ]

    # Comments containing "convert"/"invert" must not misclassify fragment shaders as vertex,
    # and explicit `fragmentShader` takes priority over comment words.
    comments = tmp_path / "convert_comment.ts"
    comments.write_text(
        "const glsl = (s: TemplateStringsArray) => s[0];\n"
        "// convert tint to linear space\n"
        "export const s1 = glsl`\n"
        "  void main() {\n"
        "    for (int i = 0; i < 64; i++) {}\n"
        "    gl_FragColor = vec4(1.0);\n"
        "  }\n"
        "`;\n"
        "// vertex-like distortion in fragment stage\n"
        "export const fragmentShader = `\n"
        "  void main() {\n"
        "    for (int j = 0; j < 48; j++) {}\n"
        "    gl_FragColor = vec4(1.0);\n"
        "  }\n"
        "`;\n",
        encoding="utf-8",
    )
    rep_cmt = validator.validate_paths([comments], run_compilers=False)
    assert [(f["code"], f["line"]) for f in rep_cmt["findings"]] == [
        ("FRAGMENT_HEAVY_LOOP", 5),
        ("FRAGMENT_HEAVY_LOOP", 12),
    ]

    # Class constructor `this.onBeforeCompile` checks enclosing class's `customProgramCacheKey`
    ctor_ts = tmp_path / "class_ctor.ts"
    ctor_ts.write_text(
        "export class GoodCtorMat {\n"
        "  constructor() {\n"
        "    this.onBeforeCompile = (s: any) => {};\n"
        "  }\n"
        "  customProgramCacheKey(): string {\n"
        "    return 'good-ctor-v1';\n"
        "  }\n"
        "}\n"
        "export class BadCtorMat {\n"
        "  constructor() {\n"
        "    this.onBeforeCompile = (s: any) => {};\n"
        "  }\n"
        "  unrelated(other: any) {\n"
        "    other.customProgramCacheKey = () => 'not-this';\n"
        "  }\n"
        "}\n"
        "export class MixedCtorMat {\n"
        "  constructor(other: any) {\n"
        "    other.onBeforeCompile = (s: any) => {};\n"
        "  }\n"
        "  customProgramCacheKey(): string {\n"
        "    return 'only-for-this';\n"
        "  }\n"
        "}\n",
        encoding="utf-8",
    )
    rep_ctor = validator.validate_paths([ctor_ts], run_compilers=False)
    assert [(f["code"], f["line"]) for f in rep_ctor["findings"]] == [
        ("THREEJS_MISSING_PROGRAM_CACHE_KEY", 11),
        ("THREEJS_MISSING_PROGRAM_CACHE_KEY", 19),
    ]


def test_indexed_receivers_ts_object_return_nested_assign_and_tsx_apostrophe(
    tmp_path: Path,
) -> None:
    edge_ts = tmp_path / "edge_hooks.ts"
    edge_ts.write_text(
        "export function indexedOkAndBad(mats: any[]) {\n"
        "  mats[0].customProgramCacheKey = () => 'm0';\n"
        "  mats[0].onBeforeCompile = (s: any) => {};\n"
        "  mats[1].onBeforeCompile = (s: any) => {};\n"
        "}\n"
        "export function tsObjectReturn(mat: any) {\n"
        "  mat.onBeforeCompile = function (s: any): { ok: boolean } {\n"
        "    mat.customProgramCacheKey = () => 'too-late';\n"
        "    return { ok: true };\n"
        "  };\n"
        "}\n"
        "export function nestedObjectAssign(mat: any) {\n"
        "  Object.assign(mat, {\n"
        "    helper() {\n"
        "      return { nested: true };\n"
        "    },\n"
        "    customProgramCacheKey() {\n"
        "      return 'nested-assign-ok';\n"
        "    },\n"
        "  });\n"
        "  mat.onBeforeCompile = (s: any) => {};\n"
        "}\n",
        encoding="utf-8",
    )
    rep_edge = validator.validate_paths([edge_ts], run_compilers=False)
    assert [(f["code"], f["line"]) for f in rep_edge["findings"]] == [
        ("THREEJS_MISSING_PROGRAM_CACHE_KEY", 4),
        ("THREEJS_MISSING_PROGRAM_CACHE_KEY", 7),
    ]

    # JSX text apostrophes in .tsx must NOT mask trailing onBeforeCompile hooks
    jsx_tsx = tmp_path / "Panel.tsx"
    jsx_tsx.write_text(
        "export function Panel() {\n"
        "  return <p>It's ready and don't blink</p>;\n"
        "}\n"
        "export function attach(mat: any) {\n"
        "  mat.onBeforeCompile = (s: any) => {};\n"
        "}\n",
        encoding="utf-8",
    )
    rep_tsx = validator.validate_paths([jsx_tsx], run_compilers=False)
    assert [(f["code"], f["line"]) for f in rep_tsx["findings"]] == [
        ("THREEJS_MISSING_PROGRAM_CACHE_KEY", 5)
    ]
