#!/bin/sh
# Build the kit service's container image, push it to an Artifact Registry repository, deploy it to Cloud Run, print its address and run the smoke check against it.
#
#   sh deploy/deploy.sh --project PROJECT --region REGION --repository REPOSITORY [--repository-location LOCATION] [options]
#
# The project, the region and the repository are arguments, or the environment (TRIOFORGE_GCP_PROJECT, TRIOFORGE_GCP_REGION, TRIOFORGE_GCP_REPOSITORY); none is written in any file of the repository.
# The region is where Cloud Run runs the service, and is a region only. The place of the image repository is a setting of its own, the location (--repository-location, $TRIOFORGE_GCP_REPOSITORY_LOCATION), which is
# the region unless it is given, and may also be a multi-region location (us, europe, asia): the registry's host is made from it (us-docker.pkg.dev), and nothing else is.
# `--dry-run` prints every command it would run, and runs none.
#
# What it does, in this order:
#   1. checks its arguments and the tools it needs (docker, gcloud, Python), and that the Artifact Registry repository exists in its location (it does not make it: it says the command);
#   2. builds the image from the repository root (docker build, for linux/amd64, which Cloud Run runs) under a local tag, and asks the image itself which data release it holds and what its own id is;
#   3. tags it LOCATION-docker.pkg.dev/PROJECT/REPOSITORY/trioforge-service:DATA_RELEASE-IMAGE_ID (the first 12 digits of the image's id), so that a tag names everything that is in the image: the code, the lock, the
#      rules, the data and the base. Build the same code again from the same layers and you get the same tag. A tag that the registry has is never pushed over: when it has the digest this machine pushed for
#      this image it is deployed as it is, and when it has any other the script stops (a tag is not moved);
#   4. pushes it (docker push, after `gcloud auth configure-docker` for the registry's host) when the registry has not the tag, and asks the registry for the image's digest;
#   5. gcloud run deploy BY DIGEST (REGISTRY/trioforge-service@sha256:...), never by the tag: what is deployed is the image that was pushed. It passes the memory, the CPUs, the concurrency, the cap on instances,
#      NO minimum instance, the request time-out, the start-up CPU boost, unauthenticated access (the site's own worker calls the service, and the service takes nothing of a visitor but the items and counts of a
#      request, which it does not keep), ALL THREE settings of the service (workers, queue, trios: a set that replaces what an earlier revision had, so none of its settings stays behind) and the secret that
#      holds the key between the proxy and the service, or none;
#   6. prints the service's address, and runs scripts/service-smoke.py against it, expecting the data release of the image (with --results FOLDER, against the published rows of that folder as well).
#
# The key between the proxy and the service. The service's address is public, so anyone could call it past the site's worker and the limits there. `--proxy-key-secret NAME` names a secret of Google's Secret
# Manager (the NAME, never the value: this script never reads, prints or writes one) whose latest version is put in the service's environment as TRIOFORGE_SERVICE_PROXY_KEY; the service then refuses
# (403) every request that does not carry that value in X-TrioForge-Proxy, and the site's worker is given the same value as its secret SERVICE_KEY (`wrangler pages secret put SERVICE_KEY`). Without the option the
# deployment has no key, and the script says so: anyone who finds the address can call the service.
#
# The time a request can take, and where each limit is set. The numbers, in seconds:
#     the longest wait for a worker                    20   (MAX_WAIT_S of service/schema.py: past it the answer is `busy`)
#     the longest job: the longest budget and the time a worker has past it     60 + 5 = 65   (MAX_BUDGET_MS of service/schema.py, HARD_EXTRA_S of service/pool.py)
#     so the service has answered every request by    85   (20 + 60 + 5 = 85)
#     the page gives up on a best kit or an Upgrade at     90   (jobLimitMs of static/remote/service.js: the service's 85 and 5 seconds to carry the answer, 20 + 60 + 5 + 5 = 90: a full pool reads as busy, never as a time-out)
#     the site's worker gives up on an answer, headers and body, at     90   (PROXY_ANSWER_MS of site/build.py: the same 90, from where it asked the service)
#     the platform's request time-out (--timeout)     120  (the proxy's 90 and 30 more: it is the last to end a request, and the error page it sends is one the worker reads as a service that is not there)
# A kit (the value of a kit, its best buffs, its rates, the order of motes) is short, and waits for a worker for less: 5 (KIT_MAX_WAIT_S of service/schema.py, then `busy`), works for at most 20 (KIT_BUDGET_S of
# service/app.py) and has 5 past it (HARD_EXTRA_S): 5 + 20 + 5 = 30, and the page gives a call of a kit 30 and 5 more to carry the answer, 35 (KIT_LIMIT_MS of static/remote/kitvalue.js), so a full pool reads as busy.
# A test (pipeline/tests/test_deploy_script.py) holds each to the one before it.
#
# What it needs: Docker running, the gcloud CLI signed in (`gcloud auth login`) to a project with the Cloud Run and Artifact Registry APIs on, and the roles that allow pushing to the repository
# (Artifact Registry Writer), deploying (Cloud Run Admin) and acting as the service's account (Service Account User); `--allow-unauthenticated` also needs the right to set the service's access
# policy, which an organization policy can forbid, and a secret needs the Secret Manager Secret Accessor role on the service's account. The build of the site for this service is then, with the address this
# script printed:
#   python -m trioforge.site.build ... --engine remote --service-origin ADDRESS
#
# Options (each also an environment variable where it is named):
#   --project ID            the Google Cloud project              ($TRIOFORGE_GCP_PROJECT)
#   --region NAME           the Cloud Run region of the service, the name Google Cloud gives it: a region only, never us, europe or asia   ($TRIOFORGE_GCP_REGION)
#   --repository NAME       the Artifact Registry repository (Docker format)                      ($TRIOFORGE_GCP_REPOSITORY)
#   --repository-location NAME  where the repository is: a region, or us, europe or asia (default: the region)   ($TRIOFORGE_GCP_REPOSITORY_LOCATION)
#   --service NAME          the Cloud Run service (default trioforge-kit)                         ($TRIOFORGE_GCP_SERVICE)
#   --proxy-key-secret NAME the Secret Manager secret that holds the key between the proxy and the service (the name only)   ($TRIOFORGE_GCP_PROXY_KEY_SECRET)
#   --memory SIZE           the memory of an instance (2Gi), --cpu N its vCPUs (2)
#   --max-instances N       the cap on instances (3): the cost and the load on the catalog have a ceiling
#   --timeout SECONDS       the request time-out (120: see the numbers above; below 90, what the site's worker waits, it is refused)
#   --workers N --queue N --trios N    the settings of the service (TRIOFORGE_SERVICE_WORKERS, _QUEUE and _TRIOS), always passed (2, 8 and 12, the image's); the concurrency of an instance is workers + queue
#   --results FOLDER        a folder of published results, given to the smoke check
#   --dry-run               print the commands and run none
#
# The exit status is 0 when every step passed, 1 when one did not, and 2 for a command that is not understood.

