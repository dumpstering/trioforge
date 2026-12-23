"""Make the site's pixel art from the artist's files: a maintainer's tool, not part of the build or of CI.

::

    python scripts/art_process.py SOURCE_FOLDER

``SOURCE_FOLDER`` holds the files the artist made (the manifest names them; no path of any computer is written to the repository). The committed manifest,
``pipeline/trioforge/site/static/art/manifest.json``, lists each asset that the site uses: the source file, its kind, its true size and what to do to it. The
script writes, beside the manifest, one optimised PNG for each asset and ``art.css`` (what the stylesheet imports: the address of each picture as a custom
property, and a class for each sprite). It reads the artist's files and never changes them. Add art by adding it to the manifest and running the script
again; an asset that is not in the manifest is not in the site, and the stylesheet and the pages work without it.

It needs Pillow, which the project does not require (run it with a Python that has it): ``python -m pip install Pillow`` in a scratch environment.

For each asset the script

* finds the whole-number scale the source was enlarged by (the largest ``s`` for which shrinking by ``s`` with nearest neighbour and enlarging again gives back
  every pixel; 1 for a picture that was never enlarged), checks it against the true size of the manifest, and shrinks the picture to it;
* keys the background out: every pixel of the exact background colour that can be reached from the border through pixels of that colour becomes transparent
  (an exact match, never a tolerance: the art has no anti-aliasing; a pixel of the same colour inside the picture stays);
* for a strip, cuts the frames the manifest keeps out of the grid of the sheet and writes them as one horizontal strip;
* crops to the smallest box that holds every kept pixel of every kept frame, when the manifest says ``"crop": "auto"`` (one box for all the frames, so that
  they stay aligned), or to the box the manifest gives.

Manifest, one entry for each asset (its key is the name of its file and of its class)::

    "torch": {
      "source": "trioforge-torch-sheet.png",   the artist's file
      "kind": "strip",                         "still", "tile" (repeats; no class, only the custom properties), "strip" (frames in a grid) or "sheet" (below)
      "size": [128, 128],                      the true size of the whole source: what the source shrinks to
      "background": null,                      or "#rrggbb", or "corner" (the colour of the top left pixel): the colour to key out (null: the source has transparency already)
      "trim": [1, 1, 1, 0],                    still and tile only: columns and rows to cut off the edges, [left, top, right, bottom], before any crop
      "grid": [4, 4],                          strip only: columns and rows of the sheet
      "frames": [0, 1, 2],                     strip only: the frames to keep, counted along the rows from 0
      "stack": "column",                       strip only, optional: the frames are written one under another (the animation moves the picture up) instead of side by side, so that the strip can
                                               repeat across (a string of lights, whose flames layer repeats along the page and must show one frame everywhere)
      "crop": "auto",                          or [left, top, width, height] in true pixels, or left out
      "duration_ms": 900,                      strip only: one run through the frames
      "animate": false,                        strip only, optional (true by default): false for frames that are states of one piece and not an animation (a mouth shut and open): the element is
                                               one frame wide and keeps the size of the whole strip, and the stylesheet moves its background-position (by --art-<key>-w, the width of one frame) when the
                                               state changes. The tool writes no animation for it, and it does not make the site offer the visitor movement. One picture is swapped for another by no rule: a swapped-in file is
                                               decoded when it is first shown, which an HDR display has been seen to draw several times too bright
      "slice": 8,                              still only: the border of a plate in true pixels (border-image-slice): one number, or [top, right, bottom, left]
      "opaque": true,                          optional: the picture has no transparent pixel, and is written as an RGB PNG (no alpha channel: a scene is a fifth smaller); a transparent pixel is an error
      "scale": 2,                              the scale the classes show it at, 2 to 4 (the stylesheet multiplies it by --art-m on a big screen)
      "palette": 255,                          optional: write the picture with a palette of at most this many colours (up to 255, and one clear entry), which is a third of the
                                               bytes of the same pixels as RGBA. A picture with no more colours than that is the same picture; one with more is cut to them
      "tolerance": 12,                         with a palette: the most that any pixel may be off in any channel (of 255) once the colours are cut; the tool refuses a cut that
                                               is over it (0, the default, allows no cut at all)
      "switch": "snow",                        optional, with a season: the picture belongs to an effect of the festival (snow or motes), drawn only while the visitor has chosen that effect (effects are off until
                                               chosen), so its rules are under the season's attribute and the effect's both and its file is fetched only then; the names are the keys of trioforge.site.season.SWITCHES
      "repeat": "round",                       optional, with a slice: how the edges of the plate repeat when the border-image draws them (stretch, repeat, round or space), written as --art-<key>-repeat
      "season": "yule",                        optional: the picture belongs to a festival (a name from pipeline/trioforge/site/static/season.json): its rules are written under that season's
                                               attribute (:root[data-season="yule"]), the one the browser sets in the weeks of the festival while the visitor has not turned the art off, so
                                               that a browser fetches the file then and at no other time; its bytes count against SEASON_BUDGET_BYTES, not BUDGET_BYTES. Not for a sheet
      "png_level": 8,                          optional: the zlib level (a whole number from 1 to 9) at which this one picture is written, in place of the tool's own setting (the smallest file). A picture's
                                               compressed bytes can by chance contain a sequence that the repository's commit scan refuses, and writing it at another level changes the bytes and not the picture
      "use": "what it is for"                  documentation only
    }

A ``sheet`` is one picture for a set of small ones that share a size, so that a page fetches one file and the stylesheet says only where each one is::

    "icons": {
      "kind": "sheet",
      "size": [32, 32],                        the true size of one cell
      "columns": 8,                            the cells are packed in rows of this many, in the order of ``cells``
      "gap": 2,                                optional: a clear margin after every cell (right and below), in true pixels
      "background": null,                      as for a still, for every cell
      "cells": {"icon-helm": {"source": "helm.png", "use": "what it is for"}, ...},   each cell's name becomes the class ``.art-icon-helm`` of the page
      "palette": 255, "tolerance": 12, "scale": 1, "use": "what the sheet is for"
    }

It writes one PNG, ``icons.png``, and no file for a cell; ``art.css`` has the properties of the whole sheet and, for the cells, one shared rule and a column and a row for each.

**Festive art** is an entry that names a ``season``: the same entry as any other (a still, a strip or a tile, with its true size, scale, crop, frames and duration), made the same way. Its rules are written at the end
of ``art.css``, each under ``:root[data-season="<name>"]`` (the properties with the url of the file, and the class ``.art-<key>``, whose specificity beats the plain rules, so the stylesheet needs no more
than the class to show it), and the class draws nothing anywhere else. A page has a slot for each picture the site is ready for and draws it only where its asset is part of the site (``art.has``), so adding the
art is adding its entries to the manifest and running this script once. If any entry names a season, ``art.css`` also has the two rules that show the button that turns the festive art off and on
(``.season-toggle``, which is in every page and hidden): a site with no festive art has no such button.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

try:  # (the tests skip when this is missing)
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None  # type: ignore[assignment]

REPO = Path(__file__).resolve().parents[1]
ART_DIR = REPO / "pipeline" / "trioforge" / "site" / "static" / "art"
KINDS = ("still", "tile", "strip", "sheet")
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")  # the key of an asset and the name of a cell of a sheet: small letters, digits and hyphens
sys.path.insert(0, str(REPO / "pipeline"))  # (the package is not installed: the tool reads the one budget of the art from it)
from trioforge.site import season as seasons  # noqa: E402  the festive seasons: the names an entry's ``season`` may have, and the selector its rules are written under
from trioforge.site.art import BUDGET_BYTES, SEASON_BUDGET_BYTES, art_bytes  # noqa: E402  the most the plain art and the festive art of the site may weigh on the wire, each together; they are the build's limits too


class ArtError(Exception):
    """A manifest entry or a source file that cannot be made into an asset."""


def find_scale(image: Any) -> int:
    """The largest whole number ``s`` for which the picture is exactly its own shrinking by ``s`` (nearest neighbour) enlarged by ``s``."""
    rgba = image.convert("RGBA")
    width, height = rgba.size
    raw = rgba.tobytes()
    for s in range(min(width, height), 0, -1):
        if width % s or height % s:
            continue
        small = rgba.resize((width // s, height // s), Image.NEAREST)
        if small.resize((width, height), Image.NEAREST).tobytes() == raw:
            return s
    return 1


def shrink(image: Any, size: tuple[int, int]) -> tuple[Any, int]:
    """The picture at its true size, and the scale it was enlarged by. Refuses a picture whose scale gives another size than the manifest's."""
    rgba = image.convert("RGBA")
    scale = find_scale(rgba)
    found = (rgba.width // scale, rgba.height // scale)
    if found != size:
        raise ArtError(f"the true size is {found[0]}x{found[1]} (scale {scale}), the manifest says {size[0]}x{size[1]}")
    return (rgba if scale == 1 else rgba.resize(size, Image.NEAREST)), scale


def parse_colour(text: str, image: Any = None) -> tuple[int, int, int]:
    """``#rrggbb``, or ``corner``: the colour of the top left pixel of the picture (the artist's icons have a flat square of a shade of their own)."""
    if text == "corner" and image is not None:
        r, g, b, a = image.convert("RGBA").getpixel((0, 0))
        if a != 255:
            raise ArtError("background is 'corner', and the corner pixel is transparent already")
        return r, g, b
    if not (isinstance(text, str) and len(text) == 7 and text[0] == "#"):
        raise ArtError(f"a background colour is written #rrggbb or corner, not {text!r}")
    return int(text[1:3], 16), int(text[3:5], 16), int(text[5:7], 16)


def key_out(image: Any, colour: tuple[int, int, int] | None) -> Any:
    """Transparency for the exact background colour reached from the border; every pixel that is transparent already is made (0, 0, 0, 0), so that it compresses."""
    out = image.convert("RGBA")
    width, height = out.size
    pixels = out.load()
    if colour is not None:
        wanted = (*colour, 255)
        seen = bytearray(width * height)
        stack = [(x, y) for x in range(width) for y in (0, height - 1)] + [(x, y) for y in range(height) for x in (0, width - 1)]
        while stack:
            x, y = stack.pop()
            if seen[y * width + x]:
                continue
            seen[y * width + x] = 1
            if pixels[x, y] != wanted:
                continue
            pixels[x, y] = (0, 0, 0, 0)
            for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if 0 <= nx < width and 0 <= ny < height and not seen[ny * width + nx]:
                    stack.append((nx, ny))
    for y in range(height):
        for x in range(width):
            if pixels[x, y][3] == 0:
                pixels[x, y] = (0, 0, 0, 0)
    return out


def trim_edges(image: Any, trim: Any) -> Any:
    """The picture without the given number of columns and rows at its edges, ``[left, top, right, bottom]`` (a tile whose edge has a line of its own is seamless without it). A strip is
    not trimmed: its frames are cut from the sheet whole."""
    if trim is None:
        return image
    if not (isinstance(trim, list) and len(trim) == 4 and all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in trim)):
        raise ArtError(f"trim is [left, top, right, bottom], whole numbers, not {trim!r}")
    left, top, right, bottom = trim
    if left + right >= image.width or top + bottom >= image.height:
        raise ArtError("trim leaves nothing of the picture")
    return image.crop((left, top, image.width - right, image.height - bottom))


