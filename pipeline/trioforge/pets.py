"""The rules of the Pet gear section of a trio page: which classes have a pet, which items every pet of a trio can use, how many pets a trio has out at once and how many slots they share.

The facts are in ``rules/pets.json``, each with its seal, its public sources and its date, in the style of ``rules/rules.json`` (and held to ``rules/pets.schema.json``). They are in a file of their
own and read here, not in the rules file, because nothing in the kit math reads them: the section is a planning aid that a trio page shows, and a change to a fact is a change of words and never of a
kit. :func:`load` reads and checks the file (:class:`PetRulesError` says what is wrong, naming the fact), and the functions below take what it gives:

* :func:`has_pet`: whether a trio has a class that has a pet. A trio with none has no section, no trigger and no data file.
* :func:`shared_classes`: the classes every pet of a trio can use the items of: Warrior (every summoned pet counts as one) and the trio's three classes. One pet inventory is copied onto every pet
  the character has out, and each pet skips what its classes cannot use, so these are the items that no pet skips.
* :func:`kinds` and :func:`pet_classes`: each kind of pet of the trio (a Magician's water pet, an Enchanter's pet) with the second class it is known to have, and the classes that kind can use: the
  shared ones and that class. A pet whose second class is not known (the Druid's, and the newer pets of Rulers of Kunark) has the shared classes alone; the page says "not known yet" and guesses nothing.
* :func:`pet_count`, :func:`at_once_reason`: how many pets the trio has out at once (one, two with Bifurcation, three with the Summoner Arte) and the Arte that gives them.
* :func:`slot_count`: the pet inventory slots of the trio, the wiki's figure.

The module reads the class codes of ``trioforge.classes`` and the trio reader of ``trioforge.scope``, and nothing of the model, the solver or the rules: the kit service and the precompute do not
read it, so a change here moves no kit.
"""

from __future__ import annotations

import functools
import json
import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from jsonschema import Draft202012Validator

from trioforge.classes import CLASS_CODES, CLASS_NAMES
from trioforge.data.jsonio import JsonFileError, load_strict
from trioforge.scope import trio_codes

__all__ = [
    "PETS_PATH",
    "REQUIRED_IDS",
    "SCHEMA_PATH",
    "Fact",
    "Kind",
    "PetRules",
    "PetRulesError",
    "Source",
    "at_once_reason",
    "has_pet",
    "kinds",
    "load",
    "parse",
    "pet_classes",
    "pet_count",
    "shared_classes",
    "slot_count",
]

REPO_ROOT = Path(__file__).resolve().parents[2]
PETS_PATH = REPO_ROOT / "rules" / "pets.json"
SCHEMA_PATH = REPO_ROOT / "rules" / "pets.schema.json"

#: the facts the file must hold: the code reads some of them and the words of the section are the others'. A file that lacks one is refused, so no sentence of the page has no fact behind it.
#: What no source may name: a program file of the game, an executable suffix, an offset or an address in it (the schema of the rules file says the same). Built from pieces, so that no line of this file holds the words.
_PROGRAM = re.compile("(?i:eq" + "game|\\.ex" + "e|off" + "set|0" + "x)|R" + "VA")

REQUIRED_IDS = (
    "pets.classes",
    "pets.warrior",
    "pets.extra_class",
    "pets.newer_pets_class",
    "pets.item_classes",
    "pets.shared_inventory",
    "pets.at_once",
    "pets.slots",
    "pets.damage_ratio",
    "pets.no_pet_mark",
    "pets.haste_with_spell",
    "pets.lore_weapon",
)


class PetRulesError(ValueError):
    """The pet facts file cannot be used. One line, naming the file and the fact."""


@dataclass(frozen=True)
class Source:
    """One place a fact comes from: its words, its address when it has one (an https address), and its kind (``url``, ``client-file``, ``game-client`` or ``public-text``: the seal of a fact must be one its kinds bear out)."""

    text: str
    href: str | None
    kind: str = "public-text"


@dataclass(frozen=True)
class Fact:
    id: str
    title: str
    value: Any
    unit: str
    seal: str
    sources: tuple[Source, ...]
    date: str
    status: str  # active, or open (not settled: the value is None)
    notes: str | None


