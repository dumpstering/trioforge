"""Negative stats that grow with the tier, on the items marked for it (the rule ``tier.negatives_grow``).

The client's getter makes a negative base value of an item whose tierable flag is 2 ``b - scale(-b)`` and every other item's ``b + scale(b)``. The catalog says which items are marked: the field ``negatives`` is ``"grow"`` and
``negatives_source`` says where that was read (``wiki``: the template parameter ``Neg`` of the page, ``hand-list``: the list ``negatives_grow`` of ``rules/hand-lists.json``). Absent means the stats shrink, as they always did.
``at_tier`` makes the number ``base - max(n, |base| * n // 10)`` for a negative stat or resist of a marked item, under a document that holds the rule, and every other number is as it was. The expected numbers below are
written out by hand from the rule (and from the readings of the Rod of Annihilation and the wiki's own example), never taken from the code.
"""

from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path

import pytest
from jsonschema import ValidationError
from test_catalog import build, items_by_key, quests_file, read_json, synthetic_record, with_no_held_items  # noqa: F401  (quests_file is a fixture)
from test_eqlt_merge import CHECKMATE, WIKI_CHECKMATE, wiki_item
from test_evidence import hand_data
from test_itempage import parsed, warning_codes
from test_normalize import item_from, parsed_page

import frozen
import levels
from trioforge import rules as rules_module
from trioforge.data import eqlt_merge
from trioforge.data.evidence import EvidenceError, HandLists
from trioforge.data.normalize import WARNING_CODES, normalize, validate_item
from trioforge.model import items as items_module
from trioforge.model.items import at_tier

REPO = Path(__file__).resolve().parents[2]
LIVE = rules_module.load()
FROZEN = frozen.rules()
GROW_TEXT = "on a marked item: away from zero by max(n, floor(|base|*n/10))"


def record(stats=None, sv=None, weapon=None, marked=True, **changes):
    """A schema-shaped catalog item with an invented key, marked for growing negatives unless ``marked`` is false."""
    base = {
        "key": "w9301", "name": "Rod of Invented Costs", "slots": ["PRIMARY"], "classes": ["ALL"], "races": ["ALL"], "deity": None, "flags": [],
        "stats": dict(stats or {}), "sv": dict(sv or {}), "weight": 1.0, "item_type": None, "weapon": weapon, "tier_rule": "drop",
    }  # fmt: skip
    if marked:
        base.update(negatives="grow", negatives_source="hand-list")
    base.update(changes)
    return base


ROD = record(
    {"INT": -200, "MANA": -500}, {"MAGIC": 10}, {"skill": "1H Blunt", "dmg": 60, "delay": 40, "bonus": None}, key="w53199", name="Rod of Annihilation"
)
FEEBLE = record(
    {"AC": 11, "STR": -15, "AGI": -15, "DEX": -15, "WIS": 12, "INT": 12, "CHA": 12, "HP": -45, "MANA": 85}, {"FIRE": 10, "COLD": -10},
    key="w73773", name="Bracer of the Feeble", slots=["WRIST"], negatives_source="wiki",
)  # fmt: skip


# ---- the numbers of the Rod of Annihilation: the reading of the game, and the table of the ruling ------------------------------------------------------


@pytest.mark.parametrize(
    ("tier", "stats", "magic", "damage"),
    [
        (0, {"INT": -200, "MANA": -500}, 10, 60),
        (4, {"INT": -280, "MANA": -700}, 14, 84),
        (5, {"INT": -300, "MANA": -750}, 15, 90),
        (10, {"INT": -400, "MANA": -1000}, 20, 120),
        (11, {"INT": -420, "MANA": -1150}, 23, 138),
    ],
)
def test_the_rod_of_annihilation_grows_with_the_tier_as_the_client_reads(tier, stats, magic, damage):
    vec = at_tier(ROD, tier, LIVE)
    assert vec.stats == stats and vec.sv == {"MAGIC": magic} and vec.weapon.dmg == damage
    assert vec.heroic == ({"INT": -40} if tier == 11 else {})  # (a fifth of the untiered -200, toward zero)


def test_at_11_the_mana_is_the_tiers_1050_and_the_fifth_of_the_untiered_500_and_the_int_has_no_plain_fifth():
    vec = at_tier(ROD, 11, LIVE)
    assert vec.stats["MANA"] == -500 - 550 - 100 and vec.stats["INT"] == -200 - 220 and vec.amplified


def test_the_same_rod_without_the_field_is_what_it_was_at_11():
    plain = copy.deepcopy(ROD)
    del plain["negatives"], plain["negatives_source"]
    vec = at_tier(plain, 11, LIVE)
    assert vec.stats == {"MANA": -100} and vec.heroic == {"INT": -40}  # (the -200 and the -500 shrank to nothing; the fifths stay)
    assert at_tier(plain, 4, LIVE).stats == {"INT": -120, "MANA": -300}


