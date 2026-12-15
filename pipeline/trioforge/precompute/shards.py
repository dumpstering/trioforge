"""The files a precompute run writes, and how they are made.

A run keeps its work in **chunk files** and, when every chunk is done, assembles the **result files** from them. Nothing
here solves anything; it only describes, stores, checks and arranges what the solver produced.

Chunk files
===========

``<trio>/chunks/s-<evidence>-<buffs>-<role>-<setup>-t<tier>.json`` holds the solved races of one view, and
``r-<role>-t<tier>.json`` the runner-ups of one role at one tier (the chunks of a role are put into one result file, below). A chunk file is one line of JSON that ends with its own
SHA-256 (over the rest of the line) and carries the **fingerprint** of the inputs it was made from (the catalog, the seen
flags, the rules and tables, the solver options). It is written to a temporary file and renamed, so a reader sees a whole
file or none. :func:`load_chunk` reports ``ok``, ``missing`` or ``damaged`` (unreadable, cut short, edited, or made from
other inputs), and a damaged chunk is redone.

Result files (``<trio>/``)
==========================

``<evidence>-<buffs>.json`` (the **shard**), one for each of ``strict``/``wiki`` and ``own``/``group``:

=============  ===============================================================================================
``version``    the format number (1)
``trio``       the slug (``pal-mnk-ber``); ``classes`` the codes in class order
``evidence``,  the two choices of this file; ``level`` the character level
``buffs``
``data_release``, ``game_patch``, ``rules_version``   where the data comes from (the catalog's date as ``data-YYYY-MM-DD``,
               the date of the newest client file, the version of ``rules.json``)
``solver``     how every answer was made: ``canonical`` (ties resolved by the tie stage), the HiGHS options that can change an
               answer (``presolve``, ``mip_rel_gap``, ``mip_abs_gap``, ``threads``, ``random_seed``, the two feasibility
               tolerances), ``time_limit`` (null: never set), the HiGHS version and source ``revision`` and ``kept_first``, the
               number of rows of this file whose tie stage kept the first-stage kit (the optimum, with the choice among
               equal kits left to the solver; 0 when every row is canonical)
``build_options``  the builder options of every model: ``any_rule`` (``all``: an Any place takes every item that has a slot)
               and ``haste_assumed`` (null: the weapon index is taken at the haste the kit counts, see the rows); and, only when the
               rule ``haste.wear_best`` holds the kit of some builds to the highest worn haste it can use, ``wear_best_haste``: the
               sorted ids of those builds (a file made under rules that do not hold the rule has no such key)
``assumptions``  the profile choices that are not model rows: ``aa`` (Combat Stability rank and Physical Enhancement, the
               defaults) and ``deity`` (null: items locked to a deity are left out of every precomputed kit). These and ``caps``
               are the same for every race and role of the trio (:func:`trioforge.precompute.layout_facts`; the run stops if not)
``flags``      ``["strict pool empty"]`` while no item is strict; ``partial`` is true when the file does not hold every
               scenario of the grid of the run's **scope** (every race, role, setup, evidence level and buff set at the tiers
               asked for, see ``tiers``): a run that narrows only its tiers is not partial, since the tiers it was asked for are
               its scope, and one that narrows races, roles, evidence levels or buff sets, or stops at ``--limit``, is;
               ``pool`` is the number of items in this evidence level's pool
``races``      the races the run covers (every playable race in a full run, only the races of a narrowed run: the races that have
               rows) in display order, ``{"code", "legal"}``: the creation-legal ones first
``roles``, ``setups``, ``tiers``   what the file's scenarios cover (``setups`` by role). ``tiers`` is the **scope** of the run
               (+0, +4 and +10, and +11 where the top tier is 11, for a trio of the grid, every tier for the milestone trio; see
               :func:`trioforge.scope.default_tiers`; always with the tier of the default view, :func:`trioforge.scope.default_tier`: +4, or +11 where the top tier is 11): the tiers the shards, the
               runner-up files and the seals hold, and the ones the page offers. The reader holds the rows of a shard to it, and the
               runner-up files; an indexable build of the site holds the trio to the scope of a full run of it. The setups follow the
               solve pool of the file's evidence level: a level whose pool has no shield that a class of the trio can wear has no
               ``1h-shield``, so the strict files can list fewer setups than the wiki files. Each file carries its own list of
               setups, made from the rows it holds, and the reader compares none of them with another file's
``caps``       ``sheet_softcap``, ``haste``, ``resist`` and ``regen`` caps of the trio
``places``     the 22 place names a kit lists, in kit order (``EAR1``, ``EAR2``, ``FINGER1`` ...)
``items``      rows of ``items_keys``: ``key name slots tier_rule arrival source evidence deity``; ``arrival`` is a whole tier
               (4 for a drop, 0 for a quest, vendor or crafted item) or null for a summoned item: the highest tier at which a
               copy exists without merging (see :func:`arrival_tier`); only items some kit
               wears, sorted by key. ``evidence`` is the item's level (``strict`` or ``wiki``) and ``deity`` is null for
               every item of a shard (deity-locked items are never worn in a precomputed kit)
``kits``       the distinct kits: 22 indexes into ``items``, -1 for an empty place
``totals``     the distinct total vectors, in the order of ``totals_keys`` (hit points, mana and endurance as the game's stat window prints them, with the heroic points of the kit's items in them: the Amplification of
               an item at the top tier, see :mod:`trioforge.model.formulas`)
``buff_sets``  the distinct lists of the **optional** buffs the solver chose (spell ids, sorted): the buffs that are always on
               for the scenario's buff set are not listed, they follow from the buff set itself
``procs``      written only when some scenario scores a weapon proc: ``{"rows": [...], "at": [...]}``. A row is the list of the procs the hands of a kit count,
               ``[hand, effect name, donor item key, mode, value]`` (``hand`` ``P`` for the main hand and ``S`` for the off hand, ``mode`` ``n`` when the donor is the weapon
               itself and ``h`` when the effect is moved onto it from the donor, ``value`` procs a minute times the damage-equivalent of one, to four decimals: a proc
               adds ``value / 600`` to the weapon index of its hand, times the factor of the off hand), the rows are the distinct ones, and ``at`` has one entry for each scenario in the
               order of ``scenarios``: the index of its row, or -1 when no proc counts (see :mod:`trioforge.model.procs`). The reader ignores the key
``scenarios``  ``[race, role, tier, setup, kit, F, gain, totals, buffs, haste]``: ``kit``, ``totals`` and ``buffs`` index
               ``kits``, ``totals`` and ``buff_sets``; ``F`` is the value of the kit (HP-equivalents) and ``gain`` is ``F``
               minus the value of the naked character with its best buffs (both have two decimals); ``haste`` is the haste
               percent the weapon index was taken at, which is the haste the kit counts (the spell haste of its buffs plus its best worn haste, up to the cap). With the kit, the buffs
               and ``haste`` a reader can value the kit again and get ``F``. All items of a kit are at the scenario's tier.
=============  ===============================================================================================

``engine-l<level>.json`` is the **browser bundle** of the trio at the character level of the run (``engine-l50.json``): what the
browser's engine reads to rebuild any profile and to run the formulas, in the format of :func:`trioforge.export.browser.bundle`
(which documents it). It is made at the start of the run from the run's own inputs: the catalog document the run was given, and
the private seen flags it was given, merged into the pools the weapon setups of each evidence level are read from, so that its
``roles[role]["setups_by_evidence"]`` are the setups the shards have (the run stops if they differ). A pool for which a bundle cannot be made
(a shield that only some races may wear makes the setups depend on the race) is a violation of the run, and no bundle is written.
``data_release`` and ``rules_version`` are the shards' own.

``items.json`` is the **item table**, one file for the whole results folder and not for a trio (``<results>/items.json``, beside the
trio folders): every wearable of the catalog, in the format of :func:`trioforge.export.browser.items`, with the evidence levels of the
run (the catalog's own and the seen flags merged, as the pools are). Every run of every trio writes it from the same kind of inputs; a
run that finds a byte-identical file leaves it, and one that finds another replaces it whole (all or nothing) and says so in its notes,
since the files of the trios made before may then have levels that differ from the table's. Neither file says that a flag was merged.

Both files carry ``inputs``, after ``rules_version``: the **fingerprint of the inputs** of the run (:func:`trioforge.export.browser.inputs_fingerprint`),
the SHA-256 of the catalog file the run read and of the key and evidence level of every item of the table, the flags merged. It is made of what the
published table says and never of the flags (a digest of the list of flags could be tried against guesses about flags that change no level). The site
build refuses a folder in which a trio's bundle and ``items.json`` do not share one, and says which trio to run again. A run replaces the files of its trio
first (all or nothing, the defaults last) and ``items.json`` after them, so that a write that fails leaves the table as it was; a table that cannot be made
is removed, as a bundle that cannot be made is, and the run lists it among its violations.

``runnerups/<role>.json``, **one file for each role, holding every tier of the run's scope**, so that the page fetches the file
of the role once, when the runner-ups first open, and reads the tier from it (the header of a shard with ``role``, ``tiers``,
``evidence``, ``buffs`` and ``evidence_fallback``, then ``places``, ``items_keys``, ``items`` and ``views``): the swaps of the
**default assumptions** (the default evidence level, own buffs, the role's best setup) for each race at each tier. A view is
``[tier, race, setup, places]``, one for each tier in ascending order and, within it, each race in display order; ``tiers``
is the tiers of the shards, each of them has a view for every race of the run, and no tier is in the file twice. ``places``
holds, for each of the 22 places, the three best ``[item, delta]`` swaps of items that anyone can wear and, besides
them, at most one swap of an item
locked to a deity, kept only when its delta is above the best of the three (or there is none to compare with): the item is an
index into ``items``, whose row names the deity (``deity`` is null for every other item), and the delta is the exact change of
the value when only that place changes (at most 0 for an item of the solve pool, since the kit is the best there is; above 0
for a locked item that is better than the kit's pick). The entries of a place are in order of delta, so a locked swap comes
first. The candidates are the whole pool of the default evidence level and its deity-locked items, not the pruned pool; the
buffs and the assumed haste are those of the solved kit. ``items`` is one table for the file and lists only the items its entries
point at, whatever the tier. The file is held to the budget of a shard (200 KB raw and 50 KB gzip: :func:`check_budget`), which
the file of the 11 tiers of the milestone trio, the largest there is, has to keep.
``runnerups/index.json`` has the same header and ``files``, one ``{file, role, tiers, bytes, gzip, sha256}`` for each file in
order of role (``tiers`` is the same list as the file's own, ``bytes`` and ``sha256`` are those of the file as written, ``gzip`` its
size at level 9). The old single ``runnerups.json`` and the files of an earlier layout, one for each role and tier
(``<role>-<tier>.json``), are no longer written, and a run removes them.

``defaults.json``: the ``view`` (role, tier, evidence, buffs) the default answer is taken from (the **opening build** of the trio at the tier of the default view, +4 in a world of ten tiers and the top tier, +11, in a world of eleven,
:func:`trioforge.model.roles.opening_role`), ``strict_pool_empty``, the
default ``race`` (the creation-legal race with the highest total value in that view; a race that cannot be created never
wins), ``runner_up_race``, the ``margin`` between them, ``close_races`` (the creation-legal races whose value is within the rule ``defaults.race_close_pct``
of the best, the default first, in descending value; an empty list when the best race stands alone, so that the page says "close" only where it is),
its ``F`` and best ``setup``, the value of every race
(``races``), the ``flip_notes`` of the robustness solves and ``robustness`` (``done`` or ``skipped: <why>``). A flip note
says that an open rule, switched to its alternative, would put another race on top of the default view:
``"Iksar, if Iksar AC stacks inside the cap (test B17)"`` (the race, the alternative, the in-game test that settles the rule); the
list is empty when no alternative flips the best race, and while the robustness is skipped (see :mod:`trioforge.precompute.seals`).
``why`` (written when the default view has a kit): ``places``, one entry for each of the 22 places of the default race's kit in the default
view (null for an empty place), ``{"key": the item, "loss": [[term, loss, reason]...]}``. For each stat the item carries (``term``: ``AC``, ``STA``, a
regen, ``HEROIC_STR`` and the other heroic stats of an item at the top tier, ``HASTE``, a resist school or ``DAMAGE`` for the weapon) the ``loss`` is the value the kit loses when that stat alone is taken from that item,
the difference of two ``evaluate_truthful`` values as a float (0 for a stat past its cap, below 0 for a negative stat), the largest first; ``reason`` says
why a loss of 0 is 0 (``resist-cap``, ``regen-cap``, ``haste-cap``, ``haste-covered``, ``ac-softcap``, ``stat-cap``, ``step``) or is null. See :mod:`trioforge.precompute.kitwhy`.

``robust.json``: ``race`` (the default race), ``tiers`` (the sealed tiers: +4 and +10, and the tier of the default view where it is another, +11, in the tiers the grid has) and
``roles``, ``{role: {tier: {place: label}}}``: for each role at the default race (its best setup), whether the item worn in a
place holds under every variant of the judgment weights and the open rules. The label is ``robust``, or the label of the variant
that changed the pick (``AC x2``, ``Monk placement inside``; a rule's variant is named before a weight's, as it has an in-game
test). A pair of places (the ears, the wrists, the fingers, the Any places) is one slot to the module, so its two places carry the
same label. The file is written only when the robustness module is there and not switched off.

The text is JSON with no spaces; the top-level keys sit on lines of their own. The same inputs give the same bytes.

The reader: the contract with the site generator
================================================

:mod:`trioforge.site.data` is the **only** reader of these files, and it reads exactly the format above (the fixtures in
``fixtures/site/results/pal-mnk-ber`` are in it, and ``pipeline/tests/test_site_integration.py`` fails if their keys fall
behind those of a real run). Where the site was first written against other shapes, one side was changed, as follows.

=====================  =====================================  ==========================================================
what                   the file says                          changed
=====================  =====================================  ==========================================================
buff set and its ids   ``buffs`` is the name (``own`` or      the reader (the site took the list of ids for ``buffs``
                       ``group``) in every file that has one;  and the name for ``buff_set``)
                       ``buff_sets`` is the list of id lists
data release           ``data_release`` is the text           the reader (the site took an object with the tag, the
                       ``data-YYYY-MM-DD``, ``game_patch``     date and the patch)
                       is a field of its own
items, totals          rows named by ``items_keys`` and       the reader (the site took objects; rows keep a shard
                       ``totals_keys``, signed whole numbers   within its size budget); totals may be negative
arrival                a whole tier, or null for a summoned   **the writer** (it wrote the words "+0 to +4"; the site
                       item (:func:`arrival_tier`)             counts copies from a tier)
runner-ups             a swap is ``[item, delta]``, a view     the reader (the site took objects)
                       ``[tier, race, setup, places]``; the
                       delta of an item anyone can wear is at
                       most 0, that of an item that needs a
                       deity has any sign, and that swap comes
                       first
runner-up index        ``files`` is a list of ``{file, role,   the reader (the site took an object by file name)
                       tiers, bytes, gzip, sha256}``
runner-up evidence     the header names the evidence level of  the reader (the site took ``strict`` for granted);
                       the default answer: ``wiki`` while no   the page now bakes the answer of the default view
                       item is strict (``evidence_fallback``)  and says so
robust.json            ``roles``: ``{role: {tier: {place:      the reader (the site took a list of views with 22
                       label}}}``                              labels)
defaults.json          ``view``, ``runner_up_race``,           the reader (the site took ``runner_up`` and ``flips``
                       ``flip_notes``, ``setup``, ``F``        and fixed the view at one build, +4, strict, own buffs)
=====================  =====================================  ==========================================================

The two engine files are read there too, and checked against the shards: the bundle's format number, trio, level, ``data_release`` and
``rules_version``, a reassembly of its profiles and the weapon setups of each role and level; the item table's format number, release and
rules version, its records and, for every item a shard or a runner-up file shows, the name, slots, tier rule, deity and evidence level. Both are
held to the limits of the browser's own readers, to the fingerprint of their inputs (one for the folder) and to each other (the shield setup of a level
needs a shield in the table's pool of that level); and the build runs the browser's readers on what it publishes.

On top of the format the reader asks that every file come from one run (the same ``data_release``, ``game_patch`` and
``rules_version``), that the grid be complete, that the default race, its runner-up, the margin, the setup and the value agree
with the rows of the default view, and that each runner-up file and the index agree with the sizes and hashes the index lists;
see the docstring of :mod:`trioforge.site.data`. A file of a narrowed run (``partial``) is read as it is.

Size budget
===========

A shard is fetched whole when a view is switched, and the file of a role's runner-ups when the runner-ups first open, so each of
the four shards and each runner-up file is held to **200 KB raw and 50 KB gzip** (a KB is 1,000 bytes; gzip at level 9):
:func:`check_budget` measures it, and a run lists a file over either limit among its violations (the files are still written). The
totals stay inside the shard. The limits were set from the first real run of PAL/MNK/BER, where a wiki shard was about 165 KB raw
and 37 KB gzip: rows 73 KB, totals 53 to 61 KB, kits 21 to 27 KB. A runner-up file holds a view for every race at every tier of
the scope; the milestone trio's, with eleven tiers, is the largest, and the run says how large (``RunSummary.sizes``).
"""

