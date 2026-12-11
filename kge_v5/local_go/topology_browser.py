"""Conservative Jinja static-script ownership and literal browser fetch proof."""

import ast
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
_DOM_CREATE = re.compile(r"\s*\.\s*(createElement|createTextNode)\s*\(")
_DOM_SCOPE_ESCAPE = re.compile(r"\b(?:ownerDocument|defaultView|contentWindow|contentDocument|innerHTML|outerHTML|"
                               r"insertAdjacentHTML|createElementNS|srcdoc)\b")
_SET_ATTRIBUTE = re.compile(r"\b([A-Za-z_$][\w$]*)\s*\.\s*(setAttribute)\s*\(")
_JS_NAME = re.compile(r"[A-Za-z_$][\w$]*")
_PROMISE = re.compile(r"\s*\.\s*(?:then|catch|finally)\s*\(")
_DISPLAY_NAME = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*", re.ASCII)
_FORCE_ESCAPE = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*\s*\|\s*forceescape", re.ASCII)
_DISPLAY_TAGS = frozenset({"a", "article", "aside", "b", "br", "button", "code", "dd", "div", "dl", "dt", "em",
                           "footer", "h1", "h2", "h3", "header", "i", "label", "li", "main", "ol", "p", "pre",
                           "section", "small", "span", "strong", "ul"})
_TEMPLATE_DISPLAY_TAGS = _DISPLAY_TAGS | {"input", "select", "option", "link", "nav"}
_DISPLAY_VOID = {"br", "input", "link"}
_DISPLAY_ATTRS = re.compile(r"(?:id|class|href|title|type|rel|value|content|placeholder|autocomplete|hidden|selected|"
                            r"aria-[a-z-]+|data-[a-z-]+)")
_DISPLAY_SLOT = re.compile(r"kge-display-value-[0-9]+|kdv[0-9]+")
_HTML_ATTRIBUTE = re.compile(r"""\s+([^\s/=<>"']+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s=<>'"]+)))?""")
_DOM_DISPLAY_TAGS = _DISPLAY_TAGS | {"caption", "table", "tbody", "td", "th", "thead", "tr", "h4", "h5", "h6"}
_EXTENDS = re.compile(r"""extends\s+(['"])([A-Za-z0-9_./-]+)\1""")
_BLOCK = re.compile(r"block\s+([A-Za-z_]\w*)", re.ASCII)
_IIFE = re.compile(r"\(\s*(?:function\s*\(\s*\)|\(\s*\)\s*=>)\s*\{")
_FUNCTION = re.compile(r"\bfunction\s+([A-Za-z_$][\w$]*)\s*\([^{}]*?\)\s*\{")
_DECLARED_FUNCTION = re.compile(r"\bfunction\s+([A-Za-z_$][\w$]*)\s*\((?:[^{}]|\{\s*\})*?\)\s*\{")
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


class _Display(HTMLParser):
    """A closed fragment of ordinary markup with no script or origin authority."""

    def __init__(self, markers, attribute_only):
        super().__init__()
        self.open = []
        self.markers, self.seen = markers, set()
        self.attribute_only = attribute_only

    def handle_starttag(self, tag, attrs):
        if tag not in _TEMPLATE_DISPLAY_TAGS or any(not _DISPLAY_ATTRS.fullmatch(key) for key, _ in attrs):
            raise Unsupported("opaque_jinja_branch_can_change_script_scope")
        if tag == "link" and dict(attrs).get("rel") != "stylesheet":
            raise Unsupported("opaque_jinja_branch_can_change_script_scope")
        raw = self.get_starttag_text()
        for key, value in attrs:
            if value and _DISPLAY_SLOT.search(value):
                _quoted_display_slots(raw, key, value)
                self.seen.update(_DISPLAY_SLOT.findall(value))
        if any(key == "href" and (not value or value.startswith("//") or not (
                re.fullmatch(r"[\/#][A-Za-z0-9_./#-]*", value) or _DISPLAY_SLOT.fullmatch(value)))
               for key, value in attrs):
            raise Unsupported("unproved_jinja_display_link")
        if tag not in _DISPLAY_VOID:
            self.open.append(tag)

    def handle_endtag(self, tag):
        if not self.open or self.open.pop() != tag:
            raise Unsupported("unbalanced_jinja_display_branch")

    def handle_startendtag(self, tag, attrs):
        if tag not in _DISPLAY_VOID:
            raise Unsupported("unbalanced_jinja_display_branch")
        self.handle_starttag(tag, attrs)

    def handle_comment(self, data):
        if data not in self.markers or data in self.seen:
            raise Unsupported("opaque_jinja_branch_can_change_script_scope")
        self.seen.add(data)

    def handle_decl(self, declaration):
        raise Unsupported("opaque_jinja_branch_can_change_script_scope")

    def handle_data(self, data):
        if "<" in data:
            raise Unsupported("unproved_jinja_display_fragment")
        slots = set(_DISPLAY_SLOT.findall(data))
        if slots & self.attribute_only:
            raise Unsupported("unsupported_jinja_display_expression")
        self.seen.update(slots)


