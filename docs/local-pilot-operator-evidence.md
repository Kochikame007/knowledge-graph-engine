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
