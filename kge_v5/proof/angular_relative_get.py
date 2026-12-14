"""Static proof for a relative GET in a constructor-injected Angular service."""

from dataclasses import dataclass
import re

from kge_v5.acquisition.javascript_declarations import typescript_source_views


_NAME = r"[A-Za-z_][A-Za-z_0-9]*"
_CLASS = re.compile(rf"(?m)^export[ \t]+class[ \t]+(?P<owner>{_NAME})\s*\{{")
_IMPORT = re.compile(r"(?m)^import[ \t]*\{([^{}]*)\}\s*from\s*(['\"])([^'\"]+)\2\s*;")
_CLIENT = re.compile(rf"(?:^|,)\s*(?:private|public|protected)\s+(?:readonly\s+)?(?P<receiver>{_NAME})\s*:\s*HttpClient(?=\s*(?:,|$))")
_GET = re.compile(rf"""(?mx)
    ^[ \t]*(?P<method>(?:public\s+)?(?P<member>{_NAME})\(\s*(?P<param>{_NAME})\s*:\s*(?:string|number)
    (?:\s*,\s*(?P<options>{_NAME})\?\s*:\s*{_NAME})?\s*\)\s*:\s*Observable<(?P<model>{_NAME})>\s*\{{
    \s*return\s+(?P<call>this\.(?P<receiver>{_NAME})\.get<(?P=model)>\(\s*
    `(?P<prefix>(?:/[A-Za-z0-9_-]+)+)/\$\{{(?P=param)\}}`
    (?:\s*,\s*{_NAME}\((?P=options)\))?\s*\))\s*;\s*\}})
""")


@dataclass(frozen=True)
class RelativeGet:
    path: str
    symbol: str
    evidence_spans: tuple[tuple[int, int], ...]


def _closing(code, opening, left, right):
    depth = 1
    for token in re.finditer(f"[{re.escape(left + right)}]", code[opening + 1:]):
        depth += 1 if token[0] == left else -1
        if depth == 0:
            return opening + 1 + token.start()
    return None


def _direct(code, class_body, offset):
    prefix = code[class_body:offset]
    return prefix.count("{") == prefix.count("}")


def prove_relative_get(source, owner, member):
    """Prove one exact member with a literal URL prefix and one bound scalar slot.

    The result describes the source call. Configuration, interceptors and runtime
    routing remain outside the proof.
    """
    text, code = typescript_source_views(source)
    imports = []
    for match in _IMPORT.finditer(text):
        if code[match.start()] != "i":
            continue
        for name in match[1].split(","):
            binding = name.split()
            if binding and binding[-1] == "HttpClient":
                imports.append((match, binding == ["HttpClient"] and match[3] == "@angular/common/http"))
    if len(imports) != 1 or not imports[0][1]:
        return None
    if re.search(r"\b(?:class|interface|const|let|var|type|function)\s+HttpClient\b|\bthis\s*\[", code):
        return None
    classes = list(_CLASS.finditer(code))
    if len(classes) != 1 or classes[0]["owner"] != owner:
        return None
    declaration = classes[0]
    start = declaration.end()
    if not _direct(code, 0, declaration.start()):
        return None
    end = _closing(code, start - 1, "{", "}")
    if end is None:
        return None
    constructors = [match for match in re.compile(r"\bconstructor\s*\(").finditer(code, start, end)
                    if _direct(code, start, match.start())]
    if len(constructors) != 1:
        return None
    parameters = constructors[0].end()
    close = _closing(code, parameters - 1, "(", ")")
    if close is None or close >= end:
        return None
    clients = list(_CLIENT.finditer(code[parameters:close]))
    if len(clients) != 1:
        return None
    client = clients[0]
    receiver = client["receiver"]
    if re.search(rf"\bthis\s*\.\s*{re.escape(receiver)}\s*(?:(?:\?\?|&&|\|\||[+*/%&|^-])?=(?!=)|\+\+|--)", code):
        return None
    members = [match for match in re.compile(rf"(?m)^[ \t]*(?:(?:public|private|protected|static)[ \t]+)*{re.escape(member)}\s*\(")
               .finditer(code, start, end) if _direct(code, start, match.start())]
    matches = [match for match in _GET.finditer(text, start, end)
               if match["member"] == member and match["receiver"] == receiver
               and match["param"] != match["options"] and _direct(code, start, match.start("method"))
               and code[match.start("method")] == match["method"][0] and code[match.start("call")] == "t"]
    if len(members) != 1 or len(matches) != 1:
        return None
    match = matches[0]

    def lines(first, last):
        return text.count("\n", 0, first) + 1, text.count("\n", 0, last) + 1

    spans = (lines(*imports[0][0].span()), lines(declaration.start(), parameters + client.end()),
             lines(*match.span("method")))
    return RelativeGet(f"{match['prefix']}/{{{match['param']}}}", f"{owner}.{member}", spans)
