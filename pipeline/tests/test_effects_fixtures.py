"""The plan fixtures the browser's matcher is held to (effects/fixtures.py, fixtures/effects/plan-parity.json)."""

from __future__ import annotations

import json
import random
from pathlib import Path

import frozen
import pytest

from trioforge.effects import files, fixtures, judgment, layer, plan
from trioforge.effects import spells as sp

REPO = Path(__file__).resolve().parents[2]
COMMITTED = REPO / "fixtures" / "effects" / "plan-parity.json"


@pytest.fixture(scope="module")
def catalog():
    """The catalog of the frozen world: the committed plan file is held to it, with the frozen spell text and judgment, whatever the live catalog holds now."""
    return json.loads(frozen.CATALOG.read_text(encoding="utf-8"))


def frozen_built(catalog, label="fixture"):
    """The layer's inputs of the frozen level-50 world: the committed plan file was made with its spell text and its judgment (``effects.*`` and ``level.current`` of the frozen rules), whatever the checkout's say now."""
    return frozen.effects_built(catalog, label)


@pytest.fixture(scope="module")
def built(catalog):
    return frozen_built(catalog)


@pytest.fixture(scope="module")
def text(catalog, built):
    return fixtures.plan_fixture_text(catalog, built)


def test_the_committed_fixture_is_what_the_code_makes_and_is_the_same_every_time(catalog, built, text):
    assert COMMITTED.read_text(encoding="utf-8") == text
    assert fixtures.plan_fixture_text(catalog, frozen_built(catalog)) == text  # (seeded: a second run, from inputs read again, is the same bytes)


def test_the_fixture_holds_what_the_browser_has_and_every_case_is_the_plan_python_makes(text):
    doc = json.loads(text)
    assert doc["version"] == fixtures.VERSION
    assert doc["constants"]["places"] == list(fixtures.PLACES) and len(fixtures.PLACES) == 22
    assert doc["constants"]["slot_tier"] == layer.SLOT_TIER and doc["constants"]["kinds"] == list(plan.KINDS) and doc["constants"]["reasons"] == list(plan.REASONS)
    assert len(doc["cases"]) >= 100 and len({case["lists"].split("/")[0] for case in doc["cases"]}) >= 20
    for case in doc["cases"]:
        assert len(case["kit"]) == 22
        assert set(case) == {"lists", "tier", "setup", "kit", "plan", "noroom"} and case["setup"] in doc["constants"]["setups"]
        assert {r["k"] for r in case["plan"]} <= set(plan.KINDS) and {r["w"] for r in case["noroom"]} <= set(plan.REASONS)
        for row in case["plan"]:
            assert row["h"] in case["kit"] and row["h"] in doc["items"] and row["d"] in doc["items"]
    assert {w for case in doc["cases"] for w in (r["w"] for r in case["noroom"])} == set(plan.REASONS) - {"donor", "never"}  # ("donor": no copy a class can wear, the lists never offer such an effect; "never": no item of the frozen world cannot be upgraded)


def test_a_case_rebuilt_from_the_fixture_alone_gives_the_expected_rows(catalog):
    """The rows in the file are the ones plan_kit gives for the kit of the case with the real context (a check of the exporter, not only of the file)."""
    built = frozen_built(catalog, "x")
    doc = fixtures.build_fixture(catalog, built)
    case = doc["cases"][7]
    list_ = doc["lists"][case["lists"]]
    options = layer.layer(list_["classes"], list_["role"], built.ctx)
    kit = [(place, key) for place, key in zip(fixtures.PLACES, case["kit"], strict=True) if key is not None]
    placed = plan.plan_kit(options, kit, built.items, built.ctx, list_["classes"], list_["role"], case["tier"], case["setup"])
    assert placed["rows"] == case["plan"] and placed["noroom"] == case["noroom"]


# ---- the fix round of part 2 ---------------------------------------------------------------------------------------------------------------------------


def test_the_site_fixture_is_not_written_into_the_canonical_fixture_results(capsys):
    canonical = REPO / "fixtures" / "site" / "results"
    before = sorted(p.name for p in canonical.rglob("*") if p.is_file())
    with pytest.raises(SystemExit):
        fixtures.main(["--site", str(canonical), "--root", str(frozen.ROOT)])
    with pytest.raises(SystemExit):
        fixtures.main(["--site", str(canonical / ".." / "results"), "--root", str(frozen.ROOT)])
    assert "effects.json" not in before and sorted(p.name for p in canonical.rglob("*") if p.is_file()) == before


def test_the_check_compares_bytes_so_a_file_with_other_line_ends_is_not_up_to_date(tmp_path, text):
    """The real command, on the frozen root: no stand-in for the text it makes (the command itself holds the frozen inputs, and the checkout's rules are no part of it)."""
    out = tmp_path / "plan-parity.json"
    out.write_bytes(text.encode("utf-8"))
    assert fixtures.main(["--out", str(out), "--check", "--root", str(frozen.ROOT)]) == 0
    out.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    assert fixtures.main(["--out", str(out), "--check", "--root", str(frozen.ROOT)]) == 1


def test_the_command_checks_the_committed_file_on_the_frozen_root_and_has_no_default_root(tmp_path, capsys):
    assert fixtures.main(["--check", "--root", str(frozen.ROOT)]) == 0  # (the committed file, with the root's own catalog: nothing else is named)
    with pytest.raises(SystemExit):
        fixtures.main(["--check"])  # (no root: the command refuses, and reads no checkout)
    assert "--root" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        fixtures.main(["--root", str(REPO)])  # (the committed file is made from the frozen root: any other root needs another --out)
    assert "frozen-level-50" in capsys.readouterr().err
    out = tmp_path / "elsewhere.json"
    assert fixtures.main(["--root", str(frozen.ROOT), "--out", str(out)]) == 0 and out.read_bytes() == COMMITTED.read_bytes()  # (a write elsewhere, from the frozen root: the committed bytes)


def test_the_rules_version_the_plans_are_built_with_is_a_label_and_changes_no_plan(catalog):
    """The fixtures are built with the label "fixture"; the rules version only goes into the documents (the constants of the judgment come from rules.json), so the plans are the same under any."""
    one = frozen_built(catalog, "fixture")
    other = frozen_built(catalog, "2026-10-13")
    kit = fixtures.random_kit(random.Random(3), one.items, ["PAL", "MNK", "BER"])
    kits = {role: kit for role in ("tank", "melee")}
    a = files.trio_document(one, "pal-mnk-ber", "OGR", 4, kits, dict.fromkeys(kits, "dw"))
    b = files.trio_document(other, "pal-mnk-ber", "OGR", 4, kits, dict.fromkeys(kits, "dw"))
    assert a["rules_version"] == "fixture" and b["rules_version"] == "2026-10-13"
    assert {k: v for k, v in a.items() if k != "rules_version"} == {k: v for k, v in b.items() if k != "rules_version"}
    assert files.shared_document(one)["effects"] == files.shared_document(other)["effects"]
    assert a["roles"]["tank"]["plan"]  # (and the plans are not empty ones)


def test_the_text_of_the_module_does_not_say_the_sample_of_trios_twice_in_a_row():
    text = " ".join(fixtures.__doc__.split())
    phrase = "For a sample of trios and every role they are offered"
    assert text.count(phrase) == 1 and text.lower().count("for a sample of trios and every role they are offered") == 1
