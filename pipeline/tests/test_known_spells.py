"""The spells a character knows: one function gives them, from the level's spell file and the learn limit of the rules.

A level-55 character of the first release at that level casts as a caster of 55 but knows only the spells learned at level 50 or below (``level.spell_knowledge``). The client's level-55 file holds, for each spell,
the level each class learns it at and its numbers for a caster of 55, so the known spells are that file filtered by the learn limit: exactly the spells of the level-50 file, with the values of level 55.
"""

from __future__ import annotations

import ast
import copy
import json
import re
import shutil
from pathlib import Path

import pytest

import frozen
import levels
from trioforge import rules as rules_module
from trioforge.model.buffs import own_buffs
from trioforge.sources import client_spells as cs

REPO = Path(__file__).resolve().parents[2]
PACKAGE = REPO / "pipeline" / "trioforge"
CLIENT = REPO / "derived" / "client"
TRIOS = {"CLR-DRU-SHM": ("CLR", "DRU", "SHM"), "PAL-MNK-BER": ("PAL", "MNK", "BER"), "SHD-CLR-SHM": ("SHD", "CLR", "SHM")}


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def file50():
    return read(CLIENT / "spells-l50.json")


@pytest.fixture(scope="module")
def file55():
    return read(CLIENT / "spells-l55.json")


@pytest.fixture(scope="module")
def frozen50():
    """The level-50 spell file of the frozen root: the baseline of a level-50 list made under the frozen rules (the live files are the level-55 world's, and are not read for it)."""
    return read(frozen.spells(50))


# ---- known_at: the file filtered by a learn limit ------------------------------------------------------------------------------------------------------


def test_the_level_55_file_filtered_at_50_has_the_spells_and_the_class_tables_of_the_level_50_file(file50, file55):
    known = cs.known_at(file55, 50)
    assert known["level"] == 55  # (the numbers are the level-55 file's: its own level stays, and the guard of the buffs that refuses another level's file still sees it)
    assert len(known["spells"]) == len(file50["spells"]) == 334
    by_id = {spell["id"]: spell for spell in known["spells"]}
    assert sorted(by_id) == sorted(spell["id"] for spell in file50["spells"])
    for old in file50["spells"]:
        new = by_id[old["id"]]
        assert new["classes"] == old["classes"] and new["name"] == old["name"] and new["target"] == old["target"]
        assert [(e["slot"], e["spa"], e["base"], e["formula"], e["max"]) for e in new["effects"]] == [(e["slot"], e["spa"], e["base"], e["formula"], e["max"]) for e in old["effects"]]


def test_filtering_drops_a_class_learned_above_the_limit_and_a_spell_no_class_has_left(file55):
    known = cs.known_at(file55, 50)
    assert all(0 < learned <= 50 for spell in known["spells"] for learned in spell["classes"].values())
    assert all(spell["classes"] for spell in known["spells"])
    dropped = {spell["id"] for spell in file55["spells"]} - {spell["id"] for spell in known["spells"]}
    assert len(dropped) == 419 - 334
    # a spell that two classes learn at 40 and 52 stays, with the first class only
    mixed = [spell for spell in file55["spells"] if any(l <= 50 for l in spell["classes"].values()) and any(l > 50 for l in spell["classes"].values())]
    assert mixed
    by_id = {spell["id"]: spell for spell in known["spells"]}
    for spell in mixed:
        assert by_id[spell["id"]]["classes"] == {code: learned for code, learned in spell["classes"].items() if learned <= 50}


def test_a_limit_at_or_above_the_level_of_the_file_changes_nothing_and_one_below_1_is_refused(file55):
    assert cs.known_at(file55, 55) == file55 and cs.known_at(file55, 60) == file55
    for wrong in (0, -1, 50.0, True, None):
        with pytest.raises(ValueError, match="learn limit"):
            cs.known_at(file55, wrong)


def test_the_known_spells_are_a_copy_that_the_caller_may_not_use_to_change_the_file(file55):
    before = copy.deepcopy(file55)
    cs.known_at(file55, 50)["spells"][0]["classes"].clear()
    assert file55 == before


# ---- known_spells: for a rules document ----------------------------------------------------------------------------------------------------------------


