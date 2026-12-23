"""The spoiler filter in the built pages: what the build marks, the one small file for the browser, and that no page names a new item outside what it marks.

The static pages keep every word (a search engine and a reader with no script see the page as it was), and the build marks what names or describes a new item: ``data-new="<key>"`` on the element the filter puts a
placeholder in the place of, ``data-new-also="<key>"`` on an element that is hidden and shown with it. The fixture is the small catalog of ``preview_catalog.py``, which tags some of the fixture's items as new.
"""

from __future__ import annotations

import gzip
import json
import shutil
import tempfile
from pathlib import Path

import frozen
import preview_catalog
import pytest
from site_helpers import Node, parse
from test_site_build import MANIFEST, make_changelog, need_node, run_build

from trioforge.site import build, newitems

REPO = Path(__file__).resolve().parents[2]
BUILD = REPO / "build"
NEW = set(preview_catalog.NEW)
KIT_NEW = {"w90001": "Head", "w90030": "Legs", "w90037": "Range", "w80988": "Main hand", "w80113": "Off hand"}


@pytest.fixture(scope="module")
def world():
    """The fixture made from the small catalog (a folder of its own under build/, which git ignores), built as a preview; yields (the output folder, the results, the catalog)."""
    need_node()
    BUILD.mkdir(exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="test-spoilers-", dir=BUILD))
    results, catalog = preview_catalog.make(scratch / "made")
    out = scratch / "dist"
    run_build(out, scratch, noindex=True, results=results, catalog=catalog, without_item_catalog=False)
    yield out, results, catalog
    shutil.rmtree(scratch, ignore_errors=True)


def read(out: Path, name: str) -> str:
    return (out / name).read_text(encoding="utf-8")


def names_of(results: Path) -> dict[str, str]:
    table = json.loads((results / "items.json").read_text(encoding="utf-8"))
    return {(r["key"] if r.get("key") is not None else f"w{r['id']}"): r["name"] for r in table["items"]}


#: the parts of a row of Wear this that its mark hides (the stylesheet: the rule of `data-new-row`), and what a page of a new item keeps (the section of the trios it is best for)
ROW_PARTS = ("name", "deity", "more", "source")


def hidden(node: Node) -> bool:
    """Whether the stylesheet hides this node while the filter is on and nothing is shown: it is, or is in, an element marked `data-new` or `data-new-also`; a part of a row marked `data-new-row`; or what a page of a new item
    (`data-new-page` on its main) says of the item (everything but the section of the trios it is best for)."""
    chain = (node, *node.ancestors())
    if any(n.has("data-new") or n.has("data-new-also") for n in chain):
        return True
    for index, n in enumerate(chain):
        if n.has("data-new-row") and any(m.get("data-f") in ROW_PARTS or "kit-haste" in m.classes for m in chain[:index]):
            return True
        if n.tag == "main" and n.has("data-new-page"):
            kept = any(m.tag == "section" and m.get("aria-labelledby") == "best-h" for m in chain[:index])
            return not kept and index > 0 and chain[index - 1].tag in ("dl", "section")
    return False


# ---- the file of the browser ------------------------------------------------------------------------------------------------------------------------


def test_the_file_of_new_items_is_the_sorted_keys_the_item_table_has_and_the_release(world):
    out, results, _ = world
    document = json.loads(read(out, "data/spoilers.json"))
    release = json.loads((results / "items.json").read_text(encoding="utf-8"))["data_release"]
    assert list(document) == ["v", "release", "license", "attribution", "keys"]  # (like every data file of the site: test_site_build holds the first four to the credit)
    assert document["release"] == release and document["license"] == "CC BY-SA 4.0" and document["keys"] == sorted(NEW)


