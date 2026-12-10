"""A damage bonus that an item page lists is one character's reading, not a fact of the item.

The game client works the bonus of a main hand out for the item window from the level of the character who looks at it (0 below level 28, else ``level / 100 x max(damage at the item's tier, level) x f x
min(delay, 50) / 40``, f 1.1 for a two-hander and 0.8 for a one-hander, shown rounded down), so a bonus a page lists is what one character saw at its own level with the item at tier 0. The live rules say
so (``weapons.listed_bonus``, false): the bonus of a main hand is always worked out from the character's level and the weapon's damage at its tier and its delay. A document that is not strict (the frozen
level-50 one) reads as it always did: a listed bonus counts.

The one place that decides is :func:`trioforge.model.items.at_tier` (through :func:`trioforge.model.items.counted_bonus`): the weapon of an item vector is made without the listed number when the rules say
so, so no reader downstream can take it. The tests below hold that for each reader, each with its arithmetic in a comment.
"""

from __future__ import annotations

import ast
import copy
import dataclasses
import itertools
import json
from fractions import Fraction as F
from pathlib import Path

import numpy as np
import pytest

import frozen
import trioforge.rules as rules_module
from trioforge.export import browser
from trioforge.model import formulas as fm
from trioforge.model import items as items_module
from trioforge.model import tables as tables_module
from trioforge.model import weapons
from trioforge.model.formulas import EvalProfile, PoolSpec
from trioforge.model.items import WeaponVec, at_tier
from trioforge.rules import Rules, RulesError
from trioforge.solver._highs import solve_milp
from trioforge.solver.model import BuildOptions, build_milp

REPO = Path(__file__).resolve().parents[2]
PACKAGE = REPO / "pipeline" / "trioforge"
RULE = "weapons.listed_bonus"
LEVEL = 55

LIVE = rules_module.load()  # (the live document: strict, at level 55)
FROZEN = frozen.rules()  # (the frozen level-50 document: not strict)


def live_data():
    return json.loads((REPO / "rules" / "rules.json").read_text(encoding="utf-8"))


def frozen_data():
    return json.loads(frozen.RULES_FILE.read_text(encoding="utf-8"))


def rule_of(data, rule_id):
    return next(rule for rule in data["rules"] if rule["id"] == rule_id)


_CATALOGS: dict[str, dict] = {}


def catalog(path: Path) -> dict[str, dict]:
    """The items of a catalog file by name (read once)."""
    if str(path) not in _CATALOGS:
        _CATALOGS[str(path)] = {item["name"]: item for item in json.loads(path.read_text(encoding="utf-8"))["items"]}
    return _CATALOGS[str(path)]


def live_item(name):
    return catalog(REPO / "derived" / "catalog.json")[name]


def frozen_item(name):
    return catalog(frozen.CATALOG)[name]


def weapon_item(name, skill, dmg, delay, bonus):
    """A catalog item that is nothing but a weapon (invented name): a one-hander fits either hand, a two-hander the main hand."""
    return {
        "key": f"x-{name}", "name": name, "slots": ["PRIMARY"] if skill.startswith("2H") else ["PRIMARY", "SECONDARY"], "classes": ["ALL"], "races": ["ALL"], "deity": None, "flags": [], "stats": {}, "sv": {}, "weight": 1.0,
        "weapon": {"skill": skill, "dmg": dmg, "delay": delay, "bonus": bonus}, "item_type": None, "item_type_source": None, "tier_rule": "drop",
    }  # fmt: skip


# ---- the rule and the loader -------------------------------------------------------------------------------------------------------------------------


def test_the_live_document_holds_the_rule_with_the_value_false_and_it_is_free():
    rule = rule_of(live_data(), RULE)
    assert rule["value"] is False and rule["status"] == "active" and rule["seal"] == "measured"
    assert rule["source"] == [{"kind": "game-client", "ref": "EverQuest Legends client, build of 2026-11-17: the client's own calculation"}]
    assert rule["title"].strip() and rule["notes"].strip() and "levels" not in rule
    assert LIVE.get(RULE) is False and LIVE.class_of(RULE) == "free"
    assert rules_module.load_classes()[RULE] == "free"  # (a row of rules/levels.json: a document with an id that has no row is refused)
    assert rules_module.listed_bonus_counts(LIVE) is False


def test_the_frozen_document_never_holds_the_rule_and_is_read_as_a_listed_bonus_counts():
    assert not FROZEN.strict and not FROZEN.has(RULE)
    assert rules_module.listed_bonus_counts(FROZEN) is True
    assert all(rule["id"] != RULE for rule in frozen_data()["rules"])  # (the file is not changed)


def test_a_strict_document_without_the_rule_is_refused_and_the_message_says_which_rule():
    data = live_data()
    data["rules"] = [rule for rule in data["rules"] if rule["id"] != RULE]
    with pytest.raises(RulesError, match=RULE.replace(".", r"\.")) as error:
        Rules(data)
    assert "strict" in str(error.value)


def test_a_strict_document_that_holds_the_rule_with_a_value_that_is_no_truth_value_is_refused():
    for bad in (0, "false", None, {"counts": False}):
        data = live_data()
        rule_of(data, RULE)["value"] = bad
        with pytest.raises(RulesError, match=RULE.replace(".", r"\.")):
            Rules(data)


def test_a_document_that_is_not_strict_reads_as_a_listed_bonus_counts_and_never_holds_the_rule():
    plain = Rules(frozen_data())
    assert rules_module.listed_bonus_counts(plain) is True
    data = frozen_data()
    data["rules"].append(copy.deepcopy(rule_of(live_data(), RULE)))
    with pytest.raises(RulesError, match=RULE.replace(".", r"\.")) as error:
        Rules(data)
    assert "not strict" in str(error.value)


def test_a_strict_document_may_say_true_and_then_a_listed_bonus_counts_again():
    data = live_data()
    rule_of(data, RULE)["value"] = True
    counted = Rules(data)
    assert rules_module.listed_bonus_counts(counted) is True
    vec = at_tier(live_item("Efreeti Zweihander"), 0, counted)
    assert vec.weapon.bonus == 30


def number_text(value):
    """``value`` (a Fraction that is a finite decimal) as the shortest decimal text: 121/200 -> '0.605'."""
    from decimal import Decimal

    return format((Decimal(value.numerator) / Decimal(value.denominator)).normalize(), "f")


def test_the_text_of_the_bonus_rule_gives_the_shortcut_of_the_documents_own_level_worked_out_from_the_rules_own_value():
    """The note of ``weapons.fallback_bonus`` says what the bonus is, for a weapon whose damage at its tier is at most the level, as a number of times the delay. The sentence is worked out here from the value of the
    rule and the level of the document, so the text cannot go stale at the next level: at 55, ``55/100 x 55 x 0.8 / 40`` = 0.605 for a one-hander and ``55/100 x 55 x 1.1 / 40`` = 0.831875 for a two-hander."""
    data = live_data()
    level = rule_of(data, "level.current")["value"]
    value = rule_of(data, "weapons.fallback_bonus")["value"]
    notes = rule_of(data, "weapons.fallback_bonus")["notes"]
    one = F(level, 100) * level * F(repr(value["one_handed"])) / 40
    two = F(level, 100) * level * F(repr(value["two_handed"])) / 40
    if level == LEVEL:
        assert (one, two) == (F(605, 1000), F(831875, 1000000))  # (the derivation, checked against the numbers worked out by hand)
    sentence = (
        f"At level {level}, for a weapon whose damage at its tier is at most {level}, this is {number_text(one)} x the delay for a one-hander and "
        f"{number_text(two)} x min(delay, {value['delay_cap']}) for a two-hander"
    )
    assert sentence in notes
    assert "At level 50" not in notes and "half the delay" not in notes  # (no number of the level before)


def test_the_text_of_the_bonus_rule_of_the_frozen_document_is_the_level_50_one_and_is_not_changed():
    notes = rule_of(frozen_data(), "weapons.fallback_bonus")["notes"]
    assert "At level 50, for a weapon whose damage is at most 50, this is half the delay for a one-hander and 0.6875 x min(delay, 50) for a two-hander." in notes


