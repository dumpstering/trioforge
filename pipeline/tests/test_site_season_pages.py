"""The pages and the stylesheet of the festive art: what markup a page has for it (only where the asset is part of the site, decoration only, no box outside the season), the button that turns it off, and the
rules of ``site.css`` that are all under the season's attribute.

The site has no festive art yet, so most of these tests make the pages as a site with all of it would, by saying that every festive asset is part of the site (``art._assets``); the last ones read the committed
files. The rules that draw the pictures themselves are art.css's, written by ``scripts/art_process.py`` (tests in test_site_season_art.py); the rules of the slots, where each picture stands, are the stylesheet's.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from site_helpers import parse
from test_art_process import art_process
from test_site_build import PAGES, page, site  # noqa: F401  (site: the build of the fixture, once for this module as well)
from test_site_home import stub_page, trios_made_of

from trioforge.site import art, build, season

REPO = Path(__file__).resolve().parents[2]
STATIC = REPO / "pipeline" / "trioforge" / "site" / "static"
TEMPLATES = REPO / "pipeline" / "trioforge" / "site" / "templates"
UNDER = ':root[data-season="yule"]'

#: the slots the pages have for festive art, and the asset of each
SLOTS = ("candle-teal", "candle-gold", "garland", "hero", "corner", "mistletoe", "santa", "team", "lights-base", "lights-flames", "lights-still", "border", "emblem", "wreath", "gift", "wolf", "city", "banner-base", "banner-lights", "banner-still", "ogre-a", "ogre-b", "ogre-a-bust", "ogre-b-bust")
#: the pictures that are no markup of their own: the stylesheet draws them from the asset's properties (a rule of the heading's, the border of a box, the snow's layers, the spoiler row's gift, the open mouth)
NO_SPAN = {"garland", "border", "hero-border", "swag-small", "border-lit-top", "panel-border", "gift-small", "snow-1", "snow-2", "snow-3", "motes-1", "motes-2", "motes-3", "side-base", "side-flames", "side-still", "side-knot", "ogres-pair"}
ALL = frozenset({"emblem", "torch", "hero-trio", "treetop-village", "hyenamen", "mail", "dwarf", "race-froglok", "race-dwarf", "city-gate", "campfire", *(f"yule-{slot}" for slot in SLOTS), *(f"yule-{name}" for name in NO_SPAN)})


def festive_page(monkeypatch, template: str, **extra) -> str:
    monkeypatch.setattr(art, "_assets", lambda: ALL)
    extra.setdefault("art_files", {"yule-ogres-pair": "/assets/yule-ogres-pair-AAAAAAAA.png"})
    live = trios_made_of(["pal-mnk-ber"])
    context = {"home.html.j2": build.home_context, "notfound.html.j2": build.notfound_context}[template](live)
    return stub_page(template, **context, **extra)


def festive_nodes(html):
    return [n for n in html.iter() if any(c.startswith(("art-yule-", "shot-yule-")) for c in n.classes)]


# ---- the markup: only where the asset is, decoration only -------------------------------------------------------------------------------------------------------------


def test_a_site_with_no_festive_art_has_none_of_its_markup_and_only_the_hidden_button_more_than_it_had(monkeypatch):
    here = art._assets()
    monkeypatch.setattr(art, "_assets", lambda: frozenset(name for name in here if not name.startswith("yule-")))
    live = trios_made_of(["pal-mnk-ber"])
    for template, context in (("home.html.j2", build.home_context(live)), ("notfound.html.j2", build.notfound_context(live))):
        text = stub_page(template, **context)
        assert "yule" not in text and "has-yule" not in text, template
        html = parse(text)
        assert festive_nodes(html) == [] and not html.find("body").get("class")


def test_a_page_has_a_span_for_each_festive_picture_the_site_has_and_nothing_else_of_it(monkeypatch):
    home = parse(festive_page(monkeypatch, "home.html.j2"))
    lost = parse(festive_page(monkeypatch, "notfound.html.j2"))
    for html, name in ((home, "home"), (lost, "notfound")):
        spans = [n for n in festive_nodes(html) if n.tag == "span"]
        counts = {slot: sum(1 for n in spans if f"art-yule-{slot}" in n.classes) for slot in SLOTS}
        assert counts == {
            "candle-teal": 1, "candle-gold": 1, "garland": 0, "hero": 1 if name == "home" else 0, "corner": 2, "mistletoe": 2, "santa": 1 if name == "home" else 0, "team": 0, "lights-base": 1, "lights-flames": 1, "lights-still": 1, "border": 0,
            "ogre-a": 1, "ogre-b": 1, "ogre-a-bust": 2, "ogre-b-bust": 2, "emblem": 1, "wreath": 1, "gift": 1, "wolf": 1, "city": 1 if name == "notfound" else 0,
            "banner-base": 1 if name == "home" else 0, "banner-lights": 1 if name == "home" else 0, "banner-still": 1 if name == "home" else 0,
        }, name  # (the garland and the border are rules of the stylesheet's, with no span; the hero and the city are in a figure; the wolf, standing still, takes the sleigh team's place; the city is a scene of the 404 page; the mistletoe is twice: it hangs from the header, and stands at the foot of the page beside the pair of ogres where the header is a bar)
        mirrored = [n for n in spans if "art-mirror" in n.classes]
        assert sorted(next(c for c in n.classes if c.startswith("art-yule-")) for n in mirrored) == ["art-yule-corner"], name
        assert html.find("body").get("class") == "has-yule-garland has-yule-lights-base has-yule-border-lit-top has-yule-border has-yule-hero-border has-yule-swag-small has-yule-gift-small has-yule-side-base has-yule-panel-border", name
        assert {"has-yule-candle-teal", "has-yule-candle-gold"} <= html.find(cls="brand-row").classes and "has-yule-emblem" in html.find(cls="brand").classes, name
        band = html.find_all("div", cls="yule-lights")
        assert len(band) == 1 and band[0].get("aria-hidden") == "true" and "has-still" in band[0].classes and [s.get("class").split()[1] for s in band[0].find_all("span")] == ["art-yule-lights-base", "art-yule-lights-flames", "art-yule-lights-still"], name
        assert not [n for n in html.iter() if "yule-fx" in n.classes or "yule-snow" in n.classes or "yule-motes" in n.classes], f"{name}: no page carries the layers of an effect: the script makes them when the visitor chooses one"
    assert "has-yule-hero" in home.find(cls="intro").classes and [f.classes for f in home.find_all("figure", cls="shot-yule-hero")] == [{"shot", "shot-yule-hero"}]
    assert not lost.find_all("figure", cls="shot-yule-hero") and "intro" not in {c for n in lost.find("main").iter() for c in n.classes}


def test_every_festive_span_is_decoration_that_nothing_reads_and_nothing_can_focus_or_follow(monkeypatch):
    for template in ("home.html.j2", "notfound.html.j2"):
        html = parse(festive_page(monkeypatch, template))
        for node in festive_nodes(html):
            if node.tag == "span":
                assert (node.get("aria-hidden") == "true" or any(a.get("aria-hidden") == "true" for a in node.ancestors())) and node.text(skip_hidden=False) == "" and "art" in node.classes, node.classes  # (a layer of the string of lights is in a band that is hidden itself)
                assert not any(node.has(attribute) for attribute in ("style", "tabindex", "href", "id", "role", "title", "alt", "onclick")), node.classes
                assert list(node.iter()) == [], "it has nothing inside"
            else:  # (the picture of the home page: a scene, with no caption to read, so hidden from assistive technology as its picture is)
                assert node.tag == "figure" and node.get("aria-hidden") == "true" and node.find_all("figcaption") == []


def test_the_festive_markup_sits_where_each_slot_is_and_the_page_is_the_same_page_without_it(monkeypatch):
    plain = {t: parse(stub_page(t, **c)) for t, c in (("home.html.j2", build.home_context(trios_made_of(["pal-mnk-ber"]))), ("notfound.html.j2", build.notfound_context(trios_made_of(["pal-mnk-ber"]))))}
    for template, bare in plain.items():
        html = parse(festive_page(monkeypatch, template))
        header, footer, main = html.find("header"), html.find("footer"), html.find("main")
        assert len([n for n in header.iter() if "art-yule-candle-teal" in n.classes or "art-yule-candle-gold" in n.classes]) == 2 and len([n for n in header.iter() if "art-yule-mistletoe" in n.classes]) == 1
        assert len([n for n in footer.iter() if "art-yule-wolf" in n.classes]) == 1 and not [n for n in footer.iter() if "art-yule-team" in n.classes]  # (the wolf is in the sleigh team's place)
        assert [next(c for c in n.classes if c.startswith(("art-yule-", "art-race-"))) for n in html.find(cls="badge-row").iter() if n.tag == "span" and "art-foot" in n.classes] == ["art-race-froglok", "art-yule-wreath", "art-yule-gift", "art-race-dwarf", "art-yule-wolf"]
        assert len([n for n in header.iter() if "art-yule-emblem" in n.classes]) == 1 and len([n for n in html.find("body").iter() if "yule-lights" in n.classes and n.parent is html.find("body")]) == 1
        body = html.find("body")
        assert len([n for n in body.iter() if n.parent is body and "art-yule-corner" in n.classes]) == 2  # (children of the body, before the header: out of the grid of the page, which the stylesheet puts them out of the flow of)
        brand = [n for n in html.find(cls="brand-row").iter() if n.parent is html.find(cls="brand-row") and n.tag in ("span", "a")]
        assert [("brand" if n.tag == "a" else "teal" if "art-yule-candle-teal" in n.classes else "gold" if "art-yule-candle-gold" in n.classes else "torch") for n in brand] == ["torch", "teal", "brand", "gold", "torch"], template
        # the words of the page, the heading and the links are the same with the festive markup and without
        assert main.text(skip_hidden=False).split() == bare.find("main").text(skip_hidden=False).split(), template
        assert [a.get("href") for a in html.find_all("a")] == [a.get("href") for a in bare.find_all("a")], template
        assert html.find("h1").text() == bare.find("h1").text()


def test_the_page_has_the_buttons_that_turn_the_art_off_and_on_choose_an_effect_and_let_it_move_beside_the_theme_button_once_and_none_in_the_footer():
    live = trios_made_of(["pal-mnk-ber"])
    html = parse(stub_page("home.html.j2", **build.home_context(live)))
    buttons = [b for b in html.find(cls="bar").find_all("button") if b.get("type") == "button"]  # (the box of the search has a button of its own, which sends the form)
    # "Movement" comes before "Effects": the button that appears when "Movement" is pressed must not take the place of the one that was pressed
    assert [b.get("id") for b in buttons] == ["theme-toggle", "season-toggle", "motion-toggle", "effects-toggle"]
    theme, toggle, motion, effects = buttons
    words = {"season-toggle": "Festive art: on", "motion-toggle": "Movement: off", "effects-toggle": "Effects: off"}
    for button, name in ((toggle, "season-toggle"), (motion, "motion-toggle"), (effects, "effects-toggle")):
        assert button.get("type") == "button" and not button.has("hidden") and "theme-toggle" in button.classes and name in button.classes  # (the same component as the theme's; no hidden attribute, which no rule can override: the stylesheet gives the button no box until the festival)
        assert button.text(skip_hidden=False) == words[name] and not button.has("aria-pressed") and not button.has("tabindex") and not button.has("onclick")
    assert theme.text(skip_hidden=False) == "Theme: auto"
    # one copy of each, in the header, for a wide window (under the theme button) and a narrow one (a row of its own under the menu): the footer has none, so that a screen reader finds each button once
    assert not html.find("footer").find_all("button") and not html.find("footer").find_all("div", cls="foot-festive")
    assert html.find("footer").find(cls="foot-links") is not None


def test_the_about_page_says_the_weeks_of_the_festival_from_the_one_definition(site):  # noqa: F811
    out, _ = site
    text = " ".join(page(out, PAGES["about"]).find("main").text().split())
    assert season.all_words() == "14 December to 6 January" and f"which is in the header (in a row of its own under the menu, on a window narrow enough for the header to be a bar) only from {season.all_words()};" in text
    assert 'press the "Festive art" button' in text and "kept in local storage as well" in text
    assert 'a third button, "Movement", lets it' in text and "only to a device that asks for less motion" in text, "the choice of movement is said with the others"


# ---- the stylesheet: the rules under the attribute, and the markup that has no box outside the season -------------------------------------------------------------------


def css_rules(css: str) -> list[tuple[tuple[str, ...], str, str]]:
    """The rules of a stylesheet as (the media queries around it, its selector list, its body), in the order of the file. Comments are taken out; ``@keyframes`` and its steps are skipped."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    found: list[tuple[tuple[str, ...], str, str]] = []

    def walk(text: str, media: tuple[str, ...]) -> None:
        position = 0
        while position < len(text):
            start = text.find("{", position)
            if start == -1:
                return
            head = text[position:start].strip()
            depth, end = 1, start + 1
            while depth:
                depth += {"{": 1, "}": -1}.get(text[end], 0)
                end += 1
            body = text[start + 1 : end - 1]
            if head.startswith("@media") or head.startswith("@supports"):
                walk(body, (*media, head))
            elif not head.startswith("@"):
                found.append((media, " ".join(head.split()), " ".join(body.split())))
            position = end

    walk(css, ())
    return found


