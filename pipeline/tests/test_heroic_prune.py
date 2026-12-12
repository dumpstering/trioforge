"""Tests for the pruning of pools with heroic stats: ``trioforge.solver.prune``.

An item at the top tier can carry heroic stats (``ItemVec.heroic``). The value of a kit never falls when a heroic stat rises (every term that reads one is flat or counted a point a point), so each heroic
stat of an attribute the objective scores is a dimension of its own in the dominance rule (named ``H:STA``, ``H:STR`` ...): a plain item, which has none, can never replace an item that has them, and an item
that has more can replace one that has fewer. A heroic stat that no term of the profile reads is not compared, exactly as the plain stats are not.
"""

import dataclasses
import random

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

import solver_helpers as H
import test_prune as TP
from solver_helpers import make_item
from trioforge.model import formulas as fm
from trioforge.model.formulas import evaluate
from trioforge.model.items import SLOT_INSTANCES
from trioforge.solver import prune as prune_module
from trioforge.solver.model import BuildOptions, build_milp
from trioforge.solver.prune import heroic_dimensions, prune, prune_report, scored_dimensions

HEROIC_WEIGHTS = {  # the one weight that is on -> the heroic stats the builder's terms read, written out by hand (the trio has a Cleric on WIS and an Enchanter on INT)
    "HP": {"STA"}, "END": {"STR", "STA", "DEX", "AGI"}, "MANA": {"WIS", "INT"}, "AC": {"AGI"}, "ATK": {"STR"}, "DEX": {"DEX"},
    "HASTE": set(), "CHA": set(), "HPREG": set(), "MANAREG": set(), "ENDREG": set(), "DMG": set(), "SV": set(), "SV_FIRE": set(),
}


def everything_plain(value=200):
    """A plain item at least as good as any other on every stat that is not heroic."""
    return make_item("a", {"HEAD"}, stats={name: value for name in H.STAT_MENU})


def test_an_item_that_wins_only_on_its_heroic_stamina_is_kept_next_to_a_plain_item_with_more_stamina():
    p = TP.prof({"HP": 1})
    plain, heroic = make_item("a", {"HEAD"}, stats={"STA": 10}), make_item("b", {"HEAD"}, heroic={"STA": 5})
    report = prune_report([plain, heroic], p, 0, "stick", None, TP.OPT)
    assert [item.key for item in report.kept] == ["a", "b"] and not report.dropped
    assert "H:STA" in report.compared
    worse = make_item("b", {"HEAD"}, stats={"STA": 5})  # (the same without the heroic point: replaced, as it always was)
    assert prune_report([plain, worse], p, 0, "stick", None, TP.OPT).dropped == {("b", 0): ("dominated", ("a", 0))}


def test_an_item_with_more_of_every_heroic_stat_replaces_one_with_fewer_and_equal_items_keep_the_smaller_key():
    p = TP.prof({"HP": 1, "END": 1})
    high = make_item("a", {"HEAD"}, stats={"STA": 10}, heroic={"STA": 5, "STR": 3})
    low = make_item("b", {"HEAD"}, stats={"STA": 10}, heroic={"STA": 4, "STR": 3})
    twin = make_item("c", {"HEAD"}, stats={"STA": 10}, heroic={"STA": 5, "STR": 3})
    report = prune_report([low, high, twin], p, 0, "stick", None, TP.OPT)
    assert [item.key for item in report.kept] == ["a"]
    assert report.dropped == {("b", 0): ("dominated", ("a", 0)), ("c", 0): ("dominated", ("a", 0))}


@pytest.mark.parametrize("weight", sorted(HEROIC_WEIGHTS))
def test_each_weight_compares_exactly_the_heroic_stats_the_builder_reads(weight):
    assert {name.removeprefix("H:") for name in heroic_dimensions(TP.prof({weight: 1}), "stick")} == HEROIC_WEIGHTS[weight]


@pytest.mark.parametrize(("weight", "stat"), [(weight, stat) for weight, stats in sorted(HEROIC_WEIGHTS.items()) for stat in sorted(stats)])
def test_a_plain_item_never_replaces_an_item_whose_heroic_stat_the_profile_reads(weight, stat):
    p = TP.prof({weight: 1})
    heroic = make_item("b", {"HEAD"}, heroic={stat: 4})
    kept = prune([everything_plain(), heroic], p, 0, "stick", None, TP.OPT)
    assert [item.key for item in kept] == ["a", "b"], (weight, stat)