def test_the_note_of_the_weapon_damage_rule_says_the_main_hand_bonus_follows_the_damage_at_the_tier():
    """The damage of a weapon grows with the tier, and the bonus of a main hand grows with it once the damage is above the level (the rule Main-hand damage bonus): the delay is what does not change. The
    note names that rule by its title, as the rules page does; the frozen document keeps the words of the level-50 reading, where the listed bonus does not change."""
    live = rule_of(live_data(), "tier.weapon_damage_pct")["notes"]
    title = rule_of(live_data(), "weapons.fallback_bonus")["title"]
    assert title == "Main-hand damage bonus"
    assert f"(the rule {title})" in live and "Delay does not change" in live and "once that is above the level" in live
    assert "listed damage bonus do not change" not in live
    assert "Delay and the listed damage bonus do not change." in rule_of(frozen_data(), "tier.weapon_damage_pct")["notes"]


# ---- the live files at level 55: what the three kinds of weapon give ---------------------------------------------------------------------------------

NAKED = {k: 100 for k in "STR STA AGI DEX WIS INT CHA".split()}


def pools_of(trio):
    """The pools of a trio of classes (invented numbers: nothing but the weapon is scored, but the builder keeps only the items a class of the pools can wear)."""
    return {
        "HP": tuple(PoolSpec(code, 1500, 5.0) for code in trio),
        "MANA": tuple(PoolSpec(code, 900, 4.5, "WIS") for code in trio[:2]),
        "END": tuple(PoolSpec(code, 900, 4.5) for code in trio),
    }


def trio_of(vec):
    """A trio of classes that includes a class that can wear ``vec``."""
    first = sorted(vec.classes)[0]
    return (first, *[code for code in ("WAR", "CLR", "ENC", "PAL") if code != first][:2])


def profile55(weight=1, trio=("WAR", "CLR", "ENC"), **changes):
    """A level-55 profile that scores the weapon and nothing else (the damage weight 1: a coefficient is the index itself)."""
    base = dict(level=LEVEL, naked=NAKED, weights={"DMG": weight}, pools=pools_of(trio), dw_factor=F(3, 4))
    base.update(changes)
    return EvalProfile(**base)


def coefficient(vec, group, setup, haste=0, weight=1, level=LEVEL):
    """The objective coefficient the solver gives the column of ``vec`` in ``group`` (the model's own number)."""
    milp = build_milp(profile55(weight, trio_of(vec), level=level), [vec], setup, None, BuildOptions(any_rule="explicit", haste_assumed=haste))
    return milp.c[milp.index[(group, vec.key)]]


def every_reader(vec, hand, setup, haste=0):
    """The index of ``vec`` in a hand by both evaluators and the solver's coefficient (the same number three ways)."""
    first = weapons.damage_index_exact(vec, hand, setup, haste, LIVE, dw_factor=F(3, 4), level=LEVEL)
    second = fm.weapon_index(vec.weapon, hand.upper(), setup, haste, F(3, 4), level=LEVEL)
    third = coefficient(vec, hand.upper(), setup, haste)
    assert second == first and third == pytest.approx(float(first), rel=1e-12)
    return first


# Efreeti Zweihander: a two-hander of 24 damage at tier 0 (a tier grows the damage, 24 + 24 x 0 x 10 // 100 = 24) and a delay of 45; its page lists a bonus of 30, the value at level 50 (0.50 x 50 x 1.1 x
# 45 / 40 = 30.9375, shown 30). At level 55 the bonus is 0.55 x max(24, 55) x 1.1 x min(45, 50) / 40 = 0.55 x 55 x 1.1 x 1.125 = 37.434375, so the main-hand index at haste 0 is (24 + 37.434375) / 45 = 1.36520833...
# (the listed 30 would give (24 + 30) / 45 = 1.2).
def test_a_two_hander_that_lists_a_bonus_at_tier_0_has_the_bonus_of_the_level_in_both_evaluators_and_the_solver():
    vec = at_tier(live_item("Efreeti Zweihander"), 0, LIVE)
    assert (vec.weapon.dmg, vec.weapon.delay, vec.weapon.two_handed) == (24, 45, True)
    assert vec.weapon.bonus is None  # (the vector is made without the listed number: no reader downstream can take it)
    expected = (F(24) + F("37.434375")) / 45
    assert expected == F(491475, 360000)
    assert every_reader(vec, "primary", "2h") == expected
    assert every_reader(vec, "primary", "2h", haste=25) == expected * F(5, 4)  # (the haste multiplies the whole index)


# Rod of the Protecting Winds: a two-hander of 35 damage and a delay of 45, listed 30. At +10 the damage is 35 + 35 x 10 x 10 // 100 = 35 + 35 = 70 (tier.weapon_damage_pct 10, no minimum step), which is above the level, so
# the bonus is 0.55 x max(70, 55) x 1.1 x 45 / 40 = 0.55 x 70 x 1.1 x 1.125 = 47.64375 and the index (70 + 47.64375) / 45 = 2.614305555...; a listed bonus would keep the tier-0 number: (70 + 30) / 45 = 2.2222.
def test_a_two_hander_whose_damage_at_plus_10_is_above_the_level_takes_the_bonus_of_its_tiered_damage():
    vec = at_tier(live_item("Rod of the Protecting Winds"), 10, LIVE)
    assert (vec.weapon.dmg, vec.weapon.delay, vec.weapon.bonus) == (70, 45, None)
    expected = (F(70) + F("47.64375")) / 45
    assert expected == F(11764375, 4500000)
    assert every_reader(vec, "primary", "2h") == expected
    assert expected != F(70 + 30, 45)
    tier_0 = at_tier(live_item("Rod of the Protecting Winds"), 0, LIVE)
    assert (tier_0.weapon.dmg, every_reader(tier_0, "primary", "2h")) == (35, F(35) / 45 + F("37.434375") / 45)  # (at +0: 0.55 x max(35, 55) x 1.1 x 1.125 = 37.434375, the damage is under the level)


# Blade of Abrogation: a one-hander of 20 damage and a delay of 39, listed 19. At level 55 the bonus is 0.55 x max(20, 55) x 0.8 x min(39, 50) / 40 = 0.55 x 55 x 0.8 x 0.975 = 23.595, so the main-hand index is
# (20 + 23.595) / 39 = 1.1178205...; in the off hand (dual wield) it has no bonus and the factor 3/4 of the profile: 20 / 39 x 3 / 4.
def test_a_one_hander_that_lists_a_bonus_has_the_bonus_of_the_level_and_none_in_the_off_hand():
    vec = at_tier(live_item("Blade of Abrogation"), 0, LIVE)
    assert (vec.weapon.dmg, vec.weapon.delay, vec.weapon.two_handed, vec.weapon.bonus) == (20, 39, False, None)
    expected = (F(20) + F("23.595")) / 39
    assert expected == F(43595, 39000)
    assert every_reader(vec, "primary", "1h-shield") == expected
    assert every_reader(vec, "primary", "dw") == expected
    both = dataclasses.replace(vec, slots=frozenset({"PRIMARY", "SECONDARY"}))  # (the page lists the main hand alone: the off hand of dual wield needs a weapon that fits it)
    assert every_reader(both, "secondary", "dw") == F(20, 39) * F(3, 4)  # (the off hand: no bonus, the factor)


