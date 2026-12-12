"""Offline mixed source qualification, decision binding and preserved child proof."""

from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import subprocess
import unittest
from unittest.mock import patch

from kge_v5.__main__ import main
from kge_v5.local_intake import mixed_inventory
from kge_v5.local_intake import task_ollama
from kge_v5.local_intake.attachment import _encode
from test_local_intake import LocalIntakeFixture
from test_local_java_graph import controller, location, pom


def fixture():
    profile = ("<profiles><profile><id>optional</id><modules><module>Extras</module></modules></profile></profiles>")
    return {"tooling/go.mod": "module example.invalid/forge\n\ngo 1.23\n",
            "tooling/run.go": "package forge\nfunc Start() { Spark() }\nfunc Spark() {}\n",
            "applications/pom.xml": pom("rivets", "Workshop").replace("</project>", profile + "</project>"),
            "applications/Workshop/pom.xml": pom("workshop"),
            "applications/" + location("Workshop"): controller("Workshop", "riveting", '"/riveting"'),
            "applications/Extras/pom.xml": pom("extras"),
            "applications/" + location("Extras"): controller("Extras", "extra"),
            "presentation/example.py": "unsupported = True\n", "tooling/vendor/unsafe.go": "bad\n"}


class MixedAgentTests(LocalIntakeFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.checkout_path = self.checkout(fixture())
        self.commit = subprocess.check_output(["git", "-C", self.checkout_path, "rev-parse", "HEAD"]).decode().strip()

    def args(self, output):
        return ("mixed-agent", "--checkout", self.checkout_path, "--commit", self.commit, "--output", self.root / output)

    def extend_checkout(self, files):
        for name, text in files.items():
            path = self.checkout_path / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text.encode())
        git = ["git", "-C", self.checkout_path]
        subprocess.run([*git, "add", "--", "."], check=True, capture_output=True)
        subprocess.run([*git, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                        "commit", "-qm", "Extend neutral inventory"], check=True, capture_output=True)
        self.commit = subprocess.check_output([*git, "rev-parse", "HEAD"]).decode().strip()

    def scripted(self, output, choice=0, mutate=lambda _: None):
        stdout, stderr = StringIO(), StringIO()

        class Peer:
            @property
            def buffer(self):
                return self

            def readline(self, count):
                payload = json.loads(stdout.getvalue())
                view = json.loads(payload["prompt"].split("<|start_header_id|>user<|end_header_id|>\n\n")[1]
                                  .split("<|eot_id|>")[0])
                step = {"request": view["request"], "choice": view["choices"][choice]}
                mutate(step)
                return _encode(step)[:count]

        with redirect_stdout(stdout), redirect_stderr(stderr), patch("sys.stdin", Peer()):
            result = main(["repo-graph", *map(str, self.args(output)), "--decision-stdin"])
        return result, json.loads((stdout.getvalue() or stderr.getvalue()).splitlines()[-1])

    def test_two_distinct_orders_with_identical_cited_child_artifacts(self):
        code, first = self.scripted("go-first")
        self.assertEqual((code, first["status"]), (0, "completed"), first)
        code, second = self.scripted("java-first", choice=1)
        self.assertEqual((code, second["status"]), (0, "completed"), second)
        self.assertEqual([row["lane"] for row in first["children"]], ["go", "java"])
        self.assertEqual([row["lane"] for row in second["children"]], ["java", "go"])
        self.assertNotEqual(first["focusedScope"], second["focusedScope"])
        self.assertNotEqual(first["decision"]["offerId"], second["decision"]["offerId"])
        self.assertEqual(first["coverage"]["tracked"], len(fixture()))
        self.assertEqual(sum(first["coverage"]["dispositions"].values()), len(fixture()))
        for left, right in zip(first["children"], reversed(second["children"]), strict=True):
            self.assertEqual({k: v["sha256"] for k, v in left["artifacts"].items()},
                             {k: v["sha256"] for k, v in right["artifacts"].items()})
        java_dir = self.root / "go-first/scope-02"
        graph = json.loads((java_dir / "graph.json").read_bytes())
        edge, = (row for row in graph["edges"].values() if row["relation"] == "HANDLED_BY")
        self.assertEqual(graph["nodes"][edge["source"]]["label"], "GET /riveting")
        self.assertTrue(all(graph["citations"][ref]["path"].startswith("applications/") for ref in edge["citations"]))
        self.assertEqual(graph["snapshot"]["commit"], self.commit)
        self.assertNotIn("extras", {node["label"] for node in graph["nodes"].values()})
        manifest = json.loads((self.root / "go-first/inventory.json").read_bytes())
        self.assertFalse(manifest["applications/Extras/pom.xml"]["adapterAdmitted"])
        self.assertEqual(manifest["applications/Extras/pom.xml"]["reason"], "PROFILE_ONLY_MAVEN_MODULE")
        self.assertEqual(manifest["presentation/example.py"]["state"], "unsupported")
        bundle = json.loads((self.root / "go-first/scope-01/bundle.json").read_bytes())
        self.assertEqual(bundle["snapshot"]["commit"], self.commit)
        self.assertEqual({item["path"] for item in bundle["nodes"] if item["kind"] == "File"}, {"tooling/run.go"})
        self.assertEqual(sum(item["type"] == "CALLS" for item in bundle["edges"]), 1)
        wire = (self.root / "go-first/decision-wire.json").read_text()
        for value in (self.commit, "Workshop", "run.go", "Spark", "example.invalid"):
            self.assertNotIn(value, wire)
        prompt = json.loads(wire)["prompt"]
        instruction = prompt.split("<|start_header_id|>system<|end_header_id|>\n\n", 1)[1].split("<|eot_id|>", 1)[0]
        objective = ("Prefer the first pass that gives richer declared module ownership. "
                     "Retain both supported scopes and show what remains unsupported.")
        self.assertEqual(instruction, objective + " Return one exact structured choice and the request token.")
        for filename in ("decision-request.json", "capture.json", "admission-template.json"):
            record = json.loads((self.root / "go-first" / filename).read_bytes())
            self.assertEqual(record["objective"], objective)

    def test_scope_denials_and_exact_replay(self):
        code, result = self.scripted("wide", mutate=lambda step: step["choice"].update(path="other"))
        self.assertEqual((code, result["status"], result["reason"], result["children"]),
                         (4, "withheld", "MIXED_REPLY_BINDING", []))
        code, result = self.scripted("abstain", choice=3)
        self.assertEqual((code, result["status"], result["children"]), (0, "abstain", []))
        code, _ = self.scripted("chosen")
        self.assertEqual(code, 0)
        capture = self.root / "chosen/capture.json"
        capture_sha = sha256(capture.read_bytes()).hexdigest()
        code, result = self.invoke(*self.args("replay"), "--replay", capture.parent, "--capture-sha256", capture_sha)
        self.assertEqual((code, result["executionMode"]), (0, "replay"), result)
        self.assertEqual((self.root / "replay/decision-wire.json").read_bytes(), (capture.parent / "decision-wire.json").read_bytes())
        original = capture.read_bytes()
        revised = _encode({**json.loads(original), "objective": "Prioritize the smaller source volume."})
        capture.write_bytes(revised)
        self.assertEqual(self.invoke(*self.args("edited-objective-replay"), "--replay", capture.parent,
                                     "--capture-sha256", sha256(revised).hexdigest())[1]["error"],
                         "MIXED_CAPTURE_MISMATCH")
        capture.write_bytes(original)
        with (capture.parent / "decision-reply.bin").open("ab") as stream:
            stream.write(b" ")
        self.assertEqual(self.invoke(*self.args("edited-replay"), "--replay", capture.parent,
                                     "--capture-sha256", capture_sha)[1]["error"], "MIXED_CAPTURE_MISMATCH")

    def test_checkout_changed_after_offer_never_executes(self):
        def change(_):
            (self.checkout_path / "presentation/example.py").write_text("locally changed\n")

        code, result = self.scripted("stale", mutate=change)
        self.assertEqual((code, result["status"], result["reason"], result["children"]), (4, "withheld", "DIRTY_CHECKOUT", []))
        self.assertFalse((self.root / "stale/scope-01").exists())

    def test_manifest_and_extractor_body_budget_before_decision(self):
        with patch.object(mixed_inventory.source, "MAX_BYTES", 1000):
            code, result = self.invoke(*self.args("over-budget"))
        self.assertEqual((code, result["status"], result["children"]), (4, "withheld", []))
        self.assertFalse((self.root / "over-budget/decision-wire.json").exists())

    def test_ordinary_go_scope_skips_test_body_before_extraction(self):
        name = "tooling/run_test.go"
        self.extend_checkout({name: "package forge\n" + "// excluded\n" * 100000})
        pin = mixed_inventory.discover(self.checkout_path, self.commit)
        excluded_oid = pin.inventory[name]["objectId"].encode()
        original = mixed_inventory.source._blob

        def read_only_admitted(root, object_id, size):
            self.assertNotEqual(object_id, excluded_oid)
            return original(root, object_id, size)

        with patch.object(mixed_inventory.source, "_blob", side_effect=read_only_admitted):
            code, result = self.scripted("no-test-body")
        self.assertEqual((code, result.get("status")), (0, "completed"), result)
        record = json.loads((self.root / "no-test-body/inventory.json").read_bytes())[name]
        self.assertEqual((record["state"], record["adapterAdmitted"]), ("excluded", False))

    def test_manifest_candidate_budget_counts_only_eligible_bodies(self):
        self.extend_checkout({**{f"extras/project-{index}/pom.xml": pom(f"project-{index}") for index in range(66)},
                              **{f"vendor/project-{index}/pom.xml": pom("excluded") for index in range(70)}})
        code, result = self.invoke(*self.args("larger"))
        self.assertEqual((code, result.get("status")), (0, "prepared"), result)
        counts = result["binding"]["manifestCounts"]
        self.assertGreater(counts["detected"], 128)
        self.assertEqual((counts["bodyEligible"], counts["excluded"], counts["read"]), (70, 70, 70))
        self.extend_checkout({f"extras/additional-{index}/pom.xml": pom("extra") for index in range(59)})
        with patch.object(mixed_inventory.source, "_blob", side_effect=AssertionError("read over the metadata cap")):
            code, result = self.invoke(*self.args("too-many"))
        self.assertEqual((code, result.get("status")), (4, "withheld"), result)
        self.assertEqual(result["binding"]["manifestCounts"]["bodyEligible"], 129)
        self.assertFalse((self.root / "too-many/decision-wire.json").exists())

    def test_scope_count_and_unassessed_maven_ancestor_withhold(self):
        self.extend_checkout({"pom.xml": "<invalid/>"})
        code, result = self.invoke(*self.args("unassessed"))
        self.assertEqual((code, result.get("status")), (4, "withheld"), result)
        scopes = json.loads((self.root / "unassessed/scopes.json").read_bytes())
        self.assertEqual(scopes["diagnostics"]["applications/pom.xml"], "MAVEN_ANCESTOR_AUTHORITY_UNASSESSED")
        self.extend_checkout({"pom.xml": pom("ordinary"),
                              **{f"scope-{index}/{name}": text for index in range(7) for name, text in
                                 (("go.mod", f"module example.invalid/tool{index}\n"), ("main.go", "package tool\nfunc Run() {}\n"))}})
        code, result = self.invoke(*self.args("too-many-scopes"))
        self.assertEqual((code, result.get("status")), (4, "withheld"), result)
        scopes = json.loads((self.root / "too-many-scopes/scopes.json").read_bytes())
        self.assertEqual(scopes["diagnostics"]["inventory"], "SCOPE_COUNT_BUDGET")

    def test_maven_default_layout_uses_pinned_parent_and_ignores_conditional_or_plugin_values(self):
        parent = ("<project><groupId>fixture.neutral</groupId><artifactId>rivets</artifactId><version>1</version>"
                  "<modules><module>Workshop</module></modules><properties><ordinary.sources>src/main/java</ordinary.sources></properties>"
                  "<build><sourceDirectory>${ordinary.sources}</sourceDirectory><plugins><plugin><artifactId>demo</artifactId>"
                  "<configuration><sourceDirectory>unrelated/input</sourceDirectory></configuration></plugin></plugins></build>"
                  "<profiles><profile><activation><jdk>24</jdk></activation><properties>"
                  "<ordinary.sources>target/generated</ordinary.sources></properties></profile></profiles></project>")
        child = ("<project><parent><groupId>fixture.neutral</groupId><artifactId>rivets</artifactId><version>1</version>"
                 "</parent><artifactId>workshop</artifactId></project>")
        root_path, child_path = "applications/pom.xml", "applications/Workshop/pom.xml"
        self.extend_checkout({root_path: parent, child_path: child})
        code, positive = self.scripted("default-parent")
        self.assertEqual((code, positive.get("status")), (0, "completed"), positive)
        scopes = json.loads((self.root / "default-parent/scopes.json").read_bytes())["scopes"]
        reactor = next(scope for scope in scopes if scope["lane"] == "java")
        self.assertEqual(reactor["defaultLayouts"], [{"module": "applications/Workshop", "sourceDirectory": "src/main/java",
                         "manifestWitnesses": [root_path, child_path]}])
        self.assertTrue(reactor["manifests"][0]["conditionalLayoutExcluded"])
        self.assertEqual(reactor["manifests"][0]["sha256"], sha256(parent.encode()).hexdigest())
        self.assertEqual(positive["children"][1]["relationships"]["HANDLED_BY"], 1)
        for name, changed_parent, changed_child in (
                ("bad-coordinate", parent, child.replace("<version>1", "<version>2")),
                ("remote-parent", parent, child.replace("</parent>", "<relativePath/></parent>")),
                ("ambiguous-property", parent.replace("</properties>", "<ordinary.sources>other</ordinary.sources></properties>", 1), child),
                ("other-default", parent.replace("src/main/java", "src/other/java"), child)):
            with self.subTest(name=name):
                self.extend_checkout({root_path: changed_parent, child_path: changed_child})
                code, denied = self.invoke(*self.args(name))
                self.assertEqual((code, denied.get("status")), (4, "withheld"), denied)
                trace = json.loads((self.root / name / "scopes.json").read_bytes())
                self.assertEqual(trace["diagnostics"][child_path], "MAVEN_DEFAULT_LAYOUT_UNPROVED")
                self.assertFalse((self.root / name / "decision-wire.json").exists())
        literal = parent.replace("${ordinary.sources}", "./src/main/java")
        self.extend_checkout({root_path: literal, child_path: child})
        code, result = self.invoke(*self.args("literal-default"))
        self.assertEqual((code, result.get("status")), (0, "prepared"), result)

    def test_gitlinks_and_symlinks_get_dispositions_without_body_admission(self):
        def git(*args, data=None):
            return subprocess.check_output(["git", "-C", self.checkout_path, *args], input=data).decode().strip()

        link = "pointer.go"
        raw = b"tooling/run.go"
        (self.checkout_path / link).write_bytes(raw)
        git("config", "core.symlinks", "false")
        oid = git("hash-object", "-w", "--stdin", data=raw)
        git("update-index", "--add", "--cacheinfo", f"120000,{oid},{link}")
        git("update-index", "--add", "--cacheinfo", f"160000,{self.commit},external")
        git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "Nonregular paths")
        self.commit = git("rev-parse", "HEAD")
        code, result = self.invoke(*self.args("metadata"))
        self.assertEqual((code, result.get("status")), (0, "prepared"), result)
        inventory = json.loads((self.root / "metadata/inventory.json").read_bytes())
        self.assertEqual({name: (inventory[name]["mode"], inventory[name]["state"], inventory[name]["adapterAdmitted"])
                          for name in (link, "external")}, {link: ("120000", "excluded", False),
                                                            "external": ("160000", "excluded", False)})

    def test_external_enrollment_rejects_wrong_source_and_launch_before_single_attempt(self):
        code, result = self.invoke(*self.args("prep"))
        self.assertEqual((code, result.get("status")), (0, "prepared"), result)
        authority = self.root / "authority.json"
        launch = self.root / "launch.json"
        approved = json.loads((self.root / "prep/admission-template.json").read_bytes())
        frozen = _encode(approved)
        authority.write_bytes(frozen)
        grant = sha256(frozen).hexdigest()
        launch_record = {"schemaVersion": "kge-agent-task-ollama-launch/1", "admissionSha256": grant,
                         "port": 12345, "runnerPort": 12346, "daemonPid": 4000, "runnerPid": 4001,
                         "modelStore": str(self.root / "store"), "installedWrapper": str(self.root / "wrapper"),
                         "beforeLaunch": {"ramFreeMiB": 2000, "vramFreeMiB": 4800}}

        def args(name):
            return (*self.args(name), "--ollama-admission", authority,
                    "--ollama-admission-sha256", sha256(authority.read_bytes()).hexdigest(), "--ollama-launch", launch,
                    "--ollama-launch-sha256", sha256(launch.read_bytes()).hexdigest())

        launch.write_bytes(_encode({**launch_record, "admissionSha256": "0" * 64}))
        with patch.object(task_ollama.LivePeer, "receive") as send:
            self.assertEqual(self.invoke(*args("swapped-launch"))[1]["error"], "TASK_OLLAMA_LAUNCH_DENIED")
            launch.write_bytes(_encode(launch_record))
            approved["binding"]["tree"] = "0" * 40
            authority.write_bytes(_encode(approved))
            self.assertEqual(self.invoke(*args("wrong-tree"))[1]["error"], "MIXED_ADMISSION_SCOPE_DENIED")
            changed_objective = _encode({**json.loads(frozen), "objective": "Prioritize the smaller source volume."})
            authority.write_bytes(changed_objective)
            launch.write_bytes(_encode({**launch_record, "admissionSha256": sha256(changed_objective).hexdigest()}))
            self.assertEqual(self.invoke(*args("wrong-objective"))[1]["error"], "MIXED_ADMISSION_SCOPE_DENIED")
            send.assert_not_called()
        self.assertFalse((self.root / "mixed-repository-live-claims").exists())
        authority.write_bytes(frozen)
        launch.write_bytes(_encode(launch_record))
        posts = []

        def transport(provider, route, deadline, payload, **callbacks):
            self.assertEqual(route, "/api/generate")
            callbacks["capture"]("request", json.dumps(payload, ensure_ascii=True, allow_nan=False).encode("ascii"), None)
            callbacks["authorize"]()
            packet = json.loads(payload["prompt"].split("<|start_header_id|>user<|end_header_id|>\n\n")[1]
                                .split("<|eot_id|>")[0])
            posts.append(packet)
            outer = {"model": provider.model, "done": True, "done_reason": "stop", "prompt_eval_count": 170,
                     "eval_count": 32, "response": json.dumps({"request": packet["request"], "choice": packet["choices"][1]})}
            callbacks["capture"]("response", _encode(outer), 200)
            return outer

        with (patch.object(task_ollama.LivePeer, "_runtime"), patch.object(task_ollama.Launch, "verify"),
              patch.object(task_ollama.reader, "_authorize_write"), patch.object(task_ollama.reader, "_check_loaded"),
              patch("kge_v5.providers.model_ollama.OllamaProvider._request", new=transport)):
            code, result = self.invoke(*args("controlled"))
            self.assertEqual((code, result.get("status"), result.get("decisionActor")), (0, "completed", "model"), result)
            self.assertEqual(result["children"][0]["lane"], "java")
            code, result = self.invoke(*args("repeat"))
            self.assertEqual((code, result.get("status"), len(posts)), (4, "unavailable", 1), result)
