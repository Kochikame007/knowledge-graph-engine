# Standalone Markdown attachment Developer handoff

An explicit inspect and confirm flow attaches one Markdown document and one byte-cited paragraph to an exact Maven module. The local overlay preserves the Java graph and the canonical Markdown document and heading records. Its additional `RELATED_TO` edge carries `user_supplied` provenance. The operator-inspected paragraph appears as inert text in the section viewer and the artifact-only machine read. Runtime and deployment remain unknown. [Active specification](iteration-2-markdown-node-attachment.md)

## Reproduce the Developer demo

Engine baseline `681d21be16772623f082b5bdb8c99b3f620dfb42`. Developer used CPython 3.14.3 and the frozen automatic-intake PiggyMetrics artifacts at source commit `6bb2cf9ddbca980b664d3edbb6ff775d75369278` and tree `2326353f9eecdd136ba8a6a21ec13ceef61313b5`. The Java source checkout is unnecessary. The exact `account-service` Maven module is the Developer demo target. The independent runbook and evidence expectations belong to QE.

```powershell
$base = 'demo-output/iteration2-automatic-intake-qe/java'
$case = 'demo-output/iteration2-markdown-attachment-dev'
$baseRevision = 'rev:53acc892fbaee096174d845fa7915eb970b83f38a2bb616dde79318d8c61c393'
$target = 'node:29328f8c2447e92029a24ca5917d6ba6ba21d33abe8d77c4cc453c813b24597e'
$runbook = "$case/synthetic-runbook.md"
$planOutput = "$case/replay-inspection"
$overlayOutput = "$case/replay-overlay"

$inspected = python3.14 -B -m kge_v5 repo-graph inspect-attachment --base $base --revision $baseRevision --target $target --document $runbook --relation RELATED_TO --lines 5:6 --output $planOutput --json | ConvertFrom-Json
$result = python3.14 -B -m kge_v5 repo-graph confirm-attachment --base $base --document $runbook --plan "$planOutput/plan.json" --plan-id $inspected.planId --output $overlayOutput --json | ConvertFrom-Json
$docNode = $result.attachment.target
$sectionNode = $inspected.passage.sectionId
python3.14 -B -m kge_v5 repo-graph traverse-attachment $overlayOutput $target --revision $result.revision --direction outgoing --relation RELATED_TO --json
python3.14 -B -m kge_v5 repo-graph traverse-attachment $overlayOutput $docNode --revision $result.revision --direction incoming --relation RELATED_TO --json
python3.14 -B -m kge_v5 repo-graph traverse-attachment $overlayOutput $docNode --revision $result.revision --direction outgoing --relation HAS_SECTION --json
python3.14 -B -m kge_v5 repo-graph traverse-attachment $overlayOutput $sectionNode --revision $result.revision --direction incoming --relation HAS_SECTION --json
```

`kge-local-attachment-plan/1` binds the exact Java graph bytes and revision, module node, declaration edge and stored citations, document snapshot and heading citations, one passage and the explicit relation. Confirm requires the original plan ID and both exact local input paths. It recomputes the inspection before atomically publishing a fresh destination. The new `kge-local-attachment/1` revision seals both graph digests, the canonical attachment with separate target and document evidence, and the retained byte-cited passage. Machine queries verify the three artifacts and return the same canonical edge and citations in either direction. Confirming the same inputs to a new directory reproduced all four file bytes. A second confirmation to the existing directory was denied.

The Developer inspection ID is `attachment-plan:913ee7de8ea0a18108c5b437d5729954059092900c538d3b400b77a5a1128378`. The overlay revision is `rev:6074d8ddfb6499b5a1501f75b49aef7778531ac9349edf387c1ce4fc80047879`. The selected `Sample checklist` section contains the exact excerpt from lines 5–6, half-open bytes `[52, 185)`, SHA-256 `a1a5f2859812da03aa97abe90e3907227bd36bca9db53005ab242a92f0b6a6da`. Original Java citations remain on the declaration and as target evidence. Section heading citations remain part of the original Markdown graph.

