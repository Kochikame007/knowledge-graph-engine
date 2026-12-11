"""Static Flask registration proof for the local application topology lane."""

import ast
from collections import Counter
import posixpath
import re


METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"})
MAX_ROUTES = 256
_ROUTE = re.compile(r"/(?:[A-Za-z0-9_~.-]+/)*[A-Za-z0-9_~.-]*")
_CONVERTER = re.compile(r"<(?:(?:string|int|float|uuid):)?[A-Za-z_]\w*>", re.ASCII)
_SEGMENT = re.compile(r"[A-Za-z0-9_~.-]+")


class Unsupported(ValueError):
    """An input falls outside the proved subset."""


def route(value):
    return (isinstance(value, str) and _ROUTE.fullmatch(value) is not None
            and not {".", ".."}.intersection(value.split("/")))


def may_overlap(pattern, endpoint):
    if route(pattern):
        return pattern == endpoint
    parts = pattern[1:].split("/")
    # A literal prefix can separate a rule even when its remainder is unsupported.
    target = endpoint[1:].split("/")
    for part, segment in zip(parts, target):
        if _SEGMENT.fullmatch(part):
            if part != segment:
                return False
        elif not _CONVERTER.fullmatch(part):
            return True
    return len(parts) == len(target) or any(not (_SEGMENT.fullmatch(part) or _CONVERTER.fullmatch(part) or part == "")
                                            for part in parts[len(target):])


def span(path, node):
    return path, node.lineno, node.end_lineno


def literal(node):
    return node.value if isinstance(node, ast.Constant) else None


def name(node):
    return node.id if isinstance(node, ast.Name) else None


def call(node, function):
    return isinstance(node, ast.Call) and name(node.func) == function


def member(node, owner, attribute):
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and name(node.func.value) == owner and node.func.attr == attribute)


def assignment(node):
    if isinstance(node, ast.Assign) and len(node.targets) == 1 and name(node.targets[0]):
        return name(node.targets[0]), node.value
    return None, None


def body(statements):
    if statements and isinstance(literal(getattr(statements[0], "value", None)), str):
        return statements[1:]
    return statements


def plain_function(node, parameters):
    args = node.args
    return (not (args.posonlyargs or args.kwonlyargs or args.defaults or args.vararg or args.kwarg)
            and [arg.arg for arg in args.args] == parameters and not node.decorator_list
            and node.returns is None and all(arg.annotation is None for arg in args.args)
            and not node.type_params)


def _annotation(value, names):
    if value is None or isinstance(value, ast.Constant) and (value.value is None or isinstance(value.value, str)):
        return True
    if isinstance(value, ast.Name):
        return (value.id not in names and value.id in {"bool", "dict", "float", "int", "list", "object", "set", "str", "tuple"}
                or from_flask(names, value.id, "Flask")
                or any(from_import(names, value.id, "typing", item) for item in ("Any", "Optional", "Union")))
    if isinstance(value, ast.BinOp) and isinstance(value.op, ast.BitOr):
        return _annotation(value.left, names) and _annotation(value.right, names)
    if isinstance(value, ast.Subscript) and name(value.value):
        outer = name(value.value)
        if (outer not in names and outer in {"dict", "list", "set", "tuple"}
                or any(from_import(names, outer, "typing", item) for item in ("Optional", "Union"))):
            arguments = value.slice.elts if isinstance(value.slice, ast.Tuple) else (value.slice,)
            return all(_annotation(arg, names) for arg in arguments)
    return False


def _none_default(value):
    return isinstance(value, ast.Constant) and value.value is None


class Modules:
    def __init__(self, texts, inventory, context):
        self.texts, self.inventory, self.context = texts, inventory, context
        self.parsed = {}
        self.modules = {}

    def at(self, module, *, track=True):
        stem = posixpath.join(self.context, *module.split("."))
        options = (stem + ".py", stem + "/__init__.py")
        paths = [path for path in options if path in self.inventory]
        if len(paths) != 1 or paths[0] not in self.texts:
            raise Unsupported("python_module_unavailable_or_ambiguous")
        path, = paths
        if not all(part.isidentifier() for part in module.split(".")):
            raise Unsupported("unsupported_python_module")
        if path not in self.parsed:
            try:
                self.parsed[path] = ast.parse(self.texts[path])
            except (SyntaxError, RecursionError, ValueError):
                raise Unsupported("unsupported_python_source") from None
        if track:
            self.modules[module] = path
        return path, self.parsed[path]

    def package_support(self):
        """Disallow an unanalysed executable ancestor initializer in the launch chain."""
        parents = {".".join(parts[:end]) for module in self.modules for parts in (module.split("."),)
                   for end in range(1, len(parts))}
        shown = []
        for parent in sorted(parents - self.modules.keys()):
            path = posixpath.join(self.context, *parent.split("."), "__init__.py")
            # Namespace packages are outside the supported import environment.
            if path not in self.texts:
                raise Unsupported("unproved_python_package_initializer")
            source, tree = self.at(parent)
            if source != path or any(not isinstance(row, ast.Pass) for row in body(tree.body)):
                raise Unsupported("unproved_python_package_initializer")
            if tree.body:
                shown.append((path, 1, tree.body[-1].end_lineno))
        return tuple(shown)

    def imported(self, path, node, symbol):
        if not isinstance(node, ast.ImportFrom):
            raise Unsupported("local_import_missing")
        matched = [alias.name for alias in node.names if (alias.asname or alias.name) == symbol]
        if len(matched) != 1:
            raise Unsupported("local_import_missing")
        parts = []
        if node.level:
            package = posixpath.relpath(posixpath.dirname(path) or ".", self.context or ".")
            if package in {".", ".."} or package.startswith("../"):
                raise Unsupported("relative_import_outside_context")
            parts = package.split("/")
            if node.level > len(parts):
                raise Unsupported("relative_import_outside_context")
            parts = parts[:len(parts) - node.level + 1]
        module = ".".join([*parts, *([node.module] if node.module else [])])
        if not node.module or not module:
            raise Unsupported("unsupported_local_import")
        return module, matched[0]

    def trusted_flask(self):
        if any(posixpath.join(self.context, p) in self.inventory for p in
               ("flask.py", "flask/__init__.py", "pathlib.py", "pathlib/__init__.py", "typing.py", "typing/__init__.py")):
            raise Unsupported("framework_import_authority_shadowed")


def bindings(module, *, declared=False):
    """Inventory an ordinary module's top-level bindings and limit definition-time evaluation."""
    result = {}
    for row in body(module.body):
        if isinstance(row, (ast.Import, ast.ImportFrom)):
            keys = [alias.asname or alias.name.split(".")[0] for alias in row.names]
        elif isinstance(row, ast.FunctionDef):
            _check_function_binding(row, result, declared=declared)
            keys = [row.name]
        else:
            key, _ = assignment(row)
            if key is None:
                raise Unsupported("unsupported_python_module_statement")
            keys = [key]
        for key in keys:
            if key in result or key == "*" or key.startswith("__"):
                raise Unsupported("ambiguous_python_binding")
            result[key] = row
    return result


def _argument_annotations(function):
    args = function.args
    return (arg.annotation for arg in (*args.posonlyargs, *args.args, *args.kwonlyargs,
                                       *filter(None, (args.vararg, args.kwarg))))


def _check_function_binding(row, names, *, declared):
    args = row.args
    annotation = _declared_annotation if declared else _annotation
    default = (lambda node: isinstance(node, ast.Constant)) if declared else _none_default
    if (row.type_params or not annotation(row.returns, names)
            or any(not default(value) for value in (*args.defaults, *filter(None, args.kw_defaults)))
            or any(not annotation(value, names) for value in _argument_annotations(row))):
        raise Unsupported("unsupported_python_definition")


def from_flask(bindings, symbol, imported):
    return from_import(bindings, symbol, "flask", imported)


