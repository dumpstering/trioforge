"""The best kit on request: ``best_kit(request) -> answer``, a pure function of the request and the data.

The page asks the browser's engine for the best kit of a view when a visitor changes a setting (the race, the role, the tier, the weights ...). This answers the same request with the same answer, on the Python side:
the profile of the view (the deity, the reincarnations and the weights of the request on it), the pool of the view at the tier, the pool pruned, and then a **plain** solve (no tie stage: as the visitor gets it
today) under a time budget. A solve that runs out of time comes back with the best kit it had, ``proven: false`` and the label the browser puts on it; one that has none comes back with no kit and the label
"not found in time". Never an exception: a request the service cannot answer is a :class:`~trioforge.service.schema.RequestError` with a stable code (an unknown trio, a role the trio is not offered, no piercing weapon
where the backstab requirement counts one, a release that is not the one expected), which is a refusal and not a failure.

What is shared and what is held. The catalog and the client tables are read **once per process** and shared by every trio (:class:`Engine`); the data of a trio (its :class:`~trioforge.precompute.grid.Context`: the
items at each tier, the eight buff sets) is loaded when it is first asked for and kept in memory with a limit (:attr:`Settings.max_trios`; the least recently used is dropped above it). A worker process of the
service has its own engine.

The versions of an answer (``data_release``, ``rules_version``, ``engine_hash``, ``highs``) and the store key made from them (:func:`trioforge.service.schema.store_key`) change with the data, the rules, the code and
the solver. ``engine_hash`` is worked out when the engine starts, never by hand: the code hash of the chunks of the precompute (the model, the solver, the effects and five files), widened to ``upgrade.py``,
``motes.py``, ``kitvalue.py`` and ``service/``, and a digest of the solver options in force (``trioforge.solver._highs.OPTIONS``).

Everything the answer says is the solver's own, valued by the exact evaluator: ``F`` is the exact value of the kit with its buffs at the haste it counts, whatever the solver's float said.

The kit of a visitor (:meth:`Engine.kit`, :meth:`Engine.motes`) is another kind of request: no solve, no budget, nothing kept. The value of a kit that is given (what the page shows for a shared link), the best buffs of a
kit as the page shows it, its exchange rates and the order in which to spend motes on it are worked out by :mod:`trioforge.kitvalue` and :func:`trioforge.motes.mote_order` from the profile of the view, with items made
from the catalog's whole index (a visitor may own an item outside the pool of the trio's solve). Where the page takes a kit as it is (the best buffs, the rates, the motes) an item the catalog does not have is a refusal;
where it values a kit that came in a link it is left out and told (``unknown``), with every other item that cannot be worn and why.

The held list. An item that ``rules/held.json`` holds (:meth:`Engine.held`) is kept out of every kit until its numbers in the new expansion are known, and Upgrade lets a visitor own any item of the catalog, so an owned
item that the list holds is **left out of what the visitor owns before any solve** (:meth:`Engine.upgrade`: Equip now, the farm path, the best sets and Every slot all start from the owned items) and the keys left out are
named in ``held`` on the first part of the stream (:data:`trioforge.service.schema.HELD_FIELD`: there only when some were). The kit endpoints are held to the list too: the value of a kit that came in a link (``want``
``value``) leaves a held item out and tells it, as a place that cannot be worn (the reason ``held``, in :mod:`trioforge.kitvalue`), and the endpoints that take the kit as it is (the best buffs, the rates, the motes, and the
kit of Every slot) refuse a kit that wears one, with ``bad-kit`` and :data:`HELD_KIT_WORDS`: the kits the page shows are never built of a held item, so no page of the site meets the refusal.
"""

from __future__ import annotations

import functools
import hashlib
import itertools
import json
import logging
import os
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any

import highspy

from trioforge.classes import CLASS_CODES
from trioforge import kitvalue, upgrade
from trioforge import rules as rules_module
from trioforge.data import heldset
from trioforge.model import formulas as fm
from trioforge.model import reincarnation as reincarnation_module
from trioforge.model import roles, tiers, weapons
from trioforge.model import tables as tables_module
from trioforge.model.buffs import ALL_BUFF_SETS
from trioforge.model.items import SLOT_INSTANCES, ItemVec, at_tier
from trioforge.motes import mote_order
from trioforge.precompute import grid, shards
from trioforge.service import modules, schema
from trioforge.service.schema import Answer, BestKitRequest, KitRequest, RequestError, UpgradeRequest
from trioforge.solver import _highs
from trioforge.solver import solve as solver_solve
from trioforge.solver.haste import solve_scenario
from trioforge.solver.model import BuildOptions, NoPiercerError, eval_buff_totals

__all__ = [
    "HELD_ENV",
    "HELD_FROM",
    "TABLES_ROOT_ENV",
    "DataError",
    "Engine",
    "Outcome",
    "Settings",
    "best_kit",
    "compute_engine_hash",
    "count_from_env",
    "hashed_files",
    "init_worker",
    "run_job",
    "solve_view",
    "table_files",
    "upgrade_parts",
    "stats_of",
    "words_of",
]

log = logging.getLogger("trioforge.service")

#: what the browser says of an answer that is not proven (``LABEL_TIME_LIMIT`` and ``LABEL_NO_INCUMBENT`` of ``engine/protocol.js``)
LABEL_TIME_LIMIT = upgrade.LABEL_TIME_LIMIT
LABEL_NO_INCUMBENT = upgrade.LABEL_NO_INCUMBENT
DEFAULT_TRIOS = 4
_HIGHS_VERSION: list[str] = []


class DataError(RuntimeError):
    """The service has no data to answer from (no catalog, or a catalog that is not the builder's)."""


#: the setting (of :meth:`~trioforge.service.app.ServiceSettings.from_env`) that names the root of the tables: a folder laid out like the checkout, whose ``rules/`` and ``derived/client/`` the service reads in place of
#: this checkout's. Empty or not set, it is the checkout. The tests and the previews of the fixtures give the frozen level-50 root (``fixtures/frozen-level-50``); a deployment sets none.
TABLES_ROOT_ENV = "TRIOFORGE_SERVICE_TABLES_ROOT"

#: what a root of tables must hold besides the client's spell file of its level, by the name under the root: the files the service reads to answer a request. ``trioforge.model.tables.load`` reads the first six
#: (the rules, the races and the four client tables) and ``trioforge.precompute.grid.load_inputs`` the last two (the manifest of the client files and the spell text of the effects layer) and, by the level of the
#: rules, :func:`spells_file`. A test (``test_service_tables_root.py``) answers a request on the frozen root and holds this list to the files that were opened to do it.
_ROOT_FILES = (
    "rules/rules.json", "rules/races.json", "derived/client/basedata.json", "derived/client/acmitigation.json", "derived/client/skillcaps.json", "derived/client/zones.json",
    "derived/client/manifest.json", "derived/client/effect-spells.json",
)  # fmt: skip


def spells_file(level: Any) -> str:
    """The client's spell file of a level (``derived/client/spells-l<level>.json``), by the name under the root: the file the service reads for the level its rules say."""
    return f"derived/client/spells-l{level}.json"


#: the catalog of a root, by the name under the root: the catalog the service answers from when it is given none of its own (``catalog_path``, ``$TRIOFORGE_CATALOG``)
CATALOG_FILE = "derived/catalog.json"
#: the setting that names the catalog (``trioforge.precompute.grid.find_catalog`` reads it before the catalog of the root)
CATALOG_ENV = "TRIOFORGE_CATALOG"


def _is_file(path: Path) -> bool:
    try:
        return path.is_file()
    except (OSError, ValueError):  # (a value that cannot be a path names no file)
        return False


