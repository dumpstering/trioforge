"""The festive art as the build and the tool see it: which manifest entries are festive, the stylesheet rules that are written under the season's attribute and nowhere else, and the budget of their own.

A manifest entry may name a season (``"season": "yule"``). ``scripts/art_process.py`` writes the rules of such an entry into ``art.css`` under ``:root[data-season="yule"]``, which the browser sets before
the first paint in the weeks of the season and while the visitor has not turned the art off, so that a festive file is fetched only then; its PNG weighs against ``art.SEASON_BUDGET_BYTES``, not against the
215 KB of the plain art. The site has no festive art yet: these tests use made-up entries and made-up files, and the last ones hold that the committed art has none.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from test_art_process import ART, BLUE, CLEAR, CREAM, RED, art_process, needs_pillow, picture, write_source  # noqa: F401

from trioforge.site import art, build, season

REPO = Path(__file__).resolve().parents[2]
KB = 1024

PLAIN = {"source": "plate.png", "kind": "still", "size": [3, 3], "background": "#f6e7bd", "crop": "auto", "scale": 2, "use": "a plain one"}
CANDLE = {"source": "sheet.png", "kind": "strip", "size": [4, 2], "grid": [2, 1], "frames": [0, 1], "duration_ms": 600, "scale": 2, "season": "yule", "use": "beside the brand"}
HERO = {"source": "ground.png", "kind": "still", "size": [2, 2], "background": None, "opaque": True, "scale": 1, "season": "yule", "use": "the home page"}
GROUND = {"source": "ground.png", "kind": "tile", "size": [2, 2], "season": "yule", "use": "a tile of the festival"}
FACTS = {
    "plate": {"w": 1, "h": 1, "frames": 1, "scale": 4},
    "yule-candle": {"w": 2, "h": 2, "frames": 2, "scale": 2},
    "yule-hero": {"w": 2, "h": 2, "frames": 1, "scale": 3},
    "yule-ground": {"w": 2, "h": 2, "frames": 1, "scale": 1},
}
MADE_UP = {"assets": {"plate": PLAIN, "yule-candle": CANDLE, "yule-hero": HERO, "yule-ground": GROUND}}
UNDER = ':root[data-season="yule"]'


def rules_of(css: str) -> list[str]:
    """The rules of a stylesheet that has no nesting but ``@keyframes``, one string each (a comment is not a rule)."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    return [piece.strip() for piece in re.findall(r"@keyframes[^{]*\{\s*[^{}]*\{[^{}]*\}\s*\}|[^{}@]+\{[^{}]*\}", css)]


# ---- the budget of their own -------------------------------------------------------------------------------------------------------------------------------------


def test_the_festive_art_has_a_budget_of_its_own_and_the_plain_art_keeps_its_215_kb_for_what_is_not_festive():
    assert art.SEASON_BUDGET_BYTES == 200 * KB and art.BUDGET_BYTES == 215 * KB
    assert build.LIMITS["art"] == art.BUDGET_BYTES and build.LIMITS["season_art"] == art.SEASON_BUDGET_BYTES == art_process.SEASON_BUDGET_BYTES


def test_the_assets_that_name_a_season_are_the_manifests_and_name_a_season_the_definition_has():
    """The site has no festive art yet, and then the set is empty; when it has some, every entry that names a season names one of ``static/season.json``, and its file is there."""
    listed = json.loads((ART / "manifest.json").read_text(encoding="utf-8"))["assets"]
    assert art.season_assets() == {name for name, entry in listed.items() if "season" in entry}
    for name in art.season_assets():
        assert listed[name]["season"] in season.names() and (ART / f"{name}.png").is_file() and listed[name]["kind"] != "sheet", name


def test_the_assets_that_name_a_season_are_found_in_the_manifest_whatever_their_kind(monkeypatch):
    monkeypatch.setattr(art, "_listed", lambda: {**MADE_UP["assets"], "bad": {"season": 3}, "text": "x"})
    assert art.season_assets() == {"yule-candle", "yule-hero", "yule-ground"}


def test_the_bytes_of_the_png_are_counted_in_two_sums_by_name(monkeypatch):
    sizes = {"tile": 100, "torch": 50, "yule-candle": 7, "yule-hero": 11}
    assert art.art_bytes(sizes, {"yule-candle", "yule-hero"}) == (150, 18)
    assert art.art_bytes(sizes, set()) == (168, 0)
    assert art.art_bytes({}, {"yule-candle"}) == (0, 0)
    monkeypatch.setattr(art, "season_assets", lambda: frozenset({"yule-hero"}))
    assert art.art_bytes(sizes) == (157, 11)  # (by default the manifest's: here made up)


def budget_files(plain: int, festive_first: int, festive_second: int = 0):
    page = "trio/pal-mnk-ber/index.html"
    files = {page: b"<html></html>", "assets/app-AAAAAAAA.js": b"let a=1;", "assets/boot-BBBBBBBB.js": b"let b=2;", "assets/tile-AAAAAAAA.png": b"x" * plain, "assets/yule-candle-AAAAAAAA.png": b"x" * festive_first}
    if festive_second:
        files["assets/yule-hero-CCCCCCCC.png"] = b"x" * festive_second
    kwargs = dict(trio_pages=[page], first_load_assets={page: ["assets/app-AAAAAAAA.js", "assets/boot-BBBBBBBB.js"]})
    return files, kwargs


def test_the_build_counts_the_festive_pngs_apart_from_the_plain_ones(monkeypatch):
    monkeypatch.setattr(art, "season_assets", lambda: frozenset({"yule-candle", "yule-hero"}))
    files, kwargs = budget_files(art.BUDGET_BYTES, 150 * KB, 50 * KB)
    sizes = build.check_budgets(files, **kwargs)
    assert sizes["art"] == art.BUDGET_BYTES, "the festive files are not in the 215 KB"
    assert sizes["season_art"] == 200 * KB == art.SEASON_BUDGET_BYTES, "and the festive art at its own limit is within it"


def test_the_plain_art_is_not_given_room_by_the_festive_art_and_the_festive_art_is_not_given_room_by_the_plain(monkeypatch):
    monkeypatch.setattr(art, "season_assets", lambda: frozenset({"yule-candle", "yule-hero"}))
    files, kwargs = budget_files(art.BUDGET_BYTES + 1, 10)
    with pytest.raises(build.BudgetError, match=r"the art is 215\.0 KB in all \(limit 215 KB\)") as plain:
        build.check_budgets(files, **kwargs)
    assert "festive" not in str(plain.value)
    files, kwargs = budget_files(1000, 150 * KB, 50 * KB + 1)
    with pytest.raises(build.BudgetError, match=r"the festive art is 200\.0 KB in all \(limit 200 KB\)") as festive:
        build.check_budgets(files, **kwargs)
    assert "the art is" not in str(festive.value).replace("the festive art is", "")


def test_without_festive_art_the_build_counts_what_it_always_did(monkeypatch):
    monkeypatch.setattr(art, "season_assets", lambda: frozenset())
    files, kwargs = budget_files(art.BUDGET_BYTES - 5, 5)
    sizes = build.check_budgets(files, **kwargs)
    assert sizes["art"] == art.BUDGET_BYTES and sizes["season_art"] == 0


# ---- the rules, under the attribute of the season and nowhere else ------------------------------------------------------------------------------------------------


def test_every_rule_of_a_festive_asset_is_under_the_attribute_of_its_season_and_no_other_rule_names_its_file():
    css = art_process.render_css(MADE_UP, FACTS)
    festive_keys = [key for key, entry in MADE_UP["assets"].items() if "season" in entry]
    for rule in rules_of(css):
        names_festive = any(key in rule for key in festive_keys)
        if rule.startswith("@keyframes"):
            continue  # (an animation names no file; it is used only by the rules that are under the attribute)
        if names_festive:
            assert rule.startswith(UNDER), rule
        else:
            assert "yule" not in rule, rule
    for found in re.finditer(r"url\(", css):  # no festive file is named but in a rule under the attribute
        start = css.rfind("\n", 0, found.start()) + 1
        line = css[start : css.find("\n", found.start())]
        if "yule" in line:
            assert line.startswith(UNDER), line
    assert css.count('url("yule-') == 3


def test_the_properties_and_the_classes_of_a_festive_asset_are_the_ones_of_a_plain_asset_under_the_selector():
    css = art_process.render_css(MADE_UP, FACTS)
    assert f'{UNDER}{{--art-yule-candle:url("yule-candle.png");--art-yule-candle-w:2;--art-yule-candle-h:2;' in css
    assert "--art-yule-hero:url(\"yule-hero.png\");--art-yule-hero-w:2;--art-yule-hero-h:2" in css
    assert "--art-yule-ground:url(\"yule-ground.png\")" in css
    # the class of a still and of a strip: whole scales, pixels not smoothed, an animation that steps through the frames of the strip and rests on the first one
    candle = next(rule for rule in rules_of(css) if rule.startswith(f"{UNDER} .art-yule-candle{{"))
    assert "width:calc(2px*var(--art-s,2)*var(--art-m,1))" in candle and "image-rendering:crisp-edges;image-rendering:pixelated" in candle
    assert "background:var(--art-yule-candle) 0 0/calc(4px*var(--art-s,2)*var(--art-m,1)) calc(2px*var(--art-s,2)*var(--art-m,1)) no-repeat" in candle
    assert "animation:art-yule-candle 600ms steps(2) infinite" in candle
    assert "@keyframes art-yule-candle{to{background-position:calc(-4px*var(--art-s,2)*var(--art-m,1)) 0}}" in css
    hero = next(rule for rule in rules_of(css) if rule.startswith(f"{UNDER} .art-yule-hero{{"))
    assert "width:calc(2px*var(--art-s,1)*var(--art-m,1))" in hero and "animation" not in hero
    assert not [rule for rule in rules_of(css) if ".art-yule-ground" in rule]  # a tile has no class, only its properties


def test_the_plain_assets_are_written_as_they_always_were_and_before_the_festive_ones():
    only_plain = art_process.render_css({"assets": {"plate": PLAIN}}, FACTS)
    both = art_process.render_css(MADE_UP, FACTS)
    assert both.startswith(only_plain.rstrip("\n")), "a festive entry adds to the end of the stylesheet and changes nothing before it"
    assert "yule" not in only_plain and "season" not in only_plain


def test_the_control_that_turns_the_art_off_is_shown_only_where_the_site_has_festive_art():
    """The button is in every page, hidden; the stylesheet shows it, in the weeks of a season, when the art is there to turn off, and keeps its room from the first frame (the root has the window's mark before the paint)."""
    css = art_process.render_css(MADE_UP, FACTS)
    assert ":root[data-season-window] .season-toggle{display:inline-block}" in css
    assert ":root[data-season-window] .season-toggle:not([data-live]){visibility:hidden}" in css  # (a box from the first frame, out of sight until the page script has made the button work)
    assert "season-toggle" not in art_process.render_css({"assets": {"plate": PLAIN}}, FACTS)
    assert ("season-toggle" in (ART / "art.css").read_text(encoding="utf-8")) == bool(art.season_assets())  # (the committed stylesheet shows the button exactly when the site has festive art: none yet, no button)


def test_the_committed_stylesheet_of_the_art_names_a_festive_asset_only_under_its_season_and_none_when_the_site_has_none():
    css = (ART / "art.css").read_text(encoding="utf-8")
    if not art.season_assets():
        assert "data-season" not in css and "yule" not in css
    for rule in rules_of(css):
        if any(re.search(rf"(?<![a-z0-9-]){re.escape(name)}(?![a-z0-9-])", rule) for name in art.season_assets()) and not rule.startswith("@keyframes"):
            assert rule.startswith(":root[data-season="), rule


def test_a_season_that_the_definition_does_not_have_a_sheet_and_a_season_that_is_no_name_are_refused():
    for entry, message in (
        ({**HERO, "season": "easter"}, "no season called 'easter'"),
        ({**HERO, "season": 3}, "season is the name of one"),
        ({**HERO, "season": ""}, "season is the name of one"),
        ({**HERO, "season": None}, "season is the name of one"),
        ({"kind": "sheet", "size": [2, 2], "columns": 1, "cells": {"a": {"source": "a.png"}}, "season": "yule"}, "a sheet is no festive art"),
    ):
        with pytest.raises(art_process.ArtError, match=message):
            art_process.render_css({"assets": {"x": entry}}, {"x": {"w": 2, "h": 2, "frames": 1, "scale": 1}})


def test_the_rules_are_written_under_the_selector_the_season_module_gives():
    assert UNDER == season.selector("yule")
    css = art_process.render_css(MADE_UP, FACTS)
    assert css.count(UNDER) == 3 and css.count('data-season="') == css.count(UNDER)  # the properties, and the class of the strip and of the still


# ---- the tool: the files, and the budget of the festive art -------------------------------------------------------------------------------------------------------


@needs_pillow
def test_the_tool_writes_the_festive_pngs_beside_the_others_and_their_rules_at_the_end_of_the_one_stylesheet(tmp_path):
    source, out = tmp_path / "artist", tmp_path / "out"
    write_source(source)
    manifest = tmp_path / "manifest.json"
    entries = {
        "plate": {"source": "plate.png", "kind": "still", "size": [3, 3], "background": "#f6e7bd", "crop": "auto", "slice": 1},
        "yule-candle": {"source": "sheet.png", "kind": "strip", "size": [4, 2], "grid": [2, 1], "frames": [0, 1], "duration_ms": 500, "season": "yule"},
    }
    manifest.write_text(json.dumps({"assets": entries}), encoding="utf-8")
    facts = art_process.process(manifest, source, out)
    assert facts["yule-candle"] == {"w": 2, "h": 2, "frames": 2, "scale": 2}
    assert sorted(path.name for path in out.iterdir()) == ["art.css", "plate.png", "yule-candle.png"]
    css = (out / "art.css").read_text(encoding="utf-8")
    assert css.index(".art-plate{") < css.index(f"{UNDER}{{--art-yule-candle:")
    assert "animation:art-yule-candle 500ms steps(2) infinite" in css
    # the picture goes when its entry does, as any picture does (the stylesheet of the last run names it)
    manifest.write_text(json.dumps({"assets": {"plate": entries["plate"]}}), encoding="utf-8")
    art_process.process(manifest, source, out)
    assert sorted(path.name for path in out.iterdir()) == ["art.css", "plate.png"] and "yule" not in (out / "art.css").read_text(encoding="utf-8")


@needs_pillow
def test_the_command_line_holds_the_plain_art_and_the_festive_art_to_their_own_budgets(tmp_path, capsys, monkeypatch):
    source = tmp_path / "artist"
    write_source(source)
    manifest = tmp_path / "manifest.json"
    entries = {"plate": MADE_UP["assets"]["plate"], "yule-hero": {"source": "ground.png", "kind": "still", "size": [2, 2], "background": None, "season": "yule"}}
    manifest.write_text(json.dumps({"assets": entries}), encoding="utf-8")
    assert art_process.main([str(source), "--manifest", str(manifest), "--out", str(tmp_path / "out")]) == 0
    said = capsys.readouterr().out
    assert "festive" in said and f"budget {art.BUDGET_BYTES}" in said and f"budget {art.SEASON_BUDGET_BYTES}" in said
    plain_bytes = (tmp_path / "out" / "plate.png").stat().st_size
    festive_bytes = (tmp_path / "out" / "yule-hero.png").stat().st_size
    monkeypatch.setattr(art_process, "SEASON_BUDGET_BYTES", festive_bytes - 1)
    assert art_process.main([str(source), "--manifest", str(manifest), "--out", str(tmp_path / "out")]) == 1  # the festive art is over its own budget
    monkeypatch.setattr(art_process, "SEASON_BUDGET_BYTES", festive_bytes)
    monkeypatch.setattr(art_process, "BUDGET_BYTES", plain_bytes - 1)
    assert art_process.main([str(source), "--manifest", str(manifest), "--out", str(tmp_path / "out")]) == 1  # and the plain art is over its own, whatever the festive art weighs
    monkeypatch.setattr(art_process, "BUDGET_BYTES", plain_bytes)
    assert art_process.main([str(source), "--manifest", str(manifest), "--out", str(tmp_path / "out")]) == 0, "the plain budget does not count the festive file, and the festive one is not counted twice"


def test_the_totals_of_the_tool_split_the_pngs_by_the_manifest_it_was_given(tmp_path):
    for name, size in (("plate", 10), ("yule-hero", 4), ("yule-candle", 3), ("notes", 2)):
        (tmp_path / f"{name}.png").write_bytes(b"x" * size)
    manifest = {"assets": {"plate": PLAIN, "yule-hero": HERO, "yule-candle": CANDLE}}
    assert art_process.totals(tmp_path, manifest) == (12, 7)  # (a PNG that is none of the manifest's is plain art too: it is in the folder, and it would be sent)


# ---- an effect of the festival (the snow, the motes of light), and a plate that repeats its edges (the border) ---------------------------------------------------------

SNOW = {"source": "ground.png", "kind": "tile", "size": [2, 2], "season": "yule", "switch": "snow", "use": "a layer of snow"}
MOTES = {"source": "ground.png", "kind": "tile", "size": [2, 2], "season": "yule", "switch": "motes", "use": "a layer of motes of light"}
BORDER = {"source": "plate.png", "kind": "still", "size": [3, 3], "background": None, "slice": 1, "repeat": "round", "scale": 1, "season": "yule", "use": "a border"}
WITH_SWITCH = {"assets": {**MADE_UP["assets"], "yule-snow-1": SNOW, "yule-motes-1": MOTES, "yule-border": BORDER}}
SWITCH_FACTS = {**FACTS, "yule-snow-1": {"w": 2, "h": 2, "frames": 1, "scale": 1}, "yule-motes-1": {"w": 2, "h": 2, "frames": 1, "scale": 1}, "yule-border": {"w": 3, "h": 3, "frames": 1, "scale": 1}}
SNOW_UNDER = ':root[data-season="yule"][data-effects="snow"]'
MOTES_UNDER = ':root[data-season="yule"][data-effects="motes"]'


def test_the_selector_of_a_picture_of_an_effect_has_the_effects_attribute_too():
    assert season.SWITCHES == {"snow": ("data-effects", "snow"), "motes": ("data-effects", "motes")}
    assert season.selector("yule", "snow") == SNOW_UNDER and season.selector("yule", "motes") == MOTES_UNDER and season.selector("yule", None) == UNDER
    with pytest.raises(season.SeasonError, match="no switch called 'rain'"):
        season.selector("yule", "rain")


def test_a_picture_of_an_effect_is_written_under_the_season_and_the_effects_attributes_both_and_after_the_seasons_own():
    css = art_process.render_css(WITH_SWITCH, SWITCH_FACTS)
    lines = css.splitlines()
    assert f'{SNOW_UNDER}{{--art-yule-snow-1:url("yule-snow-1.png");--art-yule-snow-1-w:2;--art-yule-snow-1-h:2}}' in lines
    assert f'{MOTES_UNDER}{{--art-yule-motes-1:url("yule-motes-1.png");--art-yule-motes-1-w:2;--art-yule-motes-1-h:2}}' in lines
    for name, under_effect in (("snow", SNOW_UNDER), ("motes", MOTES_UNDER)):
        assert not [line for line in lines if f"yule-{name}" in line and not line.startswith(under_effect)], f"the file of a layer of the {name} is named in no rule that is not under both"
    first_effect = min(lines.index(line) for line in lines if line.startswith((SNOW_UNDER, MOTES_UNDER)))
    assert lines.index(next(line for line in lines if line.startswith(f'{UNDER}{{--art-yule-candle'))) < first_effect
    assert not [line for line in lines if ".art-yule-snow-1" in line or ".art-yule-motes-1" in line], "a tile has no class: the page draws it from its properties"


def test_a_plate_that_repeats_its_edges_says_how_in_a_property_of_its_own():
    css = art_process.render_css(WITH_SWITCH, SWITCH_FACTS)
    assert f"{UNDER}{{" in css and "--art-yule-border-slice:1 1 1 1;--art-yule-border-st:1;--art-yule-border-sr:1;--art-yule-border-sb:1;--art-yule-border-sl:1;--art-yule-border-repeat:round" in css
    for value in ("stretch", "repeat", "round", "space"):
        assert f"--art-x-repeat:{value}" in art_process.render_css({"assets": {"x": {**BORDER, "repeat": value, "season": "yule"}}}, {"x": SWITCH_FACTS["yule-border"]})


def test_the_button_of_the_effects_is_shown_only_where_the_site_has_a_picture_of_an_effect_and_an_effect_can_be_drawn():
    assert art_process.EFFECTS_CONTROL_RULES == (
        ":root[data-season] .effects-toggle{display:inline-block}",
        '@media (prefers-reduced-motion:reduce){:root[data-season]:not([data-motion="on"]) .effects-toggle{visibility:hidden}}',
        ":root[data-season-window] .effects-toggle:not([data-live]){visibility:hidden}",
    ), "shown while the art is on; for a visitor whose system asks for less motion, out of sight but in its room (so that pressing Movement shows it where nothing moves) unless the visitor chose movement; out of sight until its script has made it work"
    with_effects = art_process.render_css(WITH_SWITCH, SWITCH_FACTS)
    only_snow = art_process.render_css({"assets": {**MADE_UP["assets"], "yule-snow-1": SNOW}}, SWITCH_FACTS)
    without = art_process.render_css(MADE_UP, FACTS)
    assert all(rule in with_effects and rule in only_snow and rule not in without for rule in art_process.EFFECTS_CONTROL_RULES)
    assert all(rule in with_effects and rule in without for rule in art_process.SEASON_CONTROL_RULES)
    assert not [rule for rule in art_process.SEASON_CONTROL_RULES if "[hidden]" in rule], "the hidden attribute cannot be overridden by a rule: the buttons of the festival have none"


def test_the_button_of_the_movement_is_shown_only_to_a_visitor_whose_system_asks_for_less_motion_and_only_where_something_festive_moves():
    assert art_process.MOTION_CONTROL_RULES == (
        "@media (prefers-reduced-motion:reduce){:root[data-season] .motion-toggle{display:inline-block}}",
        ":root[data-season-window] .motion-toggle:not([data-live]){visibility:hidden}",
    )
    stills = {"assets": {"yule-hero": HERO, "yule-ground": GROUND}}
    still_facts = {"yule-hero": FACTS["yule-hero"], "yule-ground": FACTS["yule-ground"]}
    assert not [rule for rule in art_process.MOTION_CONTROL_RULES if rule in art_process.render_css(stills, still_facts)], "nothing moves: no button for movement"
    assert all(rule in art_process.render_css(MADE_UP, FACTS) for rule in art_process.MOTION_CONTROL_RULES), "a strip of more than one frame moves"
    only_snow = art_process.render_css({"assets": {"yule-hero": HERO, "yule-snow-1": SNOW}}, {"yule-hero": FACTS["yule-hero"], "yule-snow-1": SWITCH_FACTS["yule-snow-1"]})
    assert all(rule in only_snow for rule in art_process.MOTION_CONTROL_RULES), "an effect moves"
    assert not [rule for rule in art_process.MOTION_CONTROL_RULES if "[hidden]" in rule]


@pytest.mark.parametrize(
    ("entry", "message"),
    [
        ({**SNOW, "switch": "rain"}, "switch is the name of one of the switches"),
        ({**SNOW, "switch": 3}, "switch is the name of one of the switches"),
        ({"source": "ground.png", "kind": "tile", "size": [2, 2], "switch": "snow"}, "needs a season"),
        ({**BORDER, "repeat": "tile"}, "repeat is one of"),
        ({**BORDER, "slice": None}, "repeat is for a plate"),
    ],
)
def test_a_bad_switch_or_repeat_is_refused_with_its_reason(entry, message):
    with pytest.raises(art_process.ArtError, match=message):
        art_process.render_css({"assets": {"x": entry}}, {"x": {"w": 2, "h": 2, "frames": 1, "scale": 1}})


# ---- a strip whose frames are one under another, for a layer that repeats across (the flames of the string of lights) ------------------------------------------------

STACK = {"source": "sheet.png", "kind": "strip", "size": [4, 2], "grid": [1, 2], "frames": [0, 1], "stack": "column", "duration_ms": 400, "scale": 1, "season": "yule"}


def test_a_strip_that_is_stacked_in_a_column_moves_the_picture_up_and_repeats_across():
    css = art_process.render_css({"assets": {"yule-flames": STACK}}, {"yule-flames": {"w": 4, "h": 1, "frames": 2, "scale": 1}})
    rule = next(rule for rule in rules_of(css) if rule.startswith(f"{UNDER} .art-yule-flames{{"))
    assert "width:calc(4px*var(--art-s,1)*var(--art-m,1))" in rule and "height:calc(1px*var(--art-s,1)*var(--art-m,1))" in rule
    assert "background:var(--art-yule-flames) 0 0/calc(4px*var(--art-s,1)*var(--art-m,1)) calc(2px*var(--art-s,1)*var(--art-m,1)) no-repeat" in rule
    assert "animation:art-yule-flames 400ms steps(2) infinite" in rule
    assert "@keyframes art-yule-flames{to{background-position:0 calc(-2px*var(--art-s,1)*var(--art-m,1))}}" in css


@needs_pillow
def test_the_tool_writes_the_frames_of_a_stack_one_under_another_in_the_order_kept(tmp_path):
    source = tmp_path / "artist"
    source.mkdir()
    picture([[RED, RED], [BLUE, BLUE], [RED, BLUE], [BLUE, RED]]).save(source / "col.png")  # (2 wide, 4 high: two frames of 2 x 2, one under the other)
    entry = {"source": "col.png", "kind": "strip", "size": [2, 4], "background": None, "grid": [1, 2], "frames": [1, 0], "stack": "column", "duration_ms": 400}
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"assets": {"flames": entry}}), encoding="utf-8")
    facts = art_process.process(manifest, source, tmp_path / "out")
    assert facts["flames"] == {"w": 2, "h": 2, "frames": 2, "scale": 1}
    made = art_process.Image.open(tmp_path / "out" / "flames.png").convert("RGBA")
    assert made.size == (2, 4), "one under the other, not side by side"
    assert made.getpixel((0, 0)) == RED and made.getpixel((1, 0)) == BLUE and made.getpixel((0, 2)) == RED and made.getpixel((1, 2)) == RED  # (the second frame of the source first)


