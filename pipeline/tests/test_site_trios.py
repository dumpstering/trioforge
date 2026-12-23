"""The trio finder (``/trios/``) and the section "What this trio can do" of a trio page: the table the page code reads (``data/trios.json``), the words and structure of both pages, the budgets
and the build's own files.

The gear numbers are worked out here from the shards of the fixture, written out again in the test; the counts of the filters from the classes of the data file, as ``test_capabilities.py`` does.
"""

from __future__ import annotations

import gzip
import json
import os
import re
from dataclasses import replace
from itertools import combinations
from types import SimpleNamespace

from pathlib import Path

import frozen
import pytest
from site_helpers import extract_main, parse
from test_site_build import RESULTS, need_node, page, read, run_build
from test_site_home import every_trio, many_trios, name_of, stub_page, trios_made_of

from trioforge import capabilities as caps_module
from trioforge.capabilities import load
from trioforge.classes import CLASS_CODES, CLASS_NAMES
from trioforge.data import races as races_module
from trioforge.site import build, data, trios, view

REPO = Path(__file__).resolve().parents[2]
CONTRACT = REPO / "tests-js" / "contract"  # the markup that tests-js/finder-page.test.mjs and can-section.test.mjs run the page code against
CONTRACT_SLUGS = ("pal-mnk-ber", "pal-shd-nec", "pal-shd-shm", "war-clr-enc")
THREE = ("pal-mnk-ber", "pal-shd-nec", "pal-shd-shm")  # (none has a class Wood Elf, the fixture's third race, can start, and each opens on the Tank: the default race and build of the fixture still hold)


@pytest.fixture(scope="module")
def caps():
    return load()


@pytest.fixture(scope="module")
def fixture_trio():
    return frozen.load_trio(RESULTS / "pal-mnk-ber")


@pytest.fixture(scope="module")
def three(tmp_path_factory):
    need_node()
    tmp = tmp_path_factory.mktemp("trios")
    out = tmp / "dist"
    summary = run_build(out, tmp, results=many_trios(tmp, THREE))
    return SimpleNamespace(out=out, summary=summary)


def made_up_rows(slugs):
    return [trios.TrioRow(slug, name_of(slug), (1000 + index, 2000 + index, None, 3000 - index)) for index, slug in enumerate(slugs)]


# ---- the gear numbers --------------------------------------------------------------------------------------------------------------------------------------------


def can_start(race, trio):
    """Whether a race can start a trio at character creation, read from the races table of the frozen root the plain way."""
    table = races_module.load(frozen.ROOT / "rules" / "races.json")
    return bool(set(races_module.legal_primaries(race, data=table)) & set(trio))


def test_the_gear_of_a_trio_is_the_totals_of_its_best_kit_of_the_role_at_its_highest_tier_among_the_races_that_can_start_it(fixture_trio):
    row = trios.trio_row(fixture_trio, frozen.ROOT)
    shard = fixture_trio.shards[(fixture_trio.defaults.evidence, fixture_trio.defaults.buffs)]
    top = max(shard.tiers)
    assert trios.tier_of(fixture_trio) == top
    legal = {race for race in shard.races if can_start(race, fixture_trio.meta.trio)}
    assert legal and legal != set(shard.races), "the fixture has races that can start the trio and races that cannot, so the test says something"
    assert trios.legal_races(fixture_trio, frozen.ROOT) == legal
    for index, (role, stat) in enumerate((("tank", "hp"), ("tank", "ac"), ("melee", "atk"), ("caster", "mana"))):
        pool = [scenario for scenario in shard.scenarios if scenario.role == role and scenario.tier == top and scenario.race in legal]
        if not pool:
            assert row.gear[index] is None
            continue
        best = max(pool, key=lambda scenario: scenario.value)
        assert row.gear[index] == getattr(best.totals, stat)
    assert [number for number in row.gear if number is not None], "the fixture offers at least one of the builds"


