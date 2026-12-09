"""What each model call was asked about (#454).

The run record says which stage issued a call. This says what the call was
ABOUT: the obligations, defects, tests, claims or other items its request
covered. With it, a reader can go from an obligation to every call that judged
it, and from a call to the items it covered, without reading the request.

Every call site hands a `CallSubjects` to `ModelClient.complete`, `embed` or
`replay_or_run`. The client puts it on the observed call record (and so in the
run directory's `calls.jsonl`) and NEVER in the request: subjects cannot change
an answer, and in the request they would move every stage's recording key.

A batched call lists every item in its batch. A call that surveys a whole input
rather than a list of items says so with `whole`, rather than listing nothing:
unit classification and synthesis read the whole mandate; coverage
classification, unrequested-change detection and declaration comparison read
the whole change. Such a call may still list the items it was given.

Nothing here enters review state or the report, for `run_record`'s reason.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, model_validator


class SubjectKind(str, Enum):
    """The kind of item a call was asked about."""

    OBLIGATION = "obligation"
    DEFECT = "defect"
    TEST = "test"
    # A claim built from one unit of the mandate (`requirement/claims.py`).
    CLAIM = "claim"
    # A requirement of the parsed task file, on the per-requirement
    # decomposition path that `check` and `decompose` no longer run.
    REQUIREMENT = "requirement"
    OPEN_QUESTION = "open question"
    # A changed hunk, named `path#hunk header`. An unrequested change has no id
    # of its own, so the disposition call about it names the hunks it covers.
    HUNK = "hunk"


class WholeInput(str, Enum):
    """The whole input a call surveyed, when it was not asked about a list."""

    MANDATE = "mandate"
    CHANGE = "change"


class Subject(BaseModel):
    """One item a call was asked about."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: SubjectKind
    id: str


class CallSubjects(BaseModel):
    """Everything one call was asked about.

    Never empty: a call is about something. `whole` names an input the call
    surveyed as a whole; `items` the ids it was given, in the order its request
    gave them, without repeats.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    whole: WholeInput | None = None
    items: tuple[Subject, ...] = ()

    @model_validator(mode="after")
    def _about_something(self) -> CallSubjects:
        if self.whole is None and not self.items:
            raise ValueError(
                "a call's subjects name at least one item, or the whole input it surveyed"
            )
        return self

    @classmethod
    def of(
        cls,
        *,
        whole: WholeInput | None = None,
        obligations: Iterable[str] = (),
        defects: Iterable[str] = (),
        tests: Iterable[str] = (),
        claims: Iterable[str] = (),
        requirements: Iterable[str] = (),
        open_questions: Iterable[str] = (),
        hunks: Iterable[str] = (),
    ) -> CallSubjects:
        """Subjects from ids grouped by kind, each kind in the order given."""
        items: list[Subject] = []
        seen: set[Subject] = set()
        for kind, ids in (
            (SubjectKind.OBLIGATION, obligations),
            (SubjectKind.DEFECT, defects),
            (SubjectKind.TEST, tests),
            (SubjectKind.CLAIM, claims),
            (SubjectKind.REQUIREMENT, requirements),
            (SubjectKind.OPEN_QUESTION, open_questions),
            (SubjectKind.HUNK, hunks),
        ):
            for item_id in ids:
                subject = Subject(kind=kind, id=item_id)
                if subject not in seen:
                    seen.add(subject)
                    items.append(subject)
        return cls(whole=whole, items=tuple(items))

    @classmethod
    def mandate(cls, *, claims: Iterable[str] = ()) -> CallSubjects:
        """A call that read the whole mandate."""
        return cls.of(whole=WholeInput.MANDATE, claims=claims)

    def ids(self, kind: SubjectKind) -> list[str]:
        """The ids of one kind, in order."""
        return [item.id for item in self.items if item.kind is kind]

    def record(self) -> dict[str, Any]:
        """The JSON form that goes on the observed call."""
        return self.model_dump(mode="json")


def subjects_of(call: Mapping[str, Any]) -> CallSubjects | None:
    """The subjects an observed call (or a `calls.jsonl` line) names, or None."""
    raw = call.get("subjects")
    if raw is None:
        return None
    return CallSubjects.model_validate(raw)


def calls_about_obligation(
    calls: Sequence[Mapping[str, Any]],
    obligation_id: str,
    defect_sets: Iterable[Any],
) -> list[dict[str, Any]]:
    """The calls that concerned `obligation_id`, in the order they completed.

    A call concerned it when its subjects name the obligation itself or one of
    its defects. `defect_sets` connects a defect to its obligation: anything with
    `obligation_id` and `defects` (each with an `id`), such as the review's
    `DefectSet`s, or their JSON form. A call that surveyed the whole mandate or
    change without naming the obligation is not listed: it concerned every
    obligation equally, and listing it under each would bury the calls that
    judged this one.
    """
    defect_ids: set[str] = set()
    for defect_set in defect_sets:
        owner = _field(defect_set, "obligation_id")
        if owner != obligation_id:
            continue
        for defect in _field(defect_set, "defects") or ():
            defect_ids.add(_field(defect, "id"))

    found = []
    for call in calls:
        subjects = subjects_of(call)
        if subjects is None:
            continue
        if obligation_id in subjects.ids(SubjectKind.OBLIGATION) or defect_ids.intersection(
            subjects.ids(SubjectKind.DEFECT)
        ):
            found.append(dict(call))
    return found


def _field(item: Any, name: str) -> Any:
    if isinstance(item, Mapping):
        return item.get(name)
    return getattr(item, name, None)
