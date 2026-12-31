"""What each class can do, read from the game client's own spell and skill tables (``rules/capabilities.json``), and what three classes can do together.

``rules/capabilities.json`` holds one **cell** for each class and capability: ``has`` false when the client holds no such spell and no such skill for the class, and ``has`` true with the
best spell the class learns by the learn limit (level 50) or the skill it has at level 55, each with its evidence (the spell's name and the class level it is learned at, or the skill's name,
its number in the client's skill table and its cap). A cell exists only for what is sure: a capability that a class has only through a spell learned at levels 51 to 55 has no cell, so
nothing is said of it, neither that the class has it nor that it lacks it. The file carries a seal, a source and a date like a rule of ``rules/rules.json``, and a mark for each class that says
whether the class was checked against the wiki's page for it.

A trio is one character with three classes, so a trio's **row** for a capability is the best of its three classes, with the class (or the classes, on a tie) named. Numbers are never added across
classes. A capability is ``covers`` when a class of the trio has it, ``lacks`` when every class of the trio is known to lack it, and ``unknown`` otherwise (a class with no cell for it).

The **filters** of the trio finder are made of conditions on single classes: a trio passes a filter when, for each condition, some class of the trio meets it.

A **swap** takes one class out of a trio and puts another in: it gains the capabilities the trio lacks and the new trio covers, and loses those the trio covers and the new trio lacks.

The page code (``static/ui/capabilities-core.js``) does the same sums in the browser from the table that the site writes out of this module (:mod:`trioforge.site.trios`); a test holds the two equal.
"""

from __future__ import annotations

import functools
import json
import os
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from trioforge.classes import CLASS_CODES, CLASS_NAMES

__all__ = [
    "CAPABILITIES_PATH",
    "FILTERS",
    "SCHEMA_PATH",
    "Capabilities",
    "Capability",
    "CapabilitiesError",
    "Cell",
    "Condition",
    "Evidence",
    "Filter",
    "Result",
    "Swap",
    "load",
    "parse_slug",
    "slug_of",
]

REPO_ROOT = Path(__file__).resolve().parents[2]
CAPABILITIES_PATH = REPO_ROOT / "rules" / "capabilities.json"
SCHEMA_PATH = REPO_ROOT / "rules" / "capabilities.schema.json"

#: the most swaps the page offers for one class of a trio
MOST_SWAPS = 3


class CapabilitiesError(ValueError):
    """The capabilities file cannot be used. One line: the file and what is wrong (the first few faults, never the file's text at length)."""

    def __init__(self, problems: Sequence[str], source: str = "capabilities.json") -> None:
        self.problems = list(problems)
        shown = "; ".join(self.problems[:4]) + (f"; and {len(self.problems) - 4} more" if len(self.problems) > 4 else "")
        super().__init__(f"{source}: {shown}")


@dataclass(frozen=True)
class Evidence:
    """One thing a cell rests on: a spell (``name``, learned at class level ``level``) or a skill (``name``, number ``skill_id`` in the client's skill table, ``cap`` at the skill level)."""

    kind: str  # "spell" or "skill"
    name: str
    level: int | None = None
    skill_id: int | None = None
    cap: int | None = None


@dataclass(frozen=True)
class Cell:
    """What one class can do of one capability. ``value`` is the number of the best spell or skill (None where the capability has none), ``self_only`` that the spell works on its caster only."""

    has: bool
    value: int | None = None
    self_only: bool = False
    evidence: tuple[Evidence, ...] = ()
    only: str | None = None  # "animals", "undead" or "summoned creatures": the spell works on no other creature (a cell that says so passes no filter and wins no row over one that does not)

    @property
    def rank(self) -> tuple[bool, int, bool]:
        """What the best of three classes is judged by: first whether the spell works on every creature (a spell for undead, animals or summoned creatures only never wins over one that does not), then
        the value (0 for a capability that has none: all of them are then equal), and, between two of the same value, a spell that works on others over one for its caster only."""
        return (self.only is None, self.value or 0, not self.self_only)


@dataclass(frozen=True)
class Capability:
    key: str
    group: str
    covers: str
    detail: str | None
    lacks: str


@dataclass(frozen=True)
class Condition:
    """One thing a class must have for a filter: the capability, at least ``minimum`` of it (its value), and, with ``others``, as a spell that works on other players too."""

    capability: str
    minimum: int | None = None
    others: bool = False


