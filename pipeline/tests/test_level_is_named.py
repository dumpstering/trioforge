"""Every call of the functions that work a weapon's damage out names the level it is for.

``damage_index``, ``damage_index_exact`` (:mod:`trioforge.model.weapons`) and ``weapon_index`` (:mod:`trioforge.model.formulas`) take a ``level`` that defaults to 50: the level of the character is what the main hand's damage
bonus is made from (:func:`trioforge.model.weapons.fallback_bonus`), and the dual-wield rule is read at it. A call of the package that leaves it out would value every weapon for a level-50 character whatever the rules
say, and nothing would fail. This test reads the package (not the tests, which may leave it out to say a level-50 thing) and fails for every call that does not name the level, with its file and line.

A call names the level by ``level=`` with something that is not the constant ``None``, or, for ``weapon_index``, whose ``level`` is a positional parameter, by an argument in its place. A call that unpacks a mapping
(``**options``) is not seen to name it and fails too, and so does an import of one of the functions under another name, which would let a call escape the scan.

A function taken as a value escapes the same way (``index = wp.damage_index_exact``, ``functools.partial(fm.weapon_index, ...)``, ``getattr(module, "weapon_index")``, a star import of the module that holds it), so every mention of one of the
three in the package that is not the function of a direct call fails too, unless it is on :data:`MENTIONS` with its reason, and so does a star import of the two modules. A mention is on the list by its file, its name, its kind (a value or a string) and
its number: a second mention of a name in a file that lists one, or a mention of another kind, fails.
"""

from __future__ import annotations

import ast
import inspect
from collections import Counter
from pathlib import Path

import pytest

from trioforge.model import formulas, weapons

PACKAGE = Path(__file__).resolve().parents[2] / "pipeline" / "trioforge"
#: the functions that take a level, by the name a call is made under
FUNCTIONS = {"damage_index": weapons.damage_index, "damage_index_exact": weapons.damage_index_exact, "weapon_index": formulas.weapon_index}


def level_position(function):
    """The index of the positional parameter ``level`` of ``function``, or None when it can be given by keyword only."""
    for index, parameter in enumerate(inspect.signature(function).parameters.values()):
        if parameter.name == "level":
            return index if parameter.kind in (parameter.POSITIONAL_ONLY, parameter.POSITIONAL_OR_KEYWORD) else None
    raise AssertionError(f"{function.__name__} has no level parameter")


POSITIONS = {name: level_position(function) for name, function in FUNCTIONS.items()}


def call_name(node):
    function = node.func
    if isinstance(function, ast.Attribute):
        return function.attr
    if isinstance(function, ast.Name):
        return function.id
    return None


def names_the_level(node, name):
    for keyword in node.keywords:
        if keyword.arg == "level":
            return not (isinstance(keyword.value, ast.Constant) and keyword.value.value is None)
    position = POSITIONS[name]
    if position is not None and not any(isinstance(argument, ast.Starred) for argument in node.args[: position + 1]):
        return len(node.args) > position
    return False


def calls(directory):
    """Every call of one of :data:`FUNCTIONS` under ``directory``, with whether it names the level: ``(path, line, name, names_the_level)``; and every import of one under another name: ``(path, line, name, None)``."""
    found = []
    for path in sorted(directory.rglob("*.py")):
        if "static" in path.parts:
            continue
        relative = path.relative_to(directory).as_posix()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and call_name(node) in FUNCTIONS:
                found.append((relative, node.lineno, call_name(node), names_the_level(node, call_name(node))))
            elif isinstance(node, ast.ImportFrom):
                found.extend((relative, node.lineno, alias.name, None) for alias in node.names if alias.name in FUNCTIONS and alias.asname not in (None, alias.name))
    return sorted(found, key=lambda row: (row[0], row[1]))


#: the modules that define the functions: a star import of one takes the functions in unseen
MODULES = ("weapons", "formulas")
#: the mentions of one of the functions that are not the function of a direct call and have to stay, by file, name and kind (as :func:`mentions` says it), each with how many there are and its reason: one more of the same, or one of another kind, is not excused
MENTIONS = {
    ("model/weapons.py", "damage_index", "a string"): (1, "the export list of the module (a string in __all__)"),
    ("model/weapons.py", "damage_index_exact", "a string"): (1, "the export list of the module (a string in __all__)"),
    ("model/formulas.py", "weapon_index", "a string"): (1, "the export list of the module (a string in __all__)"),
    ("export/browser.py", "weapon_index", "a string"): (1, "a key of the table of constants that the browser's engine reads (the name of a section of the table, not the function)"),
}


