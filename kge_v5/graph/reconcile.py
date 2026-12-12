"""Stage repository contributions and resolve approved references."""

from copy import deepcopy
from pathlib import PurePosixPath
import re

from kge_v5.graph.conditional_http import LITERAL_GET_RULE, VERSION as HTTP_VERSION, project as project_conditional_http
from kge_v5.graph.deployment import deployment_projection
from kge_v5.graph.engineering import engineering_projection
from kge_v5.sources.evidence import Locator
from kge_v5.graph.ontology import DEPLOYMENT_VERSION, ModelError, build_model
from kge_v5.sources.registry import (
    COLLECTIONS, OPTIONAL_SCOPE_VERSION, _digest, independent_modules, repository_ownership,
)
from kge_v5.semantic import SEMANTIC_VERSION, SHARED_VERSION, asset_id, project_review, reference_key, target_key


def _id(prefix, *parts):
    return f"{prefix}:" + _digest(parts)


def _assertion(source, relation, target, **fields):
    return {"id": _id("assert", source, relation, target, fields.get("contributionId"), fields.get("callSite")),
            "from": source, "type": relation, "to": target, **fields}


def _registry_graph(registry, structural=None, semantic_owners=()):
    structural = structural or {}
    pending = {record["ownership"][field] for record in registry.get("structuralProvenance", {}).values()
               for field in record["ownership"].keys() & {"applicationId", "moduleId"}} - structural.keys()
    concepts = []
    assertions = []
    kinds = {
        "journeys": "Journey", "discoveries": "Discovery", "appCodes": "AppCode",
        "applications": "Application", "repositories": "Repository", "modules": "Module",
    }
    for collection in COLLECTIONS:
        for record in registry.get(collection, []):
            item_id = record["id"]
            if item_id in pending or record.get("applicationId") in pending:
                continue
            provenance = {"evidenceIds": structural[item_id]} if structural.get(item_id) else {}
            attributes = {name: record[name] for name in ("code", "purpose", "providerHost", "providerId")
                          if name in record}
            concepts.append({"id": item_id, "kind": kinds[collection],
                             "name": record.get("name", record.get("code", item_id)), "properties": attributes,
                             **({"ownerId": record["repositoryId"]} if collection == "modules"
                                and (record.get("ownershipMode") == "independent" or item_id in semantic_owners)
                                else {}),
                             **provenance})
            for field in ("parentId", "appCodeId", "repositoryId", "applicationId"):
                if field in record:
                    proof = provenance if field in {"repositoryId", "applicationId"} else {}
                    assertions.append(_assertion(record[field], "CONTAINS", item_id, **proof))
            if (pinned := record.get("technicalApplicationId")) and pinned not in pending:
                assertions.append(_assertion(item_id, "CONTAINS", pinned))
            assertions.extend(_assertion(item_id, "PARTICIPATES", target) for target in
                              (*record.get("discoveryRefs", []), *record.get("appCodeRefs", [])))
            assertions.extend(_assertion(item_id, "USES", target, legacy=True)
                              for target in record.get("legacyAppCodeRefs", []))
    return concepts, assertions


def _registered_modules(registry, repository_id):
    return {item["sourcePath"]: item["id"] for item in registry.get("modules", ())
            if item["repositoryId"] == repository_id and "sourcePath" in item}


def _declared_module_boundaries(facts, evidence):
    """Find literal child projects witnessed by a root project and by each child manifest."""
    return _declared_module_inventory(facts, evidence)[0]


def _declared_module_inventory(facts, evidence):
    projects = {}
    for fact in facts:
        if (fact["kind"] != "build.maven-project" or fact.get("adapter") != "maven"
                or not isinstance(fact.get("modules"), list)):
            continue
        citations = fact["evidenceIds"]
        paths = {evidence[citation]["path"] for citation in citations}
        if len(paths) == 1:
            path = PurePosixPath(paths.pop())
            if path.name == "pom.xml":
                projects.setdefault(path.parent, []).append(fact)
    root = PurePosixPath(".")
    declared, parents = {}, {}
    for parent, records in projects.items():
        for fact in records:
            for relative in fact["modules"]:
                if not isinstance(relative, str) or not relative or "$" in relative or "\\" in relative:
                    continue
                path = PurePosixPath(relative)
                if path.is_absolute() or ".." in path.parts or ":" in relative or path == root:
                    continue
                child = parent / path
                declared.setdefault(parent, []).append(child)
                parents.setdefault(child, []).append(parent)
    boundary = dict.fromkeys((projects.keys() | parents.keys()) - {root})
    proved_parents = {}
    pending = [(root, frozenset())] if len(projects.get(root, ())) == 1 else []
    while pending:
        parent, ancestry = pending.pop()
        parent_fact, = projects[parent]
        proof = ancestry | set(parent_fact["evidenceIds"])
        for child in declared.get(parent, ()):
            if parents[child] != [parent] or len(projects.get(child, ())) != 1:
                continue
            child_fact, = projects[child]
            boundary[child] = sorted(proof | set(child_fact["evidenceIds"]))
            proved_parents[child] = parent
            pending.append((child, proof))
    return boundary, proved_parents


def _module_endpoint_scopes(facts, evidence, boundaries):
    scopes, unresolved, handlers = {}, set(), {}
    conflicts, ambiguous = set(), set()
    for index, fact in enumerate(facts):
        if (fact["kind"] != "api.operation" or not fact.get("method") or not fact.get("path")
                or not fact.get("handler") or fact.get("springGetSlot") is True):
            continue
        citations = fact.get("controllerEvidenceIds", fact.get("implementationEvidenceIds", fact["evidenceIds"]))
        if not citations or not set(citations) <= set(fact["evidenceIds"]):
            raise ModelError("EVIDENCE_MISSING")
        paths = {PurePosixPath(evidence[citation]["path"]) for citation in citations}
        owners = {next((parent for parent in path.parents if parent in boundaries), None) for path in paths}
        scope = None
        if owners != {None}:
            if (len(owners) != 1 or not boundaries.get(scope := next(iter(owners)))
                    or len(paths) != 1 or any(path.suffix != ".java" for path in paths)
                    or fact.get("routeOwnerKind") != "controller"
                    or not (fact.get("adapter") == "java-spring" or "controllerEvidenceIds" in fact)):
                unresolved.add(index)
                continue
            scopes[index] = scope
        key = scope, fact["method"], fact["path"], fact.get("version", "")
        handler = fact["handler"], tuple(sorted(path.as_posix() for path in paths))
        if scope is not None and fact.get("competingHandlerDeclaration") is True:
            conflicts.add(key)
            ambiguous.add((key, handler))
        handlers.setdefault(key, set()).add(handler)
    conflicts.update(key for key, rivals in handlers.items() if len(rivals) > 1)
    return scopes, unresolved, conflicts, handlers, ambiguous


