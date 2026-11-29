"""Resolve a bounded relative CommonJS target from approved Git metadata."""

from pathlib import PurePosixPath
import re

from kge_v5.sources.evidence import Locator
from kge_v5.sources.source import _checked_commit, _checkout_root, _portable_parts, _tree


_PART = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*")
_MAX_TREE_BYTES = 4 * 1024 * 1024
_MAX_ENTRIES = 10_000
_REGULAR = (b"100644", b"100755")


def _relative_base(importer, specifier):
    if not isinstance(specifier, str) or len(specifier) > 256 or not specifier.startswith(("./", "../")):
        return None
    parts = list(PurePosixPath(Locator(importer).path).parent.parts)
    operands = specifier.split("/")
    if operands[0] == ".":
        operands.pop(0)
    while operands and operands[0] == "..":
        if not parts:
            return None
        parts.pop()
        operands.pop(0)
    if not operands or any(not _PART.fullmatch(part) for part in operands):
        return None
    return "/".join((*parts, *operands))


class CommonJsTree:
    """Host-only view. Excluded and nonregular entries can obstruct resolution."""

    def __init__(self, reader):
        reader.authorize()
        self.reader = reader
        self.modes = {}
        self.visible = set()
        if reader.inventory["truncated"]:
            return
        binding, commit = reader._binding, reader._scope.commit
        root = _checkout_root(binding)
        _checked_commit(root, commit, binding.expected_origin)
        entries, truncated = _tree(root, commit, _MAX_TREE_BYTES)
        if truncated or len(entries) > _MAX_ENTRIES:
            return
        paths = {}
        for entry in entries:
            metadata, raw_path = entry.split(b"\t", 1)
            path = "/".join(_portable_parts(raw_path, paths))
            self.modes[path] = metadata.split()[0]
        reader.authorize()
        self.visible = {row["path"] for row in reader.inventory["files"]}

    def _regular(self, path):
        return path in self.visible and self.modes.get(path) in _REGULAR

    def resolve(self, importer, specifier):
        """Select a regular tracked JS module. Withhold unsupported loader forms."""
        self.reader.authorize()
        if not self._regular(importer) or not importer.endswith(".js"):
            return None
        base = _relative_base(importer, specifier)
        if not base or any(str(parent) in self.modes for parent in PurePosixPath(base).parents):
            return None
        if base in self.modes or PurePosixPath(base).suffix:
            return base if base.endswith(".js") and self._regular(base) else None
        for suffix in (".js", ".json", ".node"):
            candidate = base + suffix
            if candidate in self.modes:
                return candidate if suffix == ".js" and self._regular(candidate) else None
        if base + "/package.json" in self.modes:
            return None
        candidate = base + "/index.js"
        return candidate if self._regular(candidate) else None

    def package_path(self, module):
        """Return the nearest tracked package manifest, if it is readable."""
        self.reader.authorize()
        if not self._regular(module):
            return None
        for directory in PurePosixPath(module).parents:
            path = (directory / "package.json").as_posix()
            if path in self.modes:
                return path if self._regular(path) else None
        return None