def from_import(bindings, symbol, module, imported):
    row = bindings.get(symbol)
    return (isinstance(row, ast.ImportFrom) and row.level == 0 and row.module == module
            and any(alias.name == imported and (alias.asname or alias.name) == symbol for alias in row.names))


def _declared_annotation(value, names):
    if _annotation(value, names):
        return True
    if isinstance(value, ast.Name):
        binding = names.get(value.id)
        return isinstance(binding, ast.ImportFrom) and any(
            (alias.asname or alias.name) == value.id and not alias.name.startswith("_") for alias in binding.names)
    if isinstance(value, ast.BinOp) and isinstance(value.op, ast.BitOr):
        return _declared_annotation(value.left, names) and _declared_annotation(value.right, names)
    return False


def ordinary(bindings, special_calls=(), *, allow_routes=False):
    for row in bindings.values():
        if isinstance(row, ast.FunctionDef) and row.decorator_list and not allow_routes:
            raise Unsupported("unsupported_python_decorator")
        if isinstance(row, ast.Assign) and row not in special_calls and not isinstance(row.value, ast.Constant):
            raise Unsupported("unsupported_python_module_initializer")


def _filesystem_path(node, names, values, directory):
    if isinstance(node, ast.Name) and node.id in values:
        return values[node.id]
    if (isinstance(node, ast.Call) and not node.keywords and len(node.args) == 1
            and name(node.func) == "str" and "str" not in names):
        return _filesystem_path(node.args[0], names, values, directory)
    if isinstance(node, ast.Attribute) and node.attr == "parent":
        path = _filesystem_path(node.value, names, values, directory)
        if not path:
            raise Unsupported("flask_root_outside_context")
        return posixpath.dirname(path)
    if (isinstance(node, ast.Subscript) and isinstance(node.value, ast.Attribute) and node.value.attr == "parents"
            and type(count := literal(node.slice)) is int and 0 <= count < 5):
        path = _filesystem_path(node.value.value, names, values, directory)
        for _ in range(count + 1):
            if not path:
                raise Unsupported("flask_root_outside_context")
            path = posixpath.dirname(path)
        return path
    if isinstance(node, ast.Call) and not node.args and not node.keywords and isinstance(node.func, ast.Attribute):
        if node.func.attr == "resolve":
            return _filesystem_path(node.func.value, names, values, directory)
    if (isinstance(node, ast.Call) and from_import(names, name(node.func), "pathlib", "Path")
            and len(node.args) == 1 and name(node.args[0]) == "__file__" and not node.keywords):
        return posixpath.join(directory, "_source.py")
    if (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div) and isinstance(literal(node.right), str)
            and re.fullmatch(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*", literal(node.right))):
        return posixpath.join(_filesystem_path(node.left, names, values, directory), literal(node.right))
    raise Unsupported("unproved_flask_filesystem_root")


def _is_flask_new(row, names):
    _, value = assignment(row)
    return isinstance(value, ast.Call) and from_flask(names, name(value.func), "Flask")


def _roots(create, names, values, directory):
    variable, value = assignment(create)
    if len(value.args) != 1 or name(value.args[0]) != "__name__":
        raise Unsupported("unproved_flask_factory")
    roots = {"template_folder": posixpath.join(directory, "templates"),
             "static_folder": posixpath.join(directory, "static"), "static_url_path": None}
    seen = set()
    for item in value.keywords:
        if item.arg not in roots or item.arg in seen:
            raise Unsupported("unsupported_flask_options")
        seen.add(item.arg)
        if item.arg == "static_url_path":
            roots[item.arg] = literal(item.value)
            if not route(roots[item.arg]):
                raise Unsupported("unproved_flask_static_url")
        elif isinstance(literal(item.value), str) and re.fullmatch(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*", literal(item.value)):
            roots[item.arg] = posixpath.join(directory, literal(item.value))
        else:
            roots[item.arg] = _filesystem_path(item.value, names, values, directory)
    return variable, roots["template_folder"], roots["static_folder"], (
        roots["static_url_path"] or "/" + posixpath.basename(roots["static_folder"]))


def _bootstrap(row, app, protected):
    if not isinstance(row, (ast.If, ast.Expr, ast.Assign, ast.AnnAssign, ast.FunctionDef, ast.Pass)):
        raise Unsupported("unsupported_factory_bootstrap_statement")
    hooks = {"before_request", "after_request", "teardown_request", "teardown_appcontext", "context_processor"}
    for node in ast.walk(row):
        if isinstance(node, (ast.Return, ast.Raise, ast.Import, ast.ImportFrom, ast.Global, ast.Nonlocal,
                             ast.ClassDef, ast.Lambda, ast.AsyncFunctionDef, ast.ExceptHandler, ast.Match)):
            raise Unsupported("unproved_factory_bootstrap_flow")
        if isinstance(node, ast.FunctionDef) and node.name in protected:
            raise Unsupported("shadowed_factory_authority")
        if isinstance(node, ast.FunctionDef) and any(not isinstance(dec, ast.Attribute) or name(dec.value) != app
                                                    or dec.attr not in hooks for dec in node.decorator_list):
            raise Unsupported("unsupported_factory_hook")
        if isinstance(node, ast.Name) and (node.id in {"eval", "exec", "setattr", "delattr", "globals", "locals", "__import__"}
                or node.id in protected and not isinstance(node.ctx, ast.Load)):
            raise Unsupported("shadowed_factory_authority")
        if isinstance(node, ast.Attribute) and isinstance(node.ctx, (ast.Store, ast.Del)):
            raise Unsupported("unproved_factory_bootstrap_assignment")
    # Allow reads of the app config and ordinary Flask hooks without treating
    # opaque hook execution as evidence for this static registration.
    permitted = set()
    for node in ast.walk(row):
        if (isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Load)
                and isinstance(node.value, ast.Attribute) and node.value.attr == "config"
                and name(node.value.value) == app and isinstance(literal(node.slice), str)):
            permitted.add(node.value.value)
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get"
                and isinstance(node.func.value, ast.Attribute) and node.func.value.attr == "config"
                and name(node.func.value.value) == app and 1 <= len(node.args) <= 2
                and isinstance(literal(node.args[0]), str) and not node.keywords):
            permitted.add(node.func.value.value)
        if isinstance(node, ast.Attribute) and name(node.value) == app and node.attr in hooks:
            if isinstance(row, ast.FunctionDef) and node in row.decorator_list:
                permitted.add(node.value)
    if app and any(isinstance(node, ast.Name) and node.id == app and node not in permitted for node in ast.walk(row)):
        raise Unsupported("unproved_factory_application_effect")


def _local_bindings(function):
    result = set()
    for node in ast.walk(function):
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            result.add(node.id)
        elif isinstance(node, ast.alias):
            result.add(node.asname or node.name.split(".")[0])
        elif isinstance(node, ast.FunctionDef) and node is not function:
            result.add(node.name)
    return result


def _lexical(rows):
    """Walk one executing lexical region, excluding nested callable bodies."""
    stack = list(reversed(rows))
    while stack:
        node = stack.pop()
        yield node
        children = list(ast.iter_child_nodes(node))
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            dormant = node.body if isinstance(node.body, list) else (node.body,)
            children = [child for child in children if child not in dormant]
        stack.extend(reversed(children))


def _bound_names(nodes):
    for node in nodes:
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            yield node.id
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.ExceptHandler, ast.MatchAs, ast.MatchStar)):
            yield node.name
        elif isinstance(node, ast.MatchMapping):
            yield node.rest
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            yield from node.names
        elif isinstance(node, ast.alias):
            yield node.asname or node.name.split(".")[0]


