# Service-scoped endpoint explorer Developer handoff

The default governed PiggyMetrics explorer opens the two owner-scoped `GET /current` operations and their exact handlers. The forward and reverse graph reads retain the same canonical `HANDLED_BY` assertion. The export uses the existing 40-view and 2 MiB payload limits. Its ordering reserves endpoint and authorized handler views before ordinary neighbors. At a true cap, a visible relationship can still expose its authorized citation. A neighbor without an exported view is displayed as static text with its detail availability indicated.

In the repository-owned lane, Maven module identity requires a unique literal ancestry from the root and the child manifest, plus a verified Java controller witness attributable to one module. The endpoint ID includes that owner, method, route and version. Scope evidence stays on the owner, endpoint, handler and structural assertions. A denied owner or decisive cited witness removes the affected result before traversal and export. Competing handler declarations within one owner are withheld, including the same method name recognized twice for the route in a single file. Configured ownership and governed HTTP binding authority keep their existing paths.

On a partial refresh, a current scoped route supersedes the old repository-level identity when the exact previously attested handler also supports the scoped route. An unmatched legacy result remains eligible. If the old merged endpoint had a sibling whose module proof is absent, the new graph reports `ENDPOINT_SIBLING_UNSEEN` instead of inferring its removal or ownership. Previously scoped siblings survive partial updates when their decisive evidence is still eligible. A changed ownership witness, unresolved competing handler or unproven downgrade can withhold a result. Unavailable scoped identities can return when their proof returns. Historical compiled publications remain readable under their own revision and authorization.

## Local reproduction

Engine baseline `43fcbec27104eef0583a3cb5ccc87dd40cd61c46`. The six-file starting patch was retained at SHA-256 `00a888fb547b2b662404b507285b224ac3be57ad7b072ceee6b1fc82c8aaf812`. PiggyMetrics source commit `6bb2cf9ddbca980b664d3edbb6ff775d75369278`, tree `2326353f9eecdd136ba8a6a21ec13ceef61313b5`, was clean before and after the ordinary same-pin replay. The existing local checkout is `demo-output/piggymetrics-current-43fcbec/source`.

The Developer runner reuses the Product commands and grant set in separate run-owned state. It performs ordinary setup, distinct registry and source reviews, deterministic ingest, knowledge review and publication, then the ordinary reader export. Publishing before review was denied. Reader history and export ran with source readers blocked. Commands and outputs are archived in the run directory. Use a fresh case directory to preserve the recorded evidence. Set `KGE_ENDPOINT_ENGINE` and put that isolated engine first on `PYTHONPATH` to replay from a separate exact checkout.

```powershell
$env:PYTHONPATH='.;tests/v5;demo-output/clock-tree-sitter-trial/deps'
$env:GIT_CONFIG_COUNT='0'
python3.14 -B demo-output/iteration2-endpoint-dev/run-final.py qe-replay
python3.14 -B -m unittest test_extraction test_explorer test_compiler test_query test_context test_evidence test_declarative_acquisition test_local_application_topology test_local_topology_reader test_local_go_declarations test_local_go_coverage test_local_go_graph test_source
```

The final Developer case is `demo-output/iteration2-endpoint-dev/exact-final`. The graph and browser verifiers accept a case directory name and write their reports to the parent. For independent replay, use a separate copy of the verification scripts and retained inputs to keep the reports and screenshots isolated.

```powershell
python3.14 -B demo-output/iteration2-endpoint-dev/verify_graph.py qe-replay
node demo-output/iteration2-endpoint-dev/verify_browser.cjs qe-replay
```

## Observed results

- Published `rev:65e12a4c86f3fbe87054dd76773c94529943863331982e64629e22c3b25e17d9`, with 65 concepts and 63 assertions. The old merged ID is absent. The two exact handlers are `getCurrentAccount` in `account-service` and `getCurrentAccountStatistics` in `statistics-service`. Both graph-only traversal directions preserved the canonical assertion IDs. All 48 evidence digests rehashed against pinned Git. Denying the module, either Maven witness or controller witness withheld the affected scoped API, handler and link. Query-time source reads and model calls were zero.
- The ordinary export included both handler views in 40 views and 267,512 UTF-8 payload bytes. The export reports that other views remain capped. A one-view control retained the exact assertion and exposed the unavailable neighbor through noninteractive labels. The accepted extraction reports partial coverage over the 204 tracked entries. Runtime, deployment and Feign linking remain outside the verified result.
- Edge `158.0.4370.61` replayed both endpoints at 1440 and 390 pixels. Keyboard activation opened the endpoint and handler, selected the same canonical relationship in both directions, opened the exact citation, and returned focus to the original endpoint heading. The re-rendered standalone Go viewer retained the accepted graph payload and passed search, selection and citation focus at both widths. Browser page HTTP(S) requests were zero.
- All 123 offline regressions passed. The final 23 targeted controls also passed, including missing and ambiguous Maven ownership, same-owner rival handlers, supersession of the historical merge, repeated partial refresh, historic read, restored scope, policy denial, and view and section caps.

The graph HTML SHA-256 is `c247f429714d5f4150c9ee2885b94ee3bcbcb637f7abefff64360945516f17d8`. The graph export JSON SHA-256 is `2d1a497722853d80e79da0eb8576eb8a8d8d5e6942d6f642705b6a734561dff0`. The retained standalone Go payload SHA-256 is `dcfc0dd5b55374a53b2999e72ee9ebcb75361b020d550f0df7c74ac91a0b40dc`.

The final governed HTML matched the bytes in Product's Frontend review packet. Developer's Edge verdict is recorded above. The separate Product-routed Frontend verdict is pending at this checkpoint.

[Exact ordinary commands](../demo-output/iteration2-endpoint-dev/exact-final/commands.json) · [Default governed explorer](../demo-output/iteration2-endpoint-dev/exact-final/explorer.html) · [Standalone Go explorer](../demo-output/iteration2-endpoint-dev/go-git-explorer.html) · [Graph evidence](../demo-output/iteration2-endpoint-dev/graph-verification.json) · [Edge evidence](../demo-output/iteration2-endpoint-dev/browser-verification.json) · [Product-coordinated Frontend review](iteration-2-endpoint-explorer.md#frontend-review-handoff)
