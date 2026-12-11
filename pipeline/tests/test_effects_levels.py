"""The effects layer at a level that is not its spell file's: the level a spell is learned at and the level a character casts at are two things.

The effects file (``derived/client/effect-spells.json``) holds the class spells learned at the learn limit of the rules or below (``level.spell_knowledge``: 55 in the live rules since the spells of levels 51 to 55 are counted; the
first release at level 55 held it at 50). A character is level 55 for what it casts (the values of its spells, the level an item asks for, the level an item's own effect is cast at) and knows the spells of the learn limit. No
attribute or argument of ``trioforge/effects`` is both: the judgment says ``level`` and ``learn_cap``, the spell book says its ``learn_cap`` and is asked for its class spells at a cast level. The two numbers are the same in the live
rules, so the tests that hold them apart read a document that says 50 (``j55_at_50`` and ``book_at_50``), as the live document did.
"""

from __future__ import annotations

import ast
import copy
import json
from pathlib import Path

import pytest

import frozen
import levels
from trioforge import rules as rules_module
from trioforge.effects import derive, donors, layer, score
from trioforge.effects import spells as sp
from trioforge.effects.judgment import Judgment
from trioforge.precompute import grid

REPO = Path(__file__).resolve().parents[2]
EFFECTS = REPO / "pipeline" / "trioforge" / "effects"
LIVE_SPELLS = REPO / "derived" / "client" / "effect-spells.json"
LEVEL_55_FILE = REPO / "derived" / "client" / "spells-l55.json"
TRIO = ("PAL", "MNK", "BER")


def effects_modules(directory=EFFECTS):
    """Every module of ``effects/`` and of any folder below it, in a fixed order: what the scans of this file read."""
    return sorted(directory.rglob("*.py"))


@pytest.fixture(scope="module")
def j55():
    """The judgment of the live rules: level 55 with the spell knowledge of level 55."""
    return Judgment.from_rules(levels.rules_at_55())


@pytest.fixture(scope="module")
def j55_at_50():
    """The judgment of the live rules at level 55 with the spell knowledge of level 50: the live document as it was before the spells of levels 51 to 55 were counted."""
    document = levels.data_at_55()
    next(rule for rule in document["rules"] if rule["id"] == "level.spell_knowledge")["value"] = 50
    return Judgment.from_rules(rules_module.Rules(document))


@pytest.fixture(scope="module")
def j50():
    return Judgment.from_rules(frozen.rules())


@pytest.fixture(scope="module")
def book():
    """The class spells of the live file (learned at 55 or below), made for the learn limit the rules say."""
    return sp.SpellBook.load(LIVE_SPELLS, learn_cap=55)


@pytest.fixture(scope="module")
def book_at_50(book):
    """The rows of the live file read for a learn limit of 50: the class spells a file made for 50 holds (the book keeps the spells learned at its limit or below, so the rest of the rows are not read)."""
    return sp.SpellBook(book.rows, 50, book.source_sha256, book.derived_for)


@pytest.fixture(scope="module")
def frozen_book():
    return sp.SpellBook.load(frozen.CLIENT / "effect-spells.json", learn_cap=50)


# ---- the judgment says the level and the learn limit apart ---------------------------------------------------------------------------------------------


def test_the_judgment_has_a_level_and_a_learn_limit_and_the_spell_book_has_a_learn_limit(j55, j55_at_50, j50, book, book_at_50):
    assert (j55.level, j55.learn_cap) == (55, 55)  # (a character of level 55 that knows the spells of level 55)
    assert (j55_at_50.level, j55_at_50.learn_cap) == (55, 50)  # (and one of level 55 that knows the spells of level 50: the two are kept apart)
    assert (j50.level, j50.learn_cap) == (50, 50)
    assert book.learn_cap == 55 and book_at_50.learn_cap == 50
    assert not hasattr(j55, "cap") and not hasattr(book, "cap")


def test_no_attribute_and_no_argument_of_the_effects_layer_is_called_cap():
    """A name that is the learn limit in one place and the level in another is how the two were mixed: nothing in ``effects/`` is named ``cap`` any more (the key ``"cap"`` of the files is a string, not a name)."""
    found = cap_names()
    assert found == []


