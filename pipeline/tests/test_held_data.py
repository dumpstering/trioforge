"""The held list of the first expansion (``fixtures/held-zones/held-2026-12-04.json``, the copy of ``rules/held.json`` of 2026-12-04 to 2026-12-11) against the real catalog (``derived/catalog.json``) and the real hand-kept rules.

Every test here states a fact about the MECHANISM of the list on the real data of that expansion (see ``held_helpers.py``: the list is the committed copy, the era tags of the expansion are read as out of era and the items'
evidence is the one the ladder gives under those rules): when the catalog is made again after a patch, these are the tests that say what has to be held. The list holds the 27 zones the patched client flags by their ids,
whatever name a source uses for them, the era tags whose items are held, and items by their own keys; a key that matches no item of the catalog fails a test, so that a rename is seen. The catalog of that world is as it
would be without the list, item for item; once the client flags the held zones the list only changes the reason an item of them gives, never a level. What the LIVE list holds is the business of ``test_held_live.py``.
"""

from __future__ import annotations

import json
import re
import shutil
from collections import Counter

import frozen
import pytest
from held_helpers import (  # noqa: F401 (the fixtures)
    CHARDOK_ERAS,
    EPIC_ERAS,
    EXPANSION_ERAS,
    EXPANSION_ZONES,
    HELD_AT_THE_BASE,
    PATCHED_TABLE,
    QUESTS_AT_THE_BASE,
    REPO,
    WEARABLE,
    base_derived,
    base_rules,
    catalog,
    classified,
    context_of,
    default_pool,
    flagged_of,
    hand_data_with,
    hand_with,
    held,
    held_places,
    is_a_place_source,
    ladder,
    open_source,
    place_context,
    rules_at_the_base,
    same_but_the_held_reason,
    table,
    table_with_the_open_zones_flagged,
    zones_open_by_the_hand_lists,
)
from held_notes import Worlds, note_problems

from trioforge.data import evidence as ev
from trioforge.data.catalog import held_content_sha256
from trioforge.data.jsonio import load_strict
from trioforge.precompute import release


# ---- the list is the 27 zones, by id -------------------------------------------------------------------------------------------------------------


def test_the_list_holds_the_27_zones_the_patched_client_flags_and_the_earlier_one_did_not_by_their_ids_and_their_names(held):
    earlier, patched = flagged_of(frozen.ROOT / "derived" / "client" / "zones.json"), flagged_of(PATCHED_TABLE)
    assert held.zone_ids == patched - earlier == set(EXPANSION_ZONES) and len(held.zones) == 27
    names = {zone["id"]: zone["name"] for zone in load_strict(PATCHED_TABLE)["zones"]}
    assert held.zones == {zone_id: names[zone_id] for zone_id in EXPANSION_ZONES}  # (the names are the client's, as the patched table has them: the two renamed rows too)


def test_the_notes_of_the_list_name_the_reason_the_ladder_gives_an_item_it_holds():
    """The ladder gives an item that its zones hold ``held-until-real`` and no longer ``zone-unreleased`` (the zones are open in the game from the day of the patch): the notes say so."""
    notes = " ".join(load_strict(HELD_AT_THE_BASE)["notes"])
    assert ev.HELD_CODE in notes and "zone-unreleased" not in notes


def test_the_list_holds_the_eras_of_the_expansion_and_of_the_chardok_revamp(held):
    """The era tags whose items no zone or key of the list reaches (a recipe in a cultural container, an item with no known source): a report would lift them with the numbers of the old game."""
    assert held.eras == {ev.era_key(tag) for tag in EXPANSION_ERAS + CHARDOK_ERAS} == {"kunark era", "chardok era", "chardok revamp era"}
    assert not held.eras & {ev.era_key(tag) for tag in EPIC_ERAS}  # (the class epics are held by their keys: the tags of the epics are out of era and the quests are open)


def eras_no_item_carries(eras, catalog) -> list[str]:
    """The eras (in any spelling) that no item of the catalog carries as an era tag, compared as the ladder compares tags (:func:`evidence.era_key`)."""
    carried = {ev.era_key(tag) for item in catalog for tag in item["era_tags"]}
    return sorted(era for era in eras if ev.era_key(era) not in carried)


def test_every_era_of_the_list_is_the_tag_of_at_least_one_item_of_the_catalog(held, catalog):
    """An era that is misspelled holds nothing and says nothing, and the loader cannot know it: it only asks for a name that ends in Era. Each era of the list is carried by an item."""
    assert len(held.eras) == 3 and eras_no_item_carries(held.eras, catalog) == []
    counts = {era: sum(1 for item in catalog if era in {ev.era_key(tag) for tag in item["era_tags"]}) for era in held.eras}
    assert min(counts.values()) >= 1, counts
    assert eras_no_item_carries([*held.eras, "Kunak Era"], catalog) == ["Kunak Era"]  # (the control: a typo is found, and a tag in another spelling is not)
    assert eras_no_item_carries(["KUNARK  era"], catalog) == []


def test_every_held_zone_is_a_row_of_the_live_table_and_on_no_hand_list_that_does_the_same_job(held, ladder, table):
    assert held.zone_ids <= {zone["id"] for zone in table}  # (a row of the live table: a list that is read without the table's ids would not say so, so it is asked here)
    hand = ev.HandLists.from_data(ladder["hand"], "this test")
    assert not held.zone_ids & (hand.unreleased_ids | hand.exists_unflagged_ids | hand.eql_only_ids)
    named = hand.unreleased_names | hand.exists_unflagged_names  # (and by a name: no name of those lists reaches a held id through the alias table)
    assert not {name for name in named if set(ladder["aliases"].get(name, ())) & held.zone_ids}


def test_a_zone_name_of_the_alias_table_that_reaches_a_held_id_is_held_through_its_id(held, ladder, catalog):
    """The wiki spells a zone as it likes (two names of one id, a short name, the name the client had before a patch renamed its row): the list never sees a name, the alias table does."""
    reaching = {name: ids for name, ids in ladder["aliases"].items() if set(ids) & held.zone_ids}
    assert len(reaching) >= 27 and {"cabilis east", "cabilis west", "cabilis", "old sebilis", "charasis", "howling stones", "firiona vie", "warsliks woods", "warslik's woods"} <= set(reaching)
    patched = ev.Context(flagged=flagged_of(PATCHED_TABLE), aliases=ladder["aliases"], hand=ev.HandLists.from_data(ladder["hand"], "this test"), held=held)
    assert all(set(ids) <= held.zone_ids for ids in reaching.values())  # (every name that reaches a held id reaches only held ids: "cabilis" is 82 and 106, both held)
    for name in reaching:
        assert ev._zone_status(name, patched)[0] == "unreleased", name
    assert {name: ev._zone_status(name, patched)[0] for name in ("firiona vie", "old sebilis", "charasis", "cabilis east", "cabilis west")} == dict.fromkeys(("firiona vie", "old sebilis", "charasis", "cabilis east", "cabilis west"), "unreleased")


def test_no_alias_mixes_a_held_id_with_one_that_is_not_held(held, ladder):
    """A name of a held id and of an id that is not held (the patched table gives two rows to the name Tomar's Terrorfields: 84, which is held, and 503, which the client does not flag) would be
    held by the first id and live by the second, were it not held whatever the other ids are. The data has none, so the rule that settles it never has to."""
    def mixed(aliases):
        return {name: ids for name, ids in aliases.items() if set(ids) & held.zone_ids and not set(ids) <= held.zone_ids}

    assert mixed(ladder["aliases"]) == {}
    assert mixed({**ladder["aliases"], "tomar's terrorfields": (84, 503)}) == {"tomar's terrorfields": (84, 503)}  # (the control: the comparison finds one)


def names_without_an_alias(aliases, held, *tables) -> list[tuple[int, str, str]]:
    """``(id, where the name is, name)`` for each held zone whose name, as the list or a zone table of the client gives it, is no alias of that id (compared as the alias table keys are: :func:`zkey`)."""
    missing = []
    for zone_id, name in held.zones.items():
        names = [("the held list", name), *((where, rows[zone_id]) for where, rows in tables)]
        missing += [(zone_id, where, text) for where, text in names if zone_id not in aliases.get(ev.zkey(text), ())]
    return missing


