# INT-02 local App Server feasibility

**Developer disposition · Hold at evidence base `47e57bafaf9484681e4ae0fec336e764e75f9412` on engine `140f822552d744be9d51668ef1f821a0ebbd8d32`.** The built-in App Server has a local stdio transport and separates thread creation from `turn/start`. The documented interface and pinned schema expose useful thread settings and MCP inventory. They leave one essential pre-dispatch dependency open: a supported verification of the resolved Windows backend and filesystem policy and the complete model-visible tool set bound to the exact thread and next turn. No model dispatch or adapter implementation is ready for QE. [Approved handoff](../../../tasks/INT-02-codex-cli-provider.md#exact-standalone-launch-disposition-and-next-handoff) · [Official App Server protocol](https://learn.chatgpt.com/docs/app-server)

## Pinned protocol findings

Windows build 26200. Installed CLI `0.171.0-alpha.13.2`, SHA-256 `2a1ec3f1dd463fd30224be4c0c67d3fe83d3d863a3d7539ccad366952436d2aa`. The executable generated 483 JSON schema files, including 189 advertised client methods with experimental fields enabled, in a disposable directory with an empty Codex home. The inspection used no server startup, login, account read, thread, turn or source input.

- **Permissions and backend.** `ThreadStartResponse` reports `cwd`, `runtimeWorkspaceRoots`, `approvalPolicy`, `sandbox` and `activePermissionProfile`. The profile identity has `id` and `extends`. The pinned `readOnly` sandbox variant has `type` and `networkAccess` and omits the resolved read roots. `permissionProfile/list` gives identifiers and eligibility, while `config/read` and `configRequirements/read` give configuration and managed requirements. `windowsSandbox/readiness` has a single status with values `ready`, `notConfigured` and `updateRequired`. A `ready` result alone cannot identify the backend used by the inspected thread. The official protocol gives MXC readiness semantics without claiming the status is backend attestation. [Upstream implementation notes](https://github.com/openai/codex/blob/main/codex-rs/app-server/README.md#windows-sandbox-implementation-selection)
- **Tools.** `mcpServerStatus/list` accepts `threadId`, supports pagination and reports server tools. A successful empty inventory can support the MCP check when checked on the target thread with all pages and no discovery errors. It does not supply the model-facing built-in or hosted tool list. The pinned `ThreadStartResponse` includes `disabledPluginIds`. The pinned `ThreadSettingsUpdatedNotification` schema describes that field as a saved selection and explicitly says it does not yet filter plugin capabilities. Later upstream behavior is therefore insufficient evidence for this build. I found no supported pre-turn enumeration or attestation of all model-visible tools, including shell, deferred tools and hosted Apps. [Current upstream plugin and MCP notes](https://github.com/openai/codex/blob/main/codex-rs/app-server/README.md#thread-plugin-settings)
- **Settings can change.** The pinned schema exposes `thread/settings/update`, `turn/settings/update`, configuration writes and `config/mcpServer/reload`. `turn/start` itself accepts overrides including `permissions` or `sandboxPolicy`, `cwd`, `environments`, workspace roots, plugin selection, model and approval policy. A prospective KGE transport could own the only private stdio channel, issue no writes or reloads, and send a minimal allowlisted `turn/start` with the inspected thread ID, input and output schema only. Treat settings, requirements, auth, environment or inventory changes as invalidating the preflight. These client controls do not supply the missing runtime observation or show that no server-driven refresh can intervene. [Turn override contract](https://learn.chatgpt.com/docs/app-server#start-a-turn) · [Upstream MCP reload behavior](https://github.com/openai/codex/blob/main/codex-rs/app-server/README.md#mcp-configuration-reload)

## Fit with the existing adapter

- **Subscription and role boundary.** The official protocol and pinned schema support managed ChatGPT login and `account/read` with `refreshToken: false`, including ChatGPT account and plan metadata. A separately authorized operator could provision each role's isolated authentication state. KGE would check the approved ChatGPT account/workspace and provider in that role process without handling tokens or invoking external token mode. Availability, entitlement and required service destinations remain unverified on the installed account. Saved sign-in can trigger startup workspace routing and requirements discovery, so even pre-turn startup requires a separately verified outer process boundary and explicitly approved service egress. Keep the two roles in distinct process trees and isolated OS contexts with independent scratch and auth state. Private stdio does not constrain the App Server's filesystem access or its service traffic. [Official account read](https://learn.chatgpt.com/docs/app-server#1-check-auth-state) · [Upstream workspace routing](https://github.com/openai/codex/blob/main/codex-rs/app-server/README.md#selected-workspace-routing)
- **Structured output and actual usage.** `turn/start.outputSchema`, final `item/completed` and terminal `turn/completed` can carry a structured reply. KGE would correlate the one expected thread and turn, validate the exact final role-specific reply and reject any unexpected tool, approval request or warning. The old stdout JSONL parser is specific to exec lifecycle events. App Server would need a different strict JSONL/RPC decoder within the same adapter boundary. `thread/tokenUsage/updated` is keyed by thread and turn and exposes `last` and `total` with input, cached input, output and reasoning counts. A fresh ephemeral thread per attempt permits a candidate mapping of its validated final thread-total to the attempt. The last provider response by itself can undercount when multiple requests occurred. Terminal ordering, multiple updates, interrupted or failed usage and reconciliation parity need runtime evidence. Preserve unmeasured reservations and existing holds on unavailable or invalid totals. Usage measures provider reports and does not impose a hard spending cap. [Official events](https://learn.chatgpt.com/docs/app-server#turn-events) · [KGE fixture accounting](../../../../../kge_v5/fixture_qualification.py)
- **Limits and cleanup.** Admission, role independence, one shared reservation ledger and the earlier absolute launch/session deadline can remain in KGE. Apply the bound from process startup through the last check before writing `turn/start` and while reading RPC. The protocol has `turn/interrupt`. Interrupt acknowledgement alone is insufficient evidence that all descendants are gone or a remote request stopped. The existing Windows Job Object and process-group containment are reusable design seams. The one-shot `communicate` call is not an interactive transport. A candidate needs bounded line and stderr handling, a bounded shutdown and verification that local children exit, including when IPC fails before a turn ID is known. Successful process-tree cleanup and deadline behavior require App Server-specific controls. [Turn interruption](https://learn.chatgpt.com/docs/app-server#interrupt-a-turn) · [KGE process control](../../../../../kge_v5/model_codex.py)

The direct child-process design would use the installed CLI, private stdio and the existing KGE provider surface without a gateway, SDK dependency or orchestration harness. The investigation establishes protocol affordances. It does not qualify enforcement, auth, usage or cleanup on a running App Server. Both existing KGE source guards still apply. The existing offline provider and fixture suites passed 21 tests on this checkout. They did not exercise App Server.

## Reproduction

Use the Windows host and the exact engine and CLI pins above. This schema inspection uses an empty temporary `CODEX_HOME`, closed stdin and a Windows runtime environment allowlist. It removes the temporary files on exit.

```powershell
$int02Cli = (Get-Command codex -CommandType Application).Source
& $int02Cli --version
Get-FileHash -LiteralPath $int02Cli -Algorithm SHA256
$int02Inspect = @'
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

with TemporaryDirectory(prefix="kge-app-schema-") as tmp:
    root = Path(tmp)
    home = root / "home"
    home.mkdir()
    allowed = {"SYSTEMROOT", "WINDIR", "PATH", "PATHEXT", "COMSPEC"}
    env = {key: value for key, value in os.environ.items() if key.upper() in allowed}
    env.update(CODEX_HOME=str(home), USERPROFILE=str(home), TEMP=tmp, TMP=tmp)
    schema = root / "schema"
    subprocess.run([sys.argv[1], "app-server", "generate-json-schema",
                    "--experimental", "--out", str(schema)], cwd=root, env=env,
                   stdin=subprocess.DEVNULL, capture_output=True, timeout=15, check=True)
    files = list(schema.rglob("*.json"))
    print("Schema files", len(files))
    names = {"ThreadStartResponse", "WindowsSandboxReadinessResponse",
             "PermissionProfileListResponse", "ListMcpServerStatusParams", "ListMcpServerStatusResponse",
             "ThreadSettingsUpdatedNotification", "ThreadSettingsUpdateParams", "TurnStartParams",
             "LoginAccountParams", "GetAccountParams", "GetAccountResponse", "TurnCompletedNotification",
             "ThreadTokenUsageUpdatedNotification"}
    for path in sorted(files):
        if path.stem not in names | {"ClientRequest"}:
            continue
        value = json.loads(path.read_text(encoding="utf-8"))
        if path.stem == "ClientRequest":
            methods = sorted(method for variant in value["oneOf"]
                             for method in variant["properties"]["method"]["enum"])
            print("Client methods", len(methods), ", ".join(methods))
            continue
        print(path.name, ", ".join(value.get("properties", {})))
        for key in ("ActivePermissionProfile", "SandboxPolicy", "PermissionProfileSummary",
                    "WindowsSandboxReadiness", "ThreadSettings", "ThreadTokenUsage", "TokenUsageBreakdown"):
            if key in value.get("definitions", {}):
                print(key, json.dumps(value["definitions"][key], ensure_ascii=True))
'@
$int02Inspect | python -B - $int02Cli
$env:GIT_CONFIG_COUNT = '0'
$env:PYTHONPATH = 'tests/v5'
python -B -m unittest test_model_codex test_fixture_qualification -q
```

Inspect `ClientRequest.json` for client method names. Compare `ThreadStartResponse.json` definitions `ActivePermissionProfile` and `SandboxPolicy` with `WindowsSandboxReadinessResponse.json` and `PermissionProfileListResponse.json`. Compare `ListMcpServerStatusParams.json` and `ListMcpServerStatusResponse.json` with `ThreadSettingsUpdatedNotification.json`, `TurnStartParams.json` and `ThreadSettingsUpdateParams.json`. Confirm managed auth through `LoginAccountParams.json`, `GetAccountParams.json` and `GetAccountResponse.json`. Confirm structured output, terminal status and usage in `TurnStartParams.json`, `TurnCompletedNotification.json` and `ThreadTokenUsageUpdatedNotification.json`. There is no need to start the server to replay these observations.

## Decision before a controlled demonstration

Ask for a supported thread-bound readback or an Architect-approved enforcement mechanism that covers the exact next-turn backend, resolved filesystem, command network policy and full tool registry. A future authorized no-turn test could start with an empty role home and an independently proven egress deny, perform the private stdio handshake, inspect the ephemeral thread and attempt only synthetic role and boundary controls. It would close without sending `turn/start`. An isolated command positive control would support that particular command path and cannot prove the exact thread's tool registry. Signed-in workspace startup, actual usage and the source-free diagnostic are later gates.

If the required readback or equivalent enforcement is unavailable, return the supervised exchange for separate scoping. The smallest KGE change is a durable waiting state in the existing adaptive checkpoint that binds a one-time response to the approved request, role, destination, source pin, attempt and expiry. Resume must reject duplicate, wrong-role, expired, changed-pin and revoked-grant responses before ordinary evidence validation, independent verification and publication. The Owner must decide how a supervised run may handle unavailable trusted usage. This path would demonstrate governed reasoning with manual transport while automatic App Server isolation and usage qualification remain open. [Supervised fallback](../../../tasks/INT-02-codex-cli-provider.md#ordered-release-gates-for-this-qualification)
