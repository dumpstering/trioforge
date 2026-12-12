"""The items that a patch lets into the kits and that touch the expansion: which items are offered, touch it, and were not before.

::

    python scripts/entrant_review.py --catalog PATH [--baseline PATH] [--rules DIR] [--derived DIR] [--json]

The held list keeps an item out only while it has no open source (``evidence.held_by_zones`` and ``held_by_era``; the release check asks the same two functions). An item of the expansion that the wiki
pull of the day of a patch gives an old-world source with no era (a vendor, a drop, a quest record) is therefore offered with the numbers of the old game, and nothing fails. This tool is the check that
sees it: it reads the catalog (``--catalog``, the new one) and lists every item that is

* offered (the evidence level of the catalog is ``wiki`` or ``strict``), and
* touches the expansion, by one of
    - a place in a zone of the expansion (a drop, foraging, a vendor, the giver of a quest the ladder finds for the item, or a quest link that names a test: ``evidence._place_names``), every id counted whether
      the client flags it or not;
    - an era tag of the expansion (``Kunark Era``, ``Chardok Era``, ``Chardok Revamp Era``), or ``Epics Era`` or ``EpicQuests Era`` (the class epics);
    - an ingredient of one of its recipes that carries such a tag (the ingredient is found by its name, as the ladder finds an ingredient that is out of era), and
* is not in the baseline (``--baseline``, by key).

The expansion is **the tool's own constants** (``EXPANSION_ZONE_IDS``, ``EXPANSION_ERAS`` and ``EPIC_ERAS``: the 27 client zone ids and the tags of Rulers of Kunark), **not the held list**: the held list holds
the zones and tags only while they are held, and since 2026-12-12 it holds none, so a tool that learned the expansion from it would see nothing. The next expansion has its own constants here, and the baseline of an
expansion is made from its release catalog: ``python scripts/entrant_review.py --catalog <the release catalog> --json > fixtures/held-zones/entrants-<release day>.json`` (it exits 1 when it names items, as it does
whenever there is a new one: that is no failure here), and the file it writes is a baseline as it stands.

For each it prints the key, the name, the evidence level and the item's own levels, what touches the expansion and its open sources (the ``live-source:*`` reasons of the catalog, with the seal that
says where each comes from). It exits 1 if there is such an item and 0 if there is none; 2, with one line on standard error, for an input that is missing or cannot be read (the catalog, the baseline, the
files of ``--rules`` and ``--derived``, the client's zone table) or an item that the ladder could not read. ``--json`` prints the items as a JSON list in the form of the baseline's ``items`` (key, name, wearable, touches,
open sources) in place of the text, and exits as before: with no ``--baseline`` it is the whole set, which is how a baseline is made. A baseline file is either that list or an object that has it as ``items`` (the
file of 2026-11-24 also has a note and counts, and a ``reason`` on the entries added by hand), and the key of each entry is all the tool reads of it.

``--rules`` (default: the checkout's ``rules/``) holds ``held.json``, ``zone-aliases.json`` and ``hand-lists.json``; ``--derived`` (default: ``derived/``) holds ``quests.json`` and ``client/``. The
context is made with ``evidence.context_for``, as the catalog build makes it (the held list is read for it, and for no other purpose). Nothing is written.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "pipeline"))  # (the package is not installed)

from trioforge.data import catalog as catalog_module  # noqa: E402
from trioforge.data import evidence as ev  # noqa: E402
from trioforge.data import heldset  # noqa: E402
from trioforge.data.jsonio import JsonFileError, load_strict  # noqa: E402
from trioforge.model.items import SLOT_GROUPS  # noqa: E402

__all__ = ["EPIC_ERAS", "EXPANSION_ERAS", "EXPANSION_ZONE_IDS", "OFFERED", "Refused", "entrants", "main", "world_of"]

#: the evidence levels at which a catalog offers an item to the kits
OFFERED = ("wiki", "strict")
#: the client zone ids of Rulers of Kunark: the 27 rows of Resources/ZoneNames.txt that the client of 2026-12-01 flags and the client of 2026-11-17 did not (zones 78, 79, 81 to 97 and 102 to 109)
EXPANSION_ZONE_IDS = frozenset({78, 79, *range(81, 98), *range(102, 110)})
#: the era tags of the expansion's own items (its zones and the Chardok revamp), written as the page parser writes them
EXPANSION_ERAS = ("Kunark Era", "Chardok Era", "Chardok Revamp Era")
#: the two tags that the class epics carry: an item that carries one of them and a source that is open is offered
EPIC_ERAS = ("Epics Era", "EpicQuests Era")
#: the slots a kit can fill, and ammunition: an item that lists one of them can be worn (or is carried in a kit's ammunition slot)
WEARABLE_SLOTS = frozenset(name for name, _ in SLOT_GROUPS) | {"AMMO"}
MAX_LINE = 240


class Refused(Exception):
    """An input is missing, cannot be read, or is not in the form the tool reads. The message is one line."""


def _one_line(text: object) -> str:
    return " ".join(str(text).split())[:MAX_LINE]


def _need(path: Path, what: str) -> Path:
    if not path.is_file():
        raise Refused(f"{what} is missing or is not a file: {path.name}")
    return path


def _load(path: Path, what: str) -> Any:
    try:
        return load_strict(_need(path, what))
    except (JsonFileError, OSError) as error:
        raise Refused(f"{what} cannot be read: {_one_line(error)}") from None


class World:
    """What the ladder reads besides the items: the context of the catalog build, with every zone of the expansion counted as flagged. ``zone_ids`` and ``eras`` are the expansion's (the module's constants),
    whatever the held list holds."""

    def __init__(self, context: ev.Context) -> None:
        self.context = context
        self.zone_ids = EXPANSION_ZONE_IDS
        self.eras = frozenset(ev.era_key(tag) for tag in (*EXPANSION_ERAS, *EPIC_ERAS))


def world_of(items: Sequence[Mapping[str, Any]], rules: str | Path, derived: str | Path) -> World:
    """The context for ``items`` from the rules and derived folders (:func:`trioforge.data.evidence.context_for`), as :func:`trioforge.precompute.release.held_items` makes it: the flags of the
    client's zone table with the zone ids of the expansion put among them, the alias table, the hand lists, the quest table and the held list. A file that is missing or damaged is :class:`Refused`."""
    rules, derived = Path(rules), Path(derived)
    held_path = _need(rules / "held.json", "rules/held.json")
    aliases_path = _need(rules / "zone-aliases.json", "rules/zone-aliases.json")
    hand_path = _need(rules / "hand-lists.json", "rules/hand-lists.json")
    quests_path = _need(derived / "quests.json", "derived/quests.json")
    try:
        client = catalog_module.check_client(derived / "client")
        if not client.ids:
            raise Refused("the client's zone table has no rows")
        held = ev.load_held_lists(held_path, zone_ids=client.ids)
        quests = ev.QuestTable.from_data(load_strict(quests_path), "quests.json")
        context = ev.context_for(
            items,
            flagged=client.flagged | EXPANSION_ZONE_IDS,  # (every zone of the expansion counts, flagged or not)
            aliases=ev.load_aliases(aliases_path, zone_ids=client.ids),
            hand=ev.load_hand_lists(hand_path),
            quests=quests,
            held=held,
        )
    except (ev.EvidenceError, catalog_module.BuildError, JsonFileError, OSError) as error:
        raise Refused(f"the rules or the client's files cannot be read: {_one_line(error)}") from None
    if not len(quests):
        raise Refused("the quest table has no quests, so the places of the quests would not be read")
    return World(context)


