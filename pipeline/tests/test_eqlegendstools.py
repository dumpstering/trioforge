"""The EQ Legends Tools source (p7nek): the pages of a zone and of its items, fetched politely and read as tooltips.

Nothing here touches the network: the fetch runs on a fake transport, clock and sleep, and the pages are saved copies under
``fixtures/eqlegendstools`` (the zone page of Nektropos Castle, and the item pages of Checkmate and Worn Great Blade).
"""

from __future__ import annotations

import gzip
import json
import urllib.parse
from datetime import date
from pathlib import Path

import pytest

from trioforge.data.normalize import validate_item
from trioforge.sources import eqlegendstools as eqlt
from trioforge.sources.http import FetchError, PoliteClient

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "eqlegendstools"
ZONE = (FIXTURES / "zone-nektropos-castle.html").read_text(encoding="utf-8")
CHECKMATE = (FIXTURES / "item-checkmate.html").read_text(encoding="utf-8")
BLADE = (FIXTURES / "item-worn-great-blade.html").read_text(encoding="utf-8")


# ---- the addresses: the only door a request goes through -------------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "https://eqlegendstools.com/zones/nektropos-castle/",
        "https://eqlegendstools.com/items/checkmate/",
        "https://eqlegendstools.com/items/the-unbreakable-word/",
    ],
)
def test_a_zone_page_and_an_item_page_are_allowed(url):
    assert eqlt.allowed_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://eqlegendstools.com/api/items/",  # robots.txt disallows /api/
        "https://eqlegendstools.com/api/",
        "https://eqlegendstools.com/scripts/app.js",  # ... and /scripts/
        "https://eqlegendstools.com/robots.txt",
        "https://eqlegendstools.com/",
        "https://eqlegendstools.com/items/",
        "https://eqlegendstools.com/zones/",
        "https://eqlegendstools.com/items/checkmate",  # (the trailing slash is part of the address)
        "https://eqlegendstools.com/items/checkmate/?x=1",
        "https://eqlegendstools.com/items/checkmate/#top",
        "https://eqlegendstools.com/items/Checkmate/",
        "https://eqlegendstools.com/items/../api/",
        "https://eqlegendstools.com/items/a/b/",
        "https://eqlegendstools.com/char-sheet/",
        "http://eqlegendstools.com/items/checkmate/",
        "https://www.eqlegendstools.com/items/checkmate/",
        "https://eqlegendstools.com:8443/items/checkmate/",
        "https://user@eqlegendstools.com/items/checkmate/",
        "https://eqlegendstools.com.evil.test/items/checkmate/",
        "https://eqlwiki.com/api.php",
        "ftp://eqlegendstools.com/items/checkmate/",
        "",
    ],
)
def test_nothing_else_is_allowed(url):
    assert not eqlt.allowed_url(url)


def test_the_client_refuses_an_address_the_caller_does_not_allow_and_sends_nothing():
    sent = []
    client = PoliteClient("ua", transport=lambda url, headers: sent.append(url) or (200, {}, b"x"), honour_robots=False)
    with pytest.raises(FetchError, match="address not allowed"):
        eqlt._get(client, "https://eqlegendstools.com/api/items/")
    assert sent == []


def test_a_redirect_is_refused_and_not_retried():
    sent = []

    def transport(url, headers):
        sent.append(url)
        return 302, {"Location": "https://eqlegendstools.com/api/"}, b""

    client = PoliteClient("ua", transport=transport, sleep=lambda s: None, honour_robots=False)
    with pytest.raises(FetchError, match="redirect refused"):
        eqlt._get(client, "https://eqlegendstools.com/items/checkmate/")
    assert sent == ["https://eqlegendstools.com/items/checkmate/"]


# ---- the zone page --------------------------------------------------------------------------------------------------------


def test_the_zone_page_lists_46_items_once_each_in_its_own_order():
    slugs = eqlt.zone_item_slugs(ZONE)
    assert len(slugs) == 46 == len(set(slugs))
    assert slugs[:3] == ["dark-ironbound-tome", "the-unbreakable-word", "worn-great-blade"]
    assert "checkmate" in slugs and "pyrosilk-robe" in slugs
    assert all(eqlt.allowed_url(eqlt.item_url(slug)) for slug in slugs)  # (a link is never followed to a path the site disallows)


def test_a_link_to_another_path_on_the_zone_page_is_not_an_item():
    page = '<a href="/items/ok-one/">a</a><a href="/api/items/x/">b</a><a href="/scripts/x/">c</a><a href="https://elsewhere.test/items/y/">d</a>'
    assert eqlt.zone_item_slugs(page) == ["ok-one"]


# ---- the zone pages we read: Nektropos Castle and the zones of Rulers of Kunark ---------------------------------------------

KUNARK = (
    "burning-woods", "cabilis", "charasis", "chardok", "city-of-mist", "crypt-of-dalnir", "dreadlands", "frontier-mountains", "kaesora", "karnors-castle",
    "kurns-tower", "lake-of-ill-omen", "mines-of-nurga", "sebilis", "skyfire-mountains", "swamp-of-no-hope", "temple-of-droga", "the-emerald-jungle",
    "the-field-of-bone", "the-overthere", "timorous-deep", "tomars-terrorfields", "trakanons-teeth", "veeshans-peak", "warsliks-woods",
)  # fmt: skip
NO_ITEMS_TODAY = (
    "cabilis", "crypt-of-dalnir", "frontier-mountains", "kaesora", "kurns-tower", "mines-of-nurga", "swamp-of-no-hope", "temple-of-droga", "the-emerald-jungle",
    "the-field-of-bone", "timorous-deep", "tomars-terrorfields", "trakanons-teeth", "warsliks-woods",
)  # fmt: skip