def test_the_bow_setup_of_tank_and_melee_damage_is_never_the_best_kit_of_the_finder_whatever_it_is_worth(fixture_trio):
    """The Bow setup of Tank and Melee damage is never the best setup of the build, so the page does not open on it and the finder does not take its totals for the best kit's, even when the bow's kit is worth more."""
    shard = fixture_trio.shards[(fixture_trio.defaults.evidence, fixture_trio.defaults.buffs)]
    top = max(shard.tiers)
    legal = trios.legal_races(fixture_trio, frozen.ROOT)
    plain = trios.trio_row(fixture_trio, frozen.ROOT)
    bows = []
    for role in ("tank", "melee"):
        best = max((s for s in shard.scenarios if s.role == role and s.tier == top and s.race in legal), key=lambda s: s.value, default=None)
        if best is None:
            continue
        assert "ranged" not in shard.setups_for(role), "the fixture has no bow for a build that never opens on one, so the test adds it"
        totals = replace(best.totals, hp=best.totals.hp + 7000, ac=best.totals.ac + 7000, atk=best.totals.atk + 7000)
        bows.append(replace(best, setup="ranged", value=best.value * 2, totals=totals))
    assert bows, "the fixture offers a Tank or a Melee damage build"
    with_bows = replace(fixture_trio, shards={**fixture_trio.shards, (fixture_trio.defaults.evidence, fixture_trio.defaults.buffs): replace(shard, scenarios=(*shard.scenarios, *bows))})
    assert all("ranged" in with_bows.shards[(with_bows.defaults.evidence, with_bows.defaults.buffs)].setups_for(bow.role) for bow in bows)
    assert trios.trio_row(with_bows, frozen.ROOT).gear == plain.gear


def test_a_trio_without_a_build_has_no_number_for_it(fixture_trio):
    row = trios.trio_row(fixture_trio, frozen.ROOT)
    shard = fixture_trio.shards[(fixture_trio.defaults.evidence, fixture_trio.defaults.buffs)]
    for index, role in enumerate(("tank", "tank", "melee", "caster")):
        assert (row.gear[index] is None) == (role not in shard.roles)


# ---- the table ---------------------------------------------------------------------------------------------------------------------------------------------------


def credit():
    return data.Credit(release="data-2026-12-13", license="CC BY-SA 4.0", attribution="attribution text")


def test_the_table_holds_the_classes_the_capabilities_the_cells_the_filters_and_the_trios(caps):
    rows = made_up_rows(every_trio())
    document = json.loads(trios.table_json(caps, rows, credit(), 11))
    assert document["v"] == 1 and document["release"] == "data-2026-12-13" and document["tier"] == 11
    assert [entry[0] for entry in document["classes"]] == list(CLASS_CODES)
    assert {entry[0]: bool(entry[2]) for entry in document["classes"]} == {code: caps.checked(code) for code in CLASS_CODES}
    assert [entry[0] for entry in document["caps"]] == list(caps.keys)
    assert [entry[0] for entry in document["filters"]] == [flt.key for flt in caps_module.FILTERS]
    assert [entry[0] for entry in document["trios"]] == every_trio()
    assert len(document["trios"]) == 560
    for code in CLASS_CODES:
        assert set(document["cells"][code]) == set(caps.cells[code])


def test_a_cell_in_the_table_is_what_the_file_says(caps):
    document = json.loads(trios.table_json(caps, made_up_rows(THREE), credit(), 11))
    cells = document["cells"]
    assert cells["NEC"]["slow"][3] == "undead" and cells["NEC"]["slow"][0] == 70  # a spell for undead only says so, in a fourth part
    assert len(cells["ENC"]["slow"]) == 3  # one that works on every creature has no fourth part
    assert cells["WAR"]["slow"] == 0  # a class that lacks it
    assert cells["CLR"]["resurrection"] == [90, 0, [["Resurrection", 47]]]
    assert cells["MNK"]["feign_death"] == [200, 0, [["Feign Death", None, 200]]]
    assert cells["PAL"]["haste"][1] == 1  # self only
    for code in CLASS_CODES:
        for key, cell in caps.cells[code].items():
            written = cells[code][key]
            if not cell.has:
                assert written == 0
            else:
                assert written[0] == cell.value and written[1] == int(cell.self_only) and len(written[2]) == len(cell.evidence)
                assert (written[3:] == [cell.only]) if cell.only else len(written) == 3


