"""Replay the approved three-route BENCH-02R profile with local scripted roles."""

from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from time import time
from unittest.mock import patch

from kge_v5.graph.publication import RevisionStore
from kge_v5.orchestration.lifecycle import GuidedSessions, preflight
from kge_v5.orchestration.queue import IngestionQueue
from kge_v5.orchestration.runtime import IngestionRuntime
from kge_v5.providers.fixture_qualification import ReportedUsage
from kge_v5.providers.supervised_exchange import (
    LIVE_DESTINATIONS, LIVE_VERSION, OFFLINE_VERSION, profile_digest, read_response, validate_profile,
)
from kge_v5.providers.supervised_relay import RelayAuthority, canonical_reply, outgoing_message
from kge_v5.sources.evidence import SnapshotReader
from kge_v5.sources.onboarding import SourceOnboarding
from kge_v5.sources.registry import RegistryError, _digest, approve_registry, setup
from kge_v5.sources.source import LocalBinding, propose_source_scope, snapshot_identity

from multi_scope_readiness import OBJECTIVE, git, read_plan, source_extent


POLICY = "bench-02r-offline-qualification"
DESTINATIONS = {role: f"offline:bench-02r:{role}" for role in ("generation", "verification")}


def wire_size(value):
    return len(json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode("ascii"))


def pinned_digest(source, commit, extent):
    text = git(source, "show", f"{commit}:{extent['path']}").decode("utf-8")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if extent.get("startLine") is not None:
        text = "\n".join(text.split("\n")[extent["startLine"] - 1:extent["endLine"]])
    return sha256(text.encode("utf-8")).hexdigest()


def exchange_profile(repo, scope, routes, source, checkout, mapping, *, dummy=False):
    scheduled = []
    read_plans = read_plan(source, checkout)
    for route in routes:
        reads = []
        for action in read_plans[route["scope"]]:
            extent = source_extent(source, scope.commit, action)
            reads.append({**action["args"], "sourceBytes": extent["sourceBytes"],
                          "contentDigest": pinned_digest(source, scope.commit, action["args"])})
        scheduled.append({**route, "reads": reads})
    return validate_profile({
        "version": LIVE_VERSION if dummy else OFFLINE_VERSION, "enterpriseId": scope.enterprise, "repositoryId": repo,
        "commit": scope.commit, "snapshotId": snapshot_identity(scope), "registryRevision": scope.registry_revision,
        "mappingApproval": mapping, "expiresAt": int(time()) + 1800,
        "destinations": LIVE_DESTINATIONS if dummy else DESTINATIONS,
        "paths": sorted({extent["path"] for route in scheduled for extent in route["reads"]}), "routes": scheduled,
    })


