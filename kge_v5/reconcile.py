"""Stage repository contributions and resolve approved references."""

from copy import deepcopy
from pathlib import PurePosixPath

from kge_v5.evidence import Locator
from kge_v5.ontology import ModelError, build_model
from kge_v5.registry import COLLECTIONS, _digest


def _id(prefix, *parts):
    return f"{prefix}:" + _digest(parts)


def _assertion(source, relation, target, **fields):
    return {"id": _id("assert", source, relation, target, fields.get("contributionId"), fields.get("callSite")),
            "from": source, "type": relation, "to": target, **fields}


def _registry_graph(registry):
    concepts = []
    assertions = []
    kinds = {
        "journeys": "Journey", "discoveries": "Discovery", "appCodes": "AppCode",
        "applications": "Application", "repositories": "Repository", "modules": "Module",
    }
    for collection in COLLECTIONS:
        for record in registry.get(collection, []):
            item_id = record["id"]
            attributes = {name: record[name] for name in ("code", "purpose") if name in record}
            concepts.append({"id": item_id, "kind": kinds[collection],
                             "name": record.get("name", record.get("code", item_id)), "properties": attributes})
            for field in ("parentId", "appCodeId", "repositoryId", "applicationId"):
                if field in record:
                    assertions.append(_assertion(record[field], "CONTAINS", item_id))
            assertions.extend(_assertion(item_id, "PARTICIPATES", target) for target in
                              (*record.get("discoveryRefs", []), *record.get("appCodeRefs", [])))
            assertions.extend(_assertion(item_id, "USES", target, legacy=True)
                              for target in record.get("legacyAppCodeRefs", []))
    return concepts, assertions


