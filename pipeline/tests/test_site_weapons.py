"""The weapons verdict at the top of the kit of a trio page, and the caps strip beside it.

The words of the verdict are said by two programs, the generator (``view.weapons_verdict``, which writes the page that is baked) and the page code (``static/weapons.js``, which says it again for every view that is
drawn). ``tests-js/weapons-cases.json`` holds the cases both are held to (ties, a build with one setup, the Archer, missing setups, rounding, a table that stands in), derived by hand and not read back from
either program; this file runs the generator over them, runs Node over them, and runs both over every view of the fixture's shards.
"""

from __future__ import annotations

import dataclasses
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import frozen
import pytest
from site_helpers import parse
from test_site_content import render_trio

from trioforge.site import data, view

REPO = Path(__file__).resolve().parents[2]
STATIC = REPO / "pipeline" / "trioforge" / "site" / "static"
CASES = json.loads((REPO / "tests-js" / "weapons-cases.json").read_text(encoding="utf-8"))["cases"]
FIXTURE = REPO / "fixtures" / "site" / "results" / "pal-mnk-ber"
#: what the build writes of the fixture's shards in the browser's format (the contract with the browser tests): what the page code reads
CONTRACT_DATA = REPO / "fixtures" / "site" / "contract" / "data"


def need_node() -> None:
    if shutil.which("node") is None:
        if os.environ.get("TRIOFORGE_REQUIRE_NODE") == "1":
            pytest.fail("Node is needed (TRIOFORGE_REQUIRE_NODE is set)")
        pytest.skip("Node is needed")


def item(entry):
    return None if entry is None else data.Item(key=entry["key"], name=entry["name"], slots=(), tier_rule="", arrival=None, source="", evidence="wiki", deity=None)


def options_of(case):
    return [view.WeaponOption(o["setup"], o["value"], item(o["main"]), item(o["off"]), item(o["range"])) for o in case["options"]]


def generated(case) -> view.Verdict:
    return view.weapons_verdict(options_of(case), case["shown"], case["default"], no_melee=case["noMelee"], exact=case["exact"], not_played=case.get("notPlayed", ()))


def said(verdict: view.Verdict) -> dict:
    return {"text": verdict.text, "names": verdict.names, "keys": list(verdict.keys), "best": verdict.best, "tied": list(verdict.tied), "shown": verdict.shown}


# ---- the sentence ---------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_the_generator_says_what_the_cases_say(case):
    assert said(generated(case)) == case["expect"]


def test_the_cases_cover_what_the_verdict_has_to_get_right():
    """Ties, a gap that shows as half a percent and one that shows as less, rounding both ways, a build with one setup, the Archer, a missing setup, a value that is not above zero, nothing at all, a table that stands in, and the builds that score no weapon."""
    ids = " ".join(case["id"] for case in CASES)
    for word in ("as good as each other", "0.5%", "0.4%", "3.14%", "3.16%", "one setup", "Archer", "no row", "above zero", "nothing is said", "precomputed", "scores no weapon"):
        assert word in ids, word
    assert {case["role"] for case in CASES} >= {"tank", "melee", "ranged", "shield", "caster"}


