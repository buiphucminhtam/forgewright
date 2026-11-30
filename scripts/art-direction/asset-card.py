#!/usr/bin/env python3
"""Per-asset production stage gates for the Game Art Production Pipeline.

An Asset Card (game-asset-card/v1) records which production stage a single
character, environment, prop or VFX asset is in, and an append-only list of
gate receipts. A stage advances only when its gate carries the evidence kinds
the track requires for the card's quality tier; evidence files are hashed so a
later edit makes the receipt stale. This tool checks process evidence; it never
certifies aesthetic quality.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
TRACKS_PATH = (
    ROOT
    / "skills"
    / "art-director"
    / "contracts"
    / "game-art-production-tracks.v1.json"
)
CARD_SCHEMA_PATH = ROOT / "schemas" / "game-asset-card.schema.json"
CARD_SCHEMA_VERSION = "game-asset-card/v1"
TRACKS_SCHEMA_VERSION = "game-art-production-tracks/v1"
TIERS = ("prototype", "slice", "production")
VERDICTS = ("PASS", "CONCERNS", "FAIL", "N/A")
ASSET_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]*$")


class CardError(ValueError):
    """Raised when a card cannot be created or advanced safely."""


# ---------------------------------------------------------------- io helpers


def read_json(path: Path, label: str) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError, RecursionError) as error:
        # JSONDecodeError is a ValueError; RecursionError covers deep nesting.
        raise CardError(f"{label} is not valid JSON: {error}") from error


def canonical_hash(value: Any) -> str:
    try:
        payload = json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
    except (UnicodeError, ValueError, RecursionError) as error:
        raise CardError(f"cannot hash contract: {error}") from error
    return hashlib.sha256(payload).hexdigest()


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError as error:
        raise CardError(f"cannot read evidence {path}: {error}") from error
    return digest.hexdigest()


def atomic_write_json(path: Path, value: dict[str, Any]) -> None:
    temporary: Path | None = None
    try:
        payload = (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode(
            "utf-8"
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, name = tempfile.mkstemp(dir=path.parent)
        temporary = Path(name)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except (OSError, UnicodeError, ValueError, RecursionError) as error:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        raise CardError(f"cannot write {path}: {error}") from error


def emit(value: dict[str, Any]) -> None:
    print(json.dumps(value, indent=2, sort_keys=True))


# ------------------------------------------------------------- track model


def rank(tier: str) -> int:
    return TIERS.index(tier)


def load_tracks(path: Path = TRACKS_PATH) -> dict[str, Any]:
    tracks = read_json(path, "production tracks")
    if not isinstance(tracks, dict) or (
        tracks.get("schema_version") != TRACKS_SCHEMA_VERSION
    ):
        raise CardError(f"production tracks must be {TRACKS_SCHEMA_VERSION}")
    for track_name, track in tracks.get("tracks", {}).items():
        seen: set[str] = set()
        stages = track.get("stages", [])
        if not stages or stages[-1].get("id") != "lock":
            raise CardError(f"track {track_name} must end with a lock stage")
        for stage in stages:
            stage_id = stage.get("id")
            if not stage_id or stage_id in seen:
                raise CardError(f"track {track_name} has a bad stage id {stage_id!r}")
            seen.add(stage_id)
            if stage.get("min_tier") not in TIERS:
                raise CardError(f"stage {track_name}/{stage_id} has a bad min_tier")
            for item in stage.get("evidence", []):
                if item.get("min_tier") not in TIERS:
                    raise CardError(
                        f"evidence {track_name}/{stage_id}/{item.get('kind')} "
                        "has a bad min_tier"
                    )
    return tracks


def track_stages(tracks: dict[str, Any], track: str) -> list[dict[str, Any]]:
    try:
        return tracks["tracks"][track]["stages"]
    except KeyError as error:
        raise CardError(f"unknown track: {track}") from error


def applicable_stages(
    tracks: dict[str, Any], track: str, tier: str
) -> list[dict[str, Any]]:
    return [s for s in track_stages(tracks, track) if rank(s["min_tier"]) <= rank(tier)]


def required_kinds(stage: dict[str, Any], tier: str, representation: str) -> list[str]:
    kinds: list[str] = []
    for item in stage.get("evidence", []):
        if rank(item["min_tier"]) > rank(tier):
            continue
        reps = item.get("representations")
        if reps and representation not in reps:
            continue
        kinds.append(item["kind"])
    return kinds


def gate_satisfies(gate: dict[str, Any], tier: str, required: list[str]) -> bool:
    if rank(gate["tier"]) < rank(tier):
        # A lower-tier PASS carries over after promotion only when it already
        # holds every evidence kind the higher tier requires.
        held = {item["kind"] for item in gate["evidence"]}
        return gate["verdict"] == "PASS" and set(required) <= held
    if gate["verdict"] in ("PASS", "N/A"):
        return True
    if gate["verdict"] == "CONCERNS":
        concerns = gate.get("concerns") or []
        return bool(concerns) and all(c.get("accepted_by") for c in concerns)
    return False


def lock_bound(gate: dict[str, Any], card: dict[str, Any]) -> bool:
    """A lock holds only for the tier and contract it was recorded against.

    Any promotion therefore reopens the lock stage, so the registered
    inventory version always postdates the work of the current tier.
    """
    return (
        gate["tier"] == card["quality_tier"]
        and gate.get("contract_sha256") == card["contract_sha256"]
    )


def latest_gates(card: dict[str, Any]) -> dict[str, dict[str, Any]]:
    latest: dict[str, dict[str, Any]] = {}
    for gate in card["gates"]:
        latest[gate["stage"]] = gate
    return latest


def compute_position(
    tracks: dict[str, Any], card: dict[str, Any]
) -> tuple[str, bool, list[str]]:
    """Return (current stage, locked, applicable stages still unsatisfied).

    Stages must be satisfied in order: the first unsatisfied applicable stage
    is current even when a later stage holds an older receipt.
    """
    latest = latest_gates(card)
    tier = card["quality_tier"]
    remaining: list[str] = []
    for stage in applicable_stages(tracks, card["track"], tier):
        gate = latest.get(stage["id"])
        required = required_kinds(stage, tier, card["representation"])
        if remaining or gate is None or not gate_satisfies(gate, tier, required):
            remaining.append(stage["id"])
        elif stage["id"] == "lock" and not lock_bound(gate, card):
            remaining.append(stage["id"])
    if not remaining:
        return "lock", True, []
    return remaining[0], False, remaining


# ------------------------------------------------------------- validation


def schema_errors(card: Any) -> list[str]:
    schema = read_json(CARD_SCHEMA_PATH, "asset card schema")
    try:
        import jsonschema
    except ImportError:  # pragma: no cover - exercised only without jsonschema
        required = schema["required"]
        if not isinstance(card, dict):
            return ["$: expected object"]
        return [
            f"$: missing required property '{k}'" for k in required if k not in card
        ]
    validator = jsonschema.Draft202012Validator(schema)
    try:
        return [
            f"{'.'.join(str(p) for p in error.path) or '$'}: {shorten(error.message)}"
            for error in sorted(
                validator.iter_errors(card), key=lambda e: list(map(str, e.path))
            )
        ]
    except RecursionError as error:
        raise CardError("asset card is nested too deeply to validate") from error


def shorten(text: str, limit: int = 200) -> str:
    return text if len(text) <= limit else f"{text[:limit]}... ({len(text)} chars)"


def check_card(card: Any, tracks: dict[str, Any]) -> None:
    errors = schema_errors(card)
    if errors:
        raise CardError("asset card failed schema: " + "; ".join(errors))
    try:
        # Lone surrogates (hand edits, non-UTF-8 argv) pass the schema but
        # cannot be written back as UTF-8.
        json.dumps(card, ensure_ascii=False).encode("utf-8")
    except UnicodeError as error:
        raise CardError(f"asset card holds text that is not valid UTF-8: {error}")
    stage_ids = {s["id"] for s in track_stages(tracks, card["track"])}
    for gate in card["gates"]:
        if gate["stage"] not in stage_ids:
            raise CardError(f"gate references unknown stage {gate['stage']!r}")
    if card["placeholder"] != (card["quality_tier"] == "prototype"):
        raise CardError("placeholder must be true exactly for the prototype tier")
    if card["quality_tier"] != "prototype" and card["contract_sha256"] is None:
        raise CardError("tiers above prototype require contract_sha256")


def load_card(path: Path, tracks: dict[str, Any]) -> dict[str, Any]:
    card = read_json(path, "asset card")
    check_card(card, tracks)
    return card


def save_card(path: Path, card: dict[str, Any], tracks: dict[str, Any]) -> None:
    """Validate before writing so a command can never leave an unreadable card."""
    check_card(card, tracks)
    atomic_write_json(path, card)


def contract_sha(path: Path) -> str:
    contract = read_json(path, "game art contract")
    if not isinstance(contract, dict) or contract.get("schema_version") != (
        "game-art-contract/v2"
    ):
        raise CardError("contract must be a game-art-contract/v2 document")
    return canonical_hash(contract)


def resolve_evidence(root: Path, raw: str) -> tuple[str, str, Path]:
    kind, sep, path_text = raw.partition("=")
    if not sep or not kind or not path_text:
        raise CardError(f"evidence must be kind=path, got {raw!r}")
    root_resolved = root.resolve()
    candidate = Path(path_text)
    if not candidate.is_absolute():
        candidate = root_resolved / candidate
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as error:
        raise CardError(f"evidence file not found: {path_text}") from error
    if not resolved.is_file():
        raise CardError(f"evidence must be a file: {path_text}")
    try:
        relative = resolved.relative_to(root_resolved)
    except ValueError as error:
        raise CardError(f"evidence must live under --root: {path_text}") from error
    return kind, relative.as_posix(), resolved


def check_inventory(path: Path, card: dict[str, Any]) -> None:
    if card["contract_sha256"] is None:
        raise CardError("inventory binding needs a card bound to a contract")
    inventory = read_json(path, "asset inventory")
    if not isinstance(inventory, dict) or inventory.get("schema_version") != (
        "game-art-inventory/v1"
    ):
        raise CardError("inventory evidence must be a game-art-inventory/v1 document")
    assets = inventory.get("assets")
    if not isinstance(assets, list):
        raise CardError("inventory assets must be a list")
    matches = [
        a
        for a in assets
        if isinstance(a, dict) and a.get("asset_id") == card["asset_id"]
    ]
    if len(matches) > 1:
        raise CardError(f"inventory lists {card['asset_id']} more than once")
    entry = matches[0] if matches else None
    versions = entry.get("versions") if entry is not None else None
    if not isinstance(versions, list) or not versions:
        raise CardError(f"inventory has no registered version of {card['asset_id']}")
    latest = versions[-1]
    if not isinstance(latest, dict) or not isinstance(
        latest.get("contract_sha256"), str
    ):
        raise CardError("latest inventory version has no contract_sha256")
    if latest["contract_sha256"] != card["contract_sha256"]:
        raise CardError(
            "latest inventory version was registered against a different contract"
        )


# ---------------------------------------------------------------- commands


def command_init(args: argparse.Namespace) -> int:
    tracks = load_tracks()
    if args.card.exists():
        raise CardError(f"refusing to overwrite existing card: {args.card}")
    if not ASSET_ID_RE.fullmatch(args.asset_id):
        raise CardError("asset id must be <asset_type>/<name>")
    track = tracks["tracks"].get(args.track)
    if track is None:
        raise CardError(f"unknown track: {args.track}")
    if args.representation not in track["representations"]:
        raise CardError(f"track {args.track} does not support {args.representation}")
    sha = contract_sha(args.contract) if args.contract else None
    if args.tier != "prototype" and sha is None:
        raise CardError("tiers above prototype require --contract")
    card: dict[str, Any] = {
        "schema_version": CARD_SCHEMA_VERSION,
        "asset_id": args.asset_id,
        "track": args.track,
        "representation": args.representation,
        "quality_tier": args.tier,
        "placeholder": args.tier == "prototype",
        "contract_sha256": sha,
        "stage": "",
        "locked": False,
        "gates": [],
    }
    card["stage"], card["locked"], _ = compute_position(tracks, card)
    save_card(args.card, card, tracks)
    emit({"status": "created", "asset_id": card["asset_id"], "stage": card["stage"]})
    return 0


def command_advance(args: argparse.Namespace) -> int:
    tracks = load_tracks()
    card = load_card(args.card, tracks)
    stage_now, locked, _ = compute_position(tracks, card)
    if locked:
        raise CardError(f"{card['asset_id']} is locked; promote it to reopen stages")
    if not args.reviewer.strip():
        raise CardError("--reviewer must name who reviewed the gate")
    if args.stage != stage_now:
        raise CardError(f"current stage is {stage_now!r}, not {args.stage!r}")
    stage = next(
        s for s in track_stages(tracks, card["track"]) if s["id"] == args.stage
    )
    tier = card["quality_tier"]
    allowed_kinds = {item["kind"] for item in stage.get("evidence", [])}

    evidence: list[dict[str, str]] = []
    resolved_by_kind: dict[str, list[Path]] = {}
    for raw in args.evidence or []:
        kind, relative, resolved = resolve_evidence(args.root, raw)
        if kind not in allowed_kinds:
            raise CardError(
                f"stage {args.stage} has no evidence kind {kind!r}; "
                f"expected one of {sorted(allowed_kinds)}"
            )
        evidence.append({"kind": kind, "path": relative, "sha256": file_hash(resolved)})
        resolved_by_kind.setdefault(kind, []).append(resolved)

    concerns: list[dict[str, str]] = []
    for raw in args.concern or []:
        parts = [part.strip() for part in raw.split("|")]
        if len(parts) != 3 or not all(parts):
            raise CardError("concern must be 'risk|owner|accepted_by'")
        concerns.append({"risk": parts[0], "owner": parts[1], "accepted_by": parts[2]})

    if args.verdict == "N/A":
        if not stage.get("na_allowed"):
            raise CardError(f"stage {args.stage} cannot be marked N/A")
        if not (args.rationale or "").strip():
            raise CardError("N/A requires --rationale")
    if args.verdict == "CONCERNS" and not concerns:
        raise CardError("CONCERNS requires at least one --concern")
    if args.verdict in ("PASS", "CONCERNS"):
        missing = [
            k
            for k in required_kinds(stage, tier, card["representation"])
            if k not in resolved_by_kind
        ]
        if missing:
            raise CardError(
                f"stage {args.stage} at tier {tier} is missing evidence: {missing}"
            )
        for inventory_path in resolved_by_kind.get("inventory", []):
            check_inventory(inventory_path, card)

    gate: dict[str, Any] = {
        "stage": args.stage,
        "tier": tier,
        "verdict": args.verdict,
        "reviewer": args.reviewer.strip(),
        "evidence": evidence,
        "contract_sha256": card["contract_sha256"],
    }
    if args.rationale:
        gate["rationale"] = args.rationale
    if concerns:
        gate["concerns"] = concerns
    card["gates"].append(gate)
    card["stage"], card["locked"], remaining = compute_position(tracks, card)
    save_card(args.card, card, tracks)
    emit(
        {
            "status": "recorded",
            "verdict": args.verdict,
            "stage": card["stage"],
            "locked": card["locked"],
            "remaining": remaining,
        }
    )
    return 0


def command_promote(args: argparse.Namespace) -> int:
    tracks = load_tracks()
    card = load_card(args.card, tracks)
    if rank(args.tier) <= rank(card["quality_tier"]):
        raise CardError("promote only raises the tier; record a new card to demote")
    if args.contract:
        card["contract_sha256"] = contract_sha(args.contract)
    if card["contract_sha256"] is None:
        raise CardError("tiers above prototype require --contract")
    card["quality_tier"] = args.tier
    card["placeholder"] = False
    card["stage"], card["locked"], remaining = compute_position(tracks, card)
    save_card(args.card, card, tracks)
    emit(
        {
            "status": "promoted",
            "tier": args.tier,
            "stage": card["stage"],
            "remaining": remaining,
        }
    )
    return 0


def evidence_report(card: dict[str, Any], root: Path) -> list[dict[str, str]]:
    stale: list[dict[str, str]] = []
    for gate in latest_gates(card).values():
        for item in gate["evidence"]:
            try:
                path = (root / item["path"]).resolve()
            except (OSError, ValueError):
                stale.append(
                    {
                        "stage": gate["stage"],
                        "path": item["path"],
                        "reason": "invalid path",
                    }
                )
                continue
            if not path.is_relative_to(root):
                stale.append(
                    {
                        "stage": gate["stage"],
                        "path": item["path"],
                        "reason": "outside root",
                    }
                )
            elif not path.is_file():
                stale.append(
                    {"stage": gate["stage"], "path": item["path"], "reason": "missing"}
                )
            elif file_hash(path) != item["sha256"]:
                stale.append(
                    {"stage": gate["stage"], "path": item["path"], "reason": "changed"}
                )
    return stale


def command_status(args: argparse.Namespace) -> int:
    tracks = load_tracks()
    card = load_card(args.card, tracks)
    stage_now, locked, remaining = compute_position(tracks, card)
    next_kinds: list[str] = []
    if not locked:
        stage = next(
            s for s in track_stages(tracks, card["track"]) if s["id"] == stage_now
        )
        next_kinds = required_kinds(stage, card["quality_tier"], card["representation"])
    emit(
        {
            "asset_id": card["asset_id"],
            "track": card["track"],
            "tier": card["quality_tier"],
            "stage": stage_now,
            "locked": locked,
            "remaining": remaining,
            "next_required_evidence": next_kinds,
            "stale_evidence": evidence_report(card, args.root.resolve()),
        }
    )
    return 0


def command_verify(args: argparse.Namespace) -> int:
    tracks = load_tracks()
    card = load_card(args.card, tracks)
    problems: list[str] = []
    stage_now, locked, _ = compute_position(tracks, card)
    if (card["stage"], card["locked"]) != (stage_now, locked):
        problems.append(
            f"stored position {card['stage']}/{card['locked']} "
            f"does not match gates {stage_now}/{locked}"
        )
    for item in evidence_report(card, args.root.resolve()):
        problems.append(f"{item['stage']}: evidence {item['path']} {item['reason']}")
    if args.contract and card["contract_sha256"] != contract_sha(args.contract):
        problems.append("approved contract changed since the card was bound")
    lock_gate = latest_gates(card).get("lock")
    if locked and lock_gate is not None:
        root = args.root.resolve()
        for item in lock_gate["evidence"]:
            try:
                path = (root / item["path"]).resolve()
            except (OSError, ValueError):
                continue  # already reported by evidence_report
            if (
                item["kind"] == "inventory"
                and path.is_file()
                and path.is_relative_to(root)
            ):
                try:
                    check_inventory(path, card)
                except CardError as error:
                    problems.append(f"lock: {error}")
    emit({"asset_id": card["asset_id"], "ok": not problems, "problems": problems})
    return 0 if not problems else 1


# ------------------------------------------------------------------ parser


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    init = sub.add_parser("init", help="create a new asset card")
    init.add_argument("--card", type=Path, required=True)
    init.add_argument("--asset-id", required=True)
    init.add_argument("--track", required=True)
    init.add_argument("--representation", choices=("2d", "3d"), required=True)
    init.add_argument("--tier", choices=TIERS, required=True)
    init.add_argument("--contract", type=Path)
    init.set_defaults(handler=command_init)

    advance = sub.add_parser("advance", help="record a gate for the current stage")
    advance.add_argument("--card", type=Path, required=True)
    advance.add_argument("--stage", required=True)
    advance.add_argument("--verdict", choices=VERDICTS, required=True)
    advance.add_argument("--reviewer", required=True)
    advance.add_argument("--evidence", action="append", metavar="KIND=PATH")
    advance.add_argument("--concern", action="append", metavar="RISK|OWNER|ACCEPTED_BY")
    advance.add_argument("--rationale")
    advance.add_argument("--root", type=Path, default=Path.cwd())
    advance.set_defaults(handler=command_advance)

    promote = sub.add_parser("promote", help="raise the quality tier")
    promote.add_argument("--card", type=Path, required=True)
    promote.add_argument("--tier", choices=TIERS, required=True)
    promote.add_argument("--contract", type=Path)
    promote.set_defaults(handler=command_promote)

    status = sub.add_parser(
        "status", help="show stage, remaining gates, stale evidence"
    )
    status.add_argument("--card", type=Path, required=True)
    status.add_argument("--root", type=Path, default=Path.cwd())
    status.set_defaults(handler=command_status)

    verify = sub.add_parser("verify", help="exit 1 on stale evidence or drift")
    verify.add_argument("--card", type=Path, required=True)
    verify.add_argument("--root", type=Path, default=Path.cwd())
    verify.add_argument("--contract", type=Path)
    verify.set_defaults(handler=command_verify)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.handler(args))
    except CardError as error:
        print(f"ASSET CARD ERROR: {error}", file=sys.stderr)
        return 2
    except RecursionError:
        # Backstop for any other deeply nested input (inventory, tracks, ...).
        print("ASSET CARD ERROR: input is nested too deeply", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