def entry(modules, module, variable, *, declared=False):
    path, tree = modules.at(module)
    names = bindings(tree, declared=declared)
    row = names.get(variable)
    _, value = assignment(row)
    if not isinstance(value, ast.Call) or not name(value.func) or value.args or value.keywords:
        raise Unsupported("unsupported_wsgi_assignment")
    source = names.get(name(value.func))
    if not source or source.lineno >= row.lineno:
        raise Unsupported("unbound_wsgi_factory")
    if isinstance(source, ast.FunctionDef):
        return module, source.name, (span(path, row),)
    ordinary(names, (row,))
    target, function = modules.imported(path, source, name(value.func))
    return target, function, (span(path, source), span(path, row))


def _literal_registration(row, owner, registered):
    if not isinstance(row, ast.Expr) or not member(row.value, owner, "register_blueprint"):
        raise Unsupported("unsupported_blueprint_registrar")
    args = row.value.args
    if len(args) != 1 or row.value.keywords or not name(args[0]) or name(args[0]) in registered:
        raise Unsupported("prefixed_or_ambiguous_blueprint")
    return name(args[0])


def _factory_parameter(node):
    if not isinstance(node, ast.FunctionDef) or node.decorator_list or node.type_params:
        raise Unsupported("unsupported_flask_factory")
    args = node.args
    parameters = (*args.posonlyargs, *args.args, *args.kwonlyargs)
    if args.vararg or args.kwarg or len(parameters) > 1:
        raise Unsupported("unsupported_flask_factory")
    if not parameters:
        return None
    defaults = (*args.defaults, *args.kw_defaults)
    if len(defaults) != 1 or not _none_default(defaults[0]):
        raise Unsupported("unsupported_flask_factory")
    return parameters[0].arg


def _default_branch(test, parameter):
    if name(test) == parameter:
        return False
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not) and name(test.operand) == parameter:
        return True
    if (isinstance(test, ast.Compare) and len(test.ops) == 1 and len(test.comparators) == 1
            and name(test.left) == parameter and _none_default(test.comparators[0])):
        if isinstance(test.ops[0], ast.Is):
            return True
        if isinstance(test.ops[0], ast.IsNot):
            return False
    return None


def _factory_body(statements, parameter):
    for row in statements:
        branch = _default_branch(row.test, parameter) if parameter and isinstance(row, ast.If) else None
        if branch is None:
            yield row
        else:
            yield from _factory_body(row.body if branch else row.orelse, parameter)


def _literal_config_key(key):
    return (isinstance(key, str) and re.fullmatch(r"[A-Z][A-Z0-9_]*", key)
            and key not in {"SERVER_NAME", "APPLICATION_ROOT", "TRUSTED_HOSTS", "HOST_MATCHING", "SUBDOMAIN_MATCHING"}
            and not key.startswith(("JINJA_", "STATIC_", "TEMPLATE_")))


def _config_write(row, app):
    if isinstance(row, ast.Assign) and len(row.targets) == 1:
        target = row.targets[0]
        if (isinstance(target, ast.Subscript) and isinstance(target.value, ast.Attribute)
                and target.value.attr == "config" and name(target.value.value) == app
                and _literal_config_key(literal(target.slice))):
            return (row.value,)
        return None
    if not isinstance(row, ast.Expr) or not isinstance(row.value, ast.Call):
        return None
    value = row.value
    if (not isinstance(value.func, ast.Attribute) or value.func.attr not in {"from_mapping", "update"}
            or not isinstance(value.func.value, ast.Attribute) or value.func.value.attr != "config"
            or name(value.func.value.value) != app or len(value.args) > 1):
        return None
    if value.args and not isinstance(value.args[0], ast.Dict):
        return None
    if not all(_literal_config_key(item.arg) for item in value.keywords) or (
            value.args and not all(_literal_config_key(literal(key)) for key in value.args[0].keys)):
        return None
    return (*(value.args[0].values if value.args else ()), *(item.value for item in value.keywords))


def _error_handler_loop(row, app, names, protected):
    if not isinstance(row, ast.For) or row.orelse or len(row.body) != 1 or not isinstance(row.body[0], ast.Expr):
        return False
    call_ = row.body[0].value
    if (not member(call_, app, "register_error_handler") or call_.keywords or len(call_.args) != 2
            or not isinstance(row.iter, (ast.List, ast.Tuple)) or not row.iter.elts):
        return False
    handlers = (ast.FunctionDef, ast.ImportFrom)
    if isinstance(row.target, ast.Name) and row.target.id not in protected | {app}:
        return (name(call_.args[0]) == row.target.id and isinstance(names.get(name(call_.args[1])), handlers)
                and all(type(literal(item)) is int and 400 <= literal(item) <= 599 for item in row.iter.elts))
    if not isinstance(row.target, (ast.Tuple, ast.List)) or len(row.target.elts) != 2:
        return False
    keys = [name(item) for item in row.target.elts]
    if any(not key or key in protected | {app} for key in keys) or len(set(keys)) != 2 or keys != [name(arg) for arg in call_.args]:
        return False
    return all(isinstance(item, (ast.List, ast.Tuple)) and len(item.elts) == 2
               and type(literal(item.elts[0])) is int and 400 <= literal(item.elts[0]) <= 599
               and isinstance(names.get(name(item.elts[1])), handlers) for item in row.iter.elts)


def _tracked_module(modules, module):
    path = posixpath.join(modules.context, *module.split("."))
    return any(path + suffix in modules.inventory for suffix in (".py", "/__init__.py"))


_ROUTE_AUTHORITY = {"add_url_rule", "register_blueprint", "route", "url_map", "jinja_env", "static_folder",
                    "template_folder", "wsgi_app"}


def _app_config_reads(nodes, app):
    permitted = set()
    for node in nodes:
        if (isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load)
                and node.attr == "static_folder" and name(node.value) == app):
            permitted.add(node.value)
        if (isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Load)
                and isinstance(node.value, ast.Attribute) and node.value.attr == "config"
                and name(node.value.value) == app and isinstance(literal(node.slice), str)):
            permitted.add(node.value.value)
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get"
                and isinstance(node.func.value, ast.Attribute) and node.func.value.attr == "config"
                and name(node.func.value.value) == app and 1 <= len(node.args) <= 2
                and isinstance(literal(node.args[0]), str) and not node.keywords):
            permitted.add(node.func.value.value)
    return permitted


def _alias_assignments(nodes):
    adjacent = {}
    for node in nodes:
        target, value = assignment(node)
        if target and name(value):
            adjacent.setdefault(value.id, []).append(target)
    return adjacent


def _alias_names(adjacent, roots):
    found, remaining = set(roots), list(roots)
    while remaining:
        for target in adjacent.get(remaining.pop(), ()):
            if target not in found:
                found.add(target)
                remaining.append(target)
    return found


