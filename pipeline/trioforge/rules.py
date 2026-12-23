"""The versioned rules file: every model constant, with a seal, a source and a date.

``rules/rules.json`` holds one entry per rule. Read it with :func:`load`::

    rules = load()
    rules.get("level.current")        # the value at the default level, 50 (a strict document: its own level)
    rules.get("monk.weight_curve", 55)  # the 'levels' override for level 55, else the value (a strict document: the entry, or the value at its own level, else an error)
    rules.seal("mana.base_l50")       # 'client'
    rules.sources("mana.base_l50")    # [{'kind': 'client-file', 'ref': 'Resources/basedata.txt'}]
    rules.strict                      # whether the document is read strictly

Refusing a file that drifts is the point of this module. A rule without a seal,
source or date, an unknown seal, a duplicate id, an open rule without its in-game
test id, a null value on a settled rule or an impossible date all raise
:class:`RulesError`, which lists every problem found, not just the first.

A rule's ``source`` is a list of ``{"kind", "ref"}`` objects, and the file is public:
a source is a URL, a shipped client text file, a public statement, the fixed label
for the maintainer's own observations (which never carry a count, value or date) or the
fixed label of the game client's own calculation (``game-client``), and no ref may carry
an address or an offset inside the client program or a listing of its code. The schema
enforces those forms. The loader adds one
relation between fields: a rule with a ``private-*`` source, its own or an
alternative's, has notes without a single digit.

The shape rules live in ``rules/rules.schema.json`` (JSON Schema 2020-12). This
module adds what a schema cannot say:

* unique ids, and calendar dates (the 'date' format is checked);
* strict JSON: no duplicate keys, no NaN or Infinity, no number that overflows to
  infinity (``1e999``), no integer of more than 15 digits (other JSON readers, such as
  the browser's, round those), only string keys, and no nesting deep enough to raise
  ``RecursionError``. :func:`load` checks while it parses; ``Rules(data)`` checks the data
  itself, so a dict built in memory gets the same checks as a file;
* the shape of a curve: an object with both ``breaks`` and ``slopes``, wherever it sits in
  a value, has one more slope than breaks, strictly increasing breaks and finite slopes;
* the notes rule above;
* how each rule depends on the level: ``rules/levels.json`` holds one row for each id (``free``,
  ``per-level``, ``carried`` or ``display``), read from the code's own checkout the way the schema is,
  and a document with an id that has no row is refused, strict or not.

Two ways of reading a document, chosen by the document itself. One that carries ``"strict_levels": true`` is read
strictly: the ``value`` of a ``per-level`` rule is its value at the document's own ``level.current``, an
entry of its ``levels`` is its value at the level the entry names, a read of such a rule must name a level and
raises :class:`RulesLevelError` when the document holds no value for it (nothing falls back), and a ``free`` or
``carried`` rule answers the same at any level. One without the field is read by the earlier rule (a level without an
entry falls back to ``value``, and a read with no level means level 50); that reading exists for level-50 documents only,
so a document that is not strict and whose ``level.current`` is above 50 is refused.

A strict document holds a rule for every row of ``rules/levels.json`` and the loader refuses one that lacks any (the problem names the missing ids), so that the live file cannot lose a rule unnoticed and no reader has to
answer for one that is not there; a document that is not strict is not held to it (the frozen level-50 file lacks the rules added since). ``weapons.listed_bonus`` is a truth value in a strict document and is never held
by one that is not, which is read as "a listed bonus counts" (:func:`listed_bonus_counts`); ``haste.wear_best`` is a truth value in a strict document, never held by one that is not, which is read as "off"
(:func:`wears_best_haste`); ``level.spell_knowledge`` is the learn limit of a strict document, and a document that is not strict without it knows the spells of
its own level (:func:`learn_limit`); ``level.spell_expansions`` says which expansions' spells a class counts from a level (:func:`spell_expansions`: a strict document holds it, the loader checks its two terms, and a document that is not strict holds none and counts every spell its learn limit allows); ``tier.top`` is the highest tier of an item in the world of the document, held by a strict document, and a document that is not strict without it tops out at 10
(:func:`top_tier`; the loader refuses a value that is not a whole number from 10 to :data:`TOP_TIER_CEILING`); ``tier.amplification`` is the slot that top tier opens, an object of five terms the loader
checks (its tier is the document's top tier) and a sixth, ``plain``, that a document of an earlier release may lack, and a document without the rule has no such slot (:func:`amplification`).

``archery.arrow`` and ``archery.quiver`` are the arrow and the quiver of a bow shot (:mod:`trioforge.model.archery` reads them): the first is an object of the catalog key, the name, the damage (a whole number from 0) and the tier (``bow``: the damage at +0 is counted at the tier of the bow that shoots it; ``untiered``, which the documents of the releases before it say: at +0 at every tier) of the one assumed arrow, the second an object of the key, the name, the weight reduction of the quiver in percent (a whole number from 1 to 100) and the part of a bow's delay that the client cuts for each percent of it (``delay_cut_per_pct``, a fraction ``p/q`` written as a text, whose denominator has no prime factor but 2 and 5, so that the cut a profile carries is the decimal it is written as, and which cuts less than the whole delay). A document that holds neither (the frozen level-50 one) scores a bow with no arrow and no quiver (the stance and the floor of the timer hold it all the same), and the loader refuses a value of another shape and, in a document that is not strict, values by level on either. That the item is in the catalog and is what the rule says is checked against the catalog, which the loader does not read (:func:`trioforge.model.archery.check`).

It also keeps superseded rules out of :meth:`Rules.get`, :meth:`Rules.seal` and
:meth:`Rules.sources`.

The package is run straight from the repository (``PYTHONPATH=pipeline``), so the
schema and the default rules file are found relative to this file.
"""

import copy
import functools
import json
import math
import operator
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

__all__ = [
    "AMPLIFICATION", "AMPLIFICATION_PLAIN_KEYS", "AMPLIFICATION_STAT_KEYS", "ARROW", "ARROW_TIERS", "CLASSES", "DEFAULT_LEVEL", "DEFAULT_TOP_TIER", "LEVELS_PATH", "LEVELS_SCHEMA_PATH", "LISTED_BONUS", "NEGATIVES_GROW", "NEGATIVES_GROW_TEXT", "QUIVER", "REGEN_RESOURCES", "REGEN_VALUE_MINUTES", "REGEN_WINDOW_CEILING", "RULES_PATH", "SCHEMA_PATH", "SPELL_EXPANSIONS", "TOP_TIER", "TOP_TIER_CEILING", "WEAR_BEST_HASTE", "Rules", "RulesError", "RulesLevelError", "SpellExpansions", "amplification", "learn_limit", "listed_bonus_counts", "load", "load_classes", "spell_expansions", "top_tier", "wears_best_haste", "world_difference",
]

REPO_ROOT = Path(__file__).resolve().parents[2]
RULES_PATH = REPO_ROOT / "rules" / "rules.json"
SCHEMA_PATH = REPO_ROOT / "rules" / "rules.schema.json"
#: how each rule depends on the level, one row for each id; read from the code's own checkout, as the schema is
LEVELS_PATH = REPO_ROOT / "rules" / "levels.json"
LEVELS_SCHEMA_PATH = REPO_ROOT / "rules" / "levels.schema.json"

#: the four classes of a rule: ``free`` (read by the engine, true at any level), ``per-level`` (read, and its value changes with the level), ``carried`` (read; fitted or judged at one level and kept at the next on purpose)
#: and ``display`` (the engine never reads its value: it describes a formula that lives in the code, or repeats a constant of the code or a number of the client's tables)
CLASSES = ("free", "per-level", "carried", "display")
PER_LEVEL = "per-level"

#: the rule that says whether a damage bonus an item page lists counts (see :func:`listed_bonus_counts`)
LISTED_BONUS = "weapons.listed_bonus"
#: the rule that says whether a kit for a build that swings a weapon must wear the highest worn haste it can use (see :func:`wears_best_haste`)
WEAR_BEST_HASTE = "haste.wear_best"

