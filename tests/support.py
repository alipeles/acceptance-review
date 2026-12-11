"""Shared test doubles for schema-constrained model calls.

Every capability that calls `ModelClient.complete` (decomposition, coverage
classification, unrequested-change detection, and their benchmark hooks) is
tested the same way, per the replay-first invariant: inject a fake
`completion_fn` that returns a fixed, hand-authored response and never
touches the network, backed by an isolated ephemeral `TranscriptStore` so
recording never leaks into the repo's real `.acceptance/` cache.
"""

from __future__ import annotations

import json
import os
import pathlib
import re
import tempfile
from types import SimpleNamespace

from acceptance.config import DEFAULT_EMBEDDING_MODEL, DEFAULT_MODEL
from acceptance.jev import JevProvider
from acceptance.llm import Mode, ModelClient, TranscriptStore
from acceptance.review_state import Obligation, ObligationType

# Sourced from the tool's own default rather than restated, so a double never
# stands in for a model the tool does not actually run. It had drifted to a
# hardcoded Anthropic string while the real default was OpenAI.
_DEFAULT_MODEL = DEFAULT_MODEL


def constant_embedding_fn(**kwargs) -> dict:
    """The neutral embedding double: every input gets the SAME vector.

    Neutral on purpose. Every distance is then 0, so #259's prefilter admits
    every pair and a test that is not about the prefilter exercises exactly the
    sweep it did before the prefilter existed. A double returning arbitrary or
    hash-derived vectors would put most pairs far apart and silently shrink the
    sweep under every unrelated test — turning them into tests of the filter
    rather than of what they are about.

    A test that IS about the filter injects its own `embedding_fn`; see
    `embedding_fn_for`.
    """
    return {"data": [{"embedding": [1.0, 0.0, 0.0]} for _ in kwargs["input"]]}


def embedding_fn_for(vectors_by_text: dict[str, list[float]], default: list[float] | None = None):
    """An embedding double answering from a text -> vector table.

    Keyed by the exact string embedded, which for obligations is
    `linking.embedding_text` — description and observable behavior joined by a
    space — so a test states the geometry it wants rather than reverse-
    engineering it from a hash.
    """

    def embedding_fn(**kwargs):
        data = []
        for text in kwargs["input"]:
            vector = vectors_by_text.get(text, default)
            if vector is None:
                raise AssertionError(f"no vector supplied for embedded text: {text!r}")
            data.append({"embedding": list(vector)})
        return {"data": data}

    return embedding_fn


def _fake_response(content: str, usage: dict | None = None) -> SimpleNamespace:
    figures = (
        usage
        if usage is not None
        else {
            "prompt_tokens": 1,
            "completion_tokens": 1,
            "total_tokens": 2,
        }
    )
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        usage=SimpleNamespace(**figures),
    )


def _candidate_tests(**kwargs) -> list[str]:
    """The test ids a mapping call is asking about, read off its prompt.

    `mapping.py::_tests_block` writes one `### <test_id>` heading per candidate
    under `## Candidate tests`. Since #302 dropped mapping's per-batch `test_id`
    enum that is the only place they appear — and it is where the real model
    reads them, so a double reading them here answers the same question it does.
    Decompose and linking keep their enums, so `_supplied_enum` still serves
    those.
    """
    for message in kwargs.get("messages") or []:
        content = message_text(message)
        if "## Candidate tests" not in content:
            continue
        tail = content.split("## Candidate tests", 1)[1]
        return [
            line[4:].strip()
            for line in tail.splitlines()
            if line.startswith("### ") and line[4:].strip()
        ]
    return []


def _pairs_asked_about(**kwargs) -> list[str]:
    """The pair ids a linking call is asking about, read off its prompt.

    `linking.py::_user_prompt` writes each as `[<pair_id>]` on its own line.
    Linking keeps its `pair_id` enum, so this is not about the schema — it is
    that #302 made linking record a pair its answer passed over, so a double
    must answer for every pair rather than returning a bare `[]`.
    """
    found: list[str] = []
    for message in kwargs.get("messages") or []:
        for line in message_text(message).splitlines():
            stripped = line.strip()
            if stripped.startswith("[") and stripped.endswith("]"):
                pair_id = stripped[1:-1]
                if pair_id and pair_id not in found:
                    found.append(pair_id)
    return found