def test_the_frozen_document_knows_the_spells_of_its_own_level_and_of_a_level_asked_for(file50, file55):
    rules = frozen.rules()
    assert cs.known_spells(frozen.CLIENT, rules) == read(frozen.CLIENT / "spells-l50.json")
    # (the committed fixtures hold a stratum at level 55 on the frozen rules, which have no learn limit of their own: the whole of the level-55 file, as the code always read it)
    assert cs.known_spells(frozen.CLIENT, rules, 55) == read(frozen.CLIENT / "spells-l55.json")


def test_a_document_at_55_that_says_50_knows_the_spells_of_level_50_with_the_values_of_55(root55, file50, file55):
    """What the live document said until the spells of levels 51 to 55 were counted: the limit is a rule, and a document that holds 50 still gives the old list."""
    data = levels.data_at_55()
    next(rule for rule in data["rules"] if rule["id"] == "level.spell_knowledge")["value"] = 50
    rules = rules_module.Rules(data)
    known = cs.known_spells(root55 / "derived" / "client", rules)
    assert known == cs.known_at(file55, 50) and known["level"] == 55
    assert len(known["spells"]) == 334


def test_a_document_that_says_55_knows_the_level_55_list(root55, file55):
    data = levels.data_at_55()
    next(rule for rule in data["rules"] if rule["id"] == "level.spell_knowledge")["value"] = 55
    rules = rules_module.Rules(data)
    # (the limit leaves nothing out of the level-55 file; the rule of the expansions leaves out the class entries of the spells that the game does not have: test_spell_expansions.py)
    assert cs.known_spells(root55 / "derived" / "client", rules) == cs.known_at(file55, 55, rules_module.spell_expansions(rules))


def a_root_whose_level_55_spell_file_is_a_copy_of_the_level_50_file(folder):
    """A tables root (the live rules at level 55, the live client tables) in ``folder`` whose ``spells-l55.json`` is a byte copy of ``spells-l50.json``: the file asked for by name is the file of another level."""
    root = levels.root_at_55(folder)
    shutil.copyfile(root / "derived" / "client" / "spells-l50.json", root / "derived" / "client" / "spells-l55.json")
    return root


def test_known_spells_reads_the_file_it_asked_for_and_refuses_one_whose_own_level_is_another(tmp_path, root55, file50):
    root = a_root_whose_level_55_spell_file_is_a_copy_of_the_level_50_file(tmp_path / "copy")
    assert (root / "derived" / "client" / "spells-l55.json").read_bytes() == (root / "derived" / "client" / "spells-l50.json").read_bytes()
    with pytest.raises(ValueError, match=r"spells-l55\.json") as error:
        cs.known_spells(root / "derived" / "client", levels.rules_at_55())
    assert "55" in str(error.value) and "50" in str(error.value) and "level" in str(error.value)  # (the file, the level asked and the level found)
    with pytest.raises(ValueError, match=r"spells-l55\.json"):
        cs.known_spells(root / "derived" / "client", levels.rules_at_55(), 55)
    # the level-50 file asked for as itself is read; the true level-55 file is read as before
    assert cs.known_spells(root / "derived" / "client", frozen.rules(), 50) == file50
    assert cs.known_spells(root55 / "derived" / "client", levels.rules_at_55())["level"] == 55


def test_the_message_names_the_file_the_level_asked_and_the_level_found(tmp_path):
    root = a_root_whose_level_55_spell_file_is_a_copy_of_the_level_50_file(tmp_path / "copy")
    with pytest.raises(ValueError) as error:
        cs.known_spells(root / "derived" / "client", levels.rules_at_55())
    assert "spells-l55.json" in str(error.value) and re.search(r"asked for level 55.*holds level 50", str(error.value))


@pytest.mark.parametrize("written", ["55.0", "true", '"55"', "5.5e1", "null"])
def test_a_spell_file_whose_own_level_is_equal_to_the_level_asked_but_is_not_a_whole_number_is_refused_with_the_same_message(tmp_path, written):
    """55.0 == 55 in Python, and so is a level written 5.5e1; True == 1 would equal a level 1. The file must hold the whole number its name says."""
    root = levels.root_at_55(tmp_path / "root")
    path = root / "derived" / "client" / "spells-l55.json"
    text = path.read_text(encoding="utf-8")
    assert text.count('"level": 55') >= 1, "the file's own level is written as the test expects"
    path.write_text(text.replace('"level": 55', f'"level": {written}', 1), encoding="utf-8")
    with pytest.raises(ValueError) as error:
        cs.known_spells(root / "derived" / "client", levels.rules_at_55())
    assert "spells-l55.json" in str(error.value) and re.search(r"asked for level 55, but the file holds level", str(error.value))


