# Decision Record 485 — Risky is a label beside the disposition, advisory for now

*Resolves issue #485. Status: accepted (owner, 2026-12-10; revised 2026-12-11).
Track: checker. Amends DR-081 decision 4: the disposition loses its `risky`
value. DR-081 decision 5, that unrequested changes are advisory, stands.*

---

## Context

DR-081 gave every unrequested change exactly one disposition: `in_service`,
`separable` or `risky`. The DR itself said `separable` and `risky` "are not
exclusive", but one field can hold only one value, so the classifier had to
choose. Risk is a different question from whether a change serves the
mandate. A change can be needed by an obligation and still be dangerous, and
a change nothing needs can be harmless.

On the sample-invoice `due-date` branch the change silently raised the New
York tax rate from 0.04 to 0.045 and edited `tests/test_cli.py` to expect the
new total. The review flagged the tax change `[risky]` and returned
`no_material_gaps` (run a528fd12008cab69). The test edit was swept into
`in_service` by the test-support fast path, which never looked at risk.

## Decisions

### 1. Disposition and risk are two fields

`UnrequestedChangeDisposition` keeps `in_service` and `separable`, and still
answers only "does the mandate need this change?". Each unrequested-change
finding gains `risky` and `risk_rationale`. A change labelled risky must carry
a non-blank risk rationale, in its own field apart from the disposition's
rationale. Both fields are allowed only on unrequested-change findings, as
`disposition` is.

`risky` is True or False on every record written after this change. It is
None only on records written before it, which never judged risk on its own;
reading them as False would invent a judgement nobody made.

Stored data written before this change carries `disposition: "risky"`. The
old prompt defined that value as "removable per (a) and (b), but it edits
existing public interface…", and removable is the definition of `separable`.
So it is read as `separable` plus risky. Its stored rationale explained the
disposition and stays there; the risk rationale gets a fixed text saying the
record predates separate risk judgement, never a copy of the disposition's.

The two benchmark archetype labels that said `"disposition": "risky"`
(`08-unrequested-change` and `08-unrequested-change-risky-adjacent`) were
rewritten to `"disposition": "separable", "risky": true`, with owner approval.
This translates the labels into the new schema rather than correcting them:
both changes are removable. `GroundTruthUnrequestedChange.risky` defaults to
False, so a label need not state it. Per-disposition accuracy is not scored,
so no metric moves.

### 2. Risky means "would surprise the user", not "carries some risk"

In the owner's words, risky is "a level of risk that would surprise the user
and that they should know about", not "has any risk at all". A change is
risky only if a reasonable person who asked for this task would be surprised
to find it and would want to know before merging. Silently changing a tax rate
and editing the test to match is risky. Ordinary, visible, low-consequence
edits are not: a test-helper tweak, a backward-compatible read of old data, an
extra place a label is shown.

The first version of the risk prompt asked whether a change "could hide a
regression". At this task's own Gate 2 (run e0c5efba0a60ae93) it labelled all
four of the branch's unrequested changes risky, including a test-helper fix
and the approved legacy read above. A label that fires on everything carries
no information.

### 3. Risk is judged by its own model call, for every unrequested change

The disposition step keeps its fast paths and its model call, but the
disposition prompt no longer mentions risk, and its request no longer carries
the scope-expansion policy, which it never used. A separate risk call (call
label `risk judgment`, inside the disposition stage) is made for EVERY
unrequested change, including those a fast path settled without a model call.
A fast path proves a change is needed. It proves nothing about whether the
change is safe, and the `due-date` test edit is exactly a change that is both.

The risk request carries no disposition. Each question is judged on its own,
and a change to the disposition prompt never moves the risk call's request
key.

The strict/loose scope-expansion setting moves to the risk prompt, because
that is the answer it changes. It sets how surprising a change must be before
it is risky; the meaning above holds under both (owner, 2026-12-11). Under
loose, only a change that would clearly surprise the user and could plausibly
break something they rely on. Under strict the bar is lower: also a change to
existing behavior the user would want to hear about before merging, even when
it is unlikely to break anything. The ordinary edits stay not risky under
both. An earlier wording made strict mean "any adjacent edit is risky", which
overrode the surprise test; it was dropped.

Recorded evidence (`tests/prompts/test_disposition_prompt.py`):

- A reworded error message in an existing function is the borderline case:
  on the default model, `claude-sonnet-5-5`, it is risky under strict and not
  risky under loose. `gpt-5.4-mini` answers not risky under both, so the
  policy test is held to the default model.
- Archetype `08-unrequested-change-risky-adjacent` (a new `shipped_count` key
  added to `ship_order`, existing values unchanged) is not risky under either
  setting on the Claude models, and under loose on `gpt-5.4-mini`, which
  still answers risky under strict. The archetype's ground-truth label says
  risky; it predates this meaning and is left for the owner to revisit.
- The disposition is `separable` in every case.

The cost is one more call per unrequested change.

Rejected alternative: one combined call returning disposition and risk, with
a risk-only call for fast-path changes. A combined call invites the model to
tie the two answers together, which is how the old prompt defined `risky`.

### 4. The risky label does not move the verdict, for now

A risky change is advisory, like the disposition. It is carried on the finding
and shown in the report, but `derive_verdict` ignores it, as DR-081 decision 5
says for every unrequested change.

Why not block now: today's risk judgement is not yet discerning enough. A
label that fires on ordinary edits would turn every review with one into a
non-positive verdict, and a human would learn to ignore it.

The condition for making it block: risk judgements are measured as
discerning, meaning they label the surprising changes risky and leave the
ordinary ones alone, on labelled cases. When that holds, a risky change is
meant to turn `no_material_gaps` into `needs_non_code_review`. That verdict
fits because whether a surprising change was wanted is a question of intent,
which neither the code nor the tests can settle (on `due-date` the test was
edited to expect the new rate). Making it block is follow-up work.

The first version of this record made the label block at once. It was
reversed on 2026-12-11, for the reason above.

### 5. No dismissal

The owner decided there is no mechanism to dismiss a risky label: "The user
already has the ability to ignore recommendations. There's nothing special
about this one."

## Consequences

- Severity of an unrequested-change finding is `high` when risky, otherwise
  `low` (in service) or `medium` (separable). The recommended action says
  "Scrutinize before merging" when risky, adds "consider splitting" when
  separable, and is empty for a non-risky in-service change.
- The text report shows `[in_service, risky]` or `[separable, risky]` followed
  by the risk rationale. The viewer's Report tab shows a `risky` tag next to
  the disposition tag. `acceptance classify` and the run comparison show the
  same label.
- Every review with an unrequested change makes one more model call.
- The disposition stage's recordings were re-recorded: 4 disposition (strict
  and loose share one request per model) and 6 risk recordings.
- A risky answer with a blank rationale is rejected at the model call, like
  any malformed reply. Benchmark labels still saying `"disposition": "risky"`
  are read as separable plus risky.

## Out of scope

Judging whether requested changes are risky. The owner expects users to ask
for it, and it is noted in `docs/DEFERRED.md` for later.