from __future__ import annotations

import gzip
import hashlib
import json
import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path
from typing import Any

from trioforge.model.items import SLOT_GROUPS
from trioforge.sources.client_tables import commit_files

__all__ = [
    "FORMAT",
    "ITEM_KEYS",
    "PLACES",
    "SHARD_GZIP_LIMIT",
    "SHARD_NAMES",
    "SHARD_RAW_LIMIT",
    "TOTALS_KEYS",
    "ENGINE_PREFIX",
    "ITEMS_NAME",
    "LEGACY_NAMES",
    "Layout",
    "RUNNERUP_DIR",
    "arrival_tier",
    "check_budget",
    "close_races",
    "check_invariants",
    "chunk_path",
    "default_race",
    "defaults_doc",
    "dumps",
    "engine_name",
    "gzip_size",
    "item_row",
    "load_chunk",
    "render",
    "robust_doc",
    "runnerup_doc",
    "runnerup_name",
    "runnerup_path",
    "runnerup_texts",
    "shard_doc",
    "source_summary",
    "source_texts",
    "write_chunk",
    "write_files",
]

FORMAT = 1
PLACES: tuple[str, ...] = tuple(
    name if size == 1 else f"{name}{n}" for name, size in SLOT_GROUPS for n in range(1, size + 1)
)  # HEAD FACE EAR1 EAR2 NECK ... ANY1 ANY2 PRIMARY SECONDARY
ITEM_KEYS = ("key", "name", "slots", "tier_rule", "arrival", "source", "evidence", "deity")
TOTALS_KEYS = (
    "ac", "hp", "mana", "end", "haste", "atk", "fire", "cold", "magic", "poison", "disease", "hpreg", "manareg", "endreg",
)  # fmt: skip
SHARD_NAMES = tuple(f"{evidence}-{buffs}.json" for evidence in ("strict", "wiki") for buffs in ("own", "group"))
KB = 1000  # bytes
SHARD_RAW_LIMIT = 200 * KB  # the most a shard file may hold
SHARD_GZIP_LIMIT = 50 * KB  # the most it may hold gzipped
OUTPUT_NAMES = (*SHARD_NAMES, "robust.json", "defaults.json")  # the files of the trio's folder (and runnerups/, below)
RUNNERUP_DIR = "runnerups"  # the sub-folder of the runner-up files and their index
LEGACY_NAMES = ("runnerups.json",)  # result files of an earlier layout: a run removes them
ENGINE_PREFIX = "engine-l"  # the bundle of a trio and level: engine-l50.json
ITEMS_NAME = "items.json"  # the item table, one for the folder of results
SOURCE_LIMIT = 60  # characters of a source summary
PER_LINE = ("items", "kits", "totals", "buff_sets", "scenarios", "views", "files")  # lists that get one line per entry
INVARIANT_TOLERANCE = 1e-9  # relative, for the cross-scenario checks
INVARIANT_LIMIT = 20  # violations listed


