"""Zone pages: which items each zone gives, grouped by what gives them (a creature, a vendor, a quest, foraging), made from the sources of the items that have a page.

A zone has a page, ``/zone/<slug>/`` (:func:`trioforge.site.slugs.zone_slug`), when it is a source of at least one item that has an item page: a place where it drops, where it is sold, where it is foraged, or the zone of the
giver of a quest that gives it. Two names of a zone that give one slug are one zone (the name with the most items is the page's, the others are listed on it, and the choice is the same for the same data: :func:`build_zones`);
two creatures of a zone that give one anchor (:func:`trioforge.site.slugs.creature_anchor`) are one creature in the same way. A name that gives an empty slug is a :class:`ZoneError`: the items would be on no page.

The sources come in two forms: the catalog item's (:func:`sources_of`: every zone, creature, vendor, quest and recipe) and, for a build without the item catalog, the summary the item table keeps
(:func:`sources_of_record`: up to three zones of each kind, their creatures as the rule of who drops an item says them, no vendor names). The pages are the same in both; the second has less in them.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from trioforge.classes import CLASS_CODES, CLASS_NAMES
from trioforge.data import evidence
from trioforge.precompute import shards
from trioforge.site import newitems
from trioforge.site.slugs import creature_anchor, zone_slug

__all__ = [
    "DropPlace",
    "Group",
    "Quest",
    "Recipe",
    "Sources",
    "Vendor",
    "Zone",
    "ZoneError",
    "ZoneMarks",
    "ZoneTable",
    "build_zones",
    "class_text",
    "is_raid_zone",
    "sources_of",
    "sources_of_record",
    "zone_marks",
]

#: the anchors of the sections of a zone page that no creature can have (a creature's anchor starts with ``c-``)
UNKNOWN_ANCHOR = "unknown-creature"
VARIOUS_ANCHOR = "various-creatures"
VENDORS_ANCHOR = "vendors"
QUESTS_ANCHOR = "quests"
FORAGED_ANCHOR = "foraged"
UNKNOWN_WORDS = "Unknown creature"
VARIOUS_WORDS = "Various creatures"
#: how many class names a row of a zone page names before it says how many classes there are
CLASSES_NAMED = 4


class ZoneError(ValueError):
    """The sources name a zone, creature or place that no page can be made for (the message says which, in one line)."""


@dataclass(frozen=True)
class DropPlace:
    """A zone an item drops in: the creatures that drop it there (names as the rule of who drops an item reads them) and whether the catalog says that many creatures do (a note such as ``various``)."""

    zone: str
    creatures: tuple[str, ...] = ()
    various: bool = False


@dataclass(frozen=True)
class Vendor:
    """A place that sells an item: the zone (None when the catalog gives none) and the vendor's name (None when it gives none: the summary of the item table names the zone only)."""

    zone: str | None
    npc: str | None = None


@dataclass(frozen=True)
class Quest:
    """A quest that gives an item: its title, the label the catalog's link had (what the Source column says), and, when the quest table knows it, the giver and the giver's zone."""

    title: str
    label: str | None = None
    giver: str | None = None
    zone: str | None = None

    @property
    def shown(self) -> str:
        return self.label or self.title


@dataclass(frozen=True)
class Recipe:
    """A recipe that makes an item: the container (a forge, an oven; None when the catalog names none) and the ingredients, by name."""

    container: str | None
    ingredients: tuple[str, ...] = ()


@dataclass(frozen=True)
class Sources:
    """Every place an item comes from."""

    drops: tuple[DropPlace, ...] = ()
    vendors: tuple[Vendor, ...] = ()
    quests: tuple[Quest, ...] = ()
    recipes: tuple[Recipe, ...] = ()
    foraged: tuple[str, ...] = ()
    #: how many places of each kind the summary of a build without the catalog left out (``more`` of the item table); none for the catalog's own form
    more: Mapping[str, int] = field(default_factory=dict)
    #: whether this is every source of the item (the catalog's form) and not the summary the item table keeps
    full: bool = True

    def zones(self) -> list[str]:
        """The names of the zones that are a source of the item, each once, in the order the sources give them."""
        names: dict[str, None] = {}
        for place in self.drops:
            names.setdefault(place.zone)
        for vendor in self.vendors:
            if vendor.zone:
                names.setdefault(vendor.zone)
        for quest in self.quests:
            if quest.zone:
                names.setdefault(quest.zone)
        for zone in self.foraged:
            names.setdefault(zone)
        return list(names)

    def empty(self) -> bool:
        return not (self.drops or self.vendors or self.quests or self.recipes or self.foraged)


