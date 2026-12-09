"""A transcript is never read half-written.

`TranscriptStore.write` used to write each file in place, so a thread reading a
transcript while another thread was still writing it could see a partial file
and fail with `JSONDecodeError`. That happens when identical requests are sent
side by side: every one misses the store, every one calls, and a later one's
read can land in an earlier one's write. It was seen once with two obligations
carrying identical defects. The store now writes to a temporary file in the same
directory and moves it into place with `os.replace`.

No live model call is made: the completion function is a stub.
"""

from __future__ import annotations

import itertools
import json
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

from pydantic import BaseModel

from acceptance.config import DEFAULT_MODEL
from acceptance.llm import Mode, ModelClient, TranscriptStore, request_key
from acceptance.serialization import canonical_json


class _Verdict(BaseModel):
    supported: bool
    rationale: str


_MESSAGES = [{"role": "user", "content": "Does the test discriminate?"}]

# Large, so writing one transcript takes long enough for a concurrent read to
# land inside it. With a small reply the in-place write was too quick to catch.
_RATIONALE = "the boundary case is asserted " * 100_000


def _fake_response(content: str):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        usage=SimpleNamespace(prompt_tokens=11, completion_tokens=7, total_tokens=18),
    )


def _slow_stub():
    """A completion function that answers after a staggered delay.

    The stagger spreads the calls out, so some threads are still reading the
    store when others have finished calling and are writing to it.
    """
    content = json.dumps({"supported": True, "rationale": _RATIONALE})
    order = itertools.count()
    calls: list[int] = []

    def completion_fn(**kwargs):
        index = next(order)
        calls.append(index)
        time.sleep(0.003 * (index % 10))
        return _fake_response(content)

    completion_fn.calls = calls
    return completion_fn


def test_identical_requests_sent_concurrently_all_return_the_same_answer(tmp_path):
    store = TranscriptStore(tmp_path / "transcripts")
    stub = _slow_stub()
    client = ModelClient(model=DEFAULT_MODEL, mode=Mode.RECORD, store=store, completion_fn=stub)

    with ThreadPoolExecutor(max_workers=24) as pool:
        answers = list(pool.map(lambda _: client.complete(_MESSAGES, _Verdict), range(96)))

    assert answers == [_Verdict(supported=True, rationale=_RATIONALE)] * 96
    assert stub.calls, "the stub was never called, so nothing was written concurrently"


def test_no_temporary_file_is_left_beside_the_transcripts(tmp_path):
    store = TranscriptStore(tmp_path / "transcripts")
    client = ModelClient(
        model=DEFAULT_MODEL, mode=Mode.RECORD, store=store, completion_fn=_slow_stub()
    )

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda _: client.complete(_MESSAGES, _Verdict), range(16)))

    key = request_key(client.build_request(_MESSAGES, _Verdict))
    assert sorted(path.name for path in store.root.iterdir()) == [
        f"{key}.json",
        f"{key}.seconds",
    ]


def test_the_bytes_written_are_the_canonical_record_and_a_newline(tmp_path):
    """The temporary-file write changes how a file is written, never what is in it."""
    store = TranscriptStore(tmp_path / "transcripts")
    record = {"response": {"rationale": "ünïcode stays as written", "supported": True}}

    store.write("k", record)
    store.write_seconds("k", 1.5)

    assert store.path_for("k").read_bytes() == (canonical_json(record) + "\n").encode()
    assert store.seconds_path_for("k").read_bytes() == b'{"recorded_seconds":1.5}\n'
    assert store.read("k") == record
    assert store.read_seconds("k") == 1.5
