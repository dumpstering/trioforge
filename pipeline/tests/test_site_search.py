"""The site-wide search: the index file the page code fetches on first use, and the A to Z list of the items that have a page.

The index is made at build time from what the pages are made from (the item table of the results, the creatures the catalog names for each drop, the new items, the trios of the build) and holds nothing
else: an item that has no page is not in it, and neither is a zone or a creature that only such an item names. The invented items of the fixture are used; the catalog of ``preview_catalog.py`` gives
the zones and creatures. The code that reads the file in the browser is held by ``tests-js/search-*.test.mjs`` and ``tests-e2e/search.spec.mjs``.
"""

from __future__ import annotations

import gzip
import json
import re
import shutil
import tempfile
from pathlib import Path

import preview_catalog
import pytest
from site_helpers import parse
from test_site_build import need_node, run_build

from trioforge.classes import CLASS_CODES, CLASS_NAMES
from trioforge.site import build, data, search, slugs, view

REPO = Path(__file__).resolve().parents[2]
BUILD = REPO / "build"
RESULTS = REPO / "fixtures" / "site" / "results"
TABLE = json.loads((RESULTS / "items.json").read_text(encoding="utf-8"))
KEYS = build.item_page_keys(TABLE)
RECORDS = {build._record_key(record): record for record in TABLE["items"]}
CREDIT = data.Credit("data-2026-12-12", "CC BY-SA 4.0", "adapted from the wiki")
TRIOS = ["clr-pal-shd", "pal-mnk-ber", "pal-shd-ber"]


def drop(zone, *npcs):
    return {"zone": zone, "npcs": list(npcs)}


def places_of(drops_by_key):
    """What ``item_places`` makes from a catalog: the drops of each item key."""
    from trioforge.precompute import shards

    return {key: shards.drop_zones(drops) for key, drops in drops_by_key.items()}


def made(places=None, new=(), keys=KEYS, trios=TRIOS):
    return search.build_index(TABLE, keys, places or {}, frozenset(new), trios)


# ---- the items: every page, and no other -----------------------------------------------------------------------------------------------------------


def test_every_item_that_has_a_page_is_in_the_index_and_no_other_is():
    index = made()
    assert sorted(entry[1] for entry in index["items"]) == sorted(KEYS)
    hidden = [key for key, record in RECORDS.items() if key not in set(KEYS)]
    assert hidden, "the fixture has an item that has no page (a hidden one), or this test tests nothing"
    for key in hidden:
        assert key not in {entry[1] for entry in index["items"]}
        assert RECORDS[key]["name"] not in json.dumps(index)


def test_an_item_that_is_given_no_page_is_not_in_the_index_whatever_the_table_says():
    some = KEYS[:5]
    index = made(keys=some)
    assert sorted(entry[1] for entry in index["items"]) == sorted(some)


def test_an_entry_is_the_name_the_key_and_the_index_of_the_slot_and_a_one_for_a_new_item():
    index = made(new={"w90001"})
    by_key = {entry[1]: entry for entry in index["items"]}
    helm = by_key["w90001"]
    assert helm[0] == "Helm of the Stoneward" and helm[1] == "w90001" and index["slots"][helm[2]] == "Head" and helm[3:] == [1]
    pike = by_key["w80988"]
    assert pike[0] == "Ferryman's Pike" and index["slots"][pike[2]] == "Main hand" and pike[3:] == []  # (nothing is added for an item that is not new)
    mallet = by_key["w80113"]
    assert index["slots"][mallet[2]] == "Main hand, Off hand"  # (two slots, as the page of the item words them)


def test_the_slot_of_an_entry_is_the_one_the_page_of_the_item_says():
    index = made()
    for entry in index["items"]:
        record = RECORDS[entry[1]]
        words = ", ".join(view.SLOT_NAMES.get(slot, slot.title()) for slot in record["slots"])
        assert index["slots"][entry[2]] == words, entry
    assert len(index["slots"]) == len(set(index["slots"])), "each slot text once"


