"""One process can compute at level 50 on the frozen root and at level 55 on the live files, in any order, and get what a process of its own gets.

The engine and its tools used to read the live checkout by default (the effects judgment, the class spells of the effects layer and their memo, the tables of the brute-force instances, the tables of a trio page, the
rules of the fixtures, the kit checks, the benchmark, the effects files of a release), so that a process which had read the files of one level answered for that level when it was asked for another. These tests go 55, 50,
55, 50, 55 in one process, through three scenarios of the service's engine and through every one of the entries named in :mod:`mixed_worlds`, and require each step to equal the same run in a fresh process (one for
each root).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import frozen
import mixed_worlds
import levels

HERE = Path(__file__).resolve().parent
PIPELINE = HERE.parents[1] / "pipeline"


@pytest.fixture(scope="module")
def alone(root55):
    """What a process of its own computes on each root: the frozen root (level 50) and the live files at level 55."""
    found = {}
    for name, root in (("frozen", frozen.ROOT), ("live55", root55)):
        done = subprocess.run(
            [sys.executable, str(HERE / "mixed_worlds.py"), str(root), str(frozen.CATALOG)], capture_output=True, text=True, timeout=1500, check=False,
            env={**os.environ, "PYTHONPATH": os.pathsep.join([str(HERE), str(PIPELINE)]), "PYTHONUTF8": "1"},
        )
        assert done.returncode == 0, done.stderr[-2000:]
        found[name] = json.loads(done.stdout)
    return found


def test_the_two_worlds_differ_where_they_should_and_have_every_entry(alone):
    for name in ("frozen", "live55"):
        assert sorted(alone[name]) == sorted(mixed_worlds.ENTRIES)
    assert alone["frozen"]["precompute-inputs"]["level"] == 50 and alone["live55"]["precompute-inputs"]["level"] == 55
    assert alone["frozen"]["effects-judgment-and-plan"]["judgment"][:2] == [50, 50] and alone["live55"]["effects-judgment-and-plan"]["judgment"][:2] == [55, 55]  # (the level 55 knows the spells of level 55: its learn limit is the level)
    assert alone["frozen"]["trio-page-tables"] != alone["live55"]["trio-page-tables"]  # (the caps of the trio are those of the level)
    assert alone["frozen"]["scenario-1"] != alone["live55"]["scenario-1"]
    # the rule haste.wear_best: the live files hold the weapon builds to it and the frozen root none, and what a run records follows
    assert alone["frozen"]["builder-options"] == {"options": [], "info": {"any_rule": "all", "haste_assumed": None}}
    assert alone["live55"]["builder-options"] == {"options": ["melee", "ranged", "tank"], "info": {"any_rule": "all", "haste_assumed": None, "wear_best_haste": ["melee", "ranged", "tank"]}}
    assert (alone["frozen"]["scenario-4"]["totals"]["haste"], alone["live55"]["scenario-4"]["totals"]["haste"]) == (46, 51)  # (the Tank's kit counts the highest haste of the pool with the rule, and 5 less without it)


def test_every_entry_differs_between_the_two_worlds_run_alone_but_the_ones_on_the_list(alone):
    """A test that compares each step of a mixed run with a run alone is worth what its entries differ by: an entry that is the same in both worlds would pass whichever world it was read in. Every entry
    is asserted to differ, one by one; one that truly cannot is named in :data:`mixed_worlds.SAME_IN_BOTH_WORLDS` with its reason (it then still proves that a process reads the answer for its own root in any order,
    and nothing about the world)."""
    assert set(mixed_worlds.SAME_IN_BOTH_WORLDS) <= set(mixed_worlds.ENTRIES)
    for entry in mixed_worlds.ENTRIES:
        if entry in mixed_worlds.SAME_IN_BOTH_WORLDS:
            assert alone["frozen"][entry] == alone["live55"][entry], f"{entry} is on the list of entries that cannot differ, and it does"
            assert mixed_worlds.SAME_IN_BOTH_WORLDS[entry].strip()
        else:
            assert alone["frozen"][entry] != alone["live55"][entry], f"{entry} is the same in both worlds: it cannot tell one from the other"


def old_digest(entry):
    """What the effects entry kept before it kept the class spells whole: the levels, the first shared rows and the name of each option."""
    return {"judgment": entry["judgment"], "shared": entry["shared"], "options": mixed_worlds.option_names(entry["options"])}


def test_a_memo_of_the_class_spells_that_hands_one_worlds_numbers_to_the_other_fails_the_round_trip_in_the_effects_entry(alone, root55, monkeypatch):
    """The memo of the class spells kept by neither the book (the root) nor the cast level: whichever world asks first fills it, and the other gets that world's records, with the numbers of its cast level. The names
    of the options and the judgment are the same in both worlds, so the entry as it was kept (the names) would not see it; the whole records do."""
    from trioforge.effects import spells

    real = spells.SpellBook.class_spells
    memo = {}

    def poisoned(self, cast_level):
        if "records" not in memo:
            memo["records"] = real(self, cast_level)
        return memo["records"]

    monkeypatch.setattr(spells.SpellBook, "class_spells", poisoned)
    first = mixed_worlds.effects(root55, frozen.CATALOG)
    second = mixed_worlds.effects(frozen.ROOT, frozen.CATALOG)  # (the level-50 world, handed the records of level 55)
    assert first["class-spells"] == alone["live55"]["effects-judgment-and-plan"]["class-spells"]
    wanted = alone["frozen"]["effects-judgment-and-plan"]
    assert second["class-spells"] != wanted["class-spells"] and second != wanted  # (caught by the new digest)
    assert old_digest(second) == old_digest(wanted)  # (and not by the old one: the same names, the same levels)


def test_levels_55_50_55_50_55_in_one_process_give_what_a_process_of_each_gives_alone(alone, root55):
    roots = {"live55": root55, "frozen": frozen.ROOT}
    for name in ("live55", "frozen", "live55", "frozen", "live55"):
        got = mixed_worlds.entries(roots[name], frozen.CATALOG)
        for entry in mixed_worlds.ENTRIES:  # (each entry named, so that a failure says which one read the other world)
            assert got[entry] == alone[name][entry], (name, entry)
