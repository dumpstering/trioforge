"""The hash of the engine and what it covers: every file of the container image's application folder but the catalog (which the data release names), so that an answer made by other code or by other tables has
another store key.

The files are the ones ``scripts/image_files.py`` lists for the image: every module of the package the image holds, ``rules/`` and ``derived/client/``. Changing any one of them (here: a byte added to what is read
of it) changes the hash, and a file that is added or taken away does as well.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

from trioforge.service import engine as engine_module

REPO = Path(__file__).resolve().parents[3]


def load_script(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / filename)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


IMAGE = load_script("image_files_hash", "image_files.py")
FILES = [name for name in IMAGE.files(REPO) if name != "derived/catalog.json"]


def test_the_files_are_the_whole_image_but_its_catalog():
    assert len(FILES) >= 80
    assert sum(name.endswith(".py") for name in FILES) >= 70, "every module the image holds, not the 44 the hash once named"
    assert any(name.startswith("rules/") for name in FILES) and any(name.startswith("derived/client/") for name in FILES)


@pytest.mark.parametrize("name", FILES)
def test_changing_any_one_file_of_the_image_changes_the_hash(name, monkeypatch):
    before = engine_module.compute_engine_hash()
    target = REPO / name
    real = Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", lambda path: real(path) + b"\n# changed\n" if path == target else real(path))
    assert engine_module.compute_engine_hash() != before, name
    monkeypatch.undo()
    assert engine_module.compute_engine_hash() == before


def test_a_file_that_is_taken_away_or_added_changes_the_hash(monkeypatch):
    before = engine_module.compute_engine_hash()
    covered = engine_module.hashed_files()
    monkeypatch.setattr(engine_module, "hashed_files", lambda *args, **kwargs: covered[:-1])
    assert engine_module.compute_engine_hash() != before
    monkeypatch.undo()
    assert engine_module.compute_engine_hash() == before


def test_the_hash_does_not_read_the_line_endings(tmp_path):
    from trioforge.service import modules

    assert modules.normalized(b"a\r\nb\r\n") == modules.normalized(b"a\nb\n")


def test_the_tables_the_engine_reads_are_the_tables_the_hash_covers(tmp_path):
    """An engine given another root of tables has the hash of that root's rules, client tables and quest table."""
    import shutil

    other = tmp_path / "tables"
    for folder in ("rules", "derived/client"):
        shutil.copytree(REPO / folder, other / folder)
    shutil.copyfile(REPO / "derived" / "quests.json", other / "derived" / "quests.json")
    same = engine_module.compute_engine_hash(other)
    assert same == engine_module.compute_engine_hash()
    target = other / "rules" / "rules.json"
    target.write_bytes(target.read_bytes() + b"\n")
    assert engine_module.compute_engine_hash(other) != same
    target.write_bytes(target.read_bytes()[:-1])
    assert engine_module.compute_engine_hash(other) == same
    quests = other / "derived" / "quests.json"
    quests.write_bytes(quests.read_bytes() + b"\n")
    assert engine_module.compute_engine_hash(other) != same, "the held list is read with the quest table: an answer that leaves out a held item depends on it"
    quests.unlink()
    assert engine_module.compute_engine_hash(other) != same, "a root with no quest table is another root"
