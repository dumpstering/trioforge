"""The class lines that a rewrite of the wiki left without Beastlord and Berserker: find the pages, write the hand list ``class_restore``.

::

    python scripts/class_restore.py --before PULL --after PULL [--tooltips PULL ...] [--date YYYY-MM-DD] [--into rules/hand-lists.json]

``--before`` and ``--after`` are two finished fetches of the wiki (``sources/eqlwiki/2026-12-12`` and ``sources/eqlwiki/2026-12-19``: ``manifest.json`` and ``raw/batch-*.json.gz``). Between the two the
wiki rewrote the ``Class:`` line of about 670 item pages from ``ALL except X Y`` to an explicit list of the classic classes, which has neither Beastlord nor Berserker (the two classes did not exist when the
pages were written, and the lists are what the old exclusion gave for the first fourteen). The rewrite was mechanical: the game's own tooltips of the items that have one say the old line was right for most of them.

The tool lists every page whose line in ``--before`` is ``ALL except ...`` and whose line in ``--after`` is exactly that line's classes without Beastlord and Berserker (and the line had one of them). A page
whose line changed in any other way (a list that keeps one of the two, a class added or taken away besides) is counted and left out: somebody wrote that line, and the wiki is taken as it is.

``--tooltips`` names fetches of EQ Legends Tools (``sources/eqlegendstools/2026-12-14``: the files ``raw/item-*.html``), later ones after earlier ones. An item that has a tooltip with a ``Class:`` line in any of them
gets the classes of the tooltip (the newest tooltip), which is the game's own word for the item, and the entry says so. Nothing is fetched: the tool reads files that are there.

Without ``--into`` the section is printed (one entry on a line) and the counts go to standard error. With ``--into FILE`` the section ``class_restore`` of that file is written in place (replaced when it is there, added
after the last section when it is not) and the file's ``version`` becomes ``--date``; the rest of the file is not touched, byte for byte. Standard library only. Exit status: 0 done, 2 an input that is missing or
cannot be read (one line on standard error).
"""

from __future__ import annotations

import argparse
import datetime
import gzip
import html
import json
import re
import sys
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

CLASS_CODES = "WAR CLR PAL RNG SHD DRU MNK BRD ROG SHM NEC WIZ MAG ENC BST BER".split()  # (the sixteen, in the order of the class ids; the catalog's own list is trioforge.classes.CLASS_CODES)
NEWER = ("BST", "BER")  # the two classes that the pages were written without
SECTION = "class_restore"
SEAL = "model"

_STATSBLOCK = re.compile(r"\|\s*statsblock\s*=(.*?)(?=\n\s*\|\s*[A-Za-z_][A-Za-z_ ]*=|\}\}\s*</onlyinclude>|\Z)", re.IGNORECASE | re.DOTALL)
_ITEMNAME = re.compile(r"\|\s*itemname\s*=([^\n|]*)", re.IGNORECASE)
_BREAK = re.compile(r"<br\b[^>]{0,200}>|\r\n|\r|\n", re.IGNORECASE)
_CLASS_KEY = re.compile(r"(?:^|\s)class\s*:\s*(.*)$", re.IGNORECASE)
_WORDS = re.compile(r"[\s,;/]+")
_TOOLTIP_NAME = re.compile(r"<h1[^>]*>(.*?)</h1>", re.IGNORECASE | re.DOTALL)
_TOOLTIP_CLASS = re.compile(r"<li>\s*Class\s*:\s*([^<]*)</li>", re.IGNORECASE)
_ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


class InputError(Exception):
    """An input that is missing or cannot be read; the message is one line."""


# ---- the pages ---------------------------------------------------------------------------------------------------------------------------------------------


def read_pull(folder: Path) -> dict[int, tuple[str, str]]:
    """The pages of a finished wiki fetch, ``{page id: (title, wikitext)}`` (a page the wiki no longer had is left out)."""
    if not (folder / "manifest.json").is_file():
        raise InputError(f"{folder}: no manifest.json (is the fetch finished?)")
    batches = sorted((folder / "raw").glob("batch-*.json.gz"))
    if not batches:
        raise InputError(f"{folder}: no raw/batch-*.json.gz")
    pages: dict[int, tuple[str, str]] = {}
    for path in batches:
        try:
            document = json.loads(gzip.decompress(path.read_bytes()))
            for page in document["pages"]:
                if page.get("missing") or not isinstance(page.get("content"), str):
                    continue
                pages[int(page["pageid"])] = (str(page.get("title") or ""), page["content"])
        except (OSError, EOFError, ValueError, KeyError, TypeError) as error:
            raise InputError(f"{path}: cannot be read ({type(error).__name__})") from None
    return pages


