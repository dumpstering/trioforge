"""The preview pictures of the site: the card that a chat or a post shows for a link, one for each trio page and one for every other page.

A picture is 1200 by 630 pixels, drawn with the standard library alone (no imaging package is a requirement of the project): a small PNG reader for the site's own pieces of art (the stone tile
and the emblem), a small PNG writer (8-bit palette, so that a picture is a few tens of KB), and a bitmap font that is a table of this file. Everything is drawn on a grid of "art pixels" of three
real pixels (400 by 210 of them), and every piece of it, the tile, the emblem and the letters, is a whole number of art pixels, as the pixel art of the site is: nothing is smoothed.

The picture of a trio has the stone tile for its ground, the site's name and emblem at the top, a parchment panel with the three class names large, one to a line, and "Best gear at level N"
below. It holds no item name: a card is read by programs and nothing can hide a word of it, so it says nothing that a visitor's spoiler filter would hide. The picture for every other page is
the same without the class names: it says what the site is.

:func:`trio_card` and :func:`default_card` give the bytes of a picture; the same arguments always give the same bytes.
"""

from __future__ import annotations

import struct
import zlib
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path

__all__ = [
    "ART_PIXEL",
    "CARD_HEIGHT",
    "CARD_WIDTH",
    "FONT",
    "GLYPH_HEIGHT",
    "GLYPH_WIDTH",
    "PNG_SIGNATURE",
    "Canvas",
    "CardError",
    "default_card",
    "read_png",
    "text_width",
    "trio_card",
    "write_png",
]

ART_DIR = Path(__file__).resolve().parent / "static" / "art"

#: the size of a picture, as every site that shows a link card wants it (a ratio of about 1.9 to 1)
CARD_WIDTH, CARD_HEIGHT = 1200, 630
#: real pixels in one art pixel: the grid every piece is drawn on (so that the pieces of art and the letters have the same pixels)
ART_PIXEL = 3
GRID_WIDTH, GRID_HEIGHT = CARD_WIDTH // ART_PIXEL, CARD_HEIGHT // ART_PIXEL

# ---- the palette of the site (static/site.css) ---------------------------------------------------------------------------------------
INK = (0x2A, 0x1D, 0x0E)  # --text of the light theme: the letters on the parchment
PARCHMENT = (0xEF, 0xE2, 0xC0)  # --bg of the light theme: the panel
PARCHMENT_LIGHT = (0xF8, 0xEF, 0xD6)  # --surface: the line inside the border of the panel
EDGE = (0x8A, 0x6D, 0x3B)  # --border: the border of the panel
RED = (0x7A, 0x1F, 0x12)  # --heading of the light theme: the words that name the picture
GOLD = (0xE8, 0xC6, 0x6A)  # --heading of the dark theme: the words on the stone
SHADOW = (0x17, 0x13, 0x0E)  # --bg of the dark theme: behind the words on the stone, and the outer line
FIXED = (INK, PARCHMENT, PARCHMENT_LIGHT, EDGE, RED, GOLD, SHADOW)


class CardError(Exception):
    """A picture could not be made (a piece of art that cannot be read, a letter the font lacks, a card that does not fit its size)."""


# ---- reading a PNG (the pieces of art) --------------------------------------------------------------------------------------------------------

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
Pixels = list[list[tuple[int, int, int, int]]]  # rows of (red, green, blue, alpha)


def _paeth(left: int, above: int, corner: int) -> int:
    guess = left + above - corner
    near_left, near_above, near_corner = abs(guess - left), abs(guess - above), abs(guess - corner)
    if near_left <= near_above and near_left <= near_corner:
        return left
    return above if near_above <= near_corner else corner


