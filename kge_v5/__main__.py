"""Command-line facade over the V5 library workflows."""

import argparse
import json
import os
from pathlib import Path
import sys

from kge_v5.cli_host import LocalHost, read_json
from kge_v5.context import ContextRequest, HarnessContext
from kge_v5.explorer import export_explorer
from kge_v5.freshness import refresh_proposal
from kge_v5.inventory import discover_repositories
from kge_v5.onboarding import SourceOnboarding
from kge_v5.ontology import ModelError
from kge_v5.publication import RevisionStore, _file, _immutable, _locked, _read
from kge_v5.query import GraphQuery, TraversalBudget
from kge_v5.queue import IngestionQueue
from kge_v5.registry import RegistryError, _authorize, _load, approve_registry, setup
from kge_v5.runtime import IngestionRuntime
from kge_v5.source import LocalBinding, propose_source_scope


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise RegistryError("INVALID_ARGUMENT")


def parser():
    root = Parser(prog="python -m kge_v5", description="Onboard, ingest, review and query V5 knowledge.")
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
    actions("registry", {"review": "id", "approve": "id digest"})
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
    impact = commands.add_parser("impact")
    impact.add_argument("id")
    for item in (traverse, impact):
        item.add_argument("--depth", type=int, default=3)
    context = actions("context", {"resolve": "discovery", "request": "discovery category"})
    context["resolve"].add_argument("seeds", nargs="+")
    context["resolve"].add_argument("--target")
    context["resolve"].add_argument("--require-type", action="append", default=[])
    context["resolve"].add_argument("--engineering-category")
    engineering = commands.add_parser("engineering")
    engineering.add_argument("id")
    engineering.add_argument("--category")
    engineering.add_argument("--limit", type=int, default=20)
    engineering.add_argument("--cursor")
    commands.add_parser("history")
    explore = commands.add_parser("explore")
    explore.add_argument("roots", nargs="+")
    explore.add_argument("--output", required=True)
    return root


class Commands:
    def __init__(self, host):
        self.host = host
        self.workspace, self.state, self.enterprise = host.workspace, host.state, host.enterprise
        self.auth = {"actor": host.actor, "policy": host.policy}
        self.service = {"service_actor": host.service_actor, "service_policy": host.service_policy}
        self.store = RevisionStore(self.state / "publication", self.enterprise)
        self.onboarding = SourceOnboarding(self.workspace, self.state / "source", self.enterprise)
        self.queue = IngestionQueue(self.state / "queue", self.workspace, self.enterprise, self.store)
        credential_names = {"KGE_ACCESS_TOKEN", *host.config.get("protectedEnv", [])}
        credential_names.add(host.config.get("inventory", {}).get("tokenEnv"))
        credential_names.update(role.get("tokenEnv") for profile in host.config.get("models", {}).values()
                                for role in profile.values())
        values = [os.environ.get(name, "") for name in credential_names if name]
        self.runtime = IngestionRuntime(self.onboarding, self.queue, self.store, adapter_factory=host.adapter_factory(),
                                        protected_values=[value for value in values if value])
        self.context = HarnessContext(self.store, self.state / "intake", **self.service)

    def _allow(self, operation, scope):
        _authorize(self.host.actor, self.host.policy, operation, scope)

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
        budget = TraversalBudget(depth=args.depth)
        if args.group == "impact":
            return query.impact(args.id, budget=budget)
        return query.traverse(args.seeds, target=args.target, direction=args.direction,
                              edge_types=args.edge_types, budget=budget)

    def _review(self, proposal):
        fields = ("id", "digest", "baseRevision", "source", "proposedBy", "diff", "kind", "restoresPublicationId")
        source = proposal["source"]["repositoryId"]
        graph = proposal["graph"]
        coverage = graph.get("coverageReports", {}).get(source)
        return {**{key: proposal[key] for key in fields if key in proposal},
                "evidence": [record for record in graph["evidence"].values() if record.get("repositoryId") == source],
                "coverage": None if coverage is None else {key: coverage[key]
                                                            for key in ("state", "snapshotId", "reasons", "diagnostics")},
                "unresolvedReferences": [item for item in graph["unresolvedReferences"]
                                         if graph["concepts"][item["referenceId"]].get("contributionId") == source]}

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

    def run(self, args):
        group = args.group
        action = getattr(args, "action", None)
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
                return proposal
            self.workspace.mkdir(parents=True, exist_ok=True)
            return approve_registry(self.workspace, proposal, args.digest, **self.auth)
        if group == "discover":
            self._allow("discover_repositories", (self.enterprise, args.app_code))
            registry = _load(self.workspace, self.enterprise)
            pairs = {row["id"]: row["code"] for row in registry["appCodes"]
                     if args.app_code in (row["code"], row["id"])}
            if not pairs:
                raise RegistryError("NOT_FOUND")
            if "repositoryDiscovery" not in registry:
                raise RegistryError("NEEDS_INPUT", ("repositoryDiscovery",))
            return discover_repositories(self.host.inventory(), self.enterprise, registry["repositoryDiscovery"],
                                         pairs, **self.auth)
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
            if action == "review":
                return self._review(self.store.review(args.id, **self.auth))
            if action == "approve":
                return self.store.approve(args.id, args.digest, **self.auth)
            if action == "reject":
                self.store.reject(args.id, **self.auth)
                return {"id": args.id, "state": "REJECTED"}
            return self.store.publish(args.id, **self.auth)
        if group == "history":
            return list(self.store.history(**self.auth))
        if group == "rollback":
            return self._review(self.store.propose_rollback(args.revision, **self.auth))
        if group == "context":
            if action == "request":
                return self.context.request_update(args.discovery, args.category, **self.auth)
            return self.context.resolve(ContextRequest(args.discovery, tuple(args.seeds), args.target,
                                                       tuple(args.require_type),
                                                       engineering_category=args.engineering_category), **self.auth)
        if group == "explore":
            html = export_explorer(self.store, args.roots, **self.auth, **self.service)
            with Path(args.output).open("x", encoding="utf-8") as output:
                output.write(html)
            return {"output": args.output}
        return self._query(args)


def main(argv=None):
    try:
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
