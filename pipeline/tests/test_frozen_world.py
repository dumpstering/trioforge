"""The frozen level-50 world (``fixtures/frozen-level-50``): what is in it is pinned, and the committed fixtures are stamped with it.

The folder is a committed copy of the rules and the client tables as they were at level 50. Every test that reads a committed fixture runs against it (``frozen.py``), so the live
``rules/`` and ``derived/client/`` can change without touching the fixtures. The pins below are what makes an edit of the folder deliberate: a file that changes needs its pin changed here,
in the same commit, and the fixtures made in the old world are then no longer the frozen world's.
"""

from __future__ import annotations

import hashlib
import re

import frozen

from trioforge.model import tables as tables_module

PINS = {
    "rules/rules.json": "e8d71267d2330195c4c116a07be215e92452fdbaa1d7cdb809a1c03687afefaa",
    "rules/races.json": "910e4abbe80dfb0bc969986cd6de6da697d8f8154238038e1e54d91f89e3736c",
    "rules/held.json": "4b1918f96fb194fced44d258c37bd490524b380d8ec5d9555993e748c1896d87",
    "derived/catalog.json": "65b18344a10c953c227f5bd0f72b4fdc569361b077c99be0bc6567b99f699f0b",
    "derived/racials.json": "1568154a3b6ca75526bbc8178188a0ff775634debbfd4e765b51afb0bf2b5506",
    "derived/client/acmitigation.json": "8ffc41b4ff258da8c81b0062a31abeeda000e789e7ec563e3cf26d9e2019ccd4",
    "derived/client/basedata.json": "a53ac89b4c5be11636fc051f161ddfdbb597d7ee067288277673a4139d55c0e0",
    "derived/client/effect-spells.json": "f8ecb5e4735a4b934d36cb64d5c3f5b6c95c0085a00cef645e6c716d135381c1",
    "derived/client/manifest.json": "567f60239ba70f4379a18f3974a154c4fbeb1aa118f477d60df535d9b54de10d",
    "derived/client/skillcaps.json": "34e5a852920024dafbf21d9c87fac6f3ee798b94a9dab1e9ffa4dffc387b008d",
    "derived/client/spells-l50.json": "3d223f4a2cc09a6576afd959cd9601917afe59c4214a156965cdfe79634951a3",
    "derived/client/spells-l55.json": "75b623397f2ace5cb8b1063e29bbaa5ce6ffc7b51b8c51b9df53bcdaf8d8a342",
    "derived/client/zones.json": "aa0eb4cbb8f447f2821394e4a57d623b5fbfeafa263563b49599b9597f854157",
}


