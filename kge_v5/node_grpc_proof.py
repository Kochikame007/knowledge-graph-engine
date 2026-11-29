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


@dataclass(frozen=True)
class _Code:
    tokens: tuple
    lines: tuple
    ends: dict
    breaks_before: frozenset

    def top(self, start, stop):
        while start < stop:
            yield start
            start = self.ends.get(start, start) + 1

    def text(self, start, stop):
        return " ".join(self.tokens[start:stop])

    def direct(self, pattern, start, stop):
        return [match for index in self.top(start, stop)
                if (match := re.match(pattern, self.text(index, stop)))]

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
    return None if delimiters else _Code(tuple(tokens), tuple(lines), ends, frozenset(breaks_before))


def _one(values):
    return values[0] if len(values) == 1 else None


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


def _require(code, module):
    pattern = rf"""const ({_NAME}) = require \( (?:'{re.escape(module)}'|"{re.escape(module)}") \) ;"""
    if sum(token in {f"'{module}'", f'"{module}"'} for token in code.tokens) != 1:
        return None
    match = _one(code.direct(pattern, 0, len(code.tokens)))
    return re.escape(match[1]) if match else None


def _methods(code, class_name):
    methods = {}
    class_starts = [index + 2 for index in code.top(0, len(code.tokens))
                    if code.tokens[index:index + 3] == ("class", class_name, "{")]
    opening = _one(class_starts)
    if opening is None:
        return {}
    index = opening + 1
    while index < code.ends[opening]:
        is_static = code.tokens[index] == "static"
        name_index = index + is_static
        if name_index + 1 >= code.ends[opening]:
            return {}
        name, delimiter = code.tokens[name_index:name_index + 2]
        args = name_index + 1
        if not re.fullmatch(_NAME, name) or delimiter != "(" or name in methods:
            return {}
        body = code.ends[args] + 1
        if body >= code.ends[opening] or code.tokens[body] != "{":
            return {}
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
    path_alias = _require(code, "path")
    spellings = {quote + name + quote for quote in ("'", '"') for name in (module, module + ".js")}
    if sum(token in spellings for token in code.tokens) != 1:
        return None
    aliases = [_require(code, spelling) for spelling in (module, module + ".js")]
    server_alias = _one([alias for alias in aliases if alias])
    if not path_alias or not server_alias or code.uses(path_alias) != 2 or code.uses(server_alias) != 2:
        return None
    roots = code.direct(rf"const ({_NAME}) = {path_alias} \. join \( __dirname , ({_LITERAL}) \) ;",
                        0, len(code.tokens))
    matches = []
    for root in roots:
        start = (rf"const ({_NAME}) = new {server_alias} \( {re.escape(root[1])}(?: , {_NAME})? \) ; "
                 rf"\1 \. listen \( \) ;")
        if code.uses(re.escape(root[1])) == 2:
            matches.extend(_relative(root[2]) for call in code.direct(start, 0, len(code.tokens))
                           if code.uses(re.escape(call[1])) == 2)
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
    methods = _methods(code, class_name)
    method = methods.get(handler)
    if not method or not method[4] or method[3] != (anchor["startLine"], anchor["endLine"]):
        return None
    if "listen" not in methods or methods["listen"][4]:
        return None
    exports = [match for index in code.top(0, len(code.tokens))
               if (index == 0 or code.tokens[index - 1] in {";", "}"})
               and (match := re.match(rf"module \. exports = ({_NAME}) ;",
                                      code.text(index, len(code.tokens))))]
    if (len(exports) != 1 or exports[0][1] != class_name or code.tokens.count("exports") != 1
            or code.uses("module") != 1):
        return None
    path_alias, grpc, loader = (_require(code, name) for name in ("path", "@grpc/grpc-js", "@grpc/proto-loader"))
    if not all((path_alias, grpc, loader)) or code.uses(loader) != 2:
        return None
    mapped = _registration(code, methods, class_name, attrs["namespace"], attrs["name"], attrs["operation"],
                           path_alias, grpc)
    if not mapped:
        return None
    (load, literal), handlers, slots, class_uses = mapped
    label = re.escape(class_name)
    if default := re.search(rf" = {label} \. ({_NAME})$", methods["constructor"][0]):
        if default[1] in methods or default[1] == "prototype":
            return None
        class_uses += 1
        initializers = code.direct(rf"{label} \. {re.escape(default[1])} = (?:[0-9]+|{_LITERAL}|"
                                   rf"process \. env \. {_NAME}) ;", 0, len(code.tokens))
        if len(initializers) > 1:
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