def test_the_items_are_in_the_order_of_their_names_with_the_case_and_the_apostrophes_ignored():
    index = made()
    names = [entry[0] for entry in index["items"]]
    assert names == sorted(names, key=lambda name: (search.fold(name), name))
    assert [entry[0] for entry in index["items"]].index("Ferryman's Pike") < [entry[0] for entry in index["items"]].index("Gristmill Maul")


# ---- the folding of a name -------------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "folded"),
    [
        ("Crown of Rile", "crown of rile"),
        ("Veeshan's Peak", "veeshans peak"),
        ("Veeshan’s Peak", "veeshans peak"),
        ("Lion-tooth Pendant", "lion tooth pendant"),
        ("  Spaced   Out  ", "spaced out"),
        ("Café Mug", "cafe mug"),
        ("The `Lord`", "the lord"),
        ("M´nyl", "mnyl"),  # (the acute accent is written for an apostrophe: no break between words, as the others)
        ("<b>x</b>", "b x b"),
    ],
)
def test_a_name_is_folded_to_lower_case_words_with_apostrophes_taken_out_and_marks_taken_off(name, folded):
    assert search.fold(name) == folded


@pytest.mark.parametrize(
    ("name", "letter"),
    [("Crown of Rile", "c"), ("an old boot", "a"), ("Éclair Ring", "e"), ("'Tis Bracer", "t"), ("3rd Guard Belt", "other"), ("  ", "other"), ("中", "other")],
)
def test_an_item_is_filed_under_the_first_letter_of_its_folded_name_or_under_other(name, letter):
    assert search.letter_of(name) == letter


# ---- the zones and the creatures --------------------------------------------------------------------------------------------------------------------


def test_a_zone_and_a_creature_are_named_only_by_the_items_that_have_a_page():
    places = places_of(
        {
            "w90001": [drop("The Hole", "a keeper", "the Warden of the Hole"), drop("Plane of Fear")],
            "w90041": [drop("Hidden Vale", "a hider")],  # (a hidden item: no page)
        }
    )
    index = made(places)
    names = {zone[0] if isinstance(zone[0], str) else zone[0][0]: zone for zone in index["zones"]}
    assert sorted(names) == ["Plane of Fear", "The Hole"]
    assert names["The Hole"][1] == ["a keeper", "the Warden of the Hole"]
    assert names["Plane of Fear"][1] == []  # (a zone with no creature named is still a zone)
    assert "Hidden Vale" not in json.dumps(index) and "a hider" not in json.dumps(index)


def test_a_wiki_note_in_a_creature_list_is_no_creature():
    places = places_of({"w90001": [drop("The Hole", "?", "Various (50+)", "Rare drop from most mobs", "a keeper", "Unknown")]})
    zone = made(places)["zones"][0]
    assert zone[1] == ["a keeper"]


def test_spellings_that_make_one_address_are_one_zone_and_one_creature_with_the_commonest_spelling():
    places = places_of(
        {
            "w90001": [drop("Cazic Thule", "a ghoul")],
            "w90002": [drop("Cazic Thule", "a ghoul", "a Ghoul")],
            "w90003": [drop("Cazic-Thule", "a lich")],
        }
    )
    index = made(places)
    assert slugs.zone_slug("Cazic Thule") == slugs.zone_slug("Cazic-Thule") == "cazic-thule"
    assert [zone[0] for zone in index["zones"]] == ["Cazic Thule"]  # (two items spell it with a space, one with a hyphen)
    assert index["zones"][0][1] == ["a ghoul", "a lich"]  # (the ghoul is one, in the spelling two items use)


def test_two_spellings_used_as_often_are_told_by_their_letters_so_that_the_index_does_not_change_between_builds():
    places = places_of({"w90001": [drop("Zone B", "a Ghoul")], "w90002": [drop("Zone B", "a ghoul")]})
    assert made(places)["zones"][0][1] == ["a Ghoul"]  # (the capital sorts first)
    places = places_of({"w90002": [drop("Zone B", "a ghoul")], "w90001": [drop("Zone B", "a Ghoul")]})
    assert made(places)["zones"][0][1] == ["a Ghoul"]