def catalog_of_root(root: str | os.PathLike[str], catalog_path: str | None = None) -> Path:
    """The catalog of an engine that has a tables root: ``catalog_path`` when it is given and not empty (the file it names, or no file: it is not passed over); else the file ``$TRIOFORGE_CATALOG`` names when that
    is a file (a setting that names no file, a missing one, a folder or a blank, is no catalog); else :data:`CATALOG_FILE` of ``root``. The path may name no file: the start check refuses it
    (:func:`check_tables_root`), and :meth:`Engine._data` takes this path and no other (never the search of ``grid.find_catalog``, which falls back to the catalog of the main checkout of the root's git)."""
    if catalog_path:
        return Path(catalog_path)
    named = os.environ.get(CATALOG_ENV)
    if named and _is_file(Path(named)):
        return Path(named)
    return Path(root) / CATALOG_FILE


def check_tables_root(value: Any, *, catalog_from_root: bool = False, catalog_path: str | None = None) -> str:
    """``value`` if it is a root of tables (a folder with every file the service reads in it: :data:`_ROOT_FILES` and the spell file of the level of its rules, :func:`spells_file`), else a ``ValueError`` that says what
    is wrong in one line and never repeats the value: a service that is told a root it cannot read must not start and answer from another one, nor fail on its first request for a file the root lacks.
    ``catalog_from_root`` asks for the catalog of the engine as well (:func:`catalog_of_root`, given ``catalog_path``), which must be a file: without that the service would find no catalog at its first request."""
    if not isinstance(value, str | os.PathLike) or not str(value) or "\0" in str(value):
        raise ValueError("the tables root is the path of a folder laid out like the checkout (rules/ and derived/client/)")
    base = Path(value)
    if not base.is_dir():
        raise ValueError("the tables root is not a folder")
    for name in _ROOT_FILES:
        if not (base / name).is_file():
            raise ValueError(f"the tables root has no {name}")
    try:
        level = rules_module.load(base / "rules" / "rules.json").get("level.current")
    except (OSError, ValueError, KeyError):  # (a rules file that is not rules: RulesError is a ValueError)
        raise ValueError("the tables root has a rules/rules.json that cannot be read") from None
    if not (base / spells_file(level)).is_file():
        raise ValueError(f"the tables root has no {spells_file(level)}")
    if catalog_from_root and not _is_file(catalog_of_root(base, catalog_path)):
        if catalog_path:
            raise ValueError("the catalog given is not a file")
        if os.environ.get(CATALOG_ENV):
            raise ValueError(f"the tables root has no {CATALOG_FILE}, and {CATALOG_ENV} names no file")
        raise ValueError(f"the tables root has no {CATALOG_FILE}, and no other catalog is given")
    return os.fspath(value)


#: where the set of held items of an engine comes from (:attr:`Settings.held_from`): ``none`` (it holds nothing: what an engine made in code does, so that the fixture worlds, whose invented catalogs the real held list does
#: not fit, answer as they did) or ``list`` (the held list of the root's ``rules/held.json``, read with the catalog by the release check's own function: what the service runs with unless its environment says otherwise)
HELD_FROM = ("none", "list")
#: the setting of the service (:meth:`~trioforge.service.app.ServiceSettings.from_env`) that names it; none or empty is ``list``, and the image sets none
HELD_ENV = "TRIOFORGE_SERVICE_HELD"
#: what a refusal of a kit that wears a held item says (code ``bad-kit``, field ``kit``)
HELD_KIT_WORDS = "An item of the kit is held until its numbers in the new expansion are known."


@dataclass(frozen=True)
class Settings:
    """What an engine reads and keeps: ``catalog_path`` (None or empty: with no tables root, ``grid.find_catalog``: ``$TRIOFORGE_CATALOG``, else ``derived/catalog.json`` of this checkout; with a tables root, the
    rule of :func:`catalog_of_root`), ``tables_root`` (None: this checkout, whose ``derived/client``, ``rules`` and ``derived/catalog.json`` are read; else a root laid out like it, :func:`check_tables_root`, from
    which the rules and the client tables come, ``$TRIOFORGE_SERVICE_TABLES_ROOT`` for the service, and whose catalog, by that rule, must be a file: otherwise the service is refused at start) and ``max_trios``,
    how many trios are kept in memory at a time (about 37 MB each beside the first, which is about 125 MB).

    The held items (:meth:`Engine.held`): ``held_keys``, when it is not None, is the set as it is (the keys, which the service works out once and gives its workers, and a test gives an engine); else ``held_from``
    says where it comes from (:data:`HELD_FROM`). Plain values, so that a worker process takes them."""

    catalog_path: str | None = None
    tables_root: str | None = None
    max_trios: int = DEFAULT_TRIOS
    held_from: str = "none"
    held_keys: tuple[str, ...] | None = None

    def __post_init__(self) -> None:
        if self.tables_root is not None:
            check_tables_root(self.tables_root, catalog_from_root=True, catalog_path=self.catalog_path)
        if not isinstance(self.held_from, str) or self.held_from not in HELD_FROM:
            raise ValueError(f"the held items come from {' or '.join(HELD_FROM)}")
        if self.held_keys is not None and not (isinstance(self.held_keys, tuple) and all(isinstance(key, str) and key for key in self.held_keys)):
            raise ValueError("the held items given are a tuple of item keys")


# ---- the hash of the engine ---------------------------------------------------------------------------------------------------


def _package_root() -> Path:
    return Path(grid.__file__).resolve().parents[1]


#: the folders of the tables that the hash covers, under the root of the tables (``rules/`` and the client tables: ``derived/client/``), and the one file besides them that the service reads from ``derived/``: the quest
#: table, which the held list is read with (an answer that leaves out a held item is another answer when the quests change)
TABLE_DIRS = ("rules", "derived/client")
TABLE_FILES = ("derived/quests.json",)


@functools.lru_cache(maxsize=4)
def _module_files(base: Path) -> tuple[Path, ...]:
    return tuple(modules.package_files(base))


def hashed_files() -> list[Path]:
    """The source files the hash of the engine covers: every module of the package that the container image holds (:func:`trioforge.service.modules.package_files`: the modules the service imports, the files of the
    precompute's code hash and the ``__init__.py`` of each package), sorted by path. The list is read from the source once for a process."""
    return list(_module_files(_package_root().parent))


def table_files(tables_root: Path) -> list[Path]:
    """The files of the tables that the hash covers: everything under ``rules/`` and ``derived/client/`` of ``tables_root``, and its ``derived/quests.json`` where it has one, sorted by path."""
    found = [path for folder in TABLE_DIRS for path in (tables_root / folder).rglob("*") if path.is_file() and "__pycache__" not in path.parts]
    return sorted([*found, *(tables_root / name for name in TABLE_FILES if (tables_root / name).is_file())])


def compute_engine_hash(tables_root: str | os.PathLike[str] | None = None) -> str:
    """The SHA-256 of :func:`hashed_files` (names and contents, line endings aside), of the tables of ``tables_root`` (this checkout's when none is given: :func:`table_files`) and of the solver options in force: an
    answer made by other code, by other rules or client tables or with other solver options has another store key. The catalog is not in it: its version is the data release, which every answer names."""
    root = _package_root()
    base = Path(tables_root) if tables_root else tables_module.REPO
    digest = hashlib.sha256()
    for path in hashed_files():
        digest.update(path.relative_to(root).as_posix().encode() + b"\0")
        digest.update(modules.normalized(path.read_bytes()) + b"\0")
    for path in table_files(base):
        digest.update(b"table\0" + path.relative_to(base).as_posix().encode() + b"\0")
        digest.update(modules.normalized(path.read_bytes()) + b"\0")
    digest.update(b"rule-classes\0" + modules.normalized(rules_module.LEVELS_PATH.read_bytes()) + b"\0")  # (how each rule depends on the level: read from the code's own checkout, whatever the tables root)
    digest.update(b"solver-options\0" + json.dumps(dict(_highs.OPTIONS), sort_keys=True, default=str).encode() + b"\0")
    return digest.hexdigest()


