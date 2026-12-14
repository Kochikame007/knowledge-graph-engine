"""Shared output checks and byte-stable records for local artifacts."""

from kge_v5.graph.compiler import canonical_json
from kge_v5.sources.registry import RegistryError


def require_empty_output(directory):
    if directory.is_symlink() or directory.exists() and (
            not directory.is_dir() or any(directory.iterdir())):
        raise RegistryError("OUTPUT_NOT_EMPTY")
    if not directory.parent.is_dir():
        raise RegistryError("OUTPUT_PARENT_MISSING")


def write_json_record(folder, name, value):
    (folder / name).write_bytes((canonical_json(value) + "\n").encode())
