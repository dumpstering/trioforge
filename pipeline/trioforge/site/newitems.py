"""Which items are new, for the spoiler filter, and the one small file that tells the browser.

The definition is ``new_content.json`` (committed beside this module, in the site layer: the build reads that file and no fixture). It holds groups, each a name and any of

* ``zones``: client zone ids (with their names, for a reader: the id decides) and ``zone_names``: wiki zone names that have no client zone id yet, matched after the shared normalization
  (:func:`trioforge.data.evidence.zkey`);
* ``keys``: item keys that count whatever their sources say;
* ``era_tags``: wiki era tags, one of which makes an item count.

An item is new through a group when it has a place in one of the group's zones (or with one of its zone names) and no place in an older zone, when its key is one of the group's, or when it carries one of its era
tags. The places are the ones the evidence ladder reads (``evidence._place_names``): the zones of its drops, of its foraging, of its vendors, and of the giver of each quest that gives it (found as :func:`quests_of`
finds them). An older zone is a zone that the zone table knows and that no group has: an item that can also be had there was had before, and stays shown. A place that says "anywhere" (the ``anywhere`` names of the definition: a page that says an item drops in various zones) is an older zone as well.
A place that the zone table does not know and that is no
group's zone name (text that the wiki's page gave and no zone, or a zone that has no id yet) is neither: it is ignored. An old-world item that only carries the era tag of the expansion and has no place in its zones is
not new. A crafted item has no zone of its own in the catalog (a recipe names its container), so a recipe makes nothing new.

:func:`new_items` is the one function; the site build calls it with the catalog the results were made from, the zone aliases and the quest table, and writes :func:`spoilers_json` of the keys that are in the
item table (the file the browser fetches only when the filter is on: ``data/spoilers.json``).
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from trioforge.data import evidence

__all__ = ["DEFINITION_FILE", "Definition", "Group", "NewItemsError", "Reason", "SPOILERS_NAME", "load_definition", "new_items", "spoilers_json"]

#: the committed definition of what is new
DEFINITION_FILE = Path(__file__).with_name("new_content.json")
#: the file the browser reads under ``data/`` (the sorted keys of the new items of the item table, and the release they were made for)
SPOILERS_NAME = "spoilers.json"
#: an item key as the site reads one (data.KEY_PATTERN, which this module does not import: the site's data layer is not needed to read a definition)
_KEY = re.compile(r"(?:w[1-9][0-9]{0,14}|r[a-z0-9][a-z0-9-]{0,99})(?![\s\S])")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?![\s\S])")
_GROUP_FIELDS = frozenset({"name", "date", "zones", "zone_names", "keys", "era_tags"})


class NewItemsError(ValueError):
    """The definition, or a catalog item, is not in a form that can be read (the message says which, in one line)."""


@dataclass(frozen=True)
class Reason:
    """Why an item is new: the ``group`` it is new through and the ``kind``, ``zone`` (a place in one of its zones or with one of its zone names), ``listed`` (its key is on the group's list) or ``epic``
    (it carries one of the group's era tags). The kinds of a group are in this order."""

    group: str
    kind: str


@dataclass(frozen=True)
class Group:
    """One reason that items are new: ``zone_ids`` and ``zone_names`` (normalized) of its places, ``keys`` and ``era_tags``. ``date`` is the day it came (or None where it has none)."""

    name: str
    date: str | None
    zone_ids: frozenset[int]
    zone_names: frozenset[str]
    keys: frozenset[str]
    era_tags: frozenset[str]


@dataclass(frozen=True)
class Definition:
    groups: tuple[Group, ...]
    #: the normalized names of places that say "anywhere" (a wiki page that says an item drops in various zones): such a place is an older zone, so an item that has one stays shown
    anywhere: frozenset[str] = frozenset()

    def group(self, name: str) -> Group:
        for group in self.groups:
            if group.name == name:
                return group
        raise KeyError(name)


def _text(value: Any) -> bool:
    return isinstance(value, str) and value.strip() != "" and value == value.strip()


def _list(group: str, document: Mapping[str, Any], field: str) -> list[Any]:
    value = document.get(field, [])
    if not isinstance(value, list):
        raise NewItemsError(f"{group}: {field} is a list")
    return value


def _once(group: str, field: str, found: list[Any]) -> None:
    if len(set(found)) != len(found):
        raise NewItemsError(f"{group}: {field} has an entry twice")


def load_definition(path: str | Path = DEFINITION_FILE) -> Definition:
    """The definition of the file ``path`` (the committed one by default), checked: a :class:`NewItemsError` says what is wrong, in one line."""
    try:
        document = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise NewItemsError(f"the definition of the new items cannot be read ({type(error).__name__})") from None
    groups = document.get("groups") if isinstance(document, dict) else None
    if not isinstance(groups, list) or not groups:
        raise NewItemsError("the definition has no groups (a list of at least one)")
    made: list[Group] = []
    names: list[str] = []
    for index, entry in enumerate(groups):
        if not isinstance(entry, dict):
            raise NewItemsError(f"group {index} is not an object")
        name = entry.get("name")
        if not _text(name):
            raise NewItemsError(f"group {index} has no name")
        names.append(name)
        extra = sorted(set(entry) - _GROUP_FIELDS)
        if extra:
            raise NewItemsError(f"{name}: unknown field {extra[0]!r}")
        date = entry.get("date")
        if date is not None and not (isinstance(date, str) and _DATE.match(date)):
            raise NewItemsError(f"{name}: the date is YYYY-MM-DD or null")
        ids: list[int] = []
        for zone in _list(name, entry, "zones"):
            if not (isinstance(zone, dict) and isinstance(zone.get("id"), int) and not isinstance(zone["id"], bool) and zone["id"] > 0 and _text(zone.get("name"))):
                raise NewItemsError(f"{name}: a zone is an object with a whole id and a name")
            ids.append(zone["id"])
        _once(name, "zones", ids)
        zone_names = _list(name, entry, "zone_names")
        if not all(_text(zone) for zone in zone_names):
            raise NewItemsError(f"{name}: a zone name is text")
        normal = [evidence.zkey(zone) for zone in zone_names]
        _once(name, "zone_names", normal)
        keys = _list(name, entry, "keys")
        if not all(isinstance(key, str) and _KEY.match(key) for key in keys):
            raise NewItemsError(f"{name}: a key is an item key")
        _once(name, "keys", keys)
        tags = _list(name, entry, "era_tags")
        if not all(_text(tag) for tag in tags):
            raise NewItemsError(f"{name}: an era tag is text")
        _once(name, "era_tags", tags)
        made.append(Group(name, date, frozenset(ids), frozenset(normal), frozenset(keys), frozenset(tags)))
    if len(set(names)) != len(names):
        raise NewItemsError("a group name is there twice")
    anywhere = document.get("anywhere", [])
    if not isinstance(anywhere, list) or not all(_text(name) for name in anywhere):
        raise NewItemsError("anywhere is a list of place names (text)")
    said = [evidence.zkey(name) for name in anywhere]
    if len(set(said)) != len(said):
        raise NewItemsError("anywhere has a name twice")
    return Definition(tuple(made), frozenset(said))


# ---- the places of an item --------------------------------------------------------------------------------------------------------------------------


def _check_item(item: Any) -> None:
    """A catalog item whose sources or tags are in a form the readers below would skip is refused, with its key: an item that dropped out of the set without a word would be shown to a visitor who asked not to see it."""
    key = item.get("key") if isinstance(item, Mapping) else None
    if not isinstance(key, str):
        raise NewItemsError("a catalog item has no key")
    sources = item.get("sources")
    if sources is not None and not isinstance(sources, Mapping):
        raise NewItemsError(f"{key}: the sources are not an object")
    sources = sources or {}
    for field in ("drops", "foraged", "sold_by"):
        entries = sources.get(field)
        if entries is not None and not (isinstance(entries, list) and all(isinstance(entry, Mapping) and (entry.get("zone") is None or isinstance(entry["zone"], str)) for entry in entries)):
            raise NewItemsError(f"{key}: {field} are not a list of objects with a zone that is text")
    quests = sources.get("quests")
    if quests is not None and not (isinstance(quests, list) and all(isinstance(entry, str) for entry in quests)):
        raise NewItemsError(f"{key}: the quests are not a list of text")
    labels = sources.get("quest_labels")
    if labels is not None and not (isinstance(labels, list) and all(isinstance(entry, Mapping) for entry in labels)):
        raise NewItemsError(f"{key}: the quest labels are not a list of objects")
    tags = item.get("era_tags")
    if tags is not None and not (isinstance(tags, list) and all(isinstance(tag, str) for tag in tags)):
        raise NewItemsError(f"{key}: the era tags are not a list of text")
    if item.get("name") is not None and not isinstance(item["name"], str):
        raise NewItemsError(f"{key}: the name is not text")


def quests_of(item: Mapping[str, Any], quests: evidence.QuestTable, ambiguous: Collection[str], overridden: Collection[str] = ()) -> list[evidence.Quest]:
    """The quests of the table that give an item, as the ladder finds them (``evidence._found_quests``): by the title a quest of the item's links names, by the label of such a link, and by the item's own name as
    a reward unless more than one item has that name (``ambiguous``: :func:`trioforge.data.evidence.ambiguous_names`) or the item has an entry in the list of source overrides (``overridden``, its keys: an
    override gives the sources of the item whole, so a quest of the table that names it as a reward is not one of them)."""
    found: dict[int, evidence.Quest] = {}
    sources = item.get("sources") or {}
    names = [*(sources.get("quests") or ()), *(entry.get("label") for entry in sources.get("quest_labels") or () if isinstance(entry, Mapping))]
    for name in names:
        if not isinstance(name, str):
            continue
        quest = quests.by_title.get(evidence.title_key(name))
        if quest is not None:
            found.setdefault(id(quest), quest)
    name_key = evidence.title_key(item["name"]) if item.get("name") else ""
    if name_key and name_key not in ambiguous and item.get("key") not in overridden:
        for quest in quests.by_reward.get(name_key, ()):
            found.setdefault(id(quest), quest)
    return list(found.values())


def places(item: Mapping[str, Any], quests: evidence.QuestTable, ambiguous: Collection[str], overridden: Collection[str] = ()) -> list[str]:
    """The wiki zone names of every place an item has, each once: its drops, its foraging, its vendors and the zone of the giver of each quest that gives it."""
    sources = item.get("sources") or {}
    names: dict[str, None] = {}
    for field in ("drops", "foraged", "sold_by"):
        for entry in sources.get(field) or ():
            zone = entry.get("zone") if isinstance(entry, Mapping) else None
            if zone:
                names.setdefault(zone)
    for quest in quests_of(item, quests, ambiguous, overridden):
        if quest.zone:
            names.setdefault(quest.zone)
    return list(names)


def new_items(
    items: Iterable[Mapping[str, Any]],
    definition: Definition,
    aliases: Mapping[str, tuple[int, ...]],
    quests: evidence.QuestTable,
    unknown: Counter[str] | None = None,
    overridden: Collection[str] = (),
) -> dict[str, tuple[Reason, ...]]:
    """The items of ``items`` (the catalog's) that are new, by key, each with the reasons it is: for each group in order, ``zone``, then ``listed``, then ``epic``. ``aliases`` is the zone table of the
    rules (:func:`trioforge.data.evidence.load_aliases`: the normalized wiki name to the client ids), ``quests`` the quest table. An item in a form that cannot be read is a :class:`NewItemsError`.

    A ``zone`` reason is given to each group that has a place of the item, and only when every place the zone table knows is in a zone of some group (an item that can also be had in an older zone is not new).
    A place that is in no group and that the zone table does not know is ignored; ``unknown``, a counter given by the caller, takes the normalized name of each such place of an item that this rule makes new
    (once for each item), which is the list of the names that decided an item and are worth a look. ``overridden`` are the keys of the list of source overrides of the hand lists, whose items the quest table gives no quest by reward."""
    items = list(items)
    for item in items:
        _check_item(item)
    ambiguous = evidence.ambiguous_names(items)
    found: dict[str, tuple[Reason, ...]] = {}
    era_keys = {group.name: frozenset(evidence.era_key(tag) for tag in group.era_tags) for group in definition.groups}
    for item in items:
        normal = list(dict.fromkeys(evidence.zkey(name) for name in places(item, quests, ambiguous, overridden)))
        here: set[str] = set()  # the groups that have a place of the item
        older = False  # a place in a zone that the zone table knows and no group has
        strange: list[str] = []  # the places that are no zone of any group and that the zone table does not know
        for name in normal:
            ids = set(aliases.get(name, ()))
            groups = {group.name for group in definition.groups if ids & group.zone_ids or name in group.zone_names}
            here |= groups
            if not groups:
                if ids or name in definition.anywhere:
                    older = True
                else:
                    strange.append(name)
        zoned = bool(here) and not older
        if zoned and unknown is not None:
            unknown.update(strange)
        tags = {evidence.era_key(tag) for tag in item.get("era_tags") or ()}
        reasons: list[Reason] = []
        for group in definition.groups:
            if zoned and group.name in here:
                reasons.append(Reason(group.name, "zone"))
            if item["key"] in group.keys:
                reasons.append(Reason(group.name, "listed"))
            if tags & era_keys[group.name]:
                reasons.append(Reason(group.name, "epic"))
        if reasons:
            found[item["key"]] = tuple(reasons)
    return found


#: the version of the file the browser reads (the first key of every data file of the site)
FORMAT = 1


def spoilers_json(keys: Iterable[str], credit: Any) -> str:
    """The file of the browser: the fields every data file starts with (``v``, and the ``release``, ``license`` and ``attribution`` of ``credit``: :class:`trioforge.site.data.Credit`) and ``keys``, the item keys
    sorted and each once; compact, with a newline at the end. A key the browser's reader would not take is a :class:`NewItemsError`."""
    ordered = sorted(set(keys))
    for key in ordered:
        if not (isinstance(key, str) and _KEY.match(key)):
            raise NewItemsError(f"{key!r} is not an item key")
    document = {"v": FORMAT, "release": credit.release, "license": credit.license, "attribution": credit.attribution, "keys": ordered}
    return json.dumps(document, separators=(",", ":"), ensure_ascii=False) + "\n"
