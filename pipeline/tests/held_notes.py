"""What a note of ``rules/held.json`` says of its item, read from the note and held to what the ladder gives (this module holds no tests; ``test_held_data.py`` asks it).

A note is prose, so the test reads it by sentence and holds each claim it recognizes to the ladder, run in memory over the real catalog with the keys of the list off (the zones and the eras stay on). It is a
tripwire and no grammar: a sentence it does not recognize is not read, but a note that has none it can hold to the ladder is a problem of its own. A claim about **the default kits** is held to the default pool
that production solves with (:func:`held_helpers.default_pool`: ``grid.select_items`` and ``grid.pool_dicts``), and a claim about a level to the level the ladder gives; the two differ for an item with a deity
lock or a note against best-in-slot, which the pool never takes.

* a zone that the note calls "a held zone" is a held place of the item, and every held place of the item is named, as is every drop, foraging or vendor zone (the places are what
  ``evidence._place_names`` reads, quest givers and quest links included); a zone called "a zone that is open" is one the ladder reads as live;
* "No zone holds it" is true of an item with no held place;
* "Only <tags> keep it out of the default kits" means: with exactly those tags read as in era, the pool takes the item, and it does not today. **Each tag named must be needed**: with the others read as in era and
  that one not, the pool must still leave the item out. What the tags are comes from the words of the claim: the era tags it names, "the item's own era tag", "the era tag of the quest", "an ingredient of the
  new expansion" (the expansion's tag). "The era tag of the quest or of the item" says that either alone is enough, and "of the quest and of the item" that both are needed;
* "Only <tags> keeps it at a hidden level" (or "at the disputed level") is the same claim about the evidence level: the level today is the one named, and with exactly those tags read as in era it is
  wiki or strict;
* "The deity lock keeps it out of the default kits all the same" is true of an item with a deity that the default pool leaves out with every era tag read as in era, and "A note against best-in-slot
  (not-for-bis) keeps it out of every kit and runner-up all the same" of one that the ladder marks not-for-bis and that the production selection never takes;
* "the era hold holds it" is true of an item that :func:`evidence.held_by_era` names today; "it carries <tag>" of an item with that tag; "Today it is out of the default kits for its era tag <tag>"
  of an item that has the tag, with the tag out of era and the pool leaving it out; "has no known source today" of an item with that reason today; "whatever era tags are read as in era" of one that
  no era tag lets in;
* a sentence that says "with the era tags <tags> read as in era" and then that the item "stays out" (of the default kits: the pool leaves it out), "would enter the default kits" or "would let it into the
  default kits" (the pool takes it), "would raise it to the level wiki" (the level is wiki or strict) or "becomes an open source" (the ladder gives it a ``live-source:`` reason) is true of the item with
  those tags read as in era. The first two of those lifts must say "without its key": every item of the list is on it by its key, and the world of the test is the one without it;
* the quests it names (a reward of such a quest, "the quest names it, with its giver in a zone", "whose giver stands in a zone", "the record ... has its giver in a zone") are the item's, and the zone of the giver is the quest table's;
* the zone claims ("the zone holds the item", "no longer holds it", "while no source is open", "while the recipe or the record is open", "the client does not flag <zone>"), the quest records in
  parentheses and the ingredients that a note names with their keys are each held to the files. An "only the item's own era tag" claim needs a tag of the item that is out of era today, and an "only the
  era tag of the quest" claim a quest that has one.

A note in which no claim of the second kind or the third is recognized is a problem of its own: a note that says nothing the ladder can hold it to is not allowed.
"""

from __future__ import annotations

import re

import frozen
from held_helpers import (
    CHARDOK_ERAS,
    EPIC_ERAS,
    EXPANSION_ERAS,
    PATCHED_TABLE,
    _catalog_at_the_base,
    context_of,
    default_pool,
    flagged_of,
    hand_with,
    place_zones,
)

from trioforge.data import evidence as ev
from trioforge.precompute import grid