SITE_CSS = css_rules((STATIC / "site.css").read_text(encoding="utf-8"))
FESTIVE_NAMES = re.compile(r"yule|--art-yule|season-toggle|effects-toggle|motion-toggle")
#: the classes that the stylesheet makes a box of nothing outside the season (the markup of the pages is there only where the asset is, and is no box until the season is on)
HIDDEN_OUTSIDE = {
    ".season-toggle", ".effects-toggle", ".motion-toggle", ".art-yule-santa", ".art-yule-candle-teal", ".art-yule-candle-gold", ".art-yule-corner", ".art-yule-mistletoe", ".art-yule-ogre-a", ".art-yule-ogre-b", ".art-yule-ogre-a-bust", ".art-yule-ogre-b-bust", ".foot-ogres", ".art-yule-team", ".art-yule-wolf", ".art-yule-wreath",
    ".art-yule-gift", ".yule-lights", ".yule-lights > span", ".art-yule-emblem", ".yule-banner", ".yule-banner > span", ".shot-yule-hero", ".shot-yule-hero .art-yule-hero", ".shot-yule-city", ".shot-yule-city .art-yule-city", ".yule-snow", ".yule-motes",
}


NARROW = ("@media (max-width: 55.99rem)",)
#: the rules that put the festival's three buttons where there is room for them: not under the attribute of the season, since the buttons are in every page and nothing here draws (the buttons have no box outside the weeks:
#: the rules above hide them, and art.css shows them in the weeks, where the site has festive art)
CONTROLS_LAYOUT = {
    (NARROW, ":root[data-season-window] .site-header :is(.season-toggle, .effects-toggle, .motion-toggle)"): "order: 5; flex: 1 1 5.6rem; max-width: 11rem; min-width: 0; margin: 0.2rem 0 0.3rem; padding: 0.2rem 0.3rem; font-size: 0.8rem; line-height: 1.15;",
    (NARROW, ":root[data-season-window] .site-header .bar::after"): 'content: ""; order: 4; flex: 1 0 100%; height: 0;',
    (NARROW, ":root[data-season-window] .site-header .bar"): "column-gap: 0.4rem;",
}


def parts_of(selector: str) -> list[str]:
    """The selectors of a list, split at the commas that are not inside parentheses (``:is(a, b)`` is one)."""
    return [part.strip() for part in re.split(r",(?![^()]*\))", selector)]


def under(selector: str) -> bool:
    return all(part.startswith(UNDER) for part in parts_of(selector))


def season_rules(selector_part: str):
    """The festive rules (under the season's attribute) whose selector has ``selector_part``: (media queries, selector, body)."""
    return [(media, selector, body) for media, selector, body in SITE_CSS if under(selector) and selector_part in selector]