def _highs_version() -> str:
    if not _HIGHS_VERSION:
        _HIGHS_VERSION.append(highspy.Highs().version())
    return _HIGHS_VERSION[0]


# ---- the solve of a view ------------------------------------------------------------------------------------------------------


def words_of(status: str, has_kit: bool) -> tuple[bool, str | None]:
    """``(proven, label)`` of an answer as the browser says them: proven unless the solver ran out of time, and for that the label "best found, not proven optimal" (a kit) or "not found in time" (none)."""
    if status != "time_limit":
        return True, None
    return False, LABEL_TIME_LIMIT if has_kit else LABEL_NO_INCUMBENT


@dataclass(frozen=True)
class Outcome:
    """What the solve of a view found: ``status`` (``optimal``, ``time_limit`` or ``infeasible``), ``proven`` and ``label`` (:func:`words_of`), the exact value ``F`` of the ``kit`` (22 places of item vectors) with the optional ``buffs``
    at the ``haste_assumed`` it counts, and the exact ``breakdown`` of that value. All are None (``buffs`` empty) when no kit was found."""

    status: str
    proven: bool
    label: str | None
    F: Fraction | None
    kit: tuple[ItemVec | None, ...] | None
    buffs: tuple[int, ...]
    haste_assumed: int | None
    breakdown: Any = None


def solve_view(
    profile: Any, pool: Sequence[ItemVec], setup: str | None, buffset: Any, options: BuildOptions, *, budget_ms: int, started: float | None = None,
    clock: Callable[[], float] = time.perf_counter,
) -> Outcome:
    """The best kit of a view from its (pruned) ``pool``: the plain solve (no tie stage) with the weapons paid the haste the kit counts, within ``budget_ms`` of ``started`` (the clock's reading when the work of the
    view began; now when it is None). Every program the solve makes is given the time that is left, so that the whole of it stays inside the budget; the answer of a solve that was stopped is the incumbent.

    Raises a :class:`~trioforge.service.schema.RequestError` ``no-piercer`` when the backstab requirement of ``options`` cannot be met by any item of the pool (a pool with no piercer that a Rogue can use where the
    requirement counts one has no model, as a pool with no bow has none for the bow setup)."""
    began = clock() if started is None else started
    deadline = began + budget_ms / 1000

    def limited(milp: Any, cutoff: float | None = None, **_: Any) -> Any:  # ("cutoff" is in its signature: the levels of the solve are told the value a kit must reach)
        return solver_solve.solve(milp, time_limit=max(0.0, deadline - clock()), cutoff=cutoff)

    try:
        found = solve_scenario(profile, pool, setup, buffset, options, solver=limited, time_limit=max(0.0, deadline - clock()))  # (the limit is what is left of the budget now: the solve of the bar, the first of its solves, is held to it too; the programs of the levels take what is left when they are made, as the solver above does)
    except NoPiercerError:
        raise RequestError("no-piercer") from None
    solution = found.solution
    if solution.kit is None or solution.breakdown is None:
        proven, label = words_of(solution.status, False)
        return Outcome(solution.status, proven, label, None, None, (), None)
    proven, label = words_of(solution.status, True)
    breakdown = solution.breakdown
    return Outcome(solution.status, proven, label, Fraction(breakdown.F), tuple(solution.kit), tuple(solution.buffs), found.milp.haste_assumed, breakdown)


def _tier_of(ident: str) -> int:
    """The tier of an ident (``key@tier``), which the syntax of a request has already held to a whole number from 0 to the ceiling."""
    return int(ident.rpartition("@")[2])


def check_tiers(asked: BestKitRequest | UpgradeRequest | KitRequest, top: int) -> None:
    """Refuse a request that names a tier above ``top``, the top tier of the world the service answers for (:meth:`Engine.top_tier`): the syntax of a request takes a tier to the ceiling of the format, which is more than
    a world of ten tiers holds. The refusal is the one of the field that names the tier (``bad-tier`` for the tier of a best-kit request, ``bad-tier-mode`` for the ``N`` of a fixed tier mode, ``bad-owned`` for an
    owned item, ``bad-kit`` for a place of a kit) with the sentence that says the top of the world (:func:`trioforge.service.schema.tier_words`)."""
    words = schema.tier_words(top)
    if isinstance(asked, BestKitRequest):
        if asked.tier > top:
            raise RequestError("bad-tier", "tier", words["bad-tier"])
        return
    if isinstance(asked, UpgradeRequest):
        if asked.tier_mode.get("mode") == "fixed" and asked.tier_mode["N"] > top:
            raise RequestError("bad-tier-mode", "tier_mode", words["bad-tier-mode"])
        if any(_tier_of(ident) > top for ident, _ in asked.owned):
            raise RequestError("bad-owned", "owned", words["bad-owned"])
    kit = asked.kit
    if kit is not None and any(place is not None and _tier_of(place) > top for place in kit):
        raise RequestError("bad-kit", "kit", words["bad-kit"] if isinstance(asked, KitRequest) else None)  # (the kit endpoints have a sentence of their own for a bad kit, the Upgrade answers another)


def _refusal_of(error: ValueError) -> RequestError:
    """The refusal that a ``ValueError`` of the building of a view is. Where it was raised says what it is (:class:`~trioforge.precompute.grid.ViewError`): the role, the setup or the weights have their own codes;
    anything else that the building of the view refuses (a deity, a count, a pool, the pruning ...) is ``bad-view``. It is never a fault: the building of a view is made of the visitor's choices."""
    code = {"role": "bad-role", "setup": "bad-setup", "weights": "bad-weights"}.get(getattr(error, "part", ""), "bad-view")
    return RequestError(code, "weights" if code == "bad-weights" else None)


def _number(value: Any) -> int | float:
    fraction = Fraction(value)
    return int(fraction) if fraction.denominator == 1 else float(fraction)


def stats_of(breakdown: Any, reincarnations: int) -> dict[str, Any]:
    """What the answer for a player who has reincarnated says of the attributes (``statsBody`` of ``engine/scenario.js``): ``cap``, the cap of every attribute, and for each attribute in the evaluator's order
    (:data:`trioforge.model.formulas.ATTRIBUTES`) its ``totals`` and what it ``counts`` as (the whole number the game counts: the cap, and the whole of a fifth of what is past it).

    The three are the ones the game's window prints for the comparison with the cap: the total without the heroic points of the worn items (its "current" label is the total minus them), the cap without them (the cap label is
    the cap minus them) and what the total counts as under that cap, so ``counts`` is never above the cap but by the fifth of what the total is past it, and the line of the page ("Past it: STR 525 counts as 521") stays
    true. The heroic points are not in this line: they count in full on top of the cap (``cap = base + heroic``), which the rows of the kit and the totals of the page say."""
    totals = [breakdown.totals["attributes"][name] for name in fm.ATTRIBUTES]
    return {"cap": fm.stat_cap_at(reincarnations), "totals": [_number(total) for total in totals], "counted": [fm.effective_stat(total, reincarnations) for total in totals]}


def _numbers(rates: Mapping[str, Any]) -> dict[str, Any]:
    """The exchange rates as the numbers the browser gives (``toNumber`` of an exact change), the schools in a table of their own."""
    return {name: _numbers(rate) if isinstance(rate, Mapping) else float(rate) for name, rate in rates.items()}


