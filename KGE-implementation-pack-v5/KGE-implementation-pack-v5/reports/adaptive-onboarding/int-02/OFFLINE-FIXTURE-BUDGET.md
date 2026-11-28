# INT-02 offline fixture qualification budget

**Developer candidate for independent QE.** Parent `0ff08bcd5b1b0a08875c98b0496dde4f0907d9a1`. This change exercises the reviewed envelope through controlled, in-process transports and pinned synthetic evidence. The installed Codex CLI and its diagnostics-only behavior are unchanged. The exact invocation isolation gate and separate source-bearing approval remain open. [Approved task](../../../tasks/INT-02-codex-cli-provider.md#developer-handoff--offline-qualification-budget)

## Activation and limits

An explicitly trusted Python host supplies `FixtureQualification` to `AdapterFactory(..., fixture_profiles={profile_name: qualification})` and injects that factory into the existing `IngestionRuntime`. The host must provide both distinct `RoleAdapter` declarations with `fixture_only=True` and controlled deadline-aware callbacks. A fixture adapter is rejected without its matching registration. A registered fixture profile also rejects ordinary or diagnostics-only adapters. The normal hashed-token CLI host does not expose this registration through its JSON configuration. Existing profiles, role constructors and defaults continue to use their current limits.

The schema version and digest bind the declared engine pin, CLI digest, deployment, account and model labels, exact enterprise/repository/commit, path allowlist, both role declarations and all bounded limits. These are synthetic review inputs. They do not attest the actual CLI, account or host. Preflight requires one approved fixture repository and the normal adaptive review and role destination grants. The operator also needs `qualify_fixture` on the exact `(enterprise, repository, commit, profileDigest)`. Its digest enters guided readiness and the adaptive checkpoint. A changed profile, role, plan or policy cannot reuse a spent fixture checkpoint.

Each launch reserves the reviewed per-launch reported-token amount before the callback. The maximum fixture envelope permits up to two calls per role, 24,000 tokens reserved per launch, 48,000 per role and 96,000 per session. It also bounds role tool requests, reads and candidates, launch duration to at most 25 seconds, and the session to at most 120 seconds. The guided timeout can lower that duration. The current adaptive input and output byte limits stay in force. The source allowlist limits the investigation tools and samples. The fixture uses the existing scoped list, metadata, read, search and request-source tools. A synthetic excerpt may use at most 16 KiB per request and 64 KiB across the session, including repeated excerpts. The report records compact KGE JSON request bytes and trusted tool excerpt UTF-8 bytes separately. Source-reader blob and read counters remain in the adaptive metrics.

## Durable usage

The existing guided checkpoint saves the reservation before dispatch, then records validated independent transport counts. Positive replies report usage through `AdaptiveReply`. Controlled error replies can supply `ReportedUsage` on `ModelProviderError`. Required input and output counts must agree with the reported total on successful replies. Optional cached input and reasoning output remain separate. The fixture retains trustworthy counts on invalid plans and over-limit responses. An unmeasured or malformed result leaves the reservation unreconciled and puts the session on hold.

Attempt evidence distinguishes reserved, measured but awaiting plan validation, accepted and rejected outcomes. Restart holds an interrupted attempt, preserving a reconciled measurement or its unreconciled reservation. Invalid plans and post-response breaches also prevent subsequent dispatch. The report exposes numerical role and session totals and individual attempts through guided status without returning prompts or excerpts. One role reaching its admitted capacity does not give the second role additional capacity. The shared session capacity still applies.

These are reservation and acceptance ceilings on independently reported usage. The launcher makes no retries. Counts received after the factory has timed out may remain unknown, with the reservation held. The offline callback checks do not establish external cancellation, hard spending limits, actual billing, or the effective isolation of the installed Codex client.

## Reproduction

Windows x64 and Python 3.14.3. Use a clean archive of the implementation checkpoint. Run the focused controls and the existing provider and adaptive regressions:

```powershell
$env:GIT_CONFIG_COUNT = '0'
$env:PYTHONPATH = 'tests/v5'
python -B -m unittest test_fixture_qualification test_model_codex test_model_provider test_adaptive_planning test_adaptive_guided test_adaptive_v1r -v
python -B -m unittest discover -s tests/v5 -v
```

The fixture test covers admission, path scope, both roles sharing a single session ledger, reservation exhaustion, rejected, unmeasured, malformed and over-limit responses, interruption before reconciliation or plan validation, changed profile and durable retry. Its positive guided Protobuf control reaches the ordinary publication approval boundary after two synthetic calls from each role. Each reports 13,700 input and 25 output tokens, totaling 54,900 across the four attempts. No live inference, source egress or workflow dispatch was part of this validation.

## Developer evidence

The frozen candidate passed 217 V5 tests across 35 modules on the Windows host, including all 11 fixture-budget tests, the Codex diagnostics and source guards, and the guided scale regression. The full run used `python -B -m unittest <module> -q` with the environment above and a separate temporary directory per module. It completed in 185.5 seconds with zero failures or skips. The accepted BENCH-02R comparator's 14 offline controls also passed. The normalized production Python digest is `9d4763aa71ffbf08e95aabcd8e93fca12afacd10a3e904231b2918cbd53a8f19`, using the SHA-256 of the canonical JSON mapping from Python paths to their LF-normalized SHA-256 digests. The installed Codex transport code, comparator, QE evidence and workflow files were kept out of the change.

## Deadline correction for independent QE

This correction is based on `ace40e4c8e3701d0a9bf865b34f3e00d178f3bfc`. At fixture admission, the ledger takes the earlier of the session bound and the per-launch bound. The reservation, factory, worker and deadline-aware callback use that absolute monotonic value. Waiting for the worker uses the time still available on the same bound. A worker checks for expiry immediately before invoking the fixture callback. Expiry after reservation leaves one unreconciled attempt and holds subsequent calls from either role. [Architect task](../../../tasks/INT-02-codex-cli-provider.md#offline-fixture-budget-disposition-and-deadline-correction)

The focused command above passed 43 tests. The new clock-controlled tests exercise both roles, each limiting deadline, and pauses at checkpoint persistence, factory entry and worker construction. Across 36 cases, calls before expiry received the original deadline and reported usage. Arrival at or after expiry yielded zero callback starts and held the original reservation. The tests reproduced late dispatch against the parent candidate.

Developer replay of QE's synthetic controlled probe reached clock 104 with session deadline 103 and produced zero callbacks, `MODEL_TIMEOUT` and one 24,000-token unreconciled reservation. Its wall-clock probe paused for 1.10 seconds on a 1-second session and also produced zero callbacks and `MODEL_TIMEOUT`. The replay forwarded the absolute `deadline` keyword through the probe subclasses and expected expiry instead of a late reply. Both source guards rejected with `MODEL_SOURCE_ISOLATION_UNVERIFIED` before transport. The existing guided recovery probe held both the interrupted reservation and the already reconciled 13,725-token attempt with zero subsequent callback starts. The original QE probes and report remain available for independent replay.

The full V5 and comparator counts above belong to the parent candidate. This correction was validated offline and still requires independent QE. Exact-invocation isolation and live approval remain open.
