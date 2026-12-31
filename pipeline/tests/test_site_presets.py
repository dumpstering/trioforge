"""The presets of the trio page (``trioforge/site/presets.json``): the schema, the loader, and what the loader hands the build.

A preset is data: a plain name and sentence, the builds it is offered for, and the multipliers it sets on the page's own priorities and sliders. These tests hold the committed file to its schema
and to the things it is written against (the stats of the priorities control, the weight groups of the model, the builds of the model), and the loader to refusing a file that is not right. The
build's use of the file (the data file of the page, the section of the Rules page) is in ``test_site_presets_build.py``; the control itself is in ``tests-js/presets.test.mjs`` and
``tests-e2e/presets.spec.mjs``.
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path

import pytest

from trioforge import rules as rules_module
from trioforge.model import roles
from trioforge.site import presets

REPO = Path(__file__).resolve().parents[2]
PRIORITIES_JS = REPO / "pipeline" / "trioforge" / "site" / "static" / "priorities.js"


@pytest.fixture(scope="module")
def book():
    return presets.load()


def document() -> dict:
    return copy.deepcopy(json.loads(presets.PRESETS_FILE.read_text(encoding="utf-8")))


def refused(doc: dict, tmp_path: Path, fragment: str) -> None:
    path = tmp_path / "presets.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(presets.PresetError, match=fragment):
        presets.load(path)


# ---- the committed file -----------------------------------------------------------------------------------------------------


def test_the_committed_file_loads_and_is_dated_and_marked_as_a_judgment(book):
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", book.version)
    assert book.seal == "model"  # the seal of a judgment constant (content.SEALS)
    assert book.source == "TrioForge judgment"
    assert len(book.notes) >= 1


def test_the_first_preset_is_balanced_and_sets_nothing_for_any_build(book):
    first = book.presets[0]
    assert first.id == "balanced" and first.label == "Balanced"
    assert first.builds == roles.ROLES
    for sets in first.sets.values():
        assert sets.priorities == () and sets.groups == ()


def test_every_other_preset_sets_something_for_every_build_it_is_offered_for(book):
    for preset in book.presets[1:]:
        assert set(preset.sets) == set(preset.builds), preset.id
        for build, sets in preset.sets.items():
            assert sets.priorities or sets.groups, (preset.id, build)


def test_every_preset_maps_only_onto_stats_and_weight_groups_that_exist(book):
    for preset in book.presets:
        for build, sets in preset.sets.items():
            assert build in roles.ROLES, (preset.id, build)
            assert {stat for stat, _ in sets.priorities} <= set(presets.STATS), (preset.id, build)
            assert {group for group, _ in sets.groups} <= set(roles.WEIGHT_GROUPS), (preset.id, build)
            for _, multiplier in sets.groups:
                assert multiplier in roles.MULTIPLIERS and multiplier != 1, (preset.id, build)


def test_the_stats_and_groups_of_the_loader_are_those_of_the_model_and_the_priorities_control():
    assert presets.GROUPS == tuple(roles.WEIGHT_GROUPS)
    text = PRIORITIES_JS.read_text(encoding="utf-8")
    block = re.search(r"export const STATS = Object\.freeze\(\[(.*?)\]\);", text, re.S)
    assert block is not None
    assert tuple(re.findall(r'\["(\w+)", "[^"]+"\]', block.group(1))) == presets.STATS
    steps = re.search(r"export const STEPS = Object\.freeze\(\[(.*?)\]\);", text, re.S)
    assert steps is not None
    assert re.findall(r'\["(\w)", "\w+", "x([0-9.]+)"\]', steps.group(1)) == [("0", "0"), ("l", "0.5"), ("n", "1"), ("h", "2"), ("t", "4")]
    assert presets.STEP_CHARACTERS == {0: "0", 0.5: "l", 1: "n", 2: "h", 4: "t"}


def test_the_schema_holds_the_same_stats_groups_and_builds(book):
    schema = json.loads(presets.SCHEMA_FILE.read_text(encoding="utf-8"))["$defs"]
    assert tuple(schema["stat"]["enum"]) == presets.STATS
    assert tuple(schema["group"]["enum"]) == presets.GROUPS
    assert tuple(schema["build"]["enum"]) == roles.ROLES


def test_each_label_and_sentence_is_short_and_plain_and_no_two_labels_are_alike(book):
    labels = [preset.label for preset in book.presets]
    assert len(set(labels)) == len(labels)
    for preset in book.presets:
        assert preset.says.endswith("."), preset.id
        assert len(preset.says) <= 300, preset.id
        assert not re.search(r"[0-9]", preset.says), f"{preset.id}: a number belongs to the multipliers, which the page lists beside the sentence"
    assert [left.id for left in book.left_out] == ["long-fights"]
    assert not {left.id for left in book.left_out} & {preset.id for preset in book.presets}


def test_a_build_that_a_preset_overrides_is_one_it_is_offered_for_and_the_override_is_used(book):
    resists = next(preset for preset in book.presets if preset.id == "resists")
    assert dict(resists.sets["tank"].priorities) == {"resists": 4}
    assert dict(resists.sets["shield"].priorities) == {"resists": 2}  # the shield caster weighs resists at 1.5: the same multiplier would be far too much there


# ---- the words and the values -----------------------------------------------------------------------------------------------


def test_words_say_the_stats_in_the_order_of_the_control_and_then_the_groups():
    sets = presets.Sets(priorities=(("hp", 2), ("atk", 0.5)), groups=(("regen", 2), ("SV", 0.5)))
    assert presets.words(sets) == "hit points x2, attack x0.5, resists x0.5, regeneration x2"
    assert presets.words(presets.Sets()) == "nothing moved"


def test_the_address_values_of_a_preset_are_a_character_for_each_stat_and_each_group():
    survive = presets.Sets(priorities=(("hp", 2), ("ac", 2), ("atk", 0.5), ("haste", 0.5)))
    assert presets.address_values(survive) == ("11111", "hhnlnlnn")
    assert presets.address_values(presets.Sets()) == ("11111", "nnnnnnnn")
    both = presets.Sets(priorities=(("resists", 4), ("end", 0)), groups=(("MANA", 0.5), ("regen", 2)))
    assert presets.address_values(both) == ("1h112", "nnnnnnt0")


def test_a_preset_link_is_an_ordinary_weights_link(book):
    """A link of a preset is the address the page writes for those weights: the values `w` and `p` and nothing else, and every preset's own values pass the page's readers (`w` is one of h, 1, 2 for each of
    the five groups, `p` one of 0, l, n, h, t for each of the eight stats)."""
    for preset in book.presets:
        for build, sets in preset.sets.items():
            w, p = presets.address_values(sets)
            assert re.fullmatch(r"[h12]{5}", w) and re.fullmatch(r"[0lnht]{8}", p), (preset.id, build)
            assert (w, p) == ("11111", "nnnnnnnn") or preset.id != "balanced"


# ---- a file that is not right ------------------------------------------------------------------------------------------------


def test_a_stat_that_the_control_does_not_have_is_refused(tmp_path):
    doc = document()
    doc["presets"][1]["priorities"] = {"charisma": 2}
    refused(doc, tmp_path, "priorities")


def test_a_multiplier_that_is_not_a_step_of_the_control_is_refused(tmp_path):
    doc = document()
    doc["presets"][1]["priorities"] = {"hp": 3}
    refused(doc, tmp_path, "priorities")


def test_a_group_that_the_sliders_do_not_have_is_refused(tmp_path):
    doc = document()
    doc["presets"][1]["groups"] = {"DMG": 2}
    refused(doc, tmp_path, "groups")


def test_a_slider_position_that_is_not_one_of_the_two_that_move_is_refused(tmp_path):
    doc = document()
    doc["presets"][1]["groups"] = {"AC": 4}
    refused(doc, tmp_path, "groups")


def test_a_build_the_model_does_not_have_is_refused(tmp_path):
    doc = document()
    doc["presets"][1]["builds"] = ["tank", "healer"]
    refused(doc, tmp_path, "builds")


def test_an_override_for_a_build_the_preset_is_not_offered_for_is_refused(tmp_path):
    doc = document()
    doc["presets"][1]["by_build"] = {"melee": {"priorities": {"hp": 2}}}
    refused(doc, tmp_path, "by_build")


def test_a_preset_that_sets_nothing_for_a_build_is_refused_and_so_is_one_that_is_not_balanced_but_first(tmp_path):
    doc = document()
    doc["presets"][1]["priorities"] = {}
    refused(doc, tmp_path, "sets nothing")
    doc = document()
    doc["presets"].reverse()
    refused(doc, tmp_path, "first")


def test_a_repeated_id_or_label_is_refused(tmp_path):
    doc = document()
    doc["presets"][2]["id"] = doc["presets"][1]["id"]
    refused(doc, tmp_path, "twice")
    doc = document()
    doc["presets"][2]["label"] = doc["presets"][1]["label"]
    refused(doc, tmp_path, "twice")


def test_a_field_the_schema_does_not_know_is_refused(tmp_path):
    doc = document()
    doc["presets"][1]["colour"] = "red"
    refused(doc, tmp_path, "colour")


def test_a_file_that_is_not_json_or_not_there_is_refused(tmp_path):
    bad = tmp_path / "presets.json"
    bad.write_text("{", encoding="utf-8")
    with pytest.raises(presets.PresetError, match="not JSON"):
        presets.load(bad)
    with pytest.raises(presets.PresetError, match="cannot be read"):
        presets.load(tmp_path / "none.json")


def test_a_preset_that_is_the_same_for_every_build_may_leave_the_override_out(tmp_path):
    doc = document()
    for preset in doc["presets"]:
        preset.pop("by_build", None)
    path = tmp_path / "presets.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    loaded = presets.load(path)
    resists = next(preset for preset in loaded.presets if preset.id == "resists")
    assert dict(resists.sets["shield"].priorities) == {"resists": 4}


# ---- the file of the page ----------------------------------------------------------------------------------------------------


class _Credit:
    release = "data-2026-12-13"
    license = "CC BY-SA 4.0"
    attribution = "Test attribution."


def test_the_file_of_the_page_has_the_fields_every_data_file_starts_with_and_a_set_for_each_build(book):
    text = presets.presets_json(book, _Credit)
    assert text.endswith("\n") and "\n" not in text[:-1]
    document = json.loads(text)
    assert list(document)[:5] == ["v", "release", "license", "attribution", "presets"]
    assert document["v"] == presets.FORMAT and document["release"] == "data-2026-12-13"
    assert [entry["id"] for entry in document["presets"]] == [preset.id for preset in book.presets]
    for entry, preset in zip(document["presets"], book.presets, strict=True):
        assert set(entry) == {"id", "label", "says", "sets"}
        assert set(entry["sets"]) == set(preset.builds)
        for build, shown in entry["sets"].items():
            sets = preset.sets[build]
            assert shown["words"] == presets.words(sets)
            assert shown["p"] == dict(sets.priorities) and shown["g"] == dict(sets.groups)


def test_the_file_of_the_page_is_small(book):
    assert len(presets.presets_json(book, _Credit).encode("utf-8")) < 4 * 1024


def test_the_rows_of_the_rules_page_say_every_preset_and_every_build_with_its_words(book):
    rows = presets.rows(book)
    assert [row.id for row in rows] == [preset.id for preset in book.presets]
    survive = next(row for row in rows if row.id == "survive")
    assert survive.builds == (("Tank", "hit points x2, armor class x2, attack x0.5, haste x0.5"), ("Shield caster", "hit points x2, armor class x2, attack x0.5, haste x0.5"), ("Caster tank", "hit points x2, armor class x2, attack x0.5, haste x0.5"))
    resists = next(row for row in rows if row.id == "resists")
    assert ("Shield caster", "resists x2") in resists.builds and ("Tank", "resists x4") in resists.builds


def test_the_labels_of_the_builds_are_the_pages():
    from trioforge.site import view

    assert presets.BUILD_LABELS == view.ROLE_LABELS


# ---- what each preset sets, pinned ----------------------------------------------------------------------------------------------

#: every preset of the committed file, with the builds it is offered for and, for each, the multipliers it sets (stat or group -> multiplier): the file read as written, before the builds' templates are looked at
PINNED = {
    "balanced": {build: ({}, {}) for build in ("tank", "shield", "melee", "ranged", "castertank", "caster")},
    "survive": {build: ({"hp": 2, "ac": 2, "atk": 0.5, "haste": 0.5}, {}) for build in ("tank", "shield", "castertank")},
    "resists": {"tank": ({"resists": 4}, {}), "shield": ({"resists": 2}, {}), "castertank": ({"resists": 4}, {}), "caster": ({"resists": 4}, {})},
    "harder": {build: ({"atk": 4, "haste": 2, "ac": 0.5}, {}) for build in ("tank", "melee", "ranged")},
    "mana": {"tank": ({"mana": 2}, {}), "shield": ({"mana": 4}, {}), "melee": ({"mana": 2}, {}), "ranged": ({"mana": 2}, {})},
}
LABELS = {"balanced": "Balanced", "survive": "Survive hard hits", "resists": "Hard-instance resists", "harder": "Hit harder", "mana": "More mana"}


def table(book) -> dict:
    return {preset.id: {build: (dict(sets.priorities), dict(sets.groups)) for build, sets in preset.sets.items()} for preset in book.presets}


def test_every_committed_preset_sets_the_multipliers_it_is_specified_with_for_the_builds_it_is_offered_for(book):
    assert table(book) == PINNED
    assert {preset.id: preset.label for preset in book.presets} == LABELS
    assert [preset.id for preset in book.presets] == list(PINNED)  # (and in this order: the order of the row)
    for preset in book.presets:
        assert preset.builds == tuple(build for build in roles.ROLES if build in PINNED[preset.id])


# ---- what the page really sets for a build -------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def unweighed():
    return presets.unweighed_stats(rules_module.load())


def test_the_stats_that_a_build_does_not_weigh_are_those_of_its_template(unweighed):
    """Haste has a weight of 0 in the templates of the shield caster, the caster tank and the caster, and nothing else of any template does (the rules say so, so the page keeps haste Normal for them)."""
    assert unweighed == {
        "tank": frozenset(),
        "shield": frozenset({"haste"}),
        "melee": frozenset(),
        "ranged": frozenset(),
        "castertank": frozenset({"haste"}),
        "caster": frozenset({"haste"}),
    }


def test_a_preset_lists_only_the_multipliers_the_page_sets_for_the_build(unweighed):
    book = presets.load(unweighed=unweighed)
    survive = next(preset for preset in book.presets if preset.id == "survive")
    assert dict(survive.sets["tank"].priorities) == {"hp": 2, "ac": 2, "atk": 0.5, "haste": 0.5}
    for build in ("shield", "castertank"):
        assert dict(survive.sets[build].priorities) == {"hp": 2, "ac": 2, "atk": 0.5}, build  # (no haste: the page keeps it Normal there)
        assert presets.words(survive.sets[build]) == "hit points x2, armor class x2, attack x0.5"
        assert presets.address_values(survive.sets[build]) == ("11111", "hhnlnnnn")  # (what the page writes in the address: the haste character is Normal)
    assert presets.address_values(survive.sets["tank"]) == ("11111", "hhnlnlnn")
    rows = {row.id: row for row in presets.rows(book)}
    assert ("Shield caster", "hit points x2, armor class x2, attack x0.5") in rows["survive"].builds
    assert ("Tank", "hit points x2, armor class x2, attack x0.5, haste x0.5") in rows["survive"].builds
    for preset in book.presets:
        for build, sets in preset.sets.items():
            assert not {stat for stat, _ in sets.priorities} & unweighed[build], (preset.id, build)


def test_a_preset_that_would_move_only_what_a_build_does_not_weigh_is_not_offered_for_it_and_is_not_an_error(tmp_path, unweighed):
    doc = document()
    doc["presets"].append({"id": "quick", "label": "Quick", "says": "Counts haste far more.", "builds": ["tank", "shield", "caster"], "priorities": {"haste": 2}})
    path = tmp_path / "presets.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    quick = next(preset for preset in presets.load(path, unweighed=unweighed).presets if preset.id == "quick")
    assert quick.builds == ("tank",) and list(quick.sets) == ["tank"]
    raw = next(preset for preset in presets.load(path).presets if preset.id == "quick")
    assert raw.builds == ("tank", "shield", "caster")  # (read as written, a build that does not weigh the stat is not dropped: only the page's own view of the builds does that)


def test_balanced_stays_for_every_build_whatever_a_build_weighs(unweighed):
    book = presets.load(unweighed=unweighed)
    assert book.presets[0].builds == roles.ROLES


def test_the_notes_say_where_each_control_is_and_how_resists_first_differs(book):
    text = " ".join(book.notes)
    assert "Adjust the weights yourself" in text and "Assumptions, Weights" in text  # (the priorities are under the expander, the sliders under Assumptions)
    assert "Resists first" in text and "Hard-instance resists" in text  # (the button of the expander is another choice, and the notes say how it differs)
    assert "window" not in " ".join([text, *(left.why for left in book.left_out)])