def engine_name(level: int) -> str:
    """The file name of the browser bundle at a character level: ``engine-l50.json``."""
    return f"{ENGINE_PREFIX}{int(level)}.json"


def dumps(value: Any) -> str:
    """Compact strict JSON (no spaces, no NaN), the same text for the same value."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def render(doc: Mapping[str, Any]) -> str:
    """The text of a result file: the top-level keys on lines of their own, the big tables with one entry a line."""
    lines = ["{"]
    last = len(doc) - 1
    for position, (key, value) in enumerate(doc.items()):
        comma = "," if position < last else ""
        if key in PER_LINE and isinstance(value, list) and value:
            lines.append(f"{dumps(key)}:[")
            lines.extend(f"{dumps(entry)}{',' if n < len(value) - 1 else ''}" for n, entry in enumerate(value))
            lines.append(f"]{comma}")
        else:
            lines.append(f"{dumps(key)}:{dumps(value)}{comma}")
    lines.append("}")
    return "\n".join(lines) + "\n"


# ---- small texts of an item ----------------------------------------------------------------------------------------


#: The rule for who drops an item, decided here once and carried in the data (the Source column of a kit, the item table's ``source.mobs``, the page of an item; the browser draws what the table says and
#: has no rule of its own): after the zone, the creatures that drop the item there when they are one or two and their names, joined with a comma, take at most :data:`MOBS_BRACKET` characters (and
#: what the zone leaves of the :data:`SOURCE_LIMIT` of the column, so that no text is ever cut inside a name); ``various`` when there are more than two or two names are too long together; the zone alone
#: when the catalog names none, or one that does not fit. (Two thirds of the drop entries of the catalog have one creature and 78% at most two, so two names read as a name and a third would be a list.)
#: The lengths of a name and of the names together (:data:`NAME_MOST`, :data:`MOBS_BRACKET`) are counted in UTF-16 units (:func:`utf16_len`), as the browser's reader counts a string's ``length``; the column
#: (:data:`SOURCE_LIMIT`) is a Python text and counts characters, as it always did.
MOBS_NAMED = 2
MOBS_BRACKET = 44
NAME_MOST = 40  # the longest a creature name is (the wiki's notes that sit in a list of creatures are longer)
VARIOUS = "various"
#: the words that say that many creatures drop an item: in a note of the list of creatures (a note that says them makes the zone various) and, fewer of them, in the bracket at the end of an entry (a remark)
_SAYS_MANY = re.compile(r"\b(?:various|any|every|most|random|all|many|mobs|npcs)\b", re.IGNORECASE)
_REMARK_SAYS_MANY = re.compile(r"\b(?:various|any|every|most|random|all)\b", re.IGNORECASE)
#: the words that make a text a note and no name, though it says nothing of how many: what the wiki says of a place or of a doubt ("Unknown", "Ground Spawn", "Drops from low-level humanoids", "Others?")
_NOTE_WORDS = re.compile(r"\b(?:unknown|somewhere|which|who|maybe|other|others|still|confirmed|suspected|npcs?|mobs|drop(?:s|ped|ping)?|spawn(?:s|ed|ing)?)\b", re.IGNORECASE)
_SENTENCE = re.compile(r"\?|[.!;:](?: |$)")
_REMARK = re.compile(r"\s*\(([^()]*)\)\s*$")  # a bracket at the end of an entry
_DOUBT = re.compile(r"\s*\?+\s*$")  # a doubt mark at the end of an entry


def utf16_len(text: str) -> int:
    """The length of a text in UTF-16 units, which is what a JavaScript string's ``length`` counts (an emoji is two, and one character of Python)."""
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def is_creature_name(text: str) -> bool:
    """Whether a text is a creature name and not a wiki note ("?", "Various (50+)", "May drop off of any mob in The Hole.", ", room past trap", "Unknown", "Ground Spawn"): it begins with a letter, a digit or
    a backtick, is at most :data:`NAME_MOST` UTF-16 units, holds no comma and space (the names of a zone are told apart by it) and no sentence punctuation (a question mark, or a full stop, colon, semicolon or
    exclamation mark before a space or the end), and has no word that says many (various, any, every, most, random, all, many, mobs, NPCs) and none that makes it a note (unknown, somewhere, which, who,
    maybe, other, others, still, confirmed, suspected, and drop, spawn and their forms). It is judged on what :func:`read_creature` leaves of an entry."""
    return (
        bool(text)
        and (text[0].isalpha() or text[0].isdigit() or text[0] == "`")
        and utf16_len(text) <= NAME_MOST
        and ", " not in text
        and _SENTENCE.search(text) is None
        and _SAYS_MANY.search(text) is None
        and _NOTE_WORDS.search(text) is None
    )


