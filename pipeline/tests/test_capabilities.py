"""Tests for what each class can do (``rules/capabilities.json``, ``rules/capabilities.schema.json`` and ``trioforge.capabilities``): the schema and the loader, how three classes are
combined into one row, the filters of the trio finder and the suggested swaps.

The counts of the filters are worked out here from the classes that the data file names, written out in the test and not read from the module under test.
"""

from __future__ import annotations

import copy
import itertools
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from trioforge import capabilities as caps_module
from trioforge.capabilities import CapabilitiesError, load
from trioforge.classes import CLASS_CODES

REPO = Path(__file__).resolve().parents[2]
FILE = REPO / "rules" / "capabilities.json"
SCHEMA = REPO / "rules" / "capabilities.schema.json"

TRIOS = list(itertools.combinations(CLASS_CODES, 3))
CHECKED = {"CLR", "ENC", "SHD", "BRD"}


@pytest.fixture(scope="module")
def document():
    return json.loads(FILE.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def caps():
    return load()


def small():
    """A document of two capabilities for three classes' worth of cells, made by hand (an invented one, valid against the schema); the rest of the classes hold nothing, which the schema allows."""
    cells = {"WAR": {"taunt": {"has": True, "value": 215, "evidence": [{"skill": "Taunt", "id": 73, "cap": 215}]}, "slow": {"has": False}}}
    classes = {code: {"checked": False, "cells": cells.get(code, {})} for code in CLASS_CODES}
    classes["ENC"]["cells"] = {
        "taunt": {"has": False},
        "slow": {"has": True, "value": 65, "evidence": [{"spell": "Shiftless Deeds", "level": 43}]},
    }
    classes["SHM"]["cells"] = {"slow": {"has": True, "value": 75, "evidence": [{"spell": "Togor's Insects", "level": 38}]}}
    return {
        "version": "2026-12-14",
        "seal": "client",
        "source": [{"kind": "client-file", "ref": "spells_us.txt"}],
        "date": "2026-12-14",
        "status": "active",
        "learn_limit": 50,
        "skill_level": 55,
        "notes": "invented",
        "capabilities": [
            {"key": "taunt", "group": "Fighting", "covers": "Taunts", "detail": "skill up to {value}", "lacks": "taunt"},
            {"key": "slow", "group": "Debuffs", "covers": "Slows an enemy", "detail": "by {value} percent", "lacks": "a slow"},
        ],
        "classes": classes,
    }


# ---- the schema and the loader -----------------------------------------------------------------------------------------------------------------------------------


def test_the_schema_is_a_valid_schema_and_the_committed_file_passes_it(document):
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    errors = [error.message for error in Draft202012Validator(schema).iter_errors(document)]
    assert errors == []


def test_the_file_carries_a_seal_a_source_and_a_date_in_the_style_of_the_rules_file(document):
    assert document["seal"] == "client"
    assert {source["kind"] for source in document["source"]} == {"client-file"}
    assert document["date"] == document["version"]
    assert document["status"] == "active"
    assert document["learn_limit"] == 50 and document["skill_level"] == 55


def test_every_class_is_in_the_file_and_only_the_four_that_were_checked_are_marked(caps):
    assert set(caps.classes) == set(CLASS_CODES)
    assert {code for code in CLASS_CODES if caps.checked(code)} == CHECKED


def test_a_cell_holds_only_what_the_file_may_say(caps):
    for code in CLASS_CODES:
        for key, cell in caps.cells[code].items():
            assert key in caps.keys
            if not cell.has:
                assert cell.value is None and not cell.self_only and cell.evidence == ()
                continue
            assert cell.evidence, f"{code} {key}: a yes with no evidence"
            for one in cell.evidence:
                if one.kind == "spell":
                    assert 1 <= one.level <= caps.learn_limit, f"{code} {key}: {one.name} is learned at {one.level}"
                else:
                    assert one.kind == "skill" and one.cap > 0 and one.skill_id > 0


def test_the_file_holds_only_what_the_loader_reads_back_exactly(caps, document):
    assert [capability.key for capability in caps.capabilities] == [entry["key"] for entry in document["capabilities"]]
    cells = sum(len(cell_map) for cell_map in caps.cells.values())
    assert cells == sum(len(entry["cells"]) for entry in document["classes"].values())


@pytest.mark.parametrize(
    "change, message",
    [
        (lambda d: d.update(seal="model"), "seal"),
        (lambda d: d.update(learn_limit=51), "learn_limit"),
        (lambda d: d.update(unknown=1), "unknown"),
        (lambda d: d["classes"].pop("BER"), "BER"),
        (lambda d: d["capabilities"].append(dict(d["capabilities"][0])), "twice"),
        (lambda d: d["classes"]["WAR"]["cells"].update(nothing={"has": False}), "nothing"),
        (lambda d: d["classes"]["WAR"]["cells"]["taunt"].update(evidence=[]), "evidence"),
        (lambda d: d["classes"]["WAR"]["cells"]["slow"].update(value=3), "value"),
        (lambda d: d["classes"]["ENC"]["cells"]["slow"]["evidence"][0].update(level=51), "level"),
        (lambda d: d["classes"]["ENC"]["cells"]["slow"]["evidence"][0].update(level=0), "level"),
        (lambda d: d["classes"]["WAR"]["cells"]["taunt"]["evidence"][0].update(cap=0), "cap"),
        (lambda d: d["classes"]["WAR"].update(checked="yes"), "checked"),
        (lambda d: d["capabilities"][0].update(detail="up to {price}"), "detail"),
        (lambda d: d["capabilities"][0].update(covers=""), "covers"),
    ],
)
def test_a_file_that_drifts_is_refused(change, message, tmp_path):
    document = small()
    change(document)
    path = tmp_path / "capabilities.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(CapabilitiesError, match=message):
        load(path)


def test_a_small_valid_file_loads(tmp_path):
    path = tmp_path / "capabilities.json"
    path.write_text(json.dumps(small()), encoding="utf-8")
    loaded = load(path)
    assert loaded.keys == ("taunt", "slow")
    assert loaded.cell("ENC", "slow").value == 65
    assert loaded.cell("ENC", "slow").evidence[0].name == "Shiftless Deeds"
    assert loaded.cell("BER", "slow") is None  # nothing is known of it


def test_a_duplicate_key_is_refused_and_so_is_text_that_is_not_json(tmp_path):
    path = tmp_path / "capabilities.json"
    path.write_text('{"version": "a", "version": "b"}', encoding="utf-8")
    with pytest.raises(CapabilitiesError, match="repeats"):
        load(path)
    path.write_text("{nope", encoding="utf-8")
    with pytest.raises(CapabilitiesError, match="JSON"):
        load(path)


# ---- combining three classes -------------------------------------------------------------------------------------------------------------------------------------


@pytest.fixture()
def tiny(tmp_path):
    path = tmp_path / "capabilities.json"
    path.write_text(json.dumps(small()), encoding="utf-8")
    return load(path)


def test_a_trio_takes_the_best_of_its_three_classes_and_names_the_class(tiny):
    rows = {row.capability.key: row for row in tiny.combine(("WAR", "ENC", "SHM"))}
    assert rows["slow"].state == "covers"
    assert rows["slow"].classes == ("SHM",)  # 75 beats 65: the larger, not the sum (140)
    assert rows["slow"].cells[0].value == 75
    assert rows["taunt"].classes == ("WAR",)


def test_values_are_never_added_across_classes(tiny):
    row = {row.capability.key: row for row in tiny.combine(("ENC", "SHM", "WAR"))}["slow"]
    assert [cell.value for cell in row.cells] == [75]
    assert row.cells[0].value < 65 + 75


def test_a_tie_names_every_class_that_has_the_best_value(tmp_path):
    document = small()
    document["classes"]["SHM"]["cells"]["slow"]["value"] = 65
    path = tmp_path / "capabilities.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    row = {row.capability.key: row for row in load(path).combine(("WAR", "ENC", "SHM"))}["slow"]
    assert row.classes == ("SHM", "ENC")  # in the order of the classes (the Shaman comes before the Enchanter)
    assert len(row.cells) == 2


def test_a_spell_that_works_on_others_beats_a_self_only_one_of_the_same_value(tmp_path):
    document = small()
    document["classes"]["ENC"]["cells"]["slow"].update(value=65)
    document["classes"]["SHM"]["cells"]["slow"].update(value=65, self_only=True)
    path = tmp_path / "capabilities.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    row = {row.capability.key: row for row in load(path).combine(("WAR", "ENC", "SHM"))}["slow"]
    assert row.classes == ("ENC",)  # the Shaman's is for itself only: it does not tie with the Enchanter's, which works on anyone
    document["classes"]["SHM"]["cells"]["slow"].update(value=75)
    path.write_text(json.dumps(document), encoding="utf-8")
    row = {row.capability.key: row for row in load(path).combine(("WAR", "ENC", "SHM"))}["slow"]
    assert row.classes == ("SHM",)  # a larger value still wins, for itself only or not


def test_a_capability_lacks_only_when_every_class_is_known_to_lack_it(tiny):
    rows = {row.capability.key: row for row in tiny.combine(("WAR", "ENC", "SHM"))}
    assert rows["taunt"].state == "covers"
    rows = {row.capability.key: row for row in tiny.combine(("ENC", "BER", "SHM"))}
    assert rows["taunt"].state == "unknown"  # the Berserker has no cell: it is not said to lack it
    assert rows["taunt"].classes == ()


def test_two_classes_that_both_say_no_make_a_lack(tmp_path):
    document = small()
    document["classes"]["SHM"]["cells"]["taunt"] = {"has": False}
    document["classes"]["BER"]["cells"] = {"taunt": {"has": False}}
    path = tmp_path / "capabilities.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    rows = {row.capability.key: row for row in load(path).combine(("ENC", "SHM", "BER"))}
    assert rows["taunt"].state == "lacks"


def test_a_self_only_cell_is_kept_apart_from_one_that_works_on_others(tmp_path):
    document = small()
    document["classes"]["ENC"]["cells"]["slow"]["self_only"] = True
    path = tmp_path / "capabilities.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    loaded = load(path)
    assert loaded.cell("ENC", "slow").self_only is True
    condition = caps_module.Condition("slow", 60, others=True)
    assert loaded.class_passes("ENC", condition) is False
    assert loaded.class_passes("SHM", condition) is True


def test_the_committed_file_gives_the_three_examples(caps):
    rows = {row.capability.key: row for row in caps.combine(("WAR", "CLR", "ENC"))}
    assert rows["haste"].classes == ("ENC",) and rows["haste"].cells[0].value == 60
    assert rows["slow"].classes == ("ENC",)
    assert rows["resurrection"].classes == ("CLR",) and rows["resurrection"].cells[0].value == 90
    assert rows["taunt"].classes == ("WAR",)
    assert rows["feign_death"].state == "lacks"
    assert rows["snare"].state == "lacks"
    rows = {row.capability.key: row for row in caps.combine(("MNK", "ROG", "BER"))}
    assert rows["feign_death"].classes == ("MNK",)
    assert rows["backstab"].classes == ("ROG",)
    assert rows["heal_single"].state == "lacks"
    assert rows["dual_wield"].classes == ("MNK",)  # 252 against 230


def test_no_row_of_a_trio_names_a_class_that_is_not_in_it(caps):
    for trio in TRIOS:
        for row in caps.combine(trio):
            assert set(row.classes) <= set(trio)
            assert len(row.cells) == len(row.classes)


# ---- the filters -------------------------------------------------------------------------------------------------------------------------------------------------

#: the classes each filter needs one of (per condition), written out from the data file by hand. Every number is then counted from these sets and nothing of the module under test.
HEALERS_500 = {"CLR", "DRU", "PAL", "SHM"}
HASTE_40 = {"ENC", "SHM"}
SLOW_60 = {"ENC", "SHM"}  # (the Necromancer's slow works on undead only: it is no slow that a filter counts)
MEZ = {"BRD", "ENC", "NEC"}
REZ_90 = {"CLR"}
PORTERS = {"DRU", "WIZ"}
FEIGN = {"MNK", "NEC", "SHD"}
TAUNT = {"WAR", "PAL", "RNG", "SHD"}


def count(*groups):
    """The trios that have a class of every group."""
    return sum(1 for trio in TRIOS if all(set(trio) & group for group in groups))


def test_the_counts_of_the_filters_are_the_ones_worked_out_from_the_classes(caps):
    by_key = {entry.key: entry for entry in caps_module.FILTERS}
    expected = {
        "heal-500": count(HEALERS_500),
        "haste-40": count(HASTE_40),
        "slow-60": count(SLOW_60),
        "mez": count(MEZ),
        "rez-90": count(REZ_90),
        "port-evac": count(PORTERS),
        "feign": count(FEIGN),
        "taunt": count(TAUNT),
    }
    for key, number in expected.items():
        passed = sum(1 for trio in TRIOS if caps.trio_passes(by_key[key], trio))
        assert passed == number, key
    assert expected["heal-500"] == 340 and expected["haste-40"] == 196 and expected["slow-60"] == 196 and expected["rez-90"] == 105


def test_the_classes_a_filter_needs_are_those_the_data_says(caps):
    by_key = {entry.key: entry for entry in caps_module.FILTERS}
    sets = {"heal-500": HEALERS_500, "haste-40": HASTE_40, "slow-60": SLOW_60, "mez": MEZ, "rez-90": REZ_90, "feign": FEIGN, "taunt": TAUNT}
    for key, wanted in sets.items():
        (condition,) = by_key[key].conditions
        assert {code for code in CLASS_CODES if caps.class_passes(code, condition)} == wanted, key


def test_dual_wield_with_double_attack_asks_for_each_skill_of_the_trio_not_of_one_class(caps):
    by_key = {entry.key: entry for entry in caps_module.FILTERS}
    flt = by_key["dw-da"]
    dual = {"WAR", "RNG", "MNK", "BRD", "ROG", "BST"}
    double = {"WAR", "PAL", "RNG", "SHD", "MNK", "ROG", "BER"}
    assert count(dual, double) == sum(1 for trio in TRIOS if caps.trio_passes(flt, trio))
    assert caps.trio_passes(flt, ("BRD", "PAL", "ENC"))  # one class dual wields, another attacks twice
    assert not caps.trio_passes(flt, ("BRD", "CLR", "ENC"))


def test_a_haste_that_only_works_on_the_caster_does_not_count_as_haste_for_others(caps):
    by_key = {entry.key: entry for entry in caps_module.FILTERS}
    assert caps.cell("PAL", "haste").self_only is True
    assert not caps.trio_passes(by_key["haste-40"], ("WAR", "PAL", "MNK"))
    assert caps.trio_passes(by_key["haste-40"], ("WAR", "PAL", "ENC"))


def test_no_filter_asks_for_a_capability_that_is_not_in_the_file(caps):
    for flt in caps_module.FILTERS:
        assert flt.conditions and flt.label
        for condition in flt.conditions:
            assert condition.capability in caps.keys


def test_filter_keys_are_unique_and_short_enough_for_an_address(caps):
    keys = [flt.key for flt in caps_module.FILTERS]
    assert len(set(keys)) == len(keys)
    assert all(len(key) <= 12 and key == key.lower() and key.replace("-", "").isalnum() for key in keys)


def test_plate_armour_is_not_a_filter_because_the_data_has_it_from_a_secondary_source_only(caps):
    assert "armour" not in caps.keys
    assert all(flt.key != "plate" for flt in caps_module.FILTERS)


# ---- swapping one class ------------------------------------------------------------------------------------------------------------------------------------------


def test_a_swap_keeps_two_classes_and_gains_something_the_trio_lacks(caps):
    trio = ("WAR", "CLR", "ENC")
    found = caps.swaps(trio, live=None)
    assert set(found) == set(trio)

    def level(row):
        return ("limited" if row.limited else "full") if row.state == "covers" else row.state

    before = {row.capability.key: level(row) for row in caps.combine(trio)}
    for out, swaps in found.items():
        assert len(swaps) <= 3
        for swap in swaps:
            assert swap.out == out and swap.into not in trio
            assert set(swap.trio) == (set(trio) - {out}) | {swap.into}
            after = {row.capability.key: level(row) for row in caps.combine(swap.trio)}
            assert swap.gains and all(before[key] in ("lacks", "limited") and after[key] == "full" for key in swap.gains)
            assert all(before[key] == "full" and after[key] in ("lacks", "limited") for key in swap.losses)
            assert all(before[key] == "full" and after[key] == "unknown" for key in swap.maybe)


def test_swaps_are_ranked_by_what_they_gain_less_what_they_lose_and_the_best_comes_first(caps):
    found = caps.swaps(("SHD", "CLR", "SHM"), live=None)
    for swaps in found.values():
        nets = [len(swap.gains) - len(swap.losses) for swap in swaps]
        assert nets == sorted(nets, reverse=True)


def test_a_swap_only_names_a_trio_that_has_a_page(caps):
    live = {"clr-shd-shm", "shd-shm-nec"}
    found = caps.swaps(("CLR", "SHD", "SHM"), live=live)
    for swaps in found.values():
        for swap in swaps:
            assert "-".join(code.lower() for code in swap.trio) in live
    assert [swap.into for swap in found["CLR"]] == ["NEC"]
    assert caps.swaps(("CLR", "SHD", "SHM"), live=set()) == {"CLR": [], "SHD": [], "SHM": []}


def test_the_slug_of_a_trio_is_in_the_order_of_the_classes(caps):
    swap = caps.swaps(("CLR", "SHD", "SHM"), live=None)["CLR"][0]
    assert swap.slug == "-".join(code.lower() for code in sorted(swap.trio, key=CLASS_CODES.index))


# ---- the counts that are reported ---------------------------------------------------------------------------------------------------------------------------------


def test_the_counts_of_kept_cells_are_the_ones_of_the_file(caps, document):
    kept = {code: len(entry["cells"]) for code, entry in document["classes"].items()}
    assert sum(kept.values()) == sum(len(cells) for cells in caps.cells.values())
    assert all(number <= len(caps.keys) for number in kept.values())


def test_the_loader_does_not_change_the_document_it_was_given(tmp_path):
    original = small()
    snapshot = copy.deepcopy(original)
    path = tmp_path / "capabilities.json"
    path.write_text(json.dumps(original), encoding="utf-8")
    load(path)
    assert original == snapshot


# ---- a spell that works on some creatures only ---------------------------------------------------------------------------------------------------------------------


def restricted_file(tmp_path, **changes):
    """The small document with the Necromancer's slow of 70 for undead only beside the Enchanter's of 65 and the Shaman's of 75 (a Shaman, an Enchanter and a Necromancer are in the document)."""
    document = small()
    document["classes"]["NEC"]["cells"] = {"slow": {"has": True, "value": 70, "only": "undead", "evidence": [{"spell": "Shackle of Spirit", "level": 38}]}, "taunt": {"has": False}}
    for code, change in changes.items():
        document["classes"][code]["cells"].update(change)
    path = tmp_path / "capabilities.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return load(path)


def test_the_file_may_say_a_spell_is_for_undead_animals_or_summoned_creatures_only_and_nothing_else(tmp_path):
    document = small()
    for word in ("undead", "animals", "summoned creatures"):
        document["classes"]["NEC"]["cells"] = {"slow": {"has": True, "value": 70, "only": word, "evidence": [{"spell": "Shackle of Spirit", "level": 38}]}}
        path = tmp_path / "capabilities.json"
        path.write_text(json.dumps(document), encoding="utf-8")
        assert load(path).cell("NEC", "slow").only == word
    for bad in ({"has": True, "value": 70, "only": "plants", "evidence": [{"spell": "A", "level": 3}]}, {"has": False, "only": "undead"}):
        document["classes"]["NEC"]["cells"] = {"slow": bad}
        path.write_text(json.dumps(document), encoding="utf-8")
        with pytest.raises(CapabilitiesError, match="only"):
            load(path)


def test_a_cell_for_some_creatures_only_passes_no_filter(tmp_path):
    caps = restricted_file(tmp_path)
    condition = caps_module.Condition("slow", 60)
    assert caps.cell("NEC", "slow").has and caps.cell("NEC", "slow").value == 70
    assert caps.class_passes("NEC", condition) is False  # 70 is more than 60, and it is for undead only
    assert caps.class_passes("ENC", condition) is True
    flt = caps_module.Filter("slow-60", "x", "slow", (condition,))
    assert caps.trio_passes(flt, ("WAR", "NEC", "ENC")) is True  # through the Enchanter
    assert caps.trio_passes(flt, ("WAR", "NEC", "BER")) is False  # the Necromancer's alone is no slow for the filter


def test_a_cell_for_some_creatures_only_does_not_win_a_row_over_one_that_is_not(tmp_path):
    caps = restricted_file(tmp_path)
    row = {row.capability.key: row for row in caps.combine(("WAR", "ENC", "NEC"))}["slow"]
    assert row.state == "covers" and row.classes == ("ENC",) and row.limited is False  # 65 for anyone beats 70 for undead only
    assert row.cells[0].value == 65


def test_a_row_that_only_a_limited_cell_makes_says_so_and_is_neither_a_lack_nor_a_full_cover(tmp_path):
    caps = restricted_file(tmp_path)
    row = {row.capability.key: row for row in caps.combine(("WAR", "NEC", "BER"))}["slow"]
    assert row.state == "covers" and row.classes == ("NEC",) and row.limited is True and row.cells[0].only == "undead"
    full = {row.capability.key: row for row in caps.combine(("WAR", "ENC", "NEC"))}["slow"]
    assert full.limited is False


def test_two_limited_cells_of_the_same_number_are_both_named_with_their_own_creatures(tmp_path):
    document = small()
    document["classes"]["PAL"]["cells"] = {"slow": {"has": True, "value": 52, "only": "undead", "evidence": [{"spell": "A", "level": 9}]}}
    document["classes"]["DRU"]["cells"] = {"slow": {"has": True, "value": 52, "only": "animals", "evidence": [{"spell": "B", "level": 1}]}}
    path = tmp_path / "capabilities.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    row = {row.capability.key: row for row in load(path).combine(("PAL", "DRU", "WAR"))}["slow"]
    assert row.classes == ("PAL", "DRU") and [cell.only for cell in row.cells] == ["undead", "animals"] and row.limited is True


def swap_file(tmp_path):
    """Three capabilities (taunt, slow and stun) for six classes, made up: the Enchanter's slow works on anyone and the Necromancer's on undead only (and the Necromancer stuns), the Warrior taunts,
    the Berserker stuns and has no cell for the taunt or the slow, and the Shadow Knight and the Shaman are known to have none of the three."""
    document = small()
    document["capabilities"].append({"key": "stun", "group": "Crowd control", "covers": "Stuns enemies", "lacks": "a stun"})
    none = {"taunt": {"has": False}, "slow": {"has": False}, "stun": {"has": False}}
    document["classes"]["WAR"]["cells"] = {**none, "taunt": {"has": True, "value": 215, "evidence": [{"skill": "Taunt", "id": 73, "cap": 215}]}}
    document["classes"]["ENC"]["cells"] = {**none, "slow": {"has": True, "value": 65, "evidence": [{"spell": "Shiftless Deeds", "level": 43}]}}
    document["classes"]["NEC"]["cells"] = {
        **none,
        "slow": {"has": True, "value": 70, "only": "undead", "evidence": [{"spell": "Shackle of Spirit", "level": 38}]},
        "stun": {"has": True, "value": 50, "evidence": [{"spell": "Dazzle", "level": 20}]},
    }
    document["classes"]["SHD"]["cells"] = dict(none)
    document["classes"]["SHM"]["cells"] = dict(none)
    document["classes"]["BER"]["cells"] = {"stun": {"has": True, "value": 55, "evidence": [{"spell": "Skull Bash", "level": 30}]}}
    path = tmp_path / "capabilities.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return load(path)


def test_a_slow_for_undead_only_is_a_gain_to_swap_a_full_one_in_for(tmp_path):
    caps = swap_file(tmp_path)
    into = {swap.into: swap for swap in caps.swaps(("NEC", "SHD", "SHM"), live=None, limit=20)["SHM"]}
    assert into["ENC"].gains == ("slow",)  # an Enchanter's slow is for anyone: the trio had one for undead only


def test_a_full_slow_that_becomes_one_for_undead_only_is_a_loss(tmp_path):
    caps = swap_file(tmp_path)
    swap = {swap.into: swap for swap in caps.swaps(("ENC", "SHD", "SHM"), live=None, limit=20)["ENC"]}["NEC"]
    assert swap.gains == ("stun",) and swap.losses == ("slow",) and swap.maybe == ()


def test_a_swap_that_may_give_up_something_says_so_when_the_new_class_has_no_cell_for_it(tmp_path):
    caps = swap_file(tmp_path)
    lost = {swap.into: swap for swap in caps.swaps(("ENC", "SHD", "SHM"), live=None, limit=20)["ENC"]}["BER"]
    assert lost.gains == ("stun",) and lost.losses == () and lost.maybe == ("slow",)  # the Berserker has no cell for the slow, and the Enchanter's goes
    taunt = next(swap for swap in caps.swaps(("WAR", "SHD", "SHM"), live=None, limit=20)["WAR"] if swap.into == "BER")
    assert taunt.gains == ("stun",) and taunt.maybe == ("taunt",) and taunt.losses == () and taunt.slug == "shd-shm-ber"
