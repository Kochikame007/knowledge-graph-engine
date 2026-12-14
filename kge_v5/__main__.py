"""Command-line facade over the V5 library workflows."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

from kge_v5.sources import structure
from kge_v5.acquisition.acquisition_library import AcquisitionLibrary, INTERPRETER_VERSION, SEMANTIC_KINDS
from kge_v5.cli_host import LocalHost, read_json
from kge_v5.graph.context import ContextRequest, HarnessContext, ObjectiveRequest
from kge_v5.sources.evidence import reject_sensitive_intake
from kge_v5.graph.explorer import export_explorer
from kge_v5.orchestration.freshness import FreshnessOverlay, refresh_proposal
from kge_v5.sources.inventory import discover_repositories
from kge_v5.acquisition.ingestion_plan import DEFAULT_ASSESSMENT_BATCH_SIZE
from kge_v5.orchestration.lifecycle import (
    GuidedSessions, _inventory_candidate, _location, inventory_scope, preflight, readiness_view,
)
from kge_v5.orchestration.pilot_status import export_status
from kge_v5.sources.onboarding import SourceOnboarding
from kge_v5.graph.ontology import ModelError
from kge_v5.graph.publication import RevisionStore, _file, _immutable, _locked, _read
from kge_v5.graph.query import GraphQuery, TraversalBudget
from kge_v5.orchestration.queue import IngestionQueue
from kge_v5.sources.registry import RegistryError, _authorize, _digest, _load, approve_registry, setup
from kge_v5.orchestration.runtime import IngestionRuntime
from kge_v5.orchestration.direct_http_profile import EXACT_DIRECT_HTTP, ExactDirectHttp, SyntheticDirectHttp
from kge_v5.orchestration.direct_http_review import check_direct_request
from kge_v5.proof.guided_http import (approve_angular_native_selection, approve_relevance_dispatch,
                                     review_angular_native_selection, review_relevance_dispatch)
from kge_v5.providers.local_http_qualification import NativePetclinicHttp
from kge_v5.sources.source import LocalBinding, propose_source_scope
from kge_v5.providers.supervised_exchange import read_response


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise RegistryError("INVALID_ARGUMENT")


def parser():
    root = Parser(prog="python -m kge_v5", description="Onboard, ingest, review and query V5 knowledge.",
                  epilog=("For standalone graphs, run python -m kge_v5 repo-graph --help (local intake) "
                          "or python -m kge_v5 go-graph --help (Go)."))
    root.add_argument("--workspace", required=True, help="Knowledge workspace configured by the host")
    root.add_argument("--host-config", required=True, help="Deployment-owned configuration JSON")
    root.add_argument("--json", action="store_true", help="Emit compact JSON")
    commands = root.add_subparsers(dest="group", required=True)

    def add(group, action=None, *arguments):
        parent = commands.add_parser(group)
        if action is not None:
            parent = parent.add_subparsers(dest="action", required=True)
            return parent
        for argument in arguments:
            parent.add_argument(argument)
        return parent

    def actions(group, definitions):
        nested = add(group, True)
        entries = {}
        for action, arguments in definitions.items():
            item = nested.add_parser(action)
            for argument in arguments.split():
                item.add_argument(argument)
            entries[action] = item
        return entries

    entry = add("setup")
    entry.add_argument("--manifest")
    entry.add_argument("--non-interactive", action="store_true")
    guide = actions("guide", {"start": "", "resume": "id", "status": "id", "export-status": "id",
                              "serve-pilot": "id digest", "serve-native-pilot": "id role",
                              "serve-native-workspace": "role",
                              "assess": "id", "registry": "id",
                              "preflight": "id", "run": "id", "cancel": "id", "discover": "id app_code",
                              "prepare-native": "id digest", "review-native": "id",
                              "approve-native": "id digest candidate",
                              "prepare-relevance": "id digest", "review-relevance": "id",
                              "approve-relevance": "id digest",
                              "defer": "id repository", "retry": "id repository",
                              "structure": "id approval", "structure-propose": "id approval"})
    guide["export-status"].add_argument("--output", required=True)
    for decision in ("accept", "reject", "defer"):
        guide["structure-propose"].add_argument("--" + decision, action="append", default=[])
    guide["preflight"].add_argument("approvals", nargs="*")
    guide["run"].add_argument("digest")
    guide["run"].add_argument("--repository")
    guide["run"].add_argument("--response-file")
    guide["run"].add_argument("--native-approval")
    guide["run"].add_argument("--dispatch-approval")
    guide["resume"].add_argument("--objective-review")
    for item in (guide["start"], guide["resume"]):
        item.add_argument("--manifest")
        item.add_argument("--document")
        item.add_argument("--source", action="append", default=[])
        item.add_argument("--mode", choices=("deterministic", "combined", "adaptive", "declarative"))
        item.add_argument("--profile")
        item.add_argument("--objective")
        item.add_argument("--non-interactive", action="store_true")
    actions("registry", {"review": "id", "approve": "id digest"})
    actions("model", {"diagnose": "profile"})
    actions("acquisition", {"stage": "manifest", "review": "id", "list": "repository", "approve": "id digest",
                            "reject": "id digest", "deprecate": "id digest", "revoke": "id digest"})
    actions("discover", {"repositories": ""})["repositories"].add_argument("--app-code", required=True)
    scope = actions("scope", {"propose": "repository commit", "review": "id", "approve": "id digest",
                              "bind": "repository root"})
    scope["bind"].add_argument("--expected-origin")
    ingest = actions("ingest", {"plan": "", "next": "id", "status": "id", "resume": "id repository"})
    ingest["plan"].add_argument("approvals", nargs="+")
    ingest["next"].add_argument("approvals", nargs="+")
    ingest["resume"].add_argument("--action", dest="transition", default="retry",
                                  choices=("retry", "defer", "cancel", "reject"))
    refresh = actions("refresh", {"plan": "approval previous_commit", "run": "id approval"})
    for item in (ingest["plan"], refresh["plan"]):
        item.add_argument("--mode", choices=("deterministic", "combined"))
        item.add_argument("--profile")
        item.add_argument("--max-files", type=int, default=500)
        item.add_argument("--timeout", type=int, default=30)
    actions("knowledge", {"review": "id", "approve": "id digest", "reject": "id", "publish": "id"})
    actions("rollback", {"propose": "revision"})
    search = commands.add_parser("search")
    search.add_argument("text", nargs="?", default="")
    search.add_argument("--kind")
    search.add_argument("--limit", type=int, default=20)
    search.add_argument("--cursor")
    expand = commands.add_parser("expand")
    expand.add_argument("id")
    expand.add_argument("--expanded", nargs="*", default=[])
    expand.add_argument("--limit", type=int, default=20)
    expand.add_argument("--cursor")
    expand.add_argument("--hierarchy", choices=("all", "ownership", "participation", "implementation"),
                        default="all")
    traverse = commands.add_parser("traverse")
    traverse.add_argument("seeds", nargs="+")
    traverse.add_argument("--target")
    traverse.add_argument("--direction", choices=("outgoing", "incoming", "both"), default="outgoing")
    traverse.add_argument("--type", dest="edge_types", action="append", default=[])
    traverse.add_argument("--include-conditional", action="store_true")
    impact = commands.add_parser("impact")
    impact.add_argument("id")
    for item in (traverse, impact):
        item.add_argument("--depth", type=int, default=3)
    context = actions("context", {"resolve": "discovery", "request": "discovery category",
                                  "objective": "scope objective", "request-scope": "scope category"})
    context["objective"].add_argument("--seed")
    context["objective"].add_argument("--cursor")
    context["resolve"].add_argument("seeds", nargs="+")
    context["resolve"].add_argument("--target")
    context["resolve"].add_argument("--require-type", action="append", default=[])
    context["resolve"].add_argument("--engineering-category")
    engineering = commands.add_parser("engineering")
    engineering.add_argument("id")
    engineering.add_argument("--category")
    engineering.add_argument("--limit", type=int, default=20)
    engineering.add_argument("--cursor")
    connections = commands.add_parser("connections")
    connections.add_argument("id")
    connections.add_argument("--direction", choices=("outgoing", "incoming", "both"), default="both")
    connections.add_argument("--limit", type=int, default=20)
    connections.add_argument("--cursor")
    connections.add_argument("--include-conditional", action="store_true")
    commands.add_parser("history")
    explore = commands.add_parser("explore")
    explore.add_argument("roots", nargs="+")
    explore.add_argument("--output", required=True)
    explore.add_argument("--max-views", type=int, default=40)
    explore.add_argument("--max-bytes", type=int, default=2 * 1024 * 1024)
    explore.add_argument("--section-limit", type=int, default=40)
    return root


class Commands:
    def __init__(self, host, *, refresh_sources=False):
        self.host = host
        self.workspace, self.state, self.enterprise = host.workspace, host.state, host.enterprise
        self.auth = {"actor": host.actor, "policy": host.policy}
        self.service = {"service_actor": host.service_actor, "service_policy": host.service_policy}
        self.store = RevisionStore(self.state / "publication", self.enterprise)
        self.acquisition = AcquisitionLibrary(self.state / "acquisition-library", self.enterprise)
        self.onboarding = SourceOnboarding(self.workspace, self.state / ("refresh-source" if refresh_sources else "source"),
                                           self.enterprise)
        self.queue = IngestionQueue(self.state / "queue", self.workspace, self.enterprise, self.store)
        credential_names = {"KGE_ACCESS_TOKEN", *host.config.get("protectedEnv", [])}
        credential_names.add(host.config.get("inventory", {}).get("tokenEnv"))
        credential_names.update(role.get("tokenEnv") for profile in host.config.get("models", {}).values()
                                for role in profile.values())
        values = [os.environ.get(name, "") for name in credential_names if name]
        native = NativePetclinicHttp.from_host(self.enterprise, host.config["petclinicNativeHttp"]) \
            if "petclinicNativeHttp" in host.config else None
        direct = SyntheticDirectHttp.from_host(self.enterprise, host.config["syntheticDirectHttp"]) \
            if "syntheticDirectHttp" in host.config else None
        exact = ExactDirectHttp.from_host(self.enterprise, host.config["getabreakExactHttp"]) \
            if "getabreakExactHttp" in host.config else None
        if (direct and direct.profile in host.config.get("models", {})
                or EXACT_DIRECT_HTTP in host.config.get("models", {})):
            raise RegistryError("INVALID_LOCAL_HTTP_PROFILE")
        self.runtime = IngestionRuntime(self.onboarding, self.queue, self.store, adapter_factory=host.adapter_factory(),
                                        acquisition=self.acquisition,
                                        native_http=native, direct_native_http=direct, exact_native_http=exact,
                                        protected_values=[value for value in values if value],
                                        assessment_batch_size=host.config.get("assessmentBatchSize",
                                                                              DEFAULT_ASSESSMENT_BATCH_SIZE))
        self.guided = GuidedSessions(self.state / "sessions", self.workspace, self.enterprise, self.queue,
                                     protected_values=self.runtime.protected_values)
        cursor_key = hashlib.sha256(os.environ["KGE_ACCESS_TOKEN"].encode("utf-8")).digest()
        self.context = HarnessContext(self.store, self.state / "intake", cursor_key=cursor_key,
                                      freshness=self._context_freshness, **self.service)

    def _allow(self, operation, scope):
        _authorize(self.host.actor, self.host.policy, operation, scope)

    def _context_freshness(self, repo, revision, actor, policy):
        if not policy(actor, "read_freshness", (self.enterprise, repo)):
            return "unknown"
        active = self.store._pointer()
        if active is None or active["revision"] != revision:
            return "unknown"
        return FreshnessOverlay(self.state / "freshness", self.enterprise).status(
            repo, active=active, actor=actor, policy=policy)["state"]

    def _save(self, prefix, proposal):
        directory = self.state / "requests"
        item = prefix + ":" + proposal["digest"]
        with _locked(directory, "requests.lock"):
            _immutable(_file(directory, item, prefix), proposal)
        return {"id": item, **proposal}

    def _request(self, prefix, item):
        return _read(_file(self.state / "requests", item, prefix))

    def _published(self):
        graph = self.store.published(actor=self.host.service_actor, policy=self.host.service_policy)
        if graph is None:
            raise RegistryError("NOT_FOUND")
        return graph

    def _mode(self, args):
        if args.mode:
            return args.mode
        if args.json or not sys.stdin.isatty():
            raise RegistryError("NEEDS_INPUT", ("mode",))
        print("Deterministic mode runs locally with no model egress. Combined mode sends approved source "
              "to configured roles and may incur provider charges.", file=sys.stderr)
        sys.stderr.write("Mode [deterministic]: ")
        return input().strip() or "deterministic"

    def _query(self, args):
        self._allow("query_knowledge", self.enterprise)
        graph = self._published()
        allowed = lambda kind, key: self.host.policy(
            self.host.actor, "query_" + kind, (self.enterprise, graph["revision"], key))
        cursor_key = bytes.fromhex(self.host.principals[self.host.actor]["tokenSha256"])
        query = GraphQuery(graph, allowed=allowed, cursor_key=cursor_key)
        if args.group == "search":
            return query.discover(args.text, kind=args.kind, limit=args.limit, cursor=args.cursor)
        if args.group == "expand":
            return query.expand(args.id, expanded=args.expanded, limit=args.limit, cursor=args.cursor,
                                hierarchy=args.hierarchy)
        if args.group == "engineering":
            return query.engineering(args.id, category=args.category, limit=args.limit, cursor=args.cursor)
        if args.group == "connections":
            return query.connections(args.id, direction=args.direction, limit=args.limit, cursor=args.cursor,
                                     include_conditional=args.include_conditional)
        budget = TraversalBudget(depth=args.depth)
        if args.group == "impact":
            return query.impact(args.id, budget=budget)
        return query.traverse(args.seeds, target=args.target, direction=args.direction,
                              edge_types=args.edge_types, budget=budget, include_conditional=args.include_conditional)

    def _review(self, proposal):
        fields = ("id", "digest", "baseRevision", "source", "sources", "proposedBy", "diff", "kind",
                  "restoresPublicationId")
        source = proposal["source"]["repositoryId"]
        repos = {item["repositoryId"] for item in proposal.get("sources", [proposal["source"]])}
        graph = proposal["graph"]
        reports = graph.get("coverageReports", {})
        coverage = {repo: {key: reports[repo][key] for key in ("state", "snapshotId", "reasons", "diagnostics")}
                    for repo in sorted(repos) if repo in reports}
        return {**{key: proposal[key] for key in fields if key in proposal},
                "evidence": [record for record in graph["evidence"].values() if record.get("repositoryId") in repos],
                "coverage": coverage if "sources" in proposal else coverage.get(source),
                "unresolvedReferences": [item for item in graph["unresolvedReferences"]
                                         if graph["concepts"][item["referenceId"]].get("contributionId") in repos]}

    def _prompt(self, field):
        sys.stderr.write(field + " (JSON or text): ")
        try:
            answer = input()
        except EOFError:
            return None
        try:
            return json.loads(answer)
        except ValueError:
            return answer or None

    def _guide(self, args):
        if args.action in {"serve-native-pilot", "serve-native-workspace"}:
            from kge_v5.orchestration.native_pilot import NativePilotRun
            from kge_v5.orchestration.pilot_browser import serve

            def reload_principal():
                return Commands(LocalHost(read_json(args.host_config), args.workspace))

            if args.action == "serve-native-workspace":
                if "browserFreshnessDemo" in self.host.config:
                    from kge_v5.orchestration.freshness_workspace import FreshnessWorkspaceRun

                    return serve(FreshnessWorkspaceRun(self, reload_principal, args.role))
                from kge_v5.orchestration.native_workspace import NativeWorkspaceRun

                return serve(NativeWorkspaceRun(self, reload_principal, args.role))
            return serve(NativePilotRun(self, reload_principal, args.id, args.role))
        if args.action in {"review-relevance", "approve-relevance"}:
            ledger = self.store.verification_ledger
            if args.action == "review-relevance":
                return review_relevance_dispatch(ledger, args.id, **self.auth)
            return {"approvalId": approve_relevance_dispatch(ledger, args.id, args.digest, **self.auth)}
        if args.action in {"review-native", "approve-native"}:
            if not (self.runtime.native_http or self.runtime.direct_native_http or self.runtime.exact_native_http):
                raise RegistryError("INVALID_LOCAL_HTTP_PROFILE")
            ledger = self.store.verification_ledger
            if args.action == "review-native":
                return review_angular_native_selection(ledger, args.id, **self.auth)
            approval = approve_angular_native_selection(ledger, args.id, args.digest, args.candidate, **self.auth)
            return {"approvalId": approval}
        if args.action in ("start", "resume"):
            intake = read_json(args.manifest) if args.manifest else {}
            for key in ("mode", "profile", "objective"):
                if (value := getattr(args, key)) is not None:
                    intake[key] = value
            if args.source:
                intake["sources"] = [{"kind": kind, "location": location}
                                     for kind, location in map(_location, args.source)]
            session = self.guided.save(intake, session=getattr(args, "id", None),
                                       document=args.document, objective_review=getattr(args, "objective_review", None),
                                       **self.auth)
            if not (args.json or args.non_interactive) and sys.stdin.isatty():
                for field in session["questions"]:
                    if field not in {"sources", "mode", "profile", "objective"}:
                        continue
                    value = self._prompt("Source path or HTTPS Git URL" if field == "sources" else field)
                    if value is None:
                        continue
                    if field == "sources":
                        kind, location = _location(value)
                        value = [{"kind": kind, "location": location}]
                    session = self.guided.save({field: value}, session=session["id"], **self.auth)
            return session
        session = self.guided.read(args.id, **self.auth)
        if args.action == "serve-pilot":
            from kge_v5.orchestration.pilot_browser import serve_pilot

            identity = self.host.actor, self.enterprise, self.workspace, self.state

            def reload_operator():
                current = Commands(LocalHost(read_json(args.host_config), args.workspace))
                if (current.host.actor, current.enterprise, current.workspace, current.state) != identity:
                    raise RegistryError("ACCESS_DENIED")
                return current

            return serve_pilot(self, reload_operator, session, args.digest)
        if args.action == "export-status":
            version = self._guided_policy_version(self.host.actor)
            html = export_status(session, self.guided, self.store, self.auth, version,
                                 lambda: self._checked_guided_plan(session, self.host.actor),
                                 self.runtime.protected_values)
            with Path(args.output).open("x", encoding="utf-8") as output:
                output.write(html)
            return {"output": args.output}
        if args.action in {"structure", "structure-propose"}:
            if session["intake"].get("profile") == EXACT_DIRECT_HTTP:
                raise RegistryError("GUIDED_HTTP_SCOPE_MISMATCH")
            return self._guided_structure(session, args)
        if args.action == "status":
            if "proposalId" in session:
                history = self.store.history(**self.auth)
                if any(entry["proposalId"] == session["proposalId"] for entry in history):
                    session = {**session, "state": "PUBLISHED"}
            readiness = session.get("readiness")
            details = not readiness or readiness["policyVersion"] == self._guided_policy_version(self.host.actor)
            return self.guided.status(session, include_details=details)
        if args.action == "cancel":
            return self.guided.status(self.guided.cancel(session, **self.auth))
        if args.action in {"defer", "retry"}:
            return self.guided.control_job(session, args.repository, args.action, **self.auth)
        if args.action == "discover":
            self._allow("discover_repositories", (self.enterprise, args.app_code))
            if session["intake"].get("sourceMode") != "PREFIX_DISCOVERY" or session["state"] in {
                    "RUNNING", "FAILED", "CANCELLED", "AWAITING_APPROVAL"}:
                raise RegistryError("INVALID_TRANSITION")
            rule, pairs = inventory_scope(_load(self.workspace, self.enterprise), args.app_code)
            checked = discover_repositories(self.host.inventory(), self.enterprise, rule, pairs, **self.auth)
            scan = {"appCode": args.app_code, "host": rule["host"], "scopeDigest": _digest((rule, pairs)),
                    "result": checked}
            questions = [field for field in session["questions"] if field != "registry.repositoryDiscovery"]
            self.guided.update(session, inventoryScan=scan, questions=questions, **self.auth)
            return checked
        version = self._guided_policy_version(self.host.actor)
        if args.action == "assess":
            return self.guided.assess(session, self.runtime, policy_version=version, **self.auth)
        if args.action in {"prepare-native", "prepare-relevance"}:
            return self.guided.prepare_native(session, args.digest, self.runtime, policy_version=version,
                                              relevance=args.action == "prepare-relevance", **self.auth)
        if args.action == "run":
            response_file = getattr(args, "response_file", None)
            return self.guided.run(session, args.digest, self.runtime, policy_version=version,
                                   repository=getattr(args, "repository", None),
                                   native_approval=getattr(args, "native_approval", None),
                                   dispatch_approval=getattr(args, "dispatch_approval", None),
                                   supervised_response=read_response(response_file) if response_file else None,
                                   **self.auth)
        if args.action == "preflight":
            if session["state"] in {"RUNNING", "WAITING_FOR_RESPONSE", "CANCELLED", "AWAITING_APPROVAL"}:
                raise RegistryError("INVALID_TRANSITION")
            approvals = args.approvals or session.get("readiness", {}).get("approvalIds", ())
            checked = preflight(session, approvals, self.runtime, policy_version=version, **self.auth)
            self.guided.save_readiness(session, checked, **self.auth)
            return readiness_view(checked)
        intake = session["intake"]
        request = intake.get("registry", {})
        if not isinstance(request, dict) or "enterpriseId" in request:
            raise RegistryError("INVALID_SCHEMA", ("registry",))
        repositories = request.get("repositories", [])
        if not isinstance(repositories, list) or any(not isinstance(item, dict) or "id" not in item
                                                     for item in repositories):
            raise RegistryError("INVALID_SCHEMA", ("registry.repositories",))
        registry = _load(self.workspace, self.enterprise)
        known = {item["id"] for item in registry["repositories"]}
        supplied = {item["id"] for item in repositories}
        additional = []
        for item in intake["sources"]:
            if item["repositoryId"] in known | supplied:
                continue
            repository = {"id": item["repositoryId"], "name": structure.repository_name(item)}
            if (scan := session.get("inventoryScan")) and (match := _inventory_candidate(scan, item["location"])):
                repository.update(name=match["name"], providerHost=scan["host"], providerId=match["providerId"])
            additional.append(repository)
        if not request and not additional:
            return {"changes": {}, "required": False}
        return self._save("registry-request", setup(
            self.workspace, {**request, "enterpriseId": self.enterprise,
                             "repositories": [*repositories, *additional]}, **self.auth))

    def _guided_structure(self, session, args):
        self._allow("guide_ingestion", self.enterprise)
        scope, binding, reader = structure.preview(self.runtime, args.approval, **self.auth)
        source = next((item for item in session["intake"]["sources"]
                       if item["repositoryId"] == scope.repository_id), None)
        if source is None or source.get("commit", scope.commit) != scope.commit:
            raise RegistryError("OUTSIDE_REQUESTED_SCOPE")
        if ((source["kind"] == "GIT_URL" and binding.expected_origin != source["location"])
                or (source["kind"] == "LOCAL_PATH" and Path(source["location"]).resolve() != binding.root.resolve())):
            raise RegistryError("SOURCE_IDENTITY_MISMATCH")
        report = structure.discover(reader, _load(self.workspace, self.enterprise))
        if args.action == "structure":
            return report
        decisions = {}
        for choice in ("accept", "reject", "defer"):
            for key in getattr(args, choice):
                if key in decisions:
                    raise RegistryError("INVALID_STRUCTURE_DECISION")
                decisions[key] = choice.upper()
        if not decisions:
            raise RegistryError("NEEDS_INPUT", ("structureDecisions",))
        changes, _ = structure.selection(report, decisions)
        review = {"sourceApprovalId": args.approval, "snapshotId": reader.snapshot_id,
                  "bindingDigest": _digest((str(binding.root.resolve()), binding.expected_origin)),
                  "reportDigest": _digest(report), "decisions": decisions}
        return self._save("registry-request", setup(
            self.workspace, {"enterpriseId": self.enterprise, **changes}, structural_review=review, **self.auth))

    def _verify_structure_review(self, proposal):
        review = proposal["structuralReview"]
        _, binding, reader = structure.preview(self.runtime, review["sourceApprovalId"], **self.auth)
        self.onboarding.resume(review["sourceApprovalId"], actor=proposal["proposedBy"], policy=self.host.policy)
        if (_digest((str(binding.root.resolve()), binding.expected_origin)) != review["bindingDigest"]
                or reader.snapshot_id != review["snapshotId"]):
            raise RegistryError("STRUCTURE_STALE")
        report = structure.discover(reader, _load(self.workspace, self.enterprise))
        if _digest(report) != review["reportDigest"]:
            raise RegistryError("STRUCTURE_STALE")
        changes, accepted = structure.selection(report, review["decisions"])
        if {key: sorted(items, key=lambda item: item["id"]) for key, items in changes.items() if items} != proposal["changes"]:
            raise RegistryError("APPROVAL_MISMATCH")
        return report, accepted

    def _discover(self, app_code):
        self._allow("discover_repositories", (self.enterprise, app_code))
        rule, pairs = inventory_scope(_load(self.workspace, self.enterprise), app_code)
        return discover_repositories(self.host.inventory(), self.enterprise, rule, pairs, **self.auth)

    def run(self, args):
        group = args.group
        action = getattr(args, "action", None)
        if group == "guide":
            return self._guide(args)
        if group == "model":
            return self.host.diagnose_model(args.profile, protected_values=self.runtime.protected_values)
        if group == "acquisition":
            if action == "stage":
                return self.acquisition.stage(read_json(args.manifest), protected_values=self.runtime.protected_values,
                                              **self.auth)
            if action == "review":
                return self.acquisition.get(args.id, **self.auth)
            if action == "list":
                bundles = self.acquisition.available(args.repository, SEMANTIC_KINDS, interpreter_version=INTERPRETER_VERSION,
                                                     ontology_version="1.1", **self.auth)
                return [{"id": item["capability"]["id"], "identity": item["capability"]["manifest"]["identity"],
                         "semanticKinds": item["semanticKinds"], "fingerprint": item["fingerprint"]} for item in bundles]
            decision = {"approve": self.acquisition.approve, "reject": self.acquisition.reject,
                        "deprecate": self.acquisition.deprecate, "revoke": self.acquisition.revoke}[action]
            return decision(args.id, args.digest, **self.auth)
        if group == "setup":
            request = read_json(args.manifest) if args.manifest else {}
            if request.setdefault("enterpriseId", self.enterprise) != self.enterprise:
                raise RegistryError("INVALID_SCOPE")
            interactive = not (args.non_interactive or args.json) and sys.stdin.isatty()
            proposal = setup(self.workspace, request, prompt=self._prompt if interactive else None, **self.auth)
            return self._save("registry-request", proposal)
        if group == "registry":
            operation = "review_registry" if action == "review" else "approve_registry"
            self._allow(operation, self.enterprise)
            proposal = self._request("registry-request", args.id)
            if action == "review":
                if "structuralReview" in proposal:
                    report, _ = self._verify_structure_review(proposal)
                    return {**proposal, "structureReport": report}
                return proposal
            self.workspace.mkdir(parents=True, exist_ok=True)
            return approve_registry(self.workspace, proposal, args.digest, **self.auth,
                                    verify_structure=lambda item: self._verify_structure_review(item)[1])
        if group == "discover":
            return self._discover(args.app_code)
        if group == "scope":
            if action == "bind":
                binding = LocalBinding(args.repository, Path(args.root).absolute(), args.expected_origin)
                self.onboarding.bind(binding, **self.auth)
                return {"repositoryId": args.repository, "bound": True}
            if action == "propose":
                return self._save("scope-request", propose_source_scope(
                    self.workspace, self.enterprise, args.repository, args.commit, **self.auth))
            self._allow("review_source_scope" if action == "review" else "review_source_approval",
                        (self.enterprise, args.id))
            source = self._request("scope-request", args.id)
            if action == "review":
                return source
            return {"approvalId": self.onboarding.approve(source, args.digest, **self.auth)}
        if group in ("ingest", "refresh"):
            if action == "status":
                return self.queue.status(args.id, **self.auth)
            if action == "resume":
                return self.queue.change_job(args.id, args.repository, args.transition, **self.auth)
            if action in ("run", "next"):
                approvals = [args.approval] if group == "refresh" else args.approvals
                return self.runtime.run_next(args.id, approvals, **self.auth)
            refresh = None
            approvals = args.approvals if group == "ingest" else [args.approval]
            change = None
            if group == "refresh":
                scope, binding = self.onboarding.resume(args.approval, **self.auth)
                change = refresh_proposal(self.workspace, self._published(), scope, binding,
                                          args.previous_commit, **self.auth)
                refresh = {scope.repository_id: args.previous_commit}
            plan = self.runtime.create(approvals, mode=self._mode(args), profile=args.profile,
                                       timeout=args.timeout, max_files=args.max_files, refresh_from=refresh, **self.auth)
            return {**plan, "refresh": change} if change is not None else plan
        if group == "knowledge":
            head = {"expected_head": args.expected_head} if hasattr(args, "expected_head") else {}
            if action == "review":
                return self._review(self.store.review(args.id, **self.auth))
            if action == "approve":
                self._allow("approve_change", (self.enterprise, args.id))
                self._check_guided_proposal(args.id)
                return self.store.approve(args.id, args.digest, **self.auth, **head)
            if action == "reject":
                self.store.reject(args.id, **self.auth)
                return {"id": args.id, "state": "REJECTED"}
            self._allow("publish_change", (self.enterprise, args.id))
            self._check_guided_proposal(args.id)
            return self.store.publish(args.id, **self.auth, **head)
        if group == "history":
            return list(self.store.history(**self.auth))
        if group == "rollback":
            return self._review(self.store.propose_rollback(args.revision, **self.auth))
        if group == "context":
            if action == "request":
                return self.context.request_update(args.discovery, args.category, **self.auth)
            if action == "request-scope":
                return self.context.request_scoped_update(args.scope, args.category, **self.auth)
            if action == "objective":
                reject_sensitive_intake(args.objective, self.runtime.protected_values)
                return self.context.resolve_objective(
                    ObjectiveRequest(args.scope, args.objective, args.seed, args.cursor), **self.auth)
            return self.context.resolve(ContextRequest(args.discovery, tuple(args.seeds), args.target,
                                                       tuple(args.require_type),
                                                       engineering_category=args.engineering_category), **self.auth)
        if group == "explore":
            html = export_explorer(self.store, args.roots, max_views=args.max_views, max_bytes=args.max_bytes,
                                   section_limit=args.section_limit, **self.auth, **self.service)
            with Path(args.output).open("x", encoding="utf-8") as output:
                output.write(html)
            return {"output": args.output}
        return self._query(args)

    def _guided_policy_version(self, actor):
        return _digest({"grants": self.host.principals.get(actor, {}).get("grants", {}),
                        "models": self.host.config.get("models", {}),
                        "redactionPolicy": self.host.config.get("protectedEnv", [])})

    def _checked_guided_plan(self, session, actor):
        expected = session["readiness"]
        return preflight(session, [job["approvalId"] for job in expected["jobs"]], self.runtime,
                         actor=actor, policy=self.host.policy, policy_version=self._guided_policy_version(actor),
                         validate_only=True)

    def _check_guided_proposal(self, proposal_id):
        proposal = self.store._proposal(proposal_id)
        report = proposal.get("report")
        if not isinstance(report, dict) or "guidedSessionId" not in report:
            return
        active = self.store._pointer()
        if active and active["proposalId"] == proposal_id:
            return
        actor, policy = proposal["proposedBy"], self.host.policy
        try:
            session = self.guided.read(report["guidedSessionId"], actor=actor, policy=policy)
            if session.get("proposalId") != proposal_id or session["state"] != "AWAITING_APPROVAL":
                raise RegistryError("PLAN_STALE")
            expected = session["readiness"]
            checked = self._checked_guided_plan(session, actor)
            if report["planDigest"] != expected["planDigest"] or expected != checked:
                raise RegistryError("PLAN_STALE")
            if direct := self.runtime.paired_native_profile(expected["profile"]):
                audit, extracts, binding = check_direct_request(self.runtime, direct, session,
                                                                session.get("directNativeApproval"),
                                                                actor=actor, policy=policy)
                if (proposal["graph"]["bindings"].get(binding["id"]) != binding
                        or any(proposal["contributions"].get(repo, {}).get("directNativeReview") != audit
                               for repo in extracts)):
                    raise RegistryError("PLAN_STALE")
        except RegistryError:
            raise RegistryError("PLAN_STALE") from None


def main(argv=None):
    try:
        argv = sys.argv[1:] if argv is None else argv
        if argv and argv[0] in {"go-graph", "repo-graph"}:
            if argv[0] == "go-graph":
                from kge_v5.entrypoints.cli import go_graph as cli
            else:
                from kge_v5.entrypoints.cli import repo_graph as cli
            args = cli.load_parser(Parser).parse_args(argv[1:])
            result = cli.run(args)
        else:
            args = parser().parse_args(argv)
            host = LocalHost(read_json(args.host_config), args.workspace)
            result = Commands(host).run(args)
    except (ModelError, RegistryError) as error:
        print(json.dumps({"error": error.code, "fields": getattr(error, "fields", ())}), file=sys.stderr)
        if error.code in {"ACCESS_DENIED", "AUTHENTICATION_REQUIRED", "SELF_APPROVAL", "MODEL_EGRESS_DENIED"}:
            return 3
        return 2 if error.code in {"INVALID_ARGUMENT", "INVALID_SCHEMA", "NEEDS_INPUT"} else 4
    except (OSError, EOFError, KeyboardInterrupt, KeyError, TypeError, ValueError):
        print(json.dumps({"error": "COMMAND_FAILED", "fields": []}), file=sys.stderr)
        return 5
    print(json.dumps(result, ensure_ascii=True, indent=None if args.json else 2,
                     separators=(",", ":") if args.json else None))
    if argv and argv[0] == "repo-graph":
        if args.command == "build" and args.input is not None:
            return 4 if result["status"] in {"ambiguous", "unsupported", "stale"} else 0
        if args.command == "onboard" and args.onboarding_action == "confirm":
            return 0 if result["status"] == "plan-ready" else 4
        if args.command == "advice-import":
            return 0 if result["validation"] == "validated" else 4
        if args.command in {"agent-task", "mixed-agent"}:
            return 4 if result["status"] in {"withheld", "unavailable"} else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