@dataclass(frozen=True)
class Filter:
    """A question of the trio finder. ``key`` is its word in the address, ``label`` the words of its checkbox and ``short`` the few words that name it under a trio it found."""

    key: str
    label: str
    short: str
    conditions: tuple[Condition, ...]


@dataclass(frozen=True)
class Result:
    """A trio's row for one capability. ``classes`` are the classes of the trio that have the best cell (all of them on a tie, in the order of the classes) and ``cells`` their cells, in the same order.
    ``limited`` says that the best cells are all for some creatures only (a class has the capability, but only against undead, animals or summoned creatures): the row says so and no filter passes on it."""

    capability: Capability
    state: str  # "covers", "lacks" or "unknown"
    classes: tuple[str, ...]
    cells: tuple[Cell, ...]
    limited: bool = False


@dataclass(frozen=True)
class Swap:
    """Take ``out`` from a trio and put ``into`` in: the new ``trio`` (in the order of the classes) and the page's ``slug`` of it, the keys of what it ``gains`` (what the trio lacks or has for some
    creatures only, and the new trio has for every creature), what it ``loses`` (what the trio has for every creature, and the new trio is known to lack or to have for some creatures only) and what it
    ``maybe`` loses (what the trio has for every creature and the file knows nothing of for the new class)."""

    out: str
    into: str
    trio: tuple[str, str, str]
    slug: str
    gains: tuple[str, ...]
    losses: tuple[str, ...]
    maybe: tuple[str, ...] = ()


def slug_of(trio: Iterable[str]) -> str:
    """The address part of a trio's page: the codes in the order of the classes, in lower case, joined by hyphens."""
    return "-".join(code.lower() for code in sorted(trio, key=CLASS_CODES.index))


def parse_slug(slug: str) -> tuple[str, str, str]:
    """The three class codes of a trio's address part (``"pal-mnk-ber"``), in the order they are written; ``ValueError`` when it is not three different classes."""
    codes = tuple(part.upper() for part in slug.split("-"))
    if len(codes) != 3 or len(set(codes)) != 3 or any(code not in CLASS_NAMES for code in codes):
        raise ValueError(f"{slug!r} is not the address part of a trio")
    return codes  # type: ignore[return-value]


# ---- the filters ------------------------------------------------------------------------------------------------------------------------------------------------

#: The questions of the trio finder, in the order it asks them. A trio passes one when, for each condition, a class of the trio meets it: the best of the three classes, never a sum. The words are
#: the ones the finder shows. Plate armour is not here: the file has armour from a secondary source only and holds no cell for it.
FILTERS: tuple[Filter, ...] = (
    Filter("heal-500", "Heals other players for 500 or more", "heals", (Condition("heal_single", 500),)),
    Filter("haste-40", "Haste for other players, 40 percent or more", "haste", (Condition("haste", 40, others=True),)),
    Filter("slow-60", "Slows enemies by 60 percent or more", "slow", (Condition("slow", 60),)),
    Filter("mez", "Mesmerises enemies", "mesmerise", (Condition("mesmerize"),)),
    Filter("rez-90", "Resurrects with 90 percent experience or more", "resurrection", (Condition("resurrection", 90),)),
    Filter("port-evac", "Teleports and evacuates the group", "teleport and evacuation", (Condition("group_teleport"), Condition("evacuate", others=True))),
    Filter("feign", "Feigns death", "feign death", (Condition("feign_death"),)),
    Filter("pet", "Calls a pet", "pet", (Condition("pet"),)),
    Filter("taunt", "Taunts", "taunt", (Condition("taunt"),)),
    Filter("dw-da", "Dual wields and attacks twice", "dual wield and double attack", (Condition("dual_wield"), Condition("double_attack"))),
    Filter("tracking", "Has tracking", "tracking", (Condition("tracking"),)),
    Filter("snare", "Snares enemies", "snare", (Condition("snare"),)),
    Filter("cures", "Cures poison and disease", "cures", (Condition("cure_poison"), Condition("cure_disease"))),
    Filter("backstab", "Backstabs", "backstab", (Condition("backstab"),)),
    Filter("mana-others", "Gives other players mana back", "mana for others", (Condition("buff_mana_regen_others"),)),
)


