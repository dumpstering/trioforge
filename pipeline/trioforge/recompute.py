"""The kit batch on GitHub's runners: the matrix of the manual workflow, the job that runs one share of it, and the summary.

``.github/workflows/recompute.yml`` is started by hand (``scripts/recompute_remote.py start`` does it with ``gh``). It runs ``python -m trioforge.precompute`` for chosen trios, a few trios in
each job of a matrix, and hands the result folders back as artifacts. Three steps of it are this module, run as ``python -m trioforge.recompute <prepare|run|summary>`` with ``PYTHONPATH=pipeline``:

* ``prepare`` (the first job) reads the inputs of the run, checks each against the real list of trios, and writes the matrix, one entry for each job, to the file of outputs of the step;
* ``run`` (each job of the matrix) runs the batch for the trios of its entry, one after the other, with :data:`PROCESSES` processes, and writes ``job-report.json``: for each trio, how it ended and
  the seconds it took. A trio that fails does not stop the others, and a trio the job has no time left for is not started, so a job ends by itself before the timeout of the workflow and
  uploads what it has;
* ``summary`` (the last job) reads the reports and writes, to the summary page of the run, how many trios are done, the seconds a trio took, and every trio that did not finish.

**The inputs reach this module through the environment, never through a shell line** (the variables of :data:`INPUT_VARIABLES`, and ``RECOMPUTE_JOB`` and ``RECOMPUTE_TRIOS`` of a job), and each is
checked before anything is made from it: a trio must be one of the 560 of the list (:func:`all_trios`), so no text that is not a slug, and so no shell metacharacter, gets any further; the
command of the batch is a list of arguments, never a line for a shell. The module uses the standard library only, because the first job installs nothing.

The forms of the list of trios (:func:`parse_trios`): ``all``; a slice of the list of 560, ``a-b``, which has both ends in it (``0-255`` is the first 256 trios; the list is in the order of
``trioforge.precompute.assemble.grid_trios``, ``war-clr-pal`` first); or slugs joined by commas. They are not mixed.
"""

from __future__ import annotations

import argparse
import itertools
import json
import os
import re
import shutil
import signal
import statistics
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from trioforge.classes import CLASS_CODES
from trioforge.scope import MILESTONE_TRIO, TIER_CEILING

__all__ = [
    "DEFAULT_PER_JOB",
    "INPUT_VARIABLES",
    "JOB_BUDGET_SECONDS",
    "JOB_TIMEOUT_MINUTES",
    "LEAST_TRIO_SECONDS",
    "MAX_JOBS",
    "MAX_PER_JOB",
    "PROCESSES",
    "Refused",
    "TrioResult",
    "all_trios",
    "batch_command",
    "is_trio_slug",
    "job_exit_code",
    "main",
    "make_matrix",
    "parse_evidence",
    "parse_job_trios",
    "parse_per_job",
    "parse_tiers",
    "parse_trios",
    "read_reports",
    "render_summary",
    "run_job",
]

MAX_JOBS = 256  # the most jobs one matrix makes on GitHub
PROCESSES = 4  # the processes of one batch: the 4 vCPUs of a standard runner
JOB_TIMEOUT_MINUTES = 150  # the longest a job may run (the workflow's ``timeout-minutes``, and the most the hardening test of the repository allows)
SETUP_SECONDS = 300  # what a job spends before the batch (checkout, Python, the hashed install of the lock) and after it (the upload), with room to spare
JOB_BUDGET_SECONDS = JOB_TIMEOUT_MINUTES * 60 - SETUP_SECONDS - 180  # the seconds the batch of a job may use: a trio is not started when they are used up, and one that runs past them is stopped
#: The least a trio can take on a runner, in seconds: the phases of the batch that do not divide over the processes (the inputs, the seals, the flip check, the files) alone are about this long, so a job
#: cannot finish more trios than the budget holds of them, however light they are. A job takes one trio by default: a typical trio takes a good part of the budget (see the section of CONTRIBUTING.md).
LEAST_TRIO_SECONDS = 300
MAX_PER_JOB = JOB_BUDGET_SECONDS // LEAST_TRIO_SECONDS
DEFAULT_PER_JOB = 1

MILESTONE_SLUG = "-".join(code.lower() for code in MILESTONE_TRIO)  # pal-mnk-ber: the one trio whose scope is every tier

