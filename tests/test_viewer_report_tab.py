"""The Report tab (#462): a check run's review, or a decompose run's breakdown.

Covers the Acceptance items that can be checked without a person, and the
owner's answers on the issue (2026-12-10):

- the verdict line, each rating, each tier and each limitation on screen are
  the stored values `render_report` reads, and `render_report` prints each of
  them (in its own case) for the same review: the parity test;
- a positive result is shown as stored, with its limitation beside it, never
  as proven or passed;
- every obligation, finding and recommendation links to the Obligation screen
  for the right item (a finding about no obligation links to its step);
- open questions and indeterminate ratings have states of their own;
- a decompose run shows its obligations with the claims each cites, the units
  set aside as background with their reasons, and the units marked unsure, and
  `acceptance decompose` prints the same units;
- every finding the review holds is shown, most important first, and one the
  printed report omits is marked;
- the tab a run opens on, remembered separately for check and decompose runs.

The formatting is the browser's own module, `report-format.js`, run under Node
by `tests/viewer_call_format_harness.mjs`. Runs are written into a temporary
store by `tests/viewer_runs.py`.
"""

from __future__ import annotations

import http.client
import json
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path

import pytest

from acceptance.cli import DecomposeResult, render_synthesis
from acceptance.evidence_tier import Component, EvidenceTier
from acceptance.report import render_report
from acceptance.review_state import ClaimSet, Finding, Link, Review
from acceptance.runs import Runs
from acceptance.runs_report import review_report
from acceptance.stage_outputs import LinkingOutput, StageOutputFile, SynthesisOutput
from acceptance.viewer.server import make_server
from tests.viewer_runs import (
    CLARIFY_RUN,
    D466_RUN,
    FINAL,
    FIXTURE_CHECK,
    OBLIGATION_RUN,
    POSITIVE_RUN,
    REPORT_RUN,
    write_call_states,
    write_report_states,
)

REPO = Path(__file__).resolve().parents[1]
STATIC = REPO / "src" / "acceptance" / "viewer" / "static"
FORMAT_JS = STATIC / "js" / "screens" / "report-format.js"
HARNESS = Path(__file__).resolve().parent / "viewer_call_format_harness.mjs"

CHECKS = [REPORT_RUN, CLARIFY_RUN, POSITIVE_RUN, OBLIGATION_RUN, FIXTURE_CHECK]


@pytest.fixture(scope="module")
def repo(tmp_path_factory):
    root = tmp_path_factory.mktemp("repo")
    runs = root / ".acceptance" / "runs"
    write_call_states(runs, tmp_path_factory.mktemp("transcripts"))
    write_report_states(runs)
    return root


def _runs_dir(repo: Path) -> Path:
    return repo / ".acceptance" / "runs"


@pytest.fixture(scope="module")
def served(repo):
    """Each run's `/api/runs/<id>/report`, fetched from a running viewer."""
    server = make_server(port=0, repo=repo)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    host, port = server.server_address[:2]
    try:
        yield http.client.HTTPConnection(host, port)
    finally:
        server.shutdown()
        server.server_close()


def _get(conn: http.client.HTTPConnection, path: str) -> tuple[int, bytes]:
    conn.request("GET", path)
    response = conn.getresponse()
    return response.status, response.read()


@pytest.fixture(scope="module")
def views(served) -> dict[str, dict]:
    out = {}
    for run_id in [*CHECKS, D466_RUN]:
        status, body = _get(served, f"/api/runs/{run_id}/report")
        assert status == 200, run_id
        out[run_id] = json.loads(body)
    return out


def _node() -> str:
    node = shutil.which("node")
    if node is None:
        if os.environ.get("CI"):
            pytest.fail("CI must run the Report-tab formatting tests; no `node` on PATH")
        pytest.skip("no `node` on PATH")
    return node


def _harness(value: dict, function: str = "screen") -> dict:
    out = subprocess.run(
        [_node(), str(HARNESS), str(FORMAT_JS), function],
        input=json.dumps(value),
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "TZ": "UTC"},
    )
    return json.loads(out.stdout)


@pytest.fixture(scope="module")
def screens(views) -> dict[str, dict]:
    return {run_id: _harness(view) for run_id, view in views.items()}