@needs_pillow
@pytest.mark.parametrize("bad", ["rows", 3, None])
def test_a_stack_that_is_not_row_or_column_is_refused(bad):
    entry = {"kind": "strip", "size": [4, 2], "grid": [2, 1], "frames": [0, 1], "stack": bad}
    with pytest.raises(art_process.ArtError, match="stack is"):
        art_process.make_asset(entry, picture([[RED, BLUE, RED, BLUE], [BLUE, RED, BLUE, RED]]))
    with pytest.raises(art_process.ArtError, match="stack is"):
        art_process.make_asset({"kind": "still", "size": [4, 2], "stack": "column"}, picture([[RED, BLUE, RED, BLUE], [BLUE, RED, BLUE, RED]]))


# ---- a strip that is two states of one piece, which the stylesheet switches by position and the tool does not animate (the mouth of the mistletoe) ---------------------------------

STATES = {"source": "sheet.png", "kind": "strip", "size": [4, 2], "grid": [2, 1], "frames": [0, 1], "animate": False, "scale": 2, "season": "yule"}


def test_a_strip_that_is_not_animated_is_one_picture_of_all_its_frames_and_nothing_moves_it():
    css = art_process.render_css({"assets": {"yule-mouth": STATES}}, {"yule-mouth": {"w": 2, "h": 2, "frames": 2, "scale": 2}})
    rule = next(rule for rule in rules_of(css) if rule.startswith(f"{UNDER} .art-yule-mouth{{"))
    assert "width:calc(2px*var(--art-s,2)*var(--art-m,1))" in rule and "height:calc(2px*var(--art-s,2)*var(--art-m,1))" in rule, "the element shows one frame"
    assert "background:var(--art-yule-mouth) 0 0/calc(4px*var(--art-s,2)*var(--art-m,1)) calc(2px*var(--art-s,2)*var(--art-m,1)) no-repeat" in rule, "and keeps the size of the whole strip, which the stylesheet moves"
    assert "animation" not in css and "@keyframes" not in css, "the tool animates nothing that the entry says is not an animation"
    assert "--art-yule-mouth-w:2;--art-yule-mouth-h:2" in css, "the properties carry the width of one frame, which is how far the stylesheet moves it"
    assert ".motion-toggle" not in css, "and the site does not ask a visitor who wants no motion to allow movement for it: nothing of it moves by itself"


