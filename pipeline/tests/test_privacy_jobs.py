"""The scan of the files named on the command line with several processes (``--jobs``): the findings, their order, the summary line and the exit code are those of the scan in one process, whatever the number of jobs.

The tree is made of files that hold a finding of every kind of rule the scanner has (names on the denylist in several forms, log-shaped lines, a path into a profile folder, words that point at the game client's
program file, the private seen flags and the private exporter's output, archives, a PDF and an LFS pointer) and of clean files in between, and is scanned once in one process and once in several, with the key and
without it. Every string shaped like a log line is built from pieces (see ``test_privacy_helpers``), so that the repository passes its own scanner.
"""

from __future__ import annotations

import base64
import json
import os

import pytest

from test_privacy_helpers import (  # noqa: F401  (fixtures are used by name)
    PROVENANCE_WORDS,
    call_main,
    gitenv,
    keyfile,
    loot_line,
    parse_output,
    repo,
    run_cli,
    self_line,
    tell_line,
    timestamp_prefix,
    who_line,
    windows_profile,
    write,
)
from trioforge.privacy import scan as S
from trioforge.privacy.gitio import FileReadError, ScanError

SEEN = "seen" + "-in-" + "game"
EXPORT = {"version": "2026-10-14", "license": "CC BY-SA 4.0", "keys": ["w1001", "w99638"]}
LFS_POINTER = "version https://git-lfs.github.com/spec/v1\noid sha256:" + "ab" * 32 + "\nsize 12345\n"


def plant(repo, clean: int = 30) -> None:
    """Write the files that hold a finding of each kind, and ``clean`` files that hold none, in folders whose names put them in several places of the sorted order."""
    for number in range(clean):
        write(repo, f"{'abcdef'[number % 6]}-clean/file-{number:03d}.txt", f"nothing to find here {number}\nThe Cloth Cap of the Archmage, level {number}.\n")
    write(repo, "deny/ascii.txt", "hello Zorblax\nquimmet here\nand Zorblax again\n")
    write(repo, "deny/caps.txt", "ZORBLAXgear and ZorBlax and QUIMMETBis\n")
    write(repo, "deny/nonascii.txt", "café · Zorblax · title and éé quimmet\n" * 3)
    write(repo, "deny/wrapped.txt", "Zor-\nblax crash\n")
    write(repo, "deny/utf16.txt", "hello Zorblax\n".encode("utf-16"))
    write(repo, "deny/b64.txt", "id: " + base64.b64encode(b"Zorblax is here again").decode() + "\n")
    write(repo, "deny/homoglyph.txt", "Zоrblax\n")
    write(repo, "deny/zorblax-in-the-name.txt", "a file whose name is the finding\n")
    write(repo, "deny/binary.bin", b"\x00" * 8192 + b"\nZorblax tells you, hi\n")
    write(repo, "logs/chat.txt", "\n".join([timestamp_prefix() + tell_line(), loot_line(), who_line(), self_line(), self_line("shout", "hello")]) + "\n")
    write(repo, "logs/profile.txt", f"see {windows_profile('Someone')} for the rest\n")
    write(repo, "logs/provenance.txt", "\n".join(f"{name}: {word}" for name, word in PROVENANCE_WORDS.items()) + "\n")
    write(repo, "flags/seen-flags.json", "[]\n")
    write(repo, "out/build/page.txt", "a file under a folder named build\n")
    write(repo, "arch/logs.zip", b"PK\x03\x04 not really a zip")
    write(repo, "arch/magic.dat", b"PK\x03\x04 another")
    write(repo, "docs/doc.pdf", b"%PDF-1.4 text")
    write(repo, "docs/magic.dat", b"%PDF-1.7 text")
    write(repo, "lfs/pointer.bin", LFS_POINTER)
    write(repo, "json/reason.json", json.dumps({"items": [{"key": "w1", "evidence": {"reasons": [{"code": SEEN, "seal": "measured", "text": "x"}]}}]}) + "\n")
    write(repo, "json/export.json", json.dumps(EXPORT) + "\n")


def run(repo, *arguments, tty: bool = False, env=None):
    return call_main([".", *arguments], cwd=repo, tty=tty, env=env)


def recording(monkeypatch) -> list[int]:
    """The sizes of the scans that were handed to processes (the real work is still done)."""
    handed: list[int] = []
    real = S._map_in_processes

    def noted(function, tasks, jobs, *rest):
        handed.append(len(tasks))
        return real(function, tasks, jobs, *rest)

    monkeypatch.setattr(S, "_map_in_processes", noted)
    return handed


