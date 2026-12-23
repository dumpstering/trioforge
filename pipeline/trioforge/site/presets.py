"""The presets of the trio page: a plain name, a sentence and the multipliers that move the page's own priorities and sliders, read from one committed file.

The file is ``presets.json`` (beside this module, with its schema ``presets.schema.json``: the site layer's own, like ``new_content.json``; the build reads that file and no fixture, and it is not under ``rules/``,
whose files the kit service hashes). A preset is a judgment, dated and sealed as one (the seal ``model``): it says nothing new about the game, it only names a position of controls the page already has.
Each preset has

* ``id``, ``label`` (the words on its button) and ``says`` (one plain sentence of what it favours);
* ``builds``: the builds it is offered for (a preset is offered only where it changes the kit enough to show);
* ``priorities``: the stats of the page's priorities control that it moves, each with a multiplier of the build's own weight (0, 0.5, 2 or 4), and ``groups``: the weight groups of the page's sliders that it
  moves, each at 0.5 or 2 (a stat or a group that is not named stays at x1). ``by_build`` gives a build other values where the build's own weights are so far from the others' that one multiplier would
  not do for both. The first preset is Balanced, which moves nothing: it is the published kit, which the page has already and asks no server for.

Because a preset is only a position of the existing controls, a link to a preset is an ordinary weights link: its values are the ``w`` (a character for each weight group) and the ``p`` (a character for each
stat) that the page writes into the address for those controls (:func:`address_values`), and an old link keeps working as it did. The page code (``static/ui/presets.js``) makes the same two strings from the
multipliers it is given, and the tests hold the two makers to the same values.

:func:`load` reads and checks the file (the schema, then the rules the schema cannot say: the stats and groups are those of the control and the model, a build an override names is one the preset is offered for,
no preset is empty, no id or label is twice, Balanced is first). With ``unweighed`` (:func:`unweighed_stats`: the stats that a build's template does not weigh, which the page keeps Normal whatever is chosen) a preset's values
for a build are only those the page really sets, and a preset that moves nothing else for a build is not offered for it; :func:`presets_json` is the small file the page fetches only when the control is drawn (``data/presets.json``); :func:`rows` are the rows of the
section of the Rules page, so that a reader can see exactly what each preset means in numbers.
"""

from __future__ import annotations

import json
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from trioforge.model import roles

__all__ = [
    "BUILD_LABELS",
    "FORMAT",
    "GROUPS",
    "LeftOut",
    "PRESETS_FILE",
    "PRESETS_NAME",
    "Preset",
    "PresetBook",
    "PresetError",
    "PresetRow",
    "SCHEMA_FILE",
    "STATS",
    "STEP_CHARACTERS",
    "Sets",
    "address_values",
    "load",
    "presets_json",
    "rows",
    "unweighed_stats",
    "words",
]

#: the committed file and its schema
PRESETS_FILE = Path(__file__).with_name("presets.json")
SCHEMA_FILE = Path(__file__).with_name("presets.schema.json")
#: the file the browser reads under ``data/``
PRESETS_NAME = "presets.json"
FORMAT = 1

#: the stats of the priorities control, in its order, and what each is called in a sentence (``STATS`` of static/priorities.js, which a test holds this to)
STATS = ("hp", "ac", "mana", "atk", "dex", "haste", "resists", "end")
STAT_WORDS = {"hp": "hit points", "ac": "armor class", "mana": "mana", "atk": "attack", "dex": "dexterity", "haste": "haste", "resists": "resists", "end": "endurance"}
#: the character of a step in the address's ``p`` for each multiplier (``STEPS`` of static/priorities.js)
STEP_CHARACTERS = {0: "0", 0.5: "l", 1: "n", 2: "h", 4: "t"}
#: the weight groups of the page's sliders, in the order of the bundle (``roles.WEIGHT_GROUPS``), what each is called in a sentence, and the character of a position in the address's ``w``
GROUPS = tuple(roles.WEIGHT_GROUPS)
GROUP_WORDS = {"AC": "armor class", "MANA": "mana", "ATK+HASTE": "attack and haste", "SV": "resists", "regen": "regeneration"}
POSITION_CHARACTERS = {0.5: "h", 1: "1", 2: "2"}
#: what the page calls each build (``ROLE_LABELS`` of site/view.py, which a test holds this to)
BUILD_LABELS = {"tank": "Tank", "shield": "Shield caster", "melee": "Melee damage", "ranged": "Archer", "castertank": "Caster tank", "caster": "Caster"}
NOTHING_MOVED = "nothing moved"
#: the stat of the control for each key of a role's template (``roles.TEMPLATE_KEYS``), and the stats of the control that each slider group moves (``roles.WEIGHT_GROUPS``; regeneration moves none of them)
TEMPLATE_KEY = {"hp": "HP", "ac": "AC", "mana": "MANA", "atk": "ATK", "dex": "DEX", "haste": "HASTE", "resists": "SV", "end": "END"}
GROUP_STATS = {"AC": ("ac",), "MANA": ("mana",), "ATK+HASTE": ("atk", "haste"), "SV": ("resists",), "regen": ()}