def test_a_strip_that_is_animated_still_is_one_by_default_and_makes_the_site_offer_movement():
    for entry in (CANDLE, {**CANDLE, "animate": True}):
        css = art_process.render_css({"assets": {"yule-candle": entry}}, {"yule-candle": {"w": 2, "h": 2, "frames": 2, "scale": 2}})
        assert "animation:art-yule-candle 600ms steps(2) infinite" in css and ".motion-toggle" in css


@needs_pillow
@pytest.mark.parametrize("bad", ["no", 0, None, 1])
def test_animate_is_true_or_false_and_nothing_else(bad):
    with pytest.raises(art_process.ArtError, match="animate is"):
        art_process.make_asset({"kind": "strip", "size": [4, 2], "grid": [2, 1], "frames": [0, 1], "animate": bad}, picture([[RED, BLUE, RED, BLUE], [BLUE, RED, BLUE, RED]]))
    with pytest.raises(art_process.ArtError, match="animate is"):
        art_process.make_asset({"kind": "still", "size": [4, 2], "animate": False}, picture([[RED, BLUE, RED, BLUE], [BLUE, RED, BLUE, RED]]))


# ---- the committed vine: one green and brown vine everywhere, and the pieces that are made to meet it -----------------------------------------------------------------------------


def committed(key: str):
    return art_process.Image.open(ART / f"{key}.png").convert("RGBA")


