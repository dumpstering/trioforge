"""The data of the Pet gear section of a trio page: what every pet of a trio can use, as a small file that the page fetches when the section is opened.

The section says, in plain words and with no claim about damage per second:

* how many pets the trio can have out at once, and that one set of pet gear is shared by all of them (:mod:`trioforge.pets`: the facts of ``rules/pets.json``);
* who can use what: every pet can use Warrior items and the items of the trio's three classes, and each kind of pet of the trio has the second class it is known to have, or "not known yet";
* the pet inventory slots of the trio, marked as the wiki's figure;
* for each tier the page offers, the best main hand, off hand and two-hander that every pet can use by the ratio of damage to delay, each with its source and, when the best one is a raid drop that
  nobody without a raid can get, an easier one; and the one worn haste item with the most haste that every pet can use;
* what is not settled.

**The pool** is the one the kits are made from (``trioforge.precompute.grid.select_items`` and ``pool_dicts``): an item whose evidence level is ``strict`` or ``wiki`` (so it has a page of its own), that
is not marked ``not-for-bis``, is not locked to a deity, and lists a slot of a place of a kit; and, since the section is about what a pet can be given to carry and a summoned item cannot be raised to
a tier, no item whose tier rule is ``spell``. Race limits do not apply to a pet, so none is read. **The numbers of a weapon at a tier** are ``at_tier``'s (:func:`trioforge.model.items.at_tier`), the
function the pages of the items use, and nothing is worked out here: the damage of each tier is taken from the vector of the item at that tier, and the delay never changes. **The hands** are the
model's own (:func:`trioforge.model.weapons.allowed_in_hand` in the ``dw`` and ``2h`` setups: a one-hander in either hand, a two-hander in the main hand alone, a bow or a thrown weapon in neither).

**The choice** (:func:`choose`) is made for each tier on the ratio of damage to delay, compared exactly (a fraction, never a rounded figure). A tie goes to the greater damage, then the name, then the key.
A Lore weapon is never offered for both hands: when the best off hand is the best main hand and is Lore, the off hand is the next one. A weapon whose sources are all raid drops (the zones of the rule
``effects.raid_zones`` and any zone whose name starts with Plane of: the test that the effects layer's access cost uses) and that has no other place it can be had from is "hard": for each hand where the best
weapon is hard the file also has the best weapon that is shown to be easy (:func:`easier`), when there is one. **A quest is a way to get an item only as far as the record of the quest says**: a quest whose title
names a raid zone or a plane anywhere in it (:func:`names_raid_zone`) is a raid source; one whose record (``derived/quests.json``) asks for an item that comes only from a raid zone or a plane is a raid source
too (:func:`quest_statuses`); a class epic is never easier, whatever its record says; and a quest with no record is neither, since nothing says what it asks for. An item whose sources are cut in the table (it
drops in more zones than the table names), are not known, or are quests that no record bears out is neither hard nor easy, and is offered as nothing: nothing is said of how hard it is to get. An item the
catalog marks as one that can never be raised (``tier_rule`` ``never``) is offered at +0 and at no tier above it.

**The file** (``data/<slug>/pets.json``, one for each trio that has a pet class: :func:`file_name`) is compact JSON in the format of the other data files of the page (``v``, ``release``, ``license``,
``attribution`` first). Its words are written here, once (:func:`lines_of`), and the page code draws them; the rows of the weapons are numbers and the page code adds the same few words round them that
:func:`render_text` does (a test holds the two to a fixture)::

    {"v": 1, ..., "trio": "mag-nec-enc", "rules": "<version of rules/pets.json>", "tiers": [0, 4, 10, 11],
     "lines": {"count": text, "who": text, "kinds": [text, ...], "slots": text, "ratio": text, "haste": text, "caveats": text},
     "items": {"<key>": [name, where]},                 # the items named below, and where each comes from ("" for no known source)
     "weapons": {"<tier>": [[row, key, damage, delay, ratio], ...]},   # row: m main hand, o off hand, t two-hander; em, eo, et the easier ones
     "haste": {"<tier>": [key, haste]}}                  # the worn haste item every pet can use, and its haste at that tier
"""

