"""The data of the Pet gear section (``trioforge.site.petgear``): the pool, the choice of the weapons at a tier, the easier ones, the haste item, the words and the file.

The items are invented; the rules are the live ones (a world with +11 as its top tier), which ``at_tier`` reads for the numbers of a tier, so a test here that states a damage reads it from there.
"""

from __future__ import annotations

import json
import random
from fractions import Fraction
from pathlib import Path

import pytest

from trioforge import pets as pet_module
from trioforge import rules as rules_module
from trioforge.classes import CLASS_CODES
from trioforge.effects.donors import access_cost
from trioforge.effects.judgment import Judgment
from trioforge.export import browser
from trioforge.model import items as item_model
from trioforge.site import content, data, petgear, view

ROOT = Path(__file__).resolve().parents[2]
RULES = rules_module.load(ROOT / "rules" / "rules.json")
BOOK = content.load_rulebook(ROOT / "rules" / "rules.json")
PETS = pet_module.load()
TIERS = (0, 4, 10, 11)
AMPLIFIED_HASTE = rules_module.amplification(RULES)["haste"]  # (the worn haste the Amplification adds at +11 to an item that has haste: 5)
CREDIT = data.Credit("data-2026-12-12", "CC BY-SA 4.0", "invented attribution")
RAID = frozenset(RULES.get("effects.raid_zones"))


def record(key, name=None, *, slots=("PRIMARY",), classes=("ALL",), weapon=None, stats=None, lore=False, level="wiki", codes=(), deity=None, tier_rule="drop", source=None, extra=None):
    """A record of the item table in the form the results have: only what differs from the table's defaults."""
    found = {"id": int(key[1:]) if key[1:].isdigit() else None, "name": name or key, "slots": list(slots), "classes": list(classes), "weight10": 20, "tier_rule": tier_rule, "evidence": {"level": level}}
    if codes:
        found["evidence"]["codes"] = list(codes)
    if weapon is not None:
        found["weapon"] = {"skill": weapon[0], "dmg": weapon[1], "delay": weapon[2], "bonus": None}
    if stats:
        found["stats"] = dict(stats)
    if lore:
        found["lore"] = True
    if deity:
        found["deity"] = list(deity)
    if source is not None:
        found["source"] = source
    if found["id"] is None:
        found["key"] = key
        del found["id"]
    found.update(extra or {})
    return found


def table(*records):
    return {"defaults": browser.ITEM_DEFAULTS, "items": list(records)}


def pool_of(*records, tiers=TIERS, quests=None):
    return petgear.build_pool(table(*records), RULES, tiers, quests=quests)


def dagger(key, damage, delay, **more):
    """A one-hander that fits either hand."""
    return record(key, more.pop("name", None), slots=("PRIMARY", "SECONDARY"), weapon=("1H Piercing", damage, delay), **more)


def great(key, damage, delay, **more):
    """A two-hander (it lists the main hand, and sometimes the off hand as well, which no setup lets it stand in)."""
    slots = more.pop("slots", ("PRIMARY",))
    return record(key, more.pop("name", None), slots=slots, weapon=("2H Blunt", damage, delay), **more)


def belt(key, haste, **more):
    return record(key, more.pop("name", None), slots=more.pop("slots", ("WAIST",)), stats={"HASTE": haste, "AC": 3}, **more)


def pick(entries, tier, trio=("WAR", "CLR", "DRU")):
    usable = set(pet_module.shared_classes(trio, PETS))
    return petgear.choose([e for e in entries if e.classes & usable], tier)


# ---- the pool ---------------------------------------------------------------------------------------------------------------------------


def test_the_pool_is_the_one_the_kits_are_made_from():
    pool = pool_of(
        dagger("w1", 10, 20),
        dagger("w2", 10, 20, level="strict"),
        dagger("w3", 10, 20, level="disputed"),
        dagger("w4", 10, 20, level="hidden"),
        dagger("w5", 10, 20, codes=("not-for-bis",)),
        dagger("w6", 10, 20, deity=("Rallos Zek",)),
        dagger("w7", 10, 20, tier_rule="spell"),
        dagger("w8", 10, 20, codes=("source-eql-tools", "wiki-marked-revamped")),  # (notes that change nothing)
        record("w9", slots=("AMMO",), weapon=("Archery", 10, 20)),  # (no slot of a place of a kit)
    )
    assert sorted(entry.key for entry in pool.weapons) == ["w1", "w2", "w8"]


def test_the_pool_is_held_to_the_kit_pool_of_the_precompute():
    from trioforge.precompute import grid

    assert petgear.WEARABLE_SLOTS == grid.WEARABLE_SLOTS
    items = [
        {"key": f"w{n}", "slots": ["PRIMARY"], "classes": ["ALL"], "deity": deity, "evidence": {"level": level, "reasons": [{"code": code} for code in codes]}}
        for n, (level, codes, deity) in enumerate(
            [("wiki", (), None), ("strict", (), None), ("disputed", (), None), ("hidden", (), None), ("wiki", ("not-for-bis",), None), ("wiki", (), ["Rallos Zek"]), ("wiki", ("not-for-default-kits",), ["Karana"])],
            start=1,
        )
    ]
    kits = {item["key"] for item in grid.pool_dicts(grid.select_items(items, ("WAR", "CLR", "DRU")), "wiki")}
    records = [record(item["key"], deity=item["deity"], level=item["evidence"]["level"], codes=[r["code"] for r in item["evidence"]["reasons"]], weapon=("1H Slashing", 10, 20)) for item in items]
    ours = {entry.key for entry in pool_of(*records).weapons}
    assert ours == kits == {"w1", "w2"}


