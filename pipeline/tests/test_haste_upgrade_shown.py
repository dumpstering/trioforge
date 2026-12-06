"""Upgrade under the rule ``haste.wear_best``: a step or a set is shown only if no kit of its program that adds nothing is worth as much as the best kit.

The program P of a step is the owned items and at most one addition (of a set, at most k); its bar B is the highest worn haste that any feasible kit of P counts, and F its best value. A kit meets the bar when it counts at least ``min(B, room)`` of worn
haste, ``room`` being what its own spell haste leaves under the cap. The step (the set) is **shown only if no kit of P that adds nothing is worth as much as F**: a kit that adds nothing and is worth F means that nothing needs to be acquired, whatever
the addition counts in haste. Otherwise nothing is shown (the path ends ``no-gain``, the set is the empty one with the kit of Equip now and a gain of 0). A shown step has the gain ``F - before`` of any sign, 0 included.

Every case is made by hand: the build is the Melee build with the options of the rule on, weights HP 1 only (HP 1 and HASTE 3 where a case says so), the cap 85 and the setup "stick"; the value of a kit above the naked character's is the HP of its items and of its
buffs (plus 3 x the haste counted where HASTE weighs 3). Each case gives the pool, the buffs, the bar and the answer as literals with the arithmetic in a comment, and runs with the plain solve and with the canonical one, which must give the same items and gains.
Notation in the comments: name(place, haste, HP).
"""

from __future__ import annotations

import dataclasses

import pytest

import haste_bar_helpers as hb
from solver_helpers import make_buff, make_buffset, make_item
from trioforge import upgrade as UP
from trioforge.model import formulas as fm
from trioforge.model.items import SLOT_INSTANCES
from trioforge.solver.model import BuildOptions
from trioforge.solver.solve import Solution

CANONICAL = pytest.mark.parametrize("canonical", [False, True], ids=["plain", "canonical"])
SETUP = "stick"
CAP = 85


def melee(**weights):
    return hb.Build(hb.profile(weights=weights or {"HP": 1}), "melee")


def item(key, place, haste=0, hp=0, **more):
    return make_item(key, {place}, haste=haste, stats={"HP": hp}, **more)


def ring(hp=100, key="own"):
    return item(key, "FINGER", 0, hp)


def spells(*buffs):
    """An optional buff set: ``buffs`` are ``(id, haste, HP)`` and exclude each other when there are two."""
    optional = [make_buff(bid, haste=haste, HP=hp) for bid, haste, hp in buffs]
    return make_buffset(optional=optional, conflicts=[(optional[0].id, optional[1].id)] if len(optional) == 2 else ())


def run_path(prof, owned, candidates, *, canonical, buffset=None, options=hb.ON, steps=3, **more):
    """``(steps, reason)`` of the farm path."""
    found = []
    generator = UP.farm_steps(prof, owned, candidates, SETUP, buffset, steps, options, canonical=canonical, **more)
    while True:
        try:
            found.append(next(generator))
        except StopIteration as stop:
            return found, stop.value


def run_set(prof, owned, candidates, k, *, canonical, buffset=None, options=hb.ON, **more):
    return UP.best_sets(prof, owned, candidates, k, SETUP, buffset, options, canonical=canonical, **more)


def haste_of(solution):
    """``(spell haste, worn haste counted)`` of a kit."""
    totals = solution.breakdown.totals["haste"]
    return int(totals["spell"]), int(totals["worn_counted"])


def meets(solution, bar):
    """Whether the kit counts at least ``min(bar, room)`` of worn haste, worked out here from the cap and the spell haste the kit counts."""
    spell, worn = haste_of(solution)
    return worn >= min(bar, max(0, CAP - spell))


def seen(step):
    spell, worn = haste_of(step.solution)
    return step.item.key, step.gain, step.solution.buffs, spell, worn


@pytest.fixture
def nones(monkeypatch):
    """The solves of the question "is there a kit that adds nothing and is worth as much?": ``(given_bar, status, F or None, options)`` of each."""
    seen_calls = []
    real = UP._none_scenario

    def spy(profile, pool, setup, buffset, options, **kwargs):
        found = real(profile, pool, setup, buffset, options, **kwargs)
        seen_calls.append((kwargs.get("given_bar"), found.solution.status, None if found.solution.kit is None else found.solution.breakdown.F, options))
        return found

    monkeypatch.setattr(UP, "_none_scenario", spy)
    return seen_calls


def nothing_shown(prof, owned, candidates, *, canonical, **more):
    steps, reason = run_path(prof, owned, candidates, canonical=canonical, **more)
    sets = [run_set(prof, owned, candidates, k, canonical=canonical, **{key: value for key, value in more.items() if key in ("buffset", "options")}) for k in (1, 2)]
    start = UP.equip_now(prof, owned, SETUP, more.get("buffset"), more.get("options", hb.ON), canonical=canonical)
    assert steps == [] and reason == "no-gain"
    for best in sets:
        assert best.acquisitions == () and best.gain == 0 and best.F == start.breakdown.F and best.status == "optimal" and best.label is None


# ---- C1 to C3: the owned kit, under a spell that fills the room, is worth as much as any addition: nothing is shown ----------------------------------------------------------------------------