def test_the_zone_pages_are_nektropos_castle_and_the_25_zones_of_the_expansion_each_once():
    assert eqlt.ZONES[0] == "nektropos-castle" and sorted(eqlt.ZONES[1:]) == sorted(KUNARK) and len(set(eqlt.ZONES)) == len(eqlt.ZONES) == 26
    assert all(eqlt.allowed_url(eqlt.zone_url(zone)) for zone in eqlt.ZONES)  # (each is a page the site's robots.txt lets us ask for)


def test_the_docstrings_of_the_source_and_of_the_merge_say_the_zone_pages_we_read_and_not_one_page():
    from trioforge.data import eqlt_merge

    for module in (eqlt, eqlt_merge):
        assert "the zone pages we read" in module.__doc__ and "Rulers of Kunark" in module.__doc__, module.__name__


def test_the_zones_that_may_list_no_item_are_the_14_that_list_none_today_and_never_nektropos_castle():
    assert sorted(eqlt.MAY_LIST_NONE) == sorted(NO_ITEMS_TODAY) and len(eqlt.MAY_LIST_NONE) == 14
    assert set(eqlt.MAY_LIST_NONE) <= set(eqlt.ZONES) and "nektropos-castle" not in eqlt.MAY_LIST_NONE


# ---- an item page: the tooltip --------------------------------------------------------------------------------------------


def test_checkmate_gives_the_tooltip_the_flags_and_where_it_drops():
    item = eqlt.parse_item_page(CHECKMATE, "checkmate")
    assert item.name == "Checkmate" and item.flags_text == "Attunable" and item.upgrade_level == 0
    assert item.lines == [
        "Slot: EAR",
        "AC: 6 MANA: +5",
        "INT: +5 WIS: +5 CHA: +5",
        "SV MAGIC: +5 SV FIRE: +5",
        "Mana Regen: +2",
        "Focus Effect: Improved Damage III",
        "WT: 0.1 Size: TINY",
        "Class: WAR MNK ROG BER",
    ]
    assert item.drops == [{"zone": "Nektropos Castle", "npcs": ["The Game Master"]}]
    assert item.categories == ["Focus Effect Item", "BiS Gear Item"]


def test_checkmate_is_the_same_shape_of_item_as_a_wiki_item():
    built = eqlt.parse_item_page(CHECKMATE, "checkmate")
    from trioforge.data.eqlt_merge import build_item

    item = build_item(built)
    validate_item(item)
    assert item["slots"] == ["EAR"] and item["classes"] == ["WAR", "MNK", "ROG", "BER"]
    assert item["stats"] == {"AC": 6, "WIS": 5, "INT": 5, "CHA": 5, "MANA": 5, "MANAREG": 2}
    assert item["sv"] == {"FIRE": 5, "MAGIC": 5} and item["flags"] == ["attunable"]
    assert item["weight"] == 0.1 and item["size"] == "TINY"
    assert [(e["kind"], e["name"]) for e in item["effects"]] == [("focus", "Improved Damage III")]
    assert item["sources"]["drops"] == [{"zone": "Nektropos Castle", "npcs": ["The Game Master"]}]
    assert item["parse_warnings"] == [] and item["tier_rule"] == "drop"
    assert item["key"] == "rlt-checkmate" and item["wiki"] is None
    assert item["origin"] == {"source": "eqlegendstools", "slug": "checkmate", "overrides_wiki": False}


def test_a_weapon_has_its_weapon_fields_and_its_two_flags():
    built = eqlt.parse_item_page(BLADE, "worn-great-blade")
    assert built.flags_text == "Lore Equipped, No Trade"  # (the site separates flags with a middle dot; the statsblock with commas)
    assert built.drops == [{"zone": "Nektropos Castle", "npcs": ["C'Rate"]}]
    from trioforge.data.eqlt_merge import build_item

    item = build_item(built)
    validate_item(item)
    assert item["slots"] == ["PRIMARY"] and item["flags"] == ["lore", "no_trade"]
    assert item["weapon"] == {"skill": "2H Slashing", "dmg": 30, "delay": 45, "bonus": 30}
    assert item["stats"] == {"END": 50, "STR": 10, "STA": 10} and item["weight"] == 4.0 and item["size"] == "LARGE"
    assert item["classes"] == ["WAR", "PAL", "SHD", "BER"] and item["parse_warnings"] == []


# ---- what the page leaves out stays unknown ---------------------------------------------------------------------------------


def page_with(lines, flags="", note="Item stats shown at upgrade level 0."):
    items = "".join(f"<li>{line}</li>" for line in lines)
    return (
        '<html><body><main><aside class="tooltip-card"><p class="tooltip-title">Plain Ring</p>'
        f'<p class="tooltip-flags">{flags}</p><ul class="tooltip-lines">{items}</ul>'
        f'<p id="itemUpgradeNote" class="tooltip-upgrade-note">{note}</p></aside></main></body></html>'
    )


def test_a_page_with_no_weight_size_stats_or_level_makes_no_zeros():
    from trioforge.data.eqlt_merge import build_item, stated_fields

    parsed = eqlt.parse_item_page(page_with(["Slot: FINGER", "Class: ALL"]), "plain-ring")
    item = build_item(parsed)
    assert item["weight"] is None and item["size"] is None  # not 0, not MEDIUM
    assert item["stats"] == {} and item["sv"] == {} and item["weapon"] is None
    assert item["required_level"] is None and item["recommended_level"] is None and item["item_type"] is None
    assert item["flags"] == [] and item["sources"]["drops"] == [] and item["tier_rule"] == "fixed0"
    assert stated_fields(parsed) == {"slot", "class"}  # no race, no deity, no type: the page does not show them


