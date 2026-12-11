import json

import pytest

from acceptance.review_state import (
    UNREQUESTED_CHANGE,
    BuilderDeclaration,
    ChangeSet,
    Component,
    DeterminismControls,
    DiffHunk,
    EvidenceTier,
    ExecutionEvidence,
    FileChange,
    Finding,
    Link,
    MandateInterpretation,
    Obligation,
    ObligationType,
    Project,
    Review,
    ReviewProvenance,
    TaskSource,
    TestEvidence,
    TextSpan,
    UnrequestedChangeDisposition,
)


def _round_trip(instance):
    cls = type(instance)
    persisted = json.loads(json.dumps(instance.to_dict()))
    return cls.from_dict(persisted)


def test_project_round_trips():
    project = Project(
        repo="acceptance-tool",
        default_branch="main",
        test_framework="pytest",
        source_locations=["src/"],
        test_locations=["tests/"],
        test_command="pytest -q",
        execution_feasible=True,
        review_policy="advisory",
    )
    assert _round_trip(project) == project


def test_task_source_round_trips():
    task_source = TaskSource(
        kind="local_file",
        identifier="current-task.md",
        snapshot="abc123",
        text="## Deliverable\n...",
        references=["docs/spec.md"],
    )
    assert _round_trip(task_source) == task_source


def test_mandate_interpretation_round_trips():
    mandate = MandateInterpretation(
        interpreted_outcome="Add floating-rate bonds.",
        constraints=["Fixed-rate behavior must not change."],
        explicit_obligations=["Coupons use index + spread."],
        inferred_obligations=["Missing observations must error."],
        ambiguities=["Which index source applies?"],
        user_confirmations=[],
    )
    assert _round_trip(mandate) == mandate


def test_builder_declaration_round_trips():
    declaration = BuilderDeclaration(
        mandate_as_understood="...",
        implementation_summary="...",
        scope_exclusions="none",
        assumptions="...",
        changed_components="...",
        test_evidence="...",
        regression_evidence="...",
        known_limitations="...",
        additional_behavioral_changes="none",
    )
    assert _round_trip(declaration) == declaration


def test_change_set_round_trips():
    change_set = ChangeSet(
        base_revision="abc123",
        head_revision="def456",
        files=[
            FileChange(
                path="src/foo.py",
                status="modified",
                category="source",
                hunks=[
                    DiffHunk(
                        header="@@ -1,2 +1,2 @@",
                        old_start=1,
                        old_lines=2,
                        new_start=1,
                        new_lines=2,
                        content=" a\n-b\n+c",
                    )
                ],
            )
        ],
    )
    assert _round_trip(change_set) == change_set


def test_obligation_round_trips_with_tier():
    obligation = Obligation(
        id="coupons-use-spread",
        description="Coupons use index + contractual spread.",
        type=ObligationType.REQUESTED_BEHAVIOR,
        importance="critical",
        explicit=True,
        observable_behavior="calculate_coupon returns index + spread",
        source_spans=[TextSpan(text="index curve plus contractual spread", start=20, end=55)],
        achieved_evidence_tier=EvidenceTier.STATIC,
        test_evidence=["test_coupon_uses_spread"],
    )
    assert _round_trip(obligation) == obligation


def test_obligation_round_trips_without_tier():
    obligation = Obligation(
        id="fixed-rate-unchanged",
        description="Fixed-rate results unchanged.",
        type=ObligationType.REQUESTED_BEHAVIOR,
        importance="critical",
        explicit=True,
        observable_behavior="fixed-rate coupons identical to pre-change output",
    )
    assert obligation.achieved_evidence_tier is None
    assert _round_trip(obligation) == obligation


