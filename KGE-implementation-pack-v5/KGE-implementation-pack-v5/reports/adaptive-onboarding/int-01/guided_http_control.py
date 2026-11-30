"""Run pinned or fabricated HTTP qualification through ordinary guided sessions."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from unittest.mock import patch

from sock_shop_post_control import ENTERPRISE as PINNED_ENTERPRISE, PINS, git, policy as graph_policy

from kge_v5.acquisition.http_profile import GuidedHttpProfile
from kge_v5.agents import RoleAdapter
from kge_v5.execution import AdapterFactory
from kge_v5.graph.publication import RevisionStore
from kge_v5.graph.query import GraphQuery
from kge_v5.orchestration.lifecycle import GuidedSessions, preflight
from kge_v5.orchestration.queue import IngestionQueue
from kge_v5.orchestration.runtime import IngestionRuntime
from kge_v5.proof.node_http_proof import default_authority
from kge_v5.sources.evidence import Locator, SnapshotReader
from kge_v5.sources.onboarding import SourceOnboarding
from kge_v5.sources.registry import approve_registry, setup
from kge_v5.sources.source import LocalBinding, propose_source_scope
from kge_v5.sources.registry import RegistryError


ENTERPRISE = "enterprise:guided-http-control"
PROVIDER, CALLER = "repo:http-provider", "repo:http-caller"
ROLES = (("local-generator", "1", "offline:guided-http-generation"),
         ("local-verifier", "1", "offline:guided-http-verification"))
EXTRAS = ("private-not-offered.js",)


def policy(actor, operation, scope):
    if operation in {"generate_candidates", "verify_candidates"}:
        return actor == "operator"
    if operation == "model_egress":
        return actor == "operator" and scope[-1] in {role[2] for role in ROLES}
    return graph_policy(actor, operation, scope)


def pin(root, documents):
    root.mkdir()
    for path, text in documents.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode("utf-8"))
    git(root, "init", "--quiet", "--object-format=sha1")
    git(root, "config", "core.autocrlf", "false")
    git(root, "add", ".")
    git(root, "-c", "user.name=HTTP Fixture", "-c", "user.email=http@example.invalid",
        "-c", "commit.gpgsign=false", "commit", "-qm", "Pin offline HTTP fixture")
    return git(root, "rev-parse", "HEAD")


def fabricated(root, control):
    caller, provider = root / "caller", root / "provider"
    modules = ("boot.js", "package.json", "modules/dispatch/index.js", "modules/addresses.js")
    entry = ('var web = require("express"), routes = require("./modules/dispatch"), site = web();\n'
             'site.use(routes);\n')
    cart = """(function (){
  'use strict';
  var flow = require("async"), web = require("express"), bridge = require("request"),
      helpers = require("../../identity"), addresses = require("../addresses"), site = web();
  site.post("/dispatch", function (req, res, next) {
    console.log("Inbound" + JSON.stringify(req.body));
    if (req.body.id == null) { next(new Error("missing"), 400); return; }
    var ticket = helpers.getCustomerId(req, site.get("env"));
    flow.waterfall([
      function (done) { done(null, req.body); },
      function (item, done) {
        var options = {uri: addresses.worker + "/" + ticket + "/entries", method: "POST", json: true,
                       body: {itemId: item.id, unitPrice: item.price}};
        bridge(options, function (error, response, body) { done(error, response.statusCode); });
      }
    ], function (error) { next(error); });
  });
  module.exports = site;
}());
"""
    endpoint = """(function (){
  'use strict';
  var util = require('util');
  var domain = "";
  process.argv.forEach(function (val, index, array) {
    var arg = val.split("=");
    if (arg.length > 1) {
      if (arg[0] == "--domain") {
        domain = "." + arg[1];
        console.log("Setting domain to:", domain);
      }
    }
  });
  module.exports = {worker: util.format("http://workers%s/bins", domain)};
}());
"""
    java = """package standalone;
