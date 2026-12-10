"""Which defect types the enumerator is walked through, per obligation type.

The contents were `docs/DR-313-defect-taxonomy.md`; the reasoning for the shape
is DR-312's resolved question 4. Since DR-437 replaced the ten obligation types
with four, only the four general failure modes (`CORE`) remain: a
`requested_behavior` obligation's type says only that it is a behaviour, not
which kind, so no type-specific entry applies. The per-type pairs the ten types
added were removed with them (#466). The `DefectType` values they named stay,
because benchmark labels and stored reviews still use them.

**Three obligation types get no checklist, and that is not the same as an empty
one.** A constraint and a scope exclusion are owed no test, and a test
deliverable is *about* a test, which the enumerator may never see (DR-313
decision 2, the #252 mitigation). `enumerable` is the predicate; an obligation
it rejects gets no defect set at all, which downstream must keep distinct from
an empty set.
"""

from __future__ import annotations

from acceptance.review_state import DefectType, ObligationType

__all__ = ["CHECKLIST", "CORE", "DESCRIPTIONS", "checklist_for", "enumerable"]

# Walked for every enumerable obligation type, whatever it is.
CORE: tuple[DefectType, ...] = (
    DefectType.QUALIFIER_IGNORED,
    DefectType.CONDITION_INVERTED,
    DefectType.SCOPE_TOO_NARROW,
    DefectType.NOT_WIRED,
)

# The obligation types defects are enumerated for. A type absent here is one
# `enumerable` rejects.
_ENUMERATED: tuple[ObligationType, ...] = (ObligationType.REQUESTED_BEHAVIOR,)

# What each type means, rendered into the enumerator's prompt. A checklist of
# bare slugs is a list of words to pattern-match; a checklist of sentences is
# something to walk. `OTHER` is described where the prompt introduces it, since
# what it means is "none of the above" rather than a failure of its own.
DESCRIPTIONS: dict[DefectType, str] = {
    DefectType.QUALIFIER_IGNORED: (
        "the behaviour is implemented but a qualifier the obligation states — "
        "only, at most, when X, except Y — is not honoured"
    ),
    DefectType.CONDITION_INVERTED: "a guard or comparison runs the wrong way round",
    DefectType.SCOPE_TOO_NARROW: (
        "the behaviour holds for some of the inputs the obligation covers but not all of them"
    ),
    DefectType.NOT_WIRED: (
        "the logic exists and is correct, but nothing on the delivered path calls it"
    ),
}

CHECKLIST: dict[ObligationType, tuple[DefectType, ...]] = {
    obligation_type: CORE for obligation_type in _ENUMERATED
}


def enumerable(obligation_type: ObligationType) -> bool:
    """Whether defects are enumerated for an obligation of this type at all.

    True only for `REQUESTED_BEHAVIOR` (DR-437, DR-313 decision 2). The caller
    must record *no set* for these rather than an empty one: an empty set means
    "looked, found no plausible static defect, here is why", and claiming that
    about an obligation the stage never examined would be a false negative
    wearing a reason.
    """
    return obligation_type in CHECKLIST


def checklist_for(obligation_type: ObligationType) -> tuple[DefectType, ...]:
    """The defect types walked for this obligation type, core entries first.

    Empty for a type `enumerable` rejects, so a caller that skips the predicate
    gets an empty checklist rather than a silently core-only one.
    """
    return CHECKLIST.get(obligation_type, ())
