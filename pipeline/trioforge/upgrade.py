"""The Python reference of the Upgrade tab: Equip now, the farm path, Every slot and the best sets.

The browser reproduces every function here, and a parity test holds it to this module's output. They all work from the
**owned set** (``{ItemVec: count}``: the items the visitor owns, each at the tier of the dump) and the **candidates** (a list
of ``ItemVec``: what could be acquired, each at the tier of the tier mode, see :mod:`trioforge.model.tiers`), under one
profile, weapon setup and buff set. Values are exact (:class:`fractions.Fraction` from the evaluator), never the solver's.

What an addition is
===================

An addition is **one more copy** of a candidate, acquired and worn at the candidate's tier (what it costs to bring it there
is :func:`trioforge.model.tiers.cost_to_reach`; the choice of the addition does not depend on that cost). :func:`classify`
tells three kinds from what is owned:

* ``copy``: the candidate is owned at its tier. One more copy may be worn above the count (a Lore copy adds nothing, and a
  Lore candidate that is owned is left out);
* ``upgrade``: the visitor owns the same key at a lower tier. The candidate is an upgrade of one copy, the highest tier
  below it (the cheapest merge): that copy becomes the candidate, so the key has no more copies than before;
* ``new``: any other candidate, including one below every owned tier of its key (another copy, at its tier).

The owned counts after an addition: a copy or a new item adds 1 to its ident; an upgrade takes 1 from the source's ident and
adds 1 to the target's. This is the whole of the semantics, and the builder's options (``owned_caps``, ``new_keys``,
``max_new``, ``upgrades``) express it as rows (see :mod:`trioforge.solver.model`).

**A set of k additions** (:func:`best_sets`) is any k additions in any order, each classified against what the ones before it
left owned, as a step of the path is. So the first k steps of the path are always one of the sets, and a set may upgrade an
owned copy and then add copies of the upgrade: the upgraded item is owned by then, so each further copy of it is a ``copy``,
one addition each. Only the first copy of an upgrade's target is made from the owned source; making two from two copies of the
source would cost as many additions as one upgrade and one copy and leave fewer of the source, so the builder has no such
option. Each candidate is classified against the owned set the session starts with, and the tier modes offer one candidate
per key; two candidates of one key (say two tiers above an owned copy) would not give a set every order a path has, because
a later one would stay an upgrade of the copy that an earlier one used.

The functions
=============

* :func:`equip_now`: the best kit from the owned items alone, each worn at most as often as it is owned.
* :func:`farm_path`: step 1 is the exact best single addition (the best kit when exactly one addition may be made); each
  later step is the exact best single addition after the steps before it, the step's item having joined the owned set as the
  kind above says. The path ends after ``steps`` steps or when no addition is worth showing: with the rule ``haste.wear_best`` off a step always gains (an addition that does not improve the value is no step); with it on a step is shown by the
  definition below, and its gain can be 0 or negative. Of additions of exactly the same value the first by ``(key, tier)`` is the step's, in the canonical solve and in the browser's solve alike (see below).
  The label the page gives it: "Each step is the single best addition after the steps before it".
* **Of equal additions** (a step whose best value is the value of more than one addition, exactly): the step takes the one with the smallest ``(key, tier)`` (the candidates are one to a key). The
  solve of a step gives one of them, which one is the solver's path (the canonical solve takes the one of the kit that comes first in the order of kits, :mod:`trioforge.solver.solve`, which can be
  another key), so after it the step looks for a smaller one: the same program with only the candidates before the one found on offer, held to **the bar of the step's program** (with the rule on: see :func:`_earlier_equal`), and, if its best value is
  exactly the step's, the smaller addition it found is taken and the look goes on from it, until none ties. The step's kit is then the solve of that one addition alone (canonical when the path is). Both engines do this
  (``farmPath`` of ``path.js``), so the path of a visitor's browser, which runs no tie stage, is the path of the reference; the look is the solves of the same pool with the other candidates held
  at none (``owned_caps``), and they are not part of what a fixture records.
* :func:`best_sets`: the best kit when up to ``k`` additions may be made at once (sets, not a path: the best 2 can be worth
  more than the first two steps, and never less, with one candidate per key, as the tier modes give).
* :func:`every_slot`: for each of the 22 places, the exact gain of swapping one item in with the rest of the kit held fixed
  ("Swap only this slot"). The items on offer are the candidates and the items the visitor owns, and the copies are counted:
  a candidate has no limit (the swap means getting another copy), while an owned item that is not a candidate is a swap only
  while the visitor owns more of it than the kit wears in its other places (see :func:`every_slot`). A swap that cannot be made
  without moving another item (a two-hander over a worn off hand) is not offered.

**The weapon index is taken at the haste the kit counts.** Every solve is the truthful one of
:func:`trioforge.solver.haste.solve_scenario`: the kit is valued at the spell haste it takes and the worn haste it wears, and
the optimum is the best of those values, so the value of a kit is a function of the kit alone and never changes between Equip
now and a step: a step's gain is never a revaluation of the kit it started from. Every slot values each swap the same way, at
the haste the swapped kit counts (a haste item swapped in or out changes what the weapons are worth). Pass the caller's
``options`` with ``haste_assumed`` set to fix one haste for the whole session instead (:func:`session_haste` then returns
it, and every function values every kit at it, as before).

**The rule ``haste.wear_best``** (``options.wear_best_haste``, the build of the profile: see :mod:`trioforge.solver.haste`) holds every best-kit solve of this module. Equip now (the owned items), a step (the owned items and one addition) and a set (the owned
items and up to k additions) are each held to the highest worn haste H* of **their own program**, which is the bar B of that program. The look for an earlier equal addition, the solve of the earlier addition alone and the question below are held to the bar of the
step's program and work out none of their own. A program that may add an item that counts more haste than anything owned has a higher bar than Equip now, so its best kit can be worth **less** than the kit the visitor owns: the kit of Equip now does not meet the
bar of that program, and the best kit that does may lose value.

**What is shown.** Let P be the program of a step (the owned items and at most one addition) or of a set (the owned items and at most k additions), B its bar, F the value of its best kit and ``before`` the value before it (Equip now's, or the previous step's). **A step or a
set is shown only if no kit of P that adds nothing is worth as much as F.** Otherwise nothing is shown: the path ends ``no-gain`` and the set is the empty one, with Equip now's kit and a gain of 0. A shown step has the gain ``F - before`` **of any sign, 0 included**: a step
that brings the haste item and costs value is shown with its negative gain (a loss is shown as a loss: it is never called a gain and never dropped), and a step that brings the haste item at no change of value is shown with a gain of 0, since the owned items cannot wear the
bar by themselves. What a kit "adds" is the acquisitions it makes, so a kit of P that adds nothing is a kit of the owned items alone that counts at least ``min(B, room)`` of worn haste (``room`` is what its own spell haste leaves under the cap). With the rule off a step is a step
when it gains (``gain > 0``), no question is solved, and nothing is different from before. How it is decided (a held build; a best kit that acquires nothing is not shown):

1. ``gain > 0`` and B is at least the bar of the step before (0 for the first step and for a set): shown, with no further solve (a kit that adds nothing is a kit of the program before, which that program's best kit beat).
2. ``gain <= 0`` and the kit before meets B (:func:`_meets_bar`): not shown, with no further solve (the kit before is a kit of P that adds nothing, and it is worth at least F: it is what the question below would answer).
3. Otherwise the question is solved: the program P on the step's own pruned pool with every candidate held at none, plain, held to B, with the answer "no kit" allowed. It has no kit: shown. Its best value Z is below F: shown. Z is F or more: not shown.

The decision reads only F, ``before``, B and Z, never which of several kits of equal value a solve returned, so the plain and the canonical path agree. Under a deadline a best kit that is not proven is "best found, not proven optimal" when it is shown, and "not found in time"
when it is not shown, and so is a step whose question could not be answered (no time left for it, or it ended on its time: the path ends ``time``). The look for an earlier equal addition runs only for a shown step, so every kit of P worth F adds exactly one item; a kit of
the look that is worth F and acquires nothing is a ``RuntimeError``.

What the functions did and do:

* :func:`farm_steps` took a step only when it gained (``gain <= 0`` ended the path as ``no-gain``, which was never a loss: a program that holds the previous kit cannot do worse). With the rule on a step is shown by the definition above, **whatever the sign of its gain**.
  The path ends ``no-gain`` when no addition is shown.
* :func:`best_sets` gave Equip now's kit and a gain of 0 when no set improved the value (the set is then empty). With the rule on a set is shown by the definition above, with a **negative ``gain`` when it costs value**: Equip now's kit is not an answer of that program when it
  does not meet its bar. With the rule off nothing is different.
* :func:`equip_now` is the best kit of the owned items under the bar of the owned items (it wears the best owned haste); nothing else changes.
* :func:`every_slot` values the swaps of a **given** kit, and is not held to the rule: a swap that drops the haste item is valued as it is, and so can show a gain that Equip now, which is held to it, does not have. Given the bar of
  Equip now (:func:`equip_now_and_bar`), it marks the swaps whose kit counts less worn haste than the owned items can (``Swap.below_haste``), so that the page can say why.

**Pruning** (:func:`trioforge.solver.prune.prune`, owned-aware): each step prunes its own pool, because what is owned and
which candidates are upgrades changes from step to step. Owned items are never pruned. It changes no value (``prune_pool=False``
turns it off, for the tests that show so).
"""

