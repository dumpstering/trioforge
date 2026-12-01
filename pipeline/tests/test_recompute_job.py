"""Tests of the job and the summary of ``trioforge.recompute``: one share of the batch run on a runner, and the page that sums a run up.

The batch is a fake that answers as the real one does (exit code, the last line of its errors, whether it ran out of time) and takes the seconds it is told to from a fake clock, so
nothing here solves anything or waits.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pytest

from trioforge import recompute

FIRST, SECOND, THIRD = "war-clr-pal", "war-clr-rng", "war-clr-shd"


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class FakeBatch:
    """Stands in for ``python -m trioforge.precompute``: given the command and the seconds left, it answers ``(exit code, the last line of its errors, whether it ran out
    of time)``. It leaves a folder for the trio, as the real one does even when it fails (the job takes a failed trio's folder away)."""

    def __init__(self, clock, answers=None, seconds=100.0):
        self.clock, self.answers, self.seconds = clock, dict(answers or {}), seconds
        self.commands, self.timeouts = [], []

    def __call__(self, command, timeout):
        slug = command[command.index("--trio") + 1]
        out = Path(command[command.index("--out") + 1])
        self.commands.append(command)
        self.timeouts.append(timeout)
        code, error, timed_out = self.answers.get(slug, (0, "", False))
        self.clock.now += min(self.seconds, timeout) if timed_out else self.seconds
        folder = out / slug
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "defaults.json").write_text("{}", encoding="utf-8")
        return code, error, timed_out


def _job(tmp_path, trios, answers=None, seconds=100.0, budget=recompute.JOB_BUDGET_SECONDS):
    clock = Clock()
    batch = FakeBatch(clock, answers, seconds)
    report = tmp_path / "job-report.json"
    results = recompute.run_job(
        "007", trios, out=tmp_path / "results", report=report, runner=batch, clock=clock, budget_seconds=budget, say=lambda line: None
    )
    return results, batch, json.loads(report.read_text(encoding="utf-8"))


# ---- the command -----------------------------------------------------------------------------------------------------------------------------------------


def test_the_batch_command_runs_one_trio_with_four_processes_into_the_folder_of_the_job_and_narrows_nothing_but_the_evidence_level():
    out = Path("build") / "results"
    command = recompute.batch_command(FIRST, out, None, "wiki")
    assert command[0] == sys.executable
    assert command[1:] == ["-m", "trioforge.precompute", "--trio", FIRST, "--out", str(out), "--processes", "4", "--evidence", "wiki"]
    assert recompute.PROCESSES == 4
    assert recompute.batch_command(FIRST, out, (0, 4, 10), "wiki")[-2:] == ["--tiers", "0,4,10"]


# ---- the job ---------------------------------------------------------------------------------------------------------------------------------------------


def test_a_job_runs_its_trios_in_order_and_reports_each_with_its_seconds(tmp_path):
    results, batch, report = _job(tmp_path, [FIRST, SECOND, THIRD], seconds=120.0)
    assert [command[command.index("--trio") + 1] for command in batch.commands] == [FIRST, SECOND, THIRD]
    assert [(r.trio, r.status, r.seconds) for r in results] == [(FIRST, "done", 120.0), (SECOND, "done", 120.0), (THIRD, "done", 120.0)]
    assert report["job"] == "007" and report["seconds"] == 360.0
    assert [(t["trio"], t["status"]) for t in report["trios"]] == [(FIRST, "done"), (SECOND, "done"), (THIRD, "done")]
    assert all((tmp_path / "results" / slug / "defaults.json").is_file() for slug in (FIRST, SECOND, THIRD))
    assert recompute.job_exit_code(results) == 0


def test_a_trio_that_fails_does_not_stop_the_others_and_its_folder_is_not_left_to_be_uploaded(tmp_path):
    results, _, report = _job(tmp_path, [FIRST, SECOND, THIRD], answers={SECOND: (2, "error: the item catalog was not found", False)})
    assert [r.status for r in results] == ["done", "failed", "done"]
    assert results[1].note == "error: the item catalog was not found"
    assert not (tmp_path / "results" / SECOND).exists()
    assert (tmp_path / "results" / FIRST).is_dir() and (tmp_path / "results" / THIRD).is_dir()
    assert recompute.job_exit_code(results) == 1
    assert report["trios"][1] == {"trio": SECOND, "status": "failed", "seconds": 100.0, "note": "error: the item catalog was not found"}


def test_a_trio_that_ends_with_a_failed_check_is_named_but_its_files_are_kept(tmp_path):
    results, _, _ = _job(tmp_path, [FIRST], answers={FIRST: (1, "", False)})
    assert results[0].status == "violations"
    assert (tmp_path / "results" / FIRST / "defaults.json").is_file()
    assert recompute.job_exit_code(results) == 1