def _tests_offered(**kwargs) -> list[str]:
    """The tests a pair-judgement call offered, read off its prompt.

    `test_id` stopped being enumerated in the pair schema (#324), so
    `_supplied_enum("test_id", ...)` now finds nothing there. The work list lives
    where the model reads it instead: `pair_mapping.py::_subject` writes a
    `### test <id>` heading per test. Reading it here rather than from the schema
    also keeps a double honest — a request naming a test nowhere the model could
    see would answer nothing, where the schema would have hidden that.
    """
    heading = "### test "
    found: list[str] = []
    for message in kwargs.get("messages") or []:
        for line in message_text(message).splitlines():
            if line.startswith(heading):
                test_id = line[len(heading) :].strip()
                if test_id and test_id not in found:
                    found.append(test_id)
    return found


def _supplied_enum(field: str, **kwargs) -> list[str]:
    """The ids a call supplied for `field`, read back off the schema it sent.

    `constrain` restricts each id field to a `Literal` of the ids that call
    actually offered, so the enum in the outgoing schema is the work list. That
    lets a double answer a call completely without being told the fixture's ids
    separately, and keeps it honest when they change.
    """
    schema = kwargs["response_format"]["json_schema"]["schema"]
    found: list[str] = []

    def walk(node, key=None):
        if isinstance(node, dict):
            if key == field and isinstance(node.get("enum"), list):
                found.extend(v for v in node["enum"] if v not in found)
            for name, value in node.items():
                walk(value, name if name not in ("properties", "$defs", "items") else key)
        elif isinstance(node, list):
            for item in node:
                walk(item, key)

    walk(schema)
    return found


def _schema_name(**kwargs) -> str:
    return kwargs.get("response_format", {}).get("json_schema", {}).get("name", "")


_CLAIM_LINE = re.compile(r"^\[(claim-\d+)\] line \d+, under: ")


def _claims_from_prompt(**kwargs) -> list[tuple[str, str]]:
    """The (id, text) of each claim a synthesis call was shown, off its prompt.

    `synthesis.py::_user_prompt` writes `[claim-NN] line L, under: H` and then
    the claim's text, indented, on the next line.
    """
    found: list[tuple[str, str]] = []
    for message in kwargs.get("messages") or []:
        lines = message_text(message).splitlines()
        for index, line in enumerate(lines):
            match = _CLAIM_LINE.match(line)
            if match and index + 1 < len(lines):
                found.append((match.group(1), lines[index + 1].strip()))
    return found


def _squash(text: str) -> str:
    return " ".join(text.split()).lower()


def _synthesized_type(obligation: dict) -> str:
    """The synthesized type an old-style fixture obligation stands for (#449).

    Read off what the fixture says about evidence, since that is what the four
    types decide: work not done is a scope exclusion, code-only evidence a
    constraint, tests-only a test deliverable, and everything else a behaviour.
    """
    declared = obligation.get("type")
    if declared in ("requested_behavior", "constraint", "scope_exclusion", "test_deliverable"):
        return declared
    if obligation.get("satisfied_by_absence"):
        return "scope_exclusion"
    evidence = obligation.get("required_evidence")
    if evidence == "code_only":
        return "constraint"
    if evidence == "tests_only" or declared == "test_demand":
        return "test_deliverable"
    return "requested_behavior"


