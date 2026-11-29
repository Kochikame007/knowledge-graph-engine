"""Recognize a bounded unary Go gRPC call and its generated client chain."""

from dataclasses import dataclass
from pathlib import PurePosixPath
import re


_NAME = r"[A-Za-z_][A-Za-z0-9_]*"
_PATH = r'"[A-Za-z0-9_./-]+"'
_LEX = re.compile(r"""(?P<trivia>\s+|//[^\n]*|/\*[\s\S]*?\*/)|
    "(?:\\[^\n]|[^"\\\n])*"|'(?:\\[^\n]|[^'\\\n])*'|`[^`]*`|
    [A-Za-z_][A-Za-z0-9_]*|\.\.\.|:=|!=|[0-9]+|[^\s]""", re.VERBOSE)
_CLOSE = {"(": ")", "[": "]", "{": "}"}
_PARAM = rf"{_NAME} \*? ?(?:{_NAME} \. )?{_NAME}"
_BUILD_DIRECTIVE = re.compile(r"(?m)^[ \t]*//(?:go:build|[^\S\r\n]*\+build)(?=\s|$)")


@dataclass(frozen=True)
class _Go:
    tokens: tuple
    lines: tuple
    ends: dict

    def top(self, start, stop):
        while start < stop:
            yield start
            start = self.ends.get(start, start) + 1

    def text(self, start, stop):
        return " ".join(self.tokens[start:stop])


@dataclass(frozen=True)
class GoCall:
    symbol: str
    signature: tuple
    paths: tuple
    descriptor: str


def _lex(text, first_line=1):
    if len(text.encode("utf-8")) > 64 * 1024:
        return None
    tokens, lines, stack, ends = [], [], [], {}
    for match in _LEX.finditer(text):
        token = match[0]
        if not match.lastgroup:
            if token in {'"', "'", "\x60", "/", "\\"} or len(tokens) >= 24000:
                return None
            if token in _CLOSE:
                stack.append((len(tokens), _CLOSE[token]))
            elif token in _CLOSE.values():
                if not stack or stack[-1][1] != token:
                    return None
                start, _ = stack.pop()
                ends[start] = len(tokens)
            tokens.append(token)
            lines.append(first_line)
        first_line += token.count("\n")
    return None if stack else _Go(tuple(tokens), tuple(lines), ends)


def _imports(code):
    if len(code.tokens) < 2 or code.tokens[0] != "package" or not re.fullmatch(_NAME, code.tokens[1]):
        return None
    aliases, paths, explicit = {}, set(), set()
    for index in code.top(2, len(code.tokens)):
        if code.tokens[index] != "import":
            continue
        index += 1
        if index == len(code.tokens):
            return None
        if code.tokens[index] == "(":
            entries = code.tokens[index + 1:code.ends[index]]
        else:
            entries = tuple(token for token, line in zip(code.tokens[index:], code.lines[index:])
                            if line == code.lines[index])
        pending = None
        for token in entries:
            if token == ";":
                if pending is not None:
                    return None
                continue
            if re.fullmatch(_PATH, token):
                path = token[1:-1]
                alias = pending or path.rsplit("/", 1)[-1]
                if path in paths or alias != "_" and alias in aliases:
                    return None
                paths.add(path)
                aliases[alias] = path
                if pending is not None:
                    explicit.add(alias)
                pending = None
            elif pending is None and re.fullmatch(_NAME, token):
                pending = token
            else:
                return None
        if pending is not None:
            return None
    return aliases, explicit


def _import_name(imports, path):
    return next((name for name, value in imports.items() if value == path and name != "_"), None)