def rows_by_id(path_or_rows) -> dict[int, str]:
    rows = load_strict(path_or_rows)["zones"] if not isinstance(path_or_rows, list) else path_or_rows
    return {row["id"]: row["name"] for row in rows}


def test_every_held_zone_is_reached_by_an_alias_and_the_name_the_client_gives_it_is_one(held, ladder, table):
    """A source in a held zone is placed only through the alias table: a zone that no name reaches is a source that cannot be placed, and a report or a seen key would lift its item. The name is the one
    of the held list, of the committed zone table and of the patched one (the client names zone 106 Cabilis East in one and Cabilis in the others; both are aliases of it). The client repeats a name on
    an instance id, so the alias takes the held id and no other."""
    aliases = ladder["aliases"]
    reached = {zone_id for ids in aliases.values() for zone_id in ids}
    assert held.zone_ids - reached == set()
    tables = (("the committed zone table", rows_by_id(table)), ("the patched zone table", rows_by_id(PATCHED_TABLE)))
    assert names_without_an_alias(aliases, held, *tables) == []
    # (the control: the comparison finds a missing alias, and a name that reaches the id of another zone)
    smaller = {name: ids for name, ids in aliases.items() if name != "veksar"}
    assert names_without_an_alias(smaller, held, *tables) == [(109, "the held list", "Veksar"), (109, "the committed zone table", "Veksar"), (109, "the patched zone table", "Veksar")]
    assert names_without_an_alias({**aliases, "veksar": (503,)}, held, *tables)[0][0] == 109


APOSTROPHES = "`'‘’‛′´"


def spellings(name: str) -> list[str]:
    """The other ways a source writes the apostrophe of a zone name: a backtick, the typographic one, none (:func:`zkey` keeps an apostrophe as written, so each is a name of its own)."""
    return [name.replace("'", "`"), name.replace("'", "’"), name.replace("'", "")]


def plain_apostrophe(name: str) -> str:
    """The name with every apostrophe, backtick and typographic apostrophe written as the ASCII one."""
    return "".join("'" if char in APOSTROPHES else char for char in name)


def spellings_missing(aliases, held) -> list[tuple[str, str]]:
    """``(name, spelling)`` for each name of a held id, with its apostrophe written as the ASCII one, that has a spelling (the name itself, with a backtick, with the typographic apostrophe, with none) that
    is no alias of the same ids. A name is anchored by an alias of a held id that has any of the three apostrophe characters, and by a bare spelling of the same family (``warsliks wood`` beside
    ``warslik's woods``: the bare form of a possessive that a held alias of the id writes with an apostrophe)."""
    of_held = {name: tuple(ids) for name, ids in aliases.items() if set(ids) & held.zone_ids}
    wanted = {plain_apostrophe(name): ids for name, ids in of_held.items() if "'" in plain_apostrophe(name)}
    stems = {plain[: plain.index("'")] for plain in wanted if plain[plain.index("'") + 1 : plain.index("'") + 2] == "s"}  # ("warslik" of "warslik's woods")
    for name, ids in of_held.items():
        for stem in stems:
            if name.startswith(f"{stem}s") and "'" not in plain_apostrophe(name):
                wanted.setdefault(f"{stem}'{name[len(stem):]}", ids)
    return sorted({(plain, other) for plain, ids in wanted.items() for other in (plain, *spellings(plain)) if tuple(aliases.get(other, ())) != ids})


def spellings_off_the_held_id(aliases, held, *tables) -> list[tuple[int, str, tuple]]:
    """``(held id, spelling, ids)`` for each spelling of a held zone's name (the held list's and the zone tables'; with an apostrophe in it) that the alias table does not map to exactly that held id. The
    spellings are the name as written, with a backtick, with the typographic apostrophe and with none; an alias that has the same ids as its sibling but not the held id is found here."""
    found = []
    for zone_id, name in held.zones.items():
        for written in {name, *(rows[zone_id] for _, rows in tables)}:
            if not any(char in written for char in APOSTROPHES):
                continue
            plain = "".join("'" if char in APOSTROPHES else char for char in written)
            found += [(zone_id, spelled, tuple(aliases.get(ev.zkey(spelled), ()))) for spelled in (plain, *spellings(plain)) if tuple(aliases.get(ev.zkey(spelled), ())) != (zone_id,)]
    return sorted(set(found))


def test_an_alias_of_a_held_zone_with_an_apostrophe_has_its_backtick_typographic_and_bare_spellings(held, ladder, table):
    """The wiki writes Karnor`s Castle, Karnor’s Castle and Karnors Castle as well as Karnor's Castle; each is another name to the alias table, and a name that it lacks is a source that cannot be placed. Each
    spelling of the name of a held zone maps to exactly that held id (and not merely to what its sibling maps to: were the whole family moved to another zone, the siblings would agree and the zone be lost)."""
    aliases = ladder["aliases"]
    assert spellings_missing(aliases, held) == []
    assert any("'" in name and set(ids) & held.zone_ids for name, ids in aliases.items())  # (a table that has something to compare)
    tables = (("the committed zone table", rows_by_id(table)), ("the patched zone table", rows_by_id(PATCHED_TABLE)))
    assert spellings_off_the_held_id(aliases, held, *tables) == []
    assert {zone_id for zone_id, name in held.zones.items() if "'" in name} >= {84, 95, 97, 102, 108}  # (five held zones have an apostrophe in their name, and each is compared)
    smaller = {name: ids for name, ids in aliases.items() if name != "karnors castle"}  # (the controls: the comparison finds a spelling that is missing)
    assert spellings_missing(smaller, held) == [("karnor's castle", "karnors castle")]
    singular = ("warslik's wood", "warslik`s wood", "warslik’s wood")  # (the bare "warsliks wood" beside the possessives of "woods": its possessive spellings are names of the same zone)
    assert all(aliases.get(name) == (79,) for name in singular) and aliases["warsliks wood"] == (79,)
    without_singular = {name: ids for name, ids in aliases.items() if name not in singular}
    assert spellings_missing(without_singular, held) == [("warslik's wood", name) for name in singular]
    backtick_only = {name: ids for name, ids in aliases.items() if name not in ("warslik's woods", "warslik’s woods")}  # (an anchor that is no ASCII apostrophe: the backtick spelling alone)
    assert spellings_missing(backtick_only, held) == [("warslik's woods", "warslik's woods"), ("warslik's woods", "warslik’s woods")]
    assert spellings_off_the_held_id(smaller, held, *tables) == [(102, "Karnors Castle", ())]
    moved = {name: (503,) if "karnor" in name else ids for name, ids in aliases.items()}  # (the whole family on another zone: the siblings agree, the held zone is lost)
    assert spellings_missing(moved, held) == [] and [zone_id for zone_id, *_ in spellings_off_the_held_id(moved, held, *tables)] == [102] * 4
    both = {**aliases, "karnor`s castle": (102, 503)}  # (a spelling that reaches the held id and another)
    assert spellings_off_the_held_id(both, held, *tables) == [(102, "Karnor`s Castle", (102, 503))]


def folded(name: str) -> str:
    """A zone name for comparison with every apostrophe, backtick and typographic apostrophe left out, after the normalization of the alias table."""
    return "".join(char for char in ev.zkey(name) if char not in APOSTROPHES)


def held_zone_names(held, ladder, *tables) -> set[str]:
    """The names of the held zones in the folded form: the held list's, the zone tables', and every alias that reaches a held id."""
    names = [*held.zones.values(), *(rows[zone_id] for rows in tables for zone_id in held.zones), *(name for name, ids in ladder["aliases"].items() if set(ids) & held.zone_ids)]
    return {folded(name) for name in names}


def exists_names_that_open_a_held_zone(hand_data, aliases, held_names) -> list[str]:
    """The names on the exists lists that the alias table does not know and that, with the apostrophes left out, are the name of a held zone: the alias table is the only place a name is turned into a
    held id, so such a name would open a zone that the list holds."""
    return sorted(
        name
        for entry in hand_data["exists_unflagged_zones"]
        for name in entry["names"]
        if ev.zkey(name) not in aliases and folded(name) in held_names
    )


