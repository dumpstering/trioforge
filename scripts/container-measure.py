"""Measure the kit service's container as Cloud Run runs it: a number of CPUs and an amount of memory, and nothing else.

::

    python scripts/container-measure.py IMAGE [--cpus 2] [--memory 2g] [--results FOLDER] [--burst 10] [--env NAME=VALUE ...]

It starts a container of IMAGE (``docker run --cpus C --memory M``, the port published on the loopback address only), and measures, in this order:

* the size of the image;
* the seconds from ``docker run`` to the first good ``GET /v1/meta``;
* the first best kit (the default view of ``scripts/service-smoke.py``), which waits for a worker to have read its data and for the trio to be loaded;
* the whole smoke check (``scripts/service-smoke.py``, with ``--results`` when given), in seconds;
* the memory in use after it: the resident set of each process of the container (read from /proc inside it) and in all, and the memory the container's control group says it has used (now and at its peak);
* a burst of best-kit requests at once (``--burst``, 10), each for another race so that none is joined with another: how many are answered, how many are refused with a 503, any other, and the time of the slowest
  and of the whole burst;
* the SIGTERM: the seconds the container takes to end and its exit status.

The container is removed at the end, whatever happened. Nothing is pushed anywhere. Standard library only; it needs Docker.
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SMOKE = ROOT / "scripts" / "service-smoke.py"
VIEW = {"trio": "pal-mnk-ber", "race": "OGR", "role": "tank", "setup": "dw", "tier": 4, "evidence": "wiki", "buffs": "own", "budget_ms": 60000}
INSIDE = r"""
import json, os
found = []
for name in os.listdir('/proc'):
    if name.isdigit() and int(name) != os.getpid():
        try:
            status = dict(line.split(':', 1) for line in open(f'/proc/{name}/status').read().splitlines() if ':' in line)
            found.append({'pid': int(name), 'ppid': int(status['PPid'].strip()), 'rss_kb': int(status.get('VmRSS', '0 kB').split()[0])})
        except OSError:
            pass
def cgroup(path):
    try:
        return int(open(path).read().strip())
    except (OSError, ValueError):
        return None
def first(*paths):
    for path in paths:
        found = cgroup(path)
        if found is not None:
            return found