INPUT_VARIABLES = ("RECOMPUTE_TRIOS", "RECOMPUTE_TIERS", "RECOMPUTE_EVIDENCE", "RECOMPUTE_PER_JOB")
EVIDENCE_LEVELS = ("wiki",)  # the levels a run on GitHub can make: strict needs the private seen flags
REPORT_NAME = "job-report.json"
STATUSES = ("done", "violations", "failed", "timeout", "skipped")

_SLICE = re.compile(r"(0|[1-9][0-9]*)-(0|[1-9][0-9]*)", re.ASCII)
_LIST_CHARACTERS = re.compile(r"[a-z, \-]*", re.ASCII)
_WHOLE = re.compile(r"[1-9][0-9]*", re.ASCII)
_JOB = re.compile(r"[0-9]{3}", re.ASCII)
MAX_TEXT = 8000  # the longest input read: the 560 slugs of "all", written out, are 6,700 characters
SHOWN = 60  # the most characters of an input a message shows


class Refused(ValueError):
    """An input of the run, or the run itself, is refused; the message says why in one line."""


def _shown(text: str) -> str:
    """What a message shows of an input: at most :data:`SHOWN` characters, every character that is not plain printable ASCII as an escape, so that a message is one line and holds no command."""
    clipped = text[:SHOWN]
    return repr("".join(c if " " <= c <= "~" and c not in "'\\" else c.encode("unicode_escape").decode("ascii") for c in clipped)) + ("..." if len(text) > SHOWN else "")


# ---- the list of trios -----------------------------------------------------------------------------------------------------------------------------------


def all_trios() -> tuple[str, ...]:
    """The 560 trios of the grid as the folder of each is named, in class order (``war-clr-pal`` first, ``enc-bst-ber`` last): the list of ``precompute.assemble.grid_trios``."""
    return tuple("-".join(code.lower() for code in trio) for trio in itertools.combinations(CLASS_CODES, 3))


def is_trio_slug(text: object) -> bool:
    """Whether ``text`` is the folder name of one of the 560 trios."""
    return isinstance(text, str) and text in set(all_trios())


def _check_known(slugs: Sequence[str], what: str) -> list[str]:
    known = set(all_trios())
    for slug in slugs:
        if slug not in known:
            raise Refused(f"{_shown(slug)} is not a trio of the list ({what}: three classes in the order of the list, in lower case, joined by '-', such as war-clr-pal)")
    if len(set(slugs)) != len(slugs):
        raise Refused("a trio is named twice")
    return list(slugs)


def parse_trios(text: str) -> list[str]:
    """The trios an input asks for: ``all``, a slice ``a-b`` of the list (both ends in it), or slugs joined by commas. Raises :class:`Refused` for anything else."""
    if not isinstance(text, str) or len(text) > MAX_TEXT:
        raise Refused("the list of trios is missing or too long")
    word = text.strip(" ")
    if not word:
        raise Refused("no trios are asked for: give all, a slice such as 0-255, or slugs such as war-clr-pal,war-clr-rng")
    trios = all_trios()
    if word == "all":
        return list(trios)
    found = _SLICE.fullmatch(word)
    if found is not None:
        first, last = int(found.group(1)), int(found.group(2))
        if first > last or last >= len(trios):
            raise Refused(f"the slice {word} is not in the list: it runs from 0 to {len(trios) - 1}, the first end is not past the last")
        return list(trios[first : last + 1])
    if _LIST_CHARACTERS.fullmatch(word) is None:
        raise Refused(f"{_shown(word)} is not all, a slice such as 0-255, or slugs joined by commas")
    return _check_known([part.strip(" ") for part in word.split(",")], "a list of slugs joined by commas")


def parse_job_trios(text: str) -> list[str]:
    """The trios of one job of the matrix: slugs separated by single spaces, at most :data:`MAX_PER_JOB` of them."""
    if not isinstance(text, str) or len(text) > MAX_TEXT or _LIST_CHARACTERS.fullmatch(text) is None or "," in text:
        raise Refused(f"the trios of the job are not slugs separated by single spaces: {_shown(str(text))}")
    slugs = text.split(" ")
    if not text or any(not slug for slug in slugs):
        raise Refused("the trios of the job are not slugs separated by single spaces")
    if len(slugs) > MAX_PER_JOB:
        raise Refused(f"a job has at most {MAX_PER_JOB} trios, not {len(slugs)}")
    return _check_known(slugs, "the trios of a job")


# ---- the other inputs ------------------------------------------------------------------------------------------------------------------------------------


