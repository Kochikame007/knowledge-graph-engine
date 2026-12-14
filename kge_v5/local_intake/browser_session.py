"""Coordinate local source reviews, builds and graph artifacts for one workspace."""

from argparse import Namespace
import base64
from dataclasses import dataclass
import os
from pathlib import Path
import re
from secrets import token_urlsafe
from threading import Lock

from kge_v5.local.artifacts import write_json_record
from kge_v5.local_go import source
from kge_v5.sources.registry import RegistryError
from kge_v5.sources.source import _git, _portable_parts

from . import build_service, document_batch, existing_graph, onboarding, planning, workspace_graphs, workspace_runs


_MAX_CHECKOUT = 2 * source.MAX_BYTES
_MAX_ARTIFACT = 32 * source.MAX_BLOB
_MAX_REVIEWS = 12


def _text(body, key, maximum):
    value = body.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or len(value) > maximum or any(0xD800 <= ord(c) <= 0xDFFF for c in value):
        raise RegistryError("INVALID_ARGUMENT", (key,))
    return value.strip() or None


def _document_name(value):
    name = _text({"name": value}, "name", 120)
    if not name or _portable_parts(name.encode(), {}) != [name]:
        raise RegistryError("INVALID_ARGUMENT", ("document",))
    if Path(name).suffix.casefold() not in planning._MARKDOWN_FORMATS:
        raise RegistryError("UNSUPPORTED_LOCAL_DOCUMENT_FORMAT", ("document",))
    return name


def _document(upload):
    if upload is None:
        return None, None
    if not isinstance(upload, dict) or set(upload) != {"name", "base64"}:
        raise RegistryError("INVALID_ARGUMENT", ("document",))
    name = _document_name(upload["name"])
    try:
        data = base64.b64decode(upload["base64"], validate=True)
    except (TypeError, ValueError):
        raise RegistryError("INVALID_ARGUMENT", ("document",)) from None
    if len(data) > onboarding.MAX_NOTES_BYTES:
        raise RegistryError("LOCAL_DOCUMENT_BUDGET_EXCEEDED", ("document",))
    return name, data


def _file_list(body, key):
    values = body.get(key, [])
    if not isinstance(values, list) or len(values) > document_batch.MAX_DOCUMENTS:
        raise RegistryError("BROWSER_DOCUMENT_BATCH_LIMIT")
    return values


def _checkout(root, origin, commit):
    """Populate only the bounded pinned tree in the server-owned disposable checkout."""
    _, _, _, rows = source.pinned_tree(root, origin, commit)
    total = 0
    for parts, _, kind, _, size, _ in source.tracked_entries(rows):
        if any(part.casefold() == ".git" for part in parts):
            raise RegistryError("UNSAFE_PATH")
        if kind == b"blob":
            total += int(size)
        if total > _MAX_CHECKOUT:
            raise RegistryError("BROWSER_CHECKOUT_BUDGET_EXCEEDED")
    _git(root, "config", "--local", "core.symlinks", "false")
    _git(root, "read-tree", commit)
    _git(root, "checkout-index", "--all")


@dataclass
class ReviewJob:
    directory: Path
    url: str | None
    checkout: Path
    notes: Path | None
    review_id: str
    document_names: tuple = ()
    result: dict | None = None
    batch: document_batch.Batch | None = None
    viewer_dir: str = "graph"
    existing_graph_context: dict | None = None


