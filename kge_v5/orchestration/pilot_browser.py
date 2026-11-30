"""Ephemeral browser access to one reviewed fabricated guided run."""

from hashlib import sha256
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import base64
import json
from os.path import normcase
from pathlib import Path
import re
import secrets
import socket
from threading import BoundedSemaphore, Lock
from time import monotonic

from kge_v5.graph.ontology import ModelError
from kge_v5.orchestration.lifecycle import pending_guided_jobs, unfinished_guided_attempt
from kge_v5.orchestration.pilot_status import _COUNTS, _REVISION, _STAGES, _history, _objective
from kge_v5.sources.registry import RegistryError, _digest, _valid_id


_FIXTURE_PIN = "c0bb782d8b075e07cd624063bbf63a06c8cfb419"
_ACT = {"action", "sessionId", "planDigest", "checkpoint", "job"}
_PENDING_STATES = {"PLAN_REVIEW", "RUNNING"}
_SHA = re.compile(r"[0-9a-f]{64}")
_PAIR_SECONDS = 120
_SESSION_SECONDS = 600
_COOKIE = "kge_pilot"


def _fixture_scope(session, digest):
    intake = session["intake"]
    ready = session.get("readiness") or {}
    sources = intake["sources"]
    jobs = ready.get("jobs", ())
    if (not _SHA.fullmatch(digest) or ready.get("planDigest") != digest or not ready.get("readyForGeneration")
            or ready.get("mode") != "deterministic" or ready.get("profile")
            or intake.get("mode") != "deterministic" or intake.get("profile") or intake.get("supervisedExchange")
            or intake.get("sourceMode", "EXPLICIT") != "EXPLICIT" or intake.get("operation") != "CREATE_OR_EXTEND"
            or len(sources) != 2 or len(jobs) != 2
            or any(row.get("kind") != "LOCAL_PATH" or row.get("commit") != _FIXTURE_PIN for row in sources)
            or len({normcase(str(Path(row["location"]).resolve())) for row in sources}) != 2
            or any(job["commit"] != _FIXTURE_PIN or not _valid_id(job["repositoryId"], "repo") for job in jobs)
            or len({job["repositoryId"] for job in jobs}) != 2
            or {row["repositoryId"] for row in sources} != {job["repositoryId"] for job in jobs}):
        raise RegistryError("PILOT_SCOPE_REQUIRED")


class PilotPairing:
    def __init__(self, clock):
        self.clock = clock
        self.deadline = clock() + _SESSION_SECONDS
        self.pair_until = clock() + _PAIR_SECONDS
        self.code = secrets.token_urlsafe(9)
        self.pair_attempts = 0
        self.cookie = None
        self.ticket = None
        self.busy = False
        self.lock = Lock()

    def pair(self, code):
        with self.lock:
            if (self.clock() >= min(self.deadline, self.pair_until) or self.cookie is not None
                    or self.pair_attempts >= 5):
                raise RegistryError("PAIR_UNAVAILABLE")
            if not secrets.compare_digest(code, self.code):
                self.pair_attempts += 1
                raise RegistryError("PAIR_DENIED")
            self._pair_check()
            if self.clock() >= min(self.deadline, self.pair_until):
                raise RegistryError("PAIR_UNAVAILABLE")
            self.cookie = secrets.token_urlsafe(32)
            self.code = None
            return self.cookie

    def authenticate(self, cookie):
        if (self.clock() >= self.deadline or self.cookie is None or cookie is None
                or not secrets.compare_digest(cookie, self.cookie)):
            raise RegistryError("SESSION_REQUIRED")