def test_every_festive_rule_of_the_stylesheet_is_under_the_attribute_and_names_no_file():
    css = (STATIC / "site.css").read_text(encoding="utf-8")
    assert "url(" not in re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL).replace("var(", ""), "the stylesheet names no file: the pictures are art.css's"
    festive = [(media, selector, body) for media, selector, body in SITE_CSS if FESTIVE_NAMES.search(selector) or FESTIVE_NAMES.search(body)]
    assert len(festive) > 30, "the festive section is there"
    outside = [(media, selector, body) for media, selector, body in festive if not under(selector)]
    # what is not under the attribute is a rule that makes a festive piece of markup (or a button) have no box: nothing else, and nothing that draws
    for media, selector, body in outside:
        if (media, selector) in CONTROLS_LAYOUT:  # (where the buttons stand: the header's for a wide window, the footer's for a narrow one, where the header is a bar)
            assert body == CONTROLS_LAYOUT[(media, selector)], (media, selector, body)
            continue
        assert media == () and body == "display: none;", (media, selector, body)
    assert {part.strip() for media, selector, body in outside if media == () and body == "display: none;" for part in parts_of(selector)} == HIDDEN_OUTSIDE


def test_an_effect_is_under_the_attribute_of_the_season_and_the_effects_both():
    for effect in ("snow", "motes"):
        rules = [(media, selector, body) for media, selector, body in SITE_CSS if f"yule-{effect}" in selector and selector.startswith(":root")]
        assert len(rules) >= 6, effect
        for _media, selector, _body in rules:
            for part in parts_of(selector):
                assert part.strip().startswith((f'{UNDER}[data-effects="{effect}"]', f'{UNDER}[data-effects="{"motes" if effect == "snow" else "snow"}"]', f'{UNDER}:not([data-motion="on"])[data-effects]')), selector  # (a rule shared by both effects, or the one that takes both away for a visitor whose system asks for no motion, and who has not chosen movement)


def test_every_festive_rule_of_the_stylesheet_has_a_fallback_for_a_missing_asset_and_no_fractional_scale():
    for _media, selector, body in SITE_CSS:
        if not under(selector):
            continue
        plain = re.sub(r",\s*var\(--art-[a-z0-9-]+\)\)", ", FALLBACK)", body)  # (a picture that falls back to another picture: the one it falls back to is the fallback)
        for name, fallback in re.findall(r"var\((--art-[a-z0-9-]+)(,[^()]*(?:\([^()]*\))?)?\)", plain):
            assert fallback or name in ("--art-s", "--art-m"), f"{selector}: {name} is used without a fallback"  # (the scale of the element, and the stylesheet's own multiplier: no asset's)
        assert "!important" not in body, selector
        assert not re.search(r"(?<![-\w])\d*\.\d+(?:px)?\s*\*", body), f"a fractional scale in {selector}"


def test_the_festive_markup_has_no_box_outside_the_season_and_the_classes_the_templates_use_are_the_ones_the_stylesheet_hides():
    """The pages put a span or a figure only where the asset is part of the site; each is ``display: none`` until the season is on. The assets that the templates can ask for are exactly the slots."""
    made = set()
    for path in sorted(TEMPLATES.glob("*.j2")):
        text = path.read_text(encoding="utf-8")
        made.update(re.findall(r'(?:festive|scene)\("(yule-[a-z0-9-]+)"', text))
        made.update(re.findall(r'art\.has\("(yule-[a-z0-9-]+)"\)', text))
        for names in re.findall(r"art\.marks\(([^)]*)\)", text):
            made.update(re.findall(r'"(yule-[a-z0-9-]+)"', names))
    assert made == {f"yule-{slot}" for slot in SLOTS} | {"yule-gift-small", "yule-border-lit-top", "yule-panel-border", "yule-side-base", "yule-ogres-pair", "yule-hero-border", "yule-swag-small"}, made  # (the layers of an effect are made by the script, and are no slot of a page; the last four are marks of the body and the picture of the footer)
    hidden = {part.strip() for media, selector, body in SITE_CSS if media == () and body == "display: none;" for part in parts_of(selector)}
    for name in sorted(made - {"yule-garland", "yule-border", "yule-hero-border", "yule-swag-small", "yule-border-lit-top", "yule-panel-border", "yule-side-base", "yule-ogres-pair", "yule-gift-small", "yule-lights-base", "yule-lights-flames", "yule-lights-still", "yule-banner-base", "yule-banner-lights", "yule-banner-still", *(f"yule-{effect}-{n}" for effect in ("snow", "motes") for n in (1, 2, 3))}):  # (the garland and the border are rules of boxes that the page has: the body's mark says the asset is there; the layers of an effect are in one overlay, hidden as a whole)
        assert (f".art-{name}" in hidden) or (f".shot-{name}" in hidden), name


def test_the_stylesheet_hides_every_festive_class_the_markup_can_have(monkeypatch):
    classes = set()
    for template in ("home.html.j2", "notfound.html.j2"):
        for node in festive_nodes(parse(festive_page(monkeypatch, template))):
            classes.update(c for c in node.classes if c.startswith(("art-yule-", "shot-yule-")))
    assert classes == {
        "art-yule-candle-teal", "art-yule-candle-gold", "art-yule-corner", "art-yule-mistletoe", "art-yule-santa", "art-yule-ogre-a", "art-yule-ogre-b", "art-yule-ogre-a-bust", "art-yule-ogre-b-bust", "art-yule-wolf", "art-yule-hero", "art-yule-lights-base", "art-yule-lights-flames",
        "art-yule-lights-still", "art-yule-emblem", "art-yule-wreath", "art-yule-gift", "art-yule-banner-base", "art-yule-banner-lights", "art-yule-banner-still", "art-yule-city", "shot-yule-hero", "shot-yule-city",
    }
    hidden = {part.strip().split(" ")[-1] for media, selector, body in SITE_CSS if media == () and body == "display: none;" for part in parts_of(selector)}
    assert {f".{c}" for c in classes if "lights" not in c and "banner" not in c} <= hidden, "a festive class that the markup has and the stylesheet does not hide: it would take room out of the season"
    assert ".yule-lights" in hidden and {".yule-lights > span", ".yule-banner", ".yule-banner > span"} <= {part.strip() for _m, selector, body in SITE_CSS if media_free(_m) and body == "display: none;" for part in parts_of(selector)}, "the layers of the string of lights and of the banner are hidden with their band"


def test_a_festive_picture_out_of_the_flow_is_never_in_the_way_of_a_click_and_every_stacking_order_is_below_the_lists_and_the_skip_link():
    absolute = {}
    for media, selector, body in SITE_CSS:
        if under(selector) and "position: absolute" in body:
            for name in re.findall(r"\.(art-yule-[a-z-]+)", selector):
                absolute.setdefault(name, []).append(body)
    assert set(absolute) >= {"art-yule-corner", "art-yule-mistletoe"}
    assert any(under(sel) and sel.endswith(".yule-lights") and "position: absolute" in body for _m, sel, body in SITE_CSS), "the band of lights, from 56 rem"
    assert any(under(sel) and sel.endswith(".yule-lights") and "pointer-events: none" in body for _m, sel, body in SITE_CSS)
    for name in absolute:
        assert any("pointer-events: none" in body for _m, sel, body in SITE_CSS if under(sel) and f".{name}" in sel), name  # (somewhere in the rules of its class)
    for _media, selector, body in SITE_CSS:
        if under(selector):
            for z in re.findall(r"z-index: (\d+)", body):
                assert int(z) < 5, (selector, z)  # (the list of suggestions has 5 and the skip link 10)
    for _media, selector, body in SITE_CSS:
        if under(selector) and any(name in selector for name in ("art-yule-hero",)) and "display: block" in body and "position: absolute" not in body:
            assert "max-width: 100%" in body or "width: 100%" in body, selector  # (in the flow: never wider than its column or the window: on a phone the frame is 206 px and the picture fills it)


