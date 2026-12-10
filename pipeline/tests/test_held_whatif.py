"""The what-if of the held list: both other gates open, and the list alone holds.

The three gates that keep the expansion's items out of the default kits are the era list, the client's zone flags and the hand-kept alias table; the held list acts alone when the first two are open. In memory,
over the real catalog (the ladder of the catalog build, run again in memory): the patched client's zone table (``fixtures/held-zones/``) AND the expansion's era tag read as in era. Then no
item is in the default kits that is not there today, but an old-world item, which also has a source in a place that is open today (the design); the test counts those and prints them. The control is the same run
with the list taken off, in whole and in each of its two parts, which lets items in: the test asserts that it does. A fact about the live catalog: when it is made again these say what has to be held.
"""

from __future__ import annotations

import re

import frozen
import pytest
from held_helpers import (
    CHARDOK_ERAS,
    EPIC_ERAS,
    EXPANSION_ERAS,
    PATCHED_TABLE,
    catalog,  # noqa: F401 (the fixtures)
    classified,
    default_pool,
    flagged_of,
    has_a_zone_source_today,
    hand_with,
    held,  # noqa: F401
    levels,
    open_source,
    same_but_the_held_reason,
    table,  # noqa: F401
    wiki_wearables,
    ladder,  # noqa: F401
)

from trioforge.data import evidence as ev


# ---- the list holds alone ---------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("eras", [EXPANSION_ERAS, EXPANSION_ERAS + EPIC_ERAS], ids=["the expansion's tag", "the expansion's tag and the epic tags"])
def test_with_the_patched_zone_table_and_the_expansions_era_read_as_in_era_no_item_enters_the_default_kits_but_an_old_world_item(catalog, ladder, held, eras):
    today_flags, patched_flags = flagged_of(frozen.ROOT / "derived" / "client" / "zones.json"), flagged_of(PATCHED_TABLE)
    today = classified(catalog, ladder, flagged=today_flags, hand=hand_with(ladder, era_out=EXPANSION_ERAS + EPIC_ERAS), held=ev.HeldLists())
    era_in = hand_with(ladder, era_in=eras)
    open_both = classified(catalog, ladder, flagged=patched_flags, hand=era_in, held=held)
    era_only = classified(catalog, ladder, flagged=today_flags, hand=era_in, held=held)
    # the flags of the expansion's zones change nothing once the list holds them: the world with both gates open is the world with the era open alone, item for item (an item that its zones hold
    # says held-until-real where it said zones-not-in-eql: that is the reason of the same level)
    assert levels(open_both) == levels(era_only) and same_but_the_held_reason(open_both, era_only)
    # what comes in is what the era alone lets in, and each of those items has a source in a place that is open today (an old-world item, which is the design); the list names the rest
    for level in (default_pool, wiki_wearables):
        new = level(catalog, open_both) - level(catalog, today)
        elsewhere = sorted(key for key in new if not has_a_zone_source_today(today, key))
        assert elsewhere == [], f"{len(elsewhere)} item(s) come in by a source that is no place, and are not on the held list: {elsewhere[:10]}"
    old_world = sorted(wiki_wearables(catalog, open_both) - wiki_wearables(catalog, today))
    assert old_world and all(has_a_zone_source_today(today, key) for key in old_world)  # (some do come in, and it is those)
    print(f"[{'+'.join(eras)}] old-ladder wearables that come in with the era: {len(old_world)}, in the default kits: {len(default_pool(catalog, open_both) - default_pool(catalog, today))}")


# ---- the exact list of what comes in -----------------------------------------------------------------------------------------------------------------

