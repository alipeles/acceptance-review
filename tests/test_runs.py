"""The one read layer over run records, and the commands that show it (#456).

Most tests read `tests/fixtures/run-records/runs/`, a committed runs root
holding two runs:

- `20261209-fixture-check`, a `check` run of the loan repo in
  `tests/test_call_subjects.py`, made with that file's stub client (no network).
  Its calls were then edited to a mix of live and replayed, each with a cost,
  so the money figures are not all zero, and the steps' live call seconds
  recomputed to match.
- `20261101-older-layout`, what #452 wrote before #453 to #455: `run.json` and
  `calls.jsonl` only, calls without subjects or times, `run.json` without
  totals.

No recording is committed: transcripts live only in `tests/fixtures/transcripts/`
(`test_no_transcript_lives_anywhere_under_the_fixture_tree`). Each test writes
the one recording it joins to (`_KEPT`) into a temporary store, so every other
call's recording, `_DELETED` among them, is missing.
"""

from __future__ import annotations

import ast
import builtins
import io
import json
import pathlib
import re
import shutil

import pytest

from acceptance import llm
from acceptance.cli import build_parser, main, run_runs_command
from acceptance.config import RunConfig
from acceptance.run_label import LABEL_STAGE
from acceptance.run_record import DEFAULT_RUNS_ROOT, RUN_FILE, RunRecord
from acceptance.runs import (
    RunFormatError,
    RunNotFound,
    Runs,
    read_calls,
    read_review,
    render_footer,
)
from acceptance.stage_outputs import DefectEnumerationOutput
from acceptance.stages import CHECK, stages_for
from acceptance.usage import RunUsage
from acceptance.usage import render as render_usage
from acceptance.usage import summarize as summarize_usage
from tests.support import client_finding_nothing

_RUNS = pathlib.Path(__file__).parent / "fixtures" / "run-records" / "runs"
_CHECK = "20261209-fixture-check"
_OLDER = "20261101-older-layout"
# The first defect enumeration call, whose recording is missing.
_DELETED = "84fdd380e815d9fe5f299a387a9284e4c73bc01a406451f960c61b86d599cbc6"
# The coverage classification call, the one whose recording each test writes.
_KEPT = "b64c23b17249bb7b6f8754b7fb3abf91fdeaa0122f55d87db197b5f429b0a3ee"
# The first call of the older run (unit classification); also kept.
_OLDER_KEPT = "b49e7ad9b357b1358aa9e29e4557ed57526538a6694bd0788a76f5dae16b2c6e"
_TARGET = "equal-payments"

# The steps the committed fixture check ran: every step `check` runs, less the
# label step, which was added after the fixture was recorded (#492).
_FIXTURE_STEPS = [stage.name for stage in stages_for(CHECK) if stage.name != LABEL_STAGE]

# A recording in the shape `ModelClient._live_call` writes: the request with
# its schema and controls, the response, the usage and what was honoured.
_RECORDING = {
    "request": {
        "model": "anthropic/claude-sonnet-5-5",
        "messages": [
            {"role": "system", "content": "Answer only in the requested schema."},
            {"role": "user", "content": "Classify how the change covers each obligation."},
        ],
        "response_schema": {"name": "_Coverage", "schema": {"type": "object"}},
        "temperature": 0.0,
        "seed": 0,
    },
    "response": '{"coverages": []}',
    "usage": {"prompt_tokens": 7, "completion_tokens": 3, "total_tokens": 10},
    "stop_reason": "end_turn",
    "controls_applied": {"temperature": 0.0},
}


@pytest.fixture
def transcripts(tmp_path) -> pathlib.Path:
    store = llm.TranscriptStore(tmp_path / "transcripts")
    store.write(_KEPT, _RECORDING)
    store.write(_OLDER_KEPT, _RECORDING)
    return store.root


@pytest.fixture
def runs(transcripts) -> Runs:
    return Runs(_RUNS, transcripts=transcripts)


# --- the list ----------------------------------------------------------------