@CANONICAL
def test_c1_a_spell_that_fills_the_cap_leaves_no_haste_to_wear_so_the_owned_kit_is_worth_the_best_kit_and_nothing_is_shown(canonical):
    # Owned ring(FINGER, 0, 100). An optional spell of 85 haste fills the cap: the room is 0 and a kit needs no worn haste. Candidates aacloak(BACK, 1, 0), zzbelt(WAIST, 51, 0). The bar of the program is 51 (no spell, the belt) but with the spell
    # the need is min(51, 0) = 0: the ring with the spell is a kit of the program that adds nothing, worth 100, and so is every kit with an addition (100 + 0). No kit that adds nothing is worth less than the best, so nothing is shown.
    # (The start commit showed "aacloak, 0" on the plain path and raised on the canonical one.)
    candidates = [item("aacloak", "BACK", 1), item("zzbelt", "WAIST", 51)]
    nothing_shown(melee(), {ring(): 1}, candidates, canonical=canonical, buffset=spells((900, 85, 0)))


@CANONICAL
def test_c2_two_equal_haste_items_under_a_spell_that_fills_the_cap_show_no_step(canonical):
    # As C1 with mmbelt(WAIST, 51, 0) and zzbelt(BACK, 51, 0): the spell of 85 makes the owned ring a kit of the program worth 100, as every kit with either belt is. No step. (The start commit's plain path gave zzbelt, the canonical one mmbelt.)
    candidates = [item("mmbelt", "WAIST", 51), item("zzbelt", "BACK", 51)]
    nothing_shown(melee(), {ring(): 1}, candidates, canonical=canonical, buffset=spells((900, 85, 0)))


@CANONICAL
def test_c3_an_archer_whose_owned_ear_counts_all_the_room_a_spell_leaves_shows_no_step(canonical):
    # The Archer (held by its build: any_rule "explicit", the option names "ranged"). Owned ear(EAR, 25, 100). An optional spell of 60 haste leaves a room of 85 - 60 = 25, which the ear counts in full: the ear and the spell are a kit of
    # the program (need min(51, 25) = 25) that adds nothing, worth 100. Candidates aacloak(BACK, 1, 0), zzbelt(WAIST, 51, 0): every kit with an addition is worth 100 too. No step. (The start commit's canonical path showed "zzbelt, 0".)
    archer = hb.Build(hb.profile(weights={"HP": 1}), "ranged")
    options = BuildOptions(any_rule="explicit", wear_best_haste=frozenset({"ranged"}))
    candidates = [item("aacloak", "BACK", 1), item("zzbelt", "WAIST", 51)]
    nothing_shown(archer, {item("ear", "EAR", 25, 100): 1}, candidates, canonical=canonical, buffset=spells((900, 60, 0)), options=options)


# ---- C4: a step that needs the spell to wear what the room leaves --------------------------------------------------------------------------------------------------------------------------------


def case_c4():
    # Owned ring(FINGER, 0, 100). An optional spell of 44 haste leaves a room of 85 - 44 = 41. Candidates aacloak(BACK, 41, 0), zzbelt(WAIST, 51, 0). The bar is 51 (the belt without the spell). The ring alone counts no worn haste: it is no kit of the program
    # (no spell lets it meet min(51, 41) = 41), so the step is shown: the cloak (or the belt) brings the haste the kit needs. Every kit of the program is worth 100: the gain is 0. The first of the equal additions by key is the cloak, and its kit takes the spell
    # (spell 44, worn 41 = min(51, 85 - 44)): without the spell the cloak counts 41 < min(51, 85) = 51 and is no kit of the program.
    return melee(), {ring(): 1}, [item("aacloak", "BACK", 41), item("zzbelt", "WAIST", 51)], spells((900, 44, 0))


@CANONICAL
def test_c4_the_step_is_the_cloak_with_a_gain_of_zero_and_the_spell_that_lets_it_meet_the_bar_and_the_question_has_no_kit(canonical, nones):
    prof, owned, candidates, buffset = case_c4()
    steps, reason = run_path(prof, owned, candidates, canonical=canonical, buffset=buffset, steps=1)
    assert [seen(step) for step in steps] == [("aacloak", 0, (900,), 44, 41)] and reason == "limit"
    assert meets(steps[0].solution, 51) and steps[0].solution.breakdown.totals["haste"]["worn_counted"] == min(51, CAP - 44)
    assert [(bar, status, value) for bar, status, value, _ in nones] == [(51, "infeasible", None)]  # (the owned items alone have no kit of the program: the question has no kit)


@CANONICAL
def test_c4_every_set_that_is_shown_wears_what_the_room_leaves(canonical):
    prof, owned, candidates, buffset = case_c4()
    for k in (1, 2):
        best = run_set(prof, owned, candidates, k, canonical=canonical, buffset=buffset)
        assert best.acquisitions != () and best.gain == 0 and meets(best.solution, 51)