def read_png(data: bytes) -> tuple[int, int, Pixels]:
    """The size and the pixels of an 8-bit PNG with red, green and blue (colour type 2) or with alpha too (6), not interlaced: what the art of the site is. Every chunk is checked by its CRC. Anything else is a :class:`CardError`."""
    if data[:8] != PNG_SIGNATURE:
        raise CardError("not a PNG file")
    position, header, body = 8, None, bytearray()
    while position + 12 <= len(data):
        (length,) = struct.unpack(">I", data[position : position + 4])
        kind, chunk, tail = data[position + 4 : position + 8], data[position + 8 : position + 8 + length], data[position + 8 + length : position + 12 + length]
        if len(chunk) != length or len(tail) != 4 or struct.unpack(">I", tail)[0] != zlib.crc32(kind + chunk) & 0xFFFFFFFF:
            raise CardError("a chunk of the PNG file is damaged")
        position += 12 + length
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", chunk)
        elif kind == b"IDAT":
            body += chunk
        elif kind == b"IEND":
            break
    if header is None:
        raise CardError("the PNG file has no header")
    width, height, depth, colour, _compression, _filter, interlace = header
    if depth != 8 or colour not in (2, 6) or interlace != 0:
        raise CardError("only 8-bit PNG files with colour or colour and alpha, not interlaced, are read")
    step = 3 if colour == 2 else 4
    try:
        raw = zlib.decompress(bytes(body))
    except zlib.error:
        raise CardError("the data of the PNG file cannot be inflated") from None
    stride = width * step
    if len(raw) != height * (stride + 1):
        raise CardError("the PNG file holds the wrong number of bytes for its size")
    rows: Pixels = []
    above = bytearray(stride)
    for y in range(height):
        kind_of_filter = raw[y * (stride + 1)]
        line = bytearray(raw[y * (stride + 1) + 1 : (y + 1) * (stride + 1)])
        for x in range(stride):
            left = line[x - step] if x >= step else 0
            if kind_of_filter == 1:
                line[x] = (line[x] + left) & 255
            elif kind_of_filter == 2:
                line[x] = (line[x] + above[x]) & 255
            elif kind_of_filter == 3:
                line[x] = (line[x] + (left + above[x]) // 2) & 255
            elif kind_of_filter == 4:
                line[x] = (line[x] + _paeth(left, above[x], above[x - step] if x >= step else 0)) & 255
            elif kind_of_filter != 0:
                raise CardError("the PNG file has a filter that PNG does not")
        above = line
        rows.append([(line[i], line[i + 1], line[i + 2], line[i + 3] if step == 4 else 255) for i in range(0, stride, step)])
    return width, height, rows


@lru_cache(maxsize=None)
def _art(name: str) -> tuple[int, int, Pixels]:
    try:
        return read_png((ART_DIR / f"{name}.png").read_bytes())
    except OSError as error:
        raise CardError(f"the art {name} cannot be read ({type(error).__name__})") from None


# ---- writing a PNG (the pictures) ---------------------------------------------------------------------------------------------------------------


def _chunk(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)


def write_png(width: int, height: int, palette: Sequence[tuple[int, int, int]], indices: bytes | bytearray) -> bytes:
    """A PNG file of ``width`` by ``height`` pixels: 8 bits, a palette of at most 256 colours (``palette``, red, green and blue each), and ``indices`` the palette entry of each pixel, row by row. A row that is the row
    above it is written with the Up filter (all zeros, which a picture of big pixels has for two rows in three) and any other with none. The same arguments always give the same bytes."""
    if not 1 <= len(palette) <= 256:
        raise CardError("a palette has from 1 to 256 colours")
    if len(indices) != width * height:
        raise CardError("a picture has one palette entry for each of its pixels")
    if max(indices, default=0) >= len(palette):
        raise CardError("a pixel names a colour that is not in the palette")
    rows = bytearray()
    above = None
    for y in range(height):
        row = bytes(indices[y * width : (y + 1) * width])
        rows += (b"\x02" + bytes(width)) if row == above else (b"\x00" + row)
        above = row
    plte = b"".join(bytes(colour) for colour in palette)
    return (
        PNG_SIGNATURE
        + _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 3, 0, 0, 0))
        + _chunk(b"PLTE", plte)
        + _chunk(b"IDAT", zlib.compress(bytes(rows), 9))
        + _chunk(b"IEND", b"")
    )


# ---- the font ---------------------------------------------------------------------------------------------------------------------------------------