class _DeclarationEffects:
    """Inspect pinned, lexically referenced effects for explicit authority conflicts."""

    def __init__(self, modules, authority, routes):
        self.modules, self.authority, self.routes = modules, authority, routes
        self.visited, self.witnesses = set(), {}
        self.remaining_nodes = 32_000

    def inspect(self, path, rows, *, app=None, protected=(), environment=(), factory=False, module_body=False,
                app_uses=()):
        rows = tuple(rows)
        key = path, rows, app, frozenset(protected), factory, module_body
        if not rows or key in self.visited:
            return
        if len(self.visited) >= 64:
            raise Unsupported("declaration_effect_budget")
        self.visited.add(key)
        nodes = tuple(_lexical(rows))
        self.remaining_nodes -= len(nodes)
        if self.remaining_nodes < 0:
            raise Unsupported("declaration_effect_budget")
        if factory and any(isinstance(node, (ast.Return, ast.Yield, ast.YieldFrom, ast.Raise)) for node in nodes):
            raise Unsupported("competing_factory_control_flow")
        if (module_body or factory) and set(_bound_names(nodes)).intersection(protected):
            raise Unsupported("shadowed_factory_authority")
        if any(isinstance(node, (ast.Global, ast.Nonlocal)) and set(node.names).intersection(self.authority.get(path, ()))
               for node in nodes):
            raise Unsupported("shadowed_factory_authority")
        allowed = _app_config_reads(nodes, app) if app else set()
        allowed.update(app_uses)
        if app and any(isinstance(node, ast.Name) and node.id == app and node not in allowed for node in nodes):
            raise Unsupported("unproved_factory_application_effect")
        for row in rows:
            if isinstance(row, (ast.FunctionDef, ast.AsyncFunctionDef)):
                first = min([row.lineno, *(node.lineno for node in row.decorator_list)])
                self.witnesses[path, first, max(row.lineno, row.body[0].lineno - 1)] = None
            else:
                self.witnesses[span(path, row)] = None
        imports, definitions = {}, {}
        for node in (*environment, *nodes):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                for alias in node.names:
                    key = alias.asname or alias.name.split(".")[0]
                    imports.setdefault(key, {})[node] = alias
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                definitions.setdefault(node.name, set()).add(node)
        loads = {node.id for node in nodes if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)}
        aliases_by_name = _alias_assignments(nodes)
        flask_proxies = _alias_names(aliases_by_name, {symbol for symbol, candidates in imports.items()
                                            if any(from_flask({symbol: binding}, symbol, "current_app") for binding in candidates)})
        flask_modules = _alias_names(aliases_by_name, {symbol for symbol, candidates in imports.items()
                                            if any(isinstance(binding, ast.Import) and alias.name == "flask"
                                                   for binding, alias in candidates.items())})

        def proxy(node):
            return name(node) in flask_proxies or (isinstance(node, ast.Attribute)
                    and node.attr == "current_app" and name(node.value) in flask_modules)

        config_roots = set()
        for node in nodes:
            target, value = assignment(node)
            if target and isinstance(value, ast.Attribute) and value.attr == "config" and proxy(value.value):
                config_roots.add(target)
        config_aliases = _alias_names(aliases_by_name, config_roots)

        def configuration(node):
            return name(node) in config_aliases or isinstance(node, ast.Attribute) and node.attr == "config" and proxy(node.value)

        for node in nodes:
            if (isinstance(node, ast.Attribute) and node.attr in _ROUTE_AUTHORITY and isinstance(node.ctx, (ast.Store, ast.Del))
                    and proxy(node.value)):
                raise Unsupported("local_application_authority_effect")
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.value not in app_uses and self.competing_registration(node, proxy(node.func.value)):
                    raise Unsupported("local_application_authority_effect")
                if configuration(node.func.value) and node.func.attr in {"update", "from_object", "from_mapping", "from_envvar"}:
                    keys = [keyword.arg for keyword in node.keywords]
                    if node.args or not keys or any(not _literal_config_key(key) for key in keys):
                        raise Unsupported("local_application_configuration_effect")
            if isinstance(node, ast.Subscript) and isinstance(node.ctx, (ast.Store, ast.Del)) and (
                    configuration(node.value) and not _literal_config_key(literal(node.slice))):
                raise Unsupported("local_application_configuration_effect")
            if (isinstance(node, ast.Subscript) and isinstance(node.ctx, (ast.Store, ast.Del))
                    and isinstance(node.value, ast.Call) and name(node.value.func) in {"globals", "locals"}
                    and (not isinstance(literal(node.slice), str) or
                         literal(node.slice) in set(protected) | self.authority.get(path, set()))):
                raise Unsupported("shadowed_factory_authority")
        region = set(nodes)
        for symbol, candidates in imports.items():
            aliases = _alias_names(aliases_by_name, {symbol})
            for binding, alias in candidates.items():
                if binding not in region and not aliases.intersection(loads):
                    continue
                if alias.name == "*":
                    raise Unsupported("ambiguous_declaration_effect_import")
                module, exported = self.import_target(path, binding, alias, symbol)
                selected = {exported} if exported and aliases.intersection(loads) else set()
                if exported is None:
                    selected.update(node.attr for node in nodes if isinstance(node, ast.Attribute) and name(node.value) in aliases)
                self.inspect_import(module, selected)
                authority = self.authority_for(module)
                if any(isinstance(node, ast.Attribute) and isinstance(node.ctx, (ast.Store, ast.Del))
                       and name(node.value) in aliases and (node.attr in authority or exported in authority) for node in nodes):
                    raise Unsupported("shadowed_factory_authority")
                if any(isinstance(node, ast.Call) and name(node.func) in {"setattr", "delattr"} and len(node.args) >= 2
                       and name(node.args[0]) in aliases and (literal(node.args[1]) in authority or exported in authority)
                       for node in nodes):
                    raise Unsupported("shadowed_factory_authority")
        for symbol in sorted(loads.intersection(definitions)):
            for definition in sorted(definitions[symbol], key=lambda node: (node.lineno, node.col_offset)):
                self.inspect(path, definition.body, app=app, protected=protected, environment=(*environment, *rows))

    def authority_for(self, module):
        path = self.modules.modules.get(module)
        return self.authority.get(path, ())

    def competing_registration(self, call_, proxy):
        attr = call_.func.attr
        if attr == "register_blueprint":
            return True
        pattern = literal(call_.args[0]) if call_.args else None
        literal_rule = isinstance(pattern, str) and pattern.startswith("/")
        if attr not in {"route", "add_url_rule"} and not (proxy and attr.upper() in METHODS):
            return False
        if attr == "route" and not proxy and not literal_rule:
            return False
        if not literal_rule:
            return True
        methods = {attr.upper()} if attr.upper() in METHODS else METHODS
        for keyword in call_.keywords:
            if keyword.arg == "methods" and isinstance(keyword.value, (ast.List, ast.Tuple)):
                explicit = {literal(item) for item in keyword.value.elts}
                if explicit and explicit <= METHODS:
                    methods = explicit
        return any(method in methods and route(target) and may_overlap(pattern, target)
                   for method, target, *_ in self.routes)

    def import_target(self, path, binding, alias, symbol):
        if isinstance(binding, ast.Import):
            return alias.name, None
        if binding.module is not None:
            return self.modules.imported(path, binding, symbol)
        relative = ast.ImportFrom(module=alias.name, names=[alias], level=binding.level)
        module, _ = self.modules.imported(path, relative, symbol)
        return module, None

    def inspect_import(self, module, selected):
        # Local import initializers and the referenced definitions are inspectable.
        # External modules remain opaque and are never loaded or executed.
        parts = module.split(".")
        for end in range(1, len(parts) + 1):
            candidate = ".".join(parts[:end])
            if not _tracked_module(self.modules, candidate):
                continue
            path, tree = self.modules.at(candidate, track=False)
            if path not in self.authority:
                self.inspect(path, tree.body, module_body=True)
            if candidate == module:
                for definition in tree.body:
                    if isinstance(definition, (ast.FunctionDef, ast.AsyncFunctionDef)) and definition.name in selected:
                        self.inspect(path, definition.body, environment=tree.body)
                for symbol in sorted(selected):
                    child = f"{candidate}.{symbol}"
                    if _tracked_module(self.modules, child):
                        self.inspect_import(child, ())


