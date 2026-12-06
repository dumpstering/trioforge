"""The best kit on request: the Python side of what the page asks the browser's engine for when a visitor changes a setting.

``schema`` has the request and the answer with their limits, ``engine`` the pure function that answers (``best_kit``), ``pool`` the worker processes that run it, and ``app`` the thin HTTP layer over them
(FastAPI; its pins are in ``requirements-service.txt``). The first two need nothing but the pipeline's own requirements.
"""
