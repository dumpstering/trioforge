"""``python -m trioforge.service``: the kit service, served by uvicorn on ``$PORT`` (8080 when it is not set), as the container runs it.

The address is ``$TRIOFORGE_SERVICE_HOST`` (the machine's own, 127.0.0.1, unless it says otherwise: the image says 0.0.0.0, which a container must listen on) and the port ``$PORT``, which Cloud Run sets. The
settings of the service are the ones :meth:`~trioforge.service.app.ServiceSettings.from_env` reads (``$TRIOFORGE_CATALOG``, ``$TRIOFORGE_SERVICE_WORKERS``, ``$TRIOFORGE_SERVICE_QUEUE``,
``$TRIOFORGE_SERVICE_TRIOS``, ``$TRIOFORGE_SERVICE_CORS``, ``$TRIOFORGE_SERVICE_TABLES_ROOT``: the root of the rules and the client tables, this checkout when it is not set, and ``$TRIOFORGE_SERVICE_HELD``: the image sets none,
and the service then works out the items that the held list keeps out of every kit before it listens, and does not start when it cannot).

A SIGTERM (or Ctrl+C) ends it cleanly and soon: no new connection is taken, a connection still open (a stream that is being sent) gets :data:`GRACE_S` seconds, and then the application ends, which closes the pool and
ends every worker process. Cloud Run kills a container 10 seconds after its SIGTERM, so the grace and the closing of the pool have to fit in that; a test holds it to it.
"""

from __future__ import annotations

import logging
import os
import sys
from collections.abc import Mapping

import uvicorn

__all__ = ["DEFAULT_PORT", "GRACE_S", "address_from_env", "main"]

DEFAULT_PORT = 8080
#: the seconds that a connection that is still open has, after the signal, before it is cut (the pool then closes in a second or two: a worker is ended by its own thread, with a few seconds of grace of its own at the most)
GRACE_S = 4


def address_from_env(environ: Mapping[str, str] | None = None) -> tuple[str, int]:
    """``(host, port)`` of the environment: ``$TRIOFORGE_SERVICE_HOST`` (127.0.0.1 when it is not set) and ``$PORT`` (:data:`DEFAULT_PORT` when it is not set, or empty). A port that is not a whole number from 1 to 65535 is a
    :class:`ValueError`: a service that listens somewhere else than it was told is worse than one that does not start."""
    environ = os.environ if environ is None else environ
    host = environ.get("TRIOFORGE_SERVICE_HOST") or "127.0.0.1"
    text = environ.get("PORT") or ""
    if not text:
        return host, DEFAULT_PORT
    if not (text.isascii() and text.isdigit() and 1 <= int(text) <= 65535):
        raise ValueError("$PORT is a whole number from 1 to 65535")
    return host, int(text)


def main() -> int:
    try:
        host, port = address_from_env()
    except ValueError as error:
        print(f"trioforge.service: {error}", file=sys.stderr)
        return 2
    log = logging.getLogger("trioforge.service")  # (what the service says of itself goes to the same stream as uvicorn's lines)
    log.setLevel(logging.INFO)
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(levelname)s:     %(message)s"))
    log.addHandler(handler)
    log.propagate = False
    config = uvicorn.Config(
        "trioforge.service.app:create_app", factory=True, host=host, port=port, log_level="info", access_log=False, server_header=False, timeout_graceful_shutdown=GRACE_S, proxy_headers=False,
    )
    uvicorn.Server(config).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
