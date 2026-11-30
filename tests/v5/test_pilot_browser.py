"""Isolated HTTP and browser controls for the fabricated guided pilot."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
from http.client import HTTPConnection
import json
import os
from pathlib import Path
from queue import Queue
import re
import subprocess
import sys
from threading import Event, Thread
import unittest
from unittest.mock import patch

from kge_v5.__main__ import Commands
from kge_v5.cli_host import LocalHost, read_json
from kge_v5.orchestration.lifecycle import GuidedSessions
from kge_v5.orchestration.pilot_browser import PilotRun, PilotServer
from kge_v5.sources.registry import RegistryError, _digest
import test_cli
from test_end_to_end import _fixture_git


class PilotBrowserTests(unittest.TestCase):
    cli = test_cli.CliTests.cli
    write = staticmethod(test_cli.CliTests.write)
    approve_source = test_cli.CliTests.approve_source
    publish = test_cli.CliTests.publish

    def setUp(self):
        test_cli.CliTests.setUp(self)
        self.native_transport_trap = True
        self.repos = ("repo:eligibility", "repo:eligibility-batch")
        sources = []
        for index, repository in enumerate(self.repos):
            checkout = self.root / f"checkout-{index}"
            pin = _fixture_git(checkout, "provider")
            self.assertEqual(pin, "c0bb782d8b075e07cd624063bbf63a06c8cfb419")
            sources.append({"repositoryId": repository, "commit": pin, "location": str(checkout)})
        self.digest = hashlib.sha256((Path(sources[0]["location"])
                                     / "src/main/java/demo/EligibilityController.java").read_bytes()).hexdigest()

        def start(selected):
            manifest = self.root / "intake.json"
            self.write(manifest, {"mode": "deterministic", "sources": selected,
                                  "objective": "Find the cited POST /eligibility operation.",
                                  "knowledgeRequirements": [{"repositoryId": self.repos[0], "category": "api"}]})
            return self.cli("operator", "guide", "start", "--manifest", manifest, "--non-interactive")["id"]

        self.session = start(sources)
        registry = self.cli("operator", "guide", "registry", self.session)
        self.cli("reviewer", "registry", "approve", registry["id"], registry["digest"])
        approvals = []
        for row in sources:
            self.cli("operator", "scope", "bind", row["repositoryId"], row["location"])
            approvals.append(self.approve_source(row["repositoryId"], row["commit"]))
        prior = start(sources[:1])
        prior_plan = self.cli("operator", "guide", "preflight", prior, approvals[0])
        staged = self.cli("operator", "guide", "run", prior, prior_plan["planDigest"])
        self.prior_revision = self.publish(staged["proposalId"])["revision"]
        self.plan = self.cli("operator", "guide", "preflight", self.session, *approvals)["planDigest"]

    @contextmanager
    def local_server(self, *, clock=None):
        def reload_operator():
            return Commands(LocalHost(read_json(self.host), self.workspace))

        with (patch.dict(os.environ, KGE_ACCESS_TOKEN=self.tokens["operator"]),
              patch("kge_v5.cli_host._transport", side_effect=AssertionError("provider reached")),
              patch("kge_v5.providers.model_ollama.OllamaProvider._request",
                    side_effect=AssertionError("provider reached"))):
            commands = reload_operator()
            current = commands.guided.read(self.session, **commands.auth)
            options = {"clock": clock} if clock else {}
            pilot = PilotRun(commands, reload_operator, current, self.plan, **options)
            with PilotServer(pilot) as server:
                thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
                thread.start()
                try:
                    yield server
                finally:
                    server.shutdown()
                    server.close_clients()
                    thread.join(timeout=5)
                    self.assertFalse(thread.is_alive())

    def wire(self, server, path, *, method="GET", body=None, headers=None):
        supplied = {"Host": server.host, **(headers or {})}
        if body is not None:
            supplied.setdefault("Content-Type", "application/json")
            if isinstance(body, dict):
                body = json.dumps(body)
        connection = HTTPConnection("127.0.0.1", server.server_port, timeout=25)
        try:
            connection.request(method, server.prefix + path, body, supplied)
            response = connection.getresponse()
            data = response.read().decode()
            for token in self.tokens.values():
                self.assertNotIn(token, data)
            return response.status, dict(response.getheaders()), (
                json.loads(data) if data and response.getheader("Content-Type", "").startswith("application/json")
                else data)
        finally:
            connection.close()

    def paired(self, server):
        code = server.pilot.code
        status, headers, body = self.wire(server, "/pair", method="POST", body={"code": code},
                                          headers={"Origin": server.origin})
        self.assertEqual((status, body), (200, {"paired": True}))
        cookie = headers["Set-Cookie"]
        for attribute in ("HttpOnly", "SameSite=Strict", "Max-Age="):
            self.assertIn(attribute, cookie)
        self.assertNotIn(code, cookie)
        return {"Cookie": cookie.split(";", 1)[0], "Origin": server.origin}

    def test_http_admission_revocation_and_expiry(self):
        self.cli("operator", "guide", "serve-pilot", self.session, "a" * 64, error="PILOT_SCOPE_REQUIRED")
        self.cli("reader", "guide", "serve-pilot", self.session, self.plan, error="ACCESS_DENIED")
        tick = [0.0]
        with self.local_server(clock=lambda: tick[0]) as server:
            page = self.wire(server, "")[2]
            self.assertNotIn(server.pilot.code, page)
            self.assertNotIn(str(self.root), page)
            self.assertEqual(self.wire(server, "/status")[2], {"error": "SESSION_REQUIRED"})
            self.assertEqual(self.wire(server, "", headers={"Host": "localhost"})[2], {"error": "WRONG_HOST"})
            self.assertEqual(self.wire(server, "/status", headers={"Origin": "http://127.0.0.1:1"})[2],
                             {"error": "WRONG_ORIGIN"})
            self.assertEqual(self.wire(server, "/pair", method="POST", body={"code": server.pilot.code})[2],
                             {"error": "WRONG_ORIGIN"})
            self.assertEqual(self.wire(server, "/pair", method="HEAD")[0], 405)
            self.assertEqual(self.wire(server, "/publish", method="POST", headers={"Origin": server.origin})[0], 404)
            self.assertEqual(self.wire(server, "/pair", method="POST", body="x" * 2049,
                                       headers={"Origin": server.origin})[0], 413)
            self.assertEqual(self.wire(server, "/pair", method="POST", body='{"code":"x","code":"y"}',
                                       headers={"Origin": server.origin})[0], 400)
            code = server.pilot.code
            auth = self.paired(server)
            self.assertEqual(self.wire(server, "/pair", method="POST", body={"code": code}, headers=auth)[2],
                             {"error": "PAIR_UNAVAILABLE"})
            self.assertEqual(self.wire(server, "/status", headers={**auth, "Sec-Fetch-Site": "cross-site"})[0], 403)
            status = self.wire(server, "/status", headers=auth)[2]
            self.assertEqual(status["activeRevision"], self.prior_revision)
            self.assertEqual(status["counts"]["completedJobs"], 0)
            self.assertEqual(status["reviewed"], {"objective": "Find the cited POST /eligibility operation.",
                                                "sourcePin": "c0bb782d8b075e07cd624063bbf63a06c8cfb419"})
            with patch("kge_v5.orchestration.pilot_browser._objective", return_value=None):
                withheld = self.wire(server, "/status", headers=auth)[2]
            self.assertEqual((withheld["availability"], withheld["action"]), ("REVIEW_REQUIRED", None))
            self.assertNotIn("reviewed", withheld)
            status = self.wire(server, "/status", headers=auth)[2]
            action = status["action"]["request"]
            headers = {**auth, "X-KGE-Action": status["action"]["nonce"]}
            self.assertEqual(self.wire(server, "/advance", method="POST", body={**action, "path": "untrusted"},
                                       headers=headers)[0], 400)
            self.assertEqual(self.wire(server, "/advance", method="POST", body=action, headers=auth)[0], 400)
            self.assertEqual(self.wire(server, "/advance", method="POST", body={**action, "job": self.repos[1]},
                                       headers=headers)[2], {"error": "ACTION_STALE"})
            self.assertNotIn(str(self.root), json.dumps(status))
            host = read_json(self.host)
            grants = host["principals"]["operator"]["grants"]
            grants["stage_change"] = False
            self.write(self.host, host)
            self.assertEqual(self.wire(server, "/advance", method="POST", body=action, headers=headers)[2],
                             {"error": "ACCESS_DENIED"})
            revoked = self.wire(server, "/status", headers=auth)[2]
            self.assertIsNone(revoked["action"])
            self.assertNotIn("reviewed", revoked)
            self.assertEqual(self.cli("operator", "guide", "status", self.session)["progress"]["completedJobs"], 0)
            grants["stage_change"] = True
            self.write(self.host, host)
            tick[0] = 601
            self.assertEqual(self.wire(server, "/status", headers=auth)[0], 401)

        tick[0] = 0
        with self.local_server(clock=lambda: tick[0]) as server:
            tick[0] = 121
            self.assertEqual(self.wire(server, "/pair", method="POST", body={"code": server.pilot.code},
                                       headers={"Origin": server.origin})[2], {"error": "PAIR_UNAVAILABLE"})
        self.assertEqual(self.cli("operator", "history")[0]["revision"], self.prior_revision)

    def test_unresolved_persisted_attempt_requires_cli_reconciliation_across_launchers(self):
        actual = GuidedSessions.update

        def lose_outcome(guided, current, **updates):
            saved = actual(guided, current, **updates)
            if updates.get("state") == "RUNNING":
                raise OSError("fabricated interruption after durable update")
            return saved

        with self.local_server() as server:
            auth = self.paired(server)
            offered = self.wire(server, "/status", headers=auth)[2]["action"]
            request = offered["request"]
            headers = {**auth, "X-KGE-Action": offered["nonce"]}
            with patch.object(GuidedSessions, "update", lose_outcome):
                outcome = self.wire(server, "/advance", method="POST", body=request, headers=headers)
            self.assertEqual((outcome[0], outcome[2]), (503, {"error": "OUTCOME_UNKNOWN"}))
            commands, recorded = server.pilot._current()
            self.assertEqual((recorded["state"], recorded["attempts"], recorded.get("completed", {})),
                             ("RUNNING", {request["job"]: 1}, {}))
            refreshed = self.wire(server, "/status", headers=auth)[2]
            self.assertEqual((refreshed["availability"], refreshed["action"], refreshed["counts"]["completedJobs"]),
                             ("RECONCILE_REQUIRED", None, 0))
            self.assertNotIn("reviewed", refreshed)
            self.assertEqual(self.wire(server, "/advance", method="POST", body=request, headers=headers)[2],
                             {"error": "ACTION_STALE"})
            self.assertEqual(server.pilot._current()[1], recorded)
        with self.local_server() as restarted:
            self.assertEqual(self.wire(restarted, "/status", headers={"Cookie": auth["Cookie"]})[0], 401)
            auth = self.paired(restarted)
            repaired_view = self.wire(restarted, "/status", headers=auth)[2]
            self.assertEqual((repaired_view["availability"], repaired_view["action"], repaired_view["activeRevision"]),
                             ("RECONCILE_REQUIRED", None, self.prior_revision))
            commands, current = restarted.pilot._current()
            self.assertEqual(current, recorded)
            with self.assertRaisesRegex(RegistryError, "RECONCILE_REQUIRED"):
                commands.guided.run(current, self.plan, commands.runtime, **commands.auth,
                                    policy_version=commands._guided_policy_version(commands.host.actor),
                                    repository=request["job"], expected_checkpoint=_digest(current))
            self.assertEqual(restarted.pilot._current()[1], recorded)
            recovery = self.cli("operator", "guide", "run", self.session, self.plan, "--repository", request["job"])
            self.assertEqual(recovery["progress"]["completedJobs"], 1)
            next_view = self.wire(restarted, "/status", headers=auth)[2]
            self.assertEqual(next_view["counts"]["completedJobs"], 1)
            self.assertNotEqual(next_view["action"]["request"]["job"], request["job"])
            self.assertEqual(next_view["activeRevision"], self.prior_revision)

    def test_duplicate_busy_reload_and_locked_cli_interleave(self):
        with self.local_server() as server:
            auth = self.paired(server)
            offered = self.wire(server, "/status", headers=auth)[2]["action"]
            action, headers = offered["request"], {**auth, "X-KGE-Action": offered["nonce"]}
            entered, release = Event(), Event()
            actual = GuidedSessions.run

            def pause_then_interleave(guided, *args, **kwargs):
                entered.set()
                if not release.wait(timeout=20):
                    raise AssertionError("interleave release timed out")
                first = self.cli("operator", "guide", "run", self.session, self.plan)
                self.assertEqual(first["progress"]["completedJobs"], 1)
                return actual(guided, *args, **kwargs)

            with patch.object(GuidedSessions, "run", pause_then_interleave), ThreadPoolExecutor(1) as pool:
                first = pool.submit(self.wire, server, "/advance", method="POST", body=action, headers=headers)
                try:
                    self.assertTrue(entered.wait(timeout=6))
                    self.assertEqual(self.wire(server, "/advance", method="POST", body=action, headers=headers)[2],
                                     {"error": "BUSY"})
                    busy = self.wire(server, "/status", headers=auth)[2]
                    self.assertEqual((busy["availability"], busy["action"]), ("BUSY", None))
                    self.assertEqual(busy["counts"]["completedJobs"], 0)
                finally:
                    release.set()
                self.assertEqual(first.result(timeout=20)[2], {"error": "SESSION_STALE"})
            self.assertEqual(self.wire(server, "/advance", method="POST", body=action, headers=headers)[2],
                             {"error": "ACTION_STALE"})
            updated = self.wire(server, "/status", headers=auth)[2]
            self.assertEqual(updated["counts"]["completedJobs"], 1)
            self.assertNotEqual(updated["action"]["request"]["job"], action["job"])
            next_action = updated["action"]
            with patch("kge_v5.orchestration.lifecycle.monotonic", return_value=server.pilot.deadline + 1):
                expired = self.wire(server, "/advance", method="POST", body=next_action["request"],
                                    headers={**auth, "X-KGE-Action": next_action["nonce"]})
            self.assertEqual(expired[2], {"error": "SESSION_REQUIRED"})
            after = self.wire(server, "/status", headers=auth)[2]
            self.assertEqual((after["counts"]["completedJobs"], after["action"]), (1, None))
            self.assertEqual(self.cli("operator", "history")[0]["revision"], self.prior_revision)

    def test_stale_plan_is_withheld_without_a_new_browser_job(self):
        with self.local_server() as server:
            auth = self.paired(server)
            offered = self.wire(server, "/status", headers=auth)[2]["action"]
            changed = self.root / "checkout-0" / "src/main/java/demo/EligibilityController.java"
            original = changed.read_bytes()
            try:
                changed.write_bytes(original + b"\n")
                status = self.wire(server, "/status", headers=auth)[2]
                self.assertEqual((status["availability"], status["action"]), ("REVIEW_REQUIRED", None))
                self.assertEqual(self.wire(server, "/advance", method="POST", body=offered["request"],
                                           headers={**auth, "X-KGE-Action": offered["nonce"]})[2],
                                 {"error": "ACTION_STALE"})
                replacement = self.cli("operator", "guide", "preflight", self.session)
                self.assertFalse(replacement["readyForGeneration"])
                bound = self.wire(server, "/status", headers=auth)[2]
                self.assertEqual((bound["stage"], bound["availability"], bound["activeRevision"], bound["action"]),
                                 (status["stage"], "REVIEW_REQUIRED", None, None))
            finally:
                changed.write_bytes(original)
            self.assertEqual(self.cli("operator", "history")[0]["revision"], self.prior_revision)
            self.assertEqual(self.cli("operator", "guide", "status", self.session)["progress"]["completedJobs"], 0)

    def test_launcher_with_real_browser_and_separate_cli_publication(self):
        if not (browser := os.environ.get("KGE_PILOT_BROWSER")):
            self.skipTest("KGE_PILOT_BROWSER is required for actual browser input")
        entry = """from unittest.mock import patch