def test_race_limits_do_not_apply_to_a_pet():
    pool = pool_of(dagger("w1", 10, 20, extra={"races": ["IKS"]}))
    assert [entry.key for entry in pool.weapons] == ["w1"]


def test_a_weapon_of_a_ranged_skill_is_in_no_hand():
    pool = pool_of(record("w1", slots=("RANGE", "PRIMARY"), weapon=("Archery", 10, 20)), record("w2", slots=("PRIMARY", "SECONDARY"), weapon=("Throwing", 10, 20)), dagger("w3", 10, 20))
    assert [entry.key for entry in pool.weapons] == ["w3"]


def test_the_hands_are_the_models_own():
    pool = pool_of(
        dagger("w1", 10, 20),  # either hand
        record("w2", slots=("PRIMARY",), weapon=("1H Blunt", 10, 20)),  # main hand only
        record("w3", slots=("SECONDARY",), weapon=("1H Blunt", 10, 20)),  # off hand only
        great("w4", 40, 40, slots=("PRIMARY", "SECONDARY")),  # (a two-hander never stands in the off hand, whatever it lists)
        record("w5", slots=("PRIMARY",), weapon=("Hand to Hand", 10, 20)),
    )
    by = {entry.key: (entry.main, entry.off, entry.two) for entry in pool.weapons}
    assert by == {"w1": (True, True, False), "w2": (True, False, False), "w3": (False, True, False), "w4": (False, False, True), "w5": (True, False, False)}


def test_only_the_classes_of_warrior_and_the_trio_count():
    entries = pool_of(
        dagger("w1", 30, 20, classes=("MNK",)),
        dagger("w2", 20, 20, classes=("WAR",)),
        dagger("w3", 10, 20, classes=("ALL",)),
        dagger("w4", 25, 20, classes=("CLR", "PAL")),
        dagger("w5", 24, 20, classes=("DRU",)),
    ).weapons
    assert pick(entries, 0).main.key == "w4"  # (w1 is a Monk's, which no pet of this trio can use; w4 is the Cleric's)
    assert pick(entries, 0, ("MNK", "CLR", "DRU")).main.key == "w1"
    assert pick(entries, 0, ("BRD", "ROG", "WIZ")).main.key == "w2"  # (a Warrior's: every pet is one)


# ---- the choice -----------------------------------------------------------------------------------------------------------------------


def test_the_best_hands_by_the_ratio_of_damage_to_delay_and_not_by_damage():
    entries = pool_of(dagger("w1", 30, 40, name="Slow"), dagger("w2", 14, 14, name="Quick"), dagger("w3", 13, 14, name="Third"), great("w4", 60, 60), great("w5", 40, 30)).weapons
    got = pick(entries, 0)
    assert (got.main.key, got.off.key, got.two.key) == ("w2", "w2", "w5")  # (Quick twice: the same weapon is two copies, and it is not Lore)


def test_a_ratio_is_compared_exactly_and_not_by_the_two_decimals_it_is_written_with():
    entries = pool_of(dagger("w1", 333, 1000, name="A"), dagger("w2", 334, 1000, name="B")).weapons
    assert petgear.ratio_text(333, 1000) == petgear.ratio_text(334, 1000) == "0.33"  # (the same text...)
    assert [e.key for e in sorted(entries, key=lambda e: e.order(0))] == ["w2", "w1"]  # (...and the greater ratio first)
    assert entries[1].ratio(0) > entries[0].ratio(0) and isinstance(entries[0].ratio(0), Fraction)


def test_a_tie_goes_to_the_greater_damage_then_the_name_then_the_key_whatever_the_order_of_the_table():
    one = [dagger("w5", 20, 10, name="Zeta"), dagger("w4", 10, 5, name="Alpha"), dagger("w3", 20, 10, name="Beta"), dagger("w2", 20, 10, name="Beta")]
    for seed in range(8):
        shuffled = one[:]
        random.Random(seed).shuffle(shuffled)
        order = [e.key for e in sorted(pool_of(*shuffled).weapons, key=lambda e: e.order(0))]
        assert order == ["w2", "w3", "w5", "w4"], (seed, order)  # (ratio 2 for all; the damage 20 before 10; Beta before Zeta, and w2 before w3 of one name)


def test_the_tier_changes_the_choice_where_the_damage_rounds_apart():
    # two weapons of the same ratio at +0 and a different one at +10: damage + damage * n * 10 // 100, never rounded up
    entries = pool_of(dagger("w1", 15, 10, name="A"), dagger("w2", 9, 6, name="B"), dagger("w3", 14, 10, name="C"), tiers=(0, 4, 10, 11)).weapons
    first = {tier: [e.key for e in sorted(entries, key=lambda e: e.order(tier))] for tier in (0, 4, 10, 11)}
    assert first[0] == ["w1", "w2", "w3"]  # 1.50 and 1.50 (the greater damage first), 1.40
    weapon_term = RULES.get("tier.amplification")  # (Release C: at the top tier the untiered damage over the divisor of the weapon term, rounded half up, comes on top of the tier's own percentage)
    for tier in (4, 10, 11):
        for e in entries:
            expected = e.damage[0] + e.damage[0] * tier * RULES.get("tier.weapon_damage_pct") // 100
            if tier >= weapon_term["tier"] and weapon_term["damage"] > 0:
                expected += (2 * e.damage[0] + weapon_term["damage"]) // (2 * weapon_term["damage"])
            assert e.damage[tier] == expected


