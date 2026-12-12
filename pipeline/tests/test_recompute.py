"""Tests of ``trioforge.recompute``: the matrix of the manual workflow that runs the kit batch on GitHub's runners, the job that runs one share of it, and the summary.

The module uses the standard library only (the first job of the workflow installs nothing), and what it is given by a person (the inputs of the workflow) is checked against the real
list of trios before anything is made from it. Nothing here runs the batch or touches the network: the batch is a fake.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from trioforge import recompute
from trioforge.precompute import assemble

ROOT = Path(__file__).resolve().parents[2]
FIRST, SECOND, THIRD = "war-clr-pal", "war-clr-rng", "war-clr-shd"


# ---- the list of trios -----------------------------------------------------------------------------------------------------------------------------------


def test_the_list_is_the_560_trios_of_the_grid_in_the_order_of_the_release_build():
    assert recompute.all_trios() == assemble.grid_trios()
    assert len(recompute.all_trios()) == 560
    assert recompute.all_trios()[0] == FIRST and recompute.all_trios()[-1] == "enc-bst-ber"


def test_the_module_imports_with_the_standard_library_only():
    # -I ignores the environment and -S skips site-packages, which holds every dependency: the first job of the workflow installs nothing
    code = "import sys; sys.path.insert(0, sys.argv[1]); import trioforge.recompute"
    done = subprocess.run([sys.executable, "-I", "-S", "-c", code, str(ROOT / "pipeline")], capture_output=True, text=True, timeout=60, check=False)
    assert done.returncode == 0, done.stderr


# ---- which trios -----------------------------------------------------------------------------------------------------------------------------------------


def test_all_is_every_trio():
    assert recompute.parse_trios("all") == list(recompute.all_trios())


def test_a_slice_is_a_run_of_the_list_with_both_ends_in_it():
    assert recompute.parse_trios("0-255") == list(recompute.all_trios()[:256])
    assert recompute.parse_trios("256-511") == list(recompute.all_trios()[256:512])
    assert recompute.parse_trios("512-559") == list(recompute.all_trios()[512:])
    assert recompute.parse_trios("7-7") == [recompute.all_trios()[7]]


def test_a_comma_separated_list_of_slugs_keeps_its_order_and_allows_spaces_after_the_commas():
    assert recompute.parse_trios(f"{SECOND}, {FIRST}") == [SECOND, FIRST]
    assert recompute.parse_trios(f"  {FIRST}  ") == [FIRST]


@pytest.mark.parametrize(
    "text",
    [
        "",
        "   ",
        "none",
        "ALL",
        "all,all",
        "war-clr-xyz",  # not a class
        "war-clr-war",  # a class twice
        "clr-war-pal",  # the right classes, not in the order of the list: not a trio of the list
        "WAR-CLR-PAL",  # the slug is lower case
        f"{FIRST},{FIRST}",  # twice
        f"{FIRST},",
        f",{FIRST}",
        f"{FIRST},,{SECOND}",
        "war-clr",
        "war-clr-pal-rng",
        "5-2",  # a slice that runs backwards
        "0-560",  # past the last trio
        "560-560",
        "0-99999999999999999999",
        "-1-5",
        "1-",
        "-5",
        "a-b",
        "1-2-3",
        "1 - 2",
        "01-5",  # a number written another way than the plain one
        "1.5-3",
        "0x1-0x5",
        "٠-٥",  # Arabic-Indic digits, which int() would read
        "0-5,war-clr-pal",  # a slice and a list are not mixed
        "all\n",  # (a newline inside is refused: only the ends are trimmed of spaces, not of control characters)
        f"{FIRST}\n{SECOND}",
        "x" * 20000,
    ],
)
def test_a_list_of_trios_that_is_not_one_of_the_three_forms_is_refused(text):
    with pytest.raises(recompute.Refused):
        recompute.parse_trios(text)


@pytest.mark.parametrize(
    "text",
    [
        f"{FIRST};id",
        f"{FIRST}; rm -rf x",
        f"{FIRST} && echo x",
        f"{FIRST} || echo x",
        f"{FIRST} | cat",
        f"{FIRST}$(id)",
        f"{FIRST}`id`",
        "$" + "{{ secrets.TOKEN }}",
        "$" + "{HOME}",
        f"{FIRST}'",
        f'{FIRST}"',
        f"{FIRST}>x",
        f"{FIRST}<x",
        f"{FIRST}\\",
        f"{FIRST}\r{SECOND}",
        f"{FIRST}\t{SECOND}",
        f"{FIRST}\x00",
        f"{FIRST}%0A",
        f"{FIRST},$(id)",
        "../../x",
        "*",
        "war-*-pal",
        "war-clr-pal --processes 99",
    ],
)
def test_a_shell_metacharacter_in_the_list_of_trios_is_refused_and_never_echoed_as_it_is(text):
    with pytest.raises(recompute.Refused) as raised:
        recompute.parse_trios(text)
    shown = str(raised.value)
    assert "\n" not in shown and "\r" not in shown and "\x00" not in shown


# ---- the tiers, the evidence level, the size of a job ----------------------------------------------------------------------------------------------------


def test_no_tiers_means_the_scope_the_batch_has_by_itself():
    assert recompute.parse_tiers("") is None
    assert recompute.parse_tiers("  ") is None


def test_tiers_are_a_set_of_tiers_with_the_default_one_in_it_given_in_order():
    assert recompute.parse_tiers("0,4,10") == (0, 4, 10)
    assert recompute.parse_tiers("10, 4 ,0") == (0, 4, 10)
    assert recompute.parse_tiers("4") == (4,)


@pytest.mark.parametrize("text", ["0,10", "0,4,4", "4,12", "4,-1", "4,x", "0,,4", "4;id", "4,\n5", "0-4", "04", "٤", "4,10,", "$" + "{{ 4 }}"])
def test_tiers_that_are_not_a_set_of_tiers_with_the_default_one_are_refused(text):
    with pytest.raises(recompute.Refused):
        recompute.parse_tiers(text)


def test_the_tiers_without_the_tier_of_the_default_view_are_refused_with_the_batchs_own_reason():
    with pytest.raises(recompute.Refused, match=r"\+4"):
        recompute.parse_tiers("0,10")


def test_the_evidence_level_is_wiki_by_default_and_strict_is_refused_because_the_seen_flags_are_not_on_github():
    assert recompute.parse_evidence("") == "wiki"
    assert recompute.parse_evidence("wiki") == "wiki"
    with pytest.raises(recompute.Refused) as raised:
        recompute.parse_evidence("strict")
    assert "seen" in str(raised.value) and "not on GitHub" in str(raised.value)


@pytest.mark.parametrize("text", ["all", "Wiki", "wiki,strict", "wiki;id", "strict\n", "wiki\n"])
def test_any_other_evidence_level_is_refused(text):
    with pytest.raises(recompute.Refused):
        recompute.parse_evidence(text)


def test_spaces_around_the_evidence_level_are_trimmed_as_they_are_for_the_other_inputs():
    assert recompute.parse_evidence(" wiki ") == "wiki"


def test_how_many_trios_a_job_takes_is_a_whole_number_from_one_to_the_most_a_job_can_hold():
    assert recompute.parse_per_job("") == recompute.DEFAULT_PER_JOB
    assert recompute.parse_per_job("1") == 1
    assert recompute.parse_per_job(str(recompute.MAX_PER_JOB)) == recompute.MAX_PER_JOB
    for text in ("0", "-1", "x", "1.5", "1e1", str(recompute.MAX_PER_JOB + 1), "٢", "2;id", "2\n"):
        with pytest.raises(recompute.Refused):
            recompute.parse_per_job(text)


def test_the_default_job_is_inside_the_most_a_job_can_hold_and_the_most_is_inside_the_budget_that_is_inside_the_timeout():
    assert 1 <= recompute.DEFAULT_PER_JOB <= recompute.MAX_PER_JOB
    assert recompute.MAX_PER_JOB * recompute.LEAST_TRIO_SECONDS <= recompute.JOB_BUDGET_SECONDS
    assert recompute.JOB_BUDGET_SECONDS + recompute.SETUP_SECONDS <= recompute.JOB_TIMEOUT_MINUTES * 60


# ---- the matrix ------------------------------------------------------------------------------------------------------------------------------------------


def _matrix(count, per_job):
    return recompute.make_matrix(list(recompute.all_trios()[:count]), per_job)


def test_the_trios_go_to_jobs_in_order_and_each_trio_is_in_exactly_one_job():
    matrix = _matrix(10, 4)
    jobs = matrix["include"]
    assert [job["job"] for job in jobs] == ["000", "001", "002"]
    taken = [slug for job in jobs for slug in job["trios"].split(" ")]
    assert taken == list(recompute.all_trios()[:10])


def test_a_job_takes_at_most_the_number_asked_and_the_jobs_are_as_even_as_they_can_be():
    for count, per_job in [(10, 4), (560, 3), (560, 4), (560, 12), (7, 7), (7, 100), (1, 1), (256, 1), (255, 2)]:
        sizes = [len(job["trios"].split(" ")) for job in _matrix(count, per_job)["include"]]
        assert max(sizes) <= per_job
        assert max(sizes) - min(sizes) <= 1
        assert sum(sizes) == count
        assert len(sizes) == -(-count // per_job)  # (no more jobs than the number asked for needs)


def test_a_matrix_has_at_most_256_jobs_and_a_run_that_would_have_more_is_refused_with_the_number_that_would_do():
    assert recompute.MAX_JOBS == 256
    assert len(_matrix(560, 3)["include"]) == 187
    assert len(_matrix(256, 1)["include"]) == 256
    with pytest.raises(recompute.Refused) as raised:
        _matrix(257, 1)
    assert "256" in str(raised.value) and "2 per job" in str(raised.value)
    with pytest.raises(recompute.Refused) as raised:
        _matrix(560, 2)
    assert "3 per job" in str(raised.value)


def test_an_empty_or_unknown_list_makes_no_matrix():
    with pytest.raises(recompute.Refused):
        recompute.make_matrix([], 3)
    with pytest.raises(recompute.Refused):
        recompute.make_matrix(["war-clr-xyz"], 3)
    with pytest.raises(recompute.Refused):
        recompute.make_matrix([FIRST, FIRST], 3)


def test_the_name_of_a_job_says_which_trios_it_has():
    job = recompute.make_matrix([FIRST, SECOND, THIRD], 3)["include"][0]
    assert job["name"] == f"{FIRST} .. {THIRD}"
    assert recompute.make_matrix([FIRST], 3)["include"][0]["name"] == FIRST


# ---- the first job: the inputs come in through the environment, and the matrix goes out through the file of outputs --------------------------------------


def _env(tmp_path, **inputs):
    values = {"RECOMPUTE_TRIOS": FIRST, "RECOMPUTE_TIERS": "", "RECOMPUTE_EVIDENCE": "wiki", "RECOMPUTE_PER_JOB": "", "GITHUB_OUTPUT": str(tmp_path / "out.txt")}
    values.update({f"RECOMPUTE_{name.upper()}": value for name, value in inputs.items()})
    return values


def _outputs(tmp_path):
    lines = (tmp_path / "out.txt").read_text(encoding="utf-8").splitlines()
    return dict(line.split("=", 1) for line in lines)


def test_the_prepare_step_writes_the_matrix_and_the_counts_to_the_file_of_outputs(tmp_path, capsys):
    code = recompute.main(["prepare"], env=_env(tmp_path, trios="0-9", per_job="4"))
    assert code == 0
    out = _outputs(tmp_path)
    assert json.loads(out["matrix"]) == recompute.make_matrix(list(recompute.all_trios()[:10]), 4)
    assert out["trios"] == "10" and out["jobs"] == "3"
    assert "\n" not in out["matrix"]
    assert "10 trios" in capsys.readouterr().out


def test_the_prepare_step_with_a_refused_input_exits_2_with_one_annotation_and_writes_no_matrix(tmp_path, capsys):
    for inputs in (dict(trios="war-clr-pal; id"), dict(trios="0-999"), dict(tiers="0,10"), dict(evidence="strict"), dict(per_job="0"), dict(trios="all", per_job="2")):
        (tmp_path / "out.txt").unlink(missing_ok=True)
        code = recompute.main(["prepare"], env=_env(tmp_path, **inputs))
        out = capsys.readouterr().out
        assert code == 2, inputs
        assert out.startswith("::error") and out.count("\n") == 1, (inputs, out)
        assert not (tmp_path / "out.txt").exists() or "matrix" not in _outputs(tmp_path), inputs


def test_an_input_that_is_not_in_the_environment_is_refused_and_the_names_of_the_variables_are_the_workflows(tmp_path):
    env = _env(tmp_path)
    del env["RECOMPUTE_TRIOS"]
    assert recompute.main(["prepare"], env=env) == 2
    assert recompute.INPUT_VARIABLES == ("RECOMPUTE_TRIOS", "RECOMPUTE_TIERS", "RECOMPUTE_EVIDENCE", "RECOMPUTE_PER_JOB")


def test_the_annotation_of_a_refusal_cannot_carry_a_second_command(tmp_path, capsys):
    recompute.main(["prepare"], env=_env(tmp_path, trios=f"{FIRST}\n::set-output name=x::y"))
    out = capsys.readouterr().out
    assert out.count("\n") == 1 and out.startswith("::error")
    assert "\n::" not in out
    assert re.fullmatch(r"::error title=[^:\n]*::[^\n]*\n", out), out


def test_the_milestone_trio_is_accepted_with_a_warning_that_it_will_not_fit_a_job_unless_its_tiers_are_narrowed(tmp_path, capsys):
    assert recompute.main(["prepare"], env=_env(tmp_path, trios="pal-mnk-ber,war-clr-pal")) == 0
    out = capsys.readouterr().out
    assert out.count("::warning title=recompute::pal-mnk-ber has every tier") == 1
    assert "pal-mnk-ber" in json.loads(_outputs(tmp_path)["matrix"])["include"][0]["trios"]
    (tmp_path / "out.txt").unlink()
    assert recompute.main(["prepare"], env=_env(tmp_path, trios="pal-mnk-ber", tiers="0,4,10")) == 0
    assert "::warning" not in capsys.readouterr().out
    assert recompute.main(["prepare"], env=_env(tmp_path, trios="war-clr-pal")) == 0
    assert "::warning" not in capsys.readouterr().out