# ---- the Bracer of the Feeble and the twin of it --------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("tier", "stats", "sv", "heroic"),
    [
        (4, {"AC": 15, "STR": -21, "AGI": -21, "DEX": -21, "WIS": 16, "INT": 16, "CHA": 16, "HP": -63, "MANA": 119}, {"FIRE": 14, "COLD": -14}, {}),
        (5, {"AC": 16, "STR": -22, "AGI": -22, "DEX": -22, "WIS": 18, "INT": 18, "CHA": 18, "HP": -67, "MANA": 127}, {"FIRE": 15, "COLD": -15}, {}),
        (10, {"AC": 22, "STR": -30, "AGI": -30, "DEX": -30, "WIS": 24, "INT": 24, "CHA": 24, "HP": -90, "MANA": 170}, {"FIRE": 20, "COLD": -20}, {}),
        (
            11,
            {"AC": 25, "STR": -31, "AGI": -31, "DEX": -31, "WIS": 25, "INT": 25, "CHA": 27, "HP": -103, "MANA": 195},
            {"FIRE": 23, "COLD": -23},
            {"STR": -3, "AGI": -3, "DEX": -3, "WIS": 2, "INT": 2},
        ),
    ],
)
def test_the_bracer_of_the_feeble_grows_in_its_negatives_and_scales_in_its_positives(tier, stats, sv, heroic):
    vec = at_tier(FEEBLE, tier, LIVE)
    assert vec.stats == stats and vec.sv == sv and vec.heroic == heroic


# ---- the edges of the branch ------------------------------------------------------------------------------------------------------------------------------


def test_the_wikis_own_example_25_is_37_at_5_marked_and_13_unmarked():
    assert at_tier(record({"STR": -25}), 5, LIVE).stats == {"STR": -37}
    assert at_tier(record({"STR": -25}, marked=False), 5, LIVE).stats == {"STR": -13}


def test_a_small_negative_moves_a_point_a_tier_on_this_branch_too_and_never_past_nothing_because_it_only_moves_away():
    assert at_tier(record({"STR": -1}), 3, LIVE).stats == {"STR": -4}
    assert [at_tier(record({"STR": -1}), n, LIVE).stats["STR"] for n in range(0, 11)] == [-1 - n for n in range(0, 11)]


def test_attack_negative_regeneration_and_negative_haste_stay_what_they_are_on_a_marked_item():
    vec = at_tier(record({"ATK": -20, "HPREG": -3, "MANAREG": 2, "HASTE": -5}), 10, LIVE)
    assert vec.stats == {"ATK": -20, "HPREG": -3, "MANAREG": 12} and vec.haste == -5


def test_a_negative_corruption_resist_stays_on_the_old_path():
    assert at_tier(record(sv={"CORRUPTION": -10, "FIRE": -10}), 4, LIVE).sv == {"FIRE": -14, "CORRUPTION": -6}  # (the wiki says it stays fixed; the model does not score the school)


def test_a_marked_item_that_cannot_be_upgraded_has_its_plus_zero_numbers_at_a_plus_11_kit():
    vec = at_tier(record({"INT": -200, "MANA": -500, "STR": 20}, tier_rule="never", negatives_source="hand-list"), 11, LIVE)
    assert vec.stats == {"INT": -200, "MANA": -500, "STR": 20} and vec.heroic == {} and vec.no_upgrade


def test_a_zero_and_a_positive_stat_of_a_marked_item_are_the_stat_rule():
    assert at_tier(record({"STR": 20, "STA": 0}), 4, LIVE).stats == {"STR": 28}


def superseded():
    """The live rules with the rule retired (a strict document holds a row for every id of the table, so a document that does not apply it says the rule is superseded)."""
    data = levels.live_data()
    next(rule for rule in data["rules"] if rule["id"] == "tier.negatives_grow")["status"] = "superseded"
    return rules_module.Rules(data)


@pytest.mark.parametrize("which", ["frozen", "retired"])
def test_a_document_without_the_rule_shrinks_every_negative_marked_or_not(which):
    rules = FROZEN if which == "frozen" else superseded()
    marked, plain = record({"STR": -25, "INT": -200}), record({"STR": -25, "INT": -200}, marked=False)
    assert at_tier(marked, 5, rules).stats == at_tier(plain, 5, rules).stats == {"STR": -13, "INT": -100}
    assert at_tier(marked, 10, rules).stats == at_tier(plain, 10, rules).stats == {}


def test_a_rule_that_says_another_text_is_refused_as_the_other_rule_texts_are():
    data = levels.live_data()
    rule = next(entry for entry in data["rules"] if entry["id"] == "tier.negatives_grow")
    rule["value"] = "away from zero by n"
    with pytest.raises(ValueError, match="tier.negatives_grow"):
        at_tier(ROD, 4, rules_module.Rules(data))


def test_an_item_that_says_anything_but_grow_is_refused():
    with pytest.raises(ValueError, match="negatives"):
        at_tier(record({"STR": -5}, negatives="shrink"), 4, LIVE)


