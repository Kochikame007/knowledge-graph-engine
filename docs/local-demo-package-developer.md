# Windows local demo · Developer handoff

The PO-05 candidate is `3ea51699e75d36e997426df75d9c1949e4a68714`, with the accepted engine tree `a4c1575ed1f1982ff1d649e1f51721de73cc7203`. [Approved scope](local-demo-package.md)

- The ZIP has 144 files and 375,863 bytes. SHA-256 `edc23e5aa5b83df7b2b509235a22c1ca5cc9b9c8d8b15b88be5e7ff3fb457883`. [Windows demo ZIP](../demo-output/po-05-dev-3ea5169/KGE-Windows-Local-Demo.zip)
- The listing enumerates the 143 payload files with sizes and SHA-256 values. The remaining entry is the generated `BUILD.json` at SHA-256 `85ac300dfd38e921ce6c1d5b306511e83e92da03f7799730a3f6a88a2a6de052`. Listing SHA-256 `56b9f2cbcf3ec7675126069ed5b3c97903d1dfd92d2f60bb925c28d7f434e17a`. [Package listing](../demo-output/po-05-dev-3ea5169/package-list.json)
- The Developer replay record contains the fabricated roles and run identifiers. Pairing material stays in the local terminal during use. SHA-256 `c929db6472d8cc61012fc2279eba5ab6729ec5efbc5368554870268362afc471`. [Sanitized browser record](../demo-output/po-05-dev-3ea5169/developer-browser-record.json)

## Launch and stop

Extract the complete ZIP to a fresh short path such as `C:\k`. Open PowerShell in the extracted folder and run `.\Start-Demo.ps1`. Windows, PowerShell, Python 3.11 or newer, Git for Windows 2.29 or newer on PATH, and Microsoft Edge are the operator prerequisites. The replay used Windows build 26200, PowerShell 7.6.9, Python 3.14.3, Git 2.45.1.windows.1 and Edge 158.0.4370.45. The launcher checks locally for installed tools and leaves host settings unchanged.

Type the desired role in the launch terminal to obtain its local URL and one-use pairing code. Pair all five roles at the start. Follow the role steps in the [shipped quickstart](../local_demo/README.md) from source selection through the reader. Type `restart <role>` to replace that role's pairing while keeping the current run. After the current browser action finishes, type `quit` to close the demo listeners and close their tabs. The launcher prints the run-owned temporary folder for optional inspection and later removal.

## Rebuild and replay

Run from the exact source checkpoint. Node 24.15.0 drove the Developer Edge replay and is unnecessary for operators. Use a new archive path for a rebuild.

```powershell
python -B tools/build_local_demo.py 3ea51699e75d36e997426df75d9c1949e4a68714 $archive
python -B tests/v5/local_demo_package_replay.py $archive $edgeExe
```

The rebuild reproduced the archive byte for byte. Pinning Git archive line endings to LF avoids host-dependent conversion of the approved fixture bytes. The shipped frontend and backend generated pins `adabda5db8cc7274284a78390fa0ae83a501a1e2` and `99080f325a5281c716bb6888ad874420564d61e4`.

The Developer replay ran the shipped PowerShell entry from a disposable short extraction under the Windows temporary directory. It verified an actionable missing-Git message and rejection of a modified fixture before run state was created. A successful launch had no session, plan or publication. Edge paired five distinct roles and completed one durable creation and eight lifecycle actions. It verified denial of reader evidence, both directions of the cited trace, three rehashed citations and zero external page requests. The reader completed with both fabricated checkouts held out of reach. The packaged configuration contained no model profile or model grant.

The Developer fixture reached publication `pub:4651fb821b7da6804a5158b17f60c11e0e8d9ba408ebb8ac10c4d4cc949119a4` at revision `rev:adffd0c0448fd68958c770a64701e19c656a38ae2fedc8ddf38f9ffd9359614e`. `quit` closed all five listeners. The extraction's file hashes remained identical after the run. Generated repos, state and browser profile stayed outside the extraction. The accepted GetaBreak walkthrough and downloaded finding rehashed unchanged. Independent QE owns the integrated package verdict, including the unsupported collection control.