# A weapon that lists none (Efreeti Long Sword: a one-hander of 11 damage and a delay of 28) or a zero (an invented item: a listed zero counted as none before) is the formula before and after: at level 55
# 0.55 x max(11, 55) x 0.8 x 28 / 40 = 0.55 x 55 x 0.8 x 0.7 = 16.94 and the index (11 + 16.94) / 28; on the frozen root at level 50 it is 0.50 x max(11, 50) x 0.8 x 28 / 40 = 0.5 x 50 x 0.8 x 0.7 = 14 and (11 + 14) / 28.
@pytest.mark.parametrize("item", [live_item("Efreeti Long Sword"), weapon_item("zeroed", "1H Slashing", 11, 28, 0)], ids=["lists none", "lists a zero"])
def test_a_weapon_that_lists_none_or_a_zero_is_valued_by_the_formula_as_before(item):
    assert item["weapon"]["bonus"] in (None, 0) and (item["weapon"]["dmg"], item["weapon"]["delay"]) == (11, 28)
    vec = at_tier(item, 0, LIVE)
    assert vec.weapon.bonus is None
    assert every_reader(vec, "primary", "1h-shield") == (F(11) + F("16.94")) / 28
    old = at_tier(item, 0, FROZEN)
    assert not old.weapon.bonus  # (a listed zero was never a bonus)
    assert weapons.damage_index_exact(old, "primary", "1h-shield", 0, FROZEN, level=50) == F(11 + 14, 28)


# The Butcherblock Hammer is a hidden item (the wiki says it does not exist in the game) whose page lists a bonus of 113, a number no level gives. In a pool that includes hidden items (the owned set of an Upgrade
# request takes any item of the catalog) it is valued by the formula like the rest: a two-hander of 34 damage and a delay of 45: 0.55 x max(34, 55) x 1.1 x 1.125 = 37.434375, the index (34 + 37.434375) / 45.
def test_a_hidden_item_that_lists_a_bonus_no_level_gives_is_valued_by_the_formula_in_a_pool_with_hidden_items():
    from trioforge import upgrade

    items = [live_item("The Butcherblock Hammer"), live_item("Efreeti Zweihander")]
    assert items[0]["evidence"]["level"] == "hidden" and items[0]["weapon"]["bonus"] == 113
    index = upgrade.catalog_index(items)
    owned = upgrade.owned_set(index, [("w54722@0", 1), ("w16277@0", 1)], LIVE)
    by_key = {vec.key: vec for vec in owned}
    hidden = by_key["w54722"]
    assert hidden.weapon.bonus is None
    assert every_reader(hidden, "primary", "2h") == (F(34) + F("37.434375")) / 45
    # the same level and delay with a damage of 24 give the number of the Zweihander: the 113 reaches nothing
    assert every_reader(by_key["w16277"], "primary", "2h") == (F(24) + F("37.434375")) / 45


# ---- the frozen root at level 50: the published rows were made with the listed numbers -----------------------------------------------------------------


# On the frozen root the same three weapons take the listed number (a document that is not strict is read as it always was):
#   Efreeti Zweihander (24 damage, delay 45, lists 30): (24 + 30) / 45 = 1.2
#   Rod of the Protecting Winds at +10 (70 damage, delay 45, lists 30): (70 + 30) / 45 = 2.2222...
#   Blade of Abrogation (20 damage, delay 39, lists 19): (20 + 19) / 39 = 1
@pytest.mark.parametrize(
    ("name", "tier", "setup", "listed", "expected"),
    [
        ("Efreeti Zweihander", 0, "2h", 30, F(54, 45)),
        ("Rod of the Protecting Winds", 10, "2h", 30, F(100, 45)),
        ("Blade of Abrogation", 0, "1h-shield", 19, F(39, 39)),
    ],
)
def test_on_the_frozen_root_the_three_weapons_still_take_the_listed_number(name, tier, setup, listed, expected):
    item = frozen_item(name)
    vec = at_tier(item, tier, FROZEN)
    assert vec.weapon.bonus == listed
    assert weapons.damage_index_exact(vec, "primary", setup, 0, FROZEN, level=50) == expected
    assert fm.weapon_index(vec.weapon, "PRIMARY", setup, 0, F(3, 4), level=50) == expected
    assert coefficient(vec, "PRIMARY", setup, level=50) == pytest.approx(float(expected), rel=1e-12)
    assert browser.items([item], FROZEN)["items"][0]["weapon"]["bonus"] == listed  # (and its item table keeps the number)


# ---- the oracle at level 55: the enumeration side has its own few lines for the bonus -----------------------------------------------------------------


def own_bonus(damage, delay, two_handed, level):
    """The bonus of the client's formula, written out here again (nothing of the package is called): level / 100 x max(damage, level) x f x min(delay, 50) / 40."""
    return F(level, 100) * max(damage, level) * (F(11, 10) if two_handed else F(4, 5)) * min(delay, 50) / 40


def test_the_oracle_at_level_55_with_weapons_that_list_a_bonus_counts_the_bonus_of_the_level_by_its_own_lines():
    """Weapons that list a bonus, each at +0 and at +10 (the pool the solver gets is made by ``at_tier`` from the catalog dicts under the live rules), valued by the solver's optimum and by an enumeration of every
    kit of the pool that uses its own lines for the bonus: the optimum is the largest of them in every setup."""
    catalog_items = [
        weapon_item("lister-one", "1H Slashing", 20, 39, 19),  # (listed 19: the level-50 reading of 20 damage and 39 delay)
        weapon_item("lister-two", "2H Blunt", 35, 45, 30),  # (and 30)
        weapon_item("liar", "1H Blunt", 12, 30, 25),  # (a listed number above the formula: 0.55 x 55 x 0.8 x 30 / 40 = 18.15)
        weapon_item("plain", "1H Piercing", 14, 36, None),
    ]
    for tier in (0, 10):
        vecs = [at_tier(item, tier, LIVE) for item in catalog_items]
        assert all(vec.weapon.bonus is None for vec in vecs)
        raw = {item["key"]: item["weapon"] for item in catalog_items}  # (the enumeration reads the page's numbers and the tier rule, and applies its own lines)
        damage_at = {key: weapon["dmg"] + weapon["dmg"] * tier * 10 // 100 for key, weapon in raw.items()}
        for setup in ("2h", "1h-shield", "dw"):
            milp = build_milp(profile55(1000), vecs, setup, None, BuildOptions(any_rule="explicit", haste_assumed=0))
            result = solve_milp(milp)
            assert result.status == "optimal"
            optimum = F(milp.const + result.objective).limit_denominator(10**9)
            two = lambda key: raw[key]["skill"].startswith("2H")  # noqa: E731

            def main(key):
                return (damage_at[key] + own_bonus(damage_at[key], raw[key]["delay"], two(key), LEVEL)) / raw[key]["delay"]

            def off(key):
                return F(damage_at[key], raw[key]["delay"]) * F(3, 4)

            keys = list(raw)
            if setup == "2h":
                best = max(main(key) for key in keys if two(key))
            elif setup == "1h-shield":
                best = max(main(key) for key in keys if not two(key))
            else:
                best = max(main(a) + off(b) for a, b in itertools.product([k for k in keys if not two(k)], repeat=2))
            assert abs(optimum - 1000 * best) < F(1, 10**6), (tier, setup, float(optimum), float(1000 * best))
            # the kit the solver chose, valued by the exact evaluator, is the same number
            decoded = milp.decode(result.x)
            kit = [None] * 22
            for group, chosen in decoded.groups.items():
                for item in chosen:
                    kit[items_module.SLOT_INSTANCES.index(group)] = item
            assert fm.evaluate(profile55(1000), kit, None, setup=setup, haste_assumed=0).F == pytest.approx(float(1000 * best), rel=1e-9)


# ---- the scan: one place decides ----------------------------------------------------------------------------------------------------------------------

#: every place of the package that names a weapon's bonus (an attribute ``.bonus``, a subscript or a ``.get`` of ``"bonus"``, or the string), by file and function, with what it does. A new one fails the test: say what
#: it is for, and if it values a weapon it must take the number from :func:`trioforge.model.items.counted_bonus` (what ``at_tier`` makes the vector of), never from the page's own.
SITES = {
    ("data/normalize.py", "<module>"): "the catalog builder: the words of a page that name the bonus",
    ("data/normalize.py", "_Block.__init__"): "the catalog builder: the number a page lists",
    ("data/normalize.py", "_Block.do_bonus"): "the catalog builder: the number a page lists",
    ("data/normalize.py", "normalize"): "the catalog builder: the weapon record, as the page lists it",
    ("export/browser.py", "monk_bins"): "the Monk curve's bonus of each stone (no weapon)",
    ("export/browser.py", "_record"): "the item table: the bonus it carries is counted_bonus of the page's number under the rules of the build",
    ("export/brute.py", "item_record"): "a writer: the catalog record of an item vector, whatever number the vector carries",
    ("export/evaluate_terms.py", "_item_json"): "a writer: the fixture input of an item vector, whatever number it carries",
    ("export/fixture_tables.py", "_features"): "a label for the sample of the item table (does the record list a bonus)",
    ("export/fixture_tables.py", "_fixed"): "a writer: the fixture view of an item vector, whatever number it carries",
    ("export/fixtures.py", "_monk_bins_problems"): "the Monk curve's bonus of each stone (no weapon)",
    ("model/formulas.py", "weapon_index"): "the exact evaluator: the bonus of the vector it is given (at_tier made it), else the formula of the level",
    ("model/items.py", "at_tier"): "the place: the vector's bonus is counted_bonus of the page's number",
    ("model/weapons.py", "_bonus"): "the solver's index: the bonus of the vector it is given (at_tier made it), else the formula of the level",
    ("site/data.py", "_record"): "the check of the shape of a record of the item table",
    ("site/view.py", "_weapon"): "a page: the vector's bonus, which is None when the rules do not count a listed one",
    ("site/view.py", "item_stat_text"): "a page: the vector's bonus, which is None when the rules do not count a listed one",
}  # fmt: skip


def named_sites(replaced=None):
    """``{(file, function): [lines]}`` of every place of the package that names a weapon's bonus; ``replaced`` maps a file (relative to the package) to the text to read in its place."""
    replaced = replaced or {}
    found = {}
    for path in sorted(PACKAGE.rglob("*.py")):
        if "static" in path.parts or "__pycache__" in path.parts:
            continue
        text = replaced.get(path.relative_to(PACKAGE).as_posix())
        tree = ast.parse(path.read_text(encoding="utf-8") if text is None else text)
        owner = {}

        def walk(node, scope):
            for child in ast.iter_child_nodes(node):
                inner = scope
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    inner = f"{scope}.{child.name}" if scope != "<module>" else child.name
                owner[id(child)] = inner
                walk(child, inner)

        walk(tree, "<module>")
        scopes = {}

        def visit(node, scope):
            for child in ast.iter_child_nodes(node):
                inner = owner.get(id(child), scope) if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) else scope
                hit = (
                    (isinstance(child, ast.Attribute) and child.attr == "bonus")
                    or (isinstance(child, ast.Constant) and child.value == "bonus")
                )
                if hit:
                    scopes.setdefault(inner, []).append(child.lineno)
                visit(child, inner)

        visit(tree, "<module>")
        for scope, lines in scopes.items():
            found[(path.relative_to(PACKAGE).as_posix(), scope)] = lines
    return found


