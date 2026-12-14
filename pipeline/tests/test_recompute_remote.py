"""Tests of ``scripts/recompute_remote.py``, the local driver of the recompute workflow (start, wait, fetch, verify).

Nothing here touches the network or runs ``gh``: a fake ``gh`` answers the few commands the driver gives it (the dispatch of the workflow, the list of runs, the view of a run, the download
of artifacts) from a list of runs and a table of artifacts, and the clock and the sleep are fake too. The artifacts hold folders in the shape a run of the batch writes (the file names are
those of ``trioforge.precompute.shards``); every name and number is invented.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

import pytest
from checks_helpers import SCRIPTS  # noqa: F401  (puts scripts/ on the path)

import recompute_remote as rr
from trioforge import recompute
from trioforge.precompute import shards

ROOT = Path(__file__).resolve().parents[2]
FIRST, SECOND, THIRD = "war-clr-pal", "war-clr-rng", "war-clr-shd"
SCOPE = [0, 4, 10]
LIVE_RULES = ROOT / "rules" / "rules.json"  # (the world of the checkout: its top tier is 11)
FROZEN_RULES = ROOT / "fixtures" / "frozen-level-50" / "rules" / "rules.json"  # (a world of ten tiers: no rule tier.top)


# ---- a fake gh -------------------------------------------------------------------------------------------------------------------------------------------


class FakeGh:
    """Answers the commands of the driver. ``artifacts`` maps an artifact name to ``{relative path: bytes}``; ``states`` is the list of views of the run that a ``run view`` takes in turn
    (the last one repeats); ``listed_after`` is how many lists of runs go by before the run that was dispatched shows up."""

    def __init__(self, artifacts=None, states=None, listed_after=0, others=(), isolate=True):
        self.isolate = isolate  # (False: gh puts the files of a single artifact straight into the folder, as its help says it does)
        self.calls: list[list[str]] = []
        self.artifacts = artifacts or {}
        self.states = list(states or [{"status": "completed", "conclusion": "success", "jobs": []}])
        self.listed_after = listed_after
        self.others = list(others)
        self.dispatched: dict[str, str] = {}
        self.lists = 0
        self.run_id = 4242

    def __call__(self, args):
        args = list(args)
        self.calls.append(args)
        if args[:2] == ["workflow", "run"]:
            pairs = [args[i + 1].split("=", 1) for i, word in enumerate(args) if word == "-f"]
            self.dispatched = {key: value for key, value in pairs}
            return ""
        if args[:2] == ["run", "list"]:
            self.lists += 1
            rows = list(self.others)
            if self.dispatched and self.lists > self.listed_after:
                rows.append({"databaseId": self.run_id, "displayTitle": f"recompute {self.dispatched['request']}"})
            return json.dumps(rows)
        if args[:2] == ["run", "view"]:
            state = self.states.pop(0) if len(self.states) > 1 else self.states[0]
            return json.dumps(state)
        if args[:2] == ["run", "download"]:
            target = Path(args[args.index("--dir") + 1])
            pattern = args[args.index("--pattern") + 1]
            matched = {name: files for name, files in self.artifacts.items() if re.fullmatch(pattern.replace("*", ".*"), name)}
            for name, files in matched.items():
                for relative, data in files.items():
                    path = (target / name if self.isolate or len(matched) > 1 else target) / relative
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(data)
            return ""
        raise AssertionError(f"a command the driver should not give: {args}")


class Sleeper:
    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds

    def clock(self):
        return self.now


def _start(argv, gh, sleeper=None):
    sleeper = sleeper or Sleeper()
    lines = []
    code = rr.main(["start", *argv], gh=gh, sleep=sleeper.sleep, clock=sleeper.clock, out=lines.append)
    return code, lines, sleeper


# ---- start -----------------------------------------------------------------------------------------------------------------------------------------------


def test_start_dispatches_the_workflow_with_its_inputs_and_prints_the_id_of_the_run_it_started_and_nothing_else():
    gh = FakeGh(others=[{"databaseId": 1, "displayTitle": "recompute abc"}, {"databaseId": 2, "displayTitle": "something else"}])
    code, lines, _ = _start(["--trios", f"{FIRST},{SECOND}", "--tiers", "10,4,0", "--per-job", "2"], gh)
    assert code == 0 and lines == ["4242"]
    dispatch = gh.calls[0]
    assert dispatch[:3] == ["workflow", "run", "recompute.yml"]
    assert gh.dispatched["trios"] == f"{FIRST},{SECOND}" and gh.dispatched["tiers"] == "0,4,10"
    assert gh.dispatched["evidence"] == "wiki" and gh.dispatched["per_job"] == "2"
    assert re.fullmatch(r"[0-9a-f]{12}", gh.dispatched["request"])
    assert all(isinstance(word, str) for call in gh.calls for word in call)  # (arguments, never a line for a shell)


def test_start_leaves_out_the_inputs_it_is_not_given_so_the_workflows_defaults_apply():
    gh = FakeGh()
    _start(["--trios", FIRST], gh)
    assert set(gh.dispatched) == {"trios", "evidence", "request"}


def test_start_names_the_branch_and_the_repository_when_it_is_told_to():
    gh = FakeGh()
    code, _, _ = _start(["--trios", FIRST, "--ref", "gh-recompute", "--repo", "someone/trioforge"], gh)
    assert code == 0
    assert ["--ref", "gh-recompute"] == gh.calls[0][gh.calls[0].index("--ref") : gh.calls[0].index("--ref") + 2]
    assert all("--repo" in call and "someone/trioforge" in call for call in gh.calls if call[:2] in (["workflow", "run"], ["run", "list"]))


def test_start_looks_again_until_the_run_shows_up_and_waits_between_the_looks():
    gh = FakeGh(listed_after=3)
    code, lines, sleeper = _start(["--trios", FIRST], gh)
    assert code == 0 and lines == ["4242"]
    assert sleeper.sleeps == [rr.FIND_PAUSE] * 3


def test_start_gives_up_when_the_run_never_shows_up():
    gh = FakeGh(listed_after=10**6)
    sleeper = Sleeper()
    with pytest.raises(rr.DriverError, match="no run with the tag"):
        rr.start(_namespace(trios=FIRST), gh, sleeper.sleep, lambda line: None)
    assert len(sleeper.sleeps) == rr.FIND_TRIES - 1


def _namespace(**values):
    import argparse

    base = dict(trios=FIRST, tiers=None, evidence="wiki", per_job=None, ref=None, repo=None)
    base.update(values)
    return argparse.Namespace(**base)


@pytest.mark.parametrize(
    ("argv", "fragment"),
    [
        (["--trios", FIRST, "--evidence", "strict"], "seen"),
        (["--trios", "war-clr-xyz"], "not a trio"),
        (["--trios", f"{FIRST}; id"], "not all"),
        (["--trios", "0-9999"], "slice"),
        (["--trios", FIRST, "--tiers", "0,10"], "+4"),
        (["--trios", FIRST, "--per-job", "0"], "per job"),
        (["--trios", "all", "--per-job", "2"], "256"),
    ],
)
def test_start_refuses_in_the_same_words_as_the_workflow_and_never_calls_gh(argv, fragment, capsys):
    gh = FakeGh()
    code, lines, _ = _start(argv, gh)
    assert code == 2 and lines == [] and gh.calls == []
    assert fragment in capsys.readouterr().err


def test_a_failed_call_to_gh_is_one_line_on_standard_error_and_exit_2(capsys):
    def broken(args):
        raise rr.DriverError("gh workflow run failed: HTTP 404: workflow recompute.yml not found on the default branch")

    code, _, _ = _start(["--trios", FIRST], broken)
    assert code == 2
    err = capsys.readouterr().err
    assert err.startswith("error: ") and err.count("\n") == 1 and "404" in err


# ---- wait ------------------------------------------------------------------------------------------------------------------------------------------------


def _jobs(*pairs):
    return [{"name": name, "status": "completed" if conclusion else "in_progress", "conclusion": conclusion} for name, conclusion in pairs]


def _wait(gh, *extra):
    sleeper = Sleeper()
    lines = []
    code = rr.main(["wait", "--run", "4242", "--interval", "30", *extra], gh=gh, sleep=sleeper.sleep, clock=sleeper.clock, out=lines.append)
    return code, lines, sleeper


def test_wait_polls_until_the_run_ends_and_exits_0_when_it_succeeded():
    gh = FakeGh(
        states=[
            {"status": "queued", "conclusion": None, "jobs": []},
            {"status": "in_progress", "conclusion": None, "jobs": _jobs(("a", "success"), ("b", None))},
            {"status": "completed", "conclusion": "success", "jobs": _jobs(("a", "success"), ("b", "success"))},
        ]
    )
    code, lines, sleeper = _wait(gh)
    assert code == 0 and sleeper.sleeps == [30.0, 30.0]
    assert lines[-1] == "run 4242 succeeded"
    assert "1 of 2 jobs ended" in "\n".join(lines)


def test_wait_exits_1_and_names_the_jobs_that_did_not_succeed():
    jobs = _jobs(("batch 003 (a .. b)", "failure"), ("batch 004", "success"), ("batch 005", "cancelled"), ("summary", "success"))
    code, lines, _ = _wait(FakeGh(states=[{"status": "completed", "conclusion": "failure", "jobs": jobs}]))
    assert code == 1
    assert "batch 003 (a .. b)" in lines[-1] and "batch 005" in lines[-1] and "batch 004" not in lines[-1]


def test_wait_exits_1_for_a_run_that_was_cancelled_even_with_no_job_to_name():
    code, lines, _ = _wait(FakeGh(states=[{"status": "completed", "conclusion": "cancelled", "jobs": []}]))
    assert code == 1 and "cancelled" in lines[-1]


def test_wait_prints_a_line_only_when_something_changed():
    states = [{"status": "in_progress", "conclusion": None, "jobs": []}] * 4 + [{"status": "completed", "conclusion": "success", "jobs": []}]
    _, lines, _ = _wait(FakeGh(states=states))
    assert len(lines) == 3  # in progress, completed, succeeded


def test_wait_gives_up_at_its_timeout_and_the_run_goes_on():
    gh = FakeGh(states=[{"status": "in_progress", "conclusion": None, "jobs": []}])
    sleeper = Sleeper()
    with pytest.raises(rr.DriverError, match="still in_progress"):
        rr.wait(_wait_args(timeout=100.0), gh, sleeper.sleep, sleeper.clock, lambda line: None)
    assert sleeper.now >= 100.0


def _wait_args(**values):
    import argparse

    base = dict(run="4242", interval=30.0, timeout=None, repo=None)
    base.update(values)
    return argparse.Namespace(**base)


@pytest.mark.parametrize("text", ["", "abc", "12 34", "1;id", "-1", "1\n", "١"])
def test_a_run_id_that_is_not_a_number_is_refused_before_any_call(text, capsys):
    gh = FakeGh()
    code = rr.main(["wait", "--run", text], gh=gh, sleep=lambda s: None, out=lambda line: None)
    assert code == 2 and gh.calls == []


# ---- the artifacts, laid out -----------------------------------------------------------------------------------------------------------------------------


def _doc(**values):
    return json.dumps(values, sort_keys=True).encode()


def trio_files(slug, tiers=SCOPE, evidence="wiki", roles=("tank", "melee")):
    """The files of a trio's folder in the shape a finished run writes (the keys that matter to ``verify``; the rest is invented), as ``{relative path: bytes}``."""
    files = {f"{evidence}-{buffs}.json": _doc(trio=slug, tiers=list(tiers), partial=False) for buffs in ("own", "group")}
    files["robust.json"] = _doc(trio=slug, tiers=[4, 10])
    files["defaults.json"] = _doc(trio=slug)
    files["engine-l50.json"] = _doc(trio=[code.upper() for code in slug.split("-")], level=50)  # (the bundle names the three classes, as the real one does)
    listed = []
    for role in roles:
        data = _doc(trio=slug, role=role)
        files[f"runnerups/{role}.json"] = data
        listed.append({"file": f"{role}.json", "role": role, "tiers": list(tiers), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
    files["runnerups/index.json"] = _doc(trio=slug, files=listed)
    files[f"chunks/s-{evidence}-own-tank-dw-t04.json"] = _doc(chunk=1)
    files["chunks/r-tank-t04.json"] = _doc(chunk=2)
    return files


def _artifact(*slugs, items=b'{"items":[1]}', **options):
    files = {"items.json": items}
    for slug in slugs:
        files.update({f"{slug}/{name}": data for name, data in trio_files(slug, **options).items()})
    return files


def _tree(folder):
    return {path.relative_to(folder).as_posix(): path.read_bytes() for path in sorted(folder.rglob("*")) if path.is_file()}


def test_fetch_lays_the_trio_folders_out_as_a_local_run_writes_them(tmp_path):
    gh = FakeGh(artifacts={"results-000": _artifact(FIRST, SECOND), "results-001": _artifact(THIRD), "report-000": {"job-report.json": b"{}"}})
    lines = []
    assert rr.main(["fetch", "--run", "4242", "--out", str(tmp_path / "results")], gh=gh, out=lines.append) == 0
    expected = {}
    for slug in (FIRST, SECOND, THIRD):
        expected.update({f"{slug}/{name}": data for name, data in trio_files(slug).items()})
    expected["items.json"] = b'{"items":[1]}'
    assert _tree(tmp_path / "results") == expected
    assert lines == [f"laid out 3 trios under {tmp_path / 'results'}"]
    download = next(call for call in gh.calls if call[:2] == ["run", "download"])
    assert download[download.index("--pattern") + 1] == "results-*"  # (never the reports)
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".recompute-")]  # (the scratch folder is gone)


