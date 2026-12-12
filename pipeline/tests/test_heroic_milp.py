"""Brute force against the MILP builder with heroic stats: ``trioforge.solver.model.build_milp``.

The heroic stats of an item at the top tier (``ItemVec.heroic``) enter the value as the client reads them (``trioforge.model.formulas``): as points of the stat after its cap, through the curves of the pools and of the
attributes, and as flat terms. They are columns of the item in the rows and the objective, not a decision, so the program has no new binary (the column of a capped stat and a longer last segment are all it gains). These
tests hold the builder to the exact oracle the way ``test_milp_bruteforce.py`` does for the plain instances: on small random instances in which half of the items carry heroic stats, and on instances whose stat totals
sit below, at and above each breakpoint of each curve a heroic point goes through, the MILP optimum is the best of every legal kit.
"""

import dataclasses
import itertools
import random

import numpy as np
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

import solver_helpers as H
from solver_helpers import check_instance
from trioforge import rules as rules_module
from trioforge.model.formulas import PoolSpec, evaluate
from trioforge.model.items import at_tier
from trioforge.solver._highs import solve_milp
from trioforge.solver.model import HEROIC_MUTATIONS, MUTATIONS, BuildOptions, build_milp

HEROIC_SEED = 20261211
SUITE = 140


heroic_instance = H.heroic_instance  # (in the helpers: the brute-force suite of the plain instances uses it too)


# ---- the machinery is right ---------------------------------------------------------------------------------------------------------


def test_the_float_evaluator_agrees_with_the_oracle_on_instances_with_heroic_items():
    worst, with_heroic = 0.0, 0
    for seed in range(40):
        rng = random.Random(1000 + seed)
        inst = heroic_instance(rng)
        space = H.Space(inst)
        for _ in range(25):
            ki = rng.randrange(len(space.kits))
            chosen = rng.choice(space.buff_sets)
            fast = space.values(chosen)[ki]
            exact = float(space.exact(tuple(space.kits[ki]), chosen))
            worst = max(worst, abs(fast - exact) / max(1.0, abs(exact)))
            with_heroic += any(item is not None and item.heroic for item in space.kit_of(space.kits[ki]))
    assert worst < 1e-12
    assert with_heroic > 200  # (the kits drawn do wear items with heroic stats)


# ---- the optimum is the brute-force maximum -------------------------------------------------------------------------------------------


@settings(max_examples=150, deadline=None, derandomize=True, suppress_health_check=list(HealthCheck))
@given(seed=st.integers(0, 2**32 - 1))
def test_the_milp_optimum_equals_the_brute_force_maximum_on_instances_with_heroic_items(seed):
    inst = heroic_instance(random.Random(seed))
    result = check_instance(inst)
    assert result.ok, f"seed {seed} ({inst.label}): {result.message}"


@pytest.mark.parametrize("trio_index", range(len(H.TRIO_MENU)))
def test_every_trio_of_the_menu_agrees_with_the_brute_force_with_heroic_items(trio_index):
    for seed in range(25):
        inst = heroic_instance(random.Random(7000 + 100 * trio_index + seed), trio_index=trio_index)
        result = check_instance(inst)
        assert result.ok, f"seed {7000 + 100 * trio_index + seed} ({inst.label}): {result.message}"


@pytest.mark.parametrize("setup", H.SETUP_NAMES)
def test_every_weapon_setup_agrees_with_the_brute_force_with_heroic_items(setup):
    for seed in range(30):
        inst = heroic_instance(random.Random(9000 + seed), setup=setup)
        result = check_instance(inst)
        assert result.ok, f"seed {9000 + seed} ({inst.label}): {result.message}"


@settings(max_examples=60, deadline=None, derandomize=True, suppress_health_check=list(HealthCheck))
@given(seed=st.integers(0, 2**32 - 1), curve=st.sampled_from(["stand_in", "full_until_34"]))
def test_the_monk_trio_and_the_stance_agree_with_the_brute_force_with_heroic_items(seed, curve):
    inst = heroic_instance(random.Random(seed), trio_index=0, monk_curve=curve)
    result = check_instance(inst)
    assert result.ok, f"seed {seed} ({inst.label}): {result.message}"
    stanced = heroic_instance(random.Random(seed + 1), trio_index=2, monk_curve=curve)
    stanced.profile = dataclasses.replace(stanced.profile, stance={"swing_factor": 2, "agi_share": 0})  # (no agility in the sheet and the evasion: heroic agility counts for nothing there too)
    result = check_instance(stanced)
    assert result.ok, f"seed {seed + 1} ({stanced.label}): {result.message}"


