"""Persist and report the state of ordinary single-writer browser builds."""

from hashlib import sha256
import json
import os
from pathlib import Path
import re
from secrets import token_urlsafe
from tempfile import NamedTemporaryFile
from threading import RLock, Thread

from kge_v5.graph.compiler import canonical_json
from kge_v5.sources.registry import RegistryError

from . import build_service, planning, workspace_graphs

_ID = re.compile(r"[A-Za-z0-9_-]{24}")
_KEY = re.compile(r"[A-Za-z0-9:_-]{12,100}")
_ACTIVE = {"queued", "running"}
_BLOCKED = {"ONBOARDING_STALE", "EXISTING_GRAPH_INVALID", "BROWSER_SOURCE_SCOPE_CHANGED",
            "BROWSER_REVIEW_DOCUMENTS_CHANGED", "BROWSER_REVIEW_ALREADY_USED", "INVALID_ARGUMENT",
            "BROWSER_REVIEW_NOT_FOUND", "NEEDS_INPUT", "WORKSPACE_GO_TOPOLOGY_UNSUPPORTED"} | build_service._STALE
_LIMIT = 64
_SCHEMA = "kge-local-workspace-run/1"
_MAX_RECORD = 2 * 1024 * 1024


def _next(previous, state, phase, **details):
    return {**previous, "sequence": previous["sequence"] + 1, "state": state, "phase": phase, **details}