def _creatures(entries: Iterable[str]) -> tuple[tuple[str, ...], bool]:
    """The creature names of a list of entries of the catalog (each name once, a name equal to another but for its case is that one: the first spelling is kept) and whether an entry says that many creatures drop the item."""
    names: list[str] = []
    seen: set[str] = set()
    various = False
    for entry in entries:
        name, says_many = shards.read_creature(entry)
        various = various or says_many
        if name is not None and name.casefold() not in seen:
            seen.add(name.casefold())
            names.append(name)
    return tuple(names), various


def sources_of(item: Mapping[str, Any], quests: evidence.QuestTable | None = None, ambiguous: Collection[str] = ()) -> Sources:
    """The sources of a catalog item (its ``sources``): every zone it drops in with the creatures there (a zone the catalog lists twice is one, its creatures joined), every vendor with its zone, the quests (with the giver and the
    zone of the giver when ``quests``, the quest table, knows the title: also as an alias of it, a recorded redirect page, as :func:`trioforge.site.newitems.quests_of` finds it; ``ambiguous`` is kept for the callers), the recipes with their ingredients and the zones it is foraged in. A drop with no zone has no place on a page and is left out."""
    sources = item.get("sources") or {}
    drops = []
    for zone, entries in shards.drop_zones(sources.get("drops") or ()):
        if zone:
            names, various = _creatures(entries)
            drops.append(DropPlace(zone, names, various))
    vendors = [Vendor(entry.get("zone") or None, entry.get("npc") or None) for entry in sources.get("sold_by") or ()]
    labels: dict[str, str] = {}
    for entry in sources.get("quest_labels") or ():
        labels.setdefault(entry["title"], entry["label"])
    listed = []
    for title in dict.fromkeys(sources.get("quests") or ()):
        quest = quests.by_title.get(evidence.title_key(title)) if quests is not None else None  # (a title the table knows as an alias, a recorded redirect page, is its quest as it is for the ladder)
        listed.append(Quest(title, labels.get(title), quest.giver if quest else None, quest.zone if quest else None))
    recipes = [Recipe(recipe.get("container") or None, tuple(recipe.get("ingredients") or ())) for recipe in sources.get("crafted") or ()]
    foraged = tuple(dict.fromkeys(entry["zone"] for entry in sources.get("foraged") or () if entry.get("zone")))
    return Sources(tuple(drops), tuple(dict.fromkeys(vendors)), tuple(listed), tuple(dict.fromkeys(recipes)), foraged)


def sources_of_record(source: Mapping[str, Any] | None) -> Sources:
    """The sources of an item as the item table of the results keeps them (``source``: up to three zones of each kind, ``mobs`` for the creatures of the drop zones, the names of up to two quests, the number of recipes and
    what did not fit, ``more``): what a build without the item catalog knows. A creature mark that says various (``1``) is a drop with no names that says many."""
    source = source or {}
    drops = []
    marks = source.get("mobs") or []
    for position, zone in enumerate(source.get("drops") or ()):
        mark = marks[position] if position < len(marks) else 0
        names = tuple(mark) if isinstance(mark, list) else ()
        drops.append(DropPlace(zone, names, mark == 1))
    vendors = tuple(Vendor(zone) for zone in source.get("sold") or ())
    quests = tuple(Quest(title) for title in source.get("quests") or ())
    recipes = tuple(Recipe(None) for _ in range(int(source.get("crafted") or 0)))
    return Sources(tuple(drops), vendors, quests, recipes, tuple(source.get("forage") or ()), dict(source.get("more") or {}), full=False)


# ---- the zones -------------------------------------------------------------------------------------------------------------------------------


@dataclass
class Group:
    """What gives items on a zone page: a creature, a vendor or a quest, with the keys of the items it gives (each once, in the order they were found). ``anchor`` is its place on the page."""

    name: str
    anchor: str
    keys: list[str] = field(default_factory=list)
    detail: str | None = None  # a quest's giver