#: the rule that says which expansions' spells a class counts from a level (see :func:`spell_expansions`)
SPELL_EXPANSIONS = "level.spell_expansions"
#: the rule that gives the window, in minutes, over which a point of regeneration is valued (see :func:`trioforge.model.roles.regen_windows`): one number for all three resources, or an object of the three, and the longest window it may give
#: (``trioforge.model.roles.REGEN_T_MAX``, which a test ties to this: the window a request may name is held to the same bound)
REGEN_VALUE_MINUTES = "regen.value_minutes"
REGEN_RESOURCES = ("HP", "MANA", "END")
REGEN_WINDOW_CEILING = 60
#: the terms of its value, and the highest an expansion number or a level may be (a level of the rules file is a whole number from 1 to 99)
_SPELL_EXPANSION_TERMS = ("in_game", "from_level")
_SPELL_EXPANSION_CEILING = 99

#: the rule that says the highest tier an item reaches in the world of a document (see :func:`top_tier`), and the rule of the slot that tier opens (see :func:`amplification`)
TOP_TIER = "tier.top"
AMPLIFICATION = "tier.amplification"
#: the rule that says a negative stat of an item that the catalog marks moves away from zero with the tier (see :mod:`trioforge.model.items`), and the one text the loader takes for it: a value the model does not implement is refused
NEGATIVES_GROW = "tier.negatives_grow"
NEGATIVES_GROW_TEXT = "on a marked item: away from zero by max(n, floor(|base|*n/10))"

#: the rules of the arrow and the quiver of a bow shot (see :mod:`trioforge.model.archery`), and the one tier an arrow's damage may be counted at
ARROW = "archery.arrow"
QUIVER = "archery.quiver"
#: the two terms of the ``tier`` of the arrow: ``untiered`` (its damage at +0 is counted at every tier: the documents of the releases before the arrow was read) and ``bow`` (it is counted at the tier of the bow that shoots it)
ARROW_TIERS = ("untiered", "bow")
_ARROW_TERMS = ("item", "name", "dmg", "tier")
_QUIVER_TERMS = ("item", "name", "weight_reduction_pct", "delay_cut_per_pct")
#: the weight reduction of a quiver in percent, from the least to the most there can be
QUIVER_WEIGHT_REDUCTION = (1, 100)
_DELAY_CUT_TEXT = re.compile(r"[1-9][0-9]*/[1-9][0-9]*")
#: the highest tier a document may hold as its top: the game's tier table and its slot test reach 11 (the formats of the browser's side take the same ceiling)
TOP_TIER_CEILING = 11
#: the top tier of a document that is not strict and holds no ``tier.top``: the tier the game had before the rule (the item model's ``MAX_TIER``, which a test ties to this)
DEFAULT_TOP_TIER = 10
#: the stats the amplification may name in its ``stats`` term: the six attributes that have a heroic form in the item model (``trioforge.model.items.HEROIC_KEYS``, which a test ties to this). A rule that named another stat
#: there (armor class, hit points, mana, endurance, attack) would be one the model does not implement: the loader refuses it and no reader has to. The plain values that also gain a fifth are the ``plain`` term's (below)
AMPLIFICATION_STAT_KEYS = ("STR", "STA", "AGI", "DEX", "WIS", "INT")
#: the stats and resists the amplification may name in its ``plain`` term: those that the item model adds a fifth of to the same plain value (``trioforge.model.items.PLAIN_KEYS``, which a test ties to this), armor class,
#: hit points, mana, endurance, charisma and every resist. Attack, the regenerations and the worn haste are not here: nobody has read a fifth of them, so a rule that named one would be one the model does not implement
AMPLIFICATION_PLAIN_KEYS = ("AC", "HP", "MANA", "END", "CHA", "FIRE", "COLD", "MAGIC", "POISON", "DISEASE", "CORRUPTION")
#: the five terms of the value of ``tier.amplification``, in the order the live document writes them, and the sixth that a document may lack (the documents of the releases before it was read hold five)
_AMPLIFICATION_TERMS = ("tier", "divisor", "stats", "haste", "damage")
_AMPLIFICATION_OPTIONAL_TERMS = ("plain",)

#: what the earlier rule of reading takes for a read that names no level, and the highest level a document read by that rule may be for
DEFAULT_LEVEL = 50

# An integer of up to 15 digits is exact as an IEEE double, the only number a browser's
# JSON.parse has; a longer one would be rounded there and read differently.
MAX_INTEGER_DIGITS = 15
_INTEGER_LIMIT = 10**MAX_INTEGER_DIGITS


class RulesError(ValueError):
    """The rules file is invalid. ``problems`` lists every defect found."""

    def __init__(self, problems: list[str], source: str = "<memory>") -> None:
        self.problems = list(problems)
        self.source = source
        count = len(self.problems)
        head = f"invalid rules file {source}: {count} problem{'s' if count != 1 else ''}"
        super().__init__("\n".join([head, *(f"  - {problem}" for problem in self.problems)]))


class RulesLevelError(ValueError):
    """A strict document has no value of a per-level rule for the level a read names, or the read names none: nothing falls back."""


_UNSET: Any = object()  # (a read that names no level: ``None`` is not that, it is a level that is no integer)