def test_no_code_of_the_package_reads_a_weapons_listed_bonus_for_a_valuation_but_the_one_place_and_the_two_evaluators():
    found = named_sites()
    unknown = sorted(set(found) - set(SITES))
    assert not unknown, f"a place names a weapon's bonus that this test does not know: {unknown} (a valuation takes it from counted_bonus, that is from the vector at_tier makes)"
    gone = sorted(set(SITES) - set(found))
    assert not gone, f"the list names a place that no longer reads a bonus: {gone}"


@pytest.mark.parametrize(
    "path, addition",
    [
        ("solver/model.py", "\n\ndef sneaky(item):\n    return item.weapon.bonus\n"),
        ("effects/layer.py", "\n\ndef sneaky(record):\n    return record['weapon']['bonus']\n"),
        ("upgrade.py", "\n\ndef sneaky(record):\n    return record['weapon'].get('bonus')\n"),
    ],
)
def test_the_scan_sees_a_new_read_of_a_weapons_bonus_anywhere_in_the_package(path, addition):
    text = (PACKAGE / path).read_text(encoding="utf-8") + addition
    unknown = set(named_sites({path: text})) - set(SITES)
    assert unknown == {(path, "sneaky")}


def test_the_two_evaluators_read_only_the_bonus_of_the_vector_and_the_formula_of_the_level():
    """The solver's index and the evaluator's: ``weapons._bonus`` and ``formulas.weapon_index`` read ``weapon.bonus`` of the vector and nothing else of the page: the vector is the one place's."""
    for path, function in (("model/weapons.py", "_bonus"), ("model/formulas.py", "weapon_index")):
        tree = ast.parse((PACKAGE / path).read_text(encoding="utf-8"))
        node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == function)
        reads = [n for n in ast.walk(node) if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Constant) and n.slice.value == "bonus"]
        assert not reads, f"{path} {function} reads the page's number from a record"


# ---- the scan, second part: no way round the one place -----------------------------------------------------------------------------------------------

#: the scan above names the attribute ``.bonus`` and the string ``"bonus"``; a reader that never writes either (``skill, dmg, delay, listed = item["weapon"].values()``, ``WeaponVec(*raw["weapon"].values(), False)``,
#: ``WeaponVec(**raw["weapon"])``) takes the listed number unseen. Two scans close that: every ``WeaponVec(`` outside ``model/items.py`` (the one place) is on this list, with its reason, and no mapping read as
#: ``["weapon"]`` or ``.get("weapon")`` (or a name it was given to) is unpacked with ``.values()``, ``.items()`` or ``**``.
WEAPON_VEC_BUILDERS = {
    ("export/brute.py", "_weapon"): "a random weapon of a brute-force instance: invented numbers, no catalog and no page (a fixture world)",
    ("export/brute.py", "random_item"): "a random bow or thrown weapon of a brute-force instance: invented numbers",
    ("export/brute.py", "random_instance"): "the bow of a random instance of the Bow setup: invented numbers",
    ("export/evaluate_terms.py", "_weapon_cases"): "the invented weapons of the fixture of the evaluator's weapon term: each lists the bonus it is to be valued with, whatever a page would say",
    ("export/evaluate_terms.py", "_limit_cases"): "the invented weapon of the limits of that fixture",
    ("export/fixture_cases.py", "_one_hand"): "an invented one-hander of a fixture session",
    ("export/fixture_cases.py", "_two_hand"): "an invented two-hander of a fixture session",
    ("solver/compat.py", "_weapon"): (
        "the legacy reader of the private regression: the ``dmg_bonus`` of an item of an old JSON pool. What reads its result is the builder, to say which hand an item may fill and to score a weapon term, "
        "and a legacy valuation has no damage weight: ``OLD_WEIGHT_KEYS`` has no DMG, ``KEPT_WEIGHTS`` none, ``from_legacy`` refuses a weight of that name and the builder returns at once from a weapon term of weight 0. "
        "No valuation with a damage weight can reach it (the test below), so it needs no ``counted_bonus``"
    ),
}  # fmt: skip
#: the one place that makes a weapon of an item vector from a catalog item
THE_PLACE = "model/items.py"


def scoped(tree):
    """Every node of ``tree`` with the dotted name of the functions and classes around it (``<module>`` outside any)."""
    found = []

    def walk(node, scope):
        for child in ast.iter_child_nodes(node):
            inner = scope
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                inner = child.name if scope == "<module>" else f"{scope}.{child.name}"
            found.append((child, inner))
            walk(child, inner)

    walk(tree, "<module>")
    return found


def package_trees(replaced=None):
    replaced = replaced or {}
    for path in sorted(PACKAGE.rglob("*.py")):
        if "static" in path.parts or "__pycache__" in path.parts:
            continue
        relative = path.relative_to(PACKAGE).as_posix()
        text = replaced.get(relative)
        yield relative, ast.parse(path.read_text(encoding="utf-8") if text is None else text)


