"""The service parity: a release that goes out on the kit service is held to the service's own code, view by view (``trioforge.precompute.service_parity``).

The committed fixture ``fixtures/site/results-solved`` is a real precompute run on the invented catalog of the site fixture (level 50: one trio, four shards, two races, two roles, two tiers, 56 chunks of two views each).
The service is loaded the way the image loads it: that catalog, the tables of the frozen root, the held set it is given. What is held:

* every view's best kit (the plain solve of the service) is worth, to two decimals, the shard's value, and the shard's kit, valued by the service with the buffs the shard names for it, is worth exactly as much;
* a kit of the same value that is another kit passes; a value that is off by a hundredth, a kit with a place swapped for a worse item, and a value of ``defaults.json`` that is off are each refused and named;
* the chunks are numbered as the browser parity numbers them (so that a sample ``i/n`` is the same chunks), and every sample solves the chunks the defaults are made from.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from concurrent.futures import Future
from concurrent.futures.process import BrokenProcessPool
from dataclasses import replace
from pathlib import Path

import frozen
import pytest
from invented_catalog import write
from release_helpers import PLACES, ShardFile, edit

from trioforge.precompute import service_parity as sp
from trioforge.precompute.assemble import ReleaseRefused
from trioforge.service import schema
from trioforge.service.engine import Engine, Settings
from trioforge.service.schema import KitRequest

REPO = frozen.REPO
FIXTURE = REPO / "fixtures" / "site" / "results-solved"
SLUG = "pal-mnk-ber"
CHUNKS = 56
VIEWS = 112
PLAN_VIEWS = 8  # (the default view of the fixture: strict, own buffs, the tank build at +4, four setups, two races)


@pytest.fixture(scope="module")
def catalog(tmp_path_factory) -> Path:
    return write(tmp_path_factory.mktemp("service-parity-catalog"))


@pytest.fixture(scope="module")
def engine(catalog) -> Engine:
    return Engine(Settings(catalog_path=str(catalog), tables_root=str(frozen.ROOT)))


@pytest.fixture
def results(tmp_path) -> Path:
    shutil.copytree(FIXTURE, tmp_path / "results")
    return tmp_path / "results"


def check(results: Path, catalog: Path, sample: str = "0/1", **over):
    options = dict(sample=sample, catalog=catalog, tables_root=frozen.ROOT, held=(), processes=1)
    options.update(over)
    return sp.check_service_parity(results, **options)


def index_of(results: Path, shard: str, role: str, setup: str, tier: int) -> int:
    """The number of a chunk: what a sample asks for."""
    return next(c.index for c in sp.chunks_of(sp.read_trios(results)) if (c.shard, c.role, c.setup, c.tier) == (shard, role, setup, tier))


def only(results: Path, shard: str, role: str, setup: str, tier: int) -> str:
    """The sample that takes that chunk and no other (and, as every sample does, the chunks the defaults are made from)."""
    return f"{index_of(results, shard, role, setup, tier)}/{CHUNKS}"


# ---- a release that is right passes ---------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def whole(catalog):
    return sp.check_service_parity(FIXTURE, sample="0/1", catalog=catalog, tables_root=frozen.ROOT, held=(), processes=1)


def test_every_view_of_the_committed_results_is_what_the_service_makes_of_it(whole):
    assert whole.views == VIEWS and whole.chunks == CHUNKS and whole.problems == [] and whole.defaults == []
    assert whole.defaults_checked == 1 and whole.processes == 1


def test_the_summary_says_what_was_held_to_what(whole):
    text = whole.summary("0/1")
    assert f"{VIEWS} views in {CHUNKS} chunks (sample 0/1), 0 differ" in text and "defaults.json checked for 1 trios, 0 values differ" in text


def test_a_sample_checks_its_chunks_and_the_chunks_the_defaults_are_made_from(catalog):
    report = check(FIXTURE, catalog, "3/10")
    taken = [c for c in sp.chunks_of(sp.read_trios(FIXTURE)) if c.index % 10 == 3]
    plan = sp.plans_of(sp.read_trios(FIXTURE)[0])[0].chunks
    wanted = {c.index for c in taken} | {c.index for c in plan}
    assert report.chunks == len(wanted) and report.views == 2 * len(wanted) and report.defaults_checked == 1


# ---- a view that is off is refused and named --------------------------------------------------------------------------------------


def test_a_value_that_is_off_by_a_hundredth_is_refused_and_named_with_the_first_difference(results, catalog):
    shard = ShardFile(results / SLUG / "wiki-own.json")
    row = shard.row("OGR", "tank", 4, "dw")
    shard.set_value(row, round(row[5] + 0.01, 2))
    shard.save()
    with pytest.raises(ReleaseRefused) as raised:
        check(results, catalog, only(results, "wiki-own", "tank", "dw", 4))
    text = str(raised.value)
    assert re.search(r"1 of \d+ views differ", text), text
    assert f"{SLUG} L50 wiki/own OGR tank dw +4: F: shard {row[5]}, service {round(row[5] - 0.01, 2)}" in text
    assert "IKS" not in text, "the other race of the chunk is right and is not named"


def test_a_kit_with_a_place_swapped_for_a_worse_item_is_refused_and_named(results, catalog, engine):
    shard = ShardFile(results / SLUG / "wiki-own.json")
    row = shard.row("OGR", "tank", 4, "dw")
    kit = shard.kit(row)
    request = lambda names: KitRequest(want="value", trio=SLUG, level=50, race="OGR", role="tank", buffs="own", evidence="wiki", kit=tuple(names))  # noqa: E731
    names = [None if key is None else f"{key}@4" for key in kit]
    best = engine.kit(request(names))
    assert best["left"] == []
    swapped = None
    for place in ("NECK", "SHOULDERS", "ARMS", "BACK", "HANDS", "CHEST", "LEGS", "FEET", "WAIST", "FACE", "HEAD"):
        at = PLACES.index(place)
        for record in shard.doc["items"]:
            key = record[0]
            if key in kit or place not in record[2]:
                continue
            trial = list(names)
            trial[at] = f"{key}@4"
            valued = engine.kit(request(trial))
            if valued["left"] == [] and sp._exact(valued["F"]) < sp._exact(best["F"]):
                swapped = (place, key)
                break
        if swapped:
            break
    assert swapped is not None, "the fixture has an item that can stand in a place and is worth less than the item the kit has there"
    shard.set_place(row, *swapped)
    shard.save()
    with pytest.raises(ReleaseRefused) as raised:
        check(results, catalog, only(results, "wiki-own", "tank", "dw", 4))
    text = str(raised.value)
    assert re.search(r"1 of \d+ views differ", text), text
    assert re.search(rf"{SLUG} L50 wiki/own OGR tank dw \+4: kit: the service values the shard's kit with the shard's buffs at [0-9.]+ \(\d+/\d+\), its best kit at [0-9.]+ \(\d+/\d+\)", text), text


def test_a_kit_of_the_same_value_that_is_another_kit_passes_and_is_counted(results, catalog):
    shard = ShardFile(results / SLUG / "wiki-own.json")
    row = shard.row("OGR", "tank", 4, "dw")
    kit = shard.kit(row)
    ears = [PLACES.index("EAR1"), PLACES.index("EAR2")]
    assert kit[ears[0]] != kit[ears[1]] and None not in (kit[ears[0]], kit[ears[1]]), "the fixture's kit has two different earrings"
    kit[ears[0]], kit[ears[1]] = kit[ears[1]], kit[ears[0]]
    shard.set_kit(row, kit)
    shard.save()
    assert shard.kit(row) == kit
    report = check(results, catalog, only(results, "wiki-own", "tank", "dw", 4))
    assert report.problems == [] and report.defaults == [] and report.another_kit == 1  # (the service names the kit it had, the shard another: worth exactly as much)


def test_a_view_the_service_cannot_answer_is_named_and_the_check_goes_on(results, catalog):
    for name in ("strict-own", "strict-group", "wiki-own", "wiki-group"):
        edit(results / SLUG / f"{name}.json", lambda document: document.update(level=55))  # (the service has the frozen level, 50)
    with pytest.raises(ReleaseRefused) as raised:
        check(results, catalog, only(results, "wiki-own", "tank", "dw", 4))
    text = str(raised.value)
    assert re.search(r"(\d+) of \1 views differ", text) and "the service refuses the view (unknown-level)" in text and f"{SLUG} L55 wiki/own IKS tank dw +4" in text


def test_a_kit_that_wears_a_held_item_is_refused_by_the_service_and_named(results, catalog):
    shard = ShardFile(results / SLUG / "wiki-own.json")
    row = shard.row("OGR", "tank", 4, "dw")
    held = shard.kit(row)[PLACES.index("WAIST")]
    chunk = next(c for c in sp.chunks_of(sp.read_trios(results)) if (c.shard, c.role, c.setup, c.tier) == ("wiki-own", "tank", "dw", 4))
    engine = Engine(Settings(catalog_path=str(catalog), tables_root=str(frozen.ROOT), held_keys=(held,)))
    differences, best, _ = sp.check_view(engine, chunk, chunk.rows[0])
    assert best is not None and "the service refuses the shard's kit with its buffs (bad-kit)" in differences, differences  # (the service holds the item out of every kit it takes as it is: a shard that wears one is refused)


def test_buffs_that_are_not_the_ones_the_kit_is_worth_most_with_are_named(results, catalog):
    """The kit is valued with the buffs the shard names for it: a shard whose list lacks a buff its kit is worth more with is worth less than the service's best kit."""
    shard = ShardFile(results / SLUG / "wiki-own.json")
    row = shard.row("OGR", "tank", 4, "dw")
    ids = shard.doc["buff_sets"][row[8]]
    assert ids, "the kit has a buff in the fixture"
    shard.doc["buff_sets"][row[8]] = ids[1:]  # (a buff of the kit taken out of its list: every row that names the list is worth less)
    shard.save()
    with pytest.raises(ReleaseRefused) as raised:
        check(results, catalog, only(results, "wiki-own", "tank", "dw", 4))
    text = str(raised.value)
    assert f"{SLUG} L50 wiki/own OGR tank dw +4: kit: the service values the shard's kit with the shard's buffs at " in text, text


