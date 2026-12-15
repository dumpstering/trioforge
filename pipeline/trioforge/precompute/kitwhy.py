"""What each stat of each item is worth in the default kit: the "why" of the rows of "Wear this" (``why`` of ``defaults.json``).

For every item of the kit and every stat it carries, the kit is valued again with that one stat taken from that one item, and the loss is the
kit's value less that value. Both values are :func:`trioforge.model.formulas.evaluate_truthful`: the kit valued at the haste it counts, as the
solver values it, so taking a haste stat off a belt also slows the weapons and the loss says so, and a stat past its cap (a resist over the cap,
worn haste over the cap or under a better piece's, a regen over its cap) loses nothing. The loss is the difference of the two exact values as a
float, not rounded: a test holds it equal to the evaluator's own difference.

The terms of an item, in the order the model lists them: the stats (``AC STR STA AGI DEX WIS INT CHA HP MANA END ATK``), the regens, the heroic stats of an
item at the top tier (``HEROIC_STR`` and the five others: the item without those heroic points, the plain stat left as it is), ``HASTE``,
the five resists the model scores (``CORRUPTION`` is never scored, so it has no term), and ``DAMAGE`` for a weapon (the item without its weapon:
the hand it fills is then empty of damage). A negative stat has a negative loss (taking it away would add value). Terms are sorted by loss, the
largest first, the model's order breaking a tie.

When the loss is 0 the term says why where it can (the third entry): ``resist-cap``, ``regen-cap`` and ``haste-cap`` for a count at its cap,
``stat-cap`` for an attribute whose total is at or past the cap both with and without the points of that one item (the total counts the naked stat, the buffs and every item: a
positive stat whose total without it is at the cap, a negative one whose total with it is), and that the view does value below the cap (see below), ``haste-covered`` for worn haste that another worn piece gives as much of (worn haste counts the best piece, not the sum), ``ac-softcap`` for armour class past the
softcap, ``step`` for heroic points that the kit's value does not follow (the client's whole numbers: the avoidance of heroic agility is a whole number of 3 for each 10 points, so 2 points
more or fewer on 9 may change nothing) although the kit does lose value when every point of that heroic stat is taken from it. Anything else is ``None``: the view's weights give it no value.

``stat-cap`` and ``step`` are told by an exact probe, never by looking at a weight (a stat is valued by the weights of the role through the pools, the endurance, the armour class and the attack, and a trio
may have no pool that reads it): the kit is valued again with the stat taken lower (the item's points lowered until the total is one point under the cap; every point of a heroic stat taken from the
kit) and the term has the reason only if that value is lower than the kit's. A stat that nothing in the view values, past its cap or not, is ``None``. The valuation is exact (no whole number stands in the way of a plain
attribute), so one point under the cap is enough to see it; a plain stat has no ``step``.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from trioforge.model import formulas as fm
from trioforge.model.items import HEROIC_KEYS, REGEN_KEYS, SLOT_INSTANCES, STAT_KEYS, ItemVec
from trioforge.solver.model import eval_buff_totals

__all__ = ["HEROIC_TERMS", "REASONS", "TERMS", "default_why", "terms_of", "why_places"]

#: the heroic terms of the "why": one for each stat that an item at the top tier can carry as heroic points (the Amplification), named ``HEROIC_`` and the stat
HEROIC_TERMS: tuple[str, ...] = tuple(f"HEROIC_{key}" for key in HEROIC_KEYS)
#: the terms of the "why", in the order of the model (a tie in the loss keeps it)
TERMS: tuple[str, ...] = (*STAT_KEYS, *REGEN_KEYS, *HEROIC_TERMS, "HASTE", *fm.SCHOOLS, "DAMAGE")
#: the reasons a loss of 0 is given
REASONS = ("resist-cap", "regen-cap", "haste-cap", "haste-covered", "ac-softcap", "stat-cap", "step")
_REGEN_CAP = {"HPREG": "HP", "MANAREG": "MANA", "ENDREG": "END"}


def terms_of(item: ItemVec) -> list[str]:
    """The terms of an item: every stat the model scores that it carries, in :data:`TERMS` order."""
    have = {key for key, amount in item.stats.items() if amount}
    if item.haste:
        have.add("HASTE")
    have.update(f"HEROIC_{key}" for key, amount in item.heroic.items() if amount)
    have.update(school for school in fm.SCHOOLS if item.sv.get(school))
    if item.weapon is not None:
        have.add("DAMAGE")
    return [term for term in TERMS if term in have]


def without(item: ItemVec, term: str) -> ItemVec:
    """``item`` with the one term taken away."""
    if term == "HASTE":
        return dataclasses.replace(item, haste=0)
    if term == "DAMAGE":
        return dataclasses.replace(item, weapon=None)
    if term in HEROIC_TERMS:
        return dataclasses.replace(item, heroic={key: amount for key, amount in item.heroic.items() if f"HEROIC_{key}" != term})
    if term in fm.SCHOOLS:
        return dataclasses.replace(item, sv={key: amount for key, amount in item.sv.items() if key != term})
    return dataclasses.replace(item, stats={key: amount for key, amount in item.stats.items() if key != term})


def _stat_cap(term: str, item: ItemVec, kit: Sequence[ItemVec | None], index: int, base: fm.Breakdown, profile: fm.EvalProfile, value: Callable[[Sequence[ItemVec | None]], Any]) -> str | None:
    """``stat-cap`` for an attribute term of loss 0 that is past the cap with the item's points and without them, and that the view values under the cap; None otherwise."""
    if fm.past_cap_share_at(fm.compile_profile(profile).reincarnation_count) != 0:  # (a player who has reincarnated counts a fifth of a point past the cap: no cap is why such a point is worth nothing)
        return None
    cap = fm.stat_cap_at(fm.compile_profile(profile).reincarnation_count)
    amount = item.stats.get(term, 0)
    total = base.totals["attributes"][term]  # (the total the evaluator reads: the naked stat, the buffs and every item)
    if min(total, total - amount) < cap:  # (a positive stat is judged by the total without it, a negative one by the total with it: a kit under the cap has no cap to be past)
        return None
    # the probe: the item's points lowered until the kit has one point under the cap. Every use of a plain attribute is exact and rises under the cap wherever the view values it at all, so the point is enough
    probe = list(kit)
    probe[index] = dataclasses.replace(item, stats={**item.stats, term: amount - (total - (cap - 1))})
    return "stat-cap" if value(probe) < base.F else None


