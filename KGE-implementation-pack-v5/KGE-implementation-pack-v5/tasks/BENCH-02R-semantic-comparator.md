# BENCH-02R semantic comparator

**Ready for Developer.** The project owner authorized fixing the benchmark measurement gap while reviewing the live end-to-end test route. Engine baseline `44c844b5eccf74289cd2f4e2e95ee0684da199af`. The approved change is offline benchmark code, tests and evidence. INT-02 source-bearing qualification remains held.

## Defect and scope

The archived BENCH-02 scorer creates comparison keys for structural and selected engineering facts. It counts a published `DataContract` in the graph but does not score it in the semantic layer. QE reproduced this by adding a synthetic schema to an in-memory copy of the archived graph. Preserve the original scorer and artifacts as the historical control. Add a versioned comparator for BENCH-02R using the published graph and separately built reference rather than acquisition transcripts or model output. [QE reproduction](../reports/adaptive-onboarding/qa-baseline/REPORT.md) · [Archived scorer](../reports/adaptive-onboarding/bench-02/score.py)

## Acceptance criteria

1. Map public canonical graph structures and typed assertions to comparable reference facts for contracts, operations, schemas and associations, implementation bindings, typed calls, and declared deployment relationships. Match identity, ownership, relation type and direction where defined. Never infer call or deployment impact from containment or name similarity. Preserve snapshot-qualified evidence references and distinguish evidence integrity from a semantic match.
2. For each family, report matched, missing, incorrect, unresolved and unscored facts and the denominator used. Explicitly identify reference or graph facts the existing schema cannot represent or that the comparator cannot safely normalize. Ambiguity, duplicates, missing proof and coverage gaps must not silently become a hit. Compute precision and recall only for the stated comparable scope.
3. Add small offline controls that reproduce the original invisible-schema defect, then exercise valid matches, missing facts, distinct same-name identities, incorrect bindings, reversed or unrelated calls, declared deployment links with proof, and unsupported facts. Use canonical-shaped inputs and independent expectations. Preserve the archived 79/376 baseline and demonstrate historical structural parity without replacing its score, reference, graph or artifacts.
4. Document the invocation, supported mappings, known gaps, sample output and tests. Preserve compatibility with the existing QE workflow. Use no live inference, API key, source egress, production engine edits, new infrastructure, or workflow dispatch. Keep AR05-V2-CDE held.

Developer sends the reviewed local commit and its evidence to **KGE - QE**. QE independently replays the controls and historical comparison, checks the denominators, and hands disposition to the Architect. The owner will separately choose the live end-to-end route.
