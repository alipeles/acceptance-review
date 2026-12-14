"""`acceptance run <id> --obligation [<id>]` as text to read (#461).

The terminal's copy of the viewer's Obligation screen and the run's obligation
list. It works on the very structure `--json` prints (`ObligationView` and
`ObligationList`, dumped) and follows
`viewer/static/js/screens/obligation-format.js` section for section and word
for word: the rating box, then the six steps, each with the step of the run
that produced it and the calls behind it, or why it does not apply.

Stored words (a rating, a coverage status, a cause, a reason, a tier) are
printed as stored; a figure the record does not hold is left out. The raw
structure is still one flag away: `--json`.
"""

from __future__ import annotations

from typing import Any

from acceptance.runs import ObligationList, ObligationView
from acceptance.stage_text import _Out, count, short_id

# `acceptance.evidence_tier.EvidenceTier`, by value, as `runs.tier_name` names it.
TIERS = {
    1: "builder-claim",
    2: "static",
    3: "coverage-confirmed",
    4: "defect-killed",
    5: "ci-confirmed",
}

TIER_NOTES = {
    "static": "predicted by reading the test, not by running it",
    "defect-killed": "observed: the edit was verified and the tests were run against it",
}

KIND_LABELS = {
    "local": "local, no model",
    "model": "model calls",
    "sandboxed tests": "tests run in the sandbox",
}

STATE_LABELS = {
    "killed": "killed",
    "in_code": "already in the code",
    "survived": "survived",
    "unknown": "unknown",
}

STATE_NOTES = {
    "killed": "a test fails on it",
    "in_code": "the delivered code has this defect; no test could kill it",
    "survived": "no test fails on it",
    "unknown": "a pair was offered to the judge and never answered, so it is neither caught "
    "nor missed",
}


def state_label(state: str) -> str:
    return STATE_LABELS.get(state, state)


def tally(states: list[str]) -> str:
    """`1 killed · 4 already in the code`: killed always, survived unless a
    defect is in the code and none survived, the rest only when present."""
    parts = [f"{count(states.count('killed'))} killed"]
    if states.count("in_code"):
        parts.append(f"{count(states.count('in_code'))} already in the code")
    if states.count("survived") or not states.count("in_code"):
        parts.append(f"{count(states.count('survived'))} survived")
    if states.count("unknown"):
        parts.append(f"{count(states.count('unknown'))} unknown")
    return " · ".join(parts)


def in_code(d: dict[str, Any]) -> list[dict[str, str]]:
    """The obligation's defects the delivered code already has, each with the
    reason the mutation stage stored and the lines its repair edit would change
    (`where` and `quote` empty when it gave no repair)."""
    traces = {t["defect"]["id"]: t for t in d["trace"]["defects"]}
    found = []
    for x in d["defects"]:
        if x["state"] != "in_code":
            continue
        for a in traces[x["defect_id"]]["attempts"]:
            if a["outcome"] != "already_present":
                continue
            found.append({"id": x["defect_id"], **_present_at(a)})
    return found


def _present_at(a: dict[str, Any]) -> dict[str, str]:
    repair = a.get("repair")
    where = quote = ""
    if repair:
        lines = (
            f"line {repair['start_line']}"
            if repair["start_line"] == repair["end_line"]
            else f"lines {repair['start_line']}-{repair['end_line']}"
        )
        where = f"{repair['path']} {lines}"
        quote = " / ".join(line.strip() for line in repair["original"].splitlines() if line.strip())
    return {"reason": a.get("reason") or "", "where": where, "quote": quote}


NO_EVIDENCE_OWED = ("code_only", "neither")


def _plural(n: int, one: str, many: str) -> str:
    return one if n == 1 else many


def tier_name(tier: Any) -> str | None:
    if tier is None:
        return None
    return TIERS.get(tier, str(tier)) if isinstance(tier, int) else str(tier)


# --- the rating box -----------------------------------------------------------


