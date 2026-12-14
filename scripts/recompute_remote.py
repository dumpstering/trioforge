"""Run the kit batch on GitHub's runners and bring the results home.

::

    python scripts/recompute_remote.py start  --trios war-clr-pal,war-clr-rng [--tiers 0,4,10,11] [--evidence wiki] [--per-job N] [--ref BRANCH]
    python scripts/recompute_remote.py wait   --run ID [--interval 30] [--timeout SECONDS]
    python scripts/recompute_remote.py fetch  --run ID --out build/results [--replace]
    python scripts/recompute_remote.py verify --out build/results --trios war-clr-pal,war-clr-rng [--tiers 0,4,10,11] [--rules rules/rules.json] [--evidence wiki]

The workflow is ``.github/workflows/recompute.yml`` (see the section "Recomputing on GitHub's runners" of CONTRIBUTING.md). Every call to GitHub goes through the ``gh`` command, which holds the
sign-in; this script has none of its own, reads nothing from the environment and puts nothing but arguments into a command (a list, never a line for a shell). It uses the standard library only.

* ``start`` checks the inputs here first (the same checks the workflow makes: the trios against the list of 560, the tiers, the evidence level), asks ``gh`` to start the workflow with a tag of its
  own in the ``request`` input, finds the run that carries the tag, and prints its id, and nothing else, on standard output. ``strict`` is refused: it needs the private seen flags, which are not on GitHub.
* ``wait`` polls the run until it ends. Exit status 0 when it succeeded, 1 when it did not (a job failed, or the run was cancelled): the jobs that did not succeed are named.
* ``fetch`` downloads the ``results-*`` artifacts of a finished run (whatever its conclusion: a failed job leaves the artifacts of the trios it finished) and lays the folders out as a local run
  writes them: ``<out>/<trio>/`` for each trio, with its result files, ``runnerups/`` and ``chunks/``, and ``<out>/items.json`` (the item table, which every job made from the same inputs). It never
  overwrites a trio folder or a different ``items.json`` unless ``--replace`` is given, and it takes nothing from an artifact but folders named for a trio of the list and ``items.json``.
* ``verify`` checks that every trio asked for is in ``--out`` with the files a finished run of that scope writes, that each file reads as JSON, and that the shards have the scope asked for: ``--tiers``, or else the scope of the world of the
  rules (``--rules``, the checkout's ``rules/rules.json`` by default): 0, 4 and 10 and the top tier of the world for a trio of the grid, every tier to the top for pal-mnk-ber.
  It names every problem; exit status 0 when there is none. It does not solve anything: the release build checks the results themselves.

Exit status: 0 done, 1 the run or the results are not good (``wait``, ``verify``), 2 refused or failed (one line on standard error).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))  # (trioforge.recompute and trioforge.scope use the standard library only)

from trioforge import recompute  # noqa: E402
from trioforge.scope import DEFAULT_TOP, TIER_CEILING, default_tiers  # noqa: E402

WORKFLOW_FILE = "recompute.yml"
RULES_FILE = ROOT / "rules" / "rules.json"
RESULTS_PATTERN = "results-*"
ARTIFACT = re.compile(r"results-[0-9]{3}", re.ASCII)
ITEMS = "items.json"
FIND_TRIES = 24  # how many times, and how far apart (seconds), start looks for the run it asked for
FIND_PAUSE = 5.0
INTERVAL = 30.0
SHOWN_JOBS = 10  # the jobs a failed run names

Gh = Callable[[Sequence[str]], str]


class DriverError(RuntimeError):
    """The command is refused or a call to ``gh`` failed: one line for the user."""


def _gh(arguments: Sequence[str]) -> str:
    """Run ``gh`` with a list of arguments and return its standard output. ``gh`` holds the sign-in."""
    program = shutil.which("gh")
    if program is None:
        raise DriverError("the gh command is not installed or not on the path (https://cli.github.com/); it holds the sign-in this script uses")
    try:
        done = subprocess.run([program, *arguments], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600, check=False)  # noqa: S603
    except (OSError, subprocess.TimeoutExpired) as error:
        raise DriverError(f"gh could not be run: {error}") from error
    if done.returncode != 0:
        reason = " ".join((done.stderr or done.stdout).split())[:300] or f"exit code {done.returncode}"
        raise DriverError(f"gh {' '.join(arguments[:2])} failed: {reason}")
    return done.stdout


def _repo(args: argparse.Namespace) -> list[str]:
    return ["--repo", args.repo] if getattr(args, "repo", None) else []


def _json(text: str, what: str) -> Any:
    try:
        return json.loads(text)
    except ValueError as error:
        raise DriverError(f"gh gave {what} that is not JSON") from error


# ---- the inputs, checked here as the workflow checks them ----------------------------------------------------------------------------------------------------


def _asked(args: argparse.Namespace) -> tuple[list[str], tuple[int, ...] | None, str]:
    """``(trios, tiers, evidence)`` of the arguments, checked by the module the workflow uses. :class:`DriverError` for one it refuses."""
    try:
        trios = recompute.parse_trios(args.trios)
        tiers = recompute.parse_tiers(args.tiers or "")
        evidence = recompute.parse_evidence(args.evidence or "")
        return trios, tiers, evidence
    except recompute.Refused as error:
        raise DriverError(str(error)) from error


# ---- start -----------------------------------------------------------------------------------------------------------------------------------------------


def start(args: argparse.Namespace, gh: Gh, sleep: Callable[[float], None], say: Callable[[str], None]) -> int:
    trios, tiers, evidence = _asked(args)
    try:
        per_job = recompute.parse_per_job(args.per_job or "")
        recompute.make_matrix(trios, per_job)  # (refuses here what the first job would refuse there: too many jobs)
    except recompute.Refused as error:
        raise DriverError(str(error)) from error
    request = uuid.uuid4().hex[:12]
    command = ["workflow", "run", WORKFLOW_FILE, *_repo(args)]
    if args.ref:
        command += ["--ref", args.ref]
    command += ["-f", f"trios={args.trios.strip()}", "-f", f"evidence={evidence}", "-f", f"request={request}"]
    if tiers is not None:
        command += ["-f", "tiers=" + ",".join(str(tier) for tier in tiers)]
    if args.per_job:
        command += ["-f", f"per_job={per_job}"]
    gh(command)
    title = f"recompute {request}"
    for attempt in range(FIND_TRIES):
        listed = _json(gh(["run", "list", "--workflow", WORKFLOW_FILE, "--event", "workflow_dispatch", "--limit", "30", "--json", "databaseId,displayTitle", *_repo(args)]), "the list of runs")
        for run in listed if isinstance(listed, list) else []:
            if isinstance(run, dict) and run.get("displayTitle") == title and isinstance(run.get("databaseId"), int):
                say(str(run["databaseId"]))
                return 0
        if attempt + 1 < FIND_TRIES:
            sleep(FIND_PAUSE)
    raise DriverError(
        f"the workflow was started, but no run with the tag {request} showed up in {FIND_TRIES * FIND_PAUSE:.0f} seconds: look at the Actions page of the repository "
        "(the workflow file must be on the default branch, or --ref must name a branch that has it)"
    )


# ---- wait ------------------------------------------------------------------------------------------------------------------------------------------------


def _view(gh: Gh, run: str, args: argparse.Namespace) -> dict[str, Any]:
    doc = _json(gh(["run", "view", run, "--json", "status,conclusion,jobs", *_repo(args)]), "the run")
    if not isinstance(doc, dict) or not isinstance(doc.get("status"), str):
        raise DriverError("gh gave a run with no status")
    return doc


def _run_id(text: str) -> str:
    if re.fullmatch(r"[0-9]{1,20}", text, re.ASCII) is None:
        raise DriverError(f"a run id is a number: not {text[:30]!r}")
    return text


def _jobs(doc: dict[str, Any]) -> list[dict[str, Any]]:
    jobs = doc.get("jobs")
    return [job for job in jobs if isinstance(job, dict)] if isinstance(jobs, list) else []


def wait(args: argparse.Namespace, gh: Gh, sleep: Callable[[float], None], clock: Callable[[], float], say: Callable[[str], None]) -> int:
    run = _run_id(args.run)
    started = clock()
    last = ""
    while True:
        doc = _view(gh, run, args)
        jobs = _jobs(doc)
        done = [job for job in jobs if job.get("status") == "completed"]
        bad = [job for job in done if job.get("conclusion") not in ("success", "skipped")]
        line = f"run {run}: {doc['status']}, {len(done)} of {len(jobs)} jobs ended, {len(bad)} did not succeed"
        if line != last:
            say(line)
            last = line
        if doc["status"] == "completed":
            conclusion = doc.get("conclusion")
            if conclusion == "success" and not bad:
                say(f"run {run} succeeded")
                return 0
            names = [str(job.get("name", "?")) for job in bad]
            more = f" and {len(names) - SHOWN_JOBS} more" if len(names) > SHOWN_JOBS else ""
            say(f"run {run} ended with {conclusion}" + (f"; did not succeed: {', '.join(names[:SHOWN_JOBS])}{more}" if names else ""))
            return 1
        if args.timeout is not None and clock() - started >= args.timeout:
            raise DriverError(f"run {run} is still {doc['status']} after {args.timeout:.0f} seconds; run wait again to go on")
        sleep(args.interval)


# ---- fetch -----------------------------------------------------------------------------------------------------------------------------------------------


def _is_link(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


def _no_links(root: Path) -> None:
    for here, folders, files in root.walk(follow_symlinks=False):
        for name in (*folders, *files):
            if _is_link(here / name):
                raise DriverError(f"an artifact holds a link, {(here / name).relative_to(root).as_posix()}: it is not laid out")


def _roots(downloaded: Path) -> list[Path]:
    """The folders that hold one artifact's files: ``results-NNN`` under the download folder (``gh`` isolates each artifact when a pattern is given)."""
    isolated = sorted(path for path in downloaded.iterdir() if path.is_dir() and ARTIFACT.fullmatch(path.name))
    return isolated or [downloaded]


