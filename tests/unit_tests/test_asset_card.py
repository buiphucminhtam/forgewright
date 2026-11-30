"""Tests for scripts/art-direction/asset-card.py (game-asset-card/v1 stage gates)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from tests.unit_tests.test_style_contract import valid_contract


ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "asset_card", ROOT / "scripts" / "art-direction" / "asset-card.py"
)
assert SPEC and SPEC.loader
card_tool = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = card_tool
SPEC.loader.exec_module(card_tool)

PROTOCOL = ROOT / "skills" / "_shared" / "protocols" / "game-art-production-pipeline.md"


@pytest.fixture()
def workspace(tmp_path: Path) -> Path:
    contract = tmp_path / "contract.json"
    contract.write_text(json.dumps(valid_contract()), encoding="utf-8")
    (tmp_path / "ev").mkdir()
    return tmp_path


def evidence(root: Path, name: str, body: str = "x") -> str:
    path = root / "ev" / name
    path.write_text(body, encoding="utf-8")
    return f"ev/{name}"


def run(*argv: str) -> int:
    return card_tool.main(list(argv))


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def init(
    root: Path, tier: str = "prototype", track: str = "character", rep: str = "2d"
) -> Path:
    card = root / "card.json"
    args = [
        "init",
        "--card",
        str(card),
        "--asset-id",
        f"{track}/hero",
        "--track",
        track,
        "--representation",
        rep,
        "--tier",
        tier,
    ]
    if tier != "prototype":
        args += ["--contract", str(root / "contract.json")]
    assert run(*args) == 0
    return card


def advance(
    root: Path, card: Path, stage: str, verdict: str = "PASS", *kinds: str, extra=()
) -> int:
    args = [
        "advance",
        "--card",
        str(card),
        "--stage",
        stage,
        "--verdict",
        verdict,
        "--reviewer",
        "art-director",
        "--root",
        str(root),
    ]
    for kind in kinds:
        args += ["--evidence", f"{kind}={evidence(root, f'{stage}-{kind}.txt')}"]
    return run(*args, *extra)


def test_prototype_character_walks_only_prototype_stages_to_lock(
    workspace: Path,
) -> None:
    card = init(workspace)
    assert load(card)["stage"] == "brief"
    assert load(card)["placeholder"] is True
    assert advance(workspace, card, "brief", "PASS", "brief") == 0
    # Prototype skips silhouette/resolve/model-sheet/rig/hookup.
    assert load(card)["stage"] == "production-asset"
    assert advance(workspace, card, "production-asset", "PASS", "source-asset") == 0
    assert advance(workspace, card, "animation-set", "PASS", "move-list") == 0
    assert (
        advance(workspace, card, "in-engine-review", "PASS", "gameplay-camera-capture")
        == 0
    )
    assert advance(workspace, card, "lock", "PASS") == 0
    final = load(card)
    assert final["locked"] is True
    assert [g["stage"] for g in final["gates"]] == [
        "brief",
        "production-asset",
        "animation-set",
        "in-engine-review",
        "lock",
    ]
    assert card_tool.schema_errors(final) == []


def test_missing_evidence_is_rejected_and_card_unchanged(workspace: Path) -> None:
    card = init(workspace, tier="slice")
    before = card.read_text(encoding="utf-8")
    assert advance(workspace, card, "brief", "PASS") == 2
    assert card.read_text(encoding="utf-8") == before


def test_out_of_order_stage_is_rejected(workspace: Path) -> None:
    card = init(workspace)
    assert advance(workspace, card, "production-asset", "PASS", "source-asset") == 2


def test_unknown_evidence_kind_is_rejected(workspace: Path) -> None:
    card = init(workspace)
    assert advance(workspace, card, "brief", "PASS", "brief", "paintover") == 2


def test_evidence_outside_root_is_rejected(workspace: Path, tmp_path_factory) -> None:
    card = init(workspace)
    outside = tmp_path_factory.mktemp("outside") / "brief.txt"
    outside.write_text("x", encoding="utf-8")
    code = run(
        "advance",
        "--card",
        str(card),
        "--stage",
        "brief",
        "--verdict",
        "PASS",
        "--reviewer",
        "r",
        "--root",
        str(workspace),
        "--evidence",
        f"brief={outside}",
    )
    assert code == 2


def test_fail_verdict_records_gate_without_advancing(workspace: Path) -> None:
    card = init(workspace)
    assert advance(workspace, card, "brief", "FAIL") == 0
    value = load(card)
    assert value["stage"] == "brief"
    assert value["gates"][-1]["verdict"] == "FAIL"


def test_na_only_on_allowed_stage_with_rationale(workspace: Path) -> None:
    card = init(workspace, tier="slice")
    assert advance(workspace, card, "brief", "N/A", extra=["--rationale", "n/a"]) == 2
    for stage, kinds in [
        ("brief", ["brief"]),
        ("silhouette", ["thumbnails", "scale-read"]),
        ("resolve", ["callouts"]),
        ("model-sheet", ["turnaround", "scale-lineup"]),
        ("production-asset", ["source-asset", "identity-check", "import-receipt"]),
    ]:
        assert advance(workspace, card, stage, "PASS", *kinds) == 0
    assert load(card)["stage"] == "rig"
    assert advance(workspace, card, "rig", "N/A") == 2
    assert (
        advance(
            workspace,
            card,
            "rig",
            "N/A",
            extra=["--rationale", "frame-by-frame sprites"],
        )
        == 0
    )
    assert load(card)["stage"] == "animation-set"


def test_concerns_need_an_accepted_concern(workspace: Path) -> None:
    card = init(workspace)
    assert advance(workspace, card, "brief", "CONCERNS", "brief") == 2
    assert (
        advance(
            workspace,
            card,
            "brief",
            "CONCERNS",
            "brief",
            extra=["--concern", "camera distance unknown|level-designer|user"],
        )
        == 0
    )
    assert load(card)["stage"] == "production-asset"


def test_promote_reuses_sufficient_gates_and_rewinds_to_first_gap(
    workspace: Path,
) -> None:
    card = init(workspace)
    assert advance(workspace, card, "brief", "PASS", "brief") == 0
    assert advance(workspace, card, "production-asset", "PASS", "source-asset") == 0
    assert run("promote", "--card", str(card), "--tier", "slice") == 2  # needs contract
    assert (
        run(
            "promote",
            "--card",
            str(card),
            "--tier",
            "slice",
            "--contract",
            str(workspace / "contract.json"),
        )
        == 0
    )
    value = load(card)
    assert value["placeholder"] is False
    # brief evidence already covers slice; silhouette is the first real gap.
    assert value["stage"] == "silhouette"
    status_ok = run("promote", "--card", str(card), "--tier", "prototype")
    assert status_ok == 2


def test_verify_flags_changed_evidence(workspace: Path, capsys) -> None:
    card = init(workspace)
    assert advance(workspace, card, "brief", "PASS", "brief") == 0
    assert run("verify", "--card", str(card), "--root", str(workspace)) == 0
    (workspace / "ev" / "brief-brief.txt").write_text("edited", encoding="utf-8")
    capsys.readouterr()
    assert run("verify", "--card", str(card), "--root", str(workspace)) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is False
    assert "changed" in report["problems"][0]


def _walk_slice_vfx_to_lock(root: Path, card: Path) -> None:
    for stage, kinds in [
        ("brief", ["motion-contract"]),
        ("concept-sheet", ["keyframe-sheet"]),
        ("recipe", ["recipe-card"]),
        ("build", ["source-asset", "shader-qc"]),
        (
            "temporal-review",
            ["temporal-strip", "grayscale-capture", "reduced-motion-capture"],
        ),
    ]:
        assert advance(root, card, stage, "PASS", *kinds) == 0
    assert load(card)["stage"] == "lock"


def _inventory(root: Path, sha: str) -> str:
    path = root / "ev" / "inventory.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": "game-art-inventory/v1",
                "project_name": "p",
                "contract_sha256": sha,
                "assets": [
                    {
                        "asset_id": "vfx/hero",
                        "asset_type": "vfx",
                        "name": "hero",
                        "latest_version": 1,
                        "versions": [
                            {
                                "version": 1,
                                "source_path": "a",
                                "sha256": "0" * 64,
                                "contract_sha256": sha,
                            }
                        ],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    return "ev/inventory.json"


def test_lock_requires_inventory_bound_to_same_contract(workspace: Path) -> None:
    card = init(workspace, tier="slice", track="vfx")
    _walk_slice_vfx_to_lock(workspace, card)
    lock = [
        "advance",
        "--card",
        str(card),
        "--stage",
        "lock",
        "--verdict",
        "PASS",
        "--reviewer",
        "art-director",
        "--root",
        str(workspace),
    ]
    assert run(*lock) == 2  # inventory evidence required above prototype
    assert run(*lock, "--evidence", f"inventory={_inventory(workspace, 'f' * 64)}") == 2
    sha = load(card)["contract_sha256"]
    assert run(*lock, "--evidence", f"inventory={_inventory(workspace, sha)}") == 0
    assert load(card)["locked"] is True
    assert advance(workspace, card, "lock", "PASS") == 2  # locked cards reject gates


def test_init_rejects_overwrite_and_slice_without_contract(workspace: Path) -> None:
    card = init(workspace)
    assert (
        run(
            "init",
            "--card",
            str(card),
            "--asset-id",
            "character/hero",
            "--track",
            "character",
            "--representation",
            "2d",
            "--tier",
            "prototype",
        )
        == 2
    )
    assert (
        run(
            "init",
            "--card",
            str(workspace / "other.json"),
            "--asset-id",
            "character/b",
            "--track",
            "character",
            "--representation",
            "2d",
            "--tier",
            "slice",
        )
        == 2
    )


def test_protocol_documents_every_track_stage() -> None:
    text = PROTOCOL.read_text(encoding="utf-8")
    tracks = card_tool.load_tracks()
    for track_name, track in tracks["tracks"].items():
        for stage in track["stages"]:
            assert f"`{stage['id']}`" in text, (
                f"{track_name}/{stage['id']} undocumented"
            )


def test_cli_entrypoint_end_to_end(workspace: Path) -> None:
    """Drive the real script as a subprocess: init, rejected gate, status, verify."""
    import subprocess

    tool = ROOT / "scripts" / "art-direction" / "asset-card.py"
    card = workspace / "forest.json"

    def cli(*argv: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(tool), *argv],
            cwd=workspace,
            text=True,
            capture_output=True,
            check=False,
        )

    created = cli(
        "init",
        "--card",
        str(card),
        "--asset-id",
        "environment/forest",
        "--track",
        "environment",
        "--representation",
        "3d",
        "--tier",
        "prototype",
    )
    assert created.returncode == 0, created.stderr
    brief = evidence(workspace, "brief.md")
    rejected = cli(
        "advance",
        "--card",
        str(card),
        "--stage",
        "brief-metrics",
        "--verdict",
        "PASS",
        "--reviewer",
        "level-designer",
        "--root",
        str(workspace),
        "--evidence",
        f"brief={brief}",
    )
    assert rejected.returncode == 2
    assert "missing evidence: ['metrics']" in rejected.stderr
    status = json.loads(
        cli("status", "--card", str(card), "--root", str(workspace)).stdout
    )
    assert status["stage"] == "brief-metrics"
    assert status["remaining"] == [
        "brief-metrics",
        "greybox",
        "kit-production",
        "optimize-readability",
        "lock",
    ]
    assert cli("verify", "--card", str(card), "--root", str(workspace)).returncode == 0


def _contract_b(root: Path) -> Path:
    value = valid_contract()
    value["project"]["name"] = "changed-direction"
    path = root / "contract-b.json"
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def _walk_slice_prop_to_lock(root: Path, card: Path) -> None:
    for stage, kinds in [
        ("brief", ["brief"]),
        ("callout", ["callouts"]),
        ("production-asset", ["source-asset", "import-receipt"]),
        ("in-engine-review", ["gameplay-camera-capture", "grayscale-capture"]),
    ]:
        assert advance(root, card, stage, "PASS", *kinds) == 0
    sha = load(card)["contract_sha256"]
    inventory = _inventory(root, sha).replace("vfx/hero", "prop/hero")
    path = root / "ev" / "inventory.json"
    path.write_text(
        path.read_text(encoding="utf-8").replace("vfx/hero", "prop/hero"),
        encoding="utf-8",
    )
    assert (
        run(
            "advance",
            "--card",
            str(card),
            "--stage",
            "lock",
            "--verdict",
            "PASS",
            "--reviewer",
            "art-director",
            "--root",
            str(root),
            "--evidence",
            f"inventory={inventory}",
        )
        == 0
    )
    assert load(card)["locked"] is True


def test_promote_with_new_contract_reopens_lock(workspace: Path) -> None:
    card = init(workspace, tier="slice", track="prop")
    _walk_slice_prop_to_lock(workspace, card)
    assert (
        run(
            "promote",
            "--card",
            str(card),
            "--tier",
            "production",
            "--contract",
            str(_contract_b(workspace)),
        )
        == 0
    )
    assert (
        advance(
            workspace,
            card,
            "material-wear",
            "N/A",
            extra=["--rationale", "flat shaded"],
        )
        == 0
    )
    value = load(card)
    assert value["locked"] is False
    assert value["stage"] == "lock"  # inventory bound to contract A no longer holds


def test_prototype_lock_does_not_carry_to_slice(workspace: Path) -> None:
    card = init(workspace, track="prop")
    assert advance(workspace, card, "brief", "PASS", "brief") == 0
    assert advance(workspace, card, "production-asset", "PASS", "source-asset") == 0
    assert (
        advance(workspace, card, "in-engine-review", "PASS", "gameplay-camera-capture")
        == 0
    )
    assert advance(workspace, card, "lock", "PASS") == 0
    assert load(card)["locked"] is True
    assert (
        run(
            "promote",
            "--card",
            str(card),
            "--tier",
            "slice",
            "--contract",
            str(workspace / "contract.json"),
        )
        == 0
    )
    for stage, kinds in [
        ("callout", ["callouts"]),
        ("production-asset", ["source-asset", "import-receipt"]),
        ("in-engine-review", ["gameplay-camera-capture", "grayscale-capture"]),
    ]:
        assert advance(workspace, card, stage, "PASS", *kinds) == 0
    value = load(card)
    assert value["locked"] is False
    assert value["stage"] == "lock"


def test_prototype_inventory_without_contract_is_rejected(workspace: Path) -> None:
    card = init(workspace, track="prop")
    for stage, kind in [
        ("brief", "brief"),
        ("production-asset", "source-asset"),
        ("in-engine-review", "gameplay-camera-capture"),
    ]:
        assert advance(workspace, card, stage, "PASS", kind) == 0
    inv = workspace / "ev" / "inv0.json"
    inv.write_text(
        json.dumps(
            {
                "schema_version": "game-art-inventory/v1",
                "assets": [{"asset_id": "prop/hero", "versions": [{"version": 1}]}],
            }
        ),
        encoding="utf-8",
    )
    lock = [
        "advance",
        "--card",
        str(card),
        "--stage",
        "lock",
        "--verdict",
        "PASS",
        "--reviewer",
        "art-director",
        "--root",
        str(workspace),
    ]
    assert run(*lock, "--evidence", "inventory=ev/inv0.json") == 2


def test_blank_reviewer_is_rejected_and_card_stays_usable(workspace: Path) -> None:
    card = init(workspace)
    code = run(
        "advance",
        "--card",
        str(card),
        "--stage",
        "brief",
        "--verdict",
        "FAIL",
        "--reviewer",
        "  ",
        "--root",
        str(workspace),
    )
    assert code == 2
    assert run("status", "--card", str(card), "--root", str(workspace)) == 0


@pytest.mark.parametrize(
    "assets",
    [5, [{"asset_id": "vfx/hero", "versions": "abc"}]],
)
def test_malformed_inventory_is_an_error_not_a_crash(workspace: Path, assets) -> None:
    card = init(workspace, tier="slice", track="vfx")
    _walk_slice_vfx_to_lock(workspace, card)
    inv = workspace / "ev" / "bad.json"
    inv.write_text(
        json.dumps({"schema_version": "game-art-inventory/v1", "assets": assets}),
        encoding="utf-8",
    )
    code = run(
        "advance",
        "--card",
        str(card),
        "--stage",
        "lock",
        "--verdict",
        "PASS",
        "--reviewer",
        "art-director",
        "--root",
        str(workspace),
        "--evidence",
        "inventory=ev/bad.json",
    )
    assert code == 2


def test_hand_edited_escaping_evidence_path_is_rejected(workspace: Path) -> None:
    card = init(workspace)
    assert advance(workspace, card, "brief", "PASS", "brief") == 0
    value = load(card)
    value["gates"][0]["evidence"][0]["path"] = "../../etc/hosts"
    card.write_text(json.dumps(value), encoding="utf-8")
    assert run("verify", "--card", str(card), "--root", str(workspace)) == 2


def test_verify_rechecks_lock_inventory_binding(workspace: Path, capsys) -> None:
    card = init(workspace, tier="slice", track="vfx")
    _walk_slice_vfx_to_lock(workspace, card)
    sha = load(card)["contract_sha256"]
    inventory = _inventory(workspace, sha)
    assert (
        run(
            "advance",
            "--card",
            str(card),
            "--stage",
            "lock",
            "--verdict",
            "PASS",
            "--reviewer",
            "art-director",
            "--root",
            str(workspace),
            "--evidence",
            f"inventory={inventory}",
        )
        == 0
    )
    capsys.readouterr()
    assert run("verify", "--card", str(card), "--root", str(workspace)) == 0


def _lock_args(root: Path, card: Path, inventory: str) -> list[str]:
    return [
        "advance",
        "--card",
        str(card),
        "--stage",
        "lock",
        "--verdict",
        "PASS",
        "--reviewer",
        "art-director",
        "--root",
        str(root),
        "--evidence",
        f"inventory={inventory}",
    ]


def test_deeply_nested_inputs_are_errors_not_crashes(workspace: Path) -> None:
    deep = workspace / "deep.json"
    deep.write_text("[" * 200_000, encoding="utf-8")
    code = run(
        "init",
        "--card",
        str(workspace / "c.json"),
        "--asset-id",
        "vfx/hero",
        "--track",
        "vfx",
        "--representation",
        "2d",
        "--tier",
        "slice",
        "--contract",
        str(deep),
    )
    assert code == 2
    card = init(workspace, tier="slice", track="vfx")
    _walk_slice_vfx_to_lock(workspace, card)
    (workspace / "ev" / "deep.json").write_text("[" * 200_000, encoding="utf-8")
    assert run(*_lock_args(workspace, card, "ev/deep.json")) == 2


def test_unencodable_contract_is_an_error_not_a_crash(workspace: Path) -> None:
    bad = workspace / "surrogate.json"
    bad.write_text('{"project": {"name": "\\ud800"}}', encoding="utf-8")
    base = ["--asset-id", "vfx/hero", "--track", "vfx", "--representation", "2d"]
    assert (
        run(
            "init",
            "--card",
            str(workspace / "c.json"),
            *base,
            "--tier",
            "slice",
            "--contract",
            str(bad),
        )
        == 2
    )
    card = init(workspace, tier="slice", track="vfx")
    assert (
        run(
            "promote",
            "--card",
            str(card),
            "--tier",
            "production",
            "--contract",
            str(bad),
        )
        == 2
    )
    assert (
        run(
            "verify",
            "--card",
            str(card),
            "--root",
            str(workspace),
            "--contract",
            str(bad),
        )
        == 2
    )


def test_control_character_evidence_path_is_rejected(workspace: Path) -> None:
    card = init(workspace)
    assert advance(workspace, card, "brief", "PASS", "brief") == 0
    value = load(card)
    value["gates"][0]["evidence"][0]["path"] = "ev/a\u0000b"
    card.write_text(json.dumps(value), encoding="utf-8")
    assert run("verify", "--card", str(card), "--root", str(workspace)) == 2
    assert card_tool.evidence_report(value, workspace)  # no exception, reported


def test_asset_id_with_trailing_newline_is_rejected(workspace: Path) -> None:
    code = run(
        "init",
        "--card",
        str(workspace / "c.json"),
        "--asset-id",
        "prop/hero\n",
        "--track",
        "prop",
        "--representation",
        "2d",
        "--tier",
        "prototype",
    )
    assert code == 2
    assert not (workspace / "c.json").exists()


def test_duplicate_inventory_entries_are_rejected(workspace: Path) -> None:
    card = init(workspace, tier="slice", track="vfx")
    _walk_slice_vfx_to_lock(workspace, card)
    path = workspace / _inventory(workspace, load(card)["contract_sha256"])
    value = json.loads(path.read_text(encoding="utf-8"))
    value["assets"].append(value["assets"][0])
    path.write_text(json.dumps(value), encoding="utf-8")
    assert run(*_lock_args(workspace, card, "ev/inventory.json")) == 2
    assert load(card)["locked"] is False


def test_prototype_lock_with_contract_does_not_relock_after_promote(
    workspace: Path,
) -> None:
    card = workspace / "card.json"
    assert (
        run(
            "init",
            "--card",
            str(card),
            "--asset-id",
            "vfx/hero",
            "--track",
            "vfx",
            "--representation",
            "2d",
            "--tier",
            "prototype",
            "--contract",
            str(workspace / "contract.json"),
        )
        == 0
    )
    sha = load(card)["contract_sha256"]
    assert sha is not None
    stages = {
        s["id"]: s for s in card_tool.track_stages(card_tool.load_tracks(), "vfx")
    }
    while load(card)["stage"] != "lock":
        stage = load(card)["stage"]
        # Slice-grade evidence so every non-lock gate carries over on promote.
        kinds = card_tool.required_kinds(stages[stage], "slice", "2d")
        assert advance(workspace, card, stage, "PASS", *kinds) == 0
    assert run(*_lock_args(workspace, card, _inventory(workspace, sha))) == 0
    assert load(card)["locked"] is True
    assert (
        run(
            "promote",
            "--card",
            str(card),
            "--tier",
            "slice",
            "--contract",
            str(workspace / "contract.json"),
        )
        == 0
    )
    while load(card)["stage"] != "lock":
        stage = load(card)["stage"]
        kinds = card_tool.required_kinds(stages[stage], "slice", "2d")
        assert advance(workspace, card, stage, "PASS", *kinds) == 0
    value = load(card)
    assert value["locked"] is False  # the prototype lock gate is not reused
    assert value["stage"] == "lock"


def _leftovers(root: Path) -> list[str]:
    return sorted(p.name for p in root.iterdir() if p.name.startswith("tmp"))


@pytest.mark.parametrize(
    "extra",
    [
        ["--reviewer", "\udcff"],
        ["--reviewer", "r", "--rationale", "x\udcfe"],
        ["--reviewer", "r", "--concern", "risk\udcff|owner|lead"],
    ],
)
def test_non_utf8_arguments_are_errors_not_crashes(workspace: Path, extra) -> None:
    card = init(workspace)
    before = card.read_text(encoding="utf-8")
    verdict = "CONCERNS" if "--concern" in extra else "PASS"
    code = run(
        "advance",
        "--card",
        str(card),
        "--stage",
        "brief",
        "--verdict",
        verdict,
        "--root",
        str(workspace),
        "--evidence",
        f"brief={evidence(workspace, 'brief.txt')}",
        *extra,
    )
    assert code == 2
    assert card.read_text(encoding="utf-8") == before
    assert _leftovers(workspace) == []


def test_surrogate_in_hand_edited_card_is_refused(workspace: Path) -> None:
    card = init(workspace)
    assert advance(workspace, card, "brief", "PASS", "brief") == 0
    text = card.read_text(encoding="utf-8").replace(
        '"reviewer": "art-director"', '"reviewer": "\\ud800"', 1
    )
    card.write_text(text, encoding="utf-8")
    assert advance(workspace, card, "production-asset", "PASS", "source-asset") == 2
    assert run("verify", "--card", str(card), "--root", str(workspace)) == 2
    assert card.read_text(encoding="utf-8") == text
    assert _leftovers(workspace) == []


def test_card_under_a_regular_file_is_an_error_not_a_crash(workspace: Path) -> None:
    blocker = workspace / "blocker.txt"
    blocker.write_text("x", encoding="utf-8")
    code = run(
        "init",
        "--card",
        str(blocker / "c.json"),
        "--asset-id",
        "prop/hero",
        "--track",
        "prop",
        "--representation",
        "2d",
        "--tier",
        "prototype",
    )
    assert code == 2


@pytest.mark.parametrize("field", ["stage", "gates"])
def test_moderately_deep_card_is_an_error_not_a_crash(
    workspace: Path, field: str, capsys
) -> None:
    card = init(workspace)
    value = load(card)
    value[field] = "@@"
    depth = 70_000
    card.write_text(
        json.dumps(value).replace('"@@"', "[" * depth + "]" * depth),
        encoding="utf-8",
    )
    capsys.readouterr()
    assert run("status", "--card", str(card), "--root", str(workspace)) == 2
    assert run("verify", "--card", str(card), "--root", str(workspace)) == 2
    assert advance(workspace, card, "brief", "PASS", "brief") == 2
    assert len(capsys.readouterr().err) < 2_000  # message is truncated, not echoed


def test_moderately_deep_inventory_is_an_error_not_a_crash(workspace: Path) -> None:
    card = init(workspace, tier="slice", track="vfx")
    _walk_slice_vfx_to_lock(workspace, card)
    depth = 70_000
    (workspace / "ev" / "deep.json").write_text(
        '{"schema_version": "game-art-inventory/v1", "assets": '
        + "[" * depth
        + "]" * depth
        + "}",
        encoding="utf-8",
    )
    assert run(*_lock_args(workspace, card, "ev/deep.json")) == 2
    assert load(card)["locked"] is False
