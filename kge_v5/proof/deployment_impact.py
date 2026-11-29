"""Bind local deployment declarations to already independently verified RPC facts."""

from pathlib import PurePosixPath

from kge_v5.proof.deployment_manifest import (
    build_units, configured_service, declared_documents, image_workload, manifest_set, selected_service_port,
)
from kge_v5.proof.go_grpc_proof import connection_environment
from kge_v5.semantic import asset_id
from kge_v5.sources.evidence import EvidenceRegistry, Locator
from kge_v5.sources.registry import RegistryError, _digest


_MAX_FILES = 96
_MAX_BYTES = 2 * 1024 * 1024


def _verified_pairs(contribution, modules):
    review = contribution.get("semanticReview") or {}
    provenance = review.get("verificationProvenance", {})
    consumers, handlers = (provenance.get(name, {}) for name in ("grpcConsumerTargets", "grpcImplementationTargets"))
    if not consumers or not handlers:
        return
    candidates = {row["id"]: row for row in review["candidates"] if row["outcome"] == "supported"}
    repo = contribution["repositoryId"]
    edges = contribution["assertions"]
    nodes = {item["id"]: item for item in contribution["concepts"]}
    for key, relation in sorted(consumers.items()):
        invoke = candidates.get(key)
        target = candidates.get(relation["operationCandidateId"])
        if not invoke or invoke["kind"] != "invoke" or not target or target["kind"] != "operation":
            continue
        reference = asset_id("reference", repo, invoke["attributes"])
        operation = asset_id("operation", repo, target["attributes"])
        anchor = review["evidence"][invoke["anchorEvidenceId"]]
        incoming = [edge for edge in edges if edge["type"] == "INVOKES" and edge["to"] == reference
                    and nodes.get(edge["from"], {}).get("kind") == "Invocation"
                    and invoke["anchorEvidenceId"] in edge["evidenceIds"]
                    and nodes[nodes[edge["from"]]["ownerId"]]["properties"]["symbol"] == invoke["attributes"]["symbol"]]
        handler_anchors = {row["anchorEvidenceId"] for identity, proof in handlers.items()
                           if proof["operationCandidateId"] == target["id"] and (row := candidates.get(identity))}
        implementation = [edge for edge in edges if edge["type"] == "IMPLEMENTS_OPERATION" and edge["to"] == operation
                          and handler_anchors.intersection(edge["evidenceIds"])]
        if len(incoming) != 1 or len(implementation) != 1:
            continue
        call, = incoming
        handler, = implementation
        caller_module = nodes[nodes[call["from"]]["ownerId"]]["ownerId"]
        server_module = nodes[handler["from"]]["ownerId"]
        if caller_module in modules and server_module in modules and caller_module != server_module:
            yield call, handler, anchor, invoke["attributes"]["symbol"], caller_module, server_module


def _resource(item):
    return {"resourceName": item.name, "namespace": item.namespace}