def read_creature(entry: str) -> tuple[str | None, bool]:
    """What an entry of the catalog's list of creatures is: ``(name, says_many)``. A doubt mark and a bracket at the end are not part of the name, in whatever order they come and however many (``Chetari?``
    is Chetari, ``First Mate Morgan (?)`` and ``First Mate Morgan ?`` are First Mate Morgan, ``Dragoon M`Nyl (Classic?)`` is Dragoon M`Nyl, ``an undead sprite spook (Event mob)`` is an undead sprite spook), and
    a bracket whose words say many (various, any, every, most, random, all) makes ``says_many`` true. What is left is the name if it passes :func:`is_creature_name`; else the entry is a note, with no name, and
    it says many if it has a word that does (``Newbie Mobs``, ``almost every NPC``, ``Rare drop from most mobs``) and nothing if it does not (``Unknown``, ``Ground Spawn``, ``Drops from low-level humanoids``)."""
    says_many = False
    text = entry
    while True:
        before = text
        text = _DOUBT.sub("", text)
        remark = _REMARK.search(text)
        if remark is not None:
            says_many = says_many or _REMARK_SAYS_MANY.search(remark.group(1)) is not None
            text = text[: remark.start()]
        if text == before:
            break
    if is_creature_name(text):
        return text, says_many
    return None, says_many or _SAYS_MANY.search(text) is not None


def drop_zones(drops: Sequence[Mapping[str, Any]]) -> list[tuple[str, list[str]]]:
    """The zones of the ``sources.drops`` of a catalog item with the creatures that drop it in each, as ``(zone, creatures)``: a zone in the order it first comes (the catalog lists a zone twice
    now and then, with different creatures: those are one zone, its creatures joined, none twice, as the catalog spells them). A drop with no zone is ``""``. The creatures are the catalog's entries as
    they are, wiki notes among them: :func:`zone_mobs` tells them from names."""
    zones: dict[str, list[str]] = {}
    for drop in drops:
        mobs = zones.setdefault(drop["zone"] or "", [])
        mobs.extend(name for name in drop["npcs"] if name not in mobs)
    return list(zones.items())


def zone_mobs(zone: str, creatures: Sequence[str]) -> list[str] | int:
    """What a zone says of who drops the item there, from the catalog's entries (:func:`drop_zones`): the list of the one or two names (:func:`read_creature`) when their words fit, ``1`` for ``various`` and ``0``
    for the zone alone. Names equal but for their case are one (the first spelling is kept). A note that says many (:func:`read_creature`) makes the zone various; any other note is left out. More than
    :data:`MOBS_NAMED` names, or two that do not fit together, are various; one that does not fit, or none, leave the zone alone. What fits is :data:`MOBS_BRACKET` UTF-16 units of words, and what the zone leaves
    of the :data:`SOURCE_LIMIT` of the column (the zone, a space and two brackets, and the words); ``various`` must fit too, and when it does not (a zone of over 50 characters) the zone stands alone. This is
    the table's ``source.mobs`` entry for the zone."""
    names: list[str] = []
    says_many = False
    for entry in creatures:
        name, says = read_creature(entry)
        says_many = says_many or says
        if name is not None and name.casefold() not in {kept.casefold() for kept in names}:
            names.append(name)

    def fits(words: str) -> bool:
        return utf16_len(words) <= MOBS_BRACKET and len(zone) + len(" ()") + len(words) <= SOURCE_LIMIT

    if says_many or len(names) > MOBS_NAMED:
        return 1 if fits(VARIOUS) else 0
    if names and fits(", ".join(names)):
        return names
    return 1 if len(names) == MOBS_NAMED and fits(VARIOUS) else 0


def mob_words(mark: list[str] | int) -> str:
    """What follows the zone, from what :func:`zone_mobs` says: the names joined by a comma, ``various``, or nothing."""
    return ", ".join(mark) if isinstance(mark, list) else VARIOUS if mark else ""


def zone_text(zone: str, creatures: Sequence[str]) -> str:
    """A zone and the creatures that drop the item there (:func:`zone_mobs`, :func:`mob_words`): ``Plane of Hate (Innoruuk)``, ``Plane of Fear (various)``, ``Lower Guk`` for none."""
    words = mob_words(zone_mobs(zone, creatures))
    return f"{zone} ({words})" if words else zone


def _drop_text(zone: str, creatures: Sequence[str]) -> str:
    """The Source column's words for a drop: the rule's, with ``a drop`` for no zone. The room of the names is the column's, so :func:`_cut` cuts only a zone that is longer than the column by itself."""
    return zone_text(zone or "a drop", creatures)


def _vendor_text(vendor: Mapping[str, Any]) -> str:
    return f"vendor: {vendor['zone'] or vendor['npc']}"


