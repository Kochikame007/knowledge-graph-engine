# KGE-AR03-B — Modular Knowledge Mechanism Foundation

Status: READY FOR REVIEW. The starting feature branch is `feature/kge-v5-t14` at `2b8ee3adc250e9196bd4d9b857e901e4139f2a60`, with the prior modified and untracked work preserved. The frozen AR02-R digest is `285144a98bb634628107d9223959fed2781c3a9610308ee761d796f09f85460e`. The ontology is 1.0.

## Responsibility and migration matrix

| Responsibility | Existing owner and boundary | B0/B1 treatment |
| --- | --- | --- |
| Target and scope | `lifecycle.py`, AR01 `structure.py`, registry and source approval | Whole-batch policy and execution limits stay in place |
| Recognition and static declaration | `extraction.py` adapter matchers and technology parsers, supported helpers in `openapi.py`, `angular.py`, and `fastapi_static.py` | Move implemented parsers into technology modules and register them through a trusted boundary |
| Repository correlation | Direct calls in extraction to OpenAPI contract, FastAPI mount, and Angular environment joins | Register ordered correlators that consume candidate observations and cite evidence already issued for the snapshot |
| Observation and canonical identity | `extraction.py` deduplication and disagreement detection, `reconcile.py` and `ontology.py` canonical ownership and validation | Separate observation equivalence from parser logic at the existing fact contract. Preserve canonical identity and ontology |
| Coverage and acquisition | F03 extraction rows and reports, AR02-R scoped acquisition and lifecycle readiness | Reuse one coverage contract and registered mechanism capability declarations |
| Evidence and execution | `evidence.py` authorized locator reads, `verification.py` ledger, `agents.py` source-first review, `execution.py` bounded roles, and `runtime.py` staging | Locator requests and correlated citations remain candidates. The ledger and approval remain authoritative |
| Engineering and retrieval | `engineering.py`, `reconcile.py`, compiler and context | Validate exact fixtures and preserve graph and context contracts |

## B0 reproduction and correction

Prior AR02-R proposed the architecture profile at one and two repositories. Three and ten returned `UNRESOLVED`. A Python API path alongside a Protobuf declaration reported `OBSERVED_UNITS_WITHOUT_APPLICABLE_MECHANISM` in the scope, but the aggregate was `POTENTIALLY_ESTABLISHABLE` with no reasons.

The reviewed profile binds all requested repository IDs and reports deterministic omissions beyond its first 16 repositories. It generates at most 96 scoped rows under existing per-repository and operational budgets. Explicit input retains its 16-row limit. API relevance distinguishes matches, Protobuf as a narrow declaration-format signal, clearly irrelevant assets or documentation, and unknown relevance. The format signal does not parse or establish any protocol capability.

**B0 checkpoint before B1.** All nine focused acquisition and guided lifecycle tests passed on Windows x64 with Python 3.14.3 in 45.454 seconds. This included a reviewed profile generating 60 requirements across ten independently approved repository scopes. The B0 Python source digest was `6112125d8b462f46c1a761ee1af297f00d0291c49d3a3d5f0c0263fa64ab5455`.

## B1 implementation plan

Preserve the public extraction imports and default observable content. Move parsers, repository joins and source locator requests behind registered descriptors. Compare exact pinned captures before and after and exercise synthetic extension without orchestrator changes. No new protocol, runtime, connector, or graph type is in scope.

## Implemented contracts and traceability