set -eu

here=$(cd "$(dirname "$0")" && pwd)
root=$(dirname "$here")

project=${TRIOFORGE_GCP_PROJECT-}
region=${TRIOFORGE_GCP_REGION-}
repository=${TRIOFORGE_GCP_REPOSITORY-}
repository_location=${TRIOFORGE_GCP_REPOSITORY_LOCATION-}
service=${TRIOFORGE_GCP_SERVICE-trioforge-kit}
proxy_key_secret=${TRIOFORGE_GCP_PROXY_KEY_SECRET-}
memory=2Gi
cpu=2
max_instances=3
timeout_seconds=120
workers=2
queue=8
trios=12
results=
dry_run=0

usage() {
    sed -n '2,/^$/p' "$0" | sed 's/^# \{0,1\}//' >&2
}

die() {
    echo "deploy: $1 (exit ${2:-1})" >&2
    exit "${2:-1}"
}

need_value() {
    [ "$#" -ge 2 ] || die "$1 needs a value" 2
}

while [ "$#" -gt 0 ]; do
    case "$1" in
        --project) need_value "$@"; project=$2; shift 2 ;;
        --region) need_value "$@"; region=$2; shift 2 ;;
        --repository) need_value "$@"; repository=$2; shift 2 ;;
        --repository-location) need_value "$@"; [ -n "$2" ] || die "--repository-location needs a location: a region, or us, europe or asia" 2; repository_location=$2; shift 2 ;;
        --service) need_value "$@"; service=$2; shift 2 ;;
        --proxy-key-secret) need_value "$@"; [ -n "$2" ] || die "--proxy-key-secret needs the name of a secret" 2; proxy_key_secret=$2; shift 2 ;;
        --memory) need_value "$@"; memory=$2; shift 2 ;;
        --cpu) need_value "$@"; cpu=$2; shift 2 ;;
        --max-instances) need_value "$@"; max_instances=$2; shift 2 ;;
        --timeout) need_value "$@"; timeout_seconds=$2; shift 2 ;;
        --workers) need_value "$@"; workers=$2; shift 2 ;;
        --queue) need_value "$@"; queue=$2; shift 2 ;;
        --trios) need_value "$@"; trios=$2; shift 2 ;;
        --results) need_value "$@"; results=$2; shift 2 ;;
        --dry-run) dry_run=1; shift ;;
        -h | --help) usage; exit 0 ;;
        *) echo "deploy: unknown option $1" >&2; usage; exit 2 ;;
    esac
