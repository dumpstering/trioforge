"""The trio finder (``/trios/``) and the section "What this trio can do" of a trio page: the table the page code reads, and the words and numbers of the finder's page.

What a class can do is :mod:`trioforge.capabilities` (``rules/capabilities.json``). This module writes it out for the browser as ``data/trios.json``, one file that both pages fetch when they need it:

* ``classes``: the code, the name and whether the class was checked against the wiki, for each of the sixteen;
* ``caps``: each capability with its group and the words of a line about it (covers, the detail that carries its number, lacks);
* ``cells``: for each class and capability a ``0`` (the class has none of it) or ``[value, self_only, evidence]`` with a fourth part, ``"animals"``, ``"undead"`` or ``"summoned creatures"``, for a spell
  that works on those creatures only; the evidence being ``[spell, level]`` or ``[skill, null, cap]``; a capability that the file does not know for a class has no entry;
* ``filters``: the questions of the finder, each as ``[key, label, short, conditions]`` with the conditions ``[capability, minimum, others]``;
* ``sorts``: the finder's orders, the gear numbers named for what they are;
* ``trios``: the trios that have a page, as ``[slug, tank hit points, tank armour class, melee attack, caster mana]``, a ``null`` where the trio is not offered that build.

The gear numbers are the totals of the best kit of a build at the highest tier the results have, among the races that can start the trio: they are what the published kits add up to, and nothing
more. The finder says so, in one sentence, beside the sort.

The browser does the sums of ``capabilities`` again from this table (``static/ui/capabilities-core.js``), so that a trio page needs no file of its own and the finder none for each filter; a test holds
the two equal.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from trioforge.capabilities import FILTERS, Capabilities
from trioforge.classes import CLASS_CODES, CLASS_NAMES
from trioforge.site import data, view

__all__ = [
    "FILE",
    "FILE_NAME",
    "GEAR",
    "PAGE",
    "PATH",
    "TrioRow",
    "VERSION",
    "filter_counts",
    "legal_races",
    "page_context",
    "table_document",
    "table_json",
    "tier_of",
    "trio_row",
]

FILE_NAME = "trios.json"
FILE = f"data/{FILE_NAME}"
PAGE = "trios/index.html"
PATH = "/trios/"
VERSION = 1


@dataclass(frozen=True)
class GearColumn:
    """One gear number of the finder: the build it is of, the total of its kit, the key it is sorted by and the words of its name (without the tier)."""

    key: str
    role: str
    stat: str
    label: str


GEAR = (
    GearColumn("tank-hp", "tank", "hp", f"Hit points of the best {view.ROLE_LABELS['tank']} kit"),
    GearColumn("tank-ac", "tank", "ac", f"Armour class of the best {view.ROLE_LABELS['tank']} kit"),
    GearColumn("melee-atk", "melee", "atk", f"Attack of the best {view.ROLE_LABELS['melee']} kit"),
    GearColumn("caster-mana", "caster", "mana", f"Mana of the best {view.ROLE_LABELS['caster']} kit"),
)


@dataclass(frozen=True)
class TrioRow:
    """A trio the finder lists: the address part of its page, its name and its gear numbers, in the order of :data:`GEAR` (None where the trio has no such build)."""

    slug: str
    name: str
    gear: tuple[int | None, ...]


def _shard(results: data.TrioResults) -> data.Shard:
    return results.shards[(results.defaults.evidence, results.defaults.buffs)]


def tier_of(results: data.TrioResults) -> int:
    """The highest tier the results of a trio have: the tier the gear numbers are of (the top tier of the world in a release, whose every trio has its scope up to it)."""
    return max(_shard(results).tiers)


def legal_races(results: data.TrioResults, tables_root: Path | str) -> frozenset[str]:
    """The races of the results that can start the trio (a race lists the classes it can start as; the trio needs one of them), or all of them when none can."""
    shard = _shard(results)
    table = view.races_table(tables_root)
    options = view.race_options(shard.races, trio=results.meta.trio, best=results.defaults.race, table=table)
    legal = frozenset(option.code for option in options if option.legal)
    return legal or frozenset(shard.races)


def trio_row(results: data.TrioResults, tables_root: Path | str) -> TrioRow:
    """The finder's row of a trio: for each build of :data:`GEAR` the total of the kit with the highest value among the races that can start the trio and the build's weapon setups that its page may
    open on (:func:`trioforge.site.data.default_setups`: not the Bow setup of Tank and Melee damage), at the highest tier of the results, in the shard the trio's page opens on (the wiki level, the
    player's own buffs)."""
    shard = _shard(results)
    tier = tier_of(results)
    races = legal_races(results, tables_root)
    best: dict[str, data.Scenario] = {}
    allowed = {role: data.default_setups(role, shard.setups_for(role)) for role in shard.roles}  # (the Bow setup of Tank and Melee damage is never the best setup of the build: the page does not open on it, so its kit is not the best kit)
    for scenario in shard.scenarios:
        if scenario.tier != tier or scenario.race not in races or scenario.setup not in allowed[scenario.role]:
            continue
        held = best.get(scenario.role)
        if held is None or scenario.value > held.value:
            best[scenario.role] = scenario
    gear = tuple(None if column.role not in best else int(getattr(best[column.role].totals, column.stat)) for column in GEAR)
    return TrioRow(results.meta.slug, view.trio_name(results.meta.trio), gear)


