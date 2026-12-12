"""Static Java and Spring source declarations."""

from collections import Counter
import re

from kge_v5.acquisition.declaration_support import _SENSITIVE_NAME
from kge_v5.acquisition.mechanisms import PartialInspection
from kge_v5.yaml_subset import documents


def _config_fact(name, value, profile):
    if _SENSITIVE_NAME.search(name):
        value = "[SECRET_REFERENCE]" if isinstance(value, str) and value.startswith("${") else "[REDACTED]"
    return {"kind": "config.declared", "name": name, "default": value, "profile": profile}


def _properties(path, text):
    profile = re.fullmatch(r"application(?:-([\w.-]+))?\.properties", path.name)
    facts = []
    unresolved = 0
    continued = False
    for line in text.splitlines():
        continuation = (len(line) - len(line.rstrip("\\"))) % 2
        if continued or continuation:
            unresolved += not continued
            continued = bool(continuation)
            continue
        if not line.strip() or line.lstrip().startswith(("#", "!")):
            continue
        declaration = re.fullmatch(r"\s*([\w.-]+)\s*[:=]\s*(.*?)\s*", line)
        if not declaration:
            unresolved += 1
            continue
        name, value = declaration.groups()
        facts.append(_config_fact(name, value, profile[1] if profile else None))
    if unresolved:
        raise PartialInspection(facts, "UNSUPPORTED_PROPERTY_DECLARATION", unresolved)
    return facts


def _spring_yaml(path, text):
    profile = re.fullmatch(r"application(?:-([\w.-]+))?\.ya?ml", path.name)
    facts = []
    unresolved = 0
    gateway_paths = {"spring.cloud.gateway.routes", "spring.cloud.gateway.server.webflux.routes"}

    def flatten(mapping, prefix, active):
        nonlocal unresolved
        for key, value in mapping.items():
            name = ".".join((prefix, key)) if prefix else key
            if isinstance(value, dict):
                flatten(value, name, active)
            elif name in gateway_paths and isinstance(value, list):
                routes, omitted = _gateway_declarations(value, text, active)
                facts.extend(routes)
                unresolved += omitted
            elif isinstance(value, str):
                if name not in {"spring.config.activate.on-profile", "spring.profiles"}:
                    facts.append(_config_fact(name, value, active))
            else:
                unresolved += 1

    try:
        for document in documents(text):
            active = profile[1] if profile else None
            spring = document.get("spring")
            if isinstance(spring, dict):
                config = spring.get("config")
                activation = config.get("activate") if isinstance(config, dict) else None
                selector = activation.get("on-profile") if isinstance(activation, dict) else spring.get("profiles")
                if selector:
                    if not isinstance(selector, str) or not re.fullmatch(r"[\w.-]+", selector):
                        unresolved += 1
                        continue
                    active = selector
            flatten(document, "", active)
    except ValueError:
        unresolved += 1
    if unresolved:
        raise PartialInspection(facts, "UNSUPPORTED_SPRING_YAML", unresolved)
    return facts


def _gateway_declarations(rows, text, profile):
    """Project supported static gateway declarations without resolving their runtime URI."""
    facts = []
    valid_key = r"[A-Za-z0-9][A-Za-z0-9._-]*"
    counts = {}
    lines = text.splitlines()
    for row in rows:
        if isinstance(row, dict) and isinstance(name := row.get("id"), str):
            counts[name] = counts.get(name, 0) + 1
    for row in rows:
        if not isinstance(row, dict):
            continue
        key, uri, predicates = (row.get(field) for field in ("id", "uri", "predicates"))
        if (not isinstance(key, str) or not re.fullmatch(valid_key, key) or counts[key] != 1
                or not isinstance(uri, str) or not (provider := re.fullmatch(rf"lb://({valid_key})", uri))
                or not isinstance(predicates, list)):
            continue
        paths = [value.removeprefix("Path=") for value in predicates if isinstance(value, str)
                 and re.fullmatch(r"Path=/[A-Za-z0-9/_.*{}-]+", value)]
        if not paths:
            continue
        fact = {"kind": "config.gateway-route.declared", "name": key, "serviceKey": provider[1],
                "paths": sorted(set(paths)), "profile": profile}
        rows_with_key = [index for index, line in enumerate(lines, 1)
                         if line.strip() == f"- id: {key}"]
        if len(rows_with_key) == 1:
            start = rows_with_key[0]
            indent = len(lines[start - 1]) - len(lines[start - 1].lstrip())
            end = next((index for index, line in enumerate(lines[start:], start)
                        if line.strip() and len(line) - len(line.lstrip()) <= indent), len(lines))
            fact["sourceSpans"] = [[start, end]]
        facts.append(fact)
    return facts, len(rows) - len(facts)