def names_of(tree, wanted):
    """Every name that ``wanted`` (an identifier) goes by in a module: itself, the name given by ``from x import wanted as other`` and each name assigned from one of these (``other = wanted``, ``other = module.wanted``), whatever the function
    it is assigned in (a name is taken once, for the whole module: a call of it anywhere is a call of the thing)."""
    names = {wanted}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            names.update(alias.asname for alias in node.names if alias.name == wanted and alias.asname)
    for _ in range(3):  # (a name given from a name that was given: a few passes settle it)
        for node in ast.walk(tree):
            target, value = (node.targets, node.value) if isinstance(node, ast.Assign) else ([node.target], node.value) if isinstance(node, ast.AnnAssign) else ([], None)
            if value is None:
                continue
            if (isinstance(value, ast.Name) and value.id in names) or (isinstance(value, ast.Attribute) and value.attr == wanted):
                names.update(t.id for t in target if isinstance(t, ast.Name))
    return names


def calls_of(node, names):
    """Whether ``node`` is a call of a function that goes by one of ``names``: a bare name, or an attribute of that name or of the identifier a name was given (``module.WeaponVec``)."""
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    return (isinstance(func, ast.Name) and func.id in names) or (isinstance(func, ast.Attribute) and func.attr in names)


def weapon_vec_sites(replaced=None):
    """``{(file, function): [lines]}`` of every call of ``WeaponVec`` of the package outside the one place, under whatever name the module has for it (see :func:`names_of`)."""
    found = {}
    for relative, tree in package_trees(replaced):
        if relative == THE_PLACE:
            continue
        names = names_of(tree, "WeaponVec")
        for node, scope in scoped(tree):
            if calls_of(node, names):
                found.setdefault((relative, scope), []).append(node.lineno)
    return found


def names_a_bonus(node):
    """Whether the arguments of ``node``, a call, name a ``bonus``: the keyword ``bonus=``, or a double star of a mapping that holds the key (``**{"bonus": 1}``, ``**dict(bonus=1)``)."""
    for keyword in node.keywords:
        if keyword.arg == "bonus":
            return True
        if keyword.arg is None:
            value = keyword.value
            if isinstance(value, ast.Dict) and any(isinstance(key, ast.Constant) and key.value == "bonus" for key in value.keys):
                return True
            if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "dict" and names_a_bonus(value):
                return True
    return False


def weapon_bonus_replacements(replaced=None):
    """``{(file, function): [lines]}`` of every call of ``replace`` (``dataclasses.replace``, under whatever name) outside the one place that names a ``bonus``: a weapon vector made from another with its bonus put in is a bonus no rule decided."""
    found = {}
    for relative, tree in package_trees(replaced):
        if relative == THE_PLACE:
            continue
        names = names_of(tree, "replace")
        for node, scope in scoped(tree):
            if calls_of(node, names) and names_a_bonus(node):
                found.setdefault((relative, scope), []).append(node.lineno)
    return found


def is_weapon_read(node, aliases=frozenset()):
    """Whether ``node`` reads the weapon mapping of a record: ``x["weapon"]``, ``x.get("weapon")``, ``x.pop("weapon")`` (and ``setdefault``), a name that was given one of those in the same function, or an expression that can be one of
    those: ``a or b`` and ``a and b`` with one such operand, ``a if c else b`` with one such branch, and a walrus of one."""
    if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant) and node.slice.value == "weapon":
        return True
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("get", "pop", "setdefault") and node.args and isinstance(node.args[0], ast.Constant) and node.args[0].value == "weapon":
        return True
    if isinstance(node, ast.BoolOp):
        return any(is_weapon_read(value, aliases) for value in node.values)
    if isinstance(node, ast.IfExp):
        return is_weapon_read(node.body, aliases) or is_weapon_read(node.orelse, aliases)
    if isinstance(node, ast.NamedExpr):
        return is_weapon_read(node.value, aliases)
    return isinstance(node, ast.Name) and node.id in aliases


def weapon_mapping_unpacks(replaced=None):
    """``{(file, function): [lines]}`` of every unpacking of a weapon mapping (see :func:`is_weapon_read`) by ``.values()``, ``.items()`` or ``**``, in a call or in a dict display."""
    found = {}
    for relative, tree in package_trees(replaced):
        nodes = scoped(tree)
        aliases: dict[str, set[str]] = {}
        for node, scope in nodes:  # (a name given a weapon mapping: seen once, in the function it is given in)
            if isinstance(node, ast.Assign) and is_weapon_read(node.value):
                aliases.setdefault(scope, set()).update(target.id for target in node.targets if isinstance(target, ast.Name))
            elif isinstance(node, ast.AnnAssign) and node.value is not None and is_weapon_read(node.value) and isinstance(node.target, ast.Name):
                aliases.setdefault(scope, set()).add(node.target.id)
            elif isinstance(node, ast.NamedExpr) and is_weapon_read(node.value) and isinstance(node.target, ast.Name):
                aliases.setdefault(scope, set()).add(node.target.id)
        for node, scope in nodes:
            mine = frozenset(aliases.get(scope, ()))
            hit = False
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Attribute) and node.func.attr in ("values", "items") and is_weapon_read(node.func.value, mine):
                    hit = True
                hit = hit or any(keyword.arg is None and is_weapon_read(keyword.value, mine) for keyword in node.keywords)
            elif isinstance(node, ast.Dict):
                hit = any(key is None and is_weapon_read(value, mine) for key, value in zip(node.keys, node.values, strict=True))
            if hit:
                found.setdefault((relative, scope), []).append(node.lineno)
    return found


def test_every_weapon_vec_made_outside_the_one_place_is_on_the_list_with_its_reason():
    found = weapon_vec_sites()
    unknown = sorted(set(found) - set(WEAPON_VEC_BUILDERS))
    assert not unknown, f"a WeaponVec is made at {unknown}: a weapon of a valuation is made by at_tier from counted_bonus; name the place here with its reason if it is invented"
    assert sorted(set(WEAPON_VEC_BUILDERS) - set(found)) == [], "the list names a place that makes no WeaponVec any more"
    assert all(reason.strip() for reason in WEAPON_VEC_BUILDERS.values())
    assert "model/items.py" not in {path for path, _ in found}


def test_no_weapon_mapping_of_the_package_is_unpacked_with_values_items_or_a_double_star():
    assert weapon_mapping_unpacks() == {}