def mentions(directory):
    """Every mention under ``directory`` of one of :data:`FUNCTIONS` that is not the function of a direct call, and every star import of one of :data:`MODULES`: ``(path, line, name, how)`` with ``how`` ``"a value"`` (a name or an attribute: ``index = wp.damage_index_exact``,
    an argument of ``functools.partial``), ``"a string"`` (``getattr(module, "weapon_index")``, an entry of ``__all__``) or ``"a star import"``. An import under another name is :func:`calls`' own finding."""
    found = []
    for path in sorted(directory.rglob("*.py")):
        if "static" in path.parts:
            continue
        relative = path.relative_to(directory).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        direct = {id(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)}
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and node.id in FUNCTIONS and id(node) not in direct:
                found.append((relative, node.lineno, node.id, "a value"))
            elif isinstance(node, ast.Attribute) and node.attr in FUNCTIONS and id(node) not in direct:
                found.append((relative, node.lineno, node.attr, "a value"))
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in FUNCTIONS:
                found.append((relative, node.lineno, node.value, "a string"))
            elif isinstance(node, ast.ImportFrom) and any(alias.name == "*" for alias in node.names) and (node.module or "").split(".")[-1] in MODULES:
                found.append((relative, node.lineno, node.module, "a star import"))
    return sorted(found, key=lambda row: (row[0], row[1]))


def offenders(directory):
    rows = [f"{path}:{line} {name}" + (" is imported under another name" if named is None else " does not name the level") for path, line, name, named in calls(directory) if named is not True]
    seen = Counter()
    for path, line, name, how in mentions(directory):
        seen[(path, name, how)] += 1
        allowed = 0 if how == "a star import" else MENTIONS.get((path, name, how), (0, ""))[0]
        if seen[(path, name, how)] > allowed:
            rows.append(f"{path}:{line} {name} is mentioned as {how}" + (f" (the list holds {allowed} of them)" if allowed else ""))
    return rows


def test_every_call_of_the_weapon_index_functions_in_the_package_names_its_level():
    assert offenders(PACKAGE) == []


def test_the_scan_sees_the_callers_of_today():
    """The scan is not empty: the four callers of ``damage_index_exact`` (three in the model of the solver, one in the pruning) and the two of ``weapon_index`` (the evaluator, the brute-force enumeration) are in it."""
    found = {(path, name) for path, _, name, _ in calls(PACKAGE)}
    assert {("solver/model.py", "damage_index_exact"), ("solver/prune.py", "damage_index_exact"), ("export/brute.py", "weapon_index"), ("model/formulas.py", "weapon_index"), ("model/weapons.py", "damage_index_exact")} <= found
    assert sum(1 for _, _, name, _ in calls(PACKAGE) if name == "damage_index_exact") >= 4 and sum(1 for _, _, name, _ in calls(PACKAGE) if name == "weapon_index") >= 2


def test_every_mention_that_stays_is_on_the_list_with_its_number_and_its_reason_and_the_list_names_nothing_that_is_gone():
    found = Counter((path, name, how) for path, _, name, how in mentions(PACKAGE) if how != "a star import")
    assert dict(found) == {place: number for place, (number, _) in MENTIONS.items()}, f"on the list: {MENTIONS}; found: {dict(found)}"
    assert all(number > 0 and reason.strip() for number, reason in MENTIONS.values())
    assert not [row for row in mentions(PACKAGE) if row[3] == "a star import"]


def test_the_level_of_each_function_is_where_the_scan_says():
    assert POSITIONS == {"damage_index": None, "damage_index_exact": None, "weapon_index": 6}


CASES = [
    ("wp.damage_index_exact(item, hand, setup, 0, level=p.level)", True),
    ("damage_index(item, hand, setup, 0, rules, level=level)", True),
    ("fm.weapon_index(weapon, hand, setup, 0, 0.8, 1, p.level)", True),
    ("fm.weapon_index(weapon, hand, setup, 0, 0.8, 1, level=p.level)", True),
    ("wp.damage_index_exact(item, hand, setup, 0)", False),
    ("wp.damage_index(item, hand, setup, 0, dw_factor=0.8)", False),
    ("wp.damage_index_exact(item, hand, setup, 0, level=None)", False),
    ("fm.weapon_index(weapon, hand, setup, 0, 0.8, 1)", False),
    ("fm.weapon_index(weapon, hand, setup, 0, 0.8)", False),
    ("fm.weapon_index(*arguments)", False),
    ("wp.damage_index_exact(item, hand, setup, 0, **options)", False),
    ("wp.damage_index_exact(item, hand, setup, 0, dw_factor=1, level=level, **more)", True),
    ("other.index(item, hand, setup, 0)", None),
]


@pytest.mark.parametrize(("source", "named"), CASES)
def test_the_scan_judges_a_call_by_whether_it_names_the_level(tmp_path, source, named):
    folder = tmp_path / "trioforge"
    folder.mkdir()
    (folder / "caller.py").write_text("\n".join(["def f():", f"    return {source}"]) + "\n", encoding="utf-8")
    found = calls(folder)
    if named is None:
        assert found == []
    else:
        assert [(path, line, row) for path, line, _, row in found] == [("caller.py", 2, named)]
        assert (offenders(folder) == []) is named


