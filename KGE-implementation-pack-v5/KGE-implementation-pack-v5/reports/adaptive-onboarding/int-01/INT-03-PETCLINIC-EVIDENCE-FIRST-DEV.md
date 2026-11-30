# INT-03 Petclinic evidence-first selection · Developer checkpoint

The first checkpoint provides the native/operator-reviewed path at the trusted proof boundary. Native enumeration derives canonical GET, exact call lines, enclosing symbol and full route from the pinned TypeScript proof. The same reference proof supplies the environment and route citations. An independently approved provider mapping is required for a selectable candidate. The accepted Spring contribution and existing reconciliation independently establish the provider target.

Preparation presents a content-addressed set of candidates for a reviewed objective and plan. It leaves selection open, including when only one candidate is available. The reviewer selects an exact candidate ID against the reviewed request digest. Admission independently rebuilds the candidate inventory and checks that the stored request still matches its objective, both source approvals, checkout bindings, pins, profile, registry, base and exact extraction receipt. The sealed contribution retains both review record identities and selected mapping. The invocation carries the `native-operator-reviewed` selection mode in the graph. A native approval never stands in for a model verdict.

The historical model-directed span path remains present for replay. This checkpoint chooses native review for the dependable pilot. Model relevance choices were not added.

## Offline reproduction

Use an isolated candidate checkout and the existing clean Angular and REST pins. The pinned test first exercises the historical model path using a dummy response. It then reviews a fresh native selection in a separate revision store. It traps both model transport and model-source reads in the native lane, and both source readers during graph queries.

```powershell
$env:PYTHONPATH = '.;tests/v5'
$env:GIT_CONFIG_COUNT = '0'
$env:KGE_PETCLINIC_PINS = 'C:/AI/demo-graph/knowledge-graph-engine/demo-output/petclinicqe'
$env:KGE_PETCLINIC_RESPONSE_CAPTURES = Join-Path $env:KGE_PETCLINIC_PINS 'actual1c6-approved'
python -m unittest -v test_petclinic_guided test_query test_conditional_http test_local_http_qualification test_model_provider
```

The renamed and shifted control exercises source enumeration and covers multiple supported calls and withholding an unsupported nearby call. The exact-pinned replay covers separate approval, wrong or missing choice, unchanged preparation, stale session, objective and plan, unauthorized source, store reopen, separate publication approval, decisive citations, graph traversal in both directions and a withheld cross-repository link without mapping. Historical live captures remain in place.

At proof pin `4e64f418f5b6263e8abf186e4276a32e905d176b`, 47 focused tests and the exact two-pin replay passed. The native proof produced `rev:9bbb044ff0b536c8d29f5a79582cbacdbd4249c42b4c8e81c1887b41007758aa` with both graph-only directions and ten decisive citations. The preserved historical scripted path still produced `rev:e5c550cb25abac85866f6c54fa8483c5c2cdba033eb23820c475e7edcdfcf557`.

The latest historical live `selection-audit.json` under `demo-output/petclinicqe/actual2918-approved` still records acquisition GET lines 30–32 and independent verification GET lines 24–26. Those role selections disagree. Native review starts its own request and does not consume either captured reply.

## Ordinary native pilot admission

The deployment-owned host config explicitly enrolls the exact pilot repositories with `"petclinicNativeHttp": {"callerRepositoryId": "repo:angular", "providerRepositoryId": "repo:rest"}`. Use the same approved Git origins, pins, source and registry approvals and reviewed objective. The intake uses `"mode": "deterministic"` with `"profile": "petclinic-native"`. The operator needs the usual guided and staging grants plus `qualify_guided_http` with one `[repositoryId, commit]` grant prefix per enrolled pin. The reviewer needs separate `review_native_http_selection` and `approve_native_http_selection` grants scoped to this enterprise/session as applicable. Reader and publisher grants continue to use the normal published revision boundary. A model profile or model egress grant is unnecessary. [Operator checklist](../../../../../docs/petclinic-local-pilot-backend-checklist.md)

Use the existing global workspace, host-config and JSON options on each command. With the operator credential, complete `guide start` and `guide preflight` with both source approvals. Then use the following route.

1. Operator runs `guide prepare-native <session> <planDigest>`. Save the request ID and exact digest. Preparation can use approved local Git and writes the trusted request receipt. It starts no ingestion work and calls no provider.
2. Reviewer runs `guide review-native <requestId>` and, after reviewing the exact objective and source-derived candidate, `guide approve-native <requestId> <digest> <candidateId>`. Save the approval ID. An unsupported or unresolved choice can be left unapproved.
3. Operator runs `guide run <session> <planDigest> --repository repo:rest` and `guide run <session> <planDigest> --repository repo:angular --native-approval <approvalId>`. The existing guide revalidates both pins and the ready plan. The trusted proof reconstructs the request and rechecks the reviewer grant before staging Angular. Continue with separate knowledge review, approval, publisher activation, and authorized reader traversal and export as described in the checklist.

For controlled replay, use the same environment as above and run `python -m unittest -v test_cli.CliTests.test_pinned_native_petclinic_requires_exact_review_across_processes`. This creates isolated source copies and local state, exercises the ordinary command parser and separate authenticated processes, and traps provider transport. It activates and records a prior revision before checking failures. It also traps both snapshot readers in the reader traversal and export processes. It does not use a live model or any actual pilot workspaces.

The CLI slice passed 70 proof, query, provider, adaptive and supervised regression tests and three existing CLI lifecycle tests. The first pinned CLI test attempt reached local REST extraction, then exceeded the test subprocess’s 60-second allowance. The pinned walkthrough’s 180-second per-command allowance applies only to test subprocesses.

The combined pilot export projects a single optional top-level `selectionMode` on the authorized assertion record. The projection requires the exact `native-operator-reviewed` value, the verified Angular invocation marker, and all its decisive evidence in the reader’s export. The existing assertion allowlist, shared payloads and graph schema retain their prior formats. Run `python -m unittest -v test_explorer` for the focused controls, including an absent or invalid value, another relationship type, reader denial and legacy payload parity.

The exact archive of combined pin `286489f28100468e12d29acf9187455c4fd77e3b` passed all 10 combined tests in 309.617 seconds. The walkthrough kept its prior active revision through missing, forged and revoked approval attempts, resumed in separate CLI processes after valid review, and activated `rev:977da63da5604d2b5608e71465ba9e04ac27aaece813f055bd83db10fd106039` through the normal knowledge approval and publication commands. Both graph-only directions and the authorized HTML export passed with both source readers trapped. The archive test export SHA-256 was `b4c859a81b4e652f9151a1f001988fd5d31a3f62286aea76fd94ab0b168b8f4f`. The retained stakeholder demo matched its recorded SHA-256 of `400996779371f94dcaa9ccdb7b3aa52823137fa3e6c6669aff5b666bebea32c3`. The initial staging assertion was corrected to read the sealed proof from the test’s trusted store. The ordinary knowledge-review response exposes the filtered review projection. Independent QE owns the actual pilot qualification.