SLOTS = ("HEAD", "CHEST", "LEGS", "FEET")
POOL = [  # (stats, heroic) of three items for each of four places: totals run well past 510 for the items that are worn together
    [({"STA": 450, "STR": 120}, {"STA": 8, "STR": 3}), ({"STA": 140, "WIS": 400}, {"WIS": 9}), ({"AGI": 380, "DEX": 90}, {"AGI": 4, "DEX": 2, "INT": 5})],
    [({"STR": 430, "CHA": 20}, {"STR": 6, "DEX": 1}), ({"STA": 300, "INT": 380}, {"STA": 2, "INT": 7}), ({"DEX": 400}, {"DEX": 9, "AGI": 1})],
    [({"WIS": 250, "STA": 250}, {"STA": 3, "WIS": 3}), ({"AGI": 480}, {"STR": 4, "AGI": 7}), ({"STR": 330, "DEX": 300, "CHA": 130}, {})],
    [({"STA": 400, "AGI": 120}, {"AGI": 5}), ({"WIS": 410, "INT": 50}, {"INT": 4, "STA": 4}), ({"STR": 460}, {"STR": 9, "STA": 1})],
]
WEIGHTS = [
    {"HP": 1, "MANA": 1, "END": 1, "AC": 1, "ATK": 1, "DEX": 1, "CHA": 1},
    {"HP": 1, "END": 3},
    {"MANA": 2, "DEX": 1, "ATK": 1},
    {"AC": 2, "CHA": 1, "HP": 1},
]


def agrees(profile, pools, mutation=None):
    """Whether the MILP optimum of the items of ``pools`` ({place: items}) is the best of every choice of one item (or none) for each place, by the exact evaluator."""
    milp = build_milp(profile, [item for items in pools.values() for item in items], None, None, BuildOptions(any_rule="explicit", haste_assumed=0, mutation=mutation))
    res = solve_milp(milp)
    assert res.status == "optimal"
    best = max(
        evaluate(profile, H.kit_from_groups({slot: [item] for slot, item in zip(pools, choice) if item is not None})).F
        for choice in itertools.product(*[[None, *pools[slot]] for slot in pools])
    )
    return milp.const + res.objective == pytest.approx(float(best), rel=1e-9)


@pytest.mark.parametrize("reincarnations", [0, 1, 2, 16])
@pytest.mark.parametrize("weights", WEIGHTS)
def test_a_player_who_has_reincarnated_agrees_with_an_exhaustive_search_with_heroic_items(reincarnations, weights):
    profile = H.make_profile(("CLR", "WIZ", "ENC"), "ERU", weights, reincarnations=reincarnations)
    pools = {slot: [H.make_item(f"{slot[0]}{n}", {slot}, stats=stats, heroic=heroic) for n, (stats, heroic) in enumerate(rows)] for slot, rows in zip(SLOTS, POOL)}
    assert agrees(profile, pools)


# ---- the caps binding: a stat below, at and above each breakpoint of the curve its heroic points go through -------------------------------------


BREAKPOINTS = (  # (stat, the total of it where a curve has a kink, the weights that make the curve read)
    ("STA", 255, {"HP": 1.3}), ("STA", 510, {"HP": 1.3}),
    ("WIS", 100, {"MANA": 0.7}), ("WIS", 200, {"MANA": 0.7}), ("WIS", 510, {"MANA": 0.7}),
    ("INT", 100, {"MANA": 0.7}), ("INT", 200, {"MANA": 0.7}), ("INT", 510, {"MANA": 0.7}),
    ("STR", 510, {"ATK": 1.0}), ("AGI", 510, {"AC": 2.0}), ("DEX", 255, {"DEX": 1.0}), ("DEX", 510, {"DEX": 1.0}),
    ("STA", "end100", {"END": 1.5}), ("STA", "end201", {"END": 1.5}),  # (the average of the four stats at the knees of the endurance curve, STA moving it)
)