def test_no_name_on_the_exists_lists_that_the_alias_table_does_not_know_is_the_name_of_a_held_zone(held, ladder, table):
    """A name on ``exists_unflagged_zones`` that the alias table maps is held by its id when the id is held (the ladder asks the held list first). A name that the table does not map would open the zone
    by its spelling alone, so none may be a held zone's name or alias, with the apostrophes left out: ``Karnors Castle`` and ``Karnor`s Castle`` are ``Karnor's Castle``."""
    names = held_zone_names(held, ladder, rows_by_id(table), rows_by_id(PATCHED_TABLE))
    assert {"karnors castle", "veksar", "old sebilis", "cabilis"} <= names
    unaliased = [name for entry in ladder["hand"]["exists_unflagged_zones"] for name in entry["names"] if ev.zkey(name) not in ladder["aliases"]]
    assert unaliased and exists_names_that_open_a_held_zone(ladder["hand"], ladder["aliases"], names) == []
    # (the controls: an entry with the name of a held zone that the table does not know, however it is spelled, is found; one that it knows, or a name that is no held zone's, is not)
    smaller = {name: ids for name, ids in ladder["aliases"].items() if "karnor" not in name and "veksar" not in name}
    for spelled in ("Karnors Castle", "Karnor`s Castle", "Karnor’s Castle", "KARNOR'S CASTLE", "The Veksar"):
        entry = {"names": [spelled], "ids": [], "seal": "developer", "source": [], "date": "2026-12-04"}
        assert exists_names_that_open_a_held_zone({"exists_unflagged_zones": [entry]}, smaller, names) == [spelled], spelled
        assert exists_names_that_open_a_held_zone({"exists_unflagged_zones": [entry]}, ladder["aliases"], names) == []
    assert exists_names_that_open_a_held_zone({"exists_unflagged_zones": [{"names": ["Tutorial"]}]}, smaller, names) == []


#: the 80 zones that the client of 2026-11-17 flags, by id: the zones that the alias table may reach and the client flags are these and the held ones
FLAGGED_BEFORE_THE_PATCH = frozenset(
    {*range(1, 7), *range(8, 26), *range(27, 43), *range(44, 53), *range(54, 77), 80, 98, 99, 100, 101, 888, 900, 901} - {26, 43, 53}
)  # fmt: skip


def flagged_ids_reached_by_no_list(aliases, flagged, held) -> list[int]:
    """The client zone ids that an alias reaches and the client flags that are neither one of the pinned ones nor held: a zone of a patch that the alias table already maps, and nothing holds."""
    reached = {zone_id for ids in aliases.values() for zone_id in ids}
    return sorted(zone_id for zone_id in reached & flagged if zone_id not in FLAGGED_BEFORE_THE_PATCH and zone_id not in held.zone_ids)


def flag_changes_not_accounted_for(flagged, held) -> tuple[list[int], list[int]]:
    """``(unflagged, new)``: the pinned ids that the table does not flag, and the ids that it flags that are neither pinned nor held. A table is as the list expects when both are empty: the 80 are flagged, and
    what is flagged besides them is held, all of the held ids (the table of the patch) or none (the table of today) or any of them."""
    return sorted(FLAGGED_BEFORE_THE_PATCH - flagged), sorted(flagged - FLAGGED_BEFORE_THE_PATCH - held.zone_ids)


def test_every_zone_that_an_alias_reaches_and_the_client_flags_is_one_of_the_80_it_flagged_before_the_patch_or_is_held(held, ladder, table):
    """A new zone that the client flags and an alias already reaches would be a live source with the numbers of the old game. The 80 are pinned here (they are the earlier client's flags), and a zone of a patch is
    held by the list or the test fails: the one reading of the table that says which zones a patch adds. The live table is read against the held ids, so the test holds whichever table the checkout has: today's
    (the held zones are not flagged) or the patched one (they are), with a zone that the client has lost the flag of and the live hand lists keep open counted as flagged (Veeshan's Peak since the client of 2026-12-14); both are also read from their own copies, so that neither passes by being the live one."""
    earlier = flagged_of(frozen.ROOT / "derived" / "client" / "zones.json")
    assert len(FLAGGED_BEFORE_THE_PATCH) == 80 and FLAGGED_BEFORE_THE_PATCH == earlier
    live, patched = frozenset(zone["id"] for zone in table if zone["flagged"]), flagged_of(PATCHED_TABLE)
    live |= zones_open_by_the_hand_lists(held.zone_ids)  # (the live table lost the flag of Veeshan's Peak with the client of 2026-12-14, and the live hand lists say the zone exists: it is read as flagged, as the ladder reads it)
    assert patched == FLAGGED_BEFORE_THE_PATCH | held.zone_ids  # (the patch flags the 27 held zones and no other)
    for flagged in (live, earlier, patched):
        assert flag_changes_not_accounted_for(flagged, held) == ([], [])
        assert flagged_ids_reached_by_no_list(ladder["aliases"], flagged, held) == []
    assert live in (earlier, patched)  # (the live table is one of the two: a table that flags some other mix of the held zones is a patch that this test has not been told of)
    # (the controls: an alias to a zone that a later client flags and nothing holds is found, and a held one is not; a flag that is lost, or a flag that is new, is found whichever table is live)
    assert flagged_ids_reached_by_no_list({**ladder["aliases"], "new zone": (110,)}, live | {110}, held) == [110]
    assert flagged_ids_reached_by_no_list({**ladder["aliases"], "new zone": (110,)}, live | {110}, ev.HeldLists(zones={**held.zones, 110: "New Zone"})) == []
    assert flag_changes_not_accounted_for(live | {110}, held) == ([], [110]) and flag_changes_not_accounted_for(live | {110}, ev.HeldLists(zones={**held.zones, 110: "New Zone"})) == ([], [])
    assert flag_changes_not_accounted_for(live - {1}, held) == ([1], []) and flag_changes_not_accounted_for(patched - {1, 80}, held) == ([1, 80], [])


def test_the_reading_of_the_live_flags_passes_on_a_copy_of_the_checkout_that_holds_the_patched_table_and_fails_on_a_new_flagged_zone_that_an_alias_reaches(held, ladder, tmp_path):
    """The live table is read from the file ``derived/client/zones.json``; here the file of a copy of the checkout holds the patched table (``fixtures/held-zones/zones.json``), and then the same table with one more
    flagged row that an alias reaches and the list does not hold."""
    copy = tmp_path / "client"
    copy.mkdir()
    shutil.copyfile(PATCHED_TABLE, copy / "zones.json")
    rows = load_strict(copy / "zones.json")["zones"]
    flagged = frozenset(zone["id"] for zone in rows if zone["flagged"])
    assert flagged == FLAGGED_BEFORE_THE_PATCH | held.zone_ids and flag_changes_not_accounted_for(flagged, held) == ([], [])
    assert flagged_ids_reached_by_no_list(ladder["aliases"], flagged, held) == []
    reached = next(zone for zone in rows if not zone["flagged"] and zone["id"] not in held.zone_ids and any(zone["id"] in ids for ids in ladder["aliases"].values()))
    more = frozenset(zone["id"] for zone in rows if zone["flagged"] or zone is reached)
    assert flag_changes_not_accounted_for(more, held) == ([], [reached["id"]])
    assert flagged_ids_reached_by_no_list(ladder["aliases"], more, held) == [reached["id"]]


def only_unknown_era_tag(summary) -> bool:
    return set(summary["unknown_era_tags"]) == {"Unknown Era"}


