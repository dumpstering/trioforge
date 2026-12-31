"""The parity of a release that goes out on the kit service: every sampled view of the shards, answered again by the service's own code.

A release at the level and with the rules the browser engine is frozen at is held to the browser engine (``tests-js/shard-parity.test.mjs``, through :func:`trioforge.precompute.release.check_parity`). Any other release is
answered by the kit service alone, and the browser engine is not in its site; this holds it to the service instead. It loads the service the way the container image does (:class:`trioforge.service.engine.Settings`: the
public catalog of the release, the root of the tables, and the set of held items that :func:`trioforge.data.heldset.held_items` names), in this process or in ``processes`` of them, and asks it for each view.

**What a view is.** A race, a role, a tier, a weapon setup, an evidence level and a buff set: one row of a shard (``<evidence>-<buffs>.json``). The views are numbered as the browser parity numbers them: a chunk is
the rows of one role, setup and tier of a shard across the races; the chunks of a shard are in the order of the shard's roles, the setups of each role, then the tiers; the shards of a trio are in the order
:data:`trioforge.precompute.shards.SHARD_NAMES` lists them (and by level, when a trio has shards of more than one); the trios are by folder name. The sample ``i/n`` is the chunks that are i more than a multiple of n.
Every sample also solves the chunks that ``defaults.json`` of each trio is made from (its default view: one chunk for each weapon setup of its role), and checks the file against them.

**What is held to what.** For each view, with the default weights, no reincarnation and the deity the shard assumed:

* **(a)** the service's best kit (``Engine.best_kit``: the plain solve of the service, no tie stage). Its exact value, brought to two decimals as a shard keeps it (``round(float(F), 2)``), is the shard's ``F``;
* **(b)** the service's value of the shard's kit as it stands, with the optional buffs the shard names for it, under the same view and buff set (``Engine.motes`` with ``chosen`` the shard's buffs and no mote to spend: its ``start``,
  which is the kit as the page shows it valued by the service's evaluator under the view's setup, as ``POST /v1/kit/motes`` answers it). Its exact value equals (a)'s exactly. So the kit a shard publishes, with its buffs, is an
  optimum under the service's own valuation, whichever of the kits of equal value each of the two picked: a view whose kit differs from the shard's and whose value is the same passes (and is counted: ``another_kit``).
  A kit that is worth less, or that the service refuses (an item it holds, or does not have, or buffs that cannot be on together), is named.

  The value path of a kit that came in a link (``POST /v1/kit/value``) is not used for (b): it searches for the best buffs of the kit within a fixed number of calls to the evaluator, and for the trios that have many
  optional buffs it says itself that the search did not finish (``exact`` false) and gives the best it found, which can be below the optimum, so no equality with (a) can be asked of it. The shard names its buffs, and the
  evaluation (b) makes is the one that path ends with.
* **(c)** the haste the shard's kit counts, with the buffs the shard names for it and under the view's setup (:func:`counted_haste`: the evaluator's own count, which is the haste the precompute holds each row to when it
  solves it, ``precompute/grid.py``), is the shard's ``haste_assumed``. A view whose haste is another is named, with both numbers.

``defaults.json`` is held to the same values, as the browser parity holds it: the value and the best weapon setup of each race (the first setup of the role in the order of the shard on a tie), the default race (the race
that can be created with the highest value, the first in display order on a tie), the runner-up and the margin.

A view that differs is named, with its first difference, and the check goes on; every one is listed at the end, with the count, and the release is refused (:class:`~trioforge.precompute.assemble.ReleaseRefused`).
A strict shard whose pool is empty has views as any other: the service answers them with the naked character and the buffs. Reading nothing but the files of the folder, and writing nothing.
"""

from __future__ import annotations

import json
import multiprocessing
import os
import re
import time
from collections.abc import Callable, Collection, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass, field, replace
from fractions import Fraction
from pathlib import Path
from typing import Any

from trioforge.model import formulas as fm
from trioforge.model.weapons import default_setups
from trioforge.precompute import shards
from trioforge.precompute.assemble import ReleaseRefused
from trioforge.service import schema
from trioforge.service.engine import DataError, Engine, Settings
from trioforge.service.schema import BestKitRequest, KitRequest, RequestError
from trioforge.solver.model import eval_buff_totals

