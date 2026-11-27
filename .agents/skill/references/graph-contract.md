# Graph contract — version 1.0

## Distinct concerns

1. **Scope:** one application mapped to one app code and one project, with multiple non-overlapping repositories. Source repositories retain authoritative implementation and tests. The knowledge bundle records durable findings and evidence references. Feature requirements and approvals stay in their feature workspace. Prompts, intermediate context, execution logs, and receipts stay with the harness run. A durable decision or approved requirement can be cited in the bundle.
2. **Graph:** canonical engineering entities and typed edges. It can reference external APIs without claiming to know their owners or internal implementation.
3. **Knowledge prose:** Markdown rules and architecture. It may contain hypotheses and uncertainties that cannot be expressed as confirmed graph facts.
4. **Evidence:** provenance record for each graph assertion, including commit-specific code location when source verified.

## Files and repository scaffold

- `manifest.yaml` is the human-facing manifest. Its application ID, app code, project, and generated repository list reflect the registry. Review and governance fields are authored. `UNASSIGNED`, `UNASSESSED`, `UNCLASSIFIED`, and `UNSET` require owner confirmation.
- `config/scope.json` is the machine-readable authority for application identity and approved repository roots. Its shape is `{schemaVersion, appId, appCode, project:{id,name}, repositories:[{id,path,purpose,branch,commit,dirtyTrackedFiles,dirtyWorkingTree}]}`. The app ID identifies the application independently of its project and defaults to its app code for legacy callers. The user explicitly selects each root and assigns its purpose. Tools record the branch, commit and dirty state of that root. `UNVERSIONED` denotes a root without a readable Git snapshot. Repository IDs use unique `repo:<suffix>` values. Inventory rejects missing, redirected, or overlapping registry roots before walking them.
- `index.md` is the navigation entry point. Initialization supplies links to the canonical artifacts and maintainers update the index as content changes.
- `log.md` records durable changes in newest-first date groups. Maintainers record curated changes. Repository commands record changes to registration and snapshots. Feature progress and run diagnostics belong with their respective workspaces.
- `knowledge/domain/` holds glossary and domain concepts. `knowledge/business-rules/rules.md` holds business behavior and policy. `knowledge/architecture/application.md` holds architecture and integration context. `knowledge/api-contracts/` holds API, event, and message contract references, with operations indexed in `api-catalog.json`.
- `knowledge/decisions/`, `knowledge/operations/`, and `knowledge/compliance/` hold decisions, application runbooks, and approved controls respectively. `knowledge/unresolved-questions.md` holds open questions. These Markdown files and the contract catalog are authored or curated.
- `knowledge/graph/nodes.json`: `{schemaVersion,nodes:[{id,type,name,sourceIds,verificationStatus,properties}]}`.
- `knowledge/graph/edges.json`: `{schemaVersion,edges:[{id,from,to,type,sourceIds,verificationStatus,properties}]}`.
- `knowledge/sources/provenance.json`: `{schemaVersion,sources:[{id,type,label,location,repoId,commit,filePath,lineStart,lineEnd,notes}]}`. Fields except `id/type/label` may be null for reported or synthetic sources.
- `reports/repo-inventory.json`: sanitized `{repositoryId,path}` file identities, per-repository pinned snapshots, and a global `truncated` indicator. `repositoryCommits` maps each repository ID to the commit in that snapshot.
- `reports/extraction-coverage-manifest.json`: `repositoryCommits` plus one disposition per inventory `(repositoryId,path)` pair. `inspected` entries cite source IDs; `inspected_no_findings`, `excluded`, and `deferred` entries require a short rationale.
- `reports/extraction-coverage.json`: machine-checked coverage ratio, per-repository commit map, unaccounted/deferred/excluded counts, and pass/fail.
- `context` command output: `{contractVersion,scope,root,traversal,nodes,edges,sources,truncated,truncationReasons,budget}`. It is an ephemeral, bounded agent context bundle; the durable graph remains the source of truth.

The POC curates graph JSON and provenance directly. `schema/` contains copies of the tool's schema and ontology. Inventory, validation, coverage results, and `diagrams/graph.mmd` are generated. `reports/extraction-coverage-manifest.json` is an authored record of extraction dispositions. These reports describe the bundle and its sources.

## OKF profile 1.0

