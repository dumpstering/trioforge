"""The site build with several jobs: what is built is the same, byte for byte, whatever the number of jobs, and ``--jobs 1`` is the build in one process and one thread."""

from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path

import frozen
import pytest
from test_site_build import MANIFEST, RESULTS, make_changelog, need_node, run_build

from trioforge.site import build


def tree(folder: Path) -> dict[str, str]:
    """Every file of a built folder by its name, with the SHA-256 of its bytes."""
    return {path.relative_to(folder).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(folder.rglob("*")) if path.is_file()}


def test_a_gzip_size_is_worked_out_once_and_is_the_same_on_threads(monkeypatch):
    contents = [bytes([n % 7]) * (3000 + n) + b"%d" % (n % 5) for n in range(40)]  # (some equal, some not)
    asked: list[int] = []
    real = build._gzip_size

    def counted(content: bytes) -> int:
        asked.append(len(content))
        return real(content)

    monkeypatch.setattr(build, "_gzip_size", counted)
    for jobs in (1, 4):
        asked.clear()
        sizes = build._GzipSizes(jobs)
        sizes.fill(contents)
        got = [sizes(content) for content in contents + contents]
        assert got == [len(gzip.compress(content, 9, mtime=0)) for content in contents + contents]
        assert len(asked) == len(set(contents))  # (once for each different content, however often it is asked for)


def test_the_figures_of_the_budgets_and_the_files_do_not_depend_on_the_jobs(tmp_path):
    need_node()
    made = {}
    for jobs in (1, 4):
        out = tmp_path / f"dist-{jobs}"
        summary = run_build(out, tmp_path, noindex=True, jobs=jobs)
        made[jobs] = (summary.sizes, summary.pages, summary.files, tree(out))
    assert made[1] == made[4]


@pytest.mark.parametrize("value", ["0", "-2"])
def test_a_number_of_jobs_below_one_is_refused(tmp_path, capsys, value):
    code = build.main(["--results", str(RESULTS), "--out", str(tmp_path / "dist"), "--noindex", "--sources-manifest", str(MANIFEST), "--rules", str(frozen.RULES_FILE), "--racials", str(frozen.RACIALS), "--changelog", str(make_changelog(tmp_path)), "--jobs", value])
    assert code == 2
    message = capsys.readouterr().err
    assert "jobs" in message and "\n" not in message.strip()
    assert not (tmp_path / "dist").exists()


def test_the_default_number_of_jobs_leaves_two_processors_free_and_is_at_least_one(monkeypatch):
    for processors, wanted in ((24, 22), (4, 2), (3, 1), (2, 1), (1, 1), (None, 1)):
        monkeypatch.setattr(build.os, "cpu_count", lambda processors=processors: processors)
        assert build.default_jobs() == wanted


SITE = {f"{folder}/page-{n}/index.html": f"<p>{folder} {n}</p>".encode() * (n + 1) for folder in ("trio", "item", "zone") for n in range(30)} | {"index.html": b"<p>home</p>", "assets/app.js": b"1", "data/a/b/c.json": b"{}"}


@pytest.mark.parametrize("jobs", [1, 3, 16])
def test_the_files_are_written_the_same_whatever_the_number_of_jobs(tmp_path, jobs):
    out = tmp_path / "dist"
    build._write(out, SITE, jobs)
    assert tree(out) == {name: hashlib.sha256(content).hexdigest() for name, content in SITE.items()}
    assert sorted(path.name for path in tmp_path.iterdir()) == ["dist", "dist.trioforge-build"]


def test_a_file_that_cannot_be_written_on_threads_leaves_the_old_output_as_it_was(tmp_path, monkeypatch):
    out = tmp_path / "dist"
    build._write(out, {"index.html": b"<p>old</p>"})
    real = Path.write_bytes

    def flaky(self, data):
        if self.parent.name == "page-7":
            raise OSError(28, "No space left on device")
        return real(self, data)

    monkeypatch.setattr(Path, "write_bytes", flaky)
    with pytest.raises(OSError, match="No space"):
        build._write(out, SITE, 4)
    monkeypatch.undo()
    assert tree(out) == {"index.html": hashlib.sha256(b"<p>old</p>").hexdigest()}
    assert sorted(path.name for path in tmp_path.iterdir()) == ["dist", "dist.trioforge-build"]  # (no folder of the build's own left)