def test_the_numbers_of_a_tier_are_the_ones_the_page_of_an_item_shows():
    original = [dagger("w1", 37, 23, name="Page"), great("w2", 101, 57, name="Great"), dagger("w3", 6, 7, name="Small")]
    entries = pool_of(*original, tiers=tuple(range(12))).weapons
    for found in entries:
        source = next(r for r in original if r["name"] == found.name)
        page = view.item_page(source, defaults=browser.ITEM_DEFAULTS, rules=RULES, book=BOOK, wiki=None if source.get("key") else ("Title", 1))
        damage_row, delay_row = page.weapon.rows
        assert [view.fmt_int(found.damage[tier]) for tier in range(12)] == list(damage_row.cells)
        assert [view.fmt_int(found.delay)] * 12 == list(delay_row.cells)
        assert found.delay == item_model.at_tier(browser.item_to_catalog(source, browser.ITEM_DEFAULTS), 11, RULES).weapon.delay


def _choose_by_order(entries, tier):
    """What :func:`petgear.choose` says, worked out with the fractions of :meth:`petgear.Entry.order` and one sort for each hand."""
    pool = [e for e in entries if tier == 0 or not e.never]
    mains = sorted((e for e in pool if e.main), key=lambda e: e.order(tier))
    offs = sorted((e for e in pool if e.off), key=lambda e: e.order(tier))
    twos = sorted((e for e in pool if e.two), key=lambda e: e.order(tier))
    main = mains[0] if mains else None
    off = petgear._first(offs, main)
    two = twos[0] if twos else None
    easy_main, easy_off = petgear.easier(main, off, mains, offs)
    easy_two = next((e for e in twos if e.easy), None) if two is not None and two.hard else None
    return petgear.Choice(main, off, two, easy_main, easy_off, easy_two)


def test_the_choice_is_the_one_the_exact_fractions_give_for_any_pool():
    rng = random.Random(7)
    names = ["Alpha", "alpha", "Beta", "Zeta", "Ångström"]
    for round_ in range(40):
        original = []
        for n in range(rng.randint(1, 30)):
            delay, damage = rng.choice([10, 14, 20, 21, 30, 35, 7]), rng.randint(1, 60)
            make = rng.choice([dagger, great])
            original.append(
                make(f"w{n + 1}", damage, delay, name=rng.choice(names), lore=rng.random() < 0.2, tier_rule=rng.choice(["drop", "drop", "never"]),
                     source=rng.choice([None, {"drops": ["Plane of Hate"]}, {"drops": ["Crushbone"]}, {"sold": ["Rivervale"]}]))
            )
        entries = pool_of(*original, tiers=TIERS).weapons
        entries_list = list(entries)
        rng.shuffle(entries_list)
        for tier in TIERS:
            assert petgear.choose(entries_list, tier) == _choose_by_order(entries_list, tier), (round_, tier)


def test_a_pool_whose_delay_is_not_above_zero_is_refused_as_it_was():
    entry = petgear.Entry(key="w1", name="Odd", classes=frozenset({"WAR"}), lore=False, main=True, off=False, two=False, hard=False, easy=True, where="", delay=0, damage={0: 5})
    with pytest.raises(ZeroDivisionError):
        petgear.choose([entry], 0)


def test_a_lore_weapon_is_not_offered_for_both_hands():
    entries = pool_of(dagger("w1", 30, 10, lore=True, name="Best"), dagger("w2", 20, 10, name="Next"), dagger("w3", 10, 10, name="Last")).weapons
    got = pick(entries, 0)
    assert (got.main.key, got.off.key) == ("w1", "w2")


def test_the_same_weapon_that_is_not_lore_may_be_in_both_hands():
    entries = pool_of(dagger("w1", 30, 10, name="Best"), dagger("w2", 20, 10, name="Next")).weapons
    got = pick(entries, 0)
    assert (got.main.key, got.off.key) == ("w1", "w1")


def test_a_lore_weapon_for_the_main_hand_alone_leaves_the_off_hand_its_own():
    entries = pool_of(record("w1", weapon=("1H Slashing", 30, 10), lore=True), dagger("w2", 20, 10), dagger("w3", 10, 10)).weapons
    got = pick(entries, 0)
    assert (got.main.key, got.off.key) == ("w1", "w2")


def test_no_weapon_for_a_hand_is_none_and_nothing_else_changes():
    got = pick(pool_of(great("w1", 40, 40)).weapons, 0)
    assert (got.main, got.off, got.two.key) == (None, None, "w1")
    got = pick(pool_of(dagger("w1", 10, 10, classes=("MNK",))).weapons, 0)
    assert (got.main, got.off, got.two) == (None, None, None)


def test_a_two_hander_is_chosen_among_two_handers_only():
    entries = pool_of(great("w1", 20, 40, name="Great"), dagger("w2", 60, 10, name="Fast")).weapons
    got = pick(entries, 0)
    assert got.two.key == "w1" and got.main.key == "w2"


# ---- how hard an item is to get -----------------------------------------------------------------------------------------------------


def where(source, quests=None):
    return petgear.source_of(source, RAID, quests)


def test_an_item_that_drops_only_in_raid_zones_is_hard():
    hard, easy, text = where({"drops": ["Veeshan's Peak", "Plane of Hate"], "mobs": [["Phara Dar"], ["Innoruuk"]]})
    assert (hard, easy) == (True, False)
    assert text == "Drops in Veeshan's Peak (Phara Dar), Plane of Hate (Innoruuk)"


