"""The rules of the Pet gear section (``rules/pets.json``, ``trioforge.pets``): which classes have a pet, the set of classes every pet of a trio can use, how many pets a trio has out and how many
slots they have, and what the loader refuses. The words and the weapons of the section are ``test_site_petgear.py``'s."""

import copy
import json
from pathlib import Path

import pytest

from trioforge import pets
from trioforge.classes import CLASS_CODES

ROOT = Path(__file__).resolve().parents[2]
FILE = ROOT / "rules" / "pets.json"


@pytest.fixture(scope="module")
def rules():
    return pets.load()


def document():
    return json.loads(FILE.read_text(encoding="utf-8"))


def write(tmp_path, doc):
    path = tmp_path / "pets.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


def test_the_committed_file_loads_and_every_fact_has_a_seal_a_source_and_a_date(rules):
    assert rules.version == "2026-12-14"
    assert len(rules.facts) == len({fact.id for fact in rules.facts})
    for fact in rules.facts:
        assert fact.id.startswith("pets.")
        assert fact.seal in {"client", "developer", "measured", "player", "model"}
        assert fact.sources and all(source.text for source in fact.sources)
        assert len(fact.date) == 10
    assert [fact.id for fact in rules.facts if fact.status == "open"] == ["pets.newer_pets_class", "pets.haste_with_spell", "pets.lore_weapon"]
    assert all(fact.value is None for fact in rules.facts if fact.status == "open")


def test_the_seven_classes_with_a_pet(rules):
    assert set(rules.pet_classes) == {"MAG", "NEC", "ENC", "BST", "SHM", "SHD", "DRU"}
    assert list(rules.pet_classes) == sorted(rules.pet_classes, key=CLASS_CODES.index)  # (the order of the class ids, whatever the file says)


@pytest.mark.parametrize(
    ("trio", "has_pet"),
    [
        (("MAG", "NEC", "ENC"), True),
        (("CLR", "PAL", "WAR"), False),
        (("BRD", "BER", "MNK"), False),
        (("DRU", "CLR", "WAR"), True),
        (("SHD", "ROG", "WIZ"), True),
        (("WIZ", "ROG", "RNG"), False),
    ],
)
def test_a_trio_has_a_pet_when_one_of_its_classes_does(rules, trio, has_pet):
    assert pets.has_pet(trio, rules) is has_pet


def test_a_slug_says_it_the_same_way(rules):
    assert pets.has_pet("mag-nec-enc", rules) is True
    assert pets.has_pet("clr-pal-war", rules) is False
    assert pets.has_pet("SHD-CLR-PAL", rules) is True  # (case and order of the codes do not matter)


def test_the_classes_every_pet_can_use_are_warrior_and_the_three_classes_in_the_order_of_the_class_ids(rules):
    assert pets.shared_classes(("ENC", "MAG", "NEC"), rules) == ("WAR", "NEC", "MAG", "ENC")
    assert pets.shared_classes(("SHM", "SHD", "CLR"), rules) == ("WAR", "CLR", "SHD", "SHM")


def test_a_warrior_in_the_trio_is_one_class_and_not_two(rules):
    assert pets.shared_classes(("WAR", "CLR", "DRU"), rules) == ("WAR", "CLR", "DRU")


def test_the_classes_of_one_kind_of_pet_are_the_shared_ones_and_its_own_class(rules):
    trio = ("MAG", "NEC", "ENC")
    assert pets.pet_classes(trio, "MAG", "water pet", rules) == ("WAR", "ROG", "NEC", "MAG", "ENC")
    assert pets.pet_classes(trio, "MAG", "Monster Summoning pet", rules) == ("WAR", "NEC", "MAG", "ENC", "BER")
    assert pets.pet_classes(trio, "ENC", "pet", rules) == ("WAR", "PAL", "NEC", "MAG", "ENC")  # (the Paladin class is not one of the trio's)
    assert pets.pet_classes(("SHM", "SHD", "CLR"), "SHD", "pet", rules) == ("WAR", "CLR", "SHD", "SHM")  # (its own class is a class of the trio already)


def test_a_pet_whose_class_is_not_known_has_the_shared_classes_alone(rules):
    assert pets.pet_classes(("DRU", "CLR", "PAL"), "DRU", "pet", rules) == ("WAR", "CLR", "PAL", "DRU")