# ---- defaults.json ----------------------------------------------------------------------------------------------------------------


def run_defaults(results, catalog, change):
    edit(results / SLUG / "defaults.json", change)
    with pytest.raises(ReleaseRefused) as raised:
        check(results, catalog, "0/1000")
    return str(raised.value)


def test_a_value_of_defaults_that_is_off_is_named(results, catalog):
    def change(document):
        document["races"][0]["F"] = round(document["races"][0]["F"] + 0.01, 2)

    text = run_defaults(results, catalog, change)
    assert re.search(r"0 of \d+ views differ from their shard, and 1 value of defaults\.json differs", text), text
    assert f"defaults.json {SLUG} L50 OGR tank +4 strict/own: F: file " in text


def test_the_default_race_the_runner_up_and_the_margin_are_held_to_the_service(results, catalog):
    def change(document):
        document["race"], document["runner_up_race"], document["margin"] = "IKS", "OGR", round(document["margin"] + 1, 2)

    text = run_defaults(results, catalog, change)
    assert f"defaults.json {SLUG} L50: default race: file IKS, service OGR" in text
    assert f"defaults.json {SLUG} L50: runner-up race: file OGR, service IKS" in text
    assert f"defaults.json {SLUG} L50: margin: file {round(459.22 + 1, 2)}, service 459.22" in text


