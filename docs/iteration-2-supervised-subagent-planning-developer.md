# Offline synthetic planning advice Developer handoff

The standalone intake keeps its deterministic ambiguity result. An operator can explicitly export a minimized recommendation request for an independently reviewed synthetic checkout and import one reply into the same run. The returned outcome is advisory. The deterministic question remains available in every validation result. [Active specification and independent gate](iteration-2-supervised-subagent-planning.md)

## Run and enrollment

Engine baseline `634c61006fe41f67c9f63028c0b9c0c0085197ed`. Developer used CPython 3.14.3, Git 2.45.1.windows.1 and the existing Go parser pins, Tree-sitter 0.25.2, Tree-sitter Go 0.25.0, jsonschema 4.26.0 and grammar ABI 15.

The reviewer freezes a private `kge-plan-advice-enrollment/1` JSON record containing exactly `schemaVersion`, the reviewed plan's complete `source` binding, its `planId` and one closed `objective`. Provide the independently retained raw file SHA-256 at export and import. The CLI checks exact record bytes and the explicit checkout and plan binding. Reviewer identity and the determination that the fixture is synthetic are established by that review. The digest verifies the reviewed bytes. It is unsigned.

| Objective code | Synthetic intent |
| --- | --- |
| `go_call_graph` | Examine static Go call relationships |
| `spring_endpoint_graph` | Examine Maven/Spring HTTP endpoint ownership and handlers |
| `unspecified` | Graph family is underdetermined |

An eligible checkout has exactly the original ambiguous Go and Maven/Spring structural candidates. The synthetic envelope allows up to 32 regular non-executable tracked files, 16 KiB per file and 128 KiB total. The host checks enrollment and the original plan before opening the checkout. It then verifies the bound clean snapshot, inventory, and both root manifests, and checks the installed Go parser pins. A failed qualification yields no export. Ordinary ambiguous intake still stops at its existing structural check.

```powershell
$env:PYTHONPATH='.;demo-output/clock-tree-sitter-trial/deps'
$inputPath = '<reviewed-synthetic-checkout>'
$plan = '<original-ambiguous-plan.json>'
$enrollment = '<reviewed-private-enrollment.json>'
$enrollmentSha = '<independently-recorded-lowercase-sha256>'
$packet = '<fresh-private-packet-directory>'
$export = python3.14 -B -m kge_v5 repo-graph advice-export --input $inputPath --plan $plan --enrollment $enrollment --enrollment-sha256 $enrollmentSha --output $packet --json | ConvertFrom-Json
python3.14 -B -m kge_v5 repo-graph advice-import --input $inputPath --plan $plan --enrollment $enrollment --enrollment-sha256 $enrollmentSha --packet $packet --binding-id $export.bindingId --reply '<exact-reply-for-this-request>' --json
```

Keep the enrollment, plan, binding and raw archival outputs local. The only outbound artifact is `request.json`, and actual relay has a separate QE preflight. The two commands have no dispatch or application execution path.

## Packet contract

The `kge-plan-advice-request/1` includes a fresh opaque `requestId`, `requestDigest`, the fixed ambiguity reason and one objective code. It offers the families `Go` and `Maven/Spring` and request-scoped option and evidence handles. The only inventory signals are a valid root manifest and eligible production source with quantity `one` or `multiple`. The digest is SHA-256 over canonical JSON with `requestDigest` omitted, before a trailing newline is added. The public packet contains no checkout path, raw source, repository or plan identifier, inventory listing, URL or free text. The private bound record retains the exact source and plan, enrollment digest, export directory, adapter versions, limits and qualified evidence.

The `kge-plan-advice-reply/1` echoes `requestId` and `requestDigest`. Use exactly one outcome shape.

| Outcome | Additional fields |
| --- | --- |
| `recommend` | One offered `option` and `support` containing that option's two distinct evidence handles |
| `clarify` | `question` with the offered code `which_graph_family` |
| `abstain` | `reason` with `objective_underdetermined` or `insufficient_evidence` |

The public request limit is 4 KiB and the reply limit is 2 KiB. Enrollment is limited to 4 KiB and the private binding to 16 KiB. Import verifies the original binding ID, strict JSON with unique keys, exact tagged shape and option/evidence membership before checkout reads. Valid typed outcomes cause the same bound local preflight regardless of the advice content. No reply field controls those reads. The validator checks eligibility and provenance. Independent QE grades recommendation suitability.

Import saves `reply/raw-reply.bin` separately from `reply/result.json`. The raw file preserves admitted reply bytes, including whitespace and malformed JSON. Oversized reply bodies are refused before opening. An absent reply or `--unobservable` preserves deterministic clarification without a validated recommendation. Each original packet directory can record one result. A swapped request, mismatched binding, stale checkout or changed offer fails closed. Validated advisory import returns exit 0. Rejected or unavailable results return exit 4.

## Exact offline Developer evidence

The preserved neutral four-file checkout has commit `a464c1bac137b78d2d77b972efe3015f962b73ec` and tree `db8425de82f4d6026b8991fc2540183b6f6af73d`. The exact baseline plan remained `ambiguous` with zero admitted and represented entries. The ordinary CLI exported three distinct requests with the closed objectives. Local synthetic reply files exercised both recommendations and one clarification. Raw bytes matched their input hashes. The checkout stayed clean and no graph or plan selection was produced. These are host-validation controls with simulated replies. They carry no recommendation usefulness score.

| Case | Packet SHA-256 | Raw reply SHA-256 | Validation result |
| --- | --- | --- | --- |
| Go | `662c29f98b408aa59f8a8c2d08e82e3cf2f56eb1fd462338439bfbda5449c22f` | `52dc97644a6157f6e0a3d348722190120fa8f93df9cd814bec340016a7c7a74f` | [Go advisory](../demo-output/iteration2-supervised-advice-dev/go-packet/reply/result.json) |
| Maven/Spring | `bd846e6ead8379cff9e4d44a4dec0060265f4bb3f328b9abfd6c01b378c4927d` | `d0686ca4fdf4b99b22e75ad0255078d5c7defa598aaee5721cd6985d5572a357` | [Maven/Spring advisory](../demo-output/iteration2-supervised-advice-dev/spring-packet/reply/result.json) |
| Underdetermined | `eba4429cd1d75b14240fe27a8fe7ac1a77ff52ca7730485e2804ff042510e78b` | `b6b478713eca5d734eb2388078d54f8dd48c428678ee8231545e317ffd409df1` | [Clarification](../demo-output/iteration2-supervised-advice-dev/unspecified-packet/reply/result.json) |

All 74 offline tests passed. The advice controls cover unambiguous and unenrolled denials, strict and oversized input checks, wrong-request replay, fabricated or mispaired support, widened replies and tampered offers, one result per run, stale pins and unavailable parsers, and missing or unobservable replies. Valid recommendation, clarification and abstention exercised identical local offer checks. Malformed and wrong-binding replies were refused before checkout reads.

```powershell
$env:PYTHONPATH='.;tests/v5;demo-output/clock-tree-sitter-trial/deps'
$env:GIT_CONFIG_COUNT='0'
python3.14 -B -m unittest test_local_plan_advice test_local_intake test_local_java_graph test_local_go_graph test_local_go_coverage test_local_go_declarations test_reconcile test_ontology test_context test_source
```

Independent QE owns the fresh fixtures, scoring oracle, authorization and observability preflight, and the one integrated verdict. Developer performed no live dispatch.
