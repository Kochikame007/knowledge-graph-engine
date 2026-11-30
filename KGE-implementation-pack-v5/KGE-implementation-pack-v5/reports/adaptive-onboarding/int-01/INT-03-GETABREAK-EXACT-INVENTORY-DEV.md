# INT-03 GetaBreak exact read inventory

The distinct `getabreak-exact-native` profile reuses the paired native CLI review. Deployment-owned `getabreakExactHttp` version 1 takes the two registered repository IDs, reviewed objective and absolute `inventoryPath`. The engine accepts only the frozen inventory bytes with SHA-256 `2b4fdd72987cd548526ea5198334af9e277d33c4656923c592c7fe5c18399a93`. Existing source approvals and profile-scoped operator grants still apply.

The ready plan and native review bind the inventory digest, exact pins and checkout identities, mapping, candidate, and the existing review context. The limits are 108 eligible metadata files and the inherited 30-second deterministic plan setting. The accepted inventory specifies 51 frontend content files totaling 92,204 bytes and 88 backend files totaling 164,352 bytes. Exactly 86 reviewed backend Java files account for 160,510 of those bytes.

The profile enumerates pinned Git metadata and accounts for every exclusion before constructing a content reader. Only the pinned oversized, regular PDF and DOCX entries qualify for the exclusion exception. The entire Java inventory must be present and reviewed, and the existing Spring proof still requires inspected sources and complete route and type authority. Symlinks, other exclusions, incomplete inventory and missing, differently cased or unsupported Java cannot enable the narrowed proof.

Every exact-profile content access checks current source authority, the precise path, and the pinned tree entry's regular-file mode, blob ID and raw size before requesting the blob by object ID. The reader independently checks the resulting byte length and Git object identity before exposing normalized text. The same boundary handles proof and citation rereads and runs again on resume and publication review. The immutable native request includes raw read counts and bytes for each paired proof reconstruction. Those counts include repeated raw blob reads within a reconstruction. They do not represent a cumulative history across CLI invocations.

The exact lane deliberately avoids Git status, which can inspect working-tree file bytes during a stat refresh. It checks the pinned HEAD, tree, origin and portable path metadata and uses the reviewed objects for content. Local working-tree edits have no effect on those bytes. Ordinary snapshot discovery retains its clean-checkout behavior. The guided structure action is unavailable in the exact lane, whose staged results come from the reviewed extraction and direct proof.

## Developer replay

Run from a clean checkout of the frozen engine. The exact-profile CLI test substitutes a fixture inventory digest only in the test process and loads the ordinary host enrollment and CLI. Its transport and Git traps deny a model call, model-visible source, Git status, and any content object outside the fixture allowlist. Reader checks additionally trap local evidence reads. The approved real inventory can be parsed and hashed as metadata independently of the source checkouts.

```powershell
$env:PYTHONPATH = '.;tests/v5'
python -B -m unittest -v test_reviewed_source test_cli.CliTests.test_exact_direct_http_inventory_is_bound_across_processes test_cli.CliTests.test_synthetic_direct_http_requires_paired_review_across_processes
python -B -m unittest -v test_cli.CliTests.test_synthetic_direct_http_rejects_real_origin_and_known_real_tree test_source test_direct_angular_http test_conditional_http test_petclinic_guided test_adaptive_guided
$env:KGE_PETCLINIC_PINS = '<absolute path to the existing local Petclinic source pins>'
python -B -m unittest -v test_petclinic_guided test_cli.CliTests.test_pinned_native_petclinic_requires_exact_review_across_processes
```

In a Windows desktop shell that injects indexed Git remote configuration, clear it from the disposable test process before running these commands.

```powershell
Get-ChildItem Env:GIT_CONFIG* |
    Where-Object Name -Match '^GIT_CONFIG_(COUNT|KEY_\d+|VALUE_\d+)$' |
    ForEach-Object { Remove-Item -LiteralPath ('Env:' + $_.Name) }
```

## Scope

Qualification is limited to disposable GetaBreak-shaped fixtures and the existing Petclinic regression. The previously frozen real inventory was read and hashed as metadata. GetaBreak source is still held at the prior fit scope. Real enrollment, real GetaBreak publication, new grants and provider dispatch require separate authorization.

## Developer results

- Frozen engine `88d04051c1d271a1ae753503b68d6ba46609fb9d`, production tree `ef6dfc5ad77068d5913d3c59a3aa7387b46a2993`. An extracted Git archive ran both offline commands as one suite in 237.777 seconds. It passed 52 tests and skipped the three optional source-pin cases. The exact fixture tolerated only its reviewed document exclusions. The controls denied unlisted paths and forged citations before blob lookup, rejected changed blob ID or size on a reread, and withheld on unsupported Java, missing Java, unknown exclusions or truncation. The approved fixture resumed in a fresh process and returned cited graph-only results both ways. The accepted synthetic profile also passed.
- The shared checkout had the same production changes for the pinned Petclinic replay. All 17 tests passed in 551.562 seconds, including both scripted lanes and the native CLI. The native CLI reproduced revision `rev:977da63da5604d2b5608e71465ba9e04ac27aaece813f055bd83db10fd106039` and reader export SHA-256 `b4c859a81b4e652f9151a1f001988fd5d31a3f62286aea76fd94ab0b168b8f4f`.
