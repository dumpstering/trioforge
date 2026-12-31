"""The exalt plan: the recommended effects matched onto the items of a kit.

An item has one focus socket at +1, one click socket at +2, one worn socket at +3 and one proc socket at +4. An effect moves from its **donor** item onto a **host**
item of the kit (moves are free and reversible), under the rules of the wiki's Exaltations page and the checks the game client makes when an exaltation is put in and when
an item is equipped:

* the host is a **like item**: it shares a slot with the donor;
* **where the host is worn counts.** An item's wearable slots are its own slots ANDed with the slots of every exaltation it carries, and the client refuses to put an
  exaltation into an item that is worn in a place its donor does not allow. So a host worn in a place that is not an Any place keeps the slot of that place only if the
  donor has it too (an item that can be worn at the neck, in the main hand or in the off hand cannot take an effect of a main-hand or off-hand item while it is at the neck),
  and the two Any places (the client's Charm and Power Source places) take any item whose remaining slots are not empty, so a host in an Any place is held to sharing one
  slot with the donor and no more (``place``; :data:`PLACE_SLOT` says which slot a place is);
* an item that cannot be upgraded at all (the tier rule ``never``) can neither carry an effect nor give one up, since an effect leaves its donor only when the donor
  reaches the tier of the socket and a host has to be at it (``never``; a donor of that kind is no donor);
* a 2H or primary-only donor needs a **primary host**: an item worn in the primary hand itself (a proc has to be swung);
* a **proc** is hosted only by an item the kit evaluator counts a weapon proc for: a weapon in a hand that swings under the kit's weapon setup (:func:`swings`: the
  main hand under the one-hand-and-shield, two-hand and dual-wield setups, the off hand under dual wield, never an item in an Any place, a shield, an item that is no
  weapon, a bow or a thrown weapon, and no hand under the stick or the bow). The caller says the setup the kit is worn under (``swing``);
* one of the trio's classes can use both items (a class is not narrowed by an exaltation: the host keeps its own classes, and the overlap is the classes of the trio that can
  use both items), and a class that gains from the effect is among them;
* both items have reached the tier the socket opens at: the host is at the tier of the kit, and a donor that arrives below it has to be upgraded (``upgrade``);
* a host carries one effect of a kind, and the plan places one focus of each stacking type (:func:`trioforge.effects.layer.layer` offers one).

Within a kind the plan is the placement of the greatest total score (an assignment, solved exactly); a tie goes to the host that a class which gains most can use, and
to a host that is its own donor. An effect with no host goes to the **no room** list with the reason (:data:`REASONS`). "Any Slot" clicks are carried and are not placed.

The same rules run in the browser for a kit of the visitor's own.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from trioforge.effects.donors import movable, usable_by
from trioforge.effects import layer
from trioforge.effects.layer import SLOT_TIER, Context
from trioforge.model.items import SLOT_GROUPS
from trioforge.model.weapons import SETUPS

__all__ = ["ANY", "KINDS", "PLACE_SLOT", "REASONS", "plan_kit", "swings"]

KINDS = ("focus", "click", "worn", "proc")  # the kinds that need a socket, in the order the sockets open
#: why an effect has no host, in the order the checks run (a later reason means the effect got further)
REASONS = {
    "donor": "no copy of the effect can be moved onto another item and worn by a class of the trio",
    "primary": "needs the item in the primary hand (a 2H or primary-only donor) and the kit has none that the effect can use",
    "slot": "no item in the kit shares a slot with the donor",
    "place": "the item would no longer fit the place it is worn in",
    "never": "the items of the kit that share a slot with the donor cannot be upgraded",
    "swing": "the item it would sit on is not swung where it is worn",
    "class": "no class of the trio that gains from the effect can use both the donor and a like item of the kit",
    "tier": "the kit is below the tier the socket opens at",
    "taken": "every host that can carry it already carries a better effect of its kind",
}
_STEP = ("primary", "slot", "place", "never", "swing", "class")  # the rules a donor and a host are held to, in the order they are checked
_SCALE = 1_000_000  # an assignment weight is the score to six decimals, then two bonus points
_BONUS_MEMBER, _BONUS_OWN = 1, 1
#: the slot group of each place of a kit (:data:`trioforge.model.items.SLOT_GROUPS`, with the places named as the results name them: a group of two is ``EAR1`` and ``EAR2``, ``WRIST1``
#: and ``WRIST2``, ``FINGER1`` and ``FINGER2``, ``ANY1`` and ``ANY2``): the slot an item lists is the group of the place it can be worn in
PLACE_SLOT = {(name if size == 1 else f"{name}{n}"): name for name, size in SLOT_GROUPS for n in range(1, size + 1)}
ANY = "ANY"  # the group of the two Any places: they take any item that has a slot left
HANDS = ("PRIMARY", "SECONDARY")  # the places whose item swings (the kit evaluator counts a weapon index, and a proc, for these only)
_RANGED_SKILLS = ("archery",)  # (and every skill that starts with "throwing")


def needs_primary(donor: Mapping[str, Any]) -> bool:
    """A donor that only fits the primary hand: a 2H weapon or an item whose one slot is PRIMARY."""
    return bool(donor.get("two_hand")) or list(donor["slots"]) == ["PRIMARY"]


def _two_handed(skill: str | None) -> bool:
    """Whether a weapon skill is a two-hander's, as :func:`trioforge.model.items.at_tier` reads it (a test holds the two together)."""
    text = (skill or "").casefold().replace("-", " ")
    return text.startswith("2h") or text.startswith("two hand")


