"""The presets in the built site: the small file the page reads, the container the trio page is made with, the section of the Rules page that says what each preset means in numbers, and the chunk that holds the code.

The control itself (the row, the result, the marks) is in ``tests-js/presets.test.mjs`` and, in a real browser, ``tests-e2e/presets.spec.mjs``; the committed file and the loader are in ``test_site_presets.py``.
"""

from __future__ import annotations

import copy
import gzip
import json
import re
import subprocess
from pathlib import Path

import frozen
import pytest
from test_p7kit_rows import world  # noqa: F401  (world: the page of the fixture trio, once for this module as well)
from test_site_build import PAGES, page, read, site  # noqa: F401  (site: the build of the fixture, once for this module as well)

from trioforge import rules as rules_module
from trioforge.site import build, presets

REPO = Path(__file__).resolve().parents[2]
CHUNK = REPO / "pipeline" / "trioforge" / "site" / "static" / "ui" / "presets.js"
STATIC = REPO / "pipeline" / "trioforge" / "site" / "static"


def book_as_built():
    """The presets as the build reads them: with what each build's template does not weigh left out (:func:`presets.unweighed_stats`)."""
    return presets.load(unweighed=presets.unweighed_stats(rules_module.load()))


def file_of(out: Path) -> dict:
    return json.loads(read(out, "data/presets.json"))


# ---- the file the page reads --------------------------------------------------------------------------------------------------


def test_the_build_writes_the_file_of_the_presets_as_the_loader_makes_it(site):  # noqa: F811
    out, _ = site
    text = read(out, "data/presets.json")
    document = json.loads(text)
    assert list(document)[:5] == ["v", "release", "license", "attribution", "presets"]
    book = book_as_built()
    assert [entry["id"] for entry in document["presets"]] == [preset.id for preset in book.presets]
    assert document == json.loads(presets.presets_json(book, type("Credit", (), {"release": document["release"], "license": document["license"], "attribution": document["attribution"]})))
    assert document["release"] == json.loads(read(out, "data/spoilers.json"))["release"]  # (the release every data file of the build says)
    assert text.endswith("\n") and "\n" not in text[:-1]


def test_the_file_is_a_file_of_a_site_and_inside_its_budget(site):  # noqa: F811
    out, _ = site
    raw = (out / "data" / "presets.json").read_bytes()
    assert len(raw) <= build.LIMITS["presets"] and len(gzip.compress(raw)) <= build.LIMITS["presets_gzip"]
    assert "data/presets.json" in build.site_files([], assets=["assets/x.js"])
    written = sorted(str(p.relative_to(out)).replace("\\", "/") for p in out.rglob("*") if p.is_file())
    assert "data/presets.json" in written
    # and it is under the budgets the build counts: a build that gave the file a size above them is refused by name
    files = {"data/presets.json": b"x" * (build.LIMITS["presets"] + 1)}
    sizes_problem = [problem for problem in _budget_problems(files) if "presets" in problem]
    assert sizes_problem, "the budget of the file of the presets is not held"


def _budget_problems(files: dict[str, bytes]) -> list[str]:
    try:
        build.check_budgets(files, trio_pages=[], first_load_assets={})
    except build.BudgetError as error:
        return str(error).splitlines()
    return []


# ---- the trio page ---------------------------------------------------------------------------------------------------------


def test_the_trio_page_is_made_with_one_container_and_the_closed_expander_and_nothing_else_of_the_control(site):  # noqa: F811
    out, _ = site
    html = page(out, PAGES["trio"])
    host = html.by_id("presets")
    assert host.tag == "div" and "presets" in host.classes
    inside = [node for node in host.iter() if node is not host]
    assert [node.tag for node in inside] == ["details", "summary"]
    assert inside[0].get("id") == "adjust" and not inside[0].has("open")
    assert inside[1].text() == "Adjust the weights yourself"
    # the row, the radio buttons, the sentence and the result are drawn by script: none of them is in the markup (the page has no room to spare)
    assert not [node for node in html.iter() if (node.get("id") or "").startswith("preset-")]
    assert "Survive hard hits" not in read(out, PAGES["trio"])
    # and the container is where the others of its kind are: after the switches, before the line that says what went wrong
    page_text = read(out, PAGES["trio"])
    assert page_text.index('id="switches"') < page_text.index('id="presets"') < page_text.index('id="status"')


