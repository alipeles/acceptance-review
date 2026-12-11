# Decision Record 485 — Risky is a label beside the disposition, and it blocks a positive verdict

*Resolves issue #485. Status: accepted (owner, 2026-12-10). Track: checker.
Supersedes two parts of DR-081: the three-value disposition in decision 4, and
the rule that unrequested changes never move the verdict.*

---

## Context

DR-081 gave every unrequested change exactly one disposition: `in_service`,
`separable` or `risky`. The DR itself said `separable` and `risky` "are not
exclusive", but one field can hold only one value, so the classifier had to
choose. Risk is a different question from whether a change serves the
mandate. A change can be needed by an obligation and still be dangerous, and
a change nothing needs can be harmless.

DR-081 also made every unrequested change advisory: it never moved the
verdict. On the sample-invoice `due-date` branch the change silently raised
the New York tax rate from 0.04 to 0.045 and edited `tests/test_cli.py` to
expect the new total. The review flagged the tax change `[risky]` and still
returned `no_material_gaps` (run a528fd12008cab69). The test edit was swept
into `in_service` by the test-support fast path, which never looked at risk.

## Decisions

### 1. Disposition and risk are two fields

`UnrequestedChangeDisposition` keeps `in_service` and `separable`, and still
answers only "does the mandate need this change?". Each unrequested-change
finding gains `risky: bool` and `risk_rationale: str`. A finding labelled
risky must carry its own rationale, separate from the disposition's. Both
fields are allowed only on unrequested-change findings, as `disposition` is.

Stored data written before this change carries `disposition: "risky"`. The
old prompt defined that value as "removable per (a) and (b), but it edits
existing public interface…", and removable is the definition of `separable`.
So it is read as `separable` plus risky, with the stored rationale as the
risk rationale, and old run records and reviews stay readable.

The two benchmark archetype labels that said `"disposition": "risky"`
(`08-unrequested-change` and `08-unrequested-change-risky-adjacent`) were
rewritten to `"disposition": "separable", "risky": true`, with owner approval.
This translates the labels into the new schema rather than correcting them:
both changes are removable. Per-disposition accuracy is not scored, so no
metric moves.

### 2. Risk is judged by its own model call, for every unrequested change

The disposition step keeps its fast paths and its model call, but the
disposition prompt no longer mentions risk. A separate risk call (call label
`risk judgment`, inside the disposition stage) is made for EVERY unrequested
change, including those a fast path settled without a model call. A fast path
proves a change is needed. It proves nothing about whether the change is
safe, and the `due-date` test edit is exactly a change that is both.

The risk request carries no disposition. Each question is judged on its own,
and a change to the disposition prompt never moves the risk call's request
key.

The strict/loose scope-expansion setting moves to the risk prompt, because
that is the answer it changes. Under the strict setting, any edit to existing
adjacent behavior is risky. Under the loose setting, such an edit is not
risky on that account alone. Public-interface edits, dependency edits, and
edits to an existing test's expected values are risky under both. Recorded
evidence: archetype `08-unrequested-change-risky-adjacent` answers risky under
the strict setting and not risky under the loose one, on `gpt-5.4-mini`,
`claude-sonnet-5-5`, and (strict only) `claude-sonnet-5`. In every case the
disposition is `separable` under both settings
(`tests/prompts/test_disposition_prompt.py`).

The cost is one more call per unrequested change.

Rejected alternative: one combined call returning disposition and risk, with
a risk-only call for fast-path changes. A combined call invites the model to
tie the two answers together, which is how the old prompt defined `risky`.

### 3. A risky change turns `no_material_gaps` into `needs_non_code_review`

`derive_verdict` does not return `no_material_gaps` when any unrequested
change is labelled risky. It returns `needs_non_code_review`, and the
rationale names each risky change by its location. A verdict that is already
negative stays as it was: `needs_clarification`, `incomplete` and
`unable_to_determine` keep their precedence. When the verdict is already
`needs_non_code_review` for obligation reasons, the rationale counts the risky
changes too. No verdict value was added.

Why `needs_non_code_review`:

- Whether a risky unrequested change was wanted is a question of intent.
  DR-081 decision 3 already says the tool cannot see intent, and neither the
  code nor the tests can settle it. On `due-date` the test was edited to
  expect the new rate, so the tests prove nothing.
- This verdict already means "a human must look at something the repository
  cannot answer", and this repo's own process treats it as a pause.

Rejected:

- `incomplete`: it says requested work is missing or weakly tested. Here
  nothing requested is missing.
- `needs_clarification`: it is about an ambiguous mandate, and it outranks
  real gaps, so it would hide them.
- `unable_to_determine`: the review did determine something.

### 4. No dismissal

The owner decided there is no mechanism to dismiss a risky label: "The user
already has the ability to ignore recommendations. There's nothing special
about this one."

## Consequences

- Severity of an unrequested-change finding is `high` when risky, otherwise
  `low` (in service) or `medium` (separable). The recommended action says
  "Scrutinize" when risky, adds "consider splitting" when separable, and is
  empty for a non-risky in-service change.
- The text report shows `[in_service, risky]` or `[separable, risky]` followed
  by the risk rationale. The viewer's Report tab shows a `risky` tag next to
  the disposition tag. `acceptance classify` and the run comparison show the
  same label.
- Every review with an unrequested change makes one more model call.
- The disposition stage's recordings were re-recorded: 5 disposition and 5
  risk recordings.

## Out of scope

Judging whether requested changes are risky. The owner expects users to ask
for it, and it is noted in `docs/DEFERRED.md` for later.