__all__ = [
    "BUDGET_MS",
    "LINES",
    "Chunk",
    "ParityReport",
    "Plan",
    "Problem",
    "Row",
    "Shard",
    "StoppedByTime",
    "Trio",
    "Unit",
    "check_service_parity",
    "check_unit",
    "check_view",
    "chunks_of",
    "counted_haste",
    "parse_sample",
    "plans_of",
    "read_trios",
    "round2",
    "view_name",
    "work_of",
]

#: the time the service may take for the best kit of a view: ten times the most it gives a visitor's solve (``schema.MAX_BUDGET_MS``), because this runs up to 20 processes at once on one machine and the precompute's own solves
#: of the same views have no limit at all. A view that does not finish in it is "stopped by time": counted by itself, never compared and never a pass (it refuses the release), and no difference of a value
BUDGET_MS = 10 * schema.MAX_BUDGET_MS
#: the views a refusal lists before it says how many more there are
LINES = 100
SAMPLE = re.compile(r"([0-9]{1,6})/([1-9][0-9]{0,5})")
PROGRESS_SECONDS = 30.0
FORMAT = 1
ROW_FIELDS = 10  # race, role, tier, setup, kit, F, gain, totals, buffs, haste


# ---- reading the shards -----------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Row:
    """One view of a shard: the race, the kit as item keys (None for an empty place), the ``F`` the shard keeps (two decimals), the haste the kit counts (``haste_assumed``, which the page shows as "assume-haste") and the ids
    of the optional buffs it names."""

    race: str
    kit: tuple[str | None, ...]
    F: float
    haste: int
    buffs: tuple[int, ...] = ()


@dataclass(frozen=True)
class Chunk:
    """The rows of one role, setup and tier of a shard, across the races: ``index`` is its place in the numbering of the whole folder."""

    index: int
    trio: str
    level: int
    shard: str  # (evidence-buffs, such as wiki-own)
    evidence: str
    buffs: str
    role: str
    setup: str
    tier: int
    deity: str | None
    rows: tuple[Row, ...]


@dataclass(frozen=True)
class Shard:
    """A shard of a trio: what the check reads of it."""

    name: str
    evidence: str
    buffs: str
    level: int
    deity: str | None
    setups: Mapping[str, tuple[str, ...]]
    races: tuple[tuple[str, bool], ...]  # (code, can be created at character creation), in display order
    chunks: tuple[Chunk, ...]


@dataclass(frozen=True)
class Trio:
    """A trio folder: its shards (by level, then in the order of :data:`~trioforge.precompute.shards.SHARD_NAMES`) and its ``defaults.json``, which is None when it has none."""

    slug: str
    shards: tuple[Shard, ...]
    defaults: Mapping[str, Any] | None


def _json(path: Path, what: str) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ReleaseRefused(f"service parity: {what} cannot be read ({type(error).__name__})") from None


def _need(ok: bool, where: str, problem: str) -> None:
    if not ok:
        raise ReleaseRefused(f"service parity: {where}: {problem}")


