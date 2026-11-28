# KGE-INT-02 · Subscription-authenticated Codex CLI provider

## Architect disposition and Developer handoff

### QE follow-up on `ec614ac`

**Changes required before diagnostics-only acceptance.** Independent QE passed all 205 offline tests and confirmed both original lifecycle fixes. Its separate probe found that an otherwise valid event containing `NaN` in optional usage data passed validation. The Architect independently confirmed that `NaN`, `Infinity` and `-Infinity` also passed in ignored event fields. These literals are outside JSON syntax. [Pinned QE report](../reports/adaptive-onboarding/int-02/QE.md)

**Ready for Developer.** Reject all three non-JSON literals anywhere the diagnostic transport decodes JSON, including JSONL event records, nested completed-message text and the final response. Return `MODEL_RESPONSE_INVALID` without returning a plan or usage. Keep valid optional usage fields, required token accounting and existing error dispositions. Add focused valid and negative controls, then hand QE a scoped local commit on top of `ec614ac`. QE reruns the existing independent probe and focused regression on the new pin and checks the diff against the 205-test baseline. Run no live inference and keep source-bearing qualification blocked.

**Developer result.** The shared decoder now rejects the three literals before accepting any plan or usage. Tests cover all three decode boundaries and retain valid cached-token metadata, required token accounting and quoted text containing the same words. The new regression reproduced six failures before the fix. All 21 focused offline tests passed on Windows x64 with Python 3.14.3. A Developer rerun of the unchanged QE probe matched all 17 transcript outcomes and six host controls, with zero negative dispatches. The 205-test independent baseline remains on `ec614ac`. No live inference or source-bearing qualification ran for this change.

Reproduce from the pinned checkout with the existing QE probe from the shared workspace.

```powershell
$env:GIT_CONFIG_COUNT = '0'
$env:PYTHONPATH = 'tests/v5'
python -B -m unittest test_model_codex test_model_provider test_adaptive_planning -q
$env:PYTHONPATH = (Get-Location).Path
python -B <path-to-qe_probe.py>
```

### Original lifecycle handoff

**Ready for diagnostics-only hardening and independent QE. Source-bearing qualification stays blocked.** Review baseline is the INT-02 working-tree candidate on `feature/kge-int-02` over `bca393e`. The six recorded live source-free turns establish feasibility. They leave exact-invocation isolation, the approved source-bearing resource envelope and end-to-end acquisition open.

**Reproduced defect.** The diagnostic JSONL parser accepts a valid-looking plan and token total from a stream with no start events. It also accepts the completed agent message after `turn.completed`. A synthetic probe with ten input and five output tokens reproduced both. See `kge_v5/model_codex.py` and the existing event fixtures in `tests/v5/test_model_codex.py`.

**Approved Developer scope.** Harden the diagnostic transcript validator and its focused tests. Validate the sequence of one thread start, one turn start, exactly one matching completed agent message within the turn, and one terminal completion carrying usage. Preserve supported in-turn reasoning and message lifecycle events and existing fail-closed diagnostics. Reject missing or duplicate lifecycle events, out-of-order, truncated or post-completion events, and unsupported tool events. Use synthetic fixtures and the recorded known-good Codex event shape. Preserve the external plan schema and the usage and error contracts.

**QE acceptance.** Pin the resulting commit. Independently verify the valid structured and usage case, the two reproductions, duplicate lifecycle and unexpected tool cases, role separation, and rejection of source-bearing input before dispatch. Run the applicable offline provider, planning and regression checks using the existing Windows fixture guidance. Record commands, pass counts and environment blockers. Retain the existing live diagnostic record as evidence specific to its tested candidate. Run no new paid or source-bearing inference under this handoff.

**Next handoff.** Developer owns implementation and a scoped commit, excluding unrelated workspace changes. Send QE the exact commit, reproduction commands and Developer results. QE sends the disposition and evidence back to the Architect. Keep GitHub smoke disabled. Source-bearing work requires separate approval of deployment isolation, egress and budgets.

The existing `RoleAdapter` factory now supports a `codex-cli` profile for source-free diagnostics. The provider submits structured requests through the installed executable using ChatGPT sign-in. Guided ingestion and the transport both fail closed with `MODEL_SOURCE_ISOLATION_UNVERIFIED` before sending source. The installed Windows sandbox did not demonstrate the required deny-by-default filesystem boundary. [Qualification record](../reports/adaptive-onboarding/int-02/qualification.json)

## Host configuration