def _can_be_on_together(buffset: Any, chosen: Sequence[int]) -> bool:
    """Whether the buffs ``chosen`` are a choice the evaluator takes: each an optional buff of the set (one that is always on is let be, as the evaluator lets it), no more than the set allows and no two that exclude each other."""
    fixed, optional = {buff.id for buff in buffset.always_on}, {buff.id for buff in buffset.optional}
    picked = {buff for buff in chosen if buff not in fixed}
    return picked <= optional and (buffset.cardinality is None or len(picked) <= buffset.cardinality) and not any(a in picked and b in picked for a, b in buffset.conflicts)


def _ident(item: ItemVec | None) -> str | None:
    return None if item is None else f"{item.key}@{item.tier}"


def _exact(value: Fraction) -> str:
    return f"{value.numerator}/{value.denominator}"


# ---- the Upgrade answers: the parts of a stream ----------------------------------------------------------------------------------


def _kit_idents(kit: Sequence[ItemVec | None] | None) -> list[str | None] | None:
    return None if kit is None else [_ident(item) for item in kit]


def _equip_body(solution: Any) -> dict[str, Any]:
    """What Equip now (and a set) says of its kit: the status, ``proven`` and the label as the browser says them, the exact value and its number, the kit, its buffs and the haste its value assumes."""
    has_kit = solution.kit is not None and solution.breakdown is not None
    proven, label = words_of(solution.status, has_kit)
    return {
        "status": solution.status, "proven": proven, "label": label, "F": _exact(solution.breakdown.F) if has_kit else None, "value": float(solution.breakdown.F) if has_kit else None,
        "kit": _kit_idents(solution.kit) if has_kit else None, "buffs": list(solution.buffs) if has_kit else [],
        "haste_assumed": int(solution.breakdown.totals["haste"]["counted"]) if has_kit else None,
    }  # fmt: skip


def _cost_of(records: Mapping[str, Mapping[str, Any]], item: ItemVec, kind: str, source_tier: int | None, tier_mode: Mapping[str, Any] | None) -> dict[str, int] | None:
    """What it takes to bring an acquired item to its tier (``costOf`` of ``engine/scenario.js``): from the owned copy it is made from (an upgrade), else from the tier it arrives at, with the difficulty of the tier
    mode ``arrives`` (4 for the others); null when the tier mode scores the item below the tier it arrives at, and when there is no tier mode. ``{exp, copies_at_arrival, potentials}``, and ``fragments`` for a step that ends at +11."""
    if tier_mode is None:
        return None
    record = records[item.key]
    difficulty = tier_mode["D"] if tier_mode["mode"] == "arrives" else tiers.MAX_DIFFICULTY
    start = source_tier if kind == "upgrade" else tiers.arrival_tier(record, difficulty)
    if start > item.tier:
        return None
    return tiers.cost_to_reach(record, start, item.tier, difficulty, top=max(tiers.MAX_TIER, item.tier))  # (the item is at a tier its world holds: it is made by at_tier, which refuses a tier above the top)


def _step_part(step: upgrade.Step, records: Mapping[str, Mapping[str, Any]], tier_mode: Mapping[str, Any] | None) -> dict[str, Any]:
    """A step of the farm path as a part of the stream: ``found`` and what the addition is and costs, the exact value after it and the gain (exact and as a number), the kit, the buffs and the haste, and how the solve ended."""
    if step.item is None:  # (not found in the time: it has none of the fields of a step, and the label of a solve that ran out of time with nothing)
        return {
            "type": "step", "index": step.index, "found": False, "ident": None, "kind": None, "source_tier": None, "cost": None, "F": None, "value": None, "gain": None, "gain_value": None,
            "kit": None, "buffs": [], "haste_assumed": step.haste_assumed, "status": "time_limit", "proven": False, "label": step.label,
        }  # fmt: skip
    return {
        "type": "step", "index": step.index, "found": True, "ident": _ident(step.item), "kind": step.kind, "source_tier": step.source_tier,
        "cost": _cost_of(records, step.item, step.kind, step.source_tier, tier_mode), "F": _exact(step.F), "value": float(step.F), "gain": _exact(step.gain), "gain_value": float(step.gain),
        "kit": _kit_idents(step.solution.kit), "buffs": list(step.solution.buffs), "haste_assumed": step.haste_assumed, "status": step.status, "proven": step.status != "time_limit", "label": step.label,
    }  # fmt: skip


def _set_part(found: upgrade.BestSet, baseline: Any, records: Mapping[str, Mapping[str, Any]], tier_mode: Mapping[str, Any] | None) -> dict[str, Any]:
    """The best set of ``k`` additions as a part: what to acquire (each with what it costs), the exact value and the gain, the kit, and the value of Equip now it is counted from. One that was not found has no value and the label
    "not found in time"."""
    has_value = found.F is not None
    proven, label = (found.status != "time_limit", found.label) if has_value else (False, LABEL_NO_INCUMBENT)
    status = found.status if has_value else "time_limit"
    return {
        "type": "set", "k": found.k,
        "acquired": [{"ident": _ident(a.item), "kind": a.kind, "source_tier": a.source_tier, "cost": _cost_of(records, a.item, a.kind, a.source_tier, tier_mode)} for a in found.acquisitions],
        "F": _exact(found.F) if has_value else None, "value": float(found.F) if has_value else None, "gain": _exact(found.gain) if has_value else None,
        "gain_value": float(found.gain) if has_value else None, "kit": _kit_idents(found.solution.kit) if has_value else None, "buffs": list(found.solution.buffs) if has_value else [],
        "status": status, "proven": proven, "label": label,
        "baseline": None if baseline is None or baseline.breakdown is None else {"F": _exact(baseline.breakdown.F), "value": float(baseline.breakdown.F)},
        "haste_assumed": found.haste_assumed,
    }  # fmt: skip


def _slots_part(rows: Sequence[upgrade.SlotRow], limit: int) -> dict[str, Any]:
    return {
        "type": "slots", "limit": limit,
        "rows": [
            {
                "place": row.place, "index": row.index, "current": _ident(row.current),
                "swaps": [
                    {"ident": _ident(swap.item), "delta": _exact(swap.delta), "delta_value": float(swap.delta), **({"below_haste": True} if swap.below_haste else {})}
                    for swap in row.swaps
                ],
            }
            for row in rows
        ],
    }  # fmt: skip


