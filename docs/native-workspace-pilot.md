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