def test_the_findings_their_order_the_summary_and_the_exit_code_are_those_of_the_scan_in_one_process(repo, keyfile, monkeypatch):
    plant(repo)
    monkeypatch.setattr(S, "POOL_MIN_FILES", 2)
    handed = recording(monkeypatch)
    one = run(repo, "--key-file", keyfile, "--jobs", "1")
    assert handed == []
    several = run(repo, "--key-file", keyfile, "--jobs", "3")
    assert len(handed) == 1 and handed[0] > 10  # (the files were cut into tasks for the processes)
    assert several == one
    code, out, err = one
    found = parse_output(out)
    assert code == 1 and err == "" and len(found) > 20
    seen = {finding["rule"] for finding in found}
    assert {"denylist", "seen-flags", "build-path", "archive", "pdf", "lfs", "provenance", "seen-reason", "seen-export"} <= seen
    assert len(seen) >= 12  # (the log-shaped rules too)
    assert out.splitlines()[-1].startswith("privacy scan: ") and " findings" in out.splitlines()[-1]


def test_the_scan_without_a_key_is_the_same_in_several_processes(repo, monkeypatch):
    plant(repo)
    monkeypatch.setattr(S, "POOL_MIN_FILES", 2)
    handed = recording(monkeypatch)
    one = run(repo, "--jobs", "1")
    several = run(repo, "--jobs", "4")
    assert len(handed) == 1 and several == one
    assert "denylist check skipped (no key)" in one[1] and one[0] == 1


def test_a_clean_tree_is_clean_in_several_processes_with_the_same_summary(repo, keyfile, monkeypatch):
    for number in range(40):
        write(repo, f"clean/{number:03d}.txt", f"nothing {number}\n")
    monkeypatch.setattr(S, "POOL_MIN_FILES", 2)
    handed = recording(monkeypatch)
    one, several = run(repo, "--key-file", keyfile, "--jobs", "1"), run(repo, "--key-file", keyfile, "--jobs", "3")
    assert len(handed) == 1 and several == one and one[0] == 0 and one[1].splitlines()[-1].endswith(" files, 0 findings")


def test_a_scan_of_fewer_files_than_the_minimum_stays_in_one_process(repo, keyfile, monkeypatch):
    plant(repo, clean=5)
    handed = recording(monkeypatch)
    several = run(repo, "--key-file", keyfile, "--jobs", "4")
    assert handed == [] and several == run(repo, "--key-file", keyfile, "--jobs", "1")


def test_the_explained_matches_are_only_made_in_one_process(repo, keyfile, monkeypatch):
    plant(repo, clean=3)
    monkeypatch.setattr(S, "POOL_MIN_FILES", 2)
    handed = recording(monkeypatch)
    explained = run(repo, "--key-file", keyfile, "--explain", "--jobs", "4", tty=True)
    assert handed == [] and explained[0] == 1 and "->" in explained[1]


@pytest.mark.parametrize("value", ["0", "-1", "many", "2.5"])
def test_a_number_of_jobs_below_one_or_not_a_number_is_a_usage_error(repo, keyfile, value):
    write(repo, "f.txt", "x\n")
    code, out, err = run(repo, "--key-file", keyfile, "--jobs", value)
    assert code == 2 and "usage error: --jobs" in err and value not in err


def test_the_default_number_of_jobs_leaves_two_processors_free_and_is_at_least_one(monkeypatch):
    for processors, wanted in ((24, 22), (4, 2), (3, 1), (2, 1), (1, 1), (None, 1)):
        monkeypatch.setattr(S.os, "cpu_count", lambda processors=processors: processors)
        assert S.default_jobs() == wanted


def test_nothing_is_handed_to_the_processes_by_the_environment_or_a_file(repo, keyfile, monkeypatch, tmp_path):
    plant(repo, clean=5)
    monkeypatch.setattr(S, "POOL_MIN_FILES", 2)
    monkeypatch.setenv("TMP", str(tmp_path / "scratch"))
    monkeypatch.setenv("TEMP", str(tmp_path / "scratch"))
    monkeypatch.setenv("TMPDIR", str(tmp_path / "scratch"))
    (tmp_path / "scratch").mkdir()
    before = dict(os.environ)
    code, out, err = run(repo, "--key-file", keyfile, "--jobs", "2", env=dict(os.environ))
    assert dict(os.environ) == before  # (the scan sets no variable)
    assert list((tmp_path / "scratch").iterdir()) == []  # (and writes no file for the processes to read)
    assert code == 1 and err == ""


