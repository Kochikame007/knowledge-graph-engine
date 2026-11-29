"""Project an accepted graph into the V5 knowledge workspace layout."""

from pathlib import Path

from kge_v5.graph.compiler import compile_graph
from kge_v5.graph.publication import _atomic, _file, _immutable, _locked, _read
from kge_v5.sources.registry import RegistryError, _authorize


class KnowledgeLayout:
    """Keep generated views separate from the registry and authored Markdown."""

    def __init__(self, workspace, enterprise):
        self.workspace = Path(workspace).resolve()
        self.enterprise = enterprise

    def _directory(self, relative):
        directory = (self.workspace / relative).resolve()
        if directory != self.workspace / relative:
            raise RegistryError("UNSAFE_PATH")
        return directory

    def export(self, store, *, actor, policy):
        """Export the accepted revision. Switch the generated pointer after both files exist."""
        if store.enterprise != self.enterprise:
            raise RegistryError("INVALID_SCOPE")
        _authorize(actor, policy, "export_knowledge_layout", (self.enterprise, self.workspace))
        graph_directory = self._directory("knowledge/graph")
        source_directory = self._directory("knowledge/sources")
        with _locked(graph_directory, "projection.lock"):
            graph = store.published(actor=actor, policy=policy)
            if graph is None:
                raise RegistryError("NOT_FOUND")
            revision = graph["revision"]
            graph_file = _file(graph_directory, revision, "rev")
            evidence_file = _file(source_directory, revision, "rev")
            if graph_file.is_symlink() or evidence_file.is_symlink():
                raise RegistryError("UNSAFE_PATH")
            _immutable(graph_file, {key: value for key, value in graph.items() if key != "evidence"})
            _immutable(evidence_file, graph["evidence"])
            _atomic(graph_directory / "active.json", {"enterpriseId": self.enterprise, "revision": revision})
        return revision

    def read(self, *, actor, policy):
        _authorize(actor, policy, "read_knowledge_layout", (self.enterprise, self.workspace))
        graph_directory = self._directory("knowledge/graph")
        source_directory = self._directory("knowledge/sources")
        active = graph_directory / "active.json"
        if active.is_symlink():
            raise RegistryError("UNSAFE_PATH")
        pointer = _read(active)
        if pointer.get("enterpriseId") != self.enterprise:
            raise RegistryError("INVALID_SCOPE")
        revision = pointer["revision"]
        graph_file = _file(graph_directory, revision, "rev")
        evidence_file = _file(source_directory, revision, "rev")
        if graph_file.is_symlink() or evidence_file.is_symlink():
            raise RegistryError("UNSAFE_PATH")
        graph = {**_read(graph_file), "evidence": _read(evidence_file)}
        if graph.get("revision") != revision or compile_graph(graph) != graph:
            raise RegistryError("STORE_CORRUPT")
        return graph
