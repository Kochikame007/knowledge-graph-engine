"""Persist the assertion IDs visited by an authorized traversal."""

from pathlib import Path

from kge_v5.graph.publication import _file, _immutable, _locked, _read
from kge_v5.sources.registry import RegistryError, _authorize, _digest


class TraversalTraceStore:
    def __init__(self, directory, enterprise):
        self.directory = Path(directory)
        self.enterprise = enterprise

    def traverse(self, query, seeds, *, actor, policy, **options):
        """Run a previously scoped query and retain its visible assertion IDs."""
        _authorize(actor, policy, "record_traversal", (self.enterprise, query.revision))
        result = query.traverse(seeds, **options)
        data = {"enterpriseId": self.enterprise, "revision": result["revision"], "recordedBy": actor,
                "assertionIds": [item["id"] for item in result["assertions"]]}
        trace_id = "trace:" + _digest(data)
        with _locked(self.directory, "trace.lock"):
            _immutable(_file(self.directory, trace_id, "trace"), data)
        return result, trace_id

    def read(self, trace_id, revision, *, actor, policy):
        _authorize(actor, policy, "read_traversal_trace", (self.enterprise, revision, trace_id))
        data = _read(_file(self.directory, trace_id, "trace"))
        if data.get("revision") != revision or data.get("enterpriseId") != self.enterprise:
            raise RegistryError("NOT_FOUND")
        if "trace:" + _digest(data) != trace_id:
            raise RegistryError("STORE_CORRUPT")
        return data["assertionIds"]
