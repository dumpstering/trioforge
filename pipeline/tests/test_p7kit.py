"""The "why" of the kit rows of a trio page (p7kit): what each stat of an item is worth in the default kit, and the stats of a row.

``trioforge.precompute.kitwhy`` values the default kit with ``evaluate_truthful`` (the kit at the haste it counts, as the solver does) and
again with one stat of one item taken away: the difference is what that stat is worth there, so a stat past its cap shows 0. The site
(``trioforge.site.view``) words it, and words the stats of a row from ``at_tier``, the numbers the solver used. These tests hold the loss to
the evaluator's own difference, to the last bit, on hand-built kits.
"""

from __future__ import annotations

import dataclasses
from fractions import Fraction as F

import pytest

from solver_helpers import make_buff, make_buffset, make_item
from trioforge.model.formulas import ATTRIBUTES, EvalProfile, PoolSpec, evaluate_truthful
from trioforge.model.items import SLOT_INSTANCES, WeaponVec
from trioforge.precompute import kitwhy

NAKED = {k: 100 for k in "STR STA AGI DEX WIS INT CHA".split()}
POOLS = {
    "HP": (PoolSpec("WAR", 1500, 5.0), PoolSpec("CLR", 1320, 4.4), PoolSpec("ENC", 1200, 4.0)),
    "MANA": (PoolSpec("CLR", 900, 4.5, "WIS"), PoolSpec("ENC", 900, 4.5, "INT")),
    "END": (PoolSpec("WAR", 900, 4.5), PoolSpec("CLR", 456, 3.25), PoolSpec("ENC", 260, 1.25)),
}
WEIGHTS = {"HP": 1, "AC": 2, "ATK": 1, "HASTE": 30, "DMG": 40, "SV": 3, "HPREG": 5, "DEX": 1}


def profile(**changes):
    base = dict(level=50, naked=NAKED, weights=WEIGHTS, pools=POOLS, haste_cap=75, softcap=(400, F(1, 4)), caps={"regen": {"HP": 30, "MANA": 15, "END": 15}, "resist": 200})
    base.update(changes)
    return EvalProfile(**base)


def kit_of(**places):
    """A kit of 22 places: ``places`` maps a place name (HEAD, PRIMARY, EAR_2 for the second ear) to an item."""
    kit = [None] * len(SLOT_INSTANCES)
    seen = {}
    for index, name in enumerate(SLOT_INSTANCES):
        seen[name] = seen.get(name, 0) + 1
        key = name if seen[name] == 1 else f"{name}_{seen[name]}"
        if key in places:
            kit[index] = places[key]
    return kit


def independent_loss(prof, kit, index, change, totals=None, setup="dw"):
    """The kit's value less the value with the item of ``index`` changed, by the evaluator alone (written out again here)."""
    base = evaluate_truthful(prof, kit, totals, setup=setup).F
    trial = list(kit)
    trial[index] = dataclasses.replace(kit[index], **change)
    return base - evaluate_truthful(prof, trial, totals, setup=setup).F


def terms(place):
    return {term[0]: term for term in place["loss"]}


# ---- the loss of a stat ---------------------------------------------------------------------------------------------------------


def test_the_loss_of_a_stat_below_its_cap_is_the_evaluators_difference_exactly():
    prof = profile()
    helm = make_item("helm", {"HEAD"}, stats={"AC": 20, "HP": 50, "ATK": 12})
    kit = kit_of(HEAD=helm)
    rows = kitwhy.why_places(prof, kit, None, "stick")
    head = rows[SLOT_INSTANCES.index("HEAD")]
    assert head["key"] == "helm"
    for stat in ("AC", "HP", "ATK"):
        without = {k: v for k, v in helm.stats.items() if k != stat}
        want = independent_loss(prof, kit, 0, {"stats": without}, setup="stick")
        assert want > 0
        assert terms(head)[stat][1] == float(want)  # exactly, not nearly
    assert [term[0] for term in head["loss"]] == sorted(terms(head), key=lambda stat: -terms(head)[stat][1])  # the largest loss first


