"""The backstab weapon: a constraint of the model that no weight is behind (``BuildOptions.backstab``).

A Rogue's Backstab needs a piercing weapon, and the game asks for it in the primary hand, the secondary hand or an Any place. The page lets a visitor ask for it:

* ``None`` (the default): no requirement, the model is what it always was (the precomputed answers, and every parity fixture, are for it);
* ``"any"``: the kit holds at least one piercing weapon in the main hand, the off hand or an Any place (one row: the sum of the piercer columns of those groups is at least 1);
* ``"main"``: the main hand holds a piercing weapon (the same row over the piercer columns of the PRIMARY group alone).

A piercing weapon is a weapon whose skill is exactly "Piercing" or "1H Piercing" and that a Rogue can use (``weapons.is_piercer``): "2H Piercing" is not one, a bow never counts, and a piercer that only another class of the trio can
wield does not help, since Backstab is the Rogue's. The value formula is untouched (the constraint has no weight): only the kits that may be chosen change.

The evidence: the predicate and the option; the rows of the model; the exact maximum over every legal kit that meets the requirement (the brute force of ``solver_helpers`` and ``trioforge.export.brute``, which share no line with the
builder) against the model's optimum, for both words, in every setup and with the truthful solve of the haste; a requirement that no kit can meet is said, and not ignored; and the pruning keeps what the requirement needs (the
pruned and the full pool agree, under the requirement, on random pools).

Every name here is invented.
"""

from __future__ import annotations

import dataclasses
import random
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

import frozen
import solver_helpers as H
from backstab_helpers import best_where, groups_of_kit, independent_is_piercer, meets, piercerize, stab_instance, with_piercers
from solver_helpers import make_item
from trioforge.classes import CLASS_CODES
from trioforge.export import brute, fixture_cases, fixtures, milp_json
from trioforge.model import weapons as wp
from trioforge.model.formulas import evaluate
from trioforge.model.items import SLOT_INSTANCES, WeaponVec
from trioforge.model.profile import Profile
from trioforge.solver._highs import solve_milp
from trioforge.solver.haste import solve_scenario
from trioforge.solver.model import BuildOptions, LevelPrograms, NoPiercerError, build_milp
from trioforge.solver.prune import prune, prune_report

NO_ROGUE = frozenset(CLASS_CODES) - {"ROG"}
DAGGER = WeaponVec("1H Piercing", 12, 21, None, False)
SWORD = WeaponVec("1H Slashing", 20, 30, None, False)
TRIO = ("WAR", "MNK", "ROG")


@pytest.fixture(autouse=True)
def the_instances_are_of_the_frozen_level_50_world():
    """The random instances of the brute force are made from the rules and client tables of a root, which these tests (level 50, the numbers of the frozen world) name here: the frozen root."""
    with brute.tables_root(frozen.ROOT):
        yield


def piercer(key="dag", slots=("PRIMARY", "SECONDARY"), skill="1H Piercing", classes=None, stats=None, **more):
    return make_item(key, slots, weapon=WeaponVec(skill, 12, 21, None, skill.startswith("2H")), classes=classes, stats=stats or {"HP": 10}, **more)


def sword(key="swd", slots=("PRIMARY", "SECONDARY"), stats=None, **more):
    return make_item(key, slots, weapon=SWORD, stats=stats or {"HP": 100}, **more)


# ---- the predicate ----------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("skill", "expected"),
    [("Piercing", True), ("1H Piercing", True), ("2H Piercing", False), ("1H Slashing", False), ("1H Blunt", False), ("Archery", False), ("Throwing", False), ("Hand to Hand", False), ("piercing", False), ("Piercing ", False), (None, False)],
)
def test_a_piercing_weapon_is_one_whose_skill_is_exactly_piercing_or_one_h_piercing(skill, expected):
    assert wp.is_piercer(make_item("a", {"PRIMARY"}, weapon=WeaponVec(skill, 10, 20, None, False))) is expected


def test_an_item_with_no_weapon_is_no_piercer():
    assert wp.is_piercer(make_item("a", {"HEAD"})) is False
    assert wp.is_piercer(make_item("a", {"SECONDARY"}, shield=True)) is False


def test_a_piercer_has_to_be_usable_by_a_rogue_because_the_backstab_is_the_rogues():
    assert wp.is_piercer(piercer(classes=None)) is True  # (every class: the catalog's ALL)
    assert wp.is_piercer(piercer(classes={"ROG", "BRD"})) is True
    assert wp.is_piercer(piercer(classes={"BRD", "WAR"})) is False  # (a piercer only a Bard and a Warrior can wield)
    assert wp.is_piercer(piercer(classes=NO_ROGUE)) is False
    assert wp.BACKSTAB_CLASS == "ROG"


