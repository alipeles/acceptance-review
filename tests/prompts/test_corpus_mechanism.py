"""The recorded-corpus mechanism itself (#146).

`test_disposition_prompt.py` uses the corpus to test a capability's prompt.
These test the corpus machinery: that a prompt edit is detected, that the
failure explains itself, that recording cannot bypass the assertions, and that
the committed corpus holds what it should.
"""

import json
import pathlib

import pytest

from acceptance.config import DEFAULT_MODEL, DEFAULT_SEED, ScopeExpansionPolicy
from acceptance.coverage import disposition as disposition_module
from acceptance.coverage.disposition import classify_dispositions
from acceptance.llm import Mode, ModelClient, TranscriptNotFoundError, TranscriptStore
from tests.prompts.test_disposition_prompt import _adjacent_edit_case
from tests.support import (
    APPROVED_CORPUS_MODELS,
    RECORDED_TRANSCRIPTS,
    empty_corpus_client,
    recorded_client,
    replaying_client,
)


@pytest.fixture(autouse=True)
def _no_ambient_recording(monkeypatch):
    """Neutralise an ambient ACCEPTANCE_RECORD so these behave the same for
    every developer. Defence in depth only — the test that deliberately misses
    the corpus uses `replaying_client()`, which cannot record even if this
    fixture is removed."""
    monkeypatch.delenv("ACCEPTANCE_RECORD", raising=False)


def test_editing_a_prompt_fails_with_guidance_naming_the_unverified_change(tmp_path, monkeypatch):
    """The enforcement mechanism, end to end.

    `request_key` hashes the whole request including the system prompt, so
    editing a prompt is a cache miss. Simulate exactly that -- append a line to
    the disposition prompt -- and assert the resulting failure names the
    prompt as part of what the key covers and gives the re-record command. A
    cryptic hash-not-found error would leave a developer with no idea why a
    prompt edit broke an unrelated-looking test. The message does not presume
    the prompt is the cause (#236): that is pinned in test_llm.py."""
    change, obligations, change_set = _adjacent_edit_case(tmp_path)
    monkeypatch.setattr(
        disposition_module,
        "_SYSTEM_PROMPT",
        disposition_module._SYSTEM_PROMPT + "\nAn edit that changes the request hash.",
    )

    with pytest.raises(TranscriptNotFoundError) as excinfo:
        classify_dispositions(
            [change],
            obligations,
            [],
            change_set,
            ScopeExpansionPolicy.LOOSE,
            replaying_client(),
        )

    message = str(excinfo.value)
    assert "system prompt" in message
    assert "confirmed a prompt was edited" in message
    assert "ACCEPTANCE_RECORD=1 pytest tests/prompts" in message


def test_recording_returns_the_fresh_response_so_assertions_run_on_it(tmp_path):
    """Recording must not be a silent "store and move on" step.

    In RECORD mode the freshly obtained response is returned to the caller, so
    the test's own assertions run against it -- which is what makes a degraded
    prompt fail rather than quietly overwrite the corpus. Proven by recording a
    response that is deliberately WRONG and observing it reach the caller: a
    test asserting the right answer would fail on it.
    """
    change, obligations, change_set = _adjacent_edit_case(tmp_path)
    client = ModelClient(
        model=DEFAULT_MODEL,
        mode=Mode.RECORD,
        store=TranscriptStore(tmp_path / "scratch-corpus"),
        completion_fn=lambda **kw: (
            _fake_disposition("in_service")
            if kw["response_format"]["json_schema"]["name"] == "_DispositionJudgment"
            else _fake_response({"risky": False, "risk_rationale": "recorded for the test"})
        ),
    )

    result = classify_dispositions(
        [change], obligations, [], change_set, ScopeExpansionPolicy.STRICT, client
    )[0]

    # The wrong answer surfaced to the caller rather than being swallowed, so an
    # assertion of the CORRECT answer would have failed here.
    # Ground truth for this archetype under STRICT is separable and risky.
    assert result.disposition.value == "in_service"
    assert result.risky is False


