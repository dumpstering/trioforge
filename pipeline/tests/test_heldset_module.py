"""The set of held items has one implementation, in a module the kit service can hold: ``trioforge.data.heldset.held_items``.

The release check's ``release.held_items`` is that function with its refusals said as a ``ReleaseRefused``, so the release and the service cannot name different items. The module imports nothing of the release
or of the site's build: the service's image holds only the modules it imports (a template engine and the privacy scanner are no part of it).
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from trioforge.data import heldset
from trioforge.precompute import release
from trioforge.precompute.assemble import ReleaseRefused

MODULE = Path(heldset.__file__)
SOURCE = [{"kind": "public-text", "ref": "a note of the developers"}]


def rules_with(folder: Path, items: list[dict]) -> Path:
    rules = folder / "rules"
    rules.mkdir(parents=True)
    (rules / "held.json").write_text(json.dumps({"version": "2026-12-04", "zones": [], "eras": [], "items": items}), encoding="utf-8")
    return rules


def entry(key: str) -> dict:
    return {"key": key, "name": "Held Ring", "note": "kept out by its key", "seal": "model", "source": SOURCE, "date": "2026-12-04"}


CATALOG = {"items": [{"key": "w1", "name": "One", "slots": ["FINGER"]}, {"key": "w2", "name": "Two", "slots": ["FINGER"]}]}


def test_the_release_check_and_the_module_name_the_same_items(tmp_path):
    rules = rules_with(tmp_path, [entry("w2")])
    assert heldset.held_items(rules, tmp_path / "derived", CATALOG) == {"w2": "on the held list of items"}
    assert release.held_items(rules, tmp_path / "derived", CATALOG) == heldset.held_items(rules, tmp_path / "derived", CATALOG)


def test_an_empty_list_holds_nothing_and_needs_no_other_file(tmp_path):
    assert heldset.held_items(rules_with(tmp_path, []), tmp_path / "derived", CATALOG) == {}


@pytest.mark.parametrize("problem", ["missing", "absent item"])
def test_a_refusal_is_a_held_refused_in_the_module_and_a_release_refused_with_the_same_words_in_the_release(tmp_path, problem):
    rules = tmp_path / "rules"
    if problem == "absent item":
        rules = rules_with(tmp_path, [entry("w9")])
    else:
        rules.mkdir()
    with pytest.raises(heldset.HeldRefused) as module_said:
        heldset.held_items(rules, tmp_path / "derived", CATALOG)
    with pytest.raises(ReleaseRefused) as release_said:
        release.held_items(rules, tmp_path / "derived", CATALOG)
    assert str(module_said.value) == str(release_said.value) != ""
    assert "\n" not in str(module_said.value)


def test_the_module_imports_nothing_of_the_release_the_site_or_the_privacy_scanner():
    tree = ast.parse(MODULE.read_text(encoding="utf-8"))
    named = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            named.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            named.update(f"{node.module}.{alias.name}" for alias in node.names)
    ours = {name for name in named if name.startswith("trioforge")}
    assert ours == {"trioforge.data.catalog", "trioforge.data.evidence", "trioforge.data.jsonio.JsonFileError", "trioforge.data.jsonio.load_strict"}, ours