class Rules:
    """A validated rules file.

    ``Rules(data)`` validates an in-memory file (the shape of ``rules.json``) and
    raises :class:`RulesError` if it is invalid; :func:`load` reads one from disk. A dict
    gets the checks a file gets, the strict-JSON ones included, as far as they can apply to
    a dict (it cannot hold a duplicate key).

    ``classes`` (None: the table of ``rules/levels.json``) is a table of its own for a test of this
    loader that invents rule ids; nothing of the package gives one.
    """

    def __init__(self, data: Any, *, source: str = "<memory>", classes: Mapping[str, str] | None = None) -> None:
        try:
            table = load_classes() if classes is None else {**load_classes(), **classes}
            problems = _problems(data, table)
            if not problems:
                data = copy.deepcopy(data)  # later changes to the caller's dict must not leak in
        except RecursionError as exc:  # nested too deeply for the checks and the copy, or looping
            raise RulesError([_TOO_DEEP_TO_CHECK], source) from exc
        if problems:
            raise RulesError(problems, source)
        self.version: str = data["version"]
        #: whether the document is read strictly (it carries ``strict_levels``): see the module docstring
        self.strict: bool = data.get("strict_levels") is True
        self._by_id: dict[str, dict[str, Any]] = {rule["id"]: rule for rule in data["rules"]}
        self._classes: dict[str, str] = {rule_id: table[rule_id] for rule_id in self._by_id}
        current = self._by_id.get("level.current")
        self._level: int | None = current["value"] if current is not None and isinstance(current["value"], int) else None

    def __repr__(self) -> str:
        return f"Rules(version={self.version!r}, rules={len(self._by_id)})"

    def has(self, id: str) -> bool:
        """Whether the document holds an active rule of this id (a strict document holds every rule of the class table, though one may be superseded, so a question of whether a rule is there is for a document that is not strict, which may lack the rules added since)."""
        rule = self._by_id.get(id)
        return rule is not None and rule["status"] != "superseded"

    def class_of(self, id: str) -> str:
        """The class of a rule (:data:`CLASSES`), from ``rules/levels.json``. Raises ``KeyError`` like :meth:`get`."""
        self._active(id)
        return self._classes[id]

    def get(self, id: str, level: int = _UNSET) -> Any:
        """Return the rule's value at ``level``.

        A document that is not strict is read by the earlier rule: ``levels[str(level)]`` if the rule has an override for that level, else ``value``, and a read with no
        level means level 50. A strict document (``strict_levels``) is read as the module docstring says: a ``per-level`` rule must be read at a named level and raises
        :class:`RulesLevelError` when the document holds no value for it, and a rule of another class answers the same at any level.
        The result is a copy, so callers may change it freely. Raises
        ``KeyError`` for an unknown or superseded id, ``TypeError`` if ``level`` is
        not an integer (a float would silently miss every override, and a bool would
        pick the level-1 override: ``True`` is the integer 1) and ``ValueError`` if it
        is negative.
        """
        rule = self._active(id)
        if not self.strict:
            key = _level_key(DEFAULT_LEVEL if level is _UNSET else level)
            levels = rule.get("levels")
            value = levels[key] if levels is not None and key in levels else rule["value"]
            return copy.deepcopy(value)
        key = None if level is _UNSET else _level_key(level)
        if self._classes[id] != PER_LEVEL:
            return copy.deepcopy(rule["value"])
        if key is None:
            raise RulesLevelError(f"{id} is a per-level rule: a read must name the level it is for (this document is for level {self._level})")
        levels = rule.get("levels")
        if key == str(self._level):
            return copy.deepcopy(rule["value"])
        if levels is not None and key in levels:
            return copy.deepcopy(levels[key])
        raise RulesLevelError(f"{id} has no value for level {key}: this document is for level {self._level}" + (f" and holds values for {', '.join(sorted(levels))} too" if levels else ""))

    def seal(self, id: str) -> str:
        """Return the rule's confidence seal. Raises ``KeyError`` like :meth:`get`."""
        return self._active(id)["seal"]

    def sources(self, id: str) -> list[dict[str, str]]:
        """Return the rule's sources: a list of ``{"kind", "ref"}`` objects, in file order.

        The result is a copy, so callers may change it freely. Raises ``KeyError`` like
        :meth:`get`.
        """
        return copy.deepcopy(self._active(id)["source"])

    def alternatives(self, id: str) -> list[dict[str, Any]]:
        """Return the rule's alternative readings: a list of ``{"value", "seal", "source"}`` objects, in file order.

        An open rule can list the other values it might take (``tier.weapon_damage_pct`` lists the 5 percent reading); the
        robustness runs try each. The result is a copy, so callers may change it freely, and it is empty for a rule
        with no alternatives. The read names no level, so a strict document holds no alternative of a per-level rule (the loader refuses it: it
        would have to say its level) and the list is empty for such a rule; a document that is not strict, for level 50, may hold one. Raises ``KeyError`` like :meth:`get`.
        """
        return copy.deepcopy(self._active(id).get("alternatives", []))

    def settled_by(self, id: str) -> str | None:
        """Return the id of the in-game test that settles an open rule (``"B4"``), or ``None`` for a rule that has no
        test. Raises ``KeyError`` like :meth:`get`."""
        return self._active(id).get("test")

    def _active(self, id: str) -> dict[str, Any]:
        rule = self._by_id.get(id)
        if rule is None:
            raise KeyError(f"unknown rule id {id!r}")
        if rule["status"] == "superseded":
            raise KeyError(f"rule {id!r} is superseded")
        return rule


def _level_key(level: int) -> str:
    """The text that ``levels`` is keyed by; ``TypeError`` for a non-integer, ``ValueError`` below zero."""
    if isinstance(level, bool):
        raise TypeError(f"level must be an integer, not the bool {level!r} (True is the integer 1)")
    number = int(operator.index(level))  # TypeError for a float, a str, None, ...
    if number < 0:
        raise ValueError("level must not be negative")
    return str(number)


def load(path: str | os.PathLike[str] | None = None) -> Rules:
    """Read and validate a rules file; ``None`` means the repository's ``rules/rules.json``.

    Raises :class:`RulesError` if the file is not valid UTF-8 / strict JSON or does
    not pass validation, and ``FileNotFoundError`` if it does not exist.
    """
    source = RULES_PATH if path is None else Path(path)
    try:
        text = source.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise RulesError([f"not valid UTF-8: {exc}"], str(source)) from exc
    try:
        data = json.loads(
            text,
            object_pairs_hook=_object_without_duplicate_keys,
            parse_float=_parse_float,
            parse_int=_parse_int,
            parse_constant=_reject_constant,
        )
    except json.JSONDecodeError as exc:
        raise RulesError([f"not valid JSON: {exc}"], str(source)) from exc
    except _StrictJsonError as exc:
        raise RulesError([str(exc)], str(source)) from exc
    except RecursionError as exc:  # json.loads gives up on a few thousand brackets
        raise RulesError([_TOO_DEEP_TO_READ], str(source)) from exc
    except ValueError as exc:  # whatever else the reader refuses; a RulesError is never raised in here
        raise RulesError([f"cannot be read as JSON: {exc}"], str(source)) from exc
    return Rules(data, source=str(source))


# ---- strict JSON ---------------------------------------------------------------------


class _StrictJsonError(ValueError):
    """JSON that parses, but that other parsers would read differently."""


def _object_without_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    # json.loads keeps the last of two equal keys without a word; in a hand-edited rules
    # file that is a silently lost seal or value.
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise _StrictJsonError(f"duplicate key {key!r} in one object (parsers keep only the last)")
        result[key] = value
    return result


def _reject_constant(name: str) -> Any:
    # Python reads NaN and Infinity; JSON.parse in the browser rejects them.
    raise _StrictJsonError(f"{name} is not a JSON number (use a finite number)")


def _shorten(text: str, limit: int = 24) -> str:
    """A number's text for a message; the literal may be thousands of characters long."""
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _parse_float(text: str) -> float:
    # float("1e999") is inf, not an error, so the overflow has to be looked for. JSON.parse in
    # the browser also reads it as Infinity, and JSON.stringify then writes null in its place.
    number = float(text)
    if not math.isfinite(number):
        raise _StrictJsonError(f"{_shorten(text)} is not a finite number (it is too large for a double)")
    return number


def _parse_int(text: str) -> int:
    # Judged on the text, before int() sees it: Python refuses to convert thousands of digits.
    if len(text.lstrip("-")) > MAX_INTEGER_DIGITS:
        raise _StrictJsonError(
            f"the integer {_shorten(text)} has more than {MAX_INTEGER_DIGITS} digits "
            "(other JSON readers would round it)"
        )
    return int(text)


_TOO_DEEP_TO_READ = "nested too deeply to read (a rules file is a shallow object)"
_TOO_DEEP_TO_CHECK = "nested too deeply to check (a rules file is a shallow object), or it contains itself"


# ---- validation ----------------------------------------------------------------------


@functools.cache
def _validator() -> Draft202012Validator:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)


# ---- the class of every rule ---------------------------------------------------------------------


def load_classes(path: str | os.PathLike[str] | None = None) -> dict[str, str]:
    """The class of every rule, ``{id: class}``, from ``rules/levels.json`` of the code's own checkout (``None``) or a file of that shape.

    Held to ``rules/levels.schema.json``; a second row for an id is refused. Raises :class:`RulesError` for a file that is not valid, and ``FileNotFoundError`` if it is not there.
    The table of the checkout is read once for the process (a change to the file is a new process).
    """
    if path is None:
        return dict(_checkout_classes())
    return _read_classes(Path(path))


@functools.cache
def _checkout_classes() -> dict[str, str]:
    return _read_classes(LEVELS_PATH)


@functools.cache
def _file_ids() -> frozenset[str]:
    """The ids of the rows of ``rules/levels.json`` itself, the rules a strict document holds. (The table a loader is given for a test that invents rule ids has rows of its own on top of these, which no document is held to.)"""
    return frozenset(_read_classes(LEVELS_PATH))


def _read_classes(source: Path) -> dict[str, str]:
    try:
        document = json.loads(source.read_text(encoding="utf-8"), object_pairs_hook=_object_without_duplicate_keys)
    except (json.JSONDecodeError, _StrictJsonError, UnicodeDecodeError) as exc:
        raise RulesError([f"not valid JSON: {exc}"], str(source)) from exc
    schema = json.loads(LEVELS_SCHEMA_PATH.read_text(encoding="utf-8"))
    problems = [f"{'.'.join(str(part) for part in error.absolute_path) or 'file'}: {error.message}" for error in Draft202012Validator(schema).iter_errors(document)]
    if problems:
        raise RulesError(problems, str(source))
    table: dict[str, str] = {}
    for row in document["classes"]:
        if row["id"] in table:
            problems.append(f"{row['id']!r} has a row twice (one row for each id)")
        table[row["id"]] = row["class"]
    if problems:
        raise RulesError(problems, str(source))
    return table


