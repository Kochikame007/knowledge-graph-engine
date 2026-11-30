"""Bounded proof of a direct Angular HttpClient GET inside a named service method."""

from pathlib import PurePosixPath
import re

from kge_v5.acquisition.angular import parse
from kge_v5.acquisition.javascript_declarations import typescript_source_views


_NAME = r"[A-Za-z_$][\w$]*"
_CLASS = re.compile(rf"(?m)^export[ \t]+class[ \t]+({_NAME})[ \t]*\{{")
_METHOD = re.compile(rf"""(?mx)
    ^[ \t]*(?P<member>{_NAME})\((?P<argument>{_NAME}):[ \t]*number\)[ \t]*:
        [ \t]*Observable<(?P<model>{_NAME})>[ \t]*\{{[ \t]*\n
    [ \t]*return[ \t]+(?P<call>this\.(?P<receiver>{_NAME})\s*\.get<(?P=model)>\(
        this\.(?P<field>{_NAME})[ \t]*\+[ \t]+\+[ \t]*(?P=argument)\))
    (?:\s*\.pipe\(catchError\(this\.{_NAME}\([ \t]+,[ \t]*\{{\}}[ \t]+as[ \t]+(?P=model)\)\)\))?
    [ \t]*;[ \t]*\n[ \t]*\}}
""")


def prove_get_method(path, source, target_path):
    """Return the unique enclosing method and call range for an existing GET reference."""
    text, code = typescript_source_views(source)
    imports = re.findall(r"(?m)^import\s+\{([^}\n]*)\}\s+from\s+['\"]@angular/core['\"];", text)
    if ("`" in text or any(token in code for token in ("\\", "/", "'", '"'))
            or re.search(r"\bthis\s*\[", code)
            or sum(name.strip() == "inject" for names in imports for name in names.split(",")) != 1):
        return None
    classes = list(_CLASS.finditer(code))
    if len(classes) != 1:
        return None
    service, = classes
    before = code[:service.start()]
    if before.count("{") != before.count("}"):
        return None
    depth = 1
    for token in re.finditer(r"[{}]", code[service.end():]):
        depth += 1 if token[0] == "{" else -1
        if depth == 0:
            class_end = service.end() + token.start()
            break
    else:
        return None
    candidates, _ = parse(PurePosixPath(path), text, code)
    ranges = [row["sourceSpans"][-1] for row in candidates
              if row.get("method") == "GET" and row.get("path") == target_path]
    if len(ranges) != 1:
        return None
    first, last = ranges[0]
    for method in _METHOD.finditer(code, service.end(), class_end):
        prefix = code[service.end():method.start()]
        if prefix.count("{") != prefix.count("}"):
            continue
        if (code.count("\n", 0, method.start("call")) + 1 != first
                or code.count("\n", 0, method.end("call")) + 1 != last
                or re.search(rf"\bthis\.(?:{re.escape(method['receiver'])}|{re.escape(method['field'])})"
                             r"\s*(?:(?:\+|-|\*|/|\?\?|\|\||&&)?=(?!=)|\+\+|--)", code)):
            continue
        member_starts = re.findall(rf"(?m)^[ \t]*(?:(?:private|public|protected|static)[ \t]+)*"
                                   rf"{re.escape(method['member'])}[ \t]*\(", code)
        if len(member_starts) == 1:
            method_line = code.count("\n", 0, method.start()) + 1
            return f"{service[1]}.{method['member']}", (method_line, last), (first, last)
    return None
