# AR03-S bounded acquisition and global contribution reconciliation

## Baseline and reproduction

AR03-S starts from the merged AR03-BR source on `feature/kge-v5-ar03-s` at `99d43d2098daa64c17a6ea6397642f668c262af1`. The original implementation commit is `f4ec81051dc8c82d45a247948c534161a900ff5f`. Both have the same tracked contents and source digest `eb9524c656e64510752fe448d987bd9d4672be69d3771d4d9e633be56623f644`. Ontology 1.0 applies. Three unrelated files were present and remain outside the task.

On the baseline, `ingestion_plan.interpret_objective` listed all 50 synthetic repository IDs in the reviewed architecture profile. After submission of its exact review digest, it returned 96 requirements for the first 16 repositories and put the other 34 in `unassessedRepositoryIds`. The same guided preflight could still produce jobs for the omitted repositories. The baseline suite passed 141 tests in 265.897 seconds on Windows x64 with Python 3.14.3.

## Existing responsibilities and extension

- Guided intake owns user intent, source selection and objective review. `ingestion_plan.interpret_objective` derives architecture requirements for the entire reviewed set. Explicit structured requirements bind their authored definitions and the complete repository set in one intent digest. Requirement identities still derive from the objective and subject fields.
- `lifecycle.preflight` owns whole-scope checks and advances one stable repository partition at a time. It retains compatible results after checking the approved snapshot, binding and clean checkout, registry, base revision, policy, objective, mechanism configuration and assessment budget. Combined mode rechecks independent roles and model egress. Failed assessments can retry after untouched partitions have advanced.
- `queue.IngestionQueue._save_guided` retains one operational record for the session. The existing run lock, session compare-and-set and per-repository completion records govern resume, retry and cancellation. Deferral uses the existing ingestion-control permission. Generation and proposal staging require whole-scope readiness.
- `runtime.IngestionRuntime.stage`, the verification ledger and `reconcile.reconcile` keep repository contributions sealed and retain unresolved reference evidence. At the end, `GuidedSessions._review_batch` checks that every completed contribution matches its job fingerprint, then reconciles across the active base and all completed repositories. Approved provider mappings resolve references without using batch membership or display names as identities.
- `publication.RevisionStore` owns the unified proposal, independent approval and publication. The CLI revalidates guided-plan authority before approval and publication. `context.HarnessContext` retains its existing contract over authorized published knowledge.

## Requirement traceability

- **S-R01 and S-R02.** `test_reviewed_profile_scales_and_explicit_requirements_keep_stable_identity` checks 300 profile requirements from 50 repositories, the full membership review, stable requirement IDs and explicit intent coverage. `test_fifty_repositories_recover_and_publish_identical_cross_batch_knowledge` checks 16/16/16/2 and 9/9/9/9/9/5 partitions and accounts for all 50 repositories.
- **S-R03 and S-R04.** Both large-acquisition tests exercise checkpoint reuse and generation gating. The 50-repository fixture instruments inventory readers to verify that completed assessments are reused. The smaller fixture resumes preflight in a fresh process and checks that a changed assessment budget invalidates the incompatible checkpoint.
- **S-R05, S-R06 and S-R07.** The 50-repository fixture captures a consumer-only unresolved reference with its original citations, verifies both final bindings using the source declarations and approved mapping, and confirms that duplicate provider names and routes yield distinct endpoints. Running the same pins in opposite execution orders and with different batch sizes must produce identical canonical JSON.
- **S-R08 and S-R11.** The fixture verifies pending counts, unsupported required capability, failure and deferral counts, a partial post-publication objective and bounded CLI detail while aggregate requirement totals remain available.
- **S-R09 and S-R10.** The fixture injects a failure after three completed jobs, opens the persisted state in a fresh process, and retries without repeating those jobs. A deferred final job holds the unified proposal. The smaller fixture checks cancellation, unavailable source approval, changed mechanisms and budget, changed registry and publication base, and denied publication after source permission is withdrawn. The large fixture checks independent approval before publication.

## Reproduction and limits

Run `python -B -m unittest discover -s tests/v5 -q` for the full suite. To reproduce the scale fixture and collect timings, add `tests/v5` to `PYTHONPATH`, set `KGE_AR03_S_EVIDENCE` to a writable JSON output path, and run `python -B -m unittest test_large_acquisition -v`. The fixture gives 50 repository IDs separate approval, binding, snapshot and contribution identities under one app code. It reuses three small physical Git checkouts to exercise duplicate declarations and keep the source pins repeatable.

The existing intake cap is 100 repositories and the host assessment budget is 1–100 repositories per call. Every preflight and guarded execution rechecks whole-scope authorization and checkout identity. Assessment results and staged contributions still use a single atomic JSON record. The fixture measures these costs on small sources and does not establish throughput for 50 large, physically separate repositories. Preflight reports bounded summaries for multi-unit scopes, while publication assessment returns aggregate counts and a bounded sample of details. Required unsupported or deferred knowledge keeps the result partial or unknown.

A saved pre-AR03-S operational plan needs a fresh preflight before generation or approval. A previously reviewed architecture profile above the old limit also needs review of its revised digest. Approved graph revisions remain available under the existing publication contracts.

## Observed results

The final Windows x64 suite passed 143 tests in 548.443 seconds on Python 3.14.3 with zero failures or skips. The 12 regenerated AR03-BR controls were byte-for-byte identical to the archived capture.

The four-batch and six-batch runs published the same 245,002-byte canonical graph with two approved cross-repository bindings. They created 50 assessment inventory readers and performed 12 assessment evidence reads each. Assessment took 21.81 and 22.90 seconds. Extraction took 6.95 and 7.26 seconds, and final global reconciliation took 0.050 and 0.057 seconds. Queue records were 646,268 and 646,319 bytes, and each session pointer was 227 bytes. Peak sampled process working set in the separate dedicated run was 55,480,320 bytes, excluding child processes. [Scale fixture measurements](../reports/adaptive-onboarding/ar03-s/enterprise-scale.json) · [Implementation checkpoint](../reports/adaptive-onboarding/ar03-s/checkpoint.json)
