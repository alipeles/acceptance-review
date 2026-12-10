"""`acceptance run <id> --call <key or number>` as text to read (#460).

The terminal's copy of the viewer's Call screen. It works on the very structure
`--json` prints (`CallDetail`, dumped) and follows
`viewer/static/js/screens/call-format.js` section for section and in the same
words: the question and the call's figures, the controls requested and applied,
the items it was asked about as the run saved them, the messages exactly as
sent, the answer schema, the answer, and what later used the answer.

Unlike the screen, nothing is folded: every message is printed in full, byte
for byte, between marker lines, so the text can be read or piped. Stored words
are printed as stored; a figure the record does not hold is left out.
"""

from __future__ import annotations

import json
from typing import Any

from acceptance.runs import CallDetail
from acceptance.stage_text import DASH, _Out, _tree, controls, count, duration, money

_CUT_OFF = {"length", "max_tokens"}


def _plural(n: int, one: str, many: str) -> str:
    return f"{count(n)} {one if n == 1 else many}"


def _number(usage: dict[str, Any], name: str) -> int | float | None:
    value = usage.get(name)
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def control_lines(detail: dict[str, Any]) -> tuple[list[tuple[str, str]], str]:
    """(label, value) lines for the controls, and the note under them; as the
    screen's `controlLines`."""
    recording = detail.get("recording")
    from_record = detail["call"].get("controls")
    if not recording:
        if not from_record:
            return [], ""
        return [("controls applied", controls(from_record))], (
            "What the request asked for was in the recording, which is gone."
        )
    requested = recording.get("controls_requested") or {}
    applied = recording.get("controls_applied")
    if not requested and not applied:
        return [], ""
    if applied is None:
        return [("controls requested", controls(requested))], (
            "The recording does not say which controls the provider applied."
        )
    if requested == applied:
        return [("controls", controls(applied))], ""
    return [
        ("controls requested", controls(requested)),
        ("controls applied", controls(applied)),
    ], (
        "The provider did not apply every control the request asked for. A control applied "
        "as none was not sent: the call ran without it."
    )


def figures(detail: dict[str, Any]) -> list[tuple[str, str]]:
    """(label, value) pairs, as the screen's header shows them."""
    call = detail["call"]
    live = call["served_from"] == "provider"
    usage = call.get("usage") or {}
    out: list[tuple[str, str]] = []
    time = call.get("seconds") if live else call.get("recorded_seconds")
    if time is not None:
        out.append(("time", duration(time) if live else f"{duration(time)} when recorded"))
    prompt, cached = _number(usage, "prompt_tokens"), _number(usage, "cached_tokens")
    completion, reasoning = _number(usage, "completion_tokens"), _number(usage, "reasoning_tokens")
    tokens = []
    if prompt is not None:
        tokens.append(
            f"{count(prompt)} in" + (f" ({count(cached)} cached)" if cached is not None else "")
        )
    if completion is not None:
        tokens.append(
            f"{count(completion)} out"
            + (f" ({count(reasoning)} reasoning)" if reasoning is not None else "")
        )
    if tokens:
        out.append(("tokens", " · ".join(tokens)))
    cost = _number(usage, "cost_usd")
    if cost is not None:
        out.append(("spent", money(cost) if live else f"{money(0)} · {money(cost)} when recorded"))
    if call.get("model"):
        out.append(("model", call["model"]))
    out += control_lines(detail)[0]
    return out


def sharing_text(sharing: dict[str, Any] | None, label: str) -> str:
    if not sharing:
        return ""
    calls, compared = sharing["calls"], sharing["compared"]
    if sharing["same_in_every_call"] is True:
        if compared == calls:
            return f"the same in all {count(calls)} {label} calls"
        return (
            f"the same in all {count(compared)} of the {count(calls)} {label} calls "
            "whose recordings remain"
        )
    if sharing["same_in_every_call"] is False:
        return f"differs between the {label} calls"
    if calls == 1:
        return f"the only {label} call in this run"
    return f"no other {label} call's recording remains to compare"


def _hunk_lines(h: dict[str, Any]) -> str:
    if h.get("new_lines"):
        return f"lines {h['new_start']} to {h['new_start'] + h['new_lines'] - 1}"
    return f"removed at line {h.get('old_start')}"


def _block(out: _Out, text: str, indent: str = "      ") -> None:
    for line in str(text).splitlines() or [""]:
        out.lines.append(f"{indent}{line}".rstrip())