# ---- the rule and its rows ---------------------------------------------------------------------------------------------------------------------------


def test_the_live_rules_hold_the_rule_with_its_sources_and_its_words_and_say_the_scale_rule_has_exceptions():
    assert LIVE.get("tier.negatives_grow") == GROW_TEXT == items_module.NEGATIVES_GROW_RULE_TEXT
    assert (LIVE.seal("tier.negatives_grow"), LIVE.class_of("tier.negatives_grow")) == ("measured", "free")
    assert [(entry["kind"], entry["ref"]) for entry in LIVE.sources("tier.negatives_grow")] == [
        ("game-client", "EverQuest Legends client, build of 2026-11-17: the client's own calculation"),
        ("url", "https://eqlwiki.com/Template:Itempage"),
        ("url", "https://eqlwiki.com/Bracer_of_the_Feeble"),
    ]
    raw = {rule["id"]: rule for rule in json.loads((REPO / "rules" / "rules.json").read_text(encoding="utf-8"))["rules"]}
    assert raw["tier.negatives_grow"]["date"] == "2026-12-19" and raw["tier.negatives_grow"]["status"] == "active"
    for words in ("their negative stats grow as the item is upgraded", "-200 is -280 at +4, -400 at +10 and -420 at +11", "a few items by hand until their pages do", "so -500 mana is -1050 by the tiers and -1150 with the fifth"):
        assert words in raw["tier.negatives_grow"]["notes"], words
    assert "The items that the rule tier.negatives_grow marks are the exception." in raw["tier.negatives_scale"]["notes"]
    assert raw["tier.negatives_scale"]["value"] == "toward zero by max(n, floor(|base|*n/10)), never past zero"  # (both engines compare this text)
    assert LIVE.version == "2026-12-19"


def test_the_frozen_level_50_document_does_not_hold_the_rule():
    assert not FROZEN.has("tier.negatives_grow")


def test_the_results_diff_has_an_entry_for_the_rule():
    from trioforge.reports import results_diff

    assert "tier.negatives_grow" in results_diff.RULE_SCOPES
    classes = frozenset({"WAR", "CLR", "DRU"})
    assert not results_diff.rule_in_pick("tier.negatives_grow", results_diff.Scope(classes, "HUM", 0, "2h"))  # (nothing grows at +0)
    for setup in (None, "stick", "2h", "dw", "1h-shield", "ranged"):
        assert results_diff.rule_in_pick("tier.negatives_grow", results_diff.Scope(classes, "HUM", 4, setup)), setup  # (a marked item can sit in any place of any build)


# ---- the parser: the template parameter Neg ------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("text", ["yes", "Yes", "YES", " yes ", "<!-- c -->yes", "'''yes'''"])
def test_a_page_with_neg_yes_is_marked(text):
    assert parsed(Neg=text).negatives_grow is True


@pytest.mark.parametrize("params", [{}, {"Neg": ""}, {"Neg": "  "}, {"Neg": "<!-- nothing -->"}])
def test_a_page_with_no_neg_or_a_blank_one_is_not_marked_and_says_nothing(params):
    result = parsed(**params)
    assert result.negatives_grow is False and warning_codes(result) == []


@pytest.mark.parametrize("text", ["no", "maybe", "yes please", "1", "true"])
def test_any_other_text_is_not_marked_and_gives_the_warning_neg_unknown(text):
    result = parsed(Neg=text)
    assert result.negatives_grow is False and ("neg-unknown", "negatives") in warning_codes(result)


def test_the_name_of_the_parameter_is_reduced_as_the_others_are():
    assert parsed(**{"n e g": "yes"}).negatives_grow is True and parsed(**{"NEG": "yes"}).negatives_grow is True


def test_a_repeated_neg_is_read_from_the_last_with_the_duplicate_warning():
    result = parse_two()
    assert result.negatives_grow is True and ("duplicate-param", "negatives") in warning_codes(result)


def parse_two():
    from test_itempage import parse, template

    from trioforge.sources.itempage import ParsedPage

    text = template(itemname="Zorblax Ring", statsblock="Slot: EAR", Neg="no").replace("|Neg=no\n", "|Neg=no\n|Neg=yes\n")
    result = parse(text)
    assert isinstance(result, ParsedPage)
    return result


# ---- the item the normalizer makes, and its schema -------------------------------------------------------------------------------------------------


def test_a_marked_page_gives_the_item_the_two_fields_and_an_unmarked_one_gives_none():
    item = item_from("Slot: EAR\nAC: 5", Neg="yes")
    assert item["negatives"] == "grow" and item["negatives_source"] == "wiki"
    plain = item_from("Slot: EAR\nAC: 5")
    assert "negatives" not in plain and "negatives_source" not in plain
    odd = item_from("Slot: EAR\nAC: 5", Neg="maybe")
    assert "negatives" not in odd and ("neg-unknown", "negatives") in [(w["code"], w["field"]) for w in odd["parse_warnings"]]


