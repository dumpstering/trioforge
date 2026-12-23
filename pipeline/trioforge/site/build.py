"""Build the static site::

    python -m trioforge.site.build --results build/results --out site/dist [--noindex]

reads the precompute's results (``build/results/<trio>/``, through :mod:`trioforge.site.data` only), the rules file, the
sources manifest and the changelog, and writes a folder Cloudflare Pages can serve:

* ``index.html`` and one page each for the trios, ``/rules/``, ``/sources/``, ``/about/`` and ``/changelog/``. The trio
  page has its default answer baked in, so it reads without JavaScript, and the home page lists the page of every trio in its own markup (folded into an expander when there are many), so
  that the pages are found without a script. ``404.html`` is the page for an address with no
  file (Cloudflare Pages answers 404 with it; without one it answers every unknown address with the home page and a 200). It has a script of its own in place of the page script
  (``assets/notfound-<HASH>.js``, made of three files and checked by :func:`check_notfound_script`) that takes an address of a trio in another order, case or form to the page of the trio, from
  the list of the build in the page (``data-trios``), keeping the query and the fragment. The page has no data for the page counter and none of the code that takes a kit link out of the address, since
  it hands that address on, and it gives a policy of its own (:data:`NOTFOUND_POLICY`, a meta element in its head: no script of another site and no connection of any kind, whoever
  put the script there); :func:`check_budgets` holds all three to the file;
* ``trios/index.html`` and ``data/trios.json``: the trio finder, which lists every trio page in its own markup (so that it works without a script) and filters and sorts it from the table of what the sixteen
  classes can do (``rules/capabilities.json``, :mod:`trioforge.capabilities`) and of the gear totals of each trio's best kits (:mod:`trioforge.site.trios`); the closed section "What this trio can do" of each trio
  page reads the same table when it is opened. The page code of both is a chunk of its own (:func:`check_finder_chunks`), the table a data file fetched on use, held to limits of its own (:data:`LIMITS`);
* ``item/<key>/index.html``: the page of each item that has one, which is every wearable whose evidence level in the item table of the results is strict or wiki
  (:func:`item_page_keys`; a disputed or a hidden item has none, and nothing links to it). It is a static page with its tables of tiers in it, worked out by ``at_tier``,
  of at most 24 KB raw and 7 KB gzipped (``LIMITS``: 16 KB and 5 KB until the page said every place the item comes from, 22 KB raw until the largest page of the real catalog needed more), that loads nothing but the stylesheet and the scripts every page loads (:func:`check_budgets` holds both). The names in
  Wear this on a trio page and the rows of the sources page link to the pages that exist;
* ``search/index.html``, ``items/index.html``, ``items/<letter>/index.html`` and ``data/search.json`` (:mod:`trioforge.site.search`): the search of the whole site. Every page has a search box in its header, a plain form
  (a GET to ``/search/``, which the policy's ``form-action 'self'`` allows) that the page script makes a combobox the first time it is used, by loading its code (a chunk of its own, ``search-<HASH>.js``: :func:`check_search_chunk`)
  and the index (``data/search.json``: the items that have a page, and the zones and creatures they drop in, held to ``search_index`` and ``search_index_gzip`` of :data:`LIMITS`). The page of the search says that search needs
  scripts and lists the two ways to read on (the trios, and the items A to Z); the A to Z list is a static page for the list and one for each letter, every item linked and a new one marked for the spoiler filter. The sitemap lists
  every item page and the list (:func:`render_sitemap`: at most 50,000 addresses), and not the page of the search;
* ``zone/<slug>/index.html`` and ``zones/index.html``: the page of each zone that is a source of an item that has a page (:mod:`trioforge.site.zones`: what drops, is sold, is given or is foraged there, by creature, vendor and
  quest, the items that published best kits wear first; the address is :func:`trioforge.site.slugs.zone_slug` of the zone's name) and the index of them. They load what every page loads and nothing else; the control For my trio
  (``static/ui/zone.js``) is code loaded after the page has started. The page of an item says in one sentence whether kits wear it and for whom (:mod:`trioforge.site.reverse`, the reverse index of the published best kits, made once for the
  build), has a table of the kits by build and tier, and fetches the file of its trios when its detail is opened: ``data/item/<key>.json``, one for each item that some kit names, and ``data/<trio>/marks.json``, one for each trio,
  which a zone page fetches when the visitor chooses their trio;
* ``social/<trio>.png`` and ``social/default.png``: the pictures that a chat or a post shows for a link (:mod:`trioforge.site.cards`, 1200 by 630 pixels, a palette PNG of some 15 KB, drawn with the standard library):
  one for each trio page, with the names of its three classes, and one for every other page. The tags of a card (Open Graph and the card of Twitter, in the head of every page that has a canonical address) name them
  by their address on the production site. Each has a budget of its own (:data:`LIMITS` ``social_image``, and ``social_total`` for all of them) and is no part of the art of the page;
* ``data/<trio>/<evidence>-<buffs>.json``, ``data/<trio>/runnerups/<role>.json`` (one file for each role, with every tier of the run in it:
  the page reads the tier from it) and ``robust.json``: what the page code fetches when a switch changes, in the compact format of
  :mod:`trioforge.site.data` (the results files themselves are never published);
* ``data/item-icons.json``: the picture of every item of the item table (a character for each, in the table's order, and the SHA-256 of the table's file), which the page code reads for the
  rows it draws from an answer of the optimizer, whose items may be any of the table; a shard carries the same for its own items (:func:`item_icons`: the rule is
  :func:`trioforge.site.itemicon.icon_name`, and the categories of the armor come from the catalog the results were made from, which the build reads from ``derived/``);
* ``data/spoilers.json``: the sorted keys of the new items of the item table and the release they were made for (:mod:`trioforge.site.newitems`: what is new is worked out from the catalog the results were
  made from, the zone table of the rules and the quest table beside the catalog, by the definition in ``new_content.json``). The page code fetches it only while the spoiler filter is on, to hide the rows it draws;
  the pages themselves are marked by the build (``data-new``), and a build without the item catalog has no new item;
* ``data/presets.json``: the presets of the control "What should this kit be good at?" (a name, a sentence and the multipliers each sets, for each build it is offered for: :mod:`trioforge.site.presets`, from the committed
  ``presets.json`` beside it). The page code fetches it when it draws the control, and the Rules page lists the same presets with their multipliers;
* ``assets/``: the stylesheet and the page code, bundled by esbuild into content-hashed files. The code of the Upgrade section (the parser of the
  inventory dump, the matcher, the readers of the item table and the picker) is a chunk of its own, ``upgrade-input-<HASH>.js``, which the page code
  imports the first time the section is used and which no page loads by itself: the budget of a first load counts the page code and the stylesheet only,
  and the build refuses a split that would make the page code import a chunk at once (:func:`check_page_script`). The panel of a kit that came in a link
  and the decoder of the link are another chunk, ``shared-kit-<HASH>.js``, which the section imports (by a dynamic import) only when a kit link is opened;
  the build refuses a section chunk that holds either or imports them at once. What the two chunks share, esbuild writes as a ``chunk-<HASH>.js``
  that the section's chunk imports. The sliders of the Weights assumption and the answers for the settings the shards lack (the full raid, the Enchanter, a slider moved) are
  a third, ``weights-<HASH>.js``, which the page code imports the first time the assumption is opened or one of those choices is used, or when the address asks for one
  (:func:`check_weights_chunk` refuses a page script that holds it). The code loaded on first use (those chunks, or
  every chunk under ``assets/`` that no page loads by itself) is held apart from the first load: each chunk (its script and the stylesheet esbuild writes beside it) has
  100 KB raw and 40 KB gzipped of its own, and all the chunks together 320 KB raw. All the JavaScript the build writes is the first load, the code loaded on first use, or the
  optimizer's client, worker and evaluator: any other script is refused;
* ``assets/engine/`` and ``engine-manifest.json``: the optimizer, which no page loads on its first view. Its client (the page's side) and
  its worker (with the solver) are bundled as modules, the solver's WebAssembly is copied under a hash of its content, and the manifest
  names the three with their sizes and lists the trios and levels a request may name. A fourth script is there for a page that opens a
  kit link: ``kitvalue-<HASH>.js``, the evaluator of a shared kit (a bundle of its own, which the optimizer's client does not carry, with a
  budget of its own), listed in the manifest with its sizes and the SHA-256 the page checks it by before it runs it. The page and the worker both take every address
  from the manifest and from nowhere else. The manifest is the one file whose name is the same in every release, so it is outside
  ``assets/`` (which is kept for a year): it is asked for again on every visit, and so a release is seen at once. ``engine-trios/<trio>.json``
  is the manifest of a trio (the bundles of its levels), also outside ``assets/``, for the same reason, and with the same caching: the
  worker fetches the one of the trio a request names;
* ``assets/engine/data/``: what the optimizer's worker reads to work out an answer for a visitor's own gear, the two files the
  precompute writes for the purpose (:mod:`trioforge.precompute.engine`): the item table (``items-<HASH>.json``, every wearable of the
  catalog) and, for each trio and level, its bundle (``<trio>-l<level>-<HASH>.json``: profiles, buff sets, constants, tier and weapon
  rules). They are the results' own files, byte for byte, under the first 16 digits of their SHA-256 in capitals. **Manifest version 2**
  lists the item table, ``"items": {path, bytes, gzip, sha256}``, the release of the data (``"data_release"``, ``"rules_version"``) and, for
  each trio, only its levels, ``"trios": {"<trio>": [50]}``: the main manifest stays small however many trios there are (the page and the
  worker refuse one over 64 KB). The bundles are in the manifest of the trio, ``{version, data_release, rules_version, trio, bundles:
  {"50": {path, bytes, gzip, sha256}}}``, a bundle for each level the trio lists and for no other, in the release of the main one. The
  worker checks the type, the size and the SHA-256 of what it fetches against the manifests before it parses a byte. The build refuses a
  bundle over 64 KB, an item table over 4 MB (512 KB gzipped), a main manifest over 64 KB and a manifest of a trio over 8 KB, naming the file;
* ``_headers`` (the committed ``site/_headers``, plus ``X-Robots-Tag: noindex`` in its first block for a ``--noindex``
  build), ``robots.txt`` and, for an indexable build, ``sitemap.xml``;
* two things that a build makes only when it is asked to (neither is committed, and neither name nor token is in the repository): with an **analytics token**
  (``--analytics-token`` or ``$TRIOFORGE_ANALYTICS_TOKEN``: 32 lower-case hex characters, Cloudflare Web Analytics) every page but the 404 page carries the token as inert data, a
  ``<meta name="trioforge-counter">`` in its head (no page has a script for the counter: the page script adds it, once, to a page that was opened with no kit link), and the header policy names the two
  hosts of the counter (:func:`counter_meta`, :data:`ANALYTICS_CSP`, :func:`check_counter`); with a **Search Console file name** (``--google-verification`` or ``$TRIOFORGE_GOOGLE_VERIFICATION``:
  ``google`` and 16 hex digits and ``.html``) the file of that name is written at the site root with the one line Google expects. Without a token the pages carry no data and no mark of a counter and
  the header names no host; the page script is the same file in both builds and does nothing without the data.

The number of files is a budget as well: Cloudflare Pages takes at most 20,000, and the build refuses a site of more than 15,000
(:data:`LIMITS`). :func:`site_files` gives the exact list of the files of a site from what the build is given (the trios with their roles and
tier scopes, the item pages, the page code), so that the full grid of 560 trios is counted the way a build of three is, and a test holds
the list to the files that a build really writes.

Everything is made in memory and checked (the page budgets included) before a single file is written, and the output
folder is replaced only if it is empty or an earlier build of this program (a marker file beside the folder says so; the
folder itself is what Pages serves and holds nothing but the site). It is replaced whole or not at all: the files are
written into a folder beside it, which takes its place when it is complete, so a build that stops part way leaves the old
output as it was. A link (symbolic link or junction) in the output folder, or as the folder, is refused. Exit status 0 on
success; 2 with one line on stderr when the build is refused.

Two builds are refused outright. **An indexable build needs ``--owner``**, the GitHub account that owns the project's
repository, because the report links point at its issues; a preview (``--noindex``) needs none, and without one no page
links to a repository ("Reports open when the project is public" stands in the footer and on the about page). The word
OWNER, which the repository files use until the project has an account, is a real account of someone else and is refused in
every build. **An indexable build refuses partial results**: a narrowed precompute run (a few races or roles; the tiers of a
run are its scope and not a narrowing) can only make a preview, and a preview says so on every page. **It also refuses a trio whose shards
have other tiers than a full run of it** (+0, +4 and +10, +11 too where the rules say it is the top tier, or every tier for PAL/MNK/BER: :func:`check_scope`), since a run of any tiers is a
full one and nothing else in the results says that it was short; a preview takes any scope. The command line has no option for a scope: only a
caller of :func:`build` (a test of a sample, the check of a release) can name one.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import contextlib
import datetime
import functools
import gzip
import hashlib
import html as html_module
import json
import math
import multiprocessing
import os
import pickle
import posixpath
import re
import secrets
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlencode
from xml.sax.saxutils import escape as xml_escape

import jinja2

from trioforge import capabilities as capabilities_module
from trioforge import pets as pets_module
from trioforge import rules as rules_module
from trioforge import scope as tier_scope
from trioforge.classes import CLASS_CODES, CLASS_NAMES
from trioforge.site import art, cards, content, data, glossary, itemicon, newitems, petgear, presets, reverse, search, season, view, zones
from trioforge.site import trios as finder

__all__ = [
    "ASSET_CACHE",
    "ATTRIBUTION",
    "LICENCE_NAME",
    "LICENCE_SENTENCE",
    "MANIFEST_FILE",
    "MANIFEST_MAX_LEVEL",
    "MANIFEST_MAX_LEVELS",
    "MANIFEST_MAX_TRIOS",
    "REPORT_VIEW",
    "BudgetError",
    "BuildError",
    "ANALYTICS_CSP",
    "ANALYTICS_ENV",
    "ANALYTICS_SCRIPT_SRC",
    "CSP",
    "DISCLAIMER",
    "ENGINE_DATA_DIR",
    "EngineAssets",
    "EngineData",
    "EngineFile",
    "SiteBuild",
    "TrioFiles",
    "build",
    "VERIFICATION_ENV",
    "COUNTER_META",
    "check_analytics_token",
    "counter_meta",
    "check_counter",
    "check_budgets",
    "check_file_budget",
    "check_verification_file",
    "check_scope",
    "check_default_tier",
    "check_scopes",
    "page_code_files",
    "check_engine_data",
    "check_manifest_sizes",
    "check_notfound_script",
    "check_owner",
    "check_bundle_inputs",
    "check_page_script",
    "check_browse_chunks",
    "check_exalt_chunk",
    "check_search_chunk",
    "check_finder_chunks",
    "check_pets_chunk",
    "check_presets_chunk",
    "check_weights_chunk",
    "credit_of",
    "default_jobs",
    "attribution_parts",
    "home_context",
    "main",
    "make_env",
    "marker_path",
    "notfound_context",
    "render_manifest",
    "render_trio_manifest",
    "eqlt_item_rows",
    "revision_rows",
    "site_files",
    "trio_manifest_name",
    "FIXED_PAGES",
    "HASH_PLACEHOLDER",
    "HOME_LIST_OPEN",
    "ITEM_PAGE_LEVELS",
    "LIMITS",
    "NOTFOUND_INPUTS",
    "NOTFOUND_POLICY",
    "NOT_FOUND_LISTED",
    "TRIO_MANIFEST_DIR",
    "WEARABLE_SLOTS",
    "item_page_keys",
]

REPO_ROOT = Path(__file__).resolve().parents[3]
#: the zone table of the rules (``rules/zone-aliases.json``), which says which client zones a wiki zone name is: what the set of new items is worked out with (:func:`new_item_keys`)
DEFAULT_ZONE_ALIASES = REPO_ROOT / "rules" / "zone-aliases.json"
DEFAULT_HAND_LISTS = REPO_ROOT / "rules" / "hand-lists.json"  # the hand lists the catalog was made with: the spoiler filter reads the keys of the source overrides from them, as the ladder does
#: the catalog the results were made from (the file whose SHA-256 the fingerprint of the item table is made from): the pictures of armor are read from its fashion categories
DEFAULT_CATALOG = REPO_ROOT / "derived" / "catalog.json"
SITE_DIR = Path(__file__).resolve().parent
TEMPLATES = SITE_DIR / "templates"
STATIC = SITE_DIR / "static"

#: the solver package (npm ``highs``, pinned in package.json): its WebAssembly is copied into the site, its loader is bundled into the worker
HIGHS_PACKAGE = REPO_ROOT / "node_modules" / "highs" / "package.json"
HIGHS_WASM = REPO_ROOT / "node_modules" / "highs" / "build" / "highs.wasm"
ENGINE_DIR = "assets/engine"
#: the files the optimizer's worker reads for a visitor's own gear (the item table and the bundles): hashed, like everything under assets/
ENGINE_DATA_DIR = f"{ENGINE_DIR}/data"
#: the script that runs the browser engine's own readers on the data files (see :func:`check_engine_data`)
CHECK_SCRIPT = SITE_DIR / "check_engine_data.mjs"
#: the optimizer's list of files. Its name is the same in every release, so it is not under assets/ (the folder that is kept for a
#: year, see :data:`ASSET_CACHE`): at this fixed address it keeps the host's default and is asked for again on every visit.
#: static/engine/manifest.js has the same address.
MANIFEST_FILE = "engine-manifest.json"
#: the manifest of each trio (``engine-trios/<trio>.json``, the bundles of its levels): a file of its own, at a fixed address beside the main
#: manifest and outside /assets/ for the same reason; static/engine/manifest.js builds the address the same way
TRIO_MANIFEST_DIR = "engine-trios"
#: the counts the browser's reader of the manifest accepts (static/engine/manifest.js MANIFEST_LIMITS; a test holds them equal)
MANIFEST_MAX_TRIOS = 5000
MANIFEST_MAX_LEVELS = 8
MANIFEST_MAX_LEVEL = 100

DEFAULT_SITE_URL = "https://trioforge.app"
REPOSITORY = "trioforge"  # the name of the project's repository; the account that owns it is given with --owner
#: the marker of a build folder is a file beside it, ``<folder>.trioforge-build``: the folder is what Pages serves and every file
#: in it is public. Earlier builds put ``.trioforge-build`` inside the folder; one of those is still taken as a build to replace.
MARKER_SUFFIX = ".trioforge-build"
LEGACY_MARKER = ".trioforge-build"
#: the folders a build makes beside the output folder while it writes (and keeps the old output in while it removes it): git ignores them
TEMP_SUFFIX = ".trioforge-tmp"
#: the repository files wrote OWNER where the account will go, and that is a real account of someone else
PLACEHOLDER_OWNER = "owner"
#: a GitHub account name: letters, digits and single hyphens, no hyphen at either end, 39 characters at most
_OWNER = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}")
#: what the footer and the contact text say when there is no account to link to
REPORTS_NOT_OPEN = "Reports open when the project is public"

#: shown in every footer, and on the about and sources pages (the same words as NOTICE.md and LICENSE-DATA)
DISCLAIMER = (
    "TrioForge is a fan project, not affiliated with or endorsed by Daybreak Game Company. "
    "EverQuest is a registered trademark of Daybreak Game Company LLC."
)
#: the one attribution text of the site, in every footer, on the sources page, in LICENSE-DATA and in every data file. It credits
#: the wiki, which the items come from, and EQL Tools, whose quest data gives the zones of the quest items in the source column.
ATTRIBUTION = (
    "Item data adapted from eqlwiki.com (CC BY-SA 4.0) by the eqlwiki contributors; "
    "quest giver data compiled by EQL Tools (CC BY-SA 4.0) from eqlwiki; "
    "changes: parsed, normalized, filtered, tier-scaled"
)
#: the names in ATTRIBUTION that the footer and the sources page link, and where to
LICENCE_URL = "https://creativecommons.org/licenses/by-sa/4.0/legalcode"
ATTRIBUTION_LINKS = (
    ("eqlwiki.com", "https://eqlwiki.com/"),
    ("EQL Tools", "https://eqltools.com/sources"),
    ("CC BY-SA 4.0", LICENCE_URL),
)
#: the name of the data licence in the data files
LICENCE_NAME = "CC BY-SA 4.0"
#: what the footer says about the licences; LICENSE-DATA has the same sentences, word for word (a test says so): the data is
#: CC BY-SA 4.0 except what comes from Daybreak's own files
LICENCE_SENTENCE = (
    "The site's data is licensed CC BY-SA 4.0, except the game facts read from Daybreak Game Company's files, "
    "which are Daybreak's and fall outside that licence. The code is licensed MIT."
)

#: the content security policy of the site: no host but its own, and a form may send only to the site (the search box of every page is a plain form to /search/). site/_headers must carry exactly this; a build with an analytics token (:data:`ANALYTICS_CSP`) adds the two hosts of the beacon.
CSP = (
    "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; connect-src 'self'; img-src 'self' data:; "
    "style-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'; "
    "require-trusted-types-for 'script'; trusted-types trioforge"
)

#: Cloudflare Web Analytics (page counts), switched on by a build setting: the host the counter's script is loaded from, the host it sends its data to, and the script (the page script adds it, to a page
#: opened with no kit link: static/counter.js; its address is written in static/tt-record.js, which a test holds to this one). A token is the 32 lower-case hex characters the service gives the site; it
#: is public (it is in every page of a counting build, as data) and is not committed: the build is given it (``--analytics-token`` or ``$TRIOFORGE_ANALYTICS_TOKEN``).
ANALYTICS_SCRIPT_HOST = "https://static.cloudflareinsights.com"
ANALYTICS_CONNECT_HOST = "https://cloudflareinsights.com"
ANALYTICS_SCRIPT_SRC = ANALYTICS_SCRIPT_HOST + "/beacon.min.js"
ANALYTICS_ENV = "TRIOFORGE_ANALYTICS_TOKEN"
_ANALYTICS_TOKEN = re.compile(r"[0-9a-f]{32}")
#: the name of the <meta> element that gives a page the token (static/counter.js reads it); a page carries it in a counting build and in no other
COUNTER_META = "trioforge-counter"


def _analytics_csp(csp: str) -> str:
    """``csp`` with exactly the two hosts of the beacon added: the script host to ``script-src`` and the data host to ``connect-src``, and nothing else changed."""
    script, connect = "script-src 'self' 'wasm-unsafe-eval'", "connect-src 'self'"
    assert csp.count(script) == 1 and csp.count(connect) == 1
    return csp.replace(script, f"{script} {ANALYTICS_SCRIPT_HOST}").replace(connect, f"{connect} {ANALYTICS_CONNECT_HOST}")


#: the policy of a build with an analytics token
ANALYTICS_CSP = _analytics_csp(CSP)

#: Which client answers the questions of the page that the published shards do not: ``browser`` (the default: the optimizer, a WebAssembly solver in a Web Worker, which the visitor agrees to download) or ``remote``
#: (the kit service, a Python process the page asks over HTTP: ``--engine remote``). A remote build has no worker and no WebAssembly; its manifest names the address of the service, and its pages say that the items and
#: counts a visitor enters are sent to the server. The address is a path of the site (``/v1``, the default: the host passes it on to the service) or the origin of another site
#: (``https://service.example``), which the policy of the build then names in ``connect-src``, as it names the hosts of the page counts.
ENGINES = ("browser", "remote")
DEFAULT_ENGINE = "browser"
DEFAULT_SERVICE_ADDRESS = "/v1"
#: what the page says where the optimizer's question said that nothing leaves the page (``PRIVACY`` of static/remote/service.js, which a test holds to this one), and the About page says as well
REMOTE_PRIVACY = "To work this out, the items and counts you enter are sent to TrioForge's server. They are not stored."
_SERVICE_SEGMENT = r"(?!\.+(?:/|$))[A-Za-z0-9._~-]+"
_SERVICE_PATH = re.compile(rf"(?:/{_SERVICE_SEGMENT})+")
_SERVICE_ORIGIN = re.compile(rf"(https?://[A-Za-z0-9.-]{{1,100}}(?::[0-9]{{1,5}})?)((?:/{_SERVICE_SEGMENT})*)")


def check_service_address(value: object) -> str:
    """The address of the kit service, checked: a path of the site or the origin of another site with an optional path, no trailing slash, no query, no segment of dots only (``parseManifest`` of
    static/engine/manifest.js reads the same addresses). Anything else stops the build before anything is made."""
    if not isinstance(value, str) or len(value) > 100 or not (_SERVICE_PATH.fullmatch(value) or _SERVICE_ORIGIN.fullmatch(value)):
        raise BuildError("the service address is a path of the site such as /v1, or the origin of another site such as https://service.example, with no trailing slash and no query")
    return value


def service_origin(address: str) -> str | None:
    """The origin of a service address that is not a path of the site (the host the policy has to name), or None for a path."""
    found = _SERVICE_ORIGIN.fullmatch(address)
    return None if found is None else found.group(1)


def _service_csp(csp: str, origin: str) -> str:
    """``csp`` with exactly the origin of the service added to ``connect-src``, and nothing else changed."""
    connect = "connect-src 'self'"
    assert csp.count(connect) == 1
    return csp.replace(connect, f"{connect} {origin}")


def _remote_csp(csp: str) -> str:
    """``csp`` for a remote build: no ``'wasm-unsafe-eval'`` (a remote build loads no WebAssembly), and nothing else changed."""
    assert csp.count(" 'wasm-unsafe-eval'") == 1
    return csp.replace(" 'wasm-unsafe-eval'", "")


def check_service_security(address: str, *, noindex: bool) -> None:
    """A build that is not a preview (``noindex``) asks a service over ``https`` and over nothing else: an address that is plain ``http://`` stops it, a loopback address (``localhost``, 127.0.0.0/8) too, since a
    published page must not call the visitor's own machine. A preview takes any address (a service run on this machine, over ``http://127.0.0.1``, is what it is for), and a path of the site (the host's own
    scheme) is no address of another site."""
    found = _SERVICE_ORIGIN.fullmatch(address)
    if noindex or found is None or not found.group(1).startswith("http://"):
        return
    raise BuildError("an indexable build asks a service over https, and a published page must not call the visitor's own machine: the address of the service is plain http:// (build with --noindex for a preview of a service on this computer)")


#: The browser engine is the JavaScript twin of the kit math (``static/engine/``). It is frozen: it is held to Python at the level and with the rules of the frozen world (``fixtures/frozen-level-50``), it is
#: never taught another level, and a site that ships it is a level-50 site. So a build in browser mode is refused (:func:`check_browser_engine_frozen`) unless the results are for :data:`TWIN_LEVEL` and the rules
#: file it builds against is byte for byte :data:`FROZEN_RULES`; a remote build (``--engine remote``) is for any level and any rules.
TWIN_LEVEL = 50
FROZEN_ROOT = REPO_ROOT / "fixtures" / "frozen-level-50"
FROZEN_RULES = FROZEN_ROOT / "rules" / "rules.json"


def browser_engine_problem(level: int, rules: Path) -> str | None:
    """Why the frozen twin cannot be held to results of ``level`` made from the rules file ``rules``, in one line, or None when it can: the results are for level :data:`TWIN_LEVEL` and the file is
    :data:`FROZEN_RULES` byte for byte (the same version label is not enough: the twin is held to the numbers of these rules). The site build stops on it in browser mode (:func:`check_browser_engine_frozen`)
    and the release build chooses by it which parity a release is held to (:func:`trioforge.precompute.release.parity_engine`): the two ask the one question."""
    if level != TWIN_LEVEL:
        return f"the browser engine is frozen at level {TWIN_LEVEL} and these results are for level {level}: build with --engine remote"
    try:
        frozen = FROZEN_RULES.read_bytes()
    except OSError:
        return "the browser engine is frozen at the rules of fixtures/frozen-level-50, which are not there: build with --engine remote"
    try:
        given = Path(rules).read_bytes()
    except OSError:
        return f"the rules file {Path(rules).name} cannot be read"
    if given != frozen:
        return f"the browser engine is frozen at the rules of fixtures/frozen-level-50 and {Path(rules).name} is not that file, byte for byte: build with --engine remote"
    return None


def check_browser_engine_frozen(level: int, rules: Path) -> None:
    """Stop a build in browser mode that the frozen twin cannot be held to (:func:`browser_engine_problem`): results that are not for level :data:`TWIN_LEVEL`, or a rules file that is not :data:`FROZEN_RULES`
    byte for byte. One line, which says that the browser engine is frozen and to build with ``--engine remote``. Nothing has been written when it is raised."""
    problem = browser_engine_problem(level, rules)
    if problem is not None:
        raise BuildError(problem)


def tables_root_of(rules: Path, *, browser: bool = False) -> Path:
    """The folder every read of the model's tables (``derived/client/``, ``rules/races.json``: the caps of a trio, the races that can start it and their starting stats) is made from, for a build against the rules
    file ``rules``. It is the one folder for the whole build: nothing of a site build reads the checkout's own rules, races or client tables unless this is the checkout.

    In browser mode (``browser``: :func:`check_browser_engine_frozen` has passed, so ``rules`` is :data:`FROZEN_RULES` byte for byte) it is :data:`FROZEN_ROOT`, wherever the rules file was given from. A remote
    build takes, in this order: the folder that holds ``rules`` when it is laid out like a root (``<root>/rules/rules.json`` with ``<root>/derived/client/`` beside it: the checkout itself, the frozen root, or a
    copy of either); else :data:`FROZEN_ROOT` when ``rules`` is :data:`FROZEN_RULES` byte for byte, wherever it lies (a copy of the frozen rules in another folder is the frozen rules, and the tables that go with
    them are the frozen root's, in both modes, never the checkout's, which are free to move to another level). Any other file lies in no root and is refused (:class:`BuildError`, one line, nothing written): a
    file of rules with a change that is built against the tables of another folder would pair the level and the reading of one world with the tables of another, so a test or a tool that needs a changed copy of
    the rules puts it into a root of its own, with the tables it goes with. And the pairing is checked: the rules file must have the ``level.current`` and the reading (strict or not) of the rules of the root it is paired with."""
    rules = Path(rules)
    if browser:
        return FROZEN_ROOT
    root = rules.parent.parent
    if rules.name == "rules.json" and rules.parent.name == "rules" and (root / "derived" / "client").is_dir():
        return root
    try:
        if rules.read_bytes() == FROZEN_RULES.read_bytes():
            return FROZEN_ROOT
    except OSError:
        pass
    raise BuildError(f"the rules file {rules.name} lies in no folder laid out like a root (rules/rules.json with derived/client/ beside it) and is not the frozen rules byte for byte{_world_of_the_checkout(rules)}: put it into a root of its own, with the tables it goes with")


def _world_of_the_checkout(rules: Path) -> str:
    """What the refusal of :func:`tables_root_of` adds when it can: the level and the reading of the rules file and of the checkout's rules (the tables it would have been paired with), where they are not the same."""
    try:
        mine, theirs = rules_module.load(rules), rules_module.load(REPO_ROOT / "rules" / "rules.json")
        facts = [(f"level {a}", f"level {b}") for a, b in ((mine.get("level.current"), theirs.get("level.current")),) if a != b]
        facts += [(("strict" if mine.strict else "not strict"), ("strict" if theirs.strict else "not strict"))] if mine.strict != theirs.strict else []
    except (OSError, rules_module.RulesError, KeyError):
        return ""
    return "" if not facts else " (it is " + ", ".join(a for a, _ in facts) + ", and the tables of the checkout it would be paired with are " + ", ".join(b for _, b in facts) + ")"


def check_rules_pairing(rules: Path, tables_root: Path) -> None:
    """Refuse, in one line and before anything is written, a rules file whose ``level.current`` or reading (strict or not) is not that of the rules of the tables root it is paired with. The file of a root is its
    own (so the check is silent for it); a copy of the frozen rules is the frozen root's, byte for byte, and passes; a file that differs from the rules of its root is judged by these two facts."""
    given, root_rules = Path(rules), Path(tables_root) / "rules" / "rules.json"
    try:
        if given.resolve() == root_rules.resolve() or given.read_bytes() == root_rules.read_bytes():
            return
        mine, theirs = rules_module.load(given), rules_module.load(root_rules)
    except (OSError, rules_module.RulesError) as error:
        raise BuildError(f"the rules file {given.name} cannot be paired with the tables of {Path(tables_root).name}: {' '.join(str(error).split())[:200]}") from None
    difference = rules_module.world_difference(mine, theirs)  # (the question the kit checks ask of their results and their tables too)
    if difference is not None:
        what, a, b = difference
        raise BuildError(f"the rules file {given.name} has {what} {a}, and the rules of the tables it is built with have {b}: they are two worlds")


#: The site's own door to the service (``--engine remote --service-origin https://service.example``): the page asks the path ``/v1`` of its own origin, and the folder has a Cloudflare Pages worker
#: (``_worker.js``, made from :data:`PROXY_WORKER` with the origin and the limits of the service written into it) that passes the five routes of /v1 on to the service, and a ``_routes.json`` that sends only
#: ``/v1/*`` to the worker, so that every other path is a static file, served as it is in every build with the headers of ``_headers``. The policy of such a build names no other origin.
PROXY_WORKER = SITE_DIR / "worker" / "proxy.js"
PROXY_CONFIG_LINE = "const CONFIG = null; // @@PROXY_CONFIG@@"
WORKER_FILE = "_worker.js"
ROUTES_FILE = "_routes.json"
#: the time a visitor's body may take to come in, and the time the whole of an answer may take, its beginning and its body. The numbers, in seconds: a job waits for a worker for at most 20 (``schema.MAX_WAIT_S``) and works for
#: at most 60 and the 5 a worker has past it (``schema.MAX_BUDGET_MS``, ``WorkerPool.HARD_EXTRA_S``), so the service has answered every request by 85 (20 + 60 + 5 = 85); the worker gives up on an answer at 90 (this: the 85 and 5
#: seconds to carry the answer), which is also what the page waits for a best kit or an Upgrade (``jobLimitMs`` of ``static/remote/service.js``: 20 + 60 + 5 + 5 = 90), and Cloud Run ends a request at 120 (``deploy/deploy.sh``), the last
#: of them. A test holds each to the one before it.
PROXY_READ_MS = 10_000
PROXY_ANSWER_MS = 90_000


def check_service_origin(value: object) -> str:
    """The origin of the service a worker passes /v1 on to, checked: a scheme (``https``, or ``http`` for a loopback address or a preview: :func:`check_service_security`), a host and perhaps a port, and nothing else
    (no path, no query, no credentials, no trailing slash). Anything else stops the build before anything is made."""
    found = _SERVICE_ORIGIN.fullmatch(value) if isinstance(value, str) and len(value) <= 100 else None
    if found is None or found.group(2):
        raise BuildError("the service origin is a scheme, a host and perhaps a port, such as https://service.example, with no path, no query and no trailing slash")
    return found.group(1)


