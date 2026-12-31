"""Tests for the heroic stats in the exact evaluator and the stat window: ``trioforge.model.formulas``.

What the model counts of a heroic point (``formulas`` module docstring): the game client adds an item's heroic STR, STA, AGI, DEX, WIS and INT to the stat before it clamps it, and the cap is raised by them, so the stat
every term reads is ``E = min(total, cap) + heroic`` (never below 0). The model puts ``E`` where the client does:

* **HP**: STA' (a point a point to 255, half a point after, no stop) of ``E_STA`` for the pools, and 10 hit points a point of heroic STA, once.
* **Mana**: the bands of ``E_WIS`` and ``E_INT`` (1 a point to 100, 2.5 to 200, 1.25 after), and 10 mana a point of the heroic stat of the pool for every mana pool of the trio.
* **Endurance**: the average of the four ``E`` through the endurance curve (1 to 100, 2.5 to 201, 1.25 after), and 10 times the mean of the four heroic stats as a whole number (the sum over 4, floored) for every pool.
* **Attack, dexterity, evasion, sheet armor class**: ``E_STR``, ``E_DEX``, ``E_AGI`` (and over 20 in the sheet), and for heroic AGI itself the Evasion's ``heroic AGI / 10`` (with the stance's share) and the avoidance of 0.3.

Every number below is worked out by hand: the curves are written out again here (and not read from the module), and the weights of the profile are chosen so that each term can be told from the others. Items and
profiles are invented.
"""

import dataclasses
import math
from fractions import Fraction

import pytest

import levels
import solver_helpers as H
from trioforge.model import formulas as fm
from trioforge.model.formulas import PoolSpec, evaluate
from trioforge.model.items import SLOT_INSTANCES, at_tier

F = Fraction
TRIO = ("CLR", "WIZ", "ENC")
POOLS = {
    "HP": (PoolSpec("CLR", 100, 1), PoolSpec("WIZ", 80, 2), PoolSpec("ENC", 60, 3)),
    "MANA": (PoolSpec("CLR", 50, 2, "WIS"), PoolSpec("WIZ", 40, 3, "INT")),
    "END": (PoolSpec("CLR", 100, 1), PoolSpec("WIZ", 90, 1), PoolSpec("ENC", 80, 1)),
}


def profile(weights, pools=POOLS, **changes):
    changes.setdefault("softcap", (10**6, 1))  # (a cap no kit reaches: the sheet armor class is then the plain sum)
    return H.make_profile(TRIO, "ERU", weights, pools=pools, **changes)


def worn(item):
    kit = [None] * len(SLOT_INSTANCES)
    kit[SLOT_INSTANCES.index("HEAD")] = item
    return kit


def gain(p, stats=None, heroic=None, *, part=None, **plain):
    """What the heroic stats add to the value of a kit of one item: the item with them minus the same item without (a part's difference when ``part`` names one)."""
    without = evaluate(p, worn(H.make_item("a", {"HEAD"}, stats=stats, **plain)))
    with_it = evaluate(p, worn(H.make_item("a", {"HEAD"}, stats=stats, heroic=heroic, **plain)))
    return with_it.F - without.F if part is None else with_it.parts[part] - without.parts[part]


# ---- the curves of the client, written out again --------------------------------------------------------------------------------------


def sta_prime(e):
    """The stamina the hit-point pools read: a point a point to 255, half a point after (formulas.md Q3), with no stop."""
    return F(e) if e <= 255 else 255 + F(e - 255, 2)


def band(e):
    """The conversion of WIS or INT for the mana pools: 1 a point to 100, 2.5 to 200, 1.25 after (formulas.md Q3)."""
    return F(max(e, 0)) if e <= 100 else 100 + F(5, 2) * (min(e, 200) - 100) + (F(5, 4) * (e - 200) if e > 200 else 0)


def end_curve(a):
    """The conversion of the average of the four stats for the endurance pools: 1 to 100, 2.5 to 201, 1.25 after."""
    a = F(a)
    return max(a, F(0)) if a <= 100 else 100 + F(5, 2) * (min(a, 201) - 100) + (F(5, 4) * (a - 201) if a > 201 else 0)


def cap_with(b, h, cap=510):
    """What the stat counts as: the total up to the cap and the heroic points on top (the cap is raised by them)."""
    return min(b, cap) + h


def top2(values):
    return sum(sorted(values)[-2:])


def hp_pools(e):
    sp = sta_prime(e)
    return top2([5 + 100 + sp, 5 + 80 + 2 * sp, 5 + 60 + 3 * sp])


