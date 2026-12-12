"""Tests for the heroic stats of the Amplification: ``trioforge.model.items.at_tier`` at the top tier.

At the tier of the rule ``tier.amplification`` (the document's top tier, 11 in the live rules) an item carries the exaltation made from itself: a fifth of each of its untiered stats, for the
stats of the rule, as **heroic** stats (``ItemVec.heroic``), by the game client's own calculation (a whole-number division of the donor's untiered value by the divisor). The worn haste and the weapon
damage term the client also adds are read from the rule too (both 0 in the live rules). A document with no such rule (the frozen level-50 world) gives no heroic stat at any tier.

Every item below is invented, and the expected numbers are written out by hand.
"""

import copy
import json

import pytest

import frozen
import levels
from trioforge import rules as rules_module
from trioforge.model import items
from trioforge.model.items import HEROIC_KEYS, ItemVec, WeaponVec, at_tier

LIVE = rules_module.load()
FROZEN = frozen.rules()
TOP = rules_module.top_tier(LIVE)
SIX = ("STR", "STA", "AGI", "DEX", "WIS", "INT")


def record(stats=None, **changes):
    """A schema-shaped catalog item with an invented name; ``changes`` replace whole fields."""
    base = {
        "key": "w9101", "name": "Ring of Invented Tests", "slots": ["FINGER"], "classes": ["ALL"], "races": ["ALL"], "deity": None, "flags": [],
        "stats": dict(stats or {}), "sv": {}, "weight": 0.1, "item_type": None, "weapon": None,
    }
    base.update(changes)
    return base


def variant(**terms):
    """The live rules with the terms of ``tier.amplification`` replaced by ``terms`` (a document made in memory)."""
    data = levels.live_data()
    rule = next(entry for entry in data["rules"] if entry["id"] == "tier.amplification")
    rule["value"] = {**rule["value"], **terms}
    return rules_module.Rules(data)


# ---- the numbers: a fifth of the untiered stat, rounded down ------------------------------------------------------------------


def test_the_live_world_tops_out_at_11_and_the_rule_names_the_six_attributes():
    assert TOP == 11 and set(SIX) == set(HEROIC_KEYS) and tuple(HEROIC_KEYS) == SIX
    assert rules_module.amplification(LIVE) == {"tier": 11, "divisor": 5, "stats": list(SIX), "haste": 0, "damage": 0}


@pytest.mark.parametrize(("base", "heroic"), [(9, 1), (24, 4), (3, 0), (20, 4), (0, 0), (4, 0), (5, 1), (44, 8), (49, 9), (100, 20)])
@pytest.mark.parametrize("stat", SIX)
def test_an_item_at_the_top_tier_carries_a_fifth_of_each_untiered_attribute_rounded_down(stat, base, heroic):
    vec = at_tier(record({stat: base}), 11, LIVE)
    assert vec.heroic == ({stat: heroic} if heroic else {})


def test_the_stats_themselves_follow_the_tier_rule_and_heroic_is_made_from_the_untiered_base_not_from_them():
    vec = at_tier(record({"STR": 20, "STA": 40, "AGI": 9}), 11, LIVE)
    assert (vec.stats["STR"], vec.stats["STA"], vec.stats["AGI"]) == (42, 84, 20)  # (the client's table for +11: 20 -> 42, 40 -> 84; 9 -> 9 + max(11, 9) = 20)
    assert vec.heroic == {"STR": 4, "STA": 8, "AGI": 1}  # (a fifth of 20, 40 and 9, not of 42, 84 and 20)


def test_every_stat_of_an_item_counts_and_the_dict_lists_them_in_the_order_of_the_model():
    vec = at_tier(record({"INT": 30, "WIS": 10, "DEX": 15, "AGI": 25, "STA": 5, "STR": 50}), 11, LIVE)
    assert list(vec.heroic) == ["STR", "STA", "AGI", "DEX", "WIS", "INT"]
    assert vec.heroic == {"STR": 10, "STA": 1, "AGI": 5, "DEX": 3, "WIS": 2, "INT": 6}


def test_charisma_is_never_a_heroic_stat_and_neither_is_a_stat_that_is_not_an_attribute():
    vec = at_tier(record({"CHA": 40, "AC": 50, "HP": 100, "MANA": 100, "END": 100, "ATK": 50, "HPREG": 5}), 11, LIVE)
    assert vec.heroic == {}
    assert "CHA" not in HEROIC_KEYS


def test_a_zero_or_missing_stat_gives_none():
    assert at_tier(record({"STR": 0}), 11, LIVE).heroic == {}
    assert at_tier(record({}), 11, LIVE).heroic == {}


