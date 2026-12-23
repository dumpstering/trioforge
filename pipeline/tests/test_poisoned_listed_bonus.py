"""A net by behaviour for the listed damage bonus: at every entry point that values or chooses a kit, a catalog whose listed bonuses are all poisoned gives what the clean catalog gives.

The rules of the live document do not count a damage bonus that an item page lists (``weapons.listed_bonus``, false): the bonus of a main hand is the formula of the level, the weapon's damage at its tier and its
delay. The scan of ``test_listed_bonus.py`` reads the package for the places that name the number; this test goes the other way and does not read the code at all. It takes a copy of the live catalog in which the
listed bonus of EVERY weapon is :data:`POISON` (an absurd number), the 70 weapons that list one and the 1,629 that list none alike, and asks each entry point the same question of the clean catalog and of the poisoned one.
Under the live rules the two answers must be the same; under the frozen rules (a document in which a listed bonus counts) the same poison must change the answer at every entry point, which shows that the poison
reaches the code and that a test that finds nothing is not a test that looks at nothing.

The entry points covered: the item vectors (``at_tier``), a chunk of the precompute solved through the production path with the pruning on (:func:`trioforge.precompute.grid.solve_chunk`, which also solves one race
again without the pruning and holds the solver's value to the evaluator's), both evaluators on a given kit (the exact evaluator, and the solver's coefficient of each hand), the service's value answer and its best-kit
answer, an Upgrade session with a short gear list, the bundle's item table and the files of the bundle command (the number is nowhere in their bytes), and an item page (nowhere in its text). Not covered, with the reason, in
:data:`NOT_COVERED`.
"""

from __future__ import annotations

import copy
import dataclasses
import json
from types import SimpleNamespace

import pytest

import frozen
import levels
from trioforge import rules as rules_module
from trioforge.data.jsonio import load_strict
from trioforge.export import browser
from trioforge.model import formulas as fm
from trioforge.model import tables as tables_module
from trioforge.model import weapons
from trioforge.model.items import at_tier
from trioforge.precompute import grid
from trioforge.service.engine import Engine, Settings
from trioforge.site import content, view

#: the number every weapon of the poisoned catalog lists as its damage bonus: one that no honest bonus is, and that is nowhere in the bytes of the clean outputs (checked below)
POISON = 9999
#: the ways a page or a file may write it: plain, and with the thousands separator of the pages (fmt_int)
FORMS = (str(POISON), f"{POISON:,}")
TRIO = ("PAL", "MNK", "BER")
SLUG = "pal-mnk-ber"
VIEW = {"race": "OGR", "buffs": "own", "evidence": "wiki"}
TIER = 4
#: the entry points the net does not reach, each with its reason
NOT_COVERED = {
    "the benchmark (bench.py)": "its item vectors are at_tier's and its solves are the production solve, both covered above (the vectors, the chunk): it reads no bonus of its own and was not run here, as it only times",
    "the kit checks (checks/)": "they value a kit of a results folder by the item table of that folder (covered: the table carries no number the rules do not count) and by the exact evaluator (covered)",
    "the fixture generators and the brute-force enumeration (export/)": "they make invented weapons of their own and no catalog is read (named in test_listed_bonus.py)",
    "the browser's own copy of the engine (site/ scripts)": "it is JavaScript and reads the bundle's item table, which holds no poisoned number under the live rules (covered); the vitest suite holds it to the Python engine",
    "the robustness seals and flip notes (precompute/seals.py, solver/robust.py)": (
        "they solve again with other weights and report a kit that flips; the items they solve with are the vectors of at_tier (the context's, made from the catalog under the rules), whose bonus is counted_bonus, "
        "and no line of either names a bonus, makes a weapon vector or reads a weapon mapping (test_the_entry_points_that_the_net_does_not_run_reach_the_bonus_through_at_tier_only)"
    ),
    "the release build (precompute/release.py)": "it runs the chunks of the precompute (covered: the chunk) and the checks over their files, and writes the files; it makes no vector and names no bonus (same test)",
    "the named-case checks (checks/named.py)": "they value the kits of a results folder through the kit checks' context, the exact evaluator over the item table's vectors (at_tier, covered by the table); the file names no bonus (same test)",
    "the exchange rates (checks/exchange.py)": "a rate is the exact evaluator's difference between two valuations of the same kit, over the vectors the context holds (at_tier): the file names no bonus and makes no vector (same test)",
    "the effects layer (effects/)": "it scores the effects of items (procs, clicks, worn spells) from the catalog's effect records and the client's spell text; it values no weapon damage index and names no bonus (same test)",
}
#: the files behind the entries just above: each is held to read no weapon's bonus (it reaches it through at_tier and counted_bonus only, in the vectors it is given)
NOT_COVERED_FILES = {
    "the robustness seals and flip notes (precompute/seals.py, solver/robust.py)": ("precompute/seals.py", "solver/robust.py"),
    "the release build (precompute/release.py)": ("precompute/release.py",),
    "the named-case checks (checks/named.py)": ("checks/named.py",),
    "the exchange rates (checks/exchange.py)": ("checks/exchange.py",),
    "the effects layer (effects/)": ("effects/",),
}