def breakpoint_pools(profile, stat, where, offset):
    """Four places for one stat: a big item that puts the total of the stat ``offset`` points past the breakpoint when the three small ones are worn, and three small ones of 4, 2 and 1 points, so that the
    totals of the eight kits run from 7 points below that to it, across the kink. Each item has heroic points of the stat (the small ones more than their own points), and there is an item with the heroic points
    alone in the first place."""
    naked = profile.naked[stat]
    if where == "end100" or where == "end201":
        knee = 100 if where == "end100" else 201
        breakpoint = 4 * knee - sum(profile.naked[other] for other in ("STR", "DEX", "AGI"))  # (the total of STA that makes the average of the four the knee)
    else:
        breakpoint = where
    big = breakpoint + offset - naked - 7
    return {
        "HEAD": [H.make_item("big", {"HEAD"}, stats={stat: big}, heroic={stat: 6}), H.make_item("only", {"HEAD"}, heroic={stat: 14})],
        "CHEST": [H.make_item("c4", {"CHEST"}, stats={stat: 4}, heroic={stat: 9})],
        "LEGS": [H.make_item("l2", {"LEGS"}, stats={stat: 2}, heroic={stat: 5})],
        "FEET": [H.make_item("f1", {"FEET"}, stats={stat: 1}, heroic={stat: -3})],  # (a negative heroic point: the client's division of a negative stat truncates toward zero)
    }


def breakpoint_cases():
    for stat, where, weights in BREAKPOINTS:
        for offset in (-3, 0, 3, 60):
            yield pytest.param(stat, where, weights, offset, id=f"{stat}-{where}-{offset:+d}")


@pytest.mark.parametrize(("stat", "where", "weights", "offset"), list(breakpoint_cases()))
def test_the_milp_agrees_with_an_exhaustive_search_with_a_stat_below_at_and_above_a_breakpoint_of_its_curve(stat, where, weights, offset):
    profile = H.make_profile(("CLR", "WIZ", "ENC"), "ERU", weights)
    assert agrees(profile, breakpoint_pools(profile, stat, where, offset))


def test_a_builder_that_leaves_the_heroic_points_out_of_the_curves_is_seen_by_those_cases():
    seen = 0
    for stat, where, weights in BREAKPOINTS:
        profile = H.make_profile(("CLR", "WIZ", "ENC"), "ERU", weights)
        for offset in (-3, 0, 3, 60):
            seen += not agrees(profile, breakpoint_pools(profile, stat, where, offset), "skip_heroic_curves")
    assert seen >= len(BREAKPOINTS)


def test_a_total_that_the_heroic_points_lift_out_of_the_negative_is_counted_from_zero():
    profile = H.make_profile(("CLR", "WIZ", "ENC"), "ERU", {"ATK": 1.0, "AC": 1.0, "DEX": 1.0, "MANA": 0.5, "HP": 1.0})
    for stat in ("STR", "AGI", "DEX", "WIS", "STA"):
        naked = profile.naked[stat]
        pools = {
            "HEAD": [H.make_item("down", {"HEAD"}, stats={stat: -naked - 20}, heroic={stat: 12}), H.make_item("small", {"HEAD"}, stats={stat: 3}, heroic={stat: 1})],
            "CHEST": [H.make_item("lift", {"CHEST"}, stats={stat: 5}, heroic={stat: 30})],
            "LEGS": [H.make_item("deep", {"LEGS"}, stats={stat: -40}, heroic={stat: 8})],
        }
        assert agrees(profile, pools), stat


def test_the_fixed_seed_suite_passes_and_reports_the_errors_it_saw():
    errors = []
    for k in range(SUITE):
        result = check_instance(heroic_instance(random.Random(HEROIC_SEED + k)))
        assert result.ok, f"instance {k}: {result.message}"
        errors.append(max(result.kit_error, result.model_error))
    assert max(errors) <= H.REL


# ---- an item that wins on its heroic stats alone ------------------------------------------------------------------------------------


def worn_places(milp, res):
    return {item.key for placed in milp.decode(res.x).groups.values() for item in placed}