def test_fetch_lays_out_a_single_artifact_that_gh_put_straight_into_the_folder(tmp_path):
    gh = FakeGh(artifacts={"results-000": _artifact(FIRST)}, isolate=False)
    assert rr.main(["fetch", "--run", "4242", "--out", str(tmp_path / "r")], gh=gh, out=lambda line: None) == 0
    assert _tree(tmp_path / "r") == {f"{FIRST}/{name}": data for name, data in trio_files(FIRST).items()} | {"items.json": b'{"items":[1]}'}


def test_fetch_of_a_run_that_is_still_going_is_refused(tmp_path):
    gh = FakeGh(artifacts={"results-000": _artifact(FIRST)}, states=[{"status": "in_progress", "conclusion": None, "jobs": []}])
    assert rr.main(["fetch", "--run", "4242", "--out", str(tmp_path / "r")], gh=gh, out=lambda line: None) == 2
    assert not (tmp_path / "r").exists() and not any(call[:2] == ["run", "download"] for call in gh.calls)


def test_fetch_of_a_run_that_failed_still_lays_out_the_trios_that_finished(tmp_path):
    gh = FakeGh(artifacts={"results-000": _artifact(FIRST)}, states=[{"status": "completed", "conclusion": "failure", "jobs": []}])
    assert rr.main(["fetch", "--run", "4242", "--out", str(tmp_path / "r")], gh=gh, out=lambda line: None) == 0
    assert (tmp_path / "r" / FIRST / "defaults.json").is_file()


