"""Scripted static proof of the approved Sock Shop conditional POST."""

import argparse
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from unittest.mock import patch

from sock_shop_post_control import CONTROLLER, ENTERPRISE, PINS, PROVIDER_PATH, git, policy

from kge_v5.acquisition.extraction import extract_snapshot
from kge_v5.acquisition.java_spring import _COMMENTS_OR_LITERALS
from kge_v5.graph.publication import RevisionStore
from kge_v5.graph.query import GraphQuery
from kge_v5.graph.reconcile import prepare_contribution, reconcile
from kge_v5.proof.node_grpc_proof import _parse
from kge_v5.proof.node_http_proof import default_authority, post_options
from kge_v5.sources.evidence import EvidenceRegistry, Locator, SnapshotReader
from kge_v5.sources.onboarding import SourceOnboarding
from kge_v5.sources.registry import approve_registry, setup
from kge_v5.sources.source import LocalBinding, propose_source_scope


OPERATOR = {"actor": "operator", "policy": policy}
REVIEWER = {"actor": "reviewer", "policy": policy}
TYPES = {"INVOKES", "HANDLED_BY"}


def matching(code, expression):
    return list(re.finditer(expression, " ".join(code.tokens)))


def caller_extraction(reader, root, ledger):
    """Exercise the script's reviewed pin and source layout only."""
    paths = set(git(root, "ls-tree", "-r", "--name-only", PINS["front-end"]).splitlines())
    assert {"server.js", "package.json", "api/cart/index.js", "api/endpoints.js"} <= paths
    alternative = {"api/cart", "api/cart.js", "api/cart.json", "api/cart.node",
                   "api/cart/package.json", "api/endpoints", "api/endpoints.json", "api/endpoints.node"}
    assert not paths & alternative
    assert not any(path.startswith(("api/endpoints/", "api/node_modules/", "api/cart/node_modules/"))
                   for path in paths)

    registry = EvidenceRegistry()
    whole = {path: registry.record(reader, Locator(path))
             for path in ("server.js", "package.json", "api/cart/index.js", "api/endpoints.js")}
    texts = {path: registry.read_verified(reader, row) for path, row in whole.items()}
    server, cart = (_parse(texts[path]) for path in ("server.js", "api/cart/index.js"))
    assert server and cart
    package = json.loads(texts["package.json"])
    assert package["scripts"]["start"] == "node server.js" and package["dependencies"]["request"] == "^2.72.0"

    # This is an independently reviewed fixed-snapshot control. The declaration
    # predicates below do not validate arbitrary modules or dynamic startup.
    assert len(matching(server, r'\bcart = require \( "\./api/cart" \)')) == 1
    assert len(matching(server, r'\bapp = express \( \)')) == 1
    mounts = [index for index in server.top(0, len(server.tokens))
              if server.tokens[index:index + 7] == ("app", ".", "use", "(", "cart", ")", ";")]
    assert len(mounts) == 1
    assert len(matching(cart, r'\brequest = require \( "request" \)')) == 1
    assert len(matching(cart, r'\bendpoints = require \( "../endpoints" \)')) == 1
    assert len(matching(cart, r'\bmodule \. exports = app ;')) == 1
    tokens = cart.tokens
    routes = [index for index in range(len(tokens))
              if tokens[index:index + 7] == ("app", ".", "post", "(", '"/cart"', ",", "function")]
    route, = routes
    request_body = cart.ends[route + 7] + 1
    assert tokens[request_body] == "{"
    waterfalls = [index for index in cart.top(request_body + 1, cart.ends[request_body])
                  if tokens[index:index + 5] == ("async", ".", "waterfall", "(", "[")]
    waterfall, = waterfalls
    callbacks = [index for index in cart.top(waterfall + 5, cart.ends[waterfall + 4])
                 if tokens[index] == "function"]
    assert len(callbacks) == 2
    callback = callbacks[1]
    callback_end = cart.ends[cart.ends[callback + 1] + 1]
    first, last = cart.lines[callback], cart.lines[callback_end]
    assert (first, last) == (82, 97)
    prefix = cart.text(request_body + 1, waterfall)
    assert re.search(r'\bvar custId = helpers \. getCustomerId \( req , app \. get \( "env" \) \) ;', prefix)

    extent = registry.record(reader, Locator("api/cart/index.js", first, last))
    options = post_options(registry.read_verified(reader, extent))
    assert options and (options.client, options.endpoint_binding) == ("request", "endpoints")
    authority = default_authority(texts["api/endpoints.js"], options.endpoint_member)
    assert authority
    fact = {"kind": "call.observed", "handler": "POST /cart", "serviceKey": authority.host, "method": "POST",
            "path": authority.base_path + "/{" + options.parameter + "}/" + options.suffix,
            "callSite": "api/cart/index.js:request-options:90",
            "evidenceIds": sorted([extent["id"], *(row["id"] for row in whole.values())]),
            "callerEvidenceIds": [extent["id"]]}
    extraction = {"snapshotId": reader.snapshot_id, "candidates": [fact],
                  "evidence": {row["id"]: row for row in [extent, *whole.values()]},
                  "coverage": [{"state": "INSPECTED"}], "truncated": False}
    extraction["receiptId"] = ledger._attest_extraction(extraction, reader._scope)
    return extraction