def _text_list(value: Any) -> list[str]:
    return [entry for entry in value or () if isinstance(entry, str)]


def _carried(item: Mapping[str, Any], eras: frozenset[str]) -> list[str]:
    """The era tags of an item that are among ``eras``, in the spelling of :func:`evidence.normalize_era`, sorted."""
    return sorted({ev.normalize_era(tag) for tag in _text_list(item.get("era_tags")) if ev.era_key(tag) in eras})


def _tags_by_name(items: Iterable[Mapping[str, Any]], eras: frozenset[str]) -> dict[str, set[str]]:
    """The tags of ``eras`` that the pages of each name carry (the name as :func:`evidence.title_key` makes it: the item's name and its page's title): an ingredient is found by its name, and a name
    that more than one page has counts if any of them carries a tag (a name read too widely is read by hand, one read too narrowly would be missed)."""
    found: dict[str, set[str]] = {}
    for item in items:
        tags = _carried(item, eras)
        if not tags:
            continue
        names = {ev.title_key(item["name"])} if item.get("name") else set()
        title = (item.get("wiki") or {}).get("title")
        if title:
            names.add(ev.title_key(title))
        for name in names:
            found.setdefault(name, set()).update(tags)
    return found


def touches(item: Mapping[str, Any], world: World, tags_by_name: Mapping[str, set[str]]) -> list[str]:
    """What of the item touches the expansion, one text each: ``zone: <name>`` for a place that reaches a zone id of the expansion, ``era: <tag>`` and ``ingredient: <name> (<tags>)``. Empty if nothing does."""
    context, found = world.context, []
    for name in ev._place_names(item, context):
        if set(context.aliases.get(ev.zkey(name), ())) & world.zone_ids:
            found.append(f"zone: {name}")
    found += [f"era: {tag}" for tag in _carried(item, world.eras)]
    named: dict[str, str] = {}
    for recipe in (item.get("sources") or {}).get("crafted") or ():
        for ingredient in _text_list(recipe.get("ingredients") if isinstance(recipe, Mapping) else None):
            tags = tags_by_name.get(ev.title_key(ingredient))
            if tags:
                named.setdefault(ingredient, ", ".join(sorted(tags)))
    found += [f"ingredient: {name} ({tags})" for name, tags in sorted(named.items())]
    return found


