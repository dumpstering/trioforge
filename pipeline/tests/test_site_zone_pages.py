"""The pages of the zones and what an item page says of the published best kits, as the build writes them.

A zone page lists what comes from the zone (the items that have a page), by creature, vendor, quest and foraging, the ones that published best kits wear first; the index lists the zones; the page of an item says in one sentence
whether kits wear it, and the files that the pages read when the visitor asks (``data/item/<key>.json``, ``data/<trio>/marks.json``) say what the sentence says. The fixture is the synthetic trio of the other site tests (its item
table keeps up to three zones of each kind, which a build without the item catalog reads), and the small catalog of ``preview_catalog.py`` (who drops the first items, and which items are new).
"""

from __future__ import annotations

import gzip
import json
import re
import shutil
import tempfile
from pathlib import Path
from types import SimpleNamespace

import frozen
import preview_catalog
import pytest
from site_helpers import parse
from test_site_build import need_node, page, read, run_build
from test_site_home import stub_page
from test_site_zones import catalog_item

from trioforge.classes import CLASS_CODES
from trioforge.data import evidence
from trioforge.site import build, data, reverse, view, zones
from trioforge.site.slugs import creature_anchor, zone_slug

REPO = Path(__file__).resolve().parents[2]
STATIC = REPO / "pipeline" / "trioforge" / "site" / "static"
RESULTS = REPO / "fixtures" / "site" / "results"
BUILD = REPO / "build"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """The fixture, built as the release is (indexable): the pages, the item table and the index of the kits made again from the results."""
    need_node()
    tmp = tmp_path_factory.mktemp("zone-pages")
    out = tmp / "dist"
    summary = run_build(out, tmp)
    table = json.loads((RESULTS / "items.json").read_text(encoding="utf-8"))
    index = reverse.build_index([frozen.load_trio(RESULTS / "pal-mnk-ber")])
    return out, summary, table, index


@pytest.fixture(scope="module")
def world():
    """The fixture made from the small catalog (it names who drops the first items, and tags some items as new), built as a preview."""
    need_node()
    BUILD.mkdir(exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="test-zones-", dir=BUILD))
    results, catalog = preview_catalog.make(scratch / "made")
    out = scratch / "dist"
    run_build(out, scratch, noindex=True, results=results, catalog=catalog, without_item_catalog=False)
    table = json.loads((results / "items.json").read_text(encoding="utf-8"))
    yield out, table, results
    shutil.rmtree(scratch, ignore_errors=True)


def key_of(record):
    return record["key"] if record.get("key") is not None else f"w{record['id']}"


def item_zones(table):
    """The zones of the item table's own summary, by zone, with the keys of the items that have a page and drop, are sold, are foraged or start a quest there: the fixture has no quest zones."""
    paged = set(build.item_page_keys(table))
    found: dict[str, set[str]] = {}
    for record in table["items"]:
        if key_of(record) not in paged:
            continue
        source = record.get("source") or {}
        for kind in ("drops", "sold", "forage"):
            for zone in source.get(kind) or ():
                found.setdefault(zone, set()).add(key_of(record))
    return found


def zone_names(out):
    return sorted(path.parent.name for path in (out / "zone").glob("*/index.html"))


def item_rows(main):
    """The rows of the lists of items of a zone page (not the list of its marks)."""
    return [li for ul in main.find_all("ul", cls="zone-items") for li in ul.find_all("li")]


# ---- the pages of the zones -------------------------------------------------------------------------------------------------------------------------


def test_every_zone_that_is_a_source_of_an_item_with_a_page_has_a_page_at_its_slug_and_no_other_zone_has_one(built):
    out, _, table, _ = built
    wanted = {zone_slug(zone) for zone in item_zones(table)}
    assert zone_names(out) == sorted(wanted) and len(wanted) >= 6
    assert (out / "zones" / "index.html").is_file()


