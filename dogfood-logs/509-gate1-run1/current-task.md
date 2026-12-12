# Task

When test discovery records the text of a test it found, that text must begin
at the test's first decorator, not at its `def` line. A test written with
`@pytest.mark.parametrize` then carries its listed inputs into every later
stage that reads the test's text, so those stages can judge the inputs the test
actually runs with. A test with no decorators keeps the same text it has today.

The rule for where a definition starts (its first decorator, or its `def` line
when it has none) should live in one place, shared by test discovery and by the
code that assembles context for the pair judgement, rather than being written
twice.

## Context

Today discovery slices a test's text from its `def` line to its last line, so
`@pytest.mark.parametrize` and the cases it lists are cut off. The pair
judgement's context builder already starts definitions at their first
decorator, using its own helper.

## Scope exclusions

- Which tests are discovered, and why, does not change.
- No change to how later stages use the test text.
