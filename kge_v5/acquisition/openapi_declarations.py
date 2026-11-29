"""Static OpenAPI contract declarations and their local source ranges."""

import json
import re

from kge_v5.acquisition import openapi
from kge_v5.acquisition.declaration_support import _json_object
from kge_v5.acquisition.mechanisms import PartialInspection
from kge_v5.yaml_subset import documents


def _openapi(path, text):
    selected = []
    if path.suffix.casefold() == ".json":
        try:
            document = json.loads(text, object_pairs_hook=_json_object)
        except RecursionError:
            raise ValueError("unsupported OpenAPI nesting") from None
    else:
        # Only the version and Paths Object are used. Components and examples can
        # contain YAML shapes and redacted prose irrelevant to route declarations.
        active = False
        seen_data = False
        closed = False
        for number, line in enumerate(text.splitlines(), 1):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if line == "---" and not seen_data and not closed:
                seen_data = True
                continue
            if line == "...":
                closed = True
                continue
            if closed or line == "---" or line.startswith("\t"):
                raise ValueError("expected one OpenAPI document")
            seen_data = True
            if not line.startswith(" "):
                active = bool(re.match(r"""(?:openapi|paths|'openapi'|'paths'|"openapi"|"paths"):""", line))
            if active:
                selected.append((number, line))
        parsed = list(documents("\n".join(line for _, line in selected)))
        if len(parsed) != 1:
            raise ValueError("expected one OpenAPI document")
        document = parsed[0]
    facts, unresolved = openapi.operations(document)
    if selected:
        locations = _openapi_locations(selected)
        for fact in facts:
            spans = locations.get((fact["path"], fact["method"].lower()))
            if spans:
                fact["sourceSpans"] = spans
    if unresolved:
        raise PartialInspection(facts, "UNSUPPORTED_OPENAPI_PATH_ITEM", unresolved)
    return facts


def _openapi_locations(rows):
    locations = {}
    in_paths = False
    route_indent = None
    method_indent = None
    route = path_line = method = operation_line = None
    for number, line in [*rows, (rows[-1][0] + 1, "")]:
        stripped = line.lstrip()
        indent = len(line) - len(stripped)
        if method is not None and (not indent or indent <= method_indent):
            locations[route, method] = [[path_line, path_line], [operation_line, number - 1]]
            method = None
        if indent == 0:
            in_paths = bool(re.match(r"""(?:paths|'paths'|"paths"):""", line))
            continue
        if not in_paths:
            continue
        if route_indent is None:
            route_indent = indent
        if indent == route_indent:
            key = re.match(r"""(?:"([^"]+)"|'([^']+)'|([^:]+)):(?:\s|$)""", stripped)
            route = next((value for value in key.groups() if value is not None), None) if key else None
            path_line = number
            method_indent = None
        elif route and indent > route_indent:
            if method_indent is None:
                method_indent = indent
            if indent == method_indent:
                key = stripped.partition(":")[0].strip("'\"")
                if key in openapi.METHODS:
                    method, operation_line = key, number
    return locations