def rehearse(root, source, baseline_registry, checkout, *, candidate=None):
    repo, enterprise, pin = (checkout[key] for key in ("REPO", "ENTERPRISE", "PIN"))
    workspace = root / "knowledge"
    (workspace / "config").mkdir(parents=True)
    (workspace / "config/scope.json").write_bytes(baseline_registry.read_bytes())
    denied = set()
    grants, observations = {}, {}
    revoked = False

    def policy(actor, operation, scope):
        if operation == "supervise_exchange":
            return actor == "operator" and scope == (enterprise, repo, pin, profile_digest(configuration))
        if operation == "model_egress":
            return actor == "operator" and scope in {
                (enterprise, repo, pin, value) for value in configuration["destinations"].values() if value not in denied
            }
        if operation == "supervise_live_run":
            return actor == "operator" and not revoked and scope in {
                (enterprise, session_id, _digest(grant)) for session_id, grant in grants.items()
            }
        return checkout["policy"](actor, operation, scope)

    auth = {"actor": "operator", "policy": policy}
    mapping = setup(workspace, {"enterpriseId": enterprise, "providerMappings": [checkout["MAPPING"]]},
                    actor="fixture-proposer", policy=policy)
    registry = approve_registry(workspace, mapping, mapping["digest"], actor="fixture-reviewer", policy=policy)
    mapping_approval, = [item["approvalId"] for item in registry["providerMappings"]]
    modules = {item["sourcePath"]: item["id"] for item in registry["modules"] if item["repositoryId"] == repo}
    routes = [{"category": "api", "format": ".proto", "scopeId": repo, "scope": "."},
              {"category": "api", "format": None, "scopeId": modules[checkout["PAYMENT"]["MODULE_PATH"]],
               "scope": checkout["PAYMENT"]["MODULE_PATH"]},
              {"category": "call", "format": ".go", "scopeId": modules[checkout["CHECKOUT"]],
               "scope": checkout["CHECKOUT"]}]
    store = RevisionStore(root / "published", enterprise)
    queue = IngestionQueue(root / "queue", workspace, enterprise, store)
    onboarding = SourceOnboarding(workspace, root / "source", enterprise)
    onboarding.bind(LocalBinding(repo, source, expected_origin=checkout["PAYMENT"]["ORIGIN"]), **auth)
    request = propose_source_scope(workspace, enterprise, repo, pin, **auth)
    approval = onboarding.approve(request, request["digest"], actor="reviewer", policy=policy)
    scope, _ = onboarding.resume(approval, **auth)
    configuration = exchange_profile(repo, scope, routes, source, checkout, mapping_approval, dummy=bool(candidate))

    def host():
        return (GuidedSessions(root / "sessions", workspace, enterprise, queue),
                IngestionRuntime(onboarding, queue, store, adapter_factory=None, supervised_authority=(
                    RelayAuthority(*candidate, grants.get, observations.get) if candidate else None)))

    guided, runtime = host()
    session = guided.save({
        "mode": "adaptive", "objective": OBJECTIVE, "limits": {"timeout": 120},
        "sources": [{"location": str(source), "repositoryId": repo, "commit": pin}],
        "knowledgeRequirements": [{**{key: value for key, value in route.items()
                                      if key != "scope" and value is not None}, "repositoryId": repo}
                                  for route in routes],
        "supervisedExchange": configuration,
    }, **auth)
    def approve_run(target):
        preview = preflight(target, [approval], runtime, policy_version=POLICY, **auth)
        assert not preview["readyForGeneration"] and preview["planDigest"] is None
        job, = preview["jobs"]
        grants[target["id"]] = {
            "engineCommit": candidate[0], "productionDigest": candidate[1], "sessionId": target["id"],
            "operator": "operator", "profileDigest": profile_digest(configuration),
            "planDigest": preview["proposedPlanDigest"], "sourceApproval": approval,
            "checkoutBinding": job["bindingDigest"], "model": "gpt-6.2-sol", "reasoning": "medium",
            "expiresAt": configuration["expiresAt"], "notBefore": configuration["expiresAt"] - 1800,
            "windowKind": "utc", "account": "dummy:account", "workspace": "dummy:workspace",
            "chatIds": {role: "dummy:" + role for role in DESTINATIONS},
            "framing": "Acquire evidence-backed payment interface and dependency knowledge for change impact analysis.",
        }
        target = guided.save_readiness(target, preview, **auth)
        return target

    if candidate:
        session = approve_run(session)
    ready = preflight(session, [approval], runtime, policy_version=POLICY, **auth)
    assert ready["readyForGeneration"], ready["checks"]
    guided.save_readiness(session, ready, **auth)
    job, = ready["jobs"]
    assessments = [(row["requirement"]["category"], row["requirement"].get("format"), item["scopeId"], item["path"])
                   for row in job["acquisition"]["requirements"] for item in row["scopes"]]
    assert set(assessments) == {(r["category"], r["format"], r["scopeId"], r["scope"]) for r in routes}
    assert len(assessments) == 3
    for row in job["acquisition"]["requirements"]:
        eligible, = row["scopes"]
        route, = [route for route in configuration["routes"] if route["scopeId"] == eligible["scopeId"]]
        assert set(eligible["samplePaths"]) <= {extent["path"] for extent in route["reads"]}

    def current():
        return host()[0].read(session["id"], **auth)

    def advance(response=None, usage=None, state=None):
        guided, runtime = host()
        return guided.run(state or guided.read(session["id"], **auth), ready["planDigest"], runtime,
                          policy_version=POLICY, supervised_response=response, trusted_usage=usage, **auth)

    def claim(chat, wire):
        restarted, runtime = host()
        return restarted.claim_supervised_send(session["id"], ready["planDigest"], runtime, chat_id=chat,
                                               message=wire, policy_version=POLICY, **auth)

    def expect_denial(code, callback, *, record=current, state_unchanged=True):
        before = record()
        with (patch.object(SnapshotReader, "read", side_effect=AssertionError("unexpected source read")) as read,
              patch.object(SnapshotReader, "_read", side_effect=AssertionError("unexpected blob read")) as blob):
            try:
                callback()
            except RegistryError as error:
                assert error.code == code, error.code
            else:
                raise AssertionError(f"Expected denial: {code}")
            read.assert_not_called()
            blob.assert_not_called()
        after = record()
        if state_unchanged:
            assert after == before
        else:
            assert after["adaptiveCheckpoints"] == before["adaptiveCheckpoints"]
        return code

    trace = Counter()
    responders = {role: checkout["responder"](role, trace) for role in DESTINATIONS}
    packet, turns, denials = advance(), [], []
    prior_response = prior_state = None
    response_file = root / "response.json"
    while packet["state"] == "WAITING_FOR_RESPONSE":
        message, envelope = packet["supervisedRequest"], packet["exchange"]
        assert advance() == packet
        requirement, role = message["requirement"], envelope["role"]
        assert message["role"] == ("adaptive-planner" if role == "generation" else "adaptive-verifier")
        assert envelope["destination"] == configuration["destinations"][role]
        if envelope["routeAttempt"] == 1:
            assert not message["feedback"]
            plan = {"requirementId": requirement["requirementId"], "status": "CONTINUE",
                    "actions": [{"tool": "read", "args": read} for read in requirement["readExtents"]]}
        else:
            assert {json.dumps(item["action"]["args"], sort_keys=True) for item in message["feedback"]} == {
                json.dumps(read, sort_keys=True) for read in requirement["readExtents"]}
            assert all(item["result"]["status"] == "OK" for item in message["feedback"])
            plan = responders[role](message)
            assert plan["status"] == "SUBMIT" and not plan["actions"]
        response = {"exchange": envelope, "plan": plan}
        if not turns:
            for field, invalid in (("destination", configuration["destinations"]["verification"]), ("role", "verification"),
                                   ("scopeId", routes[-1]["scopeId"])):
                changed = {**envelope, field: invalid}
                denials.append(expect_denial("SUPERVISED_RESPONSE_MISMATCH",
                                             lambda: advance({**response, "exchange": changed})))
            for invalid in ({"tool": "search", "args": {"path": "protos/demo.proto", "literal": "Charge"}},
                            {"tool": "read", "args": {"path": "protos/demo.proto", "startLine": 1, "endLine": 2}},
                            {"tool": "read", "args": {"path": "src/checkoutservice/main.go"}}):
                changed = {**plan, "actions": [plan["actions"][0], invalid]}
                denials.append(expect_denial("OUTSIDE_REQUESTED_SCOPE", lambda: advance({**response, "plan": changed})))
            for size in (17 * 1024, 64 * 1024):
                changed = {**plan, "oversize": "x" * size}
                denials.append(expect_denial("BUDGET_EXCEEDED", lambda: advance({**response, "plan": changed})))
            with patch("kge_v5.providers.supervised_exchange.time", return_value=envelope["expiresAt"]):
                denials.append(expect_denial("SUPERVISED_EXPIRED", advance))
        elif len(turns) == 1:
            denials.append(expect_denial("SUPERVISED_RESPONSE_MISMATCH", lambda: advance(prior_response)))
            denials.append(expect_denial("SESSION_STALE", lambda: advance(state=prior_state)))
            changed = {"requirementId": plan["requirementId"], "status": "CONTINUE", "actions": []}
            denials.append(expect_denial("SUPERVISED_EXCHANGE_LIMIT", lambda: advance({**response, "plan": changed})))
        turn = {"scope": requirement["scope"], "role": role, "routeAttempt": envelope["routeAttempt"],
                "attempt": envelope["attempt"], "requestBytes": wire_size(
                    {"exchange": envelope, "supervisedRequest": message}),
                "responseBytes": wire_size(response), "planBytes": wire_size(plan)}
        turns.append(turn)
        usage = ReportedUsage(187, 13, 20, 2) if len(turns) == 1 else None
        if candidate:
            grant = grants[session["id"]]
            waiting = current()["adaptiveCheckpoints"][repo]["supervisedUsage"]["waiting"]
            wire = outgoing_message(grant["framing"], waiting)
            chat = grant["chatIds"][role]
            turn["outgoingBytes"] = len(wire)
            if len(turns) == 1:
                for changed in ({**grant, "engineCommit": "0" * 40}, {**grant, "sessionId": "other"},
                                {**grant, "account": "dummy:other"}, None):
                    grants[session["id"]] = changed
                    code = "SUPERVISED_APPROVAL_REQUIRED" if changed is None else "SUPERVISED_APPROVAL_MISMATCH"
                    denials.append(expect_denial(code, advance))
                grants[session["id"]] = grant
                with patch("kge_v5.providers.supervised_relay.time", return_value=grant["notBefore"] - 1):
                    denials.append(expect_denial("SUPERVISED_NOT_YET_AUTHORIZED", advance))
                with patch("kge_v5.providers.supervised_relay.time", return_value=grant["expiresAt"]):
                    denials.append(expect_denial("SUPERVISED_EXPIRED", advance))
                revoked = True
                denials.append(expect_denial("ACCESS_DENIED", advance))
                revoked = False
                denials.append(expect_denial("SUPERVISED_SEND_CLAIM_REQUIRED", lambda: advance(response)))
                denials.append(expect_denial("SUPERVISED_SEND_MISMATCH", lambda: claim("dummy:foreign", wire)))
                denials.append(expect_denial("SUPERVISED_SEND_MISMATCH", lambda: claim(chat, wire + b" ")))
                invalid = {**response, "plan": {**plan, "actions": []}}
                denials.append(expect_denial("SUPERVISED_ROUTE_INCOMPLETE", lambda: advance(invalid)))

                def race():
                    try:
                        return claim(chat, wire)
                    except RegistryError as error:
                        return error.code

                with ThreadPoolExecutor(max_workers=2) as workers:
                    outcomes = list(workers.map(lambda _: race(), range(2)))
                claimed, = (item for item in outcomes if isinstance(item, dict))
                rival, = (item for item in outcomes if isinstance(item, str))
                assert rival in ("STORE_BUSY", "SUPERVISED_SEND_ALREADY_CLAIMED"), outcomes
                denials.append(rival)
                # A lost reply leaves the send claimed. Both inspection and a later observed reply can resume.
                assert advance()["exchange"] == envelope
                denials.append(expect_denial("SUPERVISED_REPLY_UNVERIFIED", lambda: advance(response)))
                denials.append(expect_denial("SUPERVISED_SEND_ALREADY_CLAIMED", lambda: claim(chat, wire)))
            else:
                claimed = claim(chat, wire)
            observed = {**claimed, "outboundId": f"dummy:sent:{envelope['attempt']}",
                        "replyId": f"dummy:reply:{envelope['attempt']}",
                        "sentAt": int(time()), "replyAt": int(time()),
                        "responseDigest": sha256(canonical_reply(response)).hexdigest(),
                        "account": grant["account"], "workspace": grant["workspace"], "model": grant["model"],
                        "reasoning": grant["reasoning"], "projectless": True, "contextClean": True,
                        "auditComplete": True, "toolCalls": 0}
            if usage is not None:
                observed["usage"] = usage
            key = _digest(claimed)
            if len(turns) == 1:
                for field, value in (("toolCalls", 1), ("contextClean", False), ("auditComplete", False),
                                     ("chatId", "dummy:foreign"),
                                     ("responseDigest", "0" * 64)):
                    observations[key] = {**observed, field: value}
                    denials.append(expect_denial("SUPERVISED_REPLY_UNVERIFIED", lambda: advance(response)))
                denials.append(expect_denial("INVALID_SUPERVISED_RESPONSE", lambda: advance(response, usage)))
            observations[key] = observed
            usage = None
        prior_response, prior_state = response, current()
        response_file.write_bytes(json.dumps(response, ensure_ascii=True, separators=(",", ":")).encode("ascii"))
        assert response_file.stat().st_size == turn["responseBytes"]
        packet = advance(read_response(response_file), usage)
    assert packet["state"] == "AWAITING_APPROVAL", packet["state"]
    audit = current()["adaptiveCheckpoints"][repo]["supervisedUsage"]
    assert len(audit["attempts"]) == len(turns) == 12
    for turn, attempt in zip(turns, audit["attempts"], strict=True):
        assert attempt["outcome"] == "ACCEPTED"
        for key in ("requestBytes", "responseBytes", "planBytes", "routeAttempt", "attempt"):
            assert turn[key] == attempt[key]
    assert packet["supervisedUsage"]["session"]["sourceExcerptBytes"] == 68118
    assert packet["supervisedUsage"]["session"]["measuredAttempts"] == 1
    for role in DESTINATIONS:
        assert packet["supervisedUsage"]["roles"][role]["reservedTokens"] == 144000
        assert packet["supervisedUsage"]["roles"][role]["sourceExcerptBytes"] == 34059
        for route in configuration["routes"]:
            route_usage = packet["supervisedUsage"]["routes"][route["scopeId"]][role]
            assert route_usage["attempts"] == 2 and route_usage["reservedTokens"] == 48000
            assert route_usage["sourceExcerptBytes"] == sum(extent["sourceBytes"] for extent in route["reads"])

    revoked_session = guided.save(session["intake"], **auth)
    if candidate:
        grants[revoked_session["id"]] = grants[session["id"]]
        reused = preflight(revoked_session, [approval], runtime, policy_version=POLICY, **auth)
        assert not reused["readyForGeneration"] and any(
            item.get("reason") == "SUPERVISED_APPROVAL_MISMATCH" for item in reused["checks"])
        denials.append("SUPERVISED_APPROVAL_MISMATCH")
        del grants[revoked_session["id"]]
        revoked_session = approve_run(revoked_session)
    revoked_ready = preflight(revoked_session, [approval], runtime, policy_version=POLICY, **auth)
    guided.save_readiness(revoked_session, revoked_ready, **auth)

    def revoked_current():
        return guided.read(revoked_session["id"], **auth)

    def revoked_advance():
        return guided.run(revoked_current(), revoked_ready["planDigest"], runtime, policy_version=POLICY, **auth)

    assert revoked_advance()["state"] == "WAITING_FOR_RESPONSE"
    denied.add(configuration["destinations"]["verification"])
    denials.append(expect_denial("PLAN_STALE", revoked_advance, record=revoked_current, state_unchanged=False))
    assert any(row.get("reason") == "VERIFICATION_EGRESS_DENIED"
               for row in revoked_current()["invalidated"]["checks"])
    denied.clear()
    staged = store.review(current()["proposalId"], **auth)
    try:
        store.publish(staged["id"], actor="publisher", policy=policy)
    except RegistryError as error:
        assert error.code == "APPROVAL_REQUIRED"
        denials.append(error.code)
    else:
        raise AssertionError("Publication escaped independent review")
    store.approve(staged["id"], staged["digest"], actor="reviewer", policy=policy)
    active = store.publish(staged["id"], actor="publisher", policy=policy)
    graph = store.published(actor="reader", policy=policy)
    if candidate:
        assert len(audit["relay"]["claims"]) == len(audit["relay"]["replies"]) == 12
    return graph, registry, {"revision": active["revision"], "profile": configuration, "providerDispatches": 0,
                             "turns": turns, "usage": packet["supervisedUsage"], "denials": denials,
                             **({"relay": audit["relay"]} if candidate else {})}