def _read_shard(folder: Path, slug: str, file_name: str) -> Shard:
    where = f"{slug}/{file_name}"
    document = _json(folder / file_name, where)
    name = file_name.removesuffix(".json")
    evidence, _, buffs = name.partition("-")
    _need(isinstance(document, dict) and document.get("version") == FORMAT, where, "is not a shard of format 1")
    _need(document.get("trio") == slug and document.get("evidence") == evidence and document.get("buffs") == buffs, where, "names another trio, evidence level or buff set than its place")
    level = document.get("level")
    _need(type(level) is int and level >= 1, where, "has no level")
    for list_name in ("items", "kits", "scenarios", "roles"):
        _need(isinstance(document.get(list_name), list), where, f"has no list {list_name}")
    _need(isinstance(document.get("places"), list), where, "has no list of places")
    assumptions = document.get("assumptions")
    _need(isinstance(assumptions, dict), where, "has no assumptions")
    keys = [row[0] if isinstance(row, list) and row else None for row in document["items"]]
    kits: list[tuple[str | None, ...]] = []
    for at, kit in enumerate(document["kits"]):
        ok = isinstance(kit, list) and len(kit) == len(document["places"]) and all(type(i) is int and -1 <= i < len(keys) for i in kit)
        _need(ok, where, f"kit {at} is not a kit of the places of the shard")
        kits.append(tuple(None if i < 0 else keys[i] for i in kit))
    raw_buffs = document.get("buff_sets")
    ok = isinstance(raw_buffs, list) and all(isinstance(ids, list) and all(type(i) is int and i >= 0 for i in ids) for ids in raw_buffs)
    _need(ok, where, "has no lists of buffs")
    buff_sets = [tuple(sorted(set(ids))) for ids in raw_buffs]
    rows: dict[tuple[str, str, int], list[Row]] = {}
    for at, scenario in enumerate(document["scenarios"]):
        ok = isinstance(scenario, list) and len(scenario) == ROW_FIELDS and isinstance(scenario[0], str) and isinstance(scenario[1], str) and isinstance(scenario[3], str)
        _need(ok, where, f"scenario {at} is not [race, role, tier, setup, kit, F, gain, totals, buffs, haste]")
        race, role, tier, setup, kit, value = scenario[:6]
        buff_set, haste = scenario[8], scenario[9]
        _need(type(tier) is int and tier >= 0 and type(kit) is int and 0 <= kit < len(kits), where, f"scenario {at} has no tier or names a kit the file does not list")
        _need(isinstance(value, (int, float)) and not isinstance(value, bool), where, f"scenario {at} has no value")
        _need(type(buff_set) is int and 0 <= buff_set < len(buff_sets), where, f"scenario {at} names a buff list the file does not hold")
        _need(type(haste) is int and haste >= 0, where, f"scenario {at} has no haste assumed (a whole number of at least 0)")
        rows.setdefault((role, setup, tier), []).append(Row(race, kits[kit], float(value), haste, buff_sets[buff_set]))
    raw_setups = document.get("setups")
    setups = {role: tuple(names) for role, names in raw_setups.items() if isinstance(names, list)} if isinstance(raw_setups, dict) else {}
    roles = document["roles"]

    def order(entry: tuple[str, str, int]) -> tuple[int, int, int, str]:
        role, setup, tier = entry
        role_at = roles.index(role) if role in roles else -1
        setup_at = setups.get(role, ()).index(setup) if setup in setups.get(role, ()) else -1
        return (role_at, setup_at, tier, setup)

    deity = assumptions.get("deity")
    chunks = tuple(
        Chunk(at, slug, level, name, evidence, buffs, role, setup, tier, deity, tuple(rows[(role, setup, tier)]))
        for at, (role, setup, tier) in enumerate(sorted(rows, key=order))
    )
    races = tuple((entry["code"], bool(entry.get("legal"))) for entry in document.get("races", []) if isinstance(entry, dict) and isinstance(entry.get("code"), str))
    return Shard(name, evidence, buffs, level, deity, setups, races, chunks)


def read_trios(folder: str | os.PathLike[str]) -> list[Trio]:
    """The trios of a folder of results (a folder that holds a shard is a trio), by name, with the chunks numbered across the whole folder in the order of the module's docstring. :class:`ReleaseRefused` for a shard
    or a ``defaults.json`` that cannot be read as the precompute writes it, and for a folder with no trio."""
    base = Path(folder)
    if not base.is_dir():
        raise ReleaseRefused("service parity: the folder of results does not exist")
    found: list[Trio] = []
    counted = 0
    for entry in sorted((p for p in base.iterdir() if p.is_dir()), key=lambda p: p.name):
        present = [name for name in shards.SHARD_NAMES if (entry / name).is_file()]
        if not present:
            continue
        read = [_read_shard(entry, entry.name, name) for name in present]
        read.sort(key=lambda shard: shard.level)  # (stable: the shards of a level stay in the order of SHARD_NAMES)
        numbered: list[Shard] = []
        for shard in read:
            chunks = tuple(replace(chunk, index=counted + at) for at, chunk in enumerate(shard.chunks))
            counted += len(chunks)
            numbered.append(replace(shard, chunks=chunks))
        path = entry / "defaults.json"
        found.append(Trio(entry.name, tuple(numbered), _json(path, f"{entry.name}/defaults.json") if path.is_file() else None))
    if not found:
        raise ReleaseRefused("service parity: the folder holds no trio (a folder with a shard in it)")
    return found