def test_c4_the_check_sees_a_kit_that_the_solve_of_the_addition_alone_made_without_the_bar_of_the_step(monkeypatch):
    """With the bar dropped from the canonical solve of the addition alone, the kit has no spell and counts 41 < min(51, 85) = 51: the assertions of the case above would fail on it."""
    prof, owned, candidates, buffset = case_c4()
    real = UP._solved

    def without_the_bar(*args, **kwargs):
        if args[5] and kwargs.get("step_bar") is not None:  # (the canonical solves that are given a bar: the one of the addition alone)
            kwargs["step_bar"] = None
        return real(*args, **kwargs)

    monkeypatch.setattr(UP, "_solved", without_the_bar)
    steps, _ = run_path(prof, owned, candidates, canonical=True, buffset=buffset, steps=1)
    assert seen(steps[0]) == ("aacloak", 0, (), 0, 41) and not meets(steps[0].solution, 51)


# ---- C5 to C7: a conflicting spell that costs value ----------------------------------------------------------------------------------------------------------------------------------------------


def competing():
    """Haste 60 (900) or 40 more HP (901): they exclude each other."""
    return spells((900, 60, 0), (901, 0, 40))


@CANONICAL
def test_c5_a_belt_that_wears_the_bar_is_the_step_when_the_best_kit_that_adds_nothing_is_worth_40_less(canonical, nones):
    # Owned ear(EAR, 25, 0), ring(FINGER, 0, 100). Buffs: 900 haste 60 (room 25), 901 HP 40. Candidate peg(WAIST, 51, 0). Equip now: the ear counts 25 = H* of the owned items; ring + 901: 100 + 40 = 140 (before).
    # The program of the step has the bar 51. Best kit: ring + peg + 901 = 140 (gain 0), which counts 51. The kit before counts 25 < min(51, 85) = 51: no kit of the program. The kit that adds nothing must meet the bar too: with the spell 900 (room 25,
    # need 25) the ear does, so ring + ear + 900 = 100 = before - 40 < 140. The step is shown with a gain of 0, the buff 901 and a worn haste of 51.
    prof, owned, candidates = melee(), {item("ear", "EAR", 25): 1, ring(): 1}, [item("peg", "WAIST", 51)]
    steps, reason = run_path(prof, owned, candidates, canonical=canonical, buffset=competing())
    assert [seen(step) for step in steps] == [("peg", 0, (901,), 0, 51)] and reason == "no-gain"
    before = UP.equip_now(prof, owned, SETUP, competing(), hb.ON, canonical=canonical).breakdown.F
    assert hb.delta(prof, steps[0].solution, competing()) == 140
    assert [(bar, status, value - before) for bar, status, value, _ in nones] == [(51, "optimal", -40)]  # (Z = before - 40)
    best = run_set(prof, owned, candidates, 1, canonical=canonical, buffset=competing())
    assert [a.item.key for a in best.acquisitions] == ["peg"] and best.gain == 0 and best.solution.buffs == (901,)


@CANONICAL
@pytest.mark.parametrize(
    "hp, shown, gain",
    [
        (0, False, None),    # peg adds nothing: the best kit is ear + statbelt + 900 = 60, which adds nothing (peg + 901 is 0 + 40 = 40)
        (20, False, None),   # peg + 901 = 20 + 40 = 60 ties with the kit that adds nothing (60): Z = F = before - 40, nothing is shown (the start commit's canonical path showed -40)
        (30, True, -30),     # peg + 901 = 30 + 40 = 70 beats it: shown, 70 - 100 = -30
    ],
)
def test_c6_the_belt_is_shown_only_when_it_beats_the_best_kit_that_adds_nothing(canonical, hp, shown, gain):
    # Owned ear(EAR, 25, 0), statbelt(WAIST, 0, 60). The buffs of C5. Candidate peg(WAIST, 51, hp). Equip now: ear + statbelt + 901 = 60 + 40 = 100 (before; the ear counts 25 = H*). The bar of the program is 51. Kits of the program:
    # statbelt + ear + 900 (room 25, the ear counts 25): 60, adds nothing; peg + ear + 901: hp + 40 (the peg takes the waist of the statbelt) and counts 51.
    prof, owned, candidates = melee(), {item("ear", "EAR", 25): 1, item("statbelt", "WAIST", 0, 60): 1}, [item("peg", "WAIST", 51, hp)]
    steps, reason = run_path(prof, owned, candidates, canonical=canonical, buffset=competing(), steps=2)
    best = run_set(prof, owned, candidates, 1, canonical=canonical, buffset=competing())
    assert reason == "no-gain"
    if shown:
        assert [seen(step) for step in steps] == [("peg", gain, (901,), 0, 51)]
        assert [a.item.key for a in best.acquisitions] == ["peg"] and best.gain == gain
    else:
        assert steps == [] and best.acquisitions == () and best.gain == 0