def _field(out: _Out, f: dict[str, Any]) -> None:
    kind, record = f["kind"], f.get("record")
    source = f"from {f['position']} {f['stage']}" if f.get("position") else f"from {f['stage']}"
    where = f"  ({source})" if f.get("stage") else ""
    name = f"the whole {f['id']}" if kind == "whole" else f"{kind} {f['id']}"
    out.add()
    out.add(f"{name}{where}", "  ")
    if f.get("cited_by"):
        out.add(f"cited by obligation {f['cited_by']}", "    ")
    if record is None:
        out.add(
            f"The run saved no record of {name} before this step. What the model was given "
            "about it is in Messages.",
            "    ",
        )
        return
    if kind == "whole" and f["id"] == "mandate":
        _block(out, record.get("task_text") or "")
    elif kind == "whole" and f["id"] == "change":
        for changed in record.get("files") or []:
            for h in changed.get("hunks") or []:
                out.add(f"{changed['path']} · {_hunk_lines(h)} · {changed['status']}", "    ")
                _block(out, h.get("content") or "")
    elif kind == "obligation":
        tags = ", ".join(
            str(t)
            for t in (
                record.get("type"),
                None
                if record.get("explicit") is None
                else ("explicit" if record["explicit"] else "entailed"),
                record.get("required_evidence"),
            )
            if t
        )
        for label, value in (
            ("description", record.get("description")),
            ("look for", record.get("observable_behavior")),
            ("type", tags),
        ):
            if value:
                out.add(f"{label}: {value}", "    ", "      ")
    elif kind == "claim":
        if record.get("line"):
            out.add(f"line {record['line']}", "    ")
        _block(out, (record.get("span") or {}).get("text") or "")
    elif kind == "defect":
        out.add(f"type: {record.get('type')}", "    ")
        out.add(f"description: {record.get('description')}", "    ", "      ")
    elif kind == "test":
        out.add(f"file: {record.get('file')}", "    ")
        if record.get("source"):
            _block(out, record["source"])
    elif kind == "hunk":
        h = record.get("hunk") or {}
        out.add(f"{record.get('path')} · {_hunk_lines(h)} · {record.get('status')}", "    ")
        _block(out, h.get("content") or "")
    else:
        _tree(out, record, "    ")


def _schema(out: _Out, schema: dict[str, Any], indent: str) -> None:
    target = schema.get("items") if schema.get("type") == "array" else schema
    if not isinstance(target, dict):
        return
    required = set(target.get("required") or [])
    for name, prop in (target.get("properties") or {}).items():
        out.add(f"{name}: {_describe(prop)}" + (", required" if name in required else ""), indent)
        _schema(out, prop.get("items") if prop.get("type") == "array" else prop, indent + "  ")


def _describe(p: Any) -> str:
    if not isinstance(p, dict):
        return ""
    if "enum" in p:
        return "one of: " + ", ".join(str(v) for v in p["enum"])
    if p.get("type") == "array":
        return f"list of {_describe(p.get('items')) or 'items'}"
    if isinstance(p.get("type"), list):
        return " or ".join(p["type"])
    if "anyOf" in p:
        return " or ".join(_describe(a) for a in p["anyOf"])
    return p.get("type") or "any"