class BrowserSession:
    """Keep exact review IDs bound to jobs created by this launcher."""

    def __init__(self, output, agent_port=None, *, checkout=None, existing_package=None,
                 workspace=False, resume=False, retained_graphs=()):
        self.output = output
        self.jobs = {}
        self.attempts = 0
        self.operation = Lock()
        self.agent_port = agent_port
        self.checkout = checkout
        self.existing_package = existing_package
        chosen = planning.git_binding(*checkout)[0] if checkout else None
        self.checkout_label = {key: chosen[key] for key in ("repository", "commit")} if chosen else None
        self.workspace = None
        if workspace:
            store = workspace_runs.Runs(self, resume=resume)
            try:
                for artifact in retained_graphs:
                    store.enroll(artifact)
            except BaseException:
                store.close()
                raise
            self.workspace = store

    def configuration(self):
        return {"checkout": self.checkout_label, "existingGraph": bool(self.existing_package)}

    def preview(self, body):
        repository = _text(body, "repository", 200)
        commit = _text(body, "commit", 40)
        if commit is not None and not re.fullmatch(r"[0-9a-fA-F]{40}", commit):
            raise RegistryError("INVALID_ARGUMENT", ("commit",))
        if self.checkout:
            if repository or commit not in (None, self.checkout[1]):
                raise RegistryError("BROWSER_SOURCE_SCOPE_CHANGED")
            self._check_local_checkout()
            origin = None
        else:
            origin, _ = source.github_url(repository or "")
        use_existing = body.get("useExistingGraph", False)
        if type(use_existing) is not bool or use_existing and not self.existing_package:
            raise RegistryError("EXISTING_GRAPH_NOT_CONFIGURED", ("existingGraph",))
        prior = existing_graph.load(*self.existing_package) if use_existing else None
        goal = _text(body, "goal", 2048)
        if goal is not None:
            goal = onboarding._goal(goal)
        note_name, data = _document(body.get("document"))
        document_names = tuple(_document_name(value) for value in _file_list(body, "graphDocuments"))
        if len({name.casefold() for name in document_names}) != len(document_names):
            raise RegistryError("BROWSER_DUPLICATE_DOCUMENT_NAME")
        if note_name is not None:
            # Discover invalid Markdown/goal input before starting the public fetch.
            list(onboarding._note_goals(data, onboarding.SCHEMA))
        if self.attempts >= _MAX_REVIEWS:
            raise RegistryError("BROWSER_REVIEW_LIMIT")
        self.attempts += 1
        job_id = token_urlsafe(18)
        directory = self.output / job_id
        directory.mkdir()
        checkout = self.checkout[0] if self.checkout else directory / "checkout"
        notes = None
        if note_name is not None:
            upload_dir = directory / "context"
            upload_dir.mkdir()
            notes = upload_dir / note_name
            with notes.open("xb") as file:
                file.write(data)
        if origin:
            source._clone(origin, checkout, commit.lower() if commit else None)
            source.pin_checkout(checkout, origin, commit.lower() if commit else None)
        review = onboarding.run(Namespace(onboarding_action="preview", checkout=checkout, notes=notes,
                                          goal=goal, output=directory / "review"))
        review_id = review["reviewId"]
        job = ReviewJob(directory, origin, checkout, notes, review_id, document_names)
        context = None
        if prior is not None:
            context = existing_graph.review(*prior, review["source"], review_id, note_name, data, self.agent_port)
            job.existing_graph_context = context
            write_json_record(directory / "review", "existing-graph-context.json", context)
        self.jobs[job_id] = job
        candidates = []
        for candidate in review["goal"]["candidates"]:
            cite = candidate["citation"]
            candidates.append({"value": candidate["value"], "form": candidate.get("form", "field"),
                               "citation": {**cite, "path": note_name}})
        return {"job": job_id, "reviewId": review_id,
                "repository": origin.removesuffix(".git") if origin else review["source"]["repository"],
                "commit": review["source"]["commit"], "tree": review["source"]["tree"],
                "document": note_name, "graphDocuments": document_names, "goal": {**review["goal"], "candidates": candidates},
                "nextQuestion": review["nextQuestion"], "existingGraphContext": context}

    def _check_local_checkout(self):
        root, commit, tree = self.checkout
        if source.pin_checkout(root, expected=commit, require_clean=True) != (root, commit, tree):
            raise RegistryError("BROWSER_SOURCE_SCOPE_CHANGED")

    def _job(self, body):
        job_id = _text(body, "job", 24)
        job = self.jobs.get(job_id)
        if job is None:
            raise RegistryError("BROWSER_REVIEW_NOT_FOUND")
        if _text(body, "reviewId", 75) != job.review_id:
            raise RegistryError("INVALID_ONBOARDING_REVIEW")
        return job_id, job

    def build(self, body, *, progress=None):
        job_id, job = self._job(body)
        files = [_document(item) for item in _file_list(body, "documents")]
        if tuple(name for name, _ in files) != job.document_names:
            raise RegistryError("BROWSER_REVIEW_DOCUMENTS_CHANGED")
        use = _text(body, "use", 16)
        replacement = _text(body, "replacement", 2048)
        args = Namespace(onboarding_action="confirm", checkout=job.checkout, notes=job.notes,
                         review=job.directory / "review" / "review.json", review_id=job.review_id,
                         use=use, goal=replacement, output=job.directory / "confirmed",
                         existing_graph_context=job.existing_graph_context)
        if job.result is not None or args.output.exists():
            raise RegistryError("BROWSER_REVIEW_ALREADY_USED")
        review, binding, _, _ = onboarding._verified_review(args)
        allowed = review["nextQuestion"]["choices"] if review["nextQuestion"] else []
        if use and (use not in allowed or use == "replacement") or replacement and (use or "replacement" not in allowed):
            raise RegistryError("INVALID_ARGUMENT", ("goal",))
        if job.existing_graph_context is not None:
            _, prior = existing_graph.load(*self.existing_package)
            if prior != job.existing_graph_context["existingGraph"]:
                raise RegistryError("EXISTING_GRAPH_INVALID", ("existingGraph",))
        if self.checkout:
            self._check_local_checkout()
        else:
            _checkout(job.checkout, job.url, binding["commit"])
        if progress:
            progress("planning")
        plan = onboarding.run(args)
        result = plan
        if plan["status"] == "plan-ready":
            if progress:
                progress("building", planId=plan["planId"])
            result = build_service.build(Namespace(input=job.checkout, output=job.directory / "graph", language=None,
                                         commit=None, plan=args.output / "plan.json", plan_id=plan["planId"],
                                         plan_only=False, objective=None))
        status = {key: result.get(key) for key in ("status", "reason", "coverage", "revision", "planId")}
        status["adapter"] = result["adapter"]["id"] if result.get("adapter") else None
        if job.existing_graph_context is not None:
            status["existingGraphContext"] = {**job.existing_graph_context, "planId": plan["planId"]}
        if result["status"] == "completed":
            status["viewer"] = f"graph/{job_id}/viewer.html"
            if files and status["adapter"] == "java":
                if progress:
                    progress("attaching-documents")
                batch = document_batch.Batch.create(job.directory / "graph", result["revision"], files, self.agent_port)
                package = batch.publish(job.directory / "package")
                job.batch, job.viewer_dir = batch, "package"
                status["packageRevision"] = package["revision"]
                status["batch"] = batch.review()
                self._save_review(job)
            elif files:
                status["batch"] = {"documents": len(files), "attached": 0, "skipped": 0, "duplicates": 0, "requests": 0,
                                   "completedRequests": 0, "unresolved": [],
                                   "warnings": [{"file": name, "reason": "unsupported_graph_adapter"}
                                                for name, _ in files]}
        job.result = status
        return status

    @staticmethod
    def _save_review(job):
        report = job.batch.review()
        for item in report["unresolved"]:
            item.pop("text")
        write_json_record(job.directory, ".document-review.json", report)
        os.replace(job.directory / ".document-review.json", job.directory / "document-review.json")

    def resolve(self, body):
        _, job = self._job(body)
        action = body.get("action")
        key = _text(body, "item", 74)
        target = _text(body, "target", 69)
        if not job.batch or action not in ("attach", "dismiss") or bool(target) != (action == "attach"):
            raise RegistryError("INVALID_ARGUMENT")
        resolution = job.batch.resolve(key, target, job.directory)
        if resolution:
            job.viewer_dir = f"package-{job.batch.edition}"
            job.result["packageRevision"] = resolution["revision"]
        job.result["batch"] = job.batch.review()
        self._save_review(job)
        return job.result

    def artifact(self, job_id):
        job = self.jobs.get(job_id)
        if job is None or not job.result or job.result["status"] != "completed":
            return None
        path = planning.local_path(job.directory / job.viewer_dir / "viewer.html")
        return planning._read_file(path, _MAX_ARTIFACT, "BROWSER_ARTIFACT_BUDGET_EXCEEDED")