def upgrade_parts(
    mode: str, profile: Any, buffset: Any, setup: str | None, options: BuildOptions, owned: Mapping[ItemVec, int], candidates: Sequence[ItemVec], *, tier_mode: Mapping[str, Any] | None,
    records: Mapping[str, Mapping[str, Any]], steps: int | None = None, k: int | None = None, limit: int = 3, kit: Sequence[ItemVec | None] | None = None, kit_buffs: Sequence[int] | None = None,
    deadline: float | None = None, clock: Callable[[], float] = time.perf_counter, began: float | None = None,
) -> Iterator[dict[str, Any]]:
    """The parts of the Upgrade answers of a mode, as they are made: ``step`` 0 (Equip now), then the parts of the mode, then ``done``.

    * ``farm-path``: a ``step`` for each step of the path (``index`` 1 to ``steps``), each as soon as it is found;
    * ``best-sets``: one ``set`` of up to ``k`` additions;
    * ``every-slot``: one ``slots`` of the 22 places with their best ``limit`` swaps, for ``kit`` valued with the buffs ``kit_buffs`` (both None: Equip now's kit and buffs). A swap says ``"below_haste": true`` when
      the swapped kit counts less worn haste than the best haste the owned items can count, which the rule ``haste.wear_best`` holds Equip now to (the bar of Equip now's own solve, :func:`~trioforge.upgrade.equip_now_and_bar`):
      a swap that takes the haste item off can score higher than Equip now, and this says why. It is there only on a swap that is marked, so an answer for a build the rule does not hold (every level-50 answer) has no such field; a
      given ``kit`` is marked only if it meets the bar itself (:func:`~trioforge.upgrade.every_slot`).

    ``done`` is last, always: ``stopped`` says why the stream ended (``limit``, ``no-gain``, ``time`` or ``stopped`` for the path, ``finished`` for the others; ``time`` too when a mode's solve was stopped or the budget was
    gone), ``steps`` how many parts it had after Equip now, and ``elapsed_ms`` the time since ``began`` (a reading of ``clock``; now when None). The ``deadline`` (a reading of ``clock``) is for the whole of it: every solve is
    given what is left, and the solver's own time limit is the normal end. ``records`` hold the tier rule of every item an addition can name (by key), which its cost is made from. Everything is exact: ``F`` and ``gain`` are
    reduced ``"p/q"`` texts, ``value`` and ``gain_value`` their numbers. The plain solve is used, as the browser's: no tie stage."""
    began = clock() if began is None else began
    equip, equip_bar = upgrade.equip_now_and_bar(profile, owned, setup, buffset, options, canonical=False, deadline=deadline, clock=clock)
    yield {"type": "step", "index": 0, **_equip_body(equip)}
    proven = equip.status == "optimal" and equip.breakdown is not None
    count, reason = 0, "finished"
    if mode == "farm-path":
        reason = "time"
        if proven:
            path = upgrade.farm_steps(profile, owned, candidates, setup, buffset, steps if steps is not None else 8, options, canonical=False, baseline=equip, deadline=deadline, clock=clock)
            while True:
                try:
                    step = next(path)
                except StopIteration as stop:
                    reason = stop.value
                    break
                count += 1
                yield _step_part(step, records, tier_mode)
    elif mode == "best-sets":
        found = upgrade.best_sets(profile, owned, candidates, k if k is not None else 2, setup, buffset, options, canonical=False, baseline=equip if proven else None, deadline=deadline, clock=clock)
        count, reason = 1, "finished" if found.status == "optimal" else "time"
        yield _set_part(found, equip, records, tier_mode)
    else:
        if kit is None and (equip.kit is None or equip.breakdown is None):
            reason = "time"
        else:
            try:
                rows = upgrade.every_slot(
                    profile, equip if kit is None else kit, candidates, setup, buffset, options, buffs=equip.buffs if kit is None else kit_buffs, limit=limit, owned=owned, deadline=deadline, clock=clock,
                    bar=equip_bar,
                )
            except upgrade.OutOfTime:  # (the budget of the request is gone: no places are given, and the stream ends for want of time)
                reason = "time"
            else:
                count, reason = 1, "finished" if kit is not None or proven else "time"
                yield _slots_part(rows, limit)
    yield {"type": "done", "stopped": reason, "steps": count, "elapsed_ms": int((clock() - began) * 1000)}


# ---- the engine of a process ----------------------------------------------------------------------------------------------------


@dataclass
class _Shared:
    """What a process reads once: the catalog (as the builder writes it), the client tables and the rules."""

    path: Path
    root: Path
    document: dict[str, Any]
    tables: Any
    data_release: str
    rules_version: str
    level: int
    index: Mapping[str, Mapping[str, Any]]  # (every wearable item of the catalog by key: what a visitor may own)


