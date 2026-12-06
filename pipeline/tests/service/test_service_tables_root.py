"""The service's setting for the root of its tables: ``$TRIOFORGE_SERVICE_TABLES_ROOT``.

The service reads the rules and the client tables (``rules/``, ``derived/client/``) of this checkout unless it is told another root, which is laid out like the checkout. The tests and the previews of the
fixture world give it the frozen level-50 root (``fixtures/frozen-level-50``), so that the live files can move to another level without touching what the fixtures are held to. The setting is checked like the
service's others: a value that is not a root is an error at start (nothing is answered from a half-read root), an empty value is no setting, and the default is the checkout.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import frozen
import levels
import pytest

from trioforge.service.app import ServiceSettings
from trioforge.service.engine import TABLES_ROOT_ENV, Engine, Settings, check_tables_root

VARIABLE = "TRIOFORGE_SERVICE_TABLES_ROOT"


def test_the_setting_is_named_by_the_constant_and_has_no_default(monkeypatch):
    assert TABLES_ROOT_ENV == VARIABLE
    monkeypatch.delenv(VARIABLE, raising=False)
    assert ServiceSettings.from_env().engine.tables_root is None  # (the checkout: as it was)
    assert Settings().tables_root is None


def test_an_empty_value_is_no_setting(monkeypatch):
    monkeypatch.setenv(VARIABLE, "")
    assert ServiceSettings.from_env().engine.tables_root is None


def test_the_environment_gives_the_root_as_an_absolute_path(monkeypatch):
    monkeypatch.setenv(VARIABLE, str(frozen.ROOT))
    assert ServiceSettings.from_env().engine.tables_root == str(frozen.ROOT.resolve())


def test_a_relative_value_is_taken_from_the_working_folder_and_made_absolute(monkeypatch):
    monkeypatch.chdir(frozen.REPO)
    monkeypatch.setenv(VARIABLE, "fixtures/frozen-level-50")
    assert Path(ServiceSettings.from_env().engine.tables_root) == frozen.ROOT.resolve()


@pytest.mark.parametrize(
    "make",
    [
        lambda tmp: tmp / "no-such-folder",
        lambda tmp: tmp,  # (a folder with nothing in it)
        lambda tmp: frozen.RULES_FILE,  # (a file)
        lambda tmp: frozen.ROOT / "rules",  # (a folder that is not a root)
    ],
    ids=["missing", "empty folder", "a file", "not a root"],
)
def test_a_value_that_is_not_a_root_is_refused_at_start(tmp_path, monkeypatch, make):
    monkeypatch.setenv(VARIABLE, str(make(tmp_path)))
    with pytest.raises(ValueError, match="tables root"):
        ServiceSettings.from_env()


def test_a_root_that_misses_a_file_is_refused_and_the_message_names_the_file(tmp_path):
    root = tmp_path / "root"
    shutil.copytree(frozen.ROOT, root)
    (root / "derived" / "client" / "basedata.json").unlink()
    with pytest.raises(ValueError, match=r"derived/client/basedata\.json"):
        check_tables_root(root)
    other = tmp_path / "other"
    shutil.copytree(frozen.ROOT, other)
    (other / "rules" / "rules.json").unlink()
    with pytest.raises(ValueError, match=r"rules/rules\.json"):
        check_tables_root(other)


def test_a_value_with_a_null_character_or_not_a_text_is_refused():
    for bad in ("a\0b", 7, b"x"):
        with pytest.raises(ValueError, match="tables root"):
            check_tables_root(bad)


def test_the_engine_given_the_frozen_root_answers_for_its_level_and_rules(catalog_path):
    engine = Engine(Settings(catalog_path=str(catalog_path), tables_root=str(frozen.ROOT), max_trios=1))
    assert engine.meta()["levels"] == [frozen.LEVEL]
    assert engine.versions()["rules_version"] == frozen.RULES_VERSION


def test_the_settings_of_an_engine_refuse_a_root_that_is_not_one():
    with pytest.raises(ValueError, match="tables root"):
        Settings(tables_root="no-such-folder-here")


# ---- the start check names every file the service reads --------------------------------------------------------------------------------

#: every file the service reads from its root to answer a request, by the name under the root: the rules, the races and the four client tables that ``tables.load`` reads, and the manifest, the spell text of
#: the effects layer and the client's spell file of the root's level (``spells-l<level>.json``) that ``grid.load_inputs`` reads
READ_ON_A_REQUEST = [
    "rules/rules.json", "rules/races.json", "derived/client/basedata.json", "derived/client/acmitigation.json", "derived/client/skillcaps.json", "derived/client/zones.json",
    "derived/client/manifest.json", "derived/client/effect-spells.json", f"derived/client/spells-l{frozen.LEVEL}.json",
]  # fmt: skip


def root_without(tmp_path: Path, name: str) -> Path:
    root = tmp_path / "root"
    shutil.copytree(frozen.ROOT, root)
    (root / name).unlink()
    return root


@pytest.mark.parametrize("name", READ_ON_A_REQUEST)
def test_a_root_missing_any_file_the_service_reads_is_refused_at_start_with_one_line(tmp_path, monkeypatch, name):
    root = root_without(tmp_path, name)
    with pytest.raises(ValueError) as refused:
        check_tables_root(root)
    assert name in str(refused.value) and "\n" not in str(refused.value) and str(root) not in str(refused.value)  # (one line, the file named, the value not repeated)
    with pytest.raises(ValueError, match="tables root"):
        Settings(tables_root=str(root))
    monkeypatch.setenv(VARIABLE, str(root))
    with pytest.raises(ValueError, match="tables root"):
        ServiceSettings.from_env()


def test_the_spell_file_asked_for_is_the_one_of_the_level_the_rules_of_the_root_say(tmp_path):
    root = tmp_path / "root"
    shutil.copytree(frozen.ROOT, root)
    rules = root / "rules" / "rules.json"
    document = levels.make_strict(json.loads(rules.read_text(encoding="utf-8")))  # (a document above level 50 is read strictly: its per-level rules hold the value of its own level)
    by_id = {rule["id"]: rule for rule in document["rules"]}
    by_id["level.current"]["value"] = 55
    by_id["monk.weight_curve"]["value"] = by_id["monk.weight_curve"].pop("levels")["55"]
    rules.write_text(json.dumps(document, indent=1), encoding="utf-8", newline="\n")
    assert check_tables_root(root) == str(root)  # (the level 55 file is there)
    (root / "derived" / "client" / "spells-l55.json").unlink()
    with pytest.raises(ValueError, match=r"derived/client/spells-l55\.json"):
        check_tables_root(root)
    (root / "derived" / "client" / "spells-l50.json").unlink()  # (the file of the other level is not what is asked)
    with pytest.raises(ValueError, match=r"spells-l55\.json"):
        check_tables_root(root)


def test_rules_that_cannot_be_read_are_one_line_too(tmp_path):
    root = tmp_path / "root"
    shutil.copytree(frozen.ROOT, root)
    (root / "rules" / "rules.json").write_text("not json", encoding="utf-8")
    with pytest.raises(ValueError) as refused:
        check_tables_root(root)
    assert "rules/rules.json" in str(refused.value) and "\n" not in str(refused.value)


RECORD = """
import json, os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[4])
root = os.path.normcase(os.path.realpath(sys.argv[1])) + os.sep
seen = set()
recording = False
def hook(event, arguments):
    if recording and event == "open" and not isinstance(arguments[0], int):
        found = os.path.normcase(os.path.realpath(os.fsdecode(os.fspath(arguments[0]))))
        if found.startswith(root):
            seen.add(found[len(root):].replace(os.sep, "/"))