def test_the_best_setup_of_a_race_is_held_to_the_service(results, catalog):
    def change(document):
        document["races"][1]["setup"] = "2h"

    assert f"defaults.json {SLUG} L50 IKS tank +4 strict/own: best setup: file 2h, service dw" in run_defaults(results, catalog, change)


# ---- the numbering of the chunks and the samples ----------------------------------------------------------------------------------------


def test_the_chunks_are_numbered_in_the_order_of_the_shards_the_roles_the_setups_and_the_tiers():
    trios = sp.read_trios(FIXTURE)
    chunks = sp.chunks_of(trios)
    assert [c.index for c in chunks] == list(range(CHUNKS)) and [shard.name for shard in trios[0].shards] == ["strict-own", "strict-group", "wiki-own", "wiki-group"]
    first = chunks[:9]
    assert [(c.shard, c.role, c.setup, c.tier) for c in first] == [
        ("strict-own", "tank", "1h-shield", 0), ("strict-own", "tank", "1h-shield", 4), ("strict-own", "tank", "2h", 0), ("strict-own", "tank", "2h", 4), ("strict-own", "tank", "dw", 0),
        ("strict-own", "tank", "dw", 4), ("strict-own", "tank", "ranged", 0), ("strict-own", "tank", "ranged", 4), ("strict-own", "melee", "2h", 0),
    ]  # fmt: skip
    assert sum(len(c.rows) for c in chunks) == VIEWS


