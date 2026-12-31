"""The spells: the file, the category of a spell, the focus limits and what a focus touches.

The spells come from ``derived/client/effect-spells.json`` (:mod:`trioforge.effects.derive`), the client's own spell text. A spell is a dict::

    {"id", "name", "cast_ms", "mana", "duration_ticks", "permanent", "beneficial", "resist", "target", "skill", "levels": {class: level},
     "effects": [{"slot", "spa", "base", "limit", "formula", "max", "value"}]}

``value`` is the effect's number for a caster of the level the record was made at (:func:`trioforge.sources.client_spells.formula_value`), ``None`` for a limit
or a stacking command. ``beneficial`` is 0 detrimental, 1 beneficial, 2 beneficial to the group only; ``target`` is the client's target type (5 single, 6 self,
13 lifetap, 14 pet ...).

The focus rules follow EQEmu and are not verified in EQL. A focus limited to a maximum spell level touches a spell above it at a loss of the limit's percent for
each level above (:func:`focus_weight`), not at all when the limit has no percent.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from trioforge.effects.judgment import Judgment
from trioforge.sources import client_spells as cs

__all__ = [
    "FOCUS_KINDS",
    "SpellBook",
    "class_profile",
    "classify_focus",
    "classify_spell",
    "focus_applies",
    "focus_type",
    "focus_weight",
    "has_haste_buff",
    "limit_text",
    "parse_family",
    "pick_pool",
    "pick_spell",
    "spell_from_row",
]

LIMIT_SPA = cs.LIMIT_SPA
STACKING_SPA = cs.STACKING_SPA
SELF = 6  # the target type of a spell cast on its caster

FOCUS_KINDS = {
    124: "improved_damage", 125: "improved_healing", 127: "spell_haste", 128: "extended_duration", 129: "extended_range",
    131: "reagent_conservation", 132: "mana_preservation", 167: "pet_power", 413: "instrument_mod", 126: "resist_reduction", 130: "spell_hate",
}  # fmt: skip

_ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5}


# ---- names ---------------------------------------------------------------------------------------------------------


def parse_family(name: str) -> tuple[str, int | None]:
    """``("Spell Haste II")`` -> ``("Spell Haste", 2)``; a name without a trailing roman numeral keeps the tier ``None``."""
    head, _, tail = name.rpartition(" ")
    if head and tail in _ROMAN:
        return head, _ROMAN[tail]
    return name, None


# ---- the spell file ------------------------------------------------------------------------------------------------


def spell_from_row(row: dict[str, Any], level: int) -> dict[str, Any]:
    """A spell record from a row of the derived file, with its effect values and duration worked out for a caster of ``level``."""
    effects = []
    for slot, spa, base, limit, formula, maximum in row["fx"]:
        value = None
        if spa not in LIMIT_SPA and spa not in STACKING_SPA:
            value, _ = cs.formula_value(base, formula, maximum, level)
        effects.append({"slot": slot, "spa": spa, "base": base, "limit": limit, "formula": formula, "max": maximum, "value": value})
    ticks, permanent = cs.duration_ticks(row["dur"][0], row["dur"][1], level)
    return {
        "id": row["id"], "name": row["name"], "cast_ms": row["cast_ms"], "mana": row["mana"],
        "duration_ticks": 0 if permanent else (ticks or 0), "permanent": permanent, "beneficial": row["ben"], "resist": row["res"],
        "target": row["tgt"], "skill": row.get("sk", 0), "levels": dict(row["lv"]), "effects": effects,
    }  # fmt: skip


_NOT_ASKED: Any = object()  # (``SpellBook.load`` with no ``expansions``: the file's record of them is not asked)


class SpellBook:
    """The rows of the derived spell file, found by name, and the spells every class learns up to the learn limit the file was made for.

    The class spells are asked for at a **cast level** (:meth:`class_spells`): which spells there are is the learn limit's (``learn_cap``, the cap of the file), and what they are worth is the level the
    character casts at."""

    def __init__(self, rows: list[dict[str, Any]], learn_cap: int, source_sha256: str | None = None, derived_for: Iterable[str] | None = None) -> None:
        #: the highest level a class learns a spell at that the file's class spells were selected for (the ``cap`` of the file)
        self.learn_cap = learn_cap
        self.rows = rows
        #: the effect names of the catalog the file was derived for (:func:`trioforge.effects.derive.generate`), or None for a file made before the record
        self.derived_for: frozenset[str] | None = None if derived_for is None else frozenset(derived_for)
        self.source_sha256 = source_sha256  # the SHA-256 of the client's spell text the rows were read from
        self.by_name: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            if row["name"]:
                self.by_name.setdefault(row["name"], []).append(row)
        self._class_spells: dict[int, list[dict[str, Any]]] = {}

    @classmethod
    def load(cls, path: str | Path, *, learn_cap: int, expansions: Any = _NOT_ASKED) -> SpellBook:
        """Read the derived file (``ValueError`` if it is not one, or if it was made for another learn limit than ``learn_cap``, the one the rules say: the file selects its class spells by it, and a file that
        holds the spells of another limit would be taken for the spells a character knows). ``expansions`` is the rule ``level.spell_expansions`` as :func:`trioforge.rules.spell_expansions` gives it
        (a ``SpellExpansions``, or None for rules that hold none): a file whose record of expansions is not the rule's value is refused as one of another learn limit is, because it counts the spells of
        other expansions; a caller that gives none asks nothing of the record (a test of something else)."""
        document = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(document, dict) or not isinstance(document.get("spells"), list) or type(document.get("cap")) is not int:
            raise ValueError(f"{Path(path).name} is not a derived spell file for the effects layer")
        if document["cap"] != learn_cap:
            raise ValueError(
                f"{Path(path).name} was derived for the spells learned at level {document['cap']} or below, but the learn limit of the rules is {learn_cap}: derive it again (python -m trioforge.effects.derive) "
                "or give the rules the learn limit the file was made for"
            )
        if expansions is not _NOT_ASKED:
            wanted = None if expansions is None else expansions.value()
            if document.get("expansions") != wanted:
                raise ValueError(
                    f"{Path(path).name} was derived for the expansions {document.get('expansions')!r}, but the rules say {wanted!r} (level.spell_expansions): derive it again (python -m trioforge.effects.derive) "
                    "or give the rules the expansions the file was made for"
                )
        inputs = (document.get("provenance") or {}).get("inputs") or [{}]
        names = document.get("catalog_names")
        if names is not None and (not isinstance(names, list) or not all(isinstance(name, str) for name in names)):
            raise ValueError(f"{Path(path).name} is not a derived spell file for the effects layer (catalog_names is a list of effect names)")
        return cls(document["spells"], document["cap"], inputs[0].get("sha256"), names)

    def check_names(self, names: Iterable[str]) -> None:
        """Refuse a catalog that names an effect this file was not derived for (``ValueError``, naming them and the command that derives the file again).

        A spell is kept by name only when an item of the catalog called it by that name, so an effect that the catalog got after the file was made has no spell here, counts 0 as a
        proc and says nothing. A name fewer than the file was derived for is no harm. A file made before the record (``derived_for`` None) says nothing of its names, so nothing can be
        refused for it: the guard starts with the next derive of the file, which writes the record."""
        wanted = set(names)
        if self.derived_for is None:
            return
        missing = sorted(wanted - self.derived_for)
        if missing:
            shown = ", ".join(missing[:5]) + (f" and {len(missing) - 5} more" if len(missing) > 5 else "")
            raise ValueError(
                f"the catalog names {len(missing)} effect names that effect-spells.json was not derived for ({shown}): derive it again (python -m trioforge.effects.derive)"
            )

    def check_learn_cap(self, j: Judgment) -> None:
        """Refuse a judgment whose learn limit is not the one this book was made for (``ValueError``): the class spells of the book are the spells learned at its own limit, and a judgment that counts the spells of another
        would read them as what a character knows. :meth:`load` makes the same check for the file; this is for a book made by hand."""
        if self.learn_cap != j.learn_cap:
            raise ValueError(f"the spell book holds the spells learned at level {self.learn_cap} or below, but the judgment's learn limit is {j.learn_cap}")

    def class_spells(self, cast_level: int) -> list[dict[str, Any]]:
        """Every spell some class learns at the learn limit of the file or below, as records for a caster of ``cast_level`` (one set of records for each cast level, kept)."""
        if cast_level not in self._class_spells:
            self._class_spells[cast_level] = [
                spell_from_row(row, cast_level) for row in self.rows if row["lv"] and min(row["lv"].values()) <= self.learn_cap
            ]
        return self._class_spells[cast_level]


# ---- the category of a spell -------------------------------------------------------------------------------------------


def _value(effect: dict[str, Any]) -> float:
    value = effect.get("value")
    return effect["base"] if value is None else value


def _is_instant(spell: dict[str, Any]) -> bool:
    return spell["duration_ticks"] == 0 and not spell["permanent"]


def _over_time(per_tick: float, spell: dict[str, Any]) -> tuple[float, str]:
    """Total over the spell's duration (a permanent spell keeps its per-tick number)."""
    if spell["permanent"] or not spell["duration_ticks"]:
        return per_tick, "hp_per_tick"
    return per_tick * spell["duration_ticks"], "hp_total"


