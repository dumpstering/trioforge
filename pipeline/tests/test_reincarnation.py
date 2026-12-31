"""The stat cap of a player who has reincarnated, in the exact model (``trioforge.model.reincarnation`` and ``trioforge.model.formulas``).

The rule (the game's own calculation): the cap of an attribute is ``min(510 + 10 n, 1000)`` for ``n`` reincarnations of a full trio at level 50.
With no reincarnation the cap is hard (510, and nothing past it counts), exactly as the model has always had it. From the first one it is soft:
a total past the cap counts ``cap + floor((total - cap) / 5)``. Nothing else changes (resist caps, the haste cap, the armor class softcap, the level).

The evaluator (``formulas.evaluate``) has no integer floors, as the module says: it counts a fifth of what is past the cap, and the whole-number
floor is that of the game window (``formulas.stat_window``) and of ``formulas.effective_stat``, which the page says the stat in. The builder is held to
the evaluator below, and to an exhaustive search of every kit of a small invented pool. Every name here is invented.
"""

import dataclasses
import itertools
import json
import math
import types
from fractions import Fraction

import pytest

from solver_helpers import TABLES, kit_from_groups, make_item
from trioforge.model import formulas as fm
from trioforge.model import reincarnation as reinc
from trioforge.model.formulas import EvalProfile, PoolSpec, evaluate, stat_window
from trioforge.solver._highs import solve_milp
from trioforge.solver.model import BuildOptions, build_milp

F = Fraction
ATTRS = ("STR", "STA", "AGI", "DEX", "WIS", "INT", "CHA")
POOLS = {
    "HP": (PoolSpec("WAR", 1500, 5.0), PoolSpec("CLR", 1320, 4.4), PoolSpec("ENC", 1200, 4.0)),
    "MANA": (PoolSpec("CLR", 900, 4.5, "WIS"), PoolSpec("ENC", 900, 4.5, "INT")),
    "END": (PoolSpec("WAR", 900, 4.5), PoolSpec("CLR", 456, 3.25), PoolSpec("ENC", 260, 1.25)),
}
EVERY_TERM = {"HP": 1, "MANA": 1, "END": 1, "AC": 1, "ATK": 1, "DEX": 1, "CHA": 1}


def profile(naked=100, **changes):
    values = dict(level=50, naked=naked if isinstance(naked, dict) else {name: naked for name in ATTRS}, weights=EVERY_TERM, pools=POOLS, softcap=(300, F(1, 3)), defense_cap=200)
    values.update(changes)
    return EvalProfile(**values)


def kit(*items):
    """A kit with each item in a place of its own (the evaluator does not judge legality)."""
    places = [None] * len(fm.SLOT_INSTANCES)
    for at, item in enumerate(items):
        places[at] = item
    return places


def vec(key, **stats):
    return make_item(key, {"HEAD"}, stats=stats)


# ---- the rule --------------------------------------------------------------------------------------------------------------


def test_the_cap_of_n_reincarnations_is_510_plus_10_each_and_never_above_1000():
    assert [reinc.stat_cap(n, fm.STAT_CAP) for n in (0, 1, 2, 16, 48, 49, 50, 1000)] == [510, 520, 530, 670, 990, 1000, 1000, 1000]
    assert fm.stat_cap_at(0) == 510 and fm.stat_cap_at(1) == 520 and fm.stat_cap_at(16) == 670
    assert all(fm.stat_cap_at(n) <= 1000 for n in range(0, 400))


