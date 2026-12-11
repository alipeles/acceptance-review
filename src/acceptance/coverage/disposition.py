"""Disposition and risk for unrequested changes (M3.5.3, §9.2, DR-081, DR-485).

Every unrequested change (detected by unrequested.py) gets a **disposition** —
whether it serves the mandate:

- `in_service`  — needed to deliver an obligation (a refactor/helper the
  requested work depends on), even though nothing asked for it directly.
  Removing it would leave an obligation incomplete.
- `separable`   — coherent, self-contained work, valuable but distinct; belongs
  in its own PR / backlog item. Removing it leaves every obligation complete.

And, judged SEPARATELY, a **risky** yes/no label with its own rationale: does
the change carry a level of risk that would surprise the user who asked for
the task, and that they should know about before merging? Not "does it carry
any risk at all". The label is advisory for now: it never moves the verdict
(DR-485). Risk is a different axis from
disposition (DR-485): an in-service change can be risky, and so can a
separable one. So the risk question is its own model call, made for EVERY
unrequested change — including the ones a fast path below settled as
`in_service` without a model call. A fast path proves a change is needed; it
proves nothing about whether the change is safe. (A test edited to expect a new
value is exactly the case: in service of the source change, and risky.)

The disposition classifier is a **hybrid** (chosen deliberately, not for cheapness):

1. Deterministic fast-paths for the unambiguous cases, using judgments already
   produced upstream — no new model call:
   - the change's region overlaps a region the M3.1 coverage classifier marked
     `addressed` for some obligation → the obligation's implementation lives
     there → **in_service**. (This is the two-axis reconciliation from #85: a
     coverage-mapped region is never a bare unrequested flag.) Only `addressed`
     counts — a `partially_addressed` region can be the one that *violates* a
     leave-as-is obligation, which is ambiguous and escalates.
   - a comment/docstring-only hunk in a file that also has an `addressed`
     hunk elsewhere → documentation OF that in-service change → **in_service**
     (#122). `separable` means "a coherent DISTINCT unit of work"; a docstring
     update describing the very change under review is not distinct work, and
     recommending it split into its own PR is actively bad advice.
   - a symbol a change defines/renames/exports in one file is imported by
     ANOTHER file changed in the same diff → **in_service** for that other
     file's changes (#126). This is direct structural evidence sitting in the
     diff itself (the import statement), not something requiring semantic
     judgment — reverting the change would break the file that imports it.
   - a change confined to test files that adds no new `def test_...` but
     accompanies a source change → test fixtures/helpers/harness updates the
     EXISTING tests need to keep passing → **in_service** (#139). Adding a new
     test function is the discriminator: that may be distinct test work, so it
     escalates instead.

The three cases above are one principle, not three exceptions. The litmus is
"delete only this change, keep the rest of the diff": a change is `separable`
only if every obligation is still satisfied AND the rest of the diff still
WORKS (imports resolve, tests pass). Supporting scaffolding for THIS diff —
docs describing it, tests exercising it, fixtures those tests need — fails the
second test and is in_service. Earlier revisions asked only about obligations,
which is why this class of misclassification recurred (#122, #126, #139).

Deliberately NOT part of the litmus: whether the change is big enough to
deserve its own PR. A one-line opportunistic edit (a stray comment, a
defensive check on an unrelated function) is still unrequested scope the
reviewer should see, so it is `separable` even though "split this into its own
PR" would be silly advice for it. Size governs the RECOMMENDATION, not the
classification — the taxonomy currently has no home for "unrequested but too
small to split", which is an open question against DR-081 (#145).
   - a pure new-file addition that no obligation's coverage claims → new,
     self-contained work → **separable**.
2. Everything else — edits to existing code with no clean coverage attribution —
   is the genuinely ambiguous case (indirect dependency? distinct work?
   regression risk?), so it escalates to a schema-constrained model judgment
   through the M0.4 harness (recorded for replay).

Known limitation (documented, not silently accepted): the deterministic
in_service path only sees *direct* coverage overlap, and the pure-addition path
can't tell a genuinely independent new file from a new load-bearing helper that
a requested feature imports. Both residual cases are indirect dependencies; a
call-graph reach analysis (M2.2 machinery) would tighten them. The model path
covers the modifies-existing ambiguity, which is the bulk of the hard cases.

Detection stays recall-forward (DR-081 dec. 3): an in_service change is still a
correctly *detected* unrequested change and still a Finding — the disposition
governs how it is *treated*, not whether it was found.
"""