def _caller(code, anchor):
    prefix = re.compile(
        rf"func \( (?P<receiver>{_NAME}) \* (?P<type>{_NAME}) \) (?P<method>{_NAME})"
        rf" \( (?P<params>{_PARAM}(?: , {_PARAM})*) \) "
    )
    selected = []
    for index in code.top(0, len(code.tokens)):
        if code.tokens[index] != "func":
            continue
        body = next((i for i in code.top(index + 1, len(code.tokens)) if code.tokens[i] == "{"), None)
        if body is None or code.lines[body] >= anchor["startLine"] or code.lines[code.ends[body]] < anchor["endLine"]:
            continue
        declaration = prefix.match(code.text(index, body))
        if not declaration:
            continue
        params = dict(parameter.split(" ", 1) for parameter in declaration["params"].split(" , "))
        receiver = re.escape(declaration["receiver"])
        pattern = (rf"(?P<result>{_NAME}) , {_NAME} := (?P<alias>{_NAME}) \. (?P<factory>{_NAME})"
                   rf" \( {receiver} \. (?P<conn>{_NAME}) \) \. (?P<rpc>{_NAME})"
                   rf" \( (?P<context>{_NAME}) , & (?P=alias) \. (?P<request>{_NAME})"
                   rf" \{{ (?:{_NAME} : {_NAME}(?: , {_NAME} : {_NAME})*(?: ,)?)? ?\}} \)")
        call = re.match(pattern + r"(?= |$)", code.text(body + 1, code.ends[body]))
        if not call:
            continue
        last = body + len(call[0].split())
        if (code.lines[body + 1] != anchor["startLine"] or code.lines[last] != anchor["endLine"]
                or code.lines[last + 1] == code.lines[last] and code.tokens[last + 1] != ";"
                or call["alias"] in params or call["alias"] == declaration["receiver"]
                or params.get(call["context"]) is None):
            continue
        selected.append((declaration, call, params))
    return selected[0] if len(selected) == 1 else None


def _connection(code, name, field, grpc):
    fields = []
    for index in code.top(0, len(code.tokens)):
        if code.tokens[index:index + 4] == ("type", name, "struct", "{"):
            end = code.ends[index + 3]
            fields.append(code.text(index + 4, end))
    return (len(fields) == 1 and len(re.findall(rf"\b{re.escape(field)}\b", fields[0])) == 1
            and re.search(rf"(?:^| )({re.escape(field)}) \* {re.escape(grpc)} \. ClientConn(?: |$)", fields[0]))


def _stub(code, call, grpc, ctx):
    factory, rpc, request = (re.escape(call[key]) for key in ("factory", "rpc", "request"))
    grpc, ctx = re.escape(grpc), re.escape(ctx)
    # The contiguous region contains only the constant, interface, concrete
    # connection field, constructor, and the complete unary method.
    method = re.fullmatch(
        rf"const \( (?P<full>{_NAME}) = (?P<path>{_PATH}) \) "
        rf"type (?P<interface>{_NAME}) interface \{{ {rpc} {_rpc_signature(ctx, grpc, request, declare=True)} \}} "
        rf"type (?P<client>{_NAME}) struct \{{ (?P<field>{_NAME}) {grpc} \. ClientConnInterface \}} "
        rf"func {factory} \( (?P<conn>{_NAME}) {grpc} \. ClientConnInterface \) (?P=interface) "
        rf"\{{ return & (?P=client) \{{ (?P=conn) \}} \}} "
        rf"func \( (?P<receiver>{_NAME}) \* (?P=client) \) {rpc} {_rpc_signature(ctx, grpc, request)} "
        rf"\{{ (?P<opts>{_NAME}) := append \( \[ \] {grpc} \. CallOption \{{ {grpc} \. StaticMethod \( \) \}} , "
        rf"(?P<variadic>{_NAME}) \.\.\. \) "
        rf"(?P<out>{_NAME}) := new \( (?P=response) \) "
        rf"(?P<err>{_NAME}) := (?P=receiver) \. (?P=field) \. Invoke \( (?P<ctx>{_NAME}) , (?P=full) , "
        rf"(?P<input>{_NAME}) , (?P=out) , (?P=opts) \.\.\. \) "
        rf"if (?P=err) != nil \{{ return nil , (?P=err) \}} return (?P=out) , nil \}}",
        code.text(0, len(code.tokens)))
    if not method or any(method[body] != method[header] for body, header in (
            ("ctx", "mctx"), ("input", "min"), ("variadic", "mopts"))):
        return None
    path = re.fullmatch(rf'"/({_NAME}(?:\.{_NAME})*)\.({_NAME})/({_NAME})"', method["path"])
    if not path or path[3] != call["rpc"]:
        return None
    return *path.groups(), call["request"], method["response"]


def _rpc_signature(ctx, grpc, request, *, declare=False):
    if declare:
        arguments, response = (_NAME, _NAME, _NAME), rf"(?P<response>{_NAME})"
    else:
        arguments, response = tuple(rf"(?P<{name}>{_NAME})" for name in ("mctx", "min", "mopts")), r"(?P=response)"
    context, argument, options = arguments
    return (rf"\( {context} {ctx} \. Context , {argument} \* {request} , "
            rf"{options} \.\.\. {grpc} \. CallOption \) \( \* {response} , error \)")