def test_a_zone_page_lists_the_items_that_come_from_it_each_linked_to_its_page_with_its_places_and_classes(built):
    out, _, table, _ = built
    names = {key_of(r): r["name"] for r in table["items"]}
    for zone, keys in item_zones(table).items():
        main = page(out, f"zone/{zone_slug(zone)}/index.html").find("main")
        assert main.get("data-page") == "zone" and main.get("data-kits-release") == json.loads((RESULTS / "items.json").read_text(encoding="utf-8"))["data_release"]
        assert main.find("h1").text() == zone
        listed = {re.fullmatch(r"/item/([^/]+)/", li.find("a").get("href")).group(1): li.find("a").text() for li in item_rows(main)}
        assert set(listed) == keys, zone
        assert all(listed[key] == names[key] for key in keys)
        for row in item_rows(main):
            assert row.find("span", cls="meta").text().count("·") == 1  # (the places, then the classes)
        for key in keys:
            assert (out / "item" / key / "index.html").is_file()  # (every link goes to a page that exists)


def test_the_items_of_a_zone_are_in_the_order_of_how_many_published_best_kits_wear_them_and_the_number_is_the_one_of_the_item_file(built):
    out, _, table, index = built
    for zone in item_zones(table):
        main = page(out, f"zone/{zone_slug(zone)}/index.html").find("main")
        for ul in main.find_all("ul", cls="zone-items"):
            worn = []
            for li in ul.find_all("li"):
                key = re.fullmatch(r"/item/([^/]+)/", li.find("a").get("href")).group(1)
                text = li.find_all("span", cls="worn")
                said = int(re.fullmatch(r"worn in ([0-9,]+) published best kits?", text[0].text()).group(1).replace(",", "")) if text else 0
                assert said == index.of(key).worn_count(), (zone, key)
                worn.append(said)
            assert worn == sorted(worn, reverse=True), zone
    assert any(index.of(key).worn_count() for keys in item_zones(table).values() for key in keys)  # (the fixture has items that kits wear: the checks above are not empty)


def test_a_zone_page_says_how_many_of_its_items_are_in_a_published_best_kit(built):
    out, _, table, index = built
    for zone, keys in item_zones(table).items():
        kit = sum(1 for key in keys if index.of(key).worn_count())
        said = page(out, f"zone/{zone_slug(zone)}/index.html").by_id("zone-count").text()
        assert said == zones._count_text(kit, len(keys)), zone


def test_only_a_row_that_some_kit_names_has_a_place_for_the_mark_of_a_trio(built):
    out, _, table, index = built
    for zone in item_zones(table):
        for li in item_rows(page(out, f"zone/{zone_slug(zone)}/index.html").find("main")):
            key = re.fullmatch(r"/item/([^/]+)/", li.find("a").get("href")).group(1)
            named = bool(index.of(key).worn or index.of(key).runner)
            assert bool(li.find_all("span", cls="mine")) == named, (zone, key)


def test_the_control_for_my_trio_is_in_the_markup_switched_off_with_the_sixteen_classes_in_each_choice(built):
    out, *_ = built
    main = page(out, f"zone/{zone_names(out)[0]}/index.html").find("main")
    selects = main.find("section", id_="mine").find_all("select")
    assert [s.get("id") for s in selects] == ["mine-c1", "mine-c2", "mine-c3"] and all(s.has("disabled") for s in selects)
    assert [len(s.find_all("option")) for s in selects] == [17, 17, 17]
    assert [o.get("value") for o in selects[0].find_all("option")][1:] == list(CLASS_CODES)
    assert main.by_id("mine-clear").has("disabled")
    status = main.by_id("mine-status")
    assert status.get("role") == "status" and status.get("aria-live") == "polite"
    assert "This needs scripts" in main.by_id("mine-note").text()


def test_a_zone_page_names_only_what_every_page_loads_and_is_within_its_budget(built):
    out, summary, *_ = built
    first = {"/" + name for name in re.findall(r'(?:href|src)="/(assets/[^"]+)"', read(out, "index.html"))}
    for name in zone_names(out):
        text = read(out, f"zone/{name}/index.html")
        assert {"/" + n for n in re.findall(r'(?:href|src)="/(assets/[^"]+)"', text)} == first
        assert len(re.findall(r"<script\b", text)) == 2 and "style=" not in text and " onclick=" not in text
        assert len(text.encode()) <= build.LIMITS["zone_html"] and len(gzip.compress(text.encode())) <= build.LIMITS["zone_html_gzip"]
    assert summary.sizes["zone_pages"] == len(zone_names(out)) and 0 < summary.sizes["largest_zone"] <= build.LIMITS["zone_html"]


