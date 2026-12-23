"""Plain words on the pages: the glossary, the one short line about races, the section of what the builds share, the words of when an item arrives, and a total that is over its cap.

The trio page is held to its size limit here as well: a change of its words that grew it past 76 KB would be refused by the build, and the tests that read the page budget (``test_site_build.py``) hold the largest page.
"""

from __future__ import annotations

import dataclasses
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from site_helpers import parse
from test_site_build import PAGES, SITE_URL, page, read, site  # noqa: F401  (site: the build of the fixture, once for this module as well)
from test_site_race_section import book, make_page, racials, render  # noqa: F401  (fixtures and the page of a trio rendered from the template)
from test_site_race_tie import results_with_close

from trioforge.site import build, content, glossary, view

REPO = Path(__file__).resolve().parents[2]
STATIC = REPO / "pipeline" / "trioforge" / "site" / "static"

#: the terms the pages use without explaining, in the order of the page, by their addresses
WANTED = (
    "trio", "build", "kit", "tier", "motes", "void-fragment", "amplification", "exalt", "seal", "evidence", "robust", "runner-up", "setup", "difficulty", "arrives-at", "open-test",
)  # fmt: skip


# ---- the glossary page ----------------------------------------------------------------------------------------------------------------


def test_the_glossary_is_a_page_of_the_site_with_every_term_the_pages_use_without_explaining(site):  # noqa: F811
    out, _ = site
    html = page(out, "glossary/index.html")
    assert glossary.term_ids() == WANTED
    assert html.find("h1").text() == "Glossary"
    entries = html.find("dl", cls="glossary")
    ids = [dt.get("id") for dt in entries.find_all("dt")]
    assert ids == list(WANTED), "each term has its address, in the order of the page"
    assert len(entries.find_all("dd")) == len(WANTED)


def test_an_entry_is_one_or_two_plain_sentences(site):  # noqa: F811
    out, _ = site
    for term in glossary.TERMS:
        sentences = [s for s in re.split(r"(?<=\.)\s+", term.text.strip()) if s]
        assert 1 <= len(sentences) <= 2, f"{term.id}: {len(sentences)} sentences"
        assert len(term.text) <= 480, term.id
    entry = {dt.get("id"): dd for dt, dd in zip(page(out, "glossary/index.html").find_all("dt"), page(out, "glossary/index.html").find_all("dd"), strict=True)}
    assert "dual wield" in entry["setup"].text() and "two-hander" in entry["setup"].text() and "stat stick" in entry["setup"].text()
    assert "D0 to D4" in glossary.TERMS[13].name or "D0" in glossary.TERMS[13].name


def test_the_entry_of_the_seals_lists_every_kind_from_the_one_table_of_the_site(site):  # noqa: F811
    out, _ = site
    seal = page(out, "glossary/index.html").by_id("seal").parent.find_all("dd")[WANTED.index("seal")]
    items = [li.text() for li in seal.find_all("li")]
    assert items == [f"{label}: {meaning}" for label, meaning in content.SEALS.values()]


def test_the_glossary_says_that_robust_holds_under_the_other_readings_of_the_open_rules_as_well_as_under_the_weights():
    """The check of a pick re-solves it with a group of weights halved and doubled and with each open rule read the other way (the solver's list of variants says both)."""
    text = next(term.text for term in glossary.TERMS if term.id == "robust")
    assert "half as much, or twice as much" in text and "other reading of each open rule" in text


def test_the_glossary_has_the_tags_of_a_card_a_canonical_address_and_is_in_the_sitemap_and_the_footer_of_every_page(site):  # noqa: F811
    out, _ = site
    html = page(out, "glossary/index.html")
    canonical = next(link.get("href") for link in html.find_all("link") if link.get("rel") == "canonical")
    assert canonical == f"{SITE_URL}/glossary/"
    assert any(m.get("property") == "og:url" and m.get("content") == canonical for m in html.find_all("meta"))
    assert f"<loc>{SITE_URL}/glossary/</loc>" in read(out, "sitemap.xml")
    for name in (*PAGES.values(), "glossary/index.html", "404.html"):
        assert page(out, name).find("footer").find_all("a", href="/glossary/"), name
    assert "glossary/index.html" in build.FIXED_PAGES


def test_every_link_of_a_page_to_the_glossary_names_an_entry_of_it(site):  # noqa: F811
    out, _ = site
    found = 0
    for name in (*PAGES.values(), "glossary/index.html"):
        for link in page(out, name).find_all("a"):
            href = link.get("href") or ""
            if href.startswith("/glossary/#"):
                found += 1
                assert href.removeprefix("/glossary/#") in WANTED, (name, href)
    assert found >= 5


