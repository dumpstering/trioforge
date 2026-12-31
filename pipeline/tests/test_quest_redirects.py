"""A recorded redirect page is a title of the quest it points to.

An item page links the title that the wiki's editors typed, and the wiki sends some of those titles to another page ("Trooper Scale Armor Quests" to "Trooper Scale Armor"). The ladder finds a quest by the
title of the link, so such an item found nothing although the quest is in the table. A redirect page recorded with ``python -m trioforge.sources.eqlwiki record`` is read by the quest reader, which writes its title
into the ``redirects`` of the quest it leads to; the table finds the quest by it, like by its title. The world here is synthetic (Zorblax and friends); the last tests hold the committed files.
"""

import json
from pathlib import Path

import pytest

from trioforge.data.evidence import Context, EvidenceError, HandLists, QuestTable, classify, title_key
from trioforge.data.jsonio import load_strict
from trioforge.sources.eqltools_quests import apply_redirects, main, write_quests

REPO = Path(__file__).resolve().parents[2]

HAND = HandLists.from_data(
    {
        "version": "2026-10-14",
        "removed": [],
        "research_removals": [],
        "unreleased_zones": [],
        "exists_unflagged_zones": [],
        "eql_only_zones": [],
        "cultural_containers": ["Oggok Forge"],
        "in_era_tags": ["Classic Era"],
        "out_of_era_tags": ["Kunark Era"],
    }
)


def raw_quest(n):
    return {"n": n, "t": n.replace(" ", "_"), "giver": "Old Zorb", "zone": "Zorblax Hollow", "era": "Classic Era", "rewards": ["Zorblax Blade"], "want": [], "classes": [], "steps": []}


def source_file(tmp_path, extra=()):
    path = tmp_path / "quest-items-2026-10-11.json"
    quests = [raw_quest(f"Zorblax Quest {n:03d}") for n in range(120)] + [raw_quest(title) for title in extra]
    path.write_text(json.dumps({"meta": {"license": "CC BY-SA 4.0", "source": "eqlwiki.com"}, "quests": quests}), encoding="utf-8")
    return path


def folder_of(tmp_path, pages):
    """A folder of recorded replies: ``{slug: (title, wikitext)}``."""
    folder = tmp_path / "quests-2026-12-23"
    folder.mkdir()
    for slug, (title, content) in pages.items():
        reply = {"query": {"pages": [{"pageid": 9, "ns": 0, "title": title, "revisions": [{"revid": 5, "timestamp": "2026-12-14T00:00:00Z", "slots": {"main": {"content": content}}}]}]}}
        (folder / f"{slug}.json").write_text(json.dumps(reply), encoding="utf-8")
    return folder


def redirect(title, target):
    return {title.lower().replace(" ", "-"): (title, f"#REDIRECT [[{target}]]")}


def table_of(tmp_path, pages, extra=("Zorblax Epic Quest",)):
    out = tmp_path / "quests.json"
    document = write_quests(source_file(tmp_path, extra), out, "2026-12-23", wiki_pages=folder_of(tmp_path, pages))
    return document, QuestTable.from_data(load_strict(out), "quests.json")


def item_linking(title):
    return {
        "key": "w1",
        "name": "Zorblax Ring",
        "wiki": {"pageid": 1, "revid": 1, "title": "Zorblax Ring"},
        "slots": ["EAR"],
        "classes": ["ALL"],
        "races": ["ALL"],
        "deity": None,
        "flags": [],
        "sources": {"drops": [], "sold_by": [], "quests": [title], "crafted": []},
        "era_tags": [],
    }


def verdict(item, quests):
    result = classify(item, Context(flagged={1}, aliases={"zorblax hollow": [1]}, hand=HAND, quests=quests))
    return result["level"], [reason["code"] for reason in result["reasons"]]


def test_a_redirect_resolves_to_the_quest_it_points_to_and_the_item_that_links_it_is_found(tmp_path):
    document, table = table_of(tmp_path, redirect("Zorb Quests", "Zorblax Epic Quest"))
    epic = next(quest for quest in document["quests"] if quest["title"] == "Zorblax Epic Quest")
    assert epic["redirects"] == ["Zorb Quests"]
    assert table.by_title["zorb quests"] is table.by_title["zorblax epic quest"]
    assert verdict(item_linking("Zorb Quests"), table) == ("wiki", ["live-source:quest"])
    plain = QuestTable.from_data(json.loads(json.dumps({"quests": [{**epic, "redirects": []}]})), "q")
    assert verdict(item_linking("Zorb Quests"), plain) == ("hidden", ["no-known-source"])  # (the same item with no redirect recorded)


def test_a_quest_with_no_redirect_has_no_key_for_it(tmp_path):
    document, _ = table_of(tmp_path, redirect("Zorb Quests", "Zorblax Epic Quest"))
    assert [quest["title"] for quest in document["quests"] if "redirects" in quest] == ["Zorblax Epic Quest"]