@dataclass
class Zone:
    """One zone's page: its name (and the other names that give the same address), the groups of items by creature, and the items of the groups that have no creature, vendors, quests and foraging."""

    name: str
    slug: str
    also: tuple[str, ...] = ()
    creatures: list[Group] = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)  # items that drop here from no creature the catalog names
    various: list[str] = field(default_factory=list)  # items that drop here from many creatures
    vendors: list[Group] = field(default_factory=list)
    quests: list[Group] = field(default_factory=list)
    foraged: list[str] = field(default_factory=list)

    def keys(self) -> list[str]:
        """Every item of the page, once, in the order of the groups."""
        found: dict[str, None] = {}
        for group in (*self.creatures, *self.vendors, *self.quests):
            found.update(dict.fromkeys(group.keys))
        for keys in (self.unknown, self.various, self.foraged):
            found.update(dict.fromkeys(keys))
        return list(found)


@dataclass(frozen=True)
class ZoneTable:
    """The zones of a build by address, and the address each name of a zone gives."""

    zones: Mapping[str, Zone]
    slug_of: Mapping[str, str]
    anchors: Mapping[str, frozenset[str]] = field(default_factory=dict)  # the anchors of the creatures of each zone, by address

    def link(self, name: str) -> str | None:
        """The address of the page of a zone name, or None when no zone has it."""
        slug = self.slug_of.get(name)
        return None if slug is None else f"/zone/{slug}/"

    def creature_link(self, zone: str, creature: str) -> str | None:
        """The address of a creature's place on the page of a zone (the page of the zone and the anchor of the creature), or None when the zone has no page or the page has no such creature."""
        slug = self.slug_of.get(zone)
        anchor = creature_anchor(creature)
        if slug is None or anchor not in self.anchors.get(slug, ()):
            return None
        return f"/zone/{slug}/#{anchor}"


def _anchor(prefix: str, name: str) -> str:
    return prefix + zone_slug(name)


def _pick(names: Counter[str]) -> str:
    """The name of a page or a group that several spellings give: the spelling of the most items, the first in the order of the letters on a tie."""
    return min(names, key=lambda one: (-names[one], one))


class _Collector:
    """The groups of one zone while its sources are read: spellings are counted, and a group is found by its anchor."""

    def __init__(self, anchor_of) -> None:
        self.anchor_of = anchor_of
        self.spellings: dict[str, Counter[str]] = {}
        self.keys: dict[str, list[str]] = {}
        self.detail: dict[str, str] = {}

    def add(self, name: str, key: str, detail: str | None = None) -> None:
        anchor = self.anchor_of(name)
        self.spellings.setdefault(anchor, Counter())[name] += 1
        found = self.keys.setdefault(anchor, [])
        if key not in found:
            found.append(key)
        if detail:
            self.detail.setdefault(anchor, detail)

    def groups(self) -> list[Group]:
        return [Group(_pick(self.spellings[anchor]), anchor, keys, self.detail.get(anchor)) for anchor, keys in sorted(self.keys.items())]


