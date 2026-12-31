"""The festive seasons of the site, from the one file that defines them.

``static/season.json`` is the only place that says what a season is: its name and the first and the last day of its window, each as ``[month, day]`` (a window may cross the end of the year, as the winter
festival's does, from December to January). The browser reads that file too: ``static/season.js`` imports it, so esbuild puts the same numbers into the scripts that run before the page paints, and nothing
here or there writes a name or a date again. The browser decides, by the visitor's own date, whether a season is on (``data-season`` on the root element, set before the first paint, unless the visitor
turned the festive art off); Python reads the file for what has to agree with it: the names that an entry of the art manifest may give as its ``season`` (``scripts/art_process.py``), the selector the
seasonal rules are written under (:func:`selector`), the window as words for the About page (:func:`all_words`) and, for the tests, :meth:`Season.contains`.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

__all__ = ["ATTRIBUTE", "DEFINITION_FILE", "SEASONS", "SWITCHES", "WINDOW_ATTRIBUTE", "Season", "SeasonError", "active", "all_words", "load", "names", "selector", "words", "words_of"]

#: the committed definition: the browser's bundles import this very file
DEFINITION_FILE = Path(__file__).with_name("static") / "season.json"
#: the attribute of the root element that says a season is on (its value is the season's name): the festive art is drawn only under it
ATTRIBUTE = "data-season"
#: the attribute that says the visitor's date is inside a season's window, whether the visitor has turned the art off or not: the control that turns it off and on takes its room from it
WINDOW_ATTRIBUTE = "data-season-window"

#: the effects that the visitor may choose besides the festive art itself (one at a time, off until chosen), each drawn only while it is the choice: the name an entry of the art manifest gives as its ``switch``, and the
#: attribute and value that the browser sets on the root element while it is the choice (snow: ``data-effects="snow"``, the motes of light: ``data-effects="motes"``). The rules of such an entry are under the
#: season's attribute and the effect's both, so its file is fetched only while that effect is on.
SWITCHES: Mapping[str, tuple[str, str]] = {"snow": ("data-effects", "snow"), "motes": ("data-effects", "motes")}

_NAME = re.compile(r"[a-z]+(?:-[a-z]+)*(?![\s\S])")
_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


class SeasonError(ValueError):
    """The definition of the seasons is not in the form that both sides read (the message says which part, in one line)."""


@dataclass(frozen=True)
class Season:
    """A season: its ``name`` and the first and last day of its window as ``(month, day)``. A window whose first day is after its last one crosses the end of the year."""

    name: str
    first: tuple[int, int]
    last: tuple[int, int]

    def contains(self, day: date) -> bool:
        """Whether the month and day of ``day`` are in the window, the first and the last day included (the year does not matter, and nor does a leap day)."""
        here = (day.month, day.day)
        if self.first <= self.last:
            return self.first <= here <= self.last
        return here >= self.first or here <= self.last


def _month_day(value: Any, where: str) -> tuple[int, int]:
    if not (isinstance(value, list) and len(value) == 2 and all(isinstance(part, int) and not isinstance(part, bool) for part in value)):
        raise SeasonError(f"{where}: a month and day is [month, day], two whole numbers, not {value!r}")
    month, day = value
    try:
        date(2000, month, day)  # (a leap year, so that 29 February is a day the window may name)
    except ValueError:
        raise SeasonError(f"{where}: {value!r} is not a month and day of the calendar") from None
    return month, day


def load(path: Path = DEFINITION_FILE) -> dict[str, Season]:
    """The seasons of the definition at ``path``, by name, in the order of the file; :class:`SeasonError` for a form that is not the one the browser reads."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise SeasonError(f"the definition of the seasons cannot be read: {error}") from None
    if not isinstance(raw, dict):
        raise SeasonError("the definition of the seasons is an object of season names")
    if not raw:
        raise SeasonError("the definition of the seasons has at least one season")
    found: dict[str, Season] = {}
    for name, window in raw.items():
        if _NAME.match(name) is None:
            raise SeasonError(f"{name!r}: the name of a season is small letters and hyphens")
        if not (isinstance(window, dict) and set(window) == {"first", "last"}):
            raise SeasonError(f"{name}: a season has exactly first and last")
        first, last = _month_day(window["first"], f"{name} first"), _month_day(window["last"], f"{name} last")
        season = Season(name, first, last)
        if all(season.contains(date(2000, 1, 1) + timedelta(days=n)) for n in range(366)):
            raise SeasonError(f"{name}: the window is all year, which is no season")
        found[name] = season
    return found


#: the seasons of the site, by name
SEASONS: Mapping[str, Season] = load()


def names() -> tuple[str, ...]:
    """The names of the seasons, in the order of the definition."""
    return tuple(SEASONS)


def active(day: date) -> str | None:
    """The name of the first season whose window holds ``day``, or None."""
    return next((name for name, season in SEASONS.items() if season.contains(day)), None)


def selector(name: str, switch: str | None = None) -> str:
    """The selector every rule of a season is written under: the root element with the season's attribute (``:root[data-season="<name>"]``), and for a picture that belongs to an effect (:data:`SWITCHES`) that effect's attribute too."""
    if name not in SEASONS:
        raise SeasonError(f"no season called {name!r} (the seasons are {', '.join(SEASONS)})")
    base = f':root[{ATTRIBUTE}="{name}"]'
    if switch is None:
        return base
    if switch not in SWITCHES:
        raise SeasonError(f"no switch called {switch!r} (the switches are {', '.join(SWITCHES)})")
    attribute, value = SWITCHES[switch]
    return f'{base}[{attribute}="{value}"]'


def words_of(season: Season) -> str:
    """The window as a reader says it: ``14 December to 6 January``."""
    return f"{season.first[1]} {_MONTHS[season.first[0] - 1]} to {season.last[1]} {_MONTHS[season.last[0] - 1]}"


def words(name: str) -> str:
    """The window of the season called ``name`` as words (:func:`words_of`)."""
    if name not in SEASONS:
        raise SeasonError(f"no season called {name!r} (the seasons are {', '.join(SEASONS)})")
    return words_of(SEASONS[name])


def all_words() -> str:
    """The windows of every season as words, joined with ``and`` (the About page says them)."""
    return " and ".join(words_of(season) for season in SEASONS.values())
