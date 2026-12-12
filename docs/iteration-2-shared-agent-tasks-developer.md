# Iteration 2 shared agent task Developer handoff

Baseline `0ab0c7ff49fa91268cf2a143af7ec2cf09c821ff`. The candidate implements the standalone `markdown-attachment/1` task via the versioned JSONL host and exact replay. The existing confirmation command writes a new local overlay after an operator reviews the generated inspection plan and passes its exact ID. The attachment remains user-supplied. The viewer records that it began as an agent proposal.

## Contract and controls

- `kge-agent-task-request/1` holds the task, session, turn, graph revision and digest, Markdown digest and identity, optional bounded objective, offered actions and prior tool results. Each `kge-agent-task-step/1` echoes the task, session, request ID and binding and supplies one typed action and arguments. `kge-agent-task-result/1` records the terminal disposition. Advisory results always have `applied: false`.
- `find_passages` lists bounded candidate headings. `inspect_passage` exposes the exact selected paragraph and extent. `find_nodes` distinguishes a unique match, ambiguity, no match and an incomplete result across the standalone Java kinds, including `APIEndpoint`. `inspect_node` returns typed node labels and evidence handles. Host validation keeps the canonical IDs behind handles and maps them to the ordinary plan and citations. The proposal requires a conclusively offered and inspected passage and Maven module, complete support handles for both, and `RELATED_TO`. Clarification and abstention carry typed decisions.
- The host caps each session at five turns and four reads, with 7,600 bytes per canonical request, 2,048 bytes per reply line, and 1,600 bytes per canonical tool result. Discovery examines at most 2,048 lines and retains 64 eligible passages of up to 512 UTF-8 bytes each. Each lookup returns at most six records. There is no provider timeout on supervised stdio. EOF, invalid binding, unoffered actions, widened arguments and budget stops terminate the session.
- `kge-agent-task-capture/1` records hashes of each exact outbound request, received reply bytes and host decision. An overlong reply retains only the bounded prefix and is marked incomplete. Replay revalidates current inputs and compares regenerated requests, decisions, result and inspection plan before emitting to a fresh directory. The proposal ID binds the ordinary inspection plan and the originating task/session. Confirmation rederives and compares the plan, including provenance, against the current inputs.

## Reproduction

Run from the repository root in PowerShell. This regression set uses the existing pinned Go fixture dependencies and temporary Git and Windows junction controls.

```powershell
$env:PYTHONPATH='.;tests/v5;demo-output/clock-tree-sitter-trial/deps'
$env:GIT_CONFIG_COUNT='0'
python3.14 -B -m unittest test_local_agent_task test_local_attachment test_local_intake test_local_plan_advice test_local_java_graph test_local_go_graph test_local_go_coverage test_local_go_declarations test_reconcile test_ontology test_context test_source
```

The retained run is in [`demo-output/iteration2-shared-agent-task-offline`](../demo-output/iteration2-shared-agent-task-offline). The ordinary scripted entry consumes one peer reply from stdin per request on stdout. To run the retained fixture driver, copy `run-offline.py`, `audit-overlay.py` and `verify-edge.cjs` into a fresh sibling directory under `demo-output`. The driver starts with no objective, target ID, source lines or preselected results in the initial host packet. It performs the clear, ambiguous and absent lookups, replays the clear capture, and calls explicit confirmation. The separate machine and Edge checks consume the resulting overlay.

```powershell
$captured='demo-output/iteration2-shared-agent-task-offline'
$fresh='demo-output/iteration2-shared-agent-task-reproduction'
New-Item -ItemType Directory -Path $fresh
Copy-Item "$captured/run-offline.py","$captured/audit-overlay.py","$captured/verify-edge.cjs" -Destination $fresh
$env:PYTHONPATH='.'
python3.14 -B "$fresh/run-offline.py"
python3.14 -B "$fresh/audit-overlay.py"
node "$fresh/verify-edge.cjs"
```

Replay the exact retained clear result into a new directory with the ordinary CLI. A new supervised session intentionally creates a new random session identity.