from __future__ import annotations

import json
import math
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from typing import Any

from trioforge import pets as pet_module
from trioforge.classes import CLASS_NAMES
from trioforge.data.jsonio import render
from trioforge.pets import PetRules
from trioforge.scope import trio_codes
from trioforge.site import data

__all__ = [
    "BODY_SLOTS",
    "Choice",
    "Entry",
    "NAME",
    "Pool",
    "WEARABLE_SLOTS",
    "build_pool",
    "choose",
    "document",
    "easier",
    "file_address",
    "file_name",
    "is_raid_zone",
    "lines_of",
    "names_raid_zone",
    "quest_records",
    "quest_statuses",
    "ratio_text",
    "render_text",
    "rules_page_rows",
    "site_pets_json",
    "source_of",
]

NAME = "pets.json"
#: the slots of the places of a kit: an item must list one to be in the pool (``trioforge.precompute.grid.WEARABLE_SLOTS``; a test holds the two together)
WEARABLE_SLOTS = frozenset(data.SLOT_INSTANCES)
#: the places of a kit that a worn item (armor, jewelry) fits, which is what the haste item is chosen among: the hands and the range are the weapons' (a shield in the off hand is no haste item)
BODY_SLOTS = frozenset({"HEAD", "FACE", "EAR", "NECK", "SHOULDERS", "ARMS", "BACK", "WRIST", "HANDS", "FINGER", "CHEST", "LEGS", "FEET", "WAIST"})
#: the labels of the rows of the weapons, by the row code of the file
ROW_LABELS = {
    "m": "Main hand",
    "o": "Off hand",
    "t": "Two-hander",
    "em": "Easier to get, main hand",
    "eo": "Easier to get, off hand",
    "et": "Easier to get, two-hander",
}
#: how many places a "where" names before it says how many more there are
WHERE_ZONES = 2
WHERE_GROUPS = 2
MAX_WHERE = 140


def file_name(slug: str) -> str:
    """The path of a trio's file in the site: ``data/<slug>/pets.json``."""
    return f"data/{slug}/{NAME}"


def file_address(slug: str) -> str:
    """The address the page fetches it by (``data-pets`` of the section)."""
    return "/" + file_name(slug)


# ---- the sources of an item ---------------------------------------------------------------------------------------------------


def is_raid_zone(zone: str, raid_zones: Iterable[str]) -> bool:
    """Whether a zone is one that needs a raid or a hard group: a zone of the rule ``effects.raid_zones``, or any whose name starts with Plane of. It is the test of
    :func:`trioforge.effects.donors.access_cost` (a test holds the two together)."""
    return zone in raid_zones or zone.startswith("Plane of")


def _list_text(names: Sequence[str], more: int = 0, shown: int = WHERE_ZONES) -> str:
    kept = list(names[:shown])
    rest = len(names) - len(kept) + more
    text = ", ".join(kept)
    return f"{text} and {rest} more" if rest > 0 else text


#: a class epic: the quests that the game's classes are given their best weapons for, which ask for items of the raids (the records of the quests say so for the five this site has)
EPIC = re.compile(r"\bEpic Quest\b")
#: what a quest is as a way to get an item: a source in a raid, one that is no raid, or one of which nothing is said
RAID, OPEN, UNKNOWN = "raid", "open", "unknown"


def names_raid_zone(title: str, raid_zones: Iterable[str]) -> bool:
    """Whether a title (of a quest) names a raid zone or a plane anywhere in it: "Plane of" in it, or a zone of the rule ``effects.raid_zones``."""
    return "Plane of" in title or any(zone in title for zone in raid_zones)