def _quoted_display_slots(raw, key, value):
    offset = re.match(r"<[A-Za-z][\w:-]*", raw).end()
    expected = set(_DISPLAY_SLOT.findall(value))
    while attr := _HTML_ATTRIBUTE.match(raw, offset):
        if attr[1].lower() == key and expected <= set(_DISPLAY_SLOT.findall(attr[2] or attr[3] or "")):
            return
        offset = attr.end()
    raise Unsupported("unproved_jinja_display_position")


def _display_value(value):
    if _display_condition(value):
        return True
    return bool(re.fullmatch(
        r"""url_for\(\s*(['"])(?:[A-Za-z_]\w*\.)?[A-Za-z_]\w*\1"""
        r"""(?:\s*,\s*[A-Za-z_]\w*\s*=\s*(?:[A-Za-z_]\w*|(['"])[\w./-]*\2"""
        r"""(?:\s*\+\s*[A-Za-z_]\w*\s*\+\s*(['"])[\w./-]*\3)?))*\s*\)|csrf_token\(\)""", value))


def _display_fragment(fragment, flags, *, html_autoescape=False):
    markers = set(re.findall(r"<!--(kge-nested-display-[0-9]+)-->", fragment))
    attribute_only = set()

    def display(token):
        value = token[0][2:-2].strip()
        if token[0].startswith("{{") and (value in flags or _FORCE_ESCAPE.fullmatch(value)):
            marker = "kge-display-text-" + str(len(markers))
            if "<!--" + marker + "-->" in fragment:
                raise Unsupported("unproved_jinja_display_fragment")
            markers.add(marker)
            return "<!--" + marker + "-->"
        if token[0].startswith("{#"):
            return ""
        if token[0].startswith("{{") and html_autoescape and _display_value(value):
            marker = "kge-display-value-" + str(len(markers))
            if marker in fragment:
                raise Unsupported("unproved_jinja_display_fragment")
            markers.add(marker)
            if not _IDENT.fullmatch(value):
                attribute_only.add(marker)
            return marker
        raise Unsupported("unsupported_jinja_display_expression")

    fragment = _JINJA.sub(display, fragment)
    if re.search(r"\{[{%#]|<(?:\?|/[^a-z])", fragment, re.I):
        raise Unsupported("unproved_jinja_display_fragment")
    parser = _Display(markers, attribute_only)
    parser.feed(fragment)
    parser.close()
    if parser.open or markers != parser.seen or "<" in parser.rawdata:
        raise Unsupported("unbalanced_jinja_display_branch")


def _display_condition(value):
    try:
        expression = ast.parse(value, mode="eval")
    except (SyntaxError, ValueError, RecursionError):
        return False
    return all(isinstance(node, (ast.Expression, ast.Load, ast.Name, ast.Attribute, ast.Constant, ast.BoolOp,
                                 ast.And, ast.Or, ast.UnaryOp, ast.Not, ast.Compare, ast.Eq, ast.NotEq, ast.Is, ast.IsNot,
                                 ast.In, ast.NotIn, ast.Tuple, ast.List))
               and not getattr(node, "attr", "").startswith("_") for node in ast.walk(expression))


