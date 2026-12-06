"""The rule ``haste.wear_best`` in the farm path of Upgrade: the look for an earlier equal addition is held to the bar of the step's program, and what "a step that changes nothing" means.

A step of the path is the best single addition. Where two additions are worth exactly the same, the step is the first by ``(key, tier)``, and a look for it solves the step's program again with only the candidates that come before on offer (the others
held at none). With the rule each program has a bar, the highest worn haste H* that any of its feasible kits counts; a program with fewer candidates on offer has a lower H* of its own, so a look that worked out its own would look for kits that are not kits
of the step's program. Every case here is made by hand (its pool, its weights, its owned items) and says its answer as literals with the arithmetic in a comment. The build is the Melee build with the rule on (the profile of the solve says which build
it is), weights HP 1 (and HASTE 3 where a case says so), the cap 85 and no buffs: the value of a kit above the naked character's is the HP of its items plus the weight of haste times the worn haste it counts.
"""

from __future__ import annotations

import ast
import inspect
from fractions import Fraction as F
from pathlib import Path
from types import SimpleNamespace

import pytest

import haste_bar_helpers as hb
from solver_helpers import make_buff, make_buffset, make_item
from trioforge import upgrade as UP
from trioforge.solver import haste as haste_module
from trioforge.solver.haste import solve_scenario

PACKAGE = Path(__file__).resolve().parents[1] / "trioforge"
OPTIONS = hb.ON


def build(**weights):
    return hb.Build(hb.profile(weights=weights), "melee")


def ring(key, hp, tier=0):
    return make_item(key, {"FINGER"}, stats={"HP": hp}, tier=tier)


def path(prof, owned, candidates, *, canonical, steps=4, options=OPTIONS):
    """``(steps, reason)`` of the farm path."""
    found = []
    generator = UP.farm_steps(prof, owned, candidates, "stick", None, steps, options, canonical=canonical)
    while True:
        try:
            found.append(next(generator))
        except StopIteration as stop:
            return found, stop.value


@pytest.fixture
def looks(monkeypatch):
    """The solves of the look for an earlier equal addition: ``(given_bar, kit keys or None, status)`` of each."""
    seen = []
    real = UP._look_scenario

    def spy(*args, **kwargs):
        found = real(*args, **kwargs)
        seen.append((kwargs.get("given_bar"), None if found.solution.kit is None else sorted(i.key for i in found.solution.kit if i is not None), found.solution.status))
        return found

    monkeypatch.setattr(UP, "_look_scenario", spy)
    return seen


# ---- a step that brings the haste item and gains nothing ----------------------------------------------------------------------------------------------------------------


def haste_item(key="zzbelt"):
    return make_item(key, {"WAIST"}, haste=51, stats={"STR": 5})  # (the haste is worth nothing under weights of zero on haste and damage, and a strength nothing scores adds nothing: the key sorts last)


def case_cloak():
    # Owned: a ring of 100 HP, no haste item. Weights: HP 1 only, so haste and damage are worth nothing. Candidates: zzbelt (waist, haste 51, nothing scored) and aacloak (back, haste 41, nothing scored: it survives the pruning
    # because the rule compares the haste of an item, and it fits a place the belt does not). The program of step 1 has H* = 51, so the kit must wear zzbelt: its value is the ring's, 100 above the naked character's, a gain of exactly 0,
    # and the step is the belt (the kit before counts no haste, so it is no kit of this program). A look that worked out its own bar would solve a program whose only candidate is aacloak, with H* = 41: its best kit
    # (ring + cloak) is worth exactly the same, and adds the cloak, which counts 41 < 51: not a kit of the step's program.
    return build(HP=1), {ring("own", 100): 1}, [make_item("aacloak", {"BACK"}, haste=41), haste_item()]


def case_upgrade():
    # Owned: a ring of 100 HP and a ring "aaa" at +0 of 10 HP. Candidates: zzbelt (haste 51), and "aaa" at +4 of 10 HP, an upgrade of the owned ring (it survives the pruning: nothing replaces an upgrade). Weights: HP 1 only. Step 1 is the belt,
    # gain exactly 0 (H* = 51: the kit holds the ring and the belt and adds nothing else). A look with a bar of its own (H* = 0: the belt is held at none) has the best kit ring + aaa at +0, worth exactly the same, which adds nothing: a
    # RuntimeError ("acquires 0 items, not one"), or, when its kit wears the upgrade, a step whose kit counts no haste.
    return build(HP=1), {ring("own", 100): 1, ring("aaa", 10): 1}, [ring("aaa", 10, tier=4), haste_item()]