def _step(term: str, item: ItemVec, kit: Sequence[ItemVec | None], base: fm.Breakdown, value: Callable[[Sequence[ItemVec | None]], Any]) -> str | None:
    """``step`` for a heroic term of loss 0 whose stat the view values: the kit is worth less with every heroic point of that stat taken from every item; None otherwise.
    (The heroic points of an item are a few, and the only whole numbers they meet, the avoidance of agility and the endurance truncation, are steps of several points; the avoidance stops at 1000 points, which no kit comes near.)"""
    key = term.removeprefix("HEROIC_")
    if item.heroic.get(key, 0) <= 0:
        return None
    bare = [None if other is None else dataclasses.replace(other, heroic={k: v for k, v in other.heroic.items() if k != key}) for other in kit]
    return "step" if value(bare) < base.F else None


def _reason(
    term: str, item: ItemVec, kit: Sequence[ItemVec | None], index: int, base: fm.Breakdown, profile: fm.EvalProfile, value: Callable[[Sequence[ItemVec | None]], Any]
) -> str | None:
    """Why a term that is worth nothing is worth nothing, or None. ``value`` is the kit's value as the loss is made of it (``evaluate_truthful``), for the terms that are told by a probe."""
    totals = base.totals
    if term in fm.SCHOOLS:
        return "resist-cap" if totals["resists"][term]["gear"] + (totals["resists"][term]["buff"]) >= profile.caps["resist"] else None
    if term in _REGEN_CAP:
        return "regen-cap" if totals["regen"][term]["gear"] >= profile.caps["regen"][_REGEN_CAP[term]] else None
    if term == "HASTE":
        others = [other.haste for place, other in enumerate(kit) if other is not None and place != index]
        if others and max(others) >= item.haste:  # (worn haste counts the best piece: a piece that another matches adds nothing, cap or no cap)
            return "haste-covered"
        return "haste-cap" if totals["haste"]["counted"] >= profile.haste_cap else None
    if term == "AC":
        sheet = totals["sheet"]
        return "ac-softcap" if sheet["X"] > sheet["Y"] else None
    if term in fm.ATTRIBUTES:
        return _stat_cap(term, item, kit, index, base, profile, value)
    if term in HEROIC_TERMS:
        return _step(term, item, kit, base, value)
    return None


