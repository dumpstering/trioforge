"""Words on the trio page that answer what players asked, built from a real precompute run of a trio with a Rogue and two spell classes.

* The Caster and Caster tank builds score no weapon damage and no haste (``roles.weapon_factor`` and the haste weight of ``roles.templates``), and a trio that is offered
  Melee damage can have it one click away: the page marks those builds (``data-nomelee`` on the radio of the build) and says so in one line by the build choice
  (``#role-note``) when the build it opens on is one of them. The page code says the same line for any build the visitor chooses (the same words, held to each other here).
* A trio with a Rogue has ``data-piercing`` on its page and the browser's data files tell which items of a file are piercing weapons (``piercing`` of a shard), so that the line
  about the backstab can be drawn from any kit without the item table.

Every item and name here is invented (the classes, the skill names and the trio are public game terms).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace

import frozen
import pytest
from site_helpers import parse
from test_precompute import CATALOG, make_item, small_world, weapon, write_catalog
from test_site_build import MANIFEST, need_node

from trioforge import precompute as pc
from trioforge.site import build, data
from trioforge.site import view as view_module

REPO = Path(__file__).resolve().parents[2]
STATIC = REPO / "pipeline" / "trioforge" / "site" / "static"
TRIO = ("CLR", "ROG", "SHM")
SLUG = "clr-rog-shm"
BER_TRIO = ("CLR", "SHM", "BER")  # (a Berserker with two spell classes: its Melee damage build plays the Berserker stance, in which agility counts for nothing)
BER_SLUG = "clr-shm-ber"
PIERCERS = [
    make_item("w9301", "Test Dirk", ["PRIMARY", "SECONDARY"], classes=["ROG"], stats={"DEX": 12, "ATK": 20, "HP": 500}, weapon=weapon("1H Piercing", 12, 20), weight=2.0),
    make_item("w9302", "Test Stiletto", ["PRIMARY", "SECONDARY"], classes=["ROG"], stats={"DEX": 9, "ATK": 15, "HP": 250}, weapon=weapon("Piercing", 10, 18), weight=1.5),
    make_item("w9303", "Test Pike", ["PRIMARY"], classes=["ROG"], stats={"DEX": 30, "ATK": 40, "HP": 100}, weapon=weapon("2H Piercing", 40, 40), weight=6.0),  # a two-hander: not a piercer for the backstab
]
ITEMS = [*CATALOG, *PIERCERS]
SKILLS = {item["key"]: (item["weapon"] or {}).get("skill") for item in ITEMS}


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    root = tmp_path_factory.mktemp("feedback")
    catalog = write_catalog(root / "catalog.json", ITEMS)
    out = root / "results"
    world = small_world(root / "world", frozen.ROOT)  # (the results meet the committed contract files: the frozen world)
    for slug in (SLUG, BER_SLUG):
        summary = pc.run(slug, out, catalog=catalog, tables_root=world, processes=1)  # (the seals too: the site reads them)
        assert not summary.violations, summary.violations
    return out


@pytest.fixture(scope="module")
def site(results, tmp_path_factory):
    need_node()
    out = tmp_path_factory.mktemp("feedback-site") / "dist"
    changelog = out.parent / "changelog.md"
    changelog.write_text("# Changelog\n\n## Unreleased\n\n- a test\n", encoding="utf-8")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    manifest["items"].update({item["key"]: {"title": item["name"], "revid": 300000 + n} for n, item in enumerate(ITEMS)})
    manifest_path = out.parent / "sources-manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    build.build(results=results, out=out, noindex=True, sources_manifest=manifest_path, rules=frozen.RULES_FILE, racials=frozen.RACIALS, changelog=changelog, without_item_catalog=True)
    return out


@pytest.fixture(scope="module")
def remote_site(results, tmp_path_factory):
    """The same pages as a remote build (the kit service answers what the shards do not)."""
    need_node()
    out = tmp_path_factory.mktemp("feedback-remote") / "dist"
    changelog = out.parent / "changelog.md"
    changelog.write_text("# Changelog\n\n## Unreleased\n\n- a test\n", encoding="utf-8")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    manifest["items"].update({item["key"]: {"title": item["name"], "revid": 300000 + n} for n, item in enumerate(ITEMS)})
    manifest_path = out.parent / "sources-manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    build.build(results=results, out=out, noindex=True, sources_manifest=manifest_path, rules=frozen.RULES_FILE, racials=frozen.RACIALS, changelog=changelog, without_item_catalog=True, engine="remote")
    return out


def page(site, slug=SLUG):
    return parse((site / "trio" / slug / "index.html").read_text(encoding="utf-8"))


def roles_of(doc):
    return {node.get("value"): node for node in doc.find_all("input", name="role")}


# ---- the pointer to Melee damage ---------------------------------------------------------------------------------------------------


class FakeRules:
    """What the page asks of the rules the model reads (``get(id)``), with the two rules the pointer reads."""

    def __init__(self, factor, templates):
        self.rules = {"roles.weapon_factor": factor, "roles.templates": templates}

    def get(self, rule_id):
        return self.rules[rule_id]


FACTORS = {"tank": 0.5, "shield": 0, "melee": 1, "ranged": 1, "castertank": 0, "caster": 0}
TEMPLATES = {role: {"HASTE": 0 if role in ("shield", "castertank", "caster") else 3} for role in ("tank", "shield", "melee", "castertank", "caster")}


def test_the_builds_that_score_no_weapon_damage_and_no_haste_are_read_from_the_rules():
    rules = FakeRules(FACTORS, TEMPLATES)
    assert view_module.no_melee_roles(rules) == frozenset({"shield", "castertank", "caster"})
    # a build that scores any weapon damage, or any haste, is not one of them: the page follows the rules and no list of its own
    assert view_module.no_melee_roles(FakeRules({**FACTORS, "caster": 0.25}, TEMPLATES)) == frozenset({"shield", "castertank"})
    assert view_module.no_melee_roles(FakeRules(FACTORS, {**TEMPLATES, "shield": {"HASTE": 1}})) == frozenset({"castertank", "caster"})
    assert view_module.no_melee_roles(FakeRules({**FACTORS, "tank": 0}, {**TEMPLATES, "tank": {"HASTE": 1}})) == frozenset({"shield", "castertank", "caster"})  # (a Tank with no weapon factor still has a haste weight)
    # the Archer has no template of its own: its haste weight is the Melee template's
    assert view_module.no_melee_roles(FakeRules({**FACTORS, "ranged": 0}, TEMPLATES)) == frozenset({"shield", "castertank", "caster"})
    assert view_module.no_melee_roles(FakeRules({**FACTORS, "ranged": 0}, {**TEMPLATES, "melee": {"HASTE": 0}})) == frozenset({"shield", "castertank", "caster", "ranged"})


def test_the_real_rules_say_the_same_three_builds(results):
    from trioforge.rules import load as load_rules

    assert view_module.no_melee_roles(load_rules(REPO / "rules" / "rules.json")) == frozenset({"shield", "castertank", "caster"})


def test_the_words_of_the_pointer_are_plain_and_the_page_code_has_them_too():
    lead = view_module.NO_MELEE_LEAD
    assert lead == "This build scores no weapon damage or haste. For that, choose "
    assert not re.search(r"[—–-]", lead)
    script = (STATIC / "trio.js").read_text(encoding="utf-8")
    assert f'const NO_MELEE_LEAD = "{lead}";' in script  # the words are the generator's, said once in the page code


def test_the_pointer_is_in_the_page_a_trio_with_melee_damage_opens_on_a_build_that_scores_none(site):
    doc = page(site)
    roles = roles_of(doc)
    assert list(roles) == ["melee", "castertank", "caster"]
    assert [code for code, node in roles.items() if node.has("data-nomelee")] == ["castertank", "caster"]
    assert roles["castertank"].has("checked")  # (a Rogue with two casters opens on the Caster tank)
    note = doc.find_all("p", id_="role-note")
    assert len(note) == 1
    assert note[0].text() == view_module.NO_MELEE_LEAD + "Melee damage."
    assert "hint" in note[0].classes
    # it is by the build choice: the paragraph after the one with the line about the build
    hint = doc.find_all("span", id_="role-hint")[0].parent
    assert hint.parent.children[hint.parent.children.index(hint) + 1] is note[0]
    assert (site / "trio" / SLUG / "index.html").read_text(encoding="utf-8").count("role-note") == 1  # (one element, no hidden copy)


def test_a_page_whose_builds_all_score_weapons_has_none_of_the_pointer():
    # the fixture trio (a Paladin, a Monk and a Berserker) has no build that scores no weapon: nothing of the pointer is in its page (the committed copy is what the build writes for it)
    text = (REPO / "fixtures" / "site" / "contract" / "trio-main.html").read_text(encoding="utf-8")
    assert "data-nomelee" not in text and "role-note" not in text


# ---- the line about the backstab ---------------------------------------------------------------------------------------------------

PIERCING = {"Piercing", "1H Piercing"}
NAME_OF = {item["name"]: item["key"] for item in ITEMS}


def test_the_skills_of_a_piercer_are_the_two_labels_the_catalog_has_and_not_the_two_hander():
    assert data.PIERCING_SKILLS == frozenset(PIERCING)
    assert "2H Piercing" not in data.PIERCING_SKILLS
    # the page code has the same two words for the item table that the answer of the optimizer is read from (a chunk cannot import the generator's)
    chunk = (STATIC / "ui" / "weights.js").read_text(encoding="utf-8")
    assert 'const PIERCING = new Set(["Piercing", "1H Piercing"]);' in chunk


def test_the_places_of_the_line_are_the_two_hands_and_the_two_any_slots_and_the_page_code_has_the_same_table():
    places = view_module.BACKSTAB_PLACES
    assert [label for _, label in places] == ["main hand", "off hand", "Any slot 1", "Any slot 2"]
    for index, label in places:
        assert view_module.SLOT_LABELS[index].lower() == label.lower()
    table = "[" + ", ".join(f'[{index}, "{label}"]' for index, label in places) + "]"
    script = (STATIC / "trio.js").read_text(encoding="utf-8")
    assert f"const BACKSTAB_PLACES = {table};" in script


def test_the_shards_of_a_trio_with_a_rogue_name_the_places_of_their_piercing_weapons(site):
    seen = 0
    for name in ("strict-own", "strict-group", "wiki-own", "wiki-group"):
        doc = json.loads((site / "data" / SLUG / f"{name}.json").read_text(encoding="utf-8"))
        expected = [at for at, row in enumerate(doc["items"]) if SKILLS.get(row[0]) in PIERCING]
        assert doc["piercing"] == expected, name
        seen += len(expected)
        # after the rows and before the pictures: a file of a trio with no Rogue has no such key
        keys = list(doc)
        assert keys.index("rows") < keys.index("piercing") < keys.index("icons"), keys
    assert seen > 0, "the test catalog's piercing weapons are in no kit: the test would hold nothing"


def test_the_page_of_a_trio_with_a_rogue_names_the_places_of_its_default_kit_that_hold_a_piercer(site):
    doc = page(site)
    main = doc.find_all("main")[0]
    assert main.has("data-piercing")
    rows = doc.find_all("tbody", id_="kit-body")[0].find_all("tr")
    assert len(rows) == 22
    names = [row.find_all("span", cls="name")[0].text() for row in rows]
    held = [index for index, _ in view_module.BACKSTAB_PLACES if SKILLS.get(NAME_OF.get(names[index])) in PIERCING]
    assert held, f"the default kit holds no piercer, so the test holds nothing: {names[17:]}"
    assert main.get("data-piercing") == " ".join(str(index) for index in held)


def test_a_trio_without_a_rogue_has_none_of_it_in_its_page_or_its_files():
    for folder in ("contract", "contract-exalt", "contract-ranged"):
        for path in (REPO / "fixtures" / "site" / folder).rglob("*"):
            if path.is_file():
                assert "piercing" not in path.read_text(encoding="utf-8"), path


# ---- the select of the backstab weapon ---------------------------------------------------------------------------------------------

STAB_MARKUP = REPO / "fixtures" / "site" / "stab-markup.html"
HINT = "Backstab needs a piercing weapon that a Rogue can use, in the main hand, the off hand or an Any slot. Choosing one works the kit out in your browser."


def test_the_hint_of_the_select_is_one_short_line_that_ends_as_the_line_under_the_kit_does():
    assert view_module.STAB_HINT == HINT
    assert not re.search(r"[—–]|\s-\s", HINT)
    script = (STATIC / "trio.js").read_text(encoding="utf-8")
    assert "in the main hand, the off hand or an Any slot." in HINT and "The game asks for one in the main hand, the off hand or an Any slot." in script  # (the hint and the line under the kit name the same three places)


def test_the_hint_of_the_select_in_a_remote_build_says_the_kit_is_worked_out_on_the_server_and_the_default_build_keeps_its_words(site, remote_site):
    assert view_module.STAB_HINT_REMOTE == HINT.replace("in your browser", "on TrioForge's server")
    assert "browser" not in view_module.STAB_HINT_REMOTE
    assert page(site).by_id("stab-note").text() == HINT
    note = page(remote_site).by_id("stab-note")
    assert note.text() == "Backstab needs a piercing weapon that a Rogue can use, in the main hand, the off hand or an Any slot. Choosing one works the kit out on TrioForge's server."
    # and nothing else of the select changes
    assert page(remote_site).by_id("sw-stab").get("data-nomain") == page(site).by_id("sw-stab").get("data-nomain")


def test_the_page_of_a_trio_with_a_rogue_has_the_select_in_the_weapons_assumption_with_one_option_and_its_hint(site):
    doc = page(site)
    select = doc.by_id("sw-stab")
    assert select.tag == "select" and select.get("name") == "stab" and select.has("disabled")  # (disabled until the page code has started, as every switch of the page is)
    assert select.get("aria-describedby") == "stab-note"
    from trioforge.model import weapons

    assert select.get("data-nomain") == " ".join(weapons.TWO_HANDER_MAIN_SETUPS) == "2h"  # (the setups whose main hand no piercer can stand in: the page says so without asking the optimizer)
    assert doc.by_id("setup-2h") is not None  # (and the page has such a setup among its own)
    labels = [label for label in doc.find_all("label") if label.get("for") == "sw-stab"]
    assert len(labels) == 1 and labels[0].text() == "Backstab weapon"
    options = select.find_all("option")
    assert [(option.get("value"), option.text()) for option in options] == [("", "No requirement")] and not options[0].has("selected")  # (the other two are made by the page code)
    note = doc.by_id("stab-note")
    assert note.tag == "p" and "hint" in note.classes and note.text() == HINT
    fieldset = doc.by_id("assume-weapons").find("fieldset")
    assert fieldset.find("legend").text() == "Weapons"
    ids = [node.get("id") for node in fieldset.find_all("input")] + ["sw-stab"]
    assert select.parent.parent is fieldset and ids[-1] == "sw-stab"  # (after every setup, in the same fieldset)
    assert doc.find_all("main")[0].has("data-piercing")  # (the page of a trio with a Rogue)


def test_the_markup_is_the_one_the_browser_tests_put_in_the_contract_page_and_it_is_small(site):
    html = (site / "trio" / SLUG / "index.html").read_text(encoding="utf-8")
    start = html.index('<div class="stab">')
    end = html.index("</p>", html.index('id="stab-note"')) + len("</p>")
    block = html[start:end]
    assert block.replace("\n", "") == STAB_MARKUP.read_text(encoding="utf-8").replace("\n", "")
    assert len(block) < 450, len(block)  # (a page of a trio with a Rogue has little room: the choices after the first are made by the page code)


def test_a_trio_without_a_rogue_has_no_select_in_its_page_and_a_page_with_no_hint_has_none():
    for folder in ("contract", "contract-exalt", "contract-ranged"):
        for path in (REPO / "fixtures" / "site" / folder).rglob("*.html"):
            assert "sw-stab" not in path.read_text(encoding="utf-8"), path
    assert view_module.TrioPage.__dataclass_fields__["stab"].default is None


def test_the_options_the_page_code_makes_are_the_two_words_of_the_model_and_the_address():
    script = (STATIC / "trio.js").read_text(encoding="utf-8")
    from trioforge.model import weapons

    assert f'const STAB_CHOICES = [["any", "A piercer in a hand or an Any slot"], ["main", "A piercer in the main hand"]];' in script
    assert [word for word, _ in re.findall(r'\["([a-z]+)", "(A piercer[^"]+)"\]', script)] == list(weapons.BACKSTAB_MODES)
    assert 'const STAB_PARAM = "stab";' in script


# ---- the item table: who can use a piercing weapon ----------------------------------------------------------------------------------


DEFAULTS = {"classes": ["ALL"], "weapon": None}


def record(skill="1H Piercing", classes=None, dmg=12, delay=21):
    found = {"weapon": {"skill": skill, "dmg": dmg, "delay": delay, "bonus": None}}
    if classes is not None:
        found["classes"] = classes
    return found


def test_a_piercing_weapon_of_the_item_table_is_one_a_rogue_can_use_with_a_damage_and_a_delay():
    assert data.is_rogue_piercer(record(), DEFAULTS) and data.is_rogue_piercer(record("Piercing"), DEFAULTS)  # (a record with no classes: every class)
    assert data.is_rogue_piercer(record(classes=["ALL"]), DEFAULTS) and data.is_rogue_piercer(record(classes=["ROG", "BRD"]), DEFAULTS)
    assert not data.is_rogue_piercer(record(classes=["WAR", "PAL"]), DEFAULTS)  # (a piercer only a Warrior and a Paladin can wield: the backstab is the Rogue's)
    assert not data.is_rogue_piercer(record("2H Piercing"), DEFAULTS) and not data.is_rogue_piercer(record("1H Slashing"), DEFAULTS)
    assert not data.is_rogue_piercer(record(dmg=None), DEFAULTS) and not data.is_rogue_piercer(record(delay=None), DEFAULTS)  # (the model has no weapon for it)
    assert not data.is_rogue_piercer({}, DEFAULTS) and not data.is_rogue_piercer({"weapon": None}, DEFAULTS)
    # the record of an item that is for every class but names none leaves the table's own default
    assert data.is_rogue_piercer(record(), {**DEFAULTS, "classes": ["ROG"]}) and not data.is_rogue_piercer(record(), {**DEFAULTS, "classes": ["WAR"]})


def test_the_skills_of_the_site_are_the_models():
    from trioforge.model import weapons

    assert data.PIERCING_SKILLS == frozenset(weapons.PIERCING_SKILLS)


# ---- the note about armor class and agility ----------------------------------------------------------------------------------------


def test_a_stance_that_gives_agility_no_share_is_read_from_the_stance_the_bundle_carries():
    assert view_module.no_agility({"swing_factor": 2.1, "agi_share": 0}) is True
    assert view_module.no_agility({"swing_factor": 2.1, "agi_share": 0.0}) is True
    assert view_module.no_agility({"swing_factor": 2.1, "agi_share": 0.5}) is False  # (a share of agility still counts toward armor class and evasion)
    assert view_module.no_agility({"swing_factor": 1.5, "agi_share": 1}) is False
    assert view_module.no_agility(None) is False  # (a build with no stance)


def test_the_build_that_plays_the_stance_without_agility_marks_its_radio_and_no_other_does(site):
    roles = roles_of(page(site, BER_SLUG))
    assert list(roles) == ["melee", "castertank", "caster"]
    assert [code for code, node in roles.items() if node.has("data-noagi")] == ["melee"]
    assert roles["melee"].get("data-stance") == "Berserker stance"  # (the stance and its mark are the one build's)
    assert all(not node.has("data-stance") for code, node in roles.items() if code != "melee")


def test_a_trio_with_no_stance_has_no_mark_of_it(site):
    # the page of the trio with a Rogue has no Berserker: its markup carries nothing of the stance (the committed copies of the contract hold a Berserker's own, below)
    for code, node in roles_of(page(site)).items():
        assert not node.has("data-noagi"), code


def test_the_committed_copies_of_the_trio_pages_with_a_berserker_have_the_mark_on_the_melee_radio_alone():
    for folder in ("contract", "contract-exalt", "contract-ranged"):
        text = (REPO / "fixtures" / "site" / folder / "trio-main.html").read_text(encoding="utf-8")
        marked = re.findall(r'<input type="radio" name="role" id="role-(\w+)"[^>]*? data-noagi', text)
        assert marked == ["melee"], folder
