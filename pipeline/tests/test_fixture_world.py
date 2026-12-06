"""The fixture generators take the root and the level they are run with (the frozen world is where the committed fixtures are made).

The parity generator (``trioforge.export.fixtures``) and the evaluator's term cases (``trioforge.export.evaluate_terms``) used to read the checkout's rules and ``level.current``; they take ``--root`` and
``--level`` now, and what they make from the frozen root is what the committed fixtures were made from (the tests that compare with the committed files are in ``test_export_fixtures.py`` and
``test_export_evaluate_terms.py``). Nothing here changes what a run with the defaults writes.
"""

from __future__ import annotations

import json

import frozen
import pytest

from trioforge.export import evaluate_terms, fixture_cases, fixtures

CATALOG = frozen.CATALOG  # (the frozen world's: a generator run on the frozen root takes the catalog that world was made with)


@pytest.fixture(scope="module")
def inputs():
    return fixtures.shared_inputs(frozen.ROOT, CATALOG)


def test_the_inputs_of_the_frozen_root_are_its_rules_at_its_level(inputs):
    assert inputs.root == frozen.ROOT and inputs.rules.version == frozen.RULES_VERSION
    assert inputs.level == frozen.LEVEL == inputs.rules.get("level.current")


def test_the_inputs_take_the_level_they_are_given_whatever_the_rules_say(inputs):
    at_55 = fixtures.shared_inputs(frozen.ROOT, CATALOG, level=55)
    assert at_55.level == 55 and at_55.rules.get("level.current") == 50 and at_55 is not inputs
    assert fixtures.shared_inputs(frozen.ROOT, CATALOG, level=55) is at_55  # (kept, as the inputs of a level are)
    assert fixtures.shared_inputs(frozen.ROOT, CATALOG) is not at_55
    with pytest.raises(ValueError, match="level"):
        fixture_cases.Inputs(frozen.ROOT, CATALOG, level=True)
    with pytest.raises(ValueError, match="level"):
        fixture_cases.Inputs(frozen.ROOT, CATALOG, level=0)


def test_a_run_says_the_level_it_was_made_at(tmp_path, inputs):
    made = fixtures.generate(tmp_path / "a", 1, scale="tiny", families=["items"], inputs=inputs)
    assert (made["level"], made["rules_version"]) == (frozen.LEVEL, frozen.RULES_VERSION)
    other = fixtures.generate(tmp_path / "b", 1, scale="tiny", families=["items"], root=frozen.ROOT, catalog=CATALOG, level=55)
    assert other["level"] == 55 and other["rules_version"] == frozen.RULES_VERSION


def test_the_command_takes_the_root_and_the_level(tmp_path, capsys):
    out = tmp_path / "out"
    argv = ["--out", str(out), "--scale", "tiny", "--families", "items", "--root", str(frozen.ROOT), "--catalog", str(CATALOG), "--level", "55"]
    assert fixtures.main(argv) == 0
    assert json.loads((out / "manifest.json").read_text(encoding="ascii"))["level"] == 55
    assert "rules 2026-11-19" in capsys.readouterr().out
    assert fixtures.main([*argv[:-1], "0"]) == 2 and "level" in capsys.readouterr().err  # (a level is a whole number from 1: a refusal, as the command's others are)


def test_a_case_is_read_back_with_the_rules_it_was_made_with(inputs):
    case = json.loads((frozen.REPO / "fixtures" / "parity" / "brute" / "brute-000.json").read_text(encoding="utf-8"))
    assert fixtures.load_items(case, rules=frozen.rules())  # (the committed case is of the frozen rules, whatever the checkout's say)
    wrong = {**case, "rules_version": "2099-01-01"}
    with pytest.raises(fixtures.FixtureError, match="2099-01-01"):
        fixtures.load_items(wrong, rules=frozen.rules())


def test_the_term_cases_are_made_for_the_root_and_the_level_they_are_given(monkeypatch, tmp_path):
    seen = []
    committed = json.loads(evaluate_terms.PATH.read_text(encoding="ascii"))

    def spy(root, level=None):
        seen.append((root, level))
        return committed

    monkeypatch.setattr(evaluate_terms, "build", spy)
    monkeypatch.setattr(evaluate_terms, "render", lambda doc: "{}\n")
    assert evaluate_terms.main(["--out", str(tmp_path / "a.json"), "--root", str(frozen.ROOT), "--level", "50"]) == 0
    assert evaluate_terms.main(["--out", str(tmp_path / "b.json"), "--root", str(frozen.ROOT)]) == 0
    assert seen == [(frozen.ROOT, 50), (frozen.ROOT, None)]
    with pytest.raises(SystemExit):
        evaluate_terms.main(["--out", str(tmp_path / "c.json")])  # (no root: the command refuses, and reads no checkout)
    assert seen == [(frozen.ROOT, 50), (frozen.ROOT, None)]