def chunks_of(trios: Sequence[Trio]) -> list[Chunk]:
    """Every chunk of the folder, in the order of their numbers."""
    return [chunk for trio in trios for shard in trio.shards for chunk in shard.chunks]


def parse_sample(text: str) -> tuple[int, int]:
    """``(i, n)`` of a sample ``i/n``, with i from 0 to n-1; :class:`ReleaseRefused` for any other text."""
    found = SAMPLE.fullmatch(text) if isinstance(text, str) else None
    if found is None or int(found.group(1)) >= int(found.group(2)):
        raise ReleaseRefused(f"the parity sample {text!r} is not i/n (the chunks i, i+n, i+2n ...), with i from 0 to n-1, such as 3/36")
    return int(found.group(1)), int(found.group(2))


# ---- the work ----------------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Plan:
    """The default view of a trio at a level: the file, the shard it is made from and the chunks of its view (one for each weapon setup of its role)."""

    level: int
    shard: Shard
    document: Mapping[str, Any]
    chunks: tuple[Chunk, ...]


@dataclass(frozen=True)
class Unit:
    """A unit of the work that no process divides: the chunks of a default view, which are solved and then held to ``defaults.json`` together, or one sampled chunk."""

    trio: str
    chunks: tuple[Chunk, ...]
    plan: Plan | None


def plans_of(trio: Trio) -> list[Plan]:
    """The default views of a trio, for each level it has shards of: none when it has no ``defaults.json``, when the file names a view that no shard holds, or when it names no race."""
    document = trio.defaults
    if not isinstance(document, dict):
        return []
    view = document.get("view")
    if not isinstance(view, dict) or not isinstance(document.get("races"), list) or document.get("race") is None:
        return []
    found = []
    for level in sorted({shard.level for shard in trio.shards}):
        shard = next((s for s in trio.shards if s.level == level and s.evidence == view.get("evidence") and s.buffs == view.get("buffs")), None)
        if shard is not None:
            found.append(Plan(level, shard, document, tuple(c for c in shard.chunks if c.role == view.get("role") and c.tier == view.get("tier"))))
    return found


def work_of(trios: Sequence[Trio], sample: str | None = None) -> list[Unit]:
    """The work of a check, in a fixed order: for each trio the plan of its ``defaults.json`` (every run: a sample does not leave the defaults out) and then each other chunk of the sample (``i/n``: the chunks whose
    number is i more than a multiple of n; None: every chunk). A chunk of a plan belongs to that plan, once."""
    wanted = None if sample is None else parse_sample(sample)
    units: list[Unit] = []
    for trio in trios:
        taken: set[int] = set()
        for plan in plans_of(trio):
            units.append(Unit(trio.slug, plan.chunks, plan))
            taken.update(chunk.index for chunk in plan.chunks)
        for shard in trio.shards:
            for chunk in shard.chunks:
                if chunk.index not in taken and (wanted is None or chunk.index % wanted[1] == wanted[0]):
                    units.append(Unit(trio.slug, (chunk,), None))
    return units


# ---- what the service says of a view --------------------------------------------------------------------------------------------------------


def round2(number: float) -> float:
    """Python's ``round(number, 2)``, which is how a shard keeps ``F``."""
    return round(number, 2)


def _exact(text: str) -> Fraction:
    numerator, _, denominator = text.partition("/")
    return Fraction(int(numerator), int(denominator))


def view_name(chunk: Chunk, race: str) -> str:
    return f"{chunk.trio} L{chunk.level} {chunk.evidence}/{chunk.buffs} {race} {chunk.role} {chunk.setup} +{chunk.tier}"


def _kit_names(kit: Sequence[str | None], tier: int) -> list[str | None]:
    return [None if key is None else f"{key}@{tier}" for key in kit]


@dataclass
class Problem:
    """A view (or a value of ``defaults.json``) that differs: its name, its first difference and every difference in the order they are found."""

    name: str
    first: str
    all: list[str] = field(default_factory=list)


class StoppedByTime(Exception):
    """The solve of a view was stopped by the time limit (:data:`BUDGET_MS`): what it had found by then is no answer to compare, so the view is counted by itself and not as a difference."""