@pytest.mark.parametrize("written", ["true", "1.0", "1.0e0", '"1"', "null"])
def test_a_spell_file_whose_own_level_is_true_or_equal_to_1_is_refused_when_level_1_is_asked_and_a_file_that_says_1_is_read(tmp_path, written):
    """The files above are asked at level 55, where only a number that equals 55 can pass for it. ``True == 1``, so a file that says ``true`` is the case that a level of 1 asks: it must be refused as the others are, and a file that holds the whole number 1
    is read (the control: the refusal is for what the file says, not for the level asked)."""
    client = tmp_path / "client"
    client.mkdir()
    text = (CLIENT / "spells-l55.json").read_text(encoding="utf-8")
    assert text.count('"level": 55') >= 1, "the file's own level is written as the test expects"
    (client / "spells-l1.json").write_text(text.replace('"level": 55', f'"level": {written}', 1), encoding="utf-8")
    with pytest.raises(ValueError) as error:
        cs.known_spells(client, frozen.rules(), 1)
    assert "spells-l1.json" in str(error.value) and re.search(r"asked for level 1, but the file holds level", str(error.value))
    (client / "spells-l1.json").write_text(text.replace('"level": 55', '"level": 1', 1), encoding="utf-8")
    assert cs.known_spells(client, frozen.rules(), 1)["level"] == 1


def test_the_precompute_and_the_service_refuse_a_level_55_spell_file_that_is_the_level_50_one(tmp_path):
    from trioforge.precompute import grid
    from trioforge.service.engine import Engine, Settings

    root = a_root_whose_level_55_spell_file_is_a_copy_of_the_level_50_file(tmp_path / "copy")
    with pytest.raises(ValueError, match=r"spells-l55\.json"):
        grid.load_inputs(("PAL", "MNK", "BER"), catalog_path=frozen.CATALOG, tables_root=root, procs=False)
    engine = Engine(Settings(tables_root=str(root), catalog_path=str(frozen.CATALOG)))
    asked = engine.validate({"trio": "pal-mnk-ber", "level": 55, "race": "OGR", "role": "tank", "setup": "dw", "tier": 4, "evidence": "wiki", "buffs": "own"})
    with pytest.raises(ValueError, match=r"spells-l55\.json"):
        engine._context(asked)


# ---- what a trio's own buffs are -----------------------------------------------------------------------------------------------------------------------


def value(document, name, spa):
    """The number of the effect ``spa`` of the spell called ``name`` in a spell document (the first spell of the name)."""
    spell = next(spell for spell in document["spells"] if spell["name"] == name)
    return [effect["value"] for effect in spell["effects"] if effect["spa"] == spa]


@pytest.fixture(scope="module")
def known55(file55):
    return cs.known_at(file55, 50)


@pytest.fixture(scope="module")
def live55(file55):
    """The spells a character of level 55 knows under the live rules: the whole level-55 file but for the spells of expansions that the game does not have (``level.spell_expansions``)."""
    return cs.known_at(file55, 55, rules_module.spell_expansions(levels.rules_at_55()))


def test_the_level_50_baseline_of_the_frozen_rules_is_the_frozen_roots_own_level_50_file(frozen50):
    assert frozen50["level"] == 50 and frozen.spells(50).parent == frozen.CLIENT and frozen.CLIENT != CLIENT
    assert frozen50 == read(frozen.CLIENT / "spells-l50.json")


def test_a_trios_own_buffs_at_level_55_with_a_learn_limit_of_50_are_the_level_50_list_and_with_55_they_are_the_level_55_list(known55, frozen50, live55):
    counts = {}
    for name, trio in TRIOS.items():
        at_50 = own_buffs(trio, 50, frozen50, frozen.rules())
        known = own_buffs(trio, 55, known55, levels.rules_at_55())
        full = own_buffs(trio, 55, live55, levels.rules_at_55())  # (what a kit counts at 55: the file of the level, less the spells of expansions the game lacks; the raw file gave 117, 24 and 92)
        assert [buff.id for buff in known] == [buff.id for buff in at_50]  # (the spells of level 50)
        counts[name] = (len(at_50), len(known), len(full))
        assert len(full) > len(known)
    assert counts == {"CLR-DRU-SHM": (98, 98, 113), "PAL-MNK-BER": (21, 21, 22), "SHD-CLR-SHM": (76, 76, 88)}  # (the 35 spell records of level 55 that the client of 2026-12-09 changed brought one more own buff to each of these two trios; the expansion column of the client of 2026-12-14 takes Heroic Bond and Feral Pack out of the first and Heroic Bond out of the second)


