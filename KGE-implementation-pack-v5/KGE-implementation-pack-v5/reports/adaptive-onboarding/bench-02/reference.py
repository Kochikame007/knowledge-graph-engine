"""Build the independent reference inventory from pinned Git blobs only."""

from argparse import ArgumentParser
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import subprocess


PIN = "c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712"
URL = "https://github.com/GoogleCloudPlatform/microservices-demo"
RELEASE = "release/kubernetes-manifests.yaml"
PROTO = "protos/demo.proto"
CHECKOUT = "src/checkoutservice/main.go"


def build(root):
    command = ["git", "-c", f"safe.directory={root.as_posix()}", "-C", str(root)]

    def git(*args):
        return subprocess.check_output([*command, *args])

    assert git("rev-parse", "HEAD").decode().strip() == PIN
    paths = sorted(git("ls-tree", "-r", "--name-only", PIN).decode().splitlines())

    @lru_cache(maxsize=None)
    def lines(path):
        return git("show", f"{PIN}:{path}").decode("utf-8").splitlines()

    def citation(path, line, end=None):
        end = end or line
        text = "\n".join(lines(path)[line - 1:end])
        return {"path": path, "startLine": line, "endLine": end,
                "sha256": hashlib.sha256(text.encode()).hexdigest()}

    def locate(path, token):
        number = next((i for i, line in enumerate(lines(path), 1) if token in line), None)
        if number is None:
            raise ValueError((path, token))
        return citation(path, number)

    assertions = []
    by_id = {}

    def add(layer, kind, subject, target, *sources):
        key = "|".join((kind, subject, target))
        if key in by_id:
            by_id[key]["evidence"].extend(source for source in sources if source not in by_id[key]["evidence"])
            return
        row = {"id": key, "layer": layer, "kind": kind, "subject": subject, "object": target,
               "evidence": list(sources), "basis": "pinned-source"}
        by_id[key] = row
        assertions.append(row)

    add("L1", "repository", "Online Boutique", URL, citation("README.md", 1))
    ecosystems = {"go.mod": ("Go", "go"), "build.gradle": ("Java", "gradle"),
                  "package.json": ("JavaScript", "npm"), "requirements.in": ("Python", "pip")}
    components = sorted({path.split("/")[1] for path in paths if path.startswith("src/") and path.endswith("/Dockerfile")})
    for component in components:
        prefix = f"src/{component}/"
        docker = next(path for path in paths if path.startswith(prefix) and path.endswith("/Dockerfile"))
        source = locate(docker, "FROM ")
        for path in paths:
            if not path.startswith(prefix):
                continue
            tags = ecosystems.get(Path(path).name)
            if path.endswith(".csproj") and "/tests/" not in path:
                tags = ("C#", ".NET")
            if tags:
                anchor = citation(path, next(i for i, line in enumerate(lines(path), 1)
                                             if line.strip() and not line.lstrip().startswith(("#", "//", "*", "/*"))))
                add("L1", "technology", component, tags[1], anchor)
                add("L1", "language", component, tags[0], source, anchor)
                break
        add("L2", "component", component, f"src/{component}", source)
        add("L2", "module", component, docker.rsplit("/", 1)[0], source)
        manifest = RELEASE if any(line == f"  name: {component}" for line in lines(RELEASE)) else (
            "kustomize/components/shopping-assistant/shoppingassistantservice.yaml")
        add("L2", "application", component, f"src/{component}", source, locate(manifest, f"  name: {component}"))
        add("L7", "containerRecipe", component, docker, source)
        for i, line in enumerate(lines(docker), 1):
            if line.startswith("FROM "):
                image = next(token for token in line.split()[1:] if not token.startswith("--"))
                add("L7", "containerBase", component, image, citation(docker, i))

    for component, name, path, token in (
        ("frontend", "gorilla/mux", "src/frontend/go.mod", "github.com/gorilla/mux"),
        ("frontend", "gRPC", "src/frontend/go.mod", "google.golang.org/grpc v"),
        ("loadgenerator", "Locust", "src/loadgenerator/requirements.in", "locust=="),
        ("shoppingassistantservice", "Flask", "src/shoppingassistantservice/requirements.in", "flask=="),
    ):
        add("L1", "framework", component, name, locate(path, token))

    package = locate(PROTO, "package hipstershop;")
    messages, operations = {}, []
    contract = None
    for i, line in enumerate(lines(PROTO), 1):
        if match := re.match(r"^service (\w+)\s*\{", line):
            contract = f"hipstershop.{match[1]}"
            add("L3", "interface", contract, "protobuf", package, citation(PROTO, i))
        elif match := re.match(r"^message (\w+)\s*\{", line):
            messages[match[1]] = citation(PROTO, i)
            add("L4", "schema", f"hipstershop.{match[1]}", "protobuf", package, messages[match[1]])
        elif match := re.match(r"^\s*rpc (\w+)\s*\((\w+)\)\s*returns\s*\((\w+)\)", line):
            operations.append((f"{contract}.{match[1]}", match[2], match[3], citation(PROTO, i)))
    for op, request, response, anchor in operations:
        add("L3", "operation", op, "rpc", package, anchor)
        add("L4", "requestSchema", op, f"hipstershop.{request}", anchor, messages[request])
        add("L4", "responseSchema", op, f"hipstershop.{response}", anchor, messages[response])

    frontend = "src/frontend/main.go"
    for i, line in enumerate(lines(frontend), 1):
        if match := re.search(r'HandleFunc\(baseUrl\+"([^"]+)".*\.Methods\((.*?)\)', line):
            for method in re.findall(r"http\.Method(\w+)", match[2]):
                add("L3", "httpOperation", "frontend", f"{method.upper()} {match[1]}", citation(frontend, i))
    assistant = "src/shoppingassistantservice/shoppingassistantservice.py"
    add("L3", "httpOperation", "shoppingassistantservice", "POST /", locate(assistant, '@app.route("/"'))

    deployment = None
    for i, line in enumerate(lines(RELEASE), 1):
        if line.startswith("kind: "):
            kind = line.split()[1]
            number = next(j for j in range(i + 1, i + 6) if lines(RELEASE)[j - 1].startswith("  name: "))
            name = lines(RELEASE)[number - 1].split()[-1]
            deployment = name if kind == "Deployment" else None
            add("L7", "kubernetes", name, kind, citation(RELEASE, i, number))
        elif deployment and (match := re.search(r"- name: ([A-Z][A-Z0-9_]*)(?:$|\s)", line)):
            var = match[1]
            add("L7", "configuration", deployment, var, citation(RELEASE, i))
            if var.endswith("_ADDR") and (value := re.search(r'value:\s*["\']?([a-z][a-z0-9-]*)(?=[:"\'\s]|$)', lines(RELEASE)[i])):
                end = value[1]
                edge = f"{deployment}->{end}"
                if end in {*components, "redis-cart"}:
                    add("L6", "configuredDependency", edge, "address", citation(RELEASE, i, i + 1))
    addon = "kustomize/components/shopping-assistant/shoppingassistantservice.yaml"
    for i, line in enumerate(lines(addon), 1):
        if line.startswith("kind: "):
            add("L7", "kubernetes", "shoppingassistantservice", line.split()[1], citation(addon, i, i + 2))
    for path in (path for path in paths if path.startswith("terraform/") and path.endswith(".tf")):
        for i, line in enumerate(lines(path), 1):
            if match := re.match(r'^(resource|module|provider) "([^"]+)"(?: "([^"]+)")?', line):
                add("L7", "terraform", path, ":".join(value for value in match.groups() if value), citation(path, i))
    for path in (path for path in paths if path.startswith(".github/workflows/") and path.endswith((".yaml", ".yml"))):
        for i, line in enumerate(lines(path), 1):
            if match := re.match(r"^name:\s*(\S.*)$", line):
                add("L7", "ciWorkflow", path, match[1].strip('"\''), citation(path, i))
                break

    implementations = (
        ("adservice", "AdService.GetAds", "src/adservice/src/main/java/hipstershop/AdService.java", ".addService(new AdServiceImpl()", "public void getAds("),
        ("cartservice", "CartService.GetCart", "src/cartservice/src/Startup.cs", "MapGrpcService<CartService>()", None),
        ("checkoutservice", "CheckoutService.PlaceOrder", CHECKOUT, "RegisterCheckoutServiceServer", "PlaceOrder(ctx context.Context"),
        ("currencyservice", "CurrencyService.Convert", "src/currencyservice/server.js", "addService(shopProto.CurrencyService", None),
        ("emailservice", "EmailService.SendOrderConfirmation", "src/emailservice/email_server.py", "add_EmailServiceServicer_to_server(service", None),
        ("paymentservice", "PaymentService.Charge", "src/paymentservice/server.js", "charge: HipsterShopServer.ChargeServiceHandler", None),
        ("productcatalogservice", "ProductCatalogService.GetProduct", "src/productcatalogservice/server.go", "RegisterProductCatalogServiceServer", None),
        ("recommendationservice", "RecommendationService.ListRecommendations", "src/recommendationservice/recommendation_server.py", "add_RecommendationServiceServicer_to_server(service", "def ListRecommendations("),
        ("shippingservice", "ShippingService.ShipOrder", "src/shippingservice/main.go", "RegisterShippingServiceServer", "ShipOrder(ctx context.Context"),
    )
    rpc = dict((name, anchor) for name, _, _, anchor in operations)
    for component, op, path, registration, method in implementations:
        target = f"hipstershop.{op}"
        sources = [locate(path, registration), rpc[target]]
        if method:
            sources.append(locate(path, method))
        if component == "cartservice":
            sources.append(locate("src/cartservice/src/services/CartService.cs", "override Task<Cart> GetCart("))
        if component == "emailservice":
            dummy = locate(path, "class DummyEmailService")["startLine"]
            sources.extend((citation(path, dummy, dummy + 1), locate(path, "service = DummyEmailService()")))
        if component == "productcatalogservice":
            sources.append(locate("src/productcatalogservice/product_catalog.go", "GetProduct(ctx context.Context"))
        add("L5", "implementation", component, target, *sources)

    for component, path in (("frontend", "src/frontend/rpc.go"), ("frontend", "src/frontend/handlers.go"),
                            ("checkoutservice", CHECKOUT)):
        matches = re.finditer(r"New(\w+Service)Client\([^\n]+?\)\.\s*(\w+)\(", "\n".join(lines(path)))
        text = "\n".join(lines(path))
        for match in matches:
            target = f"hipstershop.{match[1]}.{match[2]}"
            first = text.count("\n", 0, match.start()) + 1
            last = text.count("\n", 0, match.end()) + 1
            if target in rpc:
                # One assertion per call site and its contract anchor.
                add("L6", "callSite", f"{component}:{path}:{first}", target, citation(path, first, last), rpc[target])
    recommend = "src/recommendationservice/recommendation_server.py"
    location = locate(recommend, ".ListProducts(")
    add("L6", "callSite", f"recommendationservice:{recommend}:{location['startLine']}",
        "hipstershop.ProductCatalogService.ListProducts", location, locate(recommend, "ProductCatalogServiceStub(channel)"),
        rpc["hipstershop.ProductCatalogService.ListProducts"])
    for path in (path for path in paths if path in ("src/currencyservice/package.json", "src/paymentservice/package.json")):
        package_data = json.loads("\n".join(lines(path)))
        for section in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
            for name, spec in package_data.get(section, {}).items():
                locator = locate(path, f'"{name}"')
                add("L6", "npmDependency", path, f"{name}@{spec} [{section}]", locator)
    add("L6", "externalServiceUse", "shoppingassistantservice", "Gemini", locate(assistant, "ChatGoogleGenerativeAI(model="))
    for step, token in (("prepare-cart-and-shipping", ":= cs.prepareOrderItemsAndShippingQuoteFromCart"),
                        ("charge-payment", ":= cs.chargeCard"), ("ship-order", ":= cs.shipOrder"),
                        ("empty-cart-best-effort", "_ = cs.emptyUserCart"),
                        ("send-email-best-effort", "if err := cs.sendOrderConfirmation")):
        add("L8", "flowStep", "hipstershop.CheckoutService.PlaceOrder", step, locate(CHECKOUT, token))
    assert len(assertions) == len({row["id"] for row in assertions})
    return {"sourcePin": PIN, "origin": URL, "runtimeObserved": False, "trackedFileCount": len(paths),
            "referenceScope": "Complete canonical demo.proto service and message declarations, selected framework declarations, sampled source bindings, "
                              "static calls, declared addresses, primary Kubernetes and Terraform, direct npm dependencies "
                              "and the named checkout flow. This is a bounded static reference.",
            "nodes": sorted({value for row in assertions for value in (row["subject"], row["object"])}),
            "assertions": assertions}


if __name__ == "__main__":
    args = ArgumentParser()
    args.add_argument("checkout", type=Path)
    args.add_argument("output", type=Path)
    options = args.parse_args()
    result = build(options.checkout.resolve())
    options.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(len(result["assertions"]), "source-grounded reference assertions")
