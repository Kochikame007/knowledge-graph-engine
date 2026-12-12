"""Bounded lexical readers for cited repository declarations."""

import re
from collections import Counter

from kge_v5.yaml_subset import documents


_HEADING = re.compile(r" {0,3}(#{1,6})[ \t]+(.+)")
_POSSIBLE_HEADING = re.compile(r" {0,3}#{1,6}(?:[ \t]|$)")
_SETEXT = re.compile(r" {0,3}(=+|-+)[ \t]*")
_BLOCK_TEXT = re.compile(r" {0,3}(?:\[[^\]]+\]:|\||(?:\*[ \t]*){3,}$|(?:-[ \t]*){3,}$|_{3,}[ \t]*$)")
_FENCE = re.compile(r" {0,3}(`{3,}|~{3,})(.*)")
_CONTAINER = re.compile(r"^(?:[ \t]*(?:>+[ \t]*|(?:[-+*]|[0-9]{1,9}[.)])[ \t]+))+")
_QUOTE = re.compile(r"^(?:[ \t]*>[ \t]?)*")
_LINK = re.compile(r"(?<!!)(?<!\[)\[[^\[\]\r\n]+\]\(([^\s()<>]+)\)")
_ANCHOR = re.compile(r"[A-Za-z0-9_ -]+")
_DOC_TEXT = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _.-]*")
_HTML_BLOCK = re.compile(r" {0,3}<(script|style|pre|textarea|div|table|details)(?=[\s>])", re.IGNORECASE)
_PATH = re.compile(r"[A-Za-z0-9][A-Za-z0-9._~/-]*")
_VERSION = re.compile(r"v(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)(?:-[A-Za-z0-9.-]+)?(?:\+[A-Za-z0-9.-]+)?")
_GO = re.compile(r"1\.[0-9]+(?:\.[0-9]+)?")
_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")


def markdown(lines, *, omissions=None, paragraph_owners=None):
    headings, links = [], []
    skipped = Counter()
    fence = comment = None
    paragraph_unsupported = False
    previous = None
    section = None
    for number, line in enumerate(lines, 1):
        # Container markers are stripped only to find excluded code or HTML,
        # never to interpret them as supported Markdown declarations.
        marker = _CONTAINER.match(line)
        container_text = line[marker.end():] if marker else line
        if fence:
            opening, quote_depth, minimum_indent = fence
            quote = _QUOTE.match(line)[0]
            candidate = line[len(quote):]
            stripped = candidate.lstrip(" ")
            indent = len(candidate) - len(stripped)
            if quote_depth or minimum_indent:
                closed = _FENCE.fullmatch(stripped) if quote.count(">") == quote_depth and indent >= minimum_indent else None
            else:
                closed = _FENCE.fullmatch(line)
            if closed and closed[1].startswith(opening) and not closed[2].strip():
                fence = None
            continue
        if comment:
            if comment in line.lower():
                comment = None
            continue
        if "<!--" in line:
            skipped["html_comments"] += 1
            if "-->" not in line.split("<!--", 1)[1]:
                comment = "-->"
            if _POSSIBLE_HEADING.match(line):
                section = None
            previous = None
            continue
        if match := _HTML_BLOCK.match(container_text.lstrip(" \t")):
            skipped["html_blocks"] += 1
            closing = "</" + match[1].lower() + ">"
            if closing not in line.lower():
                comment = closing
            previous = None
            continue
        if opened := _FENCE.fullmatch(container_text if not marker else container_text.lstrip(" \t")):
            skipped["fenced_blocks"] += 1
            quote = _QUOTE.match(line)[0]
            indent = marker.end() - len(quote) if marker else 0
            fence, previous = (opened[1], quote.count(">"), max(0, indent)), None
            continue
        if not line.strip():
            paragraph_unsupported, previous = False, None
            continue
        if line.startswith(("    ", "\t")) or line.lstrip().startswith((">", "<")):
            skipped["unsupported_block_lines"] += 1
            paragraph_unsupported, previous = True, None
            continue
        if "`" in line or "\\" in line:
            skipped["unsupported_inline_lines"] += 1
            paragraph_unsupported, previous = True, None
            if _POSSIBLE_HEADING.match(line):
                section = None
            continue
        if paragraph_unsupported:
            if _POSSIBLE_HEADING.match(line) or _SETEXT.fullmatch(line):
                section = None
            continue
        if match := _HEADING.fullmatch(line):
            title = re.sub(r"[ \t]+#+[ \t]*$", "", match[2]).strip()
            if title and len(title) <= 160:
                anchor = re.sub(r" +", "-", title.lower()) if _ANCHOR.fullmatch(title) else None
                headings.append((title, len(match[1]), anchor, number, number))
                section = number
            else:
                skipped["unsupported_headings"] += 1
                section = None
            previous = None
        elif previous and _SETEXT.fullmatch(line):
            first, title = previous
            if len(title) <= 160:
                anchor = re.sub(r" +", "-", title.lower()) if _ANCHOR.fullmatch(title) else None
                headings.append((title, 1 if line.strip()[0] == "=" else 2, anchor, first, number))
                section = first
            else:
                section = None
            if paragraph_owners is not None:
                paragraph_owners.pop(first, None)
            previous = None
        else:
            previous = (number, line.strip()) if _DOC_TEXT.fullmatch(line.strip()) else None
            if _POSSIBLE_HEADING.match(line) or _SETEXT.fullmatch(line):
                section = None
            elif (paragraph_owners is not None and section is not None and not marker
                  and not line[0].isspace() and not _BLOCK_TEXT.match(line)):
                paragraph_owners[number] = section
        # Ignore reference definitions and links/images inside markup outside this subset.
        if "<" not in line and not re.match(r" {0,3}\[[^\]]+\]:", line):
            links.extend((number, match[1]) for match in _LINK.finditer(line) if len(match[1]) <= 512)
    if omissions is not None:
        if links:
            skipped["unprojected_link_candidates"] = len(links)
        omissions.update(skipped)
    return headings, links


