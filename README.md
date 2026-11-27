# Knowledge Graph Engine V5

The V5 implementation starts with enterprise registration and onboarding. See the [V5 implementation pack](KGE-implementation-pack-v5/KGE-implementation-pack-v5/README.md) and [T01 progress](KGE-implementation-pack-v5/KGE-implementation-pack-v5/PROGRESS.md) for scope and test evidence.

Run the offline V5 suite from the repository root with Python 3.10 or later. The built-in TOML adapter requires Python 3.11 or later.

```sh
python -B -m unittest discover -s tests/v5 -v
```

The onboarding library accepts a manifest and a policy callback from the trusted host. `setup` returns a proposed delta for review. `approve_registry` verifies the reviewed digest and base revision before writing the accepted registry to `config/scope.json` in the selected knowledge workspace. The current metadata provider uses synthetic fixtures.

Local source discovery requires a separate approval for the exact repository and commit, a host-supplied checkout binding, and permission to use that binding. It returns bounded tracked-file metadata and candidate module roots. Git is required for local source discovery and its tests.

The trusted host uses `SourceOnboarding` to persist machine bindings and source approvals outside the knowledge workspace. `IngestionRuntime` resumes those approvals, extracts candidates, and stages a proposal. `RevisionStore` handles review and publication. After publication, `KnowledgeLayout` can project the accepted graph and evidence into the workspace, and `GitPublicationAudit` can synchronize the audit history to a dedicated Git ref.

## Open the offline explorer

Generate an explorer for the synthetic fixtures, then open the resulting file in a browser.

```sh
python -B tests/v5/explorer_demo.py v5-explorer.html
```

For a production integration, the trusted host uses `export_explorer` with its authenticated actor, allowed roots and visibility policy. The HTML contains only the resulting views and works offline.