def _quest_kind(title: str, quests: Mapping[str, str] | None, raid: frozenset[str]) -> str:
    """A quest as a way to get an item: a raid source (its title names a raid zone, or its record asks for an item that only a raid gives), a way that is none (its record exists and asks for nothing of the kind, and it
    is no class epic), or nothing is said (no record, or a class epic that no record shows to be gated)."""
    if names_raid_zone(title, raid):
        return RAID
    status = (quests or {}).get(title)
    if status == "gated":
        return RAID
    if EPIC.search(title):
        return UNKNOWN
    return OPEN if status == "open" else UNKNOWN


def quest_records(path: Any) -> list[dict[str, Any]]:
    """The quests of a quest table file (``derived/quests.json``: ``{"quests": [{"title", "wants", ...}]}``), read strictly. A :class:`ValueError` for a file that is not one."""
    from trioforge.data.jsonio import JsonFileError, load_strict

    try:
        records = load_strict(path)["quests"]
    except (JsonFileError, KeyError, TypeError) as error:
        raise ValueError(f"the quest table {Path(path).name} is not a table of quests ({type(error).__name__})") from None
    if not isinstance(records, list) or not all(isinstance(one, dict) and isinstance(one.get("title"), str) for one in records):
        raise ValueError(f"the quest table {Path(path).name} is not a list of quests with a title")
    return records


def quest_statuses(records: Iterable[Mapping[str, Any]], items: Iterable[Mapping[str, Any]], raid_zones: Iterable[str]) -> dict[str, str]:
    """What the records of the quests say of each: ``gated`` when it asks for (``wants``) an item that comes only from a raid zone or a plane, ``open`` when it asks for nothing of the kind. A title with no record is
    not in the answer. An item is "only from a raid" when the catalog lists it by that name (the case does not matter), with drops in raid zones or planes and no other source (no vendor, quest, recipe or
    foraging place); a name the catalog lacks, or that one of its items of the name can be had otherwise, asks for nothing of the kind. ``items`` are the items of the catalog (each with ``name`` and ``sources``)."""
    raid = frozenset(raid_zones)
    named: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for item in items:
        named[str(item["name"]).casefold()].append(item)

    def raid_only(item: Mapping[str, Any]) -> bool:
        sources = item.get("sources") or {}
        zones = [drop.get("zone") or "" for drop in sources.get("drops") or ()]
        return bool(zones) and all(is_raid_zone(zone, raid) for zone in zones) and not (sources.get("sold_by") or sources.get("quests") or sources.get("crafted") or sources.get("foraged"))

    def gated(want: str) -> bool:
        found = named.get(str(want).casefold(), [])
        return bool(found) and all(raid_only(item) for item in found)

    found_statuses: dict[str, str] = {}
    for record in records:
        title = record["title"]
        if any(gated(want) for want in record.get("wants") or ()) or found_statuses.get(title) == "gated":
            found_statuses[title] = "gated"
        else:
            found_statuses[title] = "open"
    return found_statuses