def open_session(output, agent_port=None, *, checkout=None, graph_directory=None, graph_revision=None,
                 resume=False, read_go_graphs=()):
    """Validate the source and graph pins before opening the local run store."""
    if agent_port is not None and not 1 <= agent_port <= 65535:
        raise RegistryError("INVALID_ARGUMENT", ("agent_ollama_port",))
    output = planning.local_path(output, fresh=not resume)
    if (graph_directory is None) != (graph_revision is None):
        raise RegistryError("EXISTING_GRAPH_PIN_REQUIRED", ("existingGraph",))
    if checkout is not None:
        checkout = planning.local_path(checkout)
    if graph_directory is not None:
        graph_directory = planning.local_path(graph_directory)
    retained = tuple(workspace_graphs.retained_go(entry) for entry in read_go_graphs)
    if any(output.is_relative_to(path) for path in (checkout, graph_directory, *(graph.directory for graph in retained))
           if path is not None):
        raise RegistryError("OUTPUT_WITHIN_SOURCE")
    selected = source.pin_checkout(checkout, require_clean=True) if checkout is not None else None
    package = (graph_directory, graph_revision) if graph_directory is not None else None
    if not resume:
        try:
            output.mkdir(mode=0o700)
        except FileExistsError:
            raise RegistryError("OUTPUT_NOT_EMPTY") from None
    return BrowserSession(output, agent_port, checkout=selected, existing_package=package,
                          workspace=True, resume=resume, retained_graphs=retained)