| Artifact | SHA-256 |
| --- | --- |
| [Synthetic Developer runbook](../demo-output/iteration2-markdown-attachment-dev/synthetic-runbook.md) | `ec8a1174521473feb63d46ec950ae9eec566859f2e05619c7e1e2be9d64714f9` |
| Accepted Java graph and [exact companion copy](../demo-output/iteration2-markdown-attachment-dev/overlay-final/base.json) | `262349024801d569b2323acb1d5e181a2407b0bade61aff25f3a726ddf59bbab` |
| Accepted Java summary | `4879aaf6fd7081b907d7692d1fd2b66650c660c23653e777733c82886be224c7` |
| Accepted Java viewer | `0d803e38ef50ef33fc017aebfbc6a939f4e289be5614aaa0685a6d0d95ccb395` |
| [Canonical Markdown graph](../demo-output/iteration2-markdown-attachment-dev/overlay-final/document.json) | `0fc201aabc0aa71dffb34fd09b0394d2e510edad26813b2d829aeb69e3780591` |
| [Overlay manifest](../demo-output/iteration2-markdown-attachment-dev/overlay-final/overlay.json) | `223b05ff0606a0d75e038906cc5d78923c145c2e3db0dc60a330a9dd115ac284` |
| [Offline overlay viewer](../demo-output/iteration2-markdown-attachment-dev/overlay-final/viewer.html) | `0a908070568232b929adafea509f0948d7fd38b6850c4eb4eca535ac62dc955a` |

## Verification and limits

The machine auditor opened only the three artifact companions for all four directed reads, with source reads, subprocesses and network use trapped. It independently rehashed the five document, heading and passage citations and matched the original target evidence against the accepted graph. Edge 158.0.4370.61 at 1440 and 390 px opened the module, attachment and cited section, displayed the exact excerpt with its link-like text inert, preserved canonical direction both ways and restored focus on Back. Both widths had zero HTTP(S) page requests.

[Inspection plan](../demo-output/iteration2-markdown-attachment-dev/inspected/plan.json) · [Machine audit](../demo-output/iteration2-markdown-attachment-dev/machine-audit.json) · [Attachment outgoing](../demo-output/iteration2-markdown-attachment-dev/related-outgoing.json) · [Attachment incoming](../demo-output/iteration2-markdown-attachment-dev/related-incoming.json) · [Document sections](../demo-output/iteration2-markdown-attachment-dev/sections-outgoing.json) · [Cited section incoming](../demo-output/iteration2-markdown-attachment-dev/section-incoming.json) · [Edge audit](../demo-output/iteration2-markdown-attachment-dev/browser-audit.json) · [Desktop cited path](../demo-output/iteration2-markdown-attachment-dev/passage-1440.png) · [Narrow cited path](../demo-output/iteration2-markdown-attachment-dev/passage-390.png)

The overlay viewer is a focused module, document and section path. The original entire Java explorer remains separately openable, and the overlay reader preserves the base graph's directed queries. A passage is one complete, conservatively recognized top-level paragraph under an evidenced heading. It can contain up to 12 lines and 2,048 exact UTF-8 bytes. The selected paragraph uses blank boundaries, adjacent supported headings, or file end. Other sections retain heading citations. The viewer and machine record preserve literal text and never infer an assertion from it.

The 78-test offline suite passed. The attachment controls exercised duplicate labels, wrong IDs, stale base and edited plans, changed document bytes, missing and mismatched evidence, unsupported or fenced passages, all four directed artifact-only reads with the original inputs physically absent, and exact repeated-confirmation safety. The original accepted artifact hashes matched before and after. Independent QE owns the one exact integrated result.

```powershell
$env:PYTHONPATH='.;tests/v5;demo-output/clock-tree-sitter-trial/deps'
$env:GIT_CONFIG_COUNT='0'
python3.14 -B -m unittest test_local_attachment test_local_intake test_local_plan_advice test_local_java_graph test_local_go_graph test_local_go_coverage test_local_go_declarations test_reconcile test_ontology test_context test_source
```

[Machine audit script](../demo-output/iteration2-markdown-attachment-dev/audit-overlay.py) · [Edge replay script](../demo-output/iteration2-markdown-attachment-dev/verify-edge.cjs)