@pytest.mark.parametrize(
    "source",
    [
        {"drops": ["Veeshan's Peak", "Lower Guk"]},
        {"drops": ["Chardok"], "sold": ["Qeynos"]},
        {"drops": ["Chardok"], "crafted": 2},
        {"drops": ["Chardok"], "forage": ["Kunark"]},
        {"sold": ["Qeynos"]},
        {"crafted": 1},
    ],
)
def test_an_item_with_a_place_that_is_not_a_raid_drop_is_easier(source):
    assert where(source)[:2] == (False, True)


def test_a_quest_that_names_a_raid_zone_is_one():
    assert where({"quests": ["Plane of Sky"]})[:2] == (True, False)
    assert where({"quests": ["Sebilis"]})[:2] == (True, False)


@pytest.mark.parametrize("title", ["Key to Sebilis", "Key to Sebilis Quest", "Wizard Plane of Sky Tests", "Magician Plane of Sky Tests", "The Permafrost Key", "Quest for Veeshan's Peak"])
def test_a_quest_whose_title_names_a_raid_zone_anywhere_in_it_is_a_raid_quest_whatever_its_record_says(title):
    assert where({"quests": [title]})[:2] == (True, False)
    assert where({"quests": [title]}, {title: "open"})[:2] == (True, False)
    assert petgear.names_raid_zone(title, RAID) is True


@pytest.mark.parametrize("title", ["Crusader's Tests", "A Job for Nanrum", "Dragon Scales Quest", "Planet of Fear"])
def test_a_title_that_names_no_raid_zone_is_none(title):
    assert petgear.names_raid_zone(title, RAID) is False


def test_a_quest_with_no_record_is_neither_easy_nor_hard():
    assert where({"quests": ["Crusader's Tests"]})[:2] == (False, False)  # (nothing says what it asks for: nothing is said of it)
    assert where({"quests": ["Crusader's Tests"]}, {})[:2] == (False, False)
    assert where({"quests": ["Crusader's Tests"]}, {"Another Quest": "open"})[:2] == (False, False)


def test_a_quest_whose_record_asks_for_nothing_that_only_a_raid_gives_is_easy():
    assert where({"quests": ["Crusader's Tests"]}, {"Crusader's Tests": "open"})[:2] == (False, True)
    assert where({"drops": ["Chardok"], "quests": ["Crusader's Tests"]}, {"Crusader's Tests": "open"})[:2] == (False, True)


def test_a_quest_whose_record_asks_for_an_item_that_only_a_raid_gives_is_a_raid_source():
    gated = {"Dragon Scales Quest": "gated"}
    assert where({"quests": ["Dragon Scales Quest"]}, gated)[:2] == (True, False)
    assert where({"drops": ["Chardok"], "quests": ["Dragon Scales Quest"]}, gated)[:2] == (True, False)
    assert where({"sold": ["Qeynos"], "quests": ["Dragon Scales Quest"]}, gated)[:2] == (False, True)  # (a vendor is a way that is not a raid)


@pytest.mark.parametrize("title", ["Warrior Epic Quest", "Shadow Knight Epic Quest", "Rogue Epic Quest", "Paladin Epic Quest", "Magician Epic Quest"])
def test_a_class_epic_is_never_easier_whatever_its_record_says(title):
    assert where({"quests": [title]}, {title: "open"})[:2] == (False, False)
    assert where({"quests": [title]}, {title: "gated"})[:2] == (True, False)  # (its record may say that it is gated by a raid: then it is a raid source)
    assert where({"quests": [title]})[:2] == (False, False)


def quest(title, *wants):
    return {"title": title, "wants": list(wants)}


def catalog_item(name, drops=(), sold=0, quests=0, crafted=0, foraged=0):
    return {"name": name, "sources": {"drops": [{"zone": zone, "npcs": []} for zone in drops], "sold_by": [{"zone": "Qeynos", "npc": "x"}] * sold, "quests": ["Some Quest"] * quests, "crafted": [{"container": "Forge"}] * crafted, "foraged": [{"zone": "Kunark"}] * foraged}}


def test_a_quest_is_gated_when_it_asks_for_an_item_that_comes_only_from_a_raid_zone_or_a_plane():
    items = [
        catalog_item("Group drop", ["Lower Guk"]),
        catalog_item("Raid drop", ["Chardok", "Veeshan's Peak"]),
        catalog_item("Plane drop", ["Plane of Hate"]),
        catalog_item("Raid drop and a vendor", ["Chardok"], sold=1),
        catalog_item("Raid drop and a recipe", ["Chardok"], crafted=1),
        catalog_item("Raid drop and a quest", ["Chardok"], quests=1),
        catalog_item("Raid drop and foraging", ["Chardok"], foraged=1),
        catalog_item("Twin", ["Chardok"]),
        catalog_item("Twin", ["Lower Guk"]),  # (two items of one name: the one that is not a raid drop settles it)
    ]
    quests = [
        quest("Open", "Group drop", "A thing the catalog lacks"),
        quest("Gated", "Group drop", "Raid drop"),
        quest("Plane", "Plane drop"),
        quest("Vendor", "Raid drop and a vendor", "Raid drop and a recipe", "Raid drop and a quest", "Raid drop and foraging"),
        quest("Twins", "Twin"),
        quest("Nothing asked"),
    ]
    assert petgear.quest_statuses(quests, items, RAID) == {"Open": "open", "Gated": "gated", "Plane": "gated", "Vendor": "open", "Twins": "open", "Nothing asked": "open"}


def test_a_name_is_matched_as_the_catalog_spells_it_whatever_the_case():
    assert petgear.quest_statuses([quest("Q", "raid DROP")], [catalog_item("Raid drop", ["Chardok"])], RAID) == {"Q": "gated"}