def test_the_summary_of_the_committed_catalog_knows_every_era_tag_but_one():
    """An era tag that no list reads is ignored and reported: on a page with an open source an unknown tag makes the item ``wiki``. A tag that a pull brings must fail a test, so it is read in a list or
    on purpose left out. Today the one tag no list reads is ``Unknown Era``, on two items that are kept out of best-in-slot."""
    summary = load_strict(REPO / "derived" / "catalog-summary.json")
    assert only_unknown_era_tag(summary), summary["unknown_era_tags"]
    hand = ev.load_hand_lists(REPO / "rules" / "hand-lists.json")
    assert not {ev.era_key(tag) for tag in summary["unknown_era_tags"]} & (hand.in_era | hand.out_of_era)  # (the summary and the lists agree)
    assert not only_unknown_era_tag({"unknown_era_tags": {"Unknown Era": 2, "Zorblax Era": 1}}) and not only_unknown_era_tag({"unknown_era_tags": {}})  # (the controls: a new tag, and none, are found)


# ---- the items of the list ----------------------------------------------------------------------------------------------------------------------


def stale_entries(held, catalog) -> list[str]:
    """The keys of the list that no item of the catalog has, and those whose name is not the name of the item with that key: a rename of a page is seen here."""
    names = {item["key"]: ev.title_key(item["name"]) for item in catalog}
    return [key for key, entry in held.items.items() if names.get(key) != ev.title_key(entry["name"])]


def test_every_held_item_is_an_item_of_the_catalog_under_the_name_the_list_gives(held, catalog):
    assert held.items and stale_entries(held, catalog) == []


def test_an_entry_that_matches_no_item_or_names_another_one_is_found(held, catalog):
    key = next(iter(held.items))
    gone = ev.HeldLists(items={**held.items, "w999999999": {**held.items[key], "key": "w999999999"}})
    renamed = ev.HeldLists(items={key: {**held.items[key], "name": "Another Name"}})
    assert stale_entries(gone, catalog) == ["w999999999"] and stale_entries(renamed, catalog) == [key]


@pytest.fixture(scope="module")
def held_set(catalog, base_rules, base_derived):
    """Every item that no kit may hold, as the release check names them (by their zones, their eras and their keys), under the rules of the base."""
    return frozenset(release.held_items(base_rules, base_derived, {"items": catalog}))


def what_the_list_does_that_it_must_not(catalog, ladder, held, rows, held_set, hand=None) -> list[str]:
    """What is wrong with the recorded evidence of ``catalog`` when the ladder is run over it with the zone table ``rows`` (the live one) and the list ``held``: ``[]`` when nothing is.

    The list is made to act when the other gates open. While the client does not flag the held zones the catalog is as it would be without the list, item for item; once it does, the items of those zones say
    ``held-until-real`` in the place of the reasons their closed zones gave, and that is all that may change: no level moves (an item with an open source keeps its level, an item with none stays out of the kits), and no
    item that the release check holds is in the default kits, as recorded or as the ladder gives it. ``hand`` is the hand lists the ladder reads (the live ones when none is given)."""
    recorded = {item["key"]: item["evidence"] for item in catalog}
    flagged, hand = frozenset(zone["id"] for zone in rows if zone["flagged"]), hand or ev.HandLists.from_data(ladder["hand"], "this test")
    given = classified(catalog, ladder, flagged=flagged, hand=hand, held=held)
    problems = [f"{key} is {recorded[key]['level']} as recorded and {given[key]['level']} with the list" for key in recorded if given[key]["level"] != recorded[key]["level"]]
    if not same_but_the_held_reason(given, recorded):
        problems.append("a reason other than the held one changed")
    problems += [f"{key} is held and recorded as {recorded[key]['level']}" for key in sorted(held_set) if recorded[key]["level"] in ("strict", "wiki")]
    problems += [f"{key} is held and in the default kits" for key in sorted(held_set & (default_pool(catalog, recorded) | default_pool(catalog, given)))]
    return problems


def test_the_catalog_has_no_held_item_in_the_default_kits_and_the_list_moves_no_level_in_it(catalog, ladder, held, table, held_set):
    """With the live zone table, whichever it is: today's (the catalog is as it would be without the list) or the patched one (the items of the held zones give another reason, and no more)."""
    recorded = {item["key"]: item["evidence"] for item in catalog}
    table = table_with_the_open_zones_flagged(table, held.zone_ids)  # (the zone that the client lost the flag of and the live hand lists keep open is read as flagged: see held_helpers)
    assert what_the_list_does_that_it_must_not(catalog, ladder, held, table, held_set) == []
    assert all(recorded[key]["level"] not in ("strict", "wiki") for key in held.items) and len(held_set) > 1000
    flagged = frozenset(zone["id"] for zone in table if zone["flagged"])
    if flagged == FLAGGED_BEFORE_THE_PATCH:  # (today's table: the list changes nothing at all)
        assert classified(catalog, ladder, flagged=flagged, hand=ev.HandLists.from_data(ladder["hand"], "this test"), held=held) == recorded


def test_the_same_holds_on_a_copy_of_the_checkout_whose_live_table_is_the_patched_one_and_a_fault_is_found_on_either_table(catalog, ladder, held, held_set, table, tmp_path):
    """The live table is the file ``derived/client/zones.json``; in a copy of the client folder it is the patched table, which flags the 27 held zones: the check passes there (the items of those zones give the
    reason ``held-until-real``, 1,000 and more of them); and on either table a fault put in is found: the tags of the expansion read as in era with a list that holds no era and no item (the items of those tags
    reach the kits), and a catalog that records every held item at wiki."""
    copy = tmp_path / "client"
    copy.mkdir()
    shutil.copyfile(PATCHED_TABLE, copy / "zones.json")
    patched = load_strict(copy / "zones.json")["zones"]
    assert frozenset(zone["id"] for zone in patched if zone["flagged"]) == FLAGGED_BEFORE_THE_PATCH | held.zone_ids
    assert what_the_list_does_that_it_must_not(catalog, ladder, held, patched, held_set) == []
    hand = ev.HandLists.from_data(ladder["hand"], "this test")
    flagged = frozenset(zone["id"] for zone in patched if zone["flagged"])
    before = classified(catalog, ladder, flagged=flagged_of(frozen.ROOT / "derived" / "client" / "zones.json"), hand=hand, held=held)  # (the table before the patch, the live one until the client of 2026-12-09)
    assert sum(given != before[key] for key, given in classified(catalog, ladder, flagged=flagged, hand=hand, held=held).items()) > 1000, "(the patched table does change the reasons: the check reads it)"
    opened = hand_with(ladder, era_in=EXPANSION_ERAS + EPIC_ERAS)
    zones_only = ev.HeldLists(zones=held.zones)
    planted = [{**item, "evidence": {**item["evidence"], "level": "wiki"}} if item["key"] in held_set else item for item in catalog]
    for rows in (table, patched):
        found = what_the_list_does_that_it_must_not(catalog, ladder, zones_only, rows, held_set, hand=opened)
        assert any(line.endswith(" with the list") for line in found) and any(line.endswith(" is held and in the default kits") for line in found), found[:5]
        found = what_the_list_does_that_it_must_not(planted, ladder, held, rows, held_set)
        assert any(" is held and recorded as wiki" in line for line in found) and any(line.endswith(" is held and in the default kits") for line in found), found[:5]


# ---- the classification of today is the same with the list and without it ---------------------------------------------------------------------------


def test_with_the_frozen_zone_table_the_classification_of_every_item_is_the_same_with_the_list_and_without_it(catalog, ladder, held):
    today = flagged_of(frozen.ROOT / "derived" / "client" / "zones.json")
    hand = hand_with(ladder, era_out=EXPANSION_ERAS + EPIC_ERAS)
    without = classified(catalog, ladder, flagged=today, hand=hand, held=ev.HeldLists())
    assert classified(catalog, ladder, flagged=today, hand=hand, held=held) == without
    assert len(without) == len(catalog) > 10_000 and Counter(r["level"] for r in without.values())["wiki"] > 5_000  # (a ladder that has something to compare)


# ---- the items no zone holds ---------------------------------------------------------------------------------------------------------------------------


