"""The harness of the poisoned live files (``poisoned.py``): in a process it starts, the live rules, the live races and every file of the live client tables cannot be opened, the frozen root's can, and the checkout is
not touched by it."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys

import frozen
import poisoned
import pytest

REPO = frozen.REPO
LIVE_CLIENT = sorted(path for path in (REPO / "derived" / "client").rglob("*") if path.is_file())


def digest(paths):
    return {path.relative_to(REPO).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}


def probe(tmp_path, source, *, cwd=REPO):
    """Run ``source`` as a program in a poisoned process and give what it printed (a JSON document)."""
    done = poisoned.run(["-c", source], tmp_path, cwd=cwd)
    assert done.returncode == 0, poisoned.tail(done)
    return json.loads(done.stdout.strip().splitlines()[-1])


OPEN_ALL = """
import json, os, pathlib, sys
def tried(action):
    try:
        action()
        return "opened"
    except PermissionError as error:
        return "poisoned" if "poisoned" in str(error) else "other: " + str(error)
    except OSError as error:
        return "other: " + str(error)
paths = json.loads(sys.argv[1])
found = {}
for path in paths:
    found[path] = [
        tried(lambda: open(path, "rb").close()),
        tried(lambda: pathlib.Path(path).read_bytes()),
        tried(lambda: pathlib.Path(path).read_text(encoding="utf-8")),
        tried(lambda: os.close(os.open(path, os.O_RDONLY))),
    ]
