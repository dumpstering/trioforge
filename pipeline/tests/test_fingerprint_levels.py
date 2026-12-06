"""The chunk fingerprint follows the level: a run at level 55 never takes a chunk made at level 50 for its own.

The fingerprint is the SHA-256 of what a chunk is made from (:func:`trioforge.precompute.grid.load_inputs`): the code, the rules, the client tables, the catalog. These tests change one input at a time, in a root of the
test's own, and require the fingerprint to differ: the level, the spell knowledge, how a rule depends on the level (the class table), and one number of the client's level-55 spell file.
"""

from __future__ import annotations

import copy
import json
import shutil

import pytest

import frozen
import levels
from trioforge import rules as rules_module
from trioforge.data.jsonio import load_strict
from trioforge.precompute import grid

TRIO = ("PAL", "MNK", "BER")


@pytest.fixture(scope="module")
def document():
    return load_strict(frozen.CATALOG)


def fingerprint(root, document, **kwargs):
    config, _ = grid.load_inputs(TRIO, catalog_path=frozen.CATALOG, tables_root=root, document=document, procs=False, **kwargs)
    return config.fingerprint


def root_at(folder, data):
    """A root of the live files at level 55 whose rules are ``data``."""
    return levels.root_at_55(folder, rules=data)


def control(tmp_path, document):
    """The control of every test that compares the fingerprints of two roots built apart: two roots made the same way and left untouched give the SAME fingerprint (so that a path of the root, or anything that only says where
    a root is, in the fingerprint would be seen here and not taken for a difference of the inputs)."""
    one = levels.root_at_55(tmp_path / "control-one")
    two = levels.root_at_55(tmp_path / "control-two")
    assert one != two
    assert fingerprint(one, document) == fingerprint(two, document)


def test_the_fingerprint_differs_between_level_50_and_level_55(tmp_path, root55, document):
    """The frozen root is the level-50 world, the live files at level 55 the other: their fingerprints differ, and each is of the level its rules say."""
    control(tmp_path, document)
    copies = [shutil.copytree(frozen.ROOT, tmp_path / f"frozen-{name}") for name in ("one", "two")]  # (two roots of the level-50 world built apart: the same fingerprint, and the root itself)
    assert fingerprint(copies[0], document) == fingerprint(copies[1], document) == fingerprint(frozen.ROOT, document)
    fifty = grid.load_inputs(TRIO, catalog_path=frozen.CATALOG, tables_root=frozen.ROOT, document=document, procs=False)[0]
    fifty_five = grid.load_inputs(TRIO, catalog_path=frozen.CATALOG, tables_root=root55, document=document, procs=False)[0]
    assert (fifty.level, fifty_five.level) == (50, 55)
    assert fifty.fingerprint != fifty_five.fingerprint


def test_a_read_at_a_level_whose_spell_file_is_not_there_fails_and_the_fingerprint_of_the_same_files_is_the_same_again(tmp_path, document, monkeypatch):
    """What this shows, and no more: the level a run takes is the level of its rules, which names the spell file it reads (``spells-l<level>.json``); a read at a level with no such file fails, and once the read is
    the true one again the same root gives the same fingerprint. It does not show that the level changes the fingerprint (see the next test: the level cannot change without a byte of ``rules/rules.json``, a file
    of the fingerprint, changing, and the name of the spell file, which is in it too)."""
    root = levels.root_at_55(tmp_path / "root")
    before = fingerprint(root, document)
    real = rules_module.Rules.get

    def other_level(self, rule_id, level=rules_module._UNSET):
        return 54 if rule_id == "level.current" else real(self, rule_id, level)

    monkeypatch.setattr(rules_module.Rules, "get", other_level)
    with pytest.raises((FileNotFoundError, ValueError)):  # (the spell file of level 54 is not there: the name of the file is the level's, and the run says so)
        fingerprint(root, document)
    monkeypatch.undo()
    assert fingerprint(root, document) == before


