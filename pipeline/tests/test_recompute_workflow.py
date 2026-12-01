"""Tests of ``.github/workflows/recompute.yml``, the manual workflow that runs the kit batch on GitHub's runners.

The hardening tests of ``test_repo_files.py`` apply to every file of the folder, so this one is held to them (pinned actions with the tag in a comment, ``contents: read``, a timeout of at most 30
minutes on each job, ``persist-credentials: false``, the hashed install). What is asserted here is what only this workflow needs: that it is started by hand and by nothing else, that it never runs
two at once, that a failed trio does not stop the others, and that no input of a person reaches a shell line as text.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import test_repo_files as repo_files

from trioforge import recompute

ROOT = Path(__file__).resolve().parents[2]
PATH = ROOT / ".github" / "workflows" / "recompute.yml"
TEXT = PATH.read_text(encoding="utf-8")
WORKFLOW = repo_files.load_yaml(TEXT)
JOBS = WORKFLOW["jobs"]


def _steps(job: str) -> list[dict]:
    return [step for step in JOBS[job]["steps"] if isinstance(step, dict)]


def _step_using(job: str, action: str) -> list[dict]:
    return [step for step in _steps(job) if str(step.get("uses", "")).startswith(action + "@")]


def test_the_workflow_keeps_the_hardening_rules_of_the_repository():
    assert repo_files.workflow_problems(TEXT) == []


def test_it_is_started_by_hand_and_by_nothing_else():
    triggers = repo_files._triggers(WORKFLOW)
    assert set(triggers) == {"workflow_dispatch"}  # (no push, pull request or schedule, and no other event that something else could send)


def test_two_runs_do_not_overlap_and_a_run_that_waits_is_not_cancelled_by_the_one_before():
    assert WORKFLOW["concurrency"] == {"group": "recompute", "cancel-in-progress": False}


def test_the_inputs_are_the_ones_the_prepare_step_reads_and_their_defaults_are_the_modules():
    inputs = repo_files._triggers(WORKFLOW)["workflow_dispatch"]["inputs"]
    assert set(inputs) == {"trios", "tiers", "evidence", "per_job", "request"}
    assert inputs["trios"]["required"] is True and "default" not in inputs["trios"]  # (a run is never started on a default list: the person says which trios)
    assert inputs["tiers"]["default"] == ""
    assert inputs["evidence"]["type"] == "choice" and inputs["evidence"]["default"] == "wiki" and inputs["evidence"]["options"] == ["wiki", "strict"]
    assert inputs["per_job"]["default"] == str(recompute.DEFAULT_PER_JOB)
    assert f"1 to {recompute.MAX_PER_JOB}" in inputs["per_job"]["description"]  # (the most a job can hold is the module's, and the page says it)
    assert inputs["request"]["default"] == ""
    assert all(spec["type"] in ("string", "choice") and spec["description"] for spec in inputs.values())


def test_the_name_of_a_run_carries_the_tag_the_local_driver_sets_so_that_it_finds_its_run():
    assert WORKFLOW["run-name"] == "recompute " + "$" + "{{ inputs.request }}"


def test_the_jobs_are_the_prepare_the_batch_and_the_summary_on_the_pinned_image():
    assert set(JOBS) == {"prepare", "batch", "summary"}
    for name, job in JOBS.items():
        assert job["runs-on"] == "ubuntu-24.04", name
        assert "permissions" not in job, name  # the one block at the top is the whole of what any job may do
    assert WORKFLOW["permissions"] == {"contents": "read"}


def test_a_job_of_the_batch_ends_by_itself_before_the_timeout_that_stops_it():
    timeout = JOBS["batch"]["timeout-minutes"]
    assert timeout == recompute.JOB_TIMEOUT_MINUTES <= repo_files.MAX_TIMEOUT_MINUTES
    assert recompute.JOB_BUDGET_SECONDS + recompute.SETUP_SECONDS <= timeout * 60
    assert JOBS["prepare"]["timeout-minutes"] <= 10 and JOBS["summary"]["timeout-minutes"] <= 10


def test_a_trio_that_fails_does_not_stop_the_others_and_the_matrix_is_the_one_the_first_job_made():
    strategy = JOBS["batch"]["strategy"]
    assert strategy["fail-fast"] is False
    assert strategy["matrix"] == "$" + "{{ fromJSON(needs.prepare.outputs.matrix) }}"
    assert JOBS["batch"]["needs"] == "prepare"
    assert JOBS["prepare"]["outputs"] == {"matrix": "$" + "{{ steps.prepare.outputs.matrix }}"}


def test_the_summary_runs_whatever_became_of_the_batch_and_reads_the_matrix_of_the_first_job():
    job = JOBS["summary"]
    assert job["needs"] == ["prepare", "batch"]
    assert job["if"] == "$" + "{{ always() }}"
    (run,) = [step for step in _steps("summary") if "trioforge.recompute" in step.get("run", "")]
    assert run["run"] == "python -m trioforge.recompute summary --reports reports"
    assert run["env"] == {"PYTHONPATH": "pipeline", "RECOMPUTE_MATRIX": "$" + "{{ needs.prepare.outputs.matrix }}"}


def test_the_inputs_of_a_person_reach_the_code_through_the_environment_and_never_through_a_shell_line():
    expression = re.compile(re.escape(repo_files.EXPRESSION_OPEN))
    for job, body in JOBS.items():
        for step in body["steps"]:
            assert not expression.search(step.get("run", "")), (job, step)
    prepare = next(step for step in _steps("prepare") if step.get("id") == "prepare")
    assert prepare["run"] == "python -m trioforge.recompute prepare"
    assert prepare["env"] == {
        "PYTHONPATH": "pipeline",
        "RECOMPUTE_TRIOS": "$" + "{{ inputs.trios }}",
        "RECOMPUTE_TIERS": "$" + "{{ inputs.tiers }}",
        "RECOMPUTE_EVIDENCE": "$" + "{{ inputs.evidence }}",
        "RECOMPUTE_PER_JOB": "$" + "{{ inputs.per_job }}",
    }
    assert tuple(name for name in prepare["env"] if name != "PYTHONPATH") == recompute.INPUT_VARIABLES
    batch = next(step for step in _steps("batch") if "trioforge.recompute" in step.get("run", ""))
    assert batch["run"] == "python -m trioforge.recompute run --out build/results --report build/job-report.json"
    assert batch["env"] == {
        "PYTHONPATH": "pipeline",
        "RECOMPUTE_JOB": "$" + "{{ matrix.job }}",
        "RECOMPUTE_TRIOS": "$" + "{{ matrix.trios }}",
        "RECOMPUTE_TIERS": "$" + "{{ inputs.tiers }}",
        "RECOMPUTE_EVIDENCE": "$" + "{{ inputs.evidence }}",
    }


def test_an_expression_is_in_no_line_of_the_workflow_that_a_shell_reads():
    # the only places an expression stands are the keys that GitHub evaluates itself: env, with, if, name, run-name, outputs, matrix, needs
    for number, line in enumerate(TEXT.splitlines(), start=1):
        if repo_files.EXPRESSION_OPEN in line and not line.lstrip().startswith("#"):
            key = line.strip().lstrip("- ").split(":", 1)[0]
            assert key not in ("run", "shell"), f"line {number}: an expression in a {key} line"


def test_the_batch_job_installs_the_hashed_lock_and_nothing_else_and_needs_no_node():
    job = "batch"
    commands = [step["run"] for step in _steps(job) if "run" in step]
    assert commands[0] == "python -m pip install --require-hashes -r requirements.lock"
    assert not [c for c in commands if "npm" in c or "pip install" in c and "--require-hashes" not in c]
    assert [step["uses"].split("@")[0] for step in _steps(job) if "uses" in step] == ["actions/checkout", "actions/setup-python", "actions/upload-artifact", "actions/upload-artifact"]
    (python,) = _step_using(job, "actions/setup-python")
    assert python["with"] == {"python-version": "3.12"}


def test_the_first_job_and_the_summary_install_nothing_because_the_module_uses_the_standard_library_only():
    for job in ("prepare", "summary"):
        assert not [step for step in _steps(job) if "install" in step.get("run", "")], job


def test_each_job_of_the_batch_uploads_its_result_folders_and_its_report_even_when_a_trio_failed():
    first, second = _step_using("batch", "actions/upload-artifact")
    for step in (first, second):
        assert step["if"] == "$" + "{{ always() }}"
        assert step["with"]["retention-days"] == 7
    assert first["with"]["name"] == "results-" + "$" + "{{ matrix.job }}"
    assert first["with"]["path"] == "build/results"
    assert first["with"]["if-no-files-found"] == "ignore"
    assert second["with"]["name"] == "report-" + "$" + "{{ matrix.job }}"
    assert second["with"]["path"] == "build/job-report.json"
    assert second["with"]["if-no-files-found"] == "warn"


def test_the_summary_downloads_only_the_small_reports():
    (download,) = _step_using("summary", "actions/download-artifact")
    assert download["with"] == {"pattern": "report-*", "path": "reports"}


def test_no_secret_and_no_token_is_used_and_no_key_is_given_to_github():
    for needle in ("secrets.", "secrets[", "github.token", "GITHUB_TOKEN", "GH_TOKEN", "id-token", "--seen", "seen-flags"):
        assert needle not in TEXT, needle
    assert "env" not in WORKFLOW  # (no variable for the whole run: each step names what it reads)


@pytest.mark.parametrize("action", ["actions/checkout", "actions/setup-python"])
def test_an_action_the_test_workflow_uses_is_pinned_to_the_same_commit_here(action):
    pins = {}
    for name in ("test.yml", "recompute.yml"):
        found = set(re.findall(re.escape(action) + r"@([0-9a-f]{40}) # (v[0-9.]+)", (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")))
        assert len(found) == 1, (name, found)
        pins[name] = found
    assert pins["test.yml"] == pins["recompute.yml"]


def test_contributing_says_how_to_start_a_remote_recompute_what_limits_it_has_and_what_it_does_not_cover():
    text = repo_files._flat((ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8"))
    assert "## Recomputing on GitHub's runners" in text
    for command in ("recompute_remote.py start --trios", "recompute_remote.py wait --run", "recompute_remote.py fetch --run", "recompute_remote.py verify --out"):
        assert command in text, command
    for needle in ("--trios", "--tiers", "--evidence", "--per-job", "--replace", "--ref", "`strict` is refused", "private seen flags", "not on GitHub", "256 jobs", "30 minutes", "7 days", "`0-255`", "`256-511`", "`512-559`",
                   "pal-mnk-ber", "not a release", "uses no secret", "does not take the place"):
        assert needle in text, needle
    # the numbers it gives are the module's
    assert f"(1 to {recompute.MAX_PER_JOB}, default {recompute.DEFAULT_PER_JOB})" in text
    assert f"its {recompute.JOB_BUDGET_SECONDS // 60} minutes of batch" in text
    assert f"{recompute.PROCESSES} processes" in text
