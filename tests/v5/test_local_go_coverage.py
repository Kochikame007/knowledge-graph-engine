"""Synthetic profile, package, inventory and default-compatibility controls."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from kge_v5.local_go import build_profile, bundle, proof
from kge_v5.sources.registry import RegistryError


class GoCoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.parser = proof.parser()
        except RegistryError as error:
            raise unittest.SkipTest(error.code) from None

    def extract(self, files, *, profile=build_profile.Profile(), manifests=None):
        audit = {}
        result = proof.analyze(files, manifests or {"go.mod": b"module demo.test/root\n"}, {}, self.parser,
                               profile=profile, audit=audit)
        bodies, definitions, calls, outcomes, _, _, _, witnesses = result
        graph, proved, _ = bundle.build("demo.test/root", "1" * 40, bodies, definitions, calls, witnesses)
        bundle.validate(graph, files=bodies, proven=proved)
        texts = {(definitions[left].path, definitions[left].display, definitions[right].path, definitions[right].display)
                 for left, right, _, _ in calls}
        return graph, texts, outcomes, audit

    def test_tests_use_distinct_authority_and_keep_legacy_edges(self):
        files = {
            "lib/main.go": (b"package lib\nfunc Call(){ Public() }\n"
                            b"func Public() {}\nfunc Ordinary(){ TestOnly() }\n"),
            "lib/native_test.go": b"package lib\nfunc TestOnly() {}\nfunc Exercise(){ TestOnly(); Public() }\n",
            "lib/external_test.go": (b'package lib_test\nimport p "demo.test/root/lib"\n'
                                     b"func TestOnly() {}\nfunc Exercise(){ TestOnly(); p.Public(); p.TestOnly() }\n"),
        }
        old, legacy_calls, _, _ = self.extract(files)
        graph, calls, _, audit = self.extract(files, profile=build_profile.Profile(tests=True))
        self.assertEqual(legacy_calls, {("lib/main.go", "Call", "lib/main.go", "Public")})
        self.assertEqual(calls, legacy_calls | {
            ("lib/native_test.go", "Exercise", "lib/native_test.go", "TestOnly"),
            ("lib/native_test.go", "Exercise", "lib/main.go", "Public"),
            ("lib/external_test.go", "Exercise", "lib/external_test.go", "TestOnly"),
            ("lib/external_test.go", "Exercise", "lib/main.go", "Public"),
        })
        self.assertEqual(audit["lib/native_test.go"]["packageContext"], "internal_test")
        self.assertEqual(audit["lib/external_test.go"]["packageContext"], "external_test")
        self.assertEqual(audit["lib/external_test.go"]["callOutcomes"]["test_only_cross_package"], 1)
        for group in ("nodes", "edges", "evidence"):
            self.assertLessEqual({row["id"]: row for row in old[group]}.items(),
                                 {row["id"]: row for row in graph[group]}.items())
        wrong = {**files, "lib/wrong_test.go": b"package unrelated_test\nfunc Exercise(){ Exercise() }\n"}
        _, calls, _, audit = self.extract(wrong, profile=build_profile.Profile(tests=True))
        self.assertEqual(calls, legacy_calls)
        self.assertEqual(audit["lib/wrong_test.go"]["packageContext"], "unproved_test_context")

    def test_profiles_select_compatible_filename_and_comment_sets(self):
        files = {
            "main.go": b"package demo\nfunc Start(){ Finish() }\n",
            "finish_linux_amd64.go": b"package demo\nfunc Finish() {}\n",
            "finish_windows.go": b"package demo\nfunc Finish() {}\n",
            "fast.go": b"//go:build fast && go1.24\n// +build fast,go1.24\n\npackage demo\nfunc Mode() {}\n",
            "slow.go": b"//go:build !fast || !go1.24\n\npackage demo\nfunc Mode() {}\n",
            "tool.go": b"//go:build goexperiment.future\n\npackage extra\nfunc Tool() {}\n",
        }
        linux = build_profile.Profile.from_args("linux/amd64", "1.24", ["fast"], False, False)
        windows = build_profile.Profile.from_args("windows/amd64", "1.23", ["fast"], False, False)
        for config, target, selected, other in ((linux, "linux_amd64", "fast", "slow"),
                                                (windows, "windows", "slow", "fast")):
            ordinary = {path: data for path, data in files.items() if path != "tool.go"}
            graph, calls, state, _ = self.extract(ordinary, profile=config)
            self.assertIn(("main.go", "Start", f"finish_{target}.go", "Finish"), calls)
            self.assertEqual(state[f"{selected}.go"], "parsed")
            self.assertEqual(state[f"{other}.go"], "build_profile_excluded")
            self.assertEqual(sum(node.get("name") == "Finish" for node in graph["nodes"]), 1)
        for bad_header in (files["tool.go"], b"//go:build fast\n// +build linux\n\npackage demo\n"):
            _, calls, state, _ = self.extract({**files, "tool.go": bad_header}, profile=linux)
            self.assertFalse(calls)
            self.assertEqual(state["tool.go"], "unsupported_build_constraint")
        overlapping = {path: data for path, data in files.items() if path != "tool.go"}
        overlapping["alternate_amd64.go"] = b"package demo\nfunc Finish() {}\n"
        graph, calls, _, audit = self.extract(overlapping, profile=linux)
        self.assertFalse(calls)
        self.assertFalse(any(node.get("name") == "Finish" for node in graph["nodes"]))
        self.assertEqual(audit["alternate_amd64.go"]["definitionOutcomes"]["ambiguous_declaration"], 1)
        with self.assertRaisesRegex(RegistryError, "INVALID_GO_BUILD_PROFILE"):
            build_profile.Profile.from_args("linux/amd64", "1.24", ["amd64.v3"], False, False)

    def test_ordinary_cli_intakes_examples_and_reconciles_unique_paths(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            checkout = root / "source"
            checkout.mkdir()

            def git(*args):
                return subprocess.check_output(["git", "-C", str(checkout), *args], stderr=subprocess.DEVNULL)

            files = {
                "go.mod": "module demo.test/root\n",
                "main.go": "package root\nfunc Root() {}\n",
                "_examples/app/go.mod": "module demo.test/example\n",
                "_examples/app/main.go": ('package example\nimport tool "demo.test/example/pkg"\n'
                                          "func Entry(){ tool.Run() }\n"),
                "_examples/app/pkg/target.go": "package worker\nfunc Run() {}\n",
                "_examples/app/pkg/target_test.go": "package worker\nfunc Exercise(){ Run() }\n",
                "_examples/app/pkg/target_linux.go": "package worker\nfunc Select() {}\n",
                "_examples/app/pkg/target_windows.go": "package worker\nfunc Select() {}\n",
                "_examples/app/broken/go.mod": "go 1.24\n",
                "_examples/app/broken/main.go": "package example\nfunc Entry(){ Next() }\nfunc Next() {}\n",
                "README.md": "non-Go metadata only\n",
            }
            git("init", "-q", "--template=")
            for name, data in files.items():
                path = checkout / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data.encode())
            git("add", ".")
            git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.test", "commit", "-qm", "coverage")
            cli = [sys.executable, "-B", "-m", "kge_v5", "go-graph"]
            for os in ("linux", "windows"):
                subprocess.run([*cli, "build", "--checkout", str(checkout), "--output", str(root/os),
                                "--include-examples", "--include-tests", "--target", f"{os}/amd64",
                                "--go-release", "1.24"], check=True, stdout=subprocess.DEVNULL)
            first, second = [root/os/"summary.json" for os in ("linux", "windows")]
            rows = json.loads(first.read_bytes())["coverage"]["pathCoverage"]
            self.assertEqual(len(rows), 11)
            self.assertEqual(rows["_examples/app/main.go"]["module"], "demo.test/example")
            self.assertEqual(rows["_examples/app/main.go"]["provedCalls"], 1)
            self.assertEqual(rows["_examples/app/pkg/target_test.go"]["category"], "example_test")
            self.assertEqual(rows["_examples/app/pkg/target_test.go"]["provedCalls"], 1)
            self.assertEqual(rows["_examples/app/broken/main.go"]["callOutcomes"], {"unproved_example_module": 1})
            self.assertEqual(rows["README.md"]["category"], "non_go")
            self.assertFalse(rows["README.md"]["admitted"])
            union = json.loads(subprocess.check_output([*cli, "coverage-union", str(first), str(second)]))
            self.assertEqual(union["uniqueCounts"]["example"]["represented"], 5)
            self.assertTrue(union["uniquePaths"]["_examples/app/pkg/target_windows.go"]["represented"])
            self.assertTrue(union["uniquePaths"]["_examples/app/pkg/target_linux.go"]["represented"])
            self.assertEqual(git("status", "--porcelain"), b"")


if __name__ == "__main__":
    unittest.main()