def prepare_contribution(repository_id, application_id, extraction, *, reviewed=None,
                         module_applications=None):
    """Convert a supported subset of extracted and reviewed candidate facts to graph records."""
    evidence = dict(extraction["evidence"])
    snapshot_id = extraction["snapshotId"]
    facts = list(extraction["candidates"])
    configured = []
    for prefix, application in (module_applications or {}).items():
        parts = () if prefix == "." else PurePosixPath(Locator(prefix).path).parts
        if not isinstance(application, str) or not application:
            raise ModelError("INVALID_CONTRIBUTION")
        configured.append((parts, application))
    configured.sort(key=lambda item: (-len(item[0]), item[0]))
    if reviewed is not None:
        if reviewed["repositoryId"] != repository_id or reviewed["snapshotId"] != snapshot_id:
            raise ModelError("INVALID_CONTRIBUTION")
        accepted_ids = {item["candidateId"] for item in reviewed["verification"] if item["outcome"] == "supported"}
        evidence.update(reviewed["evidence"])
        for candidate in reviewed["candidates"]:
            if candidate["id"] in accepted_ids:
                kind = "config.binding" if candidate["kind"] == "configuration.binding" else candidate["kind"]
                facts.append({**candidate["fact"], "kind": kind,
                              "evidenceIds": candidate["evidenceIds"]})
    concepts = {}
    assertions = {}
    diagnostics = set()
    applications = {application_id} if application_id is not None else set()

    def node(item_id, kind, fact, properties=None, owner=None):
        item = {"id": item_id, "kind": kind, "contributionId": repository_id,
                "evidenceIds": sorted(set(fact["evidenceIds"])), "properties": properties or {}}
        if owner is not None:
            item["ownerId"] = owner
        previous = concepts.get(item_id)
        if previous is not None:
            if previous["properties"] != item["properties"] or previous["kind"] != kind:
                raise ModelError("CANDIDATE_CONFLICT", item_id)
            item["evidenceIds"] = sorted(set(item["evidenceIds"]) | set(previous["evidenceIds"]))
        concepts[item_id] = item
        return item_id

    def relationship(source, relation, target, fact, **attributes):
        item = _assertion(source, relation, target, contributionId=repository_id,
                          evidenceIds=sorted(set(fact["evidenceIds"])), **attributes)
        previous = assertions.get(item["id"])
        if previous is not None:
            item["evidenceIds"] = sorted(set(item["evidenceIds"]) | set(previous["evidenceIds"]))
        assertions[item["id"]] = item

    for fact in facts:
        citations = fact.get("evidenceIds")
        if (not isinstance(citations, list) or not citations or any(
                item not in evidence or evidence[item].get("snapshotId") != snapshot_id
                or evidence[item].get("repositoryId") != repository_id for item in citations)):
            raise ModelError("EVIDENCE_MISSING")
        kind = fact["kind"]
        ownership = set()
        for citation in citations:
            path = PurePosixPath(evidence[citation]["path"]).parts
            ownership.add(next((app for prefix, app in configured if path[:len(prefix)] == prefix),
                               application_id))
        if len(ownership) != 1 or None in ownership:
            diagnostics.add("MODULE_OWNERSHIP_UNRESOLVED")
            continue
        owner = ownership.pop()
        applications.add(owner)
        if kind == "test.declared":
            symbol = fact.get("symbol")
            if not isinstance(symbol, str) or not symbol.strip():
                diagnostics.add("INCOMPLETE_TEST_CANDIDATE")
                continue
            evidence_paths = sorted({evidence[item_id]["path"] for item_id in citations})
            node(_id("test", repository_id, evidence_paths, symbol), "Test", fact,
                 {"symbol": symbol, "status": "declared"}, owner=owner)
        elif kind in {"api.operation", "api.reference"}:
            method, path = fact.get("method"), fact.get("path")
            if not method or not path:
                diagnostics.add("INCOMPLETE_API_CANDIDATE")
                continue
            properties = {"method": method, "path": path, "version": fact.get("version", "")}
            if kind == "api.reference":
                service_key = fact.get("serviceKey")
                if not service_key:
                    diagnostics.add("INCOMPLETE_API_CANDIDATE")
                    continue
                properties["serviceKey"] = service_key
                node(_id("ref", repository_id, service_key, method, path, properties["version"]),
                     "ExternalReference", fact, properties)
                continue
            operation = node(_id("api", owner, method, path, properties["version"]),
                             "APIOperation", fact, properties, owner=owner)
            relationship(owner, "EXPOSES", operation, fact)
            if handler := fact.get("handler"):
                evidence_paths = sorted({evidence[item_id]["path"] for item_id in citations})
                symbol = node(_id("symbol", repository_id, evidence_paths, handler), "CodeSymbol",
                              fact, {"symbol": handler}, owner=owner)
                relationship(operation, "HANDLED_BY", symbol, fact)
        elif kind == "call.observed":
            handler, service_key, method, path, site = (
                fact.get(field) for field in ("handler", "serviceKey", "method", "path", "callSite")
            )
            if not all(isinstance(value, str) and value for value in (handler, service_key, method, path, site)):
                diagnostics.add("INCOMPLETE_CALL_CANDIDATE")
                continue
            version = fact.get("version", "")
            evidence_paths = sorted({evidence[item_id]["path"] for item_id in citations})
            symbol = node(_id("symbol", repository_id, evidence_paths, handler), "CodeSymbol",
                          fact, {"symbol": handler}, owner=owner)
            ref = node(_id("ref", repository_id, service_key, method, path, version), "ExternalReference", fact,
                       {"serviceKey": service_key, "method": method, "path": path, "version": version})
            condition = fact.get("condition")
            attributes = {"properties": {"condition": condition}} if isinstance(condition, str) else {}
            relationship(symbol, "INVOKES", ref, fact, callSite=site, **attributes)
        elif kind in {"fallback.observed", "condition.observed"}:
            fallback = kind == "fallback.observed"
            handler = fact.get("handler")
            condition = fact.get("condition")
            outcome = fact.get("fallback" if fallback else "outcome")
            if not all(isinstance(value, str) and value for value in (handler, condition, outcome)):
                diagnostics.add("INCOMPLETE_BEHAVIOR_CANDIDATE")
                continue
            evidence_paths = sorted({evidence[item_id]["path"] for item_id in citations})
            symbol = node(_id("symbol", repository_id, evidence_paths, handler), "CodeSymbol",
                          fact, {"symbol": handler}, owner=owner)
            rule = node(_id("rule", repository_id, handler, condition), "BusinessRule", fact,
                        {"condition": condition, "outcome": outcome, "claimClass": "observed"})
            relationship(symbol, "HAS_FALLBACK" if fallback else "IMPLEMENTS", rule, fact)
    coverage = extraction["coverage"]
    return {"repositoryId": repository_id, "applicationId": application_id, "snapshotId": snapshot_id,
            "applicationIds": sorted(applications),
            "complete": bool(coverage) and not extraction["truncated"]
            and all(item["state"] == "INSPECTED" for item in coverage) and not diagnostics,
            "concepts": list(concepts.values()), "assertions": list(assertions.values()), "evidence": evidence,
            "engineeringCandidates": facts, "diagnostics": sorted(diagnostics)}