@pytest.mark.parametrize(
    "path, addition, sees",
    [
        ("solver/model.py", "\n\ndef sneaky(raw):\n    return WeaponVec('1H Blunt', 10, 20, 9999, False)\n", {"vec": {("solver/model.py", "sneaky")}, "unpack": set()}),
        ("effects/layer.py", "\n\ndef sneaky(item):\n    skill, dmg, delay, listed = item['weapon'].values()\n", {"vec": set(), "unpack": {("effects/layer.py", "sneaky")}}),
        ("upgrade.py", "\n\ndef sneaky(raw):\n    return WeaponVec(*raw.get('weapon').values(), False)\n", {"vec": {("upgrade.py", "sneaky")}, "unpack": {("upgrade.py", "sneaky")}}),
        ("solver/prune.py", "\n\ndef sneaky(raw):\n    return WeaponVec(**raw['weapon'])\n", {"vec": {("solver/prune.py", "sneaky")}, "unpack": {("solver/prune.py", "sneaky")}}),
        ("model/formulas.py", "\n\ndef sneaky(raw):\n    return {**raw['weapon'], 'x': 1}\n", {"vec": set(), "unpack": {("model/formulas.py", "sneaky")}}),
        ("service/engine.py", "\n\ndef sneaky(record):\n    held = record['weapon']\n    return list(held.items())\n", {"vec": set(), "unpack": {("service/engine.py", "sneaky")}}),
        # a WeaponVec under another name: by an import, by an assignment, by a module that is imported under another name
        ("solver/model.py", "\n\nfrom trioforge.model.items import WeaponVec as Made\n\n\ndef sneaky(raw):\n    return Made('1H Blunt', 10, 20, 9999, False)\n", {"vec": {("solver/model.py", "sneaky")}, "unpack": set()}),
        ("upgrade.py", "\n\nMAKER = WeaponVec\n\n\ndef sneaky(raw):\n    return MAKER('1H Blunt', 10, 20, 9999, False)\n", {"vec": {("upgrade.py", "sneaky")}, "unpack": set()}),
        ("effects/layer.py", "\n\nfrom trioforge.model import items as made_items\n\n\ndef sneaky(raw):\n    return made_items.WeaponVec('1H Blunt', 10, 20, 9999, False)\n", {"vec": {("effects/layer.py", "sneaky")}, "unpack": set()}),
        # a vector made from another by replacing its bonus: dataclasses.replace under any name, with the keyword or a double star that holds it
        ("solver/prune.py", "\n\ndef sneaky(vec):\n    return dataclasses.replace(vec.weapon, bonus=9999)\n", {"vec": set(), "unpack": set(), "replace": {("solver/prune.py", "sneaky")}}),
        ("service/engine.py", "\n\nfrom dataclasses import replace as swap\n\n\ndef sneaky(vec):\n    return swap(vec.weapon, bonus=9999)\n", {"vec": set(), "unpack": set(), "replace": {("service/engine.py", "sneaky")}}),
        ("model/formulas.py", "\n\ndef sneaky(vec):\n    return dataclasses.replace(vec.weapon, **{'bonus': 9999})\n", {"vec": set(), "unpack": set(), "replace": {("model/formulas.py", "sneaky")}}),
        # a receiver that holds a weapon read inside a larger expression, a name given one by an annotated assignment, and a weapon taken out with pop
        ("effects/layer.py", "\n\ndef sneaky(item):\n    return list((item.get('weapon') or {}).values())\n", {"vec": set(), "unpack": {("effects/layer.py", "sneaky")}}),
        ("upgrade.py", "\n\ndef sneaky(item):\n    return {**(item['weapon'] if item else {})}\n", {"vec": set(), "unpack": {("upgrade.py", "sneaky")}}),
        ("service/engine.py", "\n\ndef sneaky(record):\n    held: dict = record['weapon']\n    return list(held.items())\n", {"vec": set(), "unpack": {("service/engine.py", "sneaky")}}),
        ("solver/prune.py", "\n\ndef sneaky(record):\n    held: dict | None = record.get('weapon') or {}\n    return {**held}\n", {"vec": set(), "unpack": {("solver/prune.py", "sneaky")}}),
        ("model/formulas.py", "\n\ndef sneaky(record):\n    return list(record.pop('weapon').values())\n", {"vec": set(), "unpack": {("model/formulas.py", "sneaky")}}),
        ("export/browser.py", "\n\ndef sneaky(record):\n    held = record.pop('weapon', None)\n    return list(held.items())\n", {"vec": set(), "unpack": {("export/browser.py", "sneaky")}}),
    ],
)
def test_each_addition_of_the_second_scan_sees_its_case(path, addition, sees):
    text = (PACKAGE / path).read_text(encoding="utf-8") + addition
    new_vecs = set(weapon_vec_sites({path: text})) - set(WEAPON_VEC_BUILDERS)
    new_unpacks = set(weapon_mapping_unpacks({path: text}))
    new_replaces = set(weapon_bonus_replacements({path: text}))
    assert new_vecs == sees["vec"] and new_unpacks == sees["unpack"] and new_replaces == sees.get("replace", set())


def test_no_weapon_vector_of_the_package_is_made_from_another_by_replacing_its_bonus():
    assert weapon_bonus_replacements() == {}


def test_the_legacy_reader_of_a_raw_bonus_cannot_be_reached_by_a_valuation_with_a_damage_weight():
    """``solver/compat.py`` ``_weapon`` is the one reader of a raw ``dmg_bonus`` in the package. The poison reaches its result (the weapon vector carries the number), and no valuation with a damage weight can reach
    that: a legacy profile or scenario cannot name one, and the legacy builder scores no weapon term, so a weapon with a poisoned bonus gives the very same optimum as one with none."""
    from compat_helpers import PROFILE, legacy_item, pool_json, small_pool, sword
    from test_compat import run, scenario

    from trioforge.solver import compat

    assert "DMG" not in compat.OLD_WEIGHT_KEYS and "DMG" not in compat.KEPT_WEIGHTS
    for where in ("scenario", "profile"):
        weights = {"DMG": 1}
        with pytest.raises(ValueError, match="unknown weight key"):
            if where == "scenario":
                compat.from_legacy(PROFILE, pool_json(small_pool()), scenario(weights=weights))
            else:
                compat.from_legacy({**PROFILE, "weights": {**PROFILE["weights"], **weights}}, pool_json(small_pool()), scenario())
    results = {}
    for name, bonus in (("poison", {"dmg_bonus": 9999}), ("none", {})):
        blade = legacy_item("great-test", ["PRIMARY"], stats={"HP": 10}, weapon={**sword("2H Slashing", 40, 60), **bonus}, name="Great Test")
        gain, solution, profile, parts = run(PROFILE, [*small_pool(), blade], scenario(weapons="free-two"))
        results[name] = (gain, sorted(solution.kit, key=lambda item: item.key if item else ""), dict(profile.weights), {part.key: part.weapon for part in parts if part.key == "great-test"})
        assert "DMG" not in profile.weights
    assert results["poison"][0] == results["none"][0] and results["poison"][1] == results["none"][1]  # (the optimum and the kit)
    assert results["poison"][3]["great-test"].bonus == 9999 and results["none"][3]["great-test"].bonus is None  # (the number does reach the weapon vector: nothing reads it for a value)


# ---- the pages and the item table ------------------------------------------------------------------------------------------------------------------


def test_the_item_table_of_the_live_rules_carries_no_listed_bonus_and_the_frozen_one_keeps_it():
    names = ["Efreeti Zweihander", "The Butcherblock Hammer", "Efreeti Long Sword"]
    live = {record["name"]: record["weapon"] for record in browser.items([live_item(name) for name in names], LIVE)["items"]}
    assert {name: weapon["bonus"] for name, weapon in live.items()} == dict.fromkeys(names)  # (the page listed 30, 113 and none)
    assert {name: (weapon["dmg"], weapon["delay"]) for name, weapon in live.items()} == {"Efreeti Zweihander": (24, 45), "The Butcherblock Hammer": (34, 45), "Efreeti Long Sword": (11, 28)}  # (the rest is the page's)
    assert all(list(weapon) == ["skill", "dmg", "delay", "bonus"] for weapon in live.values())
    old = {record["name"]: record["weapon"]["bonus"] for record in browser.items([frozen_item(name) for name in names], FROZEN)["items"]}
    assert old == {"Efreeti Zweihander": 30, "The Butcherblock Hammer": 113, "Efreeti Long Sword": None}


def test_the_kit_row_and_the_item_page_of_the_live_rules_state_no_bonus_that_the_valuation_does_not_use():
    from trioforge.site import content, view

    book = content.load_rulebook(REPO / "rules" / "rules.json")
    record = browser.items([live_item("Efreeti Zweihander")], LIVE)["items"][0]
    page = view.item_page(record, defaults=browser.ITEM_DEFAULTS, rules=LIVE, book=book, wiki=("Efreeti Zweihander", 1))
    assert page.weapon is not None and page.weapon.bonus is None  # (it showed 30 before: the number of one character at level 50)
    assert "damage bonus" not in view.item_stat_text(at_tier(live_item("Efreeti Zweihander"), 0, LIVE))  # (it showed "Damage 24/45 (damage bonus 30)")
    assert view.item_stat_text(at_tier(live_item("Efreeti Zweihander"), 0, LIVE)).endswith("Damage 24/45, Weight 0.1")
    # the frozen rules keep the number on both
    old_record = browser.items([frozen_item("Efreeti Zweihander")], FROZEN)["items"][0]
    old_book = content.load_rulebook(frozen.RULES_FILE)
    old_page = view.item_page(old_record, defaults=browser.ITEM_DEFAULTS, rules=FROZEN, book=old_book, wiki=("Efreeti Zweihander", 1))
    assert old_page.weapon.bonus == "30"
    assert "Damage 24/45 (damage bonus 30)" in view.item_stat_text(at_tier(frozen_item("Efreeti Zweihander"), 0, FROZEN))


# ---- the entry points that value a given kit ---------------------------------------------------------------------------------------------------------

