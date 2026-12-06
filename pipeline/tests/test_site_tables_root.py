"""A site build reads the races, the rules and the client tables of its own tables root, and none of the checkout's.

The build's tables root (``build.tables_root_of``) is the folder the model's tables come from: the caps of a trio, the races that can start it and their starting stats (the race labels of a page). It is the
frozen root for a build in browser mode, wherever the rules file was given from; for a remote build it is the folder that holds the rules file when that is laid out like a root, the frozen root for a byte copy of the frozen rules wherever it lies, and the checkout for any other file. These hold that the races follow it: a change in the races file of
that root shows in the page, and the races file of the checkout is not read at all. (The same is held for a whole build with every live file made unreadable in ``test_fixture_world_poisoned.py``.)
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import frozen
import levels
import pytest
from test_site_build import need_node

from trioforge.data import races as races_module
from trioforge.site import build, view

REPO = frozen.REPO
RESULTS = REPO / "fixtures" / "site" / "results"
MANIFEST = REPO / "fixtures" / "site" / "sources-manifest.json"
MINUS = "−"
FROZEN_LABEL = f"{MINUS}22 STR, {MINUS}13 STA, +13 AGI, {MINUS}8 INT, {MINUS}7 WIS, +5 DEX, +3 CHA"  # (the Troll against the Ogre in the frozen races)
CHANGED_LABEL = f"{MINUS}23 STR, {MINUS}13 STA, +13 AGI, {MINUS}8 INT, {MINUS}7 WIS, +5 DEX, +3 CHA"  # (after the Ogre's STR is made one more)


def changed_root(tmp_path: Path) -> Path:
    """A copy of the frozen root in which the Ogre starts with one more STR (and nothing else is different)."""
    root = tmp_path / "root"
    shutil.copytree(frozen.ROOT, root)
    path = root / "rules" / "races.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    ogre = next(entry for entry in document["races"] if entry["code"] == "OGR")
    ogre["base"]["STR"] += 1
    path.write_text(json.dumps(document, indent=1) + "\n", encoding="utf-8", newline="\n")
    return root


def test_the_races_table_is_the_one_of_the_root_it_is_given(tmp_path):
    other = changed_root(tmp_path)
    mine, frozen_table = view.races_table(other), view.races_table(frozen.ROOT)
    strength = {name: next(e for e in table["races"] if e["code"] == "OGR")["base"]["STR"] for name, table in (("changed", mine), ("frozen", frozen_table))}
    assert strength["changed"] == strength["frozen"] + 1
    assert frozen_table == races_module.load(frozen.RACES_FILE)
    with pytest.raises(TypeError):
        view.races_table()  # (no root: a caller that forgets it fails, and does not read the checkout's races)


def test_a_race_label_follows_the_table_it_is_given(tmp_path):
    other = view.races_table(changed_root(tmp_path))
    assert view.base_diff_text("TRL", "OGR", view.races_table(frozen.ROOT)) == FROZEN_LABEL
    assert view.base_diff_text("TRL", "OGR", other) == CHANGED_LABEL
    # who can start a trio follows it too: a race that the table does not let start a trio is not offered as legal
    codes, trio = ("OGR", "TRL"), ("SHD", "CLR", "SHM")
    assert {o.code: o.legal for o in view.race_options(codes, trio=trio, best="OGR", table=view.races_table(frozen.ROOT))} == {"OGR": True, "TRL": True}
    table = view.races_table(frozen.ROOT)
    table = {**table, "races": [{**entry, "primary": [], "disputed": []} if entry["code"] == "TRL" else entry for entry in table["races"]]}
    assert {o.code: o.legal for o in view.race_options(codes, trio=trio, best="OGR", table=table)} == {"OGR": True, "TRL": False}


def test_a_remote_build_takes_its_race_labels_from_the_races_of_its_own_root_and_reads_none_of_the_checkouts(tmp_path, monkeypatch):
    need_node()
    other = changed_root(tmp_path)
    monkeypatch.setattr(races_module, "RACES_PATH", tmp_path / "no-races-of-the-checkout.json")  # (a read of the checkout's races file is now an error)
    out = tmp_path / "dist"
    build.build(results=RESULTS, out=out, noindex=True, sources_manifest=MANIFEST, rules=other / "rules" / "rules.json", racials=frozen.RACIALS, without_item_catalog=True, engine="remote")
    page = (out / "trio" / "pal-mnk-ber" / "index.html").read_text(encoding="utf-8")
    assert CHANGED_LABEL in page and FROZEN_LABEL not in page


# ---- the root of the tables follows the mode --------------------------------------------------------------------------------------


def test_in_browser_mode_the_tables_are_the_frozen_roots_wherever_the_rules_file_was_given_from(tmp_path):
    """The guard lets a build through only for the frozen rules byte for byte; a byte copy of them in another folder is those rules, and the tables that go with them are the frozen root's."""
    copy = tmp_path / "somewhere" / "frozen-rules-copy.json"
    copy.parent.mkdir()
    copy.write_bytes(frozen.RULES_FILE.read_bytes())
    for given in (copy, frozen.RULES_FILE, REPO / "rules" / "rules.json"):
        assert build.tables_root_of(given, browser=True) == build.FROZEN_ROOT == frozen.ROOT