def build_zones(sources: Mapping[str, Sources]) -> ZoneTable:
    """The zones of the items' sources (``sources``: item key to its :class:`Sources`, for the items that have a page). An item that has several sources is on the page of each (and an item that drops from two creatures of
    one zone is under each); the items of a group are in the order of their keys, the groups in the order of their anchors, so that the same data gives the same pages. Raises :class:`ZoneError` for a zone whose name gives
    an empty address (``???``)."""
    seen: dict[str, Counter[str]] = {}
    for key in sorted(sources):
        for name in sources[key].zones():
            seen.setdefault(zone_slug(name), Counter())[name] += 1
    if "" in seen:
        raise ZoneError(f"the zone name {_pick(seen['']) !r} has no letter or digit, so it has no address for its page")
    slug_of: dict[str, str] = {}
    names: dict[str, str] = {}
    for slug, spellings in seen.items():
        names[slug] = _pick(spellings)
        for spelling in spellings:
            slug_of[spelling] = slug
    creatures: dict[str, _Collector] = {}
    vendors: dict[str, _Collector] = {}
    quests: dict[str, _Collector] = {}
    unknown: dict[str, list[str]] = {}
    various: dict[str, list[str]] = {}
    foraged: dict[str, list[str]] = {}

    def of(table: dict[str, _Collector], slug: str, prefix: str) -> _Collector:
        return table.setdefault(slug, _Collector(lambda name, prefix=prefix: creature_anchor(name) if prefix == "c-" else _anchor(prefix, name)))

    def once(table: dict[str, list[str]], slug: str, key: str) -> None:
        found = table.setdefault(slug, [])
        if key not in found:
            found.append(key)

    for key in sorted(sources):
        item = sources[key]
        for place in item.drops:
            slug = slug_of[place.zone]
            usable = [name for name in place.creatures if zone_slug(name)]
            for name in usable:
                of(creatures, slug, "c-").add(name, key)
            if not usable:
                once(various if place.various else unknown, slug, key)
        for vendor in item.vendors:
            if vendor.zone:
                of(vendors, slug_of[vendor.zone], "v-").add(vendor.npc if vendor.npc and zone_slug(vendor.npc) else "A vendor", key)
        for quest in item.quests:
            if quest.zone:
                of(quests, slug_of[quest.zone], "q-").add(quest.shown, key, quest.giver)
        for zone in item.foraged:
            once(foraged, slug_of[zone], key)
    zones: dict[str, Zone] = {}
    for slug in sorted(names):
        also = tuple(sorted(spelling for spelling in seen[slug] if spelling != names[slug]))
        zones[slug] = Zone(
            names[slug],
            slug,
            also,
            creatures[slug].groups() if slug in creatures else [],
            unknown.get(slug, []),
            various.get(slug, []),
            vendors[slug].groups() if slug in vendors else [],
            quests[slug].groups() if slug in quests else [],
            foraged.get(slug, []),
        )
    return ZoneTable(zones, slug_of, {slug: frozenset(group.anchor for group in zone.creatures) for slug, zone in zones.items()})


# ---- what a zone page says of the zone --------------------------------------------------------------------------------------------------------


def is_raid_zone(name: str, raid: Collection[str]) -> bool:
    """Whether a zone is a raid zone as the rules say it: its name is in the rules' list (``effects.raid_zones``, which lists each spelling a source gives), or it is a plane (a name that starts with Plane of)."""
    return name in raid or name.startswith("Plane of")


@dataclass(frozen=True)
class ZoneMarks:
    """The two marks of a zone: whether it is a raid zone, and the names of the groups of new content (Rulers of Kunark, Nektropos Castle) it is a zone of."""

    raid: bool
    new: tuple[str, ...]


def zone_marks(names: Iterable[str], raid: Collection[str], definition: newitems.Definition, aliases: Mapping[str, tuple[int, ...]]) -> ZoneMarks:
    """The marks of a zone, from every name it is written with: a raid zone when any of them is one (:func:`is_raid_zone`); new through a group of the definition of new content when the client zone ids that
    the alias table gives a name are among the group's, or the name is one of the group's own (the same reading as :func:`trioforge.site.newitems.new_items`)."""
    spellings = list(names)
    found: list[str] = []
    for group in definition.groups:
        for name in spellings:
            normal = evidence.zkey(name)
            if set(aliases.get(normal, ())) & group.zone_ids or normal in group.zone_names:
                found.append(group.name)
                break
    return ZoneMarks(any(is_raid_zone(name, raid) for name in spellings), tuple(found))


def class_text(classes: Sequence[str]) -> str:
    """The classes of an item, short: ``All classes``, up to :data:`CLASSES_NAMED` names, or how many there are."""
    if any(str(code).upper() == "ALL" for code in classes):
        return "All classes"
    ordered = [code for code in CLASS_CODES if code in classes]
    if not ordered:
        return "No class"
    if len(ordered) <= CLASSES_NAMED:
        return ", ".join(CLASS_NAMES[code] for code in ordered)
    return f"{len(ordered)} classes"


# ---- the page of a zone ---------------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class ItemFacts:
    """What a row of a zone page says of an item: its name, the page of the item, the places it is worn in and the classes (:func:`class_text`), and whether the spoiler filter hides it (a new item)."""

    key: str
    name: str
    href: str
    slots: str
    classes: str
    new: bool = False


