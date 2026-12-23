"""The synthetic site fixture with a catalog of its own, for the browser tests that need pages naming who drops an item (``scripts/preview.mjs``, ``TRIOFORGE_PREVIEW_CATALOG=1``).

The page of an item says the creatures that drop it from the catalog the results were made from, and the synthetic fixture is built without a catalog (``--no-item-catalog``: it was not made from
``derived/catalog.json``), so its pages name none. This makes, from the committed fixture and with the exporter's own functions, a copy of the results that was made from a small catalog of
its own: the catalog lists every item of the item table (the key, the name and the fashion category of the armor, which the build asks of a catalog) and gives a few of the items that have a page the creatures
below, in the shapes that the rule of who drops an item (``precompute.shards.zone_mobs``) has a case for: two names, more than two, none, a wiki note that says various, two names that are too long
together, and names with markup in them. The item table of the copy says the same (``source.mobs``, from the exporter), and the table and the bundle carry the fingerprint of the catalog file.

    python pipeline/tests/preview_catalog.py OUT      writes OUT/results and OUT/catalog.json

The results hold a second trio too, ``PET_TRIO``: a copy of the fixture's named for a trio that has a class with a pet, for the browser tests of the section Pet gear (``tests-e2e/pets.spec.mjs``; the fixture's own
trio has none, and its page has no such section).

The catalog also marks some of the fixture's items as new, for the spoiler filter (``NEW``: the class epic era tag, which the site's definition of what is new counts), and ``OUT/quests.json`` is the quest
table that goes with it (the site build reads it beside the catalog, to place the quests of the items; the fixture has none).

Nothing here is committed but this script: the copy is made again for each preview, under ``build/``, which git ignores. The script writes, and deletes (the ``results`` folder of an earlier copy), only in a folder
under the repository's ``build/`` directory: any other folder is refused before anything is touched.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "pipeline"))

from trioforge.export import browser  # noqa: E402
from trioforge.site import build  # noqa: E402

FIXTURE = REPO / "fixtures" / "site" / "results"
#: the trio the results hold besides the fixture's: a copy of it named for a trio with a Shadow Knight, whose class has a pet (its shards, runner-ups and bundle are the fixture's, with the trio's name and classes changed)
PET_TRIO = "pal-shd-ber"
BUILD = REPO / "build"
#: the fixture's armor, in the fashion category the catalog gives it (the build makes the pictures of the armor from the catalog, and stops when it gives none)
ARMOR = {
    "Saltmarsh Jerkin": ["Fashion: Leather"],
    "Breastplate of Warding": ["Fashion: Plate"],
    "Gauntlets of Endless Wrath": ["Fashion: Plate"],
    "Helm of the Stoneward": ["Fashion: Plate"],
    "Greaves of the Stoneward": ["Fashion: Plate"],
    "Boots of the Wayfarer": ["Fashion: Leather"],
    "Crown of the Vanguard": ["Fashion: Cloth"],
}
#: the fixture's items that the catalog tags as new (the era tag of the class epics: ``newitems``'s definition counts it), for the spoiler filter's tests: items of the default kit of ``pal-mnk-ber`` (the
#: head, the chest, the range and the two hands, the last of them also a runner-up and one of the weapon lines), two runner-ups of other places, and one that is in no kit and is its own page
NEW = ("w90001", "w90030", "w90037", "w80988", "w80113", "w90004", "w90029", "w80758", "w90038")
NEW_TAGS = ["Epics Era"]
#: who the catalog says drops the first items that have a page and drop somewhere, in order: what the page of each must say after its zone is in ``EXPECTED`` of ``tests-e2e/item-creatures.spec.mjs``
CREATURES = [
    ["a keeper", "the Warden of the Hole"],  # two names: named
    ["a wraith", "a shade", "a ghoul"],  # three: various
    [],  # none: the zone alone
    ["Various (50+)", "?"],  # a wiki note that says various: various
    ["a seafury cyclops", "a corrupted seafury cyclops"],  # two names of 17 and 27 characters: 46 together, over the 44 the rule allows: various
    ["Tom 'the' <b>Bold</b> & Jerry"],  # one name with markup: named, and escaped by the page
]


def folder_under_build(out: Path) -> Path:
    """The folder ``out`` resolved (``..`` and links followed), if it is a folder under the repository's ``build/`` directory; a ValueError, before anything is written or deleted, if it is not."""
    folder = Path(out).resolve()
    if BUILD.resolve() not in folder.parents:
        raise ValueError(f"the generator writes and deletes only in a folder under {BUILD} (the repository's build directory), and {out} is not one")
    return folder