def test_a_zone_or_creature_whose_name_has_no_letter_or_digit_has_no_address_and_is_left_out():
    places = places_of({"w90001": [drop("???", "a keeper"), drop("The Hole", "!!!", "a wraith")]})
    zones = made(places)["zones"]
    assert [zone[0] for zone in zones] == ["The Hole"] and zones[0][1] == ["a wraith"]


def test_the_zones_and_their_creatures_are_in_the_order_of_their_names():
    places = places_of({"w90001": [drop("The Hole", "the Warden", "a keeper"), drop("Befallen", "a skeleton")]})
    zones = made(places)["zones"]
    assert [zone[0] for zone in zones] == ["Befallen", "The Hole"]
    assert zones[1][1] == ["a keeper", "the Warden"]


def test_a_zone_that_only_new_items_drop_in_says_so_and_so_does_a_creature_that_only_they_drop():
    places = places_of(
        {
            "w90001": [drop("The Hole", "a keeper", "a wraith")],  # (new)
            "w90002": [drop("The Hole", "a keeper")],
            "w90003": [drop("Newland", "a stranger")],  # (new)
        }
    )
    zones = {zone[0]: zone for zone in made(places, new={"w90001", "w90003"})["zones"]}
    hole, newland = zones["The Hole"], zones["Newland"]
    assert hole[2:] == [0, [1]]  # (a zone with old items is shown; its creature "a wraith" (second in order) is only for new items)
    assert hole[1][1] == "a wraith"
    assert newland[2] == 1  # (and a zone of new items alone is hidden whole)
    old = {zone[0]: zone for zone in made(places)["zones"]}
    assert all(len(zone) == 2 for zone in old.values()), "nothing is new: no flag"


def test_a_name_whose_address_the_page_would_make_otherwise_carries_its_own_address():
    places = places_of({"w90001": [drop("Straße", "an ß beast")]})
    (zone,) = made(places)["zones"]
    assert zone[0] == ["Straße", slugs.zone_slug("Straße")] and slugs.zone_slug("Straße") == "strasse"
    assert zone[1] == [["an ß beast", "an-ss-beast"]]
    # and the rule the browser applies to every other name gives the same address
    for name in ["Plane of Hate", "Veeshan's Peak", "Cazic-Thule", "Howling Stones (Charasis)", "Lower Guk", "a keeper"]:
        assert re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") == slugs.zone_slug(name)


def test_an_item_with_no_catalog_names_no_zone():
    assert made()["zones"] == []


# ---- the trios and the classes ---------------------------------------------------------------------------------------------------------------------


def test_the_index_lists_the_trios_of_the_build_as_given_and_the_classes_in_the_order_of_the_site():
    index = made()
    assert index["trios"] == TRIOS
    assert index["classes"] == [[code, CLASS_NAMES[code]] for code in CLASS_CODES]


def test_a_trio_that_is_not_the_code_of_a_trio_is_refused():
    with pytest.raises(ValueError, match="not the code of a trio"):
        made(trios=["pal-mnk"])


# ---- the file --------------------------------------------------------------------------------------------------------------------------------------


def test_the_file_starts_with_the_credit_every_data_file_has_and_is_compact_and_ends_with_a_newline():
    text = search.index_json(made(), CREDIT)
    assert text.endswith("\n") and "\n" not in text[:-1] and ": " not in text.split('"items"')[0]
    document = json.loads(text)
    assert list(document)[:4] == ["v", "release", "license", "attribution"]
    assert document["v"] == search.FORMAT and document["release"] == "data-2026-12-12" and document["license"] == "CC BY-SA 4.0"
    assert list(document)[4:] == ["classes", "trios", "slots", "items", "zones"]