def total_of(p, stat, target):
    """The points an item must give for the stat to total ``target`` (the profile's own naked stat is the rest)."""
    return target - p.naked[stat]


# ---- the hit points ---------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("target", [150, 250, 255, 300, 510, 600])
@pytest.mark.parametrize("points", [6, 40])
def test_heroic_stamina_counts_in_the_stamina_the_pools_read_and_as_ten_hit_points_a_point_once(target, points):
    p = profile({"HP": 2})
    item = total_of(p, "STA", target)
    expected = 2 * (hp_pools(cap_with(target, points)) - hp_pools(cap_with(target, 0)) + 10 * points)
    assert gain(p, stats={"STA": item}, heroic={"STA": points}) == expected


def test_a_heroic_point_of_stamina_is_worth_more_below_255_than_above_it_and_counts_past_the_cap_at_the_half_rate():
    p = profile({"HP": 1})
    below = gain(p, stats={"STA": total_of(p, "STA", 100)}, heroic={"STA": 10})
    above = gain(p, stats={"STA": total_of(p, "STA", 400)}, heroic={"STA": 10})
    past = gain(p, stats={"STA": total_of(p, "STA", 700)}, heroic={"STA": 10})
    assert below == 100 + 10 * 5  # (the two best pools, WIZ and ENC, read 2 + 3 hit points a point of the stamina the pools read: a point a point below 255)
    assert above == 100 + 10 * 5 / 2 and past == above  # (and half a point above it, and again past the cap: the heroic points are outside of the cap)


def test_the_stamina_the_pools_read_is_the_same_value_the_client_reads_for_a_reincarnated_player():
    p = profile({"HP": 2}, reincarnations=3)  # (the cap is 540 and a fifth of what is past it counts: 600 counts as 552)
    expected = 2 * (hp_pools(552 + 6) - hp_pools(552) + 60)
    assert gain(p, stats={"STA": total_of(p, "STA", 600)}, heroic={"STA": 6}) == expected


def test_the_attribute_totals_of_the_breakdown_are_the_totals_and_the_hit_points_say_what_the_heroic_points_made():
    p = profile({"HP": 2})
    item = H.make_item("a", {"HEAD"}, stats={"STA": total_of(p, "STA", 100)}, heroic={"STA": 6})
    plain = H.make_item("a", {"HEAD"}, stats={"STA": total_of(p, "STA", 100)})
    with_it, without = evaluate(p, worn(item)), evaluate(p, worn(plain))
    assert with_it.totals["attributes"] == without.totals["attributes"]  # (the totals of the stats are the stat's own: the heroic points are told apart)
    assert with_it.totals["pools"]["HP"] - without.totals["pools"]["HP"] == hp_pools(106) - hp_pools(100) + 60


# ---- the mana ------------------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("target", [50, 95, 100, 150, 200, 300, 510, 600])
@pytest.mark.parametrize("points", [5, 20])
def test_heroic_wisdom_and_intelligence_go_through_the_bands_and_are_ten_mana_a_point_for_the_pool_that_reads_them(target, points):
    p = profile({"MANA": 3})
    for stat, factor in (("WIS", 2), ("INT", 3)):  # (a Cleric on WIS with a factor of 2 and a Wizard on INT with a factor of 3)
        item = total_of(p, stat, target)
        expected = 3 * (factor * (band(cap_with(target, points)) - band(cap_with(target, 0))) + 10 * points)
        assert gain(p, stats={stat: item}, heroic={stat: points}) == expected, stat


def test_a_trio_with_no_mana_class_has_no_mana_whatever_its_heroic_wisdom_is():
    assert gain(profile({"MANA": 3}, pools={**POOLS, "MANA": ()}), heroic={"WIS": 4, "INT": 2}) == 0


