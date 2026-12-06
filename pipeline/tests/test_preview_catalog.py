"""The fixture made from a small catalog of its own (``preview_catalog.py``), which the browser tests that need the page of an item to name who drops it are served from (``tests-e2e/item-creatures.spec.mjs``).

It is made by a generator and not by hand: these tests hold that the copy builds (the table and the bundle carry the fingerprint of the catalog file, and the catalog lists every item of the table), that the
pages of the first items that drop somewhere say what the e2e spec expects after their zones, that the table says the same as the exporter does for the same catalog, and that the generator writes and
deletes nothing but under the repository's ``build/`` folder.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import preview_catalog
import frozen
import pytest
from test_site_build import MANIFEST, make_changelog, need_node, page

from trioforge.export import browser
from trioforge.site import build

REPO = Path(__file__).resolve().parents[2]
SPEC = REPO / "tests-e2e" / "item-creatures.spec.mjs"
BUILD = REPO / "build"


@pytest.fixture
def scratch():
    """A folder of its own under the repository's build/ (git ignores it), made for one test and removed after it: the generator writes nowhere else."""
    BUILD.mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="test-preview-catalog-", dir=BUILD))
    yield folder
    shutil.rmtree(folder, ignore_errors=True)


def test_the_copy_is_made_from_the_catalog_and_the_table_says_what_the_exporter_says_of_it(scratch):
    results, catalog = preview_catalog.make(scratch / "made")
    table = json.loads((results / "items.json").read_text(encoding="utf-8"))
    listed = {entry["key"]: entry for entry in json.loads(catalog.read_text(encoding="utf-8"))["items"]}
    assert set(listed) == {browser.record_key(record) for record in table["items"]}
    assert table["inputs"] in (results / "pal-mnk-ber" / "engine-l50.json").read_text(encoding="utf-8")
    with_creatures = [record for record in table["items"] if browser.record_key(record) in listed and "sources" in listed[browser.record_key(record)]]
    assert len(with_creatures) == len(preview_catalog.CREATURES)
    for record in with_creatures:
        source = browser._source(listed[browser.record_key(record)]["sources"])
        assert record["source"].get("mobs") == source.get("mobs") and record["source"]["drops"] == source["drops"]


def test_the_pages_of_the_first_items_that_drop_say_what_the_browser_spec_expects(scratch, tmp_path):
    need_node()
    results, catalog = preview_catalog.make(scratch / "made")
    out = tmp_path / "dist"
    build.build(results=results, out=out, noindex=True, sources_manifest=MANIFEST, rules=frozen.RULES_FILE, racials=frozen.RACIALS, changelog=make_changelog(tmp_path), catalog=catalog, without_item_catalog=False)
    table = json.loads((results / "items.json").read_text(encoding="utf-8"))
    paged = set(build.item_page_keys(table))
    first = [record for record in table["items"] if browser.record_key(record) in paged and record.get("source", {}).get("drops")][: len(preview_catalog.CREATURES)]
    expected = re.search(r"const EXPECTED = \[(.*)\];", SPEC.read_text(encoding="utf-8")).group(1)
    suffixes = re.findall(r'"([^"]*)"', expected)  # (what the e2e spec says the page of each says after its zone)
    assert len(suffixes) == len(first)
    for record, suffix in zip(first, suffixes, strict=True):
        key = browser.record_key(record)
        assert page(out, f"item/{key}/index.html").by_id("sources").text() == f"Drops in: {record['source']['drops'][0]}{suffix}", key


def test_the_generator_writes_and_deletes_nothing_but_in_a_folder_under_the_repositorys_build_directory(tmp_path, scratch):
    kept = tmp_path / "made" / "results"
    kept.mkdir(parents=True)
    (kept / "keep.txt").write_text("mine", encoding="utf-8")
    elsewhere = [tmp_path / "made", tmp_path, REPO, BUILD, REPO / "fixtures" / "site", BUILD / ".." / "fixtures", BUILD / "x" / ".." / ".." / "pipeline", Path(tmp_path.anchor)]
    for folder in elsewhere:
        with pytest.raises(ValueError, match="build"):
            preview_catalog.make(folder)
    assert (kept / "keep.txt").read_text(encoding="utf-8") == "mine"  # (the results folder it would have deleted is still there)
    assert not (tmp_path / "made" / "catalog.json").exists() and not (tmp_path / "catalog.json").exists() and not (REPO / "catalog.json").exists()
    ran = subprocess.run([sys.executable, str(REPO / "pipeline" / "tests" / "preview_catalog.py"), str(tmp_path / "made")], capture_output=True, text=True, cwd=REPO, check=False)
    assert ran.returncode != 0 and "build" in ran.stderr and (kept / "keep.txt").exists()
    folder = scratch / "inner" / "deeper"  # (a folder under build/ that does not exist yet is made)
    results, catalog = preview_catalog.make(folder)
    assert results == (folder / "results").resolve() and catalog == (folder / "catalog.json").resolve() and results.is_dir() and catalog.is_file()
