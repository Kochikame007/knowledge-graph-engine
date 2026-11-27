# Progress tracker

| Task | Status | Review / evidence |
|---|---|---|
| KG-01 | Complete for the local baseline; Windows reparse-point containment fixed. Native Linux/macOS jobs remain pending | [KG-01 test evidence](TEST-EVIDENCE.md#kg-01--architecture-boundaries-and-okf-profile) |
| KG-02 | Implemented; Windows and Ubuntu WSL evidence recorded. Native macOS validation remains pending | [KG-02 test evidence](TEST-EVIDENCE.md#kg-02--stable-concept-identity-and-granularity). All 23 tests passed on Windows x64 and Ubuntu WSL 2. The identity index digests matched. |
| KG-03 | Implemented using the existing typed vocabulary; endpoint and reverse-traversal tests pass | [KG-03 test evidence](TEST-EVIDENCE.md#kg-03--typed-relationship-ontology) |
| KG-04 | Implemented; clean pinned evidence, portable locators, approval references, and conflict groups are validated | [KG-04 test evidence](TEST-EVIDENCE.md#kg-04--evidence-and-knowledge-trust) |
| KG-05 | Synthetic flow covers API invocation, success/denied/error outcomes, and candidate-test caveat; branch regression test passes | [KG-05 test evidence](TEST-EVIDENCE.md#kg-05--behavior-and-implementation-traceability) |
| KG-06 | Deterministic compile command emits revision, adjacency and source indexes; failure preserves prior artifact | [KG-06 test evidence](TEST-EVIDENCE.md#kg-06--deterministic-graph-compiler) |
| KG-07 | Exact lookup, text search, neighbors, bounded traversal, multi-path search, cycle handling, and truncation are covered by tests | [KG-07 test evidence](TEST-EVIDENCE.md#kg-07--graph-traversal-and-discovery) |
| KG-08 | Complete for the local Windows baseline; native Linux/macOS checks remain pending | [KG-08 test evidence](TEST-EVIDENCE.md#kg-08--validation-and-coverage) |
| KG-09 | Callable task resolver complete; host must supply a trusted identity/authorization callback | [KG-09 test evidence](TEST-EVIDENCE.md#kg-09--harness-context-resolver-and-autonomy) |
| KG-10 | Complete for the local Windows baseline; native Linux/macOS runs remain pending | [KG-10 test evidence](TEST-EVIDENCE.md#kg-10--git-freshness-and-knowledge-stewardship) |
| KG-11 | Partial. Synthetic benchmark verified on Windows. Independent public-repository benchmarks and native digest comparison are pending. | [KG-11 test evidence](TEST-EVIDENCE.md#kg-11--independent-benchmark-and-harness-demonstration) |

## Platform verification

| Platform | Status | Evidence |
|---|---|---|
| Windows x64 | 69 tests passed with zero skips on Python 3.12.12 and 3.14.3, including four KG-11 tests | [KG-11 results](TEST-EVIDENCE.md#kg-11--independent-benchmark-and-harness-demonstration) |
| Linux | Not verified | |
| macOS Apple Silicon | Not verified | |
| macOS Intel | Not verified | |
| Ubuntu 24.04 on WSL 2, x86-64 | KG-02 passed | [WSL results](TEST-EVIDENCE.md) |
| Other Unix | Not verified | |

KG-02 defines and verifies the portable filename and case/Unicode policy for identity inputs. Windows junction containment passed locally. Absolute checkout paths are stored in scope metadata and repeated in the manifest, so these files are machine-specific. The [native workflow](../../.github/workflows/kge-tests.yml) runs the unit suite. Cross-platform canonical digest comparison remains pending.