def _display_attribute(fragment, flags, *, html_autoescape=False):
    if not fragment.strip():
        return None
    # Quotes in a Jinja expression are not part of the surrounding HTML value.
    expressions, json_expressions = [], []

    def escaped(token):
        value = token[0][2:-2].strip()
        if token[0].startswith("{{") and (value in flags or _FORCE_ESCAPE.fullmatch(value)
                                            or html_autoescape and _DISPLAY_NAME.fullmatch(value)):
            expressions.append(token.span())
            return _mask(token[0])
        if token[0].startswith("{{") and re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*\s*\|\s*tojson", value):
            expressions.append(token.span())
            json_expressions.append(token.start())
            return _mask(token[0])
        raise Unsupported("unsupported_jinja_attribute_expression")

    value = _JINJA.sub(escaped, fragment)
    match = re.fullmatch(r"""\s+(data-[a-z][a-z0-9_-]*)\s*=\s*(["'])((?:(?!\2)[^<>])*)\2\s*""", value)
    if not match or match[1] in {"data-src", "data-script", "data-base", "data-url"}:
        raise Unsupported("unproved_jinja_display_attribute")
    if json_expressions and match[2] != "'" or not all(match.start(3) <= left < right <= match.end(3) for left, right in expressions):
        raise Unsupported("unproved_jinja_display_attribute_escaping")
    return match[1]


def _display_control(value):
    tag, _, expression = value.partition(" ")
    if tag == "if" and _display_condition(expression):
        return tag
    if tag == "for" and re.fullmatch(r"[A-Za-z_]\w*(?:\s*,\s*[A-Za-z_]\w*)?\s+in\s+"
                                     r"[A-Za-z_]\w*(?:\.items\(\))?", expression):
        return tag
    if tag == "with" and re.fullmatch(r"[A-Za-z_]\w*\s*=\s*get_flashed_messages\(with_categories=true\)", expression):
        return tag
    return None


def _display_body(text, tokens, cursor, flags, html_autoescape, depth=0):
    if depth >= 12:
        raise Unsupported("jinja_display_depth")
    start = tokens[cursor]
    control = _display_control(start[0][2:-2].strip())
    if control is None:
        raise Unsupported("unsupported_jinja_display_condition")
    branch, pieces, last, seen_else = [], [], start.end(), False
    cursor += 1
    while cursor < len(tokens):
        end = tokens[cursor]
        value = end[0][2:-2].strip()
        if not end[0].startswith("{%"):
            cursor += 1
            continue
        pieces.append(text[last:end.start()])
        if _display_control(value):
            nested, cursor = _display_body(text, tokens, cursor, flags, html_autoescape, depth + 1)
            for fragment in nested:
                _display_fragment(fragment, flags, html_autoescape=html_autoescape)
            marker = "kge-nested-display-" + str(end.start())
            if marker in text:
                raise Unsupported("unproved_jinja_display_fragment")
            pieces.append("<!--" + marker + "-->")
            last = tokens[cursor].end()
        else:
            branch.append("".join(pieces))
            if value == "end" + control:
                return branch, cursor
            if (control == "with" or seen_else or value != "else" and
                    (control != "if" or not value.startswith("elif ") or not _display_condition(value[5:]))):
                raise Unsupported("unsupported_jinja_display_branch")
            seen_else = value == "else"
            last, pieces = end.end(), []
        cursor += 1
    raise Unsupported("unfinished_jinja_markup")


