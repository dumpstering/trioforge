"""The level-55 results of the site fixture, made by the real precompute for one test run, and what Python answers for the same views.

The committed fixtures (``fixtures/site/results*``, ``best-kit.json``, ...) are the frozen level-50 world's: they were made with the rules and the client tables of ``fixtures/frozen-level-50``, and every test of the
page and of the kit service that reads them runs at level 50. A page built from level-55 results and a service on the live rules and client tables are the shipped mode, and nothing tested it. This module makes the
smallest set that does, from the same invented catalog of the site fixture (``engine_fixture.catalog``: no real item) with the LIVE ``rules/`` and ``derived/client/`` of the checkout, never ``derived/catalog.json``:

* ``results/``: the real precompute (:func:`trioforge.precompute.run`) on the narrow grid of ``shard_fixture.py`` (two races, two roles, two tiers) for the trio ``pal-mnk-ber``, with its seals: the four shards,
  ``defaults.json``, the runner-ups, ``robust.json``, ``engine-l55.json`` and ``items.json``. These are the files a page build reads, so the site can be built from the folder as it is (``--no-item-catalog``: the
  fixture has no item catalog, as the level-50 fixture has none);
* ``catalog.json``: the invented catalog as a file, which the service answers over;
* ``expect.json``: what Python's own engine (:class:`trioforge.service.engine.Engine`, the code the service's worker runs, in this process, with no HTTP) answers for the questions the browser tests ask through the page:
  the level, the release and the rules version, the best kit of the default view, of the views whose kit the tie stage and the plain solve agree on, and under changed weights, the value of a kit, and the Upgrade
  questions of :func:`upgrade_case` (the gear as a file the page reads, the request the page sends for it, and the parts of the stream that Python's engine gives).

A VARIANT of the catalog (``make(variant=True)``) adds one invented earring that is worth more than the haste item of the catalog; the level-50 catalog never has it, and the results of the variant are made into a folder of
their own, as these are. The base catalog gives every case of the haste rule that the browser tests need but one: with armor class, attack, haste and endurance Off (``ZERO_WEIGHTS``) the hoop is worth nothing, so a player who owns
the best kit but for the hoop and two spare copies of two earrings loses value by getting it (a step and sets with a negative gain), the same player with the hoop in the kit has the earrings as swaps that gain at no haste, and
with the best kit but for the hoop alone the step and the sets change nothing. The one case it does not give is **a kit link worth more than the best kit of the view**: a link is valued with no weights (the role's own), and at
those the hoop is part of the best kit whether the rule holds or not (the base catalog's best kit is worth the same with the rule off), so no kit is worth more. The earring is worth more than the hoop at those weights, which
is what that case needs, and is kept for it.

The folder ends with a completion mark (``complete.json``): the level, the variant, the rules version and the data release, the SHA-256 of ``level55_fixture.py``, ``engine_fixture.py``, ``shard_fixture.py`` and
``precompute_items.py`` (the invented catalog and the grid come from the four), and that of the bytes of ``rules/rules.json``. ``scripts/remote-preview.mjs`` keeps a folder for a later start only when its mark equals what the checkout
has now, so a folder made by an older maker, or under rules that changed with no change of the version, is made again. The mark does not cover ``derived/client/``, the code under ``pipeline/trioforge``, and the shard item rows
under ``fixtures/site/results`` that ``engine_fixture.shard_items`` reads; the stakes are low, as a kept folder is asked for only by the wrong worlds of ``tests-e2e/remote55.spec.mjs`` (``keep``).

Nothing here is committed: the folder is made for a run into a temporary folder (about 25 seconds on one core, 23 of them the precompute) and is never stale, because it is made from the live files each time. It cannot be
made from the frozen root: :func:`make` refuses it (and any root whose level is not the level of these results), so that the files this makes cannot be mistaken for a level-50 fixture, and no level-50 fixture can be
re-made by it. ``test_level55_fixture.py`` holds what the browser tests rely on. Make the folder by hand with::

    PYTHONPATH=pipeline:pipeline/tests .venv/bin/python pipeline/tests/level55_fixture.py FOLDER
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

import engine_fixture
import frozen
import shard_fixture
from engine_fixture import REPO, SLUG, catalog

#: the level of the results: the live rules' ``level.current``
LEVEL = 55
#: the tier the default view of the narrow grid is at (the run is asked for it: the live world opens its pages at +11, and this grid has no such tier), and the views whose kits are compared: ``(role, setup, tier, evidence, buffs)`` of the Ogre (the default race of the grid)
DEFAULT_VIEW = ("tank", "dw", 4, "strict", "own")
COMPARED_VIEWS = [
    DEFAULT_VIEW,
    ("tank", "dw", 4, "wiki", "own"),
    ("tank", "dw", 4, "strict", "group"),
    ("tank", "dw", 4, "wiki", "group"),
    ("tank", "dw", 0, "strict", "own"),
    ("tank", "2h", 4, "strict", "own"),
]
RACE = "OGR"
BUDGET_MS = 60_000
#: the mark that :func:`make` writes last, when everything else is in the folder: a folder that has it was made whole, and one that has not (a run that stopped, or a folder of an older maker) is made again, never reused
COMPLETE = "complete.json"
#: the files of this folder (``pipeline/tests``) that the mark records the SHA-256 of, as ``maker_sha256`` (``scripts/remote-preview.mjs`` holds the same list, and a test holds the two equal): the invented catalog is not in this file
#: alone, ``catalog_of`` calls ``engine_fixture.catalog``, which builds items with ``precompute_items.make_item``, and the grid is ``shard_fixture``'s (``RACES``, ``ROLES``, ``TIERS``)
MAKER_FILES = ("level55_fixture.py", "engine_fixture.py", "shard_fixture.py", "precompute_items.py")


#: the one invented item that the variant adds to the invented catalog: an earring that is worth more than the Gold Hoop of Haste (``w90008``, the one item of the catalog with haste), so that a kit which wears the hoop because
#: the haste rule says so is worth less than the kit which wears this item in its place
VARIANT_ITEM = {"key": "w90201", "name": "Opal Earring of the Long Road", "slots": ["EAR"], "stats": {"HP": 600}, "weight": 0.1, "tier_rule": "drop"}  # (a drop: it arrives at +0 to +4, so a player may own it at +4, as the cases do)
HASTE_ITEM = "w90008"


def catalog_of(variant: bool = False) -> dict[str, Any]:
    """The invented catalog of the site fixture, with the one item of :data:`VARIANT_ITEM` more when ``variant`` is true (never added to the catalog that the level-50 fixtures are made from)."""
    document = catalog()
    if variant:
        from precompute_items import make_item

        item = VARIANT_ITEM
        document["items"].append(make_item(item["key"], item["name"], item["slots"], stats=item["stats"], weight=item["weight"], level="strict", tier_rule=item["tier_rule"]))
        document["items"].sort(key=lambda listed: int(listed["key"][1:]))
    return document


class FrozenWorldRefused(ValueError):
    """The root is the frozen level-50 world (or any root whose level is not 55): nothing of the level-55 set is made from it."""


class FolderRefused(FrozenWorldRefused):
    """The folder to make the set into is a tree that is read, or inside one (:func:`refuse_folder`)."""


def live_root(root: Path = REPO) -> Path:
    """The root of the rules and the client tables the set is made with, if it is a live one: the folder is not the frozen root, and its rules say level 55."""
    root = Path(root).resolve()
    if root == frozen.ROOT.resolve() or frozen.ROOT.resolve() in root.parents:
        raise FrozenWorldRefused(f"{root.as_posix()} is the frozen level-50 world: the level-55 results are made from the live files")
    from trioforge.model import tables as tables_module

    level = tables_module.load(root).rules.get("level.current")
    if level != LEVEL:
        raise FrozenWorldRefused(f"the rules of {root.as_posix()} say level {level}, and these results are for level {LEVEL}")
    return root


def refuse_folder(out: Path, *trees: Path) -> Path:
    """The folder ``out`` resolved, if it is a folder the set may be made into: not a tree that is read (the checkout of this script, the root it is given), and not anything inside one, but for a folder below the ``build/`` of
    a tree (git ignores it; the browser tests make their worlds there). The results are written into the folder, so one inside the rules, the client tables or the fixtures would change what is read to make them, and the
    build folder itself would take the results of a real run for its own. :class:`FolderRefused` otherwise."""
    out = Path(out).resolve()
    for tree in dict.fromkeys(Path(one).resolve() for one in trees):
        if out != tree and tree not in out.parents:
            continue
        if (tree / "build") in out.parents:
            continue
        if (tree / "fixtures") in (out, *out.parents):
            raise FolderRefused(f"{out.as_posix()} is under fixtures/: the committed fixtures are the frozen level-50 world's, and the level-55 set is made for a run into a folder of its own")
        raise FolderRefused(f"{out.as_posix()} is the tree {tree.as_posix()} or inside it, which is read to make the set: make it into a folder outside it, or below its build/ folder")
    return out


def sha256_of(path: Path) -> str:
    """The SHA-256 of the bytes of a file, in lower-case hexadecimal."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def maker_hashes(folder: Path | None = None) -> dict[str, str]:
    """The SHA-256 of each file of :data:`MAKER_FILES` in ``folder`` (this file's own folder when none is given: the maker hashes its siblings)."""
    here = Path(__file__).resolve().parent if folder is None else Path(folder)
    return {name: sha256_of(here / name) for name in MAKER_FILES}