def test_every_mana_pool_of_the_trio_gets_the_ten_points_and_the_two_best_pools_may_change_with_the_heroic_points():
    pools = {**POOLS, "MANA": (PoolSpec("CLR", 0, 4, "WIS"), PoolSpec("WIZ", 300, 1, "INT"), PoolSpec("ENC", 200, 1, "INT"))}
    p = profile({"MANA": 1}, pools=pools)

    def mana(wis_total, int_total, h_wis):
        e_wis, e_int = cap_with(wis_total, h_wis), int_total
        values = [4 * band(e_wis), 300 + band(e_int), 200 + band(e_int)]
        return top2(values) + 10 * h_wis  # (the heroic WIS is read by the Cleric's pool only)

    int_total = p.naked["INT"]
    # the smallest WIS total at which the Cleric's pool passes the Enchanter's and the best two change, found by hand
    crossing = next(w for w in range(p.naked["WIS"], 510) if 4 * band(w) > 200 + band(int_total))
    below = crossing - 1
    heroic_wis = 3
    flipped = 4 * band(cap_with(below, heroic_wis)) > 200 + band(int_total) >= 4 * band(below)
    assert flipped  # (the case is one: without the heroic points the pool of the Cleric is not among the best two, with them it is)
    expected = mana(below, int_total, heroic_wis) - mana(below, int_total, 0)
    assert gain(p, stats={"WIS": total_of(p, "WIS", below)}, heroic={"WIS": heroic_wis}) == expected
    three_ways = gain(p, heroic={"WIS": 2, "INT": 5}) - gain(p, heroic={"INT": 5}) - gain(p, heroic={"WIS": 2})
    assert isinstance(three_ways, Fraction)  # (every pool of the trio reads its own heroic stat: the three pools together are valued, never a pair only)


# ---- the endurance ------------------------------------------------------------------------------------------------------------------------


