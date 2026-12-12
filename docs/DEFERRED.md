# The bundled queue

Things found mid-iteration that were deliberately not acted on at the time.
Claude queues here instead of interrupting; the queue is presented at the next
gate and worked with `/triage`. See `CLAUDE.md` *Working agreement* §4.

Resolved entries are deleted. Anything filed lives on GitHub, which is
authoritative (#168), so keeping a second copy here only costs context; an
entry resolved without a filing is recorded in the commit that resolved it.

Kind: `defect` (a bug, smell, missing test, spec inconsistency, dependency
problem, outside the current task's scope) · `filing` (a drafted issue,
sub-issue, or comment asserting a new finding — nothing reaches GitHub until
approved at a gate) · `decision` (an open design decision, with the
recommendation and the alternative rejected).

Severity: `blocker` (an Acceptance item of the task in flight depends on it) ·
`should-fix` (real defect, no Acceptance item blocked) ·
`nice-to-have` (cleanup, ergonomics, docs).

---

<!-- Template — copy, don't edit:

### [YYYY-MM-DD] <one-line title>
- **Kind:** defect | filing | decision
- **Found during:** #144, Gate 1
- **Where:** src/acceptance/requirement/obligations.py:118
- **Severity:** blocker | should-fix | nice-to-have
- **What's wrong:** one or two concrete sentences.
- **Why I didn't act:** out of scope for #144 / would change the review-state schema.
- **Drafted fix:** for a defect, what you would do — specific enough to approve or
  reject without a follow-up, with the diff sketch if it is small. For a filing, the
  issue body as it would be filed, its labels, and its parent umbrella.
- **Status:** open

-->

### [2026-10-24] Untracked scripts in docs/experiments/materiality/ fail lint and formatting
- **Kind:** defect
- **Found during:** #413, before Gate 2
- **Where:** docs/experiments/materiality/build_page.py, extract.py
- **Severity:** nice-to-have
- **What's wrong:** both files are untracked in the main checkout and not from
  this session. `ruff check .` reports 7 errors and `ruff format --check .`
  wants to reformat both. CI would fail if they were committed as they are.
- **Why I didn't act:** not mine; another session or the owner may be working on them.
- **Drafted fix:** whoever owns them runs `ruff check --fix` and `ruff format`
  on them before committing. Nothing to do for #413.
- **Status:** open

### [2026-10-24] A bug ticket's description of the current defect is decomposed into obligations, including one that preserves the defect
- **Kind:** filing (new issue, child of #181)
- **Found during:** #409, Gate 1 run 1
- **Where:** `src/acceptance/requirement/` (decompose stage)
- **Severity:** should-fix
- **What's wrong:** a task paragraph describing what the code does today became
  three obligations, one of them an invariant requiring the defect to stay.
- **Why I didn't act:** out of scope for #409; a decomposition prompt change.
- **Drafted fix:** file as below, labels `bug`, `track:checker`, parent #181.

  > **Title:** A bug ticket's description of the current defect is decomposed into obligations, one of which preserves the defect
  >
  > **What happens.** A task paragraph that describes the defect as it stands —
  > the problem statement any bug ticket opens with — is decomposed as if it were
  > a mandate. Observed at #409's Gate 1, run 1 (`dogfood-logs/409-gate1-run1/`):
  > the paragraph *"Two tests … call the network-blocking pytest plugin's
  > `pytest_configure` directly. That installs the network block in the test
  > suite's own process and never removes it …"* yielded
  > `call-network-blocking-pytest-configure-directly`,
  > `network-block-installed-in-test-process`, and
  > `preserve-installed-network-block` `[invariant/explicit]` — *"The network
  > block installed by the pytest plugin remains in place after the direct
  > `pytest_configure` call."* The next paragraph of the same file asks for the
  > opposite.
  >
  > **Why it matters.** The invariant is the defect itself. A correct fix would
  > be reported as breaking it, and the error surfaces only at Gate 2. Client
  > bug tickets routinely open with a problem statement, so this is not
  > something a task-file style rule can be relied on to prevent.
  >
  > **Not #342** (a prohibition decomposed into what it forbids): no negation
  > is dropped here; descriptive text is read as prescriptive.
  >
  > **Acceptance.** Run 1's task file yields no obligation requiring or
  > preserving the described defect; it either yields nothing from the problem
  > statement or treats it as context. A decompose regression case pins it.
- **Status:** open

### [2026-10-24] Another occurrence of #277: one sentence yields two obligations for one property
- **Kind:** filing (comment on existing issue #277)
- **Found during:** #409, Gate 1 run 1
- **Where:** `src/acceptance/requirement/` (decompose stage)
- **Severity:** nice-to-have (adds evidence to an open issue)
- **What's wrong:** see comment.
- **Why I didn't act:** #277 owns it.
- **Drafted fix:** comment on #277:

  > Another occurrence at #409's Gate 1, run 1 (`dogfood-logs/409-gate1-run1/`).
  > One sentence — *"Neither test is about the network block, so each should
  > skip installing it rather than install and remove it."* — yielded
  > `skip-network-block-installation` `[regression]` and
  > `skip-network-block-installation-2` `[functional]`, both stating that each
  > test skips the block. Nothing linked or flagged them. A reworded task file
  > (run 2) produced one obligation for the same property, so it does not
  > reproduce every time.
- **Status:** open

### [2026-08-20] #293's premise reproduces on a nine-line append, and #292's anchoring does not stop it
- **Kind:** filing (comment on existing issue #293)
- **Found during:** #291, Gate 2 runs 1 and 2
- **Where:** `dogfood-logs/291-gate2-run{1,2}/`
- **Severity:** should-fix — evidence for the next task, not a blocker on this one
- **What's wrong:** the only source change between the two runs was two tests
  appended to `tests/test_carry.py`. Two criteria whose requirement text, mapped
  test set **and** mapped test contents were all byte-identical fell from
  *strongly supported* to *partially supported*:
  `reuse-decision-reaches-answer-through-shared-rule` and
  `reuse-refusal-carries-reason`, each mapped to one unedited test. No rejected
  judgement was reported, because `build_anchors` names dependency changes at file
  granularity, so `mapped-test-file:tests/test_carry.py` was a genuine supplied
  change and naming it licensed the downgrade.
- **Why I didn't act:** it *is* #293, the next task; fixing it is outside #291.
- **Drafted fix:** comment on #293:

  > Reproduced at #291's Gate 2, on a smaller change than #269's.
  > `dogfood-logs/291-gate2-run{1,2}/` are the two runs; the only difference
  > between them is nine lines appended to `tests/test_carry.py`.
  >
  > Two criteria dropped a tier with byte-identical inputs on all three axes this
  > issue names — requirement text, mapped test set, mapped test contents:
  > `reuse-decision-reaches-answer-through-shared-rule` and
  > `reuse-refusal-carries-reason`, each mapped to a single untouched test. That
  > is this issue's third Acceptance item failing on demand.
  >
  > It also prices #292's file-level interim. Nothing was rejected: `build_anchors`
  > supplied `mapped-test-file:tests/test_carry.py` as a real change, so naming it
  > was enough. At content level the anchor for both criteria would name **no**
  > change, and #292's existing rejection would hold the stored rating with no new
  > enforcement code. This issue is what makes #292's guard bite.
- **Status:** filed (#293 comment, approved 2026-08-20).

### [2026-08-20] Twin obligations left unmerged with no diagnostic — not #242's mechanism
- **Kind:** filing (comment on existing issue #242)
- **Found during:** #291, Gate 1 and Gate 2 run 2
- **Where:** `dogfood-logs/291-gate1-run1/`, `dogfood-logs/291-gate2-run2/`
- **Severity:** should-fix
- **What's wrong:** `reuse-rule-four-conditions` (from the Constraint) is
  *partially supported* while its twin `reuse-refusal-on-any-failed-check` (from
  the mirrored Completion expectation) is *strongly supported* — **on the same
  five tests**. At Gate 1 the linker left three of six twin pairs unmerged, two of
  which produced ids differing only by a `-2` suffix
  (`caller-supplies-reuse-context` / `caller-supplies-reuse-context-2`).
- **Why I didn't act:** rewording the mandate to move the linker is the forbidden
  kind of edit.
- **Drafted fix:** **withheld at filing time — the #242 attribution does not hold.**
  #242's mechanism is an inconsistent transitive cluster: a denied pair makes the
  linker merge *none* of the cluster, and it announces itself with an
  `Unreconciled linking answers:` block naming the affected obligations. Grepping
  `dogfood-logs/291-gate1-run1/output.log` for `unreconciled`, `contradict` and
  `denied` returns **nothing**. So these twins were not blocked by a spurious link;
  they were simply never merged, silently. That is a different and arguably worse
  failure — #242 at least reports itself.

  Re-targeted draft, **needs approval before filing**: a new sub-issue of **#181**
  (decomposition quality), labels `bug`, `track:checker`, titled *"Twin
  Constraint/Completion obligations are left unmerged with no diagnostic"*. Body:
  the repo's task-file convention states each rule as a Constraint and mirrors it
  as a Completion expectation, so twins are the norm, not an edge case. In
  `dogfood-logs/291-gate1-run1/` the linker merged three of six pairs and left
  three unmerged, two of which produced ids differing only by a `-2` suffix
  (`caller-supplies-reuse-context` / `caller-supplies-reuse-context-2`,
  `reuse-refusal-carries-reason` / `reuse-refusal-carries-reason-2`) — the
  decomposer naming the same obligation twice and the linker then not merging it.
  Downstream cost measured at Gate 2: `reuse-rule-four-conditions` is *partially
  supported* while its twin `reuse-refusal-on-any-failed-check` is *strongly
  supported* **on the same five tests**. Acceptance: two obligations whose
  generated ids differ only by a numeric suffix are either merged or reported as
  an unmerged pair with a reason; no run leaves a twin pair unmerged silently.
  Cross-reference #242 as the related-but-distinct diagnosed case.
- **Status:** filed as #304, sub-issue of #181 (re-target approved 2026-08-20).
  One correction carried into the filing: the two twins are **not** rated
  differently on an identical evidence set. `reuse-refusal-on-any-failed-check`
  (strongly supported) has all five of `reuse-rule-four-conditions`' tests **plus
  one more**, so it is a superset, not a match. The disagreement stands and the
  filing states it that way.

### [2026-08-20] Scope exclusions get three different dispositions in one run, and one recommendation is unwritable
- **Kind:** filing (new sub-issue of #183)
- **Found during:** #291, Gate 2 runs 1 and 2
- **Where:** `src/acceptance/evidence/strength.py`, `src/acceptance/coverage/recommendation.py`
- **Severity:** should-fix — it puts un-closable items on a gate that must be clean
- **What's wrong:** five Scope-exclusion obligations in one run got three
  treatments. `exclusion-02` and `exclusion-04`: *"test evidence: not required —
  settled by the source change itself"*. `exclusion-01` and `exclusion-03`:
  *unsupported*, with recommended tests. `exclusion-05`: *strongly supported*.
  Nothing distinguishes them. Worse, the recommendation for
  `merits-correctness-not-part-of-reuse-rule` asks for a case where the reuse
  checks pass but the stored result is "bad on merits" — the rule takes no merits
  input, so the requested test cannot be written and the item can never close.
- **Why I didn't act:** an evidence-judgement defect, outside #291.
- **Drafted fix:** sub-issue of **#183**, labels `bug`, `track:checker`. Body: a
  scope exclusion asserts the change does *not* do something, so it has one
  correct disposition, and this run shows the stage picking among three.
  Deliverable: exclusions reach one disposition, and no recommendation is emitted
  for an obligation whose inputs make the requested test unconstructable.
  Acceptance: the five exclusions in `dogfood-logs/291-gate2-run2/` reach the same
  disposition; no recommendation asks for an input the code cannot accept.
- **Status:** filed as #301, sub-issue of #183 (approved 2026-08-20).

### [2026-08-20] Second instance of #182 mapping churn: five mapped tests fell to one, none edited
- **Kind:** filing (comment on existing issue #182 — a second instance under the
  entry already filed above)
- **Found during:** #291, Gate 2 runs 1 and 2
- **Where:** `dogfood-logs/291-gate2-run{1,2}/`
- **Severity:** should-fix
- **What's wrong:** `reuse-refusal-carries-reason-2` mapped five tests in run 1 and
  one in run 2. None of the four dropped tests was edited, renamed or removed, and
  the rating fell with the mapping. Different criterion and different diff from the
  instance already filed on #182, so it is corroboration rather than a repeat.
- **Why I didn't act:** #182 owns it; nothing in #291's scope fixes it.
- **Drafted fix:** add to the existing #182 thread with both run directories and
  the before/after mapped sets, noting it bounds #293 directly — #293 re-judges a
  criterion whose mapped set gained or lost a member, so churn of this size spends
  exactly the calls #293 exists to save.
- **Status:** filed (#182 comment, approved 2026-08-20).

### [2026-08-20] #265's own scope is wrong: three of its four target stages cannot be helped by prompt shape at all
- **Kind:** filing (comment on existing issue #265)
- **Found during:** #265, after Gate 2 run 2
- **Where:** `docs/experiments/265-cache-key-scope/`
- **Severity:** should-fix — the issue currently directs the next session at work
  that is now known to be impossible
- **What's wrong:** #265's 2026-08-20 comment says test recommendation,
  unrequested-change detection and coverage classification need invariant content
  hoisted above the variable part until their shared prefix clears the
  1,024-token floor. Two measurements retire that.

  1. **Those three stages issue exactly ONE call per review run**
     (`pipeline.py:351-359`), so they have no sibling to share a prefix with.
     Their measured 278/403/680-token "shared prefixes" are cross-*run* figures —
     the system prompt, which is all two different runs share.
  2. **Cross-stage sharing is impossible by construction.** The response schema
     is in the provider's cache key, and its *name* alone is enough to break
     reuse. Every stage sends a different response model.

  Together: no reordering can ever make those three cache. The remaining route is
  making them issue more than one call that shares an opening — batch
  composition, which is a different piece of work.
- **Why I didn't act:** rewriting the issue body is a backlog edit, and the
  measurement should be attached to it first.
- **Drafted fix:** comment on #265, then amend the issue's scope section:

  > ## Two of this issue's premises do not survive measurement
  >
  > **Three of the four target stages issue one call per run.** `classify_coverage`,
  > `detect_unrequested_changes` and `recommend_tests` are each called once from
  > `pipeline.py:351-359`. They have no sibling call, so there is no within-run
  > prefix to lengthen, and the 278/403/680-token figures above are cross-*run*
  > floors — the system prompt, which is all two different runs share.
  >
  > **Cross-stage sharing is impossible.** Measured in
  > `docs/experiments/265-cache-key-scope/`, six live calls against
  > `openai/gpt-5.4-mini`:
  >
  > | case | schema | cached |
  > |---|---|---|
  > | identical repeat | `_Coverage` | **94.9%** |
  > | identical opening, different tail | `_Coverage` | **95.0%** |
  > | identical messages, different schema | `_Detections` | 0.0% |
  > | identical messages, same schema fields, different schema NAME | `_Renamed` | 0.0% |
  > | different opening | `_Coverage` | 0.0% |
  >
  > Both controls behave. The fourth row is the finding: byte-identical messages
  > and byte-identical schema *fields*, differing only in the schema's name, reuse
  > nothing. The response schema is in the cache key, and every stage sends a
  > different one.
  >
  > Confirmed independently at this issue's own Gate 2: coverage classification
  > and unrequested-change detection now open with a byte-identical ~70k-token
  > diff block seconds apart, and both reported 0.0% cached.
  >
  > ## What the ordering lever is actually worth
  >
  > The 95.0% row is the sibling-call case — identical opening, different tail,
  > same schema — which is what a partitioned stage issues. That is where #191's
  > 84–93% came from, and it is what the ordering change buys for mapping,
  > discrimination, decompose and obligation linking.
  >
  > So the lever works and was aimed at the wrong stages. The scope section should
  > drop "hoist invariant content in the three big stages" and replace it with
  > batch composition, which is the only remaining route for a stage that issues
  > one call.
  >
  > ## Still unexplained
  >
  > Mapping is partitioned into 18 calls with a shared opening and measured
  > **4.5%** at Gate 2, where this experiment says a sibling call should reach
  > ~95%. Neither ordering nor the schema explains that, and it is now the open
  > question this issue should carry — it is the same residue the original
  > comment flagged as "3 of 464".
- **Status:** **REHOMED, not filed, 2026-09-01.** Verified at triage: **#265 is
  closed**, merged by PR #309 on 2026-08-21, so the drafted comment has no live
  home. Half of it is also stale — the "still unexplained" paragraph is about
  the mapping stage's 4.5% cached share, and #316 retired that stage;
  `src/acceptance/evidence/mapping.py` no longer exists.

  What survives is the six-call experiment showing that a response schema's
  NAME alone drops reuse to 0.0%, which is now the premise of #324 rather than
  a loose finding. Retargeted at #324; the human's triage disposition on
  2026-09-01 was to file only the #256 and #262 comments, so this is **not
  posted**. Whoever picks up #324's caching measurement should carry it.

### [2026-08-20] #245 with the correct answer in the corpus: the mapper returned the twin id on one call and not on the one that counted
- **Kind:** filing (comment on existing issue #245)
- **Found during:** #265, Gate 2, run 2
- **Where:** `dogfood-logs/265-gate2-run2/`, obligations 3/16 and 4/15
- **Severity:** blocker — it is the only thing keeping #265's Gate 2 from clean
- **What's wrong:** two Completion expectations came back `unsupported`,
  `(no mapped test)`, while their Constraint twins came back `strongly
  supported` **citing the exact test the Completion twin is told is missing**.
  Same report, same run.

  What makes this instance worth adding: the mapper produced the right answer.
  Transcript `714a89b33d` returns *both* ids for the test, with a rationale
  naming the twin relationship. A second transcript, `39e47c338f`, for the same
  test in its own batch, returns only the Constraint id — and the run consumed
  that one. Two calls, same test, same partition size, five minutes apart,
  different answers.
- **Why I didn't act:** #245 owns it. The tests the recommendations ask for
  already exist and are already cited elsewhere in the same report, so writing
  duplicates would be chasing a rating rather than fixing a defect — the
  disposition #259's Gate 2 recorded for this same shape.
- **Drafted fix:** comment on #245:

  > A fourth instance, from #265's Gate 2 run 2 (`dogfood-logs/265-gate2-run2/`),
  > and the first where **the correct mapping is in the corpus**.
  >
  > | # | obligation | rating | test |
  > |---|---|---|---|
  > | 4 | `shared-content-ordered-by-breadth` (constraint-02) | strongly supported | cites `test_no_request_places_content_unique_to_it_ahead_of_content_it_shares` |
  > | 15 | `test-request-unique-content-after-shared-content` (completion-02) | **unsupported** | "(no mapped test)" |
  > | 3 | `shared-content-byte-identical-across-requests` (constraint-01) | strongly supported | cites `test_content_two_requests_share_is_written_the_same_way_in_both` |
  > | 16 | `test-shared-content-byte-identical-across-requests` (completion-03) | **unsupported** | "(no mapped test)" |
  >
  > The mapper is not blind to the relationship. Mapping transcript
  > `714a89b33d` returns both ids for the test:
  >
  > ```
  > ids : ['shared-content-ordered-by-breadth',
  >        'test-request-unique-content-after-shared-content']
  > why : Fails when content shared by multiple requests appears after
  >       request-unique content, which is exactly the breadth-based ordering
  >       rule and its corresponding failure case.
  > ```
  >
  > That rationale is correct, and it names the twin relationship explicitly.
  > But a second transcript, `39e47c338f`, judging the **same test in its own
  > batch**, returned only `['shared-content-ordered-by-breadth']` — same
  > partition size (12), five minutes apart — and that is the answer the run
  > consumed.
  >
  > So the twin split here is not a limit of what the stage can perceive. It is
  > **instability across calls**, with the good answer and the bad answer both on
  > disk. That argues the fix is not a better prompt for recognising twins but
  > either resolving the pair structurally (a Constraint and its Completion twin
  > share mapped evidence by construction) or re-asking and reconciling, since a
  > second call demonstrably produces the missing id.
  >
  > Confirmed the loss is at mapping and not downstream: `apply_test_mapping`
  > (`mapping.py:241-254`) iterates every returned `obligation_id`, and
  > `extraction.py:60` carries the whole list. The persisted review has
  > `"test_evidence": []` on the Completion twin, matching the consumed mapping
  > exactly.
  >
  > Both tests were falsified before being trusted — injecting the pre-change
  > request shape makes the first fail, and reversing the assembler's sort makes
  > the second fail — so this is not a case of a weak test being correctly
  > declined.
- **Status:** filed (#245 comment)

### [2026-08-20] Decision: does a provider's cache key cover the response schema, and does that make cross-stage prefix reuse impossible?
- **Kind:** decision
- **Found during:** #265, Gate 2, run 2
- **Where:** `dogfood-logs/265-gate2-run2/judgement.md`, the per-stage cached
  share
- **Severity:** should-fix — it decides whether #265's remaining work is worth
  doing at all
- **What's wrong:** #265's change makes coverage classification and
  unrequested-change detection open with a **byte-identical ~70k-token diff
  block**, issued seconds apart in one run. The second reused **none** of it:

  ```
  coverage classification        1 call   79,073 prompt   0.0% cached
  unrequested-change detection   1 call   78,585 prompt   0.0% cached
  test-to-obligation mapping    18 calls  85,609 prompt   4.5% cached
  ```

  So the cross-stage prefix — the lever this whole change was built for — did
  not pay. The ordering is right and the bytes are identical; something else is
  preventing reuse.
- **Hypothesis, stated as one:** each stage sends a different `response_format`
  schema (`_Coverage` vs `_Detections`). If the provider's cache key covers the
  schema as well as the messages, no two stages can ever share a prefix however
  their messages are ordered. This would also explain mapping's 3-of-464 in the
  baseline, which #265's own comment recorded as explained by neither ordering
  nor prefix length.
- **Why I didn't act:** `exclusion-04` of this mandate puts provider reuse
  behaviour out of scope, deliberately, so it is not a Gate 2 criterion. And
  settling it is an experiment, not a code change.
- **Drafted fix — recommendation: run the experiment before any further
  ordering work.** Issue the same messages twice under one schema, and again
  under two different schemas, and read `cached_tokens`. It is a handful of live
  calls and it decides the direction of the rest of #265.

  **If the hypothesis holds:** this change stays (it is correct and cheap, and
  it is what makes sibling calls in a partitioned stage share an opening), but
  #265's remaining lever is **batch composition**, not ordering — and the three
  single-call stages cannot be helped by prompt shape at all, which contradicts
  the reading in #265's comment.

  **Rejected alternative:** carrying on with ordering work on the other stages
  and measuring at the end. That is optimisation by anecdote, which is the thing
  #265 says it exists to avoid.
- **Status:** resolved (human approved running it, 2026-08-20). **The hypothesis
  holds.** `docs/experiments/265-cache-key-scope/` — six live calls, both
  controls behaving: an identical repeat reused 94.9%, a different opening reused
  0%, and messages identical but for the schema **name** reused 0%. So the schema
  is in the cache key and cross-stage sharing is impossible by construction.
  The same run measured `same_schema_new_tail` — identical opening, different
  tail, same schema — at **95.0%**, which is the sibling-call case the ordering
  change creates. Lever works; it was aimed at the wrong stages. Follow-up
  filings queued below.

### [2026-08-20] A local venv behind the ruff pin makes `ruff check .` pass on a tree CI rejects
- **Kind:** defect (working procedure)
- **Found during:** #265, implementation — reported by the #292 session, which
  found main red and could not go green
- **Where:** `CLAUDE.md` *Commands*; the pin is `pyproject.toml:19`
- **Severity:** should-fix — it kept `main` red for four consecutive commits and
  blocked another session's PR
- **What's wrong:** `pyproject.toml` pins `ruff==0.16.2` for CI. This venv had
  **0.15.22**, and `BLE` is not in the older version's default rule set, so
  `.venv/bin/ruff check .` printed *"All checks passed!"* on a tree where CI
  reported `BLE001` and exited 1. Lint is a build step, so the whole `test` job
  died in ~25s before a single test ran.

  Three findings appeared the moment the pinned version was installed, not one:
  the reported `BLE001` in `docs/experiments/265-prompt-cache-baseline/`, an
  `I001` import-sort in `coverage/open_questions.py`, and a **second** `BLE001`
  at `llm.py:227` in code written on this branch minutes earlier. So the drift
  was actively hiding a fresh break as well as an old one.
- **Why I didn't act further:** the two code fixes are done — the baseline-script
  line is on `main` as `c63bf86`, the other two are on
  `265-share-request-openings`. What is left is documentation, and `CLAUDE.md` is
  the human's file.
- **Drafted fix — recommendation: one line in `CLAUDE.md` under *Commands*,**
  beside the existing `ruff check .` entry:

  > `.venv/bin/ruff check .` only matches CI when the venv matches the pin in
  > `pyproject.toml` (`ruff==0.16.2`). An older ruff has a smaller default rule
  > set and passes trees CI rejects — this kept `main` red for four commits.
  > Check with `.venv/bin/ruff --version`; `pip install -e ".[dev]"` needs the
  > sandbox off, because it hits the same TLS wall as `gh`.

  **Rejected alternative:** making CI install whatever ruff is current. The
  workflow comment already explains why the pin exists — a floating version made
  CI enforce whatever ruff had most recently released, and #239 is the scar. The
  pin is right; the local venv is what drifted.
- **Status:** fixed (human decision, 2026-08-20). Landed in `CLAUDE.md` under
  *Commands*, beside the `ruff check .` line.

### [2026-08-20] Mapping dropped four intact tests from an unchanged obligation
- **Kind:** filing (comment on existing issue #182)
- **Found during:** #292, Gate 2, runs 1 and 2
- **Where:** `src/acceptance/evidence/mapping.py`; evidence in
  `dogfood-logs/292-gate2-run1/` and `-run2/`
- **Severity:** should-fix — it bounds what #292 (PR #299) can guarantee
- **What's wrong:** same task file, `--continue` on both runs, obligation blocks
  byte-identical across 29 lines. Only `tests/` changed between them, in two
  files. The obligation `changed-test-evidence-rating-justify-itself` went from
  four mapped tests to none, and **none of those four was modified, renamed or
  removed** — all four live in files that do not appear in the diff. The verdict
  for that obligation flipped `strongly supported` → `unsupported`, and a
  recommended test appeared prescribing evidence that already existed.
- **Why I didn't act:** #182 is the umbrella that owns mapping instability, and
  no change in #292's scope would fix it.
- **Drafted fix:** comment on #182 — filed, see Status.
- **Status:** filed (#182 comment, approved 2026-08-20). It bounds #292: the
  anchored rejection stops a rating moving without a changed input, but the
  rating is computed from the mapping, so a criterion whose mapped set churns is
  re-judged against genuinely different evidence and the new rating passes the
  check without a violation. The guarantee is incomplete until mapping is stable
  under an additive change.

### [2026-08-20] A repeated disposition with mechanically-renamed ids aborts the whole review
- **Kind:** filing (new sub-issue of #181)
- **Found during:** #265, Gate 1, run 1
- **Where:** `src/acceptance/requirement/obligations.py:1203-1216`
  (`_filter_dispositions`) and `:1265-1269` (`_requirement_map`)
- **Severity:** should-fix — it is not a bad finding, it is *no* finding: the run
  produces nothing at all, and once recorded it is permanently fatal for that
  input
- **What's wrong:** the decompose call returned `task-01` twice. Both copies are
  `yielded`, both carry the same seven obligations in the same order with the
  same descriptions and the same `source_quote`s. They differ in exactly one
  way: **every id in the second copy has `-dup` appended**, and the suffix is in
  the model's own response, not added by our `_unique` helper.

  `_filter_dispositions` already handles this case and says so in its comment —
  *"a response that repeats itself verbatim is a degenerate generation rather
  than a contradiction — observed once the obligations moved inside the
  dispositions and responses grew: the model emitted its whole disposition list
  twice."* But it tests `previous == entry`, whole-object equality, so the
  perturbed ids slip past. `_requirement_map` then raises
  `SchemaValidationError: requirement 'task-01' was disposed more than once`,
  the CLI reports a model error, and the run ends. No obligations, no report, no
  verdict — for all eighteen requirements, not just `task-01`.

  The disposition being applied is #217's rule for a **self-contradiction**, two
  *different* answers for one requirement. Two answers identical apart from a
  mechanical suffix on every id are one answer, repeated.
- **It is intermittent, and that makes it worse rather than better.** Run 2 was
  the same task file, same model, same seed, with only the orphaned transcript
  deleted so the identical request went out live — and it came back clean. So the
  tool cannot stop the model repeating itself; what it controls is the response,
  and today the response is to abandon the review. And because the bad answer is
  recorded under the request key, every later run replays it and fails the same
  way. Deleting the transcript is the only remedy and nothing says so.
- **Why I didn't act:** it is in `requirement/`, outside #265's area (which is
  request assembly and the client), and the fix needs a call on how far the
  collapse should reach — see the draft.
- **Drafted fix:** file as a sub-issue of #181, `bug` / `track:checker`:

  > **Title:** A repeated disposition with mechanically-renamed ids aborts the entire review
  >
  > Child of #181. Labels: `bug`, `track:checker`.
  >
  > ## What happens
  >
  > From #265's Gate 1 run 1 (`dogfood-logs/265-gate1-run1/`):
  >
  > ```
  > acceptance: model error: requirement 'task-01' was disposed more than once
  > ```
  >
  > The third decompose batch was asked about two requirements and returned
  > three dispositions — `exclusion-06`, `task-01`, `task-01`. The two `task-01`
  > entries are the same disposition twice: same `yielded`, same seven
  > obligations in the same order, same descriptions, same `source_quote`s. The
  > only difference is that every id in the second copy ends in `-dup`:
  >
  > | copy | head obligation | in `more_obligations` |
  > |---|---|---|
  > | 1 | `share-opening-text-across-run-requests` | six ids |
  > | 2 | `share-opening-text-across-run-requests-dup` | the same six, each `+-dup` |
  >
  > The suffix is the model's, visible in the recorded response body. It is not
  > `_unique`'s `-2`.
  >
  > ## Why the existing guard misses it
  >
  > `_filter_dispositions` (`obligations.py:1203-1216`) exists for exactly this
  > failure mode. Its comment names it:
  >
  > > An EXACT repeat of a disposition already returned in this response is
  > > dropped, not rejected. … a response that repeats itself verbatim is a
  > > degenerate generation rather than a contradiction — observed once the
  > > obligations moved inside the dispositions and responses grew: the model
  > > emitted its whole disposition list twice.
  >
  > The test is `previous == entry` — equality of the whole disposition object.
  > Renaming the ids defeats it, so the copy is passed through as a *differing*
  > duplicate and `_requirement_map` (`:1265-1269`) raises.
  >
  > That raise implements #217's rule against a **self-contradiction**: "two
  > different answers for one requirement". These are not two different answers.
  > The obligations say the same thing in the same words; only their labels
  > moved, and the labels are ours to assign anyway — `_unique` already rewrites
  > colliding ids.
  >
  > ## Consequence
  >
  > The whole review is abandoned, not the duplicate. Eighteen requirements were
  > decomposed and none survive. And the response is **recorded**, so the failure
  > is permanent for that input: every rerun replays the stored answer and dies
  > identically. Clearing it means finding and deleting the transcript by hand,
  > which nothing in the output suggests.
  >
  > This collides with the standing invariant that uncertainty is first-class.
  > A degenerate repeat is at worst an indeterminate result about one
  > requirement; it is not grounds for producing nothing.
  >
  > ## It is intermittent
  >
  > Run 2 (`dogfood-logs/265-gate1-run2/`) issued the byte-identical request
  > live after the transcript was deleted, and returned a clean, complete answer
  > — 18 requirements, 17 with obligations, no open questions. Same model, same
  > seed, same input. So this is not a property of the task file, and no
  > rewording avoids it.
  >
  > ## Suggested direction
  >
  > Compare dispositions for equality **ignoring ids** — the ids carry no
  > meaning the pipeline does not assign itself, and `_unique` already renames
  > collisions. A second copy whose obligations match the first field for field
  > apart from their ids is a repeat, and should be dropped and recorded on
  > `UnusableAnswerLog` as a degenerate generation, exactly as the verbatim case
  > already is.
  >
  > Deliberately narrower than "drop any duplicate": a copy that differs in a
  > `description`, `type` or `source_quote` is still a real contradiction and
  > must still raise. This is the same shape of fix as #248, one level up — #248
  > collapses a repeated **obligation** inside one disposition, this collapses a
  > repeated **disposition** inside one response.
  >
  > Worth deciding alongside it: whether a `SchemaValidationError` from one
  > batch should end the run at all, or be recorded against that batch's
  > requirements while the rest of the review proceeds. That is the same
  > argument #275 makes about one omitted recommendation aborting thirteen.
  >
  > ## Acceptance
  >
  > - A response that returns one requirement's disposition twice, identical
  >   except for ids, yields that requirement's obligations once and completes.
  > - The collapse is recorded on `UnusableAnswerLog`, not silent.
  > - A second disposition differing in any field other than an id still raises.
  > - A test drives `decompose` through the path, not only the helper.
  >
  > Evidence: `dogfood-logs/265-gate1-run1/` (`judgement.md`), and
  > `dogfood-logs/265-gate1-run2/` for the clean re-issue of the same request.
- **Status:** filed (#298, sub-issue of #181). A `Related:` line was added at
  filing time, beyond the approved draft.

### [2026-08-20] An imperative Task headline yields an obligation that states an instruction, not a property
- **Kind:** filing (comment on existing issue #297)
- **Found during:** #265, Gate 1, runs 2 and 3
- **Where:** `dogfood-logs/265-gate1-run3/output.log`, requirement `task-01`
- **Severity:** nice-to-have — #297 already owns the defect; this adds a variant
  it does not cover
- **What's wrong:** #297 is about an imperative headline losing its verb and
  producing an ungrammatical obligation. This run shows the other outcome: the
  imperative is carried through **intact and grammatical**, so the obligation
  reads *"Make the model requests of a single review run open alike wherever they
  carry the same content, so …"* — a well-formed instruction rather than a
  property that could be true or false of the code. The grammar is not the
  defect; carrying the mood is.
- **Why I didn't act:** #297 owns it, and rewriting the mandate a third time to
  dodge it would be tuning the input. The headline is ordinary house style.
- **Drafted fix:** comment on #297:

  > A variant from #265's Gate 1 (`dogfood-logs/265-gate1-run3/`), worth adding
  > because it shows the grammar is not what is wrong.
  >
  > Headline: *"Make the model requests of a single review run open alike
  > wherever they carry the same content, so a provider that can reuse a
  > repeated opening has as long an opening to reuse as the run allows."*
  >
  > Derived obligation: *"Make the model requests of a single review run open
  > alike wherever they carry the same content, so shared content is written the
  > same way in each request and appears as long a reusable opening as the run
  > allows."*
  >
  > Here the verb survives and the sentence is well formed — the failure in this
  > issue's original instance does not occur. What survives with it is the
  > **imperative mood**, so the obligation states a thing to do rather than a
  > property that is true or false of a diff. Every downstream stage asks
  > "is this satisfied?", which is not a question an instruction answers.
  >
  > That suggests the fix is not repairing the verb but converting the mood:
  > an obligation derived from an imperative should be restated in the
  > indicative, as the Constraints in the same file already are.
  >
  > A second instance for this issue's other Acceptance bullet, from run 2 of the
  > same gate: before the headline was reworded, `task-01` yielded a single
  > obligation conjoining `constraint-01` and `constraint-02`. Because it
  > restates *two* constraints, it matches neither on its own and the linker
  > merged it with neither — so a composite restatement is strictly harder to
  > reconcile than the single-constraint restatement that bullet describes.
- **Status:** filed (#297 comment)

### [2026-08-20] A dogfood `output.log` can come back empty with exit 0
- **Kind:** defect (working procedure, not the tool)
- **Found during:** #265, Gate 1, runs 2 and 3
- **Where:** `CLAUDE.md`, *Dogfooding — the review gates*
- **Severity:** nice-to-have
- **What's wrong:** twice in one gate, `acceptance decompose … > output.log`
  exited 0 and left a **zero-byte** file; re-running the identical command after
  `rm -f` produced the full 6.9 KB both times. Both empty files had mode `0600`
  where a shell redirect normally gives `0644`. A silently empty log destroys the
  dogfood run's only durable record while reporting success — and the gate
  procedure requires that file.
- **I could not reproduce it, and the obvious explanation is wrong.** The
  hypothesis was that it happens when the run issues live calls. Tested with a
  probe task file edited to force a live decompose call and redirected to a
  file: 6,551 bytes, no failure. So there is no mechanism here and **nothing is
  filed against the tool** — this looks like a shell or sandbox artifact.
- **Why I didn't act:** unreproducible, and out of #265's area regardless.
- **Drafted fix — recommendation: one line in `CLAUDE.md`,** under the
  `dogfood-logs/` layout: *"Check `output.log` is non-empty after writing it. A
  redirect has twice produced a zero-byte log on a successful run."*
  **Rejected alternative:** chasing the cause. Two occurrences, no reproduction,
  and the check costs one `wc -c`.
- **Status:** fixed (human decision, 2026-08-20 — "just fix the CLAUDE.md issue").
  The line landed under the `dogfood-logs/` layout in *Dogfooding — the review
  gates*, stating plainly that the cause is unknown and that the live-calls
  hypothesis was tested and disproved.

### [2026-08-20] Should a rating be allowed to FALL without naming a change?
- **Kind:** decision
- **Found during:** #292, Gate 2, run 1
- **Where:** `src/acceptance/evidence/discrimination.py::judge_discrimination`,
  the anchored rejection
- **Severity:** blocker — it decides what #292 actually delivers, and #292's
  Acceptance item about `tests/fixtures/rating-stability/` is what surfaced it
- **What's wrong:** the rejection as implemented is **symmetric**: a rating that
  moves without resting on a supplied change is held whichever way it moved.
  `DR-180` says the two directions are not symmetric — in 7 of its 8 unstable
  obligations the LOW rating was the correct one, and `strongly supported`
  issued when unearned is the dangerous failure. So this shape is reachable: a
  criterion is anchored because its test file changed; the judge correctly
  downgrades it because it has finally noticed a pre-existing hole unrelated to
  that change; it names nothing, because none of the changes is the reason; the
  unearned `strongly_supported` is held. That is `DR-180`'s defect re-created by
  the fix for a different one.
- **Why I didn't act:** it changes what #292 delivers and the evidence points
  both ways. Deciding it quietly is exactly what *Surface open decisions* forbids.
- **Recommendation:** enforce **asymmetrically** — require a justification to
  RAISE a rating, and let a fall through unjustified. The counter-argument is
  #269's 37→4 collapse, which was a mass fall and was wrong; the answer to it is
  that the collapse was caused by re-judging criteria that should never have been
  re-judged, which is **#293's** deliverable. Using #292's rule to suppress
  downgrades makes one issue pay for another's gap, in the direction `DR-180`
  names as dangerous.
- **Alternative rejected:** keep it symmetric and rely on the prompt plus the
  schema enum to make omission rare. Rejected because "rare" is not a property
  this project accepts in place of enforcement, and the failure is silent —
  a held STRONG looks exactly like an earned one.
- **Status:** resolved 2026-08-20 — **human decision: keep it symmetric.** My
  recommendation was rejected. The rule is: *every change to a prior judgement,
  anywhere in the pipeline, must be tied to a changed input.* No exception for
  the direction of travel. The `DR-180` problem I was pointing at is real but is
  a **separate** problem — making the FIRST judgement right — and is not to be
  solved by tolerating unexplained movement in later ones. Recorded in
  `DR-292`; the pipeline-wide half belongs to #286.

### [2026-08-20] A review run reaches into `benchmark/` for a model call that names no stage
- **Kind:** filing (new sub-issue of #184)
- **Found during:** #292, Gate 1, run 1
- **Where:** `src/acceptance/requirement/carry.py:166-171` calls
  `src/acceptance/benchmark/alignment.py:77`
- **Severity:** should-fix — a green guard over a violated constraint, and a
  layering violation `CLAUDE.md` states as a structural fact
- **What's wrong:** two things, one fix.

  1. `align_obligations()` at `benchmark/alignment.py:77` calls
     `client.complete(messages, _Alignment)` with no `stage=`, so
     `ModelClient._observe_call` (`llm.py:405`) labels it
     `UNKNOWN_STAGE`. #285's constraint is that no model call the review
     pipeline issues reports its stage as unknown. `decompose` printed an
     `unknown` row: 1 call, 881 prompt / 48 output tokens.
  2. **`plan_carry` calls benchmark code from the review path.**
     `requirement/carry.py:166` does a function-local
     `from acceptance.benchmark.alignment import align_obligations` and calls it
     at `:171`. `align_obligations`' own docstring (`alignment.py:17-18`) says it
     "runs against known ground truth, not in the product's own review path",
     and `CLAUDE.md` states `benchmark/` "is not part of a review run". Both are
     false as written.
- **Why the guard is green:** `tests/test_stage_attribution.py` passes 8/8. Its
  AST scan (`:88`) filters `_EXCLUDED = ("benchmark",)` **by path**, so the
  offending site is excluded — and `carry.py`'s in-function import hides the
  reachability from a per-module scan regardless. Its wiring test (`:179`) does
  run a real `run_review`, but with no ledger prior, so `plan_carry` returns at
  `carry.py:115-119` before reaching the guard at `:165` and the call never
  happens. **The only path that reaches the defect is the one path the wiring
  test does not take.**
- **Why it now fires on nearly every run:** the guard at `carry.py:165` needs a
  prior ledger entry plus residue on both sides. #251's triage changed `CLAUDE.md`
  to require `--continue` on every Gate 1 and Gate 2 re-run, which supplies that
  prior — so a condition that used to be rare is now the default.
- **Why I didn't act:** out of scope for #292, and it touches
  `requirement/carry.py::plan_carry`, which **#291 already rewrites** on its
  unpushed branch. Fixing it here would collide.
- **Drafted fix:** file as a sub-issue of #184.

  > **Title:** A review run reaches into `benchmark/` for a model call that names no stage
  >
  > Child of #184. Labels: `bug`, `track:checker`.
  >
  > ## What happens
  >
  > A `decompose` run continued with `--continue` prints an `unknown` row in its
  > per-stage usage breakdown:
  >
  > ```
  > decompose           1 (1 live / 0 replayed)   6,481     734
  > obligation linking  2 (2 live / 0 replayed)   1,791     127
  > unknown             1 (1 live / 0 replayed)     881      48
  > ```
  >
  > The call is `align_obligations()` at `benchmark/alignment.py:77`, which
  > passes no `stage=`, so `ModelClient._observe_call` (`llm.py:405`) labels it
  > `UNKNOWN_STAGE`. This violates #285's constraint that no model call the
  > review pipeline issues reports its stage as unknown.
  >
  > ## The larger half
  >
  > It is reached from **product** code. `requirement/carry.py:166` imports
  > `acceptance.benchmark.alignment` inside `plan_carry()` and calls it at `:171`,
  > guarded at `:165` by a prior ledger entry plus unmatched residue on both
  > sides. So the review path depends on the measurement harness.
  >
  > `align_obligations`' docstring says the opposite (`alignment.py:17-18`):
  > *"This is benchmark measurement infrastructure — it runs against known ground
  > truth, not in the product's own review path."* `CLAUDE.md` says
  > *"`benchmark/` is the measurement harness; it is not part of a review run."*
  > Both are now false.
  >
  > ## Why no test caught it
  >
  > `tests/test_stage_attribution.py` passes 8/8.
  >
  > - Its AST scan (`:88`) excludes `benchmark/` **by path**, so the site is
  >   outside what it polices. The scan has no notion of "reachable from the
  >   review pipeline", and the in-function import would defeat a per-module
  >   scan anyway.
  > - Its wiring test (`:179`) runs a real `run_review`, but passes no ledger
  >   prior, so `plan_carry` returns early at `carry.py:115-119` and never
  >   reaches the call.
  >
  > The one path that reaches the defect is the one path the wiring test does
  > not take — and since `CLAUDE.md` now requires `--continue` on every gate
  > re-run, that path is the common case.
  >
  > ## Acceptance
  >
  > - The requirement-alignment call names the stage that issued it, and no
  >   `decompose` or `check` run reports a stage of `unknown`.
  > - A test drives a run **with a ledger prior and residue on both sides** —
  >   the path that reaches `align_obligations` — and fails on an unattributed
  >   call.
  > - No module under `benchmark/` is imported from the review path, or the
  >   statements to the contrary in `alignment.py`'s docstring and `CLAUDE.md`
  >   are corrected to match a deliberate decision.
  >
  > ## Sequencing
  >
  > Touches `requirement/carry.py::plan_carry`, which #291 rewrites on an
  > unpushed branch. Sequence after #291 lands, or fold into it.
  >
  > Evidence: `dogfood-logs/292-gate1-run1/`, `judgement.md` Finding 3.
- **Status:** filed (#296, sub-issue of #184)

### [2026-08-20] The Task headline yields a duplicate obligation with the verb left unconjugated
- **Kind:** filing (new sub-issue of #181)
- **Found during:** #292, Gate 1, run 1
- **Where:** `src/acceptance/requirement/obligations.py` (decomposition); evidence
  in `dogfood-logs/292-gate1-run1/output.log`, requirement `task-01`
- **Severity:** should-fix — it manufactures a spurious obligation that mapping
  and evidence judgement then spend a Gate 2 on
- **What's wrong:** the headline *"Make a changed test-evidence rating justify
  itself."* produced two obligations. One is a fair restatement; the other,
  `changed-test-evidence-rating-justify-itself`, is *"A changed test-evidence
  rating justify itself."* — the imperative "Make" stripped without the verb
  being repaired, and typed `test_demand` rather than `functional`. It also
  duplicates `constraint-04`, which states the same rule grammatically.
- **Why I didn't act:** out of scope for #292, and rewording `current-task.md` to
  dodge it would be tuning the input around a tool defect rather than fixing weak
  wording. The headline is ordinary English, and #251's run 5 headline was
  imperative too and decomposed cleanly — so the mood is not the trigger.
- **Drafted fix:** file as a sub-issue of #181.

  > **Title:** A Task headline in the imperative yields an obligation with the verb left unconjugated
  >
  > Child of #181. Labels: `bug`, `track:checker`.
  >
  > ## What happens
  >
  > #292's Gate 1 run 1 gave the decomposer this Task headline:
  >
  > > Make a changed test-evidence rating justify itself.
  >
  > `task-01` yielded two obligations. The second is
  > `changed-test-evidence-rating-justify-itself`, described as *"A changed
  > test-evidence rating justify itself."* — the imperative verb "Make" was
  > removed and the remaining "justify" was left uninflected, producing a
  > sentence that is not grammatical and an obligation that is a bare
  > restatement of the headline.
  >
  > It is typed `test_demand`, not `functional`, so it will be carried into
  > mapping and evidence judgement as a demand for a test of a sentence that
  > states no behavior distinct from `constraint-04`
  > (`changed-rating-names-one-given-change`), which says the same rule
  > grammatically.
  >
  > ## Why it is not just cosmetic
  >
  > A duplicate obligation is a criterion mapping must find tests for and the
  > judge must rate. It cannot be strongly supported on its own terms because it
  > names no behavior of its own, so it is a standing source of a
  > less-than-clean Gate 2 that no code change can close.
  >
  > ## Not the input's fault
  >
  > #251's Gate 1 run 5 (`dogfood-logs/251-gate1-run5/`) used an imperative
  > headline of the same shape — *"Re-judge a criterion's test evidence only
  > when … and make a changed rating justify itself."* — and produced two clean,
  > grammatical obligations. The imperative mood alone does not trigger it.
  >
  > ## Acceptance
  >
  > - A Task headline in the imperative yields obligation descriptions that are
  >   grammatical sentences.
  > - An obligation that restates a Constraint verbatim in different words is
  >   merged with it rather than carried alongside it.
  >
  > Evidence: `dogfood-logs/292-gate1-run1/output.log`, `judgement.md` Finding 1.
- **Status:** filed (#297, sub-issue of #181)

### [2026-08-20] A third instance of the unreconciled linking triangle, in #292's Gate 1
- **Kind:** filing (comment on existing issue #242)
- **Found during:** #292, Gate 1, run 1
- **Where:** `src/acceptance/requirement/linking.py`; evidence in
  `dogfood-logs/292-gate1-run1/output.log`, final block
- **Severity:** nice-to-have — a known, already-filed defect; this only adds an
  instance to it
- **What's wrong:** three obligations were linked transitively but at least one
  pair among them was denied, so none merged:
  `stored-rating-and-changes-recorded-with-judgement-request` (constraint-03),
  `changed-criterion-gets-stored-rating-and-dependency-changes` (completion-02),
  `stored-rating-and-dependency-changes-in-request` (completion-03).
  `constraint-03` and `completion-03` are the same sentence in the same words, so
  this is a genuine redundancy the linker should have collapsed.
- **Why I didn't act:** #242 already owns this defect; #251's Gate 1 runs 3 and 5
  hit the same shape and accepted it as residual redundancy.
- **Drafted fix:** comment on #242.

  > A third instance, from #292's Gate 1 run 1
  > (`dogfood-logs/292-gate1-run1/`), notable because the redundancy is exact
  > rather than approximate: `constraint-03` and `completion-03` in the task file
  > are the **same sentence in the same words**, and their two obligations still
  > did not merge —
  > `stored-rating-and-changes-recorded-with-judgement-request` and
  > `stored-rating-and-dependency-changes-in-request`, with
  > `changed-criterion-gets-stored-rating-and-dependency-changes` as the third
  > corner. The linker merged the easier pair in the same run
  > (`rejected-judgement-reported` across `constraint-07` and `completion-07`),
  > so the failure is specific to the triangle, not to merging in general.
  >
  > Worth recording alongside it: these task files deliberately mirror each
  > Constraint as a Completion expectation, so near-duplicate pairs are the
  > format's normal output and the linker meets them on every run.
- **Status:** filed (#242 comment)

### [2026-08-19] #225 in a controlled pair — a rating fell on a diff that only added tests, and the prescription it gained is satisfied by one of them
- **Kind:** filing (comment on existing issue #225)
- **Found during:** #258, Gate 2, runs 3 and 4
- **Where:** `dogfood-logs/258-gate2-run3/` and `-run4/`
- **Severity:** should-fix — it is why #258's gate moved away from clean while
  its evidence grew
- **What's wrong:** the only difference between the two runs is one commit that
  adds six tests. Three obligations improved and a fourth — the sole
  `strongly supported` one — fell to `partially supported`, leaving **zero**
  strongly supported. The prescription it gained names a defect that a test in
  the same diff detects; the mapping cited that test against three *other*
  obligations.
- **Why I didn't act:** #225 owns it, and nothing #258 can write fixes a rating
  that falls when evidence is added.
- **Drafted fix:** comment on #225:

  > A controlled instance of both halves of this title, from #258's Gate 2 runs
  > 3 and 4 (`dogfood-logs/258-gate2-run3/`, `-run4/`).
  >
  > The pair is controlled in the way that matters: same base, same mandate, and
  > the head differs by **one commit that only adds tests**. The source under
  > review is byte-identical.
  >
  > ```
  > Changes since a752f82c:
  >   moved:
  >     - A test asserts that parsing succeeds for every committed task file …
  >         test evidence: strongly supported -> partially supported
  >     - No test reads the task file at the repository root.
  >         test evidence: indeterminate -> partially supported
  >     - A test run reports no failures when no task file is present …
  >         test evidence: unsupported -> partially supported
  >     - No test's outcome or case list depends on the task file …
  >         test evidence: unsupported -> partially supported
  > ```
  >
  > Three obligations rose. The one that had been `strongly supported` fell, so
  > the review went from one strongly-supported obligation to **none** while
  > strictly gaining evidence.
  >
  > The second half of the title lands too, and slightly harder than the original
  > instance. Obligation 1's new prescription:
  >
  > > **detects:** Parser silently skips one committed file by not including it in
  > > the parametrized corpus.
  >
  > `tests/requirement/test_task_file_corpus.py::test_the_parse_test_enumerates_the_corpus_and_nothing_else`
  > is in the diff and asserts exactly that — the parametrize's argvalues equal
  > `committed_task_files()`, so a file omitted from the parametrized corpus
  > fails it. It was not cited against obligation 1. It **was** cited against
  > obligations 6, 7 and 10 in the same report, so this is not a discovery
  > failure: the test was found, judged relevant three times, and the obligation
  > whose prescription it answers was not one of them.
  >
  > Worth recording what improved in the same run, so the report is not read as
  > uniformly worse: obligations with `(no mapped test)` went from three to zero.
  > The mapping got better and the ratings got worse.
  >
  > ## Two more runs, and the cleanest instance is in run 5
  >
  > Runs 5 and 6 added six more tests, closing eight obligations and then two
  > more. In run 5, obligation 12's block reads — prescription and citation two
  > lines apart:
  >
  > ```
  >        test evidence: partially supported  [tier: static]
  >          12.2  tests/requirement/test_task_file_corpus.py::test_an_entry_whose_target_is_missing_is_omitted
  >          recommended test: The region-coverage case list excludes at least one path that is absent from the tree.
  >            detects: The corpus builder omits a present file as well as the missing one.
  > ```
  >
  > That test asserts `committed_task_files(tmp_path) == [real]`: the dangling
  > entry omitted, the real one kept — exactly the named defect. The stage cited
  > it as the obligation's evidence and prescribed it in the same breath, with no
  > second test in between.
  >
  > In run 6, on a diff that only added tests and fixed a docstring, that same
  > obligation went **`partially supported -> unsupported`** — no mapped test —
  > while the test above sat unchanged in the tree, and a second obligation went
  > `strongly supported -> partially supported`. Across four runs the same
  > obligations were rated 1, 0, 8 and 9 strongly supported over monotonically
  > increasing evidence.
  >
  > One more datum for the same file: **every defect statement changed between
  > run 3 and run 4** — fourteen of fourteen, for obligations whose text never
  > moved and against source that never changed. Whatever the prescription
  > describes, it is not a stable property of the gap.
- **Status:** filed (#225 comment)

### [2026-08-19] Recommendations prescribe tests for behavior the mandate declares out of scope
- **Kind:** filing (new issue, child of #185)
- **Found during:** #258, Gate 2, run 3
- **Where:** `src/acceptance/coverage/recommendations.py` — the stage's prompt
  never sees the scope exclusions
- **Severity:** should-fix — it makes a gate unreachable by asking for work the
  mandate forbade
- **What's wrong:** two of the thirteen prescriptions ask for parser edge cases —
  an empty-section format, and an off-by-one span boundary — when *"how a task
  file is parsed into sections"* is `exclusion-02` of the same task file, which
  the same report shows as `addressed`. The tool holds the exclusion and
  prescribes against it in one run.
- **Why I didn't act:** #258 touches `tests/` only, and the fix is a prompt
  change that re-records the recommendation stage.
- **Drafted fix:** file as a child of #185, `bug` / `track:checker`:

  > **Title:** Test recommendations cross the mandate's own scope exclusions
  >
  > From #258's Gate 2 run 3 (`dogfood-logs/258-gate2-run3/`). The task file
  > declares five scope exclusions, among them:
  >
  > ```
  > ## Scope exclusions
  > - How a task file is parsed into sections.
  > ```
  >
  > which the report renders as obligation 16, `addressed`, *"examined 7 changes
  > across 5 files; none breaches this boundary."* Two prescriptions in the same
  > report ask for exactly that behavior:
  >
  > | obligation | prescribed input | defect it claims to catch |
  > |---|---|---|
  > | 8, `parse-test-nonempty-sections` | *"a fixture that contains one or more empty sections or edge-case formatting"* | *"Parser preserves non-empty sections for the specific tested files but would fail on an untested edge-case format"* |
  > | 9, `parse-test-span-roundtrip` | *"a fixture whose spans are adjacent to punctuation, blank lines, or section boundaries so an off-by-one span bug changes the extracted text"* | *"Parsed spans use off-by-one boundaries"* |
  >
  > Both are defects **in the parser**, which this mandate excluded. Writing
  > either test would be work the mandate forbade, and not writing it holds the
  > obligation at `partially supported`, so the gate cannot be reached by any
  > action the mandate permits.
  >
  > `_render_prompt` supplies the criterion, its evidence class, the surviving
  > defects and the diff. It supplies no exclusions, so the stage cannot know.
  > The obligations carrying them are in the same review — five of them, each
  > `satisfied_by_absence`, each already decided at decomposition — so this is a
  > matter of passing what the review already holds, not of deriving anything
  > new.
  >
  > Suggested: render the exclusion obligations into the recommendation prompt as
  > boundaries the prescribed test must not require crossing, and reject or
  > re-ask for a prescription whose required inputs are an exclusion's subject.
  > The weaker version — prompt-only, no validation — is worth having on its own.
- **Status:** filed (#282, sub-issue of #185). A *Where* and an *Acceptance*
  section were added at filing time, beyond the approved draft.

### [2026-08-19] A prescription's `detects` names a defect that would not violate the obligation
- **Kind:** filing (new issue, child of #185)
- **Found during:** #258, Gate 2, run 3
- **Where:** `src/acceptance/coverage/recommendations.py`, `_Recommendation.plausible_defect`
- **Severity:** should-fix
- **What's wrong:** obligation 11 is *"The region-coverage case list is
  non-empty."* Its prescription is to catch *"the case list is non-empty but
  missing some intended coverage cases"* — a defect that satisfies the
  obligation. A test built to that spec cannot be evidence for it, so the
  obligation stays `partially supported` however the test is written.
- **Why I didn't act:** out of #258's area, and it needs a validation step the
  stage does not have.
- **Drafted fix:** file as a child of #185, `bug` / `track:checker`:

  > **Title:** A prescribed test's target defect does not always violate the obligation
  >
  > From #258's Gate 2 run 3 (`dogfood-logs/258-gate2-run3/`). The system prompt
  > is explicit that *"the test you prescribe must catch exactly that defect"*,
  > and the defect is what makes the test discriminating. Three of thirteen
  > prescriptions name a defect that is not a violation of the criterion:
  >
  > - **Obligation 11** — criterion *"the region-coverage case list is
  >   non-empty"*; defect *"the case list is non-empty but missing some intended
  >   coverage cases"*. The defect states the criterion holds.
  > - **Obligation 12** — criterion *"the case list omits a path that is not
  >   present in the tree"*; defect *"a different missing path is omitted
  >   correctly, but the specific dangling symlink in the test is still
  >   included"* — circular: the defect is defined in terms of the test that is
  >   being prescribed to find it.
  > - **Obligation 2** — criterion *"a test asserts the case list is non-empty"*;
  >   defect *"the case list is populated only in some environments"*, which no
  >   test run in one environment can falsify.
  >
  > These are not weak prescriptions; they are unreachable ones. An obligation
  > whose prescribed defect cannot violate it can never leave `partially
  > supported`, which turns a gate that requires *strongly supported* into one
  > that cannot be passed. Related in symptom to #225/#252 (ratings held down by
  > defects no test can kill), but distinct in cause: this is the *defect
  > statement* being wrong, not the rating moving.
  >
  > Suggested: a cheap check with real teeth — ask the stage, in the same
  > constrained response, to state which part of the criterion the defect
  > violates, and reject a prescription that cannot. It is the same shape as the
  > `required_evidence_reason` #271 added at decomposition, and it makes the
  > claim falsifiable by a reader.
  >
  > ## Update after three more runs: this is the whole residue
  >
  > #258 then wrote ten tests against the prescriptions, over runs 4, 5 and 6,
  > taking the weak set from 13 to 5. **All five survivors are this defect**, and
  > they are what now stands between that branch and a clean gate:
  >
  > | obligation | defect the prescription names | would it violate the obligation? |
  > |---|---|---|
  > | `…-non-empty-test` | *"only contains a filtered subset but still at least one item"* | no — still non-empty |
  > | `…-stays-within-dogfood-logs-test` | *"includes only dogfood-logs paths but also duplicates one"* | no — all still under `dogfood-logs/` |
  > | `…-case-list-source` | *"also includes a synthetic in-memory case not backed by a file"* | no |
  > | `…-case-list-nonempty` | *"contains only one case when several should exist"* | no — still non-empty |
  > | `…-omits-missing-path` | *"excludes at least one path that is absent from the tree"* | **that is the obligation's own text** |
  >
  > The last one is the limiting case: the prescription asks for a test that
  > catches the criterion **being satisfied**. Nothing can be written against it,
  > because there is nothing to detect. An obligation in this state cannot reach
  > `strongly supported` by any amount of work, so a gate that requires it is
  > unreachable rather than demanding — see `dogfood-logs/258-gate2-run6/`.
- **Status:** filed (#283, sub-issue of #185). A *Where* and an *Acceptance*
  section were added at filing time, beyond the approved draft.

### [2026-08-19] #266 landed and the recommendation abort survived it — one omission of thirteen still destroys the whole report
- **Kind:** filing (new issue, child of #185)
- **Found during:** #258, Gate 2, run 2
- **Where:** `src/acceptance/coverage/recommendations.py:195`
- **Severity:** blocker — #258's Gate 2 has now been unassessable twice, and the
  second time was against the tool that was fixed for the first
- **What's wrong:** #266 moved the *"is a test owed here at all"* judgement up to
  decomposition and made silence the only thing `recommend_tests` rejects. It
  worked for its own cases: the two obligations that aborted #258's run 1 were
  both answered this time. But the model omitted a **different** criterion, and
  the stage still converts one omission out of thirteen into a hard abort — no
  report, no verdict, no findings for the other twelve, and no retry anywhere on
  the path.
- **Why I didn't act:** #258 touches `tests/` only; the abort is in
  `coverage/`, and the fix needs a design call on what the report says about an
  obligation whose recommendation was never obtained. Same reason as last time.
- **Drafted fix:** file as a child of #185, `bug` / `track:checker`:

  > **Title:** A single omitted recommendation still aborts the entire review, after #266
  >
  > #266 fixed the *cause* it was filed for and left the *disposition* in place.
  > From #258's Gate 2 run 2 (`dogfood-logs/258-gate2-run2/`), against `main`
  > with #266 landed:
  >
  > ```
  > acceptance: model error: no recommendation for 1 of 13 weak obligation(s): no-root-task-file-read
  > ```
  >
  > The good news first: #266 works. The two obligations that aborted run 1 —
  > `region-coverage-case-list-omits-missing-path` and
  > `no-failures-without-root-task-file` — were both answered this time. Neither
  > was excused from needing a test at decomposition either; both came back
  > `code_and_tests`. The new axis fired only where it should have.
  >
  > What survived is the response to silence. Transcript
  > `adf65d6a…f993ed.json`, a single unpartitioned call:
  >
  > - 13 criteria supplied, 12 returned; the skipped one is at **position 4**,
  >   not the tail.
  > - `stop_reason: "stop"`, 2,901 completion tokens. Not truncation, and not the
  >   DR-164 call-size shed — positions 5–13 all came back.
  >
  > `_weak_obligations`' docstring argues that silence now has "no correct
  > reason", since `required_evidence` is decided upstream. That is a sound claim
  > about what the model *ought* to do and an unsound basis for what the stage
  > should do when it doesn't. A model that skips one of thirteen is not a
  > contract violation the review can be abandoned over; it is an indeterminate
  > result about **one** obligation.
  >
  > That is the invariant this collides with: *uncertainty is first-class —
  > `Indeterminate` and open-question outputs are valid, expected results.*
  > Recording the omission as an unusable answer, or as an `Indeterminate`
  > finding reading *"no recommendation was produced for this obligation"*,
  > would keep the review, keep the gate red for an honest and legible reason,
  > and lose exactly the one prescription. Aborting loses twelve good ones with
  > it. The guard's real purpose — that a silent omission must never be
  > indistinguishable from a complete answer — is served either way.
  >
  > A retry is worth considering alongside it, since there is currently none: one
  > re-ask for the missing ids only would likely close most instances, and what
  > survives a retry is a much stronger signal than what survives a first call.
  >
  > **On the cause, offered as a hypothesis rather than a finding:** the skipped
  > criterion at position 4, `no-root-task-file-read` (*"Test execution does not
  > access the repository-root task file"*), is a near-duplicate of position 3,
  > `no-root-task-file-read-check` (*"A check asserts that no test reads the task
  > file at the repository root"*) — a Constraint and its Completion twin,
  > arriving adjacently, describing one property from two sides. The model
  > answered the first and dropped the second. The competing explanation — that
  > criteria with no surviving-defect list get dropped — does **not** hold: three
  > criteria had none and two of them were answered. If the duplicate-pair
  > reading is right, this is #245 (twin obligations) manifesting as an abort two
  > stages downstream, which is an argument for fixing the disposition regardless
  > of how far #245 gets.
  >
  > Also still true and still worth fixing, carried over from #266: **the
  > transcript records no stop reason on the request side**, so separating
  > truncation from a short-but-complete answer means reconstructing it from
  > token counts.
- **Status:** filed (#275, sub-issue of #185). A *Where* and an *Acceptance*
  section were added at filing time, beyond the approved draft, so the issue is
  workable.

### [2026-08-19] #245 gains an instance where the twin split is visible without a report
- **Kind:** filing (comment on existing issue #245)
- **Found during:** #258, Gate 2, run 2
- **Where:** `dogfood-logs/258-gate2-run2/`, obligations `no-root-task-file-read`
  and `no-root-task-file-read-check`
- **Severity:** should-fix
- **What's wrong:** the Constraint `no-root-task-file-read` came back
  **`unsupported`** — no mapped test — while its Completion twin
  `no-root-task-file-read-check` came back `partially_supported`.
  `tests/test_root_task_file_is_not_read.py` exists, is 94 lines, and is exactly
  the test for both. One of the pair got it; the other got nothing.
- **Why I didn't act:** #245 already owns the twin split, and #258 cannot act on
  the finding anyway — the run aborted before rendering, so this is visible only
  in the recommendation call's input.
- **Drafted fix:** comment on #245:

  > Another instance, from #258's Gate 2 run 2 (`dogfood-logs/258-gate2-run2/`),
  > with two features the earlier ones did not have.
  >
  > The pair is `no-root-task-file-read` (Constraint: *"No test reads the task
  > file at the repository root"*) and `no-root-task-file-read-check`
  > (Completion: *"A check asserts that no test reads the task file at the
  > repository root"*). One test serves both —
  > `tests/test_root_task_file_is_not_read.py`, which is the whole point of the
  > delivery. The Completion twin was rated `partially_supported`; the Constraint
  > twin was rated **`unsupported`**, i.e. no mapped test at all.
  >
  > 1. **It is visible without a report.** The run aborted at the recommendation
  >    stage, so no §16 report was ever rendered. The split shows up in the
  >    *input* to that stage — the criteria list carries each obligation's
  >    evidence class — which means this failure mode can be observed even on
  >    runs that produce nothing.
  > 2. **It may not stop at a wrong rating.** The two obligations arrived
  >    adjacently in the recommendation call, and the second of the pair is
  >    exactly the criterion the model then silently skipped, aborting the review.
  >    That is one run and a hypothesis, not a demonstrated cause — but if it
  >    holds, the twin split is not only mis-rating obligations, it is feeding
  >    duplicate-looking criteria into a downstream call that answers them once.
  >    Filed separately as the disposition defect (child of #185).
- **Status:** filed (#245 comment) — the last line names #275, the number the
  disposition defect actually got.

### [2026-08-19] `decompose`'s text output hides the very field Gate 1 is required to check
- **Kind:** filing (new issue, child of #185)
- **Found during:** #258, Gate 1, run 3
- **Where:** `src/acceptance/cli.py:340-381`
- **Severity:** nice-to-have
- **What's wrong:** #266 added `required_evidence` and
  `required_evidence_reason` to every obligation, and the reason is the only
  thing a human can argue with when the tool decides an obligation needs no test.
  `decompose`'s text output renders neither. Reading them at Gate 1 means
  re-running with `--json` and writing a script to walk it.
- **Why I didn't act:** presentation, outside #258's area, and the workaround is
  one command.
- **Drafted fix:** file as a child of #185, `enhancement` / `track:checker`:

  > **Title:** `decompose` does not show `required_evidence` or its reason
  >
  > #266 made *"which kinds of evidence does this obligation require"* a
  > decomposition-time judgement, and the dogfooding procedure now requires
  > reading the stated reason at Gate 1 — a wrong *"no test is owed here"* is the
  > false green the design is most exposed to, and the reason is the only thing a
  > reader can argue with.
  >
  > `acceptance decompose` prints the requirement, the obligation id, its
  > `type/derivation` and its restated text. It does not print `required_evidence`,
  > `required_evidence_reason` or `satisfied_by_absence`. Checking them means
  > re-running with `--json` and parsing it by hand, which is what #258's Gate 1
  > run 3 had to do.
  >
  > Suggested: append the value to the existing bracket — `[test_demand/explicit,
  > tests_only]` — and print the reason under the restated text when one is
  > given, the way `report.py` already does for the rendered report. Only
  > obligations that departed from the `code_and_tests` default carry a reason,
  > so on a typical task file this adds a handful of lines.
- **Status:** filed (#276, sub-issue of #185). A *Where*, a *Deliverable* and an
  *Acceptance* section were added at filing time, beyond the approved draft.

### [2026-08-12] Scope-exclusion typing flips wholesale between two runs over the same requirements
- **Kind:** filing (comment on existing issue #205)
- **Found during:** #258, Gate 1, runs 1 and 2
- **Where:** `dogfood-logs/258-gate1-run1/output.log` and `…-run2/output.log`, `exclusion-01`…`exclusion-05`
- **Severity:** nice-to-have
- **What's wrong:** the five `## Scope exclusions` requirements are **byte-identical
  between the two runs** — the only edit between them was deleting a line from
  `## Completion expectations` — and their types share nothing across the pair:
  `human_review` ×5 in run 1, then `compatibility` ×1 + `functional` ×4 in run 2.
- **Why I didn't act:** #205 already owns assigning types in a pass of their own,
  and nothing in #258 depends on the exclusions' type.
- **Drafted fix:** comment on #205:

  > A sharper instance than #191's, from #258's Gate 1
  > (`dogfood-logs/258-gate1-run1/` and `…-run2/`), because here the two runs are
  > a controlled pair: the five exclusion requirements are byte-identical across
  > them, and the only change to the task file was one deleted line in a
  > *different* section.
  >
  > | requirement | run 1 | run 2 |
  > |---|---|---|
  > | `exclusion-01` | `human_review` | `compatibility` |
  > | `exclusion-02` | `human_review` | `functional` |
  > | `exclusion-03` | `human_review` | `functional` |
  > | `exclusion-04` | `human_review` | `functional` |
  > | `exclusion-05` | `human_review` | `functional` |
  >
  > Five for five, with **no overlap between the runs**. #191's instance showed
  > the type co-varying with the phrasing *within* one response; this shows it
  > moving wholesale *between* responses with the input held fixed. Together they
  > argue the type is a by-product of the sentence that came out rather than a
  > property of the requirement that went in.
  >
  > Worth recording what it does **not** cost today, so the priority is not
  > overstated: the type is consumed structurally in exactly one place,
  > `requirement/linking.py:171`, which keys on `TEST_DEMAND` alone. Neither
  > typing changes any downstream behavior on this task file, and `human_review`
  > as a *type* does not raise a human-review pause — that is the separate
  > `AdmissibleEvidence` axis. The defect is that the field carries no reliable
  > information, not that it currently misroutes anything.
- **Status:** filed (#205 comment). Two changes made at filing time: the stale
  `AdmissibleEvidence` name corrected to `required_evidence` (#266 renamed it),
  and a third run added — `dogfood-logs/258-gate1-run3/` re-decomposes run 2's
  task file under #266's changed prompt and reproduces run 2's typing exactly,
  which cuts against the finding and is on the record for that reason.

### [2026-08-12] The shard convention has no cleanup mechanism, only a rule
- **Kind:** decision
- **Found during:** #258, Gate 1 (raised) · #261, Gate 1 (migration landed)
- **Where:** `session-state/`, and `CLAUDE.md` *Repo layout*
- **Severity:** nice-to-have
- **What's wrong:** the shard itself is **done** — `session-state.md` migrated to
  `session-state/191.md`, `258.md` and `261.md` alongside it, and `CLAUDE.md`,
  `.acceptance/ignore` and the `/orient` skill all rewritten to the new path.
  What is still owed is the human's condition on approving it: that there be a
  way to clean up rather than accrete shards for tasks that have landed. The
  drafted rule — *"delete it when the task lands, so the directory is the list of
  what is actually in flight"* — is a convention, and conventions of exactly this
  kind are what `session-state.md` itself accreted under.
- **Why I didn't act:** out of scope for #261, which is formatter and lint gates.
  A mechanism here is a new script with its own tests, not a line of config.
- **Drafted fix — recommendation: the rule alone, for now.** Revisit only if a
  stale shard actually survives a landed task. The cheap check, if one is wanted
  later: a step that lists `session-state/*.md` whose issue number `gh` reports
  as closed. **Rejected alternative:** wiring it into CI — it would need `gh`
  auth in the workflow to answer "is this issue closed", which buys a
  nice-to-have at the cost of a credential in the build.
- **Status:** wont-fix (the rule alone, for now — human decision, 2026-08-19).
  Revisit only if a stale shard actually survives a landed task; the `gh`-driven
  check stays drafted above if it is ever wanted.
### [2026-08-12] #189's harness duplicates the client contract in two places, and both had silently drifted
- **Kind:** filing (new issue, child of #186)
- **Found during:** #191, taking the pre-change baseline
- **Where:** `src/acceptance/benchmark/instability.py` — `run_once` (client
  construction) and `ObservingClient.complete` (method signature)
- **Severity:** blocker — #191's Acceptance requires the harness to run
- **What's wrong:** the harness restates `ModelClient`'s contract in two places
  instead of delegating, and #259 broke **both**. Neither failed at import, at
  lint, or in #189's own 42 tests; both failed on the first genuine run, one
  after the other:

  1. `run_once` builds `ObservingClient(...)` field by field with five of the
     parameters `RunConfig.build_client()` passes. #259 added `embedding_model`
     to the factory, the hand-rolled copy never got it →
     `LLMError: this client has no embedding model configured` at
     `linking.py:285`.
  2. `ObservingClient.complete` pins the parameter list positionally. #259 added
     `stage_controls` → `TypeError: ObservingClient.complete() got an unexpected
     keyword argument 'stage_controls'`.
  3. `run_once` filters `client.observed` for `ObligationDiscrimination`, which
     the stage builds *after* `complete` returns — so it never crosses the client
     and the filter matched nothing, for every input. **This one did not raise.**
     It reported success with an empty `defect_verdict_distribution`, which is
     the only axis #191 moves. Fixed on the branch (`9ee0de9`) with the test that
     would have caught it; the other two are still uncovered.

  The class docstring already claims *"Delegation happens through
  `super().complete`, so recording, replay, request keying and determinism
  controls are untouched."* That claim was false for any parameter added after
  #189 closed.

  **Nothing caught it because nothing ever ran it.** #189's tests all inject a
  `client_factory`, so the default construction is never exercised, and **no
  baseline was ever recorded from #189** — so the harness sat broken from #259
  merging until #191 asked it for a number.
- **Why I didn't act *fully*:** two unblocking commits are on
  `191-partition-discrimination` (`24b3ea3`, and the `*args/**kwargs` forwarding
  fix) because #191's Acceptance is unreachable without them (*Working
  agreement* §4 exception). The **missing test** is the real fix and belongs to
  #186.
- **Drafted fix:** file as a child of #186, `bug` / `track:benchmark`:

  > **Title:** The instability harness restates the client contract in two places, and both drifted silently
  >
  > `benchmark/instability.py` duplicates `ModelClient`'s contract twice rather
  > than delegating. #259 broke both, and both stayed broken and invisible until
  > #191 took the first real baseline:
  >
  > | site | what it duplicates | what #259 added | symptom |
  > |---|---|---|---|
  > | `run_once` | `RunConfig.build_client()`'s parameter set | `embedding_model` | `LLMError: this client has no embedding model configured` |
  > | `ObservingClient.complete` | `ModelClient.complete`'s signature | `stage_controls` | `TypeError: unexpected keyword argument 'stage_controls'` |
  >
  > The class docstring asserts that delegation leaves recording, replay, request
  > keying and determinism controls untouched. Positionally pinning the signature
  > makes that false for every parameter added afterwards — the second failure is
  > the docstring's own claim being violated by the code beneath it.
  >
  > **The fix that matters is the missing test.** #189's 42 tests all inject a
  > `client_factory`, so the default construction path — the one every real
  > caller takes — is never exercised. This is exactly the shape CLAUDE.md warns
  > about: *a helper with a good unit test that the pipeline never actually
  > calls.* A test must run the harness through its default construction, over a
  > tiny recorded case, and fail if the pipeline's client gains a parameter the
  > harness does not pass.
  >
  > Worth recording as evidence for #253 (determinism as one owned component):
  > this is the fifth place holding part of the client contract, and the two that
  > drifted were both copies.
  >
  > The unblocking commits are on `191-partition-discrimination`; this issue is
  > the test that would have caught it.
  >
  > ## Third instance, and the one that matters most
  >
  > With the two crashes fixed, the run completes — and reports
  > **`defect_verdict_distribution` = 0 across all three runs.** The defect-verdict
  > axis, which is the axis #189 was built for and the only axis #191 can move,
  > measured nothing.
  >
  > This is not an empty case. `run_once` collects:
  >
  > ```python
  > discriminations = [
  >     item
  >     for observed in client.observed
  >     if isinstance(observed, list)
  >     for item in observed
  >     if isinstance(item, ObligationDiscrimination)
  > ]
  > ```
  >
  > but `judge_discrimination` constructs its `ObligationDiscrimination` objects
  > **after** `client.complete` returns — the client only ever observes the
  > `_Discrimination` schema object. The filter cannot match, for any input. Both
  > halves are in the repo today; this is a code-level certainty, corroborated by
  > the measured zero rather than inferred from it.
  >
  > So the harness has **never** measured defect verdicts, and #189 closed
  > without anyone noticing because no baseline was ever taken.
  >
  > **This blocks #191**, whose Acceptance requires the harness to report lower
  > resample variance than a pre-change baseline. There is no such baseline on the
  > discrimination axis until this is fixed, and #191 must not be judged against
  > a number the instrument cannot produce.
- **Status:** filed (#289, sub-issue of #186) — **a blocker for #191**

### [2026-08-12] A one-sided requirement is derived as a two-sided one — "does not reduce" became "preserves the number"
- **Kind:** filing (new issue, child of #181)
- **Found during:** #191, Gate 1
- **Where:** `dogfood-logs/191-gate1-run1/output.log`, `constraint-11`
- **Severity:** should-fix
- **What's wrong:** the requirement reads *"The change does not reduce the
  defects the tool identifies."* The derived obligation reads *"The change
  preserves the number of defects the tool identifies."* A one-sided bound became
  a two-sided equality. "Does not reduce" permits finding **more** defects, which
  is the desirable direction; "preserves the number" forbids it. The obligation
  as derived is one a correct implementation fails, and on this task file it
  inverts DR-180's governing constraint — *stability must not be bought by
  blunting the judge*, whose whole point is that the defect count may rise.
- **Why I didn't act:** the source wording is not weak, so this is not the
  sanctioned rewrite. "Does not reduce" is unambiguous; the decomposer dropped a
  quantifier. Rewriting the task file to work around it would hide a real defect,
  which is the one thing the gate forbids.
- **Drafted fix:** file as a child of #181, `bug` / `track:checker`:

  > **Title:** A one-sided requirement is derived as a two-sided one, inverting what it permits
  >
  > From #191's Gate 1 (`dogfood-logs/191-gate1-run1/`):
  >
  > | | text |
  > |---|---|
  > | requirement `constraint-11` | The change does not reduce the defects the tool identifies. |
  > | derived obligation | The change **preserves the number of** defects the tool identifies. |
  >
  > `does not reduce` is a lower bound. `preserves the number` is an equality. The
  > derivation silently added an upper bound the mandate does not state, and the
  > added bound forbids the improvement the requirement exists to protect — on
  > this task file, a defect count that *rises* is the success condition
  > (DR-180: *stability must not be bought by blunting the judge*).
  >
  > Worth separating from #223 and #210, which are about an obligation being
  > attached to the **wrong requirement**. Here the link is correct and the
  > requirement is faithfully identified; the loss is inside the restatement, in
  > a single quantifier. That is a different failure and probably a different
  > fix — #223's is a similarity judgement, this is a paraphrase that does not
  > preserve entailment.
  >
  > Suggested acceptance: an obligation derived from a one-sided requirement
  > (`does not reduce`, `at least`, `no more than`, `never fewer than`) states the
  > same bound in the same direction, and does not close the open side.
  >
  > The remaining 27 obligations in this run are faithful, and the run is
  > otherwise the cleanest in the logs — 1:1, no composites, no open questions —
  > so this is a narrow defect, not a symptom of a bad run.
- **Status:** filed (#262)

### [2026-08-12] Structurally identical scope exclusions get two different obligation types in one run
- **Kind:** filing (comment on existing issue #205)
- **Found during:** #191, Gate 1
- **Where:** `dogfood-logs/191-gate1-run1/output.log`, `exclusion-01`…`exclusion-06`
- **Severity:** nice-to-have
- **What's wrong:** all six scope exclusions in the mandate are the same
  construct, and were typed `regression` twice and `functional` four times in one
  response. The descriptions split on the same line — "The change does not alter
  X" for the two `regression` ones, "The change leaves X out of scope" for the
  four `functional` ones — so the type and the phrasing co-vary, which suggests
  the type is being chosen as a by-product of how the sentence came out rather
  than from the requirement's kind.
- **Why I didn't act:** #205 already owns assigning types in a separate pass, and
  nothing downstream of this gate depends on the exclusions' type.
- **Drafted fix:** comment on #205:

  > A clean instance from #191's Gate 1 (`dogfood-logs/191-gate1-run1/`), useful
  > because the six requirements are structurally identical, in one section, in
  > one response:
  >
  > | requirement | type | description form |
  > |---|---|---|
  > | `exclusion-01` | `regression` | The change does not alter … |
  > | `exclusion-02` | `regression` | The change does not alter … |
  > | `exclusion-03` | `functional` | The change leaves … out of scope |
  > | `exclusion-04` | `functional` | The change leaves … out of scope |
  > | `exclusion-05` | `functional` | The change leaves … out of scope |
  > | `exclusion-06` | `functional` | The change leaves … out of scope |
  >
  > The type tracks the **phrasing** perfectly and the requirement's kind not at
  > all — six scope exclusions, one construct, two types. That is the argument for
  > typing in a pass of its own: as long as the type is emitted alongside the
  > restatement, it is a function of the sentence that came out rather than of the
  > requirement that went in.
- **Status:** filed (#205 comment). A second instance from #261's Gate 1 was
  filed as a separate comment — five identical exclusions, three types, all
  sharing one description form, which rules out the phrasing explanation above.

### [2026-08-12] #245: one test cited for two obligations and withheld from a third, in the same run
- **Kind:** filing (comment on existing issue #245)
- **Found during:** #259, Gate 2, run 3
- **Where:** `dogfood-logs/259-gate2-run3/output.log`, obligations 5, 15 and 24
- **Severity:** blocker — it is the only thing keeping #259's Gate 2 from clean
- **What's wrong:** `test_two_runs_over_the_same_obligation_set_choose_the_same_pairs`
  is cited by obligation 24 (`constraint-15`) and by obligation 5
  (`completion-06`, an unrelated obligation about the demand-type gate), and
  reported as "(no mapped test)" for obligation 15 (`completion-10`) — the
  Completion twin of 24, whose text is nearly the test's own name. One run, one
  test, three different answers. It mapped correctly in runs 1 and 2; the only
  change was two boundary tests added elsewhere in the same file.
- **Why I didn't act:** there is no code change that answers it. Writing a second
  determinism test to satisfy a mapper that already found the first one, and
  cited it twice, is chasing a rating rather than fixing a defect.
- **Drafted fix:** comment on #245:

  > A third instance, from #259's Gate 2 run 3 (`dogfood-logs/259-gate2-run3/`),
  > and the cleanest yet because all three mappings are in **one run** and the
  > test is a single function.
  >
  > `tests/requirement/test_link_prefilter.py::test_two_runs_over_the_same_obligation_set_choose_the_same_pairs`:
  >
  > | obligation | requirement | text | mapping |
  > |---|---|---|---|
  > | 24 | `constraint-15` | Two runs over the same obligation set choose the same pairs. | **cited** (24.4) |
  > | 15 | `completion-10` | A test asserts that two runs over the same obligation set choose the same pairs. | **"(no mapped test)"** |
  > | 5 | `completion-06` | ...a pair excluded for stating a different kind of demand stays excluded... | **cited** (5.5) — spurious |
  >
  > So the twin split is not the whole story: the same test was *also* given to
  > an unrelated obligation about the type gate. The mapper is not simply
  > preferring the Constraint over the Completion — it placed one test in two
  > wrong states at once.
  >
  > It also regressed rather than being stably wrong:
  >
  > ```
  > run 1  obligation 15 -> the test   strongly supported
  > run 2  obligation 15 -> the test   strongly supported
  > run 3  obligation 15 -> (none)     unsupported
  > ```
  >
  > Nothing about that obligation or that test changed between runs 2 and 3; two
  > boundary tests were added elsewhere in the same file. The resulting
  > recommendation prescribes, in detail, a test that already exists and that the
  > same report cites twice — which is the #225-family failure of recommendations
  > making checkable false claims about the code.
- **Status:** filed (#245 comment)

### [2026-08-12] #225 reproduces on a second task file: ratings move under unchanged evidence, both directions
- **Kind:** filing (comment on existing issue #225)
- **Found during:** #259, Gate 2, runs 1–3
- **Where:** `dogfood-logs/259-gate2-run{1,2,3}/`
- **Severity:** blocker for the gate's meaning, not for this delivery
- **What's wrong:** three runs over the same branch, each differing from the last
  only by *added* tests:
  - **run 1 → 2:** obligation 1's mapped evidence was byte-identical — the same
    single test — and it fell `strongly supported` → `partially supported`.
    Non-discriminating obligations went 3 → 13 while the work only added tests.
  - **run 2 → 3:** adding **two** boundary tests moved **twelve** obligations up
    to `strongly supported`, most untouched by those tests, and moved one down to
    `unsupported` by dropping its mapping entirely.

  #248 showed the fall-as-evidence-improves direction. This adds the mirror: a
  rise, at the same magnitude, equally unearned by the two tests that triggered
  it. A judge that moves twelve ratings on two unrelated tests is not measuring
  those obligations' evidence.
- **Why I didn't act:** *Working agreement* §3 — the same failure twice, and a
  third attempt would be a different approach rather than a fix. It is #225's
  own subject matter.
- **Drafted fix:** comment on #225 carrying the run-to-run table above and the
  three committed logs. Worth recording specifically that **the upward direction
  is new evidence**: previous instances all showed ratings falling, which is easy
  to read as a conservative judge. Twelve unearned promotions rules that reading
  out — the movement is not a bias in one direction, it is instability.
- **Status:** filed (#225 comment)

### [2026-08-12] The repo is not formatter-clean, so every edit produces churn
- **Kind:** defect
- **Found during:** #259, Gate 2, run 3 (raised by the tool as `[separable]`)
- **Where:** repo-wide — 49 files fail `ruff format --check`
- **Severity:** should-fix
- **What's wrong:** a `PostToolUse` hook formats files on write, and 49 files in
  the tree are not `ruff format` clean. Touching any of them reflows the whole
  file, so an unrelated edit lands as a large diff. On this branch
  `tests/test_cli.py` showed **457 changed lines for a 5-line edit**, and the
  tool correctly flagged it as `separable`. Five of the files #259 needed were
  dirty at base: `cli.py`, `llm.py`, `test_cli.py`, and both benchmark doubles.
  This is adjacent to #239 (85 pre-existing `ruff check` errors, unpinned ruff)
  but distinct — that is the linter, this is the formatter.
- **Why I didn't act:** repo-wide and unrelated to #259; a formatting commit
  across 49 files is its own change with its own review, and burying it inside a
  prefilter PR is exactly the bundling the tool exists to flag.
- **Drafted fix:** one commit that runs `ruff format .` over the tree and nothing
  else, landed on `main` separately, plus `ruff format --check` added to
  `ci.yml` so it cannot drift again. Sequence it with #239 so the lint and format
  gates arrive together and the transcripts-invalidating churn is paid once.
  **Workaround until then**, used on this branch: restore the file with
  `git checkout <base> -- <path>` and re-apply the real edit by script rather
  than with the Edit tool, so the hook never sees it.
- **Status:** filed (#261)

### [2026-08-11] Composite obligations spanning two requirements are structurally unmergeable
- **Kind:** filing (comment on existing issue #223)
- **Found during:** #259, Gate 1
- **Where:** `dogfood-logs/259-gate1-run1/`
- **Severity:** should-fix
- **What's wrong:** the breakdown carries 35 obligations for 33 requirements.
  Derivation restates much of the mandate under the headline `task-01`; linking
  correctly merged 11 of those restatements away and three survive, each a
  *composite* spanning two requirements. All ten pairs involving them were asked
  and denied with individually defensible reasons — **linking is working as
  designed.** A composite cannot have identical truth conditions with either of
  its parts, so the strict sameness test correctly refuses, and the composite
  then survives permanently as a redundant obligation. The defect is upstream in
  derivation, not in the linking judgement.
- **Why I didn't act:** #223 is a separate issue; #259 is a prefilter on which
  pairs are asked, and would not have changed any of these verdicts.
- **Drafted fix:** comment on #223:

  > A further instance from #259's Gate 1 (`dogfood-logs/259-gate1-run1/`), and
  > one that isolates the mechanism cleanly, because here **linking is not at
  > fault**.
  >
  > Derivation restated much of the mandate under the headline requirement.
  > Linking merged 11 of those restatements away correctly. Three survived, and
  > each is a *composite* spanning two requirements:
  >
  > | obligation | owner | spans |
  > |---|---|---|
  > | `task-01-obligation-2` | `task-01` | task-01 + constraint-02 |
  > | `task-01-obligation-4` | `task-01` | constraint-05 + constraint-06 |
  > | `task-01-obligation-15` | `constraint-17` | constraint-17 + an added "exercises the change" clause |
  >
  > All ten pairs involving them were asked, and all ten were denied with sound
  > reasons — e.g. for `obligation-threshold-default-010 + task-01-obligation-4`:
  > *"The defaulting part is the same requirement, but the second is broader, so
  > they are not exactly the same."* That is correct under the prompt's sameness
  > test.
  >
  > **That is the point.** A composite spanning two requirements can never have
  > identical truth conditions with either part, so linking is structurally
  > incapable of removing it, and no improvement to the linking judgement will.
  > It survives as a redundant obligation that then demands its own evidence
  > downstream. The fix has to be in derivation not emitting the composite.
  >
  > Separately, `task-01-obligation-15` carries a `task-01-` id prefix while
  > owned by `constraint-17` — the id asserts a provenance that is wrong.
- **Status:** filed (#223 comment)

### [2026-08-10] #225 reproduced on #248's Gate 2 — 11 untouched ratings fell when two tests were added
- **Kind:** filing (comment on existing issue #225)
- **Found during:** #248, Gate 2, runs 1 and 2
- **Where:** `dogfood-logs/248-gate2-run1/` and `dogfood-logs/248-gate2-run2/`
- **Severity:** blocker — #248's Gate 2 cannot be made clean while this holds
- **What's wrong:** two tests added, nothing removed; one obligation improved
  and eleven untouched ones fell from strongly to partially supported, taking
  non-discriminating obligations from 3 to 13. Three recommendations make
  checkable, false claims about the code, one of them prescribing a test for the
  negation of a requirement the same report rates satisfied.
- **Why I didn't act:** *Working agreement* §3 — failed the same way twice, and
  a third attempt would be a different approach rather than a fix. Writing more
  tests to move these ratings is chasing a judge that is unstable and in places
  wrong about the file it is reading.
- **Drafted fix:** filed as a comment; see #225.
- **Status:** filed (#225 comment)

### [2026-08-10] Every dogfood run flags `session-state.md` and `docs/DEFERRED.md` as separable
- **Kind:** decision
- **Found during:** #248, Gate 2, runs 1 and 2
- **Where:** the `Unrequested changes` section of every `check` over a branch
  that follows the working agreement
- **Severity:** nice-to-have
- **What's wrong:** the working agreement requires `session-state.md` and
  `docs/DEFERRED.md` to be updated on every branch, and neither is ever demanded
  by the mandate — so `check` correctly reports them as `separable` on every
  run. The finding is right, which is the problem: a caveat that appears
  unconditionally carries no information and trains the reader to skip the
  section that also carries real `separable` findings.
  A second, separate problem shares the cause: the **PR diff** is dominated by
  artifacts nobody reviews. On #257, 14 files changed and only 2 are the
  delivery. `.acceptance/ignore` cannot help there — it governs the review's
  change set, not git.
- **Why I didn't act:** it is a process question about how this repo dogfoods,
  not a defect in the tool, and resolving it quietly is forbidden.
- **Drafted fix — agreed with the human, execute after #257 merges.** Four
  parts; the first three need `git`, the fourth is `CLAUDE.md`:

  1. **`docs/DEFERRED.md` → commit to `main` directly**, pushed immediately. It
     is a queue reviewed at gates, gates are the sync points, and it is rarely
     touched mid-task.
  2. **`session-state.md` → commit to `main` at the gates only**, leaving
     mid-task edits uncommitted in the working tree. Uncommitted changes survive
     `git checkout main`, so the move is checkout / add / commit / push /
     checkout back — no `git stash`, which reverts the working tree wholesale.
     Deliberately NOT main-on-every-update: the file is written mid-task by
     design, and a branch switch per update makes the one practice built to be
     cheap expensive enough to get skipped.
  3. **`current-task.md` → untrack and gitignore** (`git rm --cached`). The
     durable record is the copy inside each `dogfood-logs/<run>/`, paired with
     the output it actually produced, which is the more useful artifact anyway;
     the root file's git history adds nothing that pairing does not already
     carry. Note the gitignore rule must land on `main` — a rule only protects
     branches that carry it.

     **BLOCKED on #258 — this part was not done.** Two tests read the live file:
     `test_task_file.py::test_parses_the_projects_own_current_task_file` reads it
     unconditionally, and `test_region_coverage.py::_committed_task_files` feeds
     it into a parametrize computed at collection time. Untracking the file fails
     CI on a fresh clone. #258 repoints both at the 79 committed
     `dogfood-logs/*/current-task.md` files and is the prerequisite for this
     part; do it first, then untrack.
  4. **Add `session-state.md` and `docs/DEFERRED.md` to `.acceptance/ignore`**
     as a backstop, so the tool's output stays right when one of them reaches a
     branch by accident.

  **This reverses the rejection recorded here earlier**, which held that
  ignoring bookkeeping paths would make the tool aware it is being dogfooded.
  That was wrong: `cli.py:138` already hard-excludes the task file with exactly
  this reasoning — *"the specification, not part of the reviewed deliverable"* —
  and `.acceptance/ignore` is a product feature any client would point at a
  changelog or an ADR directory. Excluding a path does not tell the tool it is
  being dogfooded; it tells the tool the path is not part of the delivery.

  **Consequences to handle in the same change:** `CLAUDE.md`'s startup sequence
  says to read `current-task.md` at session start, which will not exist on a
  fresh clone once it is untracked — the step needs a note. Main-direct commits
  also skip CI; verified that nothing under `src/` or `tests/` reads
  `session-state.md` or `docs/DEFERRED.md`, so the risk is markdown-only, but
  "main is always green" becomes a slightly weaker claim.
- **Status:** parts 1, 2 and 4 done on `main` after #257 merged, with the
  `CLAUDE.md` convention written up. **Part 3 blocked on #258**, now filed.

### [2026-08-10] Disambiguate the `_Yielded` obligation fields — spend at the next decompose re-record
- **Kind:** decision
- **Found during:** #248, Gate 1
- **Where:** `src/acceptance/requirement/obligations.py:302-313` (`_Yielded`), and
  `_SYSTEM_PROMPT` in the same module
- **Severity:** should-fix
- **What's wrong:** `_Yielded` encodes a non-empty obligation list as a required
  `obligation` plus `more_obligations`, because strict mode rejects `minItems`
  and the split is the only way to make "at least one" structural (#217). The
  two fields have no stated relationship and the prompt never mentions them, so
  in the **one-obligation** case the model fills the required slot and then
  emits the same object again as the whole of `more_obligations`. Measured over
  all 1,055 recorded transcripts: 4 duplicate-bearing dispositions, **all four**
  byte-identical head vs `more_obligations[0]` with `len(more_obligations) == 1`,
  and **zero** duplicates in any other position. In the same response,
  requirements yielding 2 and 3 obligations used the split correctly.
- **Why I didn't act:** it changes the schema the model is sent, so it re-records
  the whole decompose corpus and makes benchmark accuracy non-comparable across
  the change. `CLAUDE.md` says pay that cost once — this should ride along with
  the next change that already forces a decompose re-record, not spend it alone.
- **Drafted fix:** two parts, both at the same time:
  1. Rename `obligation` → `first_obligation` and `more_obligations` →
     `remaining_obligations`, so the field names state the relationship.
  2. Add a sentence to `_SYSTEM_PROMPT`: when a requirement yields exactly one
     obligation, `remaining_obligations` is empty — never a copy of the first.

  **This reduces the frequency; it cannot eliminate the case.** Head+rest is the
  only structural encoding of a non-empty list available, so the ambiguity is
  inherent to the shape and the decoder guard landing in #248 stays load-bearing
  regardless. Do not remove the guard when this is done. **Rejected
  alternative:** dropping the split for a plain `obligations` list with a code
  check — that reverses #217, which settled that an empty `yielded` must be
  unrepresentable rather than rejected after the fact.
- **Status:** filed (#256)

### [2026-08-10] #248's Deliverable is mis-specified — correct the issue body
- **Kind:** filing (edit to existing issue #248)
- **Found during:** #248, Gate 1
- **Where:** issue #248, "Deliverable" and "Acceptance"
- **Severity:** blocker — #248's Acceptance as written prescribes the wrong fix
- **What's wrong:** #248 reads the defect as the model emitting one requirement's
  obligation twice, and prescribes dropping "an obligation whose description
  already appears under the same requirement", leaving exact-vs-normalised string
  comparison open. The transcript evidence above shows the duplicate is not a
  content repeat at all: it is a byte-identical echo of the required
  `obligation` field at `more_obligations[0]`, induced by the schema shape. A
  description-comparison drop would blame the model for an answer the schema
  invited, and would also collapse genuine repeats elsewhere in the list, which
  is real signal.
- **Why I didn't act:** backlog content needs human review before it reaches
  GitHub.
- **Drafted fix:** replace #248's Deliverable and Acceptance with:

  > ## Deliverable
  >
  > Read `more_obligations` as *the rest of the list*: when its first entry is
  > byte-identical to the required `obligation` field, the requirement yielded
  > one obligation, not two. Record the reading on `UnusableAnswerLog`,
  > attributed to the response shape rather than to a faulty answer.
  >
  > Scoped to the head of the remainder deliberately. A repeat anywhere else is
  > kept, because that would be the model genuinely restating itself and is the
  > linking stage's call — and because a guard that drops repeats anywhere
  > destroys the signal that something upstream is wrong.
  >
  > The exact-vs-normalised comparison question is withdrawn: fields are
  > compared as whole objects for exact equality, and no description matching is
  > involved.
  >
  > ## Acceptance
  >
  > - A disposition whose `more_obligations[0]` is byte-identical to `obligation`
  >   yields one obligation.
  > - The reading is recorded, not silent.
  > - A `more_obligations[0]` differing from `obligation` in any single field
  >   yields both.
  > - An entry identical to `obligation` appearing later than position 0 is kept.
  > - The surviving obligation carries no `_unique` suffix earned only by the echo.
  > - Two runs over byte-identical task text still produce byte-identical review
  >   state.
  >
  > ## Evidence
  >
  > Scanned all 1,055 recorded transcripts. 4 duplicate-bearing dispositions,
  > all four `obligation == more_obligations[0]` byte-for-byte including `id`,
  > all with `len(more_obligations) == 1`; zero duplicates in any other
  > position. Requirements in the same response yielding 2 and 3 obligations
  > showed no duplication — the failure is specific to the one-obligation case,
  > where the head/rest encoding is ambiguous.
  >
  > The instance originally quoted here (`constraint-10`) is no longer in the
  > cache — its transcript was orphaned — so that specific case is inferred from
  > a matching signature (identical ids forcing the `-2` suffix), not directly
  > re-observed.

  Also worth noting on the issue: this defect was **introduced by the fix for
  #217**, which is worth recording so the tradeoff is visible next time a
  structural-shape fix is chosen.
- **Status:** filed (#248 — body and title replaced)

### [2026-08-10] #223: a spurious link that COMPLETED, destroying the headline requirement's obligation
- **Kind:** filing (comment on existing issue #223)
- **Found during:** #248, Gate 1, run 2
- **Where:** `dogfood-logs/248-gate1-run2/output.log`, first block
- **Severity:** should-fix — worst finding across the three Gate 1 runs
- **What's wrong:** the mandate's headline requirement was given an unrelated
  requirement's obligation and its own was never produced. Nothing in the two
  texts is shared, so no rewrite would have prevented it.
- **Why I didn't act:** #223 is a separate issue; fixing it is out of scope for
  #248, which is a decoder change in `_Yielded`.
- **Drafted fix:** comment on #223:

  > Another instance, from #248's Gate 1 run 2 (`dogfood-logs/248-gate1-run2/`):
  >
  > ```
  > [task-01] A requirement that yields one obligation is not read as yielding two.
  >     -> preserve-decomposition-accuracy-measurement  [compatibility/explicit]   (also serves exclusion-06)
  >        The change does not alter measuring how accurate decomposition is.
  > ```
  >
  > The **headline** requirement of the task file is represented by a
  > preservation invariant about benchmark accuracy measurement — `exclusion-06`'s
  > content, sharing no subject, vocabulary or purpose with it. `task-01`'s own
  > obligation was never produced.
  >
  > Worth noting the direction, because it argues #223, #210 and #242 are one
  > underlying problem seen from three sides. #242 is a spurious link that
  > **blocks** a merge, so nothing merges and everything is reported
  > unreconciled. This is a spurious link that **completed**, and the merge
  > destroyed the surviving content. Same defective similarity judgement, opposite
  > failure, and the blocking case is the safe one — it is loud, whereas this is
  > silent and leaves a plausible-looking breakdown.
  >
  > A milder instance of the same content-bleed survived into run 3
  > (`dogfood-logs/248-gate1-run3/`), where `exclusion-05`'s obligation appends
  > `exclusion-06`'s subject to its own description without losing anything:
  >
  > ```
  > [exclusion-05] Which open questions are raised, and what they cite, which is #206.
  >     -> "...or what they cite, and it does not alter the measurement of decomposition accuracy."
  > ```
  >
  > Not caused by task-file wording: run 3's headline is a near-identical
  > sentence and the severe failure vanished, so it is instability rather than a
  > response to better input.
- **Status:** filed (#223 comment)

### [2026-08-10] #242 gains a second, cleaner instance from #248's Gate 1
- **Kind:** filing (comment on existing issue #242)
- **Found during:** #248, Gate 1
- **Where:** `dogfood-logs/248-gate1-run1/output.log`, final block
- **Severity:** should-fix
- **What's wrong:** #248's Gate 1 decompose ends with an unreconciled cluster of
  four obligations, of which only one pair is a plausible duplicate. The other
  two state plainly different things and are dragged in transitively, so the
  denied pair blocks a merge that should have happened — exactly #242's shape,
  on a task file written for a different purpose.
- **Why I didn't act:** #242 is a separate issue with its own Acceptance; fixing
  linking is out of scope for #248.
- **Drafted fix:** comment on #242:

  > A second instance, from #248's Gate 1 run (`dogfood-logs/248-gate1-run1/`).
  > The cluster is:
  >
  > | obligation | from | states |
  > |---|---|---|
  > | `dedupe-identical-obligations-2` | `task-01` | a requirement does not yield the same obligation twice |
  > | `dedupe-identical-obligations` | `constraint-01` | identical descriptions → keep one |
  > | `exact-description-identity` | `constraint-03` | identity is exact, character for character |
  > | `record-duplicate-drop` | `constraint-04` | the drop is recorded, not silent |
  >
  > Only the first pair is a fair merge candidate — the headline restated as its
  > precise constraint. `exact-description-identity` and `record-duplicate-drop`
  > are not duplicates of anything here; they are the spurious links. One pair
  > inside the cluster was denied, so nothing merged and all four were reported
  > unreconciled.
  >
  > Useful because the cluster is 4 obligations over 24 requirements, small
  > enough to reason about whole, and the task file was not written to provoke
  > it. Committed input and output are in the dogfood log above.
- **Status:** filed (#242 comment)

### [2026-08-12] Perturbation sensitivity divides a numerator that can count judgements its denominator excludes
- **Kind:** defect
- **Found during:** #191, taking the pre-change baseline
- **Where:** `src/acceptance/benchmark/instability.py::_perturbation_result`
- **Severity:** should-fix
- **What's wrong:** `watched_judgements` is `len(obligations) + len(open_questions)`,
  but `changed_judgements` counts the distinct subjects of *any* content
  difference — including a `defect_verdict` flip, whose subject is
  `"<obligation> :: <defect wording>"` and is not in the denominator. The two
  were consistent only for as long as `defect_verdicts` was always empty, which
  is to say only because of the bug fixed in `ea42e4f`. Now that the axis
  populates, the ratio can exceed 1.
- **Why I didn't act:** #191's Acceptance compares a post-change sensitivity
  figure against the pre-change one, and changing how that figure is computed
  in the same PR would make the two incomparable — the one thing the issue's
  Costs section asks to avoid. It has to move after the comparison, not during.
- **Drafted fix:** count the watched population per axis rather than as one
  total: obligations + open questions for the presence and evidence-class axes,
  and the number of `(obligation, defect)` keys present in *both* snapshots for
  the verdict axis, since a key present in only one is not a judgement that
  moved. Report a sensitivity per axis and never a blended one, for the same
  reason `content` and `shape` are never summed.
- **Status:** filed (#290, sub-issue of #186). Re-verified against the code at
  `ed6f4b9` before filing — `_perturbation_result` is unchanged, so the drafted
  fix was filed as written, with an Acceptance section added.

### [2026-08-12] Record #191's pre-change baseline figures on the issue
- **Kind:** filing (comment on existing issue #191)
- **Found during:** #191, taking the pre-change baseline
- **Where:** `docs/experiments/191-discrimination-partition/`
- **Severity:** blocker — #191's Acceptance says the numbers are recorded on the issue
- **What's wrong:** nothing is wrong; the Acceptance requires the baseline be
  posted, and it now exists and is reproducible.
- **Why I didn't act:** filings wait for the gate.
- **Drafted fix:** comment on #191:

  > Pre-change baseline, taken before touching `evidence/discrimination.py`.
  > Reproducible with `docs/experiments/191-discrimination-partition/retake_baseline.py`,
  > which replays the recordings rather than re-buying them, and asserts the task
  > digest so a wrong reconstruction fails instead of quietly measuring a
  > different case.
  >
  > Case `167-gate2-run4`, base `839ea47` → head `52c52b8`, `openai/gpt-5.4-mini`,
  > 3 runs at seeds 1000/1001/1002, perturbation `add-unrelated-test`.
  >
  > | figure | pre-change |
  > |---|---|
  > | calls: decompose / map / **discriminate** | 3 / 7 / **1** |
  > | defects enumerated per run | 38 — exactly 2 for each of 19 obligations, all three runs |
  > | `would_be_caught: true` | **38 of 38**, every run |
  > | defect keys shared by ≥2 runs | **0 of 114** |
  > | evidence-class content differences across runs | mean 0.67, spread 2.0 |
  > | perturbation sensitivity | 1 of 21 watched judgements moved |
  >
  > Two things in that table bear on how this issue is judged.
  >
  > **The uniformity.** One call covering 19 obligations returns exactly two
  > defects each and catches all of them, three times over. That is the DR-164
  > signature — schema-valid while shedding the work — and it is the direct
  > argument for (a).
  >
  > **The defect set does not repeat at all.** 114 distinct
  > `(obligation, defect wording)` keys over three runs, each appearing exactly
  > once. `compare_runs` keys a verdict on the exact defect string, so with no
  > shared key the verdict axis reports zero differences *by construction*:
  > verdict stability today is **unmeasurable, not good**. This is DR-180's
  > second-order finding measured rather than inferred, and it is the direct
  > argument for (b).
  >
  > Consequence for the Acceptance as written: a post-change run reporting *more*
  > comparable subjects, or more detected verdict differences, is the axis
  > starting to work rather than a regression. The count of comparable subjects
  > has to be read before the count of differences.
  >
  > Also worth recording: this axis was empty in the first attempt at the
  > baseline. The harness filtered the client's observations for
  > `ObligationDiscrimination`, which is built inside the stage after `complete`
  > returns and never crosses the client (`ea42e4f`). The re-taken report is
  > byte-identical to the first everywhere except that axis, which went from 0
  > subjects to 114 — same recordings, corrected extraction.
- **Status:** filed (comment on #191). One line added at filing time: #289 now
  carries the harness defect, and blocks judging #191 against a pre-change
  number until it is fixed on `main`.

### [2026-08-12] Ratings moved on a tests-only diff in #191's own Gate 2 — post-change
- **Kind:** filing (comment on existing issue #225)
- **Found during:** #191, Gate 2, rounds 1 and 2
- **Where:** `dogfood-logs/191-gate2-run1/` and `191-gate2-run2/`
- **Severity:** should-fix — it does not block this delivery, but it is the
  subject matter of the change being delivered
- **What's wrong:** round 2 differs from round 1 by **added tests only** — the
  three tests that close round 1's findings, and nothing else. Three obligations
  rated `strongly supported` in round 1 came back **non-discriminating** in
  round 2, with nothing about their own evidence changed:

  | obligation | round 1 | round 2 |
  |---|---|---|
  | `test-editing-mapped-test-leaves-other-obligation-defects-unchanged` | strongly supported | non-discriminating |
  | `test-adding-mapped-test-leaves-obligation-defects-unchanged` | strongly supported | non-discriminating |
  | `test-review-pipeline-uses-separated-defect-verdict-steps` | strongly supported | non-discriminating |

  Checked on merits before being recorded here, per DR-180. **One of the three
  was a real finding** — the editing test genuinely edited nothing, and is fixed
  in `dbff85e`. The other two describe, in detail, tests that already exist and
  that the same report cites: the recommendation for
  `test-adding-mapped-test-leaves-obligation-defects-unchanged` asks for a test
  that adds a mapped test and observes the enumerated defects are unchanged,
  which is `test_adding_a_test_leaves_the_obligations_enumeration_request_unchanged`,
  cited in that very obligation's evidence. That is the #225-family failure of
  recommendations making checkable false claims about the code.
- **Why I didn't act:** the real finding is fixed; the other two have no code
  change that answers them. Writing a third test to satisfy a judge that already
  found the second one is chasing a rating rather than fixing a defect.
- **Drafted fix:** comment on #225 carrying the table above, and noting what
  makes this instance worth recording: **it is post-change, on the branch that
  fixes the enumeration half.** #191 stabilises which defects are *named*; these
  three obligations moved anyway. That is evidence the verdict half is a
  separate defect not closed by #191 — which is what #192 is for — and it is the
  first time that separation could be observed at all, because before #191 no
  defect wording ever repeated between runs, so the verdict axis had nothing to
  compare.
- **Status:** filed (comment on #225). The persistent-recommendation half was
  split out to #287 at filing time and the comment says so.

### [2026-08-12] A recommendation flagged the same obligation three runs running while citing the test that satisfies it
- **Kind:** filing (new issue, child of #185)
- **Found during:** #191, Gate 2, rounds 1–3
- **Where:** `dogfood-logs/191-gate2-run{1,2,3}/`, `test-verdict-call-carries-configured-bounded-obligations`
- **Severity:** should-fix
- **What's wrong:** the obligation was rated `partially supported` in all three
  rounds. By round 3 the run cites **both** relevant tests, including
  `test_the_verdict_bound_counts_criteria_and_not_defects`, which was written in
  round 2 to satisfy this very recommendation and does everything its `inputs`
  asks: more criteria than the batch size, one criterion carrying five defects
  so defect count and criterion count diverge, and an assertion over the
  verdict-call request payload rather than the final review.

  The `detects` clause is also incoherent in rounds 2 and 3:

  > The verdict request is built from the wrong batch dimension, so the number of
  > defects carried per call is bounded by the number of obligations instead of
  > the configured defect-verdict batch size.

  That inverts the two dimensions. The mandate bounds *obligations per verdict
  call* (`constraint-03`), which is exactly what `defect_verdict_batch_size`
  does. Round 1's statement of the same finding was coherent, so the wording
  degraded while the flag persisted.
- **Why I didn't act:** there is no code change that answers it. The test the
  recommendation describes exists and the same report cites it; writing a third
  is chasing a rating.
- **Drafted fix:** file as a child of #185, `bug` / `track:checker`:

  > **Title:** A recommendation persists across three runs while citing the test that satisfies it
  >
  > Worth separating from the #225 family even though it looks similar. #225 is
  > about ratings **moving** — the same evidence judged differently between runs.
  > This one does not move: it is wrong in the same way three times, which means
  > it is not the instability and will not be fixed by anything that stabilises
  > the judge.
  >
  > From `dogfood-logs/191-gate2-run{1,2,3}/`, obligation
  > `test-verdict-call-carries-configured-bounded-obligations`:
  >
  > | round | rating | tests cited | recommendation asks for |
  > |---|---|---|---|
  > | 1 | partially supported | 1 | uneven defect counts across criteria |
  > | 2 | partially supported | 2 (incl. the test written for round 1's ask) | the same thing |
  > | 3 | partially supported | 2 | the same thing again |
  >
  > Round 2 added `test_the_verdict_bound_counts_criteria_and_not_defects`
  > precisely to close round 1's recommendation. Round 3 cites it and repeats the
  > recommendation.
  >
  > Two candidate mechanisms, both worth checking before picking a fix:
  >
  > 1. The recommendation is generated from the obligation and the diff without
  >    reading the cited tests, so it cannot notice the ask is already met.
  > 2. The rating and the recommendation are produced together, so a
  >    `partially supported` rating obliges a recommendation and one gets written
  >    whether or not a gap exists.
  >
  > The garbled `detects` clause is evidence for (1): it describes a defect in
  > terms that do not correspond to the code's actual batching dimension.
- **Status:** filed (#287, sub-issue of #185)

### [2026-08-12] #245: a test mapped in round 1 reports "(no mapped test)" in round 3, while its file is cited in the same obligation
- **Kind:** filing (comment on existing issue #245)
- **Found during:** #191, Gate 2, rounds 1 and 3
- **Where:** `dogfood-logs/191-gate2-run{1,3}/`, `test-adding-mapped-test-leaves-obligation-defects-unchanged`
- **Severity:** should-fix
- **What's wrong:** round 1 rated the obligation `strongly supported`, citing
  `tests/test_discrimination_wiring.py::test_adding_a_test_leaves_the_obligations_enumeration_request_unchanged`
  — a test whose name is very nearly the obligation's own text. Round 3 rates it
  **`unsupported`** with **"(no mapped test)"**, while the *code* evidence for
  the same obligation cites `tests/test_discrimination_wiring.py`, the file that
  contains it. Nothing about the test changed between the runs.
- **Why I didn't act:** the test exists, is named almost identically to the
  obligation, and was found once already. There is nothing to write.
- **Drafted fix:** comment on #245, adding this instance to the record. What it
  contributes beyond the existing ones: the report **points at the file in one
  axis and denies the test exists in the other, in the same obligation, in the
  same run.** Previous instances split a test between two obligations or moved a
  mapping between runs; this one is internally contradictory within a single
  rendered obligation, which makes it visible to a reader without a second run
  to compare against.
- **Status:** filed (comment on #245)

### [2026-08-13] Unrequested-change detection is blind to REMOVALS
- **Kind:** filing (new issue, child of #185)
- **Found during:** #191, Gate 2 rounds 1–3
- **Where:** `src/acceptance/coverage/unrequested.py`
- **Severity:** should-fix — it is a whole class of miss, not one miss
- **What's wrong:** the #191 branch removed the changed-code block from the
  defect-verdict prompt. Nothing in the mandate asked for it, it took an input
  away from a judging stage, and measured against the pre-change baseline it
  took evidence-class movement from 2 to 16. **Three Gate 2 rounds reported nine
  unrequested changes between them and none named it.** The two that came
  closest were both dispositioned `in_service` — i.e. accepted:

  > round 1: "…introduce a specific two-stage prompt structure… and **alter
  > adjacent behavior such as prompt contents** and batching strategy."
  > round 3: "…the specific helper reshaping and private model renaming are
  > **internal implementation details**."

  Meanwhile it rated a `*args/**kwargs` signature change on a benchmark helper
  as `risky`, and thought new CLI flags were worth reporting.

  Every one of the nine is phrased as *"X **beyond** what's required."* The
  detector is looking for additions. A deletion — a removed input, a weakened
  assertion, a dropped guard, a narrowed prompt — appears to be structurally
  invisible to it, which predicts a whole class of misses rather than one.
- **Why I didn't act:** out of scope for #191, and the fix is a change to what
  the detection call is asked for, which re-records that stage.
- **Drafted fix:** file as a child of #185, `bug` / `track:checker`:

  > **Title:** Unrequested-change detection finds additions and is blind to removals
  >
  > Worked example, from the tool reviewing its own branch across three rounds:
  > `#191` deleted the changed-code block from the defect-verdict prompt. Not
  > requested by any obligation, and measurably harmful — the judge got worse on
  > the project's own instability measure. Nine unrequested changes were reported
  > across the three rounds and not one named the deletion.
  >
  > The phrasing of all nine is the tell: every one is *"X beyond what's
  > required."* The stage is being asked what the diff **adds** that the mandate
  > did not ask for. Nothing asks what it **takes away**.
  >
  > This matters more than a single miss because removals are the higher-risk
  > half. Adding an unrequested CLI flag is noise; removing an input from a
  > judging stage, deleting a guard, or weakening an assertion changes behaviour
  > silently and is exactly what a reviewer is for.
  >
  > Suggested acceptance: a diff that deletes a prompt input, a guard, or an
  > assertion, with no obligation calling for the deletion, is reported as an
  > unrequested change — and is not dispositioned `in_service` by default.
- **Status:** filed (#288, sub-issue of #185)

### [2026-08-13] Token usage is recorded without the cached-token count
- **Kind:** defect
- **Found during:** #191, measuring prompt-cache effectiveness
- **Where:** `src/acceptance/llm.py::_extract_usage`
- **Severity:** nice-to-have
- **What's wrong:** it records `prompt_tokens`, `completion_tokens`,
  `total_tokens` and `cost_usd`, and drops `prompt_tokens_details.cached_tokens`.
  Since #191 both discrimination calls repeat the whole diff per batch and rely
  on the provider's prompt cache to make that affordable — measured live at
  84–93% of each verdict request served from cache — so the one number that says
  whether the design is working is the one not kept. Answering it needed an ad
  hoc script issuing live calls.
- **Why I didn't act:** it is in `llm.py`, outside #191's area, and the question
  it answers was answered another way.
- **Drafted fix:** add `cached_tokens` to `_extract_usage` when the provider
  reports it. Response-side metadata only — it is not part of the request key,
  so it invalidates no transcript and can land any time. Roughly:

  ```python
  details = getattr(raw, "prompt_tokens_details", None)
  cached = getattr(details, "cached_tokens", None) if details else None
  if cached is not None:
      usage["cached_tokens"] = cached
  ```
- **Status:** fixed on `main` by `82e4ec7` (#285), which landed while this entry
  sat in the queue. `_extract_usage` now records `cached_tokens`,
  `cache_creation_tokens` and `cache_write_tokens` through a `_usage_field`
  accessor, with `tests/test_usage.py` and `tests/test_stage_attribution.py`
  covering it — a wider fix than this entry drafted, and it makes the same
  absent-is-not-zero argument.

  **How this was nearly duplicated, which is the part worth keeping.** #251's
  Gate 1 triage re-verified all 14 open entries and reported this one "still
  live" — against a worktree six commits behind `origin/main`, with no `git
  fetch` first. A duplicate fix was written, tested and about to be committed
  before the fetch that preceded the commit revealed #285. **Re-verification at a
  gate has to `git fetch` first**; a branch cut days ago is not the current code,
  and the queue is precisely the place where slow-moving items get overtaken.

### [2026-08-13] A restatement inserts a negation the source does not carry — #262's second and harsher instance
- **Kind:** filing (comment on existing issue #262)
- **Found during:** #266, Gate 1
- **Where:** `dogfood-logs/266-gate1-run1/output.log`, `constraint-09`
- **Severity:** should-fix
- **What's wrong:** the requirement reads *"…from a criterion for which no test
  **was** recommended."* The obligation derived from it, flagged `explicit`,
  reads *"…for which no test **was not** recommended."* An inserted negation
  inverts the second half of the comparison, so the obligation demands the
  opposite distinction from the one the mandate states. `explicit` is the flag
  that claims the text is a restatement rather than an inference, which is
  precisely the claim being broken.
- **Why I didn't act:** the wording was also poor and I rewrote it (run 2), but
  the rewrite is not the report — the source sentence was parseable and
  unambiguous, so the inserted `not` is a derivation failure on its own terms.
  Fixing the tool is outside #266's scope.
- **Drafted fix:** comment on **#262**, which is the same failure family
  (a paraphrase that does not preserve entailment) rather than a new issue:

  > **A second instance, and a harsher one: an inserted negation.**
  >
  > From #266's Gate 1 (`dogfood-logs/266-gate1-run1/`):
  >
  > | | text |
  > |---|---|
  > | requirement `constraint-09` | The report distinguishes a criterion for which no test was recommended because none can evidence it from a criterion for which no test **was** recommended. |
  > | derived obligation | …from a criterion for which no test **was not** recommended. |
  >
  > #262's original instance widened a bound — `does not reduce` became
  > `preserves the number`, which still entails part of the source. This one
  > reverses a polarity: the derived obligation is satisfied by exactly the
  > behaviour the requirement forbids. Same stage, same `explicit` flag, same
  > loss inside the restatement, one step further along.
  >
  > It suggests the acceptance criterion on #262 wants widening beyond
  > one-sided quantifiers: an `explicit` obligation must preserve the
  > **polarity** of every clause it restates, not only the direction of a bound.
  >
  > Two notes on scope. The source sentence was genuinely badly worded — a
  > self-comparison whose halves differ only by a trailing clause — and #266
  > rewrote it under the sanctioned-rewrite rule; the re-run derived both
  > halves faithfully. That says the wording was a contributing factor, not
  > that the derivation was correct. And the remaining 27 obligations in the
  > same run are faithful, so this is narrow, as #262's original was.
- **Status:** filed (comment on #262)

### [2026-08-13] An inferred obligation duplicates an explicit one and the linker does not reconcile them
- **Kind:** filing (new issue, child of #181)
- **Found during:** #266, Gate 1
- **Where:** `dogfood-logs/266-gate1-run1/output.log`, `task-01` vs `constraint-01`
- **Severity:** should-fix
- **What's wrong:** `task-01` yielded an `inferred` obligation,
  `no-test-can-evidence-criterion-statement-supported` — *"A criterion may be
  answered with a statement that no test can evidence it."* `constraint-01`
  yielded `recommendation-may-state-no-test-can-evidence` — *"A test
  recommendation may state that no test can evidence its criterion."* Those are
  the same demand under two ids. The linking stage exists to reconcile exactly
  this and did not, so the obligation set carries a redundancy that will demand
  its own evidence, its own mapping and its own rating downstream.
- **Why I didn't act:** out of scope for #266, and rewording the Task line to
  dodge it would hide the defect. Run 2 happens not to reproduce it, but the
  inputs differed, so run 2 is not evidence of a fix.
- **Drafted fix:** file as a child of **#181**, `bug` / `track:checker`:

  > **Title:** An inferred obligation restating an explicit one is not reconciled with it
  >
  > From #266's Gate 1 (`dogfood-logs/266-gate1-run1/`), decomposing a task
  > file whose Task line summarises what its constraints then specify:
  >
  > | source | id | text | flag |
  > |---|---|---|---|
  > | `task-01` | `no-test-can-evidence-criterion-statement-supported` | A criterion may be answered with a statement that no test can evidence it. | inferred |
  > | `constraint-01` | `recommendation-may-state-no-test-can-evidence` | A test recommendation may state that no test can evidence its criterion. | explicit |
  >
  > One demand, two obligations. In the same run the decomposer *did* link two
  > other `task-01` obligations onward — both render `(also serves
  > constraint-03)` / `(also serves constraint-07)` — so the many-to-many
  > machinery worked on the same requirement in the same response and missed
  > this pair. That narrows it: not a stage that failed to run, a similarity
  > judgement that came back negative on a pair a reader calls identical.
  >
  > Worth separating from #223, which is a **spurious** link — an obligation
  > attached to a requirement it does not belong to. This is the dual: a link
  > that should exist and does not, leaving a redundant obligation rather than
  > a misplaced one.
  >
  > #259's embedding-distance gate is the obvious place to look, since the two
  > descriptions should sit well inside a 0.10 cosine distance. Whether the
  > pair was excluded by distance before the model ever saw it, or was sent and
  > judged distinct, is the first thing to establish — the two have different
  > fixes and the recorded linking transcript distinguishes them.
  >
  > Suggested acceptance: two obligations stating the same demand, one derived
  > from a headline requirement and one from the constraint that specifies it,
  > are reconciled into one obligation serving both requirements.
- **Status:** filed (#268, sub-issue of #181)

### [2026-08-13] #245 takes down a whole Gate 2 — nine twin-splits in one run, and one in the mirror direction
- **Kind:** filing (comment on existing issue #245)
- **Found during:** #266, Gate 2
- **Where:** `dogfood-logs/266-gate2-run1/`
- **Severity:** blocker (for #266's gate; the defect itself is #245's)
- **What's wrong:** every one of the nine obligations rated `unsupported` in
  #266's Gate 2 has an on-point test that the mapping stage **saw and assigned to
  its twin**. Nine instances in a single run, where #245 was filed on one. One of
  them splits in the direction #245's title does not describe: the test was
  mapped to the *completion* twin and the *constraint* got nothing.
- **Why I didn't act:** the tests exist and discriminate — three of them were
  confirmed by defect injection. There is nothing to add and no wording to fix;
  the fix is in `evidence/mapping.py`, which is #245's scope, not #266's.
- **Drafted fix:** comment on **#245**:

  > **Nine instances in one run, and the split runs both directions.**
  >
  > #266's Gate 2 (`dogfood-logs/266-gate2-run1/`, base `265bfac`, head
  > `28f2e2d`) came back `INCOMPLETE` with 9 of 30 obligations `unsupported` and
  > `(no mapped test)`. All nine are this defect. Read off the recorded
  > `_Mappings` transcripts — 118 candidate tests offered, 17 of them the
  > change's own:
  >
  > | starved obligation | on-point test | mapped instead to |
  > |---|---|---|
  > | `test-review-does-not-abort-on-no-test-can-evidence-statement` (completion-02) | `test_a_declined_obligation_does_not_abort_the_review` | constraint-01 |
  > | `test-omitted-criterion-still-aborts-review` (completion-03) | `test_an_omitted_obligation_still_aborts_even_when_others_are_declined` | constraint-04 |
  > | `test-statement-attributed-to-criterion-in-persisted-state` (completion-04) | `test_the_refusal_reaches_review_state_attributed_to_its_obligation` | constraint-05, constraint-06 |
  > | `test-all-weak-criteria-answered-that-way-produce-report` (completion-05) | `test_a_config_only_change_produces_a_report` | constraint-11, task-01 |
  > | `test-report-omits-no-test-can-evidence-statement-for-no-recommendation` (completion-08) | `test_the_report_says_no_such_thing_for_an_obligation_that_merely_lacks_one` | constraint-10 |
  > | `no-test-evidence-statement-carries-reason` (constraint-02) | `test_a_declined_obligation_does_not_abort_the_review` | constraint-01 only |
  > | `no-test-evidence-statement-does-not-abort-review` (constraint-03) | same test | constraint-01 only |
  > | `weak-criteria-all-statement-produces-report` (constraint-07) | `test_a_review_of_only_declined_obligations_is_unable_to_determine` | task-01 only |
  > | `addressed-criterion-indeterminate-on-test-evidence-axis` (constraint-08) | `test_a_declined_obligation_is_indeterminate_on_the_evidence_axis` | **completion-06** |
  >
  > Two things this run adds.
  >
  > **The split runs the other way too.** The last row maps the test to the
  > *completion* twin and starves the *constraint*. This issue's title says a
  > Completion expectation is split from its Constraint twin, which reads as one
  > direction; the stage picks exactly one of the pair, and which one is not
  > predictable. Worth widening the title or the acceptance to say so.
  >
  > **Superseded before filing.** The comment actually posted covers all five
  > Gate 2 runs, because the cause was found and largely fixed inside #266:
  > the instruction, not the mechanism, and 9 instances down to 1.
  >
  > **The blast radius is a whole gate, not a rating.** Nine of thirty
  > obligations, every one of them `addressed` in code with a test that exists
  > and discriminates — three were confirmed by defect injection. The review is
  > not wrong about the work; it is wrong about which obligation each test
  > belongs to, and that alone is enough to fail a gate outright.
  >
  > **Ruled out, so nobody re-derives it.** 93 of 118 mapping entries have empty
  > `obligation_ids`, which looks like DR-164's shed-work signature and is not:
  > an entry is per candidate test, and almost none of this repo's ~1,100 tests
  > bear on the mandate, so empty is the correct answer for them. Every
  > `_Mappings` call in the run also recorded `stop_reason: stop` — no truncation.
- **Status:** filed (comment on #245). Rewritten before posting to cover all five
  Gate 2 runs rather than run 1 alone: the cause is the instruction rather than
  the mechanism, the first fix overcorrected into over-mapping, and the second
  took it from 9 instances to 1.

### [2026-08-13] #225: seven ratings moved between two runs one commit apart, three of them on untouched scope exclusions
- **Kind:** filing (comment on existing issue #225)
- **Found during:** #266, Gate 2 run 3
- **Where:** `dogfood-logs/266-gate2-run3/output.log`, the `Changes since b55eef5a` section
- **Severity:** blocker (it is what stops #266 reaching a clean gate)
- **What's wrong:** the tool's own delta section reports seven obligations
  falling between two heads one commit apart. Three are **scope exclusions**
  nothing in that commit touched. One fell from `strongly supported` to
  `unsupported` in the very commit that added a dedicated test for it.
- **Why I didn't act:** not fixable inside #266 and not fixable by iterating —
  three runs produced 9, then 2, then 5 findings, with the movement uncorrelated
  with the work.
- **Drafted fix:** comment on **#225**:

  > **Seven movements between two heads one commit apart, computed by the tool itself.**
  >
  > From #266's Gate 2 (`dogfood-logs/266-gate2-run3/`), base `265bfac`, heads
  > `b55eef5` → `95efe1e`. This is the tool's own `Changes since` section, not a
  > reconstruction:
  >
  > ```
  > closed:
  >   A statement that no test can evidence a criterion carries a reason.
  >       test evidence: nominally supported -> strongly supported
  > moved:
  >   ...two runs produce the same statements    strongly -> partially
  >   ...a test bearing on several criteria      strongly -> partially
  >   ...every weak criterion answered           strongly -> UNSUPPORTED
  >   ...two runs, same statements (constraint)  strongly -> partially
  >   ...code-alone exclusion unchanged          strongly -> UNSUPPORTED
  >   ...request size unchanged                  strongly -> partially
  >   ...non-test evidence not recommended       strongly -> partially
  > ```
  >
  > Two things make this a stronger instance than the earlier ones.
  >
  > **Three of the seven are scope exclusions** — obligations of the form "the
  > change does not alter X". The commit between the two heads touched none of
  > them, and by construction a scope exclusion's evidence is the *absence* of
  > work, so there is nothing for added tests to have perturbed.
  >
  > **One moved against the direction of the work.** *"A review in which every
  > weak criterion is answered with a statement that no test can evidence it
  > produces a report"* fell from `strongly supported` to `unsupported` in the
  > commit that added `test_every_weak_obligation_declined_still_returns_a_result`,
  > a test whose entire subject is that obligation and which carries the
  > omission contrast that makes it discriminating.
  >
  > The `closed` line shows the same run correctly recognising a fix landing, so
  > the delta machinery is working; it is the ratings underneath that are moving.
- **Status:** filed (comment on #225, rewritten with the #266 filtering caveat)

### [2026-08-19] An obligation true by construction earns a test for a defect that cannot exist
- **Kind:** filing (new issue, child of #183)
- **Found during:** #266, Gate 2 runs 4 and 5
- **Where:** `dogfood-logs/266-gate2-run4/output.log`, obligation 20
- **Severity:** should-fix
- **What's wrong:** `constraint-03` of #266's mandate is unfalsifiable once
  `constraint-02` enumerates four values — the field is one enum, so "both
  required and not required" is unrepresentable. Run 4 rated it `partially
  supported` and prescribed a test whose `detects` names *"two redundant internal
  flags"*, an implementation that does not exist. Run 5 rated the same obligation
  `strongly supported`. Neither run recognised the kind of statement it was.
- **Why I didn't act:** the tautology was kept deliberately, on the human's
  instruction, as an experiment to see how the tool handles one. Fixing the tool
  is outside #266.
- **Drafted fix:** filed as a child of #183 — see the issue for the full text.
- **Status:** filed (#270, sub-issue of #183)

### [2026-08-19] Context stated as current behaviour becomes an obligation to preserve it
- **Kind:** filing
- **Found during:** #269, Gate 1 run 1
- **Where:** `src/acceptance/requirement/obligations.py`
- **Severity:** should-fix
- **What's wrong:** the `## Task` section described current behaviour in the
  present tense — what the tool does today and why it is wrong. Two of the five
  obligations derived from it require that behaviour to *continue*:
  `rerun-rederive-from-scratch` (*"Decomposition is re-derived from scratch on
  every run, and a changed task invalidates everything…"*) and
  `criterion-wording-churn-across-runs` (*"…criterion wording churn occurs, with
  identifiers re-minted alongside the wordings"*). Both are satisfied by **not
  doing the task**, so a correct implementation is scored as failing them. Three
  more turned completed measurements into obligations
  (`criterion-churn-preserves-content`, `not-model-nondeterminism`,
  `task-text-is-prompt-for-later-stages`). Evidence:
  `dogfood-logs/269-gate1-run1/`, with `269-gate1-run2/` showing all five gone
  after the narrative was trimmed.
- **Why I didn't act:** it is in `requirement/`, and #269 delivers carry-forward,
  not the derivation prompt.
- **Drafted fix:** **not a new issue — this is #212**, *"Task files cannot
  distinguish context from requirements, so background becomes an obligation"*,
  and the resolution is the `## Context` section that issue already proposes.
  #212 already names the inverted form — *"an obligation to preserve the thing
  being removed"* — from #202's Gate 1, so this is a **reproduction on a second
  mandate**, not a new dimension. Post as a **comment on #212** on that basis:
  it moves the evidence from three runs of one task file to two task files 
  written eight months apart, which is what distinguishes a house-style artifact 
  from a property of the format. Two details worth adding: the three
  measurement-derived obligations show the same failure for *completed
  measurements*, not just problem statements, and trimming the narrative removed
  all five — so a Context section parsed but not decomposed would have sufficed
  here, which is direct support for Deliverable 4.
- **Status:** filed (comment on #212)

### [2026-08-19] A scope exclusion is derived as a prohibition on behaviour that must keep working
- **Kind:** filing
- **Found during:** #269, Gate 1 run 2
- **Where:** `src/acceptance/requirement/obligations.py`
- **Severity:** should-fix
- **What's wrong:** `exclusion-03` says prior-review selection for stages other
  than decomposition — which `rerun.py::find_prior_review` performs over git
  ancestry — is out of scope, i.e. this change leaves it alone. The derived
  obligation reads *"The change does not perform prior-review selection for
  stages other than decomposition via `rerun.py::find_prior_review` over git
  ancestry"*, which as an obligation on the delivered system forbids behaviour
  that exists today and must keep working. The contrast is in the same run:
  `exclusion-02` was reframed positively and correctly, as *"The continued run is
  named only by its identifier."* Evidence: `dogfood-logs/269-gate1-run2/`.
- **Why I didn't act:** `requirement/`, outside #269's area, and the exclusion is
  correctly worded — this is not a task-file fix.
- **Drafted fix:** file as a child of **#181**, and cross-reference **#262**,
  which is the same inversion reached through a constraint rather than a scope
  exclusion — worth checking whether one fix covers both before either is
  scheduled. Acceptance: a scope exclusion naming existing behaviour yields an
  obligation that permits that behaviour to continue, or no obligation at all,
  never one prohibiting it. Labels `bug`, `track:checker`.
- **Status:** filed (#272, sub-issue of #181)

### [2026-08-19] An explicit obligation restating another explicit obligation is not reconciled with it
- **Kind:** filing
- **Found during:** #269, Gate 1 run 3 (post-#271)
- **Where:** `src/acceptance/requirement/linking.py`
- **Severity:** should-fix
- **What's wrong:** in run 3, `task-01` yielded six obligations and `task-02`
  four. Two are correctly linked — `constraint-01-unchanged-requirement-no-model-call`
  *(also serves constraint-01)* and `every-run-reports-identifier` *(also serves
  constraint-20)*. Six are unlinked restatements:

  | obligation | restates | type |
  |---|---|---|
  | `unchanged-requirement-carries-obligations` | `constraint-02`/`-03` | inferred |
  | `edited-requirement-rederived-from-old-and-new-text` | `constraint-04` | explicit |
  | `new-requirement-derived-fresh` | `constraint-08` | explicit |
  | `disappeared-requirement-drops-obligations` | `constraint-06` | explicit |
  | `run-records-derived-work` | `task-02` prose | inferred |
  | `later-run-can-name-continued-run` | `task-02` prose | inferred |

  The clearest is `disappeared-requirement-drops-obligations` against
  `constraint-06`'s `drop-obligations-for-removed-requirement` — near-identical
  ids, same assertion, no link. The first row is **exactly #268** (an *inferred*
  obligation restating an explicit one). The three explicit-on-explicit rows are
  the same defect on an axis #268 does not cover, which is what makes this a
  separate filing rather than a comment on #268.
- **Why I didn't act:** `linking.py` is outside #269's area. It is a Gate 2
  hazard, not a Gate 1 one — each restatement independently demands evidence.
- **Drafted fix:** file as a child of **#181**, cross-referencing **#268** as the
  inferred-vs-explicit half of the same problem, and say plainly that the
  mechanism works and is under-applied — two links were made in the same run.
  Evidence: `dogfood-logs/269-gate1-run3/`. Acceptance: an obligation restating
  an explicit constraint is linked to it regardless of whether either is inferred
  or explicit. Labels `bug`, `track:checker`.
- **Status:** filed (#273, sub-issue of #181)

### [2026-08-19] A derived obligation dropped the symbol its requirement named
- **Kind:** filing
- **Found during:** #269, Gate 1 runs 2 and 3
- **Where:** `src/acceptance/requirement/obligations.py`
- **Severity:** should-fix
- **What's wrong:** `exclusion-03` names `rerun.py::find_prior_review`. Run 2's
  obligation retained the symbol; run 3's dropped it, leaving *"The change does
  not perform prior-review selection for stages other than decomposition."* The
  task file was byte-identical between the two runs; only the tool changed
  (#271). This is the #193 §3 axis: symbol loss is invisible to both recall and
  precision, because the aligner correctly matches an obligation that dropped its
  symbol to one that kept it — so no set metric will ever report it, and it is
  caught only by reading.
- **Why I didn't act:** `requirement/`, outside #269's area.
- **Drafted fix:** file as a child of **#181**, with the run 2 / run 3 pair as
  the evidence and the note that the two runs differ only in tool version.
  Acceptance: an obligation derived from requirement text naming a symbol retains
  that symbol. Cross-reference #193 §3 as the reason no existing metric catches
  it, and #195's decompose-regression suite as where the assertion belongs.
  Labels `bug`, `track:checker`.
- **Status:** filed (#274, sub-issue of #181)

### [2026-08-19] Scope-exclusion typing flipped in both directions on unchanged requirement text
- **Kind:** filing
- **Found during:** #269, Gate 1 runs 1 and 2
- **Where:** `src/acceptance/requirement/obligations.py`
- **Severity:** should-fix
- **What's wrong:** across three runs, three scope exclusions whose text was
  byte-identical throughout took three different types:

  | requirement | run 1 | run 2 | run 3 (post-#271) |
  |---|---|---|---|
  | `exclusion-01` | `functional` | `human_review` | `regression` |
  | `exclusion-06` | `human_review` | `functional` | `human_review` |
  | `exclusion-07` | `human_review` | `functional` | `human_review` |

  `exclusion-06` and `-07` returned to `human_review` after passing through
  `functional`, so #271 did not settle this. **The caveat that bounds this
  evidence:** no two runs share both a tool version and a surrounding registry —
  runs 1→2 changed the task file's `## Task` section, runs 2→3 changed the tool —
  and the decomposer reads the whole registry as context (#178). This is
  corroborating evidence, **not a controlled measurement**.
- **Why I didn't act:** outside #269's area, and a controlled test (perturb one
  unrelated bullet, hold the tool fixed) is #193/#205's work.
- **Drafted fix:** this is the scope-exclusion typing instability already queued
  against **#205** — post as a **comment on #205** carrying this instance and its
  three-run evidence, rather than filing a duplicate. State the caveat above in
  the comment rather than presenting it as a measurement. Note that #205's
  original instance and this one differ in direction, so the fix must pin the
  type rather than merely exclude `human_review`, and that #271 — which moved the
  evidence decision into decomposition — did not resolve it.
- **Status:** filed (comment on #205)

### [2026-08-19] One requirement yields two obligations stating the same property
- **Kind:** filing
- **Found during:** #275, Gate 1 run 1
- **Where:** `src/acceptance/requirement/obligations.py`
- **Severity:** should-fix
- **What's wrong:** two single-property constraints each produced two
  obligations that differ only in voice. `constraint-07` ("The report states,
  for a criterion whose prescription was not obtained, that no prescription was
  produced for it.") produced `report-no-prescription-produced`
  (`functional`, imperative) and `report-says-no-prescription-produced`
  (`explanation_observability`, the requirement text verbatim). `constraint-12`
  ("A response naming the same criterion more than once is rejected.") produced
  `reject-duplicate-criterion-names` and `duplicate-criterion-rejected`, both
  `error_handling`, and that pair was flagged nowhere. `constraint-08`, the same
  shape of sentence, produced one. Not the twin-across-sections shape of
  #245/#273 and not attributable to task-file wording: one requirement, one
  property, two obligations.
- **Why I didn't act:** `requirement/`, outside #275's area.
- **Drafted fix:** file as a child of **#181**, titled *"One requirement yields
  two obligations stating the same property, differing only in voice"*.
  Body: the two instances above with their ids and types, the `constraint-08`
  counter-example from the same run, and the note that #242's linking policy
  then fails to merge them so the redundancy survives to Gate 2 — where each
  copy independently demands evidence. Distinguish from #273 (restatement
  *across* requirements) and #224 (under-splitting) explicitly. Acceptance: a
  requirement stating one property yields one obligation; #195's
  decompose-regression suite carries a case over this run's breakdown.
  Evidence: `dogfood-logs/275-gate1-run1/`. Labels `bug`, `track:checker`.
- **Status:** filed (#277, sub-issue of #181)

### [2026-08-19] An all-duplicate cluster merged nothing — #242 without a spurious member
- **Kind:** filing (comment)
- **Found during:** #275, Gate 1 run 1
- **Where:** `src/acceptance/requirement/linking.py:382-396`
- **Severity:** should-fix
- **What's wrong:** the unreconciled-cluster message fired over
  `report-states-no-prescription-produced-for-omitted-criterion`,
  `report-no-prescription-produced` and `report-says-no-prescription-produced`.
  In #242's instance an unrelated third member dragged two genuine duplicates
  into an inconsistent cluster. Here **all three are genuine duplicates**, so no
  false-positive link is available to blame — a pair among three synonymous
  obligations was *denied*. Same policy, opposite input: a false negative on a
  true pair, not a false positive on an unrelated one.
- **Why I didn't act:** `requirement/`, outside #275's area, and #242 is open.
- **Drafted fix:** post as a **comment on #242** carrying the message verbatim,
  the three obligations with their source requirements, and the point that the
  all-or-nothing policy is now shown to lose merges in both directions — so a
  fix aimed only at suppressing spurious links would not cover this instance.
  Evidence: `dogfood-logs/275-gate1-run1/`.
- **Status:** filed (comment on #242)

### [2026-08-19] Every `test_demand` twin went unmerged; the three merges are all non-`test_demand`
- **Kind:** filing (comment)
- **Found during:** #275, Gate 1 run 1
- **Where:** `src/acceptance/requirement/linking.py`
- **Severity:** nice-to-have
- **What's wrong:** of nine constraint/completion twin pairs in one run, three
  merged and nine remained. All six completion obligations typed `test_demand`
  are unmerged (6 of 6); completion obligations typed anything else merged 3 of
  6, and all three merges are with a non-`test_demand` twin. One run, so a
  correlation rather than a finding — but it is a mechanical explanation for
  #273's "inconsistent rather than absent", and cheap to test.
- **Why I didn't act:** `requirement/`, outside #275's area; #273 is open and
  is the right home.
- **Drafted fix:** post as a **comment on #273** with the merged/unmerged table
  from this run and the type correlation, stated as a hypothesis to check
  against #269's run-3 breakdown rather than as an established cause.
  Evidence: `dogfood-logs/275-gate1-run1/`.
- **Status:** filed (comment on #273)

### [2026-08-19] `litellm>=1.50` admits 1.97.0, which breaks every live call
- **Kind:** filing
- **Found during:** #275, Gate 1 run 1
- **Where:** `pyproject.toml:12`
- **Severity:** should-fix
- **What's wrong:** a fresh `.venv` in this worktree resolved litellm **1.97.0**
  against pydantic **2.13.4**, and every live call died in litellm's own
  response construction: `` `Message` is not fully defined; you should define all
  referenced types, then call `Message.model_rebuild()` ``, surfaced as
  `APIConnectionError`. The other worktrees hold 1.96.2 and work. `pyproject.toml`
  floors the dependency at `litellm>=1.50` with no ceiling, so every new
  environment picks up the break — and it bites **recording**, which is the first
  thing a new worktree must do. Replay-mode runs and CI are unaffected, which is
  why nothing caught it.
- **Why I didn't act:** the venv pin unblocked #275 (`pip install litellm==1.96.2`);
  editing `pyproject.toml` on this branch would put a dependency change in a
  presentation-fix PR.
- **Drafted fix:** file as a child of **#184**, titled *"A fresh install picks up
  a litellm that cannot make a live call"*. Body: the traceback, the two
  versions, and the point that replay-only CI cannot detect it. Acceptance:
  `pyproject.toml` constrains litellm to a range where a recording run works, and
  something exercises a live-call code path against the installed version — even
  if only a construction-level smoke check that does not call a provider.
  Labels `bug`, `track:checker`.
- **Status:** filed (#278, sub-issue of #184)

### [2026-08-19] No retry when the prescribing stage omits a criterion
- **Kind:** decision
- **Found during:** #275, Gate 1
- **Where:** `src/acceptance/coverage/recommendations.py`
- **Severity:** nice-to-have
- **What's wrong:** nothing on the path retries. #275 makes an omission
  survivable and legible, but the prescription is still lost for that criterion,
  and #275's own evidence (12 of 13 returned, `stop_reason: "stop"`) suggests a
  single re-ask for the missing ids would close most instances. What survives a
  retry is also a far stronger signal than what survives a first call.
- **Why I didn't act:** deliberately excluded from #275's mandate — it is a
  second design question (how many re-asks, what the request key does with a
  second call, how replay records it) and folding it in risks the disposition
  fix that #258 is blocked on.
- **Drafted fix:** **recommendation — file as a follow-up issue under #185**,
  after #275 lands, titled *"Re-ask once for the criteria the prescribing stage
  omitted"*. Acceptance: a bounded re-ask over the missing ids only; a second
  omission is recorded as not-obtained exactly as #275 does; the retry request is
  recorded and replays deterministically. **Alternative rejected:** doing it
  inside #275 — it would expand a fix that unblocks another task, and the
  not-obtained disposition is needed whether or not a retry exists.
- **Status:** filed (#280, sub-issue of #185) — #275 landed as `441c829`

### [2026-08-19] Twenty ratings moved on a test-only change — a controlled #252 pair
- **Kind:** filing (comment)
- **Found during:** #275, Gate 2 runs 1 and 2
- **Where:** `src/acceptance/evidence/strength.py:132-139`,
  `src/acceptance/evidence/discrimination.py`
- **Severity:** should-fix
- **What's wrong:** run 1 rated **20 of 31** obligations `partially supported`
  and run 2 rated **25 strongly supported**, over a **byte-identical source
  diff** — the only change between them is 57 added lines in two test files.
  Three of the twenty had a concrete gap the new tests genuinely close. The other
  seventeen were held down by defects no test can kill: *"correctly marks the
  tested omission case indeterminate, but mishandles a different omitted
  criterion elsewhere"*, *"rejects unasked criteria in general, but the specific
  test input is accidentally treated as asked"* — restatements of "your test only
  covers what it covers". Under `caught == total` a single unkillable entry caps
  the rating permanently, so those seventeen should not have cleared, and they
  did. The unrequested-change list moved the same way over the same diff: 7
  entries with one `risky` in run 1, 2 entries both `in_service` in run 2.
- **Why I didn't act:** `evidence/`, outside #275's area, and #252 owns the
  mechanism.
- **Drafted fix:** post as a **comment on #252**. #252 owns the permissive
  direction — a lazily enumerated defect list buying `strongly_supported`; this
  is the strict direction of the same arithmetic, and the pair shows the rating
  tracking the *volume* of test material rather than the gaps named. Say plainly
  that this is an unusually controlled instance: same tool version, same task
  file, same source diff, one variable. Evidence:
  `dogfood-logs/275-gate2-run1/` and `-run2/`, with both judgements. Cross-ref
  #180 (instability) and #250 (run 1 prescribes the test it already cites as
  that obligation's evidence, in obligation 1).
- **Status:** filed (comment on #252)


### [2026-08-19] The whole-review abort on a skipped recommendation survives #271 — FIXED by #279
- **Kind:** filing
- **Found during:** #269, Gate 2 run 3
- **Where:** `src/acceptance/coverage/recommendations.py:196`
- **Severity:** ~~blocker~~ — **resolved before filing**
- **Resolution:** **#279** (*Record an omitted recommendation instead of
  abandoning the review*) landed on `main` and fixes exactly this. Gate 2 run 4,
  rebased onto it, renders the full report. **Do not file** — kept here as the
  record of how it was found and confirmed fixed.
- **What's wrong:** the review aborts before rendering with *"no recommendation
  for 2 of 49 weak obligation(s): carry-forward-unchanged-merge-decisions,
  reask-merge-decision-when-either-obligation-changed"*. **No report exists**, so
  Gate 2 cannot be assessed at all — not clean, not unclean, unknown. 47 answered
  obligations, every coverage finding and the verdict are all destroyed by two
  skipped recommendations. Deterministic: reproduced identically on a replay
  re-run.

  This is the defect #258 was blocked on for a week and that **#271 landed to
  close (#266)**. The comment #271 wrote directly above the raise states the
  reasoning that was supposed to make it unreachable — *"Every obligation
  reaching here requires test evidence, decided at decomposition. So silence is
  once again the only thing this has to reject — there is no correct reason for
  the model to skip one"*. The premise may be right; the conclusion does not
  hold, because the model skipped two anyway.

  Not a hard threshold: runs 1 and 2 of the same gate rendered at 44 and 49 weak
  obligations. That restates #258's transcript finding — partitioning does not fix
  this, it only shrinks how much each abort destroys.
- **Why I didn't act:** `coverage/` is outside #269's area, and fixing the
  recommender inside this branch would be a second delivery hiding in one PR.
- **Drafted fix:** file as a child of **#185**, referencing #266 and #271 as the
  prior attempt and #258 as the earlier victim. The design question to settle in
  the issue: a skipped recommendation should degrade **that obligation** to "no
  recommendation available", not destroy the report — the current rule treats an
  incomplete answer as no answer, which is right for a disposition covering the
  mandate (M1.2.r2) and wrong for an advisory prescription attached to one
  obligation. Acceptance: a response that omits a recommendation for one weak
  obligation still produces a report, that obligation is marked as carrying no
  recommendation, and the omission is reported rather than silent. Labels `bug`,
  `track:checker`. Evidence: `dogfood-logs/269-gate2-run3/`.
- **Status:** closed — #279 landed the same fix independently. Nothing to file.

### [2026-08-19] Adding tests made 33 obligations worse — ratings degrade on a re-judgement
- **Kind:** filing
- **Found during:** #269, Gate 2 runs 4 and 5 (supersedes the run 2/3 draft below)
- **Where:** `src/acceptance/evidence/strength.py`, and the re-judgement path in
  `rerun.py` / `pipeline.py`
- **Severity:** blocker
- **What's wrong:** run 5 differs from run 4 by one commit that **adds nine tests
  and changes no source file**. The ratings moved like this:

  | rating | run 4 | run 5 |
  |---|---|---|
  | strongly supported | **37** | **4** |
  | partially supported | 3 | 48 |
  | nominally supported | 8 | 0 |
  | unsupported | 4 | 0 |

  **33 obligations got worse because evidence was added.** The cleanest instance
  is `unchanged-task-file-no-decompose-call`, where run 5 cites a strict
  **superset** of run 4's tests — the same on-point test plus two more — and drops
  from `strongly supported` to `partially supported`. The report's own delta
  section spells it out: `Changes since 2276c135:` is line after line of
  `test evidence: strongly supported -> partially supported`.

  Run 5 is an incremental re-run — `find_prior_review` selected run 4's review and
  re-judged what the change could affect. Nearly every obligation cites
  `tests/requirement/test_carry_forward.py`, so nearly every obligation was
  re-judged, and nearly every re-judgement came back a tier lower. Whether the
  cause is the re-judgement path or the strength judge being harsher on a second
  look is the question the issue has to settle; the observable fact is that a
  rating is currently a function of **how many times an obligation has been
  looked at**, not only of the evidence under it.

  This bounds what any Gate 2 verdict in this repository is worth right now, which
  is why it is a blocker rather than a should-fix.
- **Severity note:** raised from should-fix after run 5. The run 2/3 instance
  below is the same defect at two obligations, where it could still be argued as
  noise.
- **What's wrong:** `carry-forward-unchanged-merge-decisions` and
  `reask-merge-decision-when-either-obligation-changed` were both
  **`strongly supported`** in Gate 2 run 2, each citing two tests. One commit
  later, in run 3, both are not-strongly-supported — `weak` is defined as exactly
  that (`recommendations.py:139-142`), and their appearance in the weak set is
  what triggers the abort filed above.

  **Their evidence did not move.** The run-3 commit (`7fc842d`) touched
  `requirement/obligations.py` and appended two tests to
  `tests/requirement/test_carry_forward.py`. It did not touch
  `requirement/linking.py`, which is the code these two obligations are about,
  and it did not touch any of the four tests they cited in run 2 — all of which
  still exist and still pass (1186 passing). The obligation text is identical in
  both runs.

  So a rating moved while the code under review, the obligation text and the
  cited tests all stood still. What moved is unrelated content elsewhere in the
  same diff and the same test file.
- **Why I didn't act:** `evidence/` is outside #269's area, and no amount of test
  writing inside #269 can fix a rating that moves for reasons unrelated to tests.
- **Drafted fix:** file as a child of **#183**, cross-referencing **#251** (*a
  criterion is re-judged only when its own inputs changed, and a changed rating
  names the change*) — #251 is very close to being the fix, so check whether this
  belongs as evidence on it rather than as a new issue. Acceptance, in two parts
  because the run 4/5 pair separates them: (1) an obligation whose cited tests are
  a superset of a prior run's, with unchanged obligation text, does not receive a
  lower rating than that run gave it; (2) a rating that changes between two runs
  names what changed, per #251. Evidence: `dogfood-logs/269-gate2-run4/` and
  `-run5/` for the 37→4 collapse, `-run2/` and `-run3/` for the earlier
  two-obligation instance. Labels `bug`, `track:checker`.
- **Status:** filed (comment on #251). No separate issue: #251 already describes
  this defect and cites two smaller instances of it, so splitting it off would
  divide the evidence for one fix across two places.

### [2026-08-19] Are the measurement harness's model calls in scope for per-stage cost attribution?
- **Kind:** decision
- **Found during:** #264, Gate 1
- **Where:** `benchmark/instability.py:356`, `benchmark/alignment.py:77`
- **Severity:** should-fix
- **What's wrong:** #264's Acceptance says *"No call site reports as `unknown`"*,
  and the issue body counts benchmark's call sites among those that would. But
  CLAUDE.md's repo layout states plainly that `benchmark/` **is not part of a
  review run**, and the thing #264 builds is a per-run, per-stage cost footer for
  a review. Counting harness calls into a review run's footer would attribute
  spend to a run that did not make it.

  The exact inventory, walked today: **13** `.complete(` call sites, not the 14
  the issue body claims. One of the 13 —
  `benchmark/instability.py:262` — is a subclass override forwarding
  `super().complete(..., stage)`, not an originating call. Of the remaining 12,
  **10 are on the product path** and **2 are in `benchmark/`**. Three of the 10
  already pass `stage=` (`evidence/mapping.py:174`, `requirement/linking.py:520`,
  `requirement/obligations.py:877`), leaving **7 product-path sites to fix**.
  `evidence/discrimination.py:159` does **not** pass it, contrary to the issue body.
- **Why I didn't act:** resolving it silently would decide what the Acceptance
  means. It changes what the enforcement test asserts, so it has to be settled
  before that test is written.
- **Drafted fix:** **Recommendation — exclude `benchmark/`.** Scope the
  enforcement test to `src/acceptance/` minus `benchmark/`, so it fails when any
  of the 10 product-path sites omits `stage=`, and leave the harness's 2 alone.
  Rationale: the footer reports what a *review* cost, and the harness is a
  separate program that happens to share the client. `current-task.md` carries
  this as a scope exclusion (*"Model calls issued by the measurement harness,
  which is not part of a review run"*), so approving this is approving the task
  file as decomposed.

  **Resolved 2026-08-19 (human): exclude `benchmark/`.** The enforcement test
  scopes to `src/acceptance/` minus `benchmark/`, over the 10 product-path sites.

  **Alternative rejected:** pass `stage=` at all 12 sites so `unknown` never
  appears anywhere. It reads truer to the Acceptance's literal wording and costs
  two extra keyword arguments, but it puts harness spend into a review run's
  footer unless the aggregation then filters it back out — which is the same
  decision, made twice and in a place where it is easy to get wrong.
- **Status:** resolved (excluded — human decision, 2026-08-19); implemented in #264

### [2026-08-19] #278 is narrower than filed: 1.93.0 cannot be installed fresh either
- **Kind:** filing (comment on existing issue #278)
- **Found during:** #264, environment setup before Gate 1
- **Where:** `pyproject.toml:12`
- **Severity:** should-fix
- **What's wrong:** #278 reproduced today in a new worktree — a fresh
  `pip install -e ".[dev]"` resolved **litellm 1.97.0** and every live call died
  as described there. Two facts the issue does not yet carry:

  1. **The root cause, precisely.** Rebuilding the model by hand gives
     `PydanticUndefinedAnnotation: name 'ChatCompletionReasoningSummaryTextBlock'
     is not defined`. That type **is** defined, in litellm's own
     `litellm/types/llms/openai.py:526`, but `litellm/types/utils.py` annotates
     `Message` with it as a string under a `TYPE_CHECKING` import, so pydantic
     cannot resolve it at runtime. It is a litellm packaging bug, not a
     version-skew problem with `openai` or `pydantic`.
  2. **Pinning *down* is not a workaround in a fresh environment.**
     `pip install litellm==1.93.0` fails: pip selects the **sdist**
     (`litellm-1.93.0.tar.gz`) rather than a wheel, and the source build needs a
     Rust toolchain it then tries to download —
     `PermissionError: ... puccinialin/rustup-init/rustup-init.lock`. So the
     acceptable range is bounded on *both* sides, and #278's Acceptance should
     say which versions actually install *and* work. **1.96.2 is the only version
     confirmed good** (by #275, and by the pre-existing venvs).
- **Why I didn't act:** `pyproject.toml` is outside #264's area, and #278 already
  owns the fix. Unblocked instead by cloning the working `.venv` into the
  worktree and re-pointing its editable path file at the worktree's `src` — worth
  recording as the escape hatch, since `pip install -e .` cannot rebuild the
  environment while this is open.
- **Drafted fix:** comment on **#278** with the two points above. No new issue.
- **Status:** filed (comment on #278)

### [2026-08-20] #251 on a pair whose test file is byte-identical — three ratings fell with no source change at all
- **Kind:** filing (comment on existing issue #251)
- **Found during:** #264, Gate 2 (runs 1 and 2)
- **Where:** `evidence/mapping.py` — the mapping half, so #182 as much as #251
- **Severity:** blocker (it is what keeps Gate 2 from ever coming back clean)
- **What's wrong:** between the two runs, three obligations went
  `strongly supported -> unsupported` and lost **every** mapped test, while:

  - the intervening commit (`23cf2e7`) touched exactly two files,
    `tests/support.py` and `tests/test_stage_attribution.py` (`git show --stat`);
  - **no source file changed** — not one line under `src/`;
  - **`tests/test_usage.py` is byte-identical between the two heads**, and it is
    the file holding the tests that were cited and then were not.

  | obligation | cited in run 1 | cited in run 2 |
  |---|---|---|
  | `no-finer-than-stage-cost-attribution` | `test_usage.py::test_each_stage_is_accounted_for_separately_and_in_a_stable_order` | (no mapped test) |
  | `stage-attributed-run-cost` | same test | (no mapped test) |
  | `model-call-stage-usage-cost-cache-recording` | `test_usage.py::test_usage_details_are_read_from_a_mapping_too` | (no mapped test) |

  This is a tighter instance than the #269 pair already on #251: there the diff
  had grown in several places, so "the mapping saw a different diff" was an
  available explanation. Here the file carrying the lost tests did not change by
  a single byte, and neither did the code under review or the obligation text.

  **A mechanism worth checking, offered as a hypothesis.** #264's own footer —
  the thing this task built — instruments the stage that failed, and it shows
  mapping issuing **14 live calls in run 1** and **15 calls in run 2, of which
  only 3 were live**. So the added test file moved *partition boundaries*, and
  the three re-asked partitions answered differently from the recordings the
  other twelve replayed. That is DR-164 territory and would explain why the
  losses cluster on three obligations rather than scattering. Not verified:
  reading the two runs' mapping transcripts side by side would settle it.
- **Why I didn't act:** `evidence/mapping.py` is outside #264's area, and the
  gate's own rule forbids the only alternative — chasing the rating by writing
  more tests, which is what made #269's run 5 worse.
- **Drafted fix:** comment on **#251**, cross-referencing **#182**, with the
  table above, the `git show --stat` output, and the partition-count hypothesis
  flagged as unverified. Evidence: `dogfood-logs/264-gate2-run1/` and `-run2/`,
  which carry both `revisions.txt` files, so the pair is reproducible. No new
  issue — #251 already describes this defect and this is its cleanest instance,
  so splitting it off would divide the evidence for one fix.
- **Status:** filed (comment on #251)

### [2026-08-19] The Gate 1 procedure never passes `--continue`, so every gate re-run pays churn #269 already removes
- **Kind:** defect (documentation)
- **Found during:** #251, Gate 1 runs 2, 3 and 4
- **Where:** `CLAUDE.md`, *Dogfooding — the review gates*, Gate 1 step 1
- **Severity:** nice-to-have
- **What's wrong:** runs 2 and 3 differ by one bullet in `## Scope exclusions`,
  reworded from *"Partitioning the evidence-judgement request so that one
  criterion's request carries no other criterion's tests"* to *"Partitioning the
  evidence-judgement request per criterion"*. Four requirement pairs that were
  **not** touched inverted whether they merged:

  | pair | run 2 | run 3 | run 4 (`--continue` run 2) |
  |---|---|---|---|
  | `constraint-16` ↔ `completion-10` | **merged** | not merged | **merged** |
  | `constraint-01` ↔ `completion-02` | not merged | **merged** | not merged |
  | `constraint-02` ↔ `completion-03` | not merged | **merged** | not merged |
  | `constraint-07` ↔ `completion-05` | not merged | **merged** | not merged |

  **The third column is the point.** Runs 1–3 were all made without `--continue`,
  so nothing was carried and #269's machinery never ran (`0 carried, 0 revised` in
  each header). Run 4 replays run 3's task file naming run 2 as the continued run
  — `31 carried, 1 revised, 2 derived`, one decompose call — and reproduces run
  2's merge outcome exactly. `linking.py:482-500` carries a merge decision forward
  whenever both its obligations are unchanged (#269's `constraint-32`), so
  de-duping **is** covered and the stage is stable when the feature is used.

  What is left is that the documented Gate 1 command is
  `decompose --task current-task.md`, with no `--continue`. A gate's second and
  third runs are exactly where stability matters — they exist because the first
  run found something — and they are the runs that discard it.
- **Why I didn't act:** it is a change to `CLAUDE.md`'s gate procedure, which is
  not #251's area and is the human's to approve.
- **Drafted fix:** **no issue.** Add to `CLAUDE.md` Gate 1, step 1: *"On a re-run
  after reworking `current-task.md`, pass `--continue <previous run id>` — the run
  prints the id to continue. Without it nothing is carried forward and the
  obligation set is free to move for reasons unrelated to the rewording."* Note
  that `check` needs the same treatment if it takes the flag. Evidence:
  `dogfood-logs/251-gate1-run2/`, `-run3/`, `-run4/`.
- **Status:** fixed on `main`. `CLAUDE.md` Gate 1 gained the `--continue`
  paragraph with the #251 measurement as its evidence. `check` does take the flag
  — verified with `check --help` — so Gate 2 gained a note too, distinguishing
  `--continue` (carries the obligation set) from the prior *review* that
  `find_prior_review` selects over git ancestry (carries judgements, needs no
  flag).

**Correction:** an earlier version of this entry was a `should-fix` filing against
#181 claiming linking has no carry gate. That was wrong — `linking.py:482-500` is
the gate — and the claim was made without having run the tool with `--continue`.
The finding survives only as the documentation gap above.

### [2026-08-19] #272 gains two instances, and the mechanism is a trailing subordinate clause
- **Kind:** filing (comment on existing issue #272)
- **Found during:** #251, Gate 1 runs 1 and 2
- **Where:** `src/acceptance/requirement/obligations.py`
- **Severity:** should-fix
- **What's wrong:** two more scope exclusions derived as prohibitions on
  behaviour that must keep working, in one mandate, and both isolate the
  mechanism #272 does not yet name:

  | run | exclusion text | derived obligation |
  |---|---|---|
  | 1 | "Selecting which stored earlier state a repeated review continues, **which is done over git ancestry**." | "The change does not select which stored earlier state a repeated review continues **over git ancestry**." |
  | 2 | "Partitioning the evidence-judgement request **so that one criterion's request carries no other criterion's tests**." | "The evidence-judgement request for one criterion **carries no other criterion's tests**." |

  In both, a trailing subordinate clause was promoted into the obligation and the
  main clause's sense was lost. Run 2's is the worse of the two: the mandate
  excludes partitioning, so the request will keep carrying every criterion's
  tests, and the obligation asserts the exact opposite. Deleting the trailing
  clause fixed each one on the next run, which is what identifies the clause as
  the cause. The same shape decomposed **correctly** at #269 Gate 1
  (`dogfood-logs/269-gate1-run3/output.log:228`), so it is intermittent rather
  than systematic.
- **Why I didn't act:** `requirement/`, outside #251's area. Both were worked
  around by rewording the task file, which is the sanctioned Gate 1 fix, but the
  rewording is not the report.
- **Drafted fix:** post as a **comment on #272** with the table above, the #269
  counter-example, and the observation that the fix in both cases was deleting a
  trailing clause — which suggests an acceptance test shaped as *"an exclusion
  with a trailing relative or purpose clause yields an obligation whose sense
  matches the main clause"*. Evidence: `dogfood-logs/251-gate1-run1/` and
  `-run2/`.
- **Status:** filed (comment on #272)

### [2026-08-19] #277 gains an instance where the two obligations are byte-identical, not merely same-voiced
- **Kind:** filing (comment on existing issue #277)
- **Found during:** #251, Gate 1 run 1
- **Where:** `src/acceptance/requirement/obligations.py`
- **Severity:** should-fix
- **What's wrong:** `completion-02` ("A criterion whose requirement text, mapped
  test set and mapped test contents are unchanged keeps its stored rating **and**
  issues no evidence-judgement call") produced
  `criterion-unchanged-keeps-stored-rating` and
  `criterion-unchanged-no-evidence-judgement-call` — two obligations whose
  descriptions are byte-identical to each other and to the whole requirement.
  #277's instances differ in voice; these do not differ at all. It also differs in
  cause: the requirement here genuinely holds two claims, so splitting it is
  right — what is wrong is that neither half's description was narrowed to the
  half it covers, leaving two obligations nothing downstream can tell apart. The
  linking stage then reported it could not reconcile them.
- **Why I didn't act:** `requirement/`, outside #251's area. Fixed for this
  mandate by splitting the expectation into two bullets, which is a task-file fix
  and does not address the tool behaviour.
- **Drafted fix:** post as a **comment on #277** distinguishing the two causes —
  #277's is one property yielding two obligations, this is two properties yielding
  two obligations that are not narrowed to their property — and note that the
  second may be the easier acceptance test to write: *an obligation's description
  is not the whole of its requirement's text when that requirement yielded more
  than one obligation*. Evidence: `dogfood-logs/251-gate1-run1/`.
- **Status:** filed (comment on #277)

### [2026-08-19] #242 gains a third all-duplicate cluster, from a different mandate
- **Kind:** filing (comment on existing issue #242)
- **Found during:** #251, Gate 1 run 3
- **Where:** `src/acceptance/requirement/linking.py`
- **Severity:** should-fix
- **What's wrong:** the unreconciled-cluster message fired over
  `changed-rating-must-name-a-change` (`completion-07`),
  `changed-rating-names-one-given-change` (`constraint-11`) and
  `changed-rating-justifies-itself` (Task prose). All three state one claim — a
  judgement that alters a rating names one of the changes it was given — so, as in
  the #275 instance already queued against #242, there is no spurious third member
  to blame for the inconsistency: a pair among three synonymous obligations was
  denied, and the all-or-nothing policy then merged none of them. Three
  obligations survive to Gate 2 where there is one claim, each independently
  demanding evidence.
- **Why I didn't act:** `linking.py`, outside #251's area.
- **Drafted fix:** post as a **comment on #242** — or fold into the #275 comment
  already queued against it, if that one has not been posted when this is
  approved. Carry the message verbatim and the three obligations with their source
  requirements. Evidence: `dogfood-logs/251-gate1-run3/`.
- **Status:** filed (comment on #242). Posted as its own comment, not folded —
  the #275 one was already up.

### [2026-08-19] `litellm>=1.50` admits 1.97.0, which cannot make a live call at all — ALREADY FILED as #278
- **Kind:** filing (comment on existing issue #278), downgraded from a new filing
- **Where:** `pyproject.toml:12`
- **Found during:** #251, Gate 1
- **Severity:** nice-to-have

**Withdrawn as a new filing.** #278, *"A fresh install picks up a litellm that
cannot make a live call"*, was opened 2026-08-19 from #275's Gate 1 with the same
traceback and the same diagnosis. My instance adds only that #275 recovered with
`litellm==1.96.2` and this worktree with `1.93.0`, both against pydantic 2.13.4 —
worth a one-line comment on #278 confirming a second worktree hit it, and only if
the comment already on that issue does not say so. The original draft follows for
the record.

- **What's wrong:** a fresh `.venv` in this worktree resolved `litellm` to 1.97.0,
  and every `--mode record` call died before reaching the provider:
  `PydanticUserError: 'Message' is not fully defined; you should define all
  referenced types, then call 'Message.model_rebuild()'`, raised inside
  `litellm/types/utils.py` constructing its own `ModelResponse`, and surfaced as
  `APIConnectionError`. litellm 1.97.0 is incompatible with the resolved pydantic
  2.13.4. Pinning `litellm==1.93.0` — the version the primary worktree's venv
  holds — fixed it with no other change. **CI will not catch this**: the suite runs
  in replay mode and never calls `litellm.completion`, so the break is invisible
  until someone records, which is exactly when it is most expensive.
- **Why I didn't act:** changing a dependency floor is a dependency decision and
  touches every environment, not just #251's.
- **Drafted fix:** cap the range in `pyproject.toml` —
  `"litellm>=1.50,<1.97"` — or pin `litellm==1.93.0` outright. My recommendation
  is the cap rather than the pin, so the floor keeps admitting the versions that
  work. Worth a second item either way: a smoke test that constructs a
  `litellm.ModelResponse` and runs in CI, so a resolver moving under us fails
  loudly in replay-mode CI instead of silently at the next record run.
- **Status:** filed (comment on #278). Rewritten before posting: the existing
  comment there concluded that `litellm==1.93.0` *cannot be installed*, on the
  evidence of a `puccinialin/rustup-init.lock` `PermissionError`. That is a
  sandbox denial, not a pip failure — the same command succeeds with the sandbox
  off, and 1.93.0 recorded three `decompose` runs and a live `align_obligations`
  call on this worktree. So the comment is a correction, and 1.93.0 joins 1.96.2
  as a confirmed-good version.

### [2026-08-20] Carry-and-justify becomes a pipeline-wide contract, not a per-stage build
- **Kind:** filing
- **Found during:** #251, Gate 1 — raised by the human after run 4 showed #269's
  pattern covering both decompose stages
- **Where:** `src/acceptance/rerun.py`, `src/acceptance/requirement/carry.py`,
  `src/acceptance/requirement/ledger.py`
- **Severity:** should-fix
- **What's wrong:** #269 established a three-part contract for one stage — work
  from the named prior run, skip any unit whose own inputs are unchanged, and put
  a unit whose inputs moved back in front of the model with the change in hand.
  #251 is the second instance. Seven more model-call stages have nothing of the
  kind, and the whole-pipeline mechanism that does exist — `rerun.py`, M7.5 —
  carries at one coarse granularity: an obligation is stale if any *file* it cites
  was touched (`stale_obligation_ids`). That rule is what produced the 37→4
  collapse recorded on #251. So this is not greenfield: it is replacing one blunt
  predicate with a per-stage contract.

  Where it applies, by stage:

  | stage | unit | its own inputs | applies? |
  |---|---|---|---|
  | decompose derivation | requirement | requirement text | **done (#269)** |
  | linking / merge | obligation pair | both obligations | **done (#269)** |
  | open-question resolution | question | question + diff | yes |
  | test mapping | obligation | obligation + candidate tests | yes — and it is #182 |
  | discrimination | criterion | criterion + mapped tests + their source | **#251** |
  | coverage classification | obligation | obligation + cited hunks | yes |
  | unrequested-change detection | — | the whole diff | **no** |
  | disposition | unrequested change | that change + policy | yes |
  | recommendation | weak obligation | obligation + its evidence | yes |
  | declaration comparison | declaration claim | claim + obligations + evidence | yes |

  Unrequested-change detection is the one genuine exception and `pipeline.py:299`
  already says why: it is a judgement about the change as a whole, so there is no
  unaffected subset. A mandate saying *"every stage"* would put an unsatisfiable
  obligation in front of the tool.
- **Why I didn't act:** it is a plan-level decision about sequencing several
  issues, which is the human's.
- **Drafted fix:** file as a child of **#184** (determinism & reproducibility),
  titled *"Carry-and-justify is one contract every re-run stage implements"*.
  Body: the table above; the statement of the contract in three parts; the point
  that `rerun.py`'s file-level predicate is the current whole-pipeline answer and
  is the measured defect site; and the sequencing — #269 and #251 are instances
  one and two, this issue lifts the primitives out of `requirement/` and each
  remaining stage becomes its own small issue against the extracted contract.

  **Two things the issue must settle rather than assume:**

  1. **Justification does not generalise as cleanly as carry.** `DR-269`
     deliberately refused to show the model its prior answer — *"anchoring bias is
     defeated by not asking"* — while #251's second half shows the stored rating.
     Both are defensible: an evidence class is ordinal, so "it got worse" is a
     claim that can be interrogated, whereas a merge decision is boolean and has
     nothing to justify. Settle whether justification is universal or applies only
     where the output is ordinal.
  2. **Whether this closes into #253 or stands beside it.** #253 is the
     *structural* determinism refactor and explicitly scopes judgement-stability
     behaviour out, to #251 and #254. This is a third axis — incremental re-run
     semantics — and I believe it stands alone, but #253's own "Open" section
     already asks whether it should close into #184, and three overlapping
     determinism issues is one too many.

  Acceptance: the carry contract lives in one stage-agnostic module; #269's two
  stages and #251's consume it rather than each defining it; each remaining stage
  has its own issue naming its unit and its inputs; `rerun.py`'s file-level
  predicate is retired rather than left beside the new one. Labels
  `track:checker`, `decision`.
- **Status:** filed (#286, sub-issue of #184)

### [2026-08-20] The echoed-obligation defect is not a uniform low rate — it concentrates on scope exclusions
- **Kind:** filing
- **Found during:** design discussion on duplicate obligations (no issue in flight)
- **Where:** `src/acceptance/requirement/obligations.py:220` (prompt) vs `:378-384` (schema)
- **Severity:** should-fix
- **What's wrong:** #256 — the open decision to rename `_Yielded`'s two obligation
  fields so their relationship is stated — presents the echoed-head defect as a
  low uniform rate (4 in 1,055 transcripts) with no mechanism. That is why it was
  deferred as unurgent. A scan of the current transcript cache shows the four
  occurrences are not spread out: all four are in **one response**, all four on
  **scope-exclusion** requirements, and in that same response the non-exclusion
  requirements used the two fields correctly.

  > Over the 79 current-schema transcripts in `.acceptance/cache/` — current
  > meaning obligations carried inside their disposition, after #204 — there are
  > 505 yielded dispositions, 469 of them single-obligation:
  >
  > | requirement kind | echoed | total | rate |
  > |---|---|---|---|
  > | scope exclusion | 4 | 102 | 3.9% |
  > | everything else | 0 | 403 | 0.0% |
  >
  > Fisher exact, two-sided: **p = 0.00159**.
  >
  > The single transcript carrying them (`c8f94d48113c…`):
  >
  > ```
  > exclusion-03  n=2 echo=True   exclusion-04  n=2 echo=True
  > exclusion-05  n=2 echo=True   exclusion-06  n=2 echo=True
  > task-01       n=3 echo=False  task-02       n=2 echo=False
  > task-03       n=2 echo=False
  > ```

  **The mechanism is a collision between the prompt and the schema.**
  `_SYSTEM_PROMPT` tells the model that every scope-exclusion bullet "produces
  EXACTLY ONE obligation stating the ABSENCE of the excluded work". The schema
  then offers a required singular `obligation` *and* a `more_obligations` list.
  Told the answer is singular and handed two slots, filling both is a defensible
  reading. The echo fires exactly where the prompt is most emphatic about
  singularity — the opposite of a random low-rate fault.
- **Why I didn't act:** #256 is deferred by design to the next change that already
  forces a re-record of the decompose transcripts, and that sequencing still
  holds. This changes the issue's evidence, not its schedule.
- **Drafted fix:** `add_issue_comment` on **#256** carrying the table, the Fisher
  result, the transcript breakdown, and the prompt/schema collision. Two things
  the comment should say that the issue does not:

  1. **The deferral rationale needs restating.** "No measured urgency: 4
     occurrences in 1,055 transcripts" understates it — the right denominator is
     scope-exclusion dispositions, where the rate is 3.9%, and scope exclusions
     are common in this repo's own mandates.
  2. **The prompt sentence may matter more than the rename.** #256's deliverable
     bundles a field rename with a prompt sentence. The evidence points at the
     "EXACTLY ONE" instruction as the trigger, so the two halves are separable and
     the prompt half is testable on its own.

  Also worth noting on the issue: a paired A/B test is cheap and available — the
  28 cached requests that contain scope exclusions, re-issued under variant
  schemas, about 84 calls, roughly $0.75 — but it is powered only to show an
  effect go to zero, not to measure a halving.
- **Status:** **FILED** as a comment on #256 on 2026-09-01. Approved for
  filing 2026-08-20 and again at triage. Verified before posting that the
  mechanism is live: `_Yielded` still carries a required singular `obligation`
  beside a `more_obligations` list. **One verified fact was added to the drafted
  text**: the echo is no longer silent — `obligations.py` now detects
  `more_obligations[0]` repeating `obligation` and records an `UnusableAnswer`
  for it. That lowers severity without touching the cause, and the comment says
  so.

### [2026-08-20] Decision: derive dispositions and obligations in two passes, instead of encoding "at least one" as head-plus-rest
- **Kind:** decision
- **Found during:** design discussion on duplicate obligations (no issue in flight)
- **Where:** `src/acceptance/requirement/obligations.py` — `_Yielded`, `_Decomposition`, `decompose`
- **Severity:** should-fix
- **What's wrong:** the split of a non-empty obligation list into a required
  `obligation` plus a `more_obligations` list exists solely because OpenAI strict
  mode rejects `minItems`, and it is the sole source of the ambiguity behind #256
  (the field-rename decision) and #248 (the closed bug where an echoed head became
  a second obligation). #256 accepts the encoding and tries to make the ambiguity
  rarer with better field names. The alternative is to remove the need for a
  multi-element schema at the point of derivation.
- **Why I didn't act:** an open design decision that changes a response schema and
  re-records the whole decompose corpus — the human's call, and CLAUDE.md says to
  sequence that cost deliberately.
- **Drafted fix:** file as a child of **#181** (the decomposition-quality
  umbrella), labels `track:checker`, `decision`, titled *"Split derivation into a
  disposition pass and a per-requirement obligation pass"*. Body:

  > **Pass A — disposition.** Batched as today, so the request partitioning from
  > DR-164 is unchanged. Returns exactly one disposition per requirement id and
  > **carries no obligations at all**: `yielded`, `no_obligation` with a reason, or
  > `open_question` with ids.
  >
  > **Pass B — obligations.** Scoped to **one** requirement that Pass A
  > dispositioned `yielded`:
  >
  > ```python
  > class _DerivedObligation(StrictResponseModel):
  >     obligation: _DecomposedObligation   # required, singular — no list
  >     states_further_obligations: bool
  > ```
  >
  > Re-ask while `states_further_obligations` is true, passing the obligations
  > already derived, up to a cap.
  >
  > **Non-emptiness stays structural**, via the required singular field, so #217 —
  > which settled that a `yielded` disposition naming no obligations must be
  > impossible to express rather than caught afterwards — is honoured. But there is
  > no second slot, so #256's ambiguity does not exist, and the scope-exclusion
  > case, where the echo actually concentrates, gets a schema matching the prompt's
  > "EXACTLY ONE" exactly.
  >
  > **Multiplicity becomes an explicit judgement** — a boolean the model is asked —
  > rather than something inferred from how it filled two fields.
  >
  > **What it buys beyond #256:**
  >
  > - **#231 becomes structural.** #231 is the open bug where derived obligations
  >   are not local to their requirement: a two-line edit re-split two untouched
  >   requirements and churned 27 of 33 obligation ids. Pass B's request contains
  >   one requirement, so its request key is a function of that requirement alone.
  >   An edit to requirement 7 cannot re-split requirement 12, because requirement
  >   12's call is byte-identical and replays. #231's symptom is unreachable by
  >   construction.
  > - **#277** — the bug where one requirement yields two obligations stating the
  >   same property in different voices — is less likely when the call is scoped to
  >   one requirement and the default shape is one obligation. Not eliminated; the
  >   model can still answer `states_further_obligations: true` wrongly.
  > - **#298** — where a repeated disposition with renamed ids aborts the entire
  >   review. Split, an unusable Pass B answer is a re-ask of one requirement
  >   rather than a rejected batch.
  > - **#205** — assigning obligation types in a separate pass — composes
  >   naturally.
  >
  > **Costs, stated honestly:**
  >
  > - **Call volume.** 505 yielded dispositions across the current corpus against
  >   79 batched calls — roughly six times as many, about $4.50 to re-record. A
  >   33-requirement mandate goes from about 5 calls to about 35.
  > - **But that cold-start figure overstates the steady state.** Per-requirement
  >   calls are individually cacheable and compose with #269's carry-forward
  >   ledger, so a re-run after a one-bullet edit re-issues one call rather than a
  >   batch. Gate 1 re-runs — the case that matters, since a second run only exists
  >   because the first found something — get cheaper, not dearer.
  > - **Call count becomes input-dependent**, driven by a model boolean. Still
  >   deterministic at temperature 0, but it is a new determinism surface (#184's
  >   umbrella), and hitting the cap must be recorded as an unusable answer, never
  >   silently truncated.
  > - **Two-stage disagreement** — Pass A says `yielded`, Pass B produces nothing
  >   usable — is a new failure mode needing a policy.
  > - Re-records the whole decompose corpus, so sequence it *with* #256 rather than
  >   after it. This change would be the re-record #256 is waiting for, and if it
  >   lands, #256's rename is moot.
  >
  > **Open, to settle in the issue:**
  >
  > 1. **What context Pass B sees.** Locality argues for the requirement alone, but
  >    a bullet's meaning can depend on its section — a `## Scope exclusions`
  >    heading changes the required form entirely. Pass the *structured* section
  >    context, never re-pasted markdown; the never-markdown-as-interchange
  >    invariant applies.
  > 2. **Whether Pass A can be trusted to classify without deriving.** Deciding
  >    "this yields something checkable" may be unreliable without attempting the
  >    derivation, in which case Pass A's `no_obligation` rate could rise. This is
  >    the main risk to measure before committing, and it is cheap to measure:
  >    replay the cached inputs through a disposition-only prompt and compare the
  >    `no_obligation` set against what the current single call produced.
  > 3. **Whether this supersedes #256 or subsumes it.** I believe it supersedes —
  >    the rename mitigates an encoding this removes.
  >
  > **Acceptance:** an empty `yielded` stays impossible to express; no response
  > shape can produce a byte-identical obligation pair inside one requirement;
  > #195's decompose-regression suite passes with obligation ids stable across an
  > edit to an unrelated requirement, which is #231's case; the cap and the
  > two-stage-disagreement paths each have a recorded unusable answer.

  My recommendation: worth doing, but on the strength of #231 (obligation churn
  from unrelated edits) and #298 (one bad disposition aborting a review) rather
  than #256. The duplicate-obligation cases actually blocking work — #277, #242
  and the instance recorded on #277 from #251's Gate 1 — are untouched by either
  this or the rename, and #242 is what #292's Gate 2 is stuck behind.
- **Status:** **CLOSED, resolved against, 2026-08-29.** Approved at #317's Gate 1.
  Pass B as drafted here is a call scoped to **one** requirement with a free-text
  quotation, and `docs/experiments/317-over-answering/findings.md` §7 measures
  that as the corpus's worst-performing shape: of the four recorded calls asking
  about a single `task-*` requirement, three return an obligation quoting a
  requirement they were not asked about, and the two largest instances anywhere
  are of exactly this form. #317 takes the per-requirement call but pairs it with
  a quotation restricted to that requirement's own spans, which is the version
  that works. "At least one obligation" then needs no encoding at all: one
  requirement, one required field.

### [2026-08-20] Decomposition has not raised an open question since #217, because `yielded` and `open_question` are mutually exclusive
- **Kind:** filing
- **Found during:** design discussion (no issue in flight)
- **Where:** `src/acceptance/requirement/obligations.py:352-431` (`_Yielded` / `_RaisedOpenQuestion`), `:1103` (`_in_registry_order`)
- **Severity:** blocker
- **What's wrong:** the decomposer has produced **zero** open questions since
  2026-08-06 and has never once chosen the `open_question` disposition.

  > Decompose transcripts in `.acceptance/cache/`, by recording date:
  >
  > | window | calls | open questions |
  > |---|---|---|
  > | 2026-07-21 … 2026-08-05 | 87 | 74 |
  > | 2026-08-06 … 2026-08-20 | 96 | **0** |
  >
  > Every disposition ever returned, across the whole cache (1,109):
  > `yielded` 1020, `no_obligation` 89, `open_question` **0**.

  Two commits on the boundary cause it:

  1. **#202 (`95a3856`, Aug 5)** — open questions used to flow straight from the
     response into `Decomposition`. Now they survive only if a disposition names
     them, and `_in_registry_order` silently drops any that nothing references.
  2. **#217 (`1c71535`, Aug 6)** — the dispositions became a mutually exclusive
     union. `_Yielded` carries no open-question field, so raising a question
     costs the requirement's whole obligation set.

  The prompt then settles the choice every time: `yielded` "should be the large
  majority", `no_obligation` is narrowed to bare section markers, and REFERENCES
  YOU CANNOT RESOLVE steers ambiguity back into `yielded`. A requirement that
  both yields obligations and is materially ambiguous has no way to say so.

  **The store already supports what the response schema forbids.**
  `review_state.py:379-380` gives `RequirementDisposition` independent
  `obligation_ids` and `open_question_ids` lists. #217 narrowed the wire below
  the store it writes into.

  **This contradicts a standing invariant.** CLAUDE.md: *"Uncertainty is
  first-class. `Indeterminate` and open-question outputs are valid, expected
  results — don't force a confident verdict."* The schema forces it.

  #217's stated goal was making a *self-contradictory* disposition
  unrepresentable — a `yielded` naming no obligations. Making "yielded AND
  uncertain" unrepresentable appears to be collateral; I did not find it argued
  in the commit or the module docstring, and the #217 issue should be checked
  before the filing asserts intent.

  **Confound considered and rejected as the main cause:** task-file wording has
  genuinely improved over the same period. But the cut is abrupt across one day
  rather than gradual, and the disposition has been chosen zero times — including
  on Aug 5 transcripts where the model still raised 6 questions through the old
  flat path. Better inputs produce fewer questions, not a categorical zero.
- **Why I didn't act:** it changes a response schema and re-records the decompose
  corpus, and it touches #217's settled design — the human's call.
- **Drafted fix:** file as a child of **#181**, labels `bug`, `track:checker`,
  titled *"Decomposition cannot raise an open question about a requirement that
  also yields obligations, and has raised none since #217"*. Body: the tables
  above, the two commits, the store/wire mismatch, and the invariant collision.

  Candidate directions, not settled:

  - Add `open_question_ids: list[str]` to `_Yielded`, so a requirement can yield
    and still flag an ambiguity. Smallest change; matches the store; does not
    reopen #217, whose invariant is about the obligation set being non-empty, not
    about questions.
  - Keep the union and add a fourth `yielded_with_question` shape. More explicit,
    but a fourth shape is what #217 removed and the name invites confusion.
  - Leave the schema and fix the prompt. Cheapest, but the evidence says the
    schema decides this — the model is choosing rationally given the trade.

  My recommendation: the first. Acceptance: a requirement can carry both
  obligations and open questions in one disposition; an unreferenced open
  question is a rejected response rather than a silent drop; #195's
  decompose-regression suite gains a case over a task file with a genuine
  ambiguity inside an otherwise-yielding requirement.

  Sequence with **#113** (questions dropped downstream and never gating the
  verdict) — fixing derivation alone would produce questions that still do not
  reach the verdict.
- **Status:** filed (#303, sub-issue of #181). Filed on the human's direct
  instruction rather than at a gate. Direction settled by them: make open
  questions compatible with obligations, i.e. the first candidate above.
  #217's own deliverable confirms the mutual exclusivity was never intended —
  it constrained each arm's own field to be non-empty and never said `yielded`
  must lack `open_question_ids`.

### [2026-08-20] #304 gains an instance: five of seven twin pairs unmerged, silently

- **Kind:** filing
- **Found during:** #293, Gate 1 (run `136b6616a990d48f`,
  `dogfood-logs/293-gate1-run1/`)
- **Where:** `src/acceptance/requirement/` — the obligation-linking pass
- **Severity:** should-fix
- **What's wrong:** `current-task.md` for #293 states each rule as a Constraint
  and mirrors it as a Completion expectation, producing seven twin pairs. Two
  merged (`constraint-04`/`completion-05`, `constraint-05`/`completion-06`) and
  five did not, leaving five duplicate obligations that will be judged
  independently at Gate 2. No `Unreconciled linking answers:` block appeared, so
  this is #304 (twins unmerged with no diagnostic) and not #242 (which reports
  itself).
- **Why I didn't act:** #304 is already filed under #181; this is a second
  measured instance on a different mandate, so it belongs as a comment on that
  issue rather than as new work inside #293.
- **Drafted fix:** an `add_issue_comment` on **#304**:

  > Second instance, from #293's Gate 1 (`dogfood-logs/293-gate1-run1/`, run
  > `136b6616a990d48f`).
  >
  > The mandate states each rule as a Constraint and mirrors it as a Completion
  > expectation — seven such pairs. **Two merged, five did not:**
  >
  > | Constraint | Completion expectation | Merged? |
  > |---|---|---|
  > | `constraint-01` unchanged inputs keep the stored rating | `completion-02` (first half) | **no** |
  > | `constraint-02` unchanged inputs cost no judgement request | `completion-02` (second half) | **no** |
  > | `constraint-04` mapped test set changed → judged again | `completion-05` | yes |
  > | `constraint-05` requirement text changed → judged again | `completion-06` | yes |
  > | `constraint-06` the file-touch rule is removed | `completion-07` | **no** |
  > | `constraint-07` coverage and evidence staleness decided separately | `completion-08` | **no** |
  > | `constraint-08` a repeated review produces the same review state | `completion-09` | **no** |
  >
  > No `Unreconciled linking answers:` block was printed, which is what separates
  > this from #242 — the failure is silent, and the only way to see it is to read
  > the breakdown against the task file by hand.
  >
  > Two details worth keeping. First, the merge rate is not a property of the
  > mandate's phrasing: `constraint-04`/`completion-05` and
  > `constraint-05`/`completion-06` are word-for-word identical between the two
  > sections and merged, while `constraint-06`/`completion-07` and
  > `constraint-08`/`completion-09` say the same thing in different words and did
  > not — so paraphrase, not identity, looks like the discriminator. Second,
  > `completion-02` was split into two obligations whose second is contained in
  > the first, and neither half merged with the constraint it restates, so one
  > requirement contributed two unmerged twins rather than one.
- **Status:** **filed** — approved at #293's Gate 1 and posted to #304 on
  2026-08-20 as a single comment covering runs 1 and 2, merged with the run-2
  addendum queued further down. The run-1 hypothesis that *"paraphrase, not
  identity, is the discriminator"* did **not** survive run 2 and was dropped from
  the filed text: `constraint-01` and `completion-02` are still a paraphrase and
  merged anyway.

### [2026-08-20] Decision: what decides implementation-coverage staleness once the file-touch rule is deleted

- **Kind:** decision
- **Found during:** #293, Gate 1
- **Where:** `src/acceptance/rerun.py:169` (`stale_obligation_ids`) and
  `src/acceptance/pipeline.py:309`
- **Severity:** blocker for #293
- **What's wrong:** #293 requires both that the file-touch staleness rule be
  *removed* and that coverage staleness be decided *separately* from
  test-evidence staleness — while its scope exclusions forbid *narrowing* which
  criteria are judged again in any stage other than test-evidence judgement.
  Today one predicate, `stale_obligation_ids`, gates both axes by asking whether
  any cited file was touched. Deleting it leaves coverage with no staleness rule,
  and the obvious replacement — comparing the contents of cited implementation
  spans — is strictly *narrower* than the file-touch rule and so is excluded.
- **Why I didn't act:** it decides the shape of the deliverable and changes the
  cost profile of a shipped feature (M7.5's incremental re-run), so it is the
  human's call at the gate rather than mine mid-task.
- **Drafted fix:** **coverage stops carrying and is re-derived for every
  obligation.** That satisfies all three requirements at once — the file-touch
  rule is gone, the two axes are decided by different rules, and coverage is
  *widened* rather than narrowed. The cost is near zero because
  `classify_coverage` is a **single batched call** over the whole obligation set
  (`src/acceptance/coverage/classify.py:142`), so narrowing the list only shrinks
  one prompt; it never removes a call. The same argument #293's own issue makes
  about mapping.

  Rejected alternative: give coverage its own content-level rule, keyed on the
  cited implementation spans. It preserves today's behaviour most closely and
  would be the better end state, but it narrows a non-evidence stage, which
  `current-task.md`'s fifth scope exclusion rules out, and it doubles the size of
  this task.

  Consequence either way, and it is inside #293's own area so it is part of the
  work rather than a queue item: `rerun.py::merge_carried_forward` currently takes
  a prior judgement **wholesale**, and its docstring argues explicitly against
  splicing a prior evidence class onto fresh citations. Once the predicate splits,
  an obligation can be fresh on coverage and carried on evidence, so that
  wholesale rule has to become per-axis and the docstring's argument has to be
  restated rather than deleted. That is a design change worth a Decision Record
  (`docs/DR-293-*.md`), which #286 is owed anyway.
- **Status:** **resolved** at #293's Gate 1, 2026-08-20. The human chose the
  recommendation: implementation coverage stops carrying and is re-derived for
  every requirement. They noted that a content-level rule for coverage is the
  better answer and is wanted eventually, as a defence against instability rather
  than as a cost saving — filed forward as the queue item below. No task-file edit
  was needed: widening what gets re-derived is permitted by the fifth scope
  exclusion, which forbids only *narrowing*.

### [2026-08-20] Give the code-verdict half its own content-level staleness rule

- **Kind:** filing
- **Found during:** #293, Gate 1
- **Where:** `src/acceptance/rerun.py`, `src/acceptance/pipeline.py:309`
- **Severity:** nice-to-have
- **What's wrong:** #293 deletes the "was a cited file edited?" rule and, on the
  human's call, replaces it for implementation coverage with nothing — coverage is
  simply re-derived for every requirement on every run. That is correct and nearly
  free, because `classify_coverage` is a single batched call, but it is the blunt
  answer. The sharp one is to compare the contents of the cited implementation
  spans, the way #293 does for mapped tests.
- **Why I didn't act:** deliberately deferred by the human at #293's Gate 1 —
  "a more sophisticated answer in order to prevent instability, but that's a
  future optimization". Doing it inside #293 would also have breached that task's
  own scope exclusion against narrowing any stage other than test-evidence
  judgement.
- **Drafted fix:** file as a **sub-issue of #185** (findings model, verdict and
  presentation — where coverage classification lives), sequenced after #293:

  > **Title:** Implementation coverage is re-derived only when the cited code changed
  >
  > #293 deleted the file-level staleness rule and, for the implementation-coverage
  > half, replaced it with "always re-derive". That is safe and costs almost
  > nothing — `classify_coverage` is one batched call over the whole obligation
  > set, so trimming the list shortens a prompt and never removes a call.
  >
  > It is still the blunt answer. Re-deriving a verdict is not free of consequence:
  > that is the whole finding behind #293 and #292 on the evidence side, where
  > asking the model again reliably produced a *worse* answer over unchanged
  > inputs. There is no reason to think the coverage verdict is immune, and
  > re-deriving it every run means it is exposed to that on every run.
  >
  > **Deliverable.** Decide implementation-coverage staleness by comparing the
  > contents of the spans in `coverage_refs`, not by re-deriving unconditionally.
  > Build it on `carry.py` as #291 and #293 do, not beside it.
  >
  > **Acceptance.**
  > - A requirement whose cited implementation spans are byte-identical keeps its
  >   stored coverage verdict.
  > - A requirement whose cited implementation spans changed is classified again.
  > - Editing code cited by one requirement leaves every other requirement's
  >   coverage verdict unchanged.
  > - Two reviews over the same stored state and inputs produce byte-identical
  >   review state.
  >
  > Related: #293, #292, #291, #286, #185.
- **Status:** **filed as #305**, sub-issue of #185, on 2026-08-20. The filed text
  states the motive the human gave — instability, not cost — and adds one
  acceptance item the draft lacked: an obligation citing no implementation at all
  must still always be classified.

### [2026-08-20] A reworded scope exclusion is re-derived from the new text and lands on the old, false obligation

- **Kind:** filing
- **Found during:** #293, Gate 1 (runs `136b6616a990d48f` and `a84c1b0c6e71916a`,
  `dogfood-logs/293-gate1-run{1,2}/`)
- **Where:** `src/acceptance/requirement/obligations.py` — scope-exclusion derivation
- **Severity:** should-fix
- **What's wrong:** #293's `exclusion-04` was reworded from *"Rejecting a
  re-judgement that names no change it was given"* to *"Changing how a
  re-judgement that names no change is rejected"*, precisely to stop the tool
  asserting that the delivered change must not contain behaviour that #292
  already built and that #293 depends on. **The derived obligation did not move at
  all** — same id, same description, `satisfied_by_absence` still true.
- **Why I didn't act:** rewording is the sanctioned fix for weak requirement text
  and it was tried; the controlled pair shows it is not the lever, and CLAUDE.md
  forbids rewording repeatedly to chase a gate.
- **Drafted fix:** an `add_issue_comment` on **#301**:

  > A sharper instance, with a controlled before/after pair, from #293's Gate 1
  > (`dogfood-logs/293-gate1-run{1,2}/`).
  >
  > One scope exclusion was reworded between the two runs and nothing else about it
  > changed:
  >
  > | | text | derived obligation |
  > |---|---|---|
  > | run 1 | Rejecting a re-judgement that names no change it was given. | The change does not reject a re-judgement that names no change it was given. |
  > | run 2 | Changing how a re-judgement that names no change is rejected. | The change does not reject a re-judgement that names no change it was given. |
  >
  > Byte-identical description, byte-identical id
  > (`rejecting-a-re-judgement-that-names-no-change-it-was-given-not-done`),
  > `satisfied_by_absence: true` in both.
  >
  > **This is not the carry reusing a stale entry.**
  > `.acceptance/ledger/a84c1b0c6e71916a.json` records the requirement as
  > `derivation: "revised"` with `revision_reason: "requirement text changed
  > from: Rejecting a re-judgement…"`, its `source_spans` quotes the **new**
  > sentence, and `observable_behavior` was genuinely re-derived — it differs
  > between the runs ("no work that rejects" → "no logic that rejects"). The model
  > saw the new wording and normalised *"Changing how X is done"* back into *"The
  > change does not do X"*.
  >
  > Those are different claims and the second one is false here. #292 built the
  > rejection of a re-judgement that names no change; it stays, and #293 builds on
  > it. The exclusion means "I am not touching that behaviour". The obligation says
  > "that behaviour must be absent from the change" — and marks itself
  > `satisfied_by_absence`, so at Gate 2 a diff that edits `evidence/anchoring.py`
  > and `evidence/discrimination.py` for the right reasons is set up to be reported
  > as breaching it.
  >
  > The general shape: an exclusion naming *a change to an existing behaviour* is
  > collapsed into an exclusion naming *the behaviour itself*. Those coincide only
  > when the behaviour does not already exist. Where it does, the derived
  > obligation contradicts the delivered tree, and no rewording available to the
  > task author fixes it.
- **Status:** **filed** — posted to #301 on 2026-08-20, approved at #293's Gate 1.
- **Third instance, #317's Gate 1 (2026-08-21) — drafted follow-up comment on
  #301, needs approval.** Different mandate, different exclusion shape, same
  "rewording moves nothing" outcome. `exclusion-01` read *"Whether an answer the
  review cannot read should stop the whole review or only the requirements that
  answer was asked about"* and yielded *"The review does not let an unreadable
  answer stop the whole review **or only the requirements that answer was asked
  about**"* — incoherent, since it denies both halves of an exhaustive pair. It
  was reworded into a noun phrase matching its four well-behaved neighbours,
  *"How much of a review an answer the review cannot read at all stops."* The
  requirement **was** re-derived — its obligation `type` moved `functional` →
  `compatibility`, and the run reports it among "2 revised" — and the
  description came back **byte-identical**, now corresponding to no text in the
  mandate at all. Adds to #301: the failure is not specific to
  *"changing how X is done"* phrasings; a *"whether A or B"* phrasing collapses
  the same way, and the malformed obligation outlives the wording that produced
  it. Evidence: `dogfood-logs/317-gate1-run{1,2}/`.

### [2026-08-20] #304 gains a second instance, and a meaning-preserving edit flips an untouched pair

- **Kind:** filing
- **Found during:** #293, Gate 1 run 2 (`a84c1b0c6e71916a`)
- **Where:** `src/acceptance/requirement/` — the obligation-linking pass
- **Severity:** should-fix
- **What's wrong:** run 2 merges four of the seven twin pairs where run 1 merged
  two. The only relevant edit between the runs made one trailing clause match its
  twin word for word, without changing meaning — and the merge outcome flipped for
  both halves of that requirement, including a pair whose own text was never
  edited.
- **Why I didn't act:** #304 is filed; this is evidence for it, not new work.
- **Drafted fix:** fold into the #304 comment already drafted above rather than
  filing separately — post one comment covering both runs, with run 2's table and
  this paragraph appended:

  > **Run 2 is the controlled half.** Two requirements were reworded after run 1 and
  > nothing else changed. Merges went from two pairs to four:
  >
  > | pair | run 1 | run 2 |
  > |---|---|---|
  > | `constraint-01` ↔ `completion-02` | unmerged | **merged** |
  > | `constraint-02` ↔ `completion-02` | unmerged | **merged** |
  > | `constraint-04` ↔ `completion-05` | merged | merged |
  > | `constraint-05` ↔ `completion-06` | merged | merged |
  > | `constraint-06` ↔ `completion-07` | unmerged | unmerged |
  > | `constraint-07` ↔ `completion-08` | unmerged | unmerged |
  > | `constraint-08` ↔ `completion-09` | unmerged | unmerged |
  >
  > The edit that moved it made `constraint-02`'s trailing clause identical to
  > `completion-02`'s. Meaning unchanged. And it flipped `constraint-01` too, whose
  > text was never touched — so a merge decision moved because a *neighbouring*
  > requirement was reworded.
  >
  > Lexical overlap is clearly not the whole rule — `constraint-01`'s "keeps the
  > rating stored for it" and `completion-02`'s "keeps its stored rating" are still
  > only a paraphrase, and merged. But it is enough of the rule that a task author
  > can move merge decisions by rephrasing, which is the edit CLAUDE.md forbids for
  > exactly this reason.
  >
  > One of the three still-unmerged pairs is defensible: `constraint-08` says a
  > repeated review "produces the same review state" and `completion-09` says
  > "byte-identical review state", which is a stronger claim. The other two are
  > plain restatements.
- **Status:** **filed** — merged into the single #304 comment above rather than
  posted separately, on 2026-08-20.

### [2026-08-20] A continued run keeps an obligation after its source sentence is deleted from the requirement
- **Kind:** filing
- **Found during:** #302, Gate 1
- **Where:** `src/acceptance/requirement/` — the `--continue` carry path (#269's
  mechanism), not the decomposer itself
- **Severity:** should-fix
- **What's wrong:** Editing a requirement to **delete** a sentence leaves the
  obligation derived from that sentence in the carried set. The obligation then
  traces to no text in the mandate, which breaches the standing invariant that
  every finding links to exact requirement text.

  Measured over two runs of the same task file, one carried and one fresh:

  | run | mode | `exclusion-01` obligations |
  |---|---|---|
  | `f1f9a9c986aeaafe` (run 3) | `--continue e5c2490c4a564ea5` | **2** |
  | `e884fa0078cdfdce` (run 4) | fresh, no carry | **1** |

  `exclusion-01` was trimmed from two sentences to one. Run 3 prints the trimmed
  one-sentence text and still carries
  `changes-answers-carried-and-identified-not-asked-or-decided` — *"The work
  changes how answers are carried and identified, not what is asked or decided"* —
  which is verbatim the deleted sentence. The fresh run over identical text yields
  one obligation. So the decomposer reads the current text correctly and the carry
  is what retains the orphan.

  This is a **deletion**, not a reword. #269's carry is built to hold an
  obligation stable when its requirement is reworded, which is exactly right; the
  gap is that a requirement whose text shrank still matches well enough to carry
  everything it previously produced.

  It matters more than a stray obligation, because `CLAUDE.md`'s Gate 1 tells
  every session to re-run with `--continue` after reworking `current-task.md` —
  so the defect fires precisely on the runs the procedure mandates, and the
  orphan is invisible unless a fresh run is done alongside to compare.
- **Why I didn't act:** outside #302's scope, which is response schemas. Fixing
  carry semantics would also re-key the decompose stage and force a corpus
  re-record that #302 is already going to pay once.
- **Drafted fix:** file as a **sub-issue of #181** (decomposition).

  > **Title:** A continued run keeps an obligation whose source sentence was deleted from the requirement
  >
  > **Body:** `--continue` carries obligations for a requirement whose text was
  > edited. When the edit **deletes** a sentence, the obligation derived from that
  > sentence is carried anyway, and afterwards links to no text in the mandate.
  >
  > Reproduced at #302's Gate 1 over one task file, `exclusion-01`, trimmed from
  > two sentences to one:
  >
  > | run | mode | obligations |
  > |---|---|---|
  > | `f1f9a9c986aeaafe` | `--continue` | 2 — including the deleted sentence, verbatim |
  > | `e884fa0078cdfdce` | fresh | 1 |
  >
  > Logs: `dogfood-logs/302-gate1-run3/` and `dogfood-logs/302-gate1-run4-diagnostic/`.
  >
  > Sharpest because `CLAUDE.md`'s Gate 1 requires `--continue` on every re-run
  > after reworking the task file, so this fires on the mandated path, and nothing
  > in the output reveals it — the run prints the *trimmed* requirement text above
  > the stale obligation.
  >
  > **Acceptance:** deleting a sentence from a requirement drops the obligations
  > derived from it on the next continued run; an obligation carried forward
  > still quotes text present in the current requirement; the existing reword
  > behavior (#269) is unchanged.
- **Status:** filed (#306, sub-issue of #181). Approved at #302's Gate 1.

### [2026-08-20] #242 gains a Task/Constraint duplicate pair that survives a fresh run
- **Kind:** filing
- **Found during:** #302, Gate 1
- **Where:** `src/acceptance/requirement/` — obligation merging
- **Severity:** nice-to-have
- **What's wrong:** #302's mandate states its core demand in the `# Task`
  headline and again as `constraint-01`. The two produce separate obligations
  that are never merged:

  - `task-01` → *"Every call a stage makes within one review run declares the
    same answer format."*
  - `constraint-01` → *"Every call a stage makes within one run declares the same
    answer format, whatever items that particular call asks about."*

  The tool demonstrably *can* merge a Task/Constraint pair — #265's Gate 1 run 3
  merged `task-01` with `constraint-05` into one shared obligation — so this is a
  non-merge, not a missing capability.

  Reproduced **fresh as well as carried**: run 4 with no carry produces
  `keep-stage-answer-format-stable-within-run` against
  `same-answer-format-within-run`. Not an artifact of `--continue`.
- **Why I didn't act:** the duplicate is redundant, not contradictory, and
  deleting `constraint-01` to move the tool's output would be editing the input
  to change what the review says. Left in place deliberately.
- **Drafted fix:** `add_issue_comment` on **#242**, matching how the previous
  three instances were recorded. Carry both obligation texts, the #265 run-3
  counter-example showing a merge does happen, and the run 3 / run 4 pair showing
  it is independent of the carry.
- **Status:** filed (comment on #242). Approved at #302's Gate 1.

### [2026-08-20] The mapper declines the obligation a test restates, while accepting four looser ones

- **Kind:** filing
- **Found during:** #293, Gate 2 (`dogfood-logs/293-gate2-run1/`, run
  `6f64baa7e8cf3a78`)
- **Where:** `src/acceptance/evidence/mapping.py`
- **Severity:** blocker — it was the only thing keeping #293's Gate 2 from clean
- **What's wrong:** the obligation
  `adding-test-to-unmapped-file-leaves-rating-unchanged` came back with no mapped
  test, and the prescribed test is almost word for word
  `tests/evidence/test_rejudge.py::test_a_test_appended_to_the_same_file_does_not_disturb_the_rating`,
  which is in the diff under review and which the same report cites twice under
  two other obligations.

  **Not a partitioning defect.** Transcript `c3f75a2e…` held both the obligation
  and the test in one request; the mapper returned four obligations for that test
  and none was this one, and mapped no test at all to this obligation. Mapping was
  not half-blind overall — two other obligations in the same run carry 20+ mapped
  tests each.
- **Why I didn't act:** there is no honest code change. The test exists, is
  correct, and was defect-injected. Writing a second test to coax the mapper would
  be rewriting the output rather than the software.
- **Drafted fix:** file as a sub-issue of **#182**, carrying the transcript
  evidence, the partitioning ruling-out, and one hypothesis marked as a
  hypothesis: the obligation's id reads `adding-test-to-**unmapped**-file-…`,
  which asserts the opposite of its own description, and ids are shown to the
  mapper.
- **Status:** **recorded on #173**, on 2026-08-20. Approved at #293's Gate 2.
  Filed first as #307, then found to be #173 — *"M4 mapping maps obligations to
  plainly unrelated tests while rejecting the on-point one"* — seen from the other
  side: there an obligation drew eleven unrelated tests and rejected the on-point
  one, here it drew none while its on-point test went to four looser obligations.
  #307 is closed as a duplicate of #173 and detached from #182; the evidence lives
  on #173. Filing it separately was my error — I did not check #182's existing
  children first. #293 merged with the gate deliberately not clean, on the human's
  approval, as #291 and #292 did.

### [2026-08-21] #173's premise does not survive measurement — the mapper is right 80% of the time and the pipeline takes one draw
- **Kind:** filing
- **Found during:** #173, pre-Gate-1 measurement
- **Where:** `src/acceptance/evidence/mapping.py` (the stage), measured off
  transcript `c3f75a2e067e…`
- **Severity:** blocker (for #173 as scoped — it changes what the task is)
- **What's wrong:** #173 is filed as a *precision* defect: the mapper declines
  the on-point obligation↔test pairing and accepts looser ones. Re-issuing the
  byte-identical recorded request 25 times against the same model, temperature
  and seed shows it is not a precision defect but the visible tail of per-call
  variance.

  | measurement | result |
  |---|---|
  | on-point pairing returned | **20 of 25 draws (80%)** |
  | distinct full answers | **23 across 25 draws** |
  | mean pairwise edge agreement (Jaccard, test→obligation edges) | **0.73** |
  | #173's own test — distinct id-sets | **10 variants, modal 12/25** |

  The recorded failure reproduces as 1 draw in 5, with the identical four ids.
  The stage is right about this pairing four times out of five; the pipeline
  takes exactly one draw and stores it as the finding.

  **Both standing hypotheses are null.** Two single-variable arms (N=5 each)
  against a control that already scores 4/5: correcting the contradictory
  obligation id (`adding-test-to-**unmapped**-file-…`) gave 5/5, and deleting
  the system prompt's *"a test returning five or more ids is usually a test
  whose ids were not each put to THE TEST"* sentence gave 4/5. Neither is
  distinguishable from the control. One control draw returned five ids
  *including* the on-point one, so the sentence is not acting as a hard cap.

  **Confounds checked, not assumed:** `mark_reusable_opening` is a no-op for
  `openai/gpt-5.4-mini`, so the control request is byte-identical to the
  recorded one; and `_litellm_effective_controls` confirms `temperature=0.0`
  and `seed=0` both survive to the provider rather than being silently dropped.
  The variance is the provider's own.

  **Scope of the claim, stated honestly:** this is one request, from the #293
  instance, on one model. The *original* #173 instance — an obligation drawing
  eleven plainly unrelated tests — is a different shape and I could **not**
  test it: transcript `3997392e175b…` is not in the cache and transcripts are
  gitignored, so it is unrecoverable without re-running that review against
  pre-#265 code. It may still be a systematic failure.
- **Why I didn't act:** it changes what #173 *is*, and therefore what
  `current-task.md` should mandate. That is the human's call, not mine.
- **Drafted fix:** comment on **#173** with the table above and the two null
  arms, and re-title the issue away from "maps obligations to plainly unrelated
  tests" toward per-call mapping variance. Then decide whether #173 closes into
  **#150** (mapping stability, reopened) / **#180** (judgement stability), or
  stays as the narrower mapping-layer half — the same question #180 already
  raised on this issue on 2026-08-04 and which was never answered.
- **Status:** **closed.** #173 was closed on 2026-08-21 as too narrowly scoped;
  the human is filing a larger change in its place. All measurements are
  recorded in `docs/DR-173-mapping-twin-splitting.md`. No comment was filed on
  #173 itself — the DR is the record.

### [2026-08-21] Unmerged twin obligations measurably starve each other of mapped tests
- **Kind:** filing
- **Found during:** #173, pre-Gate-1 measurement
- **Where:** `src/acceptance/requirement/` (cause) surfacing in
  `src/acceptance/evidence/mapping.py` (effect)
- **Severity:** blocker
- **What's wrong:** measured over the **recorded mapping corpus** — 53
  `_Mappings` transcripts in `.acceptance/cache/transcripts/`, no model calls,
  every judgement already recorded. Where two obligations in the same request
  state the same demand, a test that evidences it is mapped to **only one of
  them about half the time**.

  Five twin pairs, each confirmed by reading both descriptions rather than
  trusted from the similarity score:

  | twin pair | both | exactly one | split |
  |---|---|---|---|
  | `changed-rating-must-name-a-change` / `changed-rating-names-one-given-change` | 0 | 7 | **100%** |
  | `reuse-refusal-carries-reason` / `-2` | 1 | 4 | 80% |
  | `stored-rating-…-recorded-with-judgement-request` / `stored-rating-and-dependency-changes-in-request` | 6 | 4 | 40% |
  | `changed-criterion-gets-dependency-changes` / `…-stored-rating-and-dependency-changes` | 5 | 3 | 38% |
  | `reuse-rule-stated-in-one-place-constraint` / `…-no-stage-named` | 2 | 0 | 0% |
  | **total** | **14** | **18** | **56%** |

  Two similarity candidates were rejected on reading as genuinely distinct
  demands and are excluded above: `changed-criterion-gets-dependency-changes` /
  `changed-criterion-gets-stored-rating`, and
  `criterion-unchanged-inputs-no-judgement-request-2` /
  `unchanged-inputs-keep-stored-rating`.

  Restricting to the decomposer's own duplicate-slug marker alone — ids of the
  form `<base>` and `<base>-2`, the highest-precision detector available — the
  split rate is 4 of 13.

  **This is systematic, not sampling noise**, and it mechanically produces
  #173's headline symptom: if obligation X has a twin X′ and the mapper picks
  X′, X reports *no mapped test* and the recommendation stage prescribes a test
  that already exists and is cited elsewhere in the same report. That is #293's
  instance and #216's.

  **The decomposer already detects the collision.** A `-2` suffix means it
  generated the same slug twice, noticed, and disambiguated instead of merging.
  The information needed to merge is present at decomposition time and is being
  thrown away.
- **Limit on the number, stated honestly:** 53 requests but only **4 distinct
  task decompositions** among them. The 32 opportunities are distinct test
  judgements but cluster within 4 tasks, so 56% is a solid effect of uncertain
  magnitude, not a precise rate. `dogfood-logs/` (170 directories) is unmined —
  it holds rendered reports rather than transcripts and needs a different parser.
- **Why I didn't act:** the fix is at the decomposition layer (#304), which is
  out of scope for #173.
- **Drafted fix:** comment on **#304** with the table above as measured
  downstream cost — it converts #304 from a tidiness complaint into the
  probable cause of a mapping defect. Comment on **#182** that its
  mapping-precision children (#173, #245, #249) should be re-measured after
  #304 lands, since some of their symptoms are likely its.
- **Status:** open. **Replicated on independent data:** parsing the committed
  `dogfood-logs/*/output.log` reports — **76 distinct decompositions**, versus
  4 in the transcript corpus — gives both=200, exactly-one=228, **split 53%**,
  against 56% from the transcripts. Two corpora, two parsers, same answer.

  **Triage, 2026-09-01: still open, and half of it is now stale.** The *effect*
  was measured on `evidence/mapping.py`, which #316 retired and which no longer
  exists, so the 56% and 53% split rates describe a stage that does not run. The
  *cause* is untouched: #304 is open and the decomposer still leaves twins
  unmerged. The effect must now reappear in the pair stage — five obligations
  restating one rule enumerate defects that share a kill vector, which is the
  2026-08-30 entry below — and nobody has measured it there. The human's triage
  disposition was to file only the #256 and #262 comments, so this stays
  drafted. **Whoever files it must say the numbers are from the retired
  stage**, or it reads as current evidence.
  **FILED 2026-09-03**, as instance 5 in a combined comment on #304, approved at
  #43's Gate 2. The comment carries the stale-numbers caveat in full: the 56% and
  53% split rates describe `evidence/mapping.py`, which #316 retired.

  Restricted to pairs whose obligation text is **byte-identical**, splitting is
  3 of 16 — undeniable errors, but thin. Split rate by similarity band rises as
  pairs get *less* identical (45% at 0.80–0.89, 60% at 0.60–0.64), but that
  band table is **confounded and must not be read as an error curve**: below
  identity, mapping a test to only one of two obligations is often the correct
  answer, so a perfect mapper would produce a rising curve too.

  **Still open after #173 closed on 2026-08-21** — this is a filing against
  #304, not against #173, and the evidence stands on its own. Recomputable at
  any time via `acceptance.benchmark.twin_splitting`; detail in
  `docs/DR-173-mapping-twin-splitting.md` §2.

  **Fresh instance, #317's Gate 1 (2026-08-21), and it sharpens the last point
  above.** `dogfood-logs/317-gate1-run2/`: `task-01` yielded
  `combine-agreeing-accounts-2` stating the same property as `constraint-01`'s
  `combine-agreeing-accounts` — same generated slug, `-2` applied, no merge. In
  the **same run** the linker correctly merged `disagreement-stops-review`
  across `task-01` and `constraint-05` and labelled it "(also serves
  constraint-05)", so this is not a linker that was idle. And the duplicate
  survived a rewrite of `task-01` that removed the sentence stating the
  property: run 1's Task paragraph restated `constraint-01`, run 2's names only
  the topic, and the decomposer manufactured the full restatement anyway. The
  `-2` marker being the highest-precision detector available, and still unused
  while a merge lands beside it, is the concrete form of "the information needed
  to merge is present at decomposition time and is being thrown away".

### [2026-08-21] Mapping prompt wording is a well-powered null; the defect is in the response shape
- **Kind:** decision
- **Found during:** #173, pre-Gate-1 measurement
- **Where:** `src/acceptance/evidence/mapping.py` — the `_Mappings` response
  schema and its system prompt
- **Severity:** blocker (it decides what #173's mandate is)
- **What's wrong:** four arms over 46 real corpus requests, 8 draws each,
  **1,472 calls**. Metric is label-free: two obligations stating the same
  demand must get the same answer, so "mapped to exactly one" is an objective
  error. Guard metric is mean ids per test, so an arm cannot win by mapping
  everything to everything.

  | arm | split rate | vs control | correct (both) |
  |---|---|---|---|
  | control | 148/748 = 19.8% | — | 600 |
  | remove the *"five or more ids"* sentence | 149/726 = 20.5% | z=−0.35, **p=0.72** | 577 |
  | add an explicit "restatements must both be returned" rule | 111/690 = 16.1% | z=1.82, **p=0.068** | 579 |
  | both changes | 123/633 = 19.4% | z=0.17, p=0.87 | 510 |

  **The prompt-contradiction hypothesis is refuted.** The prompt does contain
  two instructions in tension — *"return every id that passes"* versus *"a test
  returning five or more ids is usually a test whose ids were not each put to
  THE TEST"* — and removing the second changes nothing, on a sample large
  enough to have caught a small effect. Recorded because it is a plausible
  story that is wrong, and someone will propose it again.

  The explicit twin rule is the only arm that moves, and weakly: 3.7 points,
  p=0.068, under a fifth of the errors. Combining both changes loses the gain
  and costs 90 correct mappings.
- **The design conclusion:** the cause is structural, not verbal. The schema
  asks for `test → [obligation_ids]` — one joint judgement in which every
  obligation competes for a slot in a single shortlist. No prose can force
  per-obligation evaluation when the output shape rewards picking a list, which
  is how two obligations with *identical text* receive different answers.
  Making each pairing its own question — `test × obligation → boolean` —
  guarantees identical obligations the same answer structurally. A per-test
  call carrying a boolean per obligation keeps the call count unchanged and
  only grows the response; that is the shape to test first.
- **Why I didn't act:** it is the mandate for #173 and wants agreement before
  `current-task.md` is written around it.
- **Note on cost:** this run was estimated at ~$2.90 and cost roughly **$13** —
  the request selector returned 46 requests where I had assumed ~8, and the
  script's own printed estimate was lost to output buffering before it
  committed. Any future arm run must assert its job size before the first call.
- **Status:** **closed** — recorded in `docs/DR-173-mapping-twin-splitting.md`
  §3. The structural fix it proposed was piloted and **failed**; see the next
  entry.

### [2026-08-21] The forced per-obligation verdict cuts splits by destroying recall — do not build it
- **Kind:** defect
- **Found during:** #173, pre-Gate-1 measurement (capped pilot, 72 calls, $0.51)
- **Where:** proposed change to `src/acceptance/evidence/mapping.py`'s response
  schema
- **Severity:** blocker (it removes the design the previous entry recommended)
- **What's wrong:** the entry above concluded the defect was structural — that
  `test → [obligation_ids]` lets obligations compete for slots in a shortlist —
  and proposed replacing it with a verdict required for **every** obligation,
  `test → {obligation_id: bool}`, enforced by `strict` mode so a shortlist is
  impossible. Piloted over 6 corpus requests, 6 draws, against control:

  | arm | splits | correct (both) | mean ids/test | tests answered | cost/call |
  |---|---|---|---|---|---|
  | control | 19/172 = 11% | 153 | 1.54 | 9.2 | $0.00423 |
  | verdicts | 1/63 = **2%** | **62** | 0.57 | 9.2 | $0.00981 |

  **The split rate improved for the wrong reason.** Both arms answered the same
  number of tests (9.2), so nothing was skipped — the verdict arm simply
  answered *false* far more often, losing **91 of 153 correct twin-mappings, a
  59% recall loss**, to remove 18 splits. Asked in isolation whether a test
  would fail if one obligation's behavior were missing, the model defaults to
  no.

  That is DR-164's failure mode — the mapping stage shedding work — which #164
  exists to prevent. The guard metric (mean ids per test, 1.54 → 0.57) is what
  caught it; a split-rate-only pilot would have reported this as a success.
- **Why I didn't act:** the variant is dead as written; anything replacing it
  must be scored on recall as well as splits.
- **Drafted fix:** none yet. Any successor must hold `both` at or above control
  while cutting `one`. Worth trying: keep the list shape but ask the model to
  re-read its own answer against every obligation it omitted, as a second pass.
- **Status:** **closed** — recorded in `docs/DR-173-mapping-twin-splitting.md`
  §3, including the rule that any successor is scored on recall as well as
  splits. The untested second-pass design is carried in the DR's closing
  section.

### [2026-08-21] Prompt caching is worth about half the mapping stage's cost and production appears to get none of it
- **Kind:** filing
- **Found during:** #173 structural pilot (usage recorded per call)
- **Where:** `src/acceptance/llm.py`, request assembly generally
- **Severity:** should-fix
- **What's wrong:** measured cache behaviour over repeated mapping calls whose
  requests share a prefix. Draws were run sequentially per request so the cache
  could warm; draw 0 is the cold reference.

  Warming curve (control arm): 48% → 73% → **94% → 94% → 94%** → 83% of prompt
  tokens served from cache.

  Once warm, **94% of input tokens are reused**, and measured cost/call fell to
  **$0.00423** against **$0.0089** for the recorded pre-#265 transcript at 0%
  cached — roughly **half**.

  **This is not the first evidence that the ordering works.** #191's branch
  measured **84–93%** of each *discrimination* verdict request served from the
  provider's cache, live, because both its prompts put the invariant code block
  first (`session-state/191.md`, 2026-08-13); #265 generalised that ordering to
  every stage. The correction matters to how this is filed: the question is not
  whether prefix ordering buys reuse, but whether #265 extended it to mapping.

  Every recorded transcript in the corpus still shows `cached_tokens: 0` and
  they all predate #265, so **mapping in a live run remains unmeasured**. Within
  one review the obligations block is shared by every partitioned mapping call,
  so it should warm after the first call.
- **A limit worth stating, because it constrains every future fix:** the
  discount applies to **input only**. The failed verdict arm's penalty was 2.5×
  *output* (787 → 1,981 completion tokens/call), which is never cached, so its
  cost stayed 2.3× control even at a 74% hit rate and does **not** amortize as
  the cache warms. No design that grows the response can be paid for by
  caching.
- **Why I didn't act:** out of scope for #173, and it belongs with #265's work
  rather than with mapping.
- **Drafted fix:** run one live review post-#265 and report `cached_tokens` per
  stage; if it is still near zero, file against #265's umbrella (#184,
  determinism & reproducibility, which owns `llm.py`). Cheap to check and worth
  roughly half the model spend of a run.
- **Status:** **closed 2026-09-01 — see the triage note below.** Was recorded as
  "open, and independent of #173", a filing against #184
  and survives #173's closure on 2026-08-21. Detail in
  `docs/DR-173-mapping-twin-splitting.md` §4, including the constraint that the
  discount is input-only, which bounds the cost of any future stage redesign.
- **Triage, 2026-09-01: OVERTAKEN — closed, no action.** The drafted action was
  "run one live review post-#265 and report `cached_tokens` per stage; if it is
  still near zero, file against #184". Both halves happened: #316's Gate 2
  measured **0.0% on all seven stages** over 1,012 calls, and **#324** was filed
  against #184 carrying exactly that. The input-only constraint this entry
  states is recorded in `docs/DR-173-mapping-twin-splitting.md` §4 and is
  unaffected.

### [2026-08-21] `discovery.py`'s docstring claims a call graph the module does not have

- **Kind:** defect
- **Found during:** #312, while drafting sub-issue #314's Inputs
- **Where:** `src/acceptance/evidence/discovery.py:4`
- **Severity:** should-fix
- **What's wrong:** the module docstring says existing tests are connected to a
  changed symbol "by call graph, non-call reference, import, or naming". There
  is no call graph. `_names_called` collects the names called directly inside a
  test node, `_names_referenced` collects every identifier in it, and
  `_imported_module_stems` collects the module's top-level import stems; those
  three are intersected with `_changed_symbol_names` and
  `_changed_module_stems`. Nothing resolves a called name to a definition and
  nothing follows an edge transitively, so the module reports positive
  name overlap and cannot establish that a static path is absent.
- **Why this matters beyond tidiness:** the claim was believed. DR-312's
  resolved question 2 originally had the reachability prefilter reusing "M4.1
  discovery's call graph", taken from this docstring without reading the code.
  A code check caught it before #314 was filed, and the DR now carries an
  amendment; had it not, #314 would have been scoped against machinery that does
  not exist. A docstring that overstates its module is a live trap for exactly
  the design work that reads docstrings to scope an issue.
- **Why I didn't act:** out of scope for #312, which ships a design record and a
  backlog split and touches no source.
- **Drafted fix:** one line. Replace "by call graph, non-call reference, import,
  or naming" with wording that matches the implementation — e.g. "by overlap
  between the names a test calls or references, or the modules it imports, and
  the symbols and modules the change touched". Optionally add the limitation
  the amendment turns on: this reports positive overlap and cannot prove a path
  absent. No behavior change, no transcript impact.
- **Status:** **FIXED, 2026-09-01**, approved at triage. The docstring now names
  `_names_called`, `_names_referenced` and `_imported_module_stems` and states
  outright that there is no call graph, that nothing resolves a name to a
  definition or follows an edge transitively, and that the module cannot
  establish a path is absent. It also records that the claim was believed once,
  in DR-312, so the next reader knows the trap was real. Suite: 1311 passed, 2
  xfailed; ruff check and format clean.

### [2026-08-21] One requirement split across twelve `yielded` dispositions aborts the whole review — a second cause for #298's crash

- **Kind:** filing
- **Found during:** #313, Gate 1 (runs 1 and 2 —
  `dogfood-logs/313-gate1-run1/`, `dogfood-logs/313-gate1-run2/`)
- **Where:** `src/acceptance/requirement/obligations.py:1275` (the raise), with
  the guard that misses it at `:1214-1244`
- **Severity:** blocker — it produced no decomposition at all, so #313's Gate 1
  cannot be reached on this task file
- **What's wrong:** decompose batch 1 was asked about `exclusion-05`,
  `exclusion-06` and `task-01`, and returned fourteen dispositions: the two
  exclusions, then **twelve** for `task-01`. All twelve say `yielded` and each
  carries a *different* obligation — the model split one requirement across
  twelve dispositions instead of nesting twelve obligations inside one
  disposition's `more_obligations`. Only the first copy used that field; the
  other eleven left it empty. `_requirement_map` treats any two non-identical
  dispositions for one requirement as a self-contradiction and raises, ending
  the run. Three of the four batches had answered cleanly; eighteen
  requirements were decomposed and none survive.
- **Why this is not #298:** #298 is the same crash at the same line, from
  #265's Gate 1, but its cause is a *verbatim repeat* with `-dup` appended to
  every id — a degenerate generation. Its proposed fix, comparing dispositions
  for equality while ignoring ids, does not catch this: the copies here differ
  in every field, not only their ids. Nor is it #248 (a repeated obligation
  *inside* one disposition). What all three share is the abort site.
- **Why I didn't act:** the fault is in `requirement/`, the #181 decomposition
  umbrella's area, not #313's. The §4 fix-it-now exception needs both
  "unachievable Acceptance" *and* "inside the task's own area"; only the first
  holds.
- **Drafted filing — child of #181, labels `bug`, `track:checker`:**

  **Title:** One requirement split across many `yielded` dispositions aborts
  the whole review

  **Body:**

  Child of #181. A second, distinct cause of the crash #298 reports; #298's
  proposed fix does not cover it.

  From #313's Gate 1 (`dogfood-logs/313-gate1-run1/`):

  ```
  acceptance: model error: requirement 'task-01' was disposed more than once
  ```

  Batch 1 was asked about three requirements and returned fourteen
  dispositions — `exclusion-05`, `exclusion-06`, and `task-01` twelve times.
  Every `task-01` copy says `yielded`. Each carries a different obligation,
  with its own description, type and `source_quote`, and the twelve together
  are a reasonable decomposition of the Task paragraph — distinct, grounded in
  its text, nothing invented. The model expressed one answer twelve times
  instead of once with twelve obligations in `more_obligations`; only the first
  copy used that field at all.

  **Why the existing guards miss it.** `_batch_dispositions`
  (`obligations.py:1214-1244`) drops only an EXACT repeat (`previous == entry`).
  #298 proposes widening that to equality-ignoring-ids. Neither test fires here:
  the copies differ in every field. So they reach `_requirement_map`
  (`:1275`), which raises.

  That raise implements #217's ban on a self-contradictory disposition — "two
  different answers for one requirement". Twelve dispositions all agreeing on
  `yielded` are **one** answer, badly shaped. A contradiction would be
  `yielded` against `no_obligation`, or two copies disagreeing about the same
  obligation's type or text.

  **Consequence.** The whole review is abandoned, not the malformed part. Three
  of four batches answered cleanly and are discarded with the fourth. The
  response is recorded, so the failure is permanent for that input: run 2
  replayed it and died identically. Clearing it means finding and deleting the
  transcript by hand, which nothing in the output suggests. And a crashed run
  writes no ledger entry, so there is no run id for `--continue` and the next
  attempt cannot carry anything forward.

  This collides with the standing invariant that uncertainty is first-class. A
  requirement whose obligations arrived across several agreeing dispositions is
  at worst an indeterminate result about one requirement; it is not grounds for
  producing nothing.

  **Suggested direction.** When every disposition returned for one requirement
  agrees on its `disposition` kind, merge them rather than raise: union their
  obligations in returned order, `_unique` the ids as it already does for
  collisions, and record the merge on `UnusableAnswerLog` so it is visible
  rather than silent. Keep the raise for the case #217 actually names — copies
  whose `disposition` values differ, or which disagree about a shared
  obligation. Deliberately narrower than "drop any duplicate": the twelve
  obligations here are real work and dropping eleven of them would silently
  lose most of a requirement's decomposition, which is worse than the abort.

  Worth deciding alongside it, and shared with #298: whether one batch's
  `SchemaValidationError` should end the run at all, or be recorded against
  that batch's requirements while the rest of the review proceeds. Same
  argument #275 makes about one omitted recommendation aborting thirteen.

  **Acceptance**
  - A response returning one requirement's disposition several times, all
    agreeing on the disposition kind and each carrying different obligations,
    yields the union of those obligations and completes.
  - The merge is recorded on `UnusableAnswerLog`, not silent.
  - Copies whose `disposition` values differ still raise.
  - A test drives `decompose` through the path, not only the helper.

  Evidence: `dogfood-logs/313-gate1-run1/judgement.md` (batch-by-batch
  disposition ids and the twelve obligations), `dogfood-logs/313-gate1-run2/`
  for the deterministic replay.

  Related: #181, #217, #248, #275, #298.
- **Status:** FILED as #317 (2026-08-21), attached to #181, and taken as the
  task in flight ahead of #313 — the human's call at #313's Gate 1.



### [2026-08-29] #317's issue body proposes the wrong fix and must be rewritten before it can be closed

- **Kind:** filing
- **Found during:** #317, Gate 1 (runs `7cb6be48b0942761` and `0b7c947eb8c27f5c`,
  `dogfood-logs/317-gate1-run{4,5}/`), on the evidence in
  `docs/experiments/317-over-answering/findings.md`
- **Where:** GitHub issue #317
- **Severity:** blocker — the issue is the plan, and the plan is wrong
- **What's wrong:** #317's Acceptance asks for agreeing dispositions to be
  merged. `findings.md` §1 shows the fourteen dispositions in the recorded
  failure are not one requirement split twelve ways: entries 3-13 quote
  `constraint-01` … `constraint-12` verbatim, one per constraint, and the
  `requirement_id` enum collapsed eleven intended labels onto the one value it
  was allowed to write. Merging gives `task-01` sixteen obligations, eleven of
  which `_resolve_attributions` then scatters onto constraints another batch
  already derived — manufacturing eleven duplicate pairs to avoid an abort.
- **Why I didn't act:** rewriting the backlog is a change to the plan, and the
  human approves those.
- **Drafted fix:** replace #317's body with the text below, keeping its title's
  subject but restating it, its labels (`bug`, `track:checker`) and its parent
  (#181, the umbrella for decomposition defects). Close it when this lands.

  > **Title:** The decomposer answers for requirements it was only shown as
  > context, and the summary paragraph is where it happens
  >
  > Child of #181. Supersedes this issue's own original proposal, which was to
  > merge agreeing dispositions; `docs/experiments/317-over-answering/findings.md`
  > shows that repairs the wrong thing.
  >
  > **What the evidence says.** Over the 1,748 recorded transcripts: 8 of 35
  > decompose batches containing a `task-*` requirement return an obligation
  > quoting a requirement the call was not asked about, against 0 of 68 batches
  > without one (Fisher one-sided p = 0.0001). Five of the eight return the right
  > number of dispositions and misattribute silently; only three crash. The crash
  > `#298` and this issue both report is the loud minority of one defect.
  >
  > **Why the count is the wrong thing to constrain.** A response model with one
  > required field per requirement id accepts five of the eight recorded failures
  > unchanged and converts the other three from a crash into silent
  > misattribution. `DR-302` already priced fixed slots and rejected them; on this
  > stage the schema goes from 11 KB to 93 KB at batch size 8.
  >
  > **The change.** Three pieces, one re-record:
  >
  > 1. **One requirement per call**, with `source_quote` an enum of that
  >    requirement's own spans. An obligation about `constraint-03` becomes
  >    unrepresentable in a call about `task-01` — unsayable, not detected
  >    afterwards. Measured schema cost: +1,506 bytes, +14%, against 93 KB for
  >    the fixed-slot shape. `_locate_quotation` and `_resolve_attributions`
  >    retire. This makes #231's per-requirement request key structural.
  > 2. **The summary paragraph is accounted for last**, in a step of its own
  >    that divides it into spans of its own words and decides, per span,
  >    whether the obligations already derived require the same thing. That step
  >    returns no obligations; uncovered spans are handed to the ordinary
  >    per-requirement decomposer. Measured over 20 draws on two mandates, this
  >    shape never once marked a genuinely uncovered property as covered, and
  >    marked a covered property as uncovered in 4 of 20 — a duplicate
  >    obligation rather than a lost requirement.
  > 3. **The prompt contradictions** `findings.md` §6 names. Two disappear
  >    structurally under (1). The third does not: the shared preamble tells the
  >    model it is given material and then instructions, while `assemble` sends
  >    instructions first.
  >
  > The summary step needs `openai/gpt-5.4`; `gpt-5.4-mini` failed it in three
  > different ways across three prompts, at $0.011 per review for that call. So a
  > step gains the ability to name its own model.
  >
  > **Acceptance**
  > - A call accounting for a requirement other than the summary is asked about
  >   that one requirement and returns exactly one account of it.
  > - An obligation's quotation is drawn from the requirement its call was asked
  >   about; a quotation belonging to another requirement is unrepresentable.
  > - No call accounting for another requirement is asked about the summary.
  > - The summary's spans are substrings of the summary and each is decided
  >   exactly once; a span the derived obligations already require yields no
  >   obligation; a span they do not require yields one, quoting that span.
  > - A step naming its own model runs on it; a completed run says which model
  >   each step used.
  > - A test drives the whole path from mandate to obligations, not one step.
  > - Two recorded runs over the same input are byte-identical.
  >
  > **Deferred, deliberately:** the re-record. The test suite injects its own
  > `completion_fn` and reads no recorded transcript, `decompose` defaults to
  > record-on-cache-miss, and only `check` (which defaults to replay) and the
  > benchmark corpora need rebuilding. Benchmark figures do not span this change.
  >
  > Evidence: `docs/experiments/317-over-answering/findings.md` and the four
  > experiment arms beside it; `dogfood-logs/313-gate1-run{1,2}/` for the
  > original crash.
  >
  > Related: #181, #217, #231, #248, #275, #298, #306, `DR-302`.
- **Status:** **FILED** — #317's title and body replaced on 2026-08-29. Approved
  at #317's Gate 1.

### [2026-08-29] A continued run does not merely orphan an obligation — it inverts a replaced scope exclusion

- **Kind:** filing
- **Found during:** #317, Gate 1 (`dogfood-logs/317-gate1-run{4,5}/`)
- **Where:** `src/acceptance/requirement/` — the `--continue` carry path (#269's
  mechanism), already filed as #306
- **Severity:** should-fix
- **What's wrong:** #306 records that a continued run keeps an obligation whose
  source sentence was deleted, leaving it tracing to no text. This instance is
  worse. `current-task.md` was replaced wholesale, and run 4
  (`--continue 40c12c90018b3526`) produced, for `exclusion-04` — *"Combining
  obligations that state the same thing as one another"*, a **scope exclusion** —
  the obligation `combine-agreeing-accounts-2`: *"The review combines agreeing
  accounts of the same requirement into one account and carries on."* That
  requires the delivered change to do the excluded work. `completion-06`
  likewise kept the id `combined-agreeing-accounts-stop-review` from the
  replaced mandate while printing a description about summary spans.

  The fresh run over identical text (`0b7c947eb8c27f5c`, run 5) yields
  *"The change does not alter combining obligations that state the same thing as
  one another"* — correct. So the decomposer reads the new text correctly and
  the carry is what inverts it.
- **Why I didn't act:** #306 is the issue for this path and out of scope for
  #317; and `--continue` was the wrong flag here anyway, since #269's carry
  exists to hold an obligation stable across a **rewording**, not a replacement.
- **Drafted fix:** an `add_issue_comment` on **#306**:

  > A stronger instance from #317's Gate 1, where the carried obligation does not
  > merely orphan — it **inverts** the requirement.
  >
  > `current-task.md` was replaced wholesale between the runs. Run 4 continued
  > from the previous mandate's run; run 5 was fresh over identical text.
  >
  > | | `exclusion-04` text | derived obligation |
  > |---|---|---|
  > | run 4, `--continue` | Combining obligations that state the same thing as one another. | The review combines agreeing accounts of the same requirement into one account and carries on. |
  > | run 5, fresh | Combining obligations that state the same thing as one another. | The change does not alter combining obligations that state the same thing as one another. |
  >
  > Run 4's obligation requires the delivered change to do the work the mandate
  > **excludes**. `completion-06` in the same run kept the id
  > `combined-agreeing-accounts-stop-review` from the replaced mandate while
  > printing a description about summary spans, so the id no longer names what
  > the obligation says either.
  >
  > Suggested guard: a carried obligation whose requirement's text has been
  > replaced rather than reworded is dropped, and the requirement re-derived. The
  > ledger already records `derivation` and `revision_reason`, so the signal is
  > present.
  >
  > Logs: `dogfood-logs/317-gate1-run{4,5}/`.
- **Status:** **FILED** as a comment on #306 on 2026-08-29
  (`#306#issuecomment-5463979670`). Approved at #317's Gate 1.

### [2026-08-29] The shared preamble orphans every stage's transcripts at once, and #317 measured what that costs

- **Kind:** filing
- **Found during:** #317, Gate 2
- **Where:** `src/acceptance/request_blocks.py::SHARED_PREAMBLE`
- **Severity:** should-fix — a fact about sequencing, not a bug in the code
- **What's wrong:** CLAUDE.md says a change to common request-assembly moves
  every stage's key at the same time. #317 is the first change to make one, and
  the cost was measured rather than estimated. Reverting the preamble alone and
  re-running `tests/prompts` gave 21 passed / 28 errors; with the new preamble,
  15 passed / 6 failed / 28 errors. The 28 errors are #317's own prompt and
  schema edits orphaning the decomposition and linking corpora — unavoidable.
  The 6 are the disposition-prompt corpus and the corpus-mechanism tests,
  orphaned purely by the shared preamble, on stages #317 does not touch.
- **Why I didn't act:** the preamble change is required by #317's own mandate —
  the old sentence told the model material came before instructions, which
  `assemble` contradicts — and it is done. What is queued is recording the
  measurement where the next person planning a shared-prefix change will find it.
- **Drafted fix:** an `add_issue_comment` on **#265**, the prompt-cache work
  that owns `request_blocks.py`:

  > #317 made the first edit to `SHARED_PREAMBLE` and measured what a shared
  > request-assembly change costs, by reverting the preamble alone and
  > re-running `tests/prompts`:
  >
  > | preamble | tests/prompts |
  > |---|---|
  > | old text | 21 passed, 28 errors |
  > | new text | 15 passed, 6 failed, 28 errors |
  >
  > The 28 errors are #317's own decomposition and linking prompt edits. The 6
  > extra are the disposition corpus and the corpus-mechanism tests, on stages
  > #317 never touches — the shared-prefix cost, isolated.
  >
  > The committed corpus also grew from 7 transcripts to 25, because derivation
  > went from batches of eight to one call per requirement. A future shared
  > change re-records all 25, not 7.
- **Status:** **REHOMED, not filed, 2026-09-01.** Same problem as the 2026-08-20
  entry above: **#265 is closed**, so the drafted comment has no live home. The
  measurement is unaffected and still worth keeping — it is the only figure this
  repo has for what a shared request-assembly edit costs. Retargeted at #324,
  the live prompt-caching issue. Not posted; the human's triage disposition was
  to file only #256 and #262.

### [2026-08-29] Two decomposition-prompt quality assertions now fail and are held as strict xfails

- **Kind:** filing
- **Found during:** #317, Gate 2 (the re-recorded prompt corpus)
- **Where:** `tests/prompts/test_decomposition_prompt.py`
- **Severity:** should-fix — decomposer judgement, which #317's mandate excludes
- **What's wrong:** on the corpus recorded against the new prompts, two
  long-standing quality assertions fail:
  1. `constraint-02` ("The export escapes embedded commas in the customer
     name") yields its own behaviour obligation **and** a second one typed
     `test_demand` restating `completion-02`, which is what demands a test of
     it. `findings.md` §9 predicts exactly this: constraining `source_quote` to
     the answering requirement's spans makes an obligation about another
     requirement unsourceable but not unwritable, so misattribution degrades to
     duplication. This is that residue, observed.
  2. `exclusion-01` writes its `observable_behavior` as *"...the CSV export's
     supported-currency behavior is **unchanged**..."*. The prompt forbids
     "preserve", "keep", "maintain" and "unchanged" in that field by name. The
     `description` is correct, so this is the milder half of #219.
- **Why I didn't act:** *"Whether the obligations derived for a requirement are
  the right ones for it"* is a Scope exclusion of #317's mandate. Both are held
  visible as `xfail(strict=True)` naming the cause, the pattern CLAUDE.md
  records for #152, so each fails the moment it is fixed.
- **Drafted fix:** a new issue, child of **#181** (the decomposition-quality
  umbrella), labels `bug`, `track:checker`:

  > **Title:** One requirement per call leaves the paraphrase residue #317
  > documented, and it is now visible in the prompt corpus
  >
  > #317 constrained `source_quote` to the answering requirement's own spans, so
  > an obligation about a different requirement cannot be sourced from one. It
  > can still be *written*: the model paraphrases the other requirement while
  > quoting its own text. `findings.md` §9 says so explicitly and calls the
  > result duplication rather than misattribution — the milder failure, and the
  > linking stage's existing job.
  >
  > It is now observable rather than predicted. On the corpus recorded at #317,
  > `constraint-02` of `tests/prompts/test_decomposition_prompt.py`'s invoice
  > task yields two obligations: the behaviour, and a `test_demand` restating
  > `completion-02`. Linking did not merge them.
  >
  > Held by `xfail(strict=True)` on that parameter, so it fails when fixed.
  >
  > A second, unrelated slip in the same corpus: `exclusion-01`'s
  > `observable_behavior` says the supported-currency behaviour is "unchanged",
  > which the prompt forbids in that field by name. Also held as a strict xfail.
- **Status:** open — **verified still live at triage, 2026-09-01.** Both strict
  xfails are still in `tests/prompts/test_decomposition_prompt.py` and the suite
  still reports exactly 2 xfailed, so neither has been fixed underneath the
  queue.

  **2026-09-03: the conjunction entry below no longer folds into this one.** It
  was filed as instance 2 of the combined comment on #304, because what it shows
  is an unmerged obligation pair rather than a prompt-quality assertion. This
  entry's own subject — the two strict xfails — is still unfiled and still needs
  a home.

### [2026-08-29] The `decompose` command still does not pass its unusable-answer log to `decompose`

- **Kind:** defect
- **Found during:** #317, while wiring the summary step
- **Where:** `src/acceptance/cli.py::run_decompose`
- **Severity:** should-fix — Gate 1 loses diagnostics it already renders
- **What's wrong:** `run_decompose` builds an `UnusableAnswerLog`, passes it to
  `link_duplicate_obligations`, and renders it — but calls
  `decompose(parsed, client, prior=prior)` without it. So every unusable answer
  derivation records is dropped on the `decompose` path, and only linking's
  reach the reader. `run_check` passes it correctly, so the two commands report
  different things about the same stage. #317 adds more for it to drop: a
  quotation outside its requirement, and a summary partition that could not be
  used.
- **Why I didn't act:** it is a one-argument fix on a line #317 already touches,
  but it changes what Gate 1 prints, which is outside this issue's scope.
- **Drafted fix:** pass the log through —
  `derived = decompose(parsed, client, unusable, prior=prior)` — and add a test
  that a decomposition recording an unusable answer has it rendered by
  `acceptance decompose`. File as a child of **#181**, labels `bug`,
  `track:checker`.
- **Status:** **ALREADY FIXED — no action, 2026-09-01.** Verified at triage:
  `cli.py::run_decompose` now reads
  `decompose(parsed, client, unusable, prior=prior)`. Traced to `fd66a20`
  ("Account for one requirement per call, and the opening summary last", #318),
  so it was fixed by later work rather than by this entry.

  **One related thing is NOT fixed and is smaller than this entry claimed:**
  `run_classify` calls `decompose(parsed, client)` and builds no
  `UnusableAnswerLog` at all, so that command still reports nothing. Not filed —
  it is a different call site from the one this entry is about, and it was never
  drafted or approved.

### [2026-08-29] A polarity inversion in a `test_demand` obligation survives rewording — #262 gains a third instance and a control

- **Kind:** filing (comment on existing issue #262)
- **Found during:** #313, Gate 1 runs 3 and 4
- **Where:** `src/acceptance/requirement/obligations.py`
- **Severity:** should-fix
- **What's wrong:** two of seven "A test fails when X" completion expectations
  derived obligations reading "A test asserts that X" — the requirement's
  polarity dropped, so the obligation demands the behaviour the mandate forbids.
  The other five inverted correctly in the same run, so it is unstable rather
  than a misreading of the form. Rewording both and re-running reproduced both
  inversions, which is what separates this from the weak-wording cases #262's
  earlier instances were confounded with.
- **Why I didn't act:** `requirement/`, and "how the review derives criteria
  from the mandate" is a Scope exclusion of #313's own mandate. Rewording was
  tried, twice, and did not fix it.
- **Drafted fix:** post as a **comment on #262** (the family of a paraphrase that
  does not preserve entailment):

  > **A third instance — and the first with a rewording control.**
  >
  > #262's second instance (#266's Gate 1) was confounded: the source sentence
  > was genuinely badly worded, so an inserted negation could not be separated
  > from the wording. #313's Gate 1 removes that confound by rewording and
  > re-running.
  >
  > | requirement | run 3 text → obligation | run 4 text → obligation |
  > |---|---|---|
  > | `completion-02` | "A test fails when the step … **is given a test**" → "A test asserts that the step … **is given a test**" | "A test fails when the step … **can see any test**" → "A test asserts that the step … **can see any test**" |
  > | `completion-06` | "A test fails when a criterion whose text is unchanged **has its set produced again** …" → "A test asserts that a criterion whose text is unchanged **has its set produced again** …" | "A test fails when changing one criterion's text **causes another criterion's set to be produced again**" → obligation text unchanged from run 3, still uninverted |
  >
  > Both were among run 4's three revised requirements and so were re-derived,
  > not carried. `completion-03`, `-04` and `-05` share the identical form and
  > inverted correctly in both runs: 5 of 7 right, twice.
  >
  > This also survives #317, which constrained `source_quote` to the answering
  > requirement's own spans. Polarity is in the `description`, which that
  > constraint does not reach — so the schema fix that made misattribution
  > unrepresentable leaves entailment loss untouched, as expected.
  >
  > **A wording that avoids it.** Run 5 restated both requirements as "A test
  > asserts that Y" instead of "A test fails when X", so no inversion is asked
  > for. Both derived correctly first time. That is a workaround for whoever
  > writes the next task file, not a fix — `completion-03`, `-04`, `-05` and
  > `-07` still use the old form and still happen to come out right.
  >
  > Logs: `dogfood-logs/313-gate1-run{3,4,5}/`.
- **Status:** **FILED** as a comment on #262 on 2026-09-01, posted as drafted
  and approved at triage.

### [2026-08-29] The review pipeline calls into `benchmark/` for a model call that names no stage, and the test written to catch that misses it

- **Kind:** filing — **withdrawn, fixed in #313's branch instead** on the human's
  instruction at #313's Gate 1 ("if the new defect from 317 is an easy fix,
  let's just roll it in"). `align_obligations` gained a `stage` parameter and
  `requirement/carry.py:_STAGE` passes `"requirement carry alignment"`; the
  scan in `tests/test_stage_attribution.py` now follows imports out of
  `benchmark/`, and `tests/test_carry.py` drives the carry path itself. Both
  tests verified to fail with the fix reverted. Kept below as the record of
  what was found and why the existing test missed it.
- **Found during:** #313, Gate 1 run 4
- **Where:** `src/acceptance/requirement/carry.py:168` calling
  `src/acceptance/benchmark/alignment.py:77`
- **Severity:** should-fix
- **What's wrong:** a continued run whose requirement text moved emits a usage
  row headed `unknown`:

  ```
  unknown  openai/gpt-5.4-mini  1 (1 live / 0 replayed)  406  60  0.0%  $0.0006
  ```

  `carry.py` imports `align_obligations` from the benchmark harness to match
  reworded requirements against prior ones; that function calls
  `client.complete(messages, _Alignment)` with no `stage=`. `llm.py:46` states
  the rule being broken: *"A review-pipeline call site that leaves this in place
  is a defect, and `tests/test_stage_attribution.py` fails on one."* That test
  passes — 8 passed — so it does not reach the carry path. It also breaks #317's
  just-landed requirement that a completed run says which model each step used,
  and it crosses CLAUDE.md's layering: *"`benchmark/` is the measurement
  harness; it is not part of a review run."*
- **Why I didn't act:** outside #313's area, and #313's mandate excludes how the
  review derives criteria. Not a blocker for #313 — the misreported stage costs
  a sixth of a cent and changes no obligation.
- **Drafted fix:** a new issue, child of **#184** (the determinism and
  reproducibility umbrella, which owns `llm.py`), labels `bug`, `track:checker`.
  Alternative parent #181 if the layering half is judged the primary defect.

  > **Title:** A continued run's requirement-alignment call reports its stage as
  > `unknown`, and reaches into `benchmark/` to make it
  >
  > `requirement/carry.py:168` imports `align_obligations` from
  > `acceptance.benchmark.alignment` to match reworded requirements against
  > prior ones. `benchmark/alignment.py:77` calls `client.complete` with no
  > `stage=`, so the call is attributed to `unknown` — the bucket `llm.py:46`
  > documents as a defect for any review-pipeline call site.
  >
  > Observed at #313's Gate 1 run 4 (`dogfood-logs/313-gate1-run4/output.log`),
  > a `decompose --continue` in which three requirements were reworded. It
  > cannot appear on a first run, which is why it went unseen until now.
  >
  > Three defects in one:
  > 1. #317 requires a completed run to say which model each step used. This
  >    step says `unknown`.
  > 2. `tests/test_stage_attribution.py` passes with it present, so the test
  >    that exists to catch this does not cover the carry path. Widening it is
  >    the acceptance check.
  > 3. The review pipeline depends on the benchmark harness, against CLAUDE.md's
  >    statement that `benchmark/` is not part of a review run. The fix is
  >    either moving `align_obligations` into the pipeline or giving it a stage
  >    parameter its callers must supply.
- **Status:** **withdrawn — fixed in #313's branch, nothing to file.** The
  layering half stands unfixed: `requirement/carry.py` still imports from
  `benchmark/`. Moving `align_obligations` into the pipeline would touch
  `benchmark/scoring.py`, `benchmark/instability.py` and their tests, which was
  more than the instruction covered. The crossing is now pinned by a test, so it
  cannot spread silently.

### [2026-08-29] Splitting a conjunction yields an unmerged twin pair — the paraphrase residue #317 predicted, on a second mandate

- **Kind:** filing (adds evidence to the unfiled draft above, dated 2026-08-29,
  about the paraphrase residue now visible in the prompt corpus)
- **Found during:** #313, Gate 1 run 4
- **Where:** `src/acceptance/requirement/obligations.py`,
  `src/acceptance/requirement/linking.py`
- **Severity:** should-fix
- **What's wrong:** `constraint-10` — "A run continuing an earlier run reuses
  every set it is entitled to reuse." — yielded two obligations, the second of
  which is about `constraint-11`, a requirement its call never saw:

  | obligation | on requirement | text |
  |---|---|---|
  | `reuse-entitled-sets-on-continued-run` | `constraint-10` | A continuing run reuses every set it is entitled to reuse. |
  | `regenerate-only-nonreusable-sets` | `constraint-10` | A continuing run produces again only the sets it is not entitled to reuse. |
  | `continued-run-produces-only-uncached-sets` | `constraint-11` | A run continuing an earlier run produces again only the sets it is not entitled to reuse. |

  The last two say the same thing and linking merged neither; neither carries an
  "also serves" annotation. This is `findings.md` §9's prediction observed on a
  mandate other than the prompt corpus: constraining `source_quote` makes an
  obligation about another requirement unsourceable but not unwritable, so
  misattribution degrades to duplication. It is also a fresh instance of the open
  blocker about unmerged twin obligations starving each other of mapped tests.
- **Why I didn't act:** `requirement/`, excluded by #313's mandate. The split
  that produced it stays: run 3's single conjunction dropped half its
  requirement, and stating both halves is the more faithful mandate.
- **Drafted fix:** fold into the drafted issue above rather than filing
  separately — add this pair as its second observed instance, noting that it
  arises from an ordinary two-bullet split rather than from anything unusual in
  the prompt corpus, and that the two texts differ only by "A continuing run"
  against "A run continuing an earlier run".
- **Status:** **FILED 2026-09-03**, as instance 2 in a combined comment on #304,
  approved at #43's Gate 2. It went to #304 rather than to the strict-xfail entry
  it was drafted against, because what it demonstrates — an ordinary two-bullet
  split producing an unmerged pair — belongs with the other unmerged-obligation
  instances. The strict-xfail entry's own subject stays open and unfiled.

### [2026-08-29] Two obligation-type slips, one of which loses the `test_demand` distinction DR-232 exists to carry

- **Kind:** filing (comment on existing issue #181's umbrella, or a new child)
- **Found during:** #313, Gate 1 runs 3 and 4 (carried unchanged between them)
- **Where:** `src/acceptance/requirement/obligations.py`
- **Severity:** should-fix
- **What's wrong:** two obligations are typed wrongly in the same run.
  `exclusion-04` ("How the review gathers, judges or rates test evidence today")
  is typed `docs_config`; `exclusion-03`, the same shape and the adjacent bullet,
  is typed `compatibility`. And `completion-07` ("A test fails when recording
  ways of failing changes the review's completion conclusion or any criterion's
  rating") has the identical form to `completion-02` through `-06`, which are all
  typed `test_demand`, but is typed `regression` and described as a behaviour
  rather than as a demand for a test. That is exactly the loss
  `ObligationType.TEST_DEMAND`'s own docstring says the type was added to stop:
  *"derivation encoded the difference in the description or lost it — and it lost
  it, repeatedly and unstably."*
- **Third instance, on a second mandate, and it shows the slip has a
  consequence (#315, Gate 1 runs 1 and 2, 2026-08-29):** `completion-03` ("A
  test fails when a criterion with no plausible way of failing is stored so that
  it cannot be told apart from one the reference set is silent about") is typed
  `invariant`, where its five siblings of identical form, `completion-04`
  through `completion-08`, are all `test_demand`. Because it is not typed
  `test_demand`, DR-232 decision 3's guard — linking never asks about a pair
  where exactly one side is `test_demand` — does not fire, so the obligation
  merged into `constraint-02`'s. The merged obligation states the property and
  demands no test, so the requirement that a test exist is **gone from the
  obligation set**, not merely mislabelled. That is the loss DR-232 added the
  type to prevent, reached by bypassing the guard DR-232 built against it.
- **Why I didn't act:** excluded by #313's mandate, and no wording of mine fixes
  a type.
- **Drafted fix:** comment on **#181** with the three pairs above, and an
  acceptance criterion shaped as *"two requirements of the same form in one
  mandate receive the same obligation type"*. Type is not cosmetic for the
  defect-first work: #313's enumerator walks a checklist chosen by obligation
  type, so a mistyped obligation is walked against the wrong checklist. Add a
  second criterion from the third instance: *"a requirement asking for a test
  never merges into one that does not"*, since the merge guard is only as good
  as the type feeding it.
  Evidence: `dogfood-logs/313-gate1-run{3,4}/output.log` and
  `dogfood-logs/315-gate1-run{1,2}/output.log`.
- **Fourth and fifth instances, on a third mandate, both losing the demand
  (#314, Gate 1 runs 1–3, 2026-08-30, stable across all three):**
  `completion-06` ("A test fails when a verdict is reused although its test's
  source changed") is typed `functional` and described as a behaviour — "A
  verdict is reused only when the test's source is unchanged" — where
  `completion-03`, `-04`, `-05` and `-08`, all of identical form in the same
  mandate, are `test_demand`. `completion-07` ("A test fails when judging pairs
  changes the review's completion conclusion, any criterion's rating, or which
  tests it recommends") is not given an obligation of its own at all: it merges
  into `constraint-11`'s `functional` obligation, which states the property and
  demands no test. That is the third-instance consequence again — the merge
  guard did not fire because the type was wrong, so the requirement that a test
  exist is gone from the obligation set rather than mislabelled.
  The same mandate shows the guard working where the type is right:
  `completion-02` is given both a shared `functional` obligation and its own
  `test_demand` one. So the slip, not the merge rule, is what loses the demand.
  Evidence: `dogfood-logs/314-gate1-run{1,2,3}/output.log`.
- **Status:** **FILED** as a comment on #181 on 2026-08-30, carrying all five
  instances across the three mandates. Approved at #314's Gate 1.

### [2026-08-29] Decision: the defect taxonomy's per-obligation-type contents, and what a `test_demand` obligation's enumerator may look at

- **Kind:** decision
- **Found during:** #313, Gate 1 — this is the decision DR-312 assigns to this gate
- **Where:** the enumeration stage #313 builds
- **Severity:** blocker for #315 (the benchmark sub-issue), whose labels type
  against this vocabulary; not a blocker for #313's own implementation
- **What's wrong:** DR-312's resolved question 4 settles the taxonomy's *shape*
  — a per-obligation-type checklist walked in the enumerator's prompt, with a
  free-text `other` escape — and explicitly leaves the contents to this gate,
  ahead of any M-B5a.2 label being written.
- **Drafted fix:** a shared core walked for every obligation type, plus a short
  per-type list. Short on purpose: DR-312 names Procrustean fitting as a failure
  mode, and a long checklist walked for every obligation dilutes the prompt.

  Shared core, four entries: `qualifier_ignored` (behaviour implemented, a stated
  qualifier not honoured); `condition_inverted` (guard or comparison runs the
  wrong way); `scope_too_narrow` (holds for some covered inputs, not all);
  `not_wired` (the logic exists but nothing on the delivered path calls it —
  CLAUDE.md's own most-repeated finding).

  Per type, two each: `functional` → `wrong_output_shape`, `missing_case`;
  `boundary` → `boundary_wrong_side`, `boundary_unhandled`; `error_handling` →
  `error_swallowed`, `wrong_error_surfaced`; `invariant` →
  `established_not_maintained`, `unenforced_on_one_path`; `regression` →
  `prior_behavior_altered`, `prior_behavior_removed`; `compatibility` →
  `old_input_rejected`, `stored_form_unreadable`; `explanation_observability` →
  `explanation_absent`, `explanation_states_wrong_cause`; `docs_config` →
  `documented_not_implemented`, `default_disagrees_with_docs`.

  Two types get no checklist. `human_review` exists because a machine cannot
  settle the question, so a reasoned empty set is the expected result. And
  `test_demand` raises a conflict I cannot resolve alone: DR-312 decision 2 says
  the enumerator never sees the tests, which is the mitigation for #252, but a
  `test_demand` obligation is *about* a test, so enumerating a defect for one
  requires looking at the thing the design forbids. This is not hypothetical —
  #313's own mandate produced six `test_demand` obligations. Three ways out:
  exclude `test_demand` obligations from enumeration entirely; enumerate them
  with the reasoned-empty-set outcome as the only permitted result; or narrow
  test-blindness to mean "the tests mapped to this obligation" rather than all
  tests. **I recommend the first** — it keeps decision 2 absolute and costs
  nothing #313 claims — but it is a change to the design's reach and is the
  human's call.

  **Alternative rejected:** one flat vocabulary across all obligation types.
  Simpler to score, and it removes the mistyping risk in the entry above.
  Rejected because DR-312 decision 4 settled on per-type, and the checklist's
  value is recall — a flat twenty-item list walked for every obligation is the
  dilution the DR warns about.
- **Status:** **resolved as recommended**, on the human's "go ahead with your
  plan" at #313's Gate 1. Written up as `docs/DR-313-defect-taxonomy.md`,
  including the `test_demand` exclusion and the consequence it leaves for #314
  and #316: an absent defect set has to be distinct from an empty one. No issue
  filed — a resolved decision belongs in a Decision Record.


### [2026-08-30] Decision: what counts as a *proved absent* path under one-hop machinery

- **Kind:** decision
- **Found during:** #314, Gate 1
- **Where:** the prefilter #314 must build, over `src/acceptance/evidence/discovery.py`'s
  existing helpers
- **Severity:** should-fix
- **What's wrong:** #314's rule is *include unless a static path is provably
  absent*, and DR-312's resolved question 2 forbids building name resolution or
  transitive edges inside #314. Those two together leave no stated rule for what
  a *proof* of absence actually is. `discovery.py` intersects a test's called
  names, referenced names and imported module stems with the changed symbols and
  module stems. That reports a positive match; the absence of a match is not a
  proof, because a test can reach code through a fixture, a helper or an
  attribute lookup that none of those three sets sees. Left unstated, the
  prefilter either excludes nothing at all — which is defensible but makes the
  recorded-exclusion acceptance item unexerciseable on real input — or excludes
  on the absence of a positive signal, which is unsound and is exactly the
  wrong-exclusion failure DR-312 says silently un-covers a defect.
- **Why I didn't act:** it is a design decision about the failure asymmetry
  DR-312 reasons about, not a detail inside #314's own area, and picking it
  quietly is what *Surface open decisions* forbids.
- **Drafted fix:** **Recommended** — keep the prefilter sound and expect it to
  exclude almost nothing. Exclude a pair only on a rule that cannot be wrong at
  one hop: the way of failing implicates regions in files that are not the
  test's own file, the test's module has no import statement naming any of those
  files' module stems, and the test's source references none of the names
  defined in those regions. Record every exclusion with both ids and the reason,
  and exercise the acceptance item on a constructed fixture rather than on
  incidental real input. This matches DR-312's stated expectation that
  tractability rests on batching and the measured cost figure, not on the
  prefilter.
  **Rejected** — exclude wherever `discovery.py`'s positive signal is absent for
  the defect's files. It would exclude a great deal and cut cost sharply, but it
  converts a recall signal into a proof of absence, which is unsound in exactly
  the direction that re-creates #250 and #287, where a recommendation prescribes
  a test that already exists.
- **Also considered and dropped:** an embedding-distance gate, as DR-259 built
  for obligation pairs. Dropped on two grounds. DR-259's own held-out check
  found **no threshold that separated cleanly** — a genuine merge sat at 0.2257,
  outside the 0.094–0.115 band, and raising the default to clear it admitted 9
  of 10 spurious merges — and DR-259 chose its 0.10 knowing it errs toward
  filtering real pairs out, because in *that* stage that is the safe direction.
  Here the asymmetry is reversed: a wrongly excluded pair silently un-covers a
  defect. Second, cosine distance between a defect description and a test's
  source measures topical similarity, not reachability, so it misses the same
  fixture-and-helper paths one-hop name matching misses. Left as a possible
  ordering or batching aid, where a wrong guess costs nothing because every pair
  is still judged.
- **Status:** **resolved as recommended**, on the human's "All approved" at
  #314's Gate 1, 2026-08-30. Build the sound near-empty rule; exercise the
  recorded-exclusion acceptance item on a constructed fixture. No issue filed —
  a resolved decision belongs in a Decision Record, and this one folds into
  #314's own.

### [2026-08-30] The static pair judgement is a bridge to defect injection, and nothing said so

- **Kind:** filing (comment on existing issue #171)
- **Found during:** #314, Gate 1 — raised by the human in conversation
- **Where:** DR-312's decision 3, and #314's stage
- **Severity:** nice-to-have
- **What's wrong:** DR-312 and #314 both assume that the static per-pair
  prediction is eventually superseded by M8.4's defect injection, and neither
  writes it down. Injection answers #314's question by construction — apply the
  defect, run the suite, see what fails — at the `defect-killed` tier rather
  than `static`. It is also **cheaper in the shape that matters**: one injection
  plus one suite run gives a verdict for every test at once, so injection is
  O(defects) runs where the static stage is O(defects × tests) judgements. The
  static stage cannot be defended on cost against a runnable suite and should
  not be built as though it could.
- **Why I didn't act:** it changes nothing in #314's code; it is the reason to
  keep that code modest.
- **Drafted fix:** comment on #171 recording the comparison, the three jobs the
  static tier keeps — a no-test-failed result is ambiguous between blind tests
  and an inert edit; not every defect becomes a small mutation; execution is
  optional and probe-gated per §8.3 and #170 — and the consequence accepted for
  #314, that its prefilter takes the cheap sound rule because a filter due for
  retirement should not be expensive to calibrate.
- **Status:** **FILED** as a comment on #171 on 2026-08-30. Approved at #314's
  Gate 1.


### [2026-08-30] Measure whether a cheap prefilter can cut the pair set before the judge sees it

- **Kind:** filing
- **Found during:** #314, after Gate 2
- **Where:** `src/acceptance/defects/reachability.py`, and the cost figures in
  `dogfood-logs/314-gate2-run1/output.log`
- **Severity:** should-fix
- **What's wrong:** #314's pair stage judged **12,450 pairs and recorded 127
  kills — a 1.0% kill rate** — costing **$3.51 of that run's $4.25**, of which
  **$2.46 was output tokens**. The pairs are a full cross product of every
  enumerated defect against every discovered test, so most of them pair a test
  with a defect belonging to an unrelated criterion. #314's prefilter is sound
  by design and therefore excludes almost nothing, which was the right call for
  that issue but leaves the cost untouched. Neither caching nor batching can
  help: caching discounts input only, and the call count is floored by the
  judgements-per-request limit. **A prefilter is the only lever that reaches
  output**, because removing a pair removes its verdict.
- **Why I didn't act:** out of #314's scope — that issue's prefilter design is
  settled, and its mandate excludes building reachability.
- **Drafted fix:** an issue, child of #186 (the benchmark umbrella) or attached
  to #316 (the cutover), titled *"Prefilter the pair set: measure a free
  locality signal and embedding distance against 12,450 recorded verdicts"*.
  Body: measure four candidate filters offline against the recorded verdicts —
  (1) a free baseline, whether the test's discovery signal touches the defect's
  own file; (2) defect description against test source; (3) implicated code
  region against test source, code to code; (4) the union of those. Score each
  by *how many of the 127 kills it excludes at a threshold excluding X% of
  pairs*; a filter that loses a kill at any useful threshold is rejected,
  because a wrong exclusion re-creates #250 and #287, a recommendation
  prescribing a test that already exists. Acceptance: the free baseline is
  reported first and every embedding filter is reported against it; no filter is
  adopted without a hold-out against #315's archetype labels; and the write-up
  states plainly that the verdicts are the judge's own answers rather than
  ground truth.
  Data is already extracted to `docs/experiments/pair-prefilter/verdicts.json.gz`;
  the full review is archived outside the repo at
  `~/acceptance-worktrees/_archived-reviews/314-gate2-run1-review.json`.
  The human's standing instruction, 2026-08-30: run several filters and reject a
  pair only when **all** of them reject it, and do not weigh embedding cost —
  it is negligible next to a model call.
- **Status:** **OVERTAKEN — closed, no action, 2026-09-01.** The experiment was
  approved, run, and written up three times over:
  `docs/experiments/pair-prefilter/` (the embedding union, 22.0% of pairs
  excluded with no recorded kill lost, in-sample),
  `docs/experiments/coverage-prefilter/` (coverage reachability, 61.3% excluded
  at 84.0% kill recall — not shippable as a silent prefilter), and
  `docs/experiments/prefilter-committee/` (three voters, and the finding that
  the zero-loss property does **not** survive transfer between corpora).
  `docs/experiments/README.md` indexes the last two as parked on M8.4.

  The drafted issue is therefore moot. The one piece still owed — a hold-out
  against #315's archetype labels — is carried in `session-state/171.md` rather
  than here.


### [2026-08-30] Ask for a pair's reason only where the test would fail
- **Kind:** filing
- **Found during:** #314, the pair-mapping-in-shadow issue — post-Gate-2 cost measurement
- **Where:** `src/acceptance/defects/pair_mapping.py` (`_SYSTEM_PROMPT`, `_Judged`, `_ask`)
- **Severity:** should-fix
- **What's wrong:** the pair stage asks for a short reason on every judged pair.
  It spent 546,143 output tokens ($2.46 of a $4.25 review) at #314's Gate 2, and
  a reason costs 18.5 output tokens where it is written. On surviving pairs that
  reason is persisted and **never rendered** — `report.py::_pair_block` shows
  reasons only for *unjudged* pairs — so on 12,323 of #314's 12,450 pairs the
  stage is paying for text no reader ever sees.
- **Why I didn't act:** it revises a constraint #314's own mandate states and a
  delivered test pins, so it is a superseding issue rather than an edit in place,
  and filing needs your approval.
- **Drafted fix / issue body:**

  > **Title:** Ask for a pair's reason only where the test would fail
  >
  > Supersedes the response-shape half of #314 (pair mapping in shadow). Design:
  > `docs/DR-314-pair-response-shape.md` and the 2026-08-30 section of
  > `docs/experiments/pair-response-shape/README.md`.
  >
  > #314 chose a response carrying pair, verdict and a short reason, and DR-314
  > recorded that the output-token multiple, not the recall, was the figure to
  > watch as the pair count grew. On a real review it grew: 546,143 output tokens
  > and $3.51 of a $4.25 run. Measured across eight response shapes on #315's
  > human-reviewed labels, nine draws each for the four still in contention, a
  > union of per-disposition entries — a surviving pair returning the pair and the
  > verdict, a killing pair returning those plus a reason — beats the shipped
  > shape on every recall figure and costs 18% less.
  >
  > **Deliverable**
  > - The per-pair response becomes a union of two entry shapes, discriminated by
  >   the verdict itself rather than by which keys are present, so an entry that
  >   carried a reason where the test survives fails validation rather than being
  >   quietly accepted.
  > - `_ask` reads both shapes; `PairVerdict.reason` arrives empty on surviving
  >   pairs, which its existing default already permits.
  > - Reasons on killing pairs are kept. They are the verdicts that create a
  >   coverage claim, and a claim with no traceable basis is what this tool exists
  >   to refuse.
  >
  > **Acceptance**
  > - The response schema as sent permits no reason on a surviving pair, asserted
  >   off the schema rather than off the model class — replacing
  >   `test_the_answer_about_a_pair_carries_only_the_pair_the_verdict_and_a_reason`,
  >   which pins the shape this issue changes.
  > - A killing pair without a reason is an unusable answer, not a verdict.
  > - A pair the judge answers about neither way is still recorded as unjudged,
  >   naming the defect, the test and the cause.
  > - Carry, reuse and re-judging are untouched, asserted by the existing tests.
  > - Two recorded runs are byte-identical, and the review's verdict is unmoved.
  >
  > **Parent:** #312 (defect-first evidence). **Blocked by:** #314 merging.
- **Status:** **resolved — folded into #314 rather than filed.** The human's call:
  "I see this as part of 314. It's just optimization." So no superseding issue;
  #314's mandate and the test pinning the old shape are amended in place, and
  `dogfood-logs/314-gate2-run1/judgement.md` gets a note that its run predates
  the change.

### [2026-08-30] Should a judged pair carry a reason at all?
- **Kind:** decision
- **Found during:** #314, the pair-mapping-in-shadow issue — post-Gate-2 cost measurement
- **Where:** `src/acceptance/report.py::_pair_block`, `src/acceptance/review_state.py::PairVerdict`
- **Severity:** should-fix
- **What's wrong:** `PairVerdict.reason` is persisted and never rendered. That
  makes a third option live that I had discounted: drop the reason on *every*
  pair, not just surviving ones. Measured, that shape has the best stability of
  any arm tried (recall spread 0.0312 over nine draws against the shipped
  0.0312 at a higher mean) and saves $1.05 of the pair stage's $2.46 — more than
  twice the union shape's $0.44.
- **Why I didn't act:** it decides what evidence the tool keeps about its own
  judgements, which is a design question, not a cost one.
- **Drafted fix:** **I recommend keeping the reason on killing pairs and dropping
  it on surviving ones** — the union shape in the filing above. A killing verdict
  is what turns into a coverage claim, and #312's whole thesis is that a claim
  needs a traceable basis; a surviving verdict claims nothing. The 12,323
  recorded survives reasons are also the low-information half — 65.9% of them say
  either "does not assert on it" or "does not exercise it".
  **Alternative rejected:** drop the reason everywhere and take the $1.05. It
  makes every verdict unauditable, and it would have made this experiment
  impossible — `docs/experiments/pair-prefilter/survives-reasons.tsv`, the corpus
  the relation enum was derived from, exists only because reasons were recorded.
- **Status:** **resolved as recommended.** The human chose the union shape —
  reason kept on killing pairs, absent on surviving ones, $0.44 of the pair
  stage's $2.46 — over dropping it everywhere for $1.05. Belongs in a Decision
  Record once implemented, as an amendment to `docs/DR-314-pair-response-shape.md`.

### [2026-08-30] Five obligations restating one carry rule were left unmerged
- **Kind:** filing — a comment on #304, which is the existing issue for this
- **Found during:** #314, measuring defect redundancy in the Gate 2 review state
- **Where:** the obligation linking stage; evidence in
  `~/acceptance-worktrees/_archived-reviews/314-gate2-run1-review.json`
- **Severity:** should-fix
- **What's wrong:** #314's own run produced five obligations that are
  contrapositives and restatements of one carry rule —
  `verdict-reuse-when-way-and-test-source-unchanged`,
  `reproduce-verdict-when-way-of-failing-or-test-source-changes`,
  `reuse-entitled-verdicts-on-continuation`,
  `reproduce-only-nonreusable-verdicts-on-continuation`, and
  `reuse-verdict-only-when-test-source-unchanged`. None were merged. They then
  enumerated **seven defects sharing one identical kill vector**, the largest
  redundant cluster in the review.
- **Why I didn't act:** #304 already covers twin obligations left unmerged, so
  this is new evidence for an existing issue, not a new issue. Posting a comment
  that asserts a new finding needs review first.
- **Drafted comment:**

  > New evidence from #314's Gate 2 run, and it is a different shape from the
  > twin Constraint/Completion pairs this issue was filed about.
  >
  > Five obligations there state one carry rule from four directions —
  > "reuse exactly when both unchanged", "produce again when either changed",
  > "a continuing run reuses every verdict it is entitled to", "a continuing run
  > produces again only what it is not entitled to reuse", plus a weaker
  > restatement. The first two are logical contrapositives of each other, as are
  > the next two. None were merged.
  >
  > The downstream cost here is measurable and larger than a duplicated rating:
  > those five obligations enumerated **seven defects that share one identical
  > kill vector**, the largest redundant cluster in a 75-defect set. At 166
  > candidate tests that is roughly 1,000 pair judgements spent re-answering one
  > question. Method and figures are in #321.
  >
  > This differs from the twin case in that the duplication is *semantic* rather
  > than structural — no id collision, no numeric suffix, nothing for the
  > suffix-based signal in this issue's acceptance to catch. A contrapositive is
  > the same rule; whether the linker should merge one is a real question, since
  > "reuse when X" and "re-judge when not X" are arguably worth testing
  > separately even when they are logically one rule.
- **Status:** **FILED 2026-09-03**, as instance 4 in a combined comment on #304,
  approved at #43's Gate 2. It is the instance with no id collision at all, which
  is the argument that a suffix-based signal is necessary but not sufficient.

  Earlier note, kept: **verified still live at triage,
  2026-09-01:** #304 is open, and the evidence file is still at
  `~/acceptance-worktrees/_archived-reviews/314-gate2-run1-review.json`. The
  human's triage disposition was to file only the #256 and #262 comments, so
  this stays drafted. It has gained relevance rather than lost it — it is now
  the live form of the twin-starvation entry above, whose own numbers came from
  the retired mapping stage.

### [2026-08-31] Nothing caches, in any stage, because every call sends a unique response schema
- **Kind:** filing
- **Found during:** #316, Gate 2
- **Where:** `src/acceptance/defects/pair_mapping.py::_allowed`, and the same
  pattern in `defects/enumeration.py`, `requirement/obligations.py`,
  `requirement/linking.py`, `coverage/recommendations.py`
- **Severity:** should-fix
- **What's wrong:** #316's Gate 2 run reported **0.0% cached prompt tokens on
  every stage**, over 1,012 calls and $6.87. The pair stage alone sent 3,871,404
  prompt tokens — $2.90 at $0.75/M, most of which should be discountable.

  **The message prefix is not the problem, and I verified that.** Messages 0 and
  1 of a pair call are the shared preamble and the `## Defects` block, run about
  1,544 tokens — clear of OpenAI's 1,024-token minimum — and take **6-7 distinct
  values across all 1,762 recorded pair calls**. The block move that landed in
  #314 (`8921b91`) did what it was meant to.

  **What varies is the response schema.** I measured 1,762 distinct schemas
  across 1,762 pair calls. Removing the `test_id` enum collapses that to **7**;
  removing `defect_id` alone leaves 617. Every stage constrains at least one id
  field to that call's own ids — enumeration pins `obligation_id` to one
  criterion, pair judgement pins `test_id` to one test — which is why all seven
  stages read 0.0% rather than just one.

  I believe the schema is part of the provider's cached prefix. I have not
  confirmed that from OpenAI's side. The in-repo evidence is #302, which removed
  a per-batch `test_id` enum from the retired mapping stage after measuring 461
  of 464 calls caching nothing over a 1,729-token eligible prefix.

  **A correction to an earlier draft of this entry:** it cited #314's Gate 2
  0.0% figure as evidence. That run's head predates the defect-block move, which
  I verified with `git merge-base --is-ancestor`. The mechanism named was right;
  the evidence was stale. The figures above are post-move.
- **Why I didn't act:** **removing the constraint may cost recall, and this repo
  has been surprised here before.** `test_id` sits at the top of the pair
  response, and today its enum holds exactly one value, so the model cannot get
  it wrong. Unconstrained, it must echo a long pytest node id exactly; a
  paraphrase loses that whole call's 24-40 judgements at once. The
  response-shape pilot already found that shortening the *defect* ids cut output
  25% and lost a third of the labelled kills, returning nothing on 4 of 13
  cases. DR-173, on mapping instability, exists to forbid settling this by
  argument.
- **Drafted fix:** file as a sub-issue of #184 (determinism and reproducibility).

  > **Title:** Every stage sends a unique response schema, and nothing caches
  >
  > **Body:** #316's Gate 2 run reported 0.0% cached prompt tokens on all seven
  > stages, 1,012 calls, $6.87. The pair stage sent 3.87M prompt tokens.
  >
  > The shared message prefix is fine: messages[:2] of a pair call is ~1,544
  > tokens, clears OpenAI's 1,024 floor, and takes 6-7 distinct values across
  > 1,762 calls. What varies is the response schema — 1,762 distinct across
  > 1,762 calls, collapsing to 7 with the `test_id` enum removed. Every stage
  > constrains at least one id to per-call values, which is why every stage is
  > affected.
  >
  > **First task is the pilot arm, not the change.**
  > `docs/experiments/pair-response-shape/pilot.py` scores candidate response
  > shapes against #315's human-reviewed kill labels with request content held
  > identical across arms. Add an arm that drops `test_id` from the response
  > entirely — a batch holds exactly one test, so the caller already knows which
  > it is, and removing the field is strictly safer than leaving it
  > unconstrained: there is nothing left to get wrong, and it saves output too.
  > Draw nine seeds; the pilot's own notes record that three gave a wrong answer
  > where nine gave the right one.
  >
  > Only if recall holds, apply the same reasoning stage by stage. Each change
  > moves that stage's request key and re-records its transcripts.
  >
  > Labels: `track:checker`. Parent: #184.
- **Status:** **FILED as #324**, sub-issue of #184, on 2026-08-31. Approved at
  #316's Gate 2.

### [2026-08-31] Defects are enumerated for criteria that are owed no test, and nothing can ever use them
- **Kind:** defect
- **Found during:** #316, Gate 2
- **Where:** `src/acceptance/pipeline.py`, the `enumerate_defects` call
- **Severity:** nice-to-have
- **What's wrong:** `enumerate_defects` is given every obligation, including the
  ones `required_evidence` says no test is owed for (#266). Their defects reach
  nothing: `derive_support` runs over `needs_tests` only, and `recommend_tests`
  filters on the same predicate. So each such criterion costs one enumeration
  call per run and produces records nothing reads.

  It is one call per criterion, so the waste scales with how many scope
  exclusions and code-only criteria a mandate has — #316's own task file has
  three.
- **Why I didn't act:** #316's task file excludes "recording the ways a
  criterion could fail" from scope, and narrowing what the enumerator is given
  changes its requests and orphans its transcripts. Both make it the wrong
  change to slip into this issue.
- **Drafted fix:** pass `needs_tests` rather than `obligations` to
  `enumerate_defects`, and move the call below the `needs_tests` split. File as a
  sub-issue of #181 (decomposition) or #183; #183 is the better home since the
  stage is evidence-side. Note in the issue that it re-records the enumeration
  corpus.
- **Status:** **FILED as #327**, sub-issue of #183, on 2026-08-31. Approved at
  #316's Gate 2.

### [2026-08-31] Eleven ground-truth labels use a class the tool can no longer produce
- **Kind:** decision
- **Found during:** #316, Gate 2
- **Where:** `tests/fixtures/archetypes/{03,04,05,06,08-unrequested-change-test-support}/labels.json`,
  `tests/fixtures/rating-regression/167-gate2-run{1,2}/labels.json`
- **Severity:** should-fix
- **What's wrong:** #316 stopped producing `nominally_supported`, on the human's
  ruling that it is not worth a third answer from the judge and that defect
  injection could not identify it anyway. Eleven ground-truth entries still carry
  it. No test in the suite scores them, so they are inert today — but the moment
  the benchmark runs over those archetypes, `evidence_agreement` reports a
  disagreement that is the vocabulary's, not the judge's.

  **The labels are correct as written.** Archetype #4's `daily-rate` really is a
  test that looks like it covers the rule and does not discriminate — that is
  the human's own definition of the class. So this is not a label that is wrong;
  it is a label naming something the tool has stopped being able to say.
- **Why I didn't act:** changing a ground-truth label to match what the tool can
  produce is the one thing the working agreement names as never mine to do
  alone, and it is worse here than usual because the labels are right.
- **Drafted fix:** three options, and I recommend the second.
  1. Relabel the eleven to `unsupported`. Cheapest; loses a real distinction the
     corpus recorded, and bakes a tool limitation into the ground truth.
  2. **Keep the labels and score `nominally_supported` and `unsupported` as
     agreeing.** The scorer already aligns free text; a two-member equivalence
     class is a smaller change than eleven edits, keeps the human judgement
     intact, and makes the collapse visible in one place instead of eleven.
  3. Leave both alone and accept the disagreement as a standing cost. Rejected:
     a metric that is wrong for a known reason still gets read as a metric.
- **Status:** **FILED as #326**, sub-issue of #186, on 2026-08-31, carrying the
  three options and the recommendation. Approved at #316's Gate 2; the choice
  between the options is still the human's.

### [2026-08-31] The enumerator will not enumerate for a `test_demand` criterion, so its rating is unreachable
- **Kind:** defect
- **Found during:** #316, Gate 2
- **Where:** `src/acceptance/defects/taxonomy.py::enumerable`
- **Severity:** should-fix
- **What's wrong:** #316's Gate 2 rated `recommended-test-names-failing-way`
  `indeterminate` with no mapped test, because no way of failing was enumerated
  for it. The criterion is typed `test_demand` and `enumerable` declines that
  type, so the enumeration stage skips it.

  That was harmless while the pair verdicts were advisory. Since #316 the
  enumeration IS the denominator, so a criterion the enumerator skips can now
  never be rated at all — it is `indeterminate` on every run, whatever its tests
  do. `indeterminate` reaches the verdict as an escalation candidate, so such a
  criterion also stops any review containing it coming back clean.
- **Why I didn't act:** #316's task file excludes recording the ways a criterion
  could fail, and changing which criteria the enumerator is given moves its
  requests and orphans its transcripts.
- **Drafted fix:** decide whether a `test_demand` criterion should be enumerated
  for, or should be held out of the derivation the way `required_evidence`
  already holds criteria out of the evidence stages (#266) — the second is
  probably right, since the demand for a test is not itself a behaviour a change
  can break. File as a sub-issue of #183 (evidence judgement).
- **Status:** **FILED as #325**, sub-issue of #183, on 2026-08-31. Approved at
  #316's Gate 2.

### [2026-09-01] One test per pair call costs about 11 points of recall against putting a case's tests in one call
- **Kind:** filing
- **Found during:** #324, measuring the pilot arm the issue asks for
- **Where:** `src/acceptance/defects/pair_mapping.py::_batches`
- **Severity:** should-fix
- **What's wrong:** the pair-response-shape pilot gained two arms that batch the
  way the shipped stage batches — one test per call — so that #324's candidate
  had a like-for-like control. Both land at 0.8785 and 0.8889 mean recall over
  nine draws, against 0.9688 for the case-batched `union` arm that ships the same
  response schema. Both fall below the pilot's bar on 9 draws of 9, where `union`
  falls below on 1.

  The pilot can attribute the gap without a further call. Five of its thirteen
  cases hold exactly one test, so on those a per-test arm and `union` send the
  same tests and differ only in the instruction's wording — and there they score
  **identically, 1.0000 against 1.0000, over 45 edge-draws**. The whole drop sits
  in the eight multi-test cases: 0.9630 for `union` against 0.8560 for
  `per-test`, over 243 edge-draws. The instruction rewrite costs nothing;
  splitting one call into several costs the recall.
- **Why I didn't act:** it is not what #324 asked for, it is a change to a
  deliberate design choice, and the evidence is too thin to act on — 27 labelled
  edges over 8 constructed cases holding 2–3 tests each, where a real review
  holds 496 candidate tests. Case-level batching does not scale to a real review
  anyway, so the actionable question is a different one.
- **Drafted fix:** file as a sub-issue of #183, the evidence-judgement umbrella,
  titled *"One test per pair call may be costing recall, and the batching
  rationale never priced that"*. Body: the figures above; the note that
  `_batches`'s own docstring gives the reason for one test per request — a batch
  spanning several tests offers a schema in which every test x every defect is
  expressible, so the prompt asks for fewer answers than the schema invites and
  the extras are dropped on the way back, the silent filter DR-164 forbids — and
  that this reasoning priced the choice in **requests**, not in recall. Acceptance:
  a measurement of recall against `DEFAULT_PAIR_BATCH_SIZE` and against grouping
  more than one test per call, on a corpus with more tests per case than the
  archetypes have, with the DR-164 over-invitation cost measured rather than
  assumed. Not a proposal to switch to case batching.
- **Status:** **PARTLY OVERTAKEN, 2026-09-01.** The human waived the split into
  separate issues, so grouping tests shipped in PR #328 as `_batches` building
  rectangles, `DEFAULT_TESTS_PER_BATCH = 4`. What is left of this item is the
  half that was never measured and is the reason 4 is not a tuned number: **at a
  fixed judgement budget, how tests trade against defects.** The pilot compared
  1 test per call against 2-3, on calls carrying at most 15 judgements, where
  production carries 40. File the remainder under #183, the evidence-judgement
  umbrella, as a measurement of rectangle shape rather than of batching in
  general — one test x 40 defects, four x ten, ten x four — on a corpus with more
  tests per case than the archetypes have, with the DR-164 over-invitation cost
  on ragged batches measured rather than assumed.

### [2026-09-01] #324's caching acceptance cannot be met by the pilot, and the run should say so on the issue
- **Kind:** filing
- **Found during:** #324, measuring the pilot arm the issue asks for
- **Where:** `docs/experiments/pair-response-shape/pilot.py`
- **Severity:** nice-to-have
- **What's wrong:** #324 has two acceptance items. The first — the pilot reports
  recall for the no-`test_id` arm against #315's labels on nine seeds, beside a
  control — is met, and the arm passes: better on 4 draws of 9, worse on 3, equal
  on 2, mean 0.8889 against the control's 0.8785, narrower spread, and a higher
  kills-per-defect floor (0.763 against 0.711), so DR-173's failure mode is
  absent. The second — a run reporting a non-zero cached share on the pair stage
  — **cannot be met by this script at all**, and the issue does not say so.

  The pilot now records `cached_tokens` per arm, and both new arms read 0.0%.
  That is not evidence about the schema: the per-call prompt on the archetype
  fixtures is **725 tokens** for the candidate and **775** for the control,
  against OpenAI's **1,024-token minimum** for any caching. Nothing on this
  corpus could cache whatever the schema did.

  One caching-adjacent fact IS established, and directly rather than by
  inference: the two arms send byte-identical request content and the candidate
  sends **6.5% fewer prompt tokens**, which is the response schema being billed
  as prompt. #324 asserts that as a belief ("I have not confirmed that from
  OpenAI's side"); this measures it.
- **Why I didn't act:** writing to the backlog needs human review first.
- **Drafted fix:** an `add_issue_comment` on #324 carrying: the recall table for
  `per-test` and `no-test-id`; the head-to-head; the 6.5% prompt-token result and
  what it confirms; and the statement that the second acceptance item needs a
  real review run because the fixture prompts are under the caching floor. It
  should also say that the recall precondition is satisfied, so the change is
  clear to ship on those grounds, and point at the separate batching finding
  queued above as the reason the absolute recall figures are low.

  **Amended the same day, and it changes the recommendation.** Two further arms
  test the human's proposal: keep `test_id` in the response and simply stop
  enumerating it, leaving the judge to write the node id and `scan` to catch a
  wrong one. Nine draws each. The judge writes real ids — 100% exact under
  one-test batching with nothing lost, and 95.65–100% under multi-test batching,
  where the only id ever written that had not been offered was
  `test_cart.py::test_checkout_default-unchanged`, a mangling of a real one,
  costing 3 pair judgements on 1 draw of 9. Under multi-test batching a free id
  costs no recall: 0.9653 against the enumerated `union` arm's 0.9688, same
  median, same spread, same 1-of-9 sub-bar count. Under one-test batching it
  costs 7.6 points (0.8021 against 0.8785) with zero bad ids, which is DR-173's
  failure mode and is unexplained.

  So the comment should recommend **a free-text `test_id` under multi-test
  batching**, not removing the field: it is the only measured shape that gets a
  cacheable schema without foreclosing the larger batches the finding above
  points to, and the only one that does not cost recall against its own control.
- **Status:** **CHANGED SHAPE, and now urgent, 2026-09-01.** The recommendation
  shipped in PR #328, whose body carries the figures this comment was going to
  carry, so the comment itself is redundant. **What replaced it is a mistake I
  made:** the PR body said "Closes #324", so merging closed #324 with its
  **second acceptance item unmet** — "if it ships: a run reports a non-zero
  cached share on the pair stage, and the figure is recorded". No run has
  measured that, and none can until someone spends about $7 on
  `acceptance check --mode record`; every prompt in the pilot is under the
  provider's 1,024-token floor. Closing it that way loses the only record that
  the change is unverified where it counts.

  Two ways to fix it, and I recommend the first: **reopen #324** with a comment
  saying the recall half is done and the caching half is not, so the issue keeps
  the acceptance item that is still owed. The alternative is to leave it closed
  and file a successor under #184, the determinism umbrella, titled something
  like "Measure the pair stage's cached share after #328" — cleaner history, but
  it splits one acceptance across two issues for no reason other than tidiness.
  Either way this needs doing before the caching claim gets treated as settled.

### [2026-09-01] `main` is red: the coverage-prefilter experiment landed with three lint errors
- **Kind:** defect
- **Found during:** #324, running the repo lint before reporting
- **Where:** `docs/experiments/coverage-prefilter/score.py:57` and `:73`
- **Severity:** blocker
- **What's wrong:** `4a149a5`, the current tip of `main`, fails CI. I verified it
  two ways: `.venv/bin/ruff check .` with the pinned ruff 0.16.2 reports three
  errors in that file, and `ci.yml` runs exactly `ruff check .`; and
  `gh run list --branch main` reports `conclusion: failure` for that commit,
  where the two before it succeeded. The errors are FURB188 (a slice that should
  be `str.removeprefix`), S110 (`try`/`except`/`pass`) and BLE001 (a bare
  `except Exception`), the last two on the same three lines.

  The file arrived from another session — `4a149a5`'s own message says the
  experiment was untracked and committed as written — so it was never linted.
- **Why I didn't act:** it is not this task's area, another session owns that
  experiment, and the S110/BLE001 pair is a judgement about what that code should
  do when an AST parse fails rather than a mechanical fix. Fixing it under
  someone else's feet is how #261's queue edits got reverted.
- **Drafted fix:** three lines. `rel = f.removeprefix(root)` for FURB188; for the
  other two, narrow `except Exception` to `except SyntaxError` — the block parses
  Python source with `ast.parse`, so that is the failure it is actually guarding
  against, and `_test_ids` in the pair-response-shape pilot already catches
  exactly that — leaving `pass` legitimate and both warnings gone. If the owning
  session wants the broad catch kept, a `# noqa: S110, BLE001` with a reason is
  the alternative. Either way it needs pushing to `main` promptly, since every
  branch that merges inherits a red baseline.
- **Status:** **FIXED in the working tree, 2026-09-01**, at the human's request,
  along with a second untracked experiment directory
  (`docs/experiments/prefilter-committee/`) that had the same problem and was
  never linted either. `ruff check .` and `ruff format --check .` are both clean
  over the whole repo. Narrowed `except Exception` to
  `(OSError, SyntaxError, UnicodeDecodeError)` rather than adding a `noqa`,
  since `ast.parse` and `read_text` are what the block guards. **Still unpushed**
  — `main` stays red until it is.

### [2026-09-01] The committed task-file corpus grows by two tests per dogfood run, forever
- **Kind:** decision
- **Found during:** #324, tracing why a local run collected ten fewer tests than CI
- **Where:** `tests/requirement/test_task_file.py::test_parses_every_committed_task_file`
  and `tests/requirement/test_region_coverage.py::test_the_repositorys_own_task_files_are_fully_covered`
- **Severity:** nice-to-have
- **What's wrong:** both tests are parametrised over `dogfood-logs/*/current-task.md`,
  so every dogfood run permanently adds two tests. The corpus is at 169 files and
  **338 tests, 20.7% of the suite's 1,635**, and it grows with process history
  rather than with the software.

  Runtime is not the problem: I timed the two at **2.8 seconds** of a 343-second
  suite. Three other things are. The marginal file buys almost nothing — both
  tests only assert that the markdown parser handled the file, and file 170
  exercises the same shapes as file 169. The suite's *size* becomes a function of
  which process artifacts are committed, which is what made the ten-test gap
  above take a worktree and a diff to explain. And a fifth of the suite being one
  parse corpus distorts any reading of test counts as coverage.
- **Why I didn't act:** it is a judgement about what the regression corpus is
  for, not a defect, and #258 deliberately moved these tests onto this corpus.
- **Drafted fix:** keep both tests and stop the corpus growing automatically.
  Two ways, and I recommend the second: (1) pin an explicit list of files, added
  to deliberately when a run exercises a markdown shape not already covered;
  (2) filter `committed_task_files` to structurally distinct files — group by a
  normalised signature of the parsed structure (which sections, nesting depth,
  wrapped bullets, nested blocks) and keep the first file in each group, with a
  small named allowlist for files kept as named regressions such as #216's.
  (2) is self-limiting without anyone having to remember to prune, and it keeps
  the property the corpus is actually for, which is shape coverage rather than
  file count. Either way the count stops moving with process history.
- **Status:** **RESOLVED as option (2) and implemented, 2026-09-01**, on the
  human's triage disposition.

  **The cut is far larger than "keep the first of each group" sounds, and the
  number is the finding.** 169 files hold **five** distinct shapes, so the two
  parametrised tests go from **338 cases to 10**. 97 files are the same shape as
  each other and 65 more differ only by containing inline code; the remaining
  seven are the two #190/#195 variants that carry tables and bespoke headings.
  The repo's task-file convention is what makes them uniform, and it is why the
  163rd copy was re-running assertions rather than covering anything.

  **The signature is built from markdown-it, not from `parse_task_file`.** These
  are tests *of* `requirement/task_file.py`, so deriving the case list from that
  parser would let a parser regression shrink its own test set. markdown-it sits
  a level below — `task_file.py` reads its tree and so does this, neither reads
  the other — which is the same reach `test_region_coverage.py::_has_nested_blocks`
  already makes. A first attempt used hand-rolled regexes and was abandoned: it
  has to enumerate constructs in advance and therefore misses the one nobody
  thought of, which is exactly the failure the region-coverage test exists to
  catch. It also found only four shapes, having missed inline code entirely.

  Three new tests pin the behaviour, and the second is the one that matters: a
  filter that simply returned the first file would pass the deduplication test
  and destroy the corpus, so `test_a_file_bringing_a_new_construct_is_kept`
  supplies the other direction. `ALWAYS_KEEP` is tested too, though it is empty
  today — an untested escape hatch would be found broken by whoever first needs
  it.

  Two existing tests had to change because their fixtures wrote **identical**
  text to two files and now collapse to one. Both were given structurally
  distinct fixtures so they keep testing what they are named for, and
  `test_each_committed_file_yields_exactly_one_case` lost its assertion that the
  corpus equals the glob — that equality is precisely what this change removes,
  and re-asserting it would forbid the filter. It now asserts the corpus is a
  duplicate-free subset of the glob.

  Suite: **1311 passed, 2 xfailed**; ruff check and format clean.

### [2026-09-02] An obligation whose description opens with a demonstrative that has no antecedent
- **Kind:** filing — a new issue, child of #181 (the decomposition umbrella)
- **Found during:** #43, Gate 1, run 1 (`dogfood-logs/43-gate1-run1/`)
- **Where:** the decomposition stage, `src/acceptance/requirement/obligations.py`
- **Severity:** should-fix
- **What's wrong:** the decomposer emitted the obligation
  `ordinary-result-not-failure-2` with the description "Treat this as an ordinary
  result rather than a failure." Nothing inside the obligation says what "this"
  is. Every downstream stage reads the obligation rather than the requirement it
  came from, so an obligation that does not say what it is about cannot be
  mapped, cannot have plausible ways of failing enumerated for it, and cannot be
  rated — and none of those stages will report that they could not; they will
  just answer badly.

  This is **not** #304 (obligations whose ids collide and are left unmerged). I
  first recorded it as an instance of #304, on the grounds that
  `ordinary-result-not-failure` and `ordinary-result-not-failure-2` were
  duplicates left unmerged. That claim is not supportable: with the referent
  missing, a reader cannot decide whether the two obligations say the same thing.
  The relationship runs the other way — a dangling description makes duplicate
  detection undecidable, so this defect sits underneath #304 rather than beside
  it.
- **Prior instances, verified in the committed logs:** three more, on two other
  tasks, all with the same shape and all silent.

  | log | obligation id | description |
  |---|---|---|
  | `251-gate1-run{1,2,4}` | `unchanged-criterion-no-model-call` | "Such a criterion costs no evidence-judgement model call." |
  | `261-gate1-run1` | `partition-test-not-fixed-by-lint-suppression` | "That test is not made to pass by suppressing the lint rule that flagged it." |
  | `261-gate1-run2` | `partition-test-is-not-ignored` | "That test is narrowed to the specific exception rather than annotated to be ignored." |

  Two variants, and the second is worse. In #251 and #261 the **source requirement
  text already opened with the demonstrative**, and the decomposer copied it
  through unresolved. In #43 the source sentence carried its own antecedent —
  "Evidence with no completed run behind it stays at the static tier, and that is
  an ordinary result rather than a failure" — and the decomposer **stripped it**
  while splitting the sentence, creating a dangling reference the input did not
  have.

  In all four cases the generated **id** names the referent correctly
  (`unchanged-criterion-…`, `partition-test-…`, `ordinary-result-…`), which is
  evidence that the model resolved the reference and simply did not write it into
  the description.
- **Why I didn't act:** fixing the decomposition prompt is out of scope for #43,
  which is the sandbox runner, and it would invalidate that stage's recorded
  transcripts.
- **Drafted issue:**

  > **Title:** An obligation description that refers outside itself is emitted with no diagnostic
  >
  > Child of #181.
  >
  > ## The defect
  >
  > `dogfood-logs/43-gate1-run1/output.log` contains the obligation
  > `ordinary-result-not-failure-2`, whose whole description is:
  >
  > > Treat this as an ordinary result rather than a failure.
  >
  > Nothing in the obligation says what "this" is. The requirement it came from,
  > `task-03`, reads "Evidence with no completed run behind it stays at the static
  > tier, and that is an ordinary result rather than a failure" — so the
  > antecedent existed in the input and was dropped when the sentence was split.
  >
  > ## Why it matters more than a wording blemish
  >
  > The obligation, not the requirement, is what every later stage is given.
  > Mapping asks which tests bear on it. Enumeration asks how a change could fail
  > it. The rating, the recommended tests and the report all quote it. An
  > obligation whose subject is unknown gets answered anyway, at whatever the
  > model guesses, and nothing marks the answer as resting on a guess. The
  > project's own rule is that uncertainty is first-class (§9.3); this is
  > uncertainty that never reaches the surface.
  >
  > It also makes duplicate detection undecidable, which is the connection to
  > #304. In this run the decomposer generated the name `ordinary-result-not-
  > failure` twice and suffixed the second to disambiguate, then merged nothing.
  > Whether that pair *is* a duplicate cannot be determined by reading it,
  > because one member does not say what it is about. So this should be fixed
  > before #304, not as part of it.
  >
  > ## It is not one run
  >
  > Three earlier instances are in the committed logs, on two unrelated tasks:
  >
  > | log | obligation id | description |
  > |---|---|---|
  > | `dogfood-logs/251-gate1-run{1,2,4}` | `unchanged-criterion-no-model-call` | "Such a criterion costs no evidence-judgement model call." |
  > | `dogfood-logs/261-gate1-run1` | `partition-test-not-fixed-by-lint-suppression` | "That test is not made to pass by suppressing the lint rule that flagged it." |
  > | `dogfood-logs/261-gate1-run2` | `partition-test-is-not-ignored` | "That test is narrowed to the specific exception rather than annotated to be ignored." |
  >
  > Two variants. In #251 and #261 the source requirement text itself began with
  > the demonstrative and was copied through. In #43 the source carried the
  > antecedent and the decomposer removed it. The second is the worse failure:
  > information the tool held was destroyed.
  >
  > In every case the generated id names the referent correctly — `unchanged-
  > criterion-…`, `partition-test-…`, `ordinary-result-…`. The model resolved the
  > reference well enough to name the obligation and then did not put it in the
  > description. That suggests the fix is a constraint on the description rather
  > than a comprehension problem.
  >
  > ## Acceptance
  >
  > - An obligation description states its own subject. A description whose
  >   subject is only recoverable from the requirement text, a sibling obligation,
  >   or the obligation's own id, is either resolved at decomposition or reported.
  > - No run emits such a description silently. If the decomposer cannot resolve
  >   the reference, that is an open question or an unusable answer, not a
  >   confident obligation.
  > - The four instances above are all resolved the same way as each other.
  >
  > Related: #304 (ids colliding and left unmerged — undecidable while this
  > stands), #181 (umbrella).
- **Status:** **filed 2026-09-02 as #330**, approved at #43's Gate 1 and attached
  as a sub-issue of #181, the decomposition umbrella. Closed here.

### [2026-09-02] Twenty pairs went unjudged, all against one test, and the next run judged them fine
- **Kind:** filing — a new issue, child of #183 (the evidence-judgement umbrella)
- **Found during:** #43, Gate 2, run 1 (`dogfood-logs/43-gate2-run1/`)
- **Where:** the defect-to-test pair judgement stage
- **Severity:** should-fix
- **What's wrong:** run 1 reported 20 pairs as "offered to the judge and not
  answered; no verdict was produced". Every one of the 20 named the **same
  test** — `test_a_test_that_does_not_exist_is_not_started_rather_than_dropped`
  — paired against 20 different enumerated defects spanning 9 different
  criteria. One test drawing no verdict across 20 independent pairs is a
  property of the tool, not of the code under review.

  Runs 2 and 3 over nearly the same input reported **zero** unjudged pairs, with
  that test still in the candidate set. So it is intermittent rather than
  deterministic, which is the harder kind to notice: a single clean run does not
  show it, and the rating it silently weakens looks ordinary.
- **Why I didn't act:** the pair-judgement stage is out of scope for #43, which
  is the sandbox runner, and changing it would invalidate that stage's recorded
  transcripts.
- **Drafted issue:**

  > **Title:** Every unjudged pair in a run named one test, and a rerun judged them all
  >
  > Child of #183.
  >
  > ## What happened
  >
  > `dogfood-logs/43-gate2-run1/output.log` ends with 20 entries under "Pairs
  > left unjudged (a criterion's rating cannot account for these)". All 20 are
  > `[unanswered]`, all 20 name the same test:
  >
  > ```
  > tests/test_execution_sandbox.py::test_a_test_that_does_not_exist_is_not_started_rather_than_dropped
  > ```
  >
  > The defects paired against it span nine criteria — `clean-timeout-stop`,
  > `conclusions-unchanged-on-incomplete-run`,
  > `distinguish-tried-from-never-started`,
  > `do-not-decide-test-selection-or-runnability`,
  > `network-access-blocked-for-tests`, `no-code-alteration-for-observation`,
  > `no-launch-credentials-visible`, `noncompleted-outcome-carries-reason` and
  > `observe-test-behavior`. Nothing about the criteria is common; the test is.
  >
  > ## Why it is not a property of the input
  >
  > Runs 2 (`dogfood-logs/43-gate2-run2/`) and 3
  > (`dogfood-logs/43-gate2-run3/`) over nearly the same change reported zero
  > unjudged pairs. That test is still present in both — it is renamed in
  > neither and deleted in neither. The same input shape produced the failure
  > once and not twice.
  >
  > ## Why it matters
  >
  > An unjudged pair is a defect the criterion's rating cannot account for. In
  > run 1 that silently weakened nine criteria at once. The report does say so,
  > which is the tool working — but the failure is invisible in the ordinary
  > case, because a run that judges everything looks the same as a run that had
  > nothing to miss.
  >
  > It is also the harder kind of intermittency to chase: a single rerun clears
  > it, so the natural response is to rerun and move on, and the tool's own
  > guidance to check the mapping before believing a clean verdict does not
  > cover this stage.
  >
  > ## Acceptance
  >
  > - A run that leaves pairs unanswered says what it observed about the cause —
  >   a truncated response, a schema mismatch, a batch that exceeded a limit —
  >   rather than only that no verdict was produced.
  > - Whatever makes one test's pairs fail as a group is identified. Twenty
  >   pairs sharing a test and nothing else points at how the request is
  >   assembled, not at the pairs themselves.
  > - Two runs over the same input agree on which pairs are unjudged, or the
  >   disagreement is reported.
  >
  > Related: #183 (umbrella), DR-164 (`docs/DR-164-mapping-stage-request-partitioning.md`,
  > the record on partitioning a stage's requests), #184 (the determinism and
  > reproducibility umbrella) if the cause turns out to be a determinism control
  > rather than the judgement itself.
- **Status:** **filed 2026-09-03 as #331**, approved at #43's Gate 2 and attached
  as a sub-issue of #183, the evidence-judgement umbrella. Closed here.


### [2026-09-17] A schema-constrained call to an Anthropic model comes back unusable
- **Kind:** filing
- **Found during:** #45, the third measurement arm (a Claude model building the injected edits)
- **Where:** `src/acceptance/llm.py:908` (`_persist_live_call`), with
  `src/acceptance/mutation/descriptor.py::_Descriptor` as the response model
- **Severity:** should-fix
- **What's wrong:** Running one stage on `anthropic/claude-sonnet-5` aborts the
  run. The whole answer arrives as a JSON string inside the first field, so
  validation fails with seven errors at once: `code_currently_does` holds the
  entire object as text and every other field is missing. The same request shape
  on `openai/gpt-5.4` and `openai/gpt-5.4-mini` validates. The harness asks
  LiteLLM for `response_format={"type": "json_schema", ..., "strict": True}`,
  which for Anthropic becomes tool use; something in that translation is not
  producing the object the schema describes. Cause not yet identified — it could
  be the nesting of the schema, LiteLLM's Anthropic path, or the `strict` flag
  being unsupported there.
- **Why I didn't act:** out of scope for #45, and it is provider plumbing rather
  than the mutation stage. It also blocks a measurement #45 wanted, so it needs
  its own task rather than a patch inside this one.
- **Drafted fix:** file as a sub-issue of #184 (the determinism and
  reproducibility umbrella), titled *A schema-constrained call to an Anthropic
  model returns its answer as text*. Body: the failure above with the traceback;
  that M0.4 requires the harness to support swapping providers so their cost and
  judgement can be compared, which this prevents; and an Acceptance check of one
  recorded stage answered by an Anthropic model, validating against the same
  response model an OpenAI model already satisfies, with a test that fails if the
  reply is accepted as free text.
- **Status:** **filed 2026-09-18 as #339**, approved by the human and attached
  as a sub-issue of #184, the determinism and reproducibility umbrella. Closed here.


### [2026-09-19] WITHDRAWN — "the test suite is four times slower" was one bad measurement
- **Kind:** decision
- **Found during:** #340, Gate 2 run 1 (`dogfood-logs/340-gate2-run1/`)
- **Where:** `src/acceptance/mutation/settings.py::decide_execution`, and every
  test that constructs a plain `ExecutionSettings()`
- **Severity:** should-fix
- **What's wrong:** **Nothing, on the evidence. I withdraw the claim.**

  I reported the full suite at 1858s against 448s before #340 and attributed it
  to `ExecutionSettings.route_pairs` defaulting to on, which makes
  `decide_execution` return `run=True` where it used to decline. The mechanism is
  real — those tests do copy the project and run candidate tests against an
  injected edit — but the measurement was not.

  | run | code | wall clock |
  |---|---|---|
  | before #340 | `route_pairs` absent | 448s |
  | after #340 | `route_pairs` on | **1858s** |
  | after #340, later the same day | `route_pairs` on, unchanged | **465s** |

  Same code, same default, four times apart. So the 1858s figure measures this
  machine on that occasion, not the change. I drew a causal conclusion from one
  observation with no control, which is the thing this project exists to catch
  other people doing.

  **It is probably the same underlying variance as the intermittent set-aside
  failures** recorded in the entry above: this machine sometimes runs this
  workload very differently, and both findings are downstream of that. Whatever
  that is, it is the thing worth chasing, not the suite time.
- **Why I didn't act:** the fix touches test files across the repo, which is
  outside #340's area, and the right shape depends on whether the default itself
  should change — which is the decision below.
- **Drafted fix:** two options, and I recommend the first.

  1. **Leave the default on and make the tests explicit.** Tests that are not
     about execution pass `ExecutionSettings(route_pairs=False)`, or a shared
     fixture supplies it. The product default stays the one we want in a real
     review, and the slowdown disappears from CI. Cost: an edit in every test file
     that builds `ExecutionSettings()`, and a standing trap — a new test written
     the obvious way is slow again, with nothing to warn the author.
  2. **Default `route_pairs` off and switch it on in the CLI.** CI stays fast with
     no test edits, but the default a library caller gets stops matching the
     default a reviewer gets, and `benchmark/coverage.py::classify_case` would
     need the same switch or the benchmark would silently measure the unrouted
     path. That last point is why I did not pick it: the CLI and the benchmark
     have drifted onto different behaviour before, which is why a test pins that
     they share `run_review`.

  Rejected: raising the sandbox's time budget, which hides the cost rather than
  removing it.

  **None of that is called for now.** Keep the entry only as the record of the
  retraction, and of the two options in case a controlled measurement later shows
  a real cost. Measure it properly first: the same commit, both settings,
  several runs each.
- **Status:** withdrawn — kept for the retraction, not for action

### [2026-09-20] A set-aside candidate test records no evidence of why it failed
- **Kind:** filing
- **Found during:** #340, Gate 2 run 1, while investigating 75 set-aside tests
- **Where:** `src/acceptance/execution/sandbox.py::_run_in_workspace` (stdout and
  stderr to `DEVNULL`) and `src/acceptance/mutation/baseline.py::_read`
- **Severity:** should-fix
- **What's wrong:** Two places throw away the only evidence that could explain a
  candidate test the review sets aside.

  1. `_run_in_workspace` spawns pytest with `stdout=subprocess.DEVNULL` and
     `stderr=subprocess.DEVNULL`. The assertion text, the traceback and the
     `short test summary info` are gone.
  2. The plugin *does* record an exception class per failure —
     `TestOutcome.error_type`, read from pytest's crash line — and `_read` drops
     it when it builds a `SetAsideTest`, which carries only `test_id`, `kind` and
     `reason`.

  So a failing candidate test reaches the report as *"the test failed against the
  code as delivered"* and nothing else, for every failure, with no way to tell
  them apart afterwards. **I verified this by having to monkeypatch
  `_spawn_and_wait` to learn anything at all**; on #340's Gate 2 that sentence was
  all 71 tests had between them.

  This is not a cosmetic gap. A set-aside test takes no part in any conclusion,
  so it silently shrinks what execution can observe — on #340's Gate 2, 76 of 232
  candidate tests.
- **Why I didn't act:** the human asked for causes, not fixes, and this sits in
  `execution/`, outside #340's area.
- **Drafted fix:** carry `error_type` onto `SetAsideTest` and render it, and keep
  the failing tests' output rather than discarding it — the `short test summary
  info` block at minimum, bounded so a large run cannot flood review state.
  Whether the full text belongs in review state or in a run artefact is the open
  part. File as a sub-issue of #184, the determinism and reproducibility
  umbrella, since it is about the execution harness rather than a review stage.
- **Status:** open

### [2026-09-20] Candidate tests are set aside nondeterministically under load
- **Kind:** filing
- **Found during:** #340, Gate 2 run 1
- **Where:** `src/acceptance/mutation/baseline.py::establish_baseline`, and the
  per-test budget in `src/acceptance/execution/netblock.py`
- **Severity:** should-fix
- **What's wrong:** The same commit, the same candidate set and the same code
  path produce very different baselines from run to run. Measured at `4ad8290`
  over 232 candidate tests:

  | run | path | set aside |
  |---|---|---|
  | the Gate 2 review itself | `acceptance check` | 76 (1 timed out, 75 failed) |
  | `establish_baseline` direct | real path | 76 (1 timed out, 75 failed) |
  | `establish_baseline` with output captured | real path | 5 |
  | again | real path | 5 |
  | `run_tests` alone | no baseline | 0 |
  | raw pytest, sandbox invocation, no budget | — | 0 |

  Every one of the 75 passes when run alone, in pairs, in batches of 30, and in
  the full set of 232. The budget is wall-clock: the whole run gets 300s and each
  test 30s, and a test that runs the review's own execution tier takes seconds
  unloaded and can exceed 30s when the machine is busy. #340 made that far more
  likely by turning the tier on by default, so roughly 50 of this repository's
  candidate tests now spawn nested pytest runs.

  **I could not confirm the mechanism** and am not asserting one. A per-test
  timeout is reported as `timed_out`, not `failed`, and `TestTimedOut` derives
  from `BaseException` precisely so a broad `except Exception` cannot swallow it —
  so the obvious explanation is ruled out. What the 75 failures actually were
  cannot be recovered, because of the entry above.
- **Why I didn't act:** the cause is unknown, and the entry above is the
  prerequisite for finding it.
- **Drafted fix:** none yet — this needs the evidence the entry above would
  preserve. File as a sub-issue of #184, the determinism and reproducibility
  umbrella, blocked on it. Worth stating in the body that a baseline that varies
  run to run makes every execution-tier figure non-comparable between runs, which
  is a determinism problem and not only a flakiness one.
- **Status:** open

### [2026-09-21] A requirement saying what a check asks is decomposed as a claim that the answer is always yes, and the refusal sentence is dropped
- **Kind:** filing
- **Found during:** #335, Gate 1, runs 1 and 2
- **Where:** `src/acceptance/requirement/obligations.py` (decomposition)
- **Severity:** should-fix
- **What's wrong:** The input (run 2, `task-03`) is *"Only an edit that does
  change behaviour reaches the second question, which asks whether the changed
  behaviour matches the defect's defective behaviour. An edit whose changed
  behaviour does not match is refused."* It yields
  `changed-behaviour-matches-defect-behaviour`: *"The changed behaviour matches
  the defect's defective behaviour."* That is a claim about every edit, which no
  implementation can satisfy; the requirement was that the software *asks* and
  *refuses* on a no. The third sentence, the refusal, produces no obligation at
  all. Run 1 phrased it as a question and got the same obligation, so rewording
  did not change it.
- **Why I didn't act:** decomposition is outside #335; belongs under #181, the
  decomposition umbrella.
- **Drafted fix:** file as a sub-issue of #181:

  > **A requirement describing a check is decomposed as the check always passing**
  >
  > A requirement stating that the software asks a question and refuses on a
  > negative answer is decomposed into an obligation asserting the answer is
  > positive, and the refusal is lost. Observed at #335's Gate 1
  > (`dogfood-logs/335-gate1-run2/`, `task-03` →
  > `changed-behaviour-matches-defect-behaviour`), stable across a rewording
  > (`335-gate1-run1`, `task-04` → `defective-behaviour-match`), and again in
  > runs 3 and 4 after the sentence was restated a third time. Run 3 shows the
  > same shape a second way: *"An edit that fails either half is refused,
  > including one that repairs a defect the code already had"* yielded
  > `repairs-existing-defect`, *"The change includes an edit that repairs a
  > defect the code already had."*
  >
  > Related, not the same: #342 (a prohibition keeps its verb and loses its
  > negation) and #343 (a condition dropped from the second of two conjuncts).
  > All three lose the operator — negation, condition, interrogative — and keep
  > the content.
  >
  > **Acceptance.** The `task-03` input above decomposes to obligations a correct
  > implementation satisfies — the check asks, and refuses a non-matching edit —
  > and a regression case pins it.
- **Status:** **filed 2026-09-21 as #352**, sub-issue of #181, on the human's
  approval.

### [2026-09-21] A plain Constraints prohibition yields an open question instead of an obligation
- **Kind:** filing
- **Found during:** #335, Gate 1, run 1 (carried unchanged into run 2)
- **Where:** `src/acceptance/requirement/obligations.py` (decomposition)
- **Severity:** should-fix
- **What's wrong:** The constraint *"Neither question is shown the tests, or what
  the tests did under the edit."* produced no obligation and the open question
  `constraint-01-open-1`: *"What specific check or behavior should be preserved
  or changed regarding whether the two questions are shown the tests, or what the
  tests did under the edit?"* The constraint answers it, and "the two questions"
  is defined in the Task section above it. The human ruled it a wrong question at
  the gate and chose to continue with the missing obligation carried by hand.
- **Why I didn't act:** decomposition is outside #335.
- **Drafted fix:** file as a sub-issue of #181, the decomposition umbrella:

  > **A prohibition in Constraints is turned into an open question the
  > prohibition itself answers**
  >
  > Observed at #335's Gate 1 (`dogfood-logs/335-gate1-run1/`, `constraint-01`).
  > The constraint is a complete prohibition; the decomposer derived no
  > obligation and asked what should be "preserved or changed". Its referent,
  > "the two questions", is defined in the Task section, so this may be #178
  > (open questions about terms another section defines); it may instead be a
  > prohibition-handling failure related to #342. The run does not separate the
  > two. Carried unchanged by `--continue` into run 2, so reproduced once only.
  >
  > **Acceptance.** The constraint above yields an obligation that a verifier
  > shown neither the tests nor their results satisfies, and no open question;
  > a regression case pins it.
- **Status:** **filed 2026-09-21 as #353**, sub-issue of #181, on the human's
  approval.

### [2026-09-21] A suite test compares whole pytest summary lines, so a stray warning fails it
- **Kind:** defect
- **Found during:** setting up the #348 and #335 worktrees
- **Where:** `tests/test_suite_shape_without_root_task_file.py:172`
- **Severity:** should-fix
- **What's wrong:** `test_the_affected_tests_have_the_same_outcome_with_and_without_it`
  runs pytest twice as subprocesses, with and without the root task file, and
  asserts the two summary lines are equal as strings. Any warning emitted in one
  subprocess and not the other fails it regardless of what the product did.
  Observed running the full suite concurrently in two worktrees: the assertion
  failed as `'62 passed' == '62 passed, 1 warning'`. Re-run alone in the same
  worktree the file passes, 3 passed in 32s, so the cause is concurrent load and
  not the change under review. The other worktree's suite was green at the same
  revision.
- **Why I didn't act:** it is nobody's current task, and the fix needs a decision
  about which parts of the summary are load-bearing rather than a quick edit.
- **Drafted fix:** compare the passed / failed / skipped / xfailed counts the two
  runs report, not the rendered summary line — the test's stated question is
  whether the same tests reach the same outcomes, and the warning count is not
  part of that. Keep the existing guards that the run was not vacuous.
- **Related:** may be the same underlying sensitivity to load as the entry on
  candidate tests being set aside nondeterministically, queued against #184, the
  determinism umbrella. Also worth checking against the open investigation into
  a local `pytest` run collecting ten fewer tests than CI does on the same
  commit, since both are about the suite behaving differently by environment.
- **Status:** open

### [2026-09-21] main fails both lint gates on a committed experiment script
- **Kind:** defect
- **Found during:** #335, implementation
- **Where:** `docs/experiments/rank-prefilter/score_rank.py`, committed to main
  in `b6ef92f` ("Commit the ranking measurement that #348 rests on")
- **Severity:** blocker (for every branch's CI, not for #335's code)
- **What's wrong:** `ruff check .` reports I001 (unsorted imports, line 23) and
  `ruff format --check .` would reformat the file. CI runs both, so every branch
  cut from main after `b6ef92f` fails lint until this is fixed. #335's own files
  pass both.
- **Why I didn't act:** another task's file, landed by #348's session.
- **Drafted fix:** `.venv/bin/ruff check --fix` and `.venv/bin/ruff format` on
  that one file, committed straight to main. Or add `docs/experiments/` to
  ruff's `extend-exclude`, if experiment scripts are not meant to be held to the
  gate; that is #348's call.
- **Status:** **fixed on main 2026-09-21**, on the human's instruction, by
  running `ruff check --fix` and `ruff format` on the file. The only lint-rule
  change was reordering three imports that already sit below the
  `sys.path.insert`, so the script's behaviour is unchanged.

### [2026-09-21] #334's body still asks for a bytecode check that is now out of its scope
- **Kind:** filing
- **Found during:** #334, Gate 1
- **Where:** issue #334 (sample several candidate edits per defect), the Why,
  Deliverable and Acceptance sections
- **Severity:** should-fix
- **What's wrong:** #334 asks for a comparison of compiled forms before and after
  an edit, because a text comparison "misses an added condition that is always
  true, a value the callee ignores, and a reordering with no effect". Measured on
  the project's interpreter, all three compile to *different* code, so the check
  catches none of them (`docs/experiments/334-bytecode-equivalence/`). What it
  does catch — comment-, whitespace- and position-only edits — is now refused by
  the always-on comment-and-whitespace gate in `mutation/validity.py`, built on
  its own branch. At Gate 1 the human dropped the bytecode check from #334, so
  the issue body and the mandate now disagree.
- **Why I didn't act:** a change to the issue is a change to the plan.
- **Drafted fix:** comment on #334:

  > **The bytecode check is out of this issue's scope, decided at Gate 1 on
  > 2026-09-21.** The mandate this issue is being built against covers the
  > candidate loop only.
  >
  > Two reasons. First, the check does not catch the three cases this issue
  > names. Measured on python 3.10.11
  > (`docs/experiments/334-bytecode-equivalence/probe.py`): an always-true
  > condition emits a test and a jump, an ignored assignment emits a store, and a
  > reordering emits the same instructions in a different order, so all three
  > compile differently while behaving the same. Catching those needs a judgement
  > about behaviour, which is what #335's first question asks.
  >
  > Second, the class it does catch — edits differing only in comments,
  > whitespace or line position — is now refused by an always-on gate in
  > `mutation/validity.py`, which moved the comment-and-whitespace comparison out
  > of the verifier, where it only ran with `verify_edits` switched on.
  >
  > So the Acceptance item "the bytecode comparison is shown to reject at least
  > one edit the text comparison accepts" no longer applies. The remaining
  > Acceptance — the survivor set's validity rate against audit v7 or v8's
  > defects, and `k` and cost per defect recorded — stands.
- **Status:** **resolved 2026-09-22** by rewriting #334's body rather than commenting on it, on the human's instruction. The new body records the Gate 1 decisions and adds an Acceptance item: report the share of passing edits that change no behaviour, and if it is large, build a better check before closing.

### [2026-09-21] Decision: raise the temperature for edit building only, after #334 is measured
- **Kind:** decision
- **Found during:** #334, Gate 1
- **Where:** `src/acceptance/config.py:144` (`temperature: float = 0.0`),
  `src/acceptance/llm.py:506` (`model_for`), `llm.py::controls_in_force`
- **Severity:** should-fix
- **What's wrong:** nothing is broken; the question is whether the edit-building
  stage should sample at a temperature above zero so its candidates vary. The
  human raised it: we want the model to get creative on this stage.
- **Why I didn't act:** it changes the determinism strategy CLAUDE.md states, and
  folding it into #334 would make #334's own measurement unattributable — the
  candidate loop and the temperature would move together.
- **Recommendation:** build #334 at temperature zero with the sequential re-ask,
  take its validity measurement, then raise the temperature for that stage alone
  and re-run the same audit. One variable, one comparison. File as its own issue
  with a Decision Record.

  What it costs, verified in the code: replay is unaffected, since a replayed run
  reads a transcript and samples nothing. What weakens is the narrower claim that
  two *recorded* runs over the same input are byte-identical. Temperature is a
  single client-wide value hashed into every request, so a per-stage override is
  new machinery — though `model_for(stage)` already resolves a per-stage model
  and falls back to the run's, so the shape exists. And `controls_in_force`
  reports a control as pinned only if every call agrees, so one stage at a higher
  temperature makes the **whole run** stop reporting itself as temperature-pinned;
  its docstring says that is deliberate, "a run is only as pinned as its
  least-pinned call". Changing it also orphans the edit-building stage's
  recordings once — a one-lane cost, since it is that stage's own control.
- **Alternative rejected:** raise it as part of #334. Cheaper in wall clock and
  worthless as evidence.
- **Status:** **filed as #354** on 2026-09-21, sequenced after #334 is measured.

### [2026-09-21] A subordinate clause becomes an obligation that contradicts an exclusion from the same run
- **Kind:** filing
- **Found during:** #334, Gate 1, run 1
- **Where:** `src/acceptance/requirement/obligations.py` (decomposition);
  `dogfood-logs/334-gate1-run1/`, run `7be8d2eaf9d5acd6`
- **Severity:** should-fix
- **What's wrong:** the task file's first sentence opened *"When the review needs
  an edit that makes a named plausible defect true, it asks for several candidate
  edits instead of one…"*. The opening clause states the condition under which
  the requirement applies. Decomposition turned it into its own obligation,
  `candidate-edit-makes-defect-true`, described as *"The review needs an edit
  that makes a named plausible defect true"* and tagged `human_review` — which
  under the gate rules is a mandatory pause. The same run derived
  `defect-truth-not-judged` from Scope exclusion 1, *"Whether an edit that passes
  the checks really makes its named defect true"*. So one run produced an
  obligation and its own exclusion, and put the pause flag on the invented one.
- **Why I didn't act:** decomposition is outside #334.
- **Drafted fix:** file as a sub-issue of #181, the decomposition umbrella:

  > **A "when X" condition becomes an obligation, and contradicts a Scope
  > exclusion derived in the same run**
  >
  > Observed at #334's Gate 1, run `7be8d2eaf9d5acd6`
  > (`dogfood-logs/334-gate1-run1/`). A sentence of the form "When <condition>,
  > the system does <requirement>" yielded an obligation asserting the condition
  > as a thing the system needs, alongside the real obligations from the main
  > clause. It was tagged `human_review`, so it would have forced a gate pause on
  > a question the task file never asked.
  >
  > The contradiction is the sharper signal: Scope exclusion 1 said this exact
  > property is out of scope, the run derived that exclusion correctly, and the
  > two coexist in one obligation set with nothing flagging the conflict.
  >
  > Rewording the clause to *"When the review builds an edit for a named
  > plausible defect"* removed it on run 2, so it is sensitive to phrasing rather
  > than unconditional.
  >
  > **Acceptance.** A requirement of the form "When <condition>, <requirement>"
  > yields obligations for the requirement and none for the condition; and an
  > obligation that asserts what a Scope exclusion excludes is reported rather
  > than emitted silently. A regression case pins both.
- **Status:** **filed as a comment on #212** on 2026-09-21, cross-referencing #196.

### [2026-09-21] One clause yields two near-identical obligations that never merge, with no diagnostic
- **Kind:** filing
- **Found during:** #334, Gate 1, run 1
- **Where:** `src/acceptance/requirement/linking.py`;
  `dogfood-logs/334-gate1-run1/`, run `7be8d2eaf9d5acd6`
- **Severity:** should-fix
- **What's wrong:** the clause *"A candidate that fails a check is set aside and
  the next is tried"* appears once in the task file and produced two obligations:
  `failed-candidate-set-aside`, *"A candidate that fails a check is set aside and
  the next candidate is tried."*, and `next-is-tried`, *"A failed candidate edit
  is set aside and the next candidate is tried."* They differ only in word order.
  Neither merged, and the run printed **no diagnostic** — no `Unreconciled
  linking answers` line anywhere in the log.
- **Why I didn't act:** decomposition is outside #334.
- **Drafted fix:** file as a sub-issue of #181, the decomposition umbrella:

  > **Two obligations from one clause, differing only in word order, are left
  > unmerged and nothing says so**
  >
  > Observed at #334's Gate 1, run `7be8d2eaf9d5acd6`
  > (`dogfood-logs/334-gate1-run1/`), on a clause written once in the task file,
  > so the redundancy is not authored.
  >
  > Distinct from #242, where a cluster containing one denied pair refuses to
  > merge and reports that it did: this run's log has no such line, so the pair
  > was not recognised as a candidate for merging at all. Related to #304, twin
  > Constraint/Completion obligations left unmerged with no diagnostic, but the
  > twins here are inside a single requirement rather than across two sections.
  >
  > Redundancy is not cosmetic: every downstream stage judges the obligation set,
  > so a duplicated obligation is rated twice, recommended for twice and counted
  > twice.
  >
  > **Note.** Run 2's rewrite deleted the clause, so the behaviour is untested
  > rather than shown fixed.
  >
  > **Acceptance.** Two obligations derived from one clause whose descriptions
  > differ only in word order either merge, or the run reports why they did not.
  > A regression case pins it.
- **Status:** **filed as a comment on #277** on 2026-09-21.

### [2026-09-21] WITHDRAWN — the breakdown was not hiding an obligation; it was showing a merge
- **Kind:** filing
- **Found during:** #334, Gate 1
- **Severity:** none — the claim was wrong
- **What I claimed:** that `decompose` printed fewer obligations than it
  recorded, in two of three runs, hiding two obligations marked
  `importance: critical`; and that Gate 1's confirmation was therefore given
  against a set the human never saw. Filed as a blocker against #185, the
  umbrella for findings model, verdict and presentation.
- **Why it was wrong:** the ledger's `derivations[].obligations` records what
  each requirement **derived**, before linking; the breakdown renders what
  **survived** merging. A merged pair is two in the ledger and one on screen.
  Run 2's ledger holds exactly one `merge_decisions` entry with
  `same_requirement: true`, and recomputing its two fingerprints — sha256 over
  id, description and observable behaviour, per
  `ledger.py::obligation_fingerprint` — matches `compiled-form-change-check`
  and `compiled-before-after-compare-compiled-forms`, the pair I said was
  hidden. The near-duplicate was recognised and merged. The decomposer was
  working.
- **How the error was made:** two counts were compared, a hypothesis about the
  renderer was formed, and it was reported as a finding without reading the code
  behind either number. `cli.py::_requirement_block` iterates the requirement
  map's dispositions rather than the obligation set, so it cannot suppress
  anything; reading it would have ended the question immediately. The hypothesis
  was labelled unverified and filed as a blocker anyway, and the human withdrew a
  Gate 1 confirmation over it.
- **What survives:** run 1's `failed-candidate-set-aside` and `next-is-tried`
  still did not merge, and run 1 records only one merge decision, so #277 — one
  requirement yielding two obligations stating the same property — is real. The
  compiled-form pair is not an example of it, and the comment left on #277 has
  been corrected.
- **Status:** **withdrawn 2026-09-21**, nothing filed.

### [2026-09-21] An enumerated "defect" whose defective behaviour is the requirement, confirmed as already present
- **Kind:** filing
- **Found during:** #348, Gate 2 run 1
- **Where:** defect enumeration (`src/acceptance/defects/enumeration.py`) and the
  already-present judgement in the mutation descriptor stage
- **Severity:** should-fix
- **What's wrong:** For the obligation "for each defect, report how many of its
  pairs were asked about", the enumerator produced
  `pairs-asked-about-count-per-defect/asked-count-excludes-unanswered-pairs`:
  the asked count "underreports" because it leaves out pairs skipped as already
  covered. The requirement it belongs to asks for asked and skipped as two
  separate counts, and a skipped pair is by definition not asked — so the
  "defective behaviour" is the required behaviour. The mutation stage then
  marked it `[already_present]`: "Lines 308-316 currently exclude
  `DEFECT_ALREADY_COVERED` pairs from `asked` ... The smallest repair is to count
  all unjudged pairs for the defect in `asked`." Following that repair would
  break the requirement. It moved no rating, but it is a lead telling a reader
  correct code is wrong. `dogfood-logs/348-gate2-run1/`.
- **Why I didn't act:** out of scope for #348; the enumeration and the
  already-present check are other stages.
- **Drafted fix:** file as a sub-issue of #183, the evidence-judgement umbrella:

  > **Title:** A defect whose defective behaviour satisfies its own criterion is
  > enumerated, and then confirmed as already present
  >
  > At #348's Gate 2 (`dogfood-logs/348-gate2-run1/`) the enumerator produced a
  > defect for "report how many of its pairs were asked about" whose defective
  > behaviour — the asked count excludes pairs skipped once the defect was
  > covered — is what the requirement asks for, since it asks for asked and
  > skipped as separate counts. The mutation stage then reported it
  > `[already_present]` and recommended "counting all unjudged pairs in
  > `asked`", which would break the requirement.
  >
  > Two checks are missing. The enumerator does not test a defect against the
  > criterion's own text (a defect must violate it), and the already-present
  > judgement does not either, so it confirmed a "defect" the criterion
  > requires. Related to the 2026-08-19 queue entry "A prescription's `detects`
  > names a defect that would not violate the obligation", which is the same
  > failure at the recommendation stage.
  >
  > **Deliverable:** an enumerated defect whose defective behaviour the
  > criterion requires is refused, or at least never reported as already
  > present.
  >
  > **Acceptance:** replaying #348's Gate 2 run 1 no longer reports
  > `asked-count-excludes-unanswered-pairs` as already present.
- **Status:** filed as #357 (sub-issue of #183), approved at #348 Gate 2, 2026-09-21

### [2026-09-21] One transient provider error aborts a whole review, with a raw traceback
- **Kind:** filing
- **Found during:** #348, Gate 2 run 2
- **Where:** src/acceptance/llm.py — `_persist_live_call` and `_persist_live_embedding`
- **Severity:** blocker
- **What's wrong:** No provider call is retried, completion or embedding, and a
  provider exception is not converted to `LLMError`, so the CLI's
  `acceptance: model error:` path never sees it. At #348's Gate 2 a single
  `VoyageException - 502 Bad Gateway` during pair ranking ended the run with a
  Python traceback, after enumeration and every injected-edit test run had
  finished. Per-call recording limited the money lost — the rerun replayed 74
  calls — but the wall-clock time, including the test runs under injected
  edits, was lost, and every review is exposed to it. #348 adds several
  embedding requests per review, so the exposure has grown.
- **Why I didn't act:** out of scope for #348, and it is the shared model
  client, which every stage goes through.
- **Drafted fix:** file as a sub-issue of #184, the determinism and
  reproducibility umbrella:

  > **Title:** One transient provider error aborts a whole review
  >
  > `llm.py` retries nothing. A 502, a timeout or a rate-limit response from
  > any provider, on any of a review's ~500 calls, raises out of the pipeline
  > and discards the run; the CLI prints a raw traceback because provider
  > exceptions are not converted to `LLMError`. Observed at #348's Gate 2
  > (`dogfood-logs/348-gate2-run2/output-attempt1-502.log`): a Voyage 502 in
  > pair ranking, after enumeration and all injected-edit test runs had
  > completed.
  >
  > Recording is per call, so a rerun replays what finished and the money lost
  > is small. The time is not, and neither is the reliability: the chance a
  > review survives falls with every call it makes.
  >
  > **Deliverable:** live provider calls — completion and embedding — retry
  > transient failures (connection errors, 5xx, 429) with bounded backoff
  > before failing, and a call that still fails raises `LLMError` naming the
  > stage, the provider and the status, so the CLI reports it in one line.
  > A retry changes nothing that is recorded: only a successful response is
  > persisted, as now, so request keys and replay are unaffected.
  >
  > **Acceptance:** a completion and an embedding call whose provider fails
  > transiently once and then succeeds are recorded exactly as a call that
  > succeeded first time; one that keeps failing surfaces as a single-line
  > `acceptance: model error:` naming the stage.
- **Status:** filed as #356 (sub-issue of #184), approved at #348 Gate 2, 2026-09-21

### [2026-09-21] The reachability prefilter "proves" no path from a test that reads its subject from disk
- **Kind:** filing
- **Found during:** #348, Gate 2 run 3
- **Where:** src/acceptance/defects/reachability.py (the `PREFILTERED` reason)
- **Severity:** should-fix
- **What's wrong:** `tests/test_rank_prefilter_findings.py` opens
  `docs/experiments/rank-prefilter/FINDINGS.md` and the replay logs by path and
  asserts on their content. Every pair between it and the two defects enumerated
  for the findings criterion was marked `[prefiltered]`: "the test's module
  imports no first-party module, the test takes no fixture, and it references no
  name defined in docs/experiments/rank-prefilter/FINDINGS.md — no path to the
  defect exists". A path exists; the prefilter looks only for imports, fixtures
  and Python names. Because `PREFILTERED` counts as an established survival, the
  criterion was rated `unsupported` (0 of 2), where run 2 — before the test
  existed — had it `indeterminate`. The prefilter's contract is that it
  excludes only what it can prove, and here it proved something false.
  `tests/test_decision_records.py` was excluded the same way. Any criterion
  about a document, a config file or a fixture read from disk is exposed.
- **Why I didn't act:** out of scope for #348; the prefilter belongs to the pair
  stage's candidate reachability.
- **Drafted fix:** file as a sub-issue of #182, the test discovery and mapping
  umbrella:

  > **Title:** The reachability prefilter proves "no path" from a test that
  > reads its subject from disk
  >
  > At #348's Gate 2 (`dogfood-logs/348-gate2-run3/`), a test that reads
  > `FINDINGS.md` by path and asserts on its text was prefiltered against both
  > defects of the criterion about that file, with the reason "no path to the
  > defect exists". The criterion was rated `unsupported`, because a prefiltered
  > pair is treated as a proven survival.
  >
  > The prefilter follows imports, fixtures and Python names. A non-Python
  > implicated file has none of those, so every test is "proved" unreachable
  > from it — including the tests that read it.
  >
  > **Deliverable:** the prefilter proves no path only where it can: a defect
  > whose implicated files are not Python modules is not prefiltered on import
  > evidence (its pairs go to the judge), or a test whose source names the
  > implicated file's path counts as reaching it.
  >
  > **Acceptance:** replaying #348's Gate 2 run 3, no pair between
  > `tests/test_rank_prefilter_findings.py` and a defect implicating
  > `FINDINGS.md` is `prefiltered`.
- **Status:** filed as #358 (sub-issue of #182), approved at #348 Gate 2, 2026-09-21

### [2026-09-21] The same unchanged hunk is `in_service` in one run and `separable` in the next
- **Kind:** filing
- **Found during:** #348, Gate 2 run 3
- **Where:** unrequested-change detection (`src/acceptance/coverage/unrequested.py`)
- **Severity:** should-fix
- **What's wrong:** The `review_state.py` hunks that add `DEFECT_ALREADY_COVERED`
  and rewrite the `UnjudgedCause` docstring to describe it were identical in
  runs 2 and 3. Run 2 classed them `in_service` ("The cause itself is requested,
  but the exact schema/validation machinery is an internal implementation
  choice"). Run 3 split out the docstring rewrite as `[separable]`
  ("documentation/internal commentary change not required by the functional
  obligations"). The docstring had to change: it said "Three causes" and that
  every cause but one counts as unknown, both false once the fourth cause
  exists. A `separable` flag is a Gate 2 stop, so a flag that appears and
  disappears on an unchanged diff stops or passes a gate at random.
- **Why I didn't act:** out of scope for #348.
- **Drafted fix:** file as a sub-issue of #185, the findings, verdict and
  presentation umbrella:

  > **Title:** An unchanged hunk flips between `in_service` and `separable`
  > across runs
  >
  > #348's Gate 2 runs 2 and 3 (`dogfood-logs/348-gate2-run{2,3}/`) reviewed the
  > same `review_state.py` hunks. Run 2 called them `in_service`; run 3 split the
  > docstring part out as `separable`, calling a docstring kept accurate after
  > a requested change "not required by the functional obligations".
  >
  > Two defects, separable: the classification of an unchanged hunk is not
  > carried between continued runs, so it is re-derived and can flip; and a
  > comment or docstring edit that keeps existing documentation true of a
  > requested change is judged unrequested.
  >
  > **Deliverable:** a continued run carries an unchanged hunk's classification
  > rather than re-deriving it, and documentation that describes a requested
  > change is `in_service`.
  >
  > **Acceptance:** re-running #348's Gate 2 with `--continue` from run 2 gives
  > the `review_state.py` hunks run 2's classification.
- **Status:** filed as #359 (sub-issue of #185), approved at #348 Gate 2, 2026-09-21

### [2026-09-22] A revised requirement comes back with its old obligation, word for word
- **Kind:** filing
- **Found during:** #334, Gate 1, run 5
- **Where:** `src/acceptance/requirement/` (decomposition's revise path);
  `dogfood-logs/334-gate1-run5/`, run `635a306672ff17b2`
- **Severity:** should-fix
- **What's wrong:** Scope exclusion 3 was reworded from *"Running the candidate
  tests, and anything decided from what they did"* to *"Which tests are
  candidates, how the project's tests are run, and how the result of a run is
  read."* Continuing the previous run, decomposition marked it `revised`, recorded
  the old text as its `revision_reason`, and made one fresh model call — which
  returned the old obligation unchanged: *"The change does not include running the
  candidate tests or making any decision based on their results."* The type moved
  from `regression` to `docs_config`, so it was re-derived rather than carried.
  A fresh run with no prior derived the right obligation from the same text.
- **Why I didn't act:** decomposition is outside #334.
- **Drafted fix:** file as a sub-issue of #181, the decomposition umbrella:

  > **A revised requirement can be re-derived into its old obligation**
  >
  > Observed at #334's Gate 1, run `635a306672ff17b2`
  > (`dogfood-logs/334-gate1-run5/`). The requirement's text changed, the run
  > recognised the change and re-derived it — and the one call it made reproduced
  > the previous obligation word for word, describing text the requirement no
  > longer contains. A fresh run on the same task file got it right.
  >
  > This defeats the point of rewording at a gate: the sanctioned fix for a weak
  > requirement is to reword it, and `--continue` is the recommended way to
  > re-run, so the combination silently keeps the wording the human just
  > corrected. It looks like the revise call is shown the prior derivation and
  > anchors on it; I have not read that code to confirm.
  >
  > Related: #294 (a requirement carried forward on its own text alone) and #269
  > (carry-forward), which is where the revise path lives.
  >
  > **Acceptance.** A revised requirement's obligations describe its new text; a
  > regression case pins it with this exclusion's two wordings.
- **Status:** **filed 2026-10-22 as #400**, together with #398's second instance

### [2026-09-22] The gates refuse edits that would have injected their defect
- **Kind:** filing
- **Found during:** #334, the audit measuring the candidate loop
- **Where:** `src/acceptance/mutation/validity.py:119` (region containment) and
  the breadth refusal in `src/acceptance/mutation/runner.py`
- **Severity:** should-fix
- **What's wrong:** Injection audit v9 judged two refusals incorrect: both
  threw away a candidate edit that would have made its named defect true. One
  repeats a false refusal audit v8 already recorded on the same defect, so it is
  systematic rather than chance.
- **Why I didn't act:** out of scope for #334, which measures the candidate
  loop rather than changing the gates, and a fix moves what every audit counts.
- **Drafted fix:** file it, but **no umbrella covers the mutation stage** — the
  six in CLAUDE.md are decomposition, discovery and mapping, evidence
  judgement, determinism, findings and presentation, and the benchmark. It
  either needs a seventh umbrella or should hang off #45. My recommendation is
  a seventh, since defect injection now has as many moving parts as the areas
  that have one. Body as it would be filed:

  > **Two mechanical checks refuse edits that inject their defect**
  >
  > Measured in injection audit v9 (`dogfood-logs/45-injection-audits/`,
  > with its judgement), 64 defects at `518f876`.
  >
  > **The containment check, on the defect that names it.** Every candidate for
  > `single-continuous-edit-in-named-region/region-containment-check-too-permissive`
  > inverts `if not any(region.contains(...))` at `mutation/validity.py:119`,
  > which is that defect's defective behaviour word for word. All three were
  > refused for failing 29 of 339 tests — which is exactly what a correct
  > injection of this defect looks like, because every injected edit is checked
  > by the code being inverted. **Audit v8 recorded the same false refusal on the
  > same defect**, so a breadth threshold cannot separate them.
  >
  > **The containment check, on a span outside the named region.** Candidate 3
  > for `execution-could-not-settle-defects/unsettled-defects-dropped-from-review-state`
  > rewrites `pipeline.py:643` so no unsettled attempt is stored, which is that
  > defect's defective clause. It was refused only because the span falls
  > outside the region the defect named — the region is where the defect was
  > *described*, not the only place its behaviour can be changed.
  >
  > Both refusals are invisible in the tool's own output: the review records
  > that a candidate was set aside and why, but a refusal that cost a real
  > injection looks exactly like one that saved a bad edit.
  >
  > **Acceptance.** A defect whose own code is the check being inverted can
  > still be injected, or the review records that the check cannot judge it;
  > and the two cases above are pinned as regression cases from the stored
  > audit attempts.
- **Status:** **filed 2026-09-22 as #364**, approved at the gate, unparented because no umbrella covers the mutation stage. Closed here.

### [2026-09-23] The reasoning-effort check may refuse Anthropic models that would have honoured it
- **Kind:** filing
- **Found during:** #366, Gate 1
- **Where:** src/acceptance/llm.py, `_litellm_effective_controls`
- **Severity:** nice-to-have
- **What's wrong:** Asked offline which controls it keeps, LiteLLM reports `reasoning_effort` as dropped for `anthropic/claude-sonnet-5`. It may instead translate the effort into Anthropic's own thinking parameter under another name, in which case #366's pre-call check refuses a request that would have worked. Unverified.
- **Why I didn't act:** Decided at #366's Gate 1 (human, 2026-09-23): accept the refusal for now, because every measurement #366 enables runs on OpenAI.
- **Drafted fix:** Filing, sub-issue of #184 (determinism and reproducibility). Title: "Check whether LiteLLM honours a reasoning effort on Anthropic models under another name". Body: #366 stops a run when LiteLLM reports a requested reasoning effort as dropped. For `anthropic/claude-sonnet-5` it reports exactly that, offline. Find out whether LiteLLM maps the effort to Anthropic's thinking parameter; if it does, teach the check to recognise the translated form, and record the translated value in provenance. Acceptance: a stage configured with an effort on an Anthropic model either runs with thinking applied and recorded, or is refused with evidence that the provider would not have applied it.
- **Status:** **filed 2026-09-24 as #370**, sub-issue of #184, approved at #366's Gate 2.

### [2026-09-23] The review's copy of the repo cannot resolve old commits, so a test that reads history is set aside
- **Kind:** filing
- **Found during:** #366, Gate 2 run 1 (`dogfood-logs/366-gate2-run1/output.log`, "Candidate tests set aside")
- **Where:** the execution sandbox's repository copy; test `tests/benchmark/test_rating_regression.py::test_scoring_goes_through_the_shared_benchmark_path`
- **Severity:** should-fix
- **What's wrong:** The test passes in the repo but fails in the unmodified copy the review runs tests in, with `UnresolvableRevisionError: case '163-gate2-run1' names revision '4d13ba1', which this repository no longer resolves`. The revision resolves in the real repo, so the copy is missing history. Every review therefore sets this test aside, and any obligation it could evidence loses it. Unrelated to #366's change.
- **Why I didn't act:** Outside #366's scope, which is `llm.py`, `config.py` and the provenance.
- **Drafted fix:** Filing, unparented like #364 because no umbrella covers the execution sandbox. Title: "The review's repository copy lacks history, so tests that resolve old commits are set aside". Body: as above, with the log excerpt. Find how the sandbox copy is made (a shallow clone or a working-tree copy) and give it the objects a benchmark case's pinned revision needs, or classify the failure as an environment limitation rather than a failing test. Acceptance: the test named above runs in the sandbox copy and is not set aside, or is set aside with a reason naming missing history rather than as a failure.
- **Status:** **filed 2026-09-24 as #369**, unparented, approved at #366's Gate 2.

### [2026-10-02] Evidence for #310: an exclusion inverted on three runs across two wordings
- **Kind:** filing
- **Found during:** #338, Gate 1 runs 1-3 (`dogfood-logs/338-gate1-run{1,2,3}/output.log`, `exclusion-01`)
- **Where:** decomposition of scope exclusions, `src/acceptance/requirement/`
- **Severity:** should-fix
- **What's wrong:** The exclusion "A Codex adapter. Only Claude Code is driven in this change." became `codex-adapter-only-claude-code-driven`, "The change is limited to adding a Codex adapter". Reworded to "An adapter for Codex or for any agent other than Claude Code.", it became "The change adds an adapter for Codex ...". The other three exclusions in the same file were derived correctly as negations.
- **Why I didn't act:** Tool defect, already tracked as #310 (a scope exclusion yields a positive obligation that coverage then reports not addressed).
- **Drafted fix:** Comment on #310: "Reproduced at #338's Gate 1, three runs, two wordings (`dogfood-logs/338-gate1-run{1,2,3}/`). Exclusion text: [both wordings above]. Derived: [both obligations above]. Three sibling exclusions in the same file came out correctly negated, so the failure is per-item, not per-section. Expect #338's Gate 2 to report this obligation not addressed."
- **Status:** **filed 2026-10-02 as a comment on #310**, approved at #338's Gate 1.

### [2026-10-02] Evidence for #196: a code property typed `docs_config`
- **Kind:** filing
- **Found during:** #338, Gate 1 runs 1-3 (`test-files-removed`)
- **Where:** obligation typing, `src/acceptance/requirement/`
- **Severity:** nice-to-have
- **What's wrong:** "The copy the agent works in has the project's test files removed" is typed `docs_config` on all three runs; it is a property of code. Run 2 also typed `set-aside-when-edit-is-not-contiguous-within-region` as `human_review`, which is the case #196 already names.
- **Why I didn't act:** Tool defect; #196 (decomposer types automatable obligations `human_review`) is the nearest issue.
- **Drafted fix:** Comment on #196: "Same failure with a second wrong value. At #338's Gate 1, `test-files-removed` ('The copy the agent works in has the project's test files removed') was typed `docs_config` on three of three runs, and run 2 typed a set-aside rule `human_review`. Evidence: `dogfood-logs/338-gate1-run{1,2,3}/output.log`."
- **Status:** **filed 2026-10-02 as a comment on #196**, approved at #338's Gate 1.

### [2026-10-05] A bullet list directly under the Task heading is not read as any requirement
- **Kind:** filing
- **Found during:** #372, Gate 1 (`dogfood-logs/372-gate1-run1/`)
- **Where:** src/acceptance/requirement/task_file.py:135 (`_list_target`)
- **Severity:** should-fix
- **What's wrong:** Paragraphs under `# Task` go into `behavior`, but `_list_target` has branches only for Constraints, Completion expectations and Scope exclusions. So a bullet list under `# Task` goes to `unclaimed`, and the decomposer never sees it. In #372's task file, the two bullets naming the two label sources (BugsInPy mutants and the #45 audit edits) produced no obligation. The CLI does warn (`!! NOT READ AS ANY REQUIREMENT: 2 block(s)`), so the loss is visible rather than silent. But the warning's advice, "move them under a recognised heading", is wrong here, because they already sit under one.
- **Why I didn't act:** Out of #372's scope. It changes what the decomposer is given, so it would orphan every recorded decompose transcript for task files with Task bullets.
- **Drafted fix:** Filing, sub-issue of #181 (decomposition). Title: "A bullet list under the Task heading is not read as any requirement". Body: as above, with the two unread blocks from `dogfood-logs/372-gate1-run1/output.log`. Fix: add `if section in _TASK: return result.behavior` to `_list_target`. Each item then becomes its own requirement, the same way Constraints bullets do. Related: #227, which asks how flexible the parser should be about task files it does not recognise; this case is narrower, because the heading *is* recognised. Acceptance: a task file whose Task section holds a paragraph and a bullet list yields a requirement for each item, and `unread_source` is empty.
- **Status:** **filed 2026-10-05 as #373**, sub-issue of #181, approved at #372's Gate 1.

### [2026-10-05] Decision: #372's second label source was judged by helper agents, not by a person
- **Kind:** decision
- **Found during:** #372, Gate 1
- **Where:** #372's Deliverable, item 2; `dogfood-logs/45-injection-audits/`
- **Severity:** blocker (for that source only)
- **What's wrong:** #372 says a person marked each #45 injection valid or invalid. The audit judgements say otherwise. v6 to v8 were "judged … by a helper agent" with a few hand spot-checks, and v9 to v10 used "four parallel judging passes". So "only the valid ones are used" filters on a model's verdict, and #372's premise is that no model is in the loop. The audit records also lack the obligation text, the test source and the implementation hunk. They hold only file:line references and the base revisions (`61c5a3c`, `518f876`), so those fields would have to be rebuilt from git. The valid edits are about 26 to 33 per audit version, and they repeat the same defects across versions.
- **Why I didn't act:** It changes what #372 delivers, which is your call.
- **Recommendation:** Keep the source, but have a person re-judge the edits the agents called valid in v10, the latest audit (31 edits), before they count. Record the result as a person-confirmed label. The source is small either way, so this is roughly an hour of reading. **Rejected alternative:** drop the source. That is cheaper, but it loses the only cases shaped like what the checker actually produces, which is the reason #372 gives for including them. A third option is to keep the agent verdicts and label the source "agent-judged". That is honest, but it puts a model back into labels that #371, the Jev experiment, scores against.
- **Status:** **resolved 2026-10-05 — human decision: drop the source.** BugsInPy is the only source for #372. The #45 edits can be vetted and added in an issue of their own if they are ever needed. A sample showed the source could not meet the 30%-survived rule in any case: of the 31 edits called valid in v10, 25 were killed and 6 survived. The edit to #372's body is queued below.

### [2026-10-05] Amend #372's body: drop the #45 audit source
- **Kind:** filing
- **Found during:** #372, Gate 1
- **Where:** #372's issue body
- **Severity:** should-fix
- **What's wrong:** The body still lists the #45 audit edits as a second label source, describes them as judged by a person, says they may be committed, and counts the 200 / 30% / 30% rule per source. The human dropped the source on 2026-10-05.
- **Why I didn't act:** Editing an issue body changes the plan, so it needs approval first.
- **Drafted fix:** Edit the body; no new issue. Replace Deliverable item 2 with: "*(Dropped 2026-10-05.)* The #45 injection-audit edits were planned as a second source. They were judged valid by helper agents, not by a person, so they would put a model back into the labels. A sample also showed they cannot meet the survived share: of 31 valid edits in v10, 25 were killed and 6 survived. They can be vetted and added in an issue of their own if needed." Drop the sentence "The labels from the #45 audits come from this repo, so they may be committed." In Acceptance, change "counted per source" to "over the whole set". Change "32 hand-written `killed_by` entries" to 38.
- **Status:** **done 2026-10-05**: #372's body was edited as drafted, approved at #372's Gate 1. It also records the Gate 1 decision on requirement text (the fix commit message).

### [2026-10-05] #212 gains an instance: a reason clause becomes an obligation after a rewrite meant to avoid it
- **Kind:** filing
- **Found during:** #372, Gate 1 (`dogfood-logs/372-gate1-run1/` and `-run2/`)
- **Where:** decomposition
- **Severity:** nice-to-have
- **What's wrong:** Run 1 turned the background sentence "Survivors include edits that change no behaviour." into the obligation `survivors-include-no-behaviour-change-edits`. The sentence was then rewritten as a reason for the spot-check that follows it: "Because an edit can change no behaviour at all, some survivors are not evidence of a weak test. The build draws a random sample of survivors for a person to check…". Run 2 still yields `survivors-not-evidence-of-weak-test` [invariant], "Some survivors are not evidence of a weak test." That is a fact about the world, not something the code can satisfy.
- **Why I didn't act:** Known defect (#212), outside #372's scope.
- **Drafted fix:** A comment on #212 quoting both sentences and both obligations, with the run directories. Its point: making the sentence a subordinate "because" clause does not stop it becoming an obligation.
- **Status:** **filed 2026-10-05** as a comment on #212, approved at #372's Gate 1.

### [2026-10-05] A runtime behaviour with tests is ruled "test evidence not required"
- **Kind:** filing
- **Found during:** #338, Gate 2 run 1 (`dogfood-logs/338-gate2-run1/output.log`, obligations 12 and 13)
- **Where:** the evidence-requirement judgement; likely fed by the obligation's type (#196)
- **Severity:** should-fix
- **What's wrong:** `test-files-removed` ("The copy the agent works in has the project's test files removed") got "test evidence: not required — a repository-state constraint that is satisfied by the working copy itself". `cannot-read-test-files` got "not required — a task-environment constraint, not behavior the delivered code can implement or a test in the repository can demonstrate". Both are behaviors of the delivered code, `agent_copy`, and `tests/test_mutation_agent.py::TestTheAgentCannotSeeTheTests` tests the first directly. A planted fault that left the tests in the copy failed two of those tests. The first obligation was typed `docs_config` at Gate 1, which is #196, and is the likely cause. The obligation that matters most for #338's stated risk was therefore never rated against its tests.
- **Why I didn't act:** Tool defect.
- **Drafted fix:** Filing, sub-issue of #183 (evidence judgement). Title: "A testable behaviour of the delivered code is ruled 'test evidence not required'". Body: the two quotations above, the test names, the planted-fault result, and the link to #196's mistyping. Acceptance: an obligation describing something the delivered code does is rated against the tests that exercise it, whatever its type; a 'not required' ruling names why no test in the repository could bear on it.
- **Status:** **filed 2026-10-05 as #374**, sub-issue of #183, approved at #338's Gate 2.

### [2026-10-05] Evidence for #272: an exclusion naming existing behaviour became a prohibition, then was half-failed on a misreading
- **Kind:** filing
- **Found during:** #338, Gate 2 run 1 (obligation 23, `existing-builder-prompt-and-candidate-count-unchanged`)
- **Where:** decomposition of scope exclusions; the coverage classification of the resulting prohibition
- **Severity:** should-fix
- **What's wrong:** The exclusion "Changing the existing builder's prompt or the number of candidates it is asked for" became "The change does not alter ...", and coverage rated it partially addressed. One of its two reasons is wrong: "the existing one-call builder now tags its requests with a defect label, so the recorded request shape ... is no longer unchanged". The label goes only into the usage record, and `tests/test_mutation_agent.py::TestCostPerDefect::test_a_label_does_not_change_the_request_key` shows the key is unchanged. The other reason is literally true but misses the point: the recorded `candidates_asked` now counts the agent's candidate, while the one-call builder is still asked `max_candidates` times. That makes this the only obligation reported "not fully implemented".
- **Why I didn't act:** Tool defect, tracked as #272 (a scope exclusion naming existing behaviour is derived as a prohibition on it).
- **Drafted fix:** Comment on #272: "Reproduced at #338's Gate 2 (`dogfood-logs/338-gate2-run1/`). [the exclusion, the obligation, the two failure ways as quoted above]. The prohibition was then rated partially addressed. One of its two reasons misreads the code: a usage-only label read as a change to the request. This is the only reason the review's verdict is 'not fully implemented'."
- **Status:** **filed 2026-10-05 as a comment on #272**, approved at #338's Gate 2.

### [2026-10-05] An optional keyword that an obligation needs is rated a risky unrequested change
- **Kind:** filing
- **Found during:** #338, Gate 2 run 1 (Unrequested changes, item 1)
- **Where:** unrequested-change detection, `src/acceptance/coverage/`
- **Severity:** nice-to-have
- **What's wrong:** "[risky] `ModelClient.complete` now accepts an extra `label` parameter, changing a public API used by callers and tests. The obligations require recording per-defect cost, but do not require widening the completion API itself." The parameter is optional, so every existing caller is unaffected. It is also the mechanism obligation 19 (one-call builder cost per defect) is delivered by: without it the one-call builder's calls cannot be attributed to a defect. Five structurally identical changes in the same review, such as the new `fallback` parameter on `run_mutations`, were rated `in_service`.
- **Why I didn't act:** Tool defect; the change was approved at #338's Gate 1 (DR-338 Decision 5).
- **Drafted fix:** Filing, sub-issue of #185 (findings model, verdict and presentation). Title: "A backward-compatible parameter that delivers an obligation is rated a risky unrequested change".
  Reproduced in Gate 2 run 2 with new wording: "gained an optional `label` parameter, changing a public method signature beyond the requested behavior". Add that to the body. Body: the quotation, the parallel `in_service` items, and why the label is necessary. Acceptance: a change the review can trace to an obligation it serves is rated `in_service`; `risky` names a concrete way existing callers could break.
- **Status:** **filed 2026-10-05 as #375**, sub-issue of #185, approved at #338's Gate 2.

### [2026-10-05] A test file the review cites as evidence is also reported as a separable change
- **Kind:** filing
- **Found during:** #338, Gate 2 run 2 (`dogfood-logs/338-gate2-run2/output.log`, unrequested change 11 and obligation 11)
- **Where:** unrequested-change detection, `src/acceptance/coverage/`
- **Severity:** should-fix
- **What's wrong:** "[separable] `tests/test_unverified_mutation_is_inert_with_agent.py` adds a new parallel test module ... but not this specific duplication strategy." The same report lists `tests/test_unverified_mutation_is_inert_with_agent.py::TestThroughTheWholeReviewWithTheAgent::test_the_edit_came_from_the_agent` as evidence 11.5 for obligation 11 ("An unverified agent edit carries no more weight in the review than any other unverified edit"). A test is evidence, not a deliverable to be justified. A file the review itself relies on cannot also be a change that could be split off. Run 1 over nearly the same change did not report it, so the rating is also unstable.
- **Why I didn't act:** Tool defect; the file is DR-338 Decision 2, approved at #338's Gate 1.
- **Drafted fix:** Filing, sub-issue of #185 (findings model, verdict and presentation). Title: "A test file cited as evidence for an obligation is reported as a separable unrequested change". Body: the quotation, the evidence line, and the run 1 to run 2 flip. Acceptance: a changed test file that the same review cites as evidence for an obligation is not reported as unrequested; a test file is reported only when no obligation's evidence draws on it.
- **Status:** **filed 2026-10-05 as #376**, sub-issue of #185, approved at #338's Gate 2.

### [2026-10-05] Decision: the agent is routed on a trigger that no longer fires
- **Kind:** decision
- **Found during:** #338, audit v11 (`dogfood-logs/45-injection-audits/injection-audit-v11-judgement.md`)
- **Where:** `src/acceptance/mutation/runner.py::_attempt`, the routing #338 asked for
- **Severity:** should-fix
- **What's wrong:** #338 sends a defect to the coding agent only when every one-call candidate fails the mechanical checks. After #334's three candidates, that happened to none of v10's 64 defects, so the agent as routed would never run. The edits the one-call builder actually gets wrong (21 of 52 in v10) pass every check. They show up only when the edit verifier (#335) or a judge reads them. On those 21, the agent asked directly planted the defect in 6 of 9 usable edits and correctly made no change in 10 more, against v10's 0 of 21 (one unchecked Claude judging pass).
- **Why I didn't act:** Changing the trigger changes #338's specified design; it is the human's call.
- **Recommendation:** File a follow-up that also routes a defect to the agent when the edit verifier refuses the one-call edit, once verification is adopted (#335). Hand-check a sample of `labels/v11.json` first, since the rate rests on one Claude pass judging a Claude-built arm.
- **Rejected:** making the agent the first builder. At about 7 times the cost per defect, it should go only where the cheap builder has failed.
- **Status:** superseded 2026-10-13 by the filing drafted below

### [2026-10-05] Decision: the agent cannot report that the code already has the defect
- **Kind:** decision
- **Found during:** #338, audit v11
- **Where:** `src/acceptance/mutation/agent.py::AgentDescriptorBuilder` (DR-338 Decision 1)
- **Severity:** nice-to-have
- **What's wrong:** In 7 of the 21 v11 defects the code already did the defective behaviour, the judge found, and the agent correctly made no change. The one-call builder records that case as `already_present`, a finding with a repair edit that is tested. The agent's "no change" is recorded as plain "no usable edit", so the finding is lost.
- **Why I didn't act:** DR-338 Decision 1 deliberately gives the agent no typed answers, so its prose is never treated as evidence.
- **Recommendation:** Let the agent declare one typed answer, by writing a fixed small JSON file (`already_defective` plus the lines), which the builder validates like a schema answer, and route its repair through the existing `already_present` path. Its edit, not its words, would still be what is tested.
- **Rejected:** parsing the agent's final reply text, which would make its account evidence.
- **Status:** superseded 2026-10-13 by the filing drafted below

### [2026-10-05] Test discovery walks gitignored directories and offers their tests as candidates
- **Kind:** filing
- **Found during:** #372, Gate 2 run 1 (`dogfood-logs/372-gate2-run1/`)
- **Where:** src/acceptance/evidence/discovery.py:43 (`_EXCLUDED_DIRS`) and its tree walk
- **Severity:** should-fix
- **What's wrong:** Discovery finds existing test files by walking the working tree, skipping only a fixed list of folder names (`.venv`, `.git`, `build` and so on). It reads neither `.gitignore` nor the repo's own `.acceptance/ignore`, which `change/diff.py` already honours. In #372's Gate 2 the gitignored `.acceptance/mutant-labels/projects/` held 87 BugsInPy project checkouts. Their own tests (thefuck's, youtube-dl's) became candidate evidence for this change: 202 of the run's 207 unjudged pairs name one of them, the execution stage set dozens of them aside, and the mapping stage was handed hundreds of foreign tests. The run cost $1.04, and every mapping-based rating in it is suspect.
- **Why I didn't act:** Outside #372's scope. It changes candidate sets, so it moves mapping transcripts.
- **Drafted fix:** Filing, sub-issue of #182 (test discovery & mapping). Title: "Test discovery walks gitignored directories and offers their tests as candidates". Body: as above, with the counts from `dogfood-logs/372-gate2-run1/output.log`. Fix: build the candidate file list from `git ls-files --cached --others --exclude-standard`, so git's own ignore rules apply, then filter it through `.acceptance/ignore` with the same `pathspec` helper `change/diff.py` uses. Keep `_EXCLUDED_DIRS` for non-git trees. Acceptance: a test file under a gitignored directory, or under a path in `.acceptance/ignore`, is never a candidate, and a test for that runs through `discover_tests`, not a helper.
- **Status:** **filed 2026-10-06 as #377**, sub-issue of #182, approved at #372's Gate 2.

### [2026-10-05] #283 gains three instances: recommendations that test something the requirement never asked for
- **Kind:** filing
- **Found during:** #372, Gate 2 run 1
- **Where:** test recommendation stage
- **Severity:** nice-to-have
- **What's wrong:** Three recommendations in one run prescribe a test for a defect that would not violate its obligation:
  1. `sandbox-tests-run-in-existing-sandbox`: it asks to prove that the `sample` and `report` commands run tests in the sandbox. They run no tests at all.
  2. `test-failure-status-recorded` ("Record whether the test failed with the edit in place"): it wants a failure status "not equivalent to a simple killed/survived boolean". Whether a test failed is a boolean.
  3. `bugs-in-py-pinned-rebuild-determinism` ("rebuilding from the same pinned inputs produces the same file"): it asks to change the inputs between two builds and check that the output varies.
  4. (run 2) `test-failure-status-recorded` again: "the case record has no field for the edit-in-place test-failure status". `killed` is that field.
  5. (run 2) `baseline-failing-test-set-aside` ("a test that already fails on the unmutated code is set aside rather than labelled"): it says a red test "not among those selected tests" could still be labelled. Only selected tests are ever run, so only they can be labelled.
- **Why I didn't act:** Known defect (#283), outside #372's scope.
- **Drafted fix:** A comment on #283 quoting the three obligations and their `detects` lines from `dogfood-logs/372-gate2-run1/output.log`, with one sentence each on why the named defect does not violate the obligation.
- **Status:** **filed 2026-10-06** as a comment on #283 (all five instances), approved at #372's Gate 2.

### [2026-10-05] #325 gains an instance: a `test_demand` obligation is indeterminate on two runs
- **Kind:** filing
- **Found during:** #372, Gate 2 runs 1 and 2
- **Where:** defect enumeration
- **Severity:** nice-to-have
- **What's wrong:** `labelled-cases-for-test-failure-judgement` ("Build a set of labelled cases for the judgement 'would this test fail if this defect were present?'") is typed `test_demand`. On both runs it reads "indeterminate — no way this change could fail the criterion was enumerated for it", with no mapped test, so its rating cannot be reached.
- **Why I didn't act:** Known defect (#325).
- **Drafted fix:** A comment on #325 quoting the obligation and its rating from `dogfood-logs/372-gate2-run{1,2}/output.log`.
- **Status:** **filed 2026-10-06** as a comment on #325, approved at #372's Gate 2.

### [2026-10-05] #196 has a downstream cost: an obligation typed `human_review` gets no defect, so its rating cannot be reached
- **Kind:** filing
- **Found during:** #372, Gate 1 run 2 and Gate 2 runs 1 and 2
- **Where:** decomposition typing, then defect enumeration
- **Severity:** should-fix
- **What's wrong:** Gate 1 typed `random-survivor-sample-for-human-check` ("The build draws a random sample of survivors for a person to check") as `human_review`. The person checks the sample, but drawing it is plain code. On both Gate 2 runs it is "indeterminate — no way this change could fail the criterion was enumerated", with no mapped test, although `test_the_survivor_sample_takes_one_case_per_edit_and_is_seeded` covers it. So the wrong type in #196 does not just mislabel the obligation; it blocks it from ever being rated.
- **Why I didn't act:** Known defect (#196).
- **Drafted fix:** A comment on #196 with the Gate 1 typing and both Gate 2 ratings.
- **Status:** **filed 2026-10-06** as a comment on #196, approved at #372's Gate 2.

### [2026-10-05] #359 gains an instance: an unchanged packaging hunk flips from `in_service` to `separable`
- **Kind:** filing
- **Found during:** #372, Gate 2 runs 1 and 2
- **Where:** unrequested-change disposition
- **Severity:** nice-to-have
- **What's wrong:** The `pyproject.toml` hunk adding `pinned_bugs.json` as package data is byte-identical in both runs. Run 1 rated it `in_service`; run 2 rated it `separable`.
- **Why I didn't act:** Known defect (#359).
- **Drafted fix:** A comment on #359 quoting both dispositions from `dogfood-logs/372-gate2-run{1,2}/output.log`.
- **Status:** **filed 2026-10-06** as a comment on #359, approved at #372's Gate 2.

### [2026-10-13] Measure the planted-bug stage on an ordinary business codebase, not this tool's history
- **Kind:** filing
- **Found during:** #338, the owner's hand check of audit v11 (`dogfood-logs/45-injection-audits/v11-hand-check.md`, "Human verdicts")
- **Severity:** should-fix
- **Drafted fix:** Sub-issue of #186 (benchmark). Title: "Measure the planted-bug stage on an ordinary business codebase, not this tool's history". Body:
  > Every injection audit so far (v1–v11) plants bugs in this tool's own #45 change. That code is subtle and close to the tool's own subject, and it is not the main use case, which is business functionality. Several of v11's hardest bugs turned out to be muddled or about supporting requirements rather than core behaviour.
  >
  > Choose an MIT- or similarly-licensed Python project with a pytest suite, real commit history with bug fixes, business logic at its core (finance preferred: cash flows, amortisation, payment waterfalls), and tests that run fast with no network or database. Build audit tasks from its real commits. Choosing it involves redistributing third-party code, so the owner picks from a verified short list.
  >
  > Dogfood logs remain the place tool defects are found; rates and targets come from the new benchmark.
  >
  > **Acceptance:** a chosen project with its licence confirmed from the licence file, at least one audit run on it, and the owner's review of a sample of its planted edits.
- **Status:** **filed 2026-10-13 within #381**, combined at the owner's request

### [2026-10-13] Label each bug by testing priority, by difficulty, and as a bad description
- **Kind:** filing
- **Found during:** #338, the owner's hand check of audit v11 (`dogfood-logs/45-injection-audits/v11-hand-check.md`, "Human verdicts")
- **Severity:** should-fix
- **Drafted fix:** Sub-issue of #186 (benchmark). Title: "Label each bug by testing priority, by difficulty, and as a bad description". Body:
  > One blended planting rate hides two different facts. In v11 the planted-bug approach did well on clear-cut bugs and struggled on subtle ones, and some bug descriptions were simply wrong. Being good at easy and moderate cases first is an acceptable early outcome, and it should be measurable as such.
  >
  > Three separate labels: **priority** (core business behaviour vs a supporting requirement; requirements already carry an importance rating, bugs do not); **difficulty** (one obvious change vs subtle or spread across places); **bad description** (the bug as written is wrong or muddled, e.g. a requirement that lost its condition when split out). A bad description is a broken input, not a hard bug, and must not drag down the difficulty score.
  >
  > The labels are set from the bug description alone, before planting is attempted, so the tool cannot excuse its own failures by calling them hard. On a benchmark, a person sets or checks them.
  >
  > **Acceptance:** audits report the planting rate per difficulty class, with bad descriptions counted separately, and per-class targets are recorded (for example: all clear-cut bugs, three quarters of subtle ones).
- **Status:** **filed 2026-10-13 within #381**, combined at the owner's request

### [2026-10-13] Drop the plausibility rule for planted edits; require exactly the described behaviour
- **Kind:** filing
- **Found during:** #338, the owner's hand check of audit v11 (`dogfood-logs/45-injection-audits/v11-hand-check.md`, "Human verdicts")
- **Severity:** should-fix
- **Drafted fix:** Unparented, like #364, since no umbrella covers the mutation stage. Title: "Drop the plausibility rule for planted edits; require exactly the described behaviour". Body:
  > The edit builder is told to break code "the way a careless implementation would", and the audit protocol defines a good edit as "a plausible small mistake". The real question is only whether the tests catch the described behaviour, which depends on what the code does after the edit, not how a person would have produced it. Plausibility is a separate, possibly heavy burden and may be steering builders toward edits that change a neighbouring behaviour instead. Unmeasured.
  >
  > What matters is that the edit produces exactly the described behaviour and nothing broader. A too-broad edit still matters, because each failing test is credited with catching that specific bug.
  >
  > Changes the one-call builder's prompt (its recordings re-record) and `docs/audit-protocol.md`'s definition.
  >
  > **Acceptance:** builder instructions and protocol use the exact-and-nothing-broader rule; an audit on the same defects compares planting rates before and after.
- **Status:** **filed 2026-10-13 within #382**, combined at the owner's request

### [2026-10-13] Allow a planted edit to be a few separate small changes within the size limit
- **Kind:** filing
- **Found during:** #338, the owner's hand check of audit v11 (`dogfood-logs/45-injection-audits/v11-hand-check.md`, "Human verdicts")
- **Severity:** should-fix
- **Drafted fix:** Unparented; a decision, because it changes the stored record. Title: "Allow a planted edit to be a few separate small changes within the size limit". Body:
  > A planted edit must be one block of consecutive lines. In v11, two bugs could only be planted by small changes in two places: a case guarded by two deliberately duplicated checks, and a reordering of two steps. Both builders were stopped by the rule, not by the bug. Duplicated checks are not always wrong, and the tool should be able to plant through them.
  >
  > Allow up to a small number of separate changes, together within the existing line limit, each inside an area the bug names.
  >
  > **This changes the stored shape of a planted edit** (today a single span), which later work reads, so the design needs the owner's sign-off before implementation.
  >
  > **Acceptance:** an edit of two separate small changes is accepted and checked change by change; the two v11 cases are pinned as regression cases.
- **Status:** **filed 2026-10-13 within #382**, combined at the owner's request

### [2026-10-13] Settle some bugs by reading the code instead of planting them and running tests
- **Kind:** filing
- **Found during:** #338, the owner's hand check of audit v11 (`dogfood-logs/45-injection-audits/v11-hand-check.md`, "Human verdicts")
- **Severity:** nice-to-have
- **Drafted fix:** Unparented; related to #327 (bugs listed for requirements owed no test). Title: "Settle some bugs by reading the code instead of planting them and running tests". Body:
  > Some requirements are clearer and cheaper to confirm by reading the code than by planting a bug and running the suite. Example from v11: "the test-running stage goes first, then the code-reading judgement" is visible at a glance, and planting a bug there needs a contorted edit.
  >
  > Distinct from #327, where no test is owed at all: here a test may be owed, but code evidence is the better and cheaper evidence for this particular bug. Pairs naturally with the priority label (low-priority requirements accept code evidence).
  >
  > **Acceptance:** a bug can be marked "settle by reading", is not sent to planting, and its rating says what kind of evidence settled it.
- **Status:** **filed 2026-10-13 within #382**, combined at the owner's request

### [2026-10-13] Also ask the coding agent when the edit verifier refuses a one-call edit
- **Kind:** filing
- **Found during:** #338, the owner's hand check of audit v11 (`dogfood-logs/45-injection-audits/v11-hand-check.md`, "Human verdicts")
- **Severity:** should-fix
- **Drafted fix:** Unparented; depends on #335 (the edit verifier). Title: "Also ask the coding agent when the edit verifier refuses a one-call edit". Body:
  > #338 asks the agent only when every one-call candidate fails the mechanical checks. After #334's three candidates, that happened to none of v10's 64 bugs, so as routed the agent never runs. The one-call builder's real failures (21 of 52 edits in v10) pass every check. They are caught only by the edit verifier or a judge.
  >
  > On those 21, asked directly, the agent planted 5 bugs (owner-corrected from the judge's 6) and correctly made no change in most of the rest (audit v11, one Claude judge plus the owner's check of six). About 7 times the one-call cost per bug.
  >
  > **Acceptance:** when the verifier refuses an edit, the agent is asked once; an audit shows its planting rate on those bugs against the refused edits.
- **Status:** **filed 2026-10-13 within #382**, combined at the owner's request

### [2026-10-13] Let the coding agent report that the code already has the bug
- **Kind:** filing
- **Found during:** #338, the owner's hand check of audit v11 (`dogfood-logs/45-injection-audits/v11-hand-check.md`, "Human verdicts")
- **Severity:** nice-to-have
- **Drafted fix:** Unparented. Title: "Let the coding agent report that the code already has the bug". Body:
  > When the code already does the "broken" behaviour, the agent's only option is to make no change, which is recorded as "no usable edit". The one-call builder records the same situation as a finding, with a repair edit that is tested. In v11 the judge found this in 7 of 21 bugs, all lost as plain "no usable edit".
  >
  > Let the agent declare it through a fixed, small JSON file (already-broken plus the lines), validated like a schema answer, with its repair going through the existing already-present path. Its edit, not its words, would still be what is tested. Parsing its reply text was rejected: that would make its own account evidence.
  >
  > **Acceptance:** an agent run declaring the bug already present produces an already-present finding with a tested repair.
- **Status:** **filed 2026-10-13 within #382**, combined at the owner's request

### [2026-10-13] Replace the shipped defect judge with Jev then Mini
- **Kind:** filing
- **Found during:** #379, the owner's decision recorded in `docs/DR-379-jev-m5.2.md` (supersedes the decision entry queued earlier today, resolved by that DR)
- **Where:** `src/acceptance/defects/pair_mapping.py::_ask`; `src/acceptance/llm.py`
- **Severity:** should-fix
- **Drafted fix:** Child of #183 (the evidence-judgement umbrella), linked from #371. Title: "Replace the shipped defect judge with Jev, then Mini for the cases Jev is unsure of". Body:
  > `docs/DR-379-jev-m5.2.md` adopts a new judge for "would this test fail under this defect". On 92 held-out BugsInPy cases from #372, it was right 85.9% of the time against the shipped judge's 66.3%, at about a sixth of the cost per judgement.
  >
  > ## What changes
  > - Jev is asked first, with targeted context: the function holding the edit with the edited line marked, the test with its imports and helpers, and the project code the test calls (`docs/experiments/jev/m52/targeted_prompt.py` is the experiment's version).
  > - Jev's probability that the test fails decides alone at 0.34 or more ("fails") and at 0.24 or less ("survives").
  > - Cases in between go to GPT-5.4 Mini, one case per call, with the requirement text, the original code and the defect description; its "yes" probability decides at 0.5. With no usable Mini answer, Jev's probability decides at 0.5.
  > - Jev becomes a provider in `llm.py`, with record and replay like any other. Mini's token probabilities need recording too; `llm.py` stores neither today.
  > - Findings Jev decides keep the static evidence tier and record that they carry no reasoning.
  >
  > ## Acceptance
  > - The pipeline's defect judgement routes through Jev then Mini, and a test pins that it does.
  > - Replay of a recorded review is byte-identical, with no live call.
  > - The benchmark's mutant cases from #372 score at least as well as the experiment's held-out figure, within its range (77–92%).
  > - A real review is priced: the number of defect-test pairs it asks about, and the cost of judging them.
- **Status:** **filed 2026-10-13 as #385**

### [2026-10-13] A listed item in a requirement gets no obligation; its id carries a duplicate of another obligation's text
- **Kind:** filing
- **Found during:** #381, Gate 1 run 1 (`dogfood-logs/381-gate1-run1/`)
- **Where:** decomposition, `src/acceptance/requirement/obligations.py`
- **Severity:** should-fix
- **What's wrong:** `task-02` lists three things the project list pins: source, licence and bug-fix commits. Source and commits each became an obligation. The licence did not. The obligation `project-licence`, whose id names it, says instead "Include the project's licence text beside committed audit outputs…", which is another sentence of the same requirement and is already `audit-outputs-carry-licence-text`.
- **Why I didn't act:** out of scope for #381; decomposition is #181's area.
- **Drafted fix:** Child of #181 (the decomposition umbrella). Title: "A listed item in a requirement gets no obligation, and its id carries a duplicate of another obligation's text". Body:
  > Found in #381's Gate 1, run 1 (`dogfood-logs/381-gate1-run1/`).
  >
  > `task-02`: *"The list pins, for each project, where its source comes from, its licence, and the bug-fix commits used. … Committed audit outputs that quote the project's code carry the project's licence text beside them."*
  >
  > | obligation | description |
  > |---|---|
  > | `source-origin-per-project` | For each project, specify where its source comes from. |
  > | `project-licence` | Include the project's licence text beside committed audit outputs that quote the project's code. |
  > | `bug-fix-commits-used` | The list includes the bug-fix commits used. |
  > | `audit-outputs-carry-licence-text` | Committed audit outputs that quote the project's code include the project's licence text beside the quoted code. |
  >
  > "The list records each project's licence" has no obligation. The obligation whose id names it states a different sentence, which already has its own obligation. A review over this breakdown would never ask for evidence that the list records the licence, and would ask twice for the licence text beside outputs.
  >
  > **Not task-file wording:** the same sentence's other two list items each produced their own obligation.
  >
  > **Distinct from #277** (one requirement yields two obligations stating the same property, differing only in voice): there the duplicate is redundant; here it takes the place of a real property, so a requirement is lost, not just repeated. **Distinct from #223** (a requirement dispositioned `yielded` onto an obligation that does not state it): that is a whole requirement; this is one item inside a requirement that did yield.
  >
  > **Acceptance:** each item of a listed sentence yields an obligation stating it; an obligation's description states what its id names; #195's decompose-regression suite carries this case.
- **Status:** **filed 2026-10-13 as #386**, approved by the owner at #381 Gate 1

### [2026-10-13] Split #381: labels, scoring by difficulty, targets and the owner's review
- **Kind:** filing
- **Found during:** #381, planning before Gate 1. The owner chose to split #381 into two tasks.
- **Severity:** should-fix
- **Drafted fix:** Child of #186 (the benchmark umbrella); depends on #381. #381 keeps Part 1 (fetch ffn at pinned commits, build defects from its real bug-fix commits, run the audit in ffn's own environment, report planting per commit). Title: "Label planted bugs by priority, difficulty and bad description, and score the ffn audit by them". Body:
  > Second half of #381 (the business-codebase benchmark), split off at the owner's request because the whole did not fit one session. #381 makes the audit run on ffn; this issue makes its result readable.
  >
  > ## Why
  > One blended planting rate hides different facts (#381, Part 2). Give each bug three separate labels:
  > - **Priority:** core business behaviour, or a supporting requirement. Obligations already carry `importance` (`critical`/`normal`); defects do not.
  > - **Difficulty:** one obvious change, or subtle and spread across places.
  > - **Bad description:** the bug as written is wrong or muddled. A broken input, not a hard bug; it must not drag down the difficulty score.
  >
  > Labels are set from the bug description alone, before planting is attempted, so the tool can't excuse its own failures by calling them hard. A person sets or checks them.
  >
  > ## Acceptance
  > - At least one audit run on ffn, reporting the planting rate per difficulty class, with bad descriptions counted separately.
  > - Per-class targets recorded, for example all clear-cut bugs and three quarters of subtle ones.
  > - The owner's review of a sample of its planted edits.
- **Status:** **filed 2026-10-13 as #387**, approved by the owner at #381 Gate 1

### [2026-10-22] A condition opening a one-claim sentence is dropped from its obligation
- **Kind:** filing
- **Found during:** #398, Gate 1, runs 2 and 4
- **Where:** `src/acceptance/requirement/` (derivation);
  `dogfood-logs/398-gate1-run2/`, `dogfood-logs/398-gate1-run4-diagnostic/`
- **Severity:** should-fix
- **What's wrong:** *"In record mode, the command warns at startup about each
  key that a model it is configured to use would need and that is not set,
  naming the variable and the model."* was derived, on a continued run and again
  on a fresh one, as *"At startup, the command warns about each missing key
  required by any configured model, naming both the variable and the model."*
  The obligation now demands the warning in replay mode as well, where no key is
  needed and the same requirement says the run succeeds without keys.
- **Why I didn't act:** decomposition is outside #398.
- **Drafted fix:** file as a sub-issue of #181, the decomposition umbrella:

  > **A condition opening a one-claim sentence is dropped from its obligation**
  >
  > Child of #181. Found at #398's Gate 1, twice: run 2 (`dogfood-logs/398-gate1-run2/`,
  > continued) and run 4 (`dogfood-logs/398-gate1-run4-diagnostic/`, fresh).
  >
  > Requirement: *"In record mode, the command warns at startup about each key
  > that a model it is configured to use would need and that is not set, naming
  > the variable and the model."* Both runs derived `startup-warns-missing-model-keys`:
  > *"At startup, the command warns about each missing key required by any
  > configured model, naming both the variable and the model."*
  >
  > The condition governs the sentence's only claim, so this is not #343 (a
  > condition governing two conjoined claims reaches only the first obligation):
  > there is no split and no sibling that kept it. The loss turns a conditional
  > behaviour into an unconditional one, so a correct implementation, which
  > warns only in record mode, can be judged as not addressing it. It is the
  > spec's demonstration scenario 2, a qualifier missed, produced by the tool
  > itself.
  >
  > **Acceptance:** an obligation derived from a sentence opening with a
  > condition carries the condition; #195's decompose-regression suite holds
  > this sentence.
- **Status:** **filed 2026-10-22 as #399**, approved by the owner at #398 Gate 1

### [2026-10-22] Second instance: a reworded exclusion keeps its old obligation on a continued run
- **Kind:** filing (evidence for the 2026-09-22 draft "A revised requirement comes back with its old obligation, word for word", which I could not find filed)
- **Found during:** #398, Gate 1, runs 2–4
- **Where:** `dogfood-logs/398-gate1-run{2,3}/` against `dogfood-logs/398-gate1-run4-diagnostic/`
- **Severity:** should-fix
- **What's wrong:** exclusion-02 was reworded twice, from *"Keys for the coding
  agent that builds mutation edits"* to *"Checking for keys that the coding
  agent which builds mutation edits needs"* to *"Warning about, or stopping for,
  a missing key that the coding agent which builds mutation edits needs"*. Both
  continued runs kept `do-not-read-coding-agent-keys`: *"The change does not
  read keys for the coding agent which builds mutation edits."* A fresh run on
  the final text derived `no-warning-or-stop-for-mutation-edit-key`, which is
  right. As in #334's instance, the rewording was the sanctioned fix and
  `--continue` silently undid it.
- **Why I didn't act:** decomposition is outside #398.
- **Drafted fix:** file the 2026-09-22 draft as written, as a sub-issue of #181,
  adding to its body: *"Second instance at #398's Gate 1: an exclusion reworded
  twice kept the run-1 obligation word for word on both continued runs, and a
  fresh run derived the right one (`dogfood-logs/398-gate1-run{2,3,4-diagnostic}/`)."*
  If it was in fact filed under another title, add that sentence as a comment
  instead.
- **Status:** **filed 2026-10-22 as #400**, with both instances, approved by the owner at #398 Gate 1

### [2026-10-22] The empty `output.log` points at the Google Drive folder, not at live calls
- **Kind:** defect (working procedure, not the tool)
- **Found during:** #398, Gate 1
- **Where:** `CLAUDE.md`, *Dogfooding — the review gates*, the `output.log` paragraph
- **Severity:** nice-to-have
- **What's wrong:** three `decompose` runs in this gate wrote zero-byte logs.
  Each was redirected straight into `dogfood-logs/` and each made live calls; each
  identical re-run, which replayed, wrote a full log. A fourth run that made 13
  live calls but was redirected into `$TMPDIR` wrote 4,600 bytes. The checkout
  lives under `~/GoogleDrive/`. I believe a long-running write into the synced
  folder is what loses the file; one clean comparison is suggestive, not proof.
  CLAUDE.md currently says the live-call explanation was tested and ruled out,
  which these four runs complicate.
- **Why I didn't act:** CLAUDE.md is outside #398.
- **Drafted fix:** replace the paragraph's last two sentences with: *"Redirect
  into `$TMPDIR` and copy the file in afterwards. At #398's Gate 1, three runs
  redirected straight into `dogfood-logs/` (inside the Google Drive folder) came
  back empty, all on runs making live calls, and a live run redirected into
  `$TMPDIR` did not."*
- **Status:** done, 2026-10-22 — CLAUDE.md now says to redirect into `$TMPDIR` and copy in

### [2026-10-22] Decision: leave litellm's own `.env` search switched on
- **Kind:** decision
- **Found during:** #398, Gate 1 planning
- **Where:** `.venv/lib/python3.10/site-packages/litellm/__init__.py:26`
- **Severity:** nice-to-have
- **What's wrong:** litellm calls `load_dotenv()` at import unless
  `LITELLM_MODE` is something other than `DEV`, searching upward from its own
  install. #398 adds loading from the working directory but leaves that search
  in place, so for a copy of the tool installed inside a checkout that has its
  own `.env`, a key missing from the project's `.env` can still be filled from
  the checkout's. Both loads leave existing variables alone, and ours runs
  first, so the project's values always win.
- **Recommendation:** leave it. Setting `LITELLM_MODE=PRODUCTION` would turn
  the search off, but the mode is read in about fifty litellm modules, including
  `cost_calculator.py`, so it changes far more than `.env` loading.
  **Rejected alternative:** set it from the CLI before litellm is imported.
- **Status:** decided 2026-10-22 by the owner at #398 Gate 1: leave it

### [2026-10-22] The pair judge says no test catches a defect that two tests demonstrably catch
- **Kind:** filing
- **Found during:** #398, Gate 2, run 1
- **Where:** `src/acceptance/defects/pair_mapping.py` (pair judgement);
  `dogfood-logs/398-gate2-run1/`, run `fa81be2b2dc8c191`
- **Severity:** should-fix
- **What's wrong:** defect `startup-warning-omits-embedding-model-when-no-embedding-fn`
  (the startup warning skips the embedding model when the client was built
  with no embedding function) had all 78 of its pairs put to the model, and
  none was judged to catch it, so `startup-warns-missing-model-keys` was rated
  partially supported. Two tests catch it: with that check disabled,
  `tests/test_env_and_keys.py::test_record_mode_names_every_configured_models_missing_key`
  (asserts `VOYAGE_API_KEY` for `voyage/voyage-3.5-lite` on a client built with
  no embedding function) and `::test_the_cli_warns_at_startup_then_stops_before_the_first_live_call`
  (asserts the same warning through `main`) both fail. I planted it and ran them.
- **Why I didn't act:** pair judgement is outside #398.
- **Drafted fix:** file as a sub-issue of #183, the evidence-judgement umbrella:

  > **The pair judge says no test catches a defect that two tests demonstrably catch**
  >
  > Child of #183. Found at #398's Gate 2, run `fa81be2b2dc8c191`
  > (`dogfood-logs/398-gate2-run1/`).
  >
  > Defect `startup-warning-omits-embedding-model-when-no-embedding-fn`: the
  > startup warning skips the embedding model when the client is built with no
  > embedding function. All 78 pairs were put to the model; none was judged to
  > catch it, and `startup-warns-missing-model-keys` was rated partially
  > supported.
  >
  > `test_record_mode_names_every_configured_models_missing_key` builds exactly
  > that client and asserts the embedding model's key is named;
  > `test_the_cli_warns_at_startup_then_stops_before_the_first_live_call` asserts
  > the same warning through `main`. With the check disabled on that path, both
  > fail. The run's own injected edit for this defect changed no behaviour and
  > was correctly not counted, so the judge was not misled by a run result; it
  > answered the pairs wrongly on its own.
  >
  > This is a false negative that turns a gate red, the opposite of the
  > misleading direction, but it still prescribes a test that already exists.
  >
  > **It survives the recommended test.** Run 2 (`38a9481d190f816a`,
  > `dogfood-logs/398-gate2-run2/`) added
  > `test_a_client_on_the_default_embedding_path_names_the_embedding_models_key`,
  > built to run 1's recommendation word for word: a RECORD client with
  > `embedding_model` set and no `embedding_fn`, asserting the embedding model's
  > key is named. It fails when the check is disabled on that path. It too was
  > judged not to catch the defect, and run 2 recommended the same test again.
  >
  > **Acceptance:** a regression case holds this defect and these two tests, and
  > the judge marks at least one of them as catching it.
- **Status:** filed as #401 under #183, 2026-10-22

### [2026-10-22] Defect enumeration finds "no plausible defect" where flipping one argument breaks the obligation
- **Kind:** filing
- **Found during:** #398, Gate 2, run 1
- **Where:** defect enumeration; `dogfood-logs/398-gate2-run1/`, run `fa81be2b2dc8c191`
- **Severity:** should-fix
- **What's wrong:** for `env-vars-take-precedence-over-dotenv` ("a variable
  already set in the environment keeps its value over the one in `.env`") the
  enumerator returned none, reasoning: *"The diff explicitly loads `.env` with
  `override=False`, which is the mechanism that preserves any already-set
  environment variable … So there is no plausible static defect."* It described
  why the delivered code is right instead of how it could be wrong. Changing
  `override=False` to `override=True` breaks the obligation, and
  `test_a_variable_already_set_wins_over_the_env_file` fails on it (I planted
  it). The obligation is then reported "no plausible defect — test evidence is
  not obtainable here", although the test exists.
- **Why I didn't act:** enumeration is outside #398.
- **Drafted fix:** file as a sub-issue of #183:

  > **Defect enumeration finds "no plausible defect" where flipping one argument breaks the obligation**
  >
  > Child of #183. Found at #398's Gate 2, run `fa81be2b2dc8c191`
  > (`dogfood-logs/398-gate2-run1/`).
  >
  > Obligation `env-vars-take-precedence-over-dotenv`. The enumerator declined:
  > *"The diff explicitly loads `.env` with `override=False`, which is the
  > mechanism that preserves any already-set environment variable … So there is
  > no plausible static defect in the shown changes."* That is an argument that
  > the code is correct, which is not the enumerator's question. The one-token
  > edit `override=True` breaks the obligation, and the delivered test
  > `test_a_variable_already_set_wins_over_the_env_file` fails on it.
  >
  > The obligation is then reported "test evidence is not obtainable here",
  > which reads as a limit of the tool rather than as a missed defect. Close to
  > #270 (an obligation true by construction earns a test for a defect that
  > cannot exist), from the other side: here the defect can exist and is
  > declared impossible.
  >
  > **Acceptance:** a regression case holds this obligation and diff, and at
  > least one defect is enumerated for it.
- **Status:** filed as #402 under #183, 2026-10-22

### [2026-10-22] #376 gains an instance: the only test file of a change is rated `separable`
- **Kind:** filing (comment on #376)
- **Found during:** #398, Gate 2, run 1
- **Where:** `dogfood-logs/398-gate2-run1/`, run `fa81be2b2dc8c191`
- **Severity:** nice-to-have
- **Drafted fix:** comment on #376 (a test file cited as evidence for an
  obligation is reported as a separable unrequested change):

  > Another instance at #398's Gate 2, run `fa81be2b2dc8c191`
  > (`dogfood-logs/398-gate2-run1/`). `tests/test_env_and_keys.py` is the only
  > test file in the change and is cited as evidence by eight of the twelve
  > obligations, yet it is rated `[separable]`: *"The obligations ask for the
  > behavior, but they do not require this specific test artifact set or its
  > breadth."*
- **Status:** filed as a comment on #376, 2026-10-22

### [2026-10-22] A dependency the delivered code imports is rated a `separable` unrequested change
- **Kind:** filing
- **Found during:** #398, Gate 2, run 1
- **Where:** unrequested-change disposition; `dogfood-logs/398-gate2-run1/`
- **Severity:** nice-to-have
- **What's wrong:** declaring `python-dotenv` in `pyproject.toml` was rated
  `[separable]`: *"they do not require introducing this specific dependency or
  changing packaging metadata."* `cli.py::load_env_file` imports `dotenv`
  directly, so the declaration is what makes an install correct; without it
  the code works only because litellm happens to depend on the same package.
- **Why I didn't act:** disposition judgement is outside #398.
- **Drafted fix:** file as a sub-issue of #185, the findings and verdict umbrella:

  > **A dependency the delivered code imports is rated a `separable` unrequested change**
  >
  > Child of #185. Found at #398's Gate 2, run `fa81be2b2dc8c191`
  > (`dogfood-logs/398-gate2-run1/`).
  >
  > The change adds `python-dotenv` to `pyproject.toml`'s dependencies. The
  > disposition is `separable`: *"they do not require introducing this specific
  > dependency or changing packaging metadata."* But the same change adds
  > `from dotenv import load_dotenv` in `cli.py::load_env_file`, the function
  > that delivers the mandate's first requirement. A dependency the delivered
  > code imports is in service of that code by construction; reverting it alone
  > leaves the code relying on another package's dependencies.
  >
  > Related: #375 (a backward-compatible parameter that delivers an obligation
  > is rated a risky unrequested change), the same failure to follow a change
  > to the code that needs it.
  >
  > **Acceptance:** a declaration of a package the change's own code imports is
  > `in_service` of the obligations that code addresses.
- **Status:** filed as #403 under #185, 2026-10-22

### [2026-10-23] One obligation contains another whole and adds a clause
- **Kind:** filing
- **Found during:** #405, Gate 1 runs 2 and 3
- **Where:** `src/acceptance/requirement/` decomposition; run `4fe56787714b80f4`
  (`dogfood-logs/405-gate1-run3/`)
- **Severity:** nice-to-have
- **What's wrong:** the sentence "Each run prints … the names of the
  environment variables passed to the tests; it never prints their values"
  yields `print-env-var-names` ("Each test run prints the names of the
  environment variables passed to the tests") and `hide-env-var-values` ("Each
  test run prints the names of the environment variables passed to the tests,
  while hiding their values"). The second contains the first and adds one
  clause, so the names requirement is stated twice.
- **Why I didn't act:** decomposition is outside #405.
- **Drafted fix:** a comment on #277 (one requirement yields two obligations
  stating the same property, differing only in voice), not a new issue:

  > A related shape, found at #405's Gate 1 (run `4fe56787714b80f4`,
  > `dogfood-logs/405-gate1-run3/`): not a restatement in another voice, but
  > containment. `hide-env-var-values` reads "Each test run prints the names of
  > the environment variables passed to the tests, while hiding their values",
  > which is the whole of its sibling `print-env-var-names` plus one clause. The
  > second obligation should state only that values are never printed. It held
  > across two runs with `--continue`, so it is not run-to-run noise.
- **Status:** filed (#277 comment, approved 2026-10-23). Note: run 4 (`09cb6b6fd9b02ac6`), after an unrelated edit
  to the task file, re-derived this requirement and produced
  `never-print-env-var-values`, which states only the values clause. So it
  held across two runs and then cleared.

### [2026-10-23] A clause gets no obligation; its slot carries a restatement of a sibling
- **Kind:** filing
- **Found during:** #405, Gate 1 run 4
- **Where:** `src/acceptance/requirement/` decomposition; run `09cb6b6fd9b02ac6`
  (`dogfood-logs/405-gate1-run4/`)
- **Severity:** should-fix
- **What's wrong:** "the tool then runs up to that many" has no obligation.
  `per-copy-database-selection` restates `env-var-identifies-test-copy` plus
  its purpose clause instead.
- **Why I didn't act:** decomposition is outside #405.
- **Drafted fix:** a comment on #386 (a listed item gets no obligation, and its
  id carries a duplicate of another obligation's text):

  > A second instance, in prose rather than a list, at #405's Gate 1 (run
  > `09cb6b6fd9b02ac6`, `dogfood-logs/405-gate1-run4/`). The requirement: "When
  > setting the test command, the user may say how many copies can safely run
  > at once; the tool then runs up to that many, and tells each copy which one
  > it is through an environment variable, so that a project can give each copy
  > its own database." Four obligations came back. None states "the tool runs
  > up to that many copies at once"; `test-command-parallel-copies-limit` only
  > says the configuration includes the limit. The fourth,
  > `per-copy-database-selection`, restates `env-var-identifies-test-copy` and
  > adds the purpose clause. So a real behaviour is lost and its place is taken
  > by a duplicate, which is #386's shape.
- **Status:** filed (#386 comment, approved 2026-10-23).

### [2026-10-23] An enumerated defect is the code's documented design, not a violation
- **Kind:** filing
- **Found during:** #405, Gate 2 run 1 (`18c717ef086fedb2`, `dogfood-logs/405-gate2-run1/`)
- **Where:** defect enumeration; `src/acceptance/execution/sandbox.py::_collect_in_workspace`
- **Severity:** should-fix
- **What's wrong:** `pytest-collected-tests-match-requested-tests` was rated
  partially supported because one enumerated defect,
  `collection-file-not-read-on-failure`, went uncaught. That "defect" is the
  documented design: when a joint collection fails, the partial list is
  discarded and files are admitted one at a time, because a set must collect
  jointly or the run dies.
- **Why I didn't act:** defect enumeration is outside #405. Owner agreed to
  attribute it, 2026-10-23.
- **Drafted fix:** a comment on #283 (a prescribed test's target defect does
  not always violate the obligation):

  > Another instance at #405's Gate 2 (run `18c717ef086fedb2`,
  > `dogfood-logs/405-gate2-run1/`). Obligation
  > `pytest-collected-tests-match-requested-tests`; enumerated defect
  > `collection-file-not-read-on-failure`: "if pytest exits nonzero … the code
  > falls back to an empty collected set instead of preserving the collected
  > names it did obtain". That is `_collect_in_workspace`'s documented design:
  > a joint collection that fails says nothing about which ids collect
  > *together*, so it retries file by file. Implementing the "fix" would admit
  > ids that kill the run. The obligation is met either way, and the rating
  > dropped to partially supported on a defect that is not one.
  >
  > Run 2 (`0cf1a8e59e50a913`, `dogfood-logs/405-gate2-run2/`) repeated it and
  > added an inverted one. Obligation
  > `add-only-test-selection-plugin-and-cache-options` says the tool adds only
  > the tests, its plugin, and the listing/cache options. The change removed
  > `--no-header` to satisfy exactly that. The enumerated defect: "the
  > test-command builder can omit the `--no-header` option", with the
  > recommendation "a correct implementation must include `--no-header`". The
  > defect was built from the diff's removed line and contradicts the
  > obligation it is filed under.
- **Status:** filed (#283 comment, approved 2026-10-23).

### [2026-10-23] A test asserting the whole output by equality is judged not to catch an extra-output defect
- **Kind:** filing
- **Found during:** #405, Gate 2 run 3 (`a177c6062ee33dc7`, `dogfood-logs/405-gate2-run3/`)
- **Where:** evidence judgement (static pair judge)
- **Severity:** should-fix
- **What's wrong:** `run-tests-with-exact-command` stayed partially supported
  because `extra-flags-added-to-user-command` ("the test-command path can
  append extra pytest options beyond …") was judged uncaught by every mapped
  test. Two mapped tests compare the entire command string with `==`, so any
  extra flag fails them. The same run's injection reports `[killed, NOT
  COUNTED]` for that defect: the edit was caught, but verification is off, so
  the static verdict stands.
- **Why I didn't act:** evidence judgement is outside #405.
- **Drafted fix:** file as a sub-issue of #183 (evidence judgement):

  > **An exact-equality assertion is judged not to catch an "extra content"
  > defect**
  >
  > Child of #183. Found at #405's Gate 2, run `a177c6062ee33dc7`
  > (`dogfood-logs/405-gate2-run3/`).
  >
  > Defect `run-tests-with-exact-command/extra-flags-added-to-user-command`:
  > the built command gains pytest options beyond the allowed ones. Mapped
  > tests `test_the_command_gets_only_the_plugin_the_cache_switch_and_the_tests`
  > and `test_listing_tests_adds_only_collect_only_to_that` assert
  > `command == "<the exact expected string>"`. Any appended flag makes them
  > fail, yet both pairs were judged not to kill the defect. The run's own
  > injection killed it (`[killed, NOT COUNTED]`, uncounted only because edit
  > verification is off), so the static verdict contradicts an observation
  > the review already holds.
  >
  > **Acceptance:** a test whose assertion is equality with a fixed expected
  > value is judged to kill a defect that adds content to that value.
- **Status:** filed as #406, sub-issue of #183 (approved 2026-10-23).

### [2026-10-23] A recommendation prescribes, assertion for assertion, a test already mapped
- **Kind:** filing
- **Found during:** #405, Gate 2 run 4 (`4907b8a4e90e2e8a`, `dogfood-logs/405-gate2-run4/`)
- **Where:** evidence judgement / recommendation
- **Severity:** should-fix
- **What's wrong:** `print-test-command-each-run` is partially supported, and
  its recommendation's four required assertions (no saved command, capture
  stderr, the interpreter plus `-m pytest` and "locked down", the
  variable-names line) are exactly those of the mapped test
  `test_check_with_no_command_runs_locked_down_and_says_so`.
- **Why I didn't act:** outside #405.
- **Drafted fix:** a comment on #225 (a rating falls as its evidence improves,
  and the recommendation prescribes a test already in the strength call's own
  mapped set):

  > Another instance at #405's Gate 2. Run 3 (`a177c6062ee33dc7`) recommended
  > a test for `print-test-command-each-run` asserting the locked-down command
  > line and the variable-names line. That test was written as
  > `test_check_with_no_command_runs_locked_down_and_says_so`; run 4
  > (`4907b8a4e90e2e8a`) maps it to the obligation, keeps the rating at
  > partially supported, and recommends it again with the same four required
  > assertions (`acceptance recommendation --criterion
  > print-test-command-each-run`). Followed literally, the gate cannot close.
- **Status:** filed (#225 comment, approved 2026-10-23).

### [2026-10-23] A change the delivered code needs at run time is rated `separable`
- **Kind:** filing
- **Found during:** #405, Gate 2 run 1 (`18c717ef086fedb2`)
- **Where:** unrequested-change disposition; `src/acceptance/mutation/workspace.py`
- **Severity:** should-fix
- **What's wrong:** linking `.venv` into the copies where broken code is
  tested was rated `[separable]`: "they do not require this specific
  workspace-linking strategy". Without it the user's command names an
  interpreter that does not exist in the copy, and `use-project-dependencies`
  fails there. The disposition judged the mechanism, not whether an obligation
  needs it.
- **Why I didn't act:** disposition judgement is outside #405. Owner agreed
  to attribute it, 2026-10-23.
- **Drafted fix:** a comment on #375 (a backward-compatible parameter that
  delivers an obligation is rated a risky unrequested change):

  > Same failure at #405's Gate 2 (run `18c717ef086fedb2`,
  > `dogfood-logs/405-gate2-run1/`), rated `separable` this time. The change
  > links `.venv` into the copies where mutants run; the reason given is that
  > the obligations "do not require this specific workspace-linking strategy".
  > But without some way for the copy to reach the project's interpreter,
  > `use-project-dependencies` is false in every copy. "Not this specific
  > mechanism" is true of every implementation, so it cannot be what decides
  > `separable`.
- **Status:** filed (#375 comment, approved 2026-10-23).

### [2026-10-23] Two sandbox tests leave the network block installed in the suite's own process
- **Kind:** defect
- **Found during:** #405, full suite after Gate 2 run 1
- **Where:** `tests/test_execution_sandbox.py:192` and `:485`
- **Severity:** should-fix
- **What's wrong:** both call `netblock.pytest_configure(_Config())` directly,
  which runs `install_network_block()` in the pytest process and never undoes
  it. Every test that runs afterwards has `socket.create_connection` replaced.
  It surfaced as an order-dependent failure of a #405 test that inspected the
  process's own socket functions.
- **Why I didn't act:** predates #405; the #405 test was corrected instead.
- **Drafted fix:** in both tests, `monkeypatch.setenv(netblock.ALLOW_NETWORK_VAR,
  "1")` (added by #405) so the call under test skips the block, which neither
  test is about; or `monkeypatch.setattr` the four `socket` attributes so they
  are restored at teardown.
- **Status:** filed as #409, sub-issue of #184 (approved 2026-10-23); next task.

### [2026-10-24] One requirement yields three obligations for one opt-in setting, unmerged
- **Kind:** filing
- **Found during:** #414, Gate 1 run 3
- **Where:** `requirement/linking.py` (duplicates not merged); decomposition of task-04
- **Severity:** nice-to-have
- **What's wrong:** one paragraph stating an opt-in run setting yielded `batch-api-opt-in`, `batch-setting-in-run-config` and `batch-setting-enableable-by-scripts`; the third restates the first two, and linking left all three.
- **Why I didn't act:** already tracked by #273 (an explicit obligation restating another explicit obligation is not reconciled); this adds a case.
- **Drafted fix:** a comment on #273:

  > Another case at #414's Gate 1 run 3 (run `8e2df00902e66524`,
  > `dogfood-logs/414-gate1-run3/`). One paragraph, "A run can opt in to
  > sending its model calls through the Message Batches API. The setting
  > belongs to the run's configuration and is off by default ... Benchmark
  > scoring and experiment scripts can switch it on", yielded three explicit
  > obligations: `batch-api-opt-in`, `batch-setting-in-run-config` and
  > `batch-setting-enableable-by-scripts`. The third states nothing the first
  > two do not: a setting on the run configuration is what lets a script
  > switch it on. Linking merged none of them. Same requirement, so #277
  > (two obligations differing only in voice) is close too.
- **Status:** filed (#273 comment, approved 2026-10-24).

### [2026-10-24] Decide: key reused defect sets on the definitions they cite, not on whole diff hunks
- **Kind:** decision (with a drafted filing)
- **Found during:** cost investigation of the job_search repo's #6 Gate 2 runs 3 and 4, 2026-10-24
- **Where:** `src/acceptance/defects/enumeration.py::region_digests_for`, `::_key`
- **Severity:** should-fix
- **What's wrong:** a stored defect set is reused only when the digest of every
  diff hunk it cites is unchanged. A file that is new on the branch is one hunk,
  so any edit anywhere in it re-lists the defects of every obligation that cites
  it. Re-listed defects come back worded differently, and the defect's wording
  is part of the identity a defect/test verdict is reused on
  (`pair_mapping.py::defect_text`), so every pair under them is judged again.
  Measured in `job-search-system-of-record/.acceptance/ledger/`: run 3
  (`3400de37130eee87`) reused 11 of 37 defect sets and run 4
  (`b6a86b44f3a99954`) 14 of 37, every one of them an empty set; neither reused
  a single one of its 1,951 and 1,420 pair verdicts, though only 2 of 57 and 1
  of 73 tests had changed source. In run 4, 22 of the 23 re-listed sets cite
  `api/app/routes/entities.py#0`, the one hunk that is that whole 501-line new
  file; the round between runs 3 and 4 moved 65 lines out of it.
- **Why I didn't act:** it changes a stage's reuse rule, which is a design
  decision, and it moves that stage's carry key.
- **Recommendation:** digest the enclosing definitions a defect set cites, using
  `change/context.py`'s existing enclosing-definition lookup, and keep the hunk
  digest only for changes outside any definition. Run 4's round would then have
  left most sets reusable; run 3's 376-line edit would still, legitimately,
  force most to be re-listed. **Rejected alternative:** show the model the prior
  run's defects when re-listing, so the wording stays stable and pair verdicts
  match. It cuts cost further but anchors the listing on the earlier answer,
  which is the same drift toward the already-covered that the stage's
  never-shown-a-test rule exists to prevent.
- **Drafted fix:** child of #184 (determinism and reproducibility). Title:
  "Reused defect sets are invalidated by any edit to the diff hunk they cite, so a new file re-lists everything". Body:
  > `--continue` reuses a stored defect set only while every diff hunk it cites
  > has an unchanged digest (`defects/enumeration.py::region_digests_for`). A
  > file new on the branch is a single hunk, so any edit to it re-lists every
  > obligation's defects that cite it. The re-listed defects are worded
  > differently, and `pair_mapping.py::defect_text` is part of a pair verdict's
  > reuse identity, so no pair verdict under them is reused either.
  >
  > On the job_search repo's #6 Gate 2, runs 3 and 4 reused no pair verdict
  > (0 of 1,951; 0 of 1,420) although only 2 and 1 tests had changed source.
  > In run 4, 22 of 23 re-listed sets cite `api/app/routes/entities.py#0`,
  > the whole of a 501-line new file. Each round cost $7–8.
  >
  > ## Change
  > Key the reuse check on the digests of the enclosing definitions a set
  > cites (`change/context.py` already finds them), falling back to the hunk
  > digest only for changes outside any definition.
  >
  > ## Acceptance
  > - An edit to one function in a new file leaves reusable every defect set
  >   that cites only other functions in that file.
  > - An edit inside a function a set cites still re-lists that set.
  > - A second `check --continue` over a round that edits one function in a
  >   multi-function new file reuses the pair verdicts of the untouched sets.
- **Status:** filed as #421, sub-issue of #184 (approved 2026-10-24).

### [2026-10-24] Mutation descriptors are never reused across runs, and are paid for while their results cannot raise a tier
- **Kind:** filing
- **Found during:** cost investigation of the job_search repo's #6 Gate 2 runs 3 and 4, 2026-10-24
- **Where:** `src/acceptance/pipeline.py` (the mutation step, which receives no
  prior run); `src/acceptance/mutation/descriptor.py`; `src/acceptance/change/context.py::_scan_callers`
- **Severity:** should-fix
- **What's wrong:** two things. First, the earlier run's ledger reaches only
  defect listing and pair judging, so mutation descriptors can only replay a
  byte-identical request. That request shows line numbers as they are now and
  the changed code's callers across every `.py` file, tests included, so a code
  edit above a region or a new test calling the function changes it. Runs 3 and
  4 made 83 and 80 live descriptor calls, $2.77 and $2.55. Second, with
  `verify_edits` off (the default), the comment in `pipeline.py` says no observed
  result reaches the defect-killed tier and every defect still goes to the
  static judge. If so, that spend cannot change any rating today.
- **Why I didn't act:** out of scope for an investigation; whether to skip the
  stage while `verify_edits` is off is the owner's call.
- **Drafted fix:** child of #183 (evidence judgement). Title: "Mutation
  descriptors are rebuilt on every run, and run even when their results cannot
  count". Body:
  > On the job_search repo's #6 Gate 2, the mutation descriptor stage cost
  > $2.77 (run 3, 83 calls) and $2.55 (run 4, 80 calls), about a third of each
  > run. Two problems:
  >
  > 1. **Nothing reuses them.** `pipeline.py` hands the continued run's ledger
  >    to defect listing and pair judging only. A descriptor replays only when
  >    its request is byte-identical, and the request carries current line
  >    numbers and every caller of the region, test files included
  >    (`change/context.py::_scan_callers`), so adding a test or editing code
  >    above the region rebuilds it.
  > 2. **They may buy nothing.** With `verify_edits` off, no observed result
  >    reaches `defect-killed`, and every defect still goes to the static judge.
  >
  > ## Change
  > - Skip building descriptors when `verify_edits` is off, recording in the
  >   review that tests were not run and why (the existing
  >   `ExecutionDecision`), unless the run's other uses of the attempts are
  >   shown to change a rating.
  > - When they do run, reuse a descriptor through the ledger while the
  >   defect's text and the source of its regions are unchanged, with line
  >   numbers re-anchored rather than part of the key.
  >
  > ## Acceptance
  > - With `verify_edits` off, a review makes no mutation descriptor call, and
  >   its report says tests were not run against injected defects.
  > - With it on, a `check --continue` round that only adds tests rebuilds no
  >   descriptor.
- **Status:** filed as #422, sub-issue of #183 (approved 2026-10-24).

### [2026-10-24] Implementation coverage is re-judged when only tests change, because its request includes test hunks
- **Kind:** filing
- **Found during:** cost investigation of the job_search repo's #6 Gate 2 runs 3 and 4, 2026-10-24
- **Where:** `src/acceptance/coverage/classify.py::classify_coverage`
- **Severity:** nice-to-have on cost, should-fix on stability
- **What's wrong:** coverage is one call for all obligations, carrying
  `diff_block(change_set)`, the whole diff with test files included. Adding a
  test changes the request, so every obligation's implementation coverage is
  judged again with no code change behind it, and can drift. Defect listing
  already strips tests before its call (`enumeration.py::non_test_changes`).
  The call itself is cheap, about $0.16 a run.
- **Why I didn't act:** out of scope for an investigation; it changes a stage's
  request, so the stage must be re-recorded.
- **Drafted fix:** child of #185 (findings model, verdict and presentation).
  Title: "Implementation coverage is re-judged when only tests change". Body:
  > `coverage/classify.py::classify_coverage` sends the whole diff, test files
  > included. Implementation coverage asks whether the code addresses each
  > obligation, so a test hunk is not evidence for it, but adding one changes
  > the request and re-judges every obligation. That costs little (about $0.16
  > a run on the job_search repo's #6) but lets a coverage status move with no
  > code change behind it.
  >
  > ## Change
  > Pass `non_test_changes(change_set)` to the coverage stage, as defect
  > listing already does, for every obligation except one whose deliverable
  > is itself a test (a regression test, a measurement harness). Those need
  > the test hunks, since the test is the code that addresses them, and go
  > in a call of their own.
  >
  > ## Acceptance
  > - A round that changes only test files replays the coverage call for
  >   every obligation whose deliverable is not a test.
  > - An obligation whose deliverable is a test can still be rated addressed
  >   on the test hunk that delivers it.
- **Status:** filed as #423, sub-issue of #185 (approved 2026-10-24).

### [2026-10-24] Amend #385 and DR-379: the fallback judge becomes Claude Sonnet 5.5
- **Kind:** filing (resolves a decision)
- **Found during:** cost investigation, 2026-10-24
- **Where:** #385's issue body; `docs/DR-379-jev-m5.2.md`
- **Severity:** should-fix
- **What's wrong:** #385, which wires Jev into the pipeline as the
  defect/test judge, names GPT-5.4 Mini as the fallback for the cases Jev is
  unsure of. #412 moved model calls off OpenAI. The rule also reads Mini's
  probability of "yes" from OpenAI's token probabilities, which I believe
  Anthropic's API does not return.
- **Decision:** the owner, 2026-10-24: the fallback is Claude Sonnet 5.5, for
  now, matching the default model. Recorded here; the DR is amended when this
  is approved.
- **Drafted fix:**
  1. Edit #385's body. Replace the third "What changes" bullet with:
     > - Cases in between go to Claude Sonnet 5.5 (owner's decision,
     >   2026-10-24, after #412 moved model calls off OpenAI), one case per
     >   call, with the requirement text, the original code and the defect
     >   description. Sonnet answers yes or no, schema-constrained; no token
     >   probability is read. With no usable answer, Jev's probability decides
     >   at 0.5.

     Replace "Mini's token probabilities need recording too; `llm.py` stores
     neither today." with "Jev's probability is recorded with its call so a
     replay reproduces the decision." Retitle to "Replace the shipped defect
     judge with Jev, then Sonnet for the cases Jev is unsure of". Add to
     Acceptance: "The fallback's share of judgements and its cost are reported
     with the priced review, since Jev-then-Sonnet was never measured in
     DR-379."
  2. Add an amendment section to `docs/DR-379-jev-m5.2.md`: "**Amended
     2026-10-24.** The fallback is Claude Sonnet 5.5, not GPT-5.4 Mini, after
     #412. Sonnet gives a yes/no answer rather than a probability. The
     held-out figures above were measured with Mini and are not re-measured
     here; #385's benchmark acceptance item is the check."
- **Status:** done 2026-10-24: #385 edited as drafted and DR-379 amended (approved 2026-10-24).

### [2026-10-24] A defect judge asserts a defect "already present" from a slice of a prompt that rules it out
- **Kind:** filing
- **Found during:** #310, Gate 2 run 1 (`c25e896ecec51ca1`, `dogfood-logs/310-gate2-run1/`)
- **Where:** evidence judgement (mutation descriptor, "Defects the delivered code already has")
- **Severity:** should-fix
- **What's wrong:** defect
  `scope-exclusion-bullets-become-absence-obligations/prompt-positive-reframing-still-possible`
  was reported as already present: "Nothing visible requires one obligation per
  bullet or forbids merging or dropping bullets". Neither is a defect. Dropping
  is impossible: the prompt says every bullet "is `yielded`, and produces EXACTLY
  ONE obligation", about 50 lines above the region the judge was shown, and the
  code rejects a response that leaves any requirement undisposed (M1.2.r2).
  Merging a duplicated exclusion is wanted (owner, 2026-10-24) and happens later,
  in linking. The claim lands in a section marked "needs human review", so it
  stops a gate. In
  the same run, the reason for `description-wording-left-to-model` degenerated
  into a dozen repeated sentences ("No repair is offered beyond this.Reporting
  defective as required.…").
- **Why I didn't act:** evidence judgement is outside #310.
- **Drafted fix:** file as a sub-issue of #183 (evidence judgement):

  > **A defect is asserted "already present" from a region that omits the text
  > ruling it out**
  >
  > Child of #183. Found at #310's Gate 2, run `c25e896ecec51ca1`
  > (`dogfood-logs/310-gate2-run1/`).
  >
  > The mutation descriptor is shown only the regions offered for a defect. For
  > `prompt-positive-reframing-still-possible` it was shown lines 288-307 of the
  > decomposition prompt and concluded that nothing stops a scope-exclusion
  > bullet being dropped or merged with a sibling. Dropping cannot happen: lines
  > 238-240 of the same prompt require an obligation per bullet, and
  > `RequirementDisposition` validation rejects a response that drops a
  > requirement. Merging a duplicated exclusion is intended and is done later by
  > `requirement/linking.py`, so it is not a defect either. The "already present"
  > claim is then reported under "Defects the
  > delivered code already has … needs human review", which stops a gate on a
  > claim the repository refutes.
  >
  > Related: #357 (a defect whose defective behaviour satisfies its own
  > criterion is confirmed as already present).
  >
  > **Acceptance:** a defect is not reported as already present when text outside
  > the offered region, in the same file, states the expected behaviour — either
  > the judge sees enough of the file to know, or a claim made from a partial
  > view is labelled as such rather than as a finding.
- **Status:** filed 2026-10-25 as #424, a sub-issue of #183.

### [2026-10-24] Decision: add the `anthropic` SDK to send Message Batches
- **Kind:** decision
- **Found during:** #414, Gate 1
- **Where:** `pyproject.toml`; `src/acceptance/llm.py::_live_call`
- **Severity:** blocker (for #414)
- **What's wrong:** every live call goes through `litellm.completion`. litellm
  1.106.3 (the pinned version) can retrieve an Anthropic batch but has no path
  to create one. The `anthropic` SDK is not installed in `.venv`.
- **Why I didn't act:** a new dependency is the owner's call.
- **Drafted fix:** recommended: add `anthropic` (the official SDK) and use
  `client.messages.batches.create / retrieve / results` only for batched
  calls. Direct calls stay on litellm. Rejected alternative: raw `httpx` calls
  to `/v1/messages/batches`. That needs no new dependency, but it means
  hand-writing polling, result streaming and error types the SDK already has.
  Either way, the batch path must build the same native request litellm
  builds, with `response_format` becoming `output_config.format`, and must
  return content and usage in the same shape `_live_call` records today.
- **Status:** approved 2026-10-24; doing in #414.

### [2026-10-24] Decision: how concurrent calls are gathered into one batch
- **Kind:** decision
- **Found during:** #414, Gate 1
- **Where:** `src/acceptance/llm.py`, `src/acceptance/concurrency.py::map_calls`
- **Severity:** should-fix
- **What's wrong:** stages fan out through `map_calls`, which runs at most 8
  calls at once on threads, and each thread calls `ModelClient.complete`. A
  batch needs many requests submitted together. Pair mapping also runs in
  sequential rounds, and a descriptor's retry depends on its first answer, so
  no single stage-wide batch exists.
- **Why I didn't act:** design choice that sets the shape of the batch path.
- **Drafted fix:** recommended: when batching is on, `map_calls` lifts its
  limit of 8, and the client queues each cache miss instead of calling. When
  every waiting thread has queued (or a short quiet period passes), the queue
  goes out as one batch, and each thread gets its own result, matched by
  `custom_id` = request key. The stages do not change, and one round of pair
  mapping becomes one batch. Rejected alternative: a new batch API that each
  stage calls explicitly. That gives clearer batches, but every stage would
  have to change.
- **Status:** approved 2026-10-24; doing in #414.

### [2026-10-24] Decision: recorded `cost_usd` for a batched call is half the direct price
- **Kind:** decision
- **Found during:** #414, Gate 1
- **Where:** `src/acceptance/llm.py::_extract_usage`
- **Severity:** nice-to-have
- **What's wrong:** `cost_usd` comes from `litellm.completion_cost`, which
  prices a direct call. A batched call is billed at 50%.
- **Why I didn't act:** reporting spend per run is out of #414's scope, but
  the per-call figure is written into the recording, so it is touched anyway.
- **Drafted fix:** recommended: record half of litellm's figure for batched
  calls, next to the batch note, so the usage table stays honest. Rejected:
  record the direct price and leave the correction to later spend reporting.
- **Status:** approved 2026-10-24; doing in #414.

### [2026-10-24] Filing: Anthropic's docs confirm #324's mechanism
- **Kind:** filing
- **Found during:** #414, Gate 1
- **Where:** #324, where every stage sends a unique response schema and
  nothing caches
- **Severity:** should-fix
- **What's wrong:** #324 says "I believe the structured-output schema is part
  of the provider's cached prefix" and that this was never confirmed. On
  Claude it is now confirmed. Anthropic's structured-outputs page, read
  2026-10-24, says: "Changing the `output_config.format` parameter will
  invalidate any prompt cache for that conversation thread." litellm sends
  Sonnet 5.5's schema as that parameter. Worktree recordings of the
  `_Decomposition` calls match this: an identical 13,011-character opening,
  zero cached tokens on every call, and cache writes of 9,116–9,302 tokens
  that rise and fall with schema size.
- **Why I didn't act:** adds a finding to an existing issue.
- **Drafted fix:** comment on #324:
  > On Claude this is confirmed. Anthropic's structured-outputs docs say
  > changing `output_config.format` invalidates the prompt cache, and litellm
  > sends our schema as that parameter on Claude Sonnet 5.5. Recordings of
  > the requirement-derivation calls show an identical 13,011-character
  > opening with zero cache reads, and cache writes that follow schema size.
  > So per-call enums defeat caching on Claude as they were believed to on
  > OpenAI. Found during #414.
- **Status:** approved 2026-10-24; commented on #324 (issuecomment-6388306244).

### [2026-10-24] The token count that gates the cache marker uses OpenAI's tokenizer
- **Kind:** defect
- **Found during:** #414, Gate 1
- **Where:** `src/acceptance/llm.py::_count_tokens`
- **Severity:** nice-to-have
- **What's wrong:** `litellm.token_counter` falls back to tiktoken for
  `anthropic/claude-sonnet-5-5`. I believe it undercounts compared with
  Claude's tokenizer, so an opening just over the real minimum can be left
  unmarked. I have not measured the gap.
- **Why I didn't act:** #414 asks for the right minimums, not a new counter.
- **Drafted fix:** Anthropic ignores a breakpoint below the minimum and
  charges nothing for it, so mark any opening whose estimate is at least,
  say, 80% of the minimum. A wrong guess costs nothing either way.
- **Status:** approved 2026-10-24 as a later fix; not in #414.

### [2026-10-24] A sentence split into two claims with a shared subject aborts decomposition
- **Kind:** filing
- **Found during:** #385, Gate 1 runs 1 and 2 (`dogfood-logs/385-gate1-run{1,2}/`)
- **Where:** src/acceptance/requirement/summary.py:191 (`_rejection`), :269 (raise)
- **Severity:** should-fix
- **What's wrong:** The summary step must return each part of a paragraph as an
  exact quote. Given "Jev's probability that the test fails decides the pair on
  its own at 0.34 or more (the test fails) and at 0.24 or less (the test
  survives)", Claude Sonnet 5.5 split it into two claims and repeated the
  subject in the second. That part is not an exact quote, so the run stops with
  a SchemaValidationError and produces no decomposition at all. A second, fresh
  live call gave the same answer, so this is stable, not chance. The docstring's
  reason for not retrying ("with temperature and seed pinned ... would draw the
  same answer anyway") also no longer holds on Claude, which applies neither
  (#412, which moved model calls off OpenAI).
- **Why I didn't act:** out of scope for #385; the owner said to proceed past
  the broken gate.
- **Drafted fix:** filing, child of #181 (decomposition umbrella):
  > **Title:** Splitting one sentence into claims with a shared subject aborts
  > the whole decomposition
  >
  > `requirement/summary.py::decide_spans` requires every span to be an exact
  > substring of the paragraph and raises on the first one that is not. A
  > sentence joining two conditions under one subject ("X decides at A or more
  > and at B or less") is naturally split into two claims, and the model
  > repeats the subject in the second, so the run stops with no output. Seen
  > at #385's Gate 1, twice, on Claude Sonnet 5.5
  > (`dogfood-logs/385-gate1-run{1,2}/`).
  >
  > **Acceptance**
  > - A paragraph whose sentence joins two conditions under one subject
  >   decomposes without stopping, and both conditions reach the obligation set.
  > - A span that cannot be matched to the paragraph is recorded as an unusable
  >   answer naming the span, rather than ending the run.
- **Status:** open

### [2026-10-25] The report says "put to the model" for pairs Jev decided
- **Kind:** defect
- **Found during:** #385, test conversion
- **Where:** src/acceptance/report.py (`_pair_counts` and the line "pairs: N settled by the run, N put to the model, ...")
- **Severity:** nice-to-have
- **What's wrong:** Since #385, most pairs are decided by Jev alone and never reach the model, but the report still counts every judged pair as "put to the model". The number is right; the wording is wrong.
- **Why I didn't act:** wording only, and tests in tests/defects/test_pair_ranking.py pin the current string; better changed with the report's other wording.
- **Drafted fix:** say "put to the judges (N decided by Jev, M by the model)", reading `PairVerdict.judged_by`; update the two pinned strings.
- **Status:** open

### [2026-10-25] httpx is imported directly but only declared transitively
- **Kind:** decision
- **Found during:** #385, implementation
- **Where:** src/acceptance/jev.py (`_default_post`); pyproject.toml
- **Severity:** should-fix
- **What's wrong:** Jev is called with httpx, which the project gets only because litellm depends on it. A litellm release that dropped it would break Jev at run time.
- **Why I didn't act:** a dependency change is the owner's call, and #414 is editing the same dependency list.
- **Drafted fix:** recommend adding `"httpx>=0.28,<1"` to `dependencies`. Rejected alternative: the standard library's urllib, which needs no new line but means writing retries and JSON handling by hand.
- **Status:** open

### [2026-10-25] `run_check` cannot be given a Jev provider
- **Kind:** defect
- **Found during:** #385, test conversion
- **Where:** src/acceptance/cli.py (`run_check`)
- **Severity:** nice-to-have
- **What's wrong:** `run_review` and `classify_case` take `jev=`, but `run_check` does not, so a CLI-level test has to monkeypatch `pair_mapping.JevProvider` (tests/test_rerun.py does).
- **Why I didn't act:** test convenience only; no behaviour depends on it.
- **Drafted fix:** add `jev: JevProvider | None = None` to `run_check` and pass it through; drop the monkeypatch in tests/test_rerun.py.
- **Status:** open

### [2026-10-25] Two identical requests in flight at once record different answers
- **Kind:** filing
- **Found during:** #385, scoring the pipeline judge on DR-379's held-out cases
- **Where:** src/acceptance/llm.py (`ModelClient.complete`, `ModelClient.replay_or_run`)
- **Severity:** should-fix
- **What's wrong:** When two concurrent calls send the identical request, both miss the store, both go live, and the store keeps whichever answer is written last. The run that recorded used both answers; its replay serves one to both. Seen at #385: two mutants of youtube-dl bug 9 got Jev probabilities 0.74 and 0.71 live and 0.71 twice on replay. #385 fixes its own stage by asking each distinct question once; every other stage that issues calls through `concurrency.map_calls` is still exposed, and on Claude (which applies no seed or temperature, #412) two live answers to one request routinely differ.
- **Why I didn't act:** llm.py is shared with #414, which is changing the live-call path; out of scope for #385.
- **Drafted fix:** filing, child of #184 (determinism umbrella):
  > **Title:** Identical requests in flight together are recorded with different answers
  >
  > `ModelClient.complete` and `replay_or_run` read the store, call on a miss, then write. Two concurrent calls with the same request key both miss and both call, and the recording keeps the last answer written, so a recording run and its replay can disagree. Seen at #385 (`docs/experiments/jev/m385/FINDINGS.md`).
  >
  > **Acceptance**
  > - Two concurrent calls with the same request key cause one provider call, and both callers receive its answer.
  > - A run that records and its replay produce byte-identical review state when two stages' calls share a request key.
- **Status:** open

### [2026-10-25] A benchmark case run twice never produces byte-identical review state
- **Kind:** filing
- **Found during:** #414, Gate 2 (the batched offline run for acceptance item 1)
- **Where:** `src/acceptance/benchmark/runner.py:40`
- **Severity:** should-fix
- **What's wrong:** `run_case` writes the task text to a fresh `NamedTemporaryFile` on every run and passes that path to `run_check`, which records it as the review's `task_source.identifier`. Two runs of one case over the same recordings therefore differ in that field, and nothing else: at #414, a batched recording replayed twice through `run_case` differed only in `/var/folders/.../tmpjsowwg6z.md` versus `.../tmpppofto0w.md`; with the task at a fixed path the two replays were byte-identical (43,587 bytes).
- **Why I didn't act:** predates #414 and is outside its scope; #414 showed its own claim with a fixed path instead.
- **Drafted fix:** filing, child of #186 (benchmark umbrella):
  > **Title:** `run_case` records a random temporary path as the task identifier, so two runs of one case never match
  >
  > `benchmark/runner.py::run_case` writes `case.inputs.task_text` to a new `NamedTemporaryFile` per run, and the path becomes `task_source.identifier` in the review. Two runs over the same case and the same recordings are never byte-identical, which M0.5's determinism claim needs and which a benchmark comparing two runs of one case would trip over. Seen at #414's Gate 2.
  >
  > **Acceptance**
  > - Two `run_case` runs over the same case and the same transcripts produce byte-identical review state.
  > - The recorded task identifier names the case (for example its `case_id`), not a temporary file.
- **Status:** open

### [2026-10-25] Background prose not under a Context heading still becomes obligations
- **Kind:** filing
- **Found during:** #212, scoping before Gate 1
- **Where:** src/acceptance/requirement/obligations.py (`_SYSTEM_PROMPT`), src/acceptance/requirement/summary.py
- **Severity:** should-fix
- **What's wrong:** #212 (an optional `## Context` section in task files) lets an author mark background explicitly. Its comments record five instances where unmarked background in `# Task` became an obligation, several pointing the opposite way from the mandate: #204 Gate 2 run 2 obligation 31, #144 Gate 2 run 1 obligations 13–16, #232 Gate 1 run 1 `task-02`, #269 Gate 1 run 1, #334 Gate 1 run 1 (a "When <condition>" clause), #372 Gate 1 runs 1–2 (a reason clause). Real mandates open with "X does Y today; make it do Z", so the tool must handle it without the section.
- **Why I didn't act:** agreed with the owner to keep #212 to its Deliverable. A decomposition prompt change orphans every recorded decomposition transcript, so it should be done once, on purpose.
- **Drafted fix:** filing, child of #181 (decomposition umbrella):
  > **Title:** A Task paragraph describing today's behaviour yields an obligation to keep it
  >
  > #212 added an explicit `## Context` section. Background left under `# Task` is still read as mandate, and the obligation derived from a sentence describing current behaviour routinely requires that behaviour to continue — the opposite of the change. Instances: #204 Gate 2 run 2 (obligation 31), #144 Gate 2 run 1 (obligations 13–16), #232 Gate 1 run 1 (`task-02`), #269 Gate 1 run 1, #334 Gate 1 run 1, #372 Gate 1 runs 1–2; details in #212's comments.
  >
  > **Acceptance**
  > - A Task-section paragraph describing current behaviour that the change replaces yields no obligation.
  > - A requirement of the form "When <condition>, <requirement>" yields obligations for the requirement and none for the condition.
  > - No obligation is derived whose satisfying evidence would be a test that the delivered change did not happen.
  > - A regression case under `tests/fixtures/` pins each of the above.
- **Status:** filed as #427, 2026-10-25

### [2026-10-25] Nothing reports two obligations that contradict each other, or one that asserts what a Scope exclusion excludes
- **Kind:** filing
- **Found during:** #212, scoping before Gate 1
- **Where:** src/acceptance/requirement/ (no current home; nearest is `linking.py`)
- **Severity:** should-fix
- **What's wrong:** #232 Gate 1 run 1 derived `test-assertion-derives-behaviour-obligation` and its exact negation `acceptance-test-demand-is-test` in one obligation set; #334 Gate 1 run 1 derived `candidate-edit-makes-defect-true` alongside `defect-truth-not-judged` from a Scope exclusion. Both passed through linking, mapping and coverage without comment. Linking can say "not the same requirement" but not "mutually exclusive".
- **Why I didn't act:** a new capability, outside #212's Deliverable.
- **Drafted fix:** filing, child of #181 (decomposition umbrella):
  > **Title:** Mutually exclusive obligations pass through decomposition unreported
  >
  > Two obligations in one set can demand opposite things, and an obligation can assert a property a Scope exclusion excludes, with nothing in the report saying so. Instances: #232 Gate 1 run 1 (`test-assertion-derives-behaviour-obligation` vs `acceptance-test-demand-is-test`), #334 Gate 1 run 1 (`candidate-edit-makes-defect-true` vs `defect-truth-not-judged`). Raised in #212's comments.
  >
  > **Acceptance**
  > - A pair of obligations where satisfying one rules out the other is reported as an open question naming both, with links to both requirements' text.
  > - An obligation asserting what a Scope exclusion excludes is reported the same way.
- **Status:** filed as #428, 2026-10-25

### [2026-10-25] A defect the code rules out is enumerated, and keeps a criterion below strongly supported
- **Kind:** filing
- **Found during:** #414, Gate 2 run 3 (`dogfood-logs/414-gate2-run3/`)
- **Where:** defect enumeration (`src/acceptance/defects/enumeration.py`)
- **Severity:** should-fix
- **What's wrong:** for `recording-notes-batch-origin` the enumerator named a defect where "a call that really goes through a batch under a different completion path or model routing would get no note". In `ModelClient._live_call` one boolean, `batched`, decides both whether the batch transport is passed and whether `sent_via` is written, so a call cannot be batched without its note. The defect is unreachable, no test can kill it, and the criterion stays `partially_supported` (2 of 3).
- **Why I didn't act:** a tool defect, outside #414.
- **Drafted fix:** filing, child of #183 (evidence judgement umbrella):
  > **Title:** Defect enumeration names a failure the shown code rules out
  >
  > At #414's Gate 2 run 3 the enumerator proposed, for "a batched call's recording notes that it was batched", that a batched call under another route could miss the note. The diff hunk it cites sets the note and selects the batch transport on the same condition, so the failure cannot happen, and the criterion is held at partially supported by a defect no test could kill. Related: #424 (a defect asserted from a region missing the text that rules it out), #333 (unkillable defects).
  >
  > **Acceptance**
  > - A defect whose failure condition is excluded by a condition in the cited hunk is not enumerated, or is marked unreachable with the excluding line linked.
  > - `dogfood-logs/414-gate2-run3/` re-run over the same inputs does not enumerate it.
- **Status:** open

### [2026-10-25] Comment on #180: two criteria move from strongly supported to "no plausible defect" on unchanged code
- **Kind:** filing
- **Found during:** #414, Gate 2 runs 2 and 3
- **Where:** defect enumeration / `defects/support.py` rating
- **Severity:** should-fix
- **What's wrong:** between runs 2 and 3 of #414's Gate 2, the code behind `batched-request-same-recording-key` (its hunks are all in `llm.py`) did not change at all, and the `batch: bool = False` default behind `batch-api-opt-in-off-by-default` did not change either, though other lines of `config.py` did. Run 2 enumerated 3 and 5 defects for them and rated both strongly supported; run 3 enumerated none and rated both "no plausible defect — test evidence is not obtainable here". The second reads as a weaker result, and the evidence did not change to earn it.
- **Why I didn't act:** a tool defect, outside #414.
- **Drafted fix:** comment on #180 (evidence ratings unstable across runs):
  > Another case, in the other direction from this issue's corpus. #414's Gate 2 runs 2 and 3 (`dogfood-logs/414-gate2-run2/`, `-run3/`) rated `batched-request-same-recording-key` and `batch-api-opt-in-off-by-default` strongly supported (3 and 5 enumerated defects, all killed), then "no plausible defect" (none enumerated). The first criterion's code, all in `llm.py`, did not change between the runs; for the second, the default it is about did not change, though other lines of `config.py` did. What moved is the enumerator's output, not the judge's.
- **Status:** open

### [2026-10-25] An enabling mechanism the mandate needs but does not name is rated a risky unrequested change, whatever its design
- **Kind:** filing (needs your call)
- **Found during:** #414, Gate 2 runs 1–3
- **Where:** unrequested-change detection (`src/acceptance/coverage/unrequested.py`)
- **Severity:** nice-to-have
- **What's wrong:** a batched run needs many calls in flight, or each stage goes out eight calls per batch, each batch waiting minutes. The task file asks for batching, not for that limit. Three designs for raising it were each rated `risky` unrequested: module state plus a context manager (run 2), a `run_review` wrapper (runs 1 and 2), and each stage passing `client.calls_in_flight` (run 3). Run 2's rating was right about the module state and I removed it; run 3's is about the change being unrequested at all.
- **Why I didn't act:** whether a mechanism the deliverable cannot work without counts as unrequested is a policy question (DR-081's expansion line), not a #414 fix.
- **Drafted fix:** my recommendation is **won't fix** — the honest remedy is a task file that states it, and the rating told me so. If you disagree, filing, child of #185 (findings and verdict umbrella):
  > **Title:** A change the requested behaviour depends on is rated unrequested
  >
  > At #414's Gate 2 the in-flight limit for batched runs was rated `risky` and unrequested in three consecutive runs under three designs. Batching is requested and cannot meet its purpose without the limit. The detector should be able to say "in service of obligation X" for a change the obligation cannot be met without, rather than rating it as scope expansion.
- **Status:** open

### [2026-10-25] "Defects the code already has" asserts opposite defects across runs when the mandate leaves a behaviour open
- **Kind:** filing
- **Found during:** #212, Gate 2 runs 2 and 3
- **Where:** the static-tier "Defects the delivered code already has" section of `check` (defect judgement, `src/acceptance/evidence/`)
- **Severity:** should-fix
- **What's wrong:** #212's mandate says nothing about a `### Constraints` sub-heading inside `## Context`. Run 2 (`dogfood-logs/212-gate2-run2/`, head 060fef5) asserted as a defect the code already had that such a heading was swallowed into Context. After the code changed to end Context there, run 3 (`dogfood-logs/212-gate2-run3/`, head e9568dd) asserted the opposite as a defect, proposing run 2's code as the repair. Run 3's unrequested-change detection also flagged the same logic as unrequested. Each run invents an expected behaviour the mandate does not state, so the gate can never settle on it.
- **Why I didn't act:** a change to defect judgement, outside #212.
- **Drafted fix:** filing, child of #183 (evidence judgement umbrella):
  > **Title:** A behaviour the mandate leaves open is reported as a defect in whichever direction the code took
  >
  > When no requirement settles a behaviour, the static "defects the delivered code already has" section still asserts one reading as expected and the code as defective — and the reading flips between runs. At #212's Gate 2, run 2 called "a `### Constraints` under Context is swallowed into Context" a defect; after the code changed, run 3 called "it ends Context" a defect and offered run 2's code as the repair (`dogfood-logs/212-gate2-run{2,3}/output.log`). A behaviour no requirement settles is an open question, not a defect.
  >
  > **Acceptance**
  > - A claimed defect whose expected behaviour is stated by no requirement is reported as an open question naming the behaviour, not as a defect the code already has.
  > - Two runs over the same mandate never assert opposite expected behaviours for the same code region as defects.
- **Status:** filed as #430, 2026-10-25

### [2026-10-25] Comment on #273: a purpose clause yields an obligation restating its own sentence, unlinked
- **Kind:** filing
- **Found during:** #415, Gate 1 runs 2 and 3 (`dogfood-logs/415-gate1-run{2,3}/`)
- **Where:** `requirement/linking.py`; decomposition of task-01
- **Severity:** nice-to-have
- **What's wrong:** one sentence asking the benchmark runs to print the usage table "so a large offline run shows what it cost" yielded `benchmark-cli-prints-usage-table` and `offline-run-usage-cost-visible`. The second restates the first, and linking left them apart. Run 2 had the same shape from a two-sentence wording; merging the sentences moved the duplicate instead of removing it.
- **Why I didn't act:** adds a finding to an existing issue.
- **Drafted fix:** comment on #273 (an explicit obligation restating another explicit obligation is not reconciled with it), child of #181 (decomposition umbrella):
  > Another case, within one requirement rather than across sections. #415's task-01 is one sentence: the benchmark runs print the usage table, "so a large offline run shows what it cost". Gate 1 run 3 derived `benchmark-cli-prints-usage-table` and, from the purpose clause, `offline-run-usage-cost-visible`, which restates it. No link. Run 2, over a two-sentence wording of the same paragraph, produced the same unlinked pair under other names. Evidence: `dogfood-logs/415-gate1-run{2,3}/`.
- **Status:** filed 2026-10-25 as a comment on #273 (issuecomment-6405784683), approved at #415 Gate 1.

### [2026-10-26] Comment on #424: "already present" defect assumes two clients share one call log
- **Kind:** filing
- **Found during:** #415, Gate 2 run 1 (`dogfood-logs/415-gate2-run1/`)
- **Where:** static "Defects the delivered code already has" judgement
- **Severity:** should-fix
- **What's wrong:** two claims (`dedup-by-identity-drops-or-duplicates-calls`, `identity-dedup-undercounts-distinct-clients`) assert that counting each client once double counts "distinct client objects that share one call list". No such objects exist: every `ModelClient` creates its own list in `__init__`, and `observed_calls` returns copies. The proposed repair, dedupe by each call's `id()`, never matches a copy and would double count the shared-client case.
- **Why I didn't act:** adds a finding to an existing issue.
- **Drafted fix:** comment on #424 (a defect judge asserts a defect "already present" from a slice of a prompt that rules it out), child of #183 (evidence judgement umbrella):
  > Another case, at #415's Gate 2 run 1. Two "already present" claims say `measure_instability`'s once-per-client count double counts distinct clients sharing one call list. The slice shown ends at `instability.py` lines 895-896; the code that rules it out is `ModelClient.__init__` (each client gets its own list) and `observed_calls` (returns copies). The proposed repair, dedupe by call `id()`, would never match and would double count a client shared by every draw, which a test now pins. Evidence: `dogfood-logs/415-gate2-run1/`.
  >
  > Runs 2 and 3 of the same gate added more of this shape (`dogfood-logs/415-gate2-run{2,3}/judgement.md`). Some contradict facts outside the slice: "`Anthropic/…` is misrouted" when LiteLLM rejects that name outright. Some ask for the design the task removed: "the footer should re-derive the provider from the model name". Some contradict an owner decision recorded in the task: "bare `claude-…` should count as Anthropic" when such names are now refused. Each arrives as a defect the delivered code already has, needing human review, so each round of the gate stops for the human on claims that the code, a library or the mandate already settles.
- **Status:** open

### [2026-10-26] Decision: a provider interface of our own, with LiteLLM as the general fallback
- **Kind:** filing (decision)
- **Found during:** #415, Gate 2, discussing the owner's question about LiteLLM
- **Where:** `src/acceptance/llm.py` (`_live_call`, `_extract_usage`, `_count_tokens`, `mark_reusable_opening`), `src/acceptance/llm_batch.py`
- **Severity:** should-fix
- **What's wrong:** every model call goes through LiteLLM, and several facts we need are guessed or translated on the way: cost (direct price only, so #414 halves batched calls by hand), token counts (OpenAI's tokenizer for Claude), dropped controls (temperature and seed vanish silently on Claude), and the provider itself (inferred from bare names, closed in #415 by refusing them). Batches already bypass LiteLLM for the `anthropic` SDK.
- **Why I didn't act:** a design decision that re-keys every recorded transcript; owner's call, out of #415's scope.
- **Drafted fix:** file as a child of #412 (migrate model calls from OpenAI to the Claude API), labels `decision`, `migration`, `track:checker`:
  > **Title:** Decide: a provider interface of our own, with native adapters where exactness matters and LiteLLM for breadth
  >
  > ## The problem
  >
  > Every model call goes through LiteLLM. Its value is breadth — many providers behind one call — and that still matters: a user may be constrained to particular providers, and cheaper options such as open-weight models are worth measuring. But on our main path it hides or guesses facts we then reconstruct:
  >
  > - **Cost.** `litellm.completion_cost` prices a direct call, so #414 records half of it for a batched call by hand.
  > - **Tokens.** `litellm.token_counter` falls back to OpenAI's tokenizer for Claude, so the count that decides whether an opening gets a cache breakpoint is an estimate (queued at #414's Gate 1; the gap is unmeasured).
  > - **Controls.** Temperature and seed are dropped for Claude without notice, which is why the review records `controls_in_force`.
  > - **Request format.** It translates our schema into Anthropic's `output_config.format`; how that interacts with caching was learned from Anthropic's docs (#324, where every stage sends a unique schema and nothing caches).
  > - **Provider.** It routes a bare `claude-…` to Anthropic by its own inference. #415 closed this by refusing model names with no `provider/` prefix.
  > - **Coupling.** Tests patch LiteLLM internals (`litellm.llms.anthropic.chat.handler.get_httpx_client`), and replay needs lazy-import care to stay free of it.
  >
  > Batches already bypass it: LiteLLM cannot create an Anthropic batch, so #414 added the `anthropic` SDK.
  >
  > ## Proposal
  >
  > - **One small interface of our own, one adapter per provider**, chosen by the provider the model name states (`llm.provider_of`, from #415). The provider decision then picks the code path, not only the cache and batch behaviour.
  > - **A native Anthropic adapter** on the official SDK for the main path, where batching, cache breakpoints, exact token counts and exact cost matter.
  > - **A general adapter through LiteLLM** for every other provider, so a user's choice keeps working without new code. Most open-weight hosts (vLLM, Ollama, Together, Fireworks) speak the OpenAI-style API, which LiteLLM covers. A native adapter is written only for a provider used heavily enough that exactness pays.
  > - **Each adapter declares its provider's capabilities** — structured output, cache breakpoints, batching, whether seed and temperature are honoured, where prices come from — instead of the client inferring them from the model name.
  >
  > ## Rejected alternatives
  >
  > - **Anthropic's SDK only.** Exact on Claude, but drops every other provider, which a user's constraints or a cost comparison may require.
  > - **Stay on LiteLLM everywhere.** Keeps breadth, keeps every guess listed above.
  >
  > ## Cost
  >
  > Moving the Anthropic path off LiteLLM changes every request's bytes, so the whole transcript corpus re-records at once and benchmark figures before and after are not comparable — the shared-request-assembly case in `CLAUDE.md`. Do it once, deliberately, not inside another task. The general adapter alone changes nothing that is recorded today.
  >
  > ## Acceptance
  >
  > - A Claude run goes through the native adapter: its recorded usage and cost come from Anthropic's response, with no hand correction for batches.
  > - A run on a provider with no native adapter completes through the general adapter.
  > - Cache breakpoints, batching and control handling are read from the adapter's declared capabilities, not from the model name.
  > - The corpus is re-recorded once, and the re-recording is noted where benchmark figures are compared.
- **Status:** filed 2026-10-26 as #432, a sub-issue of #412 (approved by the owner).

### [2026-10-26] A #414 batch test depends on a 0.05-second gather window
- **Kind:** defect
- **Found during:** #415, Gate 2 run 3 fixes
- **Where:** tests/test_llm_batch.py::test_clients_built_from_one_configuration_share_one_batch; the `provider` fixture sets `llm_batch.GATHER_SECONDS = 0.05`
- **Severity:** should-fix
- **What's wrong:** failed once with batches `[1, 9]` instead of `[10]`, then passed five reruns. One thread's call went out before the others had queued, inside a 50 ms window. A flaky test in CI erodes the green gate.
- **Why I didn't act:** #414's code and test, outside #415.
- **Drafted fix:** have the test wait until all ten threads are waiting before the batch is released (a barrier, or the batcher's own count of waiting calls), rather than relying on the gather window. Child of #184 (determinism and reproducibility umbrella).
- **Status:** open

### [2026-11-02] Comment on #432: moving Claude off LiteLLM does not re-key any recording
- **Kind:** filing (comment asserting a new finding)
- **Found during:** #432, before coding
- **Where:** `src/acceptance/llm.py::ModelClient.build_request` and `complete`
- **Severity:** should-fix (the issue's Cost section and acceptance item 4 rest on it, and so did #432's place first in M11)
- **What's wrong:** #432's Cost section says moving the Anthropic path off LiteLLM "changes every request's bytes, so the whole transcript corpus re-records at once". The request key is not computed from what is sent. `build_request` hashes a provider-free description (model name, messages, temperature, seed, inlined schema, partition, effort); the cache breakpoint, the provider's request format and the dropped controls are all applied after the key is taken. Verified in code before the change, and by the full suite after it: every recording made through LiteLLM still replays after the change, under the same key.
- **Why I didn't act:** a comment asserting a finding needs the owner's review before it is posted.
- **Drafted fix:** post on #432:
  > The Cost section's premise was wrong, and so was the reason this issue went first in M11 (decomposition redesign, #435). The request key is computed from `ModelClient.build_request`, which knows nothing about providers: the cache breakpoint, the Messages API request shape and the dropped temperature and seed are applied after the key is taken. Moving Claude onto the native adapter therefore re-keys nothing, and every recording made through LiteLLM still replays. The full suite confirms it on the #432 branch.
  >
  > Acceptance item 4 ("the corpus is re-recorded once") is therefore not forced by the code change. Decided 2026-11-02: no full re-record. Instead a few prompt tests are re-recorded live through the native adapter, to confirm Claude's answers come back in shape and with sensible cost figures. Benchmark figures stay comparable across this change.
- **Status:** posted on #432 2026-11-02 (approved by the owner).

### [2026-11-02] The rating-regression tests cannot create their worktrees inside the sandbox
- **Kind:** defect
- **Found during:** #432, full test run
- **Where:** `src/acceptance/benchmark/corpus.py::materialize_corpus_run` (`git worktree add`), used by `tests/benchmark/test_rating_regression.py`
- **Severity:** should-fix (ten tests fail locally for a reason unrelated to the change under test, and a gate that is red for the environment trains people to ignore red)
- **What's wrong:** every test in `test_rating_regression.py` that builds a corpus case fails with `git worktree add` exiting 128. Run by hand, git says `could not create directory of '…/AI_acceptance_tool/.git/worktrees/wt0': Operation not permitted`. Worktree registrations live in the main checkout's `.git`, which the sandbox protects. The same tests passed in a sandboxed run earlier in the same session, so the protection appears to tighten during a session; the sandbox's own description of protected paths grew from "83 more" to "104 more" entries in that time. Interrupted runs also leave stale registrations (`wt0`, `wt1`, `wt2` under `pytest-500`), which the sandbox will not let `git worktree prune` remove. With the sandbox off, all 35 tests in the file pass on the #432 branch.
- **Why I didn't act:** outside #432, and the right fix depends on whether the sandbox or the test should give way.
- **Drafted fix:** child of #186 (benchmark umbrella). Options, cheapest first: (a) note in `docs/agent-notes/environment.md` that `tests/benchmark/test_rating_regression.py` needs the sandbox off, with the symptom; (b) materialize each corpus revision with `git archive <sha> | tar -x` into `tmp_path` instead of a registered worktree, which needs no write to `.git` and leaves nothing to prune. (b) removes the problem; check first that no test relies on the materialized tree being a git checkout.
- **Status:** filed 2026-11-02 as #446, a sub-issue of #186 (approved by the owner).

### [2026-11-02] Comment on #373: when nothing is read, the "NOT READ" warning is not printed either
- **Kind:** filing (comment asserting a new finding)
- **Found during:** #432, decompose runs for #440 (`dogfood-logs/432-decompose-run1/`, `run2/`)
- **Where:** `src/acceptance/cli.py::render_decomposition` (`if not total: return _render_flat(result)` returns before `_unread_source`); `src/acceptance/requirement/task_file.py::_list_target` (#373's gap)
- **Severity:** should-fix (the report says "Obligations: (none)", which reads as "nothing to check", when the whole mandate went unread)
- **What's wrong:** #373 (a bullet list under the Task heading is not read as any requirement) was filed at #372's Gate 1, where the report at least printed `!! NOT READ AS ANY REQUIREMENT`. That warning is skipped whenever no requirement is found at all: `render_decomposition` returns the flat rendering before `_unread_source` runs. So the worst case — a mandate entirely unread — is the one case with no warning. Verified by reading the code; observed on #432's issue text, run 1 (no recognised headings) and run 2 (headings mapped, all content in bullets under Task). Separately, `tests/requirement/test_region_coverage.py` reported 10 regions of run 2's file inside neither a requirement nor an unclaimed span; not yet checked whether that is lost text or the test not counting `## Context`.
- **Why I didn't act:** outside #432; #436 (claims built from every unit the parser produces) is meant to replace this path.
- **Drafted fix:** comment on #373:
  > A second instance, worse than the first. At #372 the report printed `!! NOT READ AS ANY REQUIREMENT`. When *no* requirement is found, it prints nothing of the kind: `cli.py::render_decomposition` returns `_render_flat(result)` before `_unread_source` runs, so a mandate that went entirely unread reports "Obligations: (none)" with no warning. Seen running `decompose` on #432's issue text as filed (`dogfood-logs/432-decompose-run1/`) and with its headings mapped to recognised ones (`run2/`, where all content sits in bullets under `## Task`).
  >
  > If #436 does not replace this path, the fix here has two parts: read lists under Task as behaviour, and print the unread warning on the no-requirement path too.
- **Status:** posted on #373 2026-11-02 (approved by the owner).

### [2026-11-02] #436 should state that blocks the parser cannot place still yield claims
- **Kind:** filing (edit to an issue's Acceptance)
- **Found during:** #432, decompose runs for #440 (`dogfood-logs/432-decompose-run1/`, `run2/`)
- **Where:** #436 (claims and schema), Acceptance
- **Severity:** should-fix (without it, #373's loss can carry into the redesign while #436 passes its own checks)
- **What's wrong:** #436 builds claims "one per sentence or line as the parser already splits them". Today the parser routes text by heading and files anything it cannot place — bullets under Task (#373), text under an unknown heading — as unclaimed, with no requirement. The design (`docs/decomposition-redesign.md` §5 step 1) says every unit feeds claims unless the model marks it background, which would end the loss, but #436's acceptance does not test it.
- **Why I didn't act:** it changes the plan; the owner approves backlog edits.
- **Drafted fix:** add to #436's Acceptance:
  > - A block the parser cannot place under a known heading — a bullet list under `## Task`, text under a heading it does not recognise — still yields claims unless the model marks it background. #432's issue body as filed (`dogfood-logs/432-decompose-run1/mandate.md`) yields at least one claim per Acceptance bullet.
- **Status:** added to #436's Acceptance 2026-11-02 (approved by the owner).

### [2026-11-02] The redesign doc says two different things about how claims are made
- **Kind:** decision
- **Found during:** #436 (claims and schema)
- **Where:** `docs/decomposition-redesign.md` §2 (Claim) and §5 step 2
- **Severity:** should-fix (#437, synthesis, will read the doc for what a claim is)
- **What's wrong:** §2 says a claim is built by the code, verbatim, with no label, and never split. §5 step 2 says a model extracts claims "one per atomic statement", each with a kind (`request`, `constraint`, `exclusion`), and that "implement X using subsystem Y" yields two claims. #436's issue follows §2. I built §2.
- **Why I didn't act:** the design doc is the owner's; changing it changes the plan.
- **Drafted fix:** rewrite §5 step 2 to match §2: "Claim construction. Each unit that feeds becomes one claim, word for word, with the unit's line. No model call. Meaning, including the split of one claim into a request and a constraint, is assigned at synthesis (step 3)." Also drop "claims with kinds" from §6. Recommended. Rejected alternative: build §5 step 2 instead, which puts a model call back into claim construction and loses the byte-identical claims #436 asks for.
- **Status:** done 2026-11-02: the owner rewrote §5 steps 1–3 and §6 to match §2.

### [2026-11-02] A semicolon does not split a unit, so "X does Y today; make it do Z" is one claim
- **Kind:** decision
- **Found during:** #436 (claims and schema)
- **Where:** `src/acceptance/requirement/spans.py::sentence_spans` (`_SENTENCE_BREAK` breaks only after `.`, `?`, `!`)
- **Severity:** nice-to-have
- **What's wrong:** #436's Acceptance gives the example "X does Y today; make it do Z" and expects the first part to yield no claim and the second to yield one. Written with a semicolon that is one sentence, so one unit, so one decision: the model can keep or drop it whole, not half. The fixture (`tests/fixtures/claims/today-then-change.md`) is written as two sentences, and the recorded run drops the first and keeps the second.
- **Why I didn't act:** splitting on semicolons is a rule change for every mandate, and "a sentence that says two things is one claim" argues against it.
- **Drafted fix:** none recommended. Keep sentence breaks as they are; a semicolon-joined "today" clause becomes one claim, and pruning (#438) handles it. Alternative: also break after `;`, which would split many constraint sentences in two.
- **Status:** decided 2026-11-02 by the owner: won't fix, sentence breaks stay as they are.

### [2026-11-02] Recording a transcript test needs two undocumented steps
- **Kind:** defect
- **Found during:** #436 (claims and schema), recording `tests/prompts/test_claims_prompt.py`
- **Where:** `tests/support.py` header comment ("ACCEPTANCE_RECORD=1 pytest tests/prompts -q"); `docs/agent-notes/environment.md`
- **Severity:** should-fix (the documented command fails twice before it works)
- **What's wrong:** (1) pytest does not read `.env`, so `ACCEPTANCE_RECORD=1 pytest …` fails with `MissingKeyError: ANTHROPIC_API_KEY is not set`; only the CLI calls `load_dotenv`. (2) Inside the sandbox, a live Anthropic call fails with `ConnectionError: Connection error.` after 5 attempts even with `api.anthropic.com` allowed; with the sandbox off it succeeds. I believe this is the same TLS restriction that makes `pip install` need the sandbox off, now that #432 (native Anthropic adapter) sends Claude calls through the `anthropic` SDK. I did not verify the cause.
- **Why I didn't act:** outside #436.
- **Drafted fix:** in `tests/conftest.py`, call `load_dotenv(REPO / ".env", override=False)` when `ACCEPTANCE_RECORD=1` (never otherwise, so replay still needs no key). Add a line to `docs/agent-notes/environment.md`: live model calls (recording, `decompose`, `check --mode record`) need the sandbox off, with the `ConnectionError` symptom.
- **Status:** open. Hit again at #437 (synthesis), both steps, 2026-11-02: worked around with a scratch script that calls `cli.load_env_file` before `pytest.main`, run with the sandbox off.

### [2026-11-02] The rule against recording this repo's own text now has one exception
- **Kind:** decision
- **Found during:** #436 (claims and schema)
- **Where:** `tests/support.py` (comment above `RECORDED_TRANSCRIPTS`: "never against this repo's own dogfood runs"); `tests/prompts/test_corpus_mechanism.py::_APPROVED_TRANSCRIPTS`
- **Severity:** nice-to-have
- **What's wrong:** #436's Acceptance asks for #432's issue body as a fixture, so its transcript is now in the corpus. The rule exists so that this repo's diffs and task text do not end up in committed fixtures; an issue body is text already public on GitHub, and no diff is involved. `test_the_committed_corpus_holds_only_archetype_content` still passes on it.
- **Why I didn't act:** followed the issue, which is authoritative; the rule's wording is the owner's to change.
- **Drafted fix:** reword the comment to "never against this repo's diffs or dogfood task files; an issue body named by an issue's Acceptance is allowed". Alternative: replace the #432 fixture with a synthetic mandate of the same shape and edit #436's Acceptance to match.
- **Status:** done 2026-11-02: the owner kept the rule and swapped the text. Merged as #448: `tests/fixtures/claims/unrecognised-headings.md` replaces #432's body, and its transcript left the corpus.

### [2026-11-02] #437 should route the `decompose` command through synthesis too
- **Kind:** filing (comment on #437)
- **Found during:** #436 (claims and schema), `dogfood-logs/436-decompose-run1/`
- **Where:** #437 (synthesis), Acceptance; `src/acceptance/cli.py` (`decompose` calls `requirement/obligations.py::decompose` directly, not `run_review`)
- **Severity:** should-fix (the owner was promised `decompose` would show content again once synthesis lands)
- **What's wrong:** `decompose` on #432's and #436's issue bodies finds nothing, because the old path reads only known headings. #436 builds claims inside `run_review` only. #437's Acceptance pins `check` and the benchmark to synthesis but does not name the `decompose` command, so it could pass while `decompose` still shows nothing.
- **Why I didn't act:** it changes #437's Acceptance; the owner approves backlog edits.
- **Drafted fix:** comment on #437:
  > Add to Acceptance: the `decompose` command goes through claims and synthesis too, and on #432's issue body as filed (`dogfood-logs/432-decompose-run1/mandate.md`) it prints at least one obligation per Acceptance bullet. Today it prints none (`dogfood-logs/436-decompose-run1/`, `dogfood-logs/432-decompose-run1/`).
- **Status:** posted on #437 2026-11-02 (approved by the owner, re-approved after the path change to the `dogfood-logs/` copy).


### [2026-11-02] Record the split of #437 on the issue
- **Kind:** filing (comment on #437)
- **Found during:** #437 (synthesis), before coding
- **Where:** #437's Acceptance
- **Severity:** should-fix (the issue would otherwise close with two Acceptance items undone)
- **What's wrong:** the owner split #437 on 2026-11-02 ("build first, switch later") and cut obligation types to four. #437's body still asks for the switch-over and says the type goes "in the existing type field".
- **Why I didn't act:** backlog edits need approval.
- **Drafted fix:** comment on #437:
  > Split on 2026-11-02 (owner's decision). This issue builds synthesis and records its obligations beside today's; the switch-over moves to #449 (switch the pipeline over to synthesized obligations).
  >
  > Moved to #449: "Mapping, coverage and the verdict run over synthesized obligations; no code path produces obligations directly from lines", the removal of the per-line path, and extending the pipeline test to pin synthesis.
  >
  > Changed: obligation types are four — `requested_behavior`, `constraint`, `scope_exclusion`, `test_deliverable` — not a type added to the existing ten-value field. See `docs/DR-437-obligation-types.md`.
- **Status:** posted on #437 2026-11-02 (approved by the owner).

### [2026-11-02] File the switch-over issue: the pipeline reviews synthesized obligations
- **Kind:** filing (new issue, sub-issue of #435, milestone M11, after #437 in the sequence)
- **Found during:** #437 (synthesis), the owner's split
- **Where:** `pipeline.py::run_review`, `cli.py` (`decompose`, `classify`), `benchmark/decomposition.py`, `requirement/obligations.py`, `linking.py`, `carry.py`, `ledger.py`, `verdict.py`, `report.py`, `defects/taxonomy.py`, `tests/support.py`
- **Severity:** blocker for #435 (the redesign is not in use until this lands)
- **What's wrong:** after #437, synthesized obligations are recorded but nothing reads them.
- **Why I didn't act:** it is the second half of the split; needs its own session.
- **Drafted fix:** issue body:
  > **Title:** Switch the pipeline over to synthesized obligations and remove the per-requirement path
  >
  > Child of #435 (decomposition redesign). Follows #437, which builds synthesis and records its obligations in `Review.synthesized_obligations` beside the per-requirement ones. Design doc `docs/decomposition-redesign.md` section 5 steps 3 and 8, section 6; `docs/DR-437-obligation-types.md`.
  >
  > Mapping, defect enumeration, coverage, recommendations and the verdict run over synthesized obligations. The per-requirement derivation (`requirement/obligations.py::decompose`, the summary pass, the requirement registry's role in decomposition) is removed, along with the ten old obligation types. Linking stays as the residual de-duplication of section 5 step 8, over synthesized obligations, labelled by claim instead of by requirement.
  >
  > What reads the per-requirement output today and has to be rebuilt or retired: the requirement map (the verdict's mandate-coverage bound, the report's coverage block, the `decompose` output), the `--continue` carry of obligations per requirement (retired here; #443 rebuilds carry over claims), `cli.py::run_classify`, `benchmark/decomposition.py::decompose_case`, and the open questions decomposition raised (none are raised until #439).
  >
  > Defect enumeration asks about its four general failure modes for a `requested_behavior` obligation and does not enumerate the other three types. This changes enumeration's requests, so its recordings re-record here.
  >
  > Archetype ground-truth labels carry the old types. Map the mechanical ones (every behaviour type to `requested_behavior`); for the rest, give the owner one document with each label's evidence, a plain-English explanation and a recommended label, and change none until the owner decides.
  >
  > ## Acceptance
  > - `run_review`, the `decompose` command, `classify` and the benchmark all obtain obligations from synthesis; no code path produces obligations directly from requirements or lines. The test pinning the CLI and the benchmark to `run_review` also pins that both go through synthesis.
  > - `ObligationType` holds exactly the four types of DR-437.
  > - Mandate coverage is measured over claims: a claim no obligation cites is reported. Whether an uncited claim bounds the verdict is decided here and raised as a decision, since many uncited claims are legitimate asides.
  > - The owner has decided every archetype label that did not map mechanically, from a document as described above.
  > - Spec §7.3's "as built" paragraph describes synthesis, not per-requirement derivation.
- **Status:** filed as #449 2026-11-02 (approved by the owner), sub-issue of #435, milestone M11.

### [2026-12-09] Coverage classification calls the model with nothing to classify
- **Kind:** defect
- **Found during:** #454, M12 batch
- **Where:** src/acceptance/pipeline.py, the coverage classification step (around line 689 after #453)
- **Severity:** nice-to-have
- **What's wrong:** when no obligation requires code evidence, the step records itself as skipped but still calls `classify_coverage`, which makes a model call with no obligations in it.
- **Why I didn't act:** outside #454's scope; changing whether the call is made moves no key but changes call counts, so it belongs with #185 (findings, verdict and presentation) work.
- **Drafted fix:** return an empty coverage list from `classify_coverage` when given no obligations, before any call; a test asserts no call is observed for an empty input.
- **Status:** open

### [2026-12-09] The usage footer shows summed call time, not each step's wall-clock time
- **Kind:** defect
- **Found during:** #453 (every pipeline step named and timed), M12 batch
- **Where:** src/acceptance/run_record.py `render_footer`; src/acceptance/usage.py
- **Severity:** nice-to-have
- **What's wrong:** the footer's time column sums each stage's call seconds, which exceeds clock time when calls run side by side. `stages.jsonl` now holds wall-clock seconds per step, but the footer does not show them.
- **Why I didn't act:** outside #453's scope; the run viewer (#458, the Run screen's timeline) shows both figures.
- **Drafted fix:** add a wall-clock column to the footer read from `stages.jsonl`, or leave the footer as is and rely on the viewer. Recommend: leave it, decide after #458.
- **Status:** open

### [2026-12-09] pyproject.toml uses a licence field form setuptools will stop accepting
- **Kind:** defect
- **Found during:** #457 (local viewer server and app shell), M12 batch
- **Where:** pyproject.toml, `license = { text = "MIT" }`
- **Severity:** nice-to-have
- **What's wrong:** setuptools 84 marks the table form deprecated and says builds will stop accepting it after 2027-02-18. `tests/test_viewer.py`'s package-data test filters the warning out for now.
- **Why I didn't act:** outside #457's scope.
- **Drafted fix:** change to `license = "MIT"` and remove the warning filter from `tests/test_viewer.py`.
- **Status:** open

### [2026-12-10] Decide: may a stored obligation cite no claim?
- **Kind:** decision
- **Found during:** #466 (remove the per-requirement obligation path and the ten old obligation types), PR #475
- **Where:** src/acceptance/review_state.py, `Obligation` (the `claims` field and `_scope_exclusion_is_satisfied_by_absence`'s docstring, around line 891-918); src/acceptance/requirement/synthesis.py
- **Severity:** should-fix
- **What's wrong:** Every obligation now comes from synthesis, which builds obligations from claims (the units of meaning extracted from the task file). Before #466, the `Obligation` record itself refused an obligation whose `claims` list was empty. The #466 agent removed that refusal without asking, because one legitimate source of obligations cites no claim: when the coverage stage resolves an open question from the diff (`coverage/open_questions.py`), the obligation it derives points at the question's text through `source_spans` instead. Synthesis still drops any obligation that cites no claim, so nothing produced today is wrong. What is lost is the guarantee at the record level: any future code path can now store an obligation that traces to nothing in the mandate, and no check would notice.
- **Why I didn't act:** it is a design choice the agent made inside an M11 task; it needs your yes or no.
- **Drafted fix:** Recommend: restore the check, narrowed. An obligation must cite at least one claim **or** carry at least one `source_spans` entry; one with neither is rejected. That keeps open-question obligations legal and still makes "traces to nothing" unrepresentable. A test builds one with neither and expects a `ValueError`. Rejected alternative: leave it as merged, relying on synthesis alone, which is the state today.
- **Status:** open

### [2026-12-10] Filing: re-record a linking-stage prompt test over synthesized obligations
- **Kind:** filing
- **Found during:** #466, PR #475
- **Where:** tests/prompts/ (the deleted `test_linking_prompt.py`); src/acceptance/requirement/linking.py
- **Severity:** should-fix
- **What's wrong:** Linking is the step that merges duplicate obligations. Its only test against real model output, `tests/prompts/test_linking_prompt.py`, got its input from the per-requirement code #466 deleted, so you approved deleting it with its recording. Linking now has no test against a real model answer. The #466 decompose run (`dogfood-logs/466-decompose-run1/`) shows why that matters: two obligations about `--continue` cite the same two claims and linking merged neither.
- **Why I didn't act:** needs live recording calls (about three: claims, synthesis, linking) and new assertions written for synthesized obligations.
- **Drafted fix:** file as a sub-issue of #435 (decomposition redesign), milestone M11, labels `track:checker`, `stage-1`. Body: "#466 deleted `tests/prompts/test_linking_prompt.py` and its recording because its input came from the removed per-requirement path. Add a replacement: run claims and synthesis over a committed mandate with a known duplicate pair, record the linking call, and assert the pair is merged and a known non-duplicate pair is not. Acceptance: the test replays from a committed recording; it fails if linking is made to merge nothing." Cost: about three live calls, a few cents.
- **Status:** open

### [2026-12-10] Filing: rewrite test fixtures still shaped like the old decomposition answer
- **Kind:** filing
- **Found during:** #466, PR #475
- **Where:** tests/support.py, `_synthesized_type` (line 199) and the helper around line 226-255 that uses it
- **Severity:** nice-to-have
- **What's wrong:** Many tests still describe obligations in the shape the deleted per-requirement decomposition returned, with the ten old type names. They pass only because `tests/support.py` translates each old type into one of the four current ones on the way in. The translator hides the old vocabulary rather than removing it, so a reader of those tests sees types that no longer exist.
- **Why I didn't act:** test-only cleanup, many files, outside #466's scope.
- **Drafted fix:** file as a sub-issue of #435, milestone M11, labels `track:checker`, `stage-1`. Body: "Rewrite every fixture that goes through `tests/support.py::_synthesized_type` into the synthesis shape (four types, claims cited), then delete the translator. Acceptance: `_synthesized_type` is gone; a grep of `tests/` for the ten old type names finds them only in deliberately historical fixtures (dogfood logs, regression cases)." No recording moves.
- **Status:** open

### [2026-12-10] Filing: remove the requirement map from the stored review
- **Kind:** filing
- **Found during:** #466, PR #475
- **Where:** src/acceptance/review_state.py, `Review.requirement_map` (line 1492) and the types `RequirementMap`, `RequirementRef`, `RequirementDisposition`
- **Severity:** nice-to-have
- **What's wrong:** The requirement map recorded what the per-requirement decomposition did with each requirement in the task file. That decomposition is gone, so nothing fills the map any more; mandate coverage is now measured over claims (`MandateCoverage`, `uncited_claims`). The field and its three types are dead weight in the stored review.
- **Why I didn't act:** removing a field changes the review-state schema, which CLAUDE.md §3 says must be raised, not done quietly.
- **Drafted fix:** file as a sub-issue of #435, milestone M11, labels `track:checker`, `stage-1`. Body: "Remove `Review.requirement_map` and `RequirementMap`, `RequirementRef`, `RequirementDisposition`, and every reader (report, verdict, CLI). Stored reviews written before this still load: the field is dropped on read. Acceptance: grep finds none of the four names in `src/`; a review JSON containing `requirement_map` still loads." Check first whether any recorded request includes the map; if one does, its recording moves.
- **Status:** open

### [2026-12-10] Defect: claims stage missing from the list of authored prompts
- **Kind:** defect
- **Found during:** #466, PR #475
- **Where:** src/acceptance/request_blocks.py, `authored_prompts` (line 264)
- **Severity:** nice-to-have
- **What's wrong:** `authored_prompts` lists every pipeline module whose system prompt a test scans for provider-specific wording. `acceptance.requirement.claims`, which extracts claims from the task file, is not in the list, so its prompt is never scanned. The gap predates #466.
- **Why I didn't act:** outside #466's scope.
- **Drafted fix:** add `"acceptance.requirement.claims"` to the `modules` list, first in the list since it runs first. If the scan then fails, the prompt wording is what needs fixing. No recording moves: the list is read only by the test.
- **Status:** open

### [2026-12-10] Defect: the tool refuses to run with an `ant auth login` sign-in
- **Kind:** defect
- **Found during:** the 2026-12-10 API key renewal, during #466
- **Where:** src/acceptance/providers.py, `missing_keys` (line 285)
- **Severity:** should-fix
- **What's wrong:** The Anthropic Console now steers people to `ant auth login`, a browser sign-in that stores credentials under `~/.config/anthropic/` instead of an API key. The SDK client this tool builds (`anthropic.Anthropic()`, providers.py line 154) already picks that sign-in up. But `missing_keys` refuses to start a recording run unless `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` is set, so someone with only the sign-in is told a key is missing.
- **Why I didn't act:** you renewed the API key instead, so nothing is blocked today.
- **Drafted fix:** in `missing_keys`, also accept a stored sign-in: return no missing keys when `ant auth status` reports an active credential, or (cheaper, no subprocess) when the SDK's profile file exists under `~/.config/anthropic/`. The error message then names both options: "set ANTHROPIC_API_KEY or run `ant auth login`". A test fakes a profile directory and expects no missing keys. Note: a key in `.env` overrides the sign-in, so the message should also say to remove a dead key.
- **Status:** open

### [2026-12-10] Defect: the post-edit formatter deletes an import added before its first use
- **Kind:** defect
- **Found during:** #455 (save each stage's output per run), M12 batch
- **Where:** `.claude/hooks/format-changed.sh` (runs `ruff format` and `ruff check --fix` after each file edit); docs/agent-notes/environment.md
- **Severity:** should-fix
- **What's wrong:** After every edit an agent makes, a hook runs ruff's fixer, which removes unused imports. An agent that adds an import in one edit and its first use in the next loses the import silently, then hits a `NameError` and has to work out why. Two agents in the M12 batch lost time to it.
- **Why I didn't act:** the hook is protected settings; changing it is your call.
- **Drafted fix:** Recommend the cheaper option: add one line to `docs/agent-notes/environment.md` and to the agent rules in CLAUDE.md's *Commands* list: "Add an import in the same edit as its first use; the post-edit hook removes unused imports." Alternative: stop the hook removing unused imports (add `--unfixable F401` to its `ruff check --fix` line), leaving that to `ruff check` in CI.
- **Status:** open

### [2026-12-10] Defect: a crash while writing a stored review can leave a half-written file
- **Kind:** defect
- **Found during:** #455, M12 batch
- **Where:** src/acceptance/review_store.py, `ReviewStore.write` (line 35)
- **Severity:** nice-to-have
- **What's wrong:** `write` writes the review JSON straight into its final path. If the process dies mid-write, the next run's prior-review lookup finds a truncated file and fails to parse it. Transcripts had the same problem and were fixed in PR #473 with `_replace_atomically` in llm.py (write a temporary file, then rename it into place).
- **Why I didn't act:** outside #455's scope.
- **Drafted fix:** use the same write-then-rename helper in `ReviewStore.write`, moving `_replace_atomically` somewhere both can import it. A test makes the serializer raise partway and checks the old file is untouched.
- **Status:** open

### [2026-12-10] Defect: a run.json with no version field is read as the current version
- **Kind:** defect
- **Found during:** #456 (one read layer over run records), M12 batch
- **Where:** src/acceptance/run_record.py, `RunRecord.format_version: int = FORMAT_VERSION` (line 107); src/acceptance/runs.py line 557
- **Severity:** nice-to-have
- **What's wrong:** Each run's `run.json` carries `format_version`, and the read layer (`acceptance.runs`) decides which files to expect from it. If the field is missing, the model fills in whatever the current version is. Today there is only version 1, so this is harmless. Once the format goes to version 2, a file with no version would be read as version 2 instead of being reported as unreadable.
- **Why I didn't act:** nothing is wrong until the version is raised.
- **Drafted fix:** when raising `FORMAT_VERSION` to 2, make the field required on read (no default), keeping the default only where a new record is created. A test reads a `run.json` with the field removed and expects it listed as unreadable.
- **Status:** open

### [2026-12-10] Decision: replay determinism names seed and temperature that are never sent to Anthropic
- **Update, same day (#460, the Call screen):** checked and not a recording bug. `providers.ANTHROPIC_CAPABILITIES` sets `honours_temperature=False` and `honours_seed=False`, so neither control is sent; each recording's `controls_applied` holds null for both, and `calls.jsonl` copies `controls_applied`. The stored nulls are accurate. What remains is a decision: the run's config and the determinism story name seed 0 / temperature 0 although Anthropic calls run without them, so byte-identical reruns rest on replay alone, not on those controls. Recommendation: no code change; say so plainly in the determinism docs (CLAUDE.md *How the tool runs*), since the Call and Stage screens now show requested and applied controls side by side. Alternative rejected: sending temperature 0 to Anthropic anyway. Current Claude models refuse a non-default temperature (Sonnet 5.5, the model these runs use, returns a 400), and the change would move every recording key and cost a full re-record.
- **Original entry, as first queued:**
- **Kind:** defect
- **Found during:** #459 (the viewer's Stage screen), M12 batch
- **Where:** the run record's `calls.jsonl`, written via `run_record.py`; the values come from `llm.py` / `providers.py`
- **Severity:** should-fix if confirmed
- **What's wrong:** In the owner's decompose run 24b336104d36c6c0 (over #466's issue text), every call stores `seed: null, temperature: null`, while the run's own settings in `run.json` say seed 0 and temperature 0.0. The viewer shows the stored values, so each step reads "seed none · temperature none". Either the call record copies these from the provider's response, which leaves them unset, or the values really are not sent. If the second, replay determinism depends on something other than what the run claims. Nobody has checked which.
- **Why I didn't act:** outside #459's scope; the screen shows stored values as stored, by the owner's rule.
- **Drafted fix:** read where the call record's controls are filled in. If they come from the response, fill them from the request as sent instead. If they are genuinely not sent, that is a determinism bug and is filed under #184 (determinism and reproducibility). A test records one call through a fake provider and checks the stored controls equal the run's settings.
- **Status:** open

### [2026-12-10] Filing: a `coverage_gap` finding stores the obligation's description where its id belongs
- **Kind:** filing
- **Found during:** #462 (the viewer's Report tab), M12 batch
- **Where:** `Finding.related_obligation` in src/acceptance/review_state.py, as filled for `coverage_gap` findings under src/acceptance/coverage/
- **Severity:** nice-to-have
- **What's wrong:** Every other finding kind puts the obligation's id in `related_obligation`. `coverage_gap` findings put the obligation's description there instead. The Report tab's read layer (`runs_report.py`) works around it by matching on either, so links still land, but any other reader that expects an id gets text.
- **Why I didn't act:** outside #462's scope; changing it changes what the stored review holds.
- **Drafted fix:** as a sub-issue of #185 (findings model, verdict and presentation): title "coverage_gap findings name their obligation by description, not id". Body: fill `related_obligation` with the obligation id for `coverage_gap` as for every other kind; drop the either-match workaround in `runs_report.py`; a test builds a review with a coverage gap and checks `related_obligation` is an id present in the obligation set. Note that this changes stored reviews, so cached reviews written before the fix will differ on rerun.
- **Status:** open

### [2026-12-10] Filing (owner decision): "risky" becomes a label beside the disposition, and it blocks the verdict until the user dismisses it
- **Kind:** filing — the decision is the owner's, made 2026-12-10 after the sample-invoice runs
- **Found during:** sample-invoice example runs, `due-date` branch (run a528fd12008cab69)
- **Where:** `UnrequestedChangeDisposition` in src/acceptance/review_state.py (line ~479); src/acceptance/coverage/disposition.py (prompt and fast-paths); src/acceptance/verdict.py (advisory rule, lines 23–27); DR-081
- **Severity:** should-fix
- **What's wrong:** today an unrequested change gets exactly one disposition: `in_service`, `separable` or `risky`. The owner's ruling: risk is a different axis from whether the change serves the mandate. A change can be in service and risky, or separable and risky. And under DR-081 no unrequested change moves the verdict, so the `due-date` branch, which silently raised the New York tax rate and edited a test to match, came out `no_material_gaps`.
- **Owner's decision:** (1) `risky` becomes a separate yes/no label carried beside the disposition, which keeps only `in_service` and `separable`. (2) A change labelled risky blocks a positive verdict. (3) The user can dismiss the warning, and a dismissed one no longer blocks. **Revised by the owner, 2026-12-10: no dismissal mechanism.** "The user already has the ability to ignore recommendations. There's nothing special about this one."
- **Why I didn't act:** it changes the review-state schema, the disposition prompt (that stage's recordings must be re-recorded) and DR-081, so it needs its own issue and Decision Record; and only M11 and M12 are open by CLAUDE.md's pause.
- **Drafted fix:** a sub-issue of #185 (findings model, verdict and presentation), plus `docs/DR-<issue>-risky-is-a-label.md` superseding the relevant part of DR-081. Title: "Risky is a label beside the disposition, and it blocks the verdict until dismissed". Body: Deliverable — `UnrequestedChangeDisposition` keeps `in_service` and `separable`; each unrequested-change finding gains a `risky` flag with its own rationale; the disposition step judges the two separately (the fast-paths that settle `in_service` no longer settle risk); `derive_verdict` treats an undismissed risky change as blocking; a dismissal mechanism the user controls that never edits `current-task.md` (open design point — recommend a small file under `.acceptance/` keyed by the change's location and content hash, so a changed hunk re-raises the warning; alternative rejected: a CLI flag per run, which leaves no record of who dismissed what); the report and Report tab show risky and dismissed states. Acceptance — the sample-invoice `due-date` review is not `no_material_gaps` until its tax-rate change is dismissed; an in-service change can carry the risky label; recordings for the disposition stage re-recorded and verified.
- **Status:** filed 2026-12-10 as #485 under #185, without the dismissal mechanism, per the owner's revision. Owner approved starting it despite the M11 pause.

### [2026-12-10] Note for later (owner): flag risky changes whatever their source, on request
- **Kind:** decision — parked by the owner, not for now
- **Found during:** same discussion as the entry above
- **Where:** coverage/ (unrequested-change detection and disposition)
- **Severity:** nice-to-have
- **What's wrong:** today only unrequested changes are judged for risk. A requested change can be risky in exactly the same way (an edit to public interface, dependencies or adjacent behaviour). Flagging those is not this tool's mandate, but the owner expects users to ask for it.
- **Why I didn't act:** the owner asked for a note only.
- **Drafted fix:** none yet. When taken up: an opt-in setting that runs the risk label over every changed region, requested or not, shown as advisory unless the user opts into blocking.
- **Status:** open

### [2026-12-10] Filing: a good change is flagged because the code that delivers it was not edited
- **Kind:** filing
- **Found during:** sample-invoice example runs, `volume-pricing` branch (run 3ddd7e7f555ae986)
- **Where:** src/acceptance/coverage/ (coverage classification)
- **Severity:** should-fix — it turns a correct change red
- **What's wrong:** the obligation "the invoice subtotal and the receipt both show the discounted line totals" was rated `partially addressed`, so the verdict was `incomplete`, although a test rated strongly supported proves it (`tests/test_volume_pricing.py::test_subtotal_and_receipt_show_discounted_amount`). The subtotal and receipt already read `LineItem.total`, which is the one thing the branch changed, so their code is correctly absent from the diff. I believe coverage classification judges only the diff and cannot credit behaviour delivered through unchanged callers.
- **Why I didn't act:** not part of any open task; coverage is outside M11/M12.
- **Drafted fix:** a sub-issue of #185. Title: "Coverage cannot credit an obligation delivered through unchanged code". Body: reproduce with the sample-invoice `volume-pricing` branch (base c6d9f4a, head ba7517a); let coverage see the unchanged callers of changed symbols (or let strong test evidence over the obligation count toward `addressed`); Acceptance — that review rates the obligation `addressed` and the verdict is `no_material_gaps`, with the other four sample branches unchanged.
- **Status:** open

### [2026-12-10] Defect: no test draws the Run screen, so main shipped with it broken
- **Kind:** defect
- **Found during:** merging #483 and #484 (M12)
- **Where:** src/acceptance/viewer/static/js/screens/run.js; tests/test_viewer_run_screen.py
- **Severity:** should-fix
- **What's wrong:** #483's squash put `view.summary.run.run_id` into `build()`, which is never given `view`. Every Run screen failed with "screen could not be drawn" on main until #484 merged (49879338). The suite tests the screens' pure formatting functions in Node but never runs a screen's drawing code, so all 2409 tests passed.
- **Why I didn't act:** fixed by #484 already; the missing test is separate work.
- **Drafted fix:** a sub-issue of #451 (run record and run viewer): one test per screen that loads it in headless Chrome against the committed fixtures and fails on any page error or the "screen could not be drawn" message. Chrome is not on CI today, so either add it to `ci.yml` or run the drawing code under a DOM shim in Node.
- **Status:** open

### [2026-12-10] Decision (UI note from owner): label runs with what the task is, not "task.md"
- **Kind:** decision
- **Found during:** owner using the viewer on the sample-invoice runs
- **Where:** the Runs list and Run screen header; `acceptance.runs`
- **Severity:** should-fix
- **What's wrong:** every run in the list reads "task.md" plus a run id, which says nothing about what was reviewed. The owner asked for the issue title. The checker reads only the task file (local-only invariant, §3.1), so a title has to come from the task file.
- **Recommendation:** (1) label each run with the first sentence of its Task section by default, falling back to the file name; no format change. (2) Optionally take a title from the file's top heading (`# Task: Volume pricing`). Part 2 changes the task-file format of spec §7.1, so it needs the owner's approval. Rejected: reading the title from an issue tracker, which would break the local-only invariant.
- **Status:** open

### [2026-12-10] A decision-record deliverable is given an obligation that requires test evidence
- **Kind:** filing
- **Found during:** #485, Gate 1 (run 2e97f05eea1f761e, `dogfood-logs/485-gate1-run1/` on branch `485-risky-label`)
- **Where:** src/acceptance/requirement/ (evidence requirement assigned during decomposition)
- **Severity:** should-fix
- **What's wrong:** the task sentence "A decision record explains the change and which verdict a risky change produces…" yielded `decision-record [requested_behavior/explicit, code_and_tests]`. A document cannot be evidenced by a test, so the obligation can never be strongly supported, and Gate 2 on any task that ships a Decision Record cannot come back clean.
- **Why I didn't act:** decomposition is M11's area (umbrella #435, the decomposition redesign) and out of scope for #485.
- **Drafted fix:** filing, sub-issue of #181 (decomposition defects). Title: "A decision-record deliverable is given an obligation that requires test evidence". Body: the quotation above, the run id, and why it blocks a clean Gate 2. Acceptance: a requirement whose deliverable is a document gets an evidence requirement that does not demand tests, with a stated reason. Check first whether M11's new decomposition already handles it.
- **Status:** open

### [2026-12-11] Decision: the risk judgement may be too eager, and under the blocking rule that blocks real work
- **Kind:** decision
- **Found during:** #485, Gate 2 run 1 (run e0c5efba0a60ae93, `dogfood-logs/485-gate2-run1/` on branch `485-risky-label`)
- **Where:** src/acceptance/coverage/disposition.py (risk prompt)
- **Severity:** should-fix
- **What's wrong:** every one of the branch's four unrequested changes was labelled risky, including a test helper that now counts the `## Context` section, and the read of old stored reviews that the owner approved in the Gate 1 plan. On the sample `due-date` branch, the in-service test edit was also labelled risky. Since #485 makes any risky change block a positive verdict, a risk judge that over-flags blocks ordinary work.
- **Why I didn't act:** owner asked for it to be queued, not changed in #485.
- **Recommendation:** measure first. Label risk by hand on the sample-invoice branches and on the unrequested changes from recent Gate 2 logs, then compare. Tighten the risk prompt only if it over-flags against those labels. Rejected: tightening the prompt now, without labels to measure against.
- **Owner's decision, 2026-12-11:** risky is non-blocking in #485 until judgements are more discerning. Risky means "a level of risk that would surprise the user and that they should know about", not "has any risk at all"; #485 rewrites the risk prompt around that. This entry is now the follow-up: measure the risk judgement against hand labels, and make risky block the verdict again once it is discerning. The owner overrode the four risky labels on #485's own changes (Gate 2 run e0c5efba0a60ae93).
- **Further evidence, 2026-12-11:** #485 Gate 2 run 2 (run d33703b5b1277841) rated obligation `risk-threshold-surprise` weakly supported (3 of 5): the only recorded evidence for the new meaning of risky is one archetype. Its recommendation, recorded replays over small hand-labelled diffs (the tax change with its test edit, a test-helper tweak, a legacy read, an extra display place, a breaking signature change), is this measurement. The owner ruled it follow-up work, so that finding is recorded against this entry. Also: under the strict policy the risk prompt's "any adjacent edit is risky" clause overrode the new meaning; the owner ruled that strict only lowers the bar, fixed in #485. Gate 2 run 3 (run 345972f62789aea1) suggests cases for the labelled set: an optional parameter with a default, a new name in `__all__`, a dependency bump the task needs, a docstring edit, a reworded error message (the case that separates strict from loose on Claude Sonnet 5.5), plus real breaking changes as controls. Also: archetype `08-unrequested-change-risky-adjacent` is labelled `"risky": true`, and the new prompt rules that change (a new key, existing values unchanged) not risky. The label needs the owner's call as part of this work.
- **Status:** open — the follow-up to #485

### [2026-12-11] Two `tests/test_runs.py` tests compare floating-point spend totals exactly
- **Kind:** filing
- **Found during:** #485, Gate 2 (the agent reports they fail the same way on main at 16a2d66; I have not reproduced it)
- **Where:** tests/test_runs.py
- **Severity:** should-fix
- **What's wrong:** a total comes out as 0.12649999999999997 instead of 0.1265, and the test compares exactly.
- **Drafted fix:** filing, sub-issue of #184 (determinism and reproducibility). Round the totals, or compare with a tolerance. Acceptance: the two tests pass on main.
- **Status:** open

### [2026-12-11] Recording Claude prompt responses inside pytest is blocked by the guard against live calls
- **Kind:** filing
- **Found during:** #485, re-recording the disposition prompt responses
- **Where:** tests/conftest.py (the live-SDK guard from #432, which stops tests making live model calls)
- **Severity:** should-fix
- **What's wrong:** `ACCEPTANCE_RECORD=1 pytest tests/prompts` cannot record Claude responses, because the guard blocks the Anthropic SDK. The documented way to re-record does not work for Claude models; the #485 agent had to use a standalone script.
- **Drafted fix:** filing, sub-issue of #184. Let the guard step aside when recording is explicitly asked for. Acceptance: the documented command records a Claude prompt response.
- **Status:** open

### [2026-12-11] The check that looks for existing defects in delivered code sees only the edited file
- **Kind:** filing
- **Found during:** #485, Gate 2 run 1
- **Where:** evidence judgement (umbrella #183)
- **Severity:** should-fix
- **What's wrong:** it claimed "the viewer ignores old risky records" after seeing only `report-format.js`. The viewer reads stored reviews through `Review.from_dict` (src/acceptance/runs.py line 236), which upgrades old records first. The claim was false and was marked as needing human review.
- **Drafted fix:** filing, sub-issue of #183 (evidence judgement). Give that check the code that feeds data to the code it judges. Acceptance: on #485's branch it no longer makes that claim.
- **Further evidence:** #485 Gate 2 run 2 (run d33703b5b1277841) repeated it twice: "the viewer ignores old risky records" (false, runs.py line 236) and "the run comparison ignores old records" (false: it reads findings through `VerdictOutput.findings: list[Finding]`, src/acceptance/stage_outputs.py line 160). The second cost obligation `risk-label-shown-in-surfaces` a weak rating.
- **Status:** open

### [2026-12-11] Defect injection reports an equivalent rewrite as a defect the tests missed
- **Kind:** filing
- **Found during:** #485, Gate 2 run 1
- **Where:** evidence judgement (umbrella #183), defect injection
- **Severity:** nice-to-have
- **What's wrong:** rewriting `finding.risky` as `finding.risky is True`, on a field that can only be True, False or None, was counted as a defect the tests failed to catch. The two behave identically, so no test can ever catch it, and the obligation is marked weakly supported.
- **Drafted fix:** filing, sub-issue of #183. Recognise rewrites that do not change behaviour and set them aside. Acceptance: that rewrite is not counted against the obligation.
- **Status:** open

### [2026-12-11] Set-aside tests are still judged, and their catches count in the rating
- **Kind:** filing
- **Found during:** #486, phase 1 (checking test groups against real runs)
- **Where:** src/acceptance/pipeline.py, the `judge_pairs(remaining, discovered.tests, …)` call
- **Severity:** should-fix
- **What's wrong:** tests the execution tier set aside (failed or could not run against the delivered code) are still sent to the static pair judgement, and their catches reach support derivation. That contradicts `SetAsideTest`'s docstring, "takes no part in any later conclusion". In run d33703b5b1277841 (#485's branch), two set-aside tests are credited in `test_links`, e.g. `tests/test_viewer_report_tab.py::test_every_finding_is_shown_most_important_first_and_unprinted_ones_are_marked`, set aside for reaching the network. 11 set-aside tests per run were judged in both runs checked.
- **Why I didn't act:** out of scope for #486; it can change ratings, so it needs the owner's call.
- **Drafted fix:** filing, sub-issue of #183 (evidence judgement). Either drop set-aside test ids before `judge_pairs`, or decide deliberately that a static read of a test that cannot run still counts, and correct the docstring. #486's graph shows a set-aside test credited with a catch as joined, carrying its set-aside reason (owner's ruling), so the graph matches whichever is chosen.
- **Status:** open

### [2026-12-11] The execution sandbox blocks loopback, so tests that start a local server are set aside
- **Kind:** filing
- **Found during:** #485, Gate 2 runs 1 to 3
- **Where:** the execution tier's sandbox
- **Severity:** should-fix
- **What's wrong:** ten `tests/test_viewer_report_tab.py` tests fail with `ACCEPTANCE_NETWORK_BLOCKED: connecting to ('127.0.0.1', …)` in all three runs, because they start the viewer on 127.0.0.1. Loopback is not the network the sandbox exists to block.
- **Drafted fix:** filing, sub-issue of #183. Allow loopback connections inside the execution sandbox while still blocking every other host. Check the backlog for an existing issue first. Acceptance: those tests run, not set aside.
- **Status:** open

### [2026-12-11] A continued check run drops test mappings that the run before it had
- **Kind:** filing
- **Found during:** #485, Gate 2 run 3 (run 345972f62789aea1, continuing d33703b5b1277841)
- **Where:** evidence/mapping.py and the continuation path
- **Severity:** should-fix
- **What's wrong:** obligations `disposition-two-values` and `risk-label-either-disposition` had mapped tests in run 2 (partially and strongly supported) and show "no plausible defect; no mapped test" in run 3, though the tests did not change (e.g. `tests/test_review_state.py::test_the_disposition_no_longer_offers_risky`).
- **Drafted fix:** filing, sub-issue of #182 (test discovery and mapping). Reproduce from the two saved runs; find whether the continued run maps against a stale obligation set or drops carried-over mappings. Acceptance: an unchanged test mapped in a run is still mapped in its continuation.
- **Status:** open

### [2026-12-11] Tests may be writing runs into a real `.acceptance/runs/`
- **Kind:** defect
- **Found during:** #486, phase 1
- **Where:** probably tests/test_cli.py (not found)
- **Severity:** nice-to-have
- **What's wrong:** the #485 worktree's real `.acceptance/runs/` holds four decompose runs over `tests/fixtures/tasks/minimal_task.md` with synthesis output "test double: supports no obligation" (e.g. `42e84d37ef0e879a`). I believe a test calls `decompose` without moving the runs root away from the real one; not proven.
- **Drafted fix:** find the test; point the runs root at `tmp_path`; add a suite-wide guard that fails if a test writes under the real runs root.
- **Status:** open

### [2026-12-11] Pair judgement credits a test that cannot catch the defect, with an empty reason
- **Kind:** filing
- **Found during:** #493, sample-invoice due-date run `6b4b79de58c49b89`
- **Where:** src/acceptance/defects/pair_mapping.py and the pair-judging call
- **Severity:** should-fix
- **What's wrong:** defect `due-date-uses-payment-terms/zero-terms-treated-as-unset` is counted as caught by `test_payment_terms_set_the_due_date`, which uses 14 days and would pass under `days or 30`. The judgement came from `jev` with an empty reason. In the same run, the near-identical defect under `due-date-default-30-days` is uncaught.
- **Drafted fix:** filing, sub-issue of #183 (evidence judgement). Require a non-empty reason for any catch, and check the claimed catch against the test's actual inputs. Acceptance: on that run, the 14-day test does not catch the zero-days defect.
- **Status:** filed as #497

### [2026-12-11] Pair verdicts never store a reason
- **Kind:** filing
- **Found during:** #488, while drawing pair-judgement nodes
- **Where:** unknown — somewhere between the pair-judging response and the saved output
- **Severity:** should-fix
- **What's wrong:** none of the 821 stored pair verdicts in the real sample-invoice runs has a reason, including all 256 that catch. DR-312 (the defect-first design) decision 3 says the pair judgement returns a short reason. The Graph tab labels these nodes with the test name for now.
- **Drafted fix:** filing, sub-issue of #183. Find where the reason is dropped and keep it in the stored verdict. Acceptance: a new check run's stored catching verdicts each carry a non-empty reason.
- **Status:** filed as #498

### [2026-12-11] Defect enumeration still lists defects for requirements the criterion never states
- **Kind:** filing
- **Found during:** #493, sample-invoice coupon-codes run `68fbda205cb35b46`
- **Where:** src/acceptance/defects/enumeration.py, src/acceptance/defects/taxonomy.py
- **Severity:** should-fix
- **What's wrong:** for criteria about `apply_coupon`'s own return value, the stage lists `apply-coupon-not-wired` (recommends checking an invoice total) and defects about `None`, integer or `4.999` inputs. The criterion asks for none of these. A sentence added in #493's second round did not stop it.
- **Drafted fix:** filing, sub-issue of #183 (the stage measures tests; its prompt work sits with evidence judgement). Option: drop the `not_wired` checklist entry when the criterion is about a named function's own return value; tighten "realistic" to the criterion's stated inputs. Acceptance: on coupon-codes, no defect or recommendation asks for an invoice total or a non-Decimal subtotal.
- **Status:** filed as #499

### [2026-12-11] Sonnet 5.5 cache-read price looks wrong in providers.py
- **Kind:** filing
- **Found during:** #492
- **Where:** src/acceptance/providers.py
- **Severity:** should-fix
- **What's wrong:** Sonnet 5.5 cache reads are priced at $0.20 per million tokens. The current Claude API price list says $0.10, so run costs for Sonnet stages are overstated. Haiku 5.5 cache prices ($0.01 read, $0.125 write) were worked out from the usual multipliers, not read from the price page.
- **Drafted fix:** filing, sub-issue of #184 (determinism and reproducibility, which owns cost accounting in llm.py). Check both against the live price page and correct them. Acceptance: the table matches the price page, with its date in a comment.
- **Status:** filed as #500

### [2026-12-11] A missing recording's error names the wrong model and gives misleading advice
- **Kind:** filing
- **Found during:** #492
- **Where:** src/acceptance/llm.py, `ModelClient.complete`
- **Severity:** nice-to-have
- **What's wrong:** for the Haiku label call, the "no recording" error named the client's default model (Sonnet) rather than the stage's model. Its advice about prompt tests is long and points the CLI user at the wrong fix.
- **Drafted fix:** filing, sub-issue of #184. Name the stage's model in the error; give the CLI a short message saying to run with `--mode record`. Acceptance: a test triggers the error for a stage with its own model and checks the message.
- **Status:** filed as #501

### [2026-12-11] `acceptance runs --task` cannot search by label
- **Kind:** filing
- **Found during:** #492
- **Where:** src/acceptance/runs.py, cli.py
- **Severity:** nice-to-have
- **What's wrong:** `--task` matches only the task path or digest, so the new labels cannot be searched.
- **Drafted fix:** filing, sub-issue of #451 (run record and run viewer). Match `--task` against the label too, case-insensitive substring. Acceptance: `acceptance runs --task coupon` finds the coupon-codes runs.
- **Status:** filed as #502

### [2026-12-11] Defect enumeration bundles two mistakes into one defect, so a test that catches either gets credit for both
- **Kind:** filing
- **Found during:** #497, sample-invoice due-date run `6acfd75cff391270`
- **Where:** src/acceptance/defects/enumeration.py
- **Severity:** should-fix
- **What's wrong:** defect `zero-terms-treated-as-unset` reads "`if not days` OR `if days is not None`". The 14-day test catches the second mistake and is credited with the defect, though it would pass under the first. This is the real cause of #497's credited catch.
- **Drafted fix:** filing, sub-issue of #183. Ask for one mistake per defect. Changes the enumeration prompt, so do it together with #499's remaining work and re-measure #497/#498 (branch `497-pair-reasons`) and #499 (branch `499-enumeration-scope`) on top. Acceptance: on due-date, the zero-days defect is a single mistake and the 14-day test does not catch it.
- **Status:** filed as #506

### [2026-12-11] Defect enumeration invents argument-order defects and sub-cent inputs
- **Kind:** filing
- **Found during:** #499, json-output run `7483ea1a5621cbb9`, coupon-codes run `9ab60358c1af65a7`
- **Where:** src/acceptance/defects/enumeration.py
- **Severity:** should-fix
- **What's wrong:** #499's round 2 wording (keep edge values inside the criterion's range) let in `json-flag-accepted-only-in-some-positions`, which turned json-output `incomplete`; argparse handles argument order. coupon-codes still asks for `Decimal('4.999')`. Round 1's wording avoided the first but dropped due-date's zero-days edge.
- **Drafted fix:** filing, sub-issue of #183, or fold into #499. Allow an edge value only where the code branches on it. First re-run json-output twice to see whether the false alarm repeats.
- **Status:** filed as #507

### [2026-12-11] A catch can pass the cited-lines check while its reasoning is false
- **Kind:** filing
- **Found during:** #497, json-output run `d2b4a1dc800cc4e5`
- **Where:** src/acceptance/defects/pair_mapping.py (`_catch_problem`)
- **Severity:** should-fix
- **What's wrong:** a new catch claims `main()` has no `return 0`; the baseline file has it at line 44. The cited test lines are real, so the check passes. Possibly the judge was shown only part of `main()` (not verified).
- **Drafted fix:** filing, sub-issue of #183. First check what code the judge was shown for that pair; if truncated, show the whole function.
- **Status:** filed as #508

### [2026-12-11] Test discovery's test text drops decorators, so other stages lose parametrize inputs
- **Kind:** filing
- **Found during:** #497
- **Where:** src/acceptance/evidence/discovery.py
- **Severity:** should-fix
- **What's wrong:** a discovered test's text starts at the `def` line, cutting off `@pytest.mark.parametrize` and its inputs. #497 fixed this for pair judging only (`jev_context.py`); other stages that read a test's text still lose the inputs.
- **Drafted fix:** filing, sub-issue of #182 (test discovery and mapping). Include decorators in the discovered test's text at the source, and drop #497's local workaround.
- **Status:** filed as #509

### [2026-12-11] Sentences in a task file's Context section still become claims
- **Kind:** filing
- **Found during:** #500, decompose run `a9b78ae2bc8f4314`
- **Where:** requirement/ (decomposition)
- **Severity:** should-fix
- **What's wrong:** two Context sentences (line 22) became claim-06 and claim-07, folded into obligation `price-table-matches-published`, though CLAUDE.md says Context yields no obligation. Both units were marked "unsure"; a third Context sentence was correctly set aside. Harmless here; a Context sentence describing today's behaviour would become a mandate to keep it (#212).
- **Drafted fix:** filing, sub-issue of #181 (decomposition). Evidence: `dogfood-logs/500-decompose-run1/`.
- **Status:** filed as #510

### [2026-12-12] Run records and recordings can be committed in a user's repository: the tool gitignores nothing there
- **Kind:** filing
- **Found during:** #465 (viewer for newcomers), PR #522
- **Where:** src/acceptance/ (whatever first creates `.acceptance/`)
- **Severity:** should-fix
- **What's wrong:** `check` and `decompose` write `.acceptance/runs/` and `.acceptance/cache/`, which hold task text, diffs and source sent to the model. Only this repo's own `.gitignore` lists them; in anyone else's repository a plain `git add .` commits them. A grep of `src/acceptance` finds no code that writes a gitignore. PR #522's README tells users to add the lines by hand for now.
- **Drafted fix:** filing, sub-issue of #451 (run record and run viewer). When the tool first creates `.acceptance/`, write `.acceptance/.gitignore` listing `runs/`, `cache/`, `reviews/` and `ledger/`; leave `.acceptance/ignore` (user config) tracked.
- **Status:** open

### [2026-12-12] Implementation coverage rates volume-pricing's "subtotal and receipt show discounted totals" as partially addressed
- **Kind:** filing
- **Found during:** #499/#506/#507 measurement on sample-invoice
- **Where:** src/acceptance/coverage/
- **Severity:** should-fix
- **What's wrong:** on volume-pricing, obligation 4 is `code evidence: partially addressed` while its test evidence is `strongly supported — kills 7 of 7`; that alone makes the verdict `incomplete`. The answer key says the branch is done well and any gap is a false alarm. Same on main (run `c05b80ca176bc757`) and on the enumeration branch (run `6fb8ee363e095f08`), so not caused by that change. It is the one sample-invoice branch whose verdict is wrong.
- **Drafted fix:** filing, sub-issue of #185 (findings model, verdict and presentation). Start by reading the implementation-coverage call for obligation 4 in run `c05b80ca176bc757` to see which code it thought was missing.
- **Status:** open

### [2026-12-12] The unit-classification prompt still says Context text can state a requirement
- **Kind:** defect
- **Found during:** #510, PR #521
- **Where:** src/acceptance/requirement/claims.py (`_SYSTEM_PROMPT`)
- **Severity:** nice-to-have
- **What's wrong:** after #510, Context units never reach this call, so the sentence is stale but harmless.
- **Drafted fix:** remove it at the next prompt edit of the unit-classification stage, since editing it alone orphans every recording of that stage.
- **Status:** open

### [2026-12-12] `decompose` warns ANTHROPIC_API_KEY is not set, then makes live calls with it
- **Kind:** defect
- **Found during:** #499/#506/#507, decompose run `683a5ad000ed69ff`
- **Where:** src/acceptance/cli.py (`warn_missing_keys` vs `load_env_file` order)
- **Severity:** nice-to-have
- **What's wrong:** believed (not verified) that the warning fires before `.env` is loaded, so it is a false warning.
- **Drafted fix:** check the order in the decompose path; load the env file before warning.
- **Status:** open
