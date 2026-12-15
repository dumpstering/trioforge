"""The scenario grid, the pool of a trio and the work of one chunk.

The grid
========

A scenario is ``(race, role, tier, evidence, buffs, setup)`` for one trio at the current level. :func:`scenarios` lists
them in a fixed order: evidence (``strict``, ``wiki``), buffs (``own``, ``group``), the roles the trio is offered
(:func:`trioforge.model.roles.roles_for`), each role's weapon setups
(:func:`trioforge.model.weapons.setups_for`), tiers 0 to the top tier of the world (:func:`tiers_of`: 10, or 11 where the rules say so) and the playable races. A combination a role does not play
(Melee with a shield, say) is never in the list, so it can never be offered.

The weapon setups follow the solve pool of each evidence level: the shield setup is in the grid of a level only when the
pool of that level has a shield that a class of the trio can wear (:func:`shield_pool`), and the bow setup (``ranged``) only when
it has a bow that a class of the trio may equip (:func:`bow_pool`; both are in :func:`setup_pool`), and so the Ranged role, which is nothing
but the bow setup, is in the grid of a level where the pool has a bow and has no scenario where it has none (it is a role of the trio when the wiki pool has
a bow: the roles are the same at every level, and a level with no bow has no rows of it); with no pool to read a shield is assumed and a bow is not. The strict pool is a part of the
wiki pool, so the wiki level can have the setup where the strict level has not (a strict pool that is empty, or holds no
shield, as it does until such a shield has been seen in game), and a strict view is never solved with an empty off hand.
For PAL/MNK/BER with a shield in both pools that is 16 races x 5 build-setup pairs (Tank 1h-shield, 2h and dw; Melee damage 2h and dw) x 11 tiers (a world of ten tiers; 12 where the top is +11) x 2 evidence x 2 buffs = 3,520
scenarios; with no shield in the strict pool the strict level has 4 pairs, not 5, and the grid 3,168.

A **chunk** is the work of one view: all the races of one ``(evidence, buffs, role, setup, tier)``. The pool and the weapon
setup are the same for every race of a view, but the pruning is not quite: it leaves out an item that the race of the profile
cannot wear, and an item that only some races wear can drop another item that the others have to keep. So a chunk prunes
once for each **set of race-only items a race can wear** (:func:`solve_chunk`): the races that wear the same ones share a pool.

The pool
========

:func:`select_items` takes the catalog's items and keeps, for one trio, the wearable ones that can be in a best-in-slot
kit: evidence level ``strict`` or ``wiki``, not temporary or taken by a quest on hand-in (``not-for-bis``), listing a slot
the model has, and wearable by a class of the trio. Deity-locked items stay in the list (flagged by their ``deity``)
because runner-ups show them with a badge; the solve pools leave them out (:meth:`Context.pool`). The strict level is the
catalog's own plus the private seen flags: a seen item is strict unless a patch or research removal hides it (the same
rule as :func:`trioforge.data.evidence.classify`).

The work of a chunk
===================

:class:`Context` is built once per process: the tables, the two resolved buff sets (the trio's own buffs; own plus the
13 group buffs), the item vectors at each tier. :func:`solve_chunk` builds a profile, a model and a canonical solve for
each race and **checks every answer** before it is kept: the kit must be legal (:func:`check_kit`: slots, classes, races,
deity, Lore, the hand rules of the setup, a two-hander with an empty off hand) and its value, recomputed by the exact
evaluator from the item keys, must be the solver's value, and **the model's own objective for the kit must be that value too,
in both directions** within the solver's exactness tolerance (the solver itself refuses only a model that overstates a kit,
so a model that understated its optimum would pass without this). A failure is an
:class:`~trioforge.solver.solve.ExactnessError` or a :class:`ScenarioError`, and the run stops. Time limits are never used:
every solve is called with the model alone. The builder options of every model and of the pruning are one object
(:func:`build_options` of the rules of the run, with the table of procs of the trio added: :attr:`Context.options`). The shards record the solver settings (:func:`solver_info`) and the builder options that
:func:`build_info` gives, which are ``any_rule`` and ``haste_assumed`` and, only when the rule ``haste.wear_best`` holds the kit of a build to the highest worn haste, ``wear_best_haste`` (the builds it holds): the table of procs is **not** in ``build_info``. Its effect is recorded per scenario, under ``procs`` (below). The
fingerprint of the chunk files holds the builder options and the solver settings, and what the table is made from (the catalog, the rules file, the spell file and the code of the chunks, the
effects code among it), so a change of any of them redoes the chunks.

**Procs.** The weapon term counts the proc of each hand that swings (:mod:`trioforge.model.procs`). The table of a trio (:func:`proc_table`) is made when the inputs are read, from the
effects of the wiki-level items of the public catalog (never from the seen flags) and the client's spell text, by the rules ``effects.proc_*``
(:mod:`trioforge.effects.score`); the effects code is hashed into the fingerprint of the chunks with the model and the solver, and so is the spell file. A row of a chunk
lists the procs its kit counts under ``procs`` (``[hand, effect name, donor key, "n" or "h", value]``) when any does, from the evaluator's own valuation of the kit, the one the value
check of the row uses.

Pruning is trusted only as far as it is checked, and two checks look for a loss of value. Each chunk **audits one race**,
chosen by a rotation that visits every race over the chunks of a run (:func:`audit_race`): the race is solved again with the
whole pool, no pruning, and must come out at the very value the pruned solve found. And :func:`runnerup_chunk` values every
swap of an item that anyone can wear, which can never beat the best kit: a swap that does is a **violation** and stops the
run (an item the pruning wrongly dropped, say, is such a swap).

The tie stage may keep the first stage's kit (``Solution.tie_stage`` is ``"kept-first"``: the second stage's kit was worth
less by the exact evaluator, so the proven optimum stands). That is no failure: the row says so (``"tie"``), the shard counts
such rows in ``solver.kept_first`` and the run lists the count in its notes. A canonical run whose solver reports no tie stage
at all is refused.

A **profile** is made with the solve pool of its evidence level (``make_profile(items=...)``), so that its weapon setups follow
the pool: the shield setup is there only if the pool has a shield the race can wear. The model leaves out an item whose race
list excludes the race, and so do the runner-ups and :func:`check_kit`.

:func:`runnerup_chunk` computes the runner-ups of a view: for every one of the 22 places of the kit, the items that could
stand there instead, **the rest of the kit held fixed**, each swap valued by the exact evaluator
(:func:`trioforge.model.formulas.evaluate`). A place keeps the three best swaps of items that anyone can wear and at most
one swap of a deity-locked item, which is kept only when it beats the best of the three. The candidates come from the whole
pool of the default evidence level plus its deity-locked items, never from the pruned pool: pruning is exact only for the
optimum.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import math
import os
import re
import subprocess
import time
import traceback
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple

import highspy

from trioforge import rules as rules_module
from trioforge.classes import CLASS_CODES
from trioforge.data import races as races_module
from trioforge.data.jsonio import load_strict
from trioforge.model import formulas as fm
from trioforge.model import procs as procs_module
from trioforge.model import tables as tables_module
from trioforge.model import weapons as wp
from trioforge.model.buffs import ALL_BUFF_SETS, keyed_buffsets
from trioforge.model.items import SLOT_GROUPS, SLOT_INSTANCES, ItemVec, at_tier
from trioforge.model.profile import Profile, make_profile, with_weights
from trioforge.model.roles import ROLES, roles_for, weapon_factor
from trioforge.precompute import shards
from trioforge.solver import _highs
from trioforge.solver import solve as solver_solve
from trioforge.solver.haste import solve_scenario
from trioforge.solver.model import BuildOptions, eval_buff_totals, held_to_best_haste
from trioforge.solver.prune import prune
from trioforge.solver.solve import ExactnessError
from trioforge.sources.client_spells import known_spells

__all__ = [
    "ALL_BUFFS",
    "BUFFS",
    "EVIDENCE",
    "TIERS",
    "ChunkKey",
    "Config",
    "Context",
    "Meta",
    "RobustScenario",
    "RunnerupInput",
    "Scenario",
    "ScenarioError",
    "Selection",
    "View",
    "ViewError",
    "audit_race",
    "check_kit",
    "chunk_key",
    "code_files",
    "chunks",
    "build_info",
    "build_options",
    "creation_legal",
    "find_catalog",
    "init_worker",
    "load_inputs",
    "parse_trio",
    "pool_dicts",
    "race_order",
    "robust_scenario",
    "run_order",
    "run_task",
    "runnerup_chunk",
    "scenarios",
    "bow_pool",
    "select_items",
    "setup_pool",
    "shield_pool",
    "solve_chunk",
    "solver_info",
    "tiers_of",
    "totals_vector",
    "trio_slug",
]

EVIDENCE = ("strict", "wiki")
BUFFS = ("own", "group")
#: the eight buff sets a view can name: the four of :data:`trioforge.model.buffs.BUFF_SETS` and the twin of each that keeps the haste of the spells (the precompute makes :data:`BUFFS` alone)
ALL_BUFFS = ALL_BUFF_SETS
TIERS = tuple(range(11))  # the tiers of a world whose rules do not say (the frozen level-50 one): the grid of a world takes its own, :func:`tiers_of`
CODE_VERSION = 1  # bump when the format of a chunk changes: every finished chunk is then redone
#: the source whose content decides what a chunk holds (the model, the solver, this module and what they read: the buff engine
#: reads ``LIMIT_SPA`` from the client spells, the tables the race table): a change in any of it redoes the chunks, so a fixed
#: solver never serves answers of the old one. Line endings do not count. A test follows the imports of these files and fails
#: for a module that is neither here nor explained there.
CODE_DIRS = ("model", "solver", "effects")
CODE_FILES = ("rules.py", "classes.py", "precompute/grid.py", "sources/client_spells.py", "data/races.py")
#: the slots of an item that the model has a place for (``ANY`` is a place, never a slot of an item)
WEARABLE_SLOTS = frozenset(name for name, _ in SLOT_GROUPS)
HANDS = ("PRIMARY", "SECONDARY")
WEAPON_PLACES = (*HANDS, "RANGE")  # the places the weapon rules of a setup are asked about: the hands, and the range place for the bow setup
SECONDARY_INDEX = SLOT_INSTANCES.index("SECONDARY")
REMOVAL_CODES = frozenset({"removed-by-patch", "removed-by-research"})
RUNNER_UPS = 3  # swaps kept for each place among the items that anyone can wear
DEITY_RUNNER_UPS = 1  # and the locked swaps kept besides them
EXACT_TOLERANCE = 1e-9  # relative: the re-check of a kit's value


class ScenarioError(RuntimeError):
    """A scenario's answer failed a check (not optimal, an illegal kit, a tie stage that did not finish)."""


