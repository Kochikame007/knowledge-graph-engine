"""Pinned, default-only Maven source layout qualification for mixed intake."""

from pathlib import PurePosixPath
import re


_PROPERTY = re.compile(r"\$\{([A-Za-z0-9_.-]+)\}")
_COORDINATE = re.compile(r"[A-Za-z0-9_.-]+")
_STANDARD = PurePosixPath("src/main/java")


def model(xml):
    ns = "{http://maven.apache.org/POM/4.0.0}" if xml.tag.startswith("{") else ""

    def one(element, path):
        if element is None:
            return None
        matches = element.findall("/".join(ns + name for name in path.split("/")))
        if len(matches) > 1:
            raise ValueError("conflicting default declaration")
        return matches[0] if matches else None

    def text(element, path):
        item = one(element, path)
        if item is None:
            return None
        if len(item) or item.attrib:
            raise ValueError("nonliteral default declaration")
        return (item.text or "").strip()

    parent = one(xml, "parent")
    coordinates = tuple(text(xml, key) for key in ("groupId", "artifactId", "version"))
    ancestry = tuple(text(parent, key) for key in ("groupId", "artifactId", "version")) if parent is not None else None
    if ancestry:
        coordinates = (coordinates[0] or ancestry[0], coordinates[1], coordinates[2] or ancestry[2])
    props = {}
    if (element := one(xml, "properties")) is not None:
        for item in element:
            if ns and not item.tag.startswith(ns):
                continue
            name = item.tag.removeprefix(ns)
            props[name] = None if name in props or len(item) or item.attrib else (item.text or "").strip()
    profiles = xml.findall(f"{ns}profiles/{ns}profile")
    return {"source": text(one(xml, "build"), "sourceDirectory"), "parent": ancestry, "coordinates": coordinates,
            "relativeParent": text(parent, "relativePath"), "properties": props,
            "conditionalLayout": any(profile.find(f"{ns}build/{ns}sourceDirectory") is not None or
                                     profile.find(f"{ns}properties") is not None for profile in profiles)}


def _parent_path(child, declaration):
    if declaration == "":
        raise ValueError("remote parent is outside the pinned layout proof")
    value = "../pom.xml" if declaration is None else declaration
    if value.startswith("/") or "\\" in value or ":" in value or "$" in value:
        raise ValueError("unsupported parent locator")
    parts = list(child.parts)
    for part in PurePosixPath(value).parts:
        if part == "..":
            if not parts:
                raise ValueError("parent escapes the tracked tree")
            parts.pop()
        else:
            parts.append(part)
    if not parts or parts[-1] != "pom.xml":
        raise ValueError("parent must be a tracked Maven manifest")
    return PurePosixPath(*parts).parent


def qualify(root, models):
    """Return ordered witness owners for the inspected default layout."""
    witnesses = set()

    def ancestors():
        current = root
        visited = set()
        while current not in visited:
            visited.add(current)
            witnesses.add(current)
            current_model = models[current]
            yield current_model
            if current_model["parent"] is None:
                return
            parent = _parent_path(current, current_model["relativeParent"])
            expected = current_model["parent"]
            if (parent not in models or not all(value and _COORDINATE.fullmatch(value) for value in expected)
                    or models[parent]["coordinates"] != expected):
                raise ValueError("local parent identity is unproved")
            current = parent
        raise ValueError("cyclic Maven parent layout")

    source = next((item["source"] for item in ancestors() if item["source"] is not None), _STANDARD.as_posix())
    if match := _PROPERTY.fullmatch(source):
        key = match[1]
        source = next((item["properties"][key] for item in ancestors() if key in item["properties"]), None)
    if (not source or PurePosixPath(source) != _STANDARD or ".." in PurePosixPath(source).parts
            or "\\" in source or ":" in source):
        raise ValueError("default source directory is not the standard layout")
    return sorted(witnesses)
