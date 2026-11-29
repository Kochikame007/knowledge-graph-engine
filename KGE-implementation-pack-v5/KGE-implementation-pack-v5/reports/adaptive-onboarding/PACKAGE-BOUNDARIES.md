# KGE subsystem packages · first Developer checkpoint

Implementation pin `f36d46c8378f37b7481bab8ed6c65cd7ef63ff2c` on baseline `78665b9d6370b27f9a52ff6d42ea2798ac8292b5`. The candidate's `kge_v5` Git tree is `2cb68772330e68caeb2d0820f96b18306f1826a3`. This checkpoint covers the first three package groups in the [approved task](../../tasks/KGE-package-boundaries.md).

## Baseline dependencies and entry points

The baseline uses a source checkout and a namespace package. There is no install manifest for the engine. `python -m kge_v5` enters through `kge_v5.__main__`. Its command facade builds `IngestionRuntime` with `LocalHost.adapter_factory()`. The guided fixtures also inject `AdapterFactory` through the runtime constructor or the existing instance field. The explorer command calls `export_explorer`. The library resolves its HTML through `Path(__file__).with_name("explorer.html")`.

The local benchmark entry point is `tests/v5/public_benchmark.py <case> <absolute-checkout>`. It previously coupled checkout execution and scoring to its sample definitions and test policy. Its separate `--metadata-smoke` branch makes a GitHub metadata request. The engine CLI has no benchmark command or scorer dependency. The BENCH-02R comparator, fixtures and archived replays have their own paths.

The baseline import scan included deferred imports inside functions. The relevant directions were:

- `__main__` imports the guided lifecycle, queue, runtime, acquisition library and ingestion planning alongside the host, graph and source APIs.
- Lifecycle uses adaptive execution, declarative acquisition, ingestion planning and the mechanism catalog. Queue uses ingestion planning. Runtime uses adaptive and declarative execution, extraction, freshness and reconciliation.
- Adaptive plan and execution use investigation and the native verifier. The verifier uses the investigation producer, observations and source witnesses. Extraction uses correlation and the mechanism catalog, which imports the language-specific declaration helpers. Acquisition library and declarative execution share capability data. Ingestion planning uses structure, ontology, registry and approved source scope.
- The host and model adapters import adaptive role contracts. Agents use deferred mechanism imports. Freshness uses extraction. Supervised exchange also uses the adaptive reply type. These callers keep their existing authority and use the moved implementations by canonical import.

Run `rg -n '^\s*(from|import) kge_v5' kge_v5` against the archived baseline to recover the whole internal import graph, including deferred imports. The baseline has no relative imports.

CLI, V5 tests and the approved Online Boutique replay use the legacy module paths. Existing test patches target globals such as `kge_v5.lifecycle.mechanism_fingerprint`, `kge_v5.runtime.extract_snapshot`, `kge_v5.extraction.mechanism_fingerprint`, `kge_v5.adaptive._plan` and `kge_v5.ingestion_plan._SCOPE_LIMIT`. The legacy files alias the canonical module object through Python's module registry, so patches, private imports used by existing callers and old class lookups resolve to that object.

## Move map

- `kge_v5.benchmarks` owns the moved `benchmark` scorer and `public_checkout` runner. The public benchmark script still owns the pinned sample definitions, fixture policy and metadata smoke branch. The checkout command delegates to the runner with those inputs.
- `kge_v5.orchestration` owns `lifecycle`, `queue` and `runtime`.
- `kge_v5.acquisition` owns `acquisition_library`, `adaptive`, `adaptive_execution`, `angular`, `build_delivery`, `correlation`, `declaration_support`, `declarative`, `extraction`, `fastapi_static`, `ingestion_plan`, `investigation`, `java_spring`, `javascript_declarations`, `mechanism_catalog`, `mechanisms`, `openapi`, `openapi_declarations` and `python_declarations`.

The packages have lightweight initializers. AST comparison to `78665b9` found identical syntax trees for all 57 original engine modules after reversing the import path edits. Later proof, provider, graph and source moves require review of existing cross-cutting seams. Adaptive verification consumes an investigation producer, the provider adapter factory shares a file with extraction review, and freshness uses acquisition and publication. Publication and the verification ledger have deferred imports in both directions. Structure combines source inspection with ownership and contribution evidence. The explorer HTML remains beside `kge_v5/explorer.py` in this checkpoint.

## Reproduction

Run from the engine root. Use the same interpreter and pinned local source checkouts in both versions. The tests use real local Git and synthetic providers.

```powershell
$env:GIT_CONFIG_COUNT = '0'
$env:PYTHONPATH = '.'
$reports = 'KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding'
$pins = (Resolve-Path -LiteralPath 'demo-output/qa-2026-11-28').Path
$registry = (Resolve-Path -LiteralPath 'demo-output/online-boutique-supervised-qe/deterministic/knowledge/config/scope.json').Path
python -B -m unittest discover -s tests/v5 -v
python -B -m unittest discover -s "$reports/bench-02r" -v
python -B -m kge_v5 --help
python -B -m kge_v5 --workspace synthetic --host-config synthetic explore --help
python -B tests/v5/explorer_demo.py "$env:TEMP/kge-explorer.html"
python -B tests/v5/public_benchmark.py piggymetrics "$pins/piggymetrics"
python -B tests/v5/public_benchmark.py petclinic "$pins/petclinic"
python -B "$reports/bench-02r/replay_archive.py" "$pins/online-boutique"
python -B "$reports/online-boutique/checkout_consumer_replay.py" "$pins/online-boutique" $registry "$reports/bench-02r/online-boutique-payment-reference.json"
```