def test_the_hero_is_at_whole_scales_one_below_90_rem_and_two_from_a_wide_window_and_a_phone_has_it_whole_scaled_to_its_column():
    scales = {media: re.search(r"--art-s: (\d+)", body).group(1) for media, selector, body in SITE_CSS if selector == f"{UNDER} .shot-yule-hero .art-yule-hero" and "--art-s" in body}
    assert scales == {("@media (max-width: 37.5rem)",): "1", ("@media (min-width: 37.51rem)",): "1", ("@media (min-width: 90rem)",): "2", ("@media (min-width: 150rem)",): "1"}  # (--art-m doubles every scale from 150rem: 2x there as well; a phone has it at 1x too)
    body = next(body for media, selector, body in SITE_CSS if selector == f"{UNDER} .shot-yule-hero .art-yule-hero" and media == ("@media (min-width: 37.51rem)",))
    assert "background-position: center top" in body and "box-sizing: border-box" in body
    for selector in (f"{UNDER} .intro.has-yule-hero", f"{UNDER} .intro.has-yule-hero .shot-yule-hero"):
        assert ("@media (min-width: 37.51rem)",) in [media for media, sel, _b in SITE_CSS if sel == selector], f"{selector}: the column of the intro and the picture above the words are for a window wider than a phone's"
    for selector in (f"{UNDER} .shot-yule-hero", f"{UNDER} .has-yule-hero .shot-hero-trio, {UNDER} .has-yule-hero .shot-hero-trio .art-hero-trio"):
        assert [media for media, sel, _b in SITE_CSS if sel == selector] == [()], f"{selector}: at every width: the sleigh takes the place of the plain picture, which is neither shown nor asked for"
    phone = {sel: body for media, sel, body in SITE_CSS if media == ("@media (max-width: 37.5rem)",) and "hero" in sel}
    frame = phone[f"{UNDER} .intro.has-yule-hero .shot-yule-hero"]
    assert "max-height: none" in frame and "overflow: visible" in frame and "margin: 0.4rem 0 0.4rem" in frame and "min-width: 0" in frame and "max-width: 100%" in frame, "the frame cuts nothing (the plain picture's box, 110 x 78 with its frame, cut a corner of the sleigh) and shrinks to the column"
    assert not re.search(r"(?<![-\w])(width|height): \d", frame), "and has no size of its own: the picture in it gives it"
    art = phone[f"{UNDER} .shot-yule-hero .art-yule-hero"]
    assert "width: calc(var(--art-yule-hero-w, 0) * 1px)" in art and "max-width: 100%" in art, "the picture is at its own size, and no wider than the room the column has for it"
    assert "aspect-ratio: var(--art-yule-hero-w, 384) / var(--art-yule-hero-h, 192)" in art and "height: auto" in art, "its box has the picture's own proportions from the first paint (the height is kept before the picture is there)"
    assert "background-size: 100% 100%" in art and "background-position: 0 0" in art and "image-rendering: auto" in art, "the whole picture in its box, smoothed where it is drawn smaller than it is"
    assert "container: yule-intro / inline-size" in phone[f"{UNDER} .intro.has-yule-hero"], "the intro is the container that says where the picture has the room for its own size"
    stylesheet = (STATIC / "site.css").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert re.search(r'@container yule-intro \(min-width: 404px\) \{\n  :root\[data-season="yule"\] \.shot-yule-hero \.art-yule-hero \{\n    image-rendering: crisp-edges;\n    image-rendering: pixelated;', stylesheet), "crisp (pixels) only where the column has the room for the picture and its frame at their own size: 384 + 2 x 10 px"


def test_the_title_banner_is_content_with_a_text_alternative_on_the_home_page_only_and_not_a_heading(monkeypatch):
    home = parse(festive_page(monkeypatch, "home.html.j2"))
    lost = parse(festive_page(monkeypatch, "notfound.html.j2"))
    banners = home.find_all("div", cls="yule-banner")
    assert len(banners) == 1
    band = banners[0]
    assert band.get("role") == "img" and band.get("aria-label") == "A Very Kunark Christmas" and not band.has("aria-hidden") and band.text(skip_hidden=False) == "" and "has-still" in band.classes
    assert not any(band.has(attribute) for attribute in ("style", "tabindex", "href", "id", "title", "onclick"))
    assert [s.get("class").split()[1] for s in band.find_all("span")] == ["art-yule-banner-base", "art-yule-banner-lights", "art-yule-banner-still"]
    assert all(s.get("aria-hidden") == "true" for s in band.find_all("span")), "the layers are hidden from assistive technology: the band has the name"
    assert not [n for n in lost.iter() if "yule-banner" in n.classes], "nowhere else"
    assert [h.text() for h in home.find_all("h1")] == ["Best gear for every class trio"], "the page keeps its own heading, and the banner is none"
    assert not [n for n in band.ancestors() if n.tag in ("h1", "h2", "h3")]
    main = home.find("main")
    order = [n for n in main.iter() if n.tag in ("h1", "figure", "section") or "yule-banner" in n.classes or "intro" in n.classes]
    assert order[0].tag == "h1" and "yule-banner" in order[1].classes and "intro" in order[2].classes, "under the heading and above the picture"
    assert band.parent is main


def test_the_title_banner_is_its_own_size_on_a_phone_and_twice_it_from_a_wide_window_and_shrinks_to_its_column_where_that_is_narrower():
    scales = {media: re.search(r"--art-s: (\d+)", body).group(1) for media, selector, body in SITE_CSS if selector == f"{UNDER} .yule-banner" and "--art-s" in body}
    assert scales == {(): "1", ("@media (min-width: 90rem)",): "2", ("@media (min-width: 150rem)",): "1"}  # (--art-m doubles every scale from 150rem: 2x there as well)
    body = next(body for _m, selector, body in SITE_CSS if selector == f"{UNDER} .yule-banner" and media_free(_m))
    assert "width: min(100%, calc(var(--art-yule-banner-base-w, 0) * var(--art-s, 1) * var(--art-m, 1) * 1px))" in body, "never wider than its column"
    assert "aspect-ratio: var(--art-yule-banner-base-w, 1) / var(--art-yule-banner-base-h, 1)" in body and "margin: 1rem auto 0" in body and "display: block" in body, "centred, in a box of the picture's proportions from the first paint"
    layers = [b for _m, sel, b in SITE_CSS if sel == f"{UNDER} .yule-banner > span"]
    assert len(layers) == 1 and "inset: 0" in layers[0] and "background-size: 100% 100%" in layers[0] and "pointer-events: none" in layers[0]
    lights = [b for _m, sel, b in SITE_CSS if sel == f"{UNDER} .yule-banner > .art-yule-banner-lights"]
    assert lights == ["background-size: 100% 800%; animation: yule-banner-lights 1.44s step-end infinite;"]
    css = (STATIC / "site.css").read_text(encoding="utf-8")
    steps = re.findall(r"(\d+(?:\.\d+)?)% \{\s*background-position: 0 (\d+(?:\.\d+)?)%?;", re.search(r"@keyframes yule-banner-lights \{(.*?)\n\}", css, re.DOTALL).group(1))
    assert [(float(a), round(float(b), 3)) for a, b in steps] == [(i * 12.5, round(i * 100 / 7, 3)) for i in range(8)], "eight frames, each shown for an eighth of the loop, at the places of eight frames one under another"
    phone = {selector: body for media, selector, body in SITE_CSS if media == ("@media (max-width: 37.5rem)",) and "banner" in selector}  # (a phone has the still picture: 19 KB in place of 46, which keeps a phone under its 80 KB; and no margin of its own above it: the class picker starts a banner's height lower and no more)
    assert phone == {
        f"{UNDER} .yule-banner.has-still > .art-yule-banner-base, {UNDER} .yule-banner.has-still > .art-yule-banner-lights": "display: none;",
        f"{UNDER} .yule-banner.has-still > .art-yule-banner-still": "display: block;",
        f"{UNDER} .yule-banner": "margin-top: 0;",
    }
    still = {sel: body for media, sel, body in SITE_CSS if media == ("@media (prefers-reduced-motion: reduce)",) and "yule-banner" in sel}  # (and a visitor whose system asks for no motion, unless the visitor chose movement)
    assert still == {
        f'{UNDER}:not([data-motion="on"]) .yule-banner.has-still > .art-yule-banner-base, {UNDER}:not([data-motion="on"]) .yule-banner.has-still > .art-yule-banner-lights': "display: none;",
        f'{UNDER}:not([data-motion="on"]) .yule-banner.has-still > .art-yule-banner-still': "display: block;",
    }


def media_free(media: tuple[str, ...]) -> bool:
    return media == ()


