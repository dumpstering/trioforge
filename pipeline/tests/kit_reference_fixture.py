"""The reference answers of the kit math: what the browser's own code answers for a list of kits, and the cases they are asked for.

``fixtures/site/kit-reference.json`` holds, for each case, what is asked (a kit of 22 places, the view it is valued under, and which of the four answers: the ``value`` of the kit with the best buffs it can have, its
``best_buffs``, the exchange ``rates`` and the order of ``motes``) and the answer that the browser's functions give (``tests-js/kit-reference.mjs``: ``valueOfKit``, ``bestBuffsOfKit``, ``ratesOfKit``, ``moteWalkOf`` of
``static/engine/kitvalue.js``, called directly). Python's ``trioforge.model.kitvalue`` and the kit service are held to every number of it (``test_kit_reference.py``).

The cases are over seven trios of an invented catalog (the catalog of the site fixture with the Lore weapons of its family and three items more: an orb for the hands, a thrown weapon and a knife),
drawn from fixed seeds (``trioforge-kit-reference:<what>``, as the weights of the other fixtures are), so that the same bytes come out each time. Two worlds are asked: ``plain``, the bundles of the seven trios with no
table of procs, and ``procs``, the bundle of PAL/MNK/BER with the table of invented procs of the family (:func:`engine_fixture.proc_table`). Every name and number is invented.

Make the fixture again (it needs Node; the engine is imported by the script, with no package)::

    PYTHONPATH=pipeline python pipeline/tests/kit_reference_fixture.py

``test_kit_reference.py`` makes it again and fails when the committed file differs.
"""

from __future__ import annotations

import json
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
FIXTURE = REPO / "fixtures" / "site" / "kit-reference.json"
SCRIPT = REPO / "tests-js" / "kit-reference.mjs"
LEVEL = 50
TRIOS = ("pal-mnk-ber", "clr-shd-shm", "war-mnk-rog", "pal-rng-mnk", "brd-nec-ber", "wiz-mag-enc", "war-rng-bst")
BUFF_KEYS = ("own", "group", "group+enchanter", "raid", "own+haste", "group+haste", "group+enchanter+haste", "raid+haste")
TIERS = (0, 4, 4, 10)

#: the places of a kit by name, in kit order (the evaluator's SLOT_INSTANCES)
PLACES = (
    "HEAD", "FACE", "EAR", "EAR", "NECK", "SHOULDERS", "ARMS", "BACK", "WRIST", "WRIST", "HANDS", "FINGER", "FINGER", "CHEST", "LEGS", "FEET", "WAIST", "RANGE", "ANY", "ANY", "PRIMARY", "SECONDARY",
)  # fmt: skip

#: a kit that wears something in most places (no weapon): the idents, by place
WORN = (
    ("HEAD", "w90001@4"), ("FACE", "w90006@4"), ("EAR", "w90007@4"), ("EAR", "w90008@0"), ("NECK", "w90011@4"), ("SHOULDERS", "w90013@4"), ("ARMS", "w90014@4"), ("BACK", "w80236@4"),
    ("WRIST", "w90020@4"), ("WRIST", "w90021@4"), ("HANDS", "w90023@4"), ("FINGER", "w80631@4"), ("FINGER", "w90026@4"), ("CHEST", "w90029@4"), ("LEGS", "w90030@4"), ("FEET", "w90032@4"),
    ("WAIST", "w80158@4"),
)  # fmt: skip
#: the hands of each weapon setup
HANDS = {
    "dw": (("PRIMARY", "w80988@4"), ("SECONDARY", "w80113@0")),
    "2h": (("PRIMARY", "w80524@4"),),
    "1h-shield": (("PRIMARY", "w80988@4"), ("SECONDARY", "w80583@4")),
    "stick": (("PRIMARY", "w80988@4"), ("SECONDARY", "w91201@4")),
    "ranged": (("PRIMARY", "w80988@4"), ("SECONDARY", "w80113@0"), ("RANGE", "w90038@4")),
}  # fmt: skip