@pytest.mark.parametrize("canonical", [False, True], ids=["plain", "canonical"])
@pytest.mark.parametrize("case", [case_cloak, case_upgrade], ids=lambda make: make.__name__)
def test_a_step_that_brings_the_haste_item_with_a_gain_of_zero_is_the_haste_item_and_the_path_goes_on_without_error(case, canonical, looks):
    prof, owned, candidates = case()
    steps, reason = path(prof, owned, candidates, canonical=canonical)
    start = UP.equip_now(prof, owned, "stick", None, OPTIONS, canonical=canonical)
    assert [(s.index, s.item.key, s.kind, s.gain, s.haste_assumed) for s in steps] == [(1, "zzbelt", "new", 0, 51)]
    assert steps[0].F == start.breakdown.F and steps[0].solution.breakdown.totals["haste"]["worn_counted"] == 51  # the kit of the step wears the belt: it is a kit of the program of the step
    assert hb.delta(prof, steps[0].solution) == {"case_cloak": 100, "case_upgrade": 110}[case.__name__]  # (the value above the naked character's: the ring of 100 HP, and the ring of 10 HP too in the second case; the belt adds nothing a weight scores)
    assert reason == "no-gain"  # (then nothing adds value, and the kit before meets the bar of every program that is left)


def test_the_look_of_a_step_is_held_to_the_bar_of_the_step_not_to_the_bar_of_its_own(looks):
    prof, owned, candidates = case_cloak()
    path(prof, owned, candidates, canonical=False)
    assert looks == [(51, None, "infeasible")]  # (the only earlier candidate counts 41: no kit of the program of the step has it, and the look has found nothing)


# ---- two additions of equal value ------------------------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("canonical", [False, True], ids=["plain", "canonical"])
def test_of_two_additions_of_haste_51_and_equal_value_the_step_is_the_first_by_key_and_the_look_works_under_the_rule(canonical, looks):
    # Weights HP 1 and HASTE 3. Owned: the belt "abelt" at +0 (waist, haste 51, 0 HP): it counts 51, so Equip now meets every bar. Candidates: "abelt" at +4 (an upgrade of it: waist, haste 51, 10 HP) and "zzbelt" (back, haste 51, 10 HP, new).
    # Both additions are worth exactly 10 more (the haste is the belt's 51 either way), the bar of the program is 51 and both kits meet it. The first by key is abelt@4. With the plain solve the solver gives zzbelt, so the look runs
    # (held to the bar 51) and finds abelt@4; the canonical solve gives abelt@4 at once.
    prof = build(HP=1, HASTE=3)
    owned = {make_item("abelt", {"WAIST"}, haste=51, tier=0): 1}
    candidates = [make_item("abelt", {"WAIST"}, haste=51, stats={"HP": 10}, tier=4), make_item("zzbelt", {"BACK"}, haste=51, stats={"HP": 10})]
    steps, reason = path(prof, owned, candidates, canonical=canonical, steps=1)
    assert [(s.item.key, s.item.tier, s.kind, s.gain, s.haste_assumed) for s in steps] == [("abelt", 4, "upgrade", 10, 51)] and reason == "limit"
    assert hb.delta(prof, steps[0].solution) == 163  # (10 HP + 3 x 51; Equip now's kit is 3 x 51 = 153)
    if not canonical:
        assert looks == [(51, ["abelt"], "optimal")]  # (the look is held to the step's bar, 51, and its kit counts it)