@dataclass
class UnitResult:
    """What the check of a unit found: the views it checked, the views that differ, the views whose solve was stopped by time, the views whose kit is another of the same value, the defaults that differ and the number of
    files checked, the time, and the slowest view (its seconds and name)."""

    views: int = 0
    problems: list[Problem] = field(default_factory=list)
    stopped: list[Problem] = field(default_factory=list)
    another_kit: int = 0
    defaults: list[Problem] = field(default_factory=list)
    defaults_checked: int = 0
    seconds: float = 0.0
    slowest_seconds: float = 0.0
    slowest: str = ""


def check_view(engine: Engine, chunk: Chunk, row: Row) -> tuple[list[str], Fraction | None, bool]:
    """``(differences, the exact value of the service's best kit or None, whether its kit is another one than the shard's)`` for a view: (a), (b) and (c) of the module's docstring. Raises :class:`StoppedByTime` when the
    service's solve of the view did not finish within :data:`BUDGET_MS`."""
    request = BestKitRequest(
        trio=chunk.trio, level=chunk.level, race=row.race, role=chunk.role, setup=chunk.setup, tier=chunk.tier, evidence=chunk.evidence, buffs=chunk.buffs, deity=chunk.deity, budget_ms=BUDGET_MS
    )
    try:
        answer = engine.best_kit(request)
    except RequestError as refusal:
        return [f"the service refuses the view ({refusal.code})"], None, False
    if answer.get("status") == "time_limit":
        raise StoppedByTime
    found: list[str] = []
    if answer.get("status") != "optimal" or not answer.get("proven") or answer.get("F") is None:
        found.append(f"the service's solve ended {answer.get('status')!r}{'' if answer.get('proven') else ' (not proven)'}, not optimal")
        if answer.get("F") is None:
            return found, None, False
    best = _exact(answer["F"])
    published = round2(float(best))
    if published != row.F:
        found.append(f"F: shard {row.F}, service {published} (exactly {answer['F']})")
    names = _kit_names(row.kit, chunk.tier)
    another = list(answer.get("kit") or ()) != names
    kit_request = KitRequest(
        want="motes", trio=chunk.trio, level=chunk.level, race=row.race, role=chunk.role, buffs=chunk.buffs, evidence=chunk.evidence, kit=tuple(names), deity=chunk.deity, setup=chunk.setup,
        chosen=row.buffs, motes=0,
    )
    try:
        valued = engine.motes(kit_request)
    except RequestError as refusal:
        found.append(f"the service refuses the shard's kit with its buffs ({refusal.code})")
        return found, best, another
    given = _exact(valued["start"])
    if given != best:
        found.append(f"kit: the service values the shard's kit with the shard's buffs at {float(given):.6f} ({valued['start']}), its best kit at {float(best):.6f} ({answer['F']})")
    counted = counted_haste(engine, kit_request)
    if counted != row.haste:
        found.append(f"haste assumed: shard {row.haste}, service counts {counted}")
    return found, best, another


def counted_haste(engine: Engine, request: KitRequest) -> int:
    """The haste percent that the kit of ``request`` counts (the evaluator's count: the worn haste and the spell haste of the buffs ``chosen``, under the cap), under the view of the request and the kit as the page shows
    it. This is the number the precompute holds the haste of a row to when it solves it. Raises :class:`~trioforge.service.schema.RequestError` for a request the service refuses."""
    asked = engine.validate(request)
    ctx, profile, buffset = engine._kit_view(asked)
    items = engine._kit_taken_as_it_is(asked, ctx)
    buffs = eval_buff_totals(buffset.totals(asked.chosen or ()))
    breakdown = fm.evaluate_truthful(fm.compile_profile(profile), items, buffs, setup=asked.setup, procs=ctx.options.procs)
    return int(breakdown.totals["haste"]["counted"])


