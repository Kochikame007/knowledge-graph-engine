"""Recognize a bounded CommonJS gRPC registration without evaluating JavaScript."""

from dataclasses import dataclass
from pathlib import PurePosixPath
import re


_NAME = r"[A-Za-z_$][A-Za-z0-9_$]*"
_QUALIFIED = rf"{_NAME}(?: \. {_NAME})*"
_LITERAL = r"""(?:"[A-Za-z0-9_@./-]+"|'[A-Za-z0-9_@./-]+')"""
_TOKEN = re.compile(rf"""(?P<space>[ \t\n]+)|(?P<comment>//[^\r\n\u2028\u2029]*|/\*[\s\S]*?\*/)|
    "(?:\\[^\r\n\u2028\u2029]|[^"\\\r\n\u2028\u2029])*"|'(?:\\[^\r\n\u2028\u2029]|[^'\\\r\n\u2028\u2029])*'|
    (?P<template>`(?:\\[\s\S]|[^`\\])*`)|{_NAME}|[0-9]+|(?P<legacy_comment><!--|-->)|
    [{{}}()[\].,;:=!|&?+*%<>~-]|(?P<unsupported>[\s\S])""",
    re.VERBOSE)
_TEMPLATE_PART = re.compile(r"\\[\s\S]|\$\{(?P<value>[^{}]*)\}|[^\\$]+|\$(?!\{)")
_GAP = r"[ \t\n]*"
_TEMPLATE_VALUE = re.compile(
    rf"(?:{_NAME}|JSON{_GAP}\.{_GAP}stringify{_GAP}\({_GAP}{_NAME}(?:{_GAP}\.{_GAP}{_NAME})*{_GAP}\))"
)
_VALUE_TOKEN = re.compile(rf"{_NAME}|[.()]")
_CLOSE = {"(": ")", "[": "]", "{": "}"}
_LINE_TERMINATOR = re.compile(r"[\n\r\u2028\u2029]")
_GROUP_SHAPE = {"(": r"()", "[": "[]", "{": "{}"}
_VALUE_SHAPE = rf"(?:(?:new )?(?!(?:const|new)(?: |$)){_NAME}(?: \. {_NAME}| \(\)| \[\])*|<literal>|[0-9]+|\{{\}}|\[\])"
_SIMPLE_STATEMENT = re.compile(rf"(?:(?:const (?:{_NAME}|\{{\}})|{_QUALIFIED}) = )?{_VALUE_SHAPE}")
_PARAMETERS = re.compile(rf"(?:{_NAME}(?: , {_NAME})*)?")
_CONSTRUCTOR_IMPORT = re.compile(
    rf"const ({_NAME}|\{{ {_NAME}(?: , {_NAME})* \}}) = require \( ({_LITERAL}) \)(?: ;)?"
)
_CONTROL = frozenset(("return", "throw", "break", "continue", "if", "else", "for", "while", "do", "switch",
                      "try", "catch", "finally", "with", "function", "class", "yield", "await", "import", "export",
                      "let", "var"))


@dataclass(frozen=True)
class _Code:
    tokens: tuple
    lines: tuple
    ends: dict
    breaks_before: frozenset
    local_functions: frozenset
    local_classes: frozenset

    def top(self, start, stop):
        while start < stop:
            yield start
            start = self.ends.get(start, start) + 1

    def text(self, start, stop):
        return " ".join(self.tokens[start:stop])

    def references(self, pattern):
        return (index for index, token in enumerate(self.tokens) if re.fullmatch(pattern, token)
                and (index == 0 or self.tokens[index - 1] != "."))

    def uses(self, pattern):
        return sum(1 for _ in self.references(pattern))


def _template_tokens(token):
    # Keep template text inert and expose the bounded interpolation syntax to the
    # same reference checks as ordinary code. The group has no proof statement form.
    parts = ["(", "<template>"]
    offset, stop = 1, len(token) - 1
    while offset < stop:
        fragment = _TEMPLATE_PART.match(token, offset, stop)
        if not fragment:
            return None
        if fragment["value"] is not None:
            value = fragment["value"].strip(" \t\n")
            if not _TEMPLATE_VALUE.fullmatch(value):
                return None
            parts.extend(_VALUE_TOKEN.findall(value))
            parts.append(";")
        offset = fragment.end()
    return (*parts, ")")