def test_the_kinds_of_pet_of_a_trio_with_their_extra_class(rules):
    kinds = pets.kinds(("MAG", "ENC", "DRU"), rules)
    assert kinds == [
        pets.Kind("DRU", "pet", None),
        pets.Kind("MAG", "water pet", "ROG"),
        pets.Kind("MAG", "air pet", "MNK"),
        pets.Kind("MAG", "fire pet", "WIZ"),
        pets.Kind("MAG", "earth pet", "RNG"),
        pets.Kind("MAG", "Monster Summoning pet", "BER"),
        pets.Kind("ENC", "pet", "PAL"),
    ]  # (in the order of the class ids, and the Druid's extra class is None: not known yet)
    assert pets.kinds(("CLR", "PAL", "WAR"), rules) == []


@pytest.mark.parametrize(
    ("trio", "count"),
    [
        (("MAG", "NEC", "ENC"), 3),
        (("MAG", "NEC", "CLR"), 2),
        (("BST", "SHM", "MAG"), 2),  # (the Shaman does not count: only Magician, Necromancer, Enchanter and Beastlord do)
        (("SHM", "SHD", "DRU"), 1),
        (("MAG", "CLR", "WAR"), 1),
        (("BST", "BER", "ROG"), 1),
        (("CLR", "PAL", "WAR"), 0),
    ],
)
def test_the_pets_a_trio_has_out_at_once(rules, trio, count):
    assert pets.pet_count(trio, rules) == count


def test_the_named_artes(rules):
    assert pets.at_once_reason(("MAG", "NEC", "ENC"), rules) == "the Summoner Arte"
    assert pets.at_once_reason(("MAG", "NEC", "CLR"), rules) == "Bifurcation"
    assert pets.at_once_reason(("MAG", "CLR", "WAR"), rules) is None
    assert pets.at_once_reason(("CLR", "PAL", "WAR"), rules) is None


@pytest.mark.parametrize(
    ("trio", "slots"),
    [
        (("MAG", "NEC", "ENC"), 10),  # 4 + 3 + 2 + 1
        (("MAG", "BST", "NEC"), 12),  # 4 + 3 + 3 + 2: the most there is
        (("SHM", "SHD", "CLR"), 5),  # 4 + 1 (the Shaman) + 0 (the Shadow Knight adds none)
        (("DRU", "SHM", "ENC"), 7),
        (("CLR", "PAL", "WAR"), 4),
    ],
)
def test_the_slots_of_the_pet_inventory(rules, trio, slots):
    assert pets.slot_count(trio, rules) == slots


def test_the_slots_never_pass_the_most(rules):
    most = {code: 99 for code in rules.slots_per_class}
    doc = document()
    for fact in doc["facts"]:
        if fact["id"] == "pets.slots":
            fact["value"]["per_class"] = most
    changed = pets.parse(doc)
    assert pets.slot_count(("MAG", "BST", "NEC"), changed) == 12


@pytest.mark.parametrize("bad", [("MAG", "NEC"), ("MAG", "NEC", "MAG"), ("MAG", "NEC", "XXX"), "mag-nec"])
def test_a_trio_is_three_different_classes(rules, bad):
    with pytest.raises(ValueError):
        pets.shared_classes(bad, rules)


def test_the_loader_refuses_a_fact_with_no_seal(tmp_path):
    doc = document()
    del doc["facts"][0]["seal"]
    with pytest.raises(pets.PetRulesError, match="seal"):
        pets.load(write(tmp_path, doc))


def test_the_loader_refuses_an_unknown_seal(tmp_path):
    doc = document()
    doc["facts"][0]["seal"] = "rumour"
    with pytest.raises(pets.PetRulesError):
        pets.load(write(tmp_path, doc))


def test_the_loader_refuses_a_fact_with_no_source(tmp_path):
    doc = document()
    doc["facts"][0]["source"] = []
    with pytest.raises(pets.PetRulesError):
        pets.load(write(tmp_path, doc))


def test_the_loader_refuses_a_private_looking_source(tmp_path):
    doc = document()
    doc["facts"][0]["source"] = [{"kind": "private-measured", "ref": "maintainer's private observation"}]
    with pytest.raises(pets.PetRulesError):
        pets.load(write(tmp_path, doc))