def why_places(
    profile: Any, kit: Sequence[ItemVec | None], buffs: Mapping[str, Any] | None, setup: str | None, procs: Any = None
) -> list[dict[str, Any] | None]:
    """The 22 places of ``kit`` as ``{"key", "loss": [[term, loss, reason], ...]}``, ``None`` for an empty place (an item with no term to lose has an empty list).

    An item at the top tier has the heroic points of the Amplification, and a term of its own for each stat that has some (``HEROIC_STR`` ...): the loss of the kit with those points taken from that item, the plain stat and
    the rest as they are, valued as every other term is. Each loss is the kit's loss with that one term taken away and nothing else. The losses of an item are marginal, not parts of a sum: the model values
    some terms together (the heroic points and the plain stat of one attribute, and the endurance, which truncates the heroic sum), so the losses of an item need not add up to what the item is worth.

    ``profile`` is what :func:`~trioforge.model.formulas.evaluate_truthful` reads (an ``EvalProfile`` or an object that has its fields), ``buffs`` the buff
    totals of the kit's buffs as that function takes them (``None`` for the profile's own), ``setup`` the weapon setup the kit was solved for and ``procs`` the table of
    procs of the run (None: none counts): ``DAMAGE`` then loses the proc of the hand with the swing, as a weapon with no damage swings no proc."""
    if len(kit) != len(SLOT_INSTANCES):
        raise ValueError(f"a kit has one entry for each of the {len(SLOT_INSTANCES)} places, not {len(kit)}")
    compiled = fm.compile_profile(profile)
    base = fm.evaluate_truthful(compiled, kit, buffs, setup=setup, procs=procs)

    def value(trial: Sequence[ItemVec | None]) -> Any:
        return fm.evaluate_truthful(compiled, trial, buffs, setup=setup, procs=procs).F

    places: list[dict[str, Any] | None] = []
    for index, item in enumerate(kit):
        if item is None:
            places.append(None)
            continue
        found = []
        for term in terms_of(item):
            trial = list(kit)
            trial[index] = without(item, term)
            loss = base.F - value(trial)
            reason = _reason(term, item, kit, index, base, compiled, value) if loss == 0 else None
            found.append((term, float(loss), reason, loss))
        found.sort(key=lambda entry: -entry[3])  # (stable: the model's order breaks a tie)
        places.append({"key": item.key, "loss": [[term, loss, reason] for term, loss, reason, _ in found]})
    return places


def default_why(ctx: Any, race: str, role: str, tier: int, setup: str, row: Mapping[str, Any]) -> list[dict[str, Any] | None]:
    """The places of the default view of one race (default evidence level, own buffs) from its solved ``row`` (``kit`` item keys, ``buffs`` ids):
    the kit as the solver left it, valued under the profile and the buffs of the solve. ``ctx`` is a :class:`trioforge.precompute.grid.Context`."""
    evidence = ctx.config.default_evidence
    vecs = ctx.vecs(tier)
    kit = [vecs[key] if key is not None else None for key in row["kit"]]
    totals = eval_buff_totals(ctx.buffsets["own"].totals(tuple(row["buffs"])))
    return why_places(ctx.profile(race, role, "own", evidence).eval_profile, kit, totals, setup, ctx.options.procs)