def column(image, x: int) -> list[tuple[int, int, int, int]]:
    return [image.getpixel((x, y)) for y in range(image.height)]


def colour_distance(p, q) -> int:
    return max(abs(p[i] - q[i]) for i in range(4))


def rows_that_differ(image, left: int, right: int, top: int = 0, bottom: int | None = None) -> int:
    """How many rows of the picture change by more than a shade between two columns of it."""
    bottom = image.height if bottom is None else bottom
    return sum(1 for y in range(top, bottom) if colour_distance(image.getpixel((left, y)), image.getpixel((right, y))) > 40)


@needs_pillow
@pytest.mark.parametrize("key", ["yule-lights-base", "yule-lights-still"])
def test_the_string_of_lights_is_one_tile_whose_right_edge_goes_on_into_its_left_edge_as_gently_as_it_goes_on_anywhere_in_it(key):
    image = committed(key)
    assert image.size == (512, 66), "one period of 512, the same for all three layers"
    inside = [rows_that_differ(image, x, x + 1) for x in range(image.width - 1)]
    seam = rows_that_differ(image, image.width - 1, 0)
    assert seam <= max(inside), f"the join of the tile with the next one changes {seam} rows at once, more than any two columns inside it ({max(inside)}): it would show as a seam, not as one vine"
    last, first = {y for y, p in enumerate(column(image, image.width - 1)) if p[3]}, {y for y, p in enumerate(column(image, 0)) if p[3]}
    assert last and first and all(any(abs(y - z) <= 1 for z in first) for y in last) and all(any(abs(y - z) <= 1 for z in last) for y in first), "the vine meets itself across the join"