def test_all_in_a_catalog_item_means_every_class_and_so_a_rogue(tmp_path):
    from trioforge.model.items import at_tier
    from trioforge.rules import load

    rules = load()
    record = {
        "key": "w1", "name": "x", "slots": ["PRIMARY"], "classes": ["ALL"], "deity": None, "flags": [], "stats": {}, "sv": {}, "weight": 1.0,
        "weapon": {"skill": "1H Piercing", "dmg": 10, "delay": 20, "bonus": None},
    }
    assert wp.is_piercer(at_tier(record, 0, rules)) is True
    assert wp.is_piercer(at_tier({**record, "classes": ["WAR"]}, 0, rules)) is False
    assert wp.is_piercer(at_tier({**record, "weapon": {**record["weapon"], "dmg": None}}, 0, rules)) is False  # (an item with no damage on its page has no weapon in the model)


def test_the_two_words_and_the_places_they_count_in():
    assert wp.BACKSTAB_MODES == ("any", "main")
    assert wp.backstab_groups("any") == ("PRIMARY", "SECONDARY", "ANY")
    assert wp.backstab_groups("main") == ("PRIMARY",)
    assert "RANGE" not in wp.backstab_groups("any")  # (the place of a bow never counts)
    for bad in ("", "ANY", "off", None, True, 1):
        with pytest.raises(ValueError):
            wp.backstab_groups(bad)


# ---- the option -------------------------------------------------------------------------------------------------------


def test_the_option_is_none_any_or_main_and_nothing_else():
    assert BuildOptions().backstab is None
    assert BuildOptions(backstab="any").backstab == "any" and BuildOptions(backstab="main").backstab == "main"
    for bad in ("", "ANY", "off", True, False, 1, ["any"]):
        with pytest.raises(ValueError, match="backstab"):
            BuildOptions(backstab=bad)


# ---- the rows ---------------------------------------------------------------------------------------------------------


def pool():
    return [
        piercer("dag", ("PRIMARY", "SECONDARY")),
        piercer("stab", ("PRIMARY",), skill="Piercing"),
        piercer("lance", ("PRIMARY",), skill="2H Piercing"),
        piercer("shiv", ("PRIMARY", "SECONDARY"), classes=NO_ROGUE),
        sword("swd"),
        make_item("any1", {"ANY"}, stats={"HP": 5}),
        piercer("hid", ("ANY",)),
        make_item("cap", {"HEAD"}, stats={"HP": 30}),
    ]


def milp_for(backstab, setup="stick", items=None, **more):
    profile = H.make_profile(TRIO, "HUM", {"HP": 1.0, "DMG": 50.0, "HASTE": 1.0})
    return build_milp(profile, pool() if items is None else items, setup, None, BuildOptions(any_rule="explicit", haste_assumed=0, backstab=backstab, **more))


def row_of(milp, name):
    at = milp.row_names.index(name)
    start, end = milp.A.start[at], milp.A.start[at + 1]
    return {milp.names[int(c)]: float(v) for c, v in zip(milp.A.index[start:end], milp.A.value[start:end])}, milp.row_lb[at], milp.row_ub[at]


SAMPLE = Path(__file__).resolve().parent.parent.parent / "fixtures" / "parity"  # (the committed parity sample: written by the code before the requirement existed, and not touched by it)


def sample_cases():
    manifest = fixtures.read_document(SAMPLE / "manifest.json")
    docs = [fixtures.read_document(SAMPLE / entry["path"]) for entry in manifest["files"]]
    return [doc for doc in docs if doc.get("kind") == "case"]


def test_with_no_requirement_the_model_has_no_such_row_and_is_the_one_the_committed_parity_sample_holds_to_the_last_digit():
    """The guarantee that a visitor who asks for no requirement gets what the page always gave: every model the sample holds (written before the requirement existed) is built again from its case, with the options it
    was made with (none of which says a word of the backstab), and the two are the same under the parity rules. A model with a stab row, or a note of a requirement in it, would fail here."""
    checked = 0
    for case in sample_cases():
        for number, solve in enumerate(case["solves"]):
            built = fixtures.build_solve(case, number, frozen.rules())
            assert not any(name.startswith("stab.") for name in built.row_names), (case["id"], number)
            assert "backstab" not in milp_json.to_dict(built)["info"], (case["id"], number)
            assert milp_json.compare(milp_json.to_dict(built), solve["model"]) == [], (case["id"], number)
            checked += 1
    assert checked >= 100, checked


def test_any_is_one_row_the_piercers_of_the_two_hands_and_the_any_places_at_least_one():
    milp = milp_for("any")
    terms, lb, ub = row_of(milp, "stab.any")
    assert (lb, ub) == (1.0, float("inf"))
    # the piercers a Rogue can use: dag and stab (the hands), hid (an Any place); the 2H Piercing lance, the shiv of the other classes and the sword are not
    assert set(terms) == {"n[PRIMARY|dag]", "n[SECONDARY|dag]", "n[PRIMARY|stab]", "n[ANY|hid]"} and set(terms.values()) == {1.0}
    assert sum(name.startswith("stab.") for name in milp.row_names) == 1


