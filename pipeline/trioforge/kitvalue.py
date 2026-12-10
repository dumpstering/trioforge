"""The value of a kit that a visitor gives, with the best buffs it can have: the Python twin of ``engine/kitvalue.js`` of the page.

A kit is 22 places (:data:`trioforge.model.items.SLOT_INSTANCES`), each an item at a tier or empty. It is valued as the page values a kit that came in a link, which carries the items and where they stand and nothing
about the weapon setup, the haste or the buffs of the one who made it, so none of the three is the caller's to give:

* **What is worn.** An item is left out, with the reason, when it is not worn where the kit puts it. The reasons are, in the order they are told: ``unknown`` (the item table has no such item: the caller says so with
  None), ``held`` (the held list keeps the item out of every kit until its numbers in the new expansion are known: the caller gives the keys, and none is held unless it does), ``slot`` (the item has no such place: an Any place takes an item that has any place of a kit), ``class`` (none of the trio's classes can use it), ``race``, ``deity`` (it needs one the profile has not) and then,
  once the hands are read, ``hands`` and ``lore`` (the second copy of a Lore item, in the order of the places). A left-out item counts for nothing.
* **The setup is read from the hands** (:func:`hands_of`). A two-hander in the main hand is ``2h``, a shield in the off hand ``1h-shield``, otherwise ``dw``; a hand that holds what is no weapon (and no shield in the off
  hand) makes it ``stick``. They are tried in that order, and the first that lets both hands stand as they are is the kit's; when none does, the one that refuses the fewest (the earlier of two) is, and what it refuses is
  left out. A kit made for the Bow setup says so (``made_for``): it is taken for ``ranged`` only if the trio offers the bow and the kit has a bow in its range place, and ignored otherwise.
* **The haste is the haste the kit counts** (:func:`trioforge.model.formulas.evaluate_truthful`): the spell haste of the buffs it counts and the best worn haste of the items it counts, up to the cap.
* **The buffs are the best the set allows for this kit** (:func:`best_buffs`): a choice of its optional buffs, at most the set's cardinality and no two that exclude each other, of the greatest value. The search is
  exact (``exact``), or it ran out of calls and the value is the best that was found: at least that.

The search is a branch and bound. The value never falls when a buff is added that takes nothing away (every part of it rises with every component of the buffs, and the weights are not negative), and a buff can take
something away (Divine Purpose costs mana regeneration), so it is a choice and not a rule. The optional buffs are ranked by what each adds alone, and a depth-first search decides them one by one: in, then out, within
the cardinality and the exclusions. A branch is cut when the best it could reach is no better than the best found: the bound is the value with, on top of the buffs chosen, a buff of every component's best ``c``
positive amounts among the buffs left (their sum, the best one for haste), ``c`` the room that is left, which no choice can beat. The bound is worked out by the evaluator itself. The search stops at
:data:`BUFF_SEARCH_LIMIT` calls of the evaluator (the first, for the kit with no optional buff, always is made), and a longer limit finds at least what a shorter one does.

How many calls a search takes depends on the view and hardly on the kit. In the cases of the reference it makes from 1 to 644 calls under the group buffs and from 135 to 6,000 under the raid buffs; a Human shield build
of a Cleric's trio under the raid buffs uses all 6,000 for a whole kit, for two items and for none, and then ``exact`` is false, as it is in the browser's answer.

:func:`rates_of` is what one more point of a stat is worth on a kit as the page shows it (its setup and weights given, not read from the hands): the kit is valued with the best optional buffs it has, and again with one
more point of a stat on its first worn item that is no weapon and no shield; the difference is the rate, in the units of the kit's value. A point of worn haste goes to the piece that has the most (worn haste counts the
best single piece), or to the carrier when no piece has any. Every number here is an exact :class:`~fractions.Fraction`, as the evaluator's; the service gives the rates as numbers (floats, as the browser's
``toNumber`` of the same exact change does) and ``F`` as the exact ``p/q``.

The behaviour is the browser's, case for case (``tests-js/kit-reference.mjs`` makes the answers that ``pipeline/tests/test_kit_reference.py`` holds this module to).
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Any

from trioforge.model import formulas as fm
from trioforge.model import weapons
from trioforge.model.buffs import COMPONENTS, SCHOOLS, BuffSet
from trioforge.model.items import SLOT_INSTANCES, ItemVec
from trioforge.solver.model import eval_buff_totals

__all__ = ["BUFF_SEARCH_LIMIT", "BuffSearch", "KitValue", "Rates", "best_buffs", "hands_of", "rates_of", "reason_of", "value_kit"]

#: the most calls to the evaluator that the search for the optional buffs makes (a call takes 0.6 to 0.8 ms, so a search that uses them all takes 3.6 to 4.9 s)
BUFF_SEARCH_LIMIT = 6000
#: why a place is left out, in the order the reasons are told
LEFT_REASONS = ("unknown", "held", "slot", "class", "race", "deity", "hands", "lore")
PLACES = len(SLOT_INSTANCES)
PRIMARY, SECONDARY, RANGE = (SLOT_INSTANCES.index(name) for name in ("PRIMARY", "SECONDARY", "RANGE"))
#: the names of the places of a kit that an Any place takes an item of (every one but Any itself)
KIT_PLACES = frozenset(SLOT_INSTANCES) - {"ANY"}
#: one more point, the stats the rates are for, and the five schools of resist
POINT = 1
RATE_STATS = ("STA", "STR", "WIS", "INT", "AC", "DEX", "MANA", "END")
RATE_SCHOOLS = ("FIRE", "COLD", "MAGIC", "POISON", "DISEASE")
_HASTE = COMPONENTS.index("HASTE")


@dataclass(frozen=True)
class BuffSearch:
    """What the search for the buffs found: the ids of the optional buffs it chose (rising), the exact value ``F`` of the kit with them, whether they are the best there are (``exact``), and how many calls to the
    evaluator it made."""

    chosen: tuple[int, ...]
    F: Fraction
    exact: bool
    evaluations: int


@dataclass(frozen=True)
class KitValue:
    """The value of a kit: its exact ``F`` with the ``buffs`` it counts, how many items it ``counted``, the places it ``left`` out as ``(place, reason)`` pairs (by place), the ``setup`` its hands are, the whole
    number of percent of ``haste_assumed`` its weapons are scored at, whether the buffs are the best there are (``exact``), the ``evaluations`` of the search, and whether the setup is the one the kit named (``named``)."""

    F: Fraction
    buffs: tuple[int, ...]
    counted: int
    left: tuple[tuple[int, str], ...]
    setup: str
    haste_assumed: int
    exact: bool
    evaluations: int
    named: bool


@dataclass(frozen=True)
class Rates:
    """The value ``F`` of a kit with the best buffs it has, whether they are the best (``exact``: of the search for the buffs, which is what it says of ``F``), and its ``rates``: ``{STA, STR, WIS, INT, AC, DEX, MANA, END,
    HASTE, schools: {FIRE ..}, resist}`` as exact Fractions (``resist`` is the best of the five schools), or None for a kit with no worn item that is no weapon and no shield to carry the point."""

    F: Fraction
    exact: bool
    rates: dict[str, Any] | None


# ---- what is worn ------------------------------------------------------------------------------------------------------------


def reason_of(item: ItemVec, place: int, trio: Any, race: str, deity: str | None) -> str | None:
    """Why ``item`` cannot be worn in ``place`` (an index into the places of a kit) by a player of ``race`` of a class of ``trio`` who follows ``deity``: ``slot``, ``class``, ``race`` or ``deity``, the first that
    holds; None if it can. (``hands`` and ``lore`` are decided afterwards, with the other items.)"""
    name = SLOT_INSTANCES[place]
    if name not in item.slots and not (name == "ANY" and any(slot in KIT_PLACES for slot in item.slots)):
        return "slot"
    if item.classes.isdisjoint(trio):
        return "class"
    if item.races is not None and race not in item.races:
        return "race"
    if item.deity is not None and (deity is None or deity not in item.deity):
        return "deity"
    return None


def hands_of(kit: Sequence[ItemVec | None], named: str | None = None) -> tuple[str, tuple[int, ...]]:
    """``(setup, refused)``: the weapon setup of the hands of a kit of items that can be worn, and the hands (the main hand's place, the off hand's) whose item the setup does not let stand there; a two-hander in
    the main hand leaves the off hand empty. ``named`` is a setup the kit names: it is taken, whatever the hands hold."""
    main, off = kit[PRIMARY], kit[SECONDARY]
    two_handed = main is not None and main.weapon is not None and main.weapon.two_handed

    def refused_by(setup: str) -> tuple[int, ...]:
        refused = []
        if main is not None and not weapons.allowed_in_hand(main, "primary", setup):
            refused.append(PRIMARY)
        if off is not None and (two_handed or not weapons.allowed_in_hand(off, "secondary", setup)):
            refused.append(SECONDARY)
        return tuple(refused)

    if named is not None:
        return named, refused_by(named)
    order = ["2h"] if two_handed else []
    if off is not None and off.is_shield:
        order.append("1h-shield")
    order += ["dw", "stick"]
    chosen: tuple[str, tuple[int, ...]] | None = None
    for setup in order:
        refused = refused_by(setup)
        if chosen is None or len(refused) < len(chosen[1]):
            chosen = (setup, refused)
        if not refused:
            break
    assert chosen is not None
    return chosen


# ---- the search for the buffs --------------------------------------------------------------------------------------------------


class _OutOfCalls(Exception):
    """The search ran out of calls."""


def _check_limit(limit: Any) -> int:
    if type(limit) is not int or limit < 1:
        raise ValueError(f"search_limit is the most calls to the evaluator, a whole number from 1, not {limit!r}")
    return limit


def _plus(totals: dict[str, Any], extra: Sequence[Any]) -> dict[str, Any]:
    """The totals of buffs with a buff of the amounts ``extra`` (by component) on top: the sum of each amount, and the best haste."""
    made = {**totals, "sv": dict(totals["sv"])}
    for name, amount in zip(COMPONENTS, extra, strict=True):
        if name == "HASTE":
            made["haste"] = max(made["haste"], amount)
        elif name in SCHOOLS:
            made["sv"][name] += amount
        else:
            made[name] += amount
    return made


def best_buffs(
    profile: Any, kit: Sequence[ItemVec | None], setup: str | None, buffset: BuffSet, limit: int = BUFF_SEARCH_LIMIT, *, procs: Any = None
) -> BuffSearch:
    """The best choice of the optional buffs of ``buffset`` for ``kit`` under ``profile`` and ``setup``, searched out by the branch and bound of the module's docstring in at most ``limit`` calls of the evaluator
    (a whole number from 1: the first, for the kit with no optional buff, is always made). ``procs`` is the table of weapon procs of the trio, or None."""
    _check_limit(limit)
    p = fm.compile_profile(profile)
    optional = [buff.id for buff in buffset.optional]
    room = len(optional) if buffset.cardinality is None else buffset.cardinality
    calls = 0

    def value(totals: dict[str, Any]) -> Fraction:
        nonlocal calls
        if calls >= limit:
            raise _OutOfCalls
        calls += 1
        return fm.evaluate_truthful(p, kit, totals, setup=setup, procs=procs).F

    def worth(ids: Sequence[int]) -> Fraction:
        return value(eval_buff_totals(buffset.totals(ids)))

    # what each buff adds to each component, and the buffs that exclude each other
    amounts = {buff.id: buff.vec for buff in buffset.optional}
    excludes: dict[int, set[int]] = {buff_id: set() for buff_id in optional}
    for a, b in buffset.conflicts:
        excludes.get(a, set()).add(b)
        excludes.get(b, set()).add(a)

    def blocked(buff_id: int, chosen: Sequence[int]) -> bool:
        return any(other in excludes[buff_id] for other in chosen)

    def bound(chosen: Sequence[int], left: Sequence[int], count: int) -> Fraction:
        """What a buff of every component's best ``count`` positive amounts among the buffs ``left`` (the best one for haste) makes of the kit with the buffs ``chosen``: no choice of ``count`` of them can beat it."""
        virtual = []
        for position in range(len(COMPONENTS)):
            given = sorted((amount for amount in (amounts[buff_id][position] for buff_id in left) if amount > 0), reverse=True)
            if not given:
                virtual.append(0)
            else:
                virtual.append(given[0] if position == _HASTE else math.ceil(sum(given[:count])))
        return value(eval_buff_totals(_plus(buffset.totals(chosen), virtual)))

    best_ids: list[int] = []
    best_F = Fraction(0)
    exact = True
    try:
        best_F = worth([])
        # the buffs, the ones that add most alone first (the first path of the search is the greedy choice, and the bound cuts the most from a good one)
        added = {buff_id: worth([buff_id]) for buff_id in optional}
        ranked = sorted(optional, key=added.__getitem__, reverse=True)

        def consider(chosen: list[int]) -> None:
            nonlocal best_ids, best_F
            found = best_F if not chosen else worth(chosen)
            if found > best_F:
                best_ids, best_F = list(chosen), found

        def search(start: int, chosen: list[int]) -> None:
            at = start
            while at < len(ranked) and blocked(ranked[at], chosen):
                at += 1
            left = [buff_id for buff_id in ranked[at:] if not blocked(buff_id, chosen)]
            if len(chosen) >= room or not left:
                consider(chosen)
                return
            if bound(chosen, left, room - len(chosen)) <= best_F:
                return
            search(at + 1, [*chosen, ranked[at]])
            search(at + 1, chosen)

        search(0, [])
    except _OutOfCalls:
        exact = False
    return BuffSearch(tuple(sorted(best_ids)), best_F, exact, calls)


