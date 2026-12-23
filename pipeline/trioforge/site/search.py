"""The search of the whole site: the index the page code fetches the first time the search box is used, and the A to Z list of the items that have a page.

``data/search.json`` is made at build time from what the pages are made from, and holds nothing else:

* ``classes``: the sixteen classes, code and name, in the order of the site's classes (the page code reads the trios a query names against them);
* ``trios``: the codes of the trios the build made, in the order of the build (the page code offers a trio that is in this list and no other);
* ``slots``: the distinct slot texts of the items, as the page of an item words them (``Head``, ``Main hand, Off hand``), which each item names by its place in the list;
* ``items``: one entry for each item that has a page (:func:`trioforge.site.build.item_page_keys`) and for no other: ``[name, key, slot]``, with a ``1`` after them for an item that is new (the spoiler filter
  keeps a new item out of the answers while it is on). The items are in the order of their folded names;
* ``zones``: one entry for each zone that an item with a page drops in, in the order of the folded names: ``[zone, creatures]`` with a ``1`` after them (or a ``0``, and then the places in ``creatures`` of
  the creatures that new items alone drop) when the zone, or a creature, is named by new items alone. A zone and a creature are a name (the address of its page is worked out from it by the rule of
  :mod:`trioforge.site.slugs`, which the page code applies as well), or ``[name, address part]`` when the page code's rule would give another address (a name with a letter that case folding changes into
  others). Two spellings that make one address are one zone (or one creature) and are written as the commonest of them.

The creatures are the names the catalog gives for each drop (:func:`trioforge.precompute.shards.read_creature` tells a name from a note of the wiki). A zone is named by the drops only: a zone where an item is
sold or foraged is not in the index, since the page of a zone lists what drops there. A build without the item catalog has no zone and no creature.

The A to Z list (:func:`item_groups`) is the same items, filed by the first letter of the folded name, for the static pages ``/items/`` and ``/items/<letter>/``.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

from trioforge.classes import CLASS_CODES, CLASS_NAMES
from trioforge.site import slugs, view

__all__ = [
    "FORMAT",
    "ItemEntry",
    "LetterGroup",
    "OTHER",
    "SEARCH_NAME",
    "build_index",
    "fold",
    "index_json",
    "item_groups",
    "item_places",
    "letter_label",
    "letter_links",
    "letter_of",
]

#: the file of the index under ``data/``, and the version of its format (the page code refuses another)
SEARCH_NAME = "search.json"
FORMAT = 1
#: the group of the items whose folded name does not begin with a letter of the alphabet
OTHER = "other"

_TRIO = re.compile(r"[a-z]{3}-[a-z]{3}-[a-z]{3}")
#: the marks that are taken out of a name (an apostrophe is no break between words: "Veeshan's" is "veeshans"): the straight and the curved ones, the modifier letter and the accent and backtick that the wiki writes for one
_APOSTROPHES = "'‘’ʼ`´"
_NOT_ALNUM = re.compile(r"[^a-z0-9]+")


def fold(text: str) -> str:
    """The words of a name as the search reads them, in lower case and joined by a space: apostrophes taken out, marks that sit on a letter taken off, and every other run of characters that are not a letter of the
    alphabet or a digit is one space. The page code folds what is typed by the same rule (static/ui/searchcore.js), so that "crown rile" finds "Crown of Rile" and "veeshans" finds "Veeshan's Peak"."""
    for mark in _APOSTROPHES:  # (first: the acute accent is one, and taken apart it would leave a space)
        text = text.replace(mark, "")
    decomposed = unicodedata.normalize("NFKD", text)
    bare = "".join(character for character in decomposed if not unicodedata.combining(character)).lower()
    return _NOT_ALNUM.sub(" ", bare).strip()


def letter_of(name: str) -> str:
    """The letter an item is filed under in the A to Z list: the first letter of its folded name, or :data:`OTHER` when the name begins with a digit or with no letter of the alphabet at all."""
    folded = fold(name)
    return folded[0] if folded[:1].isalpha() else OTHER


def letter_label(letter: str) -> str:
    """How a letter of the list is said: the capital, or ``Other`` for the group of the names that begin with no letter."""
    return "Other" if letter == OTHER else letter.upper()


def slot_text(slots: Sequence[str]) -> str:
    """The slots of an item as its page words them (the fact ``Slot`` or ``Slots``): ``Head``, ``Main hand, Off hand``."""
    return ", ".join(view.SLOT_NAMES.get(slot, slot.title()) for slot in slots)


def item_places(keys: Iterable[str], listed: Mapping[str, Mapping[str, Any]]) -> dict[str, list[tuple[str, list[str]]]]:
    """The zones that drop each item of ``keys``, with the creatures the catalog names for each: ``(zone, creatures)`` in the catalog's own words (:func:`trioforge.precompute.shards.drop_zones`: a drop with no
    zone has ``""``, and the creatures are the catalog's entries, wiki notes among them: :func:`build_index` tells them from names). ``listed`` is the catalog of the results, by item key."""
    from trioforge.precompute import shards  # (here and not at the top: the module pulls in the model, which importing this one for a list of items must not need)

    return {key: shards.drop_zones(listed[key].get("sources", {}).get("drops", ())) for key in keys if key in listed}