def test_the_table_is_compact_and_small_enough_to_be_fetched_on_a_phone(caps):
    raw = trios.table_json(caps, made_up_rows(every_trio()), credit(), 11).encode("utf-8")
    assert len(raw) < 56 * 1024
    assert len(gzip.compress(raw, 9, mtime=0)) < 16 * 1024
    assert b"\n" not in raw[:-1]


def test_the_table_lists_the_trios_in_the_order_of_their_pages(caps):
    rows = made_up_rows(["pal-shd-shm", "pal-mnk-ber"])
    assert [entry[0] for entry in json.loads(trios.table_json(caps, rows, credit(), 11))["trios"]] == ["pal-mnk-ber", "pal-shd-shm"]


def test_filter_counts_are_those_of_the_classes_of_the_trios_the_build_made(caps):
    rows = made_up_rows(every_trio())
    counts = trios.filter_counts(caps, rows)
    healers = {"CLR", "DRU", "PAL", "SHM"}
    assert counts["heal-500"] == sum(1 for trio in combinations(CLASS_CODES, 3) if set(trio) & healers) == 340
    slowers = {"ENC", "SHM"}  # (the Necromancer's slow works on undead only)
    assert counts["slow-60"] == sum(1 for trio in combinations(CLASS_CODES, 3) if set(trio) & slowers) == 196
    assert counts["pet"] == 440
    assert counts["taunt"] == 340
    few = trios.filter_counts(caps, made_up_rows(THREE))
    assert few["slow-60"] == 1  # a Shaman in pal-shd-shm; the Necromancer of pal-shd-nec slows undead only, and pal-mnk-ber has none
    assert few["taunt"] == 3 and few["heal-500"] == 3  # a Paladin in each, who both taunts and heals


def test_the_sorts_are_named_for_what_they_are_and_say_the_tier(caps):
    document = json.loads(trios.table_json(caps, made_up_rows(THREE), credit(), 11))
    labels = {entry[0]: entry[1] for entry in document["sorts"]}
    assert labels == {
        "name": "Name",
        "tank-hp": "Hit points of the best Tank kit at +11",
        "tank-ac": "Armour class of the best Tank kit at +11",
        "melee-atk": "Attack of the best Melee damage kit at +11",
        "caster-mana": "Mana of the best Caster kit at +11",
    }


# ---- the page of the finder --------------------------------------------------------------------------------------------------------------------------------------


def finder_html(slugs, **extra):
    caps = load()
    rows = made_up_rows(slugs)
    return stub_page("trios.html.j2", **trios.page_context(caps, rows, 11), **extra)


def test_the_finder_page_lists_every_trio_in_its_own_markup_so_that_it_works_without_a_script():
    html = parse(finder_html(every_trio()))
    links = html.by_id("finder-list").find_all("a")
    assert [a.get("href") for a in links] == [f"/trio/{slug}/" for slug in every_trio()]
    assert links[0].text() == name_of(every_trio()[0])
    assert html.by_id("main").get("data-page") == "trios"
    assert html.by_id("main").get("data-file") == "/data/trios.json"
    assert html.by_id("finder-status").text() == "560 trios"


def test_every_control_has_a_label_and_starts_disabled_until_the_script_has_the_table():
    html = parse(finder_html(THREE))
    ids = [node.get("id") for node in html.find_all("input") + html.find_all("select") + html.find_all("button") if node.get("id")]
    assert len(ids) == len(set(ids))
    labels = {label.get("for") for label in html.find_all("label")}
    main = html.by_id("main")  # (the controls of the finder: the box of the search in the header of every page is a plain form that works with no script, and is enabled)
    for node in main.find_all("input") + main.find_all("select"):
        assert node.get("id") in labels, f"{node.get('id')} has no label"
        assert node.has("disabled"), f"{node.get('id')} is not disabled before the script runs"
    assert len(html.by_id("finder-need").find_all("input")) == len(caps_module.FILTERS)
    assert len(html.by_id("finder-has").find_all("input")) == 16
    # (a screen reader says the legend before each label: the labels are what a trio does, so the legend does not make them a sentence of their own)
    assert html.by_id("finder-need").find("legend").text() == "What the trio does"
    assert html.by_id("finder-has").find("legend").text() == "Classes in the trio"