from __future__ import annotations

import math
import time
from collections import Counter
from collections.abc import Callable, Collection, Generator, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from fractions import Fraction
from typing import Any

from trioforge import rules as rules_module
from trioforge.classes import CLASS_CODES
from trioforge.model import formulas as fm
from trioforge.model import weapons as wp
from trioforge.model.buffs import BuffSet
from trioforge.model.items import SLOT_GROUPS, SLOT_INSTANCES, ItemVec, at_tier
from trioforge.model.tiers import arrival_tier, cost_to_reach, tier_for_mode
from trioforge.solver.haste import solve_scenario

_look_scenario = solve_scenario  # the solves of the look for an earlier equal addition: the same function under a name that the recorder of the fixtures does not replace (it records the solves a step is made from)
_none_scenario = solve_scenario  # the solve of the question "does a kit that adds nothing come as close?" (see :func:`_shown`): under a name of its own, so that neither the recorder of the fixtures nor a spy on the look counts it
from trioforge.solver.model import BuildOptions, eval_buff_totals, held_to_best_haste, ident
from trioforge.solver.prune import prune
from trioforge.solver.solve import Solution, solve, solve_canonical

__all__ = [
    "LABEL_NO_INCUMBENT",
    "LABEL_TIME_LIMIT",
    "Acquisition",
    "BestSet",
    "OutOfTime",
    "SlotRow",
    "Step",
    "Swap",
    "UnknownItem",
    "arrival_tier",
    "best_sets",
    "catalog_index",
    "classify",
    "cost_to_reach",
    "equip_now",
    "equip_now_and_bar",
    "every_slot",
    "farm_path",
    "farm_steps",
    "mode_candidates",
    "owned_set",
    "scored_candidates",
    "session_haste",
    "tier_for_mode",
    "usable_by",
]

#: what the browser says of an answer whose solve ran out of time (LABEL_TIME_LIMIT and LABEL_NO_INCUMBENT of engine/protocol.js): a kit that is the best found and not proven, and none found
LABEL_TIME_LIMIT = "best found, not proven optimal"
LABEL_NO_INCUMBENT = "not found in time"
KINDS = ("new", "copy", "upgrade")
WEARABLE_SLOTS = frozenset(name for name, _ in SLOT_GROUPS)  # the groups an item can list (Any too)
HANDS = ("PRIMARY", "SECONDARY")
SECONDARY_INDEX = SLOT_INSTANCES.index("SECONDARY")
PRIMARY_INDEX = SLOT_INSTANCES.index("PRIMARY")


# ---- the records -------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Acquisition:
    """One thing to acquire: ``item`` (at the tier it is brought to), its ``kind`` and, for an ``upgrade``, the tier
    (``source_tier``) of the owned copy it is made from. The cost of reaching the tier is
    ``cost_to_reach(record, source_tier if upgrade else arrival, item.tier, D)``. In a set, every wear of an upgrade's target
    after the first is a ``copy`` of the target."""

    item: ItemVec
    kind: str
    source_tier: int | None


@dataclass(frozen=True)
class Step:
    """One step of the farm path: the addition, the value after it and the owned set after it.

    ``F`` is the exact value of ``solution.kit`` and ``gain`` is ``F`` minus the value before the step (an exact fraction, so
    the gains add up to the difference of the values). It is above 0, **except under the rule ``haste.wear_best``** (see the module docstring: a step is shown only if no kit of its program that adds nothing is worth as much as ``F``), where a step that
    brings the haste item the kit of the step must wear has a ``gain`` of **0** (the value is the same) or a **negative** one (it costs value: a loss, shown as one). ``owned`` is the owned set after the step as sorted
    ``(ident, count)`` pairs and ``haste_assumed`` the haste the value of the step assumes (the haste its kit counts, or
    the one haste the options fix).

    ``status`` and ``label`` are those of the solve of the step: ``optimal`` and no label, or ``time_limit`` and "best found, not proven optimal" for a step the solver was stopped in
    (found, with the exact value of the kit it had), which ends the path. A step that was **not found** (the solve ran out of time with no kit, or with one that adds nothing, which the time does not let
    it call the best) has no ``item``, ``kind``, ``F`` or ``gain`` and the label "not found in time"; it ends the path too."""

    index: int
    item: ItemVec | None
    kind: str | None
    source_tier: int | None
    F: Fraction | None
    gain: Fraction | None
    haste_assumed: int | None
    owned: tuple[tuple[str, int], ...]
    solution: Solution | None
    status: str = "optimal"
    label: str | None = None


@dataclass(frozen=True)
class BestSet:
    """The best kit when up to ``k`` additions are made at once: what to acquire (``acquisitions``, empty when nothing
    improves the value), the exact value ``F`` and ``gain`` over Equip now, and the kit (``solution``). Under the rule ``haste.wear_best`` a set is shown only if no kit of its program that adds nothing is worth as much as ``F`` (see the module docstring), and its
    ``gain`` can be **0** or **negative**: the best kit of the program wears the highest haste it can, and that can cost value (a loss, shown as one).

    ``status`` and ``label`` are those of the solve: ``optimal``, or ``time_limit`` with "best found, not proven optimal" for a set whose kit adds something and was not proven the best. A set that was
    **not found** in the time (no Equip now to count a gain from, no kit, or a kit that adds nothing and a solve that cannot say that nothing does) has no ``F``, ``gain`` or acquisitions, the status
    ``time_limit`` and the label "not found in time"."""

    k: int
    acquisitions: tuple[Acquisition, ...]
    F: Fraction | None
    gain: Fraction | None
    haste_assumed: int | None
    solution: Solution | None
    status: str = "optimal"
    label: str | None = None


@dataclass(frozen=True)
class Swap:
    """Swapping ``item`` into one place: ``delta`` is the exact change of the value (negative for a worse item). ``below_haste`` says that the swapped kit counts less worn haste than the owned items can (than ``min(bar, room)``:
    see :func:`every_slot`): it is true only for a build that the rule ``haste.wear_best`` holds and only when :func:`every_slot` was given the bar, so it says why a swap can score higher than Equip now, which is held to the rule."""

    item: ItemVec
    delta: Fraction
    below_haste: bool = False


@dataclass(frozen=True)
class SlotRow:
    """One place of the kit: its name, its index in the kit, what is worn there and the best swaps (best gain first)."""

    place: str
    index: int
    current: ItemVec | None
    swaps: tuple[Swap, ...]