def test_a_reincarnation_done_at_level_55_gives_11_points_and_one_done_at_50_gives_10_a_developer_statement():
    """The cap rises by a fifth of the levels reincarnated away (three classes: level x 3 / 15): 10 points at level 50, 11 at level 55. The second count is the ones done at 55 (the first is the ones done at 50): the cap
    is min(510 + 10 a + 11 b, 1000), the share past it a fifth from the first of either, and a plain count is a count of reincarnations done at 50."""
    assert [fm.stat_cap_at(reinc.count_of(a, b)) for a, b in ((0, 0), (1, 0), (0, 1), (2, 1), (1, 2), (0, 3), (49, 49), (40, 40))] == [510, 520, 521, 541, 542, 543, 1000, 1000]
    assert fm.stat_cap_at(reinc.count_of(3, 0)) == fm.stat_cap_at(3) == 540 and int(reinc.count_of(2, 1)) == 3 and reinc.count_of(2, 1).at_55 == 1
    assert fm.past_cap_share_at(reinc.count_of(0, 1)) == F(1, 5) and fm.past_cap_share_at(reinc.count_of(0, 0)) == 0
    with pytest.raises(ValueError):
        reinc.Count(1, 2)  # (more done at 55 than there are)
    # a total of 530 counts as it does for a cap of 521: the cap and a fifth of the 9 past it
    assert fm.effective_stat(530, reinc.count_of(0, 1)) == 521 + 1 and fm.effective_stat(530, reinc.count_of(1, 0)) == 520 + 2


def test_the_profile_takes_the_second_count_and_with_both_counts_0_it_is_the_profile_it_was_in_text_and_hash():
    plain = profile()
    assert profile(reincarnations_55=0) == plain
    cap_521 = profile(reincarnations_55=1)
    assert fm.stat_cap_at(cap_521.reincarnation_count) == 521 and cap_521.reincarnations_55 == 1 and cap_521.reincarnations == 0 and int(cap_521.reincarnation_count) == 1  # (the two fields are the plain numbers; the count is built inside)
    assert dataclasses.replace(cap_521, level=50) == cap_521  # (made again from itself: the count is not counted twice)
    assert fm.stat_cap_at(profile(reincarnations=2, reincarnations_55=1).reincarnation_count) == 541
    worn = kit(vec("a", STR=30))
    low, high = evaluate(profile(naked=500, reincarnations=1), worn, {"STA": 0}), evaluate(profile(naked=500, reincarnations_55=1), worn, {"STA": 0})
    assert high.F != low.F  # (the total 530 counts as 521 + 1 and not as 520 + 2: the cap is the number that moved)
    assert evaluate(profile(naked=500, reincarnations=1, reincarnations_55=0), worn, {"STA": 0}).F == low.F


def test_the_two_counts_are_plain_whole_numbers_a_count_is_only_built_inside_and_a_replace_of_either_takes_effect():
    from trioforge.model.profile import Profile, make_profile

    cap_521 = profile(reincarnations_55=1)
    assert dataclasses.replace(cap_521, reincarnations_55=0) == profile() and dataclasses.replace(cap_521, reincarnations_55=0).reincarnation_count == 0  # (a 0 is a number too: it is not "none given")
    assert fm.stat_cap_at(dataclasses.replace(cap_521, reincarnations_55=5).reincarnation_count) == 510 + 55
    assert dataclasses.replace(cap_521, reincarnations=2).reincarnation_count == reinc.count_of(2, 1) and dataclasses.replace(cap_521, reincarnations=2).reincarnations == 2
    args = ("OGR", ("PAL", "MNK", "BER"), 50, "tank", None, None, TABLES)
    for bad in (reinc.Count(3, 0), reinc.Count(3, 1), True, -1, 1.0, "1"):  # (a Count is built from the two numbers and given as neither of them, in the profile of the model and in that of the evaluator alike)
        for field in ("reincarnations", "reincarnations_55"):
            with pytest.raises(ValueError):
                profile(**{field: bad})
            with pytest.raises(ValueError):
                make_profile(*args, **{field: bad})
    with pytest.raises(ValueError):
        Profile.from_dict({**make_profile(*args).to_dict(), "reincarnations_55": reinc.Count(3, 0)})
    made = make_profile(*args, reincarnations=3, reincarnations_55=2)
    assert Profile.from_json(made.to_json()) == made and fm.stat_cap_at(made.eval_profile.reincarnation_count) == fm.stat_cap_at(Profile.from_json(made.to_json()).eval_profile.reincarnation_count) == 562


