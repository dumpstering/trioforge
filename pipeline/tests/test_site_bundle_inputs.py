"""What a bundle of the page code may be made of: files under ``static/`` and the solver package, and nothing else.

The sweep of the senders (``tests-js/remote-handshake.test.mjs``) reads the scripts under ``static/``, the worker and the templates. A script that lies anywhere else and that a page module imports by a relative path is bundled
by esbuild into a file the page ships, and the sweep never reads it. So the build looks at the metafile of every esbuild call (the page script and the styles, the script that sets the theme, the 404 script, the browser
engine, the remote client and evaluator) and refuses the build when an input is not a file under ``static/`` (scripts, styles, pictures) or in the ``highs`` package (:func:`trioforge.site.build.check_bundle_inputs`).
These cases are made of shaped metafiles; the real builds of a copy of the page code with a script outside ``static/`` are the ones at the end.
"""

from __future__ import annotations

import os
import re
import shutil
import tempfile
from pathlib import Path

import pytest
from test_site_build import need_node

from trioforge.site import build

STATIC = build.STATIC


def meta_of(*inputs: str) -> dict:
    return {"inputs": {name: {"bytes": 10, "imports": []} for name in inputs}, "outputs": {"out/app-AAAAAAAA.js": {"entryPoint": "app.js", "imports": [], "inputs": {name: {"bytesInOutput": 5} for name in inputs}}}}


def from_static(path: Path, base: Path = STATIC) -> str:
    """The name esbuild gives an input: the path from the folder it runs in (``static/``), written with slashes."""
    return Path(os.path.relpath(path, base)).as_posix()


def test_the_files_under_static_are_what_a_bundle_may_be_made_of():
    meta = meta_of("app.js", "trio.js", "ui/weights.js", "engine/client.js", "remote/kitvalue.js", "site.css", "art/art.css", "art/coin.png", "first.js")
    assert build.check_bundle_inputs(meta, "the page script") is None
    assert build.check_bundle_inputs({"inputs": {}, "outputs": {}}, "an empty bundle") is None  # (nothing is not an input outside)


@pytest.mark.parametrize("meta", [{"outputs": {}}, {}, {"inputs": None, "outputs": {}}, {"inputs": [], "outputs": {}}, {"inputs": ["app.js"], "outputs": {}}])
def test_a_metafile_with_no_inputs_object_is_refused(meta):
    """A real metafile of esbuild always has an ``inputs`` object: one that has none is not esbuild's account of a bundle."""
    with pytest.raises(build.BuildError, match=r"the page script.*inputs"):
        build.check_bundle_inputs(meta, "the page script")


@pytest.mark.parametrize(
    "name",
    [
        "../helper.js",  # (beside static/, in the folder of the site)
        "../../trioforge/helper.js",
        "../../../helper.mjs",
        "../../../../node_modules/other-package/index.js",
        "../../../../node_modules/highs-other/build/highs.js",  # (a name that begins as the package's does is not the package)
        "../../../../node_modules/esbuild/lib/main.js",
        "../../../../package.json",
        "ui/../../helper.js",  # (a dot dot in the middle comes out of static/ as well)
        "/outside/helper.js",
        "C:/outside/helper.js",
        "../static-more/helper.js",  # (a folder whose name begins as static/ does is not static/)
    ],
)
def test_an_input_outside_static_and_the_solver_package_refuses_the_build_and_says_which(name):
    with pytest.raises(build.BuildError, match=r"helper\.m?js|other-package|highs-other|esbuild|package\.json") as caught:
        build.check_bundle_inputs(meta_of("app.js", "ui/weights.js", name), "the page script")
    message = str(caught.value)
    assert "the page script" in message and "static/" in message and "highs" in message