def test_a_new_item_that_the_item_table_lacks_is_not_in_the_file(tmp_path):
    need_node()
    BUILD.mkdir(exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="test-spoilers-", dir=BUILD))
    try:
        results, catalog = preview_catalog.make(scratch / "made")
        document = json.loads(catalog.read_text(encoding="utf-8"))
        document["items"].append({"key": "w999", "name": "Not In The Table", "era_tags": ["Epics Era"], "categories": [], "instrument_mods": {}})
        catalog.write_text(json.dumps(document), encoding="utf-8")
        # (the table and the bundle carry the fingerprint of the catalog file: the catalog is not the one the results were made from, and the build says so)
        with pytest.raises(build.BuildError, match="catalog"):
            run_build(scratch / "dist", scratch, noindex=True, results=results, catalog=catalog, without_item_catalog=False)
        listed = {entry["key"]: entry for entry in document["items"]}
        table = json.loads((results / "items.json").read_text(encoding="utf-8"))
        found = build.new_item_keys(listed, table, build.DEFAULT_ZONE_ALIASES, catalog.parent / "quests.json")
        assert found == NEW and "w999" not in found
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def test_the_source_overrides_are_read_from_the_folder_of_the_zone_table_that_the_build_is_given_and_not_from_the_checkout(tmp_path, monkeypatch):
    """A build made against another rules folder (its zone table, beside which its hand lists are) takes its hand lists, as the catalog was made with them."""
    from trioforge.site import newitems

    rules = tmp_path / "rules"
    rules.mkdir()
    shutil.copy(build.DEFAULT_ZONE_ALIASES, rules / "zone-aliases.json")
    lists = json.loads(build.DEFAULT_HAND_LISTS.read_text(encoding="utf-8"))
    assert lists["source_overrides"]  # (the checkout's lists override a source: the folder's own do not)
    lists["source_overrides"] = []
    (rules / "hand-lists.json").write_text(json.dumps(lists), encoding="utf-8")
    asked = []

    def spy(*args, overridden, **kwargs):
        asked.append(overridden)
        return []

    monkeypatch.setattr(newitems, "new_items", spy)
    build.new_item_keys({}, {"items": []}, rules / "zone-aliases.json", build.REPO_ROOT / "derived" / "quests.json")
    build.new_item_keys({}, {"items": []}, build.DEFAULT_ZONE_ALIASES, build.REPO_ROOT / "derived" / "quests.json")
    assert asked[0] == frozenset()
    assert asked[1] == frozenset(entry["key"] if isinstance(entry, dict) else entry for entry in json.loads(build.DEFAULT_HAND_LISTS.read_text(encoding="utf-8"))["source_overrides"])


