"""Verify the browser contract and exact review handoff over a local HTTP server."""

import base64
from http.client import HTTPConnection
import json
from shutil import copytree
from threading import Thread
import unittest
from unittest.mock import patch

from kge_v5.local_go import source
from kge_v5.entrypoints.http import local_workspace as browser
from kge_v5.local_intake import existing_graph, graph_package
from test_local_intake import LocalIntakeFixture
from test_local_java_graph import controller, location, pom


class LocalOnboardingBrowserTests(LocalIntakeFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.server = browser._Server(("127.0.0.1", 0), browser._Handler)
        folder = self.root / "browser"
        folder.mkdir()
        self.server.session = browser.BrowserSession(folder)
        self.origin = f"http://127.0.0.1:{self.server.server_port}"
        thread = Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05})
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, body=None, **overrides):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=30)
        headers = {"Content-Type": "application/json", "Origin": self.origin, **overrides}
        try:
            connection.request(method, self.server.prefix + path,
                               json.dumps(body) if body is not None else None, headers)
            response = connection.getresponse()
            data = response.read()
            if response.getheader("Content-Type").startswith("application/json"):
                data = json.loads(data)
            return response.status, data
        finally:
            connection.close()

    def test_request_guard_rejects_foreign_origin_hosts_and_non_markdown_before_fetch(self):
        with patch.object(source, "_clone", side_effect=AssertionError("validation fetched a repo")):
            self.assertEqual(self.request("GET", "", Host="example.invalid")[0], 403)
            self.assertEqual(self.request("POST", "review", Origin="https://example.invalid")[0], 403)
            self.assertEqual(self.request("POST", "review", {"repository": "https://example.invalid/repo"})[1],
                             {"error": "INVALID_GITHUB_URL", "fields": []})
            body = {"repository": "https://github.com/example/repo", "document": {"name": "note.pdf", "base64": ""}}
            self.assertEqual(self.request("POST", "review", body)[1]["error"], "UNSUPPORTED_LOCAL_DOCUMENT_FORMAT")
            self.assertEqual(self.request("POST", "review", {**body, "document": {"name": "../note.md", "base64": ""}})[0], 422)
            self.assertEqual(self.request("GET", "graph/" + "a" * 24 + "/viewer.html")[0], 404)
            self.assertIn(b'id="start-ingestion"', self.request("GET", "")[1])
            self.assertEqual(self.request("GET", "onboard.js")[0], 200)

    def test_review_binds_exact_upload_and_confirms_before_build(self):
        repo = self.checkout({"pom.xml": pom("root", "service"), "service/pom.xml": pom("service"),
                              location("service"): controller("service", "getAccount")})
        commit = source._revision(repo, "HEAD")
        origin = "https://github.com/example/repo.git"
        start = {"repository": origin, "commit": commit, "goal": "Trace another service",
                 "document": {"name": "notes.md",
                              "base64": base64.b64encode(b"Please trace the account endpoint.\r\n").decode()}}

        def clone(url, target, requested):
            self.assertEqual((url, requested), (origin, commit))
            copytree(repo / ".git", target / ".git")
            (target / ".git" / "index").unlink()
            source._git(target, "remote", "add", "origin", url)

        with patch.object(source, "_clone", side_effect=clone) as fetch:
            code, review = self.request("POST", "review", start)
            self.assertEqual(code, 200, review)
            self.assertEqual(review["commit"], commit)
            self.assertEqual(review["goal"]["candidates"][0]["citation"]["path"], "notes.md")
            self.assertEqual(review["nextQuestion"]["choices"], ["entered", "note", "replacement", "default"])
            job = self.server.session.jobs[review["job"]]
            self.assertFalse((job.checkout / "pom.xml").exists())
            self.assertFalse((job.directory / "graph").exists())
            build = {key: review[key] for key in ("job", "reviewId")}
            self.assertEqual(self.request("POST", "build", build)[1]["error"], "NEEDS_INPUT")
            self.assertEqual(self.request("POST", "build", {**build, "reviewId": "forged"})[1]["error"],
                             "INVALID_ONBOARDING_REVIEW")
            self.assertFalse((job.checkout / "pom.xml").exists())
            code, result = self.request("POST", "build", {**build, "use": "note"})
            self.assertEqual((code, result.get("status")), (200, "completed"), result)
            self.assertEqual(result["adapter"], "java")
            self.assertEqual(self.request("GET", result["viewer"])[0], 200)
            self.assertEqual(self.request("GET", result["viewer"].replace("viewer.html", "graph.json"))[0], 404)
            self.assertEqual(self.request("POST", "build", {**build, "use": "note"})[1]["error"],
                             "BROWSER_REVIEW_ALREADY_USED")
            fetch.assert_called_once()

    def test_existing_graph_review_uses_exact_owned_endpoint_without_merging_repositories(self):
        first = self.checkout({"pom.xml": pom("warehouse", "stock-service"),
                               "stock-service/pom.xml": pom("stock-service"),
                               location("stock-service"): controller("stockservice", "getStock", '"/stock"')})
        code, base = self.invoke("build", "--input", first, "--output", self.root / "base")
        self.assertEqual(code, 0, base)
        summary = json.loads((self.root / "base/summary.json").read_bytes())
        model = json.loads((self.root / "base/graph.json").read_bytes())
        package = self.root / "prior"
        exported = graph_package.publish(package, {key: model[key] for key in ("nodes", "edges", "citations")}
                                         | {"excerpts": {}}, summary, schema=graph_package.BATCH_SCHEMA,
                                         sources={"git": model["snapshot"], "markdown": {}}, revisions={"java": base["revision"]})
        second = self.root / "catalog"
        second.mkdir()
        self.git(second, "init", "-q")
        self.commit(second, {"pom.xml": pom("catalog", "stock-service"),
                             "stock-service/pom.xml": pom("stock-service"),
                             location("stock-service"): controller("stockservice", "getLocal", '"/local"')})
        agent = FakeOnboardingAgent()
        self.server.session = browser.BrowserSession(self.root / "browser", 11434,
                                                     checkout=source.pin_checkout(second, require_clean=True),
                                                     existing_package=(package, exported["revision"]))
        note = (b"# Stock onboarding\n\n## Intended work\n\n"
                b"The stock-service GET /stock supplies inventory numbers for this project.\n\n"
                b"The other stock-service has a similar name.\n\n"
                b"`code` [fake](https://example.test/other) is outside the source set.\n\n"
                b"```\nservice: stock-service GET /stock\n```\n")
        body = {"useExistingGraph": True, "document": {"name": "brief.md", "base64": base64.b64encode(note).decode()}}
        with patch.object(existing_graph, "OllamaBatchAgent", return_value=agent), \
                patch.object(source, "_clone", side_effect=AssertionError("local checkout must never clone")):
            code, preview = self.request("POST", "review", body)
            self.assertEqual(code, 200, preview)
            context = preview["existingGraphContext"]
            self.assertEqual(context["linked"][0]["graph"]["endpoint"], "GET /stock")
            self.assertEqual(context["linked"][0]["noteCitation"]["startLine"], 5)
            self.assertEqual([item["reason"] for item in context["unresolved"]], ["name_only"])
            self.assertEqual(agent.requests, 1)
            self.assertEqual(len(agent.offers), 1)
            job = self.server.session.jobs[preview["job"]]
            self.assertFalse((job.directory / "graph").exists())
            pin = {key: preview[key] for key in ("job", "reviewId")}
            manifest = package / "manifest.json"
            original = manifest.read_bytes()
            manifest.write_bytes(b"{}\n")
            self.assertEqual(self.request("POST", "build", pin)[1]["error"], "EXISTING_GRAPH_INVALID")
            self.assertFalse((job.directory / "confirmed").exists())
            manifest.write_bytes(original)
            code, result = self.request("POST", "build", pin)
            self.assertEqual((code, result["status"]), (200, "completed"), result)
            self.assertEqual(result["existingGraphContext"]["contextId"], context["contextId"])
            self.assertEqual(result["existingGraphContext"]["planId"], result["planId"])
            build = json.loads((job.directory / "graph/graph.json").read_bytes())
            routes = {node["label"] for node in build["nodes"].values() if node["kind"] == "APIEndpoint"}
            self.assertEqual(routes, {"GET /local"})
            self.assertEqual(self.request("GET", result["viewer"])[0], 200)


class FakeOnboardingAgent:
    requests = completed = 0

    def choose(self, offers, *, instruction, binding):
        self.requests += 1
        self.completed += 1
        self.offers = offers
        return dict.fromkeys(offers, "keep"), {"kind": "agent_selected", "model": "test", "request": binding}


if __name__ == "__main__":
    unittest.main()