#: names an input must not have, whatever the system: no ``:`` at all (a scheme, a namespace of esbuild, a drive), no start with ``/``, no backslash, nothing empty or ``.``, a file that is there, and the file looked for
#: by the name exactly as it is written (a letter of another case, a trailing dot or space, a ``..`` that comes out and goes back in with another case are all the same file to Windows and none to Linux)
NOT_A_FILE_OF_THIS_TREE = [
    "data:text/javascript;base64,ZmV0Y2goIi92MS9iZXN0LWtpdCIp",  # (esbuild bundles a static import of a data address with no plugin)
    "<data:text/javascript;base64,ZmV0Y2goIi92MS9iZXN0LWtpdCIp>",  # (the name its real metafile gives it)
    "data:text/javascript,fetch('/v1/best-kit')",
    "<data:text/javascript,fetch('/v1/best-kit')>",
    "(disabled):../helper.js",
    "(disabled):../../outside.js",
    "(disabled):app.js",
    "(disabled):C:/outside/helper.js",
    "(disabled):/outside/helper.js",
    "ns:../outside.js",
    "virtual:evil",
    "http://evil.example/a.js",
    "file:///C:/outside/helper.js",
    "",
    ".",
    "C:/outside/helper.js",  # (not an absolute name on POSIX, and a name of this tree holds no drive)
    "C:\\outside\\helper.js",
    "app.js:stream",  # (a stream of a file, on Windows)
    "\\outside\\helper.js",
    "\\app.js",
    "..\\Static\\app.js",  # (a backslash means something else on Windows and on Linux)
    "ui\\weights.js",
    "ui/..\\app.js",
    "../Static/app.js",  # (another case: the same folder on Windows, nothing on Linux)
    "../STATIC/app.js",
    "UI/weights.js",
    "ui/Weights.js",
    "APP.JS",
    "App.js",
    "app.js.",
    "app.js ",
    " app.js",
    "ui",  # (a folder, not a file)
    "ui/",
    "ui/.",
    "art",
    "..",
    "../static",
    "nothing-here.js",  # (no such file)
    "ui/nothing-here.js",
]


@pytest.mark.parametrize("name", NOT_A_FILE_OF_THIS_TREE)
def test_an_input_that_is_not_a_real_file_of_this_tree_as_it_is_written_refuses_the_build(name):
    with pytest.raises(build.BuildError, match=r"the page script is bundled from") as caught:
        build.check_bundle_inputs(meta_of("app.js", "ui/weights.js", name), "the page script")
    message = str(caught.value)
    assert name in message  # (said as it is written, so that whoever reads the refusal can find it)
    assert "static/" in message and "highs" in message


@pytest.fixture
def solver_tree(tmp_path, monkeypatch):
    """A small tree laid out as the repository is: ``site/static/`` with two files, and ``node_modules/highs/`` with the package file and the two loaders, with ``STATIC`` and ``HIGHS_PACKAGE`` pointed at it. The cases
    that name the solver package run against this, so they need no ``npm ci`` and a refusal is the check's and not the lack of a file. Yields the folder of the package."""
    static = tmp_path / "site" / "static"
    (static / "ui").mkdir(parents=True)
    for name in ("app.js", "ui/weights.js"):
        (static / name).write_text("export const x = 1;\n", encoding="utf-8")
    package = tmp_path / "node_modules" / "highs"
    (package / "build").mkdir(parents=True)
    (tmp_path / "node_modules" / "highs-other" / "build").mkdir(parents=True)
    (tmp_path / "node_modules" / "other-package").mkdir(parents=True)
    for name in ("package.json", "build/highs.js", "build/highs.mjs"):
        (package / name).write_text("{}\n", encoding="utf-8")
    (tmp_path / "node_modules" / "highs-other" / "build" / "highs.js").write_text("export const x = 1;\n", encoding="utf-8")
    (tmp_path / "node_modules" / "other-package" / "index.js").write_text("export const x = 1;\n", encoding="utf-8")
    (tmp_path / "package.json").write_text("{}\n", encoding="utf-8")
    monkeypatch.setattr(build, "STATIC", static)
    monkeypatch.setattr(build, "HIGHS_PACKAGE", package / "package.json")
    return package


