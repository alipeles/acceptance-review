"""A short label saying what a run's task is, for the list of runs (#492).

Every run used to be listed as its task file's name, and nearly every task file
is called `task.md` or `current-task.md`, so twenty runs over five different
tasks all read the same. The label is a few words saying what the task is, such
as "Coupon codes with a capped discount".

Two ways to get one:

- `write_label` asks the model, in one small call over the parsed Task
  section. The call is schema-constrained, recorded and replayed like every
  other, and runs on its own cheap model (`config.DEFAULT_STAGE_MODELS`). The
  answer is stored in the run's `run.json`, and nowhere else.
- `fallback_label` is computed by the read layer for a run with no stored
  label: an older run, or one whose label call failed. It is the first sentence
  of the Task section, shortened. Nothing is written for it.

**Nothing here enters review state, the stored review or the rendered report.**
The label is run identity, like the run id: `run_record`'s rule. The CLI runs
the label call last, after the review is built and stored, so even the review's
record of which model each stage used cannot see it.

The Task section reaches the model as typed fields, one paragraph per line,
never as the task file's markdown (the rule that markdown is never an
interchange format).
"""

from __future__ import annotations

from acceptance.call_subjects import CallSubjects
from acceptance.llm import ModelClient, StrictResponseModel
from acceptance.request_blocks import Block, BlockKind, assemble
from acceptance.requirement.spans import normalise, sentence_spans
from acceptance.requirement.task_file import ParsedTaskFile, parse_task_file

__all__ = [
    "LABEL_STAGE",
    "MAX_LABEL_LENGTH",
    "fallback_label",
    "shorten",
    "write_label",
]

LABEL_STAGE = "run labelling"

# Longer than any label the instructions ask for, so a good answer is never cut,
# and short enough to fit one row of the list of runs.
MAX_LABEL_LENGTH = 80

_INSTRUCTIONS = """\
Write a short label for the task below, so that a person scanning a list of
runs can tell this task from others at a glance.

- Three to eight words. A noun phrase, not a sentence: no full stop at the end.
- Say what the task delivers, and the one detail that most sets it apart, for
  example "Coupon codes with a capped discount" or "JSON output for the
  invoice CLI".
- Use the task's own words for the thing being built. Do not add anything the
  task does not say.
- No quotation marks, no markdown, no file paths unless the task is about a
  file."""


class _Label(StrictResponseModel):
    label: str


def _subject(parsed: ParsedTaskFile) -> str:
    """The Task section, one paragraph per line. Typed fields, not markdown."""
    lines = ["The task's Task section, one paragraph per line:", ""]
    for number, span in enumerate(parsed.behavior, start=1):
        lines.append(f"[{number}] {normalise(span.text)}")
    return "\n".join(lines)


def shorten(text: str, limit: int = MAX_LABEL_LENGTH) -> str:
    """`text` on one line, cut at a word boundary to `limit` characters with `…`."""
    flat = normalise(text)
    if len(flat) <= limit:
        return flat
    cut = flat[: limit - 1]
    space = cut.rfind(" ")
    if space > limit // 2:
        cut = cut[:space]
    return cut.rstrip(" ,;:-") + "…"


def _clean(answer: str) -> str | None:
    """The model's label on one line, without wrapping quotes or a full stop."""
    label = normalise(answer).strip("\"'`“”‘’").strip()
    if label.endswith(".") and not label.endswith("..."):
        label = label[:-1].rstrip()
    return shorten(label) if label else None


def write_label(parsed: ParsedTaskFile, client: ModelClient) -> str | None:
    """A label for the task, written by one model call, or None.

    None, with no call made, when the task file has no Task section: there is
    nothing to label, and the read layer's fallback names the file instead.
    Raises whatever the call raises; the caller decides that a failed label
    never fails the run.
    """
    if not parsed.behavior:
        return None
    messages = assemble(
        [
            Block(BlockKind.INSTRUCTIONS, _INSTRUCTIONS),
            Block(BlockKind.SUBJECT, _subject(parsed)),
        ]
    )
    result = client.complete(
        messages,
        _Label,
        stage=LABEL_STAGE,
        subjects=CallSubjects.mandate(),
    )
    return _clean(result.label)


def fallback_label(task_text: str | None) -> str | None:
    """The first sentence of the Task section, shortened; None without one."""
    if not task_text:
        return None
    parsed = parse_task_file(task_text)
    for span in parsed.behavior:
        sentences = sentence_spans(span)
        if sentences:
            return shorten(sentences[0].text)
    return None