def _box_of(images: list[Any]) -> tuple[int, int, int, int] | None:
    """The smallest box (left, top, right, bottom) that holds a visible pixel of any of the pictures, or None when none has one."""
    boxes = [box for box in (image.getchannel("A").getbbox() for image in images) if box is not None]
    if not boxes:
        return None
    return min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)


def _crop_box(entry: dict[str, Any], frames: list[Any], bounds: tuple[int, int]) -> tuple[int, int, int, int] | None:
    crop = entry.get("crop")
    if crop is None:
        return None
    if crop == "auto":
        box = _box_of(frames)
        if box is None:
            raise ArtError("the picture is empty: nothing to crop to")
        return box
    if (
        isinstance(crop, list)
        and len(crop) == 4
        and all(isinstance(v, int) and not isinstance(v, bool) for v in crop)
        and crop[0] >= 0
        and crop[1] >= 0
        and crop[2] > 0
        and crop[3] > 0
    ):
        if crop[0] + crop[2] > bounds[0] or crop[1] + crop[3] > bounds[1]:  # (Pillow would pad what lies outside with transparency, and the picture would be wrong without a word)
            raise ArtError(f"crop {crop!r} lies outside the picture, which is {bounds[0]}x{bounds[1]} (after the trim)")
        return crop[0], crop[1], crop[0] + crop[2], crop[1] + crop[3]
    raise ArtError(f"crop is 'auto' or [left, top, width, height], not {crop!r}")