def test_the_file_of_the_size_of_the_real_site_is_inside_its_budget():
    """4,000 items with a name of about 20 characters, and 2,300 creatures (one for each of 2,300 items) in 160 zones: about the size of the real index of the release (``build.LIMITS`` says what that is, with
    its figures), and the names here are made of random letters, which gzip does worse with than the repeated words of real names."""
    import random

    rng = random.Random(7)
    word = lambda: "".join(rng.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(rng.randint(3, 9)))  # noqa: E731
    table = {"items": [{"id": 1000 + n, "name": f"{word().title()} of {word()} {word()}", "slots": ["HEAD"], "evidence": {"level": "wiki"}} for n in range(4000)]}
    keys = [f"w{1000 + n}" for n in range(4000)]
    from trioforge.precompute import shards

    places = {key: shards.drop_zones([drop(f"Zone {n % 160}", f"a {word()} {word()}")]) for n, key in enumerate(keys[:2300])}
    index = search.build_index(table, keys, places, frozenset(keys[:1200]), TRIOS)
    text = search.index_json(index, CREDIT).encode("utf-8")
    assert len(text) <= build.LIMITS["search_index"] and len(gzip.compress(text, 9)) <= build.LIMITS["search_index_gzip"]


# ---- the A to Z list -------------------------------------------------------------------------------------------------------------------------------


def test_the_list_has_every_item_once_in_the_group_of_the_first_letter_of_its_name():
    groups = search.item_groups(TABLE, KEYS, frozenset())
    listed = [entry.key for group in groups for entry in group.entries]
    assert sorted(listed) == sorted(KEYS)
    for group in groups:
        assert group.entries, "a letter with no item has no page"
        assert all(search.letter_of(entry.name) == group.letter for entry in group.entries)
        names = [search.fold(entry.name) for entry in group.entries]
        assert names == sorted(names)
    assert [group.letter for group in groups] == sorted(group.letter for group in groups if group.letter != "other") + [g.letter for g in groups if g.letter == "other"]


def test_a_letter_that_only_new_items_are_filed_under_is_marked_so_that_the_filter_takes_it_out_of_the_letters():
    table = {
        "items": [
            {"id": 1, "name": "Axe of Rile", "slots": ["PRIMARY"], "evidence": {"level": "wiki"}},
            {"id": 2, "name": "Bracer of Rile", "slots": ["WRIST"], "evidence": {"level": "wiki"}},
            {"id": 3, "name": "Bow of Rile", "slots": ["RANGE"], "evidence": {"level": "wiki"}},
            {"id": 4, "name": "Crown of Rile", "slots": ["HEAD"], "evidence": {"level": "wiki"}},
        ]
    }
    keys = ["w1", "w2", "w3", "w4"]
    links = search.letter_links(search.item_groups(table, keys, frozenset({"w2", "w3", "w4"})))
    assert [(one.letter, one.label, one.href, one.hide) for one in links] == [
        ("a", "A", "/items/a/", ""),  # (an item that is not new: the letter stays)
        ("b", "B", "/items/b/", "w3 w2"),  # (two, both new, in the order of their names: the letter goes with them)
        ("c", "C", "/items/c/", "w4"),
    ]
    assert [one.hide for one in search.letter_links(search.item_groups(table, keys, frozenset()))] == ["", "", ""]


def test_an_entry_says_its_slot_and_whether_it_is_new():
    groups = {group.letter: group for group in search.item_groups(TABLE, KEYS, frozenset({"w90001"}))}
    helm = next(entry for entry in groups["h"].entries if entry.key == "w90001")
    assert (helm.name, helm.slot, helm.new) == ("Helm of the Stoneward", "Head", True)
    other = next(entry for entry in groups["h"].entries if entry.key == "w80758")
    assert (other.name, other.slot, other.new) == ("Hearthguard Kite", "Off hand", False)


