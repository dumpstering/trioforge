"""Tests for the tier rule ``never``: an item that cannot be upgraded stays at +0 whatever the tier of the kit.

The catalog says so by ``tier_rule == "never"``. In a kit of tier T such an item has its +0 stats, resists, haste, regeneration, weapon damage and weight, gets no heroic stat and no fifth of the Amplification at the top tier, and costs no
motes. It arrives at +0 and every tier mode scores it at +0. Every item below is invented, and the expected numbers are written out by hand.
"""

import pytest

from trioforge import rules as rules_module
from trioforge.model import tiers
from trioforge.model.items import at_tier
from trioforge.model.tiers import arrival_tier, cost_to_reach, tier_for_mode

LIVE = rules_module.load()
TOP = rules_module.top_tier(LIVE)


def record(rule="never", **changes):
    """A schema-shaped catalog item with an invented name, with a stat of each kind that grows with the tier."""
    base = {
        "key": "w9201", "name": "Trinket of Invented Tests", "slots": ["RANGE"], "classes": ["ALL"], "races": ["ALL"], "deity": None, "flags": [],
        "stats": {"AC": 75, "STR": 20, "HP": 100, "HASTE": 20, "HPREG": 2, "ATK": 30}, "sv": {"FIRE": 15}, "weight": 2.0, "item_type": None, "weapon": None,
        "tier_rule": rule,
    }
    base.update(changes)
    return base


# ---- the rule and the tier modes ----------------------------------------------------------------------------------------


def test_never_is_a_tier_rule_the_functions_read():
    assert "never" in tiers.TIER_RULES and set(tiers.TIER_RULES) == {"drop", "fixed0", "spell", "never"}


@pytest.mark.parametrize("difficulty", range(0, 5))
def test_an_item_that_cannot_be_upgraded_arrives_at_plus_zero_and_every_mode_scores_it_there(difficulty):
    item = record()
    assert arrival_tier(item, difficulty) == 0
    assert tier_for_mode(item, "arrives", D=difficulty) == 0
    assert tier_for_mode(item, "ready4", D=difficulty) == 0  # not +4: nothing brings it there
    for n in range(0, TOP + 1):
        assert tier_for_mode(item, "fixed", D=difficulty, N=n, top=TOP) == 0


def test_the_mode_still_checks_its_input_for_such_an_item():
    with pytest.raises(ValueError):
        tier_for_mode(record(), "fixed")  # fixed needs N
    with pytest.raises(ValueError):
        tier_for_mode(record(), "fixed", N=TOP + 1, top=TOP)
    with pytest.raises(ValueError):
        tier_for_mode(record(), "arrives", D=5)
    with pytest.raises(ValueError):
        tier_for_mode(record(), "soon")


def test_nothing_brings_such_an_item_up_a_tier_and_no_step_costs_anything():
    item = record()
    assert cost_to_reach(item, 0, 0) == {"exp": 0, "copies_at_arrival": 0, "potentials": 0}
    for stop in (1, 4, 10):
        with pytest.raises(ValueError, match="cannot be upgraded"):
            cost_to_reach(item, 0, stop)
    with pytest.raises(ValueError, match="cannot be upgraded"):
        cost_to_reach(item, 4, 10)
    with pytest.raises(ValueError):
        cost_to_reach(item, 4, 2)  # a lower tier stays refused, as for any item


# ---- the numbers of the item in a kit of a tier --------------------------------------------------------------------------


@pytest.mark.parametrize("n", range(0, TOP + 1))
def test_in_a_kit_of_any_tier_the_item_has_its_plus_zero_numbers(n):
    plain = at_tier(record(), 0, LIVE)
    vec = at_tier(record(), n, LIVE)
    assert vec.stats == plain.stats == {"AC": 75, "STR": 20, "HP": 100, "ATK": 30, "HPREG": 2}
    assert vec.sv == plain.sv == {"FIRE": 15}
    assert vec.haste == plain.haste == 20
    assert vec.weight10 == plain.weight10 == 20  # (the weight does not fall with the tier either)
    assert vec.heroic == {}


def test_the_item_is_in_the_pool_of_its_kits_tier_so_a_pool_stays_one_tier_and_an_item_says_it_cannot_be_upgraded():
    vec = at_tier(record(), TOP, LIVE)
    assert vec.tier == TOP  # (the tier of the kit it is worn in: a pool is made of vectors of one tier)
    assert vec.no_upgrade is True
    assert at_tier(record("drop"), TOP, LIVE).no_upgrade is False
    assert at_tier({k: v for k, v in record().items() if k != "tier_rule"}, TOP, LIVE).no_upgrade is False  # (a hand-built item has no rule)


def test_a_rule_that_is_not_never_scales_as_it_always_did():
    for rule in ("drop", "fixed0", "spell"):
        vec = at_tier(record(rule), 4, LIVE)
        assert vec.stats["AC"] == 75 + 30 and vec.stats["STR"] == 20 + 8 and vec.haste == 20 + 4 * LIVE.get("haste.worn_per_tier")