def _written(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=1, sort_keys=False) + "\n", encoding="utf-8", newline="\n")


def request_of(versions: dict[str, str], view: tuple[str, str, int, str, str] = DEFAULT_VIEW, weights: dict[str, Any] | None = None, race: str = RACE) -> dict[str, Any]:
    """The request the page sends for the best kit of a view (the key order the page's builder gives): ``view`` is ``(role, setup, tier, evidence, buffs)``."""
    role, setup, tier, evidence, buffs = view
    body: dict[str, Any] = {"trio": SLUG, "level": LEVEL, "race": race, "role": role, "setup": setup, "tier": tier, "evidence": evidence, "buffs": buffs}
    if weights is not None:
        body["weights"] = weights
    return {**body, "budget_ms": BUDGET_MS, "expect_release": versions["data_release"]}


def keys_of(kit: list[str | None]) -> list[str | None]:
    """The item of each place of a kit of idents (``w90001@4``), without its tier."""
    return [None if ident is None else ident.rsplit("@", 1)[0] for ident in kit]


def _answer(engine: Any, request: dict[str, Any]) -> dict[str, Any]:
    answer = engine.best_kit(request)
    return {"kit": answer["kit"], "buffs": answer["buffs"], "value": answer["value"], "F": answer["F"], "setup": answer["setup"], "status": answer["status"], "proven": answer["proven"]}


