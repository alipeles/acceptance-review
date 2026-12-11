"""Plain-text renderings of the run read layer's models, for the terminal (#456).

Each function renders one model `acceptance.runs` returns and reads nothing
itself: what the text shows is what `--json` would dump.
"""

from __future__ import annotations

from typing import Any

from acceptance import call_text, obligation_text, stage_text
from acceptance.runs import (
    CallDetail,
    ObligationList,
    ObligationView,
    RunLabel,
    RunList,
    RunProgress,
    RunView,
    StageDetail,
    StageView,
)
from acceptance.usage import RunTotals


def _money(value: float | None) -> str:
    return "—" if value is None else f"${value:.4f}"


def _seconds(value: float | None) -> str:
    return "—" if value is None else f"{value:.1f}s"


def _table(header: tuple[str, ...], rows: list[tuple[str, ...]]) -> list[str]:
    widths = [max(len(row[i]) for row in (header, *rows)) for i in range(len(header))]

    def line(row: tuple[str, ...]) -> str:
        return "  " + "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)).rstrip()

    return [line(header), line(tuple("-" * w for w in widths)), *(line(row) for row in rows)]


def _label(label: RunLabel | None, task_path: str | None) -> str:
    """The run's label with its task file beside it, as the viewer shows them (#492)."""
    if label is None:
        return task_path or "—"
    if label.source == "file name" or label.task_file is None:
        return task_path or label.text
    return f"{label.text}  ({task_path or label.task_file})"


def _calls(totals: RunTotals | None) -> str:
    if totals is None:
        return "—"
    return f"{totals.calls} ({totals.provider_calls} live / {totals.replayed_calls} replayed)"


def render_run_list(listing: RunList) -> str:
    if not listing.runs and not listing.unreadable:
        return "No runs recorded."
    rows = []
    for entry in listing.runs:
        run = entry.run
        result = entry.result
        if run.error is not None and run.error.stage:
            result += f" in {run.error.stage}"
        elif entry.stage:
            result += f" in {entry.stage}"
        rows.append(
            (
                run.run_id,
                run.started_at[:19].replace("T", " "),
                run.command,
                result,
                _calls(run.totals or entry.totals_so_far),
                _seconds(entry.wall_seconds),
                _money(run.totals.run_spend_usd if run.totals else None),
                _money(run.totals.evidence_cost_usd if run.totals else None),
                _label(entry.label, run.task_path),
            )
        )
    header = (
        "run",
        "started (UTC)",
        "command",
        "result",
        "model calls",
        "time",
        "this run",
        "recorded",
        "task",
    )
    lines = _table(header, rows) if rows else []
    for unreadable in listing.unreadable:
        lines.append(f"  unreadable: {unreadable.run_id}: {unreadable.reason}")
    return "\n".join(lines)


def _stage_row(view: StageView) -> tuple[str, ...]:
    line, usage = view.line, view.usage
    return (
        line.name,
        line.kind,
        line.status + (f" ({line.skipped_because})" if line.skipped_because else ""),
        _seconds(line.seconds),
        f"{usage.calls} ({usage.provider_calls} live / {usage.replayed_calls} replayed)",
        f"{usage.prompt_tokens:,}",
        f"{usage.completion_tokens:,}",
        _money(usage.run_spend_usd),
        _money(usage.evidence_cost_usd),
    )


_STAGE_HEADER = (
    "step",
    "kind",
    "status",
    "time",
    "model calls",
    "prompt",
    "output",
    "this run",
    "recorded",
)


def _progress_lines(progress: RunProgress | None, pid: int | None) -> list[str]:
    """Where a run that has not ended stands (#463); nothing for one that has."""
    if progress is None:
        return []
    lines = []
    if progress.status == "running":
        if progress.process_alive is None:
            lines.append(
                "  process:     not checkable (none recorded, or another machine); "
                "it may have died without recording an end"
            )
        if progress.current is not None:
            current = progress.current
            lines.append(
                f"  in step:     {current.name} (since {current.started_at}, "
                f"{current.calls} model calls so far)"
            )
        if progress.upcoming:
            lines.append(f"  to come:     {', '.join(s.name for s in progress.upcoming)}")
    elif progress.status == "interrupted" and pid is not None and progress.process_alive is False:
        where = f" in {progress.last_stage}" if progress.last_stage else ""
        lines.append(f"  interrupted{where}: its process ({pid}) ended without recording an end")
    return lines