def learn_limit(rules: "Rules", level: int | None = None) -> int:
    """The highest level a spell may be learned at for a character of ``level`` (None: the level of the document) under ``rules``: the lesser of ``level.spell_knowledge`` and the level. A strict document holds the rule
    (the loader refuses one that does not), and a read of it that finds none, or finds it superseded, raises; the level alone is the reading of a document that is not strict and does not say (it knows the spells of its own level, which is what
    the code did before the rule). The level a character casts at is the level itself and is another thing."""
    level = rules.get("level.current") if level is None else level
    if not rules.strict and not rules.has("level.spell_knowledge"):
        return level
    return min(rules.get("level.spell_knowledge"), level)


@dataclass(frozen=True)
class SpellExpansions:
    """The rule ``level.spell_expansions`` as the readers of the spell text ask it: the expansions the game has (``in_game``: the numbers the client's text gives, 1 for the original game, 2 for Rulers of Kunark) and the level
    from which a spell is asked for one of them (``from_level``; a class that learns a spell below it counts it whatever its expansion)."""

    in_game: frozenset[int]
    from_level: int

    def counts(self, expansion: int, level: int) -> bool:
        """Whether a spell of ``expansion`` that a class learns at ``level`` counts: any spell learned below ``from_level``, and from it only a spell of an expansion in the game (0, which the text gives a spell it names no expansion for, and -1 are none)."""
        return level < self.from_level or expansion in self.in_game

    def value(self) -> dict[str, Any]:
        """The rule's own value (sorted lists, so that a file records it as the rules write it)."""
        return {"in_game": sorted(self.in_game), "from_level": self.from_level}


def spell_expansions(rules: "Rules") -> SpellExpansions | None:
    """The expansions whose spells a class counts from a level under ``rules``: the rule ``level.spell_expansions`` of a strict document (the loader refuses one that does not hold it, and a read of it that finds it superseded
    raises), and None for a document that is not strict and holds none (the frozen level-50 world, which counts every spell its learn limit allows). This is the one question; :func:`trioforge.sources.client_spells.known_spells`
    and the derivation of the effects layer's spell file ask it."""
    if not rules.strict and not rules.has("level.spell_expansions"):
        return None
    value = rules.get("level.spell_expansions")
    return SpellExpansions(frozenset(value["in_game"]), value["from_level"])


def top_tier(rules: "Rules") -> int:
    """The highest tier an item reaches in the world of ``rules``: the rule ``tier.top`` of a strict document (the loader refuses one that does not hold it, and one whose value is not a whole number from 10 to
    :data:`TOP_TIER_CEILING`), and 10 for a document that is not strict and holds none (the tier the game had before the rule, which the frozen level-50 world keeps). A strict document never falls back: a read of the
    rule that finds none, or finds it superseded, raises. The item model's own ``MAX_TIER`` stays 10, as the top of a document that does not say."""
    if not rules.strict and not rules.has("tier.top"):
        return DEFAULT_TOP_TIER
    return rules.get("tier.top")


def amplification(rules: "Rules") -> dict[str, Any] | None:
    """The slot that the top tier of ``rules`` opens, or None when the document has no such rule (the frozen level-50 world has none, and a retired rule is no slot). A dict of five terms and, where the document holds it, a sixth, a copy the caller may change:
    ``tier`` (the tier that opens the slot: the document's top tier), ``divisor`` (the item's own exaltation adds the untiered value of each of its ``stats`` divided by this, as heroic stats), ``stats`` (a list of the six
    attributes that have a heroic form in the model: it has none for charisma, whose fifth is the ``plain`` term's), ``haste`` (an **amount** of worn haste the slot adds to an item with haste) and ``damage`` (a **divisor**, not an amount: the untiered damage of a weapon over it, rounded half up,
    is added to the weapon's damage: 5 in the live rules, the client's term for an item that is its own donor, which players have read; ``haste`` is 5 in the live rules, which players have read as well, and 0 adds none); the sixth term, ``plain``
    (a list of the stats and resists of :data:`AMPLIFICATION_PLAIN_KEYS`, in any order), says which plain values of the item also gain the untiered value over ``divisor``; a document without it adds none. The loader refuses a value of another shape."""
    if not rules.has("tier.amplification"):
        return None
    return rules.get("tier.amplification")


def world_difference(mine: "Rules", theirs: "Rules") -> tuple[str, Any, Any] | None:
    """What makes two rules documents two worlds, or None when they are one: ``(what, mine, theirs)`` for the first of the level (``level.current``) and the reading (``"strict"`` or ``"not strict"``) that differ.
    The loader of a document that is not strict answers any level, because the fixture generators of the frozen level-50 world need that; a production command that pairs two documents (a rules file with the rules of
    the tables root it is built with, the item table of a results folder with the tables its kits are valued by) must not pair two of them. Every such check asks this."""
    for what, a, b in (
        ("level.current", mine.get("level.current"), theirs.get("level.current")),
        ("reading", "strict" if mine.strict else "not strict", "strict" if theirs.strict else "not strict"),
    ):
        if a != b:
            return what, a, b
    return None


def listed_bonus_counts(rules: "Rules") -> bool:
    """Whether a damage bonus that an item page lists counts under ``rules``: the rule ``weapons.listed_bonus`` of a strict document, and True for a document that is not strict (the level-50 reading, which takes the
    listed number as it is). The game client works the bonus out from the level of the character who looks at the item, so a listed number is one character's reading at its own level with the item at tier 0, and the live
    document says false: the bonus of a main hand is then always the formula of the level, the weapon's damage at its tier and its delay. This is the one question; :func:`trioforge.model.items.counted_bonus` asks it."""
    return bool(rules.get("weapons.listed_bonus")) if rules.strict else True


def wears_best_haste(rules: "Rules") -> bool:
    """Whether the kit of a build that swings a weapon must wear the highest worn haste it can use under ``rules``: the rule ``haste.wear_best`` of a strict document, and False for a document that is not strict (the
    level-50 reading, which has no such rule and chooses a kit by value alone). Which builds swing a weapon is another question, and the rules answer it too (``roles.weapon_factor``, :func:`trioforge.model.roles.weapon_factor`);
    :func:`trioforge.precompute.grid.build_options` asks both."""
    return bool(rules.get("haste.wear_best")) if rules.strict else False


def _problems(data: Any, table: Mapping[str, str] | None = None) -> list[str]:
    """Every defect of ``data``, phrased for a human; an empty list means valid.

    Raises ``RecursionError`` for data nested (or looping) past the interpreter's limit;
    :class:`Rules` turns that into a :class:`RulesError`.
    """
    problems = _schema_problems(data)
    problems.extend(_duplicate_ids(data))
    problems.extend(_private_notes_problems(data))
    problems.extend(_strict_problems(data))
    problems.extend(_curve_problems(data))
    problems.extend(_level_problems(data, load_classes() if table is None else table))
    problems.extend(_tier_problems(data))
    problems.extend(_spell_expansion_problems(data))
    problems.extend(_regen_window_problems(data))
    problems.extend(_archery_problems(data))
    # A malformed date breaks both the 'pattern' and the 'format' keyword of the schema.
    return list(dict.fromkeys(problems))


def _schema_problems(data: Any) -> list[str]:
    problems = []
    try:
        for error in _validator().iter_errors(data):
            problems.append(f"{_label(data, error.absolute_path)}: {_describe(error)}")
    except ValueError as exc:
        # jsonschema quotes the offending value in its message, and Python will not print an
        # integer of thousands of digits. The strict check says where that integer is.
        problems.append(f"the schema check stopped early, as a value could not be quoted: {exc}")
    return problems


