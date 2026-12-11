"""Conservative Jinja static-script ownership and literal browser fetch proof."""

from html.parser import HTMLParser
import posixpath
import re

from kge_v5.acquisition.javascript_declarations import typescript_source_views
from kge_v5.local_go.flask_topology import Unsupported, route
from kge_v5.local_go.topology_deployment import relative


_JINJA = re.compile(r"\{#.*?#\}|\{%.*?%\}|\{\{.*?\}\}", re.S)
_STATIC = re.compile(r"""url_for\(\s*(['"])static\1\s*,\s*filename\s*=\s*(['"])([A-Za-z0-9_./-]+)\2\s*\)""")
_IDENT = re.compile(r"[A-Za-z_]\w*", re.ASCII)
_SOURCE = re.compile(r"""(?i)\ssrc\s*=\s*(['"])(kge-src-[0-9]+)\s*\1""")
_FETCH = re.compile(r"(?<![\w$])fetch(?![\w$])")
_ARGUMENT = re.compile(r"""\(\s*(['"])(/[^'"\\\r\n]*)\1\s*\)""")
_GLOBALS = re.compile(r"\b(?:window|document)\b")
_DOM_CALL = re.compile(r"\s*\.\s*(?:addEventListener|querySelector(?:All)?|getElementById)\s*\(")
_EXTENDS = re.compile(r"""extends\s+(['"])([A-Za-z0-9_./-]+)\1""")
_BLOCK = re.compile(r"block\s+([A-Za-z_]\w*)", re.ASCII)
_IIFE = re.compile(r"\(\s*(?:function\s*\(\s*\)|\(\s*\)\s*=>)\s*\{")
_FUNCTION = re.compile(r"\bfunction\s+([A-Za-z_$][\w$]*)\s*\([^{}]*?\)\s*\{")
MAX_SCRIPT_OCCURRENCES = 256


def _mask(text):
    return re.sub(r"[^\n]", " ", text)


def _layout(text):
    parent, blocks, active, open_at = None, {}, None, None
    for tag in _JINJA.finditer(text):
        if not tag[0].startswith("{%"):
            continue
        value = tag[0][2:-2].strip()
        if match := _EXTENDS.fullmatch(value):
            if parent or text[:tag.start()].strip():
                raise Unsupported("ambiguous_jinja_parent")
            parent = match[2], tag.start(), tag.end()
        elif match := _BLOCK.fullmatch(value):
            if active or match[1] in blocks:
                raise Unsupported("unsupported_jinja_block_nesting")
            active, open_at = match[1], (tag.start(), tag.end())
        elif value.startswith("endblock"):
            if not active or value not in {"endblock", "endblock " + active}:
                raise Unsupported("unmatched_jinja_block")
            blocks[active] = (*open_at, tag.start(), tag.end())
            active = None
    if active:
        raise Unsupported("unmatched_jinja_block")
    return parent, blocks


def _template_source(template, templates, texts):
    child = texts[template]
    parent, child_blocks = _layout(child)
    if not parent:
        return child, [(0, len(child), template, 0)], ()
    name, _, parent_end = parent
    parent_path = relative(templates, name)
    if not parent_path.startswith(templates + "/") or parent_path == template or parent_path not in texts:
        raise Unsupported("jinja_parent_unavailable")
    source = texts[parent_path]
    ancestor, parent_blocks = _layout(source)
    if ancestor or not child_blocks or set(child_blocks) - parent_blocks.keys():
        raise Unsupported("unproved_jinja_block_override")
    index = parent_end
    for opening, _, _, closing in child_blocks.values():
        if child[index:opening].strip():
            raise Unsupported("jinja_child_content_outside_blocks")
        index = closing
    if child[index:].strip():
        raise Unsupported("jinja_child_content_outside_blocks")
    segments, chunks = [], []
    size = 0

    def add(path, text, begin, end):
        nonlocal size
        if begin < end:
            chunks.append(text[begin:end])
            segments.append((size, size + end - begin, path, begin))
            size += end - begin

    index = 0
    for name, (opening, start, end, closing) in parent_blocks.items():
        add(parent_path, source, index, opening)
        if name in child_blocks:
            _, left, right, _ = child_blocks[name]
            add(template, child, left, right)
        else:
            add(parent_path, source, start, end)
        index = closing
    add(parent_path, source, index, len(source))
    support = [(template, 1, child.count("\n", 0, parent_end) + 1)]
    for name, (opening, _, end, closing) in parent_blocks.items():
        if name not in child_blocks:
            continue
        child_open, _, child_end, child_close = child_blocks[name]
        for path, text, left, right in ((parent_path, source, opening, closing), (template, child, child_open, child_close)):
            first, last = text.count("\n", 0, left) + 1, text.count("\n", 0, right - 1) + 1
            support.append((path, first, last))
    return "".join(chunks), segments, tuple(support)