def _display_branches(text, flags, segments, texts):
    tokens = list(_JINJA.finditer(text))
    edits, markers, attributes, witnesses = [], set(), set(), []
    cursor = 0
    while cursor < len(tokens):
        token = tokens[cursor]
        value = token[0][2:-2].strip()
        condition = value.removeprefix("if ").removeprefix("not ")
        if (not token[0].startswith("{%") or value.partition(" ")[0] not in {"if", "for", "with"}
                or value.startswith("if ") and condition in flags):
            cursor += 1
            continue
        start = token.start()
        html_autoescape = any(left <= start < right and path.endswith(".html") for left, right, path, _ in segments)
        branches, cursor = _display_body(text, tokens, cursor, flags, html_autoescape)
        end = tokens[cursor]
        cursor += 1
        owners = [(left, path, offset) for left, right, path, offset in segments if left <= start < end.end() <= right]
        if len(owners) != 1:
            raise Unsupported("unproved_jinja_display_source")
        left, path, offset = owners[0]
        # Attribute fragments need a distinct lexical witness. A marker parsed as
        # text/comment, quoted data, or a script attribute proves no valid slot.
        has_attribute = any(re.match(r"\s+data-", branch) for branch in branches)
        marker = ("data-kge-d" if has_attribute else "d") + str(len(edits))
        if has_attribute:
            names = {_display_attribute(branch, flags, html_autoescape=path.endswith(".html")) for branch in branches} - {None}
            following = text[end.end():]
            if (len(names) != 1 or not following or not (following[0].isspace() or following.startswith((">", "/>")))
                    or marker in text):
                raise Unsupported("unproved_jinja_display_attribute")
            sentinel = " " + marker + '="" '
            attributes.add(marker)
        else:
            for fragment in branches:
                _display_fragment(fragment, flags, html_autoescape=html_autoescape)
            sentinel = "<!--" + marker + "-->"
            markers.add(marker)
        first = texts[path].count("\n", 0, offset + start - left) + 1
        last_line = texts[path].count("\n", 0, offset + end.end() - 1 - left) + 1
        witnesses.append((path, first, last_line))
        mask = _mask(text[start:end.end()])
        position = re.search(r" {" + str(len(sentinel)) + r"}", mask) if has_attribute else None
        offset = position.start() if position else 0
        if sentinel in text or "\n" in mask[offset:offset + len(sentinel)] or offset + len(sentinel) > len(mask):
            raise Unsupported("unproved_jinja_display_position")
        edits.append((start, end.end(), mask[:offset] + sentinel + mask[offset + len(sentinel):]))
    pieces = []
    previous = 0
    for start, end, fill in edits:
        pieces.extend((text[previous:start], fill))
        previous = end
    return "".join((*pieces, text[previous:])), markers, attributes, tuple(witnesses)


def _render_shape(text, flags, *, declared=False, segments=()):
    pieces, stack, urls = [], [], {}
    display_markers = set()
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
        elif declared:
            if _display_value(value) and any(left <= item.start() < item.end() <= right and path.endswith(".html")
                                             for left, right, path, _ in segments):
                marker = "kdv" + str(len(display_markers))
                # Keep the replacement in the exact original lexical position.
                if len(marker) > len(token) or "\n" in token or re.search(r"\b" + marker + r"\b", text):
                    raise Unsupported("unproved_jinja_display_position")
                display_markers.add(marker)
                pieces.append(marker + " " * (len(token) - len(marker)))
                continue
            if value not in flags and not _FORCE_ESCAPE.fullmatch(value):
                raise Unsupported("unsupported_jinja_expression")
            marker = str(len(display_markers))
            sentinel = "<!--" + marker + "-->"
            if len(sentinel) > len(token) or "\n" in token or sentinel in text:
                raise Unsupported("unproved_jinja_display_position")
            display_markers.add(marker)
            fill = sentinel + " " * (len(token) - len(sentinel))
        elif not _IDENT.fullmatch(value):
            raise Unsupported("unsupported_jinja_expression")
        pieces.append(fill)
    if stack or re.search(r"\{[{%#]", text[start:]):
        raise Unsupported("unfinished_jinja_markup")
    pieces.append(text[start:] if active else _mask(text[start:]))
    return "".join(pieces), urls, display_markers