def parse_tiers(text: str) -> tuple[int, ...] | None:
    """The scope of the run: None for none given (the batch's own scope), else the tiers in order. It must have +4. The batch itself insists on the tier of the default view of its world, which is +4 in a world of
    ten tiers and the top tier, +11, in the live world, and it refuses a trio whose scope leaves it out. This module reads no rules (the first job installs nothing, and the loader of the rules needs a package that
    is not installed there), so it cannot tell the world: a scope that has +4 and not +11 passes here and fails for every trio of a run in the live world, so give +11 there."""
    if not isinstance(text, str) or len(text) > MAX_TEXT:
        raise Refused("the tiers are too long")
    word = text.strip(" ")
    if not word:
        return None
    if re.fullmatch(r"[0-9, ]+", word, re.ASCII) is None:
        raise Refused(f"the tiers are numbers from 0 to {TIER_CEILING} joined by commas, such as 0,4,10: not {_shown(word)}")
    parts = [part.strip(" ") for part in word.split(",")]
    if any(re.fullmatch(r"(0|[1-9][0-9]*)", part, re.ASCII) is None for part in parts):
        raise Refused(f"the tiers are numbers from 0 to {TIER_CEILING} joined by commas, such as 0,4,10: not {_shown(word)}")
    tiers = [int(part) for part in parts]
    if len(set(tiers)) != len(tiers) or any(tier > TIER_CEILING for tier in tiers):
        raise Refused(f"the tiers are different numbers from 0 to {TIER_CEILING}: not {_shown(word)}")
    if 4 not in tiers:
        raise Refused("the tiers must include +4, and +11 as well in the live world (the tier of the default view of its world): the default view of a trio, its pages and its seals are made at them")
    return tuple(sorted(tiers))


def parse_evidence(text: str) -> str:
    """The evidence level of the run: ``wiki`` (the default). ``strict`` is refused, because it needs the private seen flags, which are not on GitHub."""
    word = text.strip(" ") if isinstance(text, str) else ""
    if not word:
        return "wiki"
    if word == "strict":
        raise Refused("strict evidence needs the private seen flags, which are not on GitHub: run strict on the maintainer's computer, or ask for wiki")
    if word not in EVIDENCE_LEVELS:
        raise Refused(f"the evidence level is wiki (strict is refused here): not {_shown(word)}")
    return word


def parse_per_job(text: str) -> int:
    """How many trios one job takes: a whole number from 1 to :data:`MAX_PER_JOB`; the default when none is given."""
    word = text.strip(" ") if isinstance(text, str) else ""
    if not word:
        return DEFAULT_PER_JOB
    if _WHOLE.fullmatch(word) is None or int(word) > MAX_PER_JOB:
        raise Refused(f"trios per job is a whole number from 1 to {MAX_PER_JOB}: not {_shown(word)}")
    return int(word)


# ---- the matrix ------------------------------------------------------------------------------------------------------------------------------------------