def provider_extraction(reader, ledger):
    result = extract_snapshot(reader)
    assert not reader.inventory["truncated"] and not reader.inventory["excludedCount"]
    # Audit the fixed provider's declaration scope separately from extracted
    # graph candidates. Existing coverage allows unrelated unsupported methods.
    post_paths = []
    route_sources = set()
    for row in reader.inventory["files"]:
        path = row["path"]
        if not path.endswith(".java"):
            continue
        source = reader.read(Locator(path))
        text = _COMMENTS_OR_LITERALS.sub(
            lambda token: token[0] if token[0].startswith('"') else " ", source)
        routes = re.findall(r"@((?:\w+\.)?(?:Request|Get|Post|Put|Patch|Delete|Options|Head|Trace)Mapping)"
                            r"\s*(?:\(([^()\n]*)\))?", text)
        if routes:
            route_sources.add(path)
        for annotation, args in routes:
            if annotation.rpartition(".")[2] == "PostMapping" or "RequestMethod.POST" in args:
                post_paths.append(path)
            elif annotation.rpartition(".")[2] == "RequestMapping":
                assert "RequestMethod." in args or re.fullmatch(r'(?:value|path)\s*=\s*"/[^"]+"', args)
    assert post_paths == [CONTROLLER]
    method, = [fact for fact in result["candidates"] if fact.get("springPathlessPost")]
    assert method["path"] == PROVIDER_PATH and method["handler"] == "addToCart"
    method["implementationEvidenceIds"] = list(method["evidenceIds"])
    for path in sorted(route_sources - {CONTROLLER}):
        evidence = EvidenceRegistry().record(reader, Locator(path))
        result["evidence"][evidence["id"]] = evidence
        method["evidenceIds"].append(evidence["id"])
    method["evidenceIds"].sort()
    result["receiptId"] = ledger._attest_extraction(result, reader._scope)
    return result