def test_the_list_holds_every_run_newest_first_with_its_figures(runs):
    listing = runs.list_runs()
    assert [entry.run.run_id for entry in listing.runs] == [_CHECK, _OLDER]
    assert listing.unreadable == []

    check, older = listing.runs
    assert check.run.command == "check"
    assert check.result == "incomplete"
    assert check.format_supported
    assert check.wall_seconds is not None and check.wall_seconds > 0
    assert check.run.base and check.run.head
    # The figures the Runs screen shows come from run.json alone, and agree
    # with the calls the run recorded.
    expected = summarize_usage(read_calls(_RUNS / _CHECK)).totals()
    assert check.run.totals == expected
    assert check.run.totals.provider_calls and check.run.totals.replayed_calls
    assert check.run.totals.run_spend_usd < check.run.totals.evidence_cost_usd

    # Where a failed run stopped, and a run written before totals existed.
    assert older.result == "failed"
    assert older.run.error.type == "LLMError"
    assert older.run.totals is None
    assert older.wall_seconds == 5.0


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        ({"command": "check"}, [_CHECK, _OLDER]),
        ({"command": "decompose"}, []),
        ({"outcome": "failed"}, [_OLDER]),
        ({"outcome": "incomplete"}, [_CHECK]),
        ({"outcome": "completed"}, [_CHECK]),
        ({"task": "task.md"}, [_CHECK, _OLDER]),
        ({"task": "other.md"}, []),
        (
            {"task": "ac2ccdfe6944af1afca4506af7ad00c40682f85383c7234cc622f59f2ef1e402"},
            [_CHECK, _OLDER],
        ),
        ({"outcome": "failed", "command": "check"}, [_OLDER]),
    ],
)
def test_the_list_filters_by_command_outcome_and_task(runs, filters, expected):
    assert [e.run.run_id for e in runs.list_runs(**filters).runs] == expected