def _craft_text(recipe: Mapping[str, Any]) -> str:
    return f"crafted: {recipe['container']}" if recipe["container"] else "crafted"


def _forage_text(zone: str) -> str:
    return f"Foraged in {zone}"


def _cut(text: str) -> str:
    return text if len(text) <= SOURCE_LIMIT else text[: SOURCE_LIMIT - 3] + "..."


def _texts(item: Mapping[str, Any], live: Sequence[str] | set[str] | None, drop_texts: Sequence[tuple[str | None, str]]) -> list[tuple[str, str]]:
    """The texts of :func:`source_texts` for the given texts of the drops, ``(zone, text)`` in the order of the catalog (the words of a drop are all that the rule of who drops an item changed)."""
    if live is None:
        live = {r["code"][len("live-source:"):] for r in item["evidence"]["reasons"] if r["code"].startswith("live-source:")}
    live = set(live)
    sources = item["sources"]
    quests, vendors, crafted = sources["quests"], sources["sold_by"], sources["crafted"]
    foraged = [entry["zone"] for entry in sources.get("foraged") or ()]
    labels: dict[str, str] = {}
    for entry in sources.get("quest_labels") or ():
        labels.setdefault(entry["title"], entry["label"])
    quest_texts = [("quest", f"quest: {labels.get(title, title)}") for title in quests]
    vendor_texts = [("vendor", _vendor_text(vendor)) for vendor in vendors]
    craft_texts = [("craft", _craft_text(recipe)) for recipe in crafted]
    forage_texts = [("forage", _forage_text(zone)) for zone in sorted(foraged, key=lambda zone: zone not in live)]  # (a live zone first; the sort keeps the order of the rest)
    ordered = [("drop", text) for zone, text in drop_texts if zone in live]
    for kind, found in (("quest", quest_texts), ("vendor", vendor_texts), ("craft", craft_texts), ("foraged", forage_texts)):
        if found and kind in live:
            ordered += found
    ordered += [("drop", text) for _, text in drop_texts] + quest_texts + vendor_texts + craft_texts + forage_texts
    seen: set[str] = set()
    texts: list[tuple[str, str]] = []
    for kind, text in ordered:
        text = _cut(text)
        if text not in seen:
            seen.add(text)
            texts.append((kind, text))
    return texts


def source_texts(item: Mapping[str, Any], live: Sequence[str] | set[str] | None = None) -> list[tuple[str, str]]:
    """Every source of an item, each in the words of the Source column, as ``(kind, text)`` with the kind ``drop``, ``quest``, ``vendor``, ``craft`` or ``forage``, in the order of the column's own choice:
    the first is the text :func:`source_summary` says, and the others follow in the order it would take them if the ones before were not there. No text is there twice, and each is cut to
    :data:`SOURCE_LIMIT` characters as the column's is. The words of one source are the ones the column uses (a drop is its zone and, after it, the creatures that drop it there by :func:`zone_mobs`, a quest the label its link had, a
    vendor its zone or else its name, a recipe its container, foraging its zone).

    ``live`` is as for :func:`source_summary`: the drops in a live zone come first, then, for each kind that is live (``quest``, ``vendor``, ``craft``, ``foraged``), its sources; then the drops, the quests, the
    vendors, the recipes and the foraged zones (a live zone first) that are left."""
    return _texts(item, live, [(zone, _drop_text(zone, creatures)) for zone, creatures in drop_zones(item["sources"]["drops"])])  # (a zone is one drop text, whatever the number of entries the catalog has for it)


def source_summary_of_earlier_releases(item: Mapping[str, Any], live: Sequence[str] | set[str] | None = None) -> str:
    """The Source column's text as the releases before the rule of who drops an item wrote it (up to the release of 2026-11-24): a drop is its zone and the first creature of each entry of the catalog, one
    text for each entry. The build still takes this text from the shards of those releases (``site.build.check_source_column``); this function, and that, go when the next data release is published."""
    drops = item["sources"]["drops"]
    first = [(drop["zone"], f"{drop['zone'] or 'a drop'} ({drop['npcs'][0]})" if drop["npcs"] else drop["zone"] or "a drop") for drop in drops]
    found = _texts(item, live, first)
    return found[0][1] if found else ""


def source_summary(item: Mapping[str, Any], live: Sequence[str] | set[str] | None = None) -> str:
    """A short text for where an item comes from, at most 60 characters.

    ``live`` is the set of live sources (zone names, and the kinds ``quest``, ``vendor``, ``craft`` and ``foraged``); when it is
    None the item's own ``live-source:`` evidence reasons give it. A drop in a live zone comes first, then a live quest, vendor,
    recipe or foraging; with no live source known the order is drops, quests, vendors, recipes, foraging.

    ``sources.quests`` holds the targets of the quest links (page titles); a quest is shown by the label its link had when the
    catalog has one for the title (``sources.quest_labels``), else by the title. ``sources.foraged`` (optional) lists the zones
    an item can be foraged in; the text names the first of them that is live, else the first.

    It is the first of :func:`source_texts`, which says the others as well in the same words (the site's exalt lines name every source of a donor)."""
    found = source_texts(item, live)
    return found[0][1] if found else ""


def arrival_tier(tier_rule: str, rules: Any) -> int | None:
    """The highest tier at which a copy of an item exists without merging, from where it comes: a drop at the highest fresh
    drop (``tier.max_fresh_drop``; a drop shows up at the instance difficulty, +0 up to that), a quest, vendor or crafted item
    at +0, an item that cannot be upgraded (``never``) at +0 too (it stays there), and None for a summoned item (its tier is its spell rank, so there is no tier to count copies from). The site counts
    the copies of a higher tier from this number: a copy at +k is worth 2^k of the 2^N needed."""
    if tier_rule == "drop":
        return int(rules.get("tier.max_fresh_drop"))
    if tier_rule in ("fixed0", "never"):
        return 0
    return None


def item_row(item: Mapping[str, Any], level: str, rules: Any) -> list[Any]:
    """The row of an item in the ``items`` table (:data:`ITEM_KEYS`); ``level`` is its effective evidence level."""
    return [
        item["key"], item["name"], list(item["slots"]), item["tier_rule"], arrival_tier(item["tier_rule"], rules),
        source_summary(item), level, None if item["deity"] is None else list(item["deity"]),
    ]  # fmt: skip


# ---- chunk files ---------------------------------------------------------------------------------------------------


def chunk_path(directory: Path, key: Any) -> Path:
    """The file of a solve chunk (``key`` has ``evidence buffs role setup tier``)."""
    return directory / f"s-{key.evidence}-{key.buffs}-{key.role}-{key.setup}-t{key.tier:02d}.json"


def runnerup_path(directory: Path, role: str, tier: int) -> Path:
    return directory / f"r-{role}-t{tier:02d}.json"


def _digest(body: Mapping[str, Any]) -> str:
    return hashlib.sha256(dumps(body).encode("utf-8")).hexdigest()


def write_chunk(path: Path, doc: Mapping[str, Any], fingerprint: str) -> None:
    """Write a chunk document with its fingerprint and checksum, all or nothing."""
    body = {"fingerprint": fingerprint, **doc}
    commit_files(path.parent, {path.name: dumps({**body, "sha256": _digest(body)}) + "\n"}, last=path.name)


