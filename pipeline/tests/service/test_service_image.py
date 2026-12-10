"""The container image of the kit service: what the Dockerfile says, what is in the image, and how the service in it ends.

The first group needs no Docker: the Dockerfile and ``.dockerignore`` are read as text, the files the image is made of are worked out by ``scripts/image_files.py`` from the code and held to the modules the service
really imports and to the files its hash covers, and the lock of the packages is held to the pins. The second group builds the image (or takes the one named by ``$TRIOFORGE_IMAGE``), reads its files and
its installed packages, asks it for its engine hash, runs it and ends it with a SIGTERM. It is skipped when Docker is not there (``TRIOFORGE_REQUIRE_DOCKER=1`` makes that a failure, and
``TRIOFORGE_SKIP_IMAGE=1`` skips the group on purpose).
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import frozen
import pytest

from trioforge import rules as rules_module

REPO = Path(__file__).resolve().parents[3]
#: the level of the live rules: the image is built from the checkout, so what it serves with no tables root of its own is of this level (the requests below that name the frozen root are of level 50)
LEVEL = rules_module.load().get("level.current")
DOCKERFILE = (REPO / "Dockerfile").read_text(encoding="utf-8")
DOCKERIGNORE = (REPO / ".dockerignore").read_text(encoding="utf-8")
LOCK = REPO / "requirements-service.lock"
HASH = re.compile(r"--hash=sha256:[0-9a-f]{64}")


def load_script(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / filename)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


image_files = load_script("image_files", "image_files.py")
lock_hashes = load_script("lock_hashes", "lock_hashes.py")
FILES = image_files.files(REPO)


def canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def pins_of(path: Path) -> dict[str, str]:
    return {canonical(pin.name): pin.version for pin in lock_hashes.parse_lock(path.read_text(encoding="utf-8"))}


# ---- the files of the image ---------------------------------------------------------------------------------------------------


def test_the_files_are_sorted_exist_and_are_listed_once():
    assert FILES == sorted(set(FILES))
    assert all((REPO / name).is_file() for name in FILES)
    assert len(FILES) > 60


def test_the_files_of_the_engine_hash_are_in_the_image_so_that_the_hash_there_is_the_hash_here():
    pytest.importorskip("highspy", reason="the engine imports the solver")
    from trioforge.service import engine

    package = REPO / "pipeline" / "trioforge"
    covered = {path.relative_to(REPO).as_posix() for path in engine.hashed_files()}
    assert covered <= set(FILES), sorted(covered - set(FILES))
    assert set(image_files.hashed(REPO)) == covered, "scripts/image_files.py reads the files of the hash as the engine does"
    assert (package / "service" / "__main__.py").relative_to(REPO).as_posix() in covered


def test_nothing_is_in_the_image_but_the_package_the_rules_the_client_tables_and_the_catalog():
    allowed = ("pipeline/trioforge/", "rules/", "derived/client/")
    assert all(name.startswith(allowed) or name in ("derived/catalog.json", "derived/quests.json") for name in FILES), [name for name in FILES if not name.startswith(allowed)]
    parts = {part for name in FILES for part in name.split("/")}
    assert not parts & {"tests", "fixtures", "node_modules", ".git", "build", "reports", "site", "privacy.key", "__pycache__", "releases"}
    # the repository's privacy/ folder (the denylist, the identity file) is not there, and of the package of the same name only the two modules the service imports are (the scanner is not)
    assert not any(name.startswith("privacy/") for name in FILES)
    assert [name for name in FILES if "/privacy/" in name] == ["pipeline/trioforge/privacy/__init__.py", "pipeline/trioforge/privacy/textnorm.py"]
    assert not any(name.startswith("pipeline/trioforge/site/") or name.startswith("pipeline/trioforge/checks/") for name in FILES), "the site's build and the checks are no part of the service"


def test_the_image_holds_the_quest_table_that_the_held_list_is_read_with():
    """The service works out the held items when it starts (``Engine.held``): the places of the quests say which items a held zone holds, so ``derived/quests.json`` is in the image, copied by the Dockerfile and let
    through by ``.dockerignore``."""
    assert "derived/quests.json" in FILES
    assert re.search(r"^COPY derived/quests\.json derived/quests\.json$", DOCKERFILE, re.MULTILINE)
    assert "!derived/quests.json" in DOCKERIGNORE.splitlines()


def data_tree(tmp_path: Path) -> Path:
    """A repository that has only the data of the image: a file in ``rules/`` and in ``derived/client/``, the catalog and the quest table."""
    for name in ("rules/a.json", "derived/client/b.json", "derived/catalog.json", "derived/quests.json"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("{}", encoding="utf-8")
    return tmp_path


def test_the_data_of_a_repository_that_has_it_is_listed(tmp_path):
    assert image_files.data_files(data_tree(tmp_path)) == ["rules/a.json", "derived/client/b.json", "derived/catalog.json", "derived/quests.json"]


@pytest.mark.parametrize("folder", ["rules", "derived/client"])
def test_a_data_folder_that_is_missing_or_has_no_file_fails_the_build_of_the_image_with_a_clear_message(tmp_path, folder):
    for how in ("missing", "empty", "only a cache"):
        root = data_tree(tmp_path / how.replace(" ", "-"))
        shutil.rmtree(root / folder)
        if how != "missing":
            (root / folder / "__pycache__").mkdir(parents=True)
        if how == "only a cache":
            (root / folder / "__pycache__" / "x.pyc").write_bytes(b"x")
        with pytest.raises(image_files.ImageError) as caught:
            image_files.data_files(root)
        assert f"{folder}/" in str(caught.value) and "no file" in str(caught.value) and "image" in str(caught.value), (how, str(caught.value))


def test_the_command_says_so_and_copies_nothing_when_a_data_folder_has_no_file(tmp_path, monkeypatch, capsys):
    root = data_tree(tmp_path / "repo")
    shutil.rmtree(root / "rules")
    monkeypatch.setattr(image_files, "hashed", lambda _root=None: [])  # (this root has no package: the data is what is looked at)
    destination = tmp_path / "app"
    assert image_files.main(["--root", str(root), "--copy", str(destination)]) == 1
    assert "rules/" in capsys.readouterr().err
    assert not destination.exists(), "an image is not made of what was found"


def test_the_service_imports_no_module_that_the_image_lacks():
    """The static reading of the imports (every import statement, in a function too) reaches every module that the service loads while it answers each kind of request, which this runs and compares."""
    pytest.importorskip("fastapi", reason="the HTTP layer needs the packages of requirements-service.txt")
    pytest.importorskip("highspy", reason="the engine imports the solver")
    sys.path.insert(0, str(REPO / "pipeline" / "tests"))
    try:
        from invented_catalog import write
    finally:
        sys.path.pop(0)
    import tempfile

    code = """
