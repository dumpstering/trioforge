"""``pipeline/tests/exalt_preview.py`` writes the two files of the effects layer into a copy of the fixture results, and refuses to write into the committed fixtures: any folder inside the checkout's ``fixtures/``."""

from __future__ import annotations

import sys

import exalt_preview
import frozen
import pytest

from trioforge.effects import fixtures as effects_fixtures

FIXTURES = frozen.REPO / "fixtures"


@pytest.fixture
def writes(monkeypatch):
    """What ``trioforge.effects.fixtures.write_site_fixture``, the writer the helper calls, is asked to write into (it is not run: a run into a committed folder is what the refusal is for)."""
    asked = []
    monkeypatch.setattr(effects_fixtures, "write_site_fixture", lambda target, *args, **kwargs: asked.append(target) or {})
    monkeypatch.setattr(sys, "path", list(sys.path))  # (the script puts its own folders first on the path)
    return asked


REFUSED = {
    "the fixture results": FIXTURES / "site" / "results",
    "another folder of results": FIXTURES / "site" / "results-solved",
    "a folder inside the results": FIXTURES / "site" / "results" / "pal-mnk-ber",
    "the frozen root": FIXTURES / "frozen-level-50",
    "the fixtures folder itself": FIXTURES,
    "a folder of the fixtures that does not exist yet": FIXTURES / "site" / "results-new",
    "a spelling with a parent": FIXTURES / "site" / ".." / "site" / "results-solved",
}


@pytest.mark.parametrize("target", REFUSED.values(), ids=REFUSED.keys())
def test_a_folder_inside_the_fixtures_is_refused_before_anything_is_written(target, writes, capsys):
    assert exalt_preview.main([str(target)]) == 2
    assert writes == []
    assert "fixtures/" in capsys.readouterr().err


def test_a_folder_outside_the_fixtures_is_given_the_files(tmp_path, writes):
    for target in (tmp_path / "copy", frozen.REPO / "build" / "preview-results-exalt"):
        assert exalt_preview.main([str(target)]) == 0
        assert writes[-1] == target
    assert len(writes) == 2


#: the extended-length spelling of a Windows path (the prefix, then the path as usual): a resolved path keeps it, so it is a spelling the comparison has to know
EXTENDED = "\\\\?\\"
WINDOWS_ONLY = pytest.mark.skipif(sys.platform != "win32", reason="the extended-length spelling is Windows'")


@WINDOWS_ONLY
@pytest.mark.parametrize(
    "target",
    [
        FIXTURES / "site" / "results",
        FIXTURES / "site" / "results-solved",
        FIXTURES / "site" / "results" / "pal-mnk-ber",
        FIXTURES,
        FIXTURES / "site" / "results-new",  # (a folder that does not exist yet)
    ],
    ids=["the fixture results", "another folder of results", "a folder inside the results", "the fixtures folder itself", "a folder that does not exist yet"],
)
def test_a_folder_inside_the_fixtures_is_refused_in_the_extended_length_spelling_too(target, writes, capsys):
    assert exalt_preview.main([EXTENDED + str(target)]) == 2
    assert writes == []
    assert "fixtures/" in capsys.readouterr().err


@WINDOWS_ONLY
def test_the_extended_length_spelling_in_another_case_is_refused_too(writes, capsys):
    assert exalt_preview.main([EXTENDED + str(FIXTURES / "site" / "results").swapcase()]) == 2
    assert writes == []


@WINDOWS_ONLY
def test_a_folder_outside_the_fixtures_is_given_the_files_in_the_extended_length_spelling_too(tmp_path, writes):
    assert exalt_preview.main([EXTENDED + str(tmp_path / "copy")]) == 0
    assert len(writes) == 1


def test_the_arguments_are_one_folder(writes, capsys):
    assert exalt_preview.main([]) == 2 and exalt_preview.main(["a", "b"]) == 2
    assert writes == [] and "usage" in capsys.readouterr().err