def end_gain(average, heroic):
    """The endurance the heroic points add when each of the four stats totals ``average``: the two best pools (bases 100 and 90, a point of the curve each) through the curve of the average of the four (each counted to 510 and the heroic
    points on top), and 10 times the whole mean of the four heroic stats for each of the three pools."""
    before = min(average, 510)
    after = F(4 * min(average, 510) + sum(heroic.get(k, 0) for k in ("STR", "STA", "DEX", "AGI")), 4)
    return 2 * (end_curve(after) - end_curve(before)) + 3 * 10 * (sum(heroic.get(k, 0) for k in ("STR", "STA", "DEX", "AGI")) // 4)


@pytest.mark.parametrize("average", [80, 99, 100, 101, 150, 200, 201, 202, 250, 600])
@pytest.mark.parametrize("heroic", [{"STA": 6, "STR": 3, "DEX": 2, "AGI": 1}, {"STR": 3}, {"STA": 40}, {"STR": 7, "AGI": 8, "DEX": 5, "WIS": 9}])
def test_heroic_points_go_through_the_endurance_curve_in_the_average_of_the_four_and_the_whole_mean_is_ten_a_point_for_each_pool(average, heroic):
    p = profile({"END": 1})
    stats = {k: total_of(p, k, average) for k in ("STR", "STA", "DEX", "AGI")}  # (each of the four totals the average)
    assert gain(p, stats=stats, heroic=heroic) == end_gain(average, heroic)  # (wisdom is no stat of the four: it moves nothing here)


@pytest.mark.parametrize(("total", "mean"), [(-8, -2), (-7, -1), (-4, -1), (-3, 0), (-1, 0), (0, 0), (3, 0), (4, 1), (7, 1), (8, 2)])
def test_the_mean_of_the_four_heroic_stats_is_divided_in_whole_numbers_toward_zero_so_a_sum_of_minus_three_is_nothing(total, mean):
    """The client's ``int / 4`` truncates toward zero (a negative sum of -1 to -3 is 0, not -1) and 57 real items at +11 carry a negative heroic point: the evaluator, the window and the solver all say the same."""
    p = profile({"END": 1})
    base = sum(p.naked[k] for k in ("STR", "STA", "DEX", "AGI"))
    stats = {"STR": total_of(p, "STR", 300)}  # (the average sits well inside the curve: the points move it by a quarter each)
    got = gain(p, stats=stats, heroic={"STR": total})
    moved = 2 * (end_curve(F(base - p.naked["STR"] + 300 + total, 4)) - end_curve(F(base - p.naked["STR"] + 300, 4)))
    assert got == moved + 3 * 10 * mean
    # the window: the same stat as the points make it (STR 120 and the points) read with no heroic point, against the points: what is left is the flat endurance, the same whole number
    attrs = dict.fromkeys(("STR", "STA", "AGI", "DEX", "WIS", "INT"), 120)
    assert _window({"STR": total}, attrs=attrs)["END"] - _window({}, attrs={**attrs, "STR": 120 + total})["END"] == 3 * 10 * mean


def test_the_mean_of_the_four_heroic_stats_is_a_whole_number_so_a_sum_of_three_is_worth_no_flat_endurance():
    p = profile({"END": 1})
    three = gain(p, heroic={"STR": 3})
    four = gain(p, heroic={"STR": 4})
    assert three == 2 * (end_curve(F(sum(p.naked[k] for k in ("STR", "STA", "DEX", "AGI")) + 3, 4)) - end_curve(F(sum(p.naked[k] for k in ("STR", "STA", "DEX", "AGI")), 4)))
    assert four - three == 30 + 2 * (end_curve(F(sum(p.naked[k] for k in ("STR", "STA", "DEX", "AGI")) + 4, 4)) - end_curve(F(sum(p.naked[k] for k in ("STR", "STA", "DEX", "AGI")) + 3, 4)))
    two = {**POOLS, "END": POOLS["END"][:2]}
    assert gain(profile({"END": 1}, pools=two), heroic={"STR": 8}) - gain(profile({"END": 1}, pools=two), heroic={"STR": 7}) == 2 * 10 + 2 * (
        end_curve(F(sum(p.naked[k] for k in ("STR", "STA", "DEX", "AGI")) + 8, 4)) - end_curve(F(sum(p.naked[k] for k in ("STR", "STA", "DEX", "AGI")) + 7, 4))
    )  # (two pools: 10 for each, so the step of the whole mean from 1 to 2 is 20)


# ---- the stats that are counted as stats ----------------------------------------------------------------------------------------------


def test_heroic_strength_is_counted_for_the_attack_after_the_cap_and_never_below_zero():
    p = profile({"ATK": 2})
    assert gain(p, stats={"STR": total_of(p, "STR", 300)}, heroic={"STR": 6}) == 2 * F("0.666667") * 6
    assert gain(p, stats={"STR": total_of(p, "STR", 600)}, heroic={"STR": 6}) == 2 * F("0.666667") * 6  # (the cap is raised by the heroic points: all six count)
    assert gain(p, stats={"STR": total_of(p, "STR", -10)}, heroic={"STR": 4}) == 0  # (-10 and 4 heroic points: the stat is -6 and counts for nothing, not for 4)
    assert gain(p, stats={"STR": total_of(p, "STR", -10)}, heroic={"STR": 14}) == 2 * F("0.666667") * 4  # (-10 and 14: it is 4)


def test_heroic_dexterity_is_counted_for_the_dexterity_after_the_cap_and_never_below_zero():
    p = profile({"DEX": 2})
    for target in (100, 250, 255, 300, 510, 600):
        assert gain(p, stats={"DEX": total_of(p, "DEX", target)}, heroic={"DEX": 7}) == 14, target
    assert gain(p, stats={"DEX": total_of(p, "DEX", -10)}, heroic={"DEX": 7}) == 0 and gain(p, stats={"DEX": total_of(p, "DEX", -10)}, heroic={"DEX": 17}) == 2 * 7


def test_heroic_agility_is_agility_for_the_evasion_and_the_sheet_and_adds_the_terms_of_its_own():
    p = profile({"AC": 3})
    # evasion: E_AGI at 0.2222 a point, the term of the sum (a tenth, which the stance drops) and the avoidance (a whole number: 3 of every 10 heroic points, which it leaves)
    assert gain(p, heroic={"AGI": 10}, part="EVASION") == 3 * (F("0.2222") * 10 + 10 * F(1, 10) + 3)
    assert gain(p, heroic={"AGI": 5}, part="AC") == F(3) / F(4, 3) * F(5, 20)  # (the sheet counts E_AGI over 20, valued at the weight over the item multiplier)
    assert gain(p, stats={"AGI": total_of(p, "AGI", 600)}, heroic={"AGI": 10}, part="EVASION") == 3 * (F("0.2222") * 10 + 10 * F(1, 10) + 3)  # (past the cap)
    stanced = profile({"AC": 3}, stance={"swing_factor": 1, "agi_share": 0})
    assert gain(stanced, heroic={"AGI": 10}, part="EVASION") == 3 * 3 and gain(stanced, heroic={"AGI": 10}, part="AC") == 0  # (the avoidance stays)
    half = profile({"AC": 3}, stance={"swing_factor": 1, "agi_share": F(1, 2)})
    assert gain(half, heroic={"AGI": 10}, part="EVASION") == 3 * (F("0.2222") * 10 / 2 + 10 * F(1, 20) + 3)
    assert gain(p, stats={"AGI": total_of(p, "AGI", -10)}, heroic={"AGI": 14}, part="EVASION") == 3 * (F("0.2222") * 4 + 14 * F(1, 10) + 4)  # (the stat is -10 and 14: it counts as 4, and the 14 heroic points are 4 of avoidance)


@pytest.mark.parametrize(("points", "avoidance"), [(1, 0), (3, 0), (4, 1), (9, 2), (10, 3), (11, 3), (14, 4), (100, 30), (1000, 300), (1500, 300)])
def test_the_avoidance_of_heroic_agility_is_a_whole_number_of_three_in_ten_up_to_a_thousand_points(points, avoidance):
    assert fm.heroic_avoidance(points) == avoidance
    stanced = profile({"AC": 2}, stance={"swing_factor": 1, "agi_share": 0})
    assert gain(stanced, heroic={"AGI": points}, part="EVASION") == 2 * avoidance


@pytest.mark.parametrize("points", [-1, -4, -10, -40])
def test_the_avoidance_of_a_negative_heroic_agility_is_none_and_the_other_terms_of_it_are_negative(points):
    assert fm.heroic_avoidance(points) == 0
    p = profile({"AC": 3})
    total = total_of(p, "AGI", 600)  # (past the cap: E is 510 and the points)
    assert gain(p, stats={"AGI": total}, heroic={"AGI": points}, part="EVASION") == 3 * (F("0.2222") * points + points * F(1, 10))  # (no avoidance: the client's line reads no heroic point below 0)
    stanced = profile({"AC": 3}, stance={"swing_factor": 1, "agi_share": 0})
    assert gain(stanced, heroic={"AGI": points}, part="EVASION") == 0


def test_a_binding_softcap_takes_the_heroic_agility_at_the_rate_past_it():
    below = profile({"AC": 3})
    past = profile({"AC": 3}, softcap=(100, F(1, 5)))  # (the sheet is 4/3 of 200 and more: past the softcap of 100, where a point of X is worth a fifth)
    big_ac = {"AC": 200}
    assert gain(below, stats=big_ac, heroic={"AGI": 5}, part="AC") == F(9, 4) * F(5, 20)
    assert gain(past, stats=big_ac, heroic={"AGI": 5}, part="AC") == F(9, 4) * F(1, 5) * F(5, 20)  # (a fifth of it)


def test_what_no_weight_scores_is_worth_nothing_and_charisma_has_no_heroic_form():
    for weights in ({"HASTE": 1}, {"CHA": 1}, {"HPREG": 1, "SV": 1}):
        assert gain(profile(weights), heroic={"STR": 5, "STA": 5, "AGI": 5, "DEX": 5, "WIS": 5, "INT": 5}) == 0
    with pytest.raises(ValueError, match="heroic"):
        evaluate(profile({"HP": 1}), worn(H.make_item("a", {"HEAD"}, heroic={"CHA": 3})))


def test_the_heroic_stats_of_the_worn_items_add_and_the_totals_say_what_they_are():
    first = H.make_item("a", {"HEAD", "NECK"}, heroic={"STA": 6, "STR": 2})
    second = H.make_item("b", {"HEAD", "NECK"}, heroic={"STA": 1, "WIS": 3})
    kit = [None] * len(SLOT_INSTANCES)
    kit[SLOT_INSTANCES.index("HEAD")], kit[SLOT_INSTANCES.index("NECK")] = first, second
    bd = evaluate(profile({"HP": 1}), kit)
    assert bd.totals["heroic"] == {"STA": 7, "STR": 2, "WIS": 3}
    assert bd.F == sum(bd.parts.values())


def test_points_that_cancel_and_a_zero_entry_are_no_heroic_stat_and_a_negative_point_counts_as_one():
    plain = H.make_item("a", {"HEAD", "NECK"}, stats={"STA": 40})
    zero = dataclasses.replace(plain, heroic={"STA": 0})
    assert "heroic" not in evaluate(profile({"HP": 1}), worn(zero)).totals
    assert evaluate(profile({"HP": 1}), worn(zero), legacy=fm.LegacyTerms()).F == evaluate(profile({"HP": 1}), worn(plain), legacy=fm.LegacyTerms()).F  # (a zero is no heroic stat: the legacy terms take it)
    up, down = dataclasses.replace(plain, heroic={"STA": 5}), dataclasses.replace(plain, key="b", heroic={"STA": -5})
    kit = [None] * len(SLOT_INSTANCES)
    kit[SLOT_INSTANCES.index("HEAD")], kit[SLOT_INSTANCES.index("NECK")] = up, down
    stripped = [None if item is None else dataclasses.replace(item, heroic={}) for item in kit]
    cancelled = evaluate(profile({"HP": 1}), kit)
    assert "heroic" not in cancelled.totals and cancelled.F == evaluate(profile({"HP": 1}), stripped).F  # (+5 and -5 are no heroic point)
    assert evaluate(profile({"HP": 1}), worn(dataclasses.replace(plain, heroic={"STA": -5}))).F < evaluate(profile({"HP": 1}), worn(plain)).F  # (a negative point takes hit points off)


def test_a_kit_with_no_heroic_stat_has_the_totals_and_the_value_it_always_had():
    p = profile({"HP": 1, "MANA": 1, "END": 1, "AC": 1, "ATK": 1, "DEX": 1})
    bd = evaluate(p, worn(H.make_item("a", {"HEAD"}, stats={"STA": 40, "WIS": 30})))
    assert "heroic" not in bd.totals
    assert set(bd.totals) == {"attributes", "pools", "counted", "end_average", "sheet", "haste", "regen", "resists", "weight10", "atk"}


def test_the_legacy_objective_has_no_heroic_stats_and_says_so():
    with pytest.raises(ValueError, match="heroic"):
        evaluate(profile({"HP": 1}), worn(H.make_item("a", {"HEAD"}, heroic={"STA": 3})), legacy=fm.LegacyTerms())


def test_the_legacy_objective_refuses_an_item_with_a_heroic_stat_before_the_points_of_two_items_can_cancel():
    up, down = H.make_item("a", {"HEAD", "NECK"}, heroic={"STA": 5}), H.make_item("b", {"HEAD", "NECK"}, heroic={"STA": -5})
    kit = [None] * len(SLOT_INSTANCES)
    kit[SLOT_INSTANCES.index("HEAD")], kit[SLOT_INSTANCES.index("NECK")] = up, down
    with pytest.raises(ValueError, match="item a: the legacy terms have no heroic stats"):  # (the builder and the pruning refuse each item that has one, and so does the evaluator)
        evaluate(profile({"HP": 1}), kit, legacy=fm.LegacyTerms())


# ---- what the game counts a stat as, and the window it prints --------------------------------------------------------------------------


def test_the_game_counts_a_stat_up_to_the_cap_and_the_heroic_points_past_it():
    assert fm.effective_stat(300, 0, heroic=4) == 304
    assert fm.effective_stat(600, 0, heroic=4) == 514  # (the cap is 510 + heroic, and the total includes heroic)
    assert fm.effective_stat(560, 1, heroic=4) == 528 + 4  # (a reincarnation: the fifth of what is past the cap, and the heroic points on top)
    assert fm.effective_stat(560, 1) == 528 and fm.effective_stat(600, 0) == 510


def test_the_public_totals_take_the_heroic_points_through_the_same_curves():
    hp = lambda sta, **kw: fm.hp_total(TRIO, 50, sta, 0, 0, H.TABLES, **kw)  # noqa: E731
    assert hp(400, heroic_sta=10) == hp(410) + 100  # (the stamina the pools read is 410, and 10 hit points a point besides)
    mana = lambda wis, **kw: fm.mana_total(TRIO, 50, wis, 150, 0, 0, H.TABLES, **kw)  # noqa: E731
    assert mana(150, heroic={"WIS": 10}) == mana(160) + 10 * 10  # (the Cleric's pool is the only one on WIS)
    end = lambda strength, **kw: fm.end_total(TRIO, 50, strength, 150, 150, 150, 0, 0, H.TABLES, **kw)  # noqa: E731
    assert end(150, heroic={"STR": 8}) == end(158) + 3 * 10 * (8 // 4)  # (the average takes the point, and the whole mean is 2, for each of the three classes)
    stats = dict.fromkeys(("STR", "STA", "AGI", "DEX", "WIS", "INT"), 250)
    assert fm.counted_pools(TRIO, 50, stats, H.TABLES, heroic={"STA": 5})["HP"] == fm.counted_pools(TRIO, 50, {**stats, "STA": 255}, H.TABLES)["HP"]  # (STA of 250 and 5 heroic reads as 255)


def _window(heroic=None, trio=TRIO, attrs=None, **kwargs):
    attrs = attrs or dict.fromkeys(("STR", "STA", "AGI", "DEX", "WIS", "INT"), 120)
    return fm.stat_window(trio, 50, attrs, {"HP": 30, "MANA": 20, "END": 10}, {"HP": 5}, H.TABLES, heroic=heroic, **kwargs)


def test_the_stat_window_reads_the_stats_with_their_heroic_points_and_adds_the_flat_ten_a_point():
    rows = H.TABLES.basedata
    heroic = {"STA": 6, "WIS": 3, "INT": 2, "STR": 4, "AGI": 1, "DEX": 3}
    window = _window(heroic)
    # hit points: STA' of 126 is 126, each pool is floor(factor x 126), the two best by their whole value, then the flat points: item 30, buff 5 and 10 a point of heroic STA
    parts = sorted(((5 + math.floor(rows[(c, 50)]["hp"]) + math.floor(rows[(c, 50)]["hp_fac"] * 126), 5 + rows[(c, 50)]["hp"] + math.floor(rows[(c, 50)]["hp_fac"] * 126)) for c in TRIO), key=lambda t: -t[0])
    assert window["HP"] == math.floor(parts[0][1] + parts[1][1] + 30 + 5 + 60)
    # endurance: the whole mean of the heroic four is (4 + 6 + 1 + 3) // 4 = 3, ten a point for each of the three classes
    average = F(124 + 126 + 121 + 123, 4)
    ends = sorted(((math.floor(rows[(c, 50)]["end"]) + math.floor(rows[(c, 50)]["end_fac"] * math.floor(end_curve(average))), rows[(c, 50)]["end"] + math.floor(rows[(c, 50)]["end_fac"] * math.floor(end_curve(average)))) for c in TRIO), key=lambda t: -t[0])
    assert window["END"] == math.floor(ends[0][1] + ends[1][1] + 10 + 3 * 10 * 3)


@pytest.mark.parametrize("reincarnations", [0, 2])
def test_the_window_counts_the_heroic_points_past_the_cap_and_with_a_reincarnation(reincarnations):
    heroic = {"STA": 6, "WIS": 3}
    high = dict.fromkeys(("STR", "STA", "AGI", "DEX", "WIS", "INT"), 700)
    plain = _window(attrs=high, reincarnations=reincarnations)
    with_it = _window(heroic, attrs=high, reincarnations=reincarnations)
    assert with_it["HP"] > plain["HP"] + 60 and with_it["MANA"] > plain["MANA"] + 30  # (the flat points and the stat the pools read)
    assert with_it["END"] - plain["END"] >= 3 * 10 * ((6 + 0) // 4)


def test_a_trio_with_no_mana_class_prints_no_mana_whatever_its_heroic_wisdom_is():
    trio = ("WAR", "MNK", "ROG")
    plain, with_it = _window(trio=trio), _window({"WIS": 9, "INT": 9}, trio=trio)
    assert plain["MANA"] == with_it["MANA"] == 0


def test_an_empty_or_missing_heroic_table_leaves_the_window_as_it_was():
    plain = _window()
    assert _window({}) == plain and _window({"STA": 0, "WIS": 0}) == plain


# ---- one kit of +11 items, the client's numbers by hand ----------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def live55(tmp_path_factory):
    return levels.tables_at_55(tmp_path_factory.mktemp("root55"))


def test_a_kit_of_plus_11_items_prints_the_numbers_the_client_works_out_by_hand_for_the_hit_points_the_mana_and_the_endurance(live55):
    """A kit of four invented items at +11 (the numbers of the tier rule: 60 gives 126, 30 gives 63; the heroic stats are the untiered stat over 5) for an Ogre of PAL, MNK and BER at level 55, worked out by hand.

    The totals: STR 160 + 63 + 105 + 42 = 370 (heroic 6 + 10 + 4 = 20), STA 142 + 126 + 189 + 147 + 84 = 688 (heroic 12 + 18 + 14 + 8 = 52), AGI 80 + 42 + 84 = 206 (heroic 4 + 8 = 12), DEX 90 + 52 + 42 = 184 (heroic 5 + 4 = 9),
    WIS 72 + 31 + 63 = 166 (heroic 3 + 6 = 9), INT 60 + 21 = 81 (heroic 2). The game counts min(total, 510) + heroic: STR 390, STA 562, AGI 218, DEX 193, WIS 175, INT 83.

    Hit points: STA' = 255 + (562 - 255) // 2 = 408; the pools: Paladin floor(5.6 x 408) = 2284, Monk and Berserker floor(4.958 x 408) = 2022; with the 5 and the base each: 5 + 1680 + 2284 = 3969,
    5 + 1488 + 2022 = 3515 (twice): the two best 3969 + 3515 = 7484, and the flat points: the ring's 230 hit points (100 gives 210 and its fifth, 20, is added at +11) and 10 x 52 = 520 of heroic stamina: 8234 (7960 if the heroic points were
    not in the stamina the pools read: 382 gives 2139 and 1893).

    Mana: WIS 175 reads 100 + 2.5 x 75 = 287.5, whole 287; the Paladin's pool is the only one: 1050 + floor(5.25 x 287) = 1050 + 1506 = 2556, and 184 from the ring (80 gives 168 and its fifth, 16) and 10 x 9 = 90 of heroic wisdom: 2830.

    Endurance: the average of 390, 562, 193 and 218 is 1363 / 4 = 340.75, the curve reads 100 + 2.5 x 101 + 1.25 x 139.75 = 527.1875, whole 527; the pools: Paladin 717 + floor(3.575 x 527) = 717 + 1884 = 2601, Monk 1050 + floor(5.25 x 527) =
    1050 + 2766 = 3816, Berserker 1095 + floor(4.675 x 527) = 1095 + 2463 = 3558: the two best 3816 + 3558 = 7374, the ring's 138 (60 gives 126 and its fifth, 12) and 10 x 3 classes x ((20 + 52 + 9 + 12) // 4 = 23) = 690: 8202."""
    def record(key, slot, **stats):
        return {"key": key, "name": key, "slots": [slot], "classes": ["ALL"], "races": ["ALL"], "deity": None, "flags": [], "stats": stats, "sv": {}, "weight": 0.1, "item_type": None, "weapon": None}

    from trioforge import rules as rules_module

    live = rules_module.load()
    records = [
        record("helm", "HEAD", STA=60, STR=30, AGI=20, WIS=15), record("chest", "CHEST", STA=90, STR=50, DEX=25),
        record("legs", "LEGS", STA=70, AGI=40, DEX=20, INT=10), record("ring", "FINGER", STA=40, STR=20, WIS=30, HP=100, END=60, MANA=80),
    ]
    vecs = [at_tier(item, 11, live) for item in records]
    assert [v.heroic for v in vecs] == [{"STR": 6, "STA": 12, "AGI": 4, "WIS": 3}, {"STR": 10, "STA": 18, "DEX": 5}, {"STA": 14, "AGI": 8, "DEX": 4, "INT": 2}, {"STR": 4, "STA": 8, "WIS": 6}]
    kit = [None] * len(SLOT_INSTANCES)
    for vec in vecs:
        kit[SLOT_INSTANCES.index(next(iter(vec.slots)))] = vec
    trio = ("PAL", "MNK", "BER")
    with H.world(live55, (55, 55)):
        p = H.make_profile(trio, "OGR", {"HP": 1, "MANA": 1, "END": 1}, level=55)
    breakdown = evaluate(p, kit)
    totals = breakdown.totals
    assert totals["heroic"] == {"STR": 20, "STA": 52, "AGI": 12, "DEX": 9, "WIS": 9, "INT": 2}
    assert {k: totals["attributes"][k] for k in ("STR", "STA", "AGI", "DEX", "WIS", "INT")} == {"STR": 370, "STA": 688, "AGI": 206, "DEX": 184, "WIS": 166, "INT": 81}
    from trioforge.precompute import grid, shards  # (here and not at the top: the module pulls in the solver, which the formulas tests do not need)

    window = dict(zip(shards.TOTALS_KEYS, grid.totals_vector(trio, 55, live55, None, kit, {}, breakdown), strict=True))
    assert (window["hp"], window["mana"], window["end"]) == (8234, 2830, 8202)
    # the window counts the stat's heroic points the way the objective does: the exact value of each pool is within the floors of the window's whole numbers
    assert abs(float(totals["pools"]["HP"]) - 8234) < 8 and abs(float(totals["pools"]["MANA"]) - 2830) < 5 and abs(float(totals["pools"]["END"]) - 8202) < 12  # (the evaluator has no whole numbers: STA' is 408.5 where the window reads 408)
    # the same kit read with no heroic point at all: STA' of 510 is 382 (Paladin floor(5.6 x 382) = 2139, Monk floor(4.958 x 382) = 1893): 5 + 1680 + 2139 + 5 + 1488 + 1893 + 230 = 7440; WIS 166 reads 100 + 2.5 x 66 = 265, the
    # pool 1050 + floor(5.25 x 265) = 1050 + 1391, and 184: 2625; the average of 370, 510, 184 and 206 is 317.5, which reads 498.125, whole 498: Monk 1050 + 2614 = 3664, Berserker 1095 + 2328 = 3423, and 138: 7225
    none = fm.stat_window(trio, 55, totals["attributes"], {"HP": 230, "MANA": 184, "END": 138}, {}, live55)
    assert (none["HP"], none["MANA"], none["END"]) == (7440, 2625, 7225)
    # the flat points alone (10 a point: 520 of hit points) on the stamina of 510 would print 7960: the 274 more of the client are the heroic stamina going through the stamina the pools read
    flat_only = fm.stat_window(trio, 55, totals["attributes"], {"HP": 230 + 520, "MANA": 184, "END": 138}, {}, live55)
    assert flat_only["HP"] == 7960 and window["hp"] - flat_only["HP"] == 274