def _parse(text):
    if len(text.encode("utf-8")) > 32 * 1024:
        return None
    tokens, lines, delimiters, ends = [], [], [], {}
    breaks_before = set()
    trivia_has_break = False
    line = 1
    for match in _TOKEN.finditer(text):
        token = match[0]
        if match.lastgroup in {"unsupported", "legacy_comment"}:
            return None
        if match.lastgroup in {"space", "comment"}:
            trivia_has_break |= bool(_LINE_TERMINATOR.search(token))
        else:
            parts = _template_tokens(token) if match.lastgroup == "template" else (token,)
            if parts is None or len(tokens) + len(parts) > 4096:
                return None
            if trivia_has_break:
                breaks_before.add(len(tokens))
                trivia_has_break = False
            for part in parts:
                if part in _CLOSE:
                    delimiters.append((len(tokens), _CLOSE[part]))
                elif part in _CLOSE.values():
                    if not delimiters or delimiters[-1][1] != part:
                        return None
                    first, _ = delimiters.pop()
                    ends[first] = len(tokens)
                tokens.append(part)
                lines.append(line)
        line += token.count("\n")
    if delimiters:
        return None
    local_functions = frozenset(name for keyword, name, opening in zip(tokens, tokens[1:], tokens[2:])
                                if keyword == "function" and opening == "(" and re.fullmatch(_NAME, name))
    local_classes = frozenset(name for keyword, name in zip(tokens, tokens[1:])
                              if keyword == "class" and re.fullmatch(_NAME, name))
    return _Code(tuple(tokens), tuple(lines), ends, frozenset(breaks_before), local_functions, local_classes)


def _one(values):
    return values[0] if len(values) == 1 else None


def _linear_expression(code, start, stop):
    tokens = code.tokens[start:stop]
    return not (_CONTROL | code.local_functions).intersection(tokens) and not any(
        left == "=" and right == ">" for left, right in zip(tokens, tokens[1:]))


def _simple_statement_end(code, start, stop):
    shape = []
    for index in code.top(start, stop):
        token = code.tokens[index]
        if token == ";":
            return index + 1 if _SIMPLE_STATEMENT.fullmatch(" ".join(shape)) else None
        # Admit an implicit boundary only before a token that cannot continue
        # this simple expression. Proof statements still require explicit semicolons.
        if (index in code.breaks_before and re.fullmatch(_NAME, token)
                and token not in {"in", "instanceof"} and _SIMPLE_STATEMENT.fullmatch(" ".join(shape))):
            return index
        if not _linear_expression(code, index, code.ends.get(index, index) + 1):
            return None
        if token[0] in "\"'" or token == "(" and code.tokens[index + 1] == "<template>":
            shape.append("<literal>")
        else:
            shape.append(_GROUP_SHAPE.get(token, token))
    return stop if _SIMPLE_STATEMENT.fullmatch(" ".join(shape)) else None


def _constructors_supported(code, start, stop, imports):
    for index in range(start, stop):
        if code.tokens[index] != "new":
            continue
        operand = index + 1
        if operand >= stop or code.tokens[operand] not in imports or code.uses(re.escape(code.tokens[operand])) != 2:
            return False
        opening = operand + 1
        while opening + 1 < stop and code.tokens[opening] == "." and re.fullmatch(_NAME, code.tokens[opening + 1]):
            opening += 2
        if opening >= stop or code.tokens[opening] != "(":
            return False
    return True


def _static_initializer(class_pattern, member_pattern):
    return rf"{class_pattern} \. {member_pattern} = (?:[0-9]+|{_LITERAL}|process \. env \. {_NAME}) ;"


def _class_references_supported(code, start, stop, export_class=None):
    tokens = code.tokens[start:stop]
    if not code.local_classes.intersection(tokens):
        return True
    if export_class is None:
        return False
    return (tokens == ("module", ".", "exports", "=", export_class, ";")
            or re.fullmatch(_static_initializer(re.escape(export_class), _NAME), code.text(start, stop)) is not None)


def _if_end(code, start, stop, depth, imports, startup_module):
    tokens = code.tokens
    if start + 1 >= stop or tokens[start + 1] != "(":
        return None
    condition_end = code.ends[start + 1]
    branch = condition_end + 1
    if (branch >= stop or tokens[branch] != "{" or not _linear_expression(code, start + 2, condition_end)
            or not _class_references_supported(code, start + 2, condition_end)
            or not _constructors_supported(code, start + 2, condition_end, imports)):
        return None
    end = code.ends[branch] + 1
    if not _module_statements(code, branch + 1, end - 1, depth + 1, imports, startup_module)[1]:
        return None
    if end < stop and tokens[end] == "else":
        branch = end + 1
        if branch >= stop or tokens[branch] != "{":
            return None
        end = code.ends[branch] + 1
        if not _module_statements(code, branch + 1, end - 1, depth + 1, imports, startup_module)[1]:
            return None
    return end