def test_a_resist_past_the_cap_loses_nothing_and_says_why():
    prof = profile()
    cloak = make_item("cloak", {"BACK"}, sv={"FIRE": 40})
    ring_a = make_item("ring_a", {"FINGER"}, sv={"FIRE": 150})
    ring_b = make_item("ring_b", {"FINGER"}, sv={"FIRE": 150})
    kit = kit_of(BACK=cloak, FINGER=ring_a, FINGER_2=ring_b)  # 340 fire against a cap of 200
    rows = kitwhy.why_places(prof, kit, None, "stick")
    back = terms(rows[SLOT_INSTANCES.index("BACK")])["FIRE"]
    assert tuple(back) == ("FIRE", 0.0, "resist-cap")  # (the cloak's 40 are all past the cap)
    assert back[1] == float(independent_loss(prof, kit, SLOT_INSTANCES.index("BACK"), {"sv": {}}, None, "stick")) == 0.0
    ring = terms(rows[SLOT_INSTANCES.index("FINGER")])["FIRE"]  # without a ring the count is 190, 10 short of the cap
    assert ring[1] == float(independent_loss(prof, kit, SLOT_INSTANCES.index("FINGER"), {"sv": {}}, None, "stick")) > 0
    assert ring[2] is None  # (no reason is given for a stat that is worth something)


def test_a_resist_below_the_cap_loses_what_it_takes_off_the_count():
    prof = profile()
    cloak = make_item("cloak", {"BACK"}, sv={"FIRE": 90})
    ring = make_item("ring", {"FINGER"}, sv={"FIRE": 150})
    kit = kit_of(BACK=cloak, FINGER=ring)  # 240 of a cap of 200: without the cloak the count is 150 (50 short), without the ring 90 (110 short)
    rows = kitwhy.why_places(prof, kit, None, "stick")
    cloak_term = terms(rows[SLOT_INSTANCES.index("BACK")])["FIRE"]
    ring_term = terms(rows[SLOT_INSTANCES.index("FINGER")])["FIRE"]
    assert cloak_term[1] == float(independent_loss(prof, kit, SLOT_INSTANCES.index("BACK"), {"sv": {}}, None, "stick"))
    assert ring_term[1] == float(independent_loss(prof, kit, SLOT_INSTANCES.index("FINGER"), {"sv": {}}, None, "stick"))
    assert 0 < cloak_term[1] < ring_term[1]


def test_worn_haste_past_the_cap_loses_nothing_and_one_item_covered_by_a_better_one_says_so():
    prof = profile(haste_cap=75)
    buffset = make_buffset(always=[make_buff(900, haste=50)])
    from solver_helpers import eval_totals

    totals = eval_totals(buffset, ())
    belt = make_item("belt", {"WAIST"}, haste=30)
    boots = make_item("boots", {"FEET"}, haste=20)
    kit = kit_of(WAIST=belt, FEET=boots)  # spell haste 50 of a cap of 75: the belt's 30 count 25, and the boots (20) add nothing beyond the belt
    rows = kitwhy.why_places(prof, kit, totals, "stick")
    boots_term = terms(rows[SLOT_INSTANCES.index("FEET")])["HASTE"]
    assert boots_term[1] == 0.0 and boots_term[2] == "haste-covered"
    belt_term = terms(rows[SLOT_INSTANCES.index("WAIST")])["HASTE"]
    assert belt_term[1] == float(independent_loss(prof, kit, SLOT_INSTANCES.index("WAIST"), {"haste": 0}, totals, "stick")) > 0
    at_cap = profile(haste_cap=50)
    rows = kitwhy.why_places(at_cap, kit, totals, "stick")
    assert tuple(terms(rows[SLOT_INSTANCES.index("WAIST")])["HASTE"][1:]) == (0.0, "haste-cap")


def test_a_haste_stat_is_valued_with_the_weapon_it_speeds_up():
    """Taking the haste off the belt also slows the weapon: the loss is the truthful difference, which is more than the haste term alone."""
    prof = profile()
    belt = make_item("belt", {"WAIST"}, haste=25)
    sword = make_item("sword", {"PRIMARY", "SECONDARY"}, weapon=WeaponVec("1H Slashing", 20, 30, None, False))
    kit = kit_of(WAIST=belt, PRIMARY=sword)
    rows = kitwhy.why_places(prof, kit, None, "dw")
    loss = terms(rows[SLOT_INSTANCES.index("WAIST")])["HASTE"][1]
    assert loss == float(independent_loss(prof, kit, SLOT_INSTANCES.index("WAIST"), {"haste": 0}, None, "dw"))
    assert loss > float(WEIGHTS["HASTE"] * 25)  # the haste term alone is 750; the sword's damage rose with it
    sword_term = terms(rows[SLOT_INSTANCES.index("PRIMARY")])["DAMAGE"]
    assert sword_term[1] == float(independent_loss(prof, kit, SLOT_INSTANCES.index("PRIMARY"), {"weapon": None}, None, "dw")) > 0