def classify_spell(spell: dict[str, Any], j: Judgment) -> dict[str, Any]:
    """The category of a spell from its effect ids, with its magnitude and unit (judgment: the priority order).

    A spell on its caster that spends hit points to give mana (Cannibalize) is ``mana``, not ``damage``. A dispel's magnitude is the number of buffs it strips."""
    effects = [e for e in spell["effects"] if e["spa"] not in LIMIT_SPA and e["spa"] not in STACKING_SPA and e["spa"] != 254]
    spas = {e["spa"] for e in effects}
    beneficial = spell["beneficial"] in (1, 2)
    instant = _is_instant(spell)

    def first(*ids: int) -> dict[str, Any] | None:
        return next((e for e in effects if e["spa"] in ids), None)

    def out(category: str, magnitude: float | None = None, unit: str | None = None, **parts: Any) -> dict[str, Any]:
        return {"category": category, "magnitude": magnitude, "unit": unit, **parts}

    if 81 in spas:
        return out("resurrect", abs(_value(first(81))), "exp_pct")
    if spas & {26, 83, 88, 104, 145}:
        return out("teleport")
    if spas & {33, 71, 152}:
        return out("summon_pet")
    if 32 in spas:
        return out("summon_item")
    hp = [e for e in effects if e["spa"] in (0, 79, 100)]
    if not instant and spas & {1, 2, 4, 5, 6, 7, 8, 9, 69, 55, 59, 46, 47, 48, 49, 50}:
        hp = [e for e in hp if e["spa"] != 79]  # a lasting buff that also adds current HP (max HP plus HP) is a buff
    if hp:
        # A spell is sized by its whole, not by its larger single number: the one-time parts (an instant spell's, and SPA 79, a one-time change even inside a lasting spell: a rune plus a heal, a
        # direct hit plus a poison) and each lasting part for every tick (:func:`_over_time`, which also says the unit: a total over the duration, or the number of one tick for a permanent spell).
        # The parts of one sign add up; the sign is the one with the larger whole (a tie goes to the sign of the first part), and the parts of the other sign are another effect, not netted off.
        # The category is the damage or heal of one time when no part of the sign lasts, and the damage or heal over time when one does. The magnitude is the whole and its unit the lasting
        # part's, but the two parts are also kept apart (``once``, ``lasting``: what the valuation of a proc reads, :mod:`trioforge.effects.value`): a direct hit is worth the rate and a poison is
        # held to one copy up. A permanent spell keeps its number of each tick as its magnitude (unit hp_per_tick) and never adds its one-time number to it.
        once = {1: 0, -1: 0}  # (whole numbers stay whole: a spell of one effect gives the number it gave, in the type it gave it, and so the bytes of the files)
        ticks = {1: 0, -1: 0}
        for e in hp:
            v = _value(e)
            if v != 0:
                (once if instant or e["spa"] == 79 else ticks)[1 if v > 0 else -1] += abs(v)
        lasting_of = {sign: _over_time(ticks[sign], spell) for sign in (1, -1)}  # (the lasting part of each sign: its number, and its unit)
        wholes = {sign: once[sign] + lasting_of[sign][0] for sign in (1, -1)}
        lead = next((1 if _value(e) > 0 else -1 for e in hp if _value(e) != 0), 0)
        if lead != 0:
            sign = lead if wholes[lead] >= wholes[-lead] else -lead
            lasting_number, lasting_unit = lasting_of[sign]
            has_lasting = ticks[sign] != 0
            parts = {"once": once[sign], "lasting": lasting_number if has_lasting else 0}
            # the kind of a mixed spell follows its larger part: over time when the lasting total is more than the one-time total (a permanent spell has no end to its total: it is over time), a tie is the one-time kind
            lasting = has_lasting and (lasting_unit == "hp_per_tick" or lasting_number > once[sign])
            if not has_lasting:
                magnitude, unit = once[sign], "hp"
            elif lasting_unit == "hp_per_tick":
                magnitude, unit = lasting_number, lasting_unit  # (a number of each tick is no number to add a one-time number to)
            else:
                magnitude, unit = wholes[sign], lasting_unit
            mana = first(15)
            if sign < 0 and spell["target"] == SELF and mana is not None and _value(mana) > 0:
                return out("mana", abs(_value(mana)), "mana")  # hit points spent for mana: the gain is mana
            if sign < 0:
                if spell["target"] == 13:
                    return out("lifetap", magnitude, unit, **parts)
                return out("dot", magnitude, unit, **parts) if lasting else out("damage", magnitude, unit, **parts)
            return out("heal_over_time", magnitude, unit, **parts) if lasting else out("heal", magnitude, unit, **parts)
    if 192 in spas:
        return out("hate", abs(_value(first(192))), "hate")
    e = first(11)
    if e:
        b = _value(e)
        return out("haste" if (b > 100 and beneficial) else "slow", abs(b - 100), "pct")
    e = first(3)
    if e:
        b = _value(e)
        return out("run_speed" if b > 0 else "snare", abs(b), "pct")
    if 57 in spas:
        return out("levitate")
    if spas & {12, 28, 29}:
        return out("invisibility")
    if 13 in spas:
        return out("see_invisible")
    if spas & {65, 66}:
        return out("vision")
    if 14 in spas:
        return out("water_breathing")
    if spas & {21, 31, 22, 23, 99, 20, 18, 64, 30}:
        return out("crowd_control")
    if 27 in spas:
        return out("dispel", sum(1 for e in effects if e["spa"] == 27), "buffs")
    if 113 in spas:
        return out("mount")
    if 74 in spas:
        return out("feign_death")
    if 25 in spas:
        return out("bind")
    e = first(15)
    if e:
        v = _value(e)
        return out("mana" if v > 0 else "debuff", abs(v), "mana")
    if 97 in spas and beneficial:
        return out("buff_stats", abs(_value(first(97))), "maxMana")
    if spas & {35, 36} and beneficial:
        return out("cure")
    if 58 in spas:
        return out("illusion")
    if spas & {227, 220, 226}:
        e = first(220)
        return out("melee_skill", abs(_value(e)) if e else None, "skill_dmg")
    if spas & {55, 59, 40}:
        return out("buff_protection")
    stat = spas & {1, 2, 4, 5, 6, 7, 8, 9, 69, 189}
    res = spas & {46, 47, 48, 49, 50, 111}
    if stat:
        total = sum(abs(_value(e)) for e in effects if e["spa"] in stat)
        return out("buff_stats" if beneficial else "debuff", total, "stat_points")
    if res:
        total = sum(abs(_value(e)) for e in effects if e["spa"] in res)
        return out("buff_resist" if beneficial else "debuff", total, "resist_points")
    if spas & {85, 323, 367}:
        return out("proc_buff")
    if spas & {35, 36, 120}:
        return out("debuff")
    if spas & j.one_off_spas:
        return out("utility_other")
    return out("other")


