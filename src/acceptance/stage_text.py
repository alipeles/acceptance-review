"""`acceptance run <id> --stage <name>` as text to read (#459).

The terminal's copy of the viewer's Stage screen. It works on the very
structure `--json` prints (`StageDetail`, dumped) and follows
`viewer/static/js/screens/stage-format.js` section for section and word for
word: the header and its figures, what the step was given and by which step,
what it held back and reused, what it produced (a view made for unit
classification, synthesis, defect enumeration and pair mapping, and a field
list for every other step), and its calls. So the viewer shows nothing this
cannot, and the CLI tests pin that the two agree.

Stored words are printed as stored; a figure the record does not hold is left
out. The raw output is still one flag away: `--json`.
"""

from __future__ import annotations

import textwrap
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from acceptance.runs import StageDetail

_WIDTH = 88
DASH = "—"


# --- small formats, as the screen's -------------------------------------------


def fixed(value: float, places: int) -> str:
    """JavaScript's `toFixed`: the float's exact value, rounded half up."""
    exact = Decimal(value).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    return f"{exact:.{places}f}"


def count(n: int) -> str:
    return f"{n:,}"


def money(value: float | None) -> str:
    return DASH if value is None else f"${fixed(value, 4)}"


def seconds(value: float | None) -> str:
    if value is None:
        return DASH
    if value < 60:
        return f"{fixed(value, 1)}s"
    whole = int(Decimal(value).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    h, rest = divmod(whole, 3600)
    m, s = divmod(rest, 60)
    return f"{h}h {m:02d}m" if h else f"{m}m {s:02d}s"


def duration(value: float | None) -> str:
    if value is None:
        return DASH
    if 0 < value < 0.05:
        return "<0.1s"
    return seconds(value)


def percent(share: float | None) -> str | None:
    return None if share is None else f"{fixed(share * 100, 1)}%"


def counted(c: dict[str, Any] | None) -> str:
    return f"{count(c['count'])} {c['noun']}" if c else ""


def controls(c: dict[str, Any]) -> str:
    return " · ".join(
        f"{name} {'none' if c[name] is None else _js_string(c[name])}" for name in sorted(c)
    )


def _js_string(value: Any) -> str:
    """How JavaScript's `String()` writes a stored scalar."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def flatten(text: str) -> str:
    collapsed = " ".join(str(text).split())
    return collapsed.removeprefix("- ")


def subjects(s: dict[str, Any] | None) -> str:
    if not s:
        return ""
    parts = [f"whole {s['whole']}"] if s.get("whole") else []
    ids = [item["id"] for item in s.get("items") or []]
    parts += ids[:3]
    if len(ids) > 3:
        parts.append(f"+{len(ids) - 3} more")
    return ", ".join(parts)


def short_id(defect_id: str, obligation: str | None) -> str:
    prefix = f"{obligation}/"
    return defect_id[len(prefix) :] if obligation and defect_id.startswith(prefix) else defect_id


# --- the sections -------------------------------------------------------------


def figures(detail: dict[str, Any]) -> list[tuple[str, str]]:
    """(label, value) pairs, as the screen's header shows them."""
    view = detail.get("stage")
    if not view:
        return []
    line, usage = view["line"], view["usage"]
    out = [("wall", duration(line["seconds"]))]
    if not usage["provider_calls"] + usage["replayed_calls"]:
        return out
    at = detail["figures"]["max_concurrent"]
    at_once = f", {count(at)} at once" if at and at > 1 else ""
    if line.get("call_seconds") is not None:
        out.append(("in calls", f"{duration(line['call_seconds'])}{at_once}"))
    elif line.get("recorded_call_seconds") is not None:
        out.append(("in calls when recorded", duration(line["recorded_call_seconds"])))
    tokens = [f"{count(usage['prompt_tokens'])} in", f"{count(usage['completion_tokens'])} out"]
    if usage.get("reasoning_tokens") is not None:
        tokens.append(f"{count(usage['reasoning_tokens'])} reasoning")
    out.append(("tokens", " · ".join(tokens)))
    cached = percent(detail["figures"]["cached_share"])
    if cached is not None:
        out.append(("cached", cached))
    spent, recorded = money(usage["run_spend_usd"]), money(usage["evidence_cost_usd"])
    out.append(("spent", spent if spent == recorded else f"{spent} · {recorded} when recorded"))
    if usage["models"]:
        out.append(("model", " · ".join(usage["models"])))
    # As the screen: the record holds the controls as applied, not as requested.
    applied = [controls(c) for c in detail["figures"]["controls"]]
    if applied:
        out.append(("controls applied", "; ".join(applied)))
    return out


def outcome(trace: dict[str, Any]) -> str:
    if any(v["kills"] for v in trace["verdicts"]):
        return "killed"
    # The mutation stage found the delivered code already has it (#524).
    if any(a["outcome"] == "already_present" for a in trace.get("attempts") or []):
        return "already in the code"
    return "survived" if trace["verdicts"] else "not judged"


def _verdict(v: dict[str, Any]) -> str:
    judged = ", ".join(
        part
        for part in (
            f"judged by {v['judged_by']}" if v.get("judged_by") else "",
            f"carried from {v['carried_from']}" if v.get("carried_from") else "",
        )
        if part
    )
    text = f"{v['test_id']} {'fails on it' if v['kills'] else 'passes with it'}"
    text += f" · {judged}" if judged else ""
    return text + (f" ({v['reason']})" if v.get("reason") else "")


def _unjudged(u: dict[str, Any]) -> str:
    return f"{u['test_id']} not judged: {u['cause']}" + (f" ({u['reason']})" if u["reason"] else "")


class _Out:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def add(self, text: str = "", indent: str = "", hang: str | None = None) -> None:
        if not text:
            self.lines.append(indent.rstrip())
            return
        wrapped = textwrap.wrap(
            text,
            width=_WIDTH,
            initial_indent=indent,
            subsequent_indent=indent if hang is None else hang,
            break_on_hyphens=False,
        )
        self.lines.extend(wrapped or [indent + text])


def _units(out: _Out, output: dict[str, Any]) -> None:
    claims = {c["unit_id"]: c["id"] for c in output.get("claims") or []}
    units = output.get("units") or []
    groups = (
        ("feeds", "Claims", "Units the model said state something the change must do."),
        (
            "unsure",
            "Unsure",
            (
                "Units the model could not place. They feed claims, and are the first place to look "
                "when a claim turns out to be noise."
            ),
        ),
        (
            "background",
            "Set aside as background",
            "Units the model said the change owes nothing to.",
        ),
    )
    tally = " · ".join(
        f"{count(sum(1 for u in units if u['decision'] == key))} {title.lower()}"
        for key, title, _ in groups
    )
    out.add(f"{count(len(units))} units: {tally}", "  ")
    undecided = sum(1 for u in units if not u.get("decided", True))
    if undecided:
        out.add(
            f"{count(undecided)} unit(s) were not decided exactly once by the model, and feed "
            "claims by default.",
            "  ",
        )
    for key, title, note in groups:
        members = [u for u in units if u["decision"] == key]
        if not members:
            continue
        out.add()
        out.add(f"{title} ({len(members)})", "  ")
        out.add(note, "  ")
        previous = None
        for unit in members:
            head = f"{claims.get(unit['id']) or unit['id']} · line {unit['line']}"
            if unit.get("heading") and unit["heading"] != previous:
                head += f" · under “{unit['heading']}”"
            previous = unit.get("heading")
            if not unit.get("decided", True):
                head += " · not decided"
            out.add(head, "    ")
            out.add(flatten(unit["span"]["text"]), "      ")
            out.add(f"{unit['decision']}: {unit['reason']}", "      ")


def _obligations(out: _Out, output: dict[str, Any], claims: list[dict[str, Any]]) -> None:
    by_id = {c["id"]: c for c in claims}

    def claim(cid: str) -> str:
        c = by_id.get(cid)
        if c is None:
            return f"{cid}: not in this run’s claims"
        return f"{cid} · line {c['line']}: {flatten(c['span']['text'])}"

    cited: set[str] = set()
    for o in output.get("obligations") or []:
        tags = [o["type"], "explicit" if o["explicit"] else "entailed", o["required_evidence"]]
        if o.get("satisfied_by_absence"):
            tags.append("satisfied by absence")
        if o.get("importance"):
            tags.append(o["importance"])
        out.add()
        out.add(f"{o['id']}  [{', '.join(tags)}]", "  ")
        out.add(o["description"], "     ")
        out.add(f"Look for: {o['observable_behavior']}", "     ")
        for ref in o.get("claims") or []:
            cited.add(ref["id"])
            out.add(claim(ref["id"]), "     < ", "       ")
    reasons = {u["claim_id"]: u["reason"] for u in output.get("uncited") or []}
    declined = [cid for cid in reasons if cid not in cited]
    silent = [c["id"] for c in claims if c["id"] not in cited and c["id"] not in reasons]
    if declined:
        out.add()
        out.add("Claims no obligation cites, with a reason", "  ")
        for cid in declined:
            out.add(claim(cid), "  - ", "    ")
            out.add(f"reason: {reasons[cid]}", "    ")
    if silent:
        out.add()
        out.add("Claims no obligation cites, with no reason (these bound a review’s verdict)", "  ")
        for cid in silent:
            out.add(claim(cid), "  - ", "    ")


def _defects(out: _Out, output: dict[str, Any], traces: list[dict[str, Any]]) -> None:
    out.add(
        "Killed: a test was found or judged to fail on the defect. Survived: tests were judged "
        "and none fails on it. Not judged: no test was judged against it.",
        "  ",
    )
    by_obligation = {t["obligation_id"]: t for t in traces}
    for s in output.get("defect_sets") or []:
        trace = by_obligation.get(s["obligation_id"]) or {"defects": []}
        traced = {d["defect"]["id"]: d for d in trace["defects"]}
        empty = {"verdicts": [], "unjudged": [], "attempts": [], "recommendations": []}
        outcomes = [outcome(traced.get(d["id"], empty)) for d in s["defects"]]
        out.add()
        out.add(
            f"{s['obligation_id']}: {len(s['defects'])} defects · "
            f"{outcomes.count('killed')} killed · "
            + (
                f"{outcomes.count('already in the code')} already in the code · "
                if outcomes.count("already in the code")
                else ""
            )
            + f"{outcomes.count('survived')} survived · {outcomes.count('not judged')} not judged",
            "  ",
        )
        if s.get("reason"):
            out.add(s["reason"], "    ")
        if s.get("carried_from"):
            out.add(f"Reused, established against {s['carried_from']}.", "    ")
        for d, result in zip(s["defects"], outcomes, strict=True):
            t = traced.get(d["id"], empty)
            out.add(f"{short_id(d['id'], s['obligation_id'])} · {d['type']} · {result}", "    ")
            out.add(d["description"], "      ")
            if t["attempts"]:
                out.add(f"mutation: {', '.join(a['outcome'] for a in t['attempts'])}", "      ")
            if t["recommendations"]:
                out.add(f"{len(t['recommendations'])} test recommendation(s)", "      ")
            for v in t["verdicts"]:
                out.add(_verdict(v), "      ")
            for u in t["unjudged"]:
                out.add(_unjudged(u), "      ")


def _pairs(out: _Out, output: dict[str, Any], traces: list[dict[str, Any]]) -> None:
    info = {
        d["defect"]["id"]: (t["obligation_id"], d["defect"]["description"])
        for t in traces
        for d in t["defects"]
    }
    verdicts = output.get("verdicts") or []
    unjudged = output.get("unjudged") or []
    fails = sum(1 for v in verdicts if v["kills"])
    out.add(
        f"{count(len(verdicts))} pair verdicts: {count(fails)} fail on their defect, "
        f"{count(len(verdicts) - fails)} pass · {count(len(unjudged))} pairs not judged",
        "  ",
    )
    order: list[str] = []
    for item in [*verdicts, *unjudged]:
        if item["defect_id"] not in order:
            order.append(item["defect_id"])
    obligation_of = {d: info.get(d, ("", ""))[0] for d in order}
    for obligation in dict.fromkeys(obligation_of[d] for d in order):
        out.add()
        out.add(obligation or "defects of no enumerated obligation", "  ")
        for defect in (d for d in order if obligation_of[d] == obligation):
            mine = [v for v in verdicts if v["defect_id"] == defect]
            left = [u for u in unjudged if u["defect_id"] == defect]
            killed = sum(1 for v in mine if v["kills"])
            summary = f"{killed} fail · {len(mine) - killed} pass"
            summary += f" · {len(left)} not judged" if left else ""
            out.add(f"{short_id(defect, obligation)} · {summary}", "    ")
            if info.get(defect, ("", ""))[1]:
                out.add(info[defect][1], "      ")
            for v in mine:
                out.add(_verdict(v), "      ")
            for u in left:
                out.add(_unjudged(u), "      ")
    unusable = output.get("unusable_answers") or []
    if unusable:
        out.add()
        out.add("Unusable answers", "  ")
        for u in unusable:
            out.add(str(u), "    ")


_TITLE_KEYS = (
    "id",
    "name",
    "obligation_id",
    "defect_id",
    "test_id",
    "claim_id",
    "path",
    "identifier",
    "stage",
    "label",
)


def _title(value: Any) -> tuple[str, str | None]:
    if not isinstance(value, dict):
        return "", None
    for key in _TITLE_KEYS:
        if isinstance(value.get(key), str) and value[key]:
            return value[key], key
    return "", None


def _scalar(value: Any) -> str:
    if value is None:
        return "none"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if value == "":
        return "empty"
    return _js_string(value)


def _is_empty(value: Any) -> bool:
    if value is None or value == "" or value == [] or value == {}:
        return True
    return isinstance(value, dict) and all(_is_empty(v) for v in value.values())


def _tree(out: _Out, value: Any, indent: str, skip: str | None = None) -> None:
    """Every field of a typed value, labelled, the way the generic viewer draws it."""
    if isinstance(value, dict):
        for key, item in value.items():
            if key == skip:
                continue
            label = key.replace("_", " ")
            if isinstance(item, (dict, list)) and item and not _all_scalars(item):
                out.add(f"{label}:", indent)
                _tree(out, item, indent + "  ")
            elif isinstance(item, list):
                out.add(f"{label}: {_list_text(item)}", indent, indent + "    ")
            else:
                text = _scalar(item)
                if "\n" in text:
                    out.add(f"{label}:", indent)
                    for part in text.splitlines():
                        out.add(part, indent + "    ")
                else:
                    out.add(f"{label}: {text}", indent, indent + "    ")
        return
    if isinstance(value, list):
        for n, item in enumerate(value, start=1):
            title, key = _title(item)
            out.add(f"{n}. {title}".rstrip(), indent)
            if isinstance(item, (dict, list)):
                _tree(out, item, indent + "   ", key)
            else:
                out.add(_scalar(item), indent + "   ")
        return
    out.add(_scalar(value), indent)


def _all_scalars(value: Any) -> bool:
    return isinstance(value, list) and all(not isinstance(v, (dict, list)) for v in value)


def _list_text(items: list[Any]) -> str:
    return ", ".join(_scalar(v) if v is not None else "none" for v in items) if items else "none"


def view_for(detail: dict[str, Any]) -> str:
    if not detail.get("output"):
        return "none"
    return {
        "unit classification": "units",
        "synthesis": "obligations",
        "defect enumeration": "defects",
        "defect-to-test pair mapping": "pairs",
    }.get(detail["name"], "generic")


def _calls(out: _Out, detail: dict[str, Any]) -> None:
    calls = detail["calls"]
    live = sum(1 for c in calls if c["served_from"] == "provider")
    out.add(
        f"Model calls: {count(len(calls))} ({count(live)} live · {count(len(calls) - live)} replayed)"
    )
    labels = {c["stage"] for c in calls}
    for c in calls:
        is_live = c["served_from"] == "provider"
        usage = c.get("usage") or {}
        prompt, cached = usage.get("prompt_tokens"), usage.get("cached_tokens")
        time = c.get("seconds") if is_live else c.get("recorded_seconds")
        parts = [
            f"#{c['index'] + 1}",
            "live" if is_live else "replayed",
            f"{count(prompt) if isinstance(prompt, int) else DASH} in",
            f"{count(usage['completion_tokens']) if isinstance(usage.get('completion_tokens'), int) else DASH} out",
        ]
        share = percent(cached / prompt) if isinstance(cached, int) and prompt else None
        if share is not None:
            parts.append(f"{share} cached")
        parts.append(duration(time) + ("" if is_live else " when recorded"))
        cost = usage.get("cost_usd")
        parts.append(money(cost) if isinstance(cost, (int, float)) else DASH)
        out.add("  ".join(parts), "  ")
        about = subjects(c.get("subjects"))
        label = f"{c['stage']} · " if len(labels) > 1 else ""
        out.add(f"{label}about: {about or DASH}", "      ", "        ")
        out.add(f"recording {c['key']}", "      ")


def render(model: StageDetail) -> str:
    detail = model.model_dump(mode="json")
    out = _Out()
    view = detail.get("stage")
    line = view["line"] if view else None
    where = (
        f"step {detail['position']} of {detail['steps']}"
        if detail.get("position")
        else "not in the run’s step record"
    )
    out.add(f"{detail['name']}  ({where}, run {detail['run_id']})")
    out.add(
        detail.get("purpose") or "This version of the tool has no description of this step.", "  "
    )
    neighbours = []
    if detail.get("previous"):
        neighbours.append(f"previous: {detail['position'] - 1} {detail['previous']}")
    if detail.get("next"):
        neighbours.append(f"next: {detail['position'] + 1} {detail['next']}")
    if neighbours:
        out.add(" · ".join(neighbours), "  ")
    figs = figures(detail)
    if figs:
        out.add(" · ".join(f"{label} {value}" for label, value in figs), "  ", "    ")

    skipped = line.get("skipped_because") if line else None
    if skipped:
        out.add()
        out.add(f"This step did nothing: {skipped}")
    if line is None:
        out.add()
        out.add(
            "The run’s step record has no line for this step: it never ran in this run, or the "
            "run was recorded before steps were timed."
        )
    if line and line["status"] == "failed":
        out.add()
        out.add("The run stopped in this step. What it produced before stopping was not saved.")

    given_lines = _Out()
    # The step's own count of what it was given heads the section; each line
    # under it is one earlier step's output, so the count is not a line itself.
    title = f"Given: {counted(line['given'])}" if line and line.get("given") else "Given"
    for g in detail["given"]:
        frm = f"from {g['position']} {g['stage']}" if g.get("position") else f"from {g['stage']}"
        what = (
            f"did nothing: {g['skipped_because']}"
            if g.get("skipped_because")
            else counted(g.get("produced"))
        )
        given_lines.add(f"{what or 'its output'}  {frm}", "  ")
    if detail["reused"]:
        given_lines.add(
            f"Reused from an earlier review: {count(len(detail['reused']))} reused from an earlier "
            "review rather than asked again",
            "  ",
        )
        for r in detail["reused"]:
            text = f"{r['kind']} {r['id']}"
            if r.get("carried_from"):
                text += f" · established against {r['carried_from']}"
            given_lines.add(text, "    - ", "      ")
    elif any(g["stage"] == "prior run lookup" for g in detail["given"]):
        given_lines.add(
            "None reused from an earlier review: everything was produced in this run.",
            "  ",
        )
    if detail["held_back"]:
        given_lines.add(f"Held back: {len(detail['held_back'])}", "  ")
        for held in detail["held_back"]:
            given_lines.add(f"{held['obligation_id']}: {held['reason']}", "    - ", "      ")
    if not detail["given"] and not skipped:
        given_lines.add("This step read no earlier step’s output.", "  ")
    if given_lines.lines:
        out.add()
        out.add(title)
        out.lines += given_lines.lines

    kind = view_for(detail)
    output = (detail.get("output") or {}).get("output")
    shown = output is not None and (kind != "generic" or not _is_empty(output))
    if not skipped or shown:
        out.add()
        produced = line.get("produced") if line else None
        out.add(f"Produced: {counted(produced)}" if produced else "Produced")
        if kind == "none":
            out.add("This step saved no output.", "  ")
        elif kind == "units":
            _units(out, output)
        elif kind == "obligations":
            _obligations(out, output, detail["claims"])
        elif kind == "defects":
            _defects(out, output, detail["traces"])
        elif kind == "pairs":
            _pairs(out, output, detail["traces"])
        else:
            _tree(out, output, "  ")
        saved = detail.get("output") or {}
        if saved.get("partitions") or saved.get("prefilters"):
            out.add()
            out.add("Observed during the step", "  ")
            observed = {
                "partitions": saved.get("partitions"),
                "prefilters": saved.get("prefilters"),
            }
            _tree(out, observed, "    ")

    if detail["calls"]:
        out.add()
        _calls(out, detail)
    elif not skipped and line is not None:
        out.add()
        out.add("This step made no model call.")
    return "\n".join(out.lines).rstrip() + "\n"
