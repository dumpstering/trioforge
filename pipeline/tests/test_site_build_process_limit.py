"""The processes of a build on Windows: ``ProcessPoolExecutor`` takes at most 61 there, so a number of jobs above that (asked for, or the default of a computer with more than 63 processors) must not stop the
build with a traceback: the processes are capped at 61, and a process that cannot be started, or that stops, is a refusal of the build in one line."""

from __future__ import annotations

import concurrent.futures
import os
import sys

import pytest

from trioforge.site import build


def recording_executor(monkeypatch, *, limit: int = 4):
    """Replace the pool of processes by one that notes the number of processes it was asked for and starts few."""
    asked: list[int] = []
    real = concurrent.futures.ProcessPoolExecutor

    class Noting(real):
        def __init__(self, max_workers=None, **keywords):
            asked.append(max_workers)
            super().__init__(max_workers=min(max_workers, limit), **keywords)

    monkeypatch.setattr(build.concurrent.futures, "ProcessPoolExecutor", Noting)
    return asked


def test_the_most_processes_is_61_on_windows_and_unlimited_elsewhere():
    assert build._process_limit() == (61 if sys.platform == "win32" else None)


def test_the_default_number_of_jobs_never_asks_for_more_processes_than_windows_has(monkeypatch):
    monkeypatch.setattr(build.os, "cpu_count", lambda: 128)
    monkeypatch.setattr(build, "_process_limit", lambda: 61)
    assert build.default_jobs() == 61
    monkeypatch.setattr(build, "_process_limit", lambda: None)
    assert build.default_jobs() == 126
    monkeypatch.setattr(build, "_process_limit", lambda: 61)
    monkeypatch.setattr(build.os, "cpu_count", lambda: 24)
    assert build.default_jobs() == 22


@pytest.mark.parametrize(("limit", "jobs", "wanted"), [(61, 100, 61), (61, 61, 61), (61, 8, 8), (None, 100, 100)])
def test_a_pool_on_windows_has_at_most_61_processes(monkeypatch, limit, jobs, wanted):
    asked = recording_executor(monkeypatch)
    monkeypatch.setattr(build, "_process_limit", lambda: limit)
    with build._Workers(jobs) as workers:
        assert list(workers.map(abs, list(range(-150, 0)))) == list(range(150, 0, -1))
    assert asked == [wanted]


def test_a_pool_that_cannot_be_started_is_a_refusal_of_the_build_in_one_line(monkeypatch):
    def refuse(*arguments, **keywords):
        raise ValueError("max_workers must be <= 61")

    monkeypatch.setattr(build.concurrent.futures, "ProcessPoolExecutor", refuse)
    with build._Workers(4) as workers:
        with pytest.raises(build.BuildError) as stopped:
            list(workers.map(abs, [1, 2, 3]))
    assert "\n" not in str(stopped.value) and "--jobs 1" in str(stopped.value)


def test_a_process_that_stops_without_an_answer_is_a_refusal_of_the_build_and_not_a_traceback():
    with build._Workers(2) as workers:
        with pytest.raises(build.BuildError) as stopped:
            list(workers.map(os._exit, [3, 3, 3]))
    assert "\n" not in str(stopped.value) and "--jobs 1" in str(stopped.value)


def test_a_number_of_jobs_far_above_the_processors_builds_the_fixture(tmp_path):
    import frozen
    from test_site_build import MANIFEST, RESULTS, make_changelog, need_node

    need_node()
    code = build.main(
        [
            "--results", str(RESULTS), "--out", str(tmp_path / "dist"), "--noindex", "--sources-manifest", str(MANIFEST), "--rules", str(frozen.RULES_FILE), "--racials", str(frozen.RACIALS),
            "--changelog", str(make_changelog(tmp_path)), "--no-item-catalog", "--jobs", "500",
        ]
    )
    assert code == 0 and (tmp_path / "dist" / "index.html").is_file()