def test_the_corners_are_not_for_a_phone_are_over_the_knots_of_the_vines_and_the_gift_bringer_is_beside_the_first_words_of_the_home_page_on_a_wide_window_only():
    def shown(selector: str):
        return [media for media, sel, body in SITE_CSS if sel == selector and "display: block" in body]

    assert shown(f"{UNDER} .art-yule-corner") == [("@media (min-width: 56rem)",)]
    assert [(media, body) for media, sel, body in SITE_CSS if sel == f"{UNDER} .has-yule-side-base .art-yule-corner"] == [(("@media (min-width: 90rem)",), "z-index: 4;")], "where the vines are, the leaves of the corner are over the knot where each vine begins (both at the string's scale), and do not stand aside"
    santa = {media: body for media, sel, body in SITE_CSS if "santa" in sel and "display: block" in body}
    assert list(santa) == [("@media (min-width: 75rem)",)] and "position: absolute" in santa[("@media (min-width: 75rem)",)] and "float" not in santa[("@media (min-width: 75rem)",)], "he stands out of the flow at the right of the opening words of the home page, from 75 rem: not a float that the lines go round, so the paragraph stays centred"
    assert [s for _m, s, _b in SITE_CSS if "santa" in s and "display: block" in _b] == [f'{UNDER} main[data-page="home"] .lead > .art-yule-santa'], "the home page only; not a phone, and no other page"
    assert [body for media, sel, body in SITE_CSS if sel == f"{UNDER} .art-yule-corner" and media == ()] == ["display: none;"]


def test_a_phone_has_the_lights_in_the_header_the_emblem_and_the_banner_and_no_more_of_the_festive_art_and_takes_no_room_in_the_flow_for_any_of_it():
    phone = [(selector, body) for media, selector, body in SITE_CSS if media == ("@media (max-width: 37.5rem)",) and under(selector) and body == "display: none;" and "banner" not in selector]  # (the banner's base and lights give way to its still picture: its own test)
    hidden = {part.strip() for selector, _ in phone for part in parts_of(selector)}
    assert hidden == {
        f"{UNDER} .brand-row .art-yule-candle-teal", f"{UNDER} .brand-row .art-yule-candle-gold", f"{UNDER} .art-foot",
        f"{UNDER} .shot-yule-city", f"{UNDER} .shot-yule-city .art-yule-city",
        f"{UNDER} .site-header > .art-in-header",  # (the two busts: the menu and the theme button fill the line of a phone's header, and no place of it is free of words and controls)
    }
    for name in ("lights", "emblem", "banner"):
        assert not [1 for selector, _ in phone if f"yule-{name}" in selector and "still" not in selector and "base" not in selector], name  # (they stay)
    # where the header is a bar over the page (a window narrower than 56 rem), the festival takes no room in the flow: the answer of a trio page is on a phone's first screen in the weeks as well
    narrow = {sel: body for media, sel, body in SITE_CSS if media == ("@media (max-width: 55.99rem)",) and under(sel)}
    assert narrow[f"{UNDER} .yule-lights, {UNDER} .site-header .art-yule-mistletoe"] == "display: none;", "no band in the flow and no mistletoe hanging from the header on a narrow window (it is at the foot of the page)"
    assert narrow[f"{UNDER} .has-yule-lights-base .site-header"] == "position: relative; isolation: isolate;"
    band = narrow[f"{UNDER} .has-yule-lights-base .site-header::before"]
    for line in ("position: absolute", "z-index: -1", "top: 0", "pointer-events: none", "height: calc(var(--art-yule-lights-base-h, 0) * 1px)", "background-image: var(--art-yule-lights-flames, none), var(--art-yule-lights-base, none)", "animation: yule-header-lights 1440ms steps(8) infinite"):
        assert line in band, line  # (behind the header's words: between its background and what is written on it; as high as the picture; the flames over the vine)
    assert not [1 for sel, body in narrow.items() if re.search(r"(?<![-\w])(?:margin|padding|height|border)(?!-image)(?:-\w+)*:", body) and "::before" not in sel and "season-toggle" not in sel and ".foot-ogres" not in sel], "nothing in the flow grows but the row of buttons (below), and the mistletoe at the foot of the page"
    assert [media for media, sel, _b in SITE_CSS if sel == f"{UNDER} .has-yule-border-lit-top main.wrap"] == [("@media (min-width: 56rem)",)], "the border of vines is for a wide window: the page of a phone is from edge to edge"


def test_the_garland_is_centred_and_never_wider_than_the_column_it_is_in():
    garland = [body for media, selector, body in SITE_CSS if f"{UNDER} .has-yule-garland main > h1::after" in selector]
    assert len(garland) == 1
    body = garland[0]
    assert "center /" in body and "margin-inline: -1rem" in body and "no-repeat" in body
    assert "var(--art-yule-garland, none)" in body and "var(--art-yule-garland-w, 0)" in body  # (without the asset: nothing, and the divider is the plain rule's)
    divider = [body for _m, selector, body in SITE_CSS if selector == "main > h1::after, .page-head > h1::after" and "content:" in body]
    assert divider and "display: none" not in divider[0]
    assert any(media == ("@media (max-width: 37.5rem)",) and "display: none" in body for media, selector, body in SITE_CSS if selector == "main > h1::after, .page-head > h1::after")  # (a phone has no divider and so no garland)


def test_the_string_of_lights_is_two_layers_repeated_across_the_window_in_a_band_the_page_makes_room_for_and_a_still_one_for_no_motion():
    rules = {media: body for media, sel, body in SITE_CSS if sel == f"{UNDER} .yule-lights"}
    assert "display: block" in rules[()] and "position: relative" in rules[()] and "width: 100%" in rules[()] and "pointer-events: none" in rules[()], "on a phone a band in the flow, between the header and the page, at its own size"
    assert "height: calc(var(--art-yule-lights-base-h, 0) * var(--art-s, 1) * var(--art-m, 1) * 1px)" in rules[()], "its box is the size of the picture from the first paint"
    wide = rules[("@media (min-width: 56rem)",)]
    assert "position: absolute" in wide and "top: 0" in wide and "width: auto" in wide and "z-index: 1" in wide  # (its scale, 1 and 2, is set with the corners', in one rule: test_the_corner_and_the_string_are_drawn_at_one_scale...)
    layers = [body for _m, sel, body in SITE_CSS if sel == f"{UNDER} .yule-lights > span"]
    assert len(layers) == 1 and "position: absolute" in layers[0] and "inset: 0" in layers[0] and "background-repeat: repeat-x" in layers[0] and "pointer-events: none" in layers[0], "the layers are stacked exactly, and repeat across"
    assert [body for _m, sel, body in SITE_CSS if sel == f"{UNDER} .yule-lights > .art-yule-lights-still"] == ["display: none;"]
    room = [body for media, sel, body in SITE_CSS if sel == f"{UNDER} .has-yule-lights-base" and media == ("@media (min-width: 56rem)",)]
    assert len(room) == 1 and "padding-top: calc(1rem + var(--art-yule-lights-base-h, 0) * 2px * var(--art-m, 1))" in room[0], "the page starts below it: the band's height at twice its size (and the stylesheet's own --art-m), added to the page's padding"
    stopped = f'{UNDER}:not([data-motion="on"])'
    reduced = {sel: body for media, sel, body in SITE_CSS if media == ("@media (prefers-reduced-motion: reduce)",) and ".yule-lights" in sel}
    assert reduced == {
        f"{stopped} .yule-lights.has-still > .art-yule-lights-base, {stopped} .yule-lights.has-still > .art-yule-lights-flames": "display: none;",
        f"{stopped} .yule-lights.has-still > .art-yule-lights-still": "display: block;",
    }, "a visitor whose system asks for no motion has the still picture, where the site has it, in place of the base and the flames (unless the visitor chose movement)"
    narrow_reduced = {sel: body for media, sel, body in SITE_CSS if media == ("@media (prefers-reduced-motion: reduce) and (max-width: 55.99rem)",)}
    assert list(narrow_reduced) == [f"{stopped} .has-yule-lights-base .site-header::before"] and "var(--art-yule-lights-still, var(--art-yule-lights-base, none))" in narrow_reduced[f"{stopped} .has-yule-lights-base .site-header::before"], "and so has the header of a narrow window"


