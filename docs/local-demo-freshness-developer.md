# Freshness demo · Developer handoff

The PO-05 freshness candidate is `beaf95fd65bf124d717345fdb972643a8da5c7de`, with engine tree `25be5dbd39c4357eebc95336bfc8d28ea78bf82b`. [Approved scope](local-demo-freshness.md)

- The ZIP has 149 entries and 384,455 bytes. SHA-256 `f592bb12487bb55c2a4bbcdf691188a5127b5a22e886859bbe75303401adae14`. [KGE-Freshness-Demo.zip](../demo-output/po-05-freshness-dev-beaf95f/KGE-Freshness-Demo.zip)
- The listing enumerates the runtime, entry point, quickstarts and four fabricated sources. Listing SHA-256 `6a15e7eb4e0b83b9d6ee0a705e2e1a65a99095c959a343a66eb62264f1440cb8`. The generated `BUILD.json` has SHA-256 `89ae70d409513d48172c01cea5d174fc4e38b453e44fe87e52be3740ce9f7c8e`. [Package listing](../demo-output/po-05-freshness-dev-beaf95f/package-list.json)
- The Development replay record retains only sanitized fixture actions, publication identities and citation locators. SHA-256 `69b0333a6dbe2559eb801db9e166488a6ec7f3da851d43e5a1576a8b19b34a5f`. [Browser record](../demo-output/po-05-freshness-dev-beaf95f/developer-browser-record.json)

## Launch and reproduce

Extract the full ZIP to a fresh local short path such as `C:\k`. Run `.\Start-Demo.ps1` in PowerShell. Use Windows, Python 3.11 or newer, Git for Windows 2.29 or newer on PATH, and Microsoft Edge. Pair the five roles independently. Follow the bundled README for the baseline, then the freshness walkthrough. Type `quit` after finishing to stop the role listeners. Generated state stays in the run-owned temporary folder printed by the launcher. [Baseline quickstart](../local_demo/README.md) · [Freshness quickstart](../local_demo/FRESHNESS.md)

```powershell
python -B tools/build_local_demo.py beaf95fd65bf124d717345fdb972643a8da5c7de $archive --freshness
python -B tests/v5/local_demo_package_replay.py $archive $edgeExe
```

The fresh-extraction replay used Windows build 26200, PowerShell 7.6.9, Python 3.14.3, Git 2.45.1.windows.1, Edge 158.0.4370.45 and Node 24.15.0. Operators do not need Node or a developer checkout. The source checkpoint rebuilt the ZIP byte for byte.

## Developer results

- The package started empty. The baseline became current for its approved pins. Revealing the single preapproved newer pair changed freshness to stale without creating a run. The existing browser action created the refresh only after confirmation of its exact target and baseline.
- Revoking freshness authority denied a captured create request and withheld scope. An interrupted refresh response required a status reread and preserved the baseline. The publisher had no activation action before approval. Activation produced the second publication and current freshness. The five existing roles completed 16 lifecycle actions and one target reveal. Two creation requests succeeded and the revoked request created no run.
- Baseline frontend/backend pins are `adabda5db8cc7274284a78390fa0ae83a501a1e2` and `99080f325a5281c716bb6888ad874420564d61e4`. The reviewed descendant pins are `9abdf03accfbe297fdc5a14ab5763a026e177807` and `638562dd5ddd579069d8dd3ff6433fc467f43268`.
- The baseline `pub:eec968955fde50867f7e6825b24260db2c6deed5009ce2c7719a59aa4b057894` published `rev:adffd0c0448fd68958c770a64701e19c656a38ae2fedc8ddf38f9ffd9359614e`. The refresh `pub:ddc2ea50387950b98920eddf49df168a9101387c5ca8ed8f45e2efd2ff7c1ec7` published `rev:3fb051b08d7c5faee83eb6f4055e08b2a4c820bd4542649d119dbbf8a747e04d`.
- The published caller changed from `VolumeService.fetch` to `VolumeService.findVolume`. The handler `getVolume` stayed stable. Both published views supplied the conditional trace and all six locators rehashed. Each view survived independently when evidence for the other was denied. A mismatched historical publication ID withheld comparison, and the unsupported collection link stayed withheld in both graphs.
- The reader succeeded with all four checkouts unavailable. Edge saw zero external page requests and the host enrolled only deterministic native profiles. The package denied missing Git and a modified fixture before state creation. Teardown verified closed listeners and unchanged extraction bytes. An additional 11 existing native intake, recorded-failure and publication regressions passed during implementation.
- The accepted Windows ZIP retained SHA-256 `edc23e5aa5b83df7b2b509235a22c1ca5cc9b9c8d8b15b88be5e7ff3fb457883`. The accepted GetaBreak walkthrough still matched its recorded digest. The smoke workflow stayed disabled. Independent QE owns the integrated verdict.