def test_a_build_given_another_rules_file_reads_the_zone_table_and_the_hand_lists_beside_it_and_falls_back_to_the_checkouts(tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    (other / "rules.json").write_text("{}", encoding="utf-8")
    assert build.rule_files(other / "rules.json", None) == (build.DEFAULT_ZONE_ALIASES, build.DEFAULT_HAND_LISTS)  # (the folder has neither file: the checkout's)
    (other / "zone-aliases.json").write_text("{}", encoding="utf-8")
    (other / "hand-lists.json").write_text("{}", encoding="utf-8")
    assert build.rule_files(other / "rules.json", None) == (other / "zone-aliases.json", other / "hand-lists.json")  # (--rules: both come from its folder)
    assert build.rule_files(None, None) == (build.DEFAULT_ZONE_ALIASES, build.DEFAULT_HAND_LISTS)
    alone = tmp_path / "alone"
    alone.mkdir()
    (alone / "custom-aliases.json").write_text("{}", encoding="utf-8")
    assert build.rule_files(None, alone / "custom-aliases.json") == (alone / "custom-aliases.json", build.DEFAULT_HAND_LISTS)  # (a zone table by itself: no hand lists beside it, the checkout's)
    (alone / "hand-lists.json").write_text("{}", encoding="utf-8")
    assert build.rule_files(None, alone / "custom-aliases.json") == (alone / "custom-aliases.json", alone / "hand-lists.json")
    assert build.rule_files(other / "rules.json", alone / "custom-aliases.json") == (alone / "custom-aliases.json", other / "hand-lists.json")  # (a zone table that is asked for, and the hand lists of the rules)


def test_a_zone_table_by_itself_with_no_hand_lists_beside_it_still_works_for_the_spoiler_filter(tmp_path, monkeypatch):
    from trioforge.site import newitems

    alone = tmp_path / "alone"
    alone.mkdir()
    shutil.copy(build.DEFAULT_ZONE_ALIASES, alone / "custom-aliases.json")
    asked = []
    monkeypatch.setattr(newitems, "new_items", lambda *args, overridden, **kwargs: asked.append(overridden) or [])
    build.new_item_keys({}, {"items": []}, alone / "custom-aliases.json", build.REPO_ROOT / "derived" / "quests.json")
    assert asked[0] == frozenset(entry["key"] for entry in json.loads(build.DEFAULT_HAND_LISTS.read_text(encoding="utf-8"))["source_overrides"])  # (the checkout's lists, as before)


def test_the_file_is_one_of_the_files_of_a_site_and_inside_its_budget(world):
    out, _, _ = world
    text = read(out, "data/spoilers.json")
    assert len(text.encode()) <= build.LIMITS["spoilers"] and len(gzip.compress(text.encode())) <= build.LIMITS["spoilers_gzip"]
    written = sorted(str(p.relative_to(out)).replace("\\", "/") for p in out.rglob("*") if p.is_file())
    assert "data/spoilers.json" in written
    assert "data/spoilers.json" in build.site_files([], assets=["assets/x.js"])


def test_a_build_without_the_item_catalog_has_no_new_item_and_marks_nothing(tmp_path):
    need_node()
    out = tmp_path / "dist"
    run_build(out, tmp_path, noindex=True)  # (the conftest builds the fixture without the item catalog)
    assert json.loads(read(out, "data/spoilers.json"))["keys"] == []
    for name in ("trio/pal-mnk-ber/index.html", "sources/index.html", "item/w90001/index.html"):
        assert "data-new" not in read(out, name)


def test_a_quest_table_that_is_not_there_or_not_one_stops_the_build_and_a_catalog_with_none_beside_it_takes_the_checkouts(tmp_path):
    need_node()
    BUILD.mkdir(exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="test-spoilers-", dir=BUILD))
    try:
        results, catalog = preview_catalog.make(scratch / "made")
        table = json.loads((results / "items.json").read_text(encoding="utf-8"))
        listed = {entry["key"]: entry for entry in json.loads(catalog.read_text(encoding="utf-8"))["items"]}
        with pytest.raises(build.BuildError, match="missing-quests.json"):
            build.new_item_keys(listed, table, build.DEFAULT_ZONE_ALIASES, scratch / "missing-quests.json")  # (a quest table that is not there: the set would lose the items a quest gives)
        (scratch / "not-quests.json").write_text("[]", encoding="utf-8")
        with pytest.raises(build.BuildError, match="not-quests.json"):
            build.new_item_keys(listed, table, build.DEFAULT_ZONE_ALIASES, scratch / "not-quests.json")
        (catalog.parent / "quests.json").unlink()  # (no table beside the catalog: the checkout's, as a build of a catalog made elsewhere has)
        run_build(scratch / "dist", scratch, noindex=True, results=results, catalog=catalog, without_item_catalog=False)
        assert json.loads((scratch / "dist" / "data" / "spoilers.json").read_text(encoding="utf-8"))["keys"] == sorted(NEW)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


# ---- what is marked ---------------------------------------------------------------------------------------------------------------------------------


def test_the_rows_of_new_items_are_marked_once_and_the_others_are_not(world):
    out, _, _ = world
    html = parse(read(out, "trio/pal-mnk-ber/index.html"))
    seen = {}
    for row in html.by_id("kit-body").find_all("tr"):
        slot = row.find("th").text()
        if slot in KIT_NEW.values():
            key = next(k for k, v in KIT_NEW.items() if v == slot)
            seen[slot] = key
            assert row.get("data-new-row") == key, slot
            marks = [n for n in row.iter() if n.has("data-new") or n.has("data-new-also")]
            assert [n.get("data-f") for n in marks] in ([], ["why"]), slot  # (nothing but the why line has a mark of its own: the row's mark hides the name, deity, source, stats and haste)
            for part in ROW_PARTS:
                assert hidden(row.find(data_f=part)), (slot, part)
            for part in ("tier", "arrival", "reach"):
                assert not hidden(row.find(data_f=part)), (slot, part)  # (the tier stays: only the item is hidden)
            assert not hidden(row.find("th"))
        else:
            assert not row.has("data-new-row"), slot
            # (the only thing of a row of another item that is marked is its why line, when it names a new item as the next best)
            assert [n.get("data-f") for n in row.iter() if n.has("data-new") or n.has("data-new-also")] in ([], ["why"]), slot
    assert seen == {v: k for k, v in KIT_NEW.items()}


def test_the_why_line_that_names_a_new_item_as_the_next_best_is_marked_with_its_key(world):
    out, results, _ = world
    html = parse(read(out, "trio/pal-mnk-ber/index.html"))
    names = names_of(results)
    marked_lines = 0
    for row in html.by_id("kit-body").find_all("tr"):
        why = row.find_all(data_f="why")
        if not why:
            continue
        text = why[0].text()
        want = set((row.get("data-new-row") or "").split()) | {key for key in NEW if names[key] in text.split("Next best:")[-1]}
        assert set((why[0].get("data-new") or "").split()) == want, text
        marked_lines += bool(want)
    assert marked_lines >= len(KIT_NEW) and any("Next best" in n.text() and n.has("data-new") and not n.parent.parent.parent.has("data-new-row") for n in html.find_all(data_f="why"))