def test_test_evidence_round_trips():
    test_evidence = TestEvidence(
        identifier="tests/test_bond.py::test_coupon_uses_spread",
        location="tests/test_bond.py:42",
        inputs=["index=0.03", "spread=0.01"],
        fixtures=["bond_fixture"],
        assertions=["result == 0.04"],
        expected_value_provenance="hand-calculated",
        mocks=[],
        relevant_path=True,
        mapped_obligations=["Coupons use index + contractual spread."],
        static_assessment="strongly_supported",
    )
    assert _round_trip(test_evidence) == test_evidence


def test_execution_evidence_round_trips():
    execution_evidence = ExecutionEvidence(
        run_id="run-1",
        command="pytest tests/test_bond.py::test_coupon_uses_spread",
        result="pass",
        reviewed_revision="def456",
        coverage_of_obligation_lines=True,
        mutation_descriptor="flip index + spread to index - spread",
        outcome="killed",
    )
    assert _round_trip(execution_evidence) == execution_evidence


def test_finding_round_trips():
    finding = Finding(
        type="weak_test_evidence",
        severity="high",
        description="Test asserts only that a result exists.",
        evidence_tier=EvidenceTier.STATIC,
        produced_by=Component.STATIC_ANALYZER,
        links=[Link(kind="test", ref="tests/test_bond.py:42")],
        related_obligation="Coupons use index + contractual spread.",
        supporting_evidence=["tests/test_bond.py::test_coupon_uses_spread"],
        uncertainty=None,
        recommended_action="Add a discriminating-input test.",
    )
    assert _round_trip(finding) == finding


def test_finding_requires_evidence_tier():
    with pytest.raises(ValueError):
        Finding(
            type="weak_test_evidence",
            severity="high",
            description="...",
            evidence_tier=None,
            produced_by=Component.STATIC_ANALYZER,
            links=[Link(kind="test", ref="tests/test_bond.py:42")],
        )


def test_finding_requires_at_least_one_link():
    with pytest.raises(ValueError):
        Finding(
            type="weak_test_evidence",
            severity="high",
            description="...",
            evidence_tier=EvidenceTier.STATIC,
            produced_by=Component.STATIC_ANALYZER,
            links=[],
        )


def test_finding_cannot_be_constructed_without_evidence_tier_arg():
    with pytest.raises(ValueError):
        Finding(
            type="weak_test_evidence",
            severity="high",
            description="...",
            produced_by=Component.STATIC_ANALYZER,
            links=[Link(kind="test", ref="tests/test_bond.py:42")],
        )


def test_finding_cannot_be_constructed_without_links_arg():
    with pytest.raises(ValueError):
        Finding(
            type="weak_test_evidence",
            severity="high",
            description="...",
            evidence_tier=EvidenceTier.STATIC,
            produced_by=Component.STATIC_ANALYZER,
        )


def test_finding_requires_authorized_producer():
    with pytest.raises(ValueError):
        Finding(
            type="weak_test_evidence",
            severity="high",
            description="A static analyzer cannot claim a defect-killed tier.",
            evidence_tier=EvidenceTier.DEFECT_KILLED,
            produced_by=Component.STATIC_ANALYZER,
            links=[Link(kind="test", ref="tests/test_bond.py:42")],
            related_obligation="Coupons use index + contractual spread.",
        )


def _unrequested_finding(**overrides) -> Finding:
    defaults = {
        "type": UNREQUESTED_CHANGE,
        "severity": "medium",
        "description": "checkout signature changed; not requested.",
        "evidence_tier": EvidenceTier.STATIC,
        "produced_by": Component.STATIC_ANALYZER,
        "links": [Link(kind="code", ref="cart.py:4")],
        "disposition": UnrequestedChangeDisposition.SEPARABLE,
    }
    defaults.update(overrides)
    return Finding(**defaults)


def test_unrequested_change_finding_round_trips_with_disposition_and_no_obligation():
    finding = _unrequested_finding()
    assert finding.related_obligation is None
    assert finding.disposition is UnrequestedChangeDisposition.SEPARABLE
    assert _round_trip(finding) == finding