def names_of(results: Path) -> dict[str, str]:
    """The name of each item of the item table of the results, by its key (``w90001``)."""
    table = json.loads((Path(results) / "items.json").read_text(encoding="utf-8"))
    return {record.get("key", f"w{record['id']}"): record["name"] for record in table["items"]}


def dump_of(owned: list[tuple[str, int]], names: dict[str, str]) -> str:
    """The gear file the page reads for an owned list (``[(ident, count)]``, ``ident`` as ``w90001@4``): one row for each item, each in a bank of its own, the name with ``+tier`` as the game writes a tier."""
    lines = ["Location\tName\tID\tCount\tSlots"]
    for number, (ident, count) in enumerate(owned, start=1):
        key, tier = ident.rsplit("@", 1)
        lines.append(f"Bank{number}\t{names[key]}{f' +{tier}' if int(tier) > 0 else ''}\t{key[1:]}\t{count}\t10")
    return "\r\n".join(lines) + "\r\n"


#: the scenario the page asks Upgrade about at its default view, and the steps it asks for
UPGRADE_SCENARIO = {"race": RACE, "role": "tank", "buffs": "own", "evidence": "strict", "setup": "dw"}
UPGRADE_STEPS = 8


def upgrade_case(engine: Any, versions: dict[str, str], names: dict[str, str], owned: list[tuple[str, int]], weights: dict[str, Any] | None = None, sets: bool = False) -> dict[str, Any]:
    """Upgrade at the default view for an owned list: the gear file the page reads, the request the page sends for it (the farm path, tier mode Ready +4, 8 steps, the owned list in the order of ``sorted``,
    the weights of the view when it has any), and the parts of the stream that Python's engine gives, without what the clock and the code change (``versions``, ``elapsed_ms``). With ``sets`` the same for the best sets
    of 2 and of 3 (what the page asks for when the visitor opens the sets): ``sets["2"]`` and ``sets["3"]``."""

    def asked(mode: dict[str, Any]) -> dict[str, Any]:
        request = {
            "mode": mode["mode"],
            "trio": SLUG,
            "level": LEVEL,
            "scenario": dict(UPGRADE_SCENARIO),
            "owned": [[ident, count] for ident, count in sorted(owned)],
            "tier_mode": {"mode": "ready4"},
            **({} if weights is None else {"weights": weights}),
            "budget_ms": BUDGET_MS,
            "expect_release": versions["data_release"],
            **{name: value for name, value in mode.items() if name != "mode"},
        }
        return {"request": request, "parts": [{name: value for name, value in part.items() if name not in ("versions", "elapsed_ms")} for part in engine.upgrade(request)]}

    case: dict[str, Any] = {"dump": dump_of(owned, names), **asked({"mode": "farm-path", "steps": UPGRADE_STEPS})}
    if sets:
        case["sets"] = {str(k): asked({"mode": "best-sets", "k": k}) for k in (2, 3)}
    return case


