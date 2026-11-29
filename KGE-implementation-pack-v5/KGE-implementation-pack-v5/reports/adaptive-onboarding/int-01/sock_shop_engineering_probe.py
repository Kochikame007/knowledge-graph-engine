import argparse
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from kge_v5.acquisition.adaptive import acquisition_strategy
from kge_v5.acquisition.java_spring import _java
from kge_v5.acquisition.mechanism_catalog import MECHANISMS
from kge_v5.acquisition.mechanisms import PartialInspection
from kge_v5.agents import RoleAdapter
from kge_v5.execution import AdapterFactory
from kge_v5.graph.publication import RevisionStore
from kge_v5.graph.reconcile import _binding_candidates
from kge_v5.orchestration.lifecycle import GuidedSessions, preflight
from kge_v5.orchestration.queue import IngestionQueue
from kge_v5.orchestration.runtime import IngestionRuntime
from kge_v5.sources.onboarding import SourceOnboarding
from kge_v5.sources.registry import RegistryError, approve_registry, setup
from kge_v5.sources.source import LocalBinding, propose_source_scope

parser = argparse.ArgumentParser(description="Replay the offline Sock Shop engineering preflight")
parser.add_argument("source_root", type=Path)
root = parser.parse_args().source_root.resolve()
pins = {"front-end":"52dee656f4423be041619bbb090205f912e00113",
        "carts":"f4e80051668c6a83359c41b03a27baefa590adc8",
        "microservices-demo":"9dff06fae4981921caec6a62393a6ebfce4b3e3f"}
trees = {
    "front-end": "c6af37e72e9194d926f433fdb9162ac4dfd7562c",
    "carts": "719295945b54ceb23df335590a4c39fc584209ca",
    "microservices-demo": "176646b694c35ce328b0949f7acd0001bbc7a6e3",
}

def local_git(directory, *args):
    return subprocess.check_output(["git", "-C", directory, *args], text=True).strip()

for name, pin in pins.items():
    path = str(root / name)
    assert local_git(path, "rev-parse", "HEAD") == pin, name
    assert local_git(path, "rev-parse", "HEAD^{tree}") == trees[name], name
    assert not local_git(path, "status", "--porcelain"), name

enterprise = "enterprise:sock-engineering"
calls = []
def generation(_):
    calls.append("generation")
    raise AssertionError("dispatch forbidden in engineering preflight")
def verification(_):
    calls.append("verification")
    raise AssertionError("dispatch forbidden in engineering preflight")

def policy(actor, operation, scope):
    if operation in ("approve_registry", "approve_source_scope"):
        return actor == "reviewer"
    return actor == "operator"

