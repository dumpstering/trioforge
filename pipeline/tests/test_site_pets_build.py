"""The Pet gear section in a built site: the trigger in the page of a trio that has a pet class (and nothing in the page of one that has none), the file of each such trio, the chunk of code that
draws it, the budgets, the Rules page's part and the list of the files.

The builds are of three trios made from the fixture (the fixture's own has no class that has a pet, and two copies of it are named for trios that have one: as ``test_site_files.py`` does).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from site_helpers import extract_main, parse
from test_site_build import need_node, run_build
from test_site_files import LETTERS, TRIOS, USED, ZONES, three_trios, unhashed

from trioforge import pets as pet_module
from trioforge.site import build, content, petgear

REPO = Path(__file__).resolve().parents[2]
STATIC = REPO / "pipeline" / "trioforge" / "site" / "static"
PET_TRIOS = ("pal-shd-ber", "clr-shd-ber")
NO_PET_TRIO = "pal-mnk-ber"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    need_node()
    tmp = tmp_path_factory.mktemp("pets")
    out = tmp / "dist"
    summary = run_build(out, tmp, results=three_trios(tmp), noindex=True)
    names = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
    return SimpleNamespace(out=out, summary=summary, names=names)


def html(built, slug):
    return (built.out / "trio" / slug / "index.html").read_text(encoding="utf-8")


def pets_file(built, slug):
    return json.loads((built.out / "data" / slug / "pets.json").read_text(encoding="utf-8"))


# ---- the page ---------------------------------------------------------------------------------------------------------------------


def test_a_trio_with_a_pet_class_has_a_heading_and_a_trigger_that_names_its_file(built):
    for slug in PET_TRIOS:
        page = parse(html(built, slug))
        heading = page.by_id("pets-h")
        assert heading.tag == "h2" and heading.text() == "Pet gear"
        box = page.by_id("pets")
        assert box.tag == "details" and box.get("data-pets") == f"/data/{slug}/pets.json"
        assert not box.has("open")  # (closed: nothing is fetched before the visitor asks)
        assert page.by_id("pets-body").text() == ""  # (the content comes from the chunk, never from the page)
        status = page.by_id("pets-status")
        assert status.has("hidden") and status.text() == ""  # (the line of the code: hidden until it has something to say, so that a visitor with scripts never reads that they are needed)
        assert [node.text() for node in box.find_all("noscript")] == ["Pet gear needs scripts to show."]  # (said to a visitor with no scripts alone)
        assert page.by_id("pets-section").get("aria-labelledby") == "pets-h"


def test_a_trio_with_no_pet_class_has_no_section_no_trigger_and_no_file(built):
    text = html(built, NO_PET_TRIO)
    for word in ("pets-h", 'id="pets"', "data-pets", "Pet gear", "pets.json", "pets-body"):
        assert word not in text, word
    assert f"data/{NO_PET_TRIO}/pets.json" not in built.names
    assert not any(name.startswith(f"data/{NO_PET_TRIO}/") and "pets" in name for name in built.names)


def test_the_section_stands_after_the_kit_sections_so_that_no_expander_of_the_kit_is_under_its_heading(built):
    text = html(built, "pal-shd-ber")
    heading = text.index('<h2 id="pets-h">')
    for before in ('id="runnerups"', 'id="robust"', 'id="weapons"', 'id="why"'):
        assert text.index(before) < heading, before
    after = text[heading:]
    end = after.index("</section>")
    assert after[:end].count("<details") == 1  # (its own trigger, and no expander of the kit beside it)
    headings = re.findall(r'<h2[^>]*id="([a-z-]+)"', text)
    assert headings.index("pets-h") == len(headings) - 2 and headings[-1] == "upgrade-h", headings  # (the last heading but one: the Upgrade section is the one after it)


def test_the_page_grows_by_a_few_hundred_bytes_and_not_more(built):
    with_section = len(html(built, "pal-shd-ber").encode("utf-8"))
    without = len(html(built, NO_PET_TRIO).encode("utf-8"))
    section = re.search(r'<section class="pets".*?</section>', html(built, "pal-shd-ber"), re.S)
    assert section is not None and len(section.group(0).encode("utf-8")) < 600, len(section.group(0))
    assert abs(with_section - without) < 1500  # (the two pages differ in their names and kits too)


def test_the_page_loads_no_script_of_the_section(built):
    text = html(built, "pal-shd-ber")
    assert "assets/pets" not in text and "pets-" not in "".join(re.findall(r'<script[^>]*src="[^"]*"', text))
    assert len(re.findall(r"<script\b", text)) == 2  # (the boot script and the page script)


# ---- the files --------------------------------------------------------------------------------------------------------------------


def test_each_trio_with_a_pet_has_its_file_and_the_others_have_none(built):
    present = {name for name in built.names if re.fullmatch(r"data/[^/]+/pets\.json", name)}
    assert present == {f"data/{slug}/pets.json" for slug in TRIOS if pet_module.has_pet(slug)} == {f"data/{slug}/pets.json" for slug in PET_TRIOS}


def test_the_file_is_in_the_envelope_of_the_other_data_files_and_made_for_the_release_and_the_scope_of_the_page(built):
    for slug in PET_TRIOS:
        doc = pets_file(built, slug)
        page = parse(html(built, slug))
        main = page.by_id("main")
        assert doc["v"] == 1 and doc["release"] == main.get("data-release") and doc["license"] == "CC BY-SA 4.0" and "eqlwiki.com" in doc["attribution"]
        assert doc["trio"] == slug and doc["rules"] == pet_module.load().version
        offered = [int(option.get("value")) for option in page.by_id("sw-tier").find_all("option")]
        assert doc["tiers"] == offered  # (the tiers the page offers: the switch can ask for no other)
        assert set(doc["weapons"]) == {str(tier) for tier in doc["tiers"]}


def test_every_item_a_file_names_has_a_page_the_section_can_link(built):
    pages = {name.split("/")[1] for name in built.names if re.fullmatch(r"item/[^/]+/index\.html", name)}
    for slug in PET_TRIOS:
        doc = pets_file(built, slug)
        assert doc["items"], "the fixture has weapons that the classes of these trios can use"
        assert set(doc["items"]) <= pages
        for rows in doc["weapons"].values():
            assert all(row[1] in doc["items"] for row in rows)


def test_the_file_is_the_one_the_module_makes_for_the_item_table_of_the_results(built):
    table = json.loads((built.out.parent / "results" / "items.json").read_text(encoding="utf-8"))
    from trioforge import rules as rules_module
    import frozen

    rules = rules_module.load(frozen.RULES_FILE)
    pool = petgear.build_pool(table, rules, (0, 4, 10))
    doc = pets_file(built, "pal-shd-ber")
    made = json.loads(petgear.site_pets_json("pal-shd-ber", ("PAL", "SHD", "BER"), pool, pet_module.load(), (0, 4, 10), SimpleNamespace(release=doc["release"], license=doc["license"], attribution=doc["attribution"])))
    assert made == doc


def test_the_file_list_of_the_build_names_every_file_of_the_site(built):
    assets = build.page_code_files()
    items = build.item_page_keys(json.loads((built.out.parent / "results" / "items.json").read_text(encoding="utf-8")))
    listed = build.site_files([build.TrioFiles(slug, ("tank", "melee"), (0, 4, 10)) for slug in TRIOS], assets=assets, item_pages=items, item_letters=LETTERS, noindex=True, zone_pages=ZONES, item_use=USED)
    assert sorted(listed) == sorted(unhashed(name) for name in built.names)
    assert sum(1 for name in listed if name.endswith("/pets.json")) == 2


def test_a_trio_file_can_say_whether_it_has_a_pet_or_leave_it_to_its_classes():
    plain = build.TrioFiles("pal-mnk-ber", ("tank",), (0, 4, 10))
    assert f"data/pal-mnk-ber/{petgear.NAME}" not in plain.files()
    assert f"data/clr-shd-ber/{petgear.NAME}" in build.TrioFiles("clr-shd-ber", ("tank",), (0, 4, 10)).files()
    assert f"data/clr-shd-ber/{petgear.NAME}" not in build.TrioFiles("clr-shd-ber", ("tank",), (0, 4, 10), pets=False).files()
    assert f"data/pal-mnk-ber/{petgear.NAME}" in build.TrioFiles("pal-mnk-ber", ("tank",), (0, 4, 10), pets=True).files()


# ---- the code and the budgets ------------------------------------------------------------------------------------------------------


def test_the_code_of_the_section_is_a_chunk_of_its_own_that_no_page_loads(built):
    chunks = [name for name in built.names if re.fullmatch(r"assets/pets-[A-Z0-9]{8}\.js", name)]
    assert len(chunks) == 1
    page_script = next(name for name in built.names if re.fullmatch(r"assets/app-[A-Z0-9]{8}\.js", name))
    text = (built.out / page_script).read_text(encoding="utf-8")
    assert re.search(r'import\("\./' + re.escape(chunks[0].split("/")[1]) + r'"\)', text)  # (the page script names the chunk in a dynamic import...)
    assert not re.search(r'(?:from|import)\s*"\./pets-', text)  # (...and never in a static one)


def test_the_build_refuses_a_page_script_that_holds_the_code_of_the_section():
    meta = {"outputs": {"app.js": {"entryPoint": "app.js", "inputs": {"ui/pets.js": {}}, "imports": []}}}
    with pytest.raises(build.BuildError, match="pets"):
        build.check_pets_chunk(meta)
    with pytest.raises(build.BuildError, match="not in the build"):
        build.check_pets_chunk({"outputs": {"app.js": {"entryPoint": "app.js", "inputs": {}, "imports": []}}})
    build.check_pets_chunk({"outputs": {"app.js": {"entryPoint": "app.js", "inputs": {}, "imports": []}, "chunk.js": {"entryPoint": None, "inputs": {"ui/pets.js": {}}, "imports": []}}})


def test_the_sizes_of_the_files_are_reported_and_held_to_a_limit(built):
    assert build.LIMITS["pets"] <= 16 * 1024 and build.LIMITS["pets_gzip"] <= 5 * 1024
    sizes = built.summary.sizes
    assert 0 < sizes["largest_pets"] <= build.LIMITS["pets"] and 0 < sizes["largest_pets_gzip"] <= build.LIMITS["pets_gzip"]
    assert sizes["pets_files"] == 2
    files = {name: (built.out / name).read_bytes() for name in built.names if name.endswith("/pets.json")}
    big = {**files, "data/pal-shd-ber/pets.json": b"x" * (build.LIMITS["pets"] + 1)}
    with pytest.raises(build.BudgetError, match="pets.json"):
        build.check_budgets(
            {**{name: (built.out / name).read_bytes() for name in built.names}, **big},
            trio_pages=[f"trio/{slug}/index.html" for slug in TRIOS],
            first_load_assets={f"trio/{slug}/index.html": [name for name in built.names if re.fullmatch(r"assets/(?:site|boot|app)-[A-Z0-9]{8}\.(?:css|js)", name)] for slug in TRIOS},
        )


def test_the_lazy_budget_still_holds_with_the_chunk(built):
    sizes = built.summary.sizes
    assert sizes["lazy_chunk_js"] <= build.LIMITS["lazy_chunk_js"] and sizes["lazy_js"] <= build.LIMITS["lazy_total_js"]


# ---- the Rules page -----------------------------------------------------------------------------------------------------------------


def test_the_rules_page_lists_the_pet_facts_with_their_seals_without_touching_the_rules_file(built):
    page = parse((built.out / "rules" / "index.html").read_text(encoding="utf-8"))
    assert page.by_id("pets-rules-h").text() == "Pet gear"
    for fact in pet_module.load().facts:
        article = page.by_id(fact.id)
        assert article.tag == "article" and fact.title in article.text()
        assert content.SEALS[fact.seal][0] in article.text()
    open_ones = [fact.id for fact in pet_module.load().facts if fact.status == "open"]
    assert all("not known yet" in page.by_id(fact_id).text() and "Open" in page.by_id(fact_id).text() for fact_id in open_ones)
    assert "pets.classes" not in (REPO / "rules" / "rules.json").read_text(encoding="utf-8")  # (the file the kit math reads is as it was)


# ---- the contract of the browser tests of the section ------------------------------------------------------------------------------------
# tests-js/pets-page.test.mjs runs the page code against these committed files, as tests-js/exalt.test.mjs does against fixtures/site/contract-exalt: the baked page of a trio of the fixture that
# has a pet class (a copy of the fixture's trio named for one), the file the build writes for it, and what the section says for three tiers as text (``render_text``: the words and the order that the page code
# draws, which the test holds it to). Regenerate them with
#     TRIOFORGE_UPDATE_CONTRACT=1 python -m pytest pipeline/tests/test_site_pets_build.py -k contract

CONTRACT = REPO / "fixtures" / "site" / "contract-pets"
CONTRACT_TRIO = "pal-shd-ber"


def test_the_committed_contract_of_the_section_is_what_the_build_writes(built):
    import os

    doc = pets_file(built, CONTRACT_TRIO)
    files = {
        "trio-main.html": extract_main(html(built, CONTRACT_TRIO)),
        "data/pets.json": (built.out / "data" / CONTRACT_TRIO / "pets.json").read_text(encoding="utf-8"),
        **{f"text-{tier}.txt": petgear.render_text(doc, tier) + chr(10) for tier in (0, 4, 10, 7)},  # (7: a tier the file does not list, and says so)
    }
    if os.environ.get("TRIOFORGE_UPDATE_CONTRACT") == "1":
        for name, text in files.items():
            (CONTRACT / name).parent.mkdir(parents=True, exist_ok=True)
            (CONTRACT / name).write_text(text, encoding="utf-8", newline=chr(10))
    for name, text in files.items():
        assert (CONTRACT / name).is_file(), f"{name} is missing; run with TRIOFORGE_UPDATE_CONTRACT=1"
        assert (CONTRACT / name).read_text(encoding="utf-8") == text, f"{name} is stale; run with TRIOFORGE_UPDATE_CONTRACT=1"
    assert {p.relative_to(CONTRACT).as_posix() for p in CONTRACT.rglob("*") if p.is_file()} == set(files)
