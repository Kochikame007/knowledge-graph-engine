# Iteration 2 shared task Ollama adapter Developer handoff

The integrated candidate extends frozen offline host `f073ffbbd519110556f9d6c5e78d6dfd5649cf15`. It keeps scripted JSONL and exact offline replay and adds explicit enrollment for only the three cases in the reviewed local test envelope. The ordinary host still validates all tool actions and terminal proposals. An operator must separately confirm an exact inspection plan before any overlay write. See the [offline host evidence](iteration-2-shared-agent-tasks-developer.md).

## Approved inputs and provider wire

- The adapter accepts the exact 4,835-byte admission record with SHA-256 `53542499b3b981547f0c73817dc0b85efef25e2f30f7af6f0fceee9d8763bc74`. It binds the selected case to its fixed objective, exact accepted public graph revision and bytes, and exact synthetic Markdown file name, length and digest. Live mode rejects an objective override or replay flags. The fixture and files are local. The model receives just the selected reviewed objective.
- The final `POST /api/generate` uses the pinned Llama 3.2 raw wrapper, nonstreaming, truncation and shifting disabled, temperature 0, seed 41, 8,192 context, 384 output tokens and GPU setting 999. The JSON Schema requires one current request token and one action with its typed argument shape. The host binds the token to the exact pending request before translating to the ordinary typed host step. Read results use a field allowlist for synthetic headings, inspected paragraph and extent, public node labels and kinds, opaque handles and typed completeness. The projection excludes host binding JSON, canonical graph and citation IDs, private paths, candidate answers and echoed query text. Less-than and greater-than characters within data are escaped before the raw wrapper renders.
- The unchanged host permits five turns including the terminal step and at most four reads. Per call, the adapter admits at most 10,000 serialized wire bytes, a conservative 6,000 input-token bound from raw ASCII bytes plus two, 384 provider output tokens, a 16,384-byte provider response and a 2,048-byte translated host reply. A single 120-second monotonic deadline covers all turns, checks and transport. The transport checks launch identity, grant, resource floor and deadline at write authorization. Measured counters remain recorded when the response is rejected or expires in flight, when those counters are available.
- The first provider attempt exclusively reserves its case under `agent-task-live-claims` next to the admission record. All three cases use the same private admission root. The reservation is retained after a transport error or process interruption, including if delivery is unknown. The adapter captures each exact serialized request and bounded raw provider response separately from the translated host reply and host decision. Transport failure ends the host session as `unavailable`, with the specific reason in `provider-audit.json` and the case journal when created. An offline replay consumes the pinned translated capture without contacting Ollama.

## QE same-launch gate

The exact pinned Ollama executable is `38f6f442525d79d538e2902a2c879de299ca055c7d586d59eb5f8c26473de73e`, with runner `llama-server.exe` SHA-256 `3b4a96a42fcc48fa9f08bd3607660b509dc4b979ff5f644200a28289cdc7b385`. The registry manifest digest is `a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72`, and the installed wrapper digest is `a52a4a87c5affc63e344f4974f75bcc5b478b40e641df57d0f40941dfc406c94`. The adapter checks the installed wrapper against the exact staged registry manifest and hashes the staged config and layers. The runner must belong to the nominated daemon, listen on its own literal IPv4 loopback port, and use the exact staged model blob, context 8,192, single-slot and offline launch flags. The daemon must be serving on its own literal IPv4 loopback port. Before each wire write the adapter compares listener ownership, process creation times and pinned file metadata and checks live free RAM. The provider checks daemon version `0.40.21`, cloud-disabled status, the exact tag, a sole loaded local model with context 8,192 and at least 80% VRAM residency.

QE owns launch and cleanup. Measure the prelaunch free RAM and VRAM in the disposable test context before starting it. The minimums are 1,600 and 4,500 MiB, with at least 600 MiB free RAM at write time. Use the same test-owned daemon, dedicated model store and preloaded runner for the preflight and admitted invocation. Verify any source-free model loading and structured wrapper compatibility before the measured session under the existing scope. The CLI does not start, preload or stop Ollama. If the pinned model cannot be staged and loaded without an extra unapproved inference turn, or if the approved model, schema, time or resource conditions fail, record the preflight stop. Use one protected admission root for all cases and retain its reservations. Launch custody, the prelaunch measurements and eventual cleanup are independent QE evidence. The adapter does not establish host-wide outbound enforcement.

