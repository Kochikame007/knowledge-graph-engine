"""Extract a bounded subset of declared Angular HTTP client references."""

import hashlib
import posixpath
import re
from pathlib import PurePosixPath
from urllib.parse import urlsplit


_NAME = r"[A-Za-z_$][\w$]*"
_PATH = re.compile(r"[A-Za-z0-9._~-]+(?:/[A-Za-z0-9._~-]+)*")


def _base(value):
    try:
        url = urlsplit(value)
        port = url.port
        if (url.scheme in {"http", "https"} and url.hostname and url.username is None and not url.query
                and not url.fragment and not any(char.isspace() for char in value) and url.path.endswith("/")
                and (port is None or port > 0)
                and (not url.path.strip("/") or _PATH.fullmatch(url.path.strip("/")))):
            return url.scheme + "://" + url.netloc.lower() + url.path
    except ValueError:
        pass
    return None


def parse(path, text, code):
    environment = re.search(r"(?m)^\s*(export\s+const\s+environment\s*=\s*\{)([^{}]*)\}", text)
    if environment and code[environment.start(1):environment.end(1)] == environment[1]:
        return [{"kind": "api.angular-base", "key": match[1], "value": base}
                for match in re.finditer(rf"""(?m)^\s*({_NAME})\s*:\s*(['"])([^'"\\\r\n]+)\2\s*,?\s*$""",
                                         environment[2])
                if (base := _base(match[3]))], 0
    http_import = re.search(r"""(?m)^\s*(import\s*\{\s*HttpClient\s*\}\s*from)\s*['"]@angular/common/http['"]""", text)
    if http_import is None or code[http_import.start(1):http_import.end(1)] != http_import[1]:
        return [], 0
    imported = [match[2] for match in re.finditer(
        r"""(?m)^\s*(import\s*\{\s*environment\s*\}\s*from)\s*['"](\.[^'"\\\r\n]+)['"]""", text)
                if code[match.start(1):match.end(1)] == match[1]]
    receivers = re.findall(rf"(?m)^\s*private\s+(?:readonly\s+)?({_NAME})\s*=\s*inject\(HttpClient\)\s*;", code)
    if len(imported) != 1 or len(receivers) != 1:
        return [], 1
    module = posixpath.normpath(posixpath.join(path.parent.as_posix(), imported[0]))
    if module == ".." or module.startswith("../") or module.startswith("/"):
        return [], 1
    if not module.endswith(".ts"):
        module += ".ts"
    fields = {}
    for match in re.finditer(rf"""(?m)^\s*(?:readonly\s+)?({_NAME})\s*=\s*environment\.({_NAME})
                                    \s*\+\s*(['"])([^'"\\\r\n]+)\3\s*;""", text, re.VERBOSE):
        field, key, _, route = match.groups()
        if code[match.start(1):match.start(3)] != text[match.start(1):match.start(3)]:
            continue
        assignments = re.findall(rf"(?m)^\s*(?:this\.)?{re.escape(field)}\s*(?:\+?=)(?!=)", code)
        if len(assignments) == 1 and _PATH.fullmatch(route):
            statement = text.count("\n", 0, match.start(1)) + 1
            fields[field] = (key, route, statement)
    facts, unresolved = [], 0
    for call in re.finditer(rf"\bthis\.{re.escape(receivers[0])}\s*\.\s*(get|post|put|patch|delete|head|options)"
                            r"(?:<[^<>\n]+>)?\s*\(", code):
        argument = re.match(rf"""\s*this\.({_NAME})(?:\s*\+\s*['"]/['"]\s*\+\s*({_NAME}))?\s*[,)]""",
                            text[call.end():])
        if not argument or argument[1] not in fields:
            unresolved += 1
            continue
        key, route, statement = fields[argument[1]]
        tail = f"/{{{argument[2]}}}" if argument[2] else ""
        facts.append({"kind": "api.angular-reference", "environment": module, "key": key,
                      "method": call[1].upper(), "path": "/" + route + tail,
                      "sourceSpans": [[statement, statement], [text.count("\n", 0, call.start()) + 1,
                                       text.count("\n", 0, call.end() + argument.end()) + 1]]})
    return facts, unresolved


def join_references(candidates, evidence):
    bases = {}
    replacements = {}
    workspaces = {}
    consumers = []
    for fact in candidates:
        kind = fact["kind"]
        if kind not in {"api.angular-base", "api.angular-reference",
                        "build.angular-replacement", "build.angular-workspace"}:
            continue
        file = evidence[fact["evidenceIds"][0]]["path"]
        if kind == "api.angular-base":
            bases.setdefault((file, fact["key"]), []).append(fact)
        elif kind == "build.angular-replacement":
            root = PurePosixPath(file).parent
            original, alternate = (str(root / fact[field]) for field in ("original", "alternate"))
            replacements.setdefault(original, {})[alternate] = fact
        elif kind == "build.angular-workspace":
            workspaces[PurePosixPath(file).parent] = fact
        else:
            consumers.append((file, fact))
    references, unresolved = [], set()
    for source, candidate in consumers:
        origin = candidate["environment"]
        variants = replacements.get(origin, {})
        root = next((directory for directory in PurePosixPath(source).parents if directory in workspaces), None)
        declared = [bases.get((path, candidate["key"]), []) for path in (origin, *variants)]
        if (root is None or not all(PurePosixPath(path).is_relative_to(root) for path in (origin, *variants))
                or any(len(base) != 1 for base in declared)
                or len({base[0]["value"] for base in declared}) != 1):
            unresolved.add(source)
            continue
        destination = declared[0][0]["value"]
        citations = set(candidate["evidenceIds"]) | set(workspaces[root]["evidenceIds"])
        for fact in [*(base[0] for base in declared), *variants.values()]:
            citations.update(fact["evidenceIds"])
        references.append({"kind": "api.reference", "method": candidate["method"], "path": candidate["path"],
                           "serviceKey": "http-" + hashlib.sha256(destination.encode()).hexdigest(),
                           "angularHttp": True, "evidenceIds": sorted(citations)})
    return references, unresolved
