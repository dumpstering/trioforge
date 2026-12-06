"""What the tests of the best-kit service read from the committed fixtures: the best-kit cases of the site fixture as requests, the instances of the backstab and reincarnation parity files as the profile, pool, buff set
and options of a solve, and the rows of the shards that a precompute made on the invented catalog.

Every name in those fixtures is invented.
"""

from __future__ import annotations

import dataclasses
import json
from fractions import Fraction
from pathlib import Path
from typing import Any

import frozen

from trioforge.export import browser
from trioforge.export import fixture_cases as cases
from trioforge.export import fixtures as exporter
from trioforge.model.items import at_tier
from trioforge.model.profile import Profile

REPO = Path(__file__).resolve().parents[3]
BEST_KIT = REPO / "fixtures" / "site" / "best-kit.json"
BACKSTAB = REPO / "fixtures" / "backstab" / "parity.json"
REINCARNATION = REPO / "fixtures" / "reincarnation" / "parity.json"
BRUTE = REPO / "fixtures" / "parity" / "brute"
SOLVED = REPO / "fixtures" / "site" / "results-solved" / "pal-mnk-ber"
TRIO = "pal-mnk-ber"
RULES = frozen.rules()  # (the rules the committed cases were made with)


def read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def best_kit_cases() -> list[dict[str, Any]]:
    return read(BEST_KIT)["cases"]


def request_of(case: dict[str, Any], *, own: bool = False) -> dict[str, Any]:
    """The request the page would send for a case of ``best-kit.json`` (``own``: the same view at the role's own weights)."""
    scenario = case["scenario"]
    document = {
        "trio": TRIO, "level": 50, "race": scenario["race"], "role": scenario["role"], "setup": scenario["setup"], "tier": case["tier"],
        "evidence": scenario["evidence"], "buffs": scenario["buffs"],
    }  # fmt: skip
    if scenario.get("deity"):
        document["deity"] = scenario["deity"]
    if "weights" in case and not own:
        document["weights"] = case["weights"]
    return document


def solved_rows() -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """Every row of the four shards of the precompute run on the invented catalog, as ``(request document, row)`` where the row is the shard's own (``race, role, tier, setup, kit, F, gain, totals, buffs, haste``) as a dict."""
    found = []
    for evidence in ("strict", "wiki"):
        for buffs in ("own", "group"):
            shard = read(SOLVED / f"{evidence}-{buffs}.json")
            for race, role, tier, setup, kit, value, gain, totals, buff_set, haste in shard["scenarios"]:
                document = {"trio": TRIO, "level": shard["level"], "race": race, "role": role, "setup": setup, "tier": tier, "evidence": evidence, "buffs": buffs}
                found.append((document, {"F": value, "kit": [shard["items"][i][0] if i >= 0 else None for i in shard["kits"][kit]], "data_release": shard["data_release"]}))
    return found


def exact(text: str) -> Fraction:
    numerator, _, denominator = text.partition("/")
    return Fraction(int(numerator), int(denominator))


# ---- the instances of the parity files ----------------------------------------------------------------------------------


def backstab_instance(case: dict[str, Any]) -> dict[str, Any]:
    """The solve a case of ``fixtures/backstab/parity.json`` records: its profile, pool, setup, buff set and options (the requirement included)."""
    inputs = case["inputs"]
    records = {browser.record_key(record): record for record in case["records"]}
    pool = []
    for name in case["pool"]:
        key, _, tier = name.rpartition("@")
        pool.append(at_tier(browser.item_to_catalog(records[key], browser.ITEM_DEFAULTS), int(tier), RULES, weapon_pct=inputs["weapon_pct"]))
    options = dataclasses.replace(cases.options_from_json(case["options"]), backstab=case["options"]["backstab"])
    return {
        "profile": Profile.from_dict(inputs["profile"]), "pool": pool, "setup": inputs["setup"], "buffset": cases.buffset_from_doc(inputs["buffset"]), "options": options,
    }  # fmt: skip


