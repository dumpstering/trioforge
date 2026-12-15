"""The bow setup is never the default setup of Tank or of Melee damage.

The Tank and the Melee damage build of a trio whose pool has a bow are offered the Bow setup as their last setup (:func:`trioforge.model.weapons.setups_for`). It stays one of their setups: computed, published and selectable. But the setup
a build opens on, and that the files call the build's own (the best setup: the highest value, the earlier setup on a tie), is chosen among the others, so that a bow that scores more once it counts an arrow and a quiver never makes the
Tank or the Melee damage build of any trio a bow build (the Archer is the build of the bow, and it has no other setup). :func:`trioforge.model.weapons.default_setups` is the one definition; the reader of the site's files keeps a
copy of it (:data:`trioforge.site.data.NOT_DEFAULT_SETUPS`) and the page code another (``shard.js``), which tests hold equal.

Every shard, row and name here is invented.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from trioforge.model import roles, weapons
from trioforge.precompute import grid
from trioforge.site import data as site_data

REPO = Path(__file__).resolve().parents[2]
SETUPS = ("1h-shield", "2h", "dw", "ranged")


def test_the_bow_setup_is_left_out_of_the_choice_of_the_best_setup_for_tank_and_melee_damage_alone():
    for role in ("tank", "melee"):
        assert weapons.default_setups(role, ["1h-shield", "2h", "dw", "ranged"]) == ("1h-shield", "2h", "dw")
        assert weapons.default_setups(role, ("2h", "dw")) == ("2h", "dw")
        assert weapons.default_setups(role, iter(["dw", "ranged"])) == ("dw",)  # (any iterable)
    for role in ("shield", "ranged", "castertank", "caster"):
        assert weapons.default_setups(role, ("ranged", "stick")) == ("ranged", "stick"), role  # (the Archer is the build of the bow; the casters never have it)
    assert weapons.default_setups("ranged", ["ranged"]) == ("ranged",)
    assert weapons.default_setups("tank", ["ranged"]) == ("ranged",)  # (a build always has a default: nothing is left out of a list that has nothing else)
    assert weapons.default_setups("tank", []) == ()


def test_the_two_builds_are_the_ones_that_may_play_the_bow_beside_other_setups():
    assert set(weapons.NOT_DEFAULT_SETUPS) == {"tank", "melee"} == set(weapons._BOW_ROLES)
    assert all(setups == ("ranged",) for setups in weapons.NOT_DEFAULT_SETUPS.values())
    for role in roles.ROLES:
        if role in weapons.NOT_DEFAULT_SETUPS:
            assert "ranged" in weapons.setups_for(("WAR", "RNG", "CLR"), role, _tables(), level=50, items=[_bow()]), role


def _tables():
    import frozen

    return frozen.tables()


def _bow():
    from solver_helpers import make_item

    from trioforge.model.items import WeaponVec

    return make_item("it-bow", {"RANGE"}, classes=("RNG",), weapon=WeaponVec("Archery", 20, 40, None, False))


def test_the_reader_of_the_files_keeps_the_same_choice():
    assert site_data.NOT_DEFAULT_SETUPS == weapons.NOT_DEFAULT_SETUPS
    for role in roles.ROLES:
        assert site_data.default_setups(role, SETUPS) == weapons.default_setups(role, SETUPS), role


def _scenario(role, setup, value, race="OGR", tier=4):
    totals = site_data.Totals(0, 0, 0, 0, 0, 0, (0, 0, 0, 0, 0), (0, 0, 0))
    return site_data.Scenario(race, role, tier, setup, (None,) * 22, value, 0.0, totals, (), 0)


def test_the_reader_names_a_setup_other_than_the_bow_as_the_best_of_tank_and_melee_damage_even_where_the_bow_is_worth_most():
    values = {"1h-shield": 90.0, "2h": 95.0, "dw": 92.0, "ranged": 120.0}
    scenarios = tuple(_scenario(role, setup, value) for role in ("tank", "melee", "ranged") for setup, value in values.items() if role != "ranged" or setup == "ranged")
    shard = site_data.Shard("wiki", "own", (), scenarios)
    assert shard.setups_for("tank")[-1] == "ranged" and "ranged" in shard.setups_for("melee")  # (it is one of their setups: computed, published, selectable)
    assert shard.best_setup("OGR", "tank", 4) == "2h" and shard.best_setup("OGR", "melee", 4) == "2h"
    assert shard.best_setup("OGR", "ranged", 4) == "ranged"  # (the Archer's own setup)


def test_the_reader_keeps_the_rule_of_the_highest_value_and_the_earlier_setup_on_a_tie_among_the_others():
    scenarios = tuple(_scenario("tank", setup, value) for setup, value in {"1h-shield": 95.0, "2h": 95.0, "dw": 80.0, "ranged": 99.0}.items())
    assert site_data.Shard("wiki", "own", (), scenarios).best_setup("OGR", "tank", 4) == "1h-shield"


def _docs(values):
    """The chunk documents of a role's setups, as the precompute's ``_best_setups`` reads them: ``{ChunkKey: {"rows": [...]}}`` for two races."""
    return {
        grid.ChunkKey("wiki", "own", role, setup, 4): {"rows": [{"race": race, "F": value + shift} for shift, race in enumerate(("OGR", "HUM"))]}
        for (role, setup), value in values.items()
    }


def test_the_precompute_never_picks_the_bow_as_the_best_setup_of_tank_and_melee_damage():
    from trioforge.precompute import _best_setups

    docs = _docs({("tank", "1h-shield"): 90.0, ("tank", "dw"): 91.0, ("tank", "ranged"): 150.0, ("melee", "2h"): 70.0, ("melee", "ranged"): 80.0, ("ranged", "ranged"): 60.0})
    tank = _best_setups(docs, "wiki", "own", "tank", 4, ("1h-shield", "dw", "ranged"))
    assert {race: (value, setup) for race, (value, setup, _) in tank.items()} == {"OGR": (91.0, "dw"), "HUM": (92.0, "dw")}
    melee = _best_setups(docs, "wiki", "own", "melee", 4, ("2h", "ranged"))
    assert {setup for _, setup, _ in melee.values()} == {"2h"}
    archer = _best_setups(docs, "wiki", "own", "ranged", 4, ("ranged",))
    assert {setup for _, setup, _ in archer.values()} == {"ranged"}


def test_the_value_of_a_race_in_the_default_view_is_that_of_its_best_setup_and_never_the_bow_s_for_tank_and_melee_damage():
    """``defaults.json`` gives each race its best value and setup, and the reader (the page's builder, the check of the defaults) holds them to the rows with this one function."""
    scenarios = tuple(_scenario("tank", setup, value) for setup, value in {"1h-shield": 90.0, "dw": 91.0, "ranged": 150.0}.items())
    shard = site_data.Shard("wiki", "own", (), scenarios)
    assert shard.best_value("OGR", "tank", 4) == 91.0
    archer = site_data.Shard("wiki", "own", (), (_scenario("ranged", "ranged", 60.0),))
    assert archer.best_value("OGR", "ranged", 4) == 60.0


def test_the_documents_say_it():
    decisions = (REPO / "docs" / "DECISIONS.md").read_text(encoding="utf-8")
    assert "never the default setup of Tank or Melee damage" in decisions


def test_the_page_code_keeps_the_same_choice_as_this_module():
    source = (REPO / "pipeline" / "trioforge" / "site" / "static" / "shard.js").read_text(encoding="utf-8")
    line = next(line for line in source.splitlines() if line.startswith("export const NOT_DEFAULT_SETUPS"))
    assert json.loads(line.split("=", 1)[1].strip().rstrip(";")) == {role: list(setups) for role, setups in weapons.NOT_DEFAULT_SETUPS.items()}


# ---- the files of a copy of the fixture results, with a bow row that is worth more than any other setup -----------------------------------------------------------------


def _results_with_a_bow_row(tmp_path):
    """A copy of the fixture results of ``pal-mnk-ber`` whose strict shard has one more row for the Tank and for Melee damage, the Bow setup of the Ogre at +4, worth far more than the others (each with the kit of another
    row of its role)."""
    import shutil

    folder = tmp_path / "pal-mnk-ber"
    shutil.copytree(REPO / "fixtures" / "site" / "results" / "pal-mnk-ber", folder)
    path = folder / "strict-own.json"
    shard = json.loads(path.read_text(encoding="utf-8"))
    for role in ("tank", "melee"):
        rows = [row for row in shard["scenarios"] if row[:3] == ["OGR", role, 4]]
        best = max(rows, key=lambda row: row[5])
        other = next(row for row in rows if row[4] != best[4])  # (a kit of its own, so that a choice of the bow row would show in the kit)
        shard["scenarios"].append([*best[:3], "ranged", other[4], 10_000_000.0, *best[6:]])
        shard["setups"][role] = [*shard["setups"][role], "ranged"]
    path.write_text(json.dumps(shard), encoding="utf-8")
    return folder, shard


def _kit_of_row(shard, role, setup):
    row = next(row for row in shard["scenarios"] if row[:4] == ["OGR", role, 4, setup])
    keys = [item[0] for item in shard["items"]]
    return [(place, keys[i]) for place, i in zip(shard["places"], shard["kits"][row[4]], strict=True) if i >= 0]


def test_the_kit_the_effects_layer_reads_for_melee_damage_is_that_of_a_setup_other_than_the_bow_whatever_the_bow_is_worth(tmp_path):
    from trioforge.effects import files

    folder, shard = _results_with_a_bow_row(tmp_path)
    best = max((row for row in shard["scenarios"] if row[:3] == ["OGR", "melee", 4] and row[3] != "ranged"), key=lambda row: row[5])
    kits = files.default_kits(folder)[2]
    assert kits["melee"] == _kit_of_row(shard, "melee", best[3]) != _kit_of_row(shard, "melee", "ranged")


def test_the_kits_of_the_checks_are_those_of_a_setup_other_than_the_bow_whatever_the_bow_is_worth(tmp_path):
    from trioforge.checks import results as checks

    folder, _ = _results_with_a_bow_row(tmp_path)
    kits = {kit.role: kit for kit in checks._kits_of(folder, "strict", "own", "OGR") if kit.tier == 4}
    assert kits["tank"].setup == "dw" and kits["melee"].setup != "ranged"
    assert all(kit.value < 1_000_000 for kit in kits.values())


def test_the_check_of_the_defaults_against_the_service_never_calls_the_bow_the_best_setup_of_tank_or_melee_damage():
    from fractions import Fraction
    from types import SimpleNamespace

    from trioforge.precompute import service_parity

    def plan(role, setups, best_setup, best_value):
        shard = SimpleNamespace(races=[("OGR", True), ("HUM", True)], setups={role: list(setups)}, name="wiki-own")
        races = [{"race": "OGR", "F": best_value, "setup": best_setup}, {"race": "HUM", "F": best_value - 10, "setup": best_setup}]
        document = {"trio": "pal-mnk-ber", "view": {"role": role, "tier": 4, "evidence": "wiki", "buffs": "own"}, "races": races, "race": "OGR", "runner_up_race": "HUM", "margin": 10.0}
        return SimpleNamespace(level=50, shard=shard, document=document, chunks=())

    def seen(values):
        return {("wiki-own", race, setup): Fraction(value - (0 if race == "OGR" else 10)) for setup, value in values.items() for race in ("OGR", "HUM")}

    values = {"1h-shield": 90, "dw": 91, "ranged": 150}
    assert service_parity._check_defaults(plan("tank", values, "dw", 91.0), seen(values)) == []  # (the file names the best setup that is not the bow)
    wrong = service_parity._check_defaults(plan("tank", values, "ranged", 150.0), seen(values))
    assert any(problem.first == "best setup: file ranged, service dw" for problem in wrong), wrong
    assert service_parity._check_defaults(plan("ranged", {"ranged": 60}, "ranged", 60.0), seen({"ranged": 60})) == []  # (the Archer's setup is the bow)