def two_for_the_head(heroic_sta):
    """Two helms and a Warrior-Cleric-Enchanter profile that values hit points alone through two pools of factor 1: the first helm gives 10 stamina (20 hit points through the two pools), the second
    ``heroic_sta`` heroic stamina and nothing else (10 hit points a point, and a point through the stamina curve of each of the two pools: 12 in all)."""
    pools = {
        "HP": (PoolSpec("WAR", 0, 1), PoolSpec("CLR", 0, 1), PoolSpec("ENC", 0, 0)), "MANA": (), "END": (PoolSpec("WAR", 0, 1), PoolSpec("CLR", 0, 1), PoolSpec("ENC", 0, 1)),
    }
    profile = H.make_profile(("WAR", "CLR", "ENC"), "HUM", {"HP": 1}, pools=pools)
    plain = H.make_item("plain", {"HEAD"}, stats={"STA": 10})
    heroic = H.make_item("heroic", {"HEAD"}, heroic={"STA": heroic_sta})
    return profile, [plain, heroic]


@pytest.mark.parametrize(("heroic_sta", "expected"), [(5, "heroic"), (3, "heroic"), (2, "heroic"), (1, "plain")])
def test_an_item_with_only_heroic_stamina_is_worn_when_its_points_are_worth_more_than_the_stat_of_the_other(heroic_sta, expected):
    profile, pool = two_for_the_head(heroic_sta)
    milp = build_milp(profile, pool, None, None, BuildOptions(any_rule="explicit", haste_assumed=0))
    res = solve_milp(milp)
    assert res.status == "optimal" and worn_places(milp, res) == {expected}  # (a heroic point is 10 hit points and 2 through the curve: two are 24 against the 20 of the stat, one is 12)
    naked = float(evaluate(profile, [None] * 22).F)
    assert milp.const + res.objective == pytest.approx(naked + (12 * heroic_sta if expected == "heroic" else 20))


# ---- the program gains no decision: no binary but, where the wider reach of a stat lets two pools swap order, the choice of the best two; no item column -----------------------------------


def test_heroic_stats_add_no_binary_but_the_choice_of_the_best_two_pools_and_no_item_column_to_the_program():
    moved, bigger = 0, 0
    for seed in range(60):
        inst = heroic_instance(random.Random(500 + seed))
        stripped = [dataclasses.replace(item, heroic={}) for item in inst.items]
        a = build_milp(inst.profile, inst.items, inst.setup, inst.buffset, BuildOptions(**inst.options_kwargs()))
        b = build_milp(inst.profile, stripped, inst.setup, inst.buffset, BuildOptions(**inst.options_kwargs()))
        kinds = lambda milp: {kind: count for kind, count in milp.info["binaries"].items() if kind not in ("selection", "ordering", "deficit")}  # noqa: E731
        assert kinds(a) == kinds(b)  # (no Monk, haste, buff or made binary)
        extra = sum(a.info["binaries"][k] - b.info["binaries"][k] for k in ("selection", "ordering", "deficit"))
        assert extra >= 0  # (a deficit binary is new where a negative heroic point lets a total fall below 0, and the two sign binaries of the endurance mean and of the avoidance are of that kind)
        columns = sum(int(name in a.names) for name in ("heroic.end.q", "heroic.avoid.v"))  # (the integer columns of the whole mean of the heroic stats of the endurance and of the avoidance, which are not binaries)
        assert int(a.integrality.sum()) - int(b.integrality.sum()) == extra + columns  # (and no integer column but those)
        assert a.info["binaries"]["selection"] >= b.info["binaries"]["selection"]  # (the reach of a stat is wider by its heroic points, so two pools may swap order in it where they could not before)
        ordering = lambda milp: {n for n in milp.names if ".ord" in n and n.count(".") >= 3 and not n.endswith(("full", "empty"))}  # noqa: E731
        assert all(name.startswith(("curve.MANA.", "curve.END.")) for name in ordering(a) - ordering(b))  # (an ordering binary is new only on a curve that rises where it was flat, which a wider reach can reach: the mana bands and the endurance curve, never the concave stamina curve)
        assert [n for n in a.names if n.startswith("n[")] == [n for n in b.names if n.startswith("n[")]  # (the item columns are the same)
        added = set(a.names) - set(b.names)
        assert all(name.startswith(("cap.", "curve.", "pool.", "heroic.")) for name in added), sorted(added)[:3]  # (what is new is the column of a capped stat, which the curves are laid over, a longer last segment, and the columns of the choice of the best two pools)
        assert all(name.startswith(("cap.", "curve.", "pool.", "heroic.")) for name in set(a.row_names) - set(b.row_names))
        assert a.num_cols - b.num_cols <= 12
        moved += not (np.array_equal(a.c, b.c) and a.const == b.const) if a.num_cols == b.num_cols else 1
        bigger += a.num_cols > b.num_cols
    assert moved > 40 and bigger > 5


