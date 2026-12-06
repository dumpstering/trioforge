"""The fixture world reads no live file: with the live rules, the live races and the live client tables poisoned, what is made from the frozen root is what it was.

``fixtures/frozen-level-50`` holds copies of the rules, the races and the client tables so that the live ones can move to another level (see its README). A test of the fixture world that passes its root
can still pass by reading a live file by mistake, as long as the live file says what the frozen one does; so each of these runs the code in a process where the live files cannot be opened (``poisoned.py``)
and holds what comes out to the committed answer (a generator's file, the service's answer) or to the same run with nothing poisoned (a built site, which no file commits):

* the site build of the fixture results with the frozen rules, in browser mode and in remote mode, and the build of the preview that the browser tests use;
* the kit service on the frozen root answering a best-kit request of the fixture, over HTTP;
* every fixture generator that takes ``--root``: the engine data, the kit reference, the answers of the service, the shards of the precompute run, the parity sample and the term cases.

The effects fixtures command (``trioforge.effects.fixtures``) takes a root too, and has no default: it makes the committed plan file from the frozen spell text and judgment, and its ``--check`` passes with the live files unreadable.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Sequence
from pathlib import Path

import frozen
import invented_catalog
import poisoned
import pytest
import remote_fixture

REPO = frozen.REPO
RESULTS = REPO / "fixtures" / "site" / "results"
MANIFEST = REPO / "fixtures" / "site" / "sources-manifest.json"
FIXTURES = REPO / "fixtures"


def need_node() -> None:
    if shutil.which("node") is None or not (REPO / "node_modules" / "esbuild" / "bin" / "esbuild").exists():
        message = "Node and esbuild are needed (run `npm ci --ignore-scripts`)"
        if os.environ.get("TRIOFORGE_REQUIRE_NODE") == "1":
            pytest.fail(message)
        pytest.skip(message)


def files_of(folder: Path) -> dict[str, bytes]:
    return {path.relative_to(folder).as_posix(): path.read_bytes() for path in sorted(Path(folder).rglob("*")) if path.is_file()}


def same_tree(poisoned_folder: Path, plain_folder: Path) -> None:
    """Two folders of files with the same names and the same bytes (a text file is compared as text, whatever the line ends of the checkout)."""
    a, b = files_of(poisoned_folder), files_of(plain_folder)
    assert sorted(a) == sorted(b)
    different = [name for name in a if a[name] != b[name]]
    assert different == [], different[:5]


def read(path: Path) -> str:
    """The text of a committed file (line ends as the platform's checkout has them are not the file's content)."""
    return path.read_text(encoding="utf-8")


# ---- the site build -----------------------------------------------------------------------------------------------------------------------------


def build_arguments(out: Path, *more: str) -> list[str]:
    return ["--results", str(RESULTS), "--out", str(out), "--noindex", "--no-item-catalog", "--sources-manifest", str(MANIFEST), "--rules", str(frozen.RULES_FILE), "--racials", str(frozen.RACIALS), *more]


@pytest.mark.parametrize("mode", [[], ["--engine", "remote"]], ids=["browser mode", "remote mode"])
def test_a_site_build_of_the_fixture_results_with_the_frozen_rules_reads_no_live_file(tmp_path, mode):
    need_node()
    cold = poisoned.run_module("trioforge.site.build", build_arguments(tmp_path / "poisoned", *mode), tmp_path)
    assert cold.returncode == 0, poisoned.tail(cold)
    plain = poisoned.run_module("trioforge.site.build", build_arguments(tmp_path / "plain", *mode), tmp_path, poison=False)
    assert plain.returncode == 0, poisoned.tail(plain)
    same_tree(tmp_path / "poisoned", tmp_path / "plain")
    assert (tmp_path / "poisoned" / "index.html").is_file()


def test_a_browser_build_with_a_byte_copy_of_the_frozen_rules_from_another_folder_reads_the_frozen_tables_and_no_live_file(tmp_path):
    """The guard passes a rules file that is the frozen rules byte for byte; the tables then come from the frozen root, wherever the file was given from (a copy in a temporary folder is not the checkout's layout)."""
    need_node()
    copy = tmp_path / "elsewhere" / "frozen-rules-copy.json"
    copy.parent.mkdir()
    copy.write_bytes(frozen.RULES_FILE.read_bytes())
    arguments = build_arguments(tmp_path / "copy")
    arguments[arguments.index("--rules") + 1] = str(copy)
    cold = poisoned.run_module("trioforge.site.build", arguments, tmp_path)
    assert cold.returncode == 0, poisoned.tail(cold)
    plain = poisoned.run_module("trioforge.site.build", build_arguments(tmp_path / "frozen"), tmp_path, poison=False)
    assert plain.returncode == 0, poisoned.tail(plain)
    same_tree(tmp_path / "copy", tmp_path / "frozen")


def test_a_remote_build_with_a_byte_copy_of_the_frozen_rules_from_another_folder_is_the_build_with_the_file_of_the_root_and_reads_no_live_file(tmp_path):
    """A byte copy of the frozen rules outside any root layout is the frozen rules in a remote build too: the tables come from the frozen root, and the site is the one built from the file inside the root."""
    need_node()
    copy = tmp_path / "elsewhere" / "frozen-rules-copy.json"
    copy.parent.mkdir()
    copy.write_bytes(frozen.RULES_FILE.read_bytes())
    arguments = build_arguments(tmp_path / "copy", "--engine", "remote")
    arguments[arguments.index("--rules") + 1] = str(copy)
    cold = poisoned.run_module("trioforge.site.build", arguments, tmp_path)
    assert cold.returncode == 0, poisoned.tail(cold)
    plain = poisoned.run_module("trioforge.site.build", build_arguments(tmp_path / "in-root", "--engine", "remote"), tmp_path, poison=False)
    assert plain.returncode == 0, poisoned.tail(plain)
    same_tree(tmp_path / "copy", tmp_path / "in-root")


def test_the_preview_build_of_the_browser_tests_reads_no_live_file(tmp_path):
    """``node scripts/preview.mjs`` builds the fixture preview with the frozen rules (``TRIOFORGE_PREVIEW_BUILD_ONLY=1`` stops it before it serves anything): the Python it starts has the hook through ``PYTHONPATH``."""
    need_node()
    folders = {}
    for name, poison in (("poisoned", True), ("plain", False)):
        folders[name] = tmp_path / name
        env = poisoned.environment(tmp_path, poison=poison, more={"TRIOFORGE_PREVIEW_DIST": str(folders[name]), "TRIOFORGE_PREVIEW_BUILD_ONLY": "1"})
        for variable in ("TRIOFORGE_PREVIEW_EXALT", "TRIOFORGE_PREVIEW_CATALOG", "TRIOFORGE_PREVIEW_ANALYTICS_TOKEN", "TRIOFORGE_RESULTS", "TRIOFORGE_SOURCES_MANIFEST", "TRIOFORGE_NO_ITEM_CATALOG"):
            env.pop(variable, None)
        done = subprocess.run(["node", str(REPO / "scripts" / "preview.mjs")], cwd=REPO, env=env, capture_output=True, text=True, encoding="utf-8", timeout=900, check=False)
        assert done.returncode == 0, (name, (done.stderr or done.stdout)[-1500:])
    same_tree(folders["poisoned"], folders["plain"])
    assert (folders["poisoned"] / "index.html").is_file()


def test_the_effects_the_exalt_preview_gives_the_fixture_results_are_made_from_the_frozen_world(tmp_path):
    """``scripts/preview.mjs`` with ``TRIOFORGE_PREVIEW_EXALT=1`` copies the fixture results and runs this script on the copy."""
    copies = {}
    for name, poison in (("poisoned", True), ("plain", False)):
        copies[name] = tmp_path / name
        shutil.copytree(RESULTS, copies[name])
        done = poisoned.run([REPO / "pipeline" / "tests" / "exalt_preview.py", copies[name]], tmp_path, poison=poison)
        assert done.returncode == 0, (name, poisoned.tail(done))
    same_tree(copies["poisoned"], copies["plain"])
    assert (copies["poisoned"] / "effects.json").is_file()


# ---- the kit service ----------------------------------------------------------------------------------------------------------------------------


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def stop(process: subprocess.Popen) -> None:
    """End the service and its workers by the process id (never by the name of the program)."""
    if process.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/pid", str(process.pid), "/T", "/F"], capture_output=True, check=False)
    else:
        process.terminate()
    try:
        process.wait(timeout=30)
    except subprocess.TimeoutExpired:
        process.kill()


def call(origin: str, path: str, body: bytes | None = None) -> tuple[int, dict]:
    request = urllib.request.Request(f"{origin}{path}", data=body, headers={"Content-Type": "application/json"} if body is not None else {})
    try:
        with urllib.request.urlopen(request, timeout=120) as answer:
            return answer.status, json.loads(answer.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def test_the_service_on_the_frozen_root_answers_a_best_kit_request_of_the_fixture_with_the_live_files_poisoned(tmp_path):
    catalog = invented_catalog.write(tmp_path)
    port = free_port()
    environment = poisoned.environment(
        tmp_path,
        more={
            "TRIOFORGE_CATALOG": str(catalog), "TRIOFORGE_SERVICE_TABLES_ROOT": str(frozen.ROOT), "TRIOFORGE_SERVICE_HOST": "127.0.0.1", "PORT": str(port),
            "TRIOFORGE_SERVICE_WORKERS": "1", "TRIOFORGE_SERVICE_QUEUE": "4", "TRIOFORGE_SERVICE_TRIOS": "2", "TRIOFORGE_SERVICE_CORS": "", "TRIOFORGE_SERVICE_PROXY_KEY": "",
        },
    )
    requests = json.loads(read(remote_fixture.REQUESTS))
    committed = json.loads(read(remote_fixture.ANSWERS))
    best_kit = [case for case in requests["cases"] if case["world"] == "site" and case["sends"][0]["path"] == "/best-kit"][0]
    log = tmp_path / "service.log"
    with log.open("wb") as sink:
        process = subprocess.Popen([sys.executable, "-m", "trioforge.service"], cwd=REPO, env=environment, stdout=sink, stderr=subprocess.STDOUT)
    origin = f"http://127.0.0.1:{port}"
    try:
        until = time.monotonic() + 180
        while True:
            assert process.poll() is None, f"the service stopped at once: {log.read_text(encoding='utf-8', errors='replace')[-1500:]}"
            try:
                status, meta = call(origin, "/v1/meta")
                if status == 200:
                    break
            except (urllib.error.URLError, ConnectionError, OSError):
                pass
            assert time.monotonic() < until, "the service did not come up"
            time.sleep(0.25)
        assert meta["levels"] == [frozen.LEVEL] and meta["versions"]["rules_version"] == frozen.RULES_VERSION
        sent = best_kit["sends"][0]
        status, answer = call(origin, f"/v1{sent['path']}", sent["body"].encode("utf-8"))
        assert status == 200, (status, answer)
        assert remote_fixture.normalized(answer) == committed["cases"][best_kit["name"]][0]
    finally:
        stop(process)


# ---- the fixture generators that take a root ----------------------------------------------------------------------------------------------------


def generator(tmp_path: Path, script: str, *arguments) -> None:
    done = poisoned.run([REPO / "pipeline" / "tests" / script, "--root", frozen.ROOT, *arguments], tmp_path, extra_path=[REPO / "pipeline" / "tests"])
    assert done.returncode == 0, poisoned.tail(done)


def names_problems(made: Sequence[str], committed: Sequence[str]) -> list[str]:
    """The two ways a generator can differ from the files it is responsible for: a committed file it did not make (it stopped making it), and a file it made that is not committed (it makes one more, which then has no
    committed copy to be held to). Empty when the sets of names are the same."""
    return [*(f"not made: {name}" for name in sorted(set(committed) - set(made))), *(f"made, not committed: {name}" for name in sorted(set(made) - set(committed)))]


#: the committed files ``engine_fixture.py`` is responsible for, by their path under the checkout: the engine data of the site fixture and of the fixture with procs, and the answers of the reference
ENGINE_FIXTURE_FILES = [
    f"fixtures/site/{name}"
    for name in (
        "best-kit.json", "equip-now.json", "kit-values.json", "mote-orders.json", "procs-family.json", "upgrade-view.json", "weapon-rate.json", "weighted.json",
        "results/items.json", "results/pal-mnk-ber/engine-l50.json", "results-procs/items.json", "results-procs/pal-mnk-ber/engine-l50.json",
    )
]  # fmt: skip


@pytest.fixture(scope="module")
def engine_output(tmp_path_factory):
    """The files ``engine_fixture.py --root <the frozen root>`` writes, made once in a poisoned process."""
    folder = tmp_path_factory.mktemp("engine-data")
    generator(folder, "engine_fixture.py", "--out", folder / "out")
    return folder / "out"


@pytest.fixture(scope="module")
def shard_output(tmp_path_factory):
    """The files ``shard_fixture.py --root <the frozen root>`` writes, made once in a poisoned process."""
    folder = tmp_path_factory.mktemp("shards")
    generator(folder, "shard_fixture.py", "--out", folder / "out")
    return folder / "out"


def compare_engine_output(folder: Path) -> None:
    """Every committed file the engine data generator is responsible for, and no other, byte for byte: a generator that stops making one passes no more than one that makes one more."""
    made = files_of(folder)
    assert names_problems(list(made), ENGINE_FIXTURE_FILES) == []
    assert all((REPO / name).is_file() for name in ENGINE_FIXTURE_FILES), "the list is of committed files"
    for name in made:
        assert read(folder / name) == read(REPO / name), name


def test_the_engine_data_generator_makes_the_committed_files_from_the_frozen_root(engine_output):
    compare_engine_output(engine_output)


def test_the_engine_data_generator_test_fails_when_one_made_file_is_missing_or_one_more_is_made(engine_output, tmp_path):
    copy = tmp_path / "made"
    shutil.copytree(engine_output, copy)
    compare_engine_output(copy)
    victim = sorted(path for path in copy.rglob("*") if path.is_file())[0]
    victim.unlink()
    with pytest.raises(AssertionError, match="not made: " + victim.relative_to(copy).as_posix()):
        compare_engine_output(copy)
    shutil.copy(engine_output / victim.relative_to(copy), victim)
    (copy / "fixtures" / "site" / "one-more.json").write_text("{}", encoding="utf-8")
    with pytest.raises(AssertionError, match="made, not committed: fixtures/site/one-more.json"):
        compare_engine_output(copy)


def test_the_kit_reference_generator_makes_the_committed_file_from_the_frozen_root(tmp_path):
    need_node()
    generator(tmp_path, "kit_reference_fixture.py", "--out", tmp_path / "kit-reference.json")
    assert read(tmp_path / "kit-reference.json") == read(FIXTURES / "site" / "kit-reference.json")


def test_the_generator_of_the_services_answers_makes_the_committed_file_from_the_frozen_root(tmp_path):
    generator(tmp_path, "remote_fixture.py", "--out", tmp_path / "remote-answers.json")
    assert read(tmp_path / "remote-answers.json") == read(FIXTURES / "site" / "remote-answers.json")


def compare_shard_output(folder: Path) -> None:
    """Every file of the committed folder ``fixtures/site/results-solved`` (the generator's alone), and no other, byte for byte."""
    committed = files_of(FIXTURES / "site" / "results-solved")
    made = files_of(folder)
    assert names_problems(list(made), list(committed)) == []
    for name in made:
        assert read(folder / name) == read(FIXTURES / "site" / "results-solved" / name), name


def test_the_shard_generator_makes_the_committed_results_from_the_frozen_root(shard_output):
    compare_shard_output(shard_output)


def test_the_shard_generator_test_fails_when_one_made_file_is_missing_or_one_more_is_made(shard_output, tmp_path):
    copy = tmp_path / "made"
    shutil.copytree(shard_output, copy)
    compare_shard_output(copy)
    victim = sorted(path for path in copy.rglob("*") if path.is_file())[0]
    victim.unlink()
    with pytest.raises(AssertionError, match="not made: " + victim.relative_to(copy).as_posix()):
        compare_shard_output(copy)
    shutil.copy(shard_output / victim.relative_to(copy), victim)
    (copy / "one-more.json").write_text("{}", encoding="utf-8")
    with pytest.raises(AssertionError, match="made, not committed: one-more.json"):
        compare_shard_output(copy)


def test_the_term_cases_generator_makes_the_committed_file_from_the_frozen_root(tmp_path):
    done = poisoned.run_module("trioforge.export.evaluate_terms", ["--root", frozen.ROOT, "--out", tmp_path / "terms.json"], tmp_path)
    assert done.returncode == 0, poisoned.tail(done)
    assert read(tmp_path / "terms.json") == read(FIXTURES / "evaluate-terms.json")


def test_the_browser_bundle_command_with_the_frozen_root_reads_no_live_file(tmp_path):
    """``python -m trioforge.export.browser --root`` is the exporter the precompute's engine data is made with; given the frozen root and a catalog it makes what it makes with nothing poisoned."""
    catalog = invented_catalog.write(tmp_path)
    for name, poison in (("poisoned", True), ("plain", False)):
        done = poisoned.run_module(
            "trioforge.export.browser", ["--out", tmp_path / name, "--trio", "pal-mnk-ber", "--level", str(frozen.LEVEL), "--root", frozen.ROOT, "--catalog", catalog], tmp_path, poison=poison,
        )
        assert done.returncode == 0, (name, poisoned.tail(done))
    same_tree(tmp_path / "poisoned", tmp_path / "plain")
    assert (tmp_path / "poisoned" / "items.json").is_file()


def without_mobs(value):
    """A parity document without the creatures of each item's source: the field the committed sample was made before (commit "who drops an item"), and the only thing in which a fresh sample differs from it."""
    if isinstance(value, dict):
        return {name: without_mobs(item) for name, item in value.items() if not (name == "mobs" and "drops" in value)}
    if isinstance(value, list):
        return [without_mobs(item) for item in value]
    return value


def test_the_parity_generator_makes_the_committed_sample_from_the_frozen_root(tmp_path):
    """The stamp is the frozen world's, and every file is the committed one: byte for byte, or, for an item record, but for the one field the sample was made before."""
    arguments = ["--out", tmp_path / "sample", "--sample", "--root", frozen.ROOT, "--catalog", frozen.CATALOG]
    done = poisoned.run_module("trioforge.export.fixtures", arguments, tmp_path)
    assert done.returncode == 0, poisoned.tail(done)
    made, committed = tmp_path / "sample", FIXTURES / "parity"
    stamp = json.loads(read(made / "manifest.json"))
    assert (stamp["level"], stamp["rules_version"], stamp["data_release"]) == (frozen.LEVEL, frozen.RULES_VERSION, frozen.DATA_RELEASE)
    old = json.loads(read(committed / "manifest.json"))
    assert {key: stamp[key] for key in ("level", "rules_version", "data_release", "seed", "scale")} == {key: old[key] for key in ("level", "rules_version", "data_release", "seed", "scale")}
    names = sorted(path.relative_to(made).as_posix() for path in made.rglob("*.json") if path.name != "manifest.json")
    assert len(names) >= 80 and names == sorted(path.relative_to(committed).as_posix() for path in committed.rglob("*.json") if path.name != "manifest.json")
    for name in names:
        assert without_mobs(json.loads(read(made / name))) == without_mobs(json.loads(read(committed / name))), name


def test_the_effects_fixtures_command_with_the_live_files_poisoned(tmp_path):
    done = poisoned.run_module("trioforge.effects.fixtures", ["--check", "--root", frozen.ROOT, "--out", FIXTURES / "effects" / "plan-parity.json"], tmp_path)
    assert done.returncode == 0, poisoned.tail(done)