print(json.dumps(found))
"""


def opened(tmp_path, paths, *, cwd=REPO):
    done = poisoned.run(["-c", OPEN_ALL, json.dumps([str(path) for path in paths])], tmp_path, cwd=cwd)
    assert done.returncode == 0, poisoned.tail(done)
    return json.loads(done.stdout.strip().splitlines()[-1])


def test_the_live_rules_the_live_races_and_every_live_client_file_cannot_be_opened(tmp_path):
    assert LIVE_CLIENT, "the checkout has client tables"
    found = opened(tmp_path, [*poisoned.LIVE_FILES, *LIVE_CLIENT])
    assert len(found) == len(poisoned.LIVE_FILES) + len(LIVE_CLIENT)
    assert {path: ways for path, ways in found.items() if set(ways) != {"poisoned"}} == {}


def test_every_live_file_of_derived_outside_the_client_tables_cannot_be_opened_either(tmp_path):
    """The catalog and the other files of ``derived/`` (not the client tables, which are a folder of their own) are live files as well: the fixture world has its own catalog, and a read of the live one is the same fault."""
    others = sorted(path for path in (REPO / "derived").iterdir() if path.is_file() and path.name != ".gitkeep")
    assert {path.name for path in others} >= {"catalog.json", "racials.json", "quests.json", "sources-manifest.json", "catalog-summary.json", "catalog-warnings.json"}
    assert set(others) <= set(poisoned.LIVE_FILES), sorted(path.name for path in set(others) - set(poisoned.LIVE_FILES))
    found = opened(tmp_path, others)
    assert {path: ways for path, ways in found.items() if set(ways) != {"poisoned"}} == {}


def test_the_files_are_poisoned_in_any_spelling(tmp_path):
    parent = REPO / "rules" / ".." / "rules" / "races.json"
    spellings = [parent, *([REPO / "RULES" / "Rules.JSON"] if sys.platform == "win32" else [])]  # (a Windows path has no case)
    found = opened(tmp_path, spellings)
    assert {path: ways for path, ways in found.items() if set(ways) != {"poisoned"}} == {}
    relative = poisoned.run(["-c", "print(len(open('rules/rules.json', 'rb').read()))"], tmp_path, cwd=REPO)
    assert relative.returncode != 0 and "poisoned" in relative.stderr
    inside = poisoned.run(["-c", "print(len(open('races.json', 'rb').read()))"], tmp_path, cwd=REPO / "rules")
    assert inside.returncode != 0 and "poisoned" in inside.stderr


#: the extended-length spelling of a Windows path (the prefix, then the path as usual): the file opens by it, and a resolved path keeps the prefix
EXTENDED = "\\\\?\\"
WINDOWS_ONLY = pytest.mark.skipif(sys.platform != "win32", reason="the extended-length spelling is Windows'")


@WINDOWS_ONLY
def test_the_files_are_poisoned_in_the_extended_length_spelling_and_the_rest_of_the_checkout_is_not(tmp_path):
    live = [poisoned.LIVE_FILES[0], REPO / "derived" / "catalog.json", LIVE_CLIENT[0]]  # (the rules, the live catalog and a client table)
    assert all(path in poisoned.LIVE_FILES or path in LIVE_CLIENT for path in live)
    found = opened(tmp_path, [EXTENDED + str(path) for path in live])
    assert {path: ways for path, ways in found.items() if set(ways) != {"poisoned"}} == {}
    others = [REPO / "rules" / "rules.schema.json", REPO / "pyproject.toml", frozen.CATALOG]
    found = opened(tmp_path, [EXTENDED + str(path) for path in others])
    assert {path: ways for path, ways in found.items() if set(ways) != {"opened"}} == {}


@WINDOWS_ONLY
def test_the_extended_length_prefix_is_taken_off_a_drive_path_and_a_network_path_alike():
    assert poisoned.plain_path(EXTENDED + "C:\\a\\b.json") == "C:\\a\\b.json"
    assert poisoned.plain_path(EXTENDED + "UNC\\server\\share\\a\\b.json") == "\\\\server\\share\\a\\b.json"
    assert poisoned.plain_path(EXTENDED + "unc\\server\\share\\a") == "\\\\server\\share\\a"
    for as_is in ("C:\\a\\b.json", "\\\\server\\share\\a", "rules\\rules.json", "", "\\\\?x"):
        assert poisoned.plain_path(as_is) == as_is


def test_the_frozen_root_and_the_rest_of_the_checkout_are_not_poisoned(tmp_path):
    frozen_files = sorted(path for path in frozen.ROOT.rglob("*") if path.is_file())  # (the frozen catalog among them)
    others = [REPO / "rules" / "rules.schema.json", REPO / "pyproject.toml", REPO / "pipeline" / "trioforge" / "rules.py"]
    found = opened(tmp_path, [*frozen_files, *others])
    assert {path: ways for path, ways in found.items() if set(ways) != {"opened"}} == {}


def test_looking_at_a_live_file_is_not_opening_it(tmp_path):
    seen = probe(
        tmp_path,
        "import json, os, pathlib\nroot = pathlib.Path('rules')\n"
        "print(json.dumps([root.joinpath('rules.json').is_file(), sorted(os.listdir('derived/client'))[:1] != [], pathlib.Path('derived/client').is_dir(), root.joinpath('rules.json').stat().st_size > 0]))",
    )
    assert seen == [True, True, True, True]


def test_the_frozen_tables_load_and_the_live_ones_do_not(tmp_path):
    seen = probe(
        tmp_path,
        "import json\nfrom trioforge.model import tables\n"
        "frozen = tables.load('fixtures/frozen-level-50')\n"
        "try:\n    tables.load()\n    live = 'loaded'\nexcept Exception as error:\n    live = type(error).__name__\n"
        "print(json.dumps([frozen.rules.get('level.current'), live]))",
    )
    assert seen[0] == frozen.LEVEL and seen[1] != "loaded"


def test_a_process_not_started_with_the_hook_reads_them(tmp_path):
    """The control: the refusal is the harness's, not an effect of where the test runs."""
    done = subprocess.run([sys.executable, "-c", "print(len(open('rules/rules.json', 'rb').read()) > 0)"], cwd=REPO, capture_output=True, text=True, check=False)
    assert done.returncode == 0 and done.stdout.strip() == "True"


def test_the_harness_changes_nothing_in_the_checkout_and_writes_nothing_into_it(tmp_path):
    before = digest([*poisoned.LIVE_FILES, *LIVE_CLIENT])
    names_before = sorted(path.name for path in REPO.iterdir())
    opened(tmp_path, poisoned.LIVE_FILES)
    assert digest([*poisoned.LIVE_FILES, *LIVE_CLIENT]) == before
    assert sorted(path.name for path in REPO.iterdir()) == names_before  # (no copy of the tree, no file beside it)
    assert (tmp_path / "poison" / "sitecustomize.py").is_file()
    with pytest.raises(ValueError, match="never into the checkout"):
        poisoned.make(REPO / "build" / "poison-test")
    assert not (REPO / "build" / "poison-test").exists()


def test_a_process_started_from_a_poisoned_one_is_poisoned_too(tmp_path):
    """A script that starts Python (``scripts/preview.mjs``) passes ``PYTHONPATH`` on: the hook is on for the processes it makes."""
    done = poisoned.run(
        ["-c", "import subprocess, sys\nprint(subprocess.run([sys.executable, '-c', \"open('rules/rules.json', 'rb')\"], capture_output=True, text=True).returncode)"], tmp_path,
    )
    assert done.returncode == 0 and done.stdout.strip() == "1", poisoned.tail(done)