_NAME = r"(?:[A-Z][A-Za-z']*)(?: (?:of|the|[A-Z][A-Za-z']*))*"
_TAG = re.compile(r"\b[A-Z][A-Za-z]* (?:Revamp )?Era\b")
_HELD_ZONE = re.compile(rf"({_NAME}), a held zone")
_OPEN_ZONE = re.compile(rf"({_NAME}), a zone that is open")
_ONLY = re.compile(r"\b[Oo]nly (?P<spec>(?:(?!\bonly\b).)+?) keeps? it (?:out of the default kits|at (?P<level>a hidden|the disputed) level)")
_AS_IN_ERA = re.compile(r"\b[Ww](?:ith|hen) the era tags? (?P<tags>[^.]*?) read as in era")
_RECORD = re.compile(r"\((?P<title>[^,()]+), (?P<zone>[^,()]+?)(?P<noera>, with no era)?\)")
_INGREDIENT = re.compile(rf"(?P<name>{_NAME}) \((?P<key>w[0-9]+)\)")
_QUEST = r"[A-Z][A-Za-z]*(?: [A-Z][A-Za-z]*)* Quest"  # the title of a quest page: capitalized words and Quest
_REWARD_OF = re.compile(rf"\bReward of the (?P<title>{_QUEST})")
_NAMES_IT = re.compile(rf"the (?P<title>{_QUEST}) names it, with its giver in (?P<zone>{_NAME})")
_GIVER_STANDS = re.compile(rf"whose giver stands in (?P<zone>{_NAME})")
_RECORD_GIVER = re.compile(rf"the record (?P<title>{_NAME}) has its giver in (?P<zone>{_NAME})")
_UNFLAGGED = re.compile(rf"the client does not flag (?P<zone>that zone|{_NAME})")
_NOT_A_ZONE = re.compile(rf"zone, (?P<zone>{_NAME}), is not a zone of the client")
_POOL_LIFTS = ("would enter the default kits", "would let it into the default kits")  # (with the era tags read as in era, and without the key, the pool takes the item)
_LEVEL_LIFTS = ("would raise it to the level wiki",)
_SOURCE_LIFTS = ("becomes an open source",)
_LIFTS = _POOL_LIFTS + _LEVEL_LIFTS + _SOURCE_LIFTS
_OWN_TAG_TODAY = re.compile(rf"out of the default kits for its era tag (?P<tag>{_TAG.pattern})")
_CARRIES = re.compile(rf"\bit carries (?P<tag>{_TAG.pattern})")
#: every tag that a note may read as in era: the expansion's, the two of the class epics and the two of the Chardok revamp
EVERY_TAG = [*EXPANSION_ERAS, *EPIC_ERAS, *CHARDOK_ERAS]


def named_tags(text: str) -> list[str]:
    """The era tags that ``text`` names, in the order it names them, each once."""
    return list(dict.fromkeys(_TAG.findall(text)))


def sentences(note: str) -> list[str]:
    return re.split(r"(?<=\.)\s+", note.strip())


