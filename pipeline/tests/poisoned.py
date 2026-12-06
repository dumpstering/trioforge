r"""Poisoned live files: a Python process in which the live rules, the live races, the live client tables and the other live files of ``derived/`` (the catalog first) cannot be read.

The frozen level-50 world (``fixtures/frozen-level-50``, see its README) holds copies of ``rules/rules.json``, ``rules/races.json``, ``derived/client/``, ``derived/catalog.json`` and ``derived/racials.json``, so that
the live files can move to another level and to another data release without touching what the fixtures are held to. A test that reads a committed fixture must take every rule, race, client table, item and racial
ability from the frozen root. The tests of the fixture world prove that by running the
code in a process where the live files are poisoned: any attempt to open one of them is an error, so a read that slipped through (a default that is the checkout's, a path made from the code's own place) is a
failing test today and not a surprise on the day the live files change.

The mechanism changes nothing in the checkout. A folder of the test holds a ``sitecustomize.py`` that installs an audit hook (``sys.addaudithook``; Python runs ``sitecustomize`` at start, from the folders of
``PYTHONPATH``) which refuses every ``open`` of a poisoned path, in any spelling (relative, other case, ``..``, the extended-length form of Windows, ``\\?\C:\...`` for ``C:\...``), through ``open``, ``Path.read_text``, ``os.open`` or any other way a file is opened. A hook cannot
be taken off a process once it is on, and it lives in the process and in nothing else: there is no copy of the tree to leave behind and no file that is replaced, so an interrupted test leaves the checkout as it
was. Every process started from a poisoned one (a Node script that starts Python, as ``scripts/preview.mjs`` does) gets the hook through ``PYTHONPATH``. Looking at a file (``is_file``, a listing of the folder) is not
opening it and is allowed: the check at the start of the service lists its root.

What it covers: every Python process that is started with :func:`environment` (:func:`run`, :func:`run_module`), and the files of :data:`LIVE_FILES`: the live rules and races and the six files of ``derived/`` outside
``derived/client/`` (``catalog.json``, ``racials.json``, ``quests.json``, ``sources-manifest.json``, ``catalog-summary.json``, ``catalog-warnings.json``), and of :data:`LIVE_FOLDERS`: ``derived/client/``. Only the
catalog and the racial abilities are read by anything of the fixture world, so only those two have a copy in the frozen root; the others stay poisoned and stay out of it (a read of one of them is a new fault to
look at). What it leaves out: the Node processes of the JavaScript tests, which are not started with the hook,
and three of them read a live file on purpose, because what they check is a fact about live code or live data: ``tests-js/counter.test.mjs`` reads the live ``rules/races.json`` (the shapes of the address must take
every race code the pipeline knows) and the live ``rules/rules.json`` (the ids of the rules page and the anchors of the templates and the page code, which are made from the live rules), and
``tests-js/kitcode.test.mjs`` reads the live ``rules/races.json`` (the race codes of the kit link are held to the live table), and ``tests-js/engine-candidates.test.mjs`` reads the live ``derived/catalog.json`` (the rule of the
candidates must hold on the items a site really ships, and its Python twin in ``test_precompute.py`` reads the live catalog too). The one JavaScript reader of a fixture, ``tests-js/shard-results.mjs`` (the race order of the
committed shards), reads the frozen races. Also left out: the schema of the rules (``rules/rules.schema.json``, which every rules file is read
against, the frozen one included: the frozen README says so). Nor is a path through the administrative share of the drive (``\\localhost\C$\...``) known for a spelling of the same file: the hook catches the reads the code makes by itself, it is not a lock.

``pipeline/tests/solver_helpers.py`` and ``pipeline/tests/test_formulas.py`` read the frozen root, and the tests of level 55 on the live files (``levels.py``, ``test_level55_hand_sums.py``) read them on purpose.
"""

from __future__ import annotations

import inspect
import os
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
#: the live files that no test of the fixture world may read: the rules, the races and every committed file of ``derived/`` that is not in ``derived/client/`` (the catalog first: the fixture world has its own)
LIVE_FILES = (
    REPO / "rules" / "rules.json",
    REPO / "rules" / "races.json",
    *(REPO / "derived" / name for name in ("catalog.json", "catalog-summary.json", "catalog-warnings.json", "quests.json", "racials.json", "sources-manifest.json")),
)
#: the live folders, of which no file may be read
LIVE_FOLDERS = (REPO / "derived" / "client",)