def test_listing_a_thousand_runs_opens_only_each_run_json(tmp_path, monkeypatch):
    """Acceptance: listing 1,000 run directories reads only each `run.json`.

    Every file-opening path Python offers is spied on, so a reader that also
    opened `calls.jsonl` or `stages.jsonl` would show up here."""
    root = tmp_path / "runs"
    record = json.loads((_RUNS / _CHECK / RUN_FILE).read_text(encoding="utf-8"))
    for n in range(1000):
        directory = root / f"run-{n:04d}"
        directory.mkdir(parents=True)
        (directory / RUN_FILE).write_text(json.dumps(record | {"run_id": directory.name}))
        for other in ("calls.jsonl", "stages.jsonl", "review.json"):
            (directory / other).write_text("{}\n")

    opened: list[str] = []
    real_open, real_io_open, real_path_open = builtins.open, io.open, pathlib.Path.open

    def spy_open(file, *args, **kwargs):
        opened.append(pathlib.Path(file).name)
        return real_open(file, *args, **kwargs)

    def spy_io_open(file, *args, **kwargs):
        opened.append(pathlib.Path(file).name)
        return real_io_open(file, *args, **kwargs)

    def spy_path_open(self, *args, **kwargs):
        opened.append(self.name)
        return real_path_open(self, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", spy_open)
    monkeypatch.setattr(io, "open", spy_io_open)
    monkeypatch.setattr(pathlib.Path, "open", spy_path_open)

    listing = Runs(root).list_runs()

    assert len(listing.runs) == 1000
    assert opened, "the spies saw nothing, so they prove nothing"
    assert set(opened) == {RUN_FILE}
    assert opened.count(RUN_FILE) <= 2 * 1000


def test_a_directory_without_a_readable_run_json_is_listed_as_unreadable(tmp_path):
    root = tmp_path / "runs"
    shutil.copytree(_RUNS / _CHECK, root / _CHECK)
    (root / "half-written").mkdir()
    (root / "garbled").mkdir()
    (root / "garbled" / RUN_FILE).write_text("{not json")
    listing = Runs(root).list_runs()
    assert [e.run.run_id for e in listing.runs] == [_CHECK]
    assert {u.run_id for u in listing.unreadable} == {"half-written", "garbled"}


# --- one run -----------------------------------------------------------------


def test_a_runs_summary_reads_its_parts_and_totals(runs):
    summary = runs.summary(_CHECK)
    assert summary.run.run_id == _CHECK
    assert summary.parts.calls and summary.parts.stages and summary.parts.review
    assert not summary.parts.decompose_result
    assert summary.parts.outputs == _FIXTURE_STEPS
    totals = summary.totals
    assert totals.calls == 22
    assert totals.calls == totals.provider_calls + totals.replayed_calls
    calls = read_calls(_RUNS / _CHECK)
    assert totals.prompt_tokens == sum(c["usage"].get("prompt_tokens", 0) for c in calls)
    assert totals.completion_tokens == sum(c["usage"].get("completion_tokens", 0) for c in calls)
    assert totals.prompt_tokens > 0
    assert totals.run_spend_usd < totals.evidence_cost_usd
    assert summary.totals == summary.run.totals


def test_a_runs_totals_equal_the_footer_rendered_from_its_record(runs):
    """The figures and the per-label rows are the footer's, not a second sum."""
    summary = runs.summary(_CHECK)
    footer = render_footer(_RUNS / _CHECK)
    assert render_usage(RunUsage(stages=summary.by_label)) in footer
    t = summary.totals
    assert (
        f"this run spent ${t.run_spend_usd:.4f} on {t.provider_calls} live call(s); "
        f"the evidence cost ${t.evidence_cost_usd:.4f} to record "
        f"({t.replayed_calls} call(s) replayed"
    ) in footer


def test_a_cli_runs_totals_equal_the_footer_that_run_printed(
    git_repo, fixture_task_path, capsys, monkeypatch
):
    """Acceptance: a run's totals equal the footer that run printed — read back
    both from the list (run.json) and from the summary (calls.jsonl)."""
    real = llm._extract_usage

    def priced(response):
        return real(response) | {"cost_usd": 0.0125}

    monkeypatch.setattr(llm, "_extract_usage", priced)
    monkeypatch.setattr(
        RunConfig,
        "build_client",
        lambda self, completion_fn=None: client_finding_nothing(model=self.model, seed=self.seed),
    )
    assert main(["check", "--task", fixture_task_path, "--base", git_repo["base"]]) == 0
    err = capsys.readouterr().err
    run_id = next(line.split()[1] for line in err.splitlines() if line.startswith("run "))

    runs = Runs()
    summary = runs.summary(run_id)
    (entry,) = runs.list_runs().runs
    t = summary.totals
    assert t.run_spend_usd > 0
    assert entry.run.totals == t
    printed = re.search(
        r"this run spent \$([\d.]+) on (\d+) live call\(s\); "
        r"the evidence cost \$([\d.]+) to record \((\d+) call\(s\) replayed",
        err,
    )
    assert printed is not None
    assert printed.groups() == (
        f"{t.run_spend_usd:.4f}",
        str(t.provider_calls),
        f"{t.evidence_cost_usd:.4f}",
        str(t.replayed_calls),
    )
    assert render_usage(RunUsage(stages=summary.by_label)) in err


def test_a_runs_stages_come_in_order_each_with_its_figures(runs):
    stages = runs.stages(_CHECK)
    assert [s.line.name for s in stages] == _FIXTURE_STEPS
    for view in stages:
        # The calls attributed by label agree with those the step counted as
        # they happened.
        assert view.usage.calls == view.line.calls, view.line.name
        assert view.usage.stage == view.line.name
    summary = runs.summary(_CHECK)
    assert sum(s.usage.calls for s in stages) == summary.totals.calls
    assert sum(s.usage.evidence_cost_usd for s in stages) == pytest.approx(
        summary.totals.evidence_cost_usd
    )
    by_name = {s.line.name: s for s in stages}
    assert by_name["defect enumeration"].usage.provider_calls == 1
    assert by_name["defect enumeration"].usage.replayed_calls == 1
    assert by_name["test discovery"].line.produced.noun == "tests"
    assert by_name["test discovery"].usage.calls == 0


def test_one_stage_returns_its_output_and_its_calls(runs):
    detail = runs.stage(_CHECK, "defect enumeration")
    assert detail.stage.line.name == "defect enumeration"
    assert isinstance(detail.output.parsed(), DefectEnumerationOutput)
    assert [c.stage for c in detail.calls] == ["defect enumeration"] * 2
    # Named by its output file's slug, too.
    assert runs.stage(_CHECK, "defect-enumeration") == detail
    # Every call label a step issues is gathered under it.
    executed = runs.stage(_CHECK, "execution tier")
    assert {c.stage for c in executed.calls} == {"mutation descriptor"}
    with pytest.raises(RunNotFound):
        runs.stage(_CHECK, "no such step")


def test_one_call_is_joined_to_its_recording(runs):
    calls = read_calls(_RUNS / _CHECK)
    assert next(c["key"] for c in calls if c["stage"] == "coverage classification") == _KEPT
    detail = runs.call(_CHECK, _KEPT)
    recorded = _RECORDING
    assert not detail.recording_missing
    assert detail.call.key == _KEPT and detail.call.step == "coverage classification"
    assert detail.recording.request == recorded["request"]
    assert detail.recording.response == recorded["response"]
    assert detail.recording.response_schema == recorded["request"]["response_schema"]
    assert detail.recording.controls_requested == {"temperature": 0.0, "seed": 0}
    assert detail.recording.controls_applied == recorded["controls_applied"]
    assert detail.recording.usage == recorded["usage"]
    assert detail.recording.stop_reason == "end_turn"
    # The run's view of the call's usage, which a replay changes, is kept apart.
    assert detail.call.usage["cost_usd"] > 0


def test_a_call_whose_recording_is_gone_is_returned_with_its_usage(runs):
    """Acceptance: marked as having no recording, not an error."""
    detail = runs.call(_CHECK, _DELETED)
    assert detail.recording_missing
    assert detail.recording is None
    assert detail.call.stage == "defect enumeration"
    assert detail.call.usage == {
        "completion_tokens": 1,
        "prompt_tokens": 1,
        "total_tokens": 2,
        "cost_usd": 0.0025,
    }
    assert detail.recording_path.endswith(f"{_DELETED}.json")


def test_a_call_the_run_did_not_make_is_not_found(runs):
    with pytest.raises(RunNotFound):
        runs.call(_CHECK, "0" * 64)


def test_everything_about_one_obligation(runs):
    view = runs.obligation(_CHECK, _TARGET)
    review = read_review(_RUNS / _CHECK)
    expected = next(o for o in review.obligation_map if o.id == _TARGET)

    assert view.obligation == expected
    assert view.obligation_from == "review.json"
    assert [c.id for c in view.claims] == [ref.id for ref in expected.claims]
    assert view.claims
    assert len(view.trace.defects) == 2
    assert view.trace.defect_set == next(
        s for s in review.defect_sets if s.obligation_id == _TARGET
    )
    assert view.coverage is not None and view.coverage.obligation_id == _TARGET
    assert expected.evidence_class is not None
    assert view.rating.evidence_class == str(expected.evidence_class)
    assert view.rating.enumerated_defects == expected.enumerated_defects
    recommended = [r for d in view.trace.defects for r in d.recommendations]
    assert recommended and all(r.obligation_id == _TARGET for r in recommended)

    steps = [group.stage for group in view.calls]
    for step in (
        "synthesis",
        "defect enumeration",
        "execution tier",
        "defect-to-test pair mapping",
        "coverage classification",
        "test recommendation",
    ):
        assert step in steps, step
    # Only calls about this obligation: the other obligation's own enumeration
    # call is not among them.
    enumeration = next(g for g in view.calls if g.stage == "defect enumeration")
    assert [c.key for c in enumeration.calls] == [_DELETED]


def test_an_obligation_the_run_never_held_is_not_found(runs):
    with pytest.raises(RunNotFound):
        runs.obligation(_CHECK, "no-such-obligation")


# --- older layouts and formats -----------------------------------------------


def test_an_older_run_directory_loads_with_the_later_parts_absent(runs):
    """Acceptance: no `stages.jsonl`, no outputs — absent, not a failure."""
    view = runs.run(_OLDER)
    assert view.stages is None
    parts = view.summary.parts
    assert parts.calls and not parts.stages and not parts.review
    assert parts.outputs == []
    assert view.summary.totals.calls == 3

    detail = runs.stage(_OLDER, "synthesis")
    assert detail.stage is None and detail.output is None
    assert [c.stage for c in detail.calls] == ["synthesis"]
    assert detail.calls[0].subjects is None and detail.calls[0].started_at is None

    first = runs.call(_OLDER, _OLDER_KEPT)
    assert first.call.stage == "unit classification" and first.call.subjects is None
    assert not first.recording_missing
    assert runs.call(_OLDER, detail.calls[0].key).recording_missing

    with pytest.raises(RunNotFound):
        runs.obligation(_OLDER, _TARGET)


def test_the_reader_branches_on_format_version(tmp_path, transcripts):
    root = tmp_path / "runs"
    shutil.copytree(_RUNS / _OLDER, root / _OLDER)
    path = root / _OLDER / RUN_FILE
    record = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps(record | {"format_version": 99}), encoding="utf-8")
    runs = Runs(root, transcripts=transcripts)

    (entry,) = runs.list_runs().runs
    assert not entry.format_supported
    with pytest.raises(RunFormatError):
        runs.summary(_OLDER)