def test_a_stat_the_page_shows_as_unknown_is_not_stored_as_zero():
    from trioforge.data.eqlt_merge import build_item

    parsed = eqlt.parse_item_page(page_with(["Slot: FINGER", "AC: ?", "HP: unknown", "WT: ? Size: ?", "Class: ALL"]), "plain-ring")
    item = build_item(parsed)
    assert item["stats"] == {} and item["weight"] is None and item["size"] is None
    assert item["parse_warnings"]  # (the statsblock parser says it could not read them; it does not make a number)


GAMBIT_LINES = ["Slot: PRIMARY", "Skill: 1H Piercing Atk Delay: 20", "DMG: 11 Dmg Bonus: 10", "Effect: Supernova (Combat) at Level 45", "Proc Rate: -75%", "WT: 3.5 Size: SMALL", "Class: ROG"]


def test_a_proc_rate_line_goes_into_the_effect_as_the_wiki_writes_it_and_is_no_unparsed_line():
    from trioforge.data.eqlt_merge import build_item
    from trioforge.effects.donors import parse_raw

    item = build_item(eqlt.parse_item_page(page_with(GAMBIT_LINES), "gamblers-gambit"))
    (effect,) = item["effects"]
    assert (effect["kind"], effect["name"]) == ("proc", "Supernova") and "Rate -75%" in effect["raw"]
    assert not any(w["code"] == "unparsed-line" for w in item["parse_warnings"])
    info = parse_raw(effect["raw"])
    assert info["rate_pct"] == -75 and info["cast_level"] == 45  # (the tooltip's "at Level 45" is a cast level, as on every other tooltip)


def test_a_proc_rate_line_with_no_effect_before_it_is_left_alone_and_a_plus_rate_reads_as_the_wiki_s_plus_rate():
    from trioforge.data.eqlt_merge import build_item
    from trioforge.effects.donors import parse_raw

    alone = build_item(eqlt.parse_item_page(page_with(["Slot: PRIMARY", "Proc Rate: -75%", "Class: ROG"]), "x"))
    assert alone["effects"] == [] and any(w["code"] == "unparsed-line" for w in alone["parse_warnings"])
    plus = build_item(eqlt.parse_item_page(page_with(["Slot: PRIMARY", "Effect: Spirit Strike (Combat) at Level 35", "Proc Rate: +50%", "Class: ROG"]), "y"))
    assert parse_raw(plus["effects"][0]["raw"])["rate_pct"] == 50


def test_a_proc_rate_line_after_an_effect_with_no_bracket_is_read_into_the_same_rate_field():
    from trioforge.data.eqlt_merge import build_item
    from trioforge.effects.donors import parse_raw

    for effect in ("Effect: Frostbite", "Effect: Frostbite at Level 45"):
        item = build_item(eqlt.parse_item_page(page_with(["Slot: PRIMARY", effect, "Proc Rate: -75%", "Class: ROG"]), "z"))
        (found,) = item["effects"]
        assert found["name"] == "Frostbite" and parse_raw(found["raw"])["rate_pct"] == -75, effect
        assert not any(w["code"] == "unparsed-line" for w in item["parse_warnings"]), effect
    unsigned = build_item(eqlt.parse_item_page(page_with(["Slot: PRIMARY", "Effect: Frostbite", "Proc Rate: 50%", "Class: ROG"]), "z"))
    assert parse_raw(unsigned["effects"][0]["raw"])["rate_pct"] == 50


def test_a_proc_rate_line_that_cannot_be_folded_is_never_dropped_silently():
    from trioforge.data.eqlt_merge import build_item

    above = build_item(eqlt.parse_item_page(page_with(["Slot: PRIMARY", "Proc Rate: -75%", "Effect: Frostbite (Combat)", "Class: ROG"]), "z"))
    assert any(w["code"] == "unparsed-line" for w in above["parse_warnings"])  # (the rate line stays a line the parser warns about)


def test_an_item_page_that_shows_another_upgrade_level_is_refused():
    with pytest.raises(eqlt.ParseError, match="upgrade level 3"):
        eqlt.parse_item_page(page_with(["Slot: EAR"], note="Item stats shown at upgrade level 3."), "x")


@pytest.mark.parametrize("page", ["", "<html></html>", "<p>not an item</p>", '<aside class="tooltip-card"></aside>'])
def test_a_page_with_no_tooltip_or_no_name_is_refused(page):
    with pytest.raises(eqlt.ParseError):
        eqlt.parse_item_page(page, "x")


def test_a_script_in_a_page_is_not_read_as_a_tooltip_line():
    page = page_with(["Slot: EAR", "Class: ALL"]).replace("<ul", '<script>document.write("<li>Slot: HEAD</li>")</script><ul')
    assert eqlt.parse_item_page(page, "x").lines == ["Slot: EAR", "Class: ALL"]


def test_the_drop_line_without_a_link_still_gives_the_zone_and_the_creature():
    item = eqlt.parse_item_page(page_with(["Slot: EAR", "Drops From: Some Zone: A Mob, Another Mob"]), "x")
    assert item.drops == [{"zone": "Some Zone", "npcs": ["A Mob", "Another Mob"]}]


def zone_link(slug: str, text: str) -> str:
    return f'<a class="source-zone-link" href="/zones/{slug}/">{text}</a>'