@pytest.mark.parametrize("weight", sorted(HEROIC_WEIGHTS))
def test_a_heroic_stat_that_nothing_in_the_profile_reads_is_not_compared_and_the_item_is_replaced(weight):
    unread = [stat for stat in H.HEROIC if stat not in HEROIC_WEIGHTS[weight]]
    p = TP.prof({weight: 1})
    pool = [everything_plain(), *(make_item(f"h{n}", {"HEAD"}, heroic={stat: 4}) for n, stat in enumerate(unread))]
    kept = prune(pool, p, 0, "stick", None, TP.OPT)
    assert [item.key for item in kept] == ["a"], weight


def test_the_dimensions_of_the_heroic_stats_are_part_of_the_report_only_when_a_pool_has_them():
    p = TP.prof({"HP": 1})
    plain = prune_report([make_item("a", {"HEAD"}, stats={"STA": 5})], p, 0, "stick", None, TP.OPT)
    assert plain.compared == scored_dimensions(p, "stick") and not any(name.startswith("H:") for name in plain.compared)
    assert prune_report([make_item("a", {"HEAD"}, heroic={"STA": 5})], p, 0, "stick", None, TP.OPT).compared == (*scored_dimensions(p, "stick"), "H:STA")


@pytest.mark.parametrize("weight", sorted(HEROIC_WEIGHTS))
def test_the_oracle_moves_with_a_heroic_stat_exactly_when_the_prune_compares_it(weight):
    p = TP.prof({weight: 1})
    compared = {name.removeprefix("H:") for name in heroic_dimensions(p, "stick")}
    for stat in H.HEROIC:
        kit = [None] * len(SLOT_INSTANCES)
        kit[SLOT_INSTANCES.index("HEAD")] = make_item("a", {"HEAD"}, stats={"AC": 10}, heroic={stat: 3})
        base = [None] * len(SLOT_INSTANCES)
        base[SLOT_INSTANCES.index("HEAD")] = make_item("a", {"HEAD"}, stats={"AC": 10})
        moved = evaluate(p, kit).F != evaluate(p, base).F
        assert moved == (stat in compared), (weight, stat)


def test_a_heroic_item_replaces_nothing_it_does_not_beat_and_the_pool_keeps_its_optimum():
    p = TP.prof({"HP": 1, "AC": 1, "END": 1})
    pool = [
        make_item("a", {"HEAD"}, stats={"AC": 30, "STA": 10}),
        make_item("b", {"HEAD"}, stats={"AC": 30, "STA": 9}, heroic={"STA": 2}),
        make_item("c", {"HEAD"}, stats={"AC": 10}, heroic={"AGI": 9}),
        make_item("d", {"HEAD"}, stats={"AC": 5, "STA": 1}),
    ]
    assert TP.agree(p, pool) == ["a", "b", "c"]


def test_a_pool_with_a_heroic_stat_is_refused_under_the_legacy_terms_as_the_builder_refuses_it_and_a_zero_entry_is_none():
    p = TP.prof({"HP": 1})
    options = BuildOptions(any_rule="explicit", haste_assumed=0, legacy=fm.LegacyTerms())
    pool = [make_item("a", {"HEAD"}, stats={"STA": 10}), make_item("b", {"HEAD"}, stats={"STA": 5}, heroic={"WIS": 5})]
    with pytest.raises(ValueError, match="heroic"):
        prune(pool, p, 0, "stick", None, options)
    with pytest.raises(ValueError, match="heroic"):
        build_milp(p, pool, "stick", None, options)
    zero = [pool[0], dataclasses.replace(make_item("b", {"HEAD"}, stats={"STA": 5}), heroic={"WIS": 0})]
    assert [item.key for item in prune(zero, p, 0, "stick", None, options)] == ["a"]  # (a zero entry is no heroic stat: the legacy terms take the pool, and the dominated item goes)
    assert [item.key for item in build_milp(p, zero, "stick", None, options).items] == ["a", "b"]