def render(model: CallDetail) -> str:
    detail = model.model_dump(mode="json")
    call = detail["call"]
    step = call.get("step") or call["stage"]
    out = _Out()
    where = f"{detail['step_position']} {step}" if detail.get("step_position") else step
    position = (
        f"call {detail['position_in_step']} of {detail['step_calls']} in step {where}"
        if detail.get("position_in_step")
        else f"step {where}"
    )
    out.add(f"call {call['index'] + 1} of run {detail['run_id']}  ({position})")
    if call["stage"] != step:
        out.add(f"label: {call['stage']}", "  ")
    out.add(
        detail.get("question")
        or f"A call issued under the label {call['stage']}, which this version of the tool "
        "does not know.",
        "  ",
    )
    live = call["served_from"] == "provider"
    out.add("live, answered by the provider" if live else "replayed from its recording", "  ")
    for label, value in figures(detail):
        out.add(f"{label}: {value}", "  ", "    ")
    out.add(f"recording: {call['key']}", "  ")
    # Never wrapped, so the path can be copied.
    out.lines.append(f"             {detail['recording_path']}")
    note = control_lines(detail)[1]
    if note:
        out.add(note, "  ")
    neighbours = []
    if detail.get("previous"):
        neighbours.append(f"previous: call {detail['previous']['number']}")
    if detail.get("next"):
        neighbours.append(f"next: call {detail['next']['number']}")
    if neighbours:
        out.add(" · ".join(neighbours), "  ")
    occurrences = detail.get("occurrences") or []
    if len(occurrences) > 1:
        out.add(
            f"The run sent this same request {len(occurrences)} times: calls "
            f"{', '.join(str(i + 1) for i in occurrences)}.",
            "  ",
        )
    if detail["recording_missing"]:
        out.add()
        out.add(
            f"The recording of this call has been deleted since the run (it was at "
            f"{detail['recording_path']}). The usage, time and subjects shown are from the run "
            "record."
        )

    out.add()
    out.add("Sent to the model: fields")
    if call.get("subjects") is None:
        out.add(
            "The run record does not say what this call was asked about: it was recorded "
            "before calls named their subjects.",
            "  ",
        )
    for f in detail["fields"]:
        _field(out, f)

    recording = detail.get("recording")
    out.add()
    if recording is None:
        out.add("Sent to the model: messages")
        out.add("The recording is gone, and the messages with it.", "  ")
    else:
        request = recording.get("request") or {}
        embedding = "messages" not in request
        raw = (request.get("input") if embedding else request.get("messages")) or []
        sharing = {s["index"]: s for s in detail["message_sharing"]}
        out.add(f"Sent to the model: messages ({len(raw)})")
        for i, message in enumerate(raw):
            content = message if embedding else message.get("content")
            text = content if isinstance(content, str) else json.dumps(content)
            role = "input" if embedding else message.get("role", "?")
            tags = [_plural(len(text), "character", "characters")]
            shared = sharing_text(sharing.get(i), call["stage"])
            if shared:
                tags.append(shared)
            out.lines.append(f"--- {role} · {i + 1} of {len(raw)} · {' · '.join(tags)} ---")
            # Exactly as sent: not wrapped, not indented.
            out.lines.append(text)
        out.lines.append("--- end of messages ---")

    out.add()
    schema = (recording or {}).get("response_schema")
    if schema:
        out.add(f"Answer schema: {schema.get('name') or DASH}")
        _schema(out, schema.get("schema") or {}, "  ")
    elif recording is None:
        out.add("Answer schema")
        out.add("The recording is gone, and the answer schema with it.", "  ")
    else:
        out.add("Answer schema")
        out.add("This call was constrained to no answer schema: it is an embedding.", "  ")

    out.add()
    if recording is None:
        out.add("Answer")
        out.add("The recording is gone, and the answer with it.", "  ")
    elif "messages" not in (recording.get("request") or {}):
        vectors = recording.get("response") if isinstance(recording.get("response"), list) else []
        dims = len(vectors[0]) if vectors and isinstance(vectors[0], list) else 0
        out.add("Answer: embeddings")
        out.add(
            f"{_plural(len(vectors), 'vector', 'vectors')} of {_plural(dims, 'number', 'numbers')}",
            "  ",
        )
    else:
        answer = detail.get("answer")
        parts = (
            [
                f"{count(len(v))} {k.replace('_', ' ')}"
                for k, v in answer.items()
                if isinstance(v, list)
            ]
            if isinstance(answer, dict)
            else []
        )
        title = f"Answer: {' · '.join(parts)}" if parts else "Answer"
        stop = recording.get("stop_reason")
        out.add(title + (f"  (stop reason {stop})" if stop else ""))
        if stop in _CUT_OFF:
            out.add(
                "The answer was cut off before it finished: every judgement it was carrying is "
                "missing.",
                "  ",
            )
        if detail.get("answer_error"):
            out.add(detail["answer_error"], "  ")
            response = recording.get("response")
            _block(out, response if isinstance(response, str) else json.dumps(response), "  ")
        else:
            _tree(out, answer, "  ")

    out.add()
    out.add("What used this answer")
    for used in detail["used_by"]:
        title = f"{used['position']} {used['stage']}" if used.get("position") else used["stage"]
        said = []
        if used["calls"]:
            named = ", ".join(used["named"][:3])
            if len(used["named"]) > 3:
                named += f" and {count(len(used['named']) - 3)} more"
            said.append(
                f"{_plural(len(used['calls']), 'call', 'calls')} named what this call produced "
                f"({named})"
            )
        if used["reads_output"]:
            said.append(f"read the output of {step}")
        out.add(f"{title}: {'; '.join(said)}", "  ", "    ")
        if used["calls"]:
            out.add("calls " + ", ".join(str(c["number"]) for c in used["calls"]), "    ", "      ")
    if not detail["used_by"]:
        out.add(
            f"Nothing later in this run named what this call produced, and no later step read "
            f"the output of {step}.",
            "  ",
        )
    if detail["obligations"]:
        out.add("Follow an obligation this call bears on:", "  ")
        for obligation in detail["obligations"]:
            out.add(f"acceptance run {detail['run_id']} --obligation {obligation}", "    ")
    return "\n".join(out.lines).rstrip() + "\n"
