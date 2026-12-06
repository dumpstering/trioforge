"""The Upgrade functions as a service needs them: the farm path as a generator, time budgets, the catalog-wide index of the items a visitor may own, and the candidates of a tier mode.

``farm_steps`` is ``farm_path`` that yields each step as it is found (the generator: the list of ``farm_path`` is ``list`` of it) and ends for a reason it returns (``limit``, ``no-gain``, ``time`` or ``stopped``).
Given a deadline it takes it for the whole path: every solve is given the time that is left, a step found after the solver stopped is labelled "best found, not proven optimal" and ends the path, a step with
no kit (or none that adds anything the solver can call best) is a step that was not found, "not found in time", as the browser's ``path.js`` has it. The same deadline holds for Equip now and the best sets.

Every name here is invented.
"""

from __future__ import annotations

import dataclasses
import pytest
import solver_helpers as H
from solver_helpers import make_item

from trioforge import upgrade as UP
from trioforge.model.items import ItemVec
from trioforge.model.tables import load
from trioforge.solver.model import BuildOptions
from trioforge.solver.solve import Solution

TRIO = ("PAL", "MNK", "BER")
PROFILE = H.make_profile(TRIO, "OGR", {"HP": 1})  # every point of item HP is worth exactly one
RULES = load().rules


def opts(**changes):
    return BuildOptions(**{"any_rule": "explicit", "haste_assumed": 0, **changes})


def item(key, hp, *, tier=0, slots=("FINGER",), lore=False, **more):
    return make_item(key, set(slots), stats={"HP": hp}, tier=tier, lore=lore, **more)


def run(generator):
    """``(steps, reason)`` of a generator of steps."""
    steps = []
    while True:
        try:
            steps.append(next(generator))
        except StopIteration as stop:
            return steps, stop.value


RING, EAR, NECK = item("ring", 20), item("ear", 12, slots=("EAR",)), item("neck", 7, slots=("NECK",))
CANDIDATES = [RING, EAR, NECK]


def naked():
    return UP.equip_now(PROFILE, {}, "stick", None, opts(), canonical=False).breakdown.F


def steps_of(count=8, canonical=False, **more):
    """The steps and the reason of the path on the plain solve (the one the service uses, and the one the tests below make stop)."""
    return run(UP.farm_steps(PROFILE, {}, CANDIDATES, "stick", None, count, opts(), canonical=canonical, **more))


# ---- the generator ------------------------------------------------------------------------------------------------------------


def test_the_steps_of_the_generator_are_the_steps_of_the_list_and_it_ends_for_the_reason_it_returns():
    steps, reason = steps_of(2)
    assert reason == "limit" and len(steps) == 2
    assert steps == UP.farm_path(PROFILE, {}, CANDIDATES, "stick", None, 2, opts(), canonical=False)
    steps, reason = steps_of(8)
    assert reason == "no-gain" and len(steps) == 5, "the ring twice and the ear twice (two places for each), the neck: then nothing adds"
    assert [step.index for step in steps] == [1, 2, 3, 4, 5] and all(step.gain > 0 and step.status == "optimal" and step.label is None for step in steps)
    assert run(UP.farm_steps(PROFILE, {}, CANDIDATES, "stick", None, 0, opts())) == ([], "limit")
    assert run(UP.farm_steps(PROFILE, {}, [], "stick", None, 8, opts())) == ([], "no-gain")


def test_a_step_is_made_when_it_is_asked_for_and_not_before(monkeypatch):
    calls = []
    real = UP._best_additions

    def counted(*args, **kwargs):
        calls.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(UP, "_best_additions", counted)
    generator = UP.farm_steps(PROFILE, {}, CANDIDATES, "stick", None, 4, opts())
    assert calls == []
    first = next(generator)
    assert first.index == 1 and len(calls) == 1
    second = next(generator)
    assert second.index == 2 and len(calls) == 2