def reincarnation_instance(entry: dict[str, Any]) -> dict[str, Any]:
    """The solve a case of ``fixtures/reincarnation/parity.json`` records: the invented instance it names with its naked stats raised by ``shift``, for ``reincarnations`` reincarnations."""
    case = read(BRUTE / f"{entry['case']}.json")
    inputs, solve = case["inputs"], case["solves"][0]
    items = exporter.load_items(case, RULES)
    document = json.loads(json.dumps(inputs["profile"]))
    document["naked"] = {stat: value + entry["shift"] for stat, value in document["naked"].items()}
    profile = dataclasses.replace(Profile.from_dict(document), reincarnations=entry["reincarnations"])
    return {
        "profile": profile, "pool": [items[name] for name in solve["pool"]], "setup": inputs["setup"], "buffset": cases.buffset_from_doc(inputs["buffset"]),
        "options": cases.options_from_json(solve["options"]),
    }  # fmt: skip


# ---- stand-ins for the pool of worker processes --------------------------------------------------------------------------------


class InlinePool:
    """The pool of the service with threads of this process in place of worker processes (the jobs are the same, and ``engine.run_job`` answers them with the engine that ``engine._WORKER`` is; the parts of a job that
    is a generator go to its ``on_part`` as they are made, and ``abort`` stops it between two parts): for the tests of the HTTP layer that need no process. ``capacity`` jobs fit at once; the others are refused with ``Busy``."""

    def __init__(self, capacity: int = 8, workers: int = 4, retry_after: int = 5) -> None:
        import threading
        from concurrent.futures import ThreadPoolExecutor

        self.executor = ThreadPoolExecutor(max_workers=workers)
        self.capacity, self.retry_after, self.pending, self.jobs, self.aborted = capacity, retry_after, 0, [], []
        self.lock = threading.Lock()

    def submit(self, job: Any, budget_s: float, on_part: Any = None, *, max_wait_s: float | None = None):
        from trioforge.service.pool import Busy, Job

        with self.lock:
            if self.pending >= self.capacity:
                raise Busy(self.retry_after)
            self.pending += 1
            self.jobs.append(job)
        handle = Job(on_part)
        self.executor.submit(self._work, job, handle)
        return handle

    def _work(self, job: Any, handle: Any) -> None:
        import inspect

        from trioforge.service import engine

        try:
            if not handle.set_running_or_notify_cancel():
                return
            outcome = engine.run_job(job)
            if inspect.isgenerator(outcome):
                try:
                    while True:
                        if handle.aborted:
                            outcome.close()
                            self.aborted.append(job)
                            handle.set_result({"ok": False, "code": "cancelled", "message": ""})
                            return
                        part = next(outcome)
                        if handle.on_part is not None:
                            handle.on_part(part)
                except StopIteration as stop:
                    outcome = stop.value
            handle.set_result(outcome)
        finally:
            with self.lock:
                self.pending -= 1

    def close(self) -> None:
        self.executor.shutdown(wait=True)


class GatedPool:
    """A pool whose jobs are answered when the test says so (``release``, and ``part`` for a part before the answer): it counts the jobs it was given and the ones that were cancelled."""

    def __init__(self, capacity: int = 8) -> None:
        self.capacity, self.jobs, self.futures, self.cancelled, self.waits = capacity, [], [], [], []  # (``waits``: the longest wait each job was given, None for the pool's own)

    def submit(self, job: Any, budget_s: float, on_part: Any = None, *, max_wait_s: float | None = None):
        from trioforge.service.pool import Busy, Job

        if len(self.futures) - sum(future.done() for future in self.futures) >= self.capacity:
            raise Busy(5)
        future = Job(on_part)
        self.jobs.append(job)
        self.waits.append(max_wait_s)
        self.futures.append(future)
        return future

    def part(self, index: int, part: dict[str, Any]) -> None:
        self.futures[index].on_part(part)

    def release(self, index: int, result: dict[str, Any]) -> None:
        self.futures[index].set_result(result)

    def close(self) -> None:
        pass