def _module_statements(code, start, stop, depth=0, imports=(), startup_module=None, export_class=None):
    """Read ordered direct statements through fallthrough or a bare module return."""
    if depth >= 8:
        return {}, False
    statements = {}
    imports = set(imports)
    tokens = code.tokens
    while start < stop:
        token = tokens[start]
        if token == "return" and depth == 0:
            next_index = start + 1
            bare = next_index == stop or tokens[next_index] == ";" or next_index in code.breaks_before
            return statements, bare
        end = None
        if token == ";":
            end = start + 1
        elif token == "if":
            end = _if_end(code, start, stop, depth, imports, startup_module)
        elif token in {"class", "function"}:
            if start + 2 < stop and re.fullmatch(_NAME, tokens[start + 1]):
                body = start + 2
                if token == "class" and tokens[body] == "{" and _methods(code, body) is not None:
                    end = code.ends[body] + 1
                elif token == "function" and tokens[body] == "(":
                    args_end = code.ends[body]
                    body = args_end + 1
                    if (body < stop and tokens[body] == "{"
                            and _PARAMETERS.fullmatch(code.text(start + 3, args_end))):
                        end = code.ends[body] + 1
        elif token not in _CONTROL:
            end = _simple_statement_end(code, start, stop)
            if end is not None and (not _class_references_supported(code, start, end, export_class)
                                    or not _constructors_supported(code, start, end, imports)):
                end = None
            if end is not None and (binding := _CONSTRUCTOR_IMPORT.fullmatch(code.text(start, end))):
                module = binding[2][1:-1]
                # External imports retain the dependency assumption. The only
                # relative constructor is the server verified by startup below.
                if not module.startswith((".", "/")) or (
                        startup_module and module in {startup_module, startup_module + ".js"}):
                    imports.update(re.findall(_NAME, binding[1]))
        if end is None:
            return statements, False
        statements[start] = end
        start = end
    return statements, True


def _module_matches(code, statements, pattern):
    return [(start, match) for start, end in statements.items()
            if (match := re.fullmatch(pattern, code.text(start, end)))]


def _static_requires(code):
    # These inputs rely on the default CommonJS loader. Only process.env accesses are
    # within the shape, since process can also expose the built-in module loader.
    if (code.uses(r"global(?:This)?") or {"eval", "Function"}.intersection(code.tokens)
            or any(code.tokens[index + 1:index + 3] != (".", "env") for index in code.references("process"))):
        return False
    return all(index + 3 < len(code.tokens) and code.tokens[index + 1] == "("
               and code.tokens[index + 2][1:-1].removeprefix("node:") != "module"
               and re.fullmatch(_LITERAL, code.tokens[index + 2])
               and code.tokens[index + 3] == ")"
               for index in code.references("require"))


def _require(code, statements, module):
    pattern = rf"""const ({_NAME}) = require \( (?:'{re.escape(module)}'|"{re.escape(module)}") \) ;"""
    if sum(token in {f"'{module}'", f'"{module}"'} for token in code.tokens) != 1:
        return None
    match = _one(_module_matches(code, statements, pattern))
    return (match[0], re.escape(match[1][1])) if match else None


def _methods(code, opening):
    """Accept only identifier-named ordinary methods, which are inert at class definition."""
    methods = {}
    index = opening + 1
    while index < code.ends[opening]:
        is_static = code.tokens[index] == "static"
        name_index = index + is_static
        if name_index + 1 >= code.ends[opening]:
            return None
        name, delimiter = code.tokens[name_index:name_index + 2]
        args = name_index + 1
        if not re.fullmatch(_NAME, name) or delimiter != "(" or name in methods:
            return None
        body = code.ends[args] + 1
        if body >= code.ends[opening] or code.tokens[body] != "{":
            return None
        methods[name] = (code.text(args + 1, body - 1), body + 1, code.ends[body],
                         (code.lines[index], code.lines[body]), is_static)
        index = code.ends[body] + 1
    return methods


def _relative(literal):
    relative = PurePosixPath(literal[1:-1].strip("/"))
    if relative.parts and ".." not in relative.parts:
        return relative
    return None