def module_path(value, *, qualified=False):
    return (bool(_PATH.fullmatch(value)) and all(part not in ("", ".", "..") for part in value.split("/"))
            and (not qualified or "." in value.split("/", 1)[0]))


def _word(value):
    if value.startswith('"') and value.endswith('"'):
        return value[1:-1]
    return value


def module(lines):
    names, releases, requires, replacements = [], [], [], []
    issues = Counter()
    context = None
    for number, raw in enumerate(lines, 1):
        text = raw.split("//", 1)[0].strip()
        if not text:
            continue
        if context:
            if text == ")":
                context = None
                continue
            if text.endswith("(") or text.startswith(("module ", "go ", "require ", "replace ")):
                raise ValueError("unsupported nested go.mod block")
            directive, tokens = context, text.split()
        else:
            directive, *tokens = text.split()
            if tokens == ["("]:
                context = directive
                continue
            if directive == ")":
                raise ValueError("unexpected go.mod block close")
        tokens = [_word(value) for value in tokens]
        if directive == "module":
            if len(tokens) != 1 or not module_path(tokens[0]):
                raise ValueError("unsupported module declaration")
            names.append((number, tokens[0]))
        elif directive == "go":
            if len(tokens) != 1 or not _GO.fullmatch(tokens[0]):
                raise ValueError("unsupported Go declaration")
            releases.append((number, tokens[0]))
        elif directive == "require":
            if len(tokens) == 2 and module_path(tokens[0], qualified=True) and _VERSION.fullmatch(tokens[1]):
                requires.append((number, *tokens))
            else:
                issues["unsupported_requirement"] += 1
        elif directive == "replace":
            if tokens.count("=>") == 1:
                pivot = tokens.index("=>")
                left, right = tokens[:pivot], tokens[pivot + 1:]
                valid_left = (len(left) in (1, 2) and module_path(left[0], qualified=True)
                              and (len(left) == 1 or _VERSION.fullmatch(left[1])))
                valid_right = (len(right) == 2 and module_path(right[0], qualified=True) and _VERSION.fullmatch(right[1])
                               or len(right) == 1 and right[0].startswith(("./", "../"))
                               and re.fullmatch(r"[A-Za-z0-9._/-]+", right[0]))
                if valid_left and valid_right:
                    replacements.append((number, left, right))
                    continue
            issues["unsupported_replacement"] += 1
    if context or len(names) != 1 or len(releases) > 1:
        raise ValueError("ambiguous module context")
    seen = Counter(path for _, path, _ in requires)
    issues["ambiguous_requirement"] += sum(1 for _, path, _ in requires if seen[path] > 1)
    return names[0], releases, [row for row in requires if seen[row[1]] == 1], replacements, +issues


def workflow(text):
    # The existing YAML reader rejects unsupported structures and duplicate
    # keys. Restrict its physical line model to the exact Git evidence lines.
    if any(char in text for char in "\v\f\x1c\x1d\x1e\x85\u2028\u2029") or "\r" in text.replace("\r\n", ""):
        raise ValueError("unsupported workflow line breaks")
    positions = {}
    parsed = list(documents(text, locations=positions))
    if len(parsed) != 1 or not isinstance(jobs := parsed[0].get("jobs"), dict):
        raise ValueError("unsupported workflow jobs")
    if len(jobs) > 500:
        raise ValueError("workflow job limit")
    facts, issues = {}, Counter()
    for name, data in jobs.items():
        if not _IDENT.fullmatch(name) or not isinstance(data, dict):
            issues["unsupported_job"] += 1
            continue
        job_scope = ("jobs", name)
        related = []
        for key in ("needs", "uses"):
            if key not in data:
                continue
            value = data[key]
            if key == "needs" and isinstance(value, list):
                items = [(child, (*job_scope, key, index)) for index, child in enumerate(value)]
            else:
                items = [(value, (*job_scope, key))]
            for target, scope in items:
                line, multiline = positions.get(scope, positions[(*job_scope, key)])
                if not multiline and isinstance(target, str) and 0 < len(target) <= 512:
                    related.append((key, target, line, "job"))
                else:
                    issues[f"unsupported_{key}"] += 1
        steps = data.get("steps", [])
        if not isinstance(steps, list):
            issues["unsupported_steps"] += 1
        else:
            for index, step in enumerate(steps):
                if isinstance(step, dict) and "uses" in step:
                    line, multiline = positions[(*job_scope, "steps", index, "uses")]
                    target = step["uses"]
                    if not multiline and isinstance(target, str) and 0 < len(target) <= 512:
                        related.append(("uses", target, line, "step"))
                    else:
                        issues["unsupported_uses"] += 1
        facts[name] = (positions[job_scope][0], related)
    return positions[("jobs",)][0], facts, issues