def test_the_ids_of_a_zone_page_are_each_there_once_and_the_creatures_have_their_anchors(world):
    out, table, results = world
    seen_anchor = False
    for path in (out / "zone").glob("*/index.html"):
        main = parse(path.read_text(encoding="utf-8")).find("main")
        ids = [node.get("id") for node in main.iter() if node.get("id")]
        assert len(ids) == len(set(ids)), path
        for heading in main.find_all("h3"):
            anchor = heading.get("id")
            if anchor.startswith("c-"):
                seen_anchor = True
                assert anchor == creature_anchor(heading.text())
    assert seen_anchor


def test_the_page_of_an_item_that_drops_from_creatures_links_each_zone_and_creature_to_its_page(world):
    out, table, results = world
    paged = set(build.item_page_keys(table))
    found = False
    for key in sorted(paged):
        for a in page(out, f"item/{key}/index.html").by_id("sources").find_all("a"):
            href = a.get("href")
            assert href.startswith("/zone/")
            slug, _, anchor = href[len("/zone/") :].partition("/")
            assert (out / "zone" / slug / "index.html").is_file()
            if anchor.startswith("#c-"):
                found = True
                zone_page = page(out, f"zone/{slug}/index.html")
                assert zone_page.by_id(anchor[1:]).text() == a.text()  # (the anchor is the heading of that creature on that page)
    assert found


# ---- the index of the zones --------------------------------------------------------------------------------------------------------------------------


def test_the_index_links_every_zone_page_once_in_the_raid_zones_or_the_others_and_leads_with_where_the_best_kits_come_from(built):
    out, _, table, _ = built
    main = page(out, "zones/index.html").find("main")
    assert main.get("data-page") == "zones" and main.find("h1").text() == "Zones"
    sections = {section.get("id"): section for section in main.find_all("section")}
    assert list(sections) == ["top-zones", "raid-zones", "other-zones"] or list(sections) == ["raid-zones", "other-zones"]
    grouped = [a.get("href") for key in ("raid-zones", "other-zones") if key in sections for a in sections[key].find_all("a") if a.get("href").startswith("/zone/")]
    assert sorted(grouped) == sorted(f"/zone/{name}/" for name in zone_names(out))  # (each page once: a zone is raid or not)
    raid = [a.text() for a in sections["raid-zones"].find_all("a") if a.get("href").startswith("/zone/")] if "raid-zones" in sections else []
    assert all(name.startswith("Plane of") or name in ("Nagafen's Lair", "Veeshan's Peak") for name in raid)  # (the zones of the rules' list that the fixture names, and the planes)
    if "top-zones" in sections:
        counts = [int(re.search(r"([0-9,]+) in a published best kit", li.text()).group(1).replace(",", "")) for li in sections["top-zones"].find_all("li")]
        assert counts == sorted(counts, reverse=True)


def test_the_menu_of_every_kind_of_page_has_zones_and_marks_it_where_the_page_is_the_index(built):
    out, _, table, _ = built
    some_zone = f"zone/{zone_names(out)[0]}/index.html"
    for name in ("index.html", "about/index.html", "trio/pal-mnk-ber/index.html", "item/w90001/index.html", some_zone, "zones/index.html", "404.html"):
        links = [a for a in page(out, name).find("nav").find_all("a")]
        assert [a.text() for a in links] == ["Trios", "Zones", "About", "Changelog"], name
        current = [a.text() for a in links if a.has("aria-current")]
        assert current == (["Zones"] if name == "zones/index.html" else ["Trios"] if name == "index.html" else ["About"] if name == "about/index.html" else []), name


def test_the_sitemap_has_the_index_and_every_zone_page(built):
    out, *_ = built
    text = read(out, "sitemap.xml")
    assert "<loc>https://trioforge.app/zones/</loc>" in text
    assert sorted(re.findall(r"<loc>https://trioforge\.app/zone/([^/]+)/</loc>", text)) == zone_names(out)


# ---- the page of an item -----------------------------------------------------------------------------------------------------------------------------