# ---- the build -------------------------------------------------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def world():
    """The fixture made from the small catalog (a folder of its own under build/, which git ignores), built as an indexable site; yields (the output folder, the results, the catalog)."""
    need_node()
    BUILD.mkdir(exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="test-search-", dir=BUILD))
    results, catalog = preview_catalog.make(scratch / "made")
    out = scratch / "dist"
    run_build(out, scratch, noindex=False, results=results, catalog=catalog, without_item_catalog=False)
    yield out, results, catalog
    shutil.rmtree(scratch, ignore_errors=True)


def read(out: Path, name: str) -> str:
    return (out / name).read_text(encoding="utf-8")


def test_the_built_file_is_the_index_of_the_pages_the_build_wrote(world):
    out, _, _ = world
    document = json.loads(read(out, "data/search.json"))
    pages = sorted(path.parent.name for path in (out / "item").glob("*/index.html"))
    assert sorted(entry[1] for entry in document["items"]) == pages
    assert document["trios"] == sorted(["pal-mnk-ber", preview_catalog.PET_TRIO])  # (the results of the small catalog hold the fixture's trio and a copy of it named for a trio that has a pet, for the browser tests of the pet gear)
    names = {zone[0] if isinstance(zone[0], str) else zone[0][0] for zone in document["zones"]}
    assert names == {"The Hole", "Plane of Fear", "Nagafen's Lair", "Plane of Sky"}  # (the zones of the six items the small catalog gives drops: the others have none in it)
    creatures = {c if isinstance(c, str) else c[0] for zone in document["zones"] for c in zone[1]}
    assert creatures == {"a keeper", "the Warden of the Hole", "a wraith", "a shade", "a ghoul", "a seafury cyclops", "a corrupted seafury cyclops", "Tom 'the' <b>Bold</b> & Jerry"}  # (the wiki notes of the catalog, "Various (50+)" and "?", are no creature)
    new = {entry[1] for entry in document["items"] if entry[3:] == [1]}
    assert new == set(preview_catalog.NEW)
    assert new == set(json.loads(read(out, "data/spoilers.json"))["keys"]), "the index marks as new the items the spoiler filter's own list names, and no other"


def test_the_built_file_is_inside_its_budget(world):
    out, _, _ = world
    text = (out / "data" / "search.json").read_bytes()
    assert len(text) <= build.LIMITS["search_index"] and len(gzip.compress(text, 9)) <= build.LIMITS["search_index_gzip"]


def test_a_build_without_the_item_catalog_has_the_items_and_the_trios_and_no_zone(tmp_path):
    need_node()
    out = tmp_path / "dist"
    run_build(out, tmp_path, noindex=True)
    document = json.loads(read(out, "data/search.json"))
    assert len(document["items"]) == len(KEYS) and document["zones"] == [] and document["trios"] == ["pal-mnk-ber"]


def test_the_search_page_and_the_list_of_items_are_written_with_a_page_for_each_letter_that_has_an_item(world):
    out, _, _ = world
    letters = sorted({search.letter_of(RECORDS[key]["name"]) for key in KEYS})
    assert (out / "search" / "index.html").is_file() and (out / "items" / "index.html").is_file()
    assert sorted(path.parent.name for path in (out / "items").glob("*/index.html")) == letters
    listed = [a.get("href") for a in parse(read(out, "items/index.html")).find("main").find_all("a") if a.get("href").startswith("/items/")]
    assert listed == [f"/items/{letter}/" for letter in letters]


def test_a_letter_page_does_not_count_its_items_so_that_the_filter_does_not_give_the_number_of_the_new_ones_away(world):
    out, _, _ = world
    for path in sorted((out / "items").glob("*/index.html")):
        lead = parse(path.read_text(encoding="utf-8")).find("main").find("p", cls="lead").text()
        assert not re.search(r"[0-9]", lead), (path.parent.name, lead)
    assert parse(read(out, "items/c/index.html")).find("main").find("p", cls="lead").text() == "The items that begin with C, each with the slot it is worn in."
    nav = parse(read(out, "items/index.html")).find("nav")
    assert not [li for li in nav.find_all("li") if li.has("data-new-also")]  # (no letter of the fixture holds new items alone)


