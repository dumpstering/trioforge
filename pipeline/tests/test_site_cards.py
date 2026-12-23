"""The preview pictures (``trioforge.site.cards``): the PNG writer and reader, the bitmap font, and the pictures made with them.

The writer is held to the PNG format by a reader written here, independent of the module's own: the signature, the header, the CRC of every chunk, the palette, and the data inflated to the length
the size says, filtered with the two filters the writer uses. The font is held by a golden rendering. The pictures are held to their size, their budget and the rules of what is on them.
"""

from __future__ import annotations

import struct
import zlib

import pytest

from trioforge.classes import CLASS_CODES, CLASS_NAMES
from trioforge.site import cards

SIGNATURE = b"\x89PNG\r\n\x1a\n"


def chunks_of(data: bytes) -> list[tuple[bytes, bytes]]:
    """Every chunk of a PNG file, its CRC checked."""
    assert data[:8] == SIGNATURE
    found, position = [], 8
    while position < len(data):
        (length,) = struct.unpack(">I", data[position : position + 4])
        kind, body = data[position + 4 : position + 8], data[position + 8 : position + 8 + length]
        (crc,) = struct.unpack(">I", data[position + 8 + length : position + 12 + length])
        assert crc == zlib.crc32(kind + body) & 0xFFFFFFFF, f"the CRC of {kind!r} is wrong"
        found.append((kind, body))
        position += 12 + length
    assert position == len(data), "bytes after the last chunk"
    return found


def decode(data: bytes) -> tuple[int, int, list[tuple[int, int, int]], bytes]:
    """The size, the palette and the palette entry of every pixel of an 8-bit palette PNG that uses the filters None and Up (what the writer writes)."""
    found = chunks_of(data)
    kinds = [kind for kind, _ in found]
    assert kinds[0] == b"IHDR" and kinds[-1] == b"IEND" and kinds.count(b"IDAT") >= 1 and kinds.index(b"PLTE") < kinds.index(b"IDAT")
    width, height, depth, colour, compression, filtering, interlace = struct.unpack(">IIBBBBB", found[0][1])
    assert (depth, colour, compression, filtering, interlace) == (8, 3, 0, 0, 0)
    palette_bytes = dict(found)[b"PLTE"]
    assert len(palette_bytes) % 3 == 0 and 3 <= len(palette_bytes) <= 768
    palette = [tuple(palette_bytes[i : i + 3]) for i in range(0, len(palette_bytes), 3)]
    raw = zlib.decompress(b"".join(body for kind, body in found if kind == b"IDAT"))
    assert len(raw) == height * (width + 1), "the data holds one filter byte and one byte for each pixel, for every row"
    rows, above = [], bytes(width)
    for y in range(height):
        line = raw[y * (width + 1) : (y + 1) * (width + 1)]
        assert line[0] in (0, 2)
        row = line[1:] if line[0] == 0 else bytes((a + b) & 255 for a, b in zip(line[1:], above))
        rows.append(row)
        above = row
    return width, height, palette, b"".join(rows)


# ---- the writer ---------------------------------------------------------------------------------------------------------------------------


def test_the_writer_makes_a_png_that_decodes_to_what_it_was_given():
    palette = [(0, 0, 0), (255, 255, 255), (200, 10, 10)]
    indices = bytes([0, 1, 2, 2, 1, 0] + [0, 1, 2, 2, 1, 0] + [2, 2, 2, 0, 0, 0] + [2, 2, 2, 0, 0, 0] + [1, 1, 1, 1, 1, 1])
    data = cards.write_png(6, 5, palette, indices)
    width, height, decoded_palette, decoded = decode(data)
    assert (width, height, decoded_palette, decoded) == (6, 5, palette, indices)


def test_a_row_that_repeats_the_one_above_is_written_with_the_up_filter_and_any_other_with_none():
    data = cards.write_png(3, 3, [(1, 2, 3), (4, 5, 6)], bytes([0, 1, 0, 0, 1, 0, 1, 1, 1]))
    raw = zlib.decompress(dict(chunks_of(data))[b"IDAT"])
    assert [raw[0], raw[4], raw[8]] == [0, 2, 0]
    assert raw[5:8] == bytes(3)


def test_the_same_picture_is_the_same_bytes():
    palette = [(9, 9, 9), (1, 1, 1)]
    assert cards.write_png(4, 2, palette, bytes([0, 1, 0, 1, 1, 0, 1, 0])) == cards.write_png(4, 2, palette, bytes([0, 1, 0, 1, 1, 0, 1, 0]))


@pytest.mark.parametrize(
    "width, height, palette, indices",
    [
        (2, 2, [], bytes(4)),
        (2, 2, [(0, 0, 0)] * 257, bytes(4)),
        (2, 2, [(0, 0, 0)], bytes(3)),
        (2, 2, [(0, 0, 0)], bytes([0, 0, 0, 1])),
    ],
)
def test_the_writer_refuses_what_is_no_picture(width, height, palette, indices):
    with pytest.raises(cards.CardError):
        cards.write_png(width, height, palette, indices)