import json, sys
from trioforge.service import __main__ as launcher, app, pool, schema
from trioforge.service.engine import Engine, Settings
engine = Engine(Settings(catalog_path=sys.argv[1], tables_root=sys.argv[2], max_trios=2))  # (the requests below are of level 50: the frozen world's tables)
engine.meta()
view = {"trio": "pal-mnk-ber", "level": 50, "race": "OGR", "role": "tank", "buffs": "own", "evidence": "wiki"}
kit = engine.best_kit({**view, "setup": "dw", "tier": 4, "budget_ms": 60000})["kit"]
engine.kit({"want": "value", **view, "kit": kit})
engine.kit({"want": "rates", **view, "kit": kit, "setup": "dw"})
engine.motes({**view, "kit": kit, "setup": "dw", "chosen": None, "motes": 4})
owned = [[name.rpartition("@")[0] + "@0", 1] for name in dict.fromkeys(kit) if name]
scenario = {name: view[name] for name in ("race", "role", "buffs", "evidence")} | {"setup": "dw"}
for mode, more in (("farm-path", {"steps": 1}), ("best-sets", {"k": 2}), ("every-slot", {})):
    list(engine.upgrade({"mode": mode, "trio": "pal-mnk-ber", "level": 50, "scenario": scenario, "owned": owned, "tier_mode": {"mode": "ready4"}, **more}))