# ---- the owned set ----------------------------------------------------------------------------------------------------


class _Owned:
    """The owned items by ident, counts of at least 1 (a count of 0 is not owned)."""

    def __init__(self, owned: Mapping[ItemVec, int]) -> None:
        self.items: dict[str, ItemVec] = {}
        self.counts: dict[str, int] = {}
        for item, count in owned.items():
            if type(count) is not int or count < 0:
                raise ValueError(f"the count of {item.key} (tier {item.tier}) is a whole number of at least 0, not {count!r}")
            if count == 0:
                continue
            name = ident(item.key, item.tier)
            if name in self.items:
                raise ValueError(f"{item.key} at tier {item.tier} is owned twice (give one count)")
            self.items[name] = item
            self.counts[name] = count

    def tiers(self, key: str) -> list[int]:
        return [item.tier for name, item in self.items.items() if item.key == key]

    def classify(self, item: ItemVec) -> tuple[str, int | None]:
        if ident(item.key, item.tier) in self.counts:
            return "copy", None
        lower = [tier for tier in self.tiers(item.key) if tier < item.tier]
        if lower:
            return "upgrade", max(lower)
        return "new", None

    def add(self, item: ItemVec) -> None:
        name = ident(item.key, item.tier)
        self.items.setdefault(name, item)
        self.counts[name] = self.counts.get(name, 0) + 1

    def take(self, key: str, tier: int) -> None:
        name = ident(key, tier)
        self.counts[name] -= 1
        if self.counts[name] == 0:
            del self.counts[name], self.items[name]

    def snapshot(self) -> tuple[tuple[str, int], ...]:
        return tuple(sorted(self.counts.items()))


def classify(item: ItemVec, owned: Mapping[ItemVec, int]) -> tuple[str, int | None]:
    """``(kind, source tier)`` of a candidate against the owned set (see the module docstring): ``("copy", None)`` for one
    owned at its tier, ``("upgrade", tier)`` for the same key owned below it (the highest such tier), else ``("new", None)``.
    A Lore copy is a ``copy`` whose acquisition adds nothing; the functions leave it out."""
    return _Owned(owned).classify(item)


# ---- options, haste, eligibility ---------------------------------------------------------------------------------------


def _base_options(options: BuildOptions | None) -> BuildOptions:
    opts = BuildOptions() if options is None else options
    if opts.owned_caps or opts.new_keys or opts.max_new is not None or opts.upgrades:
        raise ValueError("owned_caps, new_keys, max_new and upgrades are set by the functions of this module, not by the caller")
    return opts


class _Usable:
    """Whether the profile can use an item at all: a class of the trio, a deity it admits, a race it allows. The builder's
    own test (``_Builder._collect``), written out again for the items that never reach a builder."""

    def __init__(self, profile: Any) -> None:
        pools = fm.compile_profile(profile).pools
        self.trio = frozenset(spec.cls for spec in pools["HP"])
        self.by_class = self.trio <= set(CLASS_CODES)
        self.deity = getattr(profile, "deity", None)
        self.race = getattr(profile, "race", None)

    def __call__(self, item: ItemVec) -> bool:
        if self.by_class and not (item.classes & self.trio):
            return False
        if item.deity is not None and (self.deity is None or self.deity not in item.deity):
            return False
        return self.race is None or item.races is None or self.race in item.races


def session_haste(
    profile: Any, owned: Mapping[ItemVec, int], candidates: Iterable[ItemVec], setup: str | None,
    buffset: BuffSet | None = None, options: BuildOptions | None = None,
) -> int | None:
    """The one haste percent the session values every kit at: ``options.haste_assumed`` when the caller gave one, else None,
    which means that every kit is valued at the haste it counts itself (see the module docstring). The other arguments are
    those of the functions of this module and decide nothing; they stay so that a caller need not change."""
    return (BuildOptions() if options is None else options).haste_assumed


def _haste_of(solution: Solution, options: BuildOptions) -> int:
    """The haste percent the value of a solution assumes: the one the options fix, else the haste its kit counts."""
    if options.haste_assumed is not None:
        return options.haste_assumed
    return int(solution.breakdown.totals["haste"]["counted"])


# ---- one model, one solve ------------------------------------------------------------------------------------------------


class _Clock:
    """The time left of a call: ``deadline`` is a reading of ``clock`` (``time.perf_counter`` unless the caller says), or None for no limit. A solve made with one is given the time that is left to every program it
    makes (the levels of the truthful solve, and the second stage of the canonical one), as the whole of a call is held to its deadline."""

    def __init__(self, deadline: float | None = None, clock: Callable[[], float] = time.perf_counter) -> None:
        self.deadline, self.clock = deadline, clock

    @property
    def limited(self) -> bool:
        return self.deadline is not None

    def left(self) -> float:
        return math.inf if self.deadline is None else self.deadline - self.clock()

    def out(self) -> bool:
        return self.left() <= 0

    def solver(self, canonical: bool) -> Callable[..., Solution]:
        def limited(milp: Any, cutoff: float | None = None, **_: Any) -> Solution:  # ("cutoff" is in its signature: the levels of a truthful solve are told the value a kit must reach)
            made = solve_canonical if canonical else solve
            return made(milp, time_limit=max(0.0, self.left()), cutoff=cutoff)

        return limited


class _TimeUp(Exception):
    """The budget was gone between the plan of a solve and the solve (nothing of it is begun then)."""


class OutOfTime(Exception):
    """The deadline of a call came before it was done: what it had made is not given (:func:`every_slot`)."""


def _solved(
    profile: Any, pool: Sequence[ItemVec], setup: str | None, buffset: BuffSet | None, options: BuildOptions, canonical: bool,
    scenario: Any = None, timer: _Clock | None = None, *, step_bar: int | None = None, infeasible_ok: bool = False,
) -> tuple[Solution, int]:
    """The truthful solve of one pool (see the module docstring) and the bar it was held to (the H* of its program: 0 for a solve the rule ``haste.wear_best`` does not hold): the best kit valued at the haste it counts, or at the fixed
    haste of ``options.haste_assumed``. ``scenario`` is the function that makes it (the module's ``solve_scenario`` when None). With a ``timer`` that has a deadline the solve is held to it and the
    solution is whatever the solver ended with (``time_limit``, with or without a kit); with none the solve has no limit and anything but ``optimal`` is a ``RuntimeError``, but for ``infeasible`` when ``infeasible_ok`` says
    that a program with no kit is an answer. ``step_bar`` is the bar of the program of a step, for the question of :func:`_shown`, a solve of the look for an earlier equal addition and the solve of the earlier addition alone (see ``solve_scenario``, whose ``given_bar`` it becomes: this is the one
    place of the package that gives it to a solve, and the three places that pass a bar here are named by a test)."""
    made = solve_scenario if scenario is None else scenario
    held = {} if step_bar is None else dict(given_bar=step_bar)  # (a keyword only when there is a bar to hold the solve to: a solve of a build the rule does not hold is made as it was)
    if timer is not None and timer.limited:
        found = made(profile, pool, setup, buffset, options, solver=timer.solver(canonical), time_limit=max(0.0, timer.left()), **held)  # (what is left now: the solve of the bar, the first of its solves, is held to it too; the programs take what is left when they are made)
        return found.solution, found.bar
    found = made(profile, pool, setup, buffset, options, solver=solve_canonical if canonical else solve, **held)
    solution = found.solution
    if solution.status != "optimal" and not (infeasible_ok and solution.status == "infeasible"):
        raise RuntimeError(f"the solver ended with status {solution.status!r}, not optimal (no time limit is set)")
    return solution, found.bar


