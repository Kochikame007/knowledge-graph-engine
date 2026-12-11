"""Pinned, separately versioned application topology projection."""

from collections import Counter
from hashlib import sha256
import posixpath

from kge_v5.local_go import bundle, flask_topology as flask, topology_browser as browser
from kge_v5.local_go import topology_deployment as deployment
from kge_v5.local_go.source import _compose
from kge_v5.sources.evidence import redact
from kge_v5.sources.registry import RegistryError


VERSION = "kge-application-topology/1"
DECLARED_VERSION = "kge-application-topology/2"
ENDPOINTS = {"PAGE_CALLS_ENDPOINT": ("UIPage", "APIEndpoint"), "ENDPOINT_RUN_BY": ("APIEndpoint", "Service")}
DECLARED_ENDPOINTS = {"DECLARED_PAGE_REQUEST_MATCH": ENDPOINTS["PAGE_CALLS_ENDPOINT"],
                      "DECLARED_ENDPOINT_HOSTING": ENDPOINTS["ENDPOINT_RUN_BY"]}
MAX_RECORDS = 4000
MAX_LINES = 12_000


class Projection:
    def __init__(self, base, declarations, tree, inventory, inputs):
        self.base, self.declarations, self.tree, self.inventory = base, declarations, tree, inventory
        self.repository = base["snapshot"]["repositoryId"]
        self.commit = base["snapshot"]["commit"]
        self.existing_files = {node["path"]: node["id"] for graph in (base, declarations)
                               for node in graph["nodes"] if node["kind"] == "File"}
        self.nodes, self.edges, self.evidence = {}, {}, {}
        self.raw, self.text = {}, {}
        self.gaps, self.represented = Counter(), set()
        data, self.withheld = inputs
        self.read_count = len(data)
        self.tracked_count = self.read_count + len(self.withheld)
        self.gaps.update(self.withheld.values())
        for path, value in data.items():
            if redact(path) != path:
                self.gaps["protected_source_path"] += 1
                continue
            raw = bundle._line_bytes(value)
            try:
                if len(raw) > MAX_LINES or b"\0" in value:
                    raise ValueError("source_size_or_encoding")
                self.text[path] = value.decode("utf-8")
                self.raw[path] = raw
            except ValueError:
                self.gaps["source_size_or_encoding"] += 1

    def citations(self, spans):
        ids = []
        for path, first, last in dict.fromkeys(spans):
            if redact(path) != path or not 1 <= first <= last <= len(self.raw[path]):
                raise RegistryError("APPLICATION_TOPOLOGY_EVIDENCE_MISMATCH")
            self.represented.add(path)
            file = self.existing_files.get(path) or bundle._id("file", self.repository, path)
            if path not in self.existing_files:
                self.nodes.setdefault(file, {"id": file, "kind": "File", "path": path, "category": "Application"})
            digest = sha256(b"".join(self.raw[path][first - 1:last])).hexdigest()
            id_ = bundle._id("topology-ev", self.commit, file, first, last, digest)
            self.evidence[id_] = {"id": id_, "fileId": file, "startLine": first, "endLine": last, "sha256": digest,
                                  "method": "static_extraction"}
            ids.append(id_)
        self.check_budget()
        return ids

    def check_budget(self):
        if len(self.nodes) + len(self.edges) + len(self.evidence) > MAX_RECORDS:
            raise RegistryError("APPLICATION_TOPOLOGY_GRAPH_BUDGET")

    def node(self, kind, path, label, owner, identity, spans, **context):
        id_ = bundle._id("topology-node", self.repository, kind, owner, identity)
        self.nodes[id_] = {"id": id_, "kind": kind, "path": path, "name": label, "category": "Application",
                           "evidenceIds": self.citations(spans), **context}
        self.check_budget()
        return id_

    def edge(self, kind, source, target, proof, authority=()):
        if (self.nodes[source]["kind"], self.nodes[target]["kind"]) != (ENDPOINTS | DECLARED_ENDPOINTS)[kind]:
            raise RegistryError("INVALID_APPLICATION_TOPOLOGY")
        qualification = {}
        if kind in DECLARED_ENDPOINTS:
            gaps = [{"kind": reason, "evidenceIds": self.citations(spans)} for reason, spans in authority]
            qualification = {"basis": "explicit_declarations", "effectiveRouting": "unknown", "authorityGaps": gaps}
            proof = (*proof, *(span for _, spans in authority for span in spans))
        evidence = self.citations(proof)
        id_ = bundle._id("topology-edge", self.repository, kind, source, target)
        if id_ in self.edges:
            previous = self.edges[id_]
            evidence = list(dict.fromkeys([*previous["evidenceIds"], *evidence]))
            if qualification:
                qualification["authorityGaps"] = [*previous["authorityGaps"], *[
                    gap for gap in qualification["authorityGaps"] if gap not in previous["authorityGaps"]]]
        self.edges[id_] = {"id": id_, "type": kind, "from": source, "to": target, "evidenceIds": evidence, **qualification}
        self.check_budget()

    def resolve_page(self, template_path, roots, flags, template_proof, page_id, endpoints, proof, included, authority):
        declared = bool(authority)
        try:
            templates, static, static_url = roots
            scripts, inheritance = browser.static_scripts(template_path, templates, static, static_url, self.text, flags,
                                                           declared=declared)
            if not scripts:
                raise flask.Unsupported("no_proved_static_script")
            call_sites = []
            shared = []
            if any(not included(path) for path, *_ in inheritance):
                raise flask.Unsupported("decisive_build_source_excluded")
            for path, ownership in scripts:
                if path not in self.text or not self.raw[path] or not included(path) or not included(ownership[0]):
                    raise flask.Unsupported("static_script_unavailable")
                requests, gaps, opaque_dom = browser.requests(self.text[path], declared=declared,
                                                                allow_opaque_dom=declared and ownership[0] == template_path)
                if ownership[0] != template_path:
                    shared.extend((ownership, (path, 1, len(self.raw[path]))))
                    continue
                if gaps:
                    self.gaps["unsupported_fetch_target_or_options"] += gaps
                dom_gaps = (("opaque_dom_behavior", tuple((path, start, end) for start, end in opaque_dom)),) if opaque_dom else ()
                call_sites.extend((target, ownership, tuple((path, start, end) for start, end in spans), dom_gaps)
                                  for target, spans in requests)
        except flask.Unsupported as error:
            self.gaps[str(error)] += 1
            return
        for target, ownership, request, dom_gaps in call_sites:
            remote = endpoints.get(("GET", target))
            if remote is None:
                self.gaps["no_unique_registered_get"] += 1
            else:
                endpoint, target_proof = remote
                kind = "DECLARED_PAGE_REQUEST_MATCH" if declared else "PAGE_CALLS_ENDPOINT"
                self.edge(kind, page_id, endpoint, (*proof, *template_proof, *inheritance, *shared,
                                                    ownership, *request, *target_proof), (*authority, *dom_gaps))

    def mount_boundary(self, targets, workdir, context, config_path, modules, roots, routes, *, declared=False):
        if not targets:
            return
        decisive, uncertain = set(modules.modules.values()), set()
        # Include the import alternatives that would have made the pinned proof ambiguous.
        import_names = set(modules.modules) | {"flask", "flask_login", "pathlib", "typing"}
        if config_path:
            import_names.update(deployment._CONFIG_IMPORTS)
            if declared:
                import_names.add("gevent")
        for module in import_names:
            stem = posixpath.join(context, *module.split("."))
            decisive.update((stem + ".py", stem + "/__init__.py"))
        decisive.add(config_path or posixpath.join(context, "gunicorn.conf.py"))
        templates, static, static_url = roots
        for _, _, _, _, _, page in routes:
            if page is None:
                continue
            template, flags, _ = page
            try:
                resolved = deployment.relative(templates, template)
                if not resolved.startswith(templates + "/"):
                    raise flask.Unsupported("template_unavailable")
                decisive.add(resolved)
                if resolved not in self.text:
                    raise flask.Unsupported("template_unavailable")
                scripts, inheritance = browser.static_scripts(resolved, templates, static, static_url, self.text, flags,
                                                               declared=declared)
            except flask.Unsupported:
                uncertain.update((templates, static))
                continue
            decisive.update(path for path, *_ in inheritance)
            decisive.update(path for path, _ in scripts)
        deployment.mount_boundary(targets, workdir, context, decisive, uncertain)

    def application(self, manifest, service_name, row, locations, volumes, *, declared=False):
        context, docker, manifest_proof = deployment.service(manifest, service_name, row, locations)
        targets, mount_proof = deployment.service_mounts(manifest, service_name, row.get("volumes", []), locations,
                                                         volumes, self.inventory)
        if docker not in self.text:
            raise flask.Unsupported("dockerfile_unavailable")
        (module, variable), config_path, requirements, workdir, launch, data_paths = deployment.docker_launch(
            docker, self.text[docker], context, self.inventory, declared=declared)
        ignore = next((path for path in (docker + ".dockerignore", posixpath.join(context, ".dockerignore"))
                       if path in self.inventory), None)
        if ignore and ignore not in self.text:
            raise flask.Unsupported("docker_ignore_unavailable")
        rules, ignore_proof = deployment.ignore_rules(ignore, self.text[ignore]) if ignore else ((), ())

        def included(path):
            return not deployment.excluded(path, context, rules)

        config, opaque_hooks = (), ()
        if config_path:
            if config_path not in self.text or not included(config_path):
                raise flask.Unsupported("gunicorn_config_unavailable")
            config, opaque_hooks = deployment.config_support(config_path, self.text[config_path], context, self.inventory,
                                                              declared=declared)
        if requirements and not included(posixpath.join(context, "requirements.txt")):
            raise flask.Unsupported("docker_copy_source_excluded")
        modules = flask.Modules(self.text, self.inventory, context)
        factory_module, factory, entry = flask.entry(modules, module, variable, declared=declared)
        roots, factory_proof, routes, repeated, escapes = flask.application(
            modules, factory_module, factory, module, variable, declared=declared)
        package_proof = modules.package_support()
        if any(not included(path) for path in modules.modules.values()):
            raise flask.Unsupported("decisive_build_source_excluded")
        self.mount_boundary((*targets, *data_paths), workdir, context, config_path, modules, roots, routes, declared=declared)
        deployment_proof = (*manifest_proof, *mount_proof, *launch, *ignore_proof, *config, *entry, *factory_proof, *package_proof)
        authority = ()
        if declared:
            authority = (*escapes, ("declared_launch_effects_unknown", (*manifest_proof, *launch, *config, *entry)))
            if opaque_hooks:
                authority += (("opaque_worker_hook", opaque_hooks),)
            if mount_proof:
                authority += (("mounted_configuration_unknown", mount_proof),)
            self.gaps["effective_routing_unproved"] += 1
        owner = [context, factory_module, factory]
        service_context = {"effectiveRouting": "unknown"} if declared else {}
        service = self.node("Service", manifest, service_name, manifest, service_name, deployment_proof,
                            entryPoint=module + ":" + variable, buildContext=context or ".", **service_context)
        competing = [(method, pattern) for method, pattern, *_ in routes if not flask.route(pattern)]
        endpoints, pages = {}, []
        for method, pattern, path, handler, proof, page in routes:
            proof = (*proof, *package_proof)
            implicit_competitor = ((method == "HEAD" and any(verb == "GET" and flask.may_overlap(other, pattern)
                                                              for verb, other, *_ in routes))
                                   or (method == "OPTIONS" and any(verb != "OPTIONS" and flask.may_overlap(other, pattern)
                                                                   for verb, other, *_ in routes)))
            if (not flask.route(pattern) or redact(pattern) != pattern or repeated[(method, pattern)] != 1
                    or implicit_competitor
                    or any(verb == method and flask.may_overlap(other, pattern) for verb, other in competing)):
                self.gaps["ambiguous_or_unsupported_route"] += 1
                continue
            if pattern == roots[2] or pattern.startswith(roots[2].rstrip("/") + "/"):
                self.gaps["framework_static_route_overlap"] += 1
                continue
            template, flags, template_proof = page if page is not None else (None, None, ())
            if template is not None:
                templates = roots[0]
                try:
                    resolved = deployment.relative(templates, template)
                    if not resolved.startswith(templates + "/") or not self.raw.get(resolved) or not included(resolved):
                        raise flask.Unsupported("template_unavailable")
                except flask.Unsupported as error:
                    self.gaps[str(error)] += 1
                    continue
                id_ = self.node("UIPage", path, pattern, owner, [method, pattern], (*proof, *template_proof,
                                (resolved, 1, len(self.raw[resolved]))), method=method, route=pattern,
                                handler=handler, template=resolved)
                pages.append((resolved, flags, template_proof, id_, proof))
                continue
            id_ = self.node("APIEndpoint", path, method + " " + pattern, owner, [method, pattern], proof,
                            method=method, route=pattern, handler=handler)
            endpoints[method, pattern] = id_, proof
            self.edge("DECLARED_ENDPOINT_HOSTING" if declared else "ENDPOINT_RUN_BY", id_, service,
                      (*proof, *deployment_proof), authority)
        for template, flags, template_proof, id_, proof in pages:
            self.resolve_page(template, roots, flags, template_proof, id_, endpoints, proof, included, authority)

    def run(self):
        manifests = sorted(path for path in self.text if _compose(path))
        for path in manifests:
            if path.endswith((".override.yml", ".override.yaml")):
                self.gaps["compose_override_requires_merge"] += 1
                continue
            stem, _ = posixpath.splitext(path)
            if (stem.endswith(("/compose", "/docker-compose")) or stem in {"compose", "docker-compose"}) and any(
                    stem + ".override" + suffix in self.inventory for suffix in (".yaml", ".yml")):
                self.gaps["compose_override_requires_merge"] += 1
                continue
            try:
                rows, locations, volumes = deployment.compose(path, self.text[path])
            except flask.Unsupported as error:
                self.gaps[str(error)] += 1
                continue
            for key, row in sorted(rows.items()):
                try:
                    self.application(path, key, row, locations, volumes)
                except flask.Unsupported:
                    try:
                        self.application(path, key, row, locations, volumes, declared=True)
                    except flask.Unsupported as error:
                        self.gaps[str(error)] += 1
        return self.result()

    def result(self):
        version = DECLARED_VERSION if any(node.get("effectiveRouting") for node in self.nodes.values()) else VERSION
        endpoints = ENDPOINTS | DECLARED_ENDPOINTS if version == DECLARED_VERSION else ENDPOINTS
        artifact = {"schemaVersion": version, "snapshot": self.base["snapshot"], "tree": self.tree,
                    "baseRevision": bundle.revision(self.base), "declarationsRevision": self.declarations["revision"],
                    "nodes": sorted(self.nodes.values(), key=lambda row: row["id"]),
                    "edges": sorted(self.edges.values(), key=lambda row: row["id"]),
                    "evidence": sorted(self.evidence.values(), key=lambda row: row["id"])}
        artifact["revision"] = "topology:" + bundle._digest(artifact)
        node_kinds = {"File"}
        node_kinds.update(kind for pair in endpoints.values() for kind in pair)
        report = {"trackedCandidates": self.tracked_count, "readCandidates": self.read_count,
                  "representedFiles": sorted(self.represented), "omissions": dict(sorted((+self.gaps).items())),
                  "nodeCounts": bundle.counts(artifact["nodes"], "kind"),
                  "edgeCounts": bundle.counts(artifact["edges"], "type"), "citationCount": len(self.evidence),
                  "vocabulary": {"schemaVersion": version, "nodeKinds": sorted(node_kinds),
                                 "predicates": {key: {"sourceKind": left, "targetKinds": [right]}
                                                for key, (left, right) in endpoints.items()}},
                  "runtime": "unknown"}
        return artifact, report


def build(base, declarations, tree, inventory, inputs):
    projection = Projection(base, declarations, tree, inventory, inputs)
    try:
        return projection.run()
    except RegistryError as error:
        if error.code != "APPLICATION_TOPOLOGY_GRAPH_BUDGET":
            raise
        projection.nodes.clear()
        projection.edges.clear()
        projection.evidence.clear()
        projection.represented.clear()
        projection.gaps["application_graph_budget"] += 1
        return projection.result()