# ---- the catalogs and the worlds ---------------------------------------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def catalogs(tmp_path_factory):
    """The live catalog and a copy of it in which every weapon lists a bonus of :data:`POISON`, as documents and as files; and the same two of the frozen world's catalog (``frozen-clean``, ``frozen-poison``), which the frozen
    world is asked with: the live catalog names effects that the frozen world's spell file was not derived for."""
    folder = tmp_path_factory.mktemp("poison")
    made = {}
    for prefix, source in (("", frozen.REPO / "derived" / "catalog.json"), ("frozen-", frozen.CATALOG)):
        clean = load_strict(source)
        poison = copy.deepcopy(clean)
        for item in poison["items"]:
            if item.get("weapon"):
                item["weapon"]["bonus"] = POISON
        for name, document in (("clean", clean), ("poison", poison)):
            path = folder / f"{prefix}{name}.json"
            path.write_text(json.dumps(document), encoding="utf-8")
            made[prefix + name] = SimpleNamespace(document=document, path=path, weapons=[item for item in document["items"] if item.get("weapon")])
    assert len(made["clean"].weapons) == 1714 and sum(1 for item in made["clean"].weapons if item["weapon"].get("bonus")) == 93  # (the real catalog: 93 list a bonus, the rest list none; 1705 and 91 until the wiki pull of 2026-12-19)
    assert all(item["weapon"]["bonus"] == POISON for item in made["poison"].weapons)
    assert len(made["frozen-clean"].weapons) == 1673 and sum(1 for item in made["frozen-clean"].weapons if item["weapon"].get("bonus")) == 61  # (the frozen catalog: 61 list a bonus)
    assert all(item["weapon"]["bonus"] == POISON for item in made["frozen-poison"].weapons)
    return made


@pytest.fixture(scope="module")
def worlds(root55):
    live_rules = root55 / "rules" / "rules.json"
    return {
        "live": SimpleNamespace(name="live", root=root55, rules=rules_module.load(live_rules), book=content.load_rulebook(live_rules), level=55),
        "frozen": SimpleNamespace(name="frozen", root=frozen.ROOT, rules=frozen.rules(), book=frozen.rulebook(), level=50),
    }