def test_a_drop_line_with_one_zone_link_gives_that_zone_and_its_creatures():
    line = f"Drops From: {zone_link('sebilis', 'Sebilis')}: A Mob, Another Mob"
    assert eqlt.parse_item_page(page_with(["Slot: EAR", line]), "x").drops == [{"zone": "Sebilis", "npcs": ["A Mob", "Another Mob"]}]


def test_a_drop_line_with_two_zone_links_is_two_drops_each_with_its_own_creatures_and_not_one_joined_zone():
    line = f"Drops From: {zone_link('karnors-castle', 'Karnor&#39;s Castle')}: First Boss; {zone_link('veeshans-peak', 'Veeshan&#39;s Peak')}: Second Boss"
    item = eqlt.parse_item_page(page_with(["Slot: EAR", "Class: ALL", line]), "x")
    assert item.drops == [{"zone": "Karnor's Castle", "npcs": ["First Boss"]}, {"zone": "Veeshan's Peak", "npcs": ["Second Boss"]}]
    assert item.lines == ["Slot: EAR", "Class: ALL"]  # (the drop line is no tooltip line)


def test_the_creatures_of_each_of_three_zone_links_stay_with_their_own_zone_and_a_link_with_no_creature_is_a_drop_with_none():
    line = (
        f"Drops From: {zone_link('a-zone', 'First Zone')}: One, Two; {zone_link('b-zone', 'Second Zone')}; "
        f"{zone_link('c-zone', 'Third Zone')}: The Third; "
    )
    item = eqlt.parse_item_page(page_with(["Slot: EAR", line]), "x")
    assert item.drops == [
        {"zone": "First Zone", "npcs": ["One", "Two"]},
        {"zone": "Second Zone", "npcs": []},
        {"zone": "Third Zone", "npcs": ["The Third"]},
    ]


def test_a_two_zone_tooltip_reaches_the_catalog_item_as_two_drops_in_the_order_of_the_page():
    from trioforge.data.eqlt_merge import build_item

    line = f"Drops From: {zone_link('karnors-castle', 'Karnor&#39;s Castle')}: First Boss; {zone_link('veeshans-peak', 'Veeshan&#39;s Peak')}: Second Boss"
    item = build_item(eqlt.parse_item_page(page_with(["Slot: EAR", "Class: ALL", line]), "two-zones"))
    validate_item(item)
    assert item["sources"]["drops"] == [{"zone": "Karnor's Castle", "npcs": ["First Boss"]}, {"zone": "Veeshan's Peak", "npcs": ["Second Boss"]}]


# ---- the fetch: pacing, the allow-list, the cache ---------------------------------------------------------------------------


class Site:
    """A fake transport that answers the zone page and the item pages from the fixtures, and keeps the time of each request."""

    def __init__(self):
        self.now = 0.0
        self.calls: list[tuple[float, str]] = []
        self.pages = {eqlt.zone_url("nektropos-castle"): ZONE}
        for slug in eqlt.zone_item_slugs(ZONE):
            self.pages[eqlt.item_url(slug)] = CHECKMATE.replace("Checkmate", slug.title()) if slug != "worn-great-blade" else BLADE

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds

    def __call__(self, url, headers):
        self.calls.append((self.now, url))
        assert headers["User-Agent"] == eqlt.USER_AGENT
        return 200, {}, gzip.compress(self.pages[url].encode("utf-8"))


def fetch(tmp_path, site=None, **kwargs):
    site = site or Site()
    client = PoliteClient(eqlt.USER_AGENT, transport=site, clock=site.clock, sleep=site.sleep, honour_robots=False)
    kwargs.setdefault("zones", ("nektropos-castle",))  # (these tests are about one zone page; the fetch of every zone of ZONES is further down)
    manifest = eqlt.run_fetch(client, tmp_path / "2026-10-25", date(2026, 10, 25), say=lambda text: None, **kwargs)
    return site, manifest


def test_the_fetch_asks_for_the_zone_and_each_item_once_a_second_and_nothing_else(tmp_path):
    site, manifest = fetch(tmp_path)
    assert manifest["items"] == 46 and len(site.calls) == 47
    assert all(eqlt.allowed_url(url) for _, url in site.calls)
    assert site.calls[0][1] == "https://eqlegendstools.com/zones/nektropos-castle/"
    starts = [start for start, _ in site.calls]
    assert all(later - earlier >= 1.0 for earlier, later in zip(starts, starts[1:]))  # at most one request a second
    paths = {urllib.parse.urlsplit(url).path.split("/")[1] for _, url in site.calls}
    assert paths == {"zones", "items"}


def test_the_user_agent_names_the_project_and_its_about_page():
    assert "TrioForge" in eqlt.USER_AGENT and "(+https://trioforge.app/about/;" in eqlt.USER_AGENT and "1 request/s" in eqlt.USER_AGENT


def test_a_rerun_of_the_same_folder_fetches_nothing_it_has(tmp_path):
    first, _ = fetch(tmp_path)
    second = Site()
    _, manifest = fetch(tmp_path, second)
    assert second.calls == [] and manifest["items"] == 46
    refreshed = Site()
    fetch(tmp_path, refreshed, refresh=True)
    assert len(refreshed.calls) == 47


def test_a_fetch_that_stopped_halfway_asks_only_for_what_is_missing(tmp_path):
    site, _ = fetch(tmp_path)
    raw = tmp_path / "2026-10-25" / "raw"
    (raw / "item-checkmate.html").unlink()
    (tmp_path / "2026-10-25" / "manifest.json").unlink()
    again = Site()
    fetch(tmp_path, again)
    assert [url for _, url in again.calls] == ["https://eqlegendstools.com/items/checkmate/"]


