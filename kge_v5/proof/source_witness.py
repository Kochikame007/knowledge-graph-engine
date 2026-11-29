"""Deterministic checks on explicit source declarations cited by independent witnesses."""

from dataclasses import dataclass
from pathlib import PurePosixPath
import re

from kge_v5.proof.go_grpc_proof import invocation
from kge_v5.proof.node_grpc_proof import registration


KINDS = frozenset({"interface", "schema", "operation", "implementation", "reference", "invoke"})
_HEADS = {"interface": {"interface", "service", "contract"}, "schema": {"message", "record", "struct"}}
_METHODS = {"operation", "rpc", "method", "fn"}
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*")
_PROTO_SCALARS = frozenset("double float int32 int64 uint32 uint64 sint32 sint64 fixed32 fixed64 "
                           "sfixed32 sfixed64 bool string bytes".split())
_PROTO_FIELD = re.compile(r"(?:(?:optional|required|repeated) )?([A-Za-z_][\w]*) [A-Za-z_][\w]*"
                          r" = [1-9][0-9]*(?: \[ .+ \])?")
_TOKEN = re.compile(r'''(?P<comment>//[^\n]*|/\*[\s\S]*?\*/)|
    (?P<string>"(?:\\[^\n]|[^"\\\n])*"|'(?:\\[^\n]|[^'\\\n])*')|
    (?P<name>[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)|->|
    (?P<unsupported>["'`\#]|/\*|\*/)|[^\s]''', re.VERBOSE)
_CLOSE = {"(": ")", "[": "]", "{": "}"}


@dataclass(frozen=True)
class _Statement:
    head: tuple
    line: int
    end_line: int
    body: tuple | None
    closing_line: int


@dataclass(frozen=True)
class _Source:
    evidence_id: str
    path: str
    namespace: str
    imports: frozenset
    statements: tuple


def _tokens(text):
    if len(text.encode("utf-8")) > 64 * 1024:
        return ()
    tokens = []
    prior, line = 0, 1
    for match in _TOKEN.finditer(text):
        if (match.lastgroup == "unsupported" or len(tokens) >= 8192
                or match[0].startswith("/*") and "/*" in match[0][2:]):
            return ()
        line += text.count("\n", prior, match.start())
        if match.lastgroup != "comment":
            tokens.append((match[0], line))
        line += match[0].count("\n")
        prior = match.end()
    return tuple(tokens)


def _statements(tokens):
    # Match delimiters once, skipping nested groups when splitting direct statements.
    stack, ends = [], {}
    for index, (token, _) in enumerate(tokens):
        if token in _CLOSE:
            stack.append((index, _CLOSE[token]))
        elif token in _CLOSE.values():
            if not stack or stack[-1][1] != token:
                return ()
            first, _ = stack.pop()
            ends[first] = index
    if stack:
        return ()
    statements = []
    first = index = 0
    while index < len(tokens):
        token, line = tokens[index]
        if token in {";", "{"}:
            last = ends[index] if token == "{" else index
            if first < index:
                statements.append(_Statement(tuple(value for value, _ in tokens[first:index]), tokens[first][1],
                                             line, tokens[index + 1:last] if token == "{" else None, tokens[last][1]))
            index = first = last + 1
        else:
            index = ends.get(index, index) + 1
    return tuple(statements)


def _source(document):
    statements = _statements(_tokens(document["text"]))
    scopes = [row.head[1] for row in statements if row.head[0] in {"package", "namespace"}
              and len(row.head) == 2 and row.body is None and _NAME.fullmatch(row.head[1])]
    if len(scopes) != 1:
        return None
    imports = set()
    for row in statements:
        if len(row.head) != 2 or row.head[0] not in {"import", "include"} or row.body is not None:
            continue
        literal = row.head[1]
        if re.fullmatch(r'''["'][A-Za-z0-9_.\-/]+["']''', literal):
            relative = PurePosixPath(literal[1:-1])
            if relative.parts and not relative.is_absolute() and ".." not in relative.parts:
                imports.add((PurePosixPath(document["path"]).parent / relative).as_posix())
    return _Source(document["evidenceId"], document["path"], scopes[0], frozenset(imports), statements)


def _signature(row):
    head = row.head
    if len(head) < 7 or head[0] not in _METHODS or head[2] != "(" or head[4] != ")":
        return None
    if len(head) == 9 and head[5:7] == ("returns", "(") and head[8] == ")":
        result = head[7]
    elif len(head) == 7 and head[5] in {"->", ":"}:
        result = head[6]
    else:
        return None
    names = (head[1], head[3], result)
    return names if all(_NAME.fullmatch(name) for name in names) else None


