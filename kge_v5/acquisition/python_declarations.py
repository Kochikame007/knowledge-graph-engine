"""Static Python, FastAPI and project declarations."""

import ast
import re

try:
    import tomllib
except ImportError:  # Python 3.10 retains all other built-in adapters.
    tomllib = None

from kge_v5.acquisition import fastapi_static
from kge_v5.acquisition.declaration_support import _unambiguous_routes
from kge_v5.acquisition.mechanisms import PartialInspection


def _python_source(path, text):
    tree = ast.parse(text)
    source_imports = fastapi_static.imports(tree)
    methods = {"get", "post", "put", "patch", "delete", "head", "options", "trace"}
    constructors = {"FastAPI", "APIRouter"}
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == "fastapi":
            constructors.update(alias.asname or alias.name for alias in node.names
                                if alias.name in {"FastAPI", "APIRouter"})
    aliases = {alias.asname or alias.name: alias.name for node in tree.body
               if isinstance(node, ast.ImportFrom) and node.module == "fastapi" for alias in node.names}
    declarations = {
        node.targets[0].id: node.value for node in tree.body
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
        and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name)
        and node.value.func.id in constructors
    }
    roots = {name for name, call in declarations.items()
             if aliases.get(call.func.id, call.func.id) == "FastAPI"}
    routers = declarations.keys() - roots
    route_prefixes = {name: [(None, "")] for name in roots}
    proven = {name for name, call in declarations.items() if isinstance(call.func, ast.Name)
              and source_imports.get(call.func.id) in {"fastapi.FastAPI", "fastapi.APIRouter"}
              and (name in roots or any(
                  keyword.arg == "prefix" and isinstance(keyword.value, ast.Constant)
                  and fastapi_static.valid_prefix(keyword.value.value) for keyword in call.keywords)
                   or all(keyword.arg != "prefix" for keyword in call.keywords))}
    facts = fastapi_static.defaults(tree, source_imports)
    facts.extend({"kind": "api.fastapi-symbol", "symbol": name} for name in sorted(proven))
    unresolved = 0

    def literal(node):
        return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None

    def prefix(call):
        if any(keyword.arg is None for keyword in call.keywords):
            return None
        node = next((keyword.value for keyword in call.keywords if keyword.arg == "prefix"), None)
        value = literal(node) if node is not None else ""
        return value if value == "" or value and value.startswith("/") and not value.endswith("/") else None

    direct_calls = {node.value for node in tree.body if isinstance(node, ast.Expr)}
    for call in ast.walk(tree):
        if (not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute)
                or call.func.attr != "include_router"):
            continue
        target = call.args[0] if call.args else None
        receiver = call.func.value
        if (call in direct_calls and isinstance(receiver, ast.Name) and receiver.id in roots
                and isinstance(target, ast.Name) and target.id in routers
                and (outer := prefix(call)) is not None and (inner := prefix(declarations[target.id])) is not None):
            route_prefixes.setdefault(target.id, []).append((call.lineno, outer + inner))
        else:
            unresolved += 1
            if (call not in direct_calls or not isinstance(receiver, ast.Name) or receiver.id not in proven
                    or len(call.args) != 1 or any(keyword.arg is None for keyword in call.keywords)
                    or not (imported := fastapi_static.symbol(target, source_imports))):
                continue
            outer = prefix(call)
            setting = next((keyword.value for keyword in call.keywords if keyword.arg == "prefix"), None)
            prefix_ref = fastapi_static.symbol(setting, source_imports) if outer is None else None
            if outer is not None or prefix_ref:
                parent_prefix = prefix(declarations[receiver.id]) or "" if receiver.id in routers else ""
                facts.append({"kind": "api.fastapi-mount", "parent": receiver.id, "target": imported,
                              "prefix": parent_prefix + (outer or ""), "prefixRef": prefix_ref,
                              "root": receiver.id in roots})
    routes = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            function = decorator.func if isinstance(decorator, ast.Call) else decorator
            if (not isinstance(function, ast.Attribute)
                    or function.attr not in methods | {"api_route", "route", "websocket"}):
                continue
            owner = function.value.id if isinstance(function.value, ast.Name) else None
            if owner not in declarations and not declarations and "APIRouter" not in text and "FastAPI" not in text:
                continue
            route = literal(decorator.args[0]) if isinstance(decorator, ast.Call) and decorator.args else None
            prefixes = {base for line, base in route_prefixes.get(owner, ())
                        if line is None or line > node.end_lineno}
            if (node not in tree.body or function.attr not in methods or route is None or not route.startswith("/")
                    or not prefixes):
                unresolved += 1
                if (node in tree.body and owner in proven & routers and function.attr in methods
                        and route and route.startswith("/") and not route.startswith("//")
                        and (local_prefix := prefix(declarations[owner])) is not None):
                    facts.append({"kind": "api.fastapi-local", "method": function.attr.upper(),
                                  "path": local_prefix + route, "routeOwner": owner,
                                  "routeOwnerKind": "router", "handler": node.name})
                continue
            routes.extend({"kind": "api.operation", "method": function.attr.upper(), "path": base + route,
                          "routeOwner": owner, "routeOwnerKind": "router" if owner in routers else "application",
                          "handler": node.name} for base in sorted(prefixes))
    routes, ambiguous = _unambiguous_routes(routes)
    facts.extend(routes)
    unresolved += ambiguous
    if unresolved:
        raise PartialInspection(facts, "UNRESOLVED_FASTAPI_DECLARATION_OR_MOUNT", unresolved)
    return facts


def _python_project(path, text):
    if tomllib is None:
        raise ValueError("TOML parser unavailable")
    project = tomllib.loads(text).get("project", {})
    if not isinstance(project, dict) or not isinstance(project.get("dependencies", []), list):
        raise ValueError("invalid project metadata")
    return [{"kind": "dependency.python.declared", "requirement": dependency}
            for dependency in project.get("dependencies", []) if isinstance(dependency, str)]
