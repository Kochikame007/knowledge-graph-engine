"""A bounded CommonJS mount and declared HTTP POST proof."""

from dataclasses import dataclass
import json
from pathlib import PurePosixPath
import re

from kge_v5.proof.node_grpc_proof import _NAME, _TOKEN, _parse
from kge_v5.proof.node_http_proof import default_authority, post_options


_QUOTED = r"""(?:"[A-Za-z0-9_./-]+"|'[A-Za-z0-9_./-]+')"""
_IMPORT = re.compile(rf"({_NAME}) = require \( ({_QUOTED}) \)")
_GUARDED_MIDDLEWARE = re.compile(
    rf"if \( process \. env \. {_NAME} \) "
    r"\{ console \. log \( '[^']*' \) ; "
    rf"(?P<app>{_NAME}) \. use \( (?P<session>{_NAME}) \( (?P<config>{_NAME}) \. {_NAME} \) \) ; \}} "
    r"else \{ console \. log \( '[^']*' \) ; "
    rf"(?P=app) \. use \( (?P=session) \( (?P=config) \. {_NAME} \) \) ; \}}"
)
_STARTUP_ARGV = (
    'var domain = "" ; process . argv . forEach ( function ( val , index , array ) { '
    'var arg = val . split ( "=" ) ; if ( arg . length > 1 ) { '
    'if ( arg [ 0 ] = = "--domain" ) { domain = arg [ 1 ] ; '
    'console . log ( "Setting domain to:" , domain ) ; } } } ) ;'
)
_STARTUP_ARGV_TOKENS = _parse(_STARTUP_ARGV).tokens
_PRELUDE = re.compile(
    rf'console \. log \( "[^"]*" \+ JSON \. stringify \( (?P<req>{_NAME}) \. body \) \) ; '
    rf'if \( (?P=req) \. body \. id = = null \) \{{ (?P<next>{_NAME}) \( new Error \( "[^"]*" \) , 400 \) ; return ; \}} '
    rf'var (?P<parameter>{_NAME}) = (?P<helpers>{_NAME}) \. getCustomerId '
    rf'\( (?P=req) , (?P<app>{_NAME}) \. get \( "env" \) \) ;'
)
_UNSUPPORTED = frozenset({"eval", "Function", "global", "globalThis", "__proto__", "Reflect", "with",
                          "<template>", "import"})
_RESERVED_BINDINGS = _UNSUPPORTED | {"require", "module", "exports", "process", "console", "JSON"}


@dataclass(frozen=True)
class HttpCaller:
    route: str
    target_path: str
    service: str
    call_line: int
    callback: tuple[int, int]


def _imports(code, start):
    if code.tokens[start:start + 1] != ("var",):
        return None
    index, imports, used = start + 1, {}, set()
    while index + 5 < len(code.tokens):
        if match := _IMPORT.fullmatch(code.text(index, index + 6)):
            alias, module = match[1], match[2][1:-1]
            if alias in imports or alias in _RESERVED_BINDINGS or module in {"module", "process", "vm"}:
                return None
            imports[alias] = module
            used.update((index, index + 2))
            index += 6
            if code.tokens[index:index + 1] != (",",):
                return None
            index += 1
            continue
        app = re.fullmatch(rf"({_NAME}) = ({_NAME}) \( \)", code.text(index, index + 5))
        if not app or imports.get(app[2]) != "express" or app[1] in imports or app[1] in _RESERVED_BINDINGS:
            return None
        following = index + 5
        if code.tokens[following:following + 1] == (";",):
            following += 1
        elif following not in code.breaks_before:
            return None
        return imports, used | {index, index + 2}, app[1], following
    return None