def source_of(source: Mapping[str, Any] | None, raid_zones: Iterable[str], quests: Mapping[str, str] | None = None) -> tuple[bool, bool, str]:
    """What the source summary of a record of the item table says, as ``(hard, easy, where)``.

    ``hard``: the item can be had only from drops in raid zones and quests that are raid sources, and the summary is not cut. ``easy``: it can be had from a vendor, a recipe, foraging, a drop in a zone that is not
    a raid zone or a quest that the record of it shows is none (``quests``: the title of a quest to ``open`` or ``gated``, :func:`quest_statuses`; a quest with no record, and a class epic, is not easy). Neither: the
    table has no source for it, or cut some of them, or the quests it has are not shown to be either, and nothing is said of how hard it is to get. ``where`` is the words for a row: up to two groups of
    the places (a drop is its zone and the creatures the rule of who drops an item names there)."""
    from trioforge.precompute import shards  # (here and not at the top: the module pulls in the model, which a page of the site does not otherwise need)

    if not source:
        return False, False, ""
    raid = frozenset(raid_zones)
    more = source.get("more") or {}
    drops = list(source.get("drops") or ())
    marks = list(source.get("mobs") or ())
    titles = list(source.get("quests") or ())
    sold = list(source.get("sold") or ())
    forage = list(source.get("forage") or ())
    crafted = int(source.get("crafted") or 0)
    kinds = [_quest_kind(title, quests, raid) for title in titles]
    easy = any(not is_raid_zone(zone, raid) for zone in drops) or OPEN in kinds or bool(sold) or bool(forage) or crafted > 0
    hard = not easy and bool(drops or titles) and not more and UNKNOWN not in kinds
    groups: list[str] = []
    if drops:
        zones = [f"{zone} ({words})" if (words := shards.mob_words(marks[at] if at < len(marks) else 0)) else zone for at, zone in enumerate(drops)]
        groups.append("Drops in " + _list_text(zones, more.get("drops", 0)))
    if titles:
        groups.append("Quest: " + _list_text(titles, more.get("quests", 0)))
    if sold:
        groups.append("Sold in " + _list_text(sold, more.get("sold", 0)))
    if crafted:
        groups.append("Crafted" if crafted == 1 else f"Crafted ({crafted} recipes)")
    if forage:
        groups.append("Foraged in " + _list_text(forage, more.get("forage", 0)))
    where = "; ".join(groups[:WHERE_GROUPS])
    if len(where) > MAX_WHERE:
        where = where[: MAX_WHERE - 3].rstrip() + "..."
    return hard, easy, where


# ---- the pool -----------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Entry:
    """One item of the pool, with what the choice reads of it at each tier. ``damage`` and ``haste`` are by tier (the tiers the pool was made for); ``delay`` is the weapon's, which no tier changes."""

    key: str
    name: str
    classes: frozenset[str]
    lore: bool
    main: bool
    off: bool
    two: bool
    hard: bool
    easy: bool
    where: str
    never: bool = False  # the catalog says the item can never be raised (``tier_rule`` ``never``): it is what it is at +0 and is offered at no tier above
    delay: int = 0
    damage: Mapping[int, int] = field(default_factory=dict)
    haste: Mapping[int, int] = field(default_factory=dict)

    def ratio(self, tier: int) -> Fraction:
        """The damage of the item at ``tier`` over its delay, exactly."""
        return Fraction(self.damage[tier], self.delay)

    def order(self, tier: int) -> tuple[Any, ...]:
        """The order of the choice at ``tier``: the greater ratio first, then the greater damage, then the name and the key (a tie never depends on the order the table lists them in)."""
        return (-self.ratio(tier), -self.damage[tier], self.name.casefold(), self.key)


@dataclass(frozen=True)
class Pool:
    """The items a section can name: the weapons and the worn haste items of the pool of the kits, made once for the whole site (:func:`build_pool`)."""

    tiers: tuple[int, ...]
    weapons: tuple[Entry, ...]
    hasteners: tuple[Entry, ...]


def in_kit_pool(record: Mapping[str, Any]) -> bool:
    """Whether a record of the item table is an item the kits are made from, and one a pet can carry at a tier: see the module's words."""
    evidence = record.get("evidence") or {}
    if evidence.get("level") not in ("strict", "wiki"):
        return False
    if "not-for-bis" in (evidence.get("codes") or ()):
        return False
    if record.get("deity") is not None:
        return False
    if record.get("tier_rule") == "spell":
        return False
    return bool(WEARABLE_SLOTS & set(record.get("slots") or ()))


