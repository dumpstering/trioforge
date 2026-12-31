"""What the published best kits say of each item: the reverse index of the results, made once for a build of the site.

A **kit** here is one trio's best kit in one build (``role``) at one tier, for the race the trio's page opens on (``defaults.race``), with the trio's own buffs and its best weapon setup for that
race, build and tier: the kit the page shows when a visitor changes the build and the tier and leaves the race alone. Only the tiers that every trio of the build has are counted
(:func:`standard_tiers`: +0, +4, +10 and +11 in a release; a trio that has every tier, such as PAL/MNK/BER, is counted at those four too, so that every trio weighs the same). The kits come from the shard of
the trio's default evidence level with own buffs, which is also the one its runner-up files are made from, so a kit and the runner-ups of its places are one answer.

For each item the index has the kits that **wear** it, and the kits that have it as a **runner-up** (second to fourth choice of a place: the swaps of the runner-up file) without wearing it, each with
how far behind the pick it is, in tenths of a percent of the kit's value (``gap``: minus the change in kit value of the swap, over the value of the kit). An item that needs a deity can beat the pick (``data.Swap``):
its gap is negative, the size of how far ahead it is, and a page says "ahead" and what it needs, never "behind". The index is made from what the build has already read,
in a pass over the kits (no file is read again), and from the same function come the sentence at the top of an item page, the table under it, the file of each item (``data/item/<key>.json``) and the
file of each trio (``data/<trio>/marks.json``), so that no page and no file can say another number than the rest.
"""

from __future__ import annotations

import json
import math
import statistics
from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from trioforge.classes import CLASS_CODES, CLASS_NAMES
from trioforge.site import data

__all__ = [
    "CLOSE_FRACTION",
    "CLOSE_TENTHS",
    "COVER",
    "GAP_MOST",
    "ITEM_USE_NAME",
    "MARKS_NAME",
    "VERSION",
    "Kit",
    "KitIndex",
    "Use",
    "build_index",
    "gap_tenths",
    "gap_text",
    "item_use_json",
    "standard_tiers",
    "trio_kits",
    "trio_marks_json",
    "verdict",
]

#: the format of the two files the page code reads (the first key of each)
VERSION = 1
#: the folder of the files of the items (``data/item/<key>.json``) and the name of the file of a trio (``data/<trio>/marks.json``)
ITEM_USE_NAME = "item/{key}.json"
MARKS_NAME = "marks.json"
#: a runner-up is a close second when it is within this many tenths of a percent of the kit's value (1%), and a gap is never said above 100%; "within" is the unrounded share of the kit's value (``CLOSE_FRACTION``), and
#: the tenths are what the pages say
CLOSE_TENTHS = 10
CLOSE_FRACTION = CLOSE_TENTHS / 1000
GAP_MOST = 1000
#: the share of the kits that the builds, and the classes, a sentence names must cover for it to say "mostly" (and the builds and classes it names are at most three of each)
COVER = 0.75
NAMED_MOST = 3


@dataclass(frozen=True)
class Kit:
    """One published best kit: the trio, the build and the tier, the keys of the items it wears (each once) and, for each item that is a runner-up in one of its places and is not worn in it, the
    smallest gap (:func:`gap_tenths`, signed) over the places where it is."""

    slug: str
    classes: tuple[str, ...]
    role: str
    tier: int
    worn: frozenset[str]
    behind: Mapping[str, int] = field(default_factory=dict)
    #: the items of ``behind`` that are a close second here: the unrounded gap (not the tenths of ``behind``) is within :data:`CLOSE_FRACTION` of the kit's value and not ahead of it
    close: frozenset[str] = frozenset()


@dataclass
class Use:
    """What the kits say of one item: for each cell (a build and a tier, ``(role, tier)``) the slugs of the trios whose kit wears it, and the slugs with the gap where it is a runner-up. Lists are sorted."""

    worn: dict[tuple[str, int], list[str]] = field(default_factory=dict)
    runner: dict[tuple[str, int], list[tuple[str, int]]] = field(default_factory=dict)
    close: int = 0  # the kits where it is a close second (:attr:`Kit.close`)

    def worn_count(self, tier: int | None = None) -> int:
        return sum(len(slugs) for (_, at), slugs in self.worn.items() if tier is None or at == tier)

    def runner_count(self, tier: int | None = None) -> int:
        return sum(len(rows) for (_, at), rows in self.runner.items() if tier is None or at == tier)

    def gaps(self) -> list[int]:
        return [gap for rows in self.runner.values() for _, gap in rows]