def synthesis_answer(response: dict, **kwargs) -> dict:
    """A `_Synthesis` answer for a synthesis call, built from a test's fixture.

    Since #449 synthesis is where a review's obligations come from, and most
    pipeline tests were written as per-requirement decomposition answers. Those
    fixtures are translated rather than rewritten: each obligation cites the
    claim its `source_quote` lies in (the first claim when it has none or it
    lands nowhere), and takes the type `_synthesized_type` reads off it. A
    fixture already in synthesis shape is passed through.

    Every claim the answer leaves uncited is listed with a reason, so a test
    about something else does not have its verdict bounded by mandate coverage.
    A test about uncited claims states `uncited` itself and is left alone.
    """
    claims = _claims_from_prompt(**kwargs)
    claim_ids = [claim_id for claim_id, _ in claims] or _supplied_enum("claim_id", **kwargs)
    obligations: list[dict] = []
    for obligation in response.get("obligations") or []:
        if "claim_id" in obligation:
            obligations.append(obligation)
            continue
        quote = _squash(obligation.get("source_quote") or "")
        cited = next(
            (
                cid
                for cid, text in claims
                if quote and (quote in _squash(text) or _squash(text) in quote)
            ),
            claim_ids[0] if claim_ids else "",
        )
        obligations.append(
            {
                "id": obligation["id"],
                "reason": "test double",
                "claim_id": cited,
                "more_claim_ids": [],
                "type": _synthesized_type(obligation),
                "description": obligation.get("description", obligation["id"]),
                "observable_behavior": obligation.get("observable_behavior", "..."),
                "explicit": obligation.get("explicit", True),
                "importance": obligation.get("importance", "normal"),
            }
        )
    if "uncited" in response:
        return {"obligations": obligations, "uncited": response["uncited"]}
    cited_ids = {o["claim_id"] for o in obligations} | {
        cid for o in obligations for cid in o.get("more_claim_ids", [])
    }
    return {
        "obligations": obligations,
        "uncited": [
            {"claim_id": cid, "reason": "test double: supports no obligation"}
            for cid in claim_ids
            if cid not in cited_ids
        ],
    }


def _completed(response: dict, **kwargs) -> dict:
    """Fill an empty response list from the ids the call supplied.

    Two stages reject an under-filled answer rather than absorbing it, so `[]`
    is not the neutral stand-in it used to be — a double returning one is not a
    no-op checker but a broken one:

    - decomposition (M1.2.r2, #217) — a response disposing nothing does not parse;
    - recommendations (#218) — a weak obligation with no recommendation is an
      error, not an absence.

    Rather than make every fixture restate ids it never cared about, the doubles
    complete both. A test that IS about either names them explicitly, and a
    non-empty list is left alone.
    """
    if not isinstance(response, dict):
        return response
    if _schema_name(**kwargs) == "_Synthesis":
        return synthesis_answer(response, **kwargs)
    # Unit classification (#436): every unit feeds claims unless a fixture says
    # otherwise. The ids come from the call's own enum, because no fixed dict can
    # name the units of a mandate it never saw.
    if _schema_name(**kwargs) == "_UnitDecisions" and "decisions" not in response:
        return {
            "decisions": [
                {"unit_id": unit_id, "reason": "test double", "decision": "feeds"}
                for unit_id in _supplied_enum("unit_id", **kwargs)
            ]
        }
    # Defect enumeration asks about ONE criterion per call and constrains
    # `obligation_id` to it, so a fixed fixture cannot name it. Filled from the
    # call's own enum, exactly as the recommendation branch below does — a blank
    # would otherwise be scanned as an id the call never supplied and file an
    # unusable-answer finding in every unrelated test (#313).
    if _schema_name(**kwargs) == "_Enumeration" and not response.get("obligation_id"):
        supplied = _supplied_enum("obligation_id", **kwargs)
        return {**response, "obligation_id": supplied[0] if supplied else ""}
    if response.get("mappings") == []:
        # Since #302 a candidate test the response passes over is recorded as a
        # judgment not obtained, and drives the run's unmapped obligations to
        # `indeterminate`. So `[]` no longer means "these tests evidence
        # nothing" — that has to be SAID, one entry per test with an empty
        # `obligation_ids`, which is what the stage's own prompt asks for and
        # what a real response does. A double returning a bare `[]` against a
        # non-empty batch is now the broken kind, not the neutral kind.
        return {
            **response,
            "mappings": [
                {"test_id": test_id, "obligation_ids": [], "rationale": "test double"}
                for test_id in _candidate_tests(**kwargs)
            ],
        }
    if response.get("verdicts") == []:
        # Same reason: #302 records a pair the response passed over, so "none of
        # these pairs are the same requirement" has to be stated per pair.
        return {
            **response,
            "verdicts": [
                {"pair_id": pair_id, "same_requirement": False, "reason": "test double"}
                for pair_id in _pairs_asked_about(**kwargs)
            ],
        }
    if response.get("recommendations") == []:
        # Keyed on the DEFECT since #316: the recommendation stage's unit is one
        # uncovered defect, and the response carries no `plausible_defect` — that
        # field is copied from the defect record rather than restated, so a
        # double supplying one would be answering a question no longer asked.
        return {
            **response,
            "recommendations": [
                {
                    "defect_id": defect_id,
                    "required_inputs": "inputs where the defect changes the outcome",
                    "boundary_conditions": "none",
                    "expected_output": "the criterion holds",
                    "required_assertions": ["asserts the criterion"],
                    "repo_conventions": "follow the existing test module",
                }
                for defect_id in _supplied_enum("defect_id", **kwargs)
            ],
        }
    return response


