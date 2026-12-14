"""A defect the delivered code already has is shown as such, not as survived (#524).

The mutation stage records `already_present` when it finds the code already
behaves the way a defect describes. The rating still counts that defect as not
killed, and nothing here changes that; what changes is how the read layer, the
terminal text and the viewer name it: `in_code`, "already in the code", with
the reason and the line the claim rests on, in the defects step and again under
the obligation's code evidence.

The run is the committed fixture check, copied and with one attempt rewritten
to `already_present`, so the read layer derives the state from a saved stage
output exactly as it would on a real run.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from acceptance.evidence_tier import EvidenceTier
from acceptance.mutation.attempt import MutationAttempt, MutationOutcomeKind
from acceptance.obligation_text import render
from acceptance.review_state import Defect, DefectType, PairVerdict
from acceptance.runs import DefectState, DefectTrace, Runs, defect_state

REPO = Path(__file__).resolve().parents[1]
FIXTURE = REPO / "tests" / "fixtures" / "run-records" / "runs" / "20261209-fixture-check"
RUN = FIXTURE.name
OBLIGATION = "equal-payments"
IN_CODE = "equal-payments/wrong-amount"
STATIC = REPO / "src" / "acceptance" / "viewer" / "static"
FORMAT_JS = STATIC / "js" / "screens" / "obligation-format.js"
STAGE_JS = STATIC / "js" / "screens" / "stage-format.js"
HARNESS = Path(__file__).resolve().parent / "viewer_call_format_harness.mjs"
STAGE_HARNESS = Path(__file__).resolve().parent / "viewer_stage_format_harness.mjs"
REASON = "line 2 divides without interest, so every payment is too small"

_DEFECT = Defect(
    id=IN_CODE,
    obligation_id=OBLIGATION,
    type=DefectType.OTHER,
    description="The payment amount is wrong.",
)


def _already_present() -> MutationAttempt:
    return MutationAttempt(
        defect_id=IN_CODE,
        outcome=MutationOutcomeKind.ALREADY_PRESENT,
        reason=REASON,
    )


# --- the read layer's state -----------------------------------------------------


def test_an_already_present_defect_is_in_the_code():
    trace = DefectTrace(defect=_DEFECT, attempts=[_already_present()])
    assert defect_state(trace) is DefectState.IN_CODE


def test_a_kill_still_wins():
    """The rating counts a kill whatever else is recorded, and so does the state."""
    verdict = PairVerdict(
        defect_id=IN_CODE, test_id="t", kills=True, reason="", tier=EvidenceTier.STATIC
    )
    trace = DefectTrace(defect=_DEFECT, attempts=[_already_present()], verdicts=[verdict])
    assert defect_state(trace) is DefectState.KILLED


def test_without_the_attempt_it_is_survived_as_before():
    verdict = PairVerdict(
        defect_id=IN_CODE, test_id="t", kills=False, reason="", tier=EvidenceTier.STATIC
    )
    assert defect_state(DefectTrace(defect=_DEFECT, verdicts=[verdict])) is DefectState.SURVIVED


# --- one run, end to end ----------------------------------------------------------


@pytest.fixture(scope="module")
def runs_root(tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("runs")
    shutil.copytree(FIXTURE, root / RUN)
    path = root / RUN / "outputs" / "execution-tier.json"
    saved = json.loads(path.read_text())
    for attempt in saved["output"]["attempts"]:
        if attempt["defect_id"] == IN_CODE:
            attempt.update(
                outcome="already_present",
                reason=REASON,
                descriptor=None,
                tests_run=[],
                repair={
                    "path": "loan.py",
                    "region_label": "loan.py#0",
                    "start_line": 2,
                    "end_line": 2,
                    "original": "    payment = principal / months\n",
                    "replacement": "    payment = principal * rate / months\n",
                },
                repair_corroboration="no_test_pins_expected",
                candidate_used=None,
            )
    path.write_text(json.dumps(saved, indent=1, sort_keys=True))
    return root


@pytest.fixture(scope="module")
def detail(runs_root) -> dict:
    return Runs(root=runs_root).obligation(RUN, OBLIGATION).model_dump(mode="json")


def test_the_read_layer_gives_it_its_own_state(detail):
    states = {d["defect_id"]: d["state"] for d in detail["defects"]}
    assert states[IN_CODE] == "in_code"
    # The rating is read as stored: still one of two killed.
    assert detail["rating"]["covered_defects"] == 1
    assert detail["rating"]["enumerated_defects"] == 2


def test_the_text_names_it_in_the_defects_and_under_the_code_evidence(runs_root):
    view = Runs(root=runs_root).obligation(RUN, OBLIGATION)
    text = render(view)
    flat = " ".join(text.split())
    assert "2 defects listed: 1 killed · 1 already in the code" in flat
    assert "wrong-amount · other: ALREADY IN THE CODE" in flat
    assert "the delivered code has this defect; no test could kill it" in flat
    assert "Not killed: wrong-amount (already in the code)." in flat
    assert "(survived)" not in flat
    coverage = flat.split("5. Is the behaviour implemented", 1)[1]
    assert f"Defects the delivered code already has (step 3): - wrong-amount: {REASON}" in coverage
    assert "at loan.py line 2: payment = principal / months" in coverage
    assert render(Runs(root=runs_root).obligation(RUN, OBLIGATION)) == text


def _node() -> str:
    node = shutil.which("node")
    if node is None:
        if os.environ.get("CI"):
            pytest.fail("CI must run the viewer formatting tests; no `node` on PATH")
        pytest.skip("no `node` on PATH")
    return node


def _harness(module: Path, value, function: str) -> dict:
    out = subprocess.run(
        [_node(), str(HARNESS), str(module), function],
        input=json.dumps(value),
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "TZ": "UTC"},
    )
    return json.loads(out.stdout)


def test_the_viewer_shows_it_as_in_the_code_not_survived(detail):
    out = _harness(FORMAT_JS, detail, "screen")
    steps = {s["n"]: s for s in out["screen"]["steps"]}
    defects = steps[3]["body"]
    assert defects["summary"] == "2 defects listed: 1 killed · 1 already in the code"
    row = next(r for r in defects["rows"] if r["id"] == IN_CODE)
    assert row["state"] == "in_code"
    assert row["stateLabel"] == "already in the code"
    assert row["stateNote"] == "the delivered code has this defect; no test could kill it"
    [check] = [c for c in row["checks"] if c["kind"] == "in-code"]
    assert check["result"] == "already in the code"
    assert REASON in check["text"]
    assert "At loan.py line 2: payment = principal / months" in check["text"]
    assert steps[4]["body"]["gap"].endswith("Not killed: wrong-amount (already in the code).")
    verdict = out["screen"]["header"]["verdict"]["text"]
    assert "1 is already in the code" in verdict
    coverage = steps[5]["body"]
    assert coverage["inCode"] == [
        {
            "id": IN_CODE,
            "short": "wrong-amount",
            "reason": REASON,
            "where": "loan.py line 2",
            "quote": "payment = principal / months",
        }
    ]
    # Every field the screen read is in the JSON it was given.
    missing = []
    for path in out["accessed"]:
        obj = detail
        for part in path.split("."):
            if isinstance(obj, list):
                obj = obj[int(part)]
            elif isinstance(obj, dict) and part in obj:
                obj = obj[part]
            else:
                missing.append(path)
                break
    assert missing == []


def test_the_stage_screen_counts_it_on_its_own(runs_root):
    detail = Runs(root=runs_root).stage(RUN, "defect enumeration").model_dump(mode="json")
    out = subprocess.run(
        [_node(), str(STAGE_HARNESS), str(STAGE_JS)],
        input=json.dumps({"detail": detail, "states": []}),
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "TZ": "UTC"},
    )
    view = json.loads(out.stdout)["screen"]["produced"]["defects"]
    row = next(r for r in view["rows"] if r["obligation"] == OBLIGATION)
    assert (row["killed"], row["inCode"], row["survived"]) == (1, 1, 0)
    item = next(i for i in row["items"] if i["id"] == IN_CODE)
    assert item["outcome"] == "already in the code"


def test_the_css_marks_it_with_a_sign_not_only_a_colour():
    css = (STATIC / "app.css").read_text()
    for selector in (".defect-state-in_code::before", ".outcome-already-in-the-code::before"):
        assert f"{selector} {{ content:" in css, selector