def test_main_is_the_same_row_over_the_piercers_of_the_primary_hand_alone():
    terms, lb, ub = row_of(milp_for("main"), "stab.main")
    assert (lb, ub) == (1.0, float("inf"))
    assert set(terms) == {"n[PRIMARY|dag]", "n[PRIMARY|stab]"}


def test_the_row_comes_after_the_rows_of_the_places_the_lore_items_and_the_two_hander_and_before_the_owned_item_rows():
    milp = milp_for("any", items=[*pool(), piercer("lore", ("PRIMARY", "SECONDARY"), lore=True), sword("big", ("PRIMARY",))], owned_caps={"swd@0": 1})
    names = milp.row_names
    at = names.index("stab.any")
    assert all(names.index(n) < at for n in names if n.startswith(("group.", "lore.")) or n == "two_hander")
    assert all(names.index(n) > at for n in names if n.startswith("own."))
    assert any(n.startswith("own.") for n in names)


def test_a_piercer_in_the_range_place_never_counts_and_a_bow_is_no_piercer():
    items = [piercer("dag", ("PRIMARY", "RANGE")), make_item("bow", {"RANGE"}, weapon=WeaponVec("Archery", 20, 30, None, False))]
    terms, *_ = row_of(milp_for("any", items=items), "stab.any")
    assert set(terms) == {"n[PRIMARY|dag]"}


def test_a_piercer_of_the_off_hand_counts_for_any_and_not_for_main():
    items = [piercer("dag", ("SECONDARY",)), sword("swd", ("PRIMARY",))]
    assert set(row_of(milp_for("any", items=items), "stab.any")[0]) == {"n[SECONDARY|dag]"}
    with pytest.raises(NoPiercerError):
        milp_for("main", items=items)


def test_the_rows_are_in_the_programs_of_every_haste_level_too():
    profile = H.make_profile(TRIO, "HUM", {"HP": 1.0, "DMG": 50.0, "HASTE": 2.0})
    items = [piercer("dag", ("PRIMARY", "SECONDARY"), haste=30), piercer("pk", ("PRIMARY",), skill="Piercing", haste=10), sword("swd", haste=20), make_item("h", {"HEAD"}, haste=15)]
    levels = LevelPrograms(profile, items, "dw", None, BuildOptions(any_rule="explicit", backstab="main"))
    assert len(levels.levels) > 2
    for level in levels.levels:
        program = levels.program_for(level)
        assert row_of(program, "stab.main")[0].keys() == {"n[PRIMARY|dag]", "n[PRIMARY|pk]"}
        assert program.options.backstab == "main"


# ---- a requirement that no kit can meet is said --------------------------------------------------------------------------


def test_a_pool_with_no_piercer_a_rogue_can_use_has_no_model_for_the_requirement():
    for items in ([sword("swd"), make_item("cap", {"HEAD"})], [piercer("shiv", classes=NO_ROGUE)], [piercer("lance", ("PRIMARY",), skill="2H Piercing")], []):
        for word in ("any", "main"):
            with pytest.raises(NoPiercerError, match="piercing weapon"):
                milp_for(word, items=items)
    assert issubclass(NoPiercerError, ValueError)


def test_the_two_hander_setup_has_no_main_hand_a_piercer_can_stand_in_but_an_any_place_can_hold_one():
    items = [sword("axe", ("PRIMARY",)), make_item("axe2", {"PRIMARY"}, weapon=WeaponVec("2H Slashing", 40, 60, None, True)), piercer("hid", ("ANY",))]
    with pytest.raises(NoPiercerError):
        milp_for("main", "2h", items=items)
    terms, *_ = row_of(milp_for("any", "2h", items=items), "stab.any")
    assert set(terms) == {"n[ANY|hid]"}
    # and the one-hander in the primary hand of the same pool is no column of the two-hander setup
    items = [piercer("dag", ("PRIMARY",)), make_item("axe2", {"PRIMARY"}, weapon=WeaponVec("2H Slashing", 40, 60, None, True))]
    with pytest.raises(NoPiercerError):
        milp_for("main", "2h", items=items)
    with pytest.raises(NoPiercerError):
        milp_for("any", "2h", items=items)


def test_the_shield_setup_has_a_main_hand_for_a_piercer_and_an_off_hand_for_a_shield_alone():
    items = [piercer("dag", ("PRIMARY", "SECONDARY")), make_item("shld", {"SECONDARY"}, shield=True, stats={"AC": 10})]
    assert set(row_of(milp_for("main", "1h-shield", items=items), "stab.main")[0]) == {"n[PRIMARY|dag]"}
    assert set(row_of(milp_for("any", "1h-shield", items=items), "stab.any")[0]) == {"n[PRIMARY|dag]"}  # (the off hand takes a shield only)


