# Verified local reader Developer checkpoint

Implementation `37b2beb9c192f2a4f656637ee4ae6f3204382644`, engine tree `1ef61d1125cbfe64382a6eed159ac1c2a8dd2bdb`. [Approved scope](iteration-1-verified-reader.md) · [Operator instructions](iteration-1-go-repo-graph-operator.md#open-the-verified-reader)

## Reproduce

```powershell
$env:PYTHONPATH = '.;tests/v5;demo-output/clock-tree-sitter-trial/deps'
$env:GIT_CONFIG_COUNT = '0'
python3.14 -B -m unittest test_local_go_reader test_local_go_answer test_local_go_graph test_source test_evidence test_query test_compiler test_explorer test_model_provider
python3.14 -B docs/iteration-0-schema/validate_minimal_repository.py
$bundlePath = 'demo-output/iteration-1-reader-dev-37b2beb/fabricated-bundle.json'
$revision = 'rev:1b1211dcb9ce74d1381397b67108489ce963b438306306f44ad35d5b693d98ba'
python3.14 -B -m kge_v5 go-graph read $bundlePath --revision $revision --output demo-output/reader-replay path sym:Intake sym:Store
```

Open `reader.html` from the output directory. Use the independently frozen bundle, revision and structured query for the integrated gate. The optional reader arguments are `--ollama-url http://127.0.0.1:PORT --retain-model-evidence` before the query mode. For that gate, use the separately qualified disposable cloud-disabled daemon and exact model. The reader verifies daemon version, cloud status, model tag/digest, Windows RAM and NVIDIA VRAM, and post-reply loaded identity, context and GPU residency. QE independently owns process identity, launch admission, source approval, bounded execution and teardown.

## Explanation boundary

- The reader writes canonical JSON and offline HTML before trying the provider. Canonical answers, optional validation, request capture and raw replies are separate files. Omitted, declined, unsupported or failed explanations leave the same canonical facts visible.
- One complete unambiguous path or a complete scoped direct caller list with two to 24 steps can offer a selection. The prompt contains short relationship and citation aliases, the result identity and a fresh bound request identity. It carries no file or symbol names, source excerpts, free-text query, tools or benchmark inputs. The response can choose one offered handle or abstain. A handle replays the exact verified edge, endpoints and citation already in the result. KGE renders a sentence about the step's path position or caller scope and attaches the pinned citation. The model does not write the sentence or the citation.
- The single inference request uses `/api/generate` with `raw:true`, a closed JSON response schema, streaming, truncation and shift disabled, and the Meta Llama 3.2 instruction wrapper. The pinned Ollama server passes the raw prompt to completion without applying a template. Llama's byte-level BPE gives an upper bound of one token per input byte, with two additional tokens reserved. A fabricated maximal 24-step/48-endpoint offer yielded a 2,792-token upper bound and a 4,055-byte request. Admission caps the bound at 6,000 tokens and the request at 10,000 bytes and checks provider-reported counts afterward. [Pinned Ollama route](https://raw.githubusercontent.com/ollama/ollama/v0.40.21/server/routes.go) · [Meta instruction format](https://github.com/meta-llama/llama-models/blob/main/models/llama3_2/text_prompt_format.md) · [Meta tokenizer](https://github.com/meta-llama/llama3/blob/main/llama/tokenizer.py)
- The profile pins Ollama `0.40.21`, `llama3.2:latest` digest `a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72`, context 8,192, output 384, temperature zero, seed 41, and a single 120-second deadline. Preflight requires at least 1,600 MiB free RAM and 4,500 MiB free GPU memory. The existing HTTP write guard checks the 600 MiB RAM floor and remaining deadline before writes. The installed runner must report that at least 80% of model bytes are GPU resident. Developer verified the cap and wire shape offline. Effective live token usage and bound confirmation belong to the independent gate.

## Developer validation

72 regression and compatibility tests and 22 unchanged schema checks passed. Fabricated response controls covered stale or swapped request/result identity, invented handle/endpoint/citation combinations, abstention, nonloopback rejection, cloud enabled, wrong model, low headroom, timeout, effective context mismatch, token overshoot, ambiguous paths, incomplete queries, static no-match and runtime unknown. The reader escaped untrusted graph text and kept raw output outside HTML.

The ordinary CLI export, accepted fabricated response and headroom refusal emitted identical canonical SHA-256 `5a92b8afcf6fd9a4350ab9e9fe66f8a187f5f10533872060d73ee2b163964135`. The accepted fabricated focus explained step two and its exact citation, and the denied case made zero provider requests. [Offline viewer](../demo-output/iteration-1-reader-dev-37b2beb/offline/reader.html) · [Fabricated explained view](../demo-output/iteration-1-reader-dev-37b2beb/recorded/reader.html) · [Verification](../demo-output/iteration-1-reader-dev-37b2beb/verification.json)

The schema, governed lifecycle and GitHub workflow files were preserved. The Developer replay used fabricated fixtures and a mocked transport. The real browser, held-out source and oracle, exact disposable daemon and live local explanation remain QE's integrated qualification.

## Explanation correction replacement

Implementation `984ad2aaa509ba31c4693bf0456078a9e35a5dd5`, engine tree `f58a1950d5e4e1af12bcc42e3ca6744315337e15`. Use this replacement for the held model leg. The ordinary reader still writes the canonical result and offline page first. To authorize sending only licensed public verified symbol names, add `--allow-public-labels` to the existing optional `--ollama-url` invocation.

The response now requests an ordered list of one or two actual sentences. Each binds a claim ID and its exact ordered support handles to one of two source-derived phrasings. A path claim uses both original adjacent call edges. A caller claim uses the named caller, target, and exact scoped call sites. The model can choose and order claims and pick the wording. The renderer uses the validated reply text in that order and attaches every citation from the canonical graph. The offer includes no source paths, source ranges, raw blobs or benchmark inputs. Unsupported or ambiguous labels and out-of-budget requests leave the canonical view available.

Rerun the same suites and schema runner above. 74 regression and compatibility tests and 22 schema checks passed. Controls included the previous highlight-only reply, missing and reordered supports, a different claim's valid support and sentence, false adjacency, invented ranks, stale binding, partial validity, public-label denial and the adapted successful caller and path responses.

The corrected offline export, adapted explanation, legacy highlight and mispaired-support controls reproduced the original canonical SHA-256 `5a92b8afcf6fd9a4350ab9e9fe66f8a187f5f10533872060d73ee2b163964135`. The adapted fabricated packet had a 1,097-token prompt upper bound. The valid two-hop sentence rendered both graph citations. The old highlight and swapped-support response were withheld in full. [Adapted reader](../demo-output/iteration-1-reader-dev-984ad2a/adapted/reader.html) · [Verification](../demo-output/iteration-1-reader-dev-984ad2a/verification.json)

The pinned Ollama transport and resource limits are unchanged. Developer used fabricated replies and made no provider request or held-out source access. QE owns the one integrated replacement replay.
