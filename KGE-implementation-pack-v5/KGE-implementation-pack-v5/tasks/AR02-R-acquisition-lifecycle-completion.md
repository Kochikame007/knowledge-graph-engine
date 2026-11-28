# KGE-AR02-R — Acquisition Lifecycle Completion

Status: READY FOR REVIEW. Branch `feature/kge-v5-t14` at `2b8ee3adc250e9196bd4d9b857e901e4139f2a60`. The baseline includes the existing modified and untracked Guided Lifecycle, AR01, AR02 and explorer work. The baseline production Python digest is `5969fa6138a053139c5350d68dbf796c82b689c35be4e05c4926837df4060062`. The baseline suite ran from an isolated copy verified against that digest.

## Original requirement reconciliation

The original numbered R01–R11 text was not present in the supplied conversation history, local packs, or accessible attachment text. The prior AR02 record and A01–A07 addendum describe the implemented concerns. The following matrix uses provisional row numbers for that reconstruction. It cannot establish the original requirement numbering or wording.

| Row | Requirement concern | Prior AR02 evidence or gap | AR02-R evidence |
| --- | --- | --- | --- |
| R01 | Objective interpretation | Required explicit selectors. Free-form intent had no interpretation result | A bounded architecture profile proposes six categories. Other text returns `UNRESOLVED` |
| R02 | Reviewed intent | Normalized typed input without profile review | A caller reviews the exact objective profile, version and repository IDs by digest |
| R03 | Requirement identity and association | Repository, category, optional scope and suffix only | Stable objective-bound ID and explicit scope, disposition and resolution state |
| R04 | Capability authority | Used registered path matchers and versioned mechanisms | Same capability source and category distinctions, with unresolved mechanism gaps carried after publication |
| R05 | Scoped planning | Existing AR01 boundaries and bounded inventory | Preserved scoped results and explicitly reported omissions and inventory truncation in readiness |
| R06 | Structural readiness | Approved identity and changed or missing proof were displayed without a distinct current-proof flag | Current structural proof now follows AR01's exact evidence and declaration conditions |
| R07 | Required, optional and deferred work | No disposition or requirement-level deferral | Required, optional and deferred dispositions are preserved through planning and assessment |
| R08 | Aggregate objective readiness | Operational readiness and scoped rows only | Independent objective readiness distinguishes source, approval, interpretation, capability and structure gaps |
| R09 | Governed execution | Kept existing G03/G04 plan and G06 intake | Same plan and queue, with no authority granted by objective review or coverage intake |
| R10 | Post-generation and publication | No scoped assessment of actual knowledge | Guided assessment separates plan, inspected coverage and positive evidence in the exact published revision |
| R11 | Evidence and limits | Pinned public preflight showed unsupported protocol and approved structure | Public repeated measurement and fresh governed publication evidence preserve unknown completeness |

## Design and affected contracts

- `ingestion_plan.py` interprets only the reviewed versioned architecture profile and the existing bounded explicit contract. Requirements default to required, with `required: false` for optional work and `deferred: true` to leave the requirement open.
- `lifecycle.py` adds objective readiness to the same reviewed plan. A missing source or approval remains an operational matter. Unsupported knowledge is an objective gap and does not block eligible ingestion alone.
- `guide assess SESSION` uses the existing session, exact plan, source authorization, checkout binding, registry revision and policy. Prior to publication it can report inspection metrics for sealed contributions and withholds positive evidence. After independent approval and publication it checks the proposal, publication revision, contribution ledger and evidence snapshot. It reports only scoped positive witnesses or unresolved, unsupported, deferred or unknown knowledge. A superseded publication is stale for this assessment.
- A published source-backed positive can exist alongside missing knowledge. The assessment never declares category-wide completeness from a match, successful execution or absence of unresolved references. Static declarations describe source, and same-repository provider resolution in the assessment requires visible proof for both endpoints on the approved snapshot. Cross-repository proof sufficiency remains unmeasured by this assessor.
- AR01 source evidence and F03 scoped inspection metrics are reused. Changing or removing structural evidence leaves the canonical identity in place and blocks a positive structural result at the new snapshot.

## Validation and reproduction

