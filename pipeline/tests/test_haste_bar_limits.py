"""The solve that works out H* (the highest worn haste a feasible kit counts): its time limit, what it trusts, and the rows of a level that the options give.

``best_worn_haste`` is one small program solved before the programs of the solve it serves. It is given the time limit that the caller of ``solve_scenario`` gave (which ``solve_scenario`` gives to every solve it makes, per solve), takes H* only from a solve that
ended proven optimal (an infeasible program is 0; a solve that stopped on its time is no bar, never a guessed one), and holds the rows of a level that the options themselves give (``haste_floor`` and the ceiling of ``haste_exact``) as the hard rows of that
very program. Every case is made by hand with its answer as literals. The values use the weights HP 1 and HASTE 3 and the cap 85, no buffs, as the other cases of the rule.
"""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest

import haste_bar_helpers as hb
from haste_bar_helpers import OFF, ON, Build, keys_of, profile
from solver_helpers import make_item
from trioforge.model.items import WeaponVec
from trioforge.solver import haste as haste_module
from trioforge.solver import model as model_module
from trioforge.solver._highs import RawResult
from trioforge.solver.haste import solve_scenario
from trioforge.solver.model import BarTimeLimit, BuildOptions, LevelPrograms, best_worn_haste
from trioforge.solver.solve import Solution


def belt(key, haste=0, hp=0):
    return make_item(key, {"WAIST"}, haste=haste, stats={"HP": hp})


def cloak(key, haste=0, hp=0):
    return make_item(key, {"BACK"}, haste=haste, stats={"HP": hp})


POOL = [belt("PegBelt", 51, 0), belt("StatBelt", 0, 150), cloak("StatCloak", 0, 100)]  # H* = 51
SWORD = make_item("Sword", {"PRIMARY", "SECONDARY"}, weapon=WeaponVec("1H Slashing", 25, 30, None, False))


def stick():
    """The program of one level (no weapon is scored under the stick), and the setup that goes with it."""
    return Build(profile(), "melee"), POOL, "stick"


def weapons():
    """A pool and weights with the weapon term on: the dual-wield setup, damage weighing 1 (the levels of the truthful solve)."""
    return Build(profile(weights={"HP": 1, "HASTE": 3, "DMG": 1}), "melee"), [SWORD, *POOL], "dw"


SETUPS = pytest.mark.parametrize("make", [stick, weapons], ids=["one-program", "levels"])


class Recorder:
    """A replacement of the solver of the H* program (``run_arrays`` of ``model``) that records the time limit it is given and answers what the case says (the real answer when it says nothing)."""

    def __init__(self, monkeypatch, answer=None):
        self.limits, self.answer, self.real = [], answer, model_module.run_arrays
        monkeypatch.setattr(model_module, "run_arrays", self)

    def __call__(self, *args, **kwargs):
        self.limits.append(kwargs.get("time_limit"))
        return self.real(*args, **kwargs) if self.answer is None else self.answer


# ---- the time limit of the caller reaches the solve of H* -----------------------------------------------------------------------------------------------------------


@SETUPS
def test_the_limit_given_to_solve_scenario_reaches_the_solve_of_the_bar(make, monkeypatch):
    prof, pool, setup = make()
    recorder = Recorder(monkeypatch)
    found = solve_scenario(prof, pool, setup, None, ON, time_limit=12.5)
    assert recorder.limits == [12.5] and found.bar == 51 and found.solution.status == "optimal"  # (the one solve of the bar got the limit; so did each program of the levels, as before)
    recorder.limits.clear()
    solve_scenario(prof, pool, setup, None, ON)
    assert recorder.limits == [None]  # (no limit given: none handed on)


def test_best_worn_haste_hands_its_limit_to_the_solver(monkeypatch):
    prof, pool, setup = stick()
    recorder = Recorder(monkeypatch)
    assert best_worn_haste(prof, pool, setup, None, ON, time_limit=3.0) == 51 and best_worn_haste(prof, pool, setup, None, ON) == 51
    assert recorder.limits == [3.0, None]


# ---- a solve that stopped on its time is no bar ------------------------------------------------------------------------------------------------------------------------


@SETUPS
def test_a_solve_of_the_bar_that_stops_on_its_time_makes_solve_scenario_answer_time_limit_with_no_kit_and_solve_no_level_program(make, monkeypatch):
    prof, pool, setup = make()
    stopped = RawResult("time_limit", None, 51.0, None, 0, None)  # (an incumbent of 51 that was not proven: it is not taken for H*)
    Recorder(monkeypatch, stopped)
    solved = []
    monkeypatch.setattr(haste_module, "run_arrays", lambda *a, **k: pytest.fail("a relaxation of a level was solved"))
    found = solve_scenario(prof, pool, setup, None, ON, solver=lambda milp, **kwargs: solved.append(milp) or pytest.fail("a level program was solved"), time_limit=1.0)
    assert solved == []
    assert (found.solution.status, found.solution.kit, found.solution.breakdown, found.solution.buffs) == ("time_limit", None, None, ()) and found.bar == 0
    # the answer is the one of a level that stops on its time with no kit
    level = solve_scenario(prof, pool, setup, None, OFF, solver=lambda milp, **kwargs: Solution("time_limit", None, None, (), None, 0), bound=False)
    assert (found.solution.status, found.solution.kit, found.solution.buffs, found.solution.F) == (level.solution.status, level.solution.kit, level.solution.buffs, level.solution.F)


