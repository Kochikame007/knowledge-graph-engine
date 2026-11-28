# V5 onboarding templates

Write only the facts you know. The human-readable examples below are review inputs. Current V5 setup takes JSON or prompts for missing fields in structured records. The proposed Markdown interpreter is awaiting Phase 2 approval.

## Standalone repository

**Markdown example**

> Objective — catalogue the Catalog API, build and test declarations.  
> Source — a local checkout of the intended public repository.  
> Scope — one approved Git commit.  
> Organization — no app code, Journey or Discovery applies.  
> Egress — deterministic mode.

[Structured standalone intent](templates/standalone-draft.json) reproduces the current blocker. The current CLI returns `NEEDS_INPUT` for the repository’s `appCodeId`. Do not add a placeholder. After the approved correction, the required inputs should be workspace, repository identity/binding and approved revision. Business hierarchy should be optional.

## Multiple approved repositories

**Markdown example**

> Objective — index Catalog and Fulfillment and identify evidenced service references.  
> Directory owners confirm that both are within the approved SV001 app code.  
> Each repository maps its root module to its independently registered application.  
> Scope — record one local binding and exact commit per repository.  
> Unknown dependencies should remain unresolved.

[Current structured manifest](templates/multiple-approved-repositories.json) uses real approved associations in this fictional example. Unaffiliated repositories face the same blocker as standalone. A provider mapping can be added under `providerMappings` once the service key and target application have been independently reviewed. An identical route or label is insufficient.

## App-code-based onboarding

**Markdown example**

> Objective — discover repositories for approved app code SV001.  
> GitHub metadata — approved organization and exact code-plus-hyphen naming convention.  
> Authentication profile — validation read-only profile, resolved by the host.  
> Source scope — decide after reviewing candidates.

[Current structured discovery manifest](templates/app-code.json) registers the app code and discovery rule. Use the exact authorized host, organization, delimiter and case policy. Review output `completeness`, `diagnostics` and each candidate’s disposition. Prepare a separate approved registry delta for selected repositories and applications. The discovery manifest neither selects nor acquires source.

## Journey and Discovery onboarding

**Markdown example**

> Objective — show the Delivery Journey and its Catalog Capabilities Discovery.  
> Confirmed membership — the Discovery participates with approved SV001.  
> Reuse the existing Catalog repository and technical graph.  
> Request new source ingestion only if an approved contribution is missing or outdated.

[Current structured Journey and Discovery manifest](templates/journey-discovery.json) demonstrates explicit `discoveryRefs` and `appCodeRefs`. For an incremental change, omit unchanged technical registrations or repeat the same approved IDs. Current V5 supports additive membership. Direct repository participation or link removals require the corrections documented in the report.

## Enterprise onboarding

**Markdown example**

> Objective — show Delivery and Support knowledge across approved applications.  
> Confirmed participation — Catalog Capabilities and Tool-Assisted Catalog share SV001.  
> Scope — Catalog and Tooling repositories, with independently approved bindings and commits.  
> Authentication — use an approved read-only host profile.  
> Optional documentation — architecture and approved build/CI references. Record inaccessible references as unknown.

[Current structured enterprise manifest](templates/enterprise.json) shows explicit shared app-code membership. Organization metadata, reviewed application ownership and exact source approval are independent. Helios references stay unevaluated until an authorized sample and documentation exist.

## Host setup and exact current commands

Use Python 3.11+, Git, a protected absolute workspace path and a separate protected state directory. In the [host example](templates/host-config.example.json), the four placeholder values are SHA-256 digests for separately provisioned credentials. The host injects the appropriate `KGE_ACCESS_TOKEN` for each role. For GitHub, `inventory.tokenEnv` names the secret environment variable managed by the authorized host. The example grants apply to an isolated validation workspace. For shared use, narrow grants to approved host, organization, repository and query scopes. A human-readable profile label is a reference for the operator. Current V5 does not resolve that label from an intake document.

Run these commands from the engine checkout. Switch the host-provisioned principal at each approval transition. Replace IDs and paths with the actual returned values.

```powershell
$kgeFlags = @('--workspace', 'C:/KGE/example/knowledge', '--host-config', 'C:/KGE/example/host.json', '--json')
python -m kge_v5 @kgeFlags setup --manifest '<approved-review-input.json>' --non-interactive
python -m kge_v5 @kgeFlags registry review '<registry-request-id>'
python -m kge_v5 @kgeFlags registry approve '<registry-request-id>' '<registry-digest>'
python -m kge_v5 @kgeFlags discover repositories --app-code SV001
python -m kge_v5 @kgeFlags scope bind 'repo:catalog' 'C:/KGE/source/catalog' --expected-origin 'https://github.com/example-validation/SV001-catalog.git'
python -m kge_v5 @kgeFlags scope propose 'repo:catalog' '<exact-git-sha>'
python -m kge_v5 @kgeFlags scope review '<scope-request-id>'
python -m kge_v5 @kgeFlags scope approve '<scope-request-id>' '<scope-digest>'
python -m kge_v5 @kgeFlags ingest plan '<source-approval-id>' --mode deterministic
python -m kge_v5 @kgeFlags ingest next '<plan-id>' '<source-approval-id>'
python -m kge_v5 @kgeFlags ingest status '<plan-id>'
python -m kge_v5 @kgeFlags knowledge review '<knowledge-proposal-id>'
python -m kge_v5 @kgeFlags knowledge approve '<knowledge-proposal-id>' '<knowledge-digest>'
python -m kge_v5 @kgeFlags knowledge publish '<knowledge-proposal-id>'
python -m kge_v5 @kgeFlags search 'catalog'
python -m kge_v5 @kgeFlags expand 'repo:catalog'
python -m kge_v5 @kgeFlags engineering 'repo:catalog' --category build
python -m kge_v5 @kgeFlags explore 'repo:catalog' --output 'C:/KGE/example/catalog.html'
```

Acquisition occurs separately after the intended source scope is authorized. Omit metadata discovery for known local bindings and omit `--expected-origin` for registered local-only checkouts. Multi-repository plans take multiple source approval IDs. Review setup response `id`, `digest`, `changes` and reused IDs, then inspect each scope approval ID. Ingestion stages jobs and returns proposal details or a `FAILED` diagnostic. Recover a retryable job through `ingest resume <plan-id> <repository-id>`. `knowledge review` gives the candidate diff and bounded evidence summary. Only approved publication changes the active graph. Missing input returns `NEEDS_INPUT` with field references. Denied access stops the operation at the requested source.

Existing accepted graphs support explicit scoped context through `context resolve <discovery-id> <seed-id>`. Use `search` first to find IDs. For existing orchestrators, this API is suitable for ID-based retrieval. A free-text engineering objective as the only input remains a proposed feature. [Full current CLI guide](../../../../README.md#run-the-cli)
