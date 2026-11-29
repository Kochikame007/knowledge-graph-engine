"""Compare a published graph to independently authored, pinned semantic expectations."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
from types import SimpleNamespace
import subprocess

from kge_v5.ontology import DEPLOYMENT_VERSION, RELATIONSHIPS, VERSION as LEGACY_ONTOLOGY, binding_target
from kge_v5.semantic import SEMANTIC_VERSION, SHARED_VERSION, asset_id, reference_key, target_key
from kge_v5.source import snapshot_identity


VERSION = 2
REFERENCE_VERSION = 1
NODES = {"InterfaceContract": "contract", "InterfaceOperation": "operation",
         "APIOperation": "operation", "DataContract": "schema"}
EDGES = {
    "DECLARES_OPERATION": ("association", {"InterfaceContract"}, {"InterfaceOperation"}),
    "REQUEST_SCHEMA": ("association", {"InterfaceOperation"}, {"DataContract"}),
    "RESPONSE_SCHEMA": ("association", {"InterfaceOperation"}, {"DataContract"}),
    "IMPLEMENTS_OPERATION": ("implementation", {"CodeSymbol"}, {"InterfaceOperation"}),
    "HANDLED_BY": ("implementation", {"APIOperation", "EntryPoint"}, {"CodeSymbol"}),
    "CALLS": ("call", {"CodeSymbol"}, {"CodeSymbol"}),
    "INVOKES": ("call", {"CodeSymbol", "Invocation"}, {"APIOperation", "InterfaceOperation"}),
    **{kind: ("deployment", *RELATIONSHIPS[kind][0]) for kind in ("DELIVERED_BY", "PRODUCES")},
}
FAMILIES = ("contract", "operation", "schema", "association", "implementation", "call", "deployment", "other")
LEGACY = {"interface": "contract", "operation": "operation", "httpOperation": "operation",
          "schema": "schema", "requestSchema": "association", "responseSchema": "association",
          "implementation": "implementation", "callSite": "call", "configuredDependency": "deployment",
          "kubernetes": "deployment", "terraform": "deployment"}
TYPED = NODES | {kind: rule[0] for kind, rule in EDGES.items()}
WHOLE_FILE_PROOF = frozenset({"InterfaceContract", "InterfaceOperation", "DataContract",
                              "REQUEST_SCHEMA", "RESPONSE_SCHEMA"})
SHA = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")
ARCHIVE_PIN = "c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712"
ASSET_TYPES = {"InterfaceContract": "interface", "InterfaceOperation": "operation", "DataContract": "schema"}


def load(path):
    return json.loads(path.read_bytes())


def location(row):
    path = row.get("path")
    first, last = row.get("startLine"), row.get("endLine")
    if not isinstance(path, str) or not path or "\\" in path or ":" in path or any(
            piece in ("", ".", "..") for piece in path.split("/")):
        return None
    if (first, last) != (None, None) and not (type(first) is type(last) is int and 1 <= first <= last):
        return None
    return path, first, last


def valid_digest(value, pattern=SHA):
    return isinstance(value, str) and bool(pattern.fullmatch(value))


def excerpt_digest(text, first, last):
    if first is not None:
        lines = text.splitlines()
        if last > len(lines):
            return None
        text = "\n".join(lines[first - 1:last])
    return hashlib.sha256(text.encode()).hexdigest()


def key_for(row):
    kind, left, right, site = (row.get(field) for field in ("type", "from", "to", "callSite"))
    if (kind not in TYPED or not all(isinstance(value, str) and value for value in (left, right))
            or (kind in {"CALLS", "INVOKES"}) != (isinstance(site, str) and bool(site))
            or kind not in {"CALLS", "INVOKES"} and site is not None):
        return None
    return kind, left, right, site


def archive_key(row, repo):
    """The archived shared, unversioned demo.proto declarations have exact benchmark identities."""
    kind, subject, target = (row[field] for field in ("kind", "subject", "object"))
    if (kind in {"interface", "schema"} and target == "protobuf"
            and re.fullmatch(r"hipstershop\.\w+", subject)):
        asset = kind
        properties = {"namespace": "hipstershop", "name": subject.split(".")[1], "version": ""}
        return ("InterfaceContract" if kind == "interface" else "DataContract",
                repo, asset_id(asset, repo, properties), None)
    if (kind not in {"operation", "requestSchema", "responseSchema"}
            or not re.fullmatch(r"hipstershop\.\w+\.\w+", subject)):
        return None
    namespace, name, operation = subject.split(".")
    attrs = {"namespace": namespace, "name": name, "version": "", "operation": operation}
    operation_id = asset_id("operation", repo, attrs)
    if kind == "operation" and target == "rpc":
        return "InterfaceOperation", asset_id("interface", repo, attrs), operation_id, None
    if kind in {"requestSchema", "responseSchema"} and re.fullmatch(r"hipstershop\.\w+", target):
        schema_id = asset_id("schema", repo, {**attrs, "name": target.split(".")[1]})
        return "REQUEST_SCHEMA" if kind == "requestSchema" else "RESPONSE_SCHEMA", operation_id, schema_id, None
    return None


def scopes_for(reference, archive_result, graph):
    if archive_result is not None:
        publication = archive_result["publication"]
        source = publication["source"]
        if (publication["revision"] != graph["revision"] or source["commit"] != ARCHIVE_PIN
                or source["commit"] != reference["sourcePin"]
                or source["repositoryId"] != archive_result["repo"]):
            raise ValueError("The archived publication, graph and reference pins disagree.")
        declared = [{**source, "enterpriseId": publication["enterpriseId"]}]
    else:
        if reference.get("semanticReferenceVersion") != REFERENCE_VERSION:
            raise ValueError("Expected semanticReferenceVersion 1 or an archived publication result.")
        declared = reference["sourceScopes"]
    scopes = {}
    for entry in declared:
        repo, enterprise, pin = (entry[field] for field in ("repositoryId", "enterpriseId", "commit"))
        if (repo in scopes or graph["concepts"].get(repo, {}).get("kind") != "Repository"
                or not isinstance(enterprise, str) or not enterprise or not valid_digest(pin, COMMIT)):
            raise ValueError("Source scopes must identify distinct canonical repositories and exact commits.")
        scopes[repo] = {"commit": pin, "snapshotId": snapshot_identity(
            SimpleNamespace(enterprise=enterprise, repository_id=repo, commit=pin))}
    if not scopes:
        raise ValueError("A source scope is required.")
    return scopes


def reference_fact(row, scopes, archive_repo, proof_integrity):
    kind = row["kind"]
    family = LEGACY.get(kind, kind if kind in FAMILIES else "other")
    fact = {"id": row["id"], "family": family, "referenceKind": kind, "evidence": row.get("evidence", [])}
    if archive_repo:
        fact.update(subject=row["subject"], object=row["object"])
        key = archive_key(row, archive_repo)
        anchors = fact["evidence"]
        if key and anchors:
            # The declaration is the second citation; association proof is its operation citation.
            anchor = anchors[0] if key[0] in {"REQUEST_SCHEMA", "RESPONSE_SCHEMA"} else anchors[-1]
            anchors = [{**anchor, "repositoryId": archive_repo}] if anchor["path"] == "protos/demo.proto" else []
    else:
        key = key_for(row.get("canonical", {}))
        anchors = fact["evidence"]
    if not key:
        reason = {
            "implementation": "implementation sample omits exact canonical symbol identity",
            "callSite": "call sample lacks exact canonical caller and occurrence identity",
            "httpOperation": "HTTP sample lacks exact canonical operation owner and identity",
            "configuredDependency": "ontology 1.0–1.2 lacks a typed Kubernetes deployment dependency",
            "kubernetes": "ontology 1.0–1.2 lacks typed Kubernetes resource identities",
            "terraform": "ontology 1.0–1.2 lacks typed Terraform resource identities",
        }.get(kind, "reference fact is outside the supported semantic mappings")
        return {**fact, "reason": reason}
    anchored = []
    for item in anchors:
        repo, loc = item.get("repositoryId"), location(item)
        if repo not in scopes or not loc or not valid_digest(item.get("sha256")):
            return {**fact, "family": TYPED[key[0]], "excludedKey": key,
                    "reason": "reference evidence is incomplete or out of scope"}
        anchored.append({**item, "snapshotId": scopes[repo]["snapshotId"],
                         "integrity": proof_integrity(item, item["sha256"])})
    if not anchored:
        return {**fact, "family": TYPED[key[0]], "excludedKey": key, "reason": "reference evidence is missing"}
    if any(item["integrity"] not in {"not_rehashed", "verified_digest"} for item in anchored):
        return {**fact, "family": TYPED[key[0]], "excludedKey": key, "evidence": anchored,
                "reason": "reference evidence failed pinned blob validation"}
    return {**fact, "family": TYPED[key[0]], "key": key, "evidence": anchored}


class Publication:
    def __init__(self, graph, scopes, blob):
        self.nodes = graph["concepts"]
        self.evidence = graph["evidence"]
        self.scopes = scopes
        self.blob = blob
        self.citation = lru_cache(maxsize=None)(self._citation)
        self.bindings = defaultdict(list)
        for binding in graph.get("bindings", {}).values():
            self.bindings[binding["referenceId"]].append(binding)

    def _citation(self, identifier):
        row = self.evidence.get(identifier)
        if not row:
            return {"id": identifier, "integrity": "missing_record"}
        result = {"id": identifier, **{field: row.get(field) for field in (
            "repositoryId", "snapshotId", "path", "startLine", "endLine", "contentDigest")}}
        scope, loc = self.scopes.get(row.get("repositoryId")), location(row)
        if (not scope or row.get("snapshotId") != scope["snapshotId"] or not loc
                or not valid_digest(row.get("contentDigest"))):
            return {**result, "integrity": "invalid_locator_or_snapshot"}
        return {**result, "integrity": self.proof_integrity(row, row["contentDigest"])}

    def proof_integrity(self, row, expected_digest):
        if not self.blob:
            return "not_rehashed"
        path, first, last = location(row)
        repo = row["repositoryId"]
        try:
            text = self.blob(repo, self.scopes[repo]["commit"], path)
        except (OSError, ValueError, subprocess.CalledProcessError):
            return "source_unavailable"
        if text is None:
            return "not_rehashed"
        digest = excerpt_digest(text, first, last)
        if digest is None:
            return "out_of_range"
        return "verified_digest" if digest == expected_digest else "digest_mismatch"

    def resolve(self, endpoint, allowed):
        target = self.nodes.get(endpoint, {})
        if target.get("kind") != "ExternalReference":
            return endpoint, (), None
        bindings = self.bindings.get(endpoint, ())
        if len(bindings) != 1:
            return endpoint, (), "missing or ambiguous approved reference binding"
        binding = bindings[0]
        target_id = binding_target(binding)
        resolved = self.nodes.get(target_id, {})
        props, goal = target.get("properties", {}), resolved.get("properties", {})
        if not binding.get("approvalId") or resolved.get("kind") not in allowed:
            return endpoint, (), "invalid approved reference binding"
        proof = binding.get("evidenceIds", ())
        expected = set(target.get("evidenceIds", ())) | set(resolved.get("evidenceIds", ()))
        if "targetId" in binding:
            try:
                aligned = target_key(resolved) == reference_key(props)
            except KeyError:
                aligned = False
        else:
            # The canonical 1.0 binding records approval and endpoint IDs, with proof on the endpoints.
            aligned = (props.get("serviceKey") and all(field in props and field in goal and props[field] == goal[field]
                       for field in ("method", "path")) and props.get("version", "") == goal.get("version", ""))
            proof = sorted(expected) if target.get("evidenceIds") and resolved.get("evidenceIds") else ()
        if not aligned or not proof or set(proof) != expected:
            return endpoint, (), "binding identity or evidence is incomplete"
        return target_id, proof, None

    def proof_modes(self, expected, observed):
        """Require independent snapshot-qualified proof on the claim itself."""
        modes = set()
        for anchor in expected["evidence"]:
            mode = None
            for item in observed["evidence"]:
                if any(item[field] != anchor[field] for field in ("repositoryId", "snapshotId", "path")):
                    continue
                if location(item) == location(anchor) and item["contentDigest"] == anchor["sha256"]:
                    mode = "exact_anchor"
                    break
                first, last = anchor.get("startLine"), anchor.get("endLine")
                if first is None or item["integrity"] != "verified_digest" or anchor["integrity"] != "verified_digest":
                    continue
                if item["startLine"] is not None:
                    if item["startLine"] <= first <= last <= item["endLine"]:
                        mode = "bounded_range_coverage"
                elif mode is None and expected["key"][0] in WHOLE_FILE_PROOF:
                    mode = "whole_file_coverage"
            if mode is None:
                return None
            modes.add(mode)
        return sorted(modes)

    def fact(self, row, relation=None):
        kind = relation or row["kind"]
        family = TYPED.get(kind, "other")
        fact = {"id": row["id"], "family": family, "graphType": kind}
        if family == "other":
            return {**fact, "unscored": "graph type is outside the supported semantic mappings"}
        primary = [self.citation(item) for item in row.get("evidenceIds", ())]
        fact["evidence"] = primary
        support = []
        if relation is None:
            key = key_for({"type": kind, "from": row.get("ownerId"), "to": row["id"]})
            owner = self.nodes.get(row.get("ownerId"), {})
            allowed = {"InterfaceContract"} if kind == "InterfaceOperation" else {"Repository", "Module"}
            if kind == "APIOperation":
                allowed = {"Repository", "Application", "Module", "EntryPointGroup"}
            valid = owner.get("kind") in allowed
            if kind in ASSET_TYPES and valid:
                attrs = row.get("properties", {})
                technical = owner.get("ownerId") if kind == "InterfaceOperation" else row["ownerId"]
                try:
                    valid = (row["id"] == asset_id(ASSET_TYPES[kind], technical, attrs)
                             and (kind != "InterfaceOperation"
                                  or owner["id"] == asset_id("interface", technical, attrs)))
                except KeyError:
                    valid = False
        else:
            _, left_kinds, right_kinds = EDGES[kind]
            left = row.get("from")
            right, supporting_ids, reason = self.resolve(row.get("to"), right_kinds)
            key = key_for({"type": kind, "from": left, "to": right, "callSite": row.get("callSite")})
            if reason:
                return {**fact, "reason": reason}
            support = [self.citation(item) for item in supporting_ids]
            if support:
                fact["bindingEvidence"] = support
            valid = (self.nodes.get(left, {}).get("kind") in left_kinds
                     and self.nodes.get(right, {}).get("kind") in right_kinds)
            if kind == "DECLARES_OPERATION":
                valid = valid and self.nodes[right].get("ownerId") == left
            if family == "deployment" and row.get("properties", {}).get("claimClass") != "declared":
                return {**fact, "unscored": "delivery relationship is not explicitly source-declared"}
        if key:
            fact["key"] = key
        if not key or not valid:
            return {**fact, "reason": "invalid endpoint kind, ownership, direction or call-site identity"}
        if (not primary or any(item["integrity"] not in {"verified_digest", "not_rehashed"}
                               for item in primary + support)):
            return {**fact, "reason": "missing, stale or invalid graph evidence"}
        repo = row.get("contributionId")
        if repo and not any(item["repositoryId"] == repo for item in primary):
            return {**fact, "reason": "claim lacks evidence in its own contribution scope"}
        return fact


def compare(graph, reference, *, archive_result=None, blob=None):
    ontology = graph.get("ontologyVersion")
    if ontology not in (LEGACY_ONTOLOGY, SEMANTIC_VERSION, SHARED_VERSION, DEPLOYMENT_VERSION):
        raise ValueError("Unsupported canonical ontology version.")
    scopes = scopes_for(reference, archive_result, graph)
    archive_repo = archive_result["repo"] if archive_result else None
    closed = set() if archive_repo else set(reference.get("completeRelations", ()))
    if not closed <= TYPED.keys():
        raise ValueError("completeRelations contains an unsupported semantic predicate.")
    publication = Publication(graph, scopes, blob)
    families = {name: {status: [] for status in ("matched", "missing", "incorrect", "unresolved", "unscored")}
                for name in FAMILIES}
    expected, observed = defaultdict(list), defaultdict(list)
    excluded = set()
    for row in sorted(reference["assertions"], key=lambda row: row["id"]):
        fact = reference_fact(row, scopes, archive_repo, publication.proof_integrity)
        if "key" in fact:
            expected[fact["key"]].append(fact)
        else:
            if "excludedKey" in fact:
                excluded.add(fact["excludedKey"])
            families[fact["family"]]["unscored"].append({**fact, "side": "reference"})
    candidates = [publication.fact(row) for _, row in sorted(graph["concepts"].items())]
    candidates += [publication.fact(row, row["type"]) for _, row in sorted(graph["assertions"].items())]
    for fact in candidates:
        if "unscored" in fact:
            families[fact["family"]]["unscored"].append({**fact, "side": "graph"})
        elif "key" not in fact:
            families[fact["family"]]["unresolved"].append({**fact, "side": "graph"})
        else:
            observed[fact["key"]].append(fact)
    for key in sorted(expected.keys() | observed.keys(), key=lambda value: tuple(item or "" for item in value)):
        targets, predictions = expected[key], observed[key]
        result = families[TYPED[key[0]]]
        if key in excluded:
            result["unresolved"].append({"reason": "comparison identity has unscored reference evidence",
                                         "references": targets, "predictions": predictions})
        elif len(targets) > 1 or len(predictions) > 1:
            result["unresolved"].append({"key": key, "reason": "duplicate or ambiguous comparison identity",
                                         "references": targets, "predictions": predictions})
        elif not predictions:
            result["missing"].append(targets[0])
        elif "reason" in predictions[0]:
            result["unresolved"].append({"reason": predictions[0]["reason"], "references": targets,
                                         "predictions": predictions})
        elif targets:
            modes = publication.proof_modes(targets[0], predictions[0])
            if modes is None:
                result["unresolved"].append({"reason": "independent proof locator or digest does not match",
                                             "references": targets, "predictions": predictions})
            else:
                result["matched"].append({"reference": targets[0], "prediction": predictions[0], "proofModes": modes})
        elif key[0] in closed:
            result["incorrect"].append(predictions[0])
        else:
            result["unscored"].append({**predictions[0], "side": "graph", "reason": "reference scope is open"})
    denominators = Counter(TYPED[key[0]] for key, rows in expected.items()
                           if len(rows) == 1 and key not in excluded)
    for family, values in families.items():
        comparable = denominators[family]
        closed_hits = sum(match["reference"]["key"][0] in closed for match in values["matched"])
        scored_predictions = closed_hits + len(values["incorrect"])
        values.update({"referenceDenominator": comparable, "predictionDenominator": scored_predictions,
                       "precision": closed_hits / scored_predictions if scored_predictions else None,
                       "recall": len(values["matched"]) / comparable if comparable else None})
    coverage = {repo: {key: report.get(key) for key in ("state", "unsupportedCapabilities", "reasons")}
                for repo, report in graph.get("coverageReports", {}).items() if repo in scopes}
    engineering = {repo: dict(Counter(row["kind"] for row in rows))
                   for repo, rows in graph.get("engineering", {}).items() if repo in scopes}
    return {"comparatorVersion": VERSION, "graphRevision": graph["revision"], "graphOntologyVersion": ontology,
            "scope": scopes,
            "completeRelations": sorted(closed), "coverage": coverage,
            "publicationUnresolvedReferences": graph.get("unresolvedReferences", []),
            "unscoredEngineeringRecordKinds": engineering, "families": families}


def checkout_reader(entries):
    paths = {}
    for entry in entries:
        repo, separator, directory = entry.partition("=")
        if not separator or not repo or not directory or repo in paths:
            raise ValueError("Each --checkout must be a unique REPOSITORY_ID=PATH mapping.")
        paths[repo] = Path(directory).resolve(strict=True)

    @lru_cache(maxsize=None)
    def read(repo, pin, path):
        if repo in paths:
            root = paths[repo]
            return subprocess.check_output(["git", "-c", f"safe.directory={root.as_posix()}",
                                            "-C", str(root), "show", f"{pin}:{path}"],
                                           stderr=subprocess.DEVNULL).decode().replace("\r\n", "\n").replace("\r", "\n")
        return None
    return read


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("graph", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("--archive-result", type=Path, help="Original single-repository publication result")
    parser.add_argument("--checkout", action="append", default=[], metavar="REPOSITORY_ID=PATH")
    args = parser.parse_args()
    result = compare(load(args.graph), load(args.reference),
                     archive_result=load(args.archive_result) if args.archive_result else None,
                     blob=checkout_reader(args.checkout) if args.checkout else None)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