def _ordinary_go(path, text):
    """Admit ordinary Go files without evaluating a build configuration."""
    return (path.suffix == ".go" and not path.name.startswith((".", "_"))
            and not path.name.endswith("_test.go") and not _BUILD_DIRECTIVE.search(text))


def _header(document):
    marker = re.search(r"(?m)^// source: ([A-Za-z0-9_.-]+\.proto)$", document["text"])
    if not marker or not re.search(r"(?m)^// Code generated by protoc-gen-go-grpc\. DO NOT EDIT\.$", document["text"]):
        return None
    code = _lex(document["text"])
    imports = _imports(code) if code else None
    grpc = _import_name(imports[0], "google.golang.org/grpc") if imports else None
    ctx = _import_name(imports[0], "context") if imports else None
    if grpc and ctx:
        return code.tokens[1], grpc, ctx, marker[1]
    return None


def _top_level_region(full, header, region, body):
    """Check that the cited fragment is executable at file scope in the pinned blob."""
    lines = full.split("\n")
    for item in (header, region):
        if "\n".join(lines[item["startLine"] - 1:item["endLine"]]) != item["text"]:
            return False
    code = _lex(full)
    if (code is None or not _ordinary_go(PurePosixPath(header["path"]), full)
            or _imports(code) != _imports(_lex(header["text"]))):
        return False
    starts = [index for index in code.top(0, len(code.tokens))
              if code.lines[index] == region["startLine"] and code.tokens[index] == "const"]
    if len(starts) != 1:
        return False
    start, = starts
    end = start + len(body.tokens)
    return (code.tokens[start:end] == body.tokens and code.lines[end - 1] == region["endLine"]
            and (end == len(code.tokens) or code.lines[end] > region["endLine"]))


def invocation(documents, anchor, paths, *, read_source=None):
    """Match an actual first-statement call to a generated stub from its local module."""
    if anchor["startLine"] is None:
        return None
    caller_path = PurePosixPath(anchor["path"])
    whole = [item for item in documents if item["path"] == anchor["path"] and item["startLine"] is None]
    if (len(whole) != 1 or not _ordinary_go(caller_path, whole[0]["text"])
            or "\n".join(whole[0]["text"].split("\n")[anchor["startLine"] - 1:anchor["endLine"]]) != anchor["text"]
            or not (code := _lex(whole[0]["text"]))):
        return None
    caller = _caller(code, anchor)
    imported_packages = _imports(code)
    if not caller or not imported_packages:
        return None
    imports, explicit = imported_packages
    declaration, call, params = caller
    if (call["alias"] not in imports or not (grpc := _import_name(imports, "google.golang.org/grpc"))
            or not _connection(code, declaration["type"], call["conn"], grpc)
            or not (ctx := _import_name(imports, "context")) or params[call["context"]] != f"{ctx} . Context"):
        return None
    manifests = [path / "go.mod" for path in caller_path.parents if (path / "go.mod").as_posix() in paths]
    if not manifests or any((path / "go.work").as_posix() in paths for path in caller_path.parents):
        return None
    manifest_path = manifests[0]
    manifest = [item["text"] for item in documents if item["path"] == manifest_path.as_posix()
                and item["startLine"] is None]
    if len(manifest) != 1 or re.search(r"(?m)^\s*replace\b", manifest[0]):
        return None
    module = re.findall(r"(?m)^\s*module[ \t]+([A-Za-z0-9_./-]+)[ \t]*$", manifest[0])
    imported = imports[call["alias"]]
    if len(module) != 1 or not imported.startswith(module[0] + "/"):
        return None
    parts = imported[len(module[0]) + 1:].split("/")
    if any(part in {"", ".", ".."} for part in parts):
        return None
    package = manifest_path.parent.joinpath(*parts)
    if any((folder / "go.mod").as_posix() in paths or (folder / "go.work").as_posix() in paths
           for folder in (package, *package.parents) if manifest_path.parent in folder.parents):
        return None
    matches = []
    for header in documents:
        stub = PurePosixPath(header["path"])
        if (stub.parent != package or header["startLine"] != 1 or not _ordinary_go(stub, header["text"])
                or not (info := _header(header))):
            continue
        package_name, stub_grpc, stub_ctx, descriptor = info
        if call["alias"] not in explicit and call["alias"] != package_name:
            continue
        for region in documents:
            if (region["path"] == header["path"] and region["startLine"] is not None
                    and region["startLine"] > header["endLine"] and (body := _lex(region["text"]))
                    and (signature := _stub(body, call, stub_grpc, stub_ctx))
                    and (read_source is None or _top_level_region(read_source(header["path"]), header, region, body))):
                matches.append((signature, header["path"], descriptor))
    if len(matches) == 1:
        signature, stub, descriptor = matches[0]
        return GoCall(f"{declaration['type']}.{declaration['method']}", signature,
                      (anchor["path"], manifest_path.as_posix(), stub), descriptor)
    return None