# ---- a candidate of lower haste and exactly equal value ----------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("canonical", [False, True], ids=["plain", "canonical"])
def test_a_candidate_of_lower_haste_and_equal_value_that_comes_first_is_not_taken_for_the_step(canonical, looks):
    # Weights HP 1 and HASTE 3. Owned: a ring of 100 HP. Candidates, both for the waist: aaslow (haste 41, 30 HP: 30 + 3 x 41 = 153) and zzbelt (haste 51, 0 HP: 3 x 51 = 153). With the rule off they tie at 153 and the step is aaslow (the first by key).
    # With the rule H* = 51, so the kit counts 51: the step is zzbelt, a gain of 153. The look for an earlier equal addition has aaslow on offer alone: held to its own bar (41) its kit is ring + aaslow, worth exactly 100 + 153, and
    # it would be taken for the step although it counts 41 < 51; held to the bar of the step (51) it has no kit.
    prof = build(HP=1, HASTE=3)
    owned = {ring("own", 100): 1}
    candidates = [make_item("aaslow", {"WAIST"}, haste=41, stats={"HP": 30}), make_item("zzbelt", {"WAIST"}, haste=51)]
    steps, reason = path(prof, owned, candidates, canonical=canonical, steps=3)
    assert [(s.item.key, s.kind, s.gain, s.haste_assumed) for s in steps] == [("zzbelt", "new", 153, 51)] and reason == "no-gain"
    assert steps[0].solution.breakdown.totals["haste"]["worn_counted"] == 51 and hb.delta(prof, steps[0].solution) == 253  # (the ring 100 + 3 x 51)
    free = path(prof, owned, candidates, canonical=canonical, steps=1, options=hb.OFF)[0]  # (the rule off: the tie goes to the first by key, as it did)
    assert [(s.item.key, s.gain) for s in free] == [("aaslow", 153)]


# ---- a path with a negative gain is as it was --------------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("canonical", [False, True], ids=["plain", "canonical"])
def test_a_path_whose_first_step_loses_value_is_the_same_step_for_step_with_a_look_that_finds_nothing_earlier(canonical):
    # Weights HP 1 and HASTE 3. Owned: a stat belt of 200 HP in the waist, worth 200. Candidates: zzbelt (waist, haste 51: 153) and aacloak (back, haste 30, 0 HP). H* = 51: the kit must wear zzbelt in the waist in the stead of the stat belt,
    # worth 153: step 1 has a gain of 153 - 200 = -47, which is shown as a loss. Before the look was held to the bar the look had aacloak on offer with a bar of its own (30): its kit (stat belt + cloak: 200 + 90 = 290) was worth more than the step's and the look
    # ended; held to 51 it has no kit. Either way the step is zzbelt. Step 2 would add the cloak to the belt: the value is the same (the haste does not add) and the kit meets the bar: no step, the path ends.
    prof = build(HP=1, HASTE=3)
    owned = {make_item("statbelt", {"WAIST"}, stats={"HP": 200}): 1}
    candidates = [make_item("aacloak", {"BACK"}, haste=30), make_item("zzbelt", {"WAIST"}, haste=51)]
    steps, reason = path(prof, owned, candidates, canonical=canonical, steps=3)
    assert [(s.index, s.item.key, s.kind, s.gain, s.haste_assumed) for s in steps] == [(1, "zzbelt", "new", -47, 51)] and reason == "no-gain"
    assert steps[0].F == UP.equip_now(prof, owned, "stick", None, OPTIONS, canonical=canonical).breakdown.F - 47 and hb.delta(prof, steps[0].solution) == 153


# ---- a set of additions ---------------------------------------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("canonical", [False, True], ids=["plain", "canonical"])
def test_the_best_set_that_brings_the_haste_item_with_a_gain_of_zero_is_that_set(canonical):
    prof, owned, candidates = case_cloak()
    best = UP.best_sets(prof, owned, candidates, 1, "stick", None, OPTIONS, canonical=canonical)
    assert [a.item.key for a in best.acquisitions] == ["zzbelt"] and best.gain == 0 and best.solution.breakdown.totals["haste"]["worn_counted"] == 51


@pytest.mark.parametrize("canonical", [False, True], ids=["plain", "canonical"])
def test_a_set_that_adds_nothing_the_owned_kit_does_not_already_have_is_no_set_when_the_kit_meets_the_bar(canonical):
    # Owned: the belt (haste 51) and a ring. The candidate cloak counts 41 and adds no value: Equip now meets the bar of the program (51), so nothing is added, whatever the cloak counts.
    prof = build(HP=1)
    owned = {haste_item(): 1, ring("own", 100): 1}
    best = UP.best_sets(prof, owned, [make_item("aacloak", {"BACK"}, haste=41)], 1, "stick", None, OPTIONS, canonical=canonical)
    assert best.acquisitions == () and best.gain == 0
    assert path(prof, owned, [make_item("aacloak", {"BACK"}, haste=41)], canonical=canonical)[0] == []