print(json.dumps(sorted(name for name in sys.modules if name == "trioforge" or name.startswith("trioforge."))))
"""
    with tempfile.TemporaryDirectory() as folder:
        catalog = write(Path(folder))
        done = subprocess.run([sys.executable, "-c", code, str(catalog), str(frozen.ROOT)], cwd=REPO, env={**os.environ, "PYTHONPATH": str(REPO / "pipeline")}, capture_output=True, text=True, timeout=300, check=False)
    assert done.returncode == 0, done.stderr[-2000:]
    loaded = json.loads(done.stdout.strip().splitlines()[-1])
    assert len(loaded) > 40
    have = set(FILES)
    missing = []
    for module in loaded:
        base = "pipeline/" + module.replace(".", "/")
        if base + ".py" not in have and base + "/__init__.py" not in have:
            missing.append(module)
    assert not missing, f"the service loads modules the image would not have: {missing}"


def test_the_third_party_packages_the_service_imports_are_those_of_the_lock():
    _, imported = image_files.closure(REPO)
    assert imported == {"fastapi", "highspy", "jsonschema", "mwparserfromhell", "numpy", "starlette", "uvicorn"}, "a new import of the service needs its package in the lock (and this list)"


# ---- the lock of the packages -------------------------------------------------------------------------------------------------


def test_the_lock_pins_every_package_exactly_with_the_hashes_of_its_files():
    text = LOCK.read_text(encoding="utf-8")
    pins = pins_of(LOCK)  # (an exact name==version for each, and nothing else but comments)
    blocks = [line for line in text.replace("\\\n", " ").splitlines() if line.strip() and not line.startswith("#")]
    assert len(blocks) == len(pins) >= 20
    assert all(HASH.search(block) for block in blocks), "a pin without a hash"
    assert not re.search(r"(^|\s)(-e|--index-url|--extra-index-url|--find-links|git\+|https?://)", re.sub(r"#[^\n]*", "", text)), "the lock names only packages of the index"


def test_the_lock_has_the_pins_of_the_service_and_the_engine_at_their_versions_and_no_package_of_the_tests():
    wanted = {**pins_of(REPO / "requirements-service.txt"), **{name: version for name, version in pins_of(REPO / "requirements.txt").items() if name in ("highspy", "numpy", "jsonschema", "mwparserfromhell")}}
    locked = pins_of(LOCK)
    for name in ("fastapi", "uvicorn", "pydantic", "starlette", "highspy", "numpy", "jsonschema", "mwparserfromhell"):
        assert locked.get(name) == wanted[name], name
    assert not set(locked) & {"pytest", "hypothesis", "httpx", "pyyaml", "jinja2", "pluggy", "iniconfig", "pygments", "sortedcontainers", "colorama", "markupsafe"}, "a package that only the tests (or a build) need"


def test_the_lock_is_what_the_pins_script_works_out_from_the_code_and_the_environment_of_the_tests():
    """Where every package the service needs is installed (the environment of the tests, not CI's, which has no web framework), the lock names exactly them at exactly the versions that are installed."""
    pytest.importorskip("packaging", reason="the pins script reads requirement markers with it")
    pins = load_script("service_pins", "service_pins.py")
    try:
        worked = pins.pins()
    except LookupError as error:
        pytest.skip(str(error))
    assert worked == pins_of(LOCK), "run scripts/service_pins.py and scripts/lock_hashes.py again (CONTRIBUTING.md, the kit service in a container)"


# ---- the Dockerfile -----------------------------------------------------------------------------------------------------------


def instructions() -> list[tuple[str, str]]:
    joined = re.sub(r"\\\n", " ", DOCKERFILE)
    return [(line.split(None, 1)[0].upper(), line.split(None, 1)[1] if " " in line else "") for line in (raw.strip() for raw in joined.splitlines()) if line and not line.startswith("#")]


def test_every_stage_starts_from_the_base_that_is_pinned_by_digest():
    found = instructions()
    base = [rest for word, rest in found if word == "ARG" and rest.startswith("BASE=")]
    assert len(base) == 1 and re.fullmatch(r"BASE=python:3\.12-slim@sha256:[0-9a-f]{64}", base[0]), base
    froms = [rest for word, rest in found if word == "FROM"]
    assert len(froms) >= 2 and all(rest.split()[0] == "${BASE}" for rest in froms), froms


def test_the_packages_are_installed_from_the_lock_with_their_hashes_and_nothing_is_fetched_by_any_other_way():
    found = instructions()
    installs = [rest for word, rest in found if word == "RUN" and "pip install" in rest]
    assert len(installs) == 1 and "--require-hashes" in installs[0] and "-r /requirements-service.lock" in installs[0] and "--only-binary=:all:" in installs[0]
    assert not [rest for word, rest in found if word == "ADD"], "ADD can fetch from an address"
    assert not [rest for word, rest in found if word == "RUN" and re.search(r"\b(curl|wget|apt-get|apt|git)\b", rest)]
    copies = [rest.replace("--from=packages", "").replace("--from=files", "").split() for word, rest in found if word == "COPY"]
    sources = {parts[0] for parts in copies}
    assert sources <= {"requirements-service.lock", "scripts/image_files.py", "pipeline/trioforge", "rules", "derived/client", "derived/catalog.json", "derived/quests.json", "/opt/packages", "/app"}, sources


def test_it_runs_as_a_user_that_is_not_root_and_starts_the_service_itself_with_no_shell():
    found = instructions()
    users = [rest for word, rest in found if word == "USER"]
    assert users and users[-1].split(":")[0].isdigit() and int(users[-1].split(":")[0]) > 0
    entry = [rest for word, rest in found if word == "ENTRYPOINT"]
    assert len(entry) == 1 and json.loads(entry[0]) == ["python", "-m", "trioforge.service"], "the exec form, and no shell"
    assert not [rest for word, rest in found if word == "CMD" or word == "SHELL"]
    env = dict(re.findall(r"(\w+)=(\S+)", " ".join(rest for word, rest in found if word == "ENV")))
    assert env["TRIOFORGE_SERVICE_HOST"] == "0.0.0.0" and "PORT" not in env, "the port is Cloud Run's $PORT, read by the service"
    assert {env[name] for name in ("TRIOFORGE_SERVICE_WORKERS", "TRIOFORGE_SERVICE_QUEUE", "TRIOFORGE_SERVICE_TRIOS")} <= {str(number) for number in range(1, 33)}


def test_the_build_context_is_nothing_but_what_the_dockerfile_copies():
    lines = [line.strip() for line in DOCKERIGNORE.splitlines() if line.strip() and not line.startswith("#")]
    assert lines[0] == "*", "everything is left out first"
    allowed = {"!requirements-service.lock", "!scripts/image_files.py", "!pipeline/trioforge", "!rules", "!derived/client", "!derived/catalog.json", "!derived/quests.json"}
    assert {line for line in lines if line.startswith("!")} == allowed
    assert not [line for line in lines[1:] if not line.startswith("!") and line not in ("**/__pycache__", "**/*.pyc")]


# ---- the address ---------------------------------------------------------------------------------------------------------------


def test_the_service_listens_on_the_port_of_the_environment_and_on_8080_when_there_is_none():
    pytest.importorskip("uvicorn", reason="the service is served by uvicorn")
    from trioforge.service import __main__ as launcher

    assert launcher.address_from_env({}) == ("127.0.0.1", 8080)
    assert launcher.address_from_env({"PORT": ""}) == ("127.0.0.1", 8080)
    assert launcher.address_from_env({"PORT": "9090", "TRIOFORGE_SERVICE_HOST": "0.0.0.0"}) == ("0.0.0.0", 9090)
    for bad in ("0", "65536", "-1", "80a", "8 080", "٨٠", "http"):
        with pytest.raises(ValueError):
            launcher.address_from_env({"PORT": bad})


# ---- a service that is started and ended ----------------------------------------------------------------------------------------


def free_port() -> int:
    import socket

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def get(url: str, timeout: float = 5.0) -> bytes:
    with urllib.request.urlopen(url, timeout=timeout) as answer:
        return answer.read()


def wait_until_meta(port: int, alive, seconds: float = 120.0) -> None:
    until = time.time() + seconds
    while time.time() < until:
        assert alive(), "the service stopped before it answered"
        try:
            get(f"http://127.0.0.1:{port}/v1/meta")
            return
        except (urllib.error.URLError, OSError, ValueError):
            time.sleep(0.25)
    raise AssertionError("the service did not answer /v1/meta")


def end_signal():
    import signal

    return signal.CTRL_BREAK_EVENT if sys.platform == "win32" else signal.SIGTERM


def test_sigterm_ends_the_service_within_ten_seconds_with_the_pool_closed_and_no_worker_left():
    pytest.importorskip("fastapi", reason="the HTTP layer needs the packages of requirements-service.txt")
    pytest.importorskip("uvicorn", reason="the service is served by uvicorn")
    sys.path.insert(0, str(REPO / "pipeline" / "tests"))
    try:
        from invented_catalog import write
    finally:
        sys.path.pop(0)
    import tempfile

    port = free_port()
    with tempfile.TemporaryDirectory() as folder:
        catalog = write(Path(folder))
        env = {
            **os.environ, "PYTHONPATH": str(REPO / "pipeline"), "PORT": str(port), "TRIOFORGE_CATALOG": str(catalog), "TRIOFORGE_SERVICE_WORKERS": "2", "TRIOFORGE_SERVICE_QUEUE": "4", "TRIOFORGE_SERVICE_TRIOS": "1",
            "TRIOFORGE_SERVICE_TABLES_ROOT": str(frozen.ROOT),  # (the kit it is asked for in flight is of level 50: the frozen world's)
            "PYTHONUNBUFFERED": "1", "PYTHONUTF8": "1",
        }  # fmt: skip
        flags = subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
        process = subprocess.Popen([sys.executable, "-m", "trioforge.service"], cwd=REPO, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, creationflags=flags)
        output: list[str] = []
        reader = threading.Thread(target=lambda: output.extend(process.stdout), daemon=True)
        reader.start()
        try:
            wait_until_meta(port, lambda: process.poll() is None)
            # a request is in flight when the signal comes: a kit that takes a second or two to solve
            body = json.dumps({"trio": "pal-mnk-ber", "level": 50, "race": "OGR", "role": "tank", "setup": "dw", "tier": 4, "evidence": "wiki", "buffs": "own", "budget_ms": 60000}).encode()
            asked = urllib.request.Request(f"http://127.0.0.1:{port}/v1/best-kit", data=body, headers={"Content-Type": "application/json"})
            thread = threading.Thread(target=lambda: _quietly(lambda: urllib.request.urlopen(asked, timeout=60).read()), daemon=True)
            thread.start()
            time.sleep(0.5)
            began = time.perf_counter()
            process.send_signal(end_signal())
            process.wait(timeout=10)
            took = time.perf_counter() - began
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            reader.join(5)
    text = "".join(output)
    assert took < 10, f"the service took {took:.1f} s to end"
    assert "the pool of workers is closed (0 left)" in text, text[-1500:]
    assert "Application shutdown complete" in text, text[-1500:]


def _quietly(call):
    try:
        call()
    except Exception:  # noqa: BLE001 - the request is cut off, or answered, as the timing of the signal has it: neither is what is being tested
        pass


# ---- the image ------------------------------------------------------------------------------------------------------------------


def docker(*args: str, timeout: float = 300.0, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout, check=check)


@pytest.fixture(scope="module")
def image() -> str:
    if os.environ.get("TRIOFORGE_SKIP_IMAGE") == "1":
        pytest.skip("TRIOFORGE_SKIP_IMAGE=1")
    required = os.environ.get("TRIOFORGE_REQUIRE_DOCKER") == "1"
    if shutil.which("docker") is None or subprocess.run(["docker", "info"], capture_output=True, timeout=60, check=False).returncode != 0:
        if required:
            pytest.fail("Docker is not there and TRIOFORGE_REQUIRE_DOCKER=1")
        pytest.skip("Docker is not there (the image is not built)")
    named = os.environ.get("TRIOFORGE_IMAGE")
    if named:
        return named
    tag = "trioforge-service:test"
    built = docker("build", "-t", tag, str(REPO), timeout=1200, check=False)
    assert built.returncode == 0, built.stdout[-1500:] + built.stderr[-1500:]
    return tag


def python_in(image: str, code: str) -> str:
    return docker("run", "--rm", "--entrypoint", "python", image, "-c", code).stdout


def test_the_image_has_the_files_of_the_list_and_their_bytecode_and_nothing_else(image):
    found = python_in(image, "import os\nfor top, _, names in os.walk('/app'):\n    for name in names:\n        print(os.path.join(top, name))\n").split()
    assert all(name.startswith("/app/") for name in found)
    found = {name[len("/app/") :] for name in found}
    sources = {name for name in found if "/__pycache__/" not in name}
    assert sources == set(FILES), (sorted(sources - set(FILES)), sorted(set(FILES) - sources))
    caches = found - sources
    assert all(re.fullmatch(r"pipeline/trioforge/(?:[a-z_]+/)*__pycache__/[A-Za-z_0-9]+\.cpython-312\.pyc", name) for name in caches), sorted(caches)[:5]
    for name in caches:
        folder, _, leaf = name.partition("/__pycache__/")
        assert f"{folder}/{leaf.split('.')[0]}.py" in set(FILES), f"bytecode of a file that is not in the image: {name}"


def test_the_image_holds_the_packages_of_the_lock_and_no_other(image):
    out = python_in(image, "import importlib.metadata as m\nfor d in m.distributions():\n    print(d.metadata['Name'] + '==' + d.version)\n")
    installed = {canonical(line.split("==")[0]): line.split("==")[1] for line in out.split()}
    assert installed == pins_of(LOCK)


def test_the_image_does_not_run_as_root_and_has_no_shell_to_start_with(image):
    config = json.loads(docker("image", "inspect", image).stdout)[0]["Config"]
    assert config["User"].split(":")[0].isdigit() and int(config["User"].split(":")[0]) > 0
    assert config["Entrypoint"] == ["python", "-m", "trioforge.service"] and not config.get("Cmd")
    assert not {"PORT"} & {item.split("=")[0] for item in config["Env"]}
    uid = python_in(image, "import os; print(os.getuid())").strip()
    assert int(uid) > 0
    assert python_in(image, "import importlib.util; print(importlib.util.find_spec('pip') is None)").strip() == "True", "pip is taken out of the image"


def test_the_engine_hash_in_the_image_is_the_engine_hash_of_the_checkout(image):
    pytest.importorskip("highspy", reason="the engine imports the solver")
    from trioforge.service.engine import compute_engine_hash

    assert python_in(image, "from trioforge.service.engine import compute_engine_hash; print(compute_engine_hash())").strip() == compute_engine_hash()


def run_container(image: str, *extra: str, command: tuple[str, ...] = ()) -> tuple[str, int]:
    name = f"trioforge-image-test-{os.getpid()}-{int(time.time())}"
    docker("run", "-d", "--name", name, "--cpus", "2", "--memory", "2g", "-p", "127.0.0.1::8080", *extra, image, *command)
    mapped = docker("port", name, "8080").stdout.split()[0]
    return name, int(mapped.rsplit(":", 1)[1])


def test_the_container_answers_the_smoke_check_and_ends_on_sigterm_in_time(image):
    name, port = run_container(image)
    try:
        wait_until_meta(port, lambda: json.loads(docker("inspect", name).stdout)[0]["State"]["Running"])
        smoke = subprocess.run([sys.executable, "-I", str(REPO / "scripts" / "service-smoke.py"), f"http://127.0.0.1:{port}"], capture_output=True, text=True, timeout=600, check=False)
        assert smoke.returncode == 0, smoke.stdout[-2500:]
        # a request is in flight when the signal comes
        body = json.dumps({"trio": "pal-mnk-ber", "level": LEVEL, "race": "OGR", "role": "tank", "setup": "dw", "tier": 4, "evidence": "wiki", "buffs": "group", "budget_ms": 60000}).encode()
        asked = urllib.request.Request(f"http://127.0.0.1:{port}/v1/best-kit", data=body, headers={"Content-Type": "application/json"})
        thread = threading.Thread(target=lambda: _quietly(lambda: urllib.request.urlopen(asked, timeout=60).read()), daemon=True)
        thread.start()
        time.sleep(0.3)
        began = time.perf_counter()
        docker("kill", "--signal", "SIGTERM", name)
        deadline = time.time() + 12
        while time.time() < deadline and json.loads(docker("inspect", name).stdout)[0]["State"]["Running"]:
            time.sleep(0.1)
        took = time.perf_counter() - began
        state = json.loads(docker("inspect", name).stdout)[0]["State"]
        logged = docker("logs", name)
        logs = logged.stdout + logged.stderr
    finally:
        docker("rm", "-f", name, check=False)
    assert not state["Running"] and state["ExitCode"] == 0, state
    assert took < 10, f"the container took {took:.1f} s to end"
    assert "the pool of workers is closed (0 left)" in logs, logs[-1500:]


def test_a_container_stopped_with_a_farm_path_under_way_writes_no_traceback_and_the_stream_ends_with_a_done(image):
    """The grace of a connection is shortened to a second (the entry point is the service's own ``main``, with that one constant changed), so that the farm path of eight steps is not over when the grace is: the
    server cancels the request that sends it, which is what a stopping service does to a stream it cannot wait for. Nothing it writes is a traceback, and the stream's last line says the service could not finish it."""
    code = "import sys; import trioforge.service.__main__ as m; m.GRACE_S = 1; sys.exit(m.main())"
    name, port = run_container(image, "--entrypoint", "python", command=("-c", code))
    base = f"http://127.0.0.1:{port}"
    lines: list[bytes] = []
    try:
        wait_until_meta(port, lambda: json.loads(docker("inspect", name).stdout)[0]["State"]["Running"])

        def post(path: str, document: dict, timeout: float = 120.0):
            return urllib.request.urlopen(urllib.request.Request(base + path, data=json.dumps(document).encode(), headers={"Content-Type": "application/json"}), timeout=timeout)

        view = {"trio": "pal-mnk-ber", "level": LEVEL, "race": "OGR", "role": "tank", "buffs": "own", "evidence": "wiki"}
        kit = json.loads(post("/v1/best-kit", {**view, "setup": "dw", "tier": 4, "budget_ms": 60000}).read())["kit"]
        owned = [[item.rpartition("@")[0] + "@0", 1] for item in dict.fromkeys(kit) if item]
        scenario = {name_: view[name_] for name_ in ("race", "role", "buffs", "evidence")} | {"setup": "dw"}
        request = {"mode": "farm-path", "trio": "pal-mnk-ber", "level": LEVEL, "scenario": scenario, "owned": owned, "tier_mode": {"mode": "ready4"}, "steps": 8, "budget_ms": 60000}

        def read() -> None:
            try:
                with post("/v1/upgrade", request) as answer:
                    lines.extend(answer)
            except OSError:
                pass

        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        until = time.time() + 60
        while not lines and time.time() < until:
            time.sleep(0.05)
        assert lines, "the stream did not begin"
        docker("kill", "--signal", "SIGTERM", name)
        deadline = time.time() + 20
        while time.time() < deadline and json.loads(docker("inspect", name).stdout)[0]["State"]["Running"]:
            time.sleep(0.1)
        reader.join(20)
        state = json.loads(docker("inspect", name).stdout)[0]["State"]
        logged = docker("logs", name)
        logs = logged.stdout + logged.stderr
    finally:
        docker("rm", "-f", name, check=False)
    assert not state["Running"] and state["ExitCode"] == 0, state
    assert "Traceback" not in logs and "Exception in ASGI application" not in logs, logs[-3000:]
    parts = [json.loads(line) for line in lines if line.strip()]
    assert parts[0]["type"] == "step" and parts[0]["index"] == 0, "Equip now came"
    assert parts[-1]["type"] == "done" and parts[-1]["stopped"] == "error", parts[-1]
    assert "the pool of workers is closed (0 left)" in logs, logs[-1500:]
