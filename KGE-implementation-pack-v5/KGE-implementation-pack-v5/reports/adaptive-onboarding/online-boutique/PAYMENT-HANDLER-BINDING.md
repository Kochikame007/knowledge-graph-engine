# GATE-01 Developer evidence for payment handler binding

The implementation checkpoints are based on `65d6f4c11ad9db486b590538806ad3f34a79465d`. The [approved task](../../../tasks/GATE-01-payment-handler-binding.md) requires independent QE on the final implementation checkpoint before the Architect records a disposition.

## Implementation

Native independent verification establishes the CommonJS startup import, static descriptor loader, explicit gRPC registration and cited handler declaration. It requires an independently verified operation on a distinct shared descriptor and compares the namespace, service, unary RPC signature, Protobuf syntax and message definitions reachable from the request and response. Multiple candidate occurrences or an unproved correspondence leave a coverage gap. Reconciliation uses the approved registry paths to verify the handler and local descriptor belong to the same module and the target declaration belongs to repository scope. The normal verification ledger binds those inputs to the same repository and snapshot.

Independent QE's first review at `a7fb90804f04a60519081b2bfa78e75f76fa110b` showed that reassignment through the server class, descriptor loader or startup import could survive the proof. The correction restricts uses of those values to the recognized static statements. It also checks the recursively referenced local Protobuf message definitions. Developer replay of QE's original synthetic probes produced one passing binding for the unchanged positive and zero edges for each of the six negative controls.

QE's second review at `4577edb0962c21a49a7960d584cce4c678e2291b` found that a constructor field could shadow a method and a startup script could rebind CommonJS `require`. The shadowing correction rejects constructor field collisions with class methods and restricts references to `require` to literal calls. Developer replay of the unmodified QE increment preserved all three positives and rejected all five negatives, including both constructor shadows and the rebound startup import. [Independent correction review](PAYMENT-HANDLER-CORRECTION-QE.md)

QE's review at `714862fa8cddfa36e6d4f26ef533c81c2144fe99` found that a direct literal call could still be redirected through `module.require`. The startup file must now avoid references to the CommonJS module object, and the server file may use it only for the recognized class export. The proof rejects both the `module` and `node:module` built-in spellings and excludes direct access to the loader through Node's process object. The unmodified QE probe preserves its original positive and rejects both the startup import and descriptor loader substitutions. [Independent shadowing review](PAYMENT-HANDLER-SHADOWING-QE.md)

The contribution uses the existing semantic ontology 1.2. Reconciliation gives the participating registry module its repository technical owner while retaining its approved application membership. The canonical contract, operation and schema identifiers are preserved.

QE's review at `7c43d36cf8a85219e76713cee0eb2575afc8f467` showed that escaped JavaScript identifiers could conceal a loader rewrite. The lexer now admits unescaped ASCII identifiers in executable code and rejects unsupported characters before checking import authority. It also rejects legacy HTML comment markers and keeps JavaScript line terminators from extending a line comment over executable text. The template subset accepts literal text, simple identifier interpolation and `JSON.stringify` of a named value or member path. It exposes each supported interpolation's tokens to the same reference checks as ordinary code. Assignments, nested templates and other interpolation expressions leave the proof unsupported. Comments, ordinary strings and escaped interpolation markers retain their inert text. [Independent authority review](PAYMENT-HANDLER-AUTHORITY-QE.md)

QE's review at `82bce4a88dd87e37488f11dca154b7547625c8a4` showed that a line terminator could end the loader's `return` before the call the proof expected to return. The lexer now records line terminators in whitespace and comments separately from citation line numbers. The proof requires an explicitly terminated load declaration and a return operand on the same JavaScript line as its keyword. Same-line comments and line breaks after the operand starts are supported. The source reader normalizes CRLF and CR to LF. The lexer detects all JavaScript line terminators inside block comments and declines unsupported standalone characters. The adjacent import, constructor, registration and export patterns already require explicit semicolons and use no matched statement with a restricted line break. [Independent lexer review](PAYMENT-HANDLER-LEXER-QE.md)