def test_a_title_that_two_records_have_is_gated_when_either_is():
    quests = [quest("Q", "Group drop"), quest("Q", "Raid drop")]
    items = [catalog_item("Group drop", ["Lower Guk"]), catalog_item("Raid drop", ["Chardok"])]
    assert petgear.quest_statuses(quests, items, RAID) == {"Q": "gated"}


def test_an_item_whose_sources_are_cut_or_unknown_is_neither():
    assert where({"drops": ["Veeshan's Peak", "Chardok", "Sebilis"], "more": {"drops": 2}})[:2] == (False, False)
    assert where(None)[:2] == (False, False)
    assert where({})[:2] == (False, False)


def test_the_words_of_a_place():
    assert where({"drops": ["Sebilis"], "mobs": [["crypt caretaker"]]})[2] == "Drops in Sebilis (crypt caretaker)"
    assert where({"drops": ["Sebilis"], "mobs": [1]})[2] == "Drops in Sebilis (various)"
    assert where({"drops": ["Sebilis"], "mobs": [0]})[2] == "Drops in Sebilis"
    assert where({"drops": ["A", "B", "C"], "mobs": [0, 0, 0], "more": {"drops": 4}})[2] == "Drops in A, B and 5 more"
    assert where({"quests": ["Q"], "sold": ["Qeynos"], "crafted": 3})[2] == "Quest: Q; Sold in Qeynos"  # (two groups at most)
    assert where({"crafted": 1})[2] == "Crafted"


def test_a_raid_zone_is_what_the_effects_layer_says_it_is():
    judgment = Judgment.from_rules(RULES)
    zones = [*sorted(RAID), "Plane of Hate", "Plane of Sky", "Lower Guk", "Kunark", "Nektropos Castle", "Planet"]
    for zone in zones:
        item = {"sources": {"drops": [{"zone": zone, "npcs": []}]}}
        raid_cost = judgment.access_cost["raid"]
        assert (access_cost(item, judgment) == raid_cost) is petgear.is_raid_zone(zone, RAID), zone


def test_where_the_best_is_hard_the_easier_one_is_offered():
    entries = pool_of(
        dagger("w1", 30, 10, name="Raid", source={"drops": ["Chardok"]}),
        dagger("w2", 20, 10, name="Group", source={"drops": ["Lower Guk"]}),
        dagger("w3", 25, 10, name="Raid too", source={"drops": ["Plane of Hate"]}),
        great("w4", 80, 40, name="Great raid", source={"drops": ["Karnor's Castle"]}),
        great("w5", 50, 40, name="Great easy", source={"sold": ["Qeynos"]}),
    ).weapons
    got = pick(entries, 0)
    assert (got.main.key, got.off.key, got.two.key) == ("w1", "w1", "w4")
    assert (got.easy_main.key, got.easy_off.key, got.easy_two.key) == ("w2", "w2", "w5")


def test_where_the_best_is_not_hard_there_is_no_easier_one():
    entries = pool_of(
        dagger("w1", 30, 10, source={"drops": ["Lower Guk"]}),
        dagger("w2", 20, 10, source={"drops": ["Lower Guk"]}),
        great("w3", 50, 40),  # (no source known: nothing is said of how hard it is)
        great("w4", 40, 40, source={"sold": ["Qeynos"]}),
    ).weapons
    got = pick(entries, 0)
    assert (got.easy_main, got.easy_off, got.easy_two) == (None, None, None)


def test_nothing_is_offered_as_easier_when_everything_is_hard():
    got = pick(pool_of(dagger("w1", 30, 10, source={"drops": ["Chardok"]}), dagger("w2", 20, 10, source={"drops": ["Sebilis"]})).weapons, 0)
    assert (got.main.key, got.easy_main, got.easy_off) == ("w1", None, None)


def test_an_item_with_no_known_way_to_get_it_is_not_offered_as_easier():
    entries = pool_of(
        dagger("w1", 30, 10, name="Raid", source={"drops": ["Chardok"]}),
        dagger("w2", 20, 10, name="No source"),  # (nothing is said of how it is had)
        dagger("w3", 15, 10, name="A quest nobody knows", source={"quests": ["Some Quest"]}),
        dagger("w4", 10, 10, name="Sold", source={"sold": ["Qeynos"]}),
    ).weapons
    got = pick(entries, 0)
    assert (got.easy_main.key, got.easy_off.key) == ("w4", "w4")


def test_a_quest_reward_is_offered_as_easier_only_through_a_record_of_its_quest_and_never_a_class_epic():
    records = [
        dagger("w1", 30, 10, name="Raid", source={"drops": ["Chardok"]}),
        dagger("w2", 25, 10, name="Epic reward", source={"quests": ["Warrior Epic Quest"]}),
        dagger("w3", 20, 10, name="Gated reward", source={"quests": ["Dragon Scales Quest"]}),
        dagger("w4", 15, 10, name="Open reward", source={"quests": ["Crusader's Tests"]}),
    ]
    quests = {"Warrior Epic Quest": "open", "Dragon Scales Quest": "gated", "Crusader's Tests": "open"}
    with_records = pick(pool_of(*records, quests=quests).weapons, 0)
    assert (with_records.easy_main.key, with_records.easy_off.key) == ("w4", "w4")
    without = pick(pool_of(*records).weapons, 0)
    assert (without.easy_main, without.easy_off) == (None, None)  # (no record of a quest, no reward of it is easier)


