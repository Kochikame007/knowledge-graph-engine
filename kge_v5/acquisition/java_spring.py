"""Static Java and Spring source declarations."""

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


def _java(path, text):
    facts = []
    # Strip ordinary comments without treating quoted URL text as a comment.
    comments_or_literals = re.compile(r'''"""[\s\S]*?"""|/(?:/[^\n]*|\*[\s\S]*?\*/)|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*' ''',
                                      re.VERBOSE)
    text = comments_or_literals.sub(
        lambda match: match[0] if match[0][0] in "\"'" and not match[0].startswith('"""')
        else "\n" * match[0].count("\n"), text,
    )
    service = _FEIGN.search(text)
    declarations = list(re.finditer(
        r"(?m)^[ \t]*(?:public\s+)?(?:final\s+)?(?:class|interface)\s+(\w+)", text))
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
    routes = [(method, route, symbol) for method, route, symbol in routes
              if not route or not route.startswith("//")
              and not any(character.isspace() or character in "?#" for character in route)]
    for method, route, symbol in routes:
        route = (prefix + ("/" + route.lstrip("/") if route else "")) or "/"
        if service:
            facts.append({"kind": "api.reference", "method": method, "path": route,
                          "symbol": symbol, "serviceKey": service[1]})
        elif controller:
            facts.append({"kind": "api.operation", "method": method, "path": route, "handler": symbol,
                          "routeOwner": qualified, "routeOwnerName": controller_name,
                          "routeOwnerKind": "controller"})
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