_HANDLER = r"\s*(?:public\s+)?[\w<>.?\[\]]+\s+(\w+)\s*\("
_ROUTE = re.compile(r'(?m)^\s*@(Get|Post|Put|Patch|Delete)Mapping\b'
                    r'(?:\(\s*(?:(?:(?:path|value)\s*=\s*)?"([^"\\\r\n]*)"\s*)?\))?' + _HANDLER)
_REQUEST_MAPPING = re.compile(
    r'(?m)^\s*@RequestMapping\(\s*(?:path|value)\s*=\s*"(/[^"\r\n]*)"\s*,\s*'
    r'method\s*=\s*RequestMethod\.(GET|POST|PUT|PATCH|DELETE)\s*\)' + _HANDLER,
)
_CLASS_MAPPING = re.compile(r'@RequestMapping\(\s*(?:(?:path|value)\s*=\s*)?"(/[^"\r\n]*)"\s*\)')
_FEIGN = re.compile(r'@FeignClient\(\s*name\s*=\s*"([\w.-]+)"')
_CONFIG_BINDING = re.compile(r'\$\{([\w.-]+)(?::[^}"\r\n]*)?\}')
_JAVA_STRING = re.compile(r"""(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')""")
_JAVA_BRACE = re.compile(r"[{}]")
_COMMENTS_OR_LITERALS = re.compile(
    r'''"""[\s\S]*?"""|/(?:/[^\n]*|\*[\s\S]*?\*/)|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*' ''', re.VERBOSE)
_TYPE_DECLARATION = re.compile(r"(?m)^[ \t]*(?:public\s+)?(?:final\s+)?(?:class|interface)\s+(\w+)")
_JAVA_NAME = r"[A-Za-z_$][A-Za-z0-9_$]*"
_JAVA_QUALIFIED = rf"{_JAVA_NAME}(?:\s*\.\s*{_JAVA_NAME})*"
_JAVA_PACKAGE = re.compile(rf"\s*package\s+({_JAVA_QUALIFIED})\s*;")
_JAVA_IMPORT = re.compile(rf"\s*import\s+(?:(static)\s+)?({_JAVA_QUALIFIED}(?:\s*\.\s*\*)?)\s*;")
_DECLARED_TYPES = re.compile(rf"\b(?:class|interface|enum|record)\s+({_JAVA_NAME})")
_SPRING_ANNOTATIONS = "org.springframework.web.bind.annotation."
_SPRING_NAMES = {"RestController", "RequestMapping", "RequestMethod", "PathVariable", "RequestBody"}
_PROTECTED_NAMES = _SPRING_NAMES | {"MediaType", "HttpStatus", "ResponseStatus"}
_HTTP_STATUS = "org.springframework.http.HttpStatus"
_MEDIA_TYPE = "org.springframework.http.MediaType"
_RESPONSE_STATUS = _SPRING_ANNOTATIONS + "ResponseStatus"


