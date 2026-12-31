"""The quest pages that the catalog's items link and the quest table lacked (recorded 2026-12-23 with ``python -m trioforge.sources.eqlwiki record``).

Before them 34 items were ``hidden`` as ``no-known-source`` while their pages linked a quest page that is no row of ``derived/quests.json``. Six of those pages are quests (the first is in
``test_claw_quest.py``); each is pinned here with the record the table holds for it and with the items it gave a live source (``live-source:quest``, the level ``wiki``). Seven more pages are redirects to a quest
under another title and three do not exist: the reader gives nothing for them, and that is said in ``docs/DECISIONS.md``.

Four of the six write the label of the table ``Starts In:`` where the epics and the claw quest write ``Start Zone:``; the reader takes both.
"""

import json
from pathlib import Path

import pytest

from trioforge.data.jsonio import load_strict
from trioforge.sources.eqlwiki import fixture_slug, page_records
from trioforge.sources.eqltools_quests import read_wiki_quest, read_wiki_redirect

REPO = Path(__file__).resolve().parents[2]

# title -> the record of derived/quests.json
RECORDS = {
    "Alchemical Solution": {"giver": "Dorian G`Wyn", "zone": "Lake Nerius", "era": "Classic Era", "rewards": []},
    "Beastlord Patriarch Tests": {"giver": "Prime Patriarch Vuzx", "zone": "Cabilis", "era": "Kunark Era", "rewards": []},
    "Call for Aid": {"giver": "Nikko Canti", "zone": "Lake Nerius", "era": "Classic Era", "rewards": []},
    "Hate, Betrayal, and Trust": {"giver": "Retainer Ozval", "zone": "Lake Nerius", "era": "Classic Era", "rewards": []},
    "The Betrayer": {"giver": "Lady Sileniu Everling", "zone": "Nektropos Castle", "era": "Classic Era", "rewards": ["Blood's Unity"]},
    "What Happened Here?": {"giver": "Commander Riteb (Warrior Guildmaster)", "zone": "New Sebilis Expedition", "era": None, "rewards": []},
}

# title -> {key: name} of the items that were hidden (no-known-source) before the page was in the table and are at the level wiki by this quest now
GIVEN = {
    "Alchemical Solution": {"w72770": "Encoded Missive", "w72781": "Fetid Lake Muck"},
    "Beastlord Patriarch Tests": {
        "w73656": "Patriarch's Bracer",
        "w73661": "Patriarch's Cap",
        "w73690": "Patriarch's Leggings",
        "w73697": "Patriarch's Claw",
        "w73721": "Patriarch's Leather",
    },
    "Call for Aid": {
        "w72749": "Exorbitant Commission",
        "w72751": "A Curt Dismissal",
        "w72753": "Ordination of Might",
        "w72783": "Solusek Petition",
        "w72784": "Plea to Freeport",
        "w72785": "Appeal of Neriak",
    },
    "Hate, Betrayal, and Trust": {"w72755": "Blessing of the Betrayer", "w72801": "Exquisite Gem Setter", "w72830": "Peerless Sapphire"},
    "The Betrayer": {"w72935": "Nektropos Great Room Key", "w73018": "Remnant of the Betrayer"},
    "What Happened Here?": {"w59056": "New Sebilisian Bindings"},
}


def committed_quests():
    return {quest["title"]: quest for quest in load_strict(REPO / "derived" / "quests.json")["quests"]}


def committed_items():
    return {item["key"]: item for item in load_strict(REPO / "derived" / "catalog.json")["items"]}


@pytest.mark.parametrize("title", sorted(RECORDS))
def test_the_quest_table_holds_the_recorded_page_whole(title):
    assert committed_quests()[title] == {"title": title, "wiki_title": None, "wants": [], **RECORDS[title]}