@pytest.mark.parametrize(("base", "heroic"), [(-4, 0), (-5, -1), (-9, -1), (-10, -2), (-24, -4), (-25, -5)])
def test_a_negative_stat_gives_a_negative_heroic_point_as_the_client_divides_toward_zero(base, heroic):
    """The getter of the client adds ``int / 5`` of the donor's untiered stat to the host's own, a division of whole numbers that truncates toward zero in C: -9 over 5 is -1, and -4 is 0."""
    assert at_tier(record({"STR": base, "STA": 10}), 11, LIVE).heroic == ({"STR": heroic, "STA": 2} if heroic else {"STA": 2})


@pytest.mark.parametrize("tier", range(0, 11))
def test_below_the_amplification_tier_there_is_no_heroic_stat(tier):
    vec = at_tier(record({"STR": 40, "STA": 40, "WIS": 40}), tier, LIVE)
    assert vec.heroic == {}


def test_the_item_without_the_rule_never_has_a_heroic_stat_and_the_top_of_the_frozen_world_stays_10():
    assert rules_module.amplification(FROZEN) is None
    for tier in range(11):
        assert at_tier(record({"STR": 40, "STA": 40}), tier, FROZEN).heroic == {}
    with pytest.raises(ValueError, match="0 to 10"):
        at_tier(record({"STR": 40}), 11, FROZEN)


def test_a_tier_above_the_top_of_the_world_is_refused_and_a_tier_that_is_not_a_whole_number_too():
    with pytest.raises(ValueError, match="0 to 11"):
        at_tier(record({"STR": 40}), 12, LIVE)
    with pytest.raises(ValueError, match="0 to 11"):
        at_tier(record({"STR": 40}), -1, LIVE)
    with pytest.raises(TypeError, match="0 to 11"):
        at_tier(record({"STR": 40}), 11.0, LIVE)
    with pytest.raises(TypeError):
        at_tier(record({"STR": 40}), True, LIVE)


def test_the_top_tier_stats_are_the_tier_rule_at_11():
    vec = at_tier(record({"AC": 20, "HP": 40, "ATK": 30}), 11, LIVE)
    assert (vec.stats["AC"], vec.stats["HP"], vec.stats["ATK"]) == (42, 84, 30)  # (the client's table for +11: 20 -> 42, 40 -> 84; attack is not scaled)
    assert vec.tier == 11


# ---- the terms of the rule ----------------------------------------------------------------------------------------------------


def test_the_stats_of_the_rule_say_which_attributes_count():
    rules = variant(stats=["STR", "WIS"])
    assert at_tier(record({"STR": 40, "STA": 40, "WIS": 25, "INT": 25}), 11, rules).heroic == {"STR": 8, "WIS": 5}


def test_the_divisor_of_the_rule_is_the_one_that_divides():
    assert at_tier(record({"STR": 9, "STA": 24}), 11, variant(divisor=4)).heroic == {"STR": 2, "STA": 6}
    assert at_tier(record({"STR": 9, "STA": 24}), 11, variant(divisor=10)).heroic == {"STA": 2}


def test_the_loader_allows_exactly_the_six_heroic_attributes_and_no_other_stat():
    assert tuple(rules_module.AMPLIFICATION_STAT_KEYS) == tuple(HEROIC_KEYS)
    for stat in ("HP", "AC", "MANA", "END", "ATK", "CHA"):
        with pytest.raises(rules_module.RulesError, match="tier.amplification"):
            variant(stats=["STR", stat])


def test_a_rule_the_model_cannot_implement_is_refused_where_it_applies_and_not_below_its_tier(monkeypatch):
    """A ``Rules`` is made by the loader, which holds the six attributes; this is the guard of the item model for one that is made by hand (the reader of the rule is replaced here): it is raised at the tier the rule opens and
    above, and never below it, where the Amplification does nothing."""
    original = rules_module.amplification
    good = dict(original(LIVE))
    rules = variant()
    monkeypatch.setattr(rules_module, "amplification", lambda made: {**good, "stats": ["AC", "STR"]} if made is rules else original(made))
    for tier in range(0, 11):
        assert at_tier(record({"STR": 40}), tier, rules).heroic == {}, tier
    with pytest.raises(ValueError, match="tier.amplification names 'AC'"):
        at_tier(record({"STR": 40}), 11, rules)