@pytest.mark.parametrize("run_id", ["../runs", "..", "", "a/b", "/etc"])
def test_a_run_id_never_names_a_path_outside_the_root(runs, run_id):
    with pytest.raises(RunNotFound):
        runs.summary(run_id)


# --- the CLI -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("argv", "build"),
    [
        (["runs"], lambda r: r.list_runs()),
        (["runs", "--outcome", "failed"], lambda r: r.list_runs(outcome="failed")),
        (["run", _CHECK], lambda r: r.run(_CHECK)),
        (["run", _OLDER], lambda r: r.run(_OLDER)),
        (
            ["run", _CHECK, "--stage", "defect enumeration"],
            lambda r: r.stage(_CHECK, "defect enumeration"),
        ),
        (["run", _CHECK, "--call", _DELETED], lambda r: r.call(_CHECK, _DELETED)),
        (["run", _CHECK, "--obligation", _TARGET], lambda r: r.obligation(_CHECK, _TARGET)),
    ],
)
def test_each_commands_json_is_exactly_the_read_layer_structure(runs, capsys, argv, build):
    """Acceptance: `--json` prints the read layer's model, dumped, and nothing else."""
    args = build_parser().parse_args([*argv, "--json"])
    assert run_runs_command(args, runs) == 0
    out = capsys.readouterr().out
    assert out == build(runs).model_dump_json(indent=2) + "\n"
    # And it parses back into the same model.
    model = build(runs)
    assert type(model).model_validate_json(out) == model

    # The text form renders the same model without failing.
    args = build_parser().parse_args(argv)
    assert run_runs_command(args, runs) == 0
    assert capsys.readouterr().out.strip()


