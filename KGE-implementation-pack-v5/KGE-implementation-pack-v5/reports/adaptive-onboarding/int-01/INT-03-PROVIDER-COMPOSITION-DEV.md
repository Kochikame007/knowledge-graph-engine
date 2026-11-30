# INT-03 trusted provider composition · Developer verification

The host accepts additional named role constructors only through trusted Python construction. Each constructor owns its provider options and returns the existing `RoleAdapter`. Configuration selects a registered name. Built-in HTTPS and Ollama names are reserved. Generic HTTPS request encoding, response handling and usage decoding live in the adapter module. The host still applies its existing adapter, role and authorization checks.

The in-process control entered ordinary guided adaptive acquisition with a separately configured constructor and independent generation and verification callbacks. Revoking verification egress prevented both callbacks. With the grant restored, the fixture completed through native source proof, separate review and publication. The test also withheld a JSON-only registration and rejected a Python registration that attempted to replace the built-in Ollama name.

On Windows with the candidate as the working directory:

```powershell
$env:PYTHONPATH = '.;tests/v5'
$env:GIT_CONFIG_COUNT = '0'
python -m unittest test_adaptive_v1r.NativeGuidedTests.test_trusted_host_provider_composes_both_independent_guided_roles test_adaptive_v1r.NativeGuidedTests.test_http_gateway_usage_is_separate_from_the_plan test_model_provider
```

Developer result: 16 tests passed, including the original Ollama timing and usage contracts, the generic HTTPS path and the INT-02 retirement negatives. All callbacks and transport responses were controlled. The Petclinic relationship and two-pin live-local admission are separate implementation work.