def test_node_says_what_the_cases_say_and_what_the_generator_says():
    """``weaponsVerdict`` of the page code, run by Node over every case, gives the words of the cases and of ``view.weapons_verdict``."""
    need_node()
    script = (
        f"import {{ weaponsVerdict }} from {json.dumps((STATIC / 'weapons.js').as_uri())};"
        "let text = '';"
        "process.stdin.on('data', (chunk) => (text += chunk)).on('end', () => {"
        "  const { cases } = JSON.parse(text);"
        "  console.log(JSON.stringify(cases.map((c) => weaponsVerdict({ options: c.options, shown: c.shown, defaultSetup: c.default, noMelee: c.noMelee, exact: c.exact, notPlayed: c.notPlayed ?? [] }))));"
        "});"
    )
    done = subprocess.run(["node", "--input-type=module", "-e", script], input=json.dumps({"cases": CASES}), capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    out = json.loads(done.stdout)
    assert len(out) == len(CASES)
    for case, got in zip(CASES, out, strict=True):
        assert got == case["expect"], case["id"]
        assert got == said(generated(case)), case["id"]


def test_the_words_the_two_programs_share_are_the_same_words():
    """The words of a setup in a sentence, the tie and the two notes are repeated in ``weapons.js``: held equal."""
    need_node()
    script = (
        f"import * as w from {json.dumps((STATIC / 'weapons.js').as_uri())};"
        "console.log(JSON.stringify({ lead: w.SETUP_LEAD, ahead: w.SETUP_AHEAD, tie: w.TIE_TENTHS, none: w.NO_WEAPON_SCORE, only: w.PRECOMPUTED_ONLY }));"
    )
    done = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == {
        "lead": view.VERDICT_LEAD,
        "ahead": view.VERDICT_AHEAD,
        "tie": view.VERDICT_TIE_TENTHS,
        "none": view.NO_WEAPON_SCORE,
        "only": view.PRECOMPUTED_ONLY,
    }
    assert set(view.VERDICT_LEAD) == set(view.VERDICT_AHEAD) == set(data.SETUPS)


def test_every_setup_the_data_can_have_is_worded_and_a_setup_is_worded_in_the_labels_of_the_controls():
    assert set(view.SETUP_LABELS) == set(data.SETUPS) == set(view.VERDICT_LEAD)
    for setup, lead in view.VERDICT_LEAD.items():
        assert lead[0].isupper() and view.VERDICT_AHEAD[setup] == lead[0].lower() + lead[1:], setup


# ---- every view of the fixture ----------------------------------------------------------------------------------------------------------------


def fixture_views():
    """Every (race, role, tier, shown setup) of the fixture's shards that has a scenario, and what the generator says of it."""
    results = frozen.load_trio(FIXTURE)
    found = []
    for (evidence, buffs), shard in sorted(results.shards.items()):
        for race in shard.races:
            for role in shard.roles:
                for tier in shard.tiers:
                    options = view.weapon_options(shard, race, role, tier)
                    if not options:
                        continue
                    for shown in (option.setup for option in options):
                        found.append((evidence, buffs, race, role, tier, shown, view.weapons_verdict(options, shown, shard.best_setup(race, role, tier), no_melee=role in ("shield", "castertank", "caster"))))
    return results, found


def test_the_fixture_has_views_of_every_kind_the_verdict_tells_apart():
    _, found = fixture_views()
    assert len(found) >= 20
    texts = [verdict.text for *_, verdict in found]
    assert any(" is best here: " in text for text in texts)
    assert all(text for text in texts)  # (every view of the fixture has a setup with a value)


def test_node_says_what_the_generator_says_for_every_view_of_the_shards_of_the_fixture():
    """The page code reads the shard the way the page does (``shard.js``) and the generator reads the results: for every race, role, tier and setup shown, the sentence, the line and the keys are the same."""
    need_node()
    results, found = fixture_views()
    asked = []
    for evidence, buffs, race, role, tier, shown, _ in found:
        asked.append([evidence, buffs, race, role, tier, shown])
    names = {(evidence, buffs): f"{evidence}-{buffs}.json" for evidence, buffs in results.shards}
    script = (
        f"import {{ readFileSync }} from 'node:fs'; import {{ Shard }} from {json.dumps((STATIC / 'shard.js').as_uri())};"
        f"import {{ weaponOptions, weaponsVerdict }} from {json.dumps((STATIC / 'weapons.js').as_uri())};"
        f"const folder = {json.dumps(str(CONTRACT_DATA))}; const names = {json.dumps({f'{a}|{b}': n for (a, b), n in names.items()})};"
        "const shards = new Map(); let text = '';"
        "process.stdin.on('data', (chunk) => (text += chunk)).on('end', () => {"
        "  const out = JSON.parse(text).map(([evidence, buffs, race, role, tier, shown]) => {"
        "    const key = evidence + '|' + buffs;"
        "    if (!shards.has(key)) shards.set(key, new Shard(JSON.parse(readFileSync(folder + '/' + names[key], 'utf8'))));"
        "    const shard = shards.get(key);"
        "    const options = weaponOptions(shard.setupsFor(role), (setup) => shard.scenario(race, role, tier, setup));"
        "    const v = weaponsVerdict({ options, shown, defaultSetup: shard.bestSetup(race, role, tier), noMelee: ['shield', 'castertank', 'caster'].includes(role) });"
        "    return { text: v.text, names: v.names, keys: v.keys, best: v.best, tied: v.tied, shown: v.shown };"
        "  });"
        "  console.log(JSON.stringify(out));"
        "});"
    )
    done = subprocess.run(["node", "--input-type=module", "-e", script], input=json.dumps(asked), capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    out = json.loads(done.stdout)
    assert len(out) == len(found)
    for got, (evidence, buffs, race, role, tier, shown, verdict) in zip(out, found, strict=True):
        assert got == said(verdict), (evidence, buffs, race, role, tier, shown)


# ---- the page that is baked --------------------------------------------------------------------------------------------------------------


def baked(results=None, **more):
    """The trio page of the fixture, as data and as HTML: the generator's own, with the frozen rules."""
    results = results or frozen.load_trio(FIXTURE)
    book = frozen.rulebook()
    page = frozen.trio_page(results, book, view.trio_caps(results.meta.trio, results.meta.level, frozen.rules(), frozen.ROOT), **more)
    return results, page, render_trio(page, book)


def test_the_page_opens_with_the_block_of_its_default_view_in_the_answer_and_above_the_kit_table():
    results, page, html = baked()
    shard = results.shards[(results.defaults.evidence, results.defaults.buffs)]
    d = results.defaults
    options = view.weapon_options(shard, d.race, d.role, d.tier)
    said = view.weapons_verdict(options, d.setup, d.setup)
    assert page.verdict == said.text and page.verdict_names == said.names and said.best == d.setup  # (the page opens on the setup the defaults file names, and the verdict calls it best)
    assert [code for code, _ in page.verdict_switch] == [code for code in shard.setups_for(d.role) if code != d.setup] and len(page.verdict_switch) == len(options) - 1 == 2
    doc = parse(html)
    glance = doc.by_id("glance")
    assert glance.tag == "div" and glance.get("role") == "region" and glance.get("aria-label") == "Weapons and caps at a glance"
    assert "answer" in glance.parent.classes  # (in the answer, so that a phone can have it under the table)
    assert glance.by_id("verdict").find(data_f="verdict").text() == said.text
    assert glance.by_id("verdict").find(data_f="verdict-weapons").text() == said.names
    assert html.index('id="wear-h"') < html.index('id="glance"') < html.index('id="seal-key"') < html.index('id="kit"')
    # every word of it is in the markup, for a reader with no script: the buttons for the other setups, the comparison's, and the strip with its key
    actions = glance.by_id("glance-actions")
    assert actions.get("role") == "group" and actions.get("aria-label") == "Weapon setups" and not actions.has("hidden")
    buttons = [button for button in actions.find_all("button") if "setup-switch" in button.classes]
    assert [(button.get("data-setup"), button.text()) for button in buttons] == [(code, f"Show {phrase}") for code, phrase in page.verdict_switch]
    assert actions.by_id("compare-toggle").get("aria-label") == "Compare the setups" and glance.by_id("compare").has("hidden")
    chips = glance.by_id("caps").find_all("li")
    assert [chip.find_all("strong")[0].text() for chip in chips] == ["Haste", "Armour class", "Resists", "HP regen", "Mana regen", "Endurance regen"]
    assert glance.by_id("caps-toggle").text() == page.caps.line and glance.by_id("caps").find(cls="caps-key").text() == page.caps.key


def test_the_block_is_made_of_the_words_the_page_says_and_not_much_more_than_that():
    _, _, html = baked()
    start = html.index('<div class="glance"')
    block = html[start : html.index("<p", html.index('id="seal-key"', start) - 40)]
    assert len(block.encode("utf-8")) < 3500, len(block)  # (a trio page is held to its limit, and the block is baked into every one)


def test_a_build_with_one_setup_has_no_buttons_and_says_so():
    results = frozen.load_trio(FIXTURE)
    shard = results.shards[(results.defaults.evidence, results.defaults.buffs)]
    one = dataclasses_replace_scenarios(shard, lambda s: s.role == "melee" and s.setup == "2h")
    changed = {**results.shards, (results.defaults.evidence, results.defaults.buffs): one}
    only = dataclasses.replace(results, shards=changed, defaults=dataclasses.replace(results.defaults, role="melee", setup="2h"))
    _, page, html = baked(only)
    assert page.verdict == "This build has one weapon setup: a two-hander." and page.verdict_switch == ()
    actions = parse(html).by_id("glance-actions")
    assert actions.has("hidden") and not actions.children and 'id="compare-toggle"' not in html


def dataclasses_replace_scenarios(shard, keep):
    """The shard with only the scenarios `keep` says yes to (and, so that the page still has its other builds' rows, those of the roles that it does not name)."""
    roles = {s.role for s in shard.scenarios if keep(s)}
    return dataclasses.replace(shard, scenarios=tuple(s for s in shard.scenarios if keep(s) or s.role not in roles))


def test_a_new_item_in_the_hands_is_named_by_its_key_on_the_line_that_names_it_and_not_on_the_sentence():
    results, page, html = baked()
    d = results.defaults
    shard = results.shards[(d.evidence, d.buffs)]
    main = shard.scenario(d.race, d.role, d.tier, d.setup).kit[20]
    _, page, html = baked(new={main.key})
    line = parse(html).by_id("verdict").find(data_f="verdict-weapons")
    assert line.get("data-new") == main.key and line.get("data-where") == "Weapons verdict"  # (the button that shows it says where it is: the filter has no heading to read it from)
    assert line.parent.has("class") and "verdict-weapons" in line.parent.classes  # (the line stands in a block of its own, which keeps the room of the placeholder while the filter is on)
    assert not parse(html).by_id("verdict").find(data_f="verdict").has("data-new")
    _, page, html = baked(new=set())
    assert not parse(html).by_id("verdict").find(data_f="verdict-weapons").has("data-new")


def test_the_build_that_scores_no_weapon_says_so_in_the_verdict_it_opens_on():
    """A page that opens on one of the builds that score no weapon damage or haste (the page's own list: ``no_melee``) says why its setups tie."""
    results = frozen.load_trio(FIXTURE)
    _, page, _ = baked(results, no_melee={results.defaults.role})
    assert page.verdict.endswith(view.NO_WEAPON_SCORE)
    _, plain, _ = baked(results)
    assert view.NO_WEAPON_SCORE not in plain.verdict


# ---- the strip of the caps ---------------------------------------------------------------------------------------------------------------


def cap_row(value, cap, *, label="Row", open=None, worn=0, worn_keys=(), shown=None, cap_shown=None):
    return view.CapRow(value, cap, shown or f"{value:,}", cap_shown or ("" if cap is None else f"{cap:,}"), label, "/rules/#some.rule", "Some rule", open, worn, tuple(worn_keys))


def strip_table(**over):
    rows = {
        "haste": cap_row(57, 85, label="Haste", shown="57%", cap_shown="85%"),
        "ac": cap_row(1830, 1780, label="Sheet AC"),
        "mr": cap_row(200, 1000), "fr": cap_row(150, 1000), "cr": cap_row(1000, 1000), "dr": cap_row(90, 1000), "pr": cap_row(120, 1000),
        "hpreg": cap_row(34, 30, label="HP regen", open="open test B7"),
        "manareg": cap_row(15, 15, label="Mana regen", open="open test B7"),
        "endreg": cap_row(8, 15, label="Endurance regen", open="open test B7"),
    }  # fmt: skip
    rows.update(over)
    return rows


GEAR = {"hpreg": 12, "manareg": 15, "endreg": 8}
#: the strips both programs make from the same table and kit: the regenerations from the gear, with a buff on top of it that the total has and the gear has not; the armour class against the softcap and a shield's; no state where
#: the rows do not say; the haste that is not scored, and the best worn item; the rows that are missing
STRIP_CASES = {
    "the gear under, at and over its caps": dict(table=strip_table(), gear=GEAR, off=0, setup="dw"),
    "a gear that is over its cap": dict(table=strip_table(), gear={"hpreg": 41, "manareg": 15, "endreg": 8}, off=0, setup="dw"),
    "no gear figures": dict(table=strip_table(), gear=None, off=None, setup="dw"),
    "a shield kit under the softcap and the shield": dict(table=strip_table(ac=cap_row(464, 439, label="Sheet AC")), gear=GEAR, off=35, setup="1h-shield"),
    "a shield kit with the other armour class of the issue": dict(table=strip_table(ac=cap_row(448, 439, label="Sheet AC")), gear=GEAR, off=25, setup="1h-shield"),
    "a shield kit at the cap": dict(table=strip_table(ac=cap_row(474, 439, label="Sheet AC")), gear=GEAR, off=35, setup="1h-shield"),
    "a shield kit over the cap": dict(table=strip_table(ac=cap_row(475, 439, label="Sheet AC")), gear=GEAR, off=35, setup="1h-shield"),
    "a shield kit whose off hand is not known": dict(table=strip_table(ac=cap_row(464, 439, label="Sheet AC")), gear=None, off=None, setup="1h-shield"),
    "a kit with no shield": dict(table=strip_table(ac=cap_row(464, 439, label="Sheet AC")), gear=GEAR, off=0, setup="2h"),
    "a stat stick between the softcap and a shield's": dict(table=strip_table(ac=cap_row(464, 439, label="Sheet AC")), gear=GEAR, off=35, setup="stick"),
    "a stat stick under the softcap": dict(table=strip_table(ac=cap_row(430, 439, label="Sheet AC")), gear=GEAR, off=35, setup="stick"),
    "a bow over the softcap and the most a shield adds": dict(table=strip_table(ac=cap_row(480, 439, label="Sheet AC")), gear=GEAR, off=35, setup="ranged"),
    "a bow with an off hand that is not known": dict(table=strip_table(ac=cap_row(480, 439, label="Sheet AC")), gear=None, off=None, setup="ranged"),
    "no haste scored": dict(table=strip_table(), gear=GEAR, off=0, setup="dw", scores_haste=False),
    "a worn haste that is not the counted one": dict(table=strip_table(haste=cap_row(62, 95, label="Haste", shown="62%", cap_shown="95%", worn=52, worn_keys=("w7", "w9"))), gear=GEAR, off=0, setup="dw"),
    "rows the page lacks and a cap that is none": dict(table=strip_table(haste=None, ac=cap_row(1830, None), hpreg=None), gear=GEAR, off=0, setup="dw"),
}


def strip_said(strip: view.CapsStrip) -> dict:
    return {
        "chips": [[c.id, c.kind, c.label, c.figure, c.state, c.words, c.href, c.rule, c.open, c.worn, c.worn_keys, c.note] for c in strip.chips],
        "line": strip.line,
        "key": strip.key,
    }


def strip_made(case) -> view.CapsStrip:
    return view.caps_strip(case["table"], scores_haste=case.get("scores_haste", True), gear=case["gear"], off=case["off"], setup=case["setup"])


def chip_of(strip, ident):
    return next(chip for chip in strip.chips if chip.id == ident)


def test_a_regeneration_is_told_from_the_gear_alone_and_has_no_state_where_the_rows_do_not_give_it():
    strip = strip_made(STRIP_CASES["the gear under, at and over its caps"])
    assert [(c.state, c.figure) for c in (chip_of(strip, "hpreg"), chip_of(strip, "manareg"), chip_of(strip, "endreg"))] == [("under", "gear 12 of 30"), ("at", "gear 15 of 15"), ("under", "gear 8 of 15")]
    assert chip_of(strip_made(STRIP_CASES["a gear that is over its cap"]), "hpreg").state == "over"
    plain = strip_made(STRIP_CASES["no gear figures"])
    assert [(c.state, c.words, c.figure) for c in (chip_of(plain, "hpreg"), chip_of(plain, "manareg"))] == [("plain", "Gear cap 30", "34"), ("plain", "Gear cap 15", "15")]
    assert "regen" not in plain.line


def test_the_armour_class_is_held_to_the_softcap_and_the_armour_class_of_the_shield_of_the_kit():
    states = {name: chip_of(strip_made(case), "ac") for name, case in STRIP_CASES.items() if "softcap" in name or "shield" in name or "stat stick" in name or "bow" in name}
    # a human tank with the Shield of the Stalwart Seas (armour class 35) at 464 against the softcap 439, and with the Bladestopper (25) at 448: the model counts them at the full rate
    assert (states["a shield kit under the softcap and the shield"].state, states["a shield kit under the softcap and the shield"].figure) == ("under", "464 of 474")
    assert states["a shield kit under the softcap and the shield"].note == "softcap 439 and the shield's 35"
    assert (states["a shield kit with the other armour class of the issue"].state, states["a shield kit with the other armour class of the issue"].figure) == ("under", "448 of 464")
    assert states["a shield kit at the cap"].state == "at" and states["a shield kit over the cap"].state == "over"
    assert states["a kit with no shield"].state == "over" and states["a kit with no shield"].figure == "464 of 439"
    assert states["a stat stick between the softcap and a shield's"].state == "plain" and states["a stat stick under the softcap"].state == "under"
    assert states["a bow over the softcap and the most a shield adds"].state == "over" and states["a bow with an off hand that is not known"].state == "plain"
    assert states["a shield kit whose off hand is not known"].state == "plain"


def test_a_note_about_the_best_worn_item_carries_the_keys_of_the_items_for_the_spoiler_filter():
    strip = strip_made(STRIP_CASES["a worn haste that is not the counted one"])
    chip = chip_of(strip, "haste")
    assert (chip.worn, chip.worn_keys) == (52, "w7 w9")
    _, page, _ = baked()
    html = render_trio(dataclasses.replace(page, caps=strip), frozen.rulebook())
    note = parse(html).find(cls="cap-worn")
    assert note.text() == "best worn item 52%" and note.get("data-new-also") == "w7 w9"
    # none for a worn haste that has no new item
    quiet = strip_made({**STRIP_CASES["a worn haste that is not the counted one"], "table": strip_table(haste=cap_row(62, 95, label="Haste", shown="62%", cap_shown="95%", worn=52))})
    assert not parse(render_trio(dataclasses.replace(page, caps=quiet), frozen.rulebook())).find(cls="cap-worn").has("data-new-also")


def test_the_totals_table_and_the_kit_are_read_as_the_page_code_reads_them():
    assert view.parse_stats("STA +18, HP regen +2, Mana regen +1, End regen \u22121, AC +25, Haste +10%, Weight 3.5") == {"ac": 25, "hpreg": 2, "manareg": 1, "endreg": -1}
    assert view.parse_stats("Heroic AC +4, Damage 12/30") == {"ac": 0, "hpreg": 0, "manareg": 0, "endreg": 0}
    assert view.parse_stats("No stats") == {"ac": 0, "hpreg": 0, "manareg": 0, "endreg": 0}
    assert view.parse_stats("") is None and view.parse_stats("Its stats are not on this page.") is None
    assert (view.parse_figure("1,830"), view.parse_figure("62%"), view.parse_figure("\u22124"), view.parse_figure("no cap")) == (1830, 62, -4, None)
    assert (view.parse_cap("1,780 softcap, reduced rate past it"), view.parse_cap("85%"), view.parse_cap("no cap")) == (1780, 85, None)
    results, page, _ = baked()
    gear, off = view.kit_facts(page.rows)
    assert gear is None and off is None  # (a page made with no figures for its items has no stats in its rows: no regeneration of its gear is known, and its chips say the table's and no state)
    assert {chip.id: chip.state for chip in page.caps.chips if chip.kind == "regen"} == {"hpreg": "plain", "manareg": "plain", "endreg": "plain"}
    assert view.kit_facts(()) == (None, None)
    assert view.kit_facts([dataclasses.replace(row, stats="") for row in page.rows if not row.empty][:1]) == (None, None)


def test_node_says_what_the_generator_says_of_every_strip():
    """``capsStrip`` of the page code, run by Node over every case of the table above, gives the chips, the folded line and the key of ``view.caps_strip``."""
    need_node()
    asked = [
        {
            "name": name,
            "table": {field: None if row is None else {"value": row.value, "cap": row.cap, "shown": row.shown, "capShown": row.cap_shown, "label": row.label, "href": row.href, "rule": row.rule, "open": row.open, "worn": row.worn, "wornKeys": list(row.worn_keys)} for field, row in case["table"].items()},
            "kit": {"gear": case["gear"], "off": case["off"]},
            "setup": case["setup"],
            "scoresHaste": case.get("scores_haste", True),
        }
        for name, case in STRIP_CASES.items()
    ]
    script = (
        f"import {{ capsStrip, groupsLine }} from {json.dumps((STATIC / 'weapons.js').as_uri())};"
        "let text = '';"
        "process.stdin.on('data', (chunk) => (text += chunk)).on('end', () => {"
        "  const out = JSON.parse(text).map((c) => {"
        "    const strip = capsStrip(c.table, { scoresHaste: c.scoresHaste, kit: c.kit, setup: c.setup });"
        "    return { chips: strip.chips.map((x) => [x.id, x.kind, x.label, x.figure, x.state, x.words, x.href, x.rule, x.open, x.worn, x.wornKeys.join(' '), x.note]), line: groupsLine(strip.groups), key: strip.key };"
        "  });"
        "  console.log(JSON.stringify(out));"
        "});"
    )
    done = subprocess.run(["node", "--input-type=module", "-e", script], input=json.dumps(asked), capture_output=True, text=True, encoding="utf-8", check=False)
    assert done.returncode == 0, done.stderr
    for got, (name, case) in zip(json.loads(done.stdout), STRIP_CASES.items(), strict=True):
        assert got == strip_said(strip_made(case)), name


def test_the_words_of_the_strip_are_the_same_words_in_both_programs():
    need_node()
    script = (
        f"import * as w from {json.dumps((STATIC / 'weapons.js').as_uri())};"
        "console.log(JSON.stringify({ at: w.KEY_AT, ac: w.KEY_AC, regen: w.KEY_REGEN, open: w.KEY_OPEN, unscored: w.UNSCORED_WORDS, off: w.OFF_HAND, stats: w.REGEN_STATS }));"
    )
    done = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == {
        "at": view.CAPS_KEY_AT, "ac": view.CAPS_KEY_AC, "regen": view.CAPS_KEY_REGEN, "open": view.CAPS_KEY_OPEN, "unscored": view.CAPS_UNSCORED, "off": view.CAPS_OFF_HAND, "stats": view.CAPS_REGEN_STATS,
    }  # fmt: skip


# ---- the code is a chunk of its own -------------------------------------------------------------------------------------------------------------


def test_the_build_refuses_a_page_script_that_holds_the_code_of_the_block_and_a_build_without_it():
    from trioforge.site import build

    def meta(page, chunks):
        outputs = {"assets/app-X.js": {"entryPoint": "app.js", "inputs": {f"static/{name}": {} for name in page}, "imports": []}}
        for at, names in enumerate(chunks):
            outputs[f"assets/c{at}-X.js"] = {"inputs": {f"static/{name}": {} for name in names}, "imports": []}
        return {"outputs": outputs}

    ok = [["weapons.js", "ui/glance.js"], ["ui/compare.js"]]
    build.check_glance_chunk(meta(["trio.js"], ok))
    with pytest.raises(build.BuildError, match="holds weapons.js"):
        build.check_glance_chunk(meta(["trio.js", "weapons.js"], ok))
    with pytest.raises(build.BuildError, match="holds ui/glance.js"):
        build.check_glance_chunk(meta(["trio.js", "ui/glance.js"], ok))
    with pytest.raises(build.BuildError, match="holds ui/compare.js"):
        build.check_glance_chunk(meta(["trio.js", "ui/compare.js"], ok))
    with pytest.raises(build.BuildError, match="no output but the page script holds ui/compare.js"):
        build.check_glance_chunk(meta(["trio.js"], [["weapons.js", "ui/glance.js"]]))
    with pytest.raises(build.BuildError, match="no output but the page script holds weapons.js"):
        build.check_glance_chunk(meta(["trio.js"], [["ui/glance.js"], ["ui/compare.js"]]))
    with pytest.raises(build.BuildError, match="the comparison is a chunk of its own"):
        build.check_glance_chunk(meta(["trio.js"], [["weapons.js", "ui/glance.js", "ui/compare.js"]]))
    with pytest.raises(build.BuildError, match="no page script"):
        build.check_glance_chunk({"outputs": {"assets/glance-X.js": {"inputs": {"static/weapons.js": {}}}}})


from test_site_build import gz, site  # noqa: E402,F401  (the module's build of the fixture site: the fixture is the one of test_site_build)


def test_the_built_page_has_the_block_and_the_chunks_are_not_in_its_first_load(site):
    out, _ = site
    html = (out / "trio" / "pal-mnk-ber" / "index.html").read_text(encoding="utf-8")
    assert 'id="glance"' in html
    page = parse(html)
    loaded = [s.get("src") for s in page.find_all("script")]
    assert len(loaded) == 2  # (the boot script and the page script: nothing else is in the first load)
    app = next((out / "assets").glob("app-*.js")).read_text(encoding="utf-8")
    glance = sorted((out / "assets").glob("glance-*.js"))
    compare = sorted((out / "assets").glob("compare-*.js"))
    assert len(glance) == 1 and len(compare) == 1
    assert f'import("./{glance[0].name}")' in app and f'import("./{compare[0].name}")' in app
    assert glance[0].name not in html and compare[0].name not in html
    # none of the words of the block, nor the code of its pure functions, is in the page script
    for word in ("are as good as each other", "Compare the setups", "At the cap, more haste", "precomputed answer, not for your settings", "readTotals", "weaponsVerdict"):
        assert word not in app, word
    chunk = glance[0].read_text(encoding="utf-8")
    assert "initGlance" in chunk and "are as good as each other" in chunk and "Places that differ from the best kit" not in chunk
    assert "initCompare" in compare[0].read_text(encoding="utf-8") and "Places that differ from the best kit" in compare[0].read_text(encoding="utf-8")


def test_the_chunks_are_small_and_what_the_page_script_holds_of_the_block_is_a_few_lines_of_glue(site):
    out, summary = site
    glance = next((out / "assets").glob("glance-*.js"))
    compare = next((out / "assets").glob("compare-*.js"))
    assert glance.stat().st_size <= 16 * 1024 and gz(glance.read_bytes()) <= 6 * 1024, (glance.stat().st_size, gz(glance.read_bytes()))
    assert compare.stat().st_size <= 8 * 1024 and gz(compare.read_bytes()) <= 3 * 1024, (compare.stat().st_size, gz(compare.read_bytes()))
    # what the page script holds of the block is its glue (the buttons, the line of the strip and the loader of the chunk): the first load, the page script and the boot script gzipped, is the sum of every feature's glue, and
    # was 31,700 bytes with the block and the features merged with it, the festive look among them (the words and the code of the block are in the chunks), and is 32,416 with Release C's (the items that cannot be upgraded,
    # the second reincarnation count) and 32,685 with the line under the kit for the negatives that grow, and 32,855 with the words of the arrow at the bow's tier; the build holds it to its limit, 34 KB
    assert summary.sizes["first_load_js_gzip"] <= 32_855 + 100, summary.sizes["first_load_js_gzip"]