done

# ---- the arguments, checked before anything is run (a value goes into commands: only what these patterns allow) ----

matches() {
    # (grep looks at a value one line at a time, so a value of which one line fits the pattern would be taken, and the rest of it would go into the commands: a line break is refused first)
    case $2 in
        *"
"*) return 1 ;;
    esac
    printf '%s' "$2" | grep -Eq "$1"
}

[ -n "$project" ] || die "no project: give --project or set TRIOFORGE_GCP_PROJECT" 2
[ -n "$region" ] || die "no region: give --region or set TRIOFORGE_GCP_REGION" 2
[ -n "$repository" ] || die "no repository: give --repository or set TRIOFORGE_GCP_REPOSITORY" 2
[ -n "$repository_location" ] || repository_location=$region
matches '^[a-z][a-z0-9-]{4,28}[a-z0-9]$' "$project" || die "the project is a Google Cloud project id (6 to 30 lower-case letters, digits and hyphens)" 2
matches '^[a-z]+-[a-z]+[0-9]+$' "$region" || die "the region is a Cloud Run region name (letters, a hyphen, letters and a number): a multi-region value (us, europe, asia) is the place of the image repository, which --repository-location takes" 2
matches '^([a-z]+-[a-z]+[0-9]+|us|europe|asia)$' "$repository_location" || die "the repository location is a Google Cloud region name (letters, a hyphen, letters and a number) or a multi-region location (us, europe or asia)" 2
matches '^[a-z][a-z0-9-]{0,62}$' "$repository" || die "the repository is an Artifact Registry repository name (lower-case letters, digits and hyphens, beginning with a letter)" 2
matches '^[a-z][a-z0-9-]{0,48}$' "$service" || die "the service is a Cloud Run service name (lower-case letters, digits and hyphens, beginning with a letter)" 2
[ -z "$proxy_key_secret" ] || matches '^[A-Za-z][A-Za-z0-9_-]{0,254}$' "$proxy_key_secret" || die "the secret is a Secret Manager secret name (letters, digits, hyphens and underscores, beginning with a letter): the name, never the value" 2
matches '^[0-9]+(\.[0-9]+)?$' "$cpu" || die "--cpu is a number of vCPUs" 2
matches '^[0-9]+(Mi|Gi)$' "$memory" || die "--memory is a size such as 2Gi" 2
for pair in "max-instances:$max_instances" "timeout:$timeout_seconds" "workers:$workers" "queue:$queue" "trios:$trios"; do
    matches '^[1-9][0-9]{0,5}$' "${pair#*:}" || die "--${pair%%:*} is a whole number above 0" 2