@pytest.mark.parametrize("ref", ["the file " + "eq" + "game" + ".exe of the client", "an off" + "set in the client", "address 0" + "x1234", "a call at R" + "VA 5"])
def test_the_loader_refuses_a_source_that_points_into_the_games_program(tmp_path, ref):
    doc = document()
    doc["facts"][0]["source"] = [{"kind": "public-text", "ref": ref}]
    with pytest.raises(pets.PetRulesError, match="program"):
        pets.load(write(tmp_path, doc))


def test_a_source_may_say_observation_and_reservation_and_the_like(tmp_path):
    doc = document()
    doc["facts"][0]["source"] = [{"kind": "public-text", "ref": "a reservation made by observation of the client's data"}]
    assert pets.load(write(tmp_path, doc)).facts[0].sources[0].text.startswith("a reservation")


def test_the_loader_refuses_the_same_id_twice(tmp_path):
    doc = document()
    doc["facts"].append(copy.deepcopy(doc["facts"][0]))
    with pytest.raises(pets.PetRulesError, match="twice"):
        pets.load(write(tmp_path, doc))


def test_an_open_fact_has_no_value_and_a_settled_one_has_one(tmp_path):
    doc = document()
    open_one = next(fact for fact in doc["facts"] if fact["status"] == "open")
    open_one["value"] = True
    with pytest.raises(pets.PetRulesError):
        pets.load(write(tmp_path, doc))
    doc = document()
    settled = next(fact for fact in doc["facts"] if fact["status"] == "active")
    settled["value"] = None
    with pytest.raises(pets.PetRulesError):
        pets.load(write(tmp_path, doc))


def test_the_loader_refuses_a_missing_fact_the_code_reads(tmp_path):
    doc = document()
    doc["facts"] = [fact for fact in doc["facts"] if fact["id"] != "pets.slots"]
    with pytest.raises(pets.PetRulesError, match="pets.slots"):
        pets.load(write(tmp_path, doc))


def test_the_loader_refuses_a_value_of_the_wrong_shape(tmp_path):
    doc = document()
    for fact in doc["facts"]:
        if fact["id"] == "pets.classes":
            fact["value"] = ["MAG", "XXX"]
    with pytest.raises(pets.PetRulesError, match="pets.classes"):
        pets.load(write(tmp_path, doc))


def test_the_loader_refuses_a_file_that_repeats_a_key(tmp_path):
    path = tmp_path / "pets.json"
    path.write_text('{"version": "2026-12-14", "version": "2026-12-15", "facts": []}', encoding="utf-8")
    with pytest.raises(pets.PetRulesError):
        pets.load(path)


def test_the_loader_refuses_a_file_that_is_not_json(tmp_path):
    path = tmp_path / "pets.json"
    path.write_text("{", encoding="utf-8")
    with pytest.raises(pets.PetRulesError):
        pets.load(path)


def test_the_file_is_not_one_of_the_files_a_rules_reader_takes():
    # the rules loader reads rules/rules.json only: this file has its own schema and its own reader
    assert (ROOT / "rules" / "pets.schema.json").is_file()
    assert "rules" not in document()


# ---- the seal of a fact and the kind of its source -------------------------------------------------------------------------------------------
# The convention of rules/rules.json (test_rules.py): "client" is a fact read from a text file that ships with the game client, and its source names that file (client-file); a fact that is the client's
# own calculation or behaviour, and no named file, has the seal "measured" and the one fixed game-client label; "developer" is a statement or a patch note; "player" is what the wiki and the players give; "model"
# is a judgment of ours. Where it cannot be told which a fact is, the weaker seal is the one it gets.

GAME_CLIENT = "EverQuest Legends client, build of 2026-11-17: the client's own calculation"
SEALS_NOW = {
    "pets.classes": "player",
    "pets.warrior": "player",
    "pets.extra_class": "player",
    "pets.newer_pets_class": "player",
    "pets.item_classes": "player",
    "pets.shared_inventory": "developer",
    "pets.at_once": "developer",
    "pets.slots": "player",
    "pets.damage_ratio": "developer",
    "pets.no_pet_mark": "player",
    "pets.haste_with_spell": "player",
    "pets.lore_weapon": "player",
}


def kinds_of(doc, fact_id):
    return [source["kind"] for fact in doc["facts"] if fact["id"] == fact_id for source in fact["source"]]