def prepare_contribution(repository_id, application_id, extraction, *, reviewed=None,
                         module_applications=None, ledger=None, repository_scope=False, semantic_review=None,
                         registry=None):
    """Convert a supported subset of extracted and reviewed candidate facts to graph records."""
    evidence = dict(extraction["evidence"])
    snapshot_id = extraction["snapshotId"]
    if (reviewed is not None or semantic_review is not None) and ledger is None:
        raise ModelError("VERIFICATION_REQUIRED")
    if ledger is not None:
        extraction_record = ledger.check_extraction(extraction, repository_id)
        if reviewed is not None:
            receipt = ledger.check_review(reviewed, repository_id, snapshot_id)
            if any(receipt[field] != extraction_record[field] for field in ("commit", "registryRevision")):
                raise ModelError("VERIFICATION_MISMATCH")
    facts = list(extraction["candidates"])
    guided_http = extraction.get("guidedHttpProof") if ledger is not None else None
    angular_proof = guided_http if guided_http and guided_http["kind"] == "angular-caller" else None
    conditional_http = []
    configured = []
    for prefix, application in (module_applications or {}).items():
        parts = () if prefix == "." else PurePosixPath(Locator(prefix).path).parts
        if not isinstance(application, str) or not application:
            raise ModelError("INVALID_CONTRIBUTION")
        configured.append((parts, application))
    configured.sort(key=lambda item: (-len(item[0]), item[0]))
    if reviewed is not None:
        accepted = {item["candidateId"]: item for item in reviewed["verification"] if item["outcome"] == "supported"}
        evidence.update(reviewed["evidence"])
        for candidate in reviewed["candidates"]:
            if verification := accepted.get(candidate["id"]):
                kind = "config.binding" if candidate["kind"] == "configuration.binding" else candidate["kind"]
                reviewed_fact = {key: value for key, value in candidate["fact"].items()
                                 if kind != "config.binding" or key not in {"adapter", "symbol"}}
                facts.append({**reviewed_fact, "kind": kind, "evidenceIds": candidate["evidenceIds"],
                              **({"callerEvidenceIds": verification["callerEvidenceIds"]}
                                 if kind == "call.observed" else {})})
    concepts = {}
    assertions = {}
    diagnostics = set()
    applications = {application_id} if application_id is not None else set()
    scoped_facts = []
    exposure_groups = {}
    operation_facts = {}
    test_requests = []
    contract_operations = []
    for fact in facts:
        citations = fact.get("evidenceIds")
        if (not isinstance(citations, list) or not citations or any(
                item not in evidence or evidence[item].get("snapshotId") != snapshot_id
                or evidence[item].get("repositoryId") != repository_id for item in citations)):
            raise ModelError("EVIDENCE_MISSING")
    infer_boundaries = repository_scope and application_id is None and not configured and guided_http is None
    boundaries = _declared_module_boundaries(facts, evidence) if infer_boundaries else {}
    endpoint_scopes, unresolved_owners, conflicts, contenders, ambiguous = (
        _module_endpoint_scopes(facts, evidence, boundaries) if infer_boundaries else ({}, set(), set(), {}, set()))
    if unresolved_owners:
        diagnostics.add("ENDPOINT_OWNER_UNRESOLVED")
    scoped_conflicts = {_id("api", _id("module", repository_id, scope.as_posix()), method, path, version)
                        for scope, method, path, version in conflicts if scope is not None}
    scoped_routes = {(facts[index]["method"], facts[index]["path"], facts[index].get("version", ""))
                     for index in endpoint_scopes}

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

    for index, fact in enumerate(facts):
        citations = fact["evidenceIds"]
        kind = fact["kind"]
        ownership = set()
        for citation in citations:
            path = PurePosixPath(evidence[citation]["path"]).parts
            ownership.add(next((app for prefix, app in configured if path[:len(prefix)] == prefix),
                               application_id if application_id is not None or not repository_scope else repository_id))
        if len(ownership) != 1 or None in ownership:
            diagnostics.add("MODULE_OWNERSHIP_UNRESOLVED")
            continue
        owner = ownership.pop()
        if owner != repository_id:
            applications.add(owner)
        scoped_facts.append({**fact, "applicationId": owner if owner != repository_id else None}
                            if fact["kind"].startswith(("build.", "config.", "dependency.", "pipeline."))
                            and "coverageReport" in extraction else fact)
        if kind == "test.declared":
            symbol = fact.get("symbol")
            if not isinstance(symbol, str) or not symbol.strip():
                diagnostics.add("INCOMPLETE_TEST_CANDIDATE")
                continue
            evidence_paths = sorted({evidence[item_id]["path"] for item_id in citations})
            node(_id("test", repository_id, evidence_paths, symbol), "Test", fact,
                 {"symbol": symbol, "status": "declared"}, owner=owner)
        elif kind == "api.contract-test":
            test_requests.append((owner, fact))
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
            scope = endpoint_scopes.get(index)
            if index in unresolved_owners:
                continue
            route_key = method, path, properties["version"]
            if (scope, *route_key) in conflicts:
                diagnostics.add("ENDPOINT_OWNER_UNRESOLVED" if scope is None else "ENDPOINT_HANDLER_CONFLICT")
                continue
            if (scope is None and route_key in scoped_routes and not fact.get("handler")):
                diagnostics.add("ENDPOINT_OWNER_UNRESOLVED")
                continue
            witness = fact
            if scope is not None:
                manifest = {"evidenceIds": boundaries[scope]}
                owner = node(_id("module", repository_id, scope.as_posix()), "Module", manifest, owner=repository_id)
                concepts[owner].update(name=scope.as_posix(), moduleEndpointScope=1)
                relationship(repository_id, "CONTAINS", owner, manifest, moduleEndpointScope=1)
                witness = {**fact, "evidenceIds": sorted(set(citations) | set(boundaries[scope]))}
            operation = node(_id("api", owner, method, path, properties["version"]),
                             "APIOperation", witness, properties, owner=owner)
            if scope is not None:
                concepts[operation]["moduleEndpointScope"] = 1
            if guided_http and guided_http["kind"] == "provider" and fact.get("guidedHttpProof") is True:
                conditional_http.append({"apiId": operation, "ruleVersion": 1, "snapshotId": snapshot_id})
            if fact.get("springGetSlot") is True:
                if ledger is None:
                    raise ModelError("VERIFICATION_REQUIRED")
                conditional_http.append({"apiId": operation, "ruleVersion": LITERAL_GET_RULE, "snapshotId": snapshot_id})
            source = fact
            implementation_ids = fact.get("controllerEvidenceIds", fact.get("implementationEvidenceIds"))
            if implementation_ids is not None:
                if not implementation_ids or not set(implementation_ids) <= set(citations):
                    raise ModelError("EVIDENCE_MISSING")
                source = {**fact, "evidenceIds": implementation_ids}
                if "controllerEvidenceIds" in fact:
                    contract_operations.append((owner, operation, fact))
            source_proof = source if scope is None else {
                **source, "evidenceIds": sorted(set(source["evidenceIds"]) | set(boundaries[scope]))}
            if (extraction.get("entryGroupingVersion") == 1 and isinstance(group_name := fact.get("routeOwner"), str)
                    and group_name and fact.get("routeOwnerKind") in {"controller", "router", "application"}):
                group_path = PurePosixPath(evidence[source["evidenceIds"][0]]["path"])
                if fact["routeOwnerKind"] == "controller":
                    group_path = next((PurePosixPath(*prefix) for prefix, _ in configured
                                       if group_path.parts[:len(prefix)] == prefix), group_path)
                group = node(_id("entry-group", repository_id, owner, str(group_path), group_name),
                             "EntryPointGroup", source_proof,
                             {"symbol": group_name, "subtype": fact["routeOwnerKind"]}, owner=owner)
                concepts[group]["name"] = fact.get("routeOwnerName", group_name)
                if scope is not None:
                    concepts[group]["moduleEndpointScope"] = 1
                relationship(owner, "CONTAINS", group, source_proof, **({"moduleEndpointScope": 1} if scope is not None else {}))
                exposure_groups.setdefault(operation, set()).add(group)
            operation_facts.setdefault(operation, []).append(witness)
            if handler := fact.get("handler"):
                evidence_paths = sorted({evidence[item_id]["path"] for item_id in source["evidenceIds"]})
                symbol = node(_id("symbol", repository_id, evidence_paths, handler), "CodeSymbol",
                              source_proof, {"symbol": handler}, owner=owner)
                if scope is not None:
                    concepts[symbol]["moduleEndpointScope"] = 1
                attributes = {"properties": {"claimClass": "declared"}} if fact.get("declaredContract") else {}
                if scope is not None:
                    attributes["moduleEndpointScope"] = 1
                relationship(operation, "HANDLED_BY", symbol, witness, **attributes)
        elif kind == "call.observed":
            handler, service_key, method, path, site = (
                fact.get(field) for field in ("handler", "serviceKey", "method", "path", "callSite")
            )
            if not all(isinstance(value, str) and value for value in (handler, service_key, method, path, site)):
                diagnostics.add("INCOMPLETE_CALL_CANDIDATE")
                continue
            version = fact.get("version", "")
            angular = fact.get("angularHttpCallerProof") is True
            direct = fact.get("directAngularGet")
            if angular and angular_proof is None:
                raise ModelError("VERIFICATION_REQUIRED")
            if direct and ledger is None:
                raise ModelError("VERIFICATION_REQUIRED")
            caller_citations = fact.get("callerEvidenceIds", citations)
            evidence_paths = sorted({evidence[item_id]["path"] for item_id in caller_citations})
            symbol = node(_id("symbol", repository_id, evidence_paths, handler), "CodeSymbol",
                          {**fact, "evidenceIds": caller_citations}, {"symbol": handler}, owner=owner)
            reference = {**fact, "evidenceIds": fact["referenceEvidenceIds"]} if angular else fact
            ref = node(_id("ref", repository_id, service_key, method, path, version), "ExternalReference", reference,
                       {"serviceKey": service_key, "method": method, "path": path, "version": version})
            condition = fact.get("condition")
            attributes = {"properties": {"condition": condition}} if isinstance(condition, str) else {}
            if angular:
                concepts[symbol]["angularHttpCaller"] = 1
                attributes["angularHttpCaller"] = 1
                if angular_proof.get("mode") in {"native-operator-reviewed", "model-relevance-qualified"}:
                    attributes["properties"] = {"selectionMode": angular_proof["mode"]}
            if direct:
                concepts[symbol]["angularHttpCaller"] = 1
                attributes["angularHttpCaller"] = 1
            relationship(symbol, "INVOKES", ref, fact, callSite=site, **attributes)
            if guided_http and guided_http["kind"] == "caller" and fact.get("guidedHttpProof") is True:
                edge = _assertion(symbol, "INVOKES", ref, contributionId=repository_id, callSite=site)
                conditional_http.append({"assertionId": edge["id"], "ruleVersion": 1, "snapshotId": snapshot_id})
            if direct:
                edge = _assertion(symbol, "INVOKES", ref, contributionId=repository_id, callSite=site)
                conditional_http.append({"assertionId": edge["id"], "ruleVersion": LITERAL_GET_RULE,
                                         "snapshotId": snapshot_id, "conditions": direct})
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
    for operation, declarations in operation_facts.items():
        groups = exposure_groups.get(operation, set())
        if len(groups) > 1:
            diagnostics.add("ENTRY_POINT_GROUP_AMBIGUOUS")
        owner = next(iter(groups)) if len(groups) == 1 else concepts[operation]["ownerId"]
        for declaration in declarations:
            attributes = ({"properties": {"claimClass": "declared"}}
                          if all(fact.get("declaredContract") for fact in declarations) else {})
            if concepts[operation].get("moduleEndpointScope") == 1:
                attributes["moduleEndpointScope"] = 1
            relationship(owner, "EXPOSES", operation, declaration, **attributes)
    for owner, test_fact in test_requests:
        paths = sorted({evidence[key]["path"] for key in test_fact["evidenceIds"]})
        test_id = _id("test", repository_id, paths, test_fact["testSymbol"])
        if test_id not in concepts:
            continue
        relevant = [(operation, fact) for route_owner, operation, fact in contract_operations
                    if route_owner == owner and fact["routeOwner"] == test_fact["controller"]]
        for method, path in test_fact["requests"]:
            matches = {}
            exact = set()
            for operation, fact in relevant:
                if method != fact["method"]:
                    continue
                route = fact["routePrefix"] + fact["path"]
                template = re.sub(r"\\\{[A-Za-z0-9_.\\-]+\\\}", "[^/]+", re.escape(route))
                if route == path:
                    exact.add(operation)
                if re.fullmatch(template, path):
                    matches[operation] = fact
            selected = exact or matches.keys()
            if len(selected) == 1:
                operation, = selected
                citations = sorted(set(matches[operation]["evidenceIds"] + test_fact["evidenceIds"]))
                relationship(operation, "COVERED_BY_TEST", test_id, {"evidenceIds": citations},
                             properties={"claimClass": "declared"})
    coverage = extraction["coverage"]
    report = extraction.get("coverageReport")
    semantic_modules = {}
    if semantic_review is not None:
        ledger.check_semantic_review(semantic_review, repository_id, snapshot_id)
        if semantic_review["extractionReceiptId"] != extraction["receiptId"]:
            raise ModelError("VERIFICATION_MISMATCH")
        semantic_modules = independent_modules(registry or {}, repository_id)
        typed_nodes, typed_edges, typed_evidence, gaps = project_review(
            semantic_review, _assertion, module_owners=semantic_modules,
            registered_modules=_registered_modules(registry or {}, repository_id),
            legacy_symbols=concepts, legacy_evidence=evidence)
        if concepts.keys() & typed_nodes.keys() or assertions.keys() & typed_edges.keys():
            raise ModelError("CONTRIBUTION_CONFLICT")
        concepts.update(typed_nodes)
        assertions.update(typed_edges)
        evidence.update(typed_evidence)
        diagnostics.update(gaps)
    contribution = {"repositoryId": repository_id, "applicationId": application_id, "snapshotId": snapshot_id,
            "applicationIds": sorted(applications),
            "complete": report is None and bool(coverage) and not extraction["truncated"]
            and all(item["state"] == "INSPECTED" for item in coverage) and not diagnostics,
            "concepts": list(concepts.values()), "assertions": list(assertions.values()), "evidence": evidence,
            "engineeringCandidates": scoped_facts if report is not None else facts,
            "diagnostics": sorted(diagnostics)}
    if scoped_conflicts:
        contribution["conflictingModuleEndpoints"] = sorted(scoped_conflicts)
        contribution["moduleHandlerConflicts"] = {
            _id("api", _id("module", repository_id, scope.as_posix()), method, path, version): [
                [_id("api", repository_id, method, path, version), _id("symbol", repository_id, paths, handler),
                 list(paths), ((scope, method, path, version), (handler, paths)) in ambiguous]
                for handler, paths in sorted(contenders[scope, method, path, version])
            ]
            for scope, method, path, version in conflicts if scope is not None
        }
    for field in ("correlationCoverage", "mechanismFingerprint", "acquisitionObservations", "springAuthorityCandidates"):
        if field in extraction:
            contribution[field] = extraction[field]
    if conditional_http:
        contribution["conditionalHttpProofs"] = conditional_http
    if guided_http and (conditional_http or angular_proof):
        contribution["guidedHttpProof"] = guided_http
    if report is not None:
        contribution["coverageReport"] = {**report, "snapshotId": snapshot_id, "diagnostics": sorted(diagnostics)}
        if extraction.get("engineeringSchemaVersion") == 1:
            contribution["engineeringSchemaVersion"] = 1
        if extraction.get("entryGroupingVersion") == 1:
            contribution["entryGroupingVersion"] = 1
    if ledger is not None:
        contribution["extractionReceipts"] = [extraction["receiptId"]]
        contribution["verificationAudit"] = [deepcopy(reviewed)] if reviewed is not None else []
        if semantic_review is not None:
            contribution["semanticReview"] = deepcopy(semantic_review)
        if semantic_modules:
            contribution["semanticModuleOwners"] = semantic_modules
        return ledger._seal_contribution(contribution)
    return contribution