def cap_names(directory=EFFECTS):
    """Every use of the name ``cap`` (an attribute, an argument, a keyword, a variable) in the modules of ``directory`` and below: ``(module, line, kind)``."""
    found = []
    for path in effects_modules(directory):
        module = path.relative_to(directory).as_posix()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Attribute) and node.attr == "cap":
                found.append((module, node.lineno, "attribute"))
            elif isinstance(node, ast.arg) and node.arg == "cap":
                found.append((module, node.lineno, "argument"))
            elif isinstance(node, ast.keyword) and node.arg == "cap":
                found.append((module, node.lineno, "keyword"))
            elif isinstance(node, ast.Name) and node.id in ("CAP", "cap"):
                found.append((module, node.lineno, "name"))
    return found


def judgment_uses(directory=EFFECTS):
    """How many times each module of ``directory`` and below reads ``j.level`` and ``j.learn_cap``: ``{(module, attribute): count}``."""
    uses = {}
    for path in effects_modules(directory):
        module = path.relative_to(directory).as_posix()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Attribute) and node.attr in ("level", "learn_cap") and isinstance(node.value, ast.Name) and node.value.id == "j":
                uses[(module, node.attr)] = uses.get((module, node.attr), 0) + 1
    return uses


def test_the_scans_of_the_effects_modules_see_a_module_in_a_folder_below(tmp_path):
    (tmp_path / "deeper").mkdir()
    (tmp_path / "top.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "deeper" / "hidden.py").write_text("def f(cap):\n    return j.level + cap\n", encoding="utf-8")
    assert [path.relative_to(tmp_path).as_posix() for path in effects_modules(tmp_path)] == ["deeper/hidden.py", "top.py"]
    assert cap_names(tmp_path) == [("deeper/hidden.py", 1, "argument"), ("deeper/hidden.py", 2, "name")]
    assert judgment_uses(tmp_path) == {("deeper/hidden.py", "level"): 1}


def test_the_effects_modules_read_the_learn_limit_and_the_level_each_for_its_own_job():
    """Which of the two each reader of the judgment takes is a fact of the code, held here by reading it: the lists of spells a class casts, the late spells and the haste buffs are the learn limit; the level an
    item asks for to be used, and the level an item's own effect is cast at, are the character's."""
    uses = judgment_uses()
    assert set(uses) == {
        ("layer.py", "learn_cap"), ("layer.py", "level"), ("spells.py", "learn_cap"), ("score.py", "level"), ("donors.py", "level"), ("value.py", "level"),
        ("fixtures.py", "learn_cap"),  # (the book of the fixtures is loaded for the learn limit of the judgment)
    }


# ---- the file's cap must be the learn limit ------------------------------------------------------------------------------------------------------------


def test_a_spell_file_whose_cap_is_not_the_learn_limit_is_refused_at_load():
    path = frozen.CLIENT / "effect-spells.json"
    assert sp.SpellBook.load(path, learn_cap=50).learn_cap == 50
    for wrong in (49, 51, 55):
        with pytest.raises(ValueError, match="learn"):
            sp.SpellBook.load(path, learn_cap=wrong)


def test_the_cap_of_the_file_is_checked_against_the_learn_limit_of_the_rules_by_a_run(tmp_path, root55):
    """A live document that says 50 (``level.spell_knowledge``) is refused when a run reads its inputs, because the live spell file was made for 55; one that does not say is refused earlier, at the load of the rules (a strict document holds the rule: it no
    longer falls back to the level 55)."""
    data = levels.data_at_55()
    says_50 = copy.deepcopy(data)
    next(rule for rule in says_50["rules"] if rule["id"] == "level.spell_knowledge")["value"] = 50
    says_nothing = copy.deepcopy(data)
    says_nothing["rules"] = [rule for rule in says_nothing["rules"] if rule["id"] != "level.spell_knowledge"]
    good = grid.load_inputs(TRIO, catalog_path=frozen.CATALOG, tables_root=root55, procs=False)[0]
    assert good.level == 55
    for number, (document, message) in enumerate(((says_50, "learn"), (says_nothing, r"level\.spell_knowledge"))):
        root = levels.root_at_55(tmp_path / f"root{number}", rules=document)
        with pytest.raises(ValueError, match=message):
            grid.load_inputs(TRIO, catalog_path=frozen.CATALOG, tables_root=root, procs=False)


# ---- class spells valued at the cast level, learned at the learn limit ---------------------------------------------------------------------------------


def hand(level):
    """The magnitude of ten class spells, worked out by hand for a caster of ``level`` from the base, the formula and the maximum of the client's text. The formulas used (a base ``b``, the caster's level ``L``):
    101: b + L/2 (whole division), 102: b + L, 104: b + 3L, 109: b + L/4, 119: b + L/8, 110: b + L/5, 109 of a haste: the same; each stopped by its maximum when it has one; the duration formulas 10 and
    5: 3L + 10 and 2 ticks. A magnitude is the sum of the effect numbers of the kind the layer reads (the stat effects of a buff, the haste above 100, the run speed, the hit points of a heal over time over
    all its ticks)."""
    return {
        # Skin like Rock: armor class 16 +L/2 up to 25, maximum hit points 40 +L (the instant hit points of the same spell are not a stat)
        263: min(25, 16 + level // 2) + (40 + level),
        # Insight: WIS 1 +L/4 up to 14, INT 1 +L/8 up to 12
        175: min(14, 1 + level // 4) + min(12, 1 + level // 8),
        # Brilliance: the same two numbers the other way about (INT +L/4 up to 14, WIS +L/8 up to 12)
        33: min(12, 1 + level // 8) + min(14, 1 + level // 4),
        # Augmentation: haste 115 +L/4 up to 128, the magnitude is what is above 100
        10: min(128, 115 + level // 4) - 100,
        # Share Wolf Form: run speed 30 +L/2 up to 60
        428: min(60, 30 + level // 2),
        # Armor of the Faithful: maximum hit points 105 +3L up to 275, armor class 75 flat
        2505: min(275, 105 + 3 * level) + 75,
        # Center: armor class 13 +L/2 up to 20, maximum hit points 35 +L up to 105
        219: min(20, 13 + level // 2) + min(105, 35 + level),
        # Daring: armor class 17 +L/2 up to 30, maximum hit points 65 +L up to 135
        89: min(30, 17 + level // 2) + min(135, 65 + level),
        # Regeneration: 0 +L/4 up to 9 hit points a tick, for 3L+10 ticks (up to 205)
        144: min(9, level // 4) * min(205, 3 * level + 10),
        # Hymn of Restoration: 1 +L/5 hit points a tick, for 2 ticks
        7: (1 + level // 5) * 2,
    }


PINNED = {
    55: {263: 120, 175: 21, 33: 21, 10: 28, 428: 57, 2505: 345, 219: 110, 89: 150, 144: 1575, 7: 24},
    50: {263: 115, 175: 20, 33: 20, 10: 27, 428: 55, 2505: 330, 219: 105, 89: 145, 144: 1440, 7: 22},
}


def test_the_hand_sums_are_what_the_numbers_pinned_here_say():
    assert hand(55) == PINNED[55] and hand(50) == PINNED[50]
    assert all(PINNED[55][spell] != PINNED[50][spell] for spell in PINNED[55])  # (spells whose number at 55 is not the one at 50)


def test_the_base_the_formula_and_the_maximum_the_hand_sums_use_are_those_of_the_level_55_file():
    """The inputs of :func:`hand` read off the client's file, so that the arithmetic above is of these spells and these numbers."""
    document = json.loads(LEVEL_55_FILE.read_text(encoding="utf-8"))
    effects = {
        spell["id"]: [(e["spa"], e["base"], e["formula"], e["max"]) for e in spell["effects"] if e["name"] != "LIMIT"] for spell in document["spells"] if spell["id"] in PINNED[55]
    }
    assert effects[263] == [(1, 16, 101, 25), (69, 40, 102, 0), (79, 40, 102, 0)]
    assert effects[175] == [(9, 1, 109, 14), (8, 1, 119, 12)] and effects[33] == [(9, 1, 119, 12), (8, 1, 109, 14)]
    assert effects[10] == [(11, 115, 109, 128), (6, 5, 101, 30), (1, 5, 101, 30)]
    assert effects[428][1] == (3, 30, 101, 60)
    assert effects[2505] == [(69, 105, 104, 275), (1, 75, 100, 75), (79, 105, 104, 275)]
    assert effects[219] == [(1, 13, 101, 20), (69, 35, 102, 105), (79, 35, 102, 105)]
    assert effects[89] == [(1, 17, 101, 30), (69, 65, 102, 135), (79, 65, 102, 135)]
    assert effects[144] == [(0, 0, 109, 9)] and effects[7] == [(0, 1, 110, 0)]


def magnitudes(spell_book, j, cast_level):
    spells = {spell["id"]: spell for spell in spell_book.class_spells(cast_level)}
    return {number: sp.classify_spell(spells[number], j)["magnitude"] for number in PINNED[55]}


def test_class_spells_are_valued_for_the_cast_level_55_with_a_learn_limit_of_50(book_at_50, j55_at_50):
    assert magnitudes(book_at_50, j55_at_50, j55_at_50.level) == hand(55) == PINNED[55]


def test_class_spells_are_valued_for_the_cast_level_55_with_a_learn_limit_of_55(book, j55):
    """The ten spells of level 50 or below keep the numbers of a caster of 55 when the spells of levels 51 to 55 are known too."""
    assert magnitudes(book, j55, j55.level) == hand(55) == PINNED[55]


def test_the_same_class_spells_on_the_frozen_root_are_valued_for_level_50(frozen_book, j50):
    assert magnitudes(frozen_book, j50, j50.level) == hand(50) == PINNED[50]


def test_which_spells_a_class_has_follows_the_learn_limit_and_what_they_are_worth_follows_the_cast_level(book_at_50):
    book = book_at_50
    at_50, at_55 = book.class_spells(50), book.class_spells(55)
    assert [spell["id"] for spell in at_50] == [spell["id"] for spell in at_55]  # (the spells: the learn limit's; the file holds nothing above it)
    assert all(min(spell["levels"].values()) <= 50 for spell in at_55)
    assert [spell["effects"] for spell in at_50] != [spell["effects"] for spell in at_55]  # (the numbers: the cast level's)
    assert book.class_spells(55) is book.class_spells(55) and book.class_spells(50) is not book.class_spells(55)  # (one set for each cast level, kept)


def test_with_a_learn_limit_of_55_a_class_has_the_spells_learned_at_levels_51_to_55_too_and_the_same_ones_at_any_cast_level(book, book_at_50):
    at_50, at_55 = book.class_spells(50), book.class_spells(55)
    assert [spell["id"] for spell in at_50] == [spell["id"] for spell in at_55]  # (the spells are the learn limit's: the cast level moves their numbers only)
    assert all(min(spell["levels"].values()) <= 55 for spell in at_55)
    above = [spell for spell in at_55 if min(spell["levels"].values()) > 50]
    assert above and {spell["id"] for spell in above} == {spell["id"] for spell in at_55} - {spell["id"] for spell in book_at_50.class_spells(55)}


def row(spell_id, name, levels_of):
    return {"id": spell_id, "name": name, "cast_ms": 3000, "mana": 100, "dur": [3, 400], "ben": 1, "res": 0, "tgt": 5, "sk": 0, "lv": levels_of, "fx": [[1, 69, 100, 0, 101, 0]]}


def test_a_spell_learned_above_the_learn_limit_is_not_a_class_spell_of_the_judgment(j55_at_50):
    """The spell book of a file made for 50 has no spell learned at 52; a book made for 55 has it, and then the judgment of a learn limit of 50 does not count it among the spells a class casts, a judgment of 55 does."""
    rows = [row(1, "Early", {"CLR": 40}), row(2, "Late", {"CLR": 52})]
    big = sp.SpellBook(rows, 55)
    small = sp.SpellBook(rows, 50)
    assert [spell["id"] for spell in small.class_spells(55)] == [1] and [spell["id"] for spell in big.class_spells(55)] == [1, 2]
    spells = big.class_spells(55)
    counted = sp.class_profile(spells, "CLR", j55_at_50)
    assert counted["total"] == 1  # (learn limit 50: the spell of 52 is not counted though the class level is 55)
    document = levels.data_at_55()
    next(rule for rule in document["rules"] if rule["id"] == "level.spell_knowledge")["value"] = 55
    wide = Judgment.from_rules(rules_module.Rules(document))
    assert (wide.level, wide.learn_cap) == (55, 55)
    assert sp.class_profile(spells, "CLR", wide)["total"] == 2
    assert (wide.level, wide.learn_cap) == (levels.rules_at_55().get("level.current"), rules_module.learn_limit(levels.rules_at_55()))  # (a limit of 55 is the live one)


# ---- the level an item asks for is the character's -----------------------------------------------------------------------------------------------------


def invented_item():
    return {
        "key": "w99001", "name": "An invented ring", "classes": ["ALL"], "slots": ["FINGER"], "tier_rule": "drop", "weapon": None,
        "sources": {"drops": [{"zone": "A zone", "npcs": []}], "sold_by": [], "quests": [], "crafted": []},
        "effects": [{"kind": "proc", "name": "Flame Shock", "raw": "Effect: Flame Shock (Combat, Casting Time: Instant) at Level 45 Required Level: 53"}],
    }


def test_an_item_that_asks_for_level_53_is_usable_at_level_55_with_a_learn_limit_of_50_or_55_and_refused_at_level_50(book, book_at_50, frozen_book, j55, j55_at_50, j50):
    for spell_book, j, usable in ((book_at_50, j55_at_50, True), (book, j55, True), (frozen_book, j50, False)):
        effects, _ = donors.build_effects([invented_item()], spell_book, j)
        (effect,) = effects
        assert effect["items"][0]["req_level"] == 53
        assert layer.offerable(effect, j) is usable
        context = layer.build_context(effects, spell_book, j)
        table = score.proc_table(effects, context, spell_book, j, ("WAR", "CLR", "SHM"))
        assert (table is not None and any(donor.key == "w99001" for donor in table.donors)) is usable


def test_the_level_an_items_own_effect_is_cast_at_is_the_characters_and_untouched_by_the_learn_limit(book, book_at_50, j55, j55_at_50):
    """An effect with no cast level is cast at the level of the character (55), not at the learn limit (50 or 55): its spell is worked out for a caster of 55."""
    for spell_book, j in ((book_at_50, j55_at_50), (book, j55)):
        item = invented_item()
        item["effects"] = [{"kind": "click", "name": "Skin like Rock", "raw": "Effect: Skin like Rock (Must Equip, Casting Time: Instant)"}]
        (effect,), _ = donors.build_effects([item], spell_book, j)
        assert effect["magnitude"] == PINNED[55][263] and effect["cast_level"] is None
        item["effects"][0]["raw"] = "Effect: Skin like Rock (Must Equip, Casting Time: Instant) at Level 30"
        (effect,), _ = donors.build_effects([item], spell_book, j)
        assert effect["magnitude"] == min(25, 16 + 30 // 2) + (40 + 30)  # (a cast level the item names stays what it is)


def test_the_site_file_names_the_learn_limit_as_its_cap(book, book_at_50, j55, j55_at_50):
    """The page reads the ``cap`` of ``effects.json`` as the highest level of a spell the lists were made for (the ceiling of a focus): the learn limit."""
    from trioforge.effects import files

    for spell_book, j, limit in ((book_at_50, j55_at_50, 50), (book, j55, 55)):
        built = files.build({"version": "x", "license": "l", "attribution": "a", "items": [dict(invented_item(), evidence={"level": "wiki"})]}, spell_book, j, "rules")
        assert files.shared_document(built)["cap"] == limit


def test_the_derive_command_names_the_learn_limit_it_writes():
    assert not hasattr(derive, "LEARN_CAP")  # (the command holds no limit of its own: it reads the learn limit of the rules it is given, and the tests of test_effects_files.py hold that)
    live = rules_module.learn_limit(levels.rules_at_55())
    assert live == 55 and json.loads(LIVE_SPELLS.read_text(encoding="utf-8"))["cap"] == live
