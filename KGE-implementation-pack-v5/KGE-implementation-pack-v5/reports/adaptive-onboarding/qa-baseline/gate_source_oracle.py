"""Verify the source-only GATE-01 expectations against the pinned Git blobs."""

import argparse
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import subprocess


PIN = "c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712"
PROTO = "protos/demo.proto"
VENDORED_PROTO = "src/paymentservice/proto/demo.proto"
SERVER = "src/paymentservice/server.js"
CHECKOUT = "src/checkoutservice/main.go"
CHECKOUT_MANIFEST = "kubernetes-manifests/checkoutservice.yaml"
PAYMENT_MANIFEST = "kubernetes-manifests/paymentservice.yaml"


EXPECTATIONS = (
    ("contract", "hipstershop.PaymentService declares Charge with ChargeRequest and ChargeResponse.", (
        (PROTO, 17, 17, "package hipstershop;"),
        (PROTO, 177, 179, "service PaymentService {\n    rpc Charge(ChargeRequest) returns (ChargeResponse)"),
    )),
    ("schema", "The shared and provider-local ChargeRequest declarations agree on the two field types and numbers.", (
        (PROTO, 188, 191, "Money amount = 1;\n    CreditCardInfo credit_card = 2;"),
        (VENDORED_PROTO, 176, 189, "Money amount = 1;\n    CreditCardInfo credit_card = 2;"),
        ("src/paymentservice/index.js", 70, 74, "new HipsterShopServer(PROTO_PATH, PORT)"),
        (SERVER, 24, 32, "this.loadProto(path.join(protoRoot, 'demo.proto'))"),
    )),
    ("implementation", "Payment registers ChargeServiceHandler and forwards the request to the charge helper.", (
        (SERVER, 17, 21, "const charge = require('./charge');"),
        (SERVER, 41, 49, "const response = charge(call.request);"),
        (SERVER, 84, 93, "charge: HipsterShopServer.ChargeServiceHandler.bind(this)"),
        ("src/paymentservice/charge.js", 61, 64, "const { amount, credit_card: creditCard } = request;"),
    )),
    ("consumer", "Checkout constructs a ChargeRequest and calls PaymentService.Charge from chargeCard.", (
        (CHECKOUT, 248, 257, "cs.chargeCard(ctx, &total, req.CreditCard)"),
        (CHECKOUT, 369, 377, "NewPaymentServiceClient(cs.paymentSvcConn).Charge(ctx, &pb.ChargeRequest{"),
    )),
    ("module-ownership", "Skaffold declares separate build contexts for the affected checkout and payment modules.", (
        ("skaffold.yaml", 36, 39, "image: checkoutservice\n    context: src/checkoutservice"),
        ("skaffold.yaml", 36, 39, "image: paymentservice\n    context: src/paymentservice"),
    )),
    ("deployment", "The checkout Deployment configures a connection to the payment Service, which selects the payment Deployment pods.", (
        (CHECKOUT, 113, 125, 'mustMapEnv(&svc.paymentSvcAddr, "PAYMENT_SERVICE_ADDR")'),
        (CHECKOUT, 113, 125, "mustConnGRPC(ctx, &svc.paymentSvcConn, svc.paymentSvcAddr)"),
        (CHECKOUT_MANIFEST, 15, 19, "kind: Deployment\nmetadata:\n  name: checkoutservice"),
        (CHECKOUT_MANIFEST, 60, 64, 'name: PAYMENT_SERVICE_ADDR\n            value: "paymentservice:50051"'),
        (PAYMENT_MANIFEST, 15, 34, "kind: Deployment\nmetadata:\n  name: paymentservice"),
        (PAYMENT_MANIFEST, 23, 34, "labels:\n        app: paymentservice"),
        (PAYMENT_MANIFEST, 68, 81, "kind: Service\nmetadata:\n  name: paymentservice"),
        (PAYMENT_MANIFEST, 75, 81, "selector:\n    app: paymentservice"),
        (PAYMENT_MANIFEST, 75, 81, "port: 50051\n    targetPort: 50051"),
    )),
)


def assess(checkout):
    @lru_cache(maxsize=None)
    def lines(path):
        blob = subprocess.check_output(["git", "-C", str(checkout), "show", f"{PIN}:{path}"])
        return blob.decode("utf-8").splitlines()

    facts = []
    for category, claim, anchors in EXPECTATIONS:
        evidence = []
        for path, first, last, anchor in anchors:
            excerpt = "\n".join(lines(path)[first - 1:last])
            if anchor not in excerpt:
                raise ValueError(f"Expected source anchor missing at {path}:{first}-{last}")
            evidence.append({"path": path, "startLine": first, "endLine": last,
                             "sha256": hashlib.sha256(excerpt.encode("utf-8")).hexdigest()})
        facts.append({"category": category, "claim": claim, "evidence": evidence})
    return {"sourcePin": PIN, "runtimeObserved": False, "facts": facts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    options = parser.parse_args()
    print(json.dumps(assess(options.checkout.resolve()), indent=2))


if __name__ == "__main__":
    main()