def test_the_seconds_a_trio_may_take_are_what_is_left_of_the_budget_and_a_trio_that_runs_out_is_named_and_taken_away(tmp_path):
    results, batch, _ = _job(tmp_path, [FIRST, SECOND, THIRD], answers={SECOND: (-9, "", True)}, seconds=200.0, budget=250.0)
    assert [r.status for r in results] == ["done", "timeout", "skipped"]
    assert batch.timeouts == [250.0, 50.0]  # (the second gets what is left)
    assert results[1].seconds == 50.0
    assert not (tmp_path / "results" / SECOND).exists() and not (tmp_path / "results" / THIRD).exists()
    assert "time" in results[2].note
    assert recompute.job_exit_code(results) == 1


def test_a_trio_is_not_started_when_the_budget_is_used_up(tmp_path):
    results, batch, _ = _job(tmp_path, [FIRST, SECOND], seconds=300.0, budget=300.0)
    assert [r.status for r in results] == ["done", "skipped"]
    assert len(batch.commands) == 1


def test_the_job_refuses_a_trio_that_is_not_in_the_list_and_runs_nothing(tmp_path):
    clock = Clock()
    batch = FakeBatch(clock)
    with pytest.raises(recompute.Refused):
        recompute.run_job("000", [FIRST, "war-clr-pal; id"], out=tmp_path / "r", report=tmp_path / "j.json", runner=batch, clock=clock, say=lambda line: None)
    assert batch.commands == []
    assert not (tmp_path / "j.json").exists()


def test_the_job_trios_are_a_list_of_slugs_separated_by_single_spaces():
    assert recompute.parse_job_trios(f"{FIRST} {SECOND}") == [FIRST, SECOND]
    too_many = " ".join(recompute.all_trios()[: recompute.MAX_PER_JOB + 1])
    for text in ("", f"{FIRST}  {SECOND}", f"{FIRST},{SECOND}", f"{FIRST}\n{SECOND}", f"{FIRST} {FIRST}", f"{FIRST} $(id)", too_many):
        with pytest.raises(recompute.Refused):
            recompute.parse_job_trios(text)


def test_the_job_step_reads_its_trios_from_the_environment_checks_them_and_exits_with_the_jobs_code(tmp_path, monkeypatch):
    clock = Clock()
    batch = FakeBatch(clock, answers={SECOND: (2, "error: x", False)})
    monkeypatch.setattr(recompute, "_run_batch", batch)
    env = {"RECOMPUTE_TRIOS": f"{FIRST} {SECOND}", "RECOMPUTE_TIERS": "", "RECOMPUTE_EVIDENCE": "wiki", "RECOMPUTE_JOB": "012"}
    code = recompute.main(["run", "--out", str(tmp_path / "results"), "--report", str(tmp_path / "job-report.json")], env=env, clock=clock)
    assert code == 1  # (the trio that failed makes the job fail, after the others were run)
    assert json.loads((tmp_path / "job-report.json").read_text(encoding="utf-8"))["job"] == "012"
    assert len(batch.commands) == 2
    for bad in (dict(env, RECOMPUTE_TRIOS=f"{FIRST} $(id)"), dict(env, RECOMPUTE_EVIDENCE="strict"), dict(env, RECOMPUTE_TIERS="0,10"), dict(env, RECOMPUTE_JOB="../x")):
        before = len(batch.commands)
        assert recompute.main(["run", "--out", str(tmp_path / "other"), "--report", str(tmp_path / "other.json")], env=bad, clock=clock) == 2
        assert len(batch.commands) == before
    assert not (tmp_path / "other").exists() and not (tmp_path / "other.json").exists()


# ---- the real runner (a small program stands in for the batch) ----------------------------------------------------------------------------------------


def test_the_real_runner_passes_the_lines_through_and_gives_the_exit_code_and_the_last_error_line(capsys):
    program = "import sys; print('working'); print('error: first', file=sys.stderr); print('error: the catalog is not there', file=sys.stderr); sys.exit(2)"
    code, error, timed_out = recompute._run_batch([sys.executable, "-c", program], 60.0)
    assert (code, error, timed_out) == (2, "error: the catalog is not there", False)
    out = capsys.readouterr().out
    assert "working" in out and "error: first" in out


def test_the_real_runner_gives_exit_0_and_no_error_for_a_batch_that_ends_well():
    assert recompute._run_batch([sys.executable, "-c", "print('done')"], 60.0) == (0, "", False)


def test_the_real_runner_stops_a_batch_that_runs_past_its_time_and_says_so():
    started = time.monotonic()
    code, error, timed_out = recompute._run_batch([sys.executable, "-c", "import time; time.sleep(120)"], 1.0)
    assert timed_out is True and code != 0 and error == ""
    assert time.monotonic() - started < 60


# ---- the summary -----------------------------------------------------------------------------------------------------------------------------------------