def _level_problems(data: Any, table: Mapping[str, str]) -> list[str]:
    """What the classes of the rules ask of a document: every id has a row of ``rules/levels.json``; a document that is not strict is for level 50 (the earlier rule of reading exists for those alone); a strict document holds a
    rule for every row of the file (the problem names the ids it lacks; a document that is not strict is not held to it); in
    a strict document a rule that is not per-level has no ``levels``, a per-level rule has no entry for the document's own level (``value`` is that) and no alternative reading (:meth:`Rules.alternatives` takes no
    level, so an alternative of such a rule would be a reading made at some other level laid over the value of this one), and ``level.current`` is there to say the level; the learn limit (``level.spell_knowledge``)
    is not above the level; ``level.current``, where a document has it, is a whole number (a float, a text and a truth value are refused in any document). Malformed shapes are skipped here; the schema reports them."""
    rules = data.get("rules") if isinstance(data, dict) else None
    if not isinstance(rules, list):
        return []
    problems: list[str] = []
    by_id = {rule["id"]: rule for rule in rules if isinstance(rule, dict) and isinstance(rule.get("id"), str)}
    for index, rule in enumerate(rules):
        rule_id = rule.get("id") if isinstance(rule, dict) else None
        if isinstance(rule_id, str) and rule_id not in table:
            problems.append(f"rules[{index}] {rule_id!r}: has no row in rules/levels.json (every rule says how it depends on the level)")
    current = by_id.get("level.current")
    level = current.get("value") if current is not None else None
    strict = data.get("strict_levels") is True
    if current is not None and (not isinstance(level, int) or isinstance(level, bool)):
        problems.append(f"level.current is {level!r}: the level a document is for is a whole number (55, not 55.0, '55' or true), in a document that is not strict as in one that is")
    if not strict and isinstance(level, int) and not isinstance(level, bool) and level > DEFAULT_LEVEL:
        problems.append(
            f"level.current is {level}, but the document is not read strictly: the earlier reading, which takes a level with no entry for the value (and a read with no level for level {DEFAULT_LEVEL}), exists for documents of level {DEFAULT_LEVEL} only "
            '(add "strict_levels": true and give each per-level rule its value for the level)'
        )
    knowledge = by_id.get("level.spell_knowledge")
    if knowledge is not None and isinstance(knowledge.get("value"), int) and isinstance(level, int) and knowledge["value"] > level:
        problems.append(f"level.spell_knowledge is {knowledge['value']}, above the level {level}: a character cannot know the spells of a level it has not reached")
    listed = by_id.get(LISTED_BONUS)
    if strict:
        missing = sorted(_file_ids() - by_id.keys())
        if missing:
            problems.append(f"a strict document holds a rule for every row of rules/levels.json, and this one lacks {_count(len(missing), 'rule')}: {', '.join(missing)}")
    if strict and listed is not None and not isinstance(listed.get("value"), bool):
        problems.append(f"{LISTED_BONUS} is true or false, not {listed.get('value')!r}")
    if not strict and listed is not None:
        problems.append(f"{LISTED_BONUS} is a rule of a strict document: a document that is not strict reads a listed damage bonus as counting, and holds no rule that says otherwise")
    wear = by_id.get(WEAR_BEST_HASTE)
    if strict and wear is not None and not isinstance(wear.get("value"), bool):
        problems.append(f"{WEAR_BEST_HASTE} is true or false, not {wear.get('value')!r}")
    if not strict and wear is not None:
        problems.append(f"{WEAR_BEST_HASTE} is a rule of a strict document: a document that is not strict chooses a kit by value alone and holds no rule that says otherwise")
    if strict:
        if current is None or not isinstance(level, int) or isinstance(level, bool):
            problems.append("a strict document is for a level, and says which in level.current (a whole number)")
        for index, rule in enumerate(rules):
            if not isinstance(rule, dict) or not isinstance(rule.get("id"), str) or "levels" not in rule or not isinstance(rule["levels"], dict):
                continue
            kind = table.get(rule["id"])
            if kind is None:
                continue
            if kind != PER_LEVEL:
                problems.append(f"rules[{index}] {rule['id']!r}: has levels, but is a {kind} rule (only a per-level rule has values for other levels)")
            elif isinstance(level, int) and str(level) in rule["levels"]:
                problems.append(f"rules[{index}] {rule['id']!r}: has an entry for level {level}, the level of the document, whose value is its value (two values for one level)")
        for index, rule in enumerate(rules):
            if isinstance(rule, dict) and isinstance(rule.get("id"), str) and table.get(rule["id"]) == PER_LEVEL and rule.get("alternatives"):
                problems.append(
                    f"rules[{index}] {rule['id']!r}: has alternatives, but is a per-level rule: an alternative of such a rule would have to say its level, and none is supported "
                    "(the alternatives of a rule are read with no level)"
                )
    return problems


def _is_whole(value: Any) -> bool:
    """A whole number as JSON writes one: an integer that is no truth value (5.0, '5' and true are not)."""
    return isinstance(value, int) and not isinstance(value, bool)


def _tier_problems(data: Any) -> list[str]:
    """What the two rules of the top tier ask of a document, strict or not: ``tier.top`` is a whole number from :data:`DEFAULT_TOP_TIER` to :data:`TOP_TIER_CEILING`; ``tier.amplification`` is an object of exactly the five
    terms of :data:`_AMPLIFICATION_TERMS` (and the optional ``plain``), its ``tier`` equal to the top tier of the document (the value of ``tier.top``, or 10 in a document that is not strict and holds none), its ``divisor`` a positive whole number, its
    ``stats`` a list of distinct stats of :data:`AMPLIFICATION_STAT_KEYS` (the six heroic attributes: charisma is a plain stat here), its ``haste`` (an amount) and ``damage`` (a divisor) whole numbers from 0, its ``plain``, where it is there, a list of distinct stats and resists of :data:`AMPLIFICATION_PLAIN_KEYS`; and neither rule has ``levels`` in a document that is not strict (a read with no level takes the entry for
    level 50, which none of these checks would have seen; a strict document refuses ``levels`` on a rule that is not per-level already). A rule that is superseded is history and is not held to any of it. Malformed shapes are skipped here; the schema reports them."""
    rules = data.get("rules") if isinstance(data, dict) else None
    if not isinstance(rules, list):
        return []
    strict = data.get("strict_levels") is True
    problems: list[str] = []
    live: dict[str, Any] = {}  # the rules of these two ids that are not superseded
    for index, rule in enumerate(rules):
        if not isinstance(rule, dict) or rule.get("id") not in (TOP_TIER, AMPLIFICATION):
            continue
        if not strict and "levels" in rule:
            problems.append(f"{_label(data, ('rules', index))}: has levels, but the top tier and the slot it opens are the same at any level (a read with no level takes the entry for level {DEFAULT_LEVEL}, which no check of the value sees)")
        if rule.get("status") != "superseded":
            live[rule["id"]] = rule
    top: int | None = None if strict else DEFAULT_TOP_TIER  # what top_tier answers for this document; None where it cannot be told
    if TOP_TIER in live:
        value = live[TOP_TIER].get("value")
        if _is_whole(value) and DEFAULT_TOP_TIER <= value <= TOP_TIER_CEILING:
            top = value
        else:
            top = None
            problems.append(f"{TOP_TIER} is {value!r}: the highest tier of an item is a whole number from {DEFAULT_TOP_TIER} to {TOP_TIER_CEILING}")
    if AMPLIFICATION in live:
        problems.extend(_amplification_problems(live[AMPLIFICATION].get("value"), top))
    for index, rule in enumerate(rules):
        if isinstance(rule, dict) and rule.get("id") == NEGATIVES_GROW and rule.get("status") != "superseded" and rule.get("value") != NEGATIVES_GROW_TEXT:
            problems.append(f"{_label(data, ('rules', index))}: {NEGATIVES_GROW} is {rule.get('value')!r}, but the model implements exactly {NEGATIVES_GROW_TEXT!r}")
    return problems