def test_the_warning_code_is_one_the_normalizer_and_the_schema_know():
    assert "neg-unknown" in WARNING_CODES
    item = item_from("Slot: EAR\nAC: 5", Neg="maybe")
    validate_item(item)


def test_the_schema_holds_the_two_fields_together_and_to_the_words_it_knows():
    item = item_from("Slot: EAR\nAC: 5", Neg="yes")
    for source in ("wiki", "hand-list"):
        validate_item({**item, "negatives_source": source})
    for bad in ({"negatives_source": "eqlegendstools"}, {"negatives_source": "rumour"}, {"negatives": "shrink"}, {"negatives": "yes"}):
        with pytest.raises(ValidationError):
            validate_item({**item, **bad})
    plain = item_from("Slot: EAR\nAC: 5")
    with pytest.raises(ValidationError):
        validate_item({**plain, "negatives": "grow"})  # (the field with no reason)
    with pytest.raises(ValidationError):
        validate_item({**plain, "negatives_source": "wiki"})  # (a reason with no field)


# ---- EQ Legends Tools: the wiki page's marker stays through the merge --------------------------------------------------------------------------------


def test_an_item_that_the_site_overrides_keeps_the_marker_of_the_wiki_page_and_the_site_is_not_asked_for_one():
    marked = WIKI_CHECKMATE.replace("|notes = super rare and low drop rate", "|notes = super rare and low drop rate\n|Neg = yes")
    wiki = wiki_item(content=marked)
    assert wiki["negatives"] == "grow" and wiki["negatives_source"] == "wiki"
    (merged,), _ = eqlt_merge.merge_eqlegendstools([wiki], [CHECKMATE])
    validate_item(merged)
    assert merged["origin"]["overrides_wiki"] and merged["negatives"] == "grow" and merged["negatives_source"] == "wiki"
    (added,), _ = eqlt_merge.merge_eqlegendstools([], [CHECKMATE])
    assert "negatives" not in added and "negatives_source" not in added  # (an item the wiki lacks has no page to say it)
    (plain,), _ = eqlt_merge.merge_eqlegendstools([wiki_item()], [CHECKMATE])
    assert "negatives" not in plain


# ---- the hand list ------------------------------------------------------------------------------------------------------------------------------------

PLAYER = [{"kind": "private-player", "ref": "maintainer's private observation"}]


def listed(key="w1", name="Zorblax Rod", **changes):
    found = {"key": key, "name": name, "note": "The maintainers saw it.", "seal": "player", "source": PLAYER, "date": "2026-12-19"}
    found.update(changes)
    return found


def test_the_hand_list_reads_a_section_in_the_shape_of_no_upgrade_and_the_section_is_optional():
    assert dict(HandLists.from_data(hand_data()).negatives_grow) == {}
    hand = HandLists.from_data(hand_data(negatives_grow=[listed("w1"), listed("w2", "Zorblax Staff")]))
    assert list(hand.negatives_grow) == ["w1", "w2"] and hand.negatives_grow["w1"]["name"] == "Zorblax Rod"


@pytest.mark.parametrize(
    "entry",
    [listed(key="1"), listed(seal="rumour"), listed(date="yesterday"), {k: v for k, v in listed().items() if k != "note"}, {**listed(), "of": "w2"}, listed(source=[]), listed(name=" ")],
)
def test_a_bad_entry_is_refused(entry):
    with pytest.raises(EvidenceError):
        HandLists.from_data(hand_data(negatives_grow=[entry]))


def test_a_key_listed_twice_is_refused():
    with pytest.raises(EvidenceError, match="listed twice"):
        HandLists.from_data(hand_data(negatives_grow=[listed("w1"), listed("w1")]))


def rules_with_list(tmp_path, entries):
    rules = tmp_path / "rules"
    shutil.copytree(REPO / "rules", rules)
    with_no_held_items(rules)
    document = read_json(rules / "hand-lists.json")
    document["negatives_grow"] = [listed(key, name, date="2026-10-14") for key, name in entries]
    (rules / "hand-lists.json").write_text(json.dumps(document), encoding="utf-8")
    return rules


def test_the_catalog_marks_a_wiki_page_and_a_listed_item_and_the_list_comes_first(tmp_path, quests_file):  # noqa: F811
    rules = rules_with_list(tmp_path, [("w9802", "Quuxen Rod"), ("w9803", "Blarg Rod")])
    records = [
        synthetic_record(9801, "Zorblax Rod", statsblock="Slot: RANGE\nAC: 75", dropsfrom="[[Plane of Hate]]", Neg="yes"),  # the page says so
        synthetic_record(9802, "Quuxen Rod", statsblock="Slot: RANGE\nAC: 75", dropsfrom="[[Plane of Hate]]"),  # the list says so
        synthetic_record(9803, "Blarg Rod", statsblock="Slot: RANGE\nAC: 75", dropsfrom="[[Plane of Hate]]", Neg="yes"),  # both: the list is the reason
        synthetic_record(9804, "Zorblax Ring", statsblock="Slot: FINGER", dropsfrom="[[Plane of Hate]]"),
    ]
    summary, out = build(tmp_path, records, quests_file, rules=rules)
    found = {key: (item.get("negatives"), item.get("negatives_source")) for key, item in items_by_key(out).items()}
    assert found == {"w9801": ("grow", "wiki"), "w9802": ("grow", "hand-list"), "w9803": ("grow", "hand-list"), "w9804": (None, None)}
    assert summary["negatives_grow"] == {"by_source": {"wiki": 1, "hand-list": 2}, "hand_list_stale": 0}
    assert read_json(out / "catalog-summary.json")["negatives_grow"] == summary["negatives_grow"]