class PilotRun(PilotPairing):
    action_fields = _ACT

    def __init__(self, commands, reload_operator, session, digest, *, clock=monotonic):
        _fixture_scope(session, digest)
        if not self._pending_job(session) or commands._checked_guided_plan(session, commands.host.actor) != session["readiness"]:
            raise RegistryError("PLAN_STALE")
        super().__init__(clock)
        self.reload_operator = reload_operator
        self.session = session["id"]
        self.digest = digest
        self.spent_checkpoints = set()
        self.last_view = self._view(commands, session)

    @staticmethod
    def _pending_job(session):
        if session["state"] not in _PENDING_STATES:
            return None
        return next(iter(pending_guided_jobs(session).values()), None)

    def _current(self):
        commands = self.reload_operator()
        commands._allow("guide_ingestion", commands.enterprise)
        current = commands.guided.read(self.session, **commands.auth)
        return commands, current

    def _pair_check(self):
        _, current = self._current()
        _fixture_scope(current, self.digest)

    def page(self):
        return _PAGE, _CSP

    @staticmethod
    def valid_action(body):
        return (_valid_id(body["sessionId"], "session") and body["action"] == "advance"
                and _valid_id(body["job"], "repo") and _SHA.fullmatch(body["checkpoint"])
                and _SHA.fullmatch(body["planDigest"]))

    @staticmethod
    def _view(commands, current):
        progress = commands.guided.status(current)["progress"]
        _, head, publication = _history(commands.store, current.get("proposalId"), commands.auth)
        revision = head["revision"] if head and _REVISION.fullmatch(head["revision"]) else None
        stage = "PUBLISHED" if publication else current["state"]
        relation = ("Active" if publication is head else "Historical") if publication else None
        return {"stage": _STAGES.get(stage, "Unavailable"), "activeRevision": revision, "publication": relation,
                "counts": {key: progress[key] for key, _ in _COUNTS}, "action": None}

    def status(self):
        with self.lock:
            if self.clock() >= self.deadline:
                raise RegistryError("SESSION_REQUIRED")
            commands, current = self._current()
            try:
                _fixture_scope(current, self.digest)
            except RegistryError:
                self.ticket = None
                return {**self.last_view, "activeRevision": None, "publication": None,
                        "availability": "REVIEW_REQUIRED"}
            view = self.last_view = self._view(commands, current)
            if self.busy:
                return {**view, "availability": "BUSY"}
            if current["state"] not in _PENDING_STATES or view["publication"] is not None:
                self.ticket = None
                return {**view, "availability": "NO_ACTION"}
            try:
                ready = current["readiness"]
                if (ready["policyVersion"] != commands._guided_policy_version(commands.host.actor)
                        or commands._checked_guided_plan(current, commands.host.actor) != ready):
                    self.ticket = None
                    return {**view, "availability": "REVIEW_REQUIRED"}
            except (RegistryError, ModelError, OSError):
                self.ticket = None
                return {**view, "availability": "REVIEW_REQUIRED"}
            checkpoint = _digest(current)
            job = self._pending_job(current)
            if not job or checkpoint in self.spent_checkpoints:
                self.ticket = None
                return {**view, "availability": "NO_ACTION"}
            if unfinished_guided_attempt(current, job["repositoryId"]):
                self.ticket = None
                return {**view, "availability": "RECONCILE_REQUIRED"}
            objective = _objective(current["intake"], commands.runtime.protected_values)
            if objective is None:
                self.ticket = None
                return {**view, "availability": "REVIEW_REQUIRED"}
            action = {"action": "advance", "sessionId": self.session, "planDigest": self.digest,
                      "checkpoint": checkpoint, "job": job["repositoryId"]}
            if self.ticket is None or self.ticket[0] != action:
                self.ticket = (action, secrets.token_urlsafe(24))
            reviewed = {"objective": objective, "sourcePin": job["commit"]}
            return {**view, "availability": "READY", "reviewed": reviewed,
                    "action": {"request": action, "nonce": self.ticket[1]}}

    def advance(self, action, nonce):
        with self.lock:
            if self.clock() >= self.deadline:
                raise RegistryError("SESSION_REQUIRED")
            if self.busy:
                raise RegistryError("BUSY")
            if (self.ticket is None or action != self.ticket[0] or nonce is None
                    or not secrets.compare_digest(nonce, self.ticket[1])):
                raise RegistryError("ACTION_STALE")
            self.ticket = None
            self.busy = True
            self.spent_checkpoints.add(action["checkpoint"])
        try:
            commands, current = self._current()
            _fixture_scope(current, self.digest)
            if current["state"] not in _PENDING_STATES or _digest(current) != action["checkpoint"]:
                raise RegistryError("ACTION_STALE")
            version = commands._guided_policy_version(commands.host.actor)
            if current["readiness"]["policyVersion"] != version:
                raise RegistryError("ACCESS_DENIED")
            commands.guided.run(current, self.digest, commands.runtime, **commands.auth,
                                policy_version=version,
                                repository=action["job"], expected_checkpoint=action["checkpoint"],
                                dispatch_deadline=self.deadline)
        finally:
            with self.lock:
                self.busy = False