def test_the_bow_setup_has_stat_stick_hands_so_a_piercer_can_stand_in_the_main_hand():
    items = [piercer("dag", ("PRIMARY", "SECONDARY")), make_item("bow", {"RANGE"}, weapon=WeaponVec("Archery", 20, 30, None, False))]
    milp = milp_for("main", "ranged", items=items)
    assert set(row_of(milp, "stab.main")[0]) == {"n[PRIMARY|dag]"}
    assert "range.bow" in milp.row_names
    result = solve_milp(milp)
    assert result.status == "optimal"
    groups = milp.decode(result.x).groups
    assert [item.key for item in groups["PRIMARY"]] == ["dag"] and [item.key for item in groups["RANGE"]] == ["bow"]


# ---- the optimum is the best of the kits that meet the requirement ------------------------------------------------------
# (the brute force of ``trioforge.export.brute`` lists every legal kit and every legal buff set and values them with the exact evaluator; its rules of legality are written out again and share no line with the builder)


def check(inst, mode):
    """Solve with the requirement and compare with the brute force over the kits that meet it. Returns (met, bound): whether any legal kit meets the requirement, and whether it costs anything."""
    space = brute.Space(inst)
    free, _, _ = space.best()
    want = best_where(space, mode)
    options = BuildOptions(backstab=mode, **inst.options_kwargs())
    try:
        milp = build_milp(inst.profile, inst.items, inst.setup, inst.buffset, options)
    except NoPiercerError:
        assert want is None, (inst.label, mode)  # (the pool has no piercer that can stand where the requirement counts: no legal kit meets it either)
        return False, False
    assert want is not None, (inst.label, mode)  # (and where the model has such a column, some legal kit does hold one)
    result = solve_milp(milp)
    assert result.status == "optimal", (inst.label, mode, result.status)
    decoded = milp.decode(result.x)
    assert meets(decoded.groups, mode), (inst.label, mode)
    kit = brute.kit_from_groups(decoded.groups)
    exact = evaluate(inst.profile, kit, brute.eval_totals(inst.buffset, decoded.buffs) if inst.buffset else None, setup=inst.setup, haste_assumed=inst.haste_assumed, procs=inst.procs).F
    scale = max(Fraction(1), abs(want))
    assert abs(exact - want) <= scale / 10**9, (inst.label, mode, float(exact), float(want))
    assert abs(milp.const + result.objective - float(exact)) <= 1e-9 * float(scale)
    return True, free > want


@pytest.mark.parametrize("mode", ["any", "main"])
def test_the_optimum_is_the_best_of_the_kits_that_meet_the_requirement_on_random_instances(mode):
    met = bound = 0
    for seed in range(90):
        ok, binds = check(stab_instance(random.Random(61000 + seed)), mode)
        met += ok
        bound += binds
    assert met >= 30, met  # (most instances have a piercer a Rogue can use where the requirement wants it)
    assert bound >= 8, bound  # (and the requirement does cost something in a good many of them: the check can see the row)


@pytest.mark.parametrize("setup", ["1h-shield", "2h", "dw", "stick"])
@pytest.mark.parametrize("mode", ["any", "main"])
def test_every_setup_agrees_with_the_brute_force_under_the_requirement(setup, mode):
    met = 0
    for seed in range(40):
        ok, _ = check(stab_instance(random.Random(62000 + seed), setup=setup), mode)
        met += ok
    if setup == "2h" and mode == "main":
        assert met == 0  # (the main hand of the two-hander setup holds a two-hander: a piercer of "Piercing" or "1H Piercing" is a one-hander)
    else:
        assert met >= 5, (setup, mode, met)


@pytest.mark.parametrize("mode", ["any", "main"])
def test_the_bow_setup_agrees_with_the_brute_force_under_the_requirement(mode):
    met = 0
    for seed in range(30):
        rng = random.Random(63000 + seed)
        ok, _ = check(with_piercers(rng, piercerize(rng, brute.ranged_instance(rng, trio_index=rng.choice((0, 4))))), mode)
        met += ok
    assert met >= 8, met


@pytest.mark.parametrize("mode", ["any", "main"])
def test_the_truthful_solve_of_the_haste_agrees_too_and_every_level_has_the_row(mode):
    met = 0
    for seed in range(16):
        rng = random.Random(64000 + seed)
        inst = with_piercers(rng, piercerize(rng, brute.truthful_instance(rng, trio_index=(0, 4)[seed % 2])))
        space = brute.Space(inst)
        want = best_where(space, mode)
        options = BuildOptions(any_rule=inst.any_rule, procs=inst.procs, backstab=mode)
        try:
            answer = solve_scenario(inst.profile, inst.items, inst.setup, inst.buffset, options)
        except NoPiercerError:
            assert want is None
            continue
        assert want is not None
        met += 1
        assert answer.solution.status == "optimal"
        assert meets(groups_of_kit(answer.solution.kit), mode)
        assert abs(answer.solution.breakdown.F - want) <= max(Fraction(1), abs(want)) / 10**9, (seed, mode, float(answer.solution.breakdown.F), float(want))
    assert met >= 5, met


