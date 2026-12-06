"""``deploy/deploy.sh``: the script the maintainer deploys the kit service with (build, tag, push, ``gcloud run deploy``, the address, the smoke check).

It is a script that changes things outside this computer, so no test runs it. What is checked is what can be read: that the shell parses it (``sh -n`` runs nothing), that it makes every setting the deployment is
meant to have, that those settings agree with the image's and the proxy's, that its tag says what is in the image, and that no project, region, repository or address is written in any file under ``deploy/``.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

from trioforge.service import schema
from trioforge.service.pool import WorkerPool
from trioforge.site import build

REPO = Path(__file__).resolve().parents[2]
DEPLOY = REPO / "deploy"
SCRIPT = DEPLOY / "deploy.sh"
TEXT = SCRIPT.read_text(encoding="utf-8")
DOCKERFILE = (REPO / "Dockerfile").read_text(encoding="utf-8")


def commands() -> list[str]:
    """The ``run ...`` commands of the script, each with its continuation lines joined."""
    joined = TEXT.replace("\\\n", " ")
    return [" ".join(line.split()) for line in joined.splitlines() if line.strip().startswith("run ")]


def command(prefix: str) -> list[str]:
    found = [line for line in commands() if line.startswith(prefix)]
    assert found, prefix
    return found


def test_the_script_is_in_deploy_and_the_shell_parses_it() -> None:
    assert [path.name for path in DEPLOY.iterdir()] == ["deploy.sh"]
    sh = shutil.which("sh")
    if sh is None:
        pytest.skip("no sh on this computer")
    done = subprocess.run([sh, "-n", str(SCRIPT)], capture_output=True, text=True, check=False)  # (-n: read it, run nothing)
    assert done.returncode == 0, done.stderr
    assert TEXT.startswith("#!/bin/sh\n") and "\r" not in TEXT
    assert "set -eu" in TEXT


def test_it_deploys_with_every_setting_the_deployment_is_meant_to_have() -> None:
    deploys = command("run gcloud run deploy")
    assert len(deploys) == 2  # (with the secret that holds the key between the proxy and the service, and without it)
    for line in deploys:
        words = line.split()
        for flag in ("--image", "--memory", "--cpu", "--concurrency", "--max-instances", "--timeout", "--region", "--project"):
            assert flag in words, (flag, line)
        assert "--cpu-boost" in words and "--allow-unauthenticated" in words
        assert words[words.index("--min-instances") + 1] == "0", "no minimum instance"
        assert "--no-cpu-boost" not in words and "--no-allow-unauthenticated" not in words
        assert words[words.index("--port") + 1] == "8080"
        assert "--set-env-vars" in words and "--update-env-vars" not in words, "a set that replaces what an earlier revision had, all three settings every time"
        assert all(name in line for name in ("TRIOFORGE_SERVICE_WORKERS=$workers", "TRIOFORGE_SERVICE_QUEUE=$queue", "TRIOFORGE_SERVICE_TRIOS=$trios")), line
        assert "--image" in words and '"$image_base@$digest"' in words, "deployed by digest"
    assert "--set-secrets" in deploys[0].split() and "--clear-secrets" not in deploys[0].split()
    assert "--clear-secrets" in deploys[1].split() and "--set-secrets" not in deploys[1].split()


def default(name: str) -> str:
    found = re.search(rf"^{name}=(\S+)$", TEXT, re.MULTILINE)
    assert found is not None, name
    return found.group(1)


def test_its_defaults_are_the_images_and_the_proxys_to_the_second() -> None:
    env = dict(re.findall(r"(TRIOFORGE_SERVICE_\w+)=(\d+)", DOCKERFILE))
    workers, queue = int(env["TRIOFORGE_SERVICE_WORKERS"]), int(env["TRIOFORGE_SERVICE_QUEUE"])
    assert int(default("workers")) == workers and int(default("queue")) == queue and int(default("trios")) == int(env["TRIOFORGE_SERVICE_TRIOS"])
    assert re.search(r"^concurrency=\$\(\(workers \+ queue\)\)$", TEXT, re.MULTILINE), "the instance takes as many requests as the pool does: a request over it is Cloud Run's to refuse, not the service's 503"
    assert default("cpu") == str(workers) and default("memory") == "2Gi"
    # a request may take the longest budget the service gives a solve and the time its worker has past it, and the site's worker gives up on an answer that has not begun after its own limit: both are inside the time-out
    longest = schema.MAX_BUDGET_MS / 1000 + WorkerPool.HARD_EXTRA_S
    assert int(default("timeout_seconds")) > longest
    assert build.PROXY_ANSWER_MS / 1000 > longest and build.PROXY_ANSWER_MS / 1000 < int(default("timeout_seconds"))
    # the sum, which is written down where each limit is set: a wait for a worker and the longest job are what the service takes for a request, the site's worker gives up after it, and the platform after that
    service_takes = schema.MAX_WAIT_S + longest
    assert service_takes == 85.0
    assert service_takes < build.PROXY_ANSWER_MS / 1000 < int(default("timeout_seconds"))
    for place in (SCRIPT, REPO / "pipeline" / "trioforge" / "service" / "app.py", REPO / "pipeline" / "trioforge" / "site" / "build.py"):
        words = place.read_text(encoding="utf-8")
        assert "85" in words and "90" in words and "120" in words, f"{place.name} writes the sum down"
    assert int(default("max_instances")) >= 1
    assert re.search(r"--settings?\b", TEXT) is None


def test_the_limits_around_the_service_are_in_order_the_service_then_the_page_and_the_sites_worker_then_the_platform() -> None:
    """The service has answered by 20 + 60 + 5 = 85 seconds; the page waits for a best kit or an Upgrade for that and 5 seconds to carry the answer (``jobLimitMs`` of ``static/remote/service.js``), which is what the site's worker waits for an answer
    too; the platform's time-out is the last. A page that gave up before the service had answered would read a full pool as a time-out, and a proxy or a platform that ended a request first would cut a job the service still works on."""
    source = (REPO / "pipeline" / "trioforge" / "site" / "static" / "remote" / "service.js").read_text(encoding="utf-8")
    number = lambda name: int(re.search(rf"^export const {name} = ([0-9_]+);", source, re.MULTILINE).group(1).replace("_", ""))  # noqa: E731
    service_takes = schema.MAX_WAIT_S + schema.MAX_BUDGET_MS / 1000 + WorkerPool.HARD_EXTRA_S
    page_waits = (number("MAX_WAIT_MS") + min(60_000, number("MAX_BUDGET_MS")) + number("HARD_EXTRA_MS") + number("CARRY_MS")) / 1000
    assert (service_takes, page_waits) == (85.0, 90.0)
    assert service_takes < page_waits and service_takes < build.PROXY_ANSWER_MS / 1000 <= page_waits < int(default("timeout_seconds"))