class PresetError(ValueError):
    """The file of the presets is not in a form that can be read (the message says which, in one line)."""


@dataclass(frozen=True)
class Sets:
    """What a preset moves for one build: ``priorities`` (stat, multiplier) in the order of the control and ``groups`` (group, position) in the order of the sliders, each only where it is not x1."""

    priorities: tuple[tuple[str, float | int], ...] = ()
    groups: tuple[tuple[str, float | int], ...] = ()


@dataclass(frozen=True)
class Preset:
    """A preset: its ``id``, the ``label`` of its button, the ``says`` sentence, the ``builds`` it is offered for (in the model's order) and, for each of them, what it ``sets``."""

    id: str
    label: str
    says: str
    builds: tuple[str, ...]
    sets: Mapping[str, Sets]


@dataclass(frozen=True)
class LeftOut:
    """A preset that was tried and is not offered, with the reason."""

    id: str
    label: str
    says: str
    why: str


@dataclass(frozen=True)
class PresetBook:
    """The file: its ``version`` (a date), the ``seal`` and ``source`` of the judgment, the ``notes`` that say how to read it, the presets and the ones left out."""

    version: str
    seal: str
    source: str
    notes: tuple[str, ...]
    presets: tuple[Preset, ...]
    left_out: tuple[LeftOut, ...]


@dataclass(frozen=True)
class PresetRow:
    """One preset for the Rules page: ``builds`` is (label of the build, the words of what is moved for it) for each build it is offered for, in the model's order."""

    id: str
    label: str
    says: str
    builds: tuple[tuple[str, str], ...]


def _multiplier(value: Any) -> float | int:
    """A multiplier as the number the page uses (a whole number where it is one: 2, not 2.0)."""
    return int(value) if float(value).is_integer() else float(value)


def _ordered(table: Mapping[str, Any] | None, order: tuple[str, ...]) -> tuple[tuple[str, float | int], ...]:
    """The entries of ``table`` that are not x1, in ``order``."""
    return tuple((name, _multiplier(table[name])) for name in order if table is not None and name in table and _multiplier(table[name]) != 1)


def unweighed_stats(rules: Any) -> dict[str, frozenset[str]]:
    """The stats of the control that the template of each build does not weigh (a weight of 0), by build: the page keeps such a stat Normal whatever a preset says, so a preset has nothing to set there. The Archer's
    template is the Melee template with the factors of ``roles.ranged_template``. ``rules`` is the rules the model reads (``trioforge.rules.load``)."""
    templates = rules.get("roles.templates")
    factors = rules.get("roles.ranged_template") or {}
    found: dict[str, frozenset[str]] = {}
    for build in roles.ROLES:
        row = templates["melee" if build == "ranged" else build]
        found[build] = frozenset(
            stat for stat, key in TEMPLATE_KEY.items() if row[key] * (factors.get(key, 1) if build == "ranged" else 1) == 0
        )  # fmt: skip
    return found


def _problem(error: Any) -> str:
    where = ".".join(str(part) for part in error.absolute_path)
    return f"{where}: {error.message}" if where else error.message