# ---- trios and races ---------------------------------------------------------------------------------------------------


def parse_trio(trio: str | Iterable[str]) -> tuple[str, ...]:
    """Three class codes in class-id order from ``"pal-mnk-ber"`` (any case and order) or a sequence of codes.

    Raises ``ValueError`` for anything that is not three different classes."""
    parts = trio.upper().split("-") if isinstance(trio, str) else [str(code).upper() for code in trio]
    if len(parts) != 3 or len(set(parts)) != 3 or any(code not in CLASS_CODES for code in parts):
        raise ValueError(f"a trio is three different class codes from {' '.join(CLASS_CODES)}, joined by '-': not {trio!r}")
    return tuple(sorted(parts, key=CLASS_CODES.index))


def trio_slug(trio: Sequence[str]) -> str:
    """``"pal-mnk-ber"`` for ``("PAL", "MNK", "BER")``: the folder, the page and the URL of a trio."""
    return "-".join(code.lower() for code in trio)


def creation_legal(race: str, trio: Sequence[str], tables: Any) -> bool:
    """Whether ``race`` can start a character of ``trio``: a race limits only the first class, so one class of the trio
    must be among the race's primaries. A disputed primary (Kerran Druid) does not count."""
    primaries = races_module.legal_primaries(race, data=tables.races)
    return any(code in primaries for code in trio)


def race_order(trio: Sequence[str], tables: Any) -> list[tuple[str, bool]]:
    """``[(race, creation_legal)]`` of the playable races: the legal ones first, each group in the table's order."""
    codes = [entry["code"] for entry in tables.races["races"] if entry["active"]]
    legal = [(code, True) for code in codes if creation_legal(code, trio, tables)]
    return legal + [(code, False) for code in codes if not creation_legal(code, trio, tables)]


# ---- the grid ---------------------------------------------------------------------------------------------------------


class Scenario(NamedTuple):
    race: str
    role: str
    tier: int
    evidence: str
    buffs: str
    setup: str


class ChunkKey(NamedTuple):
    """One view: every race of it is solved in one chunk."""

    evidence: str
    buffs: str
    role: str
    setup: str
    tier: int


def chunk_key(scenario: Scenario) -> ChunkKey:
    return ChunkKey(scenario.evidence, scenario.buffs, scenario.role, scenario.setup, scenario.tier)


def tiers_of(rules: Any) -> tuple[int, ...]:
    """Every tier of the world of ``rules``: 0 to its top tier (:func:`trioforge.rules.top_tier`)."""
    return tuple(range(rules_module.top_tier(rules) + 1))


def _pick(name: str, wanted: Iterable[Any] | None, allowed: Sequence[Any]) -> list[Any]:
    """The members of ``allowed`` named in ``wanted``, in the order of ``allowed``; ``ValueError`` for an unknown one."""
    if wanted is None:
        return list(allowed)
    wanted = list(wanted)
    for value in wanted:
        if value not in allowed or isinstance(value, bool):
            raise ValueError(f"unknown {name} {value!r}; use one of {', '.join(map(str, allowed))}")
    return [value for value in allowed if value in wanted]


def scenarios(
    trio: Sequence[str], tables: Any, rules: Any, *, races: Iterable[str] | None = None, roles: Iterable[str] | None = None,
    tiers: Iterable[int] | None = None, evidence: Iterable[str] | None = None, buffs: Iterable[str] | None = None,
    items: Iterable[ItemVec] | Mapping[str, Iterable[ItemVec]] | None = None,
) -> list[Scenario]:
    """Every scenario of ``trio`` at the current level, in the fixed order of the module docstring.

    The keyword arguments narrow the grid (a test or a quick look); a value that does not exist, or a role the trio is
    not offered, is a ``ValueError``. The order does not depend on the order of the arguments. ``items`` are the solve
    pools, as item vectors, that decide whether the shield setup and the bow setup are in the grid: the first is there only if the pool has a shield
    that a class of the trio can wear (:func:`trioforge.model.weapons.shield_available`), the second only if it has a bow that a class of the trio may equip
    (:func:`trioforge.model.weapons.bow_available`; the pool the precompute gives is :func:`setup_pool`). A mapping gives the pool of
    each evidence level (``{"strict": [...], "wiki": [...]}``; a level that is asked for and has no entry is a
    ``ValueError``), a list gives one pool to every level, and None assumes a shield, which is the grid of the design
    (3,300 scenarios for PAL/MNK/BER)."""
    codes = parse_trio(trio)
    level = rules.get("level.current")
    all_races = [entry["code"] for entry in tables.races["races"] if entry["active"]]
    chosen_races = _pick("race", races, all_races)
    chosen_tiers = _pick("tier", tiers, tiers_of(rules))
    chosen_evidence = _pick("evidence level", evidence, EVIDENCE)
    chosen_buffs = _pick("buff set", buffs, BUFFS)
    given = items if items is None or isinstance(items, Mapping) else list(items)  # a list is made once: items may be a generator
    # the Ranged role plays the bow and nothing else, so it is offered when the widest pool (the wiki one) has a bow that a class of the trio can shoot: the roles of a trio
    # are the same at every evidence level (a level whose own pool has no bow has no setup for the role and so no rows of it)
    widest = None if given is None else list(given.get("wiki", given.get("strict", ())) if isinstance(given, Mapping) else given)
    bow = widest is not None and wp.bow_available(codes, widest, tables=tables, level=level)  # (with no pool there is no bow: it is never assumed, as a shield is)
    chosen_roles = _pick("role", roles, roles_for(codes, bow=bow))

    def pool_of(kind: str) -> list[ItemVec] | None:
        if given is None:
            return None
        if isinstance(given, Mapping):
            if kind not in given:
                raise ValueError(f"no item pool is given for the {kind} evidence level; give one for each level asked for")
            return list(given[kind])
        return given

    plan = []
    for kind in chosen_evidence:
        pool = pool_of(kind)
        for buff_set in chosen_buffs:
            for role in chosen_roles:
                for setup in wp.setups_for(codes, role, tables, level=level, items=pool):
                    for tier in chosen_tiers:
                        plan.extend(Scenario(race, role, tier, kind, buff_set, setup) for race in chosen_races)
    return plan


def chunks(plan: Iterable[Scenario]) -> dict[ChunkKey, list[str]]:
    """The scenarios grouped by view: ``{chunk key: [races]}`` in the order the views first appear."""
    grouped: dict[ChunkKey, list[str]] = {}
    for scenario in plan:
        grouped.setdefault(chunk_key(scenario), []).append(scenario.race)
    return grouped


def run_order(keys: Iterable[ChunkKey], roles: Sequence[str]) -> list[ChunkKey]:
    """The order the chunks are worked in: the heavy ones first (wiki evidence, low tiers, group buffs), so that the
    processes stay busy to the end. A fixed order, so that ``--limit`` always takes the same chunks."""
    def weight(key: ChunkKey) -> tuple:
        return (key.evidence != "wiki", key.tier, key.buffs != "group", roles.index(key.role), key.setup)

    return sorted(keys, key=weight)


# ---- the catalog ---------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Selection:
    """The items a trio can use: ``items`` (catalog dicts sorted by key, deity-locked ones included), ``levels``
    (item key to its effective evidence level, ``strict`` or ``wiki``) and the count of seen keys the catalog lacks."""

    items: list[dict[str, Any]]
    levels: dict[str, str]
    unknown_seen: int = 0


