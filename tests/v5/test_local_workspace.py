"""Exercise the persistent workspace at its local HTTP boundary."""

from http.client import HTTPConnection, HTTPResponse
import json
from socket import create_connection
from threading import Event, Thread
from time import monotonic, sleep
from urllib.parse import quote
import unittest
from unittest.mock import patch

from kge_v5.graph.compiler import canonical_json
from kge_v5.local_go import source
from kge_v5.local_go.bundle import _digest, _id, revision
from kge_v5.entrypoints.http import local_workspace as browser
from kge_v5.local_intake import workspace_graphs
from kge_v5.sources.registry import RegistryError
from test_local_intake import LocalIntakeFixture
from test_local_java_graph import controller, location, pom


class LocalWorkspaceTests(LocalIntakeFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.checkout_dir = self.checkout({
            "pom.xml": pom("root", "service"),
            "service/pom.xml": pom("service"),
            location("service"): controller("service", "getAccount", '"/account"'),
        })
        self.output = self.root / "workspace"
        self.output.mkdir()
        self.server = browser._Server(("127.0.0.1", 0), browser._Handler)
        self.open_session()
        thread = Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05})
        thread.start()
        self.addCleanup(lambda: self.server.session.workspace.close())
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)

    def open_session(self, *, resume=False):
        self.server.session = browser.BrowserSession(self.output, workspace=True, resume=resume,
                                                     checkout=source.pin_checkout(self.checkout_dir, require_clean=True))

    def request(self, method, suffix, body=None, *, api=True):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=15)
        headers = {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{self.server.server_port}"}
        try:
            connection.request(method, self.server.prefix + ("api/v1/" if api else "") + suffix,
                               None if body is None else json.dumps(body), headers)
            response = connection.getresponse()
            payload = response.read()
            if response.getheader("Content-Type").startswith("application/json"):
                payload = json.loads(payload)
            return response.status, payload
        finally:
            connection.close()

    def test_serves_workspace_and_legacy_assets_under_the_same_capability_url(self):
        status, page = self.request("GET", "", api=False)
        self.assertEqual(status, 200)
        self.assertIn(b'id="app"', page)
        self.assertEqual(self.request("GET", "assets/app.js", api=False)[0], 200)
        self.assertEqual(self.request("GET", "assets/../onboarding_browser.js", api=False)[0], 404)
        status, page = self.request("GET", "legacy", api=False)
        self.assertEqual(status, 200)
        self.assertIn(b'id="start-ingestion"', page)
        self.assertEqual(self.request("GET", "onboard.js", api=False)[0], 200)

    def review(self):
        status, review = self.request("POST", "reviews", {})
        self.assertEqual(status, 200, review)
        return {key: review[key] for key in ("job", "reviewId")}

    def completed(self, identifier):
        cutoff = monotonic() + 20
        sequence = 0
        while monotonic() < cutoff:
            status, current = self.request("GET", "runs/" + identifier)
            self.assertEqual(status, 200, current)
            self.assertGreaterEqual(current["sequence"], sequence)
            sequence = current["sequence"]
            if current["state"] not in {"running", "queued"}:
                return current
            self.assertNotIn("graphRef", current)
            sleep(0.05)
        self.fail("Workspace run did not reach a terminal state")

    def test_build_resume_and_artifact_only_graph(self):
        body = {**self.review(), "submissionKey": "qa-initial-review-01"}
        self.assertEqual(self.request("GET", "graphs"), (200, {"graphs": []}))
        self.assertEqual(self.request("POST", "runs", {**body, "reviewId": "unrecognized"})[0], 422)
        status, run = self.request("POST", "runs", body)
        self.assertEqual((status, run["state"]), (202, "queued"), run)
        self.assertNotIn("graphRef", run)
        self.assertEqual(self.request("POST", "runs", body)[1]["runId"], run["runId"])
        self.assertEqual(self.request("POST", "runs", {**body, "use": "default"})[0], 409)
        done = self.completed(run["runId"])
        self.assertEqual(done["state"], "completed", done)
        ref = done["graphRef"]
        base = f'graphs/{quote(ref["graphId"], safe="")}/revisions/{quote(ref["revision"], safe="")}'
        _, overview = self.request("GET", base + "/overview")
        self.assertEqual((overview["nodeCount"], overview["edgeCount"]), (4, 3))
        _, candidates = self.request("GET", base + "/nodes?limit=1")
        self.assertEqual(len(candidates["nodes"]), 1)
        _, next_page = self.request("GET", base + "/nodes?limit=1&cursor=" + candidates["nextCursor"])
        self.assertNotEqual(next_page["nodes"][0]["id"], candidates["nodes"][0]["id"])
        self.assertEqual(self.request("GET", base + "/nodes?q=other&cursor=" + candidates["nextCursor"])[0], 422)
        endpoint = next(node for node in overview["nodes"] if node["kind"] == "APIEndpoint")
        route = base + "/nodes/" + quote(endpoint["id"], safe="") + "/relationships"
        _, relationships = self.request("GET", route)
        owned, handled = relationships["incoming"][0], relationships["outgoing"][0]
        self.assertEqual((owned["relation"], handled["relation"]), ("OWNS_ENDPOINT", "HANDLED_BY"))
        _, forward = self.request("POST", base + "/paths", {"seed": owned["source"], "target": handled["target"],
                                                           "direction": "outgoing"})
        _, reverse = self.request("POST", base + "/paths", {"seed": handled["target"], "target": owned["source"],
                                                           "direction": "incoming"})
        self.assertEqual([edge["id"] for edge in forward["edges"]], [owned["id"], handled["id"]])
        self.assertEqual(reverse["edges"], list(reversed(forward["edges"])))
        _, evidence = self.request("GET", base + "/evidence/" + quote(handled["citations"][0], safe=""))
        self.assertEqual(evidence["citation"]["id"], handled["citations"][0])
        self.assertEqual(self.request("GET", base + "/offline")[0], 200)
        with self.assertRaisesRegex(RegistryError, "WORKSPACE_ALREADY_OPEN"):
            browser.BrowserSession(self.output, workspace=True, resume=True)
        self.server.session.workspace.close()
        self.open_session(resume=True)
        self.assertEqual(self.request("GET", "runs/" + run["runId"]), (200, done))
        self.assertEqual(self.request("POST", "runs", body), (202, done))
        self.assertEqual(self.request("GET", route)[1], relationships)

    def test_stale_checkout_blocks_without_graph(self):
        body = {**self.review(), "submissionKey": "qa-stale-review-01"}
        (self.checkout_dir / "pom.xml").write_text("modified after review", encoding="utf-8")
        status, run = self.request("POST", "runs", body)
        self.assertEqual(status, 202, run)
        done = self.completed(run["runId"])
        self.assertEqual(done["state"], "blocked", done)
        self.assertEqual(done["error"]["code"], "DIRTY_CHECKOUT")
        self.assertNotIn("graphRef", done)
        self.assertEqual(self.request("GET", "graphs"), (200, {"graphs": []}))


class WorkspaceBoundaryTests(LocalIntakeFixture, unittest.TestCase):
    def test_listener_drains_a_delayed_post_before_releasing_writer(self):
        checkout = self.checkout({"pom.xml": pom("root", "service"), "service/pom.xml": pom("service")})
        output = self.root / "workspace"
        ready, accepted, closing = Event(), Event(), Event()
        observed = {}

        class ObservedServer(browser._Server):
            def serve_forever(self):
                observed["server"] = self
                ready.set()
                super().serve_forever(poll_interval=0.02)

            def server_close(self):
                closing.set()
                super().server_close()

        class ObservedHandler(browser._Handler):
            def _route(self):
                route = super()._route()
                if route == "api/v1/reviews":
                    accepted.set()
                return route

        def launch():
            try:
                observed["result"] = browser.serve(output, checkout=checkout)
            except Exception as error:
                observed["error"] = error

        with patch.object(browser, "_Server", ObservedServer), patch.object(browser, "_Handler", ObservedHandler), \
                patch.object(browser, "print", create=True):
            thread = Thread(target=launch, daemon=True)
            thread.start()
            self.assertTrue(ready.wait(10), observed.get("error"))
            server = observed["server"]
            with create_connection(("127.0.0.1", server.server_port), timeout=10) as peer:
                host = f"127.0.0.1:{server.server_port}"
                peer.sendall((f"POST {server.prefix}api/v1/reviews HTTP/1.1\r\nHost: {host}\r\n"
                              f"Origin: http://{host}\r\nContent-Type: application/json\r\n"
                              "Content-Length: 2\r\nConnection: close\r\n\r\n").encode())
                try:
                    self.assertTrue(accepted.wait(5))
                finally:
                    server.shutdown()
                self.assertTrue(closing.wait(5))
                with self.assertRaisesRegex(RegistryError, "WORKSPACE_ALREADY_OPEN"):
                    browser.BrowserSession(output, workspace=True, resume=True)
                peer.sendall(b"{}")
                response = HTTPResponse(peer)
                response.begin()
                self.assertEqual(response.status, 200, response.read())
            thread.join(10)
        self.assertFalse(thread.is_alive())
        self.assertEqual(observed.get("result"), {"status": "stopped"}, observed)
        reopened = browser.BrowserSession(output, workspace=True, resume=True)
        reopened.workspace.close()

    def test_application_topology_is_reported_as_outside_workspace_graph_scope(self):
        snapshot = {"repositoryId": _id("repo", "fixture"), "commit": "a" * 40}
        tree = "b" * 40
        rows = {"nodes": [], "edges": [], "evidence": []}
        base = {"schemaVersion": "1.0", "snapshot": snapshot, **rows}
        base_rev = revision(base)
        addition = {"schemaVersion": "kge-declarations/1", "baseRevision": base_rev,
                    "snapshot": snapshot, "tree": tree, **rows}
        addition["revision"] = "decl:" + _digest(addition)
        summary = {"revision": base_rev, "snapshot": snapshot, "tree": tree,
                   "declarations": {"revision": addition["revision"]}, "topology": {"revision": "topology:" + "c" * 64}}
        for name, document in (("bundle.json", base), ("declarations.json", addition), ("summary.json", summary)):
            (self.root / name).write_bytes((canonical_json(document) + "\n").encode())
        (self.root / "viewer.html").write_text("<p>Standalone viewer</p>", encoding="utf-8")
        with self.assertRaisesRegex(RegistryError, "WORKSPACE_GO_TOPOLOGY_UNSUPPORTED"):
            workspace_graphs.load(self.root, "go", base_rev, label="fixture")