The local profile targets [the official OKF 0.2 specification at commit 62432a095456147ee71e70ac6e4dc0d2dea3ac30](https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/62432a095456147ee71e70ac6e4dc0d2dea3ac30/okf/SPEC.md). The manifest records the profile and upstream version separately from the graph schema and ontology versions. New Markdown concept files use UTF-8 and YAML frontmatter with a nonempty `type`. Use ordinary Markdown links for navigation. The root index declares `okf_version`, and other indexes have plain Markdown headings and links.

The YAML manifest and JSON registry, graph, provenance, and catalog are local artifacts. Generic OKF consumers can discover the Markdown concepts through the index. Typed edges, stable graph IDs, repository commit and line references, and verification statuses require the local tools. The profile does not map them to OKF concept paths, `sources`, or `verified` events. OKF import, export, full conformance validation, and attestation are outside KG-01.

### Existing bundles

Older bundles remain readable with `appCode` as the implicit application ID. Re-running `init` preserves existing files and refuses a conflicting application or project. To adopt the profile, add the manifest profile metadata and app-code mapping, give knowledge concepts frontmatter, update root links, and convert dated log bullets to newest-first headings while preserving entries. Move any authored content from legacy top-level `domain/`, `architecture/`, `interfaces/`, `decisions/`, `operations/`, and `compliance/` to the canonical locations above. Keep a link at an old path when a consumer needs it. Repository registration keeps existing generated-block markers and owner fields.

Coverage is measured against the selected inventory, not inferred from node count. A repository-backed graph is usable only when every inventory `(repositoryId,path)` has one manifest disposition, manifest commits match the inventory, no in-scope files are deferred, the inventory is not truncated, and inspected coverage meets the requested threshold. Provenance matching uses both repository ID and normalized relative path, so same-named files in separate repositories remain distinct. Explicit exclusions are visible and reasoned, never silently dropped.

## Node types (v1)

`AppCode`, `Project`, `Repository`, `Service`, `ExternalService`, `CodeSymbol`, `APIOperation`, `ExternalAPIOperation`, `APIInvocation`, `BusinessRule`, `Condition`, `Outcome`, `TestCase`.

These are logical types, not a required inheritance tree. Application is represented by the project for this POC; a future version can add `Application`, `Department`, `Enterprise` without invalidating old IDs.

## Edge types and allowed endpoints

- `HAS_PROJECT`: AppCode -> Project
- `USES_REPOSITORY`: Project -> Repository
- `CONTAINS_SERVICE`: Project -> Service
- `DEFINES_SYMBOL`: Service -> CodeSymbol
- `DEFINED_IN`: CodeSymbol -> Repository
- `EXPOSES_OPERATION`: Service/ExternalService -> APIOperation/ExternalAPIOperation
- `PERFORMS_INVOCATION`: CodeSymbol/Service/ExternalService -> APIInvocation
- `TARGETS_OPERATION`: APIInvocation -> APIOperation/ExternalAPIOperation
- `EXECUTES_WHEN`: APIInvocation -> Condition
- `SUPPORTS_RULE`: APIInvocation/CodeSymbol -> BusinessRule
- `PRODUCES_OUTCOME`: BusinessRule -> Outcome
- `VERIFIED_BY`: BusinessRule -> TestCase

Do not model "service A CALLS service B" alone when the call site is known. The invocation is the anchor of the dependency.

Edges are directed from `from` to `to` exactly as listed above. Reverse traversal derives an incoming view without writing a second inverse edge. For example, represent a known caller with `CodeSymbol -> APIInvocation -> APIOperation`; do not infer an edge to a similarly named but absent endpoint. The ontology's `schemaVersion` and manifest's profile version identify the contract; extend the vocabulary only when a relationship cannot be expressed by an existing typed edge.

## Identities

Use stable namespaced IDs such as `appcode:sb70`, `project:mutual-fund`, `repo:mf-service`, `repo:mf-web`, `service:mf-service`, `code:get-account-list`, `invocation:ccp-account-list`, `external-api:ccp-accounts`. Do not make branch names part of canonical identities. For source-specific facts use provenance to record the exact repository ID, commit, and code span. Treat all names here as demo examples.

Assign a namespaced ID once and keep it when a file, display name, route, or implementation changes. Use a new ID when the concept itself changes meaning. IDs use a lowercase ASCII namespace and colon-separated ASCII key segments containing letters, digits, periods, underscores, or hyphens. Canonical IDs and aliases share a namespace for collision checks, including case-only differences.