@dataclass(frozen=True)
class KitIndex:
    """The kits of a build of the site, indexed by item: ``roles`` and ``tiers`` are the dimensions of a cell (builds in the site's order, tiers ascending), ``classes`` the classes of each trio, ``totals`` the
    number of kits in each cell, ``use`` the :class:`Use` of every item that any kit wears or has as a runner-up."""

    roles: tuple[str, ...]
    tiers: tuple[int, ...]
    classes: Mapping[str, tuple[str, ...]]
    totals: Mapping[tuple[str, int], int]
    use: Mapping[str, Use]
    marks: Mapping[str, Mapping[str, tuple[list[int], list[tuple[int, int]]]]] = field(default_factory=dict)

    @property
    def kit_count(self) -> int:
        return sum(self.totals.values())

    def of(self, key: str) -> Use:
        return self.use.get(key) or Use()

    def cell(self, role: str, tier: int) -> int:
        """The number of a cell in the files: the place of its build in ``roles`` times the number of tiers, plus the place of its tier."""
        return self.roles.index(role) * len(self.tiers) + self.tiers.index(tier)


# ---- the kits -------------------------------------------------------------------------------------------------------------------------------


def standard_tiers(trios: Iterable[data.TrioResults]) -> tuple[int, ...]:
    """The tiers that every trio of the build has: the tiers a kit is counted at. A trio with more tiers than the others (a few trios have every tier) is counted at these, and the scope of a preview of one trio is its own."""
    found: set[int] | None = None
    for trio in trios:
        tiers = set(trio.tiers)
        found = tiers if found is None else found & tiers
    return tuple(sorted(found or ()))


def _share(delta: float, value: float) -> float:
    """How far behind the pick a swap is, as a share of the kit's value, exactly: positive for a swap that is behind, negative for one that is ahead (an item that needs a deity can beat the pick), 0 for a tie (or a
    float's noise); infinite for a swap behind a kit that is worth nothing, which says nothing of a gap."""
    if delta > data.BEAT_TOLERANCE:
        return -math.inf if value <= 0 else -delta / value
    if delta >= 0:
        return 0.0
    return math.inf if value <= 0 else -delta / value


def _tenths(share: float) -> int:
    if share < 0:  # ahead: at least a tenth, so that it is never taken for a tie
        return -GAP_MOST if share == -math.inf else -min(GAP_MOST, max(1, int(-share * 1000 + 0.5)))
    return GAP_MOST if share == math.inf else min(GAP_MOST, int(share * 1000 + 0.5))


def gap_tenths(delta: float, value: float) -> int:
    """How far behind the pick a swap is, in tenths of a percent of the kit's value, rounded to the nearest (halves up) and at most :data:`GAP_MOST`; 0 for a tie, and negative for a swap that beats the pick
    (an item that needs a deity can: the size of how far ahead it is, at least a tenth)."""
    return _tenths(_share(delta, value))


def trio_kits(trio: data.TrioResults, tiers: Collection[int]) -> list[Kit]:
    """The published best kits of a trio, one for each build it is offered and each of ``tiers``: the kit of the race its page opens on, the build's best weapon setup for that race and tier. A view that the
    results lack (the runner-up file of the build or its scenario) is a ``ValueError`` that names it: a kit that cannot be found is no reason to count fewer of them without a word."""
    defaults = trio.defaults
    shard = trio.shards[(defaults.evidence, "own")]
    kits = []
    for role in shard.roles:
        for tier in sorted(tiers):
            if tier not in shard.tiers:
                raise ValueError(f"{trio.meta.slug}: has no kit at +{tier}, a tier that every trio of the build has")
            view = trio.runnerups.view(defaults.race, role, tier)
            if view is None:
                raise ValueError(f"{trio.meta.slug}: the runner-up file of the {role} build has no view of {defaults.race} at +{tier}")
            scenario = shard.scenario(defaults.race, role, tier, view.setup)
            if scenario is None:
                raise ValueError(f"{trio.meta.slug}: has no kit of {defaults.race} in the {role} build at +{tier} with the {view.setup} setup, which its runner-ups are made for")
            worn = frozenset(item.key for item in scenario.kit if item is not None)
            shares: dict[str, float] = {}
            for swaps in view.slots:
                for swap in swaps:
                    if swap.item.key not in worn:
                        shares[swap.item.key] = min(_share(swap.delta, scenario.value), shares.get(swap.item.key, math.inf))
            behind = {key: _tenths(share) for key, share in shares.items()}
            close = frozenset(key for key, share in shares.items() if 0 <= share <= CLOSE_FRACTION)
            kits.append(Kit(trio.meta.slug, trio.meta.trio, role, tier, worn, behind, close))
    return kits