# ---- the work that processes share ------------------------------------------------------------------------------------------------------------


def make_trios(tmp_path: Path, slugs: tuple[str, ...]) -> Path:
    """The fixture results with copies of their trio under the addresses of other trios, as ``preview_trios.py`` makes them (the files name their trio, so each copy says so), in a folder of the test."""
    import json
    import shutil

    import preview_trios

    results = tmp_path / "results"
    shutil.copytree(RESULTS, results)
    for slug in slugs:
        folder = results / slug
        shutil.copytree(results / "pal-mnk-ber", folder)
        codes = [code.upper() for code in slug.split("-")]
        for path in folder.rglob("*.json"):
            document = json.loads(path.read_text(encoding="utf-8"))
            if path.name == "engine-l50.json":
                document["trio"] = document["profile_common"]["trio"] = codes
            else:
                document["trio"] = slug
                if "classes" in document:
                    document["classes"] = codes
            path.write_text(json.dumps(document), encoding="utf-8")
        preview_trios.reindex(folder / "runnerups")
    return results


def record_the_hand_outs(monkeypatch) -> list[str]:
    """The names of the functions the build hands to its processes, in order (the work is still done: the real :meth:`map` runs)."""
    handed: list[str] = []
    real = build._Workers.map

    def recording(self, function, *arguments):
        handed.append(function.__name__)
        return real(self, function, *arguments)

    monkeypatch.setattr(build._Workers, "map", recording)
    return handed


def test_a_build_whose_trios_are_read_and_made_by_other_processes_is_the_same_byte_for_byte(tmp_path, monkeypatch):
    need_node()
    results = make_trios(tmp_path, ("pal-shd-ber", "pal-shd-enc", "pal-shd-nec", "pal-shd-shm"))
    monkeypatch.setattr(build, "POOL_MIN_TRIOS", 2)
    handed = record_the_hand_outs(monkeypatch)
    made = {}
    for jobs in (1, 3):
        handed.clear()
        out = tmp_path / f"dist-{jobs}"
        summary = run_build(out, tmp_path, noindex=True, results=results, jobs=jobs)
        made[jobs] = (summary.sizes, summary.pages, summary.files, tree(out), list(handed))
    assert made[1][:4] == made[3][:4]
    assert made[1][4] == []  # (one job: nothing is handed out)
    assert made[3][4] == ["_load_trio_task", "_trio_outputs_task"]  # (more: the trios are read by the processes, and then made by them)
    assert made[3][2] > 100


def test_a_build_of_few_trios_does_all_its_work_itself(tmp_path, monkeypatch):
    need_node()
    results = make_trios(tmp_path, ("pal-shd-ber", "pal-shd-enc"))
    handed = record_the_hand_outs(monkeypatch)
    run_build(tmp_path / "dist", tmp_path, noindex=True, results=results, jobs=4)  # (three trios, and the processes are for sixteen or more)
    assert handed == []


def _fail_on_three(number: int) -> int:
    if number in (3, 5):
        raise ValueError(f"no {number}")
    return number * number


def test_the_processes_give_the_work_back_in_the_order_it_was_given_and_the_first_failure_is_the_one_raised():
    numbers = list(range(1, 9))
    with build._Workers(3) as workers:
        assert list(workers.map(abs, numbers)) == numbers
        got = []
        with pytest.raises(ValueError, match="no 3"):  # (the first of the two that fail, in the order of the work, and not the first to finish)
            for result in workers.map(_fail_on_three, numbers):
                got.append(result)
        assert got == [1, 4]
    with build._Workers(1) as workers:
        assert not workers.wants(1000)  # (one job: no processes, however much work there is)


