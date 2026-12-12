# Task

Test discovery must stop offering tests from files the repository has chosen
to ignore. When discovery looks for existing test files to consider as
candidates, a test file inside a directory excluded by the repository's
`.gitignore` rules, or matched by a pattern in the repository's
`.acceptance/ignore` file, is never a candidate. The `.acceptance/ignore`
patterns are read the same way the diff code already reads them.

Discovery must keep working on a directory that is not a Git repository; there
the existing fixed list of excluded folder names still applies.

## Context

Discovery currently walks the whole working tree and skips only a fixed list of
folder names such as `.venv`, `.git` and `build`. In one review, a gitignored
folder holding 87 checkouts of other projects supplied hundreds of foreign
tests as candidates, and almost every unjudged test-to-requirement pair in that
run named one of them.

## Scope exclusions

- How a test's source text is extracted is unchanged.
- Which changed files count as added or modified tests is unchanged.