def test_the_sentence_at_the_top_of_an_item_page_is_the_one_the_index_of_the_kits_makes_and_comes_before_everything_but_the_name(built):
    out, _, table, index = built
    for key in build.item_page_keys(table):
        main = page(out, f"item/{key}/index.html").find("main")
        children = [child for child in main.children if hasattr(child, "tag") and not (child.tag == "span" and "art" in child.classes)]  # (the festive figures of the weeks, the ogres, come before the name and are no part of the page's words)
        assert [child.tag for child in children[:3]] == ["h1", "section", "dl"], key
        assert children[1].get("id") == "verdict"
        assert children[1].find("p").text() == reverse.verdict(index.of(key), index, view.ROLE_LABELS), key


def test_the_two_tables_under_the_sentence_count_the_kits_by_build_and_tier_as_the_item_file_does(built):
    out, _, table, index = built
    with_kits = [key for key in build.item_page_keys(table) if index.of(key).worn or index.of(key).runner]
    assert with_kits and len(with_kits) < len(build.item_page_keys(table)) + 1
    for key in with_kits:
        main = page(out, f"item/{key}/index.html").find("main")
        section = main.by_id("use")
        use = index.of(key)
        for ident, cells in (("use-worn", use.worn), ("use-runner", use.runner)):
            tables = section.find_all("table", id_=ident)
            if not cells:
                assert not tables
                continue
            (found,) = tables
            heads = [th.text() for th in found.find("thead").find_all("th")]
            assert heads == ["Build", *[f"+{tier}" for tier in index.tiers]]
            rows = {row.find("th").text(): [int(td.text().replace(",", "")) for td in row.find_all("td")] for row in found.find("tbody").find_all("tr")}
            for role in index.roles:
                label = view.ROLE_LABELS[role]
                expected = [len(cells.get((role, tier), ())) for tier in index.tiers]
                if any(expected):
                    assert rows[label] == expected
                else:
                    assert label not in rows
        details = section.by_id("use-more")
        assert details.get("data-src") == f"/data/item/{key}.json" and (out / "data" / "item" / f"{key}.json").is_file()


def test_each_table_of_counts_has_a_visible_caption_that_says_what_it_counts_and_the_section_is_named_for_the_kits(built):
    """The two tables have the same headers: without a caption that can be seen, the counts of the runner-ups read as kits that wear the item."""
    out, _, table, index = built
    with_kits = [key for key in build.item_page_keys(table) if index.of(key).worn or index.of(key).runner]
    seen = set()
    for key in with_kits:
        section = page(out, f"item/{key}/index.html").find("main").by_id("use")
        assert section.find("h2").text() == "In the published best kits"
        note = section.find("p", cls="note").text().lower()
        assert not re.search(r"\b(\w+) \1\b", note), "no word is said twice in a row"
        assert "can be ahead of the best choice" in note  # (an item that needs a deity: said once, where the counts are)
        for ident, words in (("use-worn", "Number of kits that wear it, by build and tier"), ("use-runner", "Number of kits that have it as a runner-up and do not wear it, by build and tier")):
            for found in section.find_all("table", id_=ident):
                caption = found.find("caption")
                assert caption.text() == words and "sr-only" not in caption.classes, (key, ident)
                seen.add(ident)
    assert seen == {"use-worn", "use-runner"}, "the fixture has an item of each kind"


def test_the_detail_of_the_trios_has_a_status_line_of_its_own_a_list_that_is_in_no_live_region_and_a_word_for_a_browser_with_no_script(built):
    out, _, table, index = built
    for key in [key for key in build.item_page_keys(table) if index.of(key).worn or index.of(key).runner]:
        details = page(out, f"item/{key}/index.html").find("main").by_id("use-more")
        status = details.by_id("use-status")
        assert status.tag == "p" and status.get("role") == "status" and status.text() == ""
        body = details.by_id("use-body")
        assert not [node for node in (body, *body.iter(), *body.ancestors()) if node.has("aria-live") or node.get("role") in ("status", "alert", "log")]
        assert "needs scripts" in body.find("noscript").text()  # (shown by a browser that runs none: the detail does not open to nothing)