#: a kit of one place: Efreeti Zweihander at +0 in the main hand. The exact value of the kit when its weapon counts the bonus of level 55 (37.434375, worked out above) written into the vector by hand, which no code of
#: the package made: the entry point must give that value, and not the one the listed 30 gives.
FORMULA_BONUS = F(299475, 8000)  # = 0.55 x 55 x 1.1 x 45 / 40 = 37.434375


def fraction_of(text):
    """An exact value as the service writes it (``p/q``, or a whole number)."""
    numerator, _, denominator = str(text).partition("/")
    return F(int(numerator), int(denominator or 1))


def by_hand(vec, bonus):
    """``vec`` with a main-hand bonus written in by hand."""
    return dataclasses.replace(vec, weapon=dataclasses.replace(vec.weapon, bonus=bonus))


def test_the_value_answer_of_the_service_for_a_kit_with_the_zweihander_in_the_main_hand_has_the_index_of_the_formula(tmp_path):
    from trioforge import kitvalue
    from trioforge.service.engine import Engine, Settings

    document = json.loads((REPO / "derived" / "catalog.json").read_text(encoding="utf-8"))
    document["items"] = [item for item in document["items"] if item["name"] in ("Efreeti Zweihander", "Efreeti Long Sword")]
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    engine = Engine(Settings(catalog_path=str(path), tables_root=str(REPO)))
    primary = items_module.SLOT_INSTANCES.index("PRIMARY")
    kit = [None] * len(items_module.SLOT_INSTANCES)
    kit[primary] = "w16277@0"
    request = {"want": "value", "trio": "pal-mnk-ber", "level": LEVEL, "race": "OGR", "role": "tank", "buffs": "own", "evidence": "wiki", "kit": kit}
    answer = engine.kit(request)
    assert answer["setup"] == "2h" and answer["left"] == []
    # the same view valued by the exact evaluator with the vector as written by hand
    asked = engine.validate(engine._kit_request(request, False))
    ctx, profile, buffset = engine._kit_view(asked)
    zweihander = at_tier(live_item("Efreeti Zweihander"), 0, LIVE)
    expected = kitvalue.value_kit(profile, buffset, [(primary, by_hand(zweihander, FORMULA_BONUS))], procs=ctx.options.procs, made_for=None, offers_bow=False)
    listed = kitvalue.value_kit(profile, buffset, [(primary, by_hand(zweihander, 30))], procs=ctx.options.procs, made_for=None, offers_bow=False)
    assert expected.F != listed.F  # (the number of the page and the formula of the level are not the same value)
    assert fraction_of(answer["F"]) == expected.F and answer["value"] == float(expected.F)


def test_the_exchange_check_of_a_kit_with_the_zweihander_in_the_main_hand_values_it_with_the_index_of_the_formula(tmp_path):
    from kits_fixture import item, make_results, row

    from trioforge.checks.exchange import ExchangeRates
    from trioforge.checks.kits import Context
    from trioforge.checks.results import Results

    record = item("Efreeti Zweihander", ["PRIMARY"], ["WAR", "PAL", "RNG", "SHD", "BER"], {}, weapon=live_item("Efreeti Zweihander")["weapon"])
    assert record["weapon"]["bonus"] == 30
    trio = "pal-mnk-ber"
    rows = [row("tank", 0, {"PRIMARY": "Efreeti Zweihander"}, setup="2h", value=1.0, race="OGR")]
    root = make_results(tmp_path / "results", [record], {trio: rows}, race="OGR", rules_version=LIVE.version, level=LEVEL)
    results = Results(root, rules=LIVE)
    context = Context(results, REPO, min_set_items=2)
    (kit,) = results.kits(trio)
    assert kit.level == LEVEL
    rates = ExchangeRates(context)
    zweihander = results.table.vec(kit.places[items_module.SLOT_INSTANCES.index("PRIMARY")], 0)
    assert zweihander.weapon.bonus is None
    place = items_module.SLOT_INSTANCES.index("PRIMARY")
    vecs = [None] * len(items_module.SLOT_INSTANCES)
    vecs[place] = by_hand(zweihander, FORMULA_BONUS)
    other = list(vecs)
    other[place] = by_hand(zweihander, 30)
    assert rates.value(kit) == float(rates._evaluate(kit, vecs).F)
    assert rates.value(kit) != float(rates._evaluate(kit, other).F)

