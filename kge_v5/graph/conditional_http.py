"""Canonical validation for the bounded conditional HTTP binding."""

import re

from kge_v5.sources.registry import _digest


VERSION = "1.4"
KIND = "conditionalHttp"
RULE_VERSION = 1
_HOST = re.compile(r"[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?")
_NAME = r"[A-Za-z_][A-Za-z0-9_]*"
_PATH = rf"(?P<prefix>(?:/[A-Za-z0-9_-]+)+)/\{{{_NAME}%s\}}(?P<suffix>(?:/[A-Za-z0-9_-]+)+)"
_CALLER = re.compile(_PATH % "")
_PROVIDER = re.compile(_PATH % r":\.\*")
_FIELDS = frozenset({"id", "kind", "ruleVersion", "assertionId", "referenceId", "apiId",
                     "approvalId", "conditions", "evidenceIds"})


def conditions(host):
    return {"authority": {"scheme": "http", "host": host, "mode": "defaultWithoutDomainArgument"},
            "segment": {"alphabet": "[A-Za-z0-9_-]", "minimum": 1, "maximum": 64}}


def identity(assertion, reference, target):
    return "binding:" + _digest((KIND, RULE_VERSION, assertion, reference, target))


def _same_shape(reference, operation):
    caller = reference["properties"]
    provider = operation["properties"]
    caller_route = _CALLER.fullmatch(caller["path"]) if isinstance(caller.get("path"), str) else None
    provider_route = _PROVIDER.fullmatch(provider["path"]) if isinstance(provider.get("path"), str) else None
    return (caller.get("method") == provider.get("method") == "POST"
            and caller.get("version", "") == provider.get("version", "")
            and caller_route is not None and provider_route is not None
            and caller_route.groupdict() == provider_route.groupdict())


def _could_overlap(reference, operation):
    caller, target = reference["properties"], operation["properties"]
    if caller.get("method") != target.get("method") or caller.get("version", "") != target.get("version", ""):
        return False
    expected = caller["path"].split("/")[1:]
    offered = target["path"].split("/")[1:]
    # A nonliteral path expression outside the supported grammar is uncertain.
    # Competing exact literals are relevant only where they could occupy the slot.
    if (target["path"].count("{") != target["path"].count("}")
            or any(("{" in segment) != ("}" in segment) for segment in offered)
            or any(("*" in segment or ":" in segment) and not segment.endswith(":.*}") for segment in offered)):
        return True
    if len(expected) != len(offered):
        return False
    for left, right in zip(expected, offered):
        if "{" in left:
            if "{" not in right and not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", right):
                return False
        elif "{" not in right and left != right:
            return False
    return True


def components(binding, concepts, assertions):
    """Validate the exact call and one provider handler and return their proof records."""
    reference = concepts.get(binding["referenceId"], {})
    operation = concepts.get(binding["apiId"], {})
    call = assertions.get(binding["assertionId"], {})
    source = concepts.get(call.get("from"), {})
    caller_repo = source.get("contributionId")
    provider_repo = operation.get("contributionId")
    if (reference.get("kind") != "ExternalReference" or reference.get("semanticSchema")
            or operation.get("kind") != "APIOperation" or operation.get("semanticSchema")
            or source.get("kind") != "CodeSymbol" or source.get("semanticSchema")
            or call.get("type") != "INVOKES" or call.get("semanticSchema") or call.get("to") != reference["id"]
            or caller_repo == provider_repo or not caller_repo or not provider_repo
            or reference.get("contributionId") != caller_repo or call.get("contributionId") != caller_repo
            or operation.get("ownerId") != provider_repo
            or operation.get("properties", {}).get("providerId", provider_repo) != provider_repo
            or concepts.get(caller_repo, {}).get("kind") != "Repository"
            or concepts.get(provider_repo, {}).get("kind") != "Repository"
            or not _same_shape(reference, operation)):
        return None
    handlers = [edge for edge in assertions.values() if edge["from"] == operation["id"]
                and edge["type"] == "HANDLED_BY"]
    if len(handlers) != 1:
        return None
    handler_edge, = handlers
    handler = concepts.get(handler_edge["to"], {})
    if (handler.get("kind") != "CodeSymbol" or handler.get("semanticSchema")
            or handler.get("contributionId") != provider_repo or handler_edge.get("contributionId") != provider_repo):
        return None
    return (caller_repo, (source, reference, call)), (provider_repo, (operation, handler, handler_edge))