def test_each_filter_checkbox_says_its_words_and_how_many_trios_of_the_site_pass_it():
    html = parse(finder_html(THREE))
    labels = {label.get("for"): label.text() for label in html.find_all("label")}
    assert labels["need-slow-60"].startswith("Slows enemies by 60 percent or more")
    assert labels["need-slow-60"].endswith("(1 trio)")  # (the Necromancer's slow works on undead only: only the Shaman of pal-shd-shm slows)
    assert labels["need-heal-500"].endswith("(3 trios)")
    assert "how many trios do it on their own" in html.by_id("finder-count-note").text()


def test_a_class_that_was_not_double_checked_is_marked_and_the_mark_is_explained_in_words():
    html = parse(finder_html(THREE))
    for code in CLASS_CODES:
        label = next(node for node in html.find_all("label") if node.get("for") == f"has-{code}")
        text = label.text()
        assert text.startswith(CLASS_NAMES[code])
        assert ("not yet double-checked" in text) == (code not in {"CLR", "ENC", "SHD", "BRD"}), code
    assert "not yet double-checked" in html.by_id("finder-mark").text()


def test_the_sort_control_offers_the_name_and_the_gear_numbers_under_their_own_names():
    html = parse(finder_html(THREE))
    options = html.by_id("finder-sort").find_all("option")
    assert [option.get("value") for option in options] == ["name", "tank-hp", "tank-ac", "melee-atk", "caster-mana"]
    assert options[1].text() == "Hit points of the best Tank kit at +11"
    note = html.by_id("finder-sort-note").text()
    assert "not a ranking" in note and "gear" in note.lower()
    assert note.count(".") == 1  # one sentence


def test_the_method_note_is_three_or_four_sentences_that_say_where_the_facts_come_from():
    html = parse(finder_html(THREE))
    note = html.by_id("finder-method")
    paragraph = note.find("p").text()
    sentences = [part for part in re.split(r"(?<=[.?])\s+", paragraph) if part]
    assert 3 <= len(sentences) <= 4, sentences
    assert "spell and skill" in paragraph and "level 55" in paragraph
    assert "51 to 55" in paragraph
    assert "not yet double-checked" in paragraph
    assert "report" in paragraph.lower() or "mistake" in paragraph.lower()


def test_the_page_has_one_h1_and_h2_headings_for_its_sections_and_no_script_of_its_own():
    html = parse(finder_html(THREE))
    assert [h.text() for h in html.find_all("h1")] == ["Find a trio"]
    assert len(html.find_all("script")) == 2  # the boot script and the page script of the frame
    assert "style=" not in finder_html(THREE)


def test_the_noscript_line_says_the_filters_need_a_script_and_the_list_is_every_trio():
    html = finder_html(THREE)
    assert "<noscript>" in html and "need JavaScript" in html


# ---- the section of a trio page ----------------------------------------------------------------------------------------------------------------------------------


def test_a_trio_page_has_the_section_closed_with_a_summary_and_a_way_to_the_finder(three):
    html = page(three.out, "trio/pal-shd-shm/index.html")
    section = html.by_id("can")
    assert section.tag == "details" and not section.has("open")
    assert section.get("data-file") == "/data/trios.json"
    assert section.get("data-slug") == "pal-shd-shm"
    assert section.find("summary").text().startswith("What this trio can do")
    assert any(a.get("href") == "/trios/" for a in section.find_all("a"))


def test_the_section_costs_a_trio_page_less_than_half_a_kilobyte(three):
    html = read(three.out, "trio/pal-shd-shm/index.html")
    start = html.index('<details class="expander" id="can"')
    end = html.index("</details>", start) + len("</details>")
    assert end - start < 520