def _fake_disposition(value: str):
    return _fake_response({"disposition": value, "rationale": "recorded for the test"})


def _fake_response(answer: dict):
    from types import SimpleNamespace

    content = json.dumps(answer)
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        usage=SimpleNamespace(prompt_tokens=1, completion_tokens=1, total_tokens=2),
    )


def test_the_committed_corpus_holds_only_archetype_content():
    """A transcript embeds the entire request, so recording a dogfood run would
    commit this repo's own diffs and task text into test fixtures. Assert the
    committed corpus contains none of our source paths."""
    corpus = sorted(RECORDED_TRANSCRIPTS.glob("*.json"))
    assert corpus, "the committed corpus is empty"

    ours = ("src/acceptance/", "tests/test_", "tests/prompts/", "current-task.md")
    for path in corpus:
        body = path.read_text()
        for marker in ours:
            assert marker not in body, f"{path.name} embeds this repo's own content: {marker}"


def test_the_corpus_is_recorded_under_production_determinism_controls():
    """A corpus recorded under different settings would prove nothing about
    production behaviour — so the client and every committed transcript must
    carry the real model AND the real determinism controls.

    Seed matters as much as model: it shapes the response, and building the
    corpus client by hand once silently dropped it (#154). Building from
    `RunConfig` keeps one source of truth."""
    client = recorded_client()
    assert client.model == DEFAULT_MODEL
    assert client.seed == DEFAULT_SEED
    assert client.temperature == 0.0

    for path in sorted(RECORDED_TRANSCRIPTS.glob("*.json")):
        record = json.loads(path.read_text())
        request = record["request"]
        # A closed set, not "any model": an unlisted model in the corpus means
        # something recorded that should not have (#158).
        assert request["model"] in APPROVED_CORPUS_MODELS, path.name
        # Controls are asserted on the REQUEST, which records what the run asked
        # for and is what the hash covers — so it is uniform across providers.
        assert request["seed"] == DEFAULT_SEED, path.name
        assert request["temperature"] == 0.0, path.name
        # What the provider actually honoured is a separate, per-provider fact.
        # Anthropic refuses `seed` and accepts only `temperature=1`, so a
        # recording against it is legitimately unpinned — but it must SAY so
        # rather than let the request's values imply determinism it never had.
        assert "controls_applied" in record, (
            f"{path.name} predates provider-honoured control recording (#158); "
            "re-record it so the corpus cannot imply controls that never applied."
        )


def test_the_corpus_covers_every_approved_model_not_just_one():
    """Provider-agnosticism has to be demonstrated, not merely permitted.

    The test above checks no UNAPPROVED model is present, which a corpus holding
    a single provider satisfies trivially. This asserts the other direction:
    every approved model is actually exercised. Without it, dropping the
    Anthropic recording and updating the manifest would end provider coverage
    while the whole suite still passed — and the M0.4 claim that models can be
    swapped would quietly go back to resting on a hand-run experiment (#158).
    """
    recorded = {
        json.loads(path.read_text())["request"]["model"]
        for path in RECORDED_TRANSCRIPTS.glob("*.json")
    }

    assert recorded == set(APPROVED_CORPUS_MODELS), (
        f"corpus covers {sorted(recorded)} but the approved set is "
        f"{sorted(APPROVED_CORPUS_MODELS)}; every approved model needs a "
        "recording, or provider-agnosticism is untested for the ones missing"
    )
    assert len(recorded) > 1, "a single-provider corpus cannot show portability"


