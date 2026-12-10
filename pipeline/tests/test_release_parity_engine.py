"""Which parity a release is held to is decided by the engine its site will ship, by the same rule the site build uses for the browser engine.

The browser engine is frozen at level 50 and at the frozen rules (``fixtures/frozen-level-50/rules/rules.json``, byte for byte): a site of any other level is built with ``--engine remote`` and
answered by the kit service. So the release build runs the browser parity (``tests-js``) only for a release of that level made from those rules, and the service parity for every other.
"""

from __future__ import annotations

import frozen
import pytest

from trioforge.precompute import release
from trioforge.site import build


def other_rules(tmp_path, tail: bytes = b"\n"):
    path = tmp_path / "rules.json"
    path.write_bytes(frozen.RULES_FILE.read_bytes() + tail)
    return path


def test_the_site_build_names_the_problem_the_check_raises(tmp_path):
    assert build.browser_engine_problem(50, frozen.RULES_FILE) is None
    assert "frozen at level 50 and these results are for level 55" in build.browser_engine_problem(55, frozen.RULES_FILE)
    assert "is not that file, byte for byte" in build.browser_engine_problem(50, other_rules(tmp_path))
    assert "cannot be read" in build.browser_engine_problem(50, tmp_path / "no-such-rules.json")
    for level, rules in ((55, frozen.RULES_FILE), (50, other_rules(tmp_path))):  # (the check says what the question answers, in the same words)
        with pytest.raises(build.BuildError) as raised:
            build.check_browser_engine_frozen(level, rules)
        assert str(raised.value) == build.browser_engine_problem(level, rules)
    build.check_browser_engine_frozen(50, frozen.RULES_FILE)


def test_a_release_at_level_50_made_from_the_frozen_rules_is_held_to_the_browser_engine(tmp_path):
    assert release.parity_engine(50, frozen.RULES_FILE) == "browser"
    copy = tmp_path / "copy.json"
    copy.write_bytes(frozen.RULES_FILE.read_bytes())
    assert release.parity_engine(50, copy) == "browser"  # (a copy of the frozen rules is the frozen rules)


def test_a_release_of_another_level_or_made_from_other_rules_is_held_to_the_service(tmp_path):
    assert release.parity_engine(55, frozen.RULES_FILE) == "service"
    assert release.parity_engine(51, frozen.RULES_FILE) == "service"
    assert release.parity_engine(50, other_rules(tmp_path)) == "service"  # (one byte more: the twin is held to the numbers of the frozen rules)
    assert release.parity_engine(50, tmp_path / "no-such-rules.json") == "service"


def test_the_release_asks_the_site_builds_own_question_and_does_not_make_its_own(tmp_path, monkeypatch):
    monkeypatch.setattr(build, "browser_engine_problem", lambda level, rules: "a reason the browser engine cannot be held to this release")
    assert release.parity_engine(50, frozen.RULES_FILE) == "service"
    monkeypatch.setattr(build, "browser_engine_problem", lambda level, rules: None)
    assert release.parity_engine(55, other_rules(tmp_path)) == "browser"
