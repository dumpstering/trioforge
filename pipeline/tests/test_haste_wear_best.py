"""The rule ``haste.wear_best``: a kit for a build that swings a weapon wears the highest worn haste it can use, whatever that costs.

This file holds the rule itself and how it reaches the solver: the rule in the live document (true, class free, a text for the rules page), the loader's refusals (a strict document without it, with a value that is no truth
value; a document that is not strict that holds it), the reading "off" of the frozen level-50 document, the one builder option that carries it (:attr:`trioforge.solver.model.BuildOptions.wear_best_haste`, the builds the
rule applies to), the function of the rules that makes the options of a run (:func:`trioforge.precompute.grid.build_options`) and what the shards record (:func:`trioforge.precompute.grid.build_info`, which names the option
only when it is on, so that every file made under a document that does not hold the rule is what it was, byte for byte). The solver's side is in ``test_haste_bar.py``.
"""

from __future__ import annotations

import ast
import copy
import dataclasses
import json
from fractions import Fraction
from pathlib import Path

import pytest

import frozen
import levels
from trioforge import rules as rules_module
from trioforge.model import roles
from trioforge.precompute import grid
from trioforge.rules import Rules, RulesError
from trioforge.site import content
from trioforge.solver.model import BuildOptions

REPO = Path(__file__).resolve().parents[2]
PACKAGE = REPO / "pipeline" / "trioforge"
RULE = "haste.wear_best"

LIVE = rules_module.load()
FROZEN = frozen.rules()


def live_data():
    return json.loads((REPO / "rules" / "rules.json").read_text(encoding="utf-8"))


def frozen_data():
    return json.loads(frozen.RULES_FILE.read_text(encoding="utf-8"))


def rule_of(data, rule_id):
    return next(rule for rule in data["rules"] if rule["id"] == rule_id)


def without(data, rule_id):
    data = copy.deepcopy(data)
    data["rules"] = [rule for rule in data["rules"] if rule["id"] != rule_id]
    return data


# ---- the rule and the loader ---------------------------------------------------------------------------------------------------------------------------


def test_the_live_document_holds_the_rule_true_and_it_is_free():
    rule = rule_of(live_data(), RULE)
    assert rule["value"] is True and rule["status"] == "active" and rule["seal"] == "model"
    assert rules_module.load_classes()[RULE] == "free"
    assert LIVE.strict and LIVE.get(RULE) is True and rules_module.wears_best_haste(LIVE) is True
    assert LIVE.get(RULE, 55) is True and LIVE.get(RULE, 50) is True  # (a free rule answers the same at any level, with or without one named)


def test_the_text_of_the_rule_says_in_plain_words_what_it_asks_and_that_it_has_no_limit_on_its_cost():
    text = rule_of(live_data(), RULE)["notes"]
    for part in ("always wears the highest worn haste it can use", "even when another kit would score higher", "has no limit on what it may cost", "Tank, Melee damage and Archer", "cap"):
        assert part in text, part
    assert "slightly" not in text.lower() and "slight" not in text.lower()
    assert "haste spell" in text and "takes its own haste off first" in text  # (with a haste spell counted, only as much as still counts under the cap)


def test_the_rules_page_shows_the_rule_from_the_rule_itself():
    book = content.load_rulebook(REPO / "rules" / "rules.json")
    view = book.get(RULE)
    assert view.value == "yes" and view.notes == rule_of(live_data(), RULE)["notes"] and view.title == rule_of(live_data(), RULE)["title"]
    group = next(group for group in book.groups if any(rule.id == RULE for rule in group.rules))
    assert group.key == "haste"


def test_the_frozen_document_never_holds_the_rule_and_is_read_as_off():
    assert not any(rule["id"] == RULE for rule in frozen_data()["rules"]) and not FROZEN.strict
    assert not FROZEN.has(RULE) and rules_module.wears_best_haste(FROZEN) is False