# ---- what "changes nothing" asks of the kit before ----------------------------------------------------------------------------------------------------------------------


def solution_counting(spell, worn):
    totals = {"haste": {"spell": F(spell), "worn_counted": F(worn)}}
    return SimpleNamespace(breakdown=SimpleNamespace(totals=totals))


@pytest.mark.parametrize(
    "spell, worn, bar, meets",
    [
        (0, 51, 51, True),    # the kit counts the whole bar
        (0, 46, 51, False),   # five short of it
        (75, 10, 51, True),   # a spell of 75 under the cap of 85 leaves room for 10: min(51, 10) = 10 is the need
        (75, 9, 51, False),
        (85, 0, 51, True),    # a spell that fills the cap leaves no room: no worn haste is needed
        (90, 0, 51, True),    # a spell above the cap too
        (0, 0, 0, True),      # no bar (no item counts any haste)
    ],
)
def test_a_kit_meets_the_bar_of_a_program_when_it_counts_what_the_room_under_the_cap_leaves(spell, worn, bar, meets):
    prof = build(HP=1)  # (the cap is 85)
    assert UP._meets_bar(prof, solution_counting(spell, worn), bar) is meets


# ---- the bar a solve is given -----------------------------------------------------------------------------------------------------------------------------------------------


def pool_of_two_belts():
    return [make_item("StatBelt", {"WAIST"}, stats={"HP": 200}), make_item("PegBelt", {"WAIST"}, haste=51), make_item("MidBelt", {"WAIST"}, haste=41, stats={"HP": 30})]


def test_a_solve_given_a_bar_is_held_to_it_and_works_out_none_of_its_own(monkeypatch):
    prof = build(HP=1, HASTE=3)
    pool = pool_of_two_belts()
    own = solve_scenario(prof, pool, "stick", None, OPTIONS)
    assert own.bar == 51 and sorted(i.key for i in own.solution.kit if i) == ["PegBelt"]  # H* = 51: the belt of 51 (153) in the stead of the stat belt (200)
    calls = []
    monkeypatch.setattr(haste_module, "best_worn_haste", lambda *args, **kwargs: calls.append(1) or 0)
    given = solve_scenario(prof, pool, "stick", None, OPTIONS, given_bar=41)
    assert calls == [] and given.bar == 41  # (no solve of the bar is made: it is the caller's)
    assert given.solution.breakdown.totals["haste"]["worn_counted"] >= 41 and sorted(i.key for i in given.solution.kit if i) in (["MidBelt"], ["PegBelt"])  # (the stat belt counts none: out; the other two are worth 153 each)
    assert solve_scenario(prof, pool, "stick", None, OPTIONS, given_bar=0).bar == 0  # (a bar of 0 is no bar)


def test_a_bar_that_no_kit_of_the_pool_meets_ends_infeasible_with_no_kit():
    prof = build(HP=1, HASTE=3)
    found = solve_scenario(prof, [make_item("MidBelt", {"WAIST"}, haste=41, stats={"HP": 30})], "stick", None, OPTIONS, given_bar=51)
    assert found.solution.status == "infeasible" and found.solution.kit is None and found.bar == 51


def test_a_bar_is_given_only_to_a_solve_the_rule_holds_and_as_a_whole_number():
    prof = build(HP=1, HASTE=3)
    with pytest.raises(ValueError, match="not held to the rule"):
        solve_scenario(prof, pool_of_two_belts(), "stick", None, hb.OFF, given_bar=51)
    for bad in (-1, 51.0, True, "51"):
        with pytest.raises(ValueError, match="whole number"):
            solve_scenario(prof, pool_of_two_belts(), "stick", None, OPTIONS, given_bar=bad)


