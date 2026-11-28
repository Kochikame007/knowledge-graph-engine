# AR04-V1 Adaptive Knowledge Acquisition

The implementation starts on `feature/kge-v5-ar04-v1` at merged C3 commit `48f550bcb7709d18829447b3f6ec704441f8d86d`. C3 implementation commit `4e4963cd502e5b6f98df31b31932e9f643be2326` is in its ancestry. The normalized production Python digest is `977ca8083acea88846800984de771d1388081294f8993c4ace68edacc23945a0`. The handoff SHA-256 is `e988963af4188b708e65615ac36acdb77ca7f02fd65fc630f107991167c52d56`. The initial checkout had no tracked changes. The pre-existing `reports.zip`, `architecture.svg` and `composability.png` remain outside the task.

Baseline on Windows x64 with Python 3.14.3 passed all 154 tests in 418.978 seconds using `python -B -m unittest discover -s tests/v5 -q`. There were zero failures, errors and skips.

## Architecture extension points

- `source.py` and `evidence.py` own local source authorization, revision pins, portable locators, redaction, model egress and evidence verification. Investigation operations use these boundaries for metadata and content.
- `mechanism_catalog.py`, `extraction.py`, `correlation.py` and `observations.py` own registered declaration and correlation contracts. The audit retains 256 records, while the live correlation set has its own processing limit. A replay checks the original attested extraction and the registered mechanisms, then retrieves only the requested exact observation.
- `ingestion_plan.py` owns reviewed requirements, scope-specific support assessments and publication coverage. Adaptive investigation is scoped to reviewed requirements and records progress independently of semantic sufficiency.
- `agents.py` and `execution.py` provide trusted role configuration, transport and bounded calls. An adaptive planner proposes actions through a separate validated request contract.
- `semantic.py`, `verification.py` and `reconcile.py` own typed candidate interpretation, witness receipts, contribution reconciliation, shared ownership and provider mappings. Adaptive source observations and candidate outcomes use these contracts.
- `lifecycle.py`, `runtime.py`, `queue.py`, `__main__.py` and `publication.py` own interactive intake, whole-scope preflight, job recovery and independent publication. Adaptive execution uses the existing guided session state and repository contribution path.

## Checkpoints

1. V1-A. Authorized, bounded investigation tools and exact observation replay.
2. V1-B. Requirement-scoped strategies, validated declarative plans and bounded feedback-driven execution.
3. V1-C. Typed semantic candidates, trusted verifier selection and independent evidence binding.
4. V1-D. Guided lifecycle integration, restart validation and unfamiliar-framework qualification.

## V1-A investigation contract

The versioned contract accepts a tool name and a JSON argument object. A trusted host supplies the `SnapshotReader`, optional component root, destination, budgets and attested extraction. Tool inputs cannot supply any of those authorities. `list` returns bounded pages of visible paths. `metadata` reports tracked file size. `read` takes a bounded line range. `search` uses a literal, one authorized file and a line continuation. Optional whole-token matching narrows textual declaration or reference searches. Results carry no claim about syntax, binding or completeness. `observation` retrieves a retained attested record or attempts replay by exact identity. `verified` returns the bounded established-knowledge summary selected by a trusted caller. `require-source` can request separately governed acquisition of a missing path. It cannot change the current scope.

Source-derived text is marked `UNTRUSTED_SOURCE`. Paths, source text and observations pass model-egress authorization before delivery to a configured destination. No tool accepts URLs, shell commands, local absolute paths or executable instructions. A read or search produces existing `ev:` source evidence. Page continuations are valid only inside the existing authorized tool scope. All results distinguish success, unavailability and unsupported format. Policy failures and exhausted budgets fail before further reads.

Replay requires an exact repository, source snapshot and registry revision match. Opt-in extraction receipts bind the input selection, mechanism fingerprint and the digest of the bounded live observation set. The rerun uses current redaction and must reproduce the attested output before returning a record and its original provenance. Replay uses the same read and byte budgets as other investigation operations. Older receipts may support retained records. Replay outside retention requires repository scope because registered correlation may depend on sibling paths. Records outside both retention and replay support are unavailable.