@CANONICAL
def test_c7_of_two_belts_and_a_cloak_that_wear_the_bar_the_step_is_the_first_by_key(canonical):
    # Owned ear(EAR, 20, 0), ring(FINGER, 0, 100). The buffs of C5. Candidates zzbelt(WAIST, 51, 0), mmcloak(BACK, 51, 0), aacloak(BACK, 1, 0). Equip now: ring + 901 = 140 (the ear counts 20 = H*). The bar is 51: the ear (20) does not meet it
    # under either spell (900: room 25, need 25 > 20; none: 51), so no kit that adds nothing is a kit of the program. Kits with zzbelt or mmcloak: ring + 901 + 51 haste = 140, gain 0; aacloak counts 1: no kit. The step is mmcloak (key before zzbelt).
    prof, owned = melee(), {item("ear", "EAR", 20): 1, ring(): 1}
    candidates = [item("zzbelt", "WAIST", 51), item("mmcloak", "BACK", 51), item("aacloak", "BACK", 1)]
    steps, reason = run_path(prof, owned, candidates, canonical=canonical, buffset=competing(), steps=2)
    assert [seen(step) for step in steps] == [("mmcloak", 0, (901,), 0, 51)] and reason == "no-gain"
    best = run_set(prof, owned, candidates, 1, canonical=canonical, buffset=competing())
    assert [a.item.key for a in best.acquisitions] in (["mmcloak"], ["zzbelt"]) and best.gain == 0 and meets(best.solution, 51)  # (a set is any one of the equal additions)


# ---- C8 to C10: a step that adds nothing in value but is needed --------------------------------------------------------------------------------------------------------------------------------


@CANONICAL
def test_c8_with_no_spell_the_belt_is_the_step_with_a_gain_of_zero_and_then_the_path_ends(canonical, nones):
    # Owned ring(FINGER, 0, 100), no buffs. Candidates aacloak(BACK, 41, 0), zzbelt(WAIST, 51, 0). The bar is 51 and the ring counts 0: no kit that adds nothing is a kit of the program (the question has no kit). The step is the belt (the cloak counts 41 < 51),
    # worth 100 as the ring is, a gain of 0. Then the owned items hold the bar and the cloak adds nothing: the path ends. (Unchanged from before.)
    prof, owned = melee(), {ring(): 1}
    candidates = [item("aacloak", "BACK", 41), item("zzbelt", "WAIST", 51)]
    steps, reason = run_path(prof, owned, candidates, canonical=canonical)
    assert [seen(step) for step in steps] == [("zzbelt", 0, (), 0, 51)] and reason == "no-gain"
    assert [(bar, status) for bar, status, _, _ in nones] == [(51, "infeasible")]  # (one question, at the first step: at the second the kit before meets the bar and nothing is asked)


@CANONICAL
def test_c9_a_belt_that_costs_value_and_brings_the_haste_is_shown_as_a_loss_and_not_at_all_with_the_rule_off(canonical):
    # Weights HP 1 and HASTE 3. Owned cloak(BACK, 46, 100), statbelt(WAIST, 0, 60). Candidate peg(WAIST, 51, 0). Equip now: 100 + 60 + 3 x 46 = 298. The bar is 51: peg replaces the statbelt in the waist: 100 + 153 = 253, and no kit of the owned
    # items counts 51: the step is shown with a gain of 253 - 298 = -45 (3 x 5 - 60); a set of one addition is the same. With the rule off the best kit is Equip now's (298): no step, the empty set.
    prof, owned, candidates = melee(HP=1, HASTE=3), {item("cloak", "BACK", 46, 100): 1, item("statbelt", "WAIST", 0, 60): 1}, [item("peg", "WAIST", 51)]
    steps, reason = run_path(prof, owned, candidates, canonical=canonical)
    assert [(step.item.key, step.gain) for step in steps] == [("peg", -45)] and reason == "no-gain"
    best = run_set(prof, owned, candidates, 1, canonical=canonical)
    assert [a.item.key for a in best.acquisitions] == ["peg"] and best.gain == -45
    free_steps, free_reason = run_path(prof, owned, candidates, canonical=canonical, options=hb.OFF)
    free = run_set(prof, owned, candidates, 1, canonical=canonical, options=hb.OFF)
    assert free_steps == [] and free_reason == "no-gain" and free.acquisitions == () and free.gain == 0


@CANONICAL
def test_c10_when_no_spell_lets_the_owned_belt_meet_the_bar_the_cloak_is_the_step_with_a_gain_of_zero(canonical, nones):
    # Spells 900 (haste 40) and 901 (haste 15), exclusive. Owned belt(WAIST, 26, 100). Candidate cloak(BACK, 51, 0). The bar is 51 (the cloak, no spell, or with 901: room 70). The belt counts 26: it meets none of min(51, 85) = 51 (no spell),
    # min(51, 45) = 45 (900) and min(51, 70) = 51 (901), so the question has no kit. Cloak + belt are worth 100 as the belt is: the step is the cloak with a gain of 0.
    prof, owned = melee(), {item("belt", "WAIST", 26, 100): 1}
    steps, reason = run_path(prof, owned, [item("cloak", "BACK", 51)], canonical=canonical, buffset=spells((900, 40, 0), (901, 15, 0)))
    assert [(step.item.key, step.gain) for step in steps] == [("cloak", 0)] and reason == "no-gain" and meets(steps[0].solution, 51)
    assert [(bar, status) for bar, status, _, _ in nones] == [(51, "infeasible")]


# ---- what is asked, and what is not --------------------------------------------------------------------------------------------------------------------------------------------------------------