def client_returning(
    response: dict,
    model: str = _DEFAULT_MODEL,
    embedding_fn=None,
) -> ModelClient:
    """A client whose every call returns the same fixed response."""

    def completion_fn(**kwargs):
        chosen = response
        if _schema_name(**kwargs) == "_UnitDecisions":
            chosen = {}
        elif _schema_name(**kwargs) == "_Verdicts" and "verdicts" not in response:
            # Linking (#449 runs it wherever synthesis runs). A fixture written
            # for another stage says nothing about duplicates, so every pair is
            # answered "not the same requirement".
            chosen = {"verdicts": []}
        # `_Synthesis` gets `response` itself: `synthesis_answer` translates a
        # decomposition-shaped fixture into the obligations synthesis returns.
        return _fake_response(json.dumps(_completed(chosen, **kwargs)))

    return ModelClient(
        model=model,
        mode=Mode.RECORD,
        store=TranscriptStore(tempfile.mkdtemp()),
        completion_fn=completion_fn,
        embedding_model=DEFAULT_EMBEDDING_MODEL,
        embedding_fn=embedding_fn or constant_embedding_fn,
    )


def model_client_with(completion_fn, model: str = _DEFAULT_MODEL, embedding_fn=None) -> ModelClient:
    """A client backed by a caller-supplied `completion_fn`.

    For tests that need to vary the answer per call — which partitioned stages
    do by construction, since a single fixed response cannot tell "every batch
    was asked" from "one batch was".
    """
    return ModelClient(
        model=model,
        mode=Mode.RECORD,
        store=TranscriptStore(tempfile.mkdtemp()),
        completion_fn=completion_fn,
        embedding_model=DEFAULT_EMBEDDING_MODEL,
        embedding_fn=embedding_fn or constant_embedding_fn,
    )


def message_text(message: dict) -> str:
    """The text of one message as the provider received it.

    A plain string for most providers. For Anthropic the client marks the end of
    the reusable opening on a content block (`llm.mark_reusable_opening`), so that
    one message arrives as a list of text blocks. A test reading what was SENT has
    to accept both, or it tests the provider rather than the stage.
    """
    content = message["content"]
    if isinstance(content, str):
        return content
    return "".join(block["text"] for block in content)


def sent_text(messages: list[dict], separator: str = "\n") -> str:
    """Every message's text, as sent, joined — see `message_text`."""
    return separator.join(message_text(message) for message in messages)


def client_answering_per_call(
    responder, model: str = _DEFAULT_MODEL, embedding_fn=None
) -> tuple[ModelClient, list[dict]]:
    """A client that answers each call from the prompt it was given.

    Returns the client and a list that accumulates one entry per call —
    `{"prompt": ..., "response": ...}` — so a test can assert what was asked as
    well as what came back. Needed for partitioned stages, where a single fixed
    response cannot distinguish "every batch was asked" from "one batch was".
    """
    calls: list[dict] = []

    def completion_fn(**kwargs):
        prompt = sent_text(kwargs["messages"])
        response = responder(prompt)
        calls.append({"prompt": prompt, "response": response})
        return _fake_response(json.dumps(response))

    client = ModelClient(
        model=model,
        mode=Mode.RECORD,
        store=TranscriptStore(tempfile.mkdtemp()),
        completion_fn=completion_fn,
        embedding_model=DEFAULT_EMBEDDING_MODEL,
        embedding_fn=embedding_fn or constant_embedding_fn,
    )
    return client, calls