def test_every_reward_of_a_class_epic_quest_that_is_not_in_the_default_kits_today_is_held_and_so_is_the_berserkers_axe(catalog, held, ladder):
    """The class epic weapons are out of the default kits by their era tags alone (Epics Era, EpicQuests Era), which the hand lists read as out of era, and the game changed them. A quest the table puts
    in an open zone would let one in as soon as the tags were read as in era, so each is held by its key. The Berserker's axe has a page that links its quest, and the quest table has no row for it."""
    rewards = {ev.title_key(name) for quest in load_strict(QUESTS_AT_THE_BASE)["quests"] if quest["title"].endswith("Epic Quest") for name in quest["rewards"]}
    epics = {item["key"] for item in catalog if ev.title_key(item["name"]) in rewards and WEARABLE & set(item["slots"]) and item["evidence"]["level"] not in ("strict", "wiki")}
    axe = next(item for item in catalog if item["name"] == "Kerasian Axe of Ire")
    assert len(epics) >= 25 and "w56873" == axe["key"] and axe["classes"] == ["BER"] and axe["sources"]["quests"] == ["Berserker Epic Quest"]
    assert (epics | {axe["key"]}) <= set(held.items)


def test_a_held_item_is_named_for_why_it_is_held_and_is_a_wearable_dated_in_the_life_of_the_list(held, catalog):
    version = load_strict(HELD_AT_THE_BASE)["version"]
    for key, entry in held.items.items():
        assert entry["seal"] == "model" and entry["note"].strip() and entry["source"], key
        assert "2026-12-04" <= entry["date"] <= version, key  # (an entry is dated by the day its key went on the list; a mended note changes neither that date nor the version)
    items = {item["key"]: item for item in catalog}
    assert all(WEARABLE & set(items[key]["slots"]) for key in held.items)  # (only what a kit can hold is on the list)


def test_no_entry_is_a_zone_item_in_disguise_and_the_only_keys_that_the_zones_hold_as_well_are_class_epic_rewards(held, catalog, ladder, base_derived, tmp_path):
    """A key is for an item that no zone holds. The zone way of the release check (``release.held_items``) names an item that its zones hold, and is asked here with the era tags of the expansion
    read as in era (the day the zones open, when the second gate opens as well). A key that it names too is redundant while its zones are held. The two items of the quest record "Scholar Darnath's Help" and the
    four items that drop in a held zone and are linked by an epic quest are keys because an OPEN quest links them: the zones do not hold them. The class epic rewards whose quest giver stands in a held zone are
    held by the zones as well, and keep their keys for the rework of the epics."""
    rules = rules_at_the_base(tmp_path / "rules")
    (rules / "hand-lists.json").write_text(json.dumps(hand_data_with(ladder, era_in=EXPANSION_ERAS + EPIC_ERAS + CHARDOK_ERAS)), encoding="utf-8")
    named = release.held_items(rules, base_derived, {"items": catalog})
    by_zones = {key for key, why in named.items() if why.startswith("held by its zones")}
    assert not by_zones & {"w17734", "w648", "w34294", "w42726", "w43072", "w43465"}
    redundant = set(held.items) & by_zones
    assert redundant and all(held.items[key]["note"].startswith("Reward of the ") and "Epic Quest" in held.items[key]["note"] for key in redundant), sorted(redundant)
    print(f"keys that the zones hold as well, with the tags in era: {len(redundant)}")


# ---- the items that only a quest record lets in -----------------------------------------------------------------------------------------------------


def test_an_item_of_a_held_zone_that_only_a_quest_record_lets_in_is_held_by_its_key(catalog, ladder, held):
    """A drop in a held zone is no live source, but a quest record that names the item (a reward, in a zone that is open) is one, whatever the record's era: with the expansion's tags read as in
    era such an item would be in the default kits through the record alone, with the classic numbers of its page. With the zones on the list and its keys off, every wearable that comes in by a
    quest record alone and has a place in a held zone is on the list by its key."""
    patched, today = flagged_of(PATCHED_TABLE), flagged_of(frozen.ROOT / "derived" / "client" / "zones.json")
    era_in = hand_with(ladder, era_in=EXPANSION_ERAS + EPIC_ERAS + CHARDOK_ERAS)
    before = classified(catalog, ladder, flagged=today, hand=hand_with(ladder, era_out=EXPANSION_ERAS + EPIC_ERAS + CHARDOK_ERAS), held=ev.HeldLists())
    after = classified(catalog, ladder, flagged=patched, hand=era_in, held=ev.HeldLists(zones=held.zones))  # (the zones on the list, the keys off)
    items, places = {item["key"]: item for item in catalog}, place_context(catalog, ladder)
    in_by_a_record = sorted(
        key for key, item in items.items()
        if WEARABLE & set(item["slots"]) and after[key]["level"] in ("strict", "wiki") and before[key]["level"] not in ("strict", "wiki")
        and not is_a_place_source(open_source(after, key)) and held_places(item, places, held)
    )  # fmt: skip
    assert {"w17734", "w648"} <= set(in_by_a_record)  # (the Gangrenous Beetle Mask and the Supple Scale Armband: the record "Scholar Darnath's Help" has no era)
    assert [key for key in in_by_a_record if key not in held.items] == []


# ---- the version of the list and what it holds ----------------------------------------------------------------------------------------------------


#: the version of the list and the hash that the catalog records for what it holds (:func:`trioforge.data.catalog.held_content_sha256`: the zone ids, the era tags, the item keys and their seals). The version is the day
#: one of those last changed, so the two move together: a change of what the list holds names a new version here and the new hash, and a new version with nothing changed is found as well.
PINNED_VERSION_AND_CONTENT = ("2026-12-04", "d446c4d82edd1a2b96cc8c50eb0581c05fc4393d6e7925587f3480a0aff2d03b")


def test_the_version_of_the_list_and_the_hash_of_what_it_holds_move_together(held):
    version = load_strict(HELD_AT_THE_BASE)["version"]
    assert (version, held_content_sha256(held)) == PINNED_VERSION_AND_CONTENT
    # (the controls: what the list says does not move the hash, and what it holds does)
    noted = ev.HeldLists(zones={zone_id: "Another Name" for zone_id in held.zones}, items={key: {**entry, "name": "Another", "note": "another note", "date": "2027-01-01"} for key, entry in held.items.items()}, eras=held.eras)
    assert held_content_sha256(noted) == held_content_sha256(held)
    key = next(iter(held.items))
    sealed = ev.HeldLists(zones=held.zones, items={**held.items, key: {**held.items[key], "seal": "developer"}}, eras=held.eras)
    assert held_content_sha256(sealed) != held_content_sha256(held)
    assert held_content_sha256(ev.HeldLists(zones=held.zones, items={k: v for k, v in held.items.items() if k != key}, eras=held.eras)) != held_content_sha256(held)


def test_the_version_note_says_what_moves_the_version_and_what_a_note_mend_leaves_alone():
    note = top_note("version")
    assert "zone id, an era tag, an item key or a seal" in note and "neither the version nor the date of an entry" in note and "the day its key went on the list" in note


# ---- the notes at the top of the list -------------------------------------------------------------------------------------------------------------


def top_note(name: str, after: str = ":") -> str:
    """The note of ``rules/held.json`` that begins ``<name>`` and ``after`` (they are what a reader of the file is told, and the file is part of the catalog's hash)."""
    return next(note for note in load_strict(HELD_AT_THE_BASE)["notes"] if note.startswith(f"{name}{after} "))


def era_held_keys(catalog, ladder, held, flagged, tags) -> set[str]:
    """The keys of the items that the era hold names (:func:`evidence.held_by_era`) with ``tags`` read as in era."""
    context = context_of(catalog, ladder, flagged=flagged, hand=hand_with(ladder, era_in=tags), held=held)
    return {item["key"] for item in catalog if ev.held_by_era(item, context)}