@CANONICAL
def test_a_step_that_gains_is_shown_with_no_further_solve(canonical, nones):
    # Owned ring(FINGER, 0, 100). Candidate cloak(BACK, 0, 50): gain 50 > 0 and the bar (0: no haste in the pool) is not below that of the step before (0): shown, nothing asked (shortcut 1, on the plain path and on the canonical one).
    steps, reason = run_path(melee(), {ring(): 1}, [item("cloak", "BACK", 0, 50)], canonical=canonical)
    assert [(step.item.key, step.gain) for step in steps] == [("cloak", 50)] and reason == "no-gain" and nones == []
    best = run_set(melee(), {ring(): 1}, [item("cloak", "BACK", 0, 50)], 1, canonical=canonical)
    assert best.gain == 50 and nones == []


@CANONICAL
def test_a_set_of_two_additions_that_gain_together_is_shown_with_both_and_their_total_gain(canonical, nones):
    # Owned ring(FINGER, 0, 100). Candidates cloak(BACK, 0, 50) and gloves(HANDS, 0, 30), in two different places: the best set of two is both, worth 100 + 50 + 30 = 180, a gain of 50 + 30 = 80 (the best of one is the cloak alone: 50). The acquisitions are in the order of
    # their idents. The gain is above 0 and the bar is 0: shown with no further solve.
    candidates = [item("cloak", "BACK", 0, 50), item("gloves", "HANDS", 0, 30)]
    start = UP.equip_now(melee(), {ring(): 1}, SETUP, None, hb.ON, canonical=canonical).breakdown.F
    two = run_set(melee(), {ring(): 1}, candidates, 2, canonical=canonical)
    assert [a.item.key for a in two.acquisitions] == ["cloak", "gloves"] and two.gain == 80 and two.F == start + 80 and two.status == "optimal" and two.label is None
    one = run_set(melee(), {ring(): 1}, candidates, 1, canonical=canonical)
    assert [a.item.key for a in one.acquisitions] == ["cloak"] and one.gain == 50 and nones == []


@CANONICAL
def test_a_step_that_is_an_upgrade_of_an_owned_item_and_the_first_of_two_equal_additions_is_that_upgrade_with_the_look_not_stubbed(canonical, monkeypatch):
    # Owned abelt(WAIST, 51, 0) at +0. Candidates abelt at +4 (an upgrade of the owned copy: HP 10) and zzbelt(BACK, 51, 10): two additions worth 100 + ... = 10 more each (the haste does not add: the kit counts 51 either way), a gain of 10 each. The first by key is the upgrade, and the
    # plain solve gives zzbelt, so the look runs (here for real: it is only watched) and the step is the upgrade of the owned copy, a gain of 10, with its kit worn. (The canonical solve gives the first of the equal kits by key, the upgrade, at once: there is nothing earlier to look for.)
    prof, owned, candidates, _ = case_equal_belts()
    real, asked = UP._look_scenario, []

    def watched(profile, pool, setup, buffset, options, **kwargs):
        found = real(profile, pool, setup, buffset, options, **kwargs)
        asked.append((kwargs.get("given_bar"), found.solution.status))
        return found

    monkeypatch.setattr(UP, "_look_scenario", watched)
    steps, reason = run_path(prof, owned, candidates, canonical=canonical, steps=1)
    assert bool(asked) is (not canonical) and all(bar == 51 and status == "optimal" for bar, status in asked)  # (the look ran on the plain path, held to the bar of the step's program, and found a kit)
    (step,) = steps
    assert (step.item.key, step.item.tier, step.kind, step.source_tier, step.gain, reason) == ("abelt", 4, "upgrade", 0, 10, "limit")
    assert [i.key for i in step.solution.kit if i is not None] == ["abelt"] and step.solution.status == "optimal"


def test_with_the_rule_off_a_gain_of_exactly_zero_is_no_step_and_no_set(nones):
    # Owned ring(FINGER, 0, 100), weights HP 1. Candidate belt(WAIST, 51, 0): its haste is not scored with the rule off, so the best kit is worth 100 as the owned kit is: a gain of exactly 0 is no step (the path ends) and the set is the empty one with a gain of 0,
    # and nothing is asked. (With the rule on the same belt is a step with a gain of 0: C8.)
    for canonical in (False, True):
        steps, reason = run_path(melee(), {ring(): 1}, [item("belt", "WAIST", 51, 0)], canonical=canonical, options=hb.OFF)
        assert steps == [] and reason == "no-gain"
        for k in (1, 2):
            best = run_set(melee(), {ring(): 1}, [item("belt", "WAIST", 51, 0)], k, canonical=canonical, options=hb.OFF)
            assert best.acquisitions == () and best.gain == 0 and best.F == UP.equip_now(melee(), {ring(): 1}, SETUP, None, hb.OFF, canonical=canonical).breakdown.F and best.status == "optimal"
    assert nones == []


@pytest.fixture
def decisions(monkeypatch):
    """What ``_shown`` answered, in order: True, False or None."""
    answered = []
    real = UP._shown

    def spy(*args, **kwargs):
        answered.append(real(*args, **kwargs))
        return answered[-1]

    monkeypatch.setattr(UP, "_shown", spy)
    return answered


