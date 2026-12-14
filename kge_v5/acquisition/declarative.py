"""Bounded, approved source forms over the existing guided semantic review contract."""

from collections import Counter
from copy import copy
from dataclasses import dataclass
from pathlib import PurePosixPath
from time import monotonic

from kge_v5.acquisition.acquisition_library import INTERPRETER_VERSION, SEMANTIC_KINDS, compatible
from kge_v5.sources.evidence import EvidenceRegistry, Locator
from kge_v5.acquisition.observations import ObservationBatch, attach_review_observations, producer
from kge_v5.sources.registry import RegistryError, _authorize
from kge_v5.semantic import SemanticVerifier, review_semantics, valid_name
from kge_v5.proof.source_witness import _statements, _tokens


ACQUISITION_CATEGORIES = frozenset({"api", "verification"})
_MAX_FILES = 32
_MAX_INPUT_BYTES = 32 * 1024
_MAX_CANDIDATES = 24
_VERIFIER = "approved-declarative-proof"


def available_capabilities(library, repository, requirements, ontology, *, actor, policy):
    if library is None:
        raise RegistryError("ACQUISITION_LIBRARY_REQUIRED")
    if not any(item["category"] in ACQUISITION_CATEGORIES and not item.get("deferred") for item in requirements):
        return []
    return library.available(repository, SEMANTIC_KINDS, interpreter_version=INTERPRETER_VERSION,
                             ontology_version=ontology, actor=actor, policy=policy)


def capability_refs(bundles):
    return [{"id": item["capability"]["id"], "fingerprint": item["fingerprint"]} for item in bundles]


@dataclass(frozen=True)
class _Declaration:
    kind: str
    attributes: dict
    line: int
    end_line: int


@dataclass(frozen=True)
class _Unit:
    namespace: str
    imports: frozenset
    declarations: tuple


def _match(statement, form):
    if form is None or len(statement.head) != len(form["match"]):
        return None
    shape = "block" if statement.body is not None else "statement"
    if form["shape"] not in {shape, "either"}:
        return None
    result = {}
    for token, atom in zip(statement.head, form["match"], strict=True):
        if isinstance(atom, str):
            if token != atom:
                return None
        elif atom["capture"] == "path":
            if len(token) <= 2 or token[0] not in {"'", '"'} or token[-1] != token[0]:
                return None
            result["path"] = token[1:-1]
        elif valid_name(token):
            result[atom["capture"]] = token
        else:
            return None
    return result


def _unit(path, tokens, forms, gaps):
    statements = _statements(tokens)
    namespaces = [value["namespace"] for row in statements if (value := _match(row, forms["namespace"]))]
    if len(namespaces) != 1:
        gaps["AMBIGUOUS_NAMESPACE" if namespaces else "UNSUPPORTED_SOURCE_STRUCTURE"] += 1
        return None
    namespace, = namespaces
    imports, declarations = set(), []
    for statement in statements:
        if imported := _match(statement, forms.get("import")):
            try:
                local = Locator(imported["path"]).path
            except RegistryError:
                gaps["UNSUPPORTED_IMPORT"] += 1
            else:
                imports.add((PurePosixPath(path).parent / local).as_posix())
            continue
        for kind in ("interface", "schema"):
            attrs = _match(statement, forms.get(kind))
            if attrs is None:
                continue
            properties = {"namespace": namespace, "version": "", **attrs}
            declarations.append(_Declaration(kind, properties, statement.line, statement.end_line))
            if kind != "interface" or "operation" not in forms:
                continue
            for child in _statements(statement.body or ()):
                operation = _match(child, forms["operation"])
                if not operation:
                    gaps["UNSUPPORTED_CONSTRUCT"] += 1
                    continue
                attributes = {**properties, "operation": operation["name"], "request": {
                    "name": operation["request"], "version": ""}, "response": {
                    "name": operation["response"], "version": ""}}
                declarations.append(_Declaration("operation", attributes, child.line, child.end_line))
    return _Unit(namespace, frozenset(imports), tuple(declarations))


def _subject(declaration):
    attrs = declaration.attributes
    return declaration.kind, attrs["namespace"], attrs["name"], attrs.get("operation", "")