def item_name(title: str, content: str) -> str:
    """The name of the item: the template parameter ``itemname`` when the page has one, else the title (what the catalog builder calls the item)."""
    found = _ITEMNAME.search(content)
    name = " ".join(html.unescape(found.group(1)).split()) if found else ""
    return name or title


def class_value(content: str) -> str | None:
    """The text of the first ``Class:`` of the statsblock, with the lines that wrap after it when they hold nothing but class codes, or None when the page has no such line."""
    block = _STATSBLOCK.search(content)
    if block is None:
        return None
    parts: list[str] | None = None
    for segment in _BREAK.split(block.group(1)):
        segment = segment.strip()
        if parts is None:
            found = _CLASS_KEY.search(segment)
            if found is not None:
                parts = [found.group(1).strip()]
        elif not segment:
            continue
        elif all(word.upper() in CLASS_CODES for word in _WORDS.split(segment) if word):
            parts.append(segment)
        else:
            break
    return " ".join(parts) if parts is not None else None


def read_line(value: str | None) -> tuple[str, frozenset[str]] | None:
    """What a class line says: ``("all", every class)`` for ALL, ``("except", the rest)`` for ALL except X, ``("list", the classes)`` for a list of codes; None for a line that is none of these (a blank, NONE, a word that is no class)."""
    if value is None:
        return None
    words = [word for word in _WORDS.split(value.upper()) if word]
    if not words:
        return None
    if words[0] == "ALL":
        if len(words) == 1:
            return "all", frozenset(CLASS_CODES)
        if words[1] != "EXCEPT" or len(words) == 2 or any(word not in CLASS_CODES for word in words[2:]):
            return None
        return "except", frozenset(CLASS_CODES) - set(words[2:])
    if any(word not in CLASS_CODES for word in words):
        return None
    return "list", frozenset(words)


def ordered(classes: Iterable[str]) -> list[str]:
    return [code for code in CLASS_CODES if code in set(classes)]


def date_of(folder: Path) -> str:
    try:
        date = json.loads((folder / "manifest.json").read_text(encoding="utf-8")).get("date")
    except (OSError, ValueError, AttributeError):
        date = None
    return date if isinstance(date, str) and _ISO_DATE.fullmatch(date) else folder.name


# ---- the tooltips ------------------------------------------------------------------------------------------------------------------------------------------


def name_key(name: str) -> str:
    """A name as the two sites may spell it: lower case, letters and digits only."""
    return re.sub(r"[^a-z0-9]", "", html.unescape(name).lower())


def read_tooltips(folders: Iterable[Path]) -> dict[str, tuple[frozenset[str], str, str]]:
    """The classes the tooltips give, ``{name key: (classes, slug, the date of the fetch folder)}``: the file ``raw/item-<slug>.html`` of each folder, a later folder over an earlier one. A page with no ``Class:`` line says nothing."""
    found: dict[str, tuple[frozenset[str], str, str]] = {}
    for folder in folders:
        raw = folder / "raw"
        if not raw.is_dir():
            raise InputError(f"{folder}: no raw folder")
        for path in sorted(raw.glob("item-*.html")):
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError as error:
                raise InputError(f"{path}: cannot be read ({type(error).__name__})") from None
            name, line = _TOOLTIP_NAME.search(text), _TOOLTIP_CLASS.search(text)
            if name is None or line is None:
                continue
            meaning = read_line(html.unescape(line.group(1)).strip())
            plain = re.sub(r"<[^>]*>", "", name.group(1))
            if meaning is not None and plain.strip():
                found[name_key(plain)] = (meaning[1], path.stem.removeprefix("item-"), date_of(folder))
    return found


# ---- the entries -------------------------------------------------------------------------------------------------------------------------------------------


def find(before: Mapping[int, tuple[str, str]], after: Mapping[int, tuple[str, str]]) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """The pages that the rewrite hit, as ``{"pageid", "name", "line", "was": classes of the old line, "now": classes of the new}``, by page id, and the counts of what was seen."""
    counts = {"pages": 0, "exclusions": 0, "restorable": 0, "changed otherwise": 0, "unreadable": 0}
    found: list[dict[str, Any]] = []
    for pageid in sorted(set(before) & set(after)):
        counts["pages"] += 1
        old = read_line(class_value(before[pageid][1]))
        if old is None:
            continue
        if old[0] != "except":
            continue
        counts["exclusions"] += 1
        new = read_line(class_value(after[pageid][1]))
        if new is None:
            counts["unreadable"] += 1
            continue
        if new[0] != "list":
            continue  # (ALL, or an exclusion again: the wiki wrote the line as it means it)
        pair = old[1] & set(NEWER)
        if not pair:
            continue  # (the old line had neither: there is nothing to restore)
        if new[1] == old[1] - set(NEWER):
            counts["restorable"] += 1
            title, content = after[pageid]
            found.append({"pageid": pageid, "name": item_name(title, content), "line": old_line_text(before[pageid][1]), "was": old[1], "now": new[1]})
        elif pair - new[1]:
            counts["changed otherwise"] += 1  # (it lost one of the two or both, and something else changed too: a person wrote that line)
    return found, counts