def _solve(
    profile: Any, pool: Sequence[ItemVec], setup: str | None, buffset: BuffSet | None, options: BuildOptions, canonical: bool,
    scenario: Any = None, timer: _Clock | None = None,
) -> Solution:
    """The solution of :func:`_solved`, without the bar."""
    return _solved(profile, pool, setup, buffset, options, canonical, scenario, timer)[0]


def _counts_bar(compiled: Any, breakdown: Any, bar: int) -> bool:
    """Whether a kit with this ``breakdown`` counts at least ``min(bar, room)`` of worn haste, ``room`` being what the spell haste of its own buffs leaves under the cap of the compiled profile (so a kit that takes a haste
    spell needs only as much worn haste as is left): the test of :func:`_meets_bar`, for a breakdown that is not a solution's (the swaps of :func:`every_slot`)."""
    haste = breakdown.totals["haste"]
    room = max(0, compiled.haste_cap - haste["spell"])
    return haste["worn_counted"] >= min(bar, room)


def _meets_bar(profile: Any, solution: Solution, bar: int) -> bool:
    """Whether the kit of ``solution`` is a kit of a program whose bar is ``bar`` (the rule ``haste.wear_best``): it counts at least ``min(bar, room)`` of worn haste, ``room`` being what the spell haste of its own buffs leaves
    under the cap of the profile (so a kit that takes a haste spell needs only as much worn haste as is left)."""
    return _counts_bar(fm.compile_profile(profile), solution.breakdown, bar)


def equip_now_and_bar(
    profile: Any, owned: Mapping[ItemVec, int], setup: str | None, buffset: BuffSet | None = None,
    options: BuildOptions | None = None, *, canonical: bool = True, deadline: float | None = None, clock: Callable[[], float] = time.perf_counter,
) -> tuple[Solution, int]:
    """:func:`equip_now` and the bar the solve held it to: ``(solution, bar)``, the bar being the H* of Equip now's program (0 for a build that the rule ``haste.wear_best`` does not hold, and for a solve whose bar was not found
    in time). It is the one solve of :func:`equip_now`, so the bar is the very one its kit was held to: it is solved before any kit, so it is the true H* of the owned items even when the status of the solution is
    ``time_limit`` with a kit (a kit that was found is a kit of the program, which meets the bar). :func:`every_slot` is given it (``bar``) to say which swaps do not wear the best haste the visitor owns."""
    ledger = _Owned(owned)
    opts = replace(_base_options(options), owned_caps=dict(ledger.counts) or None)
    return _solved(profile, list(ledger.items.values()), setup, buffset, opts, canonical, None, _Clock(deadline, clock))


def equip_now(
    profile: Any, owned: Mapping[ItemVec, int], setup: str | None, buffset: BuffSet | None = None,
    options: BuildOptions | None = None, *, canonical: bool = True, deadline: float | None = None, clock: Callable[[], float] = time.perf_counter,
) -> Solution:
    """The best kit from the owned items at their tiers, each worn at most as often as it is owned (the value is exact:
    ``solution.breakdown.F``). Without ``options.haste_assumed`` the kit is valued at the haste it counts. ``canonical=False`` skips the tie stage.

    With a ``deadline`` (a reading of ``clock``) the solve is held to it and the solution is what the solver ended with: its ``status`` may be ``time_limit`` and its ``kit`` None (no kit found in time). The solution of
    :func:`equip_now_and_bar`, without its bar."""
    return equip_now_and_bar(profile, owned, setup, buffset, options, canonical=canonical, deadline=deadline, clock=clock)[0]


class _Plan:
    """The pool and the owned-item options for one Best-k solve, from the owned set and the candidates."""

    def __init__(self, ledger: _Owned, candidates: Sequence[ItemVec]) -> None:
        self.pool: dict[str, ItemVec] = dict(ledger.items)
        self.caps: dict[str, int] = dict(ledger.counts)
        self.news: set[str] = set()
        self.ups: dict[str, str] = {}
        self.kinds: dict[str, tuple[str, int | None]] = {}
        self.cands: dict[str, ItemVec] = {}  # every candidate by ident (a copy or a Lore copy too), for the order of the equal additions
        for cand in sorted(candidates, key=lambda c: (c.key, c.tier)):
            name = ident(cand.key, cand.tier)
            self.cands[name] = cand
            kind, source = ledger.classify(cand)
            if kind == "copy":
                if not cand.lore:  # a Lore copy adds nothing
                    self.news.add(name)
                    self.kinds[name] = (kind, source)
                continue
            self.pool[name] = cand
            self.kinds[name] = (kind, source)
            if kind == "upgrade":
                self.ups[name] = ident(cand.key, source)
            else:
                self.news.add(name)

    def options(self, base: BuildOptions, pool: Sequence[ItemVec], max_new: int, only: Collection[str] | None = None) -> BuildOptions:
        """The options for ``pool`` (the whole pool of this solve or a pruned one): idents that are no longer in it are left out. With ``only``, only those candidates are on
        offer: the others are not new items or upgrade targets any more, a candidate that is not owned is held at none (a count of 0 in ``owned_caps``) and one that is owned has no copy
        beyond its count."""
        present = {ident(item.key, item.tier) for item in pool}
        caps = dict(self.caps)
        news = {n for n in self.news if n in present}
        ups = {t: s for t, s in self.ups.items() if t in present}
        if only is not None:
            for name in sorted((news | set(ups)) - set(only)):
                caps.setdefault(name, 0)
            news = {n for n in news if n in only}
            ups = {t: s for t, s in ups.items() if t in only}
        return replace(base, owned_caps=caps or None, new_keys=frozenset(news), max_new=max_new, upgrades=ups or None)

    def before(self, limit: tuple[str, int]) -> set[str]:
        """The idents of the candidates that come before ``limit`` (a ``(key, tier)``): the ones the look for an earlier equal addition puts on offer."""
        return {name for name, cand in self.cands.items() if (cand.key, cand.tier) < limit}


def _candidates(candidates: Iterable[ItemVec]) -> list[ItemVec]:
    out, seen = [], set()
    for cand in candidates:
        name = ident(cand.key, cand.tier)
        if name in seen:
            raise ValueError(f"{cand.key} at tier {cand.tier} is offered twice")
        seen.add(name)
        out.append(cand)
    return out


def _best_additions(
    profile: Any, ledger: _Owned, candidates: Sequence[ItemVec], setup: str | None, buffset: BuffSet | None,
    session: BuildOptions, max_new: int, canonical: bool, prune_pool: bool, timer: _Clock | None = None,
) -> tuple[Solution, _Plan, list[ItemVec], int] | None:
    """The best kit when up to ``max_new`` additions are made, the plan it was solved under, the pool it was solved on (the
    pruned one) and the bar of the program (its H*, 0 when the rule does not hold the build); None when the candidates offer no addition at all. With a ``timer`` that has a deadline nothing of the solve is begun once the time is gone (:class:`_TimeUp`, after the pruning), and
    the solution is what the solver ended with."""
    plan = _Plan(ledger, candidates)
    if not plan.news and not plan.ups:
        return None
    pool = list(plan.pool.values())
    if prune_pool:
        pool = prune(
            pool, profile, None, setup, buffset, plan.options(session, pool, max_new), owned=frozenset(plan.caps)
        )
    if timer is not None and timer.out():
        raise _TimeUp
    solution, bar = _solved(profile, pool, setup, buffset, plan.options(session, pool, max_new), canonical, None, timer)
    return solution, plan, pool, bar