def test_the_hands_the_range_and_the_other_setups_are_marked(world):
    out, _, _ = world
    html = parse(read(out, "trio/pal-mnk-ber/index.html"))
    assert html.find(data_f="w-main").get("data-new") == "w80988"
    assert html.find(data_f="w-off").get("data-new") == "w80113"
    for line in html.by_id("w-others").find_all("li"):
        named = line.text()
        keys = set((line.get("data-new") or "").split())
        assert keys == {key for key in NEW if names_of_fixture()[key] in named}, named


def names_of_fixture() -> dict[str, str]:
    return names_of(REPO / "fixtures" / "site" / "results")


def test_the_runner_ups_and_the_robust_list_are_marked_by_the_item_each_names(world):
    out, _, _ = world
    html = parse(read(out, "trio/pal-mnk-ber/index.html"))
    names = names_of_fixture()
    lines = html.by_id("runnerups-body").find_all("li")
    assert lines
    for li in lines:
        text = li.text()
        want = {key for key in NEW if names[key] in text}
        assert set((li.get("data-new") or "").split()) == want, text
    assert any(li.has("data-new") for li in lines)
    for li in html.by_id("robust-list").find_all("li"):
        assert set((li.get("data-new") or "").split()) == {key for key in NEW if names[key] in li.text()}


def test_the_page_of_a_new_item_hides_its_name_stats_sources_and_credit_and_the_page_of_another_does_not(world):
    out, _, _ = world
    html = parse(read(out, "item/w90001/index.html"))
    main = html.find("main")
    assert main.get("data-new-page") == "w90001"
    h1 = html.find("h1")
    assert [n.get("data-new") for n in h1.find_all("span") if n.has("data-new")] == ["w90001"]
    assert "Helm of the Stoneward" in h1.text() and "Helm of the Stoneward" in html.find("title").text()  # (the page has every word: the filter hides, the build does not)
    assert "data-new-also" not in read(out, "item/w90001/index.html")
    # what the stylesheet hides under the mark of the page: the facts and every section but the one of the trios the item is best for
    top = [n for n in main.children if isinstance(n, Node)]
    head = lambda n: (n.find_all("h2") or [n])[0]  # noqa: E731  (the section of the sentence about the kits has no heading: it is its own mark)
    assert [n.tag for n in top if hidden(head(n) if n.tag == "section" else n)] != []
    kept = [n for n in top if n.tag == "section" and not hidden(head(n))]
    assert [n.find("h2").get("id") for n in kept] == ["best-h"]
    assert all(hidden(n) for n in top if n.tag == "dl")
    assert {"stats-h", "sources-h"} <= {n.find("h2").get("id") for n in top if n.tag == "section" and n.find_all("h2") and hidden(n.find("h2"))}
    assert [n.get("id") for n in top if n.tag == "section" and not n.find_all("h2")] == ["verdict"] and hidden(main.by_id("verdict"))  # (the sentence about the kits names the item's kits: hidden with the rest)
    other = parse(read(out, "item/w80631/index.html"))
    assert "data-new" not in read(out, "item/w80631/index.html") and not other.find("main").has("data-new-page")


def test_the_sources_page_marks_the_rows_of_new_items(world):
    out, results, _ = world
    html = parse(read(out, "sources/index.html"))
    rows = html.by_id("revisions").find_all("tr")[1:]
    keys = {r.find("code").text(): r for r in rows}
    assert {key for key, row in keys.items() if row.has("data-new")} == NEW & set(keys)
    assert all(row.get("data-new") == key for key, row in keys.items() if row.has("data-new"))


