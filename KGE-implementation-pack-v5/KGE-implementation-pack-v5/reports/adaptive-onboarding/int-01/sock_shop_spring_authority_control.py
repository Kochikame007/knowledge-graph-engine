"""Replay the preserved QE source fixture and a same-package refresh offline."""

import argparse
import json
from pathlib import Path
from shutil import move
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


def provider_facts(store):
    graph = store.published(**READER)
    operations = {row["id"]: row for row in graph["concepts"].values() if row["kind"] == "APIOperation"
                  and row["properties"]["method"] == "POST" and row["properties"]["path"] == PROVIDER_PATH}
    links = {row["id"]: row for row in graph["assertions"].values()
             if row["from"] in operations and row["type"] == "HANDLED_BY"}
    handlers = {row["to"]: graph["concepts"][row["to"]] for row in links.values()}
    citations = {key: graph["evidence"][key] for row in (*operations.values(), *links.values(), *handlers.values())
                 for key in row["evidenceIds"]}
    return operations, handlers, links, citations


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
        previous = start
        counter = 0

        def check_refresh(expected, change, *, renamed=False):
            nonlocal previous, counter
            counter += 1
            commit = pin(source, change)
            if renamed:
                assert git(source, "diff", "--name-status", "--find-renames", previous, commit).startswith("R")
            approved = approve_source(workspace, onboarding, commit)
            plan = runtime.create([approved], mode="deterministic", refresh_from={REPO: previous}, **OPERATOR)
            job, = runtime.run_next(plan["id"], [approved], **OPERATOR)["jobs"]
            assert job["state"] == "AWAITING_APPROVAL", job
            publish(store, job["proposalId"])
            revision = check_provider(store, expected)

            fresh_store = RevisionStore(root / f"fresh-store-{counter}", ENTERPRISE)
            fresh = IngestionRuntime(onboarding, IngestionQueue(root / f"fresh-queue-{counter}", workspace,
                                                                ENTERPRISE, fresh_store), fresh_store)
            fresh_plan = fresh.create([approved], mode="deterministic", **OPERATOR)
            fresh_job, = fresh.run_next(fresh_plan["id"], [approved], **OPERATOR)["jobs"]
            assert fresh_job["state"] == "AWAITING_APPROVAL", fresh_job
            publish(fresh_store, fresh_job["proposalId"])
            fresh_revision = check_provider(fresh_store, expected)
            assert provider_facts(store) == provider_facts(fresh_store)
            print(json.dumps({"change": change, "commit": commit, "routeAndHandler": expected,
                              "revision": revision, "freshRevision": fresh_revision, "graphSourceReads": 0},
                             sort_keys=True))
            previous = commit

        original = source / "fixture" / "DifferentFile.java"
        other = source / "other" / "Outside.java"
        other.parent.mkdir()
        renamed = source / "fixture" / "Renamed.java"
        # Keep a rename recognizable after changing one package line.
        declaration = "package fixture;\n" + "// checked-in fabricated control annotation\n" * 8 + "@interface RequestMapping {}\n"
        original.write_text(declaration, encoding="utf-8")
        check_refresh(False, "Add competing same-package annotation")
        original.unlink()
        check_refresh(True, "Remove competing same-package annotation")
        assert git(source, "rev-parse", f"{previous}^{{tree}}") == git(source, "rev-parse", f"{start}^{{tree}}")
        other.write_text(declaration.replace("package fixture", "package other"), encoding="utf-8")
        check_refresh(True, "Add unrelated-package annotation")
        move(other, original)
        original.write_text(declaration, encoding="utf-8")
        check_refresh(False, "Rename annotation into affected package", renamed=True)
        move(original, renamed)
        check_refresh(False, "Rename within affected package", renamed=True)
        move(renamed, other)
        other.write_text(declaration.replace("package fixture", "package other"), encoding="utf-8")
        check_refresh(True, "Rename annotation into unrelated package", renamed=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    args = parser.parse_args()
    for name in ("Good.java", "Shadowed.java"):
        with TemporaryDirectory(prefix="kge-spring-authority-") as directory:
            run(Path(directory), args.fixture.resolve(), name)
