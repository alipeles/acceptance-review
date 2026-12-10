"""The optional `## Context` section (#212).

Background that explains a mandate is not part of it. Under `# Task` it was read
as mandate, and a sentence describing today's behaviour became an obligation to
keep it. A Context section is read, shown to the decomposer labelled as
background, and never becomes a requirement.

What is pinned here is the parse: the SECTION decides, not the wording, so the
same paragraph gets a requirement id under `# Task` and none under
`## Context`. The tests of how the per-requirement decomposer showed the context
to the model left with that path (#466); the claims stage reads Context as
background (`requirement/claims.py`).
"""

from __future__ import annotations

from acceptance.requirement.registry import build_registry
from acceptance.requirement.task_file import ParsedTaskFile, parse_task_file

_BACKGROUND = "Today the export writes amounts with as many decimals as the float has."

_MANDATE = """# Task
Export invoices to a CSV file.

## Constraints
- The amount column is written with exactly two decimal places.
- The export writes a header row naming every column.
"""

_WITH_CONTEXT = f"""# Task
Export invoices to a CSV file.

## Context
{_BACKGROUND}

## Constraints
- The amount column is written with exactly two decimal places.
- The export writes a header row naming every column.
"""

# The same paragraph, moved under `# Task`. Nothing about its wording changes.
_AS_TASK = f"""# Task
Export invoices to a CSV file.

{_BACKGROUND}

## Constraints
- The amount column is written with exactly two decimal places.
- The export writes a header row naming every column.
"""

# The same paragraph under a heading the format does not recognise. The
# contrast case for coverage: this is what happened to a Context section before
# #212, and it must still be reported as unread.
_UNRECOGNISED = _WITH_CONTEXT.replace("## Context", "## Background")

# --- the parse --------------------------------------------------------------


def test_a_context_paragraph_is_recorded_as_context_with_an_exact_span():
    parsed = parse_task_file(_WITH_CONTEXT)

    (block,) = parsed.context
    assert block.text == _BACKGROUND
    assert parsed.source[block.start : block.end] == block.text


def test_context_is_neither_mandate_nor_unread():
    parsed = parse_task_file(_WITH_CONTEXT)

    assert [b.text for b in parsed.behavior] == ["Export invoices to a CSV file."]
    assert parsed.unclaimed == []


def test_every_block_kind_under_context_is_context():
    """Background is often a list of measurements or a table, not prose. Each
    block becomes its own span, as under every other section (DR-216)."""
    task = """# Task
Do the thing.

## Context
Measured on the last run:

- 20 of 29 requirements yielded obligations.

| run | lost |
|---|---|
| 4 | 9 |
"""
    parsed = parse_task_file(task)

    assert len(parsed.context) == 3
    assert parsed.context[1].text == "20 of 29 requirements yielded obligations."
    assert "| run | lost |" in parsed.context[2].text
    for span in parsed.context:
        assert parsed.source[span.start : span.end] == span.text
    assert parsed.unclaimed == []


def test_a_sub_heading_inside_context_stays_context():
    """Background organised under its own sub-headings is still background.
    Every heading used to reset the section, so the blocks after `### Measured`
    became unread source."""
    task = """# Task
Do the thing.

## Context
Why it matters.

### Measured
Nine of 29 requirements were lost.

## Constraints
- Keep it fast.
"""
    parsed = parse_task_file(task)

    assert [c.text for c in parsed.context] == [
        "Why it matters.",
        "Nine of 29 requirements were lost.",
    ]
    assert [c.text for c in parsed.constraints] == ["Keep it fast."]
    assert parsed.unclaimed == []


def test_a_sub_heading_naming_a_mandate_section_ends_context():
    """The owner's ruling at #212's Gate 2: a `### Constraints` under Context
    is read as constraints, not swallowed into background. If the author meant
    background, the result is a visible extra requirement; if they meant
    mandate, the other reading would have lost it silently (DR-216 decision 2).
    """
    task = """# Task
Do the thing.

## Context
Why it matters.

### Constraints
- Every call is retried three times.
"""
    parsed = parse_task_file(task)

    assert [c.text for c in parsed.context] == ["Why it matters."]
    assert [c.text for c in parsed.constraints] == ["Every call is retried three times."]
    assert [r.id for r in build_registry(parsed)] == ["task-01", "constraint-01"]
    assert parsed.unclaimed == []


def test_context_survives_persistence():
    parsed = parse_task_file(_WITH_CONTEXT)
    assert ParsedTaskFile.from_dict(parsed.to_dict()) == parsed


def test_a_file_without_context_parses_exactly_as_before():
    parsed = parse_task_file(_MANDATE)

    assert parsed.context == []
    assert "context" not in {k for k, v in parsed.to_dict().items() if v}


# --- the section decides, not the wording -----------------------------------


def test_a_context_paragraph_gets_no_requirement_id():
    with_context = build_registry(parse_task_file(_WITH_CONTEXT))
    without = build_registry(parse_task_file(_MANDATE))

    assert [r.id for r in with_context] == [r.id for r in without]
    assert all(_BACKGROUND not in r.text for r in with_context)


def test_the_same_paragraph_under_task_gets_a_requirement_id():
    """The converse, and the reason the test above means anything: if the
    parser dropped the paragraph for its wording, it would drop it here too."""
    registry = build_registry(parse_task_file(_AS_TASK))

    assert any(r.id == "task-02" and r.text == _BACKGROUND for r in registry)