def _check_defaults(plan: Plan, seen: Mapping[tuple[str, str, str], Fraction]) -> list[Problem]:
    """``defaults.json`` against the values the service gave the chunks of the default view (``seen``: by shard, race and setup). A race of the file that the service gave no value for (for one of the role's setups, or the
    shard has none) is named as a failure of its own, and the file is not held to the ranking of the races then: nothing is skipped without being said."""
    document, shard = plan.document, plan.shard
    view = document["view"]
    order = [code for code, _ in shard.races]
    legal = {code for code, ok in shard.races if ok}
    setups = shard.setups.get(view.get("role"), ())
    found: list[Problem] = []
    missing: list[Problem] = []
    values: dict[str, float] = {}
    for entry in document["races"]:
        race = entry.get("race") if isinstance(entry, dict) else None
        name = f"defaults.json {document.get('trio')} L{plan.level} {race} {view.get('role')} +{view.get('tier')} {view.get('evidence')}/{view.get('buffs')}"
        gaps = [setup for setup in setups if (plan.shard.name, race, setup) not in seen]
        if gaps or not setups:
            what = f"for the setup{'' if len(gaps) == 1 else 's'} {', '.join(gaps)}" if setups else f"for the role: the shard has no weapon setup of {view.get('role')}"
            missing.append(Problem(name, f"no value: the service has none {what}, so the file cannot be held to it"))
            continue
        top: tuple[float, str] | None = None
        for setup in default_setups(view.get("role"), setups):  # (the Bow setup of Tank and Melee damage is never the best setup: the values of every setup are held, the best is chosen without it)
            number = float(seen[(plan.shard.name, race, setup)])
            if top is None or number > top[0]:
                top = (number, setup)
        assert top is not None
        values[race] = top[0]
        if round2(top[0]) != entry.get("F"):
            found.append(Problem(name, f"F: file {entry.get('F')}, service {round2(top[0])}"))
        if top[1] != entry.get("setup"):
            found.append(Problem(name, f"best setup: file {entry.get('setup')}, service {top[1]}"))
    if missing:
        return [*found, *missing]
    ranked = sorted((race for race in order if race in legal and race in values), key=lambda race: (-values[race], order.index(race)))
    name = f"defaults.json {document.get('trio')} L{plan.level}"
    if ranked and ranked[0] != document.get("race"):
        found.append(Problem(name, f"default race: file {document.get('race')}, service {ranked[0]}"))
    if len(ranked) > 1 and ranked[1] != document.get("runner_up_race"):
        found.append(Problem(name, f"runner-up race: file {document.get('runner_up_race')}, service {ranked[1]}"))
    if len(ranked) > 1:
        margin = round2(values[ranked[0]] - values[ranked[1]])
        if margin != document.get("margin"):
            found.append(Problem(name, f"margin: file {document.get('margin')}, service {margin}"))
    return found


def _said(error: BaseException) -> str:
    """What an error says of itself, in one short line: its kind and its words."""
    return f"{type(error).__name__}: {' '.join(str(error).split())[:200]}".rstrip(": ")


def check_unit(engine: Engine, unit: Unit) -> UnitResult:
    """Every view of the chunks of a unit, and ``defaults.json`` when the unit is a plan. An error while a view is checked is that view's failure, and one while the file is checked is the failure of the file of that trio:
    the check goes on."""
    began = time.perf_counter()
    result = UnitResult()
    seen: dict[tuple[str, str, str], Fraction] = {}
    for chunk in unit.chunks:
        for row in chunk.rows:
            name = view_name(chunk, row.race)
            viewed = time.perf_counter()
            try:
                differences, best, another = check_view(engine, chunk, row)
            except StoppedByTime:
                differences, best, another = [], None, False
                result.stopped.append(Problem(name, f"stopped by time: the solve did not finish within {BUDGET_MS / 1000:g} s"))
            except Exception as error:  # noqa: BLE001 - a view that stops the service is a difference of that view, and the check goes on
                differences, best, another = [f"the service stopped: {type(error).__name__}"], None, False
            took = time.perf_counter() - viewed
            if took > result.slowest_seconds:
                result.slowest_seconds, result.slowest = took, name
            result.views += 1
            if best is not None:
                seen[(chunk.shard, row.race, chunk.setup)] = best
            if differences:
                result.problems.append(Problem(name, differences[0], differences))
            elif another:
                result.another_kit += 1
    if unit.plan is not None:
        try:
            result.defaults.extend(_check_defaults(unit.plan, seen))
        except Exception as error:  # noqa: BLE001 - a file that cannot be held to the values is a failure of that file
            result.defaults.append(Problem(f"defaults.json {unit.trio} L{unit.plan.level}", f"the check stopped: {_said(error)}"))
        result.defaults_checked = 1
    result.seconds = time.perf_counter() - began
    return result