def test_if_no_easier_one_remains_none_is_shown():
    records = [dagger("w1", 30, 10, source={"drops": ["Chardok"]}), dagger("w2", 25, 10, source={"quests": ["Warrior Epic Quest"]}), great("w3", 60, 40, source={"drops": ["Sebilis"]}), great("w4", 50, 40, source={"quests": ["Rogue Epic Quest"]})]
    got = pick(pool_of(*records, quests={"Warrior Epic Quest": "open", "Rogue Epic Quest": "open"}).weapons, 0)
    assert (got.main.key, got.two.key) == ("w1", "w3")
    assert (got.easy_main, got.easy_off, got.easy_two) == (None, None, None)


def test_the_easier_pair_never_holds_one_lore_weapon_twice():
    entries = pool_of(
        dagger("w1", 30, 10, name="Raid", source={"drops": ["Chardok"]}),
        dagger("w2", 20, 10, name="Easy and Lore", lore=True, source={"sold": ["Qeynos"]}),
        dagger("w3", 10, 10, name="Easy", source={"sold": ["Qeynos"]}),
    ).weapons
    got = pick(entries, 0)
    assert (got.main.key, got.off.key) == ("w1", "w1")
    assert (got.easy_main.key, got.easy_off.key) == ("w2", "w3")  # (the Lore weapon is the main hand of the easier pair, so the off hand is the next one)


def test_an_easier_main_hand_does_not_repeat_the_lore_weapon_that_is_the_shown_off_hand():
    entries = pool_of(
        record("w1", name="Raid main", weapon=("1H Slashing", 40, 10), source={"drops": ["Chardok"]}),
        dagger("w2", 20, 10, name="Easy lore", lore=True, source={"sold": ["Qeynos"]}),
        dagger("w3", 15, 10, name="Easy", source={"sold": ["Qeynos"]}),
    ).weapons
    got = pick(entries, 0)
    assert (got.main.key, got.off.key) == ("w1", "w2")  # (the off hand is easy already: it stays)
    assert got.easy_main.key == "w3" and got.easy_off is None  # (w2 is the off hand shown: the easier main hand is the next one)


# ---- the haste item -----------------------------------------------------------------------------------------------------------------


def test_the_haste_item_is_the_worn_item_with_the_most_haste_at_the_tier():
    entries = pool_of(
        belt("w1", 30, name="Thirty"),
        belt("w2", 41, name="Forty-one", classes=("MNK",)),  # (a Monk's: no pet of this trio can use it)
        belt("w3", 36, name="Thirty-six"),
        record("w4", slots=("PRIMARY",), weapon=("1H Slashing", 10, 20), stats={"HASTE": 50}, name="A weapon with haste"),
        record("w5", slots=("SECONDARY",), stats={"HASTE": 50, "AC": 9}, name="A shield", extra={"item_type": "Shield"}),
        belt("w6", 0, name="None"),
    )
    usable = {"WAR", "CLR", "DRU"}
    got = {tier: petgear.choose_haste([e for e in entries.hasteners if e.classes & usable], tier) for tier in TIERS}
    assert {tier: entry.key for tier, entry in got.items()} == {0: "w3", 4: "w3", 10: "w3", 11: "w3"}
    assert [got[tier].haste[tier] for tier in TIERS] == [36, 36 + 4 * RULES.get("haste.worn_per_tier"), 36 + 10 * RULES.get("haste.worn_per_tier"), 36 + 11 * RULES.get("haste.worn_per_tier") + AMPLIFIED_HASTE]  # (+11: the 5 worn haste of the Amplification)


def test_equal_haste_goes_to_an_item_not_known_to_be_a_raid_drop_only_then_the_name():
    entries = pool_of(
        belt("w1", 40, name="A raid belt", source={"drops": ["Chardok"]}),
        belt("w2", 40, name="Z belt", source={"drops": ["Lower Guk"]}),
        belt("w3", 40, name="B belt"),
    ).hasteners
    assert petgear.choose_haste(entries, 0).key == "w3"  # (not hard: w3 and w2; B before Z)
    assert petgear.choose_haste([e for e in entries if e.key != "w3"], 0).key == "w2"


def test_no_haste_item_is_none():
    assert petgear.choose_haste(pool_of(belt("w1", 0)).hasteners, 0) is None


# ---- an item that cannot be raised -----------------------------------------------------------------------------------------------------


def test_an_item_that_can_never_be_raised_is_never_offered_above_plus_0():
    entries = pool_of(
        dagger("w1", 30, 10, name="Fixed", tier_rule="never"),
        dagger("w2", 20, 10, name="Raised"),
        great("w3", 90, 40, name="Fixed great", tier_rule="never"),
        great("w4", 10, 40, name="Raised great"),
    ).weapons
    at_0 = pick(entries, 0)
    assert (at_0.main.key, at_0.off.key, at_0.two.key) == ("w1", "w1", "w3")  # (at +0 it is what it is)
    for tier in (4, 10, 11):
        above = pick(entries, tier)
        assert (above.main.key, above.off.key, above.two.key) == ("w2", "w2", "w4"), tier


def test_a_worn_haste_item_that_can_never_be_raised_is_not_offered_above_plus_0_either():
    entries = pool_of(belt("w1", 50, name="Fixed", tier_rule="never"), belt("w2", 30, name="Raised")).hasteners
    assert petgear.choose_haste(entries, 0).key == "w1"
    assert [petgear.choose_haste(entries, tier).key for tier in (4, 10, 11)] == ["w2", "w2", "w2"]


def test_the_word_is_compared_as_a_string_so_the_code_works_before_and_after_the_catalog_has_it():
    plain = pool_of(dagger("w1", 30, 10, tier_rule="drop"), dagger("w2", 20, 10, tier_rule="fixed0"), dagger("w3", 10, 10, tier_rule="never"))
    assert {entry.key: entry.never for entry in plain.weapons} == {"w1": False, "w2": False, "w3": True}  # (the three rules there are, and the new word: a string, never a member of a list that the catalog's schema knows)