def test_no_amplification_at_the_top_tier_for_an_item_that_cannot_be_upgraded():
    weapon = {"skill": "1H Slashing", "dmg": 22, "delay": 30, "bonus": None}
    item = record(weapon=weapon, slots=["PRIMARY"], stats={"STR": 25, "CHA": 15, "AC": 10, "HASTE": 10}, sv={"FIRE": 15})
    vec = at_tier(item, TOP, LIVE)
    assert vec.heroic == {} and vec.amplified is False and vec.amplified_damage is False
    assert vec.stats == {"AC": 10, "STR": 25, "CHA": 15} and vec.sv == {"FIRE": 15} and vec.haste == 10
    assert vec.weapon is not None and vec.weapon.dmg == 22  # (a damage of 22 reads 22: no tier, no fifth)
    ordinary = at_tier({**item, "tier_rule": "drop"}, TOP, LIVE)
    assert ordinary.heroic and ordinary.weapon.dmg == 50  # (and the same item that can be upgraded reads 50 at +11, as the tests of the heroic stats have it)


def test_the_value_of_the_item_does_not_depend_on_the_tier_of_the_kit_it_is_worn_in():
    first = at_tier(record(), 0, LIVE)
    for n in range(1, TOP + 1):
        later = at_tier(record(), n, LIVE)
        assert (later.stats, later.sv, later.haste, later.weight10, later.weapon, later.heroic) == (first.stats, first.sv, first.haste, first.weight10, first.weapon, first.heroic)


# ---- the mote order -------------------------------------------------------------------------------------------------------


def test_the_mote_order_never_spends_a_mote_on_an_item_that_cannot_be_upgraded():
    from test_motes import HP_ONLY, PLACE, RECORDS, RULES, kit_of, order, walk

    never = {**RECORDS["w1"], "key": "w1n", "tier_rule": "never"}  # (the best chest piece of the other tests, but it cannot be upgraded)
    records = {**RECORDS, "w1n": never}
    only = order(HP_ONLY, {PLACE["CHEST"]: ("w1n", 0)}, records=records)
    assert only.steps == () and only.ending == "top" and only.left == 0 and only.spent == 0  # nothing to spend a mote on: not "no gain", which says that motes could still be spent
    mixed = order(HP_ONLY, {PLACE["CHEST"]: ("w1n", 4), PLACE["HEAD"]: ("w2", 0)}, records=records)  # (a kit of tier 4: the chest piece has its +0 numbers)
    assert {step.key for step in mixed.steps} == {"w2"}  # the head takes every mote
    assert [step.to_tier for step in mixed.steps] == list(range(1, 11)) and mixed.ending == "top" and mixed.left == 0
    kit = kit_of({PLACE["CHEST"]: ("w1n", 4), PLACE["HEAD"]: ("w2", 0)}, records)
    assert kit[PLACE["CHEST"]].no_upgrade and kit[PLACE["CHEST"]].stats == {"HP": 100}


def test_the_motes_asked_for_are_not_counted_against_an_item_that_cannot_take_them():
    from test_motes import HP_ONLY, PLACE, RECORDS, order

    never = {**RECORDS["w1"], "key": "w1n", "tier_rule": "never"}
    records = {**RECORDS, "w1n": never}
    limited = order(HP_ONLY, {PLACE["CHEST"]: ("w1n", 0), PLACE["HEAD"]: ("w2", 0)}, 3, records=records)
    assert [step.key for step in limited.steps] == ["w2", "w2", "w2"] and (limited.ending, limited.left, limited.spent) == ("motes", 7, 3)


# ---- what a visitor owns and what the Upgrade tool offers ------------------------------------------------------------------


def test_an_owned_item_that_cannot_be_upgraded_is_owned_at_plus_zero_whatever_tier_was_written_and_the_counts_add_up():
    from trioforge import upgrade

    index = {"w9201": record(), "w9202": record("drop", key="w9202", name="Ring of Invented Upgrades", slots=["FINGER"])}
    owned = upgrade.owned_set(index, [("w9201@4", 1), ("w9201@0", 2), ("w9202@4", 1)], LIVE)
    assert {(item.key, item.tier): count for item, count in owned.items()} == {("w9201", 0): 3, ("w9202", 4): 1}
    with pytest.raises(ValueError, match="owned twice"):
        upgrade.owned_set(index, [("w9202@4", 1), ("w9202@4", 1)], LIVE)  # (an item that can be upgraded is still owned twice at one tier)


def test_the_candidates_of_every_tier_mode_score_such_an_item_at_plus_zero_and_the_others_as_before():
    from trioforge import upgrade

    records = [record(), record("drop", key="w9202", name="Ring of Invented Upgrades", slots=["FINGER"])]
    for mode in ({"mode": "ready4"}, {"mode": "arrives", "D": 3}, {"mode": "fixed", "N": 7}):
        got = {item.key: item.tier for item in upgrade.scored_candidates(records, mode["mode"], LIVE, mode.get("D", 4), mode.get("N"))}
        assert got["w9201"] == 0, mode
    assert {item.key: item.tier for item in upgrade.scored_candidates(records, "ready4", LIVE)} == {"w9201": 0, "w9202": 4}


# ---- the bundle ---------------------------------------------------------------------------------------------------------------


def test_the_bundle_of_a_world_that_has_the_amplification_lists_the_rule_never_and_the_frozen_world_keeps_its_three():
    import frozen
    from trioforge.export import browser

    assert browser._tier_rule_values(LIVE) == ["drop", "fixed0", "spell", "never"]  # (the schema's enum: the rules a record of the item table may have)
    assert browser._tier_rule_values(frozen.rules()) == ["drop", "fixed0", "spell"]  # (a bundle of the level-50 world stays as it was made)