def test_every_file_of_the_frozen_root_is_pinned_by_its_sha256():
    found = {path.relative_to(frozen.ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(frozen.ROOT.rglob("*")) if path.is_file()}
    assert found.pop("README.md", None) is not None, "the folder says what it is"
    assert found == PINS


def test_the_frozen_root_is_laid_out_like_the_checkout_and_is_the_world_of_level_50():
    tables = tables_module.load(frozen.ROOT)
    assert tables.rules.version == frozen.RULES_VERSION
    assert tables.rules.get("level.current") == frozen.LEVEL == 50
    assert frozen.RULES_FILE == frozen.ROOT / "rules" / "rules.json" and frozen.RULES_FILE.is_file() and frozen.RACES_FILE.is_file()
    assert frozen.tables().rules.version == frozen.RULES_VERSION


def test_the_readme_says_that_the_folder_is_never_regenerated_from_the_live_files():
    text = (frozen.ROOT / "README.md").read_text(encoding="utf-8")
    assert "never regenerated from the live ones" in text and "SHA-256" in text


STAMP = re.compile(rb'"rules_version"\s*:\s*"([^"]*)"')


def test_every_committed_fixture_that_names_a_rules_version_names_the_frozen_one():
    """A fixture is the frozen world's: made with the rules of the frozen root, whatever the live rules say now (the live pins are elsewhere: ``test_rules.py``, ``test_tables.py``)."""
    root = frozen.REPO / "fixtures"
    named = {}
    for path in sorted(root.rglob("*.json")):
        if frozen.ROOT in path.parents:
            continue
        for found in STAMP.findall(path.read_bytes()):
            named.setdefault(found.decode("utf-8"), []).append(path.relative_to(root).as_posix())
    assert named, "the fixtures carry the stamp"
    assert set(named) == {frozen.RULES_VERSION}, {version: files[:3] for version, files in named.items() if version != frozen.RULES_VERSION}


def test_the_frozen_catalog_is_the_catalog_of_the_frozen_release_and_the_documents_name_it():
    """The catalog the fixtures that name items were made from: its release is the one the fixtures are stamped with, and the README and the data licence name the copy beside the other frozen files."""
    import json

    assert frozen.CATALOG == frozen.ROOT / "derived" / "catalog.json" and frozen.CATALOG.is_file()
    assert f"data-{json.loads(frozen.CATALOG.read_text(encoding='utf-8'))['version']}" == frozen.DATA_RELEASE
    assert "derived/catalog.json" in (frozen.ROOT / "README.md").read_text(encoding="utf-8")
    assert "fixtures/frozen-level-50/` (its `derived/client/` and its" in (frozen.REPO / "LICENSE-DATA").read_text(encoding="utf-8")
    assert "its copies of `derived/catalog.json` and `derived/racials.json`" in " ".join((frozen.REPO / "LICENSE-DATA").read_text(encoding="utf-8").split())
    assert frozen.RACIALS == frozen.ROOT / "derived" / "racials.json" and "derived/racials.json" in (frozen.ROOT / "README.md").read_text(encoding="utf-8")


#: the files that give a command line of a fixture generator
COMMAND_FILES = (
    "CONTRIBUTING.md", "fixtures/parity/README.md", "fixtures/effects/README.md", ".github/workflows/test.yml", "scripts/phone-bench.mjs", "tests-js/engine-fixtures.mjs",
    "pipeline/trioforge/export/fixtures.py", "pipeline/trioforge/effects/fixtures.py",
)
#: the root and the catalog of the frozen world, in either spelling of an option (``--root fixtures/frozen-level-50`` and ``--root=fixtures/frozen-level-50``)
FROZEN_COMMAND = re.compile(r"--root[= ]fixtures/frozen-level-50")
FROZEN_CATALOG = re.compile(r"--catalog[= ]fixtures/frozen-level-50/derived/catalog\.json")
#: the commands that can write a committed fixture: each of them has no default root, so a command line of any of them in a document names one
GENERATOR_COMMANDS = ("trioforge.export.fixtures", "trioforge.export.evaluate_terms", "trioforge.effects.fixtures", "trioforge.export.browser")


def commands_without_the_frozen_catalog(texts: dict[str, str]) -> list[str]:
    """The lines of ``texts`` (by file name) that name the frozen root for a generator and name no catalog or the live one: a root and the catalog of another world make fixtures of neither."""
    return [f"{name}: {line.strip()[:100]}" for name, text in texts.items() for line in text.splitlines() if FROZEN_COMMAND.search(line) and not FROZEN_CATALOG.search(line)]


def generator_commands_without_a_root(texts: dict[str, str]) -> list[str]:
    """The lines of ``texts`` that run a generator (``python -m <generator>``) and name no root: such a command is refused, whatever it writes."""
    return [
        f"{name}: {line.strip()[:100]}"
        for name, text in texts.items()
        for line in text.splitlines()
        if any(re.search(rf"python -m {re.escape(command)} [^`;]*--", line) for command in GENERATOR_COMMANDS) and "--root" not in line and "--help" not in line
    ]


def test_every_command_line_that_takes_the_frozen_root_takes_its_catalog_too():
    texts = {name: (frozen.REPO / name).read_text(encoding="utf-8") for name in COMMAND_FILES}
    assert sum(len(FROZEN_COMMAND.findall(text)) > 0 for text in texts.values()) >= 4, "the command lines are found"
    assert commands_without_the_frozen_catalog(texts) == []
    assert commands_without_the_frozen_catalog({"x": "python -m trioforge.export.fixtures --root fixtures/frozen-level-50 --catalog derived/catalog.json"}) != []  # (the live catalog is flagged)
    # the spelling with an equals sign is seen too, for the root and for the catalog
    assert commands_without_the_frozen_catalog({"x": "python -m trioforge.export.fixtures --root=fixtures/frozen-level-50 --catalog derived/catalog.json"}) != []
    assert commands_without_the_frozen_catalog({"x": "python -m trioforge.export.fixtures --root=fixtures/frozen-level-50"}) != []
    assert commands_without_the_frozen_catalog({"x": "python -m trioforge.export.fixtures --root=fixtures/frozen-level-50 --catalog=fixtures/frozen-level-50/derived/catalog.json"}) == []


def test_every_command_line_of_a_generator_names_its_root_and_the_new_commands_are_documented_with_the_frozen_world():
    texts = {name: (frozen.REPO / name).read_text(encoding="utf-8") for name in COMMAND_FILES}
    assert generator_commands_without_a_root(texts) == []
    assert generator_commands_without_a_root({"x": "python -m trioforge.effects.fixtures --check"}) != []  # (a command with no root is flagged)
    for command in ("trioforge.effects.fixtures", "trioforge.export.fixtures"):
        assert any(command in line and FROZEN_COMMAND.search(line) for text in texts.values() for line in text.splitlines()), command  # (each is shown, once at least, on the frozen root)


def test_the_frozen_precompute_helper_takes_the_frozen_root_and_the_frozen_catalog_as_its_defaults(monkeypatch, tmp_path):
    """The helper runs the precompute in the frozen world: the tables root and the catalog are the root's own unless the test gives one (a catalog of the live checkout is a catalog of another world)."""
    from trioforge import precompute as pc

    given = {}
    monkeypatch.setattr(pc, "run", lambda *args, **kwargs: given.update(kwargs) or "ran")
    assert frozen.precompute("pal-mnk-ber", tmp_path) == "ran"
    assert given["tables_root"] == frozen.ROOT and given["catalog"] == frozen.CATALOG
    given.clear()
    frozen.precompute("pal-mnk-ber", tmp_path, catalog=tmp_path / "catalog.json", tables_root=tmp_path / "root")
    assert given["catalog"] == tmp_path / "catalog.json" and given["tables_root"] == tmp_path / "root"