def render_proxy_worker(origin: str) -> bytes:
    """The text of ``_worker.js``: the source of :data:`PROXY_WORKER` with its one line of configuration replaced by the origin and the limits of the service (the service's own, so that they cannot differ)."""
    from trioforge.service import schema  # (not at the top: nothing else of the build needs the service)

    source = PROXY_WORKER.read_text(encoding="utf-8")
    if source.count(PROXY_CONFIG_LINE) != 1:
        raise BuildError(f"{PROXY_WORKER.name} has not the one line of configuration the build replaces")
    config = {
        "origin": check_service_origin(origin), "bodyBytes": schema.MAX_BODY_BYTES, "upgradeBodyBytes": schema.MAX_UPGRADE_BODY_BYTES, "readMs": PROXY_READ_MS, "answerMs": PROXY_ANSWER_MS,
    }  # fmt: skip
    return source.replace(PROXY_CONFIG_LINE, f"const CONFIG = {json.dumps(config, sort_keys=True)};").encode("utf-8")


def render_routes() -> bytes:
    """``_routes.json``: only ``/v1/*`` invokes the worker; every other path is a static file."""
    return (json.dumps({"version": 1, "include": ["/v1/*"], "exclude": []}, indent=2) + "\n").encode("utf-8")


#: The ownership file of Google Search Console, switched on by a build setting too (``--google-verification`` or ``$TRIOFORGE_GOOGLE_VERIFICATION``): the name Google gives the site, written at
#: the root with the one line Google expects. It is no page: it is not in the sitemap, nothing links to it and the page counts do not hold it. The name is not committed.
VERIFICATION_ENV = "TRIOFORGE_GOOGLE_VERIFICATION"
_VERIFICATION_FILE = re.compile(r"google[0-9a-f]{16}\.html")


def check_analytics_token(value: object) -> str:
    """The analytics token, checked: 32 lower-case hex characters and nothing else (a build is refused otherwise, before anything is made; what was given is not repeated in the message, since it
    may be a secret pasted into the wrong place). Cloudflare's tokens are lower case, so one in capitals is a mistyped one, and would count nothing, silently."""
    if not isinstance(value, str) or _ANALYTICS_TOKEN.fullmatch(value) is None:
        raise BuildError("the analytics token is 32 lower-case hex characters, the one Cloudflare Web Analytics gives the site")
    return value


def check_verification_file(value: object) -> str:
    """The name of the Search Console ownership file, checked: ``google``, 16 hex digits (lower case) and ``.html``, and nothing else (no folder, no other file of the site)."""
    if not isinstance(value, str) or _VERIFICATION_FILE.fullmatch(value) is None:
        raise BuildError("the Search Console verification file is named google and 16 hex digits and .html (the file Google gives the site)")
    return value


def counter_meta(token: str) -> str:
    """The token as inert data: the one element a counting build puts in the head of a page (the template writes the same text; :func:`check_counter` holds the pages to it). It is no script, and it
    loads nothing: the page script reads it, and adds the counter's script when the page was opened with no kit link."""
    return f'<meta name="{COUNTER_META}" content="{check_analytics_token(token)}">'

#: the one caching rule of site/_headers: the stylesheet and the scripts under /assets/ carry a hash of their content in their
#: names, so a copy never goes stale and may be kept for a year. The pages and the data files are not cached beyond the
#: host's default (ask again on every visit), so a new release shows at once.
ASSET_PATTERN = "/assets/*"
ASSET_CACHE = "public, max-age=31536000, immutable"

#: the page budgets: a first view stays light and so does every data file
LIMITS = {
    "trio_html": 82 * 1024,  # (76 KB until the verdict on the weapons and the strip of the caps were written into every page, and the closed sections of the finder and the pet gear and the line of the races came: the largest page of the fixture is 59.3 KB, and a real one some 17.9 KB larger; 60 KB until p7kit, which puts the stats and the why line of each of the 22 rows in the page: some 7 KB raw and 1.4 KB gzipped; 66 KB until a page opened at +11, where the why lines name each heroic stat: the largest of the 560 pages was 70.5 KB, and 71.8 KB in the released build with the production extras, which left about 200 bytes at 72 KB: another +11 kit can move a page by more)
    "first_load_js_gzip": 34 * 1024,  # (30 KB until the triggers of the search, the zone pages, the trio finder, the pet gear, the share cards, the presets, the weapons verdict and the festive look came: 26,597 bytes before them, 31,700 with them; DECISIONS.md 2026-12-15)
    "first_load_gzip": 68 * 1024,  # (60 KB until the same, and the festive look's styles: 49,594 bytes before, 62,522 with them)
    # the tier +11 adds a fourth set of stat lines to each shard (the lines of every tier of the shard): the largest shard of the release is about 226 KB raw and 51 KB gzipped
    "shard": 240 * 1024,
    "shard_gzip": 56 * 1024,
    # the list of the pictures of the items (data/item-icons.json: a character for each item of the item table, fetched with the table when an answer of the optimizer is drawn): 7.9 KB raw and
    # 3.3 KB gzipped for the 6820 items of the release, and it grows with the number of items and nothing else
    "icons": 16 * 1024,
    "icons_gzip": 6 * 1024,
    # the list of the new items (data/spoilers.json: the sorted keys of the new items of the item table, which the page fetches only when the visitor has the spoiler filter on): the keys of some 1,400 items
    "spoilers": 24 * 1024,
    "spoilers_gzip": 8 * 1024,
    # the presets of the trio page (data/presets.json: a name, a sentence and the multipliers of each preset for each build, which the page fetches when it draws the control): about 3 KB raw and 1 KB gzipped
    "presets": 8 * 1024,
    "presets_gzip": 3 * 1024,
    # the section Effects to exalt fetches the shared effects file and the file of the trio once the page has shown, when the browser is idle (the hints under Wear this need them; they are the layer's own budgets, effects/files.py: a test holds them equal)
    "effects": 200 * 1024,
    "effects_gzip": 50 * 1024,
    "exalt_gzip": 20 * 1024,
    # the file of the section Pet gear of a trio that has a pet class (data/<trio>/pets.json: the words of the section, the weapons it names at each tier the page offers and the items they are): fetched when the
    # section is opened, about 3 KB raw and 1 KB gzipped
    "pets": 12 * 1024,
    "pets_gzip": 4 * 1024,
    # the script is two budgets. What a page loads by itself (the page script and the boot script) has a raw limit of its own, beside the gzip one above; what it loads on
    # first use (the chunks under assets/ that no page loads by itself, and their styles: the code of the Upgrade section and of a shared kit) is held apart from the first load,
    # whatever that weighs: each chunk has 100 KB raw and 40 KB gzipped of its own (one budget for all the chunks would be spent by the first that came), and all the chunks
    # together 320 KB raw
    "first_load_js": 100 * 1024,
    "lazy_chunk_js": 100 * 1024,
    "lazy_chunk_js_gzip": 40 * 1024,
    "lazy_total_js": 320 * 1024,  # (250 KB until the code of the same features: 182 KB before, 248 KB with them)
    # the optimizer is loaded on request, never on a first view: its JavaScript (the client and the worker with the solver's loader, gzipped)
    # and its WebAssembly (raw, as it is stored) have budgets of their own
    "engine_js_gzip": 150 * 1024,
    # the evaluator of a shared kit is a script of its own, loaded for a kit link and for nothing else: not part of the optimizer's, and with a budget of its own
    "engine_kitvalue": 82 * 1024,
    "engine_kitvalue_gzip": 29 * 1024,
    "engine_wasm": 4 * 1024 * 1024,
    # the worker of a build with a service origin (``_worker.js``: the server side of the site, which passes /v1 on to the kit service): not script of a page, and with a budget of its own
    "worker": 16 * 1024,
    # what the optimizer's worker fetches when it works out an answer: the bundle of a trio, and the item table of the site. A bundle is mostly the buffs of its trio: with the spells
    # of levels 51 to 55 the largest grew from 56 KB to 66 KB (about 9 KB gzipped), so the limit is 96 KB; it is fetched on first use, never on a first view
    "engine_bundle": 96 * 1024,
    "engine_items": 4 * 1024 * 1024,
    "engine_items_gzip": 512 * 1024,
    # the manifests the page and the worker read: the main one, and one for each trio. The browser refuses a larger one (protocol.js
    # LIMITS.maxManifestBytes and maxTrioManifestBytes; a test holds the numbers equal), so a build that makes one is a build whose optimizer
    # would not start
    "manifest": 64 * 1024,
    "trio_manifest": 8 * 1024,
    # the page of an item: it is a static page with its tables in it, and there are thousands of them. 16 KB raw, since twenty trios named in Best for add about 1.5 KB to the
    # 10.7 KB of the largest real page and a limit of 12 KB left no room; the tier +11 adds a row to each table of tiers and the largest pages of the production build reach about 4.1 KB gzipped, so the gzip limit is 5 KB
    "item_html": 24 * 1024,  # (22 KB until the largest page of the real catalog, an item that drops in 39 zones from 107 creatures, was 22.2 KB with the lines that the production build adds; the largest page without them is 21.9 KB, and 18 KB before the page said every place the item comes from; DECISIONS.md)
    "item_html_gzip": 7 * 1024,  # (5 KB until the same: the largest page is 5.8 KB gzipped, measured on the 3,716 pages of the real catalog)
    # the page of a zone lists every item that comes from it (an item and its places and classes in about 200 bytes: the largest zone of the release has about 215 items and its page 70 KB, 9 KB gzipped), and the index of the
    # zones links every zone (26 KB, 5.5 KB gzipped); each loads the first load that every page has and nothing else
    "zone_html": 80 * 1024,
    "zone_html_gzip": 12 * 1024,
    "zones_html": 40 * 1024,
    "zones_html_gzip": 8 * 1024,
    # what a page of an item fetches when its detail is opened (data/item/<key>.json: every trio whose kit wears the item or has it as a runner-up) and what a page of a zone fetches when the visitor says which trio is theirs
    # (data/<trio>/marks.json: every item the trio's kits wear or have as a runner-up). The first has a row for each trio, so the most common item of the release has the largest
    "item_use": 64 * 1024,
    "item_use_gzip": 12 * 1024,
    "marks": 16 * 1024,
    "marks_gzip": 4 * 1024,
    # the home page lists every trio page in its own markup (about 90 bytes for each: some 50 KB raw and 4 KB gzipped for the 560 trios of the full grid), and the 404 page, which is sent for every
    # address that has no file, carries the list of the trios in one attribute (about 7 KB raw and 1.4 KB gzipped for the full grid) and names none. Each is held to its own limits, and to the
    # budget of the first load that every page has.
    "home_html": 80 * 1024,
    "home_html_gzip": 12 * 1024,
    "notfound_html": 16 * 1024,
    "notfound_html_gzip": 5 * 1024,
    # the search of the whole site: its index (data/search.json: the name, key and slot of every item that has a page, and the zones and creatures they drop in; the page code fetches it the first time the search box
    # is used, and never in a first load: 190.6 KB raw and 59.7 KB gzipped for the 3,716 items, 157 zones and 2,457 creatures of the release of 2026-12-12) and the pages that list the items (the page of the search, /items/ and
    # one page for each letter, /items/<letter>/: 644 items for the longest letter, S, which is 71 KB raw and 12.05 KB gzipped with the items of 2026-12-14; its gzip limit was 12 KB until then)
    "search_index": 256 * 1024,
    "search_index_gzip": 120 * 1024,
    "items_html": 80 * 1024,
    "items_html_gzip": 14 * 1024,
    # the trio finder (/trios/) lists every trio page in its own markup, as the home page does (about 75 bytes for each), with its filters above the list: 53 KB raw and 8.6 KB gzipped for the 560 trios, and it is held
    # to the same limits as the home page. Its table (data/trios.json: what the sixteen classes can do, with the spell or skill behind each, and the gear numbers of each trio) is fetched by the page code when the finder
    # is opened and when the section "What this trio can do" of a trio page is opened, and never in a first load: 44 KB raw and 13 KB gzipped for the full grid
    "finder_html": 80 * 1024,
    "finder_html_gzip": 12 * 1024,
    "finder_table": 64 * 1024,
    "finder_table_gzip": 20 * 1024,
    # the files of the site: Cloudflare Pages takes at most 20,000, and the build holds itself to 15,000
    "files": 15_000,
    # the pictures of the site together (the PNGs under assets/; a PNG is sent as it is, so this is what a phone is sent if it loads them all): one constant, art.BUDGET_BYTES, which art_process.py reads too.
    # It counts the plain art only: the festive art (the manifest entries that name a season) has a budget of its own, art.SEASON_BUDGET_BYTES, which no visitor is sent outside the weeks of a season
    "art": art.BUDGET_BYTES,
    # the pictures of the cards that a link shows in a chat (social/<trio>.png and social/default.png: no page loads them, a program fetches one when a link is pasted): each is a palette PNG of 1200 by 630 pixels, about
    # 15 KB, and may be 40 KB; all of them together (560 trios and the one for the other pages) may be 12 MB, which is under the space they have beside the 15,000 files
    "social_image": 40 * 1024,
    "social_total": 12 * 1024 * 1024,
    "season_art": art.SEASON_BUDGET_BYTES,
}

#: the home page lists the pages of the trios in the page itself, in a list that is open up to this many and folded into an expander beyond it (a list of 560 would be most of the page), and
#: the 404 page names the trios it can open up to this many and none beyond it (it is sent for every address that has no file, and would otherwise weigh as much as the home page)
HOME_LIST_OPEN = 12
NOT_FOUND_LISTED = 8

#: a sitemap may list at most this many addresses and be at most this many bytes (the sitemap protocol's limits, uncompressed); the site's own is a few thousand, but a build that grew past either would be
#: ignored by a search engine, so it is refused
SITEMAP_MAX_URLS = 50_000
SITEMAP_MAX_BYTES = 50 * 1024 * 1024


def render_sitemap(urls: Sequence[str], site_url: str, lastmod: str) -> bytes:
    """The ``sitemap.xml`` of an indexable build: one ``<url>`` for each of ``urls`` (paths of the site, each once), with the date the data was made. More than :data:`SITEMAP_MAX_URLS` addresses, or a file of more
    than :data:`SITEMAP_MAX_BYTES` bytes, or an address twice, is a :class:`BuildError`."""
    check_sitemap(urls)
    if len(set(urls)) != len(urls):
        raise BuildError("an address is twice in the sitemap")
    entries = "".join(f"<url><loc>{xml_escape(site_url + url)}</loc><lastmod>{lastmod}</lastmod></url>\n" for url in urls)
    document = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + entries + "</urlset>\n").encode("utf-8")
    if len(document) > SITEMAP_MAX_BYTES:
        raise BuildError(f"the sitemap is {len(document) / 1024 / 1024:.1f} MB (a sitemap may be {SITEMAP_MAX_BYTES // 1024 // 1024} MB at most)")
    return document


def check_sitemap(urls: Sequence[str]) -> None:
    """Hold the addresses of the sitemap to the protocol's limit of their number: at most :data:`SITEMAP_MAX_URLS`."""
    if len(urls) > SITEMAP_MAX_URLS:
        raise BuildError(f"the sitemap would list {len(urls):,} addresses (a sitemap may list {SITEMAP_MAX_URLS:,} at most)")


#: the pictures of the cards (:mod:`trioforge.site.cards`): a folder of their own, outside ``assets/`` (they are no page code and no art of a page, and the budget of the art does not count them)
SOCIAL_DIR = "social"
#: the picture of every page that is not the page of a trio, and the size every picture has
SOCIAL_DEFAULT = f"{SOCIAL_DIR}/default.png"
_SOCIAL_FILE = re.compile(rf"{SOCIAL_DIR}/(?:default|[a-z]{{3}}-[a-z]{{3}}-[a-z]{{3}})\.png")


def social_name(slug: str) -> str:
    """The file of the picture of the card of a trio's page (without the first slash): ``social/<trio>.png``."""
    if not isinstance(slug, str) or not _TRIO_SLUG.fullmatch(slug):
        raise BuildError(f"the trio {slug!r} has a code that no picture can be named for")
    return f"{SOCIAL_DIR}/{slug}.png"

_DRAWN_FAVICON = (
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E"
    "%3Ccircle cx='16' cy='9.5' r='7' fill='%239a3a0a' fill-opacity='.85'/%3E"
    "%3Ccircle cx='9.5' cy='21' r='7' fill='%239a3a0a' fill-opacity='.6'/%3E"
    "%3Ccircle cx='22.5' cy='21' r='7' fill='%239a3a0a' fill-opacity='.4'/%3E%3C/svg%3E"
)


def _favicon() -> str:
    """The icon of every page: the 32 pixel emblem of the art as a ``data:`` address (the policy's ``img-src`` allows it), the drawn logo when the site has no emblem."""
    return art.favicon() or _DRAWN_FAVICON


FAVICON = _favicon()

#: what a report about a view names, in this order (the keys of the default view of a trio page)
REPORT_VIEW = ("race", "role", "tier", "setup", "buffs")

_SHARD_FILE = re.compile(r"data/[^/]+/(?:strict|wiki)-(?:own|group)\.json")
#: the files of the section Effects to exalt, fetched once the page has shown (when the browser is idle), and not in the first load: the shared one, and one for each trio
_EFFECTS_FILE = re.compile(r"data/effects\.json")
_EXALT_FILE = re.compile(r"data/[^/]+/exalt\.json")
#: the file of the section Pet gear, fetched when the section is opened
_PETS_FILE = re.compile(r"data/[^/]+/pets\.json")
#: the file of a role's runner-ups (the page fetches it whole, the first time the runner-ups of a view of that role open)
_RUNNERUP_FILE = re.compile(r"data/[^/]+/runnerups/(?:" + "|".join(data.ROLES) + r")\.json")
#: the files of the published best kits that the pages of items and of zones read when the visitor asks (:mod:`trioforge.site.reverse`): one for each item some kit names, and one for each trio
_ITEM_USE_FILE = re.compile(r"data/item/" + data.KEY_PATTERN + r"\.json")
_MARKS_FILE = re.compile(r"data/[^/]+/" + re.escape(reverse.MARKS_NAME))
#: the script a browser would run, whatever it is called
_SCRIPT_SUFFIXES = (".js", ".mjs", ".cjs")
#: the optimizer's client and worker, and the evaluator of a shared kit: the only scripts in assets/engine/ (they have budgets of their own)
_ENGINE_SCRIPT = re.compile(rf"{ENGINE_DIR}/(?:client|worker|kitvalue)-[A-Z0-9]{{8}}\.js")
#: what is loaded on first use, when no page loads it by itself: a script directly under assets/, and the stylesheet that esbuild writes beside a chunk
_LAZY_FILE = re.compile(r"assets/[^/]+\.(?:js|css)")
#: a file of the page code that a page names (the stylesheet, the boot script, the page script, anything else a template might add)
_ASSET_REFERENCE = re.compile(r'(?:href|src)="(/assets/[^"]*)"')
#: a picture that a page names with an ``img`` that the browser loads late (``loading="lazy"``, as the pair of ogres in the footer, which is below the first screen): no part of the page's first load, so the check
#: of the files that a page names leaves it out (the stylesheet has named the file too, which is what makes esbuild copy it)
_LAZY_PICTURE = re.compile(r'<img[^>]*loading="lazy"[^>]*>')


def _lazy_chunks(lazy: Mapping[str, bytes]) -> dict[str, list[str]]:
    """Group the files loaded on first use by chunk: a script and the stylesheet that esbuild writes beside it (the same name but for the suffix) are one chunk, named by the
    script; a stylesheet that no script goes with is a chunk of its own, named by the stylesheet."""
    chunks: dict[str, list[str]] = {}
    for name in sorted(lazy):
        stem = name.rsplit(".", 1)[0]
        scripts = f"{stem}.js"
        key = scripts if scripts in lazy else name
        chunks.setdefault(key, []).append(name)
    return chunks


class BuildError(Exception):
    """The build was refused or failed. The message is one line."""


class BudgetError(BuildError):
    """A page or file is over a page budget; the message names every one."""


# ---- Jinja ------------------------------------------------------------------------------------------------------------------------


def make_env() -> jinja2.Environment:
    """Autoescape on for every template (the files are ``.html.j2``, which ``select_autoescape`` would miss), and an
    undefined name or attribute is an error, so a template typo cannot print an empty string."""
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(TEMPLATES)),
        autoescape=True,
        undefined=jinja2.StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    env.globals["art"] = art  # the pictures a page draws only when the site has them (``art.has("torch")``)
    env.globals["season_words"] = season.all_words()  # the weeks of the festive seasons, as the About page says them ("14 December to 6 January"): from the one file the browser reads too (static/season.json)
    env.globals["top_tier"] = rules_module.DEFAULT_TOP_TIER  # the top tier of the world of the build (:func:`build` sets it from the rules): the tiers the picker of the Upgrade tab offers
    env.globals["seal_titles"] = {key: content.SEALS[key][1] for key in content.SEALS_TO_EXPLAIN}  # what the markers whose words say least mean, in the words of the rules page: the title of each, and the key
    return env


# ---- the page code and the stylesheet ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class EngineFile:
    """One of the optimizer's files as the manifest lists it: its address (root-absolute, hashed), its size and its gzip size. The WebAssembly
    and the data files also have their SHA-256 (64 lower-case hexadecimal digits): the worker checks what it downloads against it before it
    compiles or parses a byte."""

    path: str
    bytes: int
    gzip: int
    sha256: str | None = None


@dataclass(frozen=True)
class EngineAssets:
    """The optimizer's three files, the evaluator of a shared kit (a script of its own, with the SHA-256 the page checks it by) and the version of the solver
    package they come from."""

    highs: str | None
    client: EngineFile
    worker: EngineFile | None
    wasm: EngineFile | None
    kitvalue: EngineFile
    #: the address of the kit service of a remote build (:data:`ENGINES`): the client and the evaluator are then the remote ones, and there is no solver, no worker and no WebAssembly
    service: str | None = None


@dataclass(frozen=True)
class EngineData:
    """The data files of the optimizer: the item table, and the bundle of each trio at each of its levels (``bundles[slug][level]``), and the
    release of the data they are of (``data_release`` such as ``data-2026-10-14``, ``rules_version`` such as ``2026-10-13``), which every
    manifest repeats so that the worker can tell the manifest of a trio of another release from the main one's. ``top_tier`` is the top tier of an item in the world of the build (10, or 11 where its rules say so)."""

    items: EngineFile
    bundles: Mapping[str, Mapping[int, EngineFile]]
    data_release: str
    rules_version: str
    top_tier: int = rules_module.DEFAULT_TOP_TIER  # the top tier of an item in the world of the build (``tier.top``): the main manifest names it when it is above 10


@dataclass(frozen=True)
class Assets:
    """The files every page may name: the stylesheet, the boot script, the page script, the optimizer's files and the script of the 404 page (``notfound``, a bundle of its own that
    only that page loads)."""

    css: str
    boot: str
    app: str
    engine: EngineAssets
    notfound: str
    #: the pictures of the art by the name of their asset, with their hashed address (``"yule-ogres-pair"``: ``/assets/yule-ogres-pair-AB12CD34.png``): the ones that the stylesheet names (esbuild copies them
    #: beside it), for a page that draws one with an ``img`` of its own, which no rule of the stylesheet can load late
    art: Mapping[str, str] = field(default_factory=dict)


