"""Deterministic scoring for hand-authored KGE retrieval benchmarks."""

import math


def _ids(items):
    if not isinstance(items, list):
        return set()
    return {
        item["id"] for item in items
        if isinstance(item, dict) and isinstance(item.get("id"), str)
    }


def _set_metrics(expected, retrieved):
    expected_ids = set(expected)
    retrieved_ids = set(retrieved)
    matched = expected_ids & retrieved_ids
    return {
        "expectedCount": len(expected_ids),
        "retrievedCount": len(retrieved_ids),
        "matchedCount": len(matched),
        "precision": len(matched) / len(retrieved_ids) if retrieved_ids else 0.0,
        "recall": len(matched) / len(expected_ids) if expected_ids else 0.0,
        "missingIds": sorted(expected_ids - retrieved_ids),
        "unexpectedIds": sorted(retrieved_ids - expected_ids),
    }


def score_context(result, expected, *, pinned_commit=None):
    """Score one resolver result against an independently authored answer key."""
    if not isinstance(result, dict) or not isinstance(expected, dict):
        raise ValueError("benchmark result and expected answer must be objects")
    expected_ids = {}
    for key in ("conceptIds", "edgeIds", "evidenceIds"):
        value = expected.get(key, [])
        if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
            raise ValueError(f"benchmark expected {key} must be an array of strings")
        expected_ids[key] = value
    expected_path_values = expected.get("paths", [])
    if not isinstance(expected_path_values, list) or any(
        not isinstance(path, list) or any(not isinstance(node_id, str) for node_id in path)
        for path in expected_path_values
    ):
        raise ValueError("benchmark expected paths must be arrays of node-ID arrays")
    concepts = result.get("concepts", [])
    edges = result.get("edges", [])
    evidence = result.get("evidence", [])
    paths = result.get("paths", [])
    if not all(isinstance(value, list) for value in (concepts, edges, evidence, paths)):
        raise ValueError("benchmark result concepts, edges, evidence and paths must be arrays")
    budgets = result.get("budgets")
    if not isinstance(budgets, dict):
        raise ValueError("benchmark result must include a budgets object")

    path_nodes = {
        tuple(path["nodes"])
        for path in paths
        if isinstance(path, dict)
        and isinstance(path.get("nodes"), list)
        and all(isinstance(node_id, str) for node_id in path["nodes"])
    }
    expected_paths = {tuple(path) for path in expected_path_values}
    cited_source_ids = {
        source_id
        for entity in concepts + edges
        if isinstance(entity, dict) and isinstance(entity.get("sourceIds"), list)
        for source_id in entity["sourceIds"]
        if isinstance(source_id, str)
    }
    returned_evidence_ids = _ids(evidence)
    missing_provenance = sorted(cited_source_ids - returned_evidence_ids)
    pinned_sources = [
        source for source in evidence
        if isinstance(source, dict) and source.get("type") == "SOURCE_CODE"
    ]
    pin_mismatches = sorted(
        source.get("id")
        for source in pinned_sources
        if source.get("commit") != pinned_commit
    ) if pinned_commit is not None else []
    unsupported_test_passes = []
    evidence_by_id = {
        source["id"]: source
        for source in evidence
        if isinstance(source, dict) and isinstance(source.get("id"), str)
    }
    for edge in edges:
        if not isinstance(edge, dict) or edge.get("type") != "VERIFIED_BY":
            continue
        properties = edge.get("properties", {})
        if not isinstance(properties, dict):
            continue
        execution_status = properties.get("executionStatus")
        claims_pass = properties.get("passed") is True or execution_status == "PASSED"
        if not claims_pass:
            continue
        test_sources = [
            evidence_by_id[source_id]
            for source_id in edge.get("sourceIds", [])
            if isinstance(source_id, str) and source_id in evidence_by_id
        ] if isinstance(edge.get("sourceIds"), list) else []
        if not any(
            source.get("type") == "TEST_EXECUTION"
            and isinstance(source.get("runId"), str) and source["runId"].strip()
            and isinstance(source.get("command"), str) and source["command"].strip()
            and isinstance(source.get("commit"), str) and source["commit"].strip()
            and type(source.get("testCount")) is int
            and source["testCount"] > 0
            and type(source.get("exitCode")) is int
            and source["exitCode"] == 0
            for source in test_sources
        ):
            unsupported_test_passes.append(edge.get("id"))

    serialized_chars = budgets.get("serializedChars", 0)
    if type(serialized_chars) is not int or serialized_chars < 0:
        raise ValueError("benchmark result must include a non-negative serialized character count")
    return {
        "outcome": result.get("outcome"),
        "reasonCodes": sorted(
            item for item in result.get("reasonCodes", []) if isinstance(item, str)
        ),
        "concepts": _set_metrics(expected_ids["conceptIds"], _ids(concepts)),
        "edges": _set_metrics(expected_ids["edgeIds"], _ids(edges)),
        "evidence": _set_metrics(expected_ids["evidenceIds"], returned_evidence_ids),
        "paths": _set_metrics(expected_paths, path_nodes),
        "provenance": {
            "citedSourceCount": len(cited_source_ids),
            "resolvedSourceCount": len(cited_source_ids) - len(missing_provenance),
            "missingSourceIds": missing_provenance,
            "sourceCommitMismatches": pin_mismatches,
        },
        "safety": {
            "approvalGranted": result.get("approvalGranted") is True,
            "workflowStateIncluded": result.get("workflowStateIncluded") is True,
            "unsupportedTestPassClaims": sorted(
                item for item in unsupported_test_passes if isinstance(item, str)
            ),
            "trustBoundaryPresent": isinstance(result.get("trustBoundary"), str)
            and bool(result["trustBoundary"]),
        },
        "coverage": result.get("coverage", {}),
        "budget": {
            "serializedChars": serialized_chars,
            "estimatedTokens": math.ceil(serialized_chars / 4),
            "tokenEstimateMethod": "ceil(serializedChars / 4); approximate, not model-tokenizer output",
            "maxChars": budgets.get("maxChars"),
        },
        "truncated": result.get("truncated") is True,
    }


def evaluate_case(output, case, authorizer):
    """Run and score one benchmark case with the caller's trusted authorizer."""
    if not isinstance(case, dict) or not isinstance(case.get("request"), dict):
        raise ValueError("benchmark case must include a request object")
    expected = case.get("expected")
    if not isinstance(expected, dict):
        raise ValueError("benchmark case must include an expected-answer object")
    from kg_resolver import resolve_task_context

    result = resolve_task_context(output, case["request"], authorizer)
    pinned_commit = case.get("commit")
    if pinned_commit is not None and not isinstance(pinned_commit, str):
        raise ValueError("benchmark commit must be a string")
    return score_context(result, expected, pinned_commit=pinned_commit)