class Worlds:
    """The held items classified as the ladder does with their keys off, in the committed client's world and the patched one, under the era tags that a claim reads as in era.

    ``zones_only`` is the held list with its zones and its eras and no key: the keys are what the notes explain, so they are left out of every answer."""

    def __init__(self, catalog, ladder, held):
        self.catalog, self.ladder, self.held = catalog, ladder, held
        self.items = {item["key"]: item for item in catalog}
        self.zones_only = ev.HeldLists(zones=held.zones, eras=held.eras)
        self.flagged = {"today": flagged_of(frozen.ROOT / "derived" / "client" / "zones.json"), "patched": flagged_of(PATCHED_TABLE)}
        self._contexts: dict = {}
        self._results: dict = {}
        self.places = context_of(catalog, ladder, flagged=frozenset(), hand=hand_with(ladder), held=ev.HeldLists())

    def context(self, table: str, tags=()):
        key = (table, frozenset(ev.era_key(tag) for tag in tags))
        if key not in self._contexts:
            self._contexts[key] = context_of(self.catalog, self.ladder, flagged=self.flagged[table], hand=hand_with(self.ladder, era_in=list(tags)), held=self.zones_only)
        return self._contexts[key]

    def results(self, table: str, tags=()):
        key = (table, frozenset(ev.era_key(tag) for tag in tags))
        if key not in self._results:
            context = self.context(table, tags)
            self._results[key] = {key_: ev.classify(self.items[key_], context) for key_ in self.held.items}
        return self._results[key]

    def level(self, key: str, table: str, tags=()) -> str:
        return self.results(table, tags)[key]["level"]

    def level_open(self, key: str, table: str, tags=()) -> bool:
        """Whether the ladder gives the item the level ``strict`` or ``wiki`` (the two levels that the pools take) in that world, with ``tags`` read as in era and no key held. A claim of a note about a level is held
        to this; a claim about the default kits is held to :meth:`in_pool`, since a deity lock or a note against best-in-slot (``not-for-bis``) keeps an item out of the pool whatever its level is."""
        return self.level(key, table, tags) in ("strict", "wiki")

    def in_pool(self, key: str, table: str, tags=()) -> bool:
        """Whether the item is in the default kits' pool in that world (:func:`held_helpers.default_pool`: the production selection and pool, with no class filter), with ``tags`` read as in era and no key held."""
        return key in default_pool([self.items[each] for each in self.held.items], self.results(table, tags))

    def opens(self, key: str, by_level: bool, table: str, tags=()) -> bool:
        """What a claim of a note that "keeps it out" is about: the level (``by_level``, for "at a hidden level" and "at the disputed level") or the default kits' pool."""
        return self.level_open(key, table, tags) if by_level else self.in_pool(key, table, tags)

    def selected(self, key: str, table: str, tags=()) -> bool:
        """Whether the production selection (:func:`trioforge.precompute.grid.select_items`, which every kit and runner-up is made from) takes the item in that world, with no class filter."""
        item = {**self.items[key], "evidence": self.results(table, tags)[key], "classes": ["ALL"]}
        return bool(grid.select_items([item], ("PAL", "MNK", "BER")).items)

    def zones_hold(self, key: str, table: str, tags=()) -> tuple[str, ...]:
        return ev.held_by_zones(self.items[key], self.context(table, tags))

    def reasons(self, key: str, table: str, tags=()) -> set[str]:
        return {reason["code"] for reason in self.results(table, tags)[key]["reasons"]}

    def held_places(self, key: str) -> list[str]:
        return [name for name in place_zones(self.items[key], self.places) if set(self.places.aliases.get(ev.zkey(name), ())) & self.held.zone_ids]

    def ids_of(self, name: str) -> set[int]:
        return set(self.places.aliases.get(ev.zkey(name), ()))


def _own_tags(item) -> list[str]:
    return [tag for tag in item.get("era_tags") or () if isinstance(tag, str)]


def _quest_eras(worlds: Worlds, item) -> list[str]:
    return [quest.era for quest in ev._found_quests(item, worlds.places) if quest.era]


def _only_groups(worlds: Worlds, item, spec: str, note: str) -> list[list[str]]:
    """The era tags that an "only ... keeps it out" claim says are the whole of what keeps the item out, from the words of the claim: one group, whose tags are all needed (each must be, with the others),
    or, when the claim says "of the quest or of the item", two groups of which each alone is enough."""
    if "of the quest or of the item" in spec:
        return [list(dict.fromkeys(_quest_eras(worlds, item))), list(dict.fromkeys(_own_tags(item)))]
    tags = named_tags(spec)
    if "item's own" in spec or "of the item" in spec:
        tags += _own_tags(item)
    if "of the quest" in spec:
        tags += _quest_eras(worlds, item)
    if "ingredient" in spec and "new expansion" in note:
        tags += EXPANSION_ERAS
    if re.search(r"\b(?:that|the) era tags?\b", spec) and not tags:
        tags += named_tags(note)
    return [list(dict.fromkeys(tags))]


def _recipe_ingredients(item) -> list[str]:
    return [name for recipe in (item.get("sources") or {}).get("crafted") or () for name in recipe.get("ingredients") or ()]