def _binding_candidates(concepts, mappings, *, witnessed_targets=None, angular_targets=None):
    by_route = {}
    for concept in concepts.values():
        if concept.get("semanticSchema") and concept["kind"] in {"InterfaceOperation", "MessageChannel", "DataContract"}:
            owner = concept["ownerId"]
            if concept["kind"] == "InterfaceOperation":
                owner = concepts.get(owner, {}).get("ownerId")
            for scope in {concept["contributionId"], owner} - {None}:
                by_route.setdefault((scope, *target_key(concept)), []).append(concept["id"])
        elif concept["kind"] == "APIOperation":
            properties = concept["properties"]
            provider = properties.get("providerId", concept.get("ownerId"))
            key = (provider, properties.get("method"), properties.get("path"), properties.get("version", ""))
            by_route.setdefault(key, []).append(concept["id"])
    by_service = {}
    for mapping in mappings:
        if not mapping.get("approvalId"):
            raise ModelError("MAPPING_APPROVAL_REQUIRED")
        selection = (mapping["serviceKey"], mapping.get("protocol"), mapping.get("namespace"))
        owner = mapping.get("applicationId", mapping.get("repositoryId", mapping.get("moduleId")))
        by_service.setdefault(selection, {}).setdefault(owner, set()).add(mapping["approvalId"])
    bindings, unresolved = [], []
    for reference in concepts.values():
        if reference["kind"] != "ExternalReference":
            continue
        properties = reference.get("properties", {})
        typed = bool(reference.get("semanticSchema"))
        selection = (properties.get("serviceKey"), properties["protocol"] if typed else None,
                     properties["namespace"] if typed else None)
        providers = by_service.get(selection, {})
        if len(providers) == 1:
            (provider, approvals), = providers.items()
            key = ((provider, *reference_key(properties)) if typed else
                   (provider, properties.get("method"), properties.get("path"), properties.get("version", "")))
            matches = by_route.get(key, [])
            angular = (angular_targets or {}).get(reference["id"])
            allowed = angular if angular is not None else (witnessed_targets or {}).get(reference["id"])
            if len(matches) == 1 and (allowed is None or allowed == {matches[0]}):
                target = matches[0]
                proof = ({"targetId": target, "evidenceIds": sorted(set(reference["evidenceIds"])
                                                                    | set(concepts[target]["evidenceIds"]))}
                         if typed else {"apiId": target})
                if angular is not None:
                    proof.update(angularHttpCaller=1, evidenceIds=sorted(set(reference["evidenceIds"])
                                                                         | set(concepts[target]["evidenceIds"])))
                bindings.append({"id": _id("binding", reference["id"]), "referenceId": reference["id"],
                                 **proof, "approvalId": sorted(approvals)[0]})
                continue
        unresolved.append({"referenceId": reference["id"], "state": "ambiguous" if len(providers) > 1 else "unresolved"})
    return bindings, sorted(unresolved, key=lambda item: item["referenceId"])