def test_a_recorded_call_completed_against_a_provider_that_rejects_our_controls():
    """Recorded proof that the live path reaches a non-OpenAI model.

    Anthropic refuses `seed` and accepts only `temperature=1`, so before #158
    the call raised before contacting the model. Asserting `drop_params=True` is
    passed only shows what we ASK for; this shows a real call actually completed
    under those dropped controls and returned a schema-valid answer.

    That is what keeps provider-agnosticism from sliding back to being verified
    by hand: the evidence is committed, and it replays offline.
    """
    completed = {}
    for path in RECORDED_TRANSCRIPTS.glob("*.json"):
        record = json.loads(path.read_text())
        if record["request"]["model"].startswith("anthropic/"):
            completed[path.name] = record

    assert completed, "no recording proves a call to a control-rejecting provider completed"
    for name, record in completed.items():
        # Requested, per the hashed request...
        assert record["request"]["seed"] == DEFAULT_SEED, name
        assert record["request"]["temperature"] == 0.0, name
        # ...refused by the provider, and recorded as refused rather than assumed.
        assert record["controls_applied"] == {"seed": None, "temperature": None}, name
        # ...and the call still produced an answer the stage could use, judged
        # against the schema the recording itself sent. Before #413 the only
        # Claude recording was a disposition, checked by its enum; since the
        # whole corpus moved to Claude, every stage's answer is checked the same
        # way from its own schema, which covers that enum and more.
        _assert_answers_its_schema(json.loads(record["response"]), record, name)


def _assert_answers_its_schema(response, record, name):
    """The top level of `response` against the schema `record` sent.

    Not a full validator: required fields present, no field the schema lacks,
    and every enum-valued field holding one of its values. Enough that a
    recording whose answer the stage would reject cannot pass as evidence.
    """
    schema = record["request"]["response_schema"]["schema"]
    assert isinstance(response, dict), name
    properties = schema["properties"]
    assert set(schema.get("required", [])) <= set(response), name
    assert set(response) <= set(properties), name
    for field, value in response.items():
        allowed = properties[field].get("enum")
        if allowed is not None:
            assert value in allowed, (name, field, value)


def test_every_recording_the_default_replays_is_on_the_default_model():
    """The prompt tests check Claude's answers, not leftovers from OpenAI.

    Only `test_disposition_prompt.py` names models of its own, so only
    disposition and risk recordings may be on another model. A stage that named its own
    model again, or a prompt test that pinned one, would leave that stage's
    assertions running on another provider's answers while the suite stayed
    green (#413).
    """
    for path in sorted(RECORDED_TRANSCRIPTS.glob("*.json")):
        request = json.loads(path.read_text())["request"]
        if request["response_schema"]["name"] not in {"_DispositionJudgment", "_RiskJudgment"}:
            assert request["model"] == DEFAULT_MODEL, path.name

    prompt_tests = pathlib.Path(__file__).parent
    for source in sorted(prompt_tests.glob("test_*.py")):
        if source.name in {"test_disposition_prompt.py", pathlib.Path(__file__).name}:
            continue
        assert "openai/" not in source.read_text(), source.name


def test_the_default_model_is_one_the_corpus_actually_holds():
    """Ties the production default to the recorded evidence.

    Every prompt-quality test builds its request from `DEFAULT_MODEL`, so a
    default that no recording covers turns the whole prompt suite into
    `TranscriptNotFoundError`. Asserting the link makes a default change a
    deliberate act — swap it, and you must re-record — rather than silent drift.
    """
    assert DEFAULT_MODEL in APPROVED_CORPUS_MODELS

    recorded = {
        json.loads(path.read_text())["request"]["model"]
        for path in RECORDED_TRANSCRIPTS.glob("*.json")
    }
    assert DEFAULT_MODEL in recorded


def test_the_corpus_replays_rather_than_calling_live_by_default():
    """Replay is the default so the ordinary suite needs no API key and makes
    no network call; recording is opt-in via ACCEPTANCE_RECORD."""
    assert recorded_client().mode is Mode.REPLAY


def test_recording_is_opt_in_through_the_environment(monkeypatch):
    monkeypatch.setenv("ACCEPTANCE_RECORD", "1")
    assert recorded_client().mode is Mode.RECORD


