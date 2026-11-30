# INT-03 GetaBreak reviewed discovery cap

The fabricated caller reproduces the stopped run with 108 eligible metadata entries, two pinned oversized documents, and one reviewed content blob. Exact-profile preflight passed on `88d0405`. Before the correction, native preparation returned `GUIDED_HTTP_SCOPE_MISMATCH` and exit 4. Reviewed discovery had successfully validated the pinned exclusions but its returned flag compared 110 raw entries to the 108 eligible-entry cap.

Reviewed discovery now enforces the eligible cap separately after enumeration. The raw bound still includes only the number of reviewed exclusions, and the complete eligible inventory and exclusion identities must still match. Ordinary discovery retains its raw-entry truncation flag. Content lookup and provider proof contracts retain their existing checks.

## Reproduction

From the corrected checkout, run the fixture tests with both engines in separate processes. The excerpt creates a disposable archive of the stopped engine. The test saves the plan and attempts preparation using that archive, then uses the saved state unchanged for preparation under the corrected checkout. The source and publication stores are disposable and provider calls, model-visible source, and unreviewed blob reads are trapped.

```powershell
Get-ChildItem Env:GIT_CONFIG* |
    Where-Object Name -Match '^GIT_CONFIG_(COUNT|KEY_\d+|VALUE_\d+)$' |
    ForEach-Object { Remove-Item -LiteralPath ('Env:' + $_.Name) }
$env:PYTHONPATH = '.;tests/v5'
@'
import io
import os
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

baseline = "88d04051c1d271a1ae753503b68d6ba46609fb9d"
archive = subprocess.check_output(["git", "archive", "--format=zip", baseline])
with TemporaryDirectory(dir=".") as checkout:
    with ZipFile(io.BytesIO(archive)) as tree:
        tree.extractall(checkout)
    env = {**os.environ, "KGE_STOPPED_BASELINE": checkout}
    raise SystemExit(subprocess.call([
        sys.executable, "-B", "-m", "unittest", "-v",
        "test_cli.CliTests.test_exact_direct_http_inventory_is_bound_across_processes",
        "test_cli.CliTests.test_synthetic_direct_http_requires_paired_review_across_processes",
        "test_cli.CliTests.test_synthetic_direct_http_rejects_real_origin_and_known_real_tree",
        "test_reviewed_source", "test_source", "test_direct_angular_http",
        "test_conditional_http", "test_petclinic_guided",
    ], env=env))
'@ | python -B -
```

The separate existing pinned Petclinic replay uses `KGE_PETCLINIC_PINS` and runs `python -B -m unittest -v test_petclinic_guided test_cli.CliTests.test_pinned_native_petclinic_requires_exact_review_across_processes`.

## Scope

The GetaBreak correction and recovery test use fabricated checkouts and a disposable authority store. They grant no authority to retry the stopped real session or begin a fresh real run. Independent QE and a separate Sponsor decision govern the actual recovery path.