def client_capturing_schemas(
    response: dict, model: str = _DEFAULT_MODEL, embedding_fn=None
) -> tuple[ModelClient, list[dict]]:
    """A client returning a fixed response, recording the schema each call sent.

    The response schema is now part of what a stage produces, not just plumbing:
    the ids a call supplies are constrained there, so "the constraint reached the
    provider" is only assertable by looking at the schema actually sent (#163).
    """
    schemas: list[dict] = []

    def completion_fn(**kwargs):
        schemas.append(kwargs["response_format"]["json_schema"]["schema"])
        return _fake_response(json.dumps(response))

    client = ModelClient(
        model=model,
        mode=Mode.RECORD,
        store=TranscriptStore(tempfile.mkdtemp()),
        completion_fn=completion_fn,
        embedding_model=DEFAULT_EMBEDDING_MODEL,
        embedding_fn=embedding_fn or constant_embedding_fn,
    )
    return client, schemas


def make_obligation(obligation_id: str, description: str, typ: ObligationType) -> Obligation:
    """A minimal but valid Obligation for tests that don't exercise its
    importance/explicitness/observable-behavior fields directly."""
    return Obligation(
        id=obligation_id,
        description=description,
        type=typ,
        importance="critical",
        explicit=True,
        observable_behavior="...",
    )


def client_dispatching(
    responses_by_schema: dict,
    model: str = _DEFAULT_MODEL,
    temperature: float = 0.0,
    seed: int | None = None,
    embedding_fn=None,
    capture: list | None = None,
    usage: dict | None = None,
) -> ModelClient:
    """A client for multi-call hooks: each call returns the response keyed by
    its response schema's class name (e.g. `_Decomposition`, `_Coverage`).

    Determinism controls are settable because a review's provenance now reports
    the client that made the calls (#160): a double that hardcoded them would
    make provenance describe the double instead of the run under test.

    Pass `capture` to collect each call as `{"schema", "prompt"}`. A test about
    which obligations a stage was GIVEN cannot be written against the response —
    an obligation that was offered and then discarded produces the same output
    as one that was never offered, and those are different behaviours (#266).

    Pass `usage` to control what each call reports having cost. Only a test
    about cost accounting needs it; the default stands in for a provider whose
    figures nobody is asserting on (#264).
    """

    # Defaults underneath, so a test names only the stages it is about. Adding a
    # pipeline stage would otherwise break every multi-call test at once, which
    # is a maintenance cost with no diagnostic value: a coverage test has no
    # opinion about obligation linking and should not have to state one.
    dispatch = {**_EMPTY_BY_SCHEMA, **responses_by_schema}
    # A test written against the per-requirement path names `_Decomposition`.
    # Since #449 synthesis builds the obligations, so that answer is what
    # synthesis is given, translated by `synthesis_answer`.
    if "_Synthesis" not in responses_by_schema and "_Decomposition" in responses_by_schema:
        dispatch["_Synthesis"] = responses_by_schema["_Decomposition"]

    def completion_fn(**kwargs):
        schema_name = kwargs["response_format"]["json_schema"]["name"]
        if capture is not None:
            capture.append(
                {
                    "schema": schema_name,
                    "prompt": sent_text(kwargs["messages"]),
                    # The messages as sent, not just their text. A test about
                    # what a stage was GIVEN can use `prompt`; a test about how
                    # the request is ORDERED needs the boundaries, which the
                    # join destroys (#265).
                    "messages": [dict(m) for m in kwargs["messages"]],
                }
            )
        return _fake_response(json.dumps(_completed(dispatch[schema_name], **kwargs)), usage=usage)

    return ModelClient(
        model=model,
        # RECORD, always: an injected completion_fn is only ever reached on the
        # live path, so a REPLAY double would find an empty store and raise.
        mode=Mode.RECORD,
        store=TranscriptStore(tempfile.mkdtemp()),
        temperature=temperature,
        seed=seed,
        completion_fn=completion_fn,
        embedding_model=DEFAULT_EMBEDDING_MODEL,
        embedding_fn=embedding_fn or constant_embedding_fn,
    )


