#!/usr/bin/env python3
"""Fail-closed, local-first skill routing for Forgewright.

The skills config owns mode ordering and enablement.  This module only supplies
the small prompt classifier needed to select a configured mode.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import stat
import sys
import unicodedata
from pathlib import Path
from typing import Any

# Direct script invocation from a consumer cwd must import this trusted package,
# rather than requiring PYTHONPATH or finding a consumer's unrelated scripts/.
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.runtime.local_routing import (
    ExactRoutingCache,
    select_mode,
    valid_name,
    validate_candidates,
)


GAME_ENGINES = {
    "phaser4": "phaser4-engineer",
    "threejs": "threejs-engineer",
    "phaser3": "phaser3-engineer",
    "unity": "unity-engineer",
    "unreal": "unreal-engineer",
    "godot": "godot-engineer",
    "roblox": "roblox-engineer",
    "pixijs": "game-engineer",
}
ENGINE_COMPANION_SKILLS = {
    "unity": ("unity-shader-artist",),
    "unreal": ("unreal-technical-artist",),
}
ALL_COMPANION_SKILLS = {
    name for companions in ENGINE_COMPANION_SKILLS.values() for name in companions
}
ENGINE_SKILLS = set(GAME_ENGINES.values()) - {"game-engineer"}


def excludes_game_vfx(prompt: str) -> bool:
    """Conservative EN/VI boundary for the VFX overlay, not a mode classifier.

    Native hosts use SKILL.md's semantic description. The local game preset
    needs this narrow guard because a game trailer can still contain 'game'.
    Mixed video/game requests require controller decomposition, not guessing.
    """
    text = unicodedata.normalize("NFD", prompt[:8192].casefold())
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = text.replace("đ", "d")
    text = re.sub(r"[^\w]+", " ", text).strip()
    terms = (
        "video editing",
        "edit video",
        "edit a video",
        "edit the video",
        "editing video",
        "video editor",
        "video ad",
        "video ads",
        "video advertisement",
        "video advertisements",
        "advertising video",
        "promo video",
        "promotional video",
        "video commercial",
        "trailer",
        "montage",
        "gameplay footage",
        "gameplay recording",
        "image editing",
        "edit image",
        "edit images",
        "edit an image",
        "edit photo",
        "edit photos",
        "edit a photo",
        "edit a picture",
        "photo editing",
        "retouch",
        "screenshot editing",
        "edit screenshot",
        "edit screenshots",
        "edit game screenshots",
        "dung video",
        "chinh sua video",
        "sua video",
        "bien tap video",
        "quang cao video",
        "video quang cao",
        "dung phim",
        "sua anh",
        "chinh sua anh",
        "chinh anh",
    )
    return any(re.search(r"(?<!\w)" + term + r"(?!\w)", text) for term in terms)


def requests_game_vfx(prompt: str) -> bool:
    """Prioritize VFX only inside an already selected, configured skill list."""
    if excludes_game_vfx(prompt):
        return False
    text = unicodedata.normalize("NFD", prompt[:8192].casefold())
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = re.sub(r"[^\w]+", " ", text.replace("đ", "d")).strip()
    terms = (
        "vfx",
        "particle",
        "particles",
        "shader",
        "shaders",
        "gdshader",
        "hlsl",
        "wgsl",
        "flipbook",
        "niagara",
        "vfx graph",
        "gpuparticles",
        "shuriken",
        "slash arc",
        "weapon trail",
        "ribbon trail",
        "shockwave",
        "dissolve",
        "hit flash",
        "screen shake",
        "overdraw",
        "bloom",
        "decal",
        "game feel",
        "game juice",
        "combo effect",
        "combo effects",
        "combo feedback",
        "combo animation",
        "win effects",
        "level win celebration",
        "environment animation",
        "animate the game environment",
        "animate game environment",
        "sprite quality",
        "game assets",
        "hieu ung game",
        "hieu ung vfx",
        "hieu ung chieu thuc",
        "hieu ung chem",
        "hieu ung no",
        "cam giac thao tac",
        "hieu ung combo",
        "an mung thang man",
        "hoat anh moi truong",
    )
    return any(re.search(r"(?<!\w)" + term + r"(?!\w)", text) for term in terms)


def requests_game_animation(prompt: str) -> bool:
    """Prioritize Game Animation Engineer inside an already selected game skill list."""
    if excludes_game_vfx(prompt):
        return False
    text = unicodedata.normalize("NFD", prompt[:8192].casefold())
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = re.sub(r"[^\w]+", " ", text.replace("đ", "d")).strip()
    terms = (
        "game animation",
        "character animation",
        "sprite animation",
        "spritesheet",
        "sprite sheet",
        "smear frame",
        "smear frames",
        "hitstop",
        "hit freeze",
        "frame data",
        "cancel window",
        "blend tree",
        "blend space",
        "inverse kinematics",
        "foot ik",
        "skeletal animation",
        "skeleton2d",
        "skeleton3d",
        "animationtree",
        "animationplayer",
        "animmontage",
        "animnotify",
        "root motion",
        "retarget",
        "retargeting",
        "ragdoll",
        "walk cycle",
        "run cycle",
        "attack animation",
        "idle animation",
        "animation state machine",
        "procedural animation",
        "second order dynamics",
        "verlet",
        "spine 2d",
        "spine animation",
        "autosprite",
        "hoat anh game",
        "hoat anh nhan vat",
        "chu ky di chuyen",
        "chuyen dong nhan vat",
        "khung hinh tan cong",
    )
    return any(re.search(r"(?<!\w)" + term + r"(?!\w)", text) for term in terms)


def excludes_motion_director(prompt: str) -> bool:
    """Exclude backend/API/database/CLI/package-metadata tasks that merely mention a motion library name."""
    text = unicodedata.normalize("NFD", prompt[:8192].casefold())
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = re.sub(r"[^\w]+", " ", text.replace("đ", "d")).strip()
    motion_intent_terms = (
        "motion concept",
        "motion concepts",
        "motion design",
        "motion stack",
        "motion system",
        "animation system",
        "animation timing",
        "choreography",
        "ui transition",
        "ui transitions",
        "transition timing",
        "timing token",
        "timing tokens",
        "easing",
        "reduced motion",
        "prefers reduced motion",
        "chuyen dong",
        "thiet ke chuyen dong",
        "hieu ung chuyen canh",
    )
    if any(
        re.search(r"(?<!\w)" + term + r"(?!\w)", text) for term in motion_intent_terms
    ):
        return False
    backend_terms = (
        "backend",
        "rest endpoint",
        "rest api",
        "graphql",
        "sql",
        "postgresql",
        "database",
        "schema migration",
        "package version",
        "version string",
        "cli argument",
        "flag parser",
    )
    return any(re.search(r"(?<!\w)" + term + r"(?!\w)", text) for term in backend_terms)


def _normalize_ascii_prompt(prompt: str) -> str:
    text = unicodedata.normalize("NFD", prompt[:8192].casefold())
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"[^\w]+", " ", text.replace("đ", "d")).strip()


_CLAUSE_NEGATION_RE = re.compile(
    r"(?:^|\b)(?:do\s+not|don\s+t|never|without|skip|khong|dung)\b"
)


def _has_non_negated_term(prompt: str, terms: tuple[str, ...]) -> bool:
    """Match whole-word terms while ignoring clauses explicitly negated by the user."""
    raw_clauses = re.split(
        r"[,.;:\n!?]+|\b(?:but|however|nhung)\b", prompt[:8192], flags=re.IGNORECASE
    )
    for clause in raw_clauses:
        normalized = _normalize_ascii_prompt(clause)
        if not normalized or _CLAUSE_NEGATION_RE.search(normalized):
            continue
        if any(re.search(r"(?<!\w)" + term + r"(?!\w)", normalized) for term in terms):
            return True
    return False


def requests_motion_director(prompt: str) -> bool:
    """Lazy-load motion-director only when motion/choreography/timing/reduced-motion is requested."""
    if excludes_motion_director(prompt):
        return False
    terms = (
        "motion director",
        "motion concept",
        "motion concepts",
        "motion design",
        "motion stack",
        "motion system",
        "animation system",
        "animation systems",
        "animation timing",
        "choreography",
        "ui transition",
        "ui transitions",
        "transition timing",
        "motion transition",
        "motion transitions",
        "unslop story",
        "story video",
        "timing token",
        "timing tokens",
        "easing",
        "reduced motion",
        "prefers reduced motion",
        "chuyen dong",
        "thiet ke chuyen dong",
        "hieu ung chuyen canh",
    )
    return _has_non_negated_term(prompt, terms)


def requests_unslop_design(prompt: str) -> bool:
    """Detect UI design, design-planning, and unslop/redline requests so unslop is always applied."""
    if excludes_motion_director(prompt):
        return False
    terms = (
        "unslop",
        "unslopping",
        "vibecoded",
        "vibe coded",
        "ai looking ui",
        "ai slop",
        "ui redline",
        "redline pass",
        "khu slop",
        "giao dien nhin giong ai",
        "plan thiet ke",
        "len plan thiet ke",
        "ke hoach thiet ke",
        "thiet ke giao dien",
        "thiet ke ui",
        "thiet ke ux",
        "design plan",
        "ui plan",
        "ui design",
        "ux design",
        "screen design",
        "wireframe",
        "wireframes",
    )
    return _has_non_negated_term(prompt, terms)


def requests_level_designer(prompt: str) -> bool:
    """Prioritize Level Designer when level layout, pacing, or encounter cues appear."""
    text = _normalize_ascii_prompt(prompt)
    terms = (
        "level design",
        "level designer",
        "level layout",
        "level pacing",
        "level progression",
        "level geometry",
        "encounter design",
        "map layout",
        "dungeon layout",
        "arena layout",
        "blockout",
        "greybox",
        "graybox",
        "whitebox",
        "spawn points",
        "checkpoint placement",
        "thiet ke man choi",
        "bo cuc man choi",
    )
    return any(re.search(r"(?<!\w)" + term + r"(?!\w)", text) for term in terms)


def requests_narrative_designer(prompt: str) -> bool:
    """Prioritize Narrative Designer when story, dialogue, quest, or lore cues appear."""
    text = _normalize_ascii_prompt(prompt)
    terms = (
        "narrative",
        "narrative design",
        "storyline",
        "dialogue",
        "dialogue tree",
        "dialog tree",
        "quest design",
        "lore",
        "worldbuilding",
        "world building",
        "branching story",
        "cutscene script",
        "character arc",
        "cot truyen",
        "hoi thoai",
    )
    return any(re.search(r"(?<!\w)" + term + r"(?!\w)", text) for term in terms)


def requests_game_audio(prompt: str) -> bool:
    """Prioritize Game Audio Engineer when audio, SFX, music, or FMOD/Wwise cues appear."""
    text = _normalize_ascii_prompt(prompt)
    terms = (
        "game audio",
        "sound design",
        "sound effects",
        "sfx",
        "fmod",
        "wwise",
        "adaptive music",
        "dynamic music",
        "spatial audio",
        "foley",
        "audio mix",
        "soundtrack",
        "am thanh game",
        "hieu ung am thanh",
    )
    return any(re.search(r"(?<!\w)" + term + r"(?!\w)", text) for term in terms)


def requests_technical_artist(prompt: str) -> bool:
    """Prioritize Technical Artist when asset/render pipeline, LOD, or draw-call cues appear."""
    text = _normalize_ascii_prompt(prompt)
    terms = (
        "technical art",
        "technical artist",
        "tech art",
        "asset pipeline",
        "lod",
        "lods",
        "draw call",
        "draw calls",
        "render pipeline",
        "frame budget",
        "gpu profiling",
        "rigging pipeline",
        "texture budget",
        "material pipeline",
        "fbx import",
        "gltf pipeline",
        "shader pipeline",
        "ky thuat my thuat",
    )
    return any(re.search(r"(?<!\w)" + term + r"(?!\w)", text) for term in terms)


def requests_vision_review(prompt: str) -> bool:
    """Prioritize Vision Review when visual QA, reference fidelity, or visual audit cues appear."""
    text = _normalize_ascii_prompt(prompt)
    terms = (
        "vision review",
        "visual review",
        "visual qa",
        "visual audit",
        "screenshot review",
        "visual inspection",
        "reference fidelity",
        "visual diff",
        "visual regression",
        "kiem tra hinh anh",
    )
    return any(re.search(r"(?<!\w)" + term + r"(?!\w)", text) for term in terms)


def _result(
    *,
    status: str,
    mode: str | None,
    source: str,
    skills: list[dict[str, Any]] | None = None,
    errors: list[str] | None = None,
    context_budget: dict[str, Any] | None = None,
    routing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "routing": routing
        or {
            "status": "error" if status == "error" else "abstain",
            "mode": None,
            "source": source,
            "rule_score": 0,
            "score_kind": "rule-score-not-calibrated",
            "backend": "python-stdlib",
            "reason": "routing-error" if status == "error" else "no-selection",
        },
        "status": status,
        "mode": mode,
        "source": source,
        "skills": skills or [],
        "errors": errors or [],
        "context_budget": context_budget
        or {
            "limit": None,
            "estimated_used": 0,
            "estimator": "utf8_bytes_div_4_ceil",
            "deferred_skills": [],
            "deferred_count": 0,
        },
    }


def _normalise_mode(value: str) -> str:
    return re.sub(r"\s+", "-", value.strip().lower())


def _mode_skill_map(config: dict[str, Any]) -> dict[str, list[str]]:
    rules = config.get("auto_detect_rules", {})
    if not isinstance(rules, dict):
        raise ValueError("auto_detect_rules must be an object")
    raw_map = rules.get("mode_skill_map", config.get("mode_skill_map"))
    if not isinstance(raw_map, dict):
        raise ValueError("mode_skill_map must be an object")

    if len(raw_map) > 64:
        raise ValueError("mode_skill_map exceeds 64 modes")
    result: dict[str, list[str]] = {}
    for raw_mode, raw_skills in raw_map.items():
        if not isinstance(raw_mode, str) or not raw_mode.strip():
            raise ValueError("mode_skill_map contains an invalid mode name")
        if not isinstance(raw_skills, list) or not all(
            isinstance(skill, str) and skill.strip() for skill in raw_skills
        ):
            raise ValueError(
                f"mode_skill_map[{raw_mode!r}] must be a list of skill names"
            )
        mode_name = _normalise_mode(raw_mode)
        if not valid_name(mode_name) or mode_name in result:
            raise ValueError("invalid or duplicate normalized mode name")
        if len(raw_skills) > 128:
            raise ValueError("mode skill list exceeds 128 entries")
        names = [skill.strip() for skill in raw_skills]
        if any(not valid_name(name) for name in names):
            raise ValueError("invalid skill name or path escapes skills root")
        result[mode_name] = names
    return result


def _skill_settings(config: dict[str, Any]) -> dict[str, Any]:
    raw = config.get("skills", {})
    if not isinstance(raw, dict):
        raise ValueError("skills must be an object")
    return raw


def _enabled_value(settings: Any, skill: str) -> str:
    if not isinstance(settings, dict):
        raise ValueError(f"skills[{skill!r}] must be an object")
    value = settings.get("enabled", "auto")
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str) and value.strip().lower() in {"auto", "true", "false"}:
        return value.strip().lower()
    raise ValueError(f"skills[{skill!r}].enabled must be auto, true, or false")


def _context_budget(config: dict[str, Any]) -> tuple[int, int]:
    """Parse the two context limits using strict, provider-neutral semantics."""
    budget = config.get("context_budget", {})
    if not isinstance(budget, dict):
        raise ValueError("context_budget must be an object")

    max_skills = budget.get("max_skills_per_mode", 12)
    if (
        isinstance(max_skills, bool)
        or not isinstance(max_skills, int)
        or max_skills < 0
    ):
        raise ValueError(
            "context_budget.max_skills_per_mode must be a non-negative integer"
        )

    descriptions = budget.get("max_skill_descriptions_tokens", 8000)
    if (
        isinstance(descriptions, bool)
        or not isinstance(descriptions, int)
        or descriptions < 0
    ):
        raise ValueError(
            "context_budget.max_skill_descriptions_tokens must be a non-negative integer"
        )
    return max_skills, descriptions


def _estimate_overlay_tokens(skill: dict[str, str]) -> int:
    """Estimate rendered overlay cost as ceil(UTF-8 bytes / 4).

    This deterministic heuristic is intentionally local/provider-neutral; it is
    an estimate, not an exact provider tokenizer count.  Use file metadata so a
    deferred overlay body is not read merely to decide whether it fits.
    """
    content_bytes = Path(skill["lite_path"]).stat().st_size
    prefix = f"\n## Skill-Specific Instructions: {skill['name']}\n".encode("utf-8")
    rendered_bytes = len(prefix) + content_bytes + len(b"\n")
    return (rendered_bytes + 3) // 4


def _contains_path(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def _canonicalize_macos_system_alias(path: Path) -> Path:
    """Canonicalize macOS OS-level /tmp -> /private/tmp and /var -> /private/var prefixes.

    Only the leading system alias component is rewritten when it genuinely
    points to /private/<name>; any user-created symlink underneath remains
    lexical and is still rejected by _redirected_path.
    """
    absolute = path.absolute()
    if sys.platform != "darwin":
        return absolute
    parts = absolute.parts
    if len(parts) >= 2 and parts[0] == "/" and parts[1] in {"tmp", "var"}:
        alias_root = Path("/", parts[1])
        expected_target = Path("/private", parts[1])
        try:
            if alias_root.is_symlink() and alias_root.resolve() == expected_target:
                return Path("/private", *parts[1:])
        except OSError:
            return absolute
    return absolute


def _redirected_path(path: Path) -> bool:
    """Check lexical components before resolve erases symlinks or reparse points."""
    path = _canonicalize_macos_system_alias(path)
    for component in [*reversed(path.parents), path]:
        try:
            info = component.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or (
            getattr(info, "st_file_attributes", 0)
            & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
        ):
            return True
    return False


def _verified_skill(skill_name: str, *, skills_root: Path) -> dict[str, str]:
    if not isinstance(skill_name, str) or not skill_name.strip():
        raise ValueError("mode_skill_map contains an invalid skill name")
    if not valid_name(skill_name):
        raise ValueError(
            f"invalid skill name or path escapes skills root: {skill_name}"
        )
    candidate_path = skills_root / skill_name
    if _redirected_path(candidate_path):
        raise ValueError(f"symlinked skill directory is not allowed: {skill_name}")
    candidate = candidate_path.resolve()
    if not _contains_path(candidate, skills_root):
        raise ValueError(f"skill path escapes skills root: {skill_name}")
    if not candidate.is_dir():
        raise ValueError(f"missing skill directory: {skill_name}")

    skill_source = candidate / "SKILL.md"
    lite_source = candidate / "LITE.md"
    if _redirected_path(skill_source):
        raise ValueError(f"symlinked SKILL.md is not allowed: {skill_name}")
    if _redirected_path(lite_source):
        raise ValueError(f"symlinked LITE.md is not allowed: {skill_name}")
    skill_path = skill_source.resolve()
    lite_path = lite_source.resolve()
    if not _contains_path(skill_path, skills_root) or not _contains_path(
        lite_path, skills_root
    ):
        raise ValueError(f"skill files escape skills root: {skill_name}")
    if not skill_path.is_file():
        raise ValueError(f"missing SKILL.md: {skill_name}")
    if not lite_path.is_file():
        raise ValueError(f"missing LITE.md: {skill_name}")
    return {
        "name": skill_name,
        "skill_path": str(skill_path),
        "lite_path": str(lite_path),
    }


def classify_mode(prompt: str, configured_modes: set[str] | None = None) -> str | None:
    """Legacy substring mode classifier retained only for backward compatibility.

    Deprecated: callers should use ``route_skills()`` or
    ``scripts.runtime.local_routing.select_mode()``, which enforce Unicode
    word-boundary matching and fail-closed abstention instead of legacy
    substring matching.
    """
    text = (prompt or "").strip().lower()
    if not text:
        return None
    configured = (
        {_normalise_mode(mode) for mode in configured_modes}
        if configured_modes is not None
        else None
    )

    def candidate(mode: str) -> str | None:
        return mode if configured is None or mode in configured else None

    def has(*terms: str) -> bool:
        return any(term in text for term in terms)

    # Specific game signals must win over generic build/create language.
    game_signal = has(
        "unity",
        "unreal engine",
        "unreal",
        "roblox",
        "godot",
        "phaser",
        "three.js",
        "threejs",
        "game",
        "gameplay",
        "video game",
        "level design",
    )
    if game_signal and (
        has("build", "create", "make", "develop", "prototype")
        or has("unity", "unreal", "roblox", "godot", "phaser", "three.js", "threejs")
    ):
        return candidate("game-build")

    # Visual concept/art-direction work is design, rather than generic build.
    if has(
        "concept art",
        "concept-artist",
        "visual concept",
        "art direction",
        "art-director",
        "moodboard",
        "visual style",
        "visual identity",
        "character design",
        "environment design",
        "illustration",
    ):
        return candidate("design")

    candidates = (
        ("full-build", ("full build", "build", "create", "scaffold", "new project")),
        ("feature", ("feature", "implement", "add functionality")),
        ("test", ("test", "qa", "coverage", "validation")),
        ("review", ("code review", "pull request", "review")),
        ("ship", ("ship", "release", "deploy")),
        ("architect", ("architecture", "architect", "design system")),
        ("document", ("documentation", "document", "readme")),
        ("research", ("research", "investigate")),
        ("optimize", ("optimize", "performance", "latency")),
        ("mobile", ("ios", "android", "mobile")),
        ("marketing", ("marketing", "campaign", "landing page")),
        ("ai-build", ("llm", "ai agent", "machine learning")),
        ("xr-build", ("xr", "ar", "vr", "mixed reality")),
        ("analyze", ("analyze", "analysis", "metrics")),
    )
    for mode, terms in candidates:
        if has(*terms):
            return candidate(mode)

    return None


def _resolve_skills_root(root: Path, override: str | Path | None) -> Path:
    """Separate consumer config from the installed package's skill catalog.

    An explicit override is host input, never prompt text. Retain the historical
    standalone project_root/skills layout when it exists; a package nested in a
    consumer (including a submodule) always uses its own skills by default.
    """
    package = Path(__file__).resolve().parents[2]
    if override is not None:
        candidate = Path(override).expanduser()
        if not candidate.is_absolute():
            candidate = root / candidate
    elif package != root and _contains_path(package, root):
        candidate = package / "skills"
    elif (root / "skills").exists() or _redirected_path(root / "skills"):
        candidate = root / "skills"
    else:
        candidate = package / "skills"
    if _redirected_path(candidate):
        raise ValueError("symlinked skills root is not allowed")
    candidate = candidate.resolve()
    if not candidate.is_dir():
        raise ValueError(f"missing skills root: {candidate}")
    return candidate


def _routing_fingerprint(
    root: Path,
    config: Path,
    document: dict,
    skills_root: Path,
    mode_map: dict,
    settings: dict,
) -> str:
    # No overlay contents are read. Changes in catalog metadata invalidate hits;
    # selected entries are revalidated even on a cache hit.
    names = {name for values in mode_map.values() for name in values}
    names.update(name for name in settings if not name.startswith("_"))
    if len(names) > 512 or any(not valid_name(name) for name in names):
        raise ValueError("invalid or oversized skill catalog (max 512)")
    catalog = []
    for name in sorted(names):
        for leaf in ("", "SKILL.md", "LITE.md"):
            path = skills_root / name / leaf
            try:
                st = path.lstat()
                stamp = (
                    st.st_mode,
                    st.st_size,
                    st.st_mtime_ns,
                    st.st_ctime_ns,
                    st.st_ino,
                )
            except FileNotFoundError:
                stamp = None
            catalog.append((name, leaf, stamp))
    policy = root / ".forgewright" / "execution-policy.yaml"
    policy_digest = None
    if policy.exists():
        with policy.open("rb") as handle:
            contents = handle.read(1024 * 1024 + 1)
        if len(contents) > 1024 * 1024:
            raise ValueError("routing policy fingerprint input exceeds 1 MiB")
        policy_digest = hashlib.sha256(contents).hexdigest()
    payload = [
        str(root),
        str(config),
        str(skills_root),
        document,
        catalog,
        policy_digest,
    ]
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def _allowed_modes(document: dict, mode_map: dict, allowed_modes) -> list[str]:
    policy = document.get("routing_policy", {})
    if not isinstance(policy, dict):
        raise ValueError("routing_policy must be an object")
    enabled = policy.get("enabled", True)
    if not isinstance(enabled, bool):
        raise ValueError("routing_policy.enabled must be a boolean")
    modes = list(mode_map)
    if "allowed_modes" in policy:
        allowed = validate_candidates(policy["allowed_modes"])
        modes = [mode for mode in modes if mode in allowed]
    if allowed_modes is not None:
        allowed = validate_candidates(allowed_modes)
        modes = [mode for mode in modes if mode in allowed]
    return modes if enabled else []


def infer_game_engine(prompt: str, project_root: Path) -> str | None:
    """Conservative engine choice across native and web game engines."""
    text = prompt[:8192].casefold()
    native_hints = set()
    # Guard bare English collocations ('visual unity', 'unreal visuals') from hijacking engine selection
    non_engine_unity = (
        r"(?:visual|artistic|design|thematic|color|colour|compositional)\s+unity"
    )
    non_engine_unreal = r"(?:looks?|feels?|seems?)\s+unreal|unreal\s+(?:visuals?|graphics|lighting|style)"
    cleaned_native = re.sub(non_engine_unity, " ", text)
    cleaned_native = re.sub(non_engine_unreal, " ", cleaned_native)
    if re.search(r"\bunity\b", cleaned_native):
        native_hints.add("unity")
    if re.search(r"\bunreal(?:\s+engine|\s*5)?\b|\bniagara\b", cleaned_native):
        native_hints.add("unreal")
    if re.search(r"\bgodot(?:\s*4)?\b|\bgdshader\b", cleaned_native):
        native_hints.add("godot")
    if re.search(r"\broblox\b", cleaned_native):
        native_hints.add("roblox")

    web_hints = set()
    if re.search(r"\bphaser\s*4\b", text):
        web_hints.add("phaser4")
    if re.search(r"\bphaser\s*3\b", text):
        web_hints.add("phaser3")
    if re.search(r"\bthree(?:\.js|js| js)\b", text):
        web_hints.add("threejs")
    if re.search(r"\bpixi(?:\.js|js| js)?\b", text):
        web_hints.add("pixijs")

    if len(web_hints) > 1:
        raise ValueError(
            "multiple web engines requested; select one scoped game engine"
        )
    all_hints = native_hints | web_hints
    if len(all_hints) == 1:
        return all_hints.pop()
    if len(all_hints) > 1:
        return None

    # Workspace-grounded native engine detection (only when prompt has no explicit engine).
    if (project_root / "project.godot").is_file():
        return "godot"
    if (project_root / "ProjectSettings").is_dir():
        return "unity"
    if any(project_root.glob("*.uproject")):
        return "unreal"
    if (project_root / "default.project.json").is_file():
        return "roblox"

    if not re.search(r"\b(phaser|pixi|2d|3d)\b", text):
        return None
    package = project_root / "package.json"
    dependencies = set()
    phaser_versions = []
    if package.is_file():
        with package.open(encoding="utf-8") as handle:
            data = handle.read(1024 * 1024 + 1)
        if len(data) > 1024 * 1024:
            raise ValueError("game project package exceeds 1 MiB")
        package_data = json.loads(data)
        if not isinstance(package_data, dict):
            raise ValueError("game project package must be an object")
        for key in ("dependencies", "devDependencies"):
            entries = package_data.get(key, {})
            if not isinstance(entries, dict):
                raise ValueError("game project dependencies must be an object")
            dependencies.update(entries)
            if "phaser" in entries:
                # Do not let devDependencies overwrite a different production pin.
                version = entries["phaser"]
                match = re.fullmatch(
                    r"[~^]?v?([34])\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?",
                    version.strip() if isinstance(version, str) else "",
                )
                if not match:
                    raise ValueError(
                        "existing Phaser version needs an exact, caret or tilde semver pin; "
                        "ground other ranges/tags/URLs before engine selection"
                    )
                phaser_versions.append(match.group(1))
    web_deps = dependencies.intersection({"phaser", "three", "pixi.js"})
    if len(web_deps) > 1:
        raise ValueError("hybrid game project needs an explicit engine selector")
    if "phaser" in dependencies:
        if len(set(phaser_versions)) != 1:
            raise ValueError(
                "conflicting Phaser majors need an explicit engine selector"
            )
        return "phaser" + phaser_versions[0]
    if "three" in dependencies:
        return "threejs"
    if "pixi.js" in dependencies:
        return "pixijs"
    return "threejs" if re.search(r"\b3d\b", text) else "phaser4"


def _load_routing_inputs(
    root: Path,
    config: Path,
    skills_root: str | Path | None,
    allowed_modes: list[str] | None,
    cache: ExactRoutingCache | None,
    game_engine: str | None,
) -> dict[str, Any]:
    with config.open("r", encoding="utf-8") as handle:
        raw = handle.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise ValueError("skills config exceeds 1 MiB")
        document = json.loads(raw)
    if not isinstance(document, dict):
        raise ValueError("config root must be an object")
    mode_map = _mode_skill_map(document)
    settings = _skill_settings(document)
    if len(settings) > 512:
        raise ValueError("skills settings exceeds 512 entries")
    for name, value in settings.items():
        if not name.startswith("_"):
            if not valid_name(name):
                raise ValueError("invalid skill name or path escapes skills root")
            _enabled_value(value, name)
    resolved_skills_root = _resolve_skills_root(root, skills_root)
    if game_engine is not None and game_engine not in GAME_ENGINES:
        raise ValueError("unknown game engine selector")
    candidates = _allowed_modes(document, mode_map, allowed_modes)
    fingerprint = (
        _routing_fingerprint(
            root, config, document, resolved_skills_root, mode_map, settings
        )
        + ":"
        + str(game_engine)
        if cache is not None
        else "uncached"
    )
    cap, description_budget = _context_budget(document)
    return {
        "document": document,
        "mode_map": mode_map,
        "settings": settings,
        "skills_root": resolved_skills_root,
        "candidates": candidates,
        "fingerprint": fingerprint,
        "cap": cap,
        "description_budget": description_budget,
    }


def _select_mode_and_names(
    *,
    prompt: str,
    mode: str | None,
    requested_mode: str | None,
    root: Path,
    cache: ExactRoutingCache | None,
    inputs: dict[str, Any],
) -> tuple[str | None, str, dict[str, Any], list[str] | None, str | None]:
    document = inputs["document"]
    mode_map = inputs["mode_map"]
    settings = inputs["settings"]
    skills_root = inputs["skills_root"]
    candidates = inputs["candidates"]
    auto_detect = document.get("auto_detect", True)
    if not isinstance(auto_detect, bool):
        raise ValueError("auto_detect must be a boolean")

    decision = select_mode(
        prompt=prompt if auto_detect else "",
        candidates=candidates,
        project_root=root,
        fingerprint=inputs["fingerprint"],
        explicit=requested_mode,
        cache=cache,
    )
    selected_mode = decision["mode"]
    selected_source = decision["source"]
    if (
        (
            selected_mode is None
            or (selected_mode == "marketing" and requests_unslop_design(prompt))
        )
        and mode is None
        and auto_detect
        and decision.get("reason") != "uncertain-or-policy-language"
        and (requests_motion_director(prompt) or requests_unslop_design(prompt))
        and "design" in candidates
    ):
        unslop_only = requests_unslop_design(prompt) and not requests_motion_director(
            prompt
        )
        selected_mode = "design"
        selected_source = "local-rules"
        decision = dict(
            decision,
            status="selected",
            mode="design",
            source="local-rules",
            rule_score=max(int(decision.get("rule_score", 0)), 1),
            reason="unslop-design-intent" if unslop_only else "motion-design-intent",
        )

    if selected_mode is None:
        force_names = [
            name
            for name, value in settings.items()
            if isinstance(name, str)
            and not name.startswith("_")
            and _enabled_value(value, name) == "true"
        ]
        if force_names:
            selected_source = "explicit"
            decision = dict(decision, source="explicit", reason="host-forced-skills")
        return selected_mode, selected_source, decision, force_names, None

    if selected_mode not in mode_map:
        message = (
            f"unknown explicit mode: {selected_mode}"
            if mode is not None
            else f"classified mode is not configured: {selected_mode}"
        )
        return selected_mode, selected_source, decision, None, message

    selected_names = list(mode_map[selected_mode])
    if (
        auto_detect
        and (selected_mode == "design" or requests_unslop_design(prompt))
        and "unslop" not in selected_names
        and (skills_root / "unslop" / "SKILL.md").is_file()
        and _enabled_value(settings.get("unslop", {}), "unslop") != "false"
    ):
        selected_names.append("unslop")
    if (
        auto_detect
        and requests_motion_director(prompt)
        and "motion-director" not in selected_names
        and _enabled_value(settings.get("motion-director", {}), "motion-director")
        != "false"
    ):
        selected_names.append("motion-director")
    for name, value in settings.items():
        if not isinstance(name, str):
            raise ValueError("skills contains a non-string skill name")
        if name.startswith("_"):
            continue
        enabled = _enabled_value(value, name)
        if enabled == "false":
            selected_names = [item for item in selected_names if item != name]
        elif enabled == "true" and name not in selected_names:
            selected_names.append(name)
    return selected_mode, selected_source, decision, selected_names, None


def _apply_game_engine_selection(
    *,
    prompt: str,
    root: Path,
    selected_mode: str | None,
    auto_detect: bool,
    document: dict[str, Any],
    settings: dict[str, Any],
    selected_names: list[str],
    game_engine: str | None,
    skills_root: Path,
) -> tuple[list[str], str | None]:
    engine_auto = document.get("auto_detect_rules", {}).get(
        "game_engine_routing", False
    )
    if not isinstance(engine_auto, bool):
        return selected_names, "game_engine_routing must be a boolean"
    if (
        game_engine is None
        and selected_mode == "game-build"
        and auto_detect
        and engine_auto
    ):
        try:
            game_engine = infer_game_engine(prompt, root)
        except (OSError, ValueError, UnicodeError) as error:
            return selected_names, str(error)
    if game_engine is None:
        if selected_mode == "game-build" and auto_detect and engine_auto:
            ordered = [
                name
                for name in selected_names
                if (name not in ENGINE_SKILLS and name not in ALL_COMPANION_SKILLS)
                or _enabled_value(settings.get(name, {}), name) == "true"
            ]
            art_index = next(
                (i for i, name in enumerate(ordered) if name == "art-director"), -1
            )
            insertion = art_index + 1 if art_index >= 0 else len(ordered)
            for common in ("game-engineer", "ui-designer"):
                if common in ordered:
                    ordered.remove(common)
                    ordered.insert(insertion, common)
                    insertion += 1
            return ordered, None
        return selected_names, None
    if selected_mode != "game-build":
        return selected_names, "game engine selector requires game-build mode"
    specialist = GAME_ENGINES[game_engine]
    if _enabled_value(settings.get(specialist, {}), specialist) == "false":
        return selected_names, f"selected game specialist is disabled: {specialist}"
    matching_companions = ENGINE_COMPANION_SKILLS.get(game_engine, ())
    ordered = [
        name
        for name in selected_names
        if (name not in ENGINE_SKILLS and name not in ALL_COMPANION_SKILLS)
        or name == specialist
        or name in matching_companions
        or _enabled_value(settings.get(name, {}), name) == "true"
    ]
    if specialist not in ordered:
        ordered.append(specialist)
    ordered.remove(specialist)
    art_index = next(
        (i for i, name in enumerate(ordered) if name == "art-director"), -1
    )
    ordered.insert(art_index + 1 if art_index >= 0 else len(ordered), specialist)
    insertion = ordered.index(specialist) + 1
    for companion in matching_companions:
        if _enabled_value(settings.get(companion, {}), companion) == "false":
            continue
        if not (
            (skills_root / companion / "SKILL.md").is_file()
            and (skills_root / companion / "LITE.md").is_file()
        ):
            continue
        if companion in ordered:
            ordered.remove(companion)
        ordered.insert(insertion, companion)
        insertion += 1
    common_order = (
        ("ui-designer", "game-engineer")
        if game_engine == "threejs"
        else ("game-engineer", "ui-designer")
    )
    for common in common_order:
        if common == specialist:
            continue
        if common in ordered:
            ordered.remove(common)
            ordered.insert(insertion, common)
            insertion += 1
    return ordered, None


def _verify_and_order_skills(
    *,
    selected_names: list[str],
    selected_mode: str | None,
    prompt: str,
    auto_detect: bool,
    settings: dict[str, Any],
    skills_root: Path,
) -> list[dict[str, str]]:
    verified: list[dict[str, str]] = []
    seen: set[str] = set()
    for name in selected_names:
        if name in seen:
            continue
        seen.add(name)
        enabled = (
            "auto" if name not in settings else _enabled_value(settings[name], name)
        )
        if enabled == "false":
            continue
        verified_skill = _verified_skill(name, skills_root=skills_root)
        if (
            name == "game-asset-vfx"
            and enabled != "true"
            and auto_detect
            and excludes_game_vfx(prompt)
        ):
            continue
        if (
            name == "animation-engineer"
            and enabled != "true"
            and auto_detect
            and not requests_game_animation(prompt)
        ):
            continue
        if (
            name == "unslop"
            and selected_mode != "design"
            and enabled != "true"
            and auto_detect
            and not requests_unslop_design(prompt)
        ):
            continue
        if (
            name == "motion-director"
            and enabled != "true"
            and auto_detect
            and not requests_motion_director(prompt)
        ):
            continue
        verified.append(verified_skill)

    if auto_detect and requests_game_vfx(prompt):
        vfx = next(
            (skill for skill in verified if skill["name"] == "game-asset-vfx"), None
        )
        if vfx is not None:
            verified.remove(vfx)
            art_index = next(
                (
                    i
                    for i, skill in enumerate(verified)
                    if skill["name"] == "art-director"
                ),
                -1,
            )
            verified.insert(art_index + 1, vfx)
    if auto_detect and requests_game_animation(prompt):
        anim = next(
            (skill for skill in verified if skill["name"] == "animation-engineer"), None
        )
        if anim is not None:
            verified.remove(anim)
            anchor = next(
                (
                    i
                    for i, skill in enumerate(verified)
                    if skill["name"] == "game-asset-vfx"
                ),
                None,
            )
            if anchor is None or not requests_game_vfx(prompt):
                anchor = next(
                    (
                        i
                        for i, skill in enumerate(verified)
                        if skill["name"] == "art-director"
                    ),
                    -1,
                )
            verified.insert(anchor + 1, anim)
    if auto_detect:
        boosted_anchors = [
            skill["name"]
            for skill in verified
            if skill["name"] == "art-director"
            or (skill["name"] == "game-asset-vfx" and requests_game_vfx(prompt))
            or (
                skill["name"] == "animation-engineer"
                and requests_game_animation(prompt)
            )
        ]
        boost_specs = (
            ("level-designer", requests_level_designer),
            ("narrative-designer", requests_narrative_designer),
            ("game-audio-engineer", requests_game_audio),
            ("technical-artist", requests_technical_artist),
            ("vision-review", requests_vision_review),
        )
        for skill_name, predicate in boost_specs:
            if not predicate(prompt):
                continue
            target = next(
                (skill for skill in verified if skill["name"] == skill_name), None
            )
            if target is None:
                continue
            verified.remove(target)
            anchor = -1
            for anchor_name in reversed(boosted_anchors):
                found = next(
                    (
                        i
                        for i, skill in enumerate(verified)
                        if skill["name"] == anchor_name
                    ),
                    None,
                )
                if found is not None:
                    anchor = found
                    break
            verified.insert(anchor + 1, target)
            boosted_anchors.append(skill_name)
    return verified


def _apply_context_budget(
    verified: list[dict[str, str]], cap: int, description_budget: int
) -> tuple[list[dict[str, Any]], int, list[str]]:
    capped = verified[:cap] if cap else []
    loaded: list[dict[str, Any]] = []
    estimated_used = 0
    estimates = [_estimate_overlay_tokens(skill) for skill in capped]
    for skill, estimated_tokens in zip(capped, estimates):
        if (
            description_budget == 0
            or estimated_used + estimated_tokens > description_budget
        ):
            break
        enriched = dict(skill)
        enriched["estimated_tokens"] = estimated_tokens
        loaded.append(enriched)
        estimated_used += estimated_tokens
    loaded_names = {skill["name"] for skill in loaded}
    deferred_names = [
        skill["name"] for skill in verified if skill["name"] not in loaded_names
    ]
    return loaded, estimated_used, deferred_names


def route_skills(
    *,
    prompt: str = "",
    mode: str | None = None,
    config_path: str | Path | None = None,
    project_root: str | Path | None = None,
    skills_root: str | Path | None = None,
    allowed_modes: list[str] | None = None,
    cache: ExactRoutingCache | None = None,
    game_engine: str | None = None,
) -> dict[str, Any]:
    """Return verified, ordered skill overlays from the local project config."""
    source = "explicit" if mode is not None else "local-rules"
    requested_mode = _normalise_mode(mode) if mode is not None else None
    root = Path(project_root or Path.cwd()).expanduser()
    try:
        if _redirected_path(root):
            raise ValueError("symlinked skills root is not allowed")
        root = root.resolve()
    except (OSError, ValueError) as error:
        return _result(
            status="error", mode=requested_mode, source=source, errors=[str(error)]
        )

    config = (
        Path(config_path or root / ".forgewright" / "skills-config.json")
        .expanduser()
        .resolve()
    )
    if not config.is_file():
        return _result(
            status="error",
            mode=requested_mode,
            source=source,
            errors=[f"missing config: {config}"],
        )
    try:
        inputs = _load_routing_inputs(
            root, config, skills_root, allowed_modes, cache, game_engine
        )
    except (OSError, UnicodeError, ValueError) as error:
        return _result(
            status="error", mode=requested_mode, source=source, errors=[str(error)]
        )

    selected_mode: str | None = None
    selected_source = source
    try:
        (
            selected_mode,
            selected_source,
            decision,
            selected_names,
            mode_error,
        ) = _select_mode_and_names(
            prompt=prompt,
            mode=mode,
            requested_mode=requested_mode,
            root=root,
            cache=cache,
            inputs=inputs,
        )
    except ValueError as error:
        return _result(
            status="error",
            mode=selected_mode,
            source=selected_source,
            errors=[str(error)],
        )
    if mode_error is not None or selected_names is None:
        return _result(
            status="error",
            mode=selected_mode,
            source=selected_source,
            errors=[mode_error or "mode selection failed"],
        )

    auto_detect = inputs["document"].get("auto_detect", True)
    selected_names, engine_error = _apply_game_engine_selection(
        prompt=prompt,
        root=root,
        selected_mode=selected_mode,
        auto_detect=auto_detect,
        document=inputs["document"],
        settings=inputs["settings"],
        selected_names=selected_names,
        game_engine=game_engine,
        skills_root=inputs["skills_root"],
    )
    if engine_error is not None:
        return _result(
            status="error",
            mode=selected_mode,
            source=selected_source,
            errors=[engine_error],
        )

    try:
        verified = _verify_and_order_skills(
            selected_names=selected_names,
            selected_mode=selected_mode,
            prompt=prompt,
            auto_detect=auto_detect,
            settings=inputs["settings"],
            skills_root=inputs["skills_root"],
        )
        loaded, estimated_used, deferred_names = _apply_context_budget(
            verified, inputs["cap"], inputs["description_budget"]
        )
    except (OSError, UnicodeError, ValueError) as error:
        return _result(
            status="error",
            mode=selected_mode,
            source=selected_source,
            errors=[str(error)],
        )

    return _result(
        status="ok",
        mode=selected_mode,
        source=selected_source,
        skills=loaded,
        routing=decision,
        context_budget={
            "limit": inputs["description_budget"],
            "estimated_used": estimated_used,
            "estimator": "utf8_bytes_div_4_ceil",
            "deferred_skills": deferred_names,
            "deferred_count": len(deferred_names),
        },
    )


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prompt")
    parser.add_argument("--mode")
    parser.add_argument("--config")
    parser.add_argument("--game-engine", choices=sorted(GAME_ENGINES))
    parser.add_argument(
        "--skills-root", help="Explicit host-owned skill catalog override"
    )
    parser.add_argument("--project-root", default=str(Path.cwd()))
    args = parser.parse_args(argv)
    if args.prompt is None and args.mode is None:
        raise ValueError("one of --prompt or --mode is required")
    return args


def main(argv: list[str] | None = None) -> int:
    try:
        args = _parse_args(sys.argv[1:] if argv is None else argv)
        output = route_skills(
            prompt=args.prompt or "",
            mode=args.mode,
            config_path=args.config,
            project_root=args.project_root,
            skills_root=args.skills_root,
            game_engine=args.game_engine,
        )
    except Exception as error:  # Keep CLI output structured even for bad input.
        output = _result(status="error", mode=None, source="cli", errors=[str(error)])
    print(json.dumps(output, ensure_ascii=False, sort_keys=True))
    return 0 if output["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
