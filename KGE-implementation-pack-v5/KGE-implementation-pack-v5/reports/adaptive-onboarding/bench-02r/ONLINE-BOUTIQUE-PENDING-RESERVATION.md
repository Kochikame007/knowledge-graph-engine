# BENCH-02R · Pending reservation integrity

## Correction

Candidate `c5e41482603c68494a4f562a9513b4310926d027` implements the bounded correction approved at `c33fcaeed84ee5dd4fc9a216fda3b865c9c58c6b`. The offline profile checks the pending packet and reservation together. The ledger must have consecutive session and role-route ordinals and exactly one final `WAITING` row. The pending row must match the complete packet envelope, 24,000-token reservation, normalized excerpt bytes, serialized payload bytes and complete request bytes. The check uses the persisted pending body without reading source. Response consumption uses the row returned by the validator. An intact earlier attempt keeps its original response digest.

`GuidedSessions.run` checks a persisted pending record before preflight or mutation. Packet retrieval and direct consumption also enforce the invariant at their boundaries. Inconsistent state returns `ADAPTIVE_CHECKPOINT_STALE`. A durably consumed response without a pending packet retains the existing `SUPERVISED_ATTEMPT_INTERRUPTED` behavior. Validation of historical rows covers their sequence, identities and accounting bounds. Exact byte recomputation uses the currently retained pending body.

## Fault-injection and restart results

Both unchanged local QE probes reproduced the reservation defect at the parent checkpoint. On the corrected archive, the retrieval probe returned the intact packet with two attempts, 48,000 reserved tokens and zero source reads. Missing reservation, changed reservation/excerpt counters and changed packet body all returned `ADAPTIVE_CHECKPOINT_STALE` without a packet body, source reads or changes to the persisted record. The intact consumption probe applied the second response to attempt two. Missing and altered rows both denied consumption, and the earlier response digest stayed unchanged in every case.

Focused tests cover duplicate waiting rows, a consumed row in the pending position, row order, session and role-route ordinals, request digest and destination identity, all three byte counters and the token reservation. They check unchanged ledger and response state and no save call on denial. A persisted guided-session test checks retrieval and response submission with zero runtime calls. An intact JSON checkpoint round trip validates the same pending envelope, consumes its exact row and retains the interruption result on restart.

## Governed replay

The frozen guided replay uses Online Boutique `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`, tree `a74a104f4f41aad8d50bbb479c1313f4b08dfbbc`, and the same reviewed registry and independent reference as the [original offline qualification](ONLINE-BOUTIQUE-OFFLINE-QUALIFICATION.md). The archive retained the CRLF reference SHA-256 `e4847cfbe89d1dbd0ebaed85c9e3a017c34d75e7f7bf9f2aa62ae857ef7fc716`, which matches QE's archived input. The replay completed 12 accepted exchanges through separate review and publication, 68,118 excerpt bytes and 288,000 reserved tokens. One controlled report accounted for 200 tokens. The remaining attempts retained 264,000 tokens of unknown reservations. Maximum complete request, plan and response-file sizes were 25,453, 1,565 and 2,139 bytes.

The approved graph reproduced `rev:1ffc951db3482d2f86dac26723883139e72031b00b2795f2874b28a4fe9369eb` and all six comparator facts. The handler, checkout invocation and declared deployment paths passed graph-only queries with both readers disabled and zero source reads. The replay checked eight deployment assertions and rehashed 20 deployment and six invocation citations. The graph-only trace, citation identities, 12 turn measurements, denial codes and session, role and route ledger totals matched the original evidence exactly. All 67 focused engine tests, including the legacy supervised profile, and all 20 comparator tests passed. Provider dispatches were zero. Live readiness remains held pending separate approval and independent QE.

## Reproduction

Run from the KGE root on Windows. Use the existing local QE scripts and the pinned local fixture. Set `$py` to the actual interpreter location if necessary. Developer used Python 3.14.

```powershell
$repo = (Get-Location).Path
$scratch = "$repo/demo-output/bench-02r-pending-$([guid]::NewGuid())"
$engine = "$scratch/engine"
$pin = 'c5e41482603c68494a4f562a9513b4310926d027'
$source = "$repo/demo-output/qa-2026-11-28/online-boutique"
$registry = "$repo/demo-output/online-boutique-supervised-qe/deterministic/knowledge/config/scope.json"
$reports = "$engine/KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding"
$reference = "$reports/bench-02r/online-boutique-payment-reference.json"
$py = 'python'
New-Item -ItemType Directory -Path $engine | Out-Null
git archive --format=tar --output="$scratch/engine.tar" $pin
if ($LASTEXITCODE) { throw 'Engine archive failed' }
tar -xf "$scratch/engine.tar" -C $engine
if ($LASTEXITCODE) { throw 'Engine extraction failed' }
git -C $source rev-parse HEAD 'HEAD^{tree}'
git -C $source status --porcelain
Get-FileHash -Algorithm SHA256 -LiteralPath $registry,$reference
$env:GIT_CONFIG_COUNT = '0'
$env:PYTHONPATH = '.;tests/v5'
Push-Location $engine
try {
    foreach ($probe in @('reservation-controls.py', 'consume-controls.py')) {
        & $py -B "$repo/demo-output/offlineqe/$probe"
        if ($LASTEXITCODE) { throw "QE probe failed: $probe" }
    }
    $tests = @('test_offline_qualification', 'test_supervised_exchange', 'test_adaptive_tools',
               'test_adaptive_guided', 'test_adaptive_v1r', 'test_adaptive_role_contract',
               'test_adaptive_verification', 'test_model_codex', 'test_fixture_qualification')
    & $py -B -m unittest @tests -q
    if ($LASTEXITCODE) { throw 'Focused tests failed' }
    & $py -B -m unittest discover -s "$reports/bench-02r" -q
    if ($LASTEXITCODE) { throw 'Comparator tests failed' }
    & $py -B "$reports/bench-02r/offline_qualification_replay.py" $source $registry $reports $reference |
        Set-Content -Encoding utf8 "$scratch/replay.json"
    if ($LASTEXITCODE) { throw 'Guided replay failed' }
} finally {
    Pop-Location
}
```

Inspect the statuses printed by both unchanged QE scripts. Their assertions preserve the original positive and packet-body controls, and the missing and altered reservation cases should each print `ADAPTIVE_CHECKPOINT_STALE`. The replay JSON contains per-attempt and aggregate counters, the published revision and stable assertion and citation identities.
