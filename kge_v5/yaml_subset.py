"""Bounded static YAML mappings and sequences for trusted extraction adapters."""

import json
import re


_ENTRY = re.compile(r"""("(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|[A-Za-z0-9_.$@/{}-]+):(?:[ \t]+(.*)|$)""")
_COMMENT = re.compile(r"""'(?:[^']|'')*'|"(?:\\.|[^"\\])*"|(?<!\S)#.*""")


class PlainScalar(str):
    """An unquoted scalar whose type can matter to a static proof."""


def _scalar(value, track_plain=False):
    if value.startswith('"'):
        result = json.loads(value)
        if not isinstance(result, str):
            raise ValueError("unsupported scalar")
        return result
    if value.startswith("'"):
        if not value.endswith("'") or len(value) < 2:
            raise ValueError("unsupported scalar")
        return value[1:-1].replace("''", "'")
    if value == "[]":
        return []
    if value == "{}":
        return {}
    if value.startswith("[") and value.endswith("]"):
        if '"' in value:
            try:
                sequence = json.loads(value)
            except (ValueError, RecursionError):
                raise ValueError("unsupported flow sequence") from None
            if not all(isinstance(item, str) for item in sequence):
                raise ValueError("unsupported flow sequence")
            return sequence
        values = value[1:-1].split(",")
        if any(not part.strip() or part.strip().startswith(("'", '"')) for part in values):
            raise ValueError("unsupported flow sequence")
        return [_scalar(part.strip(), track_plain) for part in values]
    if value.startswith(("&", "*", "!", "{", "[", ">", "|", "`")):
        raise ValueError("unsupported YAML construct")
    return PlainScalar(value) if track_plain else value


def documents(text, *, track_plain=False, locations=None):
    """Parse a finite YAML subset. Recognize unsupported shapes instead of guessing."""
    lines = text.splitlines()
    batches = [[]]
    for line, raw in enumerate(lines, 1):
        if raw == "---":
            batches.append([])
        elif raw.strip() and not raw.lstrip().startswith("#"):
            indent = len(raw) - len(raw.lstrip(" "))
            if "\t" in raw[:indent + 1]:
                raise ValueError("unsupported indentation")
            batches[-1].append((indent, raw[indent:], line))

    def block(rows, index, indent, depth, scope=()):
        if depth > 32:
            raise ValueError("unsupported nesting")
        sequence = rows[index][1] == "-" or rows[index][1].startswith("- ")
        result = [] if sequence else {}
        while index < len(rows) and rows[index][0] == indent:
            raw = rows[index][1]
            line = rows[index][2]
            value = _COMMENT.sub(lambda match: "" if match[0].startswith("#") else match[0], raw).rstrip()
            if sequence:
                if value != "-" and not value.startswith("- "):
                    # An indentless mapping value ends at its containing mapping's next key.
                    break
                index += 1
                tail = value[1:].strip()
                key = len(result)
                if _ENTRY.fullmatch(tail):
                    rows.insert(index, (indent + 2, tail, line))
                    tail = ""
            else:
                index += 1
                match = _ENTRY.fullmatch(value)
                if match is None:
                    raise ValueError("unsupported mapping")
                key = _scalar(match[1])
                tail = match[2] or ""
                if key in result:
                    raise ValueError("duplicate mapping key")
            path = (*scope, key)
            multiline = tail in {"|", "|-", "|+", ">", ">-", ">+"}
            if locations is not None:
                locations[path] = (line, multiline)
            if multiline:
                if track_plain:
                    raise ValueError("unsupported proof scalar")
                chunks = []
                if index < len(rows) and rows[index][0] > indent:
                    baseline = rows[index][0]
                    while index < len(rows) and rows[index][0] >= baseline:
                        next_indent, body, _ = rows[index]
                        chunks.append(" " * (next_indent - baseline) + body)
                        index += 1
                value = ("\n" if tail.startswith("|") else " ").join(chunks)
            elif tail:
                value = _scalar(tail, track_plain)
            elif index < len(rows) and (rows[index][0] > indent or (
                    not sequence and rows[index][0] == indent and rows[index][1].startswith("- "))):
                value, index = block(rows, index, rows[index][0], depth + 1, path)
            else:
                value = ""
            if sequence:
                result.append(value)
            else:
                result[key] = value
        return result, index

    for rows in batches:
        if not rows:
            continue
        data, end = block(rows, 0, 0, 0)
        if end != len(rows) or not isinstance(data, dict):
            raise ValueError("unsupported document")
        yield data