# ---- focus -----------------------------------------------------------------------------------------------------------


def classify_focus(spell: dict[str, Any]) -> dict[str, Any] | None:
    """Focus data of a spell, or ``None`` when it has no focus effect id. The limits are collected from the limit effect ids."""
    kinds = [e for e in spell["effects"] if e["spa"] in FOCUS_KINDS]
    if not kinds:
        return None
    e = kinds[0]
    lim: dict[str, Any] = {
        "max_level": None, "level_penalty": None, "min_level": None, "resist": {"include": [], "exclude": []},
        "target": {"include": [], "exclude": []}, "effect": {"include": [], "exclude": []}, "spell_type": None,
        "spell_ids": {"include": [], "exclude": []}, "min_duration": None, "instant": None, "min_cast_ms": None, "combat": None,
        "skill": None,
    }  # fmt: skip

    def split(key: str, base: int) -> None:
        (lim[key]["exclude"] if base < 0 else lim[key]["include"]).append(abs(base))

    for x in spell["effects"]:
        s, b = x["spa"], x["base"]
        if s == 134:
            lim["max_level"], lim["level_penalty"] = b, x["limit"]
        elif s == 142:
            lim["min_level"] = b
        elif s == 135:
            split("resist", b)
        elif s == 136:
            split("target", b)
        elif s == 137:
            split("effect", b)
        elif s == 138:
            lim["spell_type"] = b
        elif s == 139:
            split("spell_ids", b)
        elif s == 140:
            lim["min_duration"] = b
        elif s == 141:
            lim["instant"] = b
        elif s == 143:
            lim["min_cast_ms"] = b
        elif s == 311:
            lim["combat"] = b
        elif s == 414:
            lim["skill"] = b
    lo = e["base"]
    hi = e["limit"] if e["limit"] else e["base"]
    return {"kind": FOCUS_KINDS[e["spa"]], "spa": e["spa"], "min_pct": lo, "max_pct": hi, "limits": lim}