def _mount(code, imports, app, start, resolve):
    tokens = code.tokens
    mounted = []
    cursor = start
    while cursor < len(tokens):
        if tokens[cursor:cursor + 4] == (app, ".", "use", "("):
            last = code.ends[cursor + 3]
            value = code.text(cursor + 4, last)
            middleware = re.fullmatch(rf"({_NAME})(?: \. {_NAME})?(?: \( (?:{_QUOTED}(?: , \{{ \}})? )?\))?", value)
            if not middleware or middleware[1] not in imports or tokens[last + 1:last + 2] != (";",):
                return None
            if value in imports and imports[value].startswith("."):
                if target := resolve(imports[value]):
                    mounted.append(target)
            cursor = last + 2
            continue
        if tokens[cursor:cursor + 1] == ("if",):
            branch = code.ends.get(cursor + 1, cursor) + 1
            alternative = code.ends.get(branch, branch) + 2
            end = code.ends.get(alternative, alternative) + 1
            guard = _GUARDED_MIDDLEWARE.fullmatch(code.text(cursor, end))
            if (not guard or guard["app"] != app or imports.get(guard["session"]) != "express-session"
                    or not imports.get(guard["config"], "").startswith(".")):
                return None
            cursor = end
            continue
        if tokens[cursor:cursor + len(_STARTUP_ARGV_TOKENS)] == _STARTUP_ARGV_TOKENS:
            if "domain" in imports or app == "domain":
                return None
            cursor += len(_STARTUP_ARGV_TOKENS)
            continue
        # A listen declaration can follow the mount. It cannot supply another mount.
        listener = re.fullmatch(rf"var ({_NAME}) = {app} \. listen \( .+ \) ;", code.text(cursor, len(tokens)))
        if listener and listener[1] not in {*imports, app} and code.ends.get(cursor + 6) == len(tokens) - 2:
            break
        return None
    return mounted


def _route_callback(code, start, stop, app, imports):
    tokens = code.tokens
    if tokens[start:start + 4] != (app, ".", "post", "("):
        return None
    route = re.fullmatch(r'''["'](/[A-Za-z0-9_-]+)["']''', tokens[start + 4])
    function = start + 6
    if not route or tokens[start + 5:function + 2] != (",", "function", "("):
        return None
    body = code.ends[function + 1] + 1
    parameters = re.fullmatch(rf"({_NAME}) , {_NAME} , ({_NAME})", code.text(function + 2, body - 1))
    if not parameters or code.ends.get(body) != stop - 1:
        return None
    for pos in code.top(body + 1, code.ends.get(body, body)):
        if imports.get(tokens[pos]) == "async" and tokens[pos + 1:pos + 5] == (".", "waterfall", "(", "["):
            last = code.ends[pos + 4]
            first = pos + 5
            if tokens[first:first + 2] != ("function", "(") or code.ends[pos + 3] + 2 != code.ends[body]:
                return None
            first_body = code.ends[first + 1] + 1
            first_close = code.ends.get(first_body, first_body)
            if tokens[first_body] != "{" or tokens[first_close + 1:first_close + 4] != (",", "function", "("):
                return None
            second = first_close + 2
            second_body = code.ends[second + 1] + 1
            closing = code.ends.get(second_body)
            if tokens[second_body] != "{" or closing != last - 1:
                return None
            options = post_options(code.text(second, closing + 1))
            prelude = _PRELUDE.fullmatch(code.text(body + 1, pos))
            if (not options or not prelude or prelude["parameter"] != options.parameter or prelude["app"] != app
                    or (prelude["req"], prelude["next"]) != parameters.groups()
                    or not imports.get(prelude["helpers"], "").startswith(".")
                    or options.parameter in tokens[pos + 5:second]):
                return None
            return route[1], options, second, closing
    return None


