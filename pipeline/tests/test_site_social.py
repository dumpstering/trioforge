"""The tags that make a link to the site a card in a chat or a post: Open Graph and the card of Twitter, on every page that can be shared, and the pictures they name.

A page names itself (title, description, canonical address, site name) in the same words in the head and in the tags, with the address of the production site in front, since a card is read by a
program that is not on the site. The description of a trio page is short (a card cuts it) and never names a new item: a card is read by a search engine and by a chat, and no switch of a visitor
can hide it. The picture of a card is the picture of the page's trio, or the one picture of every other page; each is a file of the build under ``social/``, a palette PNG with a budget of its own.
"""

from __future__ import annotations

import re
import struct
from types import SimpleNamespace

import pytest
from site_helpers import parse
from test_site_build import (
    PAGES,
    SITE_URL,
    page,
    read,
    site,  # noqa: F401  (a fixture of test_site_build: the build of the fixture, once for this module as well)
)
from test_site_cards import PICTURE_LIMIT
from test_site_home import FIVE, five, stub_page  # noqa: F401  (five: a build of five trios)

from trioforge.classes import CLASS_NAMES
from trioforge.site import build, cards, view

SOCIAL_PAGES = {**PAGES}  # home, trio, rules, sources, about, changelog; the item page and the 404 page are looked at by their own tests
DEFAULT_PICTURE = f"{SITE_URL}/social/default.png"


def metas(html) -> dict[str, str]:
    """The ``<meta>`` elements of the head that are Open Graph or Twitter tags (``property`` or ``name`` starting with ``og:`` or ``twitter:``), by that name."""
    found: dict[str, str] = {}
    for node in html.find_all("meta"):
        name = node.get("property") or node.get("name") or ""
        if name.startswith(("og:", "twitter:")):
            assert name not in found, f"{name} twice in one head"
            found[name] = node.get("content") or ""
    return found


def head_facts(html) -> tuple[str, str, str | None]:
    """The title, the description and the canonical address of a page, as its head says them."""
    title = html.find("title").text()
    description = next(m.get("content") for m in html.find_all("meta") if m.get("name") == "description")
    canonical = next((link.get("href") for link in html.find_all("link") if link.get("rel") == "canonical"), None)
    return title, description, canonical


def size_of(png: bytes) -> tuple[int, int]:
    return struct.unpack(">II", png[16:24])


@pytest.mark.parametrize("label", sorted(SOCIAL_PAGES))
def test_every_page_that_can_be_shared_has_the_tags_of_a_card_in_the_words_of_its_head(site, label):  # noqa: F811
    out, _ = site
    html = page(out, SOCIAL_PAGES[label])
    title, description, canonical = head_facts(html)
    tags = metas(html)
    assert tags["og:site_name"] == "TrioForge"
    assert tags["og:type"] == "website"
    assert tags["og:title"] == title
    assert tags["og:description"] == description
    assert canonical is not None and canonical.startswith(SITE_URL + "/")
    assert tags["og:url"] == canonical, "the address of the card is the canonical one, with the production site in front"
    picture = f"{SITE_URL}/social/pal-mnk-ber.png" if label == "trio" else DEFAULT_PICTURE
    assert tags["og:image"] == tags["twitter:image"] == picture
    assert (tags["og:image:width"], tags["og:image:height"]) == ("1200", "630")
    assert tags["twitter:card"] == "summary_large_image"


def test_every_address_in_the_tags_is_absolute_and_names_a_file_the_build_wrote(site):  # noqa: F811
    out, _ = site
    for label, name in SOCIAL_PAGES.items():
        for key, value in metas(page(out, name)).items():
            if key in ("og:url", "og:image", "twitter:image"):
                assert re.fullmatch(re.escape(SITE_URL) + r"/[^\s\"<>]*", value), f"{label}: {key} is {value!r}"
                if key != "og:url":
                    assert (out / value.removeprefix(SITE_URL + "/")).is_file(), f"{label}: {key} names {value}, which the build did not write"


def test_the_page_of_an_item_has_the_tags_and_the_picture_of_the_other_pages(site):  # noqa: F811
    out, _ = site
    first = sorted((out / "item").glob("*/index.html"))[0]
    html = parse(first.read_text(encoding="utf-8"))
    title, description, canonical = head_facts(html)
    tags = metas(html)
    assert (tags["og:title"], tags["og:description"], tags["og:url"]) == (title, description, canonical)
    assert canonical == f"{SITE_URL}/item/{first.parent.name}/"
    assert tags["og:image"] == tags["twitter:image"] == DEFAULT_PICTURE and tags["twitter:card"] == "summary_large_image"


def test_the_404_page_has_none_it_has_no_address_of_its_own(site):  # noqa: F811
    out, _ = site
    html = parse(read(out, "404.html"))
    assert metas(html) == {}, "it is shown at whatever address was asked for, so a card of it would name an address that is not its own"


