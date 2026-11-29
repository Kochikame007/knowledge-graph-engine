"""Local declaration checks for one bounded CommonJS HTTP source family."""

from dataclasses import dataclass
import re

from kge_v5.proof.node_grpc_proof import _NAME, _parse


_SEGMENT = r"[A-Za-z0-9_-]+"
_HOST = r"[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?"
_QUOTED = r"""(?:"[^"\\\r\n]*"|'[^'\\\r\n]*')"""
_RESERVED = frozenset(
    "await break case catch class const continue debugger default delete do else enum export extends false finally "
    "for function if implements import in instanceof interface let new null package private protected public return "
    "static super switch this throw true try typeof var void while with yield arguments eval console JSON".split()
)
_CALLBACK = re.compile(rf"function \( ({_NAME}) , ({_NAME}) \)")
_OPTIONS = re.compile(
    rf"""var (?P<options>{_NAME}) = \{{ uri : (?P<endpoint>{_NAME}) \. (?P<member>{_NAME})"""
    rf""" \+ (?:'/'|"/") \+ (?P<parameter>{_NAME}) \+ (?:'/({_SEGMENT})'|"/({_SEGMENT})")"""
    rf""" , method : (?:'POST'|"POST") , json : true , body : \{{ itemId : (?P<item>{_NAME}) \. id"""
    r""" , unitPrice : (?P=item) \. price \} \} ;"""
)
_LOGGER = re.compile(
    rf"console \. log \( {_QUOTED} \+ ({_NAME}) \. uri \+ {_QUOTED}"
    r" \+ JSON \. stringify \( \1 \. body \) \) ;"
)
_SEND = re.compile(rf"({_NAME}) \( ({_NAME}) , function \( ({_NAME}) , ({_NAME}) , ({_NAME}) \)")

# Keep the complete authority module in a closed grammar. In particular, an
# assignment, alternative argv predicate, or second export cannot be skipped.
_ENDPOINTS = re.compile(
    r""" \s* \( \s* function \s* \( \s* \) \s* \{ \s*
    (?: 'use[ ]strict' | "use[ ]strict" ) \s* ; \s*
    var\s+util\s*=\s*require\s*\(\s*(?:'util'|"util")\s*\)\s*;\s*
    var\s+domain\s*=\s*(?:''|"")\s*;\s*
    process\.argv\.forEach\s*\(\s*function\s*\(\s*val\s*,\s*index\s*,\s*array\s*\)\s*\{\s*
    var\s+arg\s*=\s*val\.split\s*\(\s*(?:'='|"=")\s*\)\s*;\s*
    if\s*\(\s*arg\.length\s*>\s*1\s*\)\s*\{\s*
    if\s*\(\s*arg\s*\[\s*0\s*\]\s*==\s*(?:'--domain'|"--domain")\s*\)\s*\{\s*
    domain\s*=\s*(?:'\.'|"\.")\s*\+\s*arg\s*\[\s*1\s*\]\s*;\s*
    console\.log\s*\(\s*"Setting[ ]domain[ ]to:"\s*,\s*domain\s*\)\s*;\s*
    \}\s*\}\s*\}\s*\)\s*;\s*
    module\.exports\s*=\s*\{\s*(?P<exports>[^{}]+)\}\s*;\s*\}\s*\(\s*\)\s*\)\s*;\s* """,
    re.VERBOSE,
)
_ENDPOINT = re.compile(
    rf'\s*({_NAME})\s*:\s*util\.format\s*\(\s*"http://({_HOST})%s'
    rf'((?:/{_SEGMENT})*)"\s*,\s*domain\s*\)\s*'
)


@dataclass(frozen=True)
class PostOptions:
    client: str
    endpoint_binding: str
    endpoint_member: str
    parameter: str
    suffix: str


@dataclass(frozen=True)
class DefaultAuthority:
    host: str
    base_path: str


def post_options(callback):
    """Identify a literal POST options declaration and its direct call in one callback.

    The result describes the source expression. Enclosing bindings, control
    flow, and the runtime value of its parameter require separate proof.
    """
    code = _parse(callback)
    if not code:
        return None
    tokens = code.tokens
    parameter_end = code.ends.get(1, 0)
    header = _CALLBACK.fullmatch(code.text(0, parameter_end + 1))
    body = parameter_end + 1
    if not header or tokens[body:body + 1] != ("{",) or code.ends[body] != len(tokens) - 1:
        return None
    direct = list(code.top(body + 1, code.ends[body]))
    # Declaration = five direct tokens, optional logger = five, send = three.
    if len(direct) not in (8, 13) or tokens[direct[4]] != ";":
        return None
    declaration = _OPTIONS.fullmatch(code.text(direct[0], direct[4] + 1))
    if not declaration or declaration["item"] != header[1]:
        return None
    options, endpoint, member, parameter, single, double, _ = declaration.groups()
    if len(direct) == 13:
        logger = _LOGGER.fullmatch(code.text(direct[5], direct[10]))
        if not logger or logger[1] != options:
            return None
    send, arguments, semicolon = direct[-3:]
    if tokens[arguments] != "(" or tokens[semicolon] != ";":
        return None
    nested_body = next((index for index in code.top(arguments + 1, code.ends[arguments])
                        if tokens[index] == "{"), None)
    if nested_body is None or code.ends[nested_body] != code.ends[arguments] - 1:
        return None
    call = _SEND.fullmatch(code.text(send, nested_body))
    names = {options, endpoint, parameter, *header.groups()}
    if not call or call[2] != options or call[1] in names or len(names) != 5:
        return None
    reply_names = set(call.groups()[2:])
    if len(reply_names) != 3 or _RESERVED.intersection(names | reply_names | {call[1]}):
        return None
    return PostOptions(call[1], endpoint, member, parameter, single or double)


def default_authority(module, member):
    """Prove the declared HTTP base for the branch without a domain override."""
    if not _parse(module) or not (match := _ENDPOINTS.fullmatch(module)):
        return None
    # Split the object on commas outside util.format(...) arguments.
    exports = {}
    remainder = match["exports"]
    while remainder.strip():
        field = _ENDPOINT.match(remainder)
        if not field or field[1] == "__proto__" or field[1] in exports:
            return None
        exports[field[1]] = DefaultAuthority(field[2], field[3])
        remainder = remainder[field.end():]
        if remainder:
            if not remainder.startswith(","):
                return None
            remainder = remainder[1:]
    return exports.get(member)