def _interpret(sources, forms, semantic_kinds, gaps, *, proof=False):
    """Parse bounded forms and derive evidence joins within the reviewed source scope."""
    units = {path: unit for path, tokens in sources.items() if (unit := _unit(path, tokens, forms, gaps)) is not None}
    index = {}
    for path, unit in units.items():
        for row in unit.declarations:
            index.setdefault(_subject(row), []).append(path)
    for path, unit in units.items():
        for row in unit.declarations:
            if row.kind not in semantic_kinds:
                continue
            attrs = row.attributes
            support = {path}
            ambiguous = len(index[_subject(row)]) != 1
            missing = False
            if row.kind == "operation":
                ambiguous |= len(index.get(("interface", unit.namespace, attrs["name"], ""), ())) != 1
                for field in ("request", "response"):
                    matches = index.get(("schema", unit.namespace, attrs[field]["name"], ""), ())
                    eligible = [name for name in matches if name == path or name in unit.imports]
                    if len(matches) > 1:
                        ambiguous = True
                    if len(eligible) == 1:
                        support.add(eligible[0])
                    else:
                        gaps["MISSING_OR_AMBIGUOUS_TYPE_DEFINITION"] += 1
                        missing = True
            if ambiguous:
                gaps["AMBIGUOUS_DECLARATION"] += 1
            if not proof or not (ambiguous or missing):
                yield path, row, support


def _route(job):
    rows, roots = [], {path for path, _ in job["technicalOwnership"][1]}
    for item in job.get("acquisition", {}).get("requirements", ()):
        requirement = item["requirement"]
        roots.update(scope["path"] for scope in item["scopes"])
        if item["deferred"] or requirement["category"] not in ACQUISITION_CATEGORIES:
            continue
        for scope in item["scopes"]:
            if scope["followUp"] != "REVIEW_STRUCTURE":
                rows.append({"requirementId": item["requirementId"], "scope": scope["path"],
                             "scopeId": scope["scopeId"], "format": requirement.get("format")})
    return rows, roots


def _root(path, roots):
    return next((parent.as_posix() for parent in PurePosixPath(path).parents if parent.as_posix() in roots), ".")


def _part(text, start, end):
    lines = text.split("\n")
    return "\n".join(lines[start - 1:end])


def _witnesses(documents, groups, bundles, gaps):
    full = {doc["path"]: doc for doc in documents if doc["startLine"] is None}
    ranges = {(doc["path"], doc["startLine"], doc["endLine"]): doc["evidenceId"] for doc in documents}
    output = {}
    for (identifier, root), paths in groups.items():
        bundle = bundles[identifier]
        sources = {}
        for path in paths:
            tokens = _tokens(full[path]["text"])
            if compatible(bundle, PurePosixPath(path).suffix, tuple(value for value, _ in tokens)):
                sources[path] = tokens
        forms = bundle["verification"]["manifest"]["forms"]
        for path, row, support in _interpret(sources, forms, bundle["semanticKinds"], gaps, proof=True):
            anchor = ranges.get((path, row.line, row.end_line))
            if anchor:
                output.setdefault((root, _subject(row)), []).append({
                    "kind": row.kind, "attributes": row.attributes, "occurrence": 0, "anchorEvidenceId": anchor,
                    "evidenceIds": [anchor, *(full[name]["evidenceId"] for name in sorted(support))]})
    gaps["AMBIGUOUS_DECLARATION"] += sum(len(items) != 1 for items in output.values())
    return [items[0] for items in output.values() if len(items) == 1][:128]