```powershell
$captured='demo-output/iteration2-shared-agent-task-offline'
$base='demo-output/iteration2-automatic-intake-qe/java'
$revision='rev:53acc892fbaee096174d845fa7915eb970b83f38a2bb616dde79318d8c61c393'
$capture='task-capture:20324f44978e188f97bddc250f5d618ddf0867d282d43b4c597d3279cc9df350'
$plan='attachment-plan:078d87a3d9be543600c38a7a733f859c18394d4d673d6d4d6a0f186271c0823f'
python3.14 -B -m kge_v5 repo-graph agent-task --task markdown-attachment/1 --base $base --revision $revision --document "$captured/synthetic-runbook.md" --output "$captured/replay-check" --replay "$captured/clear" --capture-id $capture
python3.14 -B -m kge_v5 repo-graph confirm-attachment --base $base --document "$captured/synthetic-runbook.md" --plan "$captured/replay-check/inspection-plan.json" --plan-id $plan --output "$captured/confirm-check"
```

## Evidence

- All 83 focused offline regressions passed. The first restricted run could not create the Windows junction or use the temporary Git file transport. The rerun with those two fixture operations available passed the full selected set. Full repository discovery was outside this focused check.
- The accepted PiggyMetrics graph SHA-256 is `262349024801d569b2323acb1d5e181a2407b0bade61aff25f3a726ddf59bbab`. The developer read the accepted artifact and a fabricated Markdown file. The base graph, summary and standalone viewer hashes matched the retained inputs after confirmation. The scripted clear case proposed on turn five after four reads. The actual `APIEndpoint` lookup returned two `GET /current` labels and the peer clarified. The absent module lookup abstained. Only the clear case emitted a plan. See [`offline-audit.json`](../demo-output/iteration2-shared-agent-task-offline/offline-audit.json).
- Clear capture SHA-256 `e35142c9eedbc963c47a6656b43998fd730532d83a447223f8400e0f0d5d412e`. Recorded JSONL request lengths were 2,113, 2,277, 2,645, 2,877 and 2,542 bytes, including line endings. These measure the offline protocol.
- The [machine audit](../demo-output/iteration2-shared-agent-task-offline/machine-audit.json) rehashed four Markdown extents and proved matching canonical attachment and section records in both directions. All four CLI reads consumed only `overlay.json`, `base.json` and `document.json`. Source reads, subprocesses and sockets were denied by the audit during traversal. Revision `rev:38e0931505a932b48bd7bc6dab9c9358b5c5f454ccdadb86b5ec541dacf83d0a`. Overlay SHA-256 `898b22287cebbcbcbcd7797d4168d2bc6b2eeb451b6017f5cd91d3c98f630bc4`.
- The [viewer](../demo-output/iteration2-shared-agent-task-offline/overlay-final/viewer.html) SHA-256 is `ed4c04a645b7b60aa61a4202c65ccda29241229d4d42547eb3f2cfc30d8a0b57`. [Edge evidence](../demo-output/iteration2-shared-agent-task-offline/browser-audit.json) records keyboard traversal and return focus, both directions, proposal provenance, exact evidence, inert passage content, no page overflow and zero page HTTP requests. Screenshots [desktop](../demo-output/iteration2-shared-agent-task-offline/passage-1440.png) and [narrow](../demo-output/iteration2-shared-agent-task-offline/passage-390.png).

## Live boundary

The standing same-profile synthetic test authority has a frozen envelope at `demo-output/iteration2-shared-agent-tasks-qe/live-admission-envelope.json`, SHA-256 `53542499b3b981547f0c73817dc0b85efef25e2f30f7af6f0fceee9d8763bc74`. The missing live prerequisite is a task-specific provider step that enforces that exact envelope and proves its final wrapper, schema and per-turn wire/context bounds together with daemon/model/runner identity and headroom at dispatch. The existing Ollama reader checks validate a different request schema and single-turn profile. The measured JSONL records do not establish those provider conditions. This candidate supplies the offline host and exact replay only. Developer dispatched zero model turns. Model usefulness remains unmeasured. No provider, governed lifecycle or GitHub workflow changed.