def _grpc_messages(source, names):
    """Check the local message definitions reachable through regular Protobuf fields."""
    pending, schemas = list(names), {}
    while pending:
        name = pending.pop()
        if name in schemas:
            continue
        head = ("message", name)
        declarations = [row for row in source.statements if row.head[:2] == head]
        if len(declarations) != 1 or declarations[0].head != head or declarations[0].body is None:
            return None
        body = declarations[0].body
        fields = _statements(body)
        tokens = tuple(token for token, _ in body)
        if tuple(token for row in fields for token in (*row.head, ";")) != tokens:
            return None
        schemas[name] = tokens
        for field in fields:
            match = _PROTO_FIELD.fullmatch(" ".join(field.head))
            if not match:
                return None
            if match[1] not in _PROTO_SCALARS:
                pending.append(match[1])
    return tuple(sorted(schemas.items()))


class SourceProof:
    """Check bounded declarations of any format without executing source or inferring runtime behavior."""

    def __init__(self, documents, *, paths=None, read_source=None):
        self.documents = {item["evidenceId"]: item for item in documents}
        self.paths = set(paths) if paths is not None else {item["path"] for item in self.documents.values()}
        self.read_source = read_source
        self.sources = [source for item in self.documents.values() if item["startLine"] is None
                        and (source := _source(item)) is not None]

    def _declarations(self, namespace, name, kind):
        return [(source, row) for source in self.sources if source.namespace == namespace for row in source.statements
                if row.body is not None and len(row.head) >= 2 and row.head[0] in _HEADS[kind] and row.head[1] == name]

    def _grpc_signature(self, witness, path):
        if PurePosixPath(path).suffix != ".proto":
            return None
        attrs = witness["attributes"]
        citations = set(witness["evidenceIds"])
        sources = [source for source in self.sources if source.path == path and source.namespace == attrs["namespace"]
                   and source.evidence_id in citations]
        if len(sources) != 1:
            return None
        source, = sources
        service_head = ("service", attrs["name"])
        services = [row for row in source.statements if row.head[:2] == service_head]
        if len(services) != 1 or services[0].head != service_head or services[0].body is None:
            return None
        service, = services
        syntax = [row.head for row in source.statements if row.head[0] == "syntax"]
        rpcs = [row for row in _statements(service.body) if row.head[:2] == ("rpc", attrs["operation"])]
        if (len(rpcs) != 1 or len(rpcs[0].head) != 9 or not (signature := _signature(rpcs[0]))
                or len(syntax) != 1 or len(syntax[0]) != 3 or syntax[0][1] != "="
                or not re.fullmatch(r"""["']proto[23]["']""", syntax[0][2])):
            return None
        schemas = _grpc_messages(source, signature[1:])
        if schemas is not None:
            return attrs["namespace"], attrs["name"], signature, syntax[0][2][1:-1], schemas
        return None

    def grpc_implementation(self, witness):
        anchor = self.documents[witness["anchorEvidenceId"]]
        if anchor["startLine"] is None or PurePosixPath(anchor["path"]).suffix != ".js":
            return None
        documents = [self.documents[key] for key in witness["evidenceIds"]]
        if path := registration(documents, anchor, witness["attributes"]):
            if signature := self._grpc_signature(witness, path):
                return path, signature
        return None

    def grpc_target(self, local, witness):
        path = self.documents[witness["anchorEvidenceId"]]["path"]
        return path != local[0] and self._grpc_signature(witness, path) == local[1]

    def grpc_consumer(self, witness):
        attrs = witness["attributes"]
        if attrs.get("protocol") != "rpc" or attrs["version"] or witness["occurrence"] != 0:
            return None
        documents = [self.documents[key] for key in witness["evidenceIds"]]
        call = invocation(documents, self.documents[witness["anchorEvidenceId"]], self.paths,
                          read_source=self.read_source)
        if call is None:
            return None
        namespace, service, method, _, _ = call.signature
        if ((namespace, service, method) != (attrs["namespace"], attrs["name"], attrs["operation"])
                or attrs["serviceKey"] != f"{namespace}.{service}" or attrs.get("symbol", call.symbol) != call.symbol):
            return None
        return call

    def grpc_consumer_target(self, call, operation):
        path = self.documents[operation["anchorEvidenceId"]]["path"]
        if PurePosixPath(path).name != call.descriptor or not (signature := self._grpc_signature(operation, path)):
            return False
        namespace, service, rpc, _, _ = signature
        return (namespace, service, *rpc) == call.signature

    def rpc_dependencies(self, witness):
        """Return exact declaration locations already entailed by native RPC proof."""
        if witness["kind"] != "operation" or self.check(witness) is not None:
            return None
        attrs = witness["attributes"]
        service, = self._declarations(attrs["namespace"], attrs["name"], "interface")
        if (service[1].head[0] != "service"
                or PurePosixPath(service[0].path).suffix != ".proto"
                or len([row for row in _statements(service[1].body)
                        if row.head[:2] == ("rpc", attrs["operation"])]) != 1):
            return None
        dependencies = {"interface": service}
        for slot in ("request", "response"):
            schema, = self._declarations(attrs["namespace"], attrs[slot]["name"], "schema")
            if schema[1].head != ("message", attrs[slot]["name"]) or PurePosixPath(schema[0].path).suffix != ".proto":
                return None
            dependencies[slot] = schema
        result = {role: (source.evidence_id, row.line, row.closing_line)
                  for role, (source, row) in dependencies.items()}
        if result["interface"] in (result["request"], result["response"]) or (
                result["request"] == result["response"] and attrs["request"] != attrs["response"]):
            return None
        return result

    def check(self, witness):
        kind, attrs = witness["kind"], witness["attributes"]
        if kind not in KINDS:
            return "UNSUPPORTED_SEMANTIC_INTERPRETATION"
        if kind not in {"reference", "invoke"} and (
                attrs["version"] or "serviceKey" in attrs or witness["occurrence"] != 0):
            return "UNSUPPORTED_SEMANTIC_ATTRIBUTES"
        citations = set(witness["evidenceIds"])
        anchor = self.documents.get(witness["anchorEvidenceId"])
        if anchor is None or anchor["evidenceId"] not in citations or citations - self.documents.keys():
            return "SEMANTIC_OBSERVATION_UNAVAILABLE"
        if kind in {"reference", "invoke"}:
            return None if self.grpc_consumer(witness) else "GRPC_CONSUMER_UNPROVED"
        if kind == "implementation" and self.grpc_implementation(witness):
            return None
        namespace = attrs["namespace"]
        matches = self._declarations(namespace, attrs["name"], "schema" if kind == "schema" else "interface")
        if len(matches) > 1:
            return "AMBIGUOUS_DECLARATION"
        if not matches or matches[0][0].evidence_id not in citations:
            return "DECLARATION_NOT_OBSERVED"
        source, declaration = matches[0]
        if len(declaration.head) != 2:
            return "UNSUPPORTED_SEMANTIC_ATTRIBUTES"
        if kind != "implementation" and source.evidence_id != anchor["evidenceId"]:
            return "SEMANTIC_ANCHOR_MISMATCH"
        if kind in {"interface", "schema"}:
            return None
        operations = [row for row in _statements(declaration.body) if len(row.head) >= 2
                      and row.head[0] in _METHODS and row.head[1] == attrs["operation"]]
        if len(operations) != 1:
            return "AMBIGUOUS_DECLARATION" if operations else "DECLARATION_NOT_OBSERVED"
        signature = _signature(operations[0])
        if signature is None:
            return "UNSUPPORTED_SEMANTIC_ATTRIBUTES"
        if kind == "operation":
            if any(attrs.get(field) != {"name": name, "version": ""}
                   for field, name in zip(("request", "response"), signature[1:], strict=True)):
                return "SEMANTIC_SIGNATURE_MISMATCH"
            for name in signature[1:]:
                types = self._declarations(namespace, name, "schema")
                if len(types) > 1:
                    return "AMBIGUOUS_DECLARATION"
                if not types or types[0][0].evidence_id not in citations or (
                        types[0][0].path != source.path and types[0][0].path not in source.imports):
                    return "MISSING_TYPE_DEFINITION"
            return None
        return self._implementation(namespace, attrs, signature, anchor, citations)

    def _implementation(self, namespace, attrs, signature, anchor, citations):
        class_name, separator, method = attrs["symbol"].partition(".")
        if not separator or method != attrs["operation"] or anchor["startLine"] is None:
            return "IMPLEMENTATION_BINDING_UNESTABLISHED"
        classes = [(source, row) for source in self.sources if source.namespace == namespace
                   for row in source.statements if row.head[:2] == ("class", class_name)]
        if len(classes) > 1:
            return "AMBIGUOUS_DECLARATION"
        if classes:
            source, declaration = classes[0]
            if (source.evidence_id in citations and source.path == anchor["path"] and declaration.body is not None
                    and declaration.head[2:] == ("implements", f"{namespace}.{attrs['name']}")):
                methods = [row for row in _statements(declaration.body) if len(row.head) >= 2
                           and row.head[0] in _METHODS and row.head[1] == method]
                if len(methods) == 1 and _signature(methods[0]) == signature and methods[0].body is not None:
                    if (anchor["startLine"], anchor["endLine"]) == (methods[0].line, methods[0].end_line):
                        return None
        return "IMPLEMENTATION_BINDING_UNESTABLISHED"