# ---- the value of a kit ------------------------------------------------------------------------------------------------------


def value_kit(
    profile: Any, buffset: BuffSet, places: Sequence[tuple[int, ItemVec | None]], *, procs: Any = None, made_for: str | None = None, offers_bow: bool = False,
    search_limit: int = BUFF_SEARCH_LIMIT, held: frozenset[str] = frozenset(),
) -> KitValue:
    """The value of the kit ``places`` under ``profile`` (its race, trio and deity say who wears it, and the weights its value is in) and the buffs of ``buffset``: see the module's docstring.

    ``places`` are ``(place, item)`` pairs, at most one for each of the 22 places (an index into :data:`trioforge.model.items.SLOT_INSTANCES`), the item at its tier, or None for an item the item table has not
    (``unknown``). ``made_for`` is the setup the kit names (only ``ranged`` is taken, and when ``offers_bow`` says the trio offers it); ``procs`` the table of weapon procs of the trio, or None; ``held`` the keys of
    the items that the held list keeps out of every kit (none by default): such an item is left out as ``held``, before any other reason is asked of it, and counts for nothing. Raises a ``ValueError`` for
    a place that is not one of the 22, one that has two items, and a search limit that is not a whole number from 1."""
    _check_limit(search_limit)
    trio, race, deity = set(profile.trio), profile.race, profile.deity
    worn: list[ItemVec | None] = [None] * PLACES
    left: list[tuple[int, str]] = []
    seen: set[int] = set()
    for place, item in sorted(places, key=lambda pair: pair[0]):
        if not isinstance(place, int) or isinstance(place, bool) or not 0 <= place < PLACES:
            raise ValueError(f"place {place} is not one of the {PLACES} places of a kit")
        if place in seen:
            raise ValueError(f"place {place} has two items")
        seen.add(place)
        reason = "unknown" if item is None else "held" if item.key in held else reason_of(item, place, trio, race, deity)
        if reason is not None:
            left.append((place, reason))
        else:
            worn[place] = item
    # the hands: the setup that the kit's hands are, and what its rules refuse; then the second copy of a Lore item
    bow = worn[RANGE]
    named = made_for == "ranged" and offers_bow and bow is not None and weapons.is_bow(bow)
    setup, refused = hands_of(worn, "ranged" if named else None)
    for place in refused:
        left.append((place, "hands"))
        worn[place] = None
    kit: list[ItemVec | None] = [None] * PLACES
    lore: set[str] = set()
    for place, item in enumerate(worn):
        if item is None:
            continue
        if item.lore and item.key in lore:
            left.append((place, "lore"))
            continue
        if item.lore:
            lore.add(item.key)
        kit[place] = item
    found = best_buffs(profile, kit, setup, buffset, search_limit, procs=procs)
    again = fm.evaluate_truthful(fm.compile_profile(profile), kit, eval_buff_totals(buffset.totals(found.chosen)), setup=setup, procs=procs)
    return KitValue(
        found.F, found.chosen, sum(item is not None for item in kit), tuple(sorted(left)), setup, math.floor(again.totals["haste"]["counted"]), found.exact, found.evaluations, named
    )  # fmt: skip