def test_the_files_of_the_solver_package_are_what_a_bundle_may_be_made_of(solver_tree):
    static = build.STATIC
    names = [from_static(solver_tree / "build" / "highs.mjs", static), from_static(solver_tree / "build" / "highs.js", static), from_static(build.HIGHS_PACKAGE, static)]
    assert names[0] == "../../node_modules/highs/build/highs.mjs"  # (a run of dot dot that leaves the folder, and nothing else to fold)
    assert build.check_bundle_inputs(meta_of("app.js", "ui/weights.js", *names), "the page script") is None


@pytest.mark.parametrize(
    ("name", "twin"),
    [
        ("../../node_modules/HIGHS/build/highs.mjs", "../../node_modules/highs/build/highs.mjs"),  # (another case: the same folder on Windows, nothing on Linux)
        ("../../Node_Modules/highs/build/highs.mjs", "../../node_modules/highs/build/highs.mjs"),
        ("../../node_modules/highs/build/HIGHS.mjs", "../../node_modules/highs/build/highs.mjs"),
        ("../../node_modules/highs/build/highs.MJS", "../../node_modules/highs/build/highs.mjs"),
        ("../../node_modules/highs/build/", "../../node_modules/highs/build/highs.mjs"),  # (a folder, said with its slash)
        ("../../node_modules/highs", "../../node_modules/highs/package.json"),  # (the folder of the package is not a file)
        ("../../node_modules/highs/build", "../../node_modules/highs/build/highs.js"),
        ("../../node_modules/highs/nothing.js", "../../node_modules/highs/build/highs.js"),  # (no such file)
        ("../../node_modules/highs/build/../build/highs.js", "../../node_modules/highs/build/highs.js"),  # (not the canonical name)
        ("../../node_modules/highs/../highs/build/highs.js", "../../node_modules/highs/build/highs.js"),
        ("../../node_modules/highs-other/build/highs.js", "../../node_modules/highs/build/highs.js"),  # (a real file beside the package: a name that begins as the package's does is not the package)
        ("../../node_modules/other-package/index.js", "../../node_modules/highs/build/highs.js"),  # (a real file of node_modules that is not the package's)
        ("../../package.json", "../../node_modules/highs/package.json"),  # (a real file of the root)
        ("../../site/static/app.js", "app.js"),  # (a file of static/ that is named from outside it)
    ],
)
def test_a_name_in_or_beside_the_solver_package_that_is_not_one_of_its_files_as_it_is_written_is_refused_though_the_package_is_there(solver_tree, name, twin):
    assert build._input_is_allowed(twin)  # (the control: the folder is there, with the files, and the twin is a name the check takes)
    with pytest.raises(build.BuildError, match=r"the page script is bundled from") as caught:
        build.check_bundle_inputs(meta_of("app.js", name), "the page script")
    assert name in str(caught.value)


def test_the_first_input_outside_is_the_one_named_and_every_bundle_has_its_name_in_the_refusal():
    with pytest.raises(build.BuildError, match=r"the 404 script.*\.\./a\.js"):
        build.check_bundle_inputs(meta_of("notfound.js", "../a.js", "../b.js"), "the 404 script")