def note_problems(worlds: Worlds, key: str, note: str) -> list[str]:
    """Every way in which the note is not true of the item (an empty list when it is)."""
    item, problems = worlds.items[key], []
    held_places = worlds.held_places(key)
    # -- the places
    for name in held_places:
        if name not in note:
            problems.append(f"the item has a place in the held zone {name}, which the note does not name")
    sources = item.get("sources") or {}
    for kind in ("drops", "foraged", "sold_by"):
        for entry in sources.get(kind) or ():
            zone = entry.get("zone") if isinstance(entry, dict) else None
            if zone and zone not in note and ev._zone_status(zone, worlds.context("patched"))[0] in ("live", "exists", "unreleased"):
                problems.append(f"the item has a place ({kind}) in {zone}, which the note does not name")
    outcomes = 0
    for sentence in sentences(note):
        tags_in_era = named_tags(_AS_IN_ERA.search(sentence).group("tags")) if _AS_IN_ERA.search(sentence) else []
        for match in _HELD_ZONE.finditer(sentence):
            if match.group(1) not in held_places:
                problems.append(f"the note calls {match.group(1)!r} a held zone, and it is no held place of the item (its held places: {held_places})")
        for match in _OPEN_ZONE.finditer(sentence):
            zone = match.group(1)
            if zone not in place_zones(item, worlds.places) or ev._zone_status(zone, worlds.context("patched"))[0] not in ("live", "exists"):
                problems.append(f"the note calls {zone!r} a zone that is open, and it is not an open place of the item")
        if "No zone holds it" in sentence:
            outcomes += 1
            if held_places:
                problems.append(f"the note says no zone holds the item, and it has places in held zones: {held_places}")
        for match in _UNFLAGGED.finditer(sentence):
            names = held_places if match.group("zone") == "that zone" else [match.group("zone")]
            if not names or any(worlds.ids_of(name) & worlds.flagged["today"] for name in names) or any(name not in held_places for name in names):
                problems.append(f"the note says the client does not flag {names}, and it is not a held place that the client leaves out")
        if "the zone holds the item" in sentence and not worlds.zones_hold(key, "patched", tags_in_era):
            problems.append(f"the note says the zone holds the item (tags read as in era: {tags_in_era}), and no zone does")
        if "the zone no longer holds it" in sentence and worlds.zones_hold(key, "patched", tags_in_era):
            problems.append(f"the note says the zone no longer holds the item (tags read as in era: {tags_in_era}), and it still does")
        if "zone holds it while no source is open" in sentence and not worlds.zones_hold(key, "patched"):
            problems.append("the note says the zone holds the item while no source is open, and no zone does")
        if "does not hold it while the recipe is open" in sentence and (worlds.zones_hold(key, "patched") or "live-source:craft" not in worlds.reasons(key, "patched")):
            problems.append("the note says the zone does not hold the item while its recipe is open, and the recipe is no open source or a zone holds it")
        if "does not hold the item while that record is open" in sentence and (worlds.zones_hold(key, "patched") or "live-source:quest" not in worlds.reasons(key, "patched")):
            problems.append("the note says the zone does not hold the item while a quest record is open, and the record is no open source or a zone holds it")
        # -- what keeps the item out
        for match in _ONLY.finditer(sentence):
            outcomes += 1
            spec, groups, level_named = match.group("spec"), _only_groups(worlds, item, match.group("spec"), note), match.group("level")
            out_of_era = worlds.context("patched").hand.out_of_era
            if ("item's own" in spec or "of the item" in spec) and not any(ev.era_key(tag) in out_of_era for tag in _own_tags(item)):
                problems.append(f"the note says the item's own era tag keeps it out, and none of its tags ({_own_tags(item)}) is out of era")
            if "of the quest" in spec and not any(ev.era_key(era) in out_of_era for era in _quest_eras(worlds, item)):
                problems.append(f"the note says the era tag of the quest keeps the item out, and none of its quests ({_quest_eras(worlds, item)}) has an era that is out of era")
            what_it_is = "at the level" if level_named else "out of the default kits"
            for tags in groups:
                if not tags:
                    problems.append(f"the note says only {spec!r} keeps the item {what_it_is}, and names no era tag the test can read")
                elif not worlds.opens(key, bool(level_named), "patched", tags):
                    problems.append(f"the note says only {spec!r} keeps the item {what_it_is}, and with {tags} read as in era it is still out ({sorted(worlds.reasons(key, 'patched', tags))}; in the pool: {worlds.in_pool(key, 'patched', tags)})")
                else:  # (each tag must be needed: with the others read as in era and this one not, the item must still be out)
                    problems += [
                        f"the note says only {spec!r} keeps the item {what_it_is}, and {tag} is not needed: with {[other for other in tags if other != tag]} read as in era it is in"
                        for tag in tags
                        if worlds.opens(key, bool(level_named), "patched", [other for other in tags if other != tag])
                    ]
            if level_named and worlds.level(key, "today") != level_named.split()[-1]:
                problems.append(f"the note says only {spec!r} keeps the item at the {level_named.split()[-1]} level, and it is at the level {worlds.level(key, 'today')} today")
            if worlds.opens(key, bool(level_named), "today"):
                problems.append("the note says era tags keep the item out, and it is in today" + (" (at the level wiki or strict)" if level_named else " (in the default kits' pool)"))
        # -- what else keeps it out, and what the era hold holds
        if "The deity lock keeps it out of the default kits" in sentence:
            outcomes += 1
            if not item.get("deity") or worlds.in_pool(key, "patched", EVERY_TAG):
                problems.append(f"the note says the deity lock keeps the item out of the default kits, and its deity is {item.get('deity')} or the pool takes it with every era tag read as in era")
        if "(not-for-bis) keeps it out of every kit and runner-up" in sentence:
            outcomes += 1
            if "not-for-bis" not in worlds.reasons(key, "today") or worlds.selected(key, "patched", EVERY_TAG):
                problems.append("the note says a note against best-in-slot keeps the item out of every kit and runner-up, and the ladder gives no not-for-bis or the selection takes it")
        if "the era hold holds it" in sentence.lower() and not ev.held_by_era(item, worlds.context("today")):
            problems.append("the note says the era hold holds the item, and it does not")
        if "has no open source" in sentence and any(code.startswith("live-source:") for code in worlds.reasons(key, "today")):
            problems.append("the note says the item has no open source, and the ladder gives it one today")
        for match in _OWN_TAG_TODAY.finditer(sentence):
            outcomes += 1
            tag = match.group("tag")
            if tag not in _own_tags(item) or ev.era_key(tag) not in worlds.context("today").hand.out_of_era or worlds.in_pool(key, "today"):
                problems.append(f"the note says the item is out of the default kits today for its era tag {tag}, and its tags are {_own_tags(item)} (not all out of era today) or the pool takes it")
        for match in _CARRIES.finditer(sentence):
            if match.group("tag") not in _own_tags(item):
                problems.append(f"the note says the item carries {match.group('tag')}, and its tags are {_own_tags(item)}")
        if "has no known source today" in sentence:
            outcomes += 1
            if "no-known-source" not in worlds.reasons(key, "today"):
                problems.append("the note says the item has no known source today, and the ladder gives it another reason")
        if "whatever era tags are read as in era" in sentence and (worlds.level_open(key, "patched", EVERY_TAG) or "no-known-source" not in worlds.reasons(key, "patched", EVERY_TAG)):
            problems.append("the note says the item has no known source whatever era tags are read as in era, and with every tag read as in era the ladder lets it in or gives it a source")
        if tags_in_era:
            what = sentence[_AS_IN_ERA.search(sentence).end() :]
            if "stays out" in what or "still keeps it out" in what:
                outcomes += 1
                for table in ("today", "patched"):
                    if worlds.in_pool(key, table, tags_in_era):
                        problems.append(f"the note says the item stays out of the default kits with {tags_in_era} read as in era, and in the {table} client's world the pool takes it")
            elif any(phrase in what for phrase in _LIFTS):
                outcomes += 1
                if any(phrase in what for phrase in _POOL_LIFTS + _LEVEL_LIFTS) and "without its key" not in what:
                    problems.append("the note says what the item would do with the era tags read as in era, and not that it is without its key: every item of the list is on it by its key")
                if any(phrase in what for phrase in _POOL_LIFTS):
                    if not worlds.in_pool(key, "patched", tags_in_era):
                        problems.append(f"the note says the item would enter the default kits with {tags_in_era} read as in era, and the pool leaves it out ({sorted(worlds.reasons(key, 'patched', tags_in_era))})")
                    if worlds.in_pool(key, "today"):
                        problems.append("the note says era tags keep the item out of the default kits, and the pool takes it today")
                if any(phrase in what for phrase in _LEVEL_LIFTS):
                    if not worlds.level_open(key, "patched", tags_in_era):
                        problems.append(f"the note says the item would rise to the level wiki with {tags_in_era} read as in era, and it stays at {worlds.level(key, 'patched', tags_in_era)} ({sorted(worlds.reasons(key, 'patched', tags_in_era))})")
                    if worlds.level_open(key, "today"):
                        problems.append("the note says era tags keep the item below the level wiki, and it is there today")
                if any(phrase in what for phrase in _SOURCE_LIFTS) and not any(code.startswith("live-source:") for code in worlds.reasons(key, "patched", tags_in_era)):
                    problems.append(f"the note says the item gets an open source with {tags_in_era} read as in era, and the ladder gives it none ({sorted(worlds.reasons(key, 'patched', tags_in_era))})")
            else:
                problems.append(f"the note reads {tags_in_era} as in era and says something about the item that the test does not recognize: {what.strip()[:80]!r}")
        # -- the records, the quest table and the zone of a quest giver
        for match in _RECORD.finditer(sentence):
            quest = worlds.ladder["quests"].by_title.get(ev.title_key(match.group("title")))
            if quest is None or ev.zkey(quest.zone or "") != ev.zkey(match.group("zone")) or (match.group("noera") and quest.era is not None):
                problems.append(f"the note names the quest record {match.group('title')!r} in {match.group('zone')!r}{match.group('noera') or ''}, and the quest table says otherwise")
        found_quests = ev._found_quests(item, worlds.places)
        for match in _REWARD_OF.finditer(sentence):
            if ev.title_key(match.group("title")) not in {ev.title_key(name) for name in [*(quest.title for quest in found_quests), *(item.get("sources") or {}).get("quests", ())]}:
                problems.append(f"the note says the item is a reward of {match.group('title')!r}, and the item has no such quest")
        for pattern in (_NAMES_IT, _RECORD_GIVER):
            for match in pattern.finditer(sentence):
                quest = worlds.ladder["quests"].by_title.get(ev.title_key(match.group("title")))
                if quest is None or ev.zkey(quest.zone or "") != ev.zkey(match.group("zone")):
                    problems.append(f"the note says the giver of {match.group('title')!r} is in {match.group('zone')!r}, and the quest table says {quest.zone if quest else None!r}")
        for match in _GIVER_STANDS.finditer(sentence):
            if ev.zkey(match.group("zone")) not in {ev.zkey(quest.zone or "") for quest in found_quests}:
                problems.append(f"the note says the giver stands in {match.group('zone')!r}, and no quest of the item has its giver there")
        if "the quest table has no row for it" in sentence and ev._found_quests(item, worlds.places):
            problems.append("the note says the quest table has no row for the item, and it has")
        for match in _NOT_A_ZONE.finditer(sentence):
            if ev._zone_status(match.group("zone"), worlds.context("patched"))[0] != "unmapped":
                problems.append(f"the note says {match.group('zone')!r} is not a zone of the client, and the alias table places it")
        for match in _INGREDIENT.finditer(sentence):
            other = worlds.items.get(match.group("key"))
            wanted = named_tags(sentence)
            if other is None or other["name"] != match.group("name"):
                problems.append(f"the note names {match.group('name')!r} as {match.group('key')}, and the catalog says otherwise")
            elif ev.title_key(other["name"]) not in {ev.title_key(name) for name in _recipe_ingredients(item)}:
                problems.append(f"{other['name']} is no ingredient of the item's recipes")
            elif ev.title_key(other["name"]) not in worlds.context("patched").out_of_era_names:
                problems.append(f"{other['name']} is not out of era today, so it keeps nothing out")
            elif not wanted or not all(ev.era_key(tag) in {ev.era_key(own) for own in _own_tags(other)} for tag in wanted):
                problems.append(f"the note names the era tags {wanted} for {other['name']}, which carries {_own_tags(other)}")
    # -- an ingredient "of the new expansion" carries the expansion's tag
    if "ingredient of the new expansion" in note:
        context = worlds.context("patched")
        blockers = [name for name in _recipe_ingredients(item) if ev.title_key(name) in context.out_of_era_names]
        carried = {ev.era_key(tag) for name in blockers for other in worlds.catalog if ev.title_key(other["name"]) == ev.title_key(name) for tag in _own_tags(other)}
        if not blockers or not carried & {ev.era_key(tag) for tag in EXPANSION_ERAS}:
            problems.append(f"the note speaks of an ingredient of the new expansion, and the out-of-era ingredients of the recipes ({blockers}) carry {sorted(carried)}")
    if not outcomes:
        problems.append("the note says nothing about what keeps the item out that the test can hold it to")
    return problems


