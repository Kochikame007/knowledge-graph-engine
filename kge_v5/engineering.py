"""Normalize pinned engineering declarations into compact records and typed links."""

from collections import defaultdict
from pathlib import PurePosixPath
import re


def _package(fact):
    kind = fact["kind"]
    if kind == "dependency.maven.declared":
        parts = (fact.get("groupId"), fact.get("artifactId"))
        if all(isinstance(part, str) and re.fullmatch(r"[\w.-]+", part) for part in parts):
            return "maven", ":".join(parts)
    elif kind == "dependency.npm.declared" and re.fullmatch(r"(?:@[\w.-]+/)?[\w.-]+", fact["name"]):
        return "npm", fact["name"]
    elif kind == "dependency.python.declared":
        match = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)(?=\s|[\[<>=!~;@]|$)", fact["requirement"])
        if match:
            return "pypi", re.sub(r"[-_.]+", "-", match[1]).lower()
    return None


def engineering_projection(registry, contributions, concepts, assertions, identity, assertion):
    result = {}
    for repo, contribution in sorted(contributions.items()):
        records = [fact for fact in contribution["engineeringCandidates"]
                   if fact["kind"].startswith(("build.", "config.", "dependency.", "pipeline."))]
        if "engineeringSchemaVersion" not in contribution:
            result[repo] = records
            continue
        modules = sorted((item for item in registry.get("modules", [])
                          if item["repositoryId"] == repo and "sourcePath" in item and item["id"] in concepts),
                         key=lambda item: (-len(PurePosixPath(item["sourcePath"]).parts), item["id"]))
        sources = contribution["evidence"]
        scoped = defaultdict(list)
        for fact in records:
            paths = {sources[key]["path"] for key in fact["evidenceIds"]}
            path = next(iter(paths)) if len(paths) == 1 else None
            module = next((item for item in modules if path is not None and (
                item["sourcePath"] == "." or PurePosixPath(item["sourcePath"]) in PurePosixPath(path).parents)), None)
            app = (None if module and module.get("ownershipMode") == "independent" else
                   fact.get("applicationId", module.get("applicationId") if module else contribution["applicationId"]))
            owner = module["id"] if module else app or repo
            if owner is None or path is None:
                continue
            claim_class = "source-observed" if fact["kind"] == "config.binding" else "declared"
            scoped[(owner, path)].append({**fact, "applicationId": app, "claimClass": claim_class,
                                          **({"moduleId": module["id"]} if module else {})})
        result[repo] = [fact for key in sorted(scoped) for fact in scoped[key]]

        def node(kind, identifier, owner, label, citations, **attributes):
            concepts.setdefault(identifier, {
                "id": identifier, "kind": kind, "ownerId": owner, "name": label,
                "contributionId": repo, "evidenceIds": sorted(citations), "properties": attributes,
            })
            return identifier

        def link(source, relation, target, citations, **properties):
            statement = assertion(source, relation, target, contributionId=repo,
                                  evidenceIds=sorted(citations), properties=properties or {"claimClass": "declared"})
            previous = assertions.get(statement["id"])
            if previous is not None:
                statement["evidenceIds"] = sorted({*statement["evidenceIds"], *previous["evidenceIds"]})
                if "uses" in properties:
                    uses = {identity("use", item): item for item in
                            (*previous["properties"]["uses"], *properties["uses"])}
                    statement["properties"]["uses"] = [uses[key] for key in sorted(uses)]
            assertions[statement["id"]] = statement

        for (owner, path), facts in sorted(scoped.items()):
            for fact in facts:
                kind, citations = fact["kind"], fact["evidenceIds"]
                if kind in {"build.maven-project", "build.npm-package", "build.project-target"}:
                    name = PurePosixPath(path).name
                    definition = node("BuildDefinition", identity("build", repo, owner, path),
                                      owner, name, citations, source=path)
                    link(owner, "BUILD_DEFINED_BY", definition, citations)
                if package := _package(fact):
                    ecosystem, name = package
                    package_id = identity("package", ecosystem, name)
                    concepts.setdefault(package_id, {"id": package_id, "kind": "DependencyPackage",
                                                     "name": name, "properties": {"ecosystem": ecosystem,
                                                                                  "catalog": "declared-usage"}})
                    usage = {key: fact[key] for key in ("scope", "profile", "declaredVersion", "range", "requirement")
                             if key in fact}
                    link(owner, "DEPENDS_ON_LIBRARY", package_id, citations, claimClass="declared", uses=[usage])
                if kind == "config.binding" and fact.get("adapter") == "java-spring" and fact.get("symbol"):
                    key, label = fact["name"], fact["symbol"]
                    config = node("ConfigurationKey", identity("configuration", repo, owner, key),
                                  owner, key, citations, key=key)
                    source = node("CodeSymbol", identity("symbol", repo, [path], label),
                                  fact["applicationId"] or repo, label, citations, symbol=label)
                    link(source, "CONFIGURED_BY", config, citations, claimClass="source-observed")
            workflow = next((fact for fact in facts if fact["kind"] == "pipeline.workflow.declared"), None)
            if workflow is None:
                continue
            pipeline = node("Pipeline", identity("pipeline", repo, path), owner, workflow["name"],
                            workflow["evidenceIds"], triggers=workflow["triggers"])
            link(owner, "DELIVERED_BY", pipeline, workflow["evidenceIds"])
            jobs = {}
            for fact in facts:
                if fact["kind"] != "pipeline.job.declared":
                    continue
                name = fact["name"]
                jobs[name] = node("PipelineJob", identity("pipeline-job", repo, path, name),
                                  owner, name, fact["evidenceIds"], pipelineId=pipeline)
                link(owner, "DELIVERED_BY", jobs[name], fact["evidenceIds"])
            for fact in facts:
                if fact["kind"] == "pipeline.job.declared":
                    for target in fact["needs"]:
                        if target in jobs:
                            link(jobs[fact["name"]], "NEEDS", jobs[target], fact["evidenceIds"])
                elif fact["kind"] == "pipeline.artifact.declared" and fact["job"] in jobs:
                    name = fact["name"]
                    artifact = node("Artifact", identity("artifact", repo, path, name),
                                    owner, name, fact["evidenceIds"], claimClass="declared")
                    link(jobs[fact["job"]], "PRODUCES", artifact, fact["evidenceIds"])
    return result