class PilotServer(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = False
    timeout = 0.25

    def __init__(self, pilot):
        super().__init__(("127.0.0.1", 0), PilotHandler)
        self.pilot = pilot
        self.host = f"127.0.0.1:{self.server_port}"
        self.origin = "http://" + self.host
        self.prefix = "/pilot/" + secrets.token_urlsafe(12)
        self.slots = BoundedSemaphore(8)
        self.sockets = set()
        self.connections = 0
        self.lock = Lock()

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        request.settimeout(4)
        with self.lock:
            self.connections += 1
            self.sockets.add(request)
        try:
            super().process_request(request, client_address)
        except Exception:
            self._release(request)
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._release(request)

    def _release(self, request):
        with self.lock:
            self.sockets.discard(request)
        self.slots.release()

    def close_clients(self):
        with self.lock:
            for client in self.sockets:
                try:
                    client.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    def handle_error(self, request, client_address):
        # Neither request data nor worker diagnostics belong in launcher output.
        pass


_ERRORS = {
    "WRONG_HOST": 403, "WRONG_ORIGIN": 403, "SESSION_REQUIRED": 401, "ACCESS_DENIED": 403,
    "AUTHENTICATION_REQUIRED": 403, "PAIR_UNAVAILABLE": 403, "PAIR_DENIED": 403, "INVALID_REQUEST": 400,
    "REQUEST_TOO_LARGE": 413, "NOT_FOUND": 404, "METHOD_NOT_ALLOWED": 405, "ACTION_STALE": 409,
    "SESSION_STALE": 409, "PLAN_STALE": 409, "BUSY": 409, "PILOT_SCOPE_REQUIRED": 409,
    "RECONCILE_REQUIRED": 409, "JOB_FAILED": 409, "OUTCOME_UNKNOWN": 503,
    "STALE_BASE": 409, "APPROVAL_REQUIRED": 409, "APPROVAL_MISMATCH": 409,
    "PLAN_MISMATCH": 409, "INVALID_TRANSITION": 409, "PROPOSAL_REJECTED": 409,
    "SELF_APPROVAL": 403, "GUIDED_HTTP_SCOPE_MISMATCH": 409, "STORE_BUSY": 409,
    "INTAKE_REVIEW_REQUIRED": 409, "OBJECTIVE_OUT_OF_SCOPE": 409, "SCOPE_UNAVAILABLE": 409,
}


def _unique_pairs(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError
    return row


class PilotHandler(BaseHTTPRequestHandler):
    server_version = "KGE-Pilot"
    sys_version = ""

    def log_message(self, format, *args):
        pass

    def send_error(self, code, message=None, explain=None):
        if code == 501:
            self._error("METHOD_NOT_ALLOWED")
        else:
            self._error("INVALID_REQUEST")

    def _respond(self, status, data, *, content_type="application/json; charset=utf-8", cookie=None, csp=None):
        payload = data if isinstance(data, bytes) else json.dumps(data, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", csp or "default-src 'none'; frame-ancestors 'none'")
        if cookie:
            lifetime = max(0, int(self.server.pilot.deadline - self.server.pilot.clock()))
            self.send_header("Set-Cookie", f"{_COOKIE}={cookie}; Path={self.server.prefix}; "
                             f"HttpOnly; SameSite=Strict; Max-Age={lifetime}")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(payload)

    def _error(self, code):
        code = code if code in _ERRORS else "OUTCOME_UNKNOWN"
        self._respond(_ERRORS[code], {"error": code})

    def _body(self):
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,8}", lengths[0]) or self.headers.get("Transfer-Encoding"):
            raise RegistryError("INVALID_REQUEST")
        length = int(lengths[0])
        if length > 2048:
            raise RegistryError("REQUEST_TOO_LARGE")
        if not length or self.headers.get_all("Content-Type") != ["application/json"]:
            raise RegistryError("INVALID_REQUEST")
        try:
            data = self.rfile.read(length)
            if len(data) != length:
                raise ValueError
            row = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_pairs)
        except (TimeoutError, ValueError, RecursionError):
            raise RegistryError("INVALID_REQUEST") from None
        if not isinstance(row, dict) or not all(isinstance(value, str) and value.isascii() for value in row.values()):
            raise RegistryError("INVALID_REQUEST")
        return row

    def _cookie(self):
        cookies = self.headers.get_all("Cookie", [])
        if len(cookies) != 1:
            return None
        try:
            cookie = SimpleCookie(cookies[0]).get(_COOKIE)
        except CookieError:
            return None
        return cookie.value if cookie and cookie.value.isascii() else None

    def do_GET(self):
        self._dispatch()

    def do_POST(self):
        self._dispatch()

    def _dispatch(self):
        try:
            self._request()
        except RegistryError as error:
            self._error(error.code)
        except (ModelError, OSError, ValueError, KeyError, TypeError):
            self._error("OUTCOME_UNKNOWN")

    def _request(self):
        server = self.server
        pilot = server.pilot
        if self.headers.get_all("Host", []) != [server.host]:
            raise RegistryError("WRONG_HOST")
        origins = self.headers.get_all("Origin", [])
        fetch_site = self.headers.get_all("Sec-Fetch-Site", [])
        navigation = self.command == "GET" and self.path == server.prefix
        if (origins not in ([], [server.origin]) or self.command == "POST" and origins != [server.origin]
                or fetch_site not in ([], ["same-origin"]) and not (navigation and fetch_site == ["none"])):
            raise RegistryError("WRONG_ORIGIN")
        if pilot.clock() >= pilot.deadline:
            raise RegistryError("SESSION_REQUIRED")
        routes = {"": "GET", "/status": "GET", "/pair": "POST", "/advance": "POST"}
        if getattr(pilot, "intake_enabled", False):
            routes.update({"/review-scope": "POST", "/create-run": "POST"})
        route = self.path.removeprefix(server.prefix)
        if route == self.path or route not in routes:
            raise RegistryError("NOT_FOUND")
        if self.command != routes[route]:
            raise RegistryError("METHOD_NOT_ALLOWED")
        if self.command == "GET" and (self.headers.get("Content-Length") or self.headers.get("Transfer-Encoding")):
            raise RegistryError("INVALID_REQUEST")
        if not route:
            page, csp = pilot.page()
            self._respond(200, page, content_type="text/html; charset=utf-8", csp=csp)
        elif route == "/pair":
            body = self._body()
            if body.keys() != {"code"} or not re.fullmatch(r"[A-Za-z0-9_-]{12}", body["code"]):
                raise RegistryError("INVALID_REQUEST")
            self._respond(200, {"paired": True}, cookie=pilot.pair(body["code"]))
        else:
            pilot.authenticate(self._cookie())
            if route == "/status":
                self._respond(200, pilot.status())
                return
            body = self._body()
            nonces = self.headers.get_all("X-KGE-Action", [])
            if len(nonces) != 1 or not re.fullmatch(r"[A-Za-z0-9_-]{32}", nonces[0]):
                raise RegistryError("INVALID_REQUEST")
            if route == "/review-scope":
                self._respond(200, pilot.review_intake(body, nonces[0]))
                return
            if (body.keys() != pilot.action_fields or not pilot.valid_action(body)
                    or (route == "/create-run") != (body["action"] == "create-run")):
                raise RegistryError("INVALID_REQUEST")
            pilot.advance(body, nonces[0])
            self._respond(200, {"created": True} if route == "/create-run" else {"advanced": True})


def serve_pilot(commands, reload_operator, session, digest):
    return serve(PilotRun(commands, reload_operator, session, digest))


def serve(pilot):
    with PilotServer(pilot) as server:
        print(json.dumps({"url": server.origin + server.prefix, "pairCode": pilot.code, "pairSeconds": _PAIR_SECONDS}),
              flush=True)
        try:
            while pilot.clock() < pilot.deadline and server.connections < 120:
                server.handle_request()
        except KeyboardInterrupt:
            pass
        finally:
            server.close_clients()
    return {"status": "Closed"}


_SCRIPT = r"""
const byId = id => document.getElementById(id);
const form = byId("pair");
const run = byId("advance");
const refresh = byId("refresh");
const notice = byId("notice");
const heading = byId("run-heading");
let pending = null;
const descriptions = {
  READY: "Confirm the displayed repository, source pin and reviewed plan before advancing one job.",
  BUSY: "A job is running. Refresh the status to check its outcome.",
  NO_ACTION: "No browser job is available. Check the run in the CLI.",
  RECONCILE_REQUIRED: "Job outcome unconfirmed. Check the unfinished attempt with guide status in the CLI before continuing.",
  REVIEW_REQUIRED: "The plan needs a CLI check before work can continue."
};
const actionDenials = {
  ACTION_STALE: "The displayed job is no longer current.",
  SESSION_STALE: "The displayed job is no longer current.",
  PLAN_STALE: "The reviewed plan is stale.",
  RECONCILE_REQUIRED: "The unfinished job attempt needs CLI reconciliation.",
  PILOT_SCOPE_REQUIRED: "The reviewed scope is unavailable.",
  BUSY: "Another job is running.",
  SESSION_REQUIRED: "The paired browser session has expired.",
  ACCESS_DENIED: "The operator lacks permission for this action.",
  AUTHENTICATION_REQUIRED: "The operator credential is unavailable.",
  INVALID_REQUEST: "The launcher rejected the job request.",
  REQUEST_TOO_LARGE: "The launcher rejected the job request.",
  METHOD_NOT_ALLOWED: "The launcher rejected the job request.",
  WRONG_HOST: "The launcher rejected the browser origin.",
  WRONG_ORIGIN: "The launcher rejected the browser origin.",
  NOT_FOUND: "The browser action is unavailable."
};
class TypedDenial extends Error {}
async function request(route, body, nonce) {
  const response = await fetch(location.pathname + "/" + route, body ? {
    method: "POST", headers: {"Content-Type": "application/json", ...(nonce ? {"X-KGE-Action": nonce} : {})},
    body: JSON.stringify(body)
  } : {});
  const data = await response.json();
  if (!data || typeof data !== "object" || Array.isArray(data)) throw new Error("Unreadable response");
  if (!response.ok) {
    if (Object.keys(data).length === 1 && typeof data.error === "string") throw new TypedDenial(data.error);
    throw new Error("Unreadable response");
  }
  return data;
}
function holdAction() {
  pending = null;
  run.disabled = true;
}
async function load() {
  holdAction();
  refresh.disabled = true;
  try {
    const status = await request("status");
    const counts = ["requested", "completedJobs", "deferredJobs", "failedJobs"];
    if (typeof status.stage !== "string" || !Object.hasOwn(descriptions, status.availability)
        || !counts.every(name => Number.isInteger(status.counts?.[name]) && status.counts[name] >= 0)) {
      throw new Error("Unreadable status");
    }
    const next = status.action;
    const details = status.reviewed;
    if (status.availability === "READY") {
      if (!next || next.request?.action !== "advance" || typeof next.request.job !== "string"
          || typeof details?.objective !== "string" || !details.objective
          || !/^[0-9a-f]{40}$/.test(details.sourcePin) || !/^[0-9a-f]{64}$/.test(next.request.planDigest)
          || !/^[0-9a-f]{64}$/.test(next.request.checkpoint) || !/^[A-Za-z0-9_-]{32}$/.test(next.nonce)) {
        throw new Error("Unreadable reviewed action");
      }
      pending = next;
    }
    form.hidden = true;
    byId("status").hidden = false;
    byId("stage").textContent = status.stage;
    byId("revision").textContent = status.activeRevision || "Unavailable";
    byId("publication").textContent = status.publication || "Unconfirmed";
    for (const name of counts) byId(name).textContent = status.counts[name];
    byId("reviewed").hidden = !pending;
    byId("job").textContent = pending ? pending.request.job : "";
    byId("objective").textContent = pending ? details.objective : "";
    byId("pin").textContent = pending ? details.sourcePin : "";
    byId("plan").textContent = pending ? pending.request.planDigest : "";
    run.hidden = !pending;
    run.disabled = !pending;
    const staged = status.stage === "Staged for approval";
    byId("cli-next").hidden = !staged;
    notice.textContent = staged
      ? "Candidate staged. Independent CLI review is the next step."
      : descriptions[status.availability];
    heading.focus();
  } finally {
    refresh.disabled = false;
  }
}
function unavailable(error, acknowledged = false) {
  if (!form.hidden && error instanceof TypedDenial && error.message === "SESSION_REQUIRED") {
    notice.textContent = "Pair with the code shown in the launcher.";
    return;
  }
  if (!form.hidden) {
    notice.textContent = "Pairing is unavailable. Check the launcher code and try again.";
    return;
  }
  notice.textContent = (acknowledged ? "Job acknowledged. " : "") +
    "Current status unavailable. Last confirmed: " + byId("stage").textContent + ". Refresh status.";
  heading.focus();
}
form.addEventListener("submit", async event => {
  event.preventDefault();
  const field = byId("code");
  const code = field.value.trim();
  field.value = "";
  try {
    await request("pair", {code});
    await load();
  } catch (error) { unavailable(error); }
});
run.addEventListener("click", async () => {
  if (!pending) return;
  const next = pending;
  holdAction();
  refresh.disabled = true;
  notice.textContent = "Starting " + next.request.job + ". Waiting for the persisted result.";
  heading.focus();
  try {
    const result = await request("advance", next.request, next.nonce);
    if (result.advanced !== true || Object.keys(result).length !== 1) throw new Error("Unreadable action response");
  } catch (error) {
    const denial = error instanceof TypedDenial && Object.hasOwn(actionDenials, error.message);
    notice.textContent = (denial ? actionDenials[error.message] : "Job outcome unconfirmed.") +
      " Last confirmed: " + byId("stage").textContent + ". Refresh status.";
    run.hidden = true;
    refresh.disabled = false;
    heading.focus();
    return;
  }
  try { await load(); } catch (error) { unavailable(error, true); }
});
refresh.addEventListener("click", () => load().catch(unavailable));
load().catch(unavailable);
"""
_HASH = base64.b64encode(sha256(_SCRIPT.encode("utf-8")).digest()).decode("ascii")
_CSP = ("default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; "
        f"style-src 'unsafe-inline'; script-src 'sha256-{_HASH}'; connect-src 'self'")
_PAGE = ("""<!doctype html>
<html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Local fixture pilot</title>
<style>
:root { font:1rem/1.5 "Segoe UI",sans-serif; color:#182b3a; background:#eff4f7; color-scheme:light; }
body { margin:0; } main, header div { width:min(54rem,100% - 2rem); margin:auto; }
header { background:#142c43; color:white; border-bottom:5px solid #53aa95; padding:1.5rem 0; }
h1,h2,p { margin:.35rem 0 .65rem; } h2 { font-size:1.15rem; } main { padding:1.2rem 0; }
section,form { padding:1rem; border:1px solid #b9ccd5; background:white; margin-bottom:1rem; }
.summary { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:1rem; }
dl { display:flex; flex-wrap:wrap; gap:1rem; margin:.7rem 0; } dd { margin:0; font-weight:650; }
code { overflow-wrap:anywhere; } label { display:block; margin-bottom:.35rem; }
button,input { font:inherit; padding:.35rem .7rem; } button { cursor:pointer; }
button:focus-visible,input:focus-visible,#run-heading:focus { outline:3px solid #146a5c; outline-offset:2px; }
.primary { background:#106c5e; color:white; border:1px solid #106c5e; }
.primary:disabled { color:#254257; background:#e0eaf0; border-color:#b9ccd5; cursor:default; }
[hidden] { display:none !important; }
@media (max-width:38rem) { .summary { grid-template-columns:1fr; } }
</style>
<header><div><h1>Local fixture pilot</h1></div></header>
<main>
<p id="notice" role="status" aria-atomic="true">Checking the local session.</p>
<form id="pair" autocomplete="off">
  <label for="code">Pairing code from the CLI</label>
  <input id="code" type="password" maxlength="12" required autocomplete="off">
  <button class="primary" type="submit">Pair browser</button>
</form>
<div id="status" hidden>
  <div class="summary">
    <section><h2 id="run-heading" tabindex="-1">Last confirmed run stage</h2><p id="stage"></p><p id="publication"></p></section>
    <section><h2>Workspace active revision</h2><p><code id="revision"></code></p></section>
  </div>
  <dl aria-label="Job counts">
    <div><dt>Requested</dt><dd id="requested"></dd></div>
    <div><dt>Completed</dt><dd id="completedJobs"></dd></div>
    <div><dt>Deferred</dt><dd id="deferredJobs"></dd></div>
    <div><dt>Failed</dt><dd id="failedJobs"></dd></div>
  </dl>
  <section>
    <div id="reviewed" hidden><h2>Review one job</h2><p id="objective"></p>
      <dl><div><dt>Repository</dt><dd><code id="job"></code></dd></div>
        <div><dt>Source pin</dt><dd><code id="pin"></code></dd></div>
        <div><dt>Reviewed plan</dt><dd><code id="plan"></code></dd></div></dl>
    </div>
    <p id="cli-next" hidden>Get the proposal ID with <code>guide status</code> for this session.
      Run <code>knowledge review &lt;proposal&gt;</code> in the CLI, then hand the proposal to the separate reviewer.</p>
    <button class="primary" id="advance" type="button" hidden disabled>Advance this job</button>
    <button id="refresh" type="button">Refresh status</button>
  </section>
</div>
</main>
<script>""" + _SCRIPT + "</script>\n</html>\n").encode("utf-8")
