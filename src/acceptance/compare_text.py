"""Two runs compared, for the terminal (#464).

Renders `runs_compare.RunComparison` and `CompareChoices`, and reads nothing
itself: what the text shows is what `--json` dumps, in the same order and the
same words as the viewer's Compare screen
(`viewer/static/js/screens/compare-format.js`).
"""

from __future__ import annotations

from acceptance.runs_compare import (
    ChainSide,
    CompareChoices,
    CompareStep,
    MatchedObligation,
    RunComparison,
    StageComparison,
)


def _money(value: float) -> str:
    return f"${value:.4f}"


def _change(value: float) -> str:
    if round(value, 4) == 0:
        return "no change"
    return f"{'+' if value > 0 else '-'}${abs(value):.4f}"


def _seconds(value: float | None) -> str:
    if value is None:
        return "—"
    if 0 < value < 0.05:
        return "<0.1s"
    if value < 60:
        return f"{value:.1f}s"
    minutes, seconds = divmod(round(value), 60)
    return f"{minutes}m {seconds:02d}s"


def _table(header: tuple[str, ...], rows: list[tuple[str, ...]]) -> list[str]:
    widths = [max(len(row[i]) for row in (header, *rows)) for i in range(len(header))]

    def line(row: tuple[str, ...]) -> str:
        return "  " + "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)).rstrip()

    return [line(header), line(tuple("-" * w for w in widths)), *(line(row) for row in rows)]


def _stored(value: str | None) -> str:
    return "—" if value is None else value


def _side(side: ChainSide) -> list[str]:
    if side.items is None:
        return [f"      {side.note or 'nothing in this run'}"]
    lines = [f"      {item.label}: {item.value}" for item in side.items] or ["      none"]
    if side.note:
        lines.append(f"      ({side.note})")
    if side.calls:
        lines.append("      calls " + ", ".join(str(c.number) for c in side.calls))
    return lines


def _step(step: CompareStep, first: str, second: str) -> list[str]:
    mark = {"same": "same", "first difference": "FIRST DIFFERENCE", "also differs": "also differs"}
    where = f"{step.stage}"
    lines = [f"    {step.n}. {step.title} ({where}): {mark[step.state.value]}"]
    if step.state.value == "same":
        return lines
    if step.changed:
        lines.append(f"      differs in: {', '.join(step.changed)}")
    lines.append(f"     first, {first}:")
    lines += _side(step.first)
    lines.append(f"     second, {second}:")
    lines += _side(step.second)
    return lines


def _matched(m: MatchedObligation, first: str, second: str) -> list[str]:
    lines = []
    name = m.second_id if m.first_id == m.second_id else f"{m.first_id} -> {m.second_id}"
    if m.reworded:
        lines.append(f"  reworded: {name} (matched by {m.matched_by})")
        lines.append(f"    first:  {m.first_description}")
        lines.append(f"    second: {m.second_description}")
    if m.changes:
        a, b = m.first, m.second
        lines.append(f"  {', '.join(m.changes)} changed: {name}")
        lines.append(
            f"    rating {_stored(a.evidence_class)} ({a.covered_defects} of "
            f"{a.enumerated_defects} killed) -> {_stored(b.evidence_class)} "
            f"({b.covered_defects} of {b.enumerated_defects} killed)"
        )
        lines.append(f"    coverage {_stored(a.coverage_status)} -> {_stored(b.coverage_status)}")
        lines.append(
            f"    tests recommended for {', '.join(a.recommended) or 'none'} -> "
            f"{', '.join(b.recommended) or 'none'}"
        )
        lines.append("    both chains, step by step:")
        for step in m.chain:
            lines += _step(step, first, second)
    return lines


def _stage_row(s: StageComparison) -> tuple[str, ...]:
    asked = []
    if s.replayed:
        asked.append(f"{s.replayed} replayed")
    if s.reused:
        asked.append(f"{s.reused} reused, no call")
    if s.asked_again:
        asked.append(f"{s.asked_again} asked again")
    return (
        s.name,
        f"{_seconds(s.first_seconds)} -> {_seconds(s.second_seconds)}",
        f"{s.first_calls} -> {s.second_calls}",
        ", ".join(asked) or "—",
        f"{_money(s.first_spend_usd)} -> {_money(s.second_spend_usd)}",
        _change(s.spend_change_usd),
    )


def render(c: RunComparison) -> str:
    first, second = c.first.run, c.second.run
    a, b = first.run_id, second.run_id
    lines = [
        c.headline,
        "",
        f"first:  {first.command} {a}  started {first.started_at}  {c.first.result}",
        f"second: {second.command} {b}  started {second.started_at}  {c.second.result}"
        + ("  (continues the first)" if c.continues else ""),
        "",
        "Inputs",
    ]
    lines += _table(
        ("input", "first", "second", ""),
        [
            (
                row.name,
                _stored(row.first),
                _stored(row.second),
                ("same" if row.same else "DIFFERS") + ("" if row.counted else ", not an input"),
            )
            for row in c.inputs
        ],
    )
    n = c.counts
    lines += [
        "",
        "Results (obligations matched by id, then by text, then by the claims they cite)",
        (
            f"  in both {n.in_both} · added {n.added} · removed {n.removed} · reworded {n.reworded}"
            f" · rating, coverage or recommendation changed {n.changed} · unchanged {n.unchanged}"
        ),
    ]
    for end in c.added:
        lines.append(f"  added in the second: {end.id}: {end.description}")
    for end in c.removed:
        lines.append(f"  removed from the first: {end.id}: {end.description}")
    for m in c.matched:
        lines += _matched(m, a, b)
    same = [v.name for v in c.run_level if v.same]
    for v in c.run_level:
        if not v.same:
            counted = "" if v.counted else " (shown, not counted)"
            lines += [
                f"  {v.name} differs{counted}:",
                f"    first:  {_stored(v.first)}",
                f"    second: {_stored(v.second)}",
            ]
    if same:
        lines.append(f"  also compared, no difference: {', '.join(same)}")
    lines += ["", "Time, calls and spend, by step (first -> second)"]
    lines += _table(
        ("step", "wall time", "calls", "second run's calls", "spent", "change"),
        [_stage_row(s) for s in c.stages],
    )
    lines.append(
        f"  whole run: {_seconds(c.first.wall_seconds)} -> {_seconds(c.second.wall_seconds)}, "
        f"{c.first.totals.calls} -> {c.second.totals.calls} calls, "
        f"{_money(c.first.totals.run_spend_usd)} -> {_money(c.second.totals.run_spend_usd)} "
        f"({_change(c.second.totals.run_spend_usd - c.first.totals.run_spend_usd)})"
    )
    return "\n".join(lines)


def render_choices(choices: CompareChoices) -> str:
    if not choices.choices:
        return f"No other {choices.command} run to compare {choices.run_id} with."
    lines = [f"Compare {choices.command} {choices.run_id} with:"]
    lines += _table(
        ("run", "started", "result", "why"),
        [(c.run_id, c.started_at[:19].replace("T", " "), c.result, c.why) for c in choices.choices],
    )
    lines.append(f"\n  acceptance run {choices.run_id} --compare <run>")
    return "\n".join(lines)