from __future__ import annotations

import re
from typing import Literal, NamedTuple

from pydantic import model_validator

from acceptance.call_subjects import CallSubjects, WholeInput
from acceptance.config import ScopeExpansionPolicy
from acceptance.coverage.classify import CoverageStatus, ImplementationCoverage
from acceptance.coverage.prompt import DiffRef
from acceptance.coverage.unrequested import UnrequestedChange
from acceptance.llm import ModelClient, StrictResponseModel
from acceptance.model_base import PersistableModel
from acceptance.request_blocks import Block, BlockKind, assemble
from acceptance.review_state import (
    ChangeSet,
    Obligation,
    UnrequestedChangeDisposition,
    upgrade_legacy_risky,
)

_STAGE = "disposition judgment"
# The risk question's calls. Same stage, separate question: its own prompt and
# response schema, so a disposition prompt edit never orphans risk recordings.
RISK_CALLS = "risk judgment"

_SPLIT_RECOMMENDATION = (
    "Consider splitting this into its own PR / backlog item — it is separable from the mandate."
)
_SCRUTINIZE_RECOMMENDATION = (
    "Scrutinize before merging: this change could surprise you; it alters existing "
    "behavior the request did not mention."
)


def _recommendation(disposition: UnrequestedChangeDisposition, risky: bool) -> str | None:
    parts = []
    if risky:
        parts.append(_SCRUTINIZE_RECOMMENDATION)
    if disposition is UnrequestedChangeDisposition.SEPARABLE:
        parts.append(_SPLIT_RECOMMENDATION)
    return " ".join(parts) or None


class DispositionedChange(PersistableModel):
    """An unrequested change with its disposition and its risk label, each with
    its own rationale, and how the disposition was decided.

    `risky` is None only on records written before DR-485, which never judged
    risk apart from disposition (an old `risky` disposition is read as
    separable + risky)."""

    change: UnrequestedChange
    disposition: UnrequestedChangeDisposition
    rationale: str
    risky: bool | None = None
    risk_rationale: str | None = None
    recommendation: str | None = None
    decided_by: Literal["structural", "model"] = "structural"

    @model_validator(mode="before")
    @classmethod
    def _read_legacy_risky_disposition(cls, data: object) -> object:
        # The legacy record's rationale explained the disposition; it stays
        # there. The risk label gets the fixed legacy text, never a copy.
        return upgrade_legacy_risky(data)

    @model_validator(mode="after")
    def _risky_needs_its_own_rationale(self) -> DispositionedChange:
        if self.risky and not (self.risk_rationale or "").strip():
            raise ValueError("a risky change needs a non-blank risk_rationale")
        return self


_SYSTEM_PROMPT = """\
You classify one UNREQUESTED code change — a change no listed obligation called
for — into exactly one disposition: whether it serves the mandate. Whether the
change is risky is a separate question judged elsewhere; do not let it decide
the disposition.

Apply the removability litmus. Delete ONLY this change, keep the rest of the
diff, and ask BOTH questions:

  (a) Would every obligation still be satisfied?
  (b) Would the rest of the diff still WORK — tests still passing, imports
      still resolving, the delivered change still coherent and self-consistent?

A change is `separable` when BOTH answers are YES. If either answer is NO, it
is `in_service`. Do not also require the change to be large enough to justify
its own PR — a tiny opportunistic edit is still separable.

- in_service: the delivered change DEPENDS on this, or this is an artifact OF
  the delivered change rather than distinct work. Two ways that happens:
  * Something else in this diff would break without it — a helper or symbol
    another changed file imports, a test fixture/helper/harness update the
    existing tests need to keep passing, a signature change its callers
    require. Answer (b) is NO.
  * It exists only to describe or exercise this change — a docstring or comment
    documenting the code being changed, tests covering the new behavior,
    fixtures supporting those tests. It is not a DISTINCT unit of work, so it
    should never be recommended for splitting into its own PR, even when the
    code would technically still run without it.
- separable: removable per (a) and (b) — work that stands apart from the
  mandate rather than supporting it. This covers BOTH a substantial unit that
  belongs in its own PR AND a small opportunistic edit someone made in passing
  (a stray comment, a defensive check on an unrelated function): both are
  unrequested scope the reviewer should see. Do NOT require a change to be big
  enough to justify its own PR before calling it separable — size governs the
  RECOMMENDATION, not the classification. Supporting scaffolding for THIS diff
  is never separable; it is in_service.

Return the `disposition` and a short `rationale`."""