def _run_esbuild(arguments: list[str]) -> None:
    node = shutil.which("node")
    esbuild = REPO_ROOT / "node_modules" / "esbuild" / "bin" / "esbuild"
    if node is None or not esbuild.is_file():
        raise BuildError("Node and esbuild are needed to bundle the page code: run `npm ci --ignore-scripts` first")
    try:
        done = subprocess.run(
            [node, str(esbuild), *arguments],
            cwd=STATIC,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise BuildError(f"esbuild could not run ({type(error).__name__})") from None
    if done.returncode != 0:
        first = next((line for line in (done.stderr or "").splitlines() if line.strip()), "no message")
        raise BuildError(f"esbuild failed: {first.strip()}")


def _input_is_allowed(name: object) -> bool:
    """Whether an input of esbuild's metafile is a real file, named as it is written on disk, strictly below ``static/`` or in the solver package (``highs``). A name is relative to the folder esbuild ran in
    (``static/``). It is refused when it holds a ``:`` at all (a scheme, a namespace of esbuild such as ``data:`` or ``(disabled):``, a drive: no file of this tree has one), starts with ``/`` or holds a backslash (a name
    of esbuild's metafile uses ``/`` on every system, so an absolute name or a backslash would mean one thing on Windows and another on Linux), is empty or ``.``, or is not an existing regular file. The file is looked for by
    the name as it is written: the path is joined to the folder as it is already resolved, the run of ``../`` that may start the name is folded against it, the result is resolved, and the two must be the same string, so a
    link inside ``static/`` that leads out, a letter of another case (one file to Windows, two to Linux) and a trailing dot or space (which Windows takes off) are all refused. The comparison is of strings, never of ``Path``
    objects, which ignore the case on Windows.
    Before any of that the name has to be its own canonical form (``posixpath.normpath`` leaves it as it is) and hold no character below U+0020 or from U+007F to U+009F. A name that is not is never looked at: ``ghost/../app.js``,
    ``app.js/../app.js``, ``./app.js``, ``app.js/``, ``ui//weights.js`` and a name with a NUL in it before a ``..`` all fold into ``app.js`` when they are normalized, and ``linked/../app.js``, where ``linked`` is a link that
    leads out of ``static/``, is the file beside the link's target on a system that follows the link before it takes the ``..`` (Linux) and ``static/app.js`` only on one that does not, so no system's reading of it may matter.
    esbuild writes the canonical relative path of the real file, so no real input is refused. All that is left of a name to fold is the run of ``../`` that starts it (the solver's loader is outside ``static/``). A name
    that begins with that run and comes back into ``static/`` (``../static/app.js``) is refused too: a file of ``static/`` has a name that does not leave the folder."""
    if not isinstance(name, str) or name in ("", ".") or ":" in name or name.startswith("/") or "\\" in name:
        return False
    if name != posixpath.normpath(name) or any(ord(character) < 0x20 or 0x7F <= ord(character) <= 0x9F for character in name):
        return False
    base = STATIC.resolve()
    lexical = os.path.normpath(os.path.join(str(base), name))
    try:
        found = Path(lexical).resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        return False
    real = str(found)
    if real != lexical or not found.is_file():
        return False
    if real.startswith(str(base) + os.sep):
        return name.split("/", 1)[0] != ".."
    return real.startswith(str(HIGHS_PACKAGE.parent.resolve()) + os.sep)


def check_bundle_inputs(meta: Mapping[str, Any], what: str) -> None:
    """Refuse a bundle that is made of anything but a real file under ``static/`` (scripts, styles and pictures) or in the ``highs`` package (:func:`_input_is_allowed`: no scheme or namespace, no absolute or backslash name, a
    file that is there under the case it is written in). ``meta`` is esbuild's metafile of the bundle and ``what`` names the bundle in the refusal. A metafile with no ``inputs`` object is refused too: esbuild's always has one.
    The sweep of the senders (``tests-js/remote-handshake.test.mjs``) reads the scripts under ``static/``, the worker and the templates, and a script that lies anywhere else, or is a ``data:`` address, and that a page module
    imports is taken into the bundle by esbuild and shipped, which the sweep would never read. Every esbuild call of the build is checked with this, for both engines."""
    inputs = meta.get("inputs") if isinstance(meta, Mapping) else None
    if not isinstance(inputs, Mapping):
        raise BuildError(f"{what}: esbuild's account of the bundle has no inputs object, so what it is made of cannot be checked")
    for name in inputs:
        if not _input_is_allowed(name):
            raise BuildError(
                f"{what} is bundled from {name}, which is not a file under static/ or in the solver package (highs) written as it is on disk (no scheme or namespace, no absolute or backslash name): the sweep of the senders reads only static/, the worker and the templates, so a script that is shipped has to be a file of static/"
            )


#: The files of the code of a shared kit: the panel and the decoder of the link, which only the panel imports. They are a chunk of their own, which the section loads by a dynamic
#: import when a kit link is opened, so the chunk of the section (which every visitor of the section loads) does not carry them.
KIT_INPUTS = ("ui/shared-kit.js", "input/kitdecode.js")

#: The files of the code of the Upgrade section, by the names esbuild's metafile gives its inputs (relative to the folder it runs in, ``static/``). They are in no output that a page
#: loads by itself: the chunk that the page script loads when the section is used, the chunk of a shared kit that it loads in turn, and what the two share.
SECTION_INPUTS = (
    "ui/upgrade-input.js",
    "ui/gear-picker.js",
    "input/dump.js",
    "input/match.js",
    "ui/remember.js",
    "ui/share.js",
    "input/kitcode.js",
    *KIT_INPUTS,
)

#: The files that the page script itself has to hold, by the same names: first.js, which takes a kit link out of the address before any other module of the page script is evaluated, and
#: input/kitlocation.js, the function it calls. The codec of the kit link (input/kitcode.js) is in SECTION_INPUTS, so the first load carries the take and not the codec.
PAGE_INPUTS = ("first.js", "input/kitlocation.js")


def _section_input(name: str) -> str | None:
    """Which file of the code of the Upgrade section an input of esbuild's metafile is, if it is one (named from ``static/`` or from the root of the repository)."""
    tail = "/".join(str(name).replace("\\", "/").split("/")[-2:])
    return tail if tail in SECTION_INPUTS else None


def _page_input(name: str) -> str | None:
    """Which file of PAGE_INPUTS an input of esbuild's metafile is, if it is one (named from ``static/`` or from the root of the repository)."""
    text = str(name).replace("\\", "/")
    return next((wanted for wanted in PAGE_INPUTS if text == wanted or text.endswith("/" + wanted)), None)


def check_page_script(meta: Mapping[str, Any]) -> None:
    """Refuse a bundle whose page script has the code of the Upgrade section in it, or imports another file at once. ``meta`` is esbuild's metafile of the bundle of ``app.js``.
    The page script may load a chunk by a dynamic import (that is how the code of the Upgrade section comes, when the section is used); a static import would load the chunk
    with the page, which the budget of the first load does not count. And a static import of a file of the code itself makes esbuild put it into the page script with no import
    statement at all, so the inputs of the page script are looked at as well, and the code must be in some other output. And the page script must hold the files that take a kit link out of
    the address (:data:`PAGE_INPUTS`): without them the fragment would be left for the other scripts of the page to read. The code of a shared kit (:data:`KIT_INPUTS`) is a chunk of
    its own that the section's chunk loads by a dynamic import: a section chunk that holds it, or imports at once an output that does, is refused (:func:`_check_kit_chunk`)."""
    found = False
    held: set[str] = set()
    for output, info in meta.get("outputs", {}).items():
        section = {name for name in map(_section_input, info.get("inputs", {})) if name is not None}
        if Path(str(info.get("entryPoint", ""))).name != "app.js":
            held |= section
            continue
        found = True
        at_once = [Path(entry["path"]).name for entry in info.get("imports", []) if entry.get("kind") == "import-statement"]
        if at_once:
            raise BuildError(
                f"the page script {Path(output).name} imports {at_once[0]} at once: a module that the page script and the code of a section share is split off as a chunk "
                f"that the page loads with it, and the budget of the first load would not count it"
            )
        if section:
            raise BuildError(
                f"the page script {Path(output).name} holds {sorted(section)[0]}, a file of the code of the Upgrade section: a static import of it puts it into the page script, "
                f"which the budget of the first load counts as if it were not there (the section is loaded by a dynamic import)"
            )
        taken = {name for name in map(_page_input, info.get("inputs", {})) if name is not None}
        absent = [name for name in PAGE_INPUTS if name not in taken]
        if absent:
            raise BuildError(
                f"the page script {Path(output).name} does not hold {absent[0]}: the kit link would not be taken out of the address before the other scripts of the page can read it"
            )
    if not found:
        raise BuildError("esbuild's account of the bundle has no page script (app.js)")
    missing = [name for name in SECTION_INPUTS if name not in held]
    if missing:
        raise BuildError(f"no output but the page script holds {missing[0]}: the code of the Upgrade section is not in the build as a chunk of its own")
    _check_kit_chunk(meta)


def _check_kit_chunk(meta: Mapping[str, Any]) -> None:
    """Refuse a build in which the chunk of the Upgrade section loads the code of a shared kit with it: either because the chunk holds a file of it
    (:data:`KIT_INPUTS`) or because it imports at once (by an import statement, which a browser follows before it runs a line of the chunk) an output that does,
    directly or through another. The panel and the decoder are loaded by a dynamic import, only when a kit link is opened."""
    outputs = meta.get("outputs", {})

    def inputs_of(output: str) -> set[str]:
        return {name for name in map(_section_input, outputs[output].get("inputs", {})) if name is not None}

    for start in outputs:
        if "ui/upgrade-input.js" not in inputs_of(start):
            continue
        seen = {start}
        stack = [start]
        while stack:
            here = stack.pop()
            stuck = next((name for name in KIT_INPUTS if name in inputs_of(here)), None)
            if stuck is not None:
                how = "holds" if here == start else f"imports {Path(here).name} at once, which holds"
                raise BuildError(
                    f"the chunk of the Upgrade section {Path(start).name} {how} {stuck}: the code of a shared kit is a chunk of its own, loaded by a dynamic import only "
                    f"when a kit link is opened, and a static import of it makes every visitor of the section load it"
                )
            for one in outputs[here].get("imports", []):
                if one.get("kind") == "import-statement" and one.get("path") in outputs and one["path"] not in seen:
                    seen.add(one["path"])
                    stack.append(one["path"])


#: What the 404 page says of itself in a <meta http-equiv="Content-Security-Policy"> element in its head, before anything it loads. A policy that a page gives adds to the one of the header (a page
#: is held to both), so nothing on this page can load a script of another site or send anything, whoever put it there: the 404 page is the one page that keeps a kit link in its address, and
#: a beacon that the host's own toggle put into it, or one that the header of an analytics build would let come, would see it. The page's own script asks for nothing.
NOTFOUND_POLICY = "script-src 'self'; connect-src 'none'"

#: The files the script of the 404 page is made of, by the names esbuild's metafile gives its inputs (relative to the folder it runs in, ``static/``). It is a bundle of its own with these (the festive
#: season's script and its definition are for the button that turns the festive art off, which the 404 page has like every page) and no others: above all not first.js (or input/kitlocation.js, which it calls), the code that takes a kit link out of the address. The 404 page hands the address to the page of the trio untouched,
#: and a page that cleared the fragment first would lose the kit.
NOTFOUND_INPUTS = ("notfound.js", "canonical.js", "theme.js", "season.js", "season.json")


def _static_name(name: object) -> str:
    """An input of esbuild's metafile as a path below ``static/`` (named from there, or from the root of the repository)."""
    text = str(name).replace("\\", "/")
    return text.split("/static/", 1)[1] if "/static/" in text else text


def check_notfound_script(meta: Mapping[str, Any]) -> None:
    """Refuse a bundle of the 404 page's script that is not one script made of :data:`NOTFOUND_INPUTS` alone and importing nothing. ``meta`` is esbuild's metafile of the bundle."""
    scripts = {name: info for name, info in meta.get("outputs", {}).items() if str(name).endswith(".js")}
    if len(scripts) != 1:
        raise BuildError(f"esbuild's account of the 404 script has {'no script' if not scripts else 'more than one script'} (notfound.js)")
    ((output, info),) = scripts.items()
    imports = [str(one.get("path", "?")) for one in info.get("imports", [])]
    if imports:
        raise BuildError(f"the 404 script {Path(output).name} imports {Path(imports[0]).name}: it is one file, so that the page asks for nothing more")
    held = {_static_name(name) for name in info.get("inputs", {})}
    for name in sorted(held):
        if name not in NOTFOUND_INPUTS:
            raise BuildError(
                f"the 404 script {Path(output).name} holds {name}, which is no file of its own ({', '.join(NOTFOUND_INPUTS)}): the 404 page hands the kit link in its address on untouched, "
                f"and the code of the page script takes it out"
            )
    for name in NOTFOUND_INPUTS:
        if name not in held:
            raise BuildError(
                f"the 404 script {Path(output).name} does not hold {name}, one of its own files ({', '.join(NOTFOUND_INPUTS)}): a 404 page whose script lacks one of them would not move "
                f"an address of a trio, or would not hint, or would not take the theme button"
            )


#: what esbuild is told for every bundle of the page code
ESBUILD_COMMON = [
    "--bundle",
    "--minify",
    "--charset=utf8",
    "--legal-comments=none",
    "--target=chrome110,firefox110,safari16.4",
    "--log-level=warning",
    "--entry-names=[name]-[hash]",
]


#: the pictures of the stylesheet (static/art/art.css, imported by site.css) are files that esbuild copies next to it under a hash of their content, and the stylesheet names them so
ART_LOADER = ["--loader:.png=file", "--asset-names=[name]-[hash]"]
#: the hash that esbuild adds to the name of a picture (``yule-candle-3XJ5NQ2K.png``): taken off, what is left is the name of the asset of the manifest, which says whether it is festive art
_ART_FILE_HASH = re.compile(r"-[A-Z0-9]{8}(?![\s\S])")


def _bundle_notfound(out: Path) -> dict[str, Any]:
    """Bundle the script of the 404 page into the folder ``out`` as a module of its own (no ``--splitting``: what it shares with the page script is copied, not imported, so that the page asks
    for one file and the page script's code, which clears a kit link from the address, is not loaded with it), check what it is made of (:func:`check_notfound_script`) and return esbuild's account."""
    meta_path = out.with_name(out.name + "-meta.json")
    _run_esbuild([*ESBUILD_COMMON, "--format=esm", f"--metafile={meta_path}", f"--outdir={out}", str(STATIC / "notfound.js")])
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    check_bundle_inputs(meta, "the 404 script")
    check_notfound_script(meta)
    return meta


#: The files of the code of the sliders and of the answers for the settings the shards lack, by the names esbuild's metafile gives its inputs. The page script loads them by a dynamic
#: import, the first time the Weights assumption is opened or a buff choice the shards lack is used (or the address asks for one): no output that a page loads by itself holds them.
WEIGHTS_INPUTS = ("ui/weights.js",)


def check_weights_chunk(meta: Mapping[str, Any]) -> None:
    """Refuse a bundle whose page script holds the code of the sliders (a static import of it would put it into the first load, which the budget of the first load would count as if it
    were not there), and a bundle that has it in no output (it was left out). That the page script does not import a chunk at once is :func:`check_page_script`'s. ``meta`` is esbuild's
    metafile of the bundle of ``app.js``."""
    found = False
    held: set[str] = set()
    for output, info in meta.get("outputs", {}).items():
        mine = {name for name in map(_weights_input, info.get("inputs", {})) if name is not None}
        if Path(str(info.get("entryPoint", ""))).name != "app.js":
            held |= mine
            continue
        found = True
        if mine:
            raise BuildError(
                f"the page script {Path(output).name} holds {sorted(mine)[0]}, the code of the sliders and of the answers for the settings the shards lack: a static import of it puts it into the "
                f"page script, which the budget of the first load counts as if it were not there (it is loaded by a dynamic import, when a control for it is used)"
            )
    if not found:
        raise BuildError("esbuild's account of the bundle has no page script (app.js)")
    missing = [name for name in WEIGHTS_INPUTS if name not in held]
    if missing:
        raise BuildError(f"no output but the page script holds {missing[0]}: the code of the sliders is not in the build as a chunk of its own")


#: The files of the code of the section Effects to exalt, by the names esbuild's metafile gives its inputs: the section and the matcher of the plan. The page script loads them by a dynamic
#: import, once the page has shown or when the section is opened: no output that a page loads in its first load holds them.
EXALT_INPUTS = ("ui/exalt.js", "ui/exalt-plan.js")


def check_exalt_chunk(meta: Mapping[str, Any]) -> None:
    """Refuse a bundle whose page script holds the code of the section Effects to exalt (a static import of it would put it into the first load, which the budget of the first load would
    count as if it were not there), and a bundle that has it in no output. ``meta`` is esbuild's metafile of the bundle of ``app.js``."""
    found = False
    held: set[str] = set()
    for output, info in meta.get("outputs", {}).items():
        mine = {name for name in ("/".join(str(n).replace("\\", "/").split("/")[-2:]) for n in info.get("inputs", {})) if name in EXALT_INPUTS}
        if Path(str(info.get("entryPoint", ""))).name != "app.js":
            held |= mine
            continue
        found = True
        if mine:
            raise BuildError(
                f"the page script {Path(output).name} holds {sorted(mine)[0]}, the code of the section Effects to exalt: a static import of it puts it into the page script, which the budget "
                f"of the first load counts as if it were not there (it is loaded by a dynamic import, once the page has shown)"
            )
    if not found:
        raise BuildError("esbuild's account of the bundle has no page script (app.js)")
    missing = [name for name in EXALT_INPUTS if name not in held]
    if missing:
        raise BuildError(f"no output but the page script holds {missing[0]}: the code of the section Effects to exalt is not in the build as a chunk of its own")


#: The files of the code of the search of the whole site, by the names esbuild's metafile gives its inputs: the box (its list of answers, the keys, the announcements and the page of the search) and the matcher it asks. The
#: page script loads them by a dynamic import the first time the search box is used (or when the page is the page of the search): no output that a page loads in its first load holds them.
SEARCH_INPUTS = ("ui/search.js", "ui/searchcore.js")


def check_search_chunk(meta: Mapping[str, Any]) -> None:
    """Refuse a bundle whose page script holds the code of the search (a static import of it would put it into the first load, which the budget of the first load would count as if it were not there), and a
    bundle that has it in no output. ``meta`` is esbuild's metafile of the bundle of ``app.js``. That the page script does not import a chunk at once is :func:`check_page_script`'s."""
    found = False
    held: set[str] = set()
    for output, info in meta.get("outputs", {}).items():
        mine = {name for name in ("/".join(str(n).replace("\\", "/").split("/")[-2:]) for n in info.get("inputs", {})) if name in SEARCH_INPUTS}
        if Path(str(info.get("entryPoint", ""))).name != "app.js":
            held |= mine
            continue
        found = True
        if mine:
            raise BuildError(
                f"the page script {Path(output).name} holds {sorted(mine)[0]}, the code of the search: a static import of it puts it into the page script, which the budget "
                f"of the first load counts as if it were not there (it is loaded by a dynamic import, the first time the search box is used)"
            )
    if not found:
        raise BuildError("esbuild's account of the bundle has no page script (app.js)")
    missing = [name for name in SEARCH_INPUTS if name not in held]
    if missing:
        raise BuildError(f"no output but the page script holds {missing[0]}: the code of the search is not in the build as a chunk of its own")


#: The files of the code of the pages of zones and of items, by the names esbuild's metafile gives its inputs: the control For my trio of a zone page (``ui/zone.js``), the detail of the kits that wear an item (``ui/item-use.js``)
#: and the words and readers they share. The page script loads each by a dynamic import, the first when a zone page has started and the second when the visitor opens the detail of an item: no output that a page loads in its
#: first load holds them.
BROWSE_INPUTS = ("ui/zone.js", "ui/item-use.js", "ui/my-trio.js")


def check_browse_chunks(meta: Mapping[str, Any]) -> None:
    """Refuse a bundle whose page script holds the code of the zone and item pages (a static import of it would put it into the first load, which the budget of the first load would count as if it were not there), and a bundle
    that has it in no output. ``meta`` is esbuild's metafile of the bundle of ``app.js``."""
    found = False
    held: set[str] = set()
    for output, info in meta.get("outputs", {}).items():
        mine = {name for name in ("/".join(str(n).replace("\\", "/").split("/")[-2:]) for n in info.get("inputs", {})) if name in BROWSE_INPUTS}
        if Path(str(info.get("entryPoint", ""))).name != "app.js":
            held |= mine
            continue
        found = True
        if mine:
            raise BuildError(
                f"the page script {Path(output).name} holds {sorted(mine)[0]}, the code of the pages of zones and of items: a static import of it puts it into the page script, which the budget "
                f"of the first load counts as if it were not there (it is loaded by a dynamic import)"
            )
    if not found:
        raise BuildError("esbuild's account of the bundle has no page script (app.js)")
    missing = [name for name in BROWSE_INPUTS if name not in held]
    if missing:
        raise BuildError(f"no output but the page script holds {missing[0]}: the code of the pages of zones and of items is not in the build as a chunk of its own")


#: The files of the code of the trio finder and of the section "What this trio can do" of a trio page, by the names esbuild's metafile gives its inputs: the two pages and what they share (the sums on the
#: table, and the state of the finder's address). The page script loads them by a dynamic import, when the finder is opened or the section is: no output that a page loads in its first load holds them.
FINDER_INPUTS = ("ui/finder.js", "ui/finder-state.js", "ui/can.js", "ui/capabilities-core.js")


def check_finder_chunks(meta: Mapping[str, Any]) -> None:
    """Refuse a bundle whose page script holds the code of the trio finder or of the section "What this trio can do" (a static import of it would put it into the first load, which the budget of the first
    load would count as if it were not there), and a bundle that has it in no output. ``meta`` is esbuild's metafile of the bundle of ``app.js``."""
    found = False
    held: set[str] = set()
    for output, info in meta.get("outputs", {}).items():
        mine = {name for name in ("/".join(str(n).replace("\\", "/").split("/")[-2:]) for n in info.get("inputs", {})) if name in FINDER_INPUTS}
        if Path(str(info.get("entryPoint", ""))).name != "app.js":
            held |= mine
            continue
        found = True
        if mine:
            raise BuildError(
                f"the page script {Path(output).name} holds {sorted(mine)[0]}, the code of the trio finder or of the section What this trio can do: a static import of it puts it into the page script, which "
                f"the budget of the first load counts as if it were not there (it is loaded by a dynamic import, when the finder or the section is opened)"
            )
    if not found:
        raise BuildError("esbuild's account of the bundle has no page script (app.js)")
    missing = [name for name in FINDER_INPUTS if name not in held]
    if missing:
        raise BuildError(f"no output but the page script holds {missing[0]}: the code of the trio finder is not in the build as a chunk of its own")


#: The file of the code of the section Pet gear, by the name esbuild's metafile gives its input. The page script loads it by a dynamic import, the first time the section is opened: no output that a page
#: loads in its first load holds it, and it imports nothing that the page script has (the build refuses a module that the two share, which would be loaded with the page).
PETS_INPUTS = ("ui/pets.js",)


def check_pets_chunk(meta: Mapping[str, Any]) -> None:
    """Refuse a bundle whose page script holds the code of the section Pet gear (a static import of it would put it into the first load, which the budget of the first load would count as if it were not
    there), and a bundle that has it in no output. ``meta`` is esbuild's metafile of the bundle of ``app.js``."""
    found = False
    held: set[str] = set()
    for output, info in meta.get("outputs", {}).items():
        mine = {name for name in ("/".join(str(n).replace("\\", "/").split("/")[-2:]) for n in info.get("inputs", {})) if name in PETS_INPUTS}
        if Path(str(info.get("entryPoint", ""))).name != "app.js":
            held |= mine
            continue
        found = True
        if mine:
            raise BuildError(
                f"the page script {Path(output).name} holds {sorted(mine)[0]}, the code of the section Pet gear: a static import of it puts it into the page script, which the budget "
                f"of the first load counts as if it were not there (it is loaded by a dynamic import, when the section is opened)"
            )
    if not found:
        raise BuildError("esbuild's account of the bundle has no page script (app.js)")
    missing = [name for name in PETS_INPUTS if name not in held]
    if missing:
        raise BuildError(f"no output but the page script holds {missing[0]}: the code of the section Pet gear is not in the build as a chunk of its own")


#: The file of the code of the row of presets ("What should this kit be good at?"), by the name esbuild's metafile gives its input. The page script loads it by a dynamic import, once the page has shown and the
#: browser is idle: no output that a page loads by itself holds it.
PRESETS_INPUTS = ("ui/presets.js",)


def check_presets_chunk(meta: Mapping[str, Any]) -> None:
    """Refuse a bundle whose page script holds the code of the row of presets (a static import of it would put it into the first load, which the budget of the first load would count as if it were not there),
    and a bundle that has it in no output. ``meta`` is esbuild's metafile of the bundle of ``app.js``."""
    found = False
    held: set[str] = set()
    for output, info in meta.get("outputs", {}).items():
        mine = {name for name in ("/".join(str(n).replace("\\", "/").split("/")[-2:]) for n in info.get("inputs", {})) if name in PRESETS_INPUTS}
        if Path(str(info.get("entryPoint", ""))).name != "app.js":
            held |= mine
            continue
        found = True
        if mine:
            raise BuildError(
                f"the page script {Path(output).name} holds {sorted(mine)[0]}, the code of the row of presets: a static import of it puts it into the page script, which the budget "
                f"of the first load counts as if it were not there (it is loaded by a dynamic import, once the page has shown)"
            )
    if not found:
        raise BuildError("esbuild's account of the bundle has no page script (app.js)")
    missing = [name for name in PRESETS_INPUTS if name not in held]
    if missing:
        raise BuildError(f"no output but the page script holds {missing[0]}: the code of the row of presets is not in the build as a chunk of its own")


#: The files of the code of the glance block under the controls of a trio page (the verdict on the weapons, the caps strip and "Compare the setups"), by the names esbuild's metafile gives its inputs: the words of the
#: verdict and of the caps, the block and the comparison. The page is made with the block's words for the view it opens on; the page script loads the code by a dynamic import when the view changes (or the
#: comparison is opened) and the block loads the comparison when it is opened: no output that a page loads in its first load holds them, so that what the block says is not counted as if it were first-load code,
#: and the first load of a page does not grow with it.
GLANCE_INPUTS = ("weapons.js", "ui/glance.js", "ui/compare.js")


def _glance_inputs(info: Mapping[str, Any]) -> set[str]:
    """Which files of :data:`GLANCE_INPUTS` an output of esbuild's metafile is made of (named from ``static/`` or from the root of the repository)."""
    names = [str(name).replace("\\", "/") for name in info.get("inputs", {})]
    return {wanted for wanted in GLANCE_INPUTS if any(name == wanted or name.endswith("/" + wanted) for name in names)}


def check_glance_chunk(meta: Mapping[str, Any]) -> None:
    """Refuse a bundle whose page script holds the code of the glance block (a static import of it would put it into the first load, which the budget of the first load would count as if it were not there), a
    bundle that has it in no output, and a bundle whose chunk of the block also holds the comparison (a chunk of its own, loaded when it is opened). ``meta`` is esbuild's metafile of the bundle of ``app.js``."""
    found = False
    held: set[str] = set()
    for output, info in meta.get("outputs", {}).items():
        mine = _glance_inputs(info)
        if Path(str(info.get("entryPoint", ""))).name != "app.js":
            held |= mine
            if "ui/glance.js" in mine and "ui/compare.js" in mine:
                raise BuildError(f"the chunk {Path(output).name} holds ui/glance.js and ui/compare.js: the comparison is a chunk of its own, loaded by a dynamic import when it is opened")
            continue
        found = True
        if mine:
            raise BuildError(
                f"the page script {Path(output).name} holds {sorted(mine)[0]}, the code of the glance block under the controls: a static import of it puts it into the page script, which the budget "
                f"of the first load counts as if it were not there (it is loaded by a dynamic import, when the view changes)"
            )
    if not found:
        raise BuildError("esbuild's account of the bundle has no page script (app.js)")
    missing = [name for name in GLANCE_INPUTS if name not in held]
    if missing:
        raise BuildError(f"no output but the page script holds {missing[0]}: the code of the glance block is not in the build as a chunk of its own")


def _weights_input(name: str) -> str | None:
    """Which file of the code of the sliders an input of esbuild's metafile is, if it is one (named from ``static/`` or from the root of the repository)."""
    tail = "/".join(str(name).replace("\\", "/").split("/")[-2:])
    return tail if tail in WEIGHTS_INPUTS else None


def bundle_assets(
    *,
    keep_metafile: dict[str, Any] | None = None,
    keep_notfound_metafile: dict[str, Any] | None = None,
    engine: str = DEFAULT_ENGINE,
    service_address: str = DEFAULT_SERVICE_ADDRESS,
) -> tuple[Assets, dict[str, bytes]]:
    """Bundle and minify ``static/``: the module ``app.js`` and ``site.css`` together (``--splitting``: the code behind a dynamic import, the Upgrade section's, is
    a chunk of its own, and the code of a shared kit that the section loads by one is another), ``boot.js`` (which sets the saved theme before the page paints) as a
    classic script, and ``notfound.js``, the script of the 404 page, as a module of its own with nothing shared with the page script (:func:`check_notfound_script`). Names carry
    a hash of the content. The optimizer's files are made last (:func:`_bundle_engine`) and go under ``assets/engine/``. A dict given as ``keep_metafile`` is filled with esbuild's account
    of the bundle of the page script (what each output was made of), and one given as ``keep_notfound_metafile`` with that of the 404 script, for a test that looks at them. ``engine`` is the client the build
    lists (:data:`ENGINES`): the optimizer's files, or (``remote``) the remote client and evaluator and no worker or WebAssembly (:func:`_bundle_remote_engine`), for the service at ``service_address``."""
    common = ESBUILD_COMMON
    files: dict[str, bytes] = {}
    with tempfile.TemporaryDirectory() as scratch:
        main_out, boot_out, notfound_out = Path(scratch) / "main", Path(scratch) / "boot", Path(scratch) / "notfound"
        meta_path = Path(scratch) / "main-meta.json"
        _run_esbuild(
            [
                *common, "--format=esm", "--splitting", *ART_LOADER, f"--metafile={meta_path}", f"--outdir={main_out}",
                str(STATIC / "app.js"), str(STATIC / "site.css"),
            ]
        )
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        check_bundle_inputs(meta, "the page script")
        check_page_script(meta)
        check_weights_chunk(meta)
        check_exalt_chunk(meta)
        check_search_chunk(meta)
        check_browse_chunks(meta)
        check_finder_chunks(meta)
        check_pets_chunk(meta)
        check_presets_chunk(meta)
        check_glance_chunk(meta)
        if keep_metafile is not None:
            keep_metafile.update(meta)
        boot_meta_path = Path(scratch) / "boot-meta.json"
        _run_esbuild([*common, "--format=iife", f"--metafile={boot_meta_path}", f"--outdir={boot_out}", str(STATIC / "boot.js")])
        check_bundle_inputs(json.loads(boot_meta_path.read_text(encoding="utf-8")), "the script that sets the theme")
        notfound_meta = _bundle_notfound(notfound_out)  # (a bundle of its own: see there)
        if keep_notfound_metafile is not None:
            keep_notfound_metafile.update(notfound_meta)
        for folder in (main_out, boot_out, notfound_out):
            for path in sorted(folder.iterdir()):
                files[f"assets/{path.name}"] = path.read_bytes()

    def find(name: str, suffix: str) -> str:
        pattern = re.compile(rf"assets/{name}-[A-Z0-9]{{8}}\.{suffix}")
        found = [path for path in files if pattern.fullmatch(path)]
        if len(found) != 1:
            raise BuildError(f"esbuild did not produce exactly one {name}.{suffix}")
        return "/" + found[0]

    engine_assets = _bundle_engine(files) if engine == "browser" else _bundle_remote_engine(files, service_address)
    art_files = {_ART_FILE_HASH.sub("", name[len("assets/") : -len(".png")]): "/" + name for name in files if name.startswith("assets/") and name.endswith(".png") and "/" not in name[len("assets/") :]}
    return Assets(find("site", "css"), find("boot", "js"), find("app", "js"), engine_assets, find("notfound", "js"), art_files), files


def _bundle_engine(files: dict[str, bytes]) -> EngineAssets:
    """The optimizer: the client and the worker (bundled as modules into ``assets/engine/``, the worker with the solver's loader) and the
    solver's WebAssembly (copied there under a hash of its content), and the evaluator of a shared kit (a bundle of its own: the page loads it for a kit link,
    and the client does not carry it). Adds the four files to ``files``.

    ``node:module`` stays an external import: the solver's loader asks for it only when it finds itself in Node, which a browser never is.
    The worker file is a bundle of the project's own ``static/engine/worker.js`` and the solver's loader, and the loader carries a few strings that read like a
    path of a computer (a URL scheme, and folders of Emscripten's in-memory file system). The release check for local paths
    (:data:`trioforge.precompute.release.VENDOR_LITERALS`) lets exactly those quoted strings through in that file, a fixed number of times; they name no place on
    any computer, and every other match in the file, the project's own code included, still refuses the release.
    The target is Firefox 114 because module workers need it."""
    if not HIGHS_PACKAGE.is_file() or not HIGHS_WASM.is_file():
        raise BuildError("the solver package (highs) is missing: run `npm ci --ignore-scripts` first")
    version = json.loads(HIGHS_PACKAGE.read_text(encoding="utf-8"))["version"]
    pinned = json.loads((REPO_ROOT / "package.json").read_text(encoding="utf-8"))["dependencies"]["highs"]
    if version != pinned:
        raise BuildError(f"highs {version} is installed but package.json pins {pinned}: run `npm ci --ignore-scripts`")
    with tempfile.TemporaryDirectory() as scratch:
        out = Path(scratch) / "engine"
        meta_path = Path(scratch) / "engine-meta.json"
        _run_esbuild(
            [
                "--bundle",
                "--minify",
                "--charset=utf8",
                "--legal-comments=none",
                "--target=chrome110,firefox114,safari16.4",
                "--log-level=warning",
                "--entry-names=[name]-[hash]",
                "--format=esm",
                "--external:node:module",
                f"--metafile={meta_path}",
                f"--outdir={out}",
                str(STATIC / "engine" / "client.js"),
                str(STATIC / "engine" / "worker.js"),
                str(STATIC / "engine" / "kitvalue.js"),
            ]
        )
        check_bundle_inputs(json.loads(meta_path.read_text(encoding="utf-8")), "the engine")
        for path in sorted(out.iterdir()):
            files[f"{ENGINE_DIR}/{path.name}"] = path.read_bytes()
    wasm = HIGHS_WASM.read_bytes()
    digest = hashlib.sha256(wasm).hexdigest()
    wasm_name = f"{ENGINE_DIR}/highs-{digest.upper()[:16]}.wasm"
    files[wasm_name] = wasm

    def entry(name: str, suffix: str) -> EngineFile:
        pattern = re.compile(rf"{ENGINE_DIR}/{name}-[A-Z0-9]{{8}}\.{suffix}")
        found = [path for path in files if pattern.fullmatch(path)]
        if len(found) != 1:
            raise BuildError(f"esbuild did not produce exactly one engine {name}.{suffix}")
        return EngineFile("/" + found[0], len(files[found[0]]), _gzip_size(files[found[0]]))

    evaluator = entry("kitvalue", "js")
    return EngineAssets(
        highs=version,
        client=entry("client", "js"),
        worker=entry("worker", "js"),
        wasm=EngineFile("/" + wasm_name, len(wasm), _gzip_size(wasm), sha256=digest),
        kitvalue=EngineFile(evaluator.path, evaluator.bytes, evaluator.gzip, sha256=hashlib.sha256(files[evaluator.path.lstrip("/")]).hexdigest()),
    )


def _bundle_remote_engine(files: dict[str, bytes], address: str) -> EngineAssets:
    """The files of a remote build: the remote client and the remote evaluator (bundles of ``static/remote/``, each with the few small modules of the engine that check a request and a reply, and nothing of the worker, the
    solver, the model builder or the evaluator), under the names of the optimizer's client and evaluator in ``assets/engine/``: the page loads them from the manifest as it loads those. There is no worker and no WebAssembly.
    Adds the two files to ``files``. The target is the same as the optimizer's."""
    address = check_service_address(address)
    with tempfile.TemporaryDirectory() as scratch:
        out = Path(scratch) / "engine"
        meta_path = Path(scratch) / "engine-meta.json"
        _run_esbuild(
            [
                "--bundle",
                "--minify",
                "--charset=utf8",
                "--legal-comments=none",
                "--target=chrome110,firefox114,safari16.4",
                "--log-level=warning",
                "--entry-names=[name]-[hash]",
                "--format=esm",
                f"--metafile={meta_path}",
                f"--outdir={out}",
                str(STATIC / "remote" / "client.js"),
                str(STATIC / "remote" / "kitvalue.js"),
            ]
        )
        check_bundle_inputs(json.loads(meta_path.read_text(encoding="utf-8")), "the remote client and evaluator")
        for path in sorted(out.iterdir()):
            files[f"{ENGINE_DIR}/{path.name}"] = path.read_bytes()

    def entry(name: str) -> EngineFile:
        pattern = re.compile(rf"{ENGINE_DIR}/{name}-[A-Z0-9]{{8}}\.js")
        found = [path for path in files if pattern.fullmatch(path)]
        if len(found) != 1:
            raise BuildError(f"esbuild did not produce exactly one remote {name}.js")
        return EngineFile("/" + found[0], len(files[found[0]]), _gzip_size(files[found[0]]))

    evaluator = entry("kitvalue")
    return EngineAssets(
        highs=None,
        client=entry("client"),
        worker=None,
        wasm=None,
        kitvalue=EngineFile(evaluator.path, evaluator.bytes, evaluator.gzip, sha256=hashlib.sha256(files[evaluator.path.lstrip("/")]).hexdigest()),
        service=address,
    )


#: what the browser accepts as an engine file; the same patterns as static/engine/manifest.js
_ENGINE_PATHS = {
    "client": re.compile(r"/assets/engine/client-[A-Z0-9]{8,32}\.js"),
    "worker": re.compile(r"/assets/engine/worker-[A-Z0-9]{8,32}\.js"),
    "wasm": re.compile(r"/assets/engine/highs-[A-Z0-9]{8,32}\.wasm"),
    "kitvalue": re.compile(r"/assets/engine/kitvalue-[A-Z0-9]{8,32}\.js"),
}
_TRIO_SLUG = re.compile(r"[a-z]{3}-[a-z]{3}-[a-z]{3}")
_SHA256 = re.compile(r"[0-9a-f]{64}")
#: the data files: the name has the first 16 digits of the file's SHA-256 in capitals, and a bundle's the trio and the level it is for
_ITEMS_PATH = re.compile(r"/assets/engine/data/items-([A-Z0-9]{16})\.json")
_BUNDLE_PATH = re.compile(r"/assets/engine/data/([a-z]{3}-[a-z]{3}-[a-z]{3})-l([1-9][0-9]{0,2})-([A-Z0-9]{16})\.json")
_ENGINE_DATA_NAME = re.compile(r"assets/engine/data/(?:items|[a-z]{3}-[a-z]{3}-[a-z]{3}-l[1-9][0-9]{0,2})-[A-Z0-9]{16}\.json")
#: the release the manifests name, in the form the browser reads (static/engine/manifest.js)
_DATA_RELEASE = re.compile(r"data-[0-9]{4}-[0-9]{2}-[0-9]{2}")
_RULES_VERSION = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
MANIFEST_VERSION = 2
TRIO_MANIFEST_VERSION = 1


def _data_file(file: EngineFile, what: str) -> dict[str, object]:
    """A data file of the manifest: its address, sizes and SHA-256, the digest being the one the name carries."""
    digest = file.sha256
    if not isinstance(digest, str) or not _SHA256.fullmatch(digest):
        raise BuildError(f"{what} needs its SHA-256 (64 lower-case hexadecimal digits): the worker checks the file by it")
    for number in (file.bytes, file.gzip):
        if isinstance(number, bool) or not isinstance(number, int) or number < 0:
            raise BuildError(f"{what} needs its sizes as whole numbers of bytes")
    return {"path": file.path, "bytes": file.bytes, "gzip": file.gzip, "sha256": digest}


def _canonical(document: Mapping[str, object]) -> bytes:
    """A manifest as canonical JSON (sorted keys, no spaces, one newline at the end), so that a build is reproducible."""
    return (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def _release(data_files: EngineData) -> dict[str, str]:
    """The release the manifests name, in the form the browser reads."""
    release, rules = data_files.data_release, data_files.rules_version
    if not isinstance(release, str) or not _DATA_RELEASE.fullmatch(release):
        raise BuildError(f"the data release {release!r} is not one the browser reads (data-YYYY-MM-DD)")
    if not isinstance(rules, str) or not _RULES_VERSION.fullmatch(rules):
        raise BuildError(f"the rules version {rules!r} is not one the browser reads (YYYY-MM-DD)")
    return {"data_release": release, "rules_version": rules}


def _check_trio(slug: object, levels: Mapping[int, EngineFile]) -> None:
    """A trio the browser would read: a code of three groups of three letters, and from one to eight levels, each a whole number up to 100."""
    if not isinstance(slug, str) or not _TRIO_SLUG.fullmatch(slug):
        raise BuildError(f"the trio {slug!r} has a code the browser would not read")
    if (
        not levels
        or len(levels) > MANIFEST_MAX_LEVELS
        or any(isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= MANIFEST_MAX_LEVEL for n in levels)
    ):
        raise BuildError(
            f"the trio {slug!r} needs its levels as one to {MANIFEST_MAX_LEVELS} whole numbers from 1 to {MANIFEST_MAX_LEVEL}"
        )


def trio_manifest_name(slug: str) -> str:
    """The address of the manifest of a trio in the site (without the first slash): ``engine-trios/<trio>.json``."""
    if not isinstance(slug, str) or not _TRIO_SLUG.fullmatch(slug):
        raise BuildError(f"the trio {slug!r} has a code the browser would not read")
    return f"{TRIO_MANIFEST_DIR}/{slug}.json"


def render_manifest(engine: EngineAssets, data_files: EngineData) -> bytes:
    """``engine-manifest.json`` (:data:`MANIFEST_FILE`), version 2: the optimizer's three files and the evaluator of a shared kit with their sizes (the
    WebAssembly and the evaluator with the SHA-256 that the worker, and the page, check them by), the item table, the release of
    the data, and each trio with the levels a request may name (``"trios": {slug: [50, 55]}``; the bundles are in the manifest of the trio,
    :func:`render_trio_manifest`), as canonical JSON (sorted keys, no spaces), so that a build is reproducible. The browser reads it as
    strictly as it reads a request, so anything it would refuse is refused here, at build time. A remote build (``engine.service``, the address of the kit service) names the service in place of the solver, the
    worker and the WebAssembly, which it has none of."""
    remote = engine.service is not None
    for role in ("client", "kitvalue") if remote else ("client", "worker", "wasm", "kitvalue"):
        path = getattr(engine, role).path
        if not _ENGINE_PATHS[role].fullmatch(path):
            raise BuildError(f"the engine file {role} has a path the browser would not load: {path!r}")
    if remote and (engine.worker is not None or engine.wasm is not None or engine.highs is not None):
        raise BuildError("a build that asks a server has no worker, no WebAssembly and no solver")
    digest = None if remote else engine.wasm.sha256
    if not remote and (not isinstance(digest, str) or not _SHA256.fullmatch(digest) or not engine.wasm.path.endswith(f"highs-{digest[:16].upper()}.wasm")):
        raise BuildError("the WebAssembly needs its SHA-256 (64 lower-case hexadecimal digits, the first 16 of them the ones in its name)")
    evaluator = engine.kitvalue.sha256
    if not isinstance(evaluator, str) or not _SHA256.fullmatch(evaluator):
        raise BuildError("the evaluator of a shared kit needs its SHA-256 (64 lower-case hexadecimal digits): the page checks the script by it before it runs it")
    items = _data_file(data_files.items, "the item table")
    found = _ITEMS_PATH.fullmatch(items["path"])  # type: ignore[arg-type]
    if found is None or found.group(1) != str(items["sha256"])[:16].upper():
        raise BuildError(f"the engine file items has a path the browser would not load or that does not carry its SHA-256: {items['path']!r}")
    if not data_files.bundles:
        raise BuildError("the manifest needs at least one trio")
    if len(data_files.bundles) > MANIFEST_MAX_TRIOS:
        raise BuildError(f"the manifest lists {len(data_files.bundles)} trios, and the browser reads at most {MANIFEST_MAX_TRIOS}")
    listed: dict[str, list[int]] = {}
    for slug in sorted(data_files.bundles):
        _check_trio(slug, data_files.bundles[slug])
        listed[slug] = sorted(data_files.bundles[slug])

    def part(file: EngineFile) -> dict[str, object]:
        return {"path": file.path, "bytes": file.bytes, "gzip": file.gzip}

    top = data_files.top_tier
    if type(top) is not int or not rules_module.DEFAULT_TOP_TIER <= top <= rules_module.TOP_TIER_CEILING:
        raise BuildError(f"the top tier {top!r} is not one the browser reads ({rules_module.DEFAULT_TOP_TIER} to {rules_module.TOP_TIER_CEILING})")
    document: dict[str, object] = {
        "version": MANIFEST_VERSION,
        **_release(data_files),
        **({"top_tier": top} if top > rules_module.DEFAULT_TOP_TIER else {}),  # (a manifest without it is a world of ten tiers: every build of one is what it was)
        "client": part(engine.client),
        "kitvalue": {**part(engine.kitvalue), "sha256": evaluator},
        "items": items,
        "trios": listed,
    }
    if remote:
        document["service"] = {"address": check_service_address(engine.service)}
    else:
        document.update({"highs": engine.highs, "worker": part(engine.worker), "wasm": {**part(engine.wasm), "sha256": digest}})
    return _canonical(document)


# The line breaks that the template leaves between two tags of the main part of a trio page, left out where no browser draws them: after (or before) the tag of a
# block, a list item, a table cell, an option, a summary (a select is inline, so its tag is not one of them). They are the markup that the page pays for its controls with (the largest trio page is a few bytes under
# its limit), so a break stays where a gap would be drawn: between two inline tags (two spans, a link and a link) and in the head, the scripts and the footer.
_BLOCK_TAGS = "li|ul|ol|p|div|section|summary|fieldset|legend|option|optgroup|table|thead|tbody|tr|th|td|caption|dl|dt|dd|h[1-6]"
# (the opening tag of a folded block is one of them, its closing tag is not: the end of such a block stays the end of a line, which is where the tests and the tools that
# measure a section of a page read it)
_BLOCK_GAP = re.compile(rb"(<details(?=[\s>])[^<>]*>|</?(?:" + _BLOCK_TAGS.encode() + rb")(?=[\s>])[^<>]*>)\n(?=<)")
# (and the break before the closing tag of a block, whatever tag it follows but a span: it is the end of a line, which a browser does not draw; the end of the span of a
# choice stays a line of its own, as the tests that measure what a control adds to the page read it)
_BLOCK_END = re.compile(rb"(?<!</span)(>)\n(?=</(?:" + _BLOCK_TAGS.encode() + rb"|details)>)")


# The text of the main part, between a tag and the next: the template's autoescape writes an apostrophe as &#39; and a quote as &#34; (five bytes for one), and a trio page has some 150 of them in its
# words. In a text they are the characters themselves; in a tag (a title, a data attribute, where a quote would end the value) they stay as they are, and so does everything outside the main part.
_TEXT = re.compile(rb"(?<=>)([^<>]*&#3[49];[^<>]*)(?=<)")


def _plain_quotes(match: re.Match[bytes]) -> bytes:
    return match.group(1).replace(b"&#39;", b"'").replace(b"&#34;", b'"')


def tighten_main(html: bytes) -> bytes:
    """The page with the line breaks between two tags that no browser draws left out of its ``<main>`` (see ``_BLOCK_GAP``), and the apostrophes and quotes of its texts written as themselves
    (``_TEXT``); what is outside it is as it was."""
    start = html.find(b"<main")
    end = html.find(b"</main>", start)
    if start < 0 or end < 0:
        return html
    # (the slice takes the "<" of the closing tag too: the pattern looks for a "<" after a line break)
    main = _BLOCK_END.sub(rb"\1", _BLOCK_GAP.sub(rb"\1", html[start : end + 1]))
    if b"<script" not in main and b"<style" not in main:  # (the text of a script or a style is not read for entities: a page's main part has none, and one would be left as it is)
        main = _TEXT.sub(_plain_quotes, main)
    return html[:start] + main + html[end + 1 :]


def render_trio_manifest(slug: str, data_files: EngineData) -> bytes:
    """``engine-trios/<trio>.json`` (:func:`trio_manifest_name`), version 1: the bundle of the trio at each of its levels, with its path, sizes and
    SHA-256, and the release of the data, which the worker checks against the main manifest's. Canonical JSON, and as strict as the browser's
    reader: a bundle whose file name does not carry the trio, the level and its digest is refused here."""
    trio_manifest_name(slug)  # (refuses a name that is not a trio code)
    by_level = data_files.bundles.get(slug)
    if by_level is None:
        raise BuildError(f"the trio {slug!r} has no bundles")
    _check_trio(slug, by_level)
    bundles: dict[str, object] = {}
    for level in sorted(by_level):
        what = f"the bundle of the trio {slug!r} at level {level}"
        entry = _data_file(by_level[level], what)
        found = _BUNDLE_PATH.fullmatch(entry["path"])  # type: ignore[arg-type]
        if found is None or (found.group(1), int(found.group(2))) != (slug, level) or found.group(3) != str(entry["sha256"])[:16].upper():
            raise BuildError(
                f"the engine file bundle of the trio {slug!r} at level {level} has a path the browser would not load or that does not "
                f"carry the trio, the level and its SHA-256: {entry['path']!r}"
            )
        bundles[str(level)] = entry
    return _canonical({"version": TRIO_MANIFEST_VERSION, **_release(data_files), "trio": slug, "bundles": bundles})


def engine_check_job(items: data.BrowserFile, trios: Sequence[data.TrioResults], top: int = rules_module.DEFAULT_TOP_TIER) -> dict[str, Any]:
    """The job handed to ``check_engine_data.mjs``: the item table and the bundle of each trio, and the top tier of the world of the build as ``top`` when it is above 10 (a job without it is a world of ten tiers)."""
    job: dict[str, Any] = {
        "items": {"name": items.name, "text": items.raw.decode("utf-8")},
        "bundles": [{"name": f"{trio.meta.slug}/{trio.bundle.name}", "text": trio.bundle.raw.decode("utf-8")} for trio in trios],
    }
    if top > rules_module.DEFAULT_TOP_TIER:
        job["top"] = top
    return job


def check_engine_data(items: data.BrowserFile, trios: Sequence[data.TrioResults], top: int = rules_module.DEFAULT_TOP_TIER) -> dict[str, int]:
    """Run the browser engine's own readers (``static/engine/items.js`` and ``profile.js``, in Node: ``check_engine_data.mjs``) on the item table and on the
    bundles that are about to be published, so that what the worker would refuse stops the build. The item table is read with ``readItemTable`` and then
    worked out with ``atTier`` at every tier of every record; each bundle is read with ``readBundle``, its tier and weapon rules are compiled, and
    ``assembleProfile`` is run for every race, role, buff set and evidence level it lists. A refusal is a :class:`BuildError` that names the file and the
    record. Returns what was gone through: ``records``, ``tiers`` (of each), ``bundles`` and ``profiles``. ``top`` is the top tier of the world of the build (:func:`engine_check_job` hands it on when it is above 10)."""
    node = shutil.which("node")
    if node is None or not CHECK_SCRIPT.is_file():
        raise BuildError("Node is needed to check the engine's data with the engine's own readers: run `npm ci --ignore-scripts` first")
    job = engine_check_job(items, trios, top)
    try:
        done = subprocess.run(
            [node, str(CHECK_SCRIPT)], input=json.dumps(job), capture_output=True, text=True, encoding="utf-8", timeout=600, check=False, cwd=REPO_ROOT
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise BuildError(f"the check of the engine's data could not run ({type(error).__name__})") from None
    try:
        report = json.loads(done.stdout)
        problems, more, checked = report["problems"], int(report["more"]), report["checked"]
    except (ValueError, KeyError, TypeError):
        first = next((line for line in (done.stderr or "").splitlines() if line.strip()), "no message")
        raise BuildError(f"the check of the engine's data failed: {first.strip()[:200]}") from None
    if done.returncode != 0:
        raise BuildError(f"the check of the engine's data failed with status {done.returncode}")
    if problems:
        lines = [
            f"{problem['file']}: {'record ' + problem['record'] + ': ' if problem['record'] else ''}{problem['message']}"
            for problem in problems[:3]
        ]
        rest = len(problems) - 3 + more
        raise BuildError("the engine's own readers refuse the data: " + "; ".join(lines) + (f" (and {rest} more)" if rest > 0 else ""))
    return {name: int(checked[name]) for name in ("records", "tiers", "bundles", "profiles")}


def publish_engine_data(files: dict[str, bytes], items: data.BrowserFile, trios: Sequence[data.TrioResults], top: int = rules_module.DEFAULT_TOP_TIER) -> EngineData:
    """Put the results' item table and the bundle of each trio into ``files`` under hashed names (``assets/engine/data/``), byte for
    byte as the results hold them, and say what was put where. The same bytes always have the same name."""

    def put(stem: str, raw: bytes) -> EngineFile:
        digest = hashlib.sha256(raw).hexdigest()
        name = f"{ENGINE_DATA_DIR}/{stem}-{digest.upper()[:16]}.json"
        files[name] = raw
        return EngineFile("/" + name, len(raw), _gzip_size(raw), sha256=digest)

    releases = {(trio.meta.data_tag, trio.meta.rules_version) for trio in trios}
    if len(releases) != 1:
        raise BuildError("the trios are not of one data release and one rules version, which the manifests name")
    ((release, rules),) = releases
    bundles: dict[str, dict[int, EngineFile]] = {}
    for trio in trios:
        bundles.setdefault(trio.meta.slug, {})[trio.meta.level] = put(f"{trio.meta.slug}-l{trio.meta.level}", trio.bundle.raw)
    return EngineData(put("items", items.raw), bundles, release, rules, top)


# ---- headers ---------------------------------------------------------------------------------------------------------------------------


def _header_blocks(text: str) -> list[tuple[str, list[tuple[int, str, str]]]]:
    """The blocks of a headers file: each path pattern (a line that starts with no space) and the header lines under it as
    ``(line number, name, value)``."""
    blocks: list[tuple[str, list[tuple[int, str, str]]]] = []
    for number, line in enumerate(text.splitlines()):
        if not line.strip() or line.lstrip().startswith("#"):  # a blank line or a comment
            continue
        if line[0] in " \t":
            if not blocks:
                raise BuildError("site/_headers has a header line before any path pattern")
            name, _, value = line.partition(":")
            blocks[-1][1].append((number, name.strip(), value.strip()))
        else:
            blocks.append((line.strip(), []))
    return blocks


def render_headers(text: str, *, noindex: bool, analytics: bool = False, service: str | None = None) -> str:
    """The committed ``site/_headers``, checked against the policy this program expects, plus the noindex header if asked, and with the two hosts of the beacon in the policy
    (:data:`ANALYTICS_CSP`) for a build with an analytics token (``analytics``): the committed file stays the policy with no host, and is refused if it names one. A remote build whose service is
    on another site (``service``, its address: :func:`service_origin`) has the origin of that site in ``connect-src``, and nothing else added; the address that is a path of the site adds nothing. A remote build (``service``
    given) loads no WebAssembly, so its policy has no ``'wasm-unsafe-eval'`` in ``script-src``; the default build's is as it was.

    The first block (``/*``) is what every path gets and must carry the content security policy. The only caching rule is
    the one for ``/assets/*`` (:data:`ASSET_CACHE`); no other path may set ``Cache-Control``, so the pages and the data
    keep the host's default, which is to ask again on every visit. The noindex header is for every path, so it goes at the
    end of the first block (a header appended to the end of the file would belong to the last block, here the assets)."""
    lines = text.splitlines()
    if not lines or lines[0] != "/*":
        raise BuildError("site/_headers must start with the path pattern /*")
    blocks = _header_blocks(text)
    csp = [value for _, name, value in blocks[0][1] if name == "Content-Security-Policy"]
    if csp != [CSP] or sum(1 for line in lines if line.strip().startswith("Content-Security-Policy:")) != 1:
        raise BuildError("site/_headers does not carry exactly the Content-Security-Policy this site is built for")
    for pattern, headers in blocks:
        for _, name, value in headers:
            if name.lower() == "cache-control" and (pattern != ASSET_PATTERN or value != ASSET_CACHE):
                raise BuildError(
                    f"site/_headers sets Cache-Control to {value!r} for {pattern}: only {ASSET_PATTERN} is cached, "
                    f"as {ASSET_CACHE!r}; the pages and the data are checked again on every visit"
                )
    if not text.endswith("\n"):
        text += "\n"
    policy = ANALYTICS_CSP if analytics else CSP
    origin = None if service is None else service_origin(check_service_address(service))
    if origin is not None:
        policy = _service_csp(policy, origin)
    if service is not None:
        policy = _remote_csp(policy)  # (a remote build loads no WebAssembly)
    text = text.replace(CSP, policy)  # (the file has the policy once, checked above)
    if noindex:
        lines = text.splitlines()
        after = blocks[0][1][-1][0] if blocks[0][1] else 0  # the last header line of the first block
        lines.insert(after + 1, "  X-Robots-Tag: noindex")
        text = "\n".join(lines) + "\n"
    return text


# ---- budgets ---------------------------------------------------------------------------------------------------------------------------


#: what the messages of :func:`check_budgets` call the entry pages
ENTRY_PAGE_NAMES = {"home": "home page", "notfound": "404 page", "finder": "trio finder page"}
#: the entry pages that run no page script and may carry no data for the counter, and what marks a script for it (the host it is loaded from, the script's name and the attribute that holds its token: no
#: page of any build has one, the page script adds the counter), in lower case
NO_BEACON = ("notfound",)
BEACON_MARKERS = ("cloudflareinsights", "beacon.min.js", "data-cf-beacon")


def _policy_problem(text: str) -> str | None:
    """What is wrong with the policy that a page gives in a ``<meta http-equiv="Content-Security-Policy">`` element, as a clause that follows the name of the page, or None when it is the one
    policy :data:`NOTFOUND_POLICY`, once, before the first stylesheet or script of the page (a policy governs what comes after it)."""
    metas = [
        found
        for found in re.finditer(r"<meta\b[^>]*>", text, re.IGNORECASE)
        if re.search(r"""http-equiv\s*=\s*["']content-security-policy["']""", found.group(0), re.IGNORECASE)
    ]
    if len(metas) != 1:
        return f"has {len(metas)} <meta> policies, and needs one: {NOTFOUND_POLICY!r}"
    content = re.search(r"""\bcontent\s*=\s*(?:"([^"]*)"|'([^']*)')""", metas[0].group(0), re.IGNORECASE)
    value = None if content is None else html_module.unescape(content.group(1) if content.group(1) is not None else content.group(2))
    if value is None or " ".join(value.split()) != NOTFOUND_POLICY:
        return f"has a <meta> policy of {value!r}, and needs {NOTFOUND_POLICY!r}: it adds to the header's, so nothing on the page can load a script of another site or send anything"
    loads = [found.start() for found in re.finditer(r"<(?:link|script)\b", text, re.IGNORECASE)]
    if loads and metas[0].start() > min(loads):
        return "has its policy after the first thing it loads, which the policy then does not govern"
    return None


def check_counter(pages: Mapping[str, bytes], token: str | None) -> None:
    """Hold the pages of a build to its setting for page counts; raise :class:`BuildError` naming each page that breaks it.

    No page of any build carries a script for the counter, or any other mark of one (:data:`BEACON_MARKERS`): the page script adds it. With no ``token`` no page carries data for it either (the build
    is what it was). With one, every page but ``404.html`` carries :func:`counter_meta` once, in its head, and mentions the counter's data nowhere else; ``404.html`` carries none (it does not run
    the page script, and :func:`check_budgets` holds the rest of what is asked of it)."""
    problems: list[str] = []
    expected = None if token is None else counter_meta(token)
    for name, content_bytes in sorted(pages.items()):
        text = content_bytes.decode("utf-8", errors="replace")
        lowered = text.lower()
        marked = next((marker for marker in BEACON_MARKERS if marker in lowered), None)
        if marked is not None:
            problems.append(f"{name} carries an analytics beacon ({marked}): the page script adds the counter, no page carries a script for it")
        data = lowered.count(COUNTER_META)
        if expected is None:
            if data:
                problems.append(f"{name} has counter data in a build with no token")
        elif name == "404.html":
            if data:
                problems.append(f"{name} has counter data, and the 404 page has none")
        elif text.count(expected) != 1 or data != 1:
            problems.append(f"{name} has {text.count(expected)} counter data of the token of this build ({data} in all), and needs exactly one")
        elif "</head>" in text and text.index(expected) > text.index("</head>"):
            problems.append(f"{name} has its counter data not in the head")
    if problems:
        raise BuildError("; ".join(problems))


def _gzip_size(content_bytes: bytes) -> int:
    return len(gzip.compress(content_bytes, 9, mtime=0))


class _GzipSizes:
    """The gzip size of some content, worked out once however often it is asked for: the budgets ask for the size of the stylesheet and of the page code once for every page that loads them, and
    for the largest of a kind and then again for each one over its limit. ``fill`` works a list of contents out ahead on ``jobs`` threads (the compressor lets go of the interpreter while it works, so they run side by
    side); a size is the same whoever works it out and whenever, so neither the memory nor the threads change a figure."""

    def __init__(self, jobs: int = 1) -> None:
        self._sizes: dict[bytes, int] = {}
        self._jobs = jobs

    def __call__(self, content_bytes: bytes) -> int:
        size = self._sizes.get(content_bytes)
        if size is None:
            size = self._sizes[content_bytes] = _gzip_size(content_bytes)
        return size

    def fill(self, contents: Iterable[bytes]) -> None:
        """Work out, ahead of being asked, the size of every one of ``contents`` not yet known (the largest first, so that the threads finish together)."""
        todo = sorted({content for content in contents if content not in self._sizes}, key=len, reverse=True)
        if self._jobs < 2 or len(todo) < 2:
            return
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(self._jobs, len(todo))) as pool:
            for content, size in zip(todo, pool.map(_gzip_size, todo)):
                self._sizes[content] = size


def check_budgets(
    files: Mapping[str, bytes],
    *,
    trio_pages: Sequence[str],
    first_load_assets: Mapping[str, Sequence[str]],
    item_pages: Sequence[str] = (),
    entry_pages: Mapping[str, str] | None = None,
    list_pages: Sequence[str] = (),
    zone_pages: Sequence[str] = (),
    zones_page: str | None = None,
    jobs: int = 1,
) -> dict[str, int]:
    """Measure the page budgets; raise :class:`BudgetError` naming each that is broken. ``jobs`` is the number of threads that work out the gzip sizes (each size is worked out once; the figures do not depend on it). Every page has two scripts, the boot script and the page script, in every build: the counter's script is added
    by the page script and is in no page (:func:`check_counter` holds the pages to that).

    Returns the sizes of the largest trio page: ``trio_html`` (raw), the gzip sizes of its HTML, stylesheet and scripts
    (``first_load_*``; WebAssembly is not loaded on a first view) and the raw size of its scripts (``first_load_js``), what is loaded on
    first use, raw and gzipped, in all (``lazy_js``, ``lazy_js_gzip``: the scripts directly under ``assets/`` that no page loads by itself, and their stylesheets) and for the
    largest chunk of it (``lazy_chunk_js``, ``lazy_chunk_js_gzip``; ``lazy_chunks`` counts them: a chunk is a script and the stylesheet beside it), all the JavaScript but the
    optimizer's, raw (``total_js``: reported, no budget), the largest shard raw and gzipped, and ``first_view_gzip``: the first load plus the largest shard, the weight of a first switch.

    ``item_pages`` are the pages of the items (``item/<key>/index.html``): each has :data:`LIMITS` ``item_html`` bytes raw and ``item_html_gzip`` gzipped, and loads the files that
    ``first_load_assets`` gives it (the stylesheet, the boot script and the page script that every page loads) and nothing else, in two scripts: a page of an item that named another file
    (the chunk of the Upgrade section, say) or carried a script of its own would load more than the first load the budgets count. ``item_pages`` is their number, ``largest_item`` and
    ``largest_item_gzip`` the sizes of the largest.

    ``list_pages`` are the page of the search and the pages of the A to Z list of the items (``search/index.html``, ``items/index.html``, ``items/<letter>/index.html``): each has :data:`LIMITS` ``items_html`` bytes raw and
    ``items_html_gzip`` gzipped and loads the first load every page has and nothing else, in two scripts, as a page of an item does; ``list_pages`` is their number and ``largest_list`` and ``largest_list_gzip`` the sizes of the
    largest. The index of the search (``data/search.json``) is held to ``search_index`` bytes raw and ``search_index_gzip`` gzipped, and reported as ``search_index`` and ``search_index_gzip``.

    ``zone_pages`` are the pages of the zones (``zone/<slug>/index.html``) and ``zones_page`` the index of them: each is held to its own limits (``zone_html``, ``zones_html`` and their gzip limits) and loads the first load that
    every page has and nothing else, in two scripts, as an item page does. The files of the kits that the pages of items and of zones fetch (``data/item/<key>.json``, ``data/<trio>/marks.json``) are held to ``item_use`` and ``marks``
    (and their gzip limits); ``zone_pages`` is their number, ``largest_zone`` the size of the largest (``_gzip`` its gzip size), ``largest_item_use`` and ``largest_marks`` those of the largest of each file.

    ``entry_pages`` are the two pages that have a first load of their own, by label: ``{"home": "index.html", "notfound": "404.html"}``. Each is held to the limits of its label
    (``home_html``, ``home_html_gzip``; ``notfound_html``, ``notfound_html_gzip``) and to the budgets of a first load, and loads the files ``first_load_assets`` gives it and nothing else, in two
    scripts: a page that named another file, or carried a script of its own, would load more than its first load. The 404 page has its own script in place of the page script, and may carry no
    analytics beacon (:data:`BEACON_MARKERS`), and no data for the page counter: it does not run the page script, which is what adds the counter. It must also give its own policy, :data:`NOTFOUND_POLICY`, once, in a
    meta element before the first stylesheet or script, which keeps a beacon that the host puts into it from loading or sending anything even where the header would allow it. Sizes are reported as ``<label>_html``, ``<label>_html_gzip`` and
    ``<label>_first_load_gzip`` (the page's HTML, stylesheet and scripts, gzipped).

    Every script in ``files`` is counted by one budget or another: the first load's (the files the pages name in ``first_load_assets``), the code loaded on first
    use, or the optimizer's client and worker. A script that is none of them (at the root of the site, in a folder of its own below ``assets/``, or in the optimizer's
    folder under another name) is a budget broken: it is named.
    """
    problems: list[str] = []
    gzipped = _GzipSizes(jobs)
    gzipped.fill(content for name, content in files.items() if not name.endswith((".png", ".wasm")))  # (what no budget gzips is left out: the pictures and the WebAssembly)
    sizes = {
        "trio_html": 0,
        "first_load_html_gzip": 0,
        "first_load_css_gzip": 0,
        "first_load_js": 0,
        "first_load_js_gzip": 0,
        "first_load_gzip": 0,
    }
    worst = ""
    for page in trio_pages:
        html = files[page]
        loaded = first_load_assets[page]
        html_gz = gzipped(html)
        css_gz = sum(gzipped(files[a]) for a in loaded if a.endswith(".css"))
        js_gz = sum(gzipped(files[a]) for a in loaded if a.endswith(".js"))
        js_raw = sum(len(files[a]) for a in loaded if a.endswith(".js"))
        if len(html) > sizes["trio_html"] or not worst:
            worst = page
            sizes.update(
                trio_html=len(html),
                first_load_html_gzip=html_gz,
                first_load_css_gzip=css_gz,
                first_load_js=js_raw,
                first_load_js_gzip=js_gz,
                first_load_gzip=html_gz + css_gz + js_gz,
            )
        if len(html) > LIMITS["trio_html"]:
            problems.append(f"trio page HTML {page} is {len(html) / 1024:.1f} KB (limit {LIMITS['trio_html'] // 1024} KB)")
        if js_raw > LIMITS["first_load_js"]:
            problems.append(f"first-load JS of {page} is {js_raw / 1024:.1f} KB raw (limit {LIMITS['first_load_js'] // 1024} KB)")
        if js_gz > LIMITS["first_load_js_gzip"]:
            problems.append(f"first-load JS of {page} is {js_gz / 1024:.1f} KB gzip (limit {LIMITS['first_load_js_gzip'] // 1024} KB)")
        if html_gz + css_gz + js_gz > LIMITS["first_load_gzip"]:
            problems.append(
                f"first load of {page} is {(html_gz + css_gz + js_gz) / 1024:.1f} KB gzip (limit {LIMITS['first_load_gzip'] // 1024} KB)"
            )
    # the optimizer is loaded on request: its files are not JavaScript on a page, they have their own budgets
    engine = {name: content_bytes for name, content_bytes in files.items() if name.startswith(f"{ENGINE_DIR}/")}
    # What a page loads only when its Upgrade section is used: every script directly under assets/ that no page loads by itself, and the stylesheet esbuild writes for a chunk. The
    # scripts are the first load, this, and the optimizer's client and worker, exactly: one that none of the budgets counts is refused, not only reported.
    first_load = {name for names in first_load_assets.values() for name in names}
    scripts = {name for name in files if name.endswith(_SCRIPT_SUFFIXES) and name != WORKER_FILE}  # (the worker of a service origin is server code, with a budget of its own below)
    if WORKER_FILE in files and len(files[WORKER_FILE]) > LIMITS["worker"]:
        problems.append(f"{WORKER_FILE} is {len(files[WORKER_FILE]) / 1024:.1f} KB (limit {LIMITS['worker'] // 1024} KB)")
    sizes["worker"] = len(files.get(WORKER_FILE, b""))
    lazy = {name: content_bytes for name, content_bytes in files.items() if _LAZY_FILE.fullmatch(name) and name not in first_load}
    uncounted = sorted(name for name in scripts if name not in first_load and name not in lazy and not _ENGINE_SCRIPT.fullmatch(name))
    if uncounted:
        problems.append("JavaScript that no budget counts: " + ", ".join(uncounted))
    sizes["total_js"] = sum(len(files[name]) for name in scripts if name in first_load or name in lazy)
    sizes["lazy_js"] = sum(len(content_bytes) for content_bytes in lazy.values())
    sizes["lazy_js_gzip"] = sum(gzipped(content_bytes) for content_bytes in lazy.values())
    chunks = _lazy_chunks(lazy)
    raw_of = {key: sum(len(lazy[name]) for name in names) for key, names in chunks.items()}
    gzip_of = {key: sum(gzipped(lazy[name]) for name in names) for key, names in chunks.items()}
    sizes["lazy_chunks"] = len(chunks)
    sizes["lazy_chunk_js"] = max(raw_of.values(), default=0)
    sizes["lazy_chunk_js_gzip"] = max(gzip_of.values(), default=0)
    for key in sorted(chunks):
        if raw_of[key] > LIMITS["lazy_chunk_js"]:
            problems.append(f"the chunk {key} of the code loaded on first use is {raw_of[key] / 1024:.1f} KB raw (limit {LIMITS['lazy_chunk_js'] // 1024} KB for a chunk)")
        if gzip_of[key] > LIMITS["lazy_chunk_js_gzip"]:
            problems.append(f"the chunk {key} of the code loaded on first use is {gzip_of[key] / 1024:.1f} KB gzip (limit {LIMITS['lazy_chunk_js_gzip'] // 1024} KB for a chunk)")
    if sizes["lazy_js"] > LIMITS["lazy_total_js"]:
        problems.append(f"the code loaded on first use is {sizes['lazy_js'] / 1024:.1f} KB raw in all its chunks (limit {LIMITS['lazy_total_js'] // 1024} KB)")
    for role in ("client", "worker"):
        sizes[f"engine_{role}_gzip"] = sum(gzipped(c) for name, c in engine.items() if name.startswith(f"{ENGINE_DIR}/{role}-") and name.endswith(".js"))
    sizes["engine_js_gzip"] = sizes["engine_client_gzip"] + sizes["engine_worker_gzip"]
    evaluators = [c for name, c in engine.items() if name.startswith(f"{ENGINE_DIR}/kitvalue-") and name.endswith(".js")]
    sizes["engine_kitvalue"] = sum(len(c) for c in evaluators)
    sizes["engine_kitvalue_gzip"] = sum(gzipped(c) for c in evaluators)
    sizes["engine_wasm"] = sum(len(c) for name, c in engine.items() if name.endswith(".wasm"))
    if sizes["engine_js_gzip"] > LIMITS["engine_js_gzip"]:
        problems.append(f"engine JS is {sizes['engine_js_gzip'] / 1024:.1f} KB gzip (limit {LIMITS['engine_js_gzip'] // 1024} KB)")
    if sizes["engine_kitvalue"] > LIMITS["engine_kitvalue"]:
        problems.append(f"the evaluator of a shared kit is {sizes['engine_kitvalue'] / 1024:.1f} KB raw (limit {LIMITS['engine_kitvalue'] // 1024} KB)")
    if sizes["engine_kitvalue_gzip"] > LIMITS["engine_kitvalue_gzip"]:
        problems.append(f"the evaluator of a shared kit is {sizes['engine_kitvalue_gzip'] / 1024:.1f} KB gzip (limit {LIMITS['engine_kitvalue_gzip'] // 1024} KB)")
    if sizes["engine_wasm"] > LIMITS["engine_wasm"]:
        problems.append(
            f"engine WebAssembly is {sizes['engine_wasm'] / 1024 / 1024:.2f} MB (limit {LIMITS['engine_wasm'] // 1024 // 1024} MB)"
        )
    shards = {name: content_bytes for name, content_bytes in files.items() if _SHARD_FILE.fullmatch(name)}
    sizes["largest_shard"] = max((len(content_bytes) for content_bytes in shards.values()), default=0)
    sizes["largest_shard_gzip"] = max((gzipped(content_bytes) for content_bytes in shards.values()), default=0)
    sizes["first_view_gzip"] = sizes["first_load_gzip"] + sizes["largest_shard_gzip"]
    for name, content_bytes in sorted(shards.items()):
        if len(content_bytes) > LIMITS["shard"]:
            problems.append(f"shard {name} is {len(content_bytes) / 1024:.1f} KB (limit {LIMITS['shard'] // 1024} KB)")
        zipped = gzipped(content_bytes)
        if zipped > LIMITS["shard_gzip"]:
            problems.append(f"shard {name} is {zipped / 1024:.1f} KB gzip (limit {LIMITS['shard_gzip'] // 1024} KB)")
    # a role's runner-up file is fetched whole as well, and has every tier of the run in it: it is held to the budget of a shard
    runnerups = {name: content_bytes for name, content_bytes in files.items() if _RUNNERUP_FILE.fullmatch(name)}
    sizes["largest_runnerup"] = max((len(content_bytes) for content_bytes in runnerups.values()), default=0)
    sizes["largest_runnerup_gzip"] = max((gzipped(content_bytes) for content_bytes in runnerups.values()), default=0)
    for name, content_bytes in sorted(runnerups.items()):
        if len(content_bytes) > LIMITS["shard"]:
            problems.append(f"runner-up file {name} is {len(content_bytes) / 1024:.1f} KB (limit {LIMITS['shard'] // 1024} KB)")
        zipped = gzipped(content_bytes)
        if zipped > LIMITS["shard_gzip"]:
            problems.append(f"runner-up file {name} is {zipped / 1024:.1f} KB gzip (limit {LIMITS['shard_gzip'] // 1024} KB)")
    # the list of the pictures of the items, which the page fetches when it draws an answer of the optimizer
    icons = files.get(f"data/{data.ICONS_NAME}")
    sizes["icons"] = len(icons) if icons is not None else 0
    sizes["icons_gzip"] = gzipped(icons) if icons is not None else 0
    if icons is not None and len(icons) > LIMITS["icons"]:
        problems.append(f"the list of icons is {len(icons) / 1024:.1f} KB (limit {LIMITS['icons'] // 1024} KB)")
    if icons is not None and sizes["icons_gzip"] > LIMITS["icons_gzip"]:
        problems.append(f"the list of icons is {sizes['icons_gzip'] / 1024:.1f} KB gzip (limit {LIMITS['icons_gzip'] // 1024} KB)")
    # the list of the new items, fetched only by a visitor who has the spoiler filter on
    spoilers = files.get(f"data/{newitems.SPOILERS_NAME}")
    sizes["spoilers"] = len(spoilers) if spoilers is not None else 0
    sizes["spoilers_gzip"] = gzipped(spoilers) if spoilers is not None else 0
    if spoilers is not None and len(spoilers) > LIMITS["spoilers"]:
        problems.append(f"the list of new items is {len(spoilers) / 1024:.1f} KB (limit {LIMITS['spoilers'] // 1024} KB)")
    if spoilers is not None and sizes["spoilers_gzip"] > LIMITS["spoilers_gzip"]:
        problems.append(f"the list of new items is {sizes['spoilers_gzip'] / 1024:.1f} KB gzip (limit {LIMITS['spoilers_gzip'] // 1024} KB)")
    # the table of the trio finder, fetched when the finder or the section "What this trio can do" of a trio page is opened
    table = files.get(finder.FILE)
    sizes["finder_table"] = len(table) if table is not None else 0
    sizes["finder_table_gzip"] = gzipped(table) if table is not None else 0
    if table is not None and len(table) > LIMITS["finder_table"]:
        problems.append(f"the table of the trio finder is {len(table) / 1024:.1f} KB (limit {LIMITS['finder_table'] // 1024} KB)")
    if table is not None and sizes["finder_table_gzip"] > LIMITS["finder_table_gzip"]:
        problems.append(f"the table of the trio finder is {sizes['finder_table_gzip'] / 1024:.1f} KB gzip (limit {LIMITS['finder_table_gzip'] // 1024} KB)")
    # the presets of the control that says what a kit should be good at, fetched when the control is drawn
    preset_file = files.get(f"data/{presets.PRESETS_NAME}")
    sizes["presets"] = len(preset_file) if preset_file is not None else 0
    sizes["presets_gzip"] = gzipped(preset_file) if preset_file is not None else 0
    if preset_file is not None and len(preset_file) > LIMITS["presets"]:
        problems.append(f"the file of the presets is {len(preset_file) / 1024:.1f} KB (limit {LIMITS['presets'] // 1024} KB)")
    if preset_file is not None and sizes["presets_gzip"] > LIMITS["presets_gzip"]:
        problems.append(f"the file of the presets is {sizes['presets_gzip'] / 1024:.1f} KB gzip (limit {LIMITS['presets_gzip'] // 1024} KB)")
    # the files of the section Effects to exalt (the page fetches both once it has shown, when the browser is idle, and not in the first load): their size is the weight of the section
    shared = {name: content_bytes for name, content_bytes in files.items() if _EFFECTS_FILE.fullmatch(name)}
    exalts = {name: content_bytes for name, content_bytes in files.items() if _EXALT_FILE.fullmatch(name)}
    sizes["effects"] = max((len(content_bytes) for content_bytes in shared.values()), default=0)
    sizes["effects_gzip"] = max((gzipped(content_bytes) for content_bytes in shared.values()), default=0)
    sizes["largest_exalt"] = max((len(content_bytes) for content_bytes in exalts.values()), default=0)
    sizes["largest_exalt_gzip"] = max((gzipped(content_bytes) for content_bytes in exalts.values()), default=0)
    sizes["exalt_files"] = len(exalts)
    for name, content_bytes in sorted(shared.items()):
        if len(content_bytes) > LIMITS["effects"]:
            problems.append(f"effects file {name} is {len(content_bytes) / 1024:.1f} KB (limit {LIMITS['effects'] // 1024} KB)")
        if gzipped(content_bytes) > LIMITS["effects_gzip"]:
            problems.append(f"effects file {name} is {gzipped(content_bytes) / 1024:.1f} KB gzip (limit {LIMITS['effects_gzip'] // 1024} KB)")
    for name, content_bytes in sorted(exalts.items()):
        if gzipped(content_bytes) > LIMITS["exalt_gzip"]:
            problems.append(f"exalt file {name} is {gzipped(content_bytes) / 1024:.1f} KB gzip (limit {LIMITS['exalt_gzip'] // 1024} KB)")
    if exalts and not shared:
        problems.append("the exalt files of the trios have no effects file to go with them")
    # the file of the section Pet gear of each trio that has a pet class: fetched when the section is opened
    pets = {name: content_bytes for name, content_bytes in files.items() if _PETS_FILE.fullmatch(name)}
    sizes["pets_files"] = len(pets)
    sizes["largest_pets"] = max((len(content_bytes) for content_bytes in pets.values()), default=0)
    sizes["largest_pets_gzip"] = max((gzipped(content_bytes) for content_bytes in pets.values()), default=0)
    for name, content_bytes in sorted(pets.items()):
        if len(content_bytes) > LIMITS["pets"]:
            problems.append(f"pet gear file {name} is {len(content_bytes) / 1024:.1f} KB (limit {LIMITS['pets'] // 1024} KB)")
        if gzipped(content_bytes) > LIMITS["pets_gzip"]:
            problems.append(f"pet gear file {name} is {gzipped(content_bytes) / 1024:.1f} KB gzip (limit {LIMITS['pets_gzip'] // 1024} KB)")
    sizes["item_pages"] = len(item_pages)
    sizes["largest_item"] = sizes["largest_item_gzip"] = 0
    for page in item_pages:
        html = files[page]
        zipped = gzipped(html)
        sizes["largest_item"] = max(sizes["largest_item"], len(html))
        sizes["largest_item_gzip"] = max(sizes["largest_item_gzip"], zipped)
        if len(html) > LIMITS["item_html"]:
            problems.append(f"item page {page} is {len(html) / 1024:.1f} KB (limit {LIMITS['item_html'] // 1024} KB)")
        if zipped > LIMITS["item_html_gzip"]:
            problems.append(f"item page {page} is {zipped / 1024:.1f} KB gzip (limit {LIMITS['item_html_gzip'] // 1024} KB)")
        text = html.decode("utf-8", errors="replace")
        wanted = {"/" + name for name in first_load_assets[page]}
        named = set(_ASSET_REFERENCE.findall(_LAZY_PICTURE.sub("", text)))
        if named - wanted:
            problems.append(f"item page {page} loads {', '.join(sorted(named - wanted))}, which is not part of the first load every page has")
        if wanted - named:
            problems.append(f"item page {page} does not load {', '.join(sorted(wanted - named))}, which every page does")
        scripts = len(re.findall(r"<script\b", text))
        if scripts != 2:
            problems.append(f"item page {page} has {scripts} scripts (the boot script and the page script, 2)")
    sizes["list_pages"] = len(list_pages)
    sizes["largest_list"] = sizes["largest_list_gzip"] = 0
    for page in list_pages:
        html = files[page]
        zipped = gzipped(html)
        sizes["largest_list"] = max(sizes["largest_list"], len(html))
        sizes["largest_list_gzip"] = max(sizes["largest_list_gzip"], zipped)
        if len(html) > LIMITS["items_html"]:
            problems.append(f"page {page} is {len(html) / 1024:.1f} KB (limit {LIMITS['items_html'] // 1024} KB)")
        if zipped > LIMITS["items_html_gzip"]:
            problems.append(f"page {page} is {zipped / 1024:.1f} KB gzip (limit {LIMITS['items_html_gzip'] // 1024} KB)")
        text = html.decode("utf-8", errors="replace")
        wanted = {"/" + name for name in first_load_assets[page]}
        named = set(_ASSET_REFERENCE.findall(_LAZY_PICTURE.sub("", text)))
        if named - wanted:
            problems.append(f"page {page} loads {', '.join(sorted(named - wanted))}, which is not part of the first load every page has")
        if wanted - named:
            problems.append(f"page {page} does not load {', '.join(sorted(wanted - named))}, which every page does")
        scripts = len(re.findall(r"<script\b", text))
        if scripts != 2:
            problems.append(f"page {page} has {scripts} scripts (the boot script and the page script, 2)")
    # the index of the search, which the page fetches the first time the search box is used
    index = files.get(f"data/{search.SEARCH_NAME}")
    sizes["search_index"] = len(index) if index is not None else 0
    sizes["search_index_gzip"] = gzipped(index) if index is not None else 0
    if index is not None and len(index) > LIMITS["search_index"]:
        problems.append(f"the index of the search is {len(index) / 1024:.1f} KB (limit {LIMITS['search_index'] // 1024} KB)")
    if index is not None and sizes["search_index_gzip"] > LIMITS["search_index_gzip"]:
        problems.append(f"the index of the search is {sizes['search_index_gzip'] / 1024:.1f} KB gzip (limit {LIMITS['search_index_gzip'] // 1024} KB)")
    sizes["zone_pages"] = len(zone_pages)
    sizes["largest_zone"] = sizes["largest_zone_gzip"] = sizes["zones_html"] = sizes["zones_html_gzip"] = 0
    for page, label in [(page, "zone") for page in zone_pages] + ([(zones_page, "zones")] if zones_page is not None else []):
        html = files[page]
        zipped = gzipped(html)
        what = "zone page" if label == "zone" else "index of the zones"
        if label == "zone":
            sizes["largest_zone"], sizes["largest_zone_gzip"] = max(sizes["largest_zone"], len(html)), max(sizes["largest_zone_gzip"], zipped)
        else:
            sizes["zones_html"], sizes["zones_html_gzip"] = len(html), zipped
        if len(html) > LIMITS[f"{label}_html"]:
            problems.append(f"{what} {page} is {len(html) / 1024:.1f} KB (limit {LIMITS[f'{label}_html'] // 1024} KB)")
        if zipped > LIMITS[f"{label}_html_gzip"]:
            problems.append(f"{what} {page} is {zipped / 1024:.1f} KB gzip (limit {LIMITS[f'{label}_html_gzip'] // 1024} KB)")
        text = html.decode("utf-8", errors="replace")
        wanted = {"/" + name for name in first_load_assets[page]}
        named = set(_ASSET_REFERENCE.findall(_LAZY_PICTURE.sub("", text)))
        if named - wanted:
            problems.append(f"{what} {page} loads {', '.join(sorted(named - wanted))}, which is not part of the first load every page has")
        if wanted - named:
            problems.append(f"{what} {page} does not load {', '.join(sorted(wanted - named))}, which every page does")
        scripts = len(re.findall(r"<script\b", text))
        if scripts != 2:
            problems.append(f"{what} {page} has {scripts} scripts (the boot script and the page script, 2)")
    # the files of the published best kits: one for each item some kit names (fetched when the detail of the item page is opened), one for each trio (fetched when a zone page is told which trio is the visitor's)
    for pattern, key, what in ((_ITEM_USE_FILE, "item_use", "the kits of an item"), (_MARKS_FILE, "marks", "the items of a trio's kits")):
        found = {name: content_bytes for name, content_bytes in files.items() if pattern.fullmatch(name)}
        sizes[f"largest_{key}"] = max((len(content_bytes) for content_bytes in found.values()), default=0)
        sizes[f"largest_{key}_gzip"] = max((gzipped(content_bytes) for content_bytes in found.values()), default=0)
        sizes[f"{key}_files"] = len(found)
        for name, content_bytes in sorted(found.items()):
            if len(content_bytes) > LIMITS[key]:
                problems.append(f"the file of {what} {name} is {len(content_bytes) / 1024:.1f} KB (limit {LIMITS[key] // 1024} KB)")
            if gzipped(content_bytes) > LIMITS[f"{key}_gzip"]:
                problems.append(f"the file of {what} {name} is {gzipped(content_bytes) / 1024:.1f} KB gzip (limit {LIMITS[f'{key}_gzip'] // 1024} KB)")
    for label, page in (entry_pages or {}).items():
        what = ENTRY_PAGE_NAMES[label]
        html = files[page]
        loaded = first_load_assets[page]
        html_gz = gzipped(html)
        css_gz = sum(gzipped(files[a]) for a in loaded if a.endswith(".css"))
        js_gz = sum(gzipped(files[a]) for a in loaded if a.endswith(".js"))
        js_raw = sum(len(files[a]) for a in loaded if a.endswith(".js"))
        sizes[f"{label}_html"], sizes[f"{label}_html_gzip"] = len(html), html_gz
        sizes[f"{label}_first_load_gzip"] = html_gz + css_gz + js_gz
        if len(html) > LIMITS[f"{label}_html"]:
            problems.append(f"{what} {page} is {len(html) / 1024:.1f} KB (limit {LIMITS[f'{label}_html'] // 1024} KB)")
        if html_gz > LIMITS[f"{label}_html_gzip"]:
            problems.append(f"{what} {page} is {html_gz / 1024:.1f} KB gzip (limit {LIMITS[f'{label}_html_gzip'] // 1024} KB)")
        if js_raw > LIMITS["first_load_js"]:
            problems.append(f"first-load JS of {page} is {js_raw / 1024:.1f} KB raw (limit {LIMITS['first_load_js'] // 1024} KB)")
        if js_gz > LIMITS["first_load_js_gzip"]:
            problems.append(f"first-load JS of {page} is {js_gz / 1024:.1f} KB gzip (limit {LIMITS['first_load_js_gzip'] // 1024} KB)")
        if html_gz + css_gz + js_gz > LIMITS["first_load_gzip"]:
            problems.append(f"first load of {page} is {(html_gz + css_gz + js_gz) / 1024:.1f} KB gzip (limit {LIMITS['first_load_gzip'] // 1024} KB)")
        text = html.decode("utf-8", errors="replace")
        wanted = {"/" + name for name in loaded}
        named = set(_ASSET_REFERENCE.findall(_LAZY_PICTURE.sub("", text)))
        if named - wanted:
            problems.append(f"{what} {page} loads {', '.join(sorted(named - wanted))}, which is not part of its first load")
        if wanted - named:
            problems.append(f"{what} {page} does not load {', '.join(sorted(wanted - named))}, which its first load is made of")
        scripts = len(re.findall(r"<script\b", text))
        if scripts != 2:
            problems.append(f"{what} {page} has {scripts} scripts (the boot script and its own page script, 2)")
        if label in NO_BEACON:
            beacon = next((marker for marker in BEACON_MARKERS if marker in text.lower()), None)
            if beacon is not None:
                problems.append(f"{what} {page} carries an analytics beacon ({beacon}): it does not run the page script, which is what adds the counter")
            policy = _policy_problem(text)
            if policy is not None:
                problems.append(f"{what} {page} {policy}")
    picture_sizes: dict[str, int] = {}
    for name, content_bytes in files.items():
        if name.startswith("assets/") and name.endswith(".png"):
            asset = _ART_FILE_HASH.sub("", name[len("assets/") : -len(".png")])  # (the asset's name: the file's, without the hash esbuild adds)
            picture_sizes[asset] = picture_sizes.get(asset, 0) + len(content_bytes)
    sizes["art"], sizes["season_art"] = art.art_bytes(picture_sizes)
    if sizes["art"] > LIMITS["art"]:
        problems.append(f"the art is {sizes['art'] / 1024:.1f} KB in all (limit {LIMITS['art'] // 1024} KB)")
    # the pictures of the cards: each a PNG of the size every card has and under its own budget, and all of them under theirs
    social = {name: content_bytes for name, content_bytes in files.items() if name.startswith(f"{SOCIAL_DIR}/")}
    sizes["social_images"] = len(social)
    sizes["social"] = sum(len(content_bytes) for content_bytes in social.values())
    sizes["largest_social"] = max((len(content_bytes) for content_bytes in social.values()), default=0)
    for name, content_bytes in sorted(social.items()):
        if _SOCIAL_FILE.fullmatch(name) is None:
            problems.append(f"{name} is in the folder of the pictures of the cards and is the picture of no page")
        elif len(content_bytes) > LIMITS["social_image"]:
            problems.append(f"the picture {name} is {len(content_bytes) / 1024:.1f} KB (limit {LIMITS['social_image'] // 1024} KB)")
        elif content_bytes[:8] != cards.PNG_SIGNATURE or struct.unpack(">II", content_bytes[16:24]) != (cards.CARD_WIDTH, cards.CARD_HEIGHT):
            problems.append(f"the picture {name} is not a PNG of {cards.CARD_WIDTH} by {cards.CARD_HEIGHT} pixels")
    if sizes["social"] > LIMITS["social_total"]:
        problems.append(f"the pictures of the cards are {sizes['social'] / 1024 / 1024:.1f} MB in all (limit {LIMITS['social_total'] // 1024 // 1024} MB)")
    if sizes["season_art"] > LIMITS["season_art"]:
        problems.append(f"the festive art is {sizes['season_art'] / 1024:.1f} KB in all (limit {LIMITS['season_art'] // 1024} KB)")
    sizes["files"] = len(files)
    if len(files) > LIMITS["files"]:
        problems.append(f"the site has {len(files):,} files (limit {LIMITS['files']:,})")
    # the data files the optimizer's worker fetches for a visitor's own gear: the item table of the site, and the bundle of each trio
    sizes["engine_items"] = sizes["engine_items_gzip"] = sizes["engine_bundle"] = 0
    for name, content_bytes in sorted(files.items()):
        found = _ENGINE_DATA_NAME.fullmatch(name)
        if found is None:
            continue
        zipped = gzipped(content_bytes)
        if name.startswith(f"{ENGINE_DATA_DIR}/items-"):
            sizes["engine_items"], sizes["engine_items_gzip"] = len(content_bytes), zipped
            if len(content_bytes) > LIMITS["engine_items"]:
                problems.append(f"the item table {name} is {len(content_bytes) / 1024 / 1024:.2f} MB (limit {LIMITS['engine_items'] // 1024 // 1024} MB)")
            if zipped > LIMITS["engine_items_gzip"]:
                problems.append(f"the item table {name} is {zipped / 1024:.1f} KB gzip (limit {LIMITS['engine_items_gzip'] // 1024} KB gzip)")
        else:
            sizes["engine_bundle"] = max(sizes["engine_bundle"], len(content_bytes))
            if len(content_bytes) > LIMITS["engine_bundle"]:
                problems.append(f"the bundle {name} is {len(content_bytes) / 1024:.1f} KB (limit {LIMITS['engine_bundle'] // 1024} KB)")
    manifest_sizes, manifest_problems = _manifest_sizes(files)
    sizes.update(manifest_sizes)
    problems.extend(manifest_problems)
    if problems:
        raise BudgetError("over budget: " + "; ".join(problems))
    return sizes


#: the pages of the site that no trio and no item has, as the files they are written to
FIXED_PAGES = (
    "index.html", "404.html", "about/index.html", "changelog/index.html", "glossary/index.html", "rules/index.html", "sources/index.html", "search/index.html", "items/index.html", "zones/index.html", finder.PAGE
)  # fmt: skip
#: stands for the digest in the name of an engine data file (``items-<hash>.json``), which is known only once the file is made
HASH_PLACEHOLDER = "<hash>"
_ITEM_KEY = re.compile(data.KEY_PATTERN)  # the one pattern of an item key: the reader of the results takes these and no others
_ZONE_SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")  # the address of a zone: the output of :func:`trioforge.site.slugs.zone_slug`, which is never empty and never starts or ends with a hyphen
#: the evidence levels of the item table whose items get a page of their own: the others (disputed and hidden) have none, and nothing links to them
ITEM_PAGE_LEVELS = ("strict", "wiki")
#: the slots of the places of a kit, which an item must list to be a wearable (equal to ``trioforge.precompute.grid.WEARABLE_SLOTS``; a test says so)
WEARABLE_SLOTS = frozenset(data.SLOT_INSTANCES)


def _record_key(record: Mapping[str, Any]) -> Any:
    """The item key of a record of the item table: its ``key``, else ``w`` and the number of its wiki page."""
    return record["key"] if record.get("key") is not None else f"w{record['id']}"


def read_catalog(table: Mapping[str, Any], catalog: Path) -> dict[str, Mapping[str, Any]]:
    """The items of the catalog the results were made from, by key, once the catalog is known to be that one: the table's fingerprint (``inputs``) is made of the SHA-256 of that file and of the
    levels of the items (:func:`trioforge.export.browser.inputs_fingerprint`), and a catalog that does not give the table's own, or that is not there, is a :class:`BuildError`: a build that
    went on without it would drop every picture of an armor and of an instrument, and every place a donor of the effects to exalt comes from, with only a warning. (The one way to build without it is
    to say so: ``--no-item-catalog``, which a release does not use.) It is read once, for the pictures (:func:`icon_extras`) and for the donors (:func:`donor_sources`)."""
    from trioforge.export import browser  # (here and not at the top: the exporter pulls in the solver, which importing this module for a stylesheet or a list of files must not need)

    try:
        raw = catalog.read_bytes()
    except OSError as error:
        raise BuildError(f"the catalog {catalog.name} cannot be read ({error.strerror or error}); the pictures of the armor and the instruments are made from it (or build with --no-item-catalog)") from None
    if browser.inputs_fingerprint(hashlib.sha256(raw).hexdigest(), table) != table.get("inputs"):
        raise BuildError(
            f"the catalog {catalog.name} is not the one the results were made from (the fingerprint of the item table says another): give the catalog of the precompute that made them "
            "(--catalog), or build without the pictures of the armor and the instruments (--no-item-catalog), which a release does not"
        )
    try:
        return {item["key"]: item for item in json.loads(raw)["items"]}
    except (ValueError, KeyError, TypeError):
        raise BuildError(f"the catalog {catalog.name} is not a catalog (a list of items, each with its key)") from None


def icon_extras(table: Mapping[str, Any], listed: Mapping[str, Mapping[str, Any]], name: str = "the catalog") -> dict[str, dict[str, Any]]:
    """What the catalog (:func:`read_catalog`) says of each item of the item table that the item table does not: its ``categories`` and its ``instrument_mods``, which the rule of the pictures reads
    (:func:`trioforge.site.itemicon.icon_name`; the table's records have no categories). Returns the extras by item key; ``name`` is what an error calls the catalog."""
    extras: dict[str, dict[str, Any]] = {}
    for record in table["items"]:
        key = _record_key(record)
        if key not in listed:
            raise BuildError(f"{name} has no item {key}, which the item table (made from it) has")
        extras[key] = {"categories": listed[key].get("categories"), "instrument_mods": listed[key].get("instrument_mods")}
    return extras


def drop_mobs(table: Mapping[str, Any], listed: Mapping[str, Mapping[str, Any]]) -> dict[str, dict[str, list[str]]]:
    """The creatures that drop each item of the item table, by item key and zone, as the catalog (:func:`read_catalog`) lists them: what the page of an item says after a zone (the table keeps no creature for
    it, and the pages are made from the catalog: :func:`trioforge.precompute.shards.drop_zones` joins the entries of a zone). Only a zone that has a creature, and an item that has one, are in it."""
    from trioforge.precompute import shards  # (here and not at the top, for the reason read_catalog gives)

    found: dict[str, dict[str, list[str]]] = {}
    for record in table["items"]:
        key = _record_key(record)
        zones = {zone: mobs for zone, mobs in shards.drop_zones(listed[key].get("sources", {}).get("drops", ())) if zone and mobs}
        if zones:
            found[key] = zones
    return found


def no_upgrade_sources(table: Mapping[str, Any], listed: Mapping[str, Mapping[str, Any]]) -> dict[str, str]:
    """Who says that an item cannot be upgraded, by item key, as the catalog records it (``no_upgrade_source``: ``eqlegendstools``, ``wiki`` or ``hand-list``): what the page of such an item says after its sentence. Only an item of the
    item table that has one is in it."""
    found: dict[str, str] = {}
    for record in table["items"]:
        key = _record_key(record)
        source = listed[key].get("no_upgrade_source")
        if source is not None:
            found[key] = source
    return found


def load_icon_extras(table: Mapping[str, Any], catalog: Path) -> dict[str, dict[str, Any]]:
    """The extras of the pictures (:func:`icon_extras`) from the catalog the results were made from (:func:`read_catalog`, which is a :class:`BuildError` for a catalog that is not that one)."""
    return icon_extras(table, read_catalog(table, catalog), f"the catalog {catalog.name}")


#: the kinds of source (``precompute.shards.source_texts``) that the word of a donor's lines names, by its access cost (``effects/donors.py: access_cost``: 1 vendor, 2 quest or recipe, 3 drop, 4 drop in a raid
#: zone; the cheapest route the item has, which is not always the one the Source column shows: a drop in a live zone comes first there): a test holds this equal to that function. A donor whose cost is none
#: of these (no known source) is left in the Source column's own order.
WORD_KINDS: dict[int, tuple[str, ...]] = {1: ("vendor",), 2: ("quest", "craft"), 3: ("drop",), 4: ("drop",)}


def donor_sources(donors: Iterable[str], listed: Mapping[str, Mapping[str, Any]], access: Mapping[str, int] | None = None) -> dict[str, list[Any]]:
    """Where each donor of the effects to exalt comes from, in the words of the Source column of a kit row: every source of the catalog item, each worded by
    :func:`trioforge.precompute.shards.source_texts` (the one function that words the column, so that the same item is worded the same everywhere), for each of ``donors`` that has one; a donor with no
    known source is left out, and says nothing more than it did.

    The order is the kind of source that the word of the donor's lines names first (``access``: the cost of each donor, which is what the word says; :data:`WORD_KINDS`), so that "Quest or crafted" is
    followed by a quest or a recipe and "Drop" by a drop, then the others, each kind in the Source column's order. At most ``data.DONOR_SOURCES_MOST`` are kept, and the text the Source column
    says for the item is always one of them (it takes the last place if it did not fit); after them comes the count of the sources that are not in the list, when there are any. The catalog item that has no
    source in the form the catalog gives is a :class:`BuildError` that names it."""
    from trioforge.precompute import shards  # (here and not at the top, for the reason read_catalog gives)

    found: dict[str, list[Any]] = {}
    for key in donors:
        item = listed.get(key)
        if item is None:
            raise BuildError(f"the catalog has no item {key}, a donor of the effects to exalt")
        try:
            sources = shards.source_texts(item)
        except (KeyError, TypeError, IndexError, AttributeError) as error:
            raise BuildError(f"the catalog item {key} has no source in the form of the catalog ({type(error).__name__}): is it the catalog the results were made from?") from None
        if not sources:
            continue
        summary = sources[0][1]  # (the text of the Source column)
        named = WORD_KINDS.get(access.get(key, 0)) if access else None
        if named:
            sources = [one for one in sources if one[0] in named] + [one for one in sources if one[0] not in named]
        texts = [text for _, text in sources]
        kept = texts[: data.DONOR_SOURCES_MOST]
        if summary not in kept:
            kept[-1] = summary
        found[key] = kept + ([len(texts) - len(kept)] if len(texts) > len(kept) else [])
    return found


def earlier_source_columns(donors: Iterable[str], listed: Mapping[str, Mapping[str, Any]]) -> dict[str, str]:
    """The Source column of each of ``donors`` as the releases before the rule of who drops an item (:func:`trioforge.precompute.shards.zone_mobs`) wrote it from the catalog: the zone and the first creature
    of each entry (:func:`trioforge.precompute.shards.source_summary_of_earlier_releases`). The results of those releases, up to that of 2026-11-24, still say it. This and what uses it go when the next
    data release is published."""
    from trioforge.precompute import shards  # (here and not at the top, for the reason read_catalog gives)

    return {key: shards.source_summary_of_earlier_releases(listed[key]) for key in donors if key in listed}


def check_source_column(donor_texts: Mapping[str, list[Any]], items: Iterable[Any], donors: Collection[str], earlier: Mapping[str, str] | None = None) -> None:
    """Hold the texts of the donors to the Source column the shards show: every donor of ``donors`` that also appears among ``items`` (the items of the shards and runner-up tables, each with its ``key`` and
    its ``source``, the Source column's text) with a text there must have that text among its own texts under the present rule (``donor_texts``: the donor's sources, each in the words of the column, as
    :func:`donor_sources` makes them, which is how the check always worked; a donor that has none is a miss as well), or the text the releases before the rule of who drops an item gave for the donor from the same
    catalog (``earlier``: its summary under the earlier wording, :func:`earlier_source_columns`, so that the results of those releases still build), or it is a :class:`BuildError` that names the item. The
    column and the texts are made from one catalog by one function, so a miss means the shards and the catalog are of two runs. What passes is a text of the donor's own under one of those two wordings and
    nothing else: not another creature of a zone, and not another bracket of a vendor or a quest."""
    wanted = set(donors)
    for item in items:
        if not item.source or item.key not in wanted:
            continue
        texts = [one for one in donor_texts.get(item.key, []) if isinstance(one, str)]
        if item.source not in texts and item.source != (earlier or {}).get(item.key):
            raise BuildError(
                f"the Source column of {item.key} in the shards says {item.source!r}, which is not among the sources the catalog gives that donor of the effects to exalt ({texts or 'none'}): the shards and the catalog are of two runs"
            )


def item_icons(table: Mapping[str, Any], extras: Mapping[str, Mapping[str, Any]]) -> data.ItemIcons:
    """The pictures of what each item of the item table is, by key (:func:`trioforge.site.art.own_icon`: the rule, from the record and what the catalog adds) and the picture of each place of a kit for a
    filled row (:func:`trioforge.site.art.fallback_icon`: a worn place's own, the pouch for the main hand, the off hand and the range, none for an any row) and the picture each item has by its places
    (:func:`trioforge.site.art.item_picture`: what an any row draws): all that a row of the kit and the data files say, from the one place (a row needs the item's picture and its place,
    :func:`trioforge.site.art.row_icon`, and nothing more)."""
    own: dict[str, str] = {}
    by_places: dict[str, str] = {}
    for record in table["items"]:
        key = _record_key(record)
        icon = art.own_icon({**record, **extras.get(key, {})})
        if icon is not None:
            own[key] = icon
        picture = art.item_picture(icon, record.get("slots") or ())  # (what an any row draws and the data files say: the pouch only for an item that fits a held place)
        if picture is not None:
            by_places[key] = picture
    return data.ItemIcons(own, tuple(art.fallback_icon(group) for group in data.SLOT_INSTANCES), by_places)


def check_icons(icons: data.ItemIcons) -> None:
    """Every icon name the build writes is a name the browser reads (:data:`trioforge.site.data.ICON_NAME`), and a data file can name 62 of them: a :class:`BuildError` says so, not a traceback and not a
    file that no page could read."""
    try:
        names = icons.names()
        data.check_icon_names(sorted(names))
        data.icon_table(sorted(names))
    except ValueError as error:
        raise BuildError(str(error)) from None


def check_armor_pictures(table: Mapping[str, Any], icons: data.ItemIcons) -> None:
    """A build made from the catalog has pictures of armor: the table has pieces of armor, and the catalog's fashion categories gave some of them the picture of their material. None at all is the
    wrong catalog or a catalog without categories, and the build stops rather than publish pages that have lost them."""
    armor = {f"icon-{stem}-{material}" for stem in itemicon.ARMOR_PARTS.values() for material in itemicon.MATERIALS.values()}
    wearers = [r for r in table["items"] if len(r["slots"]) == 1 and r["slots"][0] in itemicon.ARMOR_PARTS and not r.get("weapon")]
    if wearers and not armor & set(icons.of_item.values()):
        raise BuildError(f"the catalog gave no picture to any of the {len(wearers)} pieces of armor of the item table (is it the catalog with the fashion categories?); build with --no-item-catalog to leave them out")


def item_page_keys(table: Mapping[str, Any]) -> list[str]:
    """The keys of the items that get a page, sorted: every wearable (it lists a slot of a place of a kit) whose evidence level in ``table``, the item table of the results (its
    ``items``; the release's own levels, and never a private flag), is ``strict`` or ``wiki``. A disputed or a hidden item gets none. The list feeds :func:`site_files` (``item_pages``),
    so the files of a site are counted exactly. A key of a page that is not an item key (:data:`_ITEM_KEY`, the reader's own pattern, which is also one segment of an address) is a
    :class:`BuildError`, and so is a key that two records of the table have, whatever their levels and slots: the page of a key is built from the record that a lookup by the key keeps, so
    a twin that gets no page of its own (a hidden, a disputed or a non-wearable record) would still decide it."""
    keys: list[str] = []
    every: Counter[str] = Counter()
    for record in table["items"]:
        key = _record_key(record)
        if isinstance(key, str):
            every[key] += 1
        if record["evidence"]["level"] not in ITEM_PAGE_LEVELS or not WEARABLE_SLOTS & set(record["slots"]):
            continue
        if not isinstance(key, str) or _ITEM_KEY.fullmatch(key) is None:
            raise BuildError(f"{key!r} is not an item key (small letters, digits and hyphens)")
        keys.append(key)
    twice = sorted(key for key, count in every.items() if count > 1)
    if twice:
        raise BuildError(f"the item {twice[0]} twice in the item table")
    return sorted(keys)


@dataclass(frozen=True)
class TrioFiles:
    """What the list of the files of a site needs to know of a trio: its code, the ``roles`` it is offered (a runner-up file for each), its tier
    ``scope`` (``tiers``, ascending: the tiers its run was given) and the character ``levels`` it has a bundle for.

    The tiers are an input so that a layout that made a file of a tier would show up in the list; today they change no count, since a tier is a
    row in the files of a trio and not a file of its own."""

    slug: str
    roles: tuple[str, ...]
    tiers: tuple[int, ...]
    levels: tuple[int, ...] = (50,)
    exalt: bool = False  # whether the trio has the file of the effects layer (``data/<trio>/exalt.json``, which makes the section Effects to exalt of its page)
    pets: bool | None = None  # whether the trio has the file of the section Pet gear (``data/<trio>/pets.json``): None, as every build has it, for a trio with a class that has a pet (:func:`trioforge.pets.has_pet`)

    def has_pets(self) -> bool:
        """Whether the trio has a Pet gear file: what ``pets`` says, else whether one of its classes has a pet."""
        return self.pets if self.pets is not None else pets_module.has_pet(self.slug)

    def check(self) -> None:
        """Refuse a trio that no build could have: the code, each role once, an ascending scope of real tiers, each level once."""
        if not isinstance(self.slug, str) or not _TRIO_SLUG.fullmatch(self.slug):
            raise BuildError(f"{self.slug!r} is not the code of a trio (three groups of three small letters, such as pal-mnk-ber)")
        if not self.roles:
            raise BuildError(f"the trio {self.slug} has no role: it would have no runner-up file")
        for role in self.roles:
            if role not in data.ROLES:
                raise BuildError(f"the trio {self.slug} lists {role!r}, which is not a role ({', '.join(data.ROLES)})")
            if self.roles.count(role) > 1:
                raise BuildError(f"the trio {self.slug} lists the role {role} twice")
        if not self.tiers:
            raise BuildError(f"the trio {self.slug} has no tier in its scope")
        for tier in self.tiers:
            if isinstance(tier, bool) or not isinstance(tier, int) or not 0 <= tier <= data.MAX_TIER:
                raise BuildError(f"the trio {self.slug} lists {tier!r} in its scope, which is not a tier (0 to {data.MAX_TIER})")
        if list(self.tiers) != sorted(set(self.tiers)):
            raise BuildError(f"the scope of the trio {self.slug} must list its tiers in ascending order, each once")
        if not self.levels:
            raise BuildError(f"the trio {self.slug} has no level: it would have no bundle")
        for level in self.levels:
            if isinstance(level, bool) or not isinstance(level, int) or not 1 <= level <= MANIFEST_MAX_LEVEL:
                raise BuildError(f"the trio {self.slug} lists {level!r} as a level, which is not a level (1 to {MANIFEST_MAX_LEVEL})")
            if self.levels.count(level) > 1:
                raise BuildError(f"the trio {self.slug} lists the level {level} twice")

    def files(self) -> list[str]:
        """The files of the site that are this trio's: its page, the picture of its card, the four shards, a runner-up file for each role, the seals, the manifest of the
        trio and a bundle for each level (named with :data:`HASH_PLACEHOLDER`)."""
        self.check()
        names = [f"trio/{self.slug}/index.html", social_name(self.slug)]
        names += [f"data/{self.slug}/{evidence}-{buffs}.json" for evidence in data.EVIDENCE for buffs in data.BUFFS]
        names += [f"data/{self.slug}/runnerups/{role}.json" for role in self.roles]
        names += [f"data/{self.slug}/robust.json", f"data/{self.slug}/{reverse.MARKS_NAME}", trio_manifest_name(self.slug)]
        if self.exalt:
            names.append(f"data/{self.slug}/{data.EXALT_NAME}")
        if self.has_pets():
            names.append(petgear.file_name(self.slug))
        names += [f"{ENGINE_DATA_DIR}/{self.slug}-l{level}-{HASH_PLACEHOLDER}.json" for level in self.levels]
        return names


#: how many zone pages a count made before the build allows a site (:func:`zone_pages_allowed`): the zones are the places of the items, which only the catalog says, and the real site has about 160 of them
ZONE_PAGES_MOST = 400


#: the list of the zone pages a build made, in a file of its own under data/: a JSON array of the addresses (:func:`trioforge.site.slugs.zone_slug`), sorted, and nothing else. No page names it and no page script loads it: it is
#: there for code that comes later and wants to link a zone only when the zone has a page
ZONE_PAGES_NAME = "zone-pages.json"


def zone_pages_json(slugs: Iterable[str]) -> bytes:
    """The file :data:`ZONE_PAGES_NAME`: the addresses of the zone pages, each once, sorted, as a JSON array with nothing else in it (``[]`` for a build that has no zone page)."""
    return json.dumps(sorted(set(slugs)), separators=(",", ":")).encode("ascii")


def zone_pages_allowed() -> list[str]:
    """The addresses of the most zone pages a site is allowed (:data:`ZONE_PAGES_MOST`, each a name no zone has: ``zone-000``), for a count of the files that is made before the catalog is read (``release.check_file_count``).
    The count of the files of a build is its own, from the files it wrote, and is held to the same budget."""
    return [f"zone-{number:03d}" for number in range(ZONE_PAGES_MOST)]


def site_files(
    trios: Iterable[TrioFiles],
    *,
    assets: Sequence[str],
    item_pages: Iterable[str] = (),
    item_letters: Iterable[str] = (),
    noindex: bool = False,
    verification: str | None = None,
    proxy: bool = False,
    zone_pages: Iterable[str] = (),
    item_use: Iterable[str] = (),
) -> list[str]:
    """The exact list of the files of a built site, from what the build is given, and not from a smaller build.

    ``trios`` are the trios of the site (:class:`TrioFiles`), ``assets`` the files of the page code (the names under ``assets/`` that
    :func:`bundle_assets` makes: the stylesheet, the scripts, the optimizer's scripts and WebAssembly), ``item_pages`` the keys of the items that
    get a page of their own (``item/<key>/index.html``) and ``noindex`` whether the site is a preview (an indexable one has a sitemap). The fixed
    pages, ``_headers``, ``robots.txt``, the manifest of the optimizer, its item table and the picture of the card of every page that is not a trio's are always there. A name that carries the digest of
    its file (an engine data file) is given with :data:`HASH_PLACEHOLDER` in its place. No name is in the list twice: a trio, an item or an asset
    given twice is a :class:`BuildError`, and so is a trio that no build could have. The number of files is ``len`` of the list, and
    :func:`check_file_budget` holds it to the budget of the site. ``item_letters`` are the letters that have a page in the A to Z list of the items (``items/<letter>/index.html``: one for each letter that an item
    is filed under, :func:`trioforge.site.search.item_groups`); the page of the list itself, the page of the search and the file of the search's index are always there. ``verification`` is the name of the Search Console file of a build that has one (one file more, at the root), and ``proxy`` says that the build has the worker of a service origin (``_worker.js`` and
    ``_routes.json``, two files more at the root). ``zone_pages`` are the addresses of the zone pages (``zone/<slug>/index.html``: :func:`trioforge.site.slugs.zone_slug` of each zone that has one) and ``item_use`` the keys of the
    items that some published best kit names (each has the file of its trios, ``data/item/<key>.json``): what a build makes from the catalog and the kits, which a count made from the trios and the item pages alone cannot know.
    The file of the items each trio's kits name (``data/<trio>/marks.json``) is a file of the trio, and the index of the zones is a fixed page."""
    names = list(FIXED_PAGES)
    names += ["_headers", "robots.txt", MANIFEST_FILE, SOCIAL_DEFAULT]
    if proxy:
        names += [WORKER_FILE, ROUTES_FILE]
    if not noindex:
        names.append("sitemap.xml")
    if verification is not None:
        names.append(check_verification_file(verification))
    if not assets:
        raise BuildError("a site has files of the page code, and no file of the page code is given")
    for asset in assets:
        if not isinstance(asset, str) or not asset.startswith("assets/"):
            raise BuildError(f"{asset!r} is not under assets/, where the files of the page code are")
        if asset.startswith(f"{ENGINE_DATA_DIR}/"):
            raise BuildError(f"{asset} belongs to the data of a trio or to the item table, which the list makes itself")
    names += list(assets)
    names.append(f"{ENGINE_DATA_DIR}/items-{HASH_PLACEHOLDER}.json")
    names.append(f"data/{data.ICONS_NAME}")  # (the pictures of the items of the item table, for the rows the page draws from an answer)
    names.append(f"data/{newitems.SPOILERS_NAME}")  # (the keys of the new items, which the page reads when the visitor has the spoiler filter on)
    names.append(f"data/{search.SEARCH_NAME}")  # (the index of the search: fetched the first time the search box is used)
    names.append(f"data/{ZONE_PAGES_NAME}")  # (the addresses of the zone pages: fetched by no page of this build)
    names.append(finder.FILE)  # (the table of the trio finder: what the classes can do, and the gear numbers of the trios)
    names.append(f"data/{presets.PRESETS_NAME}")  # (the presets of the control that says what a kit should be good at, which the page reads when it draws the control)
    trios = list(trios)
    if any(trio.exalt for trio in trios):
        names.append(f"data/{data.EFFECTS_NAME}")  # (the one file of the effects that the trios with an exalt file share)
    seen_trios: set[str] = set()
    for trio in trios:
        if trio.slug in seen_trios:
            raise BuildError(f"the trio {trio.slug} twice")
        seen_trios.add(trio.slug)
        names += trio.files()
    seen_items: set[str] = set()
    for key in item_pages:
        if not isinstance(key, str) or not _ITEM_KEY.fullmatch(key):
            raise BuildError(f"{key!r} is not an item key (small letters, digits and hyphens)")
        if key in seen_items:
            raise BuildError(f"the item page {key} twice")
        seen_items.add(key)
        names.append(f"item/{key}/index.html")
    seen_letters: set[str] = set()
    for letter in item_letters:
        if not isinstance(letter, str) or not (letter == search.OTHER or re.fullmatch(r"[a-z]", letter)):
            raise BuildError(f"{letter!r} is not a letter of the list of items (a to z, or {search.OTHER})")
        if letter in seen_letters:
            raise BuildError(f"the letter {letter} twice in the list of items")
        seen_letters.add(letter)
        names.append(f"items/{letter}/index.html")
    seen_zones: set[str] = set()
    for slug in zone_pages:
        if not isinstance(slug, str) or not _ZONE_SLUG.fullmatch(slug):
            raise BuildError(f"{slug!r} is not the address of a zone (small letters, digits and hyphens)")
        if slug in seen_zones:
            raise BuildError(f"the zone page {slug} twice")
        seen_zones.add(slug)
        names.append(f"zone/{slug}/index.html")
    seen_use: set[str] = set()
    for key in item_use:
        if not isinstance(key, str) or not _ITEM_KEY.fullmatch(key):
            raise BuildError(f"{key!r} is not an item key (small letters, digits and hyphens)")
        if key in seen_use:
            raise BuildError(f"the file of the kits of {key} twice")
        seen_use.add(key)
        names.append(f"data/{reverse.ITEM_USE_NAME.format(key=key)}")
    listed: set[str] = set()
    for name in names:
        if name in listed:
            raise BuildError(f"{name} is in the list twice")
        listed.add(name)
    return names


def revision_rows(keys: Iterable[str], manifest: content.Manifest, pages: Collection[str], new: Collection[str] = ()) -> list[SimpleNamespace]:
    """The rows of the table of wiki revisions on the sources page, sorted by title: the item ``key``, the wiki page's ``title`` and ``revid``, the ``url`` of that revision and the
    address of the item's own ``page`` (None where the item has no page of its own: its title stays plain text). ``new`` is the key of the row's item when it is a new item (the spoiler filter hides the row), else empty."""
    rows = [
        SimpleNamespace(
            key=key,
            title=manifest.items[key][0],
            revid=manifest.items[key][1],
            url=content.wiki_url(*manifest.items[key]),
            page=view.item_href(key) if key in pages else None,
            new=key if key in new else "",
        )
        for key in keys
    ]
    return sorted(rows, key=lambda row: (row.title.lower(), row.key))


def eqlt_item_rows(keys: Iterable[str], manifest: content.Manifest, pages: Collection[str], new: Collection[str] = ()) -> list[SimpleNamespace]:
    """The rows of the table of items read from EQ Legends Tools on the sources page, sorted by name: the item ``key``, its ``name``, the ``url`` of its page at that site and the
    address of the item's own ``page`` here (None where it has none). ``new`` is as in :func:`revision_rows`."""
    rows = [
        SimpleNamespace(key=key, name=manifest.eqlt[key][0], url=content.eqlt_item_url(manifest.eqlt[key][1]), page=view.item_href(key) if key in pages else None, new=key if key in new else "")
        for key in keys
    ]
    return sorted(rows, key=lambda row: (row.name.lower(), row.key))


def _tiers_text(tiers: Iterable[int]) -> str:
    return ", ".join(f"+{tier}" for tier in tiers) or "none"


def check_scope(slug: str, tiers: Sequence[int], wanted: Sequence[int] | None = None, top: int = rules_module.DEFAULT_TOP_TIER) -> None:
    """Hold a trio to the tiers of a full run of it, or refuse it with a :class:`BuildError` that says both lists and the way out.

    ``tiers`` are the tiers its shards have. A run of any tiers is a full one (the tiers are the scope of the run), so this is where an indexable
    site is kept from a milestone trio with three tiers, or a trio of the grid with no +10: ``wanted`` is the tiers it must have, which are
    :func:`trioforge.scope.default_tiers` of the slug when it is None (a sample says which scope it stands for), for ``top``, the top tier of the world of the build (+11 is in the scope where it is 11). The check of a
    release calls this for each trio of the release."""
    try:
        expected = tier_scope.default_tiers(slug, top) if wanted is None else tuple(sorted(wanted))
    except ValueError as error:
        raise BuildError(f"{slug}: {error}") from None
    if sorted(tiers) != list(expected):  # (the tiers are a set: the order they are listed in does not matter)
        raise BuildError(
            f"{slug}: its shards have the tiers {_tiers_text(tiers)}, but an indexable build needs {_tiers_text(expected)} for this trio "
            "(the tiers of a full run of it): run the precompute with that scope, or build with --noindex for a preview"
        )


def check_default_tier(trio: data.TrioResults, top: int = rules_module.DEFAULT_TOP_TIER) -> None:
    """Hold the default view of a trio to the tier a page of its world opens at (:func:`trioforge.scope.default_tier` of ``top``: the top tier in a world of eleven, +4 in a world of ten), or refuse it with a
    :class:`BuildError`. The page reads its tier from ``defaults.json``, so results whose scope is right but whose file was written for the other tier would serve pages that open at the wrong one. The plan of
    Effects to exalt is made for the tier of ``defaults.json`` and held to it by the reader of ``exalt.json`` (:func:`trioforge.site.data.load_exalt`), so this holds it as well."""
    expected = tier_scope.default_tier(top)
    if trio.defaults.tier != expected:
        raise BuildError(
            f"{trio.meta.slug}: defaults.json is for +{trio.defaults.tier}, but the default view of this world opens at +{expected} (the top tier of its rules is +{top}): "
            "run the precompute again with these rules, or build with --noindex for a preview"
        )


def check_scopes(trios: Iterable[data.TrioResults], scopes: Mapping[str, Sequence[int]] | None = None, top: int = rules_module.DEFAULT_TOP_TIER) -> None:
    """:func:`check_scope` for each trio of the results; ``scopes`` names, by slug, the tiers a trio needs where they are not the default.

    A scope named for a trio that is not in the results is a :class:`BuildError` as well: it would otherwise be a mistake that passes."""
    listed = list(trios)
    named = dict(scopes or {})
    for slug in named:
        if slug not in {trio.meta.slug for trio in listed}:
            raise BuildError(f"{slug} is not a trio of the results, and a scope was named for it")
    for trio in listed:
        try:
            tiers = trio.tiers  # the one list the shards and the runner-up files all hold, and not the first shard's
        except data.ResultsError as error:
            raise BuildError(str(error)) from None
        check_scope(trio.meta.slug, tiers, named.get(trio.meta.slug), top)
        if trio.meta.slug not in named:  # (a sample that names its scope is a fixture of a world of its own, whose defaults the other checks hold to its rows; a build and a release name none)
            check_default_tier(trio, top)


def page_code_files() -> tuple[str, ...]:
    """The names of the files of the page code as a build makes them (under ``assets/``, hashed), for :func:`site_files`: the stylesheet, the page
    scripts, the optimizer's scripts and WebAssembly. It bundles the page code, so it needs Node and esbuild, as a build does."""
    return tuple(sorted(bundle_assets()[1]))


def check_file_budget(names: Sequence[str]) -> int:
    """Hold the list of the files of a site (:func:`site_files`) to the budget of the number of files (:data:`LIMITS`), and say how many there are;
    a :class:`BudgetError` gives the count."""
    if len(names) > LIMITS["files"]:
        raise BudgetError(f"over budget: the site has {len(names):,} files (limit {LIMITS['files']:,})")
    return len(names)


def _manifest_sizes(files: Mapping[str, bytes]) -> tuple[dict[str, int], list[str]]:
    """The size of the main manifest and the largest manifest of a trio, and a line for each that is over the limit of the browser."""
    sizes = {"manifest": 0, "trio_manifest": 0}
    problems: list[str] = []
    main = files.get(MANIFEST_FILE)
    if main is not None:
        sizes["manifest"] = len(main)
        if len(main) > LIMITS["manifest"]:
            problems.append(f"{MANIFEST_FILE} is {len(main)} bytes (limit {LIMITS['manifest']} bytes): the page and the worker refuse a larger one")
    for name, raw in sorted(files.items()):
        if not name.startswith(f"{TRIO_MANIFEST_DIR}/"):
            continue
        sizes["trio_manifest"] = max(sizes["trio_manifest"], len(raw))
        if len(raw) > LIMITS["trio_manifest"]:
            problems.append(f"{name} is {len(raw)} bytes (limit {LIMITS['trio_manifest']} bytes): the worker refuses a larger one")
    return sizes, problems


def check_manifest_sizes(files: Mapping[str, bytes]) -> dict[str, int]:
    """Hold the manifests among ``files`` (the main one and one for each trio) to the limits of the browser's readers; raise
    :class:`BudgetError` naming each file that is over. Returns ``manifest`` (the size of the main one) and ``trio_manifest`` (the largest)."""
    sizes, problems = _manifest_sizes(files)
    if problems:
        raise BudgetError("over budget: " + "; ".join(problems))
    return sizes


# ---- checks on the inputs ---------------------------------------------------------------------------------------------------------


#: the rows hold F to two decimals and the margin is rounded to two as well, each from the exact value, so a margin and the
#: difference of two rows can be 0.015 apart; the tolerance is a little more than that. The setup of the answer needs none (see
#: :func:`check_defaults`): rounding keeps the order, so the setup the precompute chose by the exact F has the highest F in the rows too.
MARGIN_TOLERANCE = 0.016


def check_defaults(results: data.TrioResults, tables_root: Path | str) -> None:
    """The page states the best race as an answer, so it must be the right one: the creation-legal race with the highest
    value in the default view (``defaults.json``: its role, tier, evidence level and buffs), the runner-up the next, the margin
    their difference, and the setup and value those of the best race, all as the rows say.

    The setup is compared with no slack for rounding. The answer's setup is the best one by the precompute's exact F, the rows hold
    that F rounded to two decimals, and rounding keeps the order: no other setup of the race can have a higher F in the rows, so the
    setup of the answer must have the highest (a tie of two rounded values is no error, the rows cannot tell them apart).

    Whatever is wrong with the results is a :class:`BuildError` that names the trio: a lookup that finds nothing is an error with
    a message and not a ``KeyError``, and nothing here is an ``assert`` (``python -O`` removes those).

    The races that can start the trio are those of the races table of ``tables_root`` (:func:`trioforge.site.view.races_table`; the build gives the root of its own tables)."""
    meta, defaults = results.meta, results.defaults
    slug = meta.slug
    level = f"{defaults.evidence}-{defaults.buffs}"
    shard = results.shards.get((defaults.evidence, defaults.buffs))
    if shard is None:
        raise BuildError(f"{slug}: there is no {level} shard, which the default view is taken from")
    role, tier = defaults.role, defaults.tier
    if role not in shard.roles:
        raise BuildError(f"{slug}: {level}.json has no {role} role, which the default view is")
    if tier not in shard.tiers:
        raise BuildError(f"{slug}: {level}.json has no +{tier} tier, which the default view is")
    for what, race in (("default", defaults.race), ("runner-up", defaults.runner_up)):
        if race not in shard.races:
            raise BuildError(f"{slug}: the {what} race {race} has no rows in {level}.json")
    setups = shard.setups_for(role)
    if not setups:
        raise BuildError(f"{slug}: {level}.json has no weapon setup for the {role} role")
    rows: dict[str, dict[str, float]] = {}  # for each race, the F of each setup of the role in the default view
    for race in shard.races:
        rows[race] = {}
        for setup in setups:
            scenario = shard.scenario(race, role, tier, setup)
            if scenario is None:
                raise BuildError(f"{slug}: {level}.json has no row for {race} {role} +{tier} {setup}")
            rows[race][setup] = scenario.value
    value = {race: max(by_setup[setup] for setup in data.default_setups(role, by_setup)) for race, by_setup in rows.items()}  # (the best setup of Tank and Melee damage is never the Bow setup)
    try:
        legal = {o.code: o.legal for o in view.race_options(shard.races, trio=meta.trio, best=defaults.race, table=view.races_table(tables_root))}
        name = view.trio_name(meta.trio)
    except (KeyError, ValueError) as error:
        raise BuildError(f"{slug}: the tables of races and classes do not know a race or a class of {level}.json ({error})") from None
    if not legal[defaults.race]:
        raise BuildError(f"{slug}: the default race {defaults.race} cannot start a {name} at character creation")
    if not legal[defaults.runner_up]:
        raise BuildError(f"{slug}: the runner-up race {defaults.runner_up} cannot start a {name} at character creation")
    candidates = [race for race in shard.races if legal[race]]
    best = max(value[race] for race in candidates)
    if value[defaults.race] < best - 1e-6:
        top = max(candidates, key=lambda race: value[race])
        raise BuildError(f"{slug}: the default race {defaults.race} is not the creation-legal race with the highest value ({top})")
    others = sorted((race for race in candidates if race != defaults.race), key=lambda race: -value[race])
    if others and abs(value[defaults.runner_up] - value[others[0]]) > 1e-6:
        raise BuildError(f"{slug}: the runner-up race should be {others[0]}, not {defaults.runner_up}")
    gap = value[defaults.race] - value[defaults.runner_up]
    if abs(gap - defaults.margin) > MARGIN_TOLERANCE:
        raise BuildError(
            f"{slug}: the margin {defaults.margin} does not match the values ({gap:.3f} between {defaults.race} and {defaults.runner_up})"
        )
    chosen = rows[defaults.race].get(defaults.setup)
    if chosen is None or chosen < value[defaults.race] or defaults.setup not in data.default_setups(role, setups):
        raise BuildError(f"{slug}: the default setup {defaults.setup} is not the best setup of {defaults.race} for the {role} role at +{tier}")
    if abs(defaults.value - chosen) > MARGIN_TOLERANCE:
        raise BuildError(f"{slug}: the default value {defaults.value} does not match the rows ({chosen})")
    if defaults.why is not None:  # the why is of the kit of the default answer: place by place, the item it names is the one that kit wears
        scenario = shard.scenario(defaults.race, role, tier, defaults.setup)
        if scenario is None:
            raise BuildError(f"{slug}: {level}.json has no row for {defaults.race} {role} +{tier} {defaults.setup}")
        for n, (place, item) in enumerate(zip(defaults.why.places, scenario.kit, strict=True)):
            wears = None if item is None else item.key
            if (None if place is None else place.key) != wears:
                raise BuildError(
                    f"{slug}: defaults.json: why.places[{n}] is for {None if place is None else place.key}, but the default kit wears {wears} there: the files are not from one run"
                )


# ---- pages -----------------------------------------------------------------------------------------------------------------------


_CALENDAR_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def _calendar_date(text: object, what: str) -> str:
    """``text`` when it is a calendar date written YYYY-MM-DD (the form a sitemap's ``lastmod`` takes), else a :class:`BuildError`.
    The results reader has checked the date already; this looks again at what the build writes for a crawler to read."""
    if isinstance(text, str) and _CALENDAR_DATE.fullmatch(text):
        try:
            datetime.date.fromisoformat(text)
        except ValueError:
            pass
        else:
            return text
    raise BuildError(f"{what} {text!r} is not a calendar date written YYYY-MM-DD")


def check_owner(owner: str | None, *, noindex: bool) -> str | None:
    """The GitHub account the report links point at, checked. An indexable build must be given one; a preview may do without
    (then the pages link to no repository). The placeholder of the repository files is refused in every build."""
    if owner is None:
        if noindex:
            return None
        raise BuildError(
            "an indexable build needs --owner NAME, the GitHub account that owns the project's repository: "
            "without it the report links would point at someone else's (or build with --noindex for a preview)"
        )
    if not isinstance(owner, str) or _OWNER.fullmatch(owner) is None:
        raise BuildError(
            "--owner must be the name of a GitHub account: letters, digits and single hyphens, no hyphen at either end, 39 characters at most"
        )
    if owner.lower() == PLACEHOLDER_OWNER:
        raise BuildError("--owner OWNER is the placeholder of the repository files, and a real account of someone else: give the project's own")
    return owner


def _issues_url(owner: str | None) -> str | None:
    return f"https://github.com/{owner}/{REPOSITORY}/issues" if owner else None


def _report_url(
    owner: str | None, site_url: str, path: str, subject: str, template: str, view: Mapping[str, object] | None = None
) -> str | None:
    """The address of a new issue about a page, or None while the project has no account to link to. A page that shows a view (the
    trio page) names it in the address of the page it reports: its race, role, tier, weapons, evidence and buffs, in this order. The
    page code rewrites that address when the visitor changes the view, with the same words (a test compares the two)."""
    base = _issues_url(owner)
    if base is None:
        return None
    address = site_url + path
    if view is not None:
        address += "?" + urlencode({key: view[key] for key in REPORT_VIEW})
    query = urlencode({"template": template, "title": f"Problem with {subject}", "page": address})
    return f"{base}/new?{query}"


def attribution_parts(text: str = ATTRIBUTION) -> tuple[tuple[str, str | None], ...]:
    """The attribution as pieces of ``(text, address)``, the names of the sources and the licence carrying their links. Put back to
    back the texts are the attribution again, to the letter (a test says so), so the footer shows the one text with links in it."""
    pieces: list[tuple[str, str | None]] = [(text, None)]
    for name, address in ATTRIBUTION_LINKS:
        split: list[tuple[str, str | None]] = []
        for chunk, link in pieces:
            if link is not None:
                split.append((chunk, link))
                continue
            for number, part in enumerate(chunk.split(name)):
                if number:
                    split.append((name, address))
                if part:
                    split.append((part, None))
        pieces = split
    return tuple(pieces)


def credit_of(meta: data.Meta) -> data.Credit:
    """What every data file says about itself."""
    return data.Credit(release=meta.data_tag, license=LICENCE_NAME, attribution=ATTRIBUTION)


def _nav(current: str) -> list[dict[str, object]]:
    items = [("/", "Trios"), ("/zones/", "Zones"), ("/about/", "About"), ("/changelog/", "Changelog")]  # Rules and Sources are pages of the site but not of the menu (the footer links the sources, the trio pages link into the rules)
    return [{"href": href, "label": label, "current": href == current} for href, label in items]


#: the page of the items, which the home page links when the build has it (a build with no such page, and no search box in the header, offers no lookup: the card of the lookup is hidden)
ITEMS_INDEX = "items/index.html"


def home_context(live: Sequence[Any], news: content.News | None = None) -> dict[str, object]:
    """What the home page is given besides the frame: ``live`` (the trios the build made, each with its ``slug``, ``name`` and ``level``), the classes for the chips in the order of the site's
    classes, how many trios the grid has (so that the page can say that every one is ready), whether the list of the pages is shown open (up to :data:`HOME_LIST_OPEN` trios) or
    folded into an expander, ``news``: the newest heading of the changelog and its first bullets (:func:`trioforge.site.content.latest_news`), or None when it has none (the page then has no strip),
    and ``items_page``: whether the build has a page of the items (:data:`ITEMS_INDEX` is one of its fixed pages), which the card of the lookup links to."""
    return {
        "news": news,
        "items_page": ITEMS_INDEX in FIXED_PAGES,
        "live": live,
        "classes": [SimpleNamespace(code=code, name=CLASS_NAMES[code]) for code in CLASS_CODES],
        "trio_total": math.comb(len(CLASS_CODES), 3),
        "list_open": len(live) <= HOME_LIST_OPEN,
    }


def notfound_context(live: Sequence[Any]) -> dict[str, object]:
    """What the 404 page is given besides the frame: ``live`` (the list in ``data-trios``, which its script checks an address against) and whether the page also names the trios it can open
    (up to :data:`NOT_FOUND_LISTED` of them: it is sent for every address that has no file)."""
    return {"live": live, "listed": 0 < len(live) <= NOT_FOUND_LISTED}


@dataclass(frozen=True)
class SiteBuild:
    """What a build made: the pages (path -> file), the sizes measured and the number of files written (the files of the output folder: the marker
    beside it is not one of them); ``partial`` names the trios whose results come from a narrowed precompute run (some races or roles are
    missing from their pages)."""

    pages: tuple[str, ...]
    files: int
    sizes: dict[str, int]
    out: Path
    partial: tuple[str, ...] = ()
    icon_note: str | None = None  # said when the build was made without the item catalog (``without_item_catalog``): the pictures of the armor and the instruments are then left out


# ---- the work that is shared out among processes ---------------------------------------------------------------------------------------

def _pool_minimum() -> int:
    """How many trios a build needs before it hands work to processes: 16 unless ``TRIOFORGE_POOL_MINIMUM_TRIOS`` says another number (a test of the command line, whose sample has a few trios, lowers it)."""
    try:
        return max(2, int(os.environ.get("TRIOFORGE_POOL_MINIMUM_TRIOS", "")))
    except ValueError:
        return 16


#: a build of fewer trios than this does its work in its own process: starting the processes and handing them the inputs costs about as much as the work of this many trios (a few seconds, against a quarter of a second for a trio)
POOL_MIN_TRIOS = _pool_minimum()
#: the same for the pages of the items (a few milliseconds each) and for those of the zones (tens of milliseconds each, and every one has a table of items)
POOL_MIN_ITEMS = 1000
POOL_MIN_ZONES = 40


class _Renderer:
    """Renders the pages of one build: the settings every page has (the site's address, the policy of the build, its assets, whether it is a preview, who owns the repository) and the page's own words.
    It is made once, in the process that builds, and it is also what the processes that share the work are given (``jobs``), without its template environment, which each makes for itself: a page is the
    same whichever renders it."""

    def __init__(
        self, *, site_url: str, noindex: bool, assets: Assets, partial: bool, owner: str | None, level_rule: Any, page_meta: Any, analytics_token: str | None, remote: bool, top: int
    ) -> None:
        self.site_url, self.noindex, self.assets, self.partial, self.owner = site_url, noindex, assets, partial, owner
        self.level_rule, self.page_meta, self.analytics_token, self.remote, self.top = level_rule, page_meta, analytics_token, remote, top
        self._env: jinja2.Environment | None = None

    def __getstate__(self) -> dict[str, Any]:
        return {**self.__dict__, "_env": None}

    def environment(self) -> jinja2.Environment:
        if self._env is None:
            self._env = make_env()
            self._env.globals["top_tier"] = self.top  # (the tiers of the picker of the Upgrade tab: +0 to the top tier of this world)
        return self._env

    def render(
        self, template: str, path: str, *, title: str, description: str, subject: str, report: str = "page-problem.yml",
        report_view: Mapping[str, object] | None = None, canonical: bool = True, **extra,
    ) -> bytes:
        context = dict(
            page_title=title,
            page_description=description,
            canonical=self.site_url + path if canonical else None,
            noindex=self.noindex,
            favicon=FAVICON,
            assets=self.assets,
            art_files=self.assets.art,
            nav=_nav(path),
            meta=self.page_meta,
            disclaimer=DISCLAIMER,
            attribution=ATTRIBUTION,
            attribution_parts=attribution_parts(),
            licence_sentence=LICENCE_SENTENCE,
            level_rule=self.level_rule,
            partial=self.partial,
            reports_not_open=REPORTS_NOT_OPEN,
            report_url=_report_url(self.owner, self.site_url, path, subject, report, report_view),
            social_image=f"{self.site_url}/{SOCIAL_DEFAULT}",  # (the picture of the card: the page of a trio gives its own)
            analytics_token=self.analytics_token,  # (the frame puts the token in the head as data, in a block that the 404 page empties)
            engine_remote=self.remote,  # (the About page says where the work is done and what is sent)
            remote_privacy=REMOTE_PRIVACY,
        )
        context.update(extra)
        return self.environment().get_template(template).render(**context).encode("utf-8")


@dataclass
class _TrioOutput:
    """What the work on one trio makes: its page, the picture of its card and the data files it has (in the order they are put into the site), the row the finder lists of it and the name its page gives it."""

    page_name: str
    page: bytes
    name: str
    row: finder.TrioRow
    files: list[tuple[str, bytes]]


class _TrioKit:
    """Everything the work on one trio needs besides the trio (:meth:`outputs`): the page, the card, and the data files of the trio. It holds only what can be handed to another process, and makes the three small
    functions that read the item table (the item at a tier, its stats as text, whether a Rogue's weapon pierces) where it is used, so that a trio is the same whichever process works on it."""

    def __init__(
        self, *, renderer: _Renderer, book: Any, rules_obj: Any, tables_root: Path, top: int, remote: bool, with_page: frozenset[str], new: frozenset[str], no_melee: frozenset[str],
        table: Mapping[str, Any], records: Mapping[str, Mapping[str, Any]], icons: data.ItemIcons, exalt: data.Exalt | None, races: content.Racials, pet_pool: petgear.Pool | None,
        pet_facts: Any, credit: data.Credit,
    ) -> None:
        self.renderer, self.book, self.rules_obj, self.tables_root, self.top, self.remote = renderer, book, rules_obj, tables_root, top, remote
        self.with_page, self.new, self.no_melee, self.table, self.records, self.icons = with_page, new, no_melee, table, records, icons
        self.exalt, self.races, self.pet_pool, self.pet_facts, self.credit = exalt, races, pet_pool, pet_facts, credit
        self._functions: tuple[Callable[[str, int], Any], Callable[[str, int], str], Callable[[str], bool]] | None = None

    def __getstate__(self) -> dict[str, Any]:
        return {**self.__dict__, "_functions": None}

    def functions(self) -> tuple[Callable[[str, int], Any], Callable[[str, int], str], Callable[[str], bool]]:
        """``vecs`` (the stats of an item as the model sees it, at a tier: what the rows of Wear this carry), ``stat_lines`` (the same as the text of a data file) and ``piercer`` (whether an item of the item table is a
        piercing weapon that a Rogue can use, :func:`data.is_rogue_piercer`, for the line about the backstab of a trio with a Rogue)."""
        if self._functions is None:
            records, defaults = self.records, self.table["defaults"]
            vecs = view.tier_vecs(records, defaults, self.rules_obj)

            def stat_lines(key: str, tier: int) -> str:
                return view.item_stat_text(vecs(key, tier))

            def piercer(key: str) -> bool:
                return data.is_rogue_piercer(records[key], defaults)

            self._functions = (vecs, stat_lines, piercer)
        return self._functions

    def outputs(self, trio: data.TrioResults) -> _TrioOutput:
        vecs, stat_lines, piercer = self.functions()
        slug, credit = trio.meta.slug, self.credit
        caps = view.trio_caps(trio.meta.trio, trio.meta.level, self.rules_obj, self.tables_root)
        pets_file = petgear.file_address(slug) if self.pet_pool is not None and pets_module.has_pet(trio.meta.trio, self.pet_facts) else None
        try:
            page = view.trio_page(
                trio, self.book, caps, self.with_page, vecs, self.exalt, self.races, self.icons.of_item, self.no_melee, piercer,
                remote=self.remote, tables_root=self.tables_root, top=self.top, new=self.new, pets=pets_file,
                grows=frozenset(key for key, record in self.records.items() if record.get("negatives") == "grow"),
            )
        except ValueError as error:  # (an item the page can show has no page of its own: one line, naming the trio and the item)
            raise BuildError(str(error)) from None
        html = tighten_main(
            self.renderer.render(
                "trio.html.j2",
                f"/trio/{slug}/",
                title=page.title,
                description=page.description,
                subject=f"the {page.name} page",
                report="wrong-item.yml",
                report_view=page.default,
                page=page,
                social_image=f"{self.renderer.site_url}/{social_name(slug)}",
            )
        )
        files: list[tuple[str, bytes]] = []
        try:
            files.append((social_name(slug), cards.trio_card([CLASS_NAMES[code] for code in trio.meta.trio], trio.meta.level)))
        except cards.CardError as error:
            raise BuildError(f"{slug}: the picture of its card cannot be made: {error}") from None
        row = finder.trio_row(trio, self.tables_root)
        for shard in trio.shards.values():
            try:
                files.append((f"data/{slug}/{shard.evidence}-{shard.buffs}.json", data.site_shard_json(shard, credit, stat_lines, self.icons, piercer if "ROG" in trio.meta.trio else None).encode("utf-8")))
            except ValueError as error:  # (a name or a number of icons that a data file cannot hold: said as a refusal)
                raise BuildError(f"{slug}: {error}") from None
        for role in trio.runnerups.roles():  # a file for each role, with every tier of the run in it
            files.append((f"data/{slug}/runnerups/{role}.json", data.site_runnerups_json(trio.runnerups, role, credit).encode("utf-8")))
        files.append((f"data/{slug}/robust.json", data.site_robust_json(trio.robust, credit).encode("utf-8")))
        if self.exalt is not None and self.exalt.has(slug):
            files.append((f"data/{slug}/{data.EXALT_NAME}", data.site_exalt_json(self.exalt, slug, self.table, credit).encode("utf-8")))
        if pets_file is not None:
            try:
                files.append((petgear.file_name(slug), petgear.site_pets_json(slug, trio.meta.trio, self.pet_pool, self.pet_facts, trio.tiers, credit).encode("utf-8")))
            except ValueError as error:  # (a trio the section cannot be made for: one line, naming it)
                raise BuildError(f"{slug}: {error}") from None
        return _TrioOutput(f"trio/{slug}/index.html", html, page.name, row, files)


#: the inputs that the process of a pool has read (the path of the file they were written to, and what is in it): one at a time, the last
_SHARED: dict[str, Any] = {}


def _shared(path: str) -> Any:
    """What the build wrote to ``path`` for the processes that share its work (:meth:`_Workers.share`), read once by each."""
    if path not in _SHARED:
        _SHARED.clear()
        with open(path, "rb") as handle:
            _SHARED[path] = pickle.load(handle)
    return _SHARED[path]


def _trio_folder_digest(folder: Path) -> str:
    """The SHA-256 of the files of a trio's results that the build reads, by their names and their bytes: the JSON files of the folder and those of its ``runnerups`` folder (the working files of the precompute
    in ``chunks``, and anything else beside them, are no part of the results). It says whether the results a process reads are the results another read and checked."""
    digest = hashlib.sha256()
    try:
        names = sorted(path.relative_to(folder).as_posix() for path in (*folder.glob("*.json"), *(folder / "runnerups").glob("*.json")) if path.is_file())
        for name in names:
            raw = (folder / name).read_bytes()
            digest.update(name.encode("utf-8") + b"\0" + str(len(raw)).encode("ascii") + b"\0" + hashlib.sha256(raw).digest())
    except OSError as error:
        raise BuildError(f"{folder.name}: the results cannot be read ({type(error).__name__})") from None
    return digest.hexdigest()


def _load_trio_task(folder: str, rules_version: str) -> tuple[data.TrioResults, str]:
    """The trio of a folder of results, and the digest of the files it was read from (the folder is held to be the same before and after the read)."""
    path = Path(folder)
    before = _trio_folder_digest(path)
    trio = data.load_trio(path, rules_version=rules_version)
    if _trio_folder_digest(path) != before:
        raise BuildError(f"{path.name}: the results changed while the build was reading them: build again")
    return trio, before


def _trio_outputs_task(kit_path: str, folder: str, rules_version: str, digest: str) -> _TrioOutput:
    """Make the page, the card and the data files of a trio from a second read of its results, which must be the results that were read and checked (``digest`` is theirs): a folder that is not, before the read or
    after it, stops the build with the name of the trio, since a page made from it would be made from data that nothing checked."""
    path = Path(folder)
    changed = f"{path.name}: the results changed since the build read and checked them: build again"
    if _trio_folder_digest(path) != digest:
        raise BuildError(changed)
    trio = data.load_trio(path, rules_version=rules_version)
    if _trio_folder_digest(path) != digest:
        raise BuildError(changed)
    return _shared(kit_path).outputs(trio)


class _ItemKit:
    """What the pages of the items need besides their keys (:meth:`pages`): the item table, the rules, what each item has of the world outside the table (its wiki page, who wears it, who drops it, where it comes
    from, what kits say of it), and the settings of every page. It holds only what can be handed to another process, so that a page is the same whichever process makes it."""

    def __init__(
        self, *, renderer: _Renderer, records: Mapping[str, Mapping[str, Any]], defaults: Mapping[str, Any], rules_obj: Any, book: Any, manifest: content.Manifest, wearers: Mapping[str, Sequence[tuple[str, str]]],
        icons: data.ItemIcons, mobs: Mapping[str, Mapping[str, list[str]]], new: frozenset[str], no_upgrade: Mapping[str, str], sources: Mapping[str, zones.Sources], zone_table: zones.ZoneTable,
        kit_index: reverse.KitIndex, effects: Mapping[str, Any], release: str, titles: Mapping[str, int],
    ) -> None:
        self.renderer, self.records, self.defaults, self.rules_obj, self.book, self.manifest, self.wearers = renderer, records, defaults, rules_obj, book, manifest, wearers
        self.icons, self.mobs, self.new, self.no_upgrade, self.sources, self.zone_table, self.kit_index, self.effects, self.release = icons, mobs, new, no_upgrade, sources, zone_table, kit_index, effects, release
        self.titles = titles  # (how many items have each title: two items of one name are told apart by their keys)

    def pages(self, keys: Sequence[str]) -> list[tuple[str, bytes]]:
        """The page of each item of ``keys``: its file name and its bytes, in the order of the keys."""
        made: list[tuple[str, bytes]] = []
        for key in keys:
            record = self.records[key]
            try:
                item = view.item_page(
                    record,
                    defaults=self.defaults,
                    rules=self.rules_obj,
                    book=self.book,
                    wiki=self.manifest.items[key] if view.has_wiki_page(record) else None,
                    wearers=self.wearers.get(key, ()),
                    origin=self.manifest.eqlt[key][1] if key in self.manifest.eqlt else None,
                    own_icon=self.icons.of_item.get(key),
                    mobs=self.mobs.get(key),
                    new=key in self.new,
                    no_upgrade=self.no_upgrade.get(key),
                    sources=self.sources.get(key),
                    table=self.zone_table,
                    use=view.item_use(key, self.kit_index),
                    effects=self.effects.get(key),
                    release=self.release,
                )
            except ValueError as error:  # (a code of the evidence ladder that the site does not know: one line, naming the item)
                raise BuildError(str(error)) from None
            if self.titles[item.title] > 1:
                item = replace(item, title=f"{item.name} ({key}){view.TITLE_SUFFIX}")
            made.append(
                (
                    f"item/{key}/index.html",
                    self.renderer.render(
                        "item.html.j2",
                        view.item_href(key),
                        title=item.title,
                        description=item.description,
                        subject=f"the page of {item.name}",
                        report="wrong-item.yml",
                        page=item,
                        licence_url=LICENCE_URL,
                        licence_name=LICENCE_NAME,
                    ),
                )
            )
        return made


class _ZoneKit:
    """What the pages of the zones need besides their addresses (:meth:`pages`): the zones, what is known of each item they list, and the settings of every page (it holds only what another process can be given)."""

    def __init__(
        self, *, renderer: _Renderer, zone_table: zones.ZoneTable, facts: Mapping[str, zones.ItemFacts], counts: Mapping[str, tuple[int, int]], raid_names: Collection[str],
        new_definition: Any, alias_table: Mapping[str, tuple[int, ...]], raid_rule: Any, release: str,
    ) -> None:
        self.renderer, self.zone_table, self.facts, self.counts, self.raid_names = renderer, zone_table, facts, counts, raid_names
        self.new_definition, self.alias_table, self.raid_rule, self.release = new_definition, alias_table, raid_rule, release
        self.classes = [SimpleNamespace(code=code, name=CLASS_NAMES[code]) for code in CLASS_CODES]

    def pages(self, slugs: Sequence[str]) -> list[tuple[zones.ZonePage, str, bytes]]:
        """For each zone of ``slugs``: what its page says of it (:class:`trioforge.site.zones.ZonePage`, which the index of the zones and the sitemap are made from), its file name and its bytes."""
        made: list[tuple[zones.ZonePage, str, bytes]] = []
        for slug in slugs:
            zone = self.zone_table.zones[slug]
            marks = zones.zone_marks((zone.name, *zone.also), self.raid_names, self.new_definition, self.alias_table)
            zone_view = zones.zone_page(zone, self.facts, self.counts, marks)
            made.append(
                (
                    zone_view,
                    f"zone/{zone_view.slug}/index.html",
                    self.renderer.render(
                        "zone.html.j2",
                        f"/zone/{zone_view.slug}/",
                        title=zone_view.title,
                        description=zone_view.description,
                        subject=f"the page of the zone {zone_view.name}",
                        report="wrong-item.yml",
                        page=zone_view,
                        count=zones.count_text(zone_view),
                        classes=self.classes,
                        raid_rule=self.raid_rule,
                        release=self.release,
                        licence_url=LICENCE_URL,
                        licence_name=LICENCE_NAME,
                    ),
                )
            )
        return made


def _item_pages_task(kit_path: str, keys: Sequence[str]) -> list[tuple[str, bytes]]:
    return _shared(kit_path).pages(keys)


def _zone_pages_task(kit_path: str, slugs: Sequence[str]) -> list[tuple[zones.ZonePage, str, bytes]]:
    return _shared(kit_path).pages(slugs)


def _pieces(names: Sequence[str], count: int) -> list[Sequence[str]]:
    """``names`` cut into ``count`` runs of about the same length, in order (none empty): the pieces of work that the processes are given."""
    count = max(1, min(count, len(names)))
    size, rest = divmod(len(names), count)
    runs, start = [], 0
    for n in range(count):
        end = start + size + (1 if n < rest else 0)
        runs.append(names[start:end])
        start = end
    return runs


class _Deferred:
    """Work that is done where its result is asked for (:meth:`_Workers.later` with one job): once, with the arguments it was given, and a failure is raised there."""

    def __init__(self, function: Callable[..., Any], args: tuple[Any, ...], kwargs: dict[str, Any]) -> None:
        self._function, self._args, self._kwargs = function, args, kwargs
        self._done = False
        self._value: Any = None

    def result(self) -> Any:
        if not self._done:
            self._value = self._function(*self._args, **self._kwargs)
            self._done = True
        return self._value


class _Workers:
    """The processes that share the work of a build (``jobs``): started when the first piece of work is handed out, on the ``spawn`` method that every platform has (Windows has no other), and stopped when the
    build is over, whether it made a site or stopped. Work that is handed out comes back in the order it was given, so what is built does not depend on how the processes shared it; with one job there are none and
    :meth:`wants` says no, and the build does all its work itself."""

    def __init__(self, jobs: int) -> None:
        self.jobs = jobs
        self._executor: concurrent.futures.ProcessPoolExecutor | None = None
        self._threads: concurrent.futures.ThreadPoolExecutor | None = None
        self._folder: tempfile.TemporaryDirectory[str] | None = None
        self._shared = 0

    def __enter__(self) -> _Workers:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def wants(self, tasks: int, minimum: int | None = None) -> bool:
        """Whether ``tasks`` pieces of work are worth handing out: more than one job, and as many pieces as it takes to repay the starting of the processes (:data:`POOL_MIN_TRIOS` unless ``minimum`` says)."""
        return self.jobs > 1 and tasks >= (POOL_MIN_TRIOS if minimum is None else minimum)

    def later(self, function: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        """``function(*args, **kwargs)`` as something whose ``result()`` is its value (or raises what it raised): with more than one job it is started now, on a thread (the work that waits on another program, esbuild
        or Node, goes on while the build reads and makes what it needs), and ``result()`` waits for it; with one job it is done at ``result()``, where the build asks for it, as the build did it before. The build asks
        at the place it always did, so what stops a build first is the same."""
        if self.jobs < 2:
            return _Deferred(function, args, kwargs)
        if self._threads is None:
            self._threads = concurrent.futures.ThreadPoolExecutor(max_workers=2, thread_name_prefix="trioforge-build")
        return self._threads.submit(function, *args, **kwargs)

    def share(self, value: Any) -> str:
        """Write ``value`` where the processes can read it (once each, by :func:`_shared`) and say where."""
        if self._folder is None:
            self._folder = tempfile.TemporaryDirectory(prefix="trioforge-build-")
        self._shared += 1
        path = os.path.join(self._folder.name, f"shared-{self._shared}.pickle")
        with open(path, "wb") as handle:
            pickle.dump(value, handle, protocol=pickle.HIGHEST_PROTOCOL)
        return path

    @property
    def processes(self) -> int:
        """How many processes the pool has at most: the jobs, and no more than a pool can have (:func:`_process_limit`)."""
        limit = _process_limit()
        return self.jobs if limit is None else min(self.jobs, limit)

    def map(self, function: Callable[..., Any], *arguments: Sequence[Any]) -> Iterator[Any]:
        """``function`` of each row of ``arguments`` (as ``map``), in the processes, the results in the order of the rows; the first row that fails raises its exception, as the loop would have. Processes that cannot
        be started, or that stop without an answer, are a :class:`BuildError` of one line."""
        tasks = len(arguments[0])
        if self._executor is None:
            try:
                self._executor = concurrent.futures.ProcessPoolExecutor(max_workers=min(self.processes, tasks), mp_context=multiprocessing.get_context("spawn"))
            except (ValueError, OSError) as error:
                raise BuildError(f"the processes that share the work could not be started ({type(error).__name__}): build again, or with --jobs 1") from None
        try:
            results = self._executor.map(function, *arguments, chunksize=max(1, tasks // (self.processes * 6)))
        except concurrent.futures.BrokenExecutor:
            raise BuildError(self._STOPPED) from None
        return self._answers(results)

    _STOPPED = "a process that shares the work stopped before it answered: build again, or with --jobs 1"

    @classmethod
    def _answers(cls, results: Iterator[Any]) -> Iterator[Any]:
        try:
            yield from results
        except concurrent.futures.BrokenExecutor:  # (a process died without an answer: the build is not made from what the others gave)
            raise BuildError(cls._STOPPED) from None

    def close(self) -> None:
        if self._threads is not None:
            self._threads.shutdown(wait=True)
            self._threads = None
        if self._executor is not None:
            self._executor.shutdown(wait=True, cancel_futures=True)
            self._executor = None
        if self._folder is not None:
            self._folder.cleanup()
            self._folder = None


def rule_files(rules: Path | None, zone_aliases: Path | None) -> tuple[Path, Path]:
    """The zone table and the hand lists a build reads (the catalog was made with those of its rules folder): the ones beside the rules file the build is given (``--rules``) when they are there, else the
    checkout's. A zone table that is asked for by itself is the one asked for, and the hand lists are those beside the rules file, else beside it, else the checkout's."""
    folder = rules.parent if rules is not None else None
    if zone_aliases is None:
        zone_aliases = folder / DEFAULT_ZONE_ALIASES.name if folder is not None and (folder / DEFAULT_ZONE_ALIASES.name).is_file() else DEFAULT_ZONE_ALIASES
    beside = [place / DEFAULT_HAND_LISTS.name for place in ((folder,) if folder is not None else ()) + (zone_aliases.parent,)]
    return zone_aliases, next((path for path in beside if path.is_file()), DEFAULT_HAND_LISTS)


def new_item_keys(listed: Mapping[str, Mapping[str, Any]], table: Mapping[str, Any], aliases: Path, quests: Path, hand_lists: Path | None = None) -> frozenset[str]:
    """The keys of the new items that the site can show: the items of the catalog the results were made from (``listed``, :func:`read_catalog`) that :func:`trioforge.site.newitems.new_items` says are new, and that the item
    table of the results has (an item that is not in the table is on no page and in no file). ``aliases`` is the zone table of the rules and ``quests`` the quest table the catalog was made with; either one that is missing, or
    that cannot be read, is a :class:`BuildError`, and so is a catalog item in a form that cannot be read: the set must not quietly lose an item that a visitor asked not to see."""
    from trioforge.data import evidence  # (here and not at the top, for the reason read_catalog gives)
    from trioforge.data.jsonio import JsonFileError, load_strict

    try:
        zone_table = evidence.load_aliases(aliases)
        quest_table = evidence.QuestTable.from_data(load_strict(quests), quests.name)
        overridden = frozenset(evidence.load_hand_lists(hand_lists or rule_files(None, aliases)[1]).source_overrides)  # (the hand lists beside the zone table the build is given, else the checkout's: the catalog was made with the lists of its rules folder)
        found = newitems.new_items(listed.values(), newitems.load_definition(), zone_table, quest_table, overridden=overridden)
    except (evidence.EvidenceError, JsonFileError, newitems.NewItemsError, OSError) as error:
        raise BuildError(f"the new items cannot be worked out ({' '.join(str(error).split())[:200]}): the spoiler filter needs the zone table ({aliases.name}), the quests ({quests.name}) and the catalog") from None
    return frozenset(found) & frozenset(_record_key(record) for record in table["items"])


def load_quest_table(quests: Path) -> Any:
    """The quest table beside the catalog (:class:`trioforge.data.evidence.QuestTable`), which says where each quest of an item starts; one that cannot be read is a :class:`BuildError`."""
    from trioforge.data import evidence  # (here and not at the top, for the reason read_catalog gives)
    from trioforge.data.jsonio import JsonFileError, load_strict

    try:
        return evidence.QuestTable.from_data(load_strict(quests), quests.name)
    except (evidence.EvidenceError, JsonFileError, OSError) as error:
        raise BuildError(f"the quests cannot be read ({' '.join(str(error).split())[:200]}): the pages of the zones say where each quest starts from {quests.name}") from None


def _zone_alias_table(path: Path) -> Mapping[str, tuple[int, ...]]:
    """The zone table of the rules (:func:`trioforge.data.evidence.load_aliases`): the wiki zone names to the client's zone ids, which tell which zones belong to new content; one that cannot be read is a :class:`BuildError`."""
    from trioforge.data import evidence  # (here and not at the top, for the reason read_catalog gives)

    try:
        return evidence.load_aliases(path)
    except (evidence.EvidenceError, OSError) as error:
        raise BuildError(f"the zone table cannot be read ({' '.join(str(error).split())[:200]}): the pages of the zones mark the zones of new content from {path.name}") from None


def _zone_facts(record: Mapping[str, Any], defaults: Mapping[str, Any], new: Collection[str]) -> zones.ItemFacts:
    """What a row of a zone page says of an item of the item table: its name, its places and classes, the address of its page, and whether it is new."""
    key = _record_key(record)
    slots = ", ".join(view.SLOT_NAMES.get(slot, slot.title()) for slot in record["slots"])
    return zones.ItemFacts(key, record["name"], view.item_href(key), slots, zones.class_text(record.get("classes", defaults["classes"])), key in new)


def race_page_rows(races: content.Racials) -> list[SimpleNamespace]:
    """The rows of the sources page's table of race pages: the page, the revision and its address, and the race."""
    return [
        SimpleNamespace(code=page.race, title=page.title, revid=page.revid, url=page.url)
        for page in races.pages
    ]


def _build(
    *,
    results: Path,
    out: Path,
    noindex: bool = False,
    site_url: str = DEFAULT_SITE_URL,
    rules: Path | None = None,
    sources_manifest: Path | None = None,
    racials: Path | None = None,
    changelog: Path | None = None,
    headers: Path | None = None,
    owner: str | None = None,
    scopes: Mapping[str, Sequence[int]] | None = None,
    catalog: Path | None = None,
    without_item_catalog: bool = False,
    analytics_token: str | None = None,
    verification_file: str | None = None,
    engine: str = DEFAULT_ENGINE,
    service_address: str | None = None,
    service_origin: str | None = None,
    zone_aliases: Path | None = None,
    quests: Path | None = None,
    capabilities: Path | None = None,
    jobs: int = 1,
    workers: _Workers,
) -> SiteBuild:
    """Build the site (see the module docstring). ``scopes`` names, by slug, the tiers an indexable build needs a trio to have, where they are not
    those of a full run of it (:func:`check_scopes`); a preview needs none. The command line gives none. ``catalog`` is the catalog the results were made from, for the pictures of
    the armor and the instruments (:func:`load_icon_extras`): ``derived/catalog.json`` unless one is given, and it must be the catalog the results were made from, or the build stops (a
    :class:`BuildError`). ``without_item_catalog`` is the one way to build without it (the command line's ``--no-item-catalog``): the pictures of the armor and the instruments are then left out,
    the build says so, and a release is never built with it. ``analytics_token`` (32 lower-case hex characters) switches page counts on: every page but the 404 page gets the token as data in its head and the
    header policy names the two hosts of the counter; ``verification_file`` (``google`` and 16 hex digits and ``.html``) writes the Search Console ownership file at the root. Both are off by default, and a value that is not
    what it should be stops the build before anything is read. ``engine`` is the client the pages use for what the shards do not answer (:data:`ENGINES`: the optimizer in the browser, the default, which a build with no
    setting is exactly as it was, or ``remote``, the kit service at ``service_address``, ``/v1`` unless another is given); an address with no remote build is refused. ``service_origin`` (a remote build only, and not
    with an address: the page then asks ``/v1`` of its own origin) is the origin of the service that the site's own worker passes /v1 on to: the folder gets the worker and its ``_routes.json`` (:func:`render_proxy_worker`)
    and the policy names no other origin. ``zone_aliases`` and ``quests`` (``rules/zone-aliases.json``, and the ``quests.json`` beside the catalog, else ``derived/quests.json`` of the checkout, unless given) are what the new items are worked out with
    from the catalog (:func:`new_item_keys`); a build without the item catalog has no new items, and its list of them is empty. ``capabilities`` is what the classes can do (``rules/capabilities.json``
    unless one is given: :mod:`trioforge.capabilities`), which the trio finder and the section "What this trio can do" of a trio page are made from. ``jobs`` is how many threads and processes the build may use for the work that can be shared out (:func:`default_jobs` is the command line's default); what is built is the same whatever it is, byte for byte, and ``1`` is the build in one process and one thread."""
    if engine not in ENGINES:
        raise BuildError(f"the engine is one of {', '.join(ENGINES)}")
    if service_address is not None and engine != "remote":
        raise BuildError("a service address is for a remote build (--engine remote)")
    if service_origin is not None and engine != "remote":
        raise BuildError("a service origin is for a remote build (--engine remote)")
    if service_origin is not None and service_address is not None:
        raise BuildError("a service origin and a service address are two ways to say where the service is: with an origin the page asks /v1 of its own origin, which the site's worker passes on to it")
    if service_origin is not None:
        service_origin = check_service_origin(service_origin)
        check_service_security(service_origin, noindex=noindex)
    remote = engine == "remote"
    service_address = check_service_address(service_address if service_address is not None else DEFAULT_SERVICE_ADDRESS) if remote else DEFAULT_SERVICE_ADDRESS
    if remote:
        check_service_security(service_address, noindex=noindex)
    if analytics_token is not None:
        analytics_token = check_analytics_token(analytics_token)
    if verification_file is not None:
        verification_file = check_verification_file(verification_file)
    results, out = Path(results), Path(out)
    rules_asked = bool(rules)
    rules = Path(rules) if rules else REPO_ROOT / "rules" / "rules.json"
    sources_manifest = Path(sources_manifest) if sources_manifest else REPO_ROOT / "derived" / "sources-manifest.json"
    racials = Path(racials) if racials else REPO_ROOT / "derived" / "racials.json"
    changelog = Path(changelog) if changelog else REPO_ROOT / "docs" / "CHANGELOG.md"
    headers = Path(headers) if headers else REPO_ROOT / "site" / "_headers"
    if without_item_catalog and catalog is not None:
        raise BuildError("--catalog and --no-item-catalog ask for opposite things: the pictures of the armor from a catalog, and none")
    catalog = Path(catalog) if catalog else DEFAULT_CATALOG
    zone_aliases, hand_lists = rule_files(rules if rules_asked else None, Path(zone_aliases) if zone_aliases else None)
    quests = Path(quests) if quests else (catalog.parent / "quests.json" if (catalog.parent / "quests.json").is_file() else REPO_ROOT / "derived" / "quests.json")  # (the quests beside the catalog, else the checkout's)
    site_url = site_url.rstrip("/")

    assets_job = workers.later(bundle_assets, engine=engine, service_address=service_address)  # (started now with jobs, since esbuild takes a few seconds and needs nothing that is read below; its result, and any refusal, is asked for where the build always did)
    # 1. read and check every input before anything is made
    slugs = data.list_trios(results)
    if not slugs:
        raise BuildError(f"no results: {results} has no trio folder with shards")
    owner = check_owner(owner, noindex=noindex)
    book = content.load_rulebook(rules)  # (read first: the results are held to the version of THIS rules file, which --rules may make another than the checkout's)
    rules_obj = rules_module.load(rules)
    top = rules_module.top_tier(rules_obj)  # (the top tier of an item in this world: 10 for the frozen level-50 one, 11 for the Kunark release)
    digests: list[str] | None = None  # (what the folder of each trio held when it was read, for the processes that read it again)
    if workers.wants(len(slugs)):
        loaded = list(workers.map(_load_trio_task, [str(results / slug) for slug in slugs], [book.version] * len(slugs)))  # (each trio is read by a process of its own: the same objects, in the order of the slugs)
        trios = [trio for trio, _digest in loaded]
        digests = [digest for _trio, digest in loaded]
    else:
        trios = [data.load_trio(results / slug, rules_version=book.version) for slug in slugs]
    items = data.load_items(results, trios)
    partial = tuple(t.meta.slug for t in trios if t.meta.partial)
    if partial and not noindex:
        raise BuildError(
            f"{partial[0]} was made from a partial precompute run (a narrowed grid), which can only make a preview: "
            "run the precompute for the whole grid, or build with --noindex"
        )
    for trio in trios:
        above = [tier for tier in trio.tiers if tier > top]
        if above:
            raise BuildError(f"{trio.meta.slug}: the results have +{above[0]}, but the top tier of the rules {rules.name} is +{top}: run the precompute again")
    if not noindex:
        check_scopes(trios, scopes, top)  # a run of any tiers is a full one, so what an indexable site is made of is checked here
    manifest = content.load_manifest(sources_manifest)
    races = content.load_racials(racials)  # (the racial abilities of each race, read from the race pages of the wiki: shown, never scored)
    blocks = content.load_changelog(changelog)
    if blocks is not None:
        blocks = content.repository_links(blocks, owner, REPOSITORY)  # (the links to the repository follow the owner of the build, and a build with none has none)
    try:
        can_do = capabilities_module.load(capabilities)  # (what the classes can do, for the trio finder and the section of a trio page: read with the other inputs, so that a file that drifts stops the build before anything is made)
    except capabilities_module.CapabilitiesError as error:
        raise BuildError(str(error)) from None
    meta = trios[0].meta
    if not remote:
        check_browser_engine_frozen(meta.level, rules)  # (before anything is made: the twin is held to level 50 and the frozen rules, and the build says so)
    tables_root = tables_root_of(rules, browser=not remote)  # (the one folder the model's tables, the races and the caps are read from, whatever the rules file's place: see tables_root_of)
    check_rules_pairing(rules, tables_root)  # (the level and the reading of the rules file are those of the rules of that folder: one world)
    lastmod = _calendar_date(meta.data_date, "the data date")  # the date of every page in the sitemap
    for trio in trios:
        if (trio.meta.data_tag, trio.meta.data_date, trio.meta.game_patch, trio.meta.level) != (
            meta.data_tag,
            meta.data_date,
            meta.game_patch,
            meta.level,
        ):
            raise BuildError(f"{trio.meta.slug}: built from a different data release or level than {meta.slug}")
        if trio.meta.rules_version != book.version:
            raise BuildError(
                f"{trio.meta.slug}: the results were made with rules version {trio.meta.rules_version} "
                f"but {rules.name} is version {book.version}; run the precompute again"
            )
        check_defaults(trio, tables_root)
    exalt = data.load_exalt(results, trios, items.document, rules_version=book.version)  # (None for results made before the effects layer: no trio page then has the section; read after the defaults are checked, as it is held to them)
    shown = {item.key: item for trio in trios for item in data.used_items(trio)}
    missing = sorted(set(shown) - set(manifest.items) - set(manifest.eqlt))  # (an item read from EQ Legends Tools alone has no wiki revision, and its page credits that site)
    if missing:
        raise BuildError(f"{sources_manifest.name} has no wiki page for {len(missing)} item(s) shown, first {missing[0]}")
    table = items.document
    keys = item_page_keys(table)  # the items that get a page: the strict and wiki wearables of the item table, the release's own levels
    with_page = frozenset(keys)
    records = {_record_key(record): record for record in table["items"]}
    icon_note = None
    donor_texts: Mapping[str, list[Any]] = {}  # (where each donor of the effects to exalt comes from: made from the catalog, which a build without it has not got)
    mobs: Mapping[str, Mapping[str, list[str]]] = {}  # (who drops each item, by zone: the pages of the items say it after the zone; from the catalog too)
    new: frozenset[str] = frozenset()  # (the new items of the item table, for the spoiler filter: from the catalog too, so a build without it has none)
    no_upgrade: Mapping[str, str] = {}  # (who says that an item cannot be upgraded, by key: from the catalog too, so the page of such an item of a build without it names no source)
    places: Mapping[str, Sequence[tuple[str, Sequence[str]]]] = {}  # (the zones and the creatures that drop each item that has a page, for the search: from the catalog too)
    place_effects: dict[str, Any] = {}  # (the effects the catalog lists for each item that has a page)
    sources_of_items: dict[str, zones.Sources] = {}  # (every place each item that has a page comes from: the pages of the zones and the sources of an item page are made from it)
    pet_quests: Mapping[str, str] = {}  # (what the records of the quests show of each, for the Pet gear section: from the catalog and the quest table, so a build without them has none, and no quest is then a way that is easier)
    if without_item_catalog:
        sources_of_items = {key: zones.sources_of_record(records[key].get("source")) for key in keys}  # (the summary of the item table: up to three zones of each kind)
        extras: Mapping[str, Mapping[str, Any]] = {}
        icon_note = (
            "built without the item catalog (--no-item-catalog): no piece of armor has the picture of its material and no instrument is told by the catalog"
            + ("" if exalt is None else ", and the section Effects to exalt cannot say where the donors come from")
            + "; a release is not built this way"
        )
    else:
        listed = read_catalog(table, catalog)
        extras = icon_extras(table, listed, f"the catalog {catalog.name}")
        mobs = drop_mobs(table, listed)
        no_upgrade = no_upgrade_sources(table, listed)
        new = new_item_keys(listed, table, zone_aliases, quests, hand_lists)
        places = search.item_places(keys, listed)
        from trioforge.data import evidence  # (here and not at the top, for the reason read_catalog gives)

        quest_table, ambiguous = load_quest_table(quests), evidence.ambiguous_names(listed.values())
        sources_of_items = {key: zones.sources_of(listed[key], quest_table, ambiguous) for key in keys}
        for key in keys:  # (an item the catalog lists no place for, whose table does: the table's summary is what its page has always said)
            if sources_of_items[key].empty() and records[key].get("source"):
                sources_of_items[key] = zones.sources_of_record(records[key]["source"])
        place_effects = {key: listed[key].get("effects") for key in keys}
        try:
            pet_quests = petgear.quest_statuses(petgear.quest_records(quests), listed.values(), rules_obj.get("effects.raid_zones"))
        except ValueError as error:
            raise BuildError(f"the Pet gear section needs the quest table: {error}") from None
        if exalt is not None:
            donor_texts = donor_sources(data.donor_keys(exalt), listed, data.donor_access(exalt))
            check_source_column(donor_texts, (item for trio in trios for item in data.source_rows(trio)), data.donor_keys(exalt), earlier_source_columns(data.donor_keys(exalt), listed))  # (the Source column of every row of the shards and the runner-up tables)
        del listed  # (the catalog is large, and nothing below reads it)
    icons = item_icons(table, extras)  # (the pictures of the pages, the shards and the list of the browser: one rule, one call)
    check_icons(icons)
    if not without_item_catalog:
        check_armor_pictures(table, icons)
    # a page credits the wiki page its item was read from, so an item that has one needs its entry in the manifest; an item that has none (an r key) has nothing to credit
    uncredited = sorted(key for key in keys if view.has_wiki_page(records[key]) and key not in manifest.items)
    if uncredited:
        raise BuildError(f"{sources_manifest.name} has no wiki page for {len(uncredited)} item(s) with a page of their own, first {uncredited[0]}: an item page credits its wiki page")
    headers_text = render_headers(headers.read_text(encoding="utf-8"), noindex=noindex, analytics=analytics_token is not None, service=service_address if remote else None)
    no_melee = view.no_melee_roles(rules_obj)  # (the builds that score no weapon damage and no haste: a trio page marks their radios and points them to Melee damage)
    # the zones (every place the items that have a page come from) and the published best kits (what each item is worn in): the pages of items and of zones, and the files they read, are made from these two
    try:
        zone_table = zones.build_zones(sources_of_items)
        kit_index = reverse.build_index(trios)
    except (zones.ZoneError, ValueError) as error:
        raise BuildError(str(error)) from None
    raid_names = rules_obj.get("effects.raid_zones")
    new_definition = newitems.load_definition()
    alias_table = _zone_alias_table(zone_aliases)
    raid_rule = view.rule_ref(book, "effects.raid_zones")

    # the section Pet gear: the items it names are the weapons and the haste items of the pool of the kits, at each tier a trio page offers; a trio with no class that has a pet has no section and no file
    pet_facts = pets_module.checkout()
    pet_tiers = sorted({tier for trio in trios if pets_module.has_pet(trio.meta.trio, pet_facts) for tier in trio.tiers})
    try:
        pet_pool = petgear.build_pool(table, rules_obj, pet_tiers, quests=pet_quests) if pet_tiers else None
    except ValueError as error:
        raise BuildError(f"the Pet gear section cannot be made from the item table: {error}") from None

    # 2. the assets, then the pages
    engine_job = workers.later(check_engine_data, items, trios, top)  # (the engine's own readers on the item table and the bundles of the trios, which Node takes a few seconds for: with jobs it goes on while the pages are made)
    assets, files = assets_job.result()
    page_meta = SimpleNamespace(data_date=meta.data_date, game_patch=meta.game_patch, level=meta.level, data_tag=meta.data_tag)
    issues_url = _issues_url(owner)
    credit = credit_of(meta)
    level_rule = view.rule_ref(book, "level.current")
    renderer = _Renderer(
        site_url=site_url, noindex=noindex, assets=assets, partial=bool(partial), owner=owner, level_rule=level_rule, page_meta=page_meta, analytics_token=analytics_token, remote=remote, top=top
    )
    render = renderer.render

    pages: dict[str, bytes] = {}
    trio_files: list[str] = []
    live = []
    wearers: dict[str, list[tuple[str, str]]] = {}  # item key -> (slug, name) of the trios whose default answer wears it
    finder_rows: list[finder.TrioRow] = []  # (what the trio finder lists of each trio: its page and the gear numbers of its best kits)
    # the page, the card and the data files of each trio: made in this process, or (with jobs, and trios enough) by the processes that share the work, each reading its trio itself; the same bytes either way, and put into
    # the site in the order of the trios
    kit = _TrioKit(
        renderer=renderer, book=book, rules_obj=rules_obj, tables_root=tables_root, top=top, remote=remote, with_page=with_page, new=new, no_melee=no_melee, table=table, records=records,
        icons=icons, exalt=exalt, races=races, pet_pool=pet_pool, pet_facts=pet_facts, credit=credit,
    )
    if digests is not None:
        made_trios = workers.map(_trio_outputs_task, [workers.share(kit)] * len(trios), [str(results / trio.meta.slug) for trio in trios], [book.version] * len(trios), digests)
    else:
        made_trios = (kit.outputs(trio) for trio in trios)
    for trio, made in zip(trios, made_trios):
        for key in view.default_kit_keys(trio):
            wearers.setdefault(key, []).append((trio.meta.slug, view.trio_name(trio.meta.trio)))
        pages[made.page_name] = made.page
        trio_files.append(made.page_name)
        live.append(SimpleNamespace(slug=trio.meta.slug, name=made.name, level=trio.meta.level))
        finder_rows.append(made.row)
        for name, content_bytes in made.files:
            files[name] = content_bytes
    try:
        files[f"data/{data.ICONS_NAME}"] = data.site_icons_json(items, icons, credit).encode("utf-8")
        files[f"data/{newitems.SPOILERS_NAME}"] = newitems.spoilers_json(new, credit).encode("utf-8")
    except (ValueError, newitems.NewItemsError) as error:
        raise BuildError(str(error)) from None
    try:
        files[f"data/{search.SEARCH_NAME}"] = search.index_json(search.build_index(table, keys, places, new, [trio.slug for trio in live]), credit).encode("utf-8")
    except ValueError as error:  # (a trio that is not the code of a trio: said as a refusal)
        raise BuildError(str(error)) from None
    try:
        preset_book = presets.load(unweighed=presets.unweighed_stats(rules_obj))  # (what a preset sets for a build is what the page really sets: a stat the build does not weigh stays Normal)
        files[f"data/{presets.PRESETS_NAME}"] = presets.presets_json(preset_book, credit).encode("utf-8")
    except presets.PresetError as error:
        raise BuildError(str(error)) from None
    if exalt is not None and exalt.trios:
        try:
            files[f"data/{data.EFFECTS_NAME}"] = data.site_effects_json(exalt, table, credit, with_page, rules_obj.get("effects.late_level"), donor_texts).encode("utf-8")
        except ValueError as error:  # (a table of the sources of the donors that the file cannot hold: said as a refusal, in one line)
            raise BuildError(str(error)) from None

    finder_tier = max(finder.tier_of(trio) for trio in trios)
    files[finder.FILE] = finder.table_json(can_do, finder_rows, credit, finder_tier).encode("utf-8")
    pages[finder.PAGE] = render(
        "trios.html.j2",
        finder.PATH,
        title="Find a trio by what it can do · TrioForge",
        description="Filter every class trio by what it can do (heals, haste, slow, resurrection, feign death and more) and by the classes it holds, and sort by the gear totals of its published kits.",
        subject="the trio finder",
        **finder.page_context(can_do, finder_rows, finder_tier),
    )
    try:
        files[SOCIAL_DEFAULT] = cards.default_card()
    except cards.CardError as error:
        raise BuildError(f"the picture of the card of the other pages cannot be made: {error}") from None
    pages["index.html"] = render(
        "home.html.j2",
        "/",
        title="TrioForge: best gear for every class trio",
        description="Exact best-in-slot gear for every class trio, with the evidence and confidence behind every rule. A fan project.",
        subject="the home page",
        **home_context(live, content.latest_news(blocks)),
    )
    pages["rules/index.html"] = render(
        "rules.html.j2",
        "/rules/",
        title="Rules and confidence seals · TrioForge",
        description="Every rule the planner uses, with its value, source, date and confidence seal.",
        subject="the rules page",
        report="rule-correction.yml",
        book=book,
        seal_legend=[(key, label, meaning) for key, (label, meaning) in content.SEALS.items()],
        pet_rules=petgear.rules_page_rows(pet_facts),
        presets=preset_book,
        preset_rows=presets.rows(preset_book),
    )
    revisions = revision_rows([key for key in sorted(shown) if key in manifest.items], manifest, with_page, new)  # the items the trio pages show, each linked to its own page where it has one (an item page carries its own credit)
    eqlt_rows = eqlt_item_rows(sorted(key for key in manifest.eqlt if key in shown or key in with_page), manifest, with_page, new)
    pages["sources/index.html"] = render(
        "sources.html.j2",
        "/sources/",
        title="Sources and licences · TrioForge",
        description="Where the data comes from, its licences and the wiki revision of every item shown.",
        subject="the sources page",
        manifest=manifest,
        revisions=revisions,
        race_pages=race_page_rows(races),
        racials_date=races.date,
        racials_input=races.input,
        eqlt_rows=eqlt_rows,
        eqlt_name=content.EQLT_NAME,
        eqlt_site=content.EQLT_SITE,
    )
    item_files: list[str] = []
    item_kit = _ItemKit(
        renderer=renderer, records=records, defaults=table["defaults"], rules_obj=rules_obj, book=book, manifest=manifest, wearers=wearers, icons=icons, mobs=mobs, new=new, no_upgrade=no_upgrade, sources=sources_of_items,
        zone_table=zone_table, kit_index=kit_index, effects=place_effects, release=meta.data_tag,
        titles=Counter(view.item_title(records[key]["name"]) for key in keys),  # a title is a page's own: two items of one name are told apart by their keys
    )
    if workers.wants(len(keys), POOL_MIN_ITEMS):
        item_runs = _pieces(keys, workers.processes * 3)
        made_items = (page for run in workers.map(_item_pages_task, [workers.share(item_kit)] * len(item_runs), item_runs) for page in run)
    else:
        made_items = iter(item_kit.pages(keys))
    for name, page_bytes in made_items:
        pages[name] = page_bytes
        item_files.append(name)
    # the page of the search (what a visitor without the page script gets from the form of the header, and the page that shows every answer of the one with it), and the A to Z list of the items that have a page
    pages["search/index.html"] = render(
        "search.html.j2",
        "/search/",
        title="Search · TrioForge",
        description="Look for a trio, an item, a zone or a creature.",
        subject="the search page",
        canonical=False,
        noindex=True,
    )
    groups = search.item_groups(table, keys, new)
    letters = search.letter_links(groups)
    pages["items/index.html"] = render(
        "items.html.j2",
        "/items/",
        title="Items, A to Z · TrioForge",
        description="Every item that has a page on TrioForge, from A to Z, with the slot it is worn in.",
        subject="the list of items",
        group=None,
        letters=letters,
    )
    list_files = ["search/index.html", "items/index.html"]
    for group in groups:
        name = f"items/{group.letter}/index.html"
        begins = "whose names begin with no letter" if group.letter == search.OTHER else f"whose names begin with {group.label}"
        pages[name] = render(
            "items.html.j2",
            f"/items/{group.letter}/",
            title="Other items · TrioForge" if group.letter == search.OTHER else f"Items beginning with {group.label} · TrioForge",
            description=f"The items that have a page on TrioForge, {begins}, with the slot each is worn in.",
            subject=f"the list of items under {group.label}",
            group=group,
            letters=letters,
        )
        list_files.append(name)
    zone_files: list[str] = []
    zone_slugs = sorted(zone_table.zones)
    facts = {key: _zone_facts(records[key], table["defaults"], new) for key in keys}
    counts = {key: (kit_index.of(key).worn_count(), kit_index.of(key).runner_count()) for key in keys}
    zone_kit = _ZoneKit(
        renderer=renderer, zone_table=zone_table, facts=facts, counts=counts, raid_names=raid_names, new_definition=new_definition, alias_table=alias_table, raid_rule=raid_rule, release=meta.data_tag
    )
    if workers.wants(len(zone_slugs), POOL_MIN_ZONES):
        zone_runs = _pieces(zone_slugs, workers.processes * 2)
        made_zones = (page for run in workers.map(_zone_pages_task, [workers.share(zone_kit)] * len(zone_runs), zone_runs) for page in run)
    else:
        made_zones = iter(zone_kit.pages(zone_slugs))
    zone_views = []
    for zone_view, name, page_bytes in made_zones:
        zone_views.append(zone_view)
        pages[name] = page_bytes
        zone_files.append(name)
    pages["zones/index.html"] = render(
        "zones.html.j2",
        "/zones/",
        title="Zones: where the items come from · TrioForge",
        description=f"Every zone that gives, sells or starts the quest for an item, with the items that published best kits wear. {len(zone_views):,} zones.",
        subject="the index of the zones",
        page=zones.zones_page(zone_views),
        raid_rule=raid_rule,
    )
    files[f"data/{ZONE_PAGES_NAME}"] = zone_pages_json(zone_view.slug for zone_view in zone_views)
    for key in keys:
        use = kit_index.of(key)
        if use.worn or use.runner:
            files[f"data/{reverse.ITEM_USE_NAME.format(key=key)}"] = reverse.item_use_json(key, use, kit_index, credit).encode("utf-8")
    for trio in trios:
        files[f"data/{trio.meta.slug}/{reverse.MARKS_NAME}"] = reverse.trio_marks_json(trio.meta.slug, kit_index, credit).encode("utf-8")
    pages["about/index.html"] = render(
        "about.html.j2",
        "/about/",
        title="About · TrioForge",
        description="What TrioForge is, the fan-project disclaimer, privacy and how to report a problem.",
        subject="the about page",
        issues_url=issues_url,
    )
    pages["glossary/index.html"] = render(
        "glossary.html.j2",
        "/glossary/",
        title="Glossary · TrioForge",
        description="Plain words for the terms the pages use: trio, build, kit, tier, motes, exalt, seal, runner-up, difficulty and more.",
        subject="the glossary",
        terms=glossary.TERMS,
        seals=[(label, meaning) for label, meaning in content.SEALS.values()],
    )
    pages["changelog/index.html"] = render(
        "changelog.html.j2",
        "/changelog/",
        title="Changelog · TrioForge",
        description="What changed in each data and site release.",
        subject="the changelog",
        blocks=blocks,
    )
    # Pages answers an address it has no file for with this page and a 404, instead of the home page and a 200 (the answer it
    # gives a single-page app), so a data file that is missing is an error to the page code and not a web page that does not
    # parse. It is shown at whatever address was asked for, so it names no address of its own (no canonical link). Its script moves
    # an address of a trio in another order, case or form to the page of the trio, from the list of the build in the page.
    pages["404.html"] = render(
        "notfound.html.j2",
        "/404.html",
        title="Page not found · TrioForge",
        description="There is nothing at this address. Go to the home page to find a trio.",
        subject="the page-not-found page",
        canonical=False,
        **notfound_context(live),
    )

    # 3. everything else, then the budgets
    files.update(pages)
    engine_data = publish_engine_data(files, items, trios, top)
    engine_checked = engine_job.result()  # the engine's own readers on what is about to be published
    files[MANIFEST_FILE] = render_manifest(assets.engine, engine_data)
    for slug in sorted(engine_data.bundles):
        files[trio_manifest_name(slug)] = render_trio_manifest(slug, engine_data)
    files["_headers"] = headers_text.encode("utf-8")
    if service_origin is not None:
        files[WORKER_FILE] = render_proxy_worker(service_origin)
        files[ROUTES_FILE] = render_routes()
    if verification_file is not None:
        files[verification_file] = f"google-site-verification: {verification_file}".encode("ascii")  # (the one line Google expects: no page, no link to it, not in the sitemap)
    files["robots.txt"] = (
        ("User-agent: *\nDisallow: /\n") if noindex else f"User-agent: *\nAllow: /\n\nSitemap: {site_url}/sitemap.xml\n"
    ).encode("utf-8")
    if not noindex:
        urls = (
            ["/", finder.PATH]
            + [f"/trio/{t.meta.slug}/" for t in trios]
            + ["/zones/"]
            + [f"/zone/{zone_view.slug}/" for zone_view in zone_views]
            + ["/rules/", "/sources/", "/about/", "/changelog/", "/glossary/", "/items/"]
            + [f"/items/{group.letter}/" for group in groups]
            + [view.item_href(key) for key in keys]
        )
        files["sitemap.xml"] = render_sitemap(urls, site_url, lastmod)  # (the page of the search is not listed: it answers what was typed, and is no page to find)
    loaded = [assets.css.lstrip("/"), assets.boot.lstrip("/"), assets.app.lstrip("/")]
    first_load = {name: loaded for name in [*trio_files, *item_files, *list_files, *zone_files, "zones/index.html", "index.html"]}
    first_load[finder.PAGE] = loaded  # (the finder loads what every page loads: its code and its table come when it is used)
    first_load["404.html"] = [assets.css.lstrip("/"), assets.boot.lstrip("/"), assets.notfound.lstrip("/")]  # (its own script, in place of the page script)
    sizes = check_budgets(
        files,
        trio_pages=trio_files,
        first_load_assets=first_load,
        item_pages=item_files,
        entry_pages={"home": "index.html", "notfound": "404.html", "finder": finder.PAGE},
        list_pages=list_files,
        zone_pages=zone_files,
        zones_page="zones/index.html",
        jobs=jobs,
    )
    check_counter(pages, analytics_token)
    sizes.update({f"checked_{name}": count for name, count in engine_checked.items()})
    sizes["new_items"] = len(new)

    # 4. write
    _write(out, files, jobs)
    return SiteBuild(tuple(sorted(pages)), len(files), sizes, out, partial, icon_note)


@functools.wraps(_build)
def build(*args: Any, **kwargs: Any) -> SiteBuild:
    jobs = kwargs.get("jobs", 1)
    if not isinstance(jobs, int) or jobs < 1:
        raise BuildError("the number of jobs is at least 1")
    with _Workers(jobs) as workers:  # (the processes that share the work, if there are any, are stopped when the build is over, whether it made a site or stopped)
        return _build(*args, workers=workers, **kwargs)


def marker_path(out: Path) -> Path:
    """The marker file of a build folder: beside it, named after it (``site/dist`` has ``site/dist.trioforge-build``)."""
    folder = Path(os.path.abspath(out))
    if not folder.name:
        raise BuildError(f"{out} has no name to put a marker beside: give the output folder a name")
    return folder.with_name(folder.name + MARKER_SUFFIX)


def _is_link(path: str | os.PathLike[str]) -> bool:
    """Whether ``path`` is a symbolic link or, on Windows, a junction (a folder that stands for another one)."""
    return os.path.islink(path) or os.path.isjunction(path)


def _first_link(folder: Path) -> Path | None:
    """The first link under ``folder`` (in the order of the names, a folder after the files in it), found without following any."""
    with os.scandir(folder) as entries:
        for entry in sorted(entries, key=lambda e: e.name):
            if _is_link(entry.path):
                return Path(entry.path)
            if entry.is_dir(follow_symlinks=False):
                found = _first_link(Path(entry.path))
                if found is not None:
                    return found
    return None


def _write(out: Path, files: Mapping[str, bytes], jobs: int = 1) -> None:
    """Replace the output folder with the site, whole or not at all.

    The files are written into a folder beside ``out`` (``<name>.<token>.trioforge-tmp``) and that folder takes the place of the old
    output only when it is complete, so a build that stops part way (an error, or Ctrl-C) leaves the old output as it was (or none) and
    no folder that the next build would refuse as "not a TrioForge build output". The marker goes beside ``out`` before the swap, so that
    a folder in place always has one. A build that fails before the new folder has taken the place takes away a marker that it made
    itself (an empty folder of someone else's is replaced without a marker, and one left behind would vouch for whatever is put there
    next) and keeps one that was there before. A folder that holds something else is refused untouched, and so is a link: ``out``
    itself, the marker, or anything under ``out`` (a build does not follow a link and would not know what it was removing).

    ``out`` is made absolute first, without following a link: the folders and the marker beside it are named after it, and a relative
    path such as ``.`` has no name to give them. Where the platform cannot move the folder a program is working in (Windows), ``.`` is a
    BuildError like any folder that cannot be moved. The folders of the files are made first, once each, and the files are then written on ``jobs`` threads (each file is the same bytes, whoever writes it
    and when; a file that cannot be written stops the build as it always did, and the folder it was written into is removed)."""
    out = Path(os.path.abspath(out))
    marker = marker_path(out)
    if _is_link(marker):
        raise BuildError(f"{marker} is a link: the marker of a build folder is a file of its own")
    marker_was_there = os.path.lexists(marker)
    if _is_link(out):
        raise BuildError(f"{out} is a link, not a folder: give the build a folder of its own")
    if out.exists():
        if not out.is_dir():
            raise BuildError(f"{out} exists and is not a folder")
        if any(out.iterdir()) and not (marker.is_file() or (out / LEGACY_MARKER).is_file()):
            raise BuildError(f"{out} is not a TrioForge build output (there is no {marker.name} beside it); refusing to replace it")
        link = _first_link(out)
        if link is not None:
            raise BuildError(f"{out} holds a link ({link.relative_to(out).as_posix()}): remove it, or give the build a folder of its own")
    out.parent.mkdir(parents=True, exist_ok=True)
    token = secrets.token_hex(4)
    scratch = out.with_name(f"{out.name}.{token}{TEMP_SUFFIX}")
    aside = out.with_name(f"{out.name}.{token}.old{TEMP_SUFFIX}")
    scratch.mkdir()
    try:
        ordered = sorted(files.items())
        for folder in sorted({(scratch / name).parent for name, _ in ordered}):
            folder.mkdir(parents=True, exist_ok=True)

        def put(entry: tuple[str, bytes]) -> None:
            (scratch / entry[0]).write_bytes(entry[1])

        if jobs < 2 or len(ordered) < 2:
            for entry in ordered:
                put(entry)
        else:
            with concurrent.futures.ThreadPoolExecutor(max_workers=min(jobs, len(ordered))) as pool:
                for _ in pool.map(put, ordered):  # (a file that cannot be written raises here, as it did in the loop)
                    pass
        marker.write_text("A TrioForge build output. Every build replaces the folder it is named after.\n", encoding="utf-8")
        _swap(scratch, out, aside)
    except BaseException:
        # told from the disk, not from a flag: the new folder is in place if it is no longer where it was written
        in_place = not os.path.lexists(scratch)
        shutil.rmtree(scratch, ignore_errors=True)
        if not in_place and not marker_was_there:
            with contextlib.suppress(OSError):
                marker.unlink()
        raise


#: how many times a folder is moved when the system refuses it for a permission (on Windows, "Access is denied" while a program that scans or indexes the new files still holds the folder), and the seconds between the tries
SWAP_TRIES = 3
SWAP_WAIT = 1.0


def _replace(source: Path, target: Path) -> None:
    """``os.replace``, tried again, up to :data:`SWAP_TRIES` times in all with :data:`SWAP_WAIT` seconds between, when it is refused for a permission; any other failure, and the last refusal, are raised at once."""
    for attempt in range(SWAP_TRIES):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if attempt == SWAP_TRIES - 1:
                raise
            time.sleep(SWAP_WAIT)


def _swap(new: Path, out: Path, aside: Path) -> None:
    """Put the folder ``new`` in the place of ``out``: the old folder, if there is one, is moved to ``aside`` first and removed once ``new``
    has taken its place. If anything stops the swap before that, an error or an interruption (Ctrl-C), the old folder is put back and the
    stop is raised: an OSError as a BuildError, anything else as it was. Whether the old folder is out of its place is read from the disk
    (``aside`` is there and ``out`` is not), not from a note made after the move, which an interruption can come too soon for. A folder
    that a program holds open cannot be moved on Windows: that is a BuildError, and so is an old folder that cannot be put back (the
    error says where it is). An old folder that cannot be removed once ``new`` is in place does not fail the build (the new output is
    whole): one line on stderr names the folder that is left over and says it can be deleted."""

    def refused(error: OSError) -> BuildError:
        return BuildError(
            f"could not put the new build in the place of {out} ({error.strerror or error}): close whatever has the folder open and build again"
        )

    try:
        if out.exists():
            _replace(out, aside)
        _replace(new, out)
    except BaseException as error:
        if os.path.lexists(aside) and not os.path.lexists(out):
            try:
                os.replace(aside, out)
            except OSError:
                raise BuildError(f"could not put the new build in the place of {out}, and the old build could not be put back: it is in {aside}") from None
        if isinstance(error, OSError):
            raise refused(error) from None
        raise
    if os.path.lexists(aside):
        try:
            shutil.rmtree(aside)
        except OSError as error:
            # the new build is in place and whole, so this is not a failed build: the old one is only left over, and the line says where
            reason = " ".join(str(error.strerror or error).split())
            print(
                f"trioforge.site.build: warning: the old build could not be removed ({reason}); the folder {aside} is left over and can be deleted",
                file=sys.stderr,
            )


# ---- command line -----------------------------------------------------------------------------------------------------------------


def _kb(size: int) -> str:
    return f"{size / 1024:.1f} KB"


def _process_limit() -> int | None:
    """The most processes a pool can have: 61 on Windows, which is what ``ProcessPoolExecutor`` takes there whatever the computer has, and no limit elsewhere."""
    return 61 if sys.platform == "win32" else None


def default_jobs() -> int:
    """The default of ``--jobs``: the processors of this computer less two (it stays usable while it builds), at least one, and no more than the processes a pool can have."""
    jobs = max(1, (os.cpu_count() or 1) - 2)
    limit = _process_limit()
    return jobs if limit is None else min(jobs, limit)


def main(argv: Sequence[str] | None = None, *, scopes: Mapping[str, Sequence[int]] | None = None) -> int:
    """The command ``python -m trioforge.site.build``. ``scopes`` is for a caller that builds a sample (a test): the command line itself has no option
    that names a scope, so a build from it is held to the scope of a full run of each trio."""
    parser = argparse.ArgumentParser(prog="python -m trioforge.site.build", description="Build the static site.")
    parser.add_argument("--results", type=Path, default=Path("build/results"), help="the precompute's results folder")
    parser.add_argument("--out", type=Path, default=Path("site/dist"), help="the folder to write (replaced on every build)")
    parser.add_argument(
        "--noindex", action="store_true",
        help="make a preview: tell search engines not to index this build. Only a preview can be made from partial results or from tiers other than "
        "those of a full run of each trio (+0, +4 and +10, and +11 where the rules say that is the top tier; every tier for pal-mnk-ber)",
    )
    parser.add_argument("--site-url", default=DEFAULT_SITE_URL, help="the address the site is served at (canonical links)")
    parser.add_argument(
        "--owner",
        help="the GitHub account that owns the repository, for the report links (an indexable build needs it; a preview links to no repository without it)",
    )
    parser.add_argument(
        "--rules", type=Path,
        help="the rules file (default rules/rules.json). The model's tables are read from the folder that holds it when it is laid out like the checkout (rules/rules.json beside derived/client/: the checkout, or fixtures/frozen-level-50). "
        "A build in browser mode (the default) is refused unless the results are level 50 and this file is byte for byte fixtures/frozen-level-50/rules/rules.json: the browser engine is frozen (build with --engine remote)",
    )
    parser.add_argument("--sources-manifest", type=Path, help="the catalog's sources-manifest.json (default derived/)")
    parser.add_argument("--racials", type=Path, help="the racial abilities of the races, derived/racials.json (default derived/)")
    parser.add_argument("--changelog", type=Path, help="the changelog (default docs/CHANGELOG.md)")
    parser.add_argument("--headers", type=Path, help="the headers file (default site/_headers)")
    parser.add_argument(
        "--analytics-token",
        help=f"switch on page counts (Cloudflare Web Analytics): its token, 32 lower-case hex characters ({ANALYTICS_ENV} gives it when the option is not, and the option wins; a --noindex preview takes no token from "
        f"the environment, only from this option). Every page but the 404 page then carries the "
        "token as data in its head, the page script adds the counter to a page opened with no kit link, and the header policy names the two hosts of the counter. Off by default: the build has no data and no host but the site's own. The token is public, and is not committed",
    )
    parser.add_argument(
        "--google-verification",
        help=f"write the Google Search Console ownership file at the root of the site: its name, google and 16 hex digits and .html ({VERIFICATION_ENV} gives it when the option is not; the option wins). "
        "Not in the sitemap, not linked, not counted as a page. No file without it. The name is not committed",
    )
    parser.add_argument(
        "--engine", choices=ENGINES, default=DEFAULT_ENGINE,
        help="which client answers the questions that the published shards do not: browser (the default: the optimizer in the visitor's browser, which the visitor agrees to download) or remote (the kit service, "
        "which the page asks over HTTP: no worker and no WebAssembly are built, and the pages say that the items and counts a visitor enters are sent to the server)",
    )
    parser.add_argument(
        "--service-address",
        help=f"the address of the kit service of a remote build: a path of the site, which the host passes on to the service ({DEFAULT_SERVICE_ADDRESS} by default), or the origin of another site "
        "(https://service.example), which the policy of the build then names in connect-src; a build that is not a --noindex preview refuses plain http:// unless the host is a loopback address. Only with --engine remote",
    )
    parser.add_argument(
        "--service-origin",
        help="the origin of the kit service (https://service.example) that the site's own worker passes /v1 on to: the page then asks /v1 of its own origin, and the folder has _worker.js and a _routes.json that "
        "sends only /v1/* to it (every other path is a static file, as in any build); the policy names no other origin. Only with --engine remote, and not with --service-address; a build that is not a --noindex "
        "preview refuses plain http:// unless the host is a loopback address",
    )
    parser.add_argument(
        "--jobs", type=int, default=default_jobs(), metavar="N",
        help="how many threads and processes may share the work (the processors of this computer less two, and at least one by default). What is built does not depend on it: every file is the same byte for byte, "
        "and --jobs 1 is the build in one process and one thread",
    )
    catalogs = parser.add_mutually_exclusive_group()
    catalogs.add_argument(
        "--catalog", type=Path,
        help="the catalog the results were made from, for the pictures of the armor and the instruments (default derived/catalog.json); the build stops when it is not the one the results were made from",
    )
    catalogs.add_argument(
        "--no-item-catalog", action="store_true",
        help="build without the catalog: no piece of armor has the picture of its material and no instrument is told by the catalog (the build says so; a release is not built this way)",
    )
    options = parser.parse_args(argv)
    try:
        # (the settings are checked before a build is begun; an empty variable is no setting, and what is wrong is never repeated in the message)
        from_environment = options.analytics_token is None and bool(os.environ.get(ANALYTICS_ENV))
        if from_environment and options.noindex:
            # (a preview that counts says so, with the option: the environment is where a release's setting lives, and a preview built by hand in a shell that holds it would count every visit unasked)
            raise BuildError(f"a preview (--noindex) takes no token from ${ANALYTICS_ENV}: unset it, or give --analytics-token if the preview is meant to count (the value is not repeated here)")
        analytics_token = options.analytics_token if options.analytics_token is not None else (os.environ.get(ANALYTICS_ENV) or None)
        verification_file = options.google_verification if options.google_verification is not None else (os.environ.get(VERIFICATION_ENV) or None)
        if analytics_token is not None:
            analytics_token = check_analytics_token(analytics_token)
        if verification_file is not None:
            verification_file = check_verification_file(verification_file)
        result = build(
            results=options.results,
            out=options.out,
            noindex=options.noindex,
            site_url=options.site_url,
            rules=options.rules,
            sources_manifest=options.sources_manifest,
            racials=options.racials,
            changelog=options.changelog,
            headers=options.headers,
            owner=options.owner,
            scopes=scopes,
            analytics_token=analytics_token,
            verification_file=verification_file,
            engine=options.engine,
            service_address=options.service_address,
            service_origin=options.service_origin,
            jobs=options.jobs,
            **({"catalog": options.catalog} if options.catalog is not None else {}),
            **({"without_item_catalog": True} if options.no_item_catalog else {}),
        )
    except (BuildError, data.ResultsError, content.ContentError, rules_module.RulesError, OSError) as error:
        line = "; ".join(part.strip() for part in str(error).splitlines() if part.strip())
        print(f"trioforge.site.build: {line}", file=sys.stderr)
        return 2
    sizes = result.sizes
    print(f"built {len(result.pages)} pages, {result.files} files into {result.out}{' (noindex)' if options.noindex else ''}")
    print(f"page counts: {'on (Cloudflare Web Analytics; every page but the 404 page)' if analytics_token is not None else 'off'}")
    if options.engine == "remote":
        print(f"engine: remote (the kit service at {options.service_address or DEFAULT_SERVICE_ADDRESS}; no worker and no WebAssembly)")
    if options.service_origin is not None:
        print(f"service origin: {WORKER_FILE} ({_kb(sizes['worker'])}, limit {LIMITS['worker'] // 1024} KB) passes /v1/* on to {options.service_origin} ({ROUTES_FILE} sends nothing else to it)")
    if verification_file is not None:
        print("Search Console ownership file: written at the root")
    if result.icon_note:
        print(f"warning: {result.icon_note}")
    for slug in result.partial:
        print(f"warning: {slug} was built from a partial precompute run (a narrowed grid): its page has only the races and roles that were run")
    print(f"trio page HTML: {_kb(sizes['trio_html'])} raw (limit {LIMITS['trio_html'] // 1024} KB)")
    print(
        f"item pages: {sizes['item_pages']}, the largest {_kb(sizes['largest_item'])} raw (limit {LIMITS['item_html'] // 1024} KB), "
        f"{_kb(sizes['largest_item_gzip'])} gzip (limit {LIMITS['item_html_gzip'] // 1024} KB)"
    )
    print(
        f"zone pages: {sizes['zone_pages']}, the largest {_kb(sizes['largest_zone'])} raw (limit {LIMITS['zone_html'] // 1024} KB), {_kb(sizes['largest_zone_gzip'])} gzip (limit {LIMITS['zone_html_gzip'] // 1024} KB); "
        f"the index {_kb(sizes['zones_html'])} raw (limit {LIMITS['zones_html'] // 1024} KB), {_kb(sizes['zones_html_gzip'])} gzip (limit {LIMITS['zones_html_gzip'] // 1024} KB)"
    )
    print(
        f"files of the kits (fetched when the detail of an item is opened, and when a trio is chosen on a zone page): {sizes['item_use_files']} for items, the largest {_kb(sizes['largest_item_use'])} raw "
        f"(limit {LIMITS['item_use'] // 1024} KB), {_kb(sizes['largest_item_use_gzip'])} gzip (limit {LIMITS['item_use_gzip'] // 1024} KB); {sizes['marks_files']} for trios, the largest "
        f"{_kb(sizes['largest_marks'])} raw (limit {LIMITS['marks'] // 1024} KB), {_kb(sizes['largest_marks_gzip'])} gzip (limit {LIMITS['marks_gzip'] // 1024} KB)"
    )
    print(
        f"first-load JS: {_kb(sizes['first_load_js_gzip'])} gzip (limit {LIMITS['first_load_js_gzip'] // 1024} KB), "
        f"{_kb(sizes['first_load_js'])} raw (limit {LIMITS['first_load_js'] // 1024} KB); "
        f"CSS {_kb(sizes['first_load_css_gzip'])} gzip; HTML {_kb(sizes['first_load_html_gzip'])} gzip"
    )
    print(f"first load of a trio page: {_kb(sizes['first_load_gzip'])} gzip (limit {LIMITS['first_load_gzip'] // 1024} KB)")
    for label, what in ENTRY_PAGE_NAMES.items():
        print(
            f"{what}: {_kb(sizes[f'{label}_html'])} raw (limit {LIMITS[f'{label}_html'] // 1024} KB), {_kb(sizes[f'{label}_html_gzip'])} gzip (limit {LIMITS[f'{label}_html_gzip'] // 1024} KB); "
            f"first load {_kb(sizes[f'{label}_first_load_gzip'])} gzip (limit {LIMITS['first_load_gzip'] // 1024} KB)"
        )
    print(
        f"code loaded on first use ({sizes['lazy_chunks']} chunks): {_kb(sizes['lazy_js'])} raw in all (limit {LIMITS['lazy_total_js'] // 1024} KB); "
        f"the largest chunk {_kb(sizes['lazy_chunk_js'])} raw (limit {LIMITS['lazy_chunk_js'] // 1024} KB), "
        f"{_kb(sizes['lazy_chunk_js_gzip'])} gzip (limit {LIMITS['lazy_chunk_js_gzip'] // 1024} KB)"
    )
    print(f"all the script but the optimizer's: {_kb(sizes['total_js'])} raw (no budget of its own)")
    print(
        f"largest shard: {_kb(sizes['largest_shard'])} raw (limit {LIMITS['shard'] // 1024} KB), "
        f"{_kb(sizes['largest_shard_gzip'])} gzip (limit {LIMITS['shard_gzip'] // 1024} KB)"
    )
    print(
        f"largest runner-up file (one for each role, every tier in it): {_kb(sizes['largest_runnerup'])} raw (limit {LIMITS['shard'] // 1024} KB), "
        f"{_kb(sizes['largest_runnerup_gzip'])} gzip (limit {LIMITS['shard_gzip'] // 1024} KB)"
    )
    if sizes["exalt_files"]:
        print(
            f"effects to exalt (fetched once the page has shown): the shared file {_kb(sizes['effects'])} raw (limit {LIMITS['effects'] // 1024} KB), {_kb(sizes['effects_gzip'])} gzip "
            f"(limit {LIMITS['effects_gzip'] // 1024} KB); {sizes['exalt_files']} trio files, the largest {_kb(sizes['largest_exalt'])} raw, {_kb(sizes['largest_exalt_gzip'])} gzip (limit {LIMITS['exalt_gzip'] // 1024} KB)"
        )
    if sizes["pets_files"]:
        print(
            f"pet gear (fetched when the section is opened): {sizes['pets_files']:,} trio files, the largest {_kb(sizes['largest_pets'])} raw (limit {LIMITS['pets'] // 1024} KB), "
            f"{_kb(sizes['largest_pets_gzip'])} gzip (limit {LIMITS['pets_gzip'] // 1024} KB)"
        )
    print(f"list of the pictures of the items (fetched with an answer of the optimizer): {_kb(sizes['icons'])} raw (limit {LIMITS['icons'] // 1024} KB), {_kb(sizes['icons_gzip'])} gzip (limit {LIMITS['icons_gzip'] // 1024} KB)")
    print(f"list of the new items ({sizes['new_items']:,}; fetched only with the spoiler filter on): {_kb(sizes['spoilers'])} raw (limit {LIMITS['spoilers'] // 1024} KB), {_kb(sizes['spoilers_gzip'])} gzip (limit {LIMITS['spoilers_gzip'] // 1024} KB)")
    print(f"table of the trio finder (fetched when the finder or its section of a trio page is opened): {_kb(sizes['finder_table'])} raw (limit {LIMITS['finder_table'] // 1024} KB), {_kb(sizes['finder_table_gzip'])} gzip (limit {LIMITS['finder_table_gzip'] // 1024} KB)")
    print(f"presets of the control for what a kit should be good at (fetched when it is drawn): {_kb(sizes['presets'])} raw (limit {LIMITS['presets'] // 1024} KB), {_kb(sizes['presets_gzip'])} gzip (limit {LIMITS['presets_gzip'] // 1024} KB)")
    print(f"first view with its data (first load + the largest shard): {_kb(sizes['first_view_gzip'])} gzip")
    print(f"files: {sizes['files']:,} (limit {LIMITS['files']:,}; Cloudflare Pages takes 20,000)")
    print(
        f"optimizer (loaded on request): worker {_kb(sizes['engine_worker_gzip'])} gzip, client {_kb(sizes['engine_client_gzip'])} gzip, "
        f"WebAssembly {sizes['engine_wasm'] / 1_000_000:.1f} MB "
        f"(limits: {LIMITS['engine_js_gzip'] // 1024} KB gzip for both scripts, {LIMITS['engine_wasm'] // 1024 // 1024} MiB)"
    )
    print(
        f"evaluator of a shared kit (loaded for a kit link): {_kb(sizes['engine_kitvalue'])} raw (limit {LIMITS['engine_kitvalue'] // 1024} KB), "
        f"{_kb(sizes['engine_kitvalue_gzip'])} gzip (limit {LIMITS['engine_kitvalue_gzip'] // 1024} KB)"
    )
    print(
        f"optimizer data (loaded on request): item table {_kb(sizes['engine_items'])} raw, {_kb(sizes['engine_items_gzip'])} gzip "
        f"(limits {LIMITS['engine_items'] // 1024 // 1024} MB, {LIMITS['engine_items_gzip'] // 1024} KB gzip); "
        f"largest bundle {_kb(sizes['engine_bundle'])} raw (limit {LIMITS['engine_bundle'] // 1024} KB)"
    )
    print(
        f"engine data checked with the engine's own readers: {sizes['checked_records']} item records at {sizes['checked_tiers']} tiers, "
        f"{sizes['checked_bundles']} bundle{'' if sizes['checked_bundles'] == 1 else 's'} with {sizes['checked_profiles']} profiles"
    )
    print(
        f"manifests (loaded on request): {MANIFEST_FILE} {_kb(sizes['manifest'])} (limit {LIMITS['manifest'] // 1024} KB), "
        f"largest trio manifest {sizes['trio_manifest']} bytes (limit {LIMITS['trio_manifest'] // 1024} KB)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