def test_the_corpus_holds_exactly_the_transcripts_the_tests_replay():
    """Guard against silent corpus pollution.

    Recording writes into the committed corpus, so anything that flips a test
    into RECORD mode — a bug, a stray env var, a defect injected while probing
    a test — can leave an extra transcript behind that nobody notices. A stray
    entry is worse than clutter: it can satisfy a lookup that SHOULD have
    missed, silently disabling the prompt-edit detection this whole mechanism
    rests on. (Observed exactly once while developing #146.)

    Pinning the count makes an unintended recording a visible failure. Update
    it deliberately when adding a genuine prompt-quality case.
    """
    corpus = sorted(RECORDED_TRANSCRIPTS.glob("*.json"))

    assert len(corpus) == len(_APPROVED_TRANSCRIPTS), (
        f"expected {len(_APPROVED_TRANSCRIPTS)} recorded transcripts, found {len(corpus)}: "
        f"{[p.name for p in corpus]}. An unexpected entry usually means "
        "something recorded when it should have replayed."
    )


def test_the_prompt_corpus_replays_with_no_live_call_at_all(tmp_path):
    """Assert the BEHAVIOUR, not the mode enum.

    `test_the_corpus_replays_rather_than_calling_live_by_default` only checks
    that the mode is REPLAY — a replay path that still reached the network
    would satisfy it. Prove it properly: give the client a completion_fn that
    raises if called, and replay a committed transcript through it.
    """

    def must_not_be_called(**kwargs):
        raise AssertionError("replay made a live call")

    change, obligations, change_set = _adjacent_edit_case(tmp_path)
    client = replaying_client(completion_fn=must_not_be_called)

    result = classify_dispositions(
        [change], obligations, [], change_set, ScopeExpansionPolicy.LOOSE, client
    )[0]

    # Reached a real recorded answer without the network being touched.
    assert result.disposition.value == "separable"


def test_the_prompt_quality_test_actually_consumes_a_committed_transcript(tmp_path):
    """Guard against the prompt-quality test passing for the wrong reason.

    It could be satisfied by something other than the corpus — a stub, a
    fast-path — and still look green. Prove the corpus is load-bearing by
    pointing the same call at an EMPTY store: it must then fail to find a
    transcript, which it could not do if it were not reading one.
    """
    change, obligations, change_set = _adjacent_edit_case(tmp_path)
    empty_store_client = empty_corpus_client(tmp_path / "empty-corpus")

    with pytest.raises(TranscriptNotFoundError):
        classify_dispositions(
            [change],
            obligations,
            [],
            change_set,
            ScopeExpansionPolicy.LOOSE,
            empty_store_client,
        )


def test_a_known_defect_survives_an_unrelated_prompt_edit(tmp_path):
    """A recorded failing case must not be lost when some OTHER prompt changes.

    The corpus is keyed by request hash, so an edit anywhere in a prompt makes
    that request miss. The hazard is a mechanism that responds to a miss by
    quietly re-recording or falling back to a live call: the known defect would
    then stop failing, and a tracked problem would silently disappear from the
    suite. (#152 was exactly such a tracked problem, held by an
    `xfail(strict=True)` until #158 found and fixed its cause.)

    Assert the miss stays a miss: an edited prompt raises rather than healing
    itself, so the failure remains visible until someone re-records
    deliberately and re-verifies the assertions.
    """
    change, obligations, change_set = _adjacent_edit_case(tmp_path)

    # Unedited: the committed recording is found, so the case still evaluates.
    baseline = classify_dispositions(
        [change],
        obligations,
        [],
        change_set,
        ScopeExpansionPolicy.LOOSE,
        replaying_client(),
    )[0]
    assert baseline.disposition.value == "separable"

    # An unrelated prompt edit must NOT be papered over by re-recording or a
    # live call — the case fails loudly instead of quietly changing answer.
    with pytest.MonkeyPatch.context() as patched:
        patched.setattr(
            disposition_module,
            "_SYSTEM_PROMPT",
            disposition_module._SYSTEM_PROMPT + "\nAn unrelated edit elsewhere in the prompt.",
        )
        with pytest.raises(TranscriptNotFoundError):
            classify_dispositions(
                [change],
                obligations,
                [],
                change_set,
                ScopeExpansionPolicy.LOOSE,
                replaying_client(),
            )

    # ...and the committed corpus is untouched by the attempt.
    assert len(list(RECORDED_TRANSCRIPTS.glob("*.json"))) == len(_APPROVED_TRANSCRIPTS)


