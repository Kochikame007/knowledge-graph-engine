"""Synthetic deployment proof and graph-only controls with different resource names."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from kge_v5.graph.compiler import compile_graph
from kge_v5.graph.ontology import DEPLOYMENT_VERSION, ModelError, build_model, deployment_resource_id
from kge_v5.graph.publication import RevisionStore
from kge_v5.graph.query import GraphQuery
from kge_v5.proof.deployment_declaration import _active_manifest_link
from kge_v5.proof.deployment_manifest import (
    build_units, configured_service, declared_documents, image_workload, manifest_set, selected_service_port,
)
from kge_v5.proof.go_grpc_proof import connection_environment
from kge_v5.sources.registry import RegistryError
from kge_v5.sources.source import SourceScope


CONFIG = """apiVersion: skaffold/v3
kind: Config
metadata:
  name: core
build:
  artifacts:
  - image: client-image
    context: client
  - image: ledger-image
    context: backend
manifests:
  kustomize:
    paths:
    - cluster
"""
INDEX = """apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
- frontend.yaml
- internal.yaml
"""
WORKLOAD = """apiVersion: apps/v1
kind: Deployment
metadata:
  name: {name}
  namespace: accounts
spec:
  selector:
    matchLabels:
      tier: {label}
  template:
    metadata:
      labels:
        tier: {label}
    spec:
      containers:
      - name: worker
        image: {image}
"""
FRONTEND = WORKLOAD.format(name="portal", label="public", image="client-image") + """        env:
        - name: BILLING_ENDPOINT
          value: "ledger-api:7100"
"""
BACKEND = WORKLOAD.format(name="recorder", label="private", image="ledger-image") + """        ports:
        - containerPort: 7200
"""
SERVICE = """apiVersion: v1
kind: Service
metadata:
  name: ledger-api
  namespace: accounts
spec:
  selector:
    tier: private
  ports:
  - port: 7100
    targetPort: 7200