def test_a_strict_document_without_the_rule_is_refused_and_the_message_says_which_rule():
    with pytest.raises(RulesError, match=r"haste\.wear_best"):
        Rules(without(live_data(), RULE))
    made = levels.make_strict(frozen_data())  # (a frozen document made strict is given the rules the frozen file lacks, this one among them)
    assert any(rule["id"] == RULE for rule in made["rules"])


@pytest.mark.parametrize("value", ["yes", 1, None, 0, [True]], ids=["text", "number", "none", "zero", "list"])
def test_a_strict_document_that_holds_the_rule_with_a_value_that_is_no_truth_value_is_refused(value):
    data = live_data()
    rule_of(data, RULE)["value"] = value
    with pytest.raises(RulesError) as error:
        Rules(data)
    assert any(problem.startswith("haste.wear_best is true or false") for problem in error.value.problems) or "haste.wear_best" in str(error.value)


def test_a_strict_document_may_say_false_and_then_no_build_is_held_to_it():
    data = live_data()
    rule_of(data, RULE)["value"] = False
    rules = Rules(data)
    assert rules_module.wears_best_haste(rules) is False and grid.build_options(rules).wear_best_haste == frozenset()


def test_a_document_that_is_not_strict_that_holds_the_rule_is_refused_as_it_is_for_the_listed_bonus():
    data = frozen_data()
    data["rules"].append(copy.deepcopy(rule_of(live_data(), RULE)))
    with pytest.raises(RulesError, match=r"haste\.wear_best is a rule of a strict document"):
        Rules(data)


# ---- the builds the rule applies to: from the rules, not from a list ---------------------------------------------------------------------------------


def swinging_builds(rules):
    """The builds that score weapon damage under ``rules`` (``roles.weapon_factor`` above zero), from ``roles``."""
    return {role for role in roles.ROLES if roles.weapon_factor(rules, role) > 0}


def test_the_rule_is_on_for_the_builds_that_swing_a_weapon_and_off_for_the_others():
    options = grid.build_options(LIVE)
    swinging = swinging_builds(LIVE)
    assert options.wear_best_haste == frozenset(swinging) and swinging
    assert {role for role in roles.ROLES if role not in options.wear_best_haste} == {role for role in roles.ROLES if roles.weapon_factor(LIVE, role) == 0}
    # one build of each kind the rule names: Tank, Melee damage, Archer are on; a build with a stat stick (no weapon term) is off
    for role in ("tank", "melee", "ranged"):
        assert role in options.wear_best_haste, role
    for role in ("shield", "castertank", "caster"):
        assert role not in options.wear_best_haste, role
        assert roles.weapon_factor(LIVE, role) == 0


def test_the_builds_follow_the_weapon_factor_of_the_rules_a_build_whose_factor_is_changed_is_held_or_not():
    data = live_data()
    factors = rule_of(data, "roles.weapon_factor")
    factors["value"] = {**factors["value"], "castertank": 1, "tank": 0}
    rules = Rules(data)
    assert grid.build_options(rules).wear_best_haste == frozenset({"melee", "ranged", "castertank"})
    assert swinging_builds(rules) == set(grid.build_options(rules).wear_best_haste)


def test_the_frozen_document_holds_no_build_to_the_rule():
    assert grid.build_options(FROZEN) == BuildOptions() and grid.build_options(FROZEN).wear_best_haste == frozenset()
    assert swinging_builds(FROZEN)  # (the frozen document has weapon builds too: it is the rule that is off, not the builds)


def test_the_option_is_off_by_default_and_is_a_set_of_builds():
    assert BuildOptions().wear_best_haste == frozenset()
    assert BuildOptions(wear_best_haste=frozenset({"melee"})).wear_best_haste == frozenset({"melee"})
    for bad in ("melee", ["melee"], {"melee": 1}, frozenset({1}), frozenset({""}), True):
        with pytest.raises((TypeError, ValueError)):
            BuildOptions(wear_best_haste=bad)


# ---- what a run records ----------------------------------------------------------------------------------------------------------------------------------


