"""What a continued run's obligation set changed since the run it continues (#443).

`docs/decomposition-redesign.md` §8: claims are the stable layer and synthesis
re-runs over them every time, so the difference between two runs' obligation
sets is synthesis's instability, and a continued run reports it — each added,
removed or reworded obligation with the claims it cites, so the cause can be
seen.

**How two obligations are matched.** By what they say, then by what supports
them, and nothing looser:

1. the same description and observable behaviour — the two fields every later
   stage is shown, and what defect enumeration already carries on — is the same
   obligation, whatever its id;
2. otherwise, the same non-empty set of supporting claims is the same
   obligation reworded. "The same claim" is decided by aligning the two runs'
   claims in document order on their text (`difflib`): an unchanged claim is
   the same claim wherever it now sits, since a line added above renumbers
   every claim below without changing any; and a claim edited in place — one
   old claim replaced by one new claim between unchanged neighbours — is the
   same claim edited, so the obligation built on a line the mandate reworded
   shows as reworded rather than as removed and added;
3. anything left over is removed (in the continued run only) or added (in this
   run only).

A synthesis that splits one obligation in two, or merges two, shows as removals
and additions rather than as a rewording, because no pairing of a split is
more right than another. That is the honest reading: the set changed shape.

Ids are reported in each run's own numbering. A removed obligation's claim ids
are the continued run's; every other entry's are this run's.
"""

from __future__ import annotations

from difflib import SequenceMatcher
from typing import Literal

from pydantic import Field

from acceptance.model_base import PersistableModel
from acceptance.requirement.ledger import LedgerEntry
from acceptance.requirement.spans import normalise
from acceptance.review_state import ClaimSet, Obligation

__all__ = [
    "ObligationChange",
    "ObligationChanges",
    "changes_since",
    "compare_obligations",
    "render_changes",
]


class ObligationChange(PersistableModel):
    """One obligation added, removed or reworded between two runs."""

    kind: Literal["added", "removed", "reworded"]
    obligation_id: str
    description: str
    claim_ids: list[str] = Field(default_factory=list)
    # Set on a rewording only: the continued run's id and text for it.
    previous_id: str | None = None
    previous_description: str | None = None


class ObligationChanges(PersistableModel):
    """Every change, added first, then removed, then reworded."""

    added: list[ObligationChange] = Field(default_factory=list)
    removed: list[ObligationChange] = Field(default_factory=list)
    reworded: list[ObligationChange] = Field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not (self.added or self.removed or self.reworded)


def compare_obligations(
    previous: list[Obligation],
    previous_claims: ClaimSet,
    current: list[Obligation],
    current_claims: ClaimSet,
) -> ObligationChanges:
    """The obligations `current` added, removed or reworded relative to `previous`.

    Deterministic: both lists are walked in their own order, so the same two
    runs always yield the same report.
    """
    left = list(previous)
    right = list(current)

    # 1. Same text: unchanged, whatever the id.
    unmatched_right: list[Obligation] = []
    for obligation in right:
        twin = next((o for o in left if _text(o) == _text(obligation)), None)
        if twin is None:
            unmatched_right.append(obligation)
        else:
            left.remove(twin)

    # 2. Same supporting claims, different text: reworded. Support is named in
    # the continued run's claim ids, this run's mapped onto them.
    same_claim = _align(previous_claims, current_claims)
    itself = {claim.id: claim.id for claim in previous_claims.claims}
    reworded: list[ObligationChange] = []
    added_side: list[Obligation] = []
    for obligation in unmatched_right:
        support = _support(obligation, current_claims, same_claim)
        twin = (
            next((o for o in left if _support(o, previous_claims, itself) == support), None)
            if support
            else None
        )
        if twin is None:
            added_side.append(obligation)
            continue
        left.remove(twin)
        reworded.append(
            ObligationChange(
                kind="reworded",
                obligation_id=obligation.id,
                description=obligation.description,
                claim_ids=_claim_ids(obligation),
                previous_id=twin.id,
                previous_description=twin.description,
            )
        )

    return ObligationChanges(
        added=[
            ObligationChange(
                kind="added",
                obligation_id=o.id,
                description=o.description,
                claim_ids=_claim_ids(o),
            )
            for o in added_side
        ],
        removed=[
            ObligationChange(
                kind="removed",
                obligation_id=o.id,
                description=o.description,
                claim_ids=_claim_ids(o),
            )
            for o in left
        ],
        reworded=reworded,
    )


