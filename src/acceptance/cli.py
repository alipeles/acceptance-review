"""`acceptance` CLI entrypoint.

`check --task --base --head` runs the M0.6 walking-skeleton pipeline: ingest
task + revisions → write an empty but well-formed Review → render the §16
report. Its sections render present-and-empty until the capabilities that
fill them (M1-M7) are assembled into the pipeline.

`decompose` and `diff` are standalone dogfooding entry points for those
capabilities as they land — `decompose` runs the real M1.2/M1.3 obligation
decomposition against a task file (live model call); `diff` runs the real
M2.1 change-set extraction against two revisions. Neither is wired into
`check` yet; that assembly happens later (M7).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import textwrap
from pathlib import Path

from pydantic import Field

from acceptance.change.diff import extract_change_set, extract_working_tree_change_set
from acceptance.config import (
    DEFAULT_EMBEDDING_MODEL,
    DEFAULT_LINK_DISTANCE_THRESHOLD,
    DEFAULT_MODEL,
    DEFAULT_SEED,
    DEFAULT_STOP_AFTER_KILLS,
    DEFAULT_TESTS_PER_BATCH,
    RunConfig,
)
from acceptance.coverage.classify import ImplementationCoverage, classify_coverage
from acceptance.coverage.disposition import DispositionedChange, classify_dispositions
from acceptance.coverage.open_questions import (
    apply_open_question_resolutions,
    resolve_open_questions,
)
from acceptance.coverage.unrequested import detect_unrequested_changes
from acceptance.execution.sandbox import WORKER_VAR, SandboxConfig, passed_environment_names
from acceptance.execution.user_command import (
    RISK_NOTICE,
    TestCommandError,
    load_test_command,
    sandbox_config,
    save_test_command,
)
from acceptance.llm import LLMError, Mode, ModelClient
from acceptance.model_base import PersistableModel
from acceptance.mutation.settings import ExecutionSettings
from acceptance.pipeline import parsed_block_count, run_review
from acceptance.recommendation import lookup as lookup_recommendation
from acceptance.recommendation import render as render_recommendation
from acceptance.report import render_report
from acceptance.requirement.claims import build_claims
from acceptance.requirement.ledger import LedgerEntry, LedgerStore, MergeDecision, new_run_id
from acceptance.requirement.linking import link_synthesized_obligations
from acceptance.requirement.obligations import (
    Decomposition,
    Obligation,
)
from acceptance.requirement.synthesis import synthesize
from acceptance.requirement.task_file import parse_task_file
from acceptance.rerun import find_prior_review, task_digest
from acceptance.review_state import ChangeSet, ClaimSet, OpenQuestion, Review, UncitedClaim
from acceptance.review_store import ReviewStore
from acceptance.run_record import (
    DECOMPOSE_RESULT_FILE,
    REVIEW_FILE,
    RunRecord,
    RunRecorder,
    RunStore,
    record_run,
)
from acceptance.runs import RunFormatError, RunNotFound, Runs, render_footer
from acceptance.runs_text import (
    render_call,
    render_obligation,
    render_run,
    render_run_list,
    render_stage,
)
from acceptance.serialization import canonical_json
from acceptance.stage_outputs import (
    DiffResolutionOutput,
    InputReadingOutput,
    LinkingOutput,
    PriorRunLookupOutput,
    ResultStorageOutput,
    SynthesisOutput,
)
from acceptance.supplied_ids import UnusableAnswerLog


class CliError(Exception):
    """A user-facing CLI failure (bad input), not a bug."""


def load_env_file(directory: Path) -> None:
    """Load `directory/.env` into the environment, if it exists (#398).

    The working directory's, because that is the project being reviewed and the
    one whose keys the user means. Before this the tool had no loading of its
    own and relied on LiteLLM's import-time search, which starts from LiteLLM's
    install location: it found this repo's `.env` from a checkout and nothing at
    all from an installed tool run in another project.

    `override=False`: a variable already set in the environment wins, so a key
    exported for one run is not replaced by the file's.
    """
    from dotenv import load_dotenv

    load_dotenv(directory / ".env", override=False)


def warn_missing_keys(client: ModelClient) -> None:
    """Name each key a live call would need and cannot find, before any call.

    A warning, not a stop: a run whose requests are all recorded needs no key.
    One that does reach a live call stops there, naming the same variable.
    """
    for model, names in client.missing_keys_by_model().items():
        for name in names:
            print(
                f"acceptance: warning: {name} is not set, and {model} needs it; "
                "the run will stop at the first call to it that is not already recorded",
                file=sys.stderr,
            )


def _resolve_revision(revision: str, repo: Path | None = None) -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--verify", f"{revision}^{{commit}}"],
            capture_output=True,
            text=True,
            check=True,
            cwd=repo,
        )
    except FileNotFoundError as exc:
        raise CliError("git executable not found") from exc
    except subprocess.CalledProcessError as exc:
        raise CliError(f"revision not found: {revision!r}") from exc
    return result.stdout.strip()


def _read_task(task_path: str, repo: Path | None = None) -> str:
    path = Path(task_path)
    if repo is not None and not path.is_absolute():
        path = repo / path
    if not path.is_file():
        raise CliError(f"task file not found: {task_path!r}")
    return path.read_text()


def _read_declaration(declaration: str | None, repo: Path | None = None) -> str | None:
    """The optional §7.4 builder declaration's text, or None when not supplied.
    Optional by default in local mode (§7.4) — its absence is recorded as a
    minor finding by the pipeline, never an error."""
    if declaration is None:
        return None
    return _read_task(declaration, repo=repo)


def _task_ignore_pattern(task_path: str, repo: Path) -> str | None:
    """The `--task` file's path relative to `repo`, as a root-anchored
    gitignore pattern, if the file lives inside the repo — `None` otherwise
    (e.g. the benchmark runner's temp task files, which live outside any
    reviewed repo and can never appear in its diff regardless).

    The task is the specification being reviewed against, not part of the
    reviewed deliverable, so it must never appear in its own diff — not as
    a coverage claim, and never as an "unrequested change" (it always
    changes; that would be absurd to flag)."""
    resolved = Path(task_path)
    if not resolved.is_absolute():
        resolved = Path.cwd() / resolved
    try:
        relative = resolved.resolve().relative_to(repo.resolve())
    except ValueError:
        return None
    return "/" + relative.as_posix()


def run_check(
    task: str,
    base: str,
    head: str | None,
    config: RunConfig,
    store: ReviewStore,
    repo: Path | None = None,
    declaration: str | None = None,
    client: ModelClient | None = None,
    since: str | None = None,
    continue_from: str | None = None,
    ledger: LedgerStore | None = None,
    run_id: str | None = None,
    execution: ExecutionSettings | None = None,
    runs: RunStore | None = None,
) -> Review:
    """Walking-skeleton pipeline: ingest → build empty Review → persist.

    `repo` is the git working tree to run against; it defaults to the current
    directory (the CLI's own §16 invocation has no --repo flag and always
    means "here"). The benchmark runner (M-B0.2) passes each case's own repo
    explicitly instead, since it processes many cases without changing the
    process's working directory.

    Since M7.4 this runs the full shared pipeline (`pipeline.run_review`) —
    the same one the benchmark scores — so the §16 report shows real
    obligation coverage, test evidence with tiers, unrequested changes, and
    the computed verdict. `head=None` reviews the working tree (§5.1), so a
    check can run before a commit exists.

    With `runs`, the run writes its record there as it goes (#452): what was
    run, each model call as it completes, and how it ended, failure included.
    Without it nothing is written, which is what the benchmark wants.
    """
    # A `check` decomposes too, so it mints a run id and records what it derived
    # on the same terms `decompose` does — otherwise the two entry points would
    # disagree about what a run is, and only one of them could be continued.
    run_id = run_id or new_run_id()
    client = client if client is not None else config.build_client()
    record = RunRecord(
        run_id=run_id,
        command="check",
        arguments={
            "task": task,
            "base": base,
            "head": head,
            "declaration": declaration,
            "since": since,
            "continue_from": continue_from,
        },
        task_path=task,
        mode=config.mode.value,
        run_config=config.model_dump(mode="json"),
        continues=continue_from,
    )
    with record_run(runs, client, record) as recorder:
        review = _check(
            recorder,
            run_id,
            task,
            base,
            head,
            config,
            store,
            repo,
            declaration,
            client,
            since,
            continue_from,
            ledger,
            execution,
        )
        verdict = review.completion.verdict.value if review.completion is not None else None
        recorder.succeed({"verdict": verdict})
    return review


def _check(
    recorder: RunRecorder,
    run_id: str,
    task: str,
    base: str,
    head: str | None,
    config: RunConfig,
    store: ReviewStore,
    repo: Path | None,
    declaration: str | None,
    client: ModelClient,
    since: str | None,
    continue_from: str | None,
    ledger: LedgerStore | None,
    execution: ExecutionSettings | None,
) -> Review:
    """`run_check`'s work, inside the run record `run_check` opened.

    Each step runs inside `recorder.stages.stage(...)` (#453); `run_review`'s
    steps run inside the same log, between this function's.
    """
    log = recorder.stages
    repo_path = repo if repo is not None else Path(".")
    with log.stage("input reading") as step:
        task_text = _read_task(task, repo=repo)
        recorder.note(task_digest=task_digest(task_text))
        declaration_text = _read_declaration(declaration, repo=repo)
        step.produced(1 if declaration_text is None else 2)
        step.output(InputReadingOutput(task_text=task_text, declaration_text=declaration_text))

    with log.stage("diff resolution") as step:
        base_sha = _resolve_revision(base, repo=repo)
        recorder.note(base=base_sha)

        # The task file is the specification, not part of the reviewed
        # deliverable — it must never appear in its own diff (same rule as
        # run_classify).
        task_ignore = _task_ignore_pattern(task, repo_path)
        extra_patterns = [task_ignore] if task_ignore else []

        if head is None:
            change_set = extract_working_tree_change_set(
                repo_path, base_sha, extra_ignore_patterns=extra_patterns
            )
            reviewed_revision = "<working-tree>"
        else:
            reviewed_revision = _resolve_revision(head, repo=repo)
            change_set = extract_change_set(
                repo_path, base_sha, reviewed_revision, extra_ignore_patterns=extra_patterns
            )
        recorder.note(head=reviewed_revision)
        step.produced(len(change_set.files))
        step.output(
            DiffResolutionOutput(
                base_revision=base_sha,
                reviewed_revision=reviewed_revision,
                change_set=change_set,
            )
        )

    with log.stage("prior run lookup") as step:
        # M7.5: build on the nearest prior review of an ancestor of this head, so
        # the revision cycle (§13.5 #9) re-derives only what the new work could
        # affect. `since` names one explicitly; otherwise git ancestry finds it.
        if since is not None:
            prior = store.read(_resolve_revision(since, repo=repo))
            if prior is None:
                raise CliError(f"no stored review for --since revision: {since!r}")
        else:
            # A working-tree review has no revision git can resolve, so ancestry
            # is measured against HEAD, which it descends from (§5.1).
            anchor = None if head is not None else _resolve_revision("HEAD", repo=repo)
            prior = find_prior_review(
                store, reviewed_revision, repo_path, task_text, ancestry_ref=anchor
            )
        ledger_prior = ledger.read_if_present(continue_from) if ledger is not None else None
        found = (prior is not None) + (ledger_prior is not None)
        if not found:
            step.skipped("no prior review and no continued run were found")
        step.produced(found)
        step.output(
            PriorRunLookupOutput(
                prior_review_revision=prior.reviewed_revision if prior is not None else None,
                continued_run_id=ledger_prior.run_id if ledger_prior is not None else None,
            )
        )

    sink: list = []

    review = run_review(
        task_text=task_text,
        change_set=change_set,
        repo=repo_path,
        client=client,
        reviewed_revision=reviewed_revision,
        declaration_text=declaration_text,
        policy=config.scope_expansion_policy,
        tests_per_batch=config.tests_per_batch,
        stop_after_kills=config.stop_after_kills,
        link_pair_batch_size=config.link_pair_batch_size,
        link_distance_threshold=config.link_distance_threshold,
        task_identifier=task,
        prior=prior,
        ledger_prior=ledger_prior,
        ledger_sink=sink,
        execution=execution,
        stages=log,
    )
    with log.stage("result storage") as step:
        review_path = store.write(review)
        # The same text the store wrote, so the run's copy is the stored review
        # byte for byte. The store keeps one per revision and a rerun overwrites
        # it; this copy is kept per run (#455).
        recorder.save(REVIEW_FILE, ReviewStore.serialize(review))
        written = 1
        ledger_run_id = None
        if ledger is not None and sink:
            merge_decisions, defect_sets, pair_verdicts = sink[0]
            # No per-requirement derivations since #449: synthesis is not carried
            # (#443 rebuilds carry over claims). What carries is keyed on content.
            ledger.write(
                LedgerEntry(
                    run_id=run_id,
                    parent_run_id=continue_from,
                    task_digest=task_digest(task_text),
                    merge_decisions=list(merge_decisions),
                    defect_sets=list(defect_sets),
                    pair_verdicts=list(pair_verdicts),
                )
            )
            written += 1
            ledger_run_id = run_id
        step.produced(written)
        step.output(ResultStorageOutput(review_path=str(review_path), ledger_run_id=ledger_run_id))
    return review


# The artifact M7.3 used to write. Nothing writes it now (M7.3.r1) — a run only
# clears one left behind by an older version.
_LEGACY_INSTRUCTION_PATH = Path(".acceptance") / "next-instruction.md"


def remove_legacy_instruction_file(repo: Path) -> Path | None:
    """Delete a `next-instruction.md` left by an older version; return its path.

    Migration, run once per repo in effect: nothing recreates the file, so the
    second run finds nothing. Deleting rather than leaving it is the point of the
    task — the file is stale by construction, and a stale file that still asserts
    gaps while the report says none contradicts the review. Both cannot be true
    and only the report is entitled to speak.

    Safe to delete without asking: it sits in `.acceptance/`, which the tool owns
    and gitignores, and it was never authored by the user. The caller reports the
    removal so it is visible rather than silent.
    """
    path = repo / _LEGACY_INSTRUCTION_PATH
    if not path.is_file():
        return None
    path.unlink()
    return _LEGACY_INSTRUCTION_PATH


class DecomposeResult(PersistableModel):
    """What `decompose` produces since #449: claims, synthesis, then linking.

    `obligations` is the set `check` reviews, after linking. `synthesized` is
    synthesis's answer before linking, kept so a merge is visible.
    """

    claim_set: ClaimSet
    synthesized: list[Obligation] = Field(default_factory=list)
    obligations: list[Obligation] = Field(default_factory=list)
    uncited_claims: list[UncitedClaim] = Field(default_factory=list)
    merge_decisions: list[MergeDecision] = Field(default_factory=list)


def run_decompose(
    task: str,
    config: RunConfig,
    continue_from: str | None = None,
    ledger: LedgerStore | None = None,
    client: ModelClient | None = None,
    runs: RunStore | None = None,
    run_id: str | None = None,
) -> tuple[DecomposeResult, UnusableAnswerLog, str]:
    """Parse a task file and build its obligations: claims, synthesis, linking.

    The same three steps `check` takes (#449), so the breakdown a reader
    confirms is the set every later stage judges.

    Returns this run's identifier alongside the result. Every run mints one and
    records its merge decisions, so a later run can name it with `--continue`.
    Since #449 that carries merge decisions only, keyed on obligation content;
    the obligation set itself is re-synthesized every run until #443. Naming an
    unknown run is not an error: carry defaults to fresh.

    With `runs`, the run writes its record there as it goes, as `run_check`'s
    does (#452). `run_id` is accepted so the caller can find that record when
    the run fails and returns nothing.
    """
    run_id = run_id or new_run_id()
    # Accepted rather than always built here so the caller can read back what the
    # run cost — `main` prints the per-stage footer off this run's record (#264).
    client = client if client is not None else config.build_client()
    record = RunRecord(
        run_id=run_id,
        command="decompose",
        arguments={"task": task, "continue_from": continue_from},
        task_path=task,
        mode=config.mode.value,
        run_config=config.model_dump(mode="json"),
        continues=continue_from,
    )
    with record_run(runs, client, record) as recorder:
        result, unusable = _decompose(recorder, run_id, task, config, continue_from, ledger, client)
        recorder.succeed({"obligation_count": len(result.obligations)})
    return result, unusable, run_id


def _decompose(
    recorder: RunRecorder,
    run_id: str,
    task: str,
    config: RunConfig,
    continue_from: str | None,
    ledger: LedgerStore | None,
    client: ModelClient,
) -> tuple[DecomposeResult, UnusableAnswerLog]:
    """`run_decompose`'s work, inside the run record `run_decompose` opened.

    Each step runs inside `recorder.stages.stage(...)` (#453), named as the
    same step is in `check`.
    """
    log = recorder.stages
    with log.stage("input reading") as step:
        text = _read_task(task)
        recorder.note(task_digest=task_digest(text))
        step.produced(1)
        step.output(InputReadingOutput(task_text=text))
    store = ledger if ledger is not None else LedgerStore()
    with log.stage("prior run lookup") as step:
        # Named by `--continue`; nothing this run read decides it.
        step.reading()
        prior = store.read_if_present(continue_from)
        if prior is None:
            step.skipped("no continued run was found")
        step.produced(0 if prior is None else 1)
        step.output(
            PriorRunLookupOutput(continued_run_id=prior.run_id if prior is not None else None)
        )
    with log.stage("task file parsing") as step:
        parsed = parse_task_file(text)
        step.produced(parsed_block_count(parsed))
        step.output(parsed)
    # The log is created HERE and rendered below. Linking can reject a whole
    # group of obligations as self-contradictory, and that rejection is the
    # difference between "nothing looked like a duplicate" and "the answers
    # could not be reconciled, so nothing was merged" (#144).
    unusable = UnusableAnswerLog()
    with log.stage("unit classification") as step:
        claim_set = build_claims(parsed, client, unusable)
        step.given(len(claim_set.units))
        step.produced(len(claim_set.claims))
        step.output(claim_set)
    with log.stage("synthesis") as step:
        step.given(len(claim_set.claims))
        synthesis = synthesize(claim_set, client, unusable)
        step.produced(len(synthesis.obligations))
        step.output(SynthesisOutput(obligations=synthesis.obligations, uncited=synthesis.uncited))
    with log.stage("obligation linking") as step:
        step.given(len(synthesis.obligations))
        linked = link_synthesized_obligations(
            synthesis.obligations,
            client,
            unusable,
            pair_batch_size=config.link_pair_batch_size,
            distance_threshold=config.link_distance_threshold,
            prior=prior,
        )
        step.produced(len(linked.obligations))
        step.output(
            LinkingOutput(obligations=linked.obligations, merge_decisions=linked.merge_decisions)
        )
    result = DecomposeResult(
        claim_set=claim_set,
        synthesized=synthesis.obligations,
        obligations=linked.obligations,
        uncited_claims=synthesis.uncited,
        merge_decisions=linked.merge_decisions,
    )
    with log.stage("result storage") as step:
        step.reading("input reading", "unit classification", "synthesis", "obligation linking")
        store.write(
            LedgerEntry(
                run_id=run_id,
                parent_run_id=continue_from,
                task_digest=task_digest(text),
                merge_decisions=list(linked.merge_decisions),
            )
        )
        # Kept per run, as `check` keeps its review (#455).
        recorder.save(DECOMPOSE_RESULT_FILE, canonical_json(result.to_dict()) + "\n")
        step.produced(1)
        step.output(ResultStorageOutput(ledger_run_id=run_id))
    return result, unusable


def _report_usage(runs: RunStore, run_id: str) -> None:
    """Print what the run cost, by stage, on STDERR, from the run's record.

    Rendered from `calls.jsonl` rather than from the client, so the footer and
    the record cannot disagree (#452).

    stderr for the same reason the run id is on stderr: two runs over the same
    input must produce byte-identical STDOUT, and cost is not reproducible — a
    replayed run spends nothing where the run that recorded it spent money. The
    §16 report and the persisted review never see this (#264).
    """
    print(render_footer(runs.path_for(run_id)), file=sys.stderr)


def _report_failed_run(runs: RunStore, run_id: str) -> None:
    """On stderr after a failure: which run failed, and what it spent before it did.

    A failed run used to print no usage at all, though the calls it completed
    before failing cost the same as a successful run's (#452).
    """
    if not runs.path_for(run_id).is_dir():
        return
    print(f"run {run_id} (failed; its record is in {runs.path_for(run_id)})", file=sys.stderr)
    _report_usage(runs, run_id)


def _report_run(run_id: str, continued_from: str | None, result: DecomposeResult) -> None:
    """What this run was, on stderr: its id and what it merged."""
    print(f"run {run_id}", file=sys.stderr)
    if continued_from:
        print(f"  continuing {continued_from}", file=sys.stderr)
    print(
        f"  obligations: {len(result.synthesized)} synthesized, "
        f"{len(result.obligations)} after linking",
        file=sys.stderr,
    )
    print(f"  continue this run with: --continue {run_id}", file=sys.stderr)


_WIDTH = 88


def render_synthesis(result: DecomposeResult) -> str:
    """The obligation set `check` reviews, each with the claims it cites (#449).

    Then the claims no obligation cites: those synthesis gave a reason for, with
    the reason, and those it did not, which bound a `check` verdict. Every claim
    appears somewhere on this page, so a reader can answer *did my mandate
    survive?* without reconciling it against the task file by hand (#202).
    """
    claim_set = result.claim_set
    by_id = {claim.id: claim for claim in claim_set.claims}
    background = sum(1 for unit in claim_set.units if not unit.feeds)
    merged = len(result.synthesized) - len(result.obligations)
    lines = [
        (
            f"Obligations: {len(result.obligations)} from {len(claim_set.claims)} claim(s)"
            + (f" ({merged} merged as duplicates)" if merged else "")
            + f"; {background} unit(s) set aside as background"
        ),
        "",
    ]
    for obligation in result.obligations:
        lines.append(f"  {obligation.id}  {_obligation_bracket(obligation)}")
        lines.extend(_wrap(obligation.description, indent="     ", hang="     "))
        lines.extend(
            _wrap(f"look for: {obligation.observable_behavior}", indent="     ", hang="     ")
        )
        for reference in obligation.claims:
            claim = by_id.get(reference.id)
            if claim is not None:
                lines.extend(
                    _wrap(
                        f"{claim.id} (line {claim.line}): {_flatten(claim.text)}",
                        indent="     < ",
                        hang="       ",
                    )
                )
        lines.append("")
    if not result.obligations:
        lines.extend(["  (none)", ""])

    cited = {ref.id for o in result.obligations for ref in o.claims}
    reasons = {entry.claim_id: entry.reason for entry in result.uncited_claims}
    declined = [c for c in claim_set.claims if c.id not in cited and c.id in reasons]
    silent = [c for c in claim_set.claims if c.id not in cited and c.id not in reasons]
    if declined:
        lines.append("Claims no obligation cites, with a reason:")
        for claim in declined:
            lines.extend(
                _wrap(
                    f"{claim.id} (line {claim.line}): {_flatten(claim.text)}",
                    indent="  - ",
                    hang="    ",
                )
            )
            lines.extend(_wrap(f"reason: {reasons[claim.id]}", indent="    ", hang="    "))
        lines.append("")
    if silent:
        lines.append("!! Claims no obligation cites, with no reason (these bound a review):")
        for claim in silent:
            lines.extend(
                _wrap(
                    f"{claim.id} (line {claim.line}): {_flatten(claim.text)}",
                    indent="  - ",
                    hang="    ",
                )
            )
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_decomposition(result: Decomposition) -> str:
    """Render the decomposition requirement-major — as the mapping it is.

    Organised by requirement rather than by obligation because that is the
    question a reader has at Gate 1: *did my mandate survive?* An
    obligation-major list answers "what did the tool produce", which a reader can
    only turn into the first question by reconciling it against the task file by
    hand — which is exactly the manual step #202 exists to remove.

    Every requirement appears, including the ones that produced nothing.

    The per-requirement path's renderer. Nothing in the CLI calls it since #449
    (`render_synthesis` replaced it); removed with that path.
    """
    requirement_map = result.requirement_map
    obligations = {o.id: o for o in result.obligations}
    questions = {q.id: q for q in result.open_questions}

    total = len(requirement_map.requirements)
    if not total:
        return _render_flat(result)

    lines = [_summary(requirement_map, total), ""]

    for requirement in requirement_map.requirements:
        entry = requirement_map.disposition_for(requirement.id)
        lines.extend(
            _requirement_block(requirement, entry, obligations, questions, requirement_map)
        )
        lines.append("")

    lines.extend(_orphan_obligations(result, requirement_map))
    lines.extend(_unraised_questions(result, requirement_map))
    lines.extend(_unread_source(requirement_map))
    return "\n".join(lines).rstrip() + "\n"


def _unread_source(requirement_map) -> list[str]:
    """Task-file text that became no requirement, so the model never saw it.

    Loud, because this is the one failure on this page the reader cannot fix by
    arguing with the tool: text that was never parsed produced no obligation, no
    disposition, and no question, and nothing else in the output would hint that
    it exists. It is also the reader's own fix — usually a section the format
    does not recognise.
    """
    unread = requirement_map.unread_source
    if not unread:
        return []
    lines = [
        f"!! NOT READ AS ANY REQUIREMENT: {len(unread)} block(s) of the task file",
        "   These were parsed but matched no §7.1 section, so the decomposer",
        "   never saw them. Move them under a recognised heading if they state",
        "   a requirement.",
    ]
    for span in unread:
        lines.extend(_wrap(_flatten(span.text), indent="     - ", hang="       "))
    lines.append("")
    return lines


def _summary(requirement_map, total: int) -> str:
    """The header counts, with the three ways of yielding no obligation kept
    apart.

    A single "yielding none" figure reads as a defect count, and only one of its
    three components is one. A requirement the decomposer deliberately declined
    with a reason (a bare section marker) and one it raised a question about are
    both correct outcomes; a requirement it never accounted for is the recall
    failure this whole stage exists to surface. Collapsing them would put the
    defect back behind a number that looks the same either way — a smaller
    version of the flat list's own problem.

    There is no "unaccounted for" count. It used to be printed even when zero,
    as the assurance a reader wants — but the assurance is now structural: a
    response that leaves a requirement unaccounted for does not parse, so a
    rendered map cannot contain one (M1.2.r2). A line reporting zero every time
    is noise that reads as a check being performed.
    """
    declined = questioned = 0
    for entry in requirement_map.dispositions:
        if entry.obligation_ids:
            continue
        if entry.open_question_ids:
            questioned += 1
        else:
            declined += 1

    parts = [f"Requirements: {total}", f"with obligations: {total - declined - questioned}"]
    if questioned:
        parts.append(f"raised a question: {questioned}")
    if declined:
        parts.append(f"deliberately none: {declined}")
    return "   ".join(parts)


def _requirement_block(
    requirement, entry, obligations: dict, questions: dict, requirement_map
) -> list[str]:
    """One requirement and everything it produced."""
    lines = _wrap(f"[{requirement.id}] {_flatten(requirement.text)}", indent="", hang="    ")

    if entry is None:  # defensive: the map always disposes every requirement
        lines.append("    (no disposition recorded)")
        return lines

    for obligation_id in entry.obligation_ids:
        obligation = obligations.get(obligation_id)
        if obligation is None:
            lines.append(f"    -> {obligation_id}  (obligation not found)")
            continue
        # Naming the other requirements an obligation serves is what makes the
        # relation legible as many-to-many rather than looking like the same
        # obligation duplicated under several headings (DR-202 decision 2).
        shared = [
            other
            for other in requirement_map.requirements_for_obligation(obligation_id)
            if other != requirement.id
        ]
        also = f"   (also serves {', '.join(shared)})" if shared else ""
        lines.append(f"    -> {obligation_id}  {_obligation_bracket(obligation)}{also}")
        lines.extend(_wrap(obligation.description, indent="       ", hang="       "))
        lines.extend(_required_evidence_reason(obligation, indent="       "))

    for question_id in entry.open_question_ids:
        question = questions.get(question_id)
        text = question.question if question is not None else question_id
        lines.append(f"    ?  {question_id}")
        lines.extend(_wrap(text, indent="       ", hang="       "))

    if not entry.obligation_ids and not entry.open_question_ids:
        # A deliberate decline is a correct outcome and reads as one. The
        # failure case it used to be distinguished from no longer reaches here.
        lines.append("    -- no obligation, deliberately")
        if entry.reason:
            lines.extend(_wrap(entry.reason, indent="       ", hang="       "))

    return lines


def _obligation_bracket(obligation) -> str:
    """`[type/derivation, required_evidence]`, plus a mark for a scope exclusion.

    Which kinds of evidence an obligation requires is a decomposition-time
    judgement (#266), and a wrong "no test is owed here" is a false green no
    later stage questions — so Gate 1 is where a reader has to see it (#276).
    `satisfied_by_absence` is independent of it and marked separately.
    """
    # A synthesized obligation the claims plainly entail is still `stated` (#437,
    # design §5 step 3), so it is marked "entailed", never "inferred".
    if obligation.explicit:
        flag = "explicit"
    else:
        flag = "entailed" if obligation.type.synthesized else "inferred"
    parts = [f"{obligation.type.value}/{flag}", obligation.required_evidence.value]
    if obligation.satisfied_by_absence:
        parts.append("satisfied by absence")
    return f"[{', '.join(parts)}]"


def _required_evidence_reason(obligation, indent: str) -> list[str]:
    """The stated reason for narrowing from `code_and_tests` — the one sentence a
    reader who thinks the other kind of evidence IS owed can argue with."""
    reason = obligation.required_evidence_reason.strip()
    if not reason:
        return []
    return _wrap(f"why {obligation.required_evidence.value}: {reason}", indent=indent, hang=indent)


def _orphan_obligations(result: Decomposition, requirement_map) -> list[str]:
    """Obligations no requirement claims.

    Rendered rather than dropped: an obligation traceable to no requirement is
    either an invention or a mapping failure, and both are findings. Silently
    omitting it would reintroduce, on the other axis, the exact invisibility
    this command was restructured to remove.
    """
    orphans = [
        o for o in result.obligations if not requirement_map.requirements_for_obligation(o.id)
    ]
    if not orphans:
        return []
    lines = ["Obligations mapped to no requirement:"]
    for obligation in orphans:
        lines.append(f"  ! {obligation.id}  {_obligation_bracket(obligation)}")
        lines.extend(_wrap(obligation.description, indent="     ", hang="     "))
        lines.extend(_required_evidence_reason(obligation, indent="     "))
    lines.append("")
    return lines


def _unraised_questions(result: Decomposition, requirement_map) -> list[str]:
    """Open questions no requirement's disposition accounts for."""
    claimed = {qid for entry in requirement_map.dispositions for qid in entry.open_question_ids}
    loose = [q for q in result.open_questions if q.id not in claimed]
    if not loose:
        return []
    lines = ["Open questions not tied to a requirement:"]
    for question in loose:
        lines.append(f"  ? {question.id}")
        lines.extend(_wrap(question.question, indent="     ", hang="     "))
    lines.append("")
    return lines


def _render_flat(result: Decomposition) -> str:
    """Fallback for a task file with no parseable §7.1 requirements — there is
    no mapping to show, so the obligations are all there is to say."""
    lines = ["Obligations:"]
    if result.obligations:
        for o in result.obligations:
            lines.append(f"  {_obligation_bracket(o)} {o.id}: {o.description}")
            lines.extend(_required_evidence_reason(o, indent="    "))
    else:
        lines.append("  (none)")
    lines.append("")
    lines.append("Open questions:")
    if result.open_questions:
        for q in result.open_questions:
            lines.append(f"  ? {q.id}: {q.question}")
    else:
        lines.append("  (none)")
    return "\n".join(lines)


def _flatten(text: str) -> str:
    """Collapse a requirement's own line breaks and list marker.

    `task_file.py`'s span fallback keeps a wrapped bullet verbatim, marker and
    all, because a citation's offsets must satisfy `source[start:end] ==
    span.text`. That is right for the data and wrong for a heading line, so the
    flattening happens here, at the point of display.
    """
    collapsed = " ".join(text.split())
    return collapsed.removeprefix("- ")


def _wrap(text: str, indent: str, hang: str) -> list[str]:
    wrapped = textwrap.wrap(text, width=_WIDTH, initial_indent=indent, subsequent_indent=hang)
    return wrapped or [indent + text]


def run_diff(repo: str, base: str, head: str | None) -> ChangeSet:
    """Extract the structural change set (M2.1), or against the working tree
    when `head` is omitted (M2.3, §5.1 — works before a PR/commit exists)."""
    repo_path = Path(repo)
    base_sha = _resolve_revision(base, repo=repo_path)
    if head is None:
        return extract_working_tree_change_set(repo_path, base_sha)
    head_sha = _resolve_revision(head, repo=repo_path)
    return extract_change_set(repo_path, base_sha, head_sha)


def render_change_set(change_set: ChangeSet) -> str:
    lines = [
        f"Base: {change_set.base_revision}  Head: {change_set.head_revision}",
        f"Files changed ({len(change_set.files)}):",
    ]
    if not change_set.files:
        lines.append("  (none)")
    for f in change_set.files:
        origin = f" (from {f.old_path})" if f.old_path else ""
        hunk_count = len(f.hunks)
        lines.append(
            f"  [{f.category}/{f.status}] {f.path}{origin}  "
            f"({hunk_count} hunk{'' if hunk_count == 1 else 's'})"
        )
    if change_set.ignored_paths:
        lines.append(f"Ignored by .acceptance/ignore ({len(change_set.ignored_paths)}):")
        for path in change_set.ignored_paths:
            lines.append(f"  {path}")
    return "\n".join(lines)


def run_classify(
    task: str, base: str, head: str | None, config: RunConfig, repo: str = "."
) -> tuple[
    list[Obligation], list[OpenQuestion], list[ImplementationCoverage], list[DispositionedChange]
]:
    """Decompose a task, extract its change set, classify each obligation against
    the diff, flag unrequested changes and classify their dispositions — a live
    end-to-end dogfood of M1 + M2 + M3.1 + M3.2 + M3.5.3.

    Obligations come from claims, synthesis and linking, as in `check` (#449).
    Open questions about the mandate are carried through so a reviewer sees them
    here too (#113); none are raised until #439."""
    repo_path = Path(repo)
    parsed = parse_task_file(_read_task(task))
    client = config.build_client()
    synthesis = synthesize(build_claims(parsed, client), client)
    obligations = link_synthesized_obligations(
        synthesis.obligations,
        client,
        pair_batch_size=config.link_pair_batch_size,
        distance_threshold=config.link_distance_threshold,
    ).obligations
    mandate_questions: list[OpenQuestion] = []

    task_ignore = _task_ignore_pattern(task, repo_path)
    extra_patterns = [task_ignore] if task_ignore else []

    base_sha = _resolve_revision(base, repo=repo_path)
    if head is None:
        change_set = extract_working_tree_change_set(
            repo_path, base_sha, extra_ignore_patterns=extra_patterns
        )
    else:
        head_sha = _resolve_revision(head, repo=repo_path)
        change_set = extract_change_set(
            repo_path, base_sha, head_sha, extra_ignore_patterns=extra_patterns
        )

    coverages = classify_coverage(obligations, change_set, config.build_client())
    unrequested = detect_unrequested_changes(obligations, change_set, config.build_client())
    dispositioned = classify_dispositions(
        unrequested,
        obligations,
        coverages,
        change_set,
        config.scope_expansion_policy,
        config.build_client(),
    )
    resolutions = resolve_open_questions(mandate_questions, change_set, config.build_client())
    open_questions = apply_open_question_resolutions(mandate_questions, resolutions)
    return obligations, open_questions, coverages, dispositioned


def render_classify(
    obligations: list[Obligation],
    open_questions: list[OpenQuestion],
    coverages: list[ImplementationCoverage],
    dispositioned: list[DispositionedChange],
) -> str:
    descriptions = {o.id: o.description for o in obligations}
    lines = ["Open questions:"]
    if open_questions:
        for q in open_questions:
            if q.resolved:
                lines.append(f"  [resolved] {q.id}: {q.question}")
                lines.append(f"      answer: {q.resolution_rationale}")
                refs = ", ".join(link.ref for link in q.resolution_refs)
                if refs:
                    lines.append(f"      -> {refs}")
            else:
                lines.append(f"  [open] {q.id}: {q.question}")
                if q.resolution_rationale:
                    lines.append(f"      {q.resolution_rationale}")
    else:
        lines.append("  (none)")
    lines.append("")
    lines.append("Implementation coverage (code only — not test evidence):")
    if not coverages:
        lines.append("  (none)")
    for cov in coverages:
        refs = ", ".join(f"{r.file}" for r in cov.diff_refs) or "no corresponding change"
        lines.append(
            f"  [{cov.status.value}] {cov.obligation_id}: {descriptions.get(cov.obligation_id, '')}"
        )
        lines.append(f"      -> {refs}")
    lines.append("")
    lines.append("Unrequested changes (no obligation calls for these — your call):")
    if not dispositioned:
        lines.append("  (none)")
    for item in dispositioned:
        change = item.change
        refs = ", ".join(f"{r.file}" for r in change.diff_refs) or "?"
        lines.append(f"  [{item.disposition.value}] ({change.kind.value}) {change.rationale}")
        lines.append(f"      -> {refs}")
        if item.recommendation:
            lines.append(f"      recommendation: {item.recommendation}")
    return "\n".join(lines)


def _add_model_flags(parser: argparse.ArgumentParser, default_mode: str) -> None:
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help=(
            "Model as provider/model: anthropic/ models go through Anthropic's own "
            f"SDK, any other provider through LiteLLM (default: {DEFAULT_MODEL})."
        ),
    )
    parser.add_argument(
        "--mode",
        choices=[m.value for m in Mode],
        default=default_mode,
        help="record (live call on cache miss) or replay (transcripts only).",
    )
    # Defaulted to the configured seed, not to None. argparse always supplies a
    # value and every command passes it straight into RunConfig, so a `None`
    # default here silently overrode DEFAULT_SEED and left every CLI run
    # unseeded — half the determinism strategy #154 wired up was dead on the
    # only path users invoke (#160).
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
        help=f"Model seed (determinism; default: {DEFAULT_SEED}).",
    )
    parser.add_argument(
        "--no-seed",
        action="store_true",
        help="Send no seed, letting the provider sample freely (variance runs).",
    )
    parser.add_argument(
        "--temperature", type=float, default=0.0, help="Model temperature (default: 0.0)."
    )
    parser.add_argument(
        "--tests-per-batch",
        type=int,
        default=DEFAULT_TESTS_PER_BATCH,
        help=(
            "How many of a defect's tests the pair judge's first ranked round "
            f"asks about (default: {DEFAULT_TESTS_PER_BATCH}); each later round "
            "doubles it. Has no effect with --full-pair-sweep."
        ),
    )
    parser.add_argument(
        "--stop-after-kills",
        type=int,
        default=DEFAULT_STOP_AFTER_KILLS,
        help=(
            "Stop asking about a defect once this many of its tests are recorded "
            "as catching it; its tests are asked in order of similarity to the "
            f"defect (default: {DEFAULT_STOP_AFTER_KILLS}). A defect no test "
            "catches still has every test asked about."
        ),
    )
    parser.add_argument(
        "--full-pair-sweep",
        action="store_true",
        help=(
            "Ask every (defect, test) pair, unranked and without stopping early, "
            "as reviews ran before ranking existed. Overrides --stop-after-kills."
        ),
    )
    parser.add_argument(
        "--embedding-model",
        default=DEFAULT_EMBEDDING_MODEL,
        help=(
            "Model used to embed obligations for the linking prefilter "
            f"(determinism; default: {DEFAULT_EMBEDDING_MODEL}). Changing it "
            "invalidates recorded linking transcripts, and the distance "
            "threshold is calibrated to it."
        ),
    )
    parser.add_argument(
        "--link-distance-threshold",
        type=float,
        default=DEFAULT_LINK_DISTANCE_THRESHOLD,
        help=(
            "Cosine distance above which an obligation pair is not asked "
            f"about (determinism; default: {DEFAULT_LINK_DISTANCE_THRESHOLD}). "
            "Changing it invalidates recorded linking transcripts. Use 2.0 to "
            "ask about every pair."
        ),
    )


def _seed_from(args: argparse.Namespace) -> int | None:
    """`--no-seed` is the deliberate way to run unpinned; absence means pinned."""
    return None if args.no_seed else args.seed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="acceptance")
    subparsers = parser.add_subparsers(dest="command", required=True)

    check = subparsers.add_parser("check", help="Run a local completion check.")
    check.add_argument("--task", required=True, help="Path to the task file.")
    check.add_argument("--base", required=True, help="Base Git revision.")
    check.add_argument(
        "--head",
        default=None,
        help="Head Git revision. Omit to review the working tree (§5.1).",
    )
    check.add_argument(
        "--since",
        default=None,
        help="Revision whose stored review to build on (default: nearest ancestor with one).",
    )
    check.add_argument(
        "--declaration",
        default=None,
        help="Path to an optional §7.4 builder declaration (absence is a minor finding).",
    )
    # Distinct from `--since`, and the two answer different questions. `--since`
    # names a stored REVIEW to build judgements on, selected over git ancestry.
    # `--continue` names a decompose RUN to carry the obligation set from. A
    # review can want either, both, or neither.
    check.add_argument(
        "--continue",
        dest="continue_from",
        default=None,
        metavar="RUN_ID",
        help="Run id to continue: carry forward each requirement whose text is unchanged.",
    )
    # The execution tier (M8.4) has no flag. Whether running the project's tests
    # is worth doing is the review's own decision — `decide_execution` — and it
    # is reported with its reason. The human's ruling of 2026-09-18: the person
    # running a review has no way to know whether a run would produce anything.
    _add_model_flags(check, default_mode=Mode.REPLAY.value)  # never call live unbidden
    rec = subparsers.add_parser(
        "recommendation",
        help="Retrieve a criterion's §9.5 test recommendation from stored review state.",
    )
    rec.add_argument("--criterion", required=True, help="The obligation id to look up.")
    rec.add_argument(
        "--format",
        choices=("json", "text"),
        default="json",
        help="Output form (default: json, for pickup by a coding agent).",
    )
    rec.add_argument(
        "--revision",
        default=None,
        help="Reviewed revision to read (default: the most recently stored review).",
    )

    check.add_argument(
        "--json",
        action="store_true",
        help="Emit the structured Review as JSON instead of the §16 report.",
    )

    dec = subparsers.add_parser(
        "decompose", help="Decompose a task file into obligations + open questions (live)."
    )
    dec.add_argument("--task", required=True, help="Path to the task file.")
    _add_model_flags(dec, default_mode=Mode.RECORD.value)  # dogfood: live call on cache miss
    dec.add_argument(
        "--json",
        action="store_true",
        help="Emit the structured Decomposition as JSON.",
    )
    # Naming the prior run is the ONLY way to continue one. There is deliberately
    # no bare `--continue` meaning "the last run here": that is implicit lineage
    # detection, and the default has to be fresh, because the failure mode of
    # defaulting to fresh is lost work while the failure mode of guessing is a
    # decomposition silently built on another task's obligations.
    dec.add_argument(
        "--continue",
        dest="continue_from",
        default=None,
        metavar="RUN_ID",
        help="Run id to continue: carry forward each requirement whose text is unchanged.",
    )

    diff = subparsers.add_parser(
        "diff", help="Extract the structural change set between two revisions."
    )
    diff.add_argument("--repo", default=".", help="Path to the Git repo (default: here).")
    diff.add_argument("--base", required=True, help="Base Git revision.")
    diff.add_argument(
        "--head",
        default=None,
        help="Head Git revision. Omit to diff against the working tree (§5.1).",
    )
    diff.add_argument(
        "--json",
        action="store_true",
        help="Emit the structured ChangeSet as JSON.",
    )

    classify = subparsers.add_parser(
        "classify",
        help="Decompose a task, diff a change, and classify each obligation "
        "against the diff (implementation coverage, live).",
    )
    classify.add_argument("--task", required=True, help="Path to the task file.")
    classify.add_argument("--repo", default=".", help="Path to the Git repo (default: here).")
    classify.add_argument("--base", required=True, help="Base Git revision.")
    classify.add_argument(
        "--head",
        default=None,
        help="Head Git revision. Omit to use the working tree (§5.1).",
    )
    _add_model_flags(classify, default_mode=Mode.RECORD.value)
    classify.add_argument(
        "--json",
        action="store_true",
        help="Emit the structured coverage classifications as JSON.",
    )

    listing = subparsers.add_parser(
        "runs", help="List recorded runs, newest first, from .acceptance/runs/."
    )
    listing.add_argument("--command", dest="run_command", default=None, help="check or decompose.")
    listing.add_argument(
        "--outcome",
        default=None,
        help="A status (completed, failed, interrupted, running) or a verdict.",
    )
    listing.add_argument(
        "--task", default=None, help="Part of the task file's path, or its digest."
    )
    listing.add_argument("--json", action="store_true", help="Emit the run list as JSON.")

    shown = subparsers.add_parser("run", help="Show one recorded run.")
    shown.add_argument(
        "run_id", metavar="RUN_ID", help="The run id `check` or `decompose` printed."
    )
    focus = shown.add_mutually_exclusive_group()
    focus.add_argument("--stage", default=None, help="Show one step: its output and its calls.")
    focus.add_argument(
        "--call", default=None, metavar="KEY", help="Show one call, joined to its recording."
    )
    focus.add_argument(
        "--obligation", default=None, metavar="ID", help="Follow one obligation through the run."
    )
    shown.add_argument("--json", action="store_true", help="Emit the structure as JSON.")

    setter = subparsers.add_parser(
        "set-test-command",
        help="Set, for this repository, the command you run your tests with.",
    )
    setter.add_argument(
        "test_command",
        metavar="COMMAND",
        help='The command exactly as you run it, e.g. "cd api && .venv/bin/python -m pytest". '
        "The tool adds only the tests to run.",
    )
    setter.add_argument(
        "--parallel",
        type=int,
        default=1,
        metavar="N",
        help="How many runs of your tests can safely happen at once (default: 1). Each is "
        f"told its number, 1 to N, in {WORKER_VAR}.",
    )

    ui = subparsers.add_parser("ui", help="Open the local, read-only run viewer (127.0.0.1).")
    ui.add_argument("--port", type=int, default=8765, help="Port to listen on (default: 8765).")

    return parser


def run_set_test_command(
    repo: Path,
    command: str,
    parallel_runs: int,
    *,
    interactive: bool,
    ask=input,
    out=None,
) -> int:
    """Show the risk, ask for an explicit yes, and save only on one.

    **Only a person at a terminal can agree.** There is no flag that answers
    yes: a coding agent runs commands without a terminal, and an agreement it
    could give on the user's behalf would protect nothing. Off a terminal this
    refuses, and says how the user can run it themselves.

    Asked every time the command is set, so a changed command is always agreed
    to again; `load_test_command` refuses one changed by hand.
    """
    out = out or sys.stdout
    if not interactive:
        print(
            "acceptance: error: set-test-command must be run by you, in a terminal, "
            "because it asks you to agree to a risk. Nothing was saved.",
            file=sys.stderr,
        )
        return 1
    try:
        previous = load_test_command(repo)
    except TestCommandError:
        previous = None
    print(RISK_NOTICE, file=out)
    if previous is not None and (previous.command, previous.parallel_runs) != (
        command,
        parallel_runs,
    ):
        print(
            f"This replaces: {previous.command}  (up to {previous.parallel_runs} at once)\n",
            file=out,
        )
    print(f"Test command:  {command}", file=out)
    print(f"At once:       up to {parallel_runs}", file=out)
    try:
        answer = ask('\nType "yes" to agree and save it: ')
    except EOFError:
        answer = ""
    if answer.strip().lower() != "yes":
        print("Not saved.", file=out)
        return 1
    try:
        path = save_test_command(repo, command, parallel_runs)
    except ValueError as error:
        print(f"acceptance: error: {error}", file=sys.stderr)
        return 1
    print(f"Saved to {path}.", file=out)
    return 0


def _report_test_command(config: SandboxConfig) -> None:
    """Say, on every check, how the project's tests will be run and with what.

    On stderr, like the run id, so the report on stdout stays byte-identical
    between runs. Variable names only, never values: a wrong `DATABASE_URL`
    should be easy to spot, and its value would carry its password.
    """
    names = ", ".join(passed_environment_names(config)) or "(none)"
    if config.test_command is None:
        print(
            f"tests run with: {config.interpreter} -m pytest, locked down "
            "(no network; set your own command with `acceptance set-test-command`)",
            file=sys.stderr,
        )
    else:
        print(
            f"tests run with: {config.test_command}  (up to {config.parallel_runs} at once)",
            file=sys.stderr,
        )
    print(f"environment variables passed to the tests: {names}", file=sys.stderr)


def run_runs_command(args: argparse.Namespace, runs: Runs | None = None) -> int:
    """`acceptance runs` and `acceptance run`, read through `acceptance.runs` alone.

    `--json` prints the read layer's model exactly as dumped, so anything the
    viewer shows is reachable here in the same shape.
    """
    runs = runs or Runs()
    try:
        if args.command == "runs":
            model = runs.list_runs(command=args.run_command, outcome=args.outcome, task=args.task)
            text = render_run_list
        elif args.stage is not None:
            model, text = runs.stage(args.run_id, args.stage), render_stage
        elif args.call is not None:
            model, text = runs.call(args.run_id, args.call), render_call
        elif args.obligation is not None:
            model, text = runs.obligation(args.run_id, args.obligation), render_obligation
        else:
            model, text = runs.run(args.run_id), render_run
    except (RunNotFound, RunFormatError) as exc:
        print(f"acceptance: error: {exc.args[0] if exc.args else exc}", file=sys.stderr)
        return 1
    if args.json:
        print(model.model_dump_json(indent=2))
    else:
        print(text(model))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    load_env_file(Path.cwd())

    if args.command in ("runs", "run"):
        return run_runs_command(args)

    if args.command == "ui":
        # Imported here, never at module level, so `check` and `decompose`
        # neither import nor need the viewer (#457).
        from acceptance.viewer.server import serve

        return serve(port=args.port)

    if args.command == "set-test-command":
        return run_set_test_command(
            Path("."),
            args.test_command,
            args.parallel,
            interactive=sys.stdin.isatty() and sys.stdout.isatty(),
        )

    if args.command == "check":
        try:
            sandbox = sandbox_config(load_test_command(Path(".")))
        except TestCommandError as exc:
            print(f"acceptance: error: {exc}", file=sys.stderr)
            return 1
        _report_test_command(sandbox)
        config = RunConfig(
            model=args.model,
            mode=Mode(args.mode),
            seed=_seed_from(args),
            temperature=args.temperature,
            tests_per_batch=args.tests_per_batch,
            stop_after_kills=None if args.full_pair_sweep else args.stop_after_kills,
            embedding_model=args.embedding_model,
            link_distance_threshold=args.link_distance_threshold,
        )
        # Built here, not inside run_check, so the missing-key warning is about
        # the client that will issue the calls (#398).
        client = config.build_client()
        warn_missing_keys(client)
        runs = RunStore()
        run_id = new_run_id()
        try:
            review = run_check(
                args.task,
                args.base,
                args.head,
                config,
                ReviewStore(),
                declaration=args.declaration,
                client=client,
                since=args.since,
                continue_from=args.continue_from,
                ledger=LedgerStore(),
                run_id=run_id,
                execution=ExecutionSettings(sandbox=sandbox),
                runs=runs,
            )
        except CliError as exc:
            print(f"acceptance: error: {exc}", file=sys.stderr)
            _report_failed_run(runs, run_id)
            return 1
        except LLMError as exc:
            print(f"acceptance: model error: {exc}", file=sys.stderr)
            _report_failed_run(runs, run_id)
            return 1
        # The CLI's §16 invocation has no --repo flag and always means "here".
        removed = remove_legacy_instruction_file(Path("."))
        if removed is not None:
            # On stderr, and so in BOTH modes. Deleting a file in the user's repo
            # must never be silent, and the first version reported it only in
            # text mode — `--json` deleted and said nothing. stderr keeps stdout
            # parseable for the agent consuming the JSON.
            print(
                f"Removed a stale {removed} left by an earlier version; "
                "recommendations are now retrieved with\n"
                "  acceptance recommendation --criterion <id>",
                file=sys.stderr,
            )
        if args.json:
            print(json.dumps(review.to_dict(), indent=2))
        else:
            print(render_report(review))
        # stderr in both modes, for the same reason the removal notice above is:
        # the run id must not appear on stdout, where it would make two reviews
        # over the same input differ in their bytes.
        print(f"run {run_id}", file=sys.stderr)
        if args.continue_from:
            print(f"  continuing {args.continue_from}", file=sys.stderr)
        print(f"  continue this run with: --continue {run_id}", file=sys.stderr)
        _report_usage(runs, run_id)
        return 0

    if args.command == "recommendation":
        store = ReviewStore()
        review = store.read(args.revision) if args.revision else store.latest()
        if review is None:
            where = f"revision {args.revision}" if args.revision else "the review store"
            print(f"acceptance: error: no stored review found for {where}", file=sys.stderr)
            return 1
        # A criterion with no recommendation is an ordinary answer, not an
        # error: a strongly-supported obligation earns none, and asking is a
        # reasonable thing for an agent to do.
        print(render_recommendation(lookup_recommendation(review, args.criterion), args.format))
        return 0

    if args.command == "decompose":
        config = RunConfig(
            model=args.model,
            mode=Mode(args.mode),
            seed=_seed_from(args),
            temperature=args.temperature,
            tests_per_batch=args.tests_per_batch,
            embedding_model=args.embedding_model,
            link_distance_threshold=args.link_distance_threshold,
        )
        client = config.build_client()
        warn_missing_keys(client)
        runs = RunStore()
        run_id = new_run_id()
        try:
            result, unusable, run_id = run_decompose(
                args.task, config, args.continue_from, client=client, runs=runs, run_id=run_id
            )
        except CliError as exc:
            print(f"acceptance: error: {exc}", file=sys.stderr)
            _report_failed_run(runs, run_id)
            return 1
        except LLMError as exc:
            print(f"acceptance: model error: {exc}", file=sys.stderr)
            _report_failed_run(runs, run_id)
            return 1
        if args.json:
            print(json.dumps(result.to_dict(), indent=2))
        else:
            print(render_synthesis(result))
            for answer in unusable.answers:
                print(f"\nUnusable answer ({answer.stage}): {answer.reason}")
                print(f"  affected: {answer.returned_id}")
        # The run id and what it carried go to STDERR, never stdout. Two runs
        # over the same input must produce byte-identical output, and a run id is
        # minted randomly — putting it on stdout would break that for every
        # consumer that captures the report, which is how the dogfood logs are
        # made. stderr is where the CLI already puts everything that is about the
        # run rather than about the review.
        _report_run(run_id, args.continue_from, result)
        _report_usage(runs, run_id)
        return 0

    if args.command == "diff":
        try:
            change_set = run_diff(args.repo, args.base, args.head)
        except CliError as exc:
            print(f"acceptance: error: {exc}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(change_set.to_dict(), indent=2))
        else:
            print(render_change_set(change_set))
        return 0

    if args.command == "classify":
        config = RunConfig(
            model=args.model,
            mode=Mode(args.mode),
            seed=_seed_from(args),
            temperature=args.temperature,
            tests_per_batch=args.tests_per_batch,
            embedding_model=args.embedding_model,
            link_distance_threshold=args.link_distance_threshold,
        )
        # `run_classify` builds its own clients, all from this config, so one
        # built here answers for them.
        warn_missing_keys(config.build_client())
        try:
            obligations, open_questions, coverages, dispositioned = run_classify(
                args.task, args.base, args.head, config, args.repo
            )
        except CliError as exc:
            print(f"acceptance: error: {exc}", file=sys.stderr)
            return 1
        except LLMError as exc:
            print(f"acceptance: model error: {exc}", file=sys.stderr)
            return 1
        if args.json:
            print(
                json.dumps(
                    {
                        "open_questions": [q.to_dict() for q in open_questions],
                        "coverage": [c.to_dict() for c in coverages],
                        "unrequested_changes": [d.to_dict() for d in dispositioned],
                    },
                    indent=2,
                )
            )
        else:
            print(render_classify(obligations, open_questions, coverages, dispositioned))
        return 0

    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
