# Independent KGE QA baseline

28 November 2026 · Windows x64 · Python 3.12.14 · Git 2.45.1.windows.1

The checkout moved from the INT-01 branch to merged `main` while QA was in progress. The regression run used an immutable archive of `bca393ecb395f56ae215d02efd8a86a8d2e236b9` with normalized production Python digest `08e4fda13624d2d16e5447b37717e56667fb0e824b4751cd944b2c9ef1aae4e0`. Results below distinguish archived benchmark artifacts from new checks. QA added report and diagnostic files only. The remote **KGE V5 registry smoke** workflow returned `disabled_manually` from `gh workflow list --all --json name,path,state`. Its workflow file was unchanged and Actions was never dispatched.

## Architecture and acceptance coverage

KGE reads registered Git sources at approved commits, extracts observations, verifies semantic candidates against bounded original evidence, reconciles canonical identities, and stages a revision for digest-bound review and publication. Its authorized reader pins the publication before traversing typed edges. Local OS and filesystem isolation are part of the publication trust boundary. [Architecture](../../../ARCHITECTURE.md) · [Test plan](../../../TEST-PLAN.md) · [Acceptance matrix](../../../ACCEPTANCE-MATRIX.md) · [Implementation progress](../../../PROGRESS.md)

**198 V5 tests passed across 33 modules** on the frozen merge commit, including the seven INT-01 controlled provider tests. The suite exercises source identity and scope, bounded evidence, role separation and egress checks, verifier proof rejection, revision approval and rollback, scoped query visibility, traversal, and end-to-end ingestion. The 50-repository acquisition test also passed. A local Windows native fixture record was generated, including graph and traversal digests. The other native OS targets were outside this run.

The shell injected empty, Sites-specific Git configuration values. Windows Python lost the empty entries when tests restored the environment using `patch.dict`, producing `missing config value GIT_CONFIG_VALUE_0`. The successful run cleared the injected Git configuration for each offline test process. It ran each discovered `test_*.py` module with `python -B -m unittest <module> -v` in its own process and temporary directory. Sandbox-only checkout errors were checked on the host.

## Online Boutique comparative acquisition