def verdict(d: dict[str, Any]) -> tuple[str, str]:
    """(label, text): the rating as stored and the sentence it rests on."""
    o = d["obligation"]
    rating = d["rating"]["evidence_class"] if d.get("rating") else None
    if d["command"] == "decompose":
        return (
            "not rated",
            (
                "A decompose run rates nothing. A check run lists the ways it could break and "
                "rates it."
            ),
        )
    if o and o["required_evidence"] in NO_EVIDENCE_OWED:
        reason = o.get("required_evidence_reason") or ""
        return "owed no test", f"Evidence owed: {o['required_evidence']}. {reason}".strip()
    if not rating:
        return "not rated", "This run saved no rating for it."
    n, c = d["rating"]["enumerated_defects"], d["rating"]["covered_defects"]
    s = sum(1 for x in d["defects"] if x["state"] == "survived")
    u = sum(1 for x in d["defects"] if x["state"] == "unknown")
    i = sum(1 for x in d["defects"] if x["state"] == "in_code")
    recommended = len(d["recommendations"])
    if rating == "strongly_supported":
        text = f"Tests catch all {count(n)} of the defects listed for it."
    elif rating == "partially_supported":
        rest = []
        if i:
            rest.append(f"{count(i)} {_plural(i, 'is', 'are')} already in the code")
        if s:
            rest.append(f"{count(s)} {_plural(s, 'survives', 'survive')}")
        if u:
            rest.append(f"{count(u)} {_plural(u, 'is', 'are')} unknown")
        text = (
            f"Tests catch {count(c)} of the {count(n)} defects listed for it. {' and '.join(rest)}"
        )
        text += (
            f", and {_plural(recommended, 'a test is', 'tests are')} recommended."
            if recommended
            else "."
        )
    elif rating == "indeterminate" and u:
        text = (
            f"None of the {count(n)} defects listed for it is known to be caught, and "
            f"{count(u)} {_plural(u, 'was', 'were')} never answered."
        )
    elif rating == "unsupported":
        text = f"No test catches any of the {count(n)} defects listed for it."
    else:
        text = d["support"]["explanation"] if d.get("support") else f"Stored as {rating}."
    return rating, text


# --- the steps -----------------------------------------------------------------


def _source(step: dict[str, Any]) -> str:
    parts = [f"{step['position']} {step['stage']}" if step.get("position") else step["stage"]]
    kind = KIND_LABELS.get(step.get("kind") or "", step.get("kind") or "")
    if kind:
        parts.append(kind)
    parts += [f"call {c['number']}" for c in step["calls"]]
    return " · ".join(parts)


def _attempt(a: dict[str, Any]) -> str:
    if a["outcome"] in ("killed", "survived"):
        ran = f"{count(len(a['tests_run']))} {_plural(len(a['tests_run']), 'test', 'tests')} run"
        failing = f"; failing: {', '.join(a['killing_tests'])}" if a["killing_tests"] else ""
        verified = (
            "the edit was verified to make the defect true"
            if a["verified"]
            else "the edit was not verified to make the defect true, so this is not counted "
            "as evidence"
        )
        return (
            f"An edit was built and the tests run against it: {a['outcome']}. "
            f"{ran}{failing}; {verified}."
        )
    if a["outcome"] == "already_present":
        at = _present_at(a)
        where = f" At {at['where']}: {at['quote']}" if at["where"] else ""
        reason = f" {at['reason']}" if at["reason"] else ""
        return (
            f"The code was read and found to have it already: already in the code.{reason}{where}"
        )
    reason = f" {a['reason']}" if a.get("reason") else ""
    return f"No edit was run against it: {a['outcome']}.{reason}"


def _verdict_line(v: dict[str, Any]) -> str:
    tier = tier_name(v["tier"])
    how = (
        "The test was read against it" if tier == "static" else "The test was run against the edit"
    )
    by = []
    if v.get("judged_by"):
        by.append(f"judged by {v['judged_by']}")
    if v.get("jev_probability") is not None:
        by.append(f"Jev's probability {v['jev_probability']}")
    if v.get("carried_from"):
        by.append(f"carried from {v['carried_from']}")
    extra = " · ".join(part for part in (", ".join(by), v.get("reason") or "") if part)
    text = f"{how} · {v['test_id']}: {'fails on it' if v['kills'] else 'passes with it'} [{tier}]"
    return text + (f" ({extra})" if extra else "")