def test_the_baseline_may_be_given_and_is_then_not_solved_again(monkeypatch):
    equip = UP.equip_now(PROFILE, {}, "stick", None, opts(), canonical=False)
    calls = []
    real = UP.equip_now
    monkeypatch.setattr(UP, "equip_now", lambda *a, **k: (calls.append(1), real(*a, **k))[1])
    steps, reason = steps_of(3, baseline=equip)
    assert calls == [] and len(steps) == 3 and reason == "limit"
    assert steps[0].gain == steps[0].F - equip.breakdown.F


def test_a_stop_asked_for_ends_the_path_before_its_next_step():
    asked = []
    steps, reason = steps_of(8, stop=lambda: len(asked) >= 1 or asked.append(1))
    assert reason == "stopped" and len(steps) == 1 and steps[0].index == 1


def test_a_deadline_that_is_far_away_changes_nothing():
    import time

    assert steps_of(4, deadline=time.perf_counter() + 3600) == steps_of(4)


# ---- a path that runs out of time ---------------------------------------------------------------------------------------------


class Stopper:
    """``solve`` that gives what the real one gives for the first ``keep`` calls, and then calls its ``then`` on the real answer."""

    def __init__(self, monkeypatch, keep, then):
        self.calls, self.keep, self.then, self.real = 0, keep, then, UP.solve
        monkeypatch.setattr(UP, "solve", self)

    def __call__(self, milp, *args, **kwargs):
        self.calls += 1
        found = self.real(milp, *args, **kwargs)
        return found if self.calls <= self.keep else self.then(found)


def stopped(found):
    return dataclasses.replace(found, status="time_limit")


def nothing(found):
    return Solution("time_limit", None, None, (), None, 0)


def test_a_step_found_after_the_solver_stopped_is_best_found_not_proven_and_ends_the_path(monkeypatch):
    import time

    Stopper(monkeypatch, 1, stopped)  # (Equip now is solved in full; the solve of the first step is stopped, with the kit it had)
    steps, reason = steps_of(4, deadline=time.perf_counter() + 60)
    assert reason == "time" and len(steps) == 1
    step = steps[0]
    assert (step.status, step.label) == ("time_limit", "best found, not proven optimal") and step.item is not None and step.gain > 0
    assert step.F == step.solution.breakdown.F


def test_a_step_with_no_kit_in_its_time_is_not_found_and_ends_the_path(monkeypatch):
    import time

    Stopper(monkeypatch, 1, nothing)
    steps, reason = steps_of(4, deadline=time.perf_counter() + 60)
    assert reason == "time" and len(steps) == 1
    step = steps[0]
    assert (step.index, step.item, step.kind, step.source_tier, step.F, step.gain) == (1, None, None, None, None, None)
    assert (step.status, step.label) == ("time_limit", "not found in time")


def test_a_step_whose_stopped_kit_adds_nothing_is_not_found_because_the_solver_cannot_say_nothing_does(monkeypatch):
    import time

    empty = UP.equip_now(PROFILE, {}, "stick", None, opts(), canonical=False).breakdown

    def worse(found):
        return dataclasses.replace(found, status="time_limit", kit=(None,) * 22, breakdown=empty)

    Stopper(monkeypatch, 1, worse)
    steps, reason = steps_of(4, deadline=time.perf_counter() + 60)
    assert reason == "time" and [(s.item, s.label) for s in steps] == [(None, "not found in time")]


def test_a_baseline_that_did_not_finish_ends_the_path_at_once(monkeypatch):
    import time

    Stopper(monkeypatch, 0, stopped)
    assert steps_of(4, deadline=time.perf_counter() + 60) == ([], "time")


def test_nothing_of_a_step_is_begun_when_the_budget_is_spent():
    baseline = UP.equip_now(PROFILE, {}, "stick", None, opts(), canonical=False)
    steps, reason = run(UP.farm_steps(PROFILE, {}, CANDIDATES, "stick", None, 4, opts(), canonical=False, baseline=baseline, deadline=10.0, clock=lambda: 100.0))  # (the clock says the budget is gone)
    assert (steps, reason) == ([], "time")


