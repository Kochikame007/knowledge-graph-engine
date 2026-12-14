"""Explicit registration of the engine's implemented knowledge mechanisms."""

import re

from kge_v5.acquisition import angular, fastapi_static, openapi
from kge_v5.acquisition.build_delivery import _compose, _maven, _workflow
from kge_v5.acquisition.java_spring import _java, _properties, _spring_yaml
from kge_v5.acquisition.javascript_declarations import _angular_config, _node_metadata, _typescript
from kge_v5.acquisition.mechanisms import (
    Adapter, CorrelationResult, Correlator, CoverageGap, MechanismRegistry, local_ranges,
)
from kge_v5.acquisition.observations import OBSERVATION_SCHEMA
from kge_v5.acquisition.openapi_declarations import _openapi
from kge_v5.acquisition.python_declarations import _python_project, _python_source, tomllib
from kge_v5.sources.registry import _digest


_STATIC = ("STATIC_DECLARATIONS_ONLY",)
BUILTINS = (
    Adapter("maven", "3", lambda path: path.name == "pom.xml", _maven, ("build",), limitations=_STATIC),
    Adapter("node", "2", lambda path: path.name in {"package.json", "project.json"}, _node_metadata, ("build",),
            limitations=_STATIC),
    Adapter("spring-properties", "2", lambda path: path.name.startswith("application") and path.suffix == ".properties",
            _properties, ("configuration",), limitations=_STATIC),
    Adapter("spring-yaml", "2", lambda path: bool(re.fullmatch(r"application(?:-[\w.-]+)?\.ya?ml", path.name)),
            _spring_yaml, ("configuration",), evidence_requests=local_ranges, limitations=_STATIC),
    Adapter("github-actions", "2", lambda path: path.parts[:2] == (".github", "workflows") and path.suffix in {".yml", ".yaml"},
            _workflow, ("delivery",), limitations=_STATIC),
    Adapter("compose", "1", lambda path: bool(
        re.fullmatch(r"(?:docker-)?compose(?:\.[\w.-]+)?\.ya?ml", path.name)), _compose, ("delivery",),
            evidence_requests=local_ranges, limitations=_STATIC),
    Adapter("java-spring", "6", lambda path: path.suffix == ".java", _java, ("api", "configuration"),
            outbound_references=True, limitations=_STATIC),
    Adapter("openapi", "1", openapi.matches, _openapi, ("api",), evidence_requests=local_ranges, limitations=_STATIC),
    Adapter("typescript-express", "4", lambda path: path.suffix == ".ts", _typescript, ("api",),
            outbound_references=True, evidence_requests=local_ranges, limitations=_STATIC),
    Adapter("angular-config", "1", lambda path: path.name == "angular.json", _angular_config, ("build",),
            limitations=_STATIC),
    Adapter("python-source", "4", lambda path: path.suffix == ".py", _python_source, ("api",), limitations=_STATIC),
    Adapter("python-project", "1", lambda path: path.name == "pyproject.toml", _python_project, ("build",),
            available=tomllib is not None, limitations=_STATIC + ("TOMLLIB_REQUIRED",)),
)


def _angular_join(candidates, evidence):
    clients, unresolved = angular.join_references(candidates, evidence)
    return CorrelationResult(tuple(clients), tuple(
        CoverageGap("typescript-express", path, "ANGULAR_HTTP_ENVIRONMENT_UNRESOLVED") for path in sorted(unresolved)),
        _proof_inputs(candidates, clients, ("api.angular-reference", "api.angular-base")))


def _openapi_join(candidates, evidence):
    output = openapi.join_contracts(candidates, evidence)
    return CorrelationResult(tuple(output), processed=_proof_inputs(
        candidates, output, ("api.contract-operation", "api.interface-implementation")))


def _fastapi_join(candidates, evidence):
    output = fastapi_static.join_routes(candidates, evidence)
    return CorrelationResult(tuple(output), processed=_proof_inputs(candidates, output, prefixes=("api.fastapi-",)))


def _proof_inputs(candidates, output, kinds=(), *, prefixes=()):
    """Account for inputs contributing citations to a legacy built-in result."""
    proof = {citation for fact in output for citation in fact["evidenceIds"]}
    return tuple(index for index, fact in enumerate(candidates)
                 if (fact["kind"] in kinds or fact["kind"].startswith(prefixes))
                 and set(fact["evidenceIds"]) <= proof)


MECHANISMS = MechanismRegistry(BUILTINS, (
    Correlator("openapi-contract", "1", 10, _openapi_join, ("api",),
               consumes=("api.contract-operation", "api.interface-implementation"),
               refresh_matches=openapi.matches, output_matches=lambda fact: fact.get("declaredContract"),
               recognizes=openapi.matches,
               limitations=("UNIQUE_STATIC_GENERATOR_AND_HANDLER",)),
    Correlator("fastapi-route", "1", 20, _fastapi_join, ("api",),
               consumes_prefixes=("api.fastapi-",), refresh_matches=lambda path: path.name == "pyproject.toml",
               recognizes=lambda path: path.suffix == ".py",
               limitations=("STATIC_MOUNT_AND_SETTINGS_ONLY",)),
    Correlator("angular-http", "1", 30, _angular_join, ("api",),
               consumes=("api.angular-reference", "api.angular-base"),
               refresh_matches=lambda path: path.name == "angular.json", output_matches=lambda fact: fact.get("angularHttp"),
               recognizes=lambda path: path.suffix == ".ts" or path.name == "angular.json",
               limitations=("STATIC_HTTP_AND_AGREEING_ENVIRONMENTS",)),
))


# These were executed implicitly in this order before correlations became registered.
_LEGACY_CORRELATION = (("openapi-contract", "1", 10, True), ("fastapi-route", "1", 20, True),
                       ("angular-http", "1", 30, True))


def mechanism_versions(registry=MECHANISMS):
    versions = {item.id: item.version for item in registry.declarations}
    unavailable = [item.id for item in registry.declarations if not item.available]
    if unavailable:
        versions["declarations:unavailable"] = unavailable
    signature = registry.correlation_signature()
    if signature != _LEGACY_CORRELATION:
        versions["correlation:signature"] = [list(item) for item in signature]
    return versions


def mechanism_fingerprint(registry=MECHANISMS):
    """Bind operational lifecycle contracts separately from canonical F03 metadata."""
    budget = registry.correlation_budget
    return _digest({"correlationLifecycle": 2, "observationSchema": OBSERVATION_SCHEMA,
                    **({"springPathlessPostAuthority": 2} if any(
                        item.parse is _java for item in registry.declarations) else {}),
                    "versions": mechanism_versions(registry),
                    "budget": (budget.runs, budget.units),
                    "declarations": [(item.id, item.categories, item.intermediates, item.outbound_references, item.strategy)
                                     for item in registry.declarations],
                    "correlators": [(item.id, item.categories, item.consumes, item.consumes_prefixes,
                                     item.requires, item.inputs, item.produces, item.intermediates)
                                    for item in registry.correlators]})
