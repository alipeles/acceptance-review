"""`acceptance ui`: the local, read-only run viewer (#457).

The Acceptance items this file covers are the ones that need no run data:
the server binds to 127.0.0.1, no shipped front-end file loads anything from
another host, and the front-end files are in the built package's data. The
items over run data are in `tests/test_viewer_runs_screen.py`.
"""

from __future__ import annotations

import http.client
import json
import re
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from acceptance import cli
from acceptance.viewer import server as viewer_server
from acceptance.viewer.server import HOST, make_server, static_root

REPO = Path(__file__).resolve().parents[1]
STATIC = REPO / "src" / "acceptance" / "viewer" / "static"


# --- the server ------------------------------------------------------------


@pytest.fixture
def running(tmp_path):
    server = make_server(port=0, repo=tmp_path)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()


def _request(server, method: str, path: str) -> tuple[int, dict[str, str], bytes]:
    host, port = server.server_address[:2]
    conn = http.client.HTTPConnection(host, port, timeout=5)
    try:
        conn.request(method, path)
        response = conn.getresponse()
        return response.status, dict(response.getheaders()), response.read()
    finally:
        conn.close()


def test_the_server_binds_to_127_0_0_1_only():
    server = make_server(port=0)
    try:
        assert server.server_address[0] == "127.0.0.1"
        assert HOST == "127.0.0.1"
    finally:
        server.server_close()


def test_the_cli_has_no_way_to_bind_another_host():
    """The address is fixed, not a default: no `--host` or `--bind` flag."""
    args = cli.build_parser().parse_args(["ui", "--port", "9123"])
    assert vars(args) == {"command": "ui", "port": 9123}


def test_serve_prints_the_address_it_listens_on(monkeypatch, capsys, tmp_path):
    # `serve` leaves its address in `.acceptance/ui.json` while it runs (#463);
    # kept out of this repository's own.
    monkeypatch.chdir(tmp_path)

    class FakeServer:
        server_address = ("127.0.0.1", 4321)

        def serve_forever(self):
            raise KeyboardInterrupt

        def server_close(self):
            pass

    monkeypatch.setattr(viewer_server, "make_server", lambda port: FakeServer())
    assert viewer_server.serve(port=4321) == 0
    assert "http://127.0.0.1:4321/" in capsys.readouterr().out


def test_acceptance_ui_starts_the_viewer(monkeypatch):
    """Wiring: the `ui` command reaches `serve` with the port given."""
    seen = {}

    def fake_serve(port):
        seen["port"] = port
        return 0

    monkeypatch.setattr(viewer_server, "serve", fake_serve)
    assert cli.main(["ui", "--port", "9124"]) == 0
    assert seen == {"port": 9124}


def test_check_and_decompose_do_not_import_the_viewer():
    code = "import sys, acceptance.cli; print(any(m.startswith('acceptance.viewer') for m in sys.modules))"
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True, cwd=REPO
    )
    assert out.stdout.strip() == "False"


def test_every_screen_path_serves_the_app_shell(running):
    for path in ("/", "/runs", "/runs/some-run-id/stages/3"):
        status, headers, body = _request(running, "GET", path)
        assert status == 200
        assert headers["Content-Type"].startswith("text/html")
        assert b'<main id="screen"' in body


def test_static_files_are_served_with_their_types(running):
    status, headers, _ = _request(running, "GET", "/static/js/app.js")
    assert (status, headers["Content-Type"]) == (200, "text/javascript; charset=utf-8")
    status, headers, _ = _request(running, "GET", "/static/app.css")
    assert (status, headers["Content-Type"]) == (200, "text/css; charset=utf-8")


@pytest.mark.parametrize(
    "path", ["/static/../server.py", "/static/%2e%2e/server.py", "/static/missing.js"]
)
def test_static_paths_cannot_leave_the_static_directory(running, path):
    status, _, body = _request(running, "GET", path)
    assert status == 404
    assert b"HOST" not in body


def test_a_repository_with_no_runs_lists_none(running):
    """The viewer reads `<repo>/.acceptance/runs/`, which here does not exist."""
    status, headers, body = _request(running, "GET", "/api/runs")
    assert status == 200
    assert headers["Content-Type"] == "application/json"
    assert json.loads(body) == {"runs": [], "unreadable": [], "disk_bytes": 0}


def test_an_unknown_api_path_is_a_404(running):
    status, _, _ = _request(running, "GET", "/api/nothing-here")
    assert status == 404


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_no_write_method_is_answered(running, method):
    for path in ("/api/runs", "/runs", "/static/app.css"):
        status, _, _ = _request(running, method, path)
        assert status == 405