def test_the_level_50_spells_have_their_level_55_values_under_the_rule(known55, file50):
    pins = (  # (spell, effect id, the value at 50, at 55)
        ("Chloroplast", 0, 16, 18),  # hit point regeneration
        ("Skin like Rock", 69, 90, 95),  # maximum hit points
        ("Daring", 69, 115, 120),
        ("Spirit Quickening", 1, 65, 67),  # armor class
        ("Augmentation", 11, 127, 128),  # haste (the value is 100 and the haste)
        ("Symbol of Naltron", 69, 525, 525),  # (what does not move with the level does not)
        ("Swift Like the Wind", 11, 160, 160),
    )
    for name, spa, at_50, at_55 in pins:
        assert (value(file50, name, spa), value(known55, name, spa)) == ([at_50], [at_55]), name


def test_the_five_values_with_the_level_55_list_are_the_same_and_the_list_is_longer(file55, known55):
    for name, spa, value_55 in (("Chloroplast", 0, 18), ("Skin like Rock", 69, 95), ("Daring", 69, 120), ("Spirit Quickening", 1, 67), ("Augmentation", 11, 128)):
        assert value(file55, name, spa) == value(known55, name, spa) == [value_55], name
    assert len(file55["spells"]) == 419 > len(known55["spells"]) == 334


# ---- the spells learned at levels 51 to 55 -------------------------------------------------------------------------------------------------------------

#: the own buffs that a class alone gains when the spells learned at levels 51 to 55 are known (a buff counted for a class that is also in the trio of another is one buff of the trio: these are per class)
GAINED_OWN_BUFFS = {"WAR": 0, "CLR": 5, "PAL": 1, "RNG": 4, "SHD": 1, "DRU": 5, "MNK": 0, "BRD": 0, "ROG": 0, "SHM": 6, "NEC": 2, "WIZ": 2, "MAG": 3, "ENC": 3, "BST": 8, "BER": 0}


def test_the_live_document_knows_every_spell_learned_at_level_55_or_below_that_the_game_has(root55, file55):
    rules = levels.rules_at_55()
    assert rules.get("level.spell_knowledge") == 55 and rules_module.learn_limit(rules) == 55
    known = cs.known_spells(root55 / "derived" / "client", rules)
    assert known == cs.known_at(file55, 55, rules_module.spell_expansions(rules)) and len(known["spells"]) == 386 < len(file55["spells"]) == 419  # (the whole level-55 file but for the 33 spells that no class learns in the game: the rule of the expansions, with the numbers of a caster of 55; 18 spells until the client of 2026-12-14, whose expansion column takes 15 more out)
    assert any(learned > 50 for spell in known["spells"] for learned in spell["classes"].values())


def test_the_spells_of_levels_51_to_55_add_own_buffs_to_eleven_classes_and_none_to_the_other_five(known55, live55):
    rules = levels.rules_at_55()
    for code, count in GAINED_OWN_BUFFS.items():
        before = {buff.id for buff in own_buffs((code,), 55, known55, rules)}
        after = {buff.id for buff in own_buffs((code,), 55, live55, rules)}  # (the spells a kit counts: the raw file of level 55 gave 54 in all, with fourteen buffs of expansions that the game lacks)
        assert before <= after and len(after - before) == count, code
    assert sum(GAINED_OWN_BUFFS.values()) == 40 and sum(1 for count in GAINED_OWN_BUFFS.values() if count == 0) == 5


