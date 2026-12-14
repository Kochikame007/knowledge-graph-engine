"""Pin one complete inventory and qualify disjoint inputs for existing graph extractors."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
from pathlib import PurePosixPath
from xml.etree import ElementTree

from kge_v5.acquisition.build_delivery import _maven
from kge_v5.local.source_identity import repository_identity
from kge_v5.local_go import declared_text, proof as go_proof, source
from kge_v5.local_go.bundle import _id
from kge_v5.local_java import proof as java_proof
from kge_v5.local_java.build_service import eligible_source
from kge_v5.sources.registry import RegistryError
from kge_v5.sources.source import _excluded

from . import mixed_maven, planning


MAX_SCOPES = 8
MAX_READABLE_MANIFESTS = 128
MAX_MANIFEST_BYTES = 4 * source.MAX_BLOB
_MANIFESTS = {"go.mod": "go", "pom.xml": "java"}


@dataclass(frozen=True)
class Intake:
    pinned: tuple
    repository: tuple
    inventory: dict
    rows: dict
    scopes: tuple
    diagnostics: dict
    binding: dict

    def scoped_pin(self, scope):
        return (*self.pinned[:3], [self.rows[path] for path in scope["paths"]
                                  if self.inventory[path]["state"] == "detected"])


def _lane(path):
    if path.name in _MANIFESTS:
        return _MANIFESTS[path.name]
    return {".go": "go", ".java": "java"}.get(path.suffix)


def _nearest(path, roots):
    return next((parent for parent in path.parents if parent in roots), None)


def _parse(path, data):
    text = data.decode("utf-8-sig")
    if path.name == "go.mod":
        (_, module), _, _, replacements, issues = declared_text.module(text.splitlines())
        if issues["unsupported_replacement"] or any(right[0].startswith(("./", "../")) or left[0] == module
                                                    for _, left, right in replacements):
            raise ValueError("unproved Go module replacement")
        return module, (), (), None
    fact = next(item for item in _maven(path.as_posix(), text, literal_modules=True)
                if item["kind"] == "build.maven-project")
    xml = ElementTree.fromstring(text)
    layout = mixed_maven.model(xml)
    for item in xml.iter():
        item.tag = item.tag.rsplit("}", 1)[-1]
    if (any(not (item.text or "").strip() for item in xml.findall("modules/module"))
            or any(not java_proof._literal_module(name) for name in fact["modules"])):
        raise ValueError("unsupported Maven reactor")
    children = tuple(path.parent / name for name in fact["modules"])
    if len(set(children)) != len(children):
        raise ValueError("duplicate Maven module authority")
    profile_paths = tuple(path.parent / value for item in xml.findall("profiles/profile/modules/module")
                          if java_proof._literal_module(value := (item.text or "").strip()))
    return fact["artifactId"], children, profile_paths, layout


def _reactors(parsed, java_roots, unassessed, diagnostics):
    owners = defaultdict(list)
    for parent, manifest in parsed.items():
        if parent in java_roots:
            for child in manifest[1]:
                owners[child].append(parent)
    profile_only = {child for item in parsed.values() for child in item[3]} - owners.keys()
    for root in profile_only:
        diagnostics[(root / "pom.xml").as_posix()] = "PROFILE_ONLY_MAVEN_MODULE"
    for root in sorted(java_roots - owners.keys() - profile_only):
        if root not in parsed:
            continue
        pending, members = [root], set()
        while pending:
            component = pending.pop()
            if component in members or component not in parsed or component not in java_roots or len(owners[component]) > 1:
                diagnostics[(root / "pom.xml").as_posix()] = "MAVEN_REACTOR_INCOMPLETE_OR_CONFLICTING"
                break
            members.add(component)
            pending.extend(parsed[component][1])
        else:
            if any(unassessed.intersection(component.parents) for component in members):
                diagnostics[(root / "pom.xml").as_posix()] = "MAVEN_ANCESTOR_AUTHORITY_UNASSESSED"
            elif len(members) > 1:
                yield root, members
            else:
                diagnostics[(root / "pom.xml").as_posix()] = "MAVEN_REACTOR_CHILD_REQUIRED"


def discover(checkout, commit):
    if not source._OID.fullmatch(commit.encode("ascii", errors="replace")):
        raise RegistryError("INVALID_COMMIT")
    pinned = source.pinned_tree(checkout, expected=commit, require_clean=True)
    root, commit, tree, raw_rows = pinned
    repository = repository_identity(root)
    inventory, rows, manifests, diagnostics = {}, {}, {}, {}
    roots = {"go": set(), "java": set()}
    for row, entry in zip(raw_rows, source.tracked_entries(raw_rows), strict=True):
        parts, name, kind, oid, raw_size, regular = entry
        path = PurePosixPath(name)
        lane = _lane(path)
        size = None if raw_size == b"-" else int(raw_size)
        excluded = not regular or _excluded(parts) or any(part.startswith(".") for part in parts)
        state = "excluded" if excluded else "detected" if lane else "unsupported"
        reason = ("nonregular_git_entry" if not regular else "excluded_path") if excluded else None
        if not excluded and lane == "go" and (path.name.endswith("_test.go")
                or any(part == "testdata" or part.startswith("_") for part in parts)):
            state, reason = "excluded", "outside_ordinary_go_profile"
        if not excluded and lane == "java" and path.suffix == ".java":
            outside = eligible_source(parts, "java", regular)
            if outside:
                state, reason = "excluded", outside
        inventory[name] = {"path": name, "mode": row[:6].decode(), "kind": kind.decode(), "objectId": oid.decode(),
                           "bytes": size, "category": lane or path.suffix.casefold().lstrip(".") or "other",
                           "detected": lane is not None, "state": state, "reason": reason,
                           "adapterAdmitted": False, "represented": False}
        rows[name] = row
        if path.name in _MANIFESTS:
            roots[lane].add(path.parent)
            manifests[path] = lane, (oid, size)

    planning.check_checkout(root, commit, inventory.values())
    available = {}
    manifest_counts = Counter({"detected": len(manifests)})
    for path, entry in manifests.items():
        if inventory[path.as_posix()]["state"] == "excluded":
            manifest_counts["excluded"] += 1
        elif entry[1][1] > source.MAX_BLOB:
            manifest_counts["oversized"] += 1
            diagnostics[path.as_posix()] = "MANIFEST_BYTE_BUDGET"
        else:
            available[path] = entry
    manifest_counts["bodyEligible"] = len(available)
    if len(available) > MAX_READABLE_MANIFESTS:
        diagnostics["inventory"] = "MANIFEST_COUNT_BUDGET"
    elif sum(size for _, (_, size) in available.values()) > MAX_MANIFEST_BYTES:
        diagnostics["inventory"] = "MANIFEST_BYTE_BUDGET"
    parsed = {"go": {}, "java": {}}
    read = 0
    if "inventory" not in diagnostics:
        for path, (lane, (oid, size)) in available.items():
            name = path.as_posix()
            data = source._blob(root, oid, size)
            read += size
            manifest_counts["read"] += 1
            try:
                label, children, profiles, layout = _parse(path, data)
            except (ValueError, ElementTree.ParseError, StopIteration):
                diagnostics[name] = "UNSUPPORTED_MANIFEST"
                continue
            parsed[lane][path.parent] = label, children, sha256(data).hexdigest(), profiles, layout
            manifest_counts["parsed"] += 1
    # Build ownership by path once. Later inclusion never derives a path supplied by the peer.
    roots["java"].update(child for item in parsed["java"].values() for child in item[3])
    partitions = defaultdict(list)
    for path, record in inventory.items():
        if record["detected"]:
            lane = record["category"]
            relative = PurePosixPath(path)
            owner = _nearest(relative, roots[lane])
            if (lane == "java" and owner is not None and relative.suffix == ".java" and record["state"] == "detected"
                    and relative.relative_to(owner).parts[:3] != ("src", "main", "java")):
                record.update(state="excluded", reason="outside_owned_maven_main_java_layout")
            partitions[lane, owner].append(path)

    scopes = []
    if parsed["go"]:
        try:
            go_proof.parser()
        except RegistryError as error:
            diagnostics["go"] = error.code
            parsed["go"].clear()
    workspaces = {PurePosixPath(path).parent for path, row in inventory.items()
                  if PurePosixPath(path).name == "go.work" and row["state"] != "excluded"}
    candidates = [("go", path, {path}) for path in parsed["go"]
                  if not any(work == path or work in path.parents for work in workspaces)]
    for path in parsed["go"]:
        if any(work == path or work in path.parents for work in workspaces):
            diagnostics[(path / "go.mod").as_posix()] = "GO_WORKSPACE_SCOPE_UNSUPPORTED"
    unassessed_java = {path.parent for path in manifests if path.name == "pom.xml" and path.parent not in parsed["java"]}
    candidates.extend(("java", path, members) for path, members in _reactors(
        parsed["java"], roots["java"], unassessed_java, diagnostics))
    for lane, path, members in sorted(candidates, key=lambda item: (item[0], item[1])):
        layouts = {}
        if lane == "java":
            models = {member: parsed[lane][member][4] for member in members}
            for member in sorted(members):
                if not any(name.endswith(".java") and inventory[name]["state"] == "detected"
                           for name in partitions[lane, member]):
                    continue
                try:
                    lineage = mixed_maven.qualify(member, models)
                except ValueError:
                    diagnostics[(member / "pom.xml").as_posix()] = "MAVEN_DEFAULT_LAYOUT_UNPROVED"
                else:
                    layouts[member] = lineage
        names = sorted(name for member in members for name in partitions[lane, member]
                       if lane != "java" or not name.endswith(".java") or member in layouts)
        selected = [name for name in names if inventory[name]["state"] == "detected"]
        manifest = path / ("go.mod" if lane == "go" else "pom.xml")
        source_names = [name for name in selected if name.endswith(".go" if lane == "go" else ".java")]
        if not source_names or lane == "java" and all(_nearest(PurePosixPath(name), members) == path for name in source_names):
            diagnostics[manifest.as_posix()] = "NO_SUPPORTED_SOURCE_IN_SCOPE"
            continue
        if any(inventory[name]["bytes"] > source.MAX_BLOB for name in selected) or sum(
                inventory[name]["bytes"] for name in selected) > source.MAX_BYTES:
            diagnostics[manifest.as_posix()] = "SCOPE_BLOB_BUDGET"
            continue
        scopes.append(_scope(repository, path, lane, members, names, source_names, parsed, inventory, layouts))
    if len(scopes) > MAX_SCOPES:
        diagnostics["inventory"] = "SCOPE_COUNT_BUDGET"
        scopes = []
    if 2 * read + sum(inventory[name]["bytes"] for scope in scopes for name in scope["paths"]
                      if inventory[name]["state"] == "detected") > source.MAX_BYTES:
        diagnostics["inventory"] = "ADMITTED_BODY_BUDGET"
        scopes = []
    counts = dict(Counter(item["state"] for item in inventory.values()))
    basis = {"repositoryId": repository[0], "commit": commit, "tree": tree,
             "inventoryId": _id("inventory", inventory), "scopeId": _id("scope-set", scopes),
             "trackedEntries": len(inventory), "initialCounts": counts, "manifestBytesRead": read,
             "manifestCounts": dict(manifest_counts),
             "limits": {"entries": source.MAX_ENTRIES, "scopes": MAX_SCOPES, "blobBytes": source.MAX_BLOB,
                        "admittedBytes": source.MAX_BYTES, "readableManifestEntries": MAX_READABLE_MANIFESTS}}
    return Intake(pinned, repository, inventory, rows, tuple(scopes), diagnostics, basis)


def _scope(repository, root, lane, members, paths, source_names, parsed, inventory, layouts):
    capability = ("bounded-static-Go" if lane == "go" else "literal-Maven-reactor-and-static-Spring")
    manifest_name = "go.mod" if lane == "go" else "pom.xml"
    witnesses = []
    for member in sorted(members):
        path = (member / manifest_name).as_posix()
        label, children, digest, profiles, model = parsed[lane][member]
        witnesses.append({"path": path, "label": label, "sha256": digest, "objectId": inventory[path]["objectId"],
                          "declares": [child.as_posix() for child in children], "profileDeclarations": [child.as_posix()
                                                                                                    for child in profiles],
                          "conditionalLayoutExcluded": bool(model and model["conditionalLayout"])})
    return {"id": _id("scope", repository[0], lane, root.as_posix()), "lane": lane, "capability": capability,
            "root": root.as_posix(), "label": parsed[lane][root][0], "manifests": witnesses,
            "sourceEntries": len(source_names), "proofBytes": sum(inventory[name]["bytes"] for name in source_names),
            "paths": paths,
            "defaultLayouts": [{"module": member.as_posix(), "sourceDirectory": "src/main/java",
                                "manifestWitnesses": [(witness / "pom.xml").as_posix() for witness in lineage]}
                               for member, lineage in layouts.items()]}
