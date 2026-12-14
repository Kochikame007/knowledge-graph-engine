import unittest

from kge_v5.proof.adaptive_verification import NATIVE_VERIFIER, _grpc_bindings, _witness_key
from kge_v5.graph.reconcile import _assertion
from kge_v5.semantic import project_review
from kge_v5.proof.source_witness import SourceProof


ENTRY = """const paths = require('path');
const Worker = require('./worker');
const root = paths.join(__dirname, 'idl');
const worker = new Worker(root);
worker.listen();
"""
SERVER = """const paths = require('path');
const grpc = require('@grpc/grpc-js');
const descriptor = require('@grpc/proto-loader');
class Bridge {
  constructor(root) {
    this.packages = { core: this.load(paths.join(root, 'work.proto')) };
    this.server = new grpc.Server();
    this.register(root);
  }
  static handleJob(call, callback) {
    callback(null, {});
  }
  static helper(call, callback) {
    callback(null, {});
  }
  register(root) {
    const api = this.packages.core.depot.rpc;
    this.server.addService(api.Worker.service, { deliver: Bridge.handleJob.bind(this) });
  }
  load(file) {
    const definition = descriptor.loadSync(file);
    return grpc.loadPackageDefinition(definition);
  }
  listen() {}
}
module.exports = Bridge;
"""
PROTO = """syntax = "proto3";
package depot.rpc;
service Worker { rpc Deliver(Parcel) returns (Receipt); }
message Parcel { Label id = 1; }
message Label { string value = 1; }
message Receipt { bool ok = 1; }
"""
SERVICE = {"namespace": "depot.rpc", "name": "Worker", "version": "", "operation": "Deliver"}


def doc(key, path, text, *, line=None):
    return {"evidenceId": key, "path": path, "text": text, "startLine": line, "endLine": line}


def fixture(*, entry=ENTRY, server=SERVER, local=PROTO, shared=PROTO, symbol="Bridge.handleJob"):
    anchor, = [(line, text) for line, text in enumerate(server.splitlines(), 1)
               if f"static {symbol.split('.')[1]}(" in text]
    documents = [doc("entry", "worker/boot.js", entry), doc("server", "worker/worker.js", server),
                 doc("anchor", "worker/worker.js", anchor[1], line=anchor[0]),
                 doc("local", "worker/idl/work.proto", local), doc("shared", "idl/work.proto", shared)]
    implementation = {"kind": "implementation", "attributes": {**SERVICE, "symbol": symbol}, "occurrence": 0,
                      "anchorEvidenceId": "anchor", "evidenceIds": ["entry", "server", "anchor", "local"]}
    operation = {"kind": "operation", "attributes": SERVICE, "occurrence": 0,
                 "anchorEvidenceId": "shared", "evidenceIds": ["shared"]}
    return documents, implementation, operation


def bind(documents, *witnesses):
    keys = {_witness_key(witness): str(index) for index, witness in enumerate(witnesses)}
    return _grpc_bindings(documents, witnesses, {key: {NATIVE_VERIFIER} for key in keys}, keys)