def test_the_trio_page_links_the_words_near_the_top_and_in_the_notes_of_its_sections(site):  # noqa: F811
    out, _ = site
    html = page(out, PAGES["trio"])
    top = html.find("section", cls="answer").find("a", href="/glossary/")  # (under the kit: the first screen of a phone is for the kit's first row, and a line above it would push it down)
    assert top.text() == "What do these words mean?" and top.parent.classes == {"note", "terms"}
    assert not html.find("div", cls="page-head").find_all("a", href="/glossary/")
    linked = {a.get("href").removeprefix("/glossary/#"): a.text() for a in html.find("main").find_all("a") if (a.get("href") or "").startswith("/glossary/#")}
    assert {"tier", "seal", "runner-up", "robust", "open-test"} <= linked.keys(), linked  # (the exalt note is in a page that has the effects layer: another test)
    # the legend of the builds and the header of the kit's table are plain text: a lone word of a link there is a target under 44 px, next to the chips it could be mistaken for, and the header of the
    # table is out of sight on a phone, where a link in it would take the focus and show nothing
    assert html.by_id("sw-role").find("legend").text() == "Build" and not html.by_id("sw-role").find("legend").find_all("a")
    assert not html.by_id("kit").find("thead").find_all("a") and not html.by_id("totals").find("thead").find_all("a")
    # a link makes no word of the page change: the line of the tiers and the key of the seals read as they did
    assert html.by_id("kit-rules").text().startswith("Tiers: ")
    assert html.by_id("seal-key").text().startswith("Seals: ")


def test_the_note_of_the_exalt_plan_links_what_exalting_is(book, racials):  # noqa: F811
    from test_site_content import render_trio

    page_ = make_page(results_with_close(), book, racials)
    doc = parse(render_trio(dataclasses.replace(page_, exalt_files=("/data/effects.json", "/data/pal-mnk-ber/exalt.json")), book))
    assert doc.by_id("exalt").find("a", href="/glossary/#exalt").text() == "What is exalting?"


# ---- the line about races ---------------------------------------------------------------------------------------------------------------


def test_when_every_race_that_can_start_the_trio_is_close_the_line_says_any_race_you_can_create_works_and_names_the_best_and_the_view(book, racials):  # noqa: F811
    page_, html, doc = render(results_with_close(("TRL", 0.997), ("HUM", 0.998)), book, racials)
    assert page_.close_all is True
    assert doc.by_id("best-race").text() == "Any race you can create works here (all within 1% in the Tank view at +4). Best: Ogre."
    assert len(doc.by_id("best-race").text()) < 100


def test_the_races_that_are_close_and_how_they_were_judged_are_in_the_expander(book, racials):  # noqa: F811
    _, _, doc = render(results_with_close(("TRL", 0.997), ("HUM", 0.998)), book, racials)
    detail = doc.by_id("best-race-close")
    assert detail.parent is doc.by_id("race-why")
    assert detail.text() == "Races within 1% of the best: Ogre, Human, Troll, judged in the Tank view at +4 with your own buffs."
    assert doc.by_id("best-race-view").parent is detail


def test_when_only_some_races_are_close_the_line_names_the_best_and_counts_the_others(book, racials):  # noqa: F811
    results = results_with_close(("TRL", 0.997), ("HUM", 0.998))  # (three races can start the trio ...)
    results = dataclasses.replace(results, defaults=dataclasses.replace(results.defaults, close_races=("OGR", "TRL")))  # (... and two of them are close)
    page_, _, doc = render(results, book, racials)
    assert page_.close_all is False and page_.close_names == ("Ogre", "Troll")
    assert doc.by_id("best-race").text() == "Best: Ogre. 1 other race is within 1% in the Tank view at +4."


def test_a_page_with_no_close_race_keeps_its_line(book, racials):  # noqa: F811
    _, html, doc = render(__import__("frozen").load_trio(REPO / "fixtures" / "site" / "results" / "pal-mnk-ber"), book, racials)
    assert doc.by_id("best-race").text().startswith("Best race for this trio: Ogre (")
    assert "best-race-close" not in html


# ---- what the builds share ----------------------------------------------------------------------------------------------------------------