def build_pool(table: Mapping[str, Any], rules: Any, tiers: Sequence[int], raid_zones: Iterable[str] | None = None, quests: Mapping[str, str] | None = None) -> Pool:
    """The pool of an item table (the results' own: ``table["items"]`` and ``table["defaults"]``) under ``rules`` (the rules object ``at_tier`` reads) for ``tiers``.

    ``raid_zones`` are the zones of the rule ``effects.raid_zones`` (the rules' own when none are given). ``quests`` say what the record of each quest shows (:func:`quest_statuses`): a build without the catalog has
    none, and no quest is then a way that is easier."""
    from trioforge.export import browser  # (here and not at the top, for the reason ``source_of`` gives)
    from trioforge.model import items as item_model
    from trioforge.model import weapons as weapon_model

    wanted = tuple(sorted(set(tiers)))
    if not wanted:
        raise ValueError("a pool is made for at least one tier")
    raid = frozenset(rules.get("effects.raid_zones") if raid_zones is None else raid_zones)
    weapons: list[Entry] = []
    hasteners: list[Entry] = []
    for record in table["items"]:
        if not in_kit_pool(record):
            continue
        original = browser.item_to_catalog(record, table["defaults"])
        vecs = {tier: item_model.at_tier(original, tier, rules) for tier in wanted}
        first = vecs[wanted[0]]
        hard, easy, where = source_of(record.get("source"), raid, quests)
        common = {
            "key": browser.record_key(record), "name": record["name"], "classes": first.classes, "lore": first.lore, "hard": hard, "easy": easy, "where": where,
            "never": record.get("tier_rule") == "never",
        }  # fmt: skip
        if first.weapon is not None and first.weapon.dmg > 0 and first.weapon.delay > 0:
            main = "PRIMARY" in first.slots and weapon_model.allowed_in_hand(first, "primary", "dw")
            off = "SECONDARY" in first.slots and weapon_model.allowed_in_hand(first, "secondary", "dw")
            two = "PRIMARY" in first.slots and weapon_model.allowed_in_hand(first, "primary", "2h")
            if main or off or two:
                if any(vec.weapon.delay != first.weapon.delay for vec in vecs.values()):
                    raise ValueError(f"{common['key']}: the delay of a weapon changes with the tier, which the section cannot rank")
                weapons.append(
                    Entry(**common, main=main, off=off, two=two, delay=first.weapon.delay, damage={tier: vec.weapon.dmg for tier, vec in vecs.items()})
                )
        elif first.weapon is None and BODY_SLOTS & first.slots and original["stats"].get("HASTE", 0) > 0:
            hasteners.append(Entry(**common, main=False, off=False, two=False, haste={tier: vec.haste for tier, vec in vecs.items()}))
    return Pool(wanted, tuple(weapons), tuple(hasteners))


# ---- the choice ---------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Choice:
    """The weapons offered at one tier: the best main hand, off hand and two-hander every pet can use (None for none), and the easier ones (None where the best is not hard, or nothing easier exists)."""

    main: Entry | None = None
    off: Entry | None = None
    two: Entry | None = None
    easy_main: Entry | None = None
    easy_off: Entry | None = None
    easy_two: Entry | None = None


def _first(ranked: Sequence[Entry], other: Entry | None) -> Entry | None:
    """The first of ``ranked`` that may stand beside ``other`` in the other hand: not the same Lore weapon (one can be carried), the same weapon twice otherwise."""
    for entry in ranked:
        if other is not None and entry.key == other.key and entry.lore:
            continue
        return entry
    return None


def easier(main: Entry | None, off: Entry | None, mains: Sequence[Entry], offs: Sequence[Entry]) -> tuple[Entry | None, Entry | None]:
    """The main hand and the off hand to offer where the best ones are hard to get. ``mains`` and ``offs`` are every candidate in the order of the choice, and only one that is shown to be easy is offered. A hand
    whose best weapon is not hard has none (nothing is easier to say), and the pair never holds one Lore weapon twice, the other hand's weapon being the one shown there."""
    easy_main = easy_off = None
    easy_mains = [entry for entry in mains if entry.easy]  # (only what is shown to be easy: an item of which nothing is said is not offered)
    easy_offs = [entry for entry in offs if entry.easy]
    if main is not None and main.hard:
        easy_main = _first(easy_mains, off if off is not None and not off.hard else None)
    if off is not None and off.hard:
        easy_off = _first(easy_offs, easy_main if easy_main is not None else main)
    return easy_main, easy_off