class StaticNodeGrpcProofTests(unittest.TestCase):
    def test_independent_occurrences_join_with_explicit_differently_named_handler(self):
        server = SERVER.replace("constructor(root) {", "constructor(root) {\n    this.port = root;")
        documents, impl, operation = fixture(server=server, shared="// shared copy\n" + PROTO)
        source = SourceProof(documents)
        self.assertIsNone(source.check(impl))
        self.assertEqual(bind(documents, impl, operation),
                         ({"0": {"operationCandidateId": "1", "localDescriptorPath": "worker/idl/work.proto"}}, {}))

    def test_registration_startup_and_declaration_fail_closed(self):
        call = "    this.server.addService(api.Worker.service, { deliver: Bridge.handleJob.bind(this) });"
        controls = {
            "absent registration": {"server": SERVER.replace(call, "")},
            "commented registration": {"server": SERVER.replace(call, "//" + call)},
            "wrong mapping key": {"server": SERVER.replace("deliver:", "receive:")},
            "wrong registered service": {"server": SERVER.replace("api.Worker.service", "api.Other.service")},
            "duplicate registration": {"server": SERVER.replace(call, call + "\n" + call)},
            "duplicate mapping": {"server": SERVER.replace("deliver:", "deliver: Bridge.helper.bind(this), deliver:")},
            "unbound helper": {"symbol": "Bridge.helper"},
            "dynamic loader": {"server": SERVER.replace("loadSync(file)", "loadSync(process.env.PROTO)")},
            "different loaded path": {"server": SERVER.replace("'work.proto'", "'unrelated.proto'")},
            "missing startup": {"entry": ENTRY.replace("worker.listen();", "")},
            "wrong startup import": {"entry": ENTRY.replace("'./worker'", "'./helper'")},
            "conditional export": {"server": SERVER.replace("module.exports", "if (false) module.exports")},
            "rewritten handler": {"server": SERVER + "Bridge.handleJob = Bridge.helper;\n"},
            "rewritten through alias": {"server": SERVER + "const Exported = Bridge; Exported.handleJob = other;"},
            "rewritten through property API": {"server": SERVER + "Object.defineProperty(Bridge, 'handleJob', {});"},
            "reassigned descriptor loader": {"server": SERVER + "descriptor.loadSync = other;"},
            "loader acquired through alternate require": {"server": SERVER + "require('@grpc/proto-loader').loadSync = other;"},
            "startup rewrites registration": {"entry": ENTRY.replace("const worker", "Worker.prototype.register = other;\nconst worker")},
            "startup uses a second spelling": {"entry": ENTRY + "require('./worker.js').prototype.register = other;"},
            "startup shadows require": {"entry": "require = substitute;\n" + ENTRY},
            "server shadows require": {"server": "require = substitute;\n" + SERVER},
            "startup replaces module.require": {"entry": "module.require = substitute;\n" + ENTRY},
            "server replaces module.require": {"server": "module.require = substitute;\n" + SERVER},
            "server aliases the module": {"server": "const current = module; current.require = substitute;\n" + SERVER},
            "startup imports the Node module loader": {"entry": "const loader = require('module');\n" + ENTRY},
            "startup imports the prefixed Node module loader": {"entry": 'const loader = require("node:module");\n' + ENTRY},
            "server obtains the builtin loader":
                {"server": "const loader = process.getBuiltinModule('node:module');\n" + SERVER},
            "startup captures another module's loader": {"entry": "const loader = process.mainModule.require;\n" + ENTRY},
            "startup evaluates a loader mutation": {"entry": "eval('module.require = substitute');\n" + ENTRY},
            "startup shadows descriptor root": {"entry": "__dirname = alternate;\n" + ENTRY},
            "constructor shadows registration":
                {"server": SERVER.replace("constructor(root) {", "constructor(root) {\n    this.register = this.listen;")},
            "constructor shadows loader":
                {"server": SERVER.replace("constructor(root) {", "constructor(root) {\n    this.load = this.listen;")},
            "constructor replaces method owner":
                {"server": SERVER.replace("constructor(root) {", "constructor(root) {\n    this.__proto__ = root;")},
            "wrong declaration": {"local": PROTO.replace("rpc Deliver", "rpc Other")},
            "duplicate declaration": {"local": PROTO.replace("; }", "; rpc Deliver(Parcel) returns (Receipt); }", 1)},
        }
        for name, options in controls.items():
            with self.subTest(name=name):
                documents, impl, _ = fixture(**options)
                self.assertIsNotNone(SourceProof(documents).check(impl))

    def test_unsupported_lexical_forms_supply_no_native_witness_or_binding(self):
        controls = (
            {"entry": r"mod\u0075le.require = substitute;" + "\n" + ENTRY},
            {"entry": r"requ\u{69}re = substitute;" + "\n" + ENTRY},
            {"server": SERVER + r"Br\u0069dge.handleJob = Bridge.helper;"},
            {"server": SERVER.replace(".loadSync(", r".load\u0053ync(")},
            {"entry": "const café = 1;\n" + ENTRY},
            {"entry": "// note\u2028module.require = substitute;\n" + ENTRY},
            {"entry": ENTRY.replace("const Worker", "<!-- const Worker")},
            {"server": SERVER.replace("module.exports", "--> module.exports")},
            {"entry": "const note = `text ${module.require = substitute}`;\n" + ENTRY},
            {"entry": r"const note = `text \\${module.require = substitute}`;" + "\n" + ENTRY},
            {"server": SERVER + "const note = `text ${JSON.stringify(module.require)}`;"},
            {"server": SERVER + "const note = `text ${module}`;"},
            {"server": SERVER + "const note = `text ${`inner ${descriptor}`}`;"},
            {"entry": ENTRY + "const expression = /unproved/;"},
        )
        for variant in controls:
            with self.subTest(variant=variant):
                documents, impl, operation = fixture(**variant)
                self.assertIsNotNone(SourceProof(documents).check(impl))
                self.assertEqual(bind(documents, impl, operation), ({}, {}))

    def test_inert_text_and_supported_template_values_preserve_the_binding(self):
        text = r'''// mod\u0075le.require = substitute;
/* requ\u{69}re, <!-- and ${module} are comment text. */
const quoted = "mod\u0075le.require = substitute";
const escaped = `literal \${module.require = substitute}`;
const description = `dollar $ sign and ${quoted}`;
'''
        server = SERVER.replace("callback(null, {});",
                                "callback(null, `${JSON.stringify(call.request)}`);", 1)
        documents, impl, operation = fixture(entry=text + ENTRY, server=server)
        self.assertIsNone(SourceProof(documents).check(impl))
        self.assertIn("0", bind(documents, impl, operation)[0])

    def test_line_terminators_before_loader_operand_supply_no_proof_or_binding(self):
        for terminator in ("\n", "\r\n", "\r", "\u2028", "\u2029"):
            for gap in (terminator, f" /* before{terminator}after */ ", f" // comment{terminator}"):
                with self.subTest(gap=gap):
                    server = SERVER.replace("return grpc.", f"return{gap}grpc.")
                    documents, impl, operation = fixture(server=server)
                    self.assertIsNotNone(SourceProof(documents).check(impl))
                    self.assertEqual(bind(documents, impl, operation), ({}, {}))

    def test_same_line_return_and_continuation_line_breaks_preserve_binding(self):
        for expression in (
            r"return /* inert \n */ grpc.loadPackageDefinition(definition);",
            "return /* same line */ grpc\n      .loadPackageDefinition(\n        definition\n      );",
        ):
            with self.subTest(expression=expression):
                server = SERVER.replace("return grpc.loadPackageDefinition(definition);", expression)
                documents, impl, operation = fixture(server=server)
                self.assertIsNone(SourceProof(documents).check(impl))
                self.assertIn("0", bind(documents, impl, operation)[0])

    def test_module_proof_requires_ordered_reachable_statements(self):
        imports = "const paths = require('path');\nconst Worker = require('./worker');"
        root = "const root = paths.join(__dirname, 'idl');"
        controls = (
            {"entry": "return;\n" + ENTRY},
            {"entry": "return\n" + ENTRY},
            {"entry": "if (process.env.SKIP) { return; }\n" + ENTRY},
            {"entry": "if (process.env.SKIP) { note(); } else { throw Error('stop'); }\n" + ENTRY},
            {"entry": "while (true) { note(); }\n" + ENTRY},
            {"entry": "function halt() { throw Error('stop'); }\nhalt();\n" + ENTRY},
            {"entry": "halt();\n" + ENTRY + "function halt() { return; }"},
            {"entry": ENTRY.replace("worker.listen();", "return;\nworker.listen();")},
            {"entry": ENTRY.replace("worker.listen();", "if (process.env.ENABLE) { worker.listen(); }")},
            {"entry": ENTRY.replace(imports + "\n" + root, root + "\n" + imports)},
            {"server": SERVER.replace("module.exports = Bridge;", "return;\nmodule.exports = Bridge;")},
            {"server": SERVER.replace("module.exports = Bridge;", "if (process.env.SKIP) { return; }\nmodule.exports = Bridge;")},
            {"server": "module.exports = Bridge;\n" + SERVER.replace("module.exports = Bridge;", "")},
            {"server": SERVER + "throw Error('export does not complete');"},
        )
        for variant in controls:
            with self.subTest(variant=variant):
                documents, impl, operation = fixture(**variant)
                self.assertIsNotNone(SourceProof(documents).check(impl))
                self.assertEqual(bind(documents, impl, operation), ({}, {}))

    def test_nested_return_and_module_return_after_proof_preserve_binding(self):
        prelude = ("function helper() { return; }\n"
                   "if (process.env.LOG) { const logger = require('./logger'); logger.info('start') }\n"
                   "else { const message = 'start'; }\n")
        documents, impl, operation = fixture(entry=prelude + ENTRY + "return;\n",
                                             server=prelude + SERVER + "return;\n")
        self.assertIsNone(SourceProof(documents).check(impl))
        self.assertIn("0", bind(documents, impl, operation)[0])

    def test_module_proof_rejects_unsupported_class_definition_elements(self):
        definitions = (
            "class Guard { static { throw Error('stop'); } }",
            "class Guard { static ready = stop(); }",
            "class Guard { ready = stop(); }",
            "class Guard { [stop()]() {} }",
            "class Guard extends stop() {}",
            "class Guard { get ready() { return true; } }",
        )
        for definition in definitions:
            for options in (
                {"entry": definition + "\n" + ENTRY},
                {"entry": f"if (process.env.LOG) {{ {definition} }}\n" + ENTRY},
                {"server": SERVER.replace("module.exports", definition + "\nmodule.exports")},
            ):
                with self.subTest(definition=definition, options=options):
                    documents, impl, operation = fixture(**options)
                    self.assertIsNotNone(SourceProof(documents).check(impl))
                    self.assertEqual(bind(documents, impl, operation), ({}, {}))

    def test_plain_classes_and_inert_ordinary_methods_preserve_reachability(self):
        prelude = ("class Empty {}\n"
                   "class Guard {\n"
                   "  constructor() { throw Error('unused constructor'); }\n"
                   "  check(value = stop()) { return value; }\n"
                   "  static unused() { throw Error('unused method'); }\n"
                   "}\n")
        documents, impl, operation = fixture(entry=prelude + ENTRY, server=prelude + SERVER)
        self.assertIsNone(SourceProof(documents).check(impl))
        self.assertIn("0", bind(documents, impl, operation)[0])

    def test_module_proof_rejects_unproved_constructor_calls(self):
        guard = "class Guard { constructor() { throw new Error('stop'); } }\n"
        preludes = (
            guard + "const guard = new Guard();\n",
            guard + "const Alias = Guard;\nconst guard = new Alias();\n",
            guard + "note([new Guard()]);\n",
            guard + "if (new Guard()) { note(); }\n",
            "const Other = require('./other');\nconst other = new Other();\n",
            "const part = new Part();\nconst Part = require('package');\n",
            "const library = require('package');\nlibrary.Part = replacement;\nconst part = new library.Part();\n",
        )
        for prelude in preludes:
            for options in ({"entry": prelude + ENTRY},
                            {"server": SERVER.replace("module.exports", prelude + "module.exports")}):
                with self.subTest(prelude=prelude, options=options):
                    documents, impl, operation = fixture(**options)
                    self.assertIsNotNone(SourceProof(documents).check(impl))
                    self.assertEqual(bind(documents, impl, operation), ({}, {}))

    def test_proven_imports_support_external_prelude_and_exact_startup_constructor(self):
        prelude = ("if (process.env.LOG) {\n"
                   "  const library = require('package');\n"
                   "  const { Part } = require('parts');\n"
                   "  const adapter = new library.Adapter([new Part()]);\n"
                   "}\n")
        documents, impl, operation = fixture(entry=prelude + ENTRY)
        self.assertIsNone(SourceProof(documents).check(impl))
        self.assertIn("0", bind(documents, impl, operation)[0])

    def test_module_proof_withholds_executable_uses_of_local_classes(self):
        definition = "class Guard { static stop() { throw new Error('stop'); } }\n"
        for use in ("Guard.stop();", "const Alias = Guard;\nAlias.stop();", "note(Guard);",
                    "if (Guard.stop()) { note(); }", "if (process.env.LOG) { Guard.stop(); }"):
            prelude = definition + use + "\n"
            for options in ({"entry": prelude + ENTRY},
                            {"server": SERVER.replace("module.exports", prelude + "module.exports")}):
                with self.subTest(use=use, options=options):
                    documents, impl, operation = fixture(**options)
                    self.assertIsNotNone(SourceProof(documents).check(impl))
                    self.assertEqual(bind(documents, impl, operation), ({}, {}))

    def test_exact_export_and_supported_static_default_preserve_binding(self):
        server = SERVER.replace("constructor(root)", "constructor(root, port = Bridge.PORT)")
        server = server.replace("module.exports", "Bridge.PORT = 8000;\nmodule.exports")
        documents, impl, operation = fixture(server=server)
        self.assertIsNone(SourceProof(documents).check(impl))
        self.assertIn("0", bind(documents, impl, operation)[0])

    def test_shared_signature_mismatch_and_ambiguous_occurrences_supply_no_binding(self):
        for shared in (PROTO.replace("bool ok", "string ok"), PROTO.replace("Deliver(", "Other("),
                       PROTO.replace("string value", "uint32 value"),
                       PROTO.replace("message Label { string value = 1; }", "")):
            documents, impl, operation = fixture(shared=shared)
            self.assertEqual(bind(documents, impl, operation), ({}, {"0": "GRPC_TARGET_UNPROVED"}))
        documents, impl, operation = fixture()
        documents.append(doc("another", "idl/duplicate.proto", PROTO))
        other = {**operation, "anchorEvidenceId": "another", "evidenceIds": ["another"]}
        self.assertEqual(bind(documents, impl, operation, other), ({}, {"0": "GRPC_TARGET_AMBIGUOUS"}))
        documents[-1]["text"] = PROTO.replace("bool ok", "string ok")
        self.assertEqual(bind(documents, impl, operation, other), ({}, {"0": "GRPC_TARGET_AMBIGUOUS"}))

    def test_unavailable_citation_and_inconsistent_anchor_supply_no_witness(self):
        documents, impl, _ = fixture()
        self.assertEqual(SourceProof(documents[:-2]).check(impl), "SEMANTIC_OBSERVATION_UNAVAILABLE")
        documents[2]["text"] += " // inconsistent anchor"
        self.assertIsNotNone(SourceProof(documents).check(impl))

    def test_projection_requires_approved_module_ownership_and_preserves_binding_gaps(self):
        documents, impl, operation = fixture()
        targets, _ = bind(documents, impl, operation)
        interface = {**operation, "kind": "interface",
                     "attributes": {key: value for key, value in SERVICE.items() if key != "operation"}}
        review = {"repositoryId": "repo:worker", "evidence": {item["evidenceId"]: item for item in documents},
                  "candidates": [{**witness, "id": str(index), "outcome": "supported"}
                                 for index, witness in enumerate((impl, operation, interface))],
                  "verificationProvenance": {"grpcImplementationTargets": targets}}

        def project(owners):
            return project_review(review, _assertion, registered_modules=owners)

        for owners in ({}, {"worker": "module:worker", "worker/idl": "module:other"}):
            with self.subTest(owners=owners):
                _, edges, _, gaps = project(owners)
                self.assertNotIn("IMPLEMENTS_OPERATION", {row["type"] for row in edges.values()})
                self.assertIn("GRPC_OWNERSHIP_UNPROVED", gaps)
        nodes, edges, _, gaps = project({"worker": "module:worker"})
        edge, = [row for row in edges.values() if row["type"] == "IMPLEMENTS_OPERATION"]
        self.assertEqual(nodes[edge["from"]]["ownerId"], "module:worker")
        self.assertEqual(nodes[nodes[edge["to"]]["ownerId"]]["ownerId"], "repo:worker")
        self.assertFalse(gaps)

        review["candidates"][0]["outcome"] = "insufficient"
        review["verificationProvenance"] = {"grpcBindingGaps": {"0": "GRPC_TARGET_AMBIGUOUS"}}
        _, edges, _, gaps = project({"worker": "module:worker"})
        self.assertNotIn("IMPLEMENTS_OPERATION", {row["type"] for row in edges.values()})
        self.assertIn("GRPC_TARGET_AMBIGUOUS", gaps)