def _render_shape(text, flags):
    pieces, stack, urls = [], [], {}
    active = True
    start = 0
    for item in _JINJA.finditer(text):
        prior = text[start:item.start()]
        if re.search(r"\{[{%#]", prior):
            raise Unsupported("unfinished_jinja_markup")
        pieces.append(prior if active else _mask(prior))
        start = item.end()
        token = item[0]
        fill = _mask(token)
        if token.startswith("{#") or not active and token.startswith("{{"):
            pieces.append(fill)
            continue
        value = token[2:-2].strip()
        if token.startswith("{%"):
            tag, _, flag = value.partition(" ")
            condition = flag.removeprefix("not ")
            if tag == "if" and _IDENT.fullmatch(condition) and condition in flags:
                when = flags[condition] if condition == flag else not flags[condition]
                stack.append((active, when, False))
                active = active and when
            elif value == "else" and stack and not stack[-1][2]:
                outer, when, _ = stack[-1]
                active = outer and not when
                stack[-1] = outer, when, True
            elif value == "endif" and stack:
                active, _, _ = stack.pop()
            elif _BLOCK.fullmatch(value) or value.startswith("endblock"):
                pass
            else:
                raise Unsupported("unsupported_jinja_branch_or_template")
        elif match := _STATIC.fullmatch(value):
            if "\n" in token:
                raise Unsupported("multiline_static_script_binding")
            key = "kge-src-" + str(len(urls))
            if key in text:
                raise Unsupported("ambiguous_static_script_binding")
            urls[key] = match[3]
            fill = key + " " * (len(token) - len(key))
        elif not _IDENT.fullmatch(value):
            raise Unsupported("unsupported_jinja_expression")
        pieces.append(fill)
    if stack or re.search(r"\{[{%#]", text[start:]):
        raise Unsupported("unfinished_jinja_markup")
    pieces.append(text[start:] if active else _mask(text[start:]))
    return "".join(pieces), urls


class _Scripts(HTMLParser):
    def __init__(self, urls, rendered, static_url):
        super().__init__(convert_charrefs=False)
        self.urls = urls
        self.scripts = []
        self.script = None
        self.inert = []
        self.static_url = static_url.rstrip("/") + "/"
        self.offsets = [0, *(match.end() for match in re.finditer("\n", rendered))]

    def handle_starttag(self, tag, attrs):
        if tag in {"template", "noscript", "textarea", "title", "iframe", "xmp", "noembed", "noframes", "plaintext",
                   "svg", "math"}:
            self.inert.append(tag)
        if self.inert:
            return
        if tag == "base" or any(key.startswith("on") for key, _ in attrs):
            raise Unsupported("browser_origin_or_inline_authority")
        if tag != "script":
            return
        attributes = dict(attrs)
        if len(attrs) != len(attributes) or set(attributes) - {"src", "type", "defer", "async"}:
            raise Unsupported("unsupported_script_attributes")
        if attributes.get("type", "text/javascript") not in {"module", "text/javascript", "application/javascript"}:
            raise Unsupported("unsupported_script_type")
        key = (attributes.get("src") or "").strip()
        raw = self.get_starttag_text()
        matches = [match[2] for match in _SOURCE.finditer(raw)]
        if key in self.urls and matches == [key]:
            filename, binding = self.urls[key], "flask"
        elif key.startswith(self.static_url) and re.fullmatch(r"[A-Za-z0-9_./-]+", key) and not key.startswith("//"):
            filename, binding = key[len(self.static_url):], "literal"
        else:
            raise Unsupported("unproved_static_script_owner")
        line, column = self.getpos()
        start = self.offsets[line - 1] + column
        self.script = filename, binding, start, start + len(raw)

    def handle_startendtag(self, tag, attrs):
        if tag in {"script", "base", "plaintext", "iframe", "textarea", "title", "xmp", "noembed", "noframes"}:
            raise Unsupported("unsupported_browser_tag_boundary")
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_data(self, data):
        if self.script and data.strip():
            raise Unsupported("inline_script_authority")

    def handle_endtag(self, tag):
        if self.inert:
            if tag == self.inert[-1] and tag != "plaintext":
                self.inert.pop()
            return
        if tag == "script" and self.script:
            self.scripts.append(self.script)
            self.script = None


