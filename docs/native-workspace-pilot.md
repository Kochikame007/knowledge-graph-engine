# Browser-first native fixture pilot

Use a disposable local workspace with the existing `getabreak-synthetic` enrollment and its two clean fabricated checkouts. Provision ordinary exact source approvals and the single reviewed provider mapping before opening the browser. The workspace starts with no guided session or readiness plan. A prior active revision may be present.

Configure the trusted host with a `browserNativeWorkspace` object. Its `catalogId` identifies the one enrolled pair. Set `sourceApprovals` to the two existing `source:` IDs and `mappingApproval` to the accepted provider mapping's existing `approval:` ID. Map `operator`, `native-reviewer`, `knowledge-reviewer`, `publisher` and `reader` in `roles` to five distinct existing principals. Give them only the ordinary grants for their roles. An authorized history view also requires the existing publication-history grant. Keep the enrolled profile, exact objective and bounds in the existing host configuration.

Start each role before opening the operator's workspace entry. Run each launcher under its own existing local credential.

```powershell
python -B -m kge_v5 --workspace $workspace --host-config $hostConfig --json guide serve-native-workspace $role
```

Each launcher prints its own literal-loopback URL and one-use pairing code. Open the operator URL, pair, choose the approved fixture pair and enter the displayed supported objective. **Review scope** shows the objective, exact pins, and source and mapping approval status. **Create run** confirms the reviewed intake. The other role pages can pair before creation and resolve the same run after the operator confirms it. Each handoff uses the separate role's browser page.

Follow the browser readiness, native review, individual repository jobs, knowledge review and approval, and publication controls. The authorized reader can open the conditional trace from either endpoint and inspect the recorded run history. History reflects durable records and can omit steps for which a confirmed event is unavailable. It names the role and omits principal identities.

Refresh after an unreadable creation response. If the host persisted the intake, the browser opens that same run. If the reservation exists without a confirmed intake, the browser withholds further creation across reload and launcher restart. This fixture lane has one durable creation slot per workspace. A new fixture run requires fresh disposable state. Routine lifecycle actions after entry use the role pages.

## Fixture replay

From the exact engine checkout on Windows, use Python, Git, Node with global WebSocket support, and Edge.

```powershell
$env:PYTHONPATH = '.;tests/v5'
$env:GIT_CONFIG_COUNT = '0'
Remove-Item Env:KGE_NATIVE_PILOT_BROWSER -ErrorAction SilentlyContinue
python -B -m unittest -v test_cli.CliTests.test_native_workspace_starts_and_finishes_in_browser test_cli.CliTests.test_native_workspace_unconfirmed_creation_withholds_restart
$env:KGE_NATIVE_PILOT_BROWSER = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
python -B -m unittest -v test_cli.CliTests.test_native_workspace_starts_and_finishes_in_browser test_cli.CliTests.test_native_browser_workflow
```

The HTTP replay uses competing paired launchers and controlled interruption around the ordinary intake write. The Edge replay starts five real CLI launchers, enters intake before a guided session exists, and records the ordered browser stages and cited result under the same run. It traps provider and model source access. The reader process also traps query-time source reads. Real source, inference and external deployment are outside this fixture checkpoint.

## Developer qualification

The frozen engine is `fde703587e4c29ec10610b9cead789907355a9ec`, with production tree `a4620464d20234c082e036262a7b8fb03d75efad`.

- Both focused HTTP controls passed in 28.758 seconds from the isolated archive. They withheld wrong-role, wrong-catalog, wrong-objective, stale-mapping and dirty-source actions. A competing creation lost admission. The successful write recovered the same run even when its acknowledgment was lost. An interrupted write without a confirmed intake withheld further creation and showed no history after restart. The prior publication remained active.
- The new and existing Edge workflows passed in 78.524 seconds. The new flow started with zero guided sessions, paired five separate roles, and used one scope review, one creation and eight explicit lifecycle actions. The prior active revision remained in place until activation. The authorized reader returned both trace directions and three citations, retained the nine confirmed role-attributed history entries on reload, and withheld the finding when its evidence grant was removed.
- The [sanitized ordered browser record](../demo-output/native-workspace-dev-fde7035/ordered-browser-record.json) has SHA-256 `616c9f5924989273fdeaa59d29cbb1217f737546902579dbae4f8e4dee8f5864`. It includes twelve observed stages, run `session:569641a3ad83c0c7e5cc18eac70935b5d16fef34fec218568ca6d3d8f645c4df`, publication `pub:db2caca0937d1aaa69febbd9b6a86c07109c4c42187c04e8e064fd6dd845156e`, revision `rev:799120a51d34bd09e1dbb0d42f92421d1fca2fe857b6fcb637f7ec299d0a1982`, and the three authorized locators. Browser requests outside the five loopback origins were zero. The provider and reader source-read traps stayed clear.
- Four previously accepted GetaBreak and Petclinic demo HTML hashes matched their recorded values. The GitHub smoke workflow stayed disabled.
- Twelve additional compatibility tests passed in 88.209 seconds from the same archive. They covered the existing recorded and interleaved failure behaviors, fixture HTTP admission, unresolved-attempt restart, and publication and queue recovery. The focused intake, browser and compatibility passes total 16 checks. The disposable archive and browser processes were closed.

