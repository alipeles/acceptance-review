"""Per-stage token, cost and cache accounting for one run (#264).

We spend real money on live runs, and until this existed not a cent of it was
attributable: `llm.py` recorded usage into each transcript, but nothing
aggregated it and nothing retained which stage had issued the call.

**Two quantities, and confusing them produces a false number.** A replayed call
makes no request and costs this run nothing, while the transcript it replays
holds what that call cost *when it was recorded*. Both are wanted — "what did
this run spend" and "what did this evidence cost to produce" — so both are
reported, separately and by name:

- `run_spend_usd` counts only calls answered by the provider. It is the bill.
- `evidence_cost_usd` counts every call, whenever it was paid for. It is what
  producing this review's evidence cost in total.

`run_spend_usd <= evidence_cost_usd` always, and on a fully replayed run the
first is zero while the second is not.

Both are also kept for calls billed to Anthropic's own API alone (#415): a run's
total mixes them with embeddings and Jev, and what a run consumed of its
Anthropic credits is a figure that has to be read off on its own. Which calls
those are is the `provider` each observed call carries, decided once by
`llm.provider_of`, never re-derived here from the model's name. A batched call
already carries its billed price, half the direct one, from the moment it was
recorded (#414), so nothing here re-prices it.

**None of this may enter review state or the rendered report.** Cost varies
between two recordings of the same review, so a byte-identical rerun (M0.5) is
impossible if it does. This module is consumed by the CLI, which prints it to
stderr for exactly the reason the run id goes there.
"""

from __future__ import annotations

import math
import sys
from collections.abc import Iterable, Mapping
from typing import Any

from pydantic import BaseModel

from acceptance.llm import ANTHROPIC, SERVED_FROM_PROVIDER
from acceptance.stages import call_label_order

# The order `pipeline.py::run_review` actually calls the stages in (§10.1), which
# is the order the footer reports them in. Alphabetical was the first cut and it
# read badly: it put `coverage classification` above `decompose` and scattered
# the three `evidence/` stages, so the one question the table is for — where does
# the money go as a review proceeds — had to be reassembled by the reader.
#
# A stage this does not name still appears, after these and alphabetically among
# themselves, so a new stage is reported rather than dropped. It is a
# presentation order, not a whitelist. `tests/test_usage.py` fails when a stage
# the pipeline can issue is missing from this tuple.
#
# Derived from `stages.STAGES`, the one ordered list of a run's steps (#453),
# rather than maintained beside it: each step names the call labels it issues.
_PIPELINE_ORDER = call_label_order()

# Every token field an aggregate sums. Cache-creation and cache-write counts are
# summed but not shown per stage — they explain a cost figure when one is being
# investigated, and cluttering the common case with them helps nobody.
_TOKEN_FIELDS = (
    "prompt_tokens",
    "completion_tokens",
    "total_tokens",
    "cached_tokens",
    "cache_creation_tokens",
    "cache_write_tokens",
    "reasoning_tokens",
)


def _float_sum(values: Iterable[float]) -> float:
    """The correctly rounded sum of `values`, the same on every Python version.

    Plain `sum()` over floats changed in Python 3.12 to a compensated method,
    so the same costs added on 3.10 and on 3.12 could differ in the last digit
    (0.12649999999999997 against 0.1265), and a run's totals written on one
    version would not equal the same totals recomputed on the other (#512).
    `math.fsum` is exact on both.
    """
    return math.fsum(values)


class StageUsage(BaseModel):
    """What one pipeline stage cost, and where its answers came from."""

    stage: str
    # Which model this stage's calls went to. A list because the aggregate must
    # not hide a disagreement: a stage names one model, so two here says
    # something moved mid-run and the reader should see both rather than one
    # chosen arbitrarily. Empty when no call reported a model — a transcript
    # replayed from before this was tracked.
    models: list[str] = []
    provider_calls: int = 0
    replayed_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cache_creation_tokens: int = 0
    cache_write_tokens: int = 0
    run_spend_usd: float = 0.0
    evidence_cost_usd: float = 0.0
    # The same two figures over calls billed to Anthropic's own API (#415).
    anthropic_run_spend_usd: float = 0.0
    anthropic_evidence_cost_usd: float = 0.0
    other_run_spend_usd: float = 0.0
    other_evidence_cost_usd: float = 0.0
    # Summed provider time over this run's LIVE calls (#334), measured in
    # memory and never written to a transcript. None when the stage made no
    # live call. A sum, not elapsed time: calls in a stage run concurrently, so
    # this is the model time the stage cost this run, not wall clock.
    call_seconds: float | None = None

    # Cached-token accounting is kept over only the calls that REPORTED it, so a
    # provider that says nothing about caching cannot be mistaken for one
    # reporting a 0% hit rate. `cached_prompt_tokens` is None when no call in the
    # stage reported anything.
    cached_tokens: int | None = None
    measured_prompt_tokens: int = 0
    # Output tokens spent reasoning (#366), part of `completion_tokens` and
    # already priced there. None when no call reported the figure, for the
    # reason `cached_tokens` gives.
    reasoning_tokens: int | None = None

    @property
    def calls(self) -> int:
        return self.provider_calls + self.replayed_calls

    @property
    def cached_prompt_share(self) -> float | None:
        """Fraction of this stage's prompt tokens the provider served from cache.

        `None` means unmeasured — either no call reported a cached-token count,
        or the calls that did reported no prompt tokens to divide by. It is
        deliberately not 0.0: "we did not measure" and "nothing was cached" are
        the two answers this whole feature exists to tell apart.
        """
        if self.cached_tokens is None or self.measured_prompt_tokens <= 0:
            return None
        return self.cached_tokens / self.measured_prompt_tokens


