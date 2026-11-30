# INT-03 Petclinic response contract · Developer attribution and design

The second live run at `c11a9d8807d5c364ec7d291b1c0e0c8013b8b47c` gave each role four independently acquired extents and 1,613 source bytes. The frozen wire audit reconstructed both requests and matched both measured attempts. The acquisition reply used `GET` and the verification reply used `get`. Each supplied the correct 64-character suffix for four observations and the method anchor, while omitting the `observation:` prefix. Both supplied the observed route and caller. The graph-only result remained 0/1 at the existing partial revision.

## Reproduction

Use the unchanged `c11a9d8` engine archive as the working directory and set `PYTHONPATH=.` and `GIT_CONFIG_COUNT=0`. Run [the offline attribution control](petclinic_response_shape_attribution.py) with the absolute path to `demo-output/petclinicqe` as its sole argument. It uses temporary source approval state, the existing pinned Angular checkout, the original retained replies and the unmodified native witness verifier. The original capture SHA-256 values are `aeb6569ef35bcda3eac05016ec99e755470735d974bfd999c351fc124282064e` for acquisition and `5be90aa518d3991ddfe7ea23672a2800088eb91d0a241e0bdc70e9b3257cc32b` for verification.

- The unchanged replies failed for both roles. A control restoring only the full observation IDs passed acquisition and failed verification. Changing only the method to canonical `GET` failed both roles while their IDs remained incomplete.
- A control supplying both exact IDs and the canonical method passed each native witness check. Wrong anchor, missing, duplicate or foreign observation, wrong route and wrong method all failed. The controls changed copies in memory. This isolates the contract failures and gives no evidence that a live model would satisfy a revised contract.

## Bounded implementation proposal

Keep Petclinic's independent first reads. Offer short, disjoint role-packet handles derived deterministically from the session, role, checkpoint scope and ordered checked observations. Bind the handle map digest and the exact reserved envelope digest together; bind the source pin and role through the existing scope. A same-packet restart must reproduce the exact map. Expect only a complete, unique set of this packet's handles, and require the anchor to resolve through that map. Reject old full IDs, abbreviated hashes, another role's handles and stale packet handles at the new contract boundary. Native proof continues to check the exact rehashed observations and the decisive call anchor after translation.

In the Petclinic Ollama structured result, enumerate the Angular recognizer's method choices `GET`, `POST`, `PUT`, `PATCH`, `DELETE`, `HEAD` and `OPTIONS`. Enumerate packet-local handle and anchor choices. Give the model the role-local interpretation task and these choices. Preserve route and symbol verbatim. Verify method spelling in trusted host code as well. A canonical method can still fail native proof.

Retain the measured raw role plan. Validate a single deterministic translation to canonical full-ID claims against the submitted handles, then bind the exact packet map and canonical result to the raw reply in the existing terminal attestation. On restart, recheck raw-reply identity, the original map and the canonical terminal result before proof. This keeps schema guidance, request decoding, role authorization and semantic proof separate.

Offline acceptance should run an independent scripted positive through normal checked evidence, governed publication and graph-only traversal in both directions. Also replay unchanged live negatives, individual citation denial, wrong route and method, unknown or stale handle, malformed set and anchor, and restart without resend. Production changes and another live run await Sponsor approval.
