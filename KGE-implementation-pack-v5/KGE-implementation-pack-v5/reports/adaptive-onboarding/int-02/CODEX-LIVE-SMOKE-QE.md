# INT-02 Codex-driven live smoke

**Incomplete at acquisition.** The projectless acquisition chat failed on its first turn because the configured default model was unsupported for the ChatGPT account. No response entered KGE. No source excerpts were relayed.

## Scope and execution

QE verified the Owner's approval in the Architect chat and used the existing subscription route under normal Codex permissions. The engine was `2d841337fac6409d691eb540a68bd6927f9a7463`, with normalized Python digest `c1f71532fa658f1a65f81294b5e831a9c5631cd4645c8b18a24557fab37edf82`. The clean synthetic source was commit `87de748bcc1ed1e2183c6f31fa783c85ffd4c38b`, tree `529c3d303ef0a80be9e45a4782c24b15f3529d92`. The allowlist was `catalog.proto` and `types.proto`. In a fresh local QA workspace, KGE used its guided supervised checkpoint with the two approved logical destinations and separately granted fixture actor roles. The adapter factory was absent. [Approved smoke handoff](../../../tasks/INT-02-codex-cli-provider.md#active-qe-handoff--codex-driven-live-smoke)

The first KGE packet named the approved paths and carried empty feedback and zero source excerpt bytes. It was the only initialization prompt for projectless **KGE INT-02 Acquisition**, paired with instructions to return only a declarative plan and make zero Codex tool calls. No checkout, prior conversation, connector, or independent answers were attached. The acquisition binding was recorded as `supervised:qe-protobuf:generation` → `01a22506-fe0a-7273-876c-2b33c42549b3` on the local host. The acquisition turn ran from 20:59:05 EST to 20:59:08 EST on 28 November 2026. KGE's first packet was set to expire at 21:13:50 EST.

## Stopping reason and evidence

The Codex turn returned the error “The 'gpt-5.5' model is not supported when using Codex with a ChatGPT account.” QE left model selection at the configured default. The chat transcript contained the host creation receipt and no role tool calls or assistant reply. This is an observed startup failure under normal permissions. It provides no role reasoning or hard-isolation result.

QE stopped at one attempted turn with zero retries. The separate verification chat was never created. KGE retained one waiting attempt with unknown usage, a 24,000-token unreconciled reservation, and zero source excerpt bytes. The reservation is an accounting hold. Actual usage is unknown. KGE received no role plan and staged no proposal. No facts were scored because normal verification, independent approval, publication and graph-only evaluation were never reached.

No persistent settings, production code, or GitHub workflow state changed. No API key, purchase, or additional service was used. [Sanitized machine-readable evidence](codex-live-smoke-qe-results.json)