_RISK_PROMPT = """\
You judge whether one UNREQUESTED code change — a change no listed obligation
called for — is RISKY. This is a separate question from whether the change
serves the mandate, which is judged elsewhere: a change some obligation needs
can be risky, and a change nothing needs can be safe. Judge risk on its own.

Risky does NOT mean "carries some risk". Almost every edit carries some. A
change is risky only when it carries a level of risk that would SURPRISE the
user who asked for this task, and that they would want to know about before
merging. Ask: would a reasonable person who wrote these obligations, reading
only their own request, be surprised to find this change in the diff, and
would it matter to them?

Risky — surprising and consequential:
- silently changing existing behavior that users or callers rely on — a tax
  rate, a price, a limit, a default, an error path — that the request never
  mentioned, especially when an existing test's expected value was edited to
  match, so the tests no longer catch it;
- changing an existing public interface — a signature, a return shape, an
  exported name — in a way existing callers would break on or behave
  differently under;
- adding, removing or re-versioning a dependency the request did not call for.

Not risky — ordinary, visible, low-consequence:
- a tweak to a test helper or fixture;
- a backward-compatible read of data written in an older format;
- showing an existing value in one more place, or another output format of it;
- purely additive code no existing caller reaches, or a new field or key
  added while every existing field's value stays as it was; comments and
  docstrings;
  new tests for new behavior; an optional parameter whose default keeps every
  existing caller's behavior;
- a consequence of the requested work that the requester would expect it to
  bring with it.

Policy knob: the scope-expansion policy sets how surprising a change must be
before it is risky. The meaning stays the same under both: a level of risk
that would surprise the user and that they should know about. Under a LOOSE
policy, flag only a change that would clearly surprise the user and could
plausibly break something they rely on. Under a STRICT policy the bar is
lower: also flag a change to existing behavior the user would reasonably want
to hear about before merging, even when it is unlikely to break anything. The
ordinary edits listed as not risky above stay not risky under both. A change
that is risky under LOOSE is risky under STRICT too.

Return `risky` (true or false) and a short `risk_rationale`: when risky, name
the existing behavior that changed and why the user would want to know; when
not, say why the change would not surprise them."""


class _DispositionJudgment(StrictResponseModel):
    disposition: UnrequestedChangeDisposition
    rationale: str


class _RiskJudgment(StrictResponseModel):
    risky: bool
    risk_rationale: str

    # A risky answer with no reason is malformed: reject it at the call
    # boundary, as any malformed reply is, rather than deep in the stage.
    @model_validator(mode="after")
    def _risky_needs_a_rationale(self) -> _RiskJudgment:
        if self.risky and not self.risk_rationale.strip():
            raise ValueError("a risky answer needs a non-blank risk_rationale")
        return self


def _region_key(ref: DiffRef) -> tuple[str, str]:
    return (ref.file, ref.hunk_header)


def _addressed_regions(coverages: list[ImplementationCoverage]) -> set[tuple[str, str]]:
    return {
        _region_key(ref)
        for coverage in coverages
        if coverage.status == CoverageStatus.ADDRESSED
        for ref in coverage.diff_refs
    }


def _is_load_bearing(change: UnrequestedChange, addressed: set[tuple[str, str]]) -> bool:
    return any(_region_key(ref) in addressed for ref in change.diff_refs)


def _addressed_files(coverages: list[ImplementationCoverage]) -> set[str]:
    return {
        ref.file
        for coverage in coverages
        if coverage.status == CoverageStatus.ADDRESSED
        for ref in coverage.diff_refs
    }


def _hunk_content(ref: DiffRef, change_set: ChangeSet) -> str | None:
    for file_change in change_set.files:
        if file_change.path != ref.file:
            continue
        for hunk in file_change.hunks:
            if hunk.header == ref.hunk_header:
                return hunk.content
    return None