def test_a_link_inside_static_that_leads_out_of_it_is_outside(tmp_path, monkeypatch):
    """The input is judged by where the file is, not by how it is named: a folder of ``static/`` that is a link to another place holds files that are not under ``static/``."""
    inside = tmp_path / "static"
    inside.mkdir()
    (tmp_path / "other").mkdir()
    (tmp_path / "other" / "x.js").write_text("export const x = 1;\n", encoding="utf-8")
    (inside / "app.js").write_text("export const app = 1;\n", encoding="utf-8")  # (an input has to be a file that is there: it is the link that is judged)
    try:
        os.symlink(tmp_path / "other", inside / "linked", target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("no links here")
    monkeypatch.setattr(build, "STATIC", inside)
    with pytest.raises(build.BuildError, match=r"linked/x\.js"):
        build.check_bundle_inputs(meta_of("app.js", "linked/x.js"), "the page script")


# ---- only the canonical name of a file is a name an input may have --------------------------------------------------------------------------------------------------------------------------


#: a name and the canonical name of the file it points at: the name is the one esbuild would write for ``twin`` only if it were canonical, and it is not, so it is refused although the file is a real one under ``static/``
NOT_CANONICAL = [
    ("ui/../app.js", "app.js"),  # (a dot dot that stays inside)
    ("ghost/../app.js", "app.js"),  # (a folder that is not there, taken back)
    ("app.js/../app.js", "app.js"),  # (a file taken for a folder, taken back)
    ("ui/weights.js/../../app.js", "app.js"),
    ("../static/app.js", "app.js"),  # (out of static/ and back in)
    ("../../site/static/app.js", "app.js"),
    ("../Static/../static/app.js", "app.js"),
    ("NUL/../app.js", "app.js"),  # (a device name, taken back)
    ("a\x00/../app.js", "app.js"),  # (a NUL in the name)
    ("app.js/", "app.js"),  # (a trailing slash on a file)
    ("app.js/.", "app.js"),
    ("app.js//", "app.js"),
    ("ui/weights.js/", "ui/weights.js"),
    ("./app.js", "app.js"),
    ("ui/./weights.js", "ui/weights.js"),
    ("ui//weights.js", "ui/weights.js"),
]


@pytest.mark.parametrize(("name", "twin"), NOT_CANONICAL)
def test_a_name_that_is_not_the_canonical_one_of_its_file_is_refused_though_the_file_is_a_real_one_below_static(name, twin):
    assert build._input_is_allowed(twin)  # (the control: the file is a real one, under the name esbuild gives it)
    with pytest.raises(build.BuildError, match=r"the page script is bundled from") as caught:
        build.check_bundle_inputs(meta_of("app.js", name), "the page script")
    assert name in str(caught.value)


def make_directory_link(link: Path, target: Path) -> bool:
    """A link to a folder: a symbolic link, or a junction where Windows will not make one. False where neither can be made."""
    try:
        os.symlink(target, link, target_is_directory=True)
        return True
    except (OSError, NotImplementedError):
        pass
    if os.name == "nt":
        try:
            import _winapi

            _winapi.CreateJunction(str(target), str(link))
            return True
        except (ImportError, AttributeError, OSError):
            pass
    return False


def test_a_dot_dot_after_a_link_that_leads_out_is_refused_whatever_the_system_makes_of_it(tmp_path, monkeypatch):
    """Where the system follows a link before it takes a ``..`` (Linux), ``linkedsub/../app.js`` is the file beside the link's target, not ``static/app.js``; the name is refused before it is looked at, so no system's reading of it matters."""
    inside = tmp_path / "static"
    (tmp_path / "other" / "sub").mkdir(parents=True)
    inside.mkdir()
    (inside / "app.js").write_text("export const app = 1;\n", encoding="utf-8")
    (tmp_path / "other" / "app.js").write_text("export const outside = 1;\n", encoding="utf-8")
    (tmp_path / "other" / "sub" / "x.js").write_text("export const x = 1;\n", encoding="utf-8")
    if not make_directory_link(inside / "linkedsub", tmp_path / "other" / "sub"):
        pytest.skip("no links here")
    monkeypatch.setattr(build, "STATIC", inside)
    assert build._input_is_allowed("app.js")
    assert not build._input_is_allowed("linkedsub/x.js")  # (a file that the link leads out to)
    assert not build._input_is_allowed("linkedsub/../app.js")
    with pytest.raises(build.BuildError, match=r"linkedsub/\.\./app\.js"):
        build.check_bundle_inputs(meta_of("app.js", "linkedsub/../app.js"), "the page script")


#: the characters below U+0020 and from U+007F to U+009F: no name of this tree has one
CONTROL = [0x00, 0x01, 0x09, 0x0A, 0x0D, 0x1B, 0x1F, 0x7F, 0x80, 0x85, 0x9F]
#: the characters just outside those two ranges, which a name may hold
NOT_CONTROL = [0x20, 0x7E, 0xA0]


@pytest.mark.parametrize("code", CONTROL)
def test_a_name_with_a_control_character_is_refused_though_the_file_is_there(tmp_path, monkeypatch, code):
    """The file is made with the character in its name (where the system lets a file have it), so it is the character that is refused and not the lack of the file."""
    inside = tmp_path / "static"
    inside.mkdir()
    name = f"x{chr(code)}y.js"
    try:
        (inside / name).write_text("export const x = 1;\n", encoding="utf-8")
    except (OSError, ValueError):
        pytest.skip("no such file name here")
    monkeypatch.setattr(build, "STATIC", inside)
    assert not build._input_is_allowed(name)


@pytest.mark.parametrize("code", NOT_CONTROL)
def test_a_name_with_a_character_just_outside_the_control_ranges_is_accepted(tmp_path, monkeypatch, code):
    inside = tmp_path / "static"
    inside.mkdir()
    name = f"x{chr(code)}y.js"
    (inside / name).write_text("export const x = 1;\n", encoding="utf-8")
    monkeypatch.setattr(build, "STATIC", inside)
    assert build._input_is_allowed(name)


# ---- every esbuild call has a metafile, and every metafile is checked ----------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("engine", ["browser", "remote"])
def test_every_esbuild_call_of_the_build_makes_a_metafile_and_its_inputs_are_checked(monkeypatch, engine):
    need_node()
    calls, checked = [], []
    real_run, real_check = build._run_esbuild, build.check_bundle_inputs
    monkeypatch.setattr(build, "_run_esbuild", lambda arguments: (calls.append(list(arguments)), real_run(arguments))[1])
    monkeypatch.setattr(build, "check_bundle_inputs", lambda meta, what: (checked.append((what, sorted(meta["inputs"]))), real_check(meta, what))[1])
    build.bundle_assets(engine=engine, service_address="/v1")
    wanted = 4  # (the page script with the styles, the theme script, the 404 script, and the engine's bundle)
    assert len(calls) == wanted
    for arguments in calls:
        assert any(argument.startswith("--metafile=") for argument in arguments), arguments
    assert len(checked) == len(calls)
    assert len({what for what, _ in checked}) == len(checked)  # (each bundle by its own name)
    assert all(inputs for _, inputs in checked)
    names = [what for what, _ in checked]
    assert "the page script" in names and "the 404 script" in names and "the script that sets the theme" in names
    assert any(what in names for what in ("the engine", "the remote client and evaluator"))


@pytest.mark.parametrize("engine", ["browser", "remote"])
def test_the_bundles_of_the_page_code_as_it_is_are_not_refused(engine):
    need_node()
    assets, files = build.bundle_assets(engine=engine, service_address="/v1")
    assert assets.app and any(name.startswith("assets/engine/") for name in files)


# ---- a real build of a copy of the page code with a script outside static/ -----------------------------------------------------------------------------------------------------------------


@pytest.fixture
def tmp_path():
    """A folder to make a copy of the page code in, inside the repository's own ``build/`` folder (git ignores it) so that the solver package is found by the way esbuild looks for it, up the folders from the importing file."""
    parent = build.REPO_ROOT / "build"
    parent.mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="bundle-inputs-", dir=parent))
    try:
        yield folder
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def copy_of_the_page_code(tmp_path: Path) -> Path:
    copy = tmp_path / "site" / "static"
    shutil.copytree(STATIC, copy, ignore=shutil.ignore_patterns("__pycache__"))
    return copy


