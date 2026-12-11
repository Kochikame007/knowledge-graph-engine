# Orrbit graph-tool Developer handoff

The graph-tool session uses the accepted topology reader and requires the exact revision of the topology plus its bundle and declaration companions. The first request contains a fixed graph-tool instruction, the exact question bytes decoded as UTF-8, and tool schemas. Its first turn has no graph results, seed or question-to-query mapping. There is no repository checkout input.

The tools find nodes, inspect offered nodes, links and citations, page through neighborhoods, find a short declared path, check an exact page/method/route, and report runtime uncertainty. Search can use node kind, label, path, handler, entry point or exact HTTP filters. Incoming walks retain the graph's original edge direction. A scoped link no-match can include a separately cited declared endpoint. Runtime, effective routing and authentication remain unknown. Incomplete pages return a cursor. For ambiguous paths, traverse the neighborhoods or pass an already offered target. Only handles issued in the current session may be used, and a batch is validated against the handles available before that turn. The transcript maps handles to canonical IDs. Tool replies carry compact pinned locators.

## Installed route gate

The native candidate uses the pinned Ollama 0.40.21 chat tool contract and the approved Llama 3.2 digest. The documented wire form supplies tools to `/api/chat` and carries the selected call and returned tool result into the next message history. The pinned server source shows that `_debug_render_only` returns the rendered chat template before completion. These upstream checks establish the intended API behavior. [Ollama tool calling](https://docs.ollama.com/capabilities/tool-calling) · [Pinned server implementation](https://github.com/ollama/ollama/blob/v0.40.21/server/routes.go)

No Ollama process was running during Developer verification. The installed route, model template and real native tool-call behavior therefore remain unqualified. No daemon was started. QE owns the source-free probe on its approved disposable loopback route and the live comparison after the installed gate. No alternate transport is enabled.

The probe checks free RAM and VRAM, cloud-disabled status, daemon version, exact local model digest, completion and tool capabilities, and the Llama byte-level tokenizer metadata. It uses two source-free renders to verify the fresh tool offer and the ordered assistant invocation and tool result. It checks the loaded model and context after rendering. The resulting template SHA-256 is required for the live command, which reruns the same probe and rejects a changed template. The measured loop uses an exact render-only request before each attempted inference. Those renders contain the same bounded graph-derived labels and locators the corresponding inference would receive. They make no additional model completions and are retained separately. Both dispatches use literal loopback, cloud-disabled admission, the original deadlines and socket cleanup. No redirects or retry.

From the repository root with Python 3.14 and the existing dependencies:

```powershell
$env:PYTHONPATH='.;tests/v5;demo-output/clock-tree-sitter-trial/deps'
$env:GIT_CONFIG_COUNT='0'
python3.14 -B -m kge_v5 go-graph graph-tool-probe --ollama-url $approvedLoopback --output $freshProbeDirectory
$probe=Get-Content "$freshProbeDirectory/probe.json" -Raw | ConvertFrom-Json
$probe
```

Only after QE approves the installed evidence and freezes its four question files and original rubric, use separate fresh output directories for the independent questions:

```powershell
$artifact='demo-output/iteration1-application-topology-qe/orrbit-915d2f7'
$revision='topology:ab404a8cf17f0d6bd79f01c1b70d106f940bed55c733426c2e250fb035985475'
python3.14 -B -m kge_v5 go-graph graph-tool-session $artifact --revision $revision --question $exactQuestionFile --ollama-url $approvedLoopback --template-sha256 $probe.templateSha256 --output $freshSessionOutput
```

One session has a shared 120-second deadline, at most 6 measured turns, 8 graph calls, and 2 calls per turn. It admits at most 16,000 bytes per chat request, 80,000 combined rendered and measured chat request bytes, and 16,384 bytes per chat response. The exact untruncated render supplies a conservative UTF-8 byte bound plus two special tokens for the pinned Llama tokenizer, with a 7,600-token input bound per turn and 30,000 aggregate input tokens. Measured counters are retained. The context is 8,192 with truncation and shift disabled. Generation uses temperature 0, seed 41 and at most 384 tokens per reply and 1,536 generated tokens cumulatively. Tools return up to 4 records per page, 192 session handles and 3,500 bytes per result. A denied or exhausted session records its stop and has no fabricated final answer. QE owns disposable process cleanup.

## Offline replay and verification

Run this neutral scripted fixture to build a fabricated graph and capture a three-turn transport simulation. The captures include the original question bytes, schemas, request/response bytes, chosen calls, tool results, usage, canonical handle IDs and verbatim final text.

```powershell
$env:PYTHONPATH='.;tests/v5;demo-output/clock-tree-sitter-trial/deps'
$fresh='demo-output/graph-tools-neutral-repro'
$fixtureRev=@'
from pathlib import Path
import sys
from test_local_graph_tool_session import prepare
root = Path(sys.argv[1])
root.mkdir()
_, _, reader, _, _, result = prepare(root)
assert result["status"] == "final" and result["dispatchAttempts"] == 0
print(reader.graph["revision"])
'@ | python3.14 -B - $fresh
python3.14 -B -m kge_v5 go-graph graph-tool-session "$fresh/graph" --revision $fixtureRev --question "$fresh/question.txt" --replay "$fresh/captured" --output "$fresh/replayed"
python3.14 -B -m unittest test_local_graph_tool_session test_local_topology_reader test_local_application_topology test_local_go_declarations test_local_go_coverage test_local_go_graph test_local_go_answer test_local_go_reader test_model_provider test_source test_evidence test_query test_compiler test_explorer test_extraction test_declarative_acquisition
python3.14 -B docs/iteration-0-schema/validate_minimal_repository.py
```

The ordinary replay reproduced three turns, two tool calls, and the exact raw final SHA-256 `81de744d845a5f75ce5e358ed1520049fad3a1a950e4354ce97655dc2b436d50` with zero network dispatches. The final schema wire digest was `7f5c2f45b65f9033f512eb411d9a02ac5e0c169bd2b48caadeca4add789bd336`. Intraturn and cross-session handle denials, unsupported tools or arguments, page continuation, exact request and reply rebinding, oversized prompt denial, no retry after failed transport, source-free capability checks and socket cleanup passed. All 148 offline regressions and 22 schema checks passed. The 26 focused reader and provider tests passed after the final runtime tool description change, including both unscoped and offered-node runtime queries. The real graph was opened only as JSON and was paged through 3 UI pages, 39 endpoints, 1 service and 33 files. Its topology SHA-256 remained `e858345cf8c8379e07c077bcd204fbaa53e434a8c70c3a52f67b3fa06ac021f5`.

For the independent gate, keep prior raw replies and the deterministic reader separate. Archive `binding.json`, `tools.json`, the question, HTTP captures, all turn evidence, `handles.json`, `session.json` and `raw-final.txt` when available. The raw final is the model's verbatim content. The host does not fill omissions or award citation credit. Report responses and status even if no answer exists. Use the same four unchanged questions and score only the raw replies under the original rubric. [Neutral replay evidence](../demo-output/orrbit-graph-tools-qualified-offline/replayed/session.json)

## Native preflight compatibility correction

QE's source-free Ollama 0.40.21 capture at `6068228` returned `_debug_info.rendered_template`, `done: false` and an empty message. The captured transcript contained one assistant JSON invocation followed by one `ipython` result and an empty assistant generation slot. Tool schemas belong to the fresh-user branch of this template. The prior probe expected a different response key and repeated tool name in a follow-up.

The replacement validates the exact installed response shape and absence of generation, then checks two separate source-free renders. The fresh user turn must render all seven real graph-tool definitions and the synthetic probe definition. The follow-up must have the expected system and user sections, the exact assistant call name and argument, the correlated result as a distinct `ipython` turn, and an empty final assistant slot. The host keeps the existing bounds, identity, template, resource, and exact transport capture checks. An empty `required` list is omitted in the expected rendered schema as in the pinned Ollama serializer. [Pinned schema serialization](https://github.com/ollama/ollama/blob/v0.40.21/api/types.go#L468)

Developer replayed the exact captured source-free request and follow-up response without opening a socket. The request bytes matched, and the response SHA-256 `19b66af6b96d4a30269be33c86fe59f84e12db568d67a64d5aba79c12bf60056` passed the updated parser and ordered role check. The retained template digest was `966de95ca8a62200913e3f8bfbf84c8494536f1b94b49166851e76644e966396`. The fresh render was tested offline with the installed template's role layout and serialized tool definitions. QE still needs the installed fresh and follow-up capture comparison. [Exact prior follow-up capture](../demo-output/iteration1-orrbit-graph-tools-qe/native-probe-6068228/probe/http-005.response.bin)

```powershell
$env:PYTHONPATH='.;tests/v5;demo-output/clock-tree-sitter-trial/deps'
python3.14 -B -m unittest test_local_graph_tool_session test_local_topology_reader test_model_provider
python3.14 -B -m kge_v5 go-graph graph-tool-probe --ollama-url $approvedLoopback --output $freshProbeDirectory
```

All 27 focused offline regressions passed. QE owns the second command on its approved disposable listener. Check that `probe.json` reports `sourceFreeProbe: passed` and `freshToolSchemaCount: 8`, recheck the exact installed template, and retain the two source-free chat captures. Four measured questions remain unused pending this gate. Developer made no Ollama calls. Generation settings and fallback policy are unchanged.

### Installed schema serialization correction

Independent QE held `9991028` before inference because the installed serializer omitted `parameters.additionalProperties: false` from all eight rendered tool definitions. It also omitted the empty `required` array for `graph_runtime`. The fresh render witness now allows only these two omissions when the expected values are exactly `false` or an empty array. It still compares any explicit value and the rest of each definition, including order. Request schemas and host argument validation remain strict.

The paired offline replay used the exact fresh capture at SHA-256 `eace7d6d126a624f16b14d12dd486ed827f1dce2d0f90116cc2e56056cfcb3e5` and the retained exact follow-up at `19b66af6b96d4a30269be33c86fe59f84e12db568d67a64d5aba79c12bf60056`. The corrected probe reported `sourceFreeProbe: passed` and `freshToolSchemaCount: 8` against the recorded template. Each request matched the captured bytes. Admission and loaded-model checks were stubbed for offline replay, and no socket was opened. The 27 focused regressions passed, including denials for explicit mismatched values, removed nonempty requirements, reordered definitions and added schema fields. [Paired replay script](../demo-output/orrbit-render-schema-dev/replay.py) · [Verification and digests](../demo-output/orrbit-render-schema-dev/verification.json)

Run the paired offline replay with `python3.14 -B demo-output/orrbit-render-schema-dev/replay.py`. Rerun the focused suite and the installed source-free `graph-tool-probe` using the commands above. The four benchmark questions remain unused pending independent installed qualification.
