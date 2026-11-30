# INT-02 Codex runtime retirement · Developer verification

Scope starts at engine `6207452`. The host no longer registers the Codex CLI adapter. The executable transport and both Python import paths were removed. The previous INT-02 setup record remains available for replay at its historical engine pins.

Both configured roles now follow the ordinary unsupported host-provider path when selected. The host constructor detects the unsupported type internally as `INVALID_HOST_CONFIG`. The existing factory boundary returns `RegistryError("MODEL_ADAPTER_UNAVAILABLE", (role,))`. Controlled tests exercise selected-role construction, CLI diagnostics, and both combined and adaptive guided admission for generation and verification. A legacy-shaped config with a local executable present and a valid HTTPS companion role triggers zero executable launches, HTTPS requests or Ollama requests. The unknown-type control follows the same path.

Ollama and generic HTTPS retain their separate configuration and role paths. Covered controls include both explicit and default HTTPS types, independent Ollama diagnostics, supervised exchange and the neutral guided denial for diagnostics-only roles. Runtime authorization, usage, proof, publication and workflow files are outside this diff. Verification used offline fixtures and transport doubles.

## Reproduce on an isolated copy of the candidate

Use the candidate checkout as the working directory. On Windows with Python available:

```powershell
$env:PYTHONPATH = '.;tests/v5'
$env:GIT_CONFIG_COUNT = '0'
python -m unittest test_model_provider test_package_boundaries test_supervised_exchange test_fixture_qualification test_offline_qualification test_ollama_role_budget test_local_http_qualification test_adaptive_guided test_adaptive_planning
python -m unittest discover -s tests/v5
git diff --exit-code 6207452 HEAD -- .github/workflows
```

The four focused retirement and compatibility checks passed after the final executable-presence and typed-role checks were added. In the shared checkout the broader focused run reported two failures in the benchmark module's legacy-import identity check, one in each cold import order. That run included the pre-existing `kge_v5/benchmark.py` edit. The isolated test tree uses the benchmark file from `6207452` and only the retirement code and test changes. The shared benchmark and browser edits are excluded from the candidate.