def _acquired(solution: Solution, plan: _Plan, ledger: _Owned) -> list[Acquisition]:
    """What the kit acquires, in this order: the upgrade targets worn (the first wear of each is its ``upgrade``, followed by
    a ``copy`` of the target for every other wear), then the new items worn, then the wears above the count of the duplicates
    (the first wear of each of a duplicate's upgrade targets shares one of its copies). Each group is sorted by ident."""
    wears = Counter(ident(i.key, i.tier) for i in solution.kit if i is not None)
    found: list[Acquisition] = []
    for name in sorted(plan.ups):
        if wears[name]:
            item = plan.pool[name]
            found.append(Acquisition(item, *plan.kinds[name]))
            found += [Acquisition(item, "copy", None) for _ in range(wears[name] - 1)]
    for name in sorted(plan.news):
        if name not in ledger.counts:
            found += [Acquisition(plan.pool[name], *plan.kinds[name]) for _ in range(wears[name])]
    for name in sorted(plan.news):
        if name in ledger.counts:
            shared = wears[name] + sum(1 for t, source in plan.ups.items() if source == name and wears[t])
            item = plan.pool.get(name) or ledger.items[name]
            found += [Acquisition(item, *plan.kinds[name]) for _ in range(max(0, shared - ledger.counts[name]))]
    return found


def _join(ledger: _Owned, found: Acquisition) -> None:
    """The owned set after an acquisition (see the module docstring)."""
    if found.kind == "upgrade":
        ledger.take(found.item.key, found.source_tier)
    ledger.add(found.item)


def _shown(
    profile: Any, plan: _Plan, pool: Sequence[ItemVec], setup: str | None, buffset: BuffSet | None, session: BuildOptions, max_new: int,
    solution: Solution, before: Fraction, before_kit: Solution, bar: int, previous_bar: int, timer: _Clock | None,
) -> bool | None:
    """Whether the step (``max_new`` 1) or the set (``max_new`` k) whose best kit is ``solution`` is shown, for a kit that acquires something (a kit that acquires nothing is never shown): True or False, and None when the time did not let it be known.

    It is shown only if no kit of the program that adds nothing is worth as much as ``solution`` (see the module docstring). ``before`` is the value before the step and ``before_kit`` the kit it is the value of (Equip now's, or the step before's), ``bar`` the
    bar of this program and ``previous_bar`` the bar of the program before it (0 for the first step and for a set). With the rule off (a build the options do not hold) it is ``gain > 0`` and nothing is solved. Held:

    1. ``gain > 0`` and ``bar >= previous_bar``: shown, no further solve. A kit that adds nothing is a kit of the program before (it meets a bar that is at least as high as that one's) and that program's best kit, worth ``before``, is worth less than this.
    2. ``gain <= 0`` and the kit before meets ``bar``: not shown, no further solve. The kit before is a kit of this program that adds nothing and is worth ``before``, which is at least the best value of the program: it is what the question of 3 answers.
    3. Otherwise the question is solved: the same program on the same (pruned) pool with every candidate held at none (``plan.options(..., only=frozenset())``), a plain solve held to ``bar``, with "no kit" an answer. No kit: shown. Its value is below the best
       value: shown. Else not shown. The solve is made under a scenario of its own (``_none_scenario``). It ends on its time, or no time is left for it: None.

    The decision reads the best value, ``before``, the bars and the value of the question, never which of several kits of equal value a solve returned, so the plain and the canonical path agree."""
    gain = solution.breakdown.F - before
    if not held_to_best_haste(profile, session):
        return gain > 0
    if gain > 0 and bar >= previous_bar:
        return True
    if gain <= 0 and _meets_bar(profile, before_kit, bar):
        return False
    if timer is not None and timer.out():
        return None
    nothing, _ = _solved(
        profile, pool, setup, buffset, plan.options(session, pool, max_new, only=frozenset()), False, _none_scenario, timer, step_bar=bar, infeasible_ok=True
    )
    if nothing.status == "infeasible":  # (no kit of the owned items alone meets the bar: every kit of the program adds something)
        return True
    if nothing.status == "time_limit":  # (not proven: the best value that adds nothing is not known)
        return None
    if nothing.status != "optimal" or nothing.kit is None or nothing.breakdown is None:
        raise RuntimeError(f"the solver ended with status {nothing.status!r}, not optimal or infeasible")
    return nothing.breakdown.F < solution.breakdown.F


# ---- the farm path ------------------------------------------------------------------------------------------------------


def _earlier_equal(
    profile: Any, ledger: _Owned, plan: _Plan, pool: Sequence[ItemVec], setup: str | None, buffset: BuffSet | None, session: BuildOptions,
    chosen: Acquisition, best: Fraction, bar: int = 0, timer: _Clock | None = None,
) -> tuple[Acquisition | None, bool, Solution | None]:
    """``(addition, ran_out, answer)``: the first by ``(key, tier)`` of the additions worth exactly ``best`` (the value of the step) when one comes before ``chosen``, else None; ``ran_out`` is true when a solve of the look
    had no time or did not end proven and the look stopped (what it had found stands); ``answer`` is the solve of the look that found the addition (its kit is a kit of that addition, and not canonical). The program of the step is
    solved again with only the candidates before the addition found on offer (the other ones held at none, on the same pool), and if its best value is ``best`` its addition is the next to look
    before, until the best value is less or there is no kit (it is never more: the kits of a solve of the look are kits of the step's program, which ``best`` is the best of, because the look is held to the step's bar, see below).
    The solves are plain ones (no tie stage): which addition of the equal ones such a solve gives does not matter, the look goes on from it, and the first of them is the end of it.

    **The look runs only for a shown step** (see the module docstring: shown only if no kit of the step's program that adds nothing is worth as much as the step), so **every kit of the step's program that is worth ``best`` adds exactly one item**, and the
    look may return only such an addition. A solve of the look whose kit is worth ``best`` and acquires nothing is a ``RuntimeError`` (the step would not have been shown), and so is one that acquires more than one item.

    **The look is the step's own program with the candidates held at none, so every solve of it is held to ``bar``, the bar of the step's program** (the H* of its feasible kits, 0 when the rule does not hold the build). This is the one
    exception to "each solve works out the bar of its own": a program with fewer candidates on offer has a lower H* of its own, so a solve that worked it out would look for kits that are not kits of the step's program (kits that
    count less worn haste than the step's), and where the value does not depend on haste (a weight of zero on haste and on damage) such a kit is worth exactly ``best``, and would be taken for the step, or add nothing and raise. A look
    whose program has no kit under the bar (no earlier candidate can bring the worn haste that the step's program needs) has found nothing: it ends, and what it had found stands."""
    found: Acquisition | None = None
    answer: Solution | None = None
    limit = (chosen.item.key, chosen.item.tier)
    held = held_to_best_haste(profile, session)
    while True:
        offered = plan.before(limit) & {ident(item.key, item.tier) for item in pool}
        if not offered:
            return found, False, answer
        if timer is not None and timer.out():
            return found, True, answer
        solution, _ = _solved(
            profile, pool, setup, buffset, plan.options(session, pool, 1, only=offered), False, _look_scenario, timer, step_bar=bar if held else None, infeasible_ok=True
        )
        if solution.status == "infeasible":  # (no kit of the step's program is left on offer: nothing earlier)
            return found, False, answer
        if timer is not None and timer.limited and (solution.status != "optimal" or solution.kit is None):
            return found, True, answer
        if solution.breakdown.F != best:
            return found, False, answer
        acquired = _acquired(solution, plan, ledger)
        if not acquired:  # (a kit of exactly the step's value that adds nothing: a step is shown only if there is none)
            raise RuntimeError("the look for an earlier equal addition found a kit worth the value of the step that adds nothing, but a step is shown only when no such kit is worth as much")
        if len(acquired) != 1:
            raise RuntimeError(f"the look for an earlier equal addition acquires {len(acquired)} items, not one")
        found, answer = acquired[0], solution
        limit = (found.item.key, found.item.tier)


def _not_found(number: int, ledger: _Owned, solution: Solution | None, session: BuildOptions) -> Step:
    """The step that was not found in its time: no addition, no value, and the label of a solve that ran out of time with nothing."""
    haste = None if solution is None or solution.breakdown is None else _haste_of(solution, session)
    return Step(number, None, None, None, None, None, haste, ledger.snapshot(), solution, "time_limit", LABEL_NO_INCUMBENT)


