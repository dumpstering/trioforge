"""Quest givers from EQL Tools' quest JSON, reduced to what the evidence ladder reads.

EQL Tools (https://eqltools.com) publishes a quest JSON compiled from eqlwiki, declared CC BY-SA 4.0
(its code is not licensed and is never used here). A copy sits in ``sources/eqltools/`` (git-ignored);
this module reads it and writes ``derived/quests.json``::

    python -m trioforge.sources.eqltools_quests --in sources/eqltools/quest-items-2026-10-11.json --out derived/quests.json [--wiki-pages sources/eqlwiki/quests-2026-12-14]

``quests.json`` is ``{"provenance", "license", "attribution", "quests": [...]}`` and each quest is
``{"title", "wiki_title", "giver", "zone", "era", "rewards", "wants"}``:

* ``title`` is the quest's name and ``wiki_title`` its wiki page title when that names it differently;
* ``giver`` is the NPC who gives the quest and ``zone`` the zone that NPC stands in (null when the
  source does not say), as EQL Tools spells them: the evidence ladder maps the zone to a client zone;
* ``era`` is the wiki page's era tag written as the page parser writes it (``Kunark Era``), or null;
* ``rewards`` are the items the quest gives and ``wants`` the items it takes on hand-in.

**Quest pages of the wiki.** The quest JSON predates some quest pages (the Berserker and Beastlord epics were written on the wiki on 2026-12-13), so ``--wiki-pages DIR`` also takes a folder of the raw replies of the wiki's API
for such pages (what ``python -m trioforge.sources.eqlwiki record --out DIR "Page title" ...`` saves) and reduces each page to the same record (:func:`read_wiki_quest`): a page of the same title replaces the quest of the JSON, and
the folder is the second input of the provenance, with the hash of its files. The start zone and the quest giver come from the table at the top of a quest page (``Start Zone:`` or ``Starts In:``, and ``Quest Giver:``), or, for a page that has
none and is a checklist, from its first stage: the zone is its first heading of the fourth level and the giver the first ``Find [[...]]`` line after it. The era is the tag at the top of the page (``{{Epics Era}}``),
the rewards are the items the page transcludes (``{{:Item}}``), and the items handed in (``wants``) are left empty: a page does not list them as the JSON does.

**Redirects.** An item page links the title its editors typed, and the wiki sends some titles to another page. A recorded reply that is a redirect (``#REDIRECT [[Target]]``) is a title of the quest it leads to: it is
written into the quest's ``redirects`` (a list of titles, left out of a quest that has none), and the quest table finds the quest by it as by its own title. A chain of redirects leads to its last page; a target that
is no quest of the table gives nothing (the item stays as it was); a loop, and a redirect whose own title is the title of another quest of the table, are refused (:class:`ValueError`).

Every string is passed through the catalog's ``sanitize_text``: the source is wiki text, which is hostile
input. A file that does not declare the licence CC BY-SA 4.0 is refused. The output is written all or
nothing; an error leaves any old file as it was and ends the command with exit status 2.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import re
import sys
import urllib.parse
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import trioforge
from trioforge.data.evidence import normalize_era, title_key
from trioforge.data.jsonio import JsonFileError, load_strict, render
from trioforge.data.normalize import sanitize_text
from trioforge.sources.client_tables import commit_files, iso_date, one_line, today_utc
from trioforge.sources.eqlwiki import page_records
from trioforge.sources.itempage import plain_text

__all__ = [
    "ATTRIBUTION",
    "GENERATOR",
    "INPUT_LICENSE",
    "apply_redirects",
    "main",
    "read_quests",
    "read_wiki_quest",
    "read_wiki_quests",
    "read_wiki_redirects",
    "write_quests",
]

INPUT_LICENSE = "CC BY-SA 4.0"
GENERATOR = f"trioforge.sources.eqltools_quests {trioforge.__version__}"
ATTRIBUTION = (
    "Quest giver data compiled by EQL Tools (https://eqltools.com/sources) from eqlwiki (https://eqlwiki.com/), "
    "licensed CC BY-SA 4.0; changes: reduced to quest title, giver, giver zone, era tag, rewards and items handed in, "
    "strings sanitized."
)
MINIMUM_QUESTS = 100  # the real file has 930; fewer means a different or cut-short file
MAX_NAMES = 200  # rewards or wants kept per quest

_DATE_IN_NAME = re.compile(r"([0-9]{4}-[0-9]{2}-[0-9]{2})")
_TABLE_ROW = r"^!\s*'{{3}}\s*{label}:\s*'{{3}}\s*\n\|([^\n]*)"  # a row of the table at the top of a quest page: its header, then the value on the line after it
_ERA_TEMPLATE = re.compile(r"\{\{\s*([^{}|\n]*?[ ]era)\s*\}\}", re.IGNORECASE)
_TRANSCLUDED = re.compile(r"\{\{:\s*([^{}|\n]+?)\s*\}\}")  # an item page put into the quest page: {{:Kerasian Axe of Ire}}
_STAGE_ZONE = re.compile(r"^====\s*([^=\n]+?)\s*====\s*$", re.MULTILINE)
_FIND = re.compile(r"\bFind\s+(?:and\s+kill\s+)?\[\[([^\]|#\n]+)")
_REDIRECT_TARGET = re.compile(r"\s*#\s*redirect\s*:?\s*\[\[\s*:?([^\]|#\n]+?)\s*(?:[#|][^\]\n]*)?\]\]", re.IGNORECASE)  # #REDIRECT [[Target]], [[Target#Section]] or [[Target|label]]
MAX_PAGE_CHARS = 2_000_000


def _clean(value: Any) -> str | None:
    """Sanitized text, or None for anything that is not text or is empty once sanitized."""
    if not isinstance(value, str):
        return None
    return sanitize_text(value) or None


def _names(values: Any, *, pairs: bool = False) -> list[str]:
    """Sanitized, distinct, non-empty names in order; with ``pairs`` each value is ``[name, count]``."""
    found: list[str] = []
    if not isinstance(values, list):
        return found
    for value in values:
        if pairs:
            value = value[0] if isinstance(value, (list, tuple)) and value else None
        name = _clean(value)
        if name and name not in found:
            found.append(name)
        if len(found) >= MAX_NAMES:
            break
    return found


def _era(value: Any) -> str | None:
    text = _clean(value)
    if not text or not text.casefold().endswith(" era"):
        return None
    return normalize_era(text)


def read_quests(path: str | Path, *, minimum: int = MINIMUM_QUESTS) -> dict[str, Any]:
    """The reduced quests of one EQL Tools quest JSON: ``{"quests": [...], "skipped": n}``.

    Raises :class:`ValueError` (a one-line message, no file content) if the file is not strict JSON, does
    not declare the licence CC BY-SA 4.0, or holds fewer than ``minimum`` (:data:`MINIMUM_QUESTS`) quests.
    """
    source = Path(path)
    try:
        data = load_strict(source)
    except JsonFileError as error:
        raise ValueError(str(error)) from error
    meta = data.get("meta") if isinstance(data, dict) else None
    if not isinstance(meta, dict) or meta.get("license") != INPUT_LICENSE:
        raise ValueError(f"{source.name}: the file does not declare the licence {INPUT_LICENSE}; it is not used")
    raw = data.get("quests")
    if not isinstance(raw, list):
        raise ValueError(f"{source.name}: no list of quests")
    quests: list[dict[str, Any]] = []
    skipped = 0
    for entry in raw:
        title = _clean(entry.get("n")) if isinstance(entry, dict) else None
        if title is None:
            skipped += 1
            continue
        page = _clean(urllib.parse.unquote(entry["t"]).replace("_", " ")) if isinstance(entry.get("t"), str) else None  # (the source writes the page title as a web address does)
        quests.append(
            {
                "title": title,
                "wiki_title": page if page and page.casefold() != title.casefold() else None,
                "giver": _clean(entry.get("giver")),
                "zone": _clean(entry.get("zone")),
                "era": _era(entry.get("era")),
                "rewards": _names(entry.get("rewards")),
                "wants": _names(entry.get("want"), pairs=True),
            }
        )
    if len(quests) < minimum:
        raise ValueError(f"{source.name}: only {len(quests)} usable quests, fewer than the {minimum} a whole file has")
    quests.sort(key=lambda quest: (quest["title"].casefold(), quest["title"]))
    return {"quests": quests, "skipped": skipped}


def _table_value(content: str, label: str) -> str | None:
    found = re.search(_TABLE_ROW.format(label=label), content, re.MULTILINE | re.IGNORECASE)
    return _clean(plain_text(found.group(1))) if found else None


def read_wiki_quest(page: Mapping[str, Any]) -> dict[str, Any] | None:
    """The quest of a page of the wiki (a record of :func:`trioforge.sources.eqlwiki.page_records`), reduced to the record of the file, or None for a page that is no quest page to read (a missing page, a page
    outside the main namespace, a redirect, an empty page or one of an absurd size). Every string is sanitized. See the module docstring for where each field is read."""
    content = page.get("content")
    title = _clean(page.get("title"))
    namespace = page.get("ns")
    if page.get("missing") or title is None or not isinstance(content, str) or not content.strip() or len(content) > MAX_PAGE_CHARS or (namespace is not None and namespace != 0):
        return None
    if re.match(r"\s*#\s*redirect\b", content, re.IGNORECASE):
        return None
    giver, zone = _table_value(content, "Quest Giver"), _table_value(content, r"Start(?:s In| Zone)")  # (the wiki writes the label both ways)
    if giver is None and zone is None:  # a checklist with no table: the first stage says where the quest starts, and with whom
        heading = _STAGE_ZONE.search(content)
        if heading is not None:
            zone = _clean(plain_text(heading.group(1)))
            found = _FIND.search(content, heading.end())
            giver = _clean(plain_text(found.group(1))) if found else None
    era = None
    for tag in _ERA_TEMPLATE.findall(content[:2000]):
        era = _era(tag.strip())
        if era is not None:
            break
    rewards = _names([plain_text(name) for name in _TRANSCLUDED.findall(content)])
    return {"title": title, "wiki_title": None, "giver": giver, "zone": zone, "era": era, "rewards": rewards, "wants": []}


def read_wiki_redirect(page: Mapping[str, Any]) -> tuple[str, str] | None:
    """``(title, target)`` of a page that is a redirect (a record of :func:`trioforge.sources.eqlwiki.page_records`), or None for any other page, a missing one, or one outside the main namespace. Every string is sanitized."""
    content = page.get("content")
    title = _clean(page.get("title"))
    namespace = page.get("ns")
    if page.get("missing") or title is None or not isinstance(content, str) or len(content) > MAX_PAGE_CHARS or (namespace is not None and namespace != 0):
        return None
    found = _REDIRECT_TARGET.match(content)
    target = _clean(plain_text(found.group(1))) if found else None
    return (title, target) if target else None


def _read_folder(folder: str | Path) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """The quests and the redirects of the raw replies in ``folder`` (``*.json``, one reply of the wiki's API for each page). :class:`ValueError` (one line) for a file that is no such reply and for a folder that holds no page
    to read (neither a quest nor a redirect)."""
    root = Path(folder)
    quests: list[dict[str, Any]] = []
    redirects: dict[str, str] = {}
    for path in sorted(root.glob("*.json")):
        try:
            reply = json.loads(path.read_text(encoding="utf-8"))
            records = page_records(reply)
        except (OSError, ValueError, AttributeError, TypeError):
            raise ValueError(f"{path.name}: not a reply of the wiki's API for a page") from None
        if not records:
            raise ValueError(f"{path.name}: not a reply of the wiki's API for a page")
        for record in records:
            moved = read_wiki_redirect(record)
            if moved is not None:
                redirects.setdefault(moved[0], moved[1])
                continue
            quest = read_wiki_quest(record)
            if quest is not None:
                quests.append(quest)
    if not quests and not redirects:
        raise ValueError(f"{root.name}: no page to read")
    quests.sort(key=lambda quest: (quest["title"].casefold(), quest["title"]))
    return quests, redirects


def read_wiki_quests(folder: str | Path) -> list[dict[str, Any]]:
    """The quests of the raw replies in ``folder`` (``*.json``, one reply of the wiki's API for each page), sorted like the quests of the file. :class:`ValueError` (one line) for a file that is no such reply and for a folder
    that holds no page to read."""
    quests, _ = _read_folder(folder)
    if not quests:
        raise ValueError(f"{Path(folder).name}: no page to read")
    return quests


def read_wiki_redirects(folder: str | Path) -> dict[str, str]:
    """The redirect pages of the raw replies in ``folder``: ``{title: target title}``."""
    return _read_folder(folder)[1]


def _page_name(title: str) -> str:
    """The name the wiki gives a page: spaces for underscores, the first letter in capitals, the rest as typed (two pages whose names differ by a lower case letter are two pages)."""
    name = " ".join(title.replace("_", " ").split())
    return name[:1].upper() + name[1:]


def apply_redirects(quests: list[dict[str, Any]], redirects: Mapping[str, str]) -> list[str]:
    """Write each redirect title into the ``redirects`` of the quest it leads to, in place; the titles of the redirects that lead to no quest of ``quests`` are returned, in order.

    A chain leads to its last page (pages are told apart as the wiki tells them, :func:`_page_name`); the last page is looked up as the quest table looks a title up (:func:`trioforge.data.evidence.title_key`: by case
    and punctuation), so a redirect whose title the table finds already (``Unfortunate news`` beside the quest ``Unfortunate News``) is no news and is left out. :class:`ValueError` for a loop, and for a redirect whose
    title is another quest's. Two redirects whose titles differ only by case (``Foo quest``, ``Foo Quest``: two pages of the wiki, one key of the table) must lead to one quest: to two, the table would give the key to
    the first and say nothing, so :class:`ValueError` names both.
    """
    by_key: dict[str, dict[str, Any]] = {}
    for quest in quests:
        for title in (quest["title"], quest.get("wiki_title")):
            if title:
                by_key.setdefault(title_key(title), quest)
    moves = {_page_name(title): (title, target) for title, target in redirects.items()}
    unresolved: list[str] = []
    found: dict[int, tuple[dict[str, Any], list[str]]] = {}
    claimed: dict[str, tuple[str, str, dict[str, Any]]] = {}  # title_key of a redirect -> (its title, the page it leads to, its quest)
    for name in sorted(moves):
        title = moves[name][0]
        seen, here = [name], name
        while here in moves:
            target = _page_name(moves[here][1])
            if target in seen:
                raise ValueError(f"redirect loop: {' -> '.join([*seen, target])}")
            seen.append(target)
            here = target
        quest = by_key.get(title_key(here))
        if quest is None:
            unresolved.append(title)
            continue
        own = by_key.get(title_key(title))
        if own is not None:
            if own is not quest:
                raise ValueError(f"the redirect {title!r} to {here!r} has the title of the quest {own['title']!r}: it is no redirect to read")
            continue  # (the table finds the title already)
        other = claimed.setdefault(title_key(title), (title, here, quest))
        if other[2] is not quest:
            raise ValueError(
                f"the redirects {other[0]!r} to {other[1]!r} and {title!r} to {here!r} differ by case only, so the table has one key for them, and they lead to two quests ({other[2]['title']!r}, {quest['title']!r})"
            )
        found.setdefault(id(quest), (quest, []))[1].append(title)
    for quest, titles in found.values():
        quest["redirects"] = sorted(titles, key=lambda name: (name.casefold(), name))
    return unresolved


def _folder_sha256(folder: Path) -> str:
    """The hash of the files of a folder of replies: the name and the bytes of each, in the order of the names."""
    digest = hashlib.sha256()
    for path in sorted(folder.glob("*.json")):
        digest.update(path.name.encode("utf-8") + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _input_date(path: Path) -> str:
    """The date in the file's name (``quest-items-2026-10-11.json``), else the UTC date it was last written."""
    found = _DATE_IN_NAME.search(path.name)
    if found:
        try:
            datetime.date.fromisoformat(found.group(1))
            return found.group(1)
        except ValueError:
            pass
    return datetime.datetime.fromtimestamp(path.stat().st_mtime, datetime.timezone.utc).date().isoformat()


def write_quests(
    source: str | Path, out: str | Path, generated: str, *, input_name: str | None = None, minimum: int = MINIMUM_QUESTS, wiki_pages: str | Path | None = None
) -> dict[str, Any]:
    """Read ``source`` and write ``out`` (``derived/quests.json``) all or nothing; returns the document.

    ``input_name`` is how the input is named in the provenance (default ``sources/eqltools/<file name>``). ``wiki_pages`` is a folder of raw replies of the wiki's API for quest pages (:func:`read_wiki_quests`): each
    page gives a quest, which replaces the quest of the JSON that has its title, each redirect page is a title of the quest it leads to (:func:`apply_redirects`), and the folder is the second input of the provenance
    (``sources/eqlwiki/<its name>``).
    """
    path = Path(source)
    reduced = read_quests(path, minimum=minimum)
    inputs = [
        {
            "file": input_name or f"sources/eqltools/{path.name}",
            "sha256": _sha256(path),
            "date": _input_date(path),
        }
    ]
    if wiki_pages is not None:
        folder = Path(wiki_pages)
        pages, redirects = _read_folder(folder)
        replaced = {quest["title"].casefold() for quest in pages}
        reduced["quests"] = sorted([*(quest for quest in reduced["quests"] if quest["title"].casefold() not in replaced), *pages], key=lambda quest: (quest["title"].casefold(), quest["title"]))
        apply_redirects(reduced["quests"], redirects)
        inputs.append({"file": f"sources/eqlwiki/{folder.name}", "sha256": _folder_sha256(folder), "date": _input_date(folder)})
    document = {
        "provenance": {
            "inputs": inputs,
            "generator": GENERATOR,
            "generated": generated,
        },
        "license": INPUT_LICENSE,
        "attribution": ATTRIBUTION,
        "quests": reduced["quests"],
    }
    target = Path(out)
    commit_files(target.parent, {target.name: render(document, per_line=("quests",))}, last=target.name)
    return document


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m trioforge.sources.eqltools_quests",
        description="Reduce EQL Tools' quest JSON to derived/quests.json (quest title, giver, giver zone, era).",
    )
    parser.add_argument("--in", dest="source", required=True, type=Path, help="EQL Tools quest JSON (sources/eqltools/...)")
    parser.add_argument("--wiki-pages", type=Path, help="a folder of raw replies of the wiki's API for quest pages (sources/eqlwiki/quests-2026-12-14): the quests of those pages are added to the JSON's")
    parser.add_argument("--out", type=Path, default=Path("derived/quests.json"), help="output file")
    parser.add_argument("--date", type=iso_date, help="generation date, YYYY-MM-DD (default: today in UTC)")
    args = parser.parse_args(argv)
    try:
        document = write_quests(args.source, args.out, args.date or today_utc(), wiki_pages=args.wiki_pages)
    except (OSError, ValueError) as error:
        print(f"error: {one_line(error)}", file=sys.stderr)
        return 2
    quests = document["quests"]
    titles = sum(len(quest.get("redirects", ())) for quest in quests)
    print(
        f"{args.out.name}: {len(quests)} quests, {sum(1 for q in quests if q['zone'])} with a giver zone, "
        f"{sum(1 for q in quests if q['era'])} with an era tag" + (f", {titles} redirect{'s' if titles != 1 else ''} to a quest" if args.wiki_pages is not None else "")
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