def load(path: str | Path = PRESETS_FILE, schema: str | Path = SCHEMA_FILE, unweighed: Mapping[str, Collection[str]] | None = None) -> PresetBook:
    """The presets of the file at ``path``, checked against ``schema`` and the rules the schema cannot say; with ``unweighed`` (:func:`unweighed_stats`) as the page has them (see the module docstring). A
    :class:`PresetError` names the first thing that is wrong, in one line."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        raise PresetError("the file of the presets cannot be read") from None
    try:
        document = json.loads(text)
    except ValueError:
        raise PresetError("the file of the presets is not JSON") from None
    try:
        shape = json.loads(Path(schema).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise PresetError("the schema of the presets cannot be read") from None
    problems = sorted(Draft202012Validator(shape).iter_errors(document), key=lambda error: [str(part) for part in error.absolute_path])
    if problems:
        top = problems[0]
        if top.validator == "additionalProperties":
            raise PresetError(f"the file of the presets has a field it does not know: {top.message}")
        raise PresetError(f"the file of the presets is not right: {_problem(top)}")
    return _book(document, unweighed or {})


def _kept(made: Sets, stats: Collection[str]) -> Sets:
    """What a preset really sets for a build whose template does not weigh ``stats``: those stats are left out, and so is a slider group whose stats are all among them."""
    groups = tuple((group, position) for group, position in made.groups if not GROUP_STATS[group] or not set(GROUP_STATS[group]) <= set(stats))
    return Sets(tuple((stat, step) for stat, step in made.priorities if stat not in stats), groups)


def _book(document: Mapping[str, Any], unweighed: Mapping[str, Collection[str]]) -> PresetBook:
    found: list[Preset] = []
    ids: set[str] = set()
    labels: set[str] = set()
    for entry in document["presets"]:
        if entry["id"] in ids or entry["label"] in labels:
            raise PresetError(f"the preset {entry['id']} is in the file twice (an id or a label repeats)")
        ids.add(entry["id"])
        labels.add(entry["label"])
        builds = tuple(build for build in roles.ROLES if build in entry["builds"])
        overrides = entry.get("by_build", {})
        stray = sorted(set(overrides) - set(builds))
        if stray:
            raise PresetError(f"the preset {entry['id']} has values in by_build for {stray[0]}, which it is not offered for")
        sets: dict[str, Sets] = {}
        for build in builds:
            source = overrides.get(build, entry)
            made = Sets(_ordered(source.get("priorities"), STATS), _ordered(source.get("groups"), GROUPS))
            if entry["id"] != "balanced" and not (made.priorities or made.groups):
                raise PresetError(f"the preset {entry['id']} sets nothing for the build {build}: a preset that moves nothing is Balanced")
            made = _kept(made, unweighed.get(build, ()))
            if entry["id"] != "balanced" and not (made.priorities or made.groups):
                continue  # (the build does not weigh what the preset moves: it is not offered there)
            sets[build] = made
        found.append(Preset(entry["id"], entry["label"], entry["says"], tuple(build for build in builds if build in sets), sets))
    if not found or found[0].id != "balanced":
        raise PresetError("the first preset must be balanced, which moves nothing")
    balanced = found[0]
    if balanced.builds != roles.ROLES or any(made.priorities or made.groups for made in balanced.sets.values()):
        raise PresetError("the first preset, balanced, is offered for every build and moves nothing")
    left = tuple(LeftOut(item["id"], item["label"], item["says"], item["why"]) for item in document["left_out"])
    if {item.id for item in left} & ids:
        raise PresetError("a preset is both offered and left out")
    return PresetBook(document["version"], document["seal"], document["source"], tuple(document["notes"]), tuple(found), left)


def words(sets: Sets) -> str:
    """What a preset moves for a build, in words: the stats of the control in its order, then the groups of the sliders in the order of the bundle, each with its multiplier ("hit points x2, attack x0.5, regeneration
    x2"); "nothing moved" for none."""
    steps = dict(sets.priorities)
    positions = dict(sets.groups)
    parts = [f"{STAT_WORDS[stat]} x{steps[stat]:g}" for stat in STATS if stat in steps]
    parts += [f"{GROUP_WORDS[group]} x{positions[group]:g}" for group in GROUPS if group in positions]
    return ", ".join(parts) if parts else NOTHING_MOVED


def address_values(sets: Sets) -> tuple[str, str]:
    """``(w, p)`` as the page writes them into the address for these multipliers: ``w`` has a character for each weight group in the order of the bundle (``h`` for x0.5, ``1``, ``2`` for x2) and ``p`` a character for each
    stat of the control (``0``, ``l``, ``n``, ``h``, ``t``). A preset link is nothing but these two values, which are what an ordinary weights link holds."""
    positions = dict(sets.groups)
    steps = dict(sets.priorities)
    w = "".join(POSITION_CHARACTERS[positions.get(group, 1)] for group in GROUPS)
    p = "".join(STEP_CHARACTERS[steps.get(stat, 1)] for stat in STATS)
    return w, p


def presets_json(book: PresetBook, credit: Any) -> str:
    """The file of the browser: the fields every data file starts with (``v``, and the ``release``, ``license`` and ``attribution`` of ``credit``: :class:`trioforge.site.data.Credit`) and the presets, each with its id,
    label, sentence and, for each build it is offered for, what it moves (``p``: stat to multiplier, ``g``: group to position, ``words``). Compact, with a newline at the end."""
    entries = []
    for preset in book.presets:
        entries.append(
            {
                "id": preset.id,
                "label": preset.label,
                "says": preset.says,
                "sets": {build: {"p": dict(made.priorities), "g": dict(made.groups), "words": words(made)} for build, made in preset.sets.items()},
            }
        )
    document = {"v": FORMAT, "release": credit.release, "license": credit.license, "attribution": credit.attribution, "presets": entries}
    return json.dumps(document, separators=(",", ":"), ensure_ascii=False) + "\n"


def rows(book: PresetBook) -> tuple[PresetRow, ...]:
    """The presets for the Rules page: each with the words of what it moves for every build it is offered for."""
    return tuple(PresetRow(preset.id, preset.label, preset.says, tuple((BUILD_LABELS[build], words(preset.sets[build])) for build in preset.builds)) for preset in book.presets)
