"""The viewer's JSON API: a table of read-only routes.

Every route is a GET that returns a JSON-serialisable value. There is no write
route and the server refuses every method but GET and HEAD, so the viewer cannot
change a run, a review or a task file.

The routes over run records are meant to be thin wrappers over the read layer
(#456, one read layer over run records), returning exactly its structure. That
layer does not exist yet, so `/api/runs` is a placeholder that always answers
with an empty list. Replace it, do not extend it, when #456 lands: the shape of
a run belongs to the read layer, not to this module.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

Handler = Callable[["ApiContext", dict[str, str]], Any]


@dataclass(frozen=True)
class ApiContext:
    """What a route may read. Only the repository the viewer was started in."""

    repo: Path


@dataclass(frozen=True)
class Route:
    pattern: re.Pattern[str]
    handler: Handler


def _about(ctx: ApiContext, _params: dict[str, str]) -> dict[str, Any]:
    """Which repository this viewer is showing, for the top bar."""
    return {"repository": ctx.repo.resolve().name, "read_only": True}


def _runs_placeholder(_ctx: ApiContext, _params: dict[str, str]) -> dict[str, Any]:
    """PLACEHOLDER until #456 (the read layer over run records).

    Always empty, so the Runs screen shows how to produce a first run. It does
    not read `.acceptance/runs/`, and the `placeholder` flag says so to anyone
    calling the API directly.
    """
    return {"runs": [], "placeholder": True}


ROUTES: tuple[Route, ...] = (
    Route(re.compile(r"^/api/about$"), _about),
    Route(re.compile(r"^/api/runs$"), _runs_placeholder),
)


class NotFound(LookupError):
    pass


def dispatch(path: str, ctx: ApiContext, routes: tuple[Route, ...] = ROUTES) -> Any:
    """Answer one GET under `/api/`. Raises `NotFound` for an unknown path."""
    for route in routes:
        match = route.pattern.match(path)
        if match:
            return route.handler(ctx, match.groupdict())
    raise NotFound(path)