def test_a_bar_above_zero_given_for_a_pool_that_can_count_no_worn_haste_is_a_value_error_and_a_bar_of_zero_is_accepted():
    """The bar is the highest worn haste of the very pool it is given for: a pool with no item that has haste, or one under an always-on spell that fills the cap, has none to give."""
    stat_only = [make_item("StatBelt", {"WAIST"}, stats={"HP": 200})]
    with pytest.raises(ValueError, match="no item of the pool can count any"):
        solve_scenario(build(HP=1, HASTE=3), stat_only, "stick", None, OPTIONS, given_bar=51)
    full = hb.Build(hb.profile(buff_totals={"HASTE": 85}), "melee")
    always = make_buffset(always=[make_buff(901, haste=85)])
    peg = [make_item("PegBelt", {"WAIST"}, haste=51)]
    with pytest.raises(ValueError, match="no item of the pool can count any"):
        solve_scenario(full, peg, "stick", always, OPTIONS, given_bar=51)
    assert solve_scenario(build(HP=1, HASTE=3), stat_only, "stick", None, OPTIONS, given_bar=0).bar == 0
    assert solve_scenario(full, peg, "stick", always, OPTIONS, given_bar=0).bar == 0


def test_a_given_bar_is_the_bar_the_solve_would_work_out_when_it_is_the_same_program():
    prof = build(HP=1, HASTE=3)
    pool = pool_of_two_belts()
    own, given = solve_scenario(prof, pool, "stick", None, OPTIONS), solve_scenario(prof, pool, "stick", None, OPTIONS, given_bar=51)  # (51: the highest haste of the pool, worked out by hand)
    assert own.bar == 51 == given.bar and [i.key for i in own.solution.kit if i] == [i.key for i in given.solution.kit if i] and own.solution.breakdown.F == given.solution.breakdown.F


# ---- nothing else passes a bar in ------------------------------------------------------------------------------------------------------------------------------------------


BAR_KEYWORDS = ("given_bar", "step_bar")


def docstrings(tree):
    """The nodes of the strings that are the docstrings of a module, a class or a function."""
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant):
            found.add(id(node.body[0].value))
    return found


def folded(node):
    """The string that a node makes when it is made of string constants only (``'step_' + 'bar'``, ``'%s_bar' % 'step'``, ``f'{"step"}_bar'``, ``'_'.join(['step', 'bar'])``, ``'step_{}'.format('bar')``), else None."""
    if isinstance(node, ast.Constant):
        return node.value if isinstance(node.value, str) else None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = folded(node.left), folded(node.right)
        return None if left is None or right is None else left + right
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
        left = folded(node.left)
        args = [folded(item) for item in (node.right.elts if isinstance(node.right, ast.Tuple) else [node.right])]
        if left is None or None in args:
            return None
        try:
            return left % tuple(args)
        except (TypeError, ValueError):
            return None
    if isinstance(node, ast.JoinedStr):
        parts = [folded(piece.value) if isinstance(piece, ast.FormattedValue) and piece.conversion == -1 and piece.format_spec is None else folded(piece) for piece in node.values]
        return None if None in parts else "".join(parts)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and not node.keywords:
        owner, args = folded(node.func.value), [folded(arg) for arg in node.args]
        if owner is None:
            return None
        if node.func.attr == "format" and None not in args:
            try:
                return owner.format(*args)
            except (IndexError, KeyError, ValueError):
                return None
        if node.func.attr == "join" and len(node.args) == 1 and isinstance(node.args[0], (ast.List, ast.Tuple)):
            pieces = [folded(item) for item in node.args[0].elts]
            return None if None in pieces else owner.join(pieces)
    return None


_READ = {}  # the nodes of the files that are read as they are, made once: the scans below read the whole package for each case


def file_nodes(relative, text=None):
    """``[(function, node)]`` of every node of a module of the package (``function`` as in :func:`package_nodes`) and the ids of its docstrings. A module read from the package is made once; ``text`` is read in its place and is not kept."""
    if text is None and relative in _READ:
        return _READ[relative]
    tree = ast.parse((PACKAGE / relative).read_text(encoding="utf-8") if text is None else text)
    made = []

    def visit(node, scope):
        for child in ast.iter_child_nodes(node):
            inner = scope
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                inner = child.name if scope == "<module>" else f"{scope}.{child.name}"
            made.append((inner, child))
            visit(child, inner)

    visit(tree, "<module>")
    found = made, docstrings(tree)
    if text is None:
        _READ[relative] = found
    return found


