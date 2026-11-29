# Knowledge Graph Engine V5

KGE acquires evidence from approved, pinned Git sources and publishes a versioned knowledge graph for authorized queries. Project agents start with [AGENTS.md](AGENTS.md) and the [current roadmap and task](KGE-ARCHITECTURE-AND-ROADMAP.md#current-task).

Use the [documentation index](docs/README.md) for architecture, tasks and benchmark evidence. The [decision register](KGE-ARCHITECTURE-DECISIONS.md) records rationale. The [documentation inventory](KGE-DOCUMENTATION-HANDOFF.md#document-migration-inventory) indexes retained contracts and historical plans.

Use Python 3.11 or later and Git. Run the offline V5 suite from the repository root.

```sh
python -B -m unittest discover -s tests/v5 -v
```

The onboarding library accepts a manifest and a policy callback from the trusted host. `setup` returns a proposed delta for review. `approve_registry` verifies the reviewed digest and base revision before writing the accepted registry to `config/scope.json` in the selected knowledge workspace.

Local source discovery requires a separate approval for the exact repository and commit, a host-supplied checkout binding, and permission to use that binding. It returns bounded tracked-file metadata and candidate module roots. Git is required for local source discovery and its tests.

The trusted host uses `SourceOnboarding` to persist machine bindings and source approvals outside the knowledge workspace. `IngestionRuntime` resumes those approvals, extracts candidates, and stages a proposal. `RevisionStore` handles review and publication. After publication, `KnowledgeLayout` can project the accepted graph and evidence into the workspace, and `GitPublicationAudit` can synchronize the audit history to a dedicated Git ref.

## Run the CLI

Run `python -m kge_v5 --help` from the checkout. The local host must protect its configuration, workspace and state directory with filesystem permissions. The CLI authenticates using `KGE_ACCESS_TOKEN` and the corresponding SHA-256 digest in the deployment-owned configuration. Provision separate operator, reviewer, publisher and reader credentials. Use random tokens of at least 32 characters. Format command output as compact JSON with the global `--json` flag.

The host configuration contains `enterpriseId`, an absolute `workspace`, an absolute sibling `stateDirectory`, and `principals`. Each principal has a `tokenSha256` and a `grants` object. A grant value of `true` authorizes the operation across the configured enterprise. A list of scope prefixes narrows it to the given tuples after the enterprise ID. The [CLI workflow tests](tests/v5/test_cli.py) show the operation grants for each role and the offline inventory configuration. For GitHub metadata, set `inventory` to `{"type":"github","host":"github.com","organization":"your-org","tokenEnv":"KGE_GITHUB_TOKEN"}`. The credential only applies to the configured metadata host and organization. For combined mode, configure `models` with named profiles containing `generation` and `verification` entries with `identity`, `destination`, `version`, `url` and optional `tokenEnv`. Endpoints implement the [generation and verification contract](KGE-implementation-pack-v5/KGE-implementation-pack-v5/CONTRACTS.md#verification-receipts) over HTTPS. Both destinations require a scoped `model_egress` grant.

Pass `--workspace <path> --host-config <path>` before each command. A typical flow is:

1. `setup --manifest <manifest.json> --non-interactive`, then `registry review <request>` and `registry approve <request> <digest>`.
2. `discover repositories --app-code <code>` lists authorized metadata. `scope bind <repository> <checkout>` records the local binding. Use `scope propose <repository> <commit>`, `scope review <request>` and `scope approve <request> <digest>` to approve the exact source.
3. `ingest plan <source-approval> --mode deterministic`, then `ingest next <plan> <source-approval>`. Pass all source approval IDs for a multi-repository plan. Use `ingest status <plan>` and `ingest resume <plan> <repository>` to inspect or retry a job. Combined mode uses `--mode combined --profile <profile>`.
4. `knowledge review <proposal>`, `knowledge approve <proposal> <digest>` and `knowledge publish <proposal>` publish a reviewed revision. `knowledge reject <proposal>` records a rejection.
5. `search`, `expand`, `traverse`, `impact`, `context resolve` and `explore --output <file.html> <root>` read the authorized published graph. `engineering <scope> --category <category>` pages build, configuration, dependencies or delivery records for a repository, application or module. `context request <discovery> <category>` records an intake request.
6. After a source change, approve the new commit and use `refresh plan <source-approval> <previous-commit> --mode deterministic` and `refresh run <plan> <source-approval>`. Use the same review and publication commands. `history` and `rollback propose <revision>` support reviewed rollback.

Commands report typed errors to standard error. Exit codes `2`, `3`, `4` and `5` indicate invalid or missing input, authentication or authorization failure, a domain error, and an I/O or configuration error, respectively. A persisted job may return successfully with state `FAILED` and a typed diagnostic. Automated callers should inspect the job state before advancing.

## Open the offline explorer

Generate an explorer for the synthetic fixtures, then open the resulting file in a browser.

```sh
python -B tests/v5/explorer_demo.py v5-explorer.html
```

For a production integration, the trusted host uses `export_explorer` with its authenticated actor, allowed roots and visibility policy. The HTML contains only the resulting views and works offline.