def test_the_pages_of_the_items_and_of_the_zones_made_by_other_processes_are_the_same_byte_for_byte(tmp_path, monkeypatch):
    import json
    import re

    need_node()
    results = make_trios(tmp_path, ("pal-shd-ber", "pal-shd-enc"))
    table = json.loads((results / "items.json").read_text(encoding="utf-8"))
    cap = next(record for record in table["items"] if record["name"] == "Cap of the Archmage")  # (an item no kit wears: it gets a page, and no trio page depends on it)
    other = next(record for record in table["items"] if record is not cap and record["evidence"]["level"] in ("strict", "wiki"))
    cap["name"] = other["name"]  # (two items of one name: the title of each page says its key)
    (results / "items.json").write_text(json.dumps(table), encoding="utf-8")
    monkeypatch.setattr(build, "POOL_MIN_TRIOS", 2)
    monkeypatch.setattr(build, "POOL_MIN_ITEMS", 2)
    monkeypatch.setattr(build, "POOL_MIN_ZONES", 1)
    handed = record_the_hand_outs(monkeypatch)
    made = {}
    for jobs in (1, 3):
        handed.clear()
        out = tmp_path / f"dist-{jobs}"
        summary = run_build(out, tmp_path, noindex=True, results=results, jobs=jobs)
        made[jobs] = (summary.sizes, summary.pages, summary.files, tree(out), list(handed))
    assert made[1][:4] == made[3][:4]
    assert made[1][4] == []
    assert made[3][4] == ["_load_trio_task", "_trio_outputs_task", "_item_pages_task", "_zone_pages_task"]
    assert made[3][2] > 100 and any(name.startswith("zone/") for name in made[3][3])
    for record in (cap, other):
        key = record.get("key") or f"w{record['id']}"
        title = re.search(r"<title>(.*?)</title>", (tmp_path / "dist-3" / "item" / key / "index.html").read_text(encoding="utf-8")).group(1)
        assert f"({key})" in title, (key, title)


# ---- work that goes on beside the build ------------------------------------------------------------------------------------------------------------


def test_work_that_waits_on_another_program_is_started_now_with_jobs_and_done_where_it_is_asked_for_with_one():
    import threading

    started = threading.Event()
    calls: list[tuple[int, int]] = []

    def work(first, second=0):
        calls.append((first, second))
        started.set()
        return first + second

    with build._Workers(1) as workers:
        job = workers.later(work, 1, second=2)
        assert not started.is_set() and calls == []  # (one job: nothing is started)
        assert job.result() == 3 and job.result() == 3 and calls == [(1, 2)]  # (done once, where its value is asked for)
    started.clear()
    calls.clear()
    with build._Workers(3) as workers:
        job = workers.later(work, 4, second=5)
        assert started.wait(10)  # (more jobs: it is going on before anything asks for it)
        assert job.result() == 9 and calls == [(4, 5)]


def test_what_a_piece_of_work_that_goes_on_beside_the_build_raised_is_raised_where_it_is_asked_for():
    def refuse():
        raise build.BuildError("refused")

    for jobs in (1, 3):
        with build._Workers(jobs) as workers:
            job = workers.later(refuse)
            with pytest.raises(build.BuildError, match="^refused$"):
                job.result()


@pytest.mark.parametrize("jobs", [1, 3])
def test_a_refusal_before_the_pages_is_the_same_line_whatever_the_number_of_jobs(tmp_path, jobs):
    (tmp_path / "results").mkdir()
    with pytest.raises(build.BuildError, match="no results"):
        run_build(tmp_path / "dist", tmp_path, results=tmp_path / "results", jobs=jobs)  # (esbuild was started, and its work is waited for and left alone)
    assert not (tmp_path / "dist").exists()


def test_the_command_hands_work_to_processes_when_it_is_the_main_module(tmp_path):
    """``python -m trioforge.site.build`` runs the module as ``__main__``, which the processes of a pool start from again (the spawn method): with the minimum lowered (``TRIOFORGE_POOL_MINIMUM_TRIOS``) the five
    trios of the sample are enough for them, and the site is the same as with one job."""
    import os
    import subprocess
    import sys

    need_node()
    results = make_trios(tmp_path, ("pal-shd-ber", "pal-shd-enc", "pal-shd-nec", "pal-shd-shm"))
    made = {}
    for jobs in (1, 3):
        out = tmp_path / f"cli-{jobs}"
        command = [
            sys.executable, "-m", "trioforge.site.build", "--results", str(results), "--out", str(out), "--noindex", "--sources-manifest", str(MANIFEST), "--rules", str(frozen.RULES_FILE),
            "--racials", str(frozen.RACIALS), "--changelog", str(make_changelog(tmp_path)), "--no-item-catalog", "--jobs", str(jobs),
        ]
        environment = {**os.environ, "TRIOFORGE_POOL_MINIMUM_TRIOS": "2"}
        done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=900, check=False, cwd=build.REPO_ROOT, env=environment)
        assert done.returncode == 0, done.stderr[-500:]
        made[jobs] = tree(out)
    assert made[1] == made[3] and len(made[1]) > 200