def test_obligation_less_finding_of_another_type_is_rejected():
    # Only unrequested_change may be obligation-less; a coverage gap must name one.
    with pytest.raises(ValueError):
        Finding(
            type="coverage_gap",
            severity="high",
            description="...",
            evidence_tier=EvidenceTier.STATIC,
            produced_by=Component.STATIC_ANALYZER,
            links=[Link(kind="requirement", ref="task.md:1")],
            related_obligation=None,
        )


def test_unrequested_change_finding_with_a_related_obligation_is_rejected():
    # Obligation-less by construction: it must NOT carry an obligation link.
    with pytest.raises(ValueError):
        _unrequested_finding(related_obligation="Some obligation")


def test_disposition_on_a_non_unrequested_finding_is_rejected():
    with pytest.raises(ValueError):
        Finding(
            type="coverage_gap",
            severity="high",
            description="...",
            evidence_tier=EvidenceTier.STATIC,
            produced_by=Component.STATIC_ANALYZER,
            links=[Link(kind="requirement", ref="task.md:1")],
            related_obligation="Some obligation",
            disposition=UnrequestedChangeDisposition.SEPARABLE,
        )


def test_unrequested_change_finding_without_a_disposition_is_allowed():
    # M3.5.2 introduces the field; M3.5.3's classifier populates it. Until then
    # an unrequested-change finding may carry disposition=None.
    finding = _unrequested_finding(disposition=None)
    assert finding.disposition is None
    assert _round_trip(finding) == finding


# --- DR-485: risky is a label beside the disposition ---------------------------


def test_the_disposition_no_longer_offers_risky():
    assert {d.value for d in UnrequestedChangeDisposition} == {"in_service", "separable"}


def test_an_in_service_and_a_separable_finding_can_each_be_labelled_risky():
    for disposition in UnrequestedChangeDisposition:
        finding = _unrequested_finding(
            disposition=disposition, risky=True, risk_rationale="raises an existing rate"
        )
        assert (finding.disposition, finding.risky) == (disposition, True)
        assert finding.risk_rationale == "raises an existing rate"
        assert _round_trip(finding) == finding


def test_a_risky_label_without_its_own_rationale_is_rejected():
    for missing in (None, "", "   "):
        with pytest.raises(ValueError):
            _unrequested_finding(risky=True, risk_rationale=missing)


def test_the_risky_label_on_a_non_unrequested_finding_is_rejected():
    for label in ({"risky": True, "risk_rationale": "r"}, {"risky": False}):
        with pytest.raises(ValueError):
            Finding(
                type="coverage_gap",
                severity="high",
                description="...",
                evidence_tier=EvidenceTier.STATIC,
                produced_by=Component.STATIC_ANALYZER,
                links=[Link(kind="requirement", ref="task.md:1")],
                related_obligation="Some obligation",
                **label,
            )


def test_a_stored_risky_disposition_reads_as_separable_and_risky():
    """A review stored before DR-485 has `disposition: "risky"`; the old prompt
    defined it as removable, which is `separable`."""
    stored = _unrequested_finding().to_dict()
    stored["disposition"] = "risky"

    finding = Finding.from_dict(stored)

    assert finding.disposition is UnrequestedChangeDisposition.SEPARABLE
    assert finding.risky is True
    assert finding.risk_rationale


def test_review_round_trips_empty():
    review = Review(mode="local", reviewed_revision="def456")
    assert _round_trip(review) == review