def build_index(trios: Sequence[data.TrioResults], tiers: Collection[int] | None = None) -> KitIndex:
    """The reverse index of the kits of ``trios`` (at ``tiers``: the tiers every trio has unless they are given)."""
    tiers = tuple(sorted(tiers)) if tiers is not None else standard_tiers(trios)
    kits: list[Kit] = []
    for trio in sorted(trios, key=lambda one: one.meta.slug):
        kits.extend(trio_kits(trio, tiers))
    roles = tuple(role for role in data.ROLES if any(kit.role == role for kit in kits))
    totals: Counter[tuple[str, int]] = Counter((kit.role, kit.tier) for kit in kits)
    use: dict[str, Use] = {}
    for kit in kits:
        cell = (kit.role, kit.tier)
        for key in sorted(kit.worn):
            use.setdefault(key, Use()).worn.setdefault(cell, []).append(kit.slug)
        for key, gap in sorted(kit.behind.items()):
            use.setdefault(key, Use()).runner.setdefault(cell, []).append((kit.slug, gap))
            if key in kit.close:
                use[key].close += 1
    classes = {trio.meta.slug: tuple(trio.meta.trio) for trio in trios}
    index = KitIndex(roles, tiers, classes, dict(totals), use)
    return KitIndex(roles, tiers, classes, dict(totals), use, _marks(index, kits))


def _marks(index: KitIndex, kits: Iterable[Kit]) -> dict[str, dict[str, tuple[list[int], list[tuple[int, int]]]]]:
    """For each trio, each item it wears or has as a runner-up: its cells that wear it and its cells, with the gap, that have it as a runner-up (the file of the trio, ``marks.json``)."""
    found: dict[str, dict[str, tuple[list[int], list[tuple[int, int]]]]] = {}
    for kit in kits:
        cell = index.cell(kit.role, kit.tier)
        here = found.setdefault(kit.slug, {})
        for key in kit.worn:
            here.setdefault(key, ([], []))[0].append(cell)
        for key, gap in kit.behind.items():
            here.setdefault(key, ([], []))[1].append((cell, gap))
    for here in found.values():
        for worn, runner in here.values():
            worn.sort()
            runner.sort()
    return found


# ---- the words -------------------------------------------------------------------------------------------------------------------------------


def tier_label(tier: int) -> str:
    return f"+{tier}"


def gap_text(tenths: int) -> str:
    """The size of a gap as a page says it: ``0.8%``, ``12%`` (a whole number from ten on), ``under 0.1%`` for less than a tenth (for a gap that is behind: the sign of one that is ahead is said by the words around it)."""
    if tenths < 1:
        return "under 0.1%"
    return f"{tenths / 10:.1f}%" if tenths < 100 else f"{round(tenths / 10)}%"


def _kits(count: int) -> str:
    return f"{count:,} kit{'' if count == 1 else 's'}"


def _every(count: int, tier: int, index: KitIndex) -> bool:
    """Whether ``count`` kits are all the kits there are at a tier (and more than one: a single kit is not all of them)."""
    total = sum(index.totals.get((role, tier), 0) for role in index.roles)
    return count == total > 1


def _kits_at(count: int, tier: int, index: KitIndex, first: bool) -> str:
    """``all 2 kits at +11``, ``1 kit at +10``, and ``3 at +4`` for the later ones of a list (their noun was said by the first)."""
    if _every(count, tier, index):
        return f"all {count:,} kits at {tier_label(tier)}"
    return f"{_kits(count)} at {tier_label(tier)}" if first else f"{count:,} at {tier_label(tier)}"


def _join(names: Sequence[str], last: str = "and") -> str:
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + f" {last} " + names[-1]


def _article(name: str) -> str:
    return "an" if name[:1].lower() in "aeiou" else "a"


def _roles_covering(counts: Mapping[str, int], order: Sequence[str]) -> tuple[list[str], bool] | None:
    """The builds, the most common first, that carry :data:`COVER` of the kits (at most :data:`NAMED_MOST`), and whether they carry all of them; None when three do not carry enough."""
    total = sum(counts.values())
    named: list[str] = []
    seen = 0
    for role in sorted(counts, key=lambda one: (-counts[one], order.index(one))):
        named.append(role)
        seen += counts[role]
        if seen >= COVER * total or len(named) == NAMED_MOST:
            break
    if seen < COVER * total:
        return None
    return named, seen == total


