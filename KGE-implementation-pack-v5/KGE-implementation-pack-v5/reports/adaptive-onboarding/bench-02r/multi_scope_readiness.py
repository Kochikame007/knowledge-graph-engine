"""Rehearse BENCH-02R with local scripted responses and the existing supervised lifecycle."""

from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import runpy
import subprocess
from tempfile import TemporaryDirectory
from time import time
from unittest.mock import patch

from kge_v5.acquisition.adaptive import AdaptiveBudget, acquisition_strategy
from kge_v5.graph.publication import RevisionStore
from kge_v5.graph.query import GraphQuery, TraversalBudget
from kge_v5.orchestration.lifecycle import GuidedSessions, preflight
from kge_v5.orchestration.queue import IngestionQueue
from kge_v5.orchestration.runtime import IngestionRuntime
from kge_v5.providers.supervised_exchange import REQUEST_BYTES, RESERVED_TOKENS, ROLE_CALLS, SESSION_BYTES, profile_digest
from kge_v5.sources.evidence import SnapshotReader
from kge_v5.sources.onboarding import SourceOnboarding
from kge_v5.sources.registry import RegistryError, _load, approve_registry, setup
from kge_v5.sources.source import LocalBinding, propose_source_scope


DESTINATIONS = {role: f"supervised:bench-02r:online-boutique:{role}" for role in ("generation", "verification")}
OBJECTIVE = "Acquire evidence-backed payment interface and dependency knowledge for change impact analysis."
POLICY = "bench-02r-multi-scope-offline"


def git(source, *args):
    return subprocess.check_output(["git", "-C", str(source), *args], timeout=15)


def read_plan(source, checkout):
    payment = checkout["PAYMENT"]
    server = payment["SERVER"]
    raw = git(source, "show", f"{checkout['PIN']}:{server}").decode("utf-8")
    anchor, = [line for line, text in enumerate(raw.splitlines(), 1)
               if text.strip().startswith("static ChargeServiceHandler(")]
    return {
        ".": [payment["read"](payment["SHARED"])],
        payment["MODULE_PATH"]: [payment["read"](path) for path in (payment["START"], server, payment["LOCAL"])]
        + [payment["read"](server, anchor)],
        checkout["CHECKOUT"]: [payment["read"](checkout["MAIN"]), payment["read"](checkout["MOD"]),
                               checkout["read"](checkout["STUB"], 1, 28),
                               checkout["read"](checkout["MAIN"], 370, 372),
                               checkout["read"](checkout["STUB"], 773, 800)],
    }


def source_extent(source, pin, action):
    args = action["args"]
    raw = git(source, "show", f"{pin}:{args['path']}")
    text = raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    if "startLine" in args:
        text = "\n".join(text.split("\n")[args["startLine"] - 1:args["endLine"]])
    return {**args, "sourceBytes": len(text.encode("utf-8")), "blobSha256": sha256(raw).hexdigest()}