def load_chunk(path: Path, fingerprint: str) -> tuple[dict[str, Any] | None, str]:
    """``(document, "ok")`` for a whole chunk file made from these inputs, else ``(None, "missing")`` or
    ``(None, "damaged")`` (unreadable, cut short, edited, or made from other inputs)."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None, "missing"
    except (OSError, UnicodeDecodeError):
        return None, "damaged"
    try:
        doc = json.loads(text)
    except ValueError:
        return None, "damaged"
    claimed = doc.pop("sha256", None) if isinstance(doc, dict) else None
    if not isinstance(claimed, str) or _digest(doc) != claimed or doc.get("fingerprint") != fingerprint:
        return None, "damaged"
    return doc, "ok"


# ---- what the result files are made from -----------------------------------------------------------------------


@dataclass
class Layout:
    """What the result files share. ``solver`` and ``build_options`` are the records of how the answers were made (see the
    module docstring), as are ``assumptions``; ``races`` is ``[(code, creation_legal)]`` in display order, of the races that were
    run; ``roles``, ``setups`` (by role) and ``tiers`` are those of the grid that was run (``setups`` are those of all the evidence
    levels together, in the order of :data:`trioforge.model.weapons.SETUPS`; a shard lists those it has rows for; ``tiers`` is the
    run's scope); ``expected`` is the number of scenarios of the **full grid of the scope** for each ``(evidence, buffs)`` (every
    race, role and setup at the tiers asked for): a shard with fewer is partial; ``item_rows`` maps an item key to its table row."""

    trio: str
    classes: tuple[str, ...]
    level: int
    data_release: str
    game_patch: str
    rules_version: str
    solver: dict[str, Any]
    build_options: dict[str, Any]
    assumptions: dict[str, Any]
    races: list[tuple[str, bool]]
    roles: list[str]
    setups: dict[str, list[str]]
    tiers: list[int]
    caps: dict[str, Any]
    pools: dict[str, int]
    default_evidence: str
    expected: dict[tuple[str, str], int]
    item_rows: dict[str, list[Any]]
    flags: list[str] = field(default_factory=list)

    def header(self) -> dict[str, Any]:
        return {
            "version": FORMAT, "trio": self.trio, "classes": list(self.classes), "level": self.level,
            "data_release": self.data_release, "game_patch": self.game_patch, "rules_version": self.rules_version,
        }  # fmt: skip

    def race_index(self) -> dict[str, int]:
        return {code: n for n, (code, _) in enumerate(self.races)}

    def legal_races(self) -> tuple[str, ...]:
        """The races that can be created at character creation, **sorted**. A set of them would be handed out in the order of the
        string hashes of the process, which is another one for every process, and whatever came to depend on that order would write
        another file on another run (tests/test_precompute_determinism.py runs the flip notes under several hash seeds)."""
        return tuple(sorted(code for code, ok in self.races if ok))


def _rounded(value: float) -> float:
    number = round(value, 2)
    return 0.0 if number == 0 else number  # never "-0.0"


def _item_table(layout: Layout, keys: set[str]) -> tuple[list[list[Any]], dict[str, int]]:
    ordered = sorted(keys)
    return [layout.item_rows[key] for key in ordered], {key: n for n, key in enumerate(ordered)}


def shard_doc(
    layout: Layout, evidence: str, buffs: str, results: Mapping[Any, Mapping[str, Any]],
    bases: Mapping[tuple[str, str, str], float],
) -> dict[str, Any]:
    """The shard of ``(evidence, buffs)`` from the chunk documents ``results`` (``{chunk key: document}``).

    ``bases`` is the value of the naked character, by ``(race, role, buffs)``, for the gain."""
    race_at = layout.race_index()
    role_at = {role: n for n, role in enumerate(layout.roles)}
    rows = []
    for key, doc in results.items():
        if key.evidence == evidence and key.buffs == buffs:
            rows.extend((race_at[r["race"]], role_at[key.role], key.tier, layout.setups[key.role].index(key.setup), key, r) for r in doc["rows"])
    rows.sort(key=lambda row: row[:4])
    kept_first = sum(1 for *_, row in rows if row.get("tie") == "kept-first")
    played = {(key.role, key.setup) for _, _, _, _, key, _ in rows}  # a level can have fewer setups than another (the strict pool has no shield)
    worn = {k for *_, row in rows for k in row["kit"] if k is not None}
    items, item_at = _item_table(layout, worn)
    kits: dict[tuple[int, ...], int] = {}
    totals: dict[tuple[int, ...], int] = {}
    buff_sets: dict[tuple[int, ...], int] = {}
    proc_rows: dict[str, int] = {}
    proc_at: list[int] = []
    scenarios = []
    for _, _, _, _, key, row in rows:
        records = row.get("procs")
        proc_at.append(proc_rows.setdefault(dumps(records), len(proc_rows)) if records else -1)
        kit = tuple(item_at[k] if k is not None else -1 for k in row["kit"])
        total = tuple(row["totals"])
        gain = row["F"] - bases[(row["race"], key.role, buffs)]
        scenarios.append([
            row["race"], key.role, key.tier, key.setup, kits.setdefault(kit, len(kits)), _rounded(row["F"]), _rounded(gain),
            totals.setdefault(total, len(totals)), buff_sets.setdefault(tuple(row["buffs"]), len(buff_sets)), row["haste"],
        ])  # fmt: skip
    doc = {
        **layout.header(), "evidence": evidence, "buffs": buffs, "solver": {**layout.solver, "kept_first": kept_first},
        "build_options": dict(layout.build_options), "assumptions": dict(layout.assumptions), "flags": list(layout.flags), "partial": len(rows) != layout.expected[(evidence, buffs)], "pool": layout.pools[evidence],
        "races": [{"code": code, "legal": legal} for code, legal in layout.races], "roles": list(layout.roles),
        "setups": {role: [s for s in layout.setups[role] if (role, s) in played] for role in layout.roles}, "tiers": list(layout.tiers),
        "caps": layout.caps, "places": list(PLACES), "items_keys": list(ITEM_KEYS), "items": items,
        "kits": [list(kit) for kit in kits], "totals_keys": list(TOTALS_KEYS), "totals": [list(t) for t in totals],
        "buff_sets": [list(ids) for ids in buff_sets], "scenarios": scenarios,
    }  # fmt: skip
    if proc_rows:  # (only a run in which a proc counts has the key: the result files of a pool with no proc are as they were)
        doc["procs"] = {"rows": [json.loads(text) for text in proc_rows], "at": proc_at}
    return doc


def runnerup_name(role: str) -> str:
    """The name of a build's runner-up file, relative to the folder of the trio: ``runnerups/tank.json``."""
    return f"{RUNNERUP_DIR}/{role}.json"


def _runnerup_header(layout: Layout) -> dict[str, Any]:
    return {
        **layout.header(), "evidence": layout.default_evidence, "buffs": "own",
        "evidence_fallback": layout.default_evidence != "strict",
    }  # fmt: skip


