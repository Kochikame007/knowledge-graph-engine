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
    proof = _prove_get(path, source, target_path=target_path)
    return proof[1:] if proof else None


def prove_get_occurrence(path, source, call_lines):
    """Derive a route and owner from one exactly selected pinned call range."""
    return _prove_get(path, source, call_lines=call_lines)


def enumerate_get_occurrences(path, source):
    """Enumerate the native proof subset in source order."""
    return tuple(_get_proofs(path, source))


def _prove_get(path, source, *, target_path=None, call_lines=None):
    return next(_get_proofs(path, source, target_path=target_path, call_lines=call_lines), None)


def _get_proofs(path, source, *, target_path=None, call_lines=None):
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
    by_range = {}
    route_counts = {}
    for row in candidates:
        span = tuple(row["sourceSpans"][-1])
        by_range.setdefault(span, []).append(row)
        if row["method"] == "GET":
            route_counts[row["path"]] = route_counts.get(row["path"], 0) + 1
    for method in _METHOD.finditer(code, service.end(), class_end):
        prefix = code[service.end():method.start()]
        if prefix.count("{") != prefix.count("}"):
            continue
        first = code.count("\n", 0, method.start("call")) + 1
        last = code.count("\n", 0, method.end("call")) + 1
        rows = [row for row in by_range.get((first, last), ())
                if target_path is None or row["method"] == "GET" and row["path"] == target_path]
        if (len(rows) != 1 or rows[0]["method"] != "GET" or route_counts[rows[0]["path"]] != 1
                or call_lines is not None and call_lines != (first, last)
                or re.search(rf"\bthis\.(?:{re.escape(method['receiver'])}|{re.escape(method['field'])})"
                             r"\s*(?:(?:\+|-|\*|/|\?\?|\|\||&&)?=(?!=)|\+\+|--)", code)):
            continue
        member_starts = re.findall(rf"(?m)^[ \t]*(?:(?:private|public|protected|static)[ \t]+)*"
                                   rf"{re.escape(method['member'])}[ \t]*\(", code)
        if len(member_starts) == 1:
            method_line = code.count("\n", 0, method.start()) + 1
            yield rows[0]["path"], f"{service[1]}.{method['member']}", (method_line, last), (first, last)