def test_a_mark_of_my_trio_wraps_and_is_never_cut_and_two_lines_are_kept_for_it_on_a_phone():
    css = (STATIC / "site.css").read_text(encoding="utf-8")
    rules = re.findall(r"([^{}]*\.mine[^{}]*)\{([^{}]*)\}", css)
    assert rules
    for selector, body in rules:
        assert "nowrap" not in body and "ellipsis" not in body and "overflow: hidden" not in body, f"a mark is cut: {selector.strip()}"
    assert re.search(r"@media \(max-width: 40rem\)\s*\{[^@]*?\.mine[^{}]*\{[^{}]*min-height: 2\.7em", css)


def test_the_page_of_an_item_that_no_kit_names_says_so_and_has_no_detail_and_no_file(built):
    out, _, table, index = built
    quiet = [key for key in build.item_page_keys(table) if not (index.of(key).worn or index.of(key).runner)]
    files = sorted(path.stem for path in (out / "data" / "item").glob("*.json"))
    assert files == sorted(set(build.item_page_keys(table)) - set(quiet))
    for key in quiet:
        main = page(out, f"item/{key}/index.html").find("main")
        assert main.by_id("verdict").text() == "No published kit wears this, and it is not a close second anywhere."
        assert not main.find_all("section", id_="use")


def test_the_page_of_an_item_has_the_link_to_find_an_upgrade_from_it_and_each_zone_of_its_sources_is_linked(built):
    out, _, table, _ = built
    for record in table["items"]:
        key = key_of(record)
        if key not in set(build.item_page_keys(table)):
            continue
        main = page(out, f"item/{key}/index.html").find("main")
        assert main.by_id("upgrade").find("a").get("href") == "/#picker" and main.by_id("upgrade").find("a").text() == "Find an upgrade from this"
        for kind in ("drops", "sold", "forage"):
            for zone_name in (record.get("source") or {}).get(kind) or ():
                assert main.by_id("sources").find("a", href=f"/zone/{zone_slug(zone_name)}/"), (key, zone_name)


def test_an_item_page_without_the_catalog_says_the_same_words_of_its_sources_as_it_always_did(built):
    """A build without the item catalog has the summary of the item table, and the lines of the sources are made of the same words (the zones are links now)."""
    out, _, table, _ = built
    for record in table["items"]:
        key = key_of(record)
        if key not in set(build.item_page_keys(table)):
            continue
        text = page(out, f"item/{key}/index.html").by_id("sources").text() if (record.get("source")) else ""
        expected = " ".join(f"{line.label}: {line.text}" for line in view._sources(record.get("source"), None))
        assert text == expected, key


# ---- the files ---------------------------------------------------------------------------------------------------------------------------------------


def test_the_file_of_each_trio_and_of_each_item_that_kits_name_is_written_with_the_release_and_within_its_budget(built):
    out, summary, table, index = built
    release = table["data_release"]
    document = json.loads(read(out, "data/pal-mnk-ber/marks.json"))
    assert document["release"] == release and document["trio"] == "pal-mnk-ber" and document["tiers"] == [0, 4, 10]
    credit = data_credit(document)
    assert read(out, "data/pal-mnk-ber/marks.json") == reverse.trio_marks_json("pal-mnk-ber", index, credit)
    for path in sorted((out / "data" / "item").glob("*.json")):
        text = path.read_text(encoding="utf-8")
        assert text == reverse.item_use_json(path.stem, index.of(path.stem), index, credit)
        assert len(text.encode()) <= build.LIMITS["item_use"] and len(gzip.compress(text.encode())) <= build.LIMITS["item_use_gzip"]
    assert summary.sizes["item_use_files"] == len(list((out / "data" / "item").glob("*.json"))) and summary.sizes["marks_files"] == 1


def data_credit(document):
    return data.Credit(document["release"], document["license"], document["attribution"])


# ---- the spoiler filter on the pages of zones and items --------------------------------------------------------------------------------------------