sys.addaudithook(hook)
from trioforge.service.engine import Engine, Settings
engine = Engine(Settings(catalog_path=sys.argv[2], tables_root=sys.argv[1], max_trios=2))
recording = True  # (the start has hashed every file of the two folders: what is read to answer is what counts)
for text in json.loads(sys.argv[3]):
    document = json.loads(text)
    engine.best_kit(document)
print(json.dumps(sorted(seen)))
"""


def test_the_files_the_start_check_asks_for_are_the_files_the_service_reads_to_answer(tmp_path):
    """The list is held to the code, not to a note: a best-kit request is answered by an engine started on the frozen root, and the files of the root it opened to answer are exactly the files the check asks for.
    (Every kind of request goes through the same two readers, ``Engine._data`` for the tables and ``Engine._context`` for the inputs of a trio, so a best-kit request reads all there is to read.)"""
    import json
    import subprocess
    import sys

    import invented_catalog
    import remote_fixture

    requests = json.loads(remote_fixture.REQUESTS.read_text(encoding="utf-8"))
    asked = [send["body"] for case in requests["cases"] if case["world"] == "site" for send in case["sends"] if send["path"] == "/best-kit"][:1]
    assert asked, "the fixture has a best-kit request"
    catalog = invented_catalog.write(tmp_path)
    done = subprocess.run(
        [sys.executable, "-c", RECORD, str(frozen.ROOT), str(catalog), json.dumps(asked), str(frozen.REPO / "pipeline")], cwd=frozen.REPO, capture_output=True, text=True, encoding="utf-8", check=False,
    )
    assert done.returncode == 0, done.stderr[-1500:]
    assert json.loads(done.stdout.strip().splitlines()[-1]) == sorted(READ_ON_A_REQUEST)


# ---- the catalog of the root ---------------------------------------------------------------------------------------------------------------------


def root_without_catalog(tmp_path: Path) -> Path:
    return root_without(tmp_path, "derived/catalog.json")


def test_the_frozen_root_holds_the_catalog_the_service_answers_from_when_it_is_given_none(monkeypatch):
    """The catalog comes from the root when no catalog is given (``catalog_path``, ``$TRIOFORGE_CATALOG``): the frozen root has its own, so a service on it needs no other."""
    monkeypatch.delenv("TRIOFORGE_CATALOG", raising=False)
    assert Settings(tables_root=str(frozen.ROOT)).tables_root == str(frozen.ROOT)
    assert (frozen.ROOT / "derived" / "catalog.json").is_file()


def test_a_root_without_a_catalog_is_refused_at_start_when_the_catalog_comes_from_the_root(tmp_path, monkeypatch):
    """Before this, such a root started and failed on its first request (``DataError``), or, inside a git checkout, answered from the catalog of the main one."""
    monkeypatch.delenv("TRIOFORGE_CATALOG", raising=False)
    root = root_without_catalog(tmp_path)
    for refused in (lambda: Settings(tables_root=str(root)), lambda: check_tables_root(root, catalog_from_root=True)):
        with pytest.raises(ValueError) as caught:
            refused()
        assert "derived/catalog.json" in str(caught.value) and "\n" not in str(caught.value) and str(root) not in str(caught.value)
    monkeypatch.setenv(VARIABLE, str(root))
    with pytest.raises(ValueError, match=r"derived/catalog\.json"):
        ServiceSettings.from_env()  # (the service does not start)


def test_a_root_without_a_catalog_is_a_root_when_a_catalog_is_given_another_way(tmp_path, monkeypatch, catalog_path):
    root = root_without_catalog(tmp_path)
    assert check_tables_root(root) == str(root)  # (the files of the tables alone: what the check was)
    assert Settings(catalog_path=str(catalog_path), tables_root=str(root)).tables_root == str(root)
    monkeypatch.setenv("TRIOFORGE_CATALOG", str(catalog_path))
    assert Settings(tables_root=str(root)).tables_root == str(root)
    monkeypatch.setenv(VARIABLE, str(root))
    assert ServiceSettings.from_env().engine.tables_root == str(root.resolve())


def test_the_engine_of_a_root_that_holds_its_catalog_answers_from_it(monkeypatch):
    monkeypatch.delenv("TRIOFORGE_CATALOG", raising=False)
    engine = Engine(Settings(tables_root=str(frozen.ROOT), max_trios=1))
    assert engine.versions()["data_release"] == frozen.DATA_RELEASE and engine.meta()["levels"] == [frozen.LEVEL]


# ---- the catalog of an engine with a tables root: one rule, for the start check and for the engine ----------------------------------------------------------
#
# With a tables root the catalog is ``catalog_path`` when it is given and not empty, else the file ``$TRIOFORGE_CATALOG`` names when that is a file, else ``derived/catalog.json`` of the root. When that is not a
# file the service does not start. A setting that names no file (a missing one, a folder, a blank) is no catalog of its own: it falls to the next, and the root's is the last.

CATALOG_VARIABLE = "TRIOFORGE_CATALOG"

#: the ways a setting comes to name no file
NOT_A_FILE = {
    "a missing file": lambda tmp: str(tmp / "no-such-catalog.json"),
    "a folder": lambda tmp: str(tmp),
    "one blank": lambda tmp: " ",
}


@pytest.fixture(scope="module")
def bare_root(tmp_path_factory):
    """A root that holds every file the tables need and no catalog (made once: the tests only read it)."""
    return root_without_catalog(tmp_path_factory.mktemp("bare"))


def refused_in_one_line(make, value=""):
    with pytest.raises(ValueError) as caught:
        make()
    message = str(caught.value)
    assert "catalog" in message and "\n" not in message
    if value.strip():
        assert value not in message  # (the value is never repeated)


@pytest.mark.parametrize("env_names_a_file", [False, True], ids=["no setting", "the setting names a file"])
@pytest.mark.parametrize("kind", ["a missing file", "a folder"])
def test_a_catalog_path_that_names_no_file_is_refused_at_start_even_on_a_root_that_holds_a_catalog(tmp_path, monkeypatch, catalog_path, kind, env_names_a_file):
    """The catalog given is the catalog: it is not passed over for the root's, nor for the setting's."""
    value = NOT_A_FILE[kind](tmp_path)
    monkeypatch.delenv(CATALOG_VARIABLE, raising=False)
    if env_names_a_file:
        monkeypatch.setenv(CATALOG_VARIABLE, str(catalog_path))
    refused_in_one_line(lambda: Settings(catalog_path=value, tables_root=str(frozen.ROOT)), value)


def test_an_empty_catalog_path_is_none_given_so_a_root_without_a_catalog_is_refused_at_start(bare_root, monkeypatch):
    monkeypatch.delenv(CATALOG_VARIABLE, raising=False)
    refused_in_one_line(lambda: Settings(catalog_path="", tables_root=str(bare_root)), str(bare_root))


@pytest.mark.parametrize("kind", [*NOT_A_FILE, "empty"])
def test_a_setting_that_names_no_file_leaves_a_root_without_a_catalog_refused_at_start(tmp_path, monkeypatch, bare_root, kind):
    value = "" if kind == "empty" else NOT_A_FILE[kind](tmp_path)
    monkeypatch.setenv(CATALOG_VARIABLE, value)
    refused_in_one_line(lambda: Settings(tables_root=str(bare_root)), value)
    monkeypatch.setenv(VARIABLE, str(bare_root))
    refused_in_one_line(ServiceSettings.from_env, str(bare_root))  # (the service does not start)


@pytest.mark.parametrize("kind", [*NOT_A_FILE, "empty"])
@pytest.mark.parametrize("given", [None, ""], ids=["no catalog path", "an empty catalog path"])
def test_a_setting_that_names_no_file_falls_to_the_catalog_of_the_root_when_it_has_one(tmp_path, monkeypatch, kind, given):
    from trioforge.service.engine import catalog_of_root

    monkeypatch.setenv(CATALOG_VARIABLE, "" if kind == "empty" else NOT_A_FILE[kind](tmp_path))
    assert Settings(catalog_path=given, tables_root=str(frozen.ROOT)).tables_root == str(frozen.ROOT)  # (it starts)
    assert catalog_of_root(frozen.ROOT, given) == frozen.ROOT / "derived" / "catalog.json"


def test_the_catalog_given_wins_over_the_setting_and_the_setting_over_the_root(tmp_path, monkeypatch, catalog_path):
    from trioforge.service.engine import catalog_of_root

    other = tmp_path / "other-catalog.json"
    other.write_bytes(catalog_path.read_bytes())
    monkeypatch.setenv(CATALOG_VARIABLE, str(catalog_path))
    assert catalog_of_root(frozen.ROOT, str(other)) == other
    assert catalog_of_root(frozen.ROOT, None) == catalog_path and catalog_of_root(frozen.ROOT, "") == catalog_path
    monkeypatch.delenv(CATALOG_VARIABLE)
    assert catalog_of_root(frozen.ROOT, None) == frozen.ROOT / "derived" / "catalog.json"


def test_an_engine_with_a_tables_root_never_asks_the_search_that_reaches_the_main_checkout(tmp_path, monkeypatch):
    """``grid.find_catalog`` falls back to the catalog of the main checkout of the root's git: an engine with a tables root takes the rule above and never asks it, whatever the setting names."""
    from trioforge.precompute import grid

    def find_catalog(root=None):
        raise AssertionError("an engine with a tables root must not take the catalog of the search for another one")

    monkeypatch.setattr(grid, "find_catalog", find_catalog)
    monkeypatch.setenv(CATALOG_VARIABLE, str(tmp_path / "no-such-catalog.json"))
    engine = Engine(Settings(tables_root=str(frozen.ROOT), max_trios=1))
    assert engine.versions()["data_release"] == frozen.DATA_RELEASE  # (the root's own catalog)


def test_an_engine_with_no_tables_root_takes_its_catalog_from_the_search_as_before(monkeypatch):
    from trioforge.model import tables as tables_module
    from trioforge.precompute import grid
    from trioforge.service.engine import DataError

    asked = []
    monkeypatch.setattr(grid, "find_catalog", lambda root=None: asked.append(root))  # (finds none: the engine says so before it reads anything)
    with pytest.raises(DataError):
        Engine(Settings(max_trios=1)).versions()
    assert asked == [tables_module.REPO]