def package_nodes(replaced=None):
    """``(file, function, node, docstrings)`` of every node of every module of the package (the ``static`` folder and the caches aside): ``function`` is the dotted name of the innermost function or class that holds the node (``<module>`` outside any), ``docstrings`` the ids of
    the string nodes of its module that are docstrings. ``replaced`` maps a file (as ``precompute/grid.py``) to the text to read in its place."""
    replaced = replaced or {}
    for path_ in sorted(PACKAGE.rglob("*.py")):
        if "static" in path_.parts or "__pycache__" in path_.parts:
            continue
        relative = path_.relative_to(PACKAGE).as_posix()
        made, skipped = file_nodes(relative, replaced.get(relative))
        for scope, node in made:
            yield relative, scope, node, skipped


def bar_passes(replaced=None):
    """``{(file, function): [lines]}`` of every place of the package that names a bar: the keyword ``given_bar`` (the bar of ``solve_scenario``) or ``step_bar`` (the bar that ``upgrade._solved`` turns into it) in a call (``dict(given_bar=...)``,
    ``f(step_bar=...)``, ``functools.partial(f, given_bar=...)``), and any string that is one of the two names (a key of a dict that is built first and splatted later, ``held["given_bar"] = ...``, ``update({"given_bar": ...})``, ``**{"given_bar": ...}``),
    docstrings aside, and a key built up from pieces of strings (``**{'step_' + 'bar': 51}``: any expression of string constants that makes one of the two names, see :func:`folded`). Every mention is a line of its place, so a second pass in a place is seen as a second line."""
    found = {}
    for relative, scope, node, skipped in package_nodes(replaced):
        if isinstance(node, ast.Call):
            for keyword in node.keywords:
                if keyword.arg in BAR_KEYWORDS:
                    found.setdefault((relative, scope), []).append(node.lineno)
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in BAR_KEYWORDS and id(node) not in skipped:
            found.setdefault((relative, scope), []).append(node.lineno)
        if isinstance(node, (ast.BinOp, ast.JoinedStr, ast.Call)) and not (isinstance(node, ast.JoinedStr) and all(isinstance(piece, ast.Constant) for piece in node.values)) and folded(node) in BAR_KEYWORDS:  # (an f-string with nothing in it is the constant, seen above)
            found.setdefault((relative, scope), []).append(node.lineno)
    return found


def passes(replaced=None):
    """``{(file, function): number of mentions}`` of :func:`bar_passes`."""
    return {place: len(lines) for place, lines in bar_passes(replaced).items()}


#: the places that pass a bar to a solve, each with the number of its mentions, all in Upgrade. The solve of the question "does a kit that adds nothing come as close?", the look for an earlier equal addition and the solve of the earlier addition alone give
#: the bar of the step's program (``step_bar``) to ``_solved``, which gives it to the solve (``given_bar``): one mention in each of the four places
PLACES = {("upgrade.py", "_solved"): 1, ("upgrade.py", "_earlier_equal"): 1, ("upgrade.py", "_shown"): 1, ("upgrade.py", "farm_steps"): 1}


def test_the_bar_of_the_step_is_passed_to_a_solve_in_one_place_only():
    found = passes()
    assert found == PLACES, f"a bar is passed to a solve outside the places of Upgrade, or twice in one: {sorted(set(found.items()) ^ set(PLACES.items()))}"


