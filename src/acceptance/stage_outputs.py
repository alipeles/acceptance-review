"""What each step of a run produced, as typed models (#455).

Each step of `acceptance.stages.STAGES` that produces something hands one of
these to `OpenStage.output`, and the run record writes it to
`outputs/<step>.json` in the run directory, inside a `StageOutputFile` envelope
that also carries the partition and prefilter records the client observed during
the step. `OUTPUT_MODELS` says which model each step's file parses back into.

These are a second copy, kept per run for inspection. **Nothing here is read by
a later step, by review state, by the stored review or by the report**: the
pipeline still passes its values along as before, and building one of these
issues no model call.

What is saved is each step's output as that step produced it, not as the final
`Review` holds it: an obligation's coverage status, for example, is absent from
the linking step's copy and present in the coverage step's. Some of it is in the
final `Review` too (the defect sets, the pair verdicts); some of it is not
anywhere else (the tests discovery found, linking's merge decisions, each
coverage record, which obligations a step held back and why).
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from acceptance.coverage.classify import ImplementationCoverage
from acceptance.coverage.declaration_comparison import DeclarationMismatch
from acceptance.coverage.disposition import DispositionedChange
from acceptance.coverage.open_questions import OpenQuestionResolution
from acceptance.coverage.recommendations import RecommendationResult
from acceptance.coverage.unrequested import UnrequestedChange
from acceptance.defects.pair_mapping import PairMappingResult
from acceptance.defects.support import DerivedSupport
from acceptance.evidence.discovery import TestDiscoveryResult
from acceptance.model_base import PersistableModel
from acceptance.mutation.attempt import MutationAttempt
from acceptance.mutation.baseline import SetAsideTest
from acceptance.requirement.ledger import MergeDecision
from acceptance.requirement.task_file import ParsedTaskFile
from acceptance.review_state import (
    BuilderDeclaration,
    ChangeSet,
    ClaimSet,
    CompletionResult,
    Defect,
    DefectSet,
    ExecutionDecision,
    Finding,
    Obligation,
    OpenQuestion,
    PairVerdict,
    ReviewDelta,
    TestEvidence,
    TestRecommendation,
    UncitedClaim,
    UnjudgedPair,
)


class HeldBack(PersistableModel):
    """An obligation a step was not asked about, and why."""

    obligation_id: str
    reason: str


class InputReadingOutput(PersistableModel):
    task_text: str
    declaration_text: str | None = None


class DiffResolutionOutput(PersistableModel):
    base_revision: str
    # `<working-tree>` for a working-tree review.
    reviewed_revision: str
    change_set: ChangeSet


class PriorRunLookupOutput(PersistableModel):
    """Which earlier records the run builds on, named rather than copied: a
    stored review is megabytes, and it is already on disk under its revision."""

    prior_review_revision: str | None = None
    continued_run_id: str | None = None


class SynthesisOutput(PersistableModel):
    obligations: list[Obligation] = Field(default_factory=list)
    uncited: list[UncitedClaim] = Field(default_factory=list)


class LinkingOutput(PersistableModel):
    obligations: list[Obligation] = Field(default_factory=list)
    merge_decisions: list[MergeDecision] = Field(default_factory=list)


class OpenQuestionOutput(PersistableModel):
    open_questions: list[OpenQuestion] = Field(default_factory=list)
    resolutions: list[OpenQuestionResolution] = Field(default_factory=list)
    # The obligations resolved questions yield (#214).
    obligations: list[Obligation] = Field(default_factory=list)


class DefectEnumerationOutput(PersistableModel):
    defect_sets: list[DefectSet] = Field(default_factory=list)
    held_back: list[HeldBack] = Field(default_factory=list)


class ExecutionTierOutput(PersistableModel):
    decision: ExecutionDecision
    attempts: list[MutationAttempt] = Field(default_factory=list)
    verdicts: list[PairVerdict] = Field(default_factory=list)
    set_aside: list[SetAsideTest] = Field(default_factory=list)


class SupportDerivationOutput(PersistableModel):
    support: list[DerivedSupport] = Field(default_factory=list)
    obligations: list[Obligation] = Field(default_factory=list)


class TestEvidenceOutput(PersistableModel):
    __test__ = False  # not a pytest test class

    evidence: list[TestEvidence] = Field(default_factory=list)


class CoverageOutput(PersistableModel):
    coverages: list[ImplementationCoverage] = Field(default_factory=list)
    held_back: list[HeldBack] = Field(default_factory=list)
    # Every obligation, with the coverage status this step applied.
    obligations: list[Obligation] = Field(default_factory=list)


class UnrequestedOutput(PersistableModel):
    changes: list[UnrequestedChange] = Field(default_factory=list)


class DispositionOutput(PersistableModel):
    dispositioned: list[DispositionedChange] = Field(default_factory=list)


class RecommendationOutput(PersistableModel):
    # What this run's recommendation calls returned.
    prescribed: RecommendationResult
    # Recommendations carried from the prior review for a defect this run asked
    # about and got no answer for (#275).
    carried: list[TestRecommendation] = Field(default_factory=list)
    # Every obligation, after an unobtained answer marks it `indeterminate`.
    obligations: list[Obligation] = Field(default_factory=list)


class DeclarationOutput(PersistableModel):
    declaration: BuilderDeclaration | None = None
    mismatches: list[DeclarationMismatch] = Field(default_factory=list)


class VerdictOutput(PersistableModel):
    findings: list[Finding] = Field(default_factory=list)
    completion: CompletionResult
    delta: ReviewDelta | None = None


class ResultStorageOutput(PersistableModel):
    # The stored review's path; None for `decompose`, which stores none.
    review_path: str | None = None
    # The ledger entry written, named by its run id; None when none was.
    ledger_run_id: str | None = None


class RunLabellingOutput(PersistableModel):
    """The run's label (#492), as the step wrote it to `run.json`.

    `label` is None when no label was written; `failure` then says why the call
    failed, and is None when there was no Task section to label.
    """

    label: str | None = None
    failure: str | None = None


# The model each step's output file parses back into.
OUTPUT_MODELS: dict[str, type[BaseModel]] = {
    "input reading": InputReadingOutput,
    "diff resolution": DiffResolutionOutput,
    "prior run lookup": PriorRunLookupOutput,
    "task file parsing": ParsedTaskFile,
    "unit classification": ClaimSet,
    "synthesis": SynthesisOutput,
    "obligation linking": LinkingOutput,
    "open-question judgment": OpenQuestionOutput,
    "defect enumeration": DefectEnumerationOutput,
    "test discovery": TestDiscoveryResult,
    "execution tier": ExecutionTierOutput,
    "defect-to-test pair mapping": PairMappingResult,
    "support derivation": SupportDerivationOutput,
    "test evidence extraction": TestEvidenceOutput,
    "coverage classification": CoverageOutput,
    "unrequested-change detection": UnrequestedOutput,
    "disposition judgment": DispositionOutput,
    "test recommendation": RecommendationOutput,
    "declaration comparison": DeclarationOutput,
    "verdict": VerdictOutput,
    "result storage": ResultStorageOutput,
    "run labelling": RunLabellingOutput,
}


class ObservedRecord(BaseModel):
    """A partition or prefilter record the client observed, with the call label
    of the stage that reported it."""

    label: str
    record: dict[str, Any]


class StageOutputFile(BaseModel):
    """One `outputs/<step>.json`. Extra fields are kept on read, as `run.json`'s are."""

    model_config = ConfigDict(extra="allow")

    stage: str
    output: dict[str, Any]
    partitions: list[ObservedRecord] = Field(default_factory=list)
    prefilters: list[ObservedRecord] = Field(default_factory=list)

    def parsed(self) -> BaseModel:
        """The output, parsed into its step's model."""
        return OUTPUT_MODELS[self.stage].model_validate(self.output)


class DefectTrace(PersistableModel):
    """One enumerated defect, and everything the run decided about it."""

    defect: Defect
    # Verdicts on it: observed by the execution tier, then judged by the pair
    # stage, in that order.
    verdicts: list[PairVerdict] = Field(default_factory=list)
    unjudged: list[UnjudgedPair] = Field(default_factory=list)
    attempts: list[MutationAttempt] = Field(default_factory=list)
    # The recommendations prescribed for it, carried ones included.
    recommendations: list[TestRecommendation] = Field(default_factory=list)

    @property
    def survived(self) -> bool:
        """No test was found or judged to fail on it."""
        return not any(verdict.kills for verdict in self.verdicts)


class ObligationTrace(PersistableModel):
    """The question #149 was filed over, for one obligation: its enumerated
    defects, how each was judged, and which defect each recommendation came from."""

    obligation_id: str
    # None when enumeration held the obligation back or never ran.
    defect_set: DefectSet | None = None
    defects: list[DefectTrace] = Field(default_factory=list)