def test_the_manifest_is_written_last_and_names_the_pages(tmp_path):
    _, manifest = fetch(tmp_path)
    on_disk = json.loads((tmp_path / "2026-10-25" / "manifest.json").read_text(encoding="ascii"))
    assert on_disk == manifest and manifest["date"] == "2026-10-25" and list(manifest["zones"]) == ["nektropos-castle"]
    assert len(manifest["sha256"]) == 64


def test_a_zone_page_that_lists_no_item_is_an_error(tmp_path):
    site = Site()
    site.pages[eqlt.zone_url("nektropos-castle")] = "<html>no items</html>"
    with pytest.raises(FetchError, match="lists no items"):
        fetch(tmp_path, site)


def test_a_finished_fetch_reads_back_as_46_items(tmp_path):
    fetch(tmp_path)
    snapshot = eqlt.read_snapshot(tmp_path / "2026-10-25")
    assert len(snapshot.items) == 46 and snapshot.date == "2026-10-25" and snapshot.zones["nektropos-castle"][0] == "dark-ironbound-tome"


def test_pages_changed_after_the_manifest_was_written_are_refused(tmp_path):
    fetch(tmp_path)
    path = tmp_path / "2026-10-25" / "raw" / "item-checkmate.html"
    path.write_text(path.read_text(encoding="utf-8").replace("WIS: +5", "WIS: +8"), encoding="utf-8")
    with pytest.raises(eqlt.ParseError, match="not the ones the manifest"):
        eqlt.read_snapshot(tmp_path / "2026-10-25")


def test_a_page_sent_with_crlf_line_ends_reads_back_whole_and_a_rerun_gives_the_same_manifest(tmp_path):
    site = Site()
    site.pages[eqlt.item_url("checkmate")] = CHECKMATE.replace("\n", "\r\n")
    assert "\r\n" in site.pages[eqlt.item_url("checkmate")]
    _, manifest = fetch(tmp_path, site)
    snapshot = eqlt.read_snapshot(tmp_path / "2026-10-25")  # (the file is read back with its line ends made LF: the hash must have been made from the same text)
    assert snapshot.sha256 == manifest["sha256"] and len(snapshot.items) == 46
    _, again = fetch(tmp_path, Site())  # (the cached page is read, not fetched: the same text, the same hash)
    assert again["sha256"] == manifest["sha256"]


def test_an_unfinished_fetch_is_refused(tmp_path):
    fetch(tmp_path)
    (tmp_path / "2026-10-25" / "manifest.json").unlink()
    with pytest.raises(eqlt.ParseError, match="manifest.json"):
        eqlt.read_snapshot(tmp_path / "2026-10-25")


def test_the_command_fetches_into_the_folder_and_says_done(tmp_path, capsys, monkeypatch):
    site = Site()
    client = PoliteClient(eqlt.USER_AGENT, transport=site, clock=site.clock, sleep=site.sleep, honour_robots=False)
    monkeypatch.setattr(eqlt, "LOCK_PATH", tmp_path / "lock")
    monkeypatch.setattr(eqlt, "ZONES", ("nektropos-castle",))  # (the command reads the zones of the module when it runs: this test is about one zone page)
    assert eqlt.main(["fetch", "--out", str(tmp_path / "2026-10-25")], client=client, today=date(2026, 10, 25)) == 0
    assert "done: 46 items" in capsys.readouterr().out and len(site.calls) == 47


def test_the_command_exits_2_when_the_site_stops_answering(tmp_path, capsys, monkeypatch):
    client = PoliteClient(eqlt.USER_AGENT, transport=lambda url, headers: (404, {}, b""), sleep=lambda s: None, honour_robots=False)
    monkeypatch.setattr(eqlt, "LOCK_PATH", tmp_path / "lock")
    assert eqlt.main(["fetch", "--out", str(tmp_path / "x")], client=client) == 2
    assert "error:" in capsys.readouterr().err


# ---- every zone of ZONES: a zone that lists no item (the named ones) is saved and recorded empty; any other one stops the run ----


def empty_zone_page(zone: str) -> str:
    """A zone page that lists no item: the page of the zone (its canonical link names it) with nothing listed."""
    return f'<html><head><link rel="canonical" href="{eqlt.zone_url(zone)}"></head><body><h1>{zone}</h1><p>Nothing is listed here yet.</p></body></html>'


class EveryZoneSite(Site):
    """A fake transport for every zone of ZONES: Nektropos Castle as the saved page has it, the zones of MAY_LIST_NONE with a page that lists no item, and each other
    zone of the expansion with two items of its own (the saved item page of Checkmate under another name)."""

    def __init__(self):
        super().__init__()
        self.items_of: dict[str, list[str]] = {}
        for zone in eqlt.ZONES[1:]:
            if zone in eqlt.MAY_LIST_NONE:
                self.pages[eqlt.zone_url(zone)] = empty_zone_page(zone)
                continue
            slugs = [f"{zone}-helm", f"{zone}-ring"]
            self.items_of[zone] = slugs
            self.pages[eqlt.zone_url(zone)] = "<html><body>" + "".join(f'<a href="/items/{slug}/">{slug}</a>' for slug in slugs) + "</body></html>"
            for slug in slugs:
                self.pages[eqlt.item_url(slug)] = CHECKMATE.replace("Checkmate", slug.title())


def fetch_every_zone(tmp_path, site=None, **kwargs):
    site = site or EveryZoneSite()
    said: list[str] = []
    client = PoliteClient(eqlt.USER_AGENT, transport=site, clock=site.clock, sleep=site.sleep, honour_robots=False)
    manifest = eqlt.run_fetch(client, tmp_path / "2026-12-11", date(2026, 12, 11), say=said.append, **kwargs)
    return site, manifest, said