def _address_part(name: str) -> str:
    """The address part the page code's rule gives a name: lower case (not case folding), every run of other characters a hyphen. It is the rule of :func:`trioforge.site.slugs.zone_slug` for every name
    whose letters case folding leaves as lower casing does, which is every name but the few that have a letter of another alphabet that folds into several."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def _written(name: str, slug: str) -> Any:
    """A name as the index writes it: the name, or ``[name, address part]`` when the page code's own rule would give another address than the page's."""
    return name if _address_part(name) == slug else [name, slug]


def _commonest(spellings: Counter[str]) -> str:
    """The spelling that most items use, the first in order of the tied."""
    return min(spellings, key=lambda name: (-spellings[name], name))


def _zones(keys: Iterable[str], places: Mapping[str, Sequence[tuple[str, Sequence[str]]]], new: frozenset[str]) -> list[Any]:
    """The zones of the index (see the module's account), from the drops of the items that have a page."""
    from trioforge.precompute import shards  # (see item_places)

    spelling: dict[str, Counter[str]] = {}
    old: dict[str, bool] = {}  # whether an item that is not new drops in the zone
    creatures: dict[str, dict[str, Counter[str]]] = {}
    creature_old: dict[str, dict[str, bool]] = {}
    for key in keys:
        is_new = key in new
        for zone, entries in places.get(key, ()):
            slug = slugs.zone_slug(zone) if zone else ""
            if not slug:
                continue
            spelling.setdefault(slug, Counter())[zone] += 1
            old[slug] = old.get(slug, False) or not is_new
            for entry in entries:
                name, _ = shards.read_creature(entry)
                anchor = slugs.zone_slug(name) if name is not None else ""
                if not anchor or name is None:
                    continue
                creatures.setdefault(slug, {}).setdefault(anchor, Counter())[name] += 1
                creature_old.setdefault(slug, {})[anchor] = creature_old.get(slug, {}).get(anchor, False) or not is_new
    found = []
    for slug, spellings in spelling.items():
        name = _commonest(spellings)
        named = sorted(((_commonest(counter), anchor) for anchor, counter in creatures.get(slug, {}).items()), key=lambda one: (fold(one[0]), one[0]))
        entry: list[Any] = [_written(name, slug), [_written(creature, anchor) for creature, anchor in named]]
        zone_hidden = not old[slug]
        hidden = [at for at, (_, anchor) in enumerate(named) if not creature_old[slug][anchor]]
        if zone_hidden or hidden:
            entry.append(1 if zone_hidden else 0)
            if hidden and not zone_hidden:  # (a zone that is hidden hides its creatures with it)
                entry.append(hidden)
        found.append((fold(name), name, entry))
    return [entry for _, _, entry in sorted(found, key=lambda one: (one[0], one[1]))]


def build_index(
    table: Mapping[str, Any],
    keys: Sequence[str],
    places: Mapping[str, Sequence[tuple[str, Sequence[str]]]],
    new: frozenset[str],
    trios: Sequence[str],
) -> dict[str, Any]:
    """The index (see the module's account) without the credit every data file starts with. ``table`` is the item table of the results, ``keys`` the keys of the items that have a page
    (:func:`trioforge.site.build.item_page_keys`: no other item is in the index, whatever the table holds), ``places`` the drops of those items (:func:`item_places`; none for a build without the catalog), ``new``
    the keys of the new items and ``trios`` the codes of the trios of the build. A trio that is not the code of a trio is a ``ValueError``."""
    for trio in trios:
        if not isinstance(trio, str) or _TRIO.fullmatch(trio) is None:
            raise ValueError(f"{trio!r} is not the code of a trio (three groups of three small letters, such as pal-mnk-ber)")
    wanted = set(keys)
    records = {(record["key"] if record.get("key") is not None else f"w{record['id']}"): record for record in table["items"]}
    rows = sorted(((fold(records[key]["name"]), records[key]["name"], key) for key in wanted), key=lambda one: one)
    texts = sorted({slot_text(records[key]["slots"]) for key in wanted})
    at = {text: place for place, text in enumerate(texts)}
    items = []
    for _, name, key in rows:
        entry: list[Any] = [name, key, at[slot_text(records[key]["slots"])]]
        if key in new:
            entry.append(1)
        items.append(entry)
    return {
        "classes": [[code, CLASS_NAMES[code]] for code in CLASS_CODES],
        "trios": list(trios),
        "slots": texts,
        "items": items,
        "zones": _zones(sorted(wanted), places, new),
    }


def index_json(index: Mapping[str, Any], credit: Any) -> str:
    """The file of the browser: the fields every data file starts with (``v``, and the ``release``, ``license`` and ``attribution`` of ``credit``: :class:`trioforge.site.data.Credit`) and the index; compact, with a
    newline at the end."""
    document = {"v": FORMAT, "release": credit.release, "license": credit.license, "attribution": credit.attribution, **index}
    return json.dumps(document, separators=(",", ":"), ensure_ascii=False) + "\n"


@dataclass(frozen=True)
class ItemEntry:
    """One line of the A to Z list: the item's key and name, its slot as its page words it, and whether it is a new item."""

    key: str
    name: str
    slot: str
    new: bool


@dataclass(frozen=True)
class LetterGroup:
    """The items of one letter of the list, in the order of their folded names."""

    letter: str
    label: str
    entries: tuple[ItemEntry, ...]


def item_groups(table: Mapping[str, Any], keys: Sequence[str], new: frozenset[str]) -> list[LetterGroup]:
    """The items that have a page, filed by the first letter of their folded names (:func:`letter_of`): a group for each letter that has an item, ``a`` to ``z`` and then :data:`OTHER`, each in the order of the
    folded names (and the key, for two of one name)."""
    wanted = set(keys)
    filed: dict[str, list[tuple[str, str, ItemEntry]]] = {}
    for record in table["items"]:
        key = record["key"] if record.get("key") is not None else f"w{record['id']}"
        if key not in wanted:
            continue
        name = record["name"]
        filed.setdefault(letter_of(name), []).append((fold(name), key, ItemEntry(key, name, slot_text(record["slots"]), key in new)))
    order = sorted(letter for letter in filed if letter != OTHER) + ([OTHER] if OTHER in filed else [])
    return [LetterGroup(letter, letter_label(letter), tuple(entry for _, _, entry in sorted(filed[letter], key=lambda one: (one[0], one[1])))) for letter in order]


def letter_links(groups: Sequence[LetterGroup]) -> list[SimpleNamespace]:
    """The links of the row of letters on the pages of the list: each letter with its ``label`` and ``href``, and ``hide``, the keys of its items when every one of them is new (the spoiler filter's own mark, ``data-new-also``,
    takes the letter out of the row while the filter is on, as it takes the items out of the list: a letter that holds new items alone would lead to an empty page), else an empty text."""
    return [
        SimpleNamespace(letter=group.letter, label=group.label, href=f"/items/{group.letter}/", hide=" ".join(entry.key for entry in group.entries) if all(entry.new for entry in group.entries) else "")
        for group in groups
    ]
