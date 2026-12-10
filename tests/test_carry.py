"""The stage-agnostic carry rule (#251, #286).

#269 built carry-forward for decomposition; #251 was the second stage to need
it, so the rule moved into `acceptance.carry` and the stages consume it. These
tests cover the rule itself and that it names no stage. Decomposition's own
carry, and the tests of its wiring through the shared rule, left with the
per-requirement path (#466); defect enumeration and pair mapping still carry
through it.
"""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

import pytest

from acceptance import carry as shared_carry
from acceptance.carry import Decision, Refusal, carry_key, decide

CONTROLS = {
    "system_prompt": "you decompose task files",
    "response_schema": {"type": "object", "properties": {"obligations": {"type": "array"}}},
    "model": "openai/gpt-5.4-mini",
    "temperature": 0.0,
    "seed": 0,
    "stage_logic_version": 1,
}

REQUIREMENT_TEXT = "A carried obligation keeps its identifier."

# Computed with #269's payload — the decompose-specific one that named
# `requirement_text` directly, before the rule moved into `acceptance.carry`.
# Pinned as a literal rather than recomputed, because a test that recomputes it
# from the code under test would agree with any change that broke it.
KEY_269 = "8e27b8094d97e9b3c1a7c3133e9c6641981198dd2b7f530d7f1b35f1e79fba01"


def test_the_shared_key_spreads_a_stage_s_inputs_rather_than_nesting_them():
    """A stage naming `{"requirement_text": ...}` hashes exactly what #269's
    decompose-specific key hashed, so the payload shape has not moved."""
    assert (
        carry_key(**CONTROLS, inputs={"requirement_text": REQUIREMENT_TEXT})  # type: ignore[arg-type]
        == KEY_269
    )


def test_the_key_moves_when_the_unit_s_own_input_moves():
    assert carry_key(**CONTROLS, inputs={"requirement_text": "something else"}) != KEY_269  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "override",
    [
        {"model": "anthropic/claude-sonnet-5"},
        {"temperature": 0.7},
        {"seed": 42},
        {"stage_logic_version": 2},
        {"system_prompt": "a different instruction"},
        {"response_schema": {"type": "object", "properties": {}}},
    ],
)
def test_the_key_moves_when_any_determinism_control_moves(override):
    controls = {**CONTROLS, **override}
    assert carry_key(**controls, inputs={"requirement_text": REQUIREMENT_TEXT}) != KEY_269  # type: ignore[arg-type]


def test_a_unit_with_nothing_stored_is_not_carried():
    decision = decide("obligation-1", prior=None)

    assert not decision.carried
    assert decision.refusal is Refusal.NO_PRIOR


def test_a_unit_whose_stage_logic_moved_is_not_carried():
    decision = decide(
        "obligation-1", prior="stored", prior_key="k", current_key="k", stage_logic_matches=False
    )

    assert not decision.carried
    assert decision.refusal is Refusal.STAGE_LOGIC_MOVED


def test_a_unit_whose_request_would_differ_is_not_carried():
    decision = decide("obligation-1", prior="stored", prior_key="old", current_key="new")

    assert not decision.carried
    assert decision.refusal is Refusal.REQUEST_MOVED


def test_a_stage_can_refuse_a_carry_whose_key_still_matches():
    """The fourth check exists because only the stage can make it — decompose
    uses it for an obligation quoting text its requirement no longer has."""
    decision = decide(
        "obligation-1", prior="stored", prior_key="k", current_key="k", still_applies=False
    )

    assert not decision.carried
    assert decision.refusal is Refusal.NOT_APPLICABLE


def test_a_unit_passing_every_check_is_carried_with_its_stored_result():
    decision = decide("obligation-1", prior="stored", prior_key="k", current_key="k")

    assert decision.carried
    assert decision.refusal is None
    assert decision.prior == "stored"


def test_a_missing_prior_is_reported_as_missing_rather_than_as_a_key_mismatch():
    """Refusals are ordered most-fundamental-first, so a reader is told the
    useful thing when more than one holds."""
    decision = decide("obligation-1", prior=None, prior_key=None, current_key="new")

    assert decision.refusal is Refusal.NO_PRIOR


# A stage the rule must not know about. Split on `_` and matched as whole words,
# so `stage_logic_version` passes — the rule may speak of *a* stage generically,
# it just may not name a particular one.
STAGE_VOCABULARY = frozenset(
    {
        "requirement",
        "requirements",
        "obligation",
        "obligations",
        "criterion",
        "criteria",
        "evidence",
        "decompose",
        "decomposition",
        "coverage",
        "mapping",
        "discrimination",
        "recommendation",
        "declaration",
        "verdict",
    }
)

STAGE_PACKAGES = frozenset({"requirement", "evidence", "coverage", "change"})


def _names_a_stage(name: str) -> bool:
    return bool(set(name.lower().split("_")) & STAGE_VOCABULARY)


def test_the_shared_rule_imports_nothing_from_a_stage():
    """The rule is stated in one place that names no stage — checked first on its
    imports, because a module that reaches into `requirement/` or `evidence/` has
    a stage baked into it whatever its parameters are called."""
    tree = ast.parse(Path(shared_carry.__file__).read_text(encoding="utf-8"))

    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
        elif isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)

    offenders = {
        module
        for module in imported
        if module.split(".")[:1] == ["acceptance"]
        and module.split(".")[1:2]
        and module.split(".")[1] in STAGE_PACKAGES
    }

    assert not offenders, f"the shared rule imports from a stage: {sorted(offenders)}"


def test_no_name_in_the_shared_rule_s_api_names_a_stage():
    """The second half of the same claim: the rule's own vocabulary. A parameter
    called `requirement_text` or a refusal called `OBLIGATION_MOVED` would put a
    stage back into the rule without any import to show for it."""
    names = {field for field in Decision.__dataclass_fields__}
    names |= {member.name for member in Refusal}
    names |= {str(member.value) for member in Refusal}
    for function in (decide, carry_key):
        names |= set(inspect.signature(function).parameters)

    offenders = {name for name in names if _names_a_stage(name)}

    assert not offenders, f"the shared rule's API names a stage: {sorted(offenders)}"