def static_scripts(template, templates, static, static_url, texts, flags):
    shape, segments, ownership = _template_source(template, templates, texts)
    rendered, urls = _render_shape(shape, flags)
    parser = _Scripts(urls, rendered, static_url)
    parser.feed(rendered)
    parser.close()
    if parser.script or parser.inert:
        raise Unsupported("unfinished_browser_markup")
    scripts = []
    for filename, binding, start, end in parser.scripts:
        path = relative(static, filename)
        if not path.startswith(static + "/") or not path.endswith((".js", ".mjs")):
            raise Unsupported("static_script_outside_application")
        for left, right, owner, offset in segments:
            if left <= start < end <= right:
                if owner == template and binding != "flask":
                    raise Unsupported("unproved_static_script_owner")
                first = texts[owner].count("\n", 0, offset + start - left) + 1
                last = texts[owner].count("\n", 0, offset + end - left) + 1
                scripts.append((path, (owner, first, last)))
                break
        else:
            raise Unsupported("script_spans_jinja_boundary")
    if len({path for path, _ in scripts}) != len(scripts):
        raise Unsupported("repeated_static_script")
    return scripts, ownership


def requests(text):
    neutral, code = typescript_source_views(text)
    if (any(token in code for token in ("\\", "/", "'", '"', "`", "<!--", "-->")) or "`" in text
            or re.search(r"\r(?!\n)|[\u2028\u2029]", text)
            or re.search(r"\b(?:with|eval|Function|globalThis|self|parent|top|frames|import|this|constructor|"
                         r"__proto__|prototype|Object|Reflect)\b", code)
            or any(not _DOM_CALL.match(code, match.end()) for match in _GLOBALS.finditer(code))):
        raise Unsupported("unproved_fetch_authority")
    calls, definitions, invocations = (list(pattern.finditer(code)) for pattern in (_FETCH, _FUNCTION, _IIFE))
    if sum(map(len, (calls, definitions, invocations))) > MAX_SCRIPT_OCCURRENCES:
        raise Unsupported("script_occurrence_budget")
    result, gaps = [], 0
    functions = [(match, _close_brace(code, match.end() - 1)) for match in definitions]
    wrappers = [(match, end) for match in invocations if (end := _close_brace(code, match.end() - 1))
                and re.match(r"\s*\)\s*\(\s*\)", code[end + 1:])]
    for match in calls:
        before = code[:match.start()].rstrip()
        after = code[match.end():]
        if (before.endswith((".", "$")) or re.search(r"\b(?:function|new)\s*$", before)
                or not after.lstrip().startswith("(")):
            raise Unsupported("shadowed_or_qualified_fetch")
        offset = match.end() + len(after) - len(after.lstrip())
        value = _ARGUMENT.match(neutral, offset)
        if not value or not route(value[2]):
            gaps += 1
            continue
        enclosing = [(start, end) for start, end in functions if start.end() <= match.start() < end]
        proof = ()
        if enclosing:
            if len(enclosing) != 1:
                gaps += 1
                continue
            declaration, end = enclosing[0]
            proof = _helper_call(code, declaration, end, wrappers)
            if not proof:
                gaps += 1
                continue
        first = text.count("\n", 0, match.start()) + 1
        last = text.count("\n", 0, value.end()) + 1
        result.append((value[2], ((first, last), *tuple((text.count("\n", 0, a) + 1, text.count("\n", 0, b) + 1)
                                                        for a, b in proof))))
    return result, gaps


def _close_brace(code, opening):
    depth = 0
    for match in re.finditer(r"[{}]", code[opening:]):
        depth += 1 if match[0] == "{" else -1
        if depth == 0:
            return opening + match.start()
    raise Unsupported("unfinished_javascript_scope")


def _helper_call(code, declaration, end, wrappers):
    wrappers = [(begin, close) for begin, close in wrappers if begin.end() <= declaration.start() < end < close]
    if len(wrappers) != 1:
        return ()
    wrapper, close = wrappers[0]
    identifier = declaration[1]
    uses = list(re.finditer(rf"(?<![\w$]){re.escape(identifier)}(?![\w$])", code))
    if len(uses) != 2:
        return ()
    _, invocation = sorted(uses, key=lambda hit: hit.start() != declaration.start(1))
    if not wrapper.end() <= invocation.start() < close or declaration.start() <= invocation.start() <= end:
        return ()
    before, after = code[wrapper.end():invocation.start()], code[invocation.end():close]
    if before.count("{") != before.count("}") or not re.search(r"(?:^|[;{}])\s*$", before):
        return ()
    used = re.match(r"\s*\(\s*\)\s*(?:;|$)", after)
    if not used:
        return ()
    return ((wrapper.start(), wrapper.end() - 1), (declaration.start(), declaration.end() - 1),
            (invocation.start(), invocation.end() + used.end() - 1), (close, close))