def focus_weight(lim: dict[str, Any], spell: dict[str, Any], level: int) -> float:
    """How much of a focus a spell cast at class level ``level`` gets: 0 when a limit rules the spell out, else 1 minus the loss for a level above the focus's maximum.

    The loss is the limit's percent for each level above the maximum, ``max(0, 1 - percent x (level - maximum))``: Spell Haste II (spells to level 44, 5 percent a
    level) gives a level-49 spell 75 percent. A maximum level with no percent rules every higher spell out. EQEmu rules, not verified in EQL."""
    factor = 1.0
    if lim["max_level"] is not None and level > lim["max_level"]:
        percent = lim["level_penalty"] or 0
        if percent <= 0:
            return 0.0
        factor = max(0.0, 1 - percent / 100 * (level - lim["max_level"]))
        if factor <= 0:
            return 0.0
    if lim["min_level"] is not None and level < lim["min_level"]:
        return 0.0
    if lim["skill"] is not None and spell.get("skill") != lim["skill"]:
        return 0.0  # an instrument focus covers the songs of its own instrument skill and no other spell
    for key, value in (("resist", spell["resist"]), ("target", spell["target"])):
        inc, exc = lim[key]["include"], lim[key]["exclude"]
        if value in exc or (inc and value not in inc):
            return 0.0
    spas = {e["spa"] for e in spell["effects"]}
    inc, exc = lim["effect"]["include"], lim["effect"]["exclude"]
    if spas & set(exc) or (inc and not spas & set(inc)):
        return 0.0
    inc, exc = lim["spell_ids"]["include"], lim["spell_ids"]["exclude"]
    if spell["id"] in exc or (inc and spell["id"] not in inc):
        return 0.0
    beneficial = spell["beneficial"] in (1, 2)
    if lim["spell_type"] == 0 and beneficial:
        return 0.0
    if lim["spell_type"] == 1 and not beneficial:
        return 0.0
    ticks = 10**6 if spell["permanent"] else spell["duration_ticks"]
    if lim["min_duration"] is not None and ticks < lim["min_duration"]:
        return 0.0
    instant = _is_instant(spell)
    if lim["instant"] == 1 and not instant:
        return 0.0
    if lim["instant"] == 0 and instant:
        return 0.0
    if lim["min_cast_ms"] is not None and spell["cast_ms"] < lim["min_cast_ms"]:
        return 0.0
    return factor