class _Scripts(HTMLParser):
    def __init__(self, urls, rendered, static_url, display_attributes=(), display_values=()):
        super().__init__(convert_charrefs=False)
        self.urls = urls
        self.scripts = []
        self.script = None
        self.inert = []
        self.comments = set()
        self.display_attributes, self.seen_attributes = display_attributes, set()
        self.display_values = display_values
        self.static_url = static_url.rstrip("/") + "/"
        self.offsets = [0, *(match.end() for match in re.finditer("\n", rendered))]

    def handle_starttag(self, tag, attrs):
        markers = [key for key, value in attrs if key in self.display_attributes and value == ""]
        if markers:
            if (tag not in _DISPLAY_TAGS | {"html"} or self.inert or len(set(markers)) != len(markers)
                    or self.seen_attributes.intersection(markers)):
                raise Unsupported("unproved_jinja_display_attribute_position")
            self.seen_attributes.update(markers)
        for key, value in attrs:
            slots = self.display_values.intersection(_DISPLAY_SLOT.findall(value or ""))
            if not slots:
                continue
            safe_link = tag == "link" and dict(attrs).get("rel") in {"stylesheet", "apple-touch-icon"}
            if (tag not in _TEMPLATE_DISPLAY_TAGS | {"meta"} or tag == "link" and not safe_link
                    or not _DISPLAY_ATTRS.fullmatch(key) or key == "href" and tag not in {"a", "link"}):
                raise Unsupported("unproved_jinja_display_position")
            _quoted_display_slots(self.get_starttag_text(), key, value)
            self.comments.update(slots)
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
        if self.inert == ["title"]:
            self.comments.update(self.display_values.intersection(_DISPLAY_SLOT.findall(data)))
            self.comments.update(re.findall(r"<!--(d?[0-9]+)-->", data))

    def handle_comment(self, data):
        if (not self.inert or self.inert == ["title"]) and not self.script:
            self.comments.add(data)

    def handle_endtag(self, tag):
        if self.inert:
            if tag == self.inert[-1] and tag != "plaintext":
                self.inert.pop()
            return
        if tag == "script" and self.script:
            self.scripts.append(self.script)
            self.script = None


def static_scripts(template, templates, static, static_url, texts, flags, *, declared=False):
    shape, segments, ownership = _template_source(template, templates, texts)
    if declared:
        shape, markers, attributes, attribute_witnesses = _display_branches(shape, flags, segments, texts)
        ownership = (*ownership, *attribute_witnesses)
    else:
        markers, attributes = set(), set()
    rendered, urls, display_markers = _render_shape(shape, flags, declared=declared, segments=segments)
    active_attributes = {marker for marker in attributes if ' ' + marker + '=""' in rendered}
    display_values = {marker for marker in display_markers if _DISPLAY_SLOT.fullmatch(marker)}
    parser = _Scripts(urls, rendered, static_url, active_attributes, display_values)
    parser.feed(rendered)
    parser.close()
    required = display_markers | {marker for marker in markers if "<!--" + marker + "-->" in rendered}
    if not required <= parser.comments or active_attributes != parser.seen_attributes:
        raise Unsupported("unproved_jinja_display_position")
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


def requests(text, *, declared=False, allow_opaque_dom=False):
    neutral, code = typescript_source_views(text)
    globals_ = list(_GLOBALS.finditer(code))
    if (any(token in code for token in ("\\", "/", "'", '"', "`", "<!--", "-->")) or "`" in text
            or re.search(r"\r(?!\n)|[\u2028\u2029]", text)
            or re.search(r"\b(?:with|eval|Function|globalThis|self|parent|top|frames|import|this|constructor|"
                         r"__proto__|prototype|Object|Reflect)\b", code)
            or declared and (_DOM_SCOPE_ESCAPE.search(neutral) or len(globals_) > MAX_SCRIPT_OCCURRENCES)):
        raise Unsupported("unproved_fetch_authority")
    function_pattern = _DECLARED_FUNCTION if allow_opaque_dom else _FUNCTION
    calls, definitions, invocations = (list(pattern.finditer(code)) for pattern in (_FETCH, function_pattern, _IIFE))
    if sum(map(len, (calls, definitions, invocations))) > MAX_SCRIPT_OCCURRENCES:
        raise Unsupported("script_occurrence_budget")
    result, gaps = [], 0
    functions = [(match, _close_brace(code, match.end() - 1)) for match in definitions]
    opaque_globals, helper_uses, opaque = _opaque_dom(neutral, code, globals_, functions) if allow_opaque_dom else (set(), [], ())
    if (any(match.start() not in opaque_globals and not _dom_call(neutral, code, match, declared) for match in globals_)
            or declared and not allow_opaque_dom and re.search(r"\bsetAttribute\b", neutral)):
        raise Unsupported("unproved_fetch_authority")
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
        relevant = helper_uses
        if len(enclosing) == 1:
            relevant = _relevant_display_uses(code, helper_uses, functions, enclosing[0], match.start())
        if relevant and not _downstream_helpers(code, relevant, _promise_callbacks(code, value.end()), functions):
            gaps += 1
            continue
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
    opaque_spans = tuple((text.count("\n", 0, left) + 1, text.count("\n", 0, right) + 1) for left, right in opaque)
    return result, gaps, opaque_spans