def test_the_worn_haste_of_the_rule_goes_to_an_item_that_has_haste_at_the_top_tier_only():
    per_tier = LIVE.get("haste.worn_per_tier")
    rules = variant(haste=5)
    assert at_tier(record({"HASTE": 20}), 11, rules).haste == 20 + 11 * per_tier + 5  # (the client: +5 worn haste if the donor has haste)
    assert at_tier(record({"HASTE": 20}), 10, rules).haste == 20 + 10 * per_tier
    assert at_tier(record({"STR": 20}), 11, rules).haste == 0  # (an item with no haste gets none)
    assert at_tier(record({"HASTE": -5}), 11, rules).haste == -5  # (a slowing item is no donor of haste)
    assert at_tier(record({"HASTE": 20}), 11, LIVE).haste == 20 + 11 * per_tier  # (live: 0)


def test_the_weapon_term_of_the_rule_is_the_untiered_damage_over_its_divisor_rounded_half_up():
    weapon = {"skill": "1H Slashing", "dmg": 22, "delay": 26, "bonus": None}
    live = at_tier(record(weapon=weapon, slots=["PRIMARY"]), 11, LIVE)
    assert live.weapon == WeaponVec("1H Slashing", 46, 26, None, False)  # (22 + 22 * 11 * 10 // 100: the tier part alone, 0 in the live rules for the term)
    with_term = at_tier(record(weapon=weapon, slots=["PRIMARY"]), 11, variant(damage=5))
    assert with_term.weapon.dmg == 46 + 4 and with_term.weapon.delay == 26  # (int(0.2 * 22 + 0.5) = 4: the client's term for an item that is its own donor)
    assert at_tier(record(weapon=weapon, slots=["PRIMARY"]), 10, variant(damage=5)).weapon.dmg == 22 + 22 * 10 * 10 // 100
    small = {"skill": "1H Slashing", "dmg": 7, "delay": 20, "bonus": None}
    assert at_tier(record(weapon=small, slots=["PRIMARY"]), 11, variant(damage=5)).weapon.dmg == 7 + 7 * 11 * 10 // 100 + 1  # (int(1.4 + 0.5) = 1)
    assert at_tier(record(weapon=small, slots=["PRIMARY"]), 11, variant(damage=2)).weapon.dmg == 7 + 7 * 11 * 10 // 100 + 4  # (7 / 2 = 3.5 rounds up to 4)


def test_the_weapon_term_does_not_depend_on_the_damage_rule_of_a_robustness_run_and_leaves_a_shield_alone():
    weapon = {"skill": "1H Slashing", "dmg": 22, "delay": 26, "bonus": None}
    assert at_tier(record(weapon=weapon, slots=["PRIMARY"]), 11, variant(damage=5), weapon_pct=5).weapon.dmg == 22 + 22 * 11 * 5 // 100 + 4
    shield = record({"AC": 30}, slots=["SECONDARY"], item_type="Shield", weapon={"skill": None, "dmg": 22, "delay": 26, "bonus": None})
    assert at_tier(shield, 11, variant(damage=5)).weapon is None


def test_a_document_that_is_not_strict_and_holds_the_rule_at_its_own_top_tier_10_gives_heroic_from_10():
    data = json.loads(frozen.RULES_FILE.read_text(encoding="utf-8"))
    live_rule = next(entry for entry in levels.live_data()["rules"] if entry["id"] == "tier.amplification")
    data["rules"].append({**copy.deepcopy(live_rule), "value": {**live_rule["value"], "tier": 10}})
    rules = rules_module.Rules(data)
    assert rules_module.top_tier(rules) == 10 and rules_module.amplification(rules)["tier"] == 10
    assert at_tier(record({"STR": 40}), 9, rules).heroic == {}
    assert at_tier(record({"STR": 40}), 10, rules).heroic == {"STR": 8}
    with pytest.raises(ValueError, match="0 to 10"):
        at_tier(record({"STR": 40}), 11, rules)


# ---- the item vector ----------------------------------------------------------------------------------------------------------


def test_the_heroic_stats_are_part_of_what_makes_two_vectors_equal_and_default_to_none():
    plain = ItemVec("a", "a", frozenset({"HEAD"}), frozenset(), None, False, {}, {}, 0, 0, None, False, 0)
    assert plain.heroic == {}
    other = ItemVec("a", "a", frozenset({"HEAD"}), frozenset(), None, False, {}, {}, 0, 0, None, False, 0, heroic={"STR": 1})
    assert other != plain and hash(other) == hash(plain)  # (hashed by key and tier, as before)


def test_the_catalog_item_is_not_changed_by_making_its_vector():
    raw = record({"STR": 20})
    before = copy.deepcopy(raw)
    at_tier(raw, 11, LIVE)
    assert raw == before
    assert items.MAX_TIER == 10  # (the top of a document that does not say, as before)
