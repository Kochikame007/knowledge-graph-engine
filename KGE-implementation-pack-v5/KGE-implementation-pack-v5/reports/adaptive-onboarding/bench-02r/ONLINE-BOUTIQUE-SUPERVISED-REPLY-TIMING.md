# BENCH-02R · Reply acceptance timing correction

## Candidate and scope

Engine `5147cbf446879fcb91f125cd993cdc8ee0ad7978`, normalized production Python digest `76c319efe2b3a4e8564049a8e229a9af8309cb2bdf345b9527120a6e50b2e6ad`. The approved correction addresses authority changes during trusted reply observation in the supervised candidate. The accepted offline and legacy profiles retain their existing behavior. [Architect handoff](../../../tasks/BENCH-02R-semantic-comparator.md#architect-disposition--reply-acceptance-timing) · [Original independent QE finding](ONLINE-BOUTIQUE-SUPERVISED-CANDIDATE-QE.md)

The guided entry point now rechecks the bound approval and earlier of the run and packet deadlines after the initial lookup, before staging the reply. It checks role and source authority before beginning the resumed runtime. At the consumption boundary, the exchange stages the observation in a separate copy of the ledger. It rechecks approval identity, current authority and the packet deadline before changing the active ledger or releasing the plan. An authorization denial before consumption preserves the guided waiting state, the reservation, the offered reply and the single-use send claim. The existing post-save check and restart interruption marker still apply after a valid durable consumption.

## Boundary evidence

- The unchanged direct QE probe reproduced the original defect at the parent. Expiry and revocation each returned a denial after a save that removed the waiting packet and persisted a receipt.
- On the corrected pin, the same probe returned `SUPERVISED_EXPIRED` and `ACCESS_DENIED`, respectively. Each denied case made zero saves, retained the offered reply and waiting reservation, and left the entire ledger intact. The intact case returned the plan and saved its consumed state once.
- The unchanged guided expiry probe closed the run during the second lookup, using real preflight on the pinned fixture. The state and attempt both remained waiting, with zero receipts and zero source reads after expiry. Developer replayed the same boundary with policy revocation and closed the run during the first lookup in a separate variant. Both variants assert equality of the full persisted session before and after denial.
- Focused tests cover a packet deadline earlier than the run deadline, expiry at the run deadline, revoked and mismatched approval, no saves or response application on denial, and duplicate-claim rejection after a denied lookup. A validly saved consumption still reports `SUPERVISED_ATTEMPT_INTERRUPTED` when restarted before processing the plan.

## Frozen regression

Both the dummy supervised candidate and accepted offline profile used clean Online Boutique `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`, tree `a74a104f4f41aad8d50bbb479c1313f4b08dfbbc`. They completed 12 exchanges each and reproduced `rev:1ffc951db3482d2f86dac26723883139e72031b00b2795f2874b28a4fe9369eb` through separate review and publication. The six comparator facts, invocation and deployment citations and graph-only paths matched the previous evidence with both snapshot readers disabled and zero graph-source reads. The candidate retained 12 claims and 12 receipts in the intact control. The prior wire and ledger measurements matched, and provider dispatches were zero. All 73 focused engine and 20 comparator tests passed. Live setup and dispatch remain held.

## Reproduction

Run the [candidate's Windows archive and regression commands](ONLINE-BOUTIQUE-SUPERVISED-CANDIDATE.md#reproduction) with `$pin` set to `5147cbf446879fcb91f125cd993cdc8ee0ad7978` and a fresh scratch directory. Developer used Python 3.14. The normalized production digest is computed by that command block. The original QE scripts are under `demo-output/supervisedqe`.

From the same PowerShell session run the unchanged controls and the two scratch variants below. The variants change the injected boundary only and assert that the full persisted session is unchanged. They leave the original QE script in place.

```powershell
$probe = "$repo/demo-output/supervisedqe/guided-reply-deadline.py"
$probeArgs = @($runner, $source, $registry, "$reports/online-boutique/checkout_consumer_replay.py", $pin, $production)
Push-Location $engine
try {
    & $py -B "$repo/demo-output/supervisedqe/reply-boundary.py"
    if ($LASTEXITCODE) { throw 'Direct boundary probe failed' }
    & $py -B $probe @probeArgs
    if ($LASTEXITCODE) { throw 'Guided expiry probe failed' }
    $variant = @'
import sys
from pathlib import Path

probe, boundary, change, *args = sys.argv[1:]
source = Path(probe).read_text(encoding="utf-8")
source = source.replace("if matched == 2:", f"if matched == {int(boundary)}:")
if change == "revocation":
    source = source.replace("forced = approval_expiry", "forced = now()")
    source = source.replace("    try:\n        return original(self, state, plan, runtime, **kwargs)", """    policy = kwargs["policy"]
    def gate(actor, operation, scope):
        if forced is not None and operation == "supervise_live_run":
            return False
        return policy(actor, operation, scope)
    kwargs["policy"] = gate
    try:
        return original(self, state, plan, runtime, **kwargs)""")
source = source.replace('        before = state["adaptiveCheckpoints"]', '''        assert current == state, "the denials must preserve the full persisted session"
        before = state["adaptiveCheckpoints"]''')
sys.argv = [probe, *args]
exec(compile(source, probe, "exec"), {"__name__": "__main__", "__file__": probe})
'@
    $variant | & $py -B - $probe 2 revocation @probeArgs
    if ($LASTEXITCODE) { throw 'Guided revocation probe failed' }
    $variant | & $py -B - $probe 1 expiry @probeArgs
    if ($LASTEXITCODE) { throw 'Guided first-lookup expiry probe failed' }
} finally {
    Pop-Location
}
```

Inspect the printed results. All denied guided cases should have `WAITING_FOR_RESPONSE`, a `WAITING` attempt, retained waiting packet, zero receipts and zero source reads after the injected change. Direct denials should leave `recordChanged` and `replyReceiptPersisted` false and `saveCalls` zero.
