# Aster unfamiliar-framework fixture

Aster is a synthetic fixture. In its source vocabulary, `PORT` names a provider declaration, `CONNECT` names a consumer entry and `load <path> for <name>` selects the deployment registration artifact. Runtime routing is represented by the selected committed registration data and references exact source locations. None of these forms has a registered Aster extractor. Aster source is never executed by the engine.

The independent expected result is one `Quote` interface and its `amount` operation, implemented by `resolve_total` at line 2 of `service.aster`. Line 3 has identical source text and no registration. The consumer invokes the published operation from line 2 of `client.aster` through the approved `quote-live` mapping. The approved `quote-ambiguous` mapping names two different repositories and leaves that reference unresolved. The provider's speculative construct has no supported semantics. The optional `.catalog` source is absent on both pinned sources.

The scripted planner follows the declaration name into `boot.aster`, then follows its registration path and reads the exact implementation or call location. The general static registration verifier independently checks the declared contract and location. Assertions are about the source registration. The fixture supplies no runtime observations or completeness proof.