def swings(host: Mapping[str, Any], place: str, setup: str | None) -> bool:
    """Whether the kit evaluator counts a weapon proc for ``host`` worn in ``place`` under the weapon ``setup`` of the kit.

    The rule is that of :func:`trioforge.model.formulas.evaluate`: a proc counts for a hand whose weapon index is not zero (:func:`trioforge.model.formulas.weapon_index`) and
    for no other place, so an item in an Any place or in the range place carries none. The index is zero under the stick setup and with no setup, for an item that is no weapon (a
    shield is none), a weapon with no damage or no delay, a bow or a thrown weapon in a hand, in either hand under the bow setup, and: ``2h`` takes a two-hander in the main hand, ``dw`` a
    one-hander in either hand, ``1h-shield`` a one-hander in the main hand. ``host["weapon"]`` is ``{"skill", "dmg", "delay"}`` for an item that has a weapon (none for a shield or an
    item with no damage or no delay on its page); a test holds this function to ``weapon_index`` over every setup, place and kind of weapon."""
    if place not in HANDS or setup in (None, "stick", "ranged"):
        return False
    weapon = host.get("weapon")
    if not weapon or not weapon["dmg"] > 0 or not weapon["delay"] > 0:
        return False
    skill = (weapon.get("skill") or "").casefold()
    if skill in _RANGED_SKILLS or skill.startswith("throwing"):
        return False
    two_handed = _two_handed(weapon.get("skill"))
    if setup == "2h":
        return place == "PRIMARY" and two_handed
    if setup == "dw":
        return not two_handed
    return place == "PRIMARY" and not two_handed  # "1h-shield"