def test_the_tags_are_in_the_head_before_the_stylesheet(site):  # noqa: F811
    out, _ = site
    text = read(out, PAGES["trio"])
    head = text[: text.index("</head>")]
    assert head.index('property="og:title"') < head.index('rel="stylesheet"')


def test_a_page_with_no_picture_has_the_small_card_and_a_page_with_no_canonical_address_has_no_card():
    plain = parse(stub_page("about.html.j2", page_title="About", page_description="Words.", canonical=f"{SITE_URL}/about/", issues_url=None, engine_remote=False, remote_privacy="x"))
    tags = metas(plain)
    assert tags["twitter:card"] == "summary" and not {"og:image", "twitter:image"} & tags.keys()
    bare = parse(stub_page("about.html.j2", page_title="About", page_description="Words.", canonical=None, issues_url=None, engine_remote=False, remote_privacy="x"))
    assert metas(bare) == {}


# ---- the pictures ---------------------------------------------------------------------------------------------------------------------------


def test_the_build_writes_the_picture_of_the_trio_and_the_picture_of_the_other_pages_inside_their_budget(site):  # noqa: F811
    out, summary = site
    assert build.LIMITS["social_image"] == PICTURE_LIMIT == 40 * 1024
    written = sorted(p.relative_to(out).as_posix() for p in (out / "social").glob("*"))
    assert written == ["social/default.png", "social/pal-mnk-ber.png"]
    for name in written:
        data = (out / name).read_bytes()
        assert data[:8] == cards.PNG_SIGNATURE and size_of(data) == (1200, 630)
        assert len(data) <= build.LIMITS["social_image"]
    assert summary.sizes["social_images"] == 2
    assert summary.sizes["social"] == sum((out / name).stat().st_size for name in written) <= build.LIMITS["social_total"]
    assert summary.sizes["largest_social"] == max((out / name).stat().st_size for name in written)


def test_the_picture_of_a_trio_is_made_from_the_names_of_its_classes_and_the_level_of_the_build(site):  # noqa: F811
    out, _ = site
    meta_level = int(re.search(r"level (\d+)", head_facts(page(out, PAGES["trio"]))[1]).group(1))
    names = [CLASS_NAMES[code] for code in ("PAL", "MNK", "BER")]
    assert (out / "social/pal-mnk-ber.png").read_bytes() == cards.trio_card(names, meta_level)
    assert (out / "social/default.png").read_bytes() == cards.default_card()


def test_every_trio_of_a_build_has_its_own_picture_and_the_list_of_the_files_says_so(five):  # noqa: F811
    pictures = {slug: (five.out / "social" / f"{slug}.png").read_bytes() for slug in FIVE}
    assert len(set(pictures.values())) == len(FIVE), "five trios, five pictures"
    assert all(len(data) <= build.LIMITS["social_image"] for data in pictures.values())
    for slug in FIVE:
        tags = metas(parse((five.out / "trio" / slug / "index.html").read_text(encoding="utf-8")))
        assert tags["og:image"] == f"{SITE_URL}/social/{slug}.png"
    assert five.summary.sizes["social_images"] == len(FIVE) + 1
    wrote = sorted(p.relative_to(five.out).as_posix() for p in (five.out / "social").glob("*"))
    assert wrote == sorted(["social/default.png", *(f"social/{slug}.png" for slug in FIVE)])


def test_the_site_file_list_counts_the_pictures_one_for_each_trio_and_the_one_for_the_other_pages():
    names = build.site_files([build.TrioFiles("pal-mnk-ber", ("tank",), (0, 4, 10)), build.TrioFiles("clr-shd-shm", ("tank",), (0, 4, 10))], assets=["assets/app-AAAAAAAA.js"], noindex=True)
    assert {name for name in names if name.startswith("social/")} == {"social/default.png", "social/pal-mnk-ber.png", "social/clr-shd-shm.png"}
    assert build.social_name("war-wiz-enc") == "social/war-wiz-enc.png"
    with pytest.raises(build.BuildError):
        build.social_name("../x")


def test_the_full_grid_with_its_pictures_stays_inside_the_budget_of_files_and_of_pictures():
    from itertools import combinations

    from trioforge.classes import CLASS_CODES

    slugs = ["-".join(code.lower() for code in trio) for trio in combinations(CLASS_CODES, 3)]
    assert len(slugs) == 560
    names = build.site_files([build.TrioFiles(slug, ("tank", "melee"), (0, 4, 10)) for slug in slugs], assets=["assets/app-AAAAAAAA.js"], item_pages=[f"w{90000 + n}" for n in range(3800)], noindex=False)
    assert sum(1 for name in names if name.startswith("social/")) == 561
    assert build.check_file_budget(names) <= build.LIMITS["files"]
    assert 561 * build.LIMITS["social_image"] > build.LIMITS["social_total"] > 561 * 20 * 1024, "the total is what the pictures of every trio need, with room, and less than every picture at its own limit"