def add_pet_trio(results: Path) -> None:
    """Copy the fixture's trio in ``results`` as :data:`PET_TRIO`: every file of it says the new trio (its bundle names it as three class codes, the other files by the slug, and its list of classes), and the index
    of its runner-up files holds their new sizes and hashes, as the files of a trio made by a precompute do."""
    folder = results / PET_TRIO
    shutil.copytree(results / "pal-mnk-ber", folder)
    codes = [code.upper() for code in PET_TRIO.split("-")]
    for path in sorted(folder.rglob("*.json")):
        document = json.loads(path.read_text(encoding="utf-8"))
        if path.name == "engine-l50.json":
            document["trio"] = document["profile_common"]["trio"] = codes
        else:
            document["trio"] = PET_TRIO
            if "classes" in document:
                document["classes"] = codes
        path.write_text(json.dumps(document), encoding="utf-8", newline="\n")
    index_path = folder / "runnerups" / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    for entry in index["files"]:
        body = (folder / "runnerups" / entry["file"]).read_bytes()
        entry.update(bytes=len(body), sha256=hashlib.sha256(body).hexdigest())
    index_path.write_text(json.dumps(index), encoding="utf-8", newline="\n")


def make(out: Path) -> tuple[Path, Path]:
    """Write ``out/results`` (a copy of the fixture made from the catalog) and ``out/catalog.json``, for an ``out`` under the repository's ``build/``; returns the two paths (resolved)."""
    out = folder_under_build(out)
    results = out / "results"
    if results.exists():
        shutil.rmtree(results)
    out.mkdir(parents=True, exist_ok=True)
    shutil.copytree(FIXTURE, results)
    table = json.loads((results / "items.json").read_text(encoding="utf-8"))
    paged = set(build.item_page_keys(table))
    chosen = [record for record in table["items"] if browser.record_key(record) in paged and record.get("source", {}).get("drops")][: len(CREATURES)]
    entries = []
    sources: dict[str, dict] = {}
    for record, creatures in zip(chosen, CREATURES, strict=False):
        zones = record["source"]["drops"]
        sources[browser.record_key(record)] = {"drops": [{"zone": zone, "npcs": list(creatures)} for zone in zones], "sold_by": [], "quests": [], "crafted": []}
    for record in table["items"]:
        key = browser.record_key(record)
        entry = {"key": key, "name": record["name"], "categories": ARMOR.get(record["name"], []), "instrument_mods": {}}
        if key in NEW:
            entry["era_tags"] = list(NEW_TAGS)
        if key in sources:
            entry["sources"] = sources[key]
        entries.append(entry)
    for record in chosen:  # (the table says what the exporter says of the same catalog)
        marks = browser._mob_marks(sources[browser.record_key(record)], record["source"]["drops"])
        record["source"].pop("mobs", None)
        if any(marks):
            record["source"]["mobs"] = marks
    assert set(NEW) <= {entry["key"] for entry in entries} and not set(NEW) & set(sources), "the items that are new are items of the fixture, and are not the ones that have creatures"
    catalog = out / "catalog.json"
    catalog.write_text(json.dumps({"version": "x", "items": entries}), encoding="utf-8")
    (out / "quests.json").write_text(json.dumps({"quests": []}), encoding="utf-8")
    old = table["inputs"]
    table["inputs"] = browser.inputs_fingerprint(hashlib.sha256(catalog.read_bytes()).hexdigest(), table)
    (results / "items.json").write_text(json.dumps(table, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    bundle = results / "pal-mnk-ber" / "engine-l50.json"
    text = bundle.read_text(encoding="utf-8")
    assert old in text
    bundle.write_text(text.replace(old, table["inputs"]), encoding="utf-8", newline="\n")
    add_pet_trio(results)  # (after the fingerprint is in the bundle, so that the copy has the same)
    return results, catalog


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python pipeline/tests/preview_catalog.py OUT")
    try:
        made = make(Path(sys.argv[1]))
    except ValueError as error:
        sys.exit(str(error))
    print(f"wrote {made[0]} and {made[1]}")