def _fit(
    donor: Mapping[str, Any], host: Mapping[str, Any], classes: Sequence[str], place: str, kind: str | None = None, setup: str | None = None
) -> tuple[str | None, list[str]]:
    """``(None, overlap)`` when the donor's effect can sit on the host, else ``(the first rule it breaks, [])``. ``host`` has ``classes`` and ``slots`` (and the ``tier_rule`` and ``weapon``
    that :func:`swings` and the rule of an item that cannot be upgraded read); ``place`` is where the host is worn in the kit and ``kind`` the kind of the effect, a ``proc`` being held to
    :func:`swings` under ``setup``. A 2H or primary-only donor needs the host in the primary hand itself (``PRIMARY``), not in the secondary hand or an Any place; a host in a place that is not
    an Any place must have the slot of that place and so must the donor (the item is worn there afterwards); an item that cannot be upgraded is no host. The classes are those of the two items
    as they are: an exaltation narrows the slots of an item and not its classes."""
    if needs_primary(donor) and not (place == "PRIMARY" and "PRIMARY" in host["slots"]):
        return "primary", []
    if not set(donor["slots"]) & set(host["slots"]):
        return "slot", []
    slot = PLACE_SLOT[place]
    if slot != ANY and not (slot in donor["slots"] and slot in host["slots"]):
        return "place", []
    if not movable(host):
        return "never", []
    if kind == "proc" and not swings(host, place, setup):
        return "swing", []
    both = [c for c in classes if ("ALL" in donor["classes"] or c in donor["classes"]) and ("ALL" in host["classes"] or c in host["classes"])]
    if not both:
        return "class", []
    return None, both


def _assign(weights: list[list[int]]) -> list[int | None]:
    """The columns that give the greatest total weight, one for each row (``None`` for a row left out: its weight there is 0). Hungarian method, integers."""
    rows = len(weights)
    if not rows:
        return []
    cols = len(weights[0]) + rows  # a dummy column for each row, so that every row has a place
    inf = float("inf")
    cost = [[-(weights[i][j]) if j < len(weights[0]) else 0 for j in range(cols)] for i in range(rows)]
    u, v = [0] * (rows + 1), [0] * (cols + 1)
    owner, way = [0] * (cols + 1), [0] * (cols + 1)
    for i in range(1, rows + 1):
        owner[0] = i
        j0 = 0
        minimum = [inf] * (cols + 1)
        used = [False] * (cols + 1)
        while True:
            used[j0] = True
            i0, delta, j1 = owner[j0], inf, 0
            for j in range(1, cols + 1):
                if not used[j]:
                    current = cost[i0 - 1][j - 1] - u[i0] - v[j]
                    if current < minimum[j]:
                        minimum[j], way[j] = current, j0
                    if minimum[j] < delta:
                        delta, j1 = minimum[j], j
            for j in range(cols + 1):
                if used[j]:
                    u[owner[j]] += delta
                    v[j] -= delta
                else:
                    minimum[j] -= delta
            j0 = j1
            if owner[j0] == 0:
                break
        while j0:
            j1 = way[j0]
            owner[j0] = owner[j1]
            j0 = j1
    answer: list[int | None] = [None] * rows
    for j in range(1, cols + 1):
        if owner[j] and j - 1 < len(weights[0]) and weights[owner[j] - 1][j - 1] > 0:
            answer[owner[j] - 1] = j - 1
    return answer