def test_the_seal_of_each_of_the_twelve_facts():
    assert {fact["id"]: fact["seal"] for fact in document()["facts"]} == SEALS_NOW


def test_a_seal_and_the_kind_of_its_sources_go_together_in_the_committed_file():
    for fact in document()["facts"]:
        kinds = {source["kind"] for source in fact["source"]}
        if fact["seal"] == "client":
            assert kinds == {"client-file"}, fact["id"]  # (a file that ships with the client, named)
        elif fact["seal"] == "measured":
            assert "game-client" in kinds and all(source["ref"] == GAME_CLIENT for source in fact["source"] if source["kind"] == "game-client"), fact["id"]
        elif fact["seal"] in ("developer", "player"):
            assert kinds <= {"url", "public-text"}, fact["id"]
        else:
            assert fact["seal"] == "model" and all(source["ref"] == "TrioForge judgment" for source in fact["source"]), fact["id"]
        for source in fact["source"]:
            assert "game client" not in source["ref"] or source["kind"] == "game-client", (fact["id"], "a source that names the client is a client file or the fixed label")


def test_no_url_of_a_source_is_the_front_page_of_a_site():
    from urllib.parse import urlparse

    for fact in document()["facts"]:
        for source in fact["source"]:
            if source["kind"] == "url":
                assert urlparse(source["ref"]).path not in ("", "/") or urlparse(source["ref"]).query, (fact["id"], source["ref"])


def with_sources(fact_id, seal, sources):
    doc = document()
    for fact in doc["facts"]:
        if fact["id"] == fact_id:
            fact["seal"] = seal
            fact["source"] = sources
    return doc


@pytest.mark.parametrize(
    ("seal", "sources"),
    [
        ("client", [{"kind": "public-text", "ref": "pet data of the game client"}]),  # (a client file is a named file)
        ("client", [{"kind": "client-file", "ref": "spells_us.txt"}, {"kind": "public-text", "ref": "a post"}]),
        ("measured", [{"kind": "public-text", "ref": "a measurement"}]),  # (measured rests on the client's own calculation, which has its one label)
        ("developer", [{"kind": "client-file", "ref": "spells_us.txt"}]),
        ("player", [{"kind": "game-client", "ref": GAME_CLIENT}]),
        ("model", [{"kind": "public-text", "ref": "a guess"}]),
        ("player", [{"kind": "url", "ref": "https://eqlwiki.com/"}]),  # (a wiki page has its address, and the front page is none)
    ],
)
def test_the_loader_refuses_a_seal_that_its_sources_do_not_bear_out(tmp_path, seal, sources):
    with pytest.raises(pets.PetRulesError, match="seal|source|address"):
        pets.load(write(tmp_path, with_sources("pets.classes", seal, sources)))


@pytest.mark.parametrize(
    ("seal", "sources"),
    [
        ("client", [{"kind": "client-file", "ref": "spells_us.txt"}]),
        ("client", [{"kind": "client-file", "ref": "Resources/basedata.txt"}, {"kind": "client-file", "ref": "dbstr_us.txt"}]),
        ("measured", [{"kind": "game-client", "ref": GAME_CLIENT}]),
        ("measured", [{"kind": "client-file", "ref": "Resources/skillcaps.txt"}, {"kind": "game-client", "ref": GAME_CLIENT}]),
        ("developer", [{"kind": "public-text", "ref": "a patch note"}]),
        ("player", [{"kind": "url", "ref": "https://eqlwiki.com/index.php?title=Some_page"}]),
        ("model", [{"kind": "public-text", "ref": "TrioForge judgment"}]),
    ],
)
def test_the_loader_takes_a_seal_with_the_sources_the_convention_gives_it(tmp_path, seal, sources):
    found = pets.load(write(tmp_path, with_sources("pets.classes", seal, sources)))
    assert found.fact("pets.classes").seal == seal


@pytest.mark.parametrize("source", [{"kind": "client-file", "ref": "notes.txt"}, {"kind": "game-client", "ref": "the client"}])
def test_the_schema_knows_which_client_files_there_are_and_the_one_label(tmp_path, source):
    with pytest.raises(pets.PetRulesError):
        pets.load(write(tmp_path, with_sources("pets.classes", "client" if source["kind"] == "client-file" else "measured", [source])))