def _cart(code):
    tokens = code.tokens
    if tokens[:5] != ("(", "function", "(", ")", "{") or tokens[-5:] != ("}", "(", ")", ")", ";"):
        return None
    if tokens[5:7] not in (("'use strict'", ";"), ('"use strict"', ";")):
        return None
    if not (prefix := _imports(code, 7)):
        return None
    imports, declarations, app, cursor = prefix
    matches = []
    end = len(tokens) - 5
    while tokens[cursor:cursor + 6] != ("module", ".", "exports", "=", app, ";"):
        if (tokens[cursor:cursor + 1] != (app,) or tokens[cursor + 1:cursor + 2] != (".",)
                or tokens[cursor + 2:cursor + 3] not in {("get",), ("post",), ("delete",), ("put",), ("patch",)}
                or tokens[cursor + 3:cursor + 4] != ("(",)):
            return None
        last = code.ends[cursor + 3]
        if (last >= end or tokens[last + 1:last + 2] != (";",)
                or tokens[cursor + 5:cursor + 8] != (",", "function", "(")):
            return None
        if candidate := _route_callback(code, cursor, last, app, imports):
            matches.append(candidate)
        cursor = last + 2
    if cursor + 6 != end or len(matches) != 1:
        return None
    route, options, first, last = matches[0]
    if imports.get(options.client) != "request" or not imports.get(options.endpoint_binding, "").startswith("."):
        return None
    async_aliases = {name for name, module in imports.items() if module == "async"}
    for alias in (options.client, options.endpoint_binding, app, "require", "module", *sorted(async_aliases)):
        for index in code.references(re.escape(alias)):
            if index in declarations or index in {cursor, cursor + 4}:
                continue
            after = tokens[index + 1:index + 4]
            prior = tokens[index - 1] if index else ""
            if alias == options.client and after[:1] == ("(",) and prior not in {"function", "new"}:
                continue
            if alias == options.endpoint_binding and len(after) == 3 and after[0] == "." and after[2] == "+":
                continue
            if alias == app and len(after) == 3 and after[0] == "." and after[2] == "(" and after[1] in {
                    "get", "post", "delete", "put", "patch"}:
                continue
            if alias in async_aliases and after == (".", "waterfall", "("):
                continue
            return None
    return route, options, first, last, imports[options.endpoint_binding]


def prove_caller(tree, documents, entry, package, module, endpoint):
    """Return a declared call with exact source context. The host supplies checked whole blobs."""
    if set(documents) != {entry, package, module, endpoint}:
        return None
    try:
        configured = json.loads(documents[package], object_pairs_hook=_unique_keys)
        if (configured.get("type", "commonjs") != "commonjs"
                or configured["scripts"]["start"] != f"node {PurePosixPath(entry).name}"
                or PurePosixPath(entry).parent != PurePosixPath(package).parent
                or not re.fullmatch(r"\^?2\.[0-9]+\.[0-9]+", configured["dependencies"]["request"])):
            return None
    except (ValueError, KeyError, TypeError, AttributeError):
        return None
    if any(tree.package_path(path) != package for path in (entry, module, endpoint)):
        return None
    startup, cart = (_checked_code(documents[path]) for path in (entry, module))
    if not startup or not cart or _UNSUPPORTED & (set(startup.tokens) | set(cart.tokens)):
        return None
    if not (prefix := _imports(startup, 0)) or not (proved := _cart(cart)):
        return None
    imports, _, app, start = prefix
    if not (mounts := _mount(startup, imports, app, start, lambda value: tree.resolve(entry, value))) or mounts.count(module) != 1:
        return None
    route, options, first, last, relative = proved
    if tree.resolve(module, relative) != endpoint or not (authority := default_authority(
            documents[endpoint], options.endpoint_member)):
        return None
    call = next(index for index in range(first, last) if cart.tokens[index:index + 2] == (options.client, "("))
    return HttpCaller(route, authority.base_path + "/{" + options.parameter + "}/" + options.suffix,
                      authority.host, cart.lines[call], (cart.lines[first], cart.lines[last]))


def _checked_code(text):
    code = _parse(text)
    if not code:
        return None
    previous = None
    for token in _TOKEN.finditer(text):
        if token.lastgroup in {"comment", "space"}:
            continue
        if token[0] == "=" and previous and previous[0] == "=" and previous.end() != token.start():
            return None
        previous = token
    return code


def _unique_keys(pairs):
    unique = dict(pairs)
    if len(unique) != len(pairs):
        raise ValueError("Repeated package keys")
    return unique
