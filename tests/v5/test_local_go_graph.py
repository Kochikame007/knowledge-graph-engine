"""Focused controls for the standalone Go source graph."""

from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from kge_v5.graph.query import TraversalBudget
from kge_v5.local_go import bundle, proof, source
from kge_v5.sources.registry import RegistryError


class LocalGoGraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            proof.parser()
        except RegistryError as error:
            raise unittest.SkipTest(error.code) from None

    def acquire(self, files):
        return proof.analyze(files, {"go.mod": b"module example.test/probe\n"}, {}, proof.parser())

    def test_concrete_receiver_same_package_and_module_import(self):
        result = self.acquire({
            "sample.go": b"""package sample
import shelf "example.test/probe/lib"
type A struct{}
type B struct{}
func (a *A) Left() {
    a.Right()
    Helper()
    shelf.Exported()
}
func (a *A) Right() {}
func (b *B) Right() {}
func Helper() {}
""",
            "lib/target.go": b"package actualname\nfunc Exported() {}\n",
        })
        _, definitions, calls, _, _, counts, *_ = result
        names = {(definitions[left].display, definitions[right].display) for left, right, _, _ in calls}
        self.assertEqual(names, {("(*A).Left", "(*A).Right"), ("(*A).Left", "Helper"),
                                 ("(*A).Left", "Exported")})
        self.assertEqual(len(calls), 3)
        self.assertEqual(sum(value for reason, value in counts.items() if reason.startswith("proved_")), 3)

    def test_shadowing_ambiguity_and_incomplete_packages(self):
        cases = {
            "parameter": b"func Entry(Pick func()) { Pick() }\n",
            "short_declaration": b"func Entry() { Pick := func(){}; Pick() }\n",
            "range": b"func Entry(list []func()) { for _, Pick := range list { Pick() } }\n",
            "type_switch": b"func Entry(v any) { switch Pick := v.(type) { case func(): Pick() } }\n",
            "select_receive": b"func Entry(ch chan func()) { select { case Pick := <-ch: Pick() } }\n",
            "closure": b"func Entry() { _ = func(){ Pick() } }\n",
            "named_result": b"func Entry() (Pick func()) { Pick(); return }\n",
            "dot_import": b'import . "unrelated.test/ext"\nfunc Entry() { Pick() }\n',
        }
        for name, code in cases.items():
            with self.subTest(name=name):
                _, _, calls, _, _, counts, *_ = self.acquire({
                    "entry.go": b"package sample\n" + code,
                    "target.go": b"package sample\nfunc Pick() {}\n",
                })
                self.assertFalse(calls)
                self.assertTrue(counts)
        head = b"package sample\nfunc Entry() { Pick() }\nfunc Pick() {}\n"
        for file, other, reason in [
            ("another.go", b"package sample\nfunc Pick() {}\n", "missing_or_ambiguous_declaration"),
            ("option_linux.go", b"package sample\nfunc Pick() {}\n", "variant_binding_overlap"),
            ("tagged.go", b"//go:build custom\n\npackage sample\nfunc Entry() {}\n", "variant_binding_overlap"),
            ("broken_linux.go", b"package sample\nfunc ", "incomplete_package"),
            ("mixed_linux.go", b"package other\n", "incomplete_package"),
            ("cgo.go", b'package sample\nimport "C"\n', "incomplete_package"),
            ("cgo_linux.go", b'package sample\nimport "C"\n', "incomplete_package"),
            ("escaped_linux.go", b'package sample\nimport "\\x43"\n', "incomplete_package"),
            ("broken.go", b"package sample\nfunc ", "incomplete_package"),
        ]:
            with self.subTest(file=file):
                result = self.acquire({"entry.go": head, file: other})
                self.assertFalse(result[2])
                self.assertEqual(result[5][reason], 1)
        result = self.acquire({"entry.go": head, "other_test.go": b"package sample\nfunc Pick() {}\n"})
        self.assertEqual(len(result[2]), 1)
        self.assertEqual(result[3]["other_test.go"], "test_file")

    def test_build_variants_only_withhold_relevant_bindings(self):
        ordinary = {
            "entry.go": b"""package sample
import other "example.test/probe/lib"
type Item struct{}
type Different struct{}
func (a *Item) Entry() { a.Pick(); other.Use() }
func (a *Item) Pick() {}
""",
            "lib/provider.go": b"package provider\nfunc Use() {}\n",
        }
        variant = b"//go:build custom\n\npackage sample\n"
        alternate = {
            "option.go": variant + b"func (a *Different) Pick() {}\nfunc Optional() {}\n",
            "option_windows.go": b"package sample\nfunc (a *Different) Other() {}\n",
            "lib/option.go": b"//go:build custom\n\npackage provider\nvar unrelated = 1\n",
        }
        parsed, definitions, calls, dispositions, _, counts, *_ = self.acquire({**ordinary, **alternate})
        self.assertEqual(parsed.keys(), ordinary.keys())
        self.assertEqual({key[-1] for key in definitions}, {"Entry", "Pick", "Use"})
        self.assertEqual(len(calls), 2)
        self.assertEqual(counts, {"proved_concrete_receiver": 1, "proved_module_import": 1})
        self.assertTrue(all(dispositions[path] == "build_conditional_inventoried" for path in alternate))
        for path, content, expected in (
            ("option.go", variant + b"var other int\n", {"proved_concrete_receiver": 1, "variant_binding_overlap": 1}),
            ("option.go", variant + b"type Item = Different\n", {"variant_binding_overlap": 2}),
            ("option.go", variant + b"func (*Item) Pick() {}\n",
             {"proved_module_import": 1, "variant_binding_overlap": 1}),
            ("lib/provider_linux.go", b"package provider\nfunc Use() {}\n",
             {"proved_concrete_receiver": 1, "variant_binding_overlap": 1}),
            ("option.go", variant + b"//go:linkname local other.symbol\nfunc local() {}\n",
             {"incomplete_package": 2}),
        ):
            with self.subTest(path=path, expected=expected):
                result = self.acquire({**ordinary, path: content})
                self.assertEqual(result[5], expected)
        for skipped in ("blob_budget", "nonregular_git_entry"):
            result = proof.analyze(ordinary, {"go.mod": b"module example.test/probe\n"},
                                   {"option_linux.go": skipped}, proof.parser())
            self.assertEqual(result[5], {"incomplete_package": 2})

    def test_no_same_name_receiver_substitution(self):
        result = self.acquire({"entry.go": b"""package sample
type A struct{}
type B struct{}
func (a *A) Left() { a.Right() }
func (b *B) Right() {}
"""})
        self.assertFalse(result[2])
        self.assertEqual(result[5]["missing_or_ambiguous_declaration"], 1)

    def test_explicit_field_dispatch_and_exact_declaration_witnesses(self):
        sources = {
            "call.go": b"package sample\nfunc (r *Cabinet) Dispatch() { r.drawer.Send() }\n",
            "types.go": (b"package sample\ntype Cabinet struct {\n drawer *Drawer\n}\n"
                         b"type Drawer struct{}\ntype Other struct{}\n"),
            "methods.go": (b"package sample\nfunc (d *Drawer) Send() {}\nfunc (d *Other) Send() {}\n"),
            "optional_linux.go": b"package sample\nfunc (d *Other) Optional() {}\n",
        }
        files, definitions, calls, _, _, count, _, witnesses = self.acquire(sources)
        self.assertEqual(count, {"proved_concrete_field_receiver": 1})
        source_key, target_key, _, _ = calls[0]
        self.assertEqual((definitions[source_key].display, definitions[target_key].display),
                         ("(*Cabinet).Dispatch", "(*Drawer).Send"))
        document, proved, field_witnesses = bundle.build("sample", "1" * 40, files, definitions, calls, witnesses)
        bundle.validate(document, files=files, proven=proved)
        edge, = [edge for edge in document["edges"] if edge["type"] == "CALLS"]
        details, = field_witnesses[edge["id"]]
        self.assertEqual(details["fieldDeclaration"], {"path": "types.go", "startLine": 3, "endLine": 3,
                         "sha256": sha256(b" drawer *Drawer\n").hexdigest()})
        self.assertEqual(details["concreteTypeDeclaration"]["sha256"], sha256(b"type Drawer struct{}\n").hexdigest())
        for seed, direction in ((edge["from"], "outgoing"), (edge["to"], "incoming")):
            result = bundle.traverse(document, seed, direction=direction, relation="CALLS")
            self.assertEqual(result["edges"][0]["edge"], edge)

    def test_explicit_field_dispatch_withholds_uncertain_authority(self):
        declarations = b"type Bin struct { inner *Channel }\ntype Channel struct{}\n"
        methods = b"func (c *Channel) Deliver() {}\n"
        header = b"func (b *Bin) Start() { "
        invocation = b"b.inner.Deliver()"
        for reason, types, implementation, body in [
            ("unproved_explicit_field", declarations.replace(b"inner *Channel", b"*Channel"), methods, invocation),
            ("unproved_explicit_field", declarations.replace(b"inner *Channel", b"inner *Channel; inner *Channel"),
             methods, invocation),
            ("unproved_field_type", declarations.replace(b"struct{}\n", b"interface { Deliver() }\n"),
             b"", invocation),
            ("unproved_field_type", declarations.replace(b"inner *Channel", b"inner *Unknown"), methods, invocation),
            ("missing_or_ambiguous_declaration", declarations + b"type Spare struct{}\n",
             b"func (s *Spare) Deliver() {}\n", invocation),
            ("missing_or_ambiguous_declaration", declarations, methods * 2, invocation),
            ("unproved_field_lexical_binding", declarations, methods, b"b := &Bin{}; " + invocation),
            ("unproved_field_receiver_stability", declarations, methods, b"b = &Bin{}; " + invocation),
            ("unproved_field_receiver_stability", declarations, methods, b"b.inner = &Channel{}; " + invocation),
            ("unproved_field_receiver_stability", declarations, methods,
             b"slot := &b.inner; *slot = &Channel{}; " + invocation),
            ("unproved_field_receiver_stability", declarations, methods,
             b"for { " + invocation + b"; b.inner = &Channel{} }"),
        ]:
            with self.subTest(reason=reason, source=body):
                result = self.acquire({"entry.go": b"package sample\n" + types + implementation + header + body + b" }\n"})
                self.assertFalse(result[2])
                self.assertEqual(result[5][reason], 1)
        ordinary = {"entry.go": b"package sample\n" + declarations + methods + header
                    + invocation + b"; b.inner = &Channel{} }\n"}
        self.assertEqual(self.acquire(ordinary)[5], {"proved_concrete_field_receiver": 1})
        for competitor in (b"type Bin struct{}\n", b"type Channel struct{}\n", methods):
            result = self.acquire({**ordinary, "variant_linux.go": b"package sample\n" + competitor})
            self.assertEqual(result[5], {"variant_binding_overlap": 1})
        for reason in ("blob_budget", "nonregular_git_entry"):
            result = proof.analyze(ordinary, {}, {"unknown_linux.go": reason}, proof.parser())
            self.assertEqual(result[5], {"incomplete_package": 1})

    def test_field_effect_in_returning_sibling_arm_is_unreachable(self):
        declarations = b"""package sample
type Locker struct { parcel *Parcel }
type Parcel struct{}
func (p *Parcel) Unload() {}
func (l *Locker) Check() bool { return false }
func (l *Locker) Inspect() *Parcel { return nil }
"""
        later = b"l.parcel.Unload()"
        cases = (
            ("terminal if arm", b"if flag { l.Inspect().Unload(); return }; " + later, True),
            ("terminal else arm", b"if flag {} else { l.Check(); return }; " + later, True),
            ("terminal write", b"if flag { l.parcel = &Parcel{}; return }; " + later, True),
            ("branch falls through", b"if flag { l.Inspect().Unload() }; " + later, False),
            ("conditional return", b"if flag { l.Check(); if other { return } }; " + later, False),
            ("initializer effect", b"if _ = l.Check(); flag { return }; " + later, False),
            ("condition effect", b"if l.Check() { return }; " + later, False),
            ("effect on the call path", b"if flag { l.Check(); " + later + b"; return }", False),
            ("later reaching effect", b"if flag { l.Check(); return }; l.parcel = &Parcel{}; " + later, False),
            ("opposite arm falls through", b"if flag { return } else { l.Check() }; " + later, False),
            ("both arms terminate", b"if flag { l.Check(); return } else { return }; " + later, False),
            ("loop", b"for other { if flag { l.Check(); return }; " + later + b" }", False),
            ("labeled statement", b"if flag { l.Check(); return }; goto finish; finish: " + later, False),
        )
        for description, body, proved in cases:
            with self.subTest(description=description):
                sources = {"locker.go": declarations + b"func (l *Locker) Open(flag, other bool) { " + body + b" }\n"}
                _, _, calls, _, _, outcomes, _, witnesses = self.acquire(sources)
                reason = "proved_concrete_field_receiver" if proved else "unproved_field_receiver_stability"
                self.assertEqual(outcomes[reason], 1)
                fields = [row for row in calls if row[3] == "proved_concrete_field_receiver"]
                self.assertEqual(len(fields), int(proved))
                self.assertEqual(len(witnesses), int(proved))

    def test_bundle_validation_and_bounded_lookup(self):
        files, definitions, calls, *_ = self.acquire({
            "main.go": b"package sample\r\nfunc Entry() { Pick() }\r\nfunc Pick() {}",
        })
        document, proven, _ = bundle.build("example.test/probe", "1" * 40, files, definitions, calls)
        bundle.validate(document, files=files, proven=proven)
        edge, = [edge for edge in document["edges"] if edge["type"] == "CALLS"]
        outgoing = bundle.traverse(document, edge["from"], direction="outgoing", relation="CALLS")
        incoming = bundle.traverse(document, edge["to"], direction="incoming", relation="CALLS")
        self.assertEqual(outgoing["edges"][0]["edge"], incoming["edges"][0]["edge"])
        self.assertEqual(outgoing["edges"][0]["citation"]["sha256"],
                         sha256(b"func Entry() { Pick() }\r\n").hexdigest())
        self.assertEqual(bundle.traverse(document, edge["to"], direction="outgoing", relation="CALLS")["status"],
                         "no_match")
        self.assertEqual(bundle.traverse(document, "sym:unknown", direction="both")["status"], "unknown")
        self.assertEqual(bundle.traverse(document, edge["from"], direction="both", relation="CALLS",
                                         budget=TraversalBudget(depth=0))["status"], "truncated")
        tampered = deepcopy(document)
        tampered["evidence"][0]["sha256"] = "a" * 64
        with self.assertRaisesRegex(RegistryError, "GO_GRAPH_CITATION_MISMATCH"):
            bundle.validate(tampered, files=files, proven=proven)
        with self.assertRaisesRegex(RegistryError, "GO_GRAPH_CALL_NOT_PROVED"):
            bundle.validate(document, files=files, proven=set())

    def test_github_intake_validation_and_clone_parameters(self):
        url, name = source.github_url("https://github.com/team/demo/")
        self.assertEqual((url, name), ("https://github.com/team/demo.git", "demo"))
        for invalid in ("https://github.com.evil.test/team/demo", "https://auth@github.com/team/demo",
                        "https://github.com/team/demo?ref=main", "https://github.com/team/%2e%2e",
                        "https://github.com/team/..", "https://github.com/team/demo.git/info",
                        "http://github.com/team/demo", "file:///repo"):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(RegistryError, "INVALID_GITHUB_URL"):
                source.github_url(invalid)
        with (TemporaryDirectory() as scratch, patch.object(source.subprocess, "run") as invocation,
              patch.dict(os.environ, {"GIT_TRACE": "1", "NETRC": "user-netrc"})):
            source._clone(url, Path(scratch) / "checkout")
        arguments, kwargs = invocation.call_args
        self.assertIn("--no-checkout", arguments[0])
        self.assertIn("--no-recurse-submodules", arguments[0])
        self.assertIn("credential.helper=", arguments[0])
        self.assertEqual(arguments[0][-2], url)
        self.assertNotIn("GIT_TRACE", kwargs["env"])
        self.assertNotEqual(kwargs["env"]["NETRC"], "user-netrc")
        self.assertEqual(kwargs["env"]["GIT_TERMINAL_PROMPT"], "0")
        with (patch.object(source, "_public_git") as public_git, patch.object(source, "_git") as git,
              patch.object(source, "_revision", return_value="1" * 40)):
            source._clone(url, Path("test-state/checkout"), "1" * 40)
        self.assertEqual([row.args[1] for row in public_git.call_args_list], ["init", "fetch"])
        self.assertEqual(public_git.call_args.args[-2:], (url, "1" * 40))
        self.assertEqual(git.call_args.args[1:], ("update-ref", "--no-deref", "HEAD", "1" * 40))
        with (patch.object(source, "_public_git"), patch.object(source, "_git") as git,
              patch.object(source, "_revision", return_value="2" * 40)):
            with self.assertRaisesRegex(RegistryError, "REVISION_UNAVAILABLE"):
                source._clone(url, Path("test-state/checkout"), "1" * 40)
        self.assertEqual(git.call_count, 1)

    def test_normal_cli_pins_only_git_and_viewer_uses_same_bundle(self):
        def git(root, *args):
            return subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.DEVNULL)

        def cli(*args):
            return subprocess.run([sys.executable, "-B", "-m", "kge_v5", "go-graph", *map(str, args)],
                                  capture_output=True, text=True, check=False)

        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            checkout = root / "source"
            checkout.mkdir()
            git(checkout, "init", "-q", "--template=")
            (checkout / "go.mod").write_bytes(b"module example.test/probe\n")
            go = checkout / "main.go"
            go.write_bytes(b"package sample\nfunc Entry() { Pick() }\nfunc Pick() {}\n")
            git(checkout, "add", "--", "go.mod", "main.go")
            git(checkout, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.test",
                "commit", "-qm", "fixture")
            go.write_bytes(b"package changed\n")
            (checkout / "untracked.go").write_bytes(b"package unrelated\n")
            status = git(checkout, "status", "--porcelain")
            output, repeat = root / "out", root / "repeat"
            output.mkdir()
            commit = git(checkout, "rev-parse", "HEAD").decode().strip()
            built = cli("build", "--checkout", checkout, "--commit", commit, "--output", output)
            self.assertEqual(built.returncode, 0, built.stderr)
            record = json.loads(built.stdout)
            self.assertEqual(record["snapshot"]["commit"], commit)
            self.assertEqual(record["tree"], git(checkout, "rev-parse", "HEAD^{tree}").decode().strip())
            self.assertEqual(git(checkout, "status", "--porcelain"), status)
            self.assertEqual(go.read_bytes(), b"package changed\n")
            repeated = cli("build", "--checkout", checkout, "--output", repeat)
            self.assertEqual(repeated.returncode, 0, repeated.stderr)
            for name in ("bundle.json", "declarations.json", "summary.json", "viewer.html"):
                self.assertEqual((output / name).read_bytes(), (repeat / name).read_bytes())
            # Exercise the exact fetch plumbing against an owned local transport.
            # The public URL checks and hardening above cover the HTTPS wiring.
            pinned = root / "pinned-fetch"

            def fixture_transport(directory, *arguments):
                arguments = tuple(checkout.as_uri() if item == "https://github.com/team/demo.git" else item
                                  for item in arguments)
                subprocess.run(["git", *arguments], cwd=directory, env=source._git_environment(),
                               capture_output=True, check=True)

            with patch.object(source, "_public_git", side_effect=fixture_transport):
                source._clone("https://github.com/team/demo.git", pinned, commit)
            self.assertEqual(source._snapshot(pinned, "demo", "https://github.com/team/demo.git", commit)[:2],
                             (commit, record["tree"]))
            refused = cli("build", "--checkout", checkout, "--output", checkout / "out")
            self.assertEqual(json.loads(refused.stderr)["error"], "OUTPUT_WITHIN_SOURCE")
            self.assertFalse((checkout / "out").exists())
            refused = cli("build", "--checkout", checkout, "--output", output)
            self.assertEqual(json.loads(refused.stderr)["error"], "OUTPUT_NOT_EMPTY")
            refused = cli("build", "--checkout", checkout, "--commit", "1" * 40, "--output", root / "bad")
            self.assertEqual(json.loads(refused.stderr)["error"], "REVISION_UNAVAILABLE")
            self.assertFalse((root / "bad").exists())
            checkout.rename(root / "detached")
            artifact = output / "bundle.json"
            document = json.loads(artifact.read_bytes())
            viewer = (output / "viewer.html").read_text(encoding="utf-8").split('type="application/json">')[1].split("</script>")[0]
            shown = json.loads(viewer)
            self.assertEqual(shown, {"bundle": document, "revision": record["revision"], "tree": record["tree"],
                                     "profile": record["coverage"]["profile"],
                                     "declarations": json.loads((output / "declarations.json").read_bytes())})
            for node in document["nodes"]:
                result = cli("traverse", artifact, node["id"], "--direction", "both")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout)["revision"], record["revision"])


if __name__ == "__main__":
    unittest.main()