MENTION_CASES = [
    ("index = wp.damage_index_exact", "a value"),
    ("index = damage_index", "a value"),
    ("index = functools.partial(fm.weapon_index, level=55)", "a value"),
    ("index = getattr(module, 'weapon_index')", "a string"),
    ("index = [weapons.damage_index, weapons.damage_index_exact]", "a value"),
    ("handler = {'weapon_index': 1}", "a string"),
]


@pytest.mark.parametrize(("source", "how"), MENTION_CASES)
def test_a_function_taken_as_a_value_or_named_by_a_string_is_a_failure(tmp_path, source, how):
    folder = tmp_path / "trioforge"
    folder.mkdir()
    (folder / "taker.py").write_text("\n".join(["def f():", f"    {source}"]) + "\n", encoding="utf-8")
    found = mentions(folder)
    assert found and {row[3] for row in found} == {how}
    assert offenders(folder) and all("is mentioned as" in row for row in offenders(folder))


@pytest.mark.parametrize("source", ["from trioforge.model.weapons import *", "from trioforge.model.formulas import *", "from .weapons import *", "from weapons import *"])
def test_a_star_import_of_a_module_that_holds_one_of_them_is_a_failure_even_where_the_mention_is_on_the_list(tmp_path, source):
    folder = tmp_path / "trioforge" / "model"
    folder.mkdir(parents=True)
    (folder / "weapons.py").write_text(f"{source}\n__all__ = ['damage_index']\n", encoding="utf-8")  # (a file on the list by name: the star import is not excused by it)
    assert [row[3] for row in mentions(folder.parent)] == ["a star import", "a string"]
    assert any("a star import" in row for row in offenders(folder.parent))


def test_a_call_in_the_ordinary_ways_is_not_a_mention(tmp_path):
    folder = tmp_path / "trioforge"
    folder.mkdir()
    (folder / "caller.py").write_text("from trioforge.model.weapons import damage_index_exact\nfrom trioforge.model import weapons as wp\n\n\ndef f(item):\n    return wp.damage_index_exact(item, 'primary', 'dw', 0, level=55) + damage_index_exact(item, 'primary', 'dw', 0, level=55)\n", encoding="utf-8")
    assert mentions(folder) == [] and offenders(folder) == []


def test_a_failure_names_the_file_and_the_line(tmp_path):
    folder = tmp_path / "trioforge"
    (folder / "solver").mkdir(parents=True)
    (folder / "solver" / "bad.py").write_text("\n".join(["x = 1", "y = wp.damage_index_exact(item, 'primary', 'dw', 0)", ""]), encoding="utf-8")
    assert offenders(folder) == ["solver/bad.py:2 damage_index_exact does not name the level"]


def test_an_import_of_one_of_the_functions_under_another_name_is_a_failure(tmp_path):
    folder = tmp_path / "trioforge"
    folder.mkdir()
    (folder / "alias.py").write_text("from trioforge.model.weapons import damage_index_exact as dix\n", encoding="utf-8")
    assert offenders(folder) == ["alias.py:1 damage_index_exact is imported under another name"]
    (folder / "alias.py").write_text("from trioforge.model.weapons import damage_index_exact\n", encoding="utf-8")
    assert offenders(folder) == []


def listed(folder):
    """A tree whose file is one that the list excuses (``model/weapons.py``, with the string of its export list)."""
    (folder / "trioforge" / "model").mkdir(parents=True)
    return folder / "trioforge", folder / "trioforge" / "model" / "weapons.py"


def test_the_mention_the_list_holds_is_excused_and_nothing_else_of_that_name_in_that_file(tmp_path):
    root, file = listed(tmp_path)
    file.write_text("__all__ = ['damage_index']\n", encoding="utf-8")
    assert [row[3] for row in mentions(root)] == ["a string"] and offenders(root) == []
    file.write_text("__all__ = ['damage_index']\nOTHER = ['damage_index']\n", encoding="utf-8")  # (a second string of the same name in the same file)
    assert offenders(root) == ["model/weapons.py:2 damage_index is mentioned as a string (the list holds 1 of them)"]
    file.write_text("__all__ = ['damage_index']\n\n\ndef f():\n    return damage_index\n", encoding="utf-8")  # (a value of the same name: another kind)
    assert offenders(root) == ["model/weapons.py:5 damage_index is mentioned as a value"]
    file.write_text("__all__ = ['damage_index']\nINDEX = {'damage_index': 1}\nSTILL = 'damage_index'\n", encoding="utf-8")  # (two more strings: both are over the list)
    assert [row.split(" ")[0] for row in offenders(root)] == ["model/weapons.py:2", "model/weapons.py:3"]


def test_a_mention_of_a_listed_name_in_a_file_that_does_not_list_it_is_not_excused_by_the_other_file(tmp_path):
    root, file = listed(tmp_path)
    file.write_text("__all__ = ['damage_index']\n", encoding="utf-8")
    (root / "model" / "other.py").write_text("__all__ = ['damage_index']\n", encoding="utf-8")
    assert offenders(root) == ["model/other.py:1 damage_index is mentioned as a string"]
