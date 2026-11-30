"""Project trusted deployment proof records into governed canonical topology."""

from kge_v5.graph.ontology import ModelError, binding_target, deployment_resource_id
from kge_v5.sources.registry import _digest


def deployment_projection(registry, contributions, concepts, assertions, bindings, evidence, identity, assertion):
    admitted = False
    modules = {row["id"]: row for row in registry.get("modules", ())}
    targets = {binding["referenceId"]: binding_target(binding) for binding in bindings}
    for repo, contribution in sorted(contributions.items()):
        proof = contribution.get("deploymentProof")
        if not proof:
            continue

        def citations(keys):
            if not keys or any(
                evidence.get(key, {}).get("repositoryId") != repo
                or evidence[key].get("snapshotId") != contribution["snapshotId"] for key in keys
            ):
                raise ModelError("INVALID_DEPLOYMENT_EVIDENCE", repo)
            return keys

        def save(bucket, record):
            previous = bucket.setdefault(record["id"], record)
            if previous != record:
                raise ModelError("CONTRIBUTION_CONFLICT", record["id"])
            return record["id"]

        def node(kind, key, owner, name, keys, properties, **fields):
            return save(concepts, {"id": key, "kind": kind, "ownerId": owner, "name": name,
                                   "contributionId": repo, "evidenceIds": citations(keys), "properties": properties,
                                   **fields})

        def edge(source, relation, target, keys, *, build=False, **fields):
            properties = {"claimClass": "declared", **fields}
            row = assertion(source, relation, target, contributionId=repo, evidenceIds=citations(keys),
                            properties=properties, **({"deploymentBuild": 1} if build else {}))
            if relation == "SELECTS_WORKLOAD":
                row["id"] = "assert:" + _digest((row["id"], fields["protocol"], fields["port"]))
            save(assertions, row)

        def resource(kind, fields):
            properties = {"claimClass": "declared", **{key: fields[key] for key in
                                                       ("manifestSet", "namespace", "resourceName")}}
            return node(kind, deployment_resource_id(kind, repo, properties), repo, fields["resourceName"],
                        fields["resourceEvidenceIds"], properties)

        for row in proof.get("declarations", ()):
            if row.get("proofVersion") != 1:
                raise ModelError("INVALID_DEPLOYMENT_DECLARATION", repo)
            service = resource("KubernetesService", row["service"]) if "service" in row else None
            workload = resource("KubernetesDeployment", row["workload"]) if "workload" in row else None
            if service and workload and (endpoint := row.get("endpoint")):
                edge(service, "SELECTS_WORKLOAD", workload, row["evidenceIds"], **endpoint)
            admitted = admitted or bool(service or workload)

        workloads = {}
        for row in proof["builds"]:
            module = row["module"]
            registered = modules.get(module, {})
            if (registered.get("repositoryId") != repo or registered.get("sourcePath") != row["context"]
                    or concepts.get(module, {}).get("kind") != "Module"):
                continue
            build = node("BuildDefinition", identity("skaffold-build", repo, module, row["declaration"],
                                                     row["configuration"], row["definition"], row["image"]),
                         module, row["definition"], row["evidenceIds"],
                         {"buildSystem": "skaffold", "source": row["definition"], "context": row["context"],
                          "declaration": row["declaration"]}, deploymentBuild=1)
            artifact = node("Artifact", identity("skaffold-image", repo, module, build, row["image"]),
                            module, row["image"], row["evidenceIds"],
                            {"claimClass": "declared", "image": row["image"]}, deploymentBuild=1)
            edge(module, "BUILD_DEFINED_BY", build, row["evidenceIds"], build=True)
            edge(build, "PRODUCES", artifact, row["evidenceIds"], build=True)
            if workload := row.get("workload"):
                deployment = resource("KubernetesDeployment", workload)
                edge(artifact, "DECLARED_IMAGE_OF", deployment, workload["evidenceIds"],
                     container=workload["container"])
                workloads[module] = deployment
                admitted = True
        invocation_edges = {(item["from"], item["to"]) for item in contribution["assertions"]
                            if item["type"] == "INVOKES"}
        handler_edges = {(item["from"], item["to"]) for item in contribution["assertions"]
                         if item["type"] == "IMPLEMENTS_OPERATION"}
        for row in proof["targets"]:
            invocation, reference, operation = (row[key] for key in ("invocation", "reference", "operation"))
            if (row["callerModule"] not in workloads or targets.get(reference) != operation
                    or (invocation, reference) not in invocation_edges
                    or (row["handler"], operation) not in handler_edges):
                continue
            service = resource("KubernetesService", row["service"])
            endpoint = {key: row[key] for key in ("port", "protocol")}
            edge(invocation, "CONFIGURED_TARGET", service, row["evidenceIds"], **endpoint,
                 environmentKey=row["environmentKey"], address=row["address"])
            if (selection := row.get("selection")) and selection["module"] in workloads:
                edge(service, "SELECTS_WORKLOAD", workloads[selection["module"]], selection["evidenceIds"], **endpoint,
                     targetPort=selection["targetPort"], container=selection["container"])
            admitted = True
    return admitted