def test_a_negative_heroic_point_is_a_dimension_too_and_an_item_with_a_lower_one_is_replaced():
    p = TP.prof({"HP": 1})
    pool = [make_item("a", {"HEAD"}, stats={"STA": 10}, heroic={"STA": -1}), make_item("b", {"HEAD"}, stats={"STA": 10}, heroic={"STA": -3}), make_item("c", {"HEAD"}, stats={"STA": 9})]
    report = prune_report(pool, p, 0, "stick", None, TP.OPT)
    assert [item.key for item in report.kept] == ["a", "c"] and report.dropped == {("b", 0): ("dominated", ("a", 0))}  # (c has no heroic point, which is more than -1: a does not replace it)


def test_a_pool_of_items_made_by_at_tier_at_plus_11_prunes_exactly():
    """Vectors of ``at_tier`` at +11 under the live rules (the heroic points are a fifth of the untiered stats, so an item with more of a stat has more heroic points of it too): the pruned pool has the optimum of the full one
    under every weight on its own and under all of them together."""
    from trioforge import rules as rules_module
    from trioforge.model.items import at_tier

    live = rules_module.load()

    def record(key, slot, **stats):
        return {"key": key, "name": key, "slots": [slot], "classes": ["ALL"], "races": ["ALL"], "deity": None, "flags": [], "stats": stats, "sv": {}, "weight": 0.1, "item_type": None, "weapon": None}

    rows = [
        record("a1", "HEAD", STA=60, STR=30, AC=20), record("a2", "HEAD", STA=60, STR=30, AC=25, INT=-9), record("a3", "HEAD", STA=20, STR=50, DEX=40),
        record("b1", "CHEST", AGI=90, STA=10, WIS=44), record("b2", "CHEST", AGI=60, STA=30, WIS=44), record("b3", "CHEST", AGI=90, DEX=-12, INT=44),
        record("c1", "LEGS", WIS=100, INT=20), record("c2", "LEGS", WIS=60, INT=80, END=50), record("c3", "LEGS", STA=120, HP=100),
    ]
    pool = [at_tier(item, 11, live) for item in rows]
    for weights in ({"HP": 1.0}, {"END": 1.0}, {"MANA": 1.0}, {"AC": 1.0}, {"ATK": 1.0}, {"DEX": 1.0}, {"HP": 1.0, "MANA": 0.5, "END": 0.7, "AC": 1.0, "ATK": 1.0, "DEX": 0.5}):
        p = TP.prof(weights)
        kept = prune(pool, p, 11, "stick", None, TP.OPT)
        assert kept and TP.close(TP.optimum(p, pool), TP.optimum(p, kept)), weights


# ---- exactness on random pools ---------------------------------------------------------------------------------------------------


def with_heroic(inst, seed):
    """The pool of an instance of ``test_prune.case`` with heroic stats put on four items in ten, from a generator of its own."""
    draw = random.Random(seed + 11_000_003)
    items = []
    for item in inst.items:
        if draw.random() < 0.4:
            item = dataclasses.replace(item, heroic={stat: draw.randint(1, 20) for stat in draw.sample(H.HEROIC, draw.randint(1, 3))})
        items.append(item)
    inst.items = items
    return inst


def run_seed(seed, **kwargs):
    inst = with_heroic(TP.case(seed, **kwargs), seed)
    outcome = TP.compare(inst, explicit_haste=seed % 2 == 0)
    assert outcome.ok, f"seed {seed} ({inst.label}): {outcome.message}"
    return outcome


@settings(max_examples=200, deadline=None, derandomize=True, suppress_health_check=list(HealthCheck))
@given(seed=st.integers(0, 2**32 - 1))
def test_the_pruned_pool_with_heroic_items_has_the_optimum_of_the_full_pool_on_the_four_trio_types(seed):
    run_seed(seed)


@pytest.mark.parametrize("trio_index", range(len(TP.FOUR_TRIOS)))
def test_every_trio_type_with_heroic_items_agrees_on_a_fixed_set_of_seeds(trio_index):
    dropped = sum(run_seed(7000 + 4 * k + trio_index, trio_index=trio_index).dropped for k in range(40))
    assert dropped > 20  # (the pools do have things to drop, with heroic items among them)