- Business rules and durable architecture concepts can be Markdown files, for example `rule:account-eligibility` and `architecture:application`. Place them under `knowledge/` and add `x-kge-id: "rule:account-eligibility"` alongside the OKF `type` key. An optional `x-kge-aliases: ["rule:old-eligibility"]` registers retired identifiers. Declare these keys at the top level using an inline JSON string or array, which is also valid YAML.
- Use a compact node for a component (`service:accounts`), API (`api:accounts:list-accounts`), symbol (`code:account-api:list-accounts`), call site (`invocation:account-api:fetch-balances`), or test (`test:account-api:eligibility-error`). A node that represents a Markdown concept uses the same ID and sets `properties.conceptId` to that ID. Otherwise the node declares its own identity and may list retired IDs in `properties.aliases`. Aliases point directly to canonical IDs. Use canonical IDs in edges and traversal requests.
- Give each component one ID across internal and external views. When confirming that an external reference represents a known internal component, reconcile its edges to the canonical node and retain the old ID as an alias when needed. Similar names alone do not establish shared ownership.
- For an HTTP operation, use the conceptual owner and operation in the logical ID and record `properties.httpIdentity` as `{"ownerId":"service:accounts","method":"GET","route":"/accounts"}`. Two owners can expose the same method and route. An identical owner, method, and case-preserving route is a duplicate even when one record is external or the owner is given by an alias. Use a distinct dependency-scoped owner such as `unresolved:broker-feed` until ownership is established. Legacy nodes without this metadata remain readable and are checked by ID. Route-level duplicate detection requires the metadata.

A successful `validate` generates `knowledge/graph/identity-index.json`. Its `concepts` map gives bundle-relative POSIX locators for canonical IDs, and its `aliases` map points to canonical IDs. It preserves path spelling and case, lists compact nodes at `knowledge/graph/nodes.json`, and uses stable key ordering and UTF-8 with LF. Markdown moves change the indexed locator. Update human navigation links when moving a file. On validation failure the previous index is preserved and describes the last successful validation.

The index checks visible directories and Markdown filenames under `knowledge/` for Windows-incompatible names and case-folding or Unicode NFC collisions. It rejects Markdown inputs through links or reparse points. These checks cover bundle identity inputs. Source inventory containment and broader evidence locator rules have their own validation scope.

Existing Markdown without an explicit ID remains readable and can opt in by adding the extension keys. Existing namespaced node IDs can be kept as-is. Any unnamespaced node IDs must be migrated with their edge references before validation.

## Evidence classifications

- `SYNTHETIC`: demo fixture, not a claim about real systems.
- `REPORTED`: human description, not independently source verified.
- `INFERRED`: plausible agent interpretation, requires verification.
- `UNRESOLVED`: destination/ownership/meaning unknown.
- `SOURCE_VERIFIED`: supported by inspected code or contract and pinned file/line/commit (non-`UNVERSIONED`).
- `APPROVED`: assertion confirmed by designated owner and approval reference in source record, not simply agent confidence.

Verified assertions require either an `APPROVED_CONTRACT` source with a nonempty approval reference or a `SOURCE_CODE` source whose registered repository and current Git `HEAD` match the evidence commit, whose working tree was and remains clean, and whose tracked POSIX-relative file and line range resolve inside the approved root. Absolute, drive-relative, parent-traversing, untracked, missing, and reparse-point paths are rejected. CRLF/LF bytes are not rewritten during line checks. Generated metadata and test-execution results are not source-code evidence. Verified in the graph means independently evidenced, **not** necessarily correct in a live deployment.

To retain competing claims, keep each assertion and its own evidence and assign the records a shared `properties.conflictGroup` namespaced ID. A group must contain at least two assertions and two evidence sources, and its members must remain `REPORTED`, `INFERRED`, or `UNRESOLVED` until a steward resolves it. The validator checks the grouping contract; it does not infer that two arbitrary claims contradict one another. Keep lifecycle markers such as `ACTIVE`, `DEPRECATED`, or `SUPERSEDED` separate from verification status. Repository snapshot fields provide freshness context; they do not grant approval.

This skill is not an enterprise authorization system. Source records and graph files require filesystem protections. External visibility and access checks must be built before enterprise deployment.

## Extension points (not required now)

Future: `Enterprise`, `Department`, `Application`, nested app codes, cross-app-code canonical service ID resolution, knowledge inheritance, branch deltas/temporal facts, query-time ACL, GraphRAG, graph DB. Keep `schemaVersion`, repository-aware source identity, typed nodes/edges, and stable IDs now to ease migration.