@dataclass(frozen=True)
class Kind:
    """One kind of pet of a trio: the class that has it, what it is called ("water pet", "pet") and the second class it is known to have (None: not known yet)."""

    cls: str
    label: str
    extra: str | None


@dataclass(frozen=True)
class PetRules:
    """The facts, and the figures the functions below read, in the form they read them."""

    version: str
    facts: tuple[Fact, ...]
    pet_classes: tuple[str, ...]  # the classes that have a pet, in the order of the class ids
    warrior: str
    extras: Mapping[str, Mapping[str, str]]  # class -> kind of pet -> its second class
    counted: tuple[str, ...]  # the classes that count toward the number of pets out at once
    pets_by_count: tuple[int, ...]  # the pets out at once, by how many counted classes the trio has
    arte_by_count: tuple[str | None, ...]  # the Arte that gives them, by the same count (None for none)
    slots_base: int
    slots_per_class: Mapping[str, int]
    slots_most: int

    def fact(self, fact_id: str) -> Fact:
        for fact in self.facts:
            if fact.id == fact_id:
                return fact
        raise KeyError(fact_id)


# ---- reading the file ---------------------------------------------------------------------------------------------------------


@functools.cache
def _validator() -> Draft202012Validator:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)


def _where(error: Any) -> str:
    path = list(error.absolute_path)
    return "/".join(str(part) for part in path) or "the file"


def _is_code(value: Any) -> bool:
    return isinstance(value, str) and value in CLASS_CODES


def _is_count(value: Any, most: int = 99) -> bool:
    return type(value) is int and 0 <= value <= most


def _read(fact: Fact) -> Any:
    """The figures of one fact in the form the code reads, or a :class:`PetRulesError` that names the fact."""
    value = fact.value

    def refuse(why: str) -> PetRulesError:
        return PetRulesError(f"{fact.id}: {why}")

    if fact.id == "pets.classes":
        if not (isinstance(value, list) and value and all(_is_code(code) for code in value) and len(set(value)) == len(value)):
            raise refuse("the value is a list of different class codes")
        return tuple(sorted(value, key=CLASS_CODES.index))
    if fact.id == "pets.warrior":
        if not _is_code(value):
            raise refuse("the value is a class code")
        return value
    if fact.id == "pets.extra_class":
        if not (isinstance(value, dict) and value):
            raise refuse("the value maps a class to its kinds of pet")
        table: dict[str, dict[str, str]] = {}
        for cls, kinds_of in value.items():
            if not (_is_code(cls) and isinstance(kinds_of, dict) and kinds_of and all(isinstance(label, str) and label.strip() and _is_code(extra) for label, extra in kinds_of.items())):
                raise refuse(f"the entry of {cls!r} maps each kind of pet to a class code")
            table[cls] = dict(kinds_of)
        return table
    if fact.id == "pets.at_once":
        ok = isinstance(value, dict) and set(value) == {"counted_classes", "pets_by_count", "arte_by_count"}
        if ok:
            counted, pets_by, artes = value["counted_classes"], value["pets_by_count"], value["arte_by_count"]
            ok = (
                isinstance(counted, list)
                and all(_is_code(code) for code in counted)
                and len(set(counted)) == len(counted)
                and isinstance(pets_by, list)
                and len(pets_by) == len(counted) + 1
                and all(type(count) is int and 1 <= count <= 9 for count in pets_by)
                and pets_by == sorted(pets_by)
                and isinstance(artes, list)
                and len(artes) == len(pets_by)
                and all(arte is None or (isinstance(arte, str) and arte.strip()) for arte in artes)
            )
        if not ok:
            raise refuse("the value has counted_classes, and pets_by_count and arte_by_count with one more entry than there are counted classes")
        return (tuple(value["counted_classes"]), tuple(value["pets_by_count"]), tuple(value["arte_by_count"]))
    if fact.id == "pets.slots":
        ok = isinstance(value, dict) and set(value) == {"base", "per_class", "most"} and _is_count(value["base"]) and _is_count(value["most"]) and value["base"] <= value["most"]
        ok = ok and isinstance(value["per_class"], dict) and all(_is_code(cls) and _is_count(count) for cls, count in value["per_class"].items())
        if not ok:
            raise refuse("the value has base, most and per_class (a class code to a number of slots)")
        return (value["base"], dict(value["per_class"]), value["most"])
    return None