def test_the_chunks_are_numbered_as_the_browser_parity_numbers_them():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is needed")
    script = (
        "import {readResults, chunksOf} from './tests-js/shard-results.mjs';"
        "const r = readResults(process.argv[1]);"
        "console.log(JSON.stringify(chunksOf(r).map(u => [u.index, u.trio.slug, u.level.level, u.shard.name, u.chunk.role, u.chunk.setup, u.chunk.tier, u.chunk.rows.length])));"
    )
    done = subprocess.run([node, "--input-type=module", "-e", script, str(FIXTURE)], cwd=REPO, capture_output=True, text=True, encoding="utf-8", check=False)
    assert done.returncode == 0, done.stderr[-400:]
    ours = [[c.index, c.trio, c.level, c.shard, c.role, c.setup, c.tier, len(c.rows)] for c in sp.chunks_of(sp.read_trios(FIXTURE))]
    assert json.loads(done.stdout) == ours


@pytest.mark.parametrize("count", [1, 2, 3, 7])
def test_the_samples_of_a_count_take_every_chunk_that_no_plan_holds_exactly_once(count):
    trios = sp.read_trios(FIXTURE)
    plan = {c.index for p in sp.plans_of(trios[0]) for c in p.chunks}
    taken: dict[int, int] = {}
    for offset in range(count):
        units = sp.work_of(trios, f"{offset}/{count}")
        for unit in units:
            for chunk in unit.chunks:
                if unit.plan is None:
                    taken[chunk.index] = taken.get(chunk.index, 0) + 1
        assert sum(unit.plan is not None for unit in units) == 1 and {c.index for u in units if u.plan for c in u.chunks} == plan  # (every sample holds the defaults)
    assert taken == {index: 1 for index in range(CHUNKS) if index not in plan}


def test_a_sample_or_a_number_of_processes_that_is_not_one_is_refused(results, catalog):
    for bad in ("5", "a/b", "3/3", "0/0", "-1/4", "", None):
        with pytest.raises(ReleaseRefused, match="sample"):
            check(results, catalog, bad)
    for bad in (0, -1, 1.5, True):
        with pytest.raises(ReleaseRefused, match="parity processes"):
            check(results, catalog, "0/1000", processes=bad)


def test_results_that_are_not_a_release_of_shards_are_refused_by_name(results, catalog, tmp_path):
    with pytest.raises(ReleaseRefused, match="does not exist"):
        sp.read_trios(tmp_path / "nowhere")
    (tmp_path / "empty").mkdir()
    with pytest.raises(ReleaseRefused, match="holds no trio"):
        sp.read_trios(tmp_path / "empty")
    edit(results / SLUG / "wiki-group.json", lambda document: document.update(trio="clr-dru-enc"))
    with pytest.raises(ReleaseRefused, match=rf"{SLUG}/wiki-group.json: names another trio"):
        sp.read_trios(results)
    (results / SLUG / "wiki-group.json").write_text("{", encoding="utf-8")
    with pytest.raises(ReleaseRefused, match=rf"{SLUG}/wiki-group.json cannot be read"):
        sp.read_trios(results)


def test_a_catalog_or_tables_the_service_refuses_is_refused_in_its_own_words(results, catalog, tmp_path):
    with pytest.raises(ReleaseRefused, match="the service cannot start on this release: the tables root is not a folder"):
        check(results, catalog, "0/1000", tables_root=tmp_path / "no-such-root")
    with pytest.raises(ReleaseRefused, match="the service cannot start on this release"):
        check(results, tmp_path / "no-such-catalog.json", "0/1000")