def focus_applies(lim: dict[str, Any], spell: dict[str, Any], level: int) -> bool:
    """Whether a focus touches a spell at all (its weight is above 0)."""
    return focus_weight(lim, spell, level) > 0


def focus_type(focus: dict[str, Any]) -> str:
    """The stacking type of a focus: its effect id. Pet-power foci are told apart by element and instrument modifiers by skill (they have separate limits, so
    one cannot replace another) - judgment."""
    kind = str(focus["spa"])
    if focus["kind"] == "pet_power":
        kind += ":" + ",".join(map(str, focus["limits"]["resist"]["include"]))
    elif focus["kind"] == "instrument_mod":
        kind += ":" + str(focus["limits"]["skill"])
    return kind


_TARGET = {2: "area", 4: "area around you", 8: "area", 13: "life tap", 17: "area", 18: "area"}
_SCHOOL = {1: "magic", 2: "fire", 3: "cold", 4: "poison", 5: "disease"}
_EFFECT = {0: "a hit-point effect", 33: "a pet summon", 71: "an animate dead", 32: "an item summon"}


def limit_text(focus: dict[str, Any]) -> str:
    """The limits of a focus in plain words ("detrimental, instant spells of single targets, up to spell level 44 (weaker above)")."""
    lim = focus["limits"]
    parts: list[str] = []
    if lim["spell_type"] == 0:
        parts.append("detrimental")
    elif lim["spell_type"] == 1:
        parts.append("beneficial")
    if lim["instant"] == 1:
        parts.append("instant")
    elif lim["instant"] == 0:
        parts.append("lasting")
    text = ", ".join(parts + ["spells"]) if parts else "all spells"
    if len(parts) == 2:
        text = f"{parts[0]} and {parts[1]} spells"
    extra: list[str] = []
    if lim["min_duration"] is not None:
        extra.append(f"lasting at least {lim['min_duration'] * 6} s")
    if lim["min_cast_ms"] is not None:
        extra.append(f"with a cast time of {lim['min_cast_ms'] / 1000:g} s or more")
    if lim["effect"]["include"]:
        extra.append("with " + " or ".join(_EFFECT.get(x, f"effect {x}") for x in lim["effect"]["include"]))
    if lim["effect"]["exclude"]:
        extra.append("without " + " or ".join(_EFFECT.get(x, f"effect {x}") for x in lim["effect"]["exclude"]))
    if lim["target"]["exclude"]:
        extra.append("not " + " or ".join(sorted({_TARGET.get(x, f"target {x}") for x in lim["target"]["exclude"]})))
    if lim["target"]["include"]:
        extra.append("only " + " or ".join(sorted({_TARGET.get(x, f"target {x}") for x in lim["target"]["include"]})))
    if lim["resist"]["include"]:
        extra.append("of " + " or ".join(_SCHOOL.get(x, f"school {x}") for x in lim["resist"]["include"]))
    if lim["spell_ids"]["exclude"] or lim["spell_ids"]["include"]:
        extra.append("some spells excepted" if lim["spell_ids"]["exclude"] else "named spells only")
    if lim["min_level"] is not None:
        extra.append(f"from spell level {lim['min_level']}")
    if lim["max_level"] is not None:
        extra.append(f"up to spell level {lim['max_level']}" + (" (weaker above)" if lim["level_penalty"] else ""))
    return " ".join([text, ", ".join(extra)]).strip() if extra else text