# ---- the pruning keeps what the requirement needs -----------------------------------------------------------------------


def test_a_piercer_that_a_plain_item_beats_in_every_scored_dimension_is_dropped_for_no_requirement_and_kept_for_it():
    profile = H.make_profile(TRIO, "HUM", {"HP": 1.0})
    items = [sword("swd", stats={"HP": 100}), piercer("dag", stats={"HP": 10})]
    options = BuildOptions(any_rule="explicit", haste_assumed=0)
    assert [i.key for i in prune(items, profile, 0, "stick", None, options)] == ["swd"]
    for mode in ("any", "main"):
        kept = prune(items, profile, 0, "stick", None, dataclasses.replace(options, backstab=mode))
        assert [i.key for i in kept] == ["dag", "swd"], mode
        report = prune_report(items, profile, 0, "stick", None, dataclasses.replace(options, backstab=mode))
        assert "STAB" in report.compared
    assert "STAB" not in prune_report(items, profile, 0, "stick", None, options).compared


def test_only_a_piercer_that_stands_where_the_requirement_counts_is_kept_for_it():
    profile = H.make_profile(TRIO, "HUM", {"HP": 1.0})
    options = BuildOptions(any_rule="explicit", haste_assumed=0)
    items = [sword("swd", ("PRIMARY", "SECONDARY"), stats={"HP": 100}), piercer("dag", ("PRIMARY", "SECONDARY"), stats={"HP": 10}), piercer("lance", ("PRIMARY",), skill="2H Piercing", stats={"HP": 5}), piercer("shiv", classes=NO_ROGUE, stats={"HP": 6})]
    for mode in ("any", "main"):
        kept = [i.key for i in prune(items, profile, 0, "dw", None, dataclasses.replace(options, backstab=mode))]
        assert "dag" in kept and "lance" not in kept and "shiv" not in kept, (mode, kept)


def test_the_pruned_pool_and_the_full_pool_agree_under_the_requirement_on_random_pools():
    """The proof of exactness extended: replace a dropped item by the kept one that dominates it (it is a piercer where the dropped item was, and fits every place the dropped one fits)."""
    checked = dropped_piercers = 0
    for seed in range(120):
        rng = random.Random(65000 + seed)
        inst = stab_instance(rng, setup=rng.choice(("1h-shield", "2h", "dw", "stick", None)))
        # twins that a plain item or a worse piercer can replace, so that the pruning has piercers to drop
        extra = []
        for item in inst.items:
            if independent_is_piercer(item) and rng.random() < 0.6:
                extra.append(dataclasses.replace(item, key=f"{item.key}x", name=f"{item.key}x", stats={k: v - 1 for k, v in item.stats.items() if v > 1}))
        inst = dataclasses.replace(inst, items=[*inst.items, *extra])
        for mode in ("any", "main"):
            options = BuildOptions(backstab=mode, **inst.options_kwargs())
            try:
                full = build_milp(inst.profile, inst.items, inst.setup, inst.buffset, options)
            except NoPiercerError:
                kept = prune(inst.items, inst.profile, 0, inst.setup, inst.buffset, options)
                assert not any(independent_is_piercer(i) and any(brute.fits(i, g, inst.setup, inst.any_rule) for g in wp.backstab_groups(mode)) for i in kept)
                continue
            kept = prune(inst.items, inst.profile, 0, inst.setup, inst.buffset, options)
            dropped_piercers += sum(1 for i in inst.items if independent_is_piercer(i) and i not in kept)
            small = build_milp(inst.profile, kept, inst.setup, inst.buffset, options)  # (a NoPiercerError here would be the pruning's fault)
            a, b = solve_milp(full), solve_milp(small)
            assert a.status == b.status, (seed, mode, a.status, b.status)
            if a.status == "optimal":
                assert abs((full.const + a.objective) - (small.const + b.objective)) <= 1e-9 * max(1.0, abs(full.const + a.objective)), (seed, mode)
            checked += 1
    assert checked >= 100 and dropped_piercers >= 20, (checked, dropped_piercers)