def run(sources, root):
    knowledge = root / "knowledge"
    knowledge.mkdir()
    registry = setup(knowledge, {"enterpriseId": ENTERPRISE, "repositories": [
        {"id": "repo:" + name, "name": name, "ownershipMode": "repository"} for name in PINS]}, **OPERATOR)
    approve_registry(knowledge, registry, registry["digest"], **REVIEWER)
    change = setup(knowledge, {"enterpriseId": ENTERPRISE, "providerMappings": [
        {"serviceKey": "carts", "repositoryId": "repo:carts"}]}, **OPERATOR)
    approved = approve_registry(knowledge, change, change["digest"], **REVIEWER)
    store = RevisionStore(root / "store", ENTERPRISE)
    ledger = store.verification_ledger
    onboarding = SourceOnboarding(knowledge, root / "sources", ENTERPRISE)
    scopes, contributions = {}, {}

    for name, pin in PINS.items():
        source = sources / name
        repo = "repo:" + name
        assert git(source, "rev-parse", "HEAD") == pin and not git(source, "status", "--porcelain")
        if name == "microservices-demo":
            continue
        onboarding.bind(LocalBinding(repo, source), **OPERATOR)
        proposal = propose_source_scope(knowledge, ENTERPRISE, repo, pin, **OPERATOR)
        receipt = onboarding.approve(proposal, proposal["digest"], **REVIEWER)
        scope, binding = onboarding.resume(receipt, **OPERATOR)
        scopes[name] = scope
        reader = SnapshotReader(knowledge, scope, binding, **OPERATOR)
        extraction = caller_extraction(reader, source, ledger) if name == "front-end" else provider_extraction(reader, ledger)
        contribution = prepare_contribution(repo, None, extraction, ledger=ledger, repository_scope=True)
        if name == "front-end":
            row, = [edge for edge in contribution["assertions"] if edge["type"] == "INVOKES"]
            proof = {"assertionId": row["id"]}
        else:
            row, = [node for node in contribution["concepts"] if node["kind"] == "APIOperation"
                    and node["properties"]["path"] == PROVIDER_PATH and node["properties"]["method"] == "POST"]
            proof = {"apiId": row["id"]}
        contribution["conditionalHttpProofs"] = [{**proof, "ruleVersion": 1, "snapshotId": reader.snapshot_id}]
        contributions[repo] = ledger._seal_contribution(contribution)

    model = reconcile(approved, contributions, ledger=ledger)
    assert model["ontologyVersion"] == "1.4"
    binding, = model["bindings"].values()
    staged = store.propose(model, scopes["front-end"], additional_scopes=(scopes["carts"],),
                           contributions=contributions, registry=approved, base_revision=None, **OPERATOR)
    store.approve(staged["id"], staged["digest"], **REVIEWER)
    store.publish(staged["id"], actor="publisher", policy=policy)

    with (patch.object(SnapshotReader, "read", side_effect=AssertionError("graph source read")) as read,
          patch.object(SnapshotReader, "_read", side_effect=AssertionError("graph blob read")) as raw):
        graph = store.published(actor="reader", policy=policy)
        query = GraphQuery(graph, allowed=lambda *_: True)
        start = graph["assertions"][binding["assertionId"]]["from"]
        handler, = [edge["to"] for edge in graph["assertions"].values() if edge["from"] == binding["apiId"]
                    and edge["type"] == "HANDLED_BY"]
        assert graph["concepts"][handler]["properties"]["symbol"] == "addToCart"
        assert not query.paths(start, handler, edge_types=TYPES)["paths"]
        forward, = query.paths(start, handler, edge_types=TYPES, include_conditional=True)["paths"]
        reverse, = query.paths(handler, start, direction="incoming", edge_types=TYPES,
                               include_conditional=True)["paths"]
        assert forward["nodeIds"] == list(reversed(reverse["nodeIds"])) and len(forward["assertionIds"]) == 2
        assert forward["resolutions"] == reverse["resolutions"]
        for citation in binding["evidenceIds"]:
            denied = GraphQuery(graph, allowed=lambda kind, key: (kind, key) != ("evidence", citation))
            assert not denied.paths(start, handler, edge_types=TYPES, include_conditional=True)["paths"]
            assert not denied.paths(handler, start, direction="incoming", edge_types=TYPES,
                                    include_conditional=True)["paths"]
            items = denied.connections(start, direction="outgoing", limit=1, include_conditional=True)
            if graph["evidence"][citation]["repositoryId"] == "repo:front-end":
                assert items["items"] == [] and items["nextCursor"] is None
                assert denied.connections(start, direction="outgoing")["items"]
                assert not denied.paths(binding["referenceId"], start, direction="incoming",
                                        include_conditional=True)["paths"]
            else:
                fallback, = items["items"]
                assert fallback["neighborId"] == binding["referenceId"] and "resolution" not in fallback["assertion"]
        assert read.call_count == raw.call_count == 0
    print(json.dumps({"revision": graph["revision"], "conditionalBinding": binding["id"],
                      "handler": handler, "citationCount": len(binding["evidenceIds"]),
                      "graphSourceReads": 0}, sort_keys=True))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("sources", type=Path)
    args = cli.parse_args()
    with TemporaryDirectory(prefix="kge-sock-conditional-http-") as directory:
        run(args.sources.resolve(), Path(directory))