def test_the_two_borders_are_nine_slices_of_their_assets_with_the_rope_for_the_box_at_whole_scales_and_the_edges_repeated():
    column = [body for _m, sel, body in SITE_CSS if sel == f"{UNDER} .has-yule-border-lit-top main.wrap"]
    assert len(column) == 1
    for line in (
        "border-width: calc(10px * var(--yule-s) * var(--art-m, 1))",
        "border-image-source: var(--art-yule-border-lit-top, none)",
        "border-image-slice: var(--art-yule-border-lit-top-slice, 0)",
        "border-image-width: calc(var(--art-yule-border-lit-top-st, 0) * var(--yule-s) * var(--art-m, 1) * 1px)",
        "border-image-outset: calc(4px * var(--yule-s) * var(--art-m, 1))",
        "border-image-repeat: var(--art-yule-border-lit-top-repeat, repeat)",
        "padding-top: calc(18px * var(--yule-s) * var(--art-m, 1) - 1rem)",
        "image-rendering: pixelated",
    ):
        assert line in column[0], line  # (the candles of the top edge hang into the top of the column: the room of 18 pixels at the scale, less the 1 rem that the heading has already)
    hero = [body for _m, sel, body in SITE_CSS if sel == f"{UNDER} .has-yule-border .shot-yule-hero"]
    assert len(hero) == 1
    for line in ("border-image-source: var(--art-yule-border, none)", "border-image-slice: var(--art-yule-border-slice, 0)", "border-image-repeat: var(--art-yule-border-repeat, repeat)", "padding: 0", "box-sizing: border-box", "max-width: 100%"):
        assert line in hero[0], line  # (a plain vine frame: no strip for candles; the frame is never wider than its column)
    assert not [1 for _m, sel, body in SITE_CSS if under(sel) and "border-image" in body and "var(--art-yule-border-repeat, round)" in body], "repeat: round would resample the pixels"
    for name in ("has-yule-border-lit-top", "has-yule-border"):
        scales = {media: re.search(r"--yule-s: (\d+)", body).group(1) for media, sel, body in SITE_CSS if name in sel and "--yule-s:" in body}
        assert scales == {(): "1", ("@media (min-width: 56rem)",): "2"}, name  # (its own size on a phone, twice it from 56 rem, and --art-m doubles it from 150 rem)


def test_the_emblem_with_a_hat_stays_where_the_emblem_was_and_the_mouth_of_the_mistletoe_opens_for_the_header():
    assert [body for _m, sel, body in SITE_CSS if sel == f"{UNDER} .has-yule-emblem .art-emblem"] == ["display: none;"]
    emblem = [body for _m, sel, body in SITE_CSS if sel == f"{UNDER} .art-yule-emblem"]
    assert emblem == ["margin: calc(-8px * var(--art-s, 2) * var(--art-m, 1)) calc(-4px * var(--art-s, 2) * var(--art-m, 1)) 0;"], "a canvas of 40 x 40 with the emblem at (4, 8): the margins take back what is not the emblem"
    opened = [body for _m, sel, body in SITE_CSS if f"{UNDER} .site-header:hover .art-yule-mistletoe" in sel and f"{UNDER} .site-header:focus-within .art-yule-mistletoe" in sel]
    assert opened == ["background-position: calc(var(--art-yule-mistletoe-w, 0) * -1px * var(--art-s, 2) * var(--art-m, 1)) 0;"]  # (the one picture of both mouths, slid by the width of one frame: no other file is shown; no script, and no stop of the keyboard on a picture)
    mistletoe = [body for _m, sel, body in SITE_CSS if sel == f"{UNDER} .site-header .art-yule-mistletoe"][0]
    assert "pointer-events: none" in mistletoe, "the picture itself takes no pointer: the header does"
    assert [media for media, sel, body in SITE_CSS if f"{UNDER} .site-header .art-yule-mistletoe" in sel and body == "display: none;"] == [("@media (max-width: 55.99rem)",)], "where the header is a bar over the page the mistletoe does not hang from it: it would hang over the first words of the page"
    # and there it is at the foot of the page, above the pair of ogres, at its own size, shut until the pointer is over their box; a wide window has the header's alone
    foot = {media: body for media, sel, body in SITE_CSS if sel == f"{UNDER} .foot-ogres .art-yule-mistletoe"}
    assert foot[()] == "display: none;" and "display: block" in foot[("@media (max-width: 55.99rem)",)] and "--art-s: 1" in foot[("@media (max-width: 55.99rem)",)] and "position" not in foot[("@media (max-width: 55.99rem)",)]
    assert [body for _m, sel, body in SITE_CSS if sel == f"{UNDER} .foot-ogres:hover .art-yule-mistletoe"] == ["background-position: calc(var(--art-yule-mistletoe-w, 0) * -1px * var(--art-s, 2) * var(--art-m, 1)) 0;"]
    reserve = [(media, body) for media, sel, body in SITE_CSS if sel == f"{UNDER} .site-header .bar:has(> #theme-toggle[hidden])::after"]
    assert reserve == [(("@media (min-width: 56rem)",), 'content: ""; display: block; height: 3.55rem;')], "the header keeps the room of the theme button, which the page script shows, from the first frame, so that the mistletoe, which hangs from its lower edge, does not drop"


ART_CSS = css_rules((STATIC / "art" / "art.css").read_text(encoding="utf-8"))


def test_the_string_of_lights_is_one_tile_that_repeats_from_the_left_edge_and_nothing_of_it_is_mirrored_joined_or_centred():
    manifest = json.loads((STATIC / "art" / "manifest.json").read_text(encoding="utf-8"))["assets"]
    assert [manifest[f"yule-lights-{layer}"]["source"] for layer in ("base", "flames", "still")] == ["yule-lights-green-base.png", "yule-lights-green-flames.png", "yule-lights-green-still.png"]
    assert not list((STATIC / "art").glob("yule-lights-one-vine-*")) and not [k for k in manifest if "one-vine" in k]
    for _m, selector, body in SITE_CSS:
        if ".yule-lights" in selector or f"{UNDER} .has-yule-lights-base .site-header::before" in selector:
            assert not re.search(r"transform|scale|rotate|translate|mirror", body), f"{selector}: nothing is flipped"
            assert "center" not in body.replace("align-items: center", "") and "background-position: 50%" not in body, f"{selector}: the tile starts at the left edge"
    layers = [body for _m, sel, body in SITE_CSS if sel == f"{UNDER} .yule-lights > span"]
    assert len(layers) == 1 and "background-repeat: repeat-x" in layers[0] and "inset: 0" in layers[0]
    flat = " ".join(body for _m, sel, body in ART_CSS if sel.startswith(f"{UNDER} .art-yule-lights-"))
    assert flat.count(" 0 0/") == 3 and "no-repeat" in flat, "from the top left corner of its own box, which is the string's: the tile's start is the left edge of the string"
    html = parse(festive_page_text())
    band = html.find("div", cls="yule-lights")
    assert not [n for n in band.iter() if "art-mirror" in n.classes], "the string has no mirrored half"
    assert [sorted(c for c in n.classes if c.startswith("art-yule-")) for n in html.find("body").iter() if "art-mirror" in n.classes and any(c.startswith("art-yule-") for c in n.classes)] == [["art-yule-corner"]], "the corner is the one festive piece that is mirrored, by its own class"


def festive_page_text() -> str:
    live = trios_made_of(["pal-mnk-ber"])
    return stub_page("home.html.j2", **build.home_context(live))