def _stored(repo: Path, run_id: str) -> dict:
    """review.json as saved, read without the read layer."""
    return json.loads((_runs_dir(repo) / run_id / "review.json").read_text())


def _printed(repo: Path, run_id: str) -> str:
    return render_report(Review.from_dict(_stored(repo, run_id)))


# --- the read layer and its route --------------------------------------------------


@pytest.mark.parametrize("run_id", [*CHECKS, D466_RUN])
def test_the_route_is_exactly_the_read_layer_structure(repo, views, run_id):
    assert views[run_id] == Runs(root=_runs_dir(repo)).report(run_id).model_dump(mode="json")


def test_a_run_with_neither_a_review_nor_a_breakdown_says_why(repo):
    runs = Runs(root=_runs_dir(repo))
    failed = runs.report("20261101-older-layout")
    assert failed.review is None and failed.breakdown is None
    assert failed.missing == "This run is failed and saved no review or breakdown."


# --- parity with render_report -------------------------------------------------------


@pytest.mark.parametrize("run_id", CHECKS)
def test_the_verdict_ratings_tiers_and_limitations_are_what_render_report_prints(
    repo, screens, run_id
):
    """On screen: the stored values `render_report` reads. In `render_report`'s
    output for the same review: each of them, in the case it prints."""
    stored = _stored(repo, run_id)
    printed = _printed(repo, run_id)
    screen = screens[run_id]["screen"]
    verdict = screen["verdict"]

    assert verdict["label"] == stored["completion"]["verdict"]
    assert f"Task completion: {verdict['label'].replace('_', '-').upper()}\n" in printed
    assert "".join(p["text"] for p in verdict["rationale"]) == stored["completion"]["rationale"]
    assert stored["completion"]["rationale"] in printed

    assert verdict["limitations"] == stored["completion"]["limitations"]
    for i, limitation in enumerate(verdict["limitations"], start=1):
        assert f"\n  {i}. {limitation}\n" in printed

    blocks = re.split(r"\n  \d+\. ", printed.split("\nObligations:\n", 1)[1])[1:]
    rows = screen["obligations"]
    assert len(rows) == len(stored["obligation_map"])
    for row, ob, block in zip(rows, stored["obligation_map"], blocks, strict=False):
        assert row["id"] == ob["id"]
        assert block.startswith(ob["description"])
        tests_owed = ob.get("required_evidence", "code_and_tests") in (
            "code_and_tests",
            "tests_only",
        )
        if not tests_owed:
            assert row["test"]["rating"]["label"] == "not required"
            assert row["tier"] is None
            assert f"test evidence: {row['test']['text']}" in block
            continue
        assert row["test"]["rating"]["label"] == ob["evidence_class"]
        names = {2: "static", 4: "defect-killed"}
        assert row["tier"]["label"] == names[ob["achieved_evidence_tier"]]
        line = (
            f"test evidence: {ob['evidence_class'].replace('_', ' ')} — {row['test']['text']}"
            if row["test"]["text"] and "(no mapped test)" not in row["test"]["text"]
            else f"test evidence: {ob['evidence_class'].replace('_', ' ')}"
        )
        assert line in block
        assert f"[tier: {row['tier']['label']}]" in block
        assert f"code evidence: {row['code']['status']}" in block


@pytest.mark.parametrize("run_id", CHECKS)
def test_each_trailing_section_is_the_text_render_report_prints(repo, views, run_id):
    printed = _printed(repo, run_id)
    sections = views[run_id]["review"]["sections"]
    for section in sections:
        assert "\n".join([f"{section['title']}:", *section["lines"]]) in printed, section["key"]
    assert views[run_id]["review"]["printed"] == printed


# --- a positive result is bounded ------------------------------------------------------