def _archery_problems(data: Any) -> list[str]:
    """What the two rules of a bow shot ask of a document, strict or not: ``archery.arrow`` is an object of exactly an ``item`` (the catalog key, text), a ``name`` (text), a ``dmg`` (a whole number from 0, the damage at +0) and a ``tier`` that says ``untiered`` or ``bow``;
    ``archery.quiver`` an object of exactly an ``item`` and a ``name`` (text), a ``weight_reduction_pct`` (a whole number from 1 to 100) and a ``delay_cut_per_pct`` (a text ``p/q``, positive, whose denominator has no prime factor but 2 and 5, and whose product with the weight reduction is under 1: a quiver never cuts the whole delay); and neither has ``levels`` in a document that is not strict (a read with no level takes the entry for level
    50, which no check of the value would see). A rule that is superseded is history and is not held to it. Malformed shapes are skipped here; the schema reports them."""
    rules = data.get("rules") if isinstance(data, dict) else None
    if not isinstance(rules, list):
        return []
    strict = data.get("strict_levels") is True
    problems: list[str] = []
    for index, rule in enumerate(rules):
        if not isinstance(rule, dict) or rule.get("id") not in (ARROW, QUIVER) or rule.get("status") == "superseded":
            continue
        head = f"{_label(data, ('rules', index))}"
        if not strict and "levels" in rule:
            problems.append(f"{head}: has levels, but an arrow and a quiver are the same at any level (a read with no level takes the entry for level {DEFAULT_LEVEL}, which no check of the value sees)")
        value = rule.get("value")
        terms = _ARROW_TERMS if rule["id"] == ARROW else _QUIVER_TERMS
        if not isinstance(value, dict):
            problems.append(f"{head}: the value is {value!r}, an object of the terms {', '.join(terms)}")
            continue
        problems.extend(f"{head}: lacks the term {term!r}" for term in terms if term not in value)
        problems.extend(f"{head}: has the term {str(term)!r}, which is not one of {', '.join(terms)}" for term in value if term not in terms)
        for term in ("item", "name"):
            if term in value and (not isinstance(value[term], str) or not value[term].strip()):
                problems.append(f"{head}: {term} is {value[term]!r}, a text that names the item of the catalog (not blank)")
        if rule["id"] == ARROW:
            if "dmg" in value and not (_is_whole(value["dmg"]) and value["dmg"] >= 0):
                problems.append(f"{head}: dmg is {value['dmg']!r}, a whole number from 0 (the damage of the arrow at +0)")
            if "tier" in value and value["tier"] not in ARROW_TIERS:
                problems.append(f"{head}: tier is {value['tier']!r}, but the model counts the arrow's damage either at +0 at every tier ('untiered') or at the tier of the bow that shoots it ('bow')")
        else:
            low, high = QUIVER_WEIGHT_REDUCTION
            reduction, cut = value.get("weight_reduction_pct"), value.get("delay_cut_per_pct")
            whole = _is_whole(reduction) and low <= reduction <= high
            if "weight_reduction_pct" in value and not whole:
                problems.append(f"{head}: weight_reduction_pct is {reduction!r}, a whole number from {low} to {high} (the weight reduction of the quiver in percent)")
            if "delay_cut_per_pct" in value:
                fraction = _fraction_of(cut)
                if fraction is None or fraction <= 0 or any(prime not in (2, 5) for prime in _prime_factors(fraction.denominator)):
                    problems.append(f"{head}: delay_cut_per_pct is {cut!r}, a fraction p/q written as a text (such as '1/400') whose denominator has no prime factor but 2 and 5: the part of the delay that the client cuts for each percent of weight reduction")
                elif f"{fraction.numerator}/{fraction.denominator}" != cut:
                    problems.append(f"{head}: delay_cut_per_pct is {cut!r}, which is not in lowest terms (write {fraction.numerator}/{fraction.denominator}): the bundle carries the text as it is, and the browser reads a reduced fraction only")
                elif whole and reduction * fraction >= 1:
                    problems.append(f"{head}: a weight reduction of {reduction} percent at {cut} of the delay for each percent cuts the whole delay or more (it must cut less)")
                elif whole and Fraction(str(float(reduction * fraction))) != reduction * fraction:
                    problems.append(f"{head}: a weight reduction of {reduction} percent at {cut} of the delay for each percent cuts {reduction * fraction} of it, which is not a decimal number that a profile can carry exactly")
    return problems


def _fraction_of(text: Any) -> Fraction | None:
    """The fraction of a text ``p/q`` of the rules (no sign, no point), or None for anything else."""
    return Fraction(text) if isinstance(text, str) and _DELAY_CUT_TEXT.fullmatch(text) else None


def _prime_factors(number: int) -> set[int]:
    factors, divisor = set(), 2
    while number > 1:
        while number % divisor == 0:
            factors.add(divisor)
            number //= divisor
        divisor += 1
    return factors


def _amplification_problems(value: Any, top: int | None) -> list[str]:
    """What is wrong with the value of ``tier.amplification``; ``top`` is the top tier of the document, or None where it cannot be told (then the tier is held to be a whole number and no more)."""
    head = AMPLIFICATION
    if not isinstance(value, dict):
        return [f"{head} is {value!r}: it is an object of the terms {', '.join(_AMPLIFICATION_TERMS)}"]
    problems = [f"{head} lacks the term {term!r}" for term in _AMPLIFICATION_TERMS if term not in value]
    problems.extend(
        f"{head} has the term {str(term)!r}, which is not one of {', '.join((*_AMPLIFICATION_TERMS, *_AMPLIFICATION_OPTIONAL_TERMS))}" for term in value if term not in _AMPLIFICATION_TERMS and term not in _AMPLIFICATION_OPTIONAL_TERMS
    )
    tier = value.get("tier")
    if "tier" in value:
        if not _is_whole(tier):
            problems.append(f"{head}: tier is {tier!r}, a whole number (the tier that opens the slot)")
        elif top is not None and tier != top:
            problems.append(f"{head}: tier is {tier}, not the top tier of the document, {top} (the slot is the one the top tier opens)")
    divisor = value.get("divisor")
    if "divisor" in value and not (_is_whole(divisor) and divisor > 0):
        problems.append(f"{head}: divisor is {divisor!r}, a positive whole number (the item's own stats are divided by it)")
    stats = value.get("stats")
    if "stats" in value:
        if not isinstance(stats, list):
            problems.append(f"{head}: stats is {stats!r}, a list of item stats")
        else:
            for key in stats:
                if not isinstance(key, str) or key not in AMPLIFICATION_STAT_KEYS:
                    note = "the model has no heroic form for charisma: name it in plain" if key == "CHA" else f"a stat with a heroic form: {', '.join(AMPLIFICATION_STAT_KEYS)}"
                    problems.append(f"{head}: stats names {key!r}, which is not allowed ({note})")
            repeated = sorted({key for key in stats if isinstance(key, str) and stats.count(key) > 1})
            if repeated:
                problems.append(f"{head}: stats names {', '.join(repeated)} more than once")
    if "plain" in value:
        plain = value["plain"]
        if not isinstance(plain, list):
            problems.append(f"{head}: plain is {plain!r}, a list of the stats and resists that gain a fifth as plain values")
        else:
            for key in plain:
                if not isinstance(key, str) or key not in AMPLIFICATION_PLAIN_KEYS:
                    problems.append(f"{head}: plain names {key!r}, which is not allowed (a stat or resist that gains a fifth as a plain value: {', '.join(AMPLIFICATION_PLAIN_KEYS)})")
            repeated = sorted({key for key in plain if isinstance(key, str) and plain.count(key) > 1})
            if repeated:
                problems.append(f"{head}: plain names {', '.join(repeated)} more than once")
    for term, meaning in (("haste", "the amount of worn haste the slot adds"), ("damage", "the divisor of the weapon damage term: the untiered damage over it is added")):
        number = value.get(term)
        if term in value and not (_is_whole(number) and number >= 0):
            problems.append(f"{head}: {term} is {number!r}, a whole number from 0 ({meaning}; 0 adds none)")
    return problems


