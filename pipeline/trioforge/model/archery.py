"""The arrow and the quiver of a bow shot.

A kit has no ammunition place, and arrows are not used up in this game, so every kit that shoots a bow is taken to shoot one **assumed arrow** (the rule ``archery.arrow``: the one arrow of the highest damage that has a
live source, named by its catalog key, its damage counted at +0) from a **quiver** (the rule ``archery.quiver``: the game client's own calculation of what a quiver does to the delay of a bow). In the client's swing timer, after the haste and
its cap, the delay of a bow is cut by its delay times the weight reduction of the quiver in percent times a 400th (the rule's ``delay_cut_per_pct``), so a quiver of 60 percent weight reduction cuts it by 15 percent and the shot is
worth 1 / (1 - 3/20) = 20/17 times as much. (The client also takes a millisecond off, which is not modelled, and never lets a bow's delay fall under 0.7 seconds, which is: the timer is held to 7 tenths of a second, and the stance's factor divides it before the cut. The quiver must sit in a top-level inventory slot and the first
quiver in slot order counts, not the best one.) A bow in the range place of the ``ranged`` setup then scores::

    (the damage of the bow at its tier + the damage of the arrow) / max(delay x (1 - the quiver's cut of the delay) / ((1 + haste / 100) x the stance's factor), 7) x weapons.ranged_factor

The quiver's cut comes after the haste cap, so it is outside the cap and independent of the haste the kit counts. Both apply only to a bow (the Archery skill) in the range place under ``ranged``: a thrown weapon, the hands and every other
setup are scored as they were. A rules document that holds neither rule (the frozen level-50 one) and a call that is given no rules score a bow with no arrow and no quiver, which is what :func:`arrow_damage` and :func:`quiver_cut` answer for them: 0.

The rules are read here and nowhere else (:func:`arrow`, :func:`quiver`); the loader holds their shape (:mod:`trioforge.rules`), and :func:`check` holds them to the catalog, which the loader does not read. The cut is exact (a
``Fraction``): a profile carries it as the decimal it is (the loader holds the rule to a delay cut that is a terminating decimal), and every reader takes that decimal for the same fraction.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from fractions import Fraction
from typing import Any

from trioforge.rules import ARROW, QUIVER

__all__ = ["ARROW", "QUIVER", "arrow", "arrow_damage", "check", "quiver", "quiver_cut", "quiver_factor"]

#: the one slot an arrow stands in; an item that also fits another place (a throwing weapon fits the range place and the ammunition place) is no arrow
AMMO_SLOT = "AMMO"
#: the evidence level that says an item has no live source in EQL (:mod:`trioforge.data.evidence`)
HIDDEN = "hidden"


def _as_dict(value: Any) -> dict[str, Any] | None:
    return dict(value) if isinstance(value, Mapping) else None


def arrow(rules: Any) -> dict[str, Any] | None:
    """The assumed arrow of ``rules``: ``{"item", "name", "dmg", "tier"}`` (a copy), or None when the document holds no such rule (the frozen level-50 one), the rule is retired, or there are no rules."""
    if rules is None:
        return None
    try:
        return _as_dict(rules.get("archery.arrow"))
    except (AttributeError, KeyError):  # no rules object, or no such rule in this document
        return None


def quiver(rules: Any) -> dict[str, Any] | None:
    """The quiver of ``rules``: ``{"item", "name", "weight_reduction_pct", "delay_cut_per_pct"}`` (a copy), or None when the document holds no such rule or there are no rules."""
    if rules is None:
        return None
    try:
        return _as_dict(rules.get("archery.quiver"))
    except (AttributeError, KeyError):
        return None


def arrow_damage(rules: Any) -> int:
    """The damage the assumed arrow adds to a bow shot, counted at +0: 0 where the rules hold no arrow."""
    value = arrow(rules)
    return 0 if value is None else value["dmg"]


def quiver_cut(rules: Any) -> Fraction:
    """The part of a bow's delay that the quiver cuts, exactly: the weight reduction in percent times the part of the delay cut for each percent (60 x 1/400 = 3/20). 0 where the rules hold no quiver."""
    value = quiver(rules)
    return Fraction(0) if value is None else value["weight_reduction_pct"] * Fraction(value["delay_cut_per_pct"])


def quiver_factor(cut: Any) -> Fraction:
    """What a quiver that cuts ``cut`` of the delay multiplies the shot of a bow by: ``1 / (1 - cut)`` (20/17 for a cut of 3/20; 1 for none). A cut of the whole delay or more is a ``ValueError``."""
    cut = Fraction(str(cut)) if isinstance(cut, float) else Fraction(cut)
    if not 0 <= cut < 1:
        raise ValueError(f"a quiver cuts part of the delay of a bow, from 0 up to but not including the whole, not {cut}")
    return 1 / (1 - cut)


def _live(item: Mapping[str, Any]) -> bool:
    return (item.get("evidence") or {}).get("level") != HIDDEN


def check(rules: Any, items: Iterable[Mapping[str, Any]]) -> None:
    """Hold the two rules to the catalog (``items``: the items of ``derived/catalog.json``): the arrow is in it, is an ammunition-only item (its slots are the ammunition place and no other), has the name and the damage the rule says, and
    has a live source (its evidence level is not ``hidden``); the quiver is in it, has the name the rule says and a live source (its weight reduction is no field of the catalog: the rule holds it). A rules document that holds neither rule (the frozen level-50 one) has nothing to hold. Raises ``ValueError``
    naming every defect. What the loader cannot see (the catalog) is held here, and the tests of the live rules against the committed catalog call it (``test_archery.py``); no reader of the pipeline calls it, since
    a run over an invented catalog under the live rules (the tests of level 55) has no such items."""
    arrow_value, quiver_value = arrow(rules), quiver(rules)
    if arrow_value is None and quiver_value is None:
        return
    by_key = {item["key"]: item for item in items}
    problems: list[str] = []
    if arrow_value is not None:
        item = by_key.get(arrow_value["item"])
        if item is None:
            problems.append(f"{ARROW}: the item {arrow_value['item']} is not in the catalog")
        else:
            if list(item.get("slots") or []) != [AMMO_SLOT]:
                problems.append(f"{ARROW}: {arrow_value['item']} is not an ammunition-only item (its slots are {', '.join(item.get('slots') or []) or 'none'})")
            damage = (item.get("weapon") or {}).get("dmg")
            if damage != arrow_value["dmg"]:
                problems.append(f"{ARROW}: the damage of {arrow_value['item']} is {damage!r} in the catalog, not {arrow_value['dmg']!r}")
            if item.get("name") != arrow_value["name"]:
                problems.append(f"{ARROW}: the name of {arrow_value['item']} is {item.get('name')!r} in the catalog, not {arrow_value['name']!r}")
            if not _live(item):
                problems.append(f"{ARROW}: {arrow_value['item']} has no live source (its evidence level is {HIDDEN})")
    if quiver_value is not None:
        item = by_key.get(quiver_value["item"])
        if item is None:
            problems.append(f"{QUIVER}: the item {quiver_value['item']} is not in the catalog")
        else:
            if item.get("name") != quiver_value["name"]:
                problems.append(f"{QUIVER}: the name of {quiver_value['item']} is {item.get('name')!r} in the catalog, not {quiver_value['name']!r}")
            if not _live(item):
                problems.append(f"{QUIVER}: {quiver_value['item']} has no live source (its evidence level is {HIDDEN})")
    if problems:
        raise ValueError("the rules of the arrow and the quiver do not agree with the catalog:\n" + "\n".join(f"  - {problem}" for problem in problems))
