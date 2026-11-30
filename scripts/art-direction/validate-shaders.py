#!/usr/bin/env python3
"""Local-first multi-engine shader static anti-slop linter and optional native compiler gate.

Supports GLSL (.glsl/.vert/.frag/.comp), WGSL (.wgsl), Godot 4 (.gdshader),
Unity ShaderLab/HLSL (.shader/.hlsl), and Unreal HLSL (.ush/.usf).
Never claims a verified compiler PASS when the corresponding native compiler binary is absent,
and fails closed if target paths do not exist or contain zero shader files.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any


SHADER_EXTENSIONS = {
    ".glsl",
    ".vert",
    ".frag",
    ".comp",
    ".wgsl",
    ".gdshader",
    ".shader",
    ".hlsl",
    ".ush",
    ".usf",
}


def detect_tools() -> dict[str, str | None]:
    return {
        "glslangValidator": shutil.which("glslangValidator"),
        "naga": shutil.which("naga"),
        "godot": shutil.which("godot") or shutil.which("godot4"),
    }


def _strip_comments(code: str) -> str:
    code = re.sub(r"/\*[\s\S]*?\*/", "", code)
    code = re.sub(r"//[^\n]*", "", code)
    return code


def lint_shader_source(path: Path, source: str) -> list[dict[str, Any]]:
    ext = path.suffix.lower()
    clean = _strip_comments(source)
    findings: list[dict[str, Any]] = []

    is_urp = "UniversalPipeline" in clean or "render-pipelines.universal" in clean
    if ext in (".shader", ".hlsl") and is_urp:
        if re.search(r"\bCGPROGRAM\b|\bUnityCG\.cginc\b", clean):
            findings.append(
                {
                    "code": "URP_MIXED_CGPROGRAM",
                    "severity": "HIGH",
                    "file": str(path),
                    "detail": "Built-in CGPROGRAM / UnityCG.cginc mixed into a URP shader.",
                    "fix": "Use HLSLPROGRAM with Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl.",
                }
            )
        if re.search(r"\bfixed[234]?\b", clean):
            findings.append(
                {
                    "code": "URP_LEGACY_FIXED_PRECISION",
                    "severity": "HIGH",
                    "file": str(path),
                    "detail": "Legacy Built-in 'fixed' precision type used in URP HLSL.",
                    "fix": "Replace 'fixed*' with 'half*' for colors/normals or 'float*' for positions/UVs.",
                }
            )

    if ext == ".shader":
        uses_blit = "Utilities/Blit.hlsl" in clean
        seen_missing: set[str] = set()
        for vert_match in re.finditer(r"#pragma\s+vertex\s+(\w+)", clean):
            vert_name = vert_match.group(1)
            if vert_name in seen_missing:
                continue
            if uses_blit and vert_name == "Vert":
                continue
            if not re.search(rf"\b{re.escape(vert_name)}\s*\(", clean):
                seen_missing.add(vert_name)
                findings.append(
                    {
                        "code": "MISSING_VERTEX_ENTRY",
                        "severity": "HIGH",
                        "file": str(path),
                        "detail": f"#pragma vertex {vert_name} declared, but no '{vert_name}(...)' definition found.",
                        "fix": f"Implement the '{vert_name}' vertex entry point or include URP Blit.hlsl for 'Vert'.",
                    }
                )

    if ext == ".gdshader" and re.search(r"\btexture_size\s*\(", clean):
        findings.append(
            {
                "code": "GODOT4_INVALID_TEXTURE_SIZE",
                "severity": "HIGH",
                "file": str(path),
                "detail": "Invalid Godot 4 built-in 'texture_size(...)' call.",
                "fix": "Use built-in TEXTURE_PIXEL_SIZE (reciprocal texel size) or textureSize(TEXTURE, 0).",
            }
        )

    if ext in (".ush", ".usf") and re.search(
        r"\bworldpos\.xz\b|\bWorldPosition\.xz\b", clean, re.IGNORECASE
    ):
        findings.append(
            {
                "code": "UNREAL_Y_UP_COORDINATE_BUG",
                "severity": "HIGH",
                "file": str(path),
                "detail": "Unreal shader uses '.xz' as horizontal ground plane, assuming Y-up instead of Unreal's Z-up.",
                "fix": "Use '.xy' for the horizontal ground plane and '.z' for vertical height in Unreal Engine.",
            }
        )

    if ext in (".frag", ".gdshader", ".shader", ".glsl"):
        for match in re.finditer(r"\bfor\s*\(([^;]*);([^;]*);([^)]*)\)", clean):
            cond = match.group(2)
            step_expr = match.group(3)
            num_bound = re.search(r"<\s*=?\s*(\d+)", cond)
            if (num_bound and int(num_bound.group(1)) >= 32) or re.search(
                r"/\s*_\w+", step_expr
            ):
                findings.append(
                    {
                        "code": "FRAGMENT_HEAVY_LOOP",
                        "severity": "MEDIUM",
                        "file": str(path),
                        "detail": (
                            f"High-iteration or uniform-step loop in fragment shader: "
                            f"'for ({match.group(1).strip()}; {cond.strip()}; {step_expr.strip()})'."
                        ),
                        "fix": "Replace radial/pattern fragment loops with O(1) polar coordinates, SDFs, or lookup textures.",
                    }
                )

    edge_assign = re.search(r"\b(?:float|half)\s+(edge)\s*=\s*smoothstep\s*\(", clean)
    if edge_assign:
        occurrences = len(re.findall(r"\bedge\b", clean))
        if occurrences <= 1:
            findings.append(
                {
                    "code": "UNUSED_DISSOLVE_EDGE_BAND",
                    "severity": "HIGH",
                    "file": str(path),
                    "detail": "Computed dissolve 'edge' band is never used in color blending.",
                    "fix": "Blend emissive edge color inside surviving pixels before clip()/discard.",
                }
            )

    return findings


def _find_godot_project_root(shader_path: Path) -> Path | None:
    resolved = shader_path.resolve()
    for parent in (resolved.parent, *resolved.parents):
        if (parent / "project.godot").is_file():
            return parent
    return None


def _run_native_compiler(
    path: Path, source: str, tools: dict[str, str | None], godot_checked: dict[Path, dict[str, Any]]
) -> dict[str, Any]:
    ext = path.suffix.lower()
    safe_path = str(path.resolve())
    if ext in (".vert", ".frag", ".comp"):
        binary = tools.get("glslangValidator")
        if not binary:
            return {"status": "UNVERIFIED_TOOL_UNAVAILABLE", "tool": "glslangValidator"}
        # Use OpenGL/WebGL mode by default; pass -V only for Vulkan SPIR-V shaders
        is_vulkan = bool(re.search(r"\blayout\s*\([^)]*\bset\s*=|\bsubpassInput\b", source))
        cmd = [binary, "-V", safe_path] if is_vulkan else [binary, safe_path]
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=30, check=False
        )
        return {
            "status": "PASS" if proc.returncode == 0 else "FAIL",
            "tool": "glslangValidator",
            "mode": "vulkan" if is_vulkan else "opengl-webgl",
            "exit_code": proc.returncode,
            "stderr": (proc.stdout + proc.stderr).strip()[:1000],
        }
    if ext == ".wgsl":
        binary = tools.get("naga")
        if not binary:
            return {"status": "UNVERIFIED_TOOL_UNAVAILABLE", "tool": "naga"}
        proc = subprocess.run(
            [binary, safe_path], capture_output=True, text=True, timeout=30, check=False
        )
        return {
            "status": "PASS" if proc.returncode == 0 else "FAIL",
            "tool": "naga",
            "exit_code": proc.returncode,
            "stderr": (proc.stdout + proc.stderr).strip()[:1000],
        }
    if ext == ".gdshader":
        binary = tools.get("godot")
        if not binary:
            return {"status": "UNVERIFIED_TOOL_UNAVAILABLE", "tool": "godot"}
        project_root = _find_godot_project_root(path)
        if project_root is None:
            return {
                "status": "UNVERIFIED_NO_GODOT_PROJECT",
                "tool": "godot",
                "detail": "Standalone .gdshader outside a project.godot root; static lint only.",
            }
        if project_root not in godot_checked:
            proc = subprocess.run(
                [binary, "--headless", "--path", str(project_root), "--import", "--quit"],
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            combined = (proc.stdout + "\n" + proc.stderr).strip()
            has_shader_err = "SHADER ERROR" in combined or proc.returncode != 0
            godot_checked[project_root] = {
                "status": "FAIL" if has_shader_err else "PASS",
                "tool": "godot",
                "project_root": str(project_root),
                "exit_code": proc.returncode,
                "stderr": combined[:1000],
            }
        return dict(godot_checked[project_root])
    return {"status": "UNVERIFIED_NO_STANDALONE_COMPILER", "tool": None}


def collect_shader_files(targets: list[Path]) -> tuple[list[Path], list[str]]:
    files: list[Path] = []
    missing: list[str] = []
    for target in targets:
        if not target.exists():
            missing.append(str(target))
            continue
        if target.is_file():
            if target.suffix.lower() in SHADER_EXTENSIONS:
                files.append(target)
        elif target.is_dir():
            for p in sorted(target.rglob("*")):
                if p.is_file() and p.suffix.lower() in SHADER_EXTENSIONS:
                    files.append(p)
    return files, missing


def validate_paths(targets: list[Path], *, run_compilers: bool = True) -> dict[str, Any]:
    tools = detect_tools()
    files, missing = collect_shader_files(targets)
    if missing:
        return {
            "schema_version": "shader-validation/v1",
            "status": "ERROR",
            "error": f"target path(s) not found: {', '.join(missing)}",
            "tools": tools,
            "files_checked": 0,
            "findings": [],
            "compiler_checks": [],
        }
    if not files:
        return {
            "schema_version": "shader-validation/v1",
            "status": "ERROR",
            "error": "no supported shader files found in target path(s)",
            "tools": tools,
            "files_checked": 0,
            "findings": [],
            "compiler_checks": [],
        }

    all_findings: list[dict[str, Any]] = []
    compiler_results: list[dict[str, Any]] = []
    godot_checked: dict[Path, dict[str, Any]] = {}

    for path in files:
        source = path.read_text(encoding="utf-8", errors="replace")
        all_findings.extend(lint_shader_source(path, source))
        if run_compilers:
            comp = _run_native_compiler(path, source, tools, godot_checked)
            comp["file"] = str(path)
            compiler_results.append(comp)
            if comp["status"] == "FAIL":
                all_findings.append(
                    {
                        "code": "SHADER_COMPILE_ERROR",
                        "severity": "HIGH",
                        "file": str(path),
                        "detail": comp.get("stderr")
                        or "Native shader compiler returned non-zero exit.",
                        "fix": "Resolve compiler diagnostics and re-run validate-shaders.py.",
                    }
                )

    severities = {f["severity"] for f in all_findings}
    if "CRITICAL" in severities or "HIGH" in severities:
        status = "FAIL"
    elif "MEDIUM" in severities:
        status = "WARN"
    else:
        status = "PASS"

    return {
        "schema_version": "shader-validation/v1",
        "status": status,
        "tools": tools,
        "files_checked": len(files),
        "findings": all_findings,
        "compiler_checks": compiler_results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("targets", nargs="*", type=Path, help="Shader files or directories")
    parser.add_argument(
        "--check-tools",
        action="store_true",
        help="Report installed shader compilers and exit",
    )
    parser.add_argument(
        "--static-only",
        action="store_true",
        help="Run static anti-slop rules without invoking native compilers",
    )
    args = parser.parse_args(argv)

    if args.check_tools:
        print(
            json.dumps(
                {"schema_version": "shader-validation/v1", "tools": detect_tools()},
                indent=2,
            )
        )
        return 0

    if not args.targets:
        parser.error("provide at least one shader file/directory or --check-tools")

    report = validate_paths(args.targets, run_compilers=not args.static_only)
    print(json.dumps(report, indent=2))
    if report["status"] == "ERROR":
        return 2
    return 0 if report["status"] in ("PASS", "WARN") else 1


if __name__ == "__main__":
    raise SystemExit(main())