class RunUsage(BaseModel):
    """Every stage that issued a call, plus the run's two totals."""

    stages: list[StageUsage] = []

    @property
    def run_spend_usd(self) -> float:
        return _float_sum(stage.run_spend_usd for stage in self.stages)

    @property
    def evidence_cost_usd(self) -> float:
        return _float_sum(stage.evidence_cost_usd for stage in self.stages)

    @property
    def anthropic_run_spend_usd(self) -> float:
        return _float_sum(stage.anthropic_run_spend_usd for stage in self.stages)

    @property
    def anthropic_evidence_cost_usd(self) -> float:
        return _float_sum(stage.anthropic_evidence_cost_usd for stage in self.stages)

    @property
    def other_run_spend_usd(self) -> float:
        return _float_sum(stage.other_run_spend_usd for stage in self.stages)

    @property
    def other_evidence_cost_usd(self) -> float:
        return _float_sum(stage.other_evidence_cost_usd for stage in self.stages)

    @property
    def provider_calls(self) -> int:
        return sum(stage.provider_calls for stage in self.stages)

    @property
    def replayed_calls(self) -> int:
        return sum(stage.replayed_calls for stage in self.stages)

    def totals(self) -> RunTotals:
        """The run's figures summed over every stage: the footer's last lines,
        as one typed record (#456)."""
        live_seconds = [s.call_seconds for s in self.stages if s.call_seconds is not None]
        return RunTotals(
            calls=self.provider_calls + self.replayed_calls,
            provider_calls=self.provider_calls,
            replayed_calls=self.replayed_calls,
            prompt_tokens=sum(stage.prompt_tokens for stage in self.stages),
            completion_tokens=sum(stage.completion_tokens for stage in self.stages),
            run_spend_usd=self.run_spend_usd,
            evidence_cost_usd=self.evidence_cost_usd,
            anthropic_run_spend_usd=self.anthropic_run_spend_usd,
            anthropic_evidence_cost_usd=self.anthropic_evidence_cost_usd,
            other_run_spend_usd=self.other_run_spend_usd,
            other_evidence_cost_usd=self.other_evidence_cost_usd,
            call_seconds=_float_sum(live_seconds) if live_seconds else None,
        )


class RunTotals(BaseModel):
    """One run's model-call figures, summed over its stages (#456).

    The same two money figures the footer prints, by the same names, from the
    same `summarize`: `run_spend_usd` is what this run's LIVE calls cost (the
    bill), `evidence_cost_usd` what every call cost when it was recorded,
    replayed ones included. `call_seconds` sums live calls' provider time, as
    the footer's time column does; it is not wall clock.
    """

    calls: int = 0
    provider_calls: int = 0
    replayed_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    run_spend_usd: float = 0.0
    evidence_cost_usd: float = 0.0
    anthropic_run_spend_usd: float = 0.0
    anthropic_evidence_cost_usd: float = 0.0
    other_run_spend_usd: float = 0.0
    other_evidence_cost_usd: float = 0.0
    call_seconds: float | None = None


def _number(usage: Mapping[str, Any], name: str) -> float | None:
    """One numeric usage field, or None if it is missing or not a number.

    Transcripts are long-lived: one recorded before a field existed simply lacks
    it, and one recorded by an injected completion_fn may hold anything. Neither
    is an error — the figure is an annotation, and losing it must never fail a
    review that otherwise completed.
    """
    value = usage.get(name)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def _position(stage: str) -> tuple[int, str]:
    """Sort key: pipeline order first, then anything unrecognised, alphabetically."""
    if stage in _PIPELINE_ORDER:
        return (_PIPELINE_ORDER.index(stage), "")
    return (len(_PIPELINE_ORDER), stage)


