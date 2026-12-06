"""One process in two worlds: what the engine and its tools compute on the frozen root (level 50) and on the live files at level 55, through every entry the engine has.

``entries(root, catalog)`` runs, for the tables root it is given, three scenarios through the service's engine and one call through each of the entries that used to read the checkout by default or to keep what they
read in a cache: a brute-force enumeration (:mod:`trioforge.export.brute`), an effects judgment and plan (:mod:`trioforge.effects`), the tables of a trio page (:mod:`trioforge.site.view`), a kit check
(:mod:`trioforge.checks`), the benchmark's inputs (:mod:`trioforge.bench`), and the inputs of a precompute run (:mod:`trioforge.precompute.grid`). Each answer is reduced to plain JSON, so that two runs can be compared
exactly. Run as a script (``python mixed_worlds.py ROOT CATALOG``) it prints the JSON for one root in a process of its own: the test compares what a process that goes 55, 50, 55, 50, 55 computes with that.
"""

from __future__ import annotations

import dataclasses
import json
import random
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "pipeline")]

SCENARIOS = (  # (trio, race, role, setup, tier, evidence, buffs): four scenarios of different trios, roles and tiers (the fourth is a build the rule haste.wear_best holds, where the live files apply it and the frozen root does not)
    ("pal-mnk-ber", "OGR", "tank", "dw", 4, "wiki", "own"),
    ("clr-shd-shm", "HUM", "melee", "2h", 0, "wiki", "group"),
    ("clr-dru-shm", "ERU", "caster", "stick", 4, "wiki", "own"),
    ("clr-shd-shm", "HUM", "tank", "2h", 10, "wiki", "own"),
)
ENTRIES = (
    "scenario-1", "scenario-2", "scenario-3", "scenario-4", "service-meta", "brute-force-enumeration", "effects-judgment-and-plan", "trio-page-tables", "kit-check-buffs", "benchmark-inputs", "precompute-inputs",
    "builder-options",
)


#: the entries whose answer is the same in the two worlds, each with its reason (and what it still proves). None today: the test of the two worlds asserts, entry by entry, that every other entry differs between them.
SAME_IN_BOTH_WORLDS: dict[str, str] = {}


def digest(value):
    """``value`` as plain JSON with the keys in order (floats as they are: the same computation gives the same float)."""
    return json.loads(json.dumps(value, sort_keys=True, default=str))


def service(root, catalog, level):
    from trioforge.service.engine import Engine, Settings

    engine = Engine(Settings(tables_root=str(root), catalog_path=str(catalog)))
    out = {}
    for number, (trio, race, role, setup, tier, evidence, buffs) in enumerate(SCENARIOS, 1):
        answer = engine.best_kit({"trio": trio, "level": level, "race": race, "role": role, "setup": setup, "tier": tier, "evidence": evidence, "buffs": buffs})
        out[f"scenario-{number}"] = {key: answer[key] for key in ("status", "value", "kit", "totals", "buffs", "setup") if key in answer}
    meta = engine.meta()
    out["service-meta"] = {"levels": meta["levels"], "rules_version": meta["versions"]["rules_version"]}
    return out


def brute_force(root, level):
    from trioforge.export import brute

    found = []
    with brute.tables_root(root):
        for seed in (3, 11):
            instance = brute.random_instance(random.Random(seed), trio_index=seed % 2, levels=(level, level))
            space = brute.Space(instance)
            found.append([instance.label, instance.level, str(space.best()[0]) if isinstance(space.best(), tuple) else str(space.best())])
    return found


TRIO_OF_THE_EFFECTS = ("PAL", "MNK", "BER")


def effects(root, catalog):
    """The effects judgment and the options of the layer for one trio, whole: the judgment's levels, the first rows of the shared document, every row of every list of options (the effect, the donor, the score, who gets
    it), the class spells of the trio's classes as the book hands them out for the judgment's cast level (the whole records: the numbers of each effect, the duration, the levels each class learns it at) and what the
    context made of them for each class (the best magnitude of each kind, the counts, the cast mass, the profile). A memo that hands the numbers of one world to the other changes these and not the names of the options."""
    from trioforge import rules as rules_module
    from trioforge.effects import fixtures, layer

    rules = rules_module.load(Path(root) / "rules" / "rules.json")
    results = HERE.parents[1] / "fixtures" / "site" / "results"
    items_doc = json.loads((results / "items.json").read_text(encoding="utf-8"))
    built = fixtures.built_from_root(fixtures.site_catalog(items_doc), root, "label")
    options = layer.layer(list(TRIO_OF_THE_EFFECTS), "tank", built.ctx)
    judgment = built.j
    ctx = built.ctx
    mine = set(TRIO_OF_THE_EFFECTS)
    return {
        "judgment": [judgment.level, judgment.learn_cap, rules.get("level.current")],
        "shared": json.loads(json.dumps(__import__("trioforge.effects.files", fromlist=["x"]).shared_document(built)["effects"][:6], sort_keys=True)),
        "options": digest(options),
        "class-spells": digest([spell for spell in ctx.book.class_spells(judgment.level) if mine & set(spell["levels"])]),
        "class-tables": digest({code: {"best": ctx.own_best[code], "counts": ctx.own_cats[code], "mass": ctx.mass[code], "profile": ctx.profiles[code]} for code in sorted(mine)}),
    }