def make_asset(entry: dict[str, Any], source: Any) -> tuple[Any, dict[str, int]]:
    """The finished picture of one manifest entry (a strip as one row of frames) and its facts: ``w`` and ``h`` of one frame, ``frames`` and the source's ``scale``."""
    kind = entry.get("kind")
    if kind not in KINDS:
        raise ArtError(f"kind is one of {', '.join(KINDS)}, not {kind!r}")
    if kind == "sheet":
        raise ArtError("a sheet is made from the pictures of its cells (make_sheet), not from one source")
    size = entry.get("size")
    if not (isinstance(size, list) and len(size) == 2 and all(isinstance(v, int) and v > 0 for v in size)):
        raise ArtError("size is [width, height] in true pixels")
    if entry.get("slice") is not None:
        slice_of(entry)
    colour = entry.get("background")
    small, scale = shrink(source, (size[0], size[1]))
    keyed = key_out(small, parse_colour(colour, small) if colour is not None else None)
    if entry.get("trim") is not None and kind == "strip":
        raise ArtError("trim is for a still or a tile (a strip's frames are cut from the sheet whole)")
    if "stack" in entry and not (kind == "strip" and entry["stack"] in ("row", "column")):
        raise ArtError(f"stack is 'row' or 'column', and for a strip only, not {entry['stack']!r}")
    keyed = trim_edges(keyed, entry.get("trim"))
    if "animate" in entry and not (kind == "strip" and isinstance(entry["animate"], bool)):
        raise ArtError(f"animate is true or false, and for a strip only, not {entry['animate']!r}")
    if kind != "strip":
        box = _crop_box(entry, [keyed], keyed.size)
        done = keyed.crop(box) if box else keyed
        return done, {"w": done.width, "h": done.height, "frames": 1, "scale": scale}
    grid, kept = entry.get("grid"), entry.get("frames")
    if not (isinstance(grid, list) and len(grid) == 2 and all(isinstance(v, int) and v > 0 for v in grid)):
        raise ArtError("a strip has a grid [columns, rows]")
    columns, rows = grid
    if size[0] % columns or size[1] % rows:
        raise ArtError(f"the true size {size[0]}x{size[1]} does not divide into a grid of {columns}x{rows}")
    if not (isinstance(kept, list) and kept and all(isinstance(v, int) and 0 <= v < columns * rows for v in kept) and len(set(kept)) == len(kept)):
        raise ArtError(f"frames lists each frame to keep once, numbered from 0 to {columns * rows - 1}")
    fw, fh = size[0] // columns, size[1] // rows
    cells = [keyed.crop(((n % columns) * fw, (n // columns) * fh, (n % columns) * fw + fw, (n // columns) * fh + fh)) for n in kept]
    box = _crop_box(entry, cells, cells[0].size)
    if box:
        cells = [cell.crop(box) for cell in cells]
    cw, ch = cells[0].size
    if entry.get("stack") == "column":
        strip = Image.new("RGBA", (cw, ch * len(cells)), (0, 0, 0, 0))
        for i, cell in enumerate(cells):
            strip.paste(cell, (0, i * ch))
        return strip, {"w": cw, "h": ch, "frames": len(cells), "scale": scale}
    strip = Image.new("RGBA", (cw * len(cells), ch), (0, 0, 0, 0))
    for i, cell in enumerate(cells):
        strip.paste(cell, (i * cw, 0))
    return strip, {"w": cw, "h": ch, "frames": len(cells), "scale": scale}


def make_sheet(entry: dict[str, Any], sources: dict[str, Any]) -> tuple[Any, dict[str, int]]:
    """One picture from the pictures of the cells of a ``sheet`` entry, packed in rows of ``columns`` cells in the order of the manifest: each cell's picture is shrunk to the entry's true
    ``size`` (a wrong true size is an error that names the cell) and keyed by the entry's ``background``. ``sources`` has the artist's picture of each cell by name. A ``gap`` (default 0) is
    a clear margin after every cell, to the right and below, so that the edge of a neighbour cannot be drawn into a cell where the page is shown at a ratio that is not a whole number. Returns the
    sheet and its facts (``w`` and ``h`` of the whole sheet, one frame, the scale 1 of the sources)."""
    size, columns, cells = entry.get("size"), entry.get("columns"), entry.get("cells")
    gap = entry.get("gap", 0)
    if not (isinstance(gap, int) and not isinstance(gap, bool) and gap >= 0):
        raise ArtError(f"gap is the clear margin after each cell, a whole number of pixels from 0, not {gap!r}")
    if not (isinstance(size, list) and len(size) == 2 and all(isinstance(v, int) and not isinstance(v, bool) and v > 0 for v in size)):
        raise ArtError("size is [width, height] in true pixels (of one cell)")
    if not (isinstance(columns, int) and not isinstance(columns, bool) and columns > 0):
        raise ArtError(f"columns is the number of cells in a row, a whole number from 1, not {columns!r}")
    if not (isinstance(cells, dict) and cells):
        raise ArtError("cells is an object of at least one cell: its name and its source")
    for name, cell in cells.items():
        if NAME.fullmatch(name) is None:
            raise ArtError(f"{name}: the name of a cell is small letters, digits and hyphens")
        source = cell.get("source") if isinstance(cell, dict) else None
        if not (isinstance(source, str) and source and "/" not in source and "\\" not in source):
            raise ArtError(f"{name}: a cell has a source, a file name of the artist's folder")
    colour = entry.get("background")
    cell_w, cell_h = size
    rows = -(-len(cells) // columns)
    pitch_w, pitch_h = cell_w + gap, cell_h + gap
    sheet = Image.new("RGBA", (pitch_w * columns, pitch_h * rows), (0, 0, 0, 0))
    for index, name in enumerate(cells):
        if name not in sources:
            raise ArtError(f"{name}: the picture of the cell is not given")
        try:
            small, _ = shrink(sources[name], (cell_w, cell_h))
            keyed = key_out(small, parse_colour(colour, small) if colour is not None else None)
        except ArtError as error:
            raise ArtError(f"{name}: {error}") from None
        sheet.paste(keyed, ((index % columns) * pitch_w, (index // columns) * pitch_h))
    return sheet, {"w": sheet.width, "h": sheet.height, "frames": 1, "scale": 1}


def to_indexed(image: Any, palette: Any = 255, tolerance: Any = 0) -> Any:
    """The picture as an indexed image (a PNG with a palette and one clear entry, which is smaller than the same pixels written as RGBA): every colour that shows has an entry of its own when
    there are at most ``palette`` of them (exactly the same picture), and otherwise the colours are cut to ``palette`` entries, and the tool refuses the cut when any pixel is off by more than
    ``tolerance`` in any channel (of 255): a cut that the eye cannot see is a small tolerance, and a picture that needs more is not packed by this means. The art has no half-clear pixels,
    and a picture that has some is refused (a palette cannot say them)."""
    if not (isinstance(palette, int) and not isinstance(palette, bool) and 1 <= palette <= 255):
        raise ArtError(f"palette is a number of colours from 1 to 255 (the clear one has its own entry), not {palette!r}")
    if not (isinstance(tolerance, int) and not isinstance(tolerance, bool) and 0 <= tolerance <= 255):
        raise ArtError(f"tolerance is the most that a channel may be off, a whole number from 0 to 255, not {tolerance!r}")
    rgba = image.convert("RGBA")
    pixels = list(rgba.getdata())
    if any(0 < p[3] < 255 for p in pixels):
        raise ArtError("the picture is partly transparent, which a palette cannot say")
    colours = sorted({p[:3] for p in pixels if p[3]})
    if len(colours) <= palette:
        entries = colours
        entry_of = {colour: colour for colour in colours}
    else:
        shown = [p[:3] for p in pixels if p[3]]  # (every pixel that shows, not each colour once: the cut is made for the pixels there are, so that a colour of many pixels is cut least)
        strip = Image.new("RGB", (len(shown), 1))
        strip.putdata(shown)
        cut = strip.quantize(colors=palette, method=Image.MAXCOVERAGE, kmeans=3, dither=Image.NONE)
        flat = cut.getpalette() or []
        entry_of = {colour: (flat[3 * i], flat[3 * i + 1], flat[3 * i + 2]) for colour, i in zip(shown, cut.getdata())}
        entries = sorted(set(entry_of.values()))
        worst = max(max(abs(a - b) for a, b in zip(colour, entry_of[colour])) for colour in colours)
        if worst > tolerance:
            raise ArtError(f"{len(colours)} colours cut to {palette} are off by up to {worst} of 255 in a channel, and the tolerance is {tolerance}: more entries, or a larger tolerance")
    index = {colour: n + 1 for n, colour in enumerate(entries)}
    out = Image.new("P", rgba.size)
    out.putpalette([0, 0, 0] + [value for colour in entries for value in colour])
    out.putdata([index[entry_of[p[:3]]] if p[3] else 0 for p in pixels])
    out.info["transparency"] = 0  # (entry 0 is the clear one: the PNG says so with a tRNS chunk of one byte)
    return out


def _without_alpha(image: Any) -> Any:
    """The picture as RGB, for an entry that says it is ``opaque``: an alpha channel that holds only 255 is bytes for nothing, and a picture with a transparent pixel is not what the entry says."""
    low, _ = image.getchannel("A").getextrema()
    if low != 255:
        raise ArtError("the entry says opaque, and the picture has transparent pixels")
    return image.convert("RGB")


def slice_of(entry: dict[str, Any]) -> tuple[int, int, int, int]:
    """The border of a plate, in true pixels, as (top, right, bottom, left): the manifest gives one number for every side, or the four."""
    value = entry["slice"]
    sides = [value] * 4 if isinstance(value, int) and not isinstance(value, bool) else value
    if not (isinstance(sides, list) and len(sides) == 4 and all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in sides)):
        raise ArtError(f"slice is a whole number or [top, right, bottom, left], not {value!r}")
    return sides[0], sides[1], sides[2], sides[3]


def season_of(entry: dict[str, Any]) -> str | None:
    """The season an entry belongs to (``"season": "yule"``), or None for plain art. A name that the definition of the seasons (``static/season.json``) does not have, a value that is no name and a sheet are refused."""
    if "season" not in entry:
        return None
    name = entry["season"]
    if not (isinstance(name, str) and name):
        raise ArtError(f"season is the name of one of the seasons ({', '.join(seasons.names())}), not {name!r}")
    if name not in seasons.SEASONS:
        raise ArtError(f"no season called {name!r} (the seasons are {', '.join(seasons.names())}: pipeline/trioforge/site/static/season.json)")
    if entry.get("kind") == "sheet":
        raise ArtError("a sheet is no festive art: the pictures of a festival are stills, strips and tiles of their own")
    return name


def _asset_css(key: str, entry: dict[str, Any], f: dict[str, int]) -> tuple[list[str], list[str]]:
    """The custom properties and the rules of one asset, each rule beginning with its selector (``.art-<key>``) or ``@keyframes``: what :func:`render_css` writes for it, plain or festive."""
    props = [f'--art-{key}:url("{key}.png");--art-{key}-w:{f["w"]};--art-{key}-h:{f["h"]}']
    rules: list[str] = []
    if entry.get("slice") is not None:
        top, right, bottom, left = slice_of(entry)
        props.append(f"--art-{key}-slice:{top} {right} {bottom} {left};--art-{key}-st:{top};--art-{key}-sr:{right};--art-{key}-sb:{bottom};--art-{key}-sl:{left}")
    repeat = repeat_of(entry)
    if repeat is not None:
        props.append(f"--art-{key}-repeat:{repeat}")
    if entry["kind"] == "tile":
        return props, rules
    scale = entry.get("scale", 2)
    s = f"var(--art-s,{scale})*var(--art-m,1)"
    w, h, n = f["w"], f["h"], f["frames"]
    if entry["kind"] == "sheet":  # one rule for all the cells, which differ only in where they are: a cell sets its column and its row, and the shared rule turns them into a position
        cell_w, cell_h = entry["size"]
        pitch_w, pitch_h = cell_w + entry.get("gap", 0), cell_h + entry.get("gap", 0)
        names = list(entry["cells"])
        rules.append(
            ",".join(f".art-{name}" for name in names)
            + f"{{display:inline-block;flex:none;width:calc({cell_w}px*{s});height:calc({cell_h}px*{s});"
            f"background-image:var(--art-{key});background-repeat:no-repeat;background-size:calc({w}px*{s}) calc({h}px*{s});"
            f"background-position:calc(var(--art-cx,0)*-{pitch_w}px*{s}) calc(var(--art-cy,0)*-{pitch_h}px*{s});image-rendering:crisp-edges;image-rendering:pixelated}}"
        )
        rules.extend(f".art-{name}{{--art-cx:{index % entry['columns']};--art-cy:{index // entry['columns']}}}" for index, name in enumerate(names))
        return props, rules
    animated = entry["kind"] == "strip" and n > 1 and entry.get("animate", True)
    column = entry.get("stack") == "column"
    duration = int(entry.get("duration_ms", 1000))
    rules.append(
        f".art-{key}{{display:inline-block;flex:none;width:calc({w}px*{s});height:calc({h}px*{s});"
        f"background:var(--art-{key}) 0 0/calc({w}px*{s}) calc({h * n}px*{s}) no-repeat;image-rendering:crisp-edges;image-rendering:pixelated"
        + (f";animation:art-{key} {duration}ms steps({n}) infinite" if animated else "")
        + "}"
        if column
        else f".art-{key}{{display:inline-block;flex:none;width:calc({w}px*{s});height:calc({h}px*{s});"
        f"background:var(--art-{key}) 0 0/calc({w * n}px*{s}) calc({h}px*{s}) no-repeat;image-rendering:crisp-edges;image-rendering:pixelated"
        + (f";animation:art-{key} {duration}ms steps({n}) infinite" if animated else "")
        + "}"
    )
    if animated:
        rules.append(f"@keyframes art-{key}{{to{{background-position:0 calc({-h * n}px*{s})}}}}" if column else f"@keyframes art-{key}{{to{{background-position:calc({-w * n}px*{s}) 0}}}}")
    return props, rules


#: the two rules that show the button that turns the festive art off and on, which every page has (twice: the header's and the footer's, of which ``static/site.css`` shows the one that has the room) and which the stylesheet gives no
#: box (``.season-toggle``): it is given its box in the weeks of a season (the root has ``data-season-window``, whether the art is on or off), and keeps it from the first frame while the script that makes it work has not run,
#: out of sight (``visibility``) until that script has marked it ``data-live``, so that showing it moves nothing. They are written only when the site has festive art, so that a site without it never shows a button that turns nothing off.
SEASON_CONTROL_RULES = (
    ":root[data-season-window] .season-toggle{display:inline-block}",
    ":root[data-season-window] .season-toggle:not([data-live]){visibility:hidden}",
)

#: the same for the button that chooses an effect (``.effects-toggle``: off, snow or motes), written only when some festive entry belongs to an effect. It is shown only where an effect can be drawn: while the festive art is on
#: (the root has ``data-season``), and, for a visitor whose system asks for less motion, only when the visitor has chosen movement (``data-motion="on"``): a choice that cannot be drawn is kept, and not offered. Until then the
#: button keeps its room and is out of sight (``visibility``, so that it cannot be focused, pressed or read), so that pressing the movement button, which comes before it, shows it in place and moves nothing.
EFFECTS_CONTROL_RULES = (
    ":root[data-season] .effects-toggle{display:inline-block}",
    '@media (prefers-reduced-motion:reduce){:root[data-season]:not([data-motion="on"]) .effects-toggle{visibility:hidden}}',
    ":root[data-season-window] .effects-toggle:not([data-live]){visibility:hidden}",
)

#: and for the button that lets the festive art move (``.motion-toggle``: "Movement: off" or "on"), written when something festive moves (an effect, or a strip of more than one frame). It is shown only to a visitor whose system
#: asks for less motion, while the festive art is on: for anyone else it is not there at all.
MOTION_CONTROL_RULES = (
    "@media (prefers-reduced-motion:reduce){:root[data-season] .motion-toggle{display:inline-block}}",
    ":root[data-season-window] .motion-toggle:not([data-live]){visibility:hidden}",
)


def png_level_of(entry: dict[str, Any]) -> int | None:
    """The zlib level at which the entry's PNG is written (``"png_level": 8``, a whole number from 1 to 9), or None for the tool's own setting (the smallest file). The picture's pixels are the same at every level."""
    if "png_level" not in entry:
        return None
    level = entry["png_level"]
    if not (isinstance(level, int) and not isinstance(level, bool) and 1 <= level <= 9):
        raise ArtError(f"png_level is a whole number from 1 to 9, not {level!r}")
    return level


def switch_of(entry: dict[str, Any]) -> str | None:
    """The switch an entry belongs to (``"switch": "snow"``), or None. A switch belongs to a festive entry (one that names a season); a name that :data:`trioforge.site.season.SWITCHES` does not have is refused."""
    if "switch" not in entry:
        return None
    name = entry["switch"]
    if not (isinstance(name, str) and name in seasons.SWITCHES):
        raise ArtError(f"switch is the name of one of the switches ({', '.join(seasons.SWITCHES)}), not {name!r}")
    if "season" not in entry:
        raise ArtError("a switch belongs to a festive entry: it needs a season")
    return name


REPEATS = ("stretch", "repeat", "round", "space")


def repeat_of(entry: dict[str, Any]) -> str | None:
    """How the edges of a plate repeat (``"repeat": "round"``), or None; only a plate (an entry with a slice) has edges."""
    if "repeat" not in entry:
        return None
    value = entry["repeat"]
    if value not in REPEATS:
        raise ArtError(f"repeat is one of {', '.join(REPEATS)}, not {value!r}")
    if entry.get("slice") is None:
        raise ArtError("repeat is for a plate: an entry with a slice")
    return value


def render_css(manifest: dict[str, Any], facts: dict[str, dict[str, int]]) -> str:
    """``art.css``: for each asset the custom properties ``--art-<key>`` (its url), ``-w`` and ``-h`` (one frame, in true pixels, no unit), and for a plate ``-slice`` (the four sides, for ``border-image-slice``) and ``-st``, ``-sr``, ``-sb``, ``-sl`` (each side alone, no unit); for each still
    and strip the class ``.art-<key>``, sized in whole multiples of the true size (the manifest's ``scale`` or ``--art-s`` where a rule of the stylesheet sets it, times ``--art-m``, which the stylesheet raises on a big screen), and for a strip its animation.
    A sheet has no class of its own: its properties give the url and the size of the whole sheet, one rule (a list of the classes of its cells) draws the picture of a cell at the sheet's scale,
    and each cell's class sets only its column and its row (``--art-cx``, ``--art-cy``), which that rule turns into the position.
    **The festive assets** (an entry with a ``season``) come after all the others, a block for each season: the same properties and rules, each written under the season's attribute
    (``:root[data-season="<name>"]``, which the browser sets before the first paint in the weeks of the festival, unless the visitor turned the art off), so that no festive file is named, and no festive
    class draws, anywhere else; a keyframes rule names no file, and is used only by a rule that is under the attribute. A site with festive art also has :data:`SEASON_CONTROL_RULES` at the end, and the rules of the controls of the effects and of the movement where it has an effect or something that moves."""
    props, rules = [], []
    festive: dict[tuple[str, str | None], tuple[list[str], list[str]]] = {}  # (by season and switch: the rules of a switch's pictures are under the switch's attribute too)
    for key, entry in manifest["assets"].items():
        name, switch = season_of(entry), switch_of(entry)
        more_props, more_rules = _asset_css(key, entry, facts[key])
        if name is None:
            props.extend(more_props)
            rules.extend(more_rules)
        else:
            found = festive.setdefault((name, switch), ([], []))
            found[0].extend(more_props)
            found[1].extend(more_rules)
    lines = [
        "/* Made by scripts/art_process.py from manifest.json. Do not edit by hand: change the manifest and run the script again. */",
        ":root{" + ";".join(props) + "}" if props else "",
        *rules,
    ]
    for name in seasons.names():  # (the order of the definition of the seasons, then of the switches, not of the manifest)
        for switch in (None, *seasons.SWITCHES):
            if (name, switch) not in festive:
                continue
            under = seasons.selector(name, switch)
            festive_props, festive_rules = festive[(name, switch)]
            lines.append(under + "{" + ";".join(festive_props) + "}")
            lines.extend(rule if rule.startswith("@") else f"{under} {rule}" for rule in festive_rules)
    if festive:
        lines.extend(SEASON_CONTROL_RULES)
        has_effects = any(used is not None for _, used in festive)
        if has_effects:
            lines.extend(EFFECTS_CONTROL_RULES)
        moves = any(season_of(entry) is not None and entry["kind"] == "strip" and facts[key]["frames"] > 1 and entry.get("animate", True) for key, entry in manifest["assets"].items())
        if has_effects or moves:
            lines.extend(MOTION_CONTROL_RULES)
    return "\n".join(line for line in lines if line) + "\n"


def _keys_made_by_the_last_run(out_dir: Path) -> set[str]:
    """The assets that ``art.css`` of the last run in ``out_dir`` names (none when there was no run)."""
    try:
        text = (out_dir / "art.css").read_text(encoding="utf-8")
    except OSError:
        return set()
    return {key for key, name in re.findall(r'--art-([a-z0-9]+(?:-[a-z0-9]+)*):url\("([a-z0-9-]+)\.png"\)', text) if key == name}


def _cell_sources(entry: dict[str, Any], source_dir: Path, key: str) -> dict[str, Any]:
    """The artist's picture of each cell of a sheet, by the cell's name (an error names the cell whose source is not in the folder)."""
    cells = entry.get("cells")
    pictures: dict[str, Any] = {}
    for name, cell in (cells.items() if isinstance(cells, dict) else ()):
        source = cell.get("source") if isinstance(cell, dict) else None
        path = source_dir / str(source or "")
        if not (isinstance(source, str) and source and path.is_file()):
            continue  # (make_sheet says what is wrong with the entry; a source that is not there is said below)
        with Image.open(path) as picture:
            picture.load()
            pictures[name] = picture.copy()
    missing = [name for name, cell in (cells.items() if isinstance(cells, dict) else ()) if name not in pictures and isinstance(cell, dict) and isinstance(cell.get("source"), str) and cell["source"]]
    if missing:
        raise ArtError(f"{missing[0]}: the source {cells[missing[0]]['source']!r} is not in the source folder")
    return pictures


def process(manifest_path: Path, source_dir: Path, out_dir: Path | None = None) -> dict[str, dict[str, int]]:
    """Read the manifest and the artist's files, write the PNGs and ``art.css`` into ``out_dir`` (the manifest's own folder by default), and return the facts of each asset."""
    if Image is None:
        raise ArtError("Pillow is not installed (run this with a Python that has it)")
    out_dir = out_dir or manifest_path.parent
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or not isinstance(manifest.get("assets"), dict):
        raise ArtError("the manifest has an 'assets' object")
    out_dir.mkdir(parents=True, exist_ok=True)
    made_before = _keys_made_by_the_last_run(out_dir)
    facts: dict[str, dict[str, int]] = {}
    made: dict[str, Any] = {}
    for key, entry in manifest["assets"].items():
        if NAME.fullmatch(key) is None:
            raise ArtError(f"{key}: the key is small letters, digits and hyphens")
        try:
            season_of(entry), switch_of(entry), repeat_of(entry), png_level_of(entry)  # (a festival, a switch, a repeat or a level that is not one of the definitions is refused before any picture is made)
            if entry.get("kind") == "sheet":
                made[key], facts[key] = make_sheet(entry, _cell_sources(entry, source_dir, key))
            else:
                path = source_dir / str(entry.get("source", ""))
                if not path.is_file():
                    raise ArtError(f"the source {entry.get('source')!r} is not in the source folder")
                with Image.open(path) as source:
                    source.load()
                    made[key], facts[key] = make_asset(entry, source)
            if entry.get("opaque"):
                if entry.get("palette") is not None:
                    raise ArtError("opaque and palette are two ways to write the picture: one of them")
                made[key] = _without_alpha(made[key])
            if entry.get("palette") is not None:
                made[key] = to_indexed(made[key], entry["palette"], entry.get("tolerance", 0))
        except ArtError as error:
            raise ArtError(f"{key}: {error}") from None
    for key, image in made.items():
        level = png_level_of(manifest["assets"][key])
        if level is None:
            image.save(out_dir / f"{key}.png", format="PNG", optimize=True)
        else:  # (a level of its own: the same pixels, other bytes)
            image.save(out_dir / f"{key}.png", format="PNG", compress_level=level)
    with open(out_dir / "art.css", "w", encoding="utf-8", newline="\n") as handle:  # (LF on Windows too, so that the file is the same everywhere)
        handle.write(render_css(manifest, facts))
    for stale in sorted(made_before - set(made)):  # the pictures of an asset that left the manifest: only files this tool made (art.css of the last run names them), never another file of the folder
        (out_dir / f"{stale}.png").unlink(missing_ok=True)
    return facts


def totals(out: Path, manifest: dict[str, Any]) -> tuple[int, int]:
    """The weight of the PNGs in ``out`` as two sums, the plain art and the festive art (the entries of ``manifest`` that name a season): a PNG that is none of the manifest's counts as plain art, for it would be sent."""
    festive = {key for key, entry in manifest["assets"].items() if isinstance(entry, dict) and "season" in entry}
    return art_bytes({path.stem: path.stat().st_size for path in out.glob("*.png")}, festive)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Make the site's art from the artist's files and the manifest.")
    parser.add_argument("source", type=Path, help="the folder of the artist's files")
    parser.add_argument("--manifest", type=Path, default=ART_DIR / "manifest.json")
    parser.add_argument("--out", type=Path, help="where to write (default: beside the manifest)")
    args = parser.parse_args(argv)
    try:
        facts = process(args.manifest, args.source, args.out)
    except ArtError as error:
        print(f"art_process: {error}", file=sys.stderr)
        return 1
    out = args.out or args.manifest.parent
    plain, festive = totals(out, json.loads(args.manifest.read_text(encoding="utf-8")))
    for key, f in facts.items():
        print(f"{key}: {f['w']}x{f['h']}, {f['frames']} frame(s), source scale {f['scale']}")
    print(f"{len(facts)} assets, {plain} bytes of PNG (budget {BUDGET_BYTES})")
    print(f"festive art: {festive} bytes of PNG (budget {SEASON_BUDGET_BYTES})")
    return 0 if plain <= BUDGET_BYTES and festive <= SEASON_BUDGET_BYTES else 1


if __name__ == "__main__":
    raise SystemExit(main())
