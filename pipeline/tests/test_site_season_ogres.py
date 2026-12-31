"""The festival's third look: the two ogres, the vines down both sides of a wide window, the lit border of the page, the slim vine round the inner boxes, and the pair of ogres in the footer.

What is held here, before the stylesheet draws any of it: which files the art has and at what size (the ogres at their own size, never scaled), what the pages carry for them (decoration that nothing reads, in the
first block of every page and in the header and the footer), that the pair in the footer is a picture the browser loads late and that has its size, and what the stylesheet says about where each piece is drawn: the
ogres at the top corners of the first block (their busts where the window is narrower, and a phone's in the header), the vines at the sides of a wide window only, and the border of the page and of the boxes without
a change of any size. The places in a browser are tests-e2e/season-ogres.spec.mjs.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from site_helpers import parse
from test_site_build import NOT_FOUND, PAGES, page, site  # noqa: F401  (site: the build of the fixture, once for this module as well)
from test_site_season_pages import SITE_CSS, TEMPLATES, UNDER, css_rules, under  # noqa: F401

from trioforge.site import art, build

REPO = Path(__file__).resolve().parents[2]
STATIC = REPO / "pipeline" / "trioforge" / "site" / "static"
ART = STATIC / "art"
OGRES = {"yule-ogre-a": (128, 128), "yule-ogre-b": (160, 160), "yule-ogre-a-bust": (64, 64), "yule-ogre-b-bust": (64, 64)}
PIECES = {
    **OGRES,
    "yule-ogres-pair": (224, 144), "yule-side-base": (40, 256), "yule-side-flames": (320, 256), "yule-side-still": (40, 256), "yule-side-knot": (48, 56), "yule-border-lit-top": (224, 224), "yule-panel-border": (48, 48),
}
SIDE = "(min-width: 90rem)"


def manifest() -> dict:
    return json.loads((ART / "manifest.json").read_text(encoding="utf-8"))["assets"]


def png_size(name: str) -> tuple[int, int]:
    data = (ART / f"{name}.png").read_bytes()
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


# ---- the art ---------------------------------------------------------------------------------------------------------------------------------------------------------


def test_the_new_pieces_are_festive_art_at_the_size_the_artist_drew_them_and_the_ogres_are_never_scaled():
    listed = manifest()
    for name, size in PIECES.items():
        assert name in listed and listed[name]["season"] == "yule", name
        assert png_size(name) == size, f"{name}: the file is the size the artist drew"
        assert list(listed[name]["size"]) == list(size), name
    for name in (*OGRES, "yule-ogres-pair", "yule-side-knot", "yule-border-lit-top", "yule-panel-border"):
        assert listed[name].get("scale", 1) == 1, f"{name}: a whole number of times its size, and one for a figure"
    assert "switch" not in {key for name in PIECES for key in listed[name]}, "the vines are not an effect: they are drawn with the art"


def test_the_gift_bringer_the_candles_of_the_home_page_picture_and_the_small_swag_are_in_the_art_with_their_files():
    listed = manifest()
    for name, size in (("yule-santa", (73, 113)), ("yule-hero-border", (160, 160)), ("yule-swag-small", (160, 28))):
        assert name in listed and listed[name]["season"] == "yule" and (ART / f"{name}.png").is_file() and png_size(name) == size, name
    assert "yule-border" in listed, "the plain vine frame stays, for the home page's picture on a phone"
    assert listed["yule-swag-small"]["kind"] == "still" and not [k for k in listed if k.startswith("yule-swag-small-")], "the swag is the still picture: nothing of it moves, so no layer of flames is shipped"
    assert listed["yule-santa"].get("scale", 2) == 2 and listed["yule-santa"]["crop"] == "auto"


def test_the_festive_art_is_inside_its_budget_and_the_decision_log_gives_what_it_weighs_and_what_a_phone_loads():
    festive = sum((ART / f"{name}.png").stat().st_size for name in art.season_assets())
    assert festive <= art.SEASON_BUDGET_BYTES == build.LIMITS["season_art"]
    log = " ".join((REPO / "docs" / "DECISIONS.md").read_text(encoding="utf-8").split())
    stated = re.findall(r"[Tt]he festive pictures weigh ([\d,]+) bytes", log)
    assert stated and int(stated[-1].replace(",", "")) == festive, f"the newest line of the decision log says {stated[-1:]} and the PNGs weigh {festive}"
    assert "What a phone loads in season" in log.split(f"weigh {stated[-1]} bytes")[-1][:1200], "and the same line says what a phone loads"


# ---- what the pages carry --------------------------------------------------------------------------------------------------------------------------------------------


def festive_spans(node) -> list[str]:
    return [next(c for c in n.classes if c.startswith("art-yule-")) for n in node.iter() if n.tag == "span" and "art" in n.classes and any(c.startswith("art-yule-") for c in n.classes)]


def test_every_page_has_the_two_ogres_and_their_busts_right_after_its_first_heading_and_the_header_has_the_busts_for_a_phone(site):  # noqa: F811
    out, _ = site
    for name in [*PAGES.values(), NOT_FOUND, "item/w90001/index.html"]:
        html = page(out, name)
        main = html.find("main")
        heading = main.find("h1")
        siblings = [n for n in heading.parent.iter() if n.parent is heading.parent]  # (the head of a trio page holds its heading; the other pages' heading is a child of the main)
        assert heading.parent is main or "page-head" in heading.parent.classes, name
        if name.startswith("item/"):
            # the page of an item is the one where they come before the heading: its heading is short and the facts under it are a grid of a few lines, which the figures flank (160 px beside a heading and a grid of 127 px: the block is 37 px
            # lower, where after the heading it would be 93); what comes after the grid begins below them
            start = siblings.index(heading) - 4
            assert start == 0, f"{name}: the four spans are the first things of the main"
        else:
            start = siblings.index(heading) + 1
            assert siblings.index(heading) == 0, f"{name}: the heading is the first thing of its block"
        first = siblings[start : start + 4]
        assert [c for n in first for c in n.classes if c.startswith("art-yule-")] == ["art-yule-ogre-a", "art-yule-ogre-b", "art-yule-ogre-a-bust", "art-yule-ogre-b-bust"], f"{name}: after the heading, so that the heading keeps its width and the figures flank the words that follow it (before it on the page of an item)"
        for node in first:
            assert node.tag == "span" and node.get("aria-hidden") == "true" and node.text(skip_hidden=False) == "", name
            assert not any(node.has(attribute) for attribute in ("tabindex", "href", "id", "role", "title", "alt", "onclick", "style")), name
        header = [n for n in html.find("header").iter() if "art-in-header" in n.classes]
        assert [c for n in header for c in n.classes if c.startswith("art-yule-")] == ["art-yule-ogre-a-bust", "art-yule-ogre-b-bust"], name
        assert not [n for n in html.find("footer").iter() if "art-yule-ogre-a" in n.classes], "the footer has the pair, one picture"


def test_the_footer_has_the_pair_as_one_picture_that_loads_late_in_a_box_of_its_own_size_and_says_nothing(site):  # noqa: F811
    out, _ = site
    for name in [*PAGES.values(), NOT_FOUND, "item/w90001/index.html"]:
        html = page(out, name)
        footer = html.find("footer")
        pictures = footer.find_all("img")
        assert len(pictures) == 1, name
        picture = pictures[0]
        assert (picture.get("alt"), picture.get("width"), picture.get("height"), picture.get("loading"), picture.get("decoding")) == ("", "224", "144", "lazy", "async"), name
        assert re.fullmatch(r"/assets/yule-ogres-pair-[A-Z0-9]{8}\.png", picture.get("src")) and (out / picture.get("src").lstrip("/")).is_file(), name
        assert not any(picture.has(attribute) for attribute in ("tabindex", "id", "title", "style", "usemap")) and picture.parent.get("aria-hidden") == "true" and "foot-ogres" in picture.parent.classes
        assert not [a for a in picture.ancestors() if a.tag in ("a", "button")], "never a link"
        before = [n for n in footer.iter() if n.tag == "p"][0]
        assert list(footer.iter()).index(picture) < list(footer.iter()).index(before), "above the footer's words"
        assert not [n for n in html.find("body").iter() if n.tag == "img" and n is not picture], f"{name}: no other picture is an img"


def test_the_about_page_has_the_two_busts_beside_the_paragraph_that_says_who_makes_the_site(site):  # noqa: F811
    out, _ = site
    html = page(out, PAGES["about"])
    block = html.find(cls="who")
    assert block is not None and [c for n in block.iter() if n.tag == "span" for c in n.classes if c.startswith("art-yule-")] == ["art-yule-ogre-a-bust", "art-yule-ogre-b-bust"]
    assert [n.tag for n in block.iter() if n.parent is block] == ["span", "span", "p"] and block.find("p").text().startswith("TrioForge is a fan project")
    assert all(n.get("aria-hidden") == "true" and "art-in-about" in n.classes for n in block.iter() if n.tag == "span")
    assert [n for n in html.find("main").iter() if "who" in n.classes] == [block], "only here"


# ---- where the stylesheet draws them ---------------------------------------------------------------------------------------------------------------------------------


def rules_naming(text: str):
    return [(media, selector, body) for media, selector, body in SITE_CSS if text in selector or text in body]


def test_the_ogres_stand_at_the_top_corners_of_the_first_block_the_figures_from_75_rem_and_their_busts_below_it_and_a_phones_in_the_header():
    shown = {(media, sel): body for media, sel, body in SITE_CSS if under(sel) and "ogre" in sel and "display: block" in body}
    sprites = ("@media (min-width: 75rem)",)
    busts = ("@media (min-width: 37.51rem) and (max-width: 74.99rem)",)
    lost = ("@media (min-width: 75rem)",)
    for name, side in (("a", "left"), ("b", "right")):
        body = shown[(sprites, f'{UNDER} main:not([data-page="notfound"]) > .art-yule-ogre-{name}, {UNDER} .page-head > .art-yule-ogre-{name}')]
        assert f"float: {side}" in body, (name, "beside the words of the first lines, which go between the two")
        body = shown[(busts, f"{UNDER} :is(main, .page-head) > .art-yule-ogre-{name}-bust")]
        assert f"float: {side}" in body, (name, "the bust, where the window is narrower")
        body = shown[(lost, f'{UNDER} main[data-page="notfound"] > .art-yule-ogre-{name}-bust')]
        assert f"float: {side}" in body, (name, "the 404 page has the busts at every width above a phone's: its scenes stand beside floats for their whole height")
    header = {media: body for (media, sel), body in shown.items() if "art-in-header" in sel}
    assert list(header) == [("@media (max-width: 37.5rem)",)] or all("max-width: 37.5rem" in m[0] for m in header), "a phone has the busts in the header"
    for _media, sel, body in SITE_CSS:
        if under(sel) and "art-yule-ogre" in sel and "display: block" in body:
            assert "pointer-events: none" in body or "float:" in body, sel  # (a float takes no click either: it is a picture of the page, and a span; the header's busts say it)
    assert [body for _m, sel, body in SITE_CSS if sel == f"{UNDER} :is(.art-yule-ogre-a, .art-yule-ogre-b, .art-yule-ogre-a-bust, .art-yule-ogre-b-bust, .art-yule-santa)"] == ["display: none;"], "none anywhere unless a rule says where"


def test_the_ogres_feet_are_on_one_line_and_nothing_flows_over_them():
    a = next(body for _m, sel, body in SITE_CSS if sel == f'{UNDER} main:not([data-page="notfound"]) > .art-yule-ogre-a, {UNDER} .page-head > .art-yule-ogre-a')
    b = next(body for _m, sel, body in SITE_CSS if sel == f'{UNDER} main:not([data-page="notfound"]) > .art-yule-ogre-b, {UNDER} .page-head > .art-yule-ogre-b')
    assert "margin: calc((var(--art-yule-ogre-b-h, 0) - var(--art-yule-ogre-a-h, 0)) * var(--yule-ogre) * var(--art-m, 1) * 1px) " in a, "the smaller stands as much lower as it is shorter, at the scale of the figures: the feet are on one line"
    assert "margin: 0 " in b
    assert not [1 for _m, sel, body in SITE_CSS if "art-yule-ogre" in sel and re.search(r"(?<![-\w])(?:width|height|min-height|padding-top|top):", body) and "art-in-header" not in sel], "the size of a figure is its own (art.css), and none takes room of its own"


def test_the_vines_down_both_sides_are_for_a_wide_window_only_so_a_phone_never_asks_for_their_files():
    named = [(media, sel) for media, sel, body in SITE_CSS if "--art-yule-side" in body or "--art-yule-side" in sel]
    assert named, "the vines are drawn"
    for media, sel in named:
        assert any(SIDE in m for m in media), f"{sel}: its files are named only in a window of 90 rem and more ({media})"
    assert not [1 for media, sel in named if any("max-width" in m for m in media) and not any("prefers-reduced-motion" in m for m in media)]
    both = [(media, sel, body) for media, sel, body in SITE_CSS if sel in (f"{UNDER}::before, {UNDER}::after", f"{UNDER}::before", f"{UNDER}::after")]
    assert both, "the vines are the pseudo-elements of the root, which the page's box does not hold"
    assert any("pointer-events: none" in body and "position: absolute" in body for _m, _s, body in both)


def test_the_vines_are_still_where_the_page_has_no_room_for_another_moving_thing_and_for_a_visitor_who_asked_for_no_motion():
    still = [(media, sel, body) for media, sel, body in SITE_CSS if "art-yule-side-still" in body]
    assert any("prefers-reduced-motion" in m for media, _s, _b in still for m in media), "no motion: the still picture, and the flames are not asked for"
    stops = [body for media, sel, body in SITE_CSS if any("prefers-reduced-motion" in m and "min-width: 90rem" in m for m in media) and "::before" in sel and ":not([data-motion=\"on\"])" in sel]
    assert stops and all("animation: none" in body for body in stops), "and nothing moves: the rule that stops every animation is for the root's descendants, and the root's own pseudo-elements are none of them"
    assert any(':has(main:is([data-page="home"], [data-page="trio"]))' in sel for _m, sel, _b in still), "the home and the trio page have no room under the limit of moving things: the vines there are still"


def test_the_vines_and_their_knots_are_drawn_at_the_strings_scale_which_the_art_doubles_again_on_a_very_wide_window():
    """One art pixel of the vine is one of the string's and one of the corner's, at every width where the vine is (2 from 90 rem, where the vine begins, and --art-m doubles all of them from 150 rem): a vine at the half of the string's scale
    beside the leaves of the corner showed two scales of pixel art in one corner."""
    scales = [(media, body) for media, sel, body in SITE_CSS if "--yule-side-s:" in body]
    assert [(media, re.search(r"--yule-side-s: (\d+);", body).group(1)) for media, body in scales] == [(("@media (min-width: 90rem)",), "2")], "set once, from the width where the vines begin, and never again"
    strings = {value for _m, sel, body in SITE_CSS if f"{UNDER} .art-yule-corner" in sel.split(", ") for value in re.findall(r"--art-s: (\d+);", body)}
    assert strings == {"1", "2"} and not [1 for media, body in scales if re.search(r"--yule-side-s: 1", body)], "the string's own scale on a window of 56 rem and more is 2, the vine's"
    sized = [body for _m, sel, body in SITE_CSS if f"{UNDER}::before, {UNDER}::after" == sel or sel in (f"{UNDER}::before",)]
    assert sized and all("var(--yule-side-s)" in body or "--yule-side-s" not in body for body in sized)


def test_the_border_of_the_page_is_the_lit_one_and_the_homepage_picture_has_the_plain_frame_and_the_inner_boxes_get_the_slim_vine_without_a_change_of_size():
    page_border = [body for _m, sel, body in SITE_CSS if sel == f"{UNDER} .has-yule-border-lit-top main.wrap"]
    assert page_border and "var(--art-yule-border-lit-top, none)" in page_border[0] and "var(--art-yule-border-lit-top-slice, 0)" in page_border[0]
    assert not [1 for _m, sel, body in SITE_CSS if under(sel) and "border-image" in body and "yule-border-f" in body], "the page's border does not move: the limit of moving things leaves it no room"
    frame = [body for _m, sel, body in SITE_CSS if sel == f"{UNDER} .has-yule-border .shot-yule-hero"]
    assert frame and "var(--art-yule-border, none)" in frame[0] and "candle" not in frame[0] and "padding: 0;" in frame[0] and "18px" not in frame[0], "a plain frame, with no strip for candles"
    panels = [(sel, body) for _m, sel, body in SITE_CSS if under(sel) and "--art-yule-panel-border" in body]
    assert panels, "the inner boxes have the vine"
    for sel, body in panels:
        assert "border-image-outset" in body and "border-image-width" in body, sel
        assert not re.search(r"(?<![-\w])(?:border-width:\s*(?!0;)|padding(?:-[a-z]+)?:|margin(?:-[a-z]+)?:|width:|height:|border:)", body), f"{sel}: the box keeps its size: the vine is drawn outside it"
    chosen = " ".join(sel for sel, _ in panels)
    assert "table" not in chosen and "kit" not in chosen, "no data table, and not the kit table"


# ---- the figures at twice their size, the gift bringer, the swag, the lit frame, and the points of review -----------------------------------------------------------------


def test_the_figures_are_at_twice_their_size_from_110_rem_and_the_stylesheets_own_doubling_takes_over_from_150_rem_so_never_at_four_times():
    scale = {media: re.search(r"--yule-fig: (\d)", body).group(1) for media, sel, body in SITE_CSS if sel == UNDER and "--yule-fig:" in body}
    assert scale == {(): "1", ("@media (min-width: 110rem)",): "2", ("@media (min-width: 150rem)",): "1"}, "a whole scale, and --art-m (2 from 150 rem) makes the one of 150 rem twice"
    assert [body for _m, sel, body in SITE_CSS if sel == f"{UNDER} :is(.art-yule-ogre-a, .art-yule-ogre-b)"] == ["--art-s: var(--yule-ogre);"], "the ogres have a scale of their own, the figures' by default"
    assert [body for _m, sel, body in SITE_CSS if sel == f"{UNDER} .art-yule-santa" and "--art-s" in body] == ["--art-s: var(--yule-fig);"], "and the gift bringer the figures'"
    assert [re.sub(r"\s+", " ", body) for _m, sel, body in SITE_CSS if sel == UNDER and "--yule-ogre:" in body] == ["--yule-fig: 1; --yule-ogre: var(--yule-fig);"], "the ogres' scale is the figures' by default"
    home = {media: re.search(r"--yule-ogre: ([\d.]+)", body).group(1) for media, sel, body in SITE_CSS if sel == f'{UNDER} main[data-page="home"]' and "--yule-ogre:" in body}
    assert home == {("@media (min-width: 110rem)",): "1", ("@media (min-width: 150rem)",): "0.5"}, "on the home page the ogres stay at their own size (the half of --art-m's 2 from 150 rem): the middle column has the room for the sleigh picture whole and for the title banner, which are not smaller than they were"
    banner = next(body for _m, sel, body in SITE_CSS if sel == f'{UNDER} main[data-page="home"] > .yule-banner')
    assert "* var(--yule-ogre) * var(--art-m, 1) * 1px - 1.4rem" in banner, "the title banner keeps clear of the figures at their scale"


def test_the_festive_pictures_of_the_fuller_look_are_drawn_where_they_cover_nothing():
    where = f"{UNDER} .has-yule-swag-small main:is({SWAG_PAGES}) h2:not(.sr-only)"
    swag = [body for _m, sel, body in SITE_CSS if sel == f"{where}::after"]
    assert len(swag) == 1 and "position: absolute" in swag[0] and "pointer-events: none" in swag[0] and "right: 10rem" in swag[0], "inside the bar, at its right, clear of the button that some bars have"
    assert not re.search(r"(?<![-\w])(?:margin-(?:bottom|top)|height|padding)[^;]*;", " ".join(b for _m, sel, b in SITE_CSS if sel == where)), "the bar itself takes no room for it"
    assert [media for media, sel, _b in SITE_CSS if sel == f"{where}::after"] == [("@media (min-width: 80rem)",)], "a window of 80 rem and more only: below it a long heading would meet it, and a phone's bar has no room at its right"
    assert not [1 for _m, sel, body in SITE_CSS if "swag" in sel and "animation" in body], "nothing of it moves"
    lit = {media: body for media, sel, body in SITE_CSS if sel == f"{UNDER} .has-yule-hero-border .shot-yule-hero"}
    assert list(lit) == [("@media (min-width: 37.51rem)",)] and "padding-top: calc(18px * var(--yule-s) * var(--art-m, 1))" in lit[("@media (min-width: 37.51rem)",)], "the candles' strip is room the frame takes, where a window is wider than a phone's: a phone's box is the plain picture's, no taller"
    assert [m for m, sel, body in SITE_CSS if sel == f"{UNDER} main > dl.pairs"] == [("@media (min-width: 75rem)",)], "the grid of the facts of an item has columns that fit beside the figures"
    assert [body for _m, sel, body in SITE_CSS if sel == f"{UNDER} main > dl.pairs + *"] == ["clear: both;"], "and what comes after it begins below them (the table of tiers is a region that scrolls, and would be as narrow as the room beside them)"
    assert not [1 for _m, sel, body in SITE_CSS if sel.endswith("dl.pairs") and "clear:" in body], "while it stands beside them, as the words do"


SWAG_PAGES = '[data-page="home"], [data-page="trio"], [data-page="about"], [data-page="item"], [data-page="sources"], [data-page="notfound"]'


def test_the_swag_is_only_on_the_pages_whose_headings_are_all_written_by_hand_and_short_so_that_no_heading_can_meet_it():
    """The swag is 160 px at 10 rem from the end of a bar: a heading reaches it only if it is longer than about 40 rem. Every heading of a page the swag is on is a fixed text of at most 32 characters (the longest is "Upgrade from the
    gear you have"); the pages whose headings are made from data (the Changelog's, dated and as long as the release they name, and the Rules', the titles of groups) are left out, here and in the stylesheet, so that a longer heading
    cannot be added to a page that has the swag without this test saying so."""
    pages = {}
    for path in sorted(TEMPLATES.glob("*.html.j2")):
        text = path.read_text(encoding="utf-8")
        headings = re.findall(r"<h2\b[^>]*>(.*?)</h2>", text)
        if not headings:
            continue
        match = re.search(r'data-page="([a-z]+)"', text)
        page_name = match.group(1) if match else "trio"  # (the form of the upgrade section is a part of the trio page)
        pages.setdefault(page_name, []).extend(headings)
    dynamic = {name for name, headings in pages.items() if any("{{" in h or "{%" in h for h in headings)}
    assert dynamic == {"changelog", "rules", "zone"}, "the headings made from data are the Changelog's, the Rules' and the headings of the kinds of source on a zone's page (a new one is a page to leave out, or to make static)"
    # the pages that came after the swag, each decided here: the page of a zone has headings made from data (above); the index of the zones and the trio finder have fixed short headings and are left without it, the first of the finder
    # being for a screen reader alone and the index being a list of links that a swag on each bar would only crowd. (The search, the list of the items and the glossary have no h2 of their own to put it on.)
    left_without = {"zones", "trios"}
    allowed = set(re.findall(r'data-page="([a-z]+)"', SWAG_PAGES))
    assert not left_without & allowed, "the pages left without the swag are not in the rule of the swag"
    assert allowed == set(pages) - dynamic - left_without, "the swag is on every page whose headings are fixed and that has not been left without it, and on no other"
    for name in allowed:
        for heading in pages[name]:
            assert len(re.sub(r"<[^>]+>", "", heading)) <= 32, f"{name}: \"{heading}\" is longer than a heading that the swag may stand beside"
    selector = f"{UNDER} .has-yule-swag-small main:is({SWAG_PAGES}) h2:not(.sr-only)::after"
    assert [sel for _m, sel, _b in SITE_CSS if "swag" in sel and "::after" in sel] == [selector], "the one rule of the swag names those pages, and no other"


def test_the_busts_of_a_phone_are_narrow_enough_to_clear_the_links_of_the_menu_in_a_window_with_a_scrollbar():
    body = next(body for _m, sel, body in SITE_CSS if sel == f"{UNDER} .site-header > .art-in-header")
    assert "width: 50px" in body and "background-position: -7px 0" in body and "height: 56px" in body, "the picture is cut at the sides, where a bust has the room to spare"
    assert any("right: calc(1rem + 50px + 2px)" in b for _m, sel, b in SITE_CSS if sel == f"{UNDER} .site-header > .art-yule-ogre-a-bust")


def test_the_comment_of_the_page_script_says_each_button_is_in_the_page_once():
    text = (REPO / "pipeline" / "trioforge" / "site" / "static" / "season.js").read_text(encoding="utf-8")
    assert "each is in the page twice" not in text and "each is in the page once" in text


def test_the_gift_bringer_is_a_span_in_the_opening_words_of_the_home_page_and_on_no_other_page(site):  # noqa: F811
    out, _ = site
    for name in [*PAGES.values(), NOT_FOUND, "item/w90001/index.html"]:
        html = page(out, name)
        santa = [n for n in html.find("main").iter() if "art-yule-santa" in n.classes]
        if name == PAGES["home"]:
            assert len(santa) == 1 and santa[0].parent.tag == "p" and "lead" in santa[0].parent.classes and santa[0].get("aria-hidden") == "true" and santa[0].text(skip_hidden=False) == "", name
        else:
            assert santa == [], name