def test_a_redirect_to_a_title_the_table_lacks_stays_hidden(tmp_path):
    document, table = table_of(tmp_path, {**redirect("Zorb Quests", "Zorblax Missing Quest"), "zorblax-epic-quest": ("Zorblax Epic Quest", "Nothing here.")})
    assert not any("redirects" in quest for quest in document["quests"])
    assert "zorb quests" not in table.by_title
    assert verdict(item_linking("Zorb Quests"), table) == ("hidden", ["no-known-source"])


def test_a_chain_of_redirects_leads_to_the_last_quest_and_each_title_is_a_title_of_it(tmp_path):
    document, table = table_of(tmp_path, {**redirect("Zorb Quests", "Zorb Tests"), **redirect("Zorb Tests", "Zorblax Epic Quest")})
    epic = next(quest for quest in document["quests"] if quest["title"] == "Zorblax Epic Quest")
    assert epic["redirects"] == ["Zorb Quests", "Zorb Tests"]
    assert verdict(item_linking("Zorb Quests"), table) == ("wiki", ["live-source:quest"]) and verdict(item_linking("Zorb Tests"), table) == ("wiki", ["live-source:quest"])


def test_two_redirects_to_one_quest_are_both_titles_of_it_and_a_section_or_a_label_of_the_link_is_dropped(tmp_path):
    pages = {**redirect("Zorb Quests", "Zorblax Epic Quest#Tier 2"), **redirect("Zorb Epic", "zorblax epic quest|the epic")}
    document, _ = table_of(tmp_path, pages)
    epic = next(quest for quest in document["quests"] if quest["title"] == "Zorblax Epic Quest")
    assert epic["redirects"] == ["Zorb Epic", "Zorb Quests"]


@pytest.mark.parametrize(
    "pages",
    [
        {**redirect("Zorb Quests", "Zorb Tests"), **redirect("Zorb Tests", "Zorb Quests")},
        redirect("Zorb Quests", "Zorb Quests"),
        {**redirect("Zorb A", "Zorb B"), **redirect("Zorb B", "Zorb C"), **redirect("Zorb C", "Zorb A")},
    ],
)
def test_a_redirect_loop_is_refused_and_nothing_is_written(tmp_path, pages):
    out = tmp_path / "quests.json"
    with pytest.raises(ValueError, match="loop"):
        write_quests(source_file(tmp_path), out, "2026-12-23", wiki_pages=folder_of(tmp_path, pages))
    assert not out.exists()


def test_a_redirect_from_the_title_of_a_quest_of_the_table_is_refused(tmp_path):
    with pytest.raises(ValueError, match="Zorblax Epic Quest"):
        table_of(tmp_path, redirect("Zorblax Epic Quest", "Zorblax Quest 001"))


def test_a_redirect_that_differs_from_its_quest_by_case_only_is_found_already_and_is_left_out(tmp_path):
    """The wiki has "Unfortunate news" and "Unfortunate News" as two pages, and the quest table reads titles by case: the quest has the first title already."""
    document, table = table_of(tmp_path, redirect("Zorblax epic quest", "Zorblax Epic Quest"))
    assert not any("redirects" in quest for quest in document["quests"])
    assert verdict(item_linking("Zorblax epic quest"), table) == ("wiki", ["live-source:quest"])


def test_two_redirects_that_differ_by_case_and_lead_to_different_quests_are_refused_and_nothing_is_written(tmp_path):
    """The table reads titles by case, so the two titles are one key and the first quest would get both silently."""
    out = tmp_path / "quests.json"
    pages = {
        "zorb-quests-lower": ("Zorb quests", "#REDIRECT [[Zorblax Epic Quest]]"),
        "zorb-quests-upper": ("Zorb Quests", "#REDIRECT [[Zorblax Quest 001]]"),
    }
    with pytest.raises(ValueError) as refused:
        write_quests(source_file(tmp_path, ("Zorblax Epic Quest",)), out, "2026-12-23", wiki_pages=folder_of(tmp_path, pages))
    message = str(refused.value)
    assert "Zorb quests" in message and "Zorb Quests" in message and "Zorblax Epic Quest" in message and "Zorblax Quest 001" in message
    assert not out.exists()


def test_two_redirects_that_differ_by_case_are_refused_by_the_function_too_whatever_their_order():
    def quest(title):
        return {"title": title, "wiki_title": None, "giver": None, "zone": None, "era": None, "rewards": [], "wants": []}

    for redirects in ({"Foo quest": "Alpha Quest", "Foo Quest": "Beta Quest"}, {"Foo Quest": "Beta Quest", "Foo quest": "Alpha Quest"}):
        quests = [quest("Alpha Quest"), quest("Beta Quest")]
        with pytest.raises(ValueError, match="Foo Quest.*Foo quest|Foo quest.*Foo Quest"):
            apply_redirects(quests, redirects)