def farm_steps(
    profile: Any, owned: Mapping[ItemVec, int], candidates: Iterable[ItemVec], setup: str | None,
    buffset: BuffSet | None = None, steps: int = 8, options: BuildOptions | None = None, *, canonical: bool = True,
    prune_pool: bool = True, baseline: Solution | None = None, deadline: float | None = None, clock: Callable[[], float] = time.perf_counter,
    stop: Callable[[], bool] | None = None,
) -> Generator[Step, None, str]:
    """The farm path as a generator: up to ``steps`` steps, each the exact best single addition after the steps before it (see the module docstring), yielded **as it is found** (a step is made when the next
    one is asked for, and not before). The generator **returns** why the path ended: ``limit`` (the steps asked for were made), ``no-gain`` (no addition is shown: with the rule ``haste.wear_best`` off none improves the value, with it on none is shown by the definition of the module docstring; or the candidates offer none), ``time``
    (the deadline came) or ``stopped`` (``stop()`` said yes between two steps); use ``yield from`` to have it. Raises ``ValueError`` for a bad count or step number, a candidate offered twice and owned-item options in
    ``options``, when the first step is asked for.

    ``baseline`` is the Equip now of the path (the value the first step's gain is counted from; the caller may have it already, as the service has: it is Equip now's step); None solves it first, under
    the deadline. A baseline that did not end ``optimal`` ends the path at once (``time``).

    ``deadline`` is the time of the **whole** path, a reading of ``clock`` (``time.perf_counter``): every solve of the path (Equip now, each step, the look for an earlier equal addition) is given what is left of it,
    nothing of a step is begun once it is gone, and the path ends ``time`` as the browser's does (``path.js``). A step found after the solver stopped is yielded with the status ``time_limit`` and the label
    "best found, not proven optimal" when its kit adds something, and ends the path; a step whose solve found no kit, or one that adds nothing which the time does not let it call the best, is yielded as a step that
    was **not found** (``item`` None, the label "not found in time") and ends it too, as is a step whose question (the module docstring) could not be answered in the time. With no deadline there are no such steps. Under the rule a step's ``gain`` can be 0 or negative.

    A step whose addition has an earlier equal one (``_earlier_equal``) is that addition, and its kit is, on the plain path, the look's own answer (the browser's path makes no further solve then); on the canonical
    path the addition is solved alone, canonically, and a solve that runs out of time gives the step up as not found, as the browser's does. A look that runs out of time leaves the step that was proven the best,
    and the path ends ``time``."""
    if type(steps) is not int or steps < 0:
        raise ValueError(f"steps is a whole number of at least 0, not {steps!r}")
    ledger = _Owned(owned)
    offered = _candidates(candidates)
    base = _base_options(options)
    timer = _Clock(deadline, clock)
    if steps == 0:
        return "limit"
    if not offered:
        return "no-gain"
    session = base
    if baseline is None:
        baseline = equip_now(profile, owned, setup, buffset, session, canonical=canonical, deadline=deadline, clock=clock)
    if baseline.status != "optimal" or baseline.breakdown is None:
        return "time"
    before = baseline.breakdown.F
    before_kit = baseline  # (the kit before the step, and the bar of the program it is the best kit of: what a step that changes nothing is judged against)
    previous_bar = 0  # (the bar of the program before: Equip now's is no more than any bar of a step, so the first step's is 0)
    held = held_to_best_haste(profile, session)
    number = 0
    while True:
        if stop is not None and stop():
            return "stopped"
        number += 1
        if number > steps:
            return "limit"
        if timer.out():  # (nothing of a step is begun once the time is gone: not its plan, its pruning, its model, its solve)
            return "time"
        try:
            found = _best_additions(profile, ledger, offered, setup, buffset, session, 1, canonical, prune_pool, timer)
        except _TimeUp:
            return "time"
        if found is None:
            return "no-gain"
        solution, plan, pool, bar = found
        if solution.kit is None or solution.breakdown is None:
            yield _not_found(number, ledger, solution, session)
            return "time"
        acquired = _acquired(solution, plan, ledger)
        gain = solution.breakdown.F - before
        # a step is shown only if no kit of its program that adds nothing is worth as much as its best kit (see _shown): with the rule off that is gain > 0; under it the gain can be 0 or negative, and a loss is shown as one
        shown = _shown(profile, plan, pool, setup, buffset, session, 1, solution, before, before_kit, bar, previous_bar, timer) if acquired else False
        if shown is None:  # (the question could not be answered in the time: the step is not found)
            yield _not_found(number, ledger, solution, session)
            return "time"
        if not shown:
            if solution.status != "optimal":  # (nothing is shown, and the solver cannot say that nothing is)
                yield _not_found(number, ledger, solution, session)
                return "time"
            return "no-gain"
        if len(acquired) != 1:
            raise RuntimeError(f"step {number} acquires {len(acquired)} items, not one: the model admitted too much")
        status = solution.status
        ran_out = False
        if status == "optimal":
            earlier, ran_out, looked = _earlier_equal(profile, ledger, plan, pool, setup, buffset, session, acquired[0], solution.breakdown.F, bar, timer)
            if earlier is not None and looked is not None:  # another addition of exactly the same value comes first: the step is that one
                if canonical:  # (solved alone, canonically: a solve that runs out of time gives up the step, as the browser's does)
                    alone = plan.options(session, pool, 1, only={ident(earlier.item.key, earlier.item.tier)})
                    solution, _ = _solved(profile, pool, setup, buffset, alone, canonical, None, timer, step_bar=bar if held else None)  # (held to the bar of the step's program, as the look was)
                    if timer.limited and (solution.status != "optimal" or solution.kit is None):
                        yield _not_found(number, ledger, solution, session)
                        return "time"
                else:  # (on the plain path its kit is the look's own answer, made already: there is no further solve that could run out of time, and the step that was proven the best stays a step)
                    solution = looked
                acquired = _acquired(solution, plan, ledger)
                if acquired != [earlier] or solution.breakdown.F != before + gain:
                    raise RuntimeError(f"step {number}: the addition that comes first among the equal ones is not worth what the best is")
        _join(ledger, acquired[0])
        before = solution.breakdown.F
        before_kit = solution
        previous_bar = bar
        yield Step(
            number, acquired[0].item, acquired[0].kind, acquired[0].source_tier, before, gain, _haste_of(solution, base),
            ledger.snapshot(), solution, status, None if status == "optimal" else LABEL_TIME_LIMIT,
        )
        if status != "optimal" or ran_out:  # (an addition that is not proven the best is a step, and the time is gone; so it is when the look for an earlier equal one ran out of time)
            return "time"


def farm_path(
    profile: Any, owned: Mapping[ItemVec, int], candidates: Iterable[ItemVec], setup: str | None,
    buffset: BuffSet | None = None, steps: int = 8, options: BuildOptions | None = None, *, canonical: bool = True,
    prune_pool: bool = True,
) -> list[Step]:
    """The farm path: up to ``steps`` steps, each the exact best single addition after the steps before it (see the module
    docstring). Ends early when no addition is shown (with the rule ``haste.wear_best`` off none improves the value; with it on, see the definition in the module docstring). Raises ``ValueError`` for a bad count or step number, a
    candidate offered twice and owned-item options in ``options``. It is the list of :func:`farm_steps`, which yields the steps as they are found and takes a deadline."""
    return list(farm_steps(profile, owned, candidates, setup, buffset, steps, options, canonical=canonical, prune_pool=prune_pool))