def test_build_info_names_the_option_only_when_it_is_on_so_that_a_run_with_the_rule_off_writes_what_it_wrote_before():
    off = grid.build_info(FROZEN)
    assert off == {"any_rule": "all", "haste_assumed": None} and list(off) == ["any_rule", "haste_assumed"]  # (byte for byte: the same two keys in the same order)
    assert json.dumps(off) == '{"any_rule": "all", "haste_assumed": null}'
    on = grid.build_info(LIVE)
    assert list(on) == ["any_rule", "haste_assumed", "wear_best_haste"] and on["wear_best_haste"] == sorted(swinging_builds(LIVE))
    false = live_data()
    rule_of(false, RULE)["value"] = False
    assert grid.build_info(Rules(false)) == off


def test_the_options_of_a_run_hold_the_rule_of_its_own_rules_in_any_order(tmp_path):
    """One process: the frozen root, the live files, the frozen root again: each run has the options of its own rules (the options are made from the rules each time, and no constant of the module holds them)."""
    assert not hasattr(grid, "BUILD_OPTIONS")
    worlds = {"live": LIVE, "frozen": FROZEN}
    for name in ("live", "frozen", "live", "frozen", "frozen", "live"):
        rules = worlds[name]
        assert (grid.build_options(rules).wear_best_haste != frozenset()) is (name == "live")
        assert ("wear_best_haste" in grid.build_info(rules)) is (name == "live")


def test_a_context_takes_the_options_of_the_rules_of_its_tables():
    from trioforge.data.jsonio import load_strict

    for name, root, catalog in (("live", REPO, REPO / "derived" / "catalog.json"), ("frozen", frozen.ROOT, frozen.CATALOG), ("live", REPO, REPO / "derived" / "catalog.json")):
        tables = frozen.tables() if name == "frozen" else None
        config, _ = grid.load_inputs(("PAL", "MNK", "BER"), catalog_path=catalog, tables_root=root, procs=False, tables=tables, document=load_strict(catalog))
        ctx = grid.Context(config, tables=tables)
        assert ctx.options.wear_best_haste == grid.build_options(ctx.rules).wear_best_haste
        assert (ctx.options.wear_best_haste != frozenset()) is (name == "live")


def test_the_fingerprint_of_a_run_moves_with_the_rules_document(tmp_path):
    """The rule is in ``rules/rules.json``, which is in the fingerprint: a root whose document says false has another fingerprint than the live one (and the build information the run records is another too), and the frozen root's has none of the option."""
    from trioforge.data.jsonio import load_strict

    def inputs(root, catalog, tables=None):
        return grid.load_inputs(("PAL", "MNK", "BER"), catalog_path=catalog, tables_root=root, procs=False, tables=tables, document=load_strict(catalog))[0]

    catalog = REPO / "derived" / "catalog.json"
    data = levels.data_at_55()
    assert rule_of(data, RULE)["value"] is True
    off = copy.deepcopy(data)
    rule_of(off, RULE)["value"] = False
    live = inputs(levels.root_at_55(tmp_path / "on", rules=data), catalog)
    flipped = inputs(levels.root_at_55(tmp_path / "off", rules=off), catalog)
    assert live.fingerprint != flipped.fingerprint
    assert inputs(levels.root_at_55(tmp_path / "on-again", rules=data), catalog).fingerprint == live.fingerprint  # (the same document, the same fingerprint)
    assert live.fingerprint != inputs(frozen.ROOT, frozen.CATALOG, frozen.tables()).fingerprint


# ---- the one place that sets the option -------------------------------------------------------------------------------------------------------------


