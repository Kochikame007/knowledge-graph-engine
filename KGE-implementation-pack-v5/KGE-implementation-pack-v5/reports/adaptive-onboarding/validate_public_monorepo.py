"""Score approved public monorepo contributions against their pinned source."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import xml.etree.ElementTree as ET

from validate_petclinic_pair import publish_order
from validate_petclinic_rest import engine_identity, git


MICRO = "spring-petclinic-api-gateway/src/main/resources/application.yml"
SAMPLES = {
    "microservices": ("https://github.com/spring-petclinic/spring-petclinic-microservices.git",
                      "81152fa10d1c2ba4ec5fdf2ede021a284b200726", "Apache-2.0"),
    "fastapi": ("https://github.com/fastapi/full-stack-fastapi-template.git",
                "f8c6c147b12bb1c4d3253cc1b06f8b5ef81b10dd", "MIT"),
}


def expectations(sample, read):
    if sample == "microservices":
        root = ET.fromstring("\n".join(read("pom.xml")))
        modules = [item.text for item in root.findall("{*}modules/{*}module")]
        assert modules and all(module and read(module + "/pom.xml") for module in modules)
        gateway = "spring-petclinic-api-gateway"
        customers = "spring-petclinic-customers-service"
        return [".", *modules], [
            ("gateway_library", "DependencyPackage", gateway + "/pom.xml",
             "<artifactId>spring-cloud-starter-gateway-server-webflux</artifactId>", ("name", "org.springframework.cloud:spring-cloud-starter-gateway-server-webflux")),
            ("customers_local_route", "APIOperation",
             customers + "/src/main/java/org/springframework/samples/petclinic/customers/web/PetResource.java",
             '@GetMapping("/petTypes")', ("method", "GET"), ("path", "/petTypes"), ("ownerId", f"app:{customers}")),
            ("gateway_owner_route", "APIOperation",
             gateway + "/src/main/java/org/springframework/samples/petclinic/api/boundary/web/ApiGatewayController.java",
             '@GetMapping(value = "owners/{ownerId}")', ("method", "GET"),
             ("path", "/api/gateway/owners/{ownerId}"), ("ownerId", f"app:{gateway}")),
            ("gateway_declared_customer_target", "engineering", MICRO, "uri: lb://customers-service",
             ("kind", "config.gateway-route.declared"), ("serviceKey", "customers-service")),
        ]
    assert read("backend/pyproject.toml") and read("frontend/package.json")
    return ["backend", "frontend"], [
        ("backend_declared_dependency", "DependencyPackage", "backend/pyproject.toml",
         '"fastapi[standard]>=0.141.1,<1.0.0",', ("name", "fastapi")),
        ("local_item_route", "APIOperation", "backend/app/api/routes/items.py",
         '@router.get("/{id}", response_model=ItemPublic)', ("method", "GET"),
         ("path", "/items/{id}"), ("ownerId", "app:backend")),
        ("react_declared_dependency", "DependencyPackage", "frontend/package.json",
         next(line.strip() for line in read("frontend/package.json") if line.strip().startswith('"react":')),
         ("name", "react")),
        ("cross_file_mount", "APIOperation", "backend/app/main.py",
         "app.include_router(api_router, prefix=settings.API_V1_STR)", ("method", "GET"),
         ("path", "/api/v1/items/{id}"), ("ownerId", "app:backend")),
        ("declared_compose_backend", "engineering", "compose.yml", "backend:",
         ("kind", "pipeline.compose-service.declared"), ("name", "backend")),
    ]


def main(args):
    url, pin, license_name = SAMPLES[args.sample]
    source, repo = args.checkout.resolve(), "repo:public-" + args.sample
    assert git(source, "rev-parse", "HEAD").decode().strip() == pin
    assert not git(source, "status", "--porcelain")
    cache = {}

    def read(path):
        if path not in cache:
            cache[path] = git(source, "show", f"{pin}:{path}").decode("utf-8")
            cache[path] = cache[path].replace("\r\n", "\n").replace("\r", "\n")
        return cache[path].splitlines()

    license_text = "\n".join(read("LICENSE"))
    assert ("Apache License" if args.sample == "microservices" else "MIT License") in license_text
    modules, cases = expectations(args.sample, read)
    expected = []
    for key, kind, path, literal, *fields in cases:
        line, = (n for n, value in enumerate(read(path), 1) if value.strip() == literal)
        expected.append((key, kind, path, line, dict(fields)))
    scopes = {"applications": [], "modules": []}
    for directory in modules:
        name = directory if directory != "." else "root-build"
        app = "app:" + name
        scopes["applications"].append({"id": app, "name": name, "repositoryId": repo})
        scopes["modules"].append({"id": "module:" + name, "name": name, "applicationId": app,
                                  "repositoryId": repo, "sourcePath": directory})

    def evaluate(graph, stages):
        scores = []
        for name, kind, path, line, fields in expected:
            if kind == "engineering":
                items = graph["engineering"].get(repo, [])
            else:
                items = [item for item in graph["concepts"].values() if item["kind"] == kind]
            matches = [item for item in items if all({**item, **item.get("properties", {})}.get(key) == value
                                                     for key, value in fields.items())]
            citations = {key for item in matches for key in item.get("evidenceIds", [])}
            if kind == "DependencyPackage":
                ids = {item["id"] for item in matches}
                citations.update(key for edge in graph["assertions"].values()
                                 if edge["type"] == "DEPENDS_ON_LIBRARY" and edge["to"] in ids
                                 for key in edge["evidenceIds"])
            evidence = []
            for key in sorted(citations):
                record = graph["evidence"][key]
                if record["path"] != path:
                    continue
                start, stop = record["startLine"], record["endLine"]
                if start is not None and not start <= line <= stop:
                    continue
                text = cache[path] if start is None else "\n".join(read(path)[start - 1:stop])
                evidence.append({"id": key, "rawDigestMatch": hashlib.sha256(text.encode()).hexdigest()
                                 == record["contentDigest"]})
            scores.append({"fact": name, "source": {"path": path, "line": line}, "found": bool(matches),
                           "sourceEvidence": evidence})
        coverage = graph["coverageReports"][repo]
        return {"publishedGraphRevision": graph["revision"], "preflightInventory": stages[0]["inventory"],
                "registeredModules": modules, "coverageState": coverage["state"], "coverageTotals": coverage["totals"],
                "score": scores, "modelCalls": 0}

    engine = engine_identity()
    sources = {repo: {"checkout": source, "url": url, "commit": pin}}
    with tempfile.TemporaryDirectory(prefix="kge-g07-monorepo-") as directory:
        results = publish_order(Path(directory), (repo,), sources, [], registry=scopes, evaluate=evaluate,
                                approve_mapping=False)
    args.output.write_text(json.dumps({"engine": engine, "url": url, "commit": pin, "license": license_name,
                                      **results}, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("sample", choices=SAMPLES)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("output", type=Path)
    main(parser.parse_args())