def _function(code, name):
    matches = []
    for index in code.top(0, len(code.tokens)):
        if code.tokens[index:index + 3] != ("func", name, "("):
            continue
        params = code.ends[index + 2]
        body = params + 1
        if body < len(code.tokens) and code.tokens[body] == "{":
            matches.append((code.text(index + 3, params), body, code.ends[body]))
    return matches[0] if len(matches) == 1 else None


def _direct_statements(code, first, end):
    current = []
    last = None
    for index in code.top(first, end):
        token = code.tokens[index]
        if current and (token == ";" or code.lines[index] != last):
            yield " ".join(current)
            current = []
        if token != ";":
            stop = code.ends.get(index, index)
            current.append(code.text(index, stop + 1))
            last = code.lines[stop]
    if current:
        yield " ".join(current)


def _environment_loader(code, name, os_package):
    function = _function(code, name)
    if not function:
        return False
    parameters, body, end = function
    args = re.fullmatch(rf"({_NAME}) \* string , ({_NAME}) string", parameters)
    if not args or os_package in args.groups():
        return False
    target, key = map(re.escape, args.groups())
    expression = re.fullmatch(
        rf'(?P<value>{_NAME}) := {re.escape(os_package)} \. Getenv \( {key} \) '
        rf'if (?P=value) = = "" \{{ panic \( (?:{key}|{_NAME} \. Sprintf \( "[^"]*" , {key} \))'
        rf' \) \}} \* {target} = (?P=value)',
        code.text(body + 1, end),
    )
    if not expression or expression["value"] in args.groups():
        return False
    statements = tuple(_direct_statements(code, body + 1, end))
    return (len(statements) == 3 and not re.search(r"\b(?:return|goto|func|recover)\b", statements[1]))


def _grpc_constructor(code, name, imports, grpc, context):
    function = _function(code, name)
    if not function:
        return False
    parameters, body, end = function
    args = re.fullmatch(rf"({_NAME}) {context} \. Context , ({_NAME}) \* \* {grpc} \. ClientConn , ({_NAME}) string",
                        parameters)
    if not args or len(set(args.groups())) != len(args.groups()) or any(item in imports for item in args.groups()):
        return False
    ctx, connection, address = map(re.escape, args.groups())
    statements = tuple(_direct_statements(code, body + 1, end))
    if len(statements) not in (3, 5) or not (error := re.fullmatch(rf"var ({_NAME}) error", statements[0])):
        return False
    err = re.escape(error[1])
    if error[1] in imports or error[1] in args.groups():
        return False
    if len(statements) == 5:
        time = _import_name(imports, "time")
        timeout = re.fullmatch(rf"_ , ({_NAME}) := {context} \. WithTimeout \( {ctx} , {time} \. Second \* [1-9] \)",
                               statements[1]) if time else None
        if not timeout or timeout[1] in {*imports, *args.groups(), error[1]} or (
            statements[2] != f"defer {timeout[1]} ( )"
        ):
            return False
    insecure = _import_name(imports, "google.golang.org/grpc/credentials/insecure")
    stats = _import_name(imports, "go.opentelemetry.io/contrib/instrumentation/google.golang.org/grpc/otelgrpc")
    options = ""
    if insecure:
        options += rf"(?: , {grpc} \. WithTransportCredentials \( {insecure} \. NewCredentials \( \) \))?"
    if stats:
        options += rf"(?: , {grpc} \. WithStatsHandler \( {stats} \. NewClientHandler \( \) \))?"
    if not re.fullmatch(rf"\* {connection} , {err} = {grpc} \. NewClient \( {address}{options} \)", statements[-2]):
        return False
    errors = _import_name(imports, "github.com/pkg/errors")
    failure = rf"if {err} != nil \{{ panic \( {err} \) \}}"
    wrapped = rf'if {err} != nil \{{ panic \( {errors} \. Wrapf \( {err} , "[^"]*" , {address} \) \) \}}'
    return bool(re.fullmatch(failure, statements[-1]) or errors and re.fullmatch(wrapped, statements[-1]))