def render_run(view: RunView) -> str:
    summary = view.summary
    run = summary.run
    totals = summary.totals
    lines = [
        f"run {run.run_id}  ({run.command}, format {run.format_version})",
        f"  result:      {summary.result}",
        f"  started:     {run.started_at}",
        f"  ended:       {run.ended_at or '—'}",
        f"  wall time:   {_seconds(summary.wall_seconds)}",
        f"  task:        {_label(summary.label, run.task_path)}",
        f"  revisions:   {run.base or '—'} .. {run.head or '—'}",
        f"  mode:        {run.mode}",
    ]
    if run.continues:
        lines.append(f"  continues:   {run.continues}")
    if run.error is not None:
        where = f" in {run.error.stage}" if run.error.stage else ""
        lines.append(f"  stopped{where}: {run.error.type}: {run.error.message}")
    lines += _progress_lines(view.progress, run.pid)
    lines += [
        f"  model calls: {_calls(totals)}",
        f"  tokens:      {totals.prompt_tokens:,} in, {totals.completion_tokens:,} out",
        f"  spent this run: {_money(totals.run_spend_usd)}",
        f"  evidence cost:  {_money(totals.evidence_cost_usd)} (what every call cost when recorded)",
    ]
    if view.stages is None:
        lines.append("\n  This run directory has no step record (written before steps were timed).")
    else:
        lines.append("")
        lines += _table(_STAGE_HEADER, [_stage_row(stage) for stage in view.stages])
    return "\n".join(lines)


def render_stage(detail: StageDetail) -> str:
    """One step, for reading: the same sections, in the same words, as the
    viewer's Stage screen (`viewer/static/js/screens/stage-format.js`)."""
    return stage_text.render(detail)


def render_call(detail: CallDetail) -> str:
    """One call, for reading: the same sections, in the same words, as the
    viewer's Call screen (`viewer/static/js/screens/call-format.js`)."""
    return call_text.render(detail)


def render_obligation(view: ObligationView) -> str:
    """One obligation, for reading: the same six steps, in the same words, as
    the viewer's Obligation screen (`viewer/static/js/screens/obligation-format.js`)."""
    return obligation_text.render(view)


def render_obligations(listing: ObligationList) -> str:
    """The run's obligations, as the viewer's obligation list shows them."""
    return obligation_text.render_list(listing)


_GROUP_TITLES = {
    "judged_catches_none": "found and judged, but catch no defect",
    "set_aside": "set aside",
    "never_judged": "never judged against any defect",
}


def render_graph(graph: Any) -> str:
    """One run's graph (`runs_graph.RunGraph`), column by column: each node's
    label and status, what it links to, and the tests that catch no defect."""
    columns = [
        ("task_text", "Task text"),
        ("claim", "Claims"),
        ("obligation", "Obligations"),
        ("defect", "Defects"),
        ("test", "Tests"),
    ]
    targets: dict[str, list[str]] = {}
    for edge in graph.edges:
        targets.setdefault(edge.source, []).append(edge.target.split(":", 1)[1])
    lines = [
        (
            f"run {graph.run_id} ({graph.command}, {graph.status}): "
            f"{len(graph.nodes)} nodes, {len(graph.edges)} links"
        )
    ]
    for kind, title in columns:
        nodes = [n for n in graph.nodes if n.kind.value == kind]
        if graph.command != "check" and kind in ("defect", "test"):
            lines += ["", f"{title}: does not apply to a {graph.command} run"]
            continue
        lines += ["", f"{title} ({len(nodes)})"]
        if kind == "test" and graph.tests is not None:
            lines[-1] = f"{title} ({graph.tests.found} found, {graph.tests.joined} catch a defect)"
        for node in nodes:
            status = f" [{node.status.value}]" if node.status is not None else ""
            links = targets.get(node.id)
            to = f" -> {', '.join(links)}" if links else ""
            lines.append(f"  {node.label}{status}{to}")
            if node.set_aside_reason:
                lines.append(f"    also set aside: {node.set_aside_reason}")
    if graph.tests is not None:
        for group in graph.tests.groups:
            if not group.tests:
                continue
            lines += ["", f"Tests {_GROUP_TITLES[group.kind.value]} ({len(group.tests)})"]
            for test in group.tests:
                why = test.reason or "; ".join(test.reasons)
                lines.append(f"  {test.name}" + (f": {why}" if why else ""))
    merges = graph.steps.claims_to_obligations
    if merges is not None:
        for linked in merges.linked:
            if linked.merged:
                lines += [
                    "",
                    f"Merged by linking into {linked.id}: {', '.join(linked.from_drafts)}",
                ]
    return "\n".join(lines)