#: the fixed label of a fact that is the client's own calculation or behaviour (rules/rules.json: GAME_CLIENT of test_rules.py)
GAME_CLIENT = "EverQuest Legends client, build of 2026-11-17: the client's own calculation"
JUDGMENT = "TrioForge judgment"


def _seal_problem(fact: Fact) -> str | None:
    """What is wrong with the pairing of a fact's seal and the kinds of its sources, by the convention of rules/rules.json, or None. ``client``: read from a text file that ships with the game client, and every source names such a file.
    ``measured``: the client's own calculation or behaviour with no file to name: a source is the fixed game-client label. ``developer`` and ``player``: a public address of a page (never a front page) or a public statement. ``model``: a judgment of ours.
    A fact whose seal cannot be borne out by its sources has the weaker seal, which is ``player``."""
    kinds = {one.kind for one in fact.sources}
    if fact.seal == "client" and kinds != {"client-file"}:
        return "the seal client is a fact read from a text file that ships with the game client, so every source names such a file (client-file); where that cannot be told, the seal is player"
    if fact.seal == "measured" and "game-client" not in kinds:
        return "the seal measured rests on the client's own calculation, and a source is the fixed game-client label"
    if fact.seal in ("developer", "player") and not kinds <= {"url", "public-text"}:
        return f"the seal {fact.seal} is a statement or a report, so its sources are an address or a public text, not a file of the client"
    if fact.seal == "model" and not all(one.kind == "public-text" and one.text == JUDGMENT for one in fact.sources):
        return f"the seal model is a judgment, and its source is the public text {JUDGMENT!r}"
    for one in fact.sources:
        if one.kind == "url":
            parts = urlparse(one.text)
            if parts.path in ("", "/") and not parts.query:
                return "an address names a page, and the front page of a site is none (a source with no page says so in a public text)"
    return None


def parse(document: Any, source: str = "pets.json") -> PetRules:
    """The rules of a document that was read from a file (:func:`load` reads it). A document that does not follow the schema, repeats an id, lacks a fact of :data:`REQUIRED_IDS` or holds a value of the
    wrong shape is a :class:`PetRulesError` that names the place."""
    errors = sorted(_validator().iter_errors(document), key=lambda error: [str(part) for part in error.absolute_path])
    if errors:
        first = errors[0]
        raise PetRulesError(f"{source}: {_where(first)}: {first.message[:160]}" + (f" (and {len(errors) - 1} more)" if len(errors) > 1 else ""))
    facts: list[Fact] = []
    for entry in document["facts"]:
        sources = tuple(Source(item["ref"], item["ref"] if item["kind"] == "url" else None, item["kind"]) for item in entry["source"])
        facts.append(Fact(entry["id"], entry["title"], entry["value"], entry["unit"], entry["seal"], sources, entry["date"], entry["status"], entry.get("notes")))
    seen: set[str] = set()
    for fact in facts:
        if fact.id in seen:
            raise PetRulesError(f"{source}: {fact.id} twice")
        seen.add(fact.id)
        if any(_PROGRAM.search(one.text) for one in fact.sources):
            raise PetRulesError(f"{source}: {fact.id}: a source names a program file of the game or an address in it, which no public source may")
        problem = _seal_problem(fact)
        if problem is not None:
            raise PetRulesError(f"{source}: {fact.id}: {problem}")
    missing =[fact_id for fact_id in REQUIRED_IDS if fact_id not in seen]
    if missing:
        raise PetRulesError(f"{source}: no fact {missing[0]}, which the Pet gear section reads")
    by_id = {fact.id: fact for fact in facts}
    classes = _read(by_id["pets.classes"])
    warrior = _read(by_id["pets.warrior"])
    extras = _read(by_id["pets.extra_class"])
    counted, pets_by_count, arte_by_count = _read(by_id["pets.at_once"])
    base, per_class, most = _read(by_id["pets.slots"])
    stray = [cls for cls in (*extras, *counted, *per_class) if cls not in classes]
    if stray:
        raise PetRulesError(f"{source}: {stray[0]} is named in a fact but is not one of the classes of pets.classes")
    return PetRules(document["version"], tuple(facts), classes, warrior, extras, counted, pets_by_count, arte_by_count, base, per_class, most)