def test_what_five_classes_learn_at_levels_51_to_55_is_no_own_buff_and_the_reason_is_in_the_code(file55):
    """What these five classes learn at 51 to 55 and the level-55 file holds (it drops the instants and the harmful casts) is disciplines and songs or effects of a few ticks, and ``exclusion_reason`` refuses each with the reason that says it. The
    rest (an aura whose effect is another spell, a taunt, a snare, a summoned weapon) is not in the file; ``test_effects_files.py`` holds the whole table against the client text."""
    from trioforge.model.buffs import exclusion_reason

    minutes = levels.rules_at_55().get("buffs.min_duration_minutes", 55)
    for code in ("WAR", "MNK", "ROG", "BER", "BRD"):
        learned = [spell for spell in file55["spells"] if 50 < spell["classes"].get(code, 0) <= 55]
        assert learned, code
        reasons = {exclusion_reason(spell, (code,), 55, minutes) for spell in learned}
        assert reasons <= {"discipline", "duration"}, (code, reasons)
    cantata = next(spell for spell in file55["spells"] if spell["name"] == "Cantata of Replenishment")
    assert cantata["classes"] == {"BRD": 55} and exclusion_reason(cantata, ("BRD",), 55, minutes) == "duration"  # (it gives endurance regeneration, and lasts 2 ticks)


def test_the_enchanter_and_raid_presets_follow_the_learn_limit_through_the_known_spells(root55, known55):
    """The "Enchanter in group" haste line and the "Full raid" set stand for casters of level 55, who know what the rules say they know, as they followed the limit when it was 50: under the live limit (55) the Enchanter line is the
    haste learned at 53 and the raid set holds the buffs of levels 51 to 55; under a document that says 50 they are what they were. The 13 common group buffs are the same under both."""
    from trioforge.model.buffs import enchanter_preset, group_preset, raid_preset

    rules = levels.rules_at_55()
    live = cs.known_spells(root55 / "derived" / "client", rules)
    for spells, haste, raid in ((known55, ("Swift Like the Wind", 60), 113), (live, ("Aanya's Quickening", 64), 130)):
        (line,) = enchanter_preset(spells, 55, rules=rules)
        assert (line.name, line.haste) == haste
        assert len(raid_preset(spells, 55, rules=rules)) == raid
    assert [(buff.name, buff.vec) for buff in group_preset(known55, level=55)] == [(buff.name, buff.vec) for buff in group_preset(live, level=55)]
    assert {buff.id for buff in raid_preset(known55, 55, rules=rules)} < {buff.id for buff in raid_preset(live, 55, rules=rules)}  # (the raid set at 55 holds every buff it held at 50, and 17 more)


def own_buff_names(trio, root):
    """The names of the buffs the precompute chooses a kit's own buffs among, for ``trio``: the context of a run on ``root`` (the live files at level 55), the set the kit is made with."""
    from trioforge.precompute import grid

    config = grid.load_inputs(trio, catalog_path=frozen.CATALOG, tables_root=root, procs=False)[0]
    chosen = grid.Context(config, ("own",)).buffsets["own"]
    return {buff.name for buff in (*chosen.always_on, *chosen.optional)}


def test_a_clerics_own_buffs_hold_yaulp_iv_and_a_druids_and_a_shamans_hold_regrowth(root55, known55, file55):
    rules = levels.rules_at_55()
    for trio, name in ((("WAR", "CLR", "PAL"), "Yaulp IV"), (("DRU", "WAR", "MNK"), "Regrowth"), (("SHM", "WAR", "MNK"), "Regrowth")):
        assert name not in {buff.name for buff in own_buffs(trio, 55, known55, rules)}  # (the spells of level 50 or below)
        assert name in own_buff_names(trio, root55), trio  # (the spells of the live rules: Yaulp IV is learned at 53, Regrowth at 54 and 52)
    yaulp = next(spell for spell in file55["spells"] if spell["name"] == "Yaulp IV")
    assert yaulp["classes"] == {"CLR": 53} and yaulp["permanent"] is True


# ---- one function: every reader of a level's spell file goes through it --------------------------------------------------------------------------------


#: where the name of a per-level spell file is written in the package and nothing is read from it by name: ``(file, function)`` and why. The tool that makes the files from the client's text writes them, and is named by file.
NAMES_ONLY = {
    ("precompute/grid.py", "load_inputs"): "the file whose known spells the run reads is hashed into the fingerprint by its name",
    ("service/engine.py", "spells_file"): "the name of the file under the tables root, for the hash of the files the engine covers",
}
FILE_MAKERS = {"sources/client_spells.py": "makes the files from the client's text: it writes them, and the one function reads them"}