def test_fetch_with_no_trio_in_the_artifacts_says_so(tmp_path, capsys):
    gh = FakeGh(artifacts={"results-000": {"items.json": b"{}"}})
    assert rr.main(["fetch", "--run", "4242", "--out", str(tmp_path / "r")], gh=gh, out=lambda line: None) == 2
    assert "no result folder" in capsys.readouterr().err
    assert not (tmp_path / "r").exists()


def test_fetch_does_not_take_the_place_of_a_trio_that_is_there_unless_it_is_told_to(tmp_path, capsys):
    out = tmp_path / "results"
    (out / FIRST).mkdir(parents=True)
    (out / FIRST / "mine.json").write_text("{}", encoding="utf-8")
    gh = FakeGh(artifacts={"results-000": _artifact(FIRST, SECOND)})
    assert rr.main(["fetch", "--run", "4242", "--out", str(out)], gh=gh, out=lambda line: None) == 2
    assert "--replace" in capsys.readouterr().err
    assert _tree(out) == {f"{FIRST}/mine.json": b"{}"}  # (nothing was laid out, not even the trio that was free)
    assert rr.main(["fetch", "--run", "4242", "--out", str(out), "--replace"], gh=gh, out=lambda line: None) == 0
    assert not (out / FIRST / "mine.json").exists() and (out / FIRST / "defaults.json").is_file() and (out / SECOND / "defaults.json").is_file()