def _binding_candidates(concepts, mappings):
    by_route = {}
    for concept in concepts.values():
        if concept["kind"] == "APIOperation":
            properties = concept["properties"]
            provider = properties.get("providerId", concept.get("ownerId"))
            key = (provider, properties.get("method"), properties.get("path"), properties.get("version", ""))
            by_route.setdefault(key, []).append(concept["id"])
    by_service = {}
    for mapping in mappings:
        if not mapping.get("approvalId"):
            raise ModelError("MAPPING_APPROVAL_REQUIRED")
        by_service.setdefault(mapping["serviceKey"], {}).setdefault(
            mapping["applicationId"], set()).add(mapping["approvalId"])
    bindings, unresolved = [], []
    for reference in concepts.values():
        if reference["kind"] != "ExternalReference":
            continue
        properties = reference.get("properties", {})
        providers = by_service.get(properties.get("serviceKey"), {})
        if len(providers) == 1:
            (provider, approvals), = providers.items()
            key = (provider, properties.get("method"), properties.get("path"), properties.get("version", ""))
            matches = by_route.get(key, [])
            if len(matches) == 1:
                bindings.append({"id": _id("binding", reference["id"]), "referenceId": reference["id"],
                                 "apiId": matches[0], "approvalId": sorted(approvals)[0]})
                continue
        unresolved.append({"referenceId": reference["id"], "state": "ambiguous" if len(providers) > 1 else "unresolved"})
    return bindings, sorted(unresolved, key=lambda item: item["referenceId"])


def reconcile(registry, contributions, *, provider_mappings=()):
    """Build a candidate graph from canonical scope and current repository contributions."""
    registry_concepts, registry_assertions = _registry_graph(registry)
    concepts = {item["id"]: item for item in registry_concepts}
    assertions = {item["id"]: item for item in registry_assertions}
    evidence = {}
    aliases = list(registry.get("aliases", []))
    tombstones = []
    repository_owners = {item["id"]: item["appCodeId"] for item in registry.get("repositories", [])}
    application_owners = {item["id"]: item["appCodeId"] for item in registry.get("applications", [])}
    for repository_id, contribution in sorted(contributions.items()):
        repository_owner = repository_owners.get(repository_id)
        applications = contribution.get("applicationIds", [contribution["applicationId"]])
        if (repository_id != contribution["repositoryId"] or repository_owner is None
                or any(application_owners.get(application) != repository_owner for application in applications)):
            raise ModelError("INVALID_CONTRIBUTION", repository_id)
        for bucket, records in ((concepts, contribution["concepts"]), (assertions, contribution["assertions"])):
            for item in records:
                if item.get("contributionId") != repository_id or item["id"] in bucket:
                    raise ModelError("CONTRIBUTION_CONFLICT", item["id"])
                if not item.get("evidenceIds"):
                    raise ModelError("EVIDENCE_MISSING", item["id"])
                for citation in item["evidenceIds"]:
                    if contribution["evidence"].get(citation, {}).get("repositoryId") != repository_id:
                        raise ModelError("EVIDENCE_MISSING", item["id"])
                bucket[item["id"]] = item
        for evidence_id, record in contribution["evidence"].items():
            if evidence_id in evidence and evidence[evidence_id] != record:
                raise ModelError("EVIDENCE_CONFLICT", evidence_id)
            evidence[evidence_id] = record
        owned = {item["id"] for item in contribution["concepts"]}
        for alias in contribution.get("aliases", []):
            if alias.get("conceptId") not in owned:
                raise ModelError("CONTRIBUTION_CONFLICT", alias.get("alias"))
            aliases.append(alias)
        for retired in contribution.get("tombstones", []):
            if retired.get("contributionId") != repository_id:
                raise ModelError("CONTRIBUTION_CONFLICT", retired.get("id"))
            tombstones.append(retired)
    reviewed_mappings = registry.get("providerMappings", [])
    for mapping in reviewed_mappings:
        approval = registry.get("approvals", {}).get(mapping["approvalId"].removeprefix("approval:"), {})
        pair = {key: mapping[key] for key in ("serviceKey", "applicationId")}
        if pair not in approval.get("changes", {}).get("providerMappings", []):
            raise ModelError("MAPPING_APPROVAL_REQUIRED")
    scoped = list(provider_mappings) or reviewed_mappings
    if any(mapping not in reviewed_mappings for mapping in scoped):
        raise ModelError("MAPPING_APPROVAL_REQUIRED")
    bindings, unresolved = _binding_candidates(concepts, scoped)
    model = build_model(concepts.values(), assertions.values(), aliases=aliases,
                        bindings=bindings, tombstones=tombstones)
    engineering = {
        repo_id: [fact for fact in contribution["engineeringCandidates"]
                  if fact["kind"].startswith(("build.", "config.", "dependency.", "pipeline."))]
        for repo_id, contribution in sorted(contributions.items())
    }
    return {**model, "evidence": dict(sorted(evidence.items())), "unresolvedReferences": unresolved,
            "engineering": engineering,
            "coverage": {repo: "complete" if item["complete"] else "partial"
                         for repo, item in sorted(contributions.items())}}