The clean public checkout was pinned to `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`, Git tree `a74a104f4f41aad8d50bbb479c1313f4b08dfbbc`. Regenerating the source reference produced a byte-identical 376-assertion inventory with SHA-256 `319200626865ab223bc629df30baf4558f073bee3b71581698a07e9b002c8e45`. QA ran the archived publications through the scorer again using original pinned Git blobs. Every recomputed scoring field matched the archive. [Source pin](https://github.com/GoogleCloudPlatform/microservices-demo/commit/c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712) · [Reference inventory](../bench-02/reference-graph.json) · [Rescore command](rescore.py)

- The archived deterministic and declarative graphs have 60 concepts, 83 relationships and 44 evidence records. Both establish 79/376 reference facts (21.0% recall). All 79 comparable predictions match. This precision is limited to the scorer's recognized fact classes. Declarative mode used ordinary extraction after `NO_APPROVED_CAPABILITY`.
- Of 44 evidence digests, 42 matched normalized Git text directly. Two matched after reproducing redaction of GitHub Actions `id-token` permission values. Every published relationship referenced existing evidence. Digest replay and relationship reference integrity are separate from whether a citation supports an assertion.
- All archived modes required a reviewed translation of the original objective into nine generic acquisition categories. Combined and adaptive then stopped at model admission with `MODEL_ADAPTER_REQUIRED`. Their precision and recall are unmeasured. [BENCH-02](../bench-02/REPORT.md) · [Archived scores](../bench-02/scores.json)

The fresh deterministic control on the frozen merge produced a byte-identical publication with SHA-256 `5352a706855684f80701bc07df339636688f896e18505ffa037d722462a62716`. It reproduced the 79/376 fact score and all 44 evidence outcomes. Its rescore differs from the archive only in the publication source reference attached to the repository match. The first publish attempt returned `APPROVAL_REQUIRED`. A separate reviewer approved the digest before the publisher activated the revision. This run used zero model calls. It reran deterministic acquisition only. The fresh run used per-mode execution without allocation tracing, so its 524.2 s elapsed time is a local observation.

## Public repository spot checks

- PiggyMetrics at `6bb2cf9ddbca980b664d3edbb6ff775d75369278` matched both sampled AccountController routes and the selected Maven dependency (3/3 comparable facts and 2/2 evidence checks). [Source pin](https://github.com/sqshq/PiggyMetrics/commit/6bb2cf9ddbca980b664d3edbb6ff775d75369278)
- Spring PetClinic at `3aae6ccdd35535054dc972439a461243d41655e2` matched both sampled OwnerController routes and both selected Maven dependencies (4/4 comparable facts and 2/2 evidence checks). [Source pin](https://github.com/spring-projects/spring-petclinic/commit/3aae6ccdd35535054dc972439a461243d41655e2)

Each sample used a controller and POM under a selective source scope. These checks establish the behavior of the sampled adapters on the two pins. [Public sample harness](../../../../../tests/v5/public_benchmark.py)

## GATE-01 semantic impact

The source-side oracle independently establishes six acceptance areas from the pin. It verifies the RPC signature, the shared and provider-local `ChargeRequest` fields, the registered handler and helper, checkout's typed client call, both module build contexts, and the declared checkout-to-payment deployment linkage. It hashes 23 source spans. Its source and assertions are excluded from benchmark intake and graph-only reader input. The deployment facts describe checked-in declarations. [Source-only oracle](gate_source_oracle.py) · [Pinned evidence hashes](gate-source-oracle.json)

The archived graph-only control fails. QA reran 20 reader commands against a digest-checked copy of the archived revision in a read-only test fixture. The replay matched the archived query trace in full. The approved reader finds payment and checkout applications and containment. Contract, operation and schema searches return no items. The graph has zero implementation bindings and returns no typed `CALLS` or `INVOKES` path and no impact path. Common-repository containment is the positive traversal control. The graph cannot establish the implementation, consumer or deployment effects that the pinned source supports. Adaptive GATE-01 remains blocked on a qualified model and governed publication. [Acceptance report](../bench-02/gate-01/REPORT.md) · [Authorized graph-only query](../bench-02/gate-01/query_gate.py)

GATE-01 also failed against the freshly published deterministic revision. Its 20 query responses matched the archived trace in full.

The unseeded objective returned `expand` with `ambiguous_objective`. Seeding the payment application returned partial context with budget and coverage limitations. Direct typed searches and traversal still showed the semantic gaps, independently of objective interpretation. [Query trace](../bench-02/gate-01/query-trace.json)

## Scripted and real-model qualification

INT-01 tests use controlled provider responses. Protobuf and Forge tests use scripted roles and validate the adaptive proof, governance, and lifecycle contracts. The prior release candidate's historical local model smoke applied to a bounded synthetic fixture on an earlier integration path. The current source-free Ollama version probe returned connection refused. No approved live role profile was supplied. This QA baseline contains zero live inference calls, source transmissions to a model, or measured model tokens. [INT-01 implementation report](../../../tasks/INT-01-governed-model-provider-integration.md) · [Historical smoke](../../../fixtures/remediation/model-smoke-windows.json)

## Reproducible findings for the Architect and Developer

1. **INT-01 can reach the provider chat boundary after the caller deadline.** The independent probe holds admission until the caller returns `MODEL_TIMEOUT`, then releases it. The mocked chat boundary is reached after timeout. The probe uses synthetic input, zero source bytes and no actual network. Acceptance should require zero new dispatches after the effective deadline. [Source-free deadline probe](provider_deadline_probe.py) · [Factory](../../../../../kge_v5/execution.py) · [Ollama adapter](../../../../../kge_v5/model_ollama.py)
2. **The BENCH-02 scorer omits semantic outputs from its observed key set.** The QA rescore mutates an in-memory graph copy with one named `DataContract`. The schema-kind count rises from zero to one and L4 matches remain zero. Code inspection shows the key builder has no mappings for contract, operation, schema, binding, invocation or deployment facts. The 79/376 structural comparison is reproducible. A genuine adaptive comparison needs a scorer with explicit keys and positive and negative fixtures for the semantic classes. [Scorer](../bench-02/score.py) · [In-memory probe](rescore.py)
3. **Workflow permission evidence changes under redaction.** Recompute evidence digests against the source pin. Two records from `.github/workflows/ci-main.yaml` and `.github/workflows/cleanup.yaml` reproduce only after replacing an `id-token` permission value with `[REDACTED]`. That value is a permission enum. The resulting evidence loses the permission setting. [Evidence checks and file paths](../bench-02/scores.json)

## Reproduction

Run from the repository root with an installed Python 3.12+ and Git. For the Windows harness used here, set `$env:GIT_CONFIG_COUNT='0'` for the offline test process. Set `$env:PYTHONPATH=(Get-Location).Path` when running report scripts that import the engine directly. The `qa-baseline` scripts are adjacent to `bench-02` under the implementation pack's reports.

- `python -B -m unittest discover -s tests/v5 -v`
- `python -B tests/v5/native_gate.py record <windows-output.json>`
- `python -B tests/v5/public_benchmark.py piggymetrics <piggy-checkout>` and `python -B tests/v5/public_benchmark.py petclinic <petclinic-checkout>`
- `python -B <bench-02>/reference.py <online-boutique-checkout> <reference-output.json>`
- `python -B <bench-02>/run.py <online-boutique-checkout> <fresh-scratch-directory> <benchmark-output-directory>`
- `python -B <qa-baseline>/rescore.py <online-boutique-checkout>` and `python -B <qa-baseline>/gate_source_oracle.py <online-boutique-checkout>`
- `python -B <qa-baseline>/provider_deadline_probe.py`
- `python -B <bench-02>/gate-01/query_gate.py <deterministic-workspace> <published-graph.json> <query-trace.json>`