# ---- the rates ---------------------------------------------------------------------------------------------------------------


def rates_of(
    profile: Any, kit: Sequence[ItemVec | None], setup: str | None, buffset: BuffSet, limit: int = BUFF_SEARCH_LIMIT, *, procs: Any = None
) -> Rates:
    """What one more point of a stat is worth on ``kit`` as the page shows it (the ``setup`` and the weights of the view given, not read from the hands): see the module's docstring."""
    found = best_buffs(profile, kit, setup, buffset, limit, procs=procs)
    carrier = next((at for at, item in enumerate(kit) if item is not None and item.weapon is None and not item.is_shield), None)
    if carrier is None:
        return Rates(found.F, found.exact, None)
    p = fm.compile_profile(profile)
    totals = eval_buff_totals(buffset.totals(found.chosen))

    def worth(trial: Sequence[ItemVec | None]) -> Fraction:
        return fm.evaluate_truthful(p, trial, totals, setup=setup, procs=procs).F - found.F

    carried = kit[carrier]
    assert carried is not None

    def more(field: str, name: str) -> Fraction:
        trial = list(kit)
        trial[carrier] = dataclasses.replace(carried, **{field: {**getattr(carried, field), name: getattr(carried, field).get(name, 0) + POINT}})
        return worth(trial) / POINT

    rates: dict[str, Any] = {name: more("stats", name) for name in RATE_STATS}
    # worn haste is the best single piece, so a point of it counts on that piece alone: the piece with the most (the first of them), or the carrier of the others when no piece has any
    hasty, most = carrier, carried
    for at, item in enumerate(kit):
        if item is not None and item.haste > most.haste:
            hasty, most = at, item
    trial = list(kit)
    trial[hasty] = dataclasses.replace(most, haste=most.haste + POINT)
    rates["HASTE"] = worth(trial) / POINT
    rates["schools"] = {name: more("sv", name) for name in RATE_SCHOOLS}
    rates["resist"] = max(rates["schools"].values())
    return Rates(found.F, found.exact, rates)