def best_sets(
    profile: Any, owned: Mapping[ItemVec, int], candidates: Iterable[ItemVec], k: int, setup: str | None = None,
    buffset: BuffSet | None = None, options: BuildOptions | None = None, *, canonical: bool = True,
    prune_pool: bool = True, baseline: Solution | None = None, deadline: float | None = None, clock: Callable[[], float] = time.perf_counter,
) -> BestSet:
    """The best kit when up to ``k`` additions (``k`` from 1) may be made at once: sets, not a path. The acquisitions are
    those the kit uses, in this order: the upgrades, each followed by the copies of its target the kit wears, then the new
    items, then the copies of owned items above their counts (each group sorted by ident); with none shown (with the rule off, none that improves the value; with it on, see the module docstring, and the ``gain`` of a set that is shown can be 0 or negative)
    there are none and the kit is Equip now's, with a gain of 0.

    With a ``deadline`` (a reading of ``clock``) Equip now and the solve of the set are given the time that is left, nothing of the set is begun once it is gone, and the answer says how it ended as the
    browser's does: a set whose kit adds something and was not proven the best is ``time_limit`` with the label "best found, not proven optimal"; one that was not found (no Equip now to count a gain from, no
    kit, or a kit that adds nothing with a solve that cannot say that nothing does) has no value and the label "not found in time", as is a set whose question (the module docstring) could not be answered in the time. ``baseline`` is the Equip now of the call when the caller has it already (the
    service answers it as its first part): None solves it."""
    if type(k) is not int or k < 1:
        raise ValueError(f"k is a whole number of at least 1, not {k!r}")
    ledger = _Owned(owned)
    offered = _candidates(candidates)
    base = _base_options(options)
    session = base
    timer = _Clock(deadline, clock)
    start = baseline if baseline is not None else equip_now(profile, owned, setup, buffset, session, canonical=canonical, deadline=deadline, clock=clock)
    haste = None if start.breakdown is None else _haste_of(start, base)

    def not_found(solution: Solution | None) -> BestSet:
        return BestSet(k, (), None, None, haste, solution, "time_limit" if solution is None else solution.status, LABEL_NO_INCUMBENT)

    if timer.limited and (start.status != "optimal" or start.breakdown is None):  # (without the value of Equip now there is no gain to count)
        return BestSet(k, (), None, None, haste, None, start.status, LABEL_NO_INCUMBENT)
    try:
        found = _best_additions(profile, ledger, offered, setup, buffset, session, k, canonical, prune_pool, timer)
    except _TimeUp:
        return not_found(None)
    if found is not None:
        solution, plan, pool, bar = found
        if solution.kit is None or solution.breakdown is None:
            return not_found(solution)
        acquired = _acquired(solution, plan, ledger)
        # a set is shown only if no kit of its program that adds nothing is worth as much as its best kit (see _shown): with the rule off that is gain > 0; under it the gain can be 0 or negative, and a loss is shown as one
        shown = _shown(profile, plan, pool, setup, buffset, session, k, solution, start.breakdown.F, start, bar, 0, timer) if acquired else False
        if shown is None:  # (the question could not be answered in the time: the set is not found, whatever the status of its own solve)
            return BestSet(k, (), None, None, haste, solution, "time_limit", LABEL_NO_INCUMBENT)
        if shown:
            gain = solution.breakdown.F - start.breakdown.F
            return BestSet(
                k, tuple(acquired), solution.breakdown.F, gain, _haste_of(solution, base), solution, solution.status, None if solution.status == "optimal" else LABEL_TIME_LIMIT
            )
        if solution.status != "optimal":
            return not_found(solution)
    return BestSet(k, (), start.breakdown.F, Fraction(0), haste, start)


# ---- every slot -----------------------------------------------------------------------------------------------------------


def _fits_place(item: ItemVec, place: str, setup: str | None, any_rule: str) -> bool:
    """Whether ``item`` can stand in ``place`` under the setup and the Any rule (the builder's columns, written once more)."""
    if place == "ANY":
        return "ANY" in item.slots or (any_rule == "all" and bool(WEARABLE_SLOTS & item.slots))
    if place not in item.slots:
        return False
    return wp.allowed_in_hand(item, place.lower(), setup or "stick") if place in (*HANDS, "RANGE") else True  # (the range place takes a bow in the bow setup)


def every_slot(
    profile: Any, kit: Solution | Sequence[ItemVec | None], candidates: Iterable[ItemVec], setup: str | None = None,
    buffset: BuffSet | None = None, options: BuildOptions | None = None, *, buffs: Iterable[int] | None = None,
    limit: int = 3, owned: Mapping[ItemVec, int] | None = None, deadline: float | None = None, clock: Callable[[], float] = time.perf_counter, bar: int | None = None,
) -> list[SlotRow]:
    """For each of the 22 places, the ``limit`` best swaps: the exact change of the value when one item stands in that place
    and the rest of the kit stays as it is (the buffs too; the swapped kit is valued at the haste it counts). ``kit`` is the :class:`Solution` of
    :func:`equip_now` (its buffs are used) or a sequence of 22 items; ``buffs`` the ids of the chosen optional buffs for a
    sequence.

    **The mark** (``bar``, and :attr:`Swap.below_haste`). Every slot values each swap as it is: the rule ``haste.wear_best`` does not hold the swapped kit, as it holds Equip now. So for a build the rule holds, a swap that
    takes the haste item off can show a gain, even for an item the visitor owns, and that gain is not a better kit of the owned items: Equip now's kit is the best of those that wear the highest worn haste they can. ``bar`` is the
    bar that Equip now was held to (the H* of its program, from the very solve that made it: :func:`equip_now_and_bar`), and a swap is marked when its swapped kit counts less worn haste than ``min(bar, room)``, ``room`` being
    what the swapped kit's own spell haste leaves under the cap (the test of :func:`_meets_bar`, made on the breakdown the swap is valued with). Nothing is solved for the mark, and no value, order or swap changes. Why the bar of
    the owned items is the right reference for every swap: for an item the visitor does not own, the bar of the owned items and that item is above ``bar`` only when the item counts more haste than ``bar``, and the swapped
    kit then wears it, so it is not below either; and a swap in a place that holds no haste item cannot lower the worn haste of a kit that meets the bar, so it is never marked. There is no mark (``below_haste`` is false
    everywhere) with ``bar=None``, and for a build that the rule does not hold (:func:`~trioforge.solver.model.held_to_best_haste`: its role is not one of ``options.wear_best_haste``).

    **A kit that is given** (a sequence of items, as the service has it in the request of Every slot, which the page fills with the kit of Equip now it holds) is not Equip now's solution: it is marked only if it counts at
    least ``min(bar, room)`` of worn haste itself, as Equip now's kit does by its program, because only then is a swap in a place that holds no haste item unable to lower the worn haste. A given kit that does not meet the bar
    gets no mark at all.

    **The items on offer, and their copies.** They are the ``candidates`` of the tier mode and the items the visitor owns
    (``owned``, ``{ItemVec: count}`` as everywhere in this module; none by default):

    * a candidate (an item that can be got at the tier of the mode) has no count limit: the swap means getting another copy of
      it, as an addition does. An ident that is both owned and a candidate counts as a candidate;
    * an owned item whose ident is not a candidate's is a swap for a place only while the visitor's owned count of that ident is
      greater than the copies the kit wears in its OTHER places, so that the kit after the swap wears it no more often than it is
      owned. One ring owned once and worn on Finger 1 is not a swap for Finger 2; with a second copy owned it is. (With the
      kit of Equip now of a build that the rule ``haste.wear_best`` does not hold, which is the best kit of what is owned, such a swap never gains. For a build the rule holds it can, when the swap takes the haste item
      off: the kit of Equip now is the best of the kits that wear the best haste, and the swapped kit does not. That swap is marked, see above.)

    An item the profile cannot use, one already worn in that place, a Lore item worn in another place (Lore stays as it is: a
    Lore item is never worn twice, whatever is owned), a two-hander in the main hand over a worn off hand and anything in the off
    hand under a two-hander are not offered. Best gain first, ties by ``(key, tier)``; a worse item is a swap with a negative
    gain.

    With a ``deadline`` (a reading of ``clock``) the time is looked at before each place and each swap, and an :class:`OutOfTime` is raised when it is gone: a row that is not made is no row, so none are given."""
    if type(limit) is not int or limit < 0:
        raise ValueError(f"limit is a whole number of at least 0, not {limit!r}")
    opts = BuildOptions() if options is None else options
    timer = _Clock(deadline, clock)
    if isinstance(kit, Solution):
        slots, chosen = list(kit.kit), kit.buffs if buffs is None else tuple(buffs)
    else:
        slots, chosen = list(kit), () if buffs is None else tuple(buffs)
    if len(slots) != len(SLOT_INSTANCES):
        raise ValueError(f"a kit has {len(SLOT_INSTANCES)} places, not {len(slots)}")
    offered = _candidates(candidates)
    ledger = _Owned({} if owned is None else owned)
    named = {ident(c.key, c.tier) for c in offered}
    # the owned items that are not candidates: they are held to the counts
    counted = {name: item for name, item in ledger.items.items() if name not in named}
    # a swap is valued at the haste the swapped kit counts (the one haste of the options when they fix one)
    haste = opts.haste_assumed
    totals = eval_buff_totals(buffset.totals(chosen)) if buffset is not None else None
    p = fm.compile_profile(profile)
    usable = _Usable(profile)

    def valued(trial: list[ItemVec | None]) -> Any:
        """The breakdown of a kit (its exact value ``F``, and the worn haste it counts, which the mark is made from)."""
        if haste is None:
            return fm.evaluate_truthful(p, trial, totals, setup=setup, procs=opts.procs)
        return fm.evaluate(p, trial, totals, setup=setup, haste_assumed=haste, procs=opts.procs)

    start = valued(slots)
    base = start.F
    # the mark: the rule holds the build, there is a bar, and the kit that is swapped into meets it (the kit of Equip now does, by its program)
    marking = bar is not None and held_to_best_haste(profile, opts) and _counts_bar(p, start, bar)
    pool = sorted((c for c in [*offered, *counted.values()] if usable(c)), key=lambda c: (c.key, c.tier))
    by_place = {place: [c for c in pool if _fits_place(c, place, setup, opts.any_rule)] for place in dict.fromkeys(SLOT_INSTANCES)}
    wears = Counter(ident(x.key, x.tier) for x in slots if x is not None)
    rows: list[SlotRow] = []
    for index, place in enumerate(SLOT_INSTANCES):
        if timer.out():
            raise OutOfTime
        current = slots[index]
        worn_elsewhere = {x.key for j, x in enumerate(slots) if j != index and x is not None and x.lore}
        swaps: list[Swap] = []
        for cand in by_place[place]:
            if timer.out():
                raise OutOfTime
            if current is not None and (cand.key, cand.tier) == (current.key, current.tier):
                continue
            if cand.lore and cand.key in worn_elsewhere:
                continue
            name = ident(cand.key, cand.tier)
            if name in counted and ledger.counts[name] <= wears[name]:
                continue  # the candidate is not the item worn in this place, so every copy the kit wears is in another place
            trial = list(slots)
            trial[index] = cand
            primary = trial[PRIMARY_INDEX]
            holds_two_hander = primary is not None and primary.weapon is not None and primary.weapon.two_handed
            if place == "PRIMARY" and holds_two_hander and trial[SECONDARY_INDEX] is not None:
                continue
            if place == "SECONDARY" and holds_two_hander:
                continue
            swapped = valued(trial)
            swaps.append(Swap(cand, swapped.F - base, marking and not _counts_bar(p, swapped, bar)))
        swaps.sort(key=lambda s: (-s.delta, s.item.key, s.item.tier))
        rows.append(SlotRow(place, index, current, tuple(swaps[:limit])))
    return rows


