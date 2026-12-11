"""The viewer's JSON API: a table of read-only routes over `acceptance.runs`.

Every route is a GET that returns exactly what one read-layer function returns,
dumped as JSON, so anything the viewer shows is reachable from the CLI in the
same shape (`acceptance runs --json`, `acceptance run <id> --json`). There is no
write route and the server refuses every method but GET and HEAD, so the viewer
cannot change a run, a review or a task file.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from acceptance.runs import RunFormatError, RunNotFound, Runs

Handler = Callable[["ApiContext", dict[str, str], dict[str, str]], Any]


@dataclass(frozen=True)
class ApiContext:
    """What a route may read: the repository the viewer was started in, and
    its run records through the read layer."""

    repo: Path
    runs: Runs


@dataclass(frozen=True)
class Route:
    pattern: re.Pattern[str]
    handler: Handler


class NotFound(LookupError):
    pass


class Unreadable(ValueError):
    """A run exists but this version cannot read it (`RunFormatError`)."""


def _dump(model: BaseModel) -> Any:
    return model.model_dump(mode="json")


def _about(ctx: ApiContext, _params: dict[str, str], _query: dict[str, str]) -> dict[str, Any]:
    """Which repository this viewer is showing, for the top bar. Not run data."""
    return {"repository": ctx.repo.resolve().name, "read_only": True}


def _list_runs(ctx: ApiContext, _params: dict[str, str], query: dict[str, str]) -> Any:
    return _dump(
        ctx.runs.list_runs(
            command=query.get("command"), outcome=query.get("outcome"), task=query.get("task")
        )
    )


def _run(ctx: ApiContext, params: dict[str, str], _query: dict[str, str]) -> Any:
    return _dump(ctx.runs.run(params["run_id"]))


def _stage(ctx: ApiContext, params: dict[str, str], _query: dict[str, str]) -> Any:
    return _dump(ctx.runs.stage(params["run_id"], params["name"]))


def _call(ctx: ApiContext, params: dict[str, str], _query: dict[str, str]) -> Any:
    return _dump(ctx.runs.call(params["run_id"], params["key"]))


def _obligation(ctx: ApiContext, params: dict[str, str], _query: dict[str, str]) -> Any:
    return _dump(ctx.runs.obligation(params["run_id"], params["obligation_id"]))


def _obligations(ctx: ApiContext, params: dict[str, str], _query: dict[str, str]) -> Any:
    return _dump(ctx.runs.obligations(params["run_id"]))


def _report(ctx: ApiContext, params: dict[str, str], _query: dict[str, str]) -> Any:
    return _dump(ctx.runs.report(params["run_id"]))


def _graph(ctx: ApiContext, params: dict[str, str], _query: dict[str, str]) -> Any:
    return _dump(ctx.runs.graph(params["run_id"]))


def _compare_choices(ctx: ApiContext, params: dict[str, str], _query: dict[str, str]) -> Any:
    return _dump(ctx.runs.compare_choices(params["run_id"]))


def _compare(ctx: ApiContext, params: dict[str, str], _query: dict[str, str]) -> Any:
    return _dump(ctx.runs.compare(params["run_id"], params["other_id"]))


_SEGMENT = r"[^/]+"

ROUTES: tuple[Route, ...] = (
    Route(re.compile(r"^/api/about$"), _about),
    Route(re.compile(r"^/api/runs$"), _list_runs),
    Route(re.compile(rf"^/api/runs/(?P<run_id>{_SEGMENT})$"), _run),
    Route(re.compile(rf"^/api/runs/(?P<run_id>{_SEGMENT})/stages/(?P<name>{_SEGMENT})$"), _stage),
    Route(re.compile(rf"^/api/runs/(?P<run_id>{_SEGMENT})/calls/(?P<key>{_SEGMENT})$"), _call),
    Route(re.compile(rf"^/api/runs/(?P<run_id>{_SEGMENT})/obligations$"), _obligations),
    Route(re.compile(rf"^/api/runs/(?P<run_id>{_SEGMENT})/report$"), _report),
    Route(re.compile(rf"^/api/runs/(?P<run_id>{_SEGMENT})/graph$"), _graph),
    Route(
        re.compile(
            rf"^/api/runs/(?P<run_id>{_SEGMENT})/obligations/(?P<obligation_id>{_SEGMENT})$"
        ),
        _obligation,
    ),
    Route(re.compile(rf"^/api/runs/(?P<run_id>{_SEGMENT})/compare$"), _compare_choices),
    Route(
        re.compile(rf"^/api/runs/(?P<run_id>{_SEGMENT})/compare/(?P<other_id>{_SEGMENT})$"),
        _compare,
    ),
)


def dispatch(
    path: str,
    ctx: ApiContext,
    query: dict[str, str] | None = None,
    routes: tuple[Route, ...] = ROUTES,
) -> Any:
    """Answer one GET under `/api/`.

    Raises `NotFound` for an unknown path or a run, stage, call or obligation
    the read layer does not hold, and `Unreadable` for a run in a format this
    version cannot read.
    """
    for route in routes:
        match = route.pattern.match(path)
        if match:
            try:
                return route.handler(ctx, match.groupdict(), query or {})
            except RunNotFound as exc:
                raise NotFound(str(exc.args[0] if exc.args else exc)) from exc
            except RunFormatError as exc:
                raise Unreadable(str(exc.args[0] if exc.args else exc)) from exc
    raise NotFound(path)