def test_with_no_requirement_the_pruning_is_the_one_the_committed_parity_sample_holds():
    """The same guarantee for the pruning: every pool the sample records (the pool of each solve, before and after, with the options it was made with) is pruned again, and the kept items are the recorded ones, with no
    dimension of the backstab compared."""
    checked = dropped = 0
    for case in sample_cases():
        for solve in case["solves"]:
            record = solve["prune"]
            if record is None:
                continue
            items = fixtures.load_items(case, frozen.rules())
            options = fixture_cases.options_from_json(record["options"])
            assert options.backstab is None
            report = prune_report(
                [items[name] for name in record["input"]], Profile.from_dict(case["inputs"]["profile"]), record["tier"], case["inputs"]["setup"],
                fixture_cases.buffset_from_doc(case["inputs"]["buffset"]), options, owned=record["owned"],
            )  # fmt: skip
            assert fixture_cases.idents(report.kept) == record["kept"], case["id"]
            assert "STAB" not in report.compared, case["id"]
            dropped += len(record["input"]) - len(record["kept"])
            checked += 1
    assert checked >= 5 and dropped >= 1000, (checked, dropped)


# ---- the canonical placement keeps the requirement ----------------------------------------------------------------------
# (the solver finds the items, and a rule that looks at the items alone then decides where each stands: a piercer that is worth the same in the other hand, or in a place that does not count, must not be moved there)


def solved(items, mode, setup="stick", weights=None, canonical=True, **more):
    from trioforge.solver.solve import solve, solve_canonical

    profile = H.make_profile(TRIO, "HUM", weights or {"HP": 1.0})
    milp = build_milp(profile, items, setup, None, BuildOptions(any_rule="explicit", haste_assumed=0, backstab=mode, **more))
    return (solve_canonical if canonical else solve)(milp), milp


def worn(solution):
    return {group: [item.key for item in placed] for group, placed in groups_of_kit(solution.kit).items()}


def test_the_main_hand_keeps_the_piercer_when_a_sword_that_sorts_first_is_worth_the_same_in_it():
    items = [sword("asw", stats={"HP": 100}), piercer("zdag", stats={"HP": 10})]
    for canonical in (False, True):
        solution, _ = solved(items, "main", canonical=canonical)
        assert worn(solution)["PRIMARY"] == ["zdag"], canonical  # (the order of the keys would put the sword first)
        assert worn(solution)["SECONDARY"] == ["asw"]


def test_a_piercer_of_an_any_place_stays_there_when_the_rule_would_move_it_to_a_place_that_does_not_count():
    items = [sword("asw", ("PRIMARY",), stats={"HP": 100}), piercer("zdag", ("PRIMARY", "WAIST", "ANY"), stats={"HP": 10}, lore=True), make_item("cap", {"HEAD"}, stats={"HP": 7})]
    solution, milp = solved(items, "any")
    placed = worn(solution)
    assert placed["PRIMARY"] == ["asw"] and placed.get("ANY") == ["zdag"] and "WAIST" not in placed
    # with no requirement the same pool places the piercer by the rule (the earliest group of the slot order that has a column for it: the waist)
    plain, _ = solved(items, None)
    assert worn(plain).get("WAIST") == ["zdag"] and "ANY" not in worn(plain)


def test_an_any_place_piercer_is_the_first_by_key_that_can_stand_there_with_the_rest_still_placed():
    items = [
        sword("asw", ("PRIMARY",), stats={"HP": 100}), piercer("zdag", ("PRIMARY", "WAIST", "ANY"), stats={"HP": 10}, lore=True), piercer("ydag", ("PRIMARY", "WAIST", "ANY"), stats={"HP": 10}, lore=True),
        make_item("any1", {"ANY"}, stats={"HP": 5}),
    ]
    solution, _ = solved(items, "any")
    # the piercers are worth the same in either place, so the rule pins the first of them by key (ydag) in an Any place, and the others stand by the rule (any1 has the Any place that is left, zdag the waist)
    assert worn(solution) == {"PRIMARY": ["asw"], "WAIST": ["zdag"], "ANY": ["any1", "ydag"]}


@pytest.mark.parametrize("mode", ["any", "main"])
def test_the_canonical_kit_meets_the_requirement_on_random_instances_and_is_worth_what_the_brute_force_says(mode):
    from trioforge.solver.solve import solve_canonical

    met = moved = 0
    for seed in range(70):
        inst = stab_instance(random.Random(67000 + seed))
        space = brute.Space(inst)
        want = best_where(space, mode)
        try:
            milp = build_milp(inst.profile, inst.items, inst.setup, inst.buffset, BuildOptions(backstab=mode, **inst.options_kwargs()))
        except NoPiercerError:
            continue
        solution = solve_canonical(milp)
        assert solution.status == "optimal"
        assert meets(groups_of_kit(solution.kit), mode), (seed, mode)
        assert abs(solution.breakdown.F - want) <= max(Fraction(1), abs(want)) / 10**9
        met += 1
    assert met >= 25, met


def test_a_kit_the_placement_lost_the_requirement_of_is_refused():
    from trioforge.solver.solve import PlacementError, _check_requirement  # noqa: PLC2701

    kit = [None] * 22
    with pytest.raises(PlacementError, match="piercing"):
        _check_requirement("main", tuple(kit))


# ---- the parity file ----------------------------------------------------------------------------------------------------