current = first('/sys/fs/cgroup/memory.current', '/sys/fs/cgroup/memory/memory.usage_in_bytes')
peak = first('/sys/fs/cgroup/memory.peak', '/sys/fs/cgroup/memory/memory.max_usage_in_bytes')
print(json.dumps({'processes': sorted(found, key=lambda p: p['pid']), 'current': current, 'peak': peak}))
"""


def docker(*args: str, timeout: float = 600.0, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout, check=check)


def call(port: int, method: str, path: str, document: object = None, timeout: float = 180.0) -> tuple[int, bytes]:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        body = None if document is None else json.dumps(document).encode()
        connection.request(method, path, body=body, headers={"Content-Type": "application/json"})
        answer = connection.getresponse()
        return answer.status, answer.read()
    finally:
        connection.close()


def mib(kb: int) -> str:
    return f"{kb / 1024:.0f} MiB"


def gib(count: int | None) -> str:
    return "an unknown amount" if count is None else f"{count / 1024 / 1024:.0f} MiB"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure the kit service's container.")
    parser.add_argument("image")
    parser.add_argument("--cpus", default="2")
    parser.add_argument("--memory", default="2g")
    parser.add_argument("--results", type=Path, help="a folder of published results, given to the smoke check")
    parser.add_argument("--burst", type=int, default=10, help="how many best-kit requests at once (10)")
    parser.add_argument("--env", action="append", default=[], metavar="NAME=VALUE", help="a setting for the container, such as TRIOFORGE_SERVICE_WORKERS=1")
    options = parser.parse_args(argv)
    name = f"trioforge-measure-{os.getpid()}"
    size = int(docker("image", "inspect", options.image, "--format", "{{.Size}}").stdout)
    print(f"image: {options.image}, {size / 1_000_000:.0f} MB ({size / 1024 / 1024:.0f} MiB); container: --cpus {options.cpus} --memory {options.memory}" + "".join(f" -e {item}" for item in options.env))
    began = time.perf_counter()
    arguments = ["run", "-d", "--name", name, "--cpus", options.cpus, "--memory", options.memory, "-p", "127.0.0.1::8080"]
    for item in options.env:
        arguments += ["-e", item]
    docker(*arguments, options.image)
    try:
        mapped = docker("port", name, "8080").stdout.split()[0]
        port = int(mapped.rsplit(":", 1)[1])
        meta = None
        while time.perf_counter() - began < 180:
            try:
                status, body = call(port, "GET", "/v1/meta", timeout=5)
                if status == 200:
                    meta = json.loads(body)
                    break
            except (OSError, http.client.HTTPException, ValueError):
                pass
            time.sleep(0.05)
        if meta is None:
            print("FAIL no good /v1/meta in 180 s")
            print(docker("logs", name, check=False).stderr[-1500:])
            return 1
        ready = time.perf_counter() - began
        print(f"start to the first good /v1/meta: {ready:.2f} s ({meta['versions']['data_release']}, engine {meta['versions']['engine_hash'][:12]})")
        levels = meta.get("levels")
        if not (isinstance(levels, list) and len(levels) == 1 and type(levels[0]) is int):  # (as scripts/service-smoke.py does: a service with no level, or more than one, has none to be measured at, and the first of the list is not a guess to make)
            print(f"FAIL the service lists {levels!r} as its levels: the measure runs at the one level that a service answers for")
            return 1
        VIEW["level"] = levels[0]  # (the level the container answers at: its own meta says it)
        first = time.perf_counter()
        status, body = call(port, "POST", "/v1/best-kit", VIEW)
        print(f"first best kit: {time.perf_counter() - first:.2f} s (status {status}, {json.loads(body).get('status')})")
        command = [sys.executable, "-I", str(SMOKE), f"http://127.0.0.1:{port}", "--expect-release", meta["versions"]["data_release"]]
        if options.results:
            command += ["--results", str(options.results)]
        started = time.perf_counter()
        smoke = subprocess.run(command, capture_output=True, text=True, timeout=900, check=False)
        taken = time.perf_counter() - started
        print(f"smoke check: {taken:.1f} s, exit {smoke.returncode}; {smoke.stdout.strip().splitlines()[-1]}")
        for line in smoke.stdout.splitlines():
            if line.startswith("FAIL"):
                print("  " + line)
        memory = json.loads(docker("exec", name, "python", "-c", INSIDE).stdout)
        total = sum(item["rss_kb"] for item in memory["processes"])
        shown = ", ".join(f"{mib(item['rss_kb'])}" for item in memory["processes"] if item["rss_kb"] > 20000)
        peak = memory["peak"]
        print(f"memory after the smoke check: resident {mib(total)} in all over {len(memory['processes'])} processes ({shown}); the control group has {gib(memory['current'])} in use, peak {gib(peak)}")
        races = [race for race in meta["races"] if race != VIEW["race"]][: options.burst - 1] + [VIEW["race"]]
        results: list[tuple[int, float]] = []
        lock = threading.Lock()

        def ask(race: str) -> None:
            at = time.perf_counter()
            try:
                answered, _ = call(port, "POST", "/v1/best-kit", {**VIEW, "race": race})
            except (OSError, http.client.HTTPException):
                answered = 0
            with lock:
                results.append((answered, time.perf_counter() - at))

        threads = [threading.Thread(target=ask, args=(race,)) for race in races]
        at = time.perf_counter()
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        wall = time.perf_counter() - at
        ok = [seconds for status, seconds in results if status == 200]
        busy = [seconds for status, seconds in results if status == 503]
        other = [status for status, _ in results if status not in (200, 503)]
        print(f"{len(races)} best kits at once (races {', '.join(races)}): {len(ok)} answered, {len(busy)} refused with 503, {len(other)} other {sorted(set(other)) or ''}; slowest {max(seconds for _, seconds in results):.1f} s, slowest answered {max(ok, default=0):.1f} s, whole burst {wall:.1f} s")
        memory = json.loads(docker("exec", name, "python", "-c", INSIDE).stdout)
        peak = memory["peak"]
        print(f"memory after the burst: resident {mib(sum(item['rss_kb'] for item in memory['processes']))} in all; the control group has {gib(memory['current'])} in use, peak {gib(peak)}")
        stopped = time.perf_counter()
        docker("kill", "--signal", "SIGTERM", name)
        while time.perf_counter() - stopped < 30 and json.loads(docker("inspect", name).stdout)[0]["State"]["Running"]:
            time.sleep(0.05)
        state = json.loads(docker("inspect", name).stdout)[0]["State"]
        print(f"SIGTERM to the end: {time.perf_counter() - stopped:.2f} s, exit status {state['ExitCode']}, oom killed: {state['OOMKilled']}")
        return 0 if smoke.returncode == 0 else 1
    finally:
        docker("rm", "-f", name, check=False)


if __name__ == "__main__":
    sys.exit(main())
