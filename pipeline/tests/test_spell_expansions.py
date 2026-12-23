"""Spells of later expansions are not counted: the rule ``level.spell_expansions``, the expansion column of the client's spell text, and the readers that follow it.

The client's spell text gives each spell the expansion it comes from (column 137: 1 is the original game, 2 is Rulers of Kunark, 3 and above are the expansions after it). The text also gives class levels 51 to 55
to spells of expansions that the game does not have, so a kit counts a spell learned at level 51 or above only when its expansion is one the rule lists. A spell learned at 50 or below is as it was.
The documents of these tests are made in memory from the live rules (:mod:`levels`) or the frozen ones; the spell rows are invented.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

import frozen
import levels
from trioforge import rules as rules_module
from trioforge.effects import derive
from trioforge.rules import Rules, RulesError
from trioforge.sources import client_spells as cs
from trioforge.sources import client_tables as ct

REPO = Path(__file__).resolve().parents[2]
CLIENT = REPO / "derived" / "client"
CLASS_ORDER = "WAR CLR PAL RNG SHD DRU MNK BRD ROG SHM NEC WIZ MAG ENC BST BER".split()
RULE = "level.spell_expansions"
MAX_HP = "1|69|250|0|100|0"


def rule_of(data, rule_id):
    return next(rule for rule in data["rules"] if rule["id"] == rule_id)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def with_value(value):
    """The live document at level 55 with the value of the rule replaced."""
    data = levels.data_at_55()
    rule_of(data, RULE)["value"] = value
    return data


GOOD = {"in_game": [1, 2], "from_level": 51}


# ---- the rule ------------------------------------------------------------------------------------------------------------------------------------


def test_the_live_rule_lists_the_original_game_and_rulers_of_kunark_from_level_51():
    rule = rule_of(levels.live_data(), RULE)
    assert rule["value"] == GOOD and rule["status"] == "active" and rule["date"] == "2026-12-14"
    assert rule["seal"] == "client"
    assert {"kind": "client-file", "ref": "spells_us.txt"} in rule["source"]  # (the column is the client's own data)
    assert any(entry["kind"] == "public-text" for entry in rule["source"])  # (that the later expansions are not in the game is a public statement)
    assert rule_of(levels.live_data(), "level.spell_knowledge")["notes"].count("expansion") >= 1  # (the learn limit's notes say which spells it counts)


def test_the_rule_is_read_as_the_expansions_and_the_level_they_are_held_to():
    found = rules_module.spell_expansions(levels.rules_at_55())
    assert found == rules_module.SpellExpansions(frozenset({1, 2}), 51)
    for expansion, level, counts in (
        (1, 55, True), (2, 51, True), (2, 55, True),  # (the original game and Rulers of Kunark)
        (3, 51, False), (3, 55, False), (9, 53, False),  # (an expansion after them, from level 51)
        (3, 50, True), (8, 40, True),  # (a spell learned at 50 or below is not asked)
        (0, 51, False), (-1, 55, False),  # (an expansion the text does not give is not one of the game's)
    ):
        assert found.counts(expansion, level) is counts, (expansion, level)


def test_the_frozen_document_holds_no_rule_and_the_reader_says_none():
    rules = frozen.rules()
    assert not rules.has(RULE) and rules_module.spell_expansions(rules) is None


@pytest.mark.parametrize(
    "value",
    [
        2, "1 and 2", True, None, [1, 2],  # (not an object)
        {"in_game": [1, 2]}, {"from_level": 51}, {}, {**GOOD, "other": 1},  # (exactly the two terms)
        {"in_game": [], "from_level": 51}, {"in_game": "12", "from_level": 51}, {"in_game": {"1": 1}, "from_level": 51},  # (a list, and not empty)
        {"in_game": [1, 1], "from_level": 51}, {"in_game": [1.0, 2], "from_level": 51}, {"in_game": [True, 2], "from_level": 51}, {"in_game": ["1", 2], "from_level": 51},
        {"in_game": [0, 1], "from_level": 51}, {"in_game": [-1, 1], "from_level": 51}, {"in_game": [1, 100], "from_level": 51},  # (a whole number from 1 to 99)
        {"in_game": [1, 2], "from_level": 0}, {"in_game": [1, 2], "from_level": 51.0}, {"in_game": [1, 2], "from_level": "51"}, {"in_game": [1, 2], "from_level": True}, {"in_game": [1, 2], "from_level": 100},
    ],
)
def test_a_value_that_is_not_the_expansions_and_a_level_is_refused_by_the_loader(value):
    with pytest.raises(RulesError, match=r"level\.spell_expansions"):
        Rules(with_value(value))


def test_a_strict_document_without_the_rule_is_refused_and_a_document_that_is_not_strict_may_not_hold_it():
    data = levels.data_at_55()
    data["rules"] = [rule for rule in data["rules"] if rule["id"] != RULE]
    with pytest.raises(RulesError, match=r"level\.spell_expansions"):
        Rules(data)
    held = json.loads(frozen.RULES_FILE.read_text(encoding="utf-8"))
    held["rules"].append(copy.deepcopy(rule_of(levels.live_data(), RULE)))
    with pytest.raises(RulesError, match=r"level\.spell_expansions.*strict"):
        Rules(held)  # (the frozen world counts every spell it has: a rule that would drop some is a rule of a strict document)


def test_a_superseded_rule_is_history_and_is_not_held_to_the_shape():
    data = with_value("old")
    rule_of(data, RULE)["status"] = "superseded"
    rules = Rules(data)
    with pytest.raises(KeyError):
        rules_module.spell_expansions(rules)  # (nothing answers for a retired rule)


def test_the_rule_is_a_carried_one_in_the_table_of_levels():
    row = next(row for row in json.loads((REPO / "rules" / "levels.json").read_text(encoding="utf-8"))["classes"] if row["id"] == RULE)
    assert row["class"] == "carried" and row["reason"].strip()


# ---- the column of the client's text -------------------------------------------------------------------------------------------------------------------


def spell_line(spell_id, name, classes, effects, *, expansion="0", width=174):
    fields = ["0"] * width
    fields[0], fields[1], fields[11], fields[12], fields[28], fields[30] = str(spell_id), name, "3", "720", "1", "5"
    for position in range(16):
        fields[36 + position] = "255"
    for code, level in classes.items():
        fields[36 + CLASS_ORDER.index(code)] = str(level)
    fields[cs.EXPANSION] = str(expansion)
    fields[-1] = effects
    return "^".join(fields)


def write_spells(path, *lines):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes("".join(line + "\r\n" for line in lines).encode("utf-8"))
    return path


@pytest.fixture
def small_files(monkeypatch):
    for name in dict(ct.MINIMUM_ROWS):
        monkeypatch.setitem(ct.MINIMUM_ROWS, name, 1)


def test_the_expansion_is_column_137_of_the_text():
    assert cs.EXPANSION == 137 and cs.MIN_FIELDS > cs.EXPANSION


def test_a_kept_spell_carries_its_expansion(tmp_path, small_files):
    path = write_spells(tmp_path / "spells_us.txt", spell_line(1001, "Test Boon", {"CLR": 53}, MAX_HP, expansion=2), spell_line(1002, "Test Gift", {"CLR": 20}, MAX_HP, expansion=-1))
    first, second = cs.read_beneficial(path, 55)["spells"]
    assert (first["id"], first["expansion"]) == (1001, 2) and (second["id"], second["expansion"]) == (1002, -1)


@pytest.mark.parametrize("written", ["x", "1.5", "", "256", "-2", "1" * 50])
def test_an_expansion_that_is_not_a_whole_number_from_minus_1_to_255_is_an_error_naming_the_line_of_a_kept_spell(tmp_path, small_files, written):
    path = write_spells(tmp_path / "spells_us.txt", spell_line(1001, "Test Boon", {"CLR": 53}, MAX_HP, expansion=written))
    with pytest.raises(ValueError, match=r"line 1.*expansion"):
        cs.read_beneficial(path, 55)


def test_the_expansion_of_a_spell_that_is_not_kept_is_not_looked_at(tmp_path, small_files):
    path = write_spells(tmp_path / "spells_us.txt", spell_line(1001, "Test Boon", {"CLR": 53}, MAX_HP), spell_line(1002, "Nobody's", {}, MAX_HP, expansion="junk"))
    assert [spell["id"] for spell in cs.read_beneficial(path, 55)["spells"]] == [1001]


# ---- the known spells ---------------------------------------------------------------------------------------------------------------------------------


def record(spell_id, classes, expansion=None):
    spell = {"id": spell_id, "name": f"Invented {spell_id}", "classes": dict(classes), "target": 5, "duration_ticks": 720, "permanent": False, "effects": [], "stacking": []}
    if expansion is not None:
        spell["expansion"] = expansion
    return spell


RULE_VALUE = rules_module.SpellExpansions(frozenset({1, 2}), 51)


def document():
    return {
        "level": 55,
        "unknown_formulas": {},
        "spells": [
            record(1, {"CLR": 40}, 3),  # (learned before the line: counted, whatever its expansion)
            record(2, {"CLR": 53}, 2),  # (Rulers of Kunark)
            record(3, {"CLR": 53}, 1),  # (the original game)
            record(4, {"CLR": 53, "DRU": 40}, 8),  # (a later expansion: the Cleric's 53 goes, the Druid's 40 stays)
            record(5, {"DRU": 55}, 7),  # (a later expansion and no class left)
            record(6, {"DRU": 51}, 0),  # (no expansion in the text: not one of the game's)
            record(7, {"CLR": 51, "SHM": 50}, 4),
        ],
    }


def test_known_at_drops_a_class_learned_from_the_line_whose_expansion_is_not_in_the_game_and_a_spell_with_no_class_left():
    known = cs.known_at(document(), 55, RULE_VALUE)
    assert {spell["id"]: spell["classes"] for spell in known["spells"]} == {1: {"CLR": 40}, 2: {"CLR": 53}, 3: {"CLR": 53}, 4: {"DRU": 40}, 7: {"SHM": 50}}
    assert known["level"] == 55


def test_known_at_follows_the_learn_limit_and_the_expansions_together():
    more = document()
    more["spells"] += [record(8, {"WAR": 52}, 1), record(9, {"WAR": 53}, 1), record(10, {"BRD": 52}, 12)]
    known = cs.known_at(more, 52, RULE_VALUE)
    assert {spell["id"]: spell["classes"] for spell in known["spells"]} == {1: {"CLR": 40}, 4: {"DRU": 40}, 7: {"SHM": 50}, 8: {"WAR": 52}}  # (the limit leaves 53 out, the expansions leave 51 and 52 of a later one out)


def test_known_at_with_no_expansions_is_what_it_was():
    assert cs.known_at(document(), 55) == document()
    assert cs.known_at(document(), 55, None) == document()
    assert {spell["id"] for spell in cs.known_at(document(), 50)["spells"]} == {1, 4, 7}


def test_known_at_is_a_copy_whatever_it_drops():
    before = copy.deepcopy(document())
    source = document()
    cs.known_at(source, 55, RULE_VALUE)["spells"][0]["classes"].clear()
    assert source == before


def test_a_limit_below_the_line_needs_no_expansion_in_the_file_and_one_at_or_above_it_refuses_a_spell_without():
    bare = {"level": 55, "unknown_formulas": {}, "spells": [record(1, {"CLR": 40}), record(2, {"CLR": 50})]}
    assert cs.known_at(bare, 50, RULE_VALUE) == bare  # (nothing is asked of a spell learned at 50 or below: the files of the frozen world have no column)
    with pytest.raises(ValueError, match=r"expansion"):
        cs.known_at(bare, 55, RULE_VALUE)  # (a file made before the column: derive it again)


@pytest.mark.parametrize("written", [None, True, "2", 2.0])
def test_a_file_whose_expansion_is_not_a_whole_number_is_refused_at_a_limit_that_asks_for_it(written):
    bad = {"level": 55, "unknown_formulas": {}, "spells": [{**record(1, {"CLR": 53}), "expansion": written}]}
    with pytest.raises(ValueError, match=r"expansion"):
        cs.known_at(bad, 55, RULE_VALUE)


def test_a_text_whose_column_of_expansions_is_not_where_it_was_is_refused():
    """A patch that puts a column in the middle of the file moves column 137: three spells of known origin must read as they do, in a whole file."""
    name = Path("spells_us.txt")
    cs.check_expansion_column(name, {200: "1", 1708: "2", 5731: "8"}, 74033)
    with pytest.raises(ValueError, match=r"column 137.*spell 1708 reads '0', not 2"):
        cs.check_expansion_column(name, {200: "1", 1708: "0", 5731: "8"}, 74033)
    with pytest.raises(ValueError, match=r"spell 5731 is not in the file"):
        cs.check_expansion_column(name, {200: "1", 1708: "2"}, 74033)  # (a whole file has all three)
    cs.check_expansion_column(name, {200: "1"}, 50)  # (a text of a few invented spells has none to check, and one that has any holds them to their numbers)
    with pytest.raises(ValueError, match="spell 200"):
        cs.check_expansion_column(name, {200: "5"}, 50)
    assert cs.EXPANSION_PINS == {200: 1, 1708: 2, 5731: 8}
    whole = read(CLIENT / "spells-l55.json")["spells"]
    assert {spell["id"]: spell["expansion"] for spell in whole if spell["id"] in cs.EXPANSION_PINS} == {1708: 2}  # (the committed file of beneficial spells has the one of the three that is beneficial and learned by a class, and agrees)


def test_known_spells_reads_the_rule_of_its_document(root55):
    live = cs.known_spells(root55 / "derived" / "client", levels.rules_at_55())
    whole = read(CLIENT / "spells-l55.json")
    assert live == cs.known_at(whole, 55, rules_module.spell_expansions(levels.rules_at_55())) and len(live["spells"]) < len(whole["spells"])


def test_the_live_known_spells_hold_no_class_learned_from_level_51_of_an_expansion_the_game_does_not_have(root55):
    known = cs.known_spells(root55 / "derived" / "client", levels.rules_at_55())
    expansion = {spell["id"]: spell["expansion"] for spell in read(CLIENT / "spells-l55.json")["spells"]}
    kept = [(spell["id"], code, learned) for spell in known["spells"] for code, learned in spell["classes"].items() if learned >= 51]
    assert kept and all(expansion[spell_id] in (1, 2) for spell_id, _, _ in kept)
    assert all(learned <= 55 for _, _, learned in kept)


def test_the_spells_of_a_later_expansion_that_a_kit_counted_are_not_counted_and_a_kunark_spell_is(root55):
    known = {spell["id"]: spell for spell in cs.known_spells(root55 / "derived" / "client", levels.rules_at_55())["spells"]}
    whole = {spell["id"]: spell for spell in read(CLIENT / "spells-l55.json")["spells"]}
    for spell_id, name in ((4064, "Austerity"), (1288, "Divine Glory"), (1431, "Form of the Great Bear"), (1819, "Primal Essence"), (4063, "Call of Darkness"), (2879, "Phantasmal Armor"), (1409, "Gift of Insight")):
        assert whole[spell_id]["name"] == name and spell_id not in known, name  # (in the text for a class at 51 to 55, from an expansion after Rulers of Kunark)
    assert whole[1708]["name"] == "Aanya's Quickening" and known[1708]["classes"] == {"ENC": 53}  # (Rulers of Kunark: counted as before)
    assert known[1534]["name"] == "Yaulp IV" and known[1568]["name"] == "Regrowth"


def test_a_level_50_list_is_the_same_under_the_rule_and_without_it(root55):
    rules = levels.rules_at_55()
    assert cs.known_spells(root55 / "derived" / "client", rules, 50) == read(CLIENT / "spells-l50.json")


# ---- the spells the effects layer reads ------------------------------------------------------------------------------------------------------------------


def test_the_derived_reader_leaves_a_class_out_of_a_spell_of_a_later_expansion_from_the_line_and_keeps_the_spell_a_wiki_item_names(tmp_path, small_files):
    path = write_spells(
        tmp_path / "spells_us.txt",
        spell_line(1, "Early", {"WIZ": 40}, "1|0|-200|0|100|0", expansion=5),  # (before the line: counted)
        spell_line(2, "Late Kunark", {"WIZ": 53}, "1|0|-200|0|100|0", expansion=2),
        spell_line(3, "Late Later", {"WIZ": 53, "MAG": 40}, "1|0|-200|0|100|0", expansion=7),  # (the Wizard's 53 goes, the Magician's 40 stays)
        spell_line(4, "Late Gone", {"WIZ": 54}, "1|0|-200|0|100|0", expansion=9),  # (no class left: not a class spell)
        spell_line(5, "Named Late", {"WIZ": 54}, "1|0|-200|0|100|0", expansion=9),  # (a wiki item names it: the row stays, with no class)
    )
    rows = derive.read_rows(path, {"Named Late"}, learn_cap=55, expansions=RULE_VALUE)
    assert [(row["id"], row["name"], row["lv"]) for row in rows] == [(1, "", {"WIZ": 40}), (2, "", {"WIZ": 53}), (3, "", {"MAG": 40}), (5, "Named Late", {})]
    again = derive.read_rows(path, {"Named Late"}, learn_cap=55)
    assert [(row["id"], row["lv"]) for row in again] == [(1, {"WIZ": 40}), (2, {"WIZ": 53}), (3, {"WIZ": 53, "MAG": 40}), (4, {"WIZ": 54}), (5, {"WIZ": 54})]  # (no rule: every class, as before)


def test_the_derived_file_records_the_expansions_it_was_made_for_and_the_frozen_rules_record_none(tmp_path, small_files):
    client, catalog = tmp_path / "client", tmp_path / "catalog.json"
    write_spells(client / "spells_us.txt", spell_line(1, "Early", {"WIZ": 40}, "1|0|-200|0|100|0", expansion=5), spell_line(2, "Late", {"WIZ": 53}, "1|0|-200|0|100|0", expansion=7), spell_line(3, "Edge", {"WIZ": 50}, "1|0|-200|0|100|0", expansion=7))
    catalog.write_text(json.dumps({"items": []}), encoding="utf-8")
    live_rules = tmp_path / "rules.json"
    live_rules.write_text(json.dumps(levels.data_at_55()), encoding="utf-8")
    assert derive.generate(client, tmp_path / "live", catalog, "2026-12-14", live_rules) == "effect-spells.json: 2 spells"
    made = read(tmp_path / "live" / "effect-spells.json")
    assert made["cap"] == 55 and made["expansions"] == GOOD and [row["id"] for row in made["spells"]] == [1, 3]  # (the spell learned at 50 is as it was, whatever its expansion; the one learned at 53 of a later expansion is gone)
    assert derive.generate(client, tmp_path / "old", catalog, "2026-12-14", frozen.RULES_FILE) == "effect-spells.json: 2 spells"
    old = read(tmp_path / "old" / "effect-spells.json")
    assert "expansions" not in old and old["cap"] == 50 and [row["id"] for row in old["spells"]] == [1, 3]  # (a document with no rule records none: it counts every class spell to its cap)


def test_a_run_refuses_an_effect_spell_file_whose_expansions_are_not_the_rules(tmp_path):
    """The file selects its class spells by the expansions of the rule it was made under, as it does by the learn limit: a file made under other expansions, or under none, is refused by the readers of a run
    that give the rule (the precompute, the release build and the fixtures), as a file made for another cap is."""
    from trioforge.effects import spells as sp

    rules = levels.rules_at_55()
    expansions = rules_module.spell_expansions(rules)
    path = CLIENT / "effect-spells.json"
    assert sp.SpellBook.load(path, learn_cap=rules_module.learn_limit(rules), expansions=expansions).learn_cap == 55
    for other in ({"in_game": [1, 2, 3], "from_level": 51}, {"in_game": [1, 2], "from_level": 52}, None):
        document = read(path)
        if other is None:
            del document["expansions"]  # (a file made before the rule)
        else:
            document["expansions"] = other
        changed = tmp_path / "effect-spells.json"
        changed.write_text(json.dumps(document), encoding="utf-8")
        with pytest.raises(ValueError, match="level.spell_expansions"):
            sp.SpellBook.load(changed, learn_cap=55, expansions=expansions)
        assert sp.SpellBook.load(changed, learn_cap=55).learn_cap == 55  # (a caller that gives no expansions asks nothing of the record)
    frozen_made = frozen.CLIENT / "effect-spells.json"
    assert sp.SpellBook.load(frozen_made, learn_cap=50, expansions=None).learn_cap == 50  # (the frozen world has no rule and its file no record)
    with pytest.raises(ValueError, match="level.spell_expansions"):
        sp.SpellBook.load(frozen_made, learn_cap=50, expansions=expansions)


def test_the_committed_effect_spells_are_made_for_the_rule_and_agree_with_the_spell_file_of_level_55():
    made = read(CLIENT / "effect-spells.json")
    assert made["cap"] == 55 and made["expansions"] == rule_of(levels.live_data(), RULE)["value"]
    rule = rules_module.spell_expansions(levels.rules_at_55())
    whole = read(CLIENT / "spells-l55.json")
    rows = {row["id"]: row for row in made["spells"]}
    checked = 0
    for spell in cs.known_at(whole, 55, rule)["spells"]:
        if spell["id"] in rows:  # (a beneficial spell of the text: its classes up to 55 are the file's, with the later expansions left out)
            assert {code: learned for code, learned in rows[spell["id"]]["lv"].items() if learned <= 55} == spell["classes"], spell["id"]
            checked += 1
    assert checked > 300
    for spell in whole["spells"]:  # (a spell of a later expansion: no class that learns it from level 51 is in the effects file)
        if spell["id"] in rows and not rule.counts(spell["expansion"], 51):
            assert all(learned < 51 for learned in rows[spell["id"]]["lv"].values()), spell["id"]


# ---- what a kit loses -------------------------------------------------------------------------------------------------------------------------------

#: the own buffs that each class alone gains from the spells of levels 51 to 55 under the rule (what ``GAINED_OWN_BUFFS`` of test_known_spells.py counts in the whole file, less the fourteen the game does not have)
GAINED_UNDER_THE_RULE = {"WAR": 0, "CLR": 5, "PAL": 1, "RNG": 4, "SHD": 1, "DRU": 5, "MNK": 0, "BRD": 0, "ROG": 0, "SHM": 6, "NEC": 2, "WIZ": 2, "MAG": 3, "ENC": 3, "BST": 8, "BER": 0}
#: the fourteen own buffs of a class that stop being counted: (class, spell id, name). Seven are the ones the column of expansions of the client of 2026-12-09 gave away, and seven (Heroic Bond, Feral Pack, Strength of Nature,
#: Elemental Cloak for two classes, Familiar and Magi Ward) are the ones that the column of the client of 2026-12-14 corrected to an expansion that the game does not have
STOPPED = (
    ("PAL", 1288, "Divine Glory"), ("PAL", 4064, "Austerity"), ("SHM", 1431, "Form of the Great Bear"), ("SHM", 1819, "Primal Essence"),
    ("SHD", 4063, "Call of Darkness"), ("MAG", 2879, "Phantasmal Armor"), ("ENC", 1409, "Gift of Insight"),
    ("CLR", 1536, "Heroic Bond"), ("DRU", 4058, "Feral Pack"), ("RNG", 1397, "Strength of Nature"), ("MAG", 3582, "Elemental Cloak"),
    ("WIZ", 3582, "Elemental Cloak"), ("WIZ", 2557, "Familiar"), ("WIZ", 4070, "Magi Ward"),
)  # fmt: skip


def test_fourteen_own_buffs_of_a_class_are_no_longer_counted_and_the_other_own_buffs_are(root55):
    from trioforge.model.buffs import own_buffs

    rules = levels.rules_at_55()
    whole = read(CLIENT / "spells-l55.json")
    live = cs.known_spells(root55 / "derived" / "client", rules)
    old = cs.known_at(whole, 55)  # (what the learn limit alone counts)
    lost = {(code, buff.id) for code in GAINED_UNDER_THE_RULE for buff in own_buffs((code,), 55, old, rules)} - {(code, buff.id) for code in GAINED_UNDER_THE_RULE for buff in own_buffs((code,), 55, live, rules)}
    assert lost == {(code, spell_id) for code, spell_id, _ in STOPPED}
    names = {spell["id"]: spell["name"] for spell in whole["spells"]}
    assert all(names[spell_id] == name for _, spell_id, name in STOPPED)
    known50 = cs.known_at(whole, 50)
    gained = {code: len(own_buffs((code,), 55, live, rules)) - len(own_buffs((code,), 55, known50, rules)) for code in GAINED_UNDER_THE_RULE}
    assert gained == GAINED_UNDER_THE_RULE and sum(gained.values()) == 40  # (54 in the whole file, less 14)


def test_no_buff_set_of_any_class_at_level_55_holds_a_spell_learned_at_51_or_above_of_an_expansion_the_game_does_not_have(root55):
    """Every buff set that a kit is chosen with (the four sets and their haste twins: own, group, group and enchanter, raid), made the way the precompute makes them from the live files at level 55, for the 16 classes: a buff learned by a
    class from level 51 is of an expansion that the rule lists, whichever set it is in. A buff of the sets is a spell of the known list, whose classes the rule has already cut, and the check reads the expansion in the whole file of the level."""
    from trioforge.model.buffs import ALL_BUFF_SETS, keyed_buffsets

    rules = levels.rules_at_55()
    rule = rules_module.spell_expansions(rules)
    assert rule is not None and rule.from_level == 51 and rule.in_game == frozenset({1, 2})
    known = cs.known_spells(root55 / "derived" / "client", rules)
    expansion = {spell["id"]: spell["expansion"] for spell in read(CLIENT / "spells-l55.json")["spells"]}
    counted, late = set(), []
    for code in CLASS_ORDER:
        for key, chosen in keyed_buffsets((code,), 55, known, rules, ALL_BUFF_SETS).items():
            for buff in (*chosen.always_on, *chosen.optional):
                counted.add(buff.id)
                late += [(code, key, buff.name, learned) for _, learned in buff.classes if not rule.counts(expansion[buff.id], learned)]
    assert late == []
    classes = {spell["id"]: spell["classes"] for spell in known["spells"]}
    assert any(learned >= 51 and expansion[buff_id] == 2 for buff_id in counted for learned in classes[buff_id].values())  # (the check sees a spell of levels 51 to 55: Rulers of Kunark counts)
    assert not counted & {spell_id for _, spell_id, _ in STOPPED} and len(counted) > 50  # (and none of the spells that the rule has taken out is in a set)


def own_buff_set(trio, root):
    """The own buffs the precompute chooses among for ``trio`` on the tables root ``root`` (the live files at level 55): the set the kit is made with."""
    from trioforge.precompute import grid

    config = grid.load_inputs(trio, catalog_path=frozen.CATALOG, tables_root=root, procs=False)[0]
    return grid.Context(config, ("own",)).buffsets["own"]


def test_a_paladins_always_on_buffs_lose_the_800_hit_points_and_the_160_armor_class_of_a_spell_the_game_does_not_have(root55):
    chosen = own_buff_set(("PAL", "MNK", "BER"), root55)
    names = {buff.name for buff in (*chosen.always_on, *chosen.optional)}
    assert not names & {"Austerity", "Divine Glory"} and {"Armor of Faith", "Valor", "Symbol of Pinzarn", "Brell's Steadfast Aegis"} <= names
    totals = chosen.totals()
    assert (totals["AC"], totals["HP"], totals["STR"]) == (160, 652, 20)  # (190 and 950 while the two spells counted)


def test_the_always_on_buffs_of_an_enchanter_and_a_magician_follow_the_next_version_of_the_spells_that_are_gone(root55):
    chosen = own_buff_set(("MAG", "ENC", "WIZ"), root55)
    totals = chosen.totals()
    assert {buff.name for buff in chosen.always_on} >= {"Gift of Magic", "Phantom Armor"}
    assert not {buff.name for buff in (*chosen.always_on, *chosen.optional)} & {"Gift of Insight", "Phantasmal Armor"}
    assert (totals["AC"], totals["MANA"], totals["HPREG"], totals["MANAREG"]) == (202, 50, 5, 13)  # (227, 175, 6 and 15 while Gift of Insight and Phantasmal Armor counted, and 202, 125, 5 and 14 while Familiar, a wizard's spell of an expansion the game does not have, counted: the Lesser Familiar is the one a kit has)
