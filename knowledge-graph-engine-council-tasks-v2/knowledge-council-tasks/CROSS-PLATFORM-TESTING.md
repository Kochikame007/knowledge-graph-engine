# Knowledge Graph Engine — cross-platform testing from Windows

## Strategy
Develop and run fast tests on native Windows. Use WSL optionally for Linux feedback, and native hosted CI runners for Windows, Linux and macOS. No Mac purchase is required for hosted macOS tests. GitHub Actions is an example CI provider, not an engine dependency. Use only approved CI and synthetic/public fixtures; never upload proprietary code or knowledge to an unapproved runner. Hosted runner availability, architecture and billing depend on account and repository settings.

## 1. Windows local development
The current engine uses Python 3.10+ and its standard library. Install Git for commit-pinned repository fixtures. From the workspace root in PowerShell:

```powershell
py -3 --version
git --version
py -3 -B -m unittest discover -s .agents/skill/scripts -v
```

If the Python launcher is unavailable, use the path to an installed Python interpreter. A zero-test run is not success. The suite uses trusted engine tests and requires no application builds.

## 2. Optional WSL
From PowerShell, `wsl --install` installs WSL if enabled and permitted (restart may be needed). Inside Linux, use a checkout in the Linux filesystem, not /mnt/c, to test native Linux path semantics. Install the supported runtime and Git, create a fresh virtual environment and run the same suite. WSL does not test macOS. Docker Linux containers on Windows also do not test macOS.

## 3. Native CI
The [engine workflow](../../.github/workflows/kge-tests.yml) runs the Python unit suite on native Windows, Linux, and both macOS architectures. After pushing it to an approved repository, check each job in GitHub Actions and record its result. The workflow checks and prints the Python architecture. Add the real compile/traversal fixture commands and canonical digest comparison before considering KG-11 complete. The [example](examples/kge-cross-platform.yml) is available for adapting the setup to other repositories.

## 4. Test design and evidence
| Case | Expected behavior |
|---|---|
| Different roots, separators and spaces | Equivalent logical IDs and graph content |
| LF vs CRLF | Equivalent semantic graph when inputs are semantically identical; accurate evidence locators |
| Unicode and case-only collisions | Explicit portable policy; no silently merged concepts |
| Windows reserved names and long paths | Clear rejection or documented support; no partial publication |
| Symlink/junction outside authorized root | Block access |
| Missing Git / inaccessible files | Clear failure or documented degraded mode |
| Open-file/rename failure and interrupted write | Last valid graph preserved |
| Same graph traversal on each OS | Equivalent ordered paths, evidence, limits and unknowns |
| No-op refresh | No semantic changes |
| Changed source / deleted evidence | Correct stale detection and reconciliation |

Use a small hand-authored fixture with expected nodes, edges, paths and evidence. Pin the source and knowledge revisions and runtime/dependencies. Emit canonical graph JSON and a SHA-256 digest from the engine's canonical serialization; compare digests across jobs. Keep volatile timestamps, absolute checkout roots and execution diagnostics in a separate report. If differences are intentional, document why; do not normalize away meaningful differences. Upload only safe fixture results and logs. An aggregation job must fail on missing required artifacts, digest mismatches or failed mandatory jobs. The provided CI template does not implement this comparison because the actual KGE CLI is not available here.

## 5. Acceptance
Record native OS, architecture, runtime, Git version, fixture revisions, command, test count, skips, exit code and canonical digest. Mark each platform passed, failed or not verified. A successful Windows run, WSL run, or a green CI job executing zero tests cannot establish full compatibility. Extend the CI matrix as support targets expand. Keep all database and embedding work out of scope.