class Engine:
    """The data of a process and the function that answers from it (see the module docstring). Cheap to make: the catalog and the tables are read when the first request needs them."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or Settings()
        self.engine_hash = compute_engine_hash(self.settings.tables_root)  # (worked out here, when the engine starts)
        self._lock = threading.RLock()
        self._shared: _Shared | None = None
        self._held: frozenset[str] | None = None
        self._contexts: OrderedDict[str, grid.Context] = OrderedDict()

    # -- the data --

    def _data(self) -> _Shared:
        with self._lock:
            if self._shared is None:
                if self.settings.tables_root:
                    root = Path(self.settings.tables_root)
                    path: Path | None = catalog_of_root(root, self.settings.catalog_path)  # (the rule the start check holds to a file: never the search that reaches the main checkout)
                else:
                    root = tables_module.REPO
                    path = Path(self.settings.catalog_path) if self.settings.catalog_path else grid.find_catalog(root)
                if path is None or not path.is_file():
                    raise DataError("the service has no catalog to answer from")
                tables = tables_module.load(root)
                document = grid.load_strict(path)
                if not isinstance(document, dict) or not isinstance(document.get("version"), str) or not isinstance(document.get("items"), list):
                    raise DataError("the catalog is not the one the builder writes")
                self._shared = _Shared(path, root, document, tables, f"data-{document['version']}", tables.rules.version, tables.rules.get("level.current"), upgrade.catalog_index(document["items"]))
            return self._shared

    def held(self) -> frozenset[str]:
        """The keys of the items that the held list keeps out of every kit (``rules/held.json``, until their numbers in the new expansion are real), worked out once for the engine. ``Settings.held_keys`` is the set as it is when it is
        given; else ``held_from`` ``list`` has it from the release check's own function (:func:`trioforge.data.heldset.held_items`: the held list of the root's ``rules/``, read with its ``derived/quests.json`` and
        client tables and the catalog of the engine, so the service and the release name the same items) and ``none`` is the empty set. It fails closed: a list that cannot be read is a :class:`DataError` in the words of the
        release check (a file that is missing, an item the catalog does not have ...), and so is a held item that the catalog gives at the level strict or wiki.

        That last is the claim that **a candidate is never a held item**: the candidates of Upgrade are the items the catalog gives at strict or wiki (:func:`trioforge.upgrade.mode_candidates`), and the release check holds
        every held item hidden or disputed there (``check_held_items_hidden``); an engine whose catalog does not hold to it does not start, so no addition (a step, a set or a swap) is ever a held item."""
        with self._lock:
            if self._held is None:
                self._held = self._worked_out_held()
            return self._held

    def _worked_out_held(self) -> frozenset[str]:
        if self.settings.held_keys is not None:
            return frozenset(self.settings.held_keys)
        if self.settings.held_from != "list":
            return frozenset()
        data = self._data()
        try:
            named = heldset.held_items(data.root / "rules", data.root / "derived", data.document)
        except heldset.HeldRefused as error:
            raise DataError(str(error)) from None
        open_to_candidates = sorted(item["key"] for item in data.document["items"] if item["key"] in named and (item.get("evidence") or {}).get("level") in schema.EVIDENCE)
        if open_to_candidates:
            shown = ", ".join(open_to_candidates[:3]) + (f", and {len(open_to_candidates) - 3} more" if len(open_to_candidates) > 3 else "")
            raise DataError(f"the held list names {len(open_to_candidates)} item{'' if len(open_to_candidates) == 1 else 's'} that the catalog gives at the level strict or wiki, which a candidate can be: {shown}")
        return frozenset(named)

    def versions(self) -> dict[str, str]:
        """``data_release``, ``rules_version``, ``engine_hash`` and ``highs``: what every answer says it was made under."""
        data = self._data()
        return {"data_release": data.data_release, "rules_version": data.rules_version, "engine_hash": self.engine_hash, "highs": _highs_version()}

    def meta(self) -> dict[str, Any]:
        """What ``GET /v1/meta`` says: the versions, the trios, the levels, the races and the builds the service answers for, and the limits of a request."""
        data = self._data()
        trios = ["-".join(code.lower() for code in codes) for codes in itertools.combinations(CLASS_CODES, 3)]
        races = [entry["code"] for entry in data.tables.races["races"] if entry["active"]]
        return {
            "versions": self.versions(), "trios": trios, "levels": [data.level], "races": races, "builds": list(roles.ROLES), "setups": list(weapons.SETUPS), "evidence": list(schema.EVIDENCE),
            "buffs": list(ALL_BUFF_SETS),
            "places": list(SLOT_INSTANCES), "wants": list(schema.KIT_WANTS),
            "limits": {
                "tier": rules_module.top_tier(data.tables.rules), "reincarnations": schema.MOST_REINCARNATIONS, "budget_ms": schema.MAX_BUDGET_MS, "weight_entries": schema.MAX_WEIGHT_ENTRIES, "body_bytes": schema.MAX_BODY_BYTES,
                "kit_places": schema.KIT_PLACES, "motes": schema.MAX_MOTES,
            },
        }  # fmt: skip

    def loaded_trios(self) -> list[str]:
        """The slugs of the trios in memory, the least recently used first."""
        with self._lock:
            return list(self._contexts)

    def top_tier(self) -> int:
        """The top tier of an item in the world the service answers for: the rule ``tier.top`` of its rules (:func:`trioforge.rules.top_tier`), the highest tier a request may name."""
        return rules_module.top_tier(self._data().tables.rules)

    def _trio(self, request: BestKitRequest | UpgradeRequest) -> tuple[str, ...]:
        """The class codes of the request's trio; a refusal for a trio or a level the data does not have (nothing is loaded)."""
        try:
            codes = grid.parse_trio(request.trio)
        except ValueError:
            raise RequestError("unknown-trio") from None
        if grid.trio_slug(codes) != request.trio:  # (the page's slug is the one in class order)
            raise RequestError("unknown-trio")
        if request.level != self._data().level:
            raise RequestError("unknown-level")
        return codes

    def _context(self, request: BestKitRequest | UpgradeRequest) -> grid.Context:
        """The context of the request's trio: from memory (and now the most recently used), or loaded."""
        codes = self._trio(request)
        data = self._data()
        with self._lock:
            found = self._contexts.get(request.trio)
            if found is None:
                config, _ = grid.load_inputs(codes, catalog_path=data.path, tables_root=data.root, canonical=False, document=data.document, tables=data.tables)
                found = grid.Context(config, buff_sets=grid.ALL_BUFFS, tables=data.tables)
                self._contexts[request.trio] = found
                while len(self._contexts) > max(1, self.settings.max_trios):
                    self._contexts.popitem(last=False)
            else:
                self._contexts.move_to_end(request.trio)
            return found

    def _races(self) -> set[str]:
        return {entry["code"] for entry in self._data().tables.races["races"] if entry["active"]}

    def validate(self, request: Any) -> Any:
        """The request (of the best kit, or of the Upgrade answers: a parsed document that names a ``mode`` is the second), if what only the data can tell is right (the release it expects, its trio, its level and its race): a
        refusal otherwise. Nothing of a trio is loaded, so this is cheap enough for the service to ask before it takes a place in the pool of workers for the request."""
        asked = self._either(request)
        self.check_release(asked)
        check_tiers(asked, self.top_tier())
        codes = self._trio(asked)
        if asked.race not in self._races():
            raise RequestError("bad-race")
        if asked.role not in roles.roles_for(codes, bow=None):  # (the builds the trio can have, before any pool is in question: no trio is loaded to say so; the Archer build still needs a bow in the pool, which a worker says)
            raise RequestError("bad-role")
        return asked

    @staticmethod
    def _either(request: Any) -> Any:
        if isinstance(request, (BestKitRequest, UpgradeRequest, KitRequest)):
            return request
        return schema.parse_upgrade_request(request) if isinstance(request, dict) and "mode" in request else schema.parse_request(request)

    # -- the kit of a visitor --

    def _kit_view(self, asked: KitRequest) -> tuple[grid.Context, Any, Any]:
        """``(context, profile, buffset)`` of the view of a kit request: the profile of the race in its role under the request's weights (the value of a kit reads its setup from the kit's hands, so none is checked for it)."""
        ctx = self._context(asked)
        weights = asked.weights
        try:
            profile = ctx.view_profile(
                asked.race, asked.role, asked.buffs, asked.evidence, asked.setup, deity=asked.deity, reincarnations=asked.reincarnations, reincarnations_55=asked.reincarnations_55,
                multipliers=None if weights is None else dict(weights.multipliers), custom=None if weights is None else dict(weights.custom), regen_T=None if weights is None else weights.regen_t,
            )  # fmt: skip
        except ValueError as error:
            raise _refusal_of(error) from None
        return ctx, profile, ctx.buffsets[asked.buffs]

    def _kit_items(self, asked: KitRequest, ctx: grid.Context) -> list[ItemVec | None]:
        """The items of the kit's 22 places at their tiers, made from the catalog's whole index: None for an empty place and for a key the catalog has not (an item the item table lacks)."""
        index, made = self._data().index, {}
        for name in asked.kit:
            if name is not None and name not in made:
                key, _, tier = name.rpartition("@")
                made[name] = None if key not in index else at_tier(dict(index[key]), int(tier), ctx.rules)
        return [None if name is None else made[name] for name in asked.kit]

    def _kit_taken_as_it_is(self, asked: KitRequest, ctx: grid.Context) -> list[ItemVec | None]:
        """The kit as the page shows it (its best buffs, its rates, its order of motes): every item is worn where it is put, and an item the catalog has not is a refusal."""
        items = self._kit_items(asked, ctx)
        if any(name is not None and item is None for name, item in zip(asked.kit, items, strict=True)):
            raise RequestError("unknown-item", "kit", "An item of the kit is not in the item table.")
        held = self.held()
        if any(name is not None and name.rpartition("@")[0] in held for name in asked.kit):  # (the kits the page shows are never built of a held item)
            raise RequestError("bad-kit", "kit", HELD_KIT_WORDS)
        return items

    def kit(self, request: Any) -> dict[str, Any]:
        """The answer to a request for the value of a kit (a parsed JSON object, or a :class:`~trioforge.service.schema.KitRequest`) by its ``want``: ``value`` (the kit as a link carries it: its setup read from its hands,
        what is left out and why, the best buffs, the haste it counts), ``best_buffs`` or ``rates`` (the kit as the page shows it, under the view's setup and weights). See the module docstring. Raises
        :class:`~trioforge.service.schema.RequestError`. ``F`` is the exact value as a reduced ``p/q`` and ``value`` its number; ``exact`` says of the search for the buffs whether it finished (it is about ``F`` alone); the
        ``rates`` are numbers (floats: the browser's ``toNumber`` of an exact change), as are the ``value`` and the ``gain_value`` of a mote step."""
        begun = time.perf_counter()
        asked = self.validate(self._kit_request(request, False))
        ctx, profile, buffset = self._kit_view(asked)
        procs = ctx.options.procs
        body: dict[str, Any]
        if asked.want == "value":
            items = self._kit_items(asked, ctx)
            places = [(at, item) for at, (name, item) in enumerate(zip(asked.kit, items, strict=True)) if name is not None]
            offers = asked.made_for == "ranged" and ctx.offers_bow(asked.race, asked.evidence)
            found = kitvalue.value_kit(profile, buffset, places, procs=procs, made_for=asked.made_for, offers_bow=offers, held=self.held())
            body = {
                "F": _exact(found.F), "value": float(found.F), "buffs": list(found.buffs), "counted": found.counted,
                "left": [{"index": at, "place": SLOT_INSTANCES[at], "reason": reason} for at, reason in found.left],
                "setup": found.setup, "haste_assumed": found.haste_assumed, "exact": found.exact, "evaluations": found.evaluations, "named": found.named,
            }  # fmt: skip
        elif asked.want == "best_buffs":
            searched = kitvalue.best_buffs(profile, self._kit_taken_as_it_is(asked, ctx), asked.setup, buffset, procs=procs)
            body = {"F": _exact(searched.F), "value": float(searched.F), "buffs": list(searched.chosen), "exact": searched.exact}
        else:
            rated = kitvalue.rates_of(profile, self._kit_taken_as_it_is(asked, ctx), asked.setup, buffset, procs=procs)
            body = {"F": _exact(rated.F), "value": float(rated.F), "exact": rated.exact, "rates": None if rated.rates is None else _numbers(rated.rates)}
        return {"versions": self.versions(), "want": asked.want, **body, "elapsed_ms": int((time.perf_counter() - begun) * 1000)}

    def motes(self, request: Any) -> dict[str, Any]:
        """The order in which to spend void-touched motes on a kit as the page shows it (:func:`trioforge.motes.mote_order`), for a request that has no ``want`` (a parsed JSON object, or a
        :class:`~trioforge.service.schema.KitRequest` of the want ``motes``): the buffs held fixed are the request's ``chosen`` (and then ``exact`` is None), or the best ones of the kit, searched out first
        (and then ``exact`` says whether they are the best). The kit is fixed (the same items in the same places, only the tiers change) and the order is greedy: see :mod:`trioforge.motes`."""
        begun = time.perf_counter()
        asked = self.validate(self._kit_request(request, True))
        ctx, profile, buffset = self._kit_view(asked)
        items = self._kit_taken_as_it_is(asked, ctx)
        procs = ctx.options.procs
        searched = None
        chosen = asked.chosen
        if chosen is None:
            searched = kitvalue.best_buffs(profile, items, asked.setup, buffset, procs=procs)
            chosen = searched.chosen
        elif not _can_be_on_together(buffset, chosen):
            raise RequestError("bad-chosen", "chosen")
        order = mote_order(profile, items, self._data().index, ctx.rules, asked.setup, buffset, chosen, asked.motes, procs=procs)
        steps = [
            {
                "line": step.index, "index": step.place, "place": SLOT_INSTANCES[step.place], "key": step.key, "from": step.from_tier, "to": step.to_tier, "motes": step.motes, "spent": step.spent,
                "gain": _exact(step.gain), "gain_value": float(step.gain), "F": _exact(step.F), "value": float(step.F), "moved": [[name, _exact(change)] for name, change in step.moved],
            }
            for step in order.steps
        ]  # fmt: skip
        return {
            "versions": self.versions(), "want": "motes", "buffs": list(chosen), "exact": None if searched is None else searched.exact, "start": _exact(order.start), "start_value": float(order.start),
            "steps": steps, "ending": order.ending, "left": order.left, "spent": order.spent, "next_run": order.next_run, "elapsed_ms": int((time.perf_counter() - begun) * 1000),
        }  # fmt: skip

    # -- the request --

    @staticmethod
    def _request(request: Any) -> BestKitRequest:
        return request if isinstance(request, BestKitRequest) else schema.parse_request(request)

    @staticmethod
    def _kit_request(request: Any, motes: bool) -> KitRequest:
        return request if isinstance(request, KitRequest) else schema.parse_kit_request(request, motes=motes)

    def key_for(self, request: Any) -> str:
        """The store key of a request (:func:`trioforge.service.schema.store_key`): what identifies its kit, made without solving anything."""
        return schema.store_key(self._request(request), self.versions())

    def check_release(self, request: Any) -> None:
        """``release-changed`` when the request expects a data release that is not the one the service has."""
        asked = self._either(request).expect_release
        if asked is not None and asked != self._data().data_release:
            raise RequestError("release-changed")

    def timeout_answer(self, request: Any, elapsed_ms: int) -> dict[str, Any]:
        """The answer of a request whose worker did not answer in time: no kit, ``proven: false`` and the label "not found in time", as a solve that ran out of time with none says it."""
        asked = self._request(request)
        return self._answer(asked, Outcome("time_limit", *words_of("time_limit", False), None, None, (), None), elapsed_ms)

    def _answer(self, request: BestKitRequest, outcome: Outcome, elapsed_ms: int, ctx: grid.Context | None = None, view: grid.View | None = None) -> dict[str, Any]:
        versions = self.versions()
        totals = stats = None
        if outcome.kit is not None and ctx is not None and view is not None:
            buff_totals = eval_buff_totals(view.buffset.totals(outcome.buffs))
            vector = grid.totals_vector(ctx.trio, ctx.config.level, ctx.tables, view.profile.bands, outcome.kit, buff_totals, outcome.breakdown, view.profile.nd_pct)
            totals = dict(zip(shards.TOTALS_KEYS, vector, strict=True))
            stats = stats_of(outcome.breakdown, reincarnation_module.count_of(request.reincarnations, request.reincarnations_55)) if request.reincarnations or request.reincarnations_55 else None
        answer = Answer(
            versions=versions, key=schema.store_key(request, versions), status=outcome.status, proven=outcome.proven, label=outcome.label, setup=request.setup,
            F=None if outcome.F is None else _exact(outcome.F), value=None if outcome.F is None else float(outcome.F),
            kit=None if outcome.kit is None else tuple(_ident(item) for item in outcome.kit), buffs=outcome.buffs, haste_assumed=outcome.haste_assumed,
            totals=totals, stats=stats, elapsed_ms=elapsed_ms,
        )  # fmt: skip
        return answer.to_dict()

    def best_kit(self, request: Any) -> dict[str, Any]:
        """The answer to a request (a parsed JSON object, or a :class:`~trioforge.service.schema.BestKitRequest`): see the module docstring. Raises :class:`~trioforge.service.schema.RequestError`."""
        begun = time.perf_counter()
        asked = self.validate(request)
        ctx = self._context(asked)
        started = time.perf_counter()  # (the budget is for the view: the pool, its pruning, the model and the solve, not for reading the data of a trio)
        weights = asked.weights
        try:
            view = ctx.view(
                asked.race, asked.role, asked.buffs, asked.evidence, asked.tier, asked.setup, deity=asked.deity, reincarnations=asked.reincarnations, reincarnations_55=asked.reincarnations_55, backstab=asked.backstab,
                multipliers=None if weights is None else dict(weights.multipliers), custom=None if weights is None else dict(weights.custom), regen_T=None if weights is None else weights.regen_t,
            )  # fmt: skip
        except ValueError as error:  # (a ViewError is told by where it was raised; any other ValueError of the building of the view is a refusal too, and never a 500)
            raise _refusal_of(error) from None
        outcome = solve_view(view.profile, view.pruned, asked.setup, view.buffset, view.options, budget_ms=asked.budget_ms, started=started)
        return self._answer(asked, outcome, int((time.perf_counter() - begun) * 1000), ctx, view)



    def upgrade(self, request: Any) -> Iterator[dict[str, Any]]:
        """The parts of the Upgrade answers a request asks for (a parsed JSON object that names a ``mode``, or a :class:`~trioforge.service.schema.UpgradeRequest`), as they are made: see :func:`upgrade_parts`. The first part
        also carries the ``versions`` the stream is made under. A refusal (:class:`~trioforge.service.schema.RequestError`) is raised when the first part is asked for, before any is made. The budget counts from the moment the
        data of the trio is in; what the profile, the owned items and the candidates take comes off it."""
        begun = time.perf_counter()
        asked = self.validate(request)
        if not isinstance(asked, UpgradeRequest):
            raise RequestError("bad-mode")
        ctx = self._context(asked)
        started = time.perf_counter()
        weights = asked.weights
        try:
            profile = ctx.view_profile(
                asked.race, asked.role, asked.buffs, asked.evidence, asked.setup, deity=asked.deity, reincarnations=asked.reincarnations, reincarnations_55=asked.reincarnations_55,
                multipliers=None if weights is None else dict(weights.multipliers), custom=None if weights is None else dict(weights.custom), regen_T=None if weights is None else weights.regen_t,
            )  # fmt: skip
        except ValueError as error:
            raise _refusal_of(error) from None
        data = self._data()
        buffset = ctx.buffsets[asked.buffs]
        try:
            owned = upgrade.owned_set(data.index, asked.owned, ctx.rules)
        except upgrade.UnknownItem as error:
            raise RequestError("unknown-item", "owned", f"An owned item (entry {error.position}) is not in the item table.") from None
        held = self.held()
        left_out = list(dict.fromkeys(key for key in (name.rpartition("@")[0] for name, _ in asked.owned) if key in held))
        if left_out:  # (an owned item that the held list holds is no item of the visitor's for any solve: Equip now, the farm path, the sets and Every slot all start from the owned items)
            owned = {item: count for item, count in owned.items() if item.key not in held}
        kit = None
        if asked.kit is not None:
            if any(name is not None and name.rpartition("@")[0] in held for name in asked.kit):  # (a kit wears what is owned, and a held item is not)
                raise RequestError("bad-kit", "kit", HELD_KIT_WORDS)
            if not _can_be_on_together(buffset, asked.kit_buffs or ()):  # (ids the buff set lacks, buffs that exclude each other, more buffs than the set allows)
                raise RequestError("bad-kit", "buffs")
            made: dict[str, ItemVec] = {}  # (every item of the kit is owned, as the request was read, and every owned item is in the index: it was found above)
            for name in asked.kit:
                if name is not None and name not in made:
                    record = dict(data.index[name.rpartition("@")[0]])
                    made[name] = at_tier(record, 0 if record.get("tier_rule") == "never" else int(name.rpartition("@")[2]), ctx.rules)  # (an item that cannot be upgraded is owned, and so worn, at +0: the item `owned_set` made)
            kit = [None if name is None else made[name] for name in asked.kit]
            wears: dict[ItemVec, int] = {}
            for item in kit:
                if item is not None:
                    wears[item] = wears.get(item, 0) + 1
            if any(times > owned.get(item, 0) for item, times in wears.items()):  # (what the request's idents say is held to the items they make, as the owned set made them: an item that cannot be upgraded is at +0 in both)
                raise RequestError("bad-kit", "kit")
        candidates = upgrade.mode_candidates(ctx.config.items, ctx.config.levels, asked.evidence, asked.tier_mode, ctx.rules)
        if asked.setup == "ranged":  # (the bow setup puts a bow in the range place: with none owned there is no Equip now to answer)
            usable = upgrade.usable_by(profile)
            if not any(weapons.is_bow(item) and usable(item) for item in owned):
                raise RequestError("no-bow")
        parts = upgrade_parts(
            asked.mode, profile, buffset, asked.setup, ctx.options, owned, candidates, tier_mode=asked.tier_mode, records=data.index, steps=asked.steps, k=asked.k, limit=asked.limit, kit=kit,
            kit_buffs=asked.kit_buffs, deadline=started + asked.budget_ms / 1000, began=begun,
        )  # fmt: skip
        first = next(parts)
        yield {
            "type": first["type"], "index": first["index"], "versions": self.versions(), **{name: value for name, value in first.items() if name not in ("type", "index")},
            **({schema.HELD_FIELD: left_out} if left_out else {}),
        }  # fmt: skip
        for part in parts:
            if asked.kit is not None and part["type"] == "slots":  # (the answer names the kit as the request wrote it: an item that cannot be upgraded is at +0 in the model, whatever tier the request said)
                part = {**part, "rows": [{**row, "current": asked.kit[row["index"]]} for row in part["rows"]]}
            yield part