def test_the_parity_file_is_the_one_python_makes_now_and_it_holds_the_requirement_at_work():
    """``fixtures/backstab/parity.json`` is what ``backstab_fixture`` makes (a change of the model shows here until it is written again), and its cases are the ones that can see the row: most of them cost something, some have no model."""
    import json

    import backstab_fixture

    committed = backstab_fixture.FIXTURE.read_text(encoding="utf-8")
    assert committed == backstab_fixture.text()
    document = json.loads(committed)
    assert document["constants"] == {
        "skills": list(wp.PIERCING_SKILLS), "class": wp.BACKSTAB_CLASS, "modes": list(wp.BACKSTAB_MODES),
        "groups": {mode: list(wp.backstab_groups(mode)) for mode in wp.BACKSTAB_MODES},
    }  # fmt: skip
    cases = document["cases"]
    refused = [case for case in cases if "refused" in case]
    held = [case for case in cases if "refused" not in case]
    assert len(held) >= 30 and len(refused) >= 3
    assert sum(case["free_F"] != case["F"] for case in held) >= 28  # (the requirement costs something in nearly every case)
    assert {case["mode"] for case in held} == {"any", "main"}
    assert {case["inputs"]["setup"] for case in held} >= {"dw", "1h-shield", "2h", "stick", "ranged"}
    assert sum(case["haste"] is not None for case in held) >= 8  # (truthful instances: the program of the level that won)
    assert all(f"stab.{case['mode']}" in case["model"]["row_names"] and case["model"]["info"]["backstab"] == case["mode"] for case in held)
    assert all(len(case["kept"]) <= len(case["pool"]) and "STAB" in case["compared"] for case in held)
    assert any(len(case["kept"]) < len(case["pool"]) for case in held)


# ---- the setups whose main hand no piercer can stand in -------------------------------------------------------------------


def catalog_vecs():
    """Every item of the committed catalog that has a weapon in the model, at +0 (the items a pool is made of)."""
    import json

    from trioforge.model.items import at_tier
    from trioforge.model.tables import REPO
    from trioforge.rules import load

    rules = load()
    document = json.loads((REPO / "derived" / "catalog.json").read_text(encoding="utf-8"))
    return [vec for vec in (at_tier(item, 0, rules) for item in document["items"]) if vec.weapon is not None]


def test_a_piercer_the_backstab_counts_is_never_a_two_hander_over_the_committed_catalog():
    """A requirement for a piercer in the main hand can never be met where the main hand takes two-handers alone: held on the catalog, not assumed."""
    vecs = catalog_vecs()
    piercers = [vec for vec in vecs if wp.is_piercer(vec)]
    assert len(piercers) > 200 and any(vec.weapon.two_handed for vec in vecs)  # (the catalog has both kinds, so the check can see a two-hander)
    assert not [vec.key for vec in piercers if vec.weapon.two_handed]
    assert not [vec.key for vec in vecs if vec.weapon.skill == "2H Piercing" and wp.is_piercer(vec)]


def test_the_setups_with_a_two_hander_in_the_main_hand_are_the_ones_where_a_one_hander_cannot_stand_there():
    one_hander = piercer("dag", ("PRIMARY", "SECONDARY"))
    refusing = {setup for setup in wp.SETUPS if not wp.allowed_in_hand(one_hander, "primary", setup)}
    assert refusing == set(wp.TWO_HANDER_MAIN_SETUPS) == {"2h"}
    two_hander = make_item("big", {"PRIMARY"}, weapon=WeaponVec("2H Slashing", 40, 60, None, True))
    assert wp.allowed_in_hand(two_hander, "primary", "2h")  # (what the main hand of that setup does take)


def test_a_model_for_main_in_such_a_setup_has_no_kit_over_a_catalog_pool_with_piercers():
    items = [vec for vec in catalog_vecs() if "ROG" in vec.classes][:400]
    assert any(wp.is_piercer(vec) for vec in items)
    profile = H.make_profile(TRIO, "HUM", {"HP": 1.0})
    for setup in wp.TWO_HANDER_MAIN_SETUPS:
        with pytest.raises(NoPiercerError):
            build_milp(profile, items, setup, None, BuildOptions(backstab="main"))


# ---- the three rules that say what a piercer is ------------------------------------------------------------------------------