def _unjudged_line(u: dict[str, Any]) -> str:
    reason = f" ({u['reason']})" if u.get("reason") else ""
    return f"Paired with a test, never judged · {u['test_id']}: not judged: {u['cause']}{reason}"


def _origin(out: _Out, d: dict[str, Any]) -> None:
    where = d.get("task_path") or "the task"
    for c in d["claims"]:
        out.add(f"{c['id']} · line {c['line']} of {where}, word for word", "     ")
        for line in c["span"]["text"].splitlines() or [""]:
            out.lines.append(f"       > {line}")
    if not d["claims"] and d["obligation"]:
        for s in d["obligation"]["source_spans"]:
            out.add(f"characters {s['start']}–{s['end']} of {where}", "     ")
            for line in s["text"].splitlines() or [""]:
                out.lines.append(f"       > {line}")


def _stated(out: _Out, d: dict[str, Any]) -> None:
    o = d["obligation"]
    if not o:
        return
    reason = f": {o['required_evidence_reason']}" if o.get("required_evidence_reason") else ""
    rows = [
        ("states", o["description"]),
        ("look for", o["observable_behavior"]),
        (
            "type",
            " · ".join([o["type"], "explicit" if o["explicit"] else "entailed", o["importance"]]),
        ),
        ("evidence owed", o["required_evidence"] + reason),
    ]
    if o.get("satisfied_by_absence"):
        rows.append(("satisfied by", "absence: work not done"))
    for key, value in rows:
        out.add(f"{key}: {value}", "     ", "       ")
    shared = [s for s in d["shared_claims"] if s["obligations"]]
    for s in shared:
        n = len(s["obligations"])
        out.add(
            f"also from: {s['claim_id']} supports {count(n)} more "
            f"{_plural(n, 'obligation', 'obligations')}: {', '.join(s['obligations'])}",
            "     ",
            "       ",
        )
    if not shared:
        out.add("also from: No other obligation cites its claims.", "     ")
    for q in d["open_questions"]:
        _question(out, q, "     ")
    if d.get("obligation_from"):
        out.add(f"As the run last saved it, in {d['obligation_from']}.", "     ")


def _question(out: _Out, q: dict[str, Any], indent: str) -> None:
    label = "open question, resolved" if q["resolved"] else "open question, not resolved"
    out.add(f"[{label}] {q['id']}: {q['question']}", indent, indent + "  ")
    if q["resolved"] and q.get("resolution_rationale"):
        out.add(q["resolution_rationale"], indent + "  ")


def _defects(out: _Out, d: dict[str, Any]) -> None:
    states = [x["state"] for x in d["defects"]]
    n = len(states)
    out.add(f"{count(n)} {_plural(n, 'defect', 'defects')} listed: {tally(states)}", "     ")
    if d.get("execution"):
        e = d["execution"]
        ran = "tests run" if e["run"] else "tests not run"
        out.add(f"Execution tier ({ran}), stored reason: {e['reason']}", "     ", "       ")
    defect_set = d["trace"]["defect_set"]
    if defect_set and not defect_set["defects"]:
        out.add(f"None listed. The reason stored: {defect_set['reason']}", "     ")
    traces = {t["defect"]["id"]: t for t in d["trace"]["defects"]}
    for x in d["defects"]:
        t = traces[x["defect_id"]]
        defect = t["defect"]
        out.add("")
        tier = f"tier {x['tier']}" if x["tier"] else "no tier: no verdict was stored"
        out.add(
            f"{short_id(x['defect_id'], d['obligation_id'])} · {defect['type']}: "
            f"{state_label(x['state']).upper()} ({tier})",
            "     ",
        )
        out.add(defect["description"], "       ")
        out.add(STATE_NOTES.get(x["state"], ""), "       ")
        if x["caught_by"]:
            out.add(f"caught by {', '.join(x['caught_by'])}", "       ")
        checks = (
            [_attempt(a) for a in t["attempts"]]
            + [_verdict_line(v) for v in t["verdicts"]]
            + [_unjudged_line(u) for u in t["unjudged"]]
        )
        for line in checks:
            out.add(f"- {line}", "       ", "         ")
        if not checks:
            out.add("No test was paired with it, and no edit was run against it.", "       ")
        for g in x["calls"]:
            stage = f"{g['position']} {g['stage']}" if g.get("position") else g["stage"]
            numbers = ", ".join(f"call {c['number']}" for c in g["calls"])
            out.add(f"{stage}: {numbers}", "       ")


