"""The Beastlord quest "Claw of the Spiritual Elder Quest" (six tiers, in Cabilis) and its six claws.

The quest table (``derived/quests.json``) is EQL Tools' quest JSON of 2026-10-11 and the quest pages of the wiki that were saved by hand (``python -m trioforge.sources.eqlwiki record``). The wiki wrote this
quest on 2026-12-13, after the JSON, and the first folder of saved pages (2026-12-14) held the two epic quests only, so every item whose page links "Claw of the Spiritual Elder Quest" had no quest to find, and
the six claws were ``hidden`` (``no-known-source``) although the quest stands in Cabilis. These tests hold the table to the page, and the committed catalog to the table.
"""

from pathlib import Path

from trioforge.data.evidence import QuestTable, title_key
from trioforge.data.jsonio import load_strict
from trioforge.sources.eqlwiki import page_records
from trioforge.sources.eqltools_quests import read_wiki_quest

REPO = Path(__file__).resolve().parents[2]
QUEST = "Claw of the Spiritual Elder Quest"
CLAWS = {  # key -> (name, tier of the quest)
    "w73716": ("Claw of the Cub", 1),
    "w73722": ("Claw of the Scout", 2),
    "w73997": ("Claw of the Apprentice", 3),
    "w74006": ("Claw of the Young Patriarch", 4),
    "w74069": ("Claw of the Mature Patriarch", 5),
    "w74125": ("Claw of the Spiritual Elder", 6),
}


def committed_quests():
    return load_strict(REPO / "derived" / "quests.json")


def committed_items():
    return {item["key"]: item for item in load_strict(REPO / "derived" / "catalog.json")["items"]}


def test_the_quest_table_reads_the_quest_of_the_six_claws():
    """The record is pinned whole. The page transcludes the pages of the claws of tiers 1 to 4 and writes tiers 5 and 6 as plain links, so only the first four are rewards of the record; the other two are found
    by the quest link of their own pages (the next test), which is what the ladder reads first."""
    table = QuestTable.from_data(committed_quests(), "quests.json")
    quest = table.by_title[title_key(QUEST)]
    assert (quest.title, quest.zone, quest.era) == (QUEST, "Cabilis", "Kunark Era")
    record = next(entry for entry in committed_quests()["quests"] if entry["title"] == QUEST)
    assert record == {
        "title": QUEST,
        "wiki_title": None,
        "giver": "Prime Patriarch Vuzx and Elder Patriarch Ixthal",
        "zone": "Cabilis",
        "era": "Kunark Era",
        "rewards": ["Claw of the Cub", "Claw of the Scout", "Claw of the Apprentice", "Claw of the Young Patriarch"],
        "wants": [],
    }


PAGE = """{{Kunark Era}}

__NOTOC__
{| class="questTopTable"
! ''' Start Zone: '''
| [[Zorblax Hollow]]
|-
! ''' Quest Giver: '''
| [[Old Zorb]] and [[Young Zorb]]
|}

== Tier 1 - Zorb Claw ==
'''Reward'''
<ul><li>{{:Zorb Claw}}</li></ul>

== Tier 2 - Great Zorb Claw ==
'''Reward'''
* [[Great Zorb Claw]]
"""


def test_a_page_with_two_givers_and_a_reward_that_is_a_plain_link_is_read_as_the_page_of_the_claw_quest_is():
    reply = {"query": {"pages": [{"pageid": 9, "ns": 0, "title": "Zorb Claw Quest", "revisions": [{"revid": 5, "timestamp": "2026-12-14T18:29:13Z", "slots": {"main": {"content": PAGE}}}]}]}}
    (record,) = page_records(reply)
    assert read_wiki_quest(record) == {
        "title": "Zorb Claw Quest",
        "wiki_title": None,
        "giver": "Old Zorb and Young Zorb",
        "zone": "Zorblax Hollow",
        "era": "Kunark Era",
        "rewards": ["Zorb Claw"],  # (a transcluded page is a reward; a plain link in a list is not read as one, as the links of any page are not)
        "wants": [],
    }


def test_no_claw_is_hidden_and_the_quest_is_why():
    items = committed_items()
    for key, (name, tier) in CLAWS.items():
        item = items[key]
        assert item["name"] == name, (tier, key)
        assert item["sources"]["quests"] == [QUEST], (tier, key)
        assert item["evidence"]["level"] == "wiki", (tier, name, item["evidence"])
        assert [reason["code"] for reason in item["evidence"]["reasons"]] == ["live-source:quest"], (tier, name)


def test_the_claws_have_their_pinned_classes_and_places():
    """Pinned, so that a change of the pages or of the ladder that moves a claw is seen: only Beastlords wear them, the sixth also fits the off hand."""
    items = committed_items()
    for key in CLAWS:
        assert items[key]["classes"] == ["BST"] and items[key]["slots"][0] == "PRIMARY", key
    assert items["w74125"]["slots"] == ["PRIMARY", "SECONDARY"]
    assert all(items[key]["slots"] == ["PRIMARY"] for key in CLAWS if key != "w74125")