def test_the_corner_and_the_string_are_drawn_at_one_scale_at_every_width_whichever_way_the_art_is_doubled():
    """One art pixel of the corner is one art pixel of the string: the scale is set in one rule for both of them (it is 1 on a narrow window, 2 from 56 rem, and --art-m doubles it again on a very wide one), and
    both are sized by the same expression."""
    scales = [(media, sel, re.search(r"--art-s: (\d+)", body).group(1)) for media, sel, body in SITE_CSS if "--art-s:" in body and (".yule-lights" in sel.split(", ") or any(part.endswith(".yule-lights") for part in sel.split(", ")) or ".art-yule-corner" in sel)]
    assert scales, "the rule that sets the scale"
    for media, selector, value in scales:
        parts = [part.strip() for part in selector.split(",")]
        assert f"{UNDER} .yule-lights" in parts and f"{UNDER} .art-yule-corner" in parts, f"{selector}: one rule gives both their scale, so that they can not part"
    assert {(media, value) for media, _sel, value in scales} == {((), "1"), (("@media (min-width: 56rem)",), "2")}
    expression = {}
    for key in ("yule-lights-base", "yule-corner"):
        rule = next(body for _m, sel, body in ART_CSS if sel == f"{UNDER} .art-{key}")
        expression[key] = set(re.findall(r"var\(--art-s,(\d+)\)\*var\(--art-m,1\)", rule))
    assert expression["yule-lights-base"] == expression["yule-corner"] and len(expression["yule-corner"]) == 1, "the same factor for the width, the height and the background of each"
    manifest = json.loads((STATIC / "art" / "manifest.json").read_text(encoding="utf-8"))["assets"]
    assert manifest["yule-corner"]["scale"] == manifest["yule-lights-base"]["scale"], "and the same default"
    assert manifest["yule-corner"]["source"] == "yule-corner-green.png" and manifest["yule-corner"]["size"] == [64, 72] and "crop" not in manifest["yule-corner"]


STATES = re.compile(r":(hover|focus|focus-within|focus-visible|active|checked|target)\b|\[data-spoil\]|\[open\]|\[aria-(pressed|expanded|selected|checked)")
PICTURES = re.compile(r"(?:^|;)\s*(?:background(?:-image)?|border-image(?:-source)?|list-style-image|mask(?:-image)?|cursor|content)\s*:[^;]*(?:var\(--art-|url\()")


def test_the_mouth_of_the_mistletoe_is_one_picture_with_both_mouths_and_no_state_swaps_one_file_for_another():
    """A picture that a hover, the focus or a state puts in the place of another file is decoded when it is first shown, and an HDR display has been seen to draw it several times too bright until the
    pointer left. The mouth is a strip of the two states that the stylesheet slides by its position: the file is the same one in both."""
    manifest = json.loads((STATIC / "art" / "manifest.json").read_text(encoding="utf-8"))["assets"]
    assert "yule-mistletoe-open" not in manifest and not (STATIC / "art" / "yule-mistletoe-open.png").exists(), "no second file for the open mouth"
    entry = manifest["yule-mistletoe"]
    assert entry["kind"] == "strip" and entry["grid"] == [2, 1] and entry["frames"] == [0, 1] and entry["animate"] is False and entry["size"] == [150, 82], "closed, then open, side by side, and nothing animates it"
    assert not [1 for _m, sel, body in ART_CSS if "art-yule-mistletoe" in sel and "animation" in body], "it moves only when the header has the pointer or the focus"
    mistletoe = [body for _m, sel, body in ART_CSS if sel == f"{UNDER} .art-yule-mistletoe"]
    assert len(mistletoe) == 1 and "width:calc(75px*" in mistletoe[0] and "calc(150px*var(--art-s,2)*var(--art-m,1)) calc(82px*var(--art-s,2)*var(--art-m,1)) no-repeat" in mistletoe[0], "one frame wide, the whole strip behind it"
    swaps = [sel for _m, sel, body in [*SITE_CSS, *ART_CSS] if STATES.search(sel) and PICTURES.search(body)]
    assert swaps == [f"{UNDER}[data-spoil] .has-yule-gift-small [data-new-row]:not([data-shown]) > th .art"], "the one rule that is left puts a picture in the place of another on a state, and it can not fire (below)"
    assert "yule-gift-small" not in manifest, "the day the gift of the spoiler row has a picture it is a frame of the row's picture, slid by its position, and this rule goes"


def test_the_candles_replace_the_torches_one_for_each_place_and_rest_on_their_second_frame_for_no_motion():
    torches = [body for _m, sel, body in SITE_CSS if sel == f"{UNDER} .has-yule-candle-teal .art-torch:not(.art-mirror), {UNDER} .has-yule-candle-gold .art-torch.art-mirror"]
    assert torches == ["display: none;"], "a torch goes only where its candle is"
    reduced = {sel: body for media, sel, body in SITE_CSS if media == ("@media (prefers-reduced-motion: reduce)",) and "art-yule-candle" in sel}
    for colour in ("teal", "gold"):
        assert reduced[f'{UNDER}:not([data-motion="on"]) .art-yule-candle-{colour}'] == f"background-position: calc(var(--art-yule-candle-{colour}-w, 0) * -1px * var(--art-s, 1) * var(--art-m, 1)) 0;"  # (one frame along: the second)


def test_the_gift_stands_in_the_hidden_row_of_a_new_item_in_place_of_the_picture_of_its_kind_and_nothing_else_of_the_row_changes():
    rule = [body for _m, sel, body in SITE_CSS if sel == f'{UNDER}[data-spoil] .has-yule-gift-small [data-new-row]:not([data-shown]) > th .art']
    assert rule == ["visibility: visible; background-image: var(--art-yule-gift-small, none); background-position: 0 0; background-size: 100% 100%;"]
    for _m, selector, body in SITE_CSS:
        if under(selector) and "yule-gift-small" in body:
            assert "content" not in body and "display" not in body, selector  # (a picture: no words, no button, no change of the room that the kit's picture keeps)
    assert not [1 for name in ("spoil.js", "spoil-on.js") if "yule" in (STATIC / name).read_text(encoding="utf-8")], "no script of the filter knows of the festival: its words and its button are what they were"


