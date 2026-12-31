"""The capabilities file held to the repository's own copies of the game client's tables (``derived/client/``): every spell a cell names, every skill cap, and what the file says a class lacks.

Every cell that names a spell is held to the client's row of that spell, in all of these (a cell the data cannot confirm in all of them is a fault, and does not belong in the file):

* **the spell exists** with that class level: by its name where the data holds the name (``spells-l55.json`` and ``effect-spells.json``, joined by the spell's number; a name the data knows at another class
  or level is a fault), and otherwise, since ``effect-spells.json`` keeps a name only where an item of the wiki calls the spell by it, as an unnamed spell that the class learns at that very level;
* **the effect that makes the capability** is on that spell (the effect ids are written out here), and **the cell's number is the spell's number** at level 55 by the repository's own formula;
* **the target type allows what the cell claims**: a spell that works on others is not one for its caster only and a spell for its caster only is marked ``self_only``; a spell for a group is for a
  group; a spell that can land on the caster is what makes a capability "for itself"; a spell for the caster's pet is no capability but a pet's;
* **the restricted-target rule** (``effects.restricted_targets`` of the rules: animals, undead, summoned creatures): a cell whose spell works only on such a creature says so in ``only``, and a cell
  that says so has such a spell.

The checks apply to every row that has the effect at that class level, so an ambiguous cell (an unnamed spell beside a pet's version of it) is refused as well.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from trioforge import capabilities as caps_module
from trioforge import rules as rules_module
from trioforge.capabilities import load
from trioforge.classes import CLASS_CODES
from trioforge.effects import spells as effect_spells
from trioforge.model import buffs as buff_model
from trioforge.sources import client_spells

REPO = Path(__file__).resolve().parents[2]
CLIENT = REPO / "derived" / "client"
SELF_TARGET, PET_TARGET, CORPSE_TARGET = 6, 14, 15
GROUP_TARGETS = {2, 3, 4, 36, 39, 40, 41, 43}
SINGLE_FRIEND_TARGETS = {1, 5, 44, 46, 51}
#: the target types of a spell that can land on its caster, and of one that can land on someone else: the model's own (``model/buffs.py``)
CAN_LAND_ON_CASTER = buff_model.SELF_TARGETS
CAN_LAND_ON_OTHERS = buff_model.OTHER_TARGETS
#: what the client's target type of a spell that works only on some creatures is called in the words of a cell (the target types are the rules' own: ``effects.restricted_targets``)
RESTRICTED_WORDS = {9: "animals", 10: "undead", 11: "summoned creatures"}


@pytest.fixture(scope="module")
def caps():
    return load()


@pytest.fixture(scope="module")
def rows():
    """Every spell of the client's text that a class learns up to level 55, as ``effects.spells`` reads it, with its numbers worked out for a caster of level 55."""
    book = effect_spells.SpellBook.load(CLIENT / "effect-spells.json", learn_cap=55)
    return [effect_spells.spell_from_row(row, 55) for row in book.rows]


@pytest.fixture(scope="module")
def buffs():
    """The client's beneficial spells that last, as the one reader of the per-level file gives them (named, with the class levels)."""
    return client_spells.known_spells(CLIENT, rules_module.load(), 55)["spells"]


class Client:
    """The client's class spells as the repository holds them, by number, with the names that ``spells-l55.json`` and ``effect-spells.json`` give and the unnamed ones by class and level."""

    def __init__(self, rows, buffs):
        self.by_id = {spell["id"]: spell for spell in rows}
        self.named: dict[tuple[str, str, int], set[int]] = {}
        self.unnamed: dict[tuple[str, int], set[int]] = {}
        self.names: set[str] = set()
        for spell in rows:
            for code, level in spell["levels"].items():
                if spell["name"]:
                    self.named.setdefault((code, spell["name"], level), set()).add(spell["id"])
                    self.names.add(spell["name"])
                else:
                    self.unnamed.setdefault((code, level), set()).add(spell["id"])
        for spell in buffs:
            assert spell["id"] in self.by_id, f"the buff file has spell {spell['id']}, which effect-spells.json has not"
            for code, level in spell["classes"].items():
                self.named.setdefault((code, spell["name"], level), set()).add(spell["id"])
                self.names.add(spell["name"])

    def candidates(self, code, name, level):
        """The numbers of the spells that a cell's evidence may be: those of that name at that class level; for a name the data does not hold, the unnamed spells of that class level; (None, [])
        for a name the data knows at another class or level."""
        found = self.named.get((code, name, level))
        if found:
            return "by name", sorted(found)
        if name in self.names:
            return None, []
        return "by what the spell does", sorted(self.unnamed.get((code, level), ()))