def test_a_step_that_changes_nothing_when_the_kit_before_meets_the_bar_is_not_shown_with_no_further_solve(nones, decisions):
    # Owned belt(WAIST, 51, 0), ring(FINGER, 0, 100): the kit counts 51, the bar of the program (51). Candidate aacloak(BACK, 51, 0): the best kit wears it (it counts 51 too and adds no value, so it ties with the owned kit), a gain of 0; the kit before
    # meets the bar: it is itself a kit of the program that adds nothing and is worth as much. Not shown, and nothing is asked.
    owned = {item("belt", "WAIST", 51): 1, ring(): 1}
    candidates = [item("aacloak", "BACK", 51)]
    assert run_path(melee(), owned, candidates, canonical=False) == ([], "no-gain") and decisions == [False] and nones == []
    assert run_set(melee(), owned, candidates, 1, canonical=False).acquisitions == () and decisions == [False, False] and nones == []


def test_the_question_is_the_same_program_with_every_candidate_held_at_none_under_the_bar_of_the_step(nones):
    # C8 again: the one question is asked on the pool of the step with the candidates at none (a count of 0 each, none of them new), under the bar 51, once.
    candidates = [item("aacloak", "BACK", 41), item("zzbelt", "WAIST", 51)]
    run_path(melee(), {ring(): 1}, candidates, canonical=False)
    (bar, status, _, options), = nones
    assert bar == 51 and status == "infeasible"
    assert options.owned_caps == {"aacloak@0": 0, "own@0": 1, "zzbelt@0": 0} and options.new_keys == frozenset() and not options.upgrades


@CANONICAL
def test_with_the_rule_off_nothing_is_asked_and_a_step_is_a_step_when_it_gains(canonical, nones):
    # C9 with the rule off: no step. With a gain (a pair of gloves of 50 HP): shown. No question in either.
    owned = {item("cloak", "BACK", 46, 100): 1, item("statbelt", "WAIST", 0, 60): 1}
    assert run_path(melee(HP=1, HASTE=3), owned, [item("peg", "WAIST", 51)], canonical=canonical, options=hb.OFF) == ([], "no-gain")
    steps, _ = run_path(melee(HP=1, HASTE=3), owned, [item("gloves", "HANDS", 0, 50)], canonical=canonical, options=hb.OFF)
    assert [(step.item.key, step.gain) for step in steps] == [("gloves", 50)] and nones == []


@CANONICAL
def test_a_step_with_a_gain_whose_bar_is_below_the_bar_of_the_step_before_is_asked_about(canonical, nones, monkeypatch):
    """The shortcut "the gain is above 0" holds when the bar of the step is at least the bar of the step before: the kits that add nothing are then kits of the step before, which the best kit of that step beat. A bar below it goes to the question.
    (No consistent pool lowers the bar from one step to the next, so it is made by hand here: the bar of the second step is lowered from 51 to 41 on the same pool, and the question is asked once, under that bar, and answered by a kit of the owned items.)"""
    # Owned ring(FINGER, 0, 100). Candidates zzbelt(WAIST, 51, 0), aacloak(BACK, 0, 10). Step 1: the bar is 51, the kit must wear the belt: 100, a gain of 0 (the question has no kit: shown). Step 2: ring + belt + cloak = 110, a gain of 10; with the bar 41 the owned
    # kit (ring + belt, 100) is a kit of the program that adds nothing, worth 100 < 110: shown.
    owned = {ring(): 1}
    candidates = [item("zzbelt", "WAIST", 51), item("aacloak", "BACK", 0, 10)]
    real = UP._best_additions
    calls = []

    def lowered(*args, **kwargs):
        solution, plan, pool, bar = real(*args, **kwargs)
        calls.append(bar)
        return solution, plan, pool, (41 if len(calls) == 2 else bar)

    monkeypatch.setattr(UP, "_best_additions", lowered)
    steps, _ = run_path(melee(), owned, candidates, canonical=canonical)
    assert [(step.item.key, step.gain) for step in steps] == [("zzbelt", 0), ("aacloak", 10)] and calls[:2] == [51, 51]  # (a third program offers a copy of the cloak, which adds nothing: the path ends)
    assert [(bar, status) for bar, status, _, _ in nones] == [(51, "infeasible"), (41, "optimal")]


# ---- a deadline ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------


class Clock:
    def __init__(self):
        self.now = 1.0

    def __call__(self):
        return self.now


def c9_case():
    return melee(HP=1, HASTE=3), {item("cloak", "BACK", 46, 100): 1, item("statbelt", "WAIST", 0, 60): 1}, [item("peg", "WAIST", 51)]