def test_the_profile_of_the_model_leaves_the_second_count_out_of_its_text_while_it_is_0_and_reads_it_back():
    from trioforge.model import profile as profile_module
    from trioforge.model.profile import make_profile

    assert reinc.CAP_PER_REINCARNATION_AT_55 == 11 and "reincarnations_55" in profile_module.OPTIONAL_FIELDS
    made = make_profile("OGR", ("PAL", "MNK", "BER"), 50, "tank", None, None, TABLES, reincarnations=2, reincarnations_55=1)
    assert json.loads(made.to_json())["reincarnations_55"] == 1 and profile_module.Profile.from_json(made.to_json()) == made
    assert fm.stat_cap_at(made.eval_profile.reincarnation_count) == 541
    assert "reincarnations_55" not in json.loads(make_profile("OGR", ("PAL", "MNK", "BER"), 50, "tank", None, None, TABLES, reincarnations=2).to_json())


def test_the_page_offers_the_counts_up_to_the_one_that_reaches_the_limit_of_the_cap():
    """49 reincarnations are the first that make the cap 1000: more would change nothing, so the select ends there."""
    assert reinc.MOST_ON_THE_PAGE == 49
    assert fm.stat_cap_at(reinc.MOST_ON_THE_PAGE) == reinc.CAP_LIMIT and fm.stat_cap_at(reinc.MOST_ON_THE_PAGE - 1) < reinc.CAP_LIMIT
    assert reinc.MOST_ON_THE_PAGE == -(-(reinc.CAP_LIMIT - fm.STAT_CAP) // reinc.CAP_PER_REINCARNATION)  # (the page code works it out from the numbers of its select)


def test_the_share_past_the_cap_is_nothing_with_no_reincarnation_and_a_fifth_from_the_first():
    assert fm.past_cap_share_at(0) == 0
    assert all(fm.past_cap_share_at(n) == F(1, 5) for n in (1, 2, 16, 49, 100))


def test_a_total_of_560_counts_528_at_one_reincarnation_and_510_at_none():
    assert fm.effective_stat(560, 1) == 528  # 520 + floor(40 / 5)
    assert fm.effective_stat(560, 0) == 510  # the hard cap: nothing past it counts
    assert [fm.effective_stat(total, 1) for total in (519, 520, 521, 524, 525, 529, 530)] == [519, 520, 520, 520, 521, 521, 522]


def test_the_cap_never_passes_1000_and_a_total_past_it_counts_a_fifth():
    assert fm.effective_stat(1000, 49) == 1000
    assert fm.effective_stat(1200, 49) == 1040
    assert fm.effective_stat(1200, 400) == 1040  # (the cap stays at 1000 however many)
    assert fm.effective_stat(990, 400) == 990


def test_a_total_below_the_cap_is_whole_and_a_negative_one_stays_as_it_is():
    assert [fm.effective_stat(total, n) for n in (0, 1, 7) for total in (-30, 0, 255)] == [-30, 0, 255] * 3


def test_the_exact_count_has_no_floor():
    assert fm.counted_stat(F(561), 1) == F(528) + F(1, 5)
    assert fm.counted_stat(560, 0) == 510
    assert fm.counted_stat(400, 5) == 400


@pytest.mark.parametrize("bad", [-1, 1.5, True, None, "1"])
def test_a_count_that_is_not_a_whole_number_from_0_is_refused(bad):
    with pytest.raises(ValueError):
        profile(reincarnations=bad)


# ---- no reincarnation changes nothing ---------------------------------------------------------------------------------------


def test_the_default_is_no_reincarnation_and_the_profile_says_so():
    assert profile().reincarnations == 0
    assert profile(reincarnations=0) == profile()


def test_zero_reincarnations_value_every_kit_as_the_model_always_did():
    plain, zero = profile(), profile(reincarnations=0)
    for naked in (0, 100, 505, 600):
        for stats in ({}, {"STR": 20, "STA": 30, "AGI": 40, "DEX": 50, "WIS": 60, "INT": 70, "CHA": 80}, {"STR": 900, "STA": 900, "AGI": 900, "DEX": 900, "WIS": 900, "INT": 900, "CHA": 900}):
            worn = kit(vec("a", **stats))
            a = evaluate(profile(naked=naked), worn, {"STA": 0})
            b = evaluate(profile(naked=naked, reincarnations=0), worn, {"STA": 0})
            assert (a.F, a.parts, a.totals) == (b.F, b.parts, b.totals)
    assert plain == zero


def test_a_curve_of_its_own_that_goes_on_past_510_is_valued_with_nothing_clamped_at_no_reincarnation():
    """The browser's evaluator is held to this number (``tests-js/reincarnation.test.mjs``): each of the two mana pools is 900 + 4.5 x (100 + 250 + 1.25 x 400) = 4725."""
    bands = {"breaks": [100, 200, 700], "slopes": [1, F(5, 2), F(5, 4), 0]}
    pools = {"HP": (PoolSpec("WAR", 0, 1),), "MANA": POOLS["MANA"], "END": (PoolSpec("WAR", 0, 1),)}
    naked = {**{a: 0 for a in ATTRS}, "WIS": 600, "INT": 600}
    assert evaluate(only({"MANA": 1}, bands=bands, naked=naked, pools=pools), kit()).F == 9450
    assert evaluate(only({"MANA": 1}, bands=bands, naked=naked, pools=pools, reincarnations=0), kit()).F == 9450


def test_the_breakdown_at_no_reincarnation_has_the_fields_it_always_had():
    result = evaluate(profile(), kit(vec("a", STR=10)))
    assert sorted(result.totals) == ["atk", "attributes", "counted", "end_average", "haste", "pools", "regen", "resists", "sheet", "weight10"]


# ---- the evaluator at one reincarnation and more ----------------------------------------------------------------------------


def only(weights, **changes):
    return profile(weights=weights, **changes)


def test_charisma_counts_a_fifth_past_the_cap():
    for n, total, counted in ((0, 560, 510), (1, 560, 528), (1, 520, 520), (1, 400, 400), (3, 600, 540 + 12), (49, 1100, 1020)):
        got = evaluate(only({"CHA": 1}, reincarnations=n, naked={**{a: 0 for a in ATTRS}, "CHA": total}), kit())
        assert got.parts["CHA"] == counted, (n, total)


def test_dexterity_and_strength_count_a_fifth_past_the_cap():
    zero = {a: 0 for a in ATTRS}
    got = evaluate(only({"DEX": 1}, reincarnations=1, naked={**zero, "DEX": 560}), kit())
    assert got.parts["DEX"] == 528
    got = evaluate(only({"ATK": 1}, reincarnations=1, naked={**zero, "STR": 560}), kit())
    assert got.parts["ATK"] == fm.STR_TO_ATK * 528


def test_stamina_gives_hit_points_at_half_a_point_to_the_cap_and_a_tenth_past_it():
    zero = {a: 0 for a in ATTRS}
    pools = {"HP": (PoolSpec("WAR", 0, 2),), "MANA": (), "END": (PoolSpec("WAR", 0, 1),)}
    for n, total, sta in ((0, 560, F(255) + F(255, 2)), (1, 520, F(255) + F(265, 2)), (1, 560, F(255) + F(528 - 255, 2)), (2, 530, F(255) + F(275, 2))):
        got = evaluate(only({"HP": 1}, reincarnations=n, naked={**zero, "STA": total}, pools=pools), kit())
        assert got.parts["HP"] == 5 + 2 * sta, (n, total)  # 5 + fac x STA'


def test_the_mana_bands_run_on_to_the_new_cap_at_their_last_slope_and_a_fifth_of_it_past_it():
    zero = {a: 0 for a in ATTRS}
    pools = {"HP": (PoolSpec("WAR", 0, 1),), "MANA": (PoolSpec("CLR", 0, 1, "WIS"),), "END": (PoolSpec("WAR", 0, 1),)}
    at_510 = fm.pwl(510, *fm.MANA_BANDS)
    assert at_510 == 100 + 250 + F(5, 4) * 310
    for n, total, want in ((0, 600, at_510), (1, 520, at_510 + F(5, 4) * 10), (1, 600, at_510 + F(5, 4) * 10 + F(5, 4) * 16)):
        got = evaluate(only({"MANA": 1}, reincarnations=n, naked={**zero, "WIS": total}, pools=pools), kit())
        assert got.parts["MANA"] == want, (n, total)


def test_endurance_averages_the_counted_stats():
    zero = {a: 0 for a in ATTRS}
    pools = {"HP": (PoolSpec("WAR", 0, 1),), "MANA": (), "END": (PoolSpec("WAR", 0, 1),)}
    naked = {**zero, "STR": 560, "STA": 520, "DEX": 100, "AGI": 0}
    one = evaluate(only({"END": 1}, reincarnations=1, naked=naked, pools=pools), kit())
    assert one.totals["end_average"] == F(528 + 520 + 100 + 0, 4)
    none = evaluate(only({"END": 1}, naked=naked, pools=pools), kit())
    assert none.totals["end_average"] == F(510 + 510 + 100 + 0, 4)


def test_agility_counts_a_fifth_past_the_cap_in_the_armor_class_and_the_evasion():
    zero = {a: 0 for a in ATTRS}
    naked = {**zero, "AGI": 600}
    got = evaluate(only({"AC": 4}, reincarnations=1, naked=naked, defense_cap=0, softcap=(10**6, 1)), kit())
    counted = F(520) + F(80, 5)
    assert got.totals["sheet"]["X"] == counted / 20
    assert got.parts["EVASION"] == 4 * fm.AGI_TO_AC * counted


def test_more_reincarnations_never_lower_a_kit_and_the_value_rises_only_past_510():
    naked = {a: 480 for a in ATTRS}
    worn = kit(vec("a", **{a: 60 for a in ATTRS}))  # totals of 540: past the cap of 510 and not of 540
    values = [evaluate(profile(naked=480, reincarnations=n), worn, {}).F for n in range(0, 6)]
    assert values == sorted(values) and values[0] < values[1]
    below = kit(vec("a", **{a: 20 for a in ATTRS}))  # totals of 500: under every cap
    assert len({evaluate(profile(naked=480, reincarnations=n), below, {}).F for n in range(0, 6)}) == 1
    assert naked  # (the naked stats of the first kit)


def test_nothing_but_the_stats_changes_with_the_count():
    changing = {"resist", "regen", "haste_cap", "softcap", "level"}
    a, b = profile(), profile(reincarnations=9)
    for name in changing:
        if hasattr(a, name):
            assert getattr(a, name) == getattr(b, name)
    worn = kit(vec("a", AC=5, HP=7, HPREG=3), None)
    one, nine = evaluate(a, worn, {}), evaluate(b, worn, {})
    for part in ("REGEN", "RESISTS", "HASTE"):
        assert one.parts[part] == nine.parts[part]


# ---- the game window --------------------------------------------------------------------------------------------------------


def window(attrs, n):
    return stat_window(("WAR", "CLR", "ENC"), 50, attrs, {}, {}, TABLES, reincarnations=n)


def test_the_window_counts_the_floored_effective_stat_of_each_attribute():
    attrs = {"STR": 560, "STA": 560, "AGI": 560, "DEX": 560, "WIS": 560, "INT": 560}
    none = window(attrs, 0)
    assert none == stat_window(("WAR", "CLR", "ENC"), 50, attrs, {}, {}, TABLES)  # (no reincarnation: the call it always was)
    raised = window(attrs, 1)
    assert raised["HP"] > none["HP"] and raised["MANA"] > none["MANA"] and raised["END"] > none["END"]
    # the hit points by hand: 560 counts 528 at one reincarnation, and STA' is 255 + (528 - 255) / 2 = 391.5, which the window floors to 391
    rows = sorted(
        ((5 + math.floor(p.base) + math.floor(p.fac * 391), 5 + p.base + math.floor(p.fac * 391)) for p in fm.pools_for(("WAR", "CLR", "ENC"), 50, TABLES)["HP"]),
        key=lambda row: -row[0],
    )[:2]
    assert raised["HP"] == math.floor(sum(row[1] for row in rows))


def test_the_window_floors_where_the_evaluator_does_not():
    only_sta = {"STR": 0, "STA": 524, "AGI": 0, "DEX": 0, "WIS": 0, "INT": 0}
    exact_sta = {"STR": 0, "STA": 520, "AGI": 0, "DEX": 0, "WIS": 0, "INT": 0}
    assert window(only_sta, 1)["HP"] == window(exact_sta, 1)["HP"]  # 524 counts 520 in the window (floor(4 / 5) = 0), and 520 + 0.8 in the evaluator


# ---- the builder, held to the evaluator --------------------------------------------------------------------------------------


STICK = "stick"


def solve(prof, items, **opts):
    """Build, solve with the raw engine, and evaluate the answer exactly (the model's own value of its kit is the exact value of it)."""
    options = BuildOptions(**{"any_rule": "explicit", "haste_assumed": 0, **opts})
    milp = build_milp(prof, items, STICK, None, options)
    result = solve_milp(milp)
    assert result.status == "optimal", result.status
    decoded = milp.decode(result.x)
    worn = kit_from_groups(decoded.groups)
    exact = evaluate(prof, worn, None, setup=STICK, haste_assumed=milp.haste_assumed).F
    assert abs(milp.const + result.objective - float(exact)) <= 1e-9 * max(1.0, abs(float(exact)))
    return decoded.groups, exact


SLOTS = ("HEAD", "CHEST", "LEGS", "FEET")


def pool_for(rows_by_slot):
    return {slot: [make_item(f"{slot[0]}{i}", {slot}, stats=stats) for i, stats in enumerate(rows)] for slot, rows in zip(SLOTS, rows_by_slot)}


def best_by_enumeration(prof, pools):
    """The best exact value over every choice of one item (or none) in each place of ``pools`` ({slot: items})."""
    best = None
    for choice in itertools.product(*[[None, *pools[slot]] for slot in SLOTS]):
        worn = [None] * len(fm.SLOT_INSTANCES)
        for slot, item in zip(SLOTS, choice):
            worn[fm.SLOT_INSTANCES.index(slot)] = item
        value = evaluate(prof, worn, None, setup=STICK).F
        best = value if best is None or value > best else best
    return best


STATS = [
    [{"STA": 60, "STR": 10}, {"STA": 25, "WIS": 70}, {"AGI": 50, "DEX": 30}],
    [{"STR": 55, "CHA": 20}, {"STA": 40, "INT": 40}, {"DEX": 65}],
    [{"WIS": 35, "STA": 35}, {"AGI": 80}, {"STR": 30, "DEX": 30, "CHA": 30}],
    [{"STA": 50, "AGI": 50}, {"WIS": 60, "INT": 20}, {"STR": 70}],
]
WEIGHTS = [
    {"HP": 1, "MANA": 1, "END": 1, "AC": 1, "ATK": 1, "DEX": 1, "CHA": 1},
    {"HP": 1, "END": 3},
    {"MANA": 2, "DEX": 1, "ATK": 1},
    {"AC": 2, "CHA": 1, "HP": 1},
]


@pytest.mark.parametrize("n", [0, 1, 2, 16])
@pytest.mark.parametrize("weights", WEIGHTS)
def test_the_builder_finds_what_an_exhaustive_search_finds(n, weights):
    prof = profile(naked=480, weights=weights, reincarnations=n)
    pools = pool_for(STATS)
    _, exact = solve(prof, [item for items in pools.values() for item in items])
    assert exact == best_by_enumeration(prof, pools)


def test_the_cap_at_one_reincarnation_lets_the_builder_wear_what_the_hard_cap_would_waste():
    none = profile(naked=500, weights={"CHA": 1})
    one = dataclasses.replace(none, reincarnations=1)
    items = [make_item("big", {"HEAD"}, stats={"CHA": 30})]  # 530: nothing counts past 510 at none, and 520 + 10 / 5 at one
    assert solve(none, items)[1] == 510
    assert solve(one, items)[1] == 522


# ---- the two forms of a curve, the corners ----------------------------------------------------------------------------------


@pytest.mark.parametrize("n", [1, 2, 16, 60])
def test_the_curve_in_totals_and_the_curve_of_what_counts_are_the_same_value(n):
    curves = [(fm.STA_CURVE[0], fm.STA_CURVE[1]), fm.MANA_BANDS, ((fm.STAT_CAP,), (1, 0)), ((fm.STAT_KNEE, fm.STAT_CAP), (1, fm.DEX_PAST_KNEE, 0))]
    for breaks, slopes in curves:
        lifted = fm.lift_curve(breaks, slopes, n)
        for total in (-5, 0, 99, 100, 255, 400, 510, 511, 519, 520, 521, 560, 600, 999, 1000, 1001, 1300):
            assert fm.pwl(total, *lifted) == fm._stat_pwl(total, breaks, slopes, n), (breaks, n, total)


def test_a_curve_is_lifted_only_for_a_reincarnation_and_only_when_it_stops_at_the_cap():
    assert fm.lift_curve(*fm.MANA_BANDS) == fm.MANA_BANDS  # (no reincarnation: the very curve)
    assert fm.lift_curve(*fm.MANA_BANDS, 3) == ((100, 200, 540), (1, F(5, 2), F(5, 4), F(1, 4)))
    with pytest.raises(ValueError):
        fm.lift_curve((100, 200), (1, 2, 3), 1)  # does not stop at the cap
    odd = {"breaks": [100, 400], "slopes": [1, F(1, 2), 0]}
    assert evaluate(profile(bands=odd), kit()).F == evaluate(profile(bands=odd, reincarnations=0), kit()).F  # (a curve of its own is fine for no reincarnation)
    with pytest.raises(ValueError):
        evaluate(profile(bands=odd, reincarnations=1), kit())


def test_the_legacy_objective_knows_no_reincarnation():
    legacy = fm.LegacyTerms()
    evaluate(profile(weights={}), kit(), legacy=legacy)
    with pytest.raises(ValueError):
        evaluate(profile(weights={}, reincarnations=1), kit(), legacy=legacy)


def profile_of_the_bundle():
    from trioforge.model.profile import make_profile

    return make_profile("OGR", ("PAL", "MNK", "BER"), 50, "tank", None, None, TABLES)


def test_a_profile_object_without_the_field_has_none():
    from trioforge.model.profile import Profile

    assert dataclasses.fields(Profile)[-1].name == "reincarnations_55" and Profile.__dataclass_fields__["reincarnations"].default == 0 and Profile.__dataclass_fields__["reincarnations_55"].default == 0
    assert not {"reincarnations", "reincarnations_55"} & set(json.loads(profile_of_the_bundle().to_json()))  # (the profile of the bundle, and its text, are what they were: both counts are left out while 0)
    plain = types.SimpleNamespace(**{field.name: getattr(profile(), field.name) for field in dataclasses.fields(EvalProfile) if field.name not in ("reincarnations", "reincarnations_55")})
    assert fm.compile_profile(plain).reincarnations == 0 and fm.compile_profile(plain).reincarnations_55 == 0


def test_the_breakdown_has_the_fields_it_always_had_at_any_count():
    worn = kit(vec("a", STR=100))
    assert sorted(evaluate(profile(naked=500, reincarnations=1), worn).totals) == sorted(evaluate(profile(naked=500), worn).totals)


# ---- the parity file --------------------------------------------------------------------------------------------------------


def test_the_parity_file_is_what_the_model_makes_now():
    """``fixtures/reincarnation/parity.json`` is made again in memory and compared: a change of the model shows here until ``python pipeline/tests/reincarnation_fixture.py`` has written it."""
    import reincarnation_fixture as fixture

    assert fixture.FIXTURE.read_text(encoding="utf-8").replace(chr(13) + chr(10), chr(10)) == fixture.text()


def test_the_cap_per_reincarnation_is_the_reading_for_a_reincarnation_done_at_level_50_and_the_code_and_the_docs_say_so():
    """10 is three classes of 50 levels (150 levels given up) at a point of cap for every 15 levels; the same reading gives 11 at level 55, which a developer has stated, and the page asks for the two counts."""
    assert reinc.CAP_PER_REINCARNATION == 10 == (3 * 50) // 15 and (3 * 55) // 15 == 11
    from pathlib import Path

    repo = Path(__file__).resolve().parents[2]
    source = (repo / "pipeline" / "trioforge" / "model" / "reincarnation.py").read_text(encoding="utf-8")
    before = source.split("CAP_PER_REINCARNATION = 10")[0].splitlines()
    comment = " ".join(line.lstrip("# ") for line in before[-3:])  # (the three lines of comment above the constant)
    assert "level 50" in comment and "every 15 levels" in comment and "gives 11 (3 x 55" in comment and "a developer's statement" in comment
    decisions = (repo / "docs" / "DECISIONS.md").read_text(encoding="utf-8")
    assert "the same reading gives 11 for one done at level 55" in decisions or "11 points and one done at level 50 gives 10" in decisions