# ---- the haste of a row ------------------------------------------------------------------------------------------------------------------------


def test_a_haste_that_is_not_the_haste_the_shards_kit_counts_is_refused_and_named_with_both_values(results, catalog):
    shard = ShardFile(results / SLUG / "wiki-own.json")
    row = shard.row("OGR", "tank", 4, "dw")
    was = row[9]
    row[9] = was + 7
    shard.save()
    with pytest.raises(ReleaseRefused) as raised:
        check(results, catalog, only(results, "wiki-own", "tank", "dw", 4))
    text = str(raised.value)
    assert re.search(r"1 of \d+ views differ", text), text
    assert f"{SLUG} L50 wiki/own OGR tank dw +4: haste assumed: shard {was + 7}, service counts {was}" in text, text
    assert "IKS" not in text, "the other race of the chunk is right and is not named"


def test_every_row_of_the_committed_results_names_the_haste_its_kit_counts(catalog, engine):
    trios = sp.read_trios(FIXTURE)
    hastes = set()
    for chunk in sp.chunks_of(trios):
        for row in chunk.rows:
            request = KitRequest(
                want="motes", trio=chunk.trio, level=chunk.level, race=row.race, role=chunk.role, buffs=chunk.buffs, evidence=chunk.evidence, kit=tuple(sp._kit_names(row.kit, chunk.tier)),
                deity=chunk.deity, setup=chunk.setup, chosen=row.buffs, motes=0,
            )
            assert sp.counted_haste(engine, request) == row.haste, sp.view_name(chunk, row.race)
            hastes.add(row.haste)
    assert len(hastes) > 1, "the fixture has views that count different hastes"


def test_the_haste_is_counted_with_the_buffs_the_shard_names_for_the_kit(catalog):
    """The invented buffs give no haste, so the service here is one whose buffs give 40 whenever one is on: the haste the check counts is the one with the shard's own buffs."""

    class Buffs:
        def __init__(self, buffset):
            self.buffset = buffset

        def __getattr__(self, name):
            return getattr(self.buffset, name)

        def totals(self, chosen):
            return {**self.buffset.totals(chosen), **({"haste": 40} if chosen else {})}

    class Hasty(Engine):
        def _kit_view(self, asked):
            ctx, profile, buffset = super()._kit_view(asked)
            return ctx, profile, Buffs(buffset)

    hasty = Hasty(Settings(catalog_path=str(catalog), tables_root=str(frozen.ROOT)))
    chunk = next(c for c in sp.chunks_of(sp.read_trios(FIXTURE)) if (c.shard, c.role, c.setup, c.tier) == ("wiki-group", "tank", "dw", 4))
    row = chunk.rows[0]
    assert row.buffs, "the kit of the shard has buffs"
    request = lambda chosen: KitRequest(  # noqa: E731
        want="motes", trio=SLUG, level=50, race=row.race, role="tank", buffs="group", evidence="wiki", kit=tuple(sp._kit_names(row.kit, chunk.tier)), deity=chunk.deity, setup="dw", chosen=chosen, motes=0,
    )
    assert sp.counted_haste(hasty, request(())) == row.haste and sp.counted_haste(hasty, request(row.buffs)) == row.haste + 40
    differences, _, _ = sp.check_view(hasty, chunk, row)
    assert f"haste assumed: shard {row.haste}, service counts {row.haste + 40}" in differences, differences
    assert not any(text.startswith("haste") for text in sp.check_view(hasty, chunk, replace(row, buffs=()))[0])


# ---- no silent pass ---------------------------------------------------------------------------------------------------------------------------


def test_a_race_of_defaults_that_the_shard_has_no_value_for_is_named_and_not_skipped(results, catalog):
    def change(document):
        document["races"].append({"race": "ZZZ", "legal": True, "F": 1.0, "setup": "dw"})

    text = run_defaults(results, catalog, change)
    assert f"defaults.json {SLUG} L50 ZZZ tank +4 strict/own: " in text and "no value" in text, text
    assert re.search(r"0 of \d+ views differ from their shard, and 1 value of defaults\.json differs", text), text