def _spell_expansion_problems(data: Any) -> list[str]:
    """What ``level.spell_expansions`` asks of a document: its value is an object of exactly the terms ``in_game`` (a list, not empty, of distinct whole numbers from 1 to 99: the expansions of the client's text that the game has) and
    ``from_level`` (a whole number from 1 to 99), and a document that is not strict does not hold it (the frozen world counts every spell its learn limit allows, and a rule that would drop some is a rule of a strict document).
    A rule that is superseded is history and is not held to the shape. Malformed shapes of the rule's other fields are skipped here; the schema reports them."""
    rules = data.get("rules") if isinstance(data, dict) else None
    if not isinstance(rules, list):
        return []
    strict = data.get("strict_levels") is True
    problems: list[str] = []
    for rule in rules:
        if not isinstance(rule, dict) or rule.get("id") != SPELL_EXPANSIONS or rule.get("status") == "superseded":
            continue
        if not strict:
            problems.append(f"{SPELL_EXPANSIONS} is a rule of a strict document: a document that is not strict counts every spell its learn limit allows and holds no rule that says otherwise")
        value = rule.get("value")
        head = f"{SPELL_EXPANSIONS} is {value!r}"
        if not isinstance(value, dict):
            problems.append(f"{head}: it is an object of the terms {', '.join(_SPELL_EXPANSION_TERMS)}")
            continue
        problems.extend(f"{SPELL_EXPANSIONS} lacks the term {term!r}" for term in _SPELL_EXPANSION_TERMS if term not in value)
        problems.extend(f"{SPELL_EXPANSIONS} has the term {str(term)!r}, which is not one of {', '.join(_SPELL_EXPANSION_TERMS)}" for term in value if term not in _SPELL_EXPANSION_TERMS)
        if "in_game" in value:
            listed = value["in_game"]
            if not isinstance(listed, list) or not listed:
                problems.append(f"{SPELL_EXPANSIONS}: in_game is {listed!r}, a list of the expansion numbers the game has (not empty)")
            else:
                bad = [number for number in listed if not (_is_whole(number) and 1 <= number <= _SPELL_EXPANSION_CEILING)]
                problems.extend(f"{SPELL_EXPANSIONS}: in_game names {number!r}, which is not a whole number from 1 to {_SPELL_EXPANSION_CEILING}" for number in bad)
                if not bad and len(set(listed)) != len(listed):
                    problems.append(f"{SPELL_EXPANSIONS}: in_game names an expansion more than once")
        if "from_level" in value:
            level = value["from_level"]
            if not (_is_whole(level) and 1 <= level <= _SPELL_EXPANSION_CEILING):
                problems.append(f"{SPELL_EXPANSIONS}: from_level is {level!r}, a whole number from 1 to {_SPELL_EXPANSION_CEILING} (the level from which a spell is asked for its expansion)")
    return problems


def _regen_window_problems(data: Any) -> list[str]:
    """What ``regen.value_minutes`` asks of a document: its value is one number of minutes from 0 to :data:`REGEN_WINDOW_CEILING` (the window of all three resources, which the frozen level-50 world holds) or an object of exactly the
    three resources of :data:`REGEN_RESOURCES`, each a number of minutes in the same range (a truth value is no number, and nor is a number that is not finite). A rule that is superseded is history and is not held to it.
    Malformed shapes of the rule's other fields are skipped here; the schema reports them."""
    rules = data.get("rules") if isinstance(data, dict) else None
    if not isinstance(rules, list):
        return []
    problems: list[str] = []

    def window(number: Any) -> bool:
        if isinstance(number, bool) or not isinstance(number, (int, float)):
            return False
        return (isinstance(number, int) or math.isfinite(number)) and 0 <= number <= REGEN_WINDOW_CEILING  # (a whole number too large for a float is out of range, and is no error of arithmetic)

    strict = isinstance(data, dict) and data.get("strict_levels") is True
    for index, rule in enumerate(rules):
        if not isinstance(rule, dict) or rule.get("id") != REGEN_VALUE_MINUTES or rule.get("status") == "superseded":
            continue
        if not strict and "levels" in rule:
            problems.append(f"{_label(data, ('rules', index))}: has levels, but the window of the regeneration is the same at any level (a read with no level takes the entry for level {DEFAULT_LEVEL}, which no check of the value sees)")
        value = rule.get("value")
        head = f"{REGEN_VALUE_MINUTES} is {value!r}"
        if not isinstance(value, dict):
            if not window(value):
                problems.append(f"{head}: the window is a number of minutes from 0 to {REGEN_WINDOW_CEILING}, or an object that gives one for each of {', '.join(REGEN_RESOURCES)}")
            continue
        problems.extend(f"{REGEN_VALUE_MINUTES} lacks the window of {resource}" for resource in REGEN_RESOURCES if resource not in value)
        problems.extend(f"{REGEN_VALUE_MINUTES} has a window for {str(key)!r}, which is none of {', '.join(REGEN_RESOURCES)}" for key in value if key not in REGEN_RESOURCES)
        problems.extend(
            f"{REGEN_VALUE_MINUTES}: the window of {resource} is {value[resource]!r}, a number of minutes from 0 to {REGEN_WINDOW_CEILING}" for resource in REGEN_RESOURCES if resource in value and not window(value[resource])
        )
    return problems


def _duplicate_ids(data: Any) -> list[str]:
    # JSON Schema's uniqueItems compares whole objects, not one field of them.
    rules = data.get("rules") if isinstance(data, dict) else None
    if not isinstance(rules, list):
        return []
    first_seen: dict[str, int] = {}
    problems = []
    for index, rule in enumerate(rules):
        rule_id = rule.get("id") if isinstance(rule, dict) else None
        if not isinstance(rule_id, str):
            continue
        if rule_id in first_seen:
            problems.append(
                f"rules[{index}] {rule_id!r}: duplicate rule id (first used at rules[{first_seen[rule_id]}])"
            )
        else:
            first_seen[rule_id] = index
    return problems


PRIVATE_KIND_PREFIX = "private-"


def _private_notes_problems(data: Any) -> list[str]:
    """A rule that rests on a private observation must not give numbers in its notes.

    The sources hide the maintainer's counts, values and dates behind one fixed label, but
    ``notes`` is free text, so it gets a plain rule: no digit at all. ``str.isnumeric`` is
    used rather than ``[0-9]`` so that full-width, Arabic-Indic, superscript and Roman digits
    do not slip through. A private source counts whether it is the rule's own or an
    alternative's. Malformed shapes are skipped here; the schema reports them.
    """
    rules = data.get("rules") if isinstance(data, dict) else None
    if not isinstance(rules, list):
        return []
    problems = []
    for index, rule in enumerate(rules):
        notes = rule.get("notes") if isinstance(rule, dict) else None
        if not isinstance(notes, str) or not any(character.isnumeric() for character in notes):
            continue
        kinds = sorted(_private_kinds(rule))
        if kinds:
            where = _label(data, ["rules", index, "notes"])
            problems.append(
                f"{where}: notes contain a digit, but the rule rests on a private observation "
                f"({', '.join(kinds)}); counts, values and dates must stay out of the public file"
            )
    return problems


def _private_kinds(rule: dict[str, Any]) -> set[str]:
    """The ``private-*`` source kinds of a rule, its own and its alternatives'."""
    source_lists = [rule.get("source")]
    alternatives = rule.get("alternatives")
    if isinstance(alternatives, list):
        source_lists.extend(item.get("source") for item in alternatives if isinstance(item, dict))
    return {
        entry["kind"]
        for sources in source_lists
        if isinstance(sources, list)
        for entry in sources
        if isinstance(entry, dict)
        and isinstance(entry.get("kind"), str)
        and entry["kind"].startswith(PRIVATE_KIND_PREFIX)
    }