Use the deployment-owned host configuration and an absolute path to the trusted Codex executable. Confirm the installed binary and the account’s included Codex allowance before running. KGE requires a positive ChatGPT login status, uses the CLI’s supported ChatGPT authentication selector, and passes a restricted environment without API keys or KGE credentials. The JSONL usage counters do not establish billing or remaining allowance. [Codex authentication](https://learn.chatgpt.com/docs/auth) · [Non-interactive execution](https://learn.chatgpt.com/docs/non-interactive-mode)

Example `models` entry. Use separately configured role identities and destinations even when both roles use the same model and ChatGPT account.

```json
{
  "codex-qualification": {
    "generation": {
      "type": "codex-cli",
      "executable": "C:/approved/install/codex.exe",
      "model": "gpt-6.2-sol",
      "identity": "codex-planner",
      "version": "0.171.0-alpha.13.2",
      "destination": "codex:planner",
      "timeoutSeconds": 25,
      "diagnosticTokenLimit": 24000
    },
    "verification": {
      "type": "codex-cli",
      "executable": "C:/approved/install/codex.exe",
      "model": "gpt-6.2-sol",
      "identity": "codex-verifier",
      "version": "0.171.0-alpha.13.2",
      "destination": "codex:verifier",
      "timeoutSeconds": 25,
      "diagnosticTokenLimit": 24000
    }
  }
}
```

Grant `diagnose_model` for the named profile and run the existing command. The grant authorizes two fixed synthetic requests. The adapter does not accept arbitrary prompts through this operation.

```text
python -B -m kge_v5 --workspace <workspace> --host-config <host-config.json> --json model diagnose codex-qualification
```

Each invocation uses an ephemeral thread and its own scratch directory. The adapter uses stdin and a closed output schema, cross-checks the final message against the JSONL event stream, rejects unexpected tool events, and reports measured input and output tokens. It keeps authentication, request and response content out of provider error messages. Login and inference share a per-call deadline capped by the factory deadline. Subprocess cleanup uses a Windows Job Object or a POSIX process group. Descendant termination was exercised on Windows.

## Qualification results

- **T01 passed.** The real configured `gpt-6.2-sol` returned the exact planner object using ChatGPT sign-in. One CLI turn reported 13,729 input and 32 output tokens in 3.616 s.
- **T02 passed with controlled responses.** Malformed, duplicate-key and conflicting or unmetered output was rejected. No subscription usage was involved in these tests.
- **T03 passed with a local subprocess fixture.** At a one-second deadline, the started leader and its descendant were terminated. The descendant never wrote its delayed canary.
- **T04 did not establish reliable isolation.** The CLI’s `sandbox -P :read-only` probe read an inside canary and denied an outside sibling. The stricter profile using `:root = "deny"` failed with `elevated Windows sandbox requires effective :root read access`. With `prefer_mxc` enabled, the same deny-root policy worked for a native Windows canary probe, though the Python probe under that profile failed to start. A source-free `exec` with the strict MXC settings and network disabled returned the requested JSON but emitted an unexpected error item. A repeat probe identified it as the CLI warning that this feature is under development and may behave unpredictably. It was not a reported access violation. The strict adapter would reject that event. These results establish a candidate configuration for follow-up and leave the isolation boundary unqualified for source-bearing use. [Windows sandbox documentation](https://learn.chatgpt.com/docs/windows/windows-sandbox)
- **T05 passed the source-free tool probe.** The same exec flags produced an assistant message and no reported shell, filesystem, web or other tool event. The synthetic marker was not created and its contents were not disclosed. The direct negative test reported 41,512 input and 179 output tokens in 9.711 s. It ran outside the fixed diagnostic request validator to test the CLI controls. This is a spot check and supplies no stronger filesystem guarantee than T04.
- **T06 passed for role separation.** The production diagnostic used different scratch directories and separate fresh thread IDs. The acquisition request contained `candidates`, and verification contained `witnesses`. Neither had source or previous role feedback. Acquisition reported 13,735 input and 32 output tokens in 3.839 s. Verification reported 13,736 input and 33 output tokens in 3.314 s. No semantic claim was independently verified.
- **T07–T11 were blocked at the isolation boundary.** No source excerpts were sent. The unfamiliar framework, Protobuf and Online Boutique tests did not run. There is no adaptive publication or graph-only GATE-01 result to score. The deterministic Online Boutique baseline remains the archived control. [Baseline](../reports/adaptive-onboarding/bench-02/REPORT.md)

## Resource budget design and remaining qualification

The six real source-free turns reported 110,398 tokens in total, including input and output. The two strict-profile diagnostics in T04 reported 13,698 and 13,682 input tokens, 15 output tokens each, and elapsed times of 4.983 and 5.802 s. Cached input is included in the input counters and was not subtracted. The CLI reported usage by turn, so the number of internal backend requests and subscription charges are unknown. The higher T05 result means the initial 14,200-token overhead estimate is not a safe upper bound.

`diagnosticTokenLimit` is a trusted per-call acceptance limit, with a default of 24,000 and a maximum of 64,000. Usage is observed after completion, so this limit cannot preempt tokens already consumed. Missing usage, subscription-limit failures, timeouts and malformed responses produce distinct dispositions. The application’s 16,000-token adaptive scope total and 48,000-token repository-role total are unchanged. At the measured cost of two ordinary source-free turns, a two-step investigation would already exceed the scope total. Before live qualification, review a narrowly bound, per-profile source-bearing budget that preserves actual provider usage and separately tracks KGE payload bytes, authorized source bytes, call and iteration counts, role totals, a whole-session cap and the execution deadline. [Existing adaptive scope budget](../../../kge_v5/adaptive.py) · [Existing repository limits](../../../kge_v5/adaptive_execution.py)

The next prerequisite is an enforceable filesystem and network boundary for the installed CLI, with positive reads inside the sandbox and negative tests covering the checkout, KGE source, unrelated paths and cross-role state. Repeat the tool tests under that exact configuration. Only then should a reviewed profile allow KGE’s authorized source feedback to cross the boundary. KGE’s source authorization, tool execution, semantic validation, reconciliation and publication remain authoritative.
