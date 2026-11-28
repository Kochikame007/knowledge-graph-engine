# KGE-AR02 — Objective and capability planning

The [AR02-R corrective checkpoint](AR02-R-acquisition-lifecycle-completion.md) tracks objective review, requirement dispositions, and post-publication assessment beyond the original planning checkpoint below.

Status: READY FOR REVIEW. The input is the AR02 Baseline and Architecture Addendum. It extends the original V5 architecture and contracts, F01–F10 remediation, Guided Lifecycle G00–G08, and AR01 structural discovery. The canonical ontology remains version 1.0.

## Responsibility and reuse matrix

- **F03 / A01, A02, A06.** `extraction.py` already records inspected, omitted, unsupported, and unresolved units by repository and module. Reuse its category vocabulary, source paths, and accepted coverage metrics. File matching identifies possible inputs before inspection. A match does not imply a fact or a complete category.
- **F04 and adapter registration / A01, A02.** `Adapter` already owns the source matcher, parser, categories, and version. Extend that registration for supported outbound static references. `AdapterFactory` and the independent evidence path own combined-mode review. Reuse their authorized role results from preflight.
- **G02 / A01, A03.** Guided intake already preserves caller intent, labeled document provenance, and sensitive-data checks. Accept bounded explicit acquisition requirements alongside the existing objective in the same intake. Free-form text remains an objective supplied by the caller.
- **G03 / A01, A06.** Whole-batch preflight already validates exact pins, checkout bindings, permissions, and review prerequisites. Attach acquisition assessments to the same jobs and digest them with the existing plan. Partial capabilities remain advisory and distinct from operational readiness. An invalid or out-of-scope requirement blocks preflight.
- **G04 / A01.** The durable queue owns execution and reuse. Acquisition rows explain follow-up actions. They do not enqueue work, change execution mode, or order data publication.
- **G06 / A01, A03, A04.** Published context retrieval and sufficiency are already implemented in `context.py`. Reuse its coverage request action as the handoff for unresolved knowledge and keep retrieval, query projections, and explorer contracts intact.
- **AR01 / A01, A05, A06.** Structural candidates, realized ownership, evidence fingerprints, and approval dispositions are already recorded through source inspection and registry review. Reuse those identities, source boundaries, and decisions in acquisition planning. Do not convert candidate scopes into graph entities.

## Plan

Extend the existing guided intake and preflight. Assess explicit requirements inside the authorized snapshot using the registered matchers and most-specific structural scope. A caller can narrow the requested format and scope. Return observation counts, prospective mechanisms, an existing same-snapshot coverage metric where applicable, limitations, and a governed follow-up. Keep all assessment data operational and out of the authoritative graph.

## Contracts and review notes

- **A01/A03.** `lifecycle.py` normalizes the requirements and includes the objective and assessment in the existing G03 digest. A requirement does not change the contribution fingerprint or block ordinary approved ingestion because an adapter is missing. A wrong scope or missing authorization blocks the existing plan. `ingestion_plan.py` returns follow-up dispositions through existing approval, ingestion, and G06 coverage-request commands. Candidate scopes use their repository for coverage intake until they have an approved canonical scope.
- **A02.** `extraction.Adapter` supplies the registered version, path matcher, static categories, outbound-reference support and runtime availability for planning. Observed paths, matched paths and paths with an applicable mechanism are counted separately. Semantic resolution describes the existing static HTTP reference and exact approved provider mapping prerequisites. Independent review describes the configured role pair and its prerequisites. Runtime acquisition is unsupported. Future capabilities require actual mechanisms.
- **A04.** No retrieval, query projection, browser, or graph schema change. Both existing Chrome scenarios were rerun.
- **A05/A06.** AR01 decisions from the same pinned snapshot are surfaced separately from capability status. The plan partitions source units by their most specific boundary and caps each requirement at 64 scopes and four sample paths per scope. Up to 16 explicit requirements share the existing guided intake. A registered path match indicates eligibility for inspection, while F03 metrics report actual previously inspected units. Format-specific requirements do not inherit broader F03 metrics. The planner marks unmatched and unsupported input, missing or changed structure evidence and truncated inventory. Operational readiness remains independent of structural and acquisition limitations.
- **A07.** The checkpoint records the dirty branch, Git base, baseline and final Python tree digests, source pin, published revision and test evidence. The governed replay added only a planning session to the isolated public test workspace. It did not approve additional structure or publish an updated graph.

