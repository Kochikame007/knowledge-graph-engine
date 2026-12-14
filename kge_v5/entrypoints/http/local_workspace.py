"""Serve the single-user workspace and legacy viewer over private loopback HTTP."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from secrets import token_urlsafe
from urllib.parse import parse_qs, unquote, urlsplit

from kge_v5.local_intake.browser_session import BrowserSession, open_session
from kge_v5.local_intake.document_batch import MAX_DOCUMENTS
from kge_v5.sources.registry import RegistryError


_ASSETS = {"": ("onboarding_browser.html", "text/html"), "onboard.css": ("onboarding_browser.css", "text/css"),
           "onboard.js": ("onboarding_browser.js", "text/javascript")}
_MAX_REQUEST = 96 * 1024
_MAX_BATCH_REQUEST = _MAX_REQUEST * (MAX_DOCUMENTS + 1)
_CSP = "default-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'; "
_APP_CSP = (_CSP + "script-src 'self'; style-src 'self'; connect-src 'self'; worker-src 'self'; "
            "font-src 'self'; img-src 'self' data:")
_GRAPH_CSP = _CSP + "script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:"
_PACKAGE = Path(__file__).parents[2]
_LEGACY_ASSETS = _PACKAGE / "local_intake"
_WORKSPACE_ASSETS = _PACKAGE / "workspace_ui" / "assets"
_WORKSPACE_TYPES = {".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml",
                    ".png": "image/png", ".webp": "image/webp", ".woff2": "font/woff2"}
_ASSET_NAME = re.compile(r"[a-zA-Z0-9_-][a-zA-Z0-9._-]{0,100}")
_COMMAND_FIELDS = {
    "review": {"repository", "commit", "goal", "document", "graphDocuments", "useExistingGraph"},
    "build": {"job", "reviewId", "use", "replacement", "documents"},
    "resolve": {"job", "reviewId", "item", "target", "action"},
    "run": {"job", "reviewId", "use", "replacement", "documents", "submissionKey"},
    "path": {"seed", "target", "direction"},
}


def _unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


class _Handler(BaseHTTPRequestHandler):
    """Accept same-origin JSON commands and serve only the generated graph and bundled UI."""

    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def log_message(self, *_):
        # Do not write the local capability URL or user inputs to HTTP access logs.
        pass

    def _respond(self, status, data, content_type, *, csp=_APP_CSP):
        self.send_response(status)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Security-Policy", csp)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (OSError, TimeoutError):
            pass

    def _json(self, status, body):
        self._respond(status, json.dumps(body, ensure_ascii=True).encode(), "application/json")

    def _route(self):
        host = f"127.0.0.1:{self.server.server_port}"
        if self.headers.get_all("Host") != [host]:
            self._json(403, {"error": "BROWSER_HOST_DENIED"})
            return None
        if not self.path.startswith(self.server.prefix):
            self._json(404, {"error": "BROWSER_NOT_FOUND"})
            return None
        return self.path[len(self.server.prefix):]

    def _failure(self, error):
        code = error.code
        status = (404 if code == "WORKSPACE_NOT_FOUND" else
                  409 if code in {"BROWSER_BUSY", "WORKSPACE_SUBMISSION_CONFLICT",
                                  "WORKSPACE_REVIEW_ALREADY_SUBMITTED"} else 422)
        self._json(status, {"error": code, "fields": error.fields})

    def _workspace_get(self, parts, query):
        session = self.server.session
        store = session.workspace
        try:
            match parts:
                case ["configuration"] | ["capabilities"]:
                    result = {**session.configuration(), "durableRuns": True,
                              "graphKinds": ["java", "go"], "legacyUrl": "legacy", "graphDocuments": False}
                case ["runs"]:
                    result = {"runs": store.snapshots()}
                case ["runs", identifier]:
                    result = store.run(identifier)
                case ["graphs"]:
                    result = {"graphs": store.catalog()}
                case ["graphs", graph_id, "revisions", revision, *suffix]:
                    graph = store.graph(graph_id, revision)
                    if suffix == ["offline"] and not query:
                        self._respond(200, graph.offline(), "text/html", csp=_GRAPH_CSP)
                        return
                    result = graph.read(suffix, query)
                case _:
                    raise RegistryError("WORKSPACE_NOT_FOUND")
        except RegistryError as error:
            self._failure(error)
        except OSError:
            self._json(500, {"error": "BROWSER_STORAGE_ERROR"})
        else:
            self._json(200, result)

    def do_GET(self):
        suffix = self._route()
        if suffix is None:
            return
        session = self.server.session
        if suffix.startswith("api/v1/") and session.workspace:
            try:
                path = urlsplit(suffix)
                query = parse_qs(path.query, keep_blank_values=True, max_num_fields=5)
                parts = [unquote(item, errors="strict") for item in path.path.removeprefix("api/v1/").split("/")]
            except (ValueError, UnicodeError):
                self._json(400, {"error": "INVALID_BROWSER_REQUEST"})
                return
            self._workspace_get(parts, query)
            return
        if suffix == "configuration":
            self._json(200, session.configuration())
            return
        try:
            if session.workspace and self.server.framework and suffix == "":
                self._respond(200, (_WORKSPACE_ASSETS / "index.html").read_bytes(), "text/html")
                return
            if session.workspace and self.server.framework and suffix.startswith("assets/"):
                name = suffix.removeprefix("assets/")
                content_type = _WORKSPACE_TYPES.get(Path(name).suffix)
                if _ASSET_NAME.fullmatch(name) and content_type:
                    self._respond(200, (_WORKSPACE_ASSETS / name).read_bytes(), content_type)
                    return
            if suffix == "legacy":
                suffix = ""
            if suffix in _ASSETS:
                filename, content_type = _ASSETS[suffix]
                self._respond(200, (_LEGACY_ASSETS / filename).read_bytes(), content_type)
                return
            match = re.fullmatch(r"graph/([A-Za-z0-9_-]{24})/viewer\.html", suffix)
            data = session.artifact(match[1]) if match else None
            if data is not None:
                self._respond(200, data, "text/html", csp=_GRAPH_CSP)
                return
        except (OSError, RegistryError):
            self._json(404, {"error": "BROWSER_NOT_FOUND"})
            return
        self._json(404, {"error": "BROWSER_NOT_FOUND"})

    def do_POST(self):
        suffix = self._route()
        if suffix is None:
            return
        session = self.server.session
        command = {"api/v1/reviews": "review",
                   "api/v1/runs": "run"}.get(suffix, suffix) if session.workspace else suffix
        operation = {"review": session.preview, "build": session.build, "resolve": session.resolve}.get(command)
        if session.workspace and command == "run":
            operation = session.workspace.submit
        if session.workspace and (match := re.fullmatch(r"api/v1/graphs/([^/?]+)/revisions/([^/?]+)/paths", suffix)):
            command = "path"

            def operation(body):
                return session.workspace.graph(unquote(match[1]), unquote(match[2])).path(body)

        if operation is None:
            self._json(404, {"error": "BROWSER_NOT_FOUND"})
            return
        if self.headers.get_all("Origin") != [f"http://127.0.0.1:{self.server.server_port}"]:
            self._json(403, {"error": "BROWSER_ORIGIN_DENIED"})
            return
        length = self.headers.get_all("Content-Length")
        if (self.headers.get_all("Content-Type") != ["application/json"] or self.headers.get("Transfer-Encoding")
                or length is None or len(length) != 1 or not re.fullmatch(r"[0-9]{1,7}", length[0])):
            self._json(400, {"error": "INVALID_BROWSER_REQUEST"})
            return
        size = int(length[0])
        if size > (_MAX_BATCH_REQUEST if command in {"build", "run"} else _MAX_REQUEST):
            self._json(413, {"error": "BROWSER_REQUEST_TOO_LARGE"})
            return
        try:
            body = json.loads(self.rfile.read(size).decode(), object_pairs_hook=_unique_fields)
            if not isinstance(body, dict) or body.keys() - _COMMAND_FIELDS[command]:
                raise ValueError
        except (ValueError, OSError, RecursionError):
            self._json(400, {"error": "INVALID_BROWSER_REQUEST"})
            return
        if suffix.startswith("api/v1/") and (body.get("graphDocuments") or body.get("documents")):
            self._failure(RegistryError("WORKSPACE_DOCUMENT_ATTACHMENT_LEGACY_ONLY"))
            return
        legacy_operation = command in {"review", "build", "resolve"}
        if legacy_operation and not session.operation.acquire(blocking=False):
            self._json(409, {"error": "BROWSER_BUSY"})
            return
        try:
            result = operation(body)
        except RegistryError as error:
            self._failure(error)
        except OSError:
            self._json(500, {"error": "BROWSER_STORAGE_ERROR"})
        else:
            self._json(202 if command == "run" else 200, result)
        finally:
            if legacy_operation:
                session.operation.release()


class _Server(ThreadingHTTPServer):
    daemon_threads = False
    session: BrowserSession

    def __init__(self, address, handler, *, legacy_ui=False):
        self.prefix = f"/local/{token_urlsafe(24)}/"
        self.framework = not legacy_ui and (_WORKSPACE_ASSETS / "index.html").is_file()
        super().__init__(address, handler)


def serve(output, agent_port=None, *, checkout=None, graph_directory=None, graph_revision=None,
          resume=False, legacy_ui=False, read_go_graphs=()):
    session = open_session(output, agent_port, checkout=checkout, graph_directory=graph_directory,
                           graph_revision=graph_revision, resume=resume, read_go_graphs=read_go_graphs)
    try:
        with _Server(("127.0.0.1", 0), _Handler, legacy_ui=legacy_ui) as server:
            server.session = session
            address = f"http://127.0.0.1:{server.server_port}"
            print(json.dumps({"status": "listening", "url": address + server.prefix}), flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
    finally:
        # A draining HTTP handler can still reserve work. Keep the writer lease
        # until both the handlers and any resulting worker have finished.
        session.workspace.close()
    return {"status": "stopped"}