def test_a_positive_result_is_shown_bounded_with_its_limitation_beside_it(screens):
    verdict = screens[POSITIVE_RUN]["screen"]["verdict"]
    assert verdict["label"] == "no_material_gaps"
    assert verdict["state"] == "ok"
    assert verdict["lowestTier"]["label"] == "static"
    assert any("not proof of correctness" in lim for lim in verdict["limitations"])
    words = json.dumps(screens[POSITIVE_RUN]["screen"]).lower()
    assert not re.search(r"\b(proven|proved|passed|pass)\b", words)
    # Drawn in the same panel as the verdict, not at the foot of the page.
    report_js = (STATIC / "js" / "screens" / "report.js").read_text()
    panel = report_js[
        report_js.index("function verdictPanel") : report_js.index("// --- check: the obligations")
    ]
    assert "data-limitations" in panel and "lowestTier" in panel


# --- links ---------------------------------------------------------------------------


@pytest.mark.parametrize("run_id", CHECKS)
def test_every_obligation_and_recommendation_links_to_its_obligation_screen(screens, run_id):
    for row in screens[run_id]["screen"]["obligations"]:
        assert row["href"] == f"/runs/{run_id}/obligations/{row['id']}"
        if row["recommendation"]:
            assert row["recommendation"]["href"] == row["href"]
            assert row["recommendation"]["command"] == (
                f"acceptance recommendation --criterion {row['id']}"
            )
    for part in screens[run_id]["screen"]["verdict"]["rationale"]:
        if "href" in part:
            assert part["href"] == f"/runs/{run_id}/obligations/{part['id']}"


def test_a_finding_about_an_obligation_links_to_it_and_one_about_none_to_its_step(repo):
    """A coverage gap names its obligation by description (`coverage_finding`);
    the link resolves it to the obligation's id."""
    review = Review.from_dict(_stored(repo, REPORT_RUN))
    gap = Finding(
        type="coverage_gap",
        severity="high",
        description="Nothing adds the remainder to the last payment.",
        evidence_tier=EvidenceTier.STATIC,
        produced_by=Component.STATIC_ANALYZER,
        links=[Link(kind="requirement", ref=FINAL)],
        related_obligation="The last payment clears the balance",
    )
    report = review_report(review.model_copy(update={"findings": [*review.findings, gap]}))
    first = report.findings[0]
    assert first.finding.type == "coverage_gap"  # high sorts before medium and low
    assert first.obligation_id == FINAL
    assert first.stage == "coverage classification"
    rows = _harness({"run_id": REPORT_RUN, "review": report.model_dump(mode="json")})
    drill = rows["screen"]["findings"]["rows"][0]["drill"]
    assert drill == {
        "href": f"/runs/{REPORT_RUN}/obligations/{FINAL}",
        "text": f"Obligation screen: {FINAL}",
        "kind": "obligation",
    }
    for row in rows["screen"]["findings"]["rows"][1:]:
        assert row["drill"]["kind"] == "stage"


def test_the_links_are_served_by_the_viewer(served, screens):
    hrefs = set()
    for screen in screens.values():
        s = screen["screen"]
        if s["kind"] == "review":
            hrefs |= {row["href"] for row in s["obligations"]}
            hrefs |= {f["drill"]["href"] for f in s["findings"]["rows"] if f["drill"]}
            hrefs |= {q["href"] for q in s["questions"]["rows"]}
        else:
            hrefs |= {o["href"] for o in s["obligations"]}
            hrefs.add(s["unitsHref"])
    assert hrefs
    for href in sorted(hrefs):
        status, _ = _get(served, "/api" + href)
        assert status == 200, href
    for path in (
        f"/runs/{REPORT_RUN}",
        f"/runs/{REPORT_RUN}/report",
        f"/runs/{REPORT_RUN}/pipeline",
    ):
        status, page = _get(served, path)
        assert status == 200 and b'id="screen"' in page


# --- uncertainty is first-class -------------------------------------------------------


def test_open_questions_and_indeterminate_ratings_have_states_of_their_own(screens):
    clarify = screens[CLARIFY_RUN]["screen"]
    assert clarify["verdict"]["label"] == "needs_clarification"
    assert clarify["verdict"]["state"] == "unknown"
    [shown] = clarify["verdict"]["questions"]
    assert (shown["id"], shown["state"]) == ("oq-final-rounding", "open")
    assert [q["state"] for q in clarify["questions"]["rows"]] == ["open"]
    final = next(r for r in clarify["obligations"] if r["id"] == FINAL)
    assert final["test"]["rating"] == {"state": "indeterminate", "label": "indeterminate"}
    assert final["indeterminate"].startswith("Indeterminate is a result of its own")
    resolved = screens[REPORT_RUN]["screen"]["questions"]["rows"]
    assert [q["state"] for q in resolved] == ["resolved"]


