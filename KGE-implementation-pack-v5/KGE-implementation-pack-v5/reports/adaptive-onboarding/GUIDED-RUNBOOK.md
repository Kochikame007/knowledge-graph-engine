# Guided lifecycle runbook

Use a host configuration owned by the deployment and install Git and Python. Store operational state outside the existing knowledge workspace. The guided commands use the same registry, source approval, evidence verification, reconciliation and publication as the explicit CLI. The deployment provides each principal's access token through its protected environment.

## One repository

In each invocation, include the host's `--workspace` and `--host-config` before the subcommand. Use `--json` or `--non-interactive` on intake for machine execution. Start and preview registration as the operator.

```text
python -m kge_v5 --workspace <knowledge> --host-config <host> --json guide start --source <absolute-checkout-path> --mode deterministic
python -m kge_v5 --workspace <knowledge> --host-config <host> --json guide registry <session>
```

A manifest can supply the same input. Include the registered `repositoryId` for an existing local checkout, especially when starting a separate session or relocating it. A labeled Markdown or text file can supply proposed intake, including a source on each `Source` line, `Objective`, `Mode`, `Profile`, `Credential Profile` and inline JSON `Registry` mappings. Use `guide resume <session> --manifest <file>` to fill missing fields. An authorized document read is required. Recognized sensitive input is rejected. Credential references name host-managed profiles. A registry delta, if any, requires a separate principal to review the requested digest and run `registry approve <request> <digest>`.

An approved HTTPS origin can be supplied as the source location. An authorized host operator must first obtain the exact clean checkout and bind it with `scope bind <repo> <absolute-path> --expected-origin <https-origin>`. Local sources use the same bind command without the origin. Each pin then requires `scope propose <repo> <commit>`, independent review, and `scope approve <request> <digest>`. Use the resulting approval IDs in preflight.

```text
guide preflight <session> <source-approval> [additional-source-approvals]
guide run <session> <plan-digest>
guide status <session>
```

One invocation stages one job, and the final job returns the review proposal. Running again after a retryable failure uses the same reviewed plan and preserves completed work. Each job allows three attempts. `guide cancel <session>` closes an intake or running session, including a late uncommitted job result. A staged review proposal can be stopped by authorized `knowledge reject <proposal>`. A changed binding, pin, base or host grant invalidates the previously confirmed plan. Use the new plan only after reviewing its output.

Review the full proposed source set and coverage using `knowledge review <proposal>`. A different principal runs `knowledge approve <proposal> <digest>` and a publisher with the required source permissions runs `knowledge publish <proposal>`. Approve exact base and scope even when staging completed or recommendations appear plausible.

## Multiple repositories and objectives

Set `sourceMode` to `PREFIX_DISCOVERY` for prefix onboarding. Use `guide discover <session> <app-code>` with an approved inventory provider and organization rule. Select exact candidate HTTPS URLs in a resumed manifest. The registry preview carries their stable provider identity, and each selected pin still requires its own source approval. Use `acceptIncompleteInventory` for an explicitly limited subset of an incomplete scan. Combined mode needs a configured profile, separate generation and verification roles, and authorized egress on every selected repository and commit. Deterministic mode runs without models.

```text
context objective repo:example "Find the code and evidence for the eligibility operation"
context objective repo:example "Find the eligibility operation" --seed <concept-id>
context request-scope repo:example coverage
```

The objective resolver uses published, authorized data and bounded lexical selection and traversal. It returns clarification choices, evidence and coverage when it can, or a typed reason for an incomplete answer. A scoped update is an intake request. An accepted graph changes through the separate review workflow.

## Reproduce the first G07 public check

Use a read-only clean full checkout of [Spring PetClinic REST](https://github.com/spring-petclinic/spring-petclinic-rest) pinned to `3c1dadd3bcc6a1f2280382244d3681e6a23802a1` and keep its `origin` set to the HTTPS URL with the `.git` suffix. From the engine root, run the [validation script](validate_petclinic_rest.py) with that checkout path and an output path for the JSON results. The script creates distinct local principals and an isolated workspace, derives expected facts from the pinned Git blobs before running the CLI, and executes no source code or model calls. The [Windows results](g07-petclinic-rest-windows.json) identify the unsupported patterns and measured coverage.

## Reproduce the paired and monorepo checks

From the engine root, use full clean checkouts of the exact pinned origins in the result artifacts. The pair run publishes both orders, then uses separate test principals to approve the scoped provider mapping and organizational membership. The monorepo runs approve explicit technical ownership derived from the pinned build layout. Each writes a structured report.

```text
python -B <report-dir>/validate_petclinic_pair.py <rest> <angular> <output.json> --approve-mapping
python -B <report-dir>/validate_public_monorepo.py microservices <checkout> <output.json>
python -B <report-dir>/validate_public_monorepo.py fastapi <checkout> <output.json>
```

[REST remediation rerun](g07-petclinic-rest-openapi-windows.json) · [Paired evidence](g07-petclinic-pair-angular-http-windows.json) · [Microservices evidence](g07-microservices-windows.json) · [FastAPI evidence](g07-fastapi-windows.json)