done
[ "$timeout_seconds" -ge 90 ] || die "--timeout is at least 90 seconds, the time the site's worker waits for an answer: the platform must not end a request first" 2
[ -z "$results" ] || [ -d "$results" ] || die "--results is a folder" 2
# (an instance takes as many requests at once as the pool of the service holds: the workers and the queue behind them; one more would be Cloud Run's to refuse, not the service's busy answer)
concurrency=$((workers + queue))

# ---- the commands: run, or (--dry-run) printed ----

run() {
    if [ "$dry_run" = 1 ]; then
        printf '+'
        for word in "$@"; do printf ' %s' "$word"; done
        printf '\n'
    else
        "$@"
    fi
}

step() {
    echo "deploy: $*"
}

python=${PYTHON-}
if [ -z "$python" ]; then
    if command -v python3 >/dev/null 2>&1 && python3 -c 'import sys; sys.exit(0)' >/dev/null 2>&1; then
        python=python3
    elif command -v python >/dev/null 2>&1; then
        python=python
    fi
fi
for tool in docker gcloud; do
    command -v "$tool" >/dev/null 2>&1 || [ "$dry_run" = 1 ] || die "$tool is not on the path"
done
[ -n "$python" ] || [ "$dry_run" = 1 ] || die "no Python on the path (set PYTHON)"

host="$repository_location-docker.pkg.dev"
image_base="$host/$project/$repository/trioforge-service"
local_tag="trioforge-service:deploy-$$"
platform=linux/amd64

# the digest the registry holds for an image reference (empty when it has none: a tag that is not there is no error)
registry_digest() {
    gcloud artifacts docker images describe "$1" --project "$project" --format 'value(image_summary.digest)' 2>/dev/null || true
}

# ---- 1. the repository ----

step "checking that the Artifact Registry repository $repository exists in $repository_location"
if [ "$dry_run" = 1 ]; then
    run gcloud artifacts repositories describe "$repository" --project "$project" --location "$repository_location"
elif ! gcloud artifacts repositories describe "$repository" --project "$project" --location "$repository_location" >/dev/null 2>&1; then
    die "the repository $repository is not in $repository_location of the project (or you may not read it). To make it: gcloud artifacts repositories create $repository --repository-format=docker --location=$repository_location --project=$project"
fi

# ---- 2. the image, and what is in it ----

step "building the image for $platform"
run docker build --platform "$platform" --tag "$local_tag" "$root"

step "reading the data release and the engine hash from the image, and its id"
if [ "$dry_run" = 1 ]; then
    run docker run --rm --platform "$platform" --entrypoint python "$local_tag" -c "from trioforge.service.engine import Engine; v = Engine().versions(); print(v['data_release'], v['engine_hash'])"
    run docker image inspect --format '{{.Id}}' "$local_tag"
    data_release=data-YYYY-MM-DD
    engine_hash=ENGINEHASH000000000000
    image_id=IMAGEID0000000000000000