def kit_of(*worn: tuple[str, str]) -> list[str | None]:
    """The 22 places of a kit from ``(place name, ident)`` pairs: an ident goes to the first place of its name that is empty."""
    kit: list[str | None] = [None] * len(PLACES)
    for name, ident in worn:
        kit[next(at for at, place in enumerate(PLACES) if place == name and kit[at] is None)] = ident
    return kit


def catalog() -> dict[str, Any]:
    """The invented catalog of the site fixture with the Lore weapons of its family (``engine_fixture.catalog(True)``) and three items more: an orb that stands in either hand and is no weapon, a weapon of a thrown
    skill, which no hand takes, and a knife with no stat, whose damage rises only every few tiers."""
    from engine_fixture import catalog as site_catalog
    from precompute_items import make_item, weapon

    document = site_catalog(True)
    extras = [
        make_item("w91201", "Orb of Idle Hands", ["PRIMARY", "SECONDARY"], stats={"WIS": 11, "MANA": 50}, weight=1.0),
        make_item("w91202", "Throwing Daggers of the Road", ["PRIMARY", "SECONDARY", "RANGE"], stats={"DEX": 4}, weight=1.0, weapon=weapon("Throwing", 9, 20)),
        make_item("w91203", "Whittling Knife of the Road", ["PRIMARY"], weight=1.0, weapon=weapon("1H Slashing", 4, 20)),
    ]
    return {**document, "items": sorted([*document["items"], *extras], key=lambda item: int(item["key"][1:]))}


def worlds(directory: Path) -> dict[str, Any]:
    """The data of the two worlds, written into ``directory`` as the exporter writes it: the item table, and the bundle of each trio. The ``worlds`` of the inputs of the script."""
    import engine_fixture as ef

    from trioforge.export import browser

    tables = ef.tables_of(ef.ROOT)  # (the frozen level-50 world, as the engine fixture's)
    spells = ef.spells_of(ef.ROOT, LEVEL)
    document = catalog()
    items = directory / "items.json"
    items.write_text(browser.render_items(browser.items(document, tables.rules)), encoding="utf-8")
    plain, procs = {}, {}
    for slug in TRIOS:
        codes = tuple(code.upper() for code in slug.split("-"))
        for world, table, bundles in (("plain", None, plain), ("procs", ef.proc_table(), procs)):
            if world == "procs" and slug != "pal-mnk-ber":
                continue
            made = browser.bundle(codes, LEVEL, tables, tables.rules, spells, data_release=f"data-{ef.VERSION}", catalog=document, procs=table)
            path = directory / f"{world}-{slug}.json"
            path.write_text(browser.render_bundle(made), encoding="utf-8")
            bundles[slug] = str(path)
    return {"plain": {"items": str(items), "bundles": plain}, "procs": {"items": str(items), "bundles": procs}}


# ---- the cases -------------------------------------------------------------------------------------------------------------------------------------------------------------------


def _case(name: str, world: str, trio: str, ask: str, view: dict[str, Any], kit: list[str | None], **more: Any) -> dict[str, Any]:
    """A case: what the function that ``ask`` names is given. ``view`` is ``race``, ``role``, ``buffs``, ``evidence`` and perhaps ``deity`` and ``reincarnations``."""
    row = {"setup": None, "weights": None, "madeFor": None, "chosen": None, "motes": None, "searchLimit": None}
    return {"name": name, "world": world, "trio": trio, "ask": ask, "view": {"deity": None, "reincarnations": 0, **view}, "kit": kit, **{**row, **more}}