# ---- reading the file --------------------------------------------------------------------------------------------------------------------------------------------


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise CapabilitiesError([f"an object repeats the key {key!r} (a parser keeps only the last)"])
        result[key] = value
    return result


def _no_constants(name: str) -> Any:
    raise CapabilitiesError([f"{name} is not a JSON number"])


@functools.cache
def _validator() -> Draft202012Validator:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)


def _where(error: Any) -> str:
    return ".".join(str(part) for part in error.absolute_path) or "file"


def _schema_problems(document: Any) -> list[str]:
    problems: list[str] = []
    for error in _validator().iter_errors(document):
        stack = [error]
        while stack:
            one = stack.pop(0)
            if one.context:  # (a "none of these fits" says nothing: what each branch says is the fault)
                stack.extend(one.context)
                continue
            problems.append(f"{_where(one)}: {one.message[:120]}")
    return sorted(set(problems))


class Capabilities:
    """The file, read and checked. ``capabilities`` are the rows a trio can have, in the file's order, ``cells[code][key]`` the cell of a class (a class has no cell for what the file does not know of it)."""

    def __init__(self, document: Mapping[str, Any], source: str = "capabilities.json") -> None:
        problems = _schema_problems(document)
        if problems:
            raise CapabilitiesError(problems, source)
        problems = []
        self.version: str = document["version"]
        self.seal: str = document["seal"]
        self.sources: tuple[tuple[str, str], ...] = tuple((one["kind"], one["ref"]) for one in document["source"])
        self.date: str = document["date"]
        self.learn_limit: int = document["learn_limit"]
        self.skill_level: int = document["skill_level"]
        self.notes: str = document["notes"]
        listed: list[Capability] = []
        for entry in document["capabilities"]:
            if any(item.key == entry["key"] for item in listed):
                problems.append(f"the capability {entry['key']!r} twice")
                continue
            listed.append(Capability(entry["key"], entry["group"], entry["covers"], entry.get("detail"), entry["lacks"]))
        self.capabilities: tuple[Capability, ...] = tuple(listed)
        self.keys: tuple[str, ...] = tuple(item.key for item in listed)
        by_key = {item.key: item for item in listed}
        cells: dict[str, dict[str, Cell]] = {}
        checked: set[str] = set()
        for code in CLASS_CODES:
            entry = document["classes"][code]
            if entry["checked"]:
                checked.add(code)
            made: dict[str, Cell] = {}
            for key, raw in entry["cells"].items():
                if key not in by_key:
                    problems.append(f"{code}: a cell for {key!r}, which is no capability of the file")
                    continue
                if not raw["has"]:
                    made[key] = Cell(False)
                    continue
                evidence = tuple(
                    Evidence("spell", one["spell"], level=one["level"]) if "spell" in one else Evidence("skill", one["skill"], skill_id=one["id"], cap=one["cap"])
                    for one in raw["evidence"]
                )
                made[key] = Cell(True, raw.get("value"), raw.get("self_only", False), evidence, raw.get("only"))
            cells[code] = made
        if problems:
            raise CapabilitiesError(problems, source)
        self.cells: dict[str, dict[str, Cell]] = cells
        self.classes: tuple[str, ...] = tuple(cells)
        self._checked = frozenset(checked)

    # ---- one class ---------------------------------------------------------------------------------------------------------------------------------------------

    def checked(self, code: str) -> bool:
        """Whether the class has been checked against the wiki's page for it."""
        return code in self._checked

    def cell(self, code: str, key: str) -> Cell | None:
        """The cell of a class for a capability, or None when the file does not know it (a class that has the capability only through a spell of levels 51 to 55)."""
        return self.cells[code].get(key)

    def class_passes(self, code: str, condition: Condition) -> bool:
        """Whether a class meets a condition of a filter: it has the capability, at least ``minimum`` of it and, for ``others``, as a spell that works on other players too."""
        cell = self.cell(code, condition.capability)
        if cell is None or not cell.has or cell.only is not None:  # (a spell for undead, animals or summoned creatures only is no answer to a question about enemies)
            return False
        if condition.minimum is not None and (cell.value or 0) < condition.minimum:
            return False
        return not (condition.others and cell.self_only)

    # ---- a trio ------------------------------------------------------------------------------------------------------------------------------------------------

    def combine(self, trio: Sequence[str]) -> tuple[Result, ...]:
        """A trio's rows, one for each capability in the file's order: the best of its three classes, named. The trio's codes may be in any order; the classes of a row are in the order of the classes."""
        ordered = sorted(trio, key=CLASS_CODES.index)
        rows: list[Result] = []
        for capability in self.capabilities:
            found = [(code, self.cell(code, capability.key)) for code in ordered]
            have = [(code, cell) for code, cell in found if cell is not None and cell.has]
            if have:
                best = max(cell.rank for _, cell in have)
                winners = [(code, cell) for code, cell in have if cell.rank == best]
                rows.append(Result(capability, "covers", tuple(code for code, _ in winners), tuple(cell for _, cell in winners), winners[0][1].only is not None))
            elif all(cell is not None for _, cell in found):  # (every class is known, and none has it)
                rows.append(Result(capability, "lacks", (), ()))
            else:
                rows.append(Result(capability, "unknown", (), ()))
        return tuple(rows)

    def trio_passes(self, flt: Filter, trio: Sequence[str]) -> bool:
        """Whether a trio passes a filter: for each condition, some class of the trio meets it."""
        return all(any(self.class_passes(code, condition) for code in trio) for condition in flt.conditions)

    def swaps(self, trio: Sequence[str], live: Iterable[str] | None = None, limit: int = MOST_SWAPS) -> dict[str, list[Swap]]:
        """For each class of the trio, up to ``limit`` swaps: the trios that keep the other two classes and gain a capability this trio lacks, the best first. A swap is ranked by what it gains
        less what it loses (a capability the trio has for every creature and the new trio is known to lack, or to have for some creatures only), then by what it gains, then by what it may lose, then by the order
        of the classes. ``live`` are the addresses of the trios that have a
        page (None: every trio has one): a trio that has none is not offered."""
        ordered = tuple(sorted(trio, key=CLASS_CODES.index))
        pages = None if live is None else set(live)
        before = {row.capability.key: _level(row) for row in self.combine(ordered)}
        found: dict[str, list[Swap]] = {}
        for out in ordered:
            options: list[Swap] = []
            for into in CLASS_CODES:
                if into in ordered:
                    continue
                new = tuple(sorted((set(ordered) - {out}) | {into}, key=CLASS_CODES.index))
                slug = slug_of(new)
                if pages is not None and slug not in pages:
                    continue
                after = {row.capability.key: _level(row) for row in self.combine(new)}
                gains = tuple(key for key in self.keys if before[key] in ("lacks", "limited") and after[key] == "full")
                if not gains:
                    continue
                losses = tuple(key for key in self.keys if before[key] == "full" and after[key] in ("lacks", "limited"))
                maybe = tuple(key for key in self.keys if before[key] == "full" and after[key] == "unknown")
                options.append(Swap(out, into, new, slug, gains, losses, maybe))  # type: ignore[arg-type]
            options.sort(key=lambda swap: (-(len(swap.gains) - len(swap.losses)), -len(swap.gains), len(swap.maybe), CLASS_CODES.index(swap.into)))
            found[out] = options[:limit]
        return found


def _level(row: Result) -> str:
    """How far a trio has a capability: ``full`` (a class has it for every creature), ``limited`` (only for some creatures), ``lacks`` or ``unknown``."""
    if row.state == "covers":
        return "limited" if row.limited else "full"
    return row.state


def load(path: str | os.PathLike[str] | None = None) -> Capabilities:
    """Read and check a capabilities file; ``None`` means the repository's ``rules/capabilities.json``. Raises :class:`CapabilitiesError` for a file that is not strict JSON or does not fit the schema,
    and ``FileNotFoundError`` for one that is not there."""
    source = CAPABILITIES_PATH if path is None else Path(path)
    try:
        text = source.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise CapabilitiesError(["not valid UTF-8"], source.name) from error
    try:
        document = json.loads(text, object_pairs_hook=_no_duplicate_keys, parse_constant=_no_constants)
    except json.JSONDecodeError as error:
        raise CapabilitiesError([f"not valid JSON ({error.msg})"], source.name) from error
    except CapabilitiesError as error:
        raise CapabilitiesError(error.problems, source.name) from None
    return Capabilities(document, source.name)