def _opaque_extension(modules, path, binding, symbol):
    if isinstance(binding, ast.ImportFrom):
        module, exported = modules.imported(path, binding, symbol)
    elif isinstance(binding, ast.Import):
        aliases = [alias.name for alias in binding.names if (alias.asname or alias.name) == symbol]
        if len(aliases) != 1:
            raise Unsupported("unproved_extension_binding")
        module, exported = aliases[0], None
    else:
        raise Unsupported("unproved_extension_binding")
    root = module.split(".")[0]
    if not _tracked_module(modules, module):
        if getattr(binding, "level", 0) or _tracked_module(modules, root):
            raise Unsupported("unresolved_local_extension")
        return (span(path, binding),)
    if exported is None:
        raise Unsupported("unproved_local_extension")
    owner, tree = modules.at(module)
    names = bindings(tree, declared=True)
    declaration = names.get(exported)
    _, initializer = assignment(declaration)
    factory = name(initializer.func) if isinstance(initializer, ast.Call) else None
    authority = names.get(factory)
    if not isinstance(authority, ast.ImportFrom) or authority.level or not authority.module:
        raise Unsupported("unproved_local_extension")
    if _tracked_module(modules, authority.module.split(".")[0]):
        raise Unsupported("unproved_local_extension")
    for definition in names.values():
        if isinstance(definition, ast.FunctionDef) and definition.decorator_list:
            raise Unsupported("unproved_local_extension")
        if isinstance(definition, ast.Assign):
            _, value = assignment(definition)
            if not isinstance(value, ast.Constant):
                callee = names.get(name(value.func)) if isinstance(value, ast.Call) else None
                if (not isinstance(callee, ast.ImportFrom) or callee.level or not callee.module
                        or _tracked_module(modules, callee.module.split(".")[0])):
                    raise Unsupported("unproved_local_extension")
                try:
                    for argument in (*value.args, *(item.value for item in value.keywords)):
                        ast.literal_eval(argument)
                except (ValueError, TypeError, RecursionError):
                    raise Unsupported("unproved_local_extension") from None
        if any(isinstance(node, ast.Attribute) and node.attr in {"route", "add_url_rule", "register_blueprint", "url_map",
                                                                  "jinja_env", "static_folder", "template_folder"}
               for node in ast.walk(definition)):
            raise Unsupported("local_application_authority_effect")
    return span(path, binding), span(owner, authority), span(owner, declaration)


class _ExtensionUses:
    def __init__(self, factory):
        self.references, self.receivers = {}, {}
        self.expected, self.observed = set(), set()
        self.other_bindings, self.auth_receivers = set(), set()
        self.factory_body = set(body(factory.body))
        self.auth_operations = {}
        for row in self.factory_body:
            operation = _auth_operation(row)
            if operation:
                owner, kind = operation
                self.auth_operations[owner] = (row, kind)
        for node in ast.walk(factory):
            if isinstance(node, ast.Name):
                self.references.setdefault(node.id, []).append(node)
            elif isinstance(node, ast.alias):
                self.other_bindings.add(node.asname or node.name.split(".")[0])
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.ExceptHandler, ast.MatchAs, ast.MatchStar)):
                self.other_bindings.add(node.name)
            elif isinstance(node, ast.arg):
                self.other_bindings.add(node.arg)
            elif isinstance(node, ast.MatchMapping):
                self.other_bindings.add(node.rest)
            elif isinstance(node, (ast.Global, ast.Nonlocal)):
                self.other_bindings.update(node.names)
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Attribute):
                self.receivers[node.value.func.value] = node.value

    def bind(self, target):
        uses = [ref for ref in self.references[target.id] if ref is not target]
        if target.id in self.other_bindings or any(
                ref not in self.receivers or (ref.lineno, ref.col_offset) <= (target.lineno, target.col_offset) for ref in uses):
            raise Unsupported("unproved_extension_receiver_binding")
        self.expected.update(self.receivers[ref] for ref in uses)

    def bind_authentication(self, row, target):
        refs = [ref for ref in self.references[target.id] if ref is not target]
        operations = [self.auth_operations.get(ref) for ref in refs]
        if not any(operation and operation[1] == "opaque_application_initializer" for operation in operations):
            return False
        if (row not in self.factory_body or target.id in self.other_bindings or any(
                operation is None or (ref.lineno, ref.col_offset) <= (target.lineno, target.col_offset)
                for ref, operation in zip(refs, operations))):
            raise Unsupported("unproved_extension_authentication_binding")
        if sum(kind == "opaque_application_initializer" for _, kind in operations) != 1:
            raise Unsupported("ambiguous_extension_authentication_initializer")
        settings = [statement.targets[0].attr for statement, kind in operations if kind == "opaque_extension_auth_setting"]
        if len(settings) != len(set(settings)) or sum(kind == "opaque_extension_auth_callback" for _, kind in operations) > 1:
            raise Unsupported("ambiguous_extension_authentication_operation")
        self.auth_receivers.add(target.id)
        self.expected.update(statement for statement, _ in operations)
        return True

    def verify(self):
        if self.expected != self.observed:
            raise Unsupported("unproved_extension_receiver_binding")


def _auth_operation(row):
    if (isinstance(row, ast.Expr) and isinstance(row.value, ast.Call) and isinstance(row.value.func, ast.Attribute)
            and row.value.func.attr == "init_app" and isinstance(row.value.func.value, ast.Name)):
        return row.value.func.value, "opaque_application_initializer"
    if isinstance(row, ast.Assign) and len(row.targets) == 1:
        target = row.targets[0]
        if (isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name)
                and target.attr in {"login_view", "login_message"} and isinstance(row.value, ast.Constant)
                and (isinstance(row.value.value, str) or row.value.value is None)):
            return target.value, "opaque_extension_auth_setting"
    if isinstance(row, ast.FunctionDef) and len(row.decorator_list) == 1:
        decorator = row.decorator_list[0]
        if isinstance(decorator, ast.Attribute) and decorator.attr == "user_loader" and isinstance(decorator.value, ast.Name):
            return decorator.value, "opaque_extension_auth_callback"
    return None


def _auth_constructor(row, path, modules, names, protected, uses):
    target, value = assignment(row)
    if (not target or target in protected or target.startswith("__") or not isinstance(value, ast.Call)
            or value.args or value.keywords):
        return None
    binding = names.get(name(value.func))
    if (not isinstance(binding, ast.ImportFrom) or binding.level or not binding.module
            or _tracked_module(modules, binding.module) or _tracked_module(modules, binding.module.split(".")[0])):
        return None
    if uses.bind_authentication(row, row.targets[0]):
        return "opaque_application_constructor", (span(path, binding), span(path, row))
    return None


def _auth_use(row, path, app, names, protected, uses):
    operation = _auth_operation(row)
    if not operation or operation[0].id not in uses.auth_receivers:
        return None
    kind = operation[1]
    if row not in uses.expected:
        raise Unsupported("unproved_extension_authentication_binding")
    if kind == "opaque_application_initializer":
        call_ = row.value
        given = [name(arg) for arg in call_.args] + [name(item.value) for item in call_.keywords if item.arg == "app"]
        if not app or given != [app] or len(call_.args) + len(call_.keywords) != 1:
            raise Unsupported("unproved_extension_factory_app")
    if kind == "opaque_extension_auth_callback":
        args = row.args
        positional = (*args.posonlyargs, *args.args)
        if (row.name in protected | {app} or row.type_params or len(positional) != 1 or args.defaults or args.kwonlyargs
                or positional[0].arg in protected | {app} | uses.auth_receivers
                or args.vararg or args.kwarg or not _declared_annotation(positional[0].annotation, names)
                or not _declared_annotation(row.returns, names)):
            raise Unsupported("unsupported_extension_authentication_callback")
        for node in ast.walk(row):
            if (isinstance(node, ast.Name) and node.id in {app, "eval", "exec", "setattr", "delattr", "globals", "locals"}
                    or isinstance(node, (ast.Global, ast.Nonlocal)) and set(node.names) & (protected | {app})
                    or isinstance(node, ast.Attribute) and node.attr in {"route", "add_url_rule", "register_blueprint", "url_map",
                                                                         "jinja_env", "template_folder", "static_folder"}):
                raise Unsupported("local_application_authority_effect")
    uses.observed.add(row)
    spans = (span(path, row),)
    if isinstance(row, ast.FunctionDef):
        spans = (span(path, row.decorator_list[0]), *spans)
    return kind, spans