# An empty result per pipeline response schema (schemas are strict, so each
# needs exactly its own field). A client returning these finds nothing at every
# step — the "no-op checker" stand-in for tests that exercise the harness loop
# (fixture -> case -> run -> score) or CLI plumbing rather than any model
# judgment. Since M7.4's shared pipeline, `run_check` makes real model calls, so
# these tests must inject a client instead of relying on an empty skeleton.
_EMPTY_BY_SCHEMA = {
    # The run label (#492), the last call of every check and decompose run.
    "_Label": {"label": "A test task"},
    # Unit classification (#436). Completed by `_completed` from the call's unit
    # ids, every unit marked `feeds`.
    "_UnitDecisions": {},
    # Synthesis (#437, #449): no obligations, every claim listed as uncited with
    # a reason (filled in by `synthesis_answer`).
    "_Synthesis": {"obligations": []},
    # Every pair comes back "not the same requirement", so the de-duplication
    # pass runs its full sweep and merges nothing — a test's derived obligations
    # reach the rest of the pipeline exactly as it wrote them (#144).
    #
    # An empty `verdicts` list would do the same thing here, and is what the
    # other stages' defaults look like. It is spelled this way because the
    # completion helper fills a supplied-id enum when it sees one, so the double
    # answers the pairs it was actually given rather than none of them.
    "_Verdicts": {"verdicts": []},
    # Defect enumeration (#313). `obligation_id` is filled in by the completion
    # helper from the supplied-id enum, so the double answers about the criterion
    # it was actually asked about. No defects and a reason for the empty set,
    # which is a valid answer rather than a degenerate one — and the stage is
    # advisory, so a test with no opinion about defects gets a review whose
    # verdict and ratings are what they were before this stage existed.
    "_Enumeration": {
        "obligation_id": "",
        "defects": [],
        "reason": "No defects were enumerated by this test's model double.",
    },
    # Pair judgement's fallback (#385): the model is asked about one pair only
    # when Jev is unsure, and answers yes or no. With the enumeration default
    # above producing no defects, no pair is ever formed in most fixtures, and
    # a test about pair verdicts passes a `FakeJev` that decides on its own.
    "_Fails": {"fails": False},
    "_Mappings": {"mappings": []},
    "_Discrimination": {"discriminations": []},
    "_Coverage": {"classifications": []},
    "_Detections": {"unrequested_changes": []},
    # Risk of an unrequested change (DR-485), asked of every one. Not risky by
    # default, so a test with no opinion about risk gets the verdict it got
    # before risk could move it.
    "_RiskJudgment": {
        "risky": False,
        "risk_rationale": "No existing behaviour changes (test double).",
    },
    "_Judgments": {"resolutions": []},
    "_Recommendations": {"recommendations": []},
    "_Mismatches": {"mismatches": []},
}


class FakeJev(JevProvider):
    """Jev, answered by a rule instead of the service (#385).

    `probability(defect, test_name)` gets the defect as Jev is shown it — its
    description first, then its expected and defective behaviour — and the
    test's name, because the request carries no ids. Every state Jev was sent is
    kept in `states`, so a test can assert on what Jev was shown and on how many
    pairs it was asked about.

    It goes through `JevProvider` and so through `replay_or_run`, recorded in
    the client's store like the real thing: a fake that bypassed recording
    would leave the replay path untested by every test that uses it.
    """

    def __init__(self, probability=lambda defect, test_name: 0.1):
        self.states: list[dict] = []
        self._probability = probability
        super().__init__(post_fn=self._post)

    def _post(self, url, body, headers):
        state = body["state"]
        self.states.append(state)
        return 200, {
            "answers": {"fails": {"noul": self._probability(state["defect"], state["test_name"])}},
            "model": "jev-test-double",
            "usage": {"input_tokens": 100, "output_tokens": 1},
        }

    def pairs_asked(self) -> list[tuple[str, str]]:
        """(first line of the defect, test name) for every call, in call order."""
        return [(state["defect"].splitlines()[0], state["test_name"]) for state in self.states]


def client_finding_nothing(
    model: str = _DEFAULT_MODEL,
    temperature: float = 0.0,
    seed: int | None = None,
) -> ModelClient:
    """A client whose every pipeline call returns an empty result — the
    checker runs end to end and reports nothing found."""
    return client_dispatching(_EMPTY_BY_SCHEMA, model=model, temperature=temperature, seed=seed)