def fetch(args: argparse.Namespace, gh: Gh, say: Callable[[str], None]) -> int:
    run = _run_id(args.run)
    doc = _view(gh, run, args)
    if doc["status"] != "completed":
        raise DriverError(f"run {run} is {doc['status']}: wait for it to end first (python scripts/recompute_remote.py wait --run {run})")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".recompute-", dir=out.parent) as scratch:
        downloaded = Path(scratch) / "artifacts"
        downloaded.mkdir()
        gh(["run", "download", run, "--dir", str(downloaded), "--pattern", RESULTS_PATTERN, *_repo(args)])
        found: dict[str, Path] = {}
        items: bytes | None = None
        for root in _roots(downloaded):
            _no_links(root)
            for entry in sorted(root.iterdir()):
                if entry.is_dir() and recompute.is_trio_slug(entry.name):
                    if entry.name in found:
                        raise DriverError(f"the trio {entry.name} is in two artifacts")
                    found[entry.name] = entry
                elif entry.is_file() and entry.name == ITEMS:
                    data = entry.read_bytes()
                    if items is not None and data != items:
                        raise DriverError("the artifacts have different item tables: their jobs were not made from the same inputs, so they are not laid out together")
                    items = data
        if not found:
            raise DriverError(f"run {run} left no result folder of a trio (the jobs failed before they finished one, or the artifacts have expired)")
        taken = [slug for slug in found if (out / slug).exists()]
        if taken and not args.replace:
            raise DriverError(f"{out / taken[0]} is already there" + (f" (and {len(taken) - 1} more)" if len(taken) > 1 else "") + ": give --replace to take its place")
        target = out / ITEMS
        if items is not None and target.exists() and target.read_bytes() != items and not args.replace:
            raise DriverError(f"{target} is another item table than the run's: give --replace to take its place")
        out.mkdir(parents=True, exist_ok=True)
        for slug, source in found.items():
            if (out / slug).exists():
                shutil.rmtree(out / slug)
            shutil.copytree(source, out / slug, symlinks=False)
        if items is not None:
            target.write_bytes(items)
    say(f"laid out {len(found)} trios under {out}" + ("" if items is not None else " (no item table in the artifacts)"))
    return 0