def _assigned_escape(row, app, path, modules, names, protected, uses, receivers):
    target, value = assignment(row)
    if (not target or target in protected | {app} or target.startswith("__") or not isinstance(value, ast.Call)
            or not (symbol := name(value.func))):
        return None
    binding = names.get(symbol)
    if (not isinstance(binding, ast.ImportFrom) or binding.level or not binding.module
            or _tracked_module(modules, binding.module.split(".")[0])):
        return None
    exact = [argument for argument in value.args if name(argument) == app]
    exact.extend(item.value for item in value.keywords if item.arg == "app" and name(item.value) == app)
    if len(exact) != 1 or any(item.arg is None for item in value.keywords):
        return None
    for argument in (*value.args, *(item.value for item in value.keywords)):
        if argument is exact[0]:
            continue
        if isinstance(argument, ast.Starred):
            return None
        _bootstrap(ast.Expr(value=argument), app, protected | {app})
    uses.bind(row.targets[0])
    receivers.add(target)
    return [("opaque_application_initializer", (span(path, binding), span(path, row)))]


def _declared_bootstrap(row, app, path, modules, names, protected, uses, receivers, effects):
    if assigned := _assigned_escape(row, app, path, modules, names, protected, uses, receivers):
        return assigned
    config = _config_write(row, app)
    if config is not None:
        for value in config:
            _bootstrap(ast.Expr(value=value), app, protected | {app})
        return [("literal_flask_configuration", (span(path, row),))]
    if _error_handler_loop(row, app, names, protected):
        return [("fixed_error_handler_registration", (span(path, row),))]
    if isinstance(row, ast.Expr) and isinstance(row.value, ast.Call):
        value = row.value
        if isinstance(value.func, ast.Attribute) and name(value.func.value) in receivers:
            method = value.func.attr
            if (method.startswith("_") or method in {"add_url_rule", "route", "register_blueprint", "register_error_handler",
                                                      "wsgi_app", "url_map", "jinja_env", "template_folder", "static_folder"}
                    or method.upper() in METHODS or any(keyword.arg is None for keyword in value.keywords)):
                raise Unsupported("local_application_authority_effect")
            for argument in (*value.args, *(item.value for item in value.keywords)):
                if isinstance(argument, ast.Starred):
                    raise Unsupported("unproved_extension_receiver_arguments")
                _bootstrap(ast.Expr(value=argument), app, protected | {app} | receivers)
            uses.observed.add(value)
            return [("opaque_extension_receiver_call", (span(path, value),))]
        if [name(arg) for arg in value.args] == [app] and not value.keywords:
            if isinstance(value.func, ast.Attribute) and value.func.attr == "init_app" and name(value.func.value):
                extension = name(value.func.value)
                evidence = _opaque_extension(modules, path, names.get(extension), extension)
                return [("opaque_application_initializer", (*evidence, span(path, value)))]
            symbol = name(value.func)
            binding = names.get(symbol)
            if isinstance(binding, ast.ImportFrom) and not binding.level and binding.module:
                matches = [item.name for item in binding.names if (item.asname or item.name) == symbol]
                if matches in (["init_app"], ["initialize_app"]) and not _tracked_module(modules, binding.module.split(".")[0]):
                    return [("opaque_application_initializer", (span(path, binding), span(path, value)))]
    if isinstance(row, ast.If):
        out, branch_effects = [], []
        for branch in (row.body, row.orelse):
            branch_receivers = receivers.copy()
            for statement in branch:
                recognized = _declared_bootstrap(statement, app, path, modules, names, protected, uses, branch_receivers,
                                                 branch_effects)
                if recognized is None:
                    branch_effects.append(statement)
                else:
                    out.extend(recognized)
        if out:
            effects.extend((row.test, *branch_effects))
            return [(kind, (span(path, row.test), *proof)) for kind, proof in out]
    return None