def test_the_three_piercer_rules_agree_on_every_item_of_the_committed_catalog_as_the_item_table_writes_it():
    """The model reads an item at a tier (``weapons.is_piercer``), the build reads a record of the item table (``site.data.is_rogue_piercer``: the line under the kit of a shard and of the page) and the page code reads
    a record of the table that the optimizer's answer is made from (``ui/weights.js`` ``isRoguePiercer``, run here by Node): one rule, held on the whole catalog and on the shape of the table, with the items that the
    rule's corners are made of: a piercer with no damage on its page, a shield, a two-hander of piercing, a piercer no Rogue can use."""
    import json
    import subprocess

    from test_site_build import need_node
    from trioforge.export import browser
    from trioforge.model.items import at_tier
    from trioforge.model.tables import REPO
    from trioforge.rules import load
    from trioforge.site import data

    need_node()
    rules = load()
    catalog = json.loads((REPO / "derived" / "catalog.json").read_text(encoding="utf-8"))
    table = browser.items(catalog, rules)
    defaults = table["defaults"]
    records = {browser.record_key(record): record for record in table["items"]}
    by_key = {item["key"]: item for item in catalog["items"]}
    keys = sorted(set(records) & set(by_key))
    assert len(keys) > 6000
    model = {key: wp.is_piercer(at_tier(by_key[key], 0, rules)) for key in keys}
    site = {key: data.is_rogue_piercer(records[key], defaults) for key in keys}
    script = (
        "import { isRoguePiercer } from %s;\n"
        "const records = JSON.parse(await new Promise((done) => { let text = ''; process.stdin.on('data', (chunk) => { text += chunk; }); process.stdin.on('end', () => done(text)); }));\n"
        "process.stdout.write(JSON.stringify(records.map((record) => isRoguePiercer(record))));\n"
    ) % json.dumps((REPO / "pipeline" / "trioforge" / "site" / "static" / "ui" / "weights.js").as_uri())
    ran = subprocess.run(
        ["node", "--input-type=module", "-e", script], input=json.dumps([records[key] for key in keys]), capture_output=True, text=True, timeout=120, check=True, cwd=REPO,
    )
    page = dict(zip(keys, json.loads(ran.stdout), strict=True))
    assert model == site == page
    assert sum(model.values()) > 200  # (the catalog's piercers a Rogue can use)
    # the corners, by name of what they are, so that the agreement is not an empty one
    assert "w73494" in by_key and by_key["w73494"]["weapon"]["skill"] == "1H Piercing" and by_key["w73494"]["weapon"]["dmg"] is None  # (a piercer whose page lists no damage)
    shields = [key for key in keys if (by_key[key].get("item_type") or "").lower() == "shield"]
    two_handed = [key for key in keys if (by_key[key]["weapon"] or {}).get("skill") == "2H Piercing"]
    foreign = [key for key in keys if (by_key[key]["weapon"] or {}).get("skill") in wp.PIERCING_SKILLS and "ALL" not in by_key[key]["classes"] and "ROG" not in by_key[key]["classes"]]
    assert shields and two_handed and len(foreign) > 50
    for key in ["w73494", *shields, *two_handed, *foreign]:
        assert not (model[key] or site[key] or page[key]), key


def test_two_copies_of_one_piercer_in_the_any_places_and_none_in_a_hand_keep_one_in_an_any_place_with_the_rooms_counted_right():
    """The solver wears two copies of a non-Lore piercer that stands in no hand: for "any" one of them must stay in an Any place, and the place it takes is one the other copy cannot have (tests-js/backstab.test.mjs holds the same two cases)."""
    from trioforge.solver.solve import place_canonically

    # (1) the piercer fits the Any places alone: the solver's kit has both copies there, and so has the canonical one
    only_any = [sword("asw", ("PRIMARY",), stats={"HP": 100}), piercer("dag", ("ANY",), stats={"HP": 10})]
    solution, _ = solved(only_any, "any")
    assert worn(solution) == {"PRIMARY": ["asw"], "ANY": ["dag", "dag"]}
    # (2) it fits the waist too, where the rule would put a copy first: one copy is pinned in an Any place, the other goes by the rule to the waist, and the two Any places are counted (the pinned one takes one)
    waist = [sword("asw", ("PRIMARY",), stats={"HP": 100}), piercer("dag", ("WAIST", "ANY"), stats={"HP": 10})]
    solution, milp = solved(waist, "any")
    assert meets(groups_of_kit(solution.kit), "any")
    assert sorted(item.key for placed in groups_of_kit(solution.kit).values() for item in placed) == ["asw", "dag", "dag", "dag"]  # (the waist and both Any places hold a copy, none in a hand)
    # the placement itself, on an arrangement of two copies in the Any places (the model has a waist column for the piercer, so the rule can move a copy there)
    items = {item.key: item for item in milp.items}
    placed = place_canonically(milp, {"PRIMARY": [items["asw"]], "ANY": [items["dag"], items["dag"]]}, ())
    assert {group: [item.key for item in there] for group, there in placed.items()} == {"PRIMARY": ["asw"], "WAIST": ["dag"], "ANY": ["dag"]}
    # (an arrangement with the piercer only in the waist is moved to an Any place, one copy: the other stays by the rule)
    placed = place_canonically(milp, {"PRIMARY": [items["asw"]], "WAIST": [items["dag"]]}, ())
    assert {group: [item.key for item in there] for group, there in placed.items()} == {"PRIMARY": ["asw"], "ANY": ["dag"]}