# ---- the process of a pool ------------------------------------------------------------------------------------------------------

_DEFAULT: Engine | None = None
_WORKER: Engine | None = None


def count_from_env(name: str, default: int) -> int:
    """A count from the environment: the variable ``name`` if it is ASCII digits that make a whole number above nothing, else ``default`` (``str.isdigit`` is true of signs that ``int`` refuses and of digits of other
    scripts that it takes: neither is a count)."""
    text = os.environ.get(name, "")
    return int(text) if text.isascii() and text.isdigit() and int(text) > 0 else default


def best_kit(request: Any, engine: Engine | None = None) -> dict[str, Any]:
    """:meth:`Engine.best_kit` of ``engine``, or of the engine of this process (made from the environment on first use: ``$TRIOFORGE_CATALOG``, and ``$TRIOFORGE_SERVICE_TRIOS`` for the limit of trios in memory)."""
    global _DEFAULT
    if engine is None:
        if _DEFAULT is None:
            _DEFAULT = Engine(Settings(max_trios=count_from_env("TRIOFORGE_SERVICE_TRIOS", DEFAULT_TRIOS)))
        engine = _DEFAULT
    return engine.best_kit(request)


def init_worker(settings: Settings) -> None:
    """The initializer of a worker process: its engine, with the catalog and the tables read (so that the first request does not wait for them)."""
    global _WORKER
    _WORKER = Engine(settings)
    _WORKER._data()


