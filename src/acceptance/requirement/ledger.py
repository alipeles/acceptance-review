"""The run ledger: what each run decided, so a later run can carry it (#269).

A run records the judgements a later run may reuse rather than ask again: the
merge decisions linking made (#269), the defect sets enumeration produced (#313)
and the pair verdicts pair mapping reached (#314). Each is keyed on content, so
a later run takes only what still applies. `--continue <run id>` names the run
to read.

It used to hold each requirement's obligations as well, so a continued run
could carry the decomposition of every requirement whose text was unchanged.
That per-requirement carry left with the per-requirement path (#466). Since
#443 it holds the run's claims instead — each unit of the mandate and the
decision about it — so a continued run asks only about the units it has not
seen, and the obligation set the run ended with, so the next run can report
what changed. Synthesis is never carried; it re-runs over the claims.

**Why a ledger and not the review store.** `ReviewStore` writes one file per
reviewed revision and overwrites it in place, and an uncommitted run stores under
the literal `<working-tree>` — so the Gate 1 loop keeps no history there.
`decompose` also never constructs a `Review`, so there is no review to read on
that path.

**Append-only, one file per run.** Several worktrees run concurrently in this
repository, and a single shared file would have several writers. It lives outside
`.acceptance/cache/` so that clearing the cache cannot take it — DR-259 lost two
runs that way.

**No wall-clock reaches review state.** `Review` deliberately carries no
timestamp: it would break the byte-identical guarantee (M0.5), which is why
ordering came from git ancestry instead. Ordering lives here, where byte
stability is not claimed, and is never read back as an input to a review.

**Identity is a parent pointer, not a shared lineage id.** Each run mints its own
`run_id` and records the run it continues as `parent_run_id`. A lineage is the
transitive closure of those pointers, derived rather than stored.

An entry written before #466 carries per-requirement fields this model no longer
has, so it does not parse, and `read_if_present` treats it as absent: the run
continues nothing and asks afresh, the conservative direction.
"""

from __future__ import annotations

import hashlib
import secrets
from pathlib import Path

from pydantic import Field

from acceptance.model_base import PersistableModel
from acceptance.review_state import (
    ClaimSet,
    DefectSet,
    Obligation,
    PairVerdict,
)
from acceptance.serialization import canonical_json

DEFAULT_LEDGER_ROOT = Path(".acceptance/ledger")


def obligation_fingerprint(obligation: Obligation) -> str:
    """What makes an obligation the same obligation, for a merge decision.

    The triple `rerun.py::_linking_inputs` already compares — id, description,
    observable behaviour — because those are exactly the fields the linking prompt
    shows the model. Two obligations with the same triple were shown identically,
    so the answer that came back is still the answer to this question. A field the
    prompt never renders cannot change the verdict and is deliberately not here.
    """
    payload = {
        "id": obligation.id,
        "description": obligation.description,
        "observable_behavior": obligation.observable_behavior,
    }
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


class MergeDecision(PersistableModel):
    """One answered "are these the same requirement?" pair.

    Keyed by the two obligations' fingerprints rather than their ids, and stored
    sorted, so the decision is about the two obligations rather than about the
    order they happened to be enumerated in. Pair ids cannot be used: they are
    positional (`pair-0007`), assigned before filtering, so carrying one
    obligation forward renumbers every pair after it.
    """

    left: str
    right: str
    same_requirement: bool

    @classmethod
    def between(cls, left: Obligation, right: Obligation, same_requirement: bool) -> MergeDecision:
        pair = sorted((obligation_fingerprint(left), obligation_fingerprint(right)))
        return cls(left=pair[0], right=pair[1], same_requirement=same_requirement)

    @property
    def key(self) -> tuple[str, str]:
        return (self.left, self.right)