```powershell
Remove-Item Env:KGE_NATIVE_PILOT_BROWSER -ErrorAction SilentlyContinue
python -B -m unittest -v test_cli.CliTests.test_native_browser_confirms_only_its_recorded_failure test_cli.CliTests.test_native_browser_withholds_an_interleaved_failure test_pilot_browser.PilotBrowserTests.test_http_admission_revocation_and_expiry test_pilot_browser.PilotBrowserTests.test_unresolved_persisted_attempt_requires_cli_reconciliation_across_launchers test_publication
```

### Intake disclosure correction

The replacement engine is `37244b4d10eec685225602a72dc9837e42ffc334`, with production tree `aa460761070113c7b9c3b0c9e0dfa828fdd45f0e`. Both intake revision labels now use the same rendering and clearing path. Scope denial, expiry, unavailable scope and successful status without an authorized revision all clear and hide both labels.

Copy the unchanged `demo-output/native-workspace-qe-fde/independent-edge.py` into disposable scratch. The probe writes artifacts beside its script. With the Edge replay environment above, run `python -B $probePath` from an extracted archive of the replacement commit. The tracked browser control adds history-only revocation, unavailable source scope, typed intake expiry and restored authorized display. Each check runs before the first creation request.

- The unchanged QE probe passed on Developer replay in 47.594 seconds. Scope revocation hid both revision labels and the intake controls, with zero creation requests during denial. The separate history-only control cleared both labels while the authorized catalog stayed visible. Unavailable source scope and typed expiry also cleared both labels. Restoring the grants restored the authorized display.
- The same Edge replay completed one creation and eight lifecycle actions through five role sessions. Its history rows matched the durable record. It verified the cited reader result, clipboard and download with zero external requests.
- Both tracked intake HTTP tests passed in 29.412 seconds from the same archive, including competing creation and unresolved restart. The disposable archive was removed. The smoke workflow stayed disabled.

### Exact native profile compatibility

The launcher binds its single host-owned catalog entry to the one configured paired native enrollment. Keep the existing `syntheticDirectHttp` configuration for the synthetic lane. An exact-only host uses its existing `getabreakExactHttp` configuration with the same `browserNativeWorkspace` fields. A host with both enrollments, or with neither, cannot launch this workspace. The profile name and digest are checked again on each request. The exact lane revalidates checkout metadata at intake and uses the existing reviewed inventory for proof reads.

The disposable compatibility fixture substitutes a fabricated exact-inventory digest in the test process. It traps working-tree scans and blob reads outside that fabricated inventory. Run the following from the frozen engine checkout with the environment above.

```powershell
Remove-Item Env:KGE_NATIVE_PILOT_BROWSER -ErrorAction SilentlyContinue
python -B -m unittest -v test_cli.CliTests.test_exact_native_workspace_uses_reviewed_inventory test_cli.CliTests.test_native_workspace_starts_and_finishes_in_browser test_cli.CliTests.test_native_workspace_unconfirmed_creation_withholds_restart
$env:KGE_NATIVE_PILOT_BROWSER = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
python -B -m unittest -v test_cli.CliTests.test_exact_native_workspace_uses_reviewed_inventory
```

Developer qualification uses fabricated sources only. The actual scope and gate are recorded in the [Architect's handoff](local-pilot-operator-checkpoint.md#actual-browser-first-getabreak-run).

- Frozen engine `2d6f7645d3461c91d845e71579715c0182788f9c`, production tree `a4c1575ed1f1982ff1d649e1f51721de73cc7203`.
- Three HTTP controls passed in 47.644 seconds from that archive. The exact lane created one durable run with the reviewed bounds and reached readiness without a working-tree scan at intake. Missing, ambiguous, switched and changed enrollments were denied. The synthetic workflow and unresolved restart retained their behavior.
- The exact-profile Edge replay passed in 50.517 seconds from the same archive. Five roles completed one creation and eight lifecycle actions. The reader showed three decisive citations in both directions at fixture revision `rev:673f285a4e8c57ea9b3b708fb2e068e4f417976cbc46a3172e6acdb48acf2c83`. The replay allowed only reviewed fixture blobs, trapped provider calls and observed zero external page requests. Developer did not launch the actual run.
