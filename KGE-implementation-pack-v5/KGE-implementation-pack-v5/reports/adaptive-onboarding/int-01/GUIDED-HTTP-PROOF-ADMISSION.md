# INT-01 guided HTTP proof admission

The offline profile enrolls one caller and one provider pin in an enterprise. It binds the acquisition and verification role identities and their separate `offline:` destinations to an exact manifest of paths, line ranges, byte lengths and content digests. The guided preflight checks the manifest before either role runs. Each role receives only the enrolled paths and excerpts. Each independently submits the POST method, raw caller path, service key and its own observation locators. The verifier packet omits the generation objective and response.

KGE re-authorizes both destinations, re-reads approved immutable Git blobs and checks the witness locators against the enrolled excerpts. The caller proof covers the declared Node entry point, applicable CommonJS resolution, Express mount and POST declaration, explicit HTTP client call and supported default authority. The proof records the decisive source files and callback range. The provider starts from the deterministic Spring proof on its own pin and checks uniqueness within the bounded supported Java annotation inventory. Guided ingestion seals each side separately through the existing extraction authority. Reconciliation requires the matching enrollment, approved mapping and exact conditional 1.4 proof before governed publication.

## Offline replay

Run from the repository root with the accepted clean public checkouts under `demo-output/sock-shop-pinned`. The caller pin is front-end `52dee656f4423be041619bbb090205f912e00113`. The provider pin is carts `f4e80051668c6a83359c41b03a27baefa590adc8`. The replay uses a disposable KGE workspace, separate registry proposal and reviewer actors, ordinary guided sessions and governed review, approval and publication. The fabricated fixture has unrelated repository, module, authority and Java symbol names. The replay does not use the independent benchmark reference.

```powershell
$env:PYTHONPATH='.;tests/v5'
$env:GIT_CONFIG_COUNT='0'
$replay='KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/int-01/guided_http_control.py'
python $replay --pinned demo-output/sock-shop-pinned
python $replay
foreach ($control in 'outside','range','malformed','digest','roles','authority','mapping','ambiguity','missing','resolution','waterfall') {
  python $replay --control $control
  if ($LASTEXITCODE) { throw "Replay failed for $control" }
}
python -m unittest test_adaptive_planning test_adaptive_guided test_ollama_role_budget test_conditional_http test_source test_node_http_proof test_node_grpc_proof test_offline_qualification
```

Each positive publishes one conditional binding after four scripted calls, two per role. The pinned Sock Shop binding is `binding:6b3a465e1972402a36893b00f7fd03eed599a12257808a2c4d285b42c2eaf118`, matching the previous static qualification, at revision `rev:dc2a04bbfc88d7287ccb98d8fbd0860791d7975474f0e43bce8535e615ffd604`. Both positives traverse `INVOKES` and `HANDLED_BY` forward and backward with opt-in, withhold the conditional path by default, and remove the trace when any binding citation is denied. Both query source readers are replaced with failing stubs and record zero calls.

The controls exercise outside-manifest reads, altered ranges, malformed locators, stale preflight digests, role disagreement, unsupported default authority, incorrect mapping, multiple possible Spring POST declarations, a missing independent witness, a CommonJS resolution competitor and an unsupported waterfall array. No control publishes a conditional binding. Stale digest fails preflight with zero role calls. The bad read controls stop after the first scripted request without sending excerpts to the role.

All 62 focused regression tests passed on Windows with Python 3.14. The existing source redirection test requires permission to create its temporary Windows junction. The restricted test run was blocked at junction creation. The full rerun with temporary junction creation available passed, including the source redirection assertion.

## Qualification limits

The CommonJS subset assumes ordinary loader behavior and the declared contracts of installed libraries. It withholds unsupported module and route shapes. The proof covers source declarations under the stated default authority condition. It does not establish installed dependency behavior, transitive side effects, application reachability, runtime override values, actual request segment values or deployment. Full proof blobs are read only by KGE under approved source scope. Role callbacks receive manifest excerpts alone.

This replay uses trusted local scripted roles. Live provider admission and real-source transport isolation remain separate prerequisites. Deployment composition and wider adaptive profile accounting are follow-on tasks.
