"""The parity cases of the backstab requirement (``fixtures/backstab/parity.json``): what Python's builder, pruning and brute force make of a pool when the kit must hold a piercing weapon, for the JavaScript ports to be held to.

Each case is an invented instance (a trio with a Rogue, weapons of every piercing label, some items for the classes that have no Rogue among them), one of the two words (``any``: a piercer in the main hand, the off hand or an
Any place; ``main``: a piercer in the main hand), and what Python made of it:

* ``model``: the model JSON the builder (``trioforge.solver.model.build_milp``, with ``BuildOptions.backstab``) makes: its row ``stab.any`` or ``stab.main`` is in it (for a truthful instance, the program of the level that won);
* ``F``: the exact value of the best kit that meets the requirement, by the brute force of ``trioforge.export.brute`` (it lists every legal kit and every legal buff set and values them with the exact evaluator, and shares no line with
  the builder), which the solver's own value agreed with while this file was made; ``free_F`` the exact best value with no requirement (the requirement costs ``free_F - F``);
* ``kept``: the idents of the pool after ``trioforge.solver.prune`` with the requirement, and ``compared`` the dimensions it compared (``STAB`` among them);
* a case with ``refused`` has no model: the pool has no piercer that a Rogue can use where the requirement counts one (the builder says so, and no legal kit meets it, as the brute force found).

The JavaScript tests (``tests-js/backstab.test.mjs``) build the same model and hold it to this one, to the last digit, solve it and hold the value to ``F``, prune the pool and hold it to ``kept``, and refuse the cases that Python
refused. ``constants`` holds the predicate and the places, which the JavaScript ones are held to.

The file is committed and a test (``test_backstab.py``) makes it again in memory and compares, so it cannot go stale; a change of the model shows as a difference until ``python pipeline/tests/backstab_fixture.py`` has written it
again. Every name here is invented (the instances are the invented ones of the brute-force family).
"""

from __future__ import annotations

import dataclasses
import json
import random
import sys
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
FIXTURE = REPO / "fixtures" / "backstab" / "parity.json"
if __name__ == "__main__":  # run as a script: the test helpers and the package are found beside it
    sys.path[:0] = [str(HERE), str(REPO / "pipeline")]

import frozen  # noqa: E402
from backstab_helpers import best_where, groups_of_kit, meets, piercerize, with_piercers  # noqa: E402
from trioforge.classes import CLASS_CODES  # noqa: E402
from trioforge.export import brute  # noqa: E402
from trioforge.export import browser, milp_json  # noqa: E402
from trioforge.export import fixture_cases as cases  # noqa: E402
from trioforge.model import weapons as wp  # noqa: E402
from trioforge.model.items import at_tier  # noqa: E402
from trioforge.solver.haste import solve_scenario  # noqa: E402
from trioforge.solver.model import BuildOptions, NoPiercerError, build_milp  # noqa: E402
from trioforge.solver.prune import prune_report  # noqa: E402
from trioforge.solver.solve import solve_canonical  # noqa: E402

__all__ = ["FIXTURE", "document", "text", "write"]

#: the setups of the plain instances, in turn (the bow and the truthful instances are drawn as the brute-force family draws them), and how many of each kind there are: each is the first instance of its seeds that the requirement
#: costs something in (the best kit with no requirement has no piercer where it counts one) for both words or for one, so that the cases hold the row at work and not only present
PLAIN = ("dw", "1h-shield", "2h", "stick", "dw", "stick", "1h-shield", "dw", "stick", "dw")
RANGED = 3
TRUTHFUL = 5
#: the instances with no model for a word: a pool of the two-hander setup (no main hand for a piercer, and a piercer of an Any place only for the other word) and a pool whose piercers no Rogue can use
REFUSED = ("2h", "norogue")
MODES = wp.BACKSTAB_MODES
TRIALS = 80


def _draw(kind: str, number: int, trial: int) -> brute.Instance:
    rng = random.Random(f"backstab:{kind}:{number}:{trial}")
    trio_index = (0, 4)[number % 2]
    if kind == "ranged":
        return with_piercers(rng, piercerize(rng, brute.ranged_instance(rng, trio_index=trio_index, truthful=number % 2 == 1)))
    if kind == "truthful":
        return with_piercers(rng, piercerize(rng, brute.truthful_instance(rng, trio_index=trio_index)))
    if kind == "refused":
        inst = with_piercers(rng, piercerize(rng, brute.random_instance(rng, trio_index=trio_index, setup="2h" if REFUSED[number] == "2h" else "dw", any_rule="explicit")))
        if REFUSED[number] == "norogue":  # every piercer is for the other classes of the trio
            items = [dataclasses.replace(item, classes=frozenset(CLASS_CODES) - {"ROG"}) if wp.PIERCING_SKILLS.count(item.weapon.skill if item.weapon else None) else item for item in inst.items]
            inst = dataclasses.replace(inst, items=items)
        return inst
    return with_piercers(rng, piercerize(rng, brute.random_instance(rng, trio_index=trio_index, setup=PLAIN[number], any_rule=rng.choice(("all", "explicit")), haste_buffs=number % 3 == 1)))


