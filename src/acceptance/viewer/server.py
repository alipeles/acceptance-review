"""`acceptance ui`: a read-only HTTP server on the loopback interface.

Built on the standard library's `http.server` (see
`docs/DR-457-run-viewer-stack.md`). It serves three kinds of path:

- `/api/...`: JSON from `acceptance.viewer.api`.
- `/static/...`: the front end, read from the package's `static/` directory.
- anything else: `index.html`, so every screen has its own URL that can be
  linked and reloaded, and the front end's router draws it.

Only GET and HEAD are answered. The Content-Security-Policy header stops the
page from loading anything from another host, as a second line behind the scan
of the shipped files in `tests/test_viewer.py`.
"""

from __future__ import annotations

import json
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import parse_qs, unquote, urlsplit

from acceptance.runs import Runs
from acceptance.ui_address import remove_address, write_address
from acceptance.viewer.api import ApiContext, NotFound, Unreadable, dispatch

if TYPE_CHECKING:  # `importlib.resources.abc` is 3.11+; the floor is 3.10.
    from importlib.resources.abc import Traversable

# Never configurable: the viewer is local by construction (§3.1). A flag to
# bind elsewhere would turn a read-only local page into a network service.
HOST = "127.0.0.1"
DEFAULT_PORT = 8765

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json",
    ".svg": "image/svg+xml",
    ".woff2": "font/woff2",
    ".txt": "text/plain; charset=utf-8",
}

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
        "font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
        "form-action 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


def static_root() -> Traversable:
    return resources.files("acceptance.viewer") / "static"


def _static_file(relative: str) -> Traversable | None:
    """The shipped file at `relative`, or None. Refuses any path that climbs."""
    parts = [p for p in relative.split("/") if p]
    if not parts or any(p in (".", "..") or p.startswith(".") or "\\" in p for p in parts):
        return None
    node = static_root()
    for part in parts:
        node = node / part
    return node if node.is_file() else None


class ViewerHandler(BaseHTTPRequestHandler):
    server_version = "acceptance-ui"
    sys_version = ""
    repo: Path = Path(".")
    # The read layer's own default (`Runs().root`), so the location of run
    # records is spelled only in `acceptance.runs` and `run_record`.
    runs_root: Path = Runs().root

    def do_GET(self) -> None:
        self._answer(include_body=True)

    def do_HEAD(self) -> None:
        self._answer(include_body=False)

    def _refuse(self) -> None:
        self._send(HTTPStatus.METHOD_NOT_ALLOWED, b'{"error": "read-only"}', ".json", True)

    do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = _refuse

    def _answer(self, *, include_body: bool) -> None:
        parts = urlsplit(self.path)
        path = unquote(parts.path)
        if path == "/api" or path.startswith("/api/"):
            query = {name: values[-1] for name, values in parse_qs(parts.query).items()}
            context = ApiContext(repo=self.repo, runs=Runs(root=self.runs_root))
            try:
                payload = dispatch(path, context, query)
            except NotFound as exc:
                body = json.dumps({"error": "not found", "detail": str(exc)}).encode()
                self._send(HTTPStatus.NOT_FOUND, body, ".json", include_body)
                return
            except Unreadable as exc:
                body = json.dumps({"error": "unreadable run", "detail": str(exc)}).encode()
                self._send(HTTPStatus.UNPROCESSABLE_ENTITY, body, ".json", include_body)
                return
            self._send(HTTPStatus.OK, json.dumps(payload).encode(), ".json", include_body)
            return
        if path.startswith("/static/"):
            node = _static_file(path[len("/static/") :])
            if node is None:
                self._send(HTTPStatus.NOT_FOUND, b"not found", ".txt", include_body)
                return
            self._send(HTTPStatus.OK, node.read_bytes(), Path(node.name).suffix, include_body)
            return
        index = static_root() / "index.html"
        self._send(HTTPStatus.OK, index.read_bytes(), ".html", include_body)

    def _send(self, status: HTTPStatus, body: bytes, suffix: str, include_body: bool) -> None:
        self.send_response(status)
        self.send_header("Content-Type", CONTENT_TYPES.get(suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(body)))
        for name, value in SECURITY_HEADERS.items():
            self.send_header(name, value)
        self.end_headers()
        if include_body:
            self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        """Quiet: a request log on stderr would bury the address line."""


def make_server(
    port: int = DEFAULT_PORT, repo: Path | None = None, runs_root: Path | None = None
) -> ThreadingHTTPServer:
    """A server bound to 127.0.0.1. `port=0` picks a free one (used by tests).

    Run records are read from `runs_root`, by default the repository's
    `.acceptance/runs/`, the directory `check` and `decompose` write to.
    """
    repo = repo or Path.cwd()
    handler = type(
        "BoundViewerHandler",
        (ViewerHandler,),
        {"repo": repo, "runs_root": runs_root or repo / Runs().root},
    )
    server = ThreadingHTTPServer((HOST, port), handler)
    server.daemon_threads = True
    return server


def serve(port: int = DEFAULT_PORT, out=None) -> int:
    """Run until interrupted. Prints the address the viewer is at."""
    out = out or sys.stdout
    try:
        server = make_server(port)
    except OSError as exc:
        print(f"acceptance: error: cannot listen on {HOST}:{port}: {exc}", file=sys.stderr)
        return 1
    host, bound_port = server.server_address[:2]
    url = f"http://{host}:{bound_port}/"
    print(f"acceptance ui: {url}  (read-only; Ctrl-C to stop)", file=out)
    out.flush()
    # So `check` and `decompose` can print where to watch their run (#463).
    # The only file the viewer writes, and it is not run data.
    try:
        write_address(url)
    except OSError:
        pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        remove_address()
    return 0