def _is_documentation_only_hunk(content: str) -> bool:
    """True if every changed (+/-) line is blank, a `#` comment, or inside a
    triple-quoted string — the hunk touches no executable code. Triple-quote
    state is tracked from the hunk's own start: a hunk that opens partway
    through an existing docstring (its opening `\"\"\"` outside the hunk's
    context window) is a known heuristic limitation, not a silent gap."""
    in_double = False
    in_single = False
    for line in content.splitlines():
        if not line:
            continue
        prefix, text = line[0], line[1:]
        stripped = text.strip()
        was_in_string = in_double or in_single
        if stripped.count('"""') % 2:
            in_double = not in_double
        if stripped.count("'''") % 2:
            in_single = not in_single
        if prefix not in "+-":
            continue
        is_doc_line = (
            not stripped
            or stripped.startswith("#")
            or was_in_string
            or '"""' in stripped
            or "'''" in stripped
        )
        if not is_doc_line:
            return False
    return True


def _is_documentation_of_in_service_change(
    change: UnrequestedChange, addressed_files: set[str], change_set: ChangeSet
) -> bool:
    """A comment/docstring-only change, co-located in a file that also has an
    `addressed` (in-service) hunk, is documentation OF that change (#122)."""
    if not change.diff_refs:
        return False
    for ref in change.diff_refs:
        if ref.file not in addressed_files:
            return False
        content = _hunk_content(ref, change_set)
        if content is None or not _is_documentation_only_hunk(content):
            return False
    return True


def _module_name(path: str) -> str:
    return path.rsplit("/", 1)[-1].removesuffix(".py")


_DEF_RE = re.compile(r"^(?:async\s+)?def\s+(\w+)\s*\(")
_CLASS_RE = re.compile(r"^class\s+(\w+)\s*[:(]")
_ASSIGN_RE = re.compile(r"^(\w+)\s*(?::[^=]+)?=(?!=)")
_IMPORT_RE = re.compile(r"^from\s+([\w.]+)\s+import\s+(.+)$")


def _defined_symbols(content: str) -> set[str]:
    """Top-level names a hunk's added lines define, rename, or (re-)export —
    a `def`/`class`/simple assignment at column 0. A structural heuristic over
    the diff text itself, no full-file parse needed."""
    names: set[str] = set()
    for line in content.splitlines():
        if not line or line[0] != "+":
            continue
        rest = line[1:]
        if rest[:1] in (" ", "\t"):
            continue  # indented -- not top-level (e.g. a nested def/assignment)
        stripped = rest.strip()
        for pattern in (_DEF_RE, _CLASS_RE, _ASSIGN_RE):
            if match := pattern.match(stripped):
                names.add(match.group(1))
                break
    return names


def _imported_names(content: str, module: str) -> set[str]:
    """Names a hunk's added lines import via `from <module> import ...`,
    matched against the LEAF module component (`acceptance.evidence.extraction`
    matches module="extraction"). Known limitation, shared with extraction.py's
    `_production_import_names`: a plain `import module; module.f()` isn't
    traced, only from-imports."""
    names: set[str] = set()
    for line in content.splitlines():
        if not line or line[0] != "+":
            continue
        match = _IMPORT_RE.match(line[1:].strip())
        if not match or match.group(1).rsplit(".", 1)[-1] != module:
            continue
        for name in match.group(2).split(","):
            name = name.strip().strip("()").split(" as ")[0].strip()
            if name:
                names.add(name)
    return names


def _is_load_bearing_via_cross_file_import(
    change: UnrequestedChange, change_set: ChangeSet
) -> bool:
    """A symbol this change defines/renames/exports in one file, imported by
    ANOTHER file changed in the same diff, is load-bearing for that other
    file's changes (#126) -- direct structural evidence sitting in the diff,
    no semantic judgment required."""
    changed_files = {ref.file for ref in change.diff_refs}
    if len(changed_files) != 1:
        return False  # scope to the common case: a rename/export in one file
    (file_path,) = changed_files
    module = _module_name(file_path)

    defined: set[str] = set()
    for ref in change.diff_refs:
        content = _hunk_content(ref, change_set)
        if content:
            defined |= _defined_symbols(content)
    if not defined:
        return False

    for file_change in change_set.files:
        if file_change.path == file_path:
            continue
        for hunk in file_change.hunks:
            if _imported_names(hunk.content, module) & defined:
                return True
    return False