def _effective_level(item: Mapping[str, Any], seen: frozenset[str]) -> str:
    level = item["evidence"]["level"]
    if level == "strict":
        return level
    if item["key"] in seen and not any(reason["code"] in REMOVAL_CODES for reason in item["evidence"]["reasons"]):
        return "strict"  # a sighting beats the wiki signals, never a patch or research removal
    return level


def select_items(items: Iterable[Mapping[str, Any]], trio: Sequence[str], seen: Iterable[str] = ()) -> Selection:
    """The usable items of ``trio`` (see the module docstring); ``seen`` is the private list of item keys seen in game."""
    seen = frozenset(seen)
    codes = set(parse_trio(trio))
    catalog = list(items)
    chosen: list[dict[str, Any]] = []
    levels: dict[str, str] = {}
    for item in catalog:
        level = _effective_level(item, seen)
        if level not in ("strict", "wiki"):
            continue
        if any(reason["code"] == "not-for-bis" for reason in item["evidence"]["reasons"]):
            continue
        if not WEARABLE_SLOTS & set(item["slots"]):
            continue
        if "ALL" not in item["classes"] and not codes & set(item["classes"]):
            continue
        chosen.append(dict(item))
        levels[item["key"]] = level
    chosen.sort(key=lambda item: item["key"])
    known = {item["key"] for item in catalog}
    return Selection(chosen, levels, len(seen - known))


def pool_dicts(selection: Selection, evidence: str) -> list[dict[str, Any]]:
    """The catalog dicts of the solve pool of an evidence level: ``strict`` is the strict items, ``wiki`` the strict and
    the wiki items; deity-locked items are never in a solve pool."""
    wanted = ("strict",) if evidence == "strict" else ("strict", "wiki")
    return [item for item in selection.items if selection.levels[item["key"]] in wanted and item["deity"] is None]


def shield_pool(config: Config, rules: Any, evidence: str = "wiki") -> list[ItemVec]:
    """The shields of the solve pool of an evidence level as item vectors at +0: what :func:`scenarios` needs to know to
    decide whether the level has the shield setup. ``strict`` is the strict items; ``wiki`` (the default) the strict and the
    wiki items, the largest pool. No deity-locked item is in a solve pool. Only items typed as a shield are read, so an
    item that is no shield, whatever else is wrong with it, is left for the workers to report."""
    if evidence not in EVIDENCE:
        raise ValueError(f"unknown evidence level {evidence!r}; use one of {', '.join(EVIDENCE)}")
    wanted = ("strict",) if evidence == "strict" else ("strict", "wiki")
    return [
        at_tier(item, 0, rules)
        for item in config.items
        if item["deity"] is None and config.levels[item["key"]] in wanted and (item.get("item_type") or "").lower() == "shield"
    ]


def bow_pool(config: Config, rules: Any, evidence: str = "wiki") -> list[ItemVec]:
    """The bows of the solve pool of an evidence level as item vectors at +0, as :func:`shield_pool` reads the shields: what :func:`scenarios` needs to know to decide
    whether the level has the bow setup. A bow is a weapon of the archery skill that fits the range place (:func:`trioforge.model.weapons.is_bow`). No deity-locked item is in
    a solve pool."""
    if evidence not in EVIDENCE:
        raise ValueError(f"unknown evidence level {evidence!r}; use one of {', '.join(EVIDENCE)}")
    wanted = ("strict",) if evidence == "strict" else ("strict", "wiki")
    return [
        at_tier(item, 0, rules)
        for item in config.items
        if item["deity"] is None and config.levels[item["key"]] in wanted and "RANGE" in item["slots"]
        and str((item.get("weapon") or {}).get("skill") or "").casefold() == wp.BOW_SKILL.casefold()
        and wp.is_bow(at_tier(item, 0, rules))
    ]  # (only an item of the archery skill that fits the range place is read, so an item that is no bow, whatever else is wrong with it, is left for the workers to report)


def setup_pool(config: Config, rules: Any, evidence: str = "wiki") -> list[ItemVec]:
    """What :func:`scenarios` reads to decide which weapon setups a level has: the shields (:func:`shield_pool`) and the bows (:func:`bow_pool`) of its solve pool."""
    return [*shield_pool(config, rules, evidence), *bow_pool(config, rules, evidence)]


def find_catalog(root: str | os.PathLike[str] | None = None) -> Path | None:
    """The catalog file: ``$TRIOFORGE_CATALOG``, else ``derived/catalog.json`` of ``root`` (this checkout when none is given), else the one of the
    main checkout of ``root``'s git (a worktree keeps the built data there); None when none exists. A ``root`` that is another tree is never given this
    checkout's catalog: the tables, rules and spells that go with it are that tree's."""
    base = tables_module.REPO if root is None else Path(root)
    candidates = []
    if os.environ.get("TRIOFORGE_CATALOG"):
        candidates.append(Path(os.environ["TRIOFORGE_CATALOG"]))
    candidates.append(base / "derived" / "catalog.json")
    try:
        common = subprocess.run(
            ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=base, capture_output=True,
            text=True, timeout=30, check=True,
        ).stdout.strip()
        candidates.append(Path(common).parent / "derived" / "catalog.json")
    except (OSError, subprocess.SubprocessError):
        pass
    return next((path for path in candidates if path.is_file()), None)


# ---- what the shards record about how the answers were made ---------------------------------------------------------


def solver_info(canonical: bool) -> dict[str, Any]:
    """The solver settings of a run as the shards record them: the HiGHS options of :mod:`trioforge.solver._highs` that can
    change an answer (presolve, the gaps and tolerances, threads, the random seed), no time limit, whether ties were resolved
    by the tie stage (``canonical``) and the HiGHS version and source revision."""
    options = {name: value for name, value in _highs.OPTIONS.items() if name != "output_flag"}
    engine = highspy.Highs()
    return {"canonical": canonical, **options, "time_limit": None, "highs": engine.version(), "revision": engine.githash()}


def build_options(rules: Any) -> BuildOptions:
    """The builder options of every model of a run (and of its pruning) on the rules document ``rules``: the options a model has by default, and the builds that the rule ``haste.wear_best`` holds to the highest worn
    haste they can use. **This is the one place that sets ``wear_best_haste``** (a test scans the package for any other). The rule applies to the builds that swing a weapon, and the rules say which they are: the weapon
    factor of a build (``roles.weapon_factor``) is above zero for a build that scores weapon damage and zero for one whose weapon is a stat stick, whatever a visitor's own weights are. A document that does not hold the
    rule (a document that is not strict: the frozen level-50 one) holds no build to it, and these are then the default options, as they always were. It is made from the rules each time and kept in no constant of the module,
    since one process may compute on the frozen root and on the live files, in any order."""
    if not rules_module.wears_best_haste(rules):
        return BuildOptions()
    return BuildOptions(wear_best_haste=frozenset(role for role in ROLES if weapon_factor(rules, role) > 0))


def build_info(rules: Any) -> dict[str, Any]:
    """The builder options of a run on ``rules`` as the shards record them: ``any_rule``, which items fit the Any places, and
    ``haste_assumed``, null while the weapon index is taken at the haste the kit counts (its value is in the row), and, **only when it is on**, ``wear_best_haste``: the builds held to the highest worn haste they can use
    (sorted). A run with the rule off therefore records what it recorded before the rule, byte for byte.
    The other options of :class:`~trioforge.solver.model.BuildOptions` (the test hook, the legacy objective and the owned-item
    options of the Upgrade tab) never apply to a shard and are not recorded; :func:`build_options` sets none of them."""
    chosen = build_options(rules)
    assert chosen.mutation is None and chosen.legacy is None
    options = dataclasses.asdict(chosen)
    info = {name: options[name] for name in ("any_rule", "haste_assumed")}
    if chosen.wear_best_haste:
        info["wear_best_haste"] = sorted(chosen.wear_best_haste)
    return info


# ---- the inputs of a run -------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Config:
    """Everything a worker process needs, in one picklable record (the tables are read again in each process).

    ``items`` are the catalog dicts of the trio's :class:`Selection`, ``levels`` their effective evidence levels,
    ``spells`` the beneficial-spell file of the level, ``canonical`` whether ties are resolved by the second stage,
    ``fingerprint`` the hash of everything a result depends on, ``default_evidence`` the evidence level of the default
    view: ``strict``, or ``wiki`` while the strict pool is empty, and ``procs`` the :class:`~trioforge.model.procs.ProcTable` of the trio
    (:func:`proc_table`), or None when no proc is worth anything to it."""

    trio: tuple[str, ...]
    level: int
    tables_root: str
    items: tuple[dict[str, Any], ...]
    levels: dict[str, str]
    spells: dict[str, Any]
    canonical: bool
    fingerprint: str
    default_evidence: str
    procs: Any = None