# With the list on, the patched zone table and the era tags read as in era, these are the items that enter the default kits over today, each under the source that is open: a zone (a drop, a vendor, foraging) or
# a quest (the record of the quest table that names it as a reward). POOL_* are the wearables of the default kits; EXTRA_* are the wearables that are at wiki level but not in the default kits (a deity item
# or a note against best-in-slot). A new key anywhere, or one gone, fails the test: whoever reads the failure decides whether the new item is an old-world item (it has a source that is open today) or is to be held.
# The Chardok tags let in sixteen rewards of a quest in Stonebrunt ("Spirit Aid") that have no source in a held zone.
POOL_K = {
    "Kithicor Forest": ["w34624", "w35475", "w43101", "w43104"],
    "Nagafen's Lair": ["w142", "w144", "w145", "w146", "w471", "w472"],
    "The Hole": ["w34969"],
    "Western Plains of Karana": ["w34445"],
}
EXTRA_K = {
    "Kedge Keep": ["w42807"],
    "Lavastorm Mountains": ["w43926"],
    "Nektulos Forest": ["w16509"],
    "Rathe Mountains": ["w43457"],
    "quest": ["w217", "w283"],
}
POOL_K_E = {
    "Kithicor Forest": ["w32727", "w34624", "w35475", "w43101", "w43103", "w43104"],
    "Nagafen's Lair": ["w142", "w143", "w144", "w145", "w146", "w471", "w472"],
    "Neriak Third Gate": ["w43537"],
    "Plane of Hate": ["w43144"],
    "Steamfont Mountains": ["w596", "w601", "w32437"],
    "The Hole": ["w34969"],
    "Western Plains of Karana": ["w34445"],
}
EXTRA_K_E = {
    "East Karana": ["w44146"],
    "Kedge Keep": ["w42807"],
    "Kithicor Forest": ["w43102"],
    "Lavastorm Mountains": ["w43926"],
    "Nektulos Forest": ["w16509"],
    "Rathe Mountains": ["w43457"],
    "Steamfont Mountains": ["w600", "w602", "w43055", "w43057"],
    "The Hole": ["w52915"],
    "quest": ["w217", "w283"],
}
POOL_K_E_C = {
    "Kithicor Forest": ["w32727", "w34624", "w35475", "w43101", "w43103", "w43104"],
    "Lesser Faydark": ["w52535"],
    "Nagafen's Lair": ["w142", "w143", "w144", "w145", "w146", "w471", "w472"],
    "Neriak Third Gate": ["w43537"],
    "Plane of Hate": ["w43144"],
    "Steamfont Mountains": ["w596", "w601", "w32437"],
    "Stonebrunt Mountains": ["w35429"],
    "The Hole": ["w34969"],
    "Western Plains of Karana": ["w34445"],
    "quest": ["w17005", "w17007", "w17009", "w17010", "w17013", "w17014", "w17016", "w17017", "w17018", "w17019", "w17020", "w17021", "w17022", "w17024", "w17025", "w17026"],
}
EXTRA_K_E_C = {
    "East Karana": ["w44146"],
    "Kedge Keep": ["w42807"],
    "Kithicor Forest": ["w43102"],
    "Lavastorm Mountains": ["w43926"],
    "Nektulos Forest": ["w16509"],
    "Rathe Mountains": ["w43457"],
    "Steamfont Mountains": ["w600", "w602", "w43055", "w43057"],
    "The Hole": ["w52915"],
    "quest": ["w217", "w283", "w17027"],
}


# (w53231, the Book of Souls, is in none of the EXTRA_* since the wiki page of 2026-12-09 gives it the era tag Classic Era in the place of EpicQuests Era: it is at the level wiki today)
PINS = {
    "the expansion's tag": (EXPANSION_ERAS, POOL_K, EXTRA_K),
    "the expansion's tag and the epic tags": (EXPANSION_ERAS + EPIC_ERAS, POOL_K_E, EXTRA_K_E),
    "the expansion's tag, the epic tags and the Chardok tags": (EXPANSION_ERAS + EPIC_ERAS + CHARDOK_ERAS, POOL_K_E_C, EXTRA_K_E_C),
}


def pinned(groups) -> dict[str, str]:
    return {key: f"live-source:{source}" for source, keys in groups.items() for key in keys}


def key_order(keys):
    """The keys with the wiki's (``w`` and a number) in numeric order first, and any other key (``rlt-`` and a name, ``r`` and a number) after them in text order."""
    return sorted(keys, key=lambda key: (0, int(key[1:]), "") if re.fullmatch(r"w[0-9]+", key) else (1, 0, key))