def summarize(calls: Iterable[Mapping[str, Any]]) -> RunUsage:
    """Fold `ModelClient.observed_calls` into a per-stage aggregate.

    Stages come out in the order the pipeline runs them, so the table reads as
    the review proceeds. The order is derived from the stage name alone, never
    from the order calls happened to arrive in: two runs over the same input must
    produce the same rows in the same order, and an incremental re-run issues its
    live calls in a different sequence from the run that recorded them.
    """
    by_stage: dict[str, StageUsage] = {}

    for call in calls:
        stage_name = call.get("stage") or ""
        stage = by_stage.setdefault(stage_name, StageUsage(stage=stage_name))
        usage = call.get("usage") or {}
        from_provider = call.get("served_from") == SERVED_FROM_PROVIDER

        model = call.get("model")
        if isinstance(model, str) and model not in stage.models:
            stage.models.append(model)

        if from_provider:
            stage.provider_calls += 1
        else:
            stage.replayed_calls += 1

        for field in _TOKEN_FIELDS:
            value = _number(usage, field)
            if value is None:
                continue
            if field == "cached_tokens":
                # Tracked against its own denominator — see `cached_prompt_share`.
                stage.cached_tokens = (stage.cached_tokens or 0) + int(value)
                prompt = _number(usage, "prompt_tokens")
                if prompt is not None:
                    stage.measured_prompt_tokens += int(prompt)
            elif field == "reasoning_tokens":
                stage.reasoning_tokens = (stage.reasoning_tokens or 0) + int(value)
            else:
                setattr(stage, field, getattr(stage, field) + int(value))

        seconds = call.get("seconds")
        if isinstance(seconds, (int, float)) and from_provider:
            stage.call_seconds = (stage.call_seconds or 0.0) + seconds

        cost = _number(usage, "cost_usd")
        if cost is not None:
            stage.evidence_cost_usd += cost
            if from_provider:
                stage.run_spend_usd += cost
            # Each call into exactly one of the two, summed directly, so neither
            # figure is the other subtracted from a total (which can print -0.0000).
            if call.get("provider") == ANTHROPIC:
                stage.anthropic_evidence_cost_usd += cost
                if from_provider:
                    stage.anthropic_run_spend_usd += cost
            else:
                stage.other_evidence_cost_usd += cost
                if from_provider:
                    stage.other_run_spend_usd += cost

    return RunUsage(stages=[by_stage[name] for name in sorted(by_stage, key=_position)])


def _share(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:.1f}%"


def render(usage: RunUsage) -> str:
    """The footer, as the CLI prints it.

    Says "recorded" rather than "spent" for the second money column on purpose:
    a reader glancing at a replayed run must not read a dollar figure as a bill
    they just incurred.
    """
    if not usage.stages:
        return "Model usage: no model call was made."

    # The reasoning column appears only when some stage reasoned (#366). No
    # stage does by default, and a column of dashes on every ordinary run would
    # be noise; on a run where one stage reasons, every stage shows the column,
    # so the stages that did not are visibly "—" rather than missing.
    show_reasoning = any(stage.reasoning_tokens for stage in usage.stages)

    def row(stage: StageUsage) -> tuple[str, ...]:
        cells = [
            stage.stage,
            # Which model answered for this stage. A stage may name its own
            # (#317), so a footer showing only the run's model would misreport
            # what produced the stage's findings and what it was billed at.
            ", ".join(stage.models) if stage.models else "—",
            f"{stage.calls} ({stage.provider_calls} live / {stage.replayed_calls} replayed)",
            f"{stage.prompt_tokens:,}",
            f"{stage.completion_tokens:,}",
        ]
        if show_reasoning:
            cells.append("—" if stage.reasoning_tokens is None else f"{stage.reasoning_tokens:,}")
        cells += [
            _share(stage.cached_prompt_share),
            f"${stage.run_spend_usd:.4f}",
            f"${stage.evidence_cost_usd:.4f}",
            "—" if stage.call_seconds is None else f"{stage.call_seconds:.1f}s",
        ]
        return tuple(cells)

    rows = [row(stage) for stage in usage.stages]
    header = (
        "stage",
        "model",
        "calls",
        "prompt",
        "output",
        # Part of "output", not added to it: reasoning tokens are billed as
        # output, and the money columns already include them.
        *(("reasoning",) if show_reasoning else ()),
        "cached",
        "this run",
        "recorded",
        "time this run",
    )
    widths = [max(len(row[i]) for row in (header, *rows)) for i in range(len(header))]

    def line(row: tuple[str, ...]) -> str:
        # Stage and model read as labels, so they are left-aligned; every column
        # after them is a figure, and figures line up on the right.
        cells = [row[0].ljust(widths[0]), row[1].ljust(widths[1])]
        cells += [row[i].rjust(widths[i]) for i in range(2, len(row))]
        return "  " + "  ".join(cells).rstrip()

    lines = ["Model usage by stage:", line(header), line(tuple("-" * w for w in widths))]
    lines.extend(line(row) for row in rows)
    lines.append(
        f"  this run spent ${usage.run_spend_usd:.4f} "
        f"on {usage.provider_calls} live call(s); "
        f"the evidence cost ${usage.evidence_cost_usd:.4f} to record "
        f"({usage.replayed_calls} call(s) replayed at no cost to this run)"
    )
    lines.append(
        f"  of which Anthropic credits: ${usage.anthropic_run_spend_usd:.4f} this run, "
        f"${usage.anthropic_evidence_cost_usd:.4f} recorded"
    )
    lines.append(
        f"  other providers: ${usage.other_run_spend_usd:.4f} this run, "
        f"${usage.other_evidence_cost_usd:.4f} recorded"
    )
    return "\n".join(lines)


