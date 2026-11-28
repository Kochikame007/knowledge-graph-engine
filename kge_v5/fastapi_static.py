"""Join bounded FastAPI declarations from imported modules without executing them."""

import ast
from pathlib import PurePosixPath


def imports(tree):
    return {item.asname or item.name: node.module + "." + item.name
            for node in tree.body if isinstance(node, ast.ImportFrom) and node.module and node.level == 0
            for item in node.names if item.name != "*"}


def symbol(node, names):
    if isinstance(node, ast.Name):
        return names.get(node.id)
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
        parent = names.get(node.value.id)
        return parent + "." + node.attr if parent else None
    return None


def defaults(tree, names):
    base = {name for name, value in names.items() if value == "pydantic_settings.BaseSettings"}
    classes = {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)
               and len(node.bases) == 1 and isinstance(node.bases[0], ast.Name) and node.bases[0].id in base}
    facts = []
    for node in tree.body:
        if (not isinstance(node, ast.Assign) or len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name)
                or not isinstance(node.value, ast.Call) or not isinstance(node.value.func, ast.Name)
                or node.value.args or node.value.keywords or node.value.func.id not in classes):
            continue
        for field in classes[node.value.func.id].body:
            if (isinstance(field, ast.AnnAssign) and isinstance(field.target, ast.Name)
                    and isinstance(field.value, ast.Constant) and valid_prefix(field.value.value)):
                facts.append({"kind": "api.fastapi-default", "symbol": node.targets[0].id + "." + field.target.id,
                              "prefix": field.value.value})
    return facts


def valid_prefix(value):
    return (isinstance(value, str) and value.startswith("/") and not value.startswith("//")
            and not value.endswith("/") and not any(char.isspace() or char in "?#" for char in value))


def join_routes(candidates, evidence):
    indexed = {}
    mounts = []
    local = []
    for fact in candidates:
        if not fact["kind"].startswith("api.fastapi-"):
            continue
        path = evidence[fact["evidenceIds"][0]]["path"]
        if fact["kind"] in {"api.fastapi-symbol", "api.fastapi-default"}:
            module = PurePosixPath(path).with_suffix("")
            parts = module.parts[:-1] if module.name == "__init__" else module.parts
            for index in range(len(parts)):
                name = ".".join(parts[index:]) + "." + fact["symbol"]
                indexed.setdefault((fact["kind"], name), []).append((path, fact))
        elif fact["kind"] == "api.fastapi-mount":
            mounts.append((path, fact))
        elif fact["kind"] == "api.fastapi-local":
            local.append((path, fact))

    parents = {}
    for path, fact in mounts:
        targets = indexed.get(("api.fastapi-symbol", fact["target"]), [])
        defaults = indexed.get(("api.fastapi-default", fact.get("prefixRef")), [])
        if len(targets) != 1 or fact.get("prefixRef") and len(defaults) != 1:
            continue
        target_path, target = targets[0]
        root = PurePosixPath(path).parent.parts[:1]
        if root and PurePosixPath(target_path).parts[:1] != root:
            continue
        prefix = fact["prefix"]
        citations = fact["evidenceIds"]
        if defaults:
            default_path, default = defaults[0]
            if root and PurePosixPath(default_path).parts[:1] != root:
                continue
            prefix += default["prefix"]
            citations = citations + default["evidenceIds"]
        parents.setdefault((target_path, target["symbol"]), []).append((path, fact, prefix, citations))

    routes = []
    for path, fact in local:
        current = (path, fact["routeOwner"])
        visited = set()
        prefix = ""
        citations = set(fact["evidenceIds"])
        while current not in visited and len(visited) < 12 and len(parents.get(current, ())) == 1:
            visited.add(current)
            mount_path, mount, part, refs = parents[current][0]
            prefix = part + prefix
            citations.update(refs)
            current = (mount_path, mount["parent"])
            if mount["root"]:
                declared = {**fact, "kind": "api.operation", "declaredContract": True}
                routes.append(declared)
                if prefix:
                    routes.append({**declared, "path": prefix + fact["path"],
                                   "evidenceIds": sorted(citations),
                                   "implementationEvidenceIds": fact["evidenceIds"]})
                break
    return routes