# ---- the processes -------------------------------------------------------------------------------------------------------------------------


_ENGINE: Engine | None = None


def _settings(catalog: str, tables_root: str, held: Sequence[str]) -> Settings:
    return Settings(catalog_path=catalog, tables_root=tables_root, max_trios=1, held_keys=tuple(sorted(held)))


def _engine(catalog: str, tables_root: str, held: Sequence[str]) -> Engine:
    """An engine loaded as the image loads it: the catalog and the tables are read now, not at the first view."""
    engine = Engine(_settings(catalog, tables_root, held))
    engine._data()
    return engine


def _init_worker(catalog: str, tables_root: str, held: Sequence[str]) -> None:
    global _ENGINE
    _ENGINE = _engine(catalog, tables_root, held)


def _run(engine: Engine, units: Sequence[Unit]) -> list[UnitResult]:
    """The units of a trio, checked one by one. An error that stops a unit (:func:`check_unit` keeps the ones of a view and of the file) is the failure of that trio, and the next unit is checked."""
    done: list[UnitResult] = []
    for unit in units:
        try:
            done.append(check_unit(engine, unit))
        except Exception as error:  # noqa: BLE001
            done.append(UnitResult(problems=[Problem(unit.trio, f"the check stopped: {_said(error)}")]))
    return done


def _task(units: Sequence[Unit]) -> list[UnitResult]:
    assert _ENGINE is not None
    return _run(_ENGINE, units)


@dataclass
class ParityReport:
    """What a check found: ``views`` checked in ``chunks`` chunks, the views that ``problems``, the ones that name ``another_kit`` of the same value, ``defaults`` that differ, ``defaults_checked`` files checked, and the time."""

    views: int
    chunks: int
    problems: list[Problem]
    another_kit: int
    defaults: list[Problem]
    defaults_checked: int
    seconds: float
    processes: int
    stopped: list[Problem] = field(default_factory=list)
    slowest_seconds: float = 0.0
    slowest: str = ""

    def summary(self, sample: str) -> str:
        slowest = f", the slowest view {self.slowest_seconds:.1f} s ({self.slowest})" if self.slowest else ""
        return (
            f"service parity: {self.views} views in {self.chunks} chunks (sample {sample}), {len(self.problems)} differ, {len(self.stopped)} stopped by time, {self.another_kit} name another kit of the same value, "
            f"defaults.json checked for {self.defaults_checked} trios, {len(self.defaults)} values differ; {self.seconds:.0f} s in {self.processes} process{'' if self.processes == 1 else 'es'}{slowest}"
        )

    def refusal(self) -> str:
        more = []
        if self.stopped:
            more.append(f"{len(self.stopped)} stopped by time (the limit of a solve is {BUDGET_MS / 1000:g} s)")
        if self.defaults:
            more.append(f"{len(self.defaults)} value{' of defaults.json differs' if len(self.defaults) == 1 else 's of defaults.json differ'}")
        clause = "" if not more else f", and {more[0]}" if len(more) == 1 else f", {more[0]}, and {more[1]}"
        lines = [f"the service parity failed: {len(self.problems)} of {self.views} views differ from their shard{clause}:"]
        every = [*self.problems, *self.stopped, *self.defaults]
        for problem in every[:LINES]:
            more = f" (and {len(problem.all) - 1} more: {', '.join(text.split(':')[0] for text in problem.all[1:])})" if len(problem.all) > 1 else ""
            lines.append(f"  {problem.name}: {problem.first}{more}")
        if len(every) > LINES:
            lines.append(f"  ... and {len(every) - LINES} more")
        return "\n".join(lines)


def _batches(units: Sequence[Unit]) -> list[list[Unit]]:
    """The units by trio, in the order of the trios: a process loads the data of a trio once for all its units."""
    made: dict[str, list[Unit]] = {}
    for unit in units:
        made.setdefault(unit.trio, []).append(unit)
    return list(made.values())


