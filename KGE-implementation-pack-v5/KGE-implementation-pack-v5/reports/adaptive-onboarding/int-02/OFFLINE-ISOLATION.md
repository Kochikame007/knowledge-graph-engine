# INT-02 offline isolation qualification

**Disposition. The strict MXC profile passed standalone command canaries. Source-bearing qualification remains blocked for the pinned adapter.** Tested against KGE `44c844b5eccf74289cd2f4e2e95ee0684da199af` on Windows 11 25H2 build 26200.9974, Python 3.14.3, and Codex CLI `0.171.0-alpha.13.2`. The installed binary SHA-256 was `2a1ec3f1dd463fd30224be4c0c67d3fe83d3d863a3d7539ccad366952436d2aa`. Both standalone controls explicitly selected MXC. [Machine-readable evidence](offline-isolation-results.json)

## Standalone controls

- **Strict candidate `kge-int02`.** The native command launched and read the positive scratch canary. Four outside reads were denied: sibling, checkout stand-in, engine stand-in and verification-role scratch stand-in. Writes to generation scratch and the other role both returned access denied, and neither marker appeared. These were direct `cmd.exe` controls with one temporary filesystem tree. No existing source, engine files or role state were presented to the sandboxed commands.
- **Built-in `:read-only` comparison.** On this host and MXC build, the standalone preset read the inside canary and all four outside canaries. It denied both writes. This differs from the historical T04 sibling result, which used a separate setup. Read access must be checked on the chosen backend and invocation. [Historical T04](qualification.json)
- **Network.** The host reached an ephemeral HTTP listener bound to `127.0.0.1` before each profile run. Standalone `curl.exe` failed to connect (exit 7) in both profiles, and the listener counted zero child requests. The strict profile requested `network.enabled=false`. This proves the observed loopback result for this command and listener. No external address was probed.

## Adapter boundary

Intercepting `_run` on the pinned engine captured the generated `login status` and `exec` arguments with a shared diagnostic scratch directory. It started neither process. A synthetic source-bearing payload returned `MODEL_SOURCE_ISOLATION_UNVERIFIED` before either dispatch. The pinned exec arguments request `--sandbox read-only`, ignore user config, disable web search, and request disabling shell, unified exec, plugins, apps, hooks, browser, computer use, multi-agent features and skill search. The capture verifies the argument list. Effective runtime tool registration, managed configuration and service connections were outside the mock.

The pinned adapter makes no explicit MXC selection and does not select the strict candidate. The CLI documents that `--sandbox` selects legacy handling instead of ordinary named-profile defaults, with a managed profile allowlist exception. Standalone MXC constrains the launched command and its children. The KGE-launched CLI owns login, model and response-file operations outside that standalone child test. The exact adapter invocation still needs evidence of its effective profile, filesystem, network, tool and reciprocal cross-role isolation. Applying and qualifying an effective deployment boundary, egress and resource budget requires separate approval and an exact-invocation source-free test. [Permissions precedence](https://learn.chatgpt.com/docs/permissions) · [Windows MXC](https://learn.chatgpt.com/docs/windows/windows-sandbox) · [Command and service network scope](https://learn.chatgpt.com/docs/agent-approvals-security#traffic-outside-the-command-network-proxy)

## Independent replay

Run in a regular Windows host terminal with the installed CLI, Python 3.12 or later, and Git access to the local pin. The script uses only invocation-scoped options, creates temporary synthetic canaries and binds an ephemeral loopback listener. The outer Codex task sandbox denied its own loopback positive control (WinError 10013). Use authorized host execution for the launcher if that also occurs during QE, keeping the target standalone sandbox active.

```powershell
$int02Cli = (Get-Command codex -CommandType Application).Source
python -B 'KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/int-02/offline_isolation_probe.py' --codex $int02Cli
```

The strict command prefix is `codex -c windows.sandbox=mxc -c 'permissions.kge-int02.filesystem={":root"="deny",":minimal"="read","<SCRATCH>"="read"}' -c permissions.kge-int02.network.enabled=false sandbox --include-managed-config -P kge-int02 -C <SCRATCH> --`. The script constructs the arguments with concrete local paths, emits per-command outcomes, and captures the actual pinned adapter arguments offline. Compare the scratch positive read, all four outside reads, both write denials, the host and child loopback controls, and the strict-profile selection gap. Report disposition to the Architect. Prior parser qualification was not rerun. No inference, source transfer, production or persistent configuration edits, or workflow runs were part of this handoff.