def run_job(job: Mapping[str, Any]) -> dict[str, Any]:
    """What a worker does with a job ``{"request": a parsed request, "engine_hash": the hash of the engine that sent it}``: ``{"ok": True, "answer": ...}``, or ``{"ok": False, "code", "message"}`` for a refusal and for a
    fault. It never raises, and what it logs is the kind of fault and never the request. A worker whose code is not the sender's (a file was changed under a running service) refuses everything: a store key must not
    name code that did not make the answer."""
    try:
        engine = _WORKER
        if engine is None:
            raise DataError("the worker has no engine (init_worker was not called)")
        if job.get("engine_hash") != engine.engine_hash:
            raise DataError("the worker runs other code than the service that sent the job")
        if job.get("kind") == "upgrade":
            return _upgrade_job(engine, job["request"])  # (a generator: the pool sends each part as it is made)
        if job.get("kind") == "kit":
            return {"ok": True, "answer": engine.kit(job["request"])}
        if job.get("kind") == "motes":
            return {"ok": True, "answer": engine.motes(job["request"])}
        return {"ok": True, "answer": engine.best_kit(job["request"])}
    except RequestError as refusal:
        return {"ok": False, "code": refusal.code, "message": refusal.message, "field": refusal.field}
    except Exception as error:  # noqa: BLE001 - a worker reports; the service decides
        log.error("a worker failed: %s", type(error).__name__)
        return {"ok": False, "code": "internal", "message": schema.WORDS["internal"]}


def _upgrade_job(engine: Engine, document: Any) -> Iterator[dict[str, Any]]:
    """The job of an Upgrade request in a worker: the parts of :meth:`Engine.upgrade`, then its answer ``{"ok": True}``. A refusal before the first part is the answer ``{"ok": False, "code", "message", "field"}``; a fault
    before it is ``internal``; a fault after some parts ends the stream with a ``done`` that says ``error`` (so that ``done`` is always last) and names nothing of the request."""
    sent = 0
    try:
        for part in engine.upgrade(document):
            sent += 1
            yield part
    except RequestError as refusal:
        if sent == 0:
            return {"ok": False, "code": refusal.code, "message": refusal.message, "field": refusal.field}
        log.error("a refusal came after the first part of a stream")
    except Exception as error:  # noqa: BLE001 - a worker reports; the service decides
        log.error("a worker failed: %s", type(error).__name__)
        if sent == 0:
            return {"ok": False, "code": "internal", "message": schema.WORDS["internal"]}
    else:
        return {"ok": True}
    yield {"type": "done", "stopped": "error", "steps": max(sent - 1, 0), "elapsed_ms": 0, "error": {"code": "internal", "message": schema.WORDS["internal"]}}
    return {"ok": True}
