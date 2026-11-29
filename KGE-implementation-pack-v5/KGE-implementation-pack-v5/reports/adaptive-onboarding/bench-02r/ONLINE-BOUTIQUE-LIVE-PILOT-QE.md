# Online Boutique supervised live pilot

**The one-file BENCH-02R pilot passed at 6 of 6. Full GATE-01 remains unresolved.** Live acquisition and independent verification published the payment interface, operation, request and response schemas, and both directed schema links. The graph-only reader found those facts with zero source reads. It could establish neither the implementation binding nor the consumer or deployment impact from this publication. [Sanitized results](online-boutique-live-pilot-results.json)

## What this tested

This pilot tests KGE's supervised adaptive acquisition and independent verification on real application source. It tests whether GPT-6.2 Sol can produce evidence-backed claims from an Online Boutique Protobuf file, and whether KGE can verify the claims with its existing Protobuf proof, publish them through review, and answer from the graph. Generalization to a new language or framework remains untested. Unattended CLI integration and hard isolation remain separate.

## Execution and authorization

On 28 November 2026 QE used engine `9219daf43c834081a9ad5fa38d24a47f7a321608`, normalized production digest `1222e64300df40323251c2962516e97938791a0553feab40bad3a556dabde606`, comparator v2 at `65d6f4c11ad9db486b590538806ad3f34a79465d`, and the clean Online Boutique source at `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712` and tree `a74a104f4f41aad8d50bbb479c1313f4b08dfbbc`. The only relayed source was the full `protos/demo.proto` blob, 6,155 bytes and SHA-256 `b1f2fa42c0a9305211bf51fba7d8b5832cd3defd7b8855c327ebd5b1f0f86884`. QE matched the received text and citation digest to the pinned Git blob before each relay. Each packet's binding and canonical body hash are recorded in the evidence. [Approved scope](../../../tasks/BENCH-02R-semantic-comparator.md#architect-disposition-and-proposed-one-file-live-pilot)

- Acquisition used fresh projectless **BENCH-02R Online Boutique Acquisition** mapped to `supervised:bench-02r:online-boutique:generation` at `01a22541-5644-7ee2-b12b-3cb1418dced8`. Two turns ran between 22:02:48 EST and 22:03:43 EST.
- Verification used separate projectless **BENCH-02R Online Boutique Verification** mapped to `supervised:bench-02r:online-boutique:verification` at `01a22542-7fec-7781-bfb0-07fd3f641bc0`. Two turns ran between 22:04:04 EST and 22:04:50 EST.
- Both roles explicitly selected `gpt-6.2-sol` with `medium` reasoning. Each first packet had zero excerpts. QE bound each actual chat before the one excerpt relay and checked all four transcripts. No role tool calls or retries were observed. QE supplied the same approved, generic payment objective as relay framing to both roles. The verifier received its own KGE reads and no acquisition drafts, answers, or held-out reference.
- KGE accepted all four exchanges in the 30-minute window. The total relay was 12,310 excerpt bytes. Usage was unknown for all four turns. The 96,000 unreconciled tokens are reserved accounting, and actual token consumption was unavailable.
- Acquisition submitted six declarations and verification returned six independent witnesses. All six witnesses passed source proof and matched their acquisition candidates. Publication before approval returned `APPROVAL_REQUIRED`. A separate local fixture reviewer approved the exact proposal digest, and a separately authorized fixture publisher activated revision `rev:3131c56980905e1831731d8ffd62f227d33988184d77f67b7b31757d089305d2`.

## BENCH-02R score

Comparator v2 scored the unchanged governed publication against the frozen six-fact reference. The local pinned reader rehashed the whole-file citation and the independent line anchors. All six matches used `whole_file_coverage`. Recall was 100% over six comparable facts, with zero missing, incorrect or unresolved facts in that reference. Precision is undefined because the targeted reference leaves the repository predicates open.

- One interface and one operation matched, `hipstershop.PaymentService` and `hipstershop.PaymentService.Charge`.
- Two schemas matched, `ChargeRequest` and `ChargeResponse`.
- Two associations matched, `Charge → ChargeRequest` via `REQUEST_SCHEMA` and `Charge → ChargeResponse` via `RESPONSE_SCHEMA`.
- The published `Money` and `CreditCardInfo` schemas were outside the six-fact reference and remained unscored. Five unresolved deployment predictions remained outside this recall denominator. [Frozen reference](online-boutique-payment-reference.json) · [Historical and offline control](ONLINE-BOUTIQUE-LIVE-PREFLIGHT.md)

## Graph-only GATE-01

The 20-query authorized reader run and supplemental searches and typed traversals pinned to the operation and request schema made zero source reads. Discovery found all four payment semantic concepts and both directed schema links. The reader found zero operation-to-implementation bindings and zero typed `CALLS` or `INVOKES` paths to checkout. The containment control found shared repository membership. The graph lacked a typed path from the payment contract to the affected implementation, consumer, build unit, or deployment component. Existing structural membership and manifest evidence leave those impact conclusions unresolved. Unseeded context remained ambiguous, and seeded context remained partial under its traversal, coverage and context limits.

## Reproduction

The local run artifacts are in `demo-output/ob-live-qe`, including the packet and reply files, guided state, reviewed proposal, publication, `score.json`, and `gate-01-trace.json`. The sanitized evidence includes no source text. From the comparator archive set `GIT_CONFIG_COUNT=0` and `PYTHONPATH=.`, then run the README's `compare.py <published-graph> <frozen-reference> --checkout REPOSITORY_ID=LOCAL_PATH` command with the artifact's graph and pinned checkout. From the engine archive run `python -B <copied-scratch>/gate.py <pinned query_gate.py>` against a fresh copy of the publication scratch directory with an unused trace output path. The script asserts that both snapshot reader entry points remain unused.

The approved grant covered one pilot with the existing subscription. No other source relay, separate API, purchase, persistent change, production edit, GitHub workflow dispatch, or AR05 work occurred. Full public benchmark and impact qualification remain on hold.