## Public replay

The pinned Online Boutique planning run reused the AR01 source approval and published revision. Without that approval, preflight returned no acquisition jobs. With it, the existing job remained operationally ready and selected `REUSE`. The acquisition pass took 46.514 seconds on Windows, dominated by the existing AR01 evidence reads. It did not run extractors, models, source programs or builds.

- `protos/demo.proto:243–244` declares `AdService.GetAds` and line 224 declares CheckoutService. Two repository-level `.proto` units were observed. No registered matcher or API mechanism applied. An additional `.proto` in the approved `src/adservice` scope remained unsupported even though two Java files were eligible for bounded static inspection. That Java adapter reports limited HTTP support and supplies no published RPC evidence.
- `src/checkoutservice/main.go:341–344` constructs a generated client and calls `GetProduct`. Line 370 invokes a payment client. Five `.go` units were observed in the deferred scope, including generated files. No adapter matched those units for call extraction or resolution. AR01 approval of `adservice` supplies no approval for the deferred checkout scope or the rejected cart scope.
- The structure assessment found one approved scope, one rejected scope, one deferred scope, nine unreviewed proposals, and one unsupported component alongside the repository scope. The published graph remained at 38 concepts and 39 relationships, with one Application, one Module and four independently matched structural citations. It still has no published RPC interfaces or service calls. The previous Chrome navigation and signed directional continuation are preserved.

[Independent source observations and plan summary](../reports/adaptive-onboarding/ar02/online-boutique/result.json) · [CLI transcript](../reports/adaptive-onboarding/ar02/online-boutique/events.json) · [Historical AR01 benchmark](../reports/adaptive-onboarding/ar01/REPORT.md) · [Explorer evidence](../reports/adaptive-onboarding/explorer-followup/REPORT.md)

A separate fixture policy allowed the reader to submit a G06 coverage request for that repository. The request returned `REQUESTED`, while another repository and an attempt to propose new source scope both returned `ACCESS_DENIED`. Publication history stayed identical. [Governed handoff evidence](../reports/adaptive-onboarding/ar02/coverage-handoff.json)

The Online Boutique HTML regenerated from the same authorized projection was byte-identical to the explorer follow-up artifact. Headless Chrome exercised both the regenerated public snapshot and the synthetic fixture. [Browser regression evidence](../reports/adaptive-onboarding/ar02/browser-regression.json)

## Regression and implementation checkpoint

On Windows x64 with Python 3.14.3, the baseline run of `python -B -m unittest discover -s tests/v5 -q` passed all 128 tests in 326.377 seconds. An isolated cross-check matched the captured baseline Python digest. It passed 127 tests and reported one missing example fixture in the temporary copy. After copying the example directory, the affected test passed in that same baseline copy. The final working tree passed all 131 tests in 371.148 seconds with zero failures or skips. The three added tests cover bounded typed intent, component and capability distinctions, unauthorized and stale preflight, and safe outcomes for unsupported knowledge.

The Git branch remains `feature/kge-v5-t14` at `2b8ee3adc250e9196bd4d9b857e901e4139f2a60`. Current changes are local and unstaged. The checkpoint records the exact baseline and final Python digests, relevant specification versions and hashes, the Online Boutique source pin, and the original and current published revisions. [Machine-readable checkpoint](../reports/adaptive-onboarding/ar02/checkpoint.json)

## Limitations and reproduction

The acquisition plan uses explicit requirements. It does not infer a protocol or service mapping from free-form objective text or file suffixes. The bounded structural scan may be partial. A plan cannot record a verified result before execution, or assert absence when relevant input may be unseen. The enterprise, native release and full service-topology gates remain separate.

From the engine root, run `python -B KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/ar02/validate_ar02.py CLEAN_PINNED_CHECKOUT ISOLATED_AR01_RUN_DIRECTORY FRESH_RESULTS_DIRECTORY`. Use the existing AR01 runner for an isolated authorized workspace if needed. Keep local principal tokens in that workspace.