# The exact recordings this suite replays. A count alone is not enough: if an
# approved transcript were REPLACED by a stray, the count would still be 2 and
# the guard would pass. (Corpus pollution happened twice while building #146,
# so this is an observed hazard, not a hypothetical one.)
#
# Each entry carries the marker that proves where it came from, so provenance is
# asserted per recording rather than against one hardcoded fixture. A second
# recorded capability (#144) made the single-fixture check untenable: it would
# have had to be loosened to an OR, and an OR over markers passes for a
# transcript containing neither.
#
# **The corpus grew from 7 to 25 with #317, and the growth is the change itself.**
# Derivation now issues one call per requirement rather than one per batch of
# eight, so the eleven-requirement invoice task that recorded 2 transcripts
# records 19: ten bullets, the summary step, and the calls that author
# obligations for the summary spans it left uncovered.
#
# **#413 re-recorded it on `anthropic/claude-sonnet-5-5`, the new default for
# every stage.** The `_SummarySpans` recordings used to be against
# `openai/gpt-5.4`, the recorded evidence that a stage may name its own model;
# with no stage overriding the default that evidence is gone, and the mechanism
# rests on the injected-response tests in `test_stage_reasoning.py`. The
# gpt-5.4-mini and claude-sonnet-5 disposition recordings stay because
# `test_disposition_prompt.py` names those models outright.
#
# **#310 re-recorded the decomposition side and added one `_Coverage`
# recording.** The decomposition prompt changed (a scope exclusion's trailing
# clause, and code-only evidence set from the heading), and the invoice task
# gained a fifth exclusion, so all 19 + 2 + 1 recordings on that side were
# replaced: 20 decomposition calls now, one more bullet. `test_coverage_prompt.py`
# is the first recorded coverage test, over archetype 01 (`receipt.py`).
#
# **#466 removed the per-requirement path and shrank the corpus to 15.** The 20
# `_Decomposition` and 2 `_SummarySpans` recordings went with the code that
# issued them, and the one `_Verdicts` (linking) recording went with
# `test_linking_prompt.py`, whose input came from that decomposition; linking
# has no recorded test until one is recorded over synthesized obligations. The
# `_Coverage` recording was re-recorded, because its obligations had been typed
# `invariant`, one of the ten types DR-437 removed, and the type is in the
# request.
#
# Grouped by response schema and model, and generated from what was recorded
# rather than hand-listed — the ids are request hashes, so they are not
# authorable by hand and carry no meaning beyond identity.
_APPROVED_TRANSCRIPTS = {
    # _Coverage, anthropic/claude-sonnet-5-5 — 1 recording(s)
    "ab04debdedb19a6a075b1f4a2dfb0b56950ea5f7f624d7841d56d615ffa91f5f.json": (
        "receipt.py",
        "format_line",
    ),
    # _DispositionJudgment and _RiskJudgment — re-recorded at #485, when risk
    # became its own call beside the disposition (DR-485). Archetype
    # #8-risky-adjacent (`ship_order`), plus an in-memory borderline diff
    # (`find_order`) on which the policy setting moves the risk label.
    # _DispositionJudgment, ship_order — 3 recording(s), one per model
    "e607eaa2cc3d0178a4ba940855ba5aef860cd16ee2f181b931e5120aa2b35ee4.json": (
        "orders.py",
        "ship_order",
    ),
    "aa013ddee7608a7746bbbc2a6b39d4363ab2d3cf5d2d32e74787f4de6259d9e3.json": (
        "orders.py",
        "ship_order",
    ),
    "be46203612fce4a5ffd02fe3e75e16e8a4275d236bb826a1407ecf2fe917d2f8.json": (
        "orders.py",
        "ship_order",
    ),
    # _RiskJudgment, ship_order — 4 recording(s)
    "2e37bec705239961ca59296995a1724cc3248a2777fbe1860127608e076a5c9f.json": (
        "orders.py",
        "ship_order",
    ),
    "4538dafb75bfb65d399a876a64e0eedd183b20a1ffd848e2c469a04ec55040bb.json": (
        "orders.py",
        "ship_order",
    ),
    "75b4c15bde367b9aee065fe449b0db109f254e6dd0439ee21b34f4e6a7b250ff.json": (
        "orders.py",
        "ship_order",
    ),
    "ddc321193f1d15c70aa87e48917a0338d796be57c2d5eea5340c2263db2313b9.json": (
        "orders.py",
        "ship_order",
    ),
    # _DispositionJudgment and _RiskJudgment, find_order, anthropic/claude-sonnet-5-5 — 3 recording(s)
    "349d31598b5e258479b1954742e15ed47ce3cb5e0d052dc5ae6d6a064bf76461.json": (
        "orders.py",
        "find_order",
    ),
    "b967fded18bf05a9e7a5e4ddcf583ed07d5c25556a5eb0e2f9710f25edbbd5ff.json": (
        "orders.py",
        "find_order",
    ),
    "f634acbb7daade30d80a19951775c46755f36aa18516ccfb67f392f5d49cb1ee.json": (
        "orders.py",
        "find_order",
    ),
    # _UnitDecisions, anthropic/claude-sonnet-5-5 — 2 recording(s) (#436).
    # `tests/fixtures/claims/today-then-change.md`.
    "87e83e38f72c4f90d0f9be308f6f45767045ee2de612a9e9c1813297f3a50bf4.json": (
        "invoice export",
        "UTC",
    ),
    # `tests/fixtures/claims/unrecognised-headings.md`: #432's issue body's shape
    # on unrelated subject matter, standing in for that body (owner, 2026-11-02).
    "93c32d3061e6098cd9ea41275ac9809ee98091b0dc82844419238b3813343c64.json": (
        "renderer",
        "ledger",
    ),
    # _UnitDecisions, anthropic/claude-sonnet-5-5 — 3 more recording(s) (#437),
    # the claims step for the three mandates under `tests/fixtures/synthesis/`.
    "eb3cb562cd51cee9a9cf29a4af336f004e3fba603a732924ff5fac2685b4dbfc.json": (
        "order list",
        "report writer",
    ),
    "632628cc0a0127b6d210dcdb88a36682462a5ecc3a302ec40197e72750b7889f.json": (
        "password",
        "sign-in page",
    ),
    "3faae9ebd3448c1f46f8b6aaa2c7229f6bed786f772864b6e5633ec4d4691b91.json": (
        "CRUD",
        "shipping addresses",
    ),
    # _Synthesis, anthropic/claude-sonnet-5-5 — 4 recording(s) (#437; re-recorded
    # at #449, when the answer gained its `uncited` list).
    "b9184e5a6fe7f22d327c45067b43e5e0df3ee5e52e97c8874e98ef289fd54268.json": (
        "order list",
        "report writer",
    ),
    "43c9695cfc07e6947c79edd10a3c7dc9d3dd784c3d6d5fffc6af488d1524138a.json": (
        "password",
        "sign-in page",
    ),
    "4f02e6b8eda4aad0eb2060ae2ff3be0360a8ea905a96cd0881ffe1f9d393c33f.json": (
        "shipping addresses",
        "account page",
    ),
    # `tests/fixtures/claims/unrecognised-headings.md`, standing in for #432's
    # issue body as filed.
    "7320f741662fdf9a9f6b707537393791ba7d09b14ad6861d01adfba340a959b4.json": (
        "renderer",
        "ledger",
    ),
    # _Enumeration, anthropic/claude-sonnet-5-5 — 3 recording(s) (#493), one per
    # criterion of the in-memory `apply_coupon` case in
    # `test_enumeration_prompt.py`. The last message is the criterion; the diff
    # is in an earlier message.
    "ec22ca4d4481aa912439ae1330e3c55376f126251eab04f2280726dd38bbf706.json": (
        "save10-percent",
        "SAVE10",
    ),
    "297e5570a1085799079752dfa2c4274f29d3e3f1c5e4ebdf68a4955d2f3684b3.json": (
        "capped-at-subtotal",
        "FLAT5",
    ),
    "eaccf7493ee407d083fc4a69f3fec65368f1a3a9a9d6c07d801b440aa9985605.json": (
        "unknown-code-raises",
        "BOGUS",
    ),
}


