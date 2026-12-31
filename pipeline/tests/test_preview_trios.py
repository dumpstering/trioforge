"""The fixture with copies of its trio under other trios' addresses (``preview_trios.py``), which the browser tests of the trio finder are served from (``tests-e2e/finder.spec.mjs``).

It is made by a generator and not by hand: these tests hold that every copy loads as the trio it is named for, that the copies build into a site whose trio finder lists them all, that what the browser
spec reads of them is true (the trios that pass the three filters it asks for, and the swap it follows), and that the generator writes and deletes nothing but under the repository's ``build/`` folder.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

import frozen
import preview_trios
import pytest
from test_site_build import MANIFEST, make_changelog, need_node, page, read

from trioforge.capabilities import FILTERS, load, slug_of
from trioforge.site import build

REPO = Path(__file__).resolve().parents[2]
SPEC = REPO / "tests-e2e" / "finder.spec.mjs"
BUILD = REPO / "build"
SLUGS = sorted(["pal-mnk-ber", *preview_trios.TRIOS])


@pytest.fixture
def scratch():
    """A folder of its own under the repository's build/ (git ignores it), made for one test and removed after it: the generator writes nowhere else."""
    BUILD.mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="test-preview-trios-", dir=BUILD))
    yield folder
    shutil.rmtree(folder, ignore_errors=True)


def test_every_copy_loads_as_the_trio_it_is_named_for(scratch):
    results = preview_trios.make(scratch / "made")
    for slug in SLUGS:
        loaded = frozen.load_trio(results / slug)
        assert loaded.meta.slug == slug
        assert loaded.meta.trio == tuple(part.upper() for part in slug.split("-"))


def test_the_trios_are_named_in_the_order_of_the_classes_and_none_is_twice():
    assert len(set(preview_trios.TRIOS)) == len(preview_trios.TRIOS) and "pal-mnk-ber" not in preview_trios.TRIOS
    for slug in preview_trios.TRIOS:
        assert slug == slug_of(part.upper() for part in slug.split("-")), slug


def test_the_copies_build_and_the_finder_lists_them_all(scratch, tmp_path):
    need_node()
    results = preview_trios.make(scratch / "made")
    out = tmp_path / "dist"
    build.build(results=results, out=out, noindex=True, sources_manifest=MANIFEST, rules=frozen.RULES_FILE, racials=frozen.RACIALS, changelog=make_changelog(tmp_path), without_item_catalog=True)
    links = [a.get("href") for a in page(out, "trios/index.html").by_id("finder-list").find_all("a")]
    assert links == [f"/trio/{slug}/" for slug in SLUGS]
    assert [row[0] for row in json.loads(read(out, "data/trios.json"))["trios"]] == SLUGS


def test_what_the_browser_spec_reads_of_the_copies_is_true():
    """The spec asks for the trios that slow, heal and feign death, opens pal-shd-shm and follows the swap to pal-shd-nec."""
    caps = load()
    by_key = {flt.key: flt for flt in FILTERS}
    asked = [by_key["slow-60"], by_key["heal-500"], by_key["feign"]]
    wanted = [slug for slug in SLUGS if all(caps.trio_passes(flt, tuple(part.upper() for part in slug.split("-"))) for flt in asked)]
    assert "pal-shd-shm" in wanted and 1 < len(wanted) < len(SLUGS)
    swaps = caps.swaps(("PAL", "SHD", "SHM"), live=set(SLUGS))
    assert "pal-shd-nec" in [swap.slug for swap in swaps["SHM"]]
    text = SPEC.read_text(encoding="utf-8")
    assert "pal-shd-shm" in text and "pal-shd-nec" in text


def test_the_generator_writes_and_deletes_nothing_but_in_a_folder_under_the_repositorys_build_directory(tmp_path, scratch):
    kept = tmp_path / "made" / "results"
    kept.mkdir(parents=True)
    (kept / "keep.txt").write_text("mine", encoding="utf-8")
    with pytest.raises(ValueError, match="build"):
        preview_trios.make(tmp_path / "made")
    assert (kept / "keep.txt").read_text(encoding="utf-8") == "mine"
    with pytest.raises(ValueError, match="build"):
        preview_trios.make(scratch / ".." / ".." / "elsewhere")
    first = preview_trios.make(scratch / "made")
    (first / "stale.txt").write_text("old", encoding="utf-8")
    again = preview_trios.make(scratch / "made")
    assert again == first and not (again / "stale.txt").exists()
