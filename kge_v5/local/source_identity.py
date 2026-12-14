"""Identify a pinned local repository without contacting a remote."""

from kge_v5.local_go.bundle import _id
from kge_v5.local_go.source import github_url
from kge_v5.sources.registry import RegistryError
from kge_v5.sources.source import _git


def repository_identity(root):
    # Inspect local configuration only. An origin is an identity label, never a transport destination here.
    try:
        origin = _git(root, "config", "--local", "--no-includes", "--get", "remote.origin.url")
        normalized, name = github_url(origin.decode().rstrip("\r\n"))
        return _id("repo", normalized.casefold()), name
    except (RegistryError, UnicodeError):
        return _id("repo", root.as_uri()), root.name