The Windows junction control needs permission to create a directory junction inside its temporary test directory. If the full run stops that case at `mklink /J`, rerun it in a shell that permits the temporary junction.

```powershell
$env:PYTHONPATH = 'tests/v5;.'
python -B -m unittest test_source.SourceTests.test_approved_binding_still_rejects_directory_redirection -v
```

For a byte comparison, run the following probe from each variant's root with `PYTHONPATH=.`, using the same absolute checkout and registry paths. Pass the preceding replay command's script path and three arguments, followed by a distinct absolute output stem. Use `git archive 78665b9` to obtain the baseline tree. Compare both pairs of resulting revision files byte for byte.

```python
from hashlib import sha256
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory

from kge_v5.compiler import canonical_json
from kge_v5.publication import RevisionStore, _file

replay, source, registry, reference, output = map(Path, sys.argv[1:])
script = runpy.run_path(str(replay))
with TemporaryDirectory(prefix="kge-package-") as temporary:
    root = Path(temporary)
    result = script["replay"](root, source.resolve(), registry.resolve(), reference.resolve())
    store = RevisionStore(root / "published", script["ENTERPRISE"])
    for key in ("baselineRevision", "revision"):
        revision = result[key]
        canonical = canonical_json(store._graph(revision)).encode()
        raw = _file(store.directory / "revisions", revision, "rev").read_bytes()
        assert raw.replace(b"\r\n", b"\n") == canonical + b"\n"
        output.with_suffix(f".{key}.json").write_bytes(raw)
        print(key, revision, sha256(canonical).hexdigest(), sha256(raw).hexdigest(), len(raw))
    assert result["graphSourceReads"] == 0 and result["paymentFactsMatched"] == 6
```

With output stems `baseline` and `candidate` in the current directory, verify their bytes directly.

```powershell
python -B -c "from pathlib import Path; assert all(Path(f'baseline.{key}.json').read_bytes() == Path(f'candidate.{key}.json').read_bytes() for key in ('baselineRevision', 'revision'))"
```

To check persisted state across versions, run the following from the candidate root and pass the absolute baseline tree as its only argument. Set `PYTHONPATH=tests/v5;.`. The first successful `guide run` writes a checkpoint under the baseline. Subsequent CLI processes and the test's in-process recovery use the candidate in the same workspace.

```python
from pathlib import Path
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

from test_cli import CliTests

baseline = Path(sys.argv[1])
candidate = Path.cwd()
run = subprocess.run
checkpointed = False
counts = dict.fromkeys(("baseline", "candidate"), 0)

def split_at_first_checkpoint(args, *rest, **kwargs):
    global checkpointed
    if args[1:4] != ["-B", "-m", "kge_v5"]:
        return run(args, *rest, **kwargs)
    origin = "candidate" if checkpointed else "baseline"
    checkout = candidate if checkpointed else baseline
    kwargs["cwd"] = checkout
    kwargs["env"] = {**kwargs.get("env", os.environ), "PYTHONPATH": str(checkout)}
    result = run(args, *rest, **kwargs)
    counts[origin] += 1
    if args[9:11] == ["guide", "run"] and result.returncode == 0:
        checkpointed = True
    return result

with patch("test_cli.subprocess.run", new=split_at_first_checkpoint):
    test = CliTests("test_guided_batch_keeps_valid_checkpoints_and_discards_cancelled_work")
    result = unittest.TextTestRunner(verbosity=2).run(test)
print(counts)
assert result.wasSuccessful() and checkpointed and all(counts.values())
```

## Developer results

- Windows x64 with Python 3.14.3. The three package compatibility tests passed, covering 23 legacy and canonical module pairs in both cold import orders, patching, old class lookup and the engine CLI's import boundary.
- The full Windows run completed 267 tests in 876.827 seconds. Of those, 266 passed in that invocation. The source-redirection case errored during fixture setup when the shell sandbox denied `mklink /J`. That case passed on both the candidate and the archived baseline when rerun with permission for the temporary junction.
- The cross-version CLI test passed with 49 baseline calls and nine candidate calls. The candidate continued from the baseline checkpoint, retained completed work after a failed job, retried the expected job and preserved cancellation and publication safeguards.
- The top-level and explorer help text and the generated explorer HTML matched the baseline byte for byte. Both pinned public checkout benchmark commands matched the baseline reports after excluding elapsed time. PiggyMetrics matched three facts, Spring PetClinic matched four, and both matched two evidence digests.
- All 20 BENCH-02R comparator tests passed. Archive replay reproduced 79 of 376 for deterministic and declarative, and reported historical parity for both.
- Two fresh governed Online Boutique runs at source pin `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712` produced identical serialized graph files across the baseline and candidate. The accepted traversal matched six payment facts with both source readers blocked and zero query source reads, and retained the handler and schema checks. The handler revision `rev:f5ebad9f5cde52d94b17a771bba44b3193b72c5840d49647b9251aef0f3cb34b` was 222,839 bytes, SHA-256 `bcff2ce58e7ff8d6af80cc96ca9155e1220d27b96aaa64cc9620a13002db2874`. The checkout revision `rev:0e313dd312638bf9c8874d0bd9762aef3a84943d2ffeee221d2f62456495a598` was 236,562 bytes, SHA-256 `365c7d31cfd809b580764b9acfc85e4c3a20715ab577f28db1538751e4fc3254`.

Independent QE should use the frozen candidate, exercise both import orders and the legacy checkout command, and replay the byte comparison and checkpoint transition. Native Linux and macOS checks, browser interaction and external metadata access remain outside this Windows offline qualification.