def rehearse(root, source, baseline_registry, checkout, reads, case):
    repo, enterprise, pin = (checkout[key] for key in ("REPO", "ENTERPRISE", "PIN"))
    workspace = root / "knowledge"
    (workspace / "config").mkdir(parents=True)
    (workspace / "config/scope.json").write_bytes(baseline_registry.read_bytes())
    registry = _load(workspace, enterprise)
    modules = {item["sourcePath"]: item["id"] for item in registry["modules"] if item["repositoryId"] == repo}
    root_api = {"category": "api", "format": ".proto"}
    node_api = {"category": "api", "scopeId": modules[checkout["PAYMENT"]["MODULE_PATH"]]}
    go_call = {"category": "call", "format": ".go", "scopeId": modules[checkout["CHECKOUT"]]}
    requirements = {"multi": [root_api, go_call], "checkout": [go_call], "payment": [node_api]}[case]
    paths = {action["args"]["path"] for row in reads.values() for action in row}
    if case != "multi":
        path = checkout["CHECKOUT"] if case == "checkout" else checkout["PAYMENT"]["MODULE_PATH"]
        paths = {item for item in paths if item.startswith(path + "/")}
    configuration = {"repositoryId": repo, "commit": pin, "paths": sorted(paths), "destinations": DESTINATIONS,
                     "expiresAt": int(time()) + 1800}

    def policy(actor, operation, scope):
        if operation == "supervise_exchange":
            return actor == "operator" and scope == (enterprise, repo, pin, profile_digest(configuration))
        if operation == "model_egress":
            return actor == "operator" and scope in {(enterprise, repo, pin, item) for item in DESTINATIONS.values()}
        return checkout["policy"](actor, operation, scope)

    auth = {"actor": "operator", "policy": policy}
    mapping = setup(workspace, {"enterpriseId": enterprise, "providerMappings": [checkout["MAPPING"]]},
                    actor="fixture-proposer", policy=policy)
    registry = approve_registry(workspace, mapping, mapping["digest"], actor="fixture-reviewer", policy=policy)
    store = RevisionStore(root / "published", enterprise)
    queue = IngestionQueue(root / "queue", workspace, enterprise, store)
    onboarding = SourceOnboarding(workspace, root / "source", enterprise)
    guided = GuidedSessions(root / "sessions", workspace, enterprise, queue)
    runtime = IngestionRuntime(onboarding, queue, store, adapter_factory=None)
    onboarding.bind(LocalBinding(repo, source, expected_origin=checkout["PAYMENT"]["ORIGIN"]), **auth)
    request = propose_source_scope(workspace, enterprise, repo, pin, **auth)
    approval = onboarding.approve(request, request["digest"], actor="reviewer", policy=policy)
    session = guided.save({"mode": "adaptive", "objective": OBJECTIVE,
                           "sources": [{"location": str(source), "repositoryId": repo, "commit": pin}],
                           "knowledgeRequirements": [{**item, "repositoryId": repo} for item in requirements],
                           "supervisedExchange": configuration}, **auth)
    ready = preflight(session, [approval], runtime, policy_version=POLICY, **auth)
    assert ready["readyForGeneration"], ready["checks"]
    guided.save_readiness(session, ready, **auth)
    job, = ready["jobs"]
    assessments = [
        {"category": item["requirement"]["category"], "scope": scope["path"], "scopeId": scope["scopeId"],
         "strategy": acquisition_strategy(item, scope, existing=False, adaptive=True),
         "samplesOnAllowlist": [path for path in scope["samplePaths"] if path in paths]}
        for item in job["acquisition"]["requirements"] for scope in item["scopes"]
    ]
    result = {"preflightReady": True, "requirements": requirements, "assessments": assessments,
              "sourceAllowlist": sorted(paths), "roleTurns": [], "providerDispatches": 0,
              "approvalReceipt": registry["providerMappings"][0]["approvalId"]}

    def current():
        return guided.read(session["id"], **auth)

    def advance(response=None):
        return guided.run(current(), ready["planDigest"], runtime, policy_version=POLICY,
                          supervised_response=response, **auth)

    responders = {role: checkout["responder"](role, Counter()) for role in DESTINATIONS}
    packet = advance()
    try:
        while packet["state"] == "WAITING_FOR_RESPONSE":
            message, envelope = packet["supervisedRequest"], packet["exchange"]
            requirement = message["requirement"]
            role, scope = envelope["role"], requirement["scope"]
            turn = {"attempt": envelope["attempt"], "role": role, "category": requirement["category"], "scope": scope,
                    "samples": requirement["samplePaths"], "feedbackCount": len(message["feedback"])}
            result["roleTurns"].append(turn)
            if scope not in reads:
                result["stop"] = "UNEXPECTED_REQUIREMENT_ROUTE"
                break
            if not message["feedback"]:
                # Reopening uses the durable packet and must never reserve another attempt.
                assert advance() == packet
                plan = {"requirementId": requirement["requirementId"], "actions": reads[scope], "status": "CONTINUE"}
            else:
                if case != "multi":
                    result["stop"] = "FEEDBACK_PACKET_ISSUED"
                    break
                plan = responders[role](message)
                assert plan["status"] == "SUBMIT" and not plan["actions"]
            claims = plan.get("candidates", plan.get("witnesses", ()))
            turn.update(responseStatus=plan["status"], toolActions=len(plan["actions"]), claims=len(claims),
                        planBytes=len(json.dumps(plan, sort_keys=True, ensure_ascii=True, separators=(",", ":"))))
            packet = advance({"exchange": envelope, "plan": plan})
    except RegistryError as error:
        result["stop"] = error.code
    persisted = current()
    checkpoint = persisted["adaptiveCheckpoints"][repo]
    audit = checkpoint["supervisedUsage"]
    result["persistedState"] = persisted["state"]
    result["attempts"] = [{key: value for key, value in item.items() if key in (
        "attempt", "role", "outcome", "measurement", "reservedTokens", "sourceExcerptBytes", "payloadBytes", "responseDigest"
    )} for item in audit["attempts"]]
    if persisted["state"] != "AWAITING_APPROVAL":
        result["published"] = None
        assert store.published(actor="reader", policy=policy) is None
        return result
    staged = store.review(persisted["proposalId"], **auth)
    contribution = staged["contributions"][repo]
    assessment = contribution["adaptiveAssessment"]
    result["finalRequirements"] = [{key: item[key] for key in ("scope", "scopeId", "status", "reason") if key in item}
                                   for item in assessment["requirements"]]
    result["usage"] = packet["supervisedUsage"]["session"]
    try:
        store.publish(staged["id"], actor="publisher", policy=policy)
    except RegistryError as error:
        assert error.code == "APPROVAL_REQUIRED"
        result["earlyPublication"] = error.code
    else:
        raise AssertionError("Independent review was bypassed")
    store.approve(staged["id"], staged["digest"], actor="reviewer", policy=policy)
    active = store.publish(staged["id"], actor="publisher", policy=policy)
    result["published"] = {"revision": active["revision"], "reviewer": active["approvedBy"],
                           "publisher": active["publishedBy"]}
    with (patch.object(SnapshotReader, "read", side_effect=AssertionError("graph used source")) as read,
          patch.object(SnapshotReader, "_read", side_effect=AssertionError("graph used a blob")) as blob):
        graph = store.published(actor="reader", policy=policy)
        query = GraphQuery(graph, allowed=lambda *_: True)
        operation, = query.discover("Charge", kind="InterfaceOperation")["items"]
        trace = query.traverse([operation["id"]], direction="both",
                               edge_types=["REQUEST_SCHEMA", "RESPONSE_SCHEMA", "IMPLEMENTS_OPERATION", "INVOKES",
                                           "CONFIGURED_TARGET", "SELECTS_WORKLOAD"], budget=TraversalBudget(depth=2))
        result["graphOnly"] = {"operation": operation["id"], "relationCounts": dict(Counter(
            edge["type"] for edge in trace["assertions"])), "sourceReads": read.call_count + blob.call_count}
    return result