# Keep annotation punctuation separate from identifiers, including across comments.
_JAVA_ANNOTATION_TOKENS = re.compile(
    r'(?P<trivia>[ \t\r\n\f]+|//[^\r\n]*|/\*[\s\S]*?\*/)'
    r'|(?P<literal>"""[ \t\f]*(?:\r\n|\r|\n)(?:\\[\s\S]|(?!""")[^\\])*"""'
    r'|"(?!"")(?:\\[^\r\n]|[^"\\\r\n])*"|\'(?:\\[^\r\n]|[^\'\\\r\n])*\')'
    rf'|{_JAVA_NAME}|(?P<unsupported>/\*|["\']|[^\x21-\x7e])|[\x21-\x7e]'
)
_SPRING_NON_POST_SHORTCUTS = {"GetMapping", "PutMapping", "PatchMapping", "DeleteMapping"}
_SPRING_METHODS = {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE"}
_INVENTORY_PATH = re.compile(r'"/[^"\\\r\n]*"')


def spring_post_inventory(source):
    """Return mapping presence and the count of possible POSTs, or withhold on uncertainty."""
    if "\\u" in source or "[REDACTED]" in source:
        return None
    tokens = []
    for token in _JAVA_ANNOTATION_TOKENS.finditer(source):
        if token.lastgroup == "unsupported":
            return None
        if token.lastgroup != "trivia":
            tokens.append(token[0])
    code = " ".join(tokens)
    package = _JAVA_PACKAGE.match(code)
    position = package.end() if package else 0
    imports = []
    while declaration := _JAVA_IMPORT.match(code, position):
        imports.append((bool(declaration[1]), re.sub(r"\s+", "", declaration[2])))
        position = declaration.end()

    def spring_name(parts, expected):
        if not re.fullmatch(_JAVA_QUALIFIED, " ".join(parts)):
            return False
        spelling = "".join(parts)
        if parts == expected.split(".")[-1:]:
            wildcard = expected.rpartition(".")[0] + ".*"
            simple = parts[0]
            if any(name.rpartition(".")[2] == simple and (static or name != expected) for static, name in imports):
                return False
            if (False, expected) in imports:
                return True
            return (False, wildcard) in imports and not any(
                name.endswith(".*") and (static or name != wildcard) for static, name in imports)
        return spelling == expected

    has_mapping, posts = False, 0
    for marker, token in enumerate(tokens):
        if token != "@":
            continue
        start, end = marker + 1, marker + 2
        if not tokens[start:end] or not re.fullmatch(_JAVA_NAME, tokens[start]):
            return None
        while tokens[end:end + 1] == ["."]:
            if end + 1 >= len(tokens) or not re.fullmatch(_JAVA_NAME, tokens[end + 1]):
                return None
            end += 2
        name = tokens[end - 1]
        if name == "interface":
            return None  # Source-defined composed annotations are outside this proof.
        if not name.endswith("Mapping"):
            continue
        has_mapping = True
        if not spring_name(tokens[start:end], _SPRING_ANNOTATIONS + name):
            return None
        if name == "PostMapping":
            posts += 1
            continue
        if name in _SPRING_NON_POST_SHORTCUTS:
            continue
        if name != "RequestMapping" or tokens[end:end + 1] != ["("]:
            return None
        try:
            close = tokens.index(")", end + 1)
        except ValueError:
            return None
        arguments = tokens[end + 1:close]
        suffix = " ".join(tokens[close + 1:close + 6])
        if re.match(rf"(?:(?:public|abstract|final) )*class {_JAVA_NAME}\b", suffix):
            if len(arguments) == 1 and _INVENTORY_PATH.fullmatch(arguments[0]):
                continue
            if (len(arguments) == 3 and arguments[0] in {"value", "path"} and arguments[1] == "="
                    and _INVENTORY_PATH.fullmatch(arguments[2])):
                continue

        attrs = {}
        begin = 0
        for boundary, value in enumerate([*arguments, ","]):
            if value != ",":
                continue
            entry = arguments[begin:boundary]
            if len(entry) < 3 or entry[1] != "=" or entry[0] in attrs:
                return None
            attrs[entry[0]] = entry[2:]
            begin = boundary + 1
        method = attrs.pop("method", [])
        if (len(method) < 3 or method[-2] != "." or method[-1] not in _SPRING_METHODS
                or not spring_name(method[:-2], _SPRING_ANNOTATIONS + "RequestMethod")):
            return None
        for key, value in attrs.items():
            if key in {"path", "value"} and len(value) == 1 and _INVENTORY_PATH.fullmatch(value[0]):
                continue
            if (key in {"consumes", "produces"} and len(value) >= 3 and value[-2] == "."
                    and re.fullmatch(r"[A-Z_]+", value[-1]) and spring_name(value[:-2], _MEDIA_TYPE)):
                continue
            return None
        posts += method[-1] == "POST"
    return has_mapping, posts


def _spring_header(header):
    """Read the entire package/import prefix before inspecting route annotations."""
    package = _JAVA_PACKAGE.match(header)
    if not package:
        return None
    position = package.end()
    imports = set()
    ambiguous = False
    while declaration := _JAVA_IMPORT.match(header, position):
        position = declaration.end()
        name = re.sub(r"\s+", "", declaration[2])
        static = declaration[1] is not None
        if static and name.rpartition(".")[2] in _PROTECTED_NAMES | {"*"}:
            ambiguous = True
        if not static:
            imports.add(name)
    required = {_SPRING_ANNOTATIONS + name for name in _SPRING_NAMES}
    wildcard = _SPRING_ANNOTATIONS + "*"
    allowed = required | {_HTTP_STATUS, _MEDIA_TYPE, _RESPONSE_STATUS}
    eligible = (not ambiguous and (wildcard in imports or required <= imports) and _MEDIA_TYPE in imports
                and not any(name != wildcard and name.endswith(".*") for name in imports)
                and not any(name.rpartition(".")[2] in _PROTECTED_NAMES and name not in allowed for name in imports))
    response_status = _HTTP_STATUS in imports and (wildcard in imports or _RESPONSE_STATUS in imports)
    return re.sub(r"\s+", "", package[1]), header[position:], response_status, eligible


def spring_package_symbols(sources):
    """Index potential protected source declarations in a complete bounded snapshot."""
    packages = set()
    for source in sources:
        if "\\u" in source or "[REDACTED]" in source:
            return None
        code = _COMMENTS_OR_LITERALS.sub(lambda match: re.sub(r"[^\n]", " ", match[0]), source)
        if re.search(r"[^\t\n\r\f\x20-\x7e]", code):
            return None
        declaration = _JAVA_PACKAGE.match(code)
        if declaration:
            if _PROTECTED_NAMES.intersection(_DECLARED_TYPES.findall(code)):
                packages.add(re.sub(r"\s+", "", declaration[1]))
        elif re.search(r"\bpackage\b", code):
            return None
    return packages


def _pathless_json_posts(source, prefix, package_is_clear):
    """Recognize an explicit Spring JSON POST with no method-level path."""
    if not prefix or package_is_clear is None or "\\u" in source or '"""' in source:
        return []
    text = _COMMENTS_OR_LITERALS.sub(
        lambda match: re.sub(r"[^\n]", " ", match[0]) if match[0].startswith("/") else match[0], source)
    class_start = _TYPE_DECLARATION.search(text)
    if not class_start or not re.search(r"\bclass\s+\w+$", class_start[0]):
        return []
    resolved = _spring_header(text[:class_start.start()])
    if not resolved:
        return []
    package, class_annotations, response_status, eligible = resolved
    class_mapping = re.fullmatch(r"\s*@RestController\s*" + _CLASS_MAPPING.pattern + r"\s*", class_annotations)
    if not class_mapping or class_mapping[1] != prefix:
        return []
    customer = re.fullmatch(r"/(?:[A-Za-z0-9_-]+/)*\{([A-Za-z_]\w*):\.\*\}/[A-Za-z0-9_-]+", prefix)
    if not customer:
        return []
    code = _JAVA_STRING.sub(lambda match: " " * len(match[0]), text)
    # Qualified constants in annotation values can also be shadowed by a term,
    # so reject other uses of these names throughout the declaring class.
    body_code = re.sub(r"@(?:RequestMapping|ResponseStatus)\s*\([^()]*\)", "", code[class_start.end():])
    local_shadow = (_PROTECTED_NAMES.intersection(_DECLARED_TYPES.findall(code))
                    or re.search(r"\b(?:RequestMethod|MediaType|HttpStatus)\b", body_code))
    if not (opening := re.match(r"\s*\{", text[class_start.end():])):
        return []
    start = class_start.end() + opening.end()
    depth, head = 1, start
    result = []
    status = r"(?:@ResponseStatus\(HttpStatus\.[A-Z_]+\)\s*)?" if response_status else ""
    mapping = (r"\s*" + status +
               r"@RequestMapping\(\s*consumes\s*=\s*MediaType\.APPLICATION_JSON_VALUE\s*,\s*"
               r"method\s*=\s*RequestMethod\.POST\s*\)\s*"
               r"public\s+[A-Za-z_]\w*\s+([A-Za-z_]\w*)\(\s*"
               rf"@PathVariable\s+String\s+{re.escape(customer[1])}\s*,\s*"
               r"@RequestBody\s+[A-Za-z_]\w*\s+[A-Za-z_]\w*\s*\)\s*")
    # At class depth, only a complete method head can authorize a bound declaration.
    for boundary in re.finditer(r"[{};]", code[start:]):
        position = start + boundary.start()
        if boundary[0] == "{":
            if depth == 1 and (handler := re.fullmatch(mapping, text[head:position])):
                result.append(("POST", None, handler[1]))
            depth += 1
        elif boundary[0] == "}":
            depth -= 1
            if depth == 0:
                if not text[position + 1:].strip() and len(result) == 1:
                    _, _, handler = result[0]
                    if package_is_clear(package, prefix, handler, eligible and not local_shadow):
                        return result
                return []
        if depth == 1 and boundary[0] in "};":
            head = position + 1
    return []


def _java_contract_facts(text, start, package, prefix, controller):
    imports = re.findall(r"(?m)^\s*import[ \t]+([\w.]+)[ \t]*;", text)
    names = {name.rpartition(".")[2]: name for name in imports}
    class_name = start[1]
    name = f"{package}.{class_name}"
    code = _JAVA_STRING.sub(lambda match: " " * len(match[0]), text)
    opening = code.find("{", start.end())
    if opening < 0:
        return []
    class_header = code[start.end():opening]
    body = code[opening + 1:]
    facts = []
    # Only declarations at class depth can implement an interface method.
    direct = []
    depth = 0
    end = opening + 1
    for line in body.splitlines(keepends=True):
        if depth == 0:
            direct.append(line)
        else:
            direct.append(re.sub(r"[^\n]", " ", line))
        depth += line.count("{") - line.count("}")
        end += len(line)
        if depth < 0:
            break
    direct = "".join(direct)
    implements = re.fullmatch(r"\s+implements\s+([\w.]+)\s*", class_header)
    if (controller and implements and not re.search(r"\b(?:interface|enum)\s+", start[0])
            and "org.springframework.web.bind.annotation.RestController" in imports):
        interface = implements[1]
        interface = names.get(interface, interface if "." in interface else f"{package}.{interface}")
        methods = re.findall(r"(?m)^\s*@Override\s+public\s+[\w.<>,? \[\]]+\s+(\w+)\s*\(", direct)
        if methods:
            facts.append({"kind": "api.interface-implementation", "interface": interface,
                          "methods": methods, "controller": name, "controllerName": class_name, "prefix": prefix})
    if "org.junit.jupiter.api.Test" not in imports or not re.search(r"(?m)^\s*@Test\b", direct):
        return facts
    facts.append({"kind": "test.declared", "symbol": class_name})
    if ("org.springframework.test.web.servlet.MockMvc" not in imports
            or "org.springframework.test.web.servlet.setup.MockMvcBuilders" not in imports
            or not re.search(r"(?m)^import static org\.springframework\.test\.web\.servlet\.request"
                             r"\.MockMvcRequestBuilders\.\*;", code)):
        return facts
    setup = re.findall(r"\bthis\.(\w+)\s*=\s*MockMvcBuilders\.standaloneSetup\(\s*(\w+)\s*\)",
                       code[opening:end])
    if len(setup) != 1:
        return facts
    mvc, controller_field = setup[0]
    field = re.search(rf"(?m)^\s*private\s+([\w.]+)\s+{controller_field}\s*;", direct)
    if not field or not re.search(rf"(?m)^\s*private\s+MockMvc\s+{mvc}\s*;", direct):
        return facts
    request_pattern = re.compile(rf'\bthis\.{mvc}\.perform\(\s*(get|put|post|delete|options|head|patch)'
                                 r'\(\s*"(/[^"\\\r\n]*)"\s*\)')
    requests = set()
    pattern = (r"(?m)^\s*@Test\s+(?:@[A-Za-z_][\w.]*[ \t]*(?:\([^()]*\))?\s+)*"
               r"(?:public\s+)?void\s+\w+\([^()]*\)\s*(?:throws\s+[\w., ]+)?\s*\{")
    for test in re.finditer(pattern, direct):
        start_index = opening + 1 + test.end()
        depth = 1
        for brace in _JAVA_BRACE.finditer(code, start_index, end):
            depth += 1 if brace[0] == "{" else -1
            if depth != 0:
                continue
            for call in request_pattern.finditer(text, start_index, brace.start()):
                if code.startswith("this." + mvc, call.start()):
                    requests.add((call[1].upper(), call[2].partition("?")[0]))
            break
    if requests:
        target = names.get(field[1], field[1] if "." in field[1] else f"{package}.{field[1]}")
        facts.append({"kind": "api.contract-test", "controller": target,
                      "testSymbol": class_name, "requests": [list(item) for item in sorted(requests)]})
    return facts


def _java(path, text, *, package_is_clear=None):
    facts = []
    # Strip ordinary comments without treating quoted URL text as a comment.
    source = text
    text = _COMMENTS_OR_LITERALS.sub(
        lambda match: match[0] if match[0][0] in "\"'" and not match[0].startswith('"""')
        else "\n" * match[0].count("\n"), text,
    )
    service = _FEIGN.search(text)
    declarations = list(_TYPE_DECLARATION.finditer(text))
    class_start = declarations[0] if declarations else None
    header = text[:class_start.start()] if class_start else ""
    controller = re.search(r"(?m)^\s*@(RestController|Controller)\b", header)
    prefix = ""
    if "@RequestMapping" in header:
        class_mapping = _CLASS_MAPPING.search(header)
        if class_mapping is None:
            raise ValueError("unsupported class route mapping")
        prefix = class_mapping[1].rstrip("/")
    tail = text[:declarations[1].start()] if len(declarations) > 1 else text
    package = re.search(r"(?m)^\s*package\s+([\w.]+)\s*;", header)
    controller_name = class_start[1] if class_start else None
    qualified = package[1] + "." + controller_name if package and controller_name else controller_name
    routes = [(match[1].upper(), match[2], match[3]) for match in _ROUTE.finditer(tail)]
    routes.extend((match[2], match[1], match[3]) for match in _REQUEST_MAPPING.finditer(tail))
    pathless_posts = (_pathless_json_posts(source, prefix, package_is_clear)
                      if controller and not service and package
                      and not any(method == "POST" and not route for method, route, _ in routes) else [])
    routes.extend(pathless_posts)
    routes = [(method, route, symbol) for method, route, symbol in routes
              if not route or not route.startswith("//")
              and not any(character.isspace() or character in "?#" for character in route)]
    routes = [(method, (prefix + ("/" + route.lstrip("/") if route else "")) or "/", symbol)
              for method, route, symbol in routes]
    occurrences = Counter(routes) if controller and not service else {}
    for method, route, symbol in routes:
        if service:
            facts.append({"kind": "api.reference", "method": method, "path": route,
                          "symbol": symbol, "serviceKey": service[1]})
        elif controller:
            facts.append({"kind": "api.operation", "method": method, "path": route, "handler": symbol,
                          "routeOwner": qualified, "routeOwnerName": controller_name,
                          "routeOwnerKind": "controller",
                          **({"competingHandlerDeclaration": True} if occurrences[method, route, symbol] > 1 else {}),
                          **({"springPathlessPost": True}
                             if method == "POST" and route == prefix and pathless_posts else {})})
    for declaration in re.finditer(r"(?m)^\s*@(Value|FeignClient)\(([^\r\n]*)", text):
        binding = declaration[1]
        pattern = (r'\s*@Value\(\s*"[^"]+"\s*\)\s+(?:(?:private|protected|public|final)\s+)*'
                   r'\w[\w.<>\[\]]*\s+(\w+)\s*(?:[;=])' if binding == "Value" else
                   r'\s*@FeignClient\([^\n]+\)\s+(?:public\s+)?interface\s+(\w+)')
        symbol = re.match(pattern, text[declaration.start():])
        facts.extend({"kind": "config.binding", "name": key, "binding": binding,
                      **({"symbol": symbol[1]} if symbol else {})}
                     for key in _CONFIG_BINDING.findall(declaration[2]))
    if package and class_start:
        facts.extend(_java_contract_facts(tail, class_start, package[1], prefix, controller))
    if controller or service:
        declarations = re.findall(r"(?m)^\s*@(?:Request|Get|Post|Put|Patch|Delete|Head|Options|Trace)Mapping\b", text)
        class_mapping_count = int("@RequestMapping" in header)
        if len(declarations) > len(routes) + class_mapping_count:
            raise PartialInspection(facts, "UNSUPPORTED_ROUTE_DECLARATION")
    return facts
