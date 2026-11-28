# Online Boutique standalone KGE validation

## Result

KGE completed guided onboarding, static extraction, independent approval and publication from an empty knowledge workspace. It detected seven manifest-based module candidates and produced useful dependency and delivery records. The canonical graph contained one repository, zero Application and Module records, zero API entry points, zero call edges and zero deployment nodes. The run validates the governed workflow and sampled engineering extraction. It leaves autonomous application structure and the service topology unproven.

The Git source was pinned to `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`. The engine ran on Windows x64 with Python 3.14.3 from branch `feature/kge-v5-t14`, Git base `2b8ee3adc250e9196bd4d9b857e901e4139f2a60`, and working-tree Python source digest `25e91d6a76e53732d7a483911f66cf3710f1e534043bd529f1adb21741b782ee`. The engine source digest was checked across phases. Source acquisition and validation artifacts were the only changes made for this experiment. The repository was inspected statically, with no source execution or deployment. [Pinned source](https://github.com/GoogleCloudPlatform/microservices-demo/tree/c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712) · [Machine-readable workflow](workflow.json)

## Questions, decisions and provenance

1. The first guided command received only the URL and the objective “Generate application knowledge.” The CLI used structured headless output to preserve every response. KGE returned one onboarding question, `mode`. The simulated user chose `deterministic`. KGE requested no app code, application, module, hierarchy, service inventory or technical mapping.
2. Preflight before that answer returned `NEEDS_INPUT` for mode and `SOURCE_SCOPE_REQUIRED` for the repository. After the answer, the source-approval requirement remained. There was no generated technical content at either checkpoint.
3. The CLI proposed one repository entry with a URL-derived ID and repository ownership. The test reviewer approved the registry record. The development agent supplied isolated host/workspace paths and four test principals, resolved the public Git default branch to an exact SHA, requested and reviewed that pin, fetched it after approval and bound the clean checkout to the original URL. This is operator work. KGE did not obtain the checkout or choose the Git ref. Preflight with the approved pin and before binding returned `SOURCE_NOT_FOUND` and `SOURCE_SCOPE_REQUIRED`.
4. With the binding present, KGE returned `PASS` for the source and issued a ready plan. The operator confirmed the exact plan digest. A publication attempt before graph approval failed with `APPROVAL_REQUIRED`. A different test identity reviewed and approved the proposal digest, then the publisher activated it. All identities were scoped to the isolated benchmark.
5. Context retrieval returned two choices for the build/dependency question and two for the service/workload question. The simulated user selected the first build choice, the Kustomize CI job. The complete option lists and actual response are in the transcript.

No application definitions, services, modules, ownership maps, API relationships or graph records were supplied to KGE. The independent evaluator's source observations were used only for scoring. The deterministic run had no model-inferred assertions and issued no model calls. [Full CLI transcript](transcript.json) · [Independent check](independent-score.json)

## Detected technologies, readiness and plan

KGE enumerated 362 eligible inventory files from 364 tracked files, with two excluded and no truncation. Its seven module candidates were:

- **Gradle:** `src/adservice`.
- **Go:** `src/checkoutservice`, `src/frontend`, `src/productcatalogservice`, and `src/shippingservice`.
- **npm:** `src/currencyservice` and `src/paymentservice`.

The independent source census found 12 component directories. The five absent candidates were cart, email, load generator, recommendation and shopping assistant. Those directories contain .NET or Python sources. Source files also establish Node.js, Java, Go, Protobuf/gRPC, Kubernetes manifests and Terraform. The graph's Terraform, Kustomize and Helm CI names describe workflow declarations. They provide no parsed Terraform, Kustomize or Helm infrastructure topology. [Independent source census](independent-score.json)

KGE proposed a repository-level plan with one `INITIAL` job, no application ownership or module mappings, deterministic mode, a default 500-file cap and a 30-second configured timeout. The plan listed its 12 registered adapter versions. Static file matching produced npm package/build data and GitHub Actions delivery data. The API category inspected 15 files and recognized zero constructs. The coverage report recorded 26 inspected files, 338 unresolved files, no budget omissions, and `NO_ADAPTER` plus `UNSUPPORTED_WORKFLOW_YAML`. Inspected and unresolved counts can overlap for partially parsed files. Discovery recognized Go and Gradle manifest paths without producing Go or Gradle build facts. The plan did not turn its candidate inventory into a module approval proposal or offer a richer strategy when the application objective exceeded static coverage. [Plan and coverage](workflow.json)

## Generated and independently checked knowledge

The published revision is `rev:08a9a53463fdeb8afa9f88f4b809ce16e1e6b8f6b7ff4668209da1cf38389839`. It contains 36 concepts, 36 assertions, 9 evidence records and 67 engineering declarations. Concepts comprise the repository, 2 build definitions, 17 dependency packages, 7 pipelines, 8 jobs and 1 artifact. Assertions include 17 declared dependency edges, 15 delivery edges, 2 build links, 1 artifact edge and 1 job prerequisite. All 36 assertions reference existing evidence. The engine generated a deterministic extraction receipt. Its separate model-verification audit was empty because semantic verification roles were not invoked.

The independent scorer matched all seven selected positive facts, including both npm build definitions, both declarations of `@grpc/grpc-js`, and three CI workflow names. Of nine evidence digests, seven matched normalized pinned Git blob text directly. The other two matched after independently reproducing the redaction of a workflow `id-token` permission value. That permission is a policy setting, so this is a redaction false positive and a reproducibility limitation. These are sampled source confirmations and evidence-integrity checks, not confirmation of every assertion's semantics or of workflow execution. [Published graph](published-graph.json) · [Independent score and evidence digests](independent-score.json)

The independent source census found nine Protobuf service declarations with 15 RPC methods, and 12 Deployment objects in the release manifest. Four observed checkout call sites target cart, payment, shipping and email. The frontend source also declares a POST checkout route under its configured base. None of those sampled application paths, RPC calls or deployments appeared in the graph. KGE reported zero unresolved references and zero bindings because it did not produce the underlying calls or target records. The independent counts are about the exact source files, not running services. [Protobuf declarations](https://github.com/GoogleCloudPlatform/microservices-demo/blob/c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712/protos/demo.proto) · [Checkout call sites](https://github.com/GoogleCloudPlatform/microservices-demo/blob/c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712/src/checkoutservice/main.go#L325-L389) · [Frontend routes](https://github.com/GoogleCloudPlatform/microservices-demo/blob/c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712/src/frontend/main.go#L150-L163) · [Release deployment declarations](https://github.com/GoogleCloudPlatform/microservices-demo/blob/c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712/release/kubernetes-manifests.yaml)

## Projection and retrieval

The repository projection had no hierarchical children, no exact dependency paths and no aggregate dependency summaries. Its engineering panel returned 20 records on the first page with a continuation. The generated explorer exposes the actual published projection. [Offline graph explorer](explorer.html)

- “Generate application knowledge” and “How does checkout invoke payment and shipping?” both returned `blocked / objective_unsupported`.
- “What dependencies and build definitions are declared?” returned two CI choices. Selecting the Kustomize CI job returned 14 concepts, 14 assertions and 8 evidence records under traversal and byte limits. The answer was useful for build context, but its ranking initially favored CI over the two build definitions.
- “What services and deployment workloads are present?” returned two CI choices about deployment rather than matching observed workload concepts. The response remained ambiguous.
- “Show the declaration of @grpc/grpc-js” returned `objective_unsupported`, even though the dependency exists in the published graph. This exposes a retrieval defect separate from extraction.

The timed CLI commands totaled **17.758 seconds across 28 calls**. The ready preflight took 0.744 seconds, generation and staging took 8.781 seconds, and final publication took 0.739 seconds. Host fetch and checkout took 1.179 seconds separately. The CLI total excludes operator think time, source scoring and the local copy of the checkout. Model calls, input tokens and output tokens were all **zero**. [Timed transcript](transcript.json)

## Remediation recommendations

1. Present evidence-backed module proposals after preflight, including their source paths, confidence and unclassified manifests. Let the operator explicitly approve, edit or decline them before generation. Keep repository and technical identities stable across later organizational assignments.
2. Add bounded static Go, Protobuf/gRPC, Kubernetes and build manifest extraction. Start by proving an RPC definition, its caller, its configuration-based destination and the declared workload. Keep generated stubs, unresolved targets, deployment declarations and runtime claims distinct. Add .NET project and Python requirements inventory coverage for this fixture.
3. Separate readiness to run from readiness to satisfy the objective. Carry missing capabilities and unsupported reference classes into plan review and context results. Score zero captured relationships separately from zero unresolved captured relationships.
4. Make exact package matching and evidence-aware application ranking deterministic. Route build questions to build and dependency records. Return unsupported service or workload objectives when the graph has no corresponding evidence. Give evidence digests an explicit redaction provenance and preserve nonsecret CI permission meanings.

## Proposed cross-repository experiment

Start a new empty workspace with only the Apache Fineract and Mifos X Web App URLs and a request to explain how the web app calls Fineract and how an operator can navigate those facts. Confirm one compatible tagged pair from the projects' published release guidance. Use public checkouts and approved static source scopes. Keep independent expectations for selected client, loan and authentication paths outside the engine's input. [Apache Fineract](https://github.com/apache/fineract) · [Mifos X Web App and compatibility guidance](https://github.com/openMF/web-app)

1. Ingest Fineract and Mifos separately. Record the prompts, automatically proposed structure, defaults, per-repo fingerprints, source facts and unresolved references. Publish both orders in separate workspaces. Hold the source pins, adapter versions and policy fixed.
2. Examine the reported consumer-to-provider bindings. Approve only mappings whose source evidence and release compatibility have been independently checked. Score matched paths and methods, evidence digests, unresolved routes and all unsupported constructs. Include an incompatible or missing provider as a negative control.
3. Add a fictional business app code, two Journeys and separate Discoveries only after the standalone technical facts are published. Compare IDs, evidence digests, staging actions, membership changes and permissions. Measure whether adding or removing membership preserves technical facts without source or model calls. Change one approved source pin and measure whether incremental processing stays scoped. No private financial data or live system access is needed.

## Reproduction and evidence files

Run `run_validation.py` from the engine root with a fresh temporary run directory and a fresh results directory. Use `start`, then `approve --pin <sha>`, then `run --checkout <clean-checkout>`, or use `context` for the follow-ups. The run directory contains test principal material. The results directory contains the transcript, workflow record, canonical graph and explorer. Run `score_source.py <checkout> <results>` separately to repeat the independent scoring.