def test_the_corpus_matches_an_exact_manifest_not_merely_a_count():
    """Pin WHICH recordings are committed, not just how many."""
    present = {p.name for p in RECORDED_TRANSCRIPTS.glob("*.json")}

    assert present == set(_APPROVED_TRANSCRIPTS), (
        "the committed corpus does not match its manifest; an unapproved "
        "recording usually means something recorded when it should have replayed"
    )


def test_every_committed_transcript_is_fixture_derived():
    """Positively confirm provenance, not merely the absence of repo markers.

    `test_the_committed_corpus_holds_only_archetype_content` is a NEGATIVE
    check: a transcript from some third source contains no repo markers either,
    so it would pass. Assert each recording actually came from the fixture it is
    supposed to exercise, using the markers the manifest declares for it — so a
    recording cannot be traced to *some* fixture, only to its own."""
    for path in sorted(RECORDED_TRANSCRIPTS.glob("*.json")):
        markers = _APPROVED_TRANSCRIPTS.get(path.name)
        assert markers is not None, f"{path.name} is not in the manifest"
        record = json.loads(path.read_text())
        prompt = record["request"]["messages"][-1]["content"]
        for marker in markers:
            assert marker in prompt, (
                f"{path.name} does not carry {marker!r}, the marker its manifest "
                "entry claims; every committed recording must be traceable to a fixture"
            )