def load(path: str | os.PathLike[str] | None = None) -> PetRules:
    """Read and check a pet facts file: ``rules/pets.json`` of the checkout when none is given. Strict JSON (no repeated key), the schema, then :func:`parse`. A file that cannot be read as that is a
    :class:`PetRulesError`; one that is not there is a ``FileNotFoundError``."""
    where = PETS_PATH if path is None else Path(path)
    try:
        document = load_strict(where)
    except JsonFileError as error:
        raise PetRulesError(str(error)) from None
    return parse(document, where.name)


@functools.cache
def checkout() -> PetRules:
    """The facts of the checkout, read once for the process."""
    return load()


# ---- what the facts say of a trio ----------------------------------------------------------------------------------------------


def _codes(trio: str | Sequence[str]) -> tuple[str, ...]:
    return trio_codes(trio)  # (three different class codes in the order of the class ids, or a ValueError)


def has_pet(trio: str | Sequence[str], rules: PetRules | None = None) -> bool:
    """Whether a class of the trio has a pet. ``trio`` is three class codes or a slug such as ``mag-nec-enc``."""
    rules = rules or checkout()
    return any(code in rules.pet_classes for code in _codes(trio))


def shared_classes(trio: str | Sequence[str], rules: PetRules | None = None) -> tuple[str, ...]:
    """The classes whose items every pet of the trio can use: Warrior and the trio's three classes, once each, in the order of the class ids."""
    rules = rules or checkout()
    return tuple(sorted({rules.warrior, *_codes(trio)}, key=CLASS_CODES.index))


def kinds(trio: str | Sequence[str], rules: PetRules | None = None) -> list[Kind]:
    """Each kind of pet the trio has, class by class in the order of the class ids: the Magician's five, the one of each other class, with the second class the kind is known to have (None for a pet
    whose class is not known yet: the Druid's)."""
    rules = rules or checkout()
    found: list[Kind] = []
    for code in _codes(trio):
        if code not in rules.pet_classes:
            continue
        table = rules.extras.get(code)
        if table:
            found += [Kind(code, label, extra) for label, extra in table.items()]
        else:
            found.append(Kind(code, "pet", None))
    return found


def pet_classes(trio: str | Sequence[str], cls: str, label: str, rules: PetRules | None = None) -> tuple[str, ...]:
    """The classes one kind of pet of the trio can use the items of: the shared classes and, where it is known, its own second class, in the order of the class ids."""
    rules = rules or checkout()
    wanted = next((kind for kind in kinds(trio, rules) if kind.cls == cls and kind.label == label), None)
    if wanted is None:
        raise ValueError(f"the trio has no {label} of the class {cls}")
    return tuple(sorted({*shared_classes(trio, rules), *([wanted.extra] if wanted.extra else [])}, key=CLASS_CODES.index))


def _counted(trio: str | Sequence[str], rules: PetRules) -> int:
    return sum(1 for code in _codes(trio) if code in rules.counted)


def pet_count(trio: str | Sequence[str], rules: PetRules | None = None) -> int:
    """The pets the trio can have out at once: none for a trio with no pet class, else one, and more with the Artes (:func:`at_once_reason`)."""
    rules = rules or checkout()
    if not has_pet(trio, rules):
        return 0
    return rules.pets_by_count[min(_counted(trio, rules), len(rules.pets_by_count) - 1)]


def at_once_reason(trio: str | Sequence[str], rules: PetRules | None = None) -> str | None:
    """The Arte that lets the trio have more than one pet out ("Bifurcation", "the Summoner Arte"), or None for a trio that has one at most."""
    rules = rules or checkout()
    if not has_pet(trio, rules):
        return None
    return rules.arte_by_count[min(_counted(trio, rules), len(rules.arte_by_count) - 1)]


def slot_count(trio: str | Sequence[str], rules: PetRules | None = None) -> int:
    """The slots of the pet inventory of the trio (the wiki's figure): the base and what each class of the trio adds, at most the most there is."""
    rules = rules or checkout()
    return min(rules.slots_most, rules.slots_base + sum(rules.slots_per_class.get(code, 0) for code in _codes(trio)))


def class_name(code: str) -> str:
    """The name of a class, as the pages say it."""
    return CLASS_NAMES[code]
