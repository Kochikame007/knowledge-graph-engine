# Online Boutique evidence index

Use source commit `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712` and the engine pin for the claim under review. The comparator scores the supplied published revision against an independently frozen reference.

| Milestone | Accepted scope and evidence |
|---|---|
| Deterministic baseline | [Historical report](REPORT.md), [BENCH-02](../bench-02/REPORT.md), and [graph-only GATE-01](../bench-02/gate-01/REPORT.md) |
| Supervised Protobuf pilot | [Live QE](../bench-02r/ONLINE-BOUTIQUE-LIVE-PILOT-QE.md), [preflight](../bench-02r/ONLINE-BOUTIQUE-LIVE-PREFLIGHT.md), and [frozen payment reference](../bench-02r/online-boutique-payment-reference.json) |
| Node payment handler | [`46e15af` independent QE](PAYMENT-HANDLER-CONSTRUCTOR-STATIC-QE.md) and [Developer replay](PAYMENT-HANDLER-BINDING.md) |
| Go checkout caller | [`174f7a3` independent QE](CHECKOUT-CONSUMER-LEGACY-MARKER-QE.md), [structured results](checkout-consumer-legacy-marker-qe-results.json), and [portable replay inputs and probes](replay/checkout/README.md) |
| Full payment impact | [Reported source comparison](SUPERVISED-COMPARISON.md) and [current gap status](../../../../../KGE-ARCHITECTURE-AND-ROADMAP.md#current-task). Deployment impact awaits a separate proof. |

Past holds and counterexamples remain available for [handler](PAYMENT-HANDLER-QE.md) and [checkout](CHECKOUT-CONSUMER-QE.md) candidate history. [Archive reconstruction](../../../../../docs/replay-archives.md) maps former scratch checkouts to their exact commits. Keep unique scratch material local and promote the small files needed for independent repeatability.