SNEAKS = [
    ("precompute/grid.py", "\n\ndef sneaky(profile, pool, options):\n    return solve_scenario(profile, pool, None, None, options, given_bar=4)\n", ("sneaky", 1)),
    ("service/engine.py", "\n\ndef sneaky(profile, pool, options):\n    return solve_scenario(profile, pool, None, None, options, **{'given_bar': 4})\n", ("sneaky", 1)),
    ("solver/robust.py", "\n\ndef sneaky():\n    return dict(given_bar=3)\n", ("sneaky", 1)),
    ("precompute/seals.py", "\n\ndef sneaky(made):\n    return functools.partial(made, given_bar=3)\n", ("sneaky", 1)),
    ("solver/prune.py", "\n\ndef sneaky(made):\n    return made(step_bar=3)\n", ("sneaky", 1)),
    # a dict built first and splatted later, a key set after the dict is made, a key given to update, a dict of pairs
    ("solver/prune.py", "\n\ndef sneaky(made):\n    held = {'given_bar': 3}\n    return made(**held)\n", ("sneaky", 1)),
    ("solver/prune.py", "\n\ndef sneaky(made):\n    held = {}\n    held['step_bar'] = 3\n    return made(**held)\n", ("sneaky", 1)),
    ("service/engine.py", "\n\ndef sneaky(made, held):\n    held.update({'given_bar': 3})\n    return made(**held)\n", ("sneaky", 1)),
    ("precompute/grid.py", "\n\ndef sneaky(made):\n    return made(**dict([('given_bar', 3)]))\n", ("sneaky", 1)),
    # a key built up from pieces of strings
    ("solver/prune.py", "\n\ndef sneaky(made):\n    return made(**{'step_' + 'bar': 51})\n", ("sneaky", 1)),
    ("solver/prune.py", "\n\ndef sneaky(made):\n    return made(**{'given' + '_' + 'bar': 51})\n", ("sneaky", 1)),
    ("service/engine.py", "\n\ndef sneaky(made):\n    return made(**{'_'.join(['step', 'bar']): 51})\n", ("sneaky", 1)),
    ("service/engine.py", "\n\ndef sneaky(made):\n    return made(**{'%s_bar' % 'step': 51})\n", ("sneaky", 1)),
    ("precompute/grid.py", "\n\ndef sneaky(made):\n    return made(**{f'{\"given\"}_bar': 51})\n", ("sneaky", 1)),
    ("precompute/grid.py", "\n\ndef sneaky(made):\n    return made(**{'step_{}'.format('bar'): 51})\n", ("sneaky", 1)),
]
SNEAK_IDS = [
    "call", "splat of a dict literal", "dict call", "partial", "step_bar call", "dict splatted later", "key set later", "update", "dict of pairs",
    "key from two strings", "key from three strings", "key from join", "key from percent", "key from f-string", "key from format",
]


@pytest.mark.parametrize("path_, addition, mention", SNEAKS, ids=SNEAK_IDS)
def test_the_scan_sees_a_bar_passed_anywhere_else(path_, addition, mention):
    text = (PACKAGE / path_).read_text(encoding="utf-8") + addition
    function, count = mention
    assert passes({path_: text}) == {**PLACES, (path_, function): count}


#: a second pass inside each of the places that are allowed one: the start of a line of the place, the line added after it, and the place
SECOND_PASSES = [
    ("    held = {} if step_bar is None else dict(given_bar=step_bar)", "    held.update(given_bar=0)", "_solved"),
    ("    answer: Solution | None = None", "    again = dict(step_bar=0)", "_earlier_equal"),
    ("        number += 1", "        again = dict(step_bar=0)", "farm_steps"),
    ("    gain = solution.breakdown.F - before", "    again = dict(step_bar=0)", "_shown"),
]


@pytest.mark.parametrize("line, added, function", SECOND_PASSES, ids=[function for _, _, function in SECOND_PASSES])
def test_the_scan_sees_a_second_pass_inside_a_place_that_has_one(line, added, function):
    lines = (PACKAGE / "upgrade.py").read_text(encoding="utf-8").split(chr(10))
    at = [number for number, text in enumerate(lines) if text.startswith(line)]
    assert len(at) == 1, line
    lines.insert(at[0] + 1, added)
    assert passes({"upgrade.py": chr(10).join(lines)}) == {**PLACES, ("upgrade.py", function): 2}


# ---- the decision and the look are asked for by the path and by the sets, and nowhere else ------------------------------------------------------------------------------------------------


DECIDERS = ("_shown", "_earlier_equal")


def decider_mentions(replaced=None):
    """``{(file, function): [lines]}`` of every mention that the package makes of :func:`upgrade._shown` or :func:`upgrade._earlier_equal`, the two functions that take the bar of a program (a call, or the function taken as a value: ``solve = _shown``,
    ``functools.partial(_earlier_equal, ...)``). In ``upgrade.py`` that is a name of either; in any other file it is an attribute of either (``upgrade._shown(...)``), a name of either imported from the upgrade module (an alias would hide the calls after it) and a string
    that is one of the two names (``getattr(upgrade, "_shown")``), docstrings aside. (Other modules have functions of their own called ``_shown``: a name in them is not a mention.)"""
    found = {}
    for relative, scope, node, skipped in package_nodes(replaced):
        mentioned = (
            (relative == "upgrade.py" and isinstance(node, ast.Name) and node.id in DECIDERS)
            or (isinstance(node, ast.Attribute) and node.attr in DECIDERS)
            or (isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[-1] == "upgrade" and any(alias.name in DECIDERS for alias in node.names))
            or (isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in DECIDERS and id(node) not in skipped)
        )
        if mentioned:
            found.setdefault((relative, scope), []).append(node.lineno)
    return found