def filter_counts(caps: Capabilities, rows: Sequence[TrioRow]) -> dict[str, int]:
    """How many of the listed trios pass each filter of the finder, by its key."""
    codes = [tuple(part.upper() for part in row.slug.split("-")) for row in rows]
    return {flt.key: sum(1 for trio in codes if caps.trio_passes(flt, trio)) for flt in FILTERS}


def _sort_label(column: GearColumn, tier: int) -> str:
    return f"{column.label} at {view.tier_label(tier)}"


def _cell(cell: Any) -> Any:
    if not cell.has:
        return 0
    evidence = [[one.name, one.level] if one.kind == "spell" else [one.name, None, one.cap] for one in cell.evidence]
    return [cell.value, int(cell.self_only), evidence] + ([cell.only] if cell.only is not None else [])


def table_document(caps: Capabilities, rows: Sequence[TrioRow], credit: data.Credit, tier: int) -> dict[str, Any]:
    """The table of the finder as a dict (see the module's docstring), the trios in the order of their pages."""
    return {
        "v": VERSION,
        "release": credit.release,
        "license": credit.license,
        "attribution": credit.attribution,
        "tier": tier,
        "classes": [[code, CLASS_NAMES[code], int(caps.checked(code))] for code in CLASS_CODES],
        "caps": [[item.key, item.group, item.covers, item.detail, item.lacks] for item in caps.capabilities],
        "cells": {code: {key: _cell(cell) for key, cell in caps.cells[code].items()} for code in CLASS_CODES},
        "filters": [
            [flt.key, flt.label, flt.short, [[condition.capability, condition.minimum, int(condition.others)] for condition in flt.conditions]] for flt in FILTERS
        ],
        "sorts": [list(sort) for sort in table_document_sorts(tier)],
        "trios": [[row.slug, *row.gear] for row in sorted(rows, key=lambda row: row.slug)],
    }


def table_json(caps: Capabilities, rows: Sequence[TrioRow], credit: data.Credit, tier: int) -> str:
    """The file the browser fetches: the table, compact, with a newline at the end."""
    return json.dumps(table_document(caps, rows, credit, tier), separators=(",", ":"), ensure_ascii=False) + "\n"


def page_context(caps: Capabilities, rows: Sequence[TrioRow], tier: int) -> Mapping[str, Any]:
    """What the template of the finder's page is given besides the frame: the trios it lists in its own markup (the page works without a script), the filters with how many of the listed trios pass
    each, the classes with the mark of the ones not yet double-checked, the orders it can sort by and the tier of the gear numbers."""
    counts = filter_counts(caps, rows)
    ordered = sorted(rows, key=lambda row: row.slug)
    return {
        "finder": SimpleNamespace(
            file=f"/{FILE}",
            rows=ordered,
            total=len(ordered),
            filters=[SimpleNamespace(key=flt.key, label=flt.label, count=counts[flt.key]) for flt in FILTERS],
            classes=[SimpleNamespace(code=code, name=CLASS_NAMES[code], checked=caps.checked(code)) for code in CLASS_CODES],
            sorts=[SimpleNamespace(key=key, label=label) for key, label in table_document_sorts(tier)],
            checked_names=_names([CLASS_NAMES[code] for code in CLASS_CODES if caps.checked(code)]),
            tier=tier,
            tier_label=view.tier_label(tier),
        )
    }


def _names(names: Sequence[str]) -> str:
    """Some names for a sentence, in alphabetical order: ``Bard, Cleric and Shadow Knight``."""
    ordered = sorted(names)
    return ordered[0] if len(ordered) == 1 else ", ".join(ordered[:-1]) + " and " + ordered[-1] if ordered else "none yet"


def table_document_sorts(tier: int) -> list[tuple[str, str]]:
    """The orders of the finder as ``(key, words)``: the name, then each gear number named for what it is."""
    return [("name", "Name"), *((column.key, _sort_label(column, tier)) for column in GEAR)]
