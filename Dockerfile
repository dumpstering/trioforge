# The kit service (pipeline/trioforge/service) as a container image, for Google Cloud Run. Build it from the repository root:
#
#   docker build -t trioforge-service .
#
# What is in it: the modules of the package that the service imports, rules/, the catalog, the table of quests (the held list is read with it, when the service starts) and the client tables of derived/, and the packages of requirements-service.lock, installed with
# --require-hashes. Nothing else (scripts/image_files.py says what, from the code; a test reads the built image's files and fails on anything it does not name). It runs as a user that is not root, with no
# shell: python -m trioforge.service listens on 0.0.0.0:$PORT (8080 when it is not set) and ends cleanly on SIGTERM.

# The one base of every stage, by digest (the multi-platform index of python:3.12-slim; change it on purpose, with the lock).
ARG BASE=python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

# 1. the packages: only the files the lock lists the hashes of (no source builds: the base has no compiler)
FROM ${BASE} AS packages
COPY requirements-service.lock /requirements-service.lock
RUN python -m pip install --no-cache-dir --disable-pip-version-check --require-hashes --only-binary=:all: --prefix=/opt/packages -r /requirements-service.lock

# 2. the files of the application, as scripts/image_files.py works them out from the code
FROM ${BASE} AS files
WORKDIR /src
COPY scripts/image_files.py scripts/image_files.py
COPY pipeline/trioforge pipeline/trioforge
COPY rules rules
COPY derived/client derived/client
COPY derived/catalog.json derived/catalog.json
COPY derived/quests.json derived/quests.json
RUN python scripts/image_files.py --root /src --copy /app

# 3. the image
FROM ${BASE}
# pip is not needed to run it (the packages are in place), and an image that cannot install anything is one less thing to misuse
RUN python -m pip uninstall -y pip \
    && useradd --system --uid 10001 --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin trioforge
COPY --from=packages /opt/packages /usr/local
COPY --from=files /app /app
# the bytecode is made now, so that the service and each of its workers start without compiling (the code is read-only for the user it runs as)
RUN python -m compileall -q /app/pipeline
USER 10001:10001
WORKDIR /app
# The settings of the service (see ServiceSettings.from_env), for the 2 vCPUs and 2 GiB of the Cloud Run service that deploy/deploy.sh makes: a worker process for each vCPU, a queue of 8 jobs behind
# them (a request that finds the pool full is a 503 with Retry-After), and 12 trios kept in memory by each worker. Measured (docs/rebuild/kit-service.md, section 10): the service is 140 MiB, each worker 170
# MiB with four trios and about 5 MiB more for each further one (258 MiB with 25), so 12 trios in each of two workers are under 700 MiB, with the whole of 2 GiB to spare for a solve.
ENV PYTHONPATH=/app/pipeline \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TRIOFORGE_SERVICE_HOST=0.0.0.0 \
    TRIOFORGE_SERVICE_WORKERS=2 \
    TRIOFORGE_SERVICE_QUEUE=8 \
    TRIOFORGE_SERVICE_TRIOS=12
EXPOSE 8080
ENTRYPOINT ["python", "-m", "trioforge.service"]