@needs_pillow
def test_the_flames_of_the_string_are_eight_frames_of_the_same_period_and_meet_themselves_across_the_join():
    flames = committed("yule-lights-flames")
    assert flames.size == (512, 66 * 8)
    for frame in range(8):
        top, bottom = frame * 66, frame * 66 + 66
        inside = [rows_that_differ(flames, x, x + 1, top, bottom) for x in range(flames.width - 1)]
        assert rows_that_differ(flames, flames.width - 1, 0, top, bottom) <= max(inside), frame
    assert flames.crop((0, 0, 512, 66)).tobytes() != flames.crop((0, 66, 512, 132)).tobytes(), "the frames differ"


@needs_pillow
def test_the_corner_is_made_of_the_strings_own_greens_and_is_the_size_of_a_piece_of_the_same_art():
    corner, string = committed("yule-corner"), committed("yule-lights-still")
    assert corner.size == (64, 72)
    made_of = {p[:3] for p in corner.getdata() if p[3]}
    palette = {p[:3] for p in string.getdata() if p[3]}
    assert made_of and made_of <= palette, f"{len(made_of - palette)} colours of the corner are not in the string's: a different green would show beside it"
    assert {p[3] for p in corner.getdata()} <= {0, 255}, "no anti-aliasing: the art is pixels"