def _rating(out: _Out, d: dict[str, Any]) -> None:
    s = d.get("support")
    o = d["obligation"]
    r = d.get("rating") or {}
    rating = r.get("evidence_class")
    counts = ""
    if s and s["enumerated"]:
        counts = f"{count(s['covered'])} of {count(s['enumerated'])} killed"
        if s["unknown"]:
            counts += f", {count(s['unknown'])} unknown"
    elif r.get("enumerated_defects"):
        counts = f"{count(r['covered_defects'])} of {count(r['enumerated_defects'])} killed"
    line = f"rating: {rating or 'not rated'}" + (f" ({counts})" if counts else "")
    if r.get("achieved_evidence_tier"):
        line += f" · tier {r['achieved_evidence_tier']}"
    out.add(line, "     ")
    if s:
        out.add(f"Stored explanation: {s['explanation']}", "     ", "       ")
    if d["rules"]:
        out.add("The rule (support derivation applies it; no model is asked):", "     ")
        for rule in d["rules"]:
            mark = "  <- this one" if rule["applies"] else ""
            out.add(f"{rule['when']} → {rule['gives']}{mark}", "       ")
    still = [x for x in d["defects"] if x["state"] != "killed"]
    if rating and rating != "strongly_supported" and still:
        names = ", ".join(
            f"{short_id(x['defect_id'], d['obligation_id'])} ({state_label(x['state'])})"
            for x in still
        )
        out.add(
            f"strongly_supported needs every listed defect killed. Not killed: {names}.",
            "     ",
            "       ",
        )
    if s and o and o.get("evidence_class") and s["evidence_class"] != o["evidence_class"]:
        out.add(
            f"Support derivation gave {s['evidence_class']}; the run's last copy of the "
            f"obligation holds {o['evidence_class']}. A later step changed it.",
            "     ",
            "       ",
        )
    p = d.get("prior")
    if p:
        if not p["found"]:
            text = (
                f"Not compared: this run continues {p['run_id']}, which is not in this runs "
                "folder or holds no obligation with this id."
            )
        elif p["changed"]:
            text = f"Changed. In the continued run {p['run_id']} it was {p['evidence_class'] or 'not rated'}"
            if p.get("enumerated_defects"):
                text += (
                    f" ({count(p['covered_defects'])} of {count(p['enumerated_defects'])} killed)"
                )
            text += "."
        else:
            text = f"The same as in the continued run {p['run_id']}: {p['evidence_class'] or 'not rated'}."
        out.add(text, "     ", "       ")


def _coverage(out: _Out, d: dict[str, Any]) -> None:
    c = d.get("coverage")
    if not c:
        return
    out.add(f"status: {c['status']}", "     ")
    for r in c["diff_refs"]:
        out.add(f"cites: {r['file']} {r['hunk_header']}", "     ")
    for r in c["scope_examined"]:
        out.add(f"scope examined: {r['file']} {r['hunk_header']}", "     ")
    out.add(f"reason: {c['rationale']}", "     ", "       ")
    present = in_code(d)
    if present:
        out.add("Defects the delivered code already has (step 3):", "     ")
        for p in present:
            out.add(
                f"- {short_id(p['id'], d['obligation_id'])}: {p['reason']}", "       ", "         "
            )
            if p["where"]:
                out.add(f"at {p['where']}: {p['quote']}", "         ", "           ")