@dataclass(frozen=True)
class Row:
    """An item on a zone page: its facts, in how many published best kits it is worn (``worn``) and in how many it is a runner-up (``runner``)."""

    facts: ItemFacts
    worn: int
    runner: int

    @property
    def marked(self) -> bool:
        """Whether some kit says anything of the item: only such a row can be marked for a visitor's trio, so only such a row has the place for the mark."""
        return bool(self.worn or self.runner)


@dataclass(frozen=True)
class Block:
    """A creature, vendor or quest of a zone page and the items it gives, the ones in published best kits first. ``hidden`` is the keys of the new items that its heading and its note name or stand for: all of them when every item of
    the block is new (a creature, vendor or quest that only new items have is itself a place of new items), else the new ones whose names the heading or the note says (a quest is often named after its reward); the spoiler filter hides
    the heading and the note until those items are shown. A block that says no name (a creature that is unknown, or many) has none."""

    heading: str
    anchor: str
    rows: tuple[Row, ...]
    note: str | None = None  # a quest's giver
    hidden: tuple[str, ...] = ()


@dataclass(frozen=True)
class Section:
    """A part of a zone page: ``blocks`` (a creature, vendor or quest each) or, with none, a plain list of ``rows``."""

    ident: str
    heading: str
    blocks: tuple[Block, ...] = ()
    rows: tuple[Row, ...] = ()


@dataclass(frozen=True)
class ZonePage:
    """Everything a zone page says, as data the template prints."""

    name: str
    slug: str
    title: str
    description: str
    also: tuple[str, ...]
    raid: bool
    new: tuple[str, ...]
    total: int  # the items that come from the zone
    kit_items: int  # of them, the items that some published best kit wears
    sections: tuple[Section, ...]
    #: the mark of the spoiler filter for a zone that only new items come from (``HIDDEN_PREFIX`` and the zone's address), else empty: the name of such a zone, and what the page says of its items, are hidden until it is shown
    hidden: str = ""


#: what the spoiler filter's mark of a zone that only new items come from starts with (the rest is the zone's address): a mark is a word and not an item's key, so one word stands for the whole zone, and showing it shows the zone's name
HIDDEN_PREFIX = "z-"
TITLE_SUFFIX = " · TrioForge"
DESCRIPTION_MOST = 240


def _count_text(kit: int, total: int) -> str:
    """The line at the top of a zone page: how many of the items that come from the zone are in a published best kit."""
    if total == 0:
        return "No item comes from this zone."
    if kit == 0:
        return f"None of the {total:,} items here is in a published best kit." if total > 1 else "The one item here is in no published best kit."
    if total == 1:
        return "The one item here is in a published best kit."
    return f"{kit:,} of the {total:,} items here {'is' if kit == 1 else 'are'} in a published best kit."


def count_text(page: ZonePage) -> str:
    return _count_text(page.kit_items, page.total)


def _rows(keys: Iterable[str], facts: Mapping[str, ItemFacts], counts: Mapping[str, tuple[int, int]]) -> tuple[Row, ...]:
    rows = [Row(facts[key], *counts.get(key, (0, 0))) for key in dict.fromkeys(keys)]
    return tuple(sorted(rows, key=lambda row: (-row.worn, -row.runner, row.facts.name.casefold(), row.facts.key)))


def _score(rows: Sequence[Row]) -> tuple[int, int, int]:
    """How a group ranks among the groups of its section: its most worn item first, then how many of its items are worn in any kit, then its most common runner-up."""
    return (max((row.worn for row in rows), default=0), sum(1 for row in rows if row.worn), max((row.runner for row in rows), default=0))


def _names_hidden(rows: Sequence[Row], *texts: str | None) -> tuple[str, ...]:
    """The keys of the new items that the words ``texts`` (a heading, a note) stand for: every new item of ``rows`` when all of them are new, else the new ones whose names the words say, in any case."""
    new = [row.facts for row in rows if row.facts.new]
    if len(new) == len(rows):
        return tuple(fact.key for fact in new)
    said = " ".join(text for text in texts if text).casefold()
    return tuple(fact.key for fact in new if fact.name.casefold() in said)


