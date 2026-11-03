"""Decomposition scoring hook (M1.4).

Wires obligation determination into the M-B0.3 decomposition-accuracy metric.
Decomposing a case only needs its task text — not a materialized repo, diff, or
test run — so this hook is deliberately lighter than the full checker pipeline
(M-B0.2's run_case): no git materialization, just parse -> claims -> synthesis
-> linking (#449), the same steps `run_review` takes, and a minimal Review
carrying the resulting obligation_map, ready for score_case/score_case_set.
"""

from __future__ import annotations

from acceptance.benchmark.case import BenchmarkCase
from acceptance.benchmark.hooks import scored_copy
from acceptance.config import provenance_for
from acceptance.llm import ModelClient
from acceptance.requirement.claims import build_claims
from acceptance.requirement.linking import link_synthesized_obligations
from acceptance.requirement.synthesis import synthesize
from acceptance.requirement.task_file import parse_task_file
from acceptance.review_state import Review


def decompose_case(case: BenchmarkCase, client: ModelClient) -> BenchmarkCase:
    """Build a case's obligations from its task text and return a scored copy."""
    parsed = parse_task_file(case.inputs.task_text)
    claim_set = build_claims(parsed, client)
    synthesis = synthesize(claim_set, client)
    linked = link_synthesized_obligations(synthesis.obligations, client)

    review = Review(
        mode="local",
        reviewed_revision=case.inputs.head_revision,
        # Stamped after the calls have run, so the honoured controls it reports
        # reflect calls that actually happened (#160).
        provenance=provenance_for(client),
        obligation_map=linked.obligations,
        claim_set=claim_set,
        synthesized_obligations=synthesis.obligations,
        uncited_claims=synthesis.uncited,
        # No stage raises an open question about the mandate until #439, so this
        # is empty; scoring reads it, and a case expecting questions scores them
        # as missed, which is what they are.
        open_questions=[],
    )
    return scored_copy(case, review)