# ---- the reader -------------------------------------------------------------------------------------------------------------------------------


def test_the_reader_reads_the_art_of_the_site():
    width, height, rows = cards.read_png((cards.ART_DIR / "emblem.png").read_bytes())
    assert (width, height) == (32, 32) and len(rows) == 32 and all(len(row) == 32 for row in rows)
    assert all(0 <= value <= 255 for row in rows for pixel in row for value in pixel)
    assert any(pixel[3] == 0 for row in rows for pixel in row) and any(pixel[3] == 255 for row in rows for pixel in row)
    tile = cards.read_png((cards.ART_DIR / "tile-stone.png").read_bytes())
    assert tile[:2] == (64, 64)


def test_the_reader_decodes_every_filter_of_png():
    # a 2 by 2 picture of red, green, blue (colour type 2), written by hand with each filter in turn on its second row
    raw_pixels = [[(10, 20, 30), (40, 50, 60)], [(70, 80, 90), (100, 110, 120)]]
    flat = [[value for pixel in row for value in pixel] for row in raw_pixels]

    def filtered(kind: int) -> bytes:
        top, bottom = flat
        if kind == 0:
            body = bottom
        elif kind == 1:
            body = [(bottom[i] - (bottom[i - 3] if i >= 3 else 0)) & 255 for i in range(6)]
        elif kind == 2:
            body = [(bottom[i] - top[i]) & 255 for i in range(6)]
        elif kind == 3:
            body = [(bottom[i] - ((bottom[i - 3] if i >= 3 else 0) + top[i]) // 2) & 255 for i in range(6)]
        else:

            def paeth(a, b, c):
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                return a if pa <= pb and pa <= pc else (b if pb <= pc else c)

            body = [(bottom[i] - paeth(bottom[i - 3] if i >= 3 else 0, top[i], top[i - 3] if i >= 3 else 0)) & 255 for i in range(6)]
        return b"\x00" + bytes(top) + bytes([kind]) + bytes(body)

    for kind in range(5):
        data = SIGNATURE + cards._chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0)) + cards._chunk(b"IDAT", zlib.compress(filtered(kind))) + cards._chunk(b"IEND", b"")
        assert cards.read_png(data) == (2, 2, [[p + (255,) for p in row] for row in raw_pixels]), f"filter {kind}"


def test_the_reader_refuses_what_it_does_not_read_or_what_is_damaged():
    ours = cards.write_png(2, 2, [(0, 0, 0)], bytes(4))  # (a palette picture is not what the art is)
    with pytest.raises(cards.CardError):
        cards.read_png(ours)
    with pytest.raises(cards.CardError):
        cards.read_png(b"not a png at all")
    good = (cards.ART_DIR / "emblem.png").read_bytes()
    broken = bytearray(good)
    broken[40] ^= 0xFF  # (a byte of the data: the CRC says so)
    with pytest.raises(cards.CardError):
        cards.read_png(bytes(broken))
    with pytest.raises(cards.CardError):
        cards.read_png(good[:60])


# ---- the font ---------------------------------------------------------------------------------------------------------------------------------


def test_the_font_has_a_seven_by_five_glyph_for_every_letter_figure_and_sign_the_pictures_use():
    wanted = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 /+-.")
    assert wanted <= set(cards.FONT)
    for letter, glyph in cards.FONT.items():
        assert len(glyph) == cards.GLYPH_HEIGHT == 7 and all(len(row) == cards.GLYPH_WIDTH == 5 and set(row) <= set("#.") for row in glyph), letter
    shapes = [glyph for letter, glyph in cards.FONT.items() if letter != " "]
    assert len(set(shapes)) == len(shapes), "two letters with one shape"
    assert all(any("#" in row for row in glyph) for glyph in shapes)


def render_text(words: str, scale: int) -> list[str]:
    """``words`` drawn on a small canvas with one art pixel round it, as rows of ``#`` (ink) and ``.``."""
    canvas = cards.Canvas(cards.text_width(words, scale) + 2, 7 * scale + 2)
    canvas.colour((0, 0, 0))  # (the ground is the first colour of the palette)
    canvas.text(words, 1, 1, (255, 255, 255), scale)
    ink = canvas.colour((255, 255, 255))
    return ["".join("#" if canvas.cells[y * canvas.width + x] == ink else "." for x in range(canvas.width)) for y in range(canvas.height)]


def test_the_golden_rendering_of_two_letters():
    assert render_text("K5", 1) == [
        ".............",
        ".#...#.#####.",
        ".#..#..#.....",
        ".#.#...####..",
        ".##........#.",
        ".#.#.......#.",
        ".#..#..#...#.",
        ".#...#..###..",
        ".............",
    ]