# ---- the words and the file ----------------------------------------------------------------------------------------------------------------


def lines(trio):
    return petgear.lines_of(trio, PETS)


def test_the_count_line_for_one_two_and_three_pets():
    assert lines(("MAG", "CLR", "WAR"))["count"] == "This trio can have 1 pet out at once. One set of pet gear is enough."
    two = lines(("MAG", "NEC", "CLR"))["count"]
    assert two.startswith("This trio can have 2 pets out at once (Bifurcation, a special ability, gives two pets") and two.endswith("One set of pet gear is shared by all of them: one set is enough.")
    three = lines(("MAG", "NEC", "ENC"))["count"]
    assert "3 pets out at once (the Summoner Arte" in three and "one set is enough" in three
    assert "Magician, Necromancer, Enchanter and Beastlord" in three


def test_the_who_line_names_the_three_classes_and_warrior():
    assert lines(("SHM", "SHD", "CLR"))["who"] == "Every pet can use Warrior items and the items of your three classes (Cleric, Shadow Knight and Shaman). Race limits do not apply to pets."


def test_the_kinds_of_pet_and_what_is_not_known_yet():
    kinds = lines(("MAG", "DRU", "ENC"))["kinds"]
    assert kinds[0] == "Druid pet: the second class it uses is not known yet."
    assert kinds[1].startswith("Magician pets: the water pet also uses Rogue items") and kinds[1].endswith("the Monster Summoning pet also uses Berserker items.")
    assert kinds[2] == "Enchanter pet: also uses Paladin items."
    assert lines(("SHD", "CLR", "WAR"))["kinds"] == ["Shadow Knight pet: also uses Shadow Knight items, which are already in your set."]


def test_the_slots_are_the_wikis_figure_and_not_settled():
    assert lines(("MAG", "NEC", "ENC"))["slots"] == "Pet inventory: 10 slots. This is the wiki's figure, and the exact count is not settled."


def test_the_caveats_say_what_is_not_settled():
    said = lines(("MAG", "NEC", "ENC"))
    assert '"No Pet"' in said["caveats"] and "cannot see that mark" in said["caveats"]
    assert "newer pets" in said["caveats"] and "not settled" in said["caveats"]
    assert "worn haste speeds a pet up while a pet haste spell is on" in said["haste"] and said["haste"].startswith("It is not settled")


def test_nothing_says_a_damage_per_second():
    said = lines(("MAG", "NEC", "ENC"))
    flat = " ".join([said["count"], said["who"], *said["kinds"], said["slots"], said["haste"], said["caveats"]]).lower()
    assert "per second" not in flat and "dps" not in flat
    assert said["ratio"].count("per second") == 1 and "no claim about damage per second" in said["ratio"]
    assert "easier to get" in said["ratio"] and "never offered for both hands" in said["ratio"]
    assert "raid" in said["ratio"] and "elsewhere" not in said["ratio"]  # (it says what makes a weapon easier to get: the best one cannot be had without a raid, and this one can)


def doc_of(*records, trio=("WAR", "CLR", "DRU"), slug="clr-dru-war", tiers=TIERS):
    return petgear.document(slug, trio, pool_of(*records, tiers=tiers), PETS, tiers, CREDIT)


def test_the_document_has_the_envelope_of_a_data_file_and_names_what_it_uses():
    doc = doc_of(dagger("w1", 30, 10, name="Best", source={"drops": ["Chardok"], "mobs": [["Overseer"]]}), dagger("w2", 20, 10, name="Easy", source={"sold": ["Qeynos"]}), belt("w3", 40, name="Belt"))
    assert [doc[key] for key in ("v", "release", "license", "attribution", "trio", "rules")] == [1, "data-2026-12-12", "CC BY-SA 4.0", "invented attribution", "clr-dru-war", "2026-12-14"]
    assert doc["tiers"] == [0, 4, 10, 11]
    assert doc["items"] == {"w1": ["Best", "Drops in Chardok (Overseer)"], "w2": ["Easy", "Sold in Qeynos"], "w3": ["Belt", ""]}
    rows = doc["weapons"]["11"]
    assert [row[0] for row in rows] == ["m", "o", "em", "eo"]
    assert rows[0] == ["m", "w1", 69, 10, "6.90"]  # (30 + 30 * 11 * 10 // 100 = 63 at +11, and the fifth of the untiered 30 that Release C's weapon term adds at the top tier: 6)
    assert doc["haste"]["11"] == ["w3", 40 + 11 * RULES.get("haste.worn_per_tier") + AMPLIFIED_HASTE]  # (the item has haste, so the 5 of the Amplification at +11)


def test_a_tier_the_pool_was_not_made_for_is_refused():
    with pytest.raises(ValueError, match=r"\+7"):
        petgear.document("clr-dru-war", ("CLR", "DRU", "WAR"), pool_of(dagger("w1", 3, 3), tiers=(0, 4)), PETS, (0, 7), CREDIT)


def test_a_trio_with_no_pet_class_has_no_document():
    with pytest.raises(ValueError, match="no pet"):
        petgear.document("clr-pal-war", ("CLR", "PAL", "WAR"), pool_of(dagger("w1", 3, 3)), PETS, TIERS, CREDIT)


