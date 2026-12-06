"""``deploy/deploy.sh`` run for real against stand-ins for ``docker``, ``gcloud`` and the smoke check.

The script changes things outside this computer, so these tests never run it against the real tools: they put a ``docker``, a ``gcloud`` and a ``python`` of their own first on the path. Each stand-in writes the
words of every call it is given to a log and answers what the test says (the id of the image, the digest the registry holds for a tag, the digest it gives a pushed image). What is checked is what the script does
with those answers: which image it pushes, which it deploys, and when it stops.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "deploy" / "deploy.sh"
SH = shutil.which("sh")
pytestmark = pytest.mark.skipif(SH is None, reason="no sh on this computer")

IMAGE_ID = "ab12cd34ef56" + "0" * 52
ENGINE_HASH = "e" * 64
RELEASE = "data-2026-01-02"
TAG = f"{RELEASE}-ab12cd34ef56"
BASE = "europe-west1-docker.pkg.dev/some-project/some-repo/trioforge-service"
OLD = "sha256:" + "1" * 64
NEW = "sha256:" + "2" * 64

DOCKER = r"""#!/bin/sh
echo "docker $*" >> "$STUB_LOG"
case "$1" in
  build) exit 0 ;;
  tag) exit 0 ;;
  push) : > "$STUB_STATE/pushed"; exit 0 ;;
  run) echo "$STUB_RELEASE $STUB_ENGINE_HASH"; exit 0 ;;
  image)
    case "$*" in
      *RepoDigests*) printf '%s' "$STUB_REPO_DIGESTS"; exit 0 ;;
      *) echo "sha256:$STUB_IMAGE_ID"; exit 0 ;;
    esac ;;
esac
exit 0
"""
GCLOUD = r"""#!/bin/sh
echo "gcloud $*" >> "$STUB_LOG"
case "$1 $2 $3" in
  "artifacts repositories describe") exit 0 ;;
  "artifacts docker images")
    if [ -n "$STUB_REGISTRY_DIGEST" ]; then echo "$STUB_REGISTRY_DIGEST"; exit 0; fi
    if [ -f "$STUB_STATE/pushed" ]; then echo "$STUB_PUSHED_DIGEST"; exit 0; fi
    exit 1 ;;
  "run services describe") echo "https://stub-service.example"; exit 0 ;;
  "secrets versions access") echo "$STUB_SECRET_VALUE"; exit 0 ;;