class Net:
    """The entry points, each asked of a world and a catalog (``"clean"`` or ``"poison"``); an answer is made once and kept."""

    def __init__(self, worlds, catalogs, tmp_path_factory):
        self.worlds, self.catalogs, self.tmp = worlds, catalogs, tmp_path_factory
        self.kept: dict[tuple, object] = {}
        self.tables = {name: tables_module.load(world.root) for name, world in worlds.items()}

    def ask(self, entry, world, which):
        key = (entry, world, which)
        if key not in self.kept:
            self.kept[key] = getattr(self, "entry_" + entry)(self.worlds[world], self.of(world, which))
        return self.kept[key]

    def of(self, world, which):
        """The catalog a world is asked with: the live one for the live world, the frozen world's own for the frozen one."""
        return self.catalogs[which if world == "live" else f"frozen-{which}"]

    # -- the item vectors ------------------------------------------------------------------------------------------------------------------------------

    def entry_vectors(self, world, catalog):
        return [(item["key"], tier, at_tier(item, tier, world.rules).weapon) for item in catalog.weapons for tier in (0, TIER, 10)]

    # -- a chunk of the precompute, solved with the pruning on -------------------------------------------------------------------------------------------

    def context(self, world, catalog):
        tables = self.tables[world.name]
        config, _ = grid.load_inputs(TRIO, catalog_path=catalog.path, tables_root=world.root, procs=True, tables=tables)
        return config, grid.Context(config, tables=tables)

    def keys_of(self, world, config, ctx):
        pool = {"wiki": grid.setup_pool(config, ctx.rules, "wiki")}
        plan = grid.scenarios(TRIO, self.tables[world.name], ctx.rules, races=[VIEW["race"]], tiers=[TIER], evidence=["wiki"], buffs=["own"], items=pool)
        keys = [grid.chunk_key(scenario) for scenario in plan]
        wanted = [("tank", "1h-shield"), ("tank", "2h"), ("tank", "dw"), ("melee", "dw")]  # (a trio and four builds that swing a weapon: the three setups of a main hand)
        return [next(key for key in keys if (key.role, key.setup) == pair) for pair in wanted]

    def entry_chunks(self, world, catalog):
        config, ctx = self.context(world, catalog)
        found = []
        for key in self.keys_of(world, config, ctx):
            document = grid.solve_chunk(ctx, key, [VIEW["race"]])  # (the pruning on, and the unpruned audit of the race: it refuses a value the evaluator does not give)
            found.append((document["key"], document["pool"], document["pruned"], document["audit"], document["rows"]))
        return found

    # -- both evaluators on a given kit --------------------------------------------------------------------------------------------------------------

    def entry_evaluators(self, world, catalog):
        """The kits the clean catalog's chunks chose, valued by the exact evaluator and by the solver's coefficient of each hand, with the items made from this catalog."""
        config, ctx = self.context(world, self.of(world.name, "clean"))
        index = {item["key"]: item for item in catalog.document["items"]}
        found = []
        for document in self.ask("chunks", world.name, "clean"):
            key = grid.ChunkKey(**document[0])
            row = document[4][0]
            kit = [None if name is None else at_tier(index[name], key.tier, world.rules) for name in row["kit"]]
            profile = ctx.profile(VIEW["race"], key.role, key.buffs, key.evidence)
            total = fm.evaluate(profile.eval_profile, kit, None, setup=key.setup, haste_assumed=row["haste"])
            solver = [
                weapons.damage_index_exact(item, place.lower(), key.setup, row["haste"], dw_factor=profile.dw_factor, ranged_factor=profile.ranged_factor, level=profile.level)
                for place, item in zip(("PRIMARY", "SECONDARY"), kit[-2:])
                if item is not None
            ]
            found.append((key.role, key.setup, total.F, dict(total.parts), solver))
        return found

    # -- the service ---------------------------------------------------------------------------------------------------------------------------------

    def engine(self, world, catalog):
        return Engine(Settings(tables_root=str(world.root), catalog_path=str(catalog.path)))

    def request(self, world, **more):
        return {"trio": SLUG, "level": world.level, "race": VIEW["race"], "role": "tank", "setup": "dw", "tier": TIER, "evidence": VIEW["evidence"], "buffs": VIEW["buffs"], **more}

    def entry_service_best(self, world, catalog):
        answer = self.engine(world, catalog).best_kit(self.request(world))
        return {name: answer[name] for name in ("status", "value", "kit", "totals", "buffs", "setup") if name in answer}

    def entry_service_value(self, world, catalog):
        """The value of the kit that the clean catalog's best-kit answer is, asked of the engine of this catalog."""
        kit = self.ask("service_best", world.name, "clean")["kit"]
        view_part = {name: value for name, value in self.request(world).items() if name not in ("setup", "tier")}
        answer = self.engine(world, catalog).kit({"want": "value", **view_part, "kit": kit})
        return {name: value for name, value in answer.items() if name not in ("versions", "elapsed_ms")}

    def entry_upgrade(self, world, catalog):
        """An Upgrade session with a short gear list: six of the items of the clean best kit, a farm path of two steps."""
        worn = [name for name in self.ask("service_best", world.name, "clean")["kit"] if name is not None][:6]
        document = {
            "mode": "farm-path", "trio": SLUG, "level": world.level, "scenario": {**VIEW, "role": "tank", "setup": "dw"}, "owned": [[name, worn.count(name)] for name in dict.fromkeys(worn)],  # (a kit may wear one item in two places: an ident is listed once, with its count)
            "tier_mode": {"mode": "ready4"}, "steps": 2,
        }
        return [{name: value for name, value in part.items() if name not in ("versions", "elapsed_ms")} for part in self.engine(world, catalog).upgrade(document)]

    # -- the bundle and the pages ----------------------------------------------------------------------------------------------------------------------

    def entry_item_table(self, world, catalog):
        return json.dumps(browser.items(catalog.weapons, world.rules), sort_keys=True)

    def entry_bundle_files(self, world, catalog):
        out = self.tmp.mktemp(f"bundle-{world.name}")
        assert browser.main(["--root", str(world.root), "--catalog", str(catalog.path), "--trio", SLUG, "--out", str(out)]) == 0
        files = sorted(path for path in out.rglob("*") if path.is_file())
        assert files
        return {path.relative_to(out).as_posix(): path.read_bytes().decode("utf-8") for path in files}

    def entry_item_pages(self, world, catalog):
        table = browser.items(catalog.weapons, world.rules)
        pages = []
        for record in table["items"]:
            if record["evidence"]["level"] not in view.PAGE_LEVELS or not record.get("weapon"):
                continue  # (a weapon that lists no damage is taken in too: it is the one weapon that lists a bonus and no damage, and its page is made like the others')
            page = view.item_page(record, defaults=table["defaults"], rules=world.rules, book=world.book, wiki=("A wiki page", 1) if view.has_wiki_page(record) else None)
            pages.append(json.dumps(dataclasses.asdict(page), default=str, sort_keys=True))
        assert len(pages) > 100
        return pages

    def entry_page_of_the_weapon_with_no_damage(self, world, catalog):
        """The page of the one weapon of the catalog that lists a bonus and no damage (found by what it is, in the clean catalog): whether it has a weapon table, and its text."""
        key = no_damage_weapon(self.catalogs["clean"])["key"]
        table = browser.items([item for item in catalog.document["items"] if item["key"] == key], world.rules)
        (record,) = table["items"]
        page = view.item_page(record, defaults=table["defaults"], rules=world.rules, book=world.book, wiki=("A wiki page", 1) if view.has_wiki_page(record) else None)
        return {"weapon_table": page.weapon, "text": json.dumps(dataclasses.asdict(page), default=str, sort_keys=True)}