@pytest.fixture(scope="module")
def client(rows, buffs):
    return Client(rows, buffs)


@pytest.fixture(scope="module")
def skills():
    document = json.loads((CLIENT / "skillcaps.json").read_text(encoding="utf-8"))
    table: dict[tuple[int, int], dict[int, int]] = {}
    for row in document["rows"]:
        table.setdefault((row["class"], row["skill"]), {})[row["level"]] = row["cap"]
    return document["skill_names"], table


def values(spell, *spas):
    return [effect["value"] for effect in spell["effects"] if effect["spa"] in spas and effect["value"] is not None]


def among(numbers, value):
    """Whether there are numbers, and the cell's own is one of them (a ``value`` of None asks for none in particular)."""
    return bool(numbers) and (value is None or value in numbers)


# What each capability is made of in the client's effect ids (SPA), for a spell learned by a class. ``value`` is the number the cell carries (None where it has none, or where it is not known).
def _heal(spell, value):
    heals = [number for number in values(spell, 0, 79) if number > 0]
    return among(heals, value) or (value is not None and sum(heals) == value)


SIGNATURE = {
    "heal_single": _heal,
    "heal_group": _heal,
    "cure_poison": lambda spell, value: any(number < 0 for number in values(spell, 36)),
    "cure_disease": lambda spell, value: any(number < 0 for number in values(spell, 35)),
    "cure_curse": lambda spell, value: any(number < 0 for number in values(spell, 116)),
    "resurrection": lambda spell, value: among(values(spell, 81), value),
    "buff_hp": lambda spell, value: among(values(spell, 69), value),
    "buff_ac": lambda spell, value: among(values(spell, 1), value),
    "buff_stats": lambda spell, value: among(values(spell, 4, 5, 6, 7, 8, 9), value),
    "buff_mana_regen_others": lambda spell, value: among(values(spell, 15), value) or (value is not None and sum(number for number in values(spell, 15) if number > 0) == value),
    "mana_self": lambda spell, value: bool(values(spell, 15)) or bool(values(spell, 0, 79)),
    "haste": lambda spell, value: among([number - 100 for number in values(spell, 11)], value),
    "damage_shield": lambda spell, value: among([abs(number) for number in values(spell, 59)], value),
    "slow": lambda spell, value: among([100 - number for number in values(spell, 11)], value),
    "debuff_resist": lambda spell, value: among([-number for number in values(spell, 46, 47, 48, 49, 50, 111)], value),
    "lifetap": lambda spell, value: spell["target"] in (13, 20),
    "stun": lambda spell, value: bool(values(spell, 21)),
    "mesmerize": lambda spell, value: bool(values(spell, 31)),
    "charm": lambda spell, value: bool(values(spell, 22)),
    "root": lambda spell, value: bool(values(spell, 99)),
    "snare": lambda spell, value: among([-number for number in values(spell, 3)], value),
    "fear": lambda spell, value: bool(values(spell, 23)),
    "lull": lambda spell, value: bool(values(spell, 18, 30, 86)),
    "pet": lambda spell, value: bool(values(spell, 33, 71, 106)),
    "invisibility": lambda spell, value: bool(values(spell, 12)),
    "invis_undead": lambda spell, value: bool(values(spell, 28)),
    "invis_animals": lambda spell, value: bool(values(spell, 29)),
    "levitate": lambda spell, value: bool(values(spell, 57)),
    "run_speed": lambda spell, value: among(values(spell, 3), value),
    "gate": lambda spell, value: bool(values(spell, 26)),
    "bind_affinity": lambda spell, value: bool(values(spell, 25)),
    "group_teleport": lambda spell, value: bool(values(spell, 83, 104, 145)),
    "evacuate": lambda spell, value: bool(values(spell, 88)),
    "feign_death": lambda spell, value: bool(values(spell, 74)),
}