def test_the_fetch_of_every_zone_records_each_empty_zone_with_an_empty_list_saves_its_page_and_says_so(tmp_path):
    site, manifest, said = fetch_every_zone(tmp_path)
    assert list(manifest["zones"]) == list(eqlt.ZONES)  # (the order of ZONES; the manifest names every page it read)
    assert all(manifest["zones"][zone] == [] for zone in eqlt.MAY_LIST_NONE)
    assert manifest["zones"]["nektropos-castle"][0] == "dark-ironbound-tome" and manifest["zones"]["sebilis"] == ["sebilis-helm", "sebilis-ring"]
    assert manifest["items"] == 46 + 2 * (len(KUNARK) - len(eqlt.MAY_LIST_NONE))
    raw = tmp_path / "2026-12-11" / "raw"
    assert all((raw / f"zone-{zone}.html").is_file() for zone in eqlt.ZONES)  # (the empty pages are kept: a later run reads them, and read_snapshot compares them with the manifest)
    for zone in eqlt.MAY_LIST_NONE:
        assert any(zone in line and "no items" in line for line in said), zone
    assert sum(1 for _, url in site.calls if "/zones/" in url) == 26 and len(site.calls) == 26 + manifest["items"]
    assert "14 list no items" in said[-1] and said[-1].startswith(f"done: {manifest['items']} items from 26 zone page(s)")


def test_the_fetch_of_every_zone_reads_back_whole_and_the_empty_zones_stay_empty_in_the_snapshot(tmp_path):
    _, manifest, _ = fetch_every_zone(tmp_path)
    snapshot = eqlt.read_snapshot(tmp_path / "2026-12-11")
    assert snapshot.zones == manifest["zones"] and len(snapshot.items) == manifest["items"]
    assert [zone for zone, slugs in snapshot.zones.items() if not slugs] == [zone for zone in eqlt.ZONES if zone in eqlt.MAY_LIST_NONE]


def test_a_rerun_of_the_every_zone_folder_asks_for_nothing_it_has_the_empty_pages_included(tmp_path):
    _, first, _ = fetch_every_zone(tmp_path)
    again, second, _ = fetch_every_zone(tmp_path)
    assert again.calls == [] and second == first


def test_an_empty_zone_page_that_the_manifest_calls_empty_is_refused_when_it_lists_items_later(tmp_path):
    fetch_every_zone(tmp_path)
    path = tmp_path / "2026-12-11" / "raw" / "zone-cabilis.html"
    path.write_text('<html><a href="/items/a-new-item/">x</a></html>', encoding="utf-8")
    with pytest.raises(eqlt.ParseError, match=r"zone-cabilis\.html.*does not list the items the manifest says"):
        eqlt.read_snapshot(tmp_path / "2026-12-11")
    path.unlink()
    with pytest.raises(eqlt.ParseError, match=r"zone-cabilis\.html is missing"):
        eqlt.read_snapshot(tmp_path / "2026-12-11")


@pytest.mark.parametrize(
    "page",
    [
        "<html><body>down for maintenance</body></html>",  # (an error page that came with a 200)
        '<html><head><link rel="canonical" href="https://eqlegendstools.com/zones/sebilis/"></head></html>',  # (the page of another zone)
        '<html><head><link rel="canonical" href="https://eqlegendstools.com/zones/cabilis/extra/"></head></html>',
        '<html><head><link rel="alternate" href="https://eqlegendstools.com/zones/cabilis/"></head></html>',  # (not the canonical link)
    ],
)
def test_a_zone_that_may_list_none_is_kept_empty_only_when_the_page_is_that_zones_own(tmp_path, page):
    site = EveryZoneSite()
    site.pages[eqlt.zone_url("cabilis")] = page
    with pytest.raises(FetchError, match="lists no items and is not the page of that zone"):
        fetch_every_zone(tmp_path, site)
    folder = tmp_path / "2026-12-11"
    assert not (folder / "raw" / "zone-cabilis.html").exists() and not (folder / "manifest.json").exists()


def test_the_page_of_a_zone_is_told_by_its_canonical_link_in_either_order_of_the_attributes():
    assert eqlt.is_zone_page(empty_zone_page("cabilis"), "cabilis") and not eqlt.is_zone_page(empty_zone_page("cabilis"), "kaesora")
    assert eqlt.is_zone_page('<LINK HREF="https://eqlegendstools.com/zones/cabilis/" REL="canonical">', "cabilis")
    assert not eqlt.is_zone_page("", "cabilis") and not eqlt.is_zone_page("x" * (eqlt.MAX_PAGE_CHARS + 1), "cabilis")


def test_a_saved_empty_zone_page_that_is_no_longer_the_page_of_its_zone_is_refused_when_the_folder_is_read(tmp_path):
    fetch_every_zone(tmp_path)
    (tmp_path / "2026-12-11" / "raw" / "zone-cabilis.html").write_text("<html><body>down for maintenance</body></html>", encoding="utf-8")
    with pytest.raises(eqlt.ParseError, match=r"zone-cabilis\.html lists no items and is not the page of that zone"):
        eqlt.read_snapshot(tmp_path / "2026-12-11")