def test_the_file_is_the_same_bytes_for_the_same_data_and_two_trios_with_one_answer_have_one_content():
    pool = pool_of(dagger("w1", 30, 10), great("w2", 50, 40), belt("w3", 40))
    one = json.loads(petgear.site_pets_json("clr-dru-war", ("CLR", "DRU", "WAR"), pool, PETS, TIERS, CREDIT))
    again = petgear.site_pets_json("clr-dru-war", ("WAR", "DRU", "CLR"), pool, PETS, TIERS, CREDIT)
    assert again == petgear.site_pets_json("clr-dru-war", ("CLR", "DRU", "WAR"), pool, PETS, TIERS, CREDIT)
    other = json.loads(petgear.site_pets_json("clr-dru-shd", ("CLR", "DRU", "SHD"), pool, PETS, TIERS, CREDIT))
    for key in ("weapons", "haste", "items", "tiers"):
        assert one[key] == other[key]  # (the same answer: a page could share the data)


def test_every_row_names_an_item_the_file_lists_and_a_key_the_page_can_link():
    doc = doc_of(dagger("w1", 30, 10), great("w2", 50, 40), belt("w3", 40), record("r-odd-1", weapon=("1H Slashing", 5, 5), extra={}))
    for rows in doc["weapons"].values():
        for _, key, damage, delay, ratio in rows:
            assert key in doc["items"] and damage > 0 and delay > 0 and ratio == petgear.ratio_text(damage, delay)
    assert all(key == "r-odd-1" or key[0] == "w" for key in doc["items"])


@pytest.mark.parametrize(("damage", "delay", "text"), [(60, 40, "1.50"), (51, 53, "0.96"), (1, 3, "0.33"), (2, 3, "0.67"), (5, 8, "0.63"), (1, 8, "0.13"), (126, 40, "3.15")])
def test_the_ratio_is_written_with_two_decimals_rounded_half_up(damage, delay, text):
    assert petgear.ratio_text(damage, delay) == text


def test_the_text_of_a_tier_is_in_the_order_of_the_page():
    doc = doc_of(dagger("w1", 30, 10, name="Best", source={"drops": ["Chardok"], "mobs": [["Overseer"]]}), dagger("w2", 20, 10, name="Easy", source={"sold": ["Qeynos"]}), belt("w3", 40, name="Belt"))
    text = petgear.render_text(doc, 4).split("\n")
    assert text[text.index("Weapons every pet can use, at +4") + 2] == "Main hand: Best, ratio 4.20 (damage 42, delay 10). Drops in Chardok (Overseer)."
    assert "Off hand: Best (a second copy), ratio 4.20 (damage 42, delay 10). Drops in Chardok (Overseer)." in text
    assert "Easier to get, main hand: Easy, ratio 2.80 (damage 28, delay 10). Sold in Qeynos." in text
    assert "Belt, 44% haste at +4." in text
    assert text[-1] == doc["lines"]["caveats"]


def test_a_tier_the_file_does_not_list_says_that_and_not_that_there_is_no_weapon():
    doc = doc_of(dagger("w1", 30, 10), belt("w2", 40))
    text = petgear.render_text(doc, 7).split("\n")
    assert text.count("Pet gear is not listed for this tier.") == 2  # (the weapons and the haste item: as the page code says it)
    assert not any(line.startswith("No weapon") or line.startswith("No worn item") for line in text)
    assert text[text.index("Weapons every pet can use, at +7") + 2] == "Pet gear is not listed for this tier."


def test_a_tier_with_no_weapon_and_no_haste_says_so():
    doc = doc_of(dagger("w1", 30, 10, classes=("MNK",)))
    text = petgear.render_text(doc, 0)
    assert "No weapon that every pet of this trio can use is listed." in text
    assert "No worn item with haste that every pet of this trio can use is listed." in text


def test_the_rows_of_the_rules_page_follow_the_file():
    rows = petgear.rules_page_rows(PETS)
    assert [row["id"] for row in rows] == [fact.id for fact in PETS.facts]
    slots = next(row for row in rows if row["id"] == "pets.slots")
    assert (slots["seal"], slots["seal_label"]) == ("player", "Player reports") and "wiki" in slots["notes"]
    open_one = next(row for row in rows if row["id"] == "pets.haste_with_spell")
    assert open_one["open"] is True and open_one["value"] == "not known yet"
    assert all(source["href"] is None for row in rows for source in row["sources"])  # (no source of these is a page with an address: the sources say so in words)
    assert {source["kind"] for row in rows for source in row["sources"]} == {"public-text"}


def test_a_pet_can_be_given_the_items_of_warrior_and_of_the_classes_of_the_trio_and_no_other():
    entries = pool_of(*[dagger(f"w{n}", 10, 10, classes=(code,)) for n, code in enumerate(CLASS_CODES, start=1)]).weapons
    usable = {e.key for e in entries if e.classes & set(pet_module.shared_classes(("MNK", "SHM", "ENC"), PETS))}
    assert usable == {f"w{CLASS_CODES.index(code) + 1}" for code in ("WAR", "MNK", "SHM", "ENC")}


def test_every_line_of_every_trio_that_has_a_pet_is_short_enough_for_the_page_code_to_take():
    """The page code refuses a line of more than 600 characters and more than 12 lines of kinds (static/ui/pets.js MOST_TEXT): the words stay well inside, for the 476 trios that have the section."""
    from itertools import combinations

    seen = 0
    for trio in combinations(CLASS_CODES, 3):
        if not pet_module.has_pet(trio, PETS):
            continue
        seen += 1
        said = petgear.lines_of(trio, PETS)
        every = [said["count"], said["who"], said["slots"], said["ratio"], said["haste"], said["caveats"], *said["kinds"]]
        assert max(len(line) for line in every) <= 500, trio
        assert 1 <= len(said["kinds"]) <= 7
    assert seen == 476