def _startup(code, module):
    if not _static_requires(code) or code.uses("__dirname") != 1 or code.uses("module"):
        return None
    statements, complete = _module_statements(code, 0, len(code.tokens), startup_module=module)
    if not complete:
        return None
    path_import = _require(code, statements, "path")
    spellings = {quote + name + quote for quote in ("'", '"') for name in (module, module + ".js")}
    if sum(token in spellings for token in code.tokens) != 1:
        return None
    aliases = [_require(code, statements, spelling) for spelling in (module, module + ".js")]
    server_import = _one([alias for alias in aliases if alias])
    if not path_import or not server_import:
        return None
    path_at, path_alias = path_import
    server_at, server_alias = server_import
    if code.uses(path_alias) != 2 or code.uses(server_alias) != 2:
        return None
    roots = _module_matches(code, statements,
                            rf"const ({_NAME}) = {path_alias} \. join \( __dirname , ({_LITERAL}) \) ;")
    matches = []
    for root_at, root in roots:
        if root_at <= path_at or code.uses(re.escape(root[1])) != 2:
            continue
        constructor = rf"const ({_NAME}) = new {server_alias} \( {re.escape(root[1])}(?: , {_NAME})? \) ;"
        for init_at, init in _module_matches(code, statements, constructor):
            listen_at = statements[init_at]
            if (init_at > max(root_at, server_at) and listen_at in statements
                    and code.uses(re.escape(init[1])) == 2
                    and code.tokens[listen_at:statements[listen_at]] == (init[1], ".", "listen", "(", ")", ";")):
                matches.append(_relative(root[2]))
    return _one(matches)


def _registration(code, methods, class_name, namespace, service, method, path_alias, grpc):
    if "constructor" not in methods:
        return None
    args, first, last, _, static = methods["constructor"]
    root = re.fullmatch(rf"({_NAME})(?: , {_QUALIFIED}(?: = {_QUALIFIED})?)?", args)
    if not root or static:
        return None
    factory = re.fullmatch(
        rf"(?:this \. (?P<field>{_NAME}) = {_QUALIFIED} ; )?this \. packages = \{{ (?P<packages>.+) \}} ; "
        rf"this \. server = new {grpc} \. Server \( \) ; this \. (?P<register>{_NAME})"
        rf" \( {re.escape(root[1])} \) ;",
        code.text(first, last))
    if (not factory or factory["register"] not in methods
            or factory["field"] in methods or factory["field"] in {"packages", "server", "__proto__"}):
        return None
    slot_pattern = rf"({_NAME}) : this \. ({_NAME}) \( {path_alias} \. join \( {re.escape(root[1])} , ({_LITERAL}) \) \)"
    slots = re.findall(slot_pattern, factory["packages"])
    if not re.fullmatch(rf"{slot_pattern}(?: , {slot_pattern})*(?: ,)?", factory["packages"]):
        return None
    packages = {slot: (name, path) for slot, name, path in slots}
    if len(packages) != len(slots):
        return None
    _, first, last, _, static = methods[factory["register"]]
    if static:
        return None
    namespace_aliases, registrations = {}, []
    # The registration body accepts only package aliases and direct addService calls.
    index, calls, class_uses = first, 0, 0
    while index < last:
        assignment = re.match(rf"const ({_NAME}) = this \. packages \. ({_NAME}) \. ({_QUALIFIED}) ;",
                              code.text(index, last))
        if assignment:
            alias, slot, name = assignment.groups()
            if alias in namespace_aliases or slot not in packages:
                return None
            namespace_aliases[alias] = (slot, name.replace(" ", ""))
            index += len(assignment[0].split())
            continue
        entry = rf"{_NAME} : {re.escape(class_name)} \. {_NAME} \. bind \( this \)"
        call = re.match(rf"this \. server \. addService \( ({_NAME}) \. ({_NAME}) \. service , "
                        rf"\{{ ({entry}(?: , {entry})*(?: ,)?) \}} \) ;", code.text(index, last))
        if not call or call[1] not in namespace_aliases:
            return None
        calls += 1
        class_uses += len(re.findall(entry, call[3]))
        slot, name = namespace_aliases[call[1]]
        if name == namespace and call[2] == service:
            handlers = re.findall(rf"({_NAME}) : {re.escape(class_name)} \. ({_NAME}) \. bind \( this \)", call[3])
            registrations.append((slot, handlers))
        index += len(call[0].split())
    if sum(token.strip("\"'") == "addService" for token in code.tokens) != calls:
        return None
    match = _one(registrations)
    if not match:
        return None
    slot, handlers = match
    if _one([handler for key, handler in handlers if key == method[0].lower() + method[1:]]) is None:
        return None
    return packages[slot], handlers, len(slots), class_uses


