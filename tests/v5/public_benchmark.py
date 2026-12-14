"""Run a targeted, read-only sample against the two approved public V5 pins."""

import http.client
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from kge_v5.benchmarks import public_checkout
from kge_v5.sources.inventory import GitHubInventory, read_inventory_page
from test_end_to_end import ENTERPRISE, _policy


REPOSITORIES = {
    "piggymetrics": {
        "origin": "https://github.com/sqshq/PiggyMetrics.git",
        "commit": "6bb2cf9ddbca980b664d3edbb6ff775d75369278",
        "controller": "account-service/src/main/java/com/piggymetrics/account/controller/AccountController.java",
        "pom": "account-service/pom.xml",
        "dependencies": ["spring-boot-starter-web"],
        "routes": [("GET", "/current", "getCurrentAccount"), ("PUT", "/current", "saveCurrentAccount")],
        "syntax": "request_mapping",
    },
    "petclinic": {
        "origin": "https://github.com/spring-projects/spring-petclinic.git",
        "commit": "3aae6ccdd35535054dc972439a461243d41655e2",
        "controller": "src/main/java/org/springframework/samples/petclinic/owner/OwnerController.java",
        "pom": "pom.xml",
        "dependencies": ["spring-boot-starter-data-jpa", "spring-boot-starter-thymeleaf"],
        "routes": [("GET", "/owners/new", "initCreationForm"),
                   ("POST", "/owners/new", "processCreationForm")],
        "syntax": "mvc",
    },
}


def evaluate(name, root, workspace):
    return public_checkout.evaluate(name, root, workspace, sample=REPOSITORIES[name],
                                    enterprise=ENTERPRISE, policy=_policy)


def metadata_smoke():
    host, organization = "github.com", "spring-projects"

    def get_json(url):
        target = urlsplit(url)
        connection = http.client.HTTPSConnection(target.hostname, timeout=15)
        try:
            connection.request("GET", f"{target.path}?{target.query}", headers={
                "Accept": "application/vnd.github+json", "User-Agent": "kge-v5-public-metadata-smoke",
            })
            response = connection.getresponse()
            body = response.read(256000)
            return response.status, json.loads(body), response.getheader("Link")
        finally:
            connection.close()

    provider = GitHubInventory(host, organization, get_json)
    page = read_inventory_page(provider, ENTERPRISE, host, organization, actor="public-smoke",
                               policy=lambda actor, op, scope: actor == "public-smoke"
                               and op == "list_repository_metadata"
                               and scope == (ENTERPRISE, host, organization), limit=1)
    return {"host": host, "organization": organization, "visibleCount": len(page["repositories"]),
            "hasMore": page["nextCursor"] is not None, "completeness": page["completeness"]}


if __name__ == "__main__":
    if sys.argv[1:] == ["--metadata-smoke"]:
        report = metadata_smoke()
    else:
        report = public_checkout.run_checkout(sys.argv[1:], samples=REPOSITORIES,
                                              enterprise=ENTERPRISE, policy=_policy)
    print(json.dumps(report, indent=2))