def test_the_css_gives_uncertain_states_a_pattern_not_only_a_colour():
    css = (STATIC / "app.css").read_text()
    for selector, pattern in [
        (".verdict-unknown", "dashed"),
        (".verdict-unknown::before", "'? '"),
        (".report-unknown", "dashed"),
        (".tally-indeterminate", "repeating-linear-gradient"),
        (".verdict-warn", "double"),
    ]:
        rule = re.search(re.escape(selector) + r"[^{]*\{([^}]*)\}", css)
        assert rule and pattern in rule.group(1), selector


# --- findings ----------------------------------------------------------------------


def test_every_finding_is_shown_most_important_first_and_unprinted_ones_are_marked(repo, screens):
    stored = _stored(repo, REPORT_RUN)
    printed = _printed(repo, REPORT_RUN)
    rows = screens[REPORT_RUN]["screen"]["findings"]["rows"]
    assert sorted(r["type"] for r in rows) == sorted(f["type"] for f in stored["findings"])
    assert [r["severity"] for r in rows] == ["medium", "low"]
    absent = next(r for r in rows if r["type"] == "declaration_absent")
    assert absent["printed"] is False
    assert absent["printedNote"] == "not printed by check today"
    assert absent["description"] not in printed
    change = next(r for r in rows if r["type"] == "unrequested_change")
    assert change["printed"] is True and change["description"] in printed


def test_the_risky_label_is_shown_next_to_the_disposition(repo):
    """DR-485: risk is a label beside the disposition, with its own rationale,
    and the Report tab shows it there. A change not labelled risky shows no
    label."""
    review = Review.from_dict(_stored(repo, REPORT_RUN))

    def change(description: str, risky: bool) -> Finding:
        return Finding(
            type="unrequested_change",
            severity="high" if risky else "low",
            description=description,
            evidence_tier=EvidenceTier.STATIC,
            produced_by=Component.STATIC_ANALYZER,
            links=[Link(kind="code", ref=f"tax.py#{description}")],
            disposition="in_service",
            risky=risky,
            risk_rationale="raises an existing rate" if risky else "nothing existing changes",
        )

    findings = [change("rate raised", True), change("helper added", False)]
    report = review_report(review.model_copy(update={"findings": findings}))
    rows = _harness({"run_id": REPORT_RUN, "review": report.model_dump(mode="json")})
    by_description = {r["description"]: r for r in rows["screen"]["findings"]["rows"]}

    risky = by_description["rate raised"]
    assert (risky["disposition"], risky["risky"]) == ("in_service", True)
    assert risky["riskRationale"] == "raises an existing rate"
    assert by_description["helper added"]["risky"] is False

    # The DOM half renders that field as a tag beside the disposition tag.
    source = (FORMAT_JS.parent / "report.js").read_text()
    disposition_tag = source.index("f.disposition ? h('span', { class: 'tag' }")
    risky_tag = source.index("f.risky ? h('span', { class: 'tag tag-risky'")
    assert 0 < risky_tag - disposition_tag < 120


# --- a decompose run ---------------------------------------------------------------


def _saved(repo: Path, run_id: str, stage: str, model):
    path = _runs_dir(repo) / run_id / "outputs" / f"{stage.replace(' ', '-')}.json"
    return model.model_validate(StageOutputFile.model_validate_json(path.read_text()).output)


def _decompose_result(repo: Path) -> DecomposeResult:
    claim_set = _saved(repo, D466_RUN, "unit classification", ClaimSet)
    synthesis = _saved(repo, D466_RUN, "synthesis", SynthesisOutput)
    linking = _saved(repo, D466_RUN, "obligation linking", LinkingOutput)
    return DecomposeResult(
        claim_set=claim_set,
        synthesized=synthesis.obligations,
        obligations=linking.obligations,
        uncited_claims=synthesis.uncited,
    )