def test_a_zone_that_may_list_none_and_starts_to_list_items_is_picked_up_by_the_next_fetch(tmp_path):
    site = EveryZoneSite()
    site.pages[eqlt.zone_url("cabilis")] = '<html><a href="/items/cabilis-sash/">x</a></html>'
    site.pages[eqlt.item_url("cabilis-sash")] = CHECKMATE.replace("Checkmate", "Cabilis Sash")
    _, manifest, said = fetch_every_zone(tmp_path, site)
    assert manifest["zones"]["cabilis"] == ["cabilis-sash"] and not any("cabilis" in line and "no items" in line for line in said)
    assert "13 list no items" in said[-1]
    assert [item.slug for item in eqlt.read_snapshot(tmp_path / "2026-12-11").items].count("cabilis-sash") == 1


@pytest.mark.parametrize("zone", ["sebilis", "veeshans-peak", "nektropos-castle"])
def test_any_other_zone_that_lists_no_item_still_stops_the_run_and_nothing_of_it_is_kept(tmp_path, zone):
    site = EveryZoneSite()
    site.pages[eqlt.zone_url(zone)] = "<html><body>the layout changed</body></html>"
    with pytest.raises(FetchError, match="lists no items"):
        fetch_every_zone(tmp_path, site)
    folder = tmp_path / "2026-12-11"
    assert not (folder / "raw" / f"zone-{zone}.html").exists() and not (folder / "manifest.json").exists()
    assert not any("/items/" in url for _, url in site.calls)  # (the zone pages are all read before the first item page is asked for)


def test_the_zones_that_may_list_none_are_the_callers_to_name_and_a_zone_outside_them_is_not_one(tmp_path):
    site = EveryZoneSite()
    with pytest.raises(FetchError, match="lists no items"):
        fetch_every_zone(tmp_path, site, may_list_none=())  # (no zone may list none: the first of the 14 stops the run)
    _, manifest, _ = fetch_every_zone(tmp_path / "again", EveryZoneSite(), zones=("cabilis", "sebilis"))
    assert manifest["zones"] == {"cabilis": [], "sebilis": ["sebilis-helm", "sebilis-ring"]}


def test_the_command_reads_the_zones_of_the_module_when_it_runs_and_says_how_many_list_no_items(tmp_path, capsys, monkeypatch):
    site = EveryZoneSite()
    client = PoliteClient(eqlt.USER_AGENT, transport=site, clock=site.clock, sleep=site.sleep, honour_robots=False)
    monkeypatch.setattr(eqlt, "LOCK_PATH", tmp_path / "lock")
    assert eqlt.main(["fetch", "--out", str(tmp_path / "2026-12-11")], client=client, today=date(2026, 12, 11)) == 0
    assert "from 26 zone page(s)" in capsys.readouterr().out and sum(1 for _, url in site.calls if "/zones/" in url) == 26


# ---- the weekly sources check never asks this site -------------------------------------------------------------------------


def test_the_scheduled_check_does_not_import_or_name_this_source():
    script = (Path(__file__).resolve().parents[2] / "scripts" / "sources_check.py").read_text(encoding="utf-8").lower()
    assert "eqlegendstools" not in script  # (test_sources_check holds the same line: that script asks the wiki and EQL Tools and no one else)


# ---- the normal pipeline fetch picks the source up --------------------------------------------------------------------------


def test_the_wiki_fetch_runs_this_fetch_after_it_when_asked_and_not_otherwise(tmp_path, monkeypatch):
    from trioforge.sources import eqlwiki

    calls = []
    monkeypatch.setattr(eqlwiki, "run_fetch", lambda *args, **kwargs: calls.append("wiki"))
    monkeypatch.setattr(eqlwiki, "LOCK_PATH", tmp_path / "wiki.lock")
    monkeypatch.setattr(eqlt, "main", lambda argv, **kwargs: calls.append(("eqlegendstools", argv)) or 0)
    assert eqlwiki.main(["fetch", "--out", str(tmp_path / "w")], client=object(), today=date(2026, 10, 25)) == 0
    assert calls == ["wiki"]
    assert eqlwiki.main(["fetch", "--out", str(tmp_path / "w"), "--eqlegendstools-out", str(tmp_path / "e")], client=object(), today=date(2026, 10, 25)) == 0
    assert calls[1:] == ["wiki", ("eqlegendstools", ["fetch", "--out", str(tmp_path / "e")])]


# ---- the fix round: a page that cannot be trusted stops the fetch ------------------------------------------------------------


def test_a_page_without_the_upgrade_level_note_is_refused_and_the_error_names_the_page():
    page = page_with(["Slot: EAR", "Class: ALL"]).replace('<p id="itemUpgradeNote" class="tooltip-upgrade-note">Item stats shown at upgrade level 0.</p>', "")
    with pytest.raises(eqlt.ParseError, match=r"plain-ring.*upgrade level"):
        eqlt.parse_item_page(page, "plain-ring")


def test_a_note_that_names_no_level_is_refused():
    with pytest.raises(eqlt.ParseError, match="upgrade level"):
        eqlt.parse_item_page(page_with(["Slot: EAR"], note="Item stats shown."), "x")


def test_the_upgrade_note_of_level_zero_is_accepted_and_another_level_names_the_page():
    assert eqlt.parse_item_page(page_with(["Slot: EAR"]), "x").upgrade_level == 0
    with pytest.raises(eqlt.ParseError, match=r"x.*level 2"):
        eqlt.parse_item_page(page_with(["Slot: EAR"], note="Item stats shown at upgrade level 2."), "x")


def test_a_zone_page_with_no_item_link_is_not_written_to_the_cache(tmp_path):
    site = Site()
    site.pages[eqlt.zone_url("nektropos-castle")] = "<html>no items</html>"
    with pytest.raises(FetchError, match="lists no items"):
        fetch(tmp_path, site)
    assert not (tmp_path / "2026-10-25" / "raw" / "zone-nektropos-castle.html").exists()
    assert not (tmp_path / "2026-10-25" / "manifest.json").exists()


