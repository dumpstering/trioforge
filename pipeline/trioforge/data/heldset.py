"""The items that the held list keeps out of every kit: :func:`held_items`, from the held list of a checkout (``rules/held.json``) and the catalog.

The release check (:func:`trioforge.precompute.release.held_items`, which calls this and says a refusal as its own) and the kit service (which leaves a held item out of what a visitor owns) work out the set
with this one function, so that the two cannot name different items. It lives here, and not in the release module, because the service holds only the modules it imports: the release module imports the site's
build, the privacy scanner and a template engine, which an image of the service must not carry.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from trioforge.data import catalog as catalog_module
from trioforge.data import evidence as evidence_module
from trioforge.data.jsonio import JsonFileError, load_strict

__all__ = ["HeldRefused", "held_items"]


class HeldRefused(Exception):
    """The set of held items cannot be worked out (a file is missing or cannot be read, or the catalog is not what the held list is read with). The message is one line that says what and where."""


def _more(names: Sequence[str], limit: int) -> str:
    shown = ", ".join(names[:limit])
    return shown + (f", and {len(names) - limit} more" if len(names) > limit else "")


def _need(path: Path, what: str, why: str) -> Path:
    if not path.is_file():
        raise HeldRefused(f"the checkout has no {what}, which {why}: a release cannot be held to the held list without it")
    return path


def _text_or_none(value: Any) -> bool:
    return value is None or isinstance(value, str)


def _list_of(value: Any, check: Callable[[Any], bool]) -> bool:
    return value is None or (isinstance(value, list) and all(check(entry) for entry in value))


def _source_shape_problem(item: Any) -> str | None:
    """Why an item of the catalog is not in the form the ladder reads its sources and tags in, or None. The readers of the ladder skip what they do not understand (a list where an object is due, text where
    a list is due), so an item that has such a field would drop out of the held set without a word: the check says what the field is. A field that is absent or null is none of its kind."""
    if not isinstance(item, Mapping) or not isinstance(item.get("key"), str):
        return "is not an object with a key"
    sources = item.get("sources")
    if sources is not None and not isinstance(sources, Mapping):
        return "has sources that are not an object"
    sources = sources or {}
    for field in ("drops", "foraged", "sold_by"):
        if not _list_of(sources.get(field), lambda entry: isinstance(entry, Mapping) and _text_or_none(entry.get("zone"))):
            return f"has {field} that are not a list of objects with a zone that is text"
    if not _list_of(sources.get("quests"), lambda entry: isinstance(entry, str)):
        return "has quests that are not a list of text"
    if not _list_of(sources.get("quest_labels"), lambda entry: isinstance(entry, Mapping) and _text_or_none(entry.get("title")) and _text_or_none(entry.get("label"))):
        return "has quest labels that are not a list of objects with a title and a label that are text"
    if not _list_of(sources.get("crafted"), lambda entry: isinstance(entry, Mapping) and _text_or_none(entry.get("container")) and _list_of(entry.get("ingredients"), lambda name: isinstance(name, str))):
        return "has recipes that are not a list of objects with a container that is text and ingredients that are a list of text"
    if not _list_of(item.get("era_tags"), lambda tag: isinstance(tag, str)):
        return "has era tags that are not a list of text"
    wiki = item.get("wiki")
    if wiki is not None and not (isinstance(wiki, Mapping) and _text_or_none(wiki.get("title"))):
        return "has a wiki record that is not an object with a title that is text"
    if not _text_or_none(item.get("name")):
        return "has a name that is not text"
    return None


def held_items(rules: str | os.PathLike[str], derived: str | os.PathLike[str], document: Mapping[str, Any]) -> dict[str, str]:
    """The items that no kit of a release may hold, from the held list of the checkout (``rules/held.json``) and the catalog the release is built from: ``{item key: why}``.

    An item is held by its zones if at least one of its sources is in a held zone and none of its sources is open (:func:`trioforge.data.evidence.held_by_zones`, the function the ladder
    holds an item by): the ladder's own functions give the status of a source, read with the checkout's client table, aliases, hand lists and quest table and from the sources of the items in
    the catalog, never from the evidence the catalog records, so a catalog made without the list, or before it, is held to it as well. Every held id counts whether the client flags it
    or not (before the patch the held zones are unflagged, and they are not open here either), and a held zone wins over the exists lists. An item is held by its era if it carries a tag of
    the list's ``eras`` and none of its sources is open (:func:`trioforge.data.evidence.held_by_era`). An item is held as well if its own key is on the list.

    It fails closed. A checkout with no ``rules/held.json`` is refused (an empty list is a file with no zone, no era and no item). A list that holds zones or eras is read with ``rules/zone-aliases.json``,
    ``rules/hand-lists.json`` (the era lists, the cultural containers and the exists lists), ``derived/quests.json`` and the client's zone table (``derived/client``), and each of them missing is
    refused; so is a quest table with no quests (the set would shrink and say nothing), a client table that does not parse or has no rows, a held zone that is no row of the client's table, a held item
    key that the catalog does not have (so that a rename on the day of a patch is seen), an item of the catalog whose sources, tags or name are in a form that the ladder does not read, a file that
    cannot be read, and an error while the sources of the catalog are read. Every refusal is a :class:`HeldRefused`."""
    folder = Path(rules)
    path = _need(folder / "held.json", "rules/held.json", "says which zones, eras and items are kept out of every kit")
    items = document.get("items") if isinstance(document, Mapping) else None
    if not isinstance(items, list):
        raise HeldRefused("the catalog has no list of items, so no kit can be held to the held list")
    try:
        held = evidence_module.load_held_lists(path)
        found: dict[str, str] = {}
        if held.zones or held.eras:
            holds = "is read to place the zones and eras of the held list"
            aliases_path = _need(folder / "zone-aliases.json", "rules/zone-aliases.json", holds)
            hand_path = _need(folder / "hand-lists.json", "rules/hand-lists.json", holds)
            quests_path = _need(Path(derived) / "quests.json", "derived/quests.json", holds)
            client = catalog_module.check_client(Path(derived) / "client")  # (a missing or damaged client table is refused here)
            if not client.ids:
                raise HeldRefused("the client's zone table has no rows, so no zone can be held or flagged: a release cannot be held to the held list without it")
            held = evidence_module.load_held_lists(path, zone_ids=client.ids)
            for item in items:  # (the ladder's readers skip what they do not understand: an item in another form is refused before they read it)
                shape = _source_shape_problem(item)
                if shape is not None:
                    named = item.get("key") if isinstance(item, Mapping) and isinstance(item.get("key"), str) else "an item with no key"
                    raise HeldRefused(f"the sources of the catalog cannot be read for the held list: {named} {shape}")
            context = evidence_module.context_for(
                items,
                flagged=client.flagged | held.zone_ids,  # (every held id counts, flagged or not)
                aliases=evidence_module.load_aliases(aliases_path, zone_ids=client.ids),
                hand=evidence_module.load_hand_lists(hand_path),
                quests=evidence_module.QuestTable.from_data(load_strict(quests_path), "quests.json"),
                held=held,
            )
            if not len(context.quests):
                raise HeldRefused("the quest table has no quests, so the places of the quests are not read and the items they hold would drop out of the held set: a release cannot be held to the held list without it")
            for item in items:
                zones, eras = evidence_module.held_by_zones(item, context), evidence_module.held_by_era(item, context)
                why = f"held by its zones ({', '.join(zones)})" if zones else ""
                if eras:
                    why = f"{why} and by its era tag ({', '.join(eras)})" if why else f"held by its era tag ({', '.join(eras)})"
                if why:
                    found[item["key"]] = why
        keys = {item["key"] for item in items}
    except (evidence_module.EvidenceError, catalog_module.BuildError, JsonFileError, OSError) as error:
        raise HeldRefused(f"the held list cannot be read: {' '.join(str(error).split())[:200]}") from None
    except (KeyError, TypeError, AttributeError) as error:
        raise HeldRefused(f"the sources of the catalog cannot be read for the held list ({type(error).__name__}): an item is not in the form of the catalog") from None
    absent = sorted(key for key in held.items if key not in keys)
    if absent:
        raise HeldRefused(f"the held list names {len(absent)} item{'' if len(absent) == 1 else 's'} that the catalog does not have: {_more(absent, 5)}")
    for key in held.items:
        found[key] = f"{found[key]} and on the held list of items" if key in found else "on the held list of items"
    return dict(sorted(found.items()))