def execute(source, registry, reports, reference, *, candidate=None):
    checkout = runpy.run_path(str(reports / "online-boutique/checkout_consumer_replay.py"))
    pin = checkout["PIN"]
    assert git(source, "rev-parse", "HEAD").decode().strip() == pin
    assert git(source, "rev-parse", "HEAD^{tree}").decode().strip() == checkout["PAYMENT"]["TREE"]
    assert not git(source, "status", "--porcelain")
    with TemporaryDirectory(prefix="kge-offline-profile-") as temporary:
        graph, approved, result = rehearse(Path(temporary), source, registry, checkout, candidate=candidate)
    semantic = checkout["graph_checks"](graph, approved, source)
    deployment = runpy.run_path(str(reports / "online-boutique/deployment_impact_replay.py"))
    paths = deployment["graph_only"](graph, semantic)
    assertions = {key for path in [*paths["buildPaths"], paths["networkPath"]["assertionIds"][1:]] for key in path}
    citations = {key for identity in assertions for key in graph["assertions"][identity]["evidenceIds"]}
    assert len(assertions) == 8 and len(citations) == 20
    for identity in citations:
        citation = graph["evidence"][identity]
        assert citation["repositoryId"] == checkout["REPO"]
        assert pinned_digest(source, pin, citation) == citation["contentDigest"]
    comparator = runpy.run_path(str(reports / "bench-02r/compare.py"))
    comparison = comparator["compare"](graph, json.loads(reference.read_text(encoding="utf-8")),
        blob=comparator["checkout_reader"]([f"{checkout['REPO']}={source}"]))["families"]
    matched = sum(len(family["matched"]) for family in comparison.values())
    assert matched == 6
    assert not git(source, "status", "--porcelain")
    return {**result, "sourceCommit": pin, "matched": matched, "graphOnly": {**semantic, **paths},
            "deploymentAssertionIds": sorted(assertions), "rehashedDeploymentCitationIds": sorted(citations)}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for argument in ("source", "registry", "reports", "reference"):
        parser.add_argument(argument, type=Path)
    parser.add_argument("--dummy-candidate", nargs=2, metavar=("ENGINE_COMMIT", "PRODUCTION_DIGEST"))
    args = parser.parse_args()
    print(json.dumps(execute(*(value.resolve() for value in (args.source, args.registry, args.reports, args.reference)),
                             candidate=args.dummy_candidate), indent=2, sort_keys=True))