def test_best_worn_haste_raises_when_its_solve_stopped_on_its_time_whatever_incumbent_it_had(monkeypatch):
    prof, pool, setup = stick()
    Recorder(monkeypatch, RawResult("time_limit", None, 51.0, None, 0, None))
    with pytest.raises(BarTimeLimit, match="time limit"):
        best_worn_haste(prof, pool, setup, None, ON, time_limit=0.5)


def test_an_infeasible_program_has_a_bar_of_zero_and_any_other_status_raises(monkeypatch):
    prof, pool, setup = stick()
    Recorder(monkeypatch, RawResult("infeasible", None, None, None, 0, None))
    assert best_worn_haste(prof, pool, setup, None, ON) == 0
    for odd in (RawResult("unbounded", None, None, None, 0, None), RawResult("unbounded", None, 51.0, None, 0, None), RawResult("optimal", None, None, 0.0, 0, None)):  # (a status that is neither optimal nor infeasible raises whatever objective it carries: 51.0 is no H*)
        Recorder(monkeypatch, odd)
        with pytest.raises(RuntimeError, match="not optimal"):
            best_worn_haste(prof, pool, setup, None, ON)


def test_a_solve_that_ended_optimal_gives_the_bar():
    prof, pool, setup = stick()
    assert best_worn_haste(prof, pool, setup, None, ON, time_limit=60.0) == 51  # (the real solve, with a limit it does not need)


# ---- with the rule off the program of the bar is never built ----------------------------------------------------------------------------------------------------------


@SETUPS
def test_with_the_rule_off_the_program_of_the_bar_is_never_built_or_solved(make, monkeypatch):
    prof, pool, setup = make()
    built = []
    real = model_module._Builder.best_worn_haste
    monkeypatch.setattr(model_module._Builder, "best_worn_haste", lambda self, *a, **k: built.append(1) or real(self, *a, **k))
    monkeypatch.setattr(model_module, "run_arrays", lambda *a, **k: pytest.fail("the program of the bar was solved"))
    found = solve_scenario(prof, pool, setup, None, OFF, time_limit=5.0)
    held_elsewhere = solve_scenario(prof, pool, setup, None, dataclasses.replace(ON, wear_best_haste=frozenset({"tank"})), time_limit=5.0)  # (the options hold another build: this one is not held)
    assert built == [] and found.bar == held_elsewhere.bar == 0 and found.solution.status == held_elsewhere.solution.status == "optimal"


# ---- a level that the options give: the rows of the level are hard rows of the program of H* ---------------------------------------------------------------------------


def exact_level(level):
    """The options of a caller that asks for one exact level: the weapon term is paid ``level``, the kit counts at least ``level`` and, with ``haste_exact``, no more."""
    return dataclasses.replace(ON, haste_assumed=level, haste_floor=level, haste_exact=True)


def test_a_caller_that_asks_for_one_exact_level_has_the_bar_of_that_level_not_the_highest_haste_of_the_pool():
    # Two items for the waist: PegBelt (haste 51) and Belt46 (haste 46, 10 HP), a stat cloak of 100 HP. Cap 85, no spell haste. The options ask for the exact level 46: the kit counts at least 46 (haste.floor) and no worn piece above
    # 46 - 0 = 46 (the ceiling of haste_exact), so PegBelt cannot be worn in this program and the highest worn haste of its kits is 46: H* = 46, room 85, bar 46. (Today the bar comes out 51: the program gets q >= 51 beside the ceiling of 46 and has no kit.)
    # The kit: Belt46 + StatCloak: 10 + 100 + 3 x 46 = 248 above the naked character's.
    prof = Build(profile(), "melee")
    items = [belt("PegBelt", 51, 0), belt("Belt46", 46, 10), cloak("StatCloak", 0, 100)]
    options = exact_level(46)
    assert best_worn_haste(prof, items, "stick", None, options) == 46
    found = solve_scenario(prof, items, "stick", None, options)
    assert found.bar == 46 and found.solution.status == "optimal" and keys_of(found.solution) == ["Belt46", "StatCloak"]
    assert hb.delta(profile(), found.solution) == 248 and found.solution.breakdown.totals["haste"]["worn_counted"] == 46
    # the level of the options is the whole of what holds it: with no level the highest haste of the pool is the bar, as before
    assert best_worn_haste(prof, items, "stick", None, ON) == 51


