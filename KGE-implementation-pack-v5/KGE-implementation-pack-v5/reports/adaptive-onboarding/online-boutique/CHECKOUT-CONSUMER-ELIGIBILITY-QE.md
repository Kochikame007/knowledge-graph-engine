# Independent GATE-01 Go source eligibility review

## Disposition

Recommend holding checkout consumer acceptance at `32bd10a208738f809dbadef05a26847e6c56a092`, directly above `2a23787e6ca2152c3e658f55c9e9ddd38d8f3fd5`. The original test-file defect is closed. The ordinary-source check still treats the compact legacy Go build directive `//+build integration` as an ordinary comment at both proof boundaries.

QE ran from an isolated Git archive with Python 3.12.14 on Windows. The normalized production Python digest was `7a71c4993d27086aabe8fc23ab5ff04ae67c0a7d196a524c6f78e7a61b4d6b76`.

## File eligibility

The unchanged synthetic controls reproduced one projected invocation and one resolved canonical target for ordinary files. Moving either the caller or the generated stub into a `_test.go` file returned `GRPC_CONSUMER_UNPROVED` for both candidates, zero trusted bindings, zero typed edges and zero resolved targets. The independently retained negative-control output was byte-identical to the prior run. Nine additional controls withheld leading-dot and leading-underscore files, indented current and spaced legacy build directives at both boundaries, and a directive-shaped line outside the cited stub excerpts on the full-blob reread.

Go's legacy constraint parser, `go/build/constraint.splitPlusBuild`, accepts the optional space after `//`. The new guard requires at least one space or tab before `+build`. The side-by-side probe adds either `// +build integration` or `//+build integration` as the first line, followed by a blank line. It does this separately for the synthetic caller and generated client. Both spaced cases produced zero bindings and edges. Both compact cases produced two trusted candidate bindings, one typed invocation and one resolved canonical operation under the synthetic approved mapping. Expected behavior is to withhold both legacy spellings at the ordinary source boundary. This is the same check for build directives at the caller, stub header and full stub reread.

All 46 targeted regression tests and 20 comparator tests passed. Platform-specific filename suffixes and full Go build selection remain outside the approved correction.

## Governed Online Boutique replay

The clean source pin was `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`. The registry and reference matched the hashes in the [Developer replay](CHECKOUT-CONSUMER-BINDING.md#reproduction). The governed run preserved the accepted handler revision and reproduced `rev:0e313dd312638bf9c8874d0bd9762aef3a84943d2ffeee221d2f62456495a598`. Early publication was denied, then separate review and activation succeeded. The approved fixture mapping resolved the reference. The same reference without the mapping remained unresolved and unapproved activation returned `ACCESS_DENIED`.

With both snapshot-reader entry points blocked, the incoming path from canonical `PaymentService.Charge` reached the checkout invocation and checkout-owned `(*checkoutService).chargeCard`. The outgoing path resolved to the same operation. The query made zero source reads. All six citations rehashed to the pinned blobs, both schema links and the payment-owned handler assertion were preserved, and all six frozen payment facts matched. Stale, absent, and revoked evidence returned `EVIDENCE_CHANGED`, `EVIDENCE_MISSING`, and `ACCESS_DENIED` before Git access.

## Reproduction

From the archived engine root with `PYTHONPATH=tests/v5;.`, run `demo-output/payeligqe/legacy-build-marker.py` by absolute path. The earlier unchanged probes are in `demo-output/payconsumerqe`. The new structured evidence records both exact placements, all citation hashes and the graph identities. [Structured results](checkout-consumer-eligibility-qe-results.json)

The replay used scripted roles. No Go compilation, application execution, dependency fetching or workflow dispatch occurred. The smoke workflow remains disabled.