class LedgerEntry(PersistableModel):
    """One run's record. Written once, never rewritten."""

    run_id: str
    parent_run_id: str | None = None
    task_digest: str = ""
    merge_decisions: list[MergeDecision] = Field(default_factory=list)
    # The defect sets this run enumerated, so `--continue` carries them (#313).
    # Empty on a `decompose` run, which has no change set and therefore nothing
    # to enumerate against — and empty on every entry written before #313, which
    # reads as "nothing to carry" and re-enumerates. That is the conservative
    # direction, the same one an absent `evidence_carry_key` takes.
    #
    # Keyed on obligation TEXT inside each set rather than on its position here,
    # so a run that renamed an obligation still finds its set.
    defect_sets: list[DefectSet] = Field(default_factory=list)
    # The (defect, test) verdicts this run judged, so `--continue` carries them
    # (#314). Empty on a `decompose` run and on every entry written before #314,
    # both of which read as "nothing to carry" and re-judge — the same
    # conservative direction `defect_sets` takes.
    #
    # Keyed inside each verdict on the defect's CONTENT and the test's id, not on
    # position here and not on the defect id: defect ids are composed from the
    # obligation id, so rewording a requirement moves every id beneath it and a
    # position-keyed carry would hand a verdict to the wrong pair.
    pair_verdicts: list[PairVerdict] = Field(default_factory=list)
    # The run's claims, every unit and its decision included, so `--continue`
    # carries each unit's decision instead of asking again (#443). `None` on an
    # entry written before #443, which reads as "nothing to carry": every unit
    # is asked about, the conservative direction the fields above take.
    claim_set: ClaimSet | None = None
    # `claims.py::unit_carry_key` as it stood when those decisions were made. A
    # different key today — another model, seed, prompt or stage logic — carries
    # none of them.
    claim_carry_key: str = ""
    # The obligation set the run ended with, after linking, so a later run can
    # report what it added, removed or reworded since this one (#443). Read
    # with `claim_set`, because an obligation cites claims by this run's ids.
    obligations: list[Obligation] = Field(default_factory=list)

    def decisions_by_pair(self) -> dict[tuple[str, str], bool]:
        """Every merge decision this run holds, keyed by fingerprint pair."""
        return {decision.key: decision.same_requirement for decision in self.merge_decisions}


def new_run_id() -> str:
    """A fresh run identifier.

    Random, not derived from content: two runs over identical input are two runs,
    and the ledger has to be able to tell them apart to stay append-only. This is
    also exactly why a run id must never reach `Review` — see `LedgerEntry`.
    """
    return secrets.token_hex(8)


class LedgerStore:
    """Append-only run records under `root`, one file per run."""

    def __init__(self, root: Path | str = DEFAULT_LEDGER_ROOT) -> None:
        self.root = Path(root)

    def path_for(self, run_id: str) -> Path:
        return self.root / f"{run_id}.json"

    def write(self, entry: LedgerEntry) -> Path:
        """Write one run's record.

        Refuses to overwrite. The append-only property is what lets a later
        feature count how many runs a decomposition took to settle, and it is
        worth an error rather than a silent clobber — a run id collision means
        something minted one twice, which is a bug worth hearing about.
        """
        path = self.path_for(entry.run_id)
        if path.exists():
            raise FileExistsError(f"ledger entry already written for run {entry.run_id}")
        self.root.mkdir(parents=True, exist_ok=True)
        path.write_text(canonical_json(entry.to_dict()) + "\n", encoding="utf-8")
        return path

    def read(self, run_id: str) -> LedgerEntry:
        path = self.path_for(run_id)
        if not path.exists():
            raise FileNotFoundError(f"no ledger entry for run {run_id}")
        import json

        return LedgerEntry.from_dict(json.loads(path.read_text(encoding="utf-8")))

    def read_if_present(self, run_id: str | None) -> LedgerEntry | None:
        """The continued run's record, or None.

        None means no carry-forward, which is today's behaviour exactly. The
        default is fresh and the failure mode of the default is lost work, never
        imported work — so an unreadable or absent prior is not an error here.
        """
        if not run_id:
            return None
        try:
            return self.read(run_id)
        except (FileNotFoundError, ValueError):
            return None