@pytest.mark.parametrize(("text", "wanted"), [("", 16), ("5", 5), ("1", 2), ("0", 2), ("-3", 2), ("many", 16), ("2.5", 16)])
def test_the_minimum_of_trios_for_the_processes_is_sixteen_unless_the_variable_says_a_number(monkeypatch, text, wanted):
    monkeypatch.setenv("TRIOFORGE_POOL_MINIMUM_TRIOS", text)
    assert build._pool_minimum() == wanted


# ---- the results that the processes read again are the results that were read and checked ------------------------------------------------------------


def test_the_digest_of_a_trio_folder_follows_the_files_the_build_reads_and_nothing_else(tmp_path):
    results = make_trios(tmp_path, ("pal-shd-ber",))
    folder = results / "pal-shd-ber"
    first = build._trio_folder_digest(folder)
    assert first == build._trio_folder_digest(folder) and len(first) == 64
    (folder / "chunks").mkdir()
    (folder / "chunks" / "scratch.json").write_text("{}", encoding="utf-8")  # (the precompute's own working files are no part of the results)
    (folder / "notes.txt").write_text("a note", encoding="utf-8")
    assert build._trio_folder_digest(folder) == first
    shard = next(folder.glob("*-own.json"))
    original = shard.read_bytes()
    shard.write_bytes(original + b" ")  # (a space after the document: it still reads, and it is another file)
    assert build._trio_folder_digest(folder) != first
    shard.write_bytes(original)
    assert build._trio_folder_digest(folder) == first
    runnerup = next((folder / "runnerups").glob("*.json"))
    runnerup.write_bytes(runnerup.read_bytes() + b" ")
    assert build._trio_folder_digest(folder) != first
    other = results / "pal-shd-enc"
    assert other.name not in str(folder)  # (the name of the folder is the trio: the digest is of what is in it)


class _NoKit:
    """What a process of the pool reads back as the inputs of the trios: it only counts the trios it is asked to make."""

    def __init__(self):
        self.made = []

    def outputs(self, trio):
        self.made.append(trio.meta.slug)
        raise build.BuildError("made")  # (stops at the point where the page would be made)


def test_a_process_that_reads_a_trio_again_refuses_it_when_the_folder_is_not_what_was_read_and_checked(tmp_path, monkeypatch):
    results = make_trios(tmp_path, ("pal-shd-ber",))
    folder = results / "pal-shd-ber"
    version = json.loads(next(folder.glob("*-own.json")).read_text(encoding="utf-8"))["rules_version"]
    trio, digest = build._load_trio_task(str(folder), version)
    assert trio.meta.slug == "pal-shd-ber"
    kit = _NoKit()
    monkeypatch.setattr(build, "_shared", lambda path: kit)
    with pytest.raises(build.BuildError, match="^made$"):  # (the folder is as it was: the trio is made)
        build._trio_outputs_task("kit", str(folder), version, digest)
    assert kit.made == ["pal-shd-ber"]
    robust = folder / "robust.json"
    robust.write_bytes(robust.read_bytes() + b" ")
    with pytest.raises(build.BuildError, match=r"^pal-shd-ber: .*changed"):  # (it is not: the build stops, naming the trio, before a page is made)
        build._trio_outputs_task("kit", str(folder), version, digest)
    assert kit.made == ["pal-shd-ber"]


def test_a_build_whose_results_change_between_the_first_read_and_the_pages_stops_naming_the_trio(tmp_path, monkeypatch):
    need_node()
    results = make_trios(tmp_path, ("pal-shd-ber", "pal-shd-enc", "pal-shd-nec", "pal-shd-shm"))
    monkeypatch.setattr(build, "POOL_MIN_TRIOS", 2)
    real = build._Workers.map

    def changing(self, function, *arguments):
        if function.__name__ == "_trio_outputs_task":  # (after every trio has been read and checked, before the pages are made)
            robust = results / "pal-shd-nec" / "robust.json"
            robust.write_bytes(robust.read_bytes() + b" ")
        return real(self, function, *arguments)

    monkeypatch.setattr(build._Workers, "map", changing)
    with pytest.raises(build.BuildError, match=r"^pal-shd-nec: .*changed"):
        run_build(tmp_path / "dist", tmp_path, noindex=True, results=results, jobs=3)
    assert not (tmp_path / "dist").exists()