def test_defaults_that_were_not_checked_for_every_trio_planned_refuse_the_check(results, catalog, monkeypatch):
    real = sp.check_unit

    def forgets(engine, unit):
        found = real(engine, unit)
        found.defaults_checked = 0
        return found

    monkeypatch.setattr(sp, "check_unit", forgets)
    with pytest.raises(ReleaseRefused, match=r"and defaults\.json for 0 of the 1 trios"):
        check(results, catalog, "0/1000")


def test_views_that_were_not_checked_are_views_the_check_refuses(results, catalog, monkeypatch):
    real = sp.check_unit

    def forgets(engine, unit):
        found = real(engine, unit)
        found.views -= 1
        return found

    monkeypatch.setattr(sp, "check_unit", forgets)
    with pytest.raises(ReleaseRefused, match=r"did not check all it planned: (\d+) of the (?!\1\b)\d+ views, and defaults\.json for 1 of the 1 trios"):
        check(results, catalog, "0/1000")


def test_a_check_that_plans_no_view_is_refused_and_does_not_pass(results, catalog):
    (results / SLUG / "defaults.json").unlink()  # (no default view is planned either)
    assert sp.work_of(sp.read_trios(results), "57/1000") == [] and CHUNKS < 57
    with pytest.raises(ReleaseRefused, match="no view is planned"):
        check(results, catalog, "57/1000")


# ---- what a failure is called -----------------------------------------------------------------------------------------------------------------


class Pool:
    """A pool that runs each task where it is submitted, with the initializer run first (what a pool of processes does, in this process, so that a test can break what runs in it)."""

    def __init__(self, max_workers, mp_context=None, initializer=None, initargs=()):
        initializer(*initargs)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def submit(self, function, *arguments):
        future: Future = Future()
        try:
            future.set_result(function(*arguments))
        except Exception as error:  # noqa: BLE001
            future.set_exception(error)
        return future


class DeadPool(Pool):
    """A pool whose workers die with the first task."""

    def submit(self, function, *arguments):
        future: Future = Future()
        future.set_exception(BrokenProcessPool("a child process terminated abruptly"))
        return future


class UnreadablePool(Pool):
    """A pool whose answers cannot be read back (a fault that is none of the check's)."""

    def submit(self, function, *arguments):
        future: Future = Future()
        future.set_exception(RuntimeError("the answer cannot be read"))
        return future


@pytest.fixture
def two_trios(results):
    """The results with a second trio folder (a copy of the first, under its own name), so that a pool has two trios to divide."""
    shutil.copytree(results / SLUG, results / "clr-dru-enc")
    for path in (results / "clr-dru-enc").glob("*.json"):
        if path.name != "engine-l50.json":
            edit(path, lambda document: document.update(trio="clr-dru-enc"))
    return results


def test_a_worker_that_dies_is_refused_in_those_words(two_trios, catalog, monkeypatch):
    monkeypatch.setattr(sp, "ProcessPoolExecutor", DeadPool)
    with pytest.raises(ReleaseRefused, match="a worker process died during the service parity") as raised:
        check(two_trios, catalog, "0/1000", processes=2)
    assert "cannot start" not in str(raised.value)


def test_an_error_that_is_none_of_a_views_or_a_trios_ends_as_a_refusal_with_its_cause(two_trios, catalog, monkeypatch):
    monkeypatch.setattr(sp, "ProcessPoolExecutor", UnreadablePool)
    with pytest.raises(ReleaseRefused) as raised:
        check(two_trios, catalog, "0/1000", processes=2)
    assert "RuntimeError: the answer cannot be read" in str(raised.value) and "cannot start" not in str(raised.value)
    assert isinstance(raised.value.__cause__, RuntimeError)


def test_an_error_while_a_view_is_checked_is_that_views_failure_and_not_a_service_that_cannot_start(results, catalog, monkeypatch):
    def breaks(engine, chunk, row):
        raise ValueError("a value that cannot be read")

    monkeypatch.setattr(sp, "check_view", breaks)
    with pytest.raises(ReleaseRefused) as raised:
        check(results, catalog, only(results, "wiki-own", "tank", "dw", 4))
    text = str(raised.value)
    assert f"{SLUG} L50 wiki/own OGR tank dw +4: the service stopped: ValueError" in text and "cannot start" not in text, text