#: the places that ask for the decision and for the look, with the number of their mentions: the path (the decision and the look of each step) and the sets (the decision of the one set)
CALLED_FROM = {("upgrade.py", "farm_steps"): 2, ("upgrade.py", "best_sets"): 1}


def test_the_decision_and_the_look_are_asked_for_by_the_path_and_by_the_sets_only():
    found = {place: len(lines) for place, lines in decider_mentions().items()}
    assert found == CALLED_FROM, f"the bar of a program is given to the decision or to the look from another place, or twice from one: {sorted(set(found.items()) ^ set(CALLED_FROM.items()))}"


CALLERS = [
    ("solver/prune.py", "\n\ndef sneaky(upgrade, *args):\n    return upgrade._shown(*args)\n", ("sneaky", 1)),
    ("service/engine.py", "\n\ndef sneaky(upgrade, *args):\n    return upgrade._earlier_equal(*args)\n", ("sneaky", 1)),
    ("service/engine.py", "\n\ndef sneaky(*args):\n    return _shown(*args)\n", None),  # (a function of that name of its own in another module is no mention)
    ("precompute/grid.py", "\n\nfrom trioforge.upgrade import _shown as decided\n", ("<module>", 1)),
    ("precompute/grid.py", "\n\ndef sneaky(upgrade):\n    return getattr(upgrade, '_earlier_equal')\n", ("sneaky", 1)),
    ("solver/robust.py", "\n\ndef sneaky(upgrade):\n    return functools.partial(upgrade._shown, bar=3)\n", ("sneaky", 1)),
]
CALLER_IDS = ["attribute of _shown", "attribute of _earlier_equal", "a name in another module", "import with an alias", "getattr by name", "partial of an attribute"]


@pytest.mark.parametrize("path_, addition, mention", CALLERS, ids=CALLER_IDS)
def test_the_scan_sees_the_decision_and_the_look_asked_for_from_anywhere_else(path_, addition, mention):
    text = (PACKAGE / path_).read_text(encoding="utf-8") + addition
    found = {place: len(lines) for place, lines in decider_mentions({path_: text}).items()}
    assert found == (CALLED_FROM if mention is None else {**CALLED_FROM, (path_, mention[0]): mention[1]})


def test_the_places_that_ask_give_the_bar_the_program_worked_out_and_nothing_else():
    """In ``farm_steps`` and in ``best_sets`` the argument that holds the bar of ``_shown`` and of ``_earlier_equal`` is the name ``bar``, which is bound once, by the unpacking of the answer of ``_best_additions`` (the program's own H*): not a number, not a name bound
    elsewhere, not a value worked out from the owned items."""
    tree = ast.parse((PACKAGE / "upgrade.py").read_text(encoding="utf-8"))
    functions = {node.name: node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
    seen = 0
    for name in ("farm_steps", "best_sets"):
        stores = [node for node in ast.walk(functions[name]) if isinstance(node, ast.Name) and node.id == "bar" and isinstance(node.ctx, ast.Store)]
        assert len(stores) == 1, f"{name} binds bar {len(stores)} times"
        unpacking = next(node for node in ast.walk(functions[name]) if isinstance(node, ast.Assign) and any(isinstance(target, ast.Tuple) and stores[0] in target.elts for target in node.targets))
        assert isinstance(unpacking.value, ast.Name) and unpacking.value.id == "found"
        makes = [node for node in ast.walk(functions[name]) if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "found" for t in node.targets)]
        assert len(makes) == 1 and isinstance(makes[0].value, ast.Call) and makes[0].value.func.id == "_best_additions"
        for call in (node for node in ast.walk(functions[name]) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in DECIDERS):
            parameters = list(inspect.signature(getattr(UP, call.func.id)).parameters)
            at = parameters.index("bar")
            given = call.args[at] if at < len(call.args) else next(keyword.value for keyword in call.keywords if keyword.arg == "bar")
            assert isinstance(given, ast.Name) and given.id == "bar", f"{call.func.id} in {name} is given {ast.unparse(given)} for its bar"
            seen += 1
    assert seen == 3  # (the decision and the look of the path, the decision of the set)