def test_an_entry_whose_key_has_no_page_or_whose_name_is_not_the_items_is_stale_and_counted(tmp_path, quests_file):  # noqa: F811
    rules = rules_with_list(tmp_path, [("w9821", "Zorblax Rod"), ("w9822", "Wrong Name"), ("w9999", "Gone Rod")])
    records = [synthetic_record(9821, "Zorblax Rod", statsblock="Slot: RANGE\nAC: 75"), synthetic_record(9822, "Quuxen Rod", statsblock="Slot: RANGE\nAC: 75")]
    summary, out = build(tmp_path, records, quests_file, rules=rules)
    assert summary["negatives_grow"] == {"by_source": {"wiki": 0, "hand-list": 2}, "hand_list_stale": 2}  # (a key decides: the name is for the reader)
    assert {key: item.get("negatives_source") for key, item in items_by_key(out).items()} == {"w9821": "hand-list", "w9822": "hand-list"}


def test_a_catalog_made_with_no_marked_item_has_no_field_at_all(tmp_path, quests_file):  # noqa: F811
    rules = rules_with_list(tmp_path, [])
    summary, out = build(tmp_path, [synthetic_record(9831, "Zorblax Ring", statsblock="Slot: FINGER")], quests_file, rules=rules)
    assert summary["negatives_grow"] == {"by_source": {"wiki": 0, "hand-list": 0}, "hand_list_stale": 0}
    assert all("negatives" not in item and "negatives_source" not in item for item in items_by_key(out).values())


# ---- the committed lists and the committed catalog ------------------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def committed():
    document = json.loads((REPO / "derived" / "catalog.json").read_text(encoding="utf-8"))
    return {item["key"]: item for item in document["items"]}


def test_the_committed_hand_list_names_the_rod_and_the_witless_bracer_and_not_the_feeble_bracer():
    from trioforge.data.evidence import load_hand_lists

    hand = load_hand_lists(REPO / "rules" / "hand-lists.json")
    assert list(hand.negatives_grow) == ["w53199", "w73774"]
    rod, witless = hand.negatives_grow["w53199"], hand.negatives_grow["w73774"]
    assert (rod["name"], witless["name"]) == ("Rod of Annihilation", "Bracer of the Witless")
    assert rod["seal"] == witless["seal"] == "player" and "w73773" not in hand.negatives_grow  # (the Feeble bracer's page has the marker)
    assert [(x["kind"], x["ref"]) for x in rod["source"]] == [
        ("game-client", "EverQuest Legends client, build of 2026-11-17: the client's own calculation"),
        ("private-player", "maintainer's private observation"),
    ]
    assert [(x["kind"], x["ref"]) for x in witless["source"]] == [("private-player", "maintainer's private observation")]
    assert "Its page has no marker; take the entry off when it has." in rod["note"] and "take the entry off when it has" in witless["note"]


def test_the_committed_catalog_marks_the_rod_the_feeble_bracer_and_the_witless_bracer_and_no_other_item(committed):
    marked = {key: (item["name"], item["negatives_source"]) for key, item in committed.items() if item.get("negatives") == "grow"}
    assert marked == {
        "w53199": ("Rod of Annihilation", "hand-list"),
        "w73773": ("Bracer of the Feeble", "wiki"),  # (the wiki pull of 2026-12-19 has the marker on this page and on no other: if a pull before it is used, the item goes on the hand list too)
        "w73774": ("Bracer of the Witless", "hand-list"),
    }
    assert all(item["negatives"] == "grow" and item["negatives_source"] in ("wiki", "hand-list") for item in committed.values() if "negatives" in item)
    assert all(("negatives" in item) == ("negatives_source" in item) for item in committed.values())


def test_no_marked_item_of_the_catalog_has_a_negative_corruption_resist_so_the_old_path_of_that_school_is_never_in_question(committed):
    assert not [key for key, item in committed.items() if item.get("negatives") == "grow" and item["sv"].get("CORRUPTION", 0) < 0]


def test_the_committed_summary_counts_the_marked_items_by_source():
    summary = read_json(REPO / "derived" / "catalog-summary.json")
    assert summary["negatives_grow"] == {"by_source": {"wiki": 1, "hand-list": 2}, "hand_list_stale": 0}