def _report(job, rows):
    return {"job": job, "seconds": sum(r[2] for r in rows), "trios": [{"trio": t, "status": s, "seconds": sec, "note": n} for t, s, sec, n in rows]}


def test_the_summary_counts_the_trios_by_what_became_of_them_and_names_each_that_did_not_finish():
    matrix = recompute.make_matrix(list(recompute.all_trios()[:9]), 3)
    slugs = [job["trios"].split(" ") for job in matrix["include"]]
    reports = {
        "000": _report("000", [(slugs[0][0], "done", 100.0, ""), (slugs[0][1], "done", 200.0, ""), (slugs[0][2], "done", 300.0, "")]),
        "001": _report(
            "001",
            [(slugs[1][0], "done", 400.0, ""), (slugs[1][1], "failed", 5.0, "error: a worker process died"), (slugs[1][2], "skipped", 0.0, "not started: the time of the job ran out")],
        ),
        # job 002 left no report: it was cancelled, or its runner was lost
    }
    text = recompute.render_summary(matrix, reports)
    assert "9 trios in 3 jobs" in text
    assert "4 done" in text and "1 failed" in text and "1 not started" in text and "3 without a report" in text
    assert slugs[1][1] in text and "a worker process died" in text and slugs[1][2] in text
    assert all(slug in text for slug in slugs[2])  # (the trios of the job with no report are named)
    assert "250.0 seconds a trio" in text  # the mean of the four that finished: (100 + 200 + 300 + 400) / 4
    assert "longest 400.0" in text


def test_the_summary_of_a_clean_run_says_so_and_names_no_failure():
    matrix = recompute.make_matrix([FIRST, SECOND], 2)
    text = recompute.render_summary(matrix, {"000": _report("000", [(FIRST, "done", 10.0, ""), (SECOND, "done", 30.0, "")])})
    assert "2 done" in text and "0 failed" in text and "0 without a report" in text
    assert "20.0 seconds a trio" in text
    assert "Trios that did not finish" not in text


def test_the_summary_says_when_no_trio_finished():
    matrix = recompute.make_matrix([FIRST], 1)
    text = recompute.render_summary(matrix, {})
    assert "0 done" in text and "1 without a report" in text and FIRST in text and "no trio finished" in text.casefold()


def test_the_reports_of_a_folder_are_read_and_a_damaged_one_is_a_missing_one(tmp_path):
    folder = tmp_path / "reports"
    for name, text in (
        ("report-000", json.dumps(_report("000", [(FIRST, "done", 7.0, "")]))),
        ("report-001", "{not json"),
        ("report-002", json.dumps({"job": "002", "trios": "nonsense"})),
        ("report-003", json.dumps({"job": "9", "trios": []})),
        ("report-004", json.dumps({"job": "004", "seconds": 1, "trios": [{"trio": FIRST, "status": "done", "seconds": "slow", "note": ""}]})),
    ):
        (folder / name).mkdir(parents=True)
        (folder / name / "job-report.json").write_text(text, encoding="utf-8")
    (folder / "report-005").mkdir()
    assert set(recompute.read_reports(folder)) == {"000"}
    assert recompute.read_reports(tmp_path / "none") == {}


def test_the_summary_step_appends_to_the_summary_page_and_does_not_fail_for_a_trio_that_failed(tmp_path):
    matrix = recompute.make_matrix([FIRST, SECOND], 1)
    folder = tmp_path / "reports" / "report-000"
    folder.mkdir(parents=True)
    (folder / "job-report.json").write_text(json.dumps(_report("000", [(FIRST, "failed", 3.0, "error: x")])), encoding="utf-8")
    page = tmp_path / "page.md"
    page.write_text("earlier text\n", encoding="utf-8")
    env = {"RECOMPUTE_MATRIX": json.dumps(matrix), "GITHUB_STEP_SUMMARY": str(page)}
    assert recompute.main(["summary", "--reports", str(tmp_path / "reports")], env=env) == 0
    text = page.read_text(encoding="utf-8")
    assert text.startswith("earlier text\n") and FIRST in text and SECOND in text
    # no matrix: the first job failed, and the page says so
    assert recompute.main(["summary", "--reports", str(tmp_path / "reports")], env={"GITHUB_STEP_SUMMARY": str(page)}) == 0
    assert "no matrix" in page.read_text(encoding="utf-8").casefold()
    # no folder of reports: nothing was uploaded
    assert recompute.main(["summary", "--reports", str(tmp_path / "none")], env=env) == 0
    assert "2 without a report" in page.read_text(encoding="utf-8")


def test_the_summary_prints_to_standard_output_when_there_is_no_summary_page(tmp_path, capsys):
    matrix = recompute.make_matrix([FIRST], 1)
    assert recompute.main(["summary", "--reports", str(tmp_path / "none")], env={"RECOMPUTE_MATRIX": json.dumps(matrix)}) == 0
    assert FIRST in capsys.readouterr().out