def execute(source, registry, checkout_script, comparator_script, reference):
    checkout = runpy.run_path(str(checkout_script))
    pin = checkout["PIN"]
    assert git(source, "rev-parse", "HEAD").decode().strip() == pin
    assert git(source, "rev-parse", "HEAD^{tree}").decode().strip() == checkout["PAYMENT"]["TREE"]
    assert not git(source, "status", "--porcelain")
    reads = read_plan(source, checkout)
    extents = {path: [source_extent(source, pin, action) for action in actions] for path, actions in reads.items()}
    result = {"sourceCommit": pin, "limits": {"attemptsPerRole": ROLE_CALLS, "sourceBytesPerPacket": REQUEST_BYTES,
        "sourceBytesPerSession": SESSION_BYTES, "reservedTokensPerAttempt": RESERVED_TOKENS,
        "toolsPerInvestigation": AdaptiveBudget().tool_calls, "claimsPerPlan": AdaptiveBudget().candidates},
        "proofReadExtents": extents}
    with TemporaryDirectory(prefix="kge-multiscope-") as temporary:
        root = Path(temporary)
        for case in ("multi", "checkout", "payment"):
            result[case] = rehearse(root / case, source, registry, checkout, reads, case)
        if result["multi"]["published"]:
            # Reference enters only after both role rehearsals and approved publication.
            store = RevisionStore(root / "multi/published", checkout["ENTERPRISE"])
            graph = store.published(actor="reader", policy=checkout["policy"])
            comparator = runpy.run_path(str(comparator_script))
            families = comparator["compare"](graph, json.loads(reference.read_text(encoding="utf-8")),
                blob=comparator["checkout_reader"]([f"{checkout['REPO']}={source}"]))["families"]
            result["multi"]["comparison"] = {name: {key: len(family[key]) for key in ("matched", "missing", "unresolved")}
                                              for name, family in families.items()}
    assert not git(source, "status", "--porcelain")
    return result


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for argument in ("source", "registry", "checkout_script", "comparator_script", "reference"):
        parser.add_argument(argument, type=Path)
    args = parser.parse_args()
    print(json.dumps(execute(*(path.resolve() for path in vars(args).values())), indent=2, sort_keys=True))