def prove_deployment(reader, contribution, registry):
    """Read a bounded authorized declaration set and retain independent partial facts."""
    repository = contribution["repositoryId"]
    modules = {row["id"]: row["sourcePath"] for row in registry.get("modules", ())
               if row["repositoryId"] == repository and "sourcePath" in row}
    pairs = tuple(_verified_pairs(contribution, modules))
    if not pairs:
        return None, {}
    needed = {item for pair in pairs for item in pair[-2:]}
    contexts = {modules[item]: item for item in needed}
    files = {row["path"]: row["bytes"] for row in reader.inventory["files"]}
    tracker, evidence, cache = EvidenceRegistry(), {}, {}
    proof = {"builds": [], "targets": [], "gaps": []}
    gaps = set()
    used = 0

    def read(path):
        nonlocal used
        if path not in files:
            return None
        if path not in cache:
            if len(cache) >= _MAX_FILES or used + files[path] > _MAX_BYTES:
                gaps.add("DEPLOYMENT_PROOF_BUDGET")
                return None
            used += files[path]
            try:
                text = reader.read(Locator(path))
            except RegistryError as error:
                if error.code not in {"EVIDENCE_MISSING", "EVIDENCE_CHANGED", "UNSUPPORTED_FORMAT", "ACCESS_DENIED"}:
                    raise
                gaps.add("DEPLOYMENT_EVIDENCE_UNAVAILABLE")
                text = None
            cache[path] = text if text is not None and "[REDACTED]" not in text else None
        return cache[path]

    def cite(paths):
        ids = []
        for path in paths:
            record = tracker._record_text(reader, Locator(path), cache[path])
            evidence[record["id"]] = record
            ids.append(record["id"])
        return sorted(set(ids))

    if reader.inventory.get("truncated"):
        proof["gaps"] = ["DEPLOYMENT_INVENTORY_INCOMPLETE"]
        return proof, {}
    configurations = {}
    for path in sorted(files):
        if PurePosixPath(path).name not in {"skaffold.yaml", "skaffold.yml"}:
            continue
        for document in declared_documents(read(path)):
            metadata = document.get("metadata") if document else None
            name = metadata.get("name") if isinstance(metadata, dict) else None
            if not isinstance(name, str) or not name:
                continue
            configurations.setdefault((path, str(name)), []).append(document)

    candidates = {}
    for (path, name), documents in configurations.items():
        if len(documents) != 1:
            gaps.add("DEPLOYMENT_CONFIGURATION_AMBIGUOUS")
            continue
        document, = documents
        for build in build_units(document, path, contexts, read):
            candidates.setdefault(contexts[build.context], []).append((build, document, path, name))

    manifest_cache, builds, workloads = {}, {}, {}
    for module in sorted(needed):
        matches = candidates.get(module, ())
        if len(matches) != 1:
            gaps.add("DEPLOYMENT_BUILD_CONTEXT_UNPROVED")
            continue
        (build, document, path, name), = matches
        row = {"module": module, "context": build.context, "definition": build.definition, "image": build.image,
               "declaration": path, "configuration": name, "evidenceIds": cite((path, build.definition))}
        proof["builds"].append(row)
        builds[module] = row
        identity = path, name
        if identity not in manifest_cache:
            manifest_cache[identity] = manifest_set(document, path, files, read)
        manifests = manifest_cache[identity]
        if manifests is None:
            gaps.add("DEPLOYMENT_MANIFEST_SET_UNPROVED")
            continue
        manifest_identity = "manifest-set:" + _digest((repository, path, name, manifests.index))
        match = image_workload(manifests, build.image)
        if match is None:
            gaps.add("DEPLOYMENT_WORKLOAD_IMAGE_UNPROVED")
            continue
        workload, container = match
        membership = cite((manifests.index, *manifests.paths))
        proof_ids = sorted(set(row["evidenceIds"]) | set(membership))
        row["workload"] = {**_resource(workload), "manifestSet": manifest_identity, "container": str(container["name"]),
                           "evidenceIds": proof_ids, "resourceEvidenceIds": membership}
        workloads[module] = manifests, workload, container

    for call, handler, anchor, symbol, caller, server in pairs:
        if caller not in workloads:
            continue
        source = read(anchor["path"])
        if source is None:
            gaps.add("DEPLOYMENT_CONNECTION_UNPROVED")
            continue
        try:
            tracker.verify(reader, anchor)
        except RegistryError as error:
            if error.code not in {"EVIDENCE_MISSING", "EVIDENCE_CHANGED", "ACCESS_DENIED"}:
                raise
            gaps.add("DEPLOYMENT_EVIDENCE_UNAVAILABLE")
            continue
        key = connection_environment(source, anchor, symbol, files)
        if key is None:
            gaps.add("DEPLOYMENT_CONNECTION_UNPROVED")
            continue
        manifests, workload, container = workloads[caller]
        endpoint = configured_service(manifests, workload, container, key)
        if endpoint is None:
            gaps.add("DEPLOYMENT_CONFIGURED_SERVICE_UNPROVED")
            continue
        service, address, port = endpoint
        caller_workload = builds[caller]["workload"]
        proof_ids = sorted(set(caller_workload["evidenceIds"]) | set(call["evidenceIds"]) | set(cite((anchor["path"],))))
        row = {"invocation": call["from"], "reference": call["to"], "operation": handler["to"],
               "handler": handler["from"], "callerModule": caller, "service": {**_resource(service),
                   "manifestSet": caller_workload["manifestSet"], "resourceEvidenceIds": caller_workload["resourceEvidenceIds"]},
               "environmentKey": key, "address": address, "port": port, "protocol": "TCP", "evidenceIds": proof_ids}
        proof["targets"].append(row)
        if server in workloads and workloads[server][0] is manifests and (
            target := selected_service_port(manifests, service, port, *workloads[server][1:])
        ) is not None:
            server_workload = builds[server]["workload"]
            row["selection"] = {"module": server, "targetPort": target, "container": server_workload["container"],
                                "evidenceIds": server_workload["evidenceIds"]}
        else:
            gaps.add("DEPLOYMENT_SERVICE_TARGET_UNPROVED")
    proof["gaps"] = sorted(gaps)
    return proof, evidence
