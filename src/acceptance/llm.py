"""LLM-orchestration harness (M0.4, plan §3.2 "LLM orchestration boundary").

A thin layer between the checker's judgments and whatever model produces them:

- **Schema-constrained.** Every call names a pydantic `response_model`; the
  model is asked for that JSON schema and the reply is validated against it.
  A malformed reply raises `SchemaValidationError` — never silently accepted.
- **Provider-agnostic.** The model is a configuration string
  (`anthropic/claude-sonnet-5-5`, `openai/gpt-...`) and providers can be
  compared on quality and cost without touching call sites. The provider the
  name states picks the adapter that sends the call (#432, `providers`):
  Anthropic's own SDK for `anthropic/`, LiteLLM for every other provider.
- **Replay-first.** Every prompt/response is recorded to a transcript store
  keyed by request content. In `REPLAY` mode no live call is made at all — a
  missing transcript is an error, not a silent fallback to the network.
- **Reusable openings marked where the provider takes a marker.** When the
  adapter declares cache breakpoints, the client marks where a request's
  reusable opening ends (`mark_reusable_opening`), when the opening is at least
  that model's documented minimum. Anthropic ignores a breakpoint below the
  minimum and caches nothing; it does not reject one.
- **Optionally batched.** A client given a `MessageBatcher` sends its live
  calls through the Message Batches API at half price when its adapter declares
  batching (#414; see `llm_batch`). The request key is the same either way, so a
  batched recording replays like any other; the recording notes
  `sent_via: "batch"`.

Transcripts deliberately record no wall-clock time and no run identifiers, so
re-running the same input reproduces byte-identical state (M0.5's acceptance
depends on this). LiteLLM and the Anthropic SDK are imported lazily inside the
live path only, so replay-mode runs — including CI and this project's own
tests — need neither the provider stack nor an API key.

M0.5 owns the seed/temperature configuration layer; the fields exist here
because they are part of a request's identity.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Literal, TypeVar
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, ValidationError

from acceptance.call_subjects import CallSubjects
from acceptance.llm_batch import BATCH_CALLS_IN_FLIGHT, MessageBatcher
from acceptance.providers import ANTHROPIC, AnthropicAdapter
from acceptance.request_blocks import reusable_opening
from acceptance.serialization import canonical_json

DEFAULT_TRANSCRIPT_ROOT = Path(".acceptance/cache/transcripts")

# What a call reports when its caller named no stage. A review-pipeline call site
# that leaves this in place is a defect, and `tests/test_stage_attribution.py`
# fails on one — the whole point of per-stage cost is that no spend lands in a
# bucket named "we don't know" (#264).
UNKNOWN_STAGE = "unknown"

# Where a call's answer came from. `PROVIDER` is the only one this run paid for.
SERVED_FROM_PROVIDER = "provider"
SERVED_FROM_RECORDING = "recording"

# Marks an observed call that sent no determinism controls at all — an
# embedding — as distinct from a completion whose transcript recorded none.
_NOT_A_COMPLETION = object()

# The reasoning efforts a stage may ask for (#366). A fixed list rather than any
# string, so a misspelt effort fails when the configuration is built instead of
# being discarded by the provider — which `drop_params` would do silently, and
# which the pre-call check would then report as the provider's refusal rather
# than as the typo it is. These are OpenAI's values, as LiteLLM passes them on.
ReasoningEffort = Literal["none", "minimal", "low", "medium", "high", "xhigh"]

ResponseModelT = TypeVar("ResponseModelT", bound=BaseModel)


class StrictResponseModel(BaseModel):
    """Base for a `response_model` passed to `ModelClient.complete`.

    OpenAI strict mode requires every object in the schema to forbid extra
    properties; `extra="forbid"` yields that. Every field must also be
    required (no defaults) — strict mode has no notion of an optional field,
    so a response schema should list one, non-defaulted field per value and
    return empty lists/None explicitly rather than omitting them.
    """

    model_config = ConfigDict(extra="forbid")


class Mode(str, Enum):
    """Whether calls may reach the network.

    RECORD is record-*if-missing*: an already-recorded request is served from
    its transcript rather than re-billed (§17 cost awareness). Delete a
    transcript — or change the prompt or response model, which changes the
    request key — to force a fresh call.
    """

    RECORD = "record"  # live call on a cache miss, then persist the transcript
    REPLAY = "replay"  # transcripts only; never call a provider


class LLMError(Exception):
    """Base class for harness failures."""


class SchemaValidationError(LLMError):
    """A model response did not parse/validate against the target schema."""


class TranscriptNotFoundError(LLMError):
    """REPLAY mode found no recorded transcript for a request.

    `str(error)` is the full explanation, for a test run. `cli_message` is
    what a person at the command line needs: which call had no recording and
    that `--mode record` makes it (#501). The full text lists what the request
    key covers and leaves the reader to find which part moved, rather than
    guessing a prompt edit (#236); the prompt-test re-record advice is only
    there, because a CLI user is not running one.
    """

    def __init__(self, message: str, cli_message: str | None = None) -> None:
        super().__init__(message)
        self.cli_message = cli_message or message


class ControlNotHonouredError(LLMError):
    """The provider would discard a control the run cannot go without (#366).

    Raised before the call, so nothing is billed and nothing is recorded. A
    seed or a temperature the provider drops is recorded and the run goes on,
    because the review is still the review, only less reproducible. A reasoning
    effort is different: it is the thing a stage was configured to measure, and
    a run that silently went without it would report a result for a setting it
    never used.
    """


class MissingKeyError(LLMError):
    """A live call's provider key is not set (#398).

    Raised before the call, like `ControlNotHonouredError`, so nothing is sent.
    The point is the message: a provider that receives no key answers as if it
    had received a bad one — Voyage replies 401 "Provided API key is invalid" —
    and that sends the user to check a key that was never the problem.
    """


def missing_keys(model: str) -> list[str]:
    """The environment variables `model`'s provider needs and does not have.

    Asked of LiteLLM, which knows each provider's variable names, and imported
    lazily like every other provider touch so replay never needs it. Empty for a
    model LiteLLM does not recognise: there is no variable to name, and the call
    then fails with the provider's own answer, as it always did.
    """
    import contextlib
    import io

    import litellm

    # LiteLLM prints a provider-list banner to stdout for a model it does not
    # recognise. stdout carries the report, which must stay byte-identical.
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            found = litellm.validate_environment(model=model)
        except Exception:  # noqa: BLE001 — an unanswerable question is not a missing key
            return []
    return sorted(found.get("missing_keys") or [])


def provider_missing_keys(model: str) -> list[str]:
    """The key check of the path `model`'s live calls take (#398, #432).

    The default completion path sends an `anthropic/` model through the native
    adapter, which needs the Anthropic SDK's key, and every other model through
    LiteLLM, which knows its providers' variable names. A plain function rather
    than a method so two clients built the same way carry the same check.
    """
    if is_anthropic_api(model):
        return AnthropicAdapter.missing_keys(model)
    return missing_keys(model)


def utc_now() -> str:
    """A UTC timestamp to the microsecond, so two compare correctly as text."""
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def request_key(request: dict) -> str:
    """Content-address a request.

    The response schema is part of the key: changing a `response_model`
    invalidates its old transcripts instead of replaying a stale shape.
    """
    return hashlib.sha256(canonical_json(request).encode("utf-8")).hexdigest()


def _replace_atomically(path: Path, text: str) -> None:
    """Write `text` to `path` so no reader ever sees a partial file.

    The text goes to a temporary file in the same directory, then `os.replace`
    moves it into place in one step. Written in place instead, a reader on
    another thread could open the file while it was still being written and
    fail to parse it: two identical requests sent side by side both miss the
    store, both call, and the second one's read can land in the first one's
    write. The temporary name is unique per call, starts with a dot and does
    not end in `.json`, so nothing that lists transcripts mistakes one for a
    recording. The bytes written are exactly the ones a direct write produced.
    """
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        with open(temporary, "x", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


class TranscriptStore:
    """Content-addressed prompt/response records on disk."""

    def __init__(self, root: Path | str = DEFAULT_TRANSCRIPT_ROOT) -> None:
        self.root = Path(root)

    def path_for(self, key: str) -> Path:
        return self.root / f"{key}.json"

    def read(self, key: str) -> dict | None:
        path = self.path_for(key)
        if not path.is_file():
            return None
        return json.loads(path.read_text())

    def write(self, key: str, record: dict) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        # Canonical form: identical records serialize byte-identically (M0.5).
        _replace_atomically(self.path_for(key), canonical_json(record) + "\n")

    def seconds_path_for(self, key: str) -> Path:
        """The sidecar holding how long the recorded call took (#453).

        Beside the transcript, named by the same key, and never inside it: a
        duration differs between two recordings of the same input, and the
        transcript must not (M0.5). Not a `.json` file, so nothing that lists
        transcripts by suffix mistakes it for one.
        """
        return self.root / f"{key}.seconds"

    def write_seconds(self, key: str, seconds: float) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        _replace_atomically(
            self.seconds_path_for(key), canonical_json({"recorded_seconds": seconds}) + "\n"
        )

    def read_seconds(self, key: str) -> float | None:
        """How long the call took when it was recorded, or None if unknown.

        None for a recording made before the sidecar existed, and for a sidecar
        that cannot be read: the figure is an annotation, and losing it must
        never fail a run.
        """
        path = self.seconds_path_for(key)
        if not path.is_file():
            return None
        try:
            value = json.loads(path.read_text()).get("recorded_seconds")
        except (ValueError, AttributeError):
            return None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        return float(value)


def _default_completion_fn(**kwargs: Any) -> Any:
    """Live provider call. Imported lazily so REPLAY never needs LiteLLM.

    `drop_params` lets LiteLLM discard controls a provider rejects instead of
    raising. Without it the harness is OpenAI-only in practice: Anthropic
    refuses `seed` outright and accepts only `temperature=1`, so a run against
    Claude fails before it starts. Dropping is safe *because* we then record
    what actually survived — see `_litellm_effective_controls`.
    """
    import litellm

    return litellm.completion(drop_params=True, **kwargs)


#: The shortest opening each Anthropic model will reuse, in tokens, keyed by the
#: model name with its provider prefix and `claude-` removed. Below the minimum a
#: marker buys nothing: Anthropic ignores the breakpoint and caches nothing,
#: with no error. Values are per model and change with the provider's terms, and
#: they do not fall monotonically across generations, so this is a table to be
#: re-checked, not a constant. Read from Anthropic's documentation on 2026-10-24.
#: The longest key the model name starts with wins, so `sonnet-5-5` is not read
#: as `sonnet-5`, and a dated snapshot matches its family.
_MIN_REUSABLE_OPENING_TOKENS = {
    "opus-5-5": 512,
    "opus-5": 512,
    "sonnet-5-5": 512,
    "haiku-5-5": 512,
    "fable": 512,
    "mythos": 512,
    "opus-4-8": 1024,
    "sonnet-5": 1024,
    "sonnet-4": 1024,
    "opus-4-1": 1024,
    "opus-4": 1024,
    "opus-4-7": 2048,
    "haiku-3-5": 2048,
    "opus-4-6": 4096,
    "opus-4-5": 4096,
    "haiku-4-5": 4096,
}

#: For a model the table does not name. The lowest documented minimum, because
#: a breakpoint under the real one is ignored at no cost, while one left off
#: an opening that would have qualified loses the saving.
_DEFAULT_MIN_REUSABLE_OPENING_TOKENS = 512


def provider_of(model: str) -> str | None:
    """The provider a configured model name states: the part before its first `/`.

    The one place the provider is decided (#415). The name is the choice the run
    was configured with, in LiteLLM's `provider/model` form, so the provider is
    read off it rather than guessed from what the model is called: Claude reached
    through Bedrock (`bedrock/anthropic.claude-…`) is billed by AWS, not by
    Anthropic, whatever its name contains. A name with no `/` states no provider,
    and None says so rather than inferring one. Never LiteLLM's own resolution:
    a replayed run builds its requests without importing it.
    """
    head, separator, _ = model.partition("/")
    # `/claude-x` has a separator and still names nobody.
    return head if separator and head.strip() else None


def is_anthropic_api(model: str) -> bool:
    """Whether calls to `model` go to Anthropic's own API, per `provider_of`.

    This chooses the adapter and nothing else. What the call then does — a cache
    breakpoint, a batch — is read from that adapter's declared capabilities.
    """
    return provider_of(model) == ANTHROPIC


def _minimum_reusable_opening(model: str) -> int:
    # The family and version follow `claude-` however the model is routed:
    # `anthropic/claude-…`, Bedrock's `…anthropic.claude-…`, Vertex's
    # `vertex_ai/claude-…`. Reading from there keeps the table independent of
    # the route, so a model reached another way gets its own minimum.
    name = model.rsplit("/", 1)[-1].lower()
    name = name.split("claude-", 1)[1] if "claude-" in name else name
    matches = [key for key in _MIN_REUSABLE_OPENING_TOKENS if name.startswith(key)]
    if not matches:
        return _DEFAULT_MIN_REUSABLE_OPENING_TOKENS
    return _MIN_REUSABLE_OPENING_TOKENS[max(matches, key=len)]


def mark_reusable_opening(
    messages: list[dict],
    model: str,
    count: Callable[[list[dict]], int] | None = None,
) -> list[dict]:
    """Return `messages` with the end of the reusable opening marked for `model`.

    **This is the client's job and no stage's.** Where the boundary lies is a
    fact about the request, which `request_blocks` knows; how to express it — or
    whether it can be expressed at all — is a fact about the provider, which only
    the client knows. Splitting it that way is what keeps a provider detail out
    of every prompt builder, and `request_blocks.assemble` refuses a block that
    tries to write one anyway.

    Called only for an adapter that declares cache breakpoints (#432). A
    provider that reuses an opening on its own — OpenAI does it on prefix
    stability and offers no parameter — is never sent a marker, because it would
    read one as prompt text.

    Applied at send time, to a copy, and deliberately **not** to the hashed
    request: the marker is provider-specific and carries no meaning for what was
    asked, so putting it in the request key would make the same review
    irreproducible across providers and would re-key every transcript the first
    time this table changed.

    `count` gives the opening's length in tokens; the Anthropic adapter passes
    Anthropic's exact count. Without one, LiteLLM's estimate is used. Returns
    the messages unchanged when the opening is too short to be worth a marker —
    see `_minimum_reusable_opening`.
    """
    opening = reusable_opening(messages)
    if not opening:
        return messages

    minimum = _minimum_reusable_opening(model)
    counted = count(opening) if count is not None else _count_tokens(opening, model)
    if counted < minimum:
        return messages

    marked = [dict(message) for message in messages]
    last = marked[len(opening) - 1]
    # Anthropic takes the breakpoint on a content block, so the string content
    # becomes a one-element list. Everything before this point in the request is
    # what the provider may reuse.
    last["content"] = [
        {
            "type": "text",
            "text": last["content"],
            "cache_control": {"type": "ephemeral"},
        }
    ]
    return marked


def _count_tokens(messages: list[dict], model: str) -> int:
    """Token count for the opening, used only to decide whether to mark it.

    Falls back to a character estimate when LiteLLM cannot count for this model,
    because failing to *measure* an opening is not a reason to fail the call. The
    estimate is deliberately conservative — it divides by 4, so it under-counts
    a text-heavy prompt rather than over-counting it, and an uncertain case comes
    out unmarked rather than marked below the provider's minimum.
    """
    text = "\n\n".join(
        message["content"] for message in messages if isinstance(message.get("content"), str)
    )
    try:
        import litellm

        return int(litellm.token_counter(model=model, text=text))
    except Exception:  # noqa: BLE001 — see below
        # Deliberately blind. The count decides one thing: whether an opening
        # clears a threshold. LiteLLM raises whatever the tokenizer beneath it
        # raises — a missing model entry, an unreachable tokenizer download, a
        # provider it does not know — and none of those is a reason to fail a
        # call that would otherwise succeed. Narrowing to today's exception types
        # would convert an unrecognised one into a crash on the live path.
        return len(text) // 4


def _default_embedding_fn(**kwargs: Any) -> Any:
    """Live embedding call. Imported lazily, exactly like the completion path,
    so REPLAY still needs neither LiteLLM nor a key.

    No `drop_params`: an embedding request carries no sampling controls for a
    provider to reject, so there is nothing to drop and nothing to reconcile
    afterwards.
    """
    import litellm

    return litellm.embedding(**kwargs)


def _extract_embeddings(response: Any) -> list[list[float]]:
    """The vectors from a provider reply, in the order their inputs were sent.

    Order is the only thing tying a vector back to its text — an embedding reply
    carries no ids — so a provider that reordered `data` would silently mislabel
    every vector. LiteLLM normalises this across providers and preserves input
    order; `embed` additionally checks the count, which is the one part of that
    contract a wrong reply could break observably.
    """
    try:
        data = response["data"]
    except (TypeError, KeyError, IndexError) as exc:
        raise SchemaValidationError(f"embedding response had no data array: {exc}") from exc
    vectors: list[list[float]] = []
    for index, item in enumerate(data):
        try:
            vectors.append([float(value) for value in item["embedding"]])
        except (TypeError, KeyError, ValueError) as exc:
            raise SchemaValidationError(
                f"embedding response item {index} had no numeric embedding: {exc}"
            ) from exc
    return vectors


def _const_to_enum(node: Any) -> Any:
    """Rewrite `{"const": x}` as `{"enum": [x]}`.

    Pydantic emits `const` for a single-valued `Literal`, which is what a
    constrained id field collapses to whenever a call supplies exactly one id
    (#163) — a one-obligation task, or the last partition of a batch. The two
    are equivalent in JSON Schema, but `enum` is the form providers actually
    honour under strict decoding, so a one-id call would otherwise be the one
    case where the constraint quietly stopped binding.
    """
    if isinstance(node, dict):
        rewritten = {key: _const_to_enum(value) for key, value in node.items() if key != "const"}
        if "const" in node:
            rewritten["enum"] = [node["const"]]
        return rewritten
    if isinstance(node, list):
        return [_const_to_enum(item) for item in node]
    return node


def inline_schema_refs(schema: dict) -> dict:
    """Resolve every `$ref` against `$defs` and drop the definitions block.

    Pydantic factors enums and nested models out into `$defs` and points at them
    with `$ref`. Providers handle that badly, and not only by mangling the reply
    shape — it measurably degrades the judgment itself. With the enum behind a
    `$ref`, `gpt-5.4-mini` answered `separable` 3/3 on an archetype whose ground
    truth is `risky`; with the identical prompt, model and determinism controls
    and the schema inlined, it answered `risky` 3/3 (#158). The allowed values
    have to be visible at the field, not one indirection away.

    This is why the harness cannot simply forward `model_json_schema()`.
    """

    def resolve(node: Any, defs: dict) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                target = defs[node["$ref"].rsplit("/", 1)[1]]
                siblings = {k: v for k, v in node.items() if k != "$ref"}
                # Siblings win: `$ref` alongside overrides is a legal narrowing.
                return {**resolve(target, defs), **siblings}
            return {k: resolve(v, defs) for k, v in node.items() if k != "$defs"}
        if isinstance(node, list):
            return [resolve(item, defs) for item in node]
        return node

    return _const_to_enum(resolve(schema, schema.get("$defs", {})))


def _litellm_effective_controls(model: str, **requested: Any) -> dict[str, Any]:
    """Which determinism controls the provider will actually honour.

    `drop_params` discards silently, so asking afterwards is the only way to
    avoid a transcript that claims a seed the provider never received. LiteLLM
    answers this offline, with no call and no billing. A `None` means the
    provider ignores that control and ran at its own default — the run is not
    pinned, and the record has to say so.
    """
    import litellm
    from litellm.utils import get_optional_params

    provider, _, bare = model.rpartition("/")
    applied = get_optional_params(
        model=bare or model,
        custom_llm_provider=provider or litellm.get_llm_provider(model)[1],
        drop_params=True,
        **requested,
    )
    return {name: applied.get(name) for name in requested}


# Carried on the function rather than the client so an injected `completion_fn`
# — every capability test — stays free of the provider stack (M0.4/M0.5).
_default_completion_fn.effective_controls = _litellm_effective_controls  # type: ignore[attr-defined]


def _extract_content(response: Any) -> str:
    """Pull the assistant text out of an OpenAI-shaped response."""
    try:
        content = response.choices[0].message.content
    except (AttributeError, IndexError, KeyError) as exc:
        raise SchemaValidationError(f"model response had no message content: {exc}") from exc
    if not isinstance(content, str):
        raise SchemaValidationError(f"model response content was {type(content).__name__}, not str")
    return content


def _usage_field(raw: Any, name: str) -> Any:
    """One usage figure, whether the provider returned an object or a mapping.

    LiteLLM normalises most providers into `Usage` objects, but a completion_fn
    injected by a test or a fixture is free to hand back plain dicts, and both
    reach here.
    """
    if isinstance(raw, Mapping):
        return raw.get(name)
    return getattr(raw, name, None)


def _extract_usage(response: Any) -> dict:
    """Token usage and cost, recorded so providers can be compared."""
    usage: dict[str, Any] = {}
    raw = getattr(response, "usage", None)
    if raw is not None:
        for name in ("prompt_tokens", "completion_tokens", "total_tokens"):
            value = _usage_field(raw, name)
            if value is not None:
                usage[name] = value

        # The cache split, which is the only thing that explains a cost figure
        # (#264). `litellm.completion_cost` already prices cached input at its
        # own rate, so without these a run whose cost moved while its token
        # counts stood still is unreadable.
        #
        # A count the provider did not report is OMITTED, never defaulted to
        # zero: "this provider says nothing about caching" and "nothing was
        # served from cache" are different claims, and writing 0 for the first
        # would report a 0% cache hit rate as if it had been measured.
        details = _usage_field(raw, "prompt_tokens_details")
        if details is not None:
            for name in ("cached_tokens", "cache_creation_tokens", "cache_write_tokens"):
                value = _usage_field(details, name)
                if value is not None:
                    usage[name] = value

        # The tokens a reasoning call spent working before it answered (#366).
        # They are already inside `completion_tokens` and priced with them, so
        # this does not change a cost; it says how much of the cost was
        # reasoning, which is the figure a reasoning measurement is judged on.
        # Omitted when unreported, for the reason given for the cache split.
        output_details = _usage_field(raw, "completion_tokens_details")
        if output_details is not None:
            value = _usage_field(output_details, "reasoning_tokens")
            if value is not None:
                usage["reasoning_tokens"] = value

    # Only price a response LiteLLM itself produced. Looking the module up in
    # sys.modules rather than importing it keeps callers that inject their own
    # completion_fn — tests, fixtures — free of the provider stack entirely.
    litellm = sys.modules.get("litellm")
    if litellm is not None:
        try:
            cost = litellm.completion_cost(completion_response=response)
        except Exception:  # noqa: BLE001 — see below
            # Deliberately blind. This is a cost *annotation* on a call that has
            # already succeeded, and litellm raises whatever the provider's
            # pricing table happens to raise for an unknown model. Narrowing the
            # catch would let a new provider's exception type fail a review that
            # otherwise completed, which is a strictly worse trade than losing a
            # cost figure.
            cost = None
        if cost is not None:
            usage["cost_usd"] = cost
    return usage


def _extract_stop_reason(response: Any) -> str | None:
    """Why the model stopped generating, recorded beside the usage figures.

    Its absence is what made #266 expensive to diagnose: separating a truncated
    response from a short-but-complete one had to be reconstructed from token
    counts and whether the JSON happened to parse. The recording exists so that
    reconstruction is unnecessary, and a stage that returns fewer answers than
    it was asked for is exactly when a reader needs it.

    `None` is a real answer — a provider that reports no reason records none,
    rather than one being invented for it.
    """
    choices = getattr(response, "choices", None)
    if not choices:
        return None
    reason = getattr(choices[0], "finish_reason", None)
    return reason if isinstance(reason, str) else None


# How a live call rides out a transient provider failure (#356). A review makes
# hundreds of calls, so a failure rate that is negligible per call is not
# negligible per review. Five attempts waiting 2, 4, 8 and 16 seconds between
# them bounds the wait at half a minute, which outlasts a gateway blip or a
# rate-limit window without leaving a call that will never succeed hanging.
#
# None of this reaches the request or the transcript: only the attempt that
# succeeded is recorded, so a retried call and a first-time success are the same
# recording and the request key never learns that a retry happened.
_MAX_ATTEMPTS = 5
_FIRST_BACKOFF_SECONDS = 2.0

# Statuses worth asking again: a request timeout, a rate limit, and anything the
# provider's side got wrong. Every other status is an answer about the request
# itself — a bad key, a malformed body — and asking again repeats it.
_TRANSIENT_STATUSES = frozenset({408, 429})


def _provider_status(exc: BaseException) -> int | None:
    """The HTTP status a provider exception carries, or `None` if it has none.

    LiteLLM maps every provider's failures onto exceptions with a
    `status_code`, which is what is read here; reading it by attribute rather
    than by type keeps this module free of the provider stack in replay.
    """
    status = getattr(exc, "status_code", None)
    if isinstance(status, bool):
        return None
    try:
        return int(status) if status is not None else None
    except (TypeError, ValueError):
        return None


def _is_transient(exc: BaseException) -> bool:
    status = _provider_status(exc)
    if status is not None:
        return status in _TRANSIENT_STATUSES or status >= 500
    return isinstance(exc, (ConnectionError, TimeoutError))


def _is_provider_failure(exc: BaseException) -> bool:
    """Whether `exc` is the provider refusing or failing, not a bug of ours.

    Anything else — an `AssertionError` from a test's fake provider, a
    `KeyError` in our own code — propagates untouched: wrapping it in
    `LLMError` would turn a defect into what reads like a network problem.
    """
    return _provider_status(exc) is not None or _is_transient(exc)


def _one_line(text: str, limit: int = 300) -> str:
    """`text` with its whitespace collapsed, so a provider's HTML error page
    cannot split the CLI's single `acceptance: model error:` line."""
    flat = " ".join(str(text).split())
    return flat if len(flat) <= limit else flat[: limit - 1] + "…"


class ModelClient:
    """Issues schema-constrained model calls and records them for replay."""

    def __init__(
        self,
        model: str,
        mode: Mode = Mode.REPLAY,
        store: TranscriptStore | None = None,
        temperature: float = 0.0,
        seed: int | None = None,
        completion_fn: Callable[..., Any] | None = None,
        embedding_model: str | None = None,
        embedding_fn: Callable[..., Any] | None = None,
        stage_models: Mapping[str, str] | None = None,
        stage_reasoning: Mapping[str, ReasoningEffort] | None = None,
        key_check: Callable[[str], list[str]] | None = None,
        batcher: MessageBatcher | None = None,
    ) -> None:
        self.model = model
        # Live Anthropic completions go through the Message Batches API when
        # set (#414). Not a determinism control: it changes how a request is
        # sent, never what it says, so it reaches no request key.
        self._batcher = batcher
        # Stages that name their own model (#317). A stage absent from this map
        # runs on `model`, which is what almost every stage does; the map exists
        # because a judgment can genuinely need a different judge. #317's summary
        # step is the first: `gpt-5.4-mini` failed it in three different ways
        # across three prompt versions — returning nothing, marking every span
        # covered, and marking every span uncovered.
        #
        # The chosen model is part of the request and so part of its key, exactly
        # as it always was. Moving a stage onto a different model therefore
        # orphans that stage's recordings and no others, which is the correct
        # consequence: a different judge is a different answer.
        self._stage_models = dict(stage_models or {})
        # Stages that run with a reasoning effort (#366), shaped like the map
        # above. A stage absent from it sends no effort at all, which is not the
        # same request as one sending `none`: the provider's default is `none`
        # today, but only the absent form leaves every recording made before
        # this setting existed still replaying.
        self._stage_reasoning = dict(stage_reasoning or {})
        self.mode = mode
        self.store = store if store is not None else TranscriptStore()
        self.temperature = temperature
        self.seed = seed
        self._completion_fn = completion_fn or _default_completion_fn
        # The native path for models whose name states `anthropic/` (#432). Used
        # only while `_completion_fn` is still the default: a caller that injects
        # a function — every capability test — is answered by that function,
        # whatever model it names. See `_native_adapter`.
        self._anthropic = AnthropicAdapter()
        # A second model, on the same store and the same mode. It is not a
        # fallback for `model` and never answers a judgment: nothing decides
        # anything on an embedding, which only narrows which questions get
        # asked. `None` means this client cannot embed, and `embed` says so
        # rather than quietly skipping the work.
        self.embedding_model = embedding_model
        self._embedding_fn = embedding_fn or _default_embedding_fn
        # Which variables a model's provider lacks (#398), asked only of the
        # provider path that will actually be called. An injected function has
        # no provider behind it and needs no key, so by default it is not
        # checked — a test's fake would otherwise fail wherever no key is set,
        # which is CI. `key_check` overrides that for both paths at once.
        self._completion_key_check = key_check or (
            provider_missing_keys if completion_fn is None else None
        )
        self._embedding_key_check = key_check or (missing_keys if embedding_fn is None else None)
        # Models whose keys have been confirmed present, so each is asked once.
        self._keys_confirmed: set[str] = set()
        # One entry per completed call: the controls that call ran under, or
        # None if nothing is known about them. Accumulated so a review's
        # provenance can report the controls actually in force rather than the
        # ones configured (#160) — see `controls_in_force`.
        self._observed_controls: list[dict | None] = []
        # One entry per partitioned call, as (stage, size). Observed rather than
        # configured, for the same reason as the controls above: provenance
        # should describe the run that happened, not the run that was asked for
        # (DR-164).
        #
        # Keyed by STAGE because two stages now partition at different sizes
        # (#204): mapping splits relevance judgments, derivation splits
        # requirements, and they scale differently, so one number cannot honestly
        # describe both. Collapsing them to a single scalar made a run that
        # partitioned twice report `None` — indistinguishable from a run that
        # never partitioned at all.
        self._observed_partitions: list[tuple[str, dict]] = []
        # One entry per stage that prefiltered its work before asking (#259).
        # Observed, like the two above, so provenance describes the run that
        # happened. Recorded even when nothing was excluded: "the filter ran and
        # dropped none" and "no filter ran" are different claims, and a merge
        # missing from a filtered run is only attributable if the reader can
        # tell which of those they are looking at.
        self._observed_prefilters: list[tuple[str, dict]] = []
        # One entry per completed call, completion or embedding, as
        # {stage, key, served_from, usage} — see `observed_calls` (#264).
        self._observed_calls: list[dict[str, Any]] = []
        # Told of each observed call as it completes, so a run record can be
        # appended as the run goes and survive a failure part-way (#452). The
        # lock holds the append and the notification together: stages call from
        # worker threads, and without it the record's order could differ from
        # `observed_calls`'.
        self._call_listeners: list[Callable[[dict[str, Any]], None]] = []
        self._observe_lock = threading.Lock()

    def add_call_listener(self, listener: Callable[[dict[str, Any]], None]) -> Callable[[], None]:
        """Call `listener` with a copy of each call observed from now on.

        Returns a function that removes it. Provenance only: a listener sees
        what `observed_calls` holds and can change nothing about a request.
        """
        with self._observe_lock:
            self._call_listeners.append(listener)

        def remove() -> None:
            with self._observe_lock:
                if listener in self._call_listeners:
                    self._call_listeners.remove(listener)

        return remove

    @property
    def calls_in_flight(self) -> int | None:
        """How many calls a stage should have in flight at once, if not the default.

        Batching needs many: a call waits minutes for its batch, so calls held
        to the usual eight would go out as one small batch after another.
        """
        return BATCH_CALLS_IN_FLIGHT if self._batcher is not None else None

    def _native_adapter(self, model: str) -> AnthropicAdapter | None:
        """The adapter that sends `model`'s live calls, or None for the LiteLLM path.

        Chosen by the provider the model's name states (`provider_of`), and only
        while the client's completion function is the default: an injected
        function stands in for the provider and answers every model itself.
        """
        if self._completion_fn is _default_completion_fn and is_anthropic_api(model):
            return self._anthropic
        return None

    def model_for(self, stage: str | None) -> str:
        """The model this stage runs on: its own if it names one, else the run's."""
        return self._stage_models.get(stage or UNKNOWN_STAGE, self.model)

    def missing_keys_by_model(self) -> dict[str, list[str]]:
        """Each model this client may call live, mapped to the keys it lacks.

        For the CLI's startup warning (#398). Only models with something missing
        appear, and nothing appears in REPLAY, which makes no live call. A
        missing key here is a warning, not an error: a RECORD run whose requests
        are all recorded never needs one, and stopping it would refuse a run
        that would have succeeded. The stop comes before the first live call
        instead — see `_require_keys`.
        """
        if self.mode is not Mode.RECORD:
            return {}
        checks: dict[str, Callable[[str], list[str]]] = {}
        if self._completion_key_check is not None:
            for model in {self.model, *self._stage_models.values()}:
                checks[model] = self._completion_key_check
        if self._embedding_key_check is not None and self.embedding_model is not None:
            checks[self.embedding_model] = self._embedding_key_check
        missing = {model: check(model) for model, check in sorted(checks.items())}
        return {model: names for model, names in missing.items() if names}

    def _require_keys(
        self,
        model: str,
        check: Callable[[str], list[str]] | None,
        kind: str,
        stage: str | None,
    ) -> None:
        """Stop before a live call whose provider key is not set (#398)."""
        if check is None or model in self._keys_confirmed:
            return
        names = check(model)
        if names:
            raise MissingKeyError(
                f"{kind} call for stage {stage or UNKNOWN_STAGE!r} to {model} was not "
                f"sent: {', '.join(names)} is not set. Set it in the environment or "
                "in a .env file in the directory acceptance runs from."
            )
        self._keys_confirmed.add(model)

    def reasoning_for(self, stage: str | None) -> ReasoningEffort | None:
        """The reasoning effort this stage asks for, or None if it asks for none."""
        return self._stage_reasoning.get(stage or UNKNOWN_STAGE)

    @property
    def stage_models_in_force(self) -> dict[str, str]:
        """Which model each stage's calls actually ran on, observed not configured.

        Every stage that issued a call appears, whether it named a model or
        inherited the run's — "a completed run says which model each step used"
        is a claim about the run that happened, and a stage omitted because it
        took the default would leave a reader inferring it.

        A stage whose calls disagree is omitted rather than reported at a model
        only some of them ran under, exactly as `partition_sizes_in_force` and
        `controls_in_force` do on disagreement.
        """
        by_stage: dict[str, set[str]] = {}
        for call in self._observed_calls:
            model = call.get("model")
            if isinstance(model, str):
                by_stage.setdefault(call["stage"], set()).add(model)
        return {
            stage: models.pop() for stage, models in sorted(by_stage.items()) if len(models) == 1
        }

    def _observe_call(
        self,
        stage: str | None,
        key: str,
        served_from: str,
        record: dict,
        model: str,
        seconds: float | None = None,
        controls: dict[str, Any] | None | object = _NOT_A_COMPLETION,
        label: str | None = None,
        started_at: str | None = None,
        subjects: CallSubjects | None = None,
    ) -> None:
        """Note what one call cost and where its answer came from.

        Appended on BOTH paths, because the two questions a reader has are
        different and only one of them is about this run. A replayed call cost
        this run nothing, while `record["usage"]` holds what it cost when it was
        recorded — that is what the evidence cost to produce. Dropping replayed
        calls here would leave the second unanswerable; adding their cost to the
        first would invent a bill nobody paid. `served_from` is what keeps them
        separable downstream.

        `controls` is what a completion call ran under, from its transcript, and
        is left out for an embedding: an embedding sends no temperature, seed or
        effort, so recording `None` for it would read as a provider having
        dropped all three and mark the stage that embedded as unpinned.
        """
        observed: dict[str, Any] = {
            "stage": stage or UNKNOWN_STAGE,
            "key": key,
            "served_from": served_from,
            # The model this call actually went to, which is not always the
            # run's: a stage may name its own (#317). Read off the request
            # rather than off `self.model`, so a replayed call reports the
            # model its transcript was recorded against.
            "model": model,
            # Whose account the call was billed to, decided once by
            # `provider_of` so the spend footer reads it rather than
            # re-deriving it from the model's name (#415).
            "provider": provider_of(model) if isinstance(model, str) else None,
            "usage": dict(record.get("usage") or {}),
            # How long a LIVE call took, for the footer's time column
            # (#334). Kept here, in memory, and never in the transcript:
            # transcripts must be byte-identical across recordings of the
            # same input (M0.5), and a duration never is. None for a
            # replayed call, which took no provider time this run.
            "seconds": seconds,
            # How long the call took when it was RECORDED, from the sidecar
            # beside its transcript (#453), so a replayed run can still say how
            # long each call takes. A live call's own time is its recorded
            # time. None for a recording older than the sidecar.
            "recorded_seconds": seconds if seconds is not None else self.store.read_seconds(key),
            # When the call started and finished, so it can be placed inside the
            # run step that made it (#453).
            "started_at": started_at or utc_now(),
            "ended_at": utc_now(),
            # What the call was asked about (#454): the ids its request covered,
            # or the whole input it surveyed. Only here, never in the request,
            # for `label`'s reason below. None when the call site named none,
            # which `tests/test_call_subjects.py` forbids for the pipeline.
            "subjects": subjects.record() if subjects is not None else None,
        }
        if controls is not _NOT_A_COMPLETION:
            observed["controls"] = None if controls is None else dict(controls)  # type: ignore[arg-type]
        if label is not None:
            # What the call was about, as the caller names it — a defect id for
            # the mutation stages (#338), so cost can be read per defect. Only
            # here, never in the request: it cannot change an answer, and in
            # the key it would re-key the stage's every recording.
            observed["label"] = label
        with self._observe_lock:
            self._observed_calls.append(observed)
            for listener in self._call_listeners:
                listener(dict(observed))

    @property
    def observed_calls(self) -> list[dict[str, Any]]:
        """Every call this client completed, in the order it completed them.

        Deliberately raw: aggregation lives in `acceptance.usage`, and this stays
        a log so that a caller asking a question the aggregation does not answer
        does not have to widen it.

        A copy, because this feeds a CLI footer rather than review state and
        nothing downstream should be able to edit the record of what was spent.
        """
        return [dict(call) for call in self._observed_calls]

    @property
    def observed_partitions(self) -> list[tuple[str, dict[str, Any]]]:
        """Each partitioned call's partition record, with the stage label that
        sent it, in the order observed. Copies, read by the run record (#455)."""
        return [(stage, dict(record)) for stage, record in self._observed_partitions]

    @property
    def observed_prefilters(self) -> list[tuple[str, dict[str, Any]]]:
        """Each prefilter record a stage reported (`observe_prefilter`), with its
        stage label, in the order reported. Copies, read by the run record (#455)."""
        return [(stage, dict(record)) for stage, record in self._observed_prefilters]

    def build_request(
        self,
        messages: list[dict],
        response_model: type[BaseModel],
        partition: dict[str, Any] | None = None,
        stage_controls: dict[str, Any] | None = None,
        stage: str | None = None,
    ) -> dict:
        """The recorded, hashed description of a call.

        `stage` selects the model — a stage that names one runs on it (#317) —
        and reaches the hash only through that model. The label itself stays out,
        for the reason `complete` gives: it is provenance, and folding it in
        would re-key every existing transcript for something that cannot change
        an answer.
        """
        request: dict[str, Any] = {
            "model": self.model_for(stage),
            "messages": messages,
            "temperature": self.temperature,
            "response_schema": {
                "name": response_model.__name__,
                # Inlined here, inside the HASHED request, because it is what
                # actually reaches the provider and it changes the answer.
                "schema": inline_schema_refs(response_model.model_json_schema()),
            },
        }
        if self.seed is not None:
            request["seed"] = self.seed
        if partition is not None:
            # Inside the hash, like the seed, because it is a determinism
            # control: changing how work is partitioned changes what is asked of
            # the model, so recordings made under the old partitioning must be
            # re-verified rather than silently replayed (DR-164).
            request["partition"] = partition
        if stage_controls is not None:
            # Same reasoning one step further out. A control that decides which
            # work reaches the model at all — #259's distance threshold and the
            # embedding model behind it — changes the answer as surely as the
            # seed does, but leaves no trace in `messages` when the surviving
            # batch happens to come out the same. Hashing it keeps a moved
            # control from replaying as though nothing moved.
            request["stage_controls"] = stage_controls
        effort = self.reasoning_for(stage)
        if effort is not None:
            # Inside the hash, and only when set, exactly as the seed and the
            # partition are (#366). Reasoning changes the answer, so a stage's
            # recordings made without it must not replay for it. Added only when
            # set so that a stage with none — every stage by default — keeps the
            # key it had before this setting existed, and configuring one stage
            # orphans that stage's recordings and no other's.
            request["reasoning_effort"] = effort
        return request

    def complete(
        self,
        messages: list[dict],
        response_model: type[ResponseModelT],
        partition: dict[str, Any] | None = None,
        parse_as: type[BaseModel] | None = None,
        stage: str | None = None,
        stage_controls: dict[str, Any] | None = None,
        label: str | None = None,
        subjects: CallSubjects | None = None,
    ) -> ResponseModelT:
        """Return a validated response, from a live call or a transcript.

        `label` names what the call was about, for the usage record only — see
        `_observe_call`. It never reaches the request or its key. `subjects`
        is the same kind of thing, typed: every item the request covers (#454).

        `response_model` is what we *ask* for — it is the schema sent to the
        provider and hashed into the request key. `parse_as` is what we *accept*,
        and defaults to the same model.

        The two differ only where a stage constrains id fields to the ids it
        supplied (#163). There the request carries an enum so a foreign id is
        unrepresentable, while parsing stays permissive so that a provider which
        ignored the enum yields one unusable item to record rather than a
        `SchemaValidationError` that discards every judgment in the batch. The
        stage then checks the ids itself — see `supplied_ids`.
        """
        started_at = utc_now()
        request = self.build_request(messages, response_model, partition, stage_controls, stage)
        key = request_key(request)
        record = self.store.read(key)
        # Decided BEFORE the live call replaces `record`, which is the only
        # moment the two are distinguishable.
        served_from = SERVED_FROM_RECORDING if record is not None else SERVED_FROM_PROVIDER

        if record is None:
            if self.mode is Mode.REPLAY:
                # The model the request names, which is the stage's own when
                # it has one (#501). `self.model` is only the run's default.
                what = (
                    f"stage={stage or UNKNOWN_STAGE!r}, model={request['model']}, "
                    f"response_model={response_model.__name__}"
                )
                raise TranscriptNotFoundError(
                    f"no recorded transcript for request {key} ({what}); "
                    "REPLAY mode does not fall back to a live call.\n"
                    "\n"
                    "The request key hashes the whole request, so a change to any "
                    "part of it misses the recording:\n"
                    "  - the messages: the stage's system prompt AND the inputs the "
                    "stage was given (task text, obligations, the change set under "
                    "review, source and tests);\n"
                    "  - the model;\n"
                    "  - the temperature and seed;\n"
                    "  - the response schema;\n"
                    "  - when set, the partition, the stage's own controls and its "
                    "reasoning effort.\n"
                    "Work out which of these moved before acting. An edited prompt "
                    "is one possible cause, not the presumed one.\n"
                    "\n"
                    "If the inputs moved — for example the change set differs from "
                    "the one recorded — re-recording the corpus will not help: it "
                    "hides the cause and makes benchmark figures non-comparable. "
                    "Find why the input changed instead.\n"
                    "\n"
                    "If you have confirmed a prompt was edited and not yet "
                    "re-verified against a real model (#146), re-record the "
                    "prompt-quality tests and confirm the assertions still hold:\n"
                    "    ACCEPTANCE_RECORD=1 pytest tests/prompts -q\n"
                    "Recording makes live calls AND runs the assertions, so a prompt "
                    "that degrades quality fails rather than silently re-recording.",
                    cli_message=(
                        f"no recording for this call ({what}, request {key}). "
                        "Re-run with --mode record to make it."
                    ),
                )
            started = time.perf_counter()
            record = self._persist_live_call(key, request, parse_as or response_model, stage)
            seconds = time.perf_counter() - started
            self.store.write_seconds(key, seconds)
        else:
            seconds = None

        # Observed on both paths: a replayed run's reproducibility is exactly
        # that of the recording it replays, so a transcript recorded against a
        # provider that discarded a control must not replay as pinned.
        self._observed_controls.append(record.get("controls_applied"))
        self._observe_call(
            stage,
            key,
            served_from,
            record,
            request["model"],
            seconds,
            controls=record.get("controls_applied"),
            label=label,
            started_at=started_at,
            subjects=subjects,
        )
        if partition is not None:
            # `stage` is deliberately NOT in `build_request`: it names which
            # caller partitioned, which is provenance, not a determinism
            # control. Folding it into the hash would re-key every existing
            # mapping transcript for a label that cannot change an answer.
            self._observed_partitions.append((stage or UNKNOWN_STAGE, partition))
        return self._validate(record["response"], parse_as or response_model)  # type: ignore[arg-type]

    def embed(
        self,
        texts: Sequence[str],
        stage: str | None = None,
        subjects: CallSubjects | None = None,
    ) -> list[list[float]]:
        """Vectors for `texts`, in order, from a live call or a transcript.

        Recorded and replayed exactly like `complete`, and for the same reason:
        an embedding is a model call, so leaving it live would put a provider and
        an API key back into `pytest` and CI, which the replay-first invariant
        forbids. It shares the store and the mode; only the model differs.

        Deliberately NOT folded into `complete`. That path is built around a
        response schema — it hashes one, sends one, and validates against one —
        and an embedding reply has no schema to constrain. Threading a `None`
        schema through it would make the schema optional everywhere to serve one
        caller that never wants it.

        The result feeds no judgment (see `embedding_model`), so no determinism
        control applies here and none is recorded: there is no temperature or
        seed on an embedding request to honour or drop. What makes a *run*
        reproducible is the transcript, which is keyed on the model and the exact
        input list.
        """
        if self.embedding_model is None:
            raise LLMError(
                "this client has no embedding model configured, so it cannot embed; "
                "pass embedding_model to ModelClient (RunConfig.embedding_model "
                "supplies it for a normal run)"
            )
        # No call at all for nothing to embed — an empty request is not a
        # transcript worth keeping, and providers reject it anyway.
        if not texts:
            return []

        started_at = utc_now()
        request = self.build_embedding_request(texts)
        key = request_key(request)
        record = self.store.read(key)
        served_from = SERVED_FROM_RECORDING if record is not None else SERVED_FROM_PROVIDER

        if record is None:
            if self.mode is Mode.REPLAY:
                raise TranscriptNotFoundError(
                    f"no recorded transcript for embedding request {key} "
                    f"(embedding_model={self.embedding_model}, {len(texts)} inputs); "
                    "REPLAY mode does not fall back to a live call.\n"
                    "\n"
                    "The key hashes the exact input list, so this is expected "
                    "whenever the text being embedded changes — including when an "
                    "upstream stage rewords the obligations feeding it. Re-record "
                    "with --mode record."
                )
            started = time.perf_counter()
            record = self._persist_live_embedding(key, request, stage)
            seconds = time.perf_counter() - started
            self.store.write_seconds(key, seconds)
        else:
            seconds = None

        # An embedding is a model call and costs money, so it belongs in the same
        # spend total as a completion. It is reported under its caller's stage
        # rather than a stage of its own: what a reader wants to know is what
        # linking cost, not what linking's embeddings cost separately, and
        # splitting them would attribute one stage's spend to two rows.
        self._observe_call(
            stage,
            key,
            served_from,
            record,
            request["model"],
            seconds,
            started_at=started_at,
            subjects=subjects,
        )
        return self._validate_embeddings(record["response"], len(texts))

    def build_embedding_request(self, texts: Sequence[str]) -> dict:
        """The recorded, hashed description of an embedding call.

        `kind` is explicit so an embedding request can never collide with a
        completion one in the content-addressed store, and so a transcript says
        what it is without the reader inferring it from which fields are absent.
        """
        return {
            "kind": "embedding",
            "model": self.embedding_model,
            "input": list(texts),
        }

    def replay_or_run(
        self,
        request: dict,
        run: Callable[[], dict],
        stage: str,
        label: str | None = None,
        subjects: CallSubjects | None = None,
    ) -> Any:
        """The response to `request`, from a recording or by calling `run` once.

        For work that is not a completion but must replay like one: a coding
        agent's edit (#338). `run` returns `{"response": ..., "usage": {...}}`
        and is called only when nothing is recorded and the mode allows it; what
        it returns is kept, so a replayed review never repeats the work. The
        request needs a `kind` of its own so it cannot collide with a completion
        or an embedding in the store, and `model` if it has one.

        Observed exactly as a completion is, so its cost and time reach the same
        usage summary under `stage`.
        """
        started_at = utc_now()
        key = request_key(request)
        record = self.store.read(key)
        served_from = SERVED_FROM_RECORDING if record is not None else SERVED_FROM_PROVIDER
        if record is None:
            if self.mode is Mode.REPLAY:
                raise TranscriptNotFoundError(
                    f"no recording for {request.get('kind', 'request')} {key} "
                    f"(stage={stage!r}); REPLAY mode does not run it live. "
                    "Re-record with --mode record."
                )
            started = time.perf_counter()
            produced = run()
            seconds = time.perf_counter() - started
            record = {
                "request": request,
                "response": produced["response"],
                "usage": dict(produced.get("usage") or {}),
            }
            self.store.write(key, record)
            self.store.write_seconds(key, seconds)
        else:
            seconds = None
        self._observe_call(
            stage,
            key,
            served_from,
            record,
            str(request.get("model")),
            seconds,
            label=label,
            started_at=started_at,
            subjects=subjects,
        )
        return record["response"]

    def observe_prefilter(self, stage: str, record: dict[str, Any]) -> None:
        """Record that a stage narrowed its own work before asking (#259).

        Reported by the stage rather than derived here, because the harness
        cannot see it: the questions the filter removed were never asked, so from
        the client's side a filtered run and an unfiltered one are the same run
        with fewer calls. Provenance would otherwise have no way to say that a
        merge was never considered — see `prefilter_in_force`.
        """
        self._observed_prefilters.append((stage, dict(record)))

    @property
    def prefilter_in_force(self) -> dict[str, Any] | None:
        """The prefilter a stage applied, or `None` if none did.

        `None` is the positive claim that every candidate was asked about. A
        stage that filtered and excluded nothing still reports a record, so the
        two stay distinguishable — the whole point is that a missing merge is
        attributable to the filter rather than invisible.

        Only one stage prefilters today. Two stages reporting different records
        would need a per-stage mapping, as `partition_sizes_in_force` already
        has; until then a second reporter is an error rather than a silent
        last-one-wins.
        """
        if not self._observed_prefilters:
            return None
        stages = {stage for stage, _ in self._observed_prefilters}
        if len(stages) > 1:
            raise LLMError(
                f"more than one stage reported a prefilter ({sorted(stages)}); "
                "prefilter_in_force reports a single stage and needs to become "
                "per-stage before a second one is added"
            )
        merged: dict[str, Any] = {}
        for _, record in self._observed_prefilters:
            for name, value in record.items():
                # Counts accumulate across calls; the controls behind them must
                # agree, exactly as `controls_in_force` requires.
                if isinstance(value, int) and not isinstance(value, bool):
                    merged[name] = merged.get(name, 0) + value
                else:
                    merged[name] = value
        return merged

    def _persist_live_embedding(self, key: str, request: dict, stage: str | None = None) -> dict:
        """Call, validate, and only then keep — same order as `_persist_live_call`,
        and for the same reason: a reply the harness rejects is not evidence, and
        persisting first would let replay serve it forever (#160)."""
        self._require_keys(request["model"], self._embedding_key_check, "embedding", stage)
        response = self._call_provider(
            self._embedding_fn,
            "embedding",
            stage,
            model=request["model"],
            input=request["input"],
        )
        record = {
            "request": request,
            "response": _extract_embeddings(response),
            "usage": _extract_usage(response),
        }
        self._validate_embeddings(record["response"], len(request["input"]))
        self.store.write(key, record)
        return record

    @staticmethod
    def _validate_embeddings(vectors: Any, expected: int) -> list[list[float]]:
        """One vector per input, all the same width, all numeric.

        Checked on the replay path too, not only when recording. A transcript is
        a file on disk that a person can edit and that an older version of this
        code may have written, so trusting its shape because it was validated
        once is trusting the wrong thing.
        """
        if not isinstance(vectors, list) or len(vectors) != expected:
            raise SchemaValidationError(
                f"embedding response held {len(vectors) if isinstance(vectors, list) else '?'} "
                f"vectors for {expected} inputs; a vector is matched to its text by "
                "position, so a count mismatch makes every pairing unsafe"
            )
        widths = set()
        for index, vector in enumerate(vectors):
            if not isinstance(vector, list) or not vector:
                raise SchemaValidationError(f"embedding {index} is not a non-empty vector")
            if not all(
                isinstance(value, (int, float)) and not isinstance(value, bool) for value in vector
            ):
                raise SchemaValidationError(f"embedding {index} holds a non-numeric component")
            widths.add(len(vector))
        if len(widths) > 1:
            raise SchemaValidationError(
                f"embedding response mixes vector widths {sorted(widths)}; "
                "distances between them would be meaningless"
            )
        return vectors

    @property
    def controls_in_force(self) -> dict[str, Any] | None:
        """The determinism controls observed in force across this client's calls.

        `None` means indeterminate: either no call was made, or no call reported
        anything about its controls (a transcript recorded before this was
        tracked). That is distinct from a control being *absent*, which is the
        positive claim that the provider ignored it.

        Otherwise a control counts as in force only if every call agrees on its
        value. Disagreement, or a call that reported nothing, yields `None` for
        that control: a run is only as pinned as its least-pinned call, and
        overstating in the negative direction never claims reproducibility the
        run does not have (§3.7).
        """
        if not any(observed is not None for observed in self._observed_controls):
            return None
        per_call = [observed or {} for observed in self._observed_controls]
        in_force: dict[str, Any] = {}
        for name in ("temperature", "seed"):
            values = [call.get(name) for call in per_call]
            in_force[name] = values[0] if all(v == values[0] for v in values) else None
        return in_force

    @property
    def partition_sizes_in_force(self) -> dict[str, int]:
        """The partition size observed per stage, across this client's calls.

        An empty mapping means no partitioned call was made — an unpartitioned
        run, which is a different claim from a partition of size one. A stage
        whose calls disagree on size is omitted rather than reported at a value
        only some of them ran under, exactly as `controls_in_force` yields
        `None` on disagreement.
        """
        by_stage: dict[str, set] = {}
        for stage, partition in self._observed_partitions:
            by_stage.setdefault(stage, set()).add(partition.get("size"))
        return {
            stage: sizes.pop()
            for stage, sizes in sorted(by_stage.items())
            if len(sizes) == 1 and isinstance(next(iter(sizes)), int)
        }

    @property
    def stage_controls_in_force(self) -> dict[str, dict[str, Any]]:
        """Per stage, the temperature, seed and reasoning effort its calls ran under.

        Observed from the transcripts, not configured, for the reason
        `controls_in_force` gives — and per stage because the run-level figure
        cannot say where a control was lost (#366). A reasoning call on OpenAI
        does not accept a temperature, so a run with one reasoning stage has
        every other stage at temperature 0 and that one at none; the run-level
        answer is `None`, true but unattributable.

        Every stage that made a completion call appears. Each control follows
        `controls_in_force`'s rule within the stage: its value if every call
        agrees on it, else `None`. A call whose transcript recorded no controls
        — one made before they were tracked — counts as disagreeing, since
        nothing is known about it.
        """
        by_stage: dict[str, list[dict[str, Any] | None]] = {}
        for call in self._observed_calls:
            if "controls" in call:
                by_stage.setdefault(call["stage"], []).append(call["controls"])
        in_force: dict[str, dict[str, Any]] = {}
        for stage, observed in sorted(by_stage.items()):
            per_call = [controls or {} for controls in observed]
            known = all(controls is not None for controls in observed)
            stage_controls: dict[str, Any] = {}
            for name in ("temperature", "seed", "reasoning_effort"):
                values = [controls.get(name) for controls in per_call]
                agreed = known and all(value == values[0] for value in values)
                stage_controls[name] = values[0] if agreed else None
            in_force[stage] = stage_controls
        return in_force

    def _persist_live_call(
        self,
        key: str,
        request: dict,
        response_model: type[BaseModel],
        stage: str | None = None,
    ) -> dict:
        """Make the call, validate the reply, and only then keep the transcript.

        Validating first matters because structured output is best-effort on some
        providers: Anthropic omitted a required field in 2 of 4 probes of a real
        response schema. Persisting before validating let one of those replies
        into the corpus, where replay would serve it forever (#160). A response
        the harness rejects is not evidence and must not be stored.

        The gate is `parse_as` — what we *accept* — not the constrained schema we
        asked for. Gating on the constraint would refuse to record the very
        replies that prove a provider ignores it, and would make RECORD and
        REPLAY disagree about the same response (#163).
        """
        record = self._live_call(key, request, stage)
        self._validate(record["response"], response_model)
        self.store.write(key, record)
        return record

    def _live_call(self, key: str, request: dict, stage: str | None = None) -> dict:
        self._require_keys(request["model"], self._completion_key_check, "completion", stage)
        requested = {"temperature": request["temperature"]}
        if "seed" in request:
            requested["seed"] = request["seed"]
        if "reasoning_effort" in request:
            requested["reasoning_effort"] = request["reasoning_effort"]

        # Asked BEFORE the call rather than after it (#366). The answer is
        # computed offline, so asking first costs nothing, and it is the only
        # moment a dropped effort can still stop the run instead of being
        # recorded as having happened.
        native = self._native_adapter(request["model"])
        applied = (
            native.effective_controls(request["model"], requested)
            if native is not None
            else self._effective_controls(request["model"], requested)
        )
        if "reasoning_effort" in requested and (
            applied.get("reasoning_effort") != requested["reasoning_effort"]
        ):
            raise ControlNotHonouredError(
                f"stage {stage or UNKNOWN_STAGE!r} is configured with reasoning effort "
                f"{requested['reasoning_effort']!r}, but {request['model']} would not "
                "receive it: the provider's controls discard it, so the call would run "
                "without reasoning. Remove the effort for this stage or move the stage "
                "to a model that accepts one."
            )

        if native is not None:
            return self._native_call(native, request, applied, stage)

        # The LiteLLM path: every provider without an adapter of its own, and
        # every injected completion function. It declares no cache breakpoints
        # and no batching (`providers.LITELLM_CAPABILITIES`), so the messages go
        # as built and the call goes directly, even in a batched run.
        response = self._call_provider(
            self._completion_fn,
            "completion",
            stage,
            model=request["model"],
            messages=request["messages"],
            # LiteLLM's `response_format` is its provider-agnostic interface —
            # it translates this into each provider's own mechanism and
            # normalizes the reply.
            # We pass the schema rather than the model class only so it can be
            # ref-inlined first; passing the class would have LiteLLM call
            # `model_json_schema()` itself and reintroduce the `$defs` that
            # break Anthropic's reply shape and degrade judgment everywhere.
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": request["response_schema"]["name"],
                    "schema": request["response_schema"]["schema"],
                    # Strict is the strongest constraint providers offer, so
                    # response models must be strict-compatible: every field
                    # required, no open-ended dicts. One that isn't fails loudly
                    # on the live call rather than degrading to free text.
                    "strict": True,
                },
            },
            **requested,
        )

        record = {
            "request": request,
            "response": _extract_content(response),
            "usage": _extract_usage(response),
            # Why generation ended — `length` means the answer was cut off and
            # every judgment it was carrying is missing, which no other recorded
            # field distinguishes from a complete short answer (#266).
            "stop_reason": _extract_stop_reason(response),
            # What the provider honoured, which is not always what we asked for.
            # Recorded so a transcript never implies a determinism control that
            # was silently dropped; absent for injected completion functions,
            # which have no provider to drop anything.
            "controls_applied": applied,
        }
        return record

    def _native_call(
        self,
        adapter: AnthropicAdapter,
        request: dict,
        applied: dict,
        stage: str | None,
    ) -> dict:
        """One live call through a native adapter (#432), as a recording.

        What the call does is read from the adapter's declared capabilities: it
        marks the reusable opening only if the adapter takes a breakpoint, and
        goes through the batcher only if the run batches and the adapter can.
        Building the request is inside the retried step because it asks the
        provider two questions of its own — the model's output ceiling and the
        opening's exact length — which can meet the same transient failures as
        the call itself.
        """
        model = request["model"]
        caps = adapter.capabilities
        batched = self._batcher is not None and caps.batching
        effort = applied.get("reasoning_effort")

        def attempt(**_: Any) -> dict:
            messages = request["messages"]
            if caps.cache_breakpoints:
                # Marked here rather than in `request`, so the provider-specific
                # breakpoint never reaches the request key.
                messages = mark_reusable_opening(
                    messages, model, count=lambda opening: adapter.count_tokens(model, opening)
                )
            params = adapter.build_params(
                model, messages, request["response_schema"]["schema"], effort
            )
            return adapter.send(params, self._batcher if batched else None)

        message = self._call_provider(attempt, "completion", stage, model=model)
        reply = adapter.reply(message, model, batched)
        record = {
            "request": request,
            "response": reply.content,
            "usage": reply.usage,
            "stop_reason": reply.stop_reason,
            "controls_applied": applied,
        }
        if reply.sent_via is not None:
            # Only on a batched call, so a direct recording keeps exactly the
            # fields it always had.
            record["sent_via"] = reply.sent_via
        return record

    @staticmethod
    def _call_provider(fn: Callable[..., Any], kind: str, stage: str | None, **kwargs: Any) -> Any:
        """`fn(**kwargs)`, asked again on a transient failure (#356).

        Every attempt sends the same arguments, so whichever one succeeds is the
        call the transcript describes. A failure that outlasts the attempts, or
        that is not transient, becomes one `LLMError` naming the stage, the model
        and the status — the CLI prints it as a single line rather than letting a
        provider's traceback end the run.
        """
        delay = _FIRST_BACKOFF_SECONDS
        for attempt in range(1, _MAX_ATTEMPTS + 1):
            try:
                return fn(**kwargs)
            except Exception as exc:
                if not _is_provider_failure(exc):
                    raise
                transient = _is_transient(exc)
                if transient and attempt < _MAX_ATTEMPTS:
                    time.sleep(delay)
                    delay *= 2
                    continue
                status = _provider_status(exc)
                outcome = f"after {attempt} attempts" if transient else "and was not retried"
                raise LLMError(
                    _one_line(
                        f"{kind} call for stage {stage or UNKNOWN_STAGE!r} to "
                        f"{kwargs.get('model')} failed with status "
                        f"{status if status is not None else 'none (connection error)'} "
                        f"{outcome}: {type(exc).__name__}: {exc}"
                    )
                ) from exc
        raise AssertionError("unreachable: the loop returns or raises")  # pragma: no cover

    def _effective_controls(self, model: str, requested: dict) -> dict:
        reporter = getattr(self._completion_fn, "effective_controls", None)
        if reporter is None:
            return dict(requested)
        return reporter(model, **requested)

    @staticmethod
    def _validate(content: str, response_model: type[ResponseModelT]) -> ResponseModelT:
        try:
            return response_model.model_validate_json(content)
        except ValidationError as exc:
            raise SchemaValidationError(
                f"model response did not match {response_model.__name__}: {exc}"
            ) from exc