# ---- the build ---------------------------------------------------------------------------------------------------------------------------------------------------


def test_the_build_writes_the_finder_and_its_table(three):
    out = three.out
    assert (out / "trios" / "index.html").is_file()
    document = json.loads(read(out, "data/trios.json"))
    assert [entry[0] for entry in document["trios"]] == sorted(THREE)
    html = page(out, "trios/index.html")
    assert [a.get("href") for a in html.by_id("finder-list").find_all("a")] == [f"/trio/{slug}/" for slug in sorted(THREE)]
    assert html.by_id("finder-status").text() == "3 trios"


def test_the_finder_is_in_the_sitemap_and_linked_from_the_home_page(three):
    assert "/trios/" in read(three.out, "sitemap.xml")
    home = page(three.out, "index.html")
    assert [a.text() for a in home.find_all("a") if a.get("href") == "/trios/"] == ["Find a trio by what it can do"]


def test_the_finder_page_and_its_table_are_within_their_budgets(three):
    sizes = three.summary.sizes
    assert sizes["finder_html"] < build.LIMITS["finder_html"]
    assert sizes["finder_html_gzip"] < build.LIMITS["finder_html_gzip"]
    assert 0 < sizes["finder_table"] < build.LIMITS["finder_table"]
    assert 0 < sizes["finder_table_gzip"] < build.LIMITS["finder_table_gzip"]


def test_the_budget_of_the_finder_holds_the_full_grid_of_560_trios():
    html = finder_html(every_trio())
    assert len(html.encode("utf-8")) < build.LIMITS["finder_html"]
    assert len(gzip.compress(html.encode("utf-8"), 9, mtime=0)) < build.LIMITS["finder_html_gzip"]


def test_the_table_of_the_full_grid_is_inside_its_budget(caps):
    raw = trios.table_json(caps, made_up_rows(every_trio()), credit(), 11).encode("utf-8")
    assert len(raw) < build.LIMITS["finder_table"]
    assert len(gzip.compress(raw, 9, mtime=0)) < build.LIMITS["finder_table_gzip"]


def test_the_list_of_files_names_the_finder_and_its_table():
    names = build.site_files([build.TrioFiles("pal-mnk-ber", ("tank",), (0, 4, 10))], assets=["assets/app-AAAAAAAA.js"], item_pages=[], noindex=True)
    assert "trios/index.html" in names and "data/trios.json" in names
    assert trios.FILE == "data/trios.json" and trios.PAGE == "trios/index.html"


def test_the_finder_page_is_one_the_budget_checks_lists_with_the_entry_pages():
    assert build.ENTRY_PAGE_NAMES["finder"] == "trio finder page"
    assert {"finder_html", "finder_html_gzip", "finder_table", "finder_table_gzip"} <= set(build.LIMITS)


def test_every_trio_page_has_the_section_once(three):
    for slug in THREE:
        assert read(three.out, f"trio/{slug}/index.html").count('id="can"') == 1


# ---- the contract with the page code -----------------------------------------------------------------------------------------------------------------------------
# tests-js/finder-page.test.mjs and tests-js/can-section.test.mjs run the real page code against these committed files. They are what the templates write; if a template changes, regenerate them with
#     TRIOFORGE_UPDATE_CONTRACT=1 python -m pytest pipeline/tests/test_site_trios.py -k contract
# and the JavaScript tests then show whether the page code still agrees.


def js_contract_files(out) -> dict[str, str]:
    html = read(out, "trio/pal-shd-shm/index.html")
    start = html.index('<details class="expander" id="can"')
    end = html.index("</details>", start) + len("</details>")
    return {"finder-main.html": extract_main(finder_html(CONTRACT_SLUGS)), "can-section.html": html[start:end] + "\n"}