def changes_since(
    prior: LedgerEntry | None, claim_set: ClaimSet, obligations: list[Obligation]
) -> ObligationChanges | None:
    """The change since the continued run, or None when there is nothing to compare.

    None when no run was continued, and when the continued run's entry predates
    #443 and so recorded no claims: an empty report there would claim the two
    sets agree, which nobody checked.
    """
    if prior is None or prior.claim_set is None:
        return None
    return compare_obligations(prior.obligations, prior.claim_set, obligations, claim_set)


def render_changes(changes: ObligationChanges) -> str:
    """The change list as a reader sees it, one block per obligation."""
    counts = (
        f"{len(changes.added)} added, {len(changes.removed)} removed, "
        f"{len(changes.reworded)} reworded"
    )
    if changes.empty:
        return "Obligation changes since the continued run: none\n"
    lines = [f"Obligation changes since the continued run: {counts}"]
    for change in changes.added:
        lines.append(f"  added     {change.obligation_id}: {change.description}")
        lines.append(f"            claims: {_ids(change.claim_ids)}")
    for change in changes.removed:
        lines.append(f"  removed   {change.obligation_id}: {change.description}")
        lines.append(f"            claims in the continued run: {_ids(change.claim_ids)}")
    for change in changes.reworded:
        lines.append(f"  reworded  {change.obligation_id} (was {change.previous_id})")
        lines.append(f"            was: {change.previous_description}")
        lines.append(f"            now: {change.description}")
        lines.append(f"            claims: {_ids(change.claim_ids)}")
    return "\n".join(lines) + "\n"


def _text(obligation: Obligation) -> tuple[str, str]:
    return (obligation.description, obligation.observable_behavior)


def _align(previous: ClaimSet, current: ClaimSet) -> dict[str, str]:
    """This run's claim id -> the continued run's id for the same claim.

    The two claim lists are aligned in document order on their normalised text.
    An unchanged claim maps to its earlier self; in a run of claims replaced
    between unchanged neighbours, they pair one for one in order, so a line
    edited in place maps to the line it was. A claim left over is new, and maps
    to nothing.
    """
    old = [normalise(c.text) for c in previous.claims]
    new = [normalise(c.text) for c in current.claims]
    mapping: dict[str, str] = {}
    matcher = SequenceMatcher(None, old, new, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag not in ("equal", "replace"):
            continue
        for offset in range(min(i2 - i1, j2 - j1)):
            mapping[current.claims[j1 + offset].id] = previous.claims[i1 + offset].id
    return mapping


def _support(
    obligation: Obligation, claims: ClaimSet, same_claim: dict[str, str]
) -> tuple[str, ...]:
    """The continued run's ids for the claims the obligation cites, sorted.

    A cited id with no counterpart contributes nothing — neither a claim new in
    this run nor a reference the claim set cannot resolve — so it can never
    make two obligations look alike.
    """
    known = {claim.id for claim in claims.claims}
    ids = [
        same_claim[reference.id]
        for reference in obligation.claims
        if reference.kind == "claim" and reference.id in known and reference.id in same_claim
    ]
    return tuple(sorted(ids))


def _claim_ids(obligation: Obligation) -> list[str]:
    return [reference.id for reference in obligation.claims if reference.kind == "claim"]


def _ids(ids: list[str]) -> str:
    return ", ".join(ids) if ids else "(none)"
