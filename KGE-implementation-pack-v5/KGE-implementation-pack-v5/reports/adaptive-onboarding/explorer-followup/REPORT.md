# Online Boutique explorer follow-up

The explorer now renders a directed node-link view from authorized projections of the pinned AR01 publication. In headless Chrome, the repository `microservices-demo` displayed the independently approved `adservice` Application and Module. The browser opened the ownership evidence, expanded and collapsed the application boundary, and navigated from the repository to the application and then to the module. The module showed the four structural source citations and explicitly reported that its interfaces and engineering details were absent from this snapshot. [Offline explorer](online-boutique.html) · [Browser evidence](browser-results.json) · [Pinned canonical graph](../ar01/online-boutique/published-graph.json)

## Scope and continuation

The public export requested at most six detailed views and 12 results per section. It contains six detailed views, 15 assertion proofs and 51,687 bytes of embedded JSON. The repository has two direct hierarchy children. Its engineering and outgoing connection sections have separate continuation notices. The Chrome run showed that the engineering list could reveal its next offline page while the Contents section remained complete. Additional material requires an authorized engine query or export. Search and graph filters operate on the visible snapshot.

The CLI separately returned 36 authorized outgoing connections from the same revision. Traversing signed continuation pages of 20 and 16 produced the exact ordered result of the bounded 100-entry comparison query without duplicate assertions. Cursor regression coverage checks query direction and changes to authorized results. [CLI continuation evidence](continuation-results.json)

## Implementation and regression coverage

- `kge_v5/compiler.py` and `kge_v5/query.py` reuse one authorization-filtered graph per query instance. Explorer dependency aggregation has an explicit work budget. The trusted engine still loads the compiled revision and builds its visibility view in memory.
- `kge_v5/explorer.py` retains bounded and independently labeled children, connection directions, engineering, evidence and dependency proof. It preserves the exact canonical assertion IDs and references. When the export reaches its view or byte budget, related records can remain visible as endpoints without embedded detail. If the requested roots exceed the byte budget, the export returns `BUDGET_EXCEEDED`.
- `kge_v5/explorer.html` presents ownership, participation, implementation and dependency filters, keyboard-operable links and disclosure controls, scoped snapshot search, and an accessible relationship and evidence list. The JavaScript renders the engine's projected records and carries no separate traversal or authority.
- `kge_v5/__main__.py` exposes export bounds and authorized directional query pagination.
- `tests/v5/test_explorer.py` exercises section limits, filtered proof, cursor scope and bounded dependency aggregation. `tests/v5/explorer_browser_smoke.cjs` checks the public navigation and, separately, checks downstream summaries, replacement with exact links, upstream traversal, search, source evidence, and trace labels in the existing synthetic consumer/provider fixture.

The final browser checks ran on Windows x64 with headless Chrome. The CLI re-export used the existing authorized AR01 workspace and its published revision `rev:f975aba08a656be04c1d0ca403bbbd93bac70df0616e53507e1d33225ba245ae`. The export did not edit the canonical publication.

On Windows x64 with Python 3.14.3, `python -B -m unittest discover -s tests/v5 -q` passed all 128 tests in 284.922 seconds, with no failures or skips. The compiler, query and explorer subset passed all 18 tests.

## Remaining acceptance work

Online Boutique currently has one approved component scope and no published RPC interfaces, service calls, service bindings, or deployment nodes. The real browser scenario can therefore demonstrate source-backed ownership and scoped evidence. Its dependency view correctly has no upstream relationship. The synthetic evidence demonstrates those controls with available canonical data. Full T14, F06 and G05 visualization acceptance remains open until a real service interface and evidence-backed cross-service path are published and navigated. Native release and enterprise gates are separate.

## Reproduce

With the authorized benchmark workspace and principal, run these commands from the engine root.

```text
python -m kge_v5 explore REPOSITORY_ID --max-views 6 --section-limit 12 --output online-boutique.html
python -m kge_v5 connections REPOSITORY_ID --direction outgoing --limit 20
python -m kge_v5 connections REPOSITORY_ID --direction outgoing --limit 20 --cursor NEXT_CURSOR
node tests/v5/explorer_browser_smoke.cjs CHROME_PATH online-boutique.html online-boutique
python -B tests/v5/explorer_demo.py fixture.html
node tests/v5/explorer_browser_smoke.cjs CHROME_PATH fixture.html
```