def option_sets(replaced=None):
    """``{(file, function): [lines]}`` of every place of the package that sets the option: a keyword ``wear_best_haste=`` in a call, an attribute assignment, or a ``**`` of a mapping that holds the key."""
    replaced = replaced or {}
    found = {}
    for path in sorted(PACKAGE.rglob("*.py")):
        if "static" in path.parts or "__pycache__" in path.parts:
            continue
        relative = path.relative_to(PACKAGE).as_posix()
        text = replaced.get(relative)
        tree = ast.parse(path.read_text(encoding="utf-8") if text is None else text)
        owner = {}

        def walk(node, scope):
            for child in ast.iter_child_nodes(node):
                inner = scope
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    inner = f"{scope}.{child.name}" if scope != "<module>" else child.name
                owner[id(child)] = inner
                walk(child, inner)

        walk(tree, "<module>")

        def visit(node, scope):
            for child in ast.iter_child_nodes(node):
                inner = owner.get(id(child), scope) if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) else scope
                hit = False
                if isinstance(child, ast.Call):
                    for keyword in child.keywords:
                        if keyword.arg == "wear_best_haste":
                            hit = True
                        elif keyword.arg is None and (
                            (isinstance(keyword.value, ast.Dict) and any(isinstance(key, ast.Constant) and key.value == "wear_best_haste" for key in keyword.value.keys))
                            or (isinstance(keyword.value, ast.Call) and any(k.arg == "wear_best_haste" for k in keyword.value.keywords))
                        ):
                            hit = True
                elif isinstance(child, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
                    targets = child.targets if isinstance(child, ast.Assign) else [child.target]
                    hit = any(isinstance(t, ast.Attribute) and t.attr == "wear_best_haste" for t in targets)
                elif isinstance(child, ast.Call) and isinstance(child.func, ast.Name) and child.func.id == "setattr":
                    hit = any(isinstance(a, ast.Constant) and a.value == "wear_best_haste" for a in child.args)
                if isinstance(child, ast.Call) and isinstance(child.func, (ast.Name, ast.Attribute)) and getattr(child.func, "id", getattr(child.func, "attr", "")) in ("setattr", "__setattr__"):
                    hit = hit or any(isinstance(a, ast.Constant) and a.value == "wear_best_haste" for a in child.args)
                if hit:
                    found.setdefault((relative, inner), []).append(child.lineno)
                visit(child, inner)

        visit(tree, "<module>")
    return found


#: the one place that sets the option in the package, and the other places that name the field to read or to declare it (a read is no set)
THE_PLACE = ("precompute/grid.py", "build_options")


def test_production_code_sets_the_option_in_one_place_only_the_function_that_makes_the_options_of_a_run_from_its_rules():
    found = option_sets()
    assert set(found) == {THE_PLACE}, f"the option is set outside the one place: {sorted(set(found) - {THE_PLACE})} (and the place sets it: {THE_PLACE in found})"


@pytest.mark.parametrize(
    "path, addition",
    [
        ("solver/solve.py", "\n\ndef sneaky(options):\n    return dataclasses.replace(options, wear_best_haste=frozenset({'melee'}))\n"),
        ("upgrade.py", "\n\ndef sneaky():\n    return BuildOptions(wear_best_haste=frozenset({'tank'}))\n"),
        ("service/engine.py", "\n\ndef sneaky(options):\n    return dataclasses.replace(options, **{'wear_best_haste': frozenset()})\n"),
        ("service/schema.py", "\n\ndef sneaky(options):\n    return dataclasses.replace(options, **dict(wear_best_haste=frozenset()))\n"),
        ("precompute/seals.py", "\n\ndef sneaky(options):\n    object.__setattr__(options, 'wear_best_haste', frozenset())\n"),
        ("solver/robust.py", "\n\ndef sneaky(options):\n    setattr(options, 'wear_best_haste', frozenset())\n"),
    ],
)
def test_the_scan_sees_a_set_of_the_option_anywhere_else(path, addition):
    text = (PACKAGE / path).read_text(encoding="utf-8") + addition
    assert set(option_sets({path: text})) == {THE_PLACE, (path, "sneaky")}


def test_a_request_to_the_service_cannot_set_the_option():
    """The service's request schema names no field for it (a request is refused for a field it does not know), and the options of its views are the context's."""
    from trioforge.service import schema

    text = (PACKAGE / "service" / "schema.py").read_text(encoding="utf-8")
    assert "wear_best_haste" not in text
    with pytest.raises(schema.RequestError):
        schema.parse_request({"trio": "pal-mnk-ber", "level": 55, "race": "OGR", "role": "tank", "setup": "dw", "tier": 4, "evidence": "wiki", "buffs": "own", "wear_best_haste": []})