def test_the_solver_is_given_the_time_that_is_left_for_every_program(monkeypatch):
    seen = []
    real = UP.solve

    def watching(milp, time_limit=None, highs_options=None, *, cutoff=None):
        seen.append(time_limit)
        return real(milp, time_limit=time_limit, highs_options=highs_options, cutoff=cutoff)

    monkeypatch.setattr(UP, "solve", watching)
    import time

    steps_of(2, deadline=time.perf_counter() + 30)
    assert seen and all(isinstance(limit, float) and 0 < limit <= 30 for limit in seen)
    assert seen == sorted(seen, reverse=True), "what is left only shrinks"


def test_equip_now_with_a_deadline_gives_the_solution_the_solver_stopped_with(monkeypatch):
    import time

    Stopper(monkeypatch, 0, stopped)
    found = UP.equip_now(PROFILE, {item("a", 5): 1}, "stick", None, opts(), canonical=False, deadline=time.perf_counter() + 60)
    assert found.status == "time_limit" and found.kit is not None
    Stopper(monkeypatch, 0, nothing)
    assert UP.equip_now(PROFILE, {item("a", 5): 1}, "stick", None, opts(), canonical=False, deadline=time.perf_counter() + 60).kit is None


def test_equip_now_with_no_deadline_is_as_it_was():
    found = UP.equip_now(PROFILE, {item("a", 5): 1}, "stick", None, opts())
    assert found.status == "optimal" and found.breakdown.F == naked() + 5


# ---- the best sets with a budget ----------------------------------------------------------------------------------------------


def test_the_best_sets_that_are_proven_have_the_status_optimal_and_no_label():
    found = UP.best_sets(PROFILE, {}, CANDIDATES, 2, "stick", None, opts(), canonical=False)
    assert (found.status, found.label) == ("optimal", None) and found.F == naked() + 40 and found.gain == 40 and len(found.acquisitions) == 2


def test_the_best_set_the_solver_stopped_in_is_best_found_not_proven(monkeypatch):
    import time

    Stopper(monkeypatch, 1, stopped)  # (Equip now is proven; the set's solve is stopped with a kit that adds something)
    found = UP.best_sets(PROFILE, {}, CANDIDATES, 2, "stick", None, opts(), canonical=False, deadline=time.perf_counter() + 60)
    assert (found.status, found.label) == ("time_limit", "best found, not proven optimal") and found.gain > 0 and found.acquisitions


def test_a_best_set_with_no_kit_in_its_time_is_not_found_and_has_no_value(monkeypatch):
    import time

    Stopper(monkeypatch, 1, nothing)
    found = UP.best_sets(PROFILE, {}, CANDIDATES, 2, "stick", None, opts(), canonical=False, deadline=time.perf_counter() + 60)
    assert (found.status, found.label, found.F, found.gain, found.acquisitions) == ("time_limit", "not found in time", None, None, ())
    Stopper(monkeypatch, 0, stopped)  # (Equip now itself did not finish: there is no gain to count)
    found = UP.best_sets(PROFILE, {}, CANDIDATES, 2, "stick", None, opts(), canonical=False, deadline=time.perf_counter() + 60)
    assert (found.status, found.label, found.F, found.gain) == ("time_limit", "not found in time", None, None)


# ---- the candidates of a tier mode ---------------------------------------------------------------------------------------------


def catalog_item(key, level="wiki", slots=("HEAD",), tier_rule="drop", **more):
    from test_precompute import make_item as catalog_made

    return catalog_made(key, f"Item {key}", list(slots), stats={"AC": 10, "STA": 4}, level=level, tier_rule=tier_rule, **more)


CATALOG = [catalog_item("w1", "strict"), catalog_item("w2", "wiki"), catalog_item("w3", "wiki", tier_rule="fixed0", slots=("EAR",)), catalog_item("w4", "strict", tier_rule="drop", slots=("NECK",))]
LEVELS = {"w1": "strict", "w2": "wiki", "w3": "wiki", "w4": "strict"}