def test_the_section_of_what_the_builds_share_is_not_called_a_list_of_what_to_get_first(site):  # noqa: F811
    out, _ = site
    text = read(out, PAGES["trio"])
    assert "Get these first" not in text
    assert '<details class="expander" id="common"><summary>Shared by the builds</summary><div id="common-body"></div></details>' in text


# ---- the words of when an item arrives ---------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("arrival", "tier", "words"),
    [
        (4, 4, "+4"),
        (4, 10, "+4"),
        (0, 0, "+0"),
        (0, 11, "+0"),
        (4, 0, "+4 (from difficulty D4; stats shown at +0)"),
        (4, 3, "+4 (from difficulty D4; stats shown at +3)"),
        (None, 0, "spell rank"),
        (None, 11, "spell rank"),
    ],
)
def test_a_row_says_what_is_true_of_when_its_item_arrives_at_the_tier_that_is_shown(arrival, tier, words):
    assert view.row_arrival(arrival, tier) == words


def test_the_page_code_says_the_same_words_for_every_arrival_and_tier():
    if shutil.which("node") is None:
        pytest.skip("Node is needed")
    format_js = (STATIC / "format.js").as_uri()
    script = (
        f"import {{ arrivalRow }} from {json.dumps(format_js)};"
        "const out = [];"
        "for (const arrival of [null, 0, 1, 2, 3, 4, 5, 10, 11]) for (let tier = 0; tier <= 11; tier += 1) out.push([arrival, tier, arrivalRow(arrival, tier)]);"
        "console.log(JSON.stringify(out));"
    )
    done = subprocess.run(["node", "--input-type=module"], input=script, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    rows = json.loads(done.stdout)
    assert len(rows) == 9 * 12
    for arrival, tier, said in rows:
        assert said == view.row_arrival(arrival, tier), (arrival, tier)


def test_a_row_of_a_page_that_opens_at_a_low_tier_says_it(site):  # noqa: F811
    out, _ = site
    html = page(out, PAGES["trio"])
    cells = [row.find("span", data_f="arrival") for row in html.by_id("kit-body").find_all("tr")]
    texts = {cell.text() for cell in cells if cell is not None}
    assert all(text in ("+0", "+4", "spell rank", "—") or text.endswith("; stats shown at +0)") for text in texts), texts


# ---- a total that is over its cap -----------------------------------------------------------------------------------------------------


def test_no_total_says_that_the_extra_past_its_cap_does_nothing():
    """The regeneration of a kit is counted as the gear's part up to its cap plus the buffs' part, which has no cap: a total past the gear cap is all counted. Haste and the resists are
    counted up to their caps, so no total is past them. Only the sheet armor class has words past its cap, and they say that the extra still counts."""
    assert not hasattr(view, "over_cap_text") and not hasattr(view, "OVER_CAP")
    assert "does nothing" not in (STATIC / "format.js").read_text(encoding="utf-8") + (STATIC / "trio.js").read_text(encoding="utf-8")


def test_the_armor_class_past_its_softcap_says_what_that_does_and_not_that_the_extra_does_nothing():
    assert view.over_softcap_text(500, 439) == "over the softcap: the extra counts at a reduced rate"
    assert view.over_softcap_text(439, 439) == "" and view.over_softcap_text(100, 439) == ""


def test_the_rows_of_the_totals_carry_words_only_on_the_armor_class_and_only_past_its_softcap(book, racials):  # noqa: F811
    from test_site_race_section import with_totals

    results = results_with_close(("TRL", 0.997))
    over = with_totals(results, results.defaults.race, regen=(54, 12, 33), resists=(10, 1500, 10, 10, 10), ac=600)
    _, html, doc = render(over, book, racials)
    cells = {tr.find("th").text(): tr.find_all("td")[0].text() for tr in doc.by_id("totals-body").find_all("tr")}
    assert cells["HP regen"] == "54" and cells["Endurance regen"] == "33" and cells["Mana regen"] == "12", "the regeneration past the gear cap is counted (the buffs add to it): no words"
    assert cells["Fire resist"] == "1,500" and cells["Magic resist"] == "10"
    assert cells["Sheet AC"] == "600 over the softcap: the extra counts at a reduced rate"
    assert "does nothing" not in html and len(doc.by_id("totals-body").find_all("span", cls="over-cap")) == 1
    inside = with_totals(results, results.defaults.race, regen=(1, 1, 1), resists=(1, 1, 1, 1, 1), ac=100, haste=10)
    _, calm, _ = render(inside, book, racials)
    assert "over-cap" not in calm, "a page whose totals are all inside their caps has no word of it"