def _strict_problems(data: Any) -> list[str]:
    """What a JSON file could not hold, or that other JSON readers would read differently.

    :func:`load` refuses these while it parses; a ``Rules`` built from a Python dict never
    went through the parser, so this walk makes the same checks on the data itself: a float
    that is not finite, an integer of more than 15 digits, and an object key that is not a
    string (the key pattern of ``levels`` only judges strings, and ``get`` looks a level up
    by its text). The walk recurses on purpose: data nested or looping past the interpreter's
    limit raises ``RecursionError``, which :class:`Rules` turns into a :class:`RulesError`.
    """
    problems: list[str] = []
    _check_strict(data, (), data, problems)
    return problems


def _check_strict(node: Any, path: tuple[Any, ...], root: Any, problems: list[str]) -> None:
    if isinstance(node, float):
        if not math.isfinite(node):
            problems.append(
                f"{_label(root, path)}: {node!r} is not a finite number (JSON has no NaN or Infinity)"
            )
    elif isinstance(node, int):  # a bool is an int too, and never too long
        if abs(node) >= _INTEGER_LIMIT:
            problems.append(
                f"{_label(root, path)}: an integer of more than {MAX_INTEGER_DIGITS} digits "
                "(other JSON readers would round it)"
            )
    elif isinstance(node, dict):
        for key, child in node.items():
            if not isinstance(key, str):
                problems.append(
                    f"{_label(root, path)}: the object key {key!r} is not a string (JSON keys always are)"
                )
            _check_strict(child, (*path, key), root, problems)
    elif isinstance(node, list):
        for index, child in enumerate(node):
            _check_strict(child, (*path, index), root, problems)


def _curve_problems(data: Any) -> list[str]:
    """Check every curve in the places where a rule holds a value.

    A curve is any object with both ``breaks`` and ``slopes``, however deep inside the
    rule's ``value``, a ``levels`` value or an alternative's ``value``. Malformed shapes
    are skipped here; the schema reports them.
    """
    rules = data.get("rules") if isinstance(data, dict) else None
    if not isinstance(rules, list):
        return []
    problems: list[str] = []
    for index, rule in enumerate(rules):
        if not isinstance(rule, dict):
            continue
        here = ("rules", index)
        _check_curves(rule.get("value"), (*here, "value"), data, problems)
        levels = rule.get("levels")
        if isinstance(levels, dict):
            for level, level_value in levels.items():
                _check_curves(level_value, (*here, "levels", level), data, problems)
        alternatives = rule.get("alternatives")
        if isinstance(alternatives, list):
            for number, alternative in enumerate(alternatives):
                if isinstance(alternative, dict):
                    where = (*here, "alternatives", number, "value")
                    _check_curves(alternative.get("value"), where, data, problems)
    return problems


def _check_curves(node: Any, path: tuple[Any, ...], root: Any, problems: list[str]) -> None:
    if isinstance(node, dict):
        if "breaks" in node and "slopes" in node:
            problems.extend(_curve_defects(node, path, root))
        for key, child in node.items():
            _check_curves(child, (*path, key), root, problems)
    elif isinstance(node, list):
        for index, child in enumerate(node):
            _check_curves(child, (*path, index), root, problems)


def _curve_defects(curve: dict[str, Any], path: tuple[Any, ...], root: Any) -> list[str]:
    """What is wrong with one curve: lists of numbers, one more slope than breaks, breaks that rise.

    A slope that is not finite is reported by the strict check, once, wherever it sits; it is
    not repeated here, and breaks that are not finite are not compared, since that proves nothing.
    """
    breaks, slopes = curve["breaks"], curve["slopes"]
    defects = []
    for name, items in (("breaks", breaks), ("slopes", slopes)):
        if not isinstance(items, list):
            defects.append(f"{_label(root, (*path, name))}: must be a list of numbers")
            continue
        for index, item in enumerate(items):
            if isinstance(item, bool) or not isinstance(item, (int, float)):
                where = _label(root, (*path, name, index))
                defects.append(f"{where}: must be a number, not {type(item).__name__}")
    if defects:
        return defects
    if len(slopes) != len(breaks) + 1:
        defects.append(
            f"{_label(root, path)}: a curve needs one more slope than breaks "
            f"(found {_count(len(breaks), 'break')} and {_count(len(slopes), 'slope')})"
        )
    if all(not isinstance(item, float) or math.isfinite(item) for item in breaks):
        for index in range(len(breaks) - 1):
            if not breaks[index] < breaks[index + 1]:
                defects.append(
                    f"{_label(root, (*path, 'breaks'))}: must be strictly increasing "
                    f"(breaks[{index + 1}] does not exceed breaks[{index}])"
                )
                break
    return defects


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" + ("" if number == 1 else "s")


def _label(data: Any, path: Any) -> str:
    """Name a position in the file, such as ``rules[3] 'x.y' alternatives[0].seal``."""
    parts = list(path)
    head = ""
    if len(parts) >= 2 and parts[0] == "rules" and isinstance(parts[1], int):
        head = f"rules[{parts[1]}]"
        rule = data["rules"][parts[1]]
        rule_id = rule.get("id") if isinstance(rule, dict) else None
        if isinstance(rule_id, str):
            head += f" {rule_id!r}"
        parts = parts[2:]
    return " ".join(piece for piece in (head, _render_path(parts)) if piece) or "file"


def _render_path(parts: list[Any]) -> str:
    text = ""
    for part in parts:
        if isinstance(part, int):
            text += f"[{part}]"
        else:
            text += f".{part}" if text else str(part)
    return text


def _describe(error: ValidationError) -> str:
    """Phrase one schema error; jsonschema's own wording is kept where it is already clear."""
    path = list(error.absolute_path)
    field = path[-1] if path else None
    parent = path[-2] if len(path) >= 2 else None
    if error.validator == "required":
        missing = [name for name in error.validator_value if name not in error.instance]
        text = "missing required field " + ", ".join(repr(name) for name in missing)
        if "test" in missing:
            text += " (an open rule must name the in-game test that will settle it, e.g. 'B4')"
        return text
    if error.validator == "type" and error.instance is None and (field == "value" or parent == "levels"):
        return "null is not allowed here: only an open rule may have a null value"
    if error.validator == "pattern" and field == "levels":
        # A bad key: the path is the 'levels' object, and the instance is the key itself.
        return (
            f"{error.instance!r} is not a level "
            "(use a whole number from 1 to 99 without a leading zero, such as '55')"
        )
    if error.validator in ("pattern", "format") and field in ("date", "version"):
        return f"{error.instance!r} is not a valid date (use YYYY-MM-DD)"
    if error.validator == "pattern" and field == "id":
        return f"{error.instance!r} is not a valid id (lowercase words joined by dots, as in 'mana.base_l50')"
    if error.validator == "pattern" and field == "test":
        return f"{error.instance!r} is not an in-game test id (a B and one or two digits, such as 'B4')"
    if error.validator == "pattern" and isinstance(error.instance, str) and not error.instance.strip():
        return "must not be blank"
    if field == "ref":
        # jsonschema's own wording for these three would print a long regex or a bare
        # "was expected"; the position in the label already says which ref is meant.
        if error.validator == "not":
            return (
                "must not cite a client binary, an address in one or a disassembly "
                "(no 'eqgame', '.exe', 'RVA', 'offset' or '0x')"
            )
        if error.validator == "pattern":
            return "is not an https:// address (a host, then an optional path; no spaces, user name or port)"
        if error.validator == "const":
            if str(error.validator_value).startswith("EverQuest Legends client"):
                return f"a game-client source must use exactly {error.validator_value!r}"
            return f"a private source must use exactly {error.validator_value!r}, never a count, value or date"
    return error.message
