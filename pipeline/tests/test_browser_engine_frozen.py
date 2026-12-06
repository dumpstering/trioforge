"""The browser engine (the JavaScript twin of the kit math) is frozen at level 50 and at the frozen rules, and the build says so.

``python -m trioforge.site.build`` in browser mode (the default) is refused, before anything is written, unless the results are level 50 and the rules file the build is given is byte for byte the
frozen rules (``fixtures/frozen-level-50/rules/rules.json``): the twin is held to Python only at that level and with those rules, and it is never taught another. The message says to build with
``--engine remote``. The default mode and every other option are as they were; a remote build is for any level.
"""

from __future__ import annotations

import dataclasses
import shutil
import subprocess
import sys
from pathlib import Path

import frozen
import pytest

from trioforge.site import build, data

REPO = frozen.REPO
RESULTS = REPO / "fixtures" / "site" / "results"
MANIFEST = REPO / "fixtures" / "site" / "sources-manifest.json"


def need_node() -> None:
    if shutil.which("node") is None or not (REPO / "node_modules" / "esbuild" / "bin" / "esbuild").exists():
        import os

        message = "Node and esbuild are needed (run `npm ci --ignore-scripts`)"
        if os.environ.get("TRIOFORGE_REQUIRE_NODE") == "1":
            pytest.fail(message)
        pytest.skip(message)


def make(tmp_path: Path, **overrides):
    """A preview build of the fixture results (built without the item catalog: the fixture was not made from the real one), as the browser tests build it."""
    options = dict(results=RESULTS, out=tmp_path / "dist", noindex=True, sources_manifest=MANIFEST, rules=frozen.RULES_FILE, racials=frozen.RACIALS)
    options.update(overrides)
    return build.build(**options)


def nothing_was_written(tmp_path: Path) -> None:
    """Neither the output folder, nor its marker, nor a folder the build works in."""
    assert not [path.name for path in tmp_path.iterdir() if path.name.startswith("dist")], sorted(path.name for path in tmp_path.iterdir())


def results_of_level_55(monkeypatch) -> None:
    """The reader gives the results as if the shards said level 55 (the guard reads the level of the results' meta, which is what the build goes by)."""
    real = data.load_trio

    def level_55(folder, **kwargs):
        trio = real(folder, **kwargs)
        return dataclasses.replace(trio, meta=dataclasses.replace(trio.meta, level=55))

    monkeypatch.setattr(data, "load_trio", level_55)


def test_the_guard_names_the_frozen_level_and_the_frozen_rules():
    assert build.TWIN_LEVEL == frozen.LEVEL == 50
    assert build.FROZEN_RULES == frozen.RULES_FILE and build.FROZEN_RULES.is_file()


def test_a_browser_build_of_results_of_level_55_is_refused_and_nothing_is_written(tmp_path, monkeypatch):
    results_of_level_55(monkeypatch)
    with pytest.raises(build.BuildError, match=r"browser engine is frozen.*--engine remote"):
        make(tmp_path)
    nothing_was_written(tmp_path)


def test_a_browser_build_with_a_rules_file_that_differs_by_one_byte_from_the_frozen_rules_is_refused_and_nothing_is_written(tmp_path):
    other = tmp_path / "rules-other.json"
    other.write_bytes(frozen.RULES_FILE.read_bytes() + b"\n")  # (the same rules, the same version: the results are held to it all the same)
    assert other.read_bytes() != frozen.RULES_FILE.read_bytes() and len(other.read_bytes()) == len(frozen.RULES_FILE.read_bytes()) + 1
    with pytest.raises(build.BuildError, match=r"browser engine is frozen.*--engine remote"):
        make(tmp_path, rules=other)
    nothing_was_written(tmp_path)


def test_the_default_engine_is_the_browser_and_the_refusal_is_for_that_mode_alone(tmp_path):
    """A build with no ``--engine`` is the browser's, so the checkout's live rules (any level) are refused there; a remote build asks nothing of the level or of the rules file's bytes."""
    assert build.DEFAULT_ENGINE == "browser"
    other = tmp_path / "rules-other.json"
    other.write_bytes(frozen.RULES_FILE.read_bytes() + b"\n")
    with pytest.raises(build.BuildError, match="--engine remote"):
        make(tmp_path, rules=other, engine="browser")
    need_node()
    # the changed copy of the frozen rules is built as a remote build in a root of its own (the frozen root's rules/ and derived/client/ with the changed file): a rules file that lies in no root is refused
    root = tmp_path / "root"
    (root / "rules").mkdir(parents=True)
    shutil.copy(frozen.RACES_FILE, root / "rules" / "races.json")
    (root / "rules" / "rules.json").write_bytes(other.read_bytes())
    shutil.copytree(frozen.CLIENT, root / "derived" / "client")
    with pytest.raises(build.BuildError, match="lies in no folder laid out like a root"):
        make(tmp_path, rules=other, engine="remote")
    summary = make(tmp_path, rules=root / "rules" / "rules.json", engine="remote")
    assert summary.pages


def test_a_browser_build_of_the_fixture_world_is_allowed(tmp_path):
    need_node()
    summary = make(tmp_path)
    assert summary.pages and (tmp_path / "dist" / "index.html").is_file()


def test_the_command_line_refuses_it_too(tmp_path):
    """The message reaches the command line as a one-line error and a failing status, and nothing is written."""
    other = tmp_path / "rules-other.json"
    other.write_bytes(frozen.RULES_FILE.read_bytes() + b"\n")
    command = [
        sys.executable, "-m", "trioforge.site.build", "--results", str(RESULTS), "--out", str(tmp_path / "dist"), "--noindex", "--no-item-catalog", "--sources-manifest", str(MANIFEST), "--rules", str(other),
    ]
    done = subprocess.run(command, capture_output=True, text=True, cwd=REPO, env={"PYTHONPATH": str(REPO / "pipeline"), "SYSTEMROOT": "C:\\Windows"} if sys.platform == "win32" else {"PYTHONPATH": str(REPO / "pipeline")}, check=False)
    assert done.returncode != 0 and "--engine remote" in done.stderr, done.stderr[-400:]
    nothing_was_written(tmp_path)