"""
GO = """package main
import (
    "context"
    "os"
    "google.golang.org/grpc"
    api "example.net/api"
)
type Handler struct {
    endpoint string
    transport *grpc.ClientConn
}
func main() {
    ctx := context.Background()
    worker := new(Handler)
    load(&worker.endpoint, "BILLING_ENDPOINT")
    allocate(ctx, &worker.transport, worker.endpoint)
    api.RegisterFrontServer(server, worker)
}
func load(dest *string, key string) {
    value := os.Getenv(key)
    if value == "" { panic(key) }
    *dest = value
}
func allocate(ctx context.Context, c **grpc.ClientConn, addr string) {
    var err error
    *c, err = grpc.NewClient(addr)
    if err != nil { panic(err) }
}
func (h *Handler) send(ctx context.Context, item *api.Item) (string, error) {
    result, err := api.NewLedgerClient(h.transport).Write(ctx, &api.Entry{})
    return result.Id, err
}
"""


class DeploymentProofTests(unittest.TestCase):
    def setUp(self):
        self.blobs = {"cluster/kustomization.yaml": INDEX, "cluster/frontend.yaml": FRONTEND,
                      "cluster/internal.yaml": BACKEND + "---\n" + SERVICE,
                      "client/Dockerfile": "FROM base\n", "backend/Dockerfile": "FROM base\n"}
        self.config, = declared_documents(CONFIG)

    def manifests(self):
        return manifest_set(self.config, "skaffold.yaml", self.blobs.keys(), self.blobs.get)

    def endpoints(self):
        manifests = self.manifests()
        client, container = image_workload(manifests, "client-image")
        server, worker = image_workload(manifests, "ledger-image")
        endpoint = configured_service(manifests, client, container, "BILLING_ENDPOINT")
        selection = selected_service_port(manifests, endpoint[0], endpoint[2], server, worker) if endpoint else None
        return endpoint, selection

    @staticmethod
    def namespace(text, name):
        return text.replace("  namespace: accounts\n", "" if name is None else f"  namespace: {name}\n")

    def namespaced_endpoints(self, caller, service, server, competitor=""):
        self.blobs["cluster/frontend.yaml"] = self.namespace(FRONTEND, caller)
        self.blobs["cluster/internal.yaml"] = (
            self.namespace(BACKEND, server) + "---\n" + self.namespace(SERVICE, service) + competitor
        )
        return self.endpoints()

    def test_distinct_builds_and_exact_namespace_selector_ports(self):
        units = build_units(self.config, "skaffold.yaml", {"client", "backend"}, self.blobs.get)
        self.assertEqual({(item.context, item.image) for item in units},
                         {("client", "client-image"), ("backend", "ledger-image")})
        endpoint, target = self.endpoints()
        self.assertEqual((endpoint[0].name, *endpoint[1:], target), ("ledger-api", "ledger-api:7100", 7100, 7200))
        self.assertEqual([item.context for item in build_units(self.config, "skaffold.yaml", {"client"}, self.blobs.get)],
                         ["client"])

    def test_incomplete_transformed_or_ambiguous_manifest_set(self):
        for replacement in (None, BACKEND + "---\n" + BACKEND, BACKEND + "---\nkind: Pod\napiVersion: v1\n"):
            with self.subTest(replacement=replacement):
                self.blobs["cluster/internal.yaml"] = replacement
                self.assertIsNone(self.manifests())
        self.blobs["cluster/internal.yaml"] = BACKEND + "---\n" + SERVICE
        self.blobs["cluster/kustomization.yaml"] = INDEX + "namePrefix: dev-\n"
        self.assertIsNone(self.manifests())
        self.blobs["cluster/kustomization.yaml"] = INDEX
        self.blobs["cluster/internal.yaml"] += "---\n" + WORKLOAD.format(
            name="ambiguous", label="private", image="different-image")
        self.assertIsNotNone(self.endpoints()[0])
        self.assertIsNone(self.endpoints()[1])

    def test_address_service_port_and_target_port_controls(self):
        for manifest in (SERVICE.replace("namespace: accounts", "namespace: isolated"),
                         SERVICE.replace("port: 7100", "port: 7101"),
                         SERVICE.replace("port: 7100", 'port: "7100"')):
            with self.subTest(manifest=manifest):
                self.blobs["cluster/internal.yaml"] = BACKEND + "---\n" + manifest
                self.assertIsNone(self.endpoints()[0])
        for manifest in (SERVICE.replace("targetPort: 7200", "targetPort: 7201"),
                         SERVICE.replace("targetPort: 7200", 'targetPort: "7200"'),
                         SERVICE.replace("    targetPort: 7200\n", "")):
            with self.subTest(manifest=manifest):
                self.blobs["cluster/internal.yaml"] = BACKEND + "---\n" + manifest
                self.assertIsNotNone(self.endpoints()[0])
                self.assertIsNone(self.endpoints()[1])
        self.blobs["cluster/internal.yaml"] = BACKEND.replace("containerPort: 7200", "containerPort: 7300") + "---\n" + SERVICE
        self.assertIsNone(self.endpoints()[1])
        self.blobs["cluster/frontend.yaml"] = FRONTEND.replace("ledger-api:7100", "wrong-name:7100")
        self.assertIsNone(self.endpoints()[0])

    def test_short_name_checks_potential_namespace_competitors(self):
        for primary, competing in (("accounts", None), (None, "accounts")):
            with self.subTest(primary=primary, competing=competing):
                extra = self.namespace(SERVICE.replace("port: 7100", "port: 7101"), competing)
                self.assertEqual(self.namespaced_endpoints(primary, primary, primary, "---\n" + extra), (None, None))
                self.assertEqual(self.namespaced_endpoints(primary, competing, primary), (None, None))
        for competing, name in (("isolated", "ledger-api"), (None, "unrelated")):
            with self.subTest(competing=competing, name=name):
                extra = self.namespace(SERVICE.replace("name: ledger-api", f"name: {name}"), competing)
                endpoint, selection = self.namespaced_endpoints("accounts", "accounts", "accounts", "---\n" + extra)
                self.assertEqual(endpoint[0].namespace, "accounts")
                self.assertEqual(selection, 7200)

    def test_selector_checks_potential_namespace_competitors(self):
        for primary, competing in (("accounts", None), (None, "accounts")):
            with self.subTest(primary=primary, competing=competing):
                extra = WORKLOAD.format(name="standby", label="private", image="different-image")
                endpoint, selection = self.namespaced_endpoints(
                    primary, primary, primary, "---\n" + self.namespace(extra, competing))
                self.assertEqual(endpoint[0].namespace, primary)
                self.assertIsNone(selection)
                endpoint, selection = self.namespaced_endpoints(primary, primary, competing)
                self.assertEqual(endpoint[0].namespace, primary)
                self.assertIsNone(selection)
        for competing, label in (("isolated", "private"), (None, "unrelated")):
            with self.subTest(competing=competing, label=label):
                extra = WORKLOAD.format(name="standby", label=label, image="different-image")
                endpoint, selection = self.namespaced_endpoints(
                    "accounts", "accounts", "accounts", "---\n" + self.namespace(extra, competing))
                self.assertEqual(endpoint[0].namespace, "accounts")
                self.assertEqual(selection, 7200)

    def test_go_address_must_reach_the_verified_call_connection(self):
        path = "client/application.go"

        def prove(text):
            line = next(i for i, row in enumerate(text.splitlines(), 1) if "NewLedgerClient" in row)
            return connection_environment(text, {"path": path, "startLine": line, "endLine": line},
                                          "Handler.send", {path})

        self.assertEqual(prove(GO), "BILLING_ENDPOINT")
        for old, new in (("grpc.NewClient(addr)", 'grpc.NewClient("ignored")'),
                         ("allocate(ctx, &worker.transport, worker.endpoint)", "if enabled { allocate(ctx, &worker.transport, worker.endpoint) }"),
                         ("worker.endpoint)", "other.endpoint)"),
                         ("api.RegisterFrontServer(server, worker)", "api.RegisterFrontServer(server, replacement)"),
                         ("worker := new(Handler)", 'os.Setenv("BILLING_ENDPOINT", "elsewhere:7100")\n    worker := new(Handler)'),
                         ("worker := new(Handler)", "return\n    worker := new(Handler)"),
                         ("api.RegisterFrontServer(server, worker)", "return\n    api.RegisterFrontServer(server, worker)"),
                         ("os.Getenv(key)", 'os.Getenv("OTHER")'),
                         ("worker := new(Handler)", "allocate := other\n    worker := new(Handler)")):
            with self.subTest(old=old, new=new):
                self.assertIsNone(prove(GO.replace(old, new)))


def _graph(port):
    repo = "repo:fixture"
    nodes = [{"id": repo, "kind": "Repository"},
             {"id": "symbol:client", "kind": "CodeSymbol", "ownerId": repo, "contributionId": repo},
             {"id": "invoke:site", "kind": "Invocation", "ownerId": "symbol:client", "contributionId": repo,
              "semanticSchema": 2, "evidenceIds": ["ev:connection"], "properties": {"protocol": "rpc"}}]
    identities = []
    for kind, name in (("KubernetesService", "ledger-api"), ("KubernetesDeployment", "recorder")):
        props = {"resourceName": name, "namespace": "accounts", "manifestSet": "manifest-set:test",
                 "claimClass": "declared"}
        identity = deployment_resource_id(kind, repo, props)
        identities.append(identity)
        nodes.append({"id": identity, "kind": kind, "ownerId": repo, "contributionId": repo,
                      "evidenceIds": ["ev:manifest"], "properties": props})
    service, workload = identities
    edges = [
        {"id": "assert:configured", "from": "invoke:site", "type": "CONFIGURED_TARGET", "to": service,
         "evidenceIds": ["ev:manifest", "ev:connection"], "contributionId": repo,
         "properties": {"claimClass": "declared", "port": 7100, "protocol": "TCP",
                        "address": "ledger-api:7100", "environmentKey": "BILLING_ENDPOINT"}},
        {"id": "assert:selection", "from": service, "type": "SELECTS_WORKLOAD", "to": workload,
         "evidenceIds": ["ev:manifest"], "contributionId": repo,
         "properties": {"claimClass": "declared", "port": port, "protocol": "TCP", "targetPort": 7200,
                        "container": "worker"}},
    ]
    evidence = {key: {"repositoryId": repo, "snapshotId": "snap:one", "kind": "SOURCE_CODE",
                      "verification": "EVIDENCE_CHECKED"}
                for key in ("ev:manifest", "ev:connection")}
    return {**build_model(nodes, edges, ontology_version=DEPLOYMENT_VERSION), "evidence": evidence}, workload


class DeploymentDeclarationAuthorityTests(unittest.TestCase):
    def test_only_a_supported_live_link_can_select_the_directory(self):
        link = "[Declared set](manifests/)"
        for rendered in (link, "Use the " + link + " for this declared set.", f"<!-- ignored -->\n\n{link}"):
            with self.subTest(rendered=rendered):
                self.assertTrue(_active_manifest_link(rendered, "manifests"))
        for inert in (f"<!-- {link} -->", f"<!--\n{link}\n-->", f"````markdown\n{link}\n````",
                      f"~~~\n{link}\n~~~", f"`{link}`", f"  \t{link}", f"\\{link}", f"!{link}",
                      f"![nested {link}](elsewhere)", f"<script>\n\n{link}\n</script>",
                      f"```\n<!--\n```\n-->\n```\n{link}\n```", "[Docs](./manifests/)"):
            with self.subTest(inert=inert):
                self.assertFalse(_active_manifest_link(inert, "manifests"))


class DeploymentGraphTests(unittest.TestCase):
    def test_port_aware_graph_composition_in_both_directions(self):
        for port, expected in ((7100, True), (7101, False)):
            with self.subTest(port=port):
                model, workload = _graph(port)
                query = GraphQuery(compile_graph(model), allowed=lambda *_: True)
                routes = query.paths("invoke:site", workload)["paths"]
                reverse = query.paths(workload, "invoke:site", direction="incoming")["paths"]
                self.assertEqual(bool(routes), expected)
                self.assertEqual(bool(reverse), expected)
                trace = query.traverse(["invoke:site"], target=workload)
                self.assertEqual(bool(trace["paths"]), expected)

    def test_decisive_citation_redacts_edge_and_dependent_trace(self):
        model, workload = _graph(7100)
        query = GraphQuery(compile_graph(model), allowed=lambda kind, key: (kind, key) != ("evidence", "ev:connection"))
        self.assertFalse(query.paths("invoke:site", workload)["paths"])
        trace = query.traverse(["invoke:site"])
        self.assertNotIn("assert:configured", {edge["id"] for edge in trace["assertions"]})

    def test_raw_1_3_publication_requires_verified_contributions(self):
        model, _ = _graph(7100)
        with TemporaryDirectory() as root:
            store = RevisionStore(Path(root), "enterprise:fixture")
            scope = SourceScope("enterprise:fixture", "registry:test", "repo:fixture", "a" * 40, "reviewer")
            with self.assertRaisesRegex(RegistryError, "^VERIFICATION_REQUIRED$"):
                store.propose(model, scope, base_revision=None, actor="operator", policy=lambda *_: True)

    def test_deployment_citations_must_share_repository_and_snapshot(self):
        for field, invalid in (("repositoryId", "repo:outside"), ("snapshotId", "snap:stale")):
            with self.subTest(field=field):
                model, _ = _graph(7100)
                model["evidence"]["ev:connection"][field] = invalid
                with self.assertRaisesRegex(ModelError, "^INVALID_DEPLOYMENT_EVIDENCE$"):
                    compile_graph(model)
