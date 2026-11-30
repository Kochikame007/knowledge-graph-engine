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

The browser confirms a recorded job failure only when the saved lifecycle result identifies the exact reserved action and attempt. An interrupted response or another attempt's failure keeps the outcome unconfirmed. Both cases withhold further browser dispatch for that job until the lifecycle independently settles it. A pairing code that is no longer available requires a fresh launcher and its new pairing page.

The reader trace uses the exact active publication and current graph permissions. Reverse reading changes the row order while retaining each relationship's original source and target. In both directions, the binding evidence disclosure precedes the two endpoint controls in keyboard order. Opening an endpoint moves focus to its heading. Back restores the originating control and open evidence. A missing decisive citation, missing binding or mismatched publication identity withholds the complete finding and its controls.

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

## Developer qualification

The implementation pin is `1cac1711c53741fe117dec04dfcb19c0d0214279`. Its `kge_v5` tree is `528450698b7de5478b5d3bd86c7e016ee9b7c369`. It includes the Designer and Frontend corrections following the initial fixture integration at `f54ecfd`.

- The focused HTTP replay passed in 34.647 seconds from the frozen archive. It covered wrong-role and early actions, duplicate requests, an unresolved durable reservation through a fresh launcher and pairing, explicit CLI reconciliation, rejection of a different publication ID at the same base revision, and prior-active preservation. The authorized reader traversed both directions with source reads trapped. All three proof locators rehashed against their fixture data. Removing binding, citation or reader grants withheld the corresponding output.
- The frozen Edge replay passed in 37.978 seconds. Five separately paired launcher roles performed eight explicit browser actions. Edge recorded zero non-loopback page requests. A dropped job acknowledgment retained the last confirmed count and required refresh. The trace rows kept the original relationship direction in both readings. Keyboard Back restored its endpoint control and citation disclosure. A wrong-revision result cleared the finding and export controls. Typed access denial reread authorized status, and an expired session directed the user to pair with a fresh launcher.
- The authorized disposable fixture revision was `rev:799120a51d34bd09e1dbb0d42f92421d1fca2fe857b6fcb637f7ec299d0a1982`. The browser downloaded the finding with that exact revision, its publication ID and three decisive citations.
- Four accepted GetaBreak and Petclinic demos, three accepted offline pilot HTML files and the accepted fixture-browser reader HTML all matched their recorded hashes. The GitHub smoke workflow stayed disabled.
- The broader `1cac171` replay ran 54 tests. Fifty passed and three optional real-pin tests were skipped. The existing oversized-body admission case hit Windows socket abort `10053` before the client read the response. Its isolated rerun passed. The request-body guard and original test were preserved.

### Recorded failure and pairing replay

From the exact replacement checkout with the environment above, run the following tests before the Edge replay.

```powershell
Remove-Item Env:KGE_NATIVE_PILOT_BROWSER -ErrorAction SilentlyContinue
python -B -m unittest -v test_cli.CliTests.test_native_browser_workflow test_cli.CliTests.test_native_browser_confirms_only_its_recorded_failure test_cli.CliTests.test_native_browser_withholds_an_interleaved_failure
```

Copy the original independent scripts `independent-failure.py` and `independent-edge.py` from `demo-output/getabreak-browser-1cac-qe` into disposable scratch. Run the first without Edge configured and the second with `KGE_NATIVE_PILOT_BROWSER` set. Run both from the frozen engine root with `PYTHONPATH=.;tests/v5`. The probes write scratch beside their script files.

The replacement pin is `5e99923a62271a72dadf53bf514946e24ecd6ab9`, with production tree `8188046f596971967414f5ac8efbb8602029c1e6`.

- Developer replayed the unchanged independent failure probe in 18.547 seconds. The first reservation durably recorded a failed result. The browser returned `409 JOB_FAILED` and status stayed `FAILED` through refresh and fresh pairing, with no action after either. A captured replay was denied and the prior revision was preserved.
- Developer replayed the unchanged independent Edge probe in 37.159 seconds. Initial and paired expiry asked for a fresh launcher. Evidence preceded both endpoints in keyboard order in each trace direction, Back restored focus and open evidence, and a mismatched publication cleared the finding. Five roles performed eight actual lifecycle requests without any external page request. The published fixture revision matched `1cac171`, and the downloaded fixture finding hashed to `3a1e8b310d484f9fad5644c448bf1d00ff85b2454c338be4940963a2b91e8268`.
- All three tracked native HTTP controls passed in 131.963 seconds. The genuinely interrupted attempt and the interleaved CLI failure stayed unconfirmed and withheld a new action. The recorded browser failure stayed confirmed across relaunch. The existing CLI settled the interrupted job before the browser offered the distinct remaining job.
- Ten prior fixture HTTP and publication checks passed in 28.906 seconds from the replacement archive, including the oversized-body admission case and the unresolved-attempt restart control. To repeat this narrower compatibility set, run `python -B -m unittest -v test_pilot_browser.PilotBrowserTests.test_http_admission_revocation_and_expiry test_pilot_browser.PilotBrowserTests.test_unresolved_persisted_attempt_requires_cli_reconciliation_across_launchers test_publication`.
- The engine archive, browser profiles, fixture data and probe copies were disposable. The actual GetaBreak run remains gated on independent fixture acceptance.
