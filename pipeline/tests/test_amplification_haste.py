"""The worn haste of the Amplification: 5 more at +11 for an item that has haste (``tier.amplification``, term ``haste``).

The client's calculation adds a flat 5 worn haste to an item that has haste when it counts the exaltation made from the item itself. Players have read it in the game: taking the own Amplification out of a +11 item
lost 5 haste (and 10 hit points, a fifth of 50). The expected numbers are written out by hand: an item of 20 haste is 20 + 1 a tier, so 30 at +10, 31 at +11 by the tier rule and 36 at +11 with the Amplification.
"""

from __future__ import annotations

import pytest

import frozen
from trioforge import rules as rules_module
from trioforge.model.formulas import EvalProfile, PoolSpec, evaluate
from trioforge.model.items import SLOT_INSTANCES, at_tier

LIVE = rules_module.load()
FROZEN = frozen.rules()
NAKED = {key: 100 for key in "STR STA AGI DEX WIS INT CHA".split()}
POOLS = {
    "HP": (PoolSpec("WAR", 1500, 5.0),),
    "MANA": (PoolSpec("CLR", 900, 4.5, "WIS"),),
    "END": (PoolSpec("WAR", 900, 4.5),),
}


def record(stats=None, **changes):
    """A schema-shaped catalog item with an invented name; ``changes`` replace whole fields."""
    base = {
        "key": "w9201", "name": "Belt of Invented Haste", "slots": ["WAIST"], "classes": ["ALL"], "races": ["ALL"], "deity": None, "flags": [],
        "stats": dict(stats or {}), "sv": {}, "weight": 0.1, "item_type": None, "weapon": None,
    }
    base.update(changes)
    return base


def test_the_live_rule_adds_5_worn_haste_and_a_step_of_a_tier_is_1():
    assert rules_module.amplification(LIVE)["haste"] == 5
    assert LIVE.get("haste.worn_per_tier") == 1  # (the hand-written numbers below are base + tier + the 5 of the slot)
    assert rules_module.top_tier(LIVE) == 11 and rules_module.amplification(LIVE)["tier"] == 11


@pytest.mark.parametrize("tier", range(0, 11))
def test_a_haste_item_is_unchanged_below_the_top_tier(tier):
    vec = at_tier(record({"HASTE": 20}), tier, LIVE)
    assert vec.haste == 20 + tier and not vec.amplified


@pytest.mark.parametrize(("base", "worn"), [(1, 17), (20, 36), (34, 50), (70, 86)])
def test_a_haste_item_at_11_is_its_base_and_11_and_5(base, worn):
    vec = at_tier(record({"HASTE": base}), 11, LIVE)
    assert vec.haste == worn == base + 11 + 5
    assert vec.amplified  # (the Amplification changed a number of the item)


def test_the_5_comes_with_the_other_terms_of_the_slot_and_changes_no_other_number():
    plain = at_tier(record({"STR": 20, "HP": 100}), 11, LIVE)
    both = at_tier(record({"STR": 20, "HP": 100, "HASTE": 20}), 11, LIVE)
    assert both.haste == 36 and both.heroic == plain.heroic == {"STR": 4} and both.stats == plain.stats  # (a fifth of the strength as heroic, and of the hit points as plain, as before)
    assert both.stats["HP"] == plain.stats["HP"]


@pytest.mark.parametrize("stats", [{}, {"HASTE": 0}, {"STR": 20}])
def test_an_item_without_haste_gains_none(stats):
    assert at_tier(record(stats), 11, LIVE).haste == 0


def test_an_item_that_slows_is_no_donor_of_haste_and_gains_none():
    vec = at_tier(record({"HASTE": -5}), 11, LIVE)
    assert vec.haste == -5


def test_an_item_that_cannot_be_upgraded_gains_none_at_any_tier_of_the_kit():
    item = record({"HASTE": 20}, tier_rule="never")
    for tier in (0, 4, 10, 11):
        vec = at_tier(item, tier, LIVE)
        assert vec.haste == 20 and not vec.amplified and vec.no_upgrade, tier  # (its +0 haste: no step of a tier and no Amplification)


def test_the_frozen_level_50_world_is_unchanged():
    assert rules_module.amplification(FROZEN) is None and rules_module.top_tier(FROZEN) == 10
    for tier, worn in ((0, 20), (4, 24), (10, 30)):
        vec = at_tier(record({"HASTE": 20}), tier, FROZEN)
        assert vec.haste == worn and not vec.amplified and not vec.heroic, tier
    with pytest.raises(ValueError):
        at_tier(record({"HASTE": 20}), 11, FROZEN)  # (the frozen world has no +11)


def test_a_document_that_says_0_adds_nothing_and_another_amount_is_added_as_it_is():
    import levels

    for amount, worn in ((0, 31), (5, 36), (7, 38)):
        document = levels.live_data()
        next(rule for rule in document["rules"] if rule["id"] == "tier.amplification")["value"]["haste"] = amount
        assert at_tier(record({"HASTE": 20}), 11, rules_module.Rules(document)).haste == worn  # (the term is an amount, read from the rule: 20 and 11 a tier and the amount)


def profile(**changes):
    base = dict(level=55, naked=NAKED, weights={"HASTE": 1}, pools=POOLS, haste_cap=85)
    base.update(changes)
    return EvalProfile(**base)


def kit_with(item):
    kit = [None] * len(SLOT_INSTANCES)
    kit[SLOT_INSTANCES.index("WAIST")] = item
    return kit


@pytest.mark.parametrize(
    ("base", "tier", "counted"),
    [
        (70, 10, 80),  # (70 and 10 a tier: under the cap of 85)
        (69, 11, 85),  # (69, 11 and 5: just the cap)
        (70, 11, 85),  # (86 worn: the cap of levels 51 to 59 binds, and one point of it is not counted)
        (80, 11, 85),  # (96 worn)
        (50, 11, 66),  # (66 worn, under it)
    ],
)
def test_the_haste_cap_binds_on_the_haste_the_item_has_at_the_top_tier(base, tier, counted):
    vec = at_tier(record({"HASTE": base}), tier, LIVE)
    assert vec.haste == base + tier + (5 if tier == 11 else 0)
    assert evaluate(profile(), kit_with(vec)).F == counted


def test_a_cap_with_a_monk_in_the_trio_lets_the_extra_5_count():
    vec = at_tier(record({"HASTE": 80}), 11, LIVE)  # (96 worn)
    assert evaluate(profile(haste_cap=95), kit_with(vec)).F == 95
    assert evaluate(profile(haste_cap=100), kit_with(vec)).F == 96