# ---- the notes of the live list: the keys that stay held -------------------------------------------------------------------------------------------------------------------
#
# The live list holds no zone and no era tag, so a note of it cannot say what a held zone or a tag does: it says why its item is held by its key. The world of the claims is the live one (the items of the committed
# catalog, the live client table, alias table, hand lists and quest table, and the ladder run over them in memory), asked with the key on the list and with it off:
#
# * "Reward of the <X> Quest" and "whose giver stands in <zone>" are held to the item's quests and the quest table, as in the notes above, and "which also gives <A> and <B>" to the rewards of that quest in
#   the table: each is an item of the catalog, offered by the ladder in the live world, whose wiki page is a newer revision than the held item's page, or, when the note says that the numbers of the held page are
#   those of an earlier revision (a later edit of the page, such as the wiki's rewriting of every item's flags on 2026-12-18, left them as they were), than that revision, which must be the revision the catalog of
#   the base (``catalog-items-2026-12-09.json``) recorded for the item;
# * "Without its key it would be in the default kits with the numbers of its page" is true of an item that the production pool takes in the live world with its key off and leaves out with its key on, where
#   the ladder gives it ``held-until-real`` and no other reason that keeps it out;
# * "its wiki page is at revision <n>" is the revision of the item in the catalog, and "EQ Legends Tools does not list it" is true of an item that has no ``origin`` (the items of that site have one);
# * a note that says no number is confirmed since the expansion must give both reasons, the revision and the site.
#
# A note in which no claim of the second kind is recognized is a problem of its own.