# ---- more cases with the caps binding: the sheet armor class past its softcap, the best two mana pools, the whole mean of the endurance, real +11 items -------------


def ac_cases():
    """Items with armor class and heroic agility under a softcap that binds (X = 4/3 of the armor class is past the cap of 100, where a point is worth a fifth) and under one that does not."""
    for softcap in ((100, 0.2), (10**6, 1), (150, 0.5)):
        for stance in (None, {"swing_factor": 1, "agi_share": 0}, {"swing_factor": 1, "agi_share": 0.5}):
            profile = H.make_profile(("CLR", "WIZ", "ENC"), "ERU", {"AC": 2.0}, softcap=softcap, **({} if stance is None else {"stance": stance}))
            pools = {
                "HEAD": [H.make_item("h1", {"HEAD"}, stats={"AC": 90}, heroic={"AGI": 3}), H.make_item("h2", {"HEAD"}, stats={"AC": 40}, heroic={"AGI": 30})],
                "CHEST": [H.make_item("c1", {"CHEST"}, stats={"AC": 70, "AGI": 120}, heroic={"AGI": 5}), H.make_item("c2", {"CHEST"}, stats={"AC": 10}, heroic={"AGI": 25})],
                "LEGS": [H.make_item("l1", {"LEGS"}, stats={"AC": 55}, heroic={"AGI": -2}), H.make_item("l2", {"LEGS"}, stats={"AGI": 400}, heroic={"AGI": 12})],
            }
            yield pytest.param(profile, pools, id=f"softcap{softcap[0]}-{softcap[1]}-stance{None if stance is None else stance['agi_share']}")


@pytest.mark.parametrize(("profile", "pools"), list(ac_cases()))
def test_the_sheet_armor_class_past_its_softcap_takes_the_heroic_agility_at_the_rate_past_it(profile, pools):
    assert agrees(profile, pools)


def test_the_sheet_rows_hold_the_heroic_agility_in_their_x_entry_by_entry():
    """Heroic agility is a coefficient of the item columns in the objective, in the Evasion term, **and in the two rows of the sheet** (``a <= X`` and ``a <= rate X + (1 - rate) Y``, X holding the agility over 20): the two
    rows are checked entry by entry here (against the same rows of the pool without the heroic points they differ by the heroic agility over 20, and by the rate of it in the second), and no row of the places, of Lore or of
    the hands is touched."""
    rate, share = 0.2, 1.0
    profile = H.make_profile(("CLR", "WIZ", "ENC"), "ERU", {"AC": 2.0}, softcap=(100, rate))
    pools = {slot: list(items) for slot, items in ac_cases().__next__().values[1].items()}
    items = [item for placed in pools.values() for item in placed]
    stripped = [dataclasses.replace(item, heroic={}) for item in items]
    options = BuildOptions(any_rule="explicit", haste_assumed=0)
    a, b = build_milp(profile, items, None, None, options), build_milp(profile, stripped, None, None, options)
    assert [n for n in a.row_names if not n.startswith("heroic.")] == b.row_names and [n for n in a.names if not n.startswith("heroic.")] == b.names  # (the avoidance has a column and rows of its own)

    def row(milp, name):
        r = milp.row_names.index(name)
        start, end = milp.A.start[r], milp.A.start[r + 1]
        return dict(zip(milp.A.index[start:end].tolist(), milp.A.value[start:end].tolist()))

    for name, factor in (("sheet.below", 1.0), ("sheet.past", rate)):
        with_h, without = row(a, name), row(b, name)
        for col, item in ((col, item) for col, _, item in a.item_cols):
            expected = without.get(col, 0.0) - factor * share * item.heroic.get("AGI", 0) / 20
            assert with_h.get(col, 0.0) == pytest.approx(expected, abs=1e-12), (name, item.key)
        assert any(row(a, name).get(col, 0.0) != row(b, name).get(col, 0.0) for col, _, item in a.item_cols if item.heroic.get("AGI"))
    changed = {name for name in b.row_names if row(a, name) != row(b, name)}  # (the rows of the pool without heroic points: the rows only the heroic pool has are its own)
    assert {"sheet.below", "sheet.past"} <= changed
    assert all(name.startswith(("sheet.", "curve.", "cap.", "pool.", "heroic.")) for name in changed), sorted(changed)  # (no row of the places, of Lore or of the hands is touched)