def test_an_item_page_that_cannot_be_read_stops_the_fetch_before_it_is_cached_and_no_manifest_is_written(tmp_path):
    site = Site()
    site.pages[eqlt.item_url("checkmate")] = "<html><body>maintenance</body></html>"
    with pytest.raises(eqlt.ParseError, match="checkmate"):
        fetch(tmp_path, site)
    folder = tmp_path / "2026-10-25"
    assert not (folder / "manifest.json").exists() and not (folder / "raw" / "item-checkmate.html").exists()


def test_the_command_exits_2_for_a_page_that_cannot_be_read(tmp_path, capsys, monkeypatch):
    site = Site()
    site.pages[eqlt.item_url("checkmate")] = "<html></html>"
    client = PoliteClient(eqlt.USER_AGENT, transport=site, clock=site.clock, sleep=site.sleep, honour_robots=False)
    monkeypatch.setattr(eqlt, "LOCK_PATH", tmp_path / "lock")
    monkeypatch.setattr(eqlt, "ZONES", ("nektropos-castle",))  # (this fake site answers that one zone page)
    assert eqlt.main(["fetch", "--out", str(tmp_path / "2026-10-25")], client=client) == 2
    assert "checkmate" in capsys.readouterr().err and not (tmp_path / "2026-10-25" / "manifest.json").exists()


# ---- the sentence that says an item cannot be upgraded ---------------------------------------------------------------------

CURIO = (FIXTURES / "item-curio-of-rage.html").read_text(encoding="utf-8")  # (cut down to the tooltip: its note says it cannot be upgraded beyond base rank 0 or turned into an exaltation)
TRINKET = (FIXTURES / "item-juggernauts-trinket.html").read_text(encoding="utf-8")  # (the note says "This item cannot be upgraded beyond base rank 0.")


def test_the_note_of_an_item_that_cannot_be_upgraded_is_read_as_a_boolean():
    assert eqlt.parse_item_page(TRINKET, "juggernauts-trinket").no_upgrade is True
    assert eqlt.parse_item_page(CURIO, "curio-of-rage").no_upgrade is True


def test_an_ordinary_item_page_says_nothing_of_the_kind():
    assert eqlt.parse_item_page(CHECKMATE, "checkmate").no_upgrade is False
    assert eqlt.parse_item_page(BLADE, "worn-great-blade").no_upgrade is False


def test_the_sentence_is_read_where_the_site_puts_it_and_tolerates_case_spaces_and_the_full_stop():
    note = '<p class="tooltip-upgrade-note item-restriction-note">{}</p>'
    plain = TRINKET.replace(note.format("This item cannot be upgraded beyond base rank 0."), "")
    assert eqlt.parse_item_page(plain, "juggernauts-trinket").no_upgrade is False
    for text in ("THIS ITEM  CANNOT BE\n UPGRADED beyond base rank 0", "This item cannot be upgraded beyond base rank 0", "this item cannot be upgraded"):
        changed = plain.replace('</aside>', note.format(text) + "</aside>", 1)
        assert eqlt.parse_item_page(changed, "juggernauts-trinket").no_upgrade is True, text


def test_a_limit_is_no_restriction_that_the_item_cannot_be_upgraded():
    note = '<p class="tooltip-upgrade-note item-restriction-note">{}</p>'
    plain = TRINKET.replace(note.format("This item cannot be upgraded beyond base rank 0."), "")
    for text in ("This item cannot be upgraded beyond rank 4.", "This item cannot be upgraded past +4.", "This item cannot be upgraded to rank 5.", "This item cannot be upgraded higher than rank 4."):
        changed = plain.replace('</aside>', note.format(text) + "</aside>", 1)
        assert eqlt.parse_item_page(changed, "juggernauts-trinket").no_upgrade is False, text
    for text in ("This item cannot be upgraded beyond rank 0.", "This item cannot be upgraded beyond base rank 0 or turned into an exaltation.", "This item cannot be upgraded beyond +0.", "This item cannot be upgraded."):
        changed = plain.replace('</aside>', note.format(text) + "</aside>", 1)
        assert eqlt.parse_item_page(changed, "juggernauts-trinket").no_upgrade is True, text


def test_the_sentence_is_not_read_from_another_place_of_the_page():
    # a line of the tooltip, or a paragraph that is not the restriction note, may say anything: only the note of the site counts
    in_line = CHECKMATE.replace("<li>Slot: EAR</li>", "<li>Slot: EAR</li><li>This item cannot be upgraded beyond base rank 0.</li>", 1)
    assert eqlt.parse_item_page(in_line, "checkmate").no_upgrade is False
    elsewhere = CHECKMATE.replace("</main>", "<p>This item cannot be upgraded beyond base rank 0.</p></main>", 1)
    assert eqlt.parse_item_page(elsewhere, "checkmate").no_upgrade is False


def test_the_page_that_cannot_be_upgraded_still_gives_its_tooltip_to_the_statsblock_parser():
    item = eqlt.parse_item_page(TRINKET, "juggernauts-trinket")
    assert item.name == "Juggernaut's Trinket" and item.upgrade_level == 0
    assert item.lines[:2] == ["Slot: RANGE", "AC: +75"] and "Class: WAR PAL RNG SHD MNK BER" in item.lines
    assert all("cannot be upgraded" not in line for line in item.lines)
    assert eqlt.to_parsed_page(item).no_upgrade is True
    assert eqlt.to_parsed_page(eqlt.parse_item_page(CHECKMATE, "checkmate")).no_upgrade is False
