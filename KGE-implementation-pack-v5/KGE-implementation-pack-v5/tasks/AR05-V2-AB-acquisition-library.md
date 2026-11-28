# AR05-V2-A/B governed acquisition capabilities

The feature branch starts from merged V1R `725d9660156ec9136dae7c70db4f2cd19d8009ab`, which contains implementation commit `3b4e15bc7f5f2a77a3a98a74336f543aa144ee81`. The verified starting production digest is `547fa833b3fe0a8402b09531feedcb2a7009344bb63fb7cceaff2f721db3a889`. The handoff SHA-256 is `5af279f695ce05018c81a0ab8200061cbc876308c6b669ff40bd99ce5ccdeb27`. The tracked tree was clean. The pre-existing `reports.zip`, `architecture.svg` and `composability.png` remain outside this task.

Windows x64 and Python 3.14.3 passed all 180 baseline tests in 473.297 seconds using `python -B -m unittest discover -s tests/v5 -q` with zero failures, errors or skips.

## Existing contracts and extension points

- `adaptive.py`, `adaptive_execution.py` and `investigation.py` already own bounded adaptive planning and exact source observations. V2 retains these paths and adds a governed, zero-model-call strategy for applicable manually installed capabilities.
- `source_witness.py` and `adaptive_verification.py` retain their existing approved verification behavior. The new strategy uses the existing bounded lexical boundary and independently approved source forms. It does not expand the baseline lexical keyword tables.
- `mechanisms.py` and `mechanism_catalog.py` register trusted code and report mechanism capabilities. Approved declarative content will provide a separately fingerprinted source strategy using the existing observation identities and provenance vocabulary.
- `evidence.py`, `observations.py`, `semantic.py` and `verification.py` enforce source authorization and attestation. The declarative extractor will submit observations and typed drafts. A separately authorized proof pass will re-read pinned evidence and derive witnesses for the same semantic review ledger.
- `publication.py` provides immutable files, atomic writes and transaction locks. The capability library reuses those primitives in host state and has separate scope, lifecycle records and approval permissions. `runtime.py` and `lifecycle.py` keep the existing guided queue, preflight fingerprints, reconciliation and publication authority.

## Stages

V2-A records immutable rule and capability manifests, independent lifecycle decisions and execution compatibility. V2-B runs the bounded rule contracts inside the existing guided lifecycle and qualifies persistent reuse against two source formats. Both stages require independently executed tests before the next checkpoint.

## V2-A library contract

The library resides in deployment-owned state outside the knowledge workspace. Activation requires independently reviewed extraction and proof rule records and a separately reviewed capability record referencing their immutable identifiers. A rule has a purpose, interpreter version, bounded source forms, authorization scope, provenance classification and validation artifact digests. A capability has a stable identity and release number, immutable rule references, declared technology and version, compatible ontology versions, trusted tool requirements, applicability tokens and limitations. The supported semantic kinds are derived from the jointly approved forms.

`stage` returns the exact digest to review. `approve`, `reject`, `deprecate` and `revoke` bind an authorized independent actor to that digest. Historical records remain readable to authorized principals. Execution requires an active capability and both active rules. Approval and rule identities are part of the execution fingerprint. The host state directory is the filesystem trust boundary. Digest checks detect inconsistent edits. An administrator who controls the host credentials and can replace the entire state directory is inside that trust boundary.

Public specification and public source capabilities are eligible for broader reuse only under explicit library permissions. Enterprise-restricted capabilities stay in the enterprise, and application-specific capabilities stay in their approved repository. The reusable manifest stores provenance and validation digests, supported syntax and rule references. It has no field for retained source excerpts or previously extracted application facts.

Format compatibility is necessary. Actual execution also requires the declared source signature, observed construct tokens, an approved category, a compatible interpreter and ontology, and authorization on the target repository. A prospective plan may show an eligible capability before inspection establishes applicability for an individual file. Unknown or ambiguous applicability stays unresolved.

The CLI exposes `acquisition stage`, `review`, `list`, `approve`, `reject`, `deprecate` and `revoke`. The host grants `stage_acquisition`, `read_acquisition`, `use_acquisition` and the corresponding decision permissions separately. Scope tuples contain the enterprise, stable capability identity or immutable rule ID, and a repository ID for repository-specific access. The wildcard scope component is used for enterprise-wide review of public or enterprise-scoped records. Applying a capability always checks the exact target repository.

The independently executed V2-A focused suite passed 15 tests in 0.838 seconds with `PYTHONPATH=tests/v5` and `python -B -m unittest test_acquisition_library test_publication -q`. It checks persistent reload, different target repositories, format and source signatures, interpreter compatibility, restricted scope, malformed rules, unauthorized or self-approval, inactive rules, tampered artifacts and the separate publication tests. The checkpoint production digest is `ea4852ff1611a01b44692ae282521716df208cabfc587b04513a183e6475692d`.