def test_the_witless_bracer_at_11_reads_what_the_ruling_says(committed):
    vec = at_tier(committed["w73774"], 11, LIVE)
    assert {k: vec.stats[k] for k in ("WIS", "INT", "CHA", "MANA", "HP")} == {"WIS": -31, "INT": -31, "CHA": -34, "MANA": -103, "HP": 195}
    assert vec.sv["FIRE"] == -23 and vec.heroic["WIS"] == vec.heroic["INT"] == -3 and vec.heroic["STR"] == vec.heroic["STA"] == vec.heroic["DEX"] == 2


def test_the_committed_rod_and_feeble_bracer_read_as_the_tables_say_at_4_and_11(committed):
    rod, feeble = at_tier(committed["w53199"], 11, LIVE), at_tier(committed["w73773"], 11, LIVE)
    assert (rod.stats["INT"], rod.stats["MANA"], rod.heroic["INT"], rod.weapon.dmg) == (-420, -1150, -40, 138)
    assert (feeble.stats["HP"], feeble.stats["MANA"], feeble.stats["AC"], feeble.sv["COLD"]) == (-103, 195, 25, -23)
    assert at_tier(committed["w53199"], 4, LIVE).stats["MANA"] == -700


def test_the_model_reads_a_catalog_item_that_was_marked_by_the_catalog_builder_through_a_record_and_back(committed):
    from trioforge.export import browser

    table = browser.items({"version": "2026-12-19", "items": [committed["w53199"], committed["w73773"]]}, LIVE)
    rows = {row["key"] if "key" in row else f"w{row['id']}": row for row in table["items"]}
    assert rows["w53199"]["negatives"] == "grow" and rows["w73773"]["negatives"] == "grow"
    for key in ("w53199", "w73773"):
        for tier in (0, 4, 10, 11):
            assert at_tier(browser.item_to_catalog(rows[key], table["defaults"]), tier, LIVE) == at_tier(committed[key], tier, LIVE), (key, tier)


def test_the_item_table_of_a_world_without_the_rule_carries_no_field_and_a_plain_item_none():
    from trioforge.export import browser

    plain = copy.deepcopy(ROD)
    plain["wiki"] = {"pageid": 53199, "revid": 1, "title": "Rod of Annihilation"}
    plain["evidence"] = {"level": "wiki", "reasons": []}
    table = browser.items({"version": "2026-12-19", "items": [plain]}, LIVE)
    assert table["items"][0]["negatives"] == "grow" and "negatives" not in browser.ITEM_DEFAULTS
    unmarked = {k: v for k, v in plain.items() if k not in ("negatives", "negatives_source")}
    assert "negatives" not in browser.items({"version": "2026-12-19", "items": [unmarked]}, LIVE)["items"][0]
    assert "negatives" not in browser.items({"version": "2026-12-19", "items": [plain]}, FROZEN)["items"][0]  # (a table made under a document that shrinks every negative does not say otherwise)


def test_the_bundle_carries_the_rule_text_where_the_world_has_it_and_the_frozen_bundle_does_not():
    from trioforge.export import browser

    assert browser._tier_rules(55, LIVE)["negatives_grow"] == GROW_TEXT
    assert "negatives_grow" not in browser._tier_rules(50, FROZEN)


# ---- the words the pages say ----------------------------------------------------------------------------------------------------------------------------

STATIC = REPO / "pipeline" / "trioforge" / "site" / "static"
RESULTS = REPO / "fixtures" / "site" / "results"


def item_world():
    from types import SimpleNamespace

    from trioforge.export import browser
    from trioforge.site import content

    table = json.loads((RESULTS / "items.json").read_text(encoding="utf-8"))
    return SimpleNamespace(table=table, records={browser.record_key(r): r for r in table["items"]}, book=content.load_rulebook(REPO / "rules" / "rules.json"))


def test_the_sentences_of_the_pages_are_the_ones_of_the_ruling_and_the_page_code_has_the_same_words():
    from trioforge.site import view

    assert view.NEGATIVES_GROW_NOTE == "This item's negative stats grow with its tier."
    assert view.NEGATIVES_KIT_LINE == "{item} costs more the higher it goes: its negative stats are counted at {tier}."
    assert view.NEGATIVES_UPGRADE_NOTE == "{item} is valued at the tier shown. Raising it makes its negative stats larger, so a raise can cost value; a step that would cost is not listed."
    assert view.NEGATIVES_MOTE_END == "{item} stays at {tier}: another tier would gain nothing or cost more than it gives."
    assert f'"{view.NEGATIVES_KIT_LINE}"' in (STATIC / "format.js").read_text(encoding="utf-8")
    assert f'"{view.NEGATIVES_UPGRADE_NOTE}"' in (STATIC / "ui" / "upgrade-answer.js").read_text(encoding="utf-8")
    assert f'"{view.NEGATIVES_MOTE_END}"' in (STATIC / "ui" / "motes.js").read_text(encoding="utf-8")