V1-A passed 22 Windows tests covering source, evidence, observation volume and adaptive tools in 22.979 seconds. The final four adaptive tool tests also passed in 5.549 seconds after strengthening the replay fixture to detect a different omitted observation despite an unchanged registration identity. Tests exercised malformed plans and out-of-scope paths, revoked read and model egress authority, literal-only search, untrusted output, source read limits, a changed pin and exact reconstruction of observation 260. Commands used `PYTHONPATH=tests/v5` and `python -B -m unittest test_adaptive_tools test_source test_evidence test_observation_volume -q` or `python -B -m unittest test_adaptive_tools -q`. The production source digest is `647d16546850a891d0da7ccd111330bde1d4352b952bf97b9580d8cb9f4eafda`.

## V1-B declarative planning

AR02's scoped requirement assessments supply the inputs for strategy selection. Selection distinguishes verified reuse, applicable deterministic mechanisms, generic source investigation, model assistance, additional source and deferral. Partial support in a scope can lead to investigation. The planner receives only the current requirement, tool schemas, remaining call budgets and feedback marked as untrusted source data.

The executor binds every plan to the requirement, validates every proposed action before dispatch and canonicalizes default arguments for deduplication. The model can continue investigation, submit candidates for review, defer or report unsupported interpretation. An additional-source request stops the scope and is advisory. A missing path in a complete scoped inventory is unobserved. A path beyond the approved component or incomplete inventory requires a scope review.

The executor enforces iteration, call, source read, source byte, payload, candidate and deadline limits. A trusted transport can report tokens, which are accounted after a response. The scripted transport reported 36 tokens across three calls and two source reads. Live source operations share a deadline checked between operations. Provider timeouts are handled by the host invocation boundary, and individual Git processes use the source reader's existing timeouts. The checkpoint reserves calls, tool operations and source reads before dispatch. A resumed run restores bounded feedback and counters and checks its bound configuration. An in-flight read without a saved result remains interrupted.

The 16-test Windows suite passed in 9.748 seconds using `PYTHONPATH=tests/v5` and `python -B -m unittest test_adaptive_planning test_adaptive_tools test_ingestion_plan -q`. Cases included adaptive replan from declaration to registration, malicious source text, unknown tools, an invalid action later in a plan, unauthorized sibling access, duplicate operations, source and token limits, separate source review, interrupted execution and stale configuration. The production source digest is `f1b6ce00d0c351d19ca2974f1d8904b6e0aba8c9e49bd82b4e2fc7355ab879b3`.

## V1-C independent semantic verification

Source reads and literal matches now expose stable C1 observation IDs. Trusted investigation can read a complete bounded artifact or an exact line range. Candidate IDs must come from tool outcomes in the same requirement scope. The host restricts submitted kinds by the existing acquisition category and typed semantic contract. Fabricated observations, unsupported kinds, invalid attributes and inadequate evidence remain visible as unresolved outcomes.

The host selects the registered `static-registration` verifier. The verified capability declaration is derived from the same registration as the invoked code. The verifier independently reads pinned and authorized citations through the semantic review, receiving source documents without the planner's candidates. It validates explicit, committed `kge-static-registration/1` declarations. A binding must name a declared local operation or external reference and match the exact source path, line range and digest in the registration. The registered artifact establishes the static binding. Identical source text at another occurrence provides insufficient evidence. Existing C2/C3 semantic receipts, ontology projection and contribution contracts remain the publication inputs.

The registered strategy verifies explicit static registration evidence. Interpretations that require arbitrary execution, framework-specific runtime semantics, lexical similarity alone or a missing declaration remain unsupported or insufficient. The host's enriched review packet retains the exact observations required for review within the existing bounded observation audit. Replay runs against the original attested extraction. This strategy has no authority over cross-repository provider mappings or publication.

The focused Windows suite passed 21 tests in 62.936 seconds with `PYTHONPATH=tests/v5` and `python -B -m unittest test_adaptive_verification test_adaptive_planning test_adaptive_tools test_semantic_foundation test_evidence test_shared_ownership -q`. It exercised exact binding, a misleading identical source line, fabricated observation references, unsupported kinds, an unregistered verifier, a planner using the verifier identity and stale source evidence. The production source digest is `70a0bdd2017855ba9cf37de574efe3ce79f6edf2ab92a4719927dfa504f55da0`.
