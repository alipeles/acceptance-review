"""Plain-text renderings of the run read layer's models, for the terminal (#456).

Each function renders one model `acceptance.runs` returns and reads nothing
itself: what the text shows is what `--json` would dump.
"""

from __future__ import annotations

import json

from acceptance import stage_text
from acceptance.runs import (
    CallDetail,
    CallRecord,
    ObligationView,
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
                run.task_path or "—",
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
        f"  task:        {run.task_path or '—'}",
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


def _call_line(call: CallRecord) -> str:
    cost = call.usage.get("cost_usd")
    figure = f"${cost:.4f}" if isinstance(cost, (int, float)) else "—"
    source = "live" if call.live else "replayed"
    subjects = ""
    if call.subjects is not None:
        named = [f"{item.kind.value} {item.id}" for item in call.subjects.items]
        if call.subjects.whole is not None:
            named.insert(0, f"whole {call.subjects.whole.value}")
        subjects = "  about: " + ", ".join(named)
    return f"  #{call.index} {call.key[:12]}  {call.stage}  {source}  {figure}{subjects}"


def render_stage(detail: StageDetail) -> str:
    """One step, for reading: the same sections, in the same words, as the
    viewer's Stage screen (`viewer/static/js/screens/stage-format.js`)."""
    return stage_text.render(detail)


def render_call(detail: CallDetail) -> str:
    call = detail.call
    lines = [
        f"run {detail.run_id}, call {call.key}",
        f"  step:       {call.step or '—'} (label {call.stage})",
        f"  served:     {'live' if call.live else 'replayed from its recording'}",
        f"  model:      {call.model or '—'}",
        f"  usage:      {json.dumps(call.usage, sort_keys=True)}",
        f"  positions:  {', '.join(str(i) for i in detail.occurrences)}",
        f"  recording:  {detail.recording_path}",
    ]
    if detail.recording_missing or detail.recording is None:
        lines.append("  The recording is missing: it has been deleted since this run.")
        return "\n".join(lines)
    recording = detail.recording
    lines.append(
        f"  controls requested: {json.dumps(recording.controls_requested, sort_keys=True)}"
    )
    lines.append(f"  controls applied:   {json.dumps(recording.controls_applied, sort_keys=True)}")
    if recording.stop_reason:
        lines.append(f"  stop reason: {recording.stop_reason}")
    for message in recording.request.get("messages") or []:
        lines.append(f"\n--- {message.get('role', '?')} ---")
        lines.append(str(message.get("content", "")))
    lines.append("\n--- response ---")
    response = recording.response
    lines.append(response if isinstance(response, str) else json.dumps(response))
    return "\n".join(lines)


def render_obligation(view: ObligationView) -> str:
    lines = [f"run {view.run_id}, obligation {view.obligation_id}"]
    if view.obligation is not None:
        lines.append(f"  {view.obligation.description}")
        lines.append(f"  (read from {view.obligation_from})")
    if view.claims:
        lines.append("  claims cited:")
        lines += [f"    {c.id} (line {c.line}): {c.span.text}" for c in view.claims]
    if view.coverage is not None:
        lines.append(f"  coverage: {view.coverage.status.value}: {view.coverage.rationale}")
    if view.rating is not None and view.rating.evidence_class is not None:
        r = view.rating
        lines.append(
            f"  rating: {r.evidence_class} "
            f"({r.covered_defects} of {r.enumerated_defects} defects caught)"
        )
    if view.trace.defects:
        lines.append("  defects:")
    for defect in view.trace.defects:
        state = "survived" if defect.survived else "caught"
        lines.append(f"    {defect.defect.id} ({state}): {defect.defect.description}")
        for verdict in defect.verdicts:
            lines.append(f"      {verdict.test_id}: {'fails' if verdict.kills else 'passes'}")
        for unjudged in defect.unjudged:
            lines.append(f"      {unjudged.test_id}: not judged")
        for recommendation in defect.recommendations:
            lines.append(f"      recommends: {recommendation.expected_output}")
    for group in view.calls:
        lines.append(f"  calls in {group.stage}:")
        lines += ["  " + _call_line(call) for call in group.calls]
    return "\n".join(lines)