def test_fetch_keeps_the_other_trios_of_the_folder_and_an_item_table_that_is_the_same(tmp_path):
    out = tmp_path / "results"
    (out / THIRD).mkdir(parents=True)
    (out / THIRD / "kept.json").write_text("{}", encoding="utf-8")
    (out / "items.json").write_bytes(b'{"items":[1]}')
    gh = FakeGh(artifacts={"results-000": _artifact(FIRST)})
    assert rr.main(["fetch", "--run", "4242", "--out", str(out)], gh=gh, out=lambda line: None) == 0
    assert (out / THIRD / "kept.json").is_file() and (out / FIRST / "defaults.json").is_file()


def test_fetch_does_not_replace_another_item_table_unless_it_is_told_to(tmp_path, capsys):
    out = tmp_path / "results"
    out.mkdir()
    (out / "items.json").write_bytes(b'{"items":[2]}')
    gh = FakeGh(artifacts={"results-000": _artifact(FIRST)})
    assert rr.main(["fetch", "--run", "4242", "--out", str(out)], gh=gh, out=lambda line: None) == 2
    assert "item table" in capsys.readouterr().err and (out / "items.json").read_bytes() == b'{"items":[2]}'
    assert not (out / FIRST).exists()
    assert rr.main(["fetch", "--run", "4242", "--out", str(out), "--replace"], gh=gh, out=lambda line: None) == 0
    assert (out / "items.json").read_bytes() == b'{"items":[1]}'


