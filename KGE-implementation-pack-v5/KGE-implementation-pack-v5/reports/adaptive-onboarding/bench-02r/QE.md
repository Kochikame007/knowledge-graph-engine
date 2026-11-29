# BENCH-02R semantic comparator independent QE

## Whole-file citation correction on `65d6f4c`

**QE recommends accepting the scoring-only correction offline.** The isolated Git archive was `65d6f4c11ad9db486b590538806ad3f34a79465d` on `9219daf43c834081a9ad5fa38d24a47f7a321608`, tested on Windows with Python 3.12.14. The three-file diff updates the comparator, tests and README. The production engine, archived scorer, archived graphs and references, and smoke workflow matched the parent. Comparator version is 2 and semantic reference version remains 1. [Reproduction](README.md#whole-file-citation-correction) · [Independent results](whole-file-citation-qe-results.json)

- **Unchanged scripted pilot.** QE matched the recorded SHA-256 values of the governed pilot graph and frozen six-fact reference. With the clean pinned Online Boutique checkout at `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`, the comparator scored six of six, all `whole_file_coverage`. Without the reader it reported zero matches and six unresolved. Both retained a recall denominator of six and null precision under the open reference. The five unresolved deployment predictions with the pinned reader were identical to the pre-correction records.
- **Independent adversarial controls.** Mutations on in-memory copies separately checked wrong graph digest, reference digest, verified wrong path, wrong graph repository and snapshot, wrong reference repository, reversed or out-of-range line anchors, reversed and differently typed edges, and detached primary evidence. None received credit for the affected claim. Invalid reference proof excluded the affected comparator row. Invalid graph proof left valid expectations in recall. Whole-file credit was available only for `InterfaceContract`, `InterfaceOperation`, `DataContract`, `REQUEST_SCHEMA` and `RESPONSE_SCHEMA`. Existing exact and bounded-range coverage retained their own proof modes. Comparator v2 still rejected a semantic reference claiming version 2.
- **Regression and historical parity.** All 20 comparator tests passed. Both original archived modes still scored 79 of 376 with the historical scorer and 0 of 86 in separate comparator runs with a pinned reader.

QE ran the commands in the README from the isolated archive with `GIT_CONFIG_COUNT=0` and `PYTHONPATH=.`. Raw scoring output and the independent mutation script are in `demo-output/obcmpqa`. No new graph acquisition, live inference, public relay, production edit, workflow dispatch, purchase, push or AR05 work occurred.

The one-file live pilot still requires its own owner approval for the excerpt and actual role destinations. Full public BENCH-02R and GATE-01 remain held on scope and proof. [Public preflight](ONLINE-BOUTIQUE-LIVE-PREFLIGHT.md)

## Denominator correction on `0ff08bcd`

**Independent QE passed the offline correction.** Tested Windows x64 with Python 3.12.14 from a short-path Git archive of `0ff08bcd5b1b0a08875c98b0496dde4f0907d9a1`, directly on `6eabb5d8bfdcc4f6428f0e5ba4a5e2d5ccac6575`. The four-file diff updates the comparator, its tests and README, and the approved task. The archived BENCH-02 scorer and artifacts, replay code and parity sample, production engine, V5 tests, workflow and original QE probe evidence were preserved.

- All 14 comparator tests passed. The replay from the clean local Online Boutique pin `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712` exactly matched the checked-in parity sample and reproduced 79/376 in both archived modes. Separate CLI runs with `--checkout` verified all 86 comparable reference anchors in each mode and retained 0/86 for each archived graph.
- The independent probe copy reproduced the invisible-schema control and all five earlier controls. With and without a prediction, a bad reference digest and an out-of-range reference separately produced one unscored reference with `digest_mismatch` or `out_of_range`, zero reference and prediction denominators, zero missing and incorrect, and null recall. If a prediction existed, it was visible as unresolved.
- A valid absent claim still counted as missing and kept a recall denominator of one. The proof was `verified_digest` with a reader and `not_rehashed` without one. A bad graph digest withheld the prediction while the verified expected fact stayed in the reference denominator. [Retest results](qe-denominator-retest.json)

Reproduce the tests and historical replay with the commands in the [comparator README](README.md) from the new archive root. The rehashed CLI runs used the documented archive invocation plus `--checkout REPOSITORY_ID=PATH` for each published mode. Raw evidence under `demo-output/b2r2` includes `tests.log`, `replay.json`, both `*-rehashed.json` files, and the temporary `independent_probe_retest.py`. The original defect probe and evidence below retain their results for the parent. This passes the offline comparator check within its documented semantic scope. No live qualification, source egress, workflow dispatch, push, or AR05-V2-CDE work occurred.

## Original v1 review on `6eabb5d8`

**Disposition. Hold semantic scoring acceptance on reference-proof denominator integrity.** Archive parity and the invisible-schema control passed. The comparator penalizes recall for an expected fact whose reference digest or line range fails against available pinned source.

## Pin and offline replay

QE extracted a Git archive of `6eabb5d8bfdcc4f6428f0e5ba4a5e2d5ccac6575`, directly on `44c844b5eccf74289cd2f4e2e95ee0684da199af`, and used Windows x64 with Python 3.12.14. The candidate adds six files under the comparator report and task specification. The archived BENCH-02 scorer and artifacts, production engine, V5 tests, workflow, and unrelated paths are outside the diff. The engine archive's independently recomputed normalized Python digest is `4cc6257b9c44e6ee827f7ff260aef9017e53dea5cd97cf904463dc5104f4c777`.

All 12 offline comparator tests passed. The replay read the already clean local Online Boutique checkout pinned to `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`. The replay result matched the checked-in parity JSON and independently reproduced every historical score field, including 79/376 in both published modes. The semantic archive view reports 0/86 over 9 contracts, 15 operations, 32 schemas, and 30 associations. Its precision is undefined because the archive scope is open. Historical implementation and call samples lack exact canonical keys, and the ontology has no typed Kubernetes deployment dependency for the archived deployment expectations. Those samples remain unscored. [Replay and documented scope](README.md) · [Archived parity](archive-parity.json)

## Independent controls

- Injecting one synthetic canonical `ChargeRequest` into an in-memory copy increased the old scorer's schema node count to one and left its L4 score at zero. V1 scored the inserted declaration as one of 32 expected schemas after rehashing its proof against the actual pinned Git blob.
- Changing a schema's version while retaining its former identity withheld that prediction. Reversing a local call produced an incorrect prediction, and removing binding proof withheld the external invocation. A stale snapshot citation produced zero scored predictions while the independently supported expected fact remained in recall.
- A duplicate call prediction was withheld from precision while its valid expected identity remained in the recall denominator. With only `INVOKES` declared complete, the open `CALLS` hit contributed to recall and the closed invocation supplied the precision denominator. [Machine-readable QE controls](qe-probe-results.json)

## Reproducible scoring defect

From the archive root, use the comparator fixture returned by `test_compare.fixture()`. Remove the graph's expected contract node, leaving the reference unchanged except for its first declaration's evidence. Supply the fixture source text through the comparator's `blob` reader. In separate trials, replace the reference digest with `"9" * 64` or set the reference line range to line 2 of a one-line blob.

In both trials the contract family reports `referenceDenominator=1`, `missing=1`, `recall=0.0`, and no proof warning. The actual pinned text cannot establish either corrupted anchor. The reference should be rejected or explicitly reported as invalid and excluded from recall, independently of whether a corresponding prediction is present. The code checks reference locator shape up front and defers blob comparison until it encounters a graph candidate. [Reference intake](compare.py#L128) · [Comparison and denominators](compare.py#L310) · [Observed anomaly output](qe-probe-results.json)

## Reproduction

Run from the extracted archive on Windows with the local public pin available. This QE kept its raw replay, test log and additional probe script in `demo-output/bench-02r-qe`.

```powershell
$env:PYTHONPATH = (Get-Location).Path
$bench = 'KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding'
python -B -m unittest discover -s "$bench/bench-02r" -v
python -B "$bench/bench-02r/replay_archive.py" <absolute-pinned-local-checkout>
python -B <qe-scratch>/independent_probe.py "$bench/bench-02r" <absolute-pinned-local-checkout>
```

No new acquisition, live inference, source egress, push, or workflow dispatch occurred. The live BENCH-02R run and AR05-V2-CDE remain outside this offline review.