def test_the_list_of_the_zone_pages_is_a_sorted_array_of_the_addresses_of_the_pages_the_build_made_and_no_page_or_script_names_it(built):
    out, _, table, _ = built
    raw = (out / "data" / build.ZONE_PAGES_NAME).read_bytes()
    listed = json.loads(raw)
    assert isinstance(listed, list) and raw == json.dumps(listed, separators=(",", ":")).encode("ascii")  # (an array and nothing else: no version, no licence, no wrapper)
    made = sorted(page.parent.name for page in (out / "zone").glob("*/index.html"))
    assert listed == made and listed == sorted(set(listed)) and listed  # (the set of the pages the build wrote, once each, in order)
    assert set(listed) == {zone_slug(zone) for zone in item_zones(table)}  # (the pages that the items' places call for)
    assert f"data/{build.ZONE_PAGES_NAME}" in build.site_files([], assets=["assets/site-AAAAAAAA.css"], zone_pages=listed)
    # it is for code that comes later: no page of the build, no script, no style and no header names it, so that nothing loads it at first
    for path in sorted(out.rglob("*")):
        if path.is_file() and (path.suffix in {".html", ".js", ".css", ".xml", ".txt"} or path.name == "_headers"):
            assert build.ZONE_PAGES_NAME not in path.read_text(encoding="utf-8"), path.relative_to(out)


def test_the_list_of_the_zone_pages_of_a_build_that_has_none_is_an_empty_array_and_a_zone_is_listed_once():
    assert build.zone_pages_json([]) == b"[]"
    assert build.zone_pages_json(["b", "a", "b", "c-d"]) == b'["a","b","c-d"]'


def test_a_new_item_on_a_zone_page_is_marked_for_the_filter_and_an_old_one_is_not(world):
    out, table, results = world
    new = set(preview_catalog.NEW)
    marked = set()
    for path in (out / "zone").glob("*/index.html"):
        for li in item_rows(parse(path.read_text(encoding="utf-8")).find("main")):
            key = re.fullmatch(r"/item/([^/]+)/", li.find("a").get("href")).group(1)
            assert (li.get("data-new") == key) == (key in new), (path.parent.name, key)
            if li.has("data-new"):
                marked.add(key)
    assert marked and marked <= new


def test_the_page_of_a_new_item_hides_its_sentence_and_its_tables_with_the_rest_of_what_it_says(world):
    out, table, results = world
    key = sorted(preview_catalog.NEW)[0]
    main = page(out, f"item/{key}/index.html").find("main")
    assert main.get("data-new-page") == key
    verdict = main.by_id("verdict")
    assert verdict.tag == "section" and verdict.parent is main  # (a section that is a child of the main: the stylesheet hides what the page says of a new item there)
    assert main.by_id("sources").parent.parent is main


# ---- what the zone pages say of a new item, with the filter on --------------------------------------------------------------------------------------------


QUEST_TABLE = evidence.QuestTable.from_data(
    {
        "quests": [
            {"title": "Scaled Mystic Breastplate", "giver": "Captain Quill", "zone": "Pinewatch", "era": None, "rewards": ["Scaled Mystic Breastplate"], "wants": [], "wiki_title": None},
            {"title": "Medallion of the Jarsath Quest", "giver": "Warden Bree", "zone": "Pinewatch", "era": None, "rewards": ["Medallion of the Jarsath", "Plain Ring"], "wants": [], "wiki_title": None},
            {"title": "Fetch the Banner", "giver": "Captain Quill", "zone": "Pinewatch", "era": None, "rewards": ["Old Banner"], "wants": [], "wiki_title": None},
        ]
    }
)
NEW_NAMES = {"w9": "Scaled Mystic Breastplate", "w10": "Medallion of the Jarsath", "w13": "Vault Shield", "w14": "Vault Helm"}
OLD_NAMES = {"w11": "Plain Ring", "w12": "Old Banner", "w15": "Mossy Boots"}