# --- Recorded prompt-quality corpus (#146) ---------------------------------
#
# The helpers above inject a hand-authored response: the test supplies the very
# answer the code is supposed to obtain, so it verifies plumbing and says
# nothing about whether the PROMPT elicits that answer. Editing a prompt cannot
# fail such a test (#138).
#
# `recorded_client` closes that gap. It replays a committed corpus of REAL model
# responses, so an assertion over its output is an assertion about real model
# behaviour — while still replaying byte-identically, with no API key and no
# live call in CI.
#
# The enforcement is free: `request_key` hashes the whole request, including the
# system prompt, so EDITING A PROMPT IS A CACHE MISS. The test then fails with
# `TranscriptNotFoundError`, which is exactly the signal that a prompt changed
# and has not been re-verified.
#
# To re-record after an intentional prompt change:
#     ACCEPTANCE_RECORD=1 pytest tests/prompts -q
# That makes live calls AND runs the assertions against the real responses, so
# a prompt that degrades quality fails instead of silently re-recording.
#
# Recorded ONLY against archetype fixtures, never against this repo's own
# dogfood runs: a transcript embeds the full request, so recording a dogfood run
# would commit our own diffs and task text into test fixtures.
RECORDED_TRANSCRIPTS = pathlib.Path(__file__).parent / "fixtures" / "transcripts"

# Models the corpus is allowed to hold recordings for.
#
# The tool routes through LiteLLM so the model can be swapped to compare quality
# and cost (M0.4), and that claim needs the same recorded evidence as every
# other capability — otherwise provider-agnosticism is the one thing asserted
# only by hand. So the corpus is deliberately multi-model rather than pinned to
# the single production model.
#
# It stays a CLOSED set, not "any model": a recording's whole value is that it
# reflects a model the tool actually runs, and an unlisted model in the corpus
# means something recorded that should not have. Add a model here deliberately.
#
# `anthropic/claude-sonnet-5-5` is the default since #413 and holds most of the
# corpus. The other two are the models `test_disposition_prompt.py` names
# outright, so they stay replayed after the default moved: `gpt-5.4-mini` was the
# default before it, and `claude-sonnet-5` is the recording that first showed a
# call completing against a provider that drops our controls (#158).
APPROVED_CORPUS_MODELS = (
    "anthropic/claude-sonnet-5-5",
    "openai/gpt-5.4-mini",
    "anthropic/claude-sonnet-5",
)


def recording_enabled() -> bool:
    return os.environ.get("ACCEPTANCE_RECORD") == "1"


def replaying_client(model: str | None = None, completion_fn=None) -> ModelClient:
    """A client pinned to REPLAY against the committed corpus, whatever the
    environment says.

    For tests that deliberately MISS the corpus (e.g. proving a prompt edit is
    detected). Such a test must never be able to record: under RECORD a miss
    becomes a live call that writes a junk transcript into the committed
    fixtures — and a stray entry can satisfy a lookup that should have missed,
    silently disabling the very detection being tested. Use this rather than
    relying on an env var being unset."""
    return _corpus_config(model, Mode.REPLAY).build_client(completion_fn)


def recorded_client(model: str | None = None) -> ModelClient:
    """Replay the committed corpus of real model responses (record with
    ACCEPTANCE_RECORD=1). A missing transcript means the prompt changed."""
    return _corpus_config(model, Mode.RECORD if recording_enabled() else Mode.REPLAY).build_client()


def empty_corpus_client(root, model: str | None = None) -> ModelClient:
    """Replay against an EMPTY store, under the same determinism controls as
    the real corpus — so a lookup differs from `replaying_client()` only in the
    backing store, and a miss proves the corpus is load-bearing rather than
    proving the controls happened to differ."""
    config = _corpus_config(model, Mode.REPLAY)
    return config.model_copy(update={"transcript_root": root}).build_client()


def _corpus_config(model: str | None, mode: Mode):
    """Build the corpus client from `RunConfig` rather than constructing a
    `ModelClient` by hand, so it inherits EVERY production determinism control
    — model, temperature, and seed — from one source of truth.

    Constructing directly silently dropped the seed, so the corpus would not
    have reflected how the tool actually runs (#154). The same argument as
    recording against the production model applies to the controls that shape
    the response."""
    from acceptance.config import DEFAULT_MODEL, RunConfig

    return RunConfig(
        model=model or DEFAULT_MODEL,
        mode=mode,
        transcript_root=RECORDED_TRANSCRIPTS,
    )