QE's review at `bd8127ebdfad7f6a0f4bff7537ae8b0278424c28` showed that earlier CommonJS returns could bypass otherwise matching startup and export syntax. The proof now walks module statements in source order. Startup requires reachable imports and descriptor root before construction, followed by a direct `listen` call. Server proof requires a reachable class declaration and imports before its direct export. A bare module return ends the reachable prefix. A return after the required statements still passes. Braced conditionals are supported when all branches fall through. The bounded prelude covers directives, simple constant declarations, assignments, calls, and named class or function declarations. The proof skips inert function bodies and declines executable references to locally declared functions, loops, throws and other unsupported control flow. The proof assumes normal completion of supported external calls as described below. [Independent return review](PAYMENT-HANDLER-RETURN-QE.md)

QE's review at `b696c125076bcda200ab108eaec6a67cda687f5c` found that eager class elements could prevent startup or export from completing. The module walker now uses the existing method recognizer for every class it reaches, including classes unrelated to the handler and classes inside supported branches. The class subset consists of plain named classes, including empty classes, with identifier-named ordinary constructors, instance methods or static methods. Their parameter defaults and bodies remain inert during class definition. Static blocks, fields, computed names, heritage clauses and other unsupported elements prevent the module proof from completing. [Independent reachability review](PAYMENT-HANDLER-REACHABILITY-QE.md)

Developer checks at the intermediate `40260c26b77b40151f7ad5f982179b9584e1d71b` checkpoint found that constructing an unrelated local class could still run a terminating constructor. The module walker now requires each evaluated `new` expression to use a preceding, reachable literal import with no additional references to the constructor binding. Supported external calls retain their documented dependency assumption. The startup server is the only accepted relative import for construction, and the existing exact startup pattern must prove its use. The check applies inside nested expressions and inherits imports into branches without exporting branch-local names. Both reproductions, one before startup and one before export, now fail proof and project zero edges.

The Architect's controls at `ab7a2e32a5fba86a54f4c1e53e5bdb61924b5967` showed that calling a local class's static method could also bypass startup or export. The module walker now declines references to local class bindings in evaluated statements and conditions. The only exceptions are the direct server export and the existing scalar initializer for a proved constructor default. Ordinary method bodies remain inert. Both static-call placements, aliases, argument passing and branch use are covered. The startup and export examples fail native proof, trusted binding and projection.

## Offline publication and query

- Public source commit `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`, tree `a74a104f4f41aad8d50bbb479c1313f4b08dfbbc`.
- Approved registry revision `2cc0e060be9b88b224dca4a915b2866aa90600dfeb70983fd78dae431cb6c636`.
- Published graph revision `rev:f5ebad9f5cde52d94b17a771bba44b3193b72c5840d49647b9251aef0f3cb34b`.
- Early publication returned `APPROVAL_REQUIRED`. A separate reviewer approved the staged digest, and the publisher activated it.
- Graph-only discovery of `Charge` returned `semantic-operation:2071d5165d3ce164da881753babe83025a71dbb2c450f8b701dd04ef6b6bc3c1`. One incoming `IMPLEMENTS_OPERATION` hop returned `HipsterShopServer.ChargeServiceHandler`, `semantic-symbol:c46463e1097074985a13ab1f0c14b6655da3deb56e07d57d95c5693f11860293`, owned by `module:62cf1f97fba440c837845369ae6aa4f85f0d360d05101939e484f8484cd4821e`. The edge points from handler to operation and has ID `assert:fab6a08321bbee33481b35e25a6e22ffadc9086fcfde504a3bde87394ea5699b`.
- Discovery and traversal ran with snapshot reads intercepted and recorded zero calls. The request and response schema edges still point to `ChargeRequest` and `ChargeResponse`. The existing BENCH-02R comparator matched all six frozen payment facts against the published graph.

The replay independently rehashes all five edge citations outside the graph query against the pinned Git blobs, using LF-normalized UTF-8.