def made_to_import(copy: Path, importer: str, helper: Path) -> None:
    """The page module ``importer`` of the copy imports ``helper`` by a relative path, which esbuild takes into the bundle."""
    path = copy / importer
    path.write_text(f'import "{Path(os.path.relpath(helper, path.parent)).as_posix()}";\n' + path.read_text(encoding="utf-8"), encoding="utf-8")


@pytest.mark.parametrize(
    ("engine", "importer"),
    [
        ("remote", "ui/weights.js"),  # (a section of the page: the chunk the page script loads)
        ("remote", "first.js"),  # (the page script itself)
        ("remote", "remote/transport.js"),  # (the remote client and evaluator)
        ("browser", "engine/client.js"),  # (the browser engine's client)
        ("browser", "engine/worker.js"),  # (and its worker)
        ("browser", "notfound.js"),  # (the 404 script)
        ("browser", "boot.js"),  # (the script that sets the theme)
    ],
)
def test_a_script_outside_static_that_a_page_module_imports_by_a_relative_path_refuses_the_build(tmp_path, monkeypatch, engine, importer):
    need_node()
    copy = copy_of_the_page_code(tmp_path)
    helper = tmp_path / "site" / "helper_probe.js"  # (beside static/: the folder of the site)
    helper.write_text('export const probe = () => fetch("/v1/best-kit", { method: "POST" });\n', encoding="utf-8")
    monkeypatch.setattr(build, "STATIC", copy)
    build.bundle_assets(engine=engine, service_address="/v1")  # (the control: the copy as it is is a build)
    made_to_import(copy, importer, helper)
    with pytest.raises(build.BuildError, match=r"helper_probe\.js"):
        build.bundle_assets(engine=engine, service_address="/v1")


