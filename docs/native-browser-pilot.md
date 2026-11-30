# Run a local native browser pilot

Use the two-source GetaBreak native profile allowed by the host. For development and QE fixture qualification, use the fabricated `getabreak-synthetic` enrollment. The existing exact profile retains its fixed inventory digest, pin and tree checks, mapping, and reviewed per-read bounds. The launcher supplies no source onboarding, registry changes, model access, or external service.

## Configure a disposable workspace

Use the ordinary CLI to enroll the local checkouts, complete separate source and mapping reviews, and create the operator's guided intake with the profile's exact pins, limits and objective. Keep the returned session ID and the two existing `source:` approval IDs. Do not precompute the browser plan or approve the browser workflow artifacts in the CLI.

The deployment-owned host file has one optional `browserNativePilot` object with these fields.

- `sessionId` is the exact operator-owned guided intake.
- `sourceApprovals` is the two exact approved source IDs.
- `roles` maps `operator`, `native-reviewer`, `knowledge-reviewer`, `publisher`, and `reader` to five distinct existing principal names. Retain the ordinary grants for each existing operation. In particular, the two reviewers need their respective review and approval grants, the publisher needs proposal and source publication grants, and the reader needs authorized knowledge, concept, assertion, binding, reference-state and evidence reads. Publication history appears only when that principal has its existing history grant.

Credentials and host configuration stay with the respective launcher. Start one foreground launcher under each role's existing local credential.

```powershell
python -B -m kge_v5 --workspace $workspace --host-config $hostConfig --json guide serve-native-pilot $session $role
```

Each launcher prints a literal-loopback URL and short-lived one-use pairing code. Open the URL directly and enter the code into that page. Browser labels reflect the authenticated role. Reloading the page keeps its pairing while the same launcher is active. A new launcher requires fresh pairing.

## Complete the workflow

1. As operator, check readiness. Inspect the objective, two pins and plan, then prepare the native candidate.
2. As native reviewer, inspect the selected conditional call, mapped provider, evidence and exact review digest. Approve the displayed candidate.
3. As operator, confirm each pending repository job separately. Staging preserves the previous active publication.
4. As knowledge reviewer, review the staged proposal, then approve that exact review in a separate action.
5. As publisher, inspect the proposal and base and explicitly activate it.
6. As reader, open the exact new publication. Inspect the conditional trace from either endpoint, open the three decisive citations and copy or download the finding.

Status refresh reads the current guided checkpoint and publication. An unreadable action response preserves the last confirmed stage and count. Refresh before taking another action. A confirmed completion can expose the next pending job, and a saved unfinished attempt withholds browser dispatch until ordinary CLI reconciliation confirms the outcome. If preparation or review was interrupted before the launcher recorded an authoritative result, the browser withholds further actions. Stop and review the existing CLI state with the responsible role before starting a separate attempt.

After a typed action denial, the browser rereads authorized status. A confirmed expired session requires a fresh launcher and pairing. A failed job directs the operator to the saved CLI status.

The reader trace uses the exact active publication and current graph permissions. Reverse reading changes the row order while retaining each relationship's original source and target. The conditional binding includes its condition and citation disclosure. The caller and handler controls open their authorized endpoint, and Back restores the originating control. A missing decisive citation, missing binding or mismatched publication identity withholds the complete finding and its controls.

## Replay on fabricated sources

Run from a clean engine checkout. Windows example using Python, Git, Node with global WebSocket support and Edge.

```powershell
$env:PYTHONPATH = '.;tests/v5'
$env:GIT_CONFIG_COUNT = '0'
Remove-Item Env:KGE_NATIVE_PILOT_BROWSER -ErrorAction SilentlyContinue
python -B -m unittest -v test_cli.CliTests.test_native_browser_workflow
$env:KGE_NATIVE_PILOT_BROWSER = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
python -B -m unittest -v test_cli.CliTests.test_native_browser_workflow
$env:KGE_PILOT_BROWSER = $env:KGE_NATIVE_PILOT_BROWSER
python -B -m unittest -v test_pilot_browser test_cli.CliTests.test_synthetic_direct_http_requires_paired_review_across_processes test_cli.CliTests.test_exact_direct_http_inventory_is_bound_across_processes test_direct_angular_http test_publication test_reviewed_source test_petclinic_guided
```

The first pass exercises typed HTTP admissions and durable state on the fabricated volume lookup. The second starts all five role launchers and drives the browser pages. All test data is disposable. Provider access is trapped for both passes. The Edge reader process traps source readers, and the browser replay counts external page requests.