def open_sources(item: Mapping[str, Any]) -> list[dict[str, str]]:
    """The ``live-source:*`` reasons of the item's evidence, each as ``{"code", "seal", "text"}``, in the order of the catalog."""
    reasons = (item.get("evidence") or {}).get("reasons") or ()
    return [
        {"code": reason["code"], "seal": reason.get("seal", ""), "text": reason.get("text", "")}
        for reason in reasons
        if isinstance(reason, Mapping) and isinstance(reason.get("code"), str) and reason["code"].startswith("live-source:")
    ]


def entrants(items: Sequence[Mapping[str, Any]], world: World) -> list[dict[str, Any]]:
    """Every offered item that touches the expansion, sorted by key: ``{"key", "name", "level", "required_level", "recommended_level", "wearable", "touches", "open_sources"}``.

    An item that is not an object with a key, or has no evidence level, or has sources in a form that the ladder does not read (:func:`trioforge.data.heldset._source_shape_problem`: its readers
    skip what they do not understand, so such an item would drop out of the set without a word) is :class:`Refused`.
    """
    found: list[dict[str, Any]] = []
    tags_by_name = _tags_by_name(items, world.eras)
    for item in items:
        problem = heldset._source_shape_problem(item)
        if problem is not None:
            named = item.get("key") if isinstance(item, Mapping) and isinstance(item.get("key"), str) else "an item with no key"
            raise Refused(f"the sources of the catalog cannot be read: {named} {problem}")
        evidence = item.get("evidence")
        level = evidence.get("level") if isinstance(evidence, Mapping) else None
        if level not in ("strict", "wiki", "disputed", "hidden"):
            raise Refused(f"{item['key']} has no evidence level")
        if level not in OFFERED:
            continue
        try:
            reached = touches(item, world, tags_by_name)
        except (KeyError, TypeError, AttributeError):
            raise Refused(f"{item['key']} is not in the form of the catalog") from None
        if not reached:
            continue
        found.append(
            {
                "key": item["key"],
                "name": item.get("name") or "",
                "level": level,
                "required_level": item.get("required_level"),
                "recommended_level": item.get("recommended_level"),
                "wearable": bool(WEARABLE_SLOTS & set(_text_list(item.get("slots")))),
                "touches": reached,
                "open_sources": open_sources(item),
            }
        )
    return sorted(found, key=lambda entry: entry["key"])


def baseline_form(entry: Mapping[str, Any]) -> dict[str, Any]:
    """The entry as the baseline file holds it: key, name, wearable, touches and the codes of the open sources."""
    return {
        "key": entry["key"],
        "name": entry["name"],
        "wearable": entry["wearable"],
        "touches": list(entry["touches"]),
        "open_sources": [source["code"] for source in entry["open_sources"]],
    }