def stage_contribution(registry, existing, candidate, *, provider_mappings=(), retired_paths=()):
    """Stage a single repository update and retain older facts on partial coverage."""
    repository = candidate["repositoryId"]
    before = reconcile(registry, existing, provider_mappings=provider_mappings)
    updated = deepcopy(candidate)
    if previous := existing.get(repository):
        if not candidate["complete"]:
            retired = {evidence_id for evidence_id, record in previous["evidence"].items()
                       if record.get("path") in retired_paths}
            protected = {endpoint for item in previous["assertions"]
                         if item.get("properties", {}).get("claimClass") == "normative"
                         for endpoint in (item["from"], item["to"])}

            def retain(item):
                citations = set(item.get("evidenceIds", []))
                return (item.get("id") in protected or not citations or not citations <= retired
                        or item.get("properties", {}).get("claimClass") == "normative")

            for group in ("concepts", "assertions"):
                entries = {item["id"]: item for item in previous[group] if retain(item)}
                entries.update({item["id"]: item for item in candidate[group]})
                updated[group] = list(entries.values())
            retained_concepts = {item["id"] for item in updated["concepts"]}
            previous_concepts = {item["id"] for item in previous["concepts"]}
            removed = previous_concepts - retained_concepts
            updated["assertions"] = [item for item in updated["assertions"]
                                     if item["from"] not in removed and item["to"] not in removed]
            engineering = [item for item in previous["engineeringCandidates"] if retain(item)]
            merged = {_digest(item): item for item in (*engineering, *candidate["engineeringCandidates"])}
            updated["engineeringCandidates"] = list(merged.values())
            updated["evidence"] = {**previous["evidence"], **candidate["evidence"]}
            updated["applicationIds"] = sorted(set(
                previous.get("applicationIds", [previous["applicationId"]])
            ) | set(candidate.get("applicationIds", [candidate["applicationId"]])))
        active_ids = {item["id"] for item in updated["concepts"]}
        old_aliases = {item["alias"]: item for item in previous.get("aliases", [])}
        for alias in updated.get("aliases", []):
            if alias["conceptId"] not in active_ids or old_aliases.setdefault(alias["alias"], alias) != alias:
                raise ModelError("INVALID_ALIAS", alias["alias"])
        updated["aliases"] = [alias for alias in old_aliases.values() if alias["conceptId"] in active_ids]
        retired = {item["id"]: item for item in previous.get("tombstones", [])}
        for item in previous["concepts"]:
            if item["id"] not in active_ids:
                retired[item["id"]] = {"id": item["id"], "kind": item["kind"], "contributionId": repository}
        for alias in old_aliases.values():
            if alias["conceptId"] not in active_ids:
                retired[alias["alias"]] = {"id": alias["alias"], "kind": "Alias", "contributionId": repository}
        if retired:
            updated["tombstones"] = list(retired.values())
    staged = {**existing, repository: updated}
    after = reconcile(registry, staged, provider_mappings=provider_mappings)
    diff = {}
    for group in ("concepts", "assertions", "bindings", "aliases", "tombstones"):
        old, new = before.get(group, {}), after.get(group, {})
        diff[group] = {
            "added": sorted(new.keys() - old.keys()), "retired": sorted(old.keys() - new.keys()),
            "updated": sorted(key for key in old.keys() & new.keys() if old[key] != new[key]),
        }
    return {"contributions": staged, "model": after, "diff": diff,
            "diagnostics": candidate["diagnostics"], "complete": candidate["complete"]}