def test_the_eras_note_says_what_an_open_source_is_that_the_set_changes_with_the_tags_and_that_the_hold_acts_whatever_the_client_flags(catalog, ladder, held):
    """No open source is no ``live-source:`` reason of the ladder, and a quest that is out of era or a recipe that needs an out-of-era ingredient is none: reading era tags as in era opens them, so the
    set of items that an era holds is smaller. The hold acts whatever the client flags, which the note shows with an item that a seen key lifts (the zones of its drop are not flagged by today's table)."""
    note = top_note("eras")
    assert "live-source:" in note and "out-of-era ingredient" in note and "whatever the client flags" in note
    today = flagged_of(frozen.ROOT / "derived" / "client" / "zones.json")
    none, kunark, expansion = (era_held_keys(catalog, ladder, held, today, tags) for tags in ([], EXPANSION_ERAS, EXPANSION_ERAS + EPIC_ERAS))
    assert expansion < kunark < none  # (each set of tags read as in era opens quests and recipes that the one before kept shut: the sets are nested and smaller)
    key = re.search(r"\bw[0-9]+\b", note).group(0)
    item = next(item for item in catalog if item["key"] == key)
    seen = {"seen_keys": {key}, "flagged": today, "hand": hand_with(ladder)}
    evidence = ev.classify(item, context_of(catalog, ladder, held=held, **seen))
    assert evidence["level"] == "hidden" and [reason["code"] for reason in evidence["reasons"]] == ["held-until-real"] and key in none
    assert ev.classify(item, context_of(catalog, ladder, held=ev.HeldLists(zones=held.zones), **seen))["level"] == "strict"  # (the control: without the era hold and the keys the seen key lifts it)


def test_the_zones_note_says_the_zones_change_nothing_while_the_client_does_not_flag_them_and_the_keys_and_eras_act_all_the_same(catalog, ladder, held):
    """With every item seen, reported and listed, the committed client's world with the zones of the list alone is the world with no list; the keys and the eras are what make the difference."""
    note = top_note("zones")
    assert "the keys and the eras below act whatever the client flags" in note and ev.HELD_CODE in note
    assert "the zones change nothing in the ladder" in note and "the release check counts every held id" in note  # (the release check does not ask the client: it names the items of every held id, flagged or not)
    today = flagged_of(frozen.ROOT / "derived" / "client" / "zones.json")
    keys = frozenset(item["key"] for item in catalog)
    lifted = {"flagged": today, "hand": hand_with(ladder), "seen_keys": keys, "community_keys": keys, "catalog_keys_allowed": keys}
    nothing, zones_only, full = (classified(catalog, ladder, held=lists, **lifted) for lists in (ev.HeldLists(), ev.HeldLists(zones=held.zones), held))
    assert zones_only == nothing
    differing = {key for key in nothing if full[key] != nothing[key]}
    assert "w147" in differing and differing <= set(held.items) | era_held_keys(catalog, ladder, held, today, [])


def test_the_note_on_releasing_a_zone_says_what_stays_held_when_the_zone_comes_off(catalog, ladder, held):
    """With a zone taken off the list its drops, foraging and vendors are a live source (the client flags it), so the item that has one is held by neither its zones nor its era; the tag read as out of era still
    keeps it out of the kits. A quest whose era is read as out of era is no live source, so an item whose only source in the zone is such a quest stays held by its era (or by another held zone). An item that
    no zone holds and that carries a listed tag stays held, and so does an item held by its key. The era hold is not a second gate that a zone's release opens."""
    note = top_note("To release a zone", ",")
    assert "second gate" not in note and "stays held until its era comes off eras" in note and "held by its key stays held until its key comes off" in note
    assert "a drop, a foraging place or a vendor in it is then a live source" in note and "A quest whose era is read as out of era is no live source" in note and "w16417" in note
    east_cabilis = {zone_id for zone_id, name in held.zones.items() if ev.zkey(name) in ("cabilis", "cabilis east", "east cabilis")} & set(ladder["aliases"]["east cabilis"])
    quest_only = next(item for item in catalog if item["key"] == "w16417")  # (Iron Cudgel of the Channeler: its one source is a quest of East Cabilis, with the era tag Kunark Era)
    assert east_cabilis == {106} and quest_only["sources"]["quests"] and not any(quest_only["sources"].get(kind) for kind in ("drops", "foraged", "sold_by", "crafted")) and "w16417" not in held.items
    quest_released = ev.HeldLists(zones={zone_id: name for zone_id, name in held.zones.items() if zone_id not in east_cabilis}, items=held.items, eras=held.eras)
    shut = context_of(catalog, ladder, flagged=flagged_of(PATCHED_TABLE), hand=hand_with(ladder, era_out=EXPANSION_ERAS), held=quest_released)
    assert ev.held_by_zones(quest_only, shut) == () and ev.held_by_era(quest_only, shut) == ("Kunark Era",) and ev.classify(quest_only, shut)["level"] == "hidden"  # (the zone is off, and the era holds it)
    opened = context_of(catalog, ladder, flagged=flagged_of(PATCHED_TABLE), hand=hand_with(ladder, era_in=EXPANSION_ERAS), held=quest_released)
    assert ev.held_by_era(quest_only, opened) == () and ev.classify(quest_only, opened)["level"] == "wiki"  # (with the tag read as in era the quest is open and nothing holds it)
    items, patched = {item["key"]: item for item in catalog}, flagged_of(PATCHED_TABLE)
    released = ev.HeldLists(zones={zone_id: name for zone_id, name in held.zones.items() if zone_id != 102}, items=held.items, eras=held.eras)  # (Karnor's Castle comes off)
    karnor = items["w147"]  # (Blood Ember Boots drops only in Karnor's Castle and carries Kunark Era)
    in_era = context_of(catalog, ladder, flagged=patched, hand=hand_with(ladder, era_in=EXPANSION_ERAS), held=released)
    assert ev.held_by_zones(karnor, in_era) == () and ev.held_by_era(karnor, in_era) == () and ev.classify(karnor, in_era)["level"] == "wiki"  # (open: nothing holds it)
    out_of_era = context_of(catalog, ladder, flagged=patched, hand=hand_with(ladder, era_out=EXPANSION_ERAS), held=released)
    assert ev.held_by_zones(karnor, out_of_era) == () and ev.classify(karnor, out_of_era)["level"] == "disputed"  # (the tag keeps it out, as it keeps out any item of an out-of-era tag)
    held_with = context_of(catalog, ladder, flagged=patched, hand=hand_with(ladder, era_in=EXPANSION_ERAS), held=held)
    assert ev.held_by_zones(karnor, held_with) == ("Karnor's Castle",) and ev.classify(karnor, held_with)["level"] == "hidden"  # (the control: with the zone on the list it is held)
    lifted = context_of(catalog, ladder, flagged=patched, hand=hand_with(ladder, era_in=EXPANSION_ERAS), held=released, community_keys={*items})
    by_era_only = sorted(key for key, item in items.items() if ev.held_by_era(item, lifted) and not ev.held_by_zones(item, lifted) and key not in held.items)
    by_key = sorted(key for key in held.items if not ev.held_by_zones(items[key], lifted) and not ev.held_by_era(items[key], lifted))
    assert len(by_era_only) > 50 and by_key  # (items that the release of the zone leaves held: by their era, and by their keys)
    for key in (*by_era_only[:20], *by_key):
        assert ev.classify(items[key], lifted)["level"] == "hidden", key  # (a report of players lifts none of them)


def test_the_items_note_says_most_keys_are_no_zone_item_and_some_are_held_by_their_zones_as_well(catalog, ladder, held):
    note = top_note("items")
    assert "some are held by their zones as well" in note and "catalog build" in note and "release check" in note
    items = {item["key"]: item for item in catalog}
    assert "vendor" not in note and not any(items[key]["sources"]["sold_by"] for key in held.items)  # (a vendor is no source of an item of the list, and the note does not say one is)
    context = context_of(catalog, ladder, flagged=flagged_of(PATCHED_TABLE), hand=hand_with(ladder), held=held)
    by_zones = {key for key in held.items if ev.held_by_zones(items[key], context)}
    assert by_zones and len(by_zones) < len(held.items) / 2  # (some, and not most: 15 of the 69 with no era tag read as in era)


def held_entry_of_the_decisions() -> str:
    """The entry of ``docs/DECISIONS.md`` about the held list."""
    lines = (REPO / "docs" / "DECISIONS.md").read_text(encoding="utf-8").splitlines()
    return next(line for line in lines if line.startswith("- 2026-12-04 The zones and items of the new expansion are held out of every kit"))


