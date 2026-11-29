# INT-02 exact-invocation isolation proposal

**Ready for offline QE review. Live verification remains on hold.** Engine baseline `44c844b5eccf74289cd2f4e2e95ee0684da199af`. CLI `0.171.0-alpha.13.2`, SHA-256 `2a1ec3f1dd463fd30224be4c0c67d3fe83d3d863a3d7539ccad366952436d2aa`. The accepted Windows baseline is 11 25H2 build 26200.9974. This proposal requires a separately approved launcher candidate. The engine at the baseline still hardcodes the legacy selector. [Task](../../../tasks/INT-02-codex-cli-provider.md#next-handoff--exact-invocation-proposal) · [Standalone evidence](OFFLINE-ISOLATION.md) · [Independent replay](QE.md#offline-isolation-replay-on-44c844b5)

## Prospective launch

The pinned adapter runs `login status`, then `exec --sandbox read-only` in fresh scratch. The latter flag selects the legacy command permission path on ordinary configuration stacks. Replace that flag in the proposed candidate with an invocation-scoped named profile and select MXC explicitly. A managed profile allowlist can supersede ordinary precedence, so inspect effective requirements. Reject any selection other than the intended profile, read roots, network policy and MXC backend. Do not rely on `prefer_mxc`, which can fall back to a legacy backend. [Pinned launcher](../../../../../kge_v5/model_codex.py) · [Profile precedence](https://learn.chatgpt.com/docs/permissions#define-and-select-a-profile) · [MXC selection](https://learn.chatgpt.com/docs/windows/windows-sandbox#mxc-compatibility)

Construct this argument list separately for each role. Assign `$int02Scratch` the canonical Windows path of that role's fresh directory with forward slashes. Encode that path as a TOML basic string when constructing the filesystem table. The path and profile are trusted launcher inputs. The live form below is a proposal only.

```powershell
$int02Scratch = 'C:/INT02-SYNTHETIC/generation' # replace with the fresh role root
$int02ScratchKey = ConvertTo-Json -InputObject $int02Scratch -Compress
$int02Fs = 'permissions.kge-int02.filesystem={":root"="deny",":minimal"="read",' + $int02ScratchKey + '="read"}'
$int02Args = @(
  'exec', '--strict-config', '--ignore-user-config', '--ephemeral', '--skip-git-repo-check', '-C', $int02Scratch,
  '-m', 'gpt-6.2-sol',
  '-c', 'windows.sandbox="mxc"', '-c', 'default_permissions="kge-int02"',
  '-c', $int02Fs, '-c', 'permissions.kge-int02.network.enabled=false',
  '-c', 'forced_login_method="chatgpt"', '-c', 'approval_policy="never"', '-c', 'web_search="disabled"',
  '-c', 'mcp_servers={}',
  '--disable', 'shell_tool', '--disable', 'unified_exec', '--disable', 'plugins', '--disable', 'apps',
  '--disable', 'hooks', '--disable', 'browser_use', '--disable', 'computer_use',
  '--disable', 'multi_agent', '--disable', 'multi_agent_v2', '--disable', 'skill_search',
  '--json', '--output-schema', "$int02Scratch/schema.json", '-o', "$int02Scratch/response.json", '-'
)
# Offline inspection only. End in --help and send no stdin.
$int02Cli = (Get-Command codex -CommandType Application).Source
$int02HelpArgs = $int02Args[0..($int02Args.Count - 2)] + '--help'
& $int02Cli @int02HelpArgs
```

The future launcher passes the role scratch as process working directory for both `login status` and `exec`. Only the latter receives the fixed KGE diagnostic on stdin. The selector and permissions travel through `-c` arguments. There is no saved permission profile, legacy `sandbox_mode` override, trust change or additional writable command directory. Keep the existing provider environment allowlist, ChatGPT authentication check, closed schema, final-response comparison, strict JSONL lifecycle, usage validation and deadline cleanup. The empty MCP table requests an empty list. Verify the effective registry, including managed services, before treating that request as enforced.

## What the profile covers

- **Commands and descendants.** Allow reads of the platform runtime paths needed by MXC and the exact role scratch. Target no writes in the command profile, no other-role or outside reads, no command network. Keep approvals at `never`. The independently replayed canaries qualify only the standalone child.
- **CLI and service traffic.** Use an approved outer host boundary for the Codex client, including login, inference and any subprocesses outside the command sandbox. For the proposed test, use a disposable Windows deployment with each role confined by a separate OS identity or VM boundary. Give the CLI only its role directory, trusted runtime and isolated sign-in state. The CLI can write its output file in its own role directory. The host parent may prepare and validate the fixture files. The CLI identity must have no checkout, KGE source or other-role state mounted or readable. Restrict direct and proxied client traffic outside MXC to the specifically approved authentication, model and required service destinations. Permit no MCP servers or unrelated service paths. Role identity, credential storage and destinations must be checked on the outer deployment separately. [Command and service network scope](https://learn.chatgpt.com/docs/agent-approvals-security#traffic-outside-the-command-network-proxy)

## Offline evidence and launch gate

The pinned adapter argument capture and standalone controls were already independently replayed. For this proposal I checked the installed binary version and hash, passed the prospective options to `codex exec --help` (exit 0) and parsed the selector and permission table with Python's TOML parser. Help confirms the CLI argument form. The TOML parser confirms the configuration shape. Neither exposes the exact exec's resolved profile, backend or tools. The installed app-server help advertises startup configuration validation, but it is a separate entry point and was not opened. No supported pre-dispatch readback for this exact exec has been established.

Before inference, require a supported, redacted readback or attestation correlated to the same launch configuration, binary and role. It must positively identify MXC, the selected `kge-int02` profile, resolved scratch-only user-data read roots, no command writes, command network disabled, and the effective tool and MCP inventory. Include base and managed requirement disposition. Bind it to the exact diagnostic launch, for example by verifying the approved launch descriptor and effective state at the same startup boundary before allowing network dispatch. Rejected MXC, a missing or substituted profile, an unexpected permission or tool, a stale attestation or unavailable readback blocks the attempt before model dispatch. No alternative sandbox counts as a pass. If the build cannot provide this evidence before dispatch, obtain a supported observation method or keep the proposed live test on hold. A standalone rerun, exit code or absence of tool events cannot establish exact selection by itself.

## Proposed bounded verification after approval

1. **Preflight with network closed.** Pin a separately reviewed KGE launcher commit and confirm the CLI binary hash. Compare the proposed argv, role directories and client isolation and egress policy as actually applied. Verify each role can read its own synthetic canary and cannot read the other role's, checkout, engine and sibling stand-ins under the outer client identity. Exercise the existing command policy with equivalent canaries in the same deployment if the backend, effective profile or host has changed. Require no writes in the command sandbox, no command path to the local listener and a successful listener control. Keep shell and the other tools disabled for diagnostic exec. Verify wrong-role input, synthetic source-bearing input, and missing or incorrect selection evidence stop before model dispatch. Exercise timeout and process-tree cleanup with offline children.
2. **One authorized source-free diagnostic.** Run the normal KGE diagnostic entry point on that candidate with a narrowly scoped `diagnose_model` grant. At most one generation exec and one verification exec, in that order, with no retries. Each role receives only its existing static KGE diagnostic. Require separate scratch and role state, stable identity and destination, a matching `DEFER` using the role's own field (`candidates` or `witnesses`), one terminal usage record and no tool calls, warnings, unexpected egress or persistent session artifacts. Collect sanitized effective-profile evidence and a process-scoped allow/deny trace that distinguishes launcher, CLI service and command traffic. Stop on the first failed role. A valid reply alone does not qualify isolation.
3. **Accounting and shutdown.** Propose up to 25 seconds per role for login and exec together, with a 60-second enclosing watchdog including cleanup. Set `diagnosticTokenLimit=24000` for each role. The existing adapter rejects a reported total at or above the limit after response. The two accepted totals must therefore sum to less than 48,000 tokens. This is a reporting threshold, and it does not cap tokens already consumed or internal backend requests. Record measured input, cached input if available, output and elapsed time per role. If the owner requires a hard spending limit, verify an enforceable account-side limit before starting. No source-bearing acceptance follows from this source-free test.

## Owner decision required

After independent QE review, the owner must explicitly approve the temporary deployment and launcher implementation as a separate change, then approve exactly one synthetic live diagnostic on the reviewed commit, this CLI binary and the verified host boundary. The run approval must name the authorized ChatGPT subscription/account, model and separate role destinations, enumerate the allowed top-level service endpoints, and accept the two-dispatch, no-retry limit, deadline, token thresholds and residual usage uncertainty above. If any account, deployment, destination, observation or hard-budget requirement is unresolved, the decision remains on hold. There is no approval request here for repository source, greater budget, new API spending or workflow dispatch.
