"""Explicit registration of the engine's implemented knowledge mechanisms."""

import re

from kge_v5 import angular, fastapi_static, openapi
from kge_v5.build_delivery import _compose, _maven, _workflow
from kge_v5.java_spring import _java, _properties, _spring_yaml
from kge_v5.javascript_declarations import _angular_config, _node_metadata, _typescript
from kge_v5.mechanisms import Adapter, CorrelationResult, Correlator, CoverageGap, MechanismRegistry, local_ranges
from kge_v5.openapi_declarations import _openapi
from kge_v5.python_declarations import _python_project, _python_source, tomllib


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
    Adapter("java-spring", "5", lambda path: path.suffix == ".java", _java, ("api", "configuration"),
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
        CoverageGap("typescript-express", path, "ANGULAR_HTTP_ENVIRONMENT_UNRESOLVED") for path in sorted(unresolved)))


def _openapi_join(candidates, evidence):
    return CorrelationResult(tuple(openapi.join_contracts(candidates, evidence)))


def _fastapi_join(candidates, evidence):
    return CorrelationResult(tuple(fastapi_static.join_routes(candidates, evidence)))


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