@pytest.mark.parametrize(
    ("evidence", "mode", "keys", "tiers"),
    [
        ("wiki", {"mode": "ready4"}, ["w1", "w2", "w3", "w4"], [4, 4, 4, 4]),
        ("strict", {"mode": "ready4"}, ["w1", "w4"], [4, 4]),
        ("wiki", {"mode": "arrives", "D": 2}, ["w1", "w2", "w3", "w4"], [2, 2, 0, 2]),
        ("wiki", {"mode": "fixed", "N": 7}, ["w1", "w2", "w3", "w4"], [7, 7, 7, 7]),
        ("strict", {"mode": "arrives", "D": 0}, ["w1", "w4"], [0, 0]),
    ],
)
def test_the_candidates_of_a_tier_mode_are_the_items_of_the_evidence_level_each_at_the_tier_of_the_mode(evidence, mode, keys, tiers):
    found = UP.mode_candidates(CATALOG, LEVELS, evidence, mode, RULES)
    assert all(isinstance(candidate, ItemVec) for candidate in found)
    assert ([c.key for c in found], [c.tier for c in found]) == (keys, tiers)


@pytest.mark.parametrize("mode", [{"mode": "sometimes"}, {"mode": "fixed"}, {"mode": "arrives", "D": 9}, {"mode": "fixed", "N": 11}, {}])
def test_a_tier_mode_that_is_none_is_refused(mode):
    with pytest.raises((ValueError, TypeError, KeyError)):
        UP.mode_candidates(CATALOG, LEVELS, "wiki", mode, RULES)


# ---- the items a visitor may own ------------------------------------------------------------------------------------------------


def test_the_index_has_every_wearable_item_of_the_catalog_the_hidden_and_the_ones_of_other_classes_too():
    catalog = [
        catalog_item("w10", "hidden"), catalog_item("w11", "wiki", classes=["WIZ"]), catalog_item("w12", "wiki", slots=("AMMO",)), catalog_item("w13", "wiki", slots=("HEAD",)),
        {**catalog_item("w14", "wiki"), "slots": []},
    ]
    index = UP.catalog_index(catalog)
    assert set(index) == {"w10", "w11", "w13"}, sorted(index)
    assert "w12" not in index and "w14" not in index, "an item with no place of a kit to wear it in (ammunition, or none) is not in the table the browser has"
    assert index["w10"] is catalog[0]


def test_an_owned_set_is_the_items_of_the_index_each_at_its_tier_and_an_unknown_ident_is_refused_with_its_place():
    index = UP.catalog_index([catalog_item("w10", "hidden"), catalog_item("w11", "wiki", classes=["WIZ"])])
    owned = UP.owned_set(index, [("w10@4", 1), ("w11@0", 2)], RULES)
    assert {(item.key, item.tier): count for item, count in owned.items()} == {("w10", 4): 1, ("w11", 0): 2}
    assert [item.stats["AC"] for item in owned if item.key == "w10"] == [14]  # (+4: 10 + max(4, 10 * 4 // 10))
    with pytest.raises(UP.UnknownItem) as caught:
        UP.owned_set(index, [("w10@4", 1), ("w99@0", 1)], RULES)
    assert caught.value.position == 2 and isinstance(caught.value, ValueError)
    assert UP.owned_set(index, [], RULES) == {}


def test_a_hidden_item_that_the_rules_allow_is_worn_by_equip_now():
    """The point of the index: an item outside the pool of the trio's solve (hidden here) is still an item a visitor may own, and Equip now wears it."""
    index = UP.catalog_index([catalog_item("w10", "hidden", slots=("FINGER",))])
    big = UP.owned_set(index, [("w10@0", 1)], RULES)
    profile = H.make_profile(TRIO, "OGR", {"AC": 1})
    found = UP.equip_now(profile, big, "stick", None, opts())
    assert [i.key for i in found.kit if i is not None] == ["w10"]


def test_usable_by_is_the_test_the_builder_makes_of_an_item():
    usable = UP.usable_by(PROFILE)
    assert usable(item("a", 5)) and not usable(make_item("b", {"EAR"}, stats={"HP": 5}, classes=frozenset({"WIZ"})))