@dataclass(frozen=True)
class Meta:
    """What the parent keeps for the files: the data release, the game patch date, the rules version, pool sizes, and the top tier of the world of the rules (:func:`trioforge.rules.top_tier`)."""

    data_release: str
    game_patch: str
    rules_version: str
    pool_sizes: dict[str, int]
    unknown_seen: int
    seen_count: int
    top_tier: int = rules_module.DEFAULT_TOP_TIER


def code_files() -> list[Path]:
    """The source files named by :data:`CODE_DIRS` and :data:`CODE_FILES`, in the fixed order they are hashed in."""
    root = Path(__file__).resolve().parents[1]
    return sorted(path for name in CODE_DIRS for path in (root / name).glob("*.py")) + [root / name for name in CODE_FILES]


def _code_hash() -> str:
    """The SHA-256 of the source files of :func:`code_files` (names and contents, line endings aside)."""
    root = Path(__file__).resolve().parents[1]
    digest = hashlib.sha256()
    for path in code_files():
        digest.update(path.relative_to(root).as_posix().encode() + b"\0")
        digest.update(path.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return digest.hexdigest()


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fingerprint_of(inputs: Mapping[str, Any]) -> str:
    """The fingerprint of what a chunk is made from: the SHA-256 of ``inputs`` (the level, the trio, the hashes of the files, the code and the solver settings of :func:`load_inputs`), as JSON with sorted keys.
    Two runs that differ in any one of them, the level among them, have different fingerprints."""
    return hashlib.sha256(json.dumps(inputs, sort_keys=True, default=str).encode()).hexdigest()


def load_inputs(
    trio: Sequence[str], *, catalog_path: str | os.PathLike[str], seen_path: str | os.PathLike[str] | None = None,
    tables_root: str | os.PathLike[str] | None = None, canonical: bool = True, code_hash: str | None = None, procs: bool = True,
    document: Mapping[str, Any] | None = None, tables: Any = None,
) -> tuple[Config, Meta]:
    """Read the catalog, the tables' hashes and the spell file; return the :class:`Config` and :class:`Meta` of a run.

    ``procs`` (default True) makes the table of weapon procs of the trio (:func:`proc_table`) from the client's spell text of the effects layer
    (``derived/client/effect-spells.json``): a run whose file is not there stops with a ``FileNotFoundError`` that names it, and never runs without procs by itself. A caller that
    wants a run with no procs (a test of something else) says so with ``procs=False``, which is in the fingerprint.

    ``code_hash`` is the hash of the code the chunks are made under (:func:`_code_hash`), for a caller that has hashed the source files already: the release build
    hashes them once, at its start, and every worker takes that value, so that a chunk is never stamped with a hash of files that were changed after the code that
    made it was loaded. None hashes the files now.

    Raises ``ValueError`` for a catalog that is not in the builder's form or a ``code_hash`` that is not a SHA-256, ``OSError`` for a file that cannot be read (or is not there) and
    :class:`trioforge.data.catalog.BuildError` for a bad seen-flags file.

    ``document`` (the catalog as :func:`~trioforge.data.jsonio.load_strict` reads it from ``catalog_path``) and ``tables`` (:func:`trioforge.model.tables.load` of ``tables_root``) are for a process
    that serves many trios: it reads them once and gives them to every call, so that neither is read again (``catalog_path`` still names the file, whose hash is in the fingerprint)."""
    from trioforge.data import catalog as catalog_module  # imported here: the module is heavy and only the parent needs it

    if code_hash is not None and not (isinstance(code_hash, str) and re.fullmatch(r"[0-9a-f]{64}", code_hash)):
        raise ValueError("the code hash must be a SHA-256, 64 lower-case hexadecimal digits")

    codes = parse_trio(trio)
    root = Path(tables_root) if tables_root is not None else tables_module.REPO
    tables = tables_module.load(root) if tables is None else tables
    rules = tables.rules
    level = rules.get("level.current")
    path = Path(catalog_path)
    document = load_strict(path) if document is None else document
    if not isinstance(document, dict) or not isinstance(document.get("items"), list) or not isinstance(document.get("version"), str):
        raise ValueError(f"{path.name}: not a catalog (an object with a version and a list of items)")
    for item in document["items"]:
        if not isinstance(item, dict) or "evidence" not in item or "key" not in item:
            raise ValueError(f"{path.name}: an item has no key or no evidence level (is this the catalog the builder writes?)")
    seen = catalog_module.load_seen_keys(seen_path) if seen_path is not None else frozenset()
    selection = select_items(document["items"], codes, seen)
    spells = known_spells(root / "derived" / "client", rules)  # (the spells of the level the character knows: the learn limit of the rules)
    strict_empty = not pool_dicts(selection, "strict")
    manifest = load_strict(root / "derived" / "client" / "manifest.json")
    dates = [entry["date"] for entry in manifest.get("inputs", []) if isinstance(entry.get("date"), str)]
    effect_spells = root / "derived" / "client" / "effect-spells.json"
    if effect_spells.is_file():  # (made for the learn limit of the rules, or refused whether the run has procs or not: the file is part of the inputs of a run that has them)
        from trioforge.effects.spells import SpellBook  # (imported here: the layer is heavy and only the parent needs it)

        SpellBook.load(effect_spells, learn_cap=rules_module.learn_limit(rules), expansions=rules_module.spell_expansions(rules))
    if procs and not effect_spells.is_file():
        raise FileNotFoundError(
            "derived/client/effect-spells.json is not there: the weapon procs of the score are made from it (derive it with trioforge.effects.derive, or ask for a run with no procs)"
        )
    table = proc_table(document["items"], codes, rules, effect_spells) if procs else None
    inputs = {
        "format": CODE_VERSION, "code": _code_hash() if code_hash is None else code_hash, "totals": list(shards.TOTALS_KEYS), "trio": codes, "level": level,
        "canonical": canonical,
        "catalog": _file_sha256(path),
        "seen": hashlib.sha256("\n".join(sorted(seen)).encode()).hexdigest() if seen_path is not None else None,
        "files": {
            name: _file_sha256(root / name)
            for name in ("rules/rules.json", "rules/races.json", "derived/client/basedata.json",
                         "derived/client/acmitigation.json", "derived/client/skillcaps.json",
                         f"derived/client/spells-l{level}.json")
        } | {"rules/levels.json": _file_sha256(rules_module.LEVELS_PATH)}  # (how each rule depends on the level: read from the code's own checkout, not from the root)
          | ({"derived/client/effect-spells.json": _file_sha256(effect_spells)} if procs else {}),  # fmt: skip
        "solver": solver_info(canonical), "build": build_info(rules), "procs": procs,
    }
    fingerprint = fingerprint_of(inputs)
    config = Config(
        trio=codes, level=level, tables_root=str(root), items=tuple(selection.items), levels=dict(selection.levels),
        spells=spells, canonical=canonical, fingerprint=fingerprint, default_evidence="wiki" if strict_empty else "strict", procs=table,
    )
    meta = Meta(
        data_release=f"data-{document['version']}", game_patch=max(dates, default=""), rules_version=rules.version,
        pool_sizes={kind: len(pool_dicts(selection, kind)) for kind in EVIDENCE}, unknown_seen=selection.unknown_seen,
        seen_count=len(seen), top_tier=rules_module.top_tier(rules),
    )
    return config, meta


def proc_table(items: Sequence[Mapping[str, Any]], trio: Sequence[str], rules: Any, effect_spells: Path) -> Any:
    """The :class:`~trioforge.model.procs.ProcTable` of ``trio``: the weapon procs that its weapons count in the score (:mod:`trioforge.effects.score`), from the effects of the
    wiki-level items of the **public catalog** (``items``: every item of the catalog, not the trio's selection, so that no count depends on the seen flags) and the client's
    spell text (``effect_spells``). None when no proc is worth anything to the trio; the spell file must be there (:func:`load_inputs` stops a run that lacks it)."""
    from trioforge.effects import donors as effect_donors  # (imported here: the layer is heavy and only the parent needs it)
    from trioforge.effects import derive, judgment, layer, score
    from trioforge.effects import spells as effect_spell_book

    carriers = [item for item in items if item["evidence"]["level"] == "wiki" and item.get("effects")]
    if not carriers:
        return None
    j = judgment.Judgment.from_rules(rules)
    book = effect_spell_book.SpellBook.load(effect_spells, learn_cap=j.learn_cap, expansions=rules_module.spell_expansions(rules))
    # (an effect the catalog has and the file was not derived for would count 0 as a proc, in silence: the run stops and says which)
    book.check_names({derive.ALIASES.get(effect["name"], effect["name"]) for item in carriers for effect in item["effects"]})
    effects, _ = effect_donors.build_effects(carriers, book, j)
    ctx = layer.build_context(effects, book, j)
    lore = {item["key"] for item in carriers if "lore" in item["flags"]}
    return score.proc_table(effects, ctx, book, j, trio, lore)


# ---- checking an answer --------------------------------------------------------------------------------------------


def check_kit(
    kit: Sequence[ItemVec | None], setup: str | None, trio: Sequence[str], deity: str | None = None, race: str | None = None
) -> list[str]:
    """The faults of a kit as texts; an empty list is a legal kit.

    A kit has one entry for each of the 22 places. Every worn item must list its place (an Any place takes every item that
    fits some slot), be wearable by a class of the trio and, when the ``race`` of the wearer is given, by that race (an item
    that lists no races is for every race; an empty list is for none), and not be locked to a deity the wearer lacks; the hand
    places must follow the setup; a Lore item may be worn once; a two-hander leaves the off hand empty."""
    if len(kit) != len(SLOT_INSTANCES):
        return [f"a kit has {len(SLOT_INSTANCES)} places, not {len(kit)}"]
    problems = []
    classes = set(trio)
    lore: set[str] = set()
    for place, item in zip(SLOT_INSTANCES, kit):
        if item is None:
            continue
        if not item.classes & classes:
            problems.append(f"{item.key}: no class of the trio can wear it")
        if race is not None and item.races is not None and race not in item.races:
            problems.append(f"{item.key}: the {race} race cannot wear it")
        if item.deity is not None and (deity is None or deity not in item.deity):
            problems.append(f"{item.key}: locked to a deity ({', '.join(sorted(item.deity))})")
        if place == "ANY":
            fits = "ANY" in item.slots or bool(WEARABLE_SLOTS & item.slots)
        else:
            fits = place in item.slots
        if not fits:
            problems.append(f"{item.key}: does not fit {place}")
        elif place in WEAPON_PLACES and setup is not None and not wp.allowed_in_hand(item, place.lower(), setup):
            problems.append(f"{item.key}: the {setup} setup does not allow it in {place}")
        if item.lore:
            if item.key in lore:
                problems.append(f"{item.key}: a Lore item worn twice")
            lore.add(item.key)
    primary = kit[SLOT_INSTANCES.index("PRIMARY")]
    if primary is not None and primary.weapon is not None and primary.weapon.two_handed and kit[SECONDARY_INDEX] is not None:
        problems.append(f"{primary.key}: a two-hander with something in the off hand")
    return problems


def totals_vector(
    trio: Sequence[str], level: int, tables: Any, bands: Any, kit: Sequence[ItemVec | None], buff_totals: Mapping[str, Any],
    breakdown: fm.Breakdown, nd_pct: Any = 0,
) -> list[int]:
    """The totals of a kit as whole numbers, in the order of :data:`trioforge.precompute.shards.TOTALS_KEYS`: sheet AC, then HP, mana and END as the game's stat
    window prints them (:func:`trioforge.model.formulas.stat_window`; the heroic points of the worn items are in them, ``breakdown.totals["heroic"]``), then the haste counted, ATK, the five resists and the
    three regens as the objective counts them, each with its fraction dropped. ``nd_pct`` is the profile's Natural Durability percent: the window's HP has it on the HP that comes from STA."""
    gear = {key: sum(item.stats.get(key, 0) for item in kit if item is not None) for key in ("HP", "MANA", "END")}
    buff = {key: buff_totals.get(key, 0) for key in ("HP", "MANA", "END")}
    window = fm.stat_window(trio, level, breakdown.totals["attributes"], gear, buff, tables, bands, nd_pct=nd_pct, heroic=breakdown.totals.get("heroic"))
    t = breakdown.totals
    values = [
        t["sheet"]["total"], window["HP"], window["MANA"], window["END"], t["haste"]["counted"], t["atk"],
        *(t["resists"][school]["counted"] for school in fm.SCHOOLS),
        *(t["regen"][kind]["counted"] for kind in ("HPREG", "MANAREG", "ENDREG")),
    ]  # fmt: skip
    assert len(values) == len(shards.TOTALS_KEYS)
    return [math.floor(value) for value in values]


# ---- the context of a process -------------------------------------------------------------------------------------


class RunnerupInput(NamedTuple):
    """The kit of one race at the default assumptions, from which its runner-ups are swapped."""

    race: str
    setup: str
    kit: tuple[str | None, ...]
    buffs: tuple[int, ...]
    haste: int


class ViewError(ValueError):
    """A choice of a view that the data refuses (:meth:`Context.view_profile`), told apart by where it was raised: ``part`` is ``"role"`` (a build the trio is not offered at this evidence level), ``"profile"`` (anything
    else that making the profile of the race refuses: a deity, a count), ``"setup"`` (a weapon setup the role does not play at the evidence level) or ``"weights"`` (what the rules refuse of the weights)."""

    def __init__(self, part: str, message: str) -> None:
        super().__init__(message)
        self.part = part


class View(NamedTuple):
    """One view as it is solved (:meth:`Context.view`): the ``profile`` of the race in its role, with the deity, the reincarnations and the weights of the request, its ``buffset``, the builder's
    ``options`` (the context's, with the backstab requirement when the view has one), the whole solve ``pool`` at the tier and the ``pruned`` pool the model is made of."""

    profile: Profile
    buffset: Any
    options: BuildOptions
    pool: list[ItemVec]
    pruned: list[ItemVec]


class Context:
    """Tables, buff sets and item vectors of one process (built from a :class:`Config`).

    ``buff_sets`` are the keys of the buff sets it makes (:data:`BUFFS`, the two the precompute solves, unless it is told more; :data:`ALL_BUFFS` for every set a request can name);
    a key that is none of the eight is a ``ValueError``. ``tables`` are the client tables of the config's ``tables_root`` when the caller has read them already (None: read them)."""

    def __init__(self, config: Config, buff_sets: Sequence[str] = BUFFS, tables: Any = None) -> None:
        self.config = config
        self.trio = config.trio
        self.tables = tables_module.load(config.tables_root) if tables is None else tables  # (a process that serves many trios reads the tables once and shares them)
        self.rules = self.tables.rules
        # the buff sets a kit is chosen with: no spell haste in them while the rule haste.assume_spell is false, and a twin of each keeps it (trioforge.model.buffs.keyed_buffsets)
        self.buffsets = keyed_buffsets(self.trio, config.level, config.spells, self.rules, buff_sets)
        self.options = dataclasses.replace(build_options(self.rules), procs=config.procs)  # the options of every model of the run: the builder's (from the rules of the run), and the table of procs
        self._vecs: dict[int, dict[str, ItemVec]] = {}
        self._profiles: dict[tuple[str, str, str, str], Any] = {}

    def vecs(self, tier: int) -> dict[str, ItemVec]:
        """Every item of the trio at ``tier``, by key (deity-locked ones included)."""
        if tier not in self._vecs:
            self._vecs[tier] = {item["key"]: at_tier(item, tier, self.rules) for item in self.config.items}
        return self._vecs[tier]

    def pool(self, evidence: str, tier: int, deity: str | None = None) -> list[ItemVec]:
        """The solve pool of an evidence level at ``tier``, sorted by key: no deity-locked item, unless ``deity`` names a deity, whose items are in it too (the precompute assumes none)."""
        wanted = ("strict",) if evidence == "strict" else ("strict", "wiki")
        vecs = self.vecs(tier)
        return [
            vecs[i["key"]] for i in self.config.items
            if self.config.levels[i["key"]] in wanted and (i["deity"] is None or (deity is not None and deity in i["deity"]))
        ]  # fmt: skip

    def pool_items(self, evidence: str) -> list[dict[str, Any]]:
        """The catalog items behind :meth:`pool`: a caller that builds them again under another rule, as a robustness variant
        does, needs the items and not the vectors."""
        wanted = ("strict",) if evidence == "strict" else ("strict", "wiki")
        return [i for i in self.config.items if self.config.levels[i["key"]] in wanted and i["deity"] is None]

    def candidates(self, evidence: str, tier: int) -> list[ItemVec]:
        """The runner-up candidates: the solve pool of ``evidence`` and its deity-locked items."""
        wanted = ("strict",) if evidence == "strict" else ("strict", "wiki")
        vecs = self.vecs(tier)
        return [vecs[i["key"]] for i in self.config.items if self.config.levels[i["key"]] in wanted]

    def profile(self, race: str, role: str, buffs: str, evidence: str) -> Any:
        """The profile of a race in a role, made once. It is given the solve pool of its evidence level, so that its weapon
        setups follow the pool: the shield setup is there only if the pool has a shield this race can wear. (Whether an item
        is a shield, its classes and its races do not change with the tier, so the pool is read at +0.)"""
        key = (race, role, buffs, evidence)
        if key not in self._profiles:
            self._profiles[key] = make_profile(
                race, self.trio, self.config.level, role, self.buffsets[buffs], None, self.tables, evidence=evidence,
                items=self.pool(evidence, 0),
            )
        return self._profiles[key]

    def offers_bow(self, race: str, evidence: str) -> bool:
        """Whether the solve pool of an evidence level offers a bow to a race: a class of the trio shoots, and the pool has a bow the race can wear. The builds that play the bow are offered then
        (:func:`~trioforge.model.roles.roles_for`), and each of their setups ends in ``ranged``."""
        pool = self.pool(evidence, 0)
        return wp.bow_available(self.trio, [i for i in pool if i.races is None or race in i.races], tables=self.tables, level=self.config.level)

    def view_profile(
        self, race: str, role: str, buffs: str, evidence: str, setup: str | None, *, deity: str | None = None, reincarnations: int = 0,
        multipliers: Mapping[str, Any] | None = None, custom: Mapping[str, Any] | None = None, regen_T: Any = None, reincarnations_55: int = 0,
    ) -> Profile:
        """The profile of a view: the race's in its role, made with the solve pool of the evidence level (so that its setups follow it), the ``deity``, the number of ``reincarnations`` and the request's weights
        (:func:`trioforge.model.profile.with_weights`). A :class:`ViewError` says which choice the data refuses (``role``, ``profile``, ``setup`` or ``weights``); ``ValueError`` for a buff set the context did not make.
        A ``setup`` of None is not checked: it is the profile of a kit whose weapon setup is read from its hands."""
        if buffs not in self.buffsets:
            raise ValueError(f"unknown buff set {buffs!r}: this context made {', '.join(self.buffsets)}")
        pool = self.pool(evidence, 0)
        offered = roles_for(self.trio, bow=self.offers_bow(race, evidence))  # (the builds a pool offers: what make_profile reads, told apart here)
        if role not in offered:
            raise ViewError("role", f"role {role!r} is not offered to {' '.join(self.trio)}; its roles are {', '.join(offered)}")
        try:
            profile = make_profile(
                race, self.trio, self.config.level, role, self.buffsets[buffs], None, self.tables, evidence=evidence, deity=deity, items=pool, reincarnations=reincarnations, reincarnations_55=reincarnations_55
            )
        except ValueError as error:
            raise ViewError("profile", str(error)) from error
        if setup is not None and setup not in profile.setups:
            raise ViewError("setup", f"the setup {setup!r} is not one the {role} role plays at the {evidence} evidence level ({', '.join(profile.setups)})")
        try:
            return with_weights(profile, multipliers, custom, regen_T)
        except ValueError as error:
            raise ViewError("weights", str(error)) from error

    def view(
        self, race: str, role: str, buffs: str, evidence: str, tier: int, setup: str, *, deity: str | None = None, reincarnations: int = 0,
        multipliers: Mapping[str, Any] | None = None, custom: Mapping[str, Any] | None = None, regen_T: Any = None, backstab: str | None = None, reincarnations_55: int = 0,
    ) -> View:
        """The :class:`View` of a race in a role: what the best kit of it is solved from, put together as the precompute puts the default view together.

        The profile is the race's, made with the solve pool of the evidence level (so that its setups follow it), the ``deity`` (None: items locked to a deity are left out of the pool), the
        number of ``reincarnations`` and the request's weights (:func:`trioforge.model.profile.with_weights`: ``multipliers``, ``custom`` and ``regen_T``). The pool is the solve pool at ``tier``
        (:meth:`pool`, with the deity's items), and ``pruned`` is that pool pruned for the profile, the setup, the buff set and the options. ``backstab`` (None, ``"any"`` or ``"main"``) is the
        requirement that the kit hold a piercing weapon a Rogue can use where it counts one (:class:`~trioforge.solver.model.BuildOptions`): the pruning keeps the piercers it needs, and a pool
        with none that can stand there has no model, which the builder says with a :class:`~trioforge.solver.model.NoPiercerError` when the view is solved.

        Raises :class:`ViewError` for a role the trio is not offered, a ``setup`` the role does not play at this evidence level and weights the rules refuse (:meth:`view_profile`), and ``ValueError`` for a buff
        set the context did not make, a race the tables do not have and a requirement or count that is none."""
        profile = self.view_profile(
            race, role, buffs, evidence, setup, deity=deity, reincarnations=reincarnations, multipliers=multipliers, custom=custom, regen_T=regen_T, reincarnations_55=reincarnations_55
        )
        buffset = self.buffsets[buffs]
        options = self.options if backstab is None else dataclasses.replace(self.options, backstab=backstab)
        pool = self.pool(evidence, tier, deity)
        pruned = prune(pool, profile, tier, setup, buffset, options) if pool else []
        return View(profile, buffset, options, pool, pruned)

    def empty_value(self, race: str, role: str, buffs: str) -> float:
        """The value of the naked character with its best buffs: the solve of an empty pool (the base of a gain)."""
        profile = self.profile(race, role, buffs, "wiki")
        solution = solve_scenario(profile, [], None, self.buffsets[buffs], self.options, solver=solver_solve.solve).solution
        if solution.status != "optimal" or solution.F is None:
            raise ScenarioError(f"the empty kit of {race} {role} {buffs} did not solve to optimality")
        return solution.F


# ---- the work of one chunk -----------------------------------------------------------------------------------------


def _where(key: ChunkKey, race: str | None = None) -> str:
    text = f"{key.evidence} evidence, {key.buffs} buffs, {key.role} role, {key.setup} setup, +{key.tier}"
    return f"{text}, {race}" if race else text


def _solve_one(ctx: Context, key: ChunkKey, race: str, pruned: list[ItemVec]) -> tuple[dict[str, Any], float, float]:
    buffset = ctx.buffsets[key.buffs]
    profile = ctx.profile(race, key.role, key.buffs, key.evidence)
    started = time.perf_counter()
    solved_one = solve_scenario(
        profile, pruned, key.setup, buffset, ctx.options,
        solver=solver_solve.solve_canonical if ctx.config.canonical else solver_solve.solve,
    )
    solution, milp = solved_one.solution, solved_one.milp
    built, solved = started + solved_one.build_seconds, time.perf_counter()
    if solution.status != "optimal":
        raise ScenarioError(f"the solver ended with status {solution.status!r}, not optimal (no time limit is set)")
    if ctx.config.canonical and solution.tie_stage not in ("applied", "kept-first"):
        raise ScenarioError(f"the solver did not run the tie stage (tie_stage is {solution.tie_stage!r}), so the kit is not canonical")
    if ctx.config.canonical and solution.tie_stage == "applied" and not solution.canonical:
        raise ScenarioError(
            "the last stage of the tie stage did not settle the kits of the same value and the same total rank "
            f"(a tie of more than {solver_solve.MAX_TIED_KITS} kits, or a solve of it that did not finish), so the kit is not canonical"
        )
    # "kept-first" is no error: the tie stage's kit was worth less than the first stage's by the exact evaluator, so the
    # first stage's kit stands. It is the optimum; which of several equal kits it is was left to the solver (and is counted)
    kit = list(solution.kit)
    problems = check_kit(kit, key.setup, ctx.trio, race=race)
    if problems:
        raise ScenarioError("the kit is not legal: " + "; ".join(problems))
    vecs = ctx.vecs(key.tier)
    rebuilt = [vecs[item.key] if item is not None else None for item in kit]  # again, by key and tier
    totals = eval_buff_totals(buffset.totals(solution.buffs))
    # the kit is valued at the haste it counts (milp.haste_assumed is that haste: the weapon term is paid what the kit has)
    exact = fm.evaluate(profile.eval_profile, rebuilt, totals, setup=key.setup, haste_assumed=milp.haste_assumed, procs=ctx.options.procs)
    value = float(exact.F)
    if abs(value - solution.F) > EXACT_TOLERANCE * max(1.0, abs(value)):
        raise ExactnessError(f"the solver's value {solution.F!r} and the evaluator's value {value!r} of the kit differ")
    if milp.haste_assumed != int(exact.totals["haste"]["counted"]):
        raise ExactnessError(
            f"the kit counts a haste of {exact.totals['haste']['counted']}% but its value assumes {milp.haste_assumed}%"
        )
    if solved_one.bar:  # the rule haste.wear_best holds the build: the kit counts at least min(H*, room) of worn haste, by the evaluator's own count (the room is what the spell haste leaves under the cap)
        room = max(0, fm.fr(profile.eval_profile.haste_cap) - fm.fr(exact.totals["haste"]["spell"]))
        if fm.fr(exact.totals["haste"]["worn_counted"]) < min(solved_one.bar, room):
            raise ScenarioError(f"the kit counts a worn haste of {exact.totals['haste']['worn_counted']}%, below the bar of min({solved_one.bar}, {room}) that the rule holds its build to")
    # The model's own objective for the kit must be the evaluator's value, on whichever side it errs. The solver refuses only a
    # model that overstates its kit: it has to allow an objective below the value in general (a solve cut short, or the tie
    # stage, which minimizes a rank and leaves the continuous columns anywhere in its band). Here every solve ran to its end,
    # and the tie stage's band is 1e-7 relative, so an objective that falls short by more than the tolerance means that
    # the model is not exact, and the kit may not be the best there is. (The model's value is the kit's at the haste of the
    # program it came from, ``level``; it is the haste the kit counts unless the kit counts more than that program assumed.)
    at_level = fm.evaluate(profile.eval_profile, rebuilt, totals, setup=key.setup, haste_assumed=solved_one.level, procs=ctx.options.procs)
    limit = solver_solve.EXACTNESS_TOLERANCE * max(1.0, abs(value))
    if solution.model_F is None or abs(solution.model_F - float(at_level.F)) > limit:
        raise ExactnessError(
            f"the model's objective {solution.model_F!r} and the evaluator's value {float(at_level.F)!r} of its kit differ by more "
            f"than {solver_solve.EXACTNESS_TOLERANCE:g} relative"
        )
    row = {
        "race": race, "F": solution.F, "kit": [item.key if item is not None else None for item in kit],
        "buffs": list(solution.buffs), "haste": milp.haste_assumed,
        "totals": totals_vector(ctx.trio, ctx.config.level, ctx.tables, profile.bands, kit, totals, exact, profile.nd_pct),
        "nodes": solution.nodes, "tie": solution.tie_stage,
    }  # fmt: skip
    counted = exact.totals.get("procs")
    if counted is not None:  # which proc each hand that swings counts, and where it comes from: the key is there only when one counts, so a run with no proc is as it was
        records = [procs_module.record(counted[hand], hand) for hand in ("PRIMARY", "SECONDARY") if counted[hand] is not None]
        if records:
            row["procs"] = records
    return row, built - started, solved - built


def haste_split(ctx: Context, key: ChunkKey, row: Mapping[str, Any]) -> tuple[int, int]:
    """``(spell haste counted, worn haste counted)`` of a solved row, from what the row holds: the total of haste its kit counts (``haste``: the spell haste cut at the cap, and the worn haste that counts under the room it leaves)
    and the buffs it chose, with the buff set of the context (the spell haste is the haste of the always-on buffs and the chosen ones, the best of them, and the flat haste of Unbound Alacrity)."""
    profile = ctx.profile(row["race"], key.role, key.buffs, key.evidence).eval_profile
    spell = eval_buff_totals(ctx.buffsets[key.buffs].totals(tuple(row["buffs"])))["HASTE"] + profile.haste_bonus
    spell_counted = min(fm.fr(spell), fm.fr(profile.haste_cap))
    return int(spell_counted), int(row["haste"]) - int(spell_counted)


def _rotation(key: ChunkKey) -> int:
    """A number that depends on the view alone and is spread evenly over the views: where :func:`solve_chunk` starts when it
    is not told which race to audit."""
    return int.from_bytes(hashlib.sha256(repr(tuple(key)).encode()).digest()[:4], "big")


def audit_race(ctx: Context, key: ChunkKey, race: str, pool: Sequence[ItemVec], expected: float) -> dict[str, Any]:
    """Solve one race of a view again with the whole ``pool`` (no pruning) and require the value ``expected`` that the pruned
    solve found.

    The plain solver is enough: only the value is wanted, and the tie stage does not change it. A pruning that dropped an
    item some best kit needs makes the whole pool worth more than the pruned one, and a value that differs the other way means
    the two models disagree: either way it is a :class:`ScenarioError` and the run stops. Returns ``{"race", "F"}``, which
    the chunk keeps."""
    profile = ctx.profile(race, key.role, key.buffs, key.evidence)
    solution = solve_scenario(profile, pool, key.setup, ctx.buffsets[key.buffs], ctx.options, solver=solver_solve.solve).solution
    if solution.status != "optimal" or solution.F is None:
        raise ScenarioError(f"the unpruned solve of {race} ended with status {solution.status!r}, not optimal (no time limit is set)")
    if abs(solution.F - expected) > EXACT_TOLERANCE * max(1.0, abs(expected)):
        raise ScenarioError(
            f"the unpruned solve of {race} is worth {solution.F!r} but the pruned solve found {expected!r}: "
            "the pruning changed the optimum"
        )
    return {"race": race, "F": solution.F}


def solve_chunk(ctx: Context, key: ChunkKey, races: Sequence[str], audit: int | None = None) -> dict[str, Any]:
    """Solve every race of one view and return the chunk document (without its fingerprint and checksum).

    Each race gets its own profile, model and canonical solve, on a pruned pool. The pruning depends on the race in one way:
    it leaves out the items the race cannot wear, and such an item can have dropped another that the other races need. So the
    pool is pruned once for each set of race-only items (items with a race list) that a race can wear, with the first race that
    has that set; the races that wear the same ones share the result.

    One race is then solved again without pruning (:func:`audit_race`): ``races[audit % len(races)]``, where ``audit`` is
    the place of the view in the run (the races rotate from view to view, so every race is audited many times over a run);
    without it, a number made from the view. The chunk keeps ``audit`` as ``{"race", "F"}``, or None for an empty pool."""
    started = time.perf_counter()
    pool = ctx.pool(key.evidence, key.tier)
    race_only = [item for item in pool if item.races is not None]
    pruned_pools: dict[frozenset[str], list[ItemVec]] = {}

    def pruned_for(race: str) -> list[ItemVec]:
        if not pool:
            return []
        wearable = frozenset(item.key for item in race_only if race in item.races)
        if wearable not in pruned_pools:
            profile = ctx.profile(race, key.role, key.buffs, key.evidence)
            pruned_pools[wearable] = prune(pool, profile, key.tier, key.setup, ctx.buffsets[key.buffs], ctx.options)
        return pruned_pools[wearable]

    rows, build_time, solve_time = [], 0.0, 0.0
    for race in races:
        try:
            row, built, solved = _solve_one(ctx, key, race, pruned_for(race))
        except Exception as error:
            error.add_note(f"at {_where(key, race)}")
            raise
        rows.append(row)
        build_time += built
        solve_time += solved
    audited = None
    if pool:
        race = races[(_rotation(key) if audit is None else audit) % len(races)]
        try:
            audited = audit_race(ctx, key, race, pool, next(row["F"] for row in rows if row["race"] == race))
        except Exception as error:
            error.add_note(f"at {_where(key, race)}")
            raise
    return {
        "format": 1, "kind": "scenarios", "key": key._asdict(), "pool": len(pool),
        "pruned": max(map(len, pruned_pools.values()), default=0), "audit": audited, "rows": rows,
        "timing": {
            "seconds": time.perf_counter() - started, "build": build_time, "solve": solve_time, "scenarios": len(rows),
            "kept_first": sum(row["tie"] == "kept-first" for row in rows),
        },
    }  # fmt: skip


# ---- runner-ups ----------------------------------------------------------------------------------------------------


def _fits(item: ItemVec, place: str, setup: str, any_rule: str) -> bool:
    """Whether ``item`` can stand in ``place`` under the setup and the Any rule of the run (``ctx.options.any_rule``: with ``"all"`` an item of any wearable place fits an Any place, with ``"explicit"`` only an item that lists Any does), as ``upgrade._fits_place`` does."""
    if place == "ANY":
        return "ANY" in item.slots or (any_rule == "all" and bool(WEARABLE_SLOTS & item.slots))
    if place not in item.slots:
        return False
    return wp.allowed_in_hand(item, place.lower(), setup) if place in WEAPON_PLACES else True


def runnerup_chunk(ctx: Context, role: str, tier: int, entries: Sequence[RunnerupInput]) -> dict[str, Any]:
    """The runner-ups of one ``(role, tier)``: for each race of ``entries`` and each place, the best swaps (see below).

    A swap puts one candidate in one place of the kit and nothing else changes (the buffs are those
    of the solved kit; the swapped kit is valued at the haste it counts, as the kit is). Its delta is the exact value of the
    swapped kit minus the exact value of the kit, so for a build the rule does not hold it is at most 0 for every item of the solve pool (the kit is the best there is), and it may be positive for a deity-locked item. For a build the rule holds
    (below) the item that the rule replaced can be worth more than the kit: its delta is positive and it is no swap to list. The items that fit a place are the ones the model puts there under the options of the run: an Any place takes an item of any
    wearable place under the Any rule ``"all"`` and only an item that lists Any under ``"explicit"``.

    **A build the rule ``haste.wear_best`` holds** (``ctx.options.wear_best_haste`` has the role) has a kit that is the best of the kits that count at least ``min(H*, room)`` of worn haste, and the kit counts exactly that
    (with the same buffs the room is the same). A swap that counts less worn haste than the kit is **listed as before when it is worth no more than the kit**: its delta is the change of the kit's value if just that place were swapped, which is
    what the page says, so a held kit that the rule did not change has the lists it has with the rule off, entry for entry. One that is worth more than the kit (beyond the tolerance below) is the kit the rule rules out, not a better kit: it is left
    out and is no violation. A locked swap is always judged as before (it is badged and never stops a run). **A new violation:** a swap of an item anyone can wear that is a legal kit and counts MORE worn haste than the kit shows that the kit is below
    the highest worn haste a legal kit counts, which is a violation whatever the swap is worth (one text for each view, for the swap that counts the most). A swap that counts as much worn haste as the kit is judged as before, and so is a build the rule does not hold.
    A candidate is skipped when the swapped kit is not a legal one (:func:`check_kit` is asked of every trial kit: a Lore item
    already worn elsewhere, a two-hander beside an off-hand item, in either hand, a hand the setup does not allow ...), or
    when the race cannot wear the item (its race list leaves the race out, as the model does). A swap of an item anyone can
    wear that is worth more than the kit (beyond the float tolerance) is no swap to list but a violation: the solved kit was
    not the best there is. The document lists them in ``violations`` (empty for a kit that is the best); :func:`run_task`
    stops the run on one. Ties go to the smaller key.

    Each place keeps the :data:`RUNNER_UPS` best swaps of items that anyone can wear, and besides them at most
    :data:`DEITY_RUNNER_UPS` swap of an item locked to a deity: the best such swap, and only when its delta is above that of
    the best plain swap (or there is no plain swap to compare with). The entries are in order of delta, so a locked swap
    that is kept comes first; the file badges it with the deity named in its item row."""
    evidence = ctx.config.default_evidence
    vecs = ctx.vecs(tier)
    candidates = ctx.candidates(evidence, tier)
    buffset = ctx.buffsets["own"]
    views = []
    violations: list[str] = []
    for entry in entries:
        profile = ctx.profile(entry.race, role, "own", evidence)
        ep = profile.eval_profile
        totals = eval_buff_totals(buffset.totals(entry.buffs))
        kit = [vecs[k] if k is not None else None for k in entry.kit]
        held = held_to_best_haste(profile, ctx.options)  # (the build is held to the highest worn haste it can use: see the docstring for what that does to a swap)

        def breakdown(trial: list[ItemVec | None]) -> Any:
            return fm.evaluate_truthful(ep, trial, totals, setup=entry.setup, procs=ctx.options.procs)

        base_breakdown = breakdown(kit)
        base = base_breakdown.F
        counted = base_breakdown.totals["haste"]["worn_counted"]  # (the kit counts exactly min(H*, room): its haste is at most H*, and at least that, and the room is the buffs')
        most: tuple[Any, str, int] | None = None  # the swap of an item anyone can wear that counts the most worn haste above the kit's: (worn haste, key, place)
        beaten = EXACT_TOLERANCE * max(1.0, abs(float(base)))  # the most a swap of an item anyone can wear may be worth
        wearable = [c for c in candidates if c.races is None or entry.race in c.races]  # the model leaves out the others too
        by_place = {place: [c for c in wearable if _fits(c, place, entry.setup, ctx.options.any_rule)] for place in dict.fromkeys(SLOT_INSTANCES)}
        places = []
        for index, place in enumerate(SLOT_INSTANCES):
            current = kit[index]
            options = []
            for cand in by_place[place]:
                if current is not None and cand.key == current.key:
                    continue
                trial = list(kit)
                trial[index] = cand
                # Every swap is a kit the wearer could put on. check_kit decides it all: a Lore item twice, a two-hander beside
                # an off-hand item (in either hand: the stick setup lets any item into any hand), a hand the setup does not
                # allow. An item locked to a deity is judged for a wearer of that deity.
                locks = sorted(cand.deity) if cand.deity else []
                if check_kit(trial, entry.setup, ctx.trio, deity=locks[0] if locks else None, race=entry.race):
                    continue
                swapped = breakdown(trial)
                worn = swapped.totals["haste"]["worn_counted"]
                if held and cand.deity is None:
                    if worn > counted and (most is None or worn > most[0]):
                        most = (worn, cand.key, index)  # (a legal kit counts more than the kit does: the kit is not one of the rule)
                    if worn < counted and swapped.F - base > beaten:
                        continue  # (the kit the rule rules out, worth more with less haste: not the next best choice)
                options.append((swapped.F - base, cand.key, cand.deity is not None))
            options.sort(key=lambda option: (-option[0], option[1]))
            better = next((option for option in options if not option[2] and option[0] > beaten), None)
            if better is not None:
                # The kit is the best there is, so no swap of an item of the solve pool can beat it: one that does means the
                # solve (or the pruning before it) lost an item. The run stops on it (run_task); nothing may be built on it.
                violations.append(
                    f"the solved kit of {entry.race} ({role}, +{tier}, {entry.setup}) is not the best there is: the swap of "
                    f"{shards.PLACES[index]} to {better[1]} beats the kit by {float(better[0])!r}"
                )
            plain = [option for option in options if not option[2]][:RUNNER_UPS]
            locked = [option for option in options if option[2]][:DEITY_RUNNER_UPS]
            kept = [*plain, *(option for option in locked if not plain or option[0] > plain[0][0])]
            kept.sort(key=lambda option: (-option[0], option[1]))
            places.append([[key, _delta(delta)] for delta, key, _ in kept])
        if most is not None:
            violations.append(
                f"the solved kit of {entry.race} ({role}, +{tier}, {entry.setup}) wears less haste than a legal kit counts: the swap of {shards.PLACES[most[2]]} to {most[1]} counts {most[0]!r} worn haste "
                f"and the kit counts {counted!r}, so the kit is below the highest worn haste a legal kit counts"
            )
        views.append({"race": entry.race, "setup": entry.setup, "places": places})
    return {"format": 1, "kind": "runnerups", "key": {"role": role, "tier": tier}, "views": views, "violations": violations}


def _delta(delta: Any) -> float:
    value = round(float(delta), 4)
    return 0.0 if value == 0 else value  # never "-0.0"


# ---- the work of a process ----------------------------------------------------------------------------------------

_CONTEXT: Context | None = None


def init_worker(config: Config) -> None:
    """Build the process-wide :class:`Context` (the initializer of every worker process and of an in-process run)."""
    global _CONTEXT
    _CONTEXT = Context(config)


def run_task(task: Mapping[str, Any]) -> dict[str, Any]:
    """Do one task and return a small record; never raises (a failure comes back as ``{"ok": False, ...}``).

    A ``chunk`` task solves one view (``audit``, when it has one, says which race of it is solved again without pruning) and
    writes its chunk file; a ``runnerups`` task computes the runner-ups of one ``(role, tier)`` and writes its chunk file,
    unless a swap beat a kit (see :func:`runnerup_chunk`), which is a failure. Chunk files are written atomically
    (:mod:`trioforge.precompute.shards`)."""
    ctx = _CONTEXT
    kind = task["kind"]
    try:
        if ctx is None:
            raise RuntimeError("the worker has no context (init_worker was not called)")
        if kind == "chunk":
            doc = solve_chunk(ctx, task["key"], task["races"], audit=task.get("audit"))
            shards.write_chunk(Path(task["path"]), doc, ctx.config.fingerprint)
            return {"ok": True, "kind": kind, "path": task["path"], **doc["timing"]}
        started = time.perf_counter()
        doc = runnerup_chunk(ctx, task["role"], task["tier"], task["entries"])
        violations = doc.pop("violations")
        if violations:  # a swap of an item anyone can wear beat the kit: it was not the best there is, and the run stops
            more = f" (and {len(violations) - 3} more)" if len(violations) > 3 else ""
            raise ScenarioError("; ".join(violations[:3]) + more)
        doc["basis"] = task["basis"]
        shards.write_chunk(Path(task["path"]), doc, ctx.config.fingerprint)
        return {"ok": True, "kind": kind, "path": task["path"], "seconds": time.perf_counter() - started}
    except Exception as error:  # noqa: BLE001 - a worker reports; the parent decides
        if kind == "chunk":
            where = "; ".join(getattr(error, "__notes__", [])) or _where(task["key"])
        else:
            where = f"the runner-ups of the {task['role']} role at +{task['tier']}"
        return {
            "ok": False, "kind": kind, "error": type(error).__name__, "message": str(error), "where": where,
            "trace": traceback.format_exc(limit=-6),
        }  # fmt: skip


# ---- the seam for the robustness module ------------------------------------------------------------------------------


class RobustScenario(NamedTuple):
    """What the robustness hook is called with: one default view of one race, its solved kit and everything needed to solve
    the view again under changed weights or rules (``items`` is the whole solve pool at ``tier``, not the pruned one, and
    ``pool_items`` the catalog items it is made from, for a variant that changes how an item is built)."""

    race: str
    role: str
    tier: int
    setup: str
    trio: tuple[str, ...]
    level: int
    evidence: str
    buffs: str
    profile: Any
    buffset: Any
    items: list[ItemVec]
    pool_items: tuple[dict[str, Any], ...]
    chosen_buffs: tuple[int, ...]
    kit: tuple[ItemVec | None, ...]
    tables: Any
    rules: Any
    options: Any = None


def robust_scenario(ctx: Context, race: str, role: str, tier: int, setup: str, row: Mapping[str, Any]) -> RobustScenario:
    """The :class:`RobustScenario` of a solved row of the default view (default evidence, own buffs)."""
    evidence = ctx.config.default_evidence
    vecs = ctx.vecs(tier)
    return RobustScenario(
        race=race, role=role, tier=tier, setup=setup, trio=ctx.trio, level=ctx.config.level, evidence=evidence, buffs="own",
        profile=ctx.profile(race, role, "own", evidence), buffset=ctx.buffsets["own"], items=ctx.pool(evidence, tier),
        pool_items=tuple(ctx.pool_items(evidence)), chosen_buffs=tuple(row["buffs"]), kit=tuple(vecs[k] if k is not None else None for k in row["kit"]),
        tables=ctx.tables, rules=ctx.rules, options=ctx.options,
    )  # fmt: skip