def _returns_package(code, method, loader, grpc):
    param, first, last, _, static = method
    if static or not re.fullmatch(_NAME, param):
        return False
    # The load declaration must end explicitly. A line terminator in trivia
    # after return invokes ASI, even when the next token starts the expected call.
    return_at = next((index + 1 for index in code.top(first, last) if code.tokens[index] == ";"), last)
    loaded = re.fullmatch(
        rf"const ({_NAME}) = {loader} \. loadSync \( {re.escape(param)}"
        rf"(?: , \{{ (?:{_NAME} : {_NAME}(?: , )?)+ \}})? \) ;", code.text(first, return_at))
    return bool(loaded and return_at + 1 not in code.breaks_before and re.fullmatch(
        rf"return {grpc} \. loadPackageDefinition \( {re.escape(loaded[1])} \) ;", code.text(return_at, last)))


def registration(documents, anchor, attrs):
    """Return the exact loaded proto path when the cited handler has one static registration."""
    path = PurePosixPath(anchor["path"])
    class_name, _, handler = attrs["symbol"].partition(".")
    full = _one([item for item in documents if item["path"] == anchor["path"] and item["startLine"] is None])
    code = _parse(full["text"]) if full else None
    if not code or not handler or not _static_requires(code):
        return None
    first, last = anchor["startLine"], anchor["endLine"]
    if anchor["text"] != "\n".join(full["text"].split("\n")[first - 1:last]):
        return None
    statements, complete = _module_statements(code, 0, len(code.tokens), export_class=class_name)
    if not complete:
        return None
    class_at = _one([index for index in statements if code.tokens[index:index + 3] == ("class", class_name, "{")])
    exports = _one(_module_matches(code, statements, rf"module \. exports = {re.escape(class_name)} ;"))
    if (class_at is None or exports is None or class_at >= exports[0]
            or code.tokens.count("exports") != 1 or code.uses("module") != 1):
        return None
    methods = _methods(code, class_at + 2)
    if methods is None:
        return None
    method = methods.get(handler)
    if not method or not method[4] or method[3] != (anchor["startLine"], anchor["endLine"]):
        return None
    if "listen" not in methods or methods["listen"][4]:
        return None
    imports = [_require(code, statements, name) for name in ("path", "@grpc/grpc-js", "@grpc/proto-loader")]
    if any(item is None or item[0] >= exports[0] for item in imports):
        return None
    path_alias, grpc, loader = (item[1] for item in imports)
    if code.uses(loader) != 2:
        return None
    mapped = _registration(code, methods, class_name, attrs["namespace"], attrs["name"], attrs["operation"],
                           path_alias, grpc)
    if not mapped:
        return None
    (load, literal), handlers, slots, class_uses = mapped
    label = re.escape(class_name)
    if default := re.search(rf" = {label} \. ({_NAME})$", methods["constructor"][0]):
        if default[1] in methods or default[1] in {"prototype", "__proto__", "name", "length", "caller", "arguments"}:
            return None
        class_uses += 1
        initializers = _module_matches(code, statements, _static_initializer(label, re.escape(default[1])))
        if len(initializers) > 1 or any(not class_at < index < exports[0] for index, _ in initializers):
            return None
        class_uses += len(initializers)
    # The class value may only be declared, registered, exported, or used for that static default.
    if code.uses(label) != class_uses + 2:
        return None
    key = attrs["operation"][0].lower() + attrs["operation"][1:]
    if (key, handler) not in handlers or load not in methods:
        return None
    if not _returns_package(code, methods[load], loader, grpc):
        return None
    param = methods[load][0]
    _, first, last, _, _ = methods["listen"]
    credentials = (".", "ServerCredentials", ".", "createInsecure", "(", ")")
    credential_uses = sum(re.fullmatch(grpc, code.tokens[index]) is not None
                          and code.tokens[index + 1:index + 7] == credentials for index in range(first, last))
    if (code.uses(grpc) != 3 + credential_uses
            or code.uses(path_alias) != 1 + slots + 2 * bool(re.fullmatch(path_alias, param))):
        return None
    roots = []
    for document in documents:
        sibling = PurePosixPath(document["path"])
        if sibling == path or sibling.parent != path.parent or sibling.suffix != ".js" or document["startLine"] is not None:
            continue
        if entry := _parse(document["text"]):
            if root := _startup(entry, "./" + path.stem):
                roots.append(root)
    root, local = _one(roots), _relative(literal)
    if root and local and local.suffix == ".proto":
        return (path.parent / root / local).as_posix()
    return None