def test_the_page_script_does_not_hold_the_code_of_the_row_and_the_row_is_a_chunk_of_its_own(site):  # noqa: F811
    out, _ = site
    assets = sorted(p.name for p in (out / "assets").iterdir())
    page_script = next(out.joinpath("assets").glob("app-*.js")).read_text(encoding="utf-8")
    chunk = [name for name in assets if name.startswith("presets-") and name.endswith(".js")]
    assert len(chunk) == 1, assets
    assert "What should this kit be good at?" not in page_script
    assert "What should this kit be good at?" in (out / "assets" / chunk[0]).read_text(encoding="utf-8")
    html = read(out, PAGES["trio"])
    assert chunk[0] not in html  # (no page names it: the page script loads it by an import, once the page has shown)


def test_the_check_of_the_bundle_refuses_a_page_script_that_holds_the_code_of_the_row():
    held = {"outputs": {"assets/app-X.js": {"entryPoint": "static/app.js", "inputs": {"static/ui/presets.js": {}}}}}
    with pytest.raises(build.BuildError, match="holds ui/presets.js"):
        build.check_presets_chunk(held)
    missing = {"outputs": {"assets/app-X.js": {"entryPoint": "static/app.js", "inputs": {"static/trio.js": {}}}}}
    with pytest.raises(build.BuildError, match="not in the build as a chunk of its own"):
        build.check_presets_chunk(missing)
    fine = {
        "outputs": {
            "assets/app-X.js": {"entryPoint": "static/app.js", "inputs": {"static/trio.js": {}}},
            "assets/presets-Y.js": {"inputs": {"static/ui/presets.js": {}}},
        }
    }
    build.check_presets_chunk(fine)


# ---- what a link of a preset is ----------------------------------------------------------------------------------------------


def test_a_preset_link_is_the_weights_link_that_the_code_of_the_page_makes_for_the_same_multipliers(site, tmp_path):  # noqa: F811
    """The chunk and the loader make the address values (`w`, `p`) of every preset and build separately: they are the same strings, so a link to a preset is an ordinary weights link, and the page's own readers take it.
    The page makes a stat that its build does not weigh Normal (`counted`), so the chunk is given the file as it was written, with those stats, as well as the file as built: the strings are the same for both."""
    out, _ = site
    unweighed = presets.unweighed_stats(rules_module.load())
    written = tmp_path / "as-written.json"
    written.write_text(presets.presets_json(presets.load(), type("Credit", (), {"release": "r", "license": "l", "attribution": "a"})), encoding="utf-8")
    counted = {build: [stat not in unweighed[build] for stat in presets.STATS] for build in unweighed}
    script = f"""
import {{ readFileSync }} from "node:fs";
import {{ parsePresets, valuesOf }} from {json.dumps(CHUNK.as_uri())};
const groups = ["AC", "MANA", "ATK+HASTE", "SV", "regen"];
const counted = {json.dumps(counted)};
const read = (path) => parsePresets(JSON.parse(readFileSync(path, "utf8")));
const found = {{ built: {{}}, written: {{}} }};
for (const preset of read({json.dumps(str(out / "data" / "presets.json"))})) for (const [build, made] of preset.sets) found.built[`${{preset.id}}/${{build}}`] = valuesOf(made, groups, counted[build]);
for (const preset of read({json.dumps(str(written))})) for (const [build, made] of preset.sets) found.written[`${{preset.id}}/${{build}}`] = valuesOf(made, groups, counted[build]);
console.log(JSON.stringify(found));
"""
    done = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=False, cwd=REPO)
    assert done.returncode == 0, done.stderr
    made = json.loads(done.stdout)
    expected = {}
    for preset in book_as_built().presets:
        for build, sets in preset.sets.items():
            w, p = presets.address_values(sets)
            expected[f"{preset.id}/{build}"] = {"weights": w, "priorities": p}
    assert made["built"] == expected
    # what the page writes for the file as written (the stats of the build that it does not weigh Normal) is what the build lists, for every build the build lists
    assert {key: value for key, value in made["written"].items() if key in expected} == expected
    assert made["built"]["balanced/tank"] == {"weights": "11111", "priorities": "nnnnnnnn"}  # (Balanced is the page without a `w` or a `p`: the link of the published kit)
    assert made["built"]["survive/shield"]["priorities"] == "hhnlnnnn" and made["built"]["survive/tank"]["priorities"] == "hhnlnlnn"  # (no haste character for a build that does not weigh haste)


# ---- the Rules page ------------------------------------------------------------------------------------------------------