def end_sign_cases():
    """Places whose heroic stats of the four of the endurance sum to a number on both sides of 0 (-8 to 8, across the kinks of the division by 4 toward zero) for the kits that wear some of them: the whole mean is 0 for a sum
    of -1 to -3 and 1 for 4, -1 for -4."""
    weights = {"END": 1.0}
    profile = H.make_profile(("CLR", "WIZ", "ENC"), "ERU", weights)
    places = {
        "HEAD": [H.make_item("h1", {"HEAD"}, stats={"END": 5}, heroic={"STR": -3}), H.make_item("h2", {"HEAD"}, heroic={"STA": 2, "DEX": 1})],
        "CHEST": [H.make_item("c1", {"CHEST"}, stats={"END": 9}, heroic={"STA": -2, "AGI": -1}), H.make_item("c2", {"CHEST"}, heroic={"DEX": 3})],
        "LEGS": [H.make_item("l1", {"LEGS"}, heroic={"AGI": -4}), H.make_item("l2", {"LEGS"}, stats={"END": 2}, heroic={"STR": 1, "WIS": 20})],
        "FEET": [H.make_item("f1", {"FEET"}, heroic={"DEX": -1, "STR": 1}), H.make_item("f2", {"FEET"}, stats={"END": 14}, heroic={"STA": -1})],
    }
    yield pytest.param(profile, places, id="sums-on-both-sides-of-zero")
    only_negative = {slot: [dataclasses.replace(item, heroic={k: -abs(v) for k, v in item.heroic.items()}) for item in items] for slot, items in places.items()}
    yield pytest.param(profile, only_negative, id="sums-never-above-zero")
    only_positive = {slot: [dataclasses.replace(item, heroic={k: abs(v) for k, v in item.heroic.items()}) for item in items] for slot, items in places.items()}
    yield pytest.param(profile, only_positive, id="sums-never-below-zero")


@pytest.mark.parametrize(("profile", "pools"), list(end_sign_cases()))
def test_the_whole_mean_of_the_heroic_stats_of_the_endurance_is_divided_toward_zero_for_every_sum(profile, pools):
    assert agrees(profile, pools)


def test_a_negative_heroic_sum_of_one_to_three_costs_no_flat_endurance_and_the_builder_wears_the_item_that_is_better():
    """The case of an item with a heroic stamina and strength of -1 each (a real +11 item has them) and 30 endurance against one with 20: the client's mean of -2 over 4 is 0 (not -1, which would charge 30 endurance), so the
    first is better, in the objective and in what the window prints."""
    from trioforge.model.items import SLOT_INSTANCES
    from trioforge.precompute import grid, shards

    profile = H.make_profile(("WAR", "CLR", "ENC"), "HUM", {"END": 1.0})
    neg = H.make_item("neg", {"HEAD"}, stats={"END": 30}, heroic={"STR": -1, "STA": -1})
    flat = H.make_item("flat20", {"HEAD"}, stats={"END": 20})
    milp = build_milp(profile, [neg, flat], None, None, BuildOptions(any_rule="explicit", haste_assumed=0))
    res = solve_milp(milp)
    assert worn_places(milp, res) == {"neg"}
    ends = {}
    for name, item in (("neg", neg), ("flat", flat)):
        kit = [None] * len(SLOT_INSTANCES)
        kit[SLOT_INSTANCES.index("HEAD")] = item
        ends[name] = dict(zip(shards.TOTALS_KEYS, grid.totals_vector(("WAR", "CLR", "ENC"), 50, H.TABLES, None, kit, {}, evaluate(profile, kit)), strict=True))["end"]
    assert ends["neg"] > ends["flat"]
    assert agrees(profile, {"HEAD": [neg, flat]})