def application(modules, module, function, entry_module, entry_variable, *, declared=False):
    modules.trusted_flask()
    path, tree = modules.at(module)
    rows = bindings(tree, declared=declared)
    entry_row = rows.get(entry_variable) if module == entry_module else None
    factory = rows.get(function)
    parameter = _factory_parameter(factory)
    directory = posixpath.dirname(path)
    values, path_rows, names = {}, [], {}
    for key, row in rows.items():
        if isinstance(row, ast.Assign) and row is not entry_row and not isinstance(row.value, ast.Constant):
            values[key] = _filesystem_path(row.value, names, values, directory)
            path_rows.append(row)
        names[key] = row
    ordinary(rows, (entry_row, *path_rows))
    statements = list(_factory_body(body(factory.body), parameter))
    if not statements or not isinstance(statements[-1], ast.Return):
        raise Unsupported("unproved_flask_factory_return")
    variable, invoke, create, roots, authority_import = None, None, None, None, None
    locals_seen, escapes, effects, imports = set(), [], [], []
    factory_handlers, factory_uses = [], set()
    local_names = set(_bound_names(_lexical(factory.body))) if declared else _local_bindings(factory)
    uses = _ExtensionUses(factory) if declared else None
    receivers = set()
    if (local_names.intersection({"__name__", "__file__"}) or parameter and (
            parameter in local_names or parameter in {"__name__", "__file__"})):
        raise Unsupported("shadowed_factory_authority")
    if parameter:
        local_names.add(parameter)
    names = {key: row for key, row in names.items() if key not in local_names}
    values = {key: value for key, value in values.items() if key not in local_names}
    for row in statements[:-1]:
        if isinstance(row, ast.ImportFrom) or declared and isinstance(row, ast.Import):
            for alias in row.names:
                symbol = alias.asname or alias.name.split(".")[0]
                if symbol in locals_seen or symbol == "*" or symbol.startswith("__") or symbol == variable:
                    raise Unsupported("ambiguous_factory_import")
                locals_seen.add(symbol)
                names[symbol] = row
            imports.append(row)
            continue
        if _is_flask_new(row, names) and create is None:
            variable, *roots = _roots(row, names, values, directory)
            if variable in locals_seen:
                raise Unsupported("shadowed_flask_receiver")
            create, authority_import = row, names[name(row.value.func)]
            continue
        if declared and variable and isinstance(row, ast.FunctionDef) and len(row.decorator_list) == 1:
            decorator = row.decorator_list[0]
            if _route_candidate(decorator, variable):
                _check_function_binding(row, names, declared=True)
                if _hook(decorator, variable):
                    receiver = decorator.func.value if isinstance(decorator, ast.Call) else decorator.value
                else:
                    pattern, methods = _route_decorator(decorator, variable)
                    factory_handlers.extend((method, pattern, row, decorator, names.copy()) for method in methods)
                    receiver = decorator.func.value
                factory_uses.add(receiver)
                effects.append(row)
                continue
        if declared:
            protected = set(rows) | locals_seen | {variable, parameter}
            authentication = (_auth_constructor(row, path, modules, names, protected, uses)
                              or _auth_use(row, path, variable, names, protected, uses))
            if authentication:
                escapes.append(authentication)
                continue
        if declared and variable:
            admitted = _declared_bootstrap(row, variable, path, modules, names, set(rows) | locals_seen, uses, receivers, effects)
            if admitted is not None:
                escapes.extend(admitted)
                continue
        if (variable and isinstance(row, ast.Expr) and isinstance(row.value, ast.Call) and name(row.value.func)
                and [name(arg) for arg in row.value.args] == [variable] and not row.value.keywords):
            if invoke is not None or name(row.value.func) == variable:
                raise Unsupported("ambiguous_flask_registrar")
            invoke = row
            registrar_binding = names.get(name(row.value.func))
            continue
        key, value = assignment(row)
        if key and key not in locals_seen and key != variable:
            try:
                values[key] = _filesystem_path(value, names, values, directory)
            except Unsupported:
                pass
            else:
                path_rows.append(row)
                locals_seen.add(key)
                names.pop(key, None)
                continue
        if declared:
            effects.append(row)
        else:
            _bootstrap(row, variable, set(rows) | locals_seen | {variable})
    if uses:
        uses.verify()
    if not create or not invoke or name(statements[-1].value) != variable:
        raise Unsupported("unproved_flask_factory")
    registrar_name = name(invoke.value.func)
    authority = (span(path, authority_import), span(path, factory), *(span(path, row) for row in path_rows))
    registrar_path = path
    if isinstance(registrar_binding, ast.FunctionDef):
        registrar = registrar_binding
        registrar_bindings = rows
    else:
        registrar_module, remote_name = modules.imported(path, registrar_binding, registrar_name)
        registrar_path, registrar_tree = modules.at(registrar_module)
        registrar_bindings = bindings(registrar_tree, declared=declared)
        ordinary(registrar_bindings)
        registrar = registrar_bindings.get(remote_name)
        authority += (span(path, registrar_binding),)
    if (not isinstance(registrar, ast.FunctionDef) or len(registrar.args.args) != 1
            or not plain_function(registrar, [registrar.args.args[0].arg])):
        raise Unsupported("unsupported_blueprint_registrar")
    parameter = registrar.args.args[0].arg
    blueprints = {}
    local_imports = {}
    for row in body(registrar.body):
        if isinstance(row, ast.ImportFrom):
            for alias in row.names:
                symbol = alias.asname or alias.name
                if symbol in local_imports or symbol in blueprints or symbol == parameter or symbol == "*" or symbol.startswith("__"):
                    raise Unsupported("ambiguous_registrar_import")
                local_imports[symbol] = row
            continue
        symbol = _literal_registration(row, parameter, blueprints)
        if symbol == parameter:
            raise Unsupported("ambiguous_blueprint_binding")
        binding = local_imports.get(symbol, registrar_bindings.get(symbol))
        target, original = modules.imported(registrar_path, binding, symbol)
        if (target, original) in blueprints.values():
            raise Unsupported("duplicate_blueprint_registration")
        blueprints[symbol] = target, original
    if not blueprints:
        raise Unsupported("no_explicit_blueprint_registration")
    routes, blueprint_names, blueprint_slices = [], set(), []
    for method, pattern, handler, decorator, names_at_definition in factory_handlers:
        _check_route_handler(pattern, handler, declared=True)
        proof = (*authority, span(path, decorator), (path, handler.lineno, handler.lineno))
        template = page_template(path, names_at_definition, handler, declared=True) if method == "GET" else None
        routes.append((method, pattern, path, handler.name, proof, template))
    scoped_names = {path: {factory.name, entry_variable}, registrar_path: {registrar.name}}
    scoped_names[path].update((factory.name, entry_variable))
    for symbol, (target, original) in blueprints.items():
        binding = local_imports.get(symbol, registrar_bindings.get(symbol))
        context = (*authority, span(registrar_path, registrar), span(registrar_path, binding))
        blueprint, discovered, module_slice = blueprint_routes(modules, target, original, context, declared=declared)
        if blueprint in blueprint_names:
            raise Unsupported("duplicate_blueprint_name")
        blueprint_names.add(blueprint)
        routes.extend(discovered)
        scoped_names.setdefault(modules.modules[target], set()).update(module_slice[0] if declared else
                                                                     {original, *(row[3] for row in discovered)})
        if declared:
            blueprint_slices.append((modules.modules[target], original, *module_slice))
        if len(routes) > MAX_ROUTES:
            raise Unsupported("application_route_budget")
    if declared:
        scoped_names[path].update(node.id for node in _lexical((*path_rows, create, invoke, statements[-1]))
                                  if isinstance(node, ast.Name))
        handler_names = {row.name for _, _, row, _, _ in factory_handlers}
        effect_bindings = Counter(_bound_names(_lexical(effects)))
        if any(effect_bindings[key] != 1 for key in handler_names):
            raise Unsupported("shadowed_factory_authority")
        scoped_names[path].update(handler_names)
        imports_outside_slice = [row for row in imports if not set(_bound_names(_lexical((row,)))).intersection(scoped_names[path])]
        checker = _DeclarationEffects(modules, scoped_names, routes)
        for node in _lexical(effects):
            if member(node, variable, "register_error_handler") and len(node.args) == 2 and not node.keywords:
                factory_uses.add(node.func.value)
        checker.inspect(path, (*imports_outside_slice, *effects), app=variable, protected=scoped_names[path] - handler_names,
                        environment=(*rows.values(), *imports), factory=True, app_uses=factory_uses)
        for row in effects:
            if isinstance(row, ast.FunctionDef) and any(node in factory_uses for node in ast.walk(row)):
                checker.inspect(path, row.body, app=variable, environment=(*rows.values(), *imports, *effects))
        if checker.witnesses:
            escapes.append(("opaque_factory_effect", tuple(sorted(checker.witnesses))))
        factory_witnesses = set(checker.witnesses)
        for blueprint_path, symbol, protected, effects, environment in blueprint_slices:
            checker.inspect(blueprint_path, effects, app=symbol, protected=protected, environment=environment, module_body=True)
        if blueprint_witnesses := set(checker.witnesses) - factory_witnesses:
            escapes.append(("opaque_blueprint_effect", tuple(sorted(blueprint_witnesses))))
    repeated = Counter((method, pattern) for method, pattern, *_ in routes)
    return roots, authority, routes, repeated, tuple(escapes)


def _blueprint_slice(tree, symbol):
    """Select explicit route bindings and leave other module statements as opaque effects."""
    statements = body(tree.body)
    candidates = {}
    handlers = []
    for row in statements:
        if isinstance(row, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.Assign)):
            bindings_ = row.names if isinstance(row, (ast.Import, ast.ImportFrom)) else (row,)
            for key in set(_bound_names(bindings_)) | ({assignment(row)[0]} if isinstance(row, ast.Assign) else set()):
                if key is not None:
                    candidates.setdefault(key, []).append(row)
        if isinstance(row, ast.FunctionDef) and any(_route_candidate(item, symbol) for item in row.decorator_list):
            handlers.append(row)
    names = {key: rows[0] for key, rows in candidates.items() if len(rows) == 1}
    declaration = names.get(symbol)
    _, value = assignment(declaration)
    constructor = name(value.func) if isinstance(value, ast.Call) else None
    if not from_flask(names, constructor, "Blueprint"):
        raise Unsupported("unsupported_blueprint_declaration")
    protected = {symbol, constructor, "__name__"}
    for handler in handlers:
        _check_function_binding(handler, names, declared=True)
        protected.add(handler.name)
        signature = (*handler.decorator_list, *_argument_annotations(handler), handler.returns)
        protected.update(node.id for expr in signature if expr is not None for node in ast.walk(expr) if isinstance(node, ast.Name))
        protected.update(node.id for node in _lexical(handler.body) if isinstance(node, ast.Name)
                         and any(from_flask(names, node.id, value) for value in ("render_template", "current_app")))
    if any(len(candidates.get(key, ())) > 1 for key in protected):
        raise Unsupported("ambiguous_python_binding")
    decisive = {declaration, *handlers, *(names[key] for key in protected if key in names and
                                          isinstance(names[key], (ast.Import, ast.ImportFrom)))}
    effects = tuple(row for row in statements if row not in decisive)
    return names, handlers, protected, effects, statements


def _route_candidate(decorator, symbol):
    if any(name(node) == symbol for node in ast.walk(decorator)):
        return True
    return (isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute)
            and (decorator.func.attr == "route" or decorator.func.attr.upper() in METHODS)
            and bool(decorator.args) and isinstance(literal(decorator.args[0]), str)
            and literal(decorator.args[0]).startswith("/"))


