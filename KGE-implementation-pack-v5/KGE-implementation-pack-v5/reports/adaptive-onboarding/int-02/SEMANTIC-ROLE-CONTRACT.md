# INT-02 shared semantic version guidance

**Developer candidate for independent offline QE.** The observed live failure was based on engine `2d841337fac6409d691eb540a68bd6927f9a7463`. The correction starts from `318e61ad65fbcf312aae902fc16617ceeba23620`. [Approved handoff](../../../tasks/INT-02-codex-cli-provider.md#live-gpt-62-sol-disposition-and-semantic-correction-handoff) · [Independent live evidence](CODEX-SOL-LIVE-SMOKE-QE.md)

Both adaptive roles now receive the same version guidance for the declaration and each nested request and response schema reference. The instructions distinguish syntax or dialect markers from explicitly declared contract versions. They use the empty string only for a supported unversioned identity, and direct the role to leave ambiguous or unsupported explicit versions as gaps. The current native source verifier supports unversioned identities and references. Registered proof, canonical identity and exact witness matching continue to use the existing semantic rules. The production change is limited to adaptive request instructions. [Shared adaptive request](../../../../../kge_v5/adaptive.py) · [Native proof](../../../../../kge_v5/source_witness.py)

## Offline verification

- **Exact original replay.** The archive of `2d841337fac6409d691eb540a68bd6927f9a7463` matched the normalized production Python digest `c1f71532fa658f1a65f81294b5e831a9c5631cd4645c8b18a24557fab37edf82`. The replay regenerated all four captured request bodies exactly and rebound the preserved reply plans to a fresh local session. It kept all captured claim versions and evidence references. Six independent witnesses passed source proof. All six acquisition claims were withheld as `NO_INDEPENDENT_WITNESS`. Separate approval and publication passed, with 0 of 10 facts, zero extra facts and zero query-time source reads. Four unknown measurements left 96,000 unreconciled reserved tokens.
- **Mismatch remains withheld.** The same plans on the correction yielded the same rejection reasons, accounting and 0-of-10 result. Across the four regenerated packets, only `instructions` differed from the capture. The corrected production digest is `d04fa54b03df1f29225ba48297ecdefa0d578c0986e6a0d3fe6bbb746aa64879`.
- **Corrected packet-only control.** Both scripted roles learned filenames from their own first packet and derived claims from their own read feedback. The proof passed through two exchanges per role, separate review and publication. The graph matched all 10 expected facts with zero extra facts and a graph-only lookup for `Inventory`. The reference set was used after publication for scoring.
- **Explicit-version control.** In a separate synthetic fixture, both roles read syntax markers alongside explicit versions on a declaration and a schema. The scripted roles identified those explicit versions, including a reference to the versioned schema, as gaps under native proof. The published graph contained only the two supported unversioned facts. Independent negative controls changed the request and response reference versions separately and both returned `SEMANTIC_SIGNATURE_MISMATCH`. The original mismatched replay separately proves that the engine does not coerce versioned and unversioned identities to match.

The successful control uses scripted responses. A further live run requires its own grant. The relay, fixture data and historical QE artifacts stayed offline. No API, purchase, workflow dispatch or source-bearing CLI work occurred.

**Developer results.** All 47 focused tests passed across the adaptive role contract, planning, verification, native source proof, V1R, semantic foundation, supervised exchange and Codex provider modules. The native source proof module also passed after adding the two independent nested mismatch subcases. The full V5 suite was outside this incremental run.

## Reproduction

Use Windows with Python 3.14 and the existing preserved capture at `demo-output/live-sol-qe`. Resolve the paths before changing directories. The script reads the artifacts and creates temporary guided state. It does not mutate the historical session or submit a live request. Use a clean Git archive of `2d841337fac6409d691eb540a68bd6927f9a7463` for the original command. The recorded QE archive, if present, is at `demo-output/ise-fix/p`. Run the second replay and focused suites from the corrected checkout.

```powershell
$env:GIT_CONFIG_COUNT = '0'
$env:PYTHONPATH = '.;tests/v5'
$capture = (Resolve-Path 'demo-output/live-sol-qe').Path
$probe = (Resolve-Path 'KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/int-02/semantic_role_replay.py').Path
$original = (Resolve-Path 'demo-output/ise-fix/p').Path
Push-Location -LiteralPath $original
try { python -B $probe $capture --original } finally { Pop-Location }
python -B $probe $capture
$env:PYTHONPATH = 'tests/v5'
python -B -m unittest test_adaptive_role_contract -v
python -B -m unittest test_adaptive_role_contract test_adaptive_planning test_adaptive_verification test_adaptive_source_witness test_adaptive_v1r test_semantic_foundation test_supervised_exchange test_model_codex -q
```