_TEST_DEF_RE = re.compile(r"^\+\s*(?:async\s+)?def\s+test_")


def _is_test_support_for_a_source_change(change: UnrequestedChange, change_set: ChangeSet) -> bool:
    """Test scaffolding a source change in the SAME diff requires (#139).

    Confined to test files, adds no new test function, and accompanies a source
    change — i.e. fixtures, helpers, or harness updates the EXISTING tests need
    to keep passing once the source changed. Removing it breaks the suite, so
    the removability litmus says in_service; it is also not a distinct unit of
    work (nobody ships "add a fixture" as its own PR).

    Adding a new `def test_...` is the discriminator: that is plausibly new,
    independent test work, so it escalates to the model rather than being
    swept up here."""
    if not change.diff_refs:
        return False
    category_by_path = {f.path: f.category for f in change_set.files}
    if not all(category_by_path.get(ref.file) == "test" for ref in change.diff_refs):
        return False
    # Must accompany a real source change — test-only diffs are ordinary test work.
    if not any(f.category == "source" for f in change_set.files):
        return False

    for ref in change.diff_refs:
        content = _hunk_content(ref, change_set)
        if content and any(_TEST_DEF_RE.match(line) for line in content.splitlines()):
            return False  # new test functions: possibly distinct work, let the model judge
    return True


def _is_pure_addition(change: UnrequestedChange, change_set: ChangeSet) -> bool:
    if not change.diff_refs:
        return False
    status_by_path = {f.path: f.status for f in change_set.files}
    return all(status_by_path.get(ref.file) == "added" for ref in change.diff_refs)


class _Disposition(NamedTuple):
    disposition: UnrequestedChangeDisposition
    rationale: str
    decided_by: Literal["structural", "model"]


def _dispositioned(
    change: UnrequestedChange, disposition: _Disposition, risk: _RiskJudgment
) -> DispositionedChange:
    return DispositionedChange(
        change=change,
        disposition=disposition.disposition,
        rationale=disposition.rationale,
        risky=risk.risky,
        risk_rationale=risk.risk_rationale,
        recommendation=_recommendation(disposition.disposition, risk.risky),
        decided_by=disposition.decided_by,
    )


def _obligations_block(
    obligations: list[Obligation],
    coverages: list[ImplementationCoverage],
    policy: ScopeExpansionPolicy | None = None,
) -> Block:
    """The obligations with their coverage, and the scope-expansion policy when
    the question uses it (only risk does) — the part that is the same in every
    call of one question in a run.

    One call is made per unrequested change, so a run with several of them issues
    several requests that differ only in the change under review. Holding this
    block apart is what lets `assemble` put all of that sameness at the front.

    The obligation rendering carries each one's coverage status, so it is this
    stage's own content rather than `prompt.obligations_block`.
    """
    status_by_id = {c.obligation_id: c.status.value for c in coverages}
    lines = [f"Scope-expansion policy: {policy.value}", ""] if policy is not None else []
    lines.append("## Obligations (with coverage)")
    for obligation in obligations:
        status = status_by_id.get(obligation.id, "unclassified")
        lines.append(f"- id={obligation.id} [{status}]: {obligation.description}")
    return Block(BlockKind.OBLIGATIONS, "\n".join(lines))


def _subject_block(change: UnrequestedChange, change_set: ChangeSet) -> Block:
    """The one change this call judges, with the hunks it concerns."""
    lines = ["## Unrequested change under review"]
    lines.append(f"kind={change.kind.value}; rationale={change.rationale}")
    lines.append("")
    lines.append("### Changed hunks")
    hunk_by_key = {(f.path, hunk.header): hunk for f in change_set.files for hunk in f.hunks}
    for ref in change.diff_refs:
        status = next((f.status for f in change_set.files if f.path == ref.file), "?")
        lines.append(f"[{ref.file} ({status})] {ref.hunk_header}")
        hunk = hunk_by_key.get((ref.file, ref.hunk_header))
        if hunk is not None:
            lines.append(hunk.content)
    return Block(BlockKind.SUBJECT, "\n".join(lines))