def kit_without(kit: list[str | None], *keys: str) -> list[tuple[str, int]]:
    """The owned list of a kit of idents (``[(ident, count)]``) with every copy of the items ``keys`` left out."""
    counts: dict[str, int] = {}
    for ident in kit:
        if ident is not None and ident.rsplit("@", 1)[0] not in keys:
            counts[ident] = counts.get(ident, 0) + 1
    return list(counts.items())


def loss_case(engine: Any, versions: dict[str, str], names: dict[str, str]) -> dict[str, Any]:
    """The haste rule costs value (an engine over the VARIANT catalog): the best kit of the default view wears the haste item and one of the invented earrings, and a player who owns four earrings and no haste item loses value by
    getting the hoop (it takes the place of an earring, in an ear or in an Any slot, and the rule says the kit wears it): the step and the sets have a negative gain."""
    best = _answer(engine, request_of(versions))
    owned = [*kit_without(best["kit"], HASTE_ITEM, VARIANT_ITEM["key"]), (f"{VARIANT_ITEM['key']}@4", 4)]
    upgrade = upgrade_case(engine, versions, names, owned, sets=True)
    # the kit of Equip now, given as the link of a shared kit: it does not wear the hoop, and is valued as it is (the rule is for the kit that is solved, never for a kit that is given), so it is worth more than the best kit of the view
    kit = upgrade["parts"][0]["kit"]
    request = {"want": "value", "trio": SLUG, "level": LEVEL, "race": RACE, "role": "tank", "buffs": "own", "evidence": "strict", "kit": kit, "expect_release": versions["data_release"]}
    value = engine.kit(request)
    link = {"request": request, "answer": {name: value[name] for name in ("F", "value", "setup", "haste_assumed", "exact", "left", "named")}}
    return {"best": {**best, "keys": keys_of(best["kit"])}, "upgrade": upgrade, "link": link, "slots": slots_case(engine, versions, names, best)}


#: the swaps a place of Every slot gives (the page asks for 3)
SLOTS_A_PLACE = 3


def slots_case(engine: Any, versions: dict[str, str], names: dict[str, str], best: dict[str, Any]) -> dict[str, Any]:
    """Every slot where a swap does not wear the best haste the player owns (an engine over the VARIANT catalog): the player owns the best kit of the view (it wears the hoop and one earring) and four of the earrings, so Equip now
    wears the hoop, which the rule says it must, and an earring in the place of the hoop is a swap of an item the player has that gains and takes the haste off. The request is the one the page sends for Every slot: the owned list,
    the kit of Equip now it holds and its buffs, and the limit of the page; ``parts`` are what Python's engine gives for it."""
    owned = [*kit_without(best["kit"], VARIANT_ITEM["key"]), (f"{VARIANT_ITEM['key']}@4", 4)]
    asked: dict[str, Any] = {
        "mode": "every-slot",
        "trio": SLUG,
        "level": LEVEL,
        "scenario": dict(UPGRADE_SCENARIO),
        "owned": [[ident, count] for ident, count in sorted(owned)],
        "tier_mode": {"mode": "ready4"},
        "budget_ms": BUDGET_MS,
        "expect_release": versions["data_release"],
        "limit": SLOTS_A_PLACE,
    }
    equip = next(iter(engine.upgrade(asked)))  # (Equip now: the first part of every stream, which the page holds when it asks for Every slot)
    request = {**asked, "kit": equip["kit"], "buffs": equip["buffs"]}
    parts = [{name: value for name, value in part.items() if name not in ("versions", "elapsed_ms")} for part in engine.upgrade(request)]
    return {"dump": dump_of(owned, names), "request": request, "parts": parts}