def runnerup_doc(layout: Layout, role: str, chunk_docs: Mapping[int, Mapping[str, Any]]) -> dict[str, Any]:
    """The runner-up file of one ``role`` from its runner-up chunk documents by tier (``{tier: document}``): every tier of the run in one file,
    with one item table. The tiers of ``chunk_docs`` are those of the run (:attr:`Layout.tiers`): a role with a tier fewer or more is a ``ValueError``,
    since the file would not be the file of the run's scope."""
    if sorted(chunk_docs) != list(layout.tiers):
        raise ValueError(
            f"the runner-ups of the {role} role are for the tiers {sorted(chunk_docs)}, and the scope of the run is {list(layout.tiers)}: "
            "the file of a role holds every tier of the run, and no other"
        )
    race_at = layout.race_index()
    entries = [
        (tier, view) for tier in layout.tiers for view in sorted(chunk_docs[tier]["views"], key=lambda view: race_at[view["race"]])
    ]  # fmt: skip
    keys = {key for _, view in entries for place in view["places"] for key, _ in place}
    items, item_at = _item_table(layout, keys)
    rows = [
        [tier, view["race"], view["setup"], [[[item_at[key], _rounded(delta)] for key, delta in place] for place in view["places"]]]
        for tier, view in entries
    ]  # fmt: skip
    return {
        **_runnerup_header(layout), "role": role, "tiers": list(layout.tiers), "places": list(PLACES), "items_keys": list(ITEM_KEYS),
        "items": items, "views": rows,
    }  # fmt: skip