def _verified_rpc_targets(contributions):
    targets = {}
    for repo, contribution in contributions.items():
        review = contribution.get("semanticReview", {})
        approved = {row["id"]: row for row in review.get("candidates", ()) if row["outcome"] == "supported"}
        for identity, binding in review.get("verificationProvenance", {}).get("grpcConsumerTargets", {}).items():
            caller = approved.get(identity)
            operation = approved.get(binding["operationCandidateId"])
            if caller is None or operation is None or caller["kind"] != "reference":
                continue
            reference = asset_id("reference", repo, caller["attributes"])
            targets.setdefault(reference, set()).add(asset_id("operation", repo, operation["attributes"]))
    return targets


def _verified_angular_targets(enterprise, contributions, concepts, assertions, evidence, mappings):
    qualified = [item for item in contributions.values()
                 if item.get("guidedHttpProof", {}).get("kind") == "angular-caller"]
    if not qualified:
        return {}
    declared_handlers = {}
    for row in assertions.values():
        if row["type"] == "HANDLED_BY" and row.get("properties", {}).get("claimClass") == "declared":
            declared_handlers.setdefault(row["from"], []).append(row)
    targets = {}
    for contribution in qualified:
        proof = contribution["guidedHttpProof"]
        repo, commit = proof["provider"]
        snapshot = "snap:" + _digest({"enterprise": enterprise, "repository": repo, "commit": commit})
        verified_provider = contributions.get(repo, {}).get("snapshotId") == snapshot
        if proof.get("mode") in {"native-operator-reviewed", "model-relevance-qualified"}:
            verified_provider = verified_provider and proof["selectionMapping"] in mappings
        for edge in contribution["assertions"]:
            if edge.get("angularHttpCaller") != 1:
                continue
            reference = concepts[edge["to"]]["properties"]
            matches = set()
            if verified_provider:
                for key, handlers in declared_handlers.items():
                    item = concepts[key]
                    if (item.get("contributionId") != repo or len(handlers) != 1
                            or any(item["properties"].get(field, "") != reference[field]
                                   for field in ("method", "path", "version"))):
                        continue
                    proof_items = (item, handlers[0], concepts[handlers[0]["to"]])
                    if all(evidence[citation].get("snapshotId") == snapshot
                           for entry in proof_items for citation in entry["evidenceIds"]):
                        matches.add(key)
            targets[edge["to"]] = matches
    return targets