- **B0-R01 and R03.** Scoped architecture requirements preserve their objective-bound identities. The reviewed digest is stable under repository order changes and binds the complete requested repository list. The final compatibility check preserves the original one- and two-repository review digests whenever there are no omissions. The limit omits later assessment rows explicitly and preserves the ordinary authorization gates. Unit tests cover one, two, three, ten and 17 repositories. The CLI control validates all ten approved jobs. [Standalone B0 checkpoint](../reports/adaptive-onboarding/ar03-b/b0-checkpoint.json)
- **B0-R02.** The acquisition report exposes counts of supported, unsupported, irrelevant and unknown source units. A mixed API scope contributes objective-level reasons when Protobuf is observed without support or source relevance is unknown. README and known assets remain irrelevant to this API assessment. Scope limits, deferral, optional requirements, missing grants, explicit input and valid scope checks remain covered by the acquisition and guided tests.
- **B1-R01 and R02.** Static Java/Spring, Node/Express/Angular, Python/FastAPI, OpenAPI and build/delivery parsers now live in named modules. `extraction.py` remains the compatibility entry point, including the old `adapters=` argument. `mechanisms.py` owns the frozen registry contract. The catalog contains only implemented capabilities. Descriptors identify callable responsibility, version, categories, recognition, availability and limitations. Declaration order is by ID. Correlation order is by declared order and ID. Registrations are static trusted Python objects. Invalid or duplicate registrations fail before processing.
- **B1-R03 and R04.** Repository joins receive copies of extracted observations and issued evidence. A registered descriptor declares intermediate kinds to consume. The correlator returns candidate facts and optional unresolved coverage gaps mapped to inspected rows. A single declaration producer can request local locators. Multi-producer observations retain the legacy whole-file proof. The engine validates requests against the authorized path and uses the existing reader and evidence registry. Correlators cannot introduce unknown evidence IDs. The test extension covers invalid locators and foreign evidence.
- **B1-R05.** `observations.py` holds observation equivalence and producer disagreement. This is the extension boundary for future protocol observation contracts. Canonical IDs and ontology remain unchanged.
- **B1-R06 and R08.** Planning and witness inspection use the registered declarations. Planning lists eligible repository correlators as prospective capabilities with limitations. The extractor skips unavailable mechanisms and retains F03 inspected, omitted, unsupported and partial units. A matched unavailable declaration records `ADAPTER_UNAVAILABLE`, including the existing TOML adapter on a host without `tomllib`. Repository correlation carries its existing diagnostics into those rows. The recognized count still describes declaration observations, with correlated output available as candidate facts.
- **B1-R07.** Extraction receipts bind the resultant payload to its approved snapshot. The synthetic declaration and two registered correlator controls demonstrate ordering, capability visibility, real locator digests, a scoped coverage diagnostic, sealed contributions and canonical API projection through the existing compiler. The ledger rejects a changed extraction. A registered observation still follows existing review and publication.
- **B1-R09.** The exact original implicit correlation set is compatible with the earlier fingerprint, so existing eligible contributions still reuse the default version map. If the registered identity, version, order or availability changes, the fingerprint changes. A missing or different mechanism version invalidates explicit reuse and triggers full inspection when refreshing against that prior contribution. Custom trusted adapters must maintain honest version declarations. Guided plans with older acquisition metadata require renewed preflight under the existing stale-plan gate. No storage migration is needed for the equivalent default built-ins.

## Reproducible behavior equivalence

The frozen baseline and final capture include raw candidate facts, issued evidence and content digests, extraction receipts, F03 reports, compiled entity and assertion IDs, graph revisions, and authorized context. The cases exercise OpenAPI generated-interface joins, Angular environment resolution, FastAPI route composition, Java/Spring, Maven, workflow and configuration declarations, structural discovery, and publication of a consumer and provider. Both captures include consumer-first unresolved behavior and reverse-order canonical equivalence.

`capture_equivalence.py` reuses the fixture helpers and pins the fixture Git dates. Run it from the engine root with the root and `tests/v5` on `PYTHONPATH` and a fresh output path. Run the same script from the isolated baseline copy to generate its counterpart. Candidate, evidence, graph and context values are preserved exactly. The capture omits benchmark timing and audit metadata when selecting the composition control. [Baseline capture](../reports/adaptive-onboarding/ar03-b/baseline-equivalence.json) · [Final capture](../reports/adaptive-onboarding/ar03-b/final-equivalence.json)

The two captures are byte-identical at SHA-256 `185a74093ff811d89334b16acb2f3d7feefba3b064897f4bd8d9c9e170e6af3e`. The first capture attempt selected the wrong test class. An early migration run found Java and redaction constants left in the wrong modules. Both issues were corrected before the exact comparison. No substantive output differences were excluded.

## Regression scope and remaining boundaries

The frozen baseline passed all 134 tests in 218.126 seconds under Python 3.14.3 on Windows x64. The final focused command `python -B -m unittest test_extraction test_ingestion_plan test_agents test_reconcile test_compiler test_context test_publication test_structure -q` passed all 64 tests in 32.401 seconds with `tests/v5` on `PYTHONPATH`. Both headless Chrome controls passed using the existing public explorer archive and a freshly generated synthetic export. [Browser evidence](../reports/adaptive-onboarding/ar03-b/browser-regression.json)

The final `python -B -m unittest discover -s tests/v5 -q` run passed all 138 tests in 237.098 seconds with zero failures or skips. The final Python source digest is `183d39cf6a187e8dc998e012ffe2bf20c63240a4b1e05b7ad6b2cc6523b3d858`.

Verified behavior covers existing mechanisms on the pinned inputs. Protocol extraction and protocol-specific canonical identities remain separate tasks. Format recognition can still be unknown, and the supported static categories do not establish semantic completeness. The unavailable-adapter branch has fixture evidence. Exact native release validation remains separate.

[Reproducible implementation checkpoint](../reports/adaptive-onboarding/ar03-b/checkpoint.json)
