# INT-01 guided HTTP proof admission · independent QA

**HOLD `c0858e992e201792bf59d154db16d08d303621fd` for provider uniqueness.** Ordinary guided admission reproduced the declared Sock Shop path, and its source, role and publication controls passed. A competing Spring POST written with legal whitespace after the annotation marker was omitted from the provider proof and left a binding eligible for publication.

## Governed replay and controls

The frozen Windows archive used Python 3.14. The positive public fixture checked front-end `52dee656f4423be041619bbb090205f912e00113`, carts `f4e80051668c6a83359c41b03a27baefa590adc8` and microservices-demo `9dff06fae4981921caec6a62393a6ebfce4b3e3f`. Only the enrolled front-end and carts pins contributed. Separate caller and provider proofs published the expected conditional binding `binding:6b3a465e1972402a36893b00f7fd03eed599a12257808a2c4d285b42c2eaf118` at `rev:dc2a04bbfc88d7287ccb98d8fbd0860791d7975474f0e43bce8535e615ffd604`. The fabricated positive also published one binding. Both used two scripted exchanges per role and returned the correct `INVOKES` and `HANDLED_BY` hops in both directions with opt-in. Default queries did not traverse the conditional path. Denying every decisive citation separately removed the path. Both query source readers were blocked with zero calls.

All 11 documented controls reproduced. Outside, expanded-range and malformed requests stopped after the first callback without delivering excerpts. Stale digest blocked preflight before any callbacks. Mismatched proposals, missing independent witnesses, unsupported authority, mapping and route ambiguity, and unsupported resolver or waterfall variants published no binding.

Independent preflight tests changed the caller enrollment pin, changed only the verifier identity, and denied only the verifier destination. They reported `GUIDED_HTTP_SCOPE_MISMATCH`, `INVALID_GUIDED_HTTP_PROFILE` and `VERIFICATION_EGRESS_DENIED`, respectively, with zero role callbacks. In the success control each proposal first rejected activation with `APPROVAL_REQUIRED` and then published after separate review and approval. Each role made two calls with four enrolled reads and zero measured calls. The persisted assessment marked usage `UNAVAILABLE_OR_PARTIAL` for both roles and completeness `UNKNOWN`.

The focused suite passed 61 of 62 cases in the regular sandbox. The unchanged source redirection case stopped at fixture junction creation and passed separately from the same frozen archive with permission for its temporary junction.

## Held-out provider competitor

The fabricated provider paired its ordinary `EntryController.java` with a second public `OtherController.java` declaring the same POST route and method under the same Spring imports. Both exact pins went through ordinary source approval, independent caller roles and review.

- Identical method annotation spelling `@RequestMapping(...)` in the competing controller withheld the binding.
- Writing only the competing method annotation as `@ RequestMapping(...)` published one binding at `rev:8274b32b03b870c648f42057d6848f5175e31fbda27444f42a8e1961b8ba66df`, on provider pin `deb7e63d07fcbb5680e0c67d851c729688c34bcf`. The resulting conditional trace was queryable with both readers blocked.

Java allows whitespace between the marker and annotation type. The provider inventory recognizer in `kge_v5/proof/guided_http.py` requires immediate characters after `@`, so it silently misses the competing method and reports a unique provider. The ordinary Spring parser also supplied only the original candidate on this path. The smallest acceptance regression is to withhold the binding for both token-equivalent spellings, while preserving the existing pinned positive. [Java Language Specification §9.7.1](https://docs.oracle.com/javase/specs/jls/se25/html/jls-9.html#jls-9.7.1)

Use the [reported replay commands](GUIDED-HTTP-PROOF-ADMISSION.md#offline-replay) with `GIT_CONFIG_COUNT=0` and `PYTHONPATH=.;tests/v5`. For independent tests add the frozen report folder to `PYTHONPATH` and run `demo-output/guidedpairqe/http-annotation-spacing.py ordinary`, then `spaced`. Run `http-guards.py` for `scope`, `identity`, `egress` and `approve`. Outputs are under `demo-output/guidedpairqe`. No inference, application execution, public-source relay, policy change or workflow dispatch occurred. Host isolation and real-source admission remain held.