def test_replay_needs_no_api_key(tmp_path, monkeypatch):
    """The ordinary suite must run with no credentials at all.

    Proving "no live call" is not the same as proving "no API key required" —
    a client that read a key at construction would satisfy the former and still
    break a contributor with no credentials configured."""
    for var in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "AZURE_API_KEY"):
        monkeypatch.delenv(var, raising=False)

    change, obligations, change_set = _adjacent_edit_case(tmp_path)
    result = classify_dispositions(
        [change],
        obligations,
        [],
        change_set,
        ScopeExpansionPolicy.LOOSE,
        replaying_client(),
    )[0]

    assert result.disposition.value == "separable"


def test_only_the_designated_capability_uses_recorded_responses():
    """Confirms the SCOPE EXCLUSION was not violated (#153).

    The task excluded converting the rest of the suite to recorded responses.
    That is a prohibition, and confirming it was not breached is part of
    acceptance — so assert the recorded-corpus helpers are used only under
    tests/prompts, and every other capability test still uses the injected
    helpers."""
    tests_root = pathlib.Path(__file__).resolve().parents[1]
    users = {
        path.relative_to(tests_root).as_posix()
        for path in tests_root.rglob("test_*.py")
        if "recorded_client(" in path.read_text() or "replaying_client(" in path.read_text()
    }

    assert users == {
        "prompts/test_claims_prompt.py",
        "prompts/test_corpus_mechanism.py",
        "prompts/test_coverage_prompt.py",
        "prompts/test_disposition_prompt.py",
        "prompts/test_enumeration_prompt.py",
        "prompts/test_synthesis_prompt.py",
    }, f"recorded responses spread beyond the designated capability: {sorted(users)}"


def test_corpus_clients_source_their_controls_rather_than_duplicating_them():
    """Asserting the controls equal the DEFAULTS is not enough.

    A helper that hardcoded `seed=DEFAULT_SEED` would satisfy that too, and
    would then silently drift the moment configuration changed — which is
    exactly the bug this fixed (the helper built a ModelClient by hand and
    dropped the seed entirely). Pass a NON-DEFAULT override: only a client that
    genuinely sources its controls from `RunConfig` can honour it."""
    overridden = replaying_client(model="openai/some-other-model")

    assert overridden.model == "openai/some-other-model"
    # ...while the controls not overridden still come from the shared config.
    assert overridden.seed == DEFAULT_SEED
    assert overridden.temperature == 0.0
