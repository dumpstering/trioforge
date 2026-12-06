"""What the tests of the rule ``haste.wear_best`` share: a profile that says which build it is, the solves with the rule on and off, and the enumeration that is the oracle.

The oracle (:func:`oracle`) lists every legal kit and every legal buff set of a small pool (the enumeration of ``solver_helpers.Space``, which shares no line with the builder), drops the kits that wear two items of one Lore key (the enumeration
lets a paired place hold two tiers of one key, which the program's Lore row forbids: the filter is here, not in ``solver_helpers``, whose option counts decide which random instances other tests draw), drops the kits the hard conditions of a case rule out
(``keep``), takes **H*** as the highest worn haste that any of the kits that are left counts, and keeps the kits that count at least ``min(H*, room)``, where ``room`` is what the spell haste of the buff set leaves of the cap. The haste a kit
counts is worked out here by the few lines of :func:`counted_worn`: the best worn piece only (never the sum), cut at the room. It calls neither the code that works out the bar nor the solver's haste term. The best value
among the kits that are kept is the value the solver must give, and where it is the value of one kit and one buff set only, the solver's kit must be that kit.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction as F
from typing import Any

import numpy as np

from solver_helpers import Instance, Space, eval_totals
from trioforge.model import formulas as fm
from trioforge.model.formulas import EvalProfile, PoolSpec
from trioforge.model.items import SLOT_INSTANCES
from trioforge.solver.haste import solve_scenario
from trioforge.solver.model import BuildOptions
from trioforge.solver.solve import solve, solve_canonical

NAKED = {k: 100 for k in "STR STA AGI DEX WIS INT CHA".split()}
POOLS = {
    "HP": (PoolSpec("WAR", 1500, 5.0), PoolSpec("CLR", 1320, 4.4), PoolSpec("ENC", 1200, 4.0)),
    "MANA": (PoolSpec("CLR", 900, 4.5, "WIS"), PoolSpec("ENC", 900, 4.5, "INT")),
    "END": (PoolSpec("WAR", 900, 4.5), PoolSpec("CLR", 456, 3.25), PoolSpec("ENC", 260, 1.25)),
}
#: the options of a solve with the rule on for the Melee build, and with it off (no build is held)
ON = BuildOptions(any_rule="explicit", wear_best_haste=frozenset({"melee"}))
OFF = BuildOptions(any_rule="explicit")


class Build:
    """An evaluator profile that says which build it is: a solve is held to the rule by the ``role`` of its profile (the evaluator's own profile has none, so it is held to nothing)."""

    def __init__(self, profile: EvalProfile, role: str) -> None:
        self._profile, self.role = profile, role

    def __getattr__(self, name: str) -> Any:
        return getattr(self._profile, name)


def profile(**changes: Any) -> EvalProfile:
    base: dict[str, Any] = dict(level=50, naked=NAKED, weights={"HP": 1, "HASTE": 3}, pools=POOLS, haste_cap=85)
    base.update(changes)
    return EvalProfile(**base)


def keys_of(solution: Any) -> list[str]:
    return sorted(item.key for item in solution.kit if item is not None)


def worn(solution: Any, place: str) -> list[str]:
    return sorted(item.key for item, name in zip(solution.kit, SLOT_INSTANCES) if item is not None and name == place)


def counted_total(prof: EvalProfile, solution: Any, buffset: Any = None, setup: str = "stick") -> int:
    """The haste a kit counts (spell and worn, under the cap) by the evaluator."""
    totals = eval_totals(buffset, solution.buffs) if buffset is not None else None
    return int(fm.evaluate(prof, list(solution.kit), totals, setup=setup, haste_assumed=0).totals["haste"]["counted"])


def delta(prof: EvalProfile, solution: Any, buffset: Any = None, setup: str = "stick") -> F:
    """The value of the kit of ``solution`` above the naked character's, at the haste each counts (the evaluator's): with the weights HP 1 and HASTE 3 it is the HP of the items plus 3 for each percent of worn haste the kit counts
    (and the spell haste, which a buff set that is chosen adds)."""
    chosen = solution.buffs
    totals = eval_totals(buffset, chosen) if buffset is not None else None
    naked_totals = eval_totals(buffset, ()) if buffset is not None else None
    bare = fm.evaluate_truthful(prof, [None] * len(SLOT_INSTANCES), naked_totals, setup=setup).F
    return fm.evaluate_truthful(prof, list(solution.kit), totals, setup=setup).F - bare


def solve_with(prof: EvalProfile, items: list, *, role: str = "melee", setup: str = "stick", buffset: Any = None, options: BuildOptions = ON, solver: Any = solve_canonical, bound: bool = True) -> Any:
    return solve_scenario(Build(prof, role), items, setup, buffset, options, solver=solver, bound=bound)


# ---- the oracle ---------------------------------------------------------------------------------------------------------------------------------


def counted_worn(worn_best: float, spell: float, cap: float) -> float:
    """The worn haste a kit counts: the best worn piece (the pieces never add), no more than the room the spell haste leaves under the cap, and never below 0."""
    return min(max(worn_best, 0.0), max(0.0, cap - spell))


def spell_of(buffset: Any, chosen: Any, prof: EvalProfile) -> float:
    """The spell haste of a buff set that is chosen: the best haste of the always-on buffs and the chosen optional ones (they do not add), and the flat haste of Unbound Alacrity on top (0 for a trio with no Monk)."""
    if buffset is None:
        return float(prof.buff_totals.get("HASTE", 0)) + float(prof.haste_bonus)
    hastes = [float(b.haste) for b in buffset.always_on] + [float(b.haste) for b in buffset.optional if b.id in chosen]
    return max(hastes, default=0.0) + float(prof.haste_bonus)


@dataclass
class Best:
    """The best exact value found so far and every (kit, buff set) that reaches it."""

    value: F | None = None
    pairs: list = field(default_factory=list)  # [(sorted item keys of the kit, chosen buffs)]

    def offer(self, float_value: float, exact: Any, label: Any) -> None:
        """``exact`` is a function that gives the exact value; it is asked only for a candidate that the float value does not rule out."""
        if self.value is not None and float_value < float(self.value) - 1e-6 * max(1.0, abs(float(self.value))):
            return
        value = exact()
        if self.value is None or value > self.value:
            self.value, self.pairs = value, []
        if value == self.value:
            self.pairs.append(label)


@dataclass
class Oracle:
    hstar: int
    best: F | None  # the best value among the kits that count at least min(H*, room)
    pairs: list = field(default_factory=list)  # [(sorted item keys of the kit, chosen buffs)] of every kit that reaches it
    free_best: F | None = None  # the best value of every feasible kit (the rule off)
    free_pairs: list = field(default_factory=list)
    kits: int = 0
    eligible: int = 0


def oracle(prof: EvalProfile, items: list, *, setup: str = "stick", buffset: Any = None, any_rule: str = "explicit", keep: Any = None) -> Oracle:
    """The best value, among the feasible kits that count at least ``min(H*, room)`` of worn haste, over every kit and buff set of the pool (see the module docstring), and the best value of every feasible kit (the rule off).
    ``keep(kit)`` says whether a kit (the list of its worn items) meets the hard conditions of the case that the enumeration does not know (an item that is not owned, a requirement)."""
    from test_p7haste import TruthSpace

    inst = Instance("case", prof, items, setup, buffset, 0, any_rule)
    space = TruthSpace(inst)
    cap = float(prof.haste_cap)
    kits = []
    for number, combo in enumerate(space.kits):
        kit = space.kit_of(tuple(combo))
        worn_items = [item for item in kit if item is not None]
        lore_keys = [item.key for item in worn_items if item.lore]
        if len(lore_keys) != len(set(lore_keys)):
            continue  # (a Lore key is worn once: two tiers of it in two ears, rings or wrists are no kit)
        if keep is None or keep(worn_items):
            kits.append((number, tuple(combo), max([item.haste for item in worn_items] + [0]), sorted(item.key for item in worn_items)))
    if not kits:
        return Oracle(0, None)
    spells = {tuple(chosen): spell_of(buffset, chosen, prof) for chosen in space.buff_sets}
    hstar = max(counted_worn(best, spell, cap) for spell in spells.values() for _, _, best, _ in kits)
    held, free = Best(), Best()
    eligible = 0
    for chosen in space.buff_sets:
        spell = spells[tuple(chosen)]
        bar = min(hstar, max(0.0, cap - spell))
        values = space.values(chosen)
        for number, combo, best, names in kits:
            label = (names, tuple(chosen))
            exact = lambda combo=combo, chosen=chosen: space.exact(combo, chosen)  # noqa: E731
            free.offer(float(values[number]), exact, label)
            if counted_worn(best, spell, cap) >= bar:
                eligible += 1
                held.offer(float(values[number]), exact, label)
    return Oracle(int(hstar), held.value, held.pairs, free.value, free.pairs, len(kits) * len(space.buff_sets), eligible)


def agree(result: Any, expected: Oracle, label: str = "") -> None:
    """The solver's value is the oracle's, and its kit is the oracle's where the oracle has one."""
    got = result.solution.breakdown.F
    scale = max(F(1), abs(expected.best))
    assert abs(got - expected.best) / scale <= F(1, 10**9), (label, float(got), float(expected.best))
    if len(expected.pairs) == 1:
        keys, chosen = expected.pairs[0]
        assert keys_of(result.solution) == keys and tuple(result.solution.buffs) == tuple(chosen), (label, keys_of(result.solution), keys, result.solution.buffs, chosen)
    else:
        assert (tuple(keys_of(result.solution)), tuple(result.solution.buffs)) in {(tuple(keys), tuple(chosen)) for keys, chosen in expected.pairs}, (label, keys_of(result.solution))
