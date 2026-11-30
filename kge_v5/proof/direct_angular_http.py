"""Bounded declaration proof for a constructor-injected direct Angular GET."""

from dataclasses import dataclass
import re

from kge_v5.acquisition.javascript_declarations import typescript_source_views
from kge_v5.graph.conditional_http import literal_conditions, literal_service_key


_NAME = r"[A-Za-z_$][A-Za-z0-9_$]*"
_IMPORTS = {
    "@angular/common/http": {"HttpClient"},
    "@angular/core": {"Injectable"},
    "rxjs": {"Observable", "throwError"},
}
_IMPORT = re.compile(r"""\s*import\s*\{([^{}]+)\}\s*from\s*(['"])([^'"]+)\2\s*;""")
_HEADER = re.compile(rf"""
    \s*(?:export\s+interface\s+{_NAME}\s*\{{\s*(?:{_NAME}\s*:\s*(?:string|number|boolean)\s*;\s*)+\}}\s*)*
    (?:@Injectable\(\s*\{{\s*providedIn\s*:\s*(?:'root'|"root")\s*,?\s*\}}\s*\)\s*)?
    export\s+class\s+(?P<owner>{_NAME})\s*\{{
""", re.VERBOSE)
_BODY = re.compile(rf"""
    \s*private\s+(?:readonly\s+)?(?P<base>{_NAME})\s*=\s*
      (?P<quote>['"])http://(?P<host>localhost|127\.0\.0\.1):(?P<port>[0-9]{{1,5}})
      (?P<path>(?:/[A-Za-z0-9_-]+)+)(?P=quote)\s*;\s*
    constructor\s*\(\s*private\s+(?:readonly\s+)?(?P<client>{_NAME})\s*:\s*HttpClient\s*\)\s*\{{\s*\}}\s*
    (?:(?P<collection>{_NAME})\s*\(\s*\)\s*:\s*Observable<(?P<element>{_NAME})\[\]>\s*\{{\s*
       return[ \t]+this\.(?P=client)\.get<(?P=element)\[\]>\(this\.(?P=base)\)\s*;\s*\}}\s*)?
    (?P<handler>{_NAME})\s*\(\s*(?P<slot>{_NAME})\s*:\s*string\s*\)\s*:\s*
      Observable<(?P<model>{_NAME})>\s*\{{\s*
    (?:if\s*\(\s*!(?P=slot)\s*\)\s*\{{\s*return[ \t]+throwError\(\s*\(\s*\)\s*=>\s*
       new\s+Error\(\s*(?:'[^'\\\n]*'|"[^"\\\n]*")\s*\)\s*\)\s*;\s*\}}\s*)?
    return[ \t]+(?P<call>this\.(?P=client)\.get<(?P=model)>\(
      `\$\{{this\.(?P=base)\}}/\$\{{(?P=slot)\}}`\))\s*;\s*\}}
    \s*\}}\s*
""", re.VERBOSE)


@dataclass(frozen=True)
class DirectAngularGet:
    path: str
    symbol: str
    host: str
    port: int
    call_line: int

    def fact(self, source_path):
        return {"kind": "call.observed", "method": "GET", "path": self.path, "handler": self.symbol,
                "callSite": f"{source_path}:angular-http:{self.call_line}",
                "serviceKey": literal_service_key(self.host, self.port),
                "directAngularGet": literal_conditions(self.host, self.port)}


def prove_direct_get(source):
    """Prove the entire bounded module so no uninspected code can write the private base."""
    text, _ = typescript_source_views(source)
    if "\\" in text or "[REDACTED]" in text:
        return None
    names = set()
    position = 0
    while match := _IMPORT.match(text, position):
        imported = [name.strip() for name in match[1].split(",")]
        if len(set(imported)) != len(imported) or set(imported) & names or not set(imported) <= _IMPORTS.get(match[3], set()):
            return None
        names.update(imported)
        position = match.end()
    header = _HEADER.match(text, position)
    if (not header or not {"HttpClient", "Observable"} <= names
            or "@Injectable" in header[0] and "Injectable" not in names):
        return None
    body = _BODY.fullmatch(text, header.end())
    if (not body or "$" in body["slot"] or body["port"].startswith("0") or not 0 < int(body["port"]) <= 65535
            or "throwError(" in re.sub(r"\s+", "", body[0]) and "throwError" not in names):
        return None
    members = [body[key] for key in ("base", "client", "handler", "collection") if body[key] is not None]
    if len(set(members)) != len(members) or "constructor" in members or header["owner"] in names:
        return None
    # Interfaces can neither declare the imported authority nor contribute executable code.
    prefix = text[position:header.end()]
    if any(name in names or name == header["owner"] for name in re.findall(r"\binterface\s+(\w+)", prefix)):
        return None
    return DirectAngularGet(f'{body["path"]}/{{{body["slot"]}}}', f'{header["owner"]}.{body["handler"]}',
                            body["host"], int(body["port"]), text.count("\n", 0, body.start("call")) + 1)
