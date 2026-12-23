"""The class lines that the wiki's rewrite left without Beastlord and Berserker, and what is done about them: the script that finds the pages (``scripts/class_restore.py``), the hand list ``class_restore`` and the catalog that applies it.

Between the wiki pulls of 2026-12-12 and 2026-12-19 about 670 item pages had the line ``Class: ALL except X Y`` rewritten as a list of the classic classes, which has neither Beastlord nor Berserker. The game's own tooltips,
where there are any, say the old line was right for most of them. The hand list gives those items the classes of their earlier line; a tooltip of EQ Legends Tools that states a class line decides instead. Every number
of an invented page is written out here by hand; the pins of the committed lists and catalog say what is in them.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from test_catalog import CLIENT, build, items_by_key, make_wiki, quests_file, read_json, synthetic_record, with_no_held_items  # noqa: F401  (quests_file is a fixture)
from test_catalog_eqlegendstools import snapshot
from test_evidence import hand_data

from trioforge.data.catalog import main as catalog_main
from trioforge.data.catalog import validate_catalog
from trioforge.data.evidence import EvidenceError, HandLists, load_hand_lists

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "class_restore.py"
CLASSIC = "WAR CLR PAL RNG SHD DRU MNK BRD ROG SHM".split()
PLAYER = [{"kind": "public-text", "ref": "wiki item pages of 2026-12-12 and 2026-12-19"}]

_spec = importlib.util.spec_from_file_location("class_restore", SCRIPT)
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)


def page(pageid, title, line):
    """A wiki page of an item whose statsblock has this class line (the line may wrap: a ``<br>`` and a new line inside it stay)."""
    return synthetic_record(pageid, title, statsblock=f"Slot: HEAD<br>\nAC: 5<br>\nClass: {line}<br>\nRace: ALL")


def pulls(tmp_path, before, after):
    """Two finished fetches of invented pages, the dates the real pulls have."""
    return make_wiki(tmp_path / "2026-12-12", before, date="2026-12-12"), make_wiki(tmp_path / "2026-12-19", after, date="2026-12-19")


def run(tmp_path, before, after, *args):
    first, second = pulls(tmp_path, before, after)
    code = tool.main(["--before", str(first), "--after", str(second), "--date", "2026-12-22", *args])
    return code


# ---- the script: which pages ------------------------------------------------------------------------------------------------------------------------------


BEFORE = [
    page(1001, "Zorblax Helm", "ALL except NEC WIZ MAG ENC"),  # rewritten: listed
    page(1002, "Zorblax Cloak", "ALL except BRD ROG"),  # rewritten: listed, and the old line had more classes than the first fourteen
    page(1003, "Zorblax Boots", "ALL except NEC WIZ"),  # the wiki wrote ALL again: not listed
    page(1004, "Zorblax Ring", "ALL except NEC WIZ MAG ENC"),  # the new list keeps Berserker: somebody wrote that, not listed
    page(1005, "Zorblax Belt", "ALL except NEC WIZ MAG ENC"),  # the new list also lacks Paladin: changed in another way, not listed
    page(1006, "Zorblax Cape", "ALL except BST BER NEC"),  # the old line had neither: nothing to restore
    page(1007, "Zorblax Wand", "WAR CLR PAL"),  # no exclusion before: not listed
    page(1008, "Zorblax Gem", "ALL except NEC WIZ MAG ENC"),  # the new list wraps onto a second line: listed
    page(1009, "Zorblax Gone", "ALL except NEC WIZ MAG ENC"),  # not in the second pull
    page(1011, "Zorblax Orb", "ALL except BST"),  # the old line had Berserker only: listed, with Berserker
    page(1012, "Zorblax Torc", "ALL except NEC WIZ MAG ENC"),  # the wiki's new line has a word that is no class: not listed
]
AFTER = [
    page(1001, "Zorblax Helm", " ".join(CLASSIC)),
    page(1002, "Zorblax Cloak", "WAR CLR PAL RNG SHD DRU MNK SHM NEC WIZ MAG ENC"),
    page(1003, "Zorblax Boots", "ALL"),
    page(1004, "Zorblax Ring", " ".join(CLASSIC) + " BER"),
    page(1005, "Zorblax Belt", "WAR CLR RNG SHD DRU MNK BRD ROG SHM"),
    page(1006, "Zorblax Cape", "WAR CLR PAL RNG SHD DRU MNK BRD ROG SHM WIZ MAG ENC"),
    page(1007, "Zorblax Wand", "WAR CLR"),
    page(1008, "Zorblax Gem", "WAR CLR PAL RNG SHD DRU<br>\nMNK BRD ROG SHM"),
    page(1010, "Zorblax New", "WAR CLR"),
    page(1011, "Zorblax Orb", " ".join(CLASSIC + ["NEC", "WIZ", "MAG", "ENC"])),
    page(1012, "Zorblax Torc", "WAR CLR PAL RNG SHD DRU MNK BRD ROG SHM XYZ"),
]


def listed(tmp_path):
    first, second = pulls(tmp_path, BEFORE, AFTER)
    return tool.find(tool.read_pull(first), tool.read_pull(second))


def test_the_pages_that_are_listed_are_those_whose_exclusion_became_a_list_of_the_same_classes_without_the_two(tmp_path):
    found, counts = listed(tmp_path)
    assert [page_["pageid"] for page_ in found] == [1001, 1002, 1008, 1011]
    by_id = {page_["pageid"]: page_ for page_ in found}
    assert [page_["name"] for page_ in found] == ["Zorblax Helm", "Zorblax Cloak", "Zorblax Gem", "Zorblax Orb"]
    assert by_id[1001]["line"] == "ALL except NEC WIZ MAG ENC" and by_id[1001]["was"] == frozenset(CLASSIC + ["BST", "BER"])
    assert by_id[1002]["was"] == frozenset("WAR CLR PAL RNG SHD DRU MNK SHM NEC WIZ MAG ENC BST BER".split())
    assert by_id[1011]["was"] == frozenset(set(tool.CLASS_CODES) - {"BST"})  # (the old line had Berserker only: the list restores that one)
    assert counts == {"pages": 10, "exclusions": 9, "restorable": 4, "changed otherwise": 2, "unreadable": 1}


def test_the_entries_are_in_the_shape_of_the_other_sections_and_say_the_old_line(tmp_path):
    first, second = pulls(tmp_path, BEFORE, AFTER)
    found, _ = tool.find(tool.read_pull(first), tool.read_pull(second))
    section, by_tooltip = tool.entries(found, tooltips={}, before="2026-12-12", after="2026-12-19", date="2026-12-22")
    assert by_tooltip == 0 and [entry["key"] for entry in section] == ["w1001", "w1002", "w1008", "w1011"]
    helm = section[0]
    assert helm == {
        "key": "w1001",
        "name": "Zorblax Helm",
        "classes": CLASSIC + ["BST", "BER"],
        "note": "The wiki line of 2026-12-12 read \"ALL except NEC WIZ MAG ENC\"; the page of 2026-12-19 lists the same classes without Beastlord and Berserker.",
        "seal": "model",
        "source": PLAYER,
        "date": "2026-12-22",
    }
    assert section[3]["classes"] == [code for code in tool.CLASS_CODES if code != "BST"]
    hand = HandLists.from_data(hand_data(class_restore=section))  # (the loader of the build takes what the tool writes)
    assert list(hand.class_restore) == ["w1001", "w1002", "w1008", "w1011"]


def test_a_tooltip_that_states_a_class_line_gives_the_classes_and_a_later_fetch_is_read_over_an_earlier_one(tmp_path):
    def tooltip(folder, name, classes):
        raw = tmp_path / "tips" / folder / "raw"
        raw.mkdir(parents=True, exist_ok=True)
        slug = name.lower().replace(" ", "-")
        (raw / f"item-{slug}.html").write_text(f"<html><head><title>{name} - EQ Legends Tools</title></head><body><h1>{name}</h1><ul><li>Slot: HEAD</li><li>Class: {classes}</li></ul></body></html>", encoding="utf-8")
        return tmp_path / "tips" / folder

    older = tooltip("2026-12-14", "Zorblax Helm", " ".join(CLASSIC))  # (the old line's classes less the two: it says the rewrite was right for this item)
    newer = tooltip("2026-12-19", "Zorblax Helm", " ".join(CLASSIC + ["BST"]))
    tooltip("2026-12-19", "Zorblax Cloak", "WAR CLR PAL RNG SHD DRU MNK SHM NEC WIZ MAG ENC BST BER")  # (the same classes as the old line)
    tooltip("2026-12-14", "Zorblax Gem", "WAR CLR")  # (an item the pulls do not mention by this name: no entry follows from it)
    first, second = pulls(tmp_path, BEFORE, AFTER)
    found, _ = tool.find(tool.read_pull(first), tool.read_pull(second))
    tips = tool.read_tooltips([older, newer])
    section, by_tooltip = tool.entries(found, tooltips=tips, before="2026-12-12", after="2026-12-19", date="2026-12-22")
    by_key = {entry["key"]: entry for entry in section}
    assert by_tooltip == 3  # (the helm, the cloak and the gem have a tooltip)
    assert by_key["w1001"]["classes"] == CLASSIC + ["BST"]  # (the newer fetch is the one that counts: the tooltip decides, whatever the old line said)
    assert by_key["w1001"]["note"].endswith(" The game's tooltip (EQ Legends Tools, 2026-12-19) lists other classes, and decides.")
    assert by_key["w1001"]["source"] == [*PLAYER, {"kind": "url", "ref": "https://eqlegendstools.com/items/zorblax-helm/"}]
    assert by_key["w1002"]["note"].endswith("The game's tooltip (EQ Legends Tools, 2026-12-19) lists the classes of the earlier line.")
    assert by_key["w1002"]["classes"] == ["WAR", "CLR", "PAL", "RNG", "SHD", "DRU", "MNK", "SHM", "NEC", "WIZ", "MAG", "ENC", "BST", "BER"]
    assert by_key["w1008"]["classes"] == ["WAR", "CLR"]  # (the tooltip of an item decides, even a short one)
    assert "tooltip" not in by_key["w1011"]["note"]


def test_the_section_is_printed_or_written_into_a_hand_list_that_keeps_every_other_byte(tmp_path, capsys):
    assert run(tmp_path, BEFORE, AFTER) == 0
    out, err = capsys.readouterr()
    assert out.startswith('  "class_restore": [\n    {"key": "w1001"') and out.rstrip().endswith("\n  ]") and out.count('{"key": "w') == 4
    assert err.strip() == "10 pages in both pulls; 9 said ALL except before; 4 listed (0 by a tooltip); 2 changed in another way (left out); 1 unreadable after"
    base = json.dumps(hand_data(), indent=2) + "\n"
    target = tmp_path / "hand.json"
    target.write_text(base, encoding="utf-8")
    first, second = pulls(tmp_path / "again", BEFORE, AFTER)
    args = ["--before", str(first), "--after", str(second), "--date", "2026-12-22", "--into", str(target)]
    assert tool.main(args) == 0
    written = target.read_text(encoding="utf-8")
    document = json.loads(written)
    assert document["version"] == "2026-12-22" and [entry["key"] for entry in document["class_restore"]] == ["w1001", "w1002", "w1008", "w1011"]
    assert {key: value for key, value in document.items() if key not in ("version", "class_restore")} == {key: value for key, value in json.loads(base).items() if key != "version"}
    load_hand_lists(target)  # (the file is a hand list the build takes)
    assert tool.main(args) == 0 and target.read_text(encoding="utf-8") == written  # (made again, it is the same file: the section is replaced, never added twice)
    shorter = [page_ for page_ in AFTER if page_["pageid"] != 1002]
    first, second = pulls(tmp_path / "third", BEFORE, shorter)
    assert tool.main(["--before", str(first), "--after", str(second), "--date", "2026-12-23", "--into", str(target)]) == 0
    again = json.loads(target.read_text(encoding="utf-8"))
    assert again["version"] == "2026-12-23" and [entry["key"] for entry in again["class_restore"]] == ["w1001", "w1008", "w1011"]  # (replaced)


def test_a_fetch_that_is_not_finished_or_a_missing_folder_is_refused_in_one_line(tmp_path):
    first, second = pulls(tmp_path, BEFORE, AFTER)
    (second / "manifest.json").unlink()
    done = subprocess.run([sys.executable, "-I", str(SCRIPT), "--before", str(first), "--after", str(second)], capture_output=True, text=True, timeout=60)
    assert done.returncode == 2 and done.stdout == "" and len(done.stderr.strip().splitlines()) == 1 and "manifest.json" in done.stderr
    done = subprocess.run([sys.executable, "-I", str(SCRIPT), "--before", str(first), "--after", str(tmp_path / "nowhere"), "--date", "yesterday"], capture_output=True, text=True, timeout=60)
    assert done.returncode == 2 and done.stderr.startswith("error: ")
    done = subprocess.run([sys.executable, "-I", str(SCRIPT), "--before", str(first), "--after", str(first), "--tooltips", str(tmp_path / "nowhere")], capture_output=True, text=True, timeout=60)
    assert done.returncode == 2 and "no raw folder" in done.stderr


# ---- the hand list in the loader -----------------------------------------------------------------------------------------------------------------------


def entry(key="w1", name="Zorblax Helm", classes=None, **changes):
    found = {"key": key, "name": name, "classes": CLASSIC + ["BST", "BER"] if classes is None else classes, "note": "The wiki line read ALL except NEC WIZ MAG ENC.", "seal": "model", "source": PLAYER, "date": "2026-12-22"}
    found.update(changes)
    return found


def test_the_section_is_optional_and_an_entry_keeps_its_classes():
    assert dict(HandLists.from_data(hand_data()).class_restore) == {}
    hand = HandLists.from_data(hand_data(class_restore=[entry("w1"), entry("w2", "Zorblax Cape", ["ALL"])]))
    assert list(hand.class_restore) == ["w1", "w2"] and hand.class_restore["w2"]["classes"] == ["ALL"]


@pytest.mark.parametrize(
    "bad",
    [
        entry(classes=[]),
        entry(classes="WAR CLR"),
        entry(classes=["WAR", "WAR"]),
        entry(classes=["WAR", "XYZ"]),
        entry(classes=["ALL", "WAR"]),
        entry(classes=["war"]),
        entry(classes=[3]),
        {key: value for key, value in entry().items() if key != "classes"},
        {**entry(), "of": "w2"},
        entry(key="1"),
        entry(seal="rumour"),
        entry(source=[]),
    ],
)
def test_an_entry_with_no_classes_or_classes_that_are_none_is_refused(bad):
    with pytest.raises(EvidenceError):
        HandLists.from_data(hand_data(class_restore=[bad]))


# ---- the catalog applies it -------------------------------------------------------------------------------------------------------------------------------


def rules_with_list(tmp_path, entries):
    rules = tmp_path / "rules"
    shutil.copytree(REPO / "rules", rules)
    with_no_held_items(rules)
    document = read_json(rules / "hand-lists.json")
    document["class_restore"] = entries
    (rules / "hand-lists.json").write_text(json.dumps(document), encoding="utf-8")
    return rules


def classes_of(out):
    return {key: item["classes"] for key, item in items_by_key(out).items()}


RECORDS = [
    page(9101, "Zorblax Helm", " ".join(CLASSIC)),  # the rewrite: restored
    page(9102, "Zorblax Cape", " ".join(CLASSIC + ["BST", "BER"])),  # the wiki has them already, as the entry says: idle
    page(9103, "Zorblax Wand", "WAR CLR BST"),  # the wiki wrote the line again, with one of the two: left as it is
    page(9104, "Quuxen Belt", " ".join(CLASSIC)),  # the entry names another item by this key: stale, not applied
    page(9105, "Zorblax Orb", " ".join(CLASSIC)),  # restored with Beastlord only
    page(9106, "Zorblax Torc", "WAR CLR"),  # restored to everyone
]
ENTRIES = [
    entry("w9101", "Zorblax Helm", CLASSIC + ["BST", "BER"]),
    entry("w9102", "Zorblax Cape", CLASSIC + ["BST", "BER"]),
    entry("w9103", "Zorblax Wand", CLASSIC + ["BST", "BER"]),
    entry("w9104", "Wrong Name", CLASSIC + ["BST", "BER"]),
    entry("w9105", "Zorblax Orb", CLASSIC + ["BST"]),
    entry("w9106", "Zorblax Torc", ["ALL"]),
    entry("w9999", "Gone Item", CLASSIC + ["BST", "BER"]),  # (no page has this key)
]


def test_the_catalog_gives_the_listed_items_the_classes_of_their_earlier_line_and_counts_what_it_did(tmp_path, quests_file):  # noqa: F811
    rules = rules_with_list(tmp_path, ENTRIES)
    summary, out = build(tmp_path, RECORDS, quests_file, rules=rules)
    assert classes_of(out) == {
        "w9101": CLASSIC + ["BST", "BER"],
        "w9102": CLASSIC + ["BST", "BER"],
        "w9103": ["WAR", "CLR", "BST"],
        "w9104": CLASSIC,
        "w9105": CLASSIC + ["BST"],
        "w9106": ["ALL"],
    }
    assert summary["class_restore"] == {"entries": 7, "restored": 3, "gained": {"BST": 3, "BER": 2}, "tooltip": [], "idle": ["w9102"], "edited_since": ["w9103"], "stale": 2}
    assert read_json(out / "catalog-summary.json")["class_restore"] == summary["class_restore"]
    validate_catalog(read_json(out / "catalog.json"))  # (every item still fits the schema)


def test_a_catalog_made_with_no_entry_changes_nothing_and_says_so(tmp_path, quests_file):  # noqa: F811
    summary, out = build(tmp_path, RECORDS, quests_file, rules=rules_with_list(tmp_path, []))
    assert summary["class_restore"] == {"entries": 0, "restored": 0, "gained": {"BST": 0, "BER": 0}, "tooltip": [], "idle": [], "edited_since": [], "stale": 0}
    assert classes_of(out)["w9101"] == CLASSIC and classes_of(out)["w9106"] == ["WAR", "CLR"]


def test_a_tooltip_that_states_the_class_line_decides_and_the_entry_is_left_unused(tmp_path, quests_file):  # noqa: F811
    from test_catalog_eqlegendstools import WIKI_CHECKMATE  # (a page with the title Checkmate: its tooltip says Class: WAR MNK ROG BER)

    wiki = page(73036, "Checkmate", " ".join(CLASSIC))
    wiki["content"] = WIKI_CHECKMATE["content"].replace("Class: WAR MNK ROG BER", "Class: " + " ".join(CLASSIC))
    rules = rules_with_list(tmp_path, [entry("w73036", "Checkmate", CLASSIC + ["BST", "BER"])])
    summary, out = build(tmp_path, [wiki], quests_file, rules=rules, eqlegendstools_dir=snapshot(tmp_path))
    item = items_by_key(out)["w73036"]
    assert item["origin"]["overrides_wiki"] is True and item["classes"] == ["WAR", "MNK", "ROG", "BER"]  # (the tooltip's: the item keeps it)
    assert summary["class_restore"] == {"entries": 1, "restored": 0, "gained": {"BST": 0, "BER": 0}, "tooltip": ["w73036"], "idle": [], "edited_since": [], "stale": 0}
    again, out = build(tmp_path / "plain", [wiki], quests_file, rules=rules_with_list(tmp_path / "plain", [entry("w73036", "Checkmate", CLASSIC + ["BST", "BER"])]))
    assert items_by_key(out)["w73036"]["classes"] == CLASSIC + ["BST", "BER"] and again["class_restore"]["restored"] == 1  # (with no tooltip in the build, the entry applies)


def test_the_command_says_what_the_list_did(tmp_path, quests_file, capsys, monkeypatch):  # noqa: F811
    wiki = make_wiki(tmp_path / "wiki", RECORDS)
    monkeypatch.setattr("trioforge.data.catalog.REPO_ROOT", REPO)
    code = catalog_main(["--wiki", str(wiki), "--client", str(CLIENT), "--out", str(tmp_path / "out"), "--quests", str(quests_file), "--rules", str(rules_with_list(tmp_path, ENTRIES)),
                         "--date", "2026-10-14", "--workers", "0"])  # fmt: skip
    assert code == 0
    assert "class restore (7 entries): 3 restored (Beastlord 3, Berserker 2), 0 by a tooltip, 1 idle, 1 edited since, 2 stale" in capsys.readouterr().out


# ---- the committed list and the committed catalog ---------------------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def committed():
    document = json.loads((REPO / "derived" / "catalog.json").read_text(encoding="utf-8"))
    return {item["key"]: item for item in document["items"]}


HAND = REPO / "rules" / "hand-lists.json"
FULL = CLASSIC + ["BST", "BER"]


def test_the_committed_list_holds_the_pages_of_the_rewrite_in_the_shape_the_tool_writes():
    lists = json.loads(HAND.read_text(encoding="utf-8"))
    section = lists["class_restore"]
    hand = load_hand_lists(HAND)
    assert len(section) == len(hand.class_restore) == 668 and lists["version"] == "2026-12-22"
    assert [entry_["key"] for entry_ in section] == sorted((entry_["key"] for entry_ in section), key=lambda key: int(key[1:]))  # (by page id, as the tool writes them)
    assert all(entry_["seal"] == "model" and entry_["date"] == "2026-12-22" and entry_["source"][0] == PLAYER[0] for entry_ in section)
    assert all('"ALL except' in entry_["note"] and entry_["note"].startswith("The wiki line of 2026-12-12 read ") for entry_ in section)
    assert all(entry_["classes"] == [code for code in tool.CLASS_CODES if code in entry_["classes"]] for entry_ in section)  # (in the order of the class ids)
    by_key = {entry_["key"]: entry_ for entry_ in section}
    assert by_key["w35504"]["name"] == "Hardened Bone Spaulders" and by_key["w35504"]["classes"] == FULL  # ("ALL except NEC WIZ MAG ENC")
    assert by_key["w638"]["name"] == "Smoldering Cudgel" and by_key["w638"]["classes"] == CLASSIC  # (its tooltip says neither: the entry follows it)
    assert by_key["w34302"]["name"] == "Wraith Bone Hammer" and by_key["w34302"]["classes"] == CLASSIC + ["BST"]
    assert by_key["w35502"]["classes"] == CLASSIC + ["BST"]  # (Guard Captain's Mallet)
    tooltips = {key for key, entry_ in by_key.items() if "tooltip" in entry_["note"]}
    assert tooltips == {"w638", "w33623", "w34297", "w34302", "w35502", "w35504", "w43744"}
    assert all(any(source["ref"].startswith("https://eqlegendstools.com/items/") for source in by_key[key]["source"]) for key in tooltips)


def test_the_committed_catalog_has_the_two_classes_back_on_the_items_of_the_rewrite_and_the_tooltip_decides_where_there_is_one(committed):
    assert committed["w35504"]["name"] == "Hardened Bone Spaulders" and committed["w35504"]["classes"] == FULL  # (BST and BER: the tooltip of the game says so)
    smoldering = committed["w638"]
    assert smoldering["name"] == "Smoldering Cudgel" and smoldering["classes"] == CLASSIC and smoldering["origin"]["overrides_wiki"]  # (neither: a tooltip in the pull the catalog is made from)
    assert committed["w34302"]["classes"] == CLASSIC + ["BST"] and committed["w35502"]["classes"] == CLASSIC + ["BST"]
    assert committed["w33623"]["classes"] == FULL and committed["w34297"]["classes"] == FULL
    section = load_hand_lists(HAND).class_restore
    summary = read_json(REPO / "derived" / "catalog-summary.json")["class_restore"]
    for key, wanted in section.items():
        if key in summary["tooltip"] or key in summary["edited_since"]:
            continue
        assert committed[key]["classes"] == wanted["classes"], key  # (every other entry is what the list says)
    assert summary["entries"] == 668 and summary["stale"] == 0 and summary["edited_since"] == []
    assert summary["restored"] + len(summary["idle"]) + len(summary["tooltip"]) == 668
    assert summary["gained"]["BST"] > 600 and summary["gained"]["BER"] == summary["gained"]["BST"] - 2  # (the two items whose tooltip lists Beastlord and not Berserker are the ones that differ)


def test_the_pages_that_the_wiki_rewrote_and_mended_in_part_are_not_listed_and_keep_one_of_the_two(committed):
    """The 13 pages that the wiki rewrote and then mended in part are not on the list: they have the classes the wiki gives them (one of the two), or the tooltip's (Nathsar Vambraces: both)."""
    mended = {"w34508", "w33624", "w33626", "w34617", "w34472", "w58999", "w58998", "w58997", "w58996", "w58994", "w58995", "w59000", "w16920"}
    assert not mended & set(load_hand_lists(HAND).class_restore)
    assert all(committed[key]["classes"] != ["ALL"] and {"BST", "BER"} & set(committed[key]["classes"]) for key in mended)
