"""The last step of a build, the folder of the new site taking the place of the old one: a refusal of the system for a permission (on Windows, "Access is denied" while something that scans or indexes the files
still holds a handle on the folder) is tried again, three times in all with a second between, before it stops the build; any other failure is not tried again, and whenever the swap fails the old folder is put back."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from trioforge.site import build


def folders(tmp_path: Path):
    """An old output in place, and a new folder beside it that is to take its place."""
    out = tmp_path / "dist"
    build._write(out, {"index.html": b"<p>old</p>", "a/b.txt": b"old b"})
    new = tmp_path / "dist.new.trioforge-tmp"
    (new / "a").mkdir(parents=True)
    (new / "index.html").write_bytes(b"<p>new</p>")
    (new / "a" / "b.txt").write_bytes(b"new b")
    return out, new, tmp_path / "dist.new.old.trioforge-tmp"


def refusing(monkeypatch, failures: dict[str, list[Exception]]):
    """``os.replace`` that raises the listed errors, in order, for the move of the folder whose name ends with the key, then does what it should; and the sleeps of the build, noted and not slept."""
    real = os.replace
    attempts: list[str] = []
    slept: list[float] = []

    def replace(source, target):
        key = "new" if str(source).endswith(build.TEMP_SUFFIX) and ".old" not in Path(source).name else "old"
        attempts.append(key)
        if failures.get(key):
            raise failures[key].pop(0)
        return real(source, target)

    monkeypatch.setattr(os, "replace", replace)
    monkeypatch.setattr(build.time, "sleep", slept.append)
    return attempts, slept


def denied() -> PermissionError:
    return PermissionError(13, "Access is denied")


def test_a_swap_that_is_refused_for_a_permission_twice_goes_through_the_third_time(tmp_path, monkeypatch):
    out, new, aside = folders(tmp_path)
    attempts, slept = refusing(monkeypatch, {"new": [denied(), denied()]})
    build._swap(new, out, aside)
    assert attempts.count("new") == 3 and slept == [1.0, 1.0]
    assert (out / "index.html").read_bytes() == b"<p>new</p>" and (out / "a" / "b.txt").read_bytes() == b"new b"
    assert not aside.exists() and not new.exists()


def test_the_move_of_the_old_folder_aside_is_tried_again_too(tmp_path, monkeypatch):
    out, new, aside = folders(tmp_path)
    attempts, slept = refusing(monkeypatch, {"old": [denied()]})
    build._swap(new, out, aside)
    assert slept == [1.0] and (out / "index.html").read_bytes() == b"<p>new</p>"


def test_a_swap_that_is_refused_three_times_stops_the_build_and_puts_the_old_folder_back(tmp_path, monkeypatch):
    out, new, aside = folders(tmp_path)
    attempts, slept = refusing(monkeypatch, {"new": [denied(), denied(), denied(), denied()]})
    with pytest.raises(build.BuildError, match="could not put the new build in the place of"):
        build._swap(new, out, aside)
    assert attempts.count("new") == 3 and slept == [1.0, 1.0]  # (three tries, a second apart: no fourth)
    assert (out / "index.html").read_bytes() == b"<p>old</p>" and (out / "a" / "b.txt").read_bytes() == b"old b"
    assert not aside.exists() and new.exists()


def test_a_failure_that_is_not_a_refusal_for_a_permission_is_not_tried_again(tmp_path, monkeypatch):
    out, new, aside = folders(tmp_path)
    attempts, slept = refusing(monkeypatch, {"new": [OSError(28, "No space left on device")]})
    with pytest.raises(build.BuildError, match="could not put the new build in the place of"):
        build._swap(new, out, aside)
    assert attempts.count("new") == 1 and slept == []
    assert (out / "index.html").read_bytes() == b"<p>old</p>"
