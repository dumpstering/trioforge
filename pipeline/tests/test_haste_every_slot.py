"""Every slot under the rule ``haste.wear_best``: which swaps say that they do not wear the best haste the visitor owns.

Every slot values each swap of a given kit as it is (the rule does not hold a kit that is only valued), against an Equip now that is held to the rule. So for a build the rule holds, a swap that takes off the haste item can
show a gain, and that gain is not a better kit of the program of the owned items: the swapped kit wears less haste than Equip now's does. ``every_slot`` marks such a swap (``Swap.below_haste``) when it is given the bar of
Equip now (``bar``: the H* of Equip now's program, from the same solve that made Equip now: ``equip_now_and_bar``): the swapped kit counts less worn haste than ``min(bar, room)``, ``room`` being what its own spell haste
leaves under the cap. Nothing is solved for the mark, and no value, order or swap changes.

Every case is made by hand: the Melee build with the options of the rule on, weights HP 1 only, the cap 85 and the setup "stick". The owned items are a haste item (hasty, 30 haste, no HP), two earrings (ear_a 100 HP, ear_b
300 HP) and a ring (ring_a, 100 HP); so the bar of Equip now is 30, and Equip now wears hasty in one ear and ear_b in the other. The candidates are an earring worth more than any (ear_c, 500 HP), an earring with more haste
than the bar (hasty2, 50 haste) and a ring (ring_b, 400 HP).
"""

from __future__ import annotations

import dataclasses

import pytest

import haste_bar_helpers as hb
from solver_helpers import eval_totals, make_buff, make_buffset, make_item
from trioforge import upgrade as UP
from trioforge.model import formulas as fm
from trioforge.model.items import SLOT_INSTANCES
from trioforge.solver.model import BuildOptions, best_worn_haste
from trioforge.solver.solve import Solution

SETUP = "stick"
CAP = 85
BAR = 30


def item(key, place, haste=0, hp=0):
    return make_item(key, {place}, haste=haste, stats={"HP": hp})


HASTY, EAR_A, EAR_B, RING_A = item("hasty", "EAR", 30), item("ear_a", "EAR", 0, 100), item("ear_b", "EAR", 0, 300), item("ring_a", "FINGER", 0, 100)
EAR_C, HASTY2, RING_B = item("ear_c", "EAR", 0, 500), item("hasty2", "EAR", 50), item("ring_b", "FINGER", 0, 400)
OWNED = {HASTY: 1, EAR_A: 1, EAR_B: 1, RING_A: 1}
CANDIDATES = [EAR_C, HASTY2, RING_B]


def melee(role="melee"):
    return hb.Build(hb.profile(weights={"HP": 1}), role)


def equip(canonical=False, **more):
    return UP.equip_now_and_bar(melee(), OWNED, SETUP, None, hb.ON, canonical=canonical, **more)


def rows_of(solution, *, bar=BAR, options=hb.ON, profile=None, owned=OWNED, **more):
    return UP.every_slot(profile or melee(), solution, CANDIDATES, SETUP, None, options, buffs=(), limit=10, owned=owned, bar=bar, **more)


def worn_haste(profile, kit):
    """``(worn haste counted, room)`` of a kit, worked out from the evaluator as the page's own evaluation does."""
    totals = fm.evaluate_truthful(fm.compile_profile(profile), kit, None, setup=SETUP).totals["haste"]
    return totals["worn_counted"], max(0, CAP - totals["spell"])


def swapped(row, swap, solution):
    kit = list(solution.kit)
    kit[row.index] = swap.item
    return kit


def marked(rows):
    return [(row.place, row.index, swap.item.key) for row in rows for swap in row.swaps if swap.below_haste]


@pytest.fixture(scope="module")
def start():
    solution, bar = equip()
    assert bar == BAR
    return solution


def test_equip_now_wears_the_haste_item_and_the_best_other_earring(start):
    assert sorted(slot.key for slot in start.kit if slot is not None) == ["ear_b", "hasty", "ring_a"]


def test_equip_now_and_bar_is_equip_now_with_the_bar_of_its_own_solve(start):
    solution, bar = equip()
    assert bar == BAR == best_worn_haste(melee(), list(OWNED), SETUP, None, hb.ON)
    again = UP.equip_now(melee(), OWNED, SETUP, None, hb.ON, canonical=False)
    assert isinstance(again, Solution) and again.kit == solution.kit == start.kit and again.breakdown.F == solution.breakdown.F
    canonical = UP.equip_now(melee(), OWNED, SETUP, None, hb.ON, canonical=True)
    assert canonical.kit == UP.equip_now_and_bar(melee(), OWNED, SETUP, None, hb.ON, canonical=True)[0].kit