class Runs:
    """Own local state, one worker and the registry of verified graph revisions."""

    def __init__(self, session, *, resume=False):
        self.session = session
        self.directory = planning.local_path(session.output / ".workspace-runs", fresh=not resume)
        self.lock = RLock()
        self.records = {}
        self.graphs = {}
        self.worker = None
        if not resume:
            self.directory.mkdir(mode=0o700)
        try:
            self.lease = self._lease(self.directory / "writer.lock", resume)
        except OSError:
            raise RegistryError("WORKSPACE_ALREADY_OPEN") from None
        try:
            if resume:
                self._resume()
        except BaseException:
            self.lease.close()
            raise

    @staticmethod
    def _lease(path, resume):
        # The OS releases this lease even if the server is interrupted during a build.
        path = planning.local_path(path, fresh=not resume)
        handle = path.open("r+b" if resume else "x+b")
        try:
            if not resume:
                handle.write(b"0")
                handle.flush()
            handle.seek(0)
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            raise
        return handle

    def close(self):
        if self.worker:
            self.worker.join()
        self.lease.close()

    def _reserve(self, record):
        identifier = record["snapshot"]["runId"]
        destination = self.directory / f"{identifier}.json"
        raw = (canonical_json(record) + "\n").encode()
        if len(raw) > _MAX_RECORD:
            raise RegistryError("WORKSPACE_RECORD_BUDGET")
        with NamedTemporaryFile(dir=self.directory, prefix=".run-", delete=False) as temporary:
            temp = Path(temporary.name)
            try:
                temporary.write(raw)
                temporary.flush()
                os.fsync(temporary.fileno())
            except OSError:
                temporary.close()
                temp.unlink(missing_ok=True)
                raise
        try:
            temp.replace(destination)
        finally:
            temp.unlink(missing_ok=True)
        self.records[identifier] = record

    def _load_graph(self, recipe):
        job, subdirectory, kind, revision = (recipe[key] for key in ("job", "directory", "kind", "revision"))
        if not _ID.fullmatch(job) or subdirectory not in ("graph", "package"):
            raise RegistryError("WORKSPACE_GRAPH_INVALID")
        path = planning.local_path(self.session.output / job / subdirectory)
        return workspace_graphs.load(path, kind, revision)

    def _resume(self):
        for path in sorted(self.directory.glob("*.json")):
            try:
                raw = planning._read_file(planning.local_path(path), _MAX_RECORD, "WORKSPACE_RECORD_BUDGET")
                record = json.loads(raw)
                snapshot = record["snapshot"]
                identifier = snapshot["runId"]
                state = snapshot["state"]
                if (raw != (canonical_json(record) + "\n").encode() or record["schemaVersion"] != _SCHEMA
                        or not _ID.fullmatch(identifier) or path.name != f"{identifier}.json"
                        or not _KEY.fullmatch(record["key"]) or not _ID.fullmatch(record["job"])
                        or not re.fullmatch(r"[0-9a-f]{64}", record["digest"])
                        or type(snapshot["sequence"]) is not int or snapshot["sequence"] < 1
                        or state not in _ACTIVE | {"blocked", "failed", "completed", "interrupted"}
                        or len(self.records) >= _LIMIT
                        or any(other["key"] == record["key"] or other["job"] == record["job"]
                               for other in self.records.values())):
                    raise RegistryError("WORKSPACE_JOURNAL_INVALID")
            except (OSError, KeyError, ValueError, TypeError, AttributeError, RecursionError):
                raise RegistryError("WORKSPACE_JOURNAL_INVALID") from None
            self.records[identifier] = record
            if state in _ACTIVE:
                self._update(identifier, "interrupted", "interrupted", error={"code": "WORKSPACE_RESTARTED"})
            elif state == "completed":
                try:
                    if record["graph"]["job"] != record["job"]:
                        raise RegistryError("WORKSPACE_GRAPH_INVALID")
                    graph = self._load_graph(record["graph"])
                    if graph.ref != snapshot["graphRef"] or graph.fingerprint != record["graph"]["fingerprint"]:
                        raise RegistryError("WORKSPACE_GRAPH_INVALID")
                    self.enroll(graph)
                except (KeyError, RegistryError):
                    snapshot = dict(snapshot)
                    del snapshot["graphRef"]
                    self._reserve({**record, "graph": None, "snapshot": _next(
                        snapshot, "failed", "validating-output", error={"code": "WORKSPACE_GRAPH_INVALID"})})

    def _update(self, identifier, state, phase, **details):
        with self.lock:
            record = self.records[identifier]
            self._reserve({**record, "snapshot": _next(record["snapshot"], state, phase, **details)})

    def submit(self, body):
        key = body.get("submissionKey")
        if type(key) is not str or not _KEY.fullmatch(key):
            raise RegistryError("INVALID_WORKSPACE_SUBMISSION")
        request = {name: value for name, value in body.items() if name != "submissionKey"}
        digest = sha256(canonical_json(request).encode()).hexdigest()
        with self.lock:
            for record in self.records.values():
                if record["key"] == key:
                    if record["digest"] != digest:
                        raise RegistryError("WORKSPACE_SUBMISSION_CONFLICT")
                    return record["snapshot"]
                if record["job"] == request.get("job"):
                    raise RegistryError("WORKSPACE_REVIEW_ALREADY_SUBMITTED")
            if len(self.records) >= _LIMIT:
                raise RegistryError("WORKSPACE_RUN_BUDGET")
            if not self.session.operation.acquire(blocking=False):
                raise RegistryError("BROWSER_BUSY")
            try:
                job, _ = self.session._job(request)
                identifier = token_urlsafe(18)
                snapshot = {"runId": identifier, "reviewId": request["reviewId"], "sequence": 1,
                            "state": "queued", "phase": "queued"}
                self._reserve({"schemaVersion": _SCHEMA, "key": key, "digest": digest, "job": job,
                               "snapshot": snapshot})
                self.worker = Thread(target=self._work, args=(identifier, request), name="local-kge-build")
                self.worker.start()
            except BaseException:
                self.session.operation.release()
                raise
            return snapshot

    def _work(self, identifier, request):
        phase = "confirming"

        def progress(stage, **details):
            nonlocal phase
            phase = stage
            self._update(identifier, "running", phase, **details)

        try:
            progress(phase)
            job_id, job = self.session._job(request)
            result = self.session.build(request, progress=progress)
            # Only the compact result goes on disk. Uploaded document data stays
            # in the reviewed package, not in a second submission journal.
            result_view = {field: result[field] for field in (
                "status", "reason", "coverage", "revision", "planId", "adapter", "packageRevision")
                if field in result}
            if result["status"] != "completed":
                self._update(identifier, "blocked", phase, result=result_view)
                return
            progress("validating-output")
            kind = "package" if result.get("packageRevision") else result["adapter"]
            revision = result.get("packageRevision", result["revision"])
            recipe = {"job": job_id, "directory": job.viewer_dir, "kind": kind, "revision": revision}
            graph = self._load_graph(recipe)
            recipe["fingerprint"] = graph.fingerprint
            with self.lock:
                key = (graph.ref["graphId"], graph.ref["revision"])
                if key in self.graphs and self.graphs[key].fingerprint != graph.fingerprint:
                    raise RegistryError("WORKSPACE_GRAPH_REVISION_CONFLICT")
                record = self.records[identifier]
                snapshot = _next(record["snapshot"], "completed", "completed",
                                 result=result_view, graphRef=graph.ref)
                self._reserve({**record, "graph": recipe, "snapshot": snapshot})
                self.enroll(graph)
        except RegistryError as error:
            self._update(identifier, "blocked" if error.code in _BLOCKED else "failed",
                         phase, error={"code": error.code, "fields": list(error.fields)})
        except Exception:
            self._update(identifier, "failed", phase, error={"code": "WORKSPACE_BUILD_FAILED"})
        finally:
            self.session.operation.release()

    def run(self, identifier):
        with self.lock:
            if identifier not in self.records:
                raise RegistryError("WORKSPACE_NOT_FOUND")
            return self.records[identifier]["snapshot"]

    def snapshots(self):
        with self.lock:
            return [record["snapshot"] for record in reversed(self.records.values())]

    def catalog(self):
        with self.lock:
            return [graph.metadata for graph in self.graphs.values()]

    def enroll(self, graph):
        with self.lock:
            key = (graph.ref["graphId"], graph.ref["revision"])
            if key in self.graphs and self.graphs[key].fingerprint != graph.fingerprint:
                raise RegistryError("WORKSPACE_GRAPH_REVISION_CONFLICT")
            self.graphs.setdefault(key, graph)

    def graph(self, graph_id, revision):
        with self.lock:
            if (graph_id, revision) not in self.graphs:
                raise RegistryError("WORKSPACE_NOT_FOUND")
            return self.graphs[(graph_id, revision)]