def test_a_level_above_what_any_kit_counts_has_a_bar_of_zero_the_program_has_no_kit():
    # the level asked for is 60 and no item counts it: no kit meets haste.floor, so the program of H* is infeasible and H* is 0 (as the program of the solve has no kit either)
    prof = Build(profile(), "melee")
    items = [belt("PegBelt", 51, 0), cloak("StatCloak", 0, 100)]
    assert best_worn_haste(prof, items, "stick", None, exact_level(60)) == 0


def test_the_program_of_the_bar_has_the_rows_of_the_level_and_no_row_of_a_bar():
    prof = Build(profile(), "melee")
    items = [belt("PegBelt", 51, 0), belt("Belt46", 46, 10)]
    builder = model_module._Builder(prof, items, "stick", None, exact_level(46))
    builder._item_columns()
    builder._buff_columns()
    builder.haste_assumed = 0
    builder._term_haste(columns_only=True, level_rows=True)
    assert "haste.floor" in builder.row_names and any(name.startswith("haste.ceil") for name in builder.row_names) and "haste.bar" not in builder.row_names
    plain = model_module._Builder(prof, items, "stick", None, ON)
    plain._item_columns()
    plain._buff_columns()
    plain.haste_assumed = 0
    plain._term_haste(columns_only=True, level_rows=True)
    assert "haste.floor" not in plain.row_names and not any(name.startswith("haste.ceil") for name in plain.row_names)


def test_the_solve_of_a_scenario_is_unchanged_its_bar_is_still_the_highest_over_all_its_levels_and_every_level_holds_it():
    """The levels of the truthful solve are given the bar of the whole scenario (``set_bar``), not the bar of a level: the scenario's solve passes no level in its options, so its H* is the highest worn haste of any feasible kit (51), every program of
    its levels (0, 46 and 51 here) has the row ``haste.bar``, and the kit wears the 51."""
    prof, pool, setup = weapons()
    pool = [*pool, belt("Belt46", 46, 10)]
    found = solve_scenario(prof, pool, setup, None, ON)
    assert found.bar == 51 and found.levels == (0, 46, 51) and keys_of(found.solution) == ["PegBelt", "StatCloak", "Sword", "Sword"]
    shared = LevelPrograms(prof, pool, setup, None, ON)
    shared.set_bar(best_worn_haste(prof, pool, setup, None, ON))
    assert shared.bar == 51 and shared.levels == (0, 46, 51)
    for level in shared.levels:
        assert "haste.bar" in shared.program_for(level).row_names
    assert not any(name == "haste.bar" for name in LevelPrograms(prof, pool, setup, None, ON).program_for(46).row_names)  # (a program with no bar set has no such row)


# ---- the callers that keep their deadline in the solver they give hand the time that is left to the solve of the bar -----------------------------------------------------------


def test_the_service_hands_the_time_left_of_the_budget_of_a_view_to_the_solve_of_the_bar(monkeypatch):
    """``solve_view`` gives the programs of a solve the time that is left in the solver it passes, which ``solve_scenario`` does not hand to the solve of the bar (that is its ``time_limit``): the service gives that too. A budget of 2500 ms of a view
    that began at 0.0 s, asked at 1.0 s, has 1.5 s left."""
    from trioforge.service import engine as engine_module

    seen = []
    real = engine_module.solve_scenario
    monkeypatch.setattr(engine_module, "solve_scenario", lambda *args, **kwargs: seen.append(kwargs.get("time_limit")) or real(*args, **kwargs))
    prof, pool, setup = stick()
    outcome = engine_module.solve_view(prof, pool, setup, None, ON, budget_ms=2500, started=0.0, clock=lambda: 1.0)
    assert seen == [1.5] and outcome.status == "optimal"
    seen.clear()
    engine_module.solve_view(prof, pool, setup, None, ON, budget_ms=500, started=0.0, clock=lambda: 1.0)  # (the budget is gone: no negative limit)
    assert seen == [0.0]


def test_upgrade_hands_the_time_left_of_its_deadline_to_the_solve_of_the_bar_and_none_without_a_deadline(monkeypatch):
    from trioforge import upgrade as UP

    seen = []
    real = UP.solve_scenario
    monkeypatch.setattr(UP, "solve_scenario", lambda *args, **kwargs: seen.append(kwargs.get("time_limit")) or real(*args, **kwargs))
    prof, pool, setup = stick()
    owned = {pool[1]: 1}
    UP.equip_now(prof, owned, setup, None, ON, canonical=False, deadline=10.0, clock=lambda: 4.0)
    assert seen == [6.0]
    seen.clear()
    UP.equip_now(prof, owned, setup, None, ON, canonical=False)
    assert seen == [None]  # (no deadline: no limit is given, as before)