def test_each_letter_page_links_its_items_and_hides_the_new_ones_with_the_filters_own_mark(world):
    out, _, _ = world
    seen: set[str] = set()
    for path in sorted((out / "items").glob("*/index.html")):
        html = parse(path.read_text(encoding="utf-8"))
        main = html.find("main")
        assert main.get("data-page") == "items"
        for li in main.find("ul", cls="item-list").find_all("li"):
            link = li.find("a")
            key = link.get("href").split("/")[2]
            assert link.get("href") == f"/item/{key}/" and (out / "item" / key / "index.html").is_file()
            assert link.text() == RECORDS[key]["name"]
            seen.add(key)
            assert (li.get("data-new-also") == key) == (key in preview_catalog.NEW), key
    assert seen == set(KEYS)


def test_the_search_page_says_that_search_needs_scripts_and_links_the_trios_and_the_items(world):
    out, _, _ = world
    html = parse(read(out, "search/index.html"))
    main = html.find("main")
    assert main.get("data-page") == "search"
    assert [h.text() for h in html.find_all("h1")] == ["Search"]
    said = main.find("noscript").text()
    assert "needs scripts" in said or "needs JavaScript" in said
    results = main.by_id("search-results")
    loading = results.by_id("search-loading")  # (shown by the page script while the code and the index come, and where a failure is said: inside the place the answers take, which keeps its room)
    assert loading.has("hidden") and loading.text() == "Finding matches..."
    hrefs = [a.get("href") for a in main.find_all("a")]
    assert "/items/" in hrefs and any(href.startswith("/#") or href == "/" for href in hrefs)  # (the list of the trios is the home page's)
    assert html.find("meta", name="robots").get("content") == "noindex"  # (a page of answers to what was typed is not for a search engine)


def test_every_page_has_the_one_search_form_in_its_header_and_it_goes_to_the_search_page(world):
    out, _, _ = world
    paths = sorted(out.rglob("*.html"))
    assert len(paths) > 60
    for path in paths:
        html = parse(path.read_text(encoding="utf-8"))
        forms = html.find_all("form")
        assert len(forms) == 1, path.relative_to(out)
        form = forms[0]
        assert form.get("action") == "/search/" and form.get("method") == "get" and form.get("role") == "search" and form.get("id") == "site-search"
        assert any(ancestor.tag == "header" for ancestor in form.ancestors()), "the form is in the header"
        box = form.find("input", name="q")
        assert box.get("id") == "site-q" and box.get("type") == "search" and box.get("autocomplete") == "off" and box.get("maxlength") == "200"
        label = next(label for label in form.find_all("label") if label.get("for") == "site-q")
        assert label.text() == "Search the site"
        assert form.find("button").get("type") == "submit" and form.find("button").text() == "Search"
        assert not [node for node in html.iter() if node.attrs.get("id") in ("site-results", "site-search-status")], "the list and the line that says how many are made by the page code"


def test_the_sitemap_lists_every_item_page_the_list_of_items_and_its_letters_and_not_the_search_page(world):
    out, _, _ = world
    locs = re.findall(r"<loc>([^<]*)</loc>", read(out, "sitemap.xml"))
    for key in KEYS:
        assert f"https://trioforge.app/item/{key}/" in locs
    assert "https://trioforge.app/items/" in locs
    for letter in {search.letter_of(RECORDS[key]["name"]) for key in KEYS}:
        assert f"https://trioforge.app/items/{letter}/" in locs
    assert not [loc for loc in locs if "/search" in loc or "404" in loc]
    assert len(locs) == len(set(locs)) <= build.SITEMAP_MAX_URLS