def test_in_remote_mode_the_tables_are_those_of_the_folder_that_holds_the_rules_file_when_it_is_laid_out_like_the_checkout(tmp_path):
    copy = tmp_path / "somewhere" / "rules.json"
    copy.parent.mkdir()
    copy.write_bytes(frozen.RULES_FILE.read_bytes())
    assert build.tables_root_of(frozen.RULES_FILE) == frozen.ROOT
    assert build.tables_root_of(REPO / "rules" / "rules.json") == build.REPO_ROOT
    assert build.tables_root_of(copy) == build.FROZEN_ROOT  # (a byte copy of the frozen rules elsewhere is the frozen rules: the tables that go with them are the frozen root's, as in browser mode)
    assert build.tables_root_of(changed_root(tmp_path) / "rules" / "rules.json") == tmp_path / "root"
    changed = tmp_path / "elsewhere" / "rules.json"
    changed.parent.mkdir()
    changed.write_bytes(frozen.RULES_FILE.read_bytes() + b" ")
    with pytest.raises(build.BuildError, match="lies in no folder laid out like a root"):
        build.tables_root_of(changed)  # (a copy with a change lies in no root: it is no longer built against the checkout's tables, which are another world's)


def test_a_build_refuses_a_rules_file_that_is_not_the_world_of_the_tables_it_would_be_paired_with_and_writes_nothing(tmp_path):
    """The last branch of ``tables_root_of`` paired a rules file that lies in no root with the checkout's tables, whatever the level and the reading of either: the frozen rules with one more byte (level 50, not strict)
    were built against the checkout's tables (level 55, strict after the flip). Now such a file is refused, in one line, with nothing written; a changed copy goes into a root of its own."""
    changed = tmp_path / "elsewhere" / "rules.json"
    changed.parent.mkdir()
    changed.write_bytes(frozen.RULES_FILE.read_bytes() + b" ")
    out = tmp_path / "dist"
    with pytest.raises(build.BuildError) as error:
        build.build(results=RESULTS, out=out, noindex=True, sources_manifest=MANIFEST, rules=changed, racials=frozen.RACIALS, without_item_catalog=True, engine="remote")
    assert "\n" not in str(error.value) and "lies in no folder laid out like a root" in str(error.value)
    assert not out.exists()  # (nothing written)
    # the same file in a root of its own (the frozen root's rules/ and derived/client/ with the changed file) is built, and is paired with that root's own tables
    root = tmp_path / "root"
    shutil.copytree(frozen.ROOT, root)
    (root / "rules" / "rules.json").write_bytes(changed.read_bytes())
    assert build.tables_root_of(root / "rules" / "rules.json") == root
    build.check_rules_pairing(root / "rules" / "rules.json", root)  # (its own: nothing to compare)


def test_the_pairing_of_a_rules_file_with_a_root_is_held_to_the_level_and_the_reading(tmp_path):
    """A rules file that is not the root's own is refused unless it is the same world: another level, or another reading (strict or not), is two worlds."""
    root = tmp_path / "root"
    shutil.copytree(frozen.ROOT, root)
    document = json.loads(frozen.RULES_FILE.read_text(encoding="utf-8"))
    other = tmp_path / "other.json"
    other.write_text(json.dumps(levels.make_strict(document)), encoding="utf-8")
    with pytest.raises(build.BuildError, match="reading"):
        build.check_rules_pairing(other, root)  # (strict beside a root that is not)
    next(rule for rule in document["rules"] if rule["id"] == "level.current")["value"] = 49
    other.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(build.BuildError, match="level.current"):
        build.check_rules_pairing(other, root)
    other.write_bytes(frozen.RULES_FILE.read_bytes())
    build.check_rules_pairing(other, root)  # (the same bytes: the same world)


def test_a_check_of_the_defaults_reads_the_races_of_the_root_it_is_given(tmp_path, monkeypatch):
    results = frozen.load_trio(RESULTS / "pal-mnk-ber")
    monkeypatch.setattr(races_module, "RACES_PATH", tmp_path / "no-races-of-the-checkout.json")
    build.check_defaults(results, frozen.ROOT)
    with pytest.raises(TypeError):
        build.check_defaults(results)  # (no root: a caller that forgets it fails at once and reads no races at all)
    with pytest.raises(FileNotFoundError):
        build.check_defaults(results, tmp_path / "no-root")  # (a root with no races is no root)
