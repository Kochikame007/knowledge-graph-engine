# INT-02 exact launcher pre-dispatch blocker

**Developer disposition · Hold at `140f822552d744be9d51668ef1f821a0ebbd8d32`.** The installed CLI exposes no verified pre-dispatch readback bound to the exact proposed `codex exec` or its separate `login status` invocation. The missing control is a supported way to attest the effective state of the same launch while dispatch is still blocked. This is the first dependency in the authorized handoff. The launcher candidate and the source-free live run remain on hold. [Approved handoff](../../../tasks/INT-02-codex-cli-provider.md#active-developer-handoff--exact-invocation-launcher)

## Installed build and offline observations

- Windows build 26200. Codex CLI `0.171.0-alpha.13.2`, SHA-256 `2a1ec3f1dd463fd30224be4c0c67d3fe83d3d863a3d7539ccad366952436d2aa`. This is the CLI reviewed in the earlier proposal. [Proposal](EXACT-INVOCATION-PROPOSAL.md)
- Both `exec --print-startup-config --help` and `login status --print-startup-config --help` returned 2 and rejected the argument. No prompt or credentials were supplied. The installed help advertises `--print-startup-config` on the separate `app-server` entry point, where its stated purpose is to print startup requirements.
- The installed executable generated 483 experimental app-server JSON schema files under a disposable local directory with a fresh empty Codex home. The generated protocol describes `config/read` and `configRequirements/read`, `windowsSandbox/readiness`, `permissionProfile/list` and `mcpServerStatus/list`. Their response fields describe configuration and requirements, readiness status, and inventories. `ThreadStartResponse` includes `activePermissionProfile`, `sandbox`, `runtimeWorkspaceRoots` and `disabledPluginIds`, while the generated protocol defines `turn/start` separately. Those inputs and responses belong to the app-server protocol. They do not establish which backend and tools actually apply to this KGE-spawned standalone exec, or constrain the separate login process. Schema generation did not start a server or open a thread or turn.
- The current KGE provider launches `login status` as a separate process and checks its exit and ChatGPT authentication text. It then launches exec with the legacy `--sandbox read-only` selector. For the proposed launcher, authentication status and both processes' access must be verified separately. The standalone MXC canaries qualify the standalone sandbox command under its own profile. The pending exact exec and the top-level client's login and service traffic need separate evidence. [Existing provider](../../../../../kge_v5/model_codex.py) · [Standalone canaries](OFFLINE-ISOLATION.md)
- Ten offline tests passed for the existing provider and fixture deadline behavior, including the wrong-role check, strict JSONL, usage validation and timeout cleanup. The existing independent admission canary reproduced both `MODEL_SOURCE_ISOLATION_UNVERIFIED` guards with zero transport calls. These exercise the existing KGE path. Effective launch, reciprocal role isolation, and exact-process filesystem, tools and network controls remain unqualified. No production or test code, live authentication, model invocation, source transfer or workflow dispatch was part of this review.

## Reproduction

From the repository root at the pinned engine commit, use Python 3.14 on Windows. The following commands only inspect the CLI or generate a local schema. Run the schema generation with stdin closed, a fresh temporary current directory and `CODEX_HOME`, and an environment limited to Windows runtime variables. Remove that directory afterward. The Developer check used Python `TemporaryDirectory` and `subprocess.run(..., stdin=subprocess.DEVNULL, timeout=15)`. Use the resulting `ClientRequest.json` and the v2 response schema files to repeat the field checks.

```powershell
$int02Cli = (Get-Command codex -CommandType Application).Source
Get-FileHash -LiteralPath $int02Cli -Algorithm SHA256
& $int02Cli --version
& $int02Cli exec --print-startup-config --help
& $int02Cli login status --print-startup-config --help
& $int02Cli app-server --help
# Use the isolated, disposable directory described above for this command.
& $int02Cli app-server generate-json-schema --experimental --out $int02SchemaDir
$env:GIT_CONFIG_COUNT = '0'
$env:PYTHONPATH = '.;tests/v5'
python -B -m unittest test_model_codex test_fixture_qualification.FixtureDispatchDeadlineTests -q
```

For the second source guard, run only `admission()` from the existing QE scratch probe `demo-output/ifq/independent_probe.py` against the pinned implementation. Load the definitions above its final `print(json.dumps(...))` or use a scratch copy that calls only `admission()`. The historical final block also calls the parent commit's late-dispatch probe. Expect both guards to return `MODEL_SOURCE_ISOLATION_UNVERIFIED` and `realDispatches` to be zero. [QE baseline evidence](QE.md)

## Smallest routes forward

For standalone exec, obtain a supported observation and dispatch gate for the same invocation. It must bind the CLI hash, argv and role to the resolved MXC backend and named profile, actual filesystem roots and write rules, command network policy, effective tools and MCP, and base and managed requirements. Keep client egress closed until that evidence passes, and independently verify the outer boundary for both login status and exec with role-specific state and approved endpoints. A standalone dry run on another path leaves open what the actual launch will use. The generated app-server contract is a possible lead if the Architect separately reviews a different transport and can prove the same controls before `turn/start`. A protocol schema alone establishes neither runtime enforcement nor service isolation.

If a supported observation and gate is unavailable under the current constraints, seek a separate decision on the supervised exchange already described in the task. The smallest KGE dependency is a durable waiting state in the existing adaptive checkpoint, since the current invocation is synchronous. Bind the one-time response to the authorized request, role, source pin and attempt. On resume check expiry, duplicates, changed source pin and revoked authorization before ordinary plan, evidence and usage validation. Preserve independent verification, reconciliation and governed publication. Obtain a decision on handling unavailable trusted usage before enabling a supervised exchange. The scope of any live run remains a separate owner decision after independent verification. [Supervised fallback and release gates](../../../tasks/INT-02-codex-cli-provider.md#ordered-release-gates-for-this-qualification)