def _arguments(code, start, close=")"):
    stack, arguments, left = [], [], start
    pairs = {"(": ")", "[": "]", "{": "}"}
    for position in range(start, len(code)):
        token = code[position]
        if token in pairs:
            stack.append(pairs[token])
        elif token in ")]}" and stack:
            if token != stack.pop():
                break
        elif token == close:
            arguments.append((left, position))
            return arguments, position
        elif token in ")]}" and not stack:
            break
        elif token == "," and not stack:
            arguments.append((left, position))
            left = position + 1
    raise Unsupported("unproved_javascript_argument_boundary")


def _display_record(neutral, code, left, right, tag):
    value = neutral[left:right]
    opening = left + len(value) - len(value.lstrip())
    if not value.lstrip().startswith("{"):
        return False
    fields, end = _arguments(code, opening + 1, "}")
    if neutral[end + 1:right].strip():
        return False
    seen = set()
    for first, last in fields:
        field = neutral[first:last].strip()
        if not field and first == fields[-1][0]:
            continue
        item = re.fullmatch(r"""(?:([A-Za-z][\w-]*)|(['"])([A-Za-z][\w-]*)\2)\s*:\s*(.+)""", field, re.S)
        if not item:
            return False
        key = (item[1] or item[3]).lower()
        if key in seen or not re.fullmatch(r"(?:class(?:name)?|textcontent|id|href|title|type|role|rel|target|aria-[a-z-]+|data-[a-z-]+)", key):
            return False
        if key in {"rel", "target"} and tag != "a":
            return False
        if key == "href":
            # The anchor value is opaque. It supplies neither request nor origin
            # proof for the separately located fetch.
            if tag != "a" or not (_JS_NAME.fullmatch(item[4]) or re.match(
                    r"""(['"])(?:/[A-Za-z0-9_~-][A-Za-z0-9_~./?=-]*\1\s*(?:\+|$)|/\1\s*$)""", item[4])):
                return False
        seen.add(key)
    return True


def _references(code, definition):
    return [hit for hit in re.finditer(rf"(?<![\w$]){re.escape(definition[1])}(?![\w$])", code)
            if hit.start() != definition.start(1)]


def _relevant_display_uses(code, positions, functions, owner, fetch_start):
    # Preserve effects inside the request's lexical owner and in functions
    # referenced before the fetch. Other named routines remain opaque.
    start, end = owner
    reached = {owner}
    pending = [code[start.end():fetch_start]]
    names = [(definition, re.compile(rf"(?<![\w$]){re.escape(definition[1])}(?![\w$])"))
             for definition, _ in functions]
    ends = dict(functions)
    while pending:
        prefix = pending.pop()
        for definition, identifier in names:
            target = definition, ends[definition]
            if target not in reached and identifier.search(prefix):
                reached.add(target)
                pending.append(code[definition.end():target[1]])
    return [position for position in positions if
            any(definition.end() <= position < stop for definition, stop in reached) or
            not any(definition.end() <= position < stop for definition, stop in functions)]


def _record_setter(neutral, code, offset, setter, parameters):
    if len(parameters) < 2:
        return False
    attrs = re.escape(parameters[1])
    header = rf"\bfor\s*\(\s*(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s+in\s+{attrs}\s*\)"
    prefix = code[offset:setter.start()]
    loop = re.search(header + r"\s*\{?\s*$", prefix)
    if not loop:
        return _conditional_record_setter(neutral, code, offset, setter, parameters, header)
    if not loop or loop[1] in parameters or loop[1] == setter[1]:
        return False
    arguments, _ = _arguments(code, setter.end())
    if len(arguments) != 2:
        return False
    key, value = (code[left:right].strip() for left, right in arguments)
    return key == loop[1] and re.fullmatch(rf"{attrs}\s*\[\s*{re.escape(key)}\s*\]", value) is not None