def _check_attestation(contribution, ledger, registry):
    if ledger is not None:
        ledger.check_contribution(contribution)
    elif any(field in contribution for field in ("attestation", "verificationAudit", "deploymentProof",
                                                "conditionalHttpProofs", "guidedHttpProof")):
        raise ModelError("VERIFICATION_REQUIRED")
    typed = [{item["id"]: item for item in contribution[group] if item.get("semanticSchema")}
             for group in ("concepts", "assertions")]
    review = contribution.get("semanticReview")
    if any(typed) or review is not None:
        if ledger is None or not review:
            raise ModelError("VERIFICATION_REQUIRED")
        approved = independent_modules(registry, contribution["repositoryId"])
        modules = contribution.get("semanticModuleOwners", {})
        if any(approved.get(path) != owner for path, owner in modules.items()):
            raise ModelError("UNAPPROVED_SEMANTIC_OWNER")
        legacy = {item["id"]: item for item in contribution["concepts"] if not item.get("semanticSchema")}
        nodes, edges, proof, _ = project_review(review, _assertion, module_owners=modules,
                                               registered_modules=_registered_modules(registry, contribution["repositoryId"]),
                                               legacy_symbols=legacy, legacy_evidence=contribution["evidence"])
        if typed != [nodes, edges] or any(contribution["evidence"].get(key) != value for key, value in proof.items()):
            raise ModelError("VERIFICATION_MISMATCH")