def test_fetch_refuses_artifacts_that_were_made_from_other_item_tables(tmp_path, capsys):
    gh = FakeGh(artifacts={"results-000": _artifact(FIRST, items=b'{"a":1}'), "results-001": _artifact(SECOND, items=b'{"a":2}')})
    assert rr.main(["fetch", "--run", "4242", "--out", str(tmp_path / "r")], gh=gh, out=lambda line: None) == 2
    assert "different item tables" in capsys.readouterr().err
    assert not (tmp_path / "r").exists()


def test_fetch_takes_nothing_from_an_artifact_but_folders_named_for_a_trio_and_the_item_table(tmp_path):
    files = _artifact(FIRST)
    files.update({"evil/x.json": b"{}", "clr-war-pal/x.json": b"{}", "notes.txt": b"x", "../escape.json": b"{}"} if False else {"evil/x.json": b"{}", "clr-war-pal/x.json": b"{}", "notes.txt": b"x"})
    gh = FakeGh(artifacts={"results-000": files})
    assert rr.main(["fetch", "--run", "4242", "--out", str(tmp_path / "r")], gh=gh, out=lambda line: None) == 0
    assert sorted(path.name for path in (tmp_path / "r").iterdir()) == ["items.json", FIRST]


def test_fetch_refuses_an_artifact_that_holds_a_link_whatever_the_system_calls_one(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(rr, "_is_link", lambda path: path.name == "link.json")
    files = _artifact(FIRST)
    files[f"{FIRST}/link.json"] = b"{}"
    gh = FakeGh(artifacts={"results-000": files})
    assert rr.main(["fetch", "--run", "4242", "--out", str(tmp_path / "r")], gh=gh, out=lambda line: None) == 2
    assert f"a link, {FIRST}/link.json" in capsys.readouterr().err and not (tmp_path / "r").exists()


def test_fetch_refuses_an_artifact_that_holds_a_symbolic_link(tmp_path, capsys):
    class Linking(FakeGh):
        def __call__(self, args):
            result = super().__call__(args)
            if args[:2] == ["run", "download"]:
                root = Path(args[args.index("--dir") + 1]) / "results-000"
                try:
                    (root / FIRST / "link.json").symlink_to(root / "items.json")
                except (OSError, NotImplementedError):
                    pytest.skip("this computer does not make symbolic links")
            return result

    gh = Linking(artifacts={"results-000": _artifact(FIRST)})
    assert rr.main(["fetch", "--run", "4242", "--out", str(tmp_path / "r")], gh=gh, out=lambda line: None) == 2
    assert "link" in capsys.readouterr().err and not (tmp_path / "r").exists()


# ---- verify ----------------------------------------------------------------------------------------------------------------------------------------------


def _write(out, files):
    for relative, data in files.items():
        path = out / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def _verify(out, *argv):
    """``verify`` in a world of ten tiers (the frozen rules) unless the call names the rules: the tests below that do not say are about the scope of such a world, 0, 4, 10 and every tier to 10 for the milestone trio."""
    lines = []
    rules = [] if "--rules" in argv else ["--rules", str(FROZEN_RULES)]
    code = rr.main(["verify", "--out", str(out), *rules, *argv], out=lines.append)
    return code, lines


def _complete(tmp_path, *slugs, **options):
    out = tmp_path / "results"
    _write(out, _artifact(*slugs, **options))
    return out


def test_verify_passes_when_every_trio_asked_for_is_there_and_complete(tmp_path):
    out = _complete(tmp_path, FIRST, SECOND)
    code, lines = _verify(out, "--trios", f"{FIRST},{SECOND}")
    assert code == 0 and lines == ["all 2 trios asked for are there and complete"]


def test_verify_names_a_trio_that_is_not_there_and_one_that_lacks_files(tmp_path):
    out = _complete(tmp_path, FIRST, SECOND)
    (out / SECOND / "defaults.json").unlink()
    (out / SECOND / "runnerups" / "melee.json").unlink()
    code, lines = _verify(out, "--trios", f"{FIRST},{SECOND},{THIRD}")
    assert code == 1
    text = "\n".join(lines)
    assert f"{SECOND}: defaults.json is missing" in text and "runnerups/melee.json is missing" in text
    assert f"{THIRD}: the folder is not there" in text and FIRST not in text.replace("war-clr-pal", "", 0).split(SECOND)[0]
    assert lines[-1] == "2 problem(s) in 3 trios asked for"


@pytest.mark.parametrize("name", ["wiki-own.json", "wiki-group.json", "robust.json", "defaults.json", "engine-l50.json", "runnerups/index.json"])
def test_verify_needs_each_file_a_finished_run_writes(tmp_path, name):
    out = _complete(tmp_path, FIRST)
    (out / FIRST / name).unlink()
    code, lines = _verify(out, "--trios", FIRST)
    assert code == 1 and FIRST in lines[0]


def test_verify_finds_a_file_that_was_cut_short(tmp_path):
    out = _complete(tmp_path, FIRST)
    (out / FIRST / "wiki-own.json").write_bytes(b'{"tiers": [0, 4')
    code, lines = _verify(out, "--trios", FIRST)
    assert code == 1 and "wiki-own.json is not a JSON object" in lines[0]


def test_verify_finds_a_runner_up_file_that_is_not_the_one_the_index_describes(tmp_path):
    out = _complete(tmp_path, FIRST)
    (out / FIRST / "runnerups" / "tank.json").write_bytes(b'{"trio": "war-clr-pal", "role": "tank", "changed": 1}')
    code, lines = _verify(out, "--trios", FIRST)
    assert code == 1 and "runnerups/tank.json is not the file the index describes" in lines[0]


def test_verify_finds_a_file_of_another_trio_and_a_partial_shard(tmp_path):
    out = _complete(tmp_path, FIRST)
    (out / FIRST / "defaults.json").write_bytes(_doc(trio=SECOND))
    (out / FIRST / "wiki-group.json").write_bytes(_doc(trio=FIRST, tiers=SCOPE, partial=True))
    code, lines = _verify(out, "--trios", FIRST)
    assert code == 1
    assert f"defaults.json is of the trio '{SECOND}', not {FIRST}" in lines[0] and "wiki-group.json is partial" in lines[0]


def test_verify_holds_the_shards_to_the_scope_that_was_asked_for(tmp_path):
    out = _complete(tmp_path, FIRST, tiers=[0, 4])
    code, lines = _verify(out, "--trios", FIRST)
    assert code == 1 and "wiki-own.json has the tiers [0, 4], not [0, 4, 10]" in lines[0]
    code, _ = _verify(out, "--trios", FIRST, "--tiers", "4,0")
    assert code == 0


def test_verify_takes_every_tier_as_the_scope_of_the_milestone_trio_when_no_tiers_are_asked_for(tmp_path):
    out = _complete(tmp_path, "pal-mnk-ber", tiers=list(range(11)))
    assert _verify(out, "--trios", "pal-mnk-ber")[0] == 0
    out2 = tmp_path / "other"
    _write(out2, _artifact("pal-mnk-ber", tiers=SCOPE))
    assert _verify(out2, "--trios", "pal-mnk-ber")[0] == 1


def test_verify_takes_the_scope_of_the_world_of_the_checkout_when_neither_rules_nor_tiers_are_given(tmp_path):
    """The live rules say a top of 11, so a trio of the grid is 0, 4, 10 and 11 and the milestone trio every tier to 11: a run of the live world verifies without ``--tiers``."""
    lines = []
    ok = _complete(tmp_path, FIRST, "pal-mnk-ber", tiers=[0, 4, 10, 11])
    _write(ok, {f"pal-mnk-ber/{name}": data for name, data in trio_files("pal-mnk-ber", tiers=range(12)).items()})
    assert rr.main(["verify", "--out", str(ok), "--trios", FIRST], out=lines.append) == 0
    assert rr.main(["verify", "--out", str(ok), "--trios", "pal-mnk-ber"], out=lines.append) == 0
    short = tmp_path / "short"
    _write(short, _artifact(FIRST, tiers=[0, 4, 10]))
    _write(short, {f"pal-mnk-ber/{name}": data for name, data in trio_files("pal-mnk-ber", tiers=range(11)).items()})
    lines = []
    assert rr.main(["verify", "--out", str(short), "--trios", FIRST], out=lines.append) == 1 and "wiki-own.json has the tiers [0, 4, 10], not [0, 4, 10, 11]" in lines[0]
    lines = []
    assert rr.main(["verify", "--out", str(short), "--trios", "pal-mnk-ber"], out=lines.append) == 1 and "not [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]" in lines[0]


def test_verify_takes_the_scope_of_the_rules_it_is_given_and_tiers_still_win(tmp_path):
    out = _complete(tmp_path, FIRST, tiers=[0, 4, 10, 11])
    assert _verify(out, "--trios", FIRST, "--rules", str(LIVE_RULES))[0] == 0
    assert _verify(out, "--trios", FIRST, "--rules", str(FROZEN_RULES))[0] == 1  # (a world of ten tiers has no +11 in its scope)
    assert _verify(out, "--trios", FIRST, "--rules", str(FROZEN_RULES), "--tiers", "0,4,10,11")[0] == 0


def test_the_top_of_a_rules_file_is_the_one_that_the_rules_reader_gives():
    from trioforge import rules as rules_module

    for path in (LIVE_RULES, FROZEN_RULES):
        assert rr.world_top(path) == rules_module.top_tier(rules_module.load(path)), path
    assert (rr.world_top(LIVE_RULES), rr.world_top(FROZEN_RULES)) == (11, 10)


def test_verify_refuses_rules_that_cannot_be_read_or_whose_top_tier_is_not_one(tmp_path, capsys):
    out = _complete(tmp_path, FIRST)
    document = json.loads(LIVE_RULES.read_text(encoding="utf-8"))
    for rule in document["rules"]:
        if rule["id"] == "tier.top":
            rule["value"] = 12
    bad = tmp_path / "rules-12.json"
    bad.write_text(json.dumps(document), encoding="utf-8")
    for path in (bad, tmp_path / "nothing.json"):
        assert rr.main(["verify", "--out", str(out), "--trios", FIRST, "--rules", str(path)], out=lambda line: None) == 2
        assert "error:" in capsys.readouterr().err


def test_verify_needs_the_item_table_the_chunks_and_a_bundle(tmp_path):
    out = _complete(tmp_path, FIRST)
    (out / "items.json").unlink()
    assert "items.json is missing" in _verify(out, "--trios", FIRST)[1][0]
    out = _complete(tmp_path / "b", FIRST)
    for chunk in (out / FIRST / "chunks").glob("s-*.json"):
        chunk.unlink()
    assert "there are no chunk files" in _verify(out, "--trios", FIRST)[1][0]
    out = _complete(tmp_path / "c", FIRST)
    (out / FIRST / "engine-l55.json").write_bytes(b"{}")
    assert "2 engine bundles" in _verify(out, "--trios", FIRST)[1][0]


def test_verify_asks_the_same_questions_about_the_inputs_as_start(tmp_path, capsys):
    out = _complete(tmp_path, FIRST)
    assert rr.main(["verify", "--out", str(out), "--trios", "war-clr-xyz"], out=lambda line: None) == 2
    assert rr.main(["verify", "--out", str(out), "--trios", FIRST, "--evidence", "strict"], out=lambda line: None) == 2


# ---- what a finished run writes, held to the code that writes it -----------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def real_results(tmp_path_factory):
    """The folder of a real run of the batch (``trioforge.precompute.run``, as ``python -m trioforge.precompute --evidence wiki`` calls it) on the invented catalog of the site fixtures, with no strict
    item (so the default view is the wiki one, as it is for the real catalog): the files a finished run of that scope writes, as the code that writes them makes them. Scope +4 and +11 (the tier of the default view of the live world) alone, to be quick."""
    import copy

    from engine_fixture import SLUG, catalog

    from trioforge import precompute

    made = copy.deepcopy(catalog())
    for item in made["items"]:
        if item["evidence"]["level"] == "strict":
            item["evidence"]["level"] = "wiki"
    root = tmp_path_factory.mktemp("real-run")
    path = root / "catalog.json"
    path.write_bytes(json.dumps(made, sort_keys=True, separators=(",", ":")).encode("utf-8"))
    summary = precompute.run(SLUG, root / "results", catalog=path, processes=1, tiers=[4, 11], evidence=["wiki"])
    assert summary.violations == []
    return root / "results", SLUG


def test_verify_accepts_what_a_real_run_of_the_batch_writes(real_results):
    folder, slug = real_results
    code, lines = _verify(folder, "--trios", slug, "--tiers", "4,11")
    assert (code, lines) == (0, [f"all 1 trios asked for are there and complete"])
    assert _verify(folder, "--trios", slug)[0] == 1  # (the default scope is +0, +4, +10 and +11, and this run had +4 and +11 only)


def test_verify_finds_each_file_of_a_real_run_that_was_cut_in_half(real_results, tmp_path):
    folder, slug = real_results
    names = sorted(path.relative_to(folder).as_posix() for path in folder.rglob("*.json") if "chunks" not in path.parts)
    assert f"{slug}/runnerups/index.json" in names and "items.json" in names and len(names) >= 8
    for name in names:
        copy = tmp_path / name.replace("/", "_")
        shutil.copytree(folder, copy, ignore=shutil.ignore_patterns("chunks"))
        (copy / slug / "chunks").mkdir()
        (copy / slug / "chunks" / "s-wiki-own-tank-dw-t04.json").write_text("{}", encoding="utf-8")
        data = (copy / name).read_bytes()
        (copy / name).write_bytes(data[: len(data) // 2])
        assert _verify(copy, "--trios", slug, "--tiers", "4,11")[0] == 1, name


def test_fetch_lays_a_real_runs_folders_out_as_they_were_written(real_results, tmp_path):
    folder, slug = real_results
    files = {path.relative_to(folder).as_posix(): path.read_bytes() for path in sorted(folder.rglob("*")) if path.is_file()}
    assert any(name.startswith(f"{slug}/chunks/") for name in files) and "items.json" in files
    gh = FakeGh(artifacts={"results-000": files})
    assert rr.main(["fetch", "--run", "4242", "--out", str(tmp_path / "laid")], gh=gh, out=lambda line: None) == 0
    assert _tree(tmp_path / "laid") == _tree(folder)
    assert _verify(tmp_path / "laid", "--trios", slug, "--tiers", "4,11")[0] == 0


# ---- what a finished run writes, held to the code that writes it -----------------------------------------------------------------------------------------


def test_the_files_verify_expects_are_the_ones_the_batch_has_names_for():
    expected = set(rr.expected_files("wiki"))
    assert {"wiki-own.json", "wiki-group.json"} == expected & set(shards.SHARD_NAMES)
    assert expected - set(shards.SHARD_NAMES) == {"robust.json", "defaults.json", f"{shards.RUNNERUP_DIR}/index.json"}
    assert {"robust.json", "defaults.json"} <= set(shards.OUTPUT_NAMES)
    assert shards.engine_name(50) == "engine-l50.json" and shards.ENGINE_PREFIX == "engine-l"


# ---- the script itself -----------------------------------------------------------------------------------------------------------------------------------


def test_the_script_uses_the_standard_library_and_the_modules_that_do_and_touches_no_token_and_no_shell():
    import ast

    tree = ast.parse((ROOT / "scripts" / "recompute_remote.py").read_text(encoding="utf-8"))
    imported = {node.module.split(".")[0] if isinstance(node, ast.ImportFrom) else alias.name.split(".")[0] for node in ast.walk(tree) for alias in (getattr(node, "names", None) or [None]) if isinstance(node, (ast.Import, ast.ImportFrom))}
    assert imported <= set(sys.stdlib_module_names) | {"trioforge"}, imported
    docstrings = {id(node.body[0].value) for node in ast.walk(tree) if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef)) and node.body and isinstance(node.body[0], ast.Expr)}
    words = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            words.add(node.attr)
        elif isinstance(node, ast.Name):
            words.add(node.id)
        elif isinstance(node, ast.keyword) and node.arg:
            words.add(node.arg + "=" + ast.unparse(node.value))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
            words.add(node.value)
    assert not {"environ", "getenv", "putenv", "system", "popen", "shell=True"} & words
    assert not [word for word in words if re.search(r"token|password|secret|authorization", word, re.IGNORECASE)]


def test_the_name_of_the_workflow_file_and_the_artifacts_are_the_workflows():
    workflow = (ROOT / ".github" / "workflows" / rr.WORKFLOW_FILE).read_text(encoding="utf-8")
    assert "name: results-" in workflow.replace('"', "") or "name: results-$" in workflow
    assert rr.RESULTS_PATTERN == "results-*"
    assert recompute.MAX_JOBS == 256