def test_the_decisions_and_the_ladder_say_about_the_held_list_what_its_notes_say():
    """The notes say that a key holds an item whatever its sources say (most such items no zone holds, and some are held by their zones as well), that the era hold has its own tags (an era is read with the
    zones), and that releasing a zone is no second gate: a quest of an out-of-era tag is no live source, so its item stays held by its era. The words elsewhere say the same."""
    entry, docstring = held_entry_of_the_decisions(), (REPO / "pipeline" / "trioforge" / "data" / "evidence.py").read_text(encoding="utf-8")
    assert "no zone holds by its own key" not in entry and "an item by its own key, whatever its sources say" in entry and "most are items that no zone holds" in entry
    assert "a list of zones read without" not in entry and "a list that holds zones or eras read without" in entry
    assert "second gate" not in entry and "enters the default kits only when both are done" not in entry
    assert "a quest whose era is read as out of era is no live source" in entry and "w16417" in entry and "stays held until the era comes off `eras`" in entry
    words = " ".join(docstring.split())  # (the docstring wraps its lines)
    assert "recipes and epic weapons, which no zone holds)" not in words and "most of which no zone holds" in words and "Held by its own key (no zone holds it)" not in words


@pytest.fixture(scope="module")
def worlds(catalog, ladder, held):
    return Worlds(catalog, ladder, held)


def test_every_note_of_the_list_is_true_of_its_item(worlds, held):
    """A note is a claim about its item, so each one is held to what the ladder gives (``held_notes.py`` says how a note is read): the held zones it names are places of the item and every place it has in a held
    zone, in a drop, foraging or vendor zone is named; "No zone holds it" is true; the era tags it says keep the item out are the whole of what keeps it out, and each is needed (with them read as in era the production default pool takes
    the item, with one fewer it does not, and the pool leaves it out today; a claim about a level is held to the level); what it says of an ingredient, a quest record or the zone of a giver is what the files say. The places are all the ladder reads (``evidence._place_names``): the item's drops, foraging
    and vendors, the zone of the giver of each quest it finds for the item, and the zones that its quest links name."""
    problems = {key: note_problems(worlds, key, entry["note"]) for key, entry in held.items.items()}
    assert len(problems) == len(held.items) == 69 and {key: found for key, found in problems.items() if found} == {}
    for key in ("w34294", "w42726", "w43072", "w43465", "w17734", "w648"):
        assert key in held.items


#: notes as an earlier reading of the ladder wrote them, or as a careless one would, each with the fault that the test must find
FALSE_NOTES = [
    ("w38", "Reward of the Ranger Epic Quest. Only the era tags Epics Era and EpicQuests Era keep it out of the default kits, and the game changed the class epics.", "the giver stands in a held zone"),
    ("w47", "Reward of the Shaman Epic Quest. Only the era tags Epics Era and EpicQuests Era keep it out of the default kits, and the game changed the class epics.", "the giver's zone is Various"),
    ("w56873", "Reward of the Berserker Epic Quest (its page links the quest; the quest table has no row for it). Only the era tags Epics Era and EpicQuests Era keep it out of the default kits.", "no quest row"),
    ("w49185", "Made only by a recipe. No zone holds it: only an ingredient of the new expansion or the item's own era tag keeps it out of the default kits.", "the ingredient is tagged Epics Era"),
    ("w49305", "Made only by a recipe. No zone holds it: only an ingredient of the new expansion or the item's own era tag keeps it out of the default kits.", "the ingredient is tagged Epics Era"),
    ("w49185", "Made only by a recipe. No zone holds it: only an ingredient tagged Epics Era, Elven Smithy Hammer (w37063), keeps it out of the default kits.", "the ingredient is not one of its recipe"),
    ("w49185", "Made only by a recipe. No zone holds it: only an ingredient tagged Kunark Era, Small Plate Visor Mold (w37145), keeps it out of the default kits.", "the ingredient has another tag"),
    ("w32901", "Made only by a recipe. No zone holds it: only an ingredient of the new expansion or the item's own era tag keeps it out of the default kits.", "its own tag is in era"),
    ("w53446", "Given only by a quest. No zone holds it: only the era tag of the quest or of the item keeps it out of the default kits.", "its own tag is in era"),
    ("w16523", "Made only by a recipe. No zone holds it: only an ingredient of the new expansion keeps it out of the default kits.", "a quest of East Cabilis, a held zone, names it"),
    ("w345", "Reward of the Monk Epic Quest. Only the era tags Epics Era and EpicQuests Era keep it out of the default kits, and the game changed the class epics.", "a quest of Dreadlands is not named"),
    ("w16476", "Reward of the Necromancer Epic Quest. Only the era tags Epics Era and EpicQuests Era keep it out of the default kits.", "the open drop in Lake Rathetear is not named"),
    ("w34294", "Drops in Dreadlands, a held zone. It is on the list because the Warrior Epic Quest, which names it, has its giver in a zone that is open. Only the era tags keep it out today.", "names no tag"),
    ("w214", "Given only by a quest. No zone holds it: only the era tag of the quest or of the item keeps it out of the default kits. A quest of Dreadlands, a held zone, gives it.", "a held zone that is no place of the item"),
    ("w35", "Reward of the Warrior Epic Quest, whose giver stands in Erudin, a zone that is open. Only the era tags Epics Era and EpicQuests Era keep it out of the default kits.", "a zone that is no place of the item is called open"),
    ("w41", "Reward of the Warrior Epic Quest. With the era tags Epics Era and EpicQuests Era read as in era it stays out of the default kits all the same.", "with the tags in era the item is let in"),
    ("w35", "Reward of the Warrior Epic Quest. No zone holds it, and once the client flags a zone the zone holds the item.", "the note says a zone holds an item that no zone holds"),
    ("w38", "Reward of the Ranger Epic Quest, whose giver stands in Burning Woods, a held zone. Only the era tag Epics Era keeps it out of the default kits.", "the zone keeps it out whatever the tag"),
    ("w38", "Reward of the Paladin Epic Quest, whose giver stands in Burning Woods, a held zone. With the era tags Epics Era and EpicQuests Era read as in era it stays out of the default kits all the same.", "the item is a reward of another quest"),
    ("w38", "Reward of the Ranger Epic Quest, whose giver stands in The Overthere, a held zone. With the era tags Epics Era and EpicQuests Era read as in era it stays out of the default kits all the same.", "the giver stands in another zone"),
    ("w34294", "Drops in Dreadlands, a held zone, and the Warrior Epic Quest names it, with its giver in Dreadlands, a held zone. With the era tags Kunark Era and Epics Era read as in era that quest lets it into the default kits.", "the quest table puts its giver in East Freeport"),
    ("w16524", "Made by a recipe that is an open source. A quest of East Cabilis, a held zone, names it, and the zone holds it while no source is open: only the item's own era tag keeps it out of the default kits.", "the recipe is open, so the zone does not hold it"),
    ("w41", "Reward of the Warrior Epic Quest. Only the era tags Epics Era and Velious Era keep it out of the default kits.", "Velious Era is named and not needed"),
    ("w41", "Reward of the Warrior Epic Quest. Only the era tags Epics Era and EpicQuests Era keep it out of the default kits, and the game changed the class epics.", "EpicQuests Era is named and not needed (Epics Era alone lets it in)"),
    ("w345", "Reward of the Monk Epic Quest. Only the item's own era tag Velious Era keeps it out of the default kits.", "the item's own tag is EpicQuests Era, and Velious Era is not needed"),
    ("w48943", "Made only by a recipe. No zone holds it: only an ingredient of the new expansion (era tag Kunark Era) keeps it out of the default kits.", "a deity lock keeps it out of the default kits whatever the tag"),
    ("w16476", "Reward of the Necromancer Epic Quest, and it drops in Lake Rathetear, a zone that is open. Only the item's own era tag Epics Era keeps it out of the default kits.", "a note against best-in-slot keeps it out of the default kits whatever the tag"),
    ("w52572", "Given only by a quest. No zone holds it: only the era tag of the quest or of the item keeps it out of the default kits.", "either tag alone does not let it in: both are needed"),
    ("w34294", "Drops in Dreadlands, a held zone, and the Warrior Epic Quest names it, with its giver in East Freeport, a zone that is open. Today it is out of the default kits for its era tag Kunark Era, and the client does not flag Dreadlands; once the client flags it the zone holds the item. With the era tags Kunark Era and Epics Era read as in era that quest lets it into the default kits with the numbers of its page, whatever its drop zone says.", "it is on the list by its key: the quest would let it in without its key"),
    ("w34294", "Drops in Dreadlands, a held zone, and the Warrior Epic Quest names it, with its giver in East Freeport, a zone that is open. Today it is out of the default kits for its era tag Kunark Era, and the client does not flag Dreadlands; once the client flags it the zone holds the item. With the era tags Kunark Era and Epics Era read as in era that quest would let it into the default kits with the numbers of its page, whatever its drop zone says.", "the note does not say that it is without its key"),
    ("w42726", "Drops in Karnor's Castle, a held zone, and the Wizard Epic Quest names it, with its giver in Temple of Solusek Ro, a zone that is open. Today it is out of the default kits for its era tag EpicQuests Era, and the client does not flag Karnor's Castle; once the client flags it the zone holds the item. With the era tags Epics Era and EpicQuests Era read as in era that quest would let it into the default kits without its key, whatever its drop zone says.", "a note against best-in-slot keeps it out of the default kits: the pool never takes it"),
    ("w648", "Drops in Karnor's Castle, a held zone. A quest record (Scholar Darnath's Help, East Commonlands, with no era) names it. Only the era tag Kunark Era keeps it out of the default kits.", "ok but for the next"),
]