@pytest.mark.parametrize("setup", ["1h-shield", "2h", "dw", "stick"])
def test_every_weapon_setup_with_heroic_items_agrees_on_a_fixed_set_of_seeds(setup):
    for k in range(40):
        run_seed(9000 + k, setup=setup)


@settings(max_examples=150, deadline=None, derandomize=True, suppress_health_check=list(HealthCheck))
@given(seed=st.integers(0, 2**32 - 1))
def test_the_exact_brute_force_maximum_is_the_same_before_and_after_pruning_with_heroic_items(seed):
    # fractions, no solver: every legal kit and buff set of a pool short enough to list
    inst = with_heroic(TP.case(seed, small=True), seed)
    inst.items = TP.eligible_independent(inst, inst.items)
    TP.shrink(inst)
    kept = prune(inst.items, inst.profile, 0, inst.setup, inst.buffset, TP.options_of(inst))
    before = H.Space(inst).best()[0]
    after = H.Space(dataclasses.replace(inst, items=kept)).best()[0]
    assert before == after, f"seed {seed} ({inst.label})"


@settings(max_examples=200, deadline=None, derandomize=True, suppress_health_check=list(HealthCheck))
@given(seed=st.integers(0, 2**32 - 1), more=st.integers(1, 9))
def test_the_value_never_falls_when_a_heroic_stat_of_a_worn_item_rises(seed, more):
    rng = random.Random(seed)
    inst = with_heroic(TP.case(seed), seed)
    kit = TP.random_kit(rng, inst.items)
    worn = [i for i, item in enumerate(kit) if item is not None]
    if not worn:
        return
    at = rng.choice(worn)
    stat = rng.choice(H.HEROIC)
    raised = list(kit)
    raised[at] = dataclasses.replace(kit[at], heroic={**kit[at].heroic, stat: kit[at].heroic.get(stat, 0) + more})
    buffs = H.eval_totals(inst.buffset, ()) if inst.buffset else None
    before = evaluate(inst.profile, kit, buffs, setup=inst.setup, haste_assumed=inst.haste_assumed).F
    after = evaluate(inst.profile, raised, buffs, setup=inst.setup, haste_assumed=inst.haste_assumed).F
    assert after >= before, (seed, stat, more)


# ---- the rule broken on purpose ------------------------------------------------------------------------------------------------------


def test_a_prune_that_ignores_the_heroic_stats_drops_the_item_that_wins_on_them_and_the_optimum_falls():
    pools = {  # (two hit-point pools of factor 1: ten stamina is 20 hit points, five heroic stamina are 50)
        "HP": (fm.PoolSpec("WAR", 0, 1), fm.PoolSpec("CLR", 0, 1), fm.PoolSpec("ENC", 0, 0)), "MANA": (),
        "END": (fm.PoolSpec("WAR", 0, 1), fm.PoolSpec("CLR", 0, 1), fm.PoolSpec("ENC", 0, 1)),
    }
    p = TP.prof({"HP": 1}, pools=pools)
    pool = [make_item("a", {"HEAD"}, stats={"STA": 10}), make_item("b", {"HEAD"}, heroic={"STA": 5})]
    assert [item.key for item in TP.run(p, pool)] == ["a", "b"]
    full = TP.optimum(p, pool)
    saved = prune_module._HEROIC_MUTATION
    prune_module._HEROIC_MUTATION = "ignore_heroic"
    try:
        kept = TP.run(p, pool)
    finally:
        prune_module._HEROIC_MUTATION = saved
    assert [item.key for item in kept] == ["a"] and not TP.close(full, TP.optimum(p, kept))
    assert prune_module.HEROIC_MUTATIONS == (None, "ignore_heroic") and prune_module._HEROIC_MUTATION is None
    assert "ignore_heroic" not in prune_module.MUTATIONS  # (kept apart, so that the suite of the plain rule does not run it)


def test_the_floor_of_the_matrix_has_not_a_column_for_a_pool_without_heroic_stats():
    p = TP.prof({"HP": 1, "END": 1, "AC": 1})
    pool = [make_item("a", {"HEAD"}, stats={"STA": 10}), make_item("b", {"HEAD"}, stats={"STA": 9})]
    assert fm.compile_profile(p) is not None
    report = prune_report(pool, p, 0, "stick", None, TP.OPT)
    assert report.compared == scored_dimensions(p, "stick")
