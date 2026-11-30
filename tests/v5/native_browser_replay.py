"""Exercise the new browser entry on the existing fabricated direct HTTP pair."""

from contextlib import ExitStack, contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
from queue import Queue
import secrets
import subprocess
import sys
from threading import Thread
from unittest.mock import patch

from kge_v5.__main__ import Commands
from kge_v5.cli_host import LocalHost, read_json
from kge_v5.graph.publication import RevisionStore
from kge_v5.orchestration.lifecycle import GuidedSessions
from kge_v5.orchestration.native_pilot import NativePilotRun
from kge_v5.orchestration.pilot_browser import PilotServer
from kge_v5.orchestration.runtime import IngestionRuntime
from kge_v5.sources.registry import RegistryError
from test_pilot_browser import PilotBrowserTests


def replay(test, config, session, approvals, prior):
    for actor, grants in (("native-reviewer", ("review_native_http_selection", "approve_native_http_selection")),
                          ("knowledge-reviewer", ("review_change", "approve_change", "read_publication_history"))):
        token = test.tokens[actor] = secrets.token_hex(32)
        config["principals"][actor] = {"tokenSha256": sha256(token.encode()).hexdigest(),
                                       "grants": dict.fromkeys(grants, True)}
    config["principals"]["reader"]["grants"]["read_publication_history"] = True
    roles = {role: role for role in ("operator", "native-reviewer", "knowledge-reviewer", "publisher", "reader")}
    config["browserNativePilot"] = {"sessionId": session, "sourceApprovals": approvals, "roles": roles}
    test.write(test.host, config)
    test.cli("operator", "guide", "serve-native-pilot", session, "publisher", error="ACCESS_DENIED")
    store = RevisionStore(test.root / "state" / "publication", config["enterpriseId"])

    @contextmanager
    def serve(role):
        def reload_principal():
            with patch.dict(os.environ, KGE_ACCESS_TOKEN=test.tokens[role]):
                return Commands(LocalHost(read_json(test.host), test.workspace))

        pilot = NativePilotRun(reload_principal(), reload_principal, session, role)
        with PilotServer(pilot) as server:
            worker = Thread(target=server.serve_forever, kwargs={"poll_interval": .05})
            worker.start()
            try:
                yield server
            finally:
                server.shutdown()
                server.close_clients()
                worker.join(5)
                test.assertFalse(worker.is_alive())

    @contextmanager
    def launch(role):
        entry = """from unittest.mock import patch
from kge_v5.__main__ import main
from contextlib import ExitStack
import sys
message = AssertionError("Native browser accessed a forbidden transport or source reader")
with ExitStack() as stack:
    for name in ('kge_v5.cli_host._transport', 'kge_v5.providers.model_ollama.OllamaProvider._request',
                 'kge_v5.sources.evidence.SnapshotReader.for_model'):
        stack.enter_context(patch(name, side_effect=message))
    if sys.argv[-1] == 'reader':
        stack.enter_context(patch('kge_v5.sources.evidence.SnapshotReader.read', side_effect=message))
        stack.enter_context(patch('kge_v5.sources.evidence.SnapshotReader.reviewed_spring_get_slots',
                                  side_effect=message, create=True))
    raise SystemExit(main())
"""
        args = [sys.executable, "-B", "-c", entry, "--workspace", str(test.workspace), "--host-config",
                str(test.host), "--json", "guide", "serve-native-pilot", session, role]
        with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                              env={**os.environ, "KGE_ACCESS_TOKEN": test.tokens[role]}) as process:
            try:
                queue = Queue(1)
                Thread(target=lambda: queue.put(process.stdout.readline()), daemon=True).start()
                raw = queue.get(timeout=20)
                test.assertTrue(raw, "Role launcher closed before pairing")
                result = json.loads(raw)
                test.assertRegex(result["url"], r"^http://127\.0\.0\.1:[0-9]+/pilot/[A-Za-z0-9_-]{16}$")
                yield result
            finally:
                if process.poll() is None:
                    process.terminate()
                process.wait(timeout=10)

    test.wire = lambda *args, **kwargs: PilotBrowserTests.wire(test, *args, **kwargs)

    def status(server, headers):
        code, _, body = test.wire(server, "/status", headers=headers)
        test.assertEqual(code, 200, body)
        return body

    def dispatch(server, headers, ticket):
        code, _, body = test.wire(server, "/advance", method="POST", body=ticket["request"],
                                  headers={**headers, "X-KGE-Action": ticket["nonce"]})
        return code, body

    with ExitStack() as stack:
        for transport in ("kge_v5.cli_host._transport", "kge_v5.providers.model_ollama.OllamaProvider._request",
                          "kge_v5.sources.evidence.SnapshotReader.for_model"):
            stack.enter_context(patch(transport, side_effect=AssertionError("native pilot called a provider")))
        failure_origin = getattr(test, "native_failure_origin", None)
        if (browser := os.environ.get("KGE_NATIVE_PILOT_BROWSER")) and not failure_origin:
            arguments = {role: stack.enter_context(launch(role)) for role in roles}
            env = {name: value for name, value in os.environ.items() if name != "KGE_ACCESS_TOKEN"}
            script = Path(__file__).with_name("native_browser_smoke.cjs")
            run = subprocess.run(["node", str(script), browser, str(test.root), prior["revision"]],
                                 input=json.dumps(arguments), text=True, capture_output=True, timeout=200, env=env)
            test.assertEqual(run.returncode, 0, run.stderr)
            report = json.loads(run.stdout)
            test.assertEqual(report["actions"], 8)
            test.assertEqual(report["externalRequests"], 0)
            test.assertEqual(report["revision"], store._pointer()["revision"])
            print(run.stdout.strip())
            return

        servers = {role: stack.enter_context(serve(role)) for role in roles}
        code, _, page = test.wire(servers["operator"], "")
        test.assertEqual(code, 200)
        test.assertIn("<title>Local native pilot</title>", page)
        test.assertNotIn(servers["operator"].pilot.code, page)
        headers = {role: PilotBrowserTests.paired(test, server) for role, server in servers.items()}

        def view(role):
            return status(servers[role], headers[role])

        def advance(role, name):
            ticket = view(role)["action"]
            test.assertEqual(ticket["request"]["action"], name)
            test.assertEqual(dispatch(servers[role], headers[role], ticket), (200, {"advanced": True}))
            test.assertEqual(dispatch(servers[role], headers[role], ticket), (409, {"error": "ACTION_STALE"}))
            return ticket

        for role in set(roles) - {"operator"}:
            test.assertIsNone(view(role)["action"])
        early = view("operator")["action"]
        test.assertEqual(dispatch(servers["publisher"], headers["publisher"], early), (409, {"error": "ACTION_STALE"}))
        advance("operator", "preflight")
        advance("operator", "prepare-native")
        test.assertIsNone(view("operator")["action"])
        candidate = view("native-reviewer")["nativeCandidate"]
        test.assertEqual(len(candidate["citations"]), 3)
        test.assertNotIn("binding", candidate)
        advance("native-reviewer", "approve-native")
        offer = view("operator")["action"]
        update = GuidedSessions.update

        def stop_after_attempt(self, current, **fields):
            result = update(self, current, **fields)
            if fields.get("state") == "RUNNING" and fields.get("attempts"):
                raise OSError("disposable failure immediately after durable reservation")
            return result

        outcome = "FAILED" if failure_origin == "browser" else "RECONCILE_REQUIRED"
        if failure_origin:
            original_run = GuidedSessions.run

            def interleave_failed_cli(self, current, digest, runtime, **kwargs):
                original_run(self, current, digest, runtime, **{
                    key: value for key, value in kwargs.items()
                    if key not in {"expected_checkpoint", "dispatch_deadline", "browser_dispatch"}
                })

            with ExitStack() as failures:
                failures.enter_context(patch.object(IngestionRuntime, "stage",
                                                     side_effect=RegistryError("EVIDENCE_CHANGED")))
                if failure_origin == "interleaved":
                    failures.enter_context(patch.object(GuidedSessions, "run", interleave_failed_cli))
                expected = (409, {"error": "JOB_FAILED"}) if failure_origin == "browser" else (
                    503, {"error": "OUTCOME_UNKNOWN"})
                test.assertEqual(dispatch(servers["operator"], headers["operator"], offer), expected)
            persisted = view("operator")
            test.assertEqual(persisted["counts"]["failedJobs"], 1)
            test.assertEqual(persisted["counts"]["completedJobs"], 0)
            test.assertEqual(persisted["stage"], "Job failed" if failure_origin == "browser" else
                             "Job outcome unconfirmed")
            test.assertNotIn("EVIDENCE_CHANGED", json.dumps(persisted))
        else:
            with patch.object(GuidedSessions, "update", stop_after_attempt):
                test.assertEqual(dispatch(servers["operator"], headers["operator"], offer),
                                 (503, {"error": "OUTCOME_UNKNOWN"}))
        test.assertEqual(view("operator")["availability"], outcome)
        test.assertIsNone(view("operator")["action"])
        test.assertEqual(store._pointer(), prior)
        with serve("operator") as restarted:
            paired = PilotBrowserTests.paired(test, restarted)
            test.assertEqual(status(restarted, paired)["availability"], outcome)
            test.assertEqual(dispatch(restarted, paired, offer), (409, {"error": "ACTION_STALE"}))
        journal = json.loads(servers["operator"].pilot.path.read_text())
        test.cli("operator", "guide", "run", session, journal["plan"],
                 "--native-approval", journal["nativeApproval"], "--repository", offer["request"]["target"])
        test.assertNotEqual(view("operator")["action"]["request"]["target"], offer["request"]["target"])
        advance("operator", "advance")
        test.assertEqual(store._pointer(), prior)
        test.assertIsNone(view("publisher")["action"])
        advance("knowledge-reviewer", "review")
        test.assertIsNone(view("publisher")["action"])
        advance("knowledge-reviewer", "approve")
        test.assertEqual(store._pointer(), prior)
        proposal = view("publisher")["proposal"]
        with test.assertRaises(RegistryError) as denied:
            store.publish(proposal, actor="publisher", policy=lambda *_: True,
                          expected_head={**prior, "publicationId": "pub:" + "0" * 64})
        test.assertEqual(denied.exception.code, "STALE_BASE")
        test.assertEqual(store._pointer(), prior)
        advance("publisher", "activate")
        with (patch("kge_v5.sources.evidence.SnapshotReader.read", side_effect=AssertionError("reader source")),
              patch("kge_v5.sources.evidence.SnapshotReader.reviewed_spring_get_slots",
                    side_effect=AssertionError("reader source"), create=True)):
            result = view("reader")["result"]
            test.assertTrue(result["available"], result)
            test.assertNotEqual(result["revision"], prior["revision"])
            test.assertEqual(result["revision"], store._pointer()["revision"])
            test.assertEqual(result["citations"], candidate["citations"])
            by_repository = {"repo:catalog-ui": "caller", "repo:catalog-api": "provider"}
            for citation in result["citations"]:
                source = test.root / by_repository[citation["repositoryId"]] / citation["path"]
                normalized = source.read_text(encoding="utf-8")
                if citation["startLine"] is not None:
                    normalized = "\n".join(normalized.splitlines()[citation["startLine"] - 1:citation["endLine"]])
                test.assertEqual(sha256(normalized.encode()).hexdigest(), citation["contentDigest"])
            test.assertEqual(result["paths"]["outgoing"]["assertionIds"],
                             result["paths"]["incoming"]["assertionIds"][::-1])
            reader = config["principals"]["reader"]["grants"]
            reader["query_evidence"] = False
            test.write(test.host, config)
            test.assertEqual(view("reader")["result"], {"available": False})
            reader["query_binding"] = False
            reader["query_evidence"] = True
            test.write(test.host, config)
            test.assertEqual(view("reader")["result"], {"available": False})
            reader["query_knowledge"] = False
            test.write(test.host, config)
            test.assertEqual(test.wire(servers["reader"], "/status", headers=headers["reader"])[2],
                             {"error": "ACCESS_DENIED"})