def test_a_negative_stat_has_a_negative_loss_and_sorts_last():
    prof = profile()
    shield = make_item("heavy", {"CHEST"}, stats={"AC": 30, "AGI": -12, "HP": 20})
    kit = kit_of(CHEST=shield)
    rows = kitwhy.why_places(prof, kit, None, "stick")
    chest = rows[SLOT_INSTANCES.index("CHEST")]
    agi = terms(chest)["AGI"]
    assert agi[1] == float(independent_loss(prof, kit, SLOT_INSTANCES.index("CHEST"), {"stats": {"AC": 30, "HP": 20}}, None, "stick"))
    assert agi[1] < 0 and chest["loss"][-1][0] == "AGI"


def test_an_empty_place_has_no_row_and_a_stat_the_model_does_not_score_is_left_out():
    prof = profile()
    bad = make_item("odd", {"HEAD"}, stats={"HP": 10}, sv={"CORRUPTION": 40})
    rows = kitwhy.why_places(prof, kit_of(HEAD=bad), None, "stick")
    assert rows[1] is None and len(rows) == len(SLOT_INSTANCES)
    assert [term[0] for term in rows[0]["loss"]] == ["HP"]


def test_the_same_item_in_two_places_is_judged_place_by_place():
    prof = profile()
    ring = make_item("ring", {"FINGER"}, sv={"FIRE": 120})
    kit = kit_of(FINGER=ring, FINGER_2=ring)  # 240 of a cap of 200: each is worth 40 less than it carries
    rows = kitwhy.why_places(prof, kit, None, "stick")
    a, b = (terms(rows[i])["FIRE"][1] for i in (SLOT_INSTANCES.index("FINGER"), SLOT_INSTANCES.index("FINGER") + 1))
    assert a == b == float(independent_loss(prof, kit, SLOT_INSTANCES.index("FINGER"), {"sv": {}}, None, "stick")) > 0


# ---- a stat past its cap ------------------------------------------------------------------------------------------------------


STAT_WEIGHTS = {**WEIGHTS, "MANA": 1, "CHA": 1}  # (every attribute is worth something below its cap: strength through attack, stamina through hit points, intelligence and wisdom through mana, the rest at their own weights)


@pytest.mark.parametrize("stat", ATTRIBUTES)
def test_a_stat_whose_total_without_the_item_is_still_at_its_cap_loses_nothing_and_says_so(stat):
    """The total counts the naked stat, the buffs and every item. Without the item's 40 it is 510, the cap, so none of the 40 counts."""
    prof = profile(naked={**NAKED, stat: 490}, weights=STAT_WEIGHTS)
    item = make_item("charm", {"HEAD"}, stats={stat: 40})
    kit = kit_of(HEAD=item)
    totals = {stat: 20}
    place = kitwhy.why_places(prof, kit, totals, "stick")[SLOT_INSTANCES.index("HEAD")]
    assert tuple(terms(place)[stat]) == (stat, 0.0, "stat-cap")
    assert independent_loss(prof, kit, 0, {"stats": {}}, totals, "stick") == 0  # (the reason is for a loss that is 0, as the evaluator has it)


@pytest.mark.parametrize("stat", ATTRIBUTES)
def test_a_stat_that_the_item_takes_below_its_cap_loses_what_the_evaluator_says_and_gives_no_reason(stat):
    prof = profile(naked={**NAKED, stat: 490}, weights=STAT_WEIGHTS)
    item = make_item("charm", {"HEAD"}, stats={stat: 40})
    kit = kit_of(HEAD=item)
    totals = {stat: 19}  # (509 without the item: one point of the 40 counts)
    place = kitwhy.why_places(prof, kit, totals, "stick")[SLOT_INSTANCES.index("HEAD")]
    found = terms(place)[stat]
    assert found[1] == float(independent_loss(prof, kit, 0, {"stats": {}}, totals, "stick")) > 0
    assert found[2] is None


def test_two_items_that_share_a_stat_past_its_cap_are_each_judged_by_the_total_without_that_one():
    prof = profile(naked={**NAKED, "STA": 470}, weights=STAT_WEIGHTS)
    big = make_item("big", {"HEAD"}, stats={"STA": 40})
    small = make_item("small", {"CHEST"}, stats={"STA": 30})
    kit = kit_of(HEAD=big, CHEST=small)  # 540 of a cap of 510: without the big one 500 (short), without the small one 510 (at the cap)
    rows = kitwhy.why_places(prof, kit, None, "stick")
    assert tuple(terms(rows[SLOT_INSTANCES.index("HEAD")])["STA"][1:]) == (float(independent_loss(prof, kit, SLOT_INSTANCES.index("HEAD"), {"stats": {}}, None, "stick")), None)
    assert terms(rows[SLOT_INSTANCES.index("HEAD")])["STA"][1] > 0
    assert tuple(terms(rows[SLOT_INSTANCES.index("CHEST")])["STA"][1:]) == (0.0, "stat-cap")