class FakeAnthropic:
    """Stands in for the Anthropic SDK client on the native path (#432).

    Answers the four things `providers.AnthropicAdapter` and `MessageBatcher`
    ask of the SDK — a message, a token count, a model's output ceiling, and the
    batch endpoints — with no network. Every request it receives is kept, so a
    test can assert what was sent.

    The answer drifts with each call, so a test can tell a replayed answer from
    a fresh one. `responder` answers a request's params with the reply's text;
    unset, every call is answered as `{"supported": true, "rationale": ...}`.
    """

    def __init__(self, usage: dict | None = None, max_tokens: int = 128_000) -> None:
        self.calls = 0
        self.responder = None
        self.usage = usage or {
            "input_tokens": 1000,
            "output_tokens": 200,
            "cache_read_input_tokens": 0,
            "cache_creation_input_tokens": 0,
        }
        self.max_output = max_tokens
        #: Params of each direct `messages.create`, without the timeout.
        self.direct: list[dict] = []
        self.timeouts: list = []
        self.counted: list[dict] = []
        self.retrieved: list[str] = []
        self.batches: list[dict] = []
        #: How each batch's results come back, in order; absent means succeeded.
        self.outcomes: list = []
        #: Exceptions `messages.create` raises before answering, in order.
        self.failures: list[BaseException] = []
        self.tokens_per_count: int | None = None
        self.messages = SimpleNamespace(
            create=self._create,
            count_tokens=self._count_tokens,
            batches=SimpleNamespace(
                create=self._batch_create, retrieve=self._batch_retrieve, results=self._results
            ),
        )
        self.models = SimpleNamespace(retrieve=self._retrieve)

    def message(self, params: dict) -> dict:
        self.calls += 1
        if self.responder is not None:
            text = self.responder(params)
        else:
            text = json.dumps({"supported": True, "rationale": f"answer #{self.calls}"})
        return {
            "id": f"msg_{self.calls}",
            "type": "message",
            "role": "assistant",
            "model": params["model"],
            "content": [{"type": "text", "text": text}],
            "stop_reason": "end_turn",
            "stop_sequence": None,
            "usage": dict(self.usage),
        }

    def _create(self, timeout=None, **params) -> dict:
        self.direct.append(params)
        self.timeouts.append(timeout)
        if self.failures:
            raise self.failures.pop(0)
        return self.message(params)

    def _count_tokens(self, **params) -> SimpleNamespace:
        self.counted.append(params)
        if self.tokens_per_count is not None:
            return SimpleNamespace(input_tokens=self.tokens_per_count)
        text = json.dumps(params.get("system", "")) + json.dumps(params["messages"])
        return SimpleNamespace(input_tokens=len(text) // 4)

    def _retrieve(self, model: str) -> SimpleNamespace:
        self.retrieved.append(model)
        return SimpleNamespace(id=model, max_tokens=self.max_output)

    def _batch_create(self, requests) -> SimpleNamespace:
        batch = {"id": f"batch_{len(self.batches)}", "requests": list(requests)}
        self.batches.append(batch)
        return SimpleNamespace(id=batch["id"], processing_status="in_progress")

    def _batch_retrieve(self, batch_id) -> SimpleNamespace:
        return SimpleNamespace(id=batch_id, processing_status="ended")

    def _results(self, batch_id):
        batch = next(b for b in self.batches if b["id"] == batch_id)
        outcome = self.outcomes.pop(0) if self.outcomes else "succeeded"
        for request in batch["requests"]:
            if outcome == "missing":
                continue
            if outcome == "succeeded":
                result = SimpleNamespace(type="succeeded", message=self.message(request["params"]))
            elif outcome in ("expired", "canceled"):
                result = SimpleNamespace(type=outcome)
            else:
                error = SimpleNamespace(type=outcome, message="the provider said no")
                result = SimpleNamespace(type="errored", error=SimpleNamespace(error=error))
            yield SimpleNamespace(custom_id=request["custom_id"], result=result)

    def batched_bodies(self) -> list[dict]:
        return [request["params"] for batch in self.batches for request in batch["requests"]]


def use_fake_anthropic(monkeypatch, fake: FakeAnthropic | None = None) -> FakeAnthropic:
    """Answer every native Anthropic call in this test from `fake`.

    Replaces the one factory both the direct path and the batcher build their
    SDK client from, so nothing on the native path can reach the network.
    """
    from acceptance import providers

    fake = fake or FakeAnthropic()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-never-sent")
    monkeypatch.setattr(providers, "_default_sdk_client", lambda: fake)
    return fake
