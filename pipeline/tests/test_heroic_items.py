"""Tests for the heroic stats of the Amplification: ``trioforge.model.items.at_tier`` at the top tier.

At the tier of the rule ``tier.amplification`` (the document's top tier, 11 in the live rules) an item carries the exaltation made from itself: a fifth of each of its untiered stats, for the
stats of the rule, as **heroic** stats (``ItemVec.heroic``), by the game client's own calculation (a whole-number division of the donor's untiered value by the divisor). The same fifth is added as a
plain value to the stats and resists that the rule's ``plain`` names, and the weapon damage term (a divisor, 5 in the live rules) and the worn haste term (5 in the live rules) are read from the rule too. A document
with no such rule (the frozen level-50 world) gives no heroic stat at any tier, and a rule without ``plain`` adds no plain fifth.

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
PLAIN = ["AC", "HP", "MANA", "END", "CHA", "FIRE", "COLD", "MAGIC", "POISON", "DISEASE", "CORRUPTION"]  # (what the live rule adds a fifth of, as plain values)
SCHOOLS = ("FIRE", "COLD", "MAGIC", "POISON", "DISEASE")
RESISTS = (*SCHOOLS, "CORRUPTION")  # (every resist of the model: the live rule names them all, though no catalog item has a corruption resist)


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


def without_plain():
    """The live rules as a document that has no ``plain`` term (an older document of the rule): the Amplification then adds heroic stats and nothing else to the stats and resists."""
    data = levels.live_data()
    rule = next(entry for entry in data["rules"] if entry["id"] == "tier.amplification")
    del rule["value"]["plain"]
    return rules_module.Rules(data)


# ---- the numbers: a fifth of the untiered stat, rounded down ------------------------------------------------------------------


def test_the_live_world_tops_out_at_11_and_the_rule_names_the_six_attributes():
    assert TOP == 11 and set(SIX) == set(HEROIC_KEYS) and tuple(HEROIC_KEYS) == SIX
    assert rules_module.amplification(LIVE) == {"tier": 11, "divisor": 5, "stats": list(SIX), "haste": 5, "damage": 5, "plain": PLAIN}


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


def test_the_model_has_no_heroic_charisma_and_no_heroic_form_for_a_stat_that_is_not_an_attribute():
    """The game shows the fifth of charisma as a heroic stat of the item; the model has no heroic form for charisma and counts those points as plain charisma (the ``plain`` term), so ``heroic`` never holds it."""
    vec = at_tier(record({"CHA": 40, "AC": 50, "HP": 100, "MANA": 100, "END": 100, "ATK": 50, "HPREG": 5}), 11, LIVE)
    assert vec.heroic == {}
    assert "CHA" not in HEROIC_KEYS
    assert vec.stats["CHA"] == 92  # (40 + max(11, 44) = 84 by the tier rule, and the fifth of 40, 8, is counted as plain charisma)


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
    vec = at_tier(record({"AC": 20, "HP": 40, "ATK": 30}), 11, without_plain())  # (a rule with no plain term: the stat rule alone; the plain fifth has its own tests below)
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
    rules = variant(haste=7)
    assert at_tier(record({"HASTE": 20}), 11, rules).haste == 20 + 11 * per_tier + 7  # (the term is an amount read from the rule: a document that says 7 adds 7)
    assert at_tier(record({"HASTE": 20}), 10, rules).haste == 20 + 10 * per_tier
    assert at_tier(record({"STR": 20}), 11, rules).haste == 0  # (an item with no haste gets none)
    assert at_tier(record({"HASTE": -5}), 11, rules).haste == -5  # (a slowing item is no donor of haste)
    assert at_tier(record({"HASTE": 20}), 11, LIVE).haste == 20 + 11 * per_tier + 5  # (live: the client's +5 worn haste if the donor has haste, as players have read it)
    assert at_tier(record({"HASTE": 20}), 11, variant(haste=0)).haste == 20 + 11 * per_tier  # (a document that says 0 adds none)


def test_the_weapon_term_of_the_rule_is_the_untiered_damage_over_its_divisor_rounded_half_up():
    weapon = {"skill": "1H Slashing", "dmg": 22, "delay": 26, "bonus": None}
    live = at_tier(record(weapon=weapon, slots=["PRIMARY"]), 11, variant(damage=0))
    assert live.weapon == WeaponVec("1H Slashing", 46, 26, None, False)  # (22 + 22 * 11 * 10 // 100: the tier part alone, with the term of the rule at 0)
    assert at_tier(record(weapon=weapon, slots=["PRIMARY"]), 11, LIVE).weapon == WeaponVec("1H Slashing", 50, 26, None, False)  # (the live rule holds the term 5: 46 + 4)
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


# ---- the plain fifth: the same fifth of the untiered value, added to the stats and resists that the rule names --------------------


def test_the_resists_and_charisma_of_an_item_at_the_top_tier_carry_a_fifth_of_their_untiered_value_on_top_of_the_tier_rule():
    item = record({"CHA": 15}, sv={school: 15 for school in SCHOOLS})
    top = at_tier(item, 11, LIVE)
    assert top.sv == {school: 34 for school in SCHOOLS} and top.stats == {"CHA": 34}  # (15 + max(11, 15 * 11 // 10) = 31, and 15 // 5 = 3 more)
    ten = at_tier(item, 10, LIVE)
    assert ten.sv == {school: 30 for school in SCHOOLS} and ten.stats == {"CHA": 30}  # (nothing below the tier of the slot)


@pytest.mark.parametrize("stat", ["AC", "HP", "MANA", "END", "CHA"])
def test_each_plain_stat_of_the_rule_gets_its_fifth_after_the_tier_scaling(stat):
    assert at_tier(record({stat: 20}), 11, LIVE).stats == {stat: 46}  # (20 + max(11, 22) = 42, and 20 // 5 = 4)
    assert at_tier(record({stat: 20}), 10, LIVE).stats == {stat: 40}


@pytest.mark.parametrize("school", RESISTS)
def test_each_resist_gets_its_fifth_after_the_tier_scaling(school):
    assert at_tier(record(sv={school: 20}), 11, LIVE).sv == {school: 46}
    assert at_tier(record(sv={school: 20}), 10, LIVE).sv == {school: 40}


@pytest.mark.parametrize(("base", "top"), [(5, 17), (4, 15), (2, 13), (1, 12), (9, 21), (10, 23)])
def test_a_base_under_5_adds_nothing_and_a_base_of_5_adds_one(base, top):
    """The tier part of a base b at +11 is b + max(11, b * 11 // 10): 5 gives 16, 4 gives 15, 2 gives 13; the fifth is b // 5."""
    assert at_tier(record({"AC": base}, sv={"FIRE": base}), 11, LIVE).sv == {"FIRE": top}
    assert at_tier(record({"AC": base}, sv={"FIRE": base}), 11, LIVE).stats == {"AC": top}
    assert at_tier(record({"AC": base}), 11, without_plain()).stats["AC"] == top - base // 5


@pytest.mark.parametrize(("base", "top"), [(-500, -100), (-9, -1), (-4, None), (-25, -5), (-60, -12)])
def test_a_negative_base_gives_a_negative_fifth_toward_zero_on_what_the_tiers_left(base, top):
    """The tiers shrink a negative value to 0 by +11 (the tier rule never passes zero), and the fifth, toward zero as the client divides (-9 gives -1, -4 gives none), is added after: -500 mana gives -100."""
    vec = at_tier(record({"MANA": base}, sv={"COLD": base}), 11, LIVE)
    assert vec.stats == ({"MANA": top} if top else {}) and vec.sv == ({"COLD": top} if top else {})
    assert at_tier(record({"MANA": base}), 11, without_plain()).stats == {}


def test_attack_the_regens_and_the_worn_haste_are_not_given_a_fifth():
    item = record({"ATK": 50, "HPREG": 5, "MANAREG": 10, "ENDREG": 15, "HASTE": 20})
    plain = at_tier(item, 11, without_plain())
    assert at_tier(item, 11, LIVE).stats == plain.stats and at_tier(item, 11, LIVE).haste == plain.haste
    assert at_tier(item, 11, LIVE).haste == 20 + 11 * LIVE.get("haste.worn_per_tier") + 5  # (the flat 5 of the slot, not a fifth of the haste: that would be 4)
    assert at_tier(item, 11, LIVE).stats["ATK"] == 50


def test_the_stats_of_the_item_vector_keep_the_order_of_the_model_when_a_fifth_brings_back_a_stat_the_tiers_removed():
    vec = at_tier(record({"AC": -10, "STR": 10, "CHA": 5, "HP": 40, "ATK": 7}), 11, LIVE)
    assert list(vec.stats) == ["AC", "STR", "CHA", "HP", "ATK"]
    assert vec.stats == {"AC": -2, "STR": 21, "CHA": 17, "HP": 92, "ATK": 7}  # (STR is no plain stat: 10 + max(11, 11) = 21)


def test_a_rule_without_a_plain_term_adds_no_plain_fifth_and_gives_the_numbers_of_the_tier_rule_alone():
    assert "plain" not in rules_module.amplification(without_plain())
    item = record({"AC": 20, "CHA": 15, "HP": 40, "STR": 20}, sv={school: 15 for school in SCHOOLS})
    vec = at_tier(item, 11, without_plain())
    assert vec.sv == {school: 31 for school in SCHOOLS} and vec.stats == {"AC": 42, "STR": 42, "CHA": 31, "HP": 84}
    assert vec.heroic == {"STR": 4}


def test_the_plain_term_of_the_rule_says_which_stats_and_resists_count():
    rules = variant(plain=["CHA", "FIRE"])
    vec = at_tier(record({"AC": 20, "CHA": 20}, sv={"FIRE": 20, "COLD": 20}), 11, rules)
    assert vec.stats == {"AC": 42, "CHA": 46} and vec.sv == {"FIRE": 46, "COLD": 42}
    assert at_tier(record({"AC": 20, "CHA": 20}, sv={"FIRE": 20}), 11, variant(plain=[])).stats == {"AC": 42, "CHA": 42}


def test_the_divisor_of_the_rule_divides_the_plain_values_too():
    assert at_tier(record({"CHA": 15}, sv={"FIRE": 15}), 11, variant(divisor=10)).stats == {"CHA": 32}  # (31 + 15 // 10)
    assert at_tier(record({"CHA": 15}, sv={"FIRE": 15}), 11, variant(divisor=3)).sv == {"FIRE": 36}  # (31 + 15 // 3)


def test_a_plain_term_the_model_cannot_implement_is_refused_where_it_applies_and_not_below_its_tier(monkeypatch):
    original = rules_module.amplification
    good = dict(original(LIVE))
    rules = variant()
    monkeypatch.setattr(rules_module, "amplification", lambda made: {**good, "plain": ["CHA", "STR"]} if made is rules else original(made))
    for tier in range(0, 11):
        assert at_tier(record({"CHA": 40}), tier, rules).stats == at_tier(record({"CHA": 40}), tier, without_plain()).stats, tier
    with pytest.raises(ValueError, match="tier.amplification plain names 'STR'"):
        at_tier(record({"CHA": 40}), 11, rules)
    other = variant()  # (a rules object of its own: the reading of a rule is kept for each)
    monkeypatch.setattr(rules_module, "amplification", lambda made: {**good, "plain": "CHA"} if made is other else original(made))
    with pytest.raises(ValueError, match="plain must be a list"):
        at_tier(record({"CHA": 40}), 11, other)


def test_the_frozen_world_and_the_tiers_below_the_slot_have_no_plain_fifth():
    item = record({"CHA": 15, "AC": 30}, sv={"FIRE": 15})
    for tier in range(11):
        assert at_tier(item, tier, FROZEN).stats == at_tier(item, tier, without_plain()).stats
        assert at_tier(item, tier, FROZEN).sv == at_tier(item, tier, without_plain()).sv


# ---- the weapon damage term: the untiered damage over the divisor, rounded half up -------------------------------------------------


@pytest.mark.parametrize(("base", "at_10", "at_11"), [(11, 22, 25), (17, 34, 38), (45, 90, 103), (22, 44, 50), (42, 84, 96), (35, 70, 80)])
def test_a_weapon_at_the_top_tier_adds_a_fifth_of_its_untiered_damage_rounded_half_up(base, at_10, at_11):
    """+10 doubles the damage; +11 is the tier part (base + base * 11 * 10 // 100) and the fifth of the base rounded half up: 11 is 11 + 12 + 2 (2.2), 17 is 17 + 18 + 3 (3.4), 45 is 45 + 49 + 9, 22 is 22 + 24 + 4."""
    weapon = {"skill": "1H Slashing", "dmg": base, "delay": 26, "bonus": None}
    item = record(weapon=weapon, slots=["PRIMARY"])
    assert at_tier(item, 10, LIVE).weapon.dmg == at_10
    assert at_tier(item, 11, LIVE).weapon.dmg == at_11
    assert at_tier(item, 11, LIVE).weapon.delay == 26
    assert at_tier(item, 11, variant(damage=0)).weapon.dmg == at_11 - (2 * base + 5) // 10


@pytest.mark.parametrize(("base", "top"), [(2, 4), (3, 7), (7, 15), (1, 2)])
def test_a_small_weapon_rounds_its_fifth_half_up(base, top):
    item = record(weapon={"skill": "1H Slashing", "dmg": base, "delay": 20, "bonus": None}, slots=["PRIMARY"])
    assert at_tier(item, 11, LIVE).weapon.dmg == top  # (2: 2 + 2 + 0; 3: 3 + 3 + 1 (0.6); 7: 7 + 7 + 1 (1.4); 1: 1 + 1 + 0)


def test_the_weapon_term_is_not_given_to_the_frozen_world_a_shield_or_a_weapon_with_no_damage():
    weapon = {"skill": "1H Slashing", "dmg": 22, "delay": 26, "bonus": None}
    assert at_tier(record(weapon=weapon, slots=["PRIMARY"]), 10, FROZEN).weapon.dmg == 44
    shield = record({"AC": 30}, slots=["SECONDARY"], item_type="Shield", weapon=weapon)
    assert at_tier(shield, 11, LIVE).weapon is None
    assert at_tier(record(weapon={**weapon, "dmg": 0}, slots=["PRIMARY"]), 11, LIVE).weapon.dmg == 0


# ---- whether the Amplification changed the numbers of an item -----------------------------------------------------------------------


def test_an_item_vector_says_whether_the_amplification_changed_a_stat_a_resist_the_haste_or_a_heroic_stat():
    """``amplified`` is about the stats of the item (what its table of stats shows); the weapon term has a flag of its own, below."""
    weapon = {"skill": "1H Slashing", "dmg": 22, "delay": 26, "bonus": None}
    assert at_tier(record({"STR": 15}), 11, LIVE).amplified  # (a heroic stat)
    assert at_tier(record({"CHA": 15}), 11, LIVE).amplified  # (a plain fifth)
    assert at_tier(record(sv={"FIRE": 15}), 11, LIVE).amplified  # (a plain fifth of a resist)
    assert at_tier(record({"HASTE": 20}), 11, LIVE).amplified  # (the worn haste term)
    assert not at_tier(record({"HASTE": 20}), 11, variant(haste=0)).amplified  # (a document that says 0 for it changes nothing)
    assert not at_tier(record({"ATK": 50}), 11, LIVE).amplified  # (no term reads attack)
    assert not at_tier(record({"CHA": 4}), 11, LIVE).amplified  # (a fifth of 4 is none)
    assert not at_tier(record(weapon=weapon, slots=["PRIMARY"]), 11, LIVE).amplified  # (a weapon with no stat: only its damage changed)
    assert not at_tier(record({"STR": 15, "CHA": 15}), 10, LIVE).amplified  # (below the tier)
    assert not at_tier(record({"STR": 15, "CHA": 15}), 10, FROZEN).amplified
    assert at_tier(record({"CHA": 15}, weapon=weapon, slots=["PRIMARY"]), 11, variant(damage=0)).amplified  # (and the damage term does not decide it)


def test_an_item_vector_says_whether_the_weapon_term_changed_its_damage():
    weapon = {"skill": "1H Slashing", "dmg": 22, "delay": 26, "bonus": None}
    top = at_tier(record(weapon=weapon, slots=["PRIMARY"]), 11, LIVE)
    assert top.amplified_damage and not top.amplified  # (22 gives 4 more; nothing else of the item is the Amplification's)
    assert at_tier(record({"CHA": 15}, weapon=weapon, slots=["PRIMARY"]), 11, LIVE).amplified_damage
    assert not at_tier(record(weapon=weapon, slots=["PRIMARY"]), 10, LIVE).amplified_damage  # (below the tier)
    assert not at_tier(record(weapon=weapon, slots=["PRIMARY"]), 10, FROZEN).amplified_damage
    assert not at_tier(record(weapon=weapon, slots=["PRIMARY"]), 11, variant(damage=0)).amplified_damage  # (a rule whose divisor is 0 adds none)
    small = {"skill": "1H Slashing", "dmg": 2, "delay": 26, "bonus": None}
    assert not at_tier(record(weapon=small, slots=["PRIMARY"]), 11, LIVE).amplified_damage  # (2 over 5 rounds to 0: the term is 0)
    assert not at_tier(record(weapon={**weapon, "dmg": 0}, slots=["PRIMARY"]), 11, LIVE).amplified_damage
    shield = record({"AC": 30}, slots=["SECONDARY"], item_type="Shield", weapon=weapon)
    assert not at_tier(shield, 11, LIVE).amplified_damage and at_tier(shield, 11, LIVE).amplified  # (a shield has no weapon; its armor class gains a fifth)
    assert not at_tier(record({"STR": 15}), 11, LIVE).amplified_damage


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