def test_the_heroic_points_of_a_stat_past_its_cap_are_worth_something_beside_the_plain_stat_that_is_not():
    """The heroic points are added after the cap: the plain stat past it is worth nothing, the heroic points of the same item are."""
    prof = profile(naked={**NAKED, "STA": 520}, weights=STAT_WEIGHTS)
    item = make_item("crown", {"HEAD"}, stats={"STA": 40}, heroic={"STA": 2}, tier=11)
    kit = kit_of(HEAD=item)
    place = kitwhy.why_places(prof, kit, None, "stick")[SLOT_INSTANCES.index("HEAD")]
    assert tuple(terms(place)["STA"]) == ("STA", 0.0, "stat-cap")
    heroic = terms(place)["HEROIC_STA"]
    assert heroic[1] == float(independent_loss(prof, kit, 0, {"heroic": {}}, None, "stick")) > 0 and heroic[2] is None


def test_a_stat_that_no_weight_values_below_its_cap_has_no_reason_and_one_with_reincarnations_has_none_past_it():
    """No reason is guessed: a stat that is worth nothing for want of a weight says nothing, and a stat past the cap of a player who has reincarnated still counts a fifth, so that no cap is the reason."""
    item = make_item("charm", {"HEAD"}, stats={"CHA": 10})
    place = kitwhy.why_places(profile(), kit_of(HEAD=item), None, "stick")[SLOT_INSTANCES.index("HEAD")]  # (charisma has no weight in these weights)
    assert tuple(terms(place)["CHA"]) == ("CHA", 0.0, None)
    far = profile(naked={**NAKED, "CHA": 600}, reincarnations=1)
    place = kitwhy.why_places(far, kit_of(HEAD=item), None, "stick")[SLOT_INSTANCES.index("HEAD")]
    assert tuple(terms(place)["CHA"]) == ("CHA", 0.0, None)


# ---- a stat that the view does not value past its cap, and a term that a whole-number step hides ---------------------------------------------------------


def only_wis_mana_pools():
    """A trio whose only mana class reads wisdom: its intelligence is worth nothing to it."""
    return {**POOLS, "MANA": (PoolSpec("CLR", 900, 4.5, "WIS"),)}


def test_a_stat_that_no_weight_values_is_not_said_to_be_past_a_cap_that_would_matter_to_it():
    """Past the cap the stat adds nothing, but so it does below it: the page says nothing of a cap where the view values the stat at no total (charisma has no weight here)."""
    prof = profile(naked={**NAKED, "CHA": 600})
    item = make_item("charm", {"HEAD"}, stats={"CHA": 10})
    place = kitwhy.why_places(prof, kit_of(HEAD=item), None, "stick")[SLOT_INSTANCES.index("HEAD")]
    assert tuple(terms(place)["CHA"]) == ("CHA", 0.0, None)


def test_the_intelligence_of_a_trio_with_no_intelligence_pool_is_not_said_to_be_past_a_cap_and_its_wisdom_is():
    prof = profile(naked={**NAKED, "INT": 600, "WIS": 600}, weights=STAT_WEIGHTS, pools=only_wis_mana_pools())
    item = make_item("charm", {"HEAD"}, stats={"INT": 10, "WIS": 10})
    place = kitwhy.why_places(prof, kit_of(HEAD=item), None, "stick")[SLOT_INSTANCES.index("HEAD")]
    assert tuple(terms(place)["INT"]) == ("INT", 0.0, None)
    assert tuple(terms(place)["WIS"]) == ("WIS", 0.0, "stat-cap")


def test_a_negative_stat_of_a_kit_under_the_cap_is_not_said_to_be_past_it():
    """The kit has 505 of a cap of 510 with the item's -10, and 515 without it: the total without the item is past the cap and the kit is not."""
    prof = profile(naked={**NAKED, "CHA": 515})
    item = make_item("heavy", {"HEAD"}, stats={"CHA": -10})
    place = kitwhy.why_places(prof, kit_of(HEAD=item), None, "stick")[SLOT_INSTANCES.index("HEAD")]
    assert tuple(terms(place)["CHA"]) == ("CHA", 0.0, None)  # (charisma is worth nothing in these weights: no reason either way)
    valued = profile(naked={**NAKED, "CHA": 515}, weights=STAT_WEIGHTS)
    place = kitwhy.why_places(valued, kit_of(HEAD=item), None, "stick")[SLOT_INSTANCES.index("HEAD")]
    found = terms(place)["CHA"]
    assert found[1] == float(independent_loss(valued, kit_of(HEAD=item), 0, {"stats": {}}, None, "stick")) < 0 and found[2] is None  # (it costs 5: the kit is under the cap)