def test_key_order_takes_a_key_that_is_not_w_and_digits_and_puts_the_numbers_in_numeric_order_first():
    """An item of the EQ Legends Tools has a key such as ``rlt-shadow-cloak``; one of them in the pool must not end the comparison with an error."""
    assert key_order(["rlt-b", "w10", "w9", "rlt-a", "r42"]) == ["w9", "w10", "r42", "rlt-a", "rlt-b"]


@pytest.mark.parametrize("name", list(PINS))
def test_the_items_that_enter_the_default_kits_with_the_list_on_are_exactly_the_pinned_ones_each_with_its_open_source(catalog, ladder, held, name):
    eras, pool, extra = PINS[name]
    today = classified(catalog, ladder, flagged=flagged_of(frozen.ROOT / "derived" / "client" / "zones.json"), hand=hand_with(ladder, era_out=EXPANSION_ERAS + EPIC_ERAS + CHARDOK_ERAS), held=ev.HeldLists())
    now = classified(catalog, ladder, flagged=flagged_of(PATCHED_TABLE), hand=hand_with(ladder, era_in=eras), held=held)
    entering = default_pool(catalog, now) - default_pool(catalog, today)
    assert {key: open_source(now, key) for key in key_order(entering)} == pinned(pool)
    elsewhere = (wiki_wearables(catalog, now) - wiki_wearables(catalog, today)) - entering
    assert {key: open_source(now, key) for key in key_order(elsewhere)} == pinned(extra)


def test_the_pin_fails_when_the_list_changes_by_one_item_in_either_direction(catalog, ladder, held):
    """The control of the test above, on the real inputs: the pool is made again from a list that has a key more or a key less. With the zones off the list the pool has hundreds of items more than the pin; with
    the key of the Gangrenous Beetle Mask (w17734, which a quest record that has no era lets in once the expansion's tag is read as in era) taken off the list it has that item more, and with the key of
    w142 (a drop in Nagafen's Lair, which the pin has) put on the list it has that item less."""
    eras, pool, _ = PINS["the expansion's tag"]
    today = classified(catalog, ladder, flagged=flagged_of(frozen.ROOT / "derived" / "client" / "zones.json"), hand=hand_with(ladder, era_out=EXPANSION_ERAS + EPIC_ERAS + CHARDOK_ERAS), held=ev.HeldLists())

    def entering(lists):
        results = classified(catalog, ladder, flagged=flagged_of(PATCHED_TABLE), hand=hand_with(ladder, era_in=eras), held=lists)
        return {key: open_source(results, key) for key in key_order(default_pool(catalog, results) - default_pool(catalog, today))}

    zones_off = entering(ev.HeldLists(items=held.items))
    assert zones_off != pinned(pool) and set(pinned(pool)) < set(zones_off)
    assert entering(held) == pinned(pool)  # (the pin is what the list lets in)
    items = dict(held.items)
    assert "w17734" in items and "w142" not in items
    without_a_key = entering(ev.HeldLists(zones=held.zones, eras=held.eras, items={key: entry for key, entry in items.items() if key != "w17734"}))
    assert without_a_key != pinned(pool) and "w17734" in without_a_key and {key: source for key, source in without_a_key.items() if key != "w17734"} == pinned(pool)
    with_a_key = entering(ev.HeldLists(zones=held.zones, eras=held.eras, items={**items, "w142": {**items["w17734"], "key": "w142", "name": next(item["name"] for item in catalog if item["key"] == "w142")}}))
    assert with_a_key != pinned(pool) and "w142" not in with_a_key and with_a_key == {key: source for key, source in pinned(pool).items() if key != "w142"}