def spoiler_world():
    """Two zones: Pinewatch has new and old items (a quest named after a new item that gives only it, a quest named after a new item that gives an old item too, a quest of an old item, and a creature that drops only a new item), and
    Nektropos Vault has new items only. Returns the model of each page and the keys of the new items."""
    names = {**NEW_NAMES, **OLD_NAMES}
    items = {
        "w9": catalog_item("w9", name=names["w9"], quests=["Scaled Mystic Breastplate"]),
        "w10": catalog_item("w10", name=names["w10"], quests=["Medallion of the Jarsath Quest"]),
        "w11": catalog_item("w11", name=names["w11"], quests=["Medallion of the Jarsath Quest"], drops=[("Pinewatch", ["a pine wolf"])]),
        "w12": catalog_item("w12", name=names["w12"], quests=["Fetch the Banner"]),
        "w13": catalog_item("w13", name=names["w13"], drops=[("Pinewatch", ["Gorg the Hidden"]), ("Nektropos Vault", ["the Vault Keeper"])]),
        "w14": catalog_item("w14", name=names["w14"], drops=[("Nektropos Vault", ["the Vault Keeper"])], sold_by=[("Nektropos Vault", "Merchant Vex")]),
        "w15": catalog_item("w15", name=names["w15"], drops=[("Pinewatch", ["a pine wolf"])]),
    }
    sources = {key: zones.sources_of(item, QUEST_TABLE) for key, item in items.items()}
    table = zones.build_zones(sources)
    new = set(NEW_NAMES)
    facts = {key: zones.ItemFacts(key, names[key], f"/item/{key}/", "Chest", "All classes", key in new) for key in items}
    counts = {key: (0, 0) for key in items}
    pages = {slug: zones.zone_page(zone, facts, counts, zones.ZoneMarks(False, ())) for slug, zone in table.zones.items()}
    return pages, new


def render(template, **extra):
    context = {"raid_rule": SimpleNamespace(id="x", title="Raid zones", seal="s", seal_icon="i", seal_label="l", open_test=None), "classes": [], "release": "data-x"}
    context.update(extra)
    return parse(stub_page(template, **context))


def render_zone(page):
    return render("zone.html.j2", page=page, count=zones.count_text(page)).find("main")


def next_element(node):
    """The element after this one, in the same parent."""
    siblings = [child for child in node.parent.children if hasattr(child, "tag")]
    return siblings[siblings.index(node) + 1]


def unmarked_mentions(main, names):
    """The elements of the page whose own text has the name of a new item and that neither carry a mark of the filter nor have an element that does above them."""
    marks = ("data-new", "data-new-also", "data-new-row")
    found = []
    for node in main.iter():
        text = " ".join(child for child in node.children if isinstance(child, str)).casefold()
        if any(name.casefold() in text for name in names):
            if not any(any(item.has(mark) for mark in marks) for item in (node, *node.ancestors())):
                found.append(node)
    return found


def test_a_quest_named_after_a_new_item_does_not_name_it_in_its_heading_or_its_note_while_the_filter_is_on():
    pages, new = spoiler_world()
    main = render_zone(pages["pinewatch"])
    assert not unmarked_mentions(main, NEW_NAMES.values())
    heading = main.by_id("q-scaled-mystic-breastplate")
    assert heading.get("data-new-also") == "w9" and heading.get("data-new") is None
    note = next_element(heading)
    assert note.tag == "p" and note.text() == "Given by Captain Quill" and note.get("data-new-also") == "w9"
    assert main.find("li", data_new="w9").get("data-where") == "this zone"  # (the button that shows the item is not named after the heading above it, which is hidden)


def test_a_block_with_an_old_item_hides_its_heading_only_when_the_heading_names_a_new_item():
    pages, new = spoiler_world()
    main = render_zone(pages["pinewatch"])
    mixed = main.by_id("q-medallion-of-the-jarsath-quest")
    assert mixed.get("data-new-also") == "w10"  # (it names the new medallion; the quest also gives an old ring)
    rows = {li.find("a").get("href"): li for li in next_element(next_element(mixed)).find_all("li")}
    assert rows["/item/w10/"].get("data-new") == "w10" and rows["/item/w11/"].get("data-new") is None
    plain = main.by_id("q-fetch-the-banner")
    assert not [name for name in plain.attrs if name.startswith("data-new")]  # (a quest of an old item keeps its heading)


def test_a_creature_that_drops_only_new_items_is_not_named_while_the_filter_is_on_and_one_that_drops_an_old_item_is():
    pages, new = spoiler_world()
    main = render_zone(pages["pinewatch"])
    assert main.by_id("c-gorg-the-hidden").get("data-new-also") == "w13"
    assert not [name for name in main.by_id("c-a-pine-wolf").attrs if name.startswith("data-new")]  # (it drops old items too)
    assert not unmarked_mentions(main, ["Gorg the Hidden"])
    vendors = render_zone(pages["nektropos-vault"])
    assert vendors.by_id("v-merchant-vex").get("data-new-also") == "w14"