def test_review_round_trips_populated():
    obligation = Obligation(
        id="coupons-use-spread",
        description="Coupons use index + contractual spread.",
        type=ObligationType.REQUESTED_BEHAVIOR,
        importance="critical",
        explicit=True,
        observable_behavior="...",
        achieved_evidence_tier=EvidenceTier.STATIC,
    )
    finding = Finding(
        type="weak_test_evidence",
        severity="high",
        description="...",
        evidence_tier=EvidenceTier.STATIC,
        produced_by=Component.STATIC_ANALYZER,
        links=[Link(kind="code", ref="src/bond.py:10")],
        related_obligation="Coupons use index + contractual spread.",
    )
    review = Review(
        mode="local",
        reviewed_revision="def456",
        mandate=MandateInterpretation(interpreted_outcome="Add floating-rate bonds."),
        declaration=None,
        change_set=ChangeSet(base_revision="abc123", head_revision="def456"),
        obligation_map=[obligation],
        findings=[finding],
        limitations=["Could not resolve dynamic dispatch in pricer.py"],
        recommendation="Add a discriminating-input test.",
    )
    assert _round_trip(review) == review


def test_review_evidence_tier_summary_is_derived_not_stored():
    obligation = Obligation(
        id="obligation-1",
        description="...",
        type=ObligationType.REQUESTED_BEHAVIOR,
        importance="critical",
        explicit=True,
        observable_behavior="...",
        achieved_evidence_tier=EvidenceTier.COVERAGE_CONFIRMED,
    )
    finding = Finding(
        type="weak_test_evidence",
        severity="high",
        description="...",
        evidence_tier=EvidenceTier.STATIC,
        produced_by=Component.STATIC_ANALYZER,
        links=[Link(kind="code", ref="src/bond.py:10")],
        related_obligation="...",
    )
    review = Review(
        mode="local",
        reviewed_revision="def456",
        obligation_map=[obligation],
        findings=[finding],
    )

    assert review.evidence_tier_summary() == {"COVERAGE_CONFIRMED": 1, "STATIC": 1}
    assert "evidence_tiers" not in review.to_dict()


# --- determinism verdict derived from provenance (#160) ----------------------


def _provenance(requested: dict, in_force: dict | None) -> ReviewProvenance:
    return ReviewProvenance(
        determinism_mode="record",
        model="anthropic/claude-sonnet-5",
        controls_requested=DeterminismControls(**requested),
        controls_in_force=None if in_force is None else DeterminismControls(**in_force),
    )


def test_a_run_whose_controls_all_held_is_pinned():
    provenance = _provenance({"temperature": 0.0, "seed": 0}, {"temperature": 0.0, "seed": 0})

    assert provenance.determinism() == "pinned"


def test_a_run_whose_provider_dropped_a_control_is_unpinned():
    """The Anthropic case: `seed` is rejected outright, so the run is not
    reproducible however it was configured."""
    provenance = _provenance({"temperature": 0.0, "seed": 0}, {"temperature": 0.0, "seed": None})

    assert provenance.determinism() == "unpinned"


def test_a_control_honoured_at_a_different_value_is_unpinned():
    """`claude-sonnet-5` accepts only `temperature=1`. Asking for 0.0 and getting
    1 is not a dropped control but it is not the requested run either."""
    provenance = _provenance({"temperature": 0.0, "seed": None}, {"temperature": 1.0, "seed": None})

    assert provenance.determinism() == "unpinned"


def test_asking_for_nothing_and_getting_nothing_is_pinned():
    """`--no-seed` is a deliberate choice, not a broken promise: nothing was
    requested, so nothing was dropped."""
    provenance = _provenance({"temperature": 0.0, "seed": None}, {"temperature": 0.0, "seed": None})

    assert provenance.determinism() == "pinned"


def test_a_run_with_nothing_observed_is_indeterminate():
    provenance = _provenance({"temperature": 0.0, "seed": 0}, None)

    assert provenance.determinism() == "indeterminate"


def test_the_determinism_verdict_is_derived_rather_than_stored():
    """A stored copy alongside the controls it summarizes is a second source of
    truth that can drift — same rule as `evidence_tier_summary`."""
    provenance = _provenance({"temperature": 0.0, "seed": 0}, {"temperature": 0.0, "seed": 0})

    assert "determinism" not in provenance.to_dict()
    assert "pinned" not in json.dumps(provenance.to_dict())
