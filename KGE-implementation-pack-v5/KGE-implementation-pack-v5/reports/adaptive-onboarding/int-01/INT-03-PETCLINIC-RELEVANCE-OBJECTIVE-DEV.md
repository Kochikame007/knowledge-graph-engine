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