@CANONICAL
def test_c11_a_stopped_solve_whose_incumbent_loses_50_while_the_kit_before_meets_the_bar_is_not_found_in_time_with_the_rule_on_as_with_it_off(canonical, monkeypatch):
    # Owned PegBelt(WAIST, 51, 100), OwnRing(FINGER, 0, 100) (Equip now counts 51: it meets every bar), candidate BadCloak(BACK, 0, 50). The solve of the step is stubbed to end on its time with an incumbent that wears the belt and the cloak and not the ring:
    # 100 + 50 + 3 x 51 against 100 + 100 + 3 x 51 before: a gain of -50. The kit before meets the bar, so a kit that adds nothing is worth more than the incumbent and the step is not shown: the time does not let the solve say that nothing is
    # better, so it is "not found in time", as with the rule off. (The start commit showed the incumbent as a loss of 50 when the rule was on.)
    prof = melee(HP=1, HASTE=3)
    peg, own, cloak = item("PegBelt", "WAIST", 51, 100), ring(100, "OwnRing"), item("BadCloak", "BACK", 0, 50)
    owned, candidates = {peg: 1, own: 1}, [cloak]
    baseline = UP.equip_now(prof, owned, SETUP, None, hb.ON, canonical=False)
    kit = [None] * len(SLOT_INSTANCES)
    kit[SLOT_INSTANCES.index("WAIST")], kit[SLOT_INSTANCES.index("BACK")] = peg, cloak
    breakdown = fm.evaluate_truthful(prof, kit, None, setup=SETUP)
    stopped = Solution("time_limit", float(breakdown.F), tuple(kit), (), 0.5, 10, float(breakdown.F), breakdown)
    assert breakdown.F - baseline.breakdown.F == -50
    real = UP.solve_scenario

    def stub(profile, pool, setup, buffset, options, **kwargs):
        found = real(profile, pool, setup, buffset, options, **kwargs)
        return found if options.max_new is None else dataclasses.replace(found, solution=stopped)

    monkeypatch.setattr(UP, "solve_scenario", stub)
    for options in (hb.ON, hb.OFF):
        steps, reason = run_path(prof, owned, candidates, canonical=canonical, options=options, steps=2, baseline=baseline, deadline=100.0, clock=Clock())
        best = run_set(prof, owned, candidates, 1, canonical=canonical, options=options, baseline=baseline, deadline=100.0, clock=Clock())
        assert [(s.item, s.F, s.gain, s.status, s.label) for s in steps] == [(None, None, None, "time_limit", "not found in time")] and reason == "time"
        assert (best.acquisitions, best.F, best.gain, best.status, best.label) == ((), None, None, "time_limit", "not found in time")


def case_c5():
    """The case of C5: the question of the step has a kit (the ear and the spell 900, worth before - 40), so a stop on its time can leave it an unproven kit."""
    return melee(), {item("ear", "EAR", 25): 1, ring(): 1}, [item("peg", "WAIST", 51)], competing()


def case_c9():
    """The case of C9: the owned items alone have no kit of the program, so the question has none (it is made to end on its time with none, or is not begun)."""
    return (*c9_case(), None)


WHERE = pytest.mark.parametrize(
    "where, case",
    [
        ("before the question", case_c9),
        ("inside the question, with a kit that is not proven", case_c5),
        ("inside the question, with no kit", case_c9),
    ],
)


def run_out(monkeypatch, where, clock):
    """Make the time of ``clock`` run out at ``where`` (the deadline is 100 and the clock reads 1): when the solve of the step is done, or when the question has been solved and is made to end on its time (with its incumbent, or with none)."""
    real_scenario, real_none = UP.solve_scenario, UP._none_scenario

    def after_the_solve_of_the_step(profile, pool, setup, buffset, options, **kwargs):
        found = real_scenario(profile, pool, setup, buffset, options, **kwargs)
        if where == "before the question" and options.max_new is not None:
            clock.now = 1000.0
        return found

    def stopped_question(profile, pool, setup, buffset, options, **kwargs):
        found = real_none(profile, pool, setup, buffset, options, **kwargs)
        clock.now = 1000.0
        if where.endswith("no kit"):
            return dataclasses.replace(found, solution=Solution("time_limit", None, None, (), None, 0))
        assert found.solution.kit is not None and found.solution.status == "optimal"  # (the question has a kit before it is made not proven: a stop that leaves an unproven kit is not a stop that leaves none)
        return dataclasses.replace(found, solution=dataclasses.replace(found.solution, status="time_limit"))

    monkeypatch.setattr(UP, "solve_scenario", after_the_solve_of_the_step)
    if where != "before the question":
        monkeypatch.setattr(UP, "_none_scenario", stopped_question)


@CANONICAL
@WHERE
def test_c12_a_deadline_that_runs_out_before_or_inside_the_question_ends_the_path_with_a_step_not_found_and_raises_nothing(canonical, where, case, monkeypatch, nones):
    # (a step whose question is asked: in C9 the kit before counts 46 < 51 and the step loses 45; in C5 the kit before counts 25 < 51 and the step gains 0. In C5 the question has a kit, worth before - 40 < the step's value, so a code that took the unproven kit
    # for an answer would show the step: the step is "not found in time" because the kit was not proven.)
    prof, owned, candidates, buffset = case()
    clock = Clock()
    baseline = UP.equip_now(prof, owned, SETUP, buffset, hb.ON, canonical=canonical)
    run_out(monkeypatch, where, clock)
    steps, reason = run_path(prof, owned, candidates, canonical=canonical, buffset=buffset, baseline=baseline, deadline=100.0, clock=clock)
    assert [(s.item, s.F, s.gain, s.status, s.label) for s in steps] == [(None, None, None, "time_limit", "not found in time")] and reason == "time"
    assert (nones == []) == (where == "before the question")  # (with no time left the question is not begun)