def read_baseline(path: Path) -> set[str]:
    """The keys of the baseline file: the list that ``--json`` prints (``[{"key": ...}, ...]``), or an object that has it as ``items`` (``{"note": ..., "items": [{"key": ...}, ...]}``)."""
    document = _load(path, "the baseline")
    items = document if isinstance(document, list) else document.get("items") if isinstance(document, dict) else None
    if not isinstance(items, list) or not all(isinstance(entry, dict) and isinstance(entry.get("key"), str) for entry in items):
        raise Refused("the baseline is not a file with a list of items that each have a key")
    keys = [entry["key"] for entry in items]
    if len(set(keys)) != len(keys):
        raise Refused("the baseline lists a key twice")
    return set(keys)


def read_catalog(path: Path) -> list[Any]:
    document = _load(path, "the catalog")
    items = document.get("items") if isinstance(document, dict) else None
    if not isinstance(items, list):
        raise Refused("the catalog has no list of items")
    return items


def _describe(entry: Mapping[str, Any]) -> str:
    levels = ", ".join(
        part
        for part in (
            f"required level {entry['required_level']}" if entry["required_level"] is not None else "",
            f"recommended level {entry['recommended_level']}" if entry["recommended_level"] is not None else "",
        )
        if part
    )
    head = f"{entry['key']}  {entry['name']}  [{entry['level']}{'; ' + levels if levels else ''}]  {'wearable' if entry['wearable'] else 'not a wearable'}"
    lines = [head, f"    touches: {'; '.join(entry['touches'])}"]
    if entry["open_sources"]:
        lines += [f"    open source: {source['code']} ({source['seal']}) {source['text']}".rstrip() for source in entry["open_sources"]]
    else:
        lines.append("    open source: none recorded")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="entrant_review.py", description="List the offered items that touch the expansion and are not in the baseline.")
    parser.add_argument("--catalog", required=True, type=Path, help="the catalog to read (the new one)")
    parser.add_argument("--baseline", type=Path, help="the file of the items that were read by hand (by key); with none, every item found is new")
    parser.add_argument("--rules", type=Path, default=REPO / "rules", help="the folder with held.json, zone-aliases.json and hand-lists.json")
    parser.add_argument("--derived", type=Path, default=REPO / "derived", help="the folder with quests.json and client/")
    parser.add_argument("--json", action="store_true", help="print the new items in the form of the baseline's items, not as text")
    arguments = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # (an item name that the console cannot write must not stop the answer)
        except (AttributeError, ValueError, OSError):
            pass
    try:
        items = read_catalog(arguments.catalog)
        known = read_baseline(arguments.baseline) if arguments.baseline is not None else set()
        found = entrants(items, world_of(items, arguments.rules, arguments.derived))
    except Refused as error:
        print(f"entrant_review: {_one_line(error)}", file=sys.stderr)
        return 2
    except Exception as error:  # noqa: BLE001  (a failure that nothing above names must not end as a crash, whose exit status is 1: that is the answer "there are entrants")
        print(f"entrant_review: failed before it could answer ({type(error).__name__}): {_one_line(error)}", file=sys.stderr)
        return 2
    new = [entry for entry in found if entry["key"] not in known]
    if arguments.json:
        lines = [json.dumps([baseline_form(entry) for entry in new], ensure_ascii=False, indent=1)]
    else:
        lines = [_describe(entry) for entry in new]
        if new:
            lines.append(f"{len(new)} offered item(s) touch the expansion and are not in the baseline ({len(found)} touch it in all): read each by hand, then hold it by key or add it to the baseline.")
        else:
            lines.append(f"no item that touches the expansion is new: {len(found)} are offered and all of them are in the baseline.")
    try:
        sys.stdout.write("\n".join(lines) + "\n")
        sys.stdout.flush()
    except OSError:  # (a closed pipe, `| head`: Windows says EINVAL for it; the answer is the exit status, which does not depend on who reads the text)
        pass
    return 1 if new else 0


if __name__ == "__main__":
    sys.exit(main())