def report(calls: Iterable[Mapping[str, Any]]) -> None:
    """Print the footer for `calls` on stderr, where every run reports its spend.

    stderr because cost is not reproducible — a replayed run spends nothing where
    the run that recorded it spent money — and stdout is what two runs over the
    same input must produce byte-identically.
    """
    print(render(summarize(calls)), file=sys.stderr)


class LabelUsage(BaseModel):
    """What one stage spent on one labelled subject — a defect, for the mutation
    stages (#338).

    `cost_usd` is the recorded cost, live or replayed, because the comparison it
    serves is between what two ways of building an edit cost to produce. Seconds
    are summed over live calls only and are None when none was live; a defect's
    calls in one stage run one after another, so the sum is that stage's wall
    clock for the defect.
    """

    label: str
    stage: str
    calls: int = 0
    cost_usd: float = 0.0
    seconds: float | None = None


def per_label(calls: Iterable[Mapping[str, Any]], stages: Iterable[str]) -> list[LabelUsage]:
    """Cost and time per (label, stage), for calls in `stages` that carry a label.

    Sorted by label then stage, never by arrival, for `summarize`'s reason.
    """
    wanted = set(stages)
    rows: dict[tuple[str, str], LabelUsage] = {}
    for call in calls:
        stage, label = call.get("stage"), call.get("label")
        if stage not in wanted or not isinstance(label, str):
            continue
        row = rows.setdefault((label, stage), LabelUsage(label=label, stage=stage))
        row.calls += 1
        cost = _number(call.get("usage") or {}, "cost_usd")
        if cost is not None:
            row.cost_usd += cost
        seconds = call.get("seconds")
        if isinstance(seconds, (int, float)) and call.get("served_from") == SERVED_FROM_PROVIDER:
            row.seconds = (row.seconds or 0.0) + seconds
    return [rows[key] for key in sorted(rows)]


def render_per_label(
    calls: Iterable[Mapping[str, Any]], stages: tuple[str, ...], only_with: str
) -> str:
    """One row per label, one cost and time pair per stage — or "" when no call in
    `only_with` was made, so a run that never used that stage prints nothing new.

    Every label any of `stages` touched is shown, not only those `only_with`
    reached, so the comparison has its baseline beside it.
    """
    usage = per_label(calls, stages)
    if not any(row.stage == only_with for row in usage):
        return ""
    by_label: dict[str, dict[str, LabelUsage]] = {}
    for row in usage:
        by_label.setdefault(row.label, {})[row.stage] = row
    header = ("defect", *(f"{stage} {part}" for stage in stages for part in ("$", "time")))
    rows = []
    for label, by_stage in sorted(by_label.items()):
        cells = [label]
        for stage in stages:
            row = by_stage.get(stage)
            if row is None:
                cells += ["—", "—"]
                continue
            cells.append(f"${row.cost_usd:.4f}")
            cells.append("—" if row.seconds is None else f"{row.seconds:.1f}s")
        rows.append(tuple(cells))
    widths = [max(len(row[i]) for row in (header, *rows)) for i in range(len(header))]

    def line(row: tuple[str, ...]) -> str:
        cells = [row[0].ljust(widths[0])]
        cells += [row[i].rjust(widths[i]) for i in range(1, len(row))]
        return "  " + "  ".join(cells).rstrip()

    lines = ["Edit-building cost by defect:", line(header), line(tuple("-" * w for w in widths))]
    lines.extend(line(row) for row in rows)
    return "\n".join(lines)