# The capabilities whose "has no" can be checked against every spell the client has for the class, with the part of the effect that decides it (a spell that only works on a pet, or a slow that
# is really a haste, is not what the capability is). Where the capability has a number it is not asked: any such spell makes the class have it.
NOTHING = {
    "resurrection": lambda spell: bool(values(spell, 81)),
    "slow": lambda spell: spell["beneficial"] == 0 and any(0 < number < 100 for number in values(spell, 11)),
    "haste": lambda spell: spell["beneficial"] in (1, 2) and spell["target"] not in (PET_TARGET, 38) and any(number > 100 for number in values(spell, 11)),
    "mesmerize": lambda spell: spell["beneficial"] == 0 and bool(values(spell, 31)),
    "root": lambda spell: bool(values(spell, 99)),
    "snare": lambda spell: spell["beneficial"] == 0 and any(number < 0 for number in values(spell, 3)),
    "fear": lambda spell: spell["beneficial"] == 0 and bool(values(spell, 23)),
    "stun": lambda spell: spell["beneficial"] == 0 and bool(values(spell, 21)),
    "pet": lambda spell: bool(values(spell, 33, 71, 106)),
    "gate": lambda spell: bool(values(spell, 26)),
    "bind_affinity": lambda spell: bool(values(spell, 25)),
    "group_teleport": lambda spell: bool(values(spell, 83, 104, 145)) and spell["target"] in GROUP_TARGETS,
    "evacuate": lambda spell: bool(values(spell, 88)),
    "feign_death": lambda spell: bool(values(spell, 74)),
    "levitate": lambda spell: bool(values(spell, 57)),
    "invisibility": lambda spell: bool(values(spell, 12)),
    "invis_undead": lambda spell: bool(values(spell, 28)),
    "invis_animals": lambda spell: bool(values(spell, 29)),
    "lull": lambda spell: bool(values(spell, 18, 30, 86)),
    "debuff_resist": lambda spell: spell["beneficial"] == 0 and bool(values(spell, 46, 47, 48, 49, 50, 111)),
    "cure_poison": lambda spell: spell["target"] != PET_TARGET and any(number < 0 for number in values(spell, 36)),
    "cure_disease": lambda spell: spell["target"] != PET_TARGET and any(number < 0 for number in values(spell, 35)),
    "cure_curse": lambda spell: spell["target"] != PET_TARGET and any(number < 0 for number in values(spell, 116)),
    "buff_hp": lambda spell: bool(values(spell, 69)),
    "buff_ac": lambda spell: spell["beneficial"] in (1, 2) and spell["duration_ticks"] > 0 and spell["target"] in CAN_LAND_ON_CASTER and any(number > 0 for number in values(spell, 1)),
    "buff_stats": lambda spell: spell["beneficial"] in (1, 2) and spell["duration_ticks"] > 0 and spell["target"] in CAN_LAND_ON_CASTER and any(number > 0 for number in values(spell, 4, 5, 6, 7, 8, 9)),
    "damage_shield": lambda spell: spell["beneficial"] in (1, 2) and spell["duration_ticks"] > 0 and spell["target"] in CAN_LAND_ON_CASTER and bool(values(spell, 59)),
    "mana_self": lambda spell: spell["target"] in CAN_LAND_ON_CASTER and any(number > 0 for number in values(spell, 15)),
    "buff_mana_regen_others": lambda spell: spell["duration_ticks"] > 0 and spell["target"] in CAN_LAND_ON_OTHERS and any(number > 0 for number in values(spell, 15)),
    # (an illusion that carries a run speed, SPA 58, is a form and not a spell of speed: the client has a few for every class)
    "run_speed": lambda spell: spell["beneficial"] in (1, 2) and spell["duration_ticks"] > 0 and spell["target"] in CAN_LAND_ON_CASTER and not values(spell, 58) and any(number > 0 for number in values(spell, 3)),
    "charm": lambda spell: bool(values(spell, 22)),
    "heal_single": lambda spell: spell["duration_ticks"] == 0 and spell["target"] in SINGLE_FRIEND_TARGETS and any(number > 0 for number in values(spell, 0, 79)),
    "heal_group": lambda spell: spell["duration_ticks"] == 0 and spell["target"] in GROUP_TARGETS and any(number > 0 for number in values(spell, 0, 79)),
}