# ---- choosing among spells of one name -----------------------------------------------------------------------------------


def _max_hp(spell: dict[str, Any]) -> float:
    return max((abs(_value(e)) for e in spell["effects"] if e["spa"] in (0, 79, 100)), default=0)


def _signature(spell: dict[str, Any]) -> tuple[Any, ...]:
    return tuple((e["spa"], e["base"], e["limit"], e["formula"], e["max"]) for e in spell["effects"])


def pick_pool(spells: list[dict[str, Any]], kind: str) -> list[dict[str, Any]]:
    """The same-named spells that :func:`pick_spell` chooses among, by id: those of the type that fits the effect kind (a proc is an offensive spell, a worn effect a
    permanent one), else all of them. Sanity: NPC-scale damage (over 20,000) and ids from 20,000 up are not trusted for the proc preference."""
    ordered = sorted(spells, key=lambda x: x["id"])
    if kind == "proc":
        detrimental = [x for x in ordered if x["beneficial"] == 0 and x["id"] < 20000 and _max_hp(x) <= 20000]
        return detrimental or ordered
    if kind == "worn":
        permanent = [x for x in ordered if x["permanent"] or x["duration_ticks"] >= 3000]
        return permanent or ordered
    return ordered


def pick_spell(spells: list[dict[str, Any]], kind: str) -> tuple[dict[str, Any], bool]:
    """Choose among same-named spells: the lowest id (the classic spell) of :func:`pick_pool`. Returns ``(spell, ambiguous)``: whether the same-named spells differ."""
    ordered = sorted(spells, key=lambda x: x["id"])
    return pick_pool(spells, kind)[0], len({_signature(x) for x in ordered}) > 1