def execute_declarative_job(reader, extraction, job, settings, library, *, ledger, actor, policy):
    scope = reader._scope
    target = (scope.enterprise, scope.repository_id, scope.commit)
    for permission in ("generate_candidates", "verify_candidates"):
        _authorize(actor, policy, permission, target)
    requests = [item["requirement"] | {"deferred": item["deferred"]}
                for item in job.get("acquisition", {}).get("requirements", ())]
    def current_bundles():
        current = available_capabilities(library, scope.repository_id, requests, job["declarativeOntology"],
                                         actor=actor, policy=policy)
        if capability_refs(current) != job["declarativeCapabilities"]:
            raise RegistryError("ACQUISITION_CAPABILITY_STALE")
        return current

    bundles = current_bundles()
    by_id = {item["capability"]["id"]: item for item in bundles}
    rows, roots = _route(job)
    scopes = {row["scope"] for row in rows}
    formats = {suffix for item in bundles for suffix in item["capability"]["manifest"]["applicability"]["formats"]}
    chosen = {root: {row["format"] for row in rows if row["scope"] == root} for root in scopes}
    started = monotonic()
    deadline = started + settings["limits"]["timeoutSeconds"]
    limit = min(_MAX_FILES, settings["limits"]["maxFiles"])
    metrics = {"modelCalls": 0, "toolCalls": 1, "sourceReads": 0, "sourceBytes": 0,
               "proofReads": 0, "proofBytes": 0, "candidates": 0}
    gaps, groups, documents = Counter(), {}, {}
    registry = EvidenceRegistry()

    def executed():
        return [ref for ref in capability_refs(bundles) if any(key == ref["id"] for key, _ in groups)]

    def finish(status, review=None, enriched=extraction):
        outcomes = Counter(row["outcome"] for row in (review or {}).get("candidates", ()))
        for row in rows:
            scoped = Counter()
            for candidate in (review or {}).get("candidates", ()):
                path = review["evidence"][candidate["anchorEvidenceId"]]["path"]
                if _root(path, roots) == row["scope"] and (row["format"] is None
                        or PurePosixPath(path).suffix.casefold() == row["format"]):
                    scoped[candidate["outcome"]] += 1
            row_status = "INSUFFICIENT_EVIDENCE" if status == "VERIFIED_AWAITING_PUBLICATION" and not scoped["supported"] else status
            row.update(status=row_status, strategy="APPROVED_DECLARATIVE", completeness="UNKNOWN",
                       supported=scoped["supported"], insufficient=scoped["insufficient"],
                       rejections=[{"reason": item} for item in sorted(gaps) if gaps[item]])
        return enriched, review, {"status": status, "requirements": rows, "capabilities": capability_refs(bundles),
                                  "matchedCapabilities": executed(),
                                  "outcomes": dict(outcomes), "diagnostics": dict(sorted((key, count) for key, count in gaps.items() if count)),
                                  "metrics": {**metrics, "elapsedMs": round((monotonic() - started) * 1000, 2)}}

    if not bundles:
        return finish("NO_APPROVED_CAPABILITY")
    for item in reader.inventory["files"]:
        path = item["path"]
        suffix = PurePosixPath(path).suffix.casefold()
        root = _root(path, roots)
        if suffix not in formats or root not in chosen or (None not in chosen[root] and suffix not in chosen[root]):
            continue
        if (metrics["sourceReads"] >= limit or metrics["sourceBytes"] + item["bytes"] > _MAX_INPUT_BYTES
                or monotonic() >= deadline):
            gaps["DECLARATIVE_BUDGET_EXCEEDED"] += 1
            return finish("DEFERRED")
        metrics["toolCalls"] += 1
        metrics["sourceReads"] += 1
        metrics["sourceBytes"] += item["bytes"]
        try:
            source = reader.read(Locator(path))
        except RegistryError as error:
            if error.code != "UNSUPPORTED_FORMAT":
                raise
            gaps[error.code] += 1
            continue
        tokens = _tokens(source)
        eligible = [ref for ref, bundle in by_id.items() if compatible(bundle, suffix,
                                                                       tuple(value for value, _ in tokens))]
        if len(eligible) != 1:
            gaps["AMBIGUOUS_CAPABILITY" if eligible else "INCOMPATIBLE_SOURCE"] += 1
            continue
        groups.setdefault((eligible[0], root), {})[path] = tokens
        documents[path] = (source, registry._record_text(reader, Locator(path), source))
    if reader.inventory["truncated"]:
        gaps["INVENTORY_TRUNCATED"] += 1
        return finish("DEFERRED")
    if gaps["AMBIGUOUS_CAPABILITY"]:
        return finish("INSUFFICIENT_EVIDENCE")
    if not groups and not gaps:
        gaps["NO_COMPATIBLE_SOURCE"] += 1

    batch = ObservationBatch(scope, reader.snapshot_id, reader._protected_values)
    evidence, context, drafts = {}, [], []
    for (identifier, _), sources in groups.items():
        bundle = by_id[identifier]
        declared = bundle["capability"]
        origin = producer(declared["manifest"]["identity"], declared["digest"], "DECLARATIVE_PATTERN")
        for path in sources:
            complete = documents[path][1]
            evidence[complete["id"]] = complete
            context.append(complete["id"])
            batch.add({"kind": "source.fragment", "subject": complete["id"], "attributes": {},
                       "evidenceIds": [complete["id"]]}, evidence, [origin])
        forms = bundle["extraction"]["manifest"]["forms"]
        for path, row, support in _interpret(sources, forms, bundle["semanticKinds"], gaps):
            if len(drafts) >= _MAX_CANDIDATES or monotonic() >= deadline:
                gaps["DECLARATIVE_BUDGET_EXCEEDED"] += 1
                return finish("DEFERRED")
            if row.end_line - row.line >= 64:
                gaps["UNSUPPORTED_SOURCE_RANGE"] += 1
                continue
            text = _part(documents[path][0], row.line, row.end_line)
            anchor = registry._record_text(reader, Locator(path, row.line, row.end_line), text)
            evidence[anchor["id"]] = anchor
            citations = [anchor["id"], *(documents[name][1]["id"] for name in sorted(support))]
            subject = ":".join(_subject(row))
            if len(subject) > 256:
                gaps["UNSUPPORTED_SEMANTIC_ATTRIBUTES"] += 1
                continue
            identity = batch.add({"kind": "source.callable" if row.kind == "operation" else "source.fragment",
                                  "subject": subject, "attributes": row.attributes, "evidenceIds": citations,
                                  "anchorEvidenceId": anchor["id"]}, evidence, [origin])
            drafts.append({"kind": row.kind, "attributes": row.attributes, "observationIds": [identity]})
    metrics["candidates"] = len(drafts)
    if not drafts:
        return finish("INSUFFICIENT_EVIDENCE")
    enriched = attach_review_observations(extraction, batch.records, evidence, ledger, scope)
    proof_reader = copy(reader)
    sizes = {item["path"]: item["bytes"] for item in reader.inventory["files"]}

    def read(locator):
        if monotonic() >= deadline:
            raise RegistryError("DECLARATIVE_BUDGET_EXCEEDED")
        metrics["proofReads"] += 1
        metrics["proofBytes"] += sizes[locator.path]
        return reader.read(locator)

    proof_reader.read = read
    verifier = SemanticVerifier(_VERIFIER, str(INTERPRETER_VERSION),
                                lambda current: _witnesses(current, groups, by_id, gaps))
    provenance = {"capabilities": executed(), "interpreterVersion": INTERPRETER_VERSION,
                  "rules": [{"extraction": by_id[item["id"]]["extraction"]["id"],
                             "verification": by_id[item["id"]]["verification"]["id"]} for item in executed()]}
    current_bundles()
    try:
        reviewed = review_semantics(proof_reader, enriched, drafts, producer="approved-declarative-extraction",
                                    verifier=verifier, ledger=ledger, actor=actor, policy=policy,
                                    provenance=provenance, context_evidence=context)
    except RegistryError as error:
        if error.code not in {"DECLARATIVE_BUDGET_EXCEEDED", "SEMANTIC_EVIDENCE_BUDGET"}:
            raise
        gaps[error.code] += 1
        return finish("DEFERRED")
    current_bundles()
    if monotonic() >= deadline:
        gaps["DECLARATIVE_BUDGET_EXCEEDED"] += 1
        return finish("DEFERRED")
    status = "VERIFIED_AWAITING_PUBLICATION" if any(row["outcome"] == "supported" for row in reviewed["candidates"]) else "INSUFFICIENT_EVIDENCE"
    return finish(status, reviewed, enriched)