def reconcile(registry, contributions, *, provider_mappings=(), ledger=None):
    """Build a candidate graph from canonical scope and current repository contributions."""
    structural = {}
    approved = {record["ownership"][field]: record["repositoryId"]
                for record in registry.get("structuralProvenance", {}).values()
                for field in record["ownership"].keys() & {"applicationId", "moduleId"}}
    for repo, contribution in contributions.items():
        _check_attestation(contribution, ledger, registry)
        for entity, citations in contribution.get("structuralEvidence", {}).items():
            if ledger is None or approved.get(entity) != repo or any(
                    contribution["evidence"].get(key, {}).get("repositoryId") != repo
                    or contribution["evidence"][key].get("snapshotId") != contribution["snapshotId"]
                    for key in citations):
                raise ModelError("VERIFICATION_MISMATCH", entity)
            structural[entity] = citations
    semantic_owners = {item["ownerId"] for contribution in contributions.values() for item in contribution["concepts"]
                       if item["kind"] == "CodeSymbol" and item.get("semanticSchema") == 2}
    registry_concepts, registry_assertions = _registry_graph(registry, structural, semantic_owners)
    concepts = {item["id"]: item for item in registry_concepts}
    assertions = {item["id"]: item for item in registry_assertions}
    if any(item.get("entryGroupingVersion") == 1 for item in contributions.values()) and (
            registry.get("schemaVersion") != OPTIONAL_SCOPE_VERSION or registry.get("journeys")):
        enterprise = registry["enterpriseId"]
        concepts[enterprise] = {"id": enterprise, "kind": "Enterprise", "name": enterprise.split(":", 1)[-1]}
        for journey in registry.get("journeys", []):
            edge = _assertion(enterprise, "CONTAINS", journey["id"])
            assertions[edge["id"]] = edge
    evidence = {}
    aliases = list(registry.get("aliases", []))
    tombstones = []
    repositories = {item["id"] for item in registry.get("repositories", [])}
    if ledger is not None and ledger.enterprise != registry.get("enterpriseId"):
        raise ModelError("INVALID_SCOPE")
    for repository_id, contribution in sorted(contributions.items()):
        applications = contribution.get("applicationIds", [contribution["applicationId"]])
        if repository_id != contribution["repositoryId"] or repository_id not in repositories:
            raise ModelError("INVALID_CONTRIBUTION", repository_id)
        _, allowed_apps, modules = repository_ownership(registry, repository_id)
        if not set(applications) <= allowed_apps | set(modules.values()):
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
        pair = {key: value for key, value in mapping.items() if key != "approvalId"}
        if pair not in approval.get("changes", {}).get("providerMappings", []):
            raise ModelError("MAPPING_APPROVAL_REQUIRED")
    scoped = list(provider_mappings) or reviewed_mappings
    if any(mapping not in reviewed_mappings for mapping in scoped):
        raise ModelError("MAPPING_APPROVAL_REQUIRED")
    bindings, unresolved = _binding_candidates(
        concepts, scoped, witnessed_targets=_verified_rpc_targets(contributions),
        angular_targets=_verified_angular_targets(registry["enterpriseId"], contributions, concepts, assertions,
                                                  evidence, scoped))
    engineering = engineering_projection(registry, contributions, concepts, assertions, _id, _assertion)
    deployment = deployment_projection(registry, contributions, concepts, assertions, bindings, evidence, _id, _assertion)
    conditional, potential_references = project_conditional_http(contributions, concepts, assertions, scoped)
    potential_references.update(
        _id("ref", repo, fact["serviceKey"], fact["method"], fact["path"], fact.get("version", ""))
        for repo, contribution in contributions.items() for fact in contribution["engineeringCandidates"]
        if fact["kind"] == "call.observed" and fact.get("guidedHttpProof") is True)
    if potential_references:
        bindings = [item for item in bindings if item["referenceId"] not in potential_references]
        unresolved = sorted([item for item in unresolved if item["referenceId"] not in potential_references]
                            + [{"referenceId": ref, "state": "unresolved"} for ref in potential_references],
                            key=lambda item: item["referenceId"])
    schemas = {item.get("semanticSchema") for item in (*concepts.values(), *assertions.values())}
    version = ({"ontology_version": HTTP_VERSION} if conditional else
               {"ontology_version": DEPLOYMENT_VERSION} if deployment else
               {"ontology_version": SHARED_VERSION} if 2 in schemas else
               {"ontology_version": SEMANTIC_VERSION} if 1 in schemas else {})
    model = build_model(concepts.values(), assertions.values(), aliases=aliases,
                        bindings=(*bindings, *conditional), tombstones=tombstones, **version)
    reports = {repo: item["coverageReport"] for repo, item in contributions.items() if "coverageReport" in item}
    return {**model, "evidence": dict(sorted(evidence.items())), "unresolvedReferences": unresolved,
            "engineering": engineering,
            "coverage": {repo: reports[repo]["state"] if repo in reports else
                         "complete" if item["complete"] else "partial" for repo, item in sorted(contributions.items())},
            **({"coverageReports": reports, "coverageModules": {
                module["id"]: {"repositoryId": module["repositoryId"], "sourcePath": module["sourcePath"]}
                for module in registry.get("modules", []) if "sourcePath" in module
                and module["id"] in model["concepts"]
                and module["repositoryId"] in reports
                and module["sourcePath"] in reports[module["repositoryId"]]["modules"]
            }} if reports else {})}


def _endpoint_handlers(contribution):
    handlers = {}
    for edge in contribution["assertions"]:
        if edge["type"] == "HANDLED_BY":
            handlers.setdefault(edge["from"], set()).add(edge["to"])
    return handlers


def _module_handler_witnesses(repository, contribution):
    witnesses = {}
    for field in ("moduleHandlerConflicts", "withheldModuleHandlers"):
        for endpoint, records in contribution.get(field, {}).items():
            witnesses.setdefault(endpoint, set()).update(
                (legacy, handler, tuple(paths), ambiguous) for legacy, handler, paths, ambiguous in records)
    endpoints = {row["id"]: row["properties"] for row in contribution["concepts"]
                 if row["kind"] == "APIOperation" and row.get("moduleEndpointScope") == 1}
    for edge in contribution["assertions"]:
        route = endpoints.get(edge["from"])
        if edge["type"] == "HANDLED_BY" and route is not None:
            legacy = _id("api", repository, route["method"], route["path"], route["version"])
            evidence = contribution["evidence"]
            paths = {evidence[key]["path"] for key in edge["evidenceIds"]}
            java = tuple(sorted(path for path in paths if PurePosixPath(path).suffix == ".java"))
            witnesses.setdefault(edge["from"], set()).add((legacy, edge["to"], java, False))
    return witnesses