def make_matrix(trios: Sequence[str], per_job: int) -> dict[str, list[dict[str, str]]]:
    """``{"include": [{"job", "name", "trios"}, ...]}`` for the ``matrix`` of the workflow: the trios in order, in as few jobs as take at most ``per_job`` each, and as even as they can be.

    ``job`` is the number of the job, three digits (it names the artifacts), ``name`` says which trios it has, and ``trios`` holds the slugs separated by spaces. Raises :class:`Refused` for a
    trio that is not on the list or is named twice, for no trios, and for more jobs than a matrix may have."""
    slugs = _check_known(list(trios), "a trio of the run")
    if not slugs:
        raise Refused("no trios are asked for")
    if not isinstance(per_job, int) or isinstance(per_job, bool) or per_job < 1:
        raise Refused("trios per job is a whole number of at least 1")
    jobs = -(-len(slugs) // per_job)
    if jobs > MAX_JOBS:
        need = -(-len(slugs) // MAX_JOBS)
        raise Refused(f"{len(slugs)} trios at {per_job} per job make {jobs} jobs, and a matrix has at most {MAX_JOBS}: ask for at least {need} per job, or for fewer trios (a slice of the list)")
    base, extra = divmod(len(slugs), jobs)
    entries, at = [], 0
    for number in range(jobs):
        size = base + (1 if number < extra else 0)
        share = slugs[at : at + size]
        at += size
        name = share[0] if len(share) == 1 else f"{share[0]} .. {share[-1]}"
        entries.append({"job": f"{number:03d}", "name": name, "trios": " ".join(share)})
    return {"include": entries}


# ---- the command of the batch and the job ----------------------------------------------------------------------------------------------------------------


def batch_command(slug: str, out: Path, tiers: Sequence[int] | None, evidence: str) -> list[str]:
    """The command of the batch for one trio, as a list of arguments (it is never given to a shell)."""
    command = [sys.executable, "-m", "trioforge.precompute", "--trio", slug, "--out", str(out), "--processes", str(PROCESSES), "--evidence", evidence]
    if tiers is not None:
        command += ["--tiers", ",".join(str(tier) for tier in tiers)]
    return command


@dataclass
class TrioResult:
    """How one trio of a job ended. ``status``: ``done``, ``violations`` (the files are written and a check of the design failed), ``failed``, ``timeout`` (the job's time ran out in it) or
    ``skipped`` (not started: the time ran out before it). ``note`` is the last error line of the batch, or why it was skipped."""

    trio: str
    status: str
    seconds: float = 0.0
    note: str = ""

    def as_json(self) -> dict[str, Any]:
        return {"trio": self.trio, "status": self.status, "seconds": round(self.seconds, 1), "note": self.note}


def _run_batch(command: Sequence[str], timeout: float) -> tuple[int, str, bool]:
    """Run the batch and show its lines as they come: ``(exit code, its last line that begins with "error:", whether it was stopped for the time)``."""
    group = hasattr(os, "killpg")  # (a runner is Linux: the batch and its worker processes are one group, which a stop can end whole)
    process = subprocess.Popen(  # noqa: S603 - a list of arguments built here, never a line for a shell
        list(command), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", **({"start_new_session": True} if group else {})
    )
    expired = threading.Event()

    def stop() -> None:
        expired.set()
        try:
            os.killpg(process.pid, signal.SIGKILL) if group else process.kill()  # (the workers hold the pipe open, so the reading below would wait for them if only the batch were killed)
        except (ProcessLookupError, PermissionError):
            pass

    timer = threading.Timer(max(0.0, timeout), stop)
    timer.start()
    error = ""
    try:
        assert process.stdout is not None
        for line in process.stdout:
            print(line, end="", flush=True)
            if line.startswith("error:"):
                error = line.strip()
        code = process.wait()
    finally:
        timer.cancel()
    return code, error, expired.is_set()


def run_job(
    job: str, trios: Sequence[str], *, out: Path, report: Path, tiers: Sequence[int] | None = None, evidence: str = "wiki",
    runner: Callable[[Sequence[str], float], tuple[int, str, bool]] | None = None, clock: Callable[[], float] = time.monotonic,
    budget_seconds: float = JOB_BUDGET_SECONDS, say: Callable[[str], None] = print,
) -> list[TrioResult]:
    """Run the batch for ``trios``, one after the other, and write ``report`` (``job-report.json``). Every trio is checked against the list first, and nothing runs when one is not on it.

    A trio that fails does not stop the others. Its folder is taken away (it is half of a trio, and is not uploaded); a trio that ended with a failed check (exit 1) keeps its files, which are whole.
    A trio gets the seconds that are left of ``budget_seconds`` at most; one that runs out is stopped and named, and the trios after it are not started."""
    if _JOB.fullmatch(job) is None:
        raise Refused(f"the number of the job is three digits: not {_shown(job)}")
    slugs = _check_known(list(trios), "the trios of a job")
    run = runner if runner is not None else _run_batch
    results: list[TrioResult] = []
    started = clock()
    for slug in slugs:
        left = budget_seconds - (clock() - started)
        if left <= 0:
            results.append(TrioResult(slug, "skipped", 0.0, "not started: the time of the job ran out"))
            say(f"{slug}: not started, the time of the job ran out")
            continue
        say(f"{slug}: running with {PROCESSES} processes ({left:.0f} s left in the job)")
        begun = clock()
        code, error, timed_out = run(batch_command(slug, out, tiers, evidence), left)
        seconds = clock() - begun
        if timed_out:
            status, note = "timeout", f"stopped after {seconds:.0f} s: the time of the job ran out"
        elif code == 0:
            status, note = "done", ""
        elif code == 1:
            status, note = "violations", "a check of the design failed (the files are written); see the log of the job"
        else:
            status, note = "failed", error or f"the batch ended with exit code {code}"
        if status in ("failed", "timeout"):
            shutil.rmtree(out / slug, ignore_errors=True)
        results.append(TrioResult(slug, status, seconds, note))
        say(f"{slug}: {status} in {seconds:.0f} s" + (f" ({note})" if note else ""))
    total = sum(r.seconds for r in results)
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps({"job": job, "seconds": round(total, 1), "trios": [r.as_json() for r in results]}, indent=1) + "\n", encoding="utf-8")
    return results


def job_exit_code(results: Sequence[TrioResult]) -> int:
    """0 when every trio of the job is done, else 1."""
    return 0 if all(r.status == "done" for r in results) else 1


# ---- the summary -----------------------------------------------------------------------------------------------------------------------------------------


def _valid_report(report: Any, job: str) -> bool:
    if not isinstance(report, dict) or report.get("job") != job or not isinstance(report.get("trios"), list):
        return False
    for row in report["trios"]:
        if not (isinstance(row, dict) and isinstance(row.get("trio"), str) and row.get("status") in STATUSES):
            return False
        if isinstance(row.get("seconds"), bool) or not isinstance(row.get("seconds"), (int, float)) or not isinstance(row.get("note", ""), str):
            return False
    return True


def read_reports(folder: Path) -> dict[str, dict[str, Any]]:
    """``{job number: report}`` of the folder of downloaded report artifacts (``report-<job>/job-report.json``). A report that is missing, is not JSON or is not the form of a job's report is left out."""
    found: dict[str, dict[str, Any]] = {}
    if not folder.is_dir():
        return found
    for path in sorted(folder.glob(f"report-*/{REPORT_NAME}")):
        job = path.parent.name.removeprefix("report-")
        if _JOB.fullmatch(job) is None:
            continue
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if _valid_report(report, job):
            found[job] = report
    return found


def render_summary(matrix: Mapping[str, Any], reports: Mapping[str, Mapping[str, Any]]) -> str:
    """The Markdown for the summary page of the run: trios by what became of them, the seconds a trio took, and each trio that did not finish."""
    jobs = matrix["include"]
    asked = [slug for job in jobs for slug in job["trios"].split(" ")]
    outcome: dict[str, tuple[str, float, str]] = {}
    for job in jobs:
        report = reports.get(job["job"])
        for slug in job["trios"].split(" "):
            row = next((r for r in report["trios"] if r["trio"] == slug), None) if report is not None else None
            if row is None:
                outcome[slug] = ("no report", 0.0, "the job left no report (it was cancelled, ran out of its timeout or lost its runner)" if report is None else "the report of the job does not have it")
            else:
                outcome[slug] = (row["status"], float(row["seconds"]), row.get("note", ""))
    count = {name: sum(1 for status, _, _ in outcome.values() if status == name) for name in (*STATUSES, "no report")}
    lines = [
        "## Recompute",
        "",
        f"{len(asked)} trios in {len(jobs)} jobs: {count['done']} done, {count['violations']} with a failed check, {count['failed']} failed, {count['timeout']} out of time, "
        f"{count['skipped']} not started, {count['no report']} without a report.",
        "",
    ]
    seconds = [sec for status, sec, _ in outcome.values() if status == "done"]
    if seconds:
        lines.append(
            f"The trios that are done took {statistics.mean(seconds):.1f} seconds a trio on average ({len(seconds)} done; shortest {min(seconds):.1f}, longest {max(seconds):.1f}), "
            f"one at a time with {PROCESSES} processes."
        )
    else:
        lines.append("No trio finished, so there is no time a trio took.")
    bad = [(slug, *outcome[slug]) for slug in asked if outcome[slug][0] != "done"]
    if bad:
        lines += ["", "### Trios that did not finish", "", "| Trio | What became of it | Seconds | Note |", "| --- | --- | --- | --- |"]
        lines += [f"| {slug} | {status} | {sec:.1f} | {note.replace('|', '/')} |" for slug, status, sec, note in bad]
    return "\n".join(lines) + "\n"


# ---- the steps of the workflow ---------------------------------------------------------------------------------------------------------------------------


def _annotate(message: str) -> str:
    """One workflow command for an error. A command is a line, so the message is made one line, and the characters that GitHub reads inside a command are escaped."""
    clean = "".join(c if " " <= c <= "~" else "?" for c in message)
    return "::error title=recompute::" + clean.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A") + "\n"


def _read(env: Mapping[str, str], name: str) -> str:
    value = env.get(name)
    if value is None:
        raise Refused(f"the variable {name} is not set")
    return value


def _warning(message: str) -> str:
    return _annotate(message).replace("::error ", "::warning ", 1)


def _prepare(env: Mapping[str, str]) -> int:
    try:
        trios = parse_trios(_read(env, "RECOMPUTE_TRIOS"))
        tiers = parse_tiers(_read(env, "RECOMPUTE_TIERS"))
        parse_evidence(_read(env, "RECOMPUTE_EVIDENCE"))
        per_job = parse_per_job(_read(env, "RECOMPUTE_PER_JOB"))
        matrix = make_matrix(trios, per_job)
    except Refused as error:
        sys.stdout.write(_annotate(str(error)))
        return 2
    if MILESTONE_SLUG in trios and tiers is None:
        sys.stdout.write(_warning(f"{MILESTONE_SLUG} has every tier, about three times the work of a trio of the grid (twelve tiers against four): it will not finish inside the time of a job, so run it on the maintainer's computer"))
    outputs = {"matrix": json.dumps(matrix, separators=(",", ":")), "trios": str(len(trios)), "jobs": str(len(matrix["include"]))}
    target = env.get("GITHUB_OUTPUT")
    if target:
        with open(target, "a", encoding="utf-8") as handle:  # (the outputs are single lines of validated text: no value holds a newline)
            handle.writelines(f"{name}={value}\n" for name, value in outputs.items())
    print(f"{len(trios)} trios in {len(matrix['include'])} jobs of at most {per_job} trios")
    return 0


def _run(env: Mapping[str, str], out: Path, report: Path, clock: Callable[[], float]) -> int:
    try:
        job = _read(env, "RECOMPUTE_JOB")
        trios = parse_job_trios(_read(env, "RECOMPUTE_TRIOS"))
        tiers = parse_tiers(_read(env, "RECOMPUTE_TIERS"))
        evidence = parse_evidence(_read(env, "RECOMPUTE_EVIDENCE"))
        if _JOB.fullmatch(job) is None:
            raise Refused(f"the number of the job is three digits: not {_shown(job)}")
    except Refused as error:
        sys.stdout.write(_annotate(str(error)))
        return 2
    results = run_job(job, trios, out=out, report=report, tiers=tiers, evidence=evidence, clock=clock, runner=_run_batch)
    return job_exit_code(results)


def _summary(env: Mapping[str, str], reports: Path) -> int:
    page = env.get("GITHUB_STEP_SUMMARY")
    raw = env.get("RECOMPUTE_MATRIX", "")
    try:
        matrix = json.loads(raw) if raw else None
        if matrix is not None:
            for job in matrix["include"]:
                if _JOB.fullmatch(job["job"]) is None or not isinstance(job["trios"], str):
                    raise ValueError("job")
                parse_job_trios(job["trios"])
    except (ValueError, KeyError, TypeError, Refused):
        matrix = None
    text = render_summary(matrix, read_reports(reports)) if matrix is not None else "## Recompute\n\nThere is no matrix: the first job did not make one, so nothing ran. Its log says which input was refused.\n"
    if page:
        with open(page, "a", encoding="utf-8") as handle:
            handle.write(text)
    else:
        print(text, end="")
    return 0


def main(argv: Sequence[str] | None = None, env: Mapping[str, str] | None = None, clock: Callable[[], float] = time.monotonic) -> int:
    """``prepare``, ``run`` or ``summary`` (see the module docstring). ``env`` is the environment of the step (the process's, by default). Exit status: 0, 1 when a trio of the job did not finish, 2 for a refused input."""
    parser = argparse.ArgumentParser(prog="python -m trioforge.recompute", description="The steps of the recompute workflow.")
    steps = parser.add_subparsers(dest="step", required=True)
    steps.add_parser("prepare", help="check the inputs and write the matrix")
    run = steps.add_parser("run", help="run the batch for the trios of one job")
    run.add_argument("--out", type=Path, required=True, help="the folder of results the batch writes (one folder for each trio, and items.json)")
    run.add_argument("--report", type=Path, required=True, help="where to write job-report.json")
    summary = steps.add_parser("summary", help="write the summary page of the run")
    summary.add_argument("--reports", type=Path, required=True, help="the folder of the downloaded report artifacts")
    args = parser.parse_args(argv)
    environment = os.environ if env is None else env
    if args.step == "prepare":
        return _prepare(environment)
    if args.step == "run":
        return _run(environment, args.out, args.report, clock)
    return _summary(environment, args.reports)


if __name__ == "__main__":
    sys.exit(main())
