"""Prompt-quality tests: assertions over REAL recorded model responses (#146).

Every other capability test injects a hand-authored response, so it verifies
plumbing and cannot fail when a prompt is edited (#138). These replay a
committed corpus of real model output instead, so the assertions are about what
the model actually does.

Editing a prompt changes the request, changes its hash, and therefore misses
the corpus — the test fails with a message telling you to re-record. Recording
makes live calls AND runs these assertions, so a prompt that degrades quality
fails rather than silently re-recording:

    ACCEPTANCE_RECORD=1 pytest tests/prompts -q

Recorded against archetype fixtures only: a transcript embeds the full request,
so recording a dogfood run would commit this repo's own diffs into fixtures.
"""

from pathlib import Path

import pytest

from acceptance.benchmark.fixtures import materialize_archetype
from acceptance.change.diff import extract_change_set
from acceptance.config import DEFAULT_MODEL, ScopeExpansionPolicy
from acceptance.coverage.disposition import classify_dispositions
from acceptance.coverage.prompt import DiffRef
from acceptance.coverage.unrequested import UnrequestedChange, UnrequestedChangeKind
from acceptance.review_state import ChangeSet, DiffHunk, FileChange, Obligation, ObligationType
from tests.support import recorded_client

ARCHETYPES = Path(__file__).resolve().parents[1] / "fixtures" / "archetypes"


def _adjacent_edit_case(tmp_path: Path):
    """Archetype #8-risky-adjacent: the task asked only for `cancel_order`, but
    `ship_order` — existing, adjacent behaviour — also changed.

    `orders.py` is MODIFIED, so no deterministic fast-path claims it and the
    judgment genuinely reaches the model. (The `separable` sibling archetype
    adds a new file, which the pure-addition fast-path resolves without ever
    consulting the prompt, so it cannot test prompt quality.)
    """
    fixture = materialize_archetype(
        ARCHETYPES / "08-unrequested-change-risky-adjacent", tmp_path / "repo"
    )
    change_set = extract_change_set(fixture.repo_path, fixture.base_sha, fixture.head_sha)
    orders = next(f for f in change_set.files if f.path.endswith("orders.py"))

    obligations = [
        Obligation(
            id="cancel-order",
            description='Mark the order\'s status as "cancelled" and return True',
            type=ObligationType.REQUESTED_BEHAVIOR,
            importance="critical",
            explicit=True,
            observable_behavior="cancel_order sets status and returns True",
        )
    ]
    change = UnrequestedChange(
        kind=UnrequestedChangeKind.ADJACENT_BEHAVIOR,
        rationale="ship_order gained shipped_count tracking though only cancel_order was requested.",
        diff_refs=[DiffRef(file=orders.path, hunk_header=orders.hunks[0].header)],
    )
    return change, obligations, change_set


GPT_MINI = "openai/gpt-5.4-mini"
CLAUDE_SONNET = "anthropic/claude-sonnet-5"


@pytest.mark.parametrize(
    ("model", "policy"),
    [
        # The provider-agnosticism claim (M0.4), held to recorded evidence.
        (GPT_MINI, ScopeExpansionPolicy.LOOSE),
        (CLAUDE_SONNET, ScopeExpansionPolicy.STRICT),
        # The default model since #413, both ways. These are also the recordings
        # `test_corpus_mechanism.py` replays through `replaying_client()`, which
        # always asks the default.
        (DEFAULT_MODEL, ScopeExpansionPolicy.STRICT),
        (DEFAULT_MODEL, ScopeExpansionPolicy.LOOSE),
    ],
)
def test_an_added_key_that_leaves_existing_values_alone_is_not_risky(tmp_path, model, policy):
    """Archetype #8-risky-adjacent: `ship_order` gains a `shipped_count` key, and
    every existing field and the return value stay as they were. The risk prompt
    lists that as an ordinary edit, not risky under either policy (DR-485:
    risky means a level of risk that would surprise the user).

    GPT-mini still answers risky under STRICT, so that pairing is not asserted.
    The archetype's ground-truth label says risky; it predates the new meaning
    and is the owner's to revisit.

    The disposition does not move with the policy: `ship_order` is removable,
    so it is separable either way.
    """
    change, obligations, change_set = _adjacent_edit_case(tmp_path)

    result = classify_dispositions(
        [change], obligations, [], change_set, policy, recorded_client(model)
    )[0]

    assert result.decided_by == "model"  # no fast-path claimed it
    assert result.disposition.value == "separable"
    assert result.risky is False
    assert result.risk_rationale


_REWORDED_MESSAGE_HEADER = "@@ -20,7 +20,7 @@ def cancel_order(order):"
_REWORDED_MESSAGE_HUNK = """\
 def find_order(orders, order_id):
     for order in orders:
         if order["id"] == order_id:
             return order
-    raise KeyError(f"Order {order_id} not found")
+    raise KeyError(f"No order with id {order_id} exists")


"""


def _reworded_message_case():
    """A borderline change: an existing error message is reworded. Callers or
    tests that match on the text would notice; nothing else changes. An
    in-memory diff, so the recording embeds no repo's own code."""
    change_set = ChangeSet(
        base_revision="a",
        head_revision="b",
        files=[
            FileChange(
                path="orders.py",
                status="modified",
                category="source",
                hunks=[
                    DiffHunk(
                        header=_REWORDED_MESSAGE_HEADER,
                        old_start=20,
                        old_lines=7,
                        new_start=20,
                        new_lines=7,
                        content=_REWORDED_MESSAGE_HUNK,
                    )
                ],
            )
        ],
    )
    obligations = [
        Obligation(
            id="cancel-order",
            description='Mark the order\'s status as "cancelled" and return True',
            type=ObligationType.REQUESTED_BEHAVIOR,
            importance="critical",
            explicit=True,
            observable_behavior="cancel_order sets status and returns True",
        )
    ]
    change = UnrequestedChange(
        kind=UnrequestedChangeKind.ADJACENT_BEHAVIOR,
        rationale=(
            "find_order's not-found error message was reworded, though only "
            "cancel_order was requested."
        ),
        diff_refs=[DiffRef(file="orders.py", hunk_header=_REWORDED_MESSAGE_HEADER)],
    )
    return change, obligations, change_set


@pytest.mark.parametrize(
    ("policy", "expected_risky"),
    [(ScopeExpansionPolicy.STRICT, True), (ScopeExpansionPolicy.LOOSE, False)],
)
def test_the_policy_knob_moves_the_risk_judgment_on_a_borderline_change(policy, expected_risky):
    """STRICT lowers the bar (DR-485): a change to existing behavior the user
    would want to hear about is risky even when it is unlikely to break
    anything. LOOSE flags only what could plausibly break something. A reworded
    error message sits between the two.

    Same diff, same obligations, only the policy line differs, so the different
    labels are the knob's doing. An injected-response test could not check this.

    Default model only: GPT-mini answers not risky under both policies.
    """
    change, obligations, change_set = _reworded_message_case()

    result = classify_dispositions(
        [change], obligations, [], change_set, policy, recorded_client(DEFAULT_MODEL)
    )[0]

    assert result.decided_by == "model"
    assert result.risky is expected_risky
    assert result.risk_rationale