def test_a_build_the_rule_does_not_hold_has_no_bar():
    assert UP.equip_now_and_bar(melee("caster"), OWNED, SETUP, None, hb.ON)[1] == 0
    assert UP.equip_now_and_bar(melee(), OWNED, SETUP, None, hb.OFF)[1] == 0


# ---- the mark: exactly the swaps whose kit counts less worn haste than min(bar, room) ------------------------------------------------------------------------------------------------------


def test_the_mark_is_set_exactly_on_the_swaps_whose_kit_counts_less_worn_haste_than_the_bar_and_the_room_allow(start):
    rows = rows_of(start)
    seen = 0
    for row in rows:
        for swap in row.swaps:
            worn, room = worn_haste(melee(), swapped(row, swap, start))
            assert swap.below_haste is (worn < min(BAR, room)), (row.place, swap.item.key)
            seen += 1
    assert seen >= 8
    hasty_place = next(row for row in rows if row.current is not None and row.current.key == "hasty")
    kinds = {swap.item.key: (swap.below_haste, swap.delta > 0, swap.item in OWNED) for swap in hasty_place.swaps}
    # an owned swap that gains and does not wear the haste (ear_a), a swap of an item that is not owned (ear_c), and one that wears more haste than the bar (hasty2: not marked)
    assert kinds == {"ear_a": (True, True, True), "ear_c": (True, True, False), "hasty2": (False, False, False)}
    assert sorted(marked(rows)) == [("EAR", hasty_place.index, "ear_a"), ("EAR", hasty_place.index, "ear_c")]


def test_the_room_a_spell_leaves_is_the_need_of_a_swapped_kit():
    """With a haste spell of 70 (worth 10 HP, so that the kit takes it) the room is 85 - 70 = 15: the need of a kit is min(30, 15) = 15 worn haste, which hasty and hasty2 each give, and a kit that wears none counts 0 < 15 and is marked."""
    buffset = make_buffset(optional=[make_buff(900, haste=70, HP=10)])
    solution, bar = UP.equip_now_and_bar(melee(), OWNED, SETUP, buffset, hb.ON, canonical=False)
    assert bar == BAR and solution.buffs == (900,)
    rows = UP.every_slot(melee(), solution, CANDIDATES, SETUP, buffset, hb.ON, buffs=solution.buffs, limit=10, owned=OWNED, bar=bar)
    totals = eval_totals(buffset, solution.buffs)
    seen = set()
    for row in rows:
        for swap in row.swaps:
            haste = fm.evaluate_truthful(fm.compile_profile(melee()), swapped(row, swap, solution), totals, setup=SETUP).totals["haste"]
            assert haste["spell"] == 70
            assert swap.below_haste is (haste["worn_counted"] < min(bar, CAP - 70)), (row.place, swap.item.key)
            seen.add((swap.below_haste, haste["worn_counted"]))
    assert (True, 0) in seen and any(not below and worn >= 15 for below, worn in seen)


def test_no_swap_is_marked_in_a_place_that_holds_no_haste_item_because_it_cannot_lower_the_worn_haste(start):
    rows = rows_of(start)
    for row in rows:
        holds_haste = row.current is not None and row.current.haste > 0
        if not holds_haste:
            assert not any(swap.below_haste for swap in row.swaps), row.place
    assert any(swap.below_haste for row in rows for swap in row.swaps)  # (and the place that does hold it has some)
    other_ear = next(row for row in rows if row.current is not None and row.current.key == "ear_b")
    assert any(swap.delta > 0 for swap in other_ear.swaps), "a swap gains there and is not marked: the kit still wears hasty"
    assert not any(swap.below_haste for swap in other_ear.swaps)


def test_the_bar_of_the_owned_items_is_the_bar_of_any_swap_of_an_item_that_is_not_owned_but_for_an_item_that_counts_more_haste_and_the_swapped_kit_then_wears_it(start):
    """For an item the visitor does not own, the bar of the owned items and that item is above the bar of the owned items only when the item counts more haste than it, and the swapped kit then wears the item, so it is
    not below either: the bar of the owned items is the right reference for every swap, owned or not."""
    rows = rows_of(start)
    for candidate in CANDIDATES:
        plus = best_worn_haste(melee(), [*OWNED, candidate], SETUP, None, hb.ON)
        assert (plus > BAR) is (candidate.haste > BAR), candidate.key
        for row in rows:
            for swap in row.swaps:
                if swap.item != candidate:
                    continue
                worn, room = worn_haste(melee(), swapped(row, swap, start))
                if plus > BAR:
                    assert worn >= min(plus, room) and not swap.below_haste, (row.place, candidate.key)
                else:
                    assert plus == BAR and swap.below_haste is (worn < min(BAR, room)), (row.place, candidate.key)