def test_an_effect_is_an_overlay_of_the_window_in_three_layers_that_move_by_transforms_and_loop_by_one_tile():
    css = (STATIC / "site.css").read_text(encoding="utf-8")
    both = f'{UNDER}[data-effects="snow"] .yule-snow, {UNDER}[data-effects="motes"] .yule-motes'
    overlay = {media: body for media, sel, body in SITE_CSS if sel == both and "position" in body or (sel == both and "--yule-fx-s" in body)}
    assert "position: fixed" in overlay[()] and "inset: 0" in overlay[()] and "pointer-events: none" in overlay[()] and "z-index: 1" in overlay[()] and "overflow: hidden" in overlay[()] and "display: block" in overlay[()]
    assert "--yule-fx-s: 1" in overlay[()] and overlay[("@media (min-width: 56rem)",)] == "--yule-fx-s: 2;", "whole scales: its own size on a phone, twice it from 56 rem"
    reduced = [(media, body) for media, sel, body in SITE_CSS if sel == f'{UNDER}:not([data-motion="on"])[data-effects] .yule-snow, {UNDER}:not([data-motion="on"])[data-effects] .yule-motes']
    assert reduced == [(("@media (prefers-reduced-motion: reduce)",), "display: none;")], "neither effect is shown, still or moving, for a visitor whose system asks for no motion, unless the visitor chose movement"
    keyframes = {name: " ".join(body.split()) for name, body in re.findall(r"@keyframes (yule-[a-z]+(?:-[a-z]+)?)\s*\{(.*?)\n\}", css, flags=re.DOTALL)}
    assert set(keyframes) == {"yule-snow-fall", "yule-motes-rise", "yule-motes-sway", "yule-motes-twinkle", "yule-banner-lights", "yule-header-lights", "yule-side-twinkle"}  # (the last three are the banner's, the header's and the vines': their own tests)
    assert keyframes["yule-snow-fall"] == "to { transform: translate(calc(var(--yule-fx-w) * -1), var(--yule-fx-h)); }"  # (one tile along and one down: the loop is seamless; a transform is all that moves)
    assert keyframes["yule-motes-rise"] == "to { transform: translate(0, calc(var(--yule-fx-h) * -1)); }"
    assert "translate:" in keyframes["yule-motes-sway"] and "transform" not in keyframes["yule-motes-sway"] and "opacity" not in keyframes["yule-motes-sway"]  # (the sway is the individual property translate: it composes with the rise)
    assert keyframes["yule-motes-twinkle"] == "0% { opacity: var(--yule-o1); } 34% { opacity: var(--yule-o2); } 67% { opacity: var(--yule-o3); }"  # (the opacity stepped through three levels: only that)
    for effect in ("snow", "motes"):
        seconds = []
        for layer in (1, 2, 3):
            body = [b for _m, sel, b in SITE_CSS if sel == f'{UNDER}[data-effects="{effect}"] .yule-{effect}-{layer}'][0]
            assert f"var(--art-yule-{effect}-{layer}-w, 0)" in body and "var(--yule-fx-s)" in body
            assert f"background-image: var(--art-yule-snow-{layer}, none)" in body if effect == "snow" else f"background-image: var(--art-yule-motes-{layer}-light, var(--art-yule-motes-{layer}, none))" in body, (effect, layer)
            assert re.search(r"animation: yule-snow-fall \d+s linear infinite;" if effect == "snow" else r"animation: yule-motes-rise \d+s linear infinite, yule-motes-sway \d+s ease-in-out infinite alternate, yule-motes-twinkle [\d.]+s step-end infinite;", body), (effect, layer)
            seconds.append(int(re.search(r"animation: yule-[a-z]+-[a-z]+ (\d+)s", body).group(1)))
        assert seconds == sorted(seconds, reverse=True) and len(set(seconds)) == 3, f"the farthest layer of the {effect} is the slowest"
    for layer in (1, 2, 3):  # (the dark theme: the system's, or the button's, has the bright tiles; the light theme has the deeper ones)
        dark = [b for _m, sel, b in SITE_CSS if sel in (f'{UNDER}[data-effects="motes"]:not([data-theme="light"]) .yule-motes-{layer}', f'{UNDER}[data-effects="motes"][data-theme="dark"] .yule-motes-{layer}')]
        assert dark == [f"background-image: var(--art-yule-motes-{layer}, none);"] * 2
    assert [m for m, sel, b in SITE_CSS if sel == f'{UNDER}[data-effects="motes"]:not([data-theme="light"]) .yule-motes-1'] == [("@media (prefers-color-scheme: dark)",)]
    shared = [b for _m, sel, b in SITE_CSS if sel == f'{UNDER}[data-effects="snow"] .yule-snow > span, {UNDER}[data-effects="motes"] .yule-motes > span']
    assert len(shared) == 1 and "image-rendering: pixelated" in shared[0] and "will-change: transform" in shared[0] and "position: absolute" in shared[0] and "background-repeat: repeat" in shared[0]
    snow_layers = [b for _m, sel, b in SITE_CSS if sel == f'{UNDER}[data-effects="snow"] .yule-snow > span'][0]
    assert "left: 0" in snow_layers and "width: calc(100% + var(--yule-fx-w))" in snow_layers and "top: calc(var(--yule-fx-h) * -1)" in snow_layers and "height: calc(100% + var(--yule-fx-h))" in snow_layers  # (the layer is a tile wider than the window to the right and a tile taller above: it still covers the window when the loop has moved it a tile left and down)
    assert "drop-shadow(" in snow_layers, "a one pixel shadow, so that the white flakes show on the parchment of the light theme"
    assert [b for _m, sel, b in SITE_CSS if sel in (f'{UNDER}[data-effects="snow"][data-theme="dark"] .yule-snow > span', f'{UNDER}[data-effects="snow"]:not([data-theme="light"]) .yule-snow > span')] == ["filter: none;"] * 2
    motes_layers = [b for _m, sel, b in SITE_CSS if sel == f'{UNDER}[data-effects="motes"] .yule-motes > span'][0]
    assert "top: 0" in motes_layers and "left: -16px" in motes_layers and "width: calc(100% + 32px)" in motes_layers and "height: calc(100% + var(--yule-fx-h))" in motes_layers  # (a tile taller below, and a margin for the sway on each side: it still covers the window when it has risen a tile and swayed)


def test_the_buttons_are_hidden_in_the_stylesheet_whatever_the_page_does_until_art_css_shows_them():
    assert [body for media, selector, body in SITE_CSS if selector == ".season-toggle, .effects-toggle, .motion-toggle"] == ["display: none;"]
    art_css = (STATIC / "art" / "art.css").read_text(encoding="utf-8")
    for rule in art_process.SEASON_CONTROL_RULES:
        assert (rule in art_css) == bool(art.season_assets()), "the site shows the festival's button exactly when it has festive art"
    listed = json.loads((STATIC / "art" / "manifest.json").read_text(encoding="utf-8"))["assets"]
    for rule in art_process.EFFECTS_CONTROL_RULES:
        assert (rule in art_css) == any("switch" in entry for entry in listed.values()), "the button of the effects is shown exactly when the site has an effect"
    for rule in art_process.MOTION_CONTROL_RULES:
        assert (rule in art_css) == any("switch" in entry or len(entry.get("frames", [])) > 1 for entry in listed.values() if "season" in entry), "the button of the movement is shown exactly when something festive moves"


def test_every_rule_that_stops_motion_is_for_a_root_that_has_not_chosen_movement():
    """For a visitor whose system asks for less motion the site stops all of it, and the festive art stops too; a visitor who chooses movement has ``data-motion="on"`` on the root (only in the weeks, and while the art is on), and every
    rule of the stylesheet that is for the system's request is for a root without that mark: the one that stops every animation, the ones that take the festive effects, the flames and the lights of the banner away."""
    stops = [(media, selector, body) for media, selector, body in SITE_CSS if any("prefers-reduced-motion: reduce" in m for m in media) and not any("max-width: 55.99rem" in m for m in media)]
    assert len(stops) >= 8, "the festive stops are there"
    plain = {key for key, entry in json.loads((STATIC / "art" / "manifest.json").read_text(encoding="utf-8"))["assets"].items() if "season" not in entry and entry["kind"] == "strip" and len(entry["frames"]) > 1}
    assert plain == {"torch", "coin", "mail", "dwarf"}, "the strips of the plain art that move: the rule below says each"
    for media, selector, body in stops:
        for part in parts_of(selector):
            if part in ("*", "*::before", "*::after"):  # (no transition and no smooth scroll is given back: the choice is about the festive art)
                assert body == "transition: none !important; scroll-behavior: auto !important;", (media, part)
            elif part.startswith(':root[data-motion="on"]'):  # (and the plain art stays still with the choice: the About page says the button is about the festive art)
                assert part == ':root[data-motion="on"] :is(' + ", ".join(f".art-{key}" for key in sorted(plain, key=["torch", "coin", "mail", "dwarf"].index)) + ")" and body == "animation: none !important;", (media, part)
            else:
                assert ':not([data-motion="on"])' in part, (media, part)
    assert any("animation: none !important" in body and ':not([data-motion="on"]) *' in selector for _m, selector, body in stops), "the rule that stops every animation is among them"
    for media, selector, body in SITE_CSS:  # (the one rule that is for the system's request and the narrow header's band too)
        if any("prefers-reduced-motion: reduce" in m and "max-width: 55.99rem" in m for m in media):
            assert all(':not([data-motion="on"])' in part for part in parts_of(selector)), selector
    assert 'matchMedia' not in (STATIC / "season.js").read_text(encoding="utf-8") and "prefers-reduced-motion" not in (STATIC / "season.js").read_text(encoding="utf-8"), "the stylesheet decides what the system's request means, and the script does not ask"


@pytest.mark.parametrize("name", ["site.css", "art/art.css"])
def test_no_stylesheet_has_a_festive_rule_that_is_not_under_a_season_the_definition_has(name):
    text = (STATIC / name).read_text(encoding="utf-8")
    for name_found in re.findall(r':root\[data-season="([a-z-]+)"\]', text):
        assert name_found in season.names(), name_found
    for attribute, value in re.findall(r"\[(data-effects)=\"([a-z]+)\"\]", text):
        assert (attribute, value) in season.SWITCHES.values(), (attribute, value)


def test_in_forced_colours_the_band_of_lights_drawn_behind_the_words_of_a_narrow_windows_header_is_not_drawn():
    """The pictures of the theme that sit under words are taken away in forced colours (the list that begins with the page's own boxes); the string of lights behind the header's words is one more."""
    forced = [(media, selector, body) for media, selector, body in SITE_CSS if any("forced-colors: active" in m for m in media)]
    assert [(selector, body) for _m, selector, body in forced if "site-header::before" in selector] == [(f"{UNDER} .has-yule-lights-base .site-header::before", "display: none;")]