@CANONICAL
@WHERE
def test_c12_the_best_set_is_not_found_in_time_when_the_deadline_runs_out_before_or_inside_the_question(canonical, where, case, monkeypatch):
    prof, owned, candidates, buffset = case()
    clock = Clock()
    baseline = UP.equip_now(prof, owned, SETUP, buffset, hb.ON, canonical=canonical)
    run_out(monkeypatch, where, clock)
    best = run_set(prof, owned, candidates, 1, canonical=canonical, buffset=buffset, baseline=baseline, deadline=100.0, clock=clock)
    assert (best.acquisitions, best.F, best.gain, best.status, best.label) == ((), None, None, "time_limit", "not found in time")


def case_equal_belts():
    # Owned the belt "abelt"(WAIST, 51, 0) at +0; candidates abelt at +4 (an upgrade: HP 10) and zzbelt(BACK, 51, 10): equal additions worth 10 each. The first by key is abelt@4 and the plain solve gives zzbelt, so the look runs.
    owned = {make_item("abelt", {"WAIST"}, haste=51, tier=0): 1}
    return melee(HP=1, HASTE=3), owned, [make_item("abelt", {"WAIST"}, haste=51, stats={"HP": 10}, tier=4), item("zzbelt", "BACK", 51, 10)], None


@pytest.mark.parametrize("case, canonical", [(case_equal_belts, False), (case_c4, True)], ids=["equal belts, plain", "C4, canonical"])
def test_a_deadline_that_runs_out_inside_the_look_for_an_earlier_equal_addition_ends_the_path_without_error_and_keeps_the_step(case, canonical, monkeypatch):
    # The solve of the look is stubbed to end on its time with no kit: the step that was proven the best stays (it is a step) and the path ends "time". (Each case is one where the solve of the step gives an addition that is not the first of the equal ones.)
    prof, owned, candidates, buffset = case()
    real, asked = UP._look_scenario, []

    def stopped(profile, pool, setup, buffset, options, **kwargs):
        asked.append(kwargs.get("given_bar"))
        found = real(profile, pool, setup, buffset, options, **kwargs)
        return dataclasses.replace(found, solution=Solution("time_limit", None, None, (), None, 0))

    monkeypatch.setattr(UP, "_look_scenario", stopped)
    steps, reason = run_path(prof, owned, candidates, canonical=canonical, buffset=buffset, deadline=100.0, clock=Clock(), steps=2)
    assert asked != [] and len(steps) == 1 and steps[0].status == "optimal" and steps[0].label is None and reason == "time"


# ---- a look that finds a kit that adds nothing cannot happen after a shown step -----------------------------------------------------------------------------------------------------------------


def test_a_look_whose_kit_worth_the_step_adds_nothing_is_an_error_for_a_shown_step_has_no_such_kit(monkeypatch):
    """The look runs only for a shown step, so every kit of its program worth the step's value adds exactly one item. A look that returns a kit of that value that adds nothing is a fault of the program, and it is raised (it was returned in silence)."""
    prof, owned, candidates = melee(), {ring(): 1}, [item("aacloak", "BACK", 41), item("zzbelt", "WAIST", 51)]
    real = UP._look_scenario

    def owned_only(profile, pool, setup, buffset, options, **kwargs):
        kwargs.pop("given_bar", None)
        return real(profile, pool, setup, buffset, dataclasses.replace(options, max_new=0), **kwargs)  # (the kit of the owned items alone, worth the step's value since the gain is 0)

    monkeypatch.setattr(UP, "_look_scenario", owned_only)
    with pytest.raises(RuntimeError, match="adds nothing"):
        run_path(prof, owned, candidates, canonical=False)


def test_with_the_rule_off_the_decision_is_a_gain_above_zero_and_nothing_is_solved(nones):
    # The decision as a function of the values: the rule off shows a step when it gains and never otherwise (a gain of exactly 0 is no step), whatever the kit before counts, and solves nothing.
    prof, owned = melee(), {item("belt", "WAIST", 51): 1, ring(): 1}
    session = UP._base_options(hb.OFF)
    solution, plan, pool, bar = UP._best_additions(prof, UP._Owned(owned), [item("aacloak", "BACK", 51)], SETUP, None, session, 1, False, True)
    best = solution.breakdown.F
    for before, shown in ((best - 1, True), (best, False), (best + 1, False)):
        assert UP._shown(prof, plan, pool, SETUP, None, session, 1, solution, before, solution, bar, 0, None) is shown
    assert nones == []
    held = UP._base_options(hb.ON)  # (the same values with the rule on: a gain above 0 is shown by the first shortcut, a gain of 0 by the kit before, which meets the bar, is not, and nothing is solved)
    solution, plan, pool, bar = UP._best_additions(prof, UP._Owned(owned), [item("aacloak", "BACK", 51)], SETUP, None, held, 1, False, True)
    assert [UP._shown(prof, plan, pool, SETUP, None, held, 1, solution, before, solution, bar, 0, None) for before in (best - 1, best)] == [True, False] and nones == []