def test_a_file_that_cannot_be_read_stops_the_scan_with_the_first_of_them_in_the_order_of_the_files(tmp_path):
    for name in ("a.txt", "d.txt"):
        (tmp_path / name).write_text("fine\n", encoding="utf-8")
    real_of = {name: str(tmp_path / name) for name in ("a.txt", "b-missing.txt", "c-missing.txt", "d.txt")}
    with pytest.raises(FileReadError) as stopped:
        S.scan_files_in_processes(sorted(real_of), real_of, None, set(), set(), jobs=2)
    assert stopped.value.path == "b-missing.txt"


def test_a_process_that_stops_without_an_answer_fails_the_scan_and_is_never_a_clean_result():
    with pytest.raises(ScanError, match="not complete"):
        list(S._map_in_processes(os._exit, [3, 3, 3], 2))


def test_the_files_scanned_are_counted_as_in_one_process(tmp_path):
    names = [f"f{number:02d}.txt" for number in range(20)]
    for name in names:
        (tmp_path / name).write_text("fine\n", encoding="utf-8")
    real_of = {name: str(tmp_path / name) for name in names}
    stats = {"files": 5, "skipped": 1}
    assert S.scan_files_in_processes(names, real_of, None, set(), set(), stats=stats, jobs=3) == []
    assert stats == {"files": 25, "skipped": 1}


def test_the_command_in_its_own_process_scans_a_large_tree_as_it_does_with_one_job(repo, keyfile):
    """``python -m trioforge.privacy.scan`` runs the module as ``__main__``, which each process of the pool starts from again, and the minimum of files is the real one."""
    plant(repo, clean=S.POOL_MIN_FILES)
    one = run_cli([".", "--key-file", keyfile, "--jobs", "1"], repo, process=True)
    several = run_cli([".", "--key-file", keyfile, "--jobs", "3"], repo, process=True)
    assert one.returncode == several.returncode == 1
    assert (several.stdout, several.stderr) == (one.stdout, one.stderr)
    assert one.stdout.splitlines()[-1].startswith("privacy scan: ") and len(parse_output(one.stdout)) > 20


# ---- the most processes a Windows pool can have --------------------------------------------------------------------------------------


def test_the_most_processes_of_the_scan_is_61_on_windows_and_unlimited_elsewhere():
    import sys

    assert S._process_limit() == (61 if sys.platform == "win32" else None)


def test_the_default_number_of_jobs_of_the_scan_never_asks_for_more_processes_than_windows_has(monkeypatch):
    monkeypatch.setattr(S.os, "cpu_count", lambda: 128)
    monkeypatch.setattr(S, "_process_limit", lambda: 61)
    assert S.default_jobs() == 61
    monkeypatch.setattr(S, "_process_limit", lambda: None)
    assert S.default_jobs() == 126


@pytest.mark.parametrize(("limit", "jobs", "wanted"), [(61, 100, 61), (61, 61, 61), (61, 8, 8), (None, 100, 100)])
def test_a_pool_of_the_scan_on_windows_has_at_most_61_processes(monkeypatch, limit, jobs, wanted):
    import concurrent.futures

    asked: list[int] = []
    real = concurrent.futures.ProcessPoolExecutor

    class Noting(real):
        def __init__(self, max_workers=None, **keywords):
            asked.append(max_workers)
            super().__init__(max_workers=min(max_workers, 4), **keywords)

    monkeypatch.setattr(S.concurrent.futures, "ProcessPoolExecutor", Noting)
    monkeypatch.setattr(S, "_process_limit", lambda: limit)
    assert list(S._map_in_processes(abs, list(range(-150, 0)), jobs)) == list(range(150, 0, -1))
    assert asked == [wanted]


def test_a_pool_of_the_scan_that_cannot_be_started_is_a_scan_error_and_not_a_traceback(monkeypatch):
    def refuse(*arguments, **keywords):
        raise ValueError("max_workers must be <= 61")

    monkeypatch.setattr(S.concurrent.futures, "ProcessPoolExecutor", refuse)
    with pytest.raises(ScanError, match="could not be started"):
        list(S._map_in_processes(abs, [1, 2, 3], 4))