esac
exit 0
"""
PYTHON = r"""#!/bin/sh
echo "smoke $*" >> "$STUB_LOG"
[ -z "${STUB_EXPECT_KEY-}" ] || [ "${TRIOFORGE_SMOKE_PROXY_KEY-}" = "$STUB_EXPECT_KEY" ] || { echo "the smoke check was not given the key" >> "$STUB_LOG"; exit 1; }
exit 0
"""


NL = chr(10)
GIVEN = ("--project", "some-project", "--region", "europe-west1", "--repository", "some-repo")


def deploy(
    tmp_path: Path, *args: str, registry: str = "", repo_digests: str = "", extra_env: dict[str, str] | None = None, given: tuple[str, ...] = GIVEN
) -> tuple[subprocess.CompletedProcess, list[str]]:  # fmt: skip
    """Run the script with ``given`` (the project, the region and the repository, unless a test leaves one out to give it by the environment) and then ``args``."""
    stubs = tmp_path / "stubs"
    stubs.mkdir(parents=True, exist_ok=True)
    for name, text in (("docker", DOCKER), ("gcloud", GCLOUD), ("python", PYTHON)):
        (stubs / name).write_text(text, encoding="utf-8", newline="\n")
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    log = tmp_path / "log.txt"
    log.write_text("", encoding="utf-8")
    base = {name: value for name, value in os.environ.items() if not name.startswith("TRIOFORGE_GCP_")}
    env = {
        **base, "PATH": f"{stubs}{os.pathsep}{os.environ['PATH']}", "PYTHON": str(stubs / "python"), "STUB_LOG": str(log), "STUB_STATE": str(state), "STUB_IMAGE_ID": IMAGE_ID, "STUB_RELEASE": RELEASE,
        "STUB_ENGINE_HASH": ENGINE_HASH, "STUB_REGISTRY_DIGEST": registry, "STUB_PUSHED_DIGEST": NEW, "STUB_REPO_DIGESTS": repo_digests, "STUB_SECRET_VALUE": "the-value-of-the-key-0123456789", **(extra_env or {}),
    }
    done = subprocess.run([SH, str(SCRIPT), *given, *args], capture_output=True, text=True, env=env, timeout=120, check=False)
    return done, log.read_text(encoding="utf-8").splitlines()


def called(log: list[str], prefix: str) -> list[str]:
    return [line for line in log if line.startswith(prefix)]


def deploy_line(log: list[str]) -> list[str]:
    found = called(log, "gcloud run deploy")
    assert len(found) == 1, found
    return found[0].split()


def option(words: list[str], name: str) -> str:
    return words[words.index(name) + 1]


# ---- what is deployed is what was built ----------------------------------------------------------------------------------------


def test_the_image_is_built_for_linux_amd64_and_run_as_that_to_ask_it_what_it_holds(tmp_path):
    done, log = deploy(tmp_path)
    assert done.returncode == 0, done.stdout + done.stderr
    build = called(log, "docker build")
    assert len(build) == 1 and "--platform linux/amd64" in build[0]
    assert all("--platform linux/amd64" in line for line in called(log, "docker run"))


def test_the_tag_names_the_image_by_its_own_id_and_a_new_tag_is_pushed_and_deployed_by_the_digest_the_registry_gives_it(tmp_path):
    done, log = deploy(tmp_path)
    assert done.returncode == 0, done.stdout + done.stderr
    assert called(log, "docker tag")[0].endswith(f"{BASE}:{TAG}")
    assert called(log, "docker push") == [f"docker push {BASE}:{TAG}"]
    words = deploy_line(log)
    assert option(words, "--image") == f"{BASE}@{NEW}", "deployed by digest, never by the tag"
    assert f"{BASE}:{TAG}" not in " ".join(words)
    smoke = called(log, "smoke")[0]
    assert "https://stub-service.example" in smoke and f"--expect-release {RELEASE}" in smoke


def test_the_tag_changes_with_the_image_whatever_the_engine_hash_is(tmp_path):
    """After a change to the lock, the Dockerfile, rules/ or derived/ the image has another id, so another tag, and is pushed: the engine hash alone would not have said so."""
    first, log_one = deploy(tmp_path / "one", extra_env={"STUB_IMAGE_ID": "1" * 64})
    second, log_two = deploy(tmp_path / "two", extra_env={"STUB_IMAGE_ID": "2" * 64})
    assert first.returncode == second.returncode == 0
    pushed_one, pushed_two = called(log_one, "docker push")[0], called(log_two, "docker push")[0]
    assert pushed_one != pushed_two and pushed_one.endswith(f"{RELEASE}-{'1' * 12}") and pushed_two.endswith(f"{RELEASE}-{'2' * 12}")


def test_a_tag_the_registry_has_with_the_digest_this_machine_pushed_for_it_is_not_pushed_again_and_is_deployed_by_that_digest(tmp_path):
    done, log = deploy(tmp_path, registry=OLD, repo_digests=f"{BASE}@{OLD}\n")
    assert done.returncode == 0, done.stdout + done.stderr
    assert called(log, "docker push") == []
    assert option(deploy_line(log), "--image") == f"{BASE}@{OLD}"


@pytest.mark.parametrize("known", ["", "other.example/repo/image@sha256:" + "3" * 64 + "\n", f"{BASE}@{NEW}\n"])
def test_a_tag_the_registry_holds_with_another_digest_stops_the_deploy_before_anything_is_changed(tmp_path, known):
    done, log = deploy(tmp_path, registry=OLD, repo_digests=known)
    assert done.returncode == 1, done.stdout + done.stderr
    assert called(log, "docker push") == [] and called(log, "gcloud run deploy") == [] and called(log, "smoke") == []
    assert TAG in done.stderr and OLD in done.stderr, "it says which tag and which digest"


def test_a_digest_that_is_not_one_stops_it(tmp_path):
    done, log = deploy(tmp_path, extra_env={"STUB_PUSHED_DIGEST": "not-a-digest"})
    assert done.returncode == 1 and called(log, "gcloud run deploy") == []


# ---- the settings: all three, every time ---------------------------------------------------------------------------------------


def test_every_deploy_passes_all_three_settings_in_a_set_that_replaces_what_an_earlier_revision_had(tmp_path):
    done, log = deploy(tmp_path)
    assert done.returncode == 0
    words = deploy_line(log)
    assert "--set-env-vars" in words and "--update-env-vars" not in words
    assert option(words, "--set-env-vars") == "TRIOFORGE_SERVICE_WORKERS=2,TRIOFORGE_SERVICE_QUEUE=8,TRIOFORGE_SERVICE_TRIOS=12"
    assert option(words, "--concurrency") == "10"


def test_the_settings_it_is_given_are_the_ones_passed_and_the_concurrency_is_the_workers_and_the_queue(tmp_path):
    done, log = deploy(tmp_path, "--workers", "3", "--queue", "5", "--trios", "7")
    assert done.returncode == 0
    words = deploy_line(log)
    assert option(words, "--set-env-vars") == "TRIOFORGE_SERVICE_WORKERS=3,TRIOFORGE_SERVICE_QUEUE=5,TRIOFORGE_SERVICE_TRIOS=7"
    assert option(words, "--concurrency") == "8"


def test_the_concurrency_is_not_a_setting_of_its_own(tmp_path):
    done, log = deploy(tmp_path, "--concurrency", "50")
    assert done.returncode == 2 and called(log, "docker build") == []


def test_the_settings_of_the_image_and_the_defaults_of_the_script_are_one():
    env = dict(re.findall(r"(TRIOFORGE_SERVICE_\w+)=(\d+)", (REPO / "Dockerfile").read_text(encoding="utf-8")))
    text = SCRIPT.read_text(encoding="utf-8")
    for name, variable in (("TRIOFORGE_SERVICE_WORKERS", "workers"), ("TRIOFORGE_SERVICE_QUEUE", "queue"), ("TRIOFORGE_SERVICE_TRIOS", "trios")):
        assert re.search(rf"^{variable}={env[name]}$", text, re.MULTILINE), variable


# ---- the key between the proxy and the service ---------------------------------------------------------------------------------------


def test_the_name_of_a_secret_is_passed_and_never_a_value(tmp_path):
    value = "the-value-of-the-key-0123456789"
    done, log = deploy(tmp_path, "--proxy-key-secret", "kit-proxy-key", extra_env={"TRIOFORGE_SERVICE_PROXY_KEY": value})
    assert done.returncode == 0, done.stdout + done.stderr
    words = deploy_line(log)
    assert option(words, "--set-secrets") == "TRIOFORGE_SERVICE_PROXY_KEY=kit-proxy-key:latest"
    assert "--clear-secrets" not in words
    assert value not in "\n".join(log) + done.stdout + done.stderr


def test_with_no_secret_named_the_service_has_none_and_the_script_says_so(tmp_path):
    done, log = deploy(tmp_path)
    words = deploy_line(log)
    assert "--clear-secrets" in words and "--set-secrets" not in words
    assert "proxy key" in (done.stdout + done.stderr).lower()


@pytest.mark.parametrize("name", ["", "1starts-with-a-digit", "has space", "has;semicolon", "$(command)", "x" * 300])
def test_a_secret_name_is_checked_before_it_goes_into_a_command(tmp_path, name):
    done, log = deploy(tmp_path, "--proxy-key-secret", name)
    assert done.returncode == 2 and called(log, "docker build") == []


def test_the_secret_name_can_come_from_the_environment(tmp_path):
    done, log = deploy(tmp_path, extra_env={"TRIOFORGE_GCP_PROXY_KEY_SECRET": "from-env"})
    assert done.returncode == 0, done.stdout + done.stderr
    assert option(deploy_line(log), "--set-secrets") == "TRIOFORGE_SERVICE_PROXY_KEY=from-env:latest"


# ---- the region of Cloud Run and the location of the image repository are two settings, and the arguments are checked as one line each --------------------------------


@pytest.mark.parametrize("region", ["europe-west1", "northamerica-northeast2", "us-central1"])
def test_the_region_is_a_cloud_run_region_and_the_repository_is_in_it_unless_it_is_given_a_location_of_its_own(tmp_path, region):
    done, log = deploy(tmp_path, "--region", region)
    assert done.returncode == 0, done.stdout + done.stderr
    host = f"{region}-docker.pkg.dev"
    assert called(log, "docker push")[0].startswith(f"docker push {host}/some-project/some-repo/trioforge-service:"), "the host of the registry is made from the region when there is no location"
    assert called(log, "gcloud artifacts repositories describe")[0].endswith(f"--location {region}")
    assert called(log, "gcloud auth configure-docker")[0].startswith(f"gcloud auth configure-docker {host}")
    assert option(deploy_line(log), "--region") == region


@pytest.mark.parametrize("location", ["us", "europe", "asia", "europe-west1", "northamerica-northeast2"])
def test_the_repository_location_is_a_region_or_a_multi_region_location_and_the_service_stays_in_its_region(tmp_path, location):
    done, log = deploy(tmp_path, "--repository-location", location)
    assert done.returncode == 0, done.stdout + done.stderr
    host = f"{location}-docker.pkg.dev"
    assert called(log, "docker push")[0].startswith(f"docker push {host}/some-project/some-repo/trioforge-service:"), "the host of the registry is made from the location"
    assert called(log, "gcloud artifacts repositories describe")[0].endswith(f"--location {location}")
    assert called(log, "gcloud auth configure-docker")[0].startswith(f"gcloud auth configure-docker {host}")
    words = deploy_line(log)
    assert option(words, "--region") == "europe-west1", "Cloud Run is in the region, whatever the location of the repository is"
    assert option(words, "--image") == f"{host}/some-project/some-repo/trioforge-service@{NEW}"
    describe = called(log, "gcloud run services describe")[0]
    assert "--region europe-west1" in describe and "--location" not in describe


def test_the_repository_location_can_come_from_the_environment_and_is_the_region_when_it_is_empty_there(tmp_path):
    done, log = deploy(tmp_path, extra_env={"TRIOFORGE_GCP_REPOSITORY_LOCATION": "europe"})
    assert done.returncode == 0, done.stdout + done.stderr
    assert called(log, "docker push")[0].startswith("docker push europe-docker.pkg.dev/some-project/some-repo/trioforge-service:")
    assert option(deploy_line(log), "--region") == "europe-west1"
    again, again_log = deploy(tmp_path / "again", extra_env={"TRIOFORGE_GCP_REPOSITORY_LOCATION": ""})
    assert again.returncode == 0 and called(again_log, "docker push")[0].startswith(f"docker push {BASE}:")
    argument, argument_log = deploy(tmp_path / "argument", "--repository-location", "asia", extra_env={"TRIOFORGE_GCP_REPOSITORY_LOCATION": "europe"})
    assert argument.returncode == 0 and called(argument_log, "docker push")[0].startswith("docker push asia-docker.pkg.dev/"), "the argument wins"


def test_a_dry_run_shows_the_region_and_the_location_of_the_repository_each_in_the_command_it_belongs_to(tmp_path):
    done, log = deploy(tmp_path, "--dry-run", "--repository-location", "us")
    assert done.returncode == 0, done.stdout + done.stderr
    assert log == [], "a dry run runs nothing"
    shown = [line for line in done.stdout.splitlines() if line.startswith("+ ")]

    def command(prefix):
        found = [line for line in shown if line.startswith(prefix)]
        assert len(found) >= 1, (prefix, shown)
        return found

    assert command("+ gcloud artifacts repositories describe some-repo")[0].endswith("--location us")
    assert command("+ gcloud auth configure-docker")[0].startswith("+ gcloud auth configure-docker us-docker.pkg.dev")
    assert command("+ docker tag")[0].split()[-1].startswith("us-docker.pkg.dev/some-project/some-repo/trioforge-service:")
    assert all(line.startswith("+ docker push us-docker.pkg.dev/some-project/some-repo/trioforge-service:") for line in command("+ docker push"))
    run = command("+ gcloud run deploy")[0].split()
    assert option(run, "--region") == "europe-west1" and option(run, "--image").startswith("us-docker.pkg.dev/some-project/some-repo/trioforge-service@")
    assert "--region europe-west1" in command("+ gcloud run services describe")[0]
    joined = "\n".join(shown)
    assert "--region us " not in joined and "--location europe-west1" not in joined, "each is in the command it belongs to and in no other"


@pytest.mark.parametrize("region", ["", "u", "usa", "us-", "EU", "asia1", "us central", "europe-west", "multi", "us;rm", "$(x)", "a-b", "us-europe"])
def test_a_region_that_is_not_the_name_of_a_region_is_refused_before_anything_is_run(tmp_path, region):
    done, log = deploy(tmp_path, "--region", region)
    assert done.returncode == 2 and called(log, "docker build") == [] and "region" in done.stderr


@pytest.mark.parametrize("region", ["us", "europe", "asia"])
def test_a_multi_region_value_is_refused_for_the_region_and_the_message_names_the_option_that_takes_it(tmp_path, region):
    """Cloud Run runs in a region: ``us`` is a location of a repository only."""
    done, log = deploy(tmp_path, "--region", region)
    assert done.returncode == 2 and called(log, "docker build") == [] and called(log, "gcloud") == []
    assert "--repository-location" in done.stderr and "region" in done.stderr
    environment, environment_log = deploy(tmp_path / "env", given=("--project", "some-project", "--repository", "some-repo"), extra_env={"TRIOFORGE_GCP_REGION": region})
    assert environment.returncode == 2 and environment_log == []


@pytest.mark.parametrize("location", ["", "u", "usa", "US", "us-", "asia1", "us central", "europe-west", "multi", "us;rm", "$(x)", "a-b", "us-europe"])
def test_a_repository_location_that_is_neither_a_region_nor_us_europe_or_asia_is_refused_before_anything_is_run(tmp_path, location):
    done, log = deploy(tmp_path, "--repository-location", location)
    assert done.returncode == 2 and called(log, "docker build") == [] and called(log, "gcloud") == []
    assert "repository location" in done.stderr or "--repository-location" in done.stderr


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        ("TRIOFORGE_GCP_REGION", "europe-west1" + NL + "evil"), ("TRIOFORGE_GCP_REGION", "us" + NL), ("TRIOFORGE_GCP_REGION", NL + "us"), ("TRIOFORGE_GCP_REGION", "us" + NL + "asia"),
        ("TRIOFORGE_GCP_PROJECT", "some-project" + NL + "other-project"), ("TRIOFORGE_GCP_REPOSITORY", "some-repo" + NL + "other"), ("TRIOFORGE_GCP_SERVICE", "kit" + NL + "other"),
        ("TRIOFORGE_GCP_PROXY_KEY_SECRET", "a-secret" + NL + "and-more"),
        ("TRIOFORGE_GCP_REPOSITORY_LOCATION", "europe-west1" + NL + "evil"), ("TRIOFORGE_GCP_REPOSITORY_LOCATION", "us" + NL), ("TRIOFORGE_GCP_REPOSITORY_LOCATION", NL + "us"), ("TRIOFORGE_GCP_REPOSITORY_LOCATION", "us" + NL + "asia"),
    ],
)  # fmt: skip
def test_a_value_with_a_line_break_in_it_is_refused_though_one_of_its_lines_is_fine(tmp_path, variable, value):
    """The environment carries a line break to the script as it is (an argument of a command does not on every system), and ``grep`` looks at a value one line at a time: a value of which one line fits the pattern
    was taken, and the rest of it went into the commands."""
    left_out = {"TRIOFORGE_GCP_PROJECT": "--project", "TRIOFORGE_GCP_REGION": "--region", "TRIOFORGE_GCP_REPOSITORY": "--repository"}.get(variable)
    if left_out is not None:
        words = list(GIVEN)
        at = words.index(left_out)
        del words[at : at + 2]
        given = tuple(words)
    else:
        given = GIVEN
    done, log = deploy(tmp_path, given=given, extra_env={variable: value})
    assert done.returncode == 2 and called(log, "docker build") == [] and called(log, "gcloud") == [], done.stdout + done.stderr


@pytest.mark.parametrize("pattern", ["^[0-9]+(Mi|Gi)$", "^[1-9][0-9]{0,5}$", "^[a-z][a-z0-9-]{0,48}$", "^[0-9]+([.][0-9]+)?$"])
def test_the_check_of_every_argument_refuses_a_line_break_whatever_the_pattern(pattern):
    """The function the script checks its arguments with, run on its own: a value whose first or last line fits the pattern is not a value that does (the memory, a count, a name and a number of CPUs are four of its patterns)."""
    text = SCRIPT.read_text(encoding="utf-8").split("matches() {", 1)[1].split(NL + "}", 1)[0]
    fits = {"^[0-9]+(Mi|Gi)$": "2Gi", "^[1-9][0-9]{0,5}$": "12", "^[a-z][a-z0-9-]{0,48}$": "kit", "^[0-9]+([.][0-9]+)?$": "2.5"}[pattern]
    script = "matches() {" + text + NL + "}" + NL + 'if matches "$P" "$V"; then echo yes; else echo no; fi'
    for value, expected in ((fits, "yes"), (fits + NL + "x", "no"), ("x" + NL + fits, "no"), (fits + NL, "no"), (NL + fits, "no")):
        done = subprocess.run([SH, "-c", script], capture_output=True, text=True, env={**os.environ, "P": pattern, "V": value}, timeout=60, check=False)
        assert done.stdout.strip() == expected, (pattern, repr(value), done.stdout, done.stderr)


# ---- the request time-out, and what a refusal says of its exit status -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("seconds", ["1", "60", "89"])
def test_a_request_time_out_below_the_90_seconds_the_sites_worker_waits_is_refused_in_one_line_before_anything_is_run(tmp_path, seconds):
    """The platform's request time-out must not end a request before the site's worker has given up on it (``PROXY_ANSWER_MS``, 90 seconds), or the page is told a service that is not there where the service was only slow."""
    done, log = deploy(tmp_path, "--timeout", seconds)
    assert done.returncode == 2 and called(log, "docker build") == [] and called(log, "gcloud") == []
    lines = done.stderr.strip().splitlines()
    assert lines == ["deploy: --timeout is at least 90 seconds, the time the site's worker waits for an answer: the platform must not end a request first (exit 2)"], done.stderr


@pytest.mark.parametrize("seconds", ["90", "120", "300"])
def test_a_request_time_out_of_90_seconds_or_more_is_passed_on(tmp_path, seconds):
    done, log = deploy(tmp_path, "--timeout", seconds)
    assert done.returncode == 0, done.stdout + done.stderr
    assert option(deploy_line(log), "--timeout") == seconds


def last_line(text):
    return text.strip().splitlines()[-1]


@pytest.mark.parametrize(
    ("args", "status"),
    [(("--region", "us"), 2), (("--timeout", "10"), 2), (("--cpu", "many"), 2), (("--project", ""), 2)],
    ids=["a region that is not one", "a time-out that is too short", "a cpu that is not a number", "no project"],
)
def test_a_refusal_of_the_script_says_the_exit_status_it_ends_with(tmp_path, args, status):
    done, _ = deploy(tmp_path, *args)
    assert done.returncode == status
    assert re.search(rf"\(exit {status}\)$", last_line(done.stderr)), done.stderr
    line = last_line(done.stderr)
    assert line.startswith("deploy: ") and not re.search(rf" {status} \(exit {status}\)$", line), done.stderr  # (the message and then the status once: the status is not an argument that is printed as a word of the message)


def test_a_failure_of_a_step_says_the_exit_status_it_ends_with_too(tmp_path):
    done, _ = deploy(tmp_path, registry=OLD)  # (the registry holds the tag with another digest: the script stops, with the status 1)
    assert done.returncode == 1
    assert re.search(r"\(exit 1\)$", last_line(done.stderr)), done.stderr


def test_die_is_the_one_place_that_ends_the_script_with_a_message_and_it_says_the_status():
    text = SCRIPT.read_text(encoding="utf-8")
    body = re.search(r"^die\(\) \{\n(.*?)^\}", text, re.M | re.S).group(1)
    assert 'exit "${2:-1}"' in body and "(exit ${2:-1})" in body