def budget_check(extra: dict[str, bytes]) -> dict[str, int]:
    files = {"trio/pal-mnk-ber/index.html": b"<html></html>", "assets/app-AAAAAAAA.js": b"let a=1;", **extra}
    return build.check_budgets(files, trio_pages=["trio/pal-mnk-ber/index.html"], first_load_assets={"trio/pal-mnk-ber/index.html": ["assets/app-AAAAAAAA.js"]})


def test_a_picture_over_its_budget_or_of_the_wrong_size_or_of_no_page_is_refused_naming_the_file():
    good = cards.default_card()
    sizes = budget_check({"social/default.png": good})
    assert sizes["social_images"] == 1 and sizes["social"] == sizes["largest_social"] == len(good)
    over = good + b"\0" * (build.LIMITS["social_image"] - len(good) + 1)
    with pytest.raises(build.BudgetError, match=r"the picture social/default\.png is 40\.\d KB \(limit 40 KB\)"):
        budget_check({"social/default.png": over})
    small = cards.write_png(10, 10, [(0, 0, 0)], bytes(100))
    with pytest.raises(build.BudgetError, match=r"social/pal-mnk-ber\.png is not a PNG of 1200 by 630 pixels"):
        budget_check({"social/pal-mnk-ber.png": small})
    with pytest.raises(build.BudgetError, match=r"social/stray\.png is in the folder of the pictures of the cards and is the picture of no page"):
        budget_check({"social/stray.png": good})


def test_the_pictures_together_are_held_to_a_budget_of_their_own():
    files = {f"social/{a}{b}{c}-aaa-aaa.png": cards.default_card() for a in "ab" for b in "ab" for c in "ab"}
    assert budget_check(files)["social_images"] == 8
    heavy = {name: data + b"\0" * (build.LIMITS["social_image"] - len(data)) for name, data in files.items()}
    many = {f"social/{a}{b}{c}-aaa-bbb.png": data for (a, b, c, data) in ((a, b, c, next(iter(heavy.values()))) for a in "abcdefghijklmnopqrstuvwxyz" for b in "ab" for c in "abcdefghij")}
    with pytest.raises(build.BudgetError, match=r"the pictures of the cards are [\d.]+ MB in all \(limit 12 MB\)"):
        budget_check(many)


# ---- the description of a trio page -------------------------------------------------------------------------------------------------


def test_the_description_of_a_trio_page_is_one_short_card_text_with_the_classes_the_level_the_build_the_tier_and_some_items(site):  # noqa: F811
    out, _ = site
    html = page(out, PAGES["trio"])
    _, description, _ = head_facts(html)
    assert len(description) <= view.TRIO_DESCRIPTION_MAX == 160
    assert "Paladin / Monk / Berserker" in description and "level 50" in description
    assert "Tank" in description and "+4" in description
    kit = [row.find("a").text() for row in html.by_id("kit-body").find_all("tr") if row.find_all("a")]
    named = [name for name in kit if name in description]
    assert 1 <= len(named) <= 3, "two or three of the items of the default kit, and no more"


def test_the_description_leaves_out_what_does_not_fit_and_names_no_item_when_no_name_fits():
    class Item:
        def __init__(self, key, name):
            self.key, self.name = key, name

    long_name = "The Hammer of a Thousand Unspeakably Long Names of the Ancient Dwarven Smiths of the Deep"
    kit = [None] * 22
    kit[20], kit[13], kit[0] = Item("w1", long_name), Item("w2", "Plain Vest"), Item("w3", "Iron Helm")
    scenario = SimpleNamespace(kit=tuple(kit), role="tank", tier=11)
    text = view.description(scenario, "Paladin / Monk / Berserker", 55)
    assert len(text) <= 160
    assert long_name not in text, "a name that does not fit is dropped, and so are the ones after it"
    only = SimpleNamespace(kit=tuple([None] * 20 + [Item("w1", long_name), None]), role="tank", tier=11)
    bare = view.description(only, "Paladin / Monk / Berserker", 55)
    assert len(bare) <= 160 and long_name not in bare and "Paladin / Monk / Berserker" in bare, "with no name that fits the text names none"


def test_the_description_never_names_a_new_item():
    class Item:
        def __init__(self, key, name):
            self.key, self.name = key, name

    kit = [None] * 22
    kit[20], kit[13], kit[0] = Item("w1", "Kunark Blade"), Item("w2", "Plain Vest"), Item("w3", "Iron Helm")
    scenario = SimpleNamespace(kit=tuple(kit), role="tank", tier=11)
    text = view.description(scenario, "Paladin / Monk / Berserker", 55, new={"w1"})
    assert "Kunark Blade" not in text and "Plain Vest" in text and "Iron Helm" in text
