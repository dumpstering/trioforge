"""The home page as a first visit: the picker first, three entry cards under it that say what else the site can do, and a strip with what is new in the newest heading of the changelog.

The strip is made at build time from ``docs/CHANGELOG.md`` (the newest heading and its first three bullets), so a page with no script has it.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from site_helpers import parse
from test_site_build import (
    PAGES,
    page,
    site,  # noqa: F401  (a fixture of test_site_build: the build of the fixture, once for this module as well)
)
from test_site_home import home_html, stub_page, trios_made_of

from trioforge.site import build, content

REPO = Path(__file__).resolve().parents[2]


def test_the_picker_comes_first_then_the_three_cards_then_what_is_new_then_the_list_of_the_trios(site):  # noqa: F811
    out, _ = site
    html = page(out, PAGES["home"])
    main = html.find("main")
    order = [node.get("id") for node in main.find_all("section") if node.get("id")]
    assert order == ["picker", "entries", "news"]
    assert [h.text() for h in main.find_all("h2")] == ["Pick your three classes", "More to do here", "New this patch", "Trios"]
    assert main.find("h1").text() == "Best gear for every class trio"


def test_the_cards_say_what_each_does_in_one_line_and_what_is_true_with_no_script(site):  # noqa: F811
    out, _ = site
    entries = page(out, PAGES["home"]).by_id("entries")
    cards = entries.find_all("li")
    assert [card.find("a").text() for card in cards] == ["Best kit for my trio", "Upgrade from the gear I own", "Look up an item"]
    assert all(len(card.find_all("p")) == 1 for card in cards), "one line of words under each title"
    # (a page with no script has no picker above: the words of the first two hold with it and without it)
    assert "pick three classes above" not in cards[0].find("p").text().lower() and "it opens the upgrade section" not in cards[1].find("p").text().lower()
    upgrade = cards[1].find("p").text().lower()
    assert "inventory file" in upgrade and "typed list" in upgrade
    assert "nothing is sent or kept unless you choose" in upgrade and "nothing is stored" not in upgrade, "the Upgrade section keeps the gear when the visitor asks it to, and the About page says so"
    # (what a page with no script does: the first two go to the list of the trios, which is in the page)
    assert [card.find("a").get("href") for card in cards[:2]] == ["#live-h", "#live-h"]
    assert [card.find("a").get("data-go") for card in cards] == ["picker", "upgrade", "search"]
    assert page(out, PAGES["home"]).find("section", id_="news") is not None


def test_the_card_that_looks_things_up_is_not_shown_by_a_build_with_no_page_of_items_and_is_a_link_to_it_by_a_build_with_one(monkeypatch):
    """The lookup is the header's search box, when the page has one (the script shows the card then), or the page of the items, when the build has it: a build with neither promises nothing."""
    without = tuple(page for page in build.FIXED_PAGES if page != "items/index.html")  # (a build of the whole site has the page of the items: this is the build that has not)
    monkeypatch.setattr(build, "FIXED_PAGES", without)
    home = parse(home_html(["pal-mnk-ber"]))
    card = home.by_id("entries").find_all("li")[2]
    assert card.has("hidden") and card.find("a").get("href") == "#", "no page of items: the card is in the page for the script to show when the header has a search box, and shows to nobody else"
    assert "/sources/" not in home.by_id("entries").text() and all("/sources/" not in (a.get("href") or "") for a in home.by_id("entries").find_all("a"))
    monkeypatch.setattr(build, "FIXED_PAGES", (*without, "items/index.html"))
    with_items = parse(home_html(["pal-mnk-ber"]))
    card = with_items.by_id("entries").find_all("li")[2]
    assert not card.has("hidden") and card.find("a").get("href") == "/items/" and card.find("a").text() == "Look up an item"
    assert [li.has("hidden") for li in with_items.by_id("entries").find_all("li")] == [False, False, False]


def test_the_trio_page_names_nothing_of_the_old_target_of_the_item_card(site):  # noqa: F811
    out, _ = site
    assert "revisions-box" not in page(out, PAGES["home"]).by_id("entries").text()
    assert not [a for a in page(out, PAGES["home"]).by_id("entries").find_all("a") if "revisions-box" in (a.get("href") or "")]


def test_what_is_new_is_the_newest_heading_of_the_changelog_and_its_first_three_bullets_with_a_link_to_all_of_it(site):  # noqa: F811
    out, _ = site
    news = page(out, PAGES["home"]).by_id("news")
    assert news.find("h2").text() == "New this patch"
    assert news.find("p", cls="news-title").text() == "Unreleased"  # (the newest heading of the changelog the fixture build is given)
    bullets = [li.text() for li in news.find_all("li")]
    assert bullets == ["First milestone preview: the pal-mnk-ber page.", "See the rules for the details.", "<script>alert(1)</script> and <b>bold</b> stay text."]
    assert news.find("a", href="/changelog/").text() == "All the changes"
    assert not news.find_all("script")


def test_the_real_changelog_gives_a_strip_with_its_newest_heading_and_three_bullets():
    blocks = content.load_changelog(REPO / "docs" / "CHANGELOG.md")
    news = content.latest_news(blocks)
    assert news is not None and len(news.bullets) == 3
    assert news.heading == next(block for block in blocks if block.kind == "h2").segments
    assert news.more > 0


def block(kind, *texts):
    if kind == "ul":
        return content.ChangelogBlock("ul", items=tuple((content.Segment("text", text),) for text in texts))
    return content.ChangelogBlock(kind, segments=(content.Segment("text", texts[0]),))


def test_the_news_are_the_first_heading_and_the_first_bullets_of_every_list_under_it():
    blocks = (
        block("h2", "Newest"),
        block("p", "A paragraph is left out."),
        block("ul", "one", "two"),
        block("h3", "A small heading is left out"),
        block("ul", "three", "four", "five"),
        block("h2", "Older"),
        block("ul", "old"),
    )
    news = content.latest_news(blocks)
    assert [bullet[0].text for bullet in news.bullets] == ["one", "two", "three"]
    assert news.heading[0].text == "Newest" and news.more == 2
    assert [b[0].text for b in content.latest_news(blocks, 5).bullets] == ["one", "two", "three", "four", "five"]


@pytest.mark.parametrize(
    "blocks",
    [None, (), (block("p", "words"),), (block("h2", "Newest"), block("p", "no bullet")), (block("h2", "Newest"), block("h2", "Older"), block("ul", "old"))],
)
def test_no_heading_with_a_bullet_under_it_is_no_news(blocks):
    assert content.latest_news(blocks) is None


def test_a_page_given_no_news_has_no_strip():
    html = parse(home_html(["pal-mnk-ber"]))
    assert html.find_all("section", id_="news") == [] and html.by_id("entries")
    with_news = parse(stub_page("home.html.j2", **build.home_context(trios_made_of(["pal-mnk-ber"]), content.latest_news((block("h2", "Newest"), block("ul", "a bullet"))))))
    assert with_news.by_id("news").find("li").text() == "a bullet"


def test_a_link_in_a_bullet_stays_a_link_and_the_text_stays_text():
    blocks = (
        block("h2", "Newest"),
        content.ChangelogBlock("ul", items=((content.Segment("strong", "Lead."), content.Segment("text", " See "), content.Segment("link", "the release", "https://example.org/r")),)),
    )
    html = parse(stub_page("home.html.j2", **build.home_context(trios_made_of(["pal-mnk-ber"]), content.latest_news(blocks))))
    item = html.by_id("news").find("li")
    assert item.find("strong").text() == "Lead." and item.find("a").get("href") == "https://example.org/r"
