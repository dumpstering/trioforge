"""The parity cases of the stat cap with reincarnations (``fixtures/reincarnation/parity.json``): what Python's builder and evaluator make of a
profile that has reincarnated, for the JavaScript ports to be held to.

The existing parity fixtures (``fixtures/parity/``) are all for a character that has not reincarnated, and stay as they are. This file borrows the
inputs of some of their brute-force instances (the profile, the records, the buff set, the pool and the options of the first solve) by name,
raises the naked stats by ``shift`` (an instance's own stats stay under 510 for the most part, and the cap is the point), and says, for each count of
reincarnations:

* ``model``: the model JSON the builder (``trioforge.solver.model.build_milp``) makes for the profile with that count,
* ``F``, ``kit``, ``buffs``, ``haste_assumed`` and ``breakdown``: the exact value, the kit and the buffs of the model's optimum and the exact breakdown
  of that kit under the evaluator (every number a reduced ``"p/q"`` text, as the other fixtures write it).

The JavaScript tests (``tests-js/reincarnation.test.mjs``) build the same model and hold it to this one, solve it and hold the value to ``F``, and value
the kit and hold the breakdown to this one. ``constants`` holds the three numbers of the rule, which the JavaScript evaluator's own are held to.

The file is committed and a test (``test_reincarnation.py``) makes it again in memory and compares, so it cannot go stale; a change of the model shows as
a difference until ``python pipeline/tests/reincarnation_fixture.py`` has written it again. Every name here is invented (the instances are the invented
ones of the brute-force family).
"""

from __future__ import annotations

import json
import sys
import types
from dataclasses import fields
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
FIXTURE = REPO / "fixtures" / "reincarnation" / "parity.json"
if __name__ == "__main__":  # run as a script: the test helpers and the package are found beside it
    sys.path[:0] = [str(HERE), str(REPO / "pipeline")]

from solver_helpers import kit_from_groups  # noqa: E402
from trioforge.export import fixture_cases as cases  # noqa: E402
from trioforge.export import fixtures as exporter  # noqa: E402
from trioforge.export import milp_json  # noqa: E402
from trioforge.model import formulas as fm  # noqa: E402
from trioforge.model import reincarnation  # noqa: E402
from trioforge.model.profile import Profile  # noqa: E402
from trioforge.solver._highs import solve_milp  # noqa: E402
from trioforge.solver.model import build_milp  # noqa: E402

__all__ = ["FIXTURE", "document", "text", "with_reincarnations", "write"]

BRUTE = REPO / "fixtures" / "parity" / "brute"
#: (instance, shift of the naked stats, counts of reincarnations). The first three are instances whose best kit is past 510 as they are; the others are
#: made to be, by 300 to 600 points of naked stats (the cap of 16 reincarnations is 670). Each count is checked (below) to put a stat of the model's best kit past the
#: raised cap, so that the soft part is what is held.
CASES = (
    ("brute-026", 0, (1,)),
    ("brute-036", 0, (1,)),
    ("brute-1000", 0, (1,)),
    ("brute-036", 300, (16,)),
    ("brute-000", 380, (1, 3)),
    ("brute-001", 380, (1, 3)),
    ("brute-004", 380, (1, 3)),
    ("brute-005", 380, (1,)),
    ("brute-008", 380, (1,)),
    ("brute-012", 380, (1, 3)),
    ("brute-014", 380, (1,)),
    ("brute-000", 600, (16,)),
    ("brute-004", 600, (16,)),
    ("brute-012", 600, (16,)),
)


def with_reincarnations(profile: Profile, count: int) -> types.SimpleNamespace:
    """A profile of the bundle with a count of reincarnations: every field of it, and the count (the profile of the bundle has none, since the precomputed answers are for no reincarnation)."""
    return types.SimpleNamespace(**{item.name: getattr(profile, item.name) for item in fields(Profile)}, reincarnations=count)


def _case(name: str, shift: int, counts: tuple[int, ...]) -> list[dict]:
    case = json.loads((BRUTE / f"{name}.json").read_text(encoding="utf-8"))
    inputs = case["inputs"]
    assert inputs.get("procs") is None and len(case["solves"]) == 1
    items = exporter.load_items(case)
    solve = case["solves"][0]
    options = cases.options_from_json(solve["options"])
    pool = [items[ident] for ident in solve["pool"]]
    buffset = cases.buffset_from_doc(inputs["buffset"])
    document = json.loads(json.dumps(inputs["profile"]))
    document["naked"] = {stat: value + shift for stat, value in document["naked"].items()}
    profile = Profile.from_dict(document)
    entries = []
    for count in counts:
        raised = with_reincarnations(profile, count)
        milp = build_milp(raised, pool, inputs["setup"], buffset, options)
        result = solve_milp(milp)
        assert result.status == "optimal", (name, count, result.status)
        decoded = milp.decode(result.x)
        kit = kit_from_groups(decoded.groups)
        breakdown = fm.evaluate(
            raised, kit, cases.eval_totals_for(buffset, decoded.buffs), setup=inputs["setup"], haste_assumed=milp.haste_assumed
        )
        assert abs(milp.const + result.objective - float(breakdown.F)) <= 1e-9 * max(1.0, abs(float(breakdown.F))), (name, count)  # (the model's value of its kit is the exact one)
        cap = fm.stat_cap_at(count)
        assert any(total > cap for total in breakdown.totals["attributes"].values()), (name, shift, count)  # (a stat is past the raised cap: the soft part is held)
        entries.append(
            {
                "case": name,
                "shift": shift,
                "reincarnations": count,
                "model": json.loads(milp_json.to_json(milp)),
                "F": cases.exact_json(breakdown.F),
                "kit": cases.kit_json(kit),
                "buffs": sorted(decoded.buffs),
                "haste_assumed": milp.haste_assumed,
                "breakdown": cases.breakdown_json(breakdown),
            }
        )
    return entries


def document() -> dict:
    """The whole file, as the data it holds."""
    return {
        "format": 1,
        "constants": {
            "base_cap": fm.STAT_CAP,
            "cap_per_reincarnation": reincarnation.CAP_PER_REINCARNATION,
            "cap_limit": reincarnation.CAP_LIMIT,
            "past_cap_share": cases.exact_json(reincarnation.PAST_CAP_SHARE),
            "most_on_the_page": reincarnation.MOST_ON_THE_PAGE,
        },
        "cases": [entry for name, shift, counts in CASES for entry in _case(name, shift, counts)],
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
