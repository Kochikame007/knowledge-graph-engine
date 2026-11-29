# BENCH-02R · Bounded offline qualification

## Developer candidate

Engine `fa2ceea44bba0aff35b2e18dd411668bdb7dd352` implements `bench-02r-offline/1` through the guided session. The profile digest binds the normalized route identities, extent and normalized content digests, enterprise, repository, source snapshot, registry revision, approved mapping, expiry and distinct role destinations under the `offline:` identifier prefix. The existing profile retains its configuration, limits and pending checkpoint format.

Preflight selects only the approved root API, payment API and checkout Go call routes. Each role sees its current route’s paths and exact approved extents in its packet. The read-only role tool verifies the normalized byte count and SHA-256 of each excerpt before feedback. The profile permits one bounded read exchange and a second tool-free submission per route and role. An unexpected tool, path or extent is rejected before the next execution stage. The pending checkpoint binds the exact packet and persists the reservation before returning a request. Fresh retrieval rechecks current authority, protection and checkout identity.

The complete role request is the serialized `exchange` and `supervisedRequest` object. Local operator status and usage history use the existing guided status surface. The budget counts JSON escaping and envelope bytes in the role request, JSON plan and response. The response file is separately limited by its actual byte count. Source ceilings count only normalized UTF-8 excerpts.

## Frozen fixture and results

- Online Boutique source `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`, tree `a74a104f4f41aad8d50bbb479c1313f4b08dfbbc`, clean before and after. The initial fixture registry SHA-256 was `94b0805ba0556a9ef3c2664e662ec53187f68c7e1ecc8eaadad385d804fa3510`. The independent reference SHA-256 was `70874b3dc2cd3f7426d09ee49bd37cf62daab7c555ef5689db039c995e00c3fd`.
- The fixture mapping for `hipstershop.PaymentService` was proposed and approved under separate identities. Its active registry revision is `25e284a2e06f611b95b4164525dc5562aad64d395c4fde1ceb09b2f6fd7c2f15` and receipt is `approval:25e284a2e06f611b95b4164525dc5562aad64d395c4fde1ceb09b2f6fd7c2f15`.
- The packet-driven scripted roles completed all 12 attempts in one guided session. Each role used two exchanges per route, six exchanges in total and 34,059 excerpt bytes. Root, payment and checkout accounted for 6,155, 11,113 and 16,791 bytes per role. The combined 68,118 bytes met the session ceiling exactly. Reserved capacity was 48,000 tokens per route and role, 144,000 per role and 288,000 combined. One synthetic trusted usage report provided 200 tokens, including its split fields. The other 11 attempts kept 264,000 tokens of unresolved reservations. The runtime had no provider adapter and made zero provider dispatches.
- The largest complete request, plan and response file were 25,453, 1,565 and 2,139 bytes respectively. The last maximum came from checkout verification. Cumulative request, plan and response sizes were 134,951, 9,829 and 16,688 bytes. The [structured record](online-boutique-offline-qualification.json) gives all 12 actual sizes and scope, role and session ledger totals. Complete request and response sizes include every field of the role envelopes.
- Every pending packet was re-retrieved through a fresh guided session object. The replay checks wrong role, destination and scope, stale host state, response replay, disallowed tool and path, changed range, over-size plan and response, expiry, a third-exchange request and revoked pending-destination authority. Those probes assert no source reads and no new attempts. A changed extent digest is tested at the tool boundary before feedback. Synthetic tests also cover changed profile identity or mapping, exact checkpoint request integrity and local resource ceilings.
- Early publication returned `APPROVAL_REQUIRED`. Separate review and publication yielded `rev:1ffc951db3482d2f86dac26723883139e72031b00b2795f2874b28a4fe9369eb`, the exact accepted scripted-control revision. The independent comparator matched all six facts. Graph-only traversal reached the Node handler, checkout caller, both builds and the declared checkout-to-payment Service and workload with both source readers disabled and zero reads. The checkout check independently rehashed six invocation citations, and the separate deployment checklist verified eight assertions and rehashed 20 citations. The reference was loaded only after guarded publication and role execution.
- All 64 focused engine tests and all 20 comparator tests passed on the frozen engine. The archived deterministic and declarative modes each reproduced the historical 79/376 structural matches.
- This is scripted qualification for three routes on one frozen public fixture. Blind acquisition, whole-repository coverage, held-out reuse, provider usage and live egress qualification remain open. All budget and delivery changes are local to this profile. No workflow dispatch or source relay occurred.

## Offline reproduction

Run from the KGE root with Python 3.14 and the retained approved fixture. The evidence archive is local. Use a fresh output directory and set `$py` to the interpreter path if the Windows Store alias takes precedence.

```powershell
$repo = (Get-Location).Path
$scratch = "$repo/demo-output/bench-02r-offline-$([guid]::NewGuid())"
$engine = "$scratch/engine"
$pin = 'fa2ceea44bba0aff35b2e18dd411668bdb7dd352'
$source = "$repo/demo-output/qa-2026-11-28/online-boutique"
$registry = "$repo/demo-output/online-boutique-supervised-qe/deterministic/knowledge/config/scope.json"
$py = 'python'
New-Item -ItemType Directory -Path $engine | Out-Null
git archive --format=tar --output="$scratch/engine.tar" $pin
if ($LASTEXITCODE) { throw 'Engine archive failed' }
tar -xf "$scratch/engine.tar" -C $engine
if ($LASTEXITCODE) { throw 'Engine extraction failed' }
git -C $source rev-parse HEAD 'HEAD^{tree}'
git -C $source status --porcelain
$reports = "$engine/KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding"
$reference = "$reports/bench-02r/online-boutique-payment-reference.json"
Get-FileHash -Algorithm SHA256 -LiteralPath $registry,$reference
$env:GIT_CONFIG_COUNT = '0'
$env:PYTHONPATH = '.;tests/v5'
Push-Location $engine
try {
    & $py -B "$reports/bench-02r/offline_qualification_replay.py" $source $registry $reports $reference |
        Set-Content -Encoding utf8 "$scratch/replay.json"
    if ($LASTEXITCODE) { throw 'Offline replay failed' }
    $tests = @('test_offline_qualification', 'test_supervised_exchange', 'test_adaptive_tools',
               'test_adaptive_guided', 'test_adaptive_v1r', 'test_adaptive_role_contract',
               'test_adaptive_verification', 'test_model_codex', 'test_fixture_qualification')
    & $py -B -m unittest @tests -q
    if ($LASTEXITCODE) { throw 'Focused engine regression failed' }
    & $py -B -m unittest discover -s "$reports/bench-02r" -q
    if ($LASTEXITCODE) { throw 'Comparator regression failed' }
    & $py -B "$reports/bench-02r/replay_archive.py" $source
    if ($LASTEXITCODE) { throw 'Historical parity replay failed' }
} finally {
    Pop-Location
}
```

Compare routes, byte counts, reservations, denied transitions, assertion and citation identities and the published revision. Session ID, timestamps, profile digest and packet digests may vary across separate runs. Within a run each pending packet is exact across retrievals. Independent QE owns acceptance.
