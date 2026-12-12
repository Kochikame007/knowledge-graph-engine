# Java explorer edge labels Developer handoff

The opening PiggyMetrics graph key pairs each visible relationship with its direction. Focused paths and selected links show their labels on the graph. The keyboard-operable **Show edge labels** toggle reveals one label per canonical arrow. Every label activates the same relationship inspector as its arrow. The two module-qualified `GET /current` routes retain their exact handlers, directions and citations. [Approved scope and independent gate](iteration-2-java-edge-labels.md)

## Reproduce the exact HTML

Engine baseline `988d468eaebe0770b9adfb0e2f9fee1808df0df2`. The retained input records source commit `6bb2cf9ddbca980b664d3edbb6ff775d75369278` and tree `2326353f9eecdd136ba8a6a21ec13ceef61313b5`. Use the existing artifact-only renderer with a fresh output filename.

```powershell
$inputPath = 'demo-output/iteration2-standalone-java-qe-bb43f6b/exact-bb43f6b'
$revision = 'rev:53acc892fbaee096174d845fa7915eb970b83f38a2bb616dde79318d8c61c393'
$outputPath = 'demo-output/iteration2-java-edge-label-replay.html'
python3.14 -B -m kge_v5 repo-graph view $inputPath --revision $revision --output $outputPath --json
Get-FileHash -LiteralPath $outputPath -Algorithm SHA256
```

| Artifact | SHA-256 |
| --- | --- |
| Retained `graph.json` | `262349024801d569b2323acb1d5e181a2407b0bade61aff25f3a726ddf59bbab` |
| Retained `summary.json` | `4879aaf6fd7081b907d7692d1fd2b66650c660c23653e777733c82886be224c7` |
| Original standalone `viewer.html` | `5e3ed974b555bf01283314b7f1fc1b4b0403db103f9f8322ed64c3e166b45456` |
| Accepted graph-first `viewer.html` | `3e17e287a6dae4e6fcabf9392c352252e68367af7b1a30cbec03eb415c695cd1` |
| Frontend template, working file | `39d354d84270b27c4433d761c10aa7474722c66e0c2c35354bb12fa85fd9a8f7` |
| Frozen Git template blob, LF | `a85cf5d08d55865c969125f4fa0a7262244be4854bbde4db28084540f64eab1b` |
| [New Windows HTML](../demo-output/iteration2-java-edge-label-dev/viewer.html) | `0d803e38ef50ef33fc017aebfbc6a939f4e289be5614aaa0685a6d0d95ccb395` |

The direct and audited CPython 3.14.3 renders match the Frontend HTML bytes. The accepted files rehashed before and after rendering and after both Edge probes. The audit observed only the two artifact reads and a fresh HTML write, with source reads, subprocesses and network calls trapped. Four ordinary machine traversals reproduced the retained nodes, directed edges and citations for both routes in both directions. [Artifact I/O audit](../demo-output/iteration2-java-edge-label-dev/viewer-audit.json) · [Account outgoing](../demo-output/iteration2-java-edge-label-dev/account-service-outgoing.json) · [Statistics incoming](../demo-output/iteration2-java-edge-label-dev/statistics-service-incoming.json)

## Integrated browser checks

Edge `158.0.4370.61` showed a readable opening key at 1440 and 390 px. Both widths produced 30 canonical nodes and 29 arrows. The two probes matched every visible label's text and edge ID with the retained graph. In the desktop fitted graph and narrow Full size view, the label boxes had zero overlap with each other or the node boxes and zero graph clipping. The probes tested both focused handler paths, pointer and keyboard activation, both traversal directions, all eight citation records, Back and visible focus, and graph-only Full size scrolling. Page HTTP(S) requests were zero. The fitted narrow overview uses smaller graph labels. Full size and the alternate relationship list provide readable narrow navigation.

[Exact ID-to-label checks](../demo-output/iteration2-java-edge-label-dev/edge-label-verification.json) · [Frontend replay on the exact integrated HTML](../demo-output/iteration2-java-edge-label-dev/browser-review.json) · [Opening at 390 px](../demo-output/iteration2-java-edge-label-dev/labels-opening-390.png) · [All labels at desktop](../demo-output/iteration2-java-edge-label-dev/labels-all-1440.png) · [Focused cited path](../demo-output/iteration2-java-edge-label-dev/account-service-focused-1440.png) · [Full size handler labels at 390 px](../demo-output/iteration2-java-edge-label-dev/full-size-handled_by-390.png)

The browser probes and ordinary artifact deserialization and traversal were the regression scope for this template-only checkpoint. The independent gate uses the same accepted inputs. For a fresh replay, copy the scripts to a fresh sibling directory under `demo-output`. Run the audit with `PYTHONPATH=.` from the repository root and call the two Edge scripts with that directory's exact HTML. The scripts write their reports and screenshots beside themselves.

[Audit script](../demo-output/iteration2-java-edge-label-dev/audit-render.py) · [Frontend Edge script](../demo-output/iteration2-java-edge-label-dev/frontend-smoke.cjs) · [Developer label script](../demo-output/iteration2-java-edge-label-dev/verify-labels.cjs)