def _subjects(change: UnrequestedChange) -> CallSubjects:
    # An unrequested change has no id; the hunks it covers name it. One with no
    # hunk (detection drops those) was judged against the change.
    return CallSubjects.of(
        whole=None if change.diff_refs else WholeInput.CHANGE,
        hunks=[f"{ref.file}#{ref.hunk_header}" for ref in change.diff_refs],
    )


def _judge_disposition(
    change: UnrequestedChange,
    obligations: list[Obligation],
    coverages: list[ImplementationCoverage],
    change_set: ChangeSet,
    client: ModelClient,
) -> _Disposition:
    messages = assemble(
        [
            _obligations_block(obligations, coverages),
            Block(BlockKind.INSTRUCTIONS, _SYSTEM_PROMPT),
            _subject_block(change, change_set),
        ]
    )
    result = client.complete(
        messages, _DispositionJudgment, stage=_STAGE, subjects=_subjects(change)
    )
    return _Disposition(result.disposition, result.rationale, "model")


def _judge_risk(
    change: UnrequestedChange,
    obligations: list[Obligation],
    coverages: list[ImplementationCoverage],
    change_set: ChangeSet,
    policy: ScopeExpansionPolicy,
    client: ModelClient,
) -> _RiskJudgment:
    """Whether this change would surprise the requester — asked of EVERY unrequested
    change, however its disposition was settled (DR-485).

    The request carries no disposition: risk is judged on its own, so a change
    to the disposition prompt or a different disposition never moves this
    call's request key."""
    messages = assemble(
        [
            _obligations_block(obligations, coverages, policy),
            Block(BlockKind.INSTRUCTIONS, _RISK_PROMPT),
            _subject_block(change, change_set),
        ]
    )
    return client.complete(messages, _RiskJudgment, stage=RISK_CALLS, subjects=_subjects(change))


def _structural_disposition(
    change: UnrequestedChange,
    addressed: set[tuple[str, str]],
    addressed_files: set[str],
    change_set: ChangeSet,
) -> _Disposition | None:
    """The deterministic fast paths. They settle the disposition only — never
    the risk (DR-485)."""
    if _is_load_bearing(change, addressed):
        return _Disposition(
            UnrequestedChangeDisposition.IN_SERVICE,
            "The change's region is where an obligation is addressed; it is "
            "load-bearing for that obligation.",
            "structural",
        )
    if _is_documentation_of_in_service_change(change, addressed_files, change_set):
        return _Disposition(
            UnrequestedChangeDisposition.IN_SERVICE,
            "A comment/docstring-only change describing an in-service change "
            "in the same file; documentation of in-service work is itself "
            "in-service, not distinct work.",
            "structural",
        )
    if _is_load_bearing_via_cross_file_import(change, change_set):
        return _Disposition(
            UnrequestedChangeDisposition.IN_SERVICE,
            "A symbol this change defines or renames is imported by another "
            "file changed in the same diff; reverting it would break that "
            "file's changes.",
            "structural",
        )
    if _is_test_support_for_a_source_change(change, change_set):
        return _Disposition(
            UnrequestedChangeDisposition.IN_SERVICE,
            "Test fixtures/helpers the existing tests need to keep passing "
            "under this diff's source change; removing it would break the "
            "suite, and it is not a distinct unit of work.",
            "structural",
        )
    if _is_pure_addition(change, change_set):
        return _Disposition(
            UnrequestedChangeDisposition.SEPARABLE,
            "A self-contained addition in newly added file(s) that no "
            "obligation's coverage claims.",
            "structural",
        )
    return None


def classify_dispositions(
    changes: list[UnrequestedChange],
    obligations: list[Obligation],
    coverages: list[ImplementationCoverage],
    change_set: ChangeSet,
    policy: ScopeExpansionPolicy,
    client: ModelClient,
) -> list[DispositionedChange]:
    """Classify each unrequested change's disposition (hybrid: deterministic
    fast-paths, model judgment for the ambiguous rest), and judge its risk
    separately with a model call for every change."""
    addressed = _addressed_regions(coverages)
    addressed_files = _addressed_files(coverages)
    results: list[DispositionedChange] = []
    for change in changes:
        disposition = _structural_disposition(
            change, addressed, addressed_files, change_set
        ) or _judge_disposition(change, obligations, coverages, change_set, client)
        risk = _judge_risk(change, obligations, coverages, change_set, policy, client)
        results.append(_dispositioned(change, disposition, risk))
    return results