def test_no_reader_of_a_per_level_spell_file_is_left_but_the_one_function_and_the_tool_that_makes_the_files():
    """A scan of the package for a string that names a per-level spell file (``spells-l`` and a level) outside the one function: a reader that does not go through it would read the whole of the file again, at a
    level whose knowledge the rules limit. The places that only name a file (to hash it) are listed above, each with its function."""
    found = set()
    for path in sorted(PACKAGE.rglob("*.py")):
        relative = path.relative_to(PACKAGE).as_posix()
        if "static" in path.parts or relative in FILE_MAKERS:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        docstrings = {id(node.body[0].value) for node in ast.walk(tree) if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)}
        owner = {}
        for function in ast.walk(tree):
            if isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for node in ast.walk(function):
                    owner[id(node)] = function.name
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and "spells-l" in node.value and id(node) not in docstrings:
                found.add((relative, owner.get(id(node), "<module>")))
    assert sorted(found - set(NAMES_ONLY)) == []
    assert sorted(set(NAMES_ONLY) - found) == []  # (a name that is no longer there is a line to delete above)


def test_the_one_function_is_the_one_the_precompute_and_every_other_reader_call():
    callers = {}
    for path in sorted(PACKAGE.rglob("*.py")):
        if "static" in path.parts:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and ((isinstance(node.func, ast.Attribute) and node.func.attr == "known_spells") or (isinstance(node.func, ast.Name) and node.func.id == "known_spells")):
                callers.setdefault(path.relative_to(PACKAGE).as_posix(), []).append(node.lineno)
    assert sorted(callers) == [
        "bench.py", "checks/exchange.py", "checks/kits.py", "export/browser.py", "export/fixture_cases.py", "precompute/grid.py",
    ]


# ---- the precompute, the service, the bundle and a kit check give the same buffs for the same trio ------------------------------------------------------


def test_the_precompute_the_service_the_bundle_and_a_kit_check_give_the_same_own_buffs_for_the_same_trio(root55, tmp_path):
    """At level 55 with a learn limit of 50, four readers of the spell file make the own buff set of one trio, each through the one function: they hold the same buffs (always on and optional) in the same order."""
    import mixed_worlds  # (the helper that goes through every entry)
    from trioforge.checks.exchange import ExchangeRates
    from trioforge.checks.kits import Context
    from trioforge.checks.results import Results
    from trioforge.export import browser
    from trioforge.precompute import grid
    from trioforge.service.engine import Engine, Settings
    import kits_fixture

    trio = ("PAL", "MNK", "BER")
    slug = "pal-mnk-ber"

    def listed(buffset):
        return [sorted(buff.id for buff in buffset.always_on), sorted(buff.id for buff in buffset.optional)]

    config, _ = grid.load_inputs(trio, catalog_path=frozen.CATALOG, tables_root=root55, procs=False)
    from_the_precompute = listed(grid.Context(config).buffsets["own"])

    engine = Engine(Settings(tables_root=str(root55), catalog_path=str(frozen.CATALOG)))
    asked = engine.validate({"trio": slug, "level": 55, "race": "OGR", "role": "tank", "setup": "dw", "tier": 4, "evidence": "wiki", "buffs": "own"})
    from_the_service = listed(engine._context(asked).buffsets["own"])

    out = tmp_path / "bundles"
    assert browser.main(["--root", str(root55), "--catalog", str(frozen.CATALOG), "--trio", slug, "--out", str(out)]) == 0
    written = json.loads((out / "bundles" / f"{slug}-l55.json").read_text(encoding="utf-8"))["buffs"]["own"]["set"]
    from_the_bundle = [sorted(written["always_on"]), sorted(written["optional"])]

    results = Results(kits_fixture.make_results(tmp_path / "results", kits_fixture.base_items(), {"pal-mnk-enc": [kits_fixture.row("tank", 4, {})]}, rules_version=frozen.rules().version), rules=levels.rules_at_55())
    from_the_check = listed(ExchangeRates(Context(results, root55, min_set_items=2)).buffset(trio, 55))

    assert from_the_precompute == from_the_service == from_the_bundle == from_the_check
    assert from_the_precompute[0] or from_the_precompute[1]
    assert mixed_worlds.SCENARIOS  # (the helper is the one the mixed-worlds test goes through)
