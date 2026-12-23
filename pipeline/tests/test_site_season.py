"""The festive season: one definition (``static/season.json``) that the build and the browser both read, and the window of dates it holds.

A season is a name and the first and the last day of its window as month and day; the window may cross the end of the year. The browser decides whether it is in the window, by the visitor's own date
(``static/season.js``, tests-js/season.test.mjs); Python reads the same file for the names that the manifest of the art may use, for the selector the seasonal rules are written under, and for the
words of the About page.
"""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

import pytest

from trioforge.site import season

REPO = Path(__file__).resolve().parents[2]
STATIC = REPO / "pipeline" / "trioforge" / "site" / "static"


def test_the_definition_is_one_file_that_both_sides_read_and_it_holds_the_winter_festival():
    raw = json.loads((STATIC / "season.json").read_text(encoding="utf-8"))
    assert raw == {"yule": {"first": [12, 14], "last": [1, 6]}}
    assert season.DEFINITION_FILE == STATIC / "season.json"
    found = season.SEASONS["yule"]
    assert (found.name, found.first, found.last) == ("yule", (12, 14), (1, 6))
    assert season.names() == ("yule",)


def test_neither_side_repeats_the_name_or_the_dates_of_the_season():
    """The name, the first day and the last day are in the one file: no script and no module of the site writes them again."""
    for path in (STATIC / "season.js", REPO / "pipeline" / "trioforge" / "site" / "season.py", STATIC / "boot.js", STATIC / "theme.js"):
        text = path.read_text(encoding="utf-8")
        assert "yule" not in text.lower().replace("yule.json", ""), path.name
        assert not re.search(r"\[\s*12\s*,\s*14\s*\]|\[\s*1\s*,\s*6\s*\]", text), path.name
    assert "season.json" in (STATIC / "season.js").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("day", "inside"),
    [
        (date(2026, 12, 13), False),  # the day before the first
        (date(2026, 12, 14), True),  # the first day
        (date(2026, 12, 25), True),
        (date(2026, 12, 31), True),  # the last day of the year
        (date(2027, 1, 1), True),  # and the first of the next: the window crosses the end of the year
        (date(2027, 1, 6), True),  # the last day
        (date(2027, 1, 7), False),  # the day after the last
        (date(2026, 7, 1), False),  # far outside
        (date(2026, 2, 28), False),
        (date(2028, 2, 29), False),  # a leap day is outside, and does not break the comparison
        (date(2026, 1, 1), True),  # the window does not depend on the year
        (date(2031, 12, 20), True),
    ],
)
def test_the_window_of_the_winter_festival_holds_its_first_and_last_day_and_the_turn_of_the_year(day, inside):
    assert season.SEASONS["yule"].contains(day) is inside
    assert season.active(day) == ("yule" if inside else None)


def test_a_window_inside_one_year_holds_the_days_between_its_ends_and_no_others():
    harvest = season.Season("harvest", (9, 1), (10, 31))
    assert [harvest.contains(date(2026, m, d)) for m, d in [(8, 31), (9, 1), (9, 30), (10, 31), (11, 1), (12, 31), (1, 1)]] == [False, True, True, True, False, False, False]
    one_day = season.Season("one", (3, 3), (3, 3))
    assert [one_day.contains(date(2026, 3, d)) for d in (2, 3, 4)] == [False, True, False]


def test_the_first_season_that_holds_the_day_is_the_active_one(monkeypatch):
    monkeypatch.setattr(season, "SEASONS", {"a": season.Season("a", (6, 1), (6, 30)), "b": season.Season("b", (6, 15), (7, 15))})
    assert season.active(date(2026, 6, 20)) == "a" and season.active(date(2026, 7, 1)) == "b" and season.active(date(2026, 8, 1)) is None


def test_the_rules_of_a_season_are_written_under_the_attribute_the_browser_sets():
    assert season.ATTRIBUTE == "data-season" and season.WINDOW_ATTRIBUTE == "data-season-window"
    assert season.selector("yule") == ':root[data-season="yule"]'
    with pytest.raises(season.SeasonError, match="no season called"):
        season.selector("easter")


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("[]", "an object"),
        ("{}", "at least one season"),
        ('{"Yule": {"first": [12, 14], "last": [1, 6]}}', "small letters"),
        ('{"yule": {"first": [12, 14]}}', "exactly first and last"),
        ('{"yule": {"first": [12, 14], "last": [1, 6], "label": "x"}}', "exactly first and last"),
        ('{"yule": {"first": [13, 1], "last": [1, 6]}}', "month and day"),
        ('{"yule": {"first": [12, 32], "last": [1, 6]}}', "month and day"),
        ('{"yule": {"first": [2, 30], "last": [3, 6]}}', "month and day"),
        ('{"yule": {"first": [12, 0], "last": [1, 6]}}', "month and day"),
        ('{"yule": {"first": [12, 14], "last": "1-6"}}', "month and day"),
        ('{"yule": {"first": [12, 14.5], "last": [1, 6]}}', "month and day"),
        ('{"yule": {"first": [true, 14], "last": [1, 6]}}', "month and day"),
        ('{"yule": {"first": [12, 14, 1], "last": [1, 6]}}', "month and day"),
        ('{"yule": {"first": [12, 14], "last": [12, 13]}}', "all year"),
    ],
)
def test_a_definition_that_is_not_in_the_form_is_refused_with_one_line(tmp_path, text, message):
    path = tmp_path / "season.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(season.SeasonError, match=message):
        season.load(path)


def test_the_words_of_the_about_page_are_made_from_the_definition():
    assert season.words("yule") == "14 December to 6 January"
    assert season.words_of(season.Season("x", (2, 28), (9, 30))) == "28 February to 30 September"