def blueprint_routes(modules, module, symbol, context, *, declared=False):
    path, tree = modules.at(module)
    if declared:
        names, handlers, protected, effects, statements = _blueprint_slice(tree, symbol)
    else:
        names = bindings(tree)
        ordinary(names, (names.get(symbol),), allow_routes=True)
        handlers, module_slice = names.values(), None
    declaration = names.get(symbol)
    _, value = assignment(declaration)
    if (not isinstance(value, ast.Call) or not from_flask(names, name(value.func), "Blueprint")
            or len(value.args) != 2 or not isinstance(literal(value.args[0]), str)
            or not literal(value.args[0]).isidentifier() or name(value.args[1]) != "__name__" or value.keywords
            or names[name(value.func)].lineno >= declaration.lineno):
        raise Unsupported("unsupported_blueprint_declaration")
    proof = (*context, span(path, names[name(value.func)]), span(path, declaration))
    rows = []
    for handler in handlers:
        if not isinstance(handler, ast.FunctionDef) or not handler.decorator_list:
            continue
        decorators = handler.decorator_list
        if len(decorators) == 1 and _hook(decorators[0], symbol):
            continue
        auth = [decorator for decorator in decorators if from_import(names, name(decorator), "flask_login", "login_required")]
        if auth and any(posixpath.join(modules.context, p) in modules.inventory for p in
                        ("flask_login.py", "flask_login/__init__.py")):
            raise Unsupported("login_decorator_shadowed")
        if len(auth) > 1 or len(auth) == len(decorators) or handler.lineno <= declaration.lineno:
            raise Unsupported("unsupported_route_registration")
        auth_proof = tuple(item for decorator in auth for item in (span(path, names[name(decorator)]), span(path, decorator)))
        registrations, wrapper_proof = [], []
        for registration in decorators:
            if registration in auth:
                continue
            if declared and not _route_candidate(registration, symbol):
                wrapper = _tracked_wrapper(modules, path, names, registration)
                if wrapper is not None:
                    wrapper_proof.extend(wrapper)
                    effects = (*effects, registration)
                    continue
            registrations.append(registration)
        for registration in registrations:
            pattern, methods = _route_decorator(registration, symbol)
            _check_route_handler(pattern, handler, declared=declared)
            handler_proof = (*proof, span(path, registration), *auth_proof, *wrapper_proof, (path, handler.lineno, handler.lineno))
            template = page_template(path, names, handler, declared=declared) if "GET" in methods else None
            rows.extend((item, pattern, path, handler.name, handler_proof, template) for item in methods)
    if declared:
        module_slice = protected, effects, statements
    return literal(value.args[0]), rows, module_slice


def _tracked_wrapper(modules, path, names, decorator):
    binding = names.get(name(decorator))
    if not isinstance(binding, ast.ImportFrom) or binding.lineno >= decorator.lineno:
        return None
    module, exported = modules.imported(path, binding, name(decorator))
    if not _tracked_module(modules, module):
        return None
    wrapper_path, tree = modules.at(module)
    candidates = [row for row in _lexical(tree.body) if exported in _bound_names((row,))]
    if (len(candidates) != 1 or not isinstance(candidates[0], ast.FunctionDef) or candidates[0] not in tree.body
            or candidates[0].decorator_list):
        raise Unsupported("ambiguous_route_wrapper")
    definition = candidates[0]
    return span(path, binding), span(path, decorator), (wrapper_path, definition.lineno, definition.lineno)


def _check_route_handler(pattern, handler, *, declared):
    args = handler.args
    fixed = args.posonlyargs + args.args
    required = (len(args.defaults) != len(fixed) or any(item is None for item in args.kw_defaults)) if declared else (
        fixed or args.kwonlyargs)
    if route(pattern) and (required or args.vararg or args.kwarg):
        raise Unsupported("unsupported_literal_route_handler_signature")


def _hook(node, owner):
    if isinstance(node, ast.Attribute) and name(node.value) == owner:
        return node.attr in {"before_request", "before_app_request", "after_request", "after_app_request",
                             "teardown_request", "context_processor", "app_context_processor"}
    return (member(node, owner, "errorhandler") or member(node, owner, "app_errorhandler")) and (
        len(node.args) == 1 and type(literal(node.args[0])) is int and not node.keywords)


def _route_decorator(registration, symbol):
    method = next((item for item in METHODS if member(registration, symbol, item.lower())), None)
    general = member(registration, symbol, "route")
    if not general and method is None or len(registration.args) != 1:
        raise Unsupported("unsupported_route_registration")
    pattern = literal(registration.args[0])
    if not isinstance(pattern, str) or not pattern.startswith("/") or registration.keywords and not general:
        raise Unsupported("unbounded_route_inventory")
    if not registration.keywords:
        return pattern, (method or "GET",)
    if (len(registration.keywords) != 1 or registration.keywords[0].arg != "methods"
            or not isinstance(registration.keywords[0].value, (ast.List, ast.Tuple))):
        raise Unsupported("unsupported_route_modifiers")
    methods = tuple(literal(item) for item in registration.keywords[0].value.elts)
    if not methods or any(not isinstance(item, str) or item not in METHODS for item in methods):
        raise Unsupported("unsupported_http_method")
    return pattern, methods


def page_template(path, names, handler, *, declared=False):
    statements = body(handler.body)
    if (not statements or not isinstance(statements[-1], ast.Return)
            or not isinstance((value := statements[-1].value), ast.Call) or len(value.args) != 1
            or not from_flask(names, name(value.func), "render_template")):
        return None
    template = literal(value.args[0])
    if not isinstance(template, str):
        return None
    locals_ = {}
    for row in statements[:-1]:
        key, expr = assignment(row)
        if (not key or key in locals_ or key in names or key.startswith("__")
                or not (_context_value(expr, names, locals_) or declared and _declared_context(expr, names, locals_))):
            return None
        locals_[key] = row
    values = {item.arg: item.value for item in value.keywords if item.arg and (
        isinstance(item.value, ast.Constant) or name(item.value) in locals_)}
    if len(values) != len(value.keywords) or "url_for" in values or not template.endswith(".html"):
        return None
    used = {name(value) for value in values.values()} & locals_.keys()
    if used != locals_.keys():
        return None
    flags = {key: literal(item) for key, item in values.items() if isinstance(literal(item), bool)}
    return template, flags, (span(path, names[name(value.func)]), *(span(path, row) for row in locals_.values()),
                             span(path, value))


def _context_value(expr, names, locals_):
    try:
        ast.literal_eval(expr)
        return True
    except (ValueError, TypeError, RecursionError):
        pass
    if not isinstance(expr, ast.Call) or not (callee := name(expr.func)) or (
            callee in {"eval", "exec", "globals", "locals", "vars", "setattr", "delattr", "getattr", "compile", "__import__"}
            or callee.startswith("__") or from_flask(names, callee, "render_template")):
        return False
    if callee not in names and callee not in {"dict", "list", "tuple", "set", "str", "int", "float", "bool"}:
        return False
    return all(isinstance(arg, ast.Constant) or name(arg) in locals_ for arg in expr.args) and all(
        arg.arg and (isinstance(arg.value, ast.Constant) or name(arg.value) in locals_) for arg in expr.keywords)


def _declared_context(expr, names, locals_):
    if isinstance(expr, ast.Dict):
        return all(isinstance(key, ast.Constant) for key in expr.keys) and all(
            _context_value(item, names, locals_) or _declared_context(item, names, locals_) for item in expr.values)
    if isinstance(expr, ast.Subscript):
        config, values = expr.value, (expr.slice,)
    elif (isinstance(expr, ast.Call) and isinstance(expr.func, ast.Attribute) and expr.func.attr == "get"
          and 1 <= len(expr.args) <= 2 and not expr.keywords):
        config, values = expr.func.value, expr.args
    else:
        return False
    return (isinstance(config, ast.Attribute) and config.attr == "config"
            and from_flask(names, name(config.value), "current_app") and _literal_config_key(literal(values[0]))
            and all(isinstance(item, ast.Constant) for item in values[1:]))