def test_no_page_names_a_new_item_outside_what_it_marks(world):
    """Every text and every attribute of every page of the build that holds the name of a new item is in an element that the filter hides (or is the head of the page, which no one reads as the page)."""
    out, results, _ = world
    names = {key: name for key, name in names_of(results).items() if key in NEW}
    pages = sorted(p for p in out.rglob("*.html"))
    assert len(pages) > 5
    found = 0
    problems = []
    for path in pages:
        html = parse(path.read_text(encoding="utf-8"))
        body = next((n for n in html.iter() if n.tag == "body"), None)
        if body is None:
            continue
        for node in body.iter():
            texts = [c for c in node.children if isinstance(c, str)]
            values = [v for v in node.attrs.values() if isinstance(v, str)]
            for key, name in names.items():
                if any(name in t for t in texts) or any(name in v for v in values):
                    found += 1
                    if not hidden(node):
                        problems.append(f"{path.relative_to(out)}: {name!r} in <{node.tag}> {node.attrs}")
    assert found > 20
    assert not problems, problems[:5]


def test_the_description_of_a_trio_page_names_no_new_item(world):
    """The description is in the head, which a search engine shows beside the address: the page of an item may name its item there (it is the item's own page), a trio page never names one."""
    out, results, _ = world
    names = {name for key, name in names_of(results).items() if key in NEW}
    checked = 0
    for path in sorted(out.rglob("*.html")):
        html = parse(path.read_text(encoding="utf-8"))
        main = next((n for n in html.iter() if n.tag == "main"), None)
        if main is None or main.get("data-page") != "trio":
            continue
        description = next(n for n in html.iter() if n.tag == "meta" and n.get("name") == "description").get("content")
        checked += 1
        assert description and len(description) <= 240
        assert not [name for name in names if name in description], (path.relative_to(out), description)
    assert checked >= 1
    # (the default kit of the fixture has new items in the places the description reads, so the test is not a test of nothing)
    assert any(KIT_NEW.get(key) in ("Main hand", "Head") for key in NEW)


def test_the_tags_of_a_card_name_no_new_item_on_any_page_but_the_page_of_that_item_and_a_trio_description_is_one_short_text(world):
    """A card is read by a program that shows it in a chat, and no switch of a visitor reaches it: what the tags say (the title, the description) never names a new item, except on the page of that item, whose own name is its title."""
    out, results, _ = world
    names = {key: name for key, name in names_of(results).items() if key in NEW}
    checked = trios = 0
    for path in sorted(out.rglob("*.html")):
        html = parse(path.read_text(encoding="utf-8"))
        main = next((n for n in html.iter() if n.tag == "main"), None)
        if main is None:
            continue
        tags = {n.get("property") or n.get("name"): n.get("content") for n in html.iter() if n.tag == "meta" and (n.get("property") or n.get("name") or "").startswith(("og:", "twitter:"))}
        if not tags:
            continue
        checked += 1
        own = {name for key, name in names.items() if main.get("data-page") == "item" and path.parent.name == key}
        said = " ".join(tags.get(key) or "" for key in ("og:title", "og:description", "twitter:title", "twitter:description"))
        assert not [name for name in names.values() if name in said and name not in own], (path.relative_to(out), said)
        if main.get("data-page") == "trio":
            trios += 1
            assert len(tags["og:description"]) <= 160 and tags["og:description"] == next(n for n in html.iter() if n.tag == "meta" and n.get("name") == "description").get("content")
    assert checked > 5 and trios >= 1


def test_no_page_has_the_switch_in_its_markup_the_page_script_makes_it(world):
    out, _, _ = world
    for path in sorted(out.rglob("*.html")):
        text = path.read_text(encoding="utf-8")
        assert "spoil-control" not in text and "spoil-toggle" not in text, path.name  # (so a page with no script has nothing of it, and the baked part of a page is as it was)


def test_a_page_with_new_items_stays_inside_its_budgets_and_the_largest_pages_are_reported(world):
    out, _, _ = world
    for name in ("trio/pal-mnk-ber/index.html", "item/w90001/index.html"):
        raw = (out / name).read_bytes()
        limit = build.LIMITS["trio_html"] if name.startswith("trio") else build.LIMITS["item_html"]
        assert len(raw) < limit
    assert len(gzip.compress((out / "item/w90001/index.html").read_bytes())) < build.LIMITS["item_html_gzip"]


def test_the_definition_is_read_from_the_site_layer_and_not_from_a_fixture():
    source = (REPO / "pipeline" / "trioforge" / "site" / "newitems.py").read_text(encoding="utf-8") + (REPO / "pipeline" / "trioforge" / "site" / "build.py").read_text(encoding="utf-8")
    assert "held-zones" not in source and "fixtures" not in source.split("def new_item_keys")[1].split("def race_page_rows")[0]
    assert newitems.DEFINITION_FILE.parent.name == "site"
