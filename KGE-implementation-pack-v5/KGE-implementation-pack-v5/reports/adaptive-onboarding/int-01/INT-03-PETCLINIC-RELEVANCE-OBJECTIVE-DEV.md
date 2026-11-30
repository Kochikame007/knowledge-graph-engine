# INT-03 relevance objective · Developer correction

The relevance renderer at `02cc4e0` used the same fixed owner-detail instruction for every selection. The correction sends the immutable reviewed objective to acquisition and verification, as a quoted data value beside a neutral selection instruction. Both roles build their own evidence and choice handles. The packet boundary checks the objective against the dispatch receipt before forming or restoring a packet, rejects sensitive values, and binds handles to the same goal. The relevance profile version is now 2. Plans, approvals and checkpoints from the held version need fresh preparation and review.

The exact production Petclinic objective, two public pins, four source extents, Ollama limits and ordinary approval workflow retain their previous scope. The generic renderer accepts a reviewed objective for the independently supplied offline fixture. Its two source-derived calls are the same under both goals. Historical span and native selection render paths retain their previous behavior.

## Reproduction

Use the workspace and exact pins described in the [relevance runbook](INT-03-PETCLINIC-RELEVANCE-DEV.md) and run:

```powershell
python -m unittest -v test_petclinic_guided test_model_provider test_local_http_qualification test_explorer test_query test_conditional_http
```

The focused tests exercise a missing or replaced approved objective, a protected value and different neutral goals with reversed candidate order. The pinned replay requires both role packets to contain the exact approved Petclinic objective and rechecks the scoped graph and reader export.

The independent control used `demo-output/petclinicqe/relevance-02-heldout-render-qe.py` with its unchanged `relevance-prep-qe/library.client.ts` fixture. For confirmation, the original failure assertions were inverted in memory and the script's file-writing entry point was skipped. For each role, the two prompts differed only by the corresponding copy or loan objective. Both source-backed options retained their original per-role order. The verifier's order reversed the planner's. Developer made zero live inference calls.

## Frozen Developer result

At `a93224a06c5e2ca24f6efd355e5534bbc81f5b57`, all 60 focused tests passed. The independent original assertions reproduced the defect against the `02cc4e0` renderer before checking the correction. Four legacy renderer controls matched the old bytes. A direct production-profile check admitted the approved Petclinic goal and withheld both alternative fixture goals.

The exact Git archive passed the pinned relevance publication test in 172.450 seconds using intercepted provider transport. It reproduced `rev:2b7d62c147c55d676e40651dad14af768962f8da91e84c45e75aeb2f705f22ba`, with 10 decisive citations, four graph-only paths and three mapping denials. Conservative rendered input bounds were 3,091 and 3,089 tokens. Wire sizes were 3,915 and 3,911 bytes for acquisition and verification respectively. The actual trial remains held for independent QE and same-launch checks.
