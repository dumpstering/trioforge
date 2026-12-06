"""One command, one world.

The loader of a document that is not strict answers any level, because the fixture generators of the frozen world need that. A production command must not: it works in the world of the rules it reads. The
browser exporter refuses a level that is not the level of the rules of its root, the kit checks have no default root, refuse results and tables that are two worlds (another level, or one strict and one not),
refuse a kit of another level than the rules, and refuse a shard that names no level.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from kits_fixture import base_items, make_results, row

import frozen
import levels
import trioforge.rules as rules_module
from trioforge.checks.exchange import ExchangeRates
from trioforge.checks.kits import Context
from trioforge.checks.results import Results, ResultsError
from trioforge.export import browser
from trioforge.site import build

REPO = Path(__file__).resolve().parents[2]
PIPELINE = REPO / "pipeline"
LIVE = rules_module.load()
TRIO = "pal-mnk-enc"
KIT = {"WAIST": "Brawn Belt", "HANDS": "Bruiser Mitts", "PRIMARY": "Sorrel Staff"}


def run_module(module, *args):
    """A command of the package in a process of its own: ``(exit code, stdout, stderr)``."""
    env = {**os.environ, "PYTHONPATH": str(PIPELINE)}
    done = subprocess.run([sys.executable, "-m", module, *(str(a) for a in args)], capture_output=True, text=True, env=env, cwd=REPO, timeout=300)
    return done.returncode, done.stdout, done.stderr


# ---- the browser exporter -------------------------------------------------------------------------------------------------------------------------------


def test_the_browser_command_refuses_a_level_that_is_not_the_level_of_the_rules_of_its_root_and_writes_nothing(tmp_path):
    """The command of the scenario: the frozen root is level 50, and ``--level 55`` used to write a level-55 bundle from level-50 rules with exit 0."""
    out = tmp_path / "out"
    code, stdout, stderr = run_module("trioforge.export.browser", "--out", out, "--trio", "pal-mnk-ber", "--level", 55, "--root", frozen.ROOT, "--catalog", frozen.CATALOG)
    assert code == 2 and stdout == ""
    assert "55" in stderr and "50" in stderr and "level" in stderr and stderr.count("\n") == 1  # (one line, naming both)
    assert not out.exists()


def test_the_browser_command_refuses_the_level_of_the_frozen_world_on_the_live_root(tmp_path, capsys):
    out = tmp_path / "out"
    code = browser.main(["--out", str(out), "--trio", "pal-mnk-ber", "--level", "50", "--root", str(REPO)])
    assert code == 2 and not out.exists()
    err = capsys.readouterr().err
    assert "50" in err and str(LIVE.get("level.current")) in err


def test_the_browser_command_takes_the_level_of_its_rules_asked_for_or_not(tmp_path):
    catalog = tmp_path / "catalog.json"
    catalog.write_text(json.dumps({"version": "2026-01-01", "items": []}), encoding="utf-8")
    for name, extra in (("asked", ["--level", "50"]), ("default", [])):
        code, _, stderr = run_module("trioforge.export.browser", "--out", tmp_path / name, "--trio", "pal-mnk-ber", *extra, "--root", frozen.ROOT, "--catalog", catalog)
        assert code == 0, stderr
        assert (tmp_path / name / "bundles" / "pal-mnk-ber-l50.json").is_file()


# ---- the kit checks ----------------------------------------------------------------------------------------------------------------------------------


def test_the_kit_check_command_has_no_default_root(tmp_path):
    results = make_results(tmp_path / "results", base_items(), {TRIO: [row("tank", 4, KIT, value=1.0)]})
    code, stdout, stderr = run_module("trioforge.checks.kits", "--results", results)
    assert code == 2 and "--root" in stderr and "required" in stderr and stdout == ""
    code, stdout, stderr = run_module("trioforge.checks.kits", "--results", results, "--root", frozen.ROOT, "--no-named")
    assert code == 0 and stdout.startswith("TrioForge kit checks"), stderr


def strict_copy_of_the_frozen_rules():
    """The frozen document read strictly (level 50): a second world at the same level."""
    return rules_module.Rules(levels.make_strict(json.loads(frozen.RULES_FILE.read_text(encoding="utf-8"))))


def results_of(tmp_path, rules, *, level, name="results"):
    root = make_results(tmp_path / name, base_items(), {TRIO: [row("tank", 4, KIT, value=1.0)]}, rules_version=rules.version, level=level)
    return Results(root, rules=rules)


def test_a_context_of_results_and_tables_of_two_levels_is_refused_and_says_both(tmp_path):
    results = results_of(tmp_path, frozen.rules(), level=50)
    with pytest.raises(ResultsError) as error:
        Context(results, REPO)  # (the checkout: level 55)
    message = str(error.value)
    assert "two worlds" in message and "level.current" in message and "50" in message and "55" in message
    with pytest.raises(ResultsError) as error:
        Context(results_of(tmp_path, LIVE, level=55, name="live"), frozen.ROOT)
    assert "55" in str(error.value) and "50" in str(error.value)


def test_a_context_of_results_read_strictly_and_tables_that_are_not_is_refused_though_the_level_is_the_same(tmp_path):
    strict = strict_copy_of_the_frozen_rules()
    assert strict.strict and strict.get("level.current") == 50
    with pytest.raises(ResultsError) as error:
        Context(results_of(tmp_path, strict, level=50), frozen.ROOT)
    assert "reading" in str(error.value) and "not strict" in str(error.value) and "two worlds" in str(error.value)


def test_a_context_of_one_world_is_made_in_either_world(tmp_path):
    assert Context(results_of(tmp_path, frozen.rules(), level=50, name="old"), frozen.ROOT, min_set_items=2).rules.get("level.current") == 50
    assert Context(results_of(tmp_path, LIVE, level=55, name="live"), REPO, min_set_items=2).rules.get("level.current") == 55


@pytest.mark.parametrize(
    ("world", "rules", "root", "shard_level"),
    [("frozen", frozen.rules(), frozen.ROOT, 55), ("live", LIVE, REPO, 50)],
)
def test_a_kit_whose_level_is_not_the_level_of_the_rules_is_refused_with_its_name_its_level_and_the_level_of_the_rules(tmp_path, world, rules, root, shard_level):
    results = results_of(tmp_path, rules, level=shard_level)
    context = Context(results, root, min_set_items=2)
    (kit,) = results.kits(TRIO)
    assert kit.level == shard_level
    rules_level = rules.get("level.current")
    for ask in (context.evaluate, context.buff_totals, ExchangeRates(context).value, ExchangeRates(context).rates):
        with pytest.raises(ResultsError) as error:
            ask(kit)
        message = str(error.value)
        assert TRIO in message and "tank" in message and "+4" in message, (ask, message)
        assert f"level {shard_level}" in message and f"level {rules_level}" in message, (ask, message)


def test_a_kit_of_the_level_of_the_rules_is_valued(tmp_path):
    for rules, root, level in ((frozen.rules(), frozen.ROOT, 50), (LIVE, REPO, 55)):
        results = results_of(tmp_path, rules, level=level, name=f"ok-{level}")
        context = Context(results, root, min_set_items=2)
        (kit,) = results.kits(TRIO)
        assert set(context.evaluate(kit)) and ExchangeRates(context).value(kit) != 0


def test_a_shard_that_names_no_level_is_refused(tmp_path):
    """Every committed fixture shard and every published shard names its level, so a shard that does not is no shard of any world (it was read as level 50)."""
    root = make_results(tmp_path / "nolevel", base_items(), {TRIO: [row("tank", 4, KIT, value=1.0)]})
    path = root / TRIO / "wiki-own.json"
    shard = json.loads(path.read_text(encoding="utf-8"))
    del shard["level"]
    path.write_text(json.dumps(shard), encoding="utf-8")
    results = Results(root, rules=frozen.rules())
    with pytest.raises(ResultsError) as error:
        results.kits(TRIO)
    assert "level" in str(error.value) and "wiki-own.json" in str(error.value)


def shard_with_level(tmp_path, name, **change):
    """A results folder whose one shard has ``level`` set to the value in ``change`` (or without the key when ``change`` is empty), and the ``ResultsError`` that reading its kits raises."""
    root = make_results(tmp_path / name, base_items(), {TRIO: [row("tank", 4, KIT, value=1.0)]})
    path = root / TRIO / "wiki-own.json"
    shard = json.loads(path.read_text(encoding="utf-8"))
    if "level" in change:
        shard["level"] = change["level"]
    else:
        del shard["level"]
    path.write_text(json.dumps(shard), encoding="utf-8")
    with pytest.raises(ResultsError) as error:
        Results(root, rules=frozen.rules()).kits(TRIO)
    return str(error.value)


@pytest.mark.parametrize("held", [50.0, "50", True], ids=["float", "text", "bool"])
def test_a_shard_whose_level_is_there_with_the_wrong_type_is_refused_and_the_message_says_what_it_holds(tmp_path, held):
    message = shard_with_level(tmp_path, "wrongtype", level=held)
    assert "wiki-own.json" in message and "level" in message
    assert repr(held) in message and type(held).__name__ in message and "whole number" in message  # (the key is there, and what it holds)
    assert "names no level" not in message


def test_a_shard_without_the_level_key_keeps_the_message_it_had(tmp_path):
    message = shard_with_level(tmp_path, "nokey")
    assert "wiki-own.json" in message and "names no level" in message and "whole number" not in message


def test_every_committed_shard_names_its_level():
    """The refusal above is possible because none of the committed shards lacks it."""
    found = 0
    for path in (REPO / "fixtures").rglob("*.json"):
        document = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(document, dict) and {"scenarios", "places", "kits"} <= set(document):
            found += 1
            assert isinstance(document.get("level"), int), path.name
    assert found >= 8


# ---- one function for both --------------------------------------------------------------------------------------------------------------------------


def test_the_command_of_the_kit_checks_reads_the_rules_of_the_results_and_the_tables_root_from_the_same_root():
    """The docstring of ``Context`` says that on the command's path the world check compares a document with itself, and that what refuses results of another world there is the level of each kit and the version
    label: that holds while ``main`` gives the results and the context the one ``--root``. A change to either call that breaks it says so here."""
    import ast

    from trioforge.checks import kits

    tree = ast.parse(Path(kits.__file__).read_text(encoding="utf-8"))
    main = next(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == "main")
    calls = {node.func.id: node for node in ast.walk(main) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("Results", "Context")}
    loaded = next(keyword.value for keyword in calls["Results"].keywords if keyword.arg == "rules")
    assert ast.unparse(loaded) == "rules_module.load(args.root / 'rules' / 'rules.json')"
    assert [ast.unparse(argument) for argument in calls["Context"].args] == ["results", "args.root"]
    doc = kits.Context.__doc__
    assert "require_level" in doc and "rules_mismatch" in doc and "compares a document with itself" in doc


def test_the_build_and_the_kit_checks_ask_one_function_whether_two_rules_are_one_world(tmp_path, monkeypatch):
    calls = []

    def verdict(mine, theirs):
        calls.append((mine, theirs))
        return ("sentinel", "A", "B")

    monkeypatch.setattr(rules_module, "world_difference", verdict)
    with pytest.raises(build.BuildError) as build_error:
        build.check_rules_pairing(REPO / "rules" / "rules.json", frozen.ROOT)  # (bytes that differ from the root's own: the function decides)
    with pytest.raises(ResultsError) as checks_error:
        Context(results_of(tmp_path, frozen.rules(), level=50), frozen.ROOT)
    assert "sentinel" in str(build_error.value) and "sentinel" in str(checks_error.value) and len(calls) == 2


def test_the_function_says_what_makes_two_documents_two_worlds():
    assert rules_module.world_difference(LIVE, LIVE) is None and rules_module.world_difference(frozen.rules(), frozen.rules()) is None
    assert rules_module.world_difference(frozen.rules(), LIVE) == ("level.current", 50, 55)
    assert rules_module.world_difference(strict_copy_of_the_frozen_rules(), frozen.rules()) == ("reading", "strict", "not strict")
