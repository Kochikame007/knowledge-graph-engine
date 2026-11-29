# BENCH-02R · Guided session identity

## Correction

Candidate `d40de4ceca509d31228fb61a03c147ab1b33950b` implements the correction approved at `3f9f214e91c7694d0c98b126f4b3f44ee692b18b`. The pending-reservation validator requires a session ID supplied by the host. The guided runner and packet retrieval pass the current session ID after checking the persisted session. The exchange consumer uses its owning session ID. The same ID must appear in the packet envelope and every reservation row. Transplanting an internally consistent pending packet and ledger between two otherwise identical sessions now returns `ADAPTIVE_CHECKPOINT_STALE`.

The existing offline validator still checks packet digests and reservation accounting. An intact same-session restart still returns the exact packet and consumes the validated reservation. The correction leaves the legacy profile and its interrupted-consumption behavior in place.

## Identity and reservation controls

- The unchanged QE synthetic probe reproduced foreign retrieval and foreign consumption on the parent. On the correction it returned the exact intact same-session packet and returned `ADAPTIVE_CHECKPOINT_STALE` for both foreign operations. The foreign retrieval disclosed no feedback and made zero source reads. The direct foreign consumer made zero save calls.
- The unchanged QE control using real guided preflight and source approvals also denied foreign retrieval on the exact Online Boutique fixture. The receiving and donor checkpoints stayed intact, and both source readers counted zero calls. The approved profile was identical in both sessions.
- A focused test persisted both sessions and checked both `GuidedSessions.run` operations. Retrieval and response submission returned `ADAPTIVE_CHECKPOINT_STALE` before any runtime call. The test also checks that direct consumption leaves the offered response and the copied ledger unchanged. A separate ledger mutation checks the ID on an earlier accepted row.
- The shared synthetic fixture now issues packets under the same ID as the original guided positive fixture. The original reservation and consumption scripts ran unedited. They still accept the intact positive and reject missing and altered rows, and the packet-body control still fails closed. The same-session restart and interruption tests passed.

## Governed replay and regression

The frozen engine replay ran against clean Online Boutique `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`, tree `a74a104f4f41aad8d50bbb479c1313f4b08dfbbc`. The retained registry and archived reference SHA-256 were `94b0805ba0556a9ef3c2664e662ec53187f68c7e1ecc8eaadad385d804fa3510` and `e4847cfbe89d1dbd0ebaed85c9e3a017c34d75e7f7bf9f2aa62ae857ef7fc716`. The latter is the archived CRLF input.

All 12 exchanges and the separate review and publication reproduced `rev:1ffc951db3482d2f86dac26723883139e72031b00b2795f2874b28a4fe9369eb`. The six comparator facts and the graph-only handler, checkout and deployment paths matched, with zero graph source reads. Invocation and deployment citation identities, turn and wire sizes, denials and all session, role and route ledger totals matched the prior evidence. The replay recorded 68,118 normalized excerpt bytes, 288,000 reserved tokens, one synthetic trusted 200-token report and 264,000 unreconciled reserved tokens. It made zero provider dispatches.

All 68 focused engine tests, including the legacy supervised profile, and all 20 comparator tests passed. GitHub smoke settings and the unrelated benchmark edit were preserved. Independent QE owns disposition. Live qualification remains held.

## Reproduction

Use the Windows PowerShell commands in the [pending-reservation report](ONLINE-BOUTIQUE-PENDING-RESERVATION.md#reproduction), setting `$pin` to `d40de4ceca509d31228fb61a03c147ab1b33950b` and choosing a fresh scratch directory. Developer used Python 3.14. The original reservation controls, focused engine tests, comparator tests and complete replay are all in that block. Then use the same variables to run these unchanged QE identity probes.

```powershell
Push-Location $engine
try {
    & $py -B "$repo/demo-output/reserveqe/session-identity.py"
    if ($LASTEXITCODE) { throw 'Synthetic identity probe failed' }
    & $py -B "$repo/demo-output/reserveqe/guided-session-identity.py" "$reports/bench-02r/offline_qualification_replay.py" $source $registry "$reports/online-boutique/checkout_consumer_replay.py"
    if ($LASTEXITCODE) { throw 'Guided identity probe failed' }
} finally {
    Pop-Location
}
```

Inspect the output for `ADAPTIVE_CHECKPOINT_STALE` on the foreign operations. The logs must show zero reads and saves on the applicable denied boundaries and no real guided checkpoint changes. Compare the stable fields of `replay.json` with [the frozen prior evidence](online-boutique-offline-qualification.json). Expiry times, session identities, and their derived profile and request digests are variable across runs.