def check_service_parity(
    folder: str | os.PathLike[str], *, sample: str, catalog: str | os.PathLike[str], tables_root: str | os.PathLike[str], held: Collection[str] = (), processes: int = 1,
    say: Callable[[str], None] | None = None,
) -> ParityReport:
    """Hold the release in ``folder`` to the service on ``sample`` (``i/n``: :func:`work_of`) and on the ``defaults.json`` of every trio, in ``processes`` processes (1: this one). ``catalog`` and ``tables_root`` are what the
    service reads, ``held`` the keys of its held items. Returns the report of a check that passed and raises :class:`~trioforge.precompute.assemble.ReleaseRefused`, with every difference named, for one that did not."""
    if type(processes) is not int or processes < 1:
        raise ReleaseRefused(f"the number of parity processes must be a whole number of at least 1, not {processes!r}")
    parse_sample(sample)

    def tell(text: str) -> None:
        if say is None:
            return
        try:
            say(text)
        except (OSError, ValueError):  # a closed pipe is no failure of the check
            pass

    began = time.monotonic()
    trios = read_trios(folder)
    units = work_of(trios, sample)
    planned_views = sum(len(chunk.rows) for unit in units for chunk in unit.chunks)
    planned_defaults = sum(unit.plan is not None for unit in units)
    if planned_views == 0:
        raise ReleaseRefused(f"service parity: no view is planned (the sample {sample} takes no chunk of the folder, and no default view is planned either): a check of nothing does not pass")
    batches = _batches(units)
    used = max(1, min(processes, len(batches)))
    tell(f"check: the service parity starts, {len(units)} units of work in {len(batches)} trios, {used} process{'' if used == 1 else 'es'}")
    outcomes: list[list[UnitResult] | None] = [None] * len(batches)
    arguments = (str(catalog), str(tables_root), tuple(sorted(held)))
    engine = None
    try:
        _settings(*arguments)  # (a catalog or a root of tables that the service refuses is refused here, in its own words, and not as a worker that did not start)
        if used == 1:
            engine = _engine(*arguments)
    except (ValueError, DataError) as error:  # (a catalog or tables root the service refuses: its own words; only the start is called that)
        raise ReleaseRefused(f"the service cannot start on this release: {' '.join(str(error).split())[:200]}") from None
    try:
        if engine is not None:
            for at, batch in enumerate(batches):
                outcomes[at] = _run(engine, batch)
        else:
            last = time.monotonic()
            with ProcessPoolExecutor(max_workers=used, mp_context=multiprocessing.get_context("spawn"), initializer=_init_worker, initargs=arguments) as pool:
                futures = {pool.submit(_task, batch): at for at, batch in enumerate(batches)}
                done = 0
                for future in as_completed(futures):
                    outcomes[futures[future]] = future.result()
                    done += 1
                    if time.monotonic() - last >= PROGRESS_SECONDS:
                        last = time.monotonic()
                        tell(f"check: service parity: {done} of {len(batches)} trios done, {time.monotonic() - began:.0f} s")
    except BrokenProcessPool:
        raise ReleaseRefused("a worker process died during the service parity") from None
    except ReleaseRefused:
        raise
    except Exception as error:  # noqa: BLE001 - a fault that is none of a view's or a trio's (a view's and a trio's are failures of their own, above): the check ends, with the cause
        raise ReleaseRefused(f"the service parity stopped: {_said(error)}") from error
    results = [result for batch in outcomes if batch is not None for result in batch]
    report = ParityReport(
        views=sum(r.views for r in results), chunks=sum(len(u.chunks) for u in units), problems=[p for r in results for p in r.problems], another_kit=sum(r.another_kit for r in results),
        defaults=[p for r in results for p in r.defaults], defaults_checked=sum(r.defaults_checked for r in results), seconds=time.monotonic() - began, processes=used,
        stopped=[p for r in results for p in r.stopped],
    )
    report.slowest_seconds, report.slowest = max(((r.slowest_seconds, r.slowest) for r in results), default=(0.0, ""))
    tell(report.summary(sample))
    if report.problems or report.stopped or report.defaults:
        raise ReleaseRefused(report.refusal())
    if report.views != planned_views or report.defaults_checked != planned_defaults:
        raise ReleaseRefused(
            f"the service parity did not check all it planned: {report.views} of the {planned_views} views, and defaults.json for {report.defaults_checked} of the {planned_defaults} trios"
        )
    return report