import org.springframework.http.MediaType;
import org.springframework.web.bind.annotation.*;
@RestController
@RequestMapping(value = "/bins/{requestKey:.*}/entries")
public class EntryController {
    @RequestMapping(consumes = MediaType.APPLICATION_JSON_VALUE, method = RequestMethod.POST)
    public Object append(@PathVariable String requestKey, @RequestBody Object input) { return input; }
}
"""
    docs = dict(zip(modules, (entry, '{"scripts":{"start":"node boot.js"},"dependencies":{"request":"2.72.0"}}\n',
                             cart, endpoint), strict=True))
    docs[EXTRAS[0]] = "'outside the role manifest';\n"
    docs["identity.js"] = "module.exports = {};\n"
    if control == "resolution":
        docs["modules/dispatch.js"] = "module.exports = {};\n"
    elif control == "authority":
        docs[modules[3]] = endpoint.replace('var domain = "";', 'var domain = ".forced";')
    elif control == "waterfall":
        docs[modules[2]] = cart.replace("flow.waterfall([", "flow.waterfall([\n      null,")
    sources = {"EntryController.java": java}
    if control in {"ambiguity", "ambiguity-spaced", "ambiguity-commented", "inventory-uncertain", "inventory-get"}:
        second = java.replace("EntryController", "Second")
        annotation = "    @RequestMapping(consumes = MediaType.APPLICATION_JSON_VALUE, method = RequestMethod.POST)"
        variant = {
            "ambiguity": annotation,
            "ambiguity-spaced": annotation.replace("@Request", "@ Request"),
            "ambiguity-commented": ('    @/* gap */ org.springframework.web.bind.annotation . RequestMapping (\n'
                                    '        consumes = MediaType . APPLICATION_JSON_VALUE,\n'
                                    '        method = RequestMethod /* gap */ . POST)'),
            "inventory-uncertain": '    @ RequestMapping(method = {RequestMethod.GET, RequestMethod.POST})',
            "inventory-get": annotation.replace("@Request", "@ /* gap */ Request").replace(".POST", " . GET"),
        }[control]
        sources["Second.java"] = second.replace(annotation, variant)
    if control == "inventory-inert":
        sources["Inert.java"] = '''package standalone;
class Inert {
    /* @RequestMapping(method = RequestMethod.POST) */
    // @ RequestMapping(method = RequestMethod.POST)
    String inert = "literal @RequestMapping(method = RequestMethod.POST)";
    char marker = '@';
    String block = """
        @RequestMapping(method = RequestMethod.POST)
        """;
}
'''
    return caller, provider, pin(caller, docs), pin(provider, sources), modules, "workers", "append", None


def pinned(root):
    caller, provider = root / "front-end", root / "carts"
    for key, commit in PINS.items():
        assert git(root / key, "rev-parse", "HEAD") == commit
        assert not git(root / key, "status", "--porcelain")
    return (caller, provider, PINS["front-end"], PINS["carts"],
            ("server.js", "package.json", "api/cart/index.js", "api/endpoints.js"),
            "carts", "addToCart", {0: (1, 50), 2: (64, 97)})


def run(work, sources, control=None, *, local_benchmark=False, restart=False, deployment=None,
        live_benchmark=False, restart_corrupt=False):
    isolated = work / "knowledge"
    isolated.mkdir()
    caller, provider, pin_a, pin_b, modules, service, handler, selection = sources
    enterprise, caller_id, provider_id = ((PINNED_ENTERPRISE, "repo:front-end", "repo:carts")
                                         if selection else (ENTERPRISE, CALLER, PROVIDER))
    operator = {"actor": "operator", "policy": policy}
    reviewer = {"actor": "reviewer", "policy": policy}
    extents = []
    for index, path in enumerate(modules):
        text = git_blob(caller, pin_a, path)
        lines = text.splitlines()
        first, last = (selection or {}).get(index, (1, len(lines)))
        data = "\n".join(lines[first - 1:last]).encode()
        extents.append((Locator(path, first, last), sha256(data).hexdigest(), len(data)))
    if control == "digest":
        location, _, length = extents[0]
        extents[0] = (location, "0" * 64, length)
    local_benchmark = local_benchmark or live_benchmark
    role_specs = ROLES if not local_benchmark else tuple(
        (identity, version, destination.replace("offline:", "ollama-local:")) for identity, version, destination in ROLES)
    enrollment = GuidedHttpProfile(enterprise, (caller_id, pin_a), (provider_id, pin_b), ROLES, modules, tuple(extents))
    trace = []

    def respond(role, packet):
        assert set(packet["semanticKinds"]) == {"http-call"}
        assert packet["requirement"]["samplePaths"] == sorted(modules)
        assert packet["requirement"]["readExtents"] == enrollment.extents()
        reply = {"requirementId": packet["requirement"]["requirementId"], "status": "CONTINUE", "actions": []}
        feedback = packet["feedback"]
        trace.append((role, len(feedback)))
        if role == "verification":
            assert "objective" not in packet["requirement"]
        if not feedback:
            reply["actions"] = [{"tool": "read", "args": {key: extent[key] for key in ("path", "startLine", "endLine")}}
                                for extent in packet["requirement"]["readExtents"]]
            if control == "outside":
                reply["actions"][0]["args"]["path"] = EXTRAS[0]
            elif control == "range":
                reply["actions"][0]["args"]["endLine"] += 1
            elif control == "malformed":
                reply["actions"][0]["args"]["startLine"] = "not a line"
            return reply
        read = {row["result"]["evidence"]["path"]: row["result"] for row in feedback}
        assert set(read) == set(modules)
        match = re.search(r'\buri:\s*\w+\.(\w+)\s*\+\s*"/"\s*\+\s*(\w+)\s*\+\s*"/([-\w]+)"',
                          read[modules[2]]["text"])
        authority = default_authority(read[modules[3]]["text"], match[1]) if match else None
        if not authority:
            return {**reply, "status": "UNSUPPORTED"}
        target = authority.base_path + "/{" + match[2] + "}/" + match[3]
        if control == "roles" and role == "verification":
            target += "/different"
        ids = [row["observationId"] for row in read.values()]
        if control == "missing" and role == "verification":
            ids.pop()
        reply["status"] = "SUBMIT"
        reply["witnesses" if role == "verification" else "candidates"] = [{
            "kind": "http-call", "attributes": {"method": "POST", "path": target, "serviceKey": authority.host},
            "observationIds": ids, "anchorObservationId": read[modules[2]]["observationId"],
        }]
        return reply

    binding = provider_id if control != "mapping" else caller_id
    repositories = [provider_id, caller_id]
    if deployment:
        repositories.append(deployment[1].repository)
    draft = setup(isolated, {"enterpriseId": enterprise,
                            "repositories": [{"id": repo, "name": repo, "ownershipMode": "repository"}
                                             for repo in repositories],
                            "providerMappings": [{"serviceKey": service, "repositoryId": binding}]}, **operator)
    approve_registry(isolated, draft, draft["digest"], **reviewer)
    store = RevisionStore(work / "store", enterprise)
    queue = IngestionQueue(work / "queue", isolated, enterprise, store)
    onboarding = SourceOnboarding(isolated, work / "sources", enterprise)
    guided = GuidedSessions(work / "sessions", isolated, enterprise, queue)
    caller_intake = {"mode": "adaptive", "objective": "Read declared HTTP source", "profile": "guided-http",
                     "sources": [{"repositoryId": caller_id, "location": str(caller), "commit": pin_a}],
                     "knowledgeRequirements": [{"repositoryId": caller_id, "category": "call", "format": ".js"}]}
    caller_session = guided.save(caller_intake, **operator)
    if local_benchmark:
        from time import time
        from kge_v5.acquisition.adaptive import AdaptiveReply
        from kge_v5.providers.local_http_qualification import (DummyLocalHttpRole, LiveLocalHttpQualification,
                                                               LocalHttpQualification, MODEL)
        from kge_v5.providers.local_http_prompt import MODEL_DIGEST, prompt_bound
        from kge_v5.providers.model_ollama import OllamaProvider

        def local_reply(name, packet):
            assert packet["remaining"]["modelCalls"] == (3 if packet["feedback"] else 4)
            return AdaptiveReply(respond(name, packet), 150, 100, 50)

        names = ("generation", "verification")
        if live_benchmark:
            providers = {name: OllamaProvider({"url": "http://127.0.0.1:11434", "allowLoopbackHttp": True,
                                               "localOnly": True, "model": MODEL, "modelDigest": MODEL_DIGEST,
                                               "identity": role[0], "version": "live-control",
                                               "destination": role[2], "contextTokens": 8192,
                                               "think": False, "timeoutSeconds": 180})
                         for name, role in zip(names, role_specs, strict=True)}
            role_specs = tuple((adapter.identity, adapter.version, adapter.destination) for adapter in providers.values())
            roles = {name: adapter.live_http_adapter for name, adapter in providers.items()}
            profile_class = LiveLocalHttpQualification

            def provider_double(name, path, deadline, envelope=None, *, live_response_limit=None, authorize=None):
                if path == "/api/version":
                    return {"version": "0.40.16"}
                if path == "/api/status":
                    return {"cloud": {"disabled": True}}
                if path == "/api/tags":
                    return {"models": [{"name": MODEL, "digest": MODEL_DIGEST}]}
                assert path == "/api/chat" and live_response_limit == 16 * 1024
                authorize()
                body = envelope["messages"][1]["content"]
                assert prompt_bound(envelope) <= 6656 and "_debug_render_only" not in envelope
                feedback = []
                for marker in re.finditer(r"(?m)^Excerpt (\S+) (\S+) (\d+) (\d+) \((\d+) bytes\)\n", body):
                    observation, path, first, last, length = marker.groups()
                    start, end = int(first), int(last)
                    excerpt = body[marker.end():].encode()[:int(length)].decode()
                    check = "\n".join(git_blob(caller, pin_a, path).splitlines()[start - 1:end])
                    assert excerpt == check
                    feedback.append({"result": {"text": excerpt, "evidence": {"path": path},
                                                "observationId": observation}})
                requirement = envelope["format"]["properties"]["requirementId"]["const"]
                packet = {"semanticKinds": {"http-call": {}}, "feedback": feedback,
                          "requirement": {"requirementId": requirement, "samplePaths": sorted(modules),
                                          "readExtents": enrollment.extents()},
                          "remaining": {"modelCalls": 3 if feedback else 4}}
                assert f"Remaining calls {packet['remaining']['modelCalls']}," in body
                plan = respond(name, packet)
                plan.setdefault("witnesses" if name == "verification" else "candidates", [])
                return {"model": MODEL, "done": True, "prompt_eval_count": 100, "eval_count": 50,
                        "message": {"role": "assistant", "content": json.dumps(plan)}}

            for name, adapter in providers.items():
                adapter._request = lambda *args, name=name, **kwargs: provider_double(name, *args, **kwargs)
        else:
            profile_class = LocalHttpQualification
            roles = {name: lambda name=name, role=role: DummyLocalHttpRole(
                role[0], role[2], lambda packet: local_reply(name, packet), role[1], adaptive_only=True)
                for name, role in zip(names, role_specs, strict=True)}
        enrollment = profile_class(enterprise, (caller_id, pin_a), (provider_id, pin_b), role_specs,
                                   modules, tuple(extents), "benchmark-control", caller_session["id"],
                                   "1" * 64, "2" * 64, int(time()) + 2700)

        def local_policy(actor, operation, scope):
            if operation == ("qualify_local_http_live" if live_benchmark else "qualify_local_http_dummy"):
                return actor == "operator" and scope[-2] == caller_session["id"]
            if operation == "model_egress":
                return actor == "operator" and scope[-1] in {role[2] for role in role_specs}
            return policy(actor, operation, scope)

        operator, reviewer = ({**auth, "policy": local_policy} for auth in (operator, reviewer))
        enrollments = {"guided-http": enrollment}
        factory = AdapterFactory({"guided-http": roles},
                                 **({"live_local_http_profiles": enrollments} if live_benchmark else
                                    {"local_http_profiles": enrollments}))
    else:
        roles = {name: lambda name=name, role=role: RoleAdapter(
            role[0], role[2], lambda packet: respond(name, packet), role[1], adaptive_only=True, adaptive_model_calls=2)
            for name, role in zip(("generation", "verification"), ROLES, strict=True)}
        factory = AdapterFactory({"guided-http": roles}, guided_http_profiles={"guided-http": enrollment})
    runtime = IngestionRuntime(onboarding, queue, store, adapter_factory=factory,
                               deployment_declaration=deployment[1] if deployment else None)
    proof_outputs = {}
    transport_metrics = {}
    jobs = [(provider_id, provider, pin_b, "deterministic", "api", ".java"),
            (caller_id, caller, pin_a, "adaptive", "call", ".js")]
    if deployment:
        deploy_root, deploy_profile, _ = deployment
        jobs.append((deploy_profile.repository, deploy_root, deploy_profile.commit, "deterministic", "api", ".yaml"))
    for repo, root, commit, mode, category, fmt in jobs:
        onboarding.bind(LocalBinding(repo, root), **operator)
        proposed = propose_source_scope(isolated, enterprise, repo, commit, **operator)
        approval = onboarding.approve(proposed, proposed["digest"], **reviewer)
        session = caller_session if mode == "adaptive" else guided.save({"mode": mode, "objective": "Read declared HTTP source",
                               "sources": [{"repositoryId": repo, "location": str(root), "commit": commit}],
                               "knowledgeRequirements": [{"repositoryId": repo, "category": category,
                                                          "format": fmt}]}, **operator)
        ready = preflight(session, [approval], runtime, policy_version="guided-http-offline", **operator)
        if repo == caller_id and control == "digest":
            assert not ready["readyForGeneration"] and not trace, ready["checks"]
            return {"control": control, "roleCalls": 0}
        assert ready["readyForGeneration"], ready["checks"]
        session = guided.save_readiness(session, ready, **operator)
        if restart and mode == "adaptive":
            class Interrupted(BaseException):
                pass

            original = guided.update

            def interrupt(*args, **kwargs):
                nonlocal session
                checkpoint = kwargs.get("adaptiveCheckpoints", {}).get(caller_id, {})
                attempts = checkpoint.get("localHttpUsage", {}).get("attempts", ())
                if attempts and attempts[0]["outcome"] == "REPLIED":
                    if restart_corrupt:
                        attempts[0]["packetDigest"] = "0" * 64
                    session = original(*args, **kwargs)
                    raise Interrupted
                return original(*args, **kwargs)

            with patch.object(guided, "update", side_effect=interrupt):
                try:
                    guided.run(session, ready["planDigest"], runtime, policy_version="guided-http-offline", **operator)
                except Interrupted:
                    assert trace == [("generation", 0)]
                else:
                    raise AssertionError("durable reply was not interrupted")
            guided = GuidedSessions(work / "sessions", isolated, enterprise, queue)
        try:
            plan = guided.run(session, ready["planDigest"], runtime, policy_version="guided-http-offline", **operator)
        except RegistryError as error:
            if not restart_corrupt or mode != "adaptive" or error.code != "LOCAL_HTTP_CHECKPOINT_STALE":
                raise
            assert trace == [("generation", 0)]
            return {"restartRejected": error.code, "roleCalls": len(trace)}
        assert plan["state"] == "AWAITING_APPROVAL", plan
        review = store.review(plan["proposalId"], **operator)
        proof_outputs[repo] = review["contributions"][repo].get("guidedHttpProof", {})
        if local_benchmark and mode == "adaptive":
            assessment = review["contributions"][repo]["adaptiveAssessment"]
            attempts = assessment["localHttpUsage"]["attempts"]
            assert [row["outcome"] for row in attempts] == ["APPLIED"] * 4, (
                assessment["requirements"], assessment.get("independentVerification"), attempts)
            assert [row["reportedTokens"] for row in attempts] == [150] * 4
            if live_benchmark:
                transport_metrics["inputTokenBounds"] = [row["inputTokenBound"] for row in attempts]
                transport_metrics["sourceBytes"] = [row["sourceBytes"] for row in attempts]
        if deployment and repo == deploy_profile.repository:
            before_deployment = store.published(actor="reader", policy=policy)
            scope, _ = onboarding.resume(approval, **operator)
            try:
                store.propose(review["graph"], scope, base_revision=before_deployment["revision"], **operator)
            except RegistryError as error:
                assert error.code == "VERIFICATION_REQUIRED", error.code
            else:
                raise AssertionError("unverified copied graph was accepted")
            try:
                store.publish(review["id"], actor="publisher", policy=policy)
            except RegistryError as error:
                assert error.code == "APPROVAL_REQUIRED", error.code
            else:
                raise AssertionError("declaration published before approval")
        store.approve(review["id"], review["digest"], **reviewer)
        store.publish(review["id"], actor="publisher", policy=policy)
        if deployment and repo == deploy_profile.repository:
            accepted = store.published(actor="reader", policy=policy)
            for row in accepted["assertions"].values():
                if row["type"] == "SELECTS_WORKLOAD":
                    for key in row["evidenceIds"]:
                        citation = accepted["evidence"][key]
                        assert citation["startLine"] is citation["endLine"] is None
                        assert sha256(git_blob(root, commit, citation["path"]).encode()).hexdigest() == citation["contentDigest"]

            def rollback_policy(actor, operation, scope):
                return actor == "publisher" if operation == "publish_rollback" else policy(actor, operation, scope)

            for expected in (before_deployment, accepted):
                rollback = store.propose_rollback(expected["revision"], **operator)
                store.approve(rollback["id"], rollback["digest"], **reviewer)
                store.publish(rollback["id"], actor="publisher", policy=rollback_policy)
                assert store.published(actor="reader", policy=policy) == expected

    with (patch.object(SnapshotReader, "read", side_effect=AssertionError("query source read")) as read,
          patch.object(SnapshotReader, "_read", side_effect=AssertionError("query blob read")) as raw):
        graph = store.published(actor="reader", policy=policy)
        expect_binding = control in {None, "inventory-inert", "inventory-get"}
        assert bool(graph["bindings"]) is expect_binding, (control, trace, proof_outputs)
        if expect_binding:
            binding, = graph["bindings"].values()
            if selection:
                assert binding["id"] == "binding:6b3a465e1972402a36893b00f7fd03eed599a12257808a2c4d285b42c2eaf118"
            left = graph["assertions"][binding["assertionId"]]["from"]
            right, = [edge["to"] for edge in graph["assertions"].values() if edge["type"] == "HANDLED_BY"
                      and edge["from"] == binding["apiId"]]
            assert graph["concepts"][right]["properties"]["symbol"] == handler
            query = GraphQuery(graph, allowed=lambda *_: True)
            types = {"INVOKES", "HANDLED_BY"}
            assert not query.paths(left, right, edge_types=types)["paths"]
            assert query.paths(left, right, edge_types=types, include_conditional=True)["paths"]
            assert query.paths(right, left, edge_types=types, include_conditional=True, direction="incoming")["paths"]
            for key in binding["evidenceIds"]:
                denied = GraphQuery(graph, allowed=lambda kind, value: (kind, value) != ("evidence", key))
                assert not denied.paths(left, right, edge_types=types, include_conditional=True)["paths"]
            assert {row["kind"] for row in proof_outputs.values() if row} == {"caller", "provider"}
            assert trace == [("generation", 0), ("generation", 4), ("verification", 0), ("verification", 4)]
        elif control in {"outside", "range", "malformed"}:
            assert trace == [("generation", 0)]
        deployment_result = deployment[2](graph) if deployment else {}
        assert read.call_count == raw.call_count == 0
    return {"control": control, "revision": graph["revision"], "bindings": len(graph["bindings"]),
            "bindingId": next(iter(graph["bindings"]), None),
            "roleCalls": len(trace), "graphSourceReads": 0, **deployment_result, **transport_metrics}


def git_blob(root, commit, path):
    import subprocess

    return subprocess.check_output(["git", "-C", root, "show", f"{commit}:{path}"], timeout=15).decode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pinned", type=Path)
    parser.add_argument("--local-benchmark", action="store_true")
    parser.add_argument("--live-adapter-controlled", action="store_true")
    parser.add_argument("--restart", action="store_true")
    parser.add_argument("--restart-corrupt", action="store_true")
    parser.add_argument("--control", choices=("outside", "range", "digest", "roles", "authority",
                                                "mapping", "ambiguity", "missing", "resolution", "waterfall",
                                                "malformed", "ambiguity-spaced", "ambiguity-commented",
                                                "inventory-uncertain", "inventory-get", "inventory-inert"))
    args = parser.parse_args()
    if args.restart and not (args.local_benchmark or args.live_adapter_controlled):
        parser.error("--restart requires a local benchmark control")
    if args.restart_corrupt and not args.restart:
        parser.error("--restart-corrupt requires --restart")
    if args.live_adapter_controlled and (not args.pinned or args.control):
        parser.error("--live-adapter-controlled requires the pinned positive fixture")
    with TemporaryDirectory(prefix="guided-http-control-") as directory:
        root = Path(directory).resolve()
        sources = pinned(args.pinned.resolve()) if args.pinned else fabricated(root, args.control)
        print(json.dumps(run(root, sources, args.control, local_benchmark=args.local_benchmark,
                             restart=args.restart, live_benchmark=args.live_adapter_controlled,
                             restart_corrupt=args.restart_corrupt), sort_keys=True))