def _conditional_record_setter(neutral, code, offset, setter, parameters, header):
    attrs = re.escape(parameters[1])
    guard = re.match(rf"\s*{re.escape(parameters[0])}\s*\)\s*;?\s*if\s*\(\s*{attrs}\s*\)\s*(\{{)?\s*" + header + r"\s*\{",
                      code[offset:setter.start()])
    if not guard or guard[2] in parameters or guard[2] == setter[1]:
        return False
    key, node = re.escape(guard[2]), re.escape(setter[1])
    value = rf"{attrs}\s*\[\s*{key}\s*\]"
    prefix = neutral[offset + guard.end():setter.start()]
    alias = re.match(rf"\s*const\s+([A-Za-z_$][\w$]*)\s*=\s*{value}\s*;", prefix)
    if alias:
        if alias[1] in {*parameters, guard[2], setter[1]}:
            return False
        value, prefix = re.escape(alias[1]), prefix[alias.end():]
    # Only the two explicit display arms and the final record setter are admitted.
    arm = (rf"""if\s*\(\s*{key}\s*===?\s*(['"])([A-Za-z]+)\1\s*\)\s*(\{{)?"""
           rf"""\s*{node}\s*\.\s*([A-Za-z]+)\s*=\s*{value}(?(3)\s*;?\s*\}}|\s*;)""")
    first = re.match(r"\s*" + arm, prefix)
    if not first:
        return False
    second = re.match(r"\s*else\s+" + arm, prefix[first.end():])
    display = {"text": "textContent", "textContent": "textContent", "class": "className", "className": "className",
               "title": "title", "id": "id"}
    if not second or display.get(first[2]) != first[4] or display.get(second[2]) != second[4] or first[4] == second[4]:
        return False
    fallback = re.fullmatch(r"\s*else\s*(\{)?\s*", prefix[first.end() + second.end():])
    if not fallback:
        return False
    arguments, stop = _arguments(code, setter.end())
    if len(arguments) != 2:
        return False
    a, b = (code[left:right].strip() for left, right in arguments)
    closing = (r"\s*;?\s*\}" if fallback[1] else r"\s*;") + r"\s*\}" + (r"\s*\}" if guard[1] else "")
    return a == guard[2] and re.fullmatch(value, b) is not None and re.match(closing, code[stop + 1:]) is not None


