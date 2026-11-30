# PO-03/PO-04 local pilot Developer evidence

The [operator walkthrough](local-pilot-walkthrough.md) uses the existing fabricated eligibility fixture and ordinary deterministic CLI commands. A distinct reviewer approves source and the exact knowledge proposal, a publisher activates it, and the reader independently exports the published finding. No new grants are defined.

`guide export-status <session> --output <file.html>` writes one self-contained HTML document after authenticating the session. Existing validation-only preflight checks eligible saved plans. An established mismatch can identify a stale plan, while missing authority or insufficient detail produces an unavailable assessment. The page gives the workspace’s authorized active revision separately from the session’s active or historical publication. Snapshot files show their captured time. Export to a new filename to refresh.

The projection limits output to the session identity, eligible objective text, reviewed scope and plan, confirmed stage, job counts, supported reason and next command, and authorized revision information. Plans outside the ordinary deterministic pilot carry no live revalidation or run recommendation. The browser file has no application requests or write actions. It has no automatic link to an explorer, which is exported separately under the reader’s current permissions.

## Exact replay

Run from a clean checkout of the frozen implementation. The focused test creates and removes its own Git fixtures, workspace, publication store, artifacts, and browser profile. Node.js with global WebSocket support and an installed Chromium browser are required for the headless check.

```powershell
Get-ChildItem Env:GIT_CONFIG* |
    Where-Object Name -Match '^GIT_CONFIG_(COUNT|KEY_\d+|VALUE_\d+)$' |
    ForEach-Object { Remove-Item -LiteralPath ('Env:' + $_.Name) }
$env:PYTHONPATH = '.;tests/v5'
$env:KGE_PILOT_BROWSER = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
python -B -m unittest -v test_pilot_status test_cli.CliTests.test_local_pilot_status_tracks_interruption_staleness_and_publication
python -B -m unittest -q test_cli.CliTests.test_guided_intake_and_batch_publication test_cli.CliTests.test_guided_batch_keeps_valid_checkpoints_and_discards_cancelled_work test_cli.CliTests.test_synthetic_direct_http_requires_paired_review_across_processes test_cli.CliTests.test_exact_direct_http_inventory_is_bound_across_processes test_publication test_query test_adaptive_guided test_reviewed_source
$env:KGE_PETCLINIC_PINS = '<absolute path to the existing local Petclinic pins>'
python -B -m unittest -v test_petclinic_guided test_cli.CliTests.test_pinned_native_petclinic_requires_exact_review_across_processes
```

The focused replay verifies the intermediate run checkpoint, early publisher denial, distinct approval and activation, stale plan recovery, and historical status after an authorized fixture rollback. It tests withheld status details, revoked session and export permissions, and absence of checkout paths and credentials. With engine source reads and provider calls trapped, it checks the graph-only `POST /eligibility` method, repository, controller evidence path and independently hashed fixture evidence. It verifies the explorer revision before opening it next to the status page in the same isolated browser test.

## Developer results

- Frozen engine `2386a845535c7d76d296f2b8f884176cd212ac57`, production tree `4c3d543a11c55d6ddb924a0e4ad7e39a26a5c65d`. The frozen Git archive passed all four focused tests in 34.106 seconds and all 30 regressions in 226.433 seconds. Headless Edge rendered the three status snapshots with their expected state labels and opened a reader view titled `POST /eligibility` on the same confirmed revision. The ordered PowerShell walkthrough also completed from clean disposable state with the two interactive launches deferred to the headless check.
- The confirmed fixture revision was `rev:6cbd6f0243c7e5485bfaeaa2c58bfefdeab7b75d67ad5ed4a5c155c0e5ef17bb`. A genuinely stale run preserved it. Executing the displayed preflight command produced a fresh plan against that revision. After rollback, the export labeled the session’s publication historical and showed the restored prior revision as active.
- Frozen browser replay SHA-256 values follow. The status digests include their capture time and session identity and can differ on replay.
  - `stale.html` `d9cae057ead560d8dcabb064ba4f650087a966787e0f216626a231c954bd7a34`
  - `active.html` `5adf4227a2be9f7cb6ddd439435d21b9a4868cea70f0e0266c0743d1a39fc7df`
  - `historical.html` `dde321914db278f9d4e78d12ae24b71106d04f0648056c95288da3592d663c57`
  - `reader.html` `0d2e1fbdf9e1a64f97738338ff1459e3037cde6c0a92f2578f18ea4c8fed9459`
- All 17 pinned Petclinic native and scripted regressions passed in 479.630 seconds in the shared checkout. The native CLI reproduced revision `rev:977da63da5604d2b5608e71465ba9e04ac27aaece813f055bd83db10fd106039` and reader export SHA-256 `b4c859a81b4e652f9151a1f001988fd5d31a3f62286aea76fd94ab0b168b8f4f`.