def _classes_covering(groups: Sequence[Sequence[str]]) -> tuple[list[str], bool] | None:
    """The classes, chosen one at a time by how many of the trios' groups of classes (each a list of codes) they add, that together are in :data:`COVER` of the groups (at most :data:`NAMED_MOST`), and whether they are in
    all of them; None when three are not enough. A tie goes to the class that comes first in the site's order."""
    left = [set(group) for group in groups]
    total = len(left)
    named: list[str] = []
    covered = 0
    while left and len(named) < NAMED_MOST and covered < COVER * total:
        counts = Counter(code for group in left for code in group)
        best = min(counts, key=lambda code: (-counts[code], CLASS_CODES.index(code)))
        named.append(best)
        covered += sum(1 for group in left if best in group)
        left = [group for group in left if best not in group]
    if covered < COVER * total:
        return None
    return named, covered == total


def _who(count: int, by_role: Mapping[str, int], slugs: Sequence[str], index: KitIndex, role_labels: Mapping[str, str]) -> str:
    """The words in the brackets of a sentence about the kits that wear an item: the builds and the classes of those kits (or, for a single kit, its trio), with ``mostly`` when what is named carries 75% of
    the kits and not all (a part that is not named is not looked at). Empty when neither can be named."""
    if count == 1:
        trio = " / ".join(CLASS_NAMES[code] for code in index.classes[slugs[0]])
        label = role_labels.get(next(iter(by_role)), next(iter(by_role)))
        return f"{_article(label)} {label} build of the {trio} trio"
    built = _roles_covering(by_role, index.roles)
    classed = _classes_covering([index.classes[slug] for slug in slugs])
    words = ""
    if built is not None:
        words = _join([role_labels.get(role, role) for role in built[0]]) + " builds"
    if classed is not None:
        names = [CLASS_NAMES[code] for code in classed[0]]
        tail = f"trios with {_article(names[0])} " + _join(names, "or")
        words = f"{words} of {tail}" if words else tail
    every = all(part[1] for part in (built, classed) if part is not None)  # (a part that cannot be named says nothing, so it cannot make the words less than all)
    return words if (not words or every) else "mostly " + words


def _typical(gaps: Sequence[int]) -> str:
    return gap_text(int(statistics.median_low(gaps)))


def _ahead(ahead: Sequence[int], other: bool) -> str:
    """The sentence about the kits where an item that needs a deity beats the pick (``ahead``: their negative gaps): it says what the item needs and by how much it is ahead at most, and never that it is behind. ``other`` says that
    the sentence before it was about other kits that have the item as a runner-up."""
    size = gap_text(-min(ahead))
    if other:
        return f"In {len(ahead):,} other kit{'' if len(ahead) == 1 else 's'} it needs a deity, and with that deity it is ahead of the best choice (by up to {size})."
    return f"It needs a deity, and with that deity it is ahead of the best choice in {_kits(len(ahead))} (by up to {size})."