def test_it_builds_tags_by_data_release_and_image_id_pushes_and_checks_the_deployed_service() -> None:
    assert command("run docker build")
    assert any("Engine().versions()" in line and "--entrypoint python" in line for line in command("run docker run"))
    assert 'image="$image_base:$data_release-$short_id"' in TEXT and "cut -c1-12" in TEXT and "docker image inspect --format '{{.Id}}'" in TEXT
    assert command("run docker tag") and command("run docker push") and command("run gcloud auth configure-docker")
    body = TEXT.split("set -eu", 1)[1]  # (the header names the same things in the order they are told)
    assert body.index("run docker build") < body.index("run docker tag") < body.index("run docker push") < body.index("run gcloud run deploy") < body.index("service-smoke.py")
    smoke = [line for line in commands() if "service-smoke.py" in line]
    assert len(smoke) == 1 and '"$@"' in smoke[0]
    assert 'set -- "$address" --expect-release "$data_release"' in TEXT and '--results "$results"' in TEXT and "--proxy-key-env" in TEXT
    assert "value(status.url)" in TEXT, "it prints the address Cloud Run gives"
    assert "never pushed over" in TEXT or "is not pushed over" in TEXT, "a tag that is in the registry is not overwritten"
    assert "gcloud artifacts docker images describe" in TEXT and "gcloud artifacts repositories describe" in TEXT