- `protos/demo.proto`, whole file, `b1f2fa42c0a9305211bf51fba7d8b5832cd3defd7b8855c327ebd5b1f0f86884`
- `src/paymentservice/proto/demo.proto`, whole file, `850feb8b21f5e40adc72d86f85f0c978f460e7d6e0735994ea3dff08228ea57a`
- `src/paymentservice/index.js`, whole file, `d80c28bb507bead5518bcbba8189aec35b0a515a0a31ac20430ee6b80cef30c7`
- `src/paymentservice/server.js`, whole file, `5a343b700277f070977293f9dc5ff359405b8a8979478abaa957c60ca95a204d`
- `src/paymentservice/server.js`, line 41, `851f22e9239357b9f42a1755ef3ef4ba0812e694b2d5426d8c7a5ab1ac853f85`

## Replay

From the KGE checkout root, use Python 3.14 and the already available clean public checkout and approved registry. The script creates a fresh temporary KGE workspace. The frozen payment reference stays outside both scripted role exchanges.

```powershell
$pack = 'KGE-implementation-pack-v5/KGE-implementation-pack-v5'
$source = 'demo-output/qa-2026-11-28/online-boutique'
$registry = 'demo-output/online-boutique-supervised-qe/deterministic/knowledge/config/scope.json'
$reference = "$pack/reports/adaptive-onboarding/bench-02r/online-boutique-payment-reference.json"
$env:GIT_CONFIG_COUNT = '0'
$env:PYTHONPATH = '.'
python -B -m unittest discover -s tests/v5 -p test_node_grpc_proof.py
python -B "$pack/reports/adaptive-onboarding/online-boutique/payment_handler_replay.py" $source $registry --reference $reference
python -B -m unittest discover -s "$pack/reports/adaptive-onboarding/bench-02r" -p test_compare.py
$env:PYTHONPATH = 'tests/v5;.'
python -B -m unittest test_node_grpc_proof test_adaptive_verification test_adaptive_source_witness test_semantic_foundation test_shared_ownership test_evidence
```

The approved registry file SHA-256 is `94b0805ba0556a9ef3c2664e662ec53187f68c7e1ecc8eaadad385d804fa3510`. The frozen reference file SHA-256 is `70874b3dc2cd3f7426d09ee49bd37cf62daab7c555ef5689db039c995e00c3fd`.

## Controls and limits

All seventeen focused tests passed. The synthetic `depot.rpc.Worker.Deliver` control binds explicitly to `Bridge.handleJob`. Absent, commented, wrong and duplicate registrations, a similar unbound helper, a rewritten handler, conditional export, dynamic or mismatched loader paths, missing startup, a mismatched or repeated RPC, conflicting shared occurrences, unapproved ownership and invalid citations supply no passing binding. The proof also rejects a missing or differently typed message referenced by an otherwise identical request. The published-handler replay rejected a stale snapshot citation with `EVIDENCE_CHANGED` and revoked read authority with `ACCESS_DENIED`, both before reading a blob.

The seven unchanged QE probes under `demo-output/payqe`, `demo-output/payfixqe`, `demo-output/payshadowqe`, `demo-output/payauthqe`, `demo-output/paylexqe`, `demo-output/payreturnqe` and `demo-output/payreachqe` produced zero edges for all 59 negative cases and one edge for each of the 21 positive cases. The four additional placements exercise a local constructor and a local static method before startup and before export. All four yielded no native support, trusted binding or projected edge. The inert ordinary method and return after export still produced one edge each. The probes use Node only for syntax checks and read synthetic variants as text.

The recognizer supports the bounded static CommonJS and local unary Protobuf registration shape exercised here, with regular fields and top-level message types defined in the same descriptor. The proof assumes the standard Node CommonJS loader and the declared behavior of external packages. It inspects the cited startup and server files and leaves external package internals, preload hooks, runtime mutation, dynamic registration and general JavaScript or Protobuf resolution outside its qualification. Scripted roles exercise KGE intake, verification and publication offline. Independent QE and Architect disposition are pending.