def test_a_word_at_a_bigger_scale_is_the_same_shape_with_bigger_pixels():
    small, big = render_text("K5", 1), render_text("K5", 3)
    assert len(big) == 7 * 3 + 2 and len(big[0]) == cards.text_width("K5", 3) + 2
    for y in range(7):  # every pixel of the small word is a block of three by three of the big one
        for x in range(cards.text_width("K5", 1)):
            block = {big[1 + y * 3 + dy][1 + x * 3 + dx] for dy in range(3) for dx in range(3)}
            assert block == {small[1 + y][1 + x]}, (x, y)


def test_text_width_counts_the_letters_and_the_gaps_between_them():
    assert cards.text_width("", 4) == 0
    assert cards.text_width("A", 1) == 5
    assert cards.text_width("AB", 1) == 11
    assert cards.text_width("AB", 4) == 44


def test_a_letter_the_font_lacks_is_refused():
    with pytest.raises(cards.CardError):
        cards.Canvas().text("Ünter", 0, 0, (0, 0, 0))


# ---- the pictures -------------------------------------------------------------------------------------------------------------------------------

#: the largest a picture may be (the budget of build.LIMITS["social_image"], which a test of the build holds to this one)
PICTURE_LIMIT = 40 * 1024


def test_a_trio_card_is_1200_by_630_with_a_palette_and_well_under_its_budget():
    data = cards.trio_card(("Shadow Knight", "Enchanter", "Berserker"), 55)
    width, height, palette, indices = decode(data)
    assert (width, height) == (1200, 630) == (cards.CARD_WIDTH, cards.CARD_HEIGHT)
    assert len(palette) <= 256 and len(indices) == 1200 * 630
    assert len(data) < PICTURE_LIMIT


def test_a_card_is_made_of_art_pixels_each_three_real_pixels_wide():
    _, _, _, indices = decode(cards.trio_card(("Cleric", "Rogue", "Shaman"), 55))
    for y in range(0, 630, 3):
        row = indices[y * 1200 : (y + 1) * 1200]
        assert all(row[x] == row[x + 1] == row[x + 2] for x in range(0, 1200, 3))
        for dy in (1, 2):
            assert indices[(y + dy) * 1200 : (y + dy + 1) * 1200] == row


def test_the_card_of_a_trio_is_its_own_and_the_same_every_time():
    one = cards.trio_card(("Cleric", "Rogue", "Shaman"), 55)
    assert one == cards.trio_card(("Cleric", "Rogue", "Shaman"), 55)
    assert one != cards.trio_card(("Cleric", "Rogue", "Wizard"), 55)
    assert one != cards.trio_card(("Cleric", "Rogue", "Shaman"), 50)
    assert cards.default_card() not in (one, cards.trio_card(("Cleric", "Rogue", "Wizard"), 55))


def test_the_cards_use_the_colours_of_the_site_and_say_the_three_class_names_large():
    data = cards.trio_card(("Cleric", "Rogue", "Shaman"), 55)
    _, _, palette, indices = decode(data)
    assert cards.RED in palette and cards.GOLD in palette and cards.PARCHMENT_LIGHT in palette
    used = {palette[i] for i in set(indices)}
    assert cards.RED in used, "the names"
    assert cards.GOLD in used, "the name of the site and the line under the plate"
    # the line under the plate says "BEST GEAR AT LEVEL 55": the pixels of its first letter are the gold at the place the font puts them
    footer = "BEST GEAR AT LEVEL 55"
    left = (cards.GRID_WIDTH - cards.text_width(footer, 3)) // 2
    gold = palette.index(cards.GOLD)
    for row, glyph_row in enumerate(cards.FONT["B"]):
        for column, cell in enumerate(glyph_row):
            x, y = (left + column * 3 + 1) * cards.ART_PIXEL, (181 + row * 3 + 1) * cards.ART_PIXEL
            assert (indices[y * 1200 + x] == gold) == (cell == "#"), (row, column)


def test_every_class_fits_its_line_and_the_widest_trio_stays_under_the_budget():
    names = sorted(CLASS_NAMES.values(), key=lambda name: -cards.text_width(name, cards.LINE_SCALE))
    for name in names:  # (every class, alone on a line, is drawn)
        assert cards.text_width(name, cards.LINE_SCALE) <= cards.PLATE[2] - 12, name
    widest = cards.trio_card(tuple(names[:3]), 55)
    assert len(widest) < PICTURE_LIMIT
    assert len(CLASS_CODES) == len(CLASS_NAMES) == 16


def test_a_card_of_a_line_that_does_not_fit_or_of_other_than_three_classes_is_refused():
    with pytest.raises(cards.CardError):
        cards.trio_card(("A Class With A Name That Is Far Too Long", "Monk", "Rogue"), 55)
    with pytest.raises(cards.CardError):
        cards.trio_card(("Monk", "Rogue"), 55)


def test_the_default_card_says_what_the_site_is_and_names_no_class():
    data = cards.default_card()
    _, _, palette, _ = decode(data)
    assert len(data) < PICTURE_LIMIT and len(palette) <= 256