def plan_kit(
    options: Mapping[str, Sequence[Mapping[str, Any]]],
    kit: Sequence[tuple[str, str]],
    hosts: Mapping[str, Mapping[str, Any]],
    ctx: Context,
    classes: Sequence[str],
    role: str,
    tier: int,
    setup: str | None,
) -> dict[str, list[dict[str, Any]]]:
    """Place the ``options`` of a role (:func:`trioforge.effects.layer.layer`) on the items of ``kit``.

    ``kit`` is ``(place, item key)`` for each filled place; ``hosts`` maps an item key to its ``classes`` and ``slots`` (and its ``tier_rule`` and ``weapon``, which the rules of an item that cannot
    be upgraded and of a proc read: :func:`swings`); ``tier`` is the tier of the kit; ``setup`` is the weapon setup the kit is worn under (``1h-shield``, ``2h``, ``dw``, ``stick`` or ``ranged``, or
    ``None`` for a kit that scores no weapon: nothing then swings), which the caller knows from the shard the kit was solved in or from the view the kit was drawn for, and is never
    worked out from the hands here. Returns
    ``{"rows": [...], "noroom": [...]}``: a row is ``{"k": kind, "e": effect id, "d": donor key, "p": place, "h": host key, "c": overlapping classes,
    "u": 1 if the donor has to be upgraded to the socket's tier}``; a no-room entry is ``{"k", "e", "w": reason}``. Rows are in the order of the sockets and, in a kind,
    of the score.

    A host is useful only if a class that gains from the effect can use both items (a focus that helps the Paladin is not placed on an item only the Monk can wear): a
    focus counts for its score times the share of its gain that the overlapping classes keep (:func:`trioforge.effects.layer.focus_gain`), any other effect for its
    score, and an effect that no overlapping class can profit from (:func:`trioforge.effects.layer.gain_possible`) breaks the ``class`` rule."""
    if setup is not None and setup not in SETUPS:
        raise ValueError(f"unknown setup {setup!r} (use {', '.join(map(repr, SETUPS))} or None)")
    rows: list[dict[str, Any]] = []
    noroom: list[dict[str, Any]] = []
    classes = list(classes)
    places = [(place, key) for place, key in kit if key in hosts]
    for place, _ in places:
        if place not in PLACE_SLOT:
            raise ValueError(f"{place!r} is not a place of a kit ({', '.join(PLACE_SLOT)})")
    for kind in KINDS:
        entries = list(options.get(kind, ()))
        if not entries:
            continue
        needs = SLOT_TIER[kind]
        if tier < needs:  # the kit's items have not reached the tier the socket opens at: nothing of this kind can be placed
            noroom.extend({"k": kind, "e": option["effect"], "w": "tier"} for option in entries)
            continue
        cells: list[list[dict[str, Any] | None]] = []
        failed: list[int] = []
        for option in entries:
            effect = ctx.by_id[option["effect"]]
            donors = sorted((d for d in effect["items"] if d["eligible"] and movable(d) and usable_by(d, classes)), key=lambda d: (d["access"], -len(d["slots"])))
            gains = layer.focus_gains(effect, classes, role, ctx) if kind == "focus" else {}
            if not donors:
                cells.append([None] * len(places))
                failed.append(-2)
                continue
            deepest = -1
            line: list[dict[str, Any] | None] = []
            for place, key in places:
                best: dict[str, Any] | None = None
                for donor in donors:
                    step, overlap = _fit(donor, hosts[key], classes, place, kind, setup)
                    if step is None:
                        if kind == "focus":
                            gain, full = sum(gains[c] for c in overlap), sum(gains[c] for c in usable_by(donor, classes))
                            step = None if gain > 0 else "class"
                            value = option["score"] * gain / full if gain > 0 else 0.0
                        else:
                            value = option["score"]
                            step = None if layer.gain_possible(effect, kind, overlap, classes, ctx) else "class"
                    if step is not None:
                        deepest = max(deepest, _STEP.index(step))
                        continue
                    bonus = (_BONUS_MEMBER if option["member"] in overlap else 0) + (_BONUS_OWN if donor["key"] == key else 0)
                    weight = round(value * _SCALE) * 100 + 1 + bonus
                    if best is None or weight > best["weight"]:  # (the donors are in order of ease: the first of the best weight stays)
                        best = {"weight": weight, "donor": donor, "overlap": overlap}
                line.append(best)
            cells.append(line)
            failed.append(deepest)
        chosen = _assign([[cell["weight"] if cell else 0 for cell in line] for line in cells]) if places else [None] * len(entries)
        for option, line, column, deepest in zip(entries, cells, chosen, failed, strict=True):
            if column is None:
                if deepest == -2:
                    reason = "donor"
                elif any(cell is not None for cell in line):
                    reason = "taken"
                else:
                    reason = _STEP[deepest] if deepest >= 0 else "slot"
                noroom.append({"k": kind, "e": option["effect"], "w": reason})
                continue
            place, key = places[column]
            cell = line[column]
            assert cell is not None
            donor = cell["donor"]
            rows.append({
                "k": kind, "e": option["effect"], "d": donor["key"], "p": place, "h": key, "c": cell["overlap"],
                "u": 1 if donor["arrival"] is not None and donor["arrival"] < needs else 0,
            })  # fmt: skip
    return {"rows": rows, "noroom": noroom}