_LIVE_REVISION = re.compile(r"\bits wiki page is at revision (?P<revision>[0-9]+)\b")
_NUMBERS_REVISION = re.compile(r"\bits numbers are those of revision (?P<revision>[0-9]+)\b")
_ALSO_GIVES = re.compile(rf"\bwhich also gives (?P<names>{_NAME}(?: and {_NAME})*)")
_WITHOUT_ITS_KEY = "Without its key it would be in the default kits with the numbers of its page"
_NOT_ON_THE_SITE = "EQ Legends Tools does not list it"
_NOT_CONFIRMED = "no number for it is confirmed since the expansion"


class LiveWorld:
    """The world of the live files: the items of the committed catalog (``catalog``), and what the ladder reads besides them (``ladder``: the live alias table, hand lists and quest table; ``flagged``: the zones the live
    client table flags), with the live held list (``held``). The evidence of an item is what the ladder gives it in that world (:meth:`evidence`, with the keys of the list on or off), never the evidence that the
    committed catalog records: the catalog is made again on the day of a release, and these notes are about the rules."""

    def __init__(self, catalog, ladder, flagged, held):
        self.catalog, self.ladder, self.flagged, self.held = catalog, ladder, flagged, held
        self.items = {item["key"]: item for item in catalog}
        self._contexts: dict = {}
        self._evidence: dict = {}

    def context(self, without_keys: bool):
        if without_keys not in self._contexts:
            held = ev.HeldLists(zones=self.held.zones, eras=self.held.eras) if without_keys else self.held
            self._contexts[without_keys] = context_of(self.catalog, self.ladder, flagged=self.flagged, hand=ev.HandLists.from_data(self.ladder["hand"], "the live hand lists"), held=held)
        return self._contexts[without_keys]

    def evidence(self, key: str, without_keys: bool):
        if (key, without_keys) not in self._evidence:
            self._evidence[(key, without_keys)] = ev.classify(self.items[key], self.context(without_keys))
        return self._evidence[(key, without_keys)]

    def results(self, without_keys: bool):
        return {key: self.evidence(key, without_keys) for key in self.held.items}

    def in_pool(self, key: str, without_keys: bool) -> bool:
        """Whether the production pool of the default kits takes the item in the live world, with its key on the list or off it (:func:`held_helpers.default_pool`)."""
        return key in default_pool([self.items[key]], {key: self.evidence(key, without_keys)})