def option_names(options):
    """What the entry kept of the options before it kept them whole: the name of each row of each list."""
    return {kind: [row["name"] if isinstance(row, dict) and "name" in row else str(row)[:80] for row in rows] for kind, rows in options.items()}


def page_tables(root, level):
    from trioforge import rules as rules_module
    from trioforge.site import view

    rules = rules_module.load(Path(root) / "rules" / "rules.json")
    caps = view.trio_caps(("PAL", "MNK", "BER"), level, rules, Path(root))
    table = view.races_table(root)
    return {"caps": dataclasses.asdict(caps) if dataclasses.is_dataclass(caps) else str(caps), "races": [race["code"] for race in table["races"]][:5], "stats": view.base_diff_text("OGR", "HUM", table)}


def kit_check(root, level):
    import frozen
    import kits_fixture
    from trioforge import rules as rules_module
    from trioforge.checks.exchange import ExchangeRates
    from trioforge.checks.kits import Context
    from trioforge.checks.results import Results

    folder = Path(tempfile.mkdtemp())
    results_root = kits_fixture.make_results(
        folder / "results", kits_fixture.base_items(), {"pal-mnk-enc": [kits_fixture.row("tank", 4, {"WAIST": "Brawn Belt"})]}, rules_version=frozen.rules().version
    )
    rules = rules_module.load(Path(root) / "rules" / "rules.json")
    results = Results(results_root, rules=rules)
    context = Context(results, root, min_set_items=2)
    (kit,) = [k for k in results.kits("pal-mnk-enc") if k.role == "tank"]
    rates = ExchangeRates(context)
    buffset = rates.buffset(kit.trio, level)
    chosen = tuple(sorted(buff.id for buff in buffset.optional)[:6])  # (the first six optional buffs of the trio at the level: what the kit's shard would name)
    kit = dataclasses.replace(kit, level=level, buff_ids=chosen)
    return {"totals": digest(context.buff_totals(kit)), "optional-buffs": sorted(buff.id for buff in buffset.optional), "always-on": sorted(buff.id for buff in buffset.always_on)}


def benchmark(root):
    from trioforge import bench

    inputs = bench.Inputs.from_items([], root)
    return {"level": bench.level_of(inputs.tables), "spells": len(inputs.spells["spells"]), "spell_level": inputs.spells["level"]}


def precompute(root, catalog):
    from trioforge.data.jsonio import load_strict
    from trioforge.precompute import grid

    config, meta = grid.load_inputs(("PAL", "MNK", "BER"), catalog_path=catalog, tables_root=root, document=load_strict(catalog), procs=False)
    return {"level": config.level, "fingerprint": config.fingerprint, "spells": len(config.spells["spells"]), "rules_version": meta.rules_version}


def builder_options(root):
    """The builder options of a run on the rules of ``root``, and what its shards record of them: the builds the rule ``haste.wear_best`` holds (the live files hold the weapon builds, the frozen root none) and the build information (which names the
    option only when it is on)."""
    from trioforge import rules as rules_module
    from trioforge.precompute import grid

    rules = rules_module.load(Path(root) / "rules" / "rules.json")
    return {"options": sorted(grid.build_options(rules).wear_best_haste), "info": grid.build_info(rules)}


def entries(root, catalog) -> dict:
    from trioforge import rules as rules_module

    root = Path(root)
    level = rules_module.load(root / "rules" / "rules.json").get("level.current")
    out = service(root, catalog, level)
    out["brute-force-enumeration"] = brute_force(root, level)
    out["effects-judgment-and-plan"] = effects(root, catalog)
    out["trio-page-tables"] = page_tables(root, level)
    out["kit-check-buffs"] = kit_check(root, level)
    out["benchmark-inputs"] = benchmark(root)
    out["precompute-inputs"] = precompute(root, catalog)
    out["builder-options"] = builder_options(root)
    return digest({name: out[name] for name in ENTRIES})


if __name__ == "__main__":
    print(json.dumps(entries(sys.argv[1], sys.argv[2])))