@pytest.mark.parametrize("title", sorted(GIVEN))
def test_the_items_the_quest_links_are_at_the_level_wiki_by_it(title):
    items = committed_items()
    for key, name in GIVEN[title].items():
        item = items[key]
        codes = [reason["code"] for reason in item["evidence"]["reasons"]]
        assert item["name"] == name and title in item["sources"]["quests"], key
        assert item["evidence"]["level"] == "wiki" and "live-source:quest" in codes and "no-known-source" not in codes, (title, name, item["evidence"])


def page(label, zone="Zorblax Hollow", giver="Old Zorb"):
    content = f"{{{{Classic Era}}}}\n{{| class=\"questTopTable\"\n! ''' {label}: '''\n| [[{zone}]]\n|-\n! ''' Quest Giver: '''\n| [[{giver}]]\n|}}\n"
    reply = {"query": {"pages": [{"pageid": 9, "ns": 0, "title": "Zorb Quest", "revisions": [{"revid": 5, "timestamp": "2026-12-14T18:29:13Z", "slots": {"main": {"content": content}}}]}]}}
    (record,) = page_records(reply)
    return read_wiki_quest(record)


def test_the_label_of_the_zone_in_the_table_of_a_quest_page_is_start_zone_or_starts_in():
    assert page("Start Zone")["zone"] == "Zorblax Hollow" and page("Starts In")["zone"] == "Zorblax Hollow"
    assert page("Starts In", zone="Lake Nerius", giver="Dorian G`Wyn")["giver"] == "Dorian G`Wyn"
    assert page("Start Place")["zone"] is None  # (a label that is neither says no zone)


def test_the_recorded_files_of_the_pages_read_to_the_records_when_they_are_there():
    """The raw replies are in sources/ (git-ignored): where they are, the table is held to them."""
    folder = REPO / "sources" / "eqlwiki" / "quests-2026-12-23"
    if not folder.is_dir():
        pytest.skip("the folder of recorded quest pages is git-ignored and not in this checkout")
    table = committed_quests()
    for title in RECORDS:
        path = folder / f"{fixture_slug(title)}.json"
        (record,) = page_records(json.loads(path.read_text(encoding="utf-8")))
        assert read_wiki_quest(record) == table[title], title


def recorded_folder():
    folder = REPO / "sources" / "eqlwiki" / "quests-2026-12-23"
    if not folder.is_dir():
        pytest.skip("the folder of recorded quest pages is git-ignored and not in this checkout")
    return folder


def recorded_record(folder, name):
    (record,) = page_records(json.loads((folder / name).read_text(encoding="utf-8")))
    return record


def test_the_two_pages_that_differ_by_case_are_two_files_and_each_holds_its_own_page():
    """The wiki has "Unfortunate News" (the quest) and "Unfortunate news" (a redirect to it); ``record`` writes both to ``unfortunate-news.json``, so the second was renamed by hand (``docs/DECISIONS.md``). Reading
    does not care for the names; this holds them, so that a later ``record`` into the folder cannot drop one of the two unseen (``record`` refuses to overwrite a file of another title)."""
    folder = recorded_folder()
    quest = recorded_record(folder, "unfortunate-news.json")
    moved = recorded_record(folder, "unfortunate-news-redirect.json")
    assert (quest["title"], moved["title"]) == ("Unfortunate News", "Unfortunate news")
    assert read_wiki_quest(quest) == committed_quests()["Unfortunate News"] and read_wiki_redirect(quest) is None
    assert read_wiki_redirect(moved) == ("Unfortunate news", "Unfortunate News") and read_wiki_quest(moved) is None


def test_every_file_of_the_folder_is_named_for_the_title_it_holds_but_the_one_renamed_by_hand():
    folder = recorded_folder()
    names = sorted(path.name for path in folder.glob("*.json"))
    assert "unfortunate-news-redirect.json" in names and "unfortunate-news.json" in names
    for name in names:
        title = recorded_record(folder, name)["title"]
        expected = "unfortunate-news-redirect.json" if title == "Unfortunate news" else f"{fixture_slug(title)}.json"
        assert name == expected, (name, title)