@pytest.mark.parametrize("eras", [EXPANSION_ERAS, EXPANSION_ERAS + EPIC_ERAS], ids=["the expansion's tag", "the expansion's tag and the epic tags"])
def test_the_control_with_the_zones_off_the_list_lets_items_in_and_with_the_whole_list_off_lets_in_more(catalog, ladder, held, eras):
    """The same run, to show the tests above can fail: the 27 zones taken off the list let items of the expansion in, and the whole list off lets in the rest."""
    today_flags, patched_flags = flagged_of(frozen.ROOT / "derived" / "client" / "zones.json"), flagged_of(PATCHED_TABLE)
    today = classified(catalog, ladder, flagged=today_flags, hand=hand_with(ladder, era_out=EXPANSION_ERAS + EPIC_ERAS), held=ev.HeldLists())
    era_in = hand_with(ladder, era_in=eras)
    held_with = classified(catalog, ladder, flagged=patched_flags, hand=era_in, held=held)
    zones_off = classified(catalog, ladder, flagged=patched_flags, hand=era_in, held=ev.HeldLists(items=held.items))
    items_off = classified(catalog, ladder, flagged=patched_flags, hand=era_in, held=ev.HeldLists(zones=held.zones))
    all_off = classified(catalog, ladder, flagged=patched_flags, hand=era_in, held=ev.HeldLists())
    pools = [default_pool(catalog, results) for results in (today, held_with, zones_off, items_off, all_off)]
    wearables = [wiki_wearables(catalog, results) for results in (today, held_with, zones_off, items_off, all_off)]
    assert pools[1] < pools[2] < pools[4] and pools[1] < pools[3] <= pools[4]  # (each part of the list holds something the other does not)
    assert len(pools[2] - pools[1]) > 100 and len(wearables[2] - wearables[1]) > 100
    assert len(wearables[3] - wearables[1]) >= 1 and (wearables[4] - wearables[1]) >= (wearables[2] - wearables[1]) | (wearables[3] - wearables[1])
    print(
        f"[{'+'.join(eras)}] into the default kits (wearables) over today: with the list {len(pools[1] - pools[0])} ({len(wearables[1] - wearables[0])}), "
        f"zones off {len(pools[2] - pools[0])} ({len(wearables[2] - wearables[0])}), items off {len(pools[3] - pools[0])} ({len(wearables[3] - wearables[0])}), all off {len(pools[4] - pools[0])} ({len(wearables[4] - wearables[0])})"
    )


def test_the_flags_alone_let_items_of_the_expansion_in_without_the_zone_list_and_none_with_it(catalog, ladder, held):
    today_flags, patched_flags = flagged_of(frozen.ROOT / "derived" / "client" / "zones.json"), flagged_of(PATCHED_TABLE)
    hand = hand_with(ladder, era_out=EXPANSION_ERAS + EPIC_ERAS)
    today = classified(catalog, ladder, flagged=today_flags, hand=hand, held=ev.HeldLists())
    flags_only = classified(catalog, ladder, flagged=patched_flags, hand=hand, held=ev.HeldLists(items=held.items))
    held_flags = classified(catalog, ladder, flagged=patched_flags, hand=hand, held=held)
    moved = [key for key in today if flags_only[key]["level"] != today[key]["level"]]
    assert len(moved) > 100 and sum(1 for key in moved if flags_only[key]["level"] == "wiki") > 100
    assert levels(held_flags) == levels(today) and same_but_the_held_reason(held_flags, today)  # (with the list the flags alone change no item's level, and no reason but the hold's)
    assert 100 < sum(1 for key in today if held_flags[key] != today[key])  # (the reason of the items of the held zones is the one that says they are held)
    # the control of the comparison: it says False for a pair that differs. The flags alone with no zone list let items in (their levels differ from today's), and a pair that differs in one reason that
    # is no hold's, or in a level, is not the same either
    assert not same_but_the_held_reason(flags_only, today)
    changed = {**held_flags, moved[0]: {**held_flags[moved[0]], "reasons": [*held_flags[moved[0]]["reasons"], {"code": "not-for-bis", "seal": "model", "text": "x"}]}}
    assert not same_but_the_held_reason(changed, held_flags) and same_but_the_held_reason(held_flags, held_flags)
    lifted = {**held_flags, moved[0]: {**held_flags[moved[0]], "level": "wiki"}}
    assert not same_but_the_held_reason(lifted, held_flags)
