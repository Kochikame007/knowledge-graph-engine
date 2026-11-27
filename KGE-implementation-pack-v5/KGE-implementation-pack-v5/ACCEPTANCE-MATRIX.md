# MVP acceptance matrix
All 25 scenarios mandatory at final release. Each row needs executable test(s), actual result, artifact/commit reference and reviewer sign-off. NOT RUN is not PASS. See TEST-PLAN for E01–15 and negative cases. Real GitHub smoke and public benchmark are separately tracked gates; no fabricated access.

| ID | Requirements | Tasks | Scenario | Expected outcome | Status |
|---|---|---|---|---|---|
| AT-01 | R01 R17 R21 R24 | T01 T05 | Empty registry onboarding interactive + headless missing input | Only missing fields requested; no writes on missing scope; context delta approved; deterministic fallback works | NOT RUN |
| AT-02 | R21 R08 | T01 T07 T09 | Two journeys | Both projections refer to canonical shared entities | NOT RUN |
| AT-03 | R21 R24 | T01 T02 | Multiple Discoveries | Approved membership only; unknown relevance explicit | NOT RUN |
| AT-04 | R22 R24 | T03 T04 T10 | Mock GitHub inventory + authorized smoke | Exact prefix, pagination/dedupe, ambiguity/exclusions; no read before scope approval; incomplete results marked | NOT RUN |
| AT-05 | R04 R05 R18 | T04 T05 T12 | Java fixture | F01–04 supported; no invented facts | NOT RUN |
| AT-06 | R18 R19 R20 | T04 T12 | TypeScript fixture | Expected route/handler shape; distinct provider ID | NOT RUN |
| AT-07 | R18 R19 R20 | T04 T12 | Python fixture | Expected route/handler shape; no core changes | NOT RUN |
| AT-08 | R18 R19 R20 | T04 T12 | Polyglot fixture | All supported modules detected; no mandatory controllers | NOT RUN |
| AT-09 | R04 | T04 T12 | POM and project/package JSON | F08 F10; declared vs resolved distinct | NOT RUN |
| AT-10 | R04 R05 | T04 T05 T12 | Properties and bindings | F07; dev override distinct, no unproven timeout usage | NOT RUN |
| AT-11 | R04 | T04 T12 | Workflow | F09; declared jobs/needs, no observed run; Helios unsupported absent sample | NOT RUN |
| AT-12 | R03 R05 R07 | T05 T06 T12 | Consumer first | External reference exists; no fabricated provider internals | NOT RUN |
| AT-13 | R02 R07 R23 | T06 T08 T12 | Provider later and reverse order | One provider API, original evidence preserved, semantic equivalence | NOT RUN |
| AT-14 | R02 R21 R23 | T06 T07 T08 T12 | Shared app in new journey | Reuse accepted matching repo; canonical entity count unchanged | NOT RUN |
| AT-15 | R03 R06 R14 | T03 T05 T06 T12 | Invalid candidate + adversarial source | Wrong relationship, fallback, test claim flagged or rejected; secret and path safety | NOT RUN |
| AT-16 | R09 R12 R24 | T08 T11 | Request change | Digest-bound KCP, trusted actor; no self-approval | NOT RUN |
| AT-17 | R09 R23 R24 | T08 T12 | Reject/tamper/fail or resume job | Active revision unchanged; no duplicate publication; stale base rejected | NOT RUN |
| AT-18 | R11 | T10 T12 | Change source | Evidence-linked affected knowledge stale, missing source unknown | NOT RUN |
| AT-19 | R11 R23 | T10 T12 | Refresh one repo / inventory | Unrelated contribution unchanged; absent repo not deleted | NOT RUN |
| AT-20 | R09 R11 | T08 T10 T12 | Rollback / interrupt publish | New audit revision, old content readable, freshness accurate | NOT RUN |
| AT-21 | R08 R15 | T07 T09 T14 | Expand nested graph | Canonical node once per view; summary replaced by precise edge; ownership clear | NOT RUN |
| AT-22 | R10 R15 | T09 T14 | Forward and reverse queries | Actual typed paths; cycles terminate; limits explicit | NOT RUN |
| AT-23 | R12 R15 | T11 T12 T14 | Bounded context + restricted graph | No leaks including counts; evidence, gaps and sufficiency; explorer uses same APIs | NOT RUN |
| AT-24 | R13 R20 R25 | T13 | Four native OS/CPU jobs | Actual runner architecture and equal deterministic canonical digests | NOT RUN |
| AT-25 | R06 R18 R19 | T04 T12 | Unsupported language / fake adapter | Honest coverage and new adapter without core modifications | NOT RUN |