#: the capabilities whose cells say "for others" or "for itself only" by their ``self_only``: a spell that can land on someone else when it is not set, one for the caster alone when it is
OTHERS_OR_SELF = {"buff_hp", "buff_ac", "buff_stats", "haste", "damage_shield", "run_speed", "levitate", "invisibility", "invis_undead", "invis_animals", "evacuate"}
ENEMY_TARGETED = {"slow", "snare", "stun", "mesmerize", "charm", "root", "fear", "lull", "debuff_resist", "lifetap"}


def target_problem(key, cell, spell):
    """What is wrong between a cell and the target type of the spell it names, or None. ``spell`` is a row of the client's text."""
    target = spell["target"]
    word = RESTRICTED_WORDS.get(target)
    if cell.only != word:
        return f"the spell works on target type {target} ({word or 'anyone'}), and the cell says only={cell.only!r}"
    if target == PET_TARGET and key != "pet":
        return "the spell works on the caster's pet only"
    if key == "heal_single":
        ok, claim = target in SINGLE_FRIEND_TARGETS and not cell.self_only, "heals another player"
    elif key in {"heal_group", "group_teleport"}:
        ok, claim = target in GROUP_TARGETS and not cell.self_only, "works on a group"
    elif key == "evacuate":
        ok, claim = (target == SELF_TARGET) if cell.self_only else target in GROUP_TARGETS, "evacuates a group" if not cell.self_only else "evacuates the caster"
    elif key in OTHERS_OR_SELF:
        ok, claim = (target == SELF_TARGET) if cell.self_only else target in CAN_LAND_ON_OTHERS, "works on the caster only" if cell.self_only else "works on others"
    elif key == "buff_mana_regen_others":
        ok, claim = target in CAN_LAND_ON_OTHERS and not cell.self_only, "gives mana to others"
    elif key in {"mana_self", "cure_poison", "cure_disease", "cure_curse"}:
        ok, claim = target in CAN_LAND_ON_CASTER and not cell.self_only, "can land on the caster"
    elif key in ENEMY_TARGETED:
        ok, claim = target not in {SELF_TARGET, PET_TARGET, CORPSE_TARGET} and not cell.self_only, "works on an enemy"
    else:
        ok, claim = not cell.self_only or target == SELF_TARGET, "is as the cell says"
    return None if ok else f"the spell works on target type {target}, and the cell says it {claim}"