def test_the_level_is_an_ingredient_of_the_fingerprint_by_its_own(tmp_path, document, monkeypatch):
    """The level is read from ``level.current`` of ``rules/rules.json`` and names the spell file, so two roots of two levels differ in the bytes of two files of the fingerprint and no test of two roots can show the level
    alone. This one asks the function that makes the fingerprint: the inputs of a real run, with the hashes of its files as they are, and the level the only thing that differs."""
    root = levels.root_at_55(tmp_path / "root")
    seen = []
    make = grid.fingerprint_of

    def record(inputs):
        seen.append(copy.deepcopy(inputs))
        return make(inputs)

    monkeypatch.setattr(grid, "fingerprint_of", record)
    config = grid.load_inputs(TRIO, catalog_path=frozen.CATALOG, tables_root=root, document=document, procs=False)[0]
    [inputs] = seen
    assert inputs["level"] == 55 and make(inputs) == config.fingerprint
    for level in (54, 56, 50):
        assert make({**inputs, "level": level}) != config.fingerprint  # (the same file hashes, another level)
    assert make({**inputs, "level": 55}) == config.fingerprint
    assert len({make({**inputs, "level": level}) for level in (50, 54, 55, 56)}) == 4


def test_the_fingerprint_differs_between_two_values_of_the_spell_knowledge(tmp_path, document):
    control(tmp_path, document)
    data = levels.data_at_55()
    other = copy.deepcopy(data)
    next(rule for rule in other["rules"] if rule["id"] == "level.spell_knowledge")["value"] = 49
    one = root_at(tmp_path / "one", data)
    two = root_at(tmp_path / "two", other)
    spells = json.loads((two / "derived" / "client" / "effect-spells.json").read_text(encoding="utf-8"))
    spells["cap"] = 49  # (the file's cap is the learn limit: a root that says 49 holds a file made for 49)
    (two / "derived" / "client" / "effect-spells.json").write_text(json.dumps(spells), encoding="utf-8")
    assert fingerprint(one, document) != fingerprint(two, document)
    # the known spells of the two differ too (the filter is the learn limit's), which is what the fingerprint stands for
    assert len(grid.load_inputs(TRIO, catalog_path=frozen.CATALOG, tables_root=one, document=document, procs=False)[0].spells["spells"]) > len(
        grid.load_inputs(TRIO, catalog_path=frozen.CATALOG, tables_root=two, document=document, procs=False)[0].spells["spells"]
    )


def test_the_fingerprint_differs_when_a_class_of_the_class_table_changes(tmp_path, document, monkeypatch, root55):
    before = fingerprint(root55, document)
    table = json.loads(rules_module.LEVELS_PATH.read_text(encoding="utf-8"))
    row = next(row for row in table["classes"] if row["id"] == "stats.hard_cap")
    row["class"] = "carried"  # (free to carried: the same rule, read the same, said another way)
    changed = tmp_path / "levels.json"
    changed.write_text(json.dumps(table), encoding="utf-8")
    monkeypatch.setattr(rules_module, "LEVELS_PATH", changed)
    assert fingerprint(root55, document) != before
    monkeypatch.undo()
    assert fingerprint(root55, document) == before  # (and it is the file, not the process: the same table gives the same fingerprint again)


def test_the_fingerprint_differs_when_one_value_of_the_level_55_spell_file_changes(tmp_path, document, root55):
    control(tmp_path, document)
    before = fingerprint(root55, document)
    changed = levels.root_at_55(tmp_path / "root")
    path = changed / "derived" / "client" / "spells-l55.json"
    spells = json.loads(path.read_text(encoding="utf-8"))
    effect = next(effect for spell in spells["spells"] for effect in spell["effects"] if effect["value"] is not None)
    effect["value"] += 1
    path.write_text(json.dumps(spells), encoding="utf-8")
    assert fingerprint(changed, document) != before


def test_the_same_inputs_give_the_same_fingerprint(root55, document):
    assert fingerprint(root55, document) == fingerprint(root55, document)