def test_an_error_while_the_defaults_of_a_trio_are_checked_is_that_trios_failure(results, catalog, monkeypatch):
    def breaks(plan, seen):
        raise ValueError("a value that cannot be read")

    monkeypatch.setattr(sp, "_check_defaults", breaks)
    with pytest.raises(ReleaseRefused) as raised:
        check(results, catalog, "0/1000")
    text = str(raised.value)
    assert f"defaults.json {SLUG} L50: the check stopped: ValueError" in text and "cannot start" not in text, text


@pytest.mark.parametrize("processes", [1, 2])
def test_an_error_while_a_trio_is_checked_is_that_trios_failure_in_a_pool_or_without_one(two_trios, catalog, monkeypatch, processes):
    def breaks(engine, unit):
        raise ValueError("a value that cannot be read")

    monkeypatch.setattr(sp, "ProcessPoolExecutor", Pool)
    monkeypatch.setattr(sp, "check_unit", breaks)
    with pytest.raises(ReleaseRefused) as raised:
        check(two_trios, catalog, "0/1000", processes=processes)
    text = str(raised.value)
    assert f"{SLUG}: the check stopped: ValueError" in text and "clr-dru-enc: the check stopped: ValueError" in text and "cannot start" not in text, text


# ---- a solve that is stopped by time ----------------------------------------------------------------------------------------------------------


def test_the_limit_of_a_solve_is_one_that_a_correct_view_does_not_reach(catalog):
    asked: list[int] = []

    class Spy(Engine):
        def best_kit(self, request):
            asked.append(request.budget_ms)
            return super().best_kit(request)

    chunk = next(c for c in sp.chunks_of(sp.read_trios(FIXTURE)) if (c.shard, c.role, c.setup, c.tier) == ("wiki-own", "tank", "dw", 4))
    sp.check_view(Spy(Settings(catalog_path=str(catalog), tables_root=str(frozen.ROOT))), chunk, chunk.rows[0])
    assert asked == [sp.BUDGET_MS] and sp.BUDGET_MS >= 10 * schema.MAX_BUDGET_MS, "ten times the most that the service gives a visitor's solve"


def test_a_solve_that_is_stopped_by_time_is_counted_by_itself_and_is_not_a_difference(results, engine, monkeypatch):
    monkeypatch.setattr(sp, "BUDGET_MS", 1)  # (no solve of a view ends in a millisecond)
    chunk = next(c for c in sp.chunks_of(sp.read_trios(results)) if (c.shard, c.role, c.setup, c.tier) == ("wiki-own", "tank", "dw", 4))
    done = sp.check_unit(engine, sp.Unit(SLUG, (chunk,), None))
    assert done.views == len(chunk.rows) and len(done.stopped) == len(chunk.rows) and done.problems == []
    assert all("stopped by time" in problem.first and "0.001 s" in problem.first for problem in done.stopped)


def test_a_solve_that_is_stopped_by_time_still_refuses_the_release_and_says_so(results, catalog, monkeypatch):
    monkeypatch.setattr(sp, "BUDGET_MS", 1)
    with pytest.raises(ReleaseRefused) as raised:
        check(results, catalog, only(results, "wiki-own", "tank", "dw", 4))
    text = str(raised.value)
    assert re.search(r"0 of \d+ views differ from their shard, (and )?\d+ stopped by time \(the limit of a solve is 0\.001 s\)", text), text
    assert f"{SLUG} L50 wiki/own OGR tank dw +4: stopped by time" in text, text


def test_the_report_of_a_check_that_passed_names_its_slowest_view_and_the_views_stopped_by_time(whole):
    text = whole.summary("0/1")
    assert whole.stopped == [] and ", 0 stopped by time, " in text
    assert whole.slowest_seconds > 0 and re.search(rf"the slowest view [0-9.]+ s \({SLUG} L50 \S+ \S+ \S+ \S+ \+\d\)", text), text