def test_the_rules_page_says_every_preset_with_its_sentence_and_its_multipliers_for_every_build_and_the_ones_left_out(site):  # noqa: F811
    out, _ = site
    html = page(out, PAGES["rules"])
    section = html.by_id("presets")
    book = book_as_built()
    assert html.by_id("presets-h").text() == "Kit presets"
    text = section.text()
    for row in presets.rows(book):
        article = html.by_id(f"preset-{row.id}")
        assert article.find("h3").text() == row.label
        assert row.says in article.text()
        for build, moved in row.builds:
            assert f"{build}: {moved}" in article.text()
    for left in book.left_out:
        assert left.label in text and left.why in text
    for note in book.notes:
        assert note in text
    # every id on the page is one: a preset adds no id that another element has
    ids = [node.get("id") for node in html.iter() if node.has("id")]
    assert len(ids) == len(set(ids))
    # and a preset is not a rule: the rules are the articles of the class `rule`, which the reader of the page counts
    assert not [node for node in section.iter() if "rule" in node.classes]


def test_the_rules_page_says_that_a_preset_is_a_judgment_with_the_seal_and_the_date(site):  # noqa: F811
    out, _ = site
    meta = page(out, PAGES["rules"]).by_id("presets").find("p")
    assert "Model" in meta.text() and presets.load().version in meta.text() and "TrioForge judgment" in meta.text()


def test_the_rules_page_lists_only_what_the_page_sets_for_a_build(site):  # noqa: F811
    """No haste for a build whose template does not weigh it, and every number that the page lists is one of the committed file's, which the table of ``test_site_presets.py`` pins."""
    out, _ = site
    html = page(out, PAGES["rules"])
    survive = html.by_id("preset-survive").text()
    assert "Tank: hit points x2, armor class x2, attack x0.5, haste x0.5" in survive
    assert "Shield caster: hit points x2, armor class x2, attack x0.5" in survive and "Shield caster: hit points x2, armor class x2, attack x0.5, haste" not in survive
    assert "Caster tank: hit points x2, armor class x2, attack x0.5" in survive and "Caster tank: hit points x2, armor class x2, attack x0.5, haste" not in survive
    file = file_of(out)
    for entry in file["presets"]:
        for build, shown in entry["sets"].items():
            if build in ("shield", "castertank", "caster"):
                assert "haste" not in shown["p"] and "haste" not in shown["words"], (entry["id"], build)


# ---- what the page is told about the trio and the controls -------------------------------------------------------------------------


def test_a_trio_with_a_mana_pool_has_no_mark_and_one_with_none_has_it(site, world):  # noqa: F811
    """The page offers no preset that moves only mana to a trio that has no mana pool: the container says so (``data-nomana``), from the bundle's own weights."""
    out, _ = site
    assert not page(out, PAGES["trio"]).by_id("presets").has("data-nomana")
    assert world.page.no_mana is False
    results = copy.deepcopy(world.results)
    for row in results.bundle.document["roles"].values():
        row["weights"]["MANA"] = 0.0
    assert frozen.trio_page(results, world.book, world.caps, world.pages, world.vecs).no_mana is True
    template = (REPO / "pipeline" / "trioforge" / "site" / "templates" / "trio.html.j2").read_text(encoding="utf-8")
    assert '<div class="presets" id="presets"{% if page.no_mana %} data-nomana{% endif %}>' in template


def test_the_change_button_names_the_presets(site):  # noqa: F811
    out, _ = site
    button = page(out, PAGES["trio"]).by_id("switches-toggle")
    assert button.get("aria-label") == "Change race, role, tier, kit presets and assumptions"
    assert button.text() == "Change"  # (the name holds the visible word)


def test_the_boot_script_marks_an_address_with_weights_and_the_stylesheet_keeps_the_room_for_its_result():
    boot = (STATIC / "boot.js").read_text(encoding="utf-8")
    assert 'data-weights-link' in boot and re.search(r"\[\?&\]\[pw\]=", boot)
    css = (STATIC / "site.css").read_text(encoding="utf-8")
    assert re.search(r"html\[data-weights-link\] \.presets:not\(\[data-off\]\):not\(\[data-bare\]\)\s*\{\s*min-height: calc\(var\(--presets-h\) \+ var\(--result-h\)\);", css)


def test_the_stylesheet_gives_the_expander_to_a_page_whose_script_ran_and_gives_the_room_up_only_when_the_script_never_ran():
    css = (STATIC / "site.css").read_text(encoding="utf-8")
    assert re.search(r"\.presets:not\(\[data-on\]\):not\(\[data-off\]\) #adjust\s*\{\s*visibility: hidden;", css)
    assert re.search(r"html\[data-prio-off\] \.presets:not\(\[data-on\]\):not\(\[data-off\]\)\s*\{\s*display: none;", css)