def no_damage_weapon(catalog):
    """The one weapon of a catalog that lists a bonus and lists no damage."""
    found = [item for item in catalog.weapons if item["weapon"].get("bonus") and item["weapon"].get("dmg") is None]
    assert len(found) == 1, [item["key"] for item in found]
    return found[0]


@pytest.fixture(scope="module")
def net(worlds, catalogs, tmp_path_factory):
    return Net(worlds, catalogs, tmp_path_factory)


NUMBERS = ("vectors", "chunks", "evaluators", "service_best", "service_value", "upgrade")
TEXTS = ("item_table", "bundle_files", "item_pages")


def text_of(answer):
    return json.dumps(answer, sort_keys=True, default=str)


def shows_the_poison(answer):
    return any(form in text_of(answer) for form in FORMS)


def first_difference(one, other, where=""):
    """Where two answers first differ, in a few words (the empty text when they are equal): a failure of this test must not hand megabytes of text to the diff of the test runner."""
    if type(one) is not type(other):
        return f"{where or 'the answer'}: a {type(one).__name__} against a {type(other).__name__}"
    if isinstance(one, dict):
        for key in sorted(set(one) | set(other), key=str):
            if key not in one or key not in other:
                return f"{where}/{key}: on one side only"
            found = first_difference(one[key], other[key], f"{where}/{key}")
            if found:
                return found
        return ""
    if isinstance(one, (list, tuple)):
        if len(one) != len(other):
            return f"{where or 'the answer'}: {len(one)} entries against {len(other)}"
        for number, (a, b) in enumerate(zip(one, other, strict=True)):
            found = first_difference(a, b, f"{where}[{number}]")
            if found:
                return found
        return ""
    if one == other:
        return ""
    if isinstance(one, str):
        at = next(index for index, (a, b) in enumerate(zip(one, other, strict=False)) if a != b) if any(a != b for a, b in zip(one, other, strict=False)) else min(len(one), len(other))
        return f"{where or 'the text'}: the texts differ at character {at}: {one[max(0, at - 40):at + 40]!r} against {other[max(0, at - 40):at + 40]!r}"
    return f"{where or 'the answer'}: {str(one)[:80]} against {str(other)[:80]}"


# ---- under the live rules the poison changes nothing -------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("entry", [*NUMBERS, *TEXTS])
def test_under_the_live_rules_a_catalog_with_every_listed_bonus_poisoned_gives_what_the_clean_catalog_gives(net, entry):
    clean, poisoned = net.ask(entry, "live", "clean"), net.ask(entry, "live", "poison")
    problem = first_difference(clean, poisoned)
    assert not problem, f"{entry}: the poisoned catalog gave another answer: {problem}"
    if entry in TEXTS:
        shown = shows_the_poison(clean) or shows_the_poison(poisoned)
        assert not shown, f"{entry}: the number, written either way, is in the bytes (or in the clean bytes by chance)"