#: the priorities of the page (hit points, armor class, mana, attack, dexterity, haste, resists, endurance) with armor class, attack, haste and endurance Off, and the custom weights the page sends for them
ZERO_PRIORITIES = "n0n0n0n0"
ZERO_WEIGHTS = {"custom": {"AC": 0, "ATK": 0, "HASTE": 0, "END": 0}}


def zero_case(engine: Any, versions: dict[str, str], names: dict[str, str]) -> dict[str, Any]:
    """The haste rule costs nothing: with armor class, attack, haste and endurance Off the hoop is worth nothing at all (its haste, and the agility that counts as armor class and as endurance), so the step that brings it to a
    player who owns the best kit for those weights but for the hoop has a gain of exactly 0, and so has the set that acquires it."""
    best = _answer(engine, request_of(versions, weights=ZERO_WEIGHTS))
    return {"priorities": ZERO_PRIORITIES, "weights": ZERO_WEIGHTS, "best": {**best, "keys": keys_of(best["kit"])}, "upgrade": upgrade_case(engine, versions, names, kit_without(best["kit"], HASTE_ITEM), ZERO_WEIGHTS, sets=True)}


def make(out: Path, root: Path = REPO, *, processes: int = 1, variant: bool = False) -> Path:
    """Make the whole set under ``out`` (a folder that is made for it): ``catalog.json``, ``results/``, ``expect.json`` and ``sources-manifest.json``, and then, last, the mark :data:`COMPLETE` (an old mark in the folder is removed first, before anything else is written); the path of the folder of results.

    The mark says what the folder is and what made it: the level, the variant, the rules version and the data release, ``maker_sha256`` (the SHA-256 of each file of :data:`MAKER_FILES`, taken from this file's own folder) and
    ``rules_sha256`` (that of the bytes of the root's ``rules/rules.json``), so that a folder made by an older maker, with another invented catalog or other rules under the same version string, is not taken for this one's.
    The mark does not cover everything the set is made from: the client tables (``derived/client/``), the code under ``pipeline/trioforge`` (the precompute and the engine), and the shard item rows under ``fixtures/site/results``
    that ``engine_fixture.shard_items`` reads are not in it. The stakes are low: a kept folder is used only by the browser tests of the wrong worlds (``tests-e2e/remote55.spec.mjs``: ``keep``), and a run of the other tests makes its own.

    ``root`` is the checkout (the live ``rules/`` and ``derived/client/``): a root that is the frozen level-50 world, or any whose rules do not say level 55, is refused (:class:`FrozenWorldRefused`)."""
    root = live_root(root)
    out = refuse_folder(out, REPO, root)
    out.mkdir(parents=True, exist_ok=True)
    (out / COMPLETE).unlink(missing_ok=True)  # (first: a folder that holds a whole set from an earlier make is written into, and a make that stops halfway must not leave that make's mark over a torn set)
    made_with = {"maker_sha256": maker_hashes(), "rules_sha256": sha256_of(root / "rules" / "rules.json")}  # (taken before the set is made: what the mark says the set was made with is what was there when it began)
    from trioforge import precompute
    from trioforge.service.engine import Engine, Settings
    from trioforge.site import data

    catalog_path = out / "catalog.json"
    catalog_path.write_bytes(json.dumps(catalog_of(variant), sort_keys=True, separators=(",", ":")).encode("utf-8"))
    results = out / "results"
    summary = precompute.run(
        SLUG, results, catalog=catalog_path, processes=processes, races=shard_fixture.RACES, roles=shard_fixture.ROLES, tiers=shard_fixture.TIERS, robustness=True, tables_root=root, view_tier=DEFAULT_VIEW[2]
    )
    if summary.violations:
        raise SystemExit("the precompute run on the invented catalog has violations: " + "; ".join(summary.violations))
    shutil.rmtree(results / SLUG / "chunks", ignore_errors=True)  # (the chunk files of the run: no page reads them)
    engine = Engine(Settings(catalog_path=str(catalog_path), tables_root=str(root), max_trios=2))
    versions = engine.versions()
    trio = data.load_trio(results / SLUG, rules_version=versions["rules_version"])
    expect: dict[str, Any] = {
        "level": LEVEL,
        "variant": variant,
        "data_release": versions["data_release"],
        "rules_version": versions["rules_version"],
        "meta": {"levels": engine.meta()["levels"], "versions": {name: engine.meta()["versions"][name] for name in ("data_release", "rules_version")}},
        "default": {"race": trio.defaults.race, "view": {"role": trio.defaults.role, "setup": trio.defaults.setup, "tier": trio.defaults.tier, "evidence": trio.defaults.evidence, "buffs": trio.defaults.buffs}, "F": trio.defaults.value},
    }
    names = names_of(results)
    expect["names"] = names
    if variant:
        expect["loss"] = loss_case(engine, versions, names)
    else:
        # the best kit of each compared view: what the results hold (the tie stage), what the plain solve of Python's engine gives, and whether the two kits are the same
        compared = []
        for view in COMPARED_VIEWS:
            role, setup, tier, evidence, buffs = view
            row = trio.shards[(evidence, buffs)].scenario(RACE, role, tier, setup)
            request = request_of(versions, view)
            plain = _answer(engine, request)
            shard_kit = [None if item is None else item.key for item in row.kit]
            compared.append(
                {
                    "view": {"role": role, "setup": setup, "tier": tier, "evidence": evidence, "buffs": buffs},
                    "request": request,
                    "results": {"kit": shard_kit, "value": row.value},
                    "plain": {**plain, "keys": keys_of(plain["kit"])},
                    "agree": keys_of(plain["kit"]) == shard_kit and round(plain["value"], 2) == row.value,
                }
            )
        expect["compared"] = compared
        # the best kit under changed weights (armor class x2 at the default view): there is no row for it in the results, so Python's plain solve is the answer
        ac2_request = request_of(versions, weights={"multipliers": {"AC": 2}})
        ac2 = _answer(engine, ac2_request)
        expect["ac2"] = {"request": ac2_request, "answer": {**ac2, "keys": keys_of(ac2["kit"])}}
        # the value of a kit link: the default view's best kit as the link of a shared kit, valued by the service (the page sends it when the visitor agrees)
        default_kit = expect["compared"][0]["plain"]["kit"]
        value_request = {"want": "value", "trio": SLUG, "level": LEVEL, "race": RACE, "role": "tank", "buffs": "own", "evidence": "strict", "kit": default_kit, "expect_release": versions["data_release"]}
        value = engine.kit(value_request)
        expect["kit_value"] = {"request": value_request, "answer": {name: value[name] for name in ("F", "value", "setup", "haste_assumed", "exact", "left", "named")}}
        # Upgrade for a short gear list: the best kit of the default view without its haste item (the page then has the kit but for one item, and the one step it finds is that item)
        expect["upgrade"] = {"short": upgrade_case(engine, versions, names, kit_without(default_kit, HASTE_ITEM))}
        expect["zero"] = zero_case(engine, versions, names)
    _written(out / "expect.json", expect)
    # the sources manifest of the fixture (the wiki page each item shown is adapted from), with the page of the one item more of the variant: a build refuses an item shown that has none
    sources = json.loads((REPO / "fixtures" / "site" / "sources-manifest.json").read_text(encoding="utf-8"))
    if variant:
        sources["items"][VARIANT_ITEM["key"]] = {"title": VARIANT_ITEM["name"], "revid": 200901}
    _written(out / "sources-manifest.json", sources)
    _written(out / COMPLETE, {"level": LEVEL, "variant": variant, "rules_version": versions["rules_version"], "data_release": versions["data_release"], **made_with})  # (last: a folder that has it was made whole)
    return results


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Make the level-55 results of the site fixture, and what Python answers for them, into a folder.")
    parser.add_argument("out", type=Path, help="the folder to make (it is written into, not emptied)")
    parser.add_argument("--variant", action="store_true", help="make the variant of the catalog (one invented earring more) for the tests of the haste rule")
    parser.add_argument("--root", type=Path, default=engine_fixture.REPO, help="the checkout with the live rules/ and derived/client/ (default: this one); the frozen level-50 root is refused")
    args = parser.parse_args()
    try:
        folder = make(args.out, args.root, variant=args.variant)
    except FrozenWorldRefused as refusal:  # (a folder refused is one too)
        sys.exit(f"refused: {refusal}")
    print(folder)
