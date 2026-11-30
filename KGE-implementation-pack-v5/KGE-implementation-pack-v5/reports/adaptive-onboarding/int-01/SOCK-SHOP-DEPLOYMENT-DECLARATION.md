# INT-01 Sock Shop deployment declaration

The deterministic guided path accepts a trusted deployment declaration enrollment for one repository and exact commit. The source approval and declaration qualification are checked before proof. The enrollment binds the manifest directory tree, sorted member paths and digests, README evidence, namespace and target endpoint. It checks complete tracked membership, regular files, approved full evidence and supported untransformed Kubernetes declarations. The existing namespace, selector and port logic establishes exactly one workload for the enrolled Service endpoint. Source and declaration authority are rechecked before sealing the contribution. An enrolled deterministic run revalidates the declaration instead of reusing a prior proof.

The trusted contribution adds a versioned declaration receipt under the existing deployment proof authority. It projects two repository-owned nodes and the existing `SELECTS_WORKLOAD` edge. Each resource has its own citation. The selection cites every decisive member and the README, so evidence denial can hide selection while leaving independently visible resources. The receipt carries no `CONFIGURED_TARGET`, `DECLARED_IMAGE_OF` or source-to-image association. The established 1.3 and 1.4 graph contracts and RPC proof keep their existing paths.

## Offline reproduction

```powershell
$env:PYTHONPATH='.;tests/v5'
$env:GIT_CONFIG_COUNT='0'
$replay='KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/int-01/deployment_declaration_control.py'
python $replay --pinned demo-output/sock-shop-pinned
foreach ($control in 'missing-member','wrong-digest','malformed','wrong-port','wrong-protocol','duplicate-service','overlap-service','second-workload','overlap-workload','distinct-namespace','irrelevant') {
  python $replay --control $control
  if ($LASTEXITCODE) { throw "Declaration replay failed for $control" }
}
python -m unittest test_deployment_impact test_conditional_http test_native_rpc_dependencies test_reconcile test_local_http_qualification test_offline_qualification
```

The pinned replay uses front-end `52dee656f4423be041619bbb090205f912e00113`, carts `f4e80051668c6a83359c41b03a27baefa590adc8` and microservices-demo `9dff06fae4981921caec6a62393a6ebfce4b3e3f`. The selected tree is `1d3456f042c2c42dad917c2c099ae4bca40e18a9`, comprising 29 manifest members. Publication retains conditional HTTP binding `binding:6b3a465e1972402a36893b00f7fd03eed599a12257808a2c4d285b42c2eaf118` and adds `assert:d1161d0ce0cbdf818209bfc66efcd6a894b5b2e6c554ad6e7d9eb49d9b1f4eb4` from `sock-shop/carts` Service `80/TCP` to Deployment container `carts` targeting port 80. The combined graph is `rev:e20d6dcf91da023ee25c8b55818526a32367e2e10946dac3c8b10936daf46fef`.

The replay confirms separate review and approval, direct unverified submission denial, exact rollback and restoration, rehashing of 30 decisive citations outside queries, individual citation denial and both graph directions. Both query source readers are blocked and count zero calls. Fabricated controls with an incomplete or changed manifest, malformed entry, wrong port, non-TCP protocol, duplicate Service, potentially overlapping Service, second selected workload and potentially overlapping workload withhold selection. A provably distinct namespace and an irrelevant Deployment preserve it. The 42 focused regressions passed on Windows with Python 3.14.

This checkpoint qualifies separate application and deployment declarations in one graph. A graph hop from the caller or handler into a workload requires its own approved proof. Installed images, deployment state and runtime traffic remain unverified. Only trusted offline callbacks ran on the HTTP slice, and there were zero deployment model calls.

## README authority correction

The declaration now requires a literal inline directory link in a supported top-level prose paragraph. An inert occurrence in a comment, fenced or indented code, inline code, escaped syntax, an image or a raw HTML block cannot establish the manifest set. Unsupported link forms withhold the declaration. The visible-link control retains the selection. The comment and fenced-code placements each withhold it and retain the independent HTTP binding. The pinned selection, combined revision, citation denials and rollback replay reproduced unchanged.

Use the same replay with `--control readme-visible`, `--control readme-comment`, and `--control readme-code`. The extra `DeploymentDeclarationAuthorityTests` cases in `test_deployment_impact` exercise alternate inert boundaries, including comments inside fences and tab-indented code.
