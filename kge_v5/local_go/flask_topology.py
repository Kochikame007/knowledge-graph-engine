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

    def at(self, module):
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


def bindings(module):
    """Inventory an ordinary module's top-level bindings and limit definition-time evaluation."""
    result = {}
    for row in body(module.body):
        if isinstance(row, (ast.Import, ast.ImportFrom)):
            keys = [alias.asname or alias.name.split(".")[0] for alias in row.names]
        elif isinstance(row, ast.FunctionDef):
            args = row.args
            annotations = (arg.annotation for arg in (*args.posonlyargs, *args.args, *args.kwonlyargs,
                                                       *filter(None, (args.vararg, args.kwarg))))
            if (row.type_params or not _annotation(row.returns, result)
                    or any(not _none_default(value) for value in (*args.defaults, *filter(None, args.kw_defaults)))
                    or any(not _annotation(value, result) for value in annotations)):
                raise Unsupported("unsupported_python_definition")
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


def from_flask(bindings, symbol, imported):
    return from_import(bindings, symbol, "flask", imported)


def from_import(bindings, symbol, module, imported):
    row = bindings.get(symbol)
    return (isinstance(row, ast.ImportFrom) and row.level == 0 and row.module == module
            and any(alias.name == imported and (alias.asname or alias.name) == symbol for alias in row.names))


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


def entry(modules, module, variable):
    path, tree = modules.at(module)
    names = bindings(tree)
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


def application(modules, module, function, entry_module, entry_variable):
    modules.trusted_flask()
    path, tree = modules.at(module)
    rows = bindings(tree)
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
    locals_seen = set()
    local_names = _local_bindings(factory)
    if (local_names.intersection({"__name__", "__file__"}) or parameter and (
            parameter in local_names or parameter in {"__name__", "__file__"})):
        raise Unsupported("shadowed_factory_authority")
    if parameter:
        local_names.add(parameter)
    names = {key: row for key, row in names.items() if key not in local_names}
    values = {key: value for key, value in values.items() if key not in local_names}
    for row in statements[:-1]:
        if isinstance(row, ast.ImportFrom):
            for alias in row.names:
                symbol = alias.asname or alias.name
                if symbol in locals_seen or symbol == "*" or symbol.startswith("__") or symbol == variable:
                    raise Unsupported("ambiguous_factory_import")
                locals_seen.add(symbol)
                names[symbol] = row
            continue
        if _is_flask_new(row, names) and create is None:
            variable, *roots = _roots(row, names, values, directory)
            if variable in locals_seen:
                raise Unsupported("shadowed_flask_receiver")
            create, authority_import = row, names[name(row.value.func)]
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
        _bootstrap(row, variable, set(rows) | locals_seen | {variable})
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
        registrar_bindings = bindings(registrar_tree)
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
    routes, names = [], set()
    for symbol, (target, original) in blueprints.items():
        binding = local_imports.get(symbol, registrar_bindings.get(symbol))
        context = (*authority, span(registrar_path, registrar), span(registrar_path, binding))
        blueprint, discovered = blueprint_routes(modules, target, original, context)
        if blueprint in names:
            raise Unsupported("duplicate_blueprint_name")
        names.add(blueprint)
        routes.extend(discovered)
        if len(routes) > MAX_ROUTES:
            raise Unsupported("application_route_budget")
    repeated = Counter((method, pattern) for method, pattern, *_ in routes)
    return roots, authority, routes, repeated


def blueprint_routes(modules, module, symbol, context):
    path, tree = modules.at(module)
    names = bindings(tree)
    declaration = names.get(symbol)
    ordinary(names, (declaration,), allow_routes=True)
    _, value = assignment(declaration)
    if (not isinstance(value, ast.Call) or not from_flask(names, name(value.func), "Blueprint")
            or len(value.args) != 2 or not isinstance(literal(value.args[0]), str)
            or not literal(value.args[0]).isidentifier() or name(value.args[1]) != "__name__" or value.keywords
            or names[name(value.func)].lineno >= declaration.lineno):
        raise Unsupported("unsupported_blueprint_declaration")
    proof = (*context, span(path, names[name(value.func)]), span(path, declaration))
    rows = []
    for handler in names.values():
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
        for registration in decorators:
            if registration in auth:
                continue
            pattern, methods = _route_decorator(registration, symbol)
            if route(pattern) and (handler.args.posonlyargs or handler.args.args or handler.args.kwonlyargs or
                                   handler.args.vararg or handler.args.kwarg):
                raise Unsupported("unsupported_literal_route_handler_signature")
            handler_proof = (*proof, span(path, registration), *auth_proof, (path, handler.lineno, handler.lineno))
            template = page_template(path, names, handler) if "GET" in methods else None
            rows.extend((item, pattern, path, handler.name, handler_proof, template) for item in methods)
    return literal(value.args[0]), rows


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


def page_template(path, names, handler):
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
                or not _context_value(expr, names, locals_)):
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