def test_the_two_best_mana_pools_may_change_with_the_heroic_points_and_the_builder_follows_the_switch():
    """A Cleric on WIS and a Wizard and an Enchanter on INT, with pools that cross at a WIS the heroic points of one item reach: which two pools count depends on the gear, and the program has the choice of the two best (modeled
    with selection binaries) and the curves of the bands over the capped stat plus the heroic points."""
    pools = {**POOLS3, "MANA": (PoolSpec("CLR", 0, 4, "WIS"), PoolSpec("WIZ", 300, 1, "INT"), PoolSpec("ENC", 200, 1, "INT"))}
    profile = H.make_profile(("CLR", "WIZ", "ENC"), "ERU", {"MANA": 1.0}, pools=pools)
    hits = 0
    for offset in range(-6, 7):
        wis = 100 + offset * 3
        places = {
            "HEAD": [H.make_item("w", {"HEAD"}, stats={"WIS": wis - profile.naked["WIS"]}, heroic={"WIS": 3}), H.make_item("i", {"HEAD"}, stats={"INT": 40}, heroic={"INT": 4})],
            "CHEST": [H.make_item("w2", {"CHEST"}, stats={"WIS": 12}, heroic={"WIS": 6}), H.make_item("i2", {"CHEST"}, heroic={"INT": 9})],
        }
        milp = build_milp(profile, [item for items in places.values() for item in items], None, None, BuildOptions(any_rule="explicit", haste_assumed=0))
        hits += milp.info["pools"]["MANA"] == "select"
        assert agrees(profile, places), offset
    assert hits == 13  # (the choice of the best two pools is made by the program, not fixed: the switch is modeled)


POOLS3 = {
    "HP": (PoolSpec("CLR", 100, 1), PoolSpec("WIZ", 80, 2), PoolSpec("ENC", 60, 3)),
    "MANA": (), "END": (PoolSpec("CLR", 100, 1), PoolSpec("WIZ", 90, 1), PoolSpec("ENC", 80, 1)),
}


def test_the_whole_mean_of_the_endurance_is_the_same_in_the_objective_and_in_the_window():
    """A helm with 3 heroic strength is worth no whole point of the mean (3 // 4 = 0) and only the curve of the average: the builder and the evaluator do not pay it the 22.5 that an exact mean would, so the kit that is better
    in the objective is the one the window prints as better."""
    from trioforge.model.items import SLOT_INSTANCES
    from trioforge.precompute import grid, shards

    profile = H.make_profile(("WAR", "CLR", "ENC"), "HUM", {"END": 1.0})
    hero, flat = H.make_item("hero3", {"HEAD"}, heroic={"STR": 3}), H.make_item("flat20", {"HEAD"}, stats={"END": 20})
    milp = build_milp(profile, [hero, flat], None, None, BuildOptions(any_rule="explicit", haste_assumed=0))
    res = solve_milp(milp)
    assert worn_places(milp, res) == {"flat20"}
    kits = {}
    for name, item in (("hero", hero), ("flat", flat)):
        kit = [None] * len(SLOT_INSTANCES)
        kit[SLOT_INSTANCES.index("HEAD")] = item
        breakdown = evaluate(profile, kit)
        end = dict(zip(shards.TOTALS_KEYS, grid.totals_vector(("WAR", "CLR", "ENC"), 50, H.TABLES, None, kit, {}, breakdown), strict=True))["end"]
        kits[name] = (breakdown.F, end)
    assert kits["flat"][0] > kits["hero"][0] and kits["flat"][1] > kits["hero"][1]  # (the objective and the window say the same of the two kits)