The focused tests exercise objective review, optional and deferred dispositions, scoped limits, changed or missing AR01 evidence, and denied source access. The fresh CLI fixture performs source approval, generated deterministic extraction and ledger verification, independent knowledge approval and publication. Its preflight, inspection and publication assessments are saved separately from the canonical graph. The public replay holds the Online Boutique pin and graph revision constant and counts actual snapshot reader calls on two consecutive preflights.

```powershell
python -B -m unittest discover -s tests/v5 -q
$env:PYTHONPATH = 'tests/v5'
python -B -m unittest test_ingestion_plan test_cli.CliTests.test_acquisition_objective_review_and_governed_publication_assessment -v
```

Set `KGE_AR02_R_SYNTHETIC_EVIDENCE` to an output path to archive the fixture results. The public replay script takes the existing authorized AR01 run directory and a fresh output file. Run it with the engine root on `PYTHONPATH`. Fixture principal material stays in the local run directory.

### Observed results

- **A, C and D.** The objective-only CLI fixture proposed six requirements and derived them after review. A wrong review digest failed. The explicit execution then progressed from `PLANNED` to `INSPECTED` to `PUBLISHED` on source pin `c0bb782d8b075e07cd624063bbf63a06c8cfb419`. Before publication the assessment withheld positive witnesses. After publication the API had `VERIFIED_POSITIVE` evidence and unknown category completeness, configuration remained `INSPECTED`, optional runtime knowledge was `UNSUPPORTED`, and required delivery remained `DEFERRED`. The aggregate was partial. The fixture used deterministic extraction receipts and independent knowledge approval. It did not use a model verifier. [Fresh publication and assessments](../reports/adaptive-onboarding/ar02-r/synthetic-publication.json)
- **B.** With the pinned Online Boutique source, two final preflights produced identical plans and reported partial objective readiness despite approved `adservice` structure and recognized build facts. The shared Protobuf declarations and the deferred checkout Go calls and resolution lacked a registered capability. The public history and graph revision remained unchanged. [Public planning evidence](../reports/adaptive-onboarding/ar02-r/online-boutique-final.json)
- **E and F.** Unit regression coverage retained the same approved module ID when its proof changed or disappeared. Both states required structural review and yielded no positive witnesses. Scope and inventory truncation prevented a potentially establishable objective result. A caller without access could not read the guided assessment, revoked source authorization made the prior assessment stale, and preflight without an approval returned no acquisition jobs.
- **Compatibility.** The saved prior AR02 plan returns `ASSESSMENT_STALE` when used with the new assessment command. Replanning accepts the existing requirement inputs and can retain eligible contribution reuse. The archive and canonical graph were preserved. [Legacy plan probe](../reports/adaptive-onboarding/ar02-r/legacy-plan.json)

### Structural assessment cost

The two final authorized Online Boutique preflights took 35.521 and 34.529 seconds. Each made 166 calls to `SnapshotReader.read` over 128 distinct paths. An earlier instrumented pair made the same reads in 30.098 and 28.059 seconds. The original AR02 artifact reports 46.514 seconds for its authorized preflight. The recorded timings used different concurrent conditions, and the original AR02 run did not count source reads. These measurements do not establish a speedup. No cache was introduced. Matching snapshot and registry identifiers alone do not establish that the current actor, checkout binding, redaction context and structural evidence can be reused safely. The ordinary preflight still revalidates against the current authorized checkout. [Initial AR02-R measurements](../reports/adaptive-onboarding/ar02-r/online-boutique.json)

[Implementation checkpoint](../reports/adaptive-onboarding/ar02-r/checkpoint.json)

### Regression results

On Windows x64 with Python 3.14.3, the isolated digest-matched baseline passed all 131 tests in 234.576 seconds. The final tree passed all 134 tests in 253.448 seconds with no failures or skips. All five focused tests passed. Headless Chrome exercised the existing public export and a freshly generated synthetic explorer fixture. Both passed. [Browser results](../reports/adaptive-onboarding/ar02-r/browser-regression.json)

## Remaining boundaries

Protocol-specific extraction, new ontology types, deployment and runtime evidence, and explorer work are outside this task. Objective profiles are deliberately narrow, cross-repository proof sufficiency and semantic recall remain unmeasured, and no reviewer or release acceptance is asserted.