def test_a_negative_stat_of_a_kit_that_is_past_the_cap_with_it_costs_nothing_and_says_so():
    prof = profile(naked={**NAKED, "AGI": 600}, weights=STAT_WEIGHTS)
    item = make_item("heavy", {"HEAD"}, stats={"AGI": -12})
    kit = kit_of(HEAD=item)
    place = kitwhy.why_places(prof, kit, None, "stick")[SLOT_INSTANCES.index("HEAD")]
    assert tuple(terms(place)["AGI"]) == ("AGI", 0.0, "stat-cap")  # (588 with the item, 600 without: both past the cap)
    assert independent_loss(prof, kit, 0, {"stats": {}}, None, "stick") == 0


def test_a_stat_that_one_weight_alone_values_below_its_cap_is_said_to_be_past_it_when_it_is():
    """Strength is worth something here through the endurance average only: below the cap it moves the value, so past it the cap is the reason."""
    prof = profile(naked={**NAKED, "STR": 500}, weights={"END": 1})
    item = make_item("charm", {"HEAD"}, stats={"STR": 40})
    kit = kit_of(HEAD=item)
    place = kitwhy.why_places(prof, kit, {"STR": 20}, "stick")[SLOT_INSTANCES.index("HEAD")]
    assert tuple(terms(place)["STR"]) == ("STR", 0.0, "stat-cap")


STANCE_NO_AGI = {"swing_factor": 1, "agi_share": 0}  # (a stance that counts no agility in the armor class and the evasion: heroic agility is worth its avoidance alone)


def test_heroic_points_that_a_whole_number_step_hides_say_so_and_are_worth_something_to_the_kit():
    """Heroic agility is worth, besides what the stance drops, the avoidance, floor(3 / 10 of the points): with 9 points in the kit it is 2, and with 7 it is 2 as well, so the item's 2 lose nothing, while the other item's 7 lose."""
    prof = profile(stance=STANCE_NO_AGI)
    small = make_item("small", {"HEAD"}, heroic={"AGI": 2}, tier=11)
    large = make_item("large", {"CHEST"}, heroic={"AGI": 7}, tier=11)
    kit = kit_of(HEAD=small, CHEST=large)
    rows = kitwhy.why_places(prof, kit, None, "stick")
    small_term = terms(rows[SLOT_INSTANCES.index("HEAD")])["HEROIC_AGI"]
    assert independent_loss(prof, kit, 0, {"heroic": {}}, None, "stick") == 0
    assert tuple(small_term) == ("HEROIC_AGI", 0.0, "step")
    large_term = terms(rows[SLOT_INSTANCES.index("CHEST")])["HEROIC_AGI"]
    assert large_term[1] == float(independent_loss(prof, kit, SLOT_INSTANCES.index("CHEST"), {"heroic": {}}, None, "stick")) > 0 and large_term[2] is None  # (the 7 take the kit from 2 to 0)


def test_heroic_points_that_the_view_does_not_value_at_all_have_no_reason():
    """With no armor class weight the avoidance is worth nothing, and the step has nothing to hide."""
    prof = profile(stance=STANCE_NO_AGI, weights={"HP": 1})
    small = make_item("small", {"HEAD"}, heroic={"AGI": 2}, tier=11)
    large = make_item("large", {"CHEST"}, heroic={"AGI": 7}, tier=11)
    place = kitwhy.why_places(prof, kit_of(HEAD=small, CHEST=large), None, "stick")[SLOT_INSTANCES.index("HEAD")]
    assert tuple(terms(place)["HEROIC_AGI"]) == ("HEROIC_AGI", 0.0, None)


def test_a_plain_stat_has_no_step_and_a_stat_that_is_worth_something_is_never_said_to_be_hidden_by_one():
    """A term with a loss above 0 has no reason, and a plain stat is valued exactly (no whole number in its way): a stat with a loss of 0 is either past a cap or not valued."""
    prof = profile(stance=STANCE_NO_AGI)
    item = make_item("charm", {"HEAD"}, stats={"CHA": 3, "HP": 5})
    place = kitwhy.why_places(prof, kit_of(HEAD=item), None, "stick")[SLOT_INSTANCES.index("HEAD")]
    assert tuple(terms(place)["CHA"]) == ("CHA", 0.0, None) and terms(place)["HP"][2] is None