def connection_environment(text, anchor, symbol, paths):
    """Recheck the verified caller and prove its single file-local connection initializer."""
    path = PurePosixPath(anchor["path"])
    if not _ordinary_go(path, text) or not (code := _lex(text)) or code.tokens[:2] != ("package", "main"):
        return None
    if (any(other != path and other.parent == path.parent and other.suffix == ".go" and
            not other.name.endswith("_test.go") for other in map(PurePosixPath, paths))
            or code.tokens.count("new") != 1 or code.tokens.count("panic") != 2):
        return None
    if anchor["startLine"] is None or not (matched := _caller(code, anchor)):
        return None
    declaration, call, _ = matched
    if symbol != f"{declaration['type']}.{declaration['method']}" or not (imports := _imports(code)):
        return None
    aliases = imports[0]
    packages = [_import_name(aliases, name) for name in ("os", "context", "google.golang.org/grpc")]
    main = _function(code, "main")
    if not all(packages) or not main or main[0] or "panic" in aliases:
        return None
    os_package, context, grpc = packages
    if any(code.tokens[index:index + 3] in {
        (os_package, ".", "Setenv"), (os_package, ".", "Unsetenv"), (os_package, ".", "Clearenv"),
    } for index in range(len(code.tokens))):
        return None
    statements = tuple(_direct_statements(code, main[1] + 1, main[2]))
    connection = call["conn"]
    if not _connection(code, declaration["type"], connection, grpc) or code.tokens.count(connection) != 3:
        return None
    for index, statement in enumerate(statements):
        create = re.fullmatch(rf"({_NAME}) := new \( {declaration['type']} \)", statement)
        if not create:
            continue
        receiver = re.escape(create[1])
        connect = re.compile(rf"({_NAME}) \( ({_NAME}) , & {receiver} \. {connection} , {receiver} \. ({_NAME}) \)")
        uses = [match for row in statements[index + 1:] if (match := connect.fullmatch(row))]
        if len(uses) != 1:
            continue
        use, = uses
        connected = statements.index(use[0])
        address = use[3]
        load = re.compile(rf'({_NAME}) \( & {receiver} \. {address} , "([A-Za-z_][A-Za-z0-9_]*)" \)')
        initialized = statements[index + 1:connected]
        loads = [match for row in initialized if (match := load.fullmatch(row))]
        if len(loads) != 1 or code.tokens.count(address) != 3:
            continue
        loader, constructor = loads[0][1], use[1]
        load_row = rf'{loader} \( & {receiver} \. {_NAME} , "[A-Za-z_][A-Za-z0-9_]*" \)'
        connect_row = rf"{constructor} \( {use[2]} , & {receiver} \. {_NAME} , {receiver} \. {_NAME} \)"
        register = rf"{call['alias']} \. Register{_NAME}Server \( {_NAME} , {receiver} \)"
        report = rf'{_NAME} \. Infof \( "[^"]*" , {receiver} \)'
        after = statements[connected + 1:]
        boundary = next((i for i, row in enumerate(after) if re.fullmatch(register, row)), None)
        if (any(not re.fullmatch(rf"{load_row}|{connect_row}", row) for row in initialized)
                or any(re.search(rf"\b(?:{loader}|{constructor}|{call['alias']})\b", row)
                       for row in statements[:index])
                or boundary is None or sum(bool(re.fullmatch(register, row)) for row in after) != 1
                or any(re.search(r"\b(?:return|goto)\b|\. (?:Exit|Fatal|Fatalf|Fatalln) \(", row)
                       for row in statements[:index])
                or any(re.match(r"^(?:return|goto)\b|^\w+ \. (?:Exit|Fatal|Fatalf|Fatalln) \(", row)
                       for row in after[:boundary])
                or any(re.search(rf"\b{receiver}\b", row) and not re.fullmatch(rf"{register}|{report}", row)
                       for row in after)
                or not _environment_loader(code, loader, os_package)
                or not _grpc_constructor(code, constructor, aliases, grpc, context)):
            continue
        return loads[0][2]
    return None