#: notes in the words that say what keeps an item at a level, what else keeps it out of every kit, what the era hold holds and what a quest would do without the key; each is true of its item
TRUE_NOTES = [
    ("w214", "Given only by a quest. No zone holds it: only the era tag of the quest or of the item keeps it at a hidden level. The deity lock keeps it out of the default kits all the same."),
    ("w279", "Given only by a quest. No zone holds it: only the era tag of the quest or of the item keeps it at a hidden level. The deity lock keeps it out of the default kits all the same. A note against best-in-slot (not-for-bis) keeps it out of every kit and runner-up all the same."),
    ("w16476", "Reward of the Necromancer Epic Quest, and it drops in Lake Rathetear, a zone that is open. Only the item's own era tag Epics Era keeps it at the disputed level. A note against best-in-slot (not-for-bis) keeps it out of every kit and runner-up all the same, and the game changed the class epics."),
    ("w16523", "A quest of East Cabilis, a held zone, names it, and it is made by a recipe that needs an ingredient of the new expansion. Today the client does not flag East Cabilis, so the zone does not hold it yet, and the era hold holds it (it carries Kunark Era and has no open source). Once the client flags the zone, the zone holds it while no source is open. With the era tag Kunark Era read as in era the recipe becomes an open source and the zone no longer holds it: it is on the list by its key because only that ingredient and the item's own era tag keep it at a hidden level. A note against best-in-slot (not-for-bis) keeps it out of every kit and runner-up all the same."),
    ("w34294", "Drops in Dreadlands, a held zone, and the Warrior Epic Quest names it, with its giver in East Freeport, a zone that is open. Today it is out of the default kits for its era tag Kunark Era, and the client does not flag Dreadlands; once the client flags it the zone holds the item, and the era hold holds it as well (it carries Kunark Era and has no open source). With the era tags Kunark Era and Epics Era read as in era that quest would let it into the default kits without its key, with the numbers of its page, whatever its drop zone says."),
    ("w42726", "Drops in Karnor's Castle, a held zone, and the Wizard Epic Quest names it, with its giver in Temple of Solusek Ro, a zone that is open. Today it is out of the default kits for its era tag EpicQuests Era, and the client does not flag Karnor's Castle; once the client flags it the zone holds the item. With the era tags Epics Era and EpicQuests Era read as in era that quest would raise it to the level wiki without its key, with the numbers of its page, whatever its drop zone says. A note against best-in-slot (not-for-bis) keeps it out of every kit and runner-up all the same."),
    ("w16569", "Reward of the Shaman Epic Quest. Its giver's zone, Various, is not a zone of the client, so it has no known source today, whatever era tags are read as in era, and it carries Classic Era, not an epic tag. The game changed the class epics."),
    ("w648", "Drops in Karnor's Castle, a held zone. A quest record (Scholar Darnath's Help, East Commonlands, with no era) names it as a reward, and that record is open whatever its era: with the era tag Kunark Era read as in era, the item would enter the default kits without its key, through the record, with the numbers of its page. Only that era tag keeps it out today."),
]

TRUE = dict(TRUE_NOTES)

#: the same words on an item that they are false of, each with the fault that the test must find
FALSE_IN_THOSE_WORDS = [
    ("w214", TRUE["w214"].replace("at a hidden level", "at the disputed level"), "the item is hidden today, not disputed"),
    ("w35", "Reward of the Warrior Epic Quest. Only the era tag Epics Era keeps it at a hidden level. The deity lock keeps it out of the default kits all the same.", "the item has no deity"),
    ("w214", TRUE["w214"] + " A note against best-in-slot (not-for-bis) keeps it out of every kit and runner-up all the same.", "the item is not marked not-for-bis"),
    ("w35", "Reward of the Warrior Epic Quest. Only the era tag Epics Era keeps it at a hidden level. The era hold holds it.", "no era hold holds an epic reward"),
    ("w34294", TRUE["w34294"].replace("for its era tag Kunark Era", "for its era tag Epics Era"), "the item's own tag is Kunark Era"),
    ("w34294", TRUE["w34294"].replace("(it carries Kunark Era and", "(it carries Epics Era and"), "the item carries Kunark Era, not Epics Era"),
    ("w16569", TRUE["w16569"].replace("it carries Classic Era", "it carries Kunark Era"), "the item carries Classic Era"),
    ("w47", TRUE["w16569"].replace("Classic Era", "Epics Era"), "the ladder gives the item out-of-era today, not no-known-source"),
]


def test_the_note_test_reads_the_words_that_say_at_a_level_what_else_keeps_it_out_and_what_the_era_hold_holds(worlds):
    """A note in these words is held to the ladder, the production selection and the default pool, as the others are: each true note has no problem, and the same words on an item they are false of do."""
    for key, note in TRUE_NOTES:
        assert note_problems(worlds, key, note) == [], key
    for key, note, why in FALSE_IN_THOSE_WORDS:
        assert note_problems(worlds, key, note), (key, why)


def test_the_last_sentence_of_a_note_counts_with_or_without_its_full_stop(worlds, held):
    """A note is read by sentence, and the last one may have no full stop at its end (a hasty mend of a note): every note of the list reads the same without its last stop, and a false last sentence with no stop
    is found as one with it is."""
    for key, entry in held.items.items():
        assert entry["note"].endswith(".") and note_problems(worlds, key, entry["note"][:-1]) == note_problems(worlds, key, entry["note"]) == [], key
    base = held.items["w35"]["note"]
    for note, why in (
        (base + " Only the era tag Velious Era keeps it out of the default kits", "an era tag that is not needed"),
        (base + " It drops in Plane of Hate, a held zone", "a held zone that is no place of the item"),
        (base + " No zone holds it, and once the client flags a zone the zone holds the item", "the zone holds an item that no zone holds"),
        (base[:-1] + ", and the client does not flag Burning Woods", "a zone that is no place of the item"),
    ):
        assert note_problems(worlds, "w35", note), why


def test_a_note_that_the_ladder_does_not_bear_out_is_found(worlds, held):
    """Each of these notes is true of some item and false of the one it is put on, or says nothing the test can hold it to: the test finds the fault in every one of them (the last, which is true, is the control)."""
    *faulty, control = FALSE_NOTES
    for key, note, why in faulty:
        assert note_problems(worlds, key, note), (key, why)
    assert note_problems(worlds, control[0], control[1]) == []  # (the control: a note of the same shape that is true)
    assert note_problems(worlds, "w38", held.items["w38"]["note"]) == []  # (and a note that the list has)
    assert note_problems(worlds, "w35", "Reward of the Warrior Epic Quest. The game changed the class epics.") == ["the note says nothing about what keeps the item out that the test can hold it to"]