auth = {"actor": "operator", "policy": policy}
with TemporaryDirectory(prefix="sock-engineering-") as tmp:
    temp = Path(tmp)
    ws = temp / "knowledge"
    ws.mkdir()
    delta = setup(ws, {"enterpriseId": enterprise, "repositories": [
        {"id":"repo:"+name, "name":name} for name in pins]}, **auth)
    approve_registry(ws, delta, delta["digest"], actor="reviewer", policy=policy)
    invalid_http = None
    try:
        setup(ws, {"enterpriseId": enterprise, "providerMappings": [
            {"serviceKey":"carts", "repositoryId":"repo:carts","protocol":"http","namespace":"sock-shop"}]}, **auth)
    except RegistryError as error:
        invalid_http = error.code
    assert invalid_http == "INVALID_SCOPE", invalid_http
    mapping = setup(ws, {"enterpriseId": enterprise, "providerMappings": [
        {"serviceKey":"carts", "repositoryId":"repo:carts"}]}, **auth)
    assert mapping["changes"]["providerMappings"] == [{"serviceKey":"carts","repositoryId":"repo:carts"}]
    try:
        approve_registry(ws, mapping, mapping["digest"], **auth)
    except RegistryError as error:
        assert error.code == "ACCESS_DENIED", error.code
    else:
        raise AssertionError("Unapproved mapping authority")
    # Deliberately leave the engineering preflight without a provider mapping.
    store = RevisionStore(temp / "published", enterprise)
    queue = IngestionQueue(temp / "queue", ws, enterprise, store)
    onboarding = SourceOnboarding(ws, temp / "sources", enterprise)
    guided = GuidedSessions(temp / "sessions", ws, enterprise, queue)
    factory = AdapterFactory({"engine-control":{
        "generation":lambda:RoleAdapter("engine-generation","offline:generation",generation),
        "verification":lambda:RoleAdapter("engine-verification","offline:verification",verification)}})
    runtime = IngestionRuntime(onboarding, queue, store, adapter_factory=factory)
    approvals = []
    sources = []
    for name, pin in pins.items():
        src = root / name
        repo = "repo:" + name
        onboarding.bind(LocalBinding(repo, src), **auth)
        proposal = propose_source_scope(ws, enterprise, repo, pin, **auth)
        approvals.append(onboarding.approve(proposal, proposal["digest"], actor="reviewer", policy=policy))
        sources.append({"location":str(src),"repositoryId":repo,"commit":pin})
    session = guided.save({"mode":"adaptive","profile":"engine-control","objective":"Inspect scoped HTTP dependencies",
        "sources":sources,"knowledgeRequirements":[
            {"repositoryId":"repo:front-end","category":"call","format":".js"},
            {"repositoryId":"repo:carts","category":"api","format":".java"},
            {"repositoryId":"repo:microservices-demo","category":"delivery","format":".yml"}]}, **auth)
    ready = preflight(session, approvals, runtime, policy_version="sock-engineering-offline", **auth)
    assert ready["readyForGeneration"] and len(ready["jobs"]) == 3
    print("preflight", ready["readyForGeneration"], ready["checks"])
    for job in ready["jobs"]:
        for item in job["acquisition"]["requirements"]:
            print(job["repositoryId"], job["inventory"], item["requirement"], [(scope["path"],
                  scope["status"], acquisition_strategy(item,scope,adaptive=True), scope["observedUnits"],
                  scope["samplePaths"], [(m["id"],m["version"]) for m in scope["mechanisms"]])
                 for scope in item["scopes"]][:10])
    assert not calls
    print("typed http mapping rejected:", invalid_http, "legacy proposal accepted, operator approval denied")
p = "src/main/java/works/weave/socks/cart/controllers/ItemsController.java"
try:
    facts = _java(Path(p), (root / "carts" / p).read_text(encoding="utf-8"))
except PartialInspection as error:
    facts = error.facts
    print("java inspection", str(error))
print("ItemsController compiled candidates", json.dumps(facts))
assert len(facts) == 1 and facts[0]["method"] == "DELETE", facts
for file in ("api/cart/index.js", "deploy/kubernetes/manifests/02-carts-svc.yml",
             "deploy/kubernetes/manifests/01-carts-dep.yaml", "deploy/docker-compose/docker-compose.yml"):
    print(file, [m.id for m in MECHANISMS.declarations_for(Path(file))])

# Matcher mechanics only. These objects are invented and bypass publication.
ref = {"kind": "ExternalReference", "id": "ref",
       "properties": {"serviceKey": "sample", "method": "GET", "path": "/records", "version": ""}}
operation = {"kind": "APIOperation", "id": "api", "ownerId": "repo:sample",
             "properties": {"method": "GET", "path": "/records", "version": ""}}
approved = {"serviceKey": "sample", "repositoryId": "repo:sample", "approvalId": "approval:control"}
concepts = {"ref": ref, "api": operation}
bindings, unresolved = _binding_candidates(concepts, [approved])
assert len(bindings) == 1 and bindings[0]["apiId"] == "api" and not unresolved
for mappings in ([], [{**approved, "repositoryId": "repo:other"}]):
    assert not _binding_candidates(concepts, mappings)[0]
for change in ({"method": "POST"}, {"path": "/elsewhere"}, {"version": "v2"}):
    modified = {**operation, "properties": {**operation["properties"], **change}}
    assert not _binding_candidates({**concepts, "api": modified}, [approved])[0]
assert not _binding_candidates({**concepts, "same-key": {**operation, "id": "other"}}, [approved])[0]
print("legacy matcher: exact bind and six missing, wrong, or ambiguous key controls passed")