def test_the_blocks_that_say_no_creature_name_none_and_are_never_marked():
    sources = {"w14": zones.Sources(drops=(zones.DropPlace("Nektropos Vault", ()), zones.DropPlace("Pinewatch", (), True)))}
    table = zones.build_zones(sources)
    facts = {"w14": zones.ItemFacts("w14", "Vault Helm", "/item/w14/", "Head", "All classes", True)}
    for zone in table.zones.values():
        main = render_zone(zones.zone_page(zone, facts, {}, zones.ZoneMarks(False, ())))
        for heading in main.find_all("h3"):
            assert heading.text() in ("Unknown creature", "Various creatures")
            assert not [name for name in heading.attrs if name.startswith("data-new")]


def test_a_zone_that_only_new_items_come_from_is_hidden_with_its_name_and_its_count_on_its_page_and_in_the_index():
    pages, new = spoiler_world()
    vault, pine = pages["nektropos-vault"], pages["pinewatch"]
    assert vault.hidden == "z-nektropos-vault" and pine.hidden == ""
    main = render_zone(vault)
    assert main.get("data-new-page") == "z-nektropos-vault"  # (the stylesheet hides what the page says, and the filter names the tab of the page after no zone)
    assert main.find("h1").find("span").get("data-new") == "z-nektropos-vault" and main.find("h1").find("span").text() == "Nektropos Vault"
    assert main.by_id("zone-count").get("data-new-also") == "z-nektropos-vault"
    assert not unmarked_mentions(main, ["Nektropos Vault"])
    open_zone = render_zone(pine)
    assert open_zone.get("data-new-page") is None and not open_zone.find("h1").find_all("span")
    assert open_zone.by_id("zone-count").get("data-new-also") is None  # (a zone with an old item says its count: a number is not a name)
    index = render("zones.html.j2", page=zones.zones_page(pages.values())).find("main")
    rows = {li.find("a").text(): li for li in index.find_all("li") if li.find("a") and li.find("a").get("href", "").startswith("/zone/")}
    assert rows["Nektropos Vault"].get("data-new") == "z-nektropos-vault"
    assert rows["Pinewatch"].get("data-new") is None
    assert not unmarked_mentions(index, ["Nektropos Vault"])


# ---- the code of the pages is not in the first load -------------------------------------------------------------------------------------------------


def metafile(page_inputs, chunk_inputs):
    """What esbuild says of a bundle of the page script (``app.js``, its inputs) and of the chunk that it loads by a dynamic import (its inputs)."""
    return {
        "outputs": {
            "assets/app-AAAAAAAA.js": {"entryPoint": "app.js", "inputs": {name: {} for name in page_inputs}, "imports": []},
            "assets/zone-BBBBBBBB.js": {"inputs": {name: {} for name in chunk_inputs}, "imports": []},
        }
    }


def test_the_build_holds_the_code_of_the_zone_and_item_pages_out_of_the_page_script_and_refuses_a_bundle_that_left_it_out():
    pages = list(build.BROWSE_INPUTS)
    build.check_browse_chunks(metafile(["app.js", "first.js"], pages))
    with pytest.raises(build.BuildError, match=r"page script app-AAAAAAAA\.js holds ui/zone\.js"):
        build.check_browse_chunks(metafile(["app.js", "ui/zone.js"], pages))
    with pytest.raises(build.BuildError, match=r"holds ui/my-trio\.js"):
        build.check_browse_chunks(metafile(["app.js", "ui/my-trio.js"], pages))  # (what the two chunks share would be in the first load of every page)
    with pytest.raises(build.BuildError, match=r"no output but the page script holds ui/item-use\.js"):
        build.check_browse_chunks(metafile(["app.js"], ["ui/zone.js", "ui/my-trio.js"]))
    with pytest.raises(build.BuildError, match="no page script"):
        build.check_browse_chunks({"outputs": {}})