def _opaque_dom(neutral, code, globals_, functions):
    setters = list(_SET_ATTRIBUTE.finditer(code))
    if len(setters) != len(list(re.finditer(r"\bsetAttribute\b", neutral))):
        raise Unsupported("unproved_dom_setter_binding")
    accepted, used_setters, calls, witnesses = set(), set(), [], []
    for item in globals_:
        create = _DOM_CREATE.match(code, item.end())
        if item[0] != "document" or not create or create[1] != "createElement" or _dom_call(neutral, code, item, True):
            continue
        owners = [(definition, end) for definition, end in functions if definition.end() <= item.start() < end]
        if not owners:
            raise Unsupported("unproved_dom_helper_owner")
        definition, end = min(owners, key=lambda owner: owner[1] - owner[0].start())
        raw_parameters = [key.strip() for key in definition[0].split("(", 1)[1].rsplit(")", 1)[0].split(",")]
        parameter_matches = [re.fullmatch(r"([A-Za-z_$][\w$]*)(?:\s*=\s*(?:\{\s*\}|null|undefined))?", key)
                             for key in raw_parameters]
        if not 1 <= len(parameter_matches) <= 4 or not all(parameter_matches) or "=" in raw_parameters[0]:
            raise Unsupported("unproved_dom_helper_parameters")
        parameters = [key[1] for key in parameter_matches]
        if len(set(parameters)) != len(parameters):
            raise Unsupported("unproved_dom_helper_parameters")
        if not re.match(rf"\s*{re.escape(parameters[0])}\s*\)", code[create.end():]):
            raise Unsupported("unproved_dom_element_binding")
        node = re.search(r"(?:^|[;{}\n])\s*(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*$", code[definition.end():item.start()])
        if not node or node[1] in parameters:
            raise Unsupported("unproved_dom_element_binding")
        scope = code[definition.end():end]
        if len(re.findall(rf"(?<![\w$]){re.escape(parameters[0])}(?![\w$])", scope)) != 1 or re.search(
                rf"(?<![\w$]){re.escape(node[1])}\s*(?:\[|(?:\+\+|--|[+\-*/%]?=(?!=)))", scope[node.end():]):
            raise Unsupported("reassigned_dom_element_binding")
        for setter in setters:
            if definition.end() <= setter.start() < end:
                if (setter[1] != node[1] or setter.start() <= item.start()
                        or re.search(r"\bfunction\b|=>", code[item.start():setter.start()])
                        or not _record_setter(neutral, code, create.end(), setter, parameters)):
                    raise Unsupported("unproved_dom_setter_binding")
                used_setters.add(setter.start())
        references = _references(code, definition)
        if not references or len(references) > MAX_SCRIPT_OCCURRENCES:
            raise Unsupported("unproved_dom_helper_calls")
        for use in references:
            opening = re.match(r"\s*\(", code[use.end():])
            before = code[:use.start()].rstrip()
            if not opening or before.endswith(".") or re.search(r"\b(?:function|new)$", before):
                raise Unsupported("unproved_dom_helper_calls")
            arguments, stop = _arguments(code, use.end() + opening.end())
            a, b = arguments[0]
            literal = re.fullmatch(r"\s*(['\"])([a-z][a-z0-9]*)\1\s*", neutral[a:b])
            if not literal or literal[2] not in _DOM_DISPLAY_TAGS or len(arguments) > len(parameters) or (
                    len(arguments) > 1 and not _display_record(neutral, code, *arguments[1], literal[2])):
                raise Unsupported("unproved_dom_helper_call_arguments")
            calls.append(use.start())
            witnesses.append((use.start(), stop))
        accepted.add(item.start())
        witnesses.append((definition.start(), end))
    if len(used_setters) != len(setters):
        raise Unsupported("unproved_dom_setter_binding")
    return accepted, calls, tuple(sorted(set(witnesses)))


def _promise_callbacks(code, after):
    ranges = []
    while match := _PROMISE.match(code, after):
        args, after = _arguments(code, match.end())
        for left, right in args:
            callback = code[left:right].strip()
            if _JS_NAME.fullmatch(callback) or re.match(r"(?:function\b|(?:[A-Za-z_$][\w$]*|\([^()]*\))\s*=>)", callback):
                ranges.append((left, right))
        after += 1
    return ranges


def _downstream_helpers(code, positions, callbacks, functions, stack=frozenset()):
    for position in positions:
        if any(left <= position < right for left, right in callbacks):
            continue
        owners = [(definition, end) for definition, end in functions if definition.end() <= position < end]
        if not owners or len(stack) >= 8:
            return False
        definition, _ = min(owners, key=lambda owner: owner[1] - owner[0].start())
        if definition.start() in stack:
            return False
        uses = _references(code, definition)
        if not uses or any(not any(left <= use.start() < right and code[left:right].strip() == definition[1]
                                   for left, right in callbacks) and (
                code[:use.start()].rstrip().endswith(".") or re.search(r"\b(?:function|new)\s*$", code[:use.start()])
                or not re.match(r"\s*\(", code[use.end():])) for use in uses):
            return False
        if not _downstream_helpers(code, (use.start() for use in uses), callbacks, functions, stack | {definition.start()}):
            return False
    return True


def _dom_call(neutral, code, match, declared):
    if _DOM_CALL.match(code, match.end()):
        return True
    if not declared or match[0] != "document":
        return False
    create = _DOM_CREATE.match(code, match.end())
    if not create:
        return False
    if create[1] == "createTextNode":
        return True
    tag = re.match(r"""\s*(['"])([a-z][a-z0-9]*)\1\s*\)""", neutral[create.end():])
    if not tag or tag[2] not in _DISPLAY_TAGS:
        return False
    binding = re.search(r"(?:^|[;{}\n])\s*(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*$", code[:match.start()])
    if not binding or not re.match(r"[ \t]*(?:;|\r?\n|$)", code[create.end() + tag.end():]):
        return False
    return not re.search(rf"(?<![\w$]){re.escape(binding[1])}\s*\[", code)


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