def test_every_response_forbids_loading_from_another_host(running):
    _, headers, _ = _request(running, "GET", "/runs")
    policy = headers["Content-Security-Policy"]
    assert "default-src 'self'" in policy
    assert "connect-src 'self'" in policy


# --- no outbound request from the shipped files ------------------------------

# Any absolute or protocol-relative URL is refused outright, not just ones in a
# loading position: a shipped file has no reason to name another host at all,
# and the blunt rule cannot be dodged by a loading form the patterns miss.
_ABSOLUTE_URL = re.compile(r"\b[a-z][a-z0-9+.-]*://", re.IGNORECASE)
_PROTOCOL_RELATIVE = re.compile(
    r"""(?:src|href|action|poster|srcset)\s*=\s*["']?\s*//"""
    r"""|url\(\s*["']?\s*//"""
    r"""|@import\s+["']\s*//"""
    r"""|\bfrom\s*["']\s*//"""
    r"""|\bimport\s*\(\s*["']\s*//"""
    r"""|\bimport\s*["']\s*//"""
    r"""|\bfetch\s*\(\s*["'`]\s*//""",
    re.IGNORECASE,
)


def external_references(text: str) -> list[str]:
    """Every place `text` names another host."""
    return [m.group(0) for m in _ABSOLUTE_URL.finditer(text)] + [
        m.group(0) for m in _PROTOCOL_RELATIVE.finditer(text)
    ]


def _shipped_text_files() -> list[Path]:
    files = [p for p in STATIC.rglob("*") if p.is_file()]
    return [p for p in files if p.suffix in {".html", ".css", ".js", ".svg", ".json"}]


@pytest.mark.parametrize(
    "sample",
    [
        '<script src="https://cdn.example.com/x.js"></script>',
        '<link rel="stylesheet" href="//fonts.example.com/css">',
        "@font-face { src: url(//fonts.example.com/plex.woff2); }",
        "@import 'https://example.com/a.css';",
        "import { x } from '//esm.example.com/x.js';",
        "const m = await import('https://esm.example.com/x.js');",
        '<img src="http://example.com/a.png">',
        "fetch('//api.example.com/runs')",
    ],
)
def test_the_scan_catches_each_way_of_loading_from_another_host(sample):
    """The scan below is evidence only if it would fail on a real offender."""
    assert external_references(sample)


def test_the_scan_allows_same_origin_paths():
    ok = '<script type="module" src="/static/js/app.js"></script> import { h } from "./dom.js";'
    assert external_references(ok) == []


def test_no_shipped_front_end_file_loads_anything_from_another_host():
    files = _shipped_text_files()
    assert {p.name for p in files} >= {"index.html", "app.css", "app.js"}
    offenders = {
        str(p.relative_to(STATIC)): refs
        for p in files
        if (refs := external_references(p.read_text(encoding="utf-8")))
    }
    assert offenders == {}


def test_every_shipped_file_is_text_or_a_font():
    """A binary file the scan cannot read could still name a host."""
    allowed = {".html", ".css", ".js", ".svg", ".json", ".woff2", ".txt"}
    unexpected = [p for p in STATIC.rglob("*") if p.is_file() and p.suffix not in allowed]
    assert unexpected == []


# --- the front end is package data --------------------------------------------


@pytest.mark.filterwarnings("ignore:`project.license` as a TOML table is deprecated")
def test_the_built_package_data_lists_every_front_end_file(monkeypatch):
    """Ask setuptools which files `build_py` would ship, from `pyproject.toml`.

    This is the list a wheel is built from, so a front-end file missing here
    would be missing from an installed `acceptance ui`.
    """
    from setuptools.config.pyprojecttoml import apply_configuration
    from setuptools.dist import Distribution

    monkeypatch.chdir(REPO)
    dist = apply_configuration(Distribution(), REPO / "pyproject.toml")
    # Only the declared `package-data` globs, not the manifest: reading the
    # manifest runs `egg_info`, which writes into `src/`, and it would also let
    # a file pass because git tracks it rather than because it is declared.
    dist.include_package_data = False
    build_py = dist.get_command_obj("build_py")
    build_py.ensure_finalized()
    shipped = {
        str(Path(src_dir, name).resolve().relative_to(STATIC.resolve()))
        for package, src_dir, _build_dir, names in build_py.data_files
        if package == "acceptance.viewer"
        for name in names
    }
    on_disk = {str(p.relative_to(STATIC)) for p in STATIC.rglob("*") if p.is_file()}
    assert on_disk, "no front-end files found"
    assert on_disk <= shipped


def test_the_installed_package_can_read_the_front_end():
    assert (static_root() / "index.html").is_file()
    assert (static_root() / "js" / "app.js").is_file()