# ---- verify ----------------------------------------------------------------------------------------------------------------------------------------------


def shard_names(evidence: str) -> list[str]:
    """The two shards of an evidence level (own buffs, group buffs)."""
    return [f"{evidence}-own.json", f"{evidence}-group.json"]


def expected_files(evidence: str) -> list[str]:
    """The files of a trio's folder that a finished run of ``evidence`` writes, besides the bundle (``engine-l<level>.json``, found by its name) and the runner-up files its index lists."""
    return [*shard_names(evidence), "robust.json", "defaults.json", "runnerups/index.json"]


def _load(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def world_top(rules_file: Path) -> int:
    """The top tier of the world of a rules file: the value of its active rule ``tier.top`` (11 for the live world), and 10 for a file that holds none (the frozen level-50 world). The file is read as plain JSON,
    since this script uses the standard library only; ``trioforge.rules.top_tier`` is the reader of the rules and a test holds the two to each other. :class:`DriverError` for a file that cannot be read or a top that is not a whole
    number from 10 to the ceiling of the formats."""
    try:
        document = json.loads(rules_file.read_text(encoding="utf-8"))
        rows = [rule for rule in document["rules"] if rule.get("id") == "tier.top" and rule.get("status", "active") == "active"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise DriverError(f"the rules {rules_file} cannot be read: {error}") from error
    top = rows[0].get("value") if rows else DEFAULT_TOP
    if type(top) is not int or not DEFAULT_TOP <= top <= TIER_CEILING:
        raise DriverError(f"the top tier of the rules {rules_file} is not a whole number from {DEFAULT_TOP} to {TIER_CEILING}: {top!r}")
    return top


def check_trio(folder: Path, slug: str, tiers: tuple[int, ...] | None, evidence: str, top: int = DEFAULT_TOP) -> list[str]:
    """What is wrong with the folder of a trio, one line each; empty when it has the files a finished run of that scope writes.

    Each file must read as a JSON object that says it is of this trio; the shards must have the scope asked for and not be partial; the bundle is the one ``engine-l<level>.json``; every
    runner-up file that ``runnerups/index.json`` lists must be there with the size and the SHA-256 the index gives (a copy that was cut short or changed fails it); and the chunk files are there."""
    if not folder.is_dir():
        return ["the folder is not there"]
    problems: list[str] = []
    scope = list(tiers if tiers is not None else default_tiers(slug, top))  # (the scope of the world: ``top`` is the top tier of its rules)
    codes = [code.upper() for code in slug.split("-")]
    docs: dict[str, Any] = {}
    bundles = sorted(path.name for path in folder.glob("engine-l*.json"))
    if len(bundles) != 1:
        problems.append("there is no engine bundle" if not bundles else f"there are {len(bundles)} engine bundles")
    for name in (*expected_files(evidence), *bundles[:1]):
        path = folder / name
        if not path.is_file():
            problems.append(f"{name} is missing")
            continue
        doc = _load(path)
        if not isinstance(doc, dict):
            problems.append(f"{name} is not a JSON object (cut short?)")
        elif doc.get("trio") != (codes if name.startswith("engine-l") else slug):  # (the bundle names the three classes, the other files the slug)
            problems.append(f"{name} is of the trio {doc.get('trio')!r}, not {slug}")
        else:
            docs[name] = doc
    for name in shard_names(evidence):
        doc = docs.get(name)
        if doc is None:
            continue
        if doc.get("tiers") != scope:
            problems.append(f"{name} has the tiers {doc.get('tiers')!r}, not {scope!r}")
        if doc.get("partial") is not False:
            problems.append(f"{name} is partial")
    index = docs.get("runnerups/index.json")
    if index is not None:
        listed = index.get("files")
        if not isinstance(listed, list) or not listed:
            problems.append("runnerups/index.json lists no runner-up file")
        for entry in listed if isinstance(listed, list) else []:
            leaf = entry.get("file") if isinstance(entry, dict) else None
            if not isinstance(leaf, str) or re.fullmatch(r"[a-z0-9_-]+\.json", leaf, re.ASCII) is None:
                problems.append("runnerups/index.json names a file that is not a runner-up file")
                continue
            path = folder / "runnerups" / leaf
            if not path.is_file():
                problems.append(f"runnerups/{leaf} is missing")
            elif path.stat().st_size != entry.get("bytes") or _digest(path) != entry.get("sha256"):
                problems.append(f"runnerups/{leaf} is not the file the index describes (cut short or changed)")
    chunks = list((folder / "chunks").glob(f"s-{evidence}-*.json")) if (folder / "chunks").is_dir() else []
    if not chunks:
        problems.append("there are no chunk files")
    return problems


def verify(args: argparse.Namespace, say: Callable[[str], None]) -> int:
    trios, tiers, evidence = _asked(args)
    top = world_top(args.rules) if tiers is None else DEFAULT_TOP  # (only the scope of a world needs its top: ``--tiers`` says the scope itself)
    out = Path(args.out)
    bad = 0
    if not (out / ITEMS).is_file() or not isinstance(_load(out / ITEMS), (dict, list)):
        say(f"{out / ITEMS} is missing or is not JSON")
        bad += 1
    for slug in trios:
        problems = check_trio(out / slug, slug, tiers, evidence, top)
        if problems:
            bad += 1
            say(f"{slug}: " + "; ".join(problems))
    if bad:
        say(f"{bad} problem(s) in {len(trios)} trios asked for")
        return 1
    say(f"all {len(trios)} trios asked for are there and complete")
    return 0


# ---- the command line ------------------------------------------------------------------------------------------------------------------------------------


def _inputs(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--trios", required=True, help="all, a slice of the list of 560 such as 0-255 (both ends in it), or slugs joined by commas such as war-clr-pal,war-clr-rng")
    parser.add_argument("--tiers", help="the scope of the run, such as 0,4,10,11 (it must have 4, and 11 as well in the live world: the tier of its default view); not given: the scope of the world of the rules (0, 4, 10 and the top tier for a trio of the grid, every tier for pal-mnk-ber)")
    parser.add_argument("--evidence", default="wiki", help="wiki (the default); strict is refused, it needs the private seen flags")


def main(
    argv: Sequence[str] | None = None, *, gh: Gh | None = None, sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic,
    out: Callable[[str], None] = print,
) -> int:
    parser = argparse.ArgumentParser(prog="recompute_remote.py", description="Run the kit batch on GitHub's runners (the recompute workflow) and bring the results home.")
    steps = parser.add_subparsers(dest="step", required=True)
    starting = steps.add_parser("start", help="start a run and print its id")
    _inputs(starting)
    starting.add_argument("--per-job", help="how many trios one job takes (the workflow's default is the module's)")
    starting.add_argument("--ref", help="the branch or tag that has the workflow (the default branch if not given)")
    waiting = steps.add_parser("wait", help="wait for a run to end; exit 1 if it did not succeed")
    waiting.add_argument("--run", required=True)
    waiting.add_argument("--interval", type=float, default=INTERVAL, help="seconds between looks")
    waiting.add_argument("--timeout", type=float, help="give up after this many seconds (the run goes on)")
    fetching = steps.add_parser("fetch", help="download the artifacts of a finished run and lay them out as a local run writes them")
    fetching.add_argument("--run", required=True)
    fetching.add_argument("--out", required=True, type=Path, help="the folder of results (build/results)")
    fetching.add_argument("--replace", action="store_true", help="take the place of a trio folder or item table that is already there")
    verifying = steps.add_parser("verify", help="check that every trio asked for is there with the files a finished run writes")
    verifying.add_argument("--out", required=True, type=Path)
    _inputs(verifying)
    verifying.add_argument("--rules", type=Path, default=RULES_FILE, help="the rules whose world the scope is taken from when --tiers is not given (rules/rules.json of this checkout by default: the world a run of it computes)")
    for sub in (starting, waiting, fetching):
        sub.add_argument("--repo", help="OWNER/NAME, when the current folder is not a clone of the repository")
    args = parser.parse_args(argv)
    call = gh if gh is not None else _gh
    try:
        if args.step == "start":
            return start(args, call, sleep, out)
        if args.step == "wait":
            return wait(args, call, sleep, clock, out)
        if args.step == "fetch":
            return fetch(args, call, out)
        return verify(args, out)
    except DriverError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