def test_the_changelog_counts_the_weapons_that_list_a_bonus_as_the_decision_log_does_and_the_count_is_the_catalogs():
    """61 records of the catalog list a bonus, and one of them has no damage (it is never scored): the 60 are the weapons with a damage and a delay. The counts are those of the catalog the entries were written on,
    the frozen one (the catalog of 2026-12-09 has 64 and 63: the entries are history and are not written again with each catalog)."""
    changelog = (REPO / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    decisions = (REPO / "docs" / "DECISIONS.md").read_text(encoding="utf-8")
    assert "60 weapons with a damage and a delay list a bonus" in changelog and "60 weapons list a bonus" not in changelog
    assert "60 weapons of the catalog that list a bonus with a damage and a delay" in decisions
    catalog = json.loads(frozen.CATALOG.read_text(encoding="utf-8"))["items"]
    listing = [item for item in catalog if item.get("weapon") and item["weapon"].get("bonus")]
    scored = [item for item in listing if item["weapon"].get("dmg") and item["weapon"].get("delay")]
    assert (len(listing), len(scored)) == (61, 60)


# ---- edges of the formula and of the pruning -----------------------------------------------------------------------------------------------------------------
# (the arithmetic of each case is written in the test; no number is taken from the code under test)


# (a) A delay above 50: the cap is on the delay inside the bonus only, and the index divides by the real delay. An invented two-hander of damage 40 and delay 60 at level 55, tier 0 (the damage is under the level):
# bonus = 0.55 x max(40, 55) x 1.1 x min(60, 50) / 40 = 0.55 x 55 x 1.1 x 50 / 40 = 30.25 x 1.1 x 1.25 = 41.59375, and the index (40 + 41.59375) / 60 = 81.59375 / 60 = 1.3598958...
# (a delay not capped would give 0.55 x 55 x 1.1 x 60 / 40 = 49.9125, and a listed number is never read: the weapon below lists 33).
def test_a_delay_above_50_is_capped_inside_the_bonus_only_in_both_evaluators_and_the_solver():
    vec = at_tier(weapon_item("long-delay", "2H Blunt", 40, 60, 33), 0, LIVE)
    assert (vec.weapon.dmg, vec.weapon.delay, vec.weapon.bonus) == (40, 60, None)
    bonus = F(55, 100) * 55 * F(11, 10) * 50 / 40
    assert bonus == F("41.59375")
    expected = (40 + bonus) / 60
    assert expected == F(8159375, 6000000)
    assert every_reader(vec, "primary", "2h") == expected
    assert every_reader(vec, "primary", "2h", haste=25) == expected * F(5, 4)
    assert expected != (40 + F(55, 100) * 55 * F(11, 10) * 60 / 40) / 60 and expected != F(40 + 33, 60)  # (neither the uncapped delay nor the listed number)


# Cudgel of the Fool (a real one: 2H Blunt, damage 45, delay 52, its page lists 34), at +0 and +10 (the damage is 45 + 45 x 10 x 10 // 100 = 90 at +10):
#   live, +0:  0.55 x max(45, 55) x 1.1 x min(52, 50) / 40 = 0.55 x 55 x 1.1 x 1.25 = 41.59375          index (45 + 41.59375) / 52 = 1.66526...
#   live, +10: 0.55 x max(90, 55) x 1.1 x 1.25 = 0.55 x 90 x 1.375 = 68.0625                             index (90 + 68.0625) / 52 = 3.03966...
#   frozen (level 50, the listed 34 counts): +0 (45 + 34) / 52, +10 (90 + 34) / 52 (the listed number does not follow the tier)
def test_cudgel_of_the_fool_with_a_delay_of_52_by_its_own_hand_sum_live_and_frozen():
    item = live_item("Cudgel of the Fool")
    assert item == frozen_item("Cudgel of the Fool") and item["weapon"] == {"skill": "2H Blunt", "dmg": 45, "delay": 52, "bonus": 34}
    zero, ten = at_tier(item, 0, LIVE), at_tier(item, 10, LIVE)
    assert (zero.weapon.dmg, ten.weapon.dmg, zero.weapon.bonus, ten.weapon.bonus) == (45, 90, None, None)
    assert every_reader(zero, "primary", "2h") == (45 + F(55, 100) * 55 * F(11, 10) * 50 / 40) / 52 == F(8659375, 5200000)
    assert every_reader(ten, "primary", "2h") == (90 + F(55, 100) * 90 * F(11, 10) * 50 / 40) / 52 == F(15806250, 5200000)
    old_zero, old_ten = at_tier(item, 0, FROZEN), at_tier(item, 10, FROZEN)
    assert (old_zero.weapon.bonus, old_ten.weapon.bonus) == (34, 34)
    assert weapons.damage_index_exact(old_zero, "primary", "2h", 0, FROZEN, level=50) == F(45 + 34, 52)
    assert weapons.damage_index_exact(old_ten, "primary", "2h", 0, FROZEN, level=50) == F(90 + 34, 52)
    assert fm.weapon_index(old_ten.weapon, "PRIMARY", "2h", 0, F(3, 4), level=50) == F(90 + 34, 52)
    assert coefficient(old_ten, "PRIMARY", "2h", level=50) == pytest.approx(float(F(124, 52)), rel=1e-12)


# (b) The level-28 edge, on a document that answers any level (the frozen one: not strict), for weapons that list no bonus. At level 27 the bonus is 0, so the index is the damage per delay; at level 28 it is
# 0.28 x max(damage, 28) x f x min(delay, 50) / 40:
#   one-hander (11 damage, delay 28):  0.28 x 28 x 0.8 x 28 / 40 = 7.84 x 0.8 x 0.7 = 4.3904          index (11 + 4.3904) / 28
#   two-hander (40 damage, delay 60):  0.28 x 40 x 1.1 x 50 / 40 = 11.2 x 1.1 x 1.25 = 15.4          index (40 + 15.4) / 60
@pytest.mark.parametrize(
    ("skill", "damage", "delay", "setup", "at_27", "at_28"),
    [
        ("1H Slashing", 11, 28, "1h-shield", F(11, 28), (11 + F("4.3904")) / 28),
        ("2H Slashing", 40, 60, "2h", F(40, 60), (40 + F("15.4")) / 60),
    ],
    ids=["one-hander", "two-hander"],
)
def test_the_bonus_is_0_at_level_27_and_the_formula_at_level_28_through_the_two_functions_that_take_the_level(skill, damage, delay, setup, at_27, at_28):
    vec = at_tier(weapon_item("edge", skill, damage, delay, None), 0, FROZEN)
    assert vec.weapon.bonus is None
    for level, expected in ((27, at_27), (28, at_28)):
        assert weapons.damage_index_exact(vec, "primary", setup, 0, FROZEN, level=level) == expected, level
        assert fm.weapon_index(vec.weapon, "PRIMARY", setup, 0, F(3, 4), level=level) == expected, level
        assert coefficient(vec, "PRIMARY", setup, level=level) == pytest.approx(float(expected), rel=1e-12), level
    assert at_28 > at_27  # (the bonus switches on at 28)


# (c) A weapon with no damage: Jibble's Stiletto (a one-hander of delay 22 whose page lists a damage of none and a bonus of 10). Under either document, now and before the live rules stopped counting a listed bonus: no weapon vector at all (a record with no damage
# is not a weapon), an exact index of 0 in every hand, a weapon part of 0 in the evaluator and no column in a weapon setup of the solver (in the stick, where any item fits a hand, a column of coefficient 0): nothing raises,
# and the listed 10 reaches nothing.
@pytest.mark.parametrize("world", ["live", "frozen"])
def test_a_weapon_with_no_damage_raises_nothing_and_has_no_weapon_term_under_either_document(world):
    from trioforge.solver.solve import solve

    item = frozen_item("Jibble's Stiletto")
    assert item == live_item("Jibble's Stiletto") and (item["weapon"]["dmg"], item["weapon"]["delay"], item["weapon"]["bonus"]) == (None, 22, 10)
    rules, level = (LIVE, LEVEL) if world == "live" else (FROZEN, 50)
    vec = at_tier(item, 0, rules)
    assert vec.weapon is None
    for setup, hand in (("1h-shield", "primary"), ("dw", "primary"), ("dw", "secondary"), ("stick", "primary")):
        assert weapons.damage_index_exact(vec, hand, setup, 0, rules, dw_factor=F(3, 4), level=level) == 0
        kit = [None] * len(items_module.SLOT_INSTANCES)
        kit[items_module.SLOT_INSTANCES.index(hand.upper())] = vec
        assert fm.evaluate(profile55(1000, trio_of(vec), level=level), kit, None, setup=setup, haste_assumed=0).parts["WEAPON"] == 0
        milp = build_milp(profile55(1000, trio_of(vec), level=level), [vec], setup, None, BuildOptions(any_rule="explicit", haste_assumed=0))
        column = milp.index.get((hand.upper(), vec.key))
        assert column is None or milp.c[column] == 0, (setup, hand)
        assert solve(milp).status == "optimal"


# (d) The pruning. Two invented one-handers with nothing but the weapon scored, in the shield setup (only the main hand holds a weapon, and no other number differs):
#   hot   (damage 20, delay 30, its page lists 40),  plain (damage 30, delay 30, lists none)
#   listed reading (frozen, level 50; plain has the formula 0.50 x 50 x 0.8 x 30 / 40 = 15):  hot (20 + 40) / 30 = 2     plain (30 + 15) / 30 = 1.5       hot dominates plain: the pruning drops plain
#   formula reading (live, level 55; both have it:  0.55 x 55 x 0.8 x 30 / 40 = 18.15):       hot (20 + 18.15) / 30 = 1.2717  plain (30 + 18.15) / 30 = 1.605   plain dominates hot: the pruning drops hot
# so each reading keeps the weapon the other would drop, and the best kit of the pruned pool is the full pool's best, and holds the one that the reading favours.
def test_the_pruning_keeps_the_weapon_the_formula_favours_under_the_live_rules_and_the_listed_one_under_the_frozen_ones():
    from trioforge.solver.prune import prune
    from trioforge.solver.solve import solve

    catalog_items = [weapon_item("hot", "1H Slashing", 20, 30, 40), weapon_item("plain", "1H Slashing", 30, 30, None)]
    options = BuildOptions(any_rule="explicit", haste_assumed=0)
    seen = {}
    for world, rules, level in (("live", LIVE, LEVEL), ("frozen", FROZEN, 50)):
        vecs = [at_tier(item, 0, rules) for item in catalog_items]
        profile = profile55(1000, ("WAR", "CLR", "ENC"), level=level)
        indexes = {vec.key: weapons.damage_index_exact(vec, "primary", "1h-shield", 0, rules, level=level) for vec in vecs}
        kept = sorted(vec.key for vec in prune(vecs, profile, 0, "1h-shield", None, options))
        full, small = solve(build_milp(profile, vecs, "1h-shield", None, options)), solve(build_milp(profile, [vec for vec in vecs if vec.key in kept], "1h-shield", None, options))
        assert full.status == small.status == "optimal" and small.F == pytest.approx(full.F, rel=1e-9)  # (the pruning is exact under either reading)
        worn = [item.key for item in small.kit if item is not None]
        seen[world] = (indexes, kept, worn)
    assert seen["live"][0] == {"x-hot": (F(20) + F("18.15")) / 30, "x-plain": (F(30) + F("18.15")) / 30}
    assert seen["frozen"][0] == {"x-hot": F(20 + 40, 30), "x-plain": F(30) / 30 + F("15") / 30}
    assert seen["live"][1:] == (["x-plain"], ["x-plain"])  # the weapon the formula favours survives, and the best kit holds it
    assert seen["frozen"][1:] == (["x-hot"], ["x-hot"])  # and the other way round: the listed reading keeps the one the formula would drop