def record_valid(binding, concepts, assertions):
    if (binding.keys() != _FIELDS or binding["kind"] != KIND or type(binding["ruleVersion"]) is not int
            or binding["ruleVersion"] != RULE_VERSION
            or any(not isinstance(binding[key], str) or not binding[key] for key in (
                   "assertionId", "referenceId", "apiId", "approvalId"))
            or binding["id"] != identity(binding["assertionId"], binding["referenceId"], binding["apiId"])):
        return False
    proof = components(binding, concepts, assertions)
    if not proof:
        return False
    host = concepts[binding["referenceId"]]["properties"].get("serviceKey")
    expected = conditions(host)
    declared = binding["conditions"]
    if (not isinstance(host, str) or not _HOST.fullmatch(host) or declared != expected
            or any(type(declared["segment"][key]) is not int for key in ("minimum", "maximum"))):
        return False
    if any(not row.get("evidenceIds") or not isinstance(row["evidenceIds"], list)
           or any(not isinstance(citation, str) for citation in row["evidenceIds"])
           for _, rows in proof for row in rows):
        return False
    return binding["evidenceIds"] == sorted({key for _, rows in proof for row in rows for key in row["evidenceIds"]})


def project(contributions, concepts, assertions, mappings):
    """Compose only sealed source proofs. Declaration extraction is a separate authority."""
    callers, providers = {}, {}
    for repository, contribution in contributions.items():
        for fact in contribution.get("conditionalHttpProofs", ()):
            if (type(fact.get("ruleVersion")) is not int or fact["ruleVersion"] != RULE_VERSION
                    or fact.get("snapshotId") != contribution["snapshotId"]):
                continue
            if set(fact) == {"assertionId", "ruleVersion", "snapshotId"}:
                call = assertions.get(fact["assertionId"], {})
                if call.get("type") == "INVOKES" and call.get("contributionId") == repository:
                    callers[call["id"]] = (repository, call["to"])
            elif set(fact) == {"apiId", "ruleVersion", "snapshotId"}:
                target = concepts.get(fact["apiId"], {})
                if target.get("kind") == "APIOperation" and target.get("contributionId") == repository:
                    providers[fact["apiId"]] = repository
    bindings = []
    for call_id, (caller_repo, reference_id) in sorted(callers.items()):
        reference = concepts.get(reference_id, {})
        properties = reference.get("properties", {})
        host, path = properties.get("serviceKey"), properties.get("path")
        if (reference.get("kind") != "ExternalReference" or reference.get("semanticSchema")
                or not isinstance(host, str) or not _HOST.fullmatch(host)
                or not isinstance(path, str) or not _CALLER.fullmatch(path)):
            continue
        choices = [row for row in mappings if row["serviceKey"] == host
                   and row.get("protocol") is None and row.get("namespace") is None]
        # Legacy approval authorizes one repository, with no application or module fallback.
        if len(choices) != 1 or not (provider := choices[0].get("repositoryId")) or provider == caller_repo:
            continue
        possible = [row for row in concepts.values() if row["kind"] == "APIOperation"
                    and row.get("contributionId") == provider and _could_overlap(reference, row)]
        if len(possible) != 1 or providers.get(possible[0]["id"]) != provider:
            continue
        caller_profile = contributions[caller_repo].get("guidedHttpProof", {}).get("profileDigest")
        provider_profile = contributions[provider].get("guidedHttpProof", {}).get("profileDigest")
        if caller_profile != provider_profile:
            continue
        target = possible[0]["id"]
        binding = {"id": identity(call_id, reference_id, target), "kind": KIND, "ruleVersion": RULE_VERSION,
                   "assertionId": call_id, "referenceId": reference_id, "apiId": target,
                   "approvalId": choices[0]["approvalId"], "conditions": conditions(host)}
        proof = components(binding, concepts, assertions)
        if proof and all(
                contributions[repo]["evidence"].get(key, {}).get("snapshotId") == contributions[repo]["snapshotId"]
                for repo, rows in proof for row in rows for key in row.get("evidenceIds", ())):
            binding["evidenceIds"] = sorted({key for _, rows in proof for row in rows for key in row["evidenceIds"]})
            bindings.append(binding)
    return bindings, {reference for _, reference in callers.values()}