def verdict(use: Use, index: KitIndex, role_labels: Mapping[str, str]) -> str:
    """The sentence at the top of an item page, in plain words, from what the kits say of the item.

    Worn: ``Best in slot for 212 kits at +11 (mostly Tank and Melee damage builds of trios with a Warrior, Paladin or Shadow Knight).`` The tier is the top tier if some kit wears the item there, else the highest where
    one does; the builds and the classes are those of the kits at that tier (``mostly`` when the ones named carry 75% of them and not all; none is named when three do not carry 75%); the tiers below are said after.
    Not worn: ``Never the best choice, but a close second in 37 kits (within 1% of the best).`` for the runner-ups within 1% (the unrounded share of the kit's value: ``Use.close``), else the runner-ups and how far they are,
    else ``No published kit wears this, and it is not a close second anywhere.`` An item that is also a runner-up in other kits says so, with the usual gap. An item that needs a deity can beat the pick: the kits where it does
    are not behind and not a close second, and a sentence of their own says what it needs and how far ahead it is at most."""
    worn_by_tier = {tier: use.worn_count(tier) for tier in index.tiers}
    gaps = [gap for gap in use.gaps() if gap >= 0]  # (behind the pick)
    ahead = [gap for gap in use.gaps() if gap < 0]
    close = use.close
    if use.worn_count():
        headline = max((tier for tier in index.tiers if worn_by_tier[tier]), default=index.tiers[-1])
        by_role = {role: len(use.worn[(role, headline)]) for role in index.roles if use.worn.get((role, headline))}
        slugs = [slug for role in index.roles for slug in use.worn.get((role, headline), ())]
        who = _who(worn_by_tier[headline], by_role, slugs, index, role_labels)
        everywhere = _every(worn_by_tier[headline], headline, index)
        parts = [("Best in slot in " if everywhere else "Best in slot for ") + _kits_at(worn_by_tier[headline], headline, index, True) + (f" ({who})." if who else ".")]
        lower = [(tier, worn_by_tier[tier]) for tier in reversed(index.tiers) if tier != headline and worn_by_tier[tier]]
        if lower:
            parts.append("It is also best in slot for " + _join([_kits_at(n, t, index, i == 0) for i, (t, n) in enumerate(lower)]) + ".")
        if gaps:
            parts.append(f"It is a runner-up in {_kits(len(gaps))} that do not wear it, typically {_typical(gaps)} behind the best choice.")
        if ahead:
            parts.append(_ahead(ahead, bool(gaps)))
        return " ".join(parts)
    if close:
        parts = [f"Never the best choice, but a close second in {_kits(close)} (within {CLOSE_TENTHS // 10}% of the best)."]
        if len(gaps) > close:
            parts.append(f"It is a runner-up in {_kits(len(gaps))} in all, typically {_typical(gaps)} behind the best choice.")
        if ahead:
            parts.append(_ahead(ahead, True))
        return " ".join(parts)
    if gaps:
        text = f"No published kit wears this. It is a runner-up in {_kits(len(gaps))}, but never within {CLOSE_TENTHS // 10}% of the best choice (typically {_typical(gaps)} behind)."
        return f"{text} {_ahead(ahead, True)}" if ahead else text
    if ahead:
        return f"No published kit wears this. {_ahead(ahead, False)}"
    return "No published kit wears this, and it is not a close second anywhere."


# ---- the files -------------------------------------------------------------------------------------------------------------------------------


def _compact(document: Mapping[str, Any]) -> str:
    return json.dumps(document, separators=(",", ":"), ensure_ascii=False, allow_nan=False) + "\n"


def item_use_json(key: str, use: Use, index: KitIndex, credit: data.Credit) -> str:
    """The file of an item (``data/item/<key>.json``), which its page fetches when the detail is opened: the dimensions of a cell (``roles``, ``tiers``) and, for each trio that wears it or has it as a runner-up, ``[slug, [cells that wear it], [[cell, gap], ...]]``, the trios in the order of their slugs. A cell is the place of its build in ``roles`` times the number of tiers plus the place of its tier."""
    per_trio: dict[str, tuple[list[int], list[list[int]]]] = {}
    for (role, tier), slugs in sorted(use.worn.items()):
        for slug in slugs:
            per_trio.setdefault(slug, ([], []))[0].append(index.cell(role, tier))
    for (role, tier), rows in sorted(use.runner.items()):
        for slug, gap in rows:
            per_trio.setdefault(slug, ([], []))[1].append([index.cell(role, tier), gap])
    rows = [[slug, sorted(worn), sorted(runner)] for slug, (worn, runner) in sorted(per_trio.items())]
    return _compact(
        {
            "v": VERSION,
            "release": credit.release,
            "license": credit.license,
            "attribution": credit.attribution,
            "key": key,
            "roles": list(index.roles),
            "tiers": list(index.tiers),
            "trios": rows,
        }
    )


def trio_marks_json(slug: str, index: KitIndex, credit: data.Credit) -> str:
    """The file of a trio (``data/<trio>/marks.json``), which a zone page fetches when the visitor says this is their trio: the dimensions of a cell and, for each item the trio's kits wear or have as a runner-up,
    ``[cells that wear it, [[cell, gap], ...]]``, by item key."""
    found = index.marks.get(slug, {})
    items = {key: [worn, [list(pair) for pair in runner]] for key, (worn, runner) in sorted(found.items())}
    return _compact(
        {
            "v": VERSION,
            "release": credit.release,
            "license": credit.license,
            "attribution": credit.attribution,
            "trio": slug,
            "roles": list(index.roles),
            "tiers": list(index.tiers),
            "items": items,
        }
    )