def test_the_project_the_region_and_the_repository_are_arguments_or_environment_and_written_nowhere() -> None:
    for option, variable in (("--project", "TRIOFORGE_GCP_PROJECT"), ("--region", "TRIOFORGE_GCP_REGION"), ("--repository", "TRIOFORGE_GCP_REPOSITORY")):
        assert f"{option})" in TEXT and f"${{{variable}-}}" in TEXT
    assert re.search(r"^(project|region|repository)=\$\{\w+-\}$", TEXT, re.MULTILINE)
    everything = "\n".join(path.read_text(encoding="utf-8") for path in DEPLOY.rglob("*") if path.is_file())
    assert not re.search(r"\b(?:us|europe|asia|australia|southamerica|northamerica|me|africa)-[a-z]+[0-9]+\b", everything), "a region"
    assert not re.search(r"\.run\.app|gcr\.io|[a-z0-9-]+-[0-9]{6,}|@[a-z0-9-]+\.iam|\.iam\.gserviceaccount|AIza[0-9A-Za-z_-]{20,}|ya29\.|-----BEGIN", everything), "an address, an account or a secret"
    assert "docker.pkg.dev" in TEXT and re.search(r'host="\$repository_location-docker\.pkg\.dev"', TEXT), "the registry's host is made from the location of the repository (the region unless it is given)"
    assert not re.search(r"docker\.pkg\.dev/[a-z0-9-]+/", everything.replace("$host/$project", "")), "an image path with a project in it"


def test_the_region_of_cloud_run_and_the_location_of_the_repository_are_two_settings() -> None:
    header = TEXT.split("set -eu")[0]
    assert "--repository-location)" in TEXT and "${TRIOFORGE_GCP_REPOSITORY_LOCATION-}" in TEXT and "--repository-location" in header and "TRIOFORGE_GCP_REPOSITORY_LOCATION" in header
    assert re.search(r'^\[ -n "\$repository_location" \] \|\| repository_location=\$region$', TEXT, re.MULTILINE), "the location is the region unless it is given"
    assert "'^[a-z]+-[a-z]+[0-9]+$' \"$region\"" in TEXT, "the region is the name of a region and no multi-region value"
    assert "'^([a-z]+-[a-z]+[0-9]+|us|europe|asia)$' \"$repository_location\"" in TEXT, "the location is a region or one of us, europe, asia"
    deploys = [line for line in commands() if line.startswith("run gcloud run ")]
    assert deploys and all('--region "$region"' in line and "$repository_location" not in line for line in deploys), "Cloud Run is asked in the region"
    repository = [line for line in commands() if "artifacts repositories describe" in line]
    assert repository and all('--location "$repository_location"' in line and "$region" not in line for line in repository), "the repository is asked in its location"
    contributing = (REPO / "CONTRIBUTING.md").read_text(encoding="utf-8")
    assert "`--repository-location`" in contributing and "TRIOFORGE_GCP_REPOSITORY_LOCATION" in contributing, "the document says it"


def test_every_option_it_takes_is_in_its_header_and_a_wrong_command_is_a_status_of_2() -> None:
    header = TEXT.split("set -eu")[0]
    taken = set(re.findall(r"^\s+(--[a-z-]+)(?: \| --[a-z-]+)?\)", TEXT, re.MULTILINE)) | {"--help"}
    assert {"--project", "--region", "--repository", "--service", "--proxy-key-secret", "--memory", "--cpu", "--max-instances", "--timeout", "--workers", "--queue", "--trios", "--results", "--dry-run"} <= taken
    for option in taken - {"--help"}:
        assert option in header, option
    assert re.search(r'unknown option \$1" >&2; usage; exit 2 ;;', TEXT)
    assert "die" in TEXT and re.search(r'die "no project[^\n]*" 2', TEXT)


def test_a_value_is_checked_before_it_goes_into_a_command() -> None:
    for pattern in ("'^[a-z][a-z0-9-]{4,28}[a-z0-9]$'", "'^([a-z]+-[a-z]+[0-9]+|us|europe|asia)$'", "'^[a-z][a-z0-9-]{0,62}$'", "'^[a-z][a-z0-9-]{0,48}$'", "'^[0-9]+(Mi|Gi)$'"):
        assert pattern in TEXT
    # every expansion of a variable in a command is quoted (the unquoted ones are the checked numbers of the helper functions)
    for line in commands():
        for word in re.findall(r"\$\{?[a-z_]+\}?", line):
            assert re.search(r'"[^"]*' + re.escape(word) + r'[^"]*"', line) or word in ('$python',), (word, line)