# ---- what a class casts --------------------------------------------------------------------------------------------------


def has_haste_buff(spells: list[dict[str, Any]], cls: str, j: Judgment) -> bool:
    """Does the class have a haste buff for a player (at least ``min_pct`` percent, not pet-only) learned up to the learn limit?"""
    for spell in spells:
        level = spell["levels"].get(cls)
        if level is None or not 0 < level <= j.learn_cap or spell["target"] == 14 or spell["beneficial"] not in (1, 2):
            continue
        c = classify_spell(spell, j)
        if c["category"] == "haste" and (c["magnitude"] or 0) >= j.haste_min_pct:
            return True
    return False


def class_profile(spells: list[dict[str, Any]], cls: str, j: Judgment) -> dict[str, Any]:
    """Counts of what ``cls`` has learned up to the learn limit, by category (all levels and the late ones)."""
    by: Counter[str] = Counter()
    by_late: Counter[str] = Counter()
    for spell in spells:
        level = spell["levels"].get(cls)
        if level is None or not 0 < level <= j.learn_cap:
            continue
        category = classify_spell(spell, j)["category"]
        by[category] += 1
        if level >= j.late:
            by_late[category] += 1
    return {
        "total": sum(by.values()), "by_category": dict(by), "late_total": sum(by_late.values()), "late_by_category": dict(by_late),
    }  # fmt: skip


_NUMBER_SUFFIX = re.compile(r" \d+$")


def strip_number(family: str) -> str:
    """``"Wind Resonance 14"`` -> ``"Wind Resonance"``: the number of an instrument modifier is its size, not a tier."""
    return _NUMBER_SUFFIX.sub("", family)