def _binds(inst: brute.Instance) -> tuple[bool, bool]:
    """Whether each word costs something here (False for a word with no kit that meets it)."""
    space = brute.Space(inst)
    free, _, _ = space.best()
    found = [best_where(space, mode) for mode in MODES]
    return tuple(want is not None and want < free for want in found)  # type: ignore[return-value]


def _instance(kind: str, number: int) -> brute.Instance:
    """The first instance of the kind's seeds that the requirement costs something in for both words (else for one): the instance itself for the refused ones."""
    if kind == "refused":
        return _draw(kind, number, 0)
    fallback = None
    for trial in range(TRIALS):
        inst = _draw(kind, number, trial)
        binds = _binds(inst)
        if all(binds):
            return inst
        if any(binds) and fallback is None:
            fallback = inst
    if fallback is None:
        raise AssertionError(f"no instance of {kind} {number} that the requirement costs something in")
    return fallback


def _case(kind: str, number: int, mode: str) -> dict:
    inst = _instance(kind, number)
    rules = brute.tables().rules
    weapon_pct = rules.get("tier.weapon_damage_pct")
    space = brute.Space(inst)
    free, _, _ = space.best()
    want = best_where(space, mode)
    options = BuildOptions(backstab=mode, **inst.options_kwargs())
    records = {item.key: brute.item_record(item) for item in inst.items}
    for item in inst.items:  # (each record reads back as the item the builder was given: the browser reads the records)
        assert at_tier(browser.item_to_catalog(records[item.key], browser.ITEM_DEFAULTS), 0, rules, weapon_pct=weapon_pct) == item, item.key
    entry: dict = {
        "id": f"stab-{kind}-{number:02d}-{mode}",
        "label": inst.label,
        "mode": mode,
        "free_F": browser.rat(free),
        "inputs": {
            "trio": list(inst.trio), "level": inst.level, "race": inst.race, "setup": inst.setup, "weapon_pct": weapon_pct, "profile": inst.profile.to_dict(),
            "buffset": cases.buffset_doc(inst.buffset), "procs": None,
        },
        "records": [records[key] for key in sorted(records)],
    }  # fmt: skip
    report = prune_report(inst.items, inst.profile, 0, inst.setup, inst.buffset, options)
    try:
        if inst.haste_assumed is None:  # a truthful instance: the weapon term is paid the haste each kit counts, and the program of the level that won is the case's
            found = solve_scenario(inst.profile, inst.items, inst.setup, inst.buffset, options)
            milp, solution, options = found.milp, found.solution, found.milp.options
        else:
            milp = build_milp(inst.profile, inst.items, inst.setup, inst.buffset, options)
            solution = solve_canonical(milp)
    except NoPiercerError as error:
        assert want is None, entry["id"]  # (no legal kit meets the requirement either)
        entry["refused"] = str(error)
        entry["pool"] = cases.idents(inst.items)
        entry["options"] = {**cases.options_json(options), "backstab": mode}
        return entry
    assert want is not None and solution.status == "optimal" and solution.breakdown is not None, entry["id"]
    value = solution.breakdown.F
    assert abs(float(value - want)) <= 1e-9 * max(1.0, abs(float(want))), (entry["id"], float(value), float(want))  # (the solver's value is the brute force's)
    assert meets(groups_of_kit(solution.kit), mode), entry["id"]
    entry.update(
        {
            "pool": cases.idents(inst.items),
            "options": {**cases.options_json(options), "backstab": mode},
            "kept": cases.idents(report.kept),
            "compared": list(report.compared),
            "model": json.loads(milp_json.to_json(milp)),
            "F": browser.rat(want),
            "haste": None if inst.haste_assumed is not None else {"level": milp.haste_assumed},
            "kit": cases.kit_json(solution.kit),
            "buffs": sorted(solution.buffs),
        }
    )
    assert isinstance(want, Fraction)
    return entry


def _cases() -> list[dict]:
    plain = [("plain", n) for n in range(len(PLAIN))]
    ranged = [("ranged", n) for n in range(RANGED)]
    truthful = [("truthful", n) for n in range(TRUTHFUL)]
    refused = [("refused", n) for n in range(len(REFUSED))]
    return [_case(kind, number, mode) for kind, number in (*plain, *ranged, *truthful, *refused) for mode in MODES]


def document(root=frozen.ROOT) -> dict:
    """The whole file, as the data it holds. The instances are made from the rules and client tables of ``root``: the frozen level-50 world, which the committed file was made in."""
    with brute.tables_root(root):
        return {
            "format": 1,
            "constants": {
                "skills": list(wp.PIERCING_SKILLS), "class": wp.BACKSTAB_CLASS, "modes": list(wp.BACKSTAB_MODES),
                "groups": {mode: list(wp.backstab_groups(mode)) for mode in wp.BACKSTAB_MODES},
            },  # fmt: skip
            "cases": _cases(),
        }


def text() -> str:
    """The file as it is written: one line of compact JSON for each case, so that a difference shows by case in a diff."""
    doc = document()
    head = json.dumps({key: value for key, value in doc.items() if key != "cases"}, separators=(",", ":"))[:-1]
    lines = [json.dumps(entry, separators=(",", ":")) for entry in doc["cases"]]
    return head + ',"cases":[\n' + ",\n".join(lines) + "\n]}\n"


def write() -> None:
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(text(), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    write()
    print(f"wrote {FIXTURE}")