def test_the_page_of_a_marked_item_has_the_note_and_the_page_of_any_other_has_not():
    from types import SimpleNamespace

    from trioforge.site import build, view

    world = item_world()
    key = "w90040"  # (an invented cap of the fixture)
    defaults = world.table["defaults"]
    marked = view.item_page({**world.records[key], "negatives": "grow"}, defaults=defaults, rules=LIVE, book=world.book, wiki=("A wiki page", 4242))
    plain = view.item_page(world.records[key], defaults=defaults, rules=LIVE, book=world.book, wiki=("A wiki page", 4242))
    assert marked.negatives_note == "This item's negative stats grow with its tier." and plain.negatives_note is None
    fixed = view.item_page({**world.records[key], "negatives": "grow", "tier_rule": "never"}, defaults=defaults, rules=LIVE, book=world.book, wiki=("A wiki page", 4242))
    assert fixed.negatives_note is None  # (an item that cannot be upgraded stays at +0: nothing of it grows)

    def render(page):
        return build.make_env().get_template("item.html.j2").render(
            page_title="t", page_description="d", canonical="https://x/", noindex=False, favicon="data:,", assets=SimpleNamespace(css="/a.css", boot="/b.js", app="/c.js"), nav=[],
            meta=SimpleNamespace(data_date="2026-10-14", game_patch="2026-09-22", level=50), disclaimer="x", attribution="y", attribution_parts=(("y", None),), licence_sentence="z",
            level_rule=view.rule_ref(world.book, "level.current"), partial=False, reports_not_open="n", report_url="https://x/", page=page, licence_url="https://l/", licence_name="L",
            analytics_token=None, engine_remote=False, remote_privacy="p",
        )  # fmt: skip

    assert '<p id="negatives-grow">This item&#39;s negative stats grow with its tier.</p>' in render(marked)
    assert "negatives-grow" not in render(plain)


def test_the_trio_page_says_where_the_baked_kit_wears_a_marked_item_and_a_page_of_a_world_with_none_says_nothing():
    import dataclasses

    from trioforge.site import build, view

    world = item_world()
    results = frozen.load_trio(RESULTS / "pal-mnk-ber")
    caps = view.trio_caps(results.meta.trio, results.meta.level, frozen.rules(), frozen.ROOT)
    pages = frozenset(build.item_page_keys(world.table))
    vecs = view.tier_vecs(world.records, world.table["defaults"], frozen.rules())
    plain = frozen.trio_page(results, frozen.rulebook(), caps, pages, vecs)
    assert plain.negatives == () and plain.negatives_baked == ()
    defaults = results.defaults
    scenario = results.shards[(defaults.evidence, defaults.buffs)].scenario(defaults.race, defaults.role, defaults.tier, defaults.setup)
    worn = [(index, item.key) for index, item in enumerate(scenario.kit) if item is not None]
    (first, first_key), (second, second_key) = worn[0], worn[1]
    grown = frozen.trio_page(results, frozen.rulebook(), caps, pages, vecs, grows=frozenset({first_key, second_key, "w1"}))
    assert grown.negatives == tuple(sorted({first_key, second_key, "w1"}))
    assert grown.negatives_baked == (f"{first}:{first_key}", f"{second}:{second_key}")
    stuck = dataclasses.replace(scenario.kit[first], tier_rule="never")
    never = dataclasses.replace(scenario, kit=(*scenario.kit[:first], stuck, *scenario.kit[first + 1 :]))
    assert view.negatives_places(never, {first_key, second_key}) == (f"{second}:{second_key}",)  # (an item that cannot be upgraded grows nothing: the line leaves it out)
    assert view.negatives_places(scenario, ()) == ()


# ---- the mote order: a raise that costs is never a step ------------------------------------------------------------------------------------------------


def test_the_mote_order_names_a_marked_item_in_no_step_when_its_raise_costs_value():
    """HP-only weights (a point of item HP is worth one point). The Feeble bracer's HP -45 is -63 at +4 and -67 at +5 (and -90 at +10): every raise costs. The chest piece (HP 100) gains 10 a tier from +4 to +10, and the list
    ends there: the bracer has no run (nothing it gains at any length), with the six tiers it has left unspent. The same bracer unmarked shrinks (-45 is -27 at +4, -23 at +5): its raise gains, and it is raised."""
    from fractions import Fraction

    from test_motes import HP_ONLY, PLACE, RECORDS, RULES, kit_of, order, record

    feeble = {**record("feeble", ["WRIST"], {"HP": -45}), "negatives": "grow"}
    plain = record("plain", ["WRIST"], {"HP": -45})
    records = {**RECORDS, "feeble": feeble, "plain": plain}
    placed = {PLACE["CHEST"]: ("w1", 4), PLACE["WRIST"]: ("feeble", 4)}
    assert [at_tier(feeble, tier, RULES).stats["HP"] for tier in (4, 5, 10)] == [-63, -67, -90]
    result = order(HP_ONLY, placed, records=records)
    assert [(s.place, s.key, s.from_tier, s.to_tier, s.gain) for s in result.steps] == [(PLACE["CHEST"], "w1", t, t + 1, Fraction(10)) for t in range(4, 10)]
    assert (result.ending, result.left) == ("no-gain", 6)  # (the six tiers the bracer has left to +10 could be spent, and none of them gains anything)
    shrinking = order(HP_ONLY, {PLACE["CHEST"]: ("w1", 4), PLACE["WRIST"]: ("plain", 4)}, records=records)
    assert "plain" in {s.key for s in shrinking.steps} and shrinking.ending == "top"