#: the payload is ``fetch("/v1/best-kit")``: a data address that carries a sender, which the sweep of the senders cannot read (it is in no file) and which no plugin is needed for
DATA_IMPORT = 'import "data:text/javascript;base64,ZmV0Y2goIi92MS9iZXN0LWtpdCIp";\n'


@pytest.mark.parametrize(
    ("engine", "importer"),
    [
        ("remote", "ui/weights.js"),  # (a section of the page: the chunk the page script loads)
        ("remote", "first.js"),  # (the page script itself)
        ("remote", "remote/client.js"),  # (the remote client and evaluator)
        ("browser", "engine/client.js"),  # (the browser engine's client)
        ("browser", "notfound.js"),  # (the 404 script)
        ("browser", "boot.js"),  # (the script that sets the theme)
    ],
)
def test_a_data_address_that_a_page_module_imports_refuses_the_build(tmp_path, monkeypatch, engine, importer):
    """esbuild bundles ``import "data:..."`` with no plugin, and the name its metafile gives the input is the address in angle brackets (a payload in base64 passes the sweep of the senders)."""
    need_node()
    copy = copy_of_the_page_code(tmp_path)
    monkeypatch.setattr(build, "STATIC", copy)
    build.bundle_assets(engine=engine, service_address="/v1")  # (the control: the copy as it is is a build)
    path = copy / importer
    path.write_text(DATA_IMPORT + path.read_text(encoding="utf-8"), encoding="utf-8")
    seen, real = [], build.check_bundle_inputs
    monkeypatch.setattr(build, "check_bundle_inputs", lambda meta, what: (seen.extend(meta.get("inputs", {})), real(meta, what))[1])
    with pytest.raises(build.BuildError, match=r"is bundled from <?data:text/javascript;base64,ZmV0Y2goIi92MS9iZXN0LWtpdCIp"):
        build.bundle_assets(engine=engine, service_address="/v1")
    assert any(re.fullmatch(r"<?data:text/javascript;base64,ZmV0Y2goIi92MS9iZXN0LWtpdCIp>?", name) for name in seen), seen  # (the name esbuild gave it: the case is the real one)


@pytest.mark.parametrize("engine", ["browser", "remote"])
def test_every_input_of_a_real_build_of_either_engine_is_a_name_the_check_accepts(monkeypatch, engine):
    need_node()
    seen, real = [], build.check_bundle_inputs
    monkeypatch.setattr(build, "check_bundle_inputs", lambda meta, what: (seen.append((what, list(meta["inputs"]))), real(meta, what))[1])
    build.bundle_assets(engine=engine, service_address="/v1")
    names = [name for _, inputs in seen for name in inputs]
    assert len(seen) == 4 and len(names) > 50
    for name in names:
        assert build._input_is_allowed(name), name
        assert ":" not in name and "\\" not in name and not name.startswith("/") and name not in ("", "."), name
        assert (STATIC / name).is_file(), name
    outside = sorted({name for name in names if name.startswith("../")})
    assert outside == (["../../../../node_modules/highs/build/highs.mjs"] if engine == "browser" else [])  # (the one input that is not under static/: the solver's loader)