def _module_endpoint_refresh(repository, previous, candidate, retired_paths):
    previous_handlers, candidate_handlers = map(_endpoint_handlers, (previous, candidate))
    inherited = {} if candidate["complete"] else _module_handler_witnesses(repository, previous)
    live_witnesses = _module_handler_witnesses(repository, candidate)
    witnesses = {endpoint: {row for row in rows if not row[2] or not set(row[2]) <= retired_paths}
                 for endpoint, rows in inherited.items()}
    for endpoint, rows in live_witnesses.items():
        witnesses.setdefault(endpoint, set()).update(rows)
    scoped = {}
    blocked = set(candidate.get("conflictingModuleEndpoints", ()))
    diagnostics = set()
    for endpoint, rows in witnesses.items():
        if endpoint not in blocked and (len({row[1] for row in rows}) > 1 or any(row[3] for row in rows)):
            blocked.add(endpoint)
            diagnostics.add("ENDPOINT_HANDLER_UNSEEN")
    for row in candidate["concepts"]:
        if row["kind"] != "APIOperation" or row.get("moduleEndpointScope") != 1:
            continue
        method, path, version = (row["properties"][key] for key in ("method", "path", "version"))
        legacy = _id("api", repository, method, path, version)
        handlers = candidate_handlers.get(row["id"], set())
        if row["id"] not in blocked:
            scoped.setdefault(legacy, set()).update(handlers)
    superseded = set()
    for legacy, handlers in scoped.items():
        old_handlers = previous_handlers.get(legacy, set())
        if old_handlers & handlers:
            superseded.add(legacy)
            if not candidate["complete"] and old_handlers - handlers:
                diagnostics.add("ENDPOINT_SIBLING_UNSEEN")

    if not candidate["complete"]:
        retired = {row["id"] for row in previous.get("tombstones", ()) if row["kind"] == "APIOperation"}
        previous_scoped_handlers = {row[1] for rows in inherited.values() for row in rows}
        scoped_before = {
            _id("api", repository, row["properties"]["method"], row["properties"]["path"], row["properties"]["version"])
            for row in previous["concepts"] if row["kind"] == "APIOperation" and row.get("moduleEndpointScope") == 1
        }
        scoped_before.update(row[0] for rows in inherited.values() for row in rows)
        for row in candidate["concepts"]:
            key = row["id"]
            if row["kind"] != "APIOperation" or row.get("ownerId") != repository:
                continue
            handlers = candidate_handlers.get(key, set())
            previously_unscoped = previous_handlers.get(key, set()) & handlers
            if (key in retired or handlers & previous_scoped_handlers
                    or key in scoped_before and not previously_unscoped):
                blocked.add(key)
                diagnostics.add("ENDPOINT_OWNER_UNRESOLVED")
    return blocked, superseded, diagnostics, witnesses


def stage_contribution(registry, existing, candidate, *, provider_mappings=(), retired_paths=None, ledger=None,
                       incomplete_changes=False, handler_retired_paths=None):
    """Stage a single repository update and retain older facts on partial coverage."""
    repository = candidate["repositoryId"]
    _check_attestation(candidate, ledger, registry)
    before = reconcile(registry, existing, provider_mappings=provider_mappings, ledger=ledger)
    updated = deepcopy(candidate)
    if previous := existing.get(repository):
        trusted_retired = retired_paths if handler_retired_paths is None else handler_retired_paths
        blocked, superseded, diagnostics, witnesses = _module_endpoint_refresh(
            repository, previous, candidate, set() if incomplete_changes else set(trusted_retired or ()))
        updated["diagnostics"] = sorted(set(updated["diagnostics"]) | diagnostics)
        if "coverageReport" in updated:
            updated["coverageReport"]["diagnostics"] = updated["diagnostics"]

        def endpoint_allowed(item):
            return blocked.isdisjoint((item.get("id"), item.get("from"), item.get("to")))

        # A weaker candidate can share the CodeSymbol ID of an already scoped
        # handler. Keep its current proved owner and withhold legacy route-only groups.
        scoped_nodes = {item["id"] for item in previous["concepts"] if item.get("moduleEndpointScope") == 1}
        discarded_edges = [edge for edge in candidate["assertions"] if not endpoint_allowed(edge)]
        route_groups = {edge["from"] for edge in discarded_edges if edge["type"] == "EXPOSES"}
        active_groups = {edge["from"] for edge in candidate["assertions"]
                         if edge["type"] == "EXPOSES" and endpoint_allowed(edge)}
        groups = {item["id"] for item in candidate["concepts"] if item["kind"] == "EntryPointGroup"}
        weak_nodes = (route_groups - active_groups) & groups
        if not candidate["complete"]:
            weak_nodes.update(item["id"] for item in candidate["concepts"]
                              if item["id"] in scoped_nodes and item.get("moduleEndpointScope") != 1)
        for group in ("concepts", "assertions"):
            updated[group] = [item for item in updated[group] if endpoint_allowed(item)
                              and weak_nodes.isdisjoint((item.get("id"), item.get("from"), item.get("to")))]
        if not candidate["complete"]:
            retired = {evidence_id for evidence_id, record in previous["evidence"].items()
                       if record.get("path") in (retired_paths or ())}
            if (ledger is not None and (retired_paths is None or incomplete_changes)
                    and previous["snapshotId"] != candidate["snapshotId"]):
                # Without a complete change list, previous model evidence cannot prove source is unchanged.
                retired.update(witness["evidenceId"] for review in previous["verificationAudit"]
                               for result in review["verification"] if result["outcome"] == "supported"
                               for witness in result["witnesses"])
            protected = {endpoint for item in previous["assertions"]
                         if item.get("properties", {}).get("claimClass") == "normative"
                         for endpoint in (item["from"], item["to"])}

            def retain(item):
                if not endpoint_allowed(item) or not superseded.isdisjoint(
                        (item.get("id"), item.get("from"), item.get("to"))):
                    return False
                if (item.get("semanticSchema") or item.get("angularHttpCaller") == 1
                        or item.get("angularHttpCallerProof") is True or item.get("directAngularGet")
                        or item.get("springGetSlot") is True):
                    return False
                citations = set(item.get("evidenceIds", []))
                if item.get("moduleEndpointScope") == 1 and citations & retired:
                    return False
                expired = bool(citations & retired) if ledger is not None else bool(citations) and citations <= retired
                return (item.get("id") in protected or not expired
                        or item.get("properties", {}).get("claimClass") == "normative")

            for group in ("concepts", "assertions"):
                entries = {item["id"]: item for item in previous[group] if retain(item)}
                entries.update({item["id"]: item for item in updated[group]})
                updated[group] = list(entries.values())
            retained_concepts = {item["id"] for item in updated["concepts"]}
            previous_concepts = {item["id"] for item in previous["concepts"]}
            removed = previous_concepts - retained_concepts
            inactive = {item["id"] for item in updated["concepts"] if item.get("moduleEndpointScope") == 1
                        and item.get("ownerId") in removed}
            if inactive:
                updated["concepts"] = [item for item in updated["concepts"] if item["id"] not in inactive]
                removed.update(inactive)
            updated["assertions"] = [item for item in updated["assertions"]
                                     if item["from"] not in removed and item["to"] not in removed]
            engineering = [item for item in previous["engineeringCandidates"] if retain(item)]
            merged = {_digest(item): item for item in (*engineering, *candidate["engineeringCandidates"])}
            updated["engineeringCandidates"] = list(merged.values())
            updated["evidence"] = {**previous["evidence"], **candidate["evidence"]}
            if ledger is not None:
                for field, key in (("verificationAudit", "receiptId"), ("extractionReceipts", None)):
                    by_id = {value[key] if key else value: value
                             for value in (*previous[field], *candidate[field])}
                    updated[field] = [by_id[item] for item in sorted(by_id)]
            updated["applicationIds"] = sorted(set(
                previous.get("applicationIds", [previous["applicationId"]])
            ) | set(candidate.get("applicationIds", [candidate["applicationId"]])))
        active_ids = {item["id"] for item in updated["concepts"]}
        updated.pop("withheldModuleHandlers", None)
        if not candidate["complete"]:
            pending = {endpoint: [[legacy, handler, list(paths), ambiguous]
                                  for legacy, handler, paths, ambiguous in sorted(rows)]
                       for endpoint, rows in witnesses.items()
                       if endpoint not in active_ids and rows}
            if pending:
                updated["withheldModuleHandlers"] = dict(sorted(pending.items()))
        withheld, no_longer_declared = _spring_authority_withdrawals(previous, updated, retired_paths, active_ids)
        withheld_ids = {row["id"] for record in withheld.values() for row in record["concepts"]}
        previous_module_rows = {row["id"]: row for row in previous.get("withheldModuleEndpoints", ())}
        previous_module_rows.update({row["id"]: {"id": row["id"], "kind": row["kind"], "contributionId": repository}
                                     for row in previous["concepts"] if row.get("moduleEndpointScope") == 1})
        unpublished_modules = [row for key, row in previous_module_rows.items() if key not in active_ids]
        if unpublished_modules and not candidate["complete"]:
            updated["withheldModuleEndpoints"] = sorted(unpublished_modules, key=lambda row: row["id"])
            withheld_ids.update(row["id"] for row in unpublished_modules)
            updated["diagnostics"] = sorted(set(updated["diagnostics"]) | {"ENDPOINT_SCOPE_INCOMPLETE"})
            if "coverageReport" in updated:
                updated["coverageReport"]["diagnostics"] = updated["diagnostics"]
        elif candidate["complete"]:
            no_longer_declared.extend(unpublished_modules)
        old_aliases = {item["alias"]: item for item in previous.get("aliases", [])}
        for alias in updated.get("aliases", []):
            if alias["conceptId"] not in active_ids or old_aliases.setdefault(alias["alias"], alias) != alias:
                raise ModelError("INVALID_ALIAS", alias["alias"])
        updated["aliases"] = [alias for alias in old_aliases.values() if alias["conceptId"] in active_ids]
        retired = {item["id"]: item for item in previous.get("tombstones", [])}
        retired.update({item["id"]: item for item in no_longer_declared})
        for item in previous["concepts"]:
            if item["id"] not in active_ids | withheld_ids:
                retired[item["id"]] = {"id": item["id"], "kind": item["kind"], "contributionId": repository}
        for alias in old_aliases.values():
            if alias["conceptId"] not in active_ids:
                retired[alias["alias"]] = {"id": alias["alias"], "kind": "Alias", "contributionId": repository}
        if retired:
            updated["tombstones"] = list(retired.values())
    staged = {**existing, repository: ledger._seal_contribution(updated) if ledger is not None else updated}
    after = reconcile(registry, staged, provider_mappings=provider_mappings, ledger=ledger)
    diff = {}
    for group in ("concepts", "assertions", "bindings", "aliases", "tombstones"):
        old, new = before.get(group, {}), after.get(group, {})
        diff[group] = {
            "added": sorted(new.keys() - old.keys()), "retired": sorted(old.keys() - new.keys()),
            "updated": sorted(key for key in old.keys() & new.keys() if old[key] != new[key]),
        }
    return {"contributions": staged, "model": after, "diff": diff,
            "diagnostics": updated["diagnostics"], "complete": updated["complete"]}


