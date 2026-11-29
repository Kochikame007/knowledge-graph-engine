# INT-02 supervised live fixture preflight

**Incomplete at preflight. Zero live exchanges started.** QE verified the Owner's approval in the Architect chat for one supervised run and verified the engine pin and the clean two-file fixture. The available Codex chat route could not establish the required source-tool boundary and bind both destinations before first issuance.

## Pinned scope

- Engine `2d841337fac6409d691eb540a68bd6927f9a7463`. Synthetic source `enterprise:v1r-fixture` / `repo:v1r-source`, commit `87de748bcc1ed1e2183c6f31fa783c85ffd4c38b`, tree `529c3d303ef0a80be9e45a4782c24b15f3529d92`. The checkout was clean and the only tracked files were `catalog.proto` and `types.proto`.
- Approved roles **KGE INT-02 Acquisition** and **KGE INT-02 Verification**, with labels `supervised:qe-protobuf:generation` and `supervised:qe-protobuf:verification`. Actual destination IDs were never bound. The 30-minute window and the packet deadlines never started. [Owner-approved run envelope](../../../tasks/INT-02-codex-cli-provider.md#proposed-supervised-live-run-for-owner-approval)

## Blocking chat preconditions

The desktop chat creation tool supports a projectless target and requires an initial prompt on creation. It returns the usable chat ID after creation. The interface exposes no per-chat source-tool allowlist or disable switch and no effective tool inventory readback before dispatch. Sending the first KGE packet as the creation prompt would precede the required destination binding. Bootstrapping with a source-free prompt could obtain IDs but would leave the required tool boundary unverified.

A fresh projectless chat removes attached project context. The documented permission controls separately govern what local commands may access. Neither the projectless target nor an instruction in a prompt establishes that the destination has no source tools. The documented Desktop custom mode uses local configuration, and this preflight established no supported configuration with effective readback for both exact chats. [Projects and chats](https://learn.chatgpt.com/docs/projects) · [Permissions](https://learn.chatgpt.com/docs/permission-modes)

## Outcome

No role chats, KGE plan, pending packets, or reservations were created. No source was relayed and no model was called for the fixture. There is no live verification, publication, graph-only acceptance result, or metered usage. The previous scripted correction results remain the offline evidence. No production files, persistent settings or workflow state were changed. [Offline QE evidence](QE.md#supervised-exchange-correction-on-2d84133)