def confirm_spell_cells(caps, client):
    """Every fault of every spell cell of the file against the client's rows, and how the cells were found: [(fault, ...)], Counter.

    For a spell the data names, the rows of that name at that class level are the spell: at least one has the effect with the cell's number and every one that has it passes the check of the target.
    For a spell it does not name, the rows are the unnamed ones that the class learns at that level: as many of them as the cell names spells of that level must have the effect, with the number, and
    pass the check of the target (another spell of that level that has the effect and works on a pet, or on one creature, is not what the cell is about, but the cell may not rest on it)."""
    faults: list[str] = []
    how: Counter[str] = Counter()
    for code in CLASS_CODES:
        for key, cell in caps.cells[code].items():
            spells = [one for one in cell.evidence if one.kind == "spell"]
            for one in spells:
                where = f"{code} {key} ({one.name}, level {one.level})"
                found, ids = client.candidates(code, one.name, one.level)
                if found is None:
                    faults.append(f"{where}: the client knows the name at another class or level")
                    continue
                if not ids:
                    faults.append(f"{where}: the class learns no such spell at that level")
                    continue
                signature = SIGNATURE[key]
                hits = [number for number in ids if signature(client.by_id[number], cell.value)]
                if not hits:
                    faults.append(f"{where}: no spell the class learns at that level has the effect with the number {cell.value}")
                    continue
                problems = {number: target_problem(key, cell, client.by_id[number]) for number in hits}
                good = [number for number, problem in problems.items() if problem is None]
                if found == "by name":
                    bad = sorted({problem for problem in problems.values() if problem})
                    faults.extend(f"{where}: {problem}" for problem in bad)
                    if not bad:
                        how[found] += 1
                    continue
                wanted = sum(1 for other in spells if other.level == one.level and client.candidates(code, other.name, other.level)[0] == "by what the spell does")
                if len(good) < wanted:
                    faults.extend(f"{where}: {problem}" for problem in sorted({p for p in problems.values() if p}) or ["too few spells of that level have the effect"])
                    continue
                how[found] += 1
    return faults, how


def test_every_cell_that_names_a_spell_is_confirmed_by_the_clients_data_in_the_spell_the_effect_the_number_and_the_target(caps, client):
    faults, how = confirm_spell_cells(caps, client)
    assert faults == []
    total = sum(1 for code in CLASS_CODES for cell in caps.cells[code].values() for one in cell.evidence if one.kind == "spell")
    assert how["by name"] + how["by what the spell does"] == total
    assert how["by name"] > 100 and how["by what the spell does"] > 40  # (so the test does not pass by confirming nothing)


def test_the_check_refuses_what_it_is_for(caps, client, tmp_path):
    """Mutations of the committed file, each of which the check must find: a wrong number, a wrong flag, a spell for the pet, a spell for undead only shown as a general one."""
    document = json.loads((REPO / "rules" / "capabilities.json").read_text(encoding="utf-8"))

    def faults_of(change):
        mutated = json.loads(json.dumps(document))
        change(mutated["classes"])
        path = tmp_path / "capabilities.json"
        path.write_text(json.dumps(mutated), encoding="utf-8")
        return confirm_spell_cells(load(path), client)[0]

    assert faults_of(lambda c: c["SHM"]["cells"]["haste"].update(value=99))  # a number that is not the spell's
    assert faults_of(lambda c: c["CLR"]["cells"]["resurrection"].update(value=10))
    assert faults_of(lambda c: c["ENC"]["cells"]["haste"].update(self_only=True))  # a spell for anyone shown as for its caster
    assert faults_of(lambda c: c["PAL"]["cells"]["haste"].pop("self_only"))  # a spell for its caster alone shown as for anyone
    assert faults_of(lambda c: c["WAR"]["cells"]["heal_single"].update(has=True, value=9000, evidence=[{"spell": "Focused Will Discipline", "level": 10}]))
    assert faults_of(lambda c: c["MAG"]["cells"]["run_speed"].update(has=True, value=20, evidence=[{"spell": "Expedience", "level": 27}]))  # a spell for the pet only
    undead = {"has": True, "value": 70, "evidence": [{"spell": "Shackle of Spirit", "level": 38}]}
    assert faults_of(lambda c: c["NEC"]["cells"].update(slow=undead))  # a slow for undead only, shown as a general slow
    assert not faults_of(lambda c: c["NEC"]["cells"].update(slow={**undead, "only": "undead"}))
    assert faults_of(lambda c: c["NEC"]["cells"].update(slow={**undead, "only": "animals"}))
    assert faults_of(lambda c: c["ENC"]["cells"]["slow"].update(only="undead"))  # a general spell said to be for undead only