# ---- the candidates of a tier mode ----------------------------------------------------------------------------------------


def scored_candidates(
    records: Iterable[Mapping[str, Any]], mode: str, rules: Any, D: int = 4, N: int | None = None, *, weapon_pct: int | None = None
) -> list[ItemVec]:
    """Catalog records as candidates, each at the tier its tier mode gives it (:func:`tier_for_mode`, with the top tier of the world of ``rules``)."""
    top = rules_module.top_tier(rules)
    return [at_tier(record, tier_for_mode(record, mode, D, N, top), rules, weapon_pct=weapon_pct) for record in records]


def mode_candidates(
    items: Iterable[Mapping[str, Any]], levels: Mapping[str, str], evidence: str, mode: Mapping[str, Any], rules: Any, *, weapon_pct: int | None = None
) -> list[ItemVec]:
    """The candidates of a scenario under a tier mode: the catalog ``items`` whose evidence level (``levels``, by key: ``strict`` or ``wiki``) is in the scenario's set (``strict`` takes the strict ones, any other
    level the strict and the wiki ones), each at the tier its tier mode gives it. ``mode`` is ``{"mode": "ready4"}``, ``{"mode": "arrives", "D": 0 to 4}`` or ``{"mode": "fixed", "N": 0 to the top tier of the world}`` (:func:`tier_for_mode`
    checks the numbers). ``items`` are the items a precompute offers for the trio (:func:`trioforge.precompute.grid.select_items`: no item marked not for best in slot, none that no class of the trio can wear,
    none hidden), deity-locked ones included, as ``Context.candidates`` has them; a key has one candidate."""
    wanted = ("strict",) if evidence == "strict" else ("strict", "wiki")
    chosen = [item for item in items if levels[item["key"]] in wanted]
    return scored_candidates(chosen, mode["mode"], rules, mode.get("D", 4), mode.get("N"), weapon_pct=weapon_pct)


# ---- the items a visitor may own -----------------------------------------------------------------------------------------------


class UnknownItem(ValueError):
    """An owned item the catalog does not know: ``position`` is its place in the list (from 1)."""

    def __init__(self, position: int) -> None:
        super().__init__(f"an owned item (entry {position}) is not in the catalog")
        self.position = position


def catalog_index(items: Iterable[Mapping[str, Any]]) -> dict[str, Mapping[str, Any]]:
    """Every item of the catalog that has a place to be worn in, by key: what a visitor may own, whatever the trio's solve pool leaves out (a hidden item, one that is not for best in slot, one of another class). It
    is the item table of the browser (``trioforge.export.browser.items``: the wearable items of the catalog), which the engine reads an owned ident from (``owned_only``). Made once per process."""
    return {item["key"]: item for item in items if WEARABLE_SLOTS & set(item["slots"])}


def owned_set(index: Mapping[str, Mapping[str, Any]], entries: Iterable[tuple[str, int]], rules: Any) -> dict[ItemVec, int]:
    """The owned set of ``[ident, count]`` entries (``key@tier``, as the browser's request names them): each item of the ``index`` at its tier (:func:`~trioforge.model.items.at_tier`), on demand. An ident whose key is
    not in the index is an :class:`UnknownItem` that says which entry it is; an item twice is a ``ValueError``. An item that cannot be upgraded (the tier rule ``never``) is owned at +0 whatever tier its ident says, and
    the counts of its entries are added."""
    owned: dict[ItemVec, int] = {}
    for position, (name, count) in enumerate(entries, 1):
        key, _, tier = name.rpartition("@")
        record = index.get(key)
        if record is None:
            raise UnknownItem(position)
        if record.get("tier_rule") == "never":  # an item that cannot be upgraded is owned at +0 whatever tier is written (a link or a list of an earlier release may say another): its copies are one stack
            item = at_tier(dict(record), 0, rules)
            owned[item] = owned.get(item, 0) + count
            continue
        item = at_tier(dict(record), int(tier), rules)
        if item in owned:
            raise ValueError(f"{name} is owned twice (give one count)")
        owned[item] = count
    return owned


def usable_by(profile: Any) -> Callable[[ItemVec], bool]:
    """Whether the profile can use an item at all: a class of the trio, a deity it admits, a race it allows (the builder's own test, which the items that never reach a builder are held to)."""
    return _Usable(profile)
