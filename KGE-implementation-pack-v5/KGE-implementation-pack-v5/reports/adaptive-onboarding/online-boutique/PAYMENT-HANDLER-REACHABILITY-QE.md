# GATE-01 module reachability correction independent QE

**Hold `b696c12` for executable class declarations.** Ordered startup and export now reject the preserved early returns. The proof still accepts later startup and export statements when an earlier class declaration explicitly terminates execution in a static block or invokes a terminating local function at class definition. [Approved scope](../../../tasks/GATE-01-payment-handler-binding.md#architect-hold-and-correction-acceptance) · [Developer replay](PAYMENT-HANDLER-BINDING.md) · [Results](payment-handler-reachability-qe-results.json)

## Pinned replay and regression

QE used an isolated archive of `b696c125076bcda200ab108eaec6a67cda687f5c` on `bd8127ebdfad7f6a0f4bff7537ae8b0278424c28`, normalized Python digest `c07922f3e0c399fd0b8a6936704df041790fba8dbd32adef4ac052567e3fce73`. The increment changes the Node proof, focused tests and Developer report. The comparator and GitHub workflow matched the parent. The approved registry and frozen reference hashes matched the recorded inputs.

The retained replay on Online Boutique source `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712` reproduced the governed publication `rev:f5ebad9f5cde52d94b17a771bba44b3193b72c5840d49647b9251aef0f3cb34b`. Publication before approval returned `APPROVAL_REQUIRED`. Separate reviewer approval and publisher activation succeeded. The graph-only reader followed one incoming `IMPLEMENTS_OPERATION` edge from root-owned `PaymentService.Charge` to the approved payment-module `HipsterShopServer.ChargeServiceHandler`. Both schema directions were correct. QE blocked both reader entry points during the query and independently rehashed all five pinned citations. The comparator remained 6 of 6. Stale and revoked evidence failed before a blob read.

All 28 focused regressions passed, including the eleven dedicated Node proof tests. All 20 comparator tests passed. The six unchanged scripts reproduced 49 zero-edge negatives and 16 one-edge positives. The full V5 suite was outside this incremental run.

## Adjacent reachability controls

- A branch returning or throwing before startup failed closed. A direct invocation of a local function, including a nested invocation through its outer function, produced no binding. Startup using its descriptor root before the import and server export before class initialization were rejected. Fall-through branches, an inert nested function containing a return, an inert ordinary class method, and module returns after the required startup and export all preserved the positive.
- QE prepended an otherwise unrelated class with a static block containing an unconditional `throw` to the startup module. A separate case inserted the same class before the server's only export. JavaScript executes a static block at class definition, so the required later statement is unreachable. Both cases still returned supported native proof, a trusted join and a projected `IMPLEMENTS_OPERATION` edge.
- QE also checked a static field initializer and a computed method name that call an explicitly terminating local function. Those expressions execute during class definition. Both variants still produced supported proof, a trusted target and one projected edge. The module walker advances past the class body without distinguishing eagerly evaluated elements from inert method bodies. [Module statement walker](../../../../../kge_v5/node_grpc_proof.py)

The four false positives were reproduced through the native proof, trusted join and projection on synthetic text. Node was used only for syntax validation. No fixture code ran and no negative graph was published. The remaining requirement is to fail closed on class declarations with proof-relevant evaluation outside the supported subset.

## Reproduction

From the exact archive set `GIT_CONFIG_COUNT=0` and `PYTHONPATH=tests/v5;.`. Run the six preserved probes and `demo-output/payreachqe/reachability-controls.py` for the adjacent controls. Run the retained audit using the Developer replay and the approved absolute source, registry and reference paths. Raw logs, independent script and governed graph are in `demo-output/payreachqe`.

No live inference, source relay, fixture execution, QE production edit, workflow dispatch, push or scope expansion occurred.