def test_the_best_sets_may_be_given_the_equip_now_they_count_the_gain_from_and_do_not_solve_it_again(monkeypatch):
    equip = UP.equip_now(PROFILE, {}, "stick", None, opts(), canonical=False)
    calls = []
    real = UP.equip_now
    monkeypatch.setattr(UP, "equip_now", lambda *a, **k: (calls.append(1), real(*a, **k))[1])
    found = UP.best_sets(PROFILE, {}, CANDIDATES, 2, "stick", None, opts(), canonical=False, baseline=equip)
    assert calls == [] and found.gain == 40 and found.F == equip.breakdown.F + 40


# ---- the look for an earlier equal addition, under a deadline ---------------------------------------------------------------------


def tie(canonical=False, **more):
    """A path of one step in which two additions are worth the same: the upgrade of an owned ring (+10 hit points) and a new ring that comes before it by key (+10). The solver gives the upgrade, and the look for
    an earlier equal addition finds the new ring, whose kit is then the step's."""
    owned = {item("zz", 10): 1}
    candidates = [item("zz", 20, tier=4), item("ring-x", 10)]
    return run(UP.farm_steps(PROFILE, owned, candidates, "stick", None, 1, opts(), canonical=canonical, **more))


def test_the_look_for_an_earlier_equal_addition_gives_the_first_of_the_equal_additions_by_key_and_tier():
    steps, reason = tie()
    assert reason == "limit" and [(s.item.key, s.item.tier, s.kind, s.status, s.label) for s in steps] == [("ring-x", 0, "new", "optimal", None)]


def test_a_step_that_was_proven_the_best_stays_a_step_when_the_solver_has_no_time_for_anything_after_the_look(monkeypatch):
    """The browser's path (``path.js``) takes the kit of the look for the step when it is not canonical: it makes no solve of the earlier addition alone, so there is none to run out of time, and the step that
    was proven the best (the look found its value, and an earlier addition of it) is not given up for a step that was not found."""
    import time

    Stopper(monkeypatch, 3, nothing)  # (Equip now, the solve of the step and the look are made; whatever is solved after them is stopped with no kit)
    steps, reason = tie(deadline=time.perf_counter() + 60)
    assert reason == "limit" and [(s.item.key, s.item.tier, s.status, s.label) for s in steps] == [("ring-x", 0, "optimal", None)]
    assert steps[0].gain > 0 and steps[0].F == steps[0].solution.breakdown.F


def test_a_look_that_runs_out_of_time_leaves_the_step_that_was_proven_and_ends_the_path(monkeypatch):
    import time

    Stopper(monkeypatch, 2, nothing)  # (Equip now and the solve of the step are made; the look has no time)
    steps, reason = tie(deadline=time.perf_counter() + 60)
    assert reason == "time" and [(s.item.key, s.item.tier, s.status, s.label) for s in steps] == [("zz", 4, "optimal", None)]


# ---- Every slot under a deadline ---------------------------------------------------------------------------------------------


def ticking(step=1.0):
    """A clock that is a second later each time it is read."""
    now = [0.0]

    def clock():
        now[0] += step
        return now[0]

    return clock


def test_every_slot_with_a_deadline_gives_up_between_two_candidates_when_the_time_is_gone_and_gives_no_rows():
    kit = [None] * 22
    rows = UP.every_slot(PROFILE, kit, CANDIDATES, "stick", None, opts())
    assert len(rows) == 22 and any(row.swaps for row in rows)
    with pytest.raises(UP.OutOfTime):
        UP.every_slot(PROFILE, kit, CANDIDATES, "stick", None, opts(), deadline=4.5, clock=ticking())  # (the clock is read at each place and each candidate: the fifth reading is past the deadline)
    with pytest.raises(UP.OutOfTime):
        UP.every_slot(PROFILE, kit, CANDIDATES, "stick", None, opts(), deadline=10.0, clock=lambda: 100.0)  # (gone before the first place)


def test_every_slot_with_a_deadline_that_is_far_away_changes_nothing():
    import time

    kit = [None] * 22
    assert UP.every_slot(PROFILE, kit, CANDIDATES, "stick", None, opts(), deadline=time.perf_counter() + 3600) == UP.every_slot(PROFILE, kit, CANDIDATES, "stick", None, opts())
