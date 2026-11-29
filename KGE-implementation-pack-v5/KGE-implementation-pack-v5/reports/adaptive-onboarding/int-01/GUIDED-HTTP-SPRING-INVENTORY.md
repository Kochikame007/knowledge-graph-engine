# INT-01 guided HTTP Spring inventory correction

At `c0858e992e201792bf59d154db16d08d303621fd`, QE's ordinary fixture withheld the binding. The otherwise identical competitor written `@ RequestMapping` published one. The first divergent stage was the provider uniqueness inventory. Its raw-text pattern missed valid trivia between the annotation marker and name, while its masking left string bodies available for false annotation matches.

The guided provider now counts annotations over Java tokens. Comments and whitespace are trivia. Strings, character literals and text blocks remain opaque tokens. The inventory reads qualified names and supported Spring arguments across token boundaries. It requires the applicable Spring annotation and method authority when classifying a route, and withholds on ambiguous names, unresolved or unsupported mapping forms and source-defined composed annotations. The existing native Spring proof still supplies the selected candidate and its declaration evidence. Approved Java inventory bounds, citation checks and publication authority are unchanged.

The bounded proof evaluates declarations in the approved Java snapshot. It does not resolve custom annotations inside dependencies or establish dynamically registered or deployed routes. Unsupported Java Unicode escapes and ambiguous route forms withhold uniqueness.

## Offline reproduction

Run at the candidate from the repository root. The positive uses front-end pin `52dee656f4423be041619bbb090205f912e00113` and carts pin `f4e80051668c6a83359c41b03a27baefa590adc8` from the accepted local checkouts.

```powershell
$env:PYTHONPATH='.;tests/v5'
$env:GIT_CONFIG_COUNT='0'
$replay='KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/int-01/guided_http_control.py'
python $replay --pinned demo-output/sock-shop-pinned
python $replay
foreach ($control in 'ambiguity','ambiguity-spaced','ambiguity-commented','inventory-uncertain','inventory-get','inventory-inert') {
  python $replay --control $control
  if ($LASTEXITCODE) { throw "Replay failed for $control" }
}
python -m unittest test_extraction test_adaptive_planning test_adaptive_guided test_ollama_role_budget test_conditional_http test_node_http_proof test_node_grpc_proof test_offline_qualification
```

The ordinary, spaced and fully qualified commented POST competitors withhold the binding. The mixed-method array also withholds it. The commented GET and inert comment, string, character and text block controls preserve the binding. The pinned replay preserves revision `rev:dc2a04bbfc88d7287ccb98d8fbd0860791d7975474f0e43bce8535e615ffd604` and binding `binding:6b3a465e1972402a36893b00f7fd03eed599a12257808a2c4d285b42c2eaf118`, with citation denial preserved and zero calls to either query source reader. The replays use local scripted role callbacks through normal governed publication. No inference, application execution, source relay or workflow dispatch occurred.

All 82 focused tests passed on Windows with Python 3.14. The original QE spaced fixture also produced zero bindings with its expectation updated in memory from publication to withholding. The QE fixture file was unchanged.