GLYPH_WIDTH, GLYPH_HEIGHT = 5, 7
#: the letters, the figures and the few signs the pictures use, each seven rows of five cells (``#`` is ink): the plain 5 by 7 face that small displays have had for decades. There are no small letters:
#: a word is drawn in capitals, as a plate of the site's pixel art would have it
FONT: dict[str, tuple[str, ...]] = {
    " ": (".....", ".....", ".....", ".....", ".....", ".....", "....."),
    "A": (".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "B": ("####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."),
    "C": (".###.", "#...#", "#....", "#....", "#....", "#...#", ".###."),
    "D": ("####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."),
    "E": ("#####", "#....", "#....", "####.", "#....", "#....", "#####"),
    "F": ("#####", "#....", "#....", "####.", "#....", "#....", "#...."),
    "G": (".###.", "#...#", "#....", "#.###", "#...#", "#...#", ".###."),
    "H": ("#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "I": (".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."),
    "J": ("..###", "...#.", "...#.", "...#.", "...#.", "#..#.", ".##.."),
    "K": ("#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"),
    "L": ("#....", "#....", "#....", "#....", "#....", "#....", "#####"),
    "M": ("#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"),
    "N": ("#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"),
    "O": (".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "P": ("####.", "#...#", "#...#", "####.", "#....", "#....", "#...."),
    "Q": (".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"),
    "R": ("####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"),
    "S": (".####", "#....", "#....", ".###.", "....#", "....#", "####."),
    "T": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."),
    "U": ("#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "V": ("#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."),
    "W": ("#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"),
    "X": ("#...#", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "#...#"),
    "Y": ("#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."),
    "Z": ("#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"),
    "0": (".###.", "#...#", "#..##", "#.#.#", "##..#", "#...#", ".###."),
    "1": ("..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."),
    "2": (".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"),
    "3": (".###.", "#...#", "....#", "..##.", "....#", "#...#", ".###."),
    "4": ("...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."),
    "5": ("#####", "#....", "####.", "....#", "....#", "#...#", ".###."),
    "6": ("..##.", ".#...", "#....", "####.", "#...#", "#...#", ".###."),
    "7": ("#####", "....#", "...#.", "..#..", ".#...", ".#...", ".#..."),
    "8": (".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."),
    "9": (".###.", "#...#", "#...#", ".####", "....#", "...#.", ".##.."),
    "/": ("....#", "....#", "...#.", "..#..", ".#...", "#....", "#...."),
    "+": (".....", "..#..", "..#..", "#####", "..#..", "..#..", "....."),
    "-": (".....", ".....", ".....", "#####", ".....", ".....", "....."),
    ".": (".....", ".....", ".....", ".....", ".....", ".##..", ".##.."),
}
#: the cells between two letters
GLYPH_GAP = 1


def text_width(text: str, scale: int = 1) -> int:
    """The width in art pixels of ``text`` drawn at ``scale`` (art pixels for each cell of the font): the letters and the gap after each but the last."""
    return max(0, len(text) * (GLYPH_WIDTH + GLYPH_GAP) - GLYPH_GAP) * scale


# ---- the canvas ---------------------------------------------------------------------------------------------------------------------------------


class Canvas:
    """The grid of art pixels of a picture, each a place in the palette. Pieces are put on it by whole art pixels; whatever lies outside it is cut off."""

    def __init__(self, width: int = GRID_WIDTH, height: int = GRID_HEIGHT) -> None:
        self.width, self.height = width, height
        self.cells = bytearray(width * height)
        self.palette: list[tuple[int, int, int]] = []
        self._index: dict[tuple[int, int, int], int] = {}

    def colour(self, rgb: tuple[int, int, int]) -> int:
        """The place of a colour in the palette (it is added when it is new)."""
        found = self._index.get(rgb)
        if found is not None:
            return found
        if len(self.palette) >= 256:
            raise CardError("the picture has more than 256 colours")
        self._index[rgb] = len(self.palette)
        self.palette.append(rgb)
        return len(self.palette) - 1

    def copy(self) -> Canvas:
        other = Canvas(self.width, self.height)
        other.cells = bytearray(self.cells)
        other.palette, other._index = list(self.palette), dict(self._index)
        return other

    def rectangle(self, x: int, y: int, width: int, height: int, rgb: tuple[int, int, int]) -> None:
        """Fill a rectangle with one colour."""
        self._fill(x, y, width, height, self.colour(rgb))

    def frame(self, x: int, y: int, width: int, height: int, rgb: tuple[int, int, int], thickness: int = 1) -> None:
        """The outline of a rectangle, ``thickness`` art pixels wide, inside it."""
        self.rectangle(x, y, width, thickness, rgb)
        self.rectangle(x, y + height - thickness, width, thickness, rgb)
        self.rectangle(x, y + thickness, thickness, height - 2 * thickness, rgb)
        self.rectangle(x + width - thickness, y + thickness, thickness, height - 2 * thickness, rgb)

    def picture(self, name: str, x: int, y: int, scale: int = 1, *, tile: tuple[int, int] | None = None, trim: int = 0) -> None:
        """Draw a piece of the site's art (``static/art/<name>.png``) with its top left corner at (x, y), each of its pixels ``scale`` art pixels wide; a pixel that is clear (alpha under 128) is left as it is.
        With ``tile`` = (width, height) of the area, the piece is repeated over that area instead, starting at (x, y). ``trim`` pixels are cut off each edge of the piece first (the tile of parchment has a line round it)."""
        width, height, pixels = _art(name)
        rows = [row[trim : width - trim] for row in pixels[trim : height - trim]]
        piece_w, piece_h = (width - 2 * trim) * scale, (height - 2 * trim) * scale
        if tile is None:
            self._blit(rows, x, y, scale, piece_w, piece_h, x, y, piece_w, piece_h)
            return
        area_w, area_h = tile
        for top in range(y, y + area_h, piece_h):
            for left in range(x, x + area_w, piece_w):
                self._blit(rows, left, top, scale, piece_w, piece_h, x, y, area_w, area_h)

    def _blit(self, rows: Pixels, x: int, y: int, scale: int, piece_w: int, piece_h: int, clip_x: int, clip_y: int, clip_w: int, clip_h: int) -> None:
        for row_at, row in enumerate(rows):
            for step in range(scale):
                target = y + row_at * scale + step
                if not max(0, clip_y) <= target < min(self.height, clip_y + clip_h):
                    continue
                for column, (red, green, blue, alpha) in enumerate(row):
                    if alpha < 128:
                        continue
                    index = self.colour((red, green, blue))
                    start = x + column * scale
                    left, right = max(start, clip_x, 0), min(start + scale, clip_x + clip_w, self.width)
                    if left < right:
                        self.cells[target * self.width + left : target * self.width + right] = bytes([index]) * (right - left)

    def text(self, words: str, x: int, y: int, rgb: tuple[int, int, int], scale: int = 1) -> None:
        """Draw ``words`` in capitals with the top left corner of its first letter at (x, y), each cell of the font ``scale`` art pixels wide. A letter the font lacks is a :class:`CardError`."""
        index = self.colour(rgb)
        at = x
        for letter in words.upper():
            glyph = FONT.get(letter)
            if glyph is None:
                raise CardError(f"the font has no letter {letter!r}")
            for row_at, row in enumerate(glyph):
                for column, cell in enumerate(row):
                    if cell == "#":
                        self._fill(at + column * scale, y + row_at * scale, scale, scale, index)
            at += (GLYPH_WIDTH + GLYPH_GAP) * scale

    def _fill(self, x: int, y: int, width: int, height: int, index: int) -> None:
        left, right, top, bottom = max(0, x), min(self.width, x + width), max(0, y), min(self.height, y + height)
        if left >= right:
            return
        stripe = bytes([index]) * (right - left)
        for row in range(top, bottom):
            self.cells[row * self.width + left : row * self.width + right] = stripe

    def to_png(self) -> bytes:
        """The picture at its real size: each art pixel :data:`ART_PIXEL` real pixels wide and high."""
        wide = self.width * ART_PIXEL
        indices = bytearray(wide * self.height * ART_PIXEL)
        line = bytearray(wide)
        for row in range(self.height):
            source = self.cells[row * self.width : (row + 1) * self.width]
            for step in range(ART_PIXEL):
                line[step::ART_PIXEL] = source
            start = row * ART_PIXEL * wide
            for step in range(ART_PIXEL):
                indices[start + step * wide : start + (step + 1) * wide] = line
        return write_png(self.width * ART_PIXEL, self.height * ART_PIXEL, self.palette, indices)

    def centred(self, words: str, y: int, rgb: tuple[int, int, int], scale: int = 1, *, left: int = 0, width: int | None = None, shift: int = 0) -> None:
        """Draw ``words`` in the middle of the stripe that starts at ``left`` and is ``width`` wide (the whole canvas by default), ``shift`` art pixels to the right (a shadow is drawn first, shifted)."""
        room = self.width if width is None else width
        self.text(words, left + (room - text_width(words, scale)) // 2 + shift, y, rgb, scale)


# ---- the pictures --------------------------------------------------------------------------------------------------------------------------

#: where the three lines of the plate stand: the first line's top, the step from one line to the next, and the size of the letters (cells of the font are this many art pixels wide)
LINE_TOP, LINE_STEP, LINE_SCALE = 56, 39, 4
#: the plate: its border (outer rectangle) and where the tile of parchment goes inside it
PLATE = (16, 43, GRID_WIDTH - 32, 132)


@lru_cache(maxsize=8)
def _ground(footer: str) -> Canvas:
    """What every picture has: the stone, the name of the site with its emblem, the plate of parchment, and ``footer`` under the plate."""
    canvas = Canvas()
    for rgb in FIXED:  # (the colours of the site first, so that the palette starts with them)
        canvas.colour(rgb)
    canvas.picture("tile-stone", 0, 0, 1, tile=(GRID_WIDTH, GRID_HEIGHT))
    canvas.frame(0, 0, GRID_WIDTH, GRID_HEIGHT, SHADOW, 3)
    # the emblem and the name of the site, side by side in the middle of the stone, the name with its shadow
    name = "TRIOFORGE"
    group = 32 + 8 + text_width(name, 3)
    left = (GRID_WIDTH - group) // 2
    canvas.picture("emblem", left, 6, 1)
    canvas.text(name, left + 32 + 8 + 1, 13 + 1, SHADOW, 3)
    canvas.text(name, left + 32 + 8, 13, GOLD, 3)
    # the plate: parchment inside an edge, and a line of the lighter parchment just inside that
    x, y, width, height = PLATE
    canvas.rectangle(x, y, width, height, EDGE)
    canvas.picture("tile-parchment", x + 2, y + 2, 1, tile=(width - 4, height - 4), trim=1)
    canvas.frame(x + 2, y + 2, width - 4, height - 4, PARCHMENT_LIGHT, 1)
    canvas.centred(footer, 182, SHADOW, 3, shift=1)
    canvas.centred(footer, 181, GOLD, 3)
    return canvas


def _lines(canvas: Canvas, lines: Sequence[str]) -> None:
    room = PLATE[2] - 12
    for place, words in enumerate(lines):
        if text_width(words, LINE_SCALE) > room:
            raise CardError(f"{words!r} does not fit its line")
        canvas.centred(words, LINE_TOP + place * LINE_STEP, RED, LINE_SCALE)


def trio_card(names: Sequence[str], level: int) -> bytes:
    """The picture of a trio's page: the names of its three classes, large, one to a line on the parchment (``("Paladin", "Monk", "Berserker")``), and "Best gear at level N" under it."""
    if len(names) != 3:
        raise CardError("a trio has three classes")
    canvas = _ground(f"Best gear at level {int(level)}").copy()
    _lines(canvas, names)
    return canvas.to_png()


def default_card(level: int = 0) -> bytes:
    """The picture of every other page: what the site is, in the same frame. ``level`` is not on it (it is the same for the pages of every level)."""
    canvas = _ground("For EverQuest Legends").copy()
    _lines(canvas, ("Best gear", "for every", "class trio"))
    return canvas.to_png()