def _order_key(pool: Sequence[Entry], tier: int) -> Any:
    """The key that sorts ``pool`` as :meth:`Entry.order` does, without a fraction to compare: every ratio is the damage over a delay, so with the least common multiple of the delays each is a whole number
    (the damage times how many times its delay goes into that multiple), and two ratios are equal, or the one greater, exactly when these are. A pool with a delay that is not above zero keeps :meth:`Entry.order`
    (where the ratio of such an entry is refused as it always was)."""
    delays = {entry.delay for entry in pool}
    if not delays or min(delays) <= 0:
        return lambda entry: entry.order(tier)
    common = math.lcm(*delays)

    def key(entry: Entry) -> tuple[Any, ...]:
        damage = entry.damage[tier]
        return (-(damage * (common // entry.delay)), -damage, entry.name.casefold(), entry.key)

    return key


def choose(entries: Iterable[Entry], tier: int) -> Choice:
    """The weapons offered at ``tier`` from the entries a trio's pets can all use (see the module's words)."""
    pool = [entry for entry in entries if tier == 0 or not entry.never]  # (an item that can never be raised is its +0 self at every tier: it is offered at +0 and at no tier above)
    held = [entry for entry in pool if entry.main or entry.off or entry.two]
    ordered = sorted(held, key=_order_key(held, tier))  # (once for the three hands: the entries of a hand, taken from the sorted list, are in the order that sorting them alone gives, equal ones as they came)
    mains = [entry for entry in ordered if entry.main]
    offs = [entry for entry in ordered if entry.off]
    twos = [entry for entry in ordered if entry.two]
    main = mains[0] if mains else None
    off = _first(offs, main)
    two = twos[0] if twos else None
    easy_main, easy_off = easier(main, off, mains, offs)
    easy_two = next((entry for entry in twos if entry.easy), None) if two is not None and two.hard else None
    return Choice(main, off, two, easy_main, easy_off, easy_two)


def choose_haste(entries: Iterable[Entry], tier: int) -> Entry | None:
    """The worn item with the most haste at ``tier`` that every pet can use. Equal haste goes to the one that is not known to be a raid drop only, then the name and the key."""
    ranked = sorted((entry for entry in entries if entry.haste.get(tier, 0) > 0 and (tier == 0 or not entry.never)), key=lambda entry: (-entry.haste[tier], entry.hard, entry.name.casefold(), entry.key))
    return ranked[0] if ranked else None


# ---- the words ----------------------------------------------------------------------------------------------------------------


def ratio_text(damage: int, delay: int) -> str:
    """The ratio of damage to delay with two decimals, rounded half up (``Decimal``, so no float decides a digit)."""
    return str((Decimal(damage) / Decimal(delay)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _names(codes: Sequence[str]) -> str:
    names = [CLASS_NAMES[code] for code in codes]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def lines_of(trio: Sequence[str], rules: PetRules) -> dict[str, Any]:
    """The words of a trio's section that do not depend on a tier, from the facts of ``rules/pets.json``: ``count``, ``who``, ``kinds`` (a line for each class that has a pet), ``slots``, ``ratio``,
    ``haste`` and ``caveats``."""
    codes = trio_codes(trio)
    count = pet_module.pet_count(codes, rules)
    arte = pet_module.at_once_reason(codes, rules)
    if count <= 1 or arte is None:
        said = "This trio can have 1 pet out at once. One set of pet gear is enough."
    else:
        word = {2: "two", 3: "three"}.get(count, str(count))
        said = (
            f"This trio can have {count} pets out at once ({arte}, a special ability, gives {word} pets to a trio with {word} of {_names(rules.counted)}). "
            "One set of pet gear is shared by all of them: one set is enough."
        )
    who = f"Every pet can use Warrior items and the items of your three classes ({_names(codes)}). Race limits do not apply to pets."
    shared = set(pet_module.shared_classes(codes, rules))
    kind_lines: list[str] = []
    for cls in (code for code in codes if code in rules.pet_classes):
        mine = [kind for kind in pet_module.kinds(codes, rules) if kind.cls == cls]
        name = CLASS_NAMES[cls]
        if len(mine) == 1 and mine[0].extra is None:
            kind_lines.append(f"{name} pet: the second class it uses is not known yet.")
        elif len(mine) == 1:
            extra = mine[0].extra
            tail = ", which are already in your set" if extra in shared else ""
            kind_lines.append(f"{name} pet: also uses {CLASS_NAMES[extra]} items{tail}.")
        else:
            parts = [f"the {kind.label} also uses {CLASS_NAMES[kind.extra]} items" if kind.extra else f"the second class of the {kind.label} is not known yet" for kind in mine]
            kind_lines.append(f"{name} pets: " + ", ".join(parts[:-1]) + " and " + parts[-1] + ".")
    slots = f"Pet inventory: {pet_module.slot_count(codes, rules)} slots. This is the wiki's figure, and the exact count is not settled."
    ratio = (
        "Weapons are ranked by ratio, damage divided by delay, which is the main factor of a pet's damage; a higher tier raises the damage and leaves the delay as it is. "
        "This page makes no claim about damage per second. A Lore weapon (only one can be carried) is never offered for both hands. "
        "Where the best weapon can be had only from a raid, the best one that can be had some other way is shown as easier to get."
    )
    haste = "It is not settled whether worn haste speeds a pet up while a pet haste spell is on."
    caveats = (
        'Some weapons and effects are marked "No Pet" in the game, and this site cannot see that mark. '
        "The second class of the newer pets of Rulers of Kunark is not settled. "
        "It is not settled whether you can wield a Lore weapon and also give one to your pet."
    )
    return {"count": said, "who": who, "kinds": kind_lines, "slots": slots, "ratio": ratio, "haste": haste, "caveats": caveats}


# ---- the file -----------------------------------------------------------------------------------------------------------------


def document(slug: str, trio: Sequence[str], pool: Pool, rules: PetRules, tiers: Sequence[int], credit: data.Credit) -> dict[str, Any]:
    """The file of one trio as a document (:func:`site_pets_json` writes it), for ``tiers`` (the ones its page offers: each must be one the pool was made for)."""
    codes = trio_codes(trio)
    if not pet_module.has_pet(codes, rules):
        raise ValueError(f"{slug} has no pet class, so it has no Pet gear section and no file")
    usable = frozenset(pet_module.shared_classes(codes, rules))
    weapons = [entry for entry in pool.weapons if entry.classes & usable]
    hasteners = [entry for entry in pool.hasteners if entry.classes & usable]
    offered = tuple(sorted(set(tiers)))
    missing = [tier for tier in offered if tier not in pool.tiers]
    if missing:
        raise ValueError(f"the pool was not made for the tier +{missing[0]}")
    named: dict[str, list[str]] = {}
    rows_by_tier: dict[str, list[list[Any]]] = {}
    haste_by_tier: dict[str, list[Any]] = {}

    def name(entry: Entry) -> str:
        named.setdefault(entry.key, [entry.name, entry.where])
        return entry.key

    for tier in offered:
        picked = choose(weapons, tier)
        rows: list[list[Any]] = []
        for code, entry in (("m", picked.main), ("o", picked.off), ("t", picked.two), ("em", picked.easy_main), ("eo", picked.easy_off), ("et", picked.easy_two)):
            if entry is not None:
                rows.append([code, name(entry), entry.damage[tier], entry.delay, ratio_text(entry.damage[tier], entry.delay)])
        rows_by_tier[str(tier)] = rows
        found = choose_haste(hasteners, tier)
        if found is not None:
            haste_by_tier[str(tier)] = [name(found), found.haste[tier]]
    return {
        "v": data.BROWSER_VERSION,
        "release": credit.release,
        "license": credit.license,
        "attribution": credit.attribution,
        "trio": slug,
        "rules": rules.version,
        "tiers": list(offered),
        "lines": lines_of(codes, rules),
        "items": named,
        "weapons": rows_by_tier,
        "haste": haste_by_tier,
    }


def site_pets_json(slug: str, trio: Sequence[str], pool: Pool, rules: PetRules, tiers: Sequence[int], credit: data.Credit) -> str:
    """The file of a trio as the page fetches it (:func:`document`, one top-level key to a line)."""
    return render(document(slug, trio, pool, rules, tiers, credit), per_line=("lines", "items", "weapons", "haste"))


# ---- the same words, as text ----------------------------------------------------------------------------------------------------


def _row_text(doc: Mapping[str, Any], row: Sequence[Any], main_key: str | None) -> str:
    code, key, damage, delay, ratio = row
    name, where = doc["items"][key]
    again = " (a second copy)" if code == "o" and key == main_key else ""
    text = f"{ROW_LABELS[code]}: {name}{again}, ratio {ratio} (damage {damage}, delay {delay})."
    return f"{text} {where}." if where else text


def render_text(doc: Mapping[str, Any], tier: int) -> str:
    """What the section says for ``tier``, as lines of text, in the order and with the words the page code draws (a test holds the page code to this, over a fixture)."""
    lines = doc["lines"]
    out = [lines["count"], lines["who"], *lines["kinds"], lines["slots"], ""]
    out.append(f"Weapons every pet can use, at +{tier}")
    out.append(lines["ratio"])
    rows = doc["weapons"].get(str(tier))
    listed = rows is not None  # (a tier the file does not list: the page code says so for the weapons and for the haste item)
    rows = rows or []
    main_key = next((row[1] for row in rows if row[0] == "m"), None)
    if not listed:
        out.append("Pet gear is not listed for this tier.")
    elif not rows:
        out.append("No weapon that every pet of this trio can use is listed.")
    out += [_row_text(doc, row, main_key) for row in rows]
    out.append("")
    out.append("Worn haste item every pet can use")
    found = doc["haste"].get(str(tier))
    if found is None:
        out.append("No worn item with haste that every pet of this trio can use is listed." if listed else "Pet gear is not listed for this tier.")
    else:
        name, where = doc["items"][found[0]]
        text = f"{name}, {found[1]}% haste at +{tier}."
        out.append(f"{text} {where}." if where else text)
    out.append(lines["haste"])
    out.append("")
    out.append("What is not settled")
    out.append(lines["caveats"])
    return "\n".join(out)


# ---- the Rules page -----------------------------------------------------------------------------------------------------------


def rules_page_rows(rules: PetRules) -> list[dict[str, Any]]:
    """The facts as the Rules page shows them, in the order of the file: what a rule of ``rules.json`` shows there (the id, the title, the value in words, the unit, the seal and its label, the date,
    the notes, whether it is open, and the sources with an address where they have one)."""
    from trioforge.site import content

    rows = []
    for fact in rules.facts:
        rows.append(
            {
                "id": fact.id,
                "title": fact.title,
                "value": content.format_value(fact.value),
                "unit": fact.unit,
                "seal": fact.seal,
                "seal_label": content.SEALS[fact.seal][0],
                "date": fact.date,
                "open": fact.status == "open",
                "notes": fact.notes,
                "sources": [{"text": f"Client file: {source.text}" if source.kind == "client-file" else source.text, "href": source.href, "kind": source.kind} for source in fact.sources],
            }
        )
    return rows