The private launch JSON has the exact following fields. Replace the sample PIDs, ports, paths and threshold examples with the observed values for this test-owned launch. Pin the actual file digest by passing it to the CLI.

```json
{
  "schemaVersion": "kge-agent-task-ollama-launch/1",
  "admissionSha256": "53542499b3b981547f0c73817dc0b85efef25e2f30f7af6f0fceee9d8763bc74",
  "port": 12345,
  "daemonPid": 12346,
  "runnerPort": 12347,
  "runnerPid": 12348,
  "modelStore": "C:/absolute/private/staged-models",
  "installedWrapper": "C:/absolute/installed/manifest/latest",
  "beforeLaunch": {"ramFreeMiB": 1600, "vramFreeMiB": 4500}
}
```

Ordinary CLI, for independent use only after preflight. `$admission`, `$launch`, `$document` and `$output` refer to the exact reviewed admission file in the single protected run root, the recorded launch JSON, the frozen synthetic fixture, and a fresh output directory, respectively. `$case` is one authorized identifier.

```powershell
$base='demo-output/iteration2-automatic-intake-qe/java'
$revision='rev:53acc892fbaee096174d845fa7915eb970b83f38a2bb616dde79318d8c61c393'
$launchSha=(Get-FileHash -LiteralPath $launch -Algorithm SHA256).Hash.ToLowerInvariant()
python3.14 -B -m kge_v5 repo-graph agent-task --task markdown-attachment/1 --base $base --revision $revision --document $document --output $output --ollama-admission $admission --ollama-case $case --ollama-launch $launch --ollama-launch-sha256 $launchSha
```

For offline exact replay, invoke `agent-task` with the same base, revision and document, passing the objective recorded in `capture.json` as `--objective`, the pinned original output as `--replay`, the exact result `captureId` as `--capture-id` and a fresh `--output`. Omit all `--ollama-*` options. The replay's regenerated requests, translated replies, host decisions and offered inspection plan must match. Inspect the separate provider journal to correlate wire and raw provider response bytes with that replay.

## Developer validation

```powershell
$env:PYTHONPATH='.;tests/v5;demo-output/clock-tree-sitter-trial/deps'
$env:GIT_CONFIG_COUNT='0'
python3.14 -B -m unittest test_local_agent_task_ollama test_local_agent_task test_local_attachment test_local_intake test_local_plan_advice test_local_java_graph test_local_go_graph test_local_go_coverage test_local_go_declarations test_reconcile test_ontology test_context test_source test_local_go_reader test_local_topology_reader test_ollama_role_budget
python3.14 -B demo-output/iteration2-shared-agent-task-adapter-dev/measure-wire.py
python3.14 -B demo-output/iteration2-shared-agent-task-adapter-dev/process-witness.py
```

All 112 focused regressions passed. The controlled transport exercised the ordinary CLI through four reads and a validated terminal proposal, exact replay and no second attempt for the same case. The negative controls covered changed admission or source, replaced objective, changed launch at the write boundary, wrong listener or runner, stale process and file state, wrong context, cloud posture, oversized wire, unbound or widened step and in-flight timeout with measured usage. Earlier offline task and provider paths were included in the selected regression set.

The [offline wire measurements](../demo-output/iteration2-shared-agent-task-adapter-dev/wire-measurements.json) are for the retained Developer fixture with a neutral Developer objective. All five wires were in bounds. The maximum was 5,873 bytes and a 2,605-token upper bound. The [source-free Windows process check](../demo-output/iteration2-shared-agent-task-adapter-dev/process-witness.json) found both test-owned listener identities, rejected swapped owners, observed two fast checks in about 5 ms, and verified the test processes exited. It opened zero provider connections. Developer used no QE oracle or scored response and made no Ollama requests. The installed parser and controlled offline host are separate from actual same-launch acceptance and live model usefulness, both pending independent QE.