def _views(bundles: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """For each trio the views its bundle offers: ``race``, ``role``, ``evidence`` and the ``setups`` the role plays there, for each legal race of the first and last of the races and each role."""
    found: dict[str, list[dict[str, Any]]] = {}
    for slug, path in bundles.items():
        bundle = json.loads(Path(path).read_text(encoding="utf-8"))
        legal = [row["code"] for row in bundle["races"] if row["legal"]]
        races = [legal[0], legal[len(legal) // 2], legal[-1]]
        found[slug] = [
            {"race": race, "role": role, "evidence": evidence, "setups": row["setups_by_evidence"][evidence]}
            for race in races for role, row in bundle["roles"].items() for evidence in bundle["evidence_levels"] if row["setups_by_evidence"][evidence]
        ]  # fmt: skip
    return found


def _drawn_kit(rng: random.Random, setup: str, document: dict[str, Any], whole: bool) -> list[str | None]:
    """A kit of items that fit their places (the hands of ``setup``, and at the places that the page has items for one of the invented items, at a tier of 0, 4 or 10), a whole one or one of about six places."""
    by_place: dict[str, list[str]] = {}
    for item in document["items"]:
        if item["classes"] != ["ALL"] or item["deity"] is not None or item["races"] != ["ALL"] or item["evidence"]["level"] == "hidden" or item["weapon"] is not None:
            continue
        for place in item["slots"]:
            if place not in ("PRIMARY", "SECONDARY", "AMMO", "ANY"):
                by_place.setdefault(place, []).append(item["key"])
    used: set[str] = set()
    worn = []
    for place in PLACES:
        if place in ("ANY", "PRIMARY", "SECONDARY", "RANGE"):
            continue
        keys = [key for key in by_place.get(place, []) if key not in used]
        if keys and (whole or rng.random() < 0.3):
            key = rng.choice(keys)
            used.add(key)
            worn.append((place, f"{key}@{rng.choice(TIERS)}"))
    hands = [(place, f"{ident.split('@')[0]}@{rng.choice(TIERS)}") for place, ident in HANDS[setup if setup in HANDS else "dw"] if whole or rng.random() < 0.5]
    return kit_of(*worn, *hands)


def cases(directory: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """``(worlds, cases)``: the data of the worlds, written into ``directory``, and the cases asked of each."""
    import engine_fixture as ef

    made = worlds(directory)
    views = _views(made["plain"]["bundles"])
    document = catalog()
    out: list[dict[str, Any]] = []

    def add(*args: Any, **more: Any) -> None:
        out.append(_case(*args, **more))

    # 1. the kits of the fixture of kit values, each in its best arrangement, under the first two views that fixture values it under
    shared = json.loads(ef.KIT_VALUES.read_text(encoding="utf-8"))
    for index, kit in enumerate(shared["kits"]):
        for row in [row for row in shared["values"] if row["kit"] == index][:2]:
            view = {"race": kit["race"], "role": row["role"], "buffs": row["buffs"], "evidence": kit["evidence"], "deity": kit["deity"]}
            add(f"{kit['name']}: {row['role']}, {row['buffs']}", "plain", "pal-mnk-ber", "value", view, kit["kit"])

    # 2. for each trio, a kit that fits its places, the same items put in places drawn at random (most of them do not fit), and a few items; and what the best buffs, the rates and the order of motes of them are
    for slug in TRIOS:
        for number, wanted in enumerate(("whole", "shuffled", "few")):
            rng = random.Random(f"trioforge-kit-reference:{slug}:{wanted}")
            view = rng.choice(views[slug])
            setup = rng.choice(view["setups"])
            buffs = rng.choice(BUFF_KEYS)
            kit = _drawn_kit(rng, setup, document, wanted != "few")
            if wanted == "shuffled":
                worn = [ident for ident in kit if ident is not None]
                places = rng.sample(range(len(kit)), len(worn))
                kit = [None] * len(kit)
                for at, ident in zip(places, worn, strict=True):
                    kit[at] = ident
            scene = {"race": view["race"], "role": view["role"], "buffs": buffs, "evidence": view["evidence"]}
            add(f"{slug}, {view['race']} {view['role']}, {buffs}, {wanted}", "plain", slug, "value", scene, kit)
            if wanted == "whole":
                weights = ef.draw_weights(f"trioforge-kit-reference:{slug}:weights")
                add(f"{slug}, {view['race']} {view['role']}, {buffs}, {setup}: the best buffs", "plain", slug, "best_buffs", scene, kit, setup=setup)
                add(f"{slug}, {view['race']} {view['role']}, {buffs}, {setup}: the rates", "plain", slug, "rates", scene, kit, setup=setup)
                add(f"{slug}, {view['race']} {view['role']}, {buffs}, {setup}: the rates under drawn weights", "plain", slug, "rates", scene, kit, setup=setup, weights=weights)
                add(f"{slug}, {view['race']} {view['role']}, {buffs}, {setup}: the best buffs under drawn weights", "plain", slug, "best_buffs", scene, kit, setup=setup, weights=weights)
                add(f"{slug}, {view['race']} {view['role']}, {buffs}, {setup}: eight motes", "plain", slug, "motes", scene, kit, setup=setup, motes=8)
            if wanted == "few":
                add(f"{slug}, {view['race']} {view['role']}, {buffs}, {setup}: the order of motes, every one", "plain", slug, "motes", scene, kit, setup=setup)
    # 3. the kits that a link may carry and the page does not trust: what is left out, and why
    scene = {"race": "OGR", "role": "tank", "buffs": "group", "evidence": "wiki"}
    dw = kit_of(*WORN, *HANDS["dw"])

    def with_places(base: list[str | None], **put: str | None) -> list[str | None]:
        """``base`` with the places named by their index (``p3`` is the fourth place) set."""
        kit = list(base)
        for name, ident in put.items():
            kit[int(name[1:])] = ident
        return kit

    def value(name: str, kit: list[str | None], trio: str = "pal-mnk-ber", view: dict[str, Any] | None = None, **more: Any) -> None:
        add(name, "plain", trio, "value", {**scene, **(view or {})}, kit, **more)

    head, feet, ring, ring2, any1, any2, range_place = 0, 15, 11, 12, 18, 19, 17
    value("an item the item table does not have, and ammunition, which the table does not have either: both unknown", with_places(dw, **{f"p{head}": "w99999@4", f"p{any1}": "w90042@4"}))
    value("a head piece in the face place beside an item the item table does not have: slot and unknown", with_places(dw, p1="w90001@4", p2="w99999@4"))
    value("an item of another class, in a trio with no Wizard", with_places(dw, **{f"p{head}": "w90040@4"}))
    value("the same item of the Wizard's class, in a trio with a Wizard", with_places(dw, **{f"p{head}": "w90040@4"}), "wiz-mag-enc", {"role": "caster"})
    value("an item that the Human cannot wear", with_places(dw, **{f"p{feet}": "w90033@4"}), view={"race": "HUM"})
    value("the same item that the Ogre can wear", with_places(dw, **{f"p{feet}": "w90033@4"}))
    for deity in (None, "The Tribunal", "Tunare"):
        value(f"an item that needs a deity, {'with none' if deity is None else deity}", with_places(dw, **{f"p{head}": "w90004@4"}), view={"deity": deity})
    value("a two-hander with a shield in the off hand", kit_of(*WORN, ("PRIMARY", "w80524@4"), ("SECONDARY", "w80583@4")))
    value("a two-hander with a one-hander in the off hand", kit_of(*WORN, ("PRIMARY", "w80524@4"), ("SECONDARY", "w80113@0")))
    value("a shield in the main hand", kit_of(*WORN, ("PRIMARY", "w80583@4"), ("SECONDARY", "w80113@0")))
    value("a one-hander that stands in the main hand only, in both hands", kit_of(*WORN, ("PRIMARY", "w80988@4"), ("SECONDARY", "w80988@4")))
    value("the same Lore ring twice", with_places(dw, **{f"p{ring}": "w90026@4", f"p{ring2}": "w90026@0"}))
    value("the same Lore ring in a ring place and in an Any place", with_places(dw, **{f"p{ring}": "w90026@4", f"p{any1}": "w90026@4"}))
    value("the same Lore weapon in both hands", kit_of(*WORN, ("PRIMARY", "w91101@4"), ("SECONDARY", "w91101@4")))
    value("nothing worn", [None] * len(PLACES))
    value("the hands only", kit_of(*HANDS["dw"]))
    value("an orb in the off hand: a stat stick", kit_of(*WORN, *HANDS["stick"]))
    value("an orb in the main hand and a shield in the off hand", kit_of(*WORN, ("PRIMARY", "w91201@4"), ("SECONDARY", "w80583@4")))
    value("a thrown weapon in the main hand", kit_of(*WORN, ("PRIMARY", "w91202@4"), ("SECONDARY", "w80113@0")))
    value("a weapon and a ring in the Any places", with_places(dw, **{f"p{any1}": "w80988@4", f"p{any2}": "w80631@4"}))
    value("a head piece in the range place", with_places(dw, **{f"p{range_place}": "w90001@4"}))
    for buffs in BUFF_KEYS:
        value(f"a kit under the buffs {buffs}", dw, view={"buffs": buffs})
    value("a hoop of haste at +10, with the haste of the spells", with_places(dw, p2="w90008@10"), view={"buffs": "own+haste"})
    for count in (10, 49):
        value(f"the kit of a player who has reincarnated {count} times", dw, view={"reincarnations": count})
    bow = kit_of(*WORN, *HANDS["ranged"])
    value("a bow in the range place, with the marker of the Bow setup", bow, madeFor="ranged")
    value("the same kit with no marker", bow)
    value("a bow with the marker, valued at the strict level", bow, view={"evidence": "strict"}, madeFor="ranged")
    value("the marker, with a thrown weapon in each hand: both hands are refused", kit_of(*WORN, ("PRIMARY", "w91202@4"), ("SECONDARY", "w91202@0"), ("RANGE", "w90038@4")), madeFor="ranged")
    value("the marker, with nothing in the range place but a thing that is no bow", with_places(dw, **{f"p{range_place}": "w90037@4"}), madeFor="ranged")
    value("the marker, in a trio whose pool has no bow to offer", bow, "brd-nec-ber", {"role": "melee", "race": "HUM"}, madeFor="ranged")

    # 4. the search for the buffs that runs out of calls, the best buffs and the rates of a kit of hands only, and the orders of motes at their ends
    raid = {"buffs": "raid"}
    for limit in (1, 5, 40):
        value(f"the raid buffs, with {limit} calls of the evaluator to search with", dw, view=raid, searchLimit=limit)
    add("the best buffs with 7 calls", "plain", "pal-mnk-ber", "best_buffs", {**scene, **raid}, dw, setup="dw", searchLimit=7)
    add("the rates with 12 calls", "plain", "pal-mnk-ber", "rates", {**scene, **raid}, dw, setup="dw", searchLimit=12)
    add("the rates of a kit of hands only", "plain", "pal-mnk-ber", "rates", scene, kit_of(*HANDS["dw"]), setup="dw")
    add("the rates of a weapon, a shield and a ring", "plain", "pal-mnk-ber", "rates", scene, kit_of(("PRIMARY", "w80988@4"), ("SECONDARY", "w80583@4"), ("FINGER", "w80631@4")), setup="1h-shield")
    add("the rates of a kit with a hoop of haste, under the haste spell", "plain", "pal-mnk-ber", "rates", {**scene, "buffs": "own+haste"}, with_places(dw, p3="w90008@4"), setup="dw")
    small = kit_of(("HEAD", "w90001@0"), ("CHEST", "w90029@4"), ("PRIMARY", "w80988@0"))
    add("the order of motes of a kit at +10 everywhere", "plain", "pal-mnk-ber", "motes", scene, kit_of(("HEAD", "w90001@10"), ("PRIMARY", "w80988@10")), setup="dw")
    add("the order of motes of a kit one tier from the top", "plain", "pal-mnk-ber", "motes", scene, kit_of(("HEAD", "w90001@9"), ("PRIMARY", "w80988@10")), setup="dw")
    add("the order of motes of a kit of nothing", "plain", "pal-mnk-ber", "motes", scene, [None] * len(PLACES), setup="dw")
    add("the order of motes of a small kit, with the buffs held fixed and no limit", "plain", "pal-mnk-ber", "motes", scene, small, setup="dw", chosen=[1453])
    add("the order of motes of a small kit, with no buff held", "plain", "pal-mnk-ber", "motes", scene, small, setup="dw", chosen=[])
    add("the order of motes of a small kit, a limit of three", "plain", "pal-mnk-ber", "motes", scene, small, setup="dw", motes=3)
    add("the order of motes of a knife whose damage rises every third tier", "plain", "war-mnk-rog", "motes", scene, kit_of(("PRIMARY", "w91203@0")), setup="dw")
    add("the order of motes of a kit that nothing a mote buys makes better", "plain", "pal-mnk-ber", "motes", scene, kit_of(("RANGE", "w90037@0")), setup="dw")

    # 5. the family with a table of procs: the Lore weapon and the plain one carry the effects, and a proc has no haste factor
    for name, kit in (
        ("a mace and the Lore weapon", kit_of(*WORN, ("PRIMARY", "w80113@4"), ("SECONDARY", "w91101@4"))),
        ("the Lore weapon in the main hand and the plain weapon of the same effect in the other", kit_of(*WORN, ("PRIMARY", "w91101@4"), ("SECONDARY", "w91102@4"))),
        ("a one-hander and a mace", kit_of(*WORN, ("PRIMARY", "w80988@4"), ("SECONDARY", "w80113@0"))),
    ):
        add(f"{name}, with procs", "procs", "pal-mnk-ber", "value", scene, kit)
    lore = kit_of(*WORN, ("PRIMARY", "w80113@4"), ("SECONDARY", "w91101@4"))
    add("the rates, with procs", "procs", "pal-mnk-ber", "rates", scene, lore, setup="dw")
    add("the order of motes, with procs, six motes", "procs", "pal-mnk-ber", "motes", scene, kit_of(("HEAD", "w90001@4"), ("PRIMARY", "w80113@2"), ("SECONDARY", "w91101@3")), setup="dw", motes=6)

    # 6. hands and reasons together, tiers between the ones the kits above use, the views of a Monk, a tie of haste and a weapon first
    value("a two-hander in the off hand alone", kit_of(*WORN, ("SECONDARY", "w80524@4")))
    value("a one-hander in the main hand and a two-hander in the off hand", kit_of(*WORN, ("PRIMARY", "w80113@4"), ("SECONDARY", "w80524@4")))
    value("an item the table does not have in the main hand and a shield in the off hand", kit_of(*WORN, ("PRIMARY", "w99999@4"), ("SECONDARY", "w80583@4")))
    value("the Wizard's cap in the main hand, which a Paladin cannot wear there, and a one-hander in the off hand", with_places(kit_of(*WORN, ("SECONDARY", "w80113@4")), p20="w90040@4"))
    value(
        "one kit with every reason at once: deity, slot, unknown, race, class, Lore twice and hands", with_places(
            kit_of(*WORN, ("PRIMARY", "w80524@4"), ("SECONDARY", "w80113@0")),
            p0="w90004@4", p1="w90001@4", p2="w99999@4", p15="w90033@4", p18="w90040@4", p11="w90026@4", p12="w90026@10",
        ), view={"race": "HUM", "deity": "Tunare"},
    )  # fmt: skip
    value(
        "the reasons together, a Human who follows Tunare, with the Lore weapon-less hands of a two-hander", with_places(
            kit_of(*WORN, ("PRIMARY", "w80524@4"), ("SECONDARY", "w80113@0")), p0="w90040@4", p15="w90033@4", p1="w90004@4", p11="w90026@4", p12="w90026@10", p18="w90026@0", p19="w99999@1"
        ), view={"race": "HUM", "deity": "Tunare"},
    )  # fmt: skip
    odd_tiers = (1, 2, 3, 5, 6, 7, 8, 9)
    odd = [None if ident is None else f"{ident.rsplit('@', 1)[0]}@{odd_tiers[at % len(odd_tiers)]}" for at, ident in enumerate(dw)]
    value("a whole kit at the tiers 1 to 9 under the raid buffs and the haste of a spell", odd, view={"buffs": "raid+haste"})
    value("a whole kit at the tiers 1 to 9, a Wizard, a caster, the Enchanter's haste", odd, "wiz-mag-enc", {"race": "HUM", "role": "caster", "buffs": "group+enchanter"})
    value("a whole kit at the tiers 1 to 9, a Rogue's trio", odd, "war-mnk-rog", {"race": "HUM", "buffs": "raid"})
    add("the rates of a whole kit at the tiers 1 to 9, a Rogue's trio", "plain", "war-mnk-rog", "rates", {**scene, "race": "HUM", "buffs": "raid"}, odd, setup="dw")
    add("the rates of a whole kit at the tiers 1 to 9, a Paladin's trio", "plain", "pal-mnk-ber", "rates", {**scene, "buffs": "group+enchanter"}, odd, setup="dw")
    add("the rates of a whole kit at the tiers 1 to 9, a Wizard's trio", "plain", "wiz-mag-enc", "rates", {**scene, "race": "HUM", "role": "caster", "buffs": "group"}, odd, setup="stick")
    for slug, role in (("pal-mnk-ber", "tank"), ("pal-mnk-ber", "melee"), ("war-mnk-rog", "tank"), ("pal-rng-mnk", "melee")):
        monk = {"race": "HUM", "role": role}
        value(f"a Monk's view, {slug} {role}: a whole kit under the raid buffs", dw, slug, {**monk, "buffs": "raid"})
        value(f"a Monk's view, {slug} {role}: the hands only", kit_of(*HANDS["dw"]), slug, {**monk, "buffs": "own"})
        add(f"a Monk's view, {slug} {role}: the rates of the kit at the tiers 1 to 9", "plain", slug, "rates", {**scene, **monk, "buffs": "group+enchanter+haste"}, odd, setup="dw")
    add("the rates of a kit with two hoops of haste that tie and a weapon in the head place", "plain", "pal-mnk-ber", "rates", {**scene, "buffs": "own+haste"}, with_places(dw, p0="w80988@4", p2="w90008@4", p3="w90008@4"), setup="dw")
    add("the best buffs of the kit at the tiers 1 to 9 with 33 calls", "plain", "pal-mnk-ber", "best_buffs", {**scene, "buffs": "raid"}, odd, setup="1h-shield", searchLimit=33)
    add("the order of five motes of the kit at the tiers 1 to 9 under the raid buffs", "plain", "pal-mnk-ber", "motes", {**scene, "buffs": "raid"}, odd, setup="dw", motes=5)

    # 7. more of each reason: the class, the race, the deity and the item the table has not, over several trios, races and places
    for slug, role in (("clr-shd-shm", "shield"), ("war-mnk-rog", "melee"), ("brd-nec-ber", "melee")):
        value(f"the Wizard's cap in the head place, {slug} {role}", with_places(dw, p0="w90040@4"), slug, {"role": role, "race": "HUM"})
    value("the Wizard's cap in an Any place", with_places(dw, p18="w90040@10"))
    value("two items of another class in the same kit", with_places(dw, p0="w90040@4", p18="w90040@0"))
    legal = [row["code"] for row in json.loads(Path(made["plain"]["bundles"]["pal-mnk-ber"]).read_text(encoding="utf-8"))["races"] if row["legal"]]
    for race in legal[::2]:
        value(f"the sabatons of Ogres and Trolls, worn by a {race}", with_places(dw, p15="w90033@4"), view={"race": race})
    value("the sabatons of Ogres and Trolls, worn by a Troll", with_places(dw, p15="w90033@10"), view={"race": "TRL"})
    value("the sabatons of Ogres and Trolls in an Any place, worn by a Human", with_places(dw, p18="w90033@4"), view={"race": "HUM"})
    for deity in (None, "The Tribunal", "Rodcet Nife", "Tunare"):
        who = "no deity" if deity is None else deity
        value(f"two items that need a deity, a helm of one and a chest piece of two, {who}", with_places(dw, p0="w90004@4", p13="w90046@4"), view={"deity": deity})
    value("a chest piece that needs a deity in an Any place, a follower of Rodcet Nife", with_places(dw, p18="w90046@4"), view={"deity": "Rodcet Nife"})
    value("an item with a key of the other shape that the table has not", with_places(dw, p0="r12-ab@3"))
    value("three items the table has not, at three tiers", with_places(dw, p0="w99999@0", p1="w88888@10", p13="w77777@4"))
    value("an item the table has not in each hand", kit_of(*WORN, ("PRIMARY", "w99999@4"), ("SECONDARY", "w99998@0")))
    value("nothing but items the table has not", [None if at % 2 else "w99999@4" for at in range(len(PLACES))])

    # 8. the search that runs out of its 6,000 calls by itself, on an ordinary view: a Human shield build of the trio of a Cleric under the raid buffs (the buff set has 31 optional buffs and a cap of 15)
    shield = {"race": "HUM", "role": "shield", "evidence": "wiki"}
    by_itself = "the search runs out of its calls by itself"
    value(f"{by_itself}: a whole kit, raid", kit_of(*WORN, *HANDS["dw"]), "clr-shd-shm", {**shield, "buffs": "raid"})
    value(f"{by_itself}: two items, raid and the haste of a spell", kit_of(("HEAD", "w90001@0"), ("PRIMARY", "w80988@0")), "clr-shd-shm", {**shield, "buffs": "raid+haste"})
    value(f"{by_itself}: nothing worn, raid", [None] * len(PLACES), "clr-shd-shm", {**shield, "buffs": "raid"})
    shielded = kit_of(*WORN, *HANDS["1h-shield"])
    add(f"{by_itself}: the best buffs of a whole kit, raid", "plain", "clr-shd-shm", "best_buffs", {**scene, **shield, "buffs": "raid"}, shielded, setup="1h-shield")
    add(f"{by_itself}: the rates of a whole kit, raid and the haste of a spell", "plain", "clr-shd-shm", "rates", {**scene, **shield, "buffs": "raid+haste"}, shielded, setup="1h-shield")
    add(f"{by_itself}: five motes of a whole kit, raid", "plain", "clr-shd-shm", "motes", {**scene, **shield, "buffs": "raid"}, shielded, setup="1h-shield", motes=5)
    return made, out


def inputs(directory: Path) -> dict[str, Any]:
    made, listed = cases(directory)
    return {"worlds": made, "cases": listed}


def answers(given: dict[str, Any], directory: Path) -> list[Any]:
    """What the browser's code answers for each case of the ``given`` inputs (``tests-js/kit-reference.mjs``)."""
    node = shutil.which("node")
    if node is None:
        raise SystemExit("Node is needed to make the answers of the browser")
    (directory / "inputs.json").write_text(json.dumps(given), encoding="utf-8")
    run = subprocess.run([node, str(SCRIPT), str(directory / "inputs.json"), str(directory / "answers.json")], capture_output=True, text=True, check=False, cwd=REPO)
    if run.returncode != 0:
        raise SystemExit(f"the browser's code failed:\n{run.stderr[-2000:]}")
    return json.loads((directory / "answers.json").read_text(encoding="utf-8"))["answers"]


def reference() -> dict[str, Any]:
    """The fixture: the cases, each with the browser's answer."""
    with tempfile.TemporaryDirectory() as folder:
        directory = Path(folder)
        document = inputs(directory)
        found = answers(document, directory)
    return {"level": LEVEL, "cases": [{**case, "browser": answer} for case, answer in zip(document["cases"], found, strict=True)]}


def text() -> str:
    return json.dumps(reference(), indent=1, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    import argparse

    import engine_fixture

    sys.path.insert(0, str(REPO / "pipeline"))
    parser = argparse.ArgumentParser(description="Write the reference answers of the kit math (the committed file).")
    parser.add_argument("--root", type=Path, default=engine_fixture.ROOT, help="the folder with rules/ and derived/client/ (default: fixtures/frozen-level-50)")
    parser.add_argument("--out", type=Path, default=FIXTURE, help="the file to write (default: the committed one)")
    args = parser.parse_args()
    engine_fixture.ROOT = args.root
    args.out.write_text(text(), encoding="utf-8", newline="\n")  # (LF whatever the platform: the committed file has no CR)
    print(f"wrote {args.out.relative_to(REPO) if args.out.is_relative_to(REPO) else args.out}")
