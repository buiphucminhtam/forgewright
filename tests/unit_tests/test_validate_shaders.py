"""Deterministic tests for scripts/art-direction/validate-shaders.py."""

from __future__ import annotations

import importlib.util
from pathlib import Path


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
        '  SubShader {\n'
        '    Tags { "RenderPipeline"="UniversalPipeline" }\n'
        '    Pass {\n'
        '      CGPROGRAM\n'
        '      #pragma vertex vert\n'
        '      #pragma fragment frag\n'
        '      #include "UnityCG.cginc"\n'
        '      fixed4 frag() : SV_Target {\n'
        '        for (float a = 0; a < 6.28; a += 6.28 / _LineCount) {}\n'
        '        return fixed4(1,1,1,1);\n'
        '      }\n'
        '      ENDCG\n'
        '    }\n'
        '  }\n'
        '}\n',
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
        '  SubShader {\n'
        '    Tags { "RenderPipeline"="UniversalPipeline" }\n'
        '    Pass {\n'
        '      HLSLPROGRAM\n'
        '      #pragma vertex Vert\n'
        '      #pragma fragment Frag\n'
        '      #include "Packages/com.unity.render-pipelines.core/Runtime/Utilities/Blit.hlsl"\n'
        '      half4 Frag(Varyings input) : SV_Target { return half4(1,1,1,1); }\n'
        '      ENDHLSL\n'
        '    }\n'
        '  }\n'
        '}\n',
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
    missing = validator.validate_paths([tmp_path / "does-not-exist"], run_compilers=False)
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