@pytest.mark.parametrize(
    ("profile", "options"),
    [(melee("caster"), hb.ON), (melee(), hb.OFF), (melee("ranged"), hb.ON)],
    ids=["a build the rule does not hold", "the rule off", "a build the options do not name"],
)
def test_no_swap_is_marked_for_a_build_the_rule_does_not_hold_whatever_the_bar(start, profile, options):
    held = rows_of(start)
    rows = rows_of(start, profile=profile, options=options)
    assert not marked(rows)
    assert [(row.place, [(s.item, s.delta) for s in row.swaps]) for row in rows] == [(row.place, [(s.item, s.delta) for s in row.swaps]) for row in held]  # (no value, order or swap changes)


def test_no_swap_is_marked_without_a_bar_or_with_a_bar_of_nothing_and_nothing_else_changes(start):
    held = rows_of(start)
    plain = UP.every_slot(melee(), start, CANDIDATES, SETUP, None, hb.ON, buffs=(), limit=10, owned=OWNED)
    assert not marked(plain) and not marked(rows_of(start, bar=None)) and not marked(rows_of(start, bar=0))
    for rows in (plain, rows_of(start, bar=None), rows_of(start, bar=0)):
        assert [(row.place, row.index, row.current, [(s.item, s.delta) for s in row.swaps]) for row in rows] == [(row.place, row.index, row.current, [(s.item, s.delta) for s in row.swaps]) for row in held]
    assert all(swap.below_haste is False for row in plain for swap in row.swaps)  # (the field is there, false)


def test_the_mark_is_made_when_equip_now_ended_on_its_time_with_a_kit_because_its_bar_is_the_true_one(monkeypatch):
    """The bar is solved before any kit, and a solve that ends on its time with a kit still has it: the kit meets the bar (it is a row of the program), so the swaps are marked as when it was proven."""
    real = UP.solve_scenario

    def stopped(profile, pool, setup, buffset, options, **kwargs):
        found = real(profile, pool, setup, buffset, options, **kwargs)
        return dataclasses.replace(found, solution=dataclasses.replace(found.solution, status="time_limit"))

    monkeypatch.setattr(UP, "solve_scenario", stopped)
    solution, bar = UP.equip_now_and_bar(melee(), OWNED, SETUP, None, hb.ON, canonical=False, deadline=1000.0, clock=lambda: 1.0)
    assert solution.status == "time_limit" and solution.kit is not None and bar == BAR
    rows = rows_of(solution, bar=bar)
    assert sorted(swap.item.key for row in rows for swap in row.swaps if swap.below_haste) == ["ear_a", "ear_c"]


# ---- a kit that is given ---------------------------------------------------------------------------------------------------------------------------------------------------------------------


def test_a_given_kit_that_counts_the_bar_is_marked_as_equip_nows_kit_is_and_one_that_does_not_is_never(start):
    """The page gives the kit of Equip now it holds. A kit given as a sequence is marked only if it counts at least min(bar, room) itself, so a swap in a place that holds no haste item never is: a kit that is
    already below the bar has no swap that takes the haste off."""
    held = rows_of(list(start.kit))
    assert marked(held) == marked(rows_of(start))
    below = [EAR_A if slot is not None and slot.key == "hasty" else slot for slot in start.kit]  # (hasty taken off for the other earring: a kit of owned items that counts no worn haste)
    assert worn_haste(melee(), below)[0] == 0
    assert not marked(rows_of(below, owned={**OWNED, EAR_A: 2}))
    assert [(row.place, [(s.item, s.delta) for s in row.swaps]) for row in rows_of(below, owned={**OWNED, EAR_A: 2})] == [
        (row.place, [(s.item, s.delta) for s in row.swaps]) for row in UP.every_slot(melee(), below, CANDIDATES, SETUP, None, hb.ON, buffs=(), limit=10, owned={**OWNED, EAR_A: 2})
    ]


def test_the_places_of_a_kit_are_the_22_of_the_page(start):
    assert [row.place for row in rows_of(start)] == list(SLOT_INSTANCES)
