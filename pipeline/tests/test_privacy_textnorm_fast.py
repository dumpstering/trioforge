"""The tokenizers of a line that has a character outside ASCII read each run of ASCII letters and digits with the pattern of the ASCII path, and every other run character by character, as they always did.

The reference here is the character-by-character reading of every run (the code the fast path replaced, kept in this file), and the lines are made of both kinds of runs, so that a fast path that reads a run
differently from the loop is found: the spans, the tokens and their order must be the same."""

from __future__ import annotations

import itertools
import random

import pytest

from trioforge.privacy import textnorm
from trioforge.privacy.textnorm import ALNUM_RUN, MIN_TOKEN, _capital_run_pieces, _split_run


def reference_generic_spans(line):
    for run in ALNUM_RUN.finditer(line):
        base = run.start()
        text = run.group()
        for start, end in _split_run(text):
            token = text[start:end].casefold()
            if len(token) >= MIN_TOKEN:
                yield base + start, base + end, token


def reference_capital_run_extras(line):
    found = []
    for run in ALNUM_RUN.finditer(line):
        base = run.start()
        text = run.group()
        size = len(text)
        index = 0
        while index < size:
            if not text[index].isupper():
                index += 1
                continue
            stop = index
            while stop < size and text[stop].isupper():
                stop += 1
            if stop - index >= 2 and stop < size and text[stop].islower():
                end = stop
                while end < size and text[end].islower():
                    end += 1
                found.extend(_capital_run_pieces(line, base + index, base + stop, base + end))
                index = end
            else:
                index = stop
    return found


#: letters and digits of both cases, and what a run of ASCII sits beside: marks that end a run, underscore (which is not part of one), letters of other scripts, and the fullwidth forms
ALPHABET = list("abzAZBY019") + list("-_ .'") + ["é", "Ω", "ω", "Д", "ｚ", "Ｚ", "ß", "İ", "ǅ"]


def lines():
    rng = random.Random(20261215)
    for _ in range(40000):
        yield "".join(rng.choice(ALPHABET) for _ in range(rng.randint(0, 24)))


def test_every_short_run_of_ascii_letters_and_digits_is_read_as_the_loop_reads_it():
    for length in range(1, 8):
        for letters in itertools.product("aAbZ09", repeat=length):
            run = "".join(letters)
            line = run + " é"  # (a line with a character outside ASCII, so that it takes the path of such lines)
            assert list(textnorm.generic_spans(line)) == list(reference_generic_spans(line)), line
            assert textnorm.capital_run_extras(line) == reference_capital_run_extras(line), line


@pytest.mark.parametrize("extra", ["", " é", "Ω", "Ｚorblax"])
def test_a_line_of_mixed_runs_is_read_as_the_loop_reads_it(extra):
    for line in lines():
        line = line + extra
        assert list(textnorm.generic_spans(line)) == list(reference_generic_spans(line)), line
        assert textnorm.capital_run_extras(line) == reference_capital_run_extras(line), line


def test_the_lines_of_a_page_with_a_character_outside_ascii_give_the_same_tokens():
    page = "<title>Zorblax Gear · TrioForge</title><h1>ZORBLAXBis and ZORBLAXgear and zOrBlAx</h1>" + "<p>The Cloth Cap of the Archmage (w90040) needs 12 AGI, 3DEX and ABCd.</p>" * 20
    assert list(textnorm.generic_spans(page)) == list(reference_generic_spans(page))
    assert textnorm.capital_run_extras(page) == reference_capital_run_extras(page)