def _spring_authority_withdrawals(previous, updated, retired_paths, active_ids):
    """Keep a still-declared route's identities eligible during an authority denial."""
    candidates = dict(updated.get("springAuthorityCandidates", {}))
    prior_candidates = previous.get("springAuthorityCandidates", {})
    for path, record in prior_candidates.items():
        if path not in (retired_paths or ()):
            candidates.setdefault(path, record)
    if candidates:
        updated["springAuthorityCandidates"] = candidates
    if not candidates and not previous.get("springAuthorityWithheld"):
        return {}, []

    def same_declaration(first, second):
        return all(first[key] == second[key] for key in ("package", "route", "handler"))

    withheld = {}
    no_longer_declared = []
    for path, record in previous.get("springAuthorityWithheld", {}).items():
        current = candidates.get(path)
        remaining = [row for row in record["concepts"] if row["id"] not in active_ids]
        if current and same_declaration(record["declaration"], current):
            if remaining:
                withheld[path] = {"declaration": current, "concepts": remaining}
        else:
            no_longer_declared.extend(remaining)

    concepts = {item["id"]: item for item in previous["concepts"]}
    for fact in previous["engineeringCandidates"]:
        if not fact.get("springPathlessPost"):
            continue
        paths = {previous["evidence"][key]["path"] for key in fact["evidenceIds"]}
        if len(paths) != 1:
            continue
        path, = paths
        current = candidates.get(path)
        if (not current or current["established"] or current["route"] != fact["path"]
                or current["handler"] != fact["handler"]):
            continue
        operation_ids = {item["id"] for item in concepts.values() if item["kind"] == "APIOperation"
                         and item["properties"].get("method") == "POST"
                         and item["properties"].get("path") == fact["path"]
                         and set(item["evidenceIds"]) & set(fact["evidenceIds"])}
        related = set(operation_ids)
        for edge in previous["assertions"]:
            if edge["from"] in operation_ids and edge["type"] == "HANDLED_BY":
                if concepts[edge["to"]]["properties"].get("symbol") == fact["handler"]:
                    related.add(edge["to"])
            if edge["to"] in operation_ids and edge["type"] == "EXPOSES":
                if concepts.get(edge["from"], {}).get("kind") == "EntryPointGroup":
                    related.add(edge["from"])
        rows = [{"id": key, "kind": concepts[key]["kind"], "contributionId": previous["repositoryId"]}
                for key in sorted(related - active_ids)]
        if rows:
            withheld[path] = {"declaration": current, "concepts": rows}
    if withheld:
        updated["springAuthorityWithheld"] = withheld
    return withheld, no_longer_declared