def test_two_redirects_that_differ_by_case_and_lead_to_the_same_quest_are_both_titles_of_it(tmp_path):
    pages = {"zorb-quests-lower": ("Zorb quests", "#REDIRECT [[Zorblax Epic Quest]]"), "zorb-quests-upper": ("Zorb Quests", "#REDIRECT [[Zorb Tests]]"), **redirect("Zorb Tests", "Zorblax Epic Quest")}
    document, table = table_of(tmp_path, pages)
    epic = next(quest for quest in document["quests"] if quest["title"] == "Zorblax Epic Quest")
    assert epic["redirects"] == ["Zorb Quests", "Zorb quests", "Zorb Tests"]
    assert table.by_title["zorb quests"] is table.by_title["zorblax epic quest"]


def test_a_folder_of_redirects_only_is_a_folder_of_pages(tmp_path, capsys):
    folder = folder_of(tmp_path, redirect("Zorb Quests", "Zorblax Epic Quest"))
    out = tmp_path / "out" / "quests.json"
    assert main(["--in", str(source_file(tmp_path, ("Zorblax Epic Quest",))), "--wiki-pages", str(folder), "--out", str(out), "--date", "2026-12-23"]) == 0
    assert "1 redirect" in capsys.readouterr().out and '"redirects":["Zorb Quests"]' in out.read_text(encoding="utf-8")


def test_the_quest_table_refuses_redirects_that_are_not_a_list_of_text():
    quest = {"title": "Zorblax Epic Quest", "giver": None, "zone": None, "era": None, "rewards": [], "wants": []}
    with pytest.raises(EvidenceError):
        QuestTable.from_data({"quests": [{**quest, "redirects": "Zorb Quests"}]}, "q")
    with pytest.raises(EvidenceError):
        QuestTable.from_data({"quests": [{**quest, "redirects": [3]}]}, "q")


# ---- the committed files --------------------------------------------------------------------------------------------------

REDIRECTS = {  # quest of the table -> the titles of the recorded redirect pages that lead to it ("Unfortunate news" is left out: the table finds that title as it finds "Unfortunate News")
    "Coin of Tash (Tashania)": ["Coin of Tash (Tashania spell)"],
    "Eye of Stormhammer": ["Eye of Stormhammer Quest"],
    "Muffin Quests": ["Fresh Baked Muffins"],
    "Taskmaster Earring": ["Taskmaster Earring - Dwarf Male"],
    "Trooper Scale Armor": ["Trooper Scale Armor Quests"],
    "Tunic of Ridossan Quest": ["Tunic of Riddosan Quest"],
}
# the quest -> {key: name} of the items that were hidden (no-known-source) because their page links the title of a redirect, and are at the level wiki by the quest it leads to
GIVEN = {
    "Coin of Tash (Tashania)": {"w53695": "Coin Pouch", "w53979": "Gleaming Coin of Tash", "w53988": "Glowing Coin of Tash", "w54412": "Radiant Coin of Tash"},
    "Eye of Stormhammer": {"w53713": "Cracked Emerald", "w54032": "H.K. 106"},
    "Taskmaster Earring": {"w53470": "A Worn Rune"},
    "Trooper Scale Armor": {"w16995": "Gray Colored Ice", "w53917": "Froglok Goo", "w54055": "Hierophant's Knife"},
    "Tunic of Ridossan Quest": {"w54533": "Sealed Jar"},
}
def committed_table():
    return {quest["title"]: quest for quest in load_strict(REPO / "derived" / "quests.json")["quests"]}


def test_the_committed_table_holds_the_titles_of_the_recorded_redirects():
    table = committed_table()
    for title, redirects in REDIRECTS.items():
        assert table[title].get("redirects") == redirects, title
    assert sum(1 for quest in table.values() if "redirects" in quest) == len(REDIRECTS)
    assert "redirects" not in table["Unfortunate News"] and table["Unfortunate News"]["zone"] == "Lake Nerius"


def test_the_items_that_link_a_redirect_are_at_the_level_wiki_by_the_quest_it_leads_to():
    items = {item["key"]: item for item in load_strict(REPO / "derived" / "catalog.json")["items"]}
    table = QuestTable.from_data(load_strict(REPO / "derived" / "quests.json"), "quests.json")
    for title, given in GIVEN.items():
        for key, name in given.items():
            item = items[key]
            codes = [reason["code"] for reason in item["evidence"]["reasons"]]
            (link,) = [link for link in item["sources"]["quests"] if link in REDIRECTS[title]]
            assert item["name"] == name and table.by_title[title_key(link)].title == title, key
            assert item["evidence"]["level"] == "wiki" and "live-source:quest" in codes and "no-known-source" not in codes, (title, name, item["evidence"])


def test_what_no_redirect_can_give_stays_hidden():
    """The three links to a page that does not exist, and the muffin crate: its quest page (Muffin Quests) has no start zone, so it is a list of quests and gives no source."""
    items = {item["name"]: item for item in load_strict(REPO / "derived" / "catalog.json")["items"]}
    for name in ("Tinmizer's Stupendous Contraption", "Faded Gold Felt Tunic", "Boots of the Long Road", "Full Muffin Crate"):
        assert items[name]["evidence"]["level"] == "hidden" and items[name]["evidence"]["reasons"][0]["code"] == "no-known-source", name