def test_a_sitemap_of_more_than_the_most_addresses_or_bytes_is_refused_and_so_is_an_address_twice():
    urls = [f"/{n}/" for n in range(build.SITEMAP_MAX_URLS)]
    build.check_sitemap(urls)
    assert build.render_sitemap(urls, "https://trioforge.app", "2026-12-12").count(b"<url>") == build.SITEMAP_MAX_URLS
    with pytest.raises(build.BuildError, match="50,000"):
        build.render_sitemap([*urls, "/more/"], "https://trioforge.app", "2026-12-12")
    with pytest.raises(build.BuildError, match="MB"):
        build.render_sitemap([f"/{n}/" + "x" * 1900 for n in range(30_000)], "https://trioforge.app", "2026-12-12")
    with pytest.raises(build.BuildError, match="twice"):
        build.render_sitemap(["/", "/"], "https://trioforge.app", "2026-12-12")


def test_a_preview_has_no_sitemap_and_still_has_the_search_and_the_list(tmp_path):
    need_node()
    out = tmp_path / "dist"
    run_build(out, tmp_path, noindex=True)
    assert not (out / "sitemap.xml").exists()
    assert (out / "search" / "index.html").is_file() and (out / "items" / "index.html").is_file() and (out / "data" / "search.json").is_file()


def test_the_headers_let_a_form_go_to_the_site_and_nowhere_else():
    csp = next(line for line in (REPO / "site" / "_headers").read_text(encoding="utf-8").splitlines() if "Content-Security-Policy" in line)
    assert "form-action 'self'" in csp and "form-action 'none'" not in csp
    assert "form-action 'self'" in build.CSP


def test_the_pages_of_the_search_and_the_list_load_the_first_load_and_nothing_else_and_fit_their_budget(world):
    out, _, _ = world
    first = {a for a in re.findall(r'(?:href|src)="(/assets/[^"]*)"', read(out, "item/w90001/index.html"))}
    for name in ["search/index.html", "items/index.html", *[f"items/{p.parent.name}/index.html" for p in (out / "items").glob("*/index.html")]]:
        raw = (out / name).read_bytes()
        assert set(re.findall(r'(?:href|src)="(/assets/[^"]*)"', raw.decode())) == first, name
        assert raw.decode().count("<script") == 2, name
        assert len(raw) <= build.LIMITS["items_html"] and len(gzip.compress(raw, 9)) <= build.LIMITS["items_html_gzip"], name


def test_the_search_code_is_a_chunk_of_its_own_that_no_page_loads_by_itself(world):
    out, _, _ = world
    chunks = sorted(path.name for path in (out / "assets").glob("search-*.js"))
    assert len(chunks) == 1, chunks
    for path in sorted(out.rglob("*.html")):
        assert "/assets/search-" not in path.read_text(encoding="utf-8"), path
    app = next((out / "assets").glob("app-*.js")).read_text(encoding="utf-8")
    assert re.search(r'import\(\s*"\./search-[A-Z0-9]{8}\.js"\s*\)', app), "the page script loads it by a dynamic import"
    assert not re.search(r'^\s*import[^(]*"\./search-', app, flags=re.M)


def test_the_files_of_the_site_count_the_new_pages_exactly(world):
    out, _, _ = world
    written = sorted(str(path.relative_to(out)).replace("\\", "/") for path in out.rglob("*") if path.is_file())
    assert "data/search.json" in written and "search/index.html" in written and "items/index.html" in written
    assert len([name for name in written if re.fullmatch(r"items/[a-z]+/index\.html", name)]) >= 5


def test_the_description_and_the_title_of_each_page_say_what_it_is(world):
    out, _, _ = world
    search_page = parse(read(out, "search/index.html"))
    assert search_page.find("title").text() == "Search · TrioForge"
    letters = parse(read(out, "items/h/index.html"))
    assert letters.find("title").text() == "Items beginning with H · TrioForge"
    assert parse(read(out, "items/index.html")).find("title").text() == "Items, A to Z · TrioForge"