def test_every_spell_of_the_file_is_learned_by_the_learn_limit(caps):
    for code in CLASS_CODES:
        for key, cell in caps.cells[code].items():
            assert all(one.level <= caps.learn_limit for one in cell.evidence if one.kind == "spell"), (code, key)


def test_a_class_that_the_file_says_lacks_a_spell_has_none_of_that_kind_by_the_learn_limit(caps, rows):
    faults = []
    checked = 0
    for code in CLASS_CODES:
        for key, cell in caps.cells[code].items():
            if cell.has or key not in NOTHING:
                continue
            checked += 1
            found = [spell for spell in rows if spell["levels"].get(code, 999) <= caps.learn_limit and NOTHING[key](spell)]
            if found:
                faults.append(f"{code} {key}: the client has {[(spell['id'], spell['levels'][code]) for spell in found][:3]}")
    assert faults == []
    assert checked > 150


def test_a_capability_the_file_has_no_cell_for_is_one_the_class_learns_only_after_the_learn_limit(caps, rows):
    """A missing cell is a spell of level 51 to 55 that is the only one of its kind: the client has one, and none at or below the limit."""
    missing = [(code, key) for code in CLASS_CODES for key in caps.keys if caps.cell(code, key) is None]
    assert missing, "the file drops something: levels 51 to 55 are left out"
    for code, key in missing:
        signature = SIGNATURE.get(key)
        assert signature is not None, (code, key)
        late = [spell for spell in rows if caps.learn_limit < spell["levels"].get(code, 0) <= 55 and signature(spell, None)]
        assert late, f"{code} {key}: no spell of levels 51 to 55 explains the missing cell"


def test_a_skill_is_held_to_the_clients_cap_table(caps, skills):
    names, table = skills

    def cap_at(code, skill, level):
        got = table.get((CLASS_CODES.index(code) + 1, skill), {})
        reached = [at for at in got if at <= level]
        return got[max(reached)] if reached else 0

    def first_level(code, skill):
        got = table.get((CLASS_CODES.index(code) + 1, skill), {})
        return min((at for at, cap in got.items() if cap > 0), default=None)

    seen = 0
    for code in CLASS_CODES:
        for key, cell in caps.cells[code].items():
            for one in cell.evidence:
                if one.kind != "skill":
                    continue
                seen += 1
                assert cap_at(code, one.skill_id, caps.skill_level) == one.cap, f"{code} {key}: {one.name} is not capped at {one.cap}"
                assert (first_level(code, one.skill_id) or 999) <= caps.learn_limit, f"{code} {key}: {one.name} starts after the learn limit"
                if str(one.skill_id) in names:
                    assert names[str(one.skill_id)] == one.name
            if cell.has and any(one.kind == "skill" for one in cell.evidence):
                assert cell.value == max(one.cap for one in cell.evidence)
    assert seen > 40


def test_a_class_with_no_such_skill_has_a_zero_cap_in_the_clients_table(caps, skills):
    _, table = skills
    skill_ids = {
        "tracking": [53], "hide": [29], "sneak": [42], "pick_lock": [35], "taunt": [73], "dual_wield": [22], "double_attack": [20], "triple_attack": [76],
        "two_handed": [3, 77], "archery": [7], "backstab": [8], "songs": [41],
    }  # fmt: skip
    for code in CLASS_CODES:
        for key, ids in skill_ids.items():
            cell = caps.cell(code, key)
            if cell is None:
                continue
            caps_of = [max((cap for at, cap in table.get((CLASS_CODES.index(code) + 1, skill), {}).items() if at <= caps.skill_level), default=0) for skill in ids]
            assert cell.has == any(caps_of), f"{code} {key}"


def test_the_derived_files_this_checks_against_are_those_of_the_level_of_the_file(caps):
    document = json.loads((CLIENT / "effect-spells.json").read_text(encoding="utf-8"))
    assert document["cap"] >= caps.learn_limit
    assert caps_module.FILTERS  # (the module is the one the site reads)