else
    identity=$(docker run --rm --platform "$platform" --entrypoint python "$local_tag" -c "from trioforge.service.engine import Engine; v = Engine().versions(); print(v['data_release'], v['engine_hash'])")
    data_release=${identity%% *}
    engine_hash=${identity#* }
    matches '^data-[0-9]{4}-[0-9]{2}-[0-9]{2}$' "$data_release" || die "the image names no data release"
    matches '^[0-9a-f]{64}$' "$engine_hash" || die "the image names no engine hash"
    image_id=$(docker image inspect --format '{{.Id}}' "$local_tag")
    image_id=${image_id#sha256:}
    matches '^[0-9a-f]{64}$' "$image_id" || die "docker gave no id for the image"
fi
short_id=$(printf '%s' "$image_id" | cut -c1-12)
image="$image_base:$data_release-$short_id"
step "the image is $image (engine hash $(printf '%s' "$engine_hash" | cut -c1-12))"
run docker tag "$local_tag" "$image"

# ---- 3. the registry ----

step "pushing the image, unless the registry has the tag (a tag is never pushed over)"
run gcloud auth configure-docker "$host" --quiet
if [ "$dry_run" = 1 ]; then
    run gcloud artifacts docker images describe "$image" --project "$project" --format 'value(image_summary.digest)'
    run docker push "$image"
    run gcloud artifacts docker images describe "$image" --project "$project" --format 'value(image_summary.digest)'
    digest=sha256:DIGEST-OF-THE-PUSHED-IMAGE
else
    held=$(registry_digest "$image")
    if [ -n "$held" ]; then
        known=$(docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$local_tag" 2>/dev/null || true)
        if printf '%s\n' "$known" | grep -Fxq "$image_base@$held"; then
            step "the registry has $image already, with the digest this machine pushed for this image: it is deployed as it is"
            digest=$held
        else
            die "the registry has $image with the digest $held, which is not the digest of the image built here (this machine pushed another, or none, for it). A tag is never moved: nothing was pushed or deployed. Build again after a change, or deploy that digest on purpose with gcloud"
        fi
    else
        run docker push "$image"
        digest=$(registry_digest "$image")
    fi
    matches '^sha256:[0-9a-f]{64}$' "$digest" || die "the registry gave no digest for $image"
fi

# ---- 4. the service ----

step "deploying $service to Cloud Run in $region, by the digest $digest"
if [ -n "$proxy_key_secret" ]; then
    run gcloud run deploy "$service" --project "$project" --region "$region" --image "$image_base@$digest" --port 8080 \
        --memory "$memory" --cpu "$cpu" --concurrency "$concurrency" --max-instances "$max_instances" --min-instances 0 \
        --timeout "$timeout_seconds" --cpu-boost --allow-unauthenticated \
        --set-env-vars "TRIOFORGE_SERVICE_WORKERS=$workers,TRIOFORGE_SERVICE_QUEUE=$queue,TRIOFORGE_SERVICE_TRIOS=$trios" \
        --set-secrets "TRIOFORGE_SERVICE_PROXY_KEY=$proxy_key_secret:latest" --quiet
else
    echo "deploy: no proxy key: the service takes a call from anyone who has its address (--proxy-key-secret NAME gives it one)" >&2
    run gcloud run deploy "$service" --project "$project" --region "$region" --image "$image_base@$digest" --port 8080 \
        --memory "$memory" --cpu "$cpu" --concurrency "$concurrency" --max-instances "$max_instances" --min-instances 0 \
        --timeout "$timeout_seconds" --cpu-boost --allow-unauthenticated \
        --set-env-vars "TRIOFORGE_SERVICE_WORKERS=$workers,TRIOFORGE_SERVICE_QUEUE=$queue,TRIOFORGE_SERVICE_TRIOS=$trios" \
        --clear-secrets --quiet
fi

step "the address of the service"
if [ "$dry_run" = 1 ]; then
    run gcloud run services describe "$service" --project "$project" --region "$region" --format "value(status.url)"
    address=https://ADDRESS-OF-THE-SERVICE
else
    address=$(gcloud run services describe "$service" --project "$project" --region "$region" --format "value(status.url)")
    matches '^https://[A-Za-z0-9.-]+$' "$address" || die "Cloud Run gave no address for $service"
fi
echo "deploy: the service is at $address"

# ---- 5. the smoke check ----

step "the smoke check, expecting $data_release"
set -- "$address" --expect-release "$data_release"
[ -z "$results" ] || set -- "$@" --results "$results"
if [ -n "$proxy_key_secret" ]; then
    # the service takes only the calls that carry its key: the value goes from the secret into the environment of the smoke check alone (never printed, never written, never on a command line)
    if [ "$dry_run" = 1 ]; then
        run gcloud secrets versions access latest --secret "$proxy_key_secret" --project "$project"
    else
        TRIOFORGE_SMOKE_PROXY_KEY=$(gcloud secrets versions access latest --secret "$proxy_key_secret" --project "$project") || die "the secret $proxy_key_secret could not be read"
        export TRIOFORGE_SMOKE_PROXY_KEY
    fi
    set -- "$@" --proxy-key-env TRIOFORGE_SMOKE_PROXY_KEY
fi
run "${python:-python}" "$root/scripts/service-smoke.py" "$@"
echo "deploy: done. Build the site for it with: python -m trioforge.site.build --results RESULTS --out OUT --engine remote --service-origin $address ..."