def kept_note_problems(world: LiveWorld, key: str, note: str) -> list[str]:
    """Every way in which the note of a key of the live list is not true of its item (an empty list when it is)."""
    item, problems, outcomes = world.items[key], [], 0
    numbers_at = (item.get("wiki") or {}).get("revid", 0)  # (the revision whose numbers the item has: its page's own, unless the note says a later edit left the numbers as they were)
    for match in _NUMBERS_REVISION.finditer(note):
        numbers_at = int(match.group("revision"))
        recorded = next((entry for entry in _catalog_at_the_base() if entry["key"] == key), None)
        if recorded is None or (recorded.get("wiki") or {}).get("revid") != numbers_at:
            problems.append(f"the note says the numbers are those of revision {numbers_at}, and the catalog of the base has {None if recorded is None else (recorded.get('wiki') or {}).get('revid')} for the item")
    quests = world.ladder["quests"]
    own = {ev.title_key(name) for name in (item.get("sources") or {}).get("quests", ())}
    revision, listed = False, False
    for sentence in sentences(note):
        for match in _REWARD_OF.finditer(sentence):
            if ev.title_key(match.group("title")) not in own:
                problems.append(f"the note says the item is a reward of {match.group('title')!r}, and the item has no such quest")
            if (given := _ALSO_GIVES.search(sentence)) is not None:
                table_quest = quests.by_title.get(ev.title_key(match.group("title")))
                rewards = {ev.title_key(name) for name in table_quest.rewards} if table_quest is not None else set()
                for name in re.split(r" and ", given.group("names")):
                    other = next((candidate for candidate in world.catalog if ev.title_key(candidate["name"]) == ev.title_key(name)), None)
                    if ev.title_key(name) not in rewards:
                        problems.append(f"the note says the quest also gives {name!r}, and the quest table does not list it as a reward")
                    elif other is None or world.evidence(other["key"], False)["level"] not in ("strict", "wiki") or (other.get("wiki") or {}).get("revid", 0) <= numbers_at:
                        problems.append(f"the note calls {name!r} a reworked blade, and it is no offered item of the catalog with a newer page than the item's")
        for match in _GIVER_STANDS.finditer(sentence):
            if ev.zkey(match.group("zone")) not in {ev.zkey(quests.by_title[title].zone or "") for title in own if title in quests.by_title}:
                problems.append(f"the note says the giver stands in {match.group('zone')!r}, and no quest of the item has its giver there")
        if _WITHOUT_ITS_KEY in sentence:
            outcomes += 1
            if not world.in_pool(key, True):
                problems.append(f"the note says the item would be in the default kits without its key, and the pool leaves it out ({sorted(reason['code'] for reason in world.results(True)[key]['reasons'])})")
            held_reasons = [reason["code"] for reason in world.results(False)[key]["reasons"]]
            if world.in_pool(key, False) or held_reasons != ["held-until-real"]:
                problems.append(f"the note says the key keeps the item out, and with the key it is in the pool or has other reasons than held-until-real ({held_reasons})")
        for match in _LIVE_REVISION.finditer(sentence):
            revision = True
            if int(match.group("revision")) != (item.get("wiki") or {}).get("revid"):
                problems.append(f"the note says the wiki page is at revision {match.group('revision')}, and the catalog has {(item.get('wiki') or {}).get('revid')}")
        if _NOT_ON_THE_SITE in sentence:
            listed = True
            if item.get("origin") is not None:
                problems.append(f"the note says EQ Legends Tools does not list the item, and the catalog says it comes from {item['origin']}")
        if _NOT_CONFIRMED in sentence and not (_LIVE_REVISION.search(sentence) and _NOT_ON_THE_SITE in sentence):
            problems.append("the note says no number is confirmed since the expansion, and does not give both reasons (the revision of the page, and that EQ Legends Tools does not list the item)")
    if not outcomes:
        problems.append("the note says nothing about what keeps the item out that the test can hold it to")
    if not (revision and listed):
        problems.append("the note names no revision of the page and no word on EQ Legends Tools, which are the facts that say the numbers are not confirmed")
    return problems