def _needed(out: _Out, d: dict[str, Any]) -> None:
    for item in d["recommendations"]:
        rec = item["recommendation"]
        state = "confirmed" if item["confirmed"] else "not confirmed"
        out.add(f"For defect {short_id(rec['defect_id'], d['obligation_id'])} [{state}]", "     ")
        out.add(rec["plausible_defect"], "       ")
        rows = [
            ("inputs", rec["required_inputs"]),
            ("boundary", rec["boundary_conditions"]),
            ("expect", rec["expected_output"]),
        ]
        if rec["required_assertions"]:
            rows.append(("assert", "; ".join(rec["required_assertions"])))
        rows.append(("conventions", rec["repo_conventions"]))
        for key, value in rows:
            out.add(f"{key}: {value}", "       ", "         ")
        out.add(
            "Confirmed: the recommended test was run against the defect and caught it."
            if item["confirmed"]
            else "Not confirmed. Nothing in this run has run the recommended test against the "
            "defect.",
            "       ",
            "         ",
        )
        if item["carried"]:
            out.add("Carried from the prior review rather than asked for in this run.", "       ")
    for u in d["unobtained"]:
        out.add(
            f"For defect {short_id(u['defect_id'], d['obligation_id'])} [asked for, none obtained]",
            "     ",
        )
        out.add(f"Stored reason: {u['reason']}", "       ", "         ")
    if not d["recommendations"] and not d["unobtained"]:
        all_killed = d["defects"] and all(x["state"] == "killed" for x in d["defects"])
        out.add(
            "Nothing: a test catches every listed defect."
            if all_killed
            else "No recommendation was saved for this obligation.",
            "     ",
        )


_BODIES = {1: _origin, 2: _stated, 3: _defects, 4: _rating, 5: _coverage, 6: _needed}

_STATE_LABELS = {"not applicable": "Does not apply", "not in record": "Not in this run’s record"}


def render(model: ObligationView) -> str:
    d = model.model_dump(mode="json")
    out = _Out()
    position = f"obligation {d['position']} of {d['total']}" if d.get("position") else "obligation"
    out.add(f"run {d['run_id']} ({d['command']}), {position}: {d['obligation_id']}")
    if d["obligation"]:
        out.add(d["obligation"]["description"], "  ", "  ")
    label, text = verdict(d)
    out.add(f"{label.upper()}: {text}", "  ", "    ")
    for step in d["steps"]:
        out.add("")
        out.add(f"{step['n']}. {step['title']}  [{_source(step)}]", "  ", "     ")
        if step["state"] != "shown":
            out.add(f"{_STATE_LABELS[step['state']]}. {step['note']}", "     ", "     ")
            continue
        if step.get("note"):
            out.add(step["note"], "     ", "     ")
        _BODIES[step["n"]](out, d)
    return "\n".join(out.lines)


def render_list(model: ObligationList) -> str:
    d = model.model_dump(mode="json")
    out = _Out()
    n = len(d["obligations"])
    out.add(
        f"run {d['run_id']} ({d['command']}): {count(n)} {_plural(n, 'obligation', 'obligations')}"
    )
    if d["command"] == "decompose":
        out.add(
            "A decompose run states obligations and stops: none is rated, and no code is read.",
            "  ",
        )
    for line in d["obligations"]:
        out.add("")
        out.add(line["id"], "  ")
        out.add(line["description"], "    ", "    ")
        out.add(f"type: {line['type']}", "    ")
        out.add(f"rating: {list_rating(line, d['command'])}", "    ")
        out.add(f"killed of listed: {list_killed(line)}", "    ")
        out.add(f"coverage: {line['coverage_status'] or '—'}", "    ")
    if d["open_questions"]:
        out.add("")
        out.add(f"Open questions: {len(d['open_questions'])}")
        for q in d["open_questions"]:
            _question(out, q, "  ")
    return "\n".join(out.lines)


def list_rating(line: dict[str, Any], command: str) -> str:
    if command == "decompose":
        return "not rated"
    if line["required_evidence"] in NO_EVIDENCE_OWED:
        return "owed no test"
    return line["evidence_class"] or "not rated"


def list_killed(line: dict[str, Any]) -> str:
    if not line["enumerated_defects"]:
        return "—"
    text = f"{count(line['covered_defects'])} of {count(line['enumerated_defects'])}"
    if line.get("unknown_defects"):
        text += f" · {count(line['unknown_defects'])} unknown"
    return text