def plain_path(text):
    r"""A Windows path in the extended-length spelling as the usual one: ``\\?\C:\...`` as ``C:\...`` and ``\\?\UNC\server\share\...`` as ``\\server\share\...``; any other text, and every text off Windows, as it is.
    A path resolved from that spelling keeps the prefix, so it would be taken for another file. (The hook is made from the text of this function: it uses nothing but the standard library's ``os``.)"""
    if os.name != "nt":
        return text
    if text[:8].upper() == "\\\\?\\UNC\\":
        return "\\\\" + text[8:]
    if text.startswith("\\\\?\\"):
        return text[4:]
    return text


_HOOK = '''\
import os
import sys

{plain}

_FILES = {files!r}
_FOLDERS = {folders!r}
_CODE = (".py", ".pyc", ".pyd", ".dll", ".so")


def _normal(path):
    return os.path.normcase(plain_path(os.path.realpath(plain_path(path))))


_FILES = {{_normal(path) for path in _FILES}}
_FOLDERS = tuple(_normal(path) + os.sep for path in _FOLDERS)


def _poisoned(event, arguments):
    if event != "open":
        return
    path = arguments[0]
    if isinstance(path, int):
        return
    try:
        text = os.fsdecode(os.fspath(path))
    except (TypeError, ValueError):
        return
    if text.lower().endswith(_CODE):  # (the cheap test first: this runs for every file the process opens, and most of them are the code it imports)
        return
    found = _normal(text)
    if found in _FILES or found.startswith(_FOLDERS):
        raise PermissionError(13, "a live file is poisoned for this test: a read of the frozen root was meant", text)


sys.addaudithook(_poisoned)
'''


def hook_text(files: Sequence[Path] = LIVE_FILES, folders: Sequence[Path] = LIVE_FOLDERS) -> str:
    """The text of the ``sitecustomize.py`` that poisons the given files and folders."""
    return _HOOK.format(plain=inspect.getsource(plain_path).rstrip(), files=[str(path) for path in files], folders=[str(path) for path in folders])


def make(folder: Path, files: Sequence[Path] = LIVE_FILES, folders: Sequence[Path] = LIVE_FOLDERS) -> Path:
    """Write the hook into ``folder`` (a folder of the test: ``tmp_path``, never one of the checkout) and return it, to go first on ``PYTHONPATH``."""
    folder = Path(folder)
    if REPO in folder.resolve().parents or folder.resolve() == REPO:
        raise ValueError("the hook is written into a folder of the test, never into the checkout")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "sitecustomize.py").write_text(hook_text(files, folders), encoding="utf-8", newline="\n")
    return folder


def environment(folder: Path, *, extra_path: Sequence[Path] = (), more: Mapping[str, str] | None = None, poison: bool = True) -> dict[str, str]:
    """The environment of a process in which the live files are poisoned: this one's, with ``PYTHONPATH`` made of the hook, the pipeline and ``extra_path``, and ``PYTHONUTF8``. ``folder`` is where the hook is
    written (a folder of the test). ``poison=False`` leaves the hook out, for the control run that a poisoned run is compared with."""
    hook = [make(Path(folder) / "poison")] if poison else []
    path = os.pathsep.join(str(item) for item in (*hook, REPO / "pipeline", *extra_path))
    return {**os.environ, "PYTHONPATH": path, "PYTHONUTF8": "1", **(more or {})}


def run(
    arguments: Sequence[str | os.PathLike[str]], folder: Path, *, cwd: Path = REPO, extra_path: Sequence[Path] = (), more: Mapping[str, str] | None = None, poison: bool = True, timeout: float = 900,
) -> subprocess.CompletedProcess[str]:
    """``python <arguments>`` with the live files poisoned (``poison=False``: the same run with nothing poisoned), run from ``cwd`` (the checkout by default); the completed process with its text output."""
    return subprocess.run(
        [sys.executable, *map(str, arguments)], cwd=cwd, env=environment(folder, extra_path=extra_path, more=more, poison=poison), capture_output=True, text=True, encoding="utf-8", timeout=timeout, check=False,
    )


def run_module(module: str, arguments: Sequence[str | os.PathLike[str]], folder: Path, **options) -> subprocess.CompletedProcess[str]:
    """``python -m <module> <arguments>`` with the live files poisoned."""
    return run(["-m", module, *arguments], folder, **options)


def tail(done: subprocess.CompletedProcess[str], size: int = 1500) -> str:
    """The end of what a run said, for the message of a failed assertion."""
    return (done.stderr or done.stdout or "")[-size:]