def test_a_decompose_run_shows_its_obligations_claims_and_set_aside_units(repo, screens):
    result = _decompose_result(repo)
    screen = screens[D466_RUN]["screen"]
    assert screen["kind"] == "breakdown"
    assert screen["headline"] == render_synthesis(result).splitlines()[0]
    assert [(o["id"], [c["id"] for c in o["claims"]]) for o in screen["obligations"]] == [
        (o.id, [r.id for r in o.claims]) for o in result.obligations
    ]
    for o in screen["map"]["obligations"]:
        assert o["href"] == f"/runs/{D466_RUN}/obligations/{o['id']}"
    cited = {c["id"]: c["citedBy"] for c in screen["map"]["claims"]}
    assert cited["claim-07"] == ["continue-no-per-requirement-carry", "continue-help-text"]
    units = {u.id: u for u in result.claim_set.units}
    assert [u["id"] for u in screen["background"]] == [
        u.id for u in result.claim_set.units if u.decision.value == "background"
    ]
    for u in screen["background"]:
        assert u["reason"] == units[u["id"]].reason
        assert u["text"] == units[u["id"]].span.text
    assert [u["id"] for u in screen["unsure"]] == ["unit-07"]
    assert [u["id"] for u in screen["undecided"]] == ["unit-12"]


def test_acceptance_decompose_prints_the_same_units_with_their_reasons(repo, screens):
    """The viewer shows nothing the CLI cannot (owner, 2026-12-10)."""
    printed = render_synthesis(_decompose_result(repo))
    text = " ".join(printed.split())
    # The CLI wraps at hyphens too, so compare with every space removed.
    bare = "".join(printed.split())
    screen = screens[D466_RUN]["screen"]
    assert "Units set aside as background (no claim was built from these):" in text
    assert "Units marked unsure (claims were built from these anyway):" in text
    assert "Units the answer did not decide (claims were built from these by default):" in text
    for group in ("background", "unsure", "undecided"):
        for u in screen[group]:
            flat = " ".join(u["text"].split()).removeprefix("- ")
            assert "".join(f"{u['id']} (line {u['line']}): {flat}".split()) in bare
            assert "".join(f"reason: {u['reason']}".split()) in bare


def test_the_decompose_output_says_none_when_no_unit_is_set_aside_or_unsure(repo):
    result = _decompose_result(repo)
    feeds = [
        u.model_copy(update={"decision": "feeds", "decided": True}) for u in result.claim_set.units
    ]
    text = render_synthesis(
        result.model_copy(
            update={"claim_set": result.claim_set.model_copy(update={"units": feeds})}
        )
    )
    tail = text.split("Units set aside as background", 1)[1]
    assert tail.count("(none)") == 2
    assert "did not decide" not in text


# --- which tab a run opens on ------------------------------------------------------


@pytest.mark.parametrize(
    ("command", "status", "stored", "tab"),
    [
        ("check", "completed", None, "report"),
        ("check", "completed", "pipeline", "pipeline"),
        ("check", "completed", "report", "report"),
        ("decompose", "completed", None, "pipeline"),
        ("decompose", "completed", "report", "report"),
        ("check", "failed", "report", "pipeline"),
        ("check", "running", "report", "pipeline"),
        ("decompose", "interrupted", "report", "pipeline"),
        ("check", "completed", "nonsense", "report"),
    ],
)
def test_the_tab_a_run_opens_on(command, status, stored, tab):
    run = {"command": command, "status": status}
    assert _harness({"run": run, "stored": stored}, "openingTab")["screen"] == tab


def test_the_last_tab_is_kept_per_command_in_this_browser_and_the_urls_are_routed():
    tabs = (STATIC / "js" / "tabs.js").read_text()
    assert "window.localStorage" in tabs
    assert "KEY + command" in tabs
    assert "onclick: () => rememberTab(run.command, name)" in tabs
    app = (STATIC / "js" / "app.js").read_text()
    assert "route('/runs/:id', renderRunHome" in app
    assert "route('/runs/:id/pipeline', renderRun," in app
    assert "route('/runs/:id/report', renderReport" in app
    run_js = (STATIC / "js" / "screens" / "run.js").read_text()
    assert "tabBar(view.summary.run, 'pipeline')" in run_js
