"""Prompt-quality test for defect enumeration, over REAL recorded responses (#493).

The defects this stage lists are the yardstick the tests are measured against:
a later step asks, for each one, whether the tests would catch it. Before #493
the prompt invited the model to judge the delivered code instead, so a small,
plainly correct implementation got no defects at all, every obligation was
rated `no_plausible_defect`, and tests that only asserted a value came back
were never measured.

The case is an in-memory diff of the same kind: a correct `apply_coupon` and a
test file that asserts nothing about amounts. A transcript embeds the full
request, so the diff is written here rather than taken from any real project.

Record with `ACCEPTANCE_RECORD=1`; see `test_disposition_prompt.py`.
"""

from __future__ import annotations

import json

from acceptance.defects.enumeration import enumerate_defects
from acceptance.review_state import ChangeSet, DiffHunk, FileChange, Obligation, ObligationType
from tests.support import RECORDED_TRANSCRIPTS, recorded_client

_COUPON_HUNK = """\
+COUPONS = {
+    "SAVE10": ("percent", Decimal("10")),
+    "FLAT5": ("fixed", Decimal("5.00")),
+}
+
+
+def apply_coupon(subtotal: Decimal, code: str) -> Decimal:
+    \"\"\"Return the amount the coupon takes off the subtotal.\"\"\"
+    key = code.strip().upper()
+    if key not in COUPONS:
+        raise ValueError(f"unknown coupon code: {code}")
+    kind, value = COUPONS[key]
+    if kind == "percent":
+        amount = to_money(subtotal * value / Decimal("100"))
+    else:
+        amount = to_money(value)
+    return min(amount, to_money(subtotal))
"""

# Weak on purpose: each asserts only that a value comes back. The stage must
# never see this file (the #252 guard); it is here so the case is the real
# shape, a correct implementation with weak tests, and so the test below can
# show the file never reached the request.
_WEAK_TESTS_HUNK = """\
+def test_save10_returns_something():
+    assert apply_coupon(Decimal("40.00"), "SAVE10") is not None
+
+
+def test_flat5_returns_a_decimal():
+    assert isinstance(apply_coupon(Decimal("40.00"), "FLAT5"), Decimal)
"""


def _hunk(content: str, new_lines: int) -> DiffHunk:
    return DiffHunk(
        header=f"@@ -20,0 +21,{new_lines} @@",
        old_start=20,
        old_lines=0,
        new_start=21,
        new_lines=new_lines,
        content=content,
    )


def _change_set() -> ChangeSet:
    return ChangeSet(
        base_revision="a",
        head_revision="b",
        files=[
            FileChange(
                path="shop/discounts.py",
                status="modified",
                category="source",
                hunks=[_hunk(_COUPON_HUNK, 17)],
            ),
            FileChange(
                path="tests/test_shop_coupons.py",
                status="added",
                category="test",
                hunks=[_hunk(_WEAK_TESTS_HUNK, 6)],
            ),
        ],
    )


def _obligation(obligation_id: str, description: str, observable: str) -> Obligation:
    return Obligation(
        id=obligation_id,
        description=description,
        type=ObligationType.REQUESTED_BEHAVIOR,
        importance="normal",
        explicit=True,
        observable_behavior=observable,
    )


_OBLIGATIONS = [
    _obligation(
        "save10-percent",
        "The code SAVE10 takes 10% off the subtotal.",
        "apply_coupon(Decimal('40.00'), 'SAVE10') returns Decimal('4.00').",
    ),
    _obligation(
        "capped-at-subtotal",
        "A coupon never takes off more than the subtotal.",
        "apply_coupon(Decimal('3.00'), 'FLAT5') returns Decimal('3.00').",
    ),
    _obligation(
        "unknown-code-raises",
        "An unknown coupon code raises ValueError.",
        "apply_coupon(Decimal('40.00'), 'BOGUS') raises ValueError.",
    ),
]


def test_a_correct_implementation_still_gets_the_defects_its_tests_must_rule_out():
    """Each obligation of a correct `apply_coupon` gets at least one defect.

    Before #493 the model judged the code correct and returned none, with a
    reason like "the criterion is met by the delivered shape". This would fail
    on that answer: an empty set here is the defect.
    """
    sets = enumerate_defects(_OBLIGATIONS, _change_set(), recorded_client())

    assert [s.obligation_id for s in sets] == [o.id for o in _OBLIGATIONS]
    for defect_set in sets:
        assert defect_set.defects, (defect_set.obligation_id, defect_set.reason)
        assert defect_set.reason == ""
        for defect in defect_set.defects:
            # Every defect names the failure and the two behaviours that tell
            # it apart, which is what makes it a yardstick rather than filler.
            assert defect.description
            assert defect.expected_behavior != defect.defective_behavior


def test_the_recorded_requests_never_carried_the_test_file():
    """The #252 guard, checked on what was actually sent rather than on the
    filter alone: no enumeration recording contains the weak test file."""
    recordings = [
        json.loads(path.read_text())
        for path in sorted(RECORDED_TRANSCRIPTS.glob("*.json"))
        if json.loads(path.read_text())["request"]["response_schema"]["name"] == "_Enumeration"
    ]

    assert len(recordings) == len(_OBLIGATIONS)
    for record in recordings:
        request = json.dumps(record["request"])
        assert "apply_coupon" in request
        assert "test_shop_coupons" not in request
        assert "returns_something" not in request