def test_the_commands_read_the_default_runs_root_through_main(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    shutil.copytree(_RUNS, tmp_path / DEFAULT_RUNS_ROOT)
    assert main(["runs", "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert [r["run"]["run_id"] for r in listed["runs"]] == [_CHECK, _OLDER]
    assert main(["run", "no-such-run"]) == 1
    assert "no run" in capsys.readouterr().err


def test_no_other_module_reads_run_directories():
    """`acceptance.runs` is the only reader of `.acceptance/runs/`: no other
    module spells the record's file names in code, takes the names of the
    files to read from `run_record`, or defines a reader of its own. Prose in a
    docstring may describe the files."""
    src = pathlib.Path(__file__).parent.parent / "src" / "acceptance"
    file_names = {"run.json", "calls.jsonl", "stages.jsonl"}
    file_constants = {"RUN_FILE", "CALLS_FILE", "STAGES_FILE", "DEFAULT_RUNS_ROOT"}
    readers = {"read_run", "read_calls", "read_stages", "read_stage_output", "render_footer"}
    offenders = []
    for path in src.rglob("*.py"):
        if path.name in {"runs.py", "run_record.py"}:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and node.value in file_names:
                offenders.append((path.name, node.value))
            elif isinstance(node, ast.ImportFrom) and node.module == "acceptance.run_record":
                offenders += [(path.name, a.name) for a in node.names if a.name in file_constants]
            elif isinstance(node, ast.FunctionDef) and node.name in readers:
                offenders.append((path.name, node.name))
    assert offenders == []


def test_the_record_model_still_loads_a_run_json_without_totals():
    record = json.loads((_RUNS / _OLDER / RUN_FILE).read_text(encoding="utf-8"))
    assert "totals" not in record
    assert RunRecord.model_validate(record).totals is None