@needs_pillow
def test_the_mistletoe_strip_is_the_closed_mouth_then_the_open_one_of_one_size():
    strip = committed("yule-mistletoe")
    assert strip.size == (150, 82)
    closed, opened = strip.crop((0, 0, 75, 82)), strip.crop((75, 0, 150, 82))
    assert closed.tobytes() != opened.tobytes() and closed.getbbox() and opened.getbbox()
    assert closed.getbbox()[1] == opened.getbbox()[1] == 0, "both hang from the top of the frame, where the header's lower edge is"


# ---- a picture may be written at a zlib level of its own: the same pixels, other bytes -------------------------------------------------------------------------------


@needs_pillow
def test_a_picture_written_at_a_level_of_its_own_has_other_bytes_and_the_same_pixels(tmp_path):
    source = tmp_path / "artist"
    source.mkdir()
    image = art_process.Image.new("RGBA", (64, 64))
    for y in range(64):
        for x in range(64):
            image.putpixel((x, y), ((x * 7 + y * 13) % 251, (x * y) % 241, (x + 3 * y) % 239, 255))  # (a picture with many colours, so that the compressor has choices to make)
    image.save(source / "noisy.png")
    entry = {"source": "noisy.png", "kind": "still", "size": [64, 64], "background": None}
    made = {}
    for name, level in (("tool", None), ("one", 1), ("nine", 9)):
        manifest = tmp_path / f"{name}.json"
        manifest.write_text(json.dumps({"assets": {"noisy": {**entry, **({} if level is None else {"png_level": level})}}}), encoding="utf-8")
        art_process.process(manifest, source, tmp_path / name)
        made[name] = (tmp_path / name / "noisy.png").read_bytes()
    assert made["one"] != made["nine"] and made["one"] != made["tool"], "another level, other bytes"
    assert len(made["one"]) > len(made["nine"]), "a lower level is a larger file"

    def pixels(data: bytes):
        import io

        return art_process.Image.open(io.BytesIO(data)).convert("RGBA").tobytes()

    assert pixels(made["one"]) == pixels(made["nine"]) == pixels(made["tool"]), "and the same picture"


def test_the_level_of_a_picture_is_a_whole_number_from_1_to_9():
    assert art_process.png_level_of({}) is None
    assert [art_process.png_level_of({"png_level": n}) for n in range(1, 10)] == list(range(1, 10))
    for bad in (0, 10, -1, 6.5, "8", True, None):
        with pytest.raises(art_process.ArtError, match="png_level is a whole number from 1 to 9"):
            art_process.png_level_of({"png_level": bad})