from kge_v5.__main__ import main
message = AssertionError("provider reached")
with (patch("kge_v5.orchestration.pilot_browser._SESSION_SECONDS", 40),
      patch("kge_v5.cli_host._transport", side_effect=message),
      patch("kge_v5.providers.model_ollama.OllamaProvider._request", side_effect=message),
      patch("kge_v5.sources.evidence.SnapshotReader.for_model", side_effect=message)):
    raise SystemExit(main())
"""
        args = [sys.executable, "-B", "-c", entry, "--workspace", str(self.workspace), "--host-config", str(self.host),
                "--json", "guide", "serve-pilot", self.session, self.plan]
        process = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                   env={**os.environ, "KGE_ACCESS_TOKEN": self.tokens["operator"]})
        with process:
            try:
                ready = Queue(1)
                thread = Thread(target=lambda: ready.put(process.stdout.readline()), daemon=True)
                thread.start()
                launch = json.loads(ready.get(timeout=20))
                self.assertRegex(launch["url"], r"^http://127\.0\.0\.1:[0-9]+/pilot/[A-Za-z0-9_-]{16}$")
                self.assertNotIn(launch["pairCode"], launch["url"])
                test = Path(__file__).with_name("fixture_browser_smoke.cjs")
                env = {name: value for name, value in os.environ.items() if name != "KGE_ACCESS_TOKEN"}
                replay = subprocess.run(["node", str(test), browser, str(self.root), self.prior_revision],
                                        input=json.dumps({**launch, "planDigest": self.plan}), env=env,
                                        capture_output=True, encoding="utf-8",
                                        timeout=38)
                self.assertEqual(replay.returncode, 0, replay.stderr)
                self.assertNotIn(launch["pairCode"], replay.stdout)
                print(replay.stdout.strip())
                staged = self.cli("operator", "guide", "status", self.session)
                self.assertEqual(staged["progress"]["completedJobs"], 2)
                self.assertEqual(staged["state"], "AWAITING_APPROVAL")
                self.assertEqual(self.cli("operator", "history")[0]["revision"], self.prior_revision)
                output, errors = process.communicate(timeout=45)
                self.assertEqual(process.returncode, 0, errors)
                self.assertEqual(json.loads(output), {"status": "Closed"})
                self.assertNotIn(launch["pairCode"], output + errors)
                port = int(launch["url"].split(":")[2].split("/")[0])
                with self.assertRaises(OSError):
                    HTTPConnection("127.0.0.1", port, timeout=2).connect()
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=10)
        active = self.publish(staged["proposalId"])
        self.native_graph_only = True
        items = self.cli("reader", "search", "/eligibility", "--kind", "APIOperation")["items"]
        operation, = [row for row in items if row.get("contributionId") == self.repos[0]]
        self.assertEqual((operation["properties"]["method"], operation["properties"]["path"]), ("POST", "/eligibility"))
        edges = self.cli("reader", "connections", operation["id"], "--direction", "outgoing")["items"]
        handler_id, = [row["neighborId"] for row in edges if row["assertion"]["type"] == "HANDLED_BY"]
        handler, = self.cli("reader", "search", handler_id, "--kind", "CodeSymbol")["items"]
        self.assertEqual(handler["properties"]["symbol"], "eligible")
        explorer = self.root / "reader.html"
        self.cli("reader", "explore", operation["id"], "--output", explorer)
        payload = json.loads(re.search(r'id="explorer-data" type="application/json">([^<]*)</script>',
                                       explorer.read_text(encoding="utf-8"))[1])
        self.assertEqual(payload["revision"], active["revision"])
        proof = {(row["path"], row["contentDigest"]) for row in payload["views"][operation["id"]]["evidence"]}
        self.assertIn(("src/main/java/demo/EligibilityController.java", self.digest), proof)
        print(f"Reader revision {active['revision']} SHA-256 {hashlib.sha256(explorer.read_bytes()).hexdigest()}")