def old_line_text(content: str) -> str:
    value = class_value(content) or ""
    return " ".join(value.split())


def entries(found: list[dict[str, Any]], *, tooltips: Mapping[str, tuple[frozenset[str], str, str]], before: str, after: str, date: str) -> tuple[list[dict[str, Any]], int]:
    """The entries of the hand list for the pages found, and how many of them a tooltip decided."""
    result = []
    by_tooltip = 0
    for page in found:
        classes = page["was"]
        note = f"The wiki line of {before} read \"{page['line']}\"; the page of {after} lists the same classes without Beastlord and Berserker."
        source = [{"kind": "public-text", "ref": f"wiki item pages of {before} and {after}"}]
        tooltip = tooltips.get(name_key(page["name"]))
        if tooltip is not None:
            by_tooltip += 1
            classes, slug, fetched = tooltip
            note += f" The game's tooltip (EQ Legends Tools, {fetched}) {'lists the classes of the earlier line' if classes == page['was'] else 'lists other classes, and decides'}."
            source.append({"kind": "url", "ref": f"https://eqlegendstools.com/items/{slug}/"})
        result.append({"key": f"w{page['pageid']}", "name": page["name"], "classes": ordered(classes), "note": note, "seal": SEAL, "source": source, "date": date})
    return result, by_tooltip


def render(section: list[dict[str, Any]]) -> str:
    """The section as the hand list holds it: the key, an opening bracket, one entry a line, the closing bracket (two spaces in, as the other sections)."""
    lines = ",\n".join("    " + json.dumps(entry, ensure_ascii=False) for entry in section)
    return f'  "{SECTION}": [\n{lines}\n  ]' if section else f'  "{SECTION}": []'


def write_into(path: Path, section: list[dict[str, Any]], date: str) -> None:
    """Put the section in the hand list's text and set its version; every other byte stays."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        raise InputError(f"{path}: cannot be read ({type(error).__name__})") from None
    block = render(section)
    existing = re.search(rf'^  "{SECTION}": (?:\[\]|\[\n.*?^  \])', text, re.MULTILINE | re.DOTALL)
    if existing is not None:
        text = text[: existing.start()] + block + text[existing.end() :]
    else:
        tail = text.rstrip()
        if not tail.endswith("}"):
            raise InputError(f"{path}: not a JSON object")
        text = tail[:-1].rstrip() + ",\n" + block + "\n}\n"
    text, changed = re.subn(r'("version":\s*")[0-9-]{10}(")', rf"\g<1>{date}\g<2>", text, count=1)
    if not changed:
        raise InputError(f"{path}: no version to set")
    json.loads(text)  # (the file stays a JSON document; a mistake of the splice is found here, not by the build)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


# ---- the command line --------------------------------------------------------------------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="class_restore.py", description="List the item pages whose class line a rewrite of the wiki left without Beastlord and Berserker, as the hand list class_restore.")
    parser.add_argument("--before", required=True, type=Path, help="the wiki fetch before the rewrite (sources/eqlwiki/2026-12-12)")
    parser.add_argument("--after", required=True, type=Path, help="the wiki fetch after it (sources/eqlwiki/2026-12-19)")
    parser.add_argument("--tooltips", type=Path, action="append", default=[], help="a fetch of EQ Legends Tools whose tooltips decide the classes of an item they list (repeat; a later one over an earlier one)")
    parser.add_argument("--date", default=datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d"), help="the date of the entries, YYYY-MM-DD (default: today in UTC)")
    parser.add_argument("--into", type=Path, help="write the section into this hand list in place (default: print it)")
    args = parser.parse_args(argv)
    try:
        if not _ISO_DATE.fullmatch(args.date):
            raise InputError("--date must be YYYY-MM-DD")
        before, after = read_pull(args.before), read_pull(args.after)
        tooltips = read_tooltips(args.tooltips)
        found, counts = find(before, after)
        section, by_tooltip = entries(found, tooltips=tooltips, before=date_of(args.before), after=date_of(args.after), date=args.date)
        if args.into is not None:
            write_into(args.into, section, args.date)
        else:
            print(render(section))
    except InputError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    print(
        f"{counts['pages']} pages in both pulls; {counts['exclusions']} said ALL except before; {counts['restorable']} listed ({by_tooltip} by a tooltip); "
        f"{counts['changed otherwise']} changed in another way (left out); {counts['unreadable']} unreadable after",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