def _blocks(groups: Iterable[Group], facts: Mapping[str, ItemFacts], counts: Mapping[str, tuple[int, int]], note: bool = False) -> tuple[Block, ...]:
    blocks = []
    for group in groups:
        rows = _rows(group.keys, facts, counts)
        said = group.detail if note else None
        blocks.append(Block(group.name, group.anchor, rows, said, _names_hidden(rows, group.name, said)))
    return tuple(sorted(blocks, key=lambda block: (tuple(-n for n in _score(block.rows)), block.heading.casefold(), block.anchor)))


def zone_page(zone: Zone, facts: Mapping[str, ItemFacts], counts: Mapping[str, tuple[int, int]], marks: ZoneMarks) -> ZonePage:
    """The page of one zone. ``facts`` has the facts of every item the zone gives, ``counts`` the number of kits that wear each item and that have it as a runner-up (``(worn, runner)``; an item that no kit
    names has none)."""
    sections: list[Section] = []
    creatures = list(_blocks(zone.creatures, facts, counts))
    for keys, heading, anchor in ((zone.various, VARIOUS_WORDS, VARIOUS_ANCHOR), (zone.unknown, UNKNOWN_WORDS, UNKNOWN_ANCHOR)):
        if keys:
            creatures.append(Block(heading, anchor, _rows(keys, facts, counts)))
    if creatures:
        sections.append(Section("creatures", "Dropped by", tuple(creatures)))
    if zone.vendors:
        sections.append(Section(VENDORS_ANCHOR, "Sold by", _blocks(zone.vendors, facts, counts)))
    if zone.quests:
        sections.append(Section(QUESTS_ANCHOR, "Quests that start here", _blocks(zone.quests, facts, counts, note=True)))
    if zone.foraged:
        sections.append(Section(FORAGED_ANCHOR, "Foraged here", rows=_rows(zone.foraged, facts, counts)))
    keys = zone.keys()
    kit = sum(1 for key in keys if counts.get(key, (0, 0))[0])
    said = _count_text(kit, len(keys))
    description = f"What drops, is sold or is given in {zone.name}, with the items that published best kits wear. {said}"
    if len(description) > DESCRIPTION_MOST:
        description = description[: DESCRIPTION_MOST - 1].rstrip() + "…"
    hidden = HIDDEN_PREFIX + zone.slug if keys and all(facts[key].new for key in keys) else ""
    return ZonePage(zone.name, zone.slug, f"{zone.name}: items and where they come from{TITLE_SUFFIX}", description, zone.also, marks.raid, marks.new, len(keys), kit, tuple(sections), hidden)


# ---- the index of the zones ---------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class ZoneLink:
    """A zone on the index: its page, how many items come from it and how many of them some published best kit wears, and its marks."""

    name: str
    href: str
    total: int
    kit_items: int
    raid: bool
    new: tuple[str, ...]
    hidden: str = ""  # the mark of the spoiler filter of a zone that only new items come from (:attr:`ZonePage.hidden`)


@dataclass(frozen=True)
class ZonesPage:
    """The index of the zones: where the items of the best kits come from first (``top``), then the raid zones and all the others, each in the order of the alphabet."""

    top: tuple[ZoneLink, ...]
    raid: tuple[ZoneLink, ...]
    other: tuple[ZoneLink, ...]
    total: int


TOP_ZONES = 12


def _alphabet(link: ZoneLink) -> tuple[str, str]:
    name = link.name.casefold()
    return (name[4:] if name.startswith("the ") else name, link.href)


def zones_page(pages: Iterable[ZonePage]) -> ZonesPage:
    """The index of the pages of the zones (:func:`zone_page`)."""
    links = [ZoneLink(page.name, f"/zone/{page.slug}/", page.total, page.kit_items, page.raid, page.new, page.hidden) for page in pages]
    ranked = sorted((link for link in links if link.kit_items), key=lambda link: (-link.kit_items, _alphabet(link)))
    return ZonesPage(
        tuple(ranked[:TOP_ZONES]),
        tuple(sorted((link for link in links if link.raid), key=_alphabet)),
        tuple(sorted((link for link in links if not link.raid), key=_alphabet)),
        len(links),
    )