def runnerup_texts(layout: Layout, chunk_docs: Mapping[tuple[str, int], Mapping[str, Any]]) -> dict[str, str]:
    """The runner-up files and their index, as ``{name: text}`` (names from :func:`runnerup_name`, then ``runnerups/index.json``), from the
    runner-up chunk documents ``{(role, tier): document}``: one file for each role, with every tier of the run in it.

    The index lists each file with the size and SHA-256 of the text as it will be written (UTF-8, ``render``'s own newlines), in order of
    role. No documents give no texts, not even an index."""
    role_at = {role: n for n, role in enumerate(layout.roles)}
    by_role: dict[str, dict[int, Mapping[str, Any]]] = {}
    for (role, tier), doc in chunk_docs.items():
        by_role.setdefault(role, {})[tier] = doc
    texts: dict[str, str] = {}
    files = []
    for role in sorted(by_role, key=lambda role: role_at[role]):
        text = render(runnerup_doc(layout, role, by_role[role]))
        data = text.encode("utf-8")
        texts[runnerup_name(role)] = text
        files.append({
            "file": f"{role}.json", "role": role, "tiers": list(layout.tiers), "bytes": len(data), "gzip": gzip_size(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        })  # fmt: skip
    if files:
        texts[f"{RUNNERUP_DIR}/index.json"] = render({**_runnerup_header(layout), "files": files})
    return texts


def close_races(ranked: Sequence[str], values: Mapping[str, float], close_pct: Any) -> list[str]:
    """The races of ``ranked`` (in descending value) whose value is within ``close_pct`` percent of the best one's: ``value >= (100 - close_pct) / 100 x best``, in exact
    arithmetic on the decimals the values are written as. Two races or more make a list, the best first; a best race that stands alone (or a best of no value above 0) gives an empty list."""
    if len(ranked) < 2 or values[ranked[0]] <= 0:
        return []
    best, share = Fraction(str(values[ranked[0]])), (100 - Fraction(str(close_pct))) / 100
    close = [race for race in ranked if Fraction(str(values[race])) >= share * best]
    return close if len(close) >= 2 else []


def default_race(
    values: Mapping[str, float], legal: Collection[str], order: Sequence[str], close_pct: Any
) -> dict[str, Any] | None:
    """The default race: the race that can be created with the highest value, the runner-up, the margin and the races that are close to it.

    ``values`` is the value of each race, ``legal`` the races that can be created at character creation (only asked about, never listed: pass :meth:`Layout.legal_races`) and
    ``order`` the display order, which decides a tie. Only the races that can be created take part: a race that cannot be created is never the default, never the runner-up
    and never named as close, whatever its value (the page offers only races a reader can create). So the default is the best race that can be created, which is not the best
    race overall when that one cannot be created, and the margin is its lead over the next race that can be created.

    ``close`` lists the races that can be created whose value is within ``close_pct`` percent (the rule ``defaults.race_close_pct``) of the best of them: the window is measured
    from the best race that can be created, not from the best race overall. They come in descending value (the display order on a tie), the default first; the list is empty
    when the best race that can be created stands alone, and when its value is not above 0. None when no race that can be created has a value; the runner-up and the margin are
    None when only one does."""
    ranked = sorted((race for race in order if race in legal and race in values), key=lambda race: (-values[race], order.index(race)))
    if not ranked:
        return None
    close = close_races(ranked, values, close_pct)
    if len(ranked) == 1:
        return {"race": ranked[0], "runner_up": None, "margin": None, "close": close}
    return {"race": ranked[0], "runner_up": ranked[1], "margin": values[ranked[0]] - values[ranked[1]], "close": close}


def defaults_doc(
    layout: Layout, *, view: Mapping[str, Any], per_race: Mapping[str, tuple[float, str]], strict_empty: bool,
    robustness: str, flip_notes: Sequence[str] = (), why: Sequence[Any] | None = None, close_pct: Any,
) -> dict[str, Any]:
    """``defaults.json``: ``per_race`` maps a race to its value and best setup in the default view (the opening build of the trio: ``view.role``). ``close_pct`` is
    the rule ``defaults.race_close_pct``: ``close_races`` lists the races within that percent of the best, the default first, or is empty when the best stands alone.
    ``why`` (the 22 places of :func:`trioforge.precompute.kitwhy.default_why`) is written as ``why.places`` when given."""
    order = [code for code, _ in layout.races]
    choice = default_race({race: value for race, (value, _) in per_race.items()}, layout.legal_races(), order, close_pct)
    doc = {
        **layout.header(), "view": dict(view), "strict_pool_empty": strict_empty,
        "race": choice["race"] if choice else None, "runner_up_race": choice["runner_up"] if choice else None,
        "margin": None if not choice or choice["margin"] is None else _rounded(choice["margin"]),
        "close_races": list(choice["close"]) if choice else [],
        "F": _rounded(per_race[choice["race"]][0]) if choice else None,
        "setup": per_race[choice["race"]][1] if choice else None,
        "races": [
            {"race": code, "legal": ok, "F": _rounded(per_race[code][0]), "setup": per_race[code][1]}
            for code, ok in layout.races if code in per_race
        ],
        "flip_notes": list(flip_notes), "robustness": robustness,
    }  # fmt: skip
    if why is not None:
        doc["why"] = {"places": list(why)}
    return doc


def robust_doc(layout: Layout, race: str, labels: Mapping[str, Mapping[int, Mapping[str, str]]]) -> dict[str, Any]:
    """``robust.json``: ``labels[role][tier]`` maps a place to ``robust`` or a label, at the default race."""
    tiers = sorted({tier for by_tier in labels.values() for tier in by_tier})
    return {
        **layout.header(), "race": race, "tiers": tiers,
        "roles": {role: {str(tier): dict(by_tier[tier]) for tier in sorted(by_tier)} for role, by_tier in labels.items()},
    }  # fmt: skip


# ---- the size budget ---------------------------------------------------------------------------------------------


def gzip_size(data: bytes) -> int:
    """The bytes of ``data`` gzipped at level 9."""
    return len(gzip.compress(data, 9, mtime=0))


def check_budget(name: str, data: bytes) -> list[str]:
    """The ways a shard file of the text ``data`` is over its budget (see the module docstring); empty when it fits.

    Each text starts with ``name``, so a caller can list them as violations."""
    problems = []
    raw = len(data)
    if raw > SHARD_RAW_LIMIT:
        problems.append(f"{name} is {raw:,} bytes raw, over the {SHARD_RAW_LIMIT:,}-byte budget")
    packed = gzip_size(data)
    if packed > SHARD_GZIP_LIMIT:
        problems.append(f"{name} is {packed:,} bytes gzip, over the {SHARD_GZIP_LIMIT:,}-byte budget")
    return problems


# ---- invariants ------------------------------------------------------------------------------------------------


def check_invariants(
    values: Mapping[tuple[str, str, str, str, int, str], float], bases: Mapping[tuple[str, str, str], float], *, slack: float = 0.0,
    held: Collection[str] = (), counted: Mapping[tuple[str, str, str, str, int, str], tuple[Any, Any]] | None = None,
) -> list[str]:
    """The violations of what must hold across scenarios (a list of texts; empty is good).

    ``values`` maps ``(evidence, buffs, role, setup, tier, race)`` to the value of the best kit and ``bases`` maps
    ``(race, role, buffs)`` to the naked character's value. The best kit is never worth less than:

    * the same scenario one tier lower (every item only grows, and gets lighter);
    * the same scenario with strict evidence instead of wiki (the strict pool is part of the wiki pool);
    * the same scenario with own buffs instead of group buffs (the group set offers every own buff);
    * the empty kit (it is always allowed).

    **Under the rule ``haste.wear_best``** a build that swings a weapon (``held``: the ids of the builds the rule holds, which a shard records as ``build_options.wear_best_haste``) is held to the highest worn haste H* of
    the program of each scenario, so each claim is looked at again:

    * *one tier lower* still follows. Every item that has any haste gains the same flat amount a tier, so the highest worn haste and the haste of the lower tier's best kit rise together: that kit, worn at the higher tier, counts at
      least what the bar of the higher tier asks (the order of the haste items does not change, and the room under the cap does not depend on the tier), and is worth at least what it was, since every item only grows.
    * *own buffs against group buffs* still follows. The group set holds every own buff, so its spell haste is no lower and the room under the cap no higher than the own set's: the kit of the own scenario, with the same buffs, counts
      at least what the bar of the group scenario asks (that bar is no higher: it is the highest worn haste under a room that is no larger), so it is a kit of the group scenario, worth no more than the best one.
    * *strict against wiki* no longer follows for a held build. The wiki pool can hold a higher haste item than the strict pool, which raises its H* and so its bar, and a kit of the strict pool that wears less haste is no kit of the wiki program,
      so its best kit can be worth less than the strict one. The claim is made only where it still follows: the two kits count **the same spell haste and the same worn haste** (``counted`` maps the key of a scenario to the pair
      ``(spell haste counted, worn haste counted)`` of its kit). Then the strict kit meets the wiki program's bar (the wiki kit counts what it counts, and meets it) and is one of its kits, so the wiki value is no less. With no pair for either
      of the two (a caller that has only the values: the rows of a shipped shard hold the total of haste counted and the buffs' ids, not the spell haste or the worn haste on their own) no claim is made for a held build. A build that is not held is judged as before.
    * *never below the empty kit* is no theorem under the rule: the empty kit does not meet the bar when a haste item can count, so what bounds the best kit from below is the kit that wears only what the bar needs, which is never worth
      less than the empty one unless an item can lower the value (the Monk's bonus falls with the worn weight). It stays as a check that should never fire, and a violation of it for a held build is a sign to look at, not a proof of a fault.

    A shortfall of a few float units is no violation. ``slack`` is an absolute amount more that a value may fall short by: the check of a release
    reads the values of the shards, which keep two decimals (a value and the same value from another solve can round a hundredth apart), and gives
    the slack of that rounding."""
    problems: list[str] = []
    held = frozenset(held)

    def short(low: float, high: float) -> bool:
        return low < high - INVARIANT_TOLERANCE * max(1.0, abs(high)) - slack

    def add(text: str) -> None:
        if len(problems) < INVARIANT_LIMIT:
            problems.append(text)

    def claimed(strict: tuple[str, str, str, str, int, str], wiki: tuple[str, str, str, str, int, str]) -> bool:
        """Whether strict against wiki is claimed for these two scenarios: always for a build that is not held; for a held one only where the two kits count the same spell haste and the same worn haste."""
        if strict[2] not in held:
            return True
        pairs = counted or {}
        return strict in pairs and wiki in pairs and tuple(pairs[strict]) == tuple(pairs[wiki])

    by_tier: dict[tuple, list[tuple[int, float]]] = {}
    for key, value in sorted(values.items()):
        evidence, buffs, role, setup, tier, race = key
        by_tier.setdefault((evidence, buffs, role, setup, race), []).append((tier, value))
        if (race, role, buffs) in bases and short(value, bases[(race, role, buffs)]):
            add(f"below the empty kit: {key} is worth {value!r}, the naked character {bases[(race, role, buffs)]!r}")
        if evidence == "strict" and ("wiki", buffs, role, setup, tier, race) in values:
            wiki_key = ("wiki", buffs, role, setup, tier, race)
            wiki = values[wiki_key]
            if short(wiki, value) and claimed(key, wiki_key):
                add(f"strict above wiki: {key} is worth {value!r}, with wiki evidence {wiki!r}")
        if buffs == "own" and (evidence, "group", role, setup, tier, race) in values:
            group = values[(evidence, "group", role, setup, tier, race)]
            if short(group, value):
                add(f"own above group buffs: {key} is worth {value!r}, with group buffs {group!r}")
    for key, series in by_tier.items():
        for (lower, low_value), (upper, high_value) in zip(series, series[1:]):
            if short(high_value, low_value):
                add(f"value falls with the tier: {key} is worth {low_value!r} at +{lower} and {high_value!r} at +{upper}")
    return problems


# ---- writing -------------------------------------------------------------------------------------------------


def write_files(directory: Path, docs: Mapping[str, Mapping[str, Any] | str]) -> list[Path]:
    """Write the result files ``docs`` (``{file name: document or text}``) into ``directory``, and remove the result files of
    an earlier run that this one does not write. Returns the paths written, in the order of ``docs``.

    A name may start with ``runnerups/``. That folder is written first, all or nothing with its ``index.json`` last, then the
    files of the folder of the trio, all or nothing with ``defaults.json`` last. Removed afterwards: a shard, ``robust.json``
    or ``defaults.json`` that is not in ``docs``, the old ``runnerups.json``, and the runner-up files that are not in
    ``docs`` (the folder too when it is left empty). A bundle of the engine (``engine-l<level>.json``) of another level than the
    one written is a stale result file too."""
    folders: dict[str, dict[str, str]] = {"": {}}
    for name, doc in docs.items():
        folder, _, leaf = name.rpartition("/")
        folders.setdefault(folder, {})[leaf] = doc if isinstance(doc, str) else render(doc)
    for folder, texts in folders.items():
        if folder:
            (directory / folder).mkdir(parents=True, exist_ok=True)
            commit_files(directory / folder, texts, last="index.json")
    commit_files(directory, folders[""], last="defaults.json")
    for name in (*OUTPUT_NAMES, *LEGACY_NAMES):
        if name not in docs:
            (directory / name).unlink(missing_ok=True)
    for path in directory.glob(f"{ENGINE_PREFIX}*.json"):
        if path.name not in docs:
            path.unlink()
    runnerups = directory / RUNNERUP_DIR
    if runnerups.is_dir():
        for path in runnerups.glob("*.json"):
            if f"{RUNNERUP_DIR}/{path.name}" not in docs:
                path.unlink()
        if not any(runnerups.iterdir()):
            runnerups.rmdir()
    return [directory / name for name in docs]
