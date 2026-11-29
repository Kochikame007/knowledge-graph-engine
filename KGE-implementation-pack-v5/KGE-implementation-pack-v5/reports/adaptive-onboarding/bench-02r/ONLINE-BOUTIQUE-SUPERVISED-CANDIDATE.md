# BENCH-02R · Supervised candidate offline verification

## Candidate and authority boundary

Engine `1cf083c51ebab855be2231a2c0e537317b325c88`, normalized production Python digest `7bc5efa3567dcbd8ea412811f70d4952bd17673f1bd439e288b1f7898c00b636`. The distinct `bench-02r-supervised-live/1` candidate is pinned to the reviewed Online Boutique route and extent manifest. The accepted offline profile retains its `offline:` destination restriction. The legacy profile and automated Codex source guards remain in place. [Approved proposal](ONLINE-BOUTIQUE-SUPERVISED-THREE-ROUTE-PROPOSAL.md) · [Independent planning review](ONLINE-BOUTIQUE-SUPERVISED-THREE-ROUTE-PROPOSAL-QE.md)

- The existing guided lifecycle computes a proposed plan digest during non-ready preflight. A host-supplied `RelayAuthority` must supply the exact run record for that plan and session. The configured host engine identity, current session, operator, source approval, checkout binding, normalized profile, role chats, selected model, account/workspace, framing and absolute UTC window enter the approval check. The policy authorizes the approval digest against the owning session. Readiness carries that digest, and the pending checkpoint carries the same digest. The 120-second guided setting and fixed route and packet limits are enforced.
- `GuidedSessions.claim_supervised_send` checks the current persisted attempt under the existing run lock and saves an exact, single-use record before returning. The record binds the approval, session, role, route, attempt, actual destination, request digest, complete outgoing message hash and byte length, and claim timestamp. The complete canonical message includes approved framing. Its saved digest also appears on the attempt row. Restart can inspect the exact packet, and an existing claim blocks another send. Lock contention rejects a concurrent caller without a new attempt.
- The normal guided response entry point requires an observation from the trusted host, keyed by the saved claim digest. It checks the outbound and reply IDs, canonical response digest, chat and model identity, observed time bounds, projectless clean context and complete visible audit with zero role tool calls. Acceptance rechecks authority and provenance before the exchange saves a reply receipt with the attempt. Model response JSON and caller-provided usage cannot supply this evidence. Trusted host usage, when available and valid, is bound to the receipt. Unavailable usage retains the reservation.
- Generation and verification follow the measured root, payment and checkout order. Each route requires the complete approved read plan and a tool-free submission. Incomplete proof prevents the candidate from reaching proposal review. The existing separate reviewer and publisher still govern activation.

The approval and observation callbacks are trusted local host boundaries. The candidate contains no chat creation or transport sender, and no default CLI authority. The scripted replay supplies in-memory dummy grants and observations to those callbacks. It exercises durable KGE session storage by reopening the guided host around exchanges. It does not qualify an actual account, destination setup, live model/tool visibility, or service-side cancellation. The future trusted host integration and exact live authority require separate review and approval.

## Offline controls

The dummy replay covers an absent approval, altered engine and approval content, wrong and reused session approvals, policy revocation, not-before and expired windows, wrong destination, changed framed bytes, missing and incomplete plans, response replay, concurrent claim, ended packet, and uncertain delivery after a durable claim. It tests an absent or mismatched trusted observation, unexpected tools or context, incomplete audit, and caller-supplied usage. It reopens before a claim and after a claim, confirms duplicate claims fail, and accepts a matching independently supplied observation after an initially uncertain reply. The focused tests also check the exact framed and unframed 64 KiB wire boundary and rejection of an inconsistent saved claim ledger.

All 71 focused engine tests and all 20 comparator tests passed on the frozen candidate.

## Governed replay results

The exact source was clean at `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`, tree `a74a104f4f41aad8d50bbb479c1313f4b08dfbbc`. The frozen dummy replay completed 12 accepted exchanges, 12 durable claims and 12 matching reply receipts. It recorded 68,118 excerpt bytes and 288,000 reserved tokens. The sole trusted dummy usage report was 200 tokens and the other eleven attempts retained 264,000 tokens of outstanding reservations. Maximum request, framed outgoing message, plan and response file sizes were 25,468, 25,563, 1,565 and 2,154 bytes. The same fields totaled 135,131, 136,271, 9,829 and 16,868 bytes across the 12 turns.

The candidate and accepted offline profile both reproduced `rev:1ffc951db3482d2f86dac26723883139e72031b00b2795f2874b28a4fe9369eb`. The six comparator facts, exact handler and checkout caller, both build paths and the declared Service/workload trace matched the original evidence. Both snapshot readers were blocked and counted zero calls during graph queries. The replay checked eight deployment assertions and independently rehashed 20 deployment and six invocation citations on the pinned source outside graph queries. The accepted offline profile also matched its original turn sizes, denial codes and all ledger totals. The dummy candidate recorded zero provider dispatches. Live setup and dispatch remain held.

## Reproduction

Run from the KGE root on Windows with the retained local fixtures. Developer used Python 3.14. Set `$py` to the actual interpreter path if necessary.

```powershell
$repo = (Get-Location).Path
$scratch = "$repo/demo-output/bench-02r-relay-$([guid]::NewGuid())"
$engine = "$scratch/engine"
$pin = '1cf083c51ebab855be2231a2c0e537317b325c88'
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
    $production = @'
from pathlib import Path
from hashlib import sha256
from kge_v5.sources.registry import _digest
print(_digest({p.as_posix(): sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
               for p in Path("kge_v5").rglob("*.py")}))
'@ | & $py -B -
    if ($LASTEXITCODE) { throw 'Production digest failed' }
    $runner = "$reports/bench-02r/offline_qualification_replay.py"
    & $py -B $runner $source $registry $reports $reference --dummy-candidate $pin $production |
        Set-Content -Encoding utf8 "$scratch/replay.json"
    if ($LASTEXITCODE) { throw 'Dummy candidate replay failed' }
    & $py -B $runner $source $registry $reports $reference |
        Set-Content -Encoding utf8 "$scratch/offline-regression.json"
    if ($LASTEXITCODE) { throw 'Accepted profile regression failed' }
    $tests = @('test_supervised_relay', 'test_offline_qualification', 'test_supervised_exchange',
               'test_adaptive_tools', 'test_adaptive_guided', 'test_adaptive_v1r',
               'test_adaptive_role_contract', 'test_adaptive_verification', 'test_model_codex',
               'test_fixture_qualification')
    & $py -B -m unittest @tests -q
    if ($LASTEXITCODE) { throw 'Focused engine tests failed' }
    & $py -B -m unittest discover -s "$reports/bench-02r" -q
    if ($LASTEXITCODE) { throw 'Comparator tests failed' }
} finally {
    Pop-Location
}
```

Compare the proof, graph, citation and accounting fields with [the accepted offline evidence](online-boutique-offline-qualification.json). The candidate adds send claims and reply receipts, and its role destinations and framing can change wire sizes. The lock race may report `STORE_BUSY` or `SUPERVISED_SEND_ALREADY_CLAIMED` for the losing caller. A later claim for the same attempt must report `SUPERVISED_SEND_ALREADY_CLAIMED`.