def test_the_contract_markup_of_the_page_code_is_what_the_templates_make(three):
    files = js_contract_files(three.out)
    if os.environ.get("TRIOFORGE_UPDATE_CONTRACT") == "1":
        CONTRACT.mkdir(parents=True, exist_ok=True)
        for name, text in files.items():
            (CONTRACT / name).write_text(text, encoding="utf-8", newline="\n")
    for name, text in files.items():
        committed = CONTRACT / name
        assert committed.is_file(), f"{name} is missing; run with TRIOFORGE_UPDATE_CONTRACT=1"
        assert committed.read_text(encoding="utf-8") == text, f"{name} is stale; run with TRIOFORGE_UPDATE_CONTRACT=1"
    assert {p.name for p in CONTRACT.iterdir()} == set(files), "an unexpected file in tests-js/contract"


def test_the_method_note_names_the_classes_that_were_double_checked_from_the_data_and_not_from_its_own_words(tmp_path):
    document = json.loads((REPO / "rules" / "capabilities.json").read_text(encoding="utf-8"))
    for code in CLASS_CODES:
        document["classes"][code]["checked"] = code in {"PAL", "MNK"}
    path = tmp_path / "capabilities.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    other = load(path)
    html = parse(stub_page("trios.html.j2", **trios.page_context(other, made_up_rows(THREE), 11)))
    assert "are Monk and Paladin." in html.by_id("finder-method").find("p").text()
    marked = [node.get("for") for node in html.find_all("label") if "not yet double-checked" in node.text()]
    assert "has-PAL" not in marked and "has-MNK" not in marked and "has-CLR" in marked
    default = parse(finder_html(THREE))
    assert "are Bard, Cleric, Enchanter and Shadow Knight." in default.by_id("finder-method").find("p").text()


def test_the_section_says_what_is_true_without_scripts_and_the_finder_is_a_plain_list(three):
    html = page(three.out, "trio/pal-shd-shm/index.html")
    note = html.by_id("can-body").text()
    assert note == "This section needs JavaScript. The trio finder lists every trio."
    assert not any("what every trio does" in line for line in [note])


def test_the_about_page_says_the_finder_keeps_its_choices_in_the_address_and_that_they_are_not_counted(three):
    about = " ".join(page(three.out, "about/index.html").by_id("finder-address").text().split())
    assert "trio finder keeps what you choose in the address" in about and "after the question mark" in about
    assert "nothing is stored in your browser" in about and "is not counted" in about


NUMBER_WORDS = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen"]


def test_the_number_of_classes_not_yet_compared_with_the_wiki_is_the_one_the_data_gives_wherever_a_page_says_it():
    """The changelog says how many classes carry the mark of the finder (not yet compared with the wiki's page for them): the number is the count of the unchecked classes of ``rules/capabilities.json``, and no
    page of the site (the templates, the glossary, the code that words a page) says another."""
    document = json.loads((REPO / "rules" / "capabilities.json").read_text(encoding="utf-8"))
    unchecked = sum(1 for entry in document["classes"].values() if not entry["checked"])
    assert 0 < unchecked < len(document["classes"])
    claim = re.compile(r"\b([A-Za-z]+|\d+) classes (?:that are |which are )?(?:are )?not yet (?:compared|double-checked|checked)", re.IGNORECASE)
    sources = {"docs/CHANGELOG.md": REPO / "docs" / "CHANGELOG.md", "site/glossary.py": REPO / "pipeline" / "trioforge" / "site" / "glossary.py"}
    for path in sorted((REPO / "pipeline" / "trioforge" / "site" / "templates").glob("*.j2")):
        sources[f"templates/{path.name}"] = path
    claims = {name: [m.group(1) for m in claim.finditer(path.read_text(encoding="utf-8"))] for name, path in sources.items()}
    said = {name: found for name, found in claims.items() if found}
    assert "docs/CHANGELOG.md" in said, "the changelog says how many classes carry the mark"
    for name, found in said.items():
        for word in found:
            number = int(word) if word.isdigit() else NUMBER_WORDS.index(word.lower()) if word.lower() in NUMBER_WORDS else -1
            assert number == unchecked, f"{name} says {word} classes are not yet compared with the wiki: the data has {unchecked}"