# ---- the pool: pruning stays exact with items whose negatives grow -----------------------------------------------------------------------------------------


def plain_record(key, slots, stats, sv=None, weapon=None):
    """A catalog item with invented contents, the keys ``at_tier`` reads."""
    return {
        "key": key, "name": f"Invented {key}", "slots": list(slots), "classes": ["ALL"], "races": ["ALL"], "deity": None, "flags": [], "stats": dict(stats), "sv": dict(sv or {}),
        "weight": 1.0, "item_type": None, "weapon": weapon, "tier_rule": "drop",
    }  # fmt: skip


@pytest.mark.parametrize("tier", [4, 10, 11])
@pytest.mark.parametrize("setup", ["stick", "dw"])
def test_the_pruned_pool_with_a_rod_and_a_feeble_bracer_has_the_optimum_of_the_full_pool(tier, setup):
    """Dominance compares the numbers of two items of one pool (one tier), never "the same item a tier higher", so an item whose negatives grow is pruned as any other. A caster trio, a pool of the Rod (INT -200, mana
    -500, a 60/40 weapon), the Feeble bracer and rivals for their places; the full and the pruned pool have one best kit."""
    from test_prune import OPT, close, keys_of, optimum, prof
    from trioforge.solver.prune import prune

    rod = {**plain_record("rod", ["PRIMARY"], {"INT": -200, "MANA": -500, "HP": 30}, sv={"MAGIC": 10}), "negatives": "grow", "weapon": {"skill": "1H Blunt", "dmg": 60, "delay": 40, "bonus": None}}
    feeble = {**plain_record("feeble", ["WRIST"], {"AC": 11, "STR": -15, "AGI": -15, "DEX": -15, "WIS": 12, "INT": 12, "CHA": 12, "HP": -45, "MANA": 85}, sv={"FIRE": 10, "COLD": -10}), "negatives": "grow"}
    pool = [
        rod,
        feeble,
        plain_record("club", ["PRIMARY"], {"HP": 20, "MANA": 30}, weapon={"skill": "1H Blunt", "dmg": 30, "delay": 40, "bonus": None}),
        plain_record("wrap", ["WRIST"], {"AC": 8, "HP": 40, "MANA": 60}),
        plain_record("wrap2", ["WRIST"], {"AC": 6, "HP": 100, "MANA": 20}),
        plain_record("cap", ["HEAD"], {"HP": 50, "MANA": 70, "INT": 20}),
    ]
    items = [at_tier(item, tier, LIVE) for item in pool]
    profile = prof({"HP": 1, "MANA": 1, "AC": 1}, trio=("WIZ", "MAG", "ENC"))
    kept = prune(items, profile, tier, setup, None, OPT)
    assert close(optimum(profile, items, setup), optimum(profile, kept, setup))
    assert {"rod", "feeble"} <= {item.key for item in items} and keys_of(kept)  # (the pool held both, and something is kept)


# ---- the pet: the weapon of the Rod is the same at a tier ------------------------------------------------------------------------------------------------


def test_the_rod_of_annihilation_is_138_over_40_at_plus_11_for_a_pet_and_its_marker_changes_none_of_its_weapon_numbers():
    """A pet reads the damage and the delay of a weapon and no stat: the Rod's INT and mana mean nothing to it. Its damage is 60 at +0 and 138 at +11 (60 + 66 for the tiers + 12 for the Amplification's fifth) whether or not the item
    is marked, and a pet that is offered the Rod has the same entry."""
    from test_site_petgear import RULES as PET_RULES
    from test_site_petgear import TIERS, pool_of, record as pet_record
    from trioforge.site import petgear  # noqa: F401  (the module the pool is made by)

    rod = pet_record("w53199", "Rod of Invented Costs", slots=("PRIMARY", "SECONDARY"), weapon=("1H Blunt", 60, 40), stats={"INT": -200, "MANA": -500}, extra={"negatives": "grow"})
    plain = {key: value for key, value in rod.items() if key != "negatives"}
    marked_pool, plain_pool = pool_of(rod, tiers=TIERS), pool_of(plain, tiers=TIERS)
    entry = marked_pool.weapons[0]
    assert (entry.delay, entry.damage) == (40, {0: 60, 4: 84, 10: 120, 11: 138})
    assert plain_pool.weapons[0].damage == entry.damage and PET_RULES.has("tier.negatives_grow")
