"""Replay the preserved QE source fixture and a same-package refresh offline."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from sock_shop_post_control import PROVIDER_PATH, git, policy

from kge_v5.graph.publication import RevisionStore
from kge_v5.graph.query import GraphQuery
from kge_v5.orchestration.lifecycle import GuidedSessions, preflight
from kge_v5.orchestration.queue import IngestionQueue
from kge_v5.orchestration.runtime import IngestionRuntime
from kge_v5.sources.evidence import SnapshotReader
from kge_v5.sources.onboarding import SourceOnboarding
from kge_v5.sources.registry import approve_registry, setup
from kge_v5.sources.source import LocalBinding, propose_source_scope


ENTERPRISE = "enterprise:spring-authority-control"
REPO = "repo:annotation-control"
OPERATOR = {"actor": "operator", "policy": policy}
REVIEWER = {"actor": "reviewer", "policy": policy}
READER = {"actor": "reader", "policy": policy}


def pin(source, message):
    git(source, "add", ".")
    git(source, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
        "-c", "commit.gpgsign=false", "commit", "-qm", message)
    return git(source, "rev-parse", "HEAD")


def approve_source(workspace, onboarding, commit):
    proposed = propose_source_scope(workspace, ENTERPRISE, REPO, commit, **OPERATOR)
    return onboarding.approve(proposed, proposed["digest"], **REVIEWER)


def publish(store, proposed):
    change = store.review(proposed, **OPERATOR)
    store.approve(change["id"], change["digest"], **REVIEWER)
    store.publish(change["id"], actor="publisher", policy=policy)


def check_provider(store, expected):
    with (patch.object(SnapshotReader, "read", side_effect=AssertionError("graph source read")) as read,
          patch.object(SnapshotReader, "_read", side_effect=AssertionError("graph blob read")) as raw):
        graph = store.published(**READER)
        routes = [row for row in graph["concepts"].values() if row["kind"] == "APIOperation"
                  and row["properties"]["method"] == "POST" and row["properties"]["path"] == PROVIDER_PATH]
        handlers = [row for row in graph["concepts"].values() if row["kind"] == "CodeSymbol"
                    and row["properties"]["symbol"] == "addToCart"]
        assert len(routes) == len(handlers) == int(expected), (routes, handlers)
        if expected:
            query = GraphQuery(graph, allowed=lambda *_: True)
            operation, handler = routes[0]["id"], handlers[0]["id"]
            assert query.paths(operation, handler, edge_types={"HANDLED_BY"})["paths"]
            assert query.paths(handler, operation, direction="incoming", edge_types={"HANDLED_BY"})["paths"]
        assert read.call_count == raw.call_count == 0
    return graph["revision"]


def run(root, fixture, controller):
    source, workspace = root / "src", root / "knowledge"
    source.mkdir()
    workspace.mkdir()
    for origin in sorted(fixture.rglob("*.java")):
        if origin.parent.name == "fixture" and origin.name != controller:
            continue
        destination = source / origin.relative_to(fixture)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(origin.read_bytes())
    assert (source / "fixture" / controller).is_file()
    git(source, "init", "--quiet", "--object-format=sha1")
    git(source, "config", "core.autocrlf", "false")
    start = pin(source, "Pin fabricated authority fixture")

    registry = setup(workspace, {"enterpriseId": ENTERPRISE, "repositories": [
        {"id": REPO, "name": "Annotation control"}]}, **OPERATOR)
    approve_registry(workspace, registry, registry["digest"], **REVIEWER)
    store = RevisionStore(root / "store", ENTERPRISE)
    queue = IngestionQueue(root / "queue", workspace, ENTERPRISE, store)
    onboarding = SourceOnboarding(workspace, root / "sources", ENTERPRISE)
    onboarding.bind(LocalBinding(REPO, source), **OPERATOR)
    runtime = IngestionRuntime(onboarding, queue, store)
    guided = GuidedSessions(root / "sessions", workspace, ENTERPRISE, queue)
    approval = approve_source(workspace, onboarding, start)
    session = guided.save({"mode": "deterministic", "objective": "Read declared HTTP routes",
                           "sources": [{"repositoryId": REPO, "location": str(source), "commit": start}],
                           "knowledgeRequirements": [{"category": "api", "repositoryId": REPO}]}, **OPERATOR)
    readiness = preflight(session, [approval], runtime, policy_version="spring-authority-offline", **OPERATOR)
    session = guided.save_readiness(session, readiness, **OPERATOR)
    staged = guided.run(session, readiness["planDigest"], runtime,
                        policy_version="spring-authority-offline", **OPERATOR)
    publish(store, staged["proposalId"])
    positive = controller == "Good.java"
    print(json.dumps({"controller": controller, "revision": check_provider(store, positive),
                      "routeAndHandler": positive, "graphSourceReads": 0}, sort_keys=True))

    if positive:
        (source / "fixture" / "DifferentFile.java").write_text(
            "package fixture;\n@interface RequestMapping {}\n", encoding="utf-8")
        next_commit = pin(source, "Add competing same-package annotation")
        updated = approve_source(workspace, onboarding, next_commit)
        plan = runtime.create([updated], mode="deterministic", refresh_from={REPO: start}, **OPERATOR)
        job, = runtime.run_next(plan["id"], [updated], **OPERATOR)["jobs"]
        assert job["state"] == "AWAITING_APPROVAL", job
        publish(store, job["proposalId"])
        print(json.dumps({"revision": check_provider(store, False), "refreshRemovedRouteAndHandler": True,
                          "graphSourceReads": 0}, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    args = parser.parse_args()
    for name in ("Good.java", "Shadowed.java"):
        with TemporaryDirectory(prefix="kge-spring-authority-") as directory:
            run(Path(directory), args.fixture.resolve(), name)