def test_a_pool_made_by_at_tier_at_plus_11_agrees_with_an_exhaustive_search():
    """The items are the vectors of at_tier at +11 under the live rules (the stats of the tier rule, and the heroic stats of a fifth of the untiered ones), not numbers made up: the six heroic stats, a negative stat and
    a stat past the cap among them."""
    live = rules_module.load()

    def record(key, slot, **stats):
        return {"key": key, "name": key, "slots": [slot], "classes": ["ALL"], "races": ["ALL"], "deity": None, "flags": [], "stats": stats, "sv": {}, "weight": 0.1, "item_type": None, "weapon": None}

    rows = {
        "HEAD": [record("h1", "HEAD", STA=190, STR=40, AC=30), record("h2", "HEAD", WIS=150, INT=60, MANA=100)],
        "CHEST": [record("c1", "CHEST", STA=210, AGI=120, AC=60), record("c2", "CHEST", DEX=170, STR=-24, HP=200)],
        "LEGS": [record("l1", "LEGS", AGI=180, DEX=90, END=90), record("l2", "LEGS", WIS=95, STA=130, INT=-9)],
        "FEET": [record("f1", "FEET", STR=200, AC=40), record("f2", "FEET", STA=60, WIS=60, AGI=60, DEX=60, STR=60, INT=60)],
    }
    pools = {slot: [at_tier(item, 11, live) for item in items] for slot, items in rows.items()}
    assert any(v.heroic for items in pools.values() for v in items) and pools["CHEST"][1].heroic["STR"] == -4  # (-24 over 5 is -4)
    for weights in ({"HP": 1.0, "MANA": 0.4, "END": 0.6, "AC": 1.5, "ATK": 1.0, "DEX": 0.7}, {"HP": 1.0}, {"MANA": 1.0, "END": 2.0}, {"AC": 1.0, "ATK": 3.0}):
        for trio, race in ((("CLR", "WIZ", "ENC"), "ERU"), (("WAR", "MNK", "ROG"), "HUM")):
            assert agrees(H.make_profile(trio, race, weights), pools), (weights, trio)


# ---- the suite sees a builder that forgets a heroic term: each of the mutations, by the cases of the caps and the stats ----------------------------------


def targeted_suite():
    """Every case of this module that is made for one term: the breakpoints of each curve, the sheet and the evasion past the softcap, and the endurance with a mean."""
    for stat, where, weights in BREAKPOINTS:
        profile = H.make_profile(("CLR", "WIZ", "ENC"), "ERU", weights)
        for offset in (-3, 0, 3, 60):
            yield profile, breakpoint_pools(profile, stat, where, offset)
    for case in ac_cases():
        yield case.values
    for case in end_sign_cases():
        yield case.values


@pytest.mark.parametrize("mutation", sorted(HEROIC_MUTATIONS))
def test_a_builder_that_leaves_out_a_heroic_term_is_seen_by_the_targeted_cases(mutation):
    assert mutation in MUTATIONS
    assert any(not agrees(profile, pools, mutation) for profile, pools in targeted_suite()), mutation


@pytest.mark.parametrize("mutation", ["skip_heroic_hp", "skip_heroic_end", "skip_heroic_curves"])
def test_a_builder_that_forgets_a_heroic_term_fails_the_fixed_seed_brute_force(mutation):
    assert failures(mutation), f"the brute-force suite did not notice the mutation {mutation!r}"


def failures(mutation, count=SUITE):
    return [k for k in range(count) if not check_instance(heroic_instance(random.Random(HEROIC_SEED + k)), mutation).ok]


def test_the_heroic_mutations_leave_the_default_builder_alone():
    inst = heroic_instance(random.Random(HEROIC_SEED))
    plain = build_milp(inst.profile, inst.items, inst.setup, inst.buffset, BuildOptions(**inst.options_kwargs()))
    same = build_milp(inst.profile, inst.items, inst.setup, inst.buffset, BuildOptions(mutation=None, **inst.options_kwargs()))
    assert np.array_equal(plain.c, same.c) and plain.names == same.names and plain.const == same.const


def test_the_legacy_objective_refuses_an_item_with_heroic_stats():
    from trioforge.model import formulas as fm

    inst = heroic_instance(random.Random(1))
    with pytest.raises(ValueError, match="heroic"):
        build_milp(inst.profile, inst.items, inst.setup, inst.buffset, BuildOptions(legacy=fm.LegacyTerms(), **inst.options_kwargs()))


def test_an_item_with_a_heroic_stat_the_model_does_not_know_is_refused():
    inst = heroic_instance(random.Random(2))
    bad = [dataclasses.replace(inst.items[0], heroic={"CHA": 4}), *inst.items[1:]]
    with pytest.raises(ValueError, match="heroic"):
        build_milp(inst.profile, bad, inst.setup, inst.buffset, BuildOptions(**inst.options_kwargs()))