# ---- under the frozen rules the same poison does change it: the control ------------------------------------------------------------------------------


@pytest.mark.parametrize("entry", [*NUMBERS, *TEXTS])
def test_under_the_frozen_rules_the_same_poison_changes_the_answer_at_each_entry_point(net, entry):
    clean, poisoned = net.ask(entry, "frozen", "clean"), net.ask(entry, "frozen", "poison")
    changed = bool(first_difference(clean, poisoned))
    assert changed, f"{entry}: the poison did not reach the code under the frozen rules"
    if entry in TEXTS:
        reaches, by_chance = shows_the_poison(poisoned), shows_the_poison(clean)
        assert reaches and not by_chance, entry


@pytest.mark.parametrize("world", ["live", "frozen"])
def test_the_page_of_the_weapon_that_lists_a_bonus_and_no_damage_shows_no_weapon_table_and_the_poison_does_not_reach_it(net, catalogs, world):
    """The weapon is in the pages the net compares (:meth:`Net.entry_item_pages` takes every weapon). It has no damage, so under either document nothing of it is scored and its page has no weapon table: the listed number (10, or the poison) is nowhere in the page."""
    weapon = no_damage_weapon(catalogs["clean"])
    assert weapon["weapon"]["bonus"] == 10 and weapon["weapon"]["dmg"] is None and no_damage_weapon(catalogs["poison"])["weapon"]["bonus"] == POISON
    clean, poisoned = net.ask("page_of_the_weapon_with_no_damage", world, "clean"), net.ask("page_of_the_weapon_with_no_damage", world, "poison")
    assert clean["weapon_table"] is None and poisoned["weapon_table"] is None
    assert clean["text"] == poisoned["text"]  # (under the live rules the same, as for every weapon; and under the frozen rules too: the bonus of a weapon with no damage is nowhere)
    assert not shows_the_poison(poisoned["text"]) and '"bonus": 10' not in clean["text"]


@pytest.mark.parametrize("which", ["clean", "poison"])
@pytest.mark.parametrize("world", ["live", "frozen"])
def test_the_pages_the_net_compares_include_the_page_of_the_weapon_that_lists_a_bonus_and_no_damage(net, world, which):
    """Taking that weapon in is what the net does (:meth:`Net.entry_item_pages` leaves out only a record with no weapon): the page of it, made as the page of one weapon, is one of the pages that the net compares under each document and each catalog. A skip of
    the weapons with no damage, which the net had, leaves it out and this fails."""
    alone = net.ask("page_of_the_weapon_with_no_damage", world, which)["text"]
    assert alone in net.ask("item_pages", world, which)


def test_the_net_has_its_entry_points_and_the_ones_it_does_not_reach_say_why():
    assert len(NUMBERS) + len(TEXTS) == 9 and all(reason.strip() for reason in NOT_COVERED.values())
    assert set(NOT_COVERED_FILES) <= set(NOT_COVERED) and len(NOT_COVERED) == 9


def test_the_entry_points_that_the_net_does_not_run_reach_the_bonus_through_at_tier_only():
    """Each entry point of :data:`NOT_COVERED_FILES` is held to read no weapon's bonus itself: no line of its files names a bonus, makes a weapon vector (under any name), replaces the bonus of one or unpacks a weapon mapping. What reaches such an entry point is
    the vectors of ``at_tier``, whose bonus is ``counted_bonus`` of the page's number under the rules (the scans of ``test_listed_bonus.py`` hold the rest of the package to the same)."""
    from test_listed_bonus import named_sites, weapon_bonus_replacements, weapon_mapping_unpacks, weapon_vec_sites

    scans = {"names a bonus": named_sites(), "makes a weapon vector": weapon_vec_sites(), "unpacks a weapon mapping": weapon_mapping_unpacks(), "replaces a bonus": weapon_bonus_replacements()}
    from test_listed_bonus import PACKAGE

    for entry, paths in NOT_COVERED_FILES.items():
        for path in paths:
            assert (PACKAGE / path).exists(), (entry, path)
            for what, found in scans.items():
                inside = sorted(place for place in found if place[0] == path or (path.endswith("/") and place[0].startswith(path)))
                assert not inside, f"{entry}: {path} {what}: {inside}"
