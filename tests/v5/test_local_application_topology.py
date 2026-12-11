"""Fabricated, static Flask/Jinja/Compose topology controls."""

from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from kge_v5.local_go import bundle, declarations, topology


def sample():
    return {
        "compose.yaml": "services:\n  inventory:\n    build: ./backend\n    ports:\n      - '5100:5100'\n",
        "backend/Dockerfile": ('FROM python:3.14-slim\nWORKDIR /application\nCOPY requirements.txt .\n'
                               'RUN pip install --no-cache-dir -r requirements.txt\nCOPY . .\n'
                               'CMD ["gunicorn", "--bind", "0.0.0.0:5100", "startup:server"]\n'),
        "backend/requirements.txt": "Flask\ngunicorn\n",
        "backend/startup.py": "from widget import make_site\nserver = make_site()\n",
        "backend/widget/__init__.py": ("from flask import Flask as Framework\n"
                                       "def make_site():\n    from .installer import attach\n"
                                       "    site = Framework(__name__)\n    attach(site)\n    return site\n"),
        "backend/widget/installer.py": ("def attach(server):\n    from .screens import views\n"
                                        "    from .inventory import catalog as backend\n"
                                        "    server.register_blueprint(views)\n    server.register_blueprint(backend)\n"),
        "backend/widget/screens.py": ("from flask import Blueprint, render_template\nviews = Blueprint('views', __name__)\n"
                                      "@views.get('/overview')\ndef show():\n"
                                      "    return render_template('overview.html', enhanced=True)\n"),
        "backend/widget/inventory.py": ("from flask import Blueprint as Router\ncatalog = Router('catalog', __name__)\n"
                                        "@catalog.route('/api/inventory', methods=['GET'])\ndef items():\n    return []\n"
                                        "@catalog.post('/api/inventory')\ndef edit():\n    return []\n"
                                        "@catalog.get('/entries/<int:entry>')\ndef read_entry(entry):\n    return []\n"),
        "backend/widget/templates/overview.html": ("<!doctype html>\n<h1>Inventory</h1>\n{% if enhanced %}\n"
                                                   "<script defer src=\"{{ url_for('static', filename='inventory.js') }}\">"
                                                   "</script>\n{% endif %}\n"),
        "backend/widget/static/inventory.js": ("// fetch('/comments')\nconst prompt = \"fetch('/strings')\";\n"
                                               "document.addEventListener('DOMContentLoaded', async () => {\n"
                                               "  const result = await fetch('/api/inventory');\n});\n"),
        "README.md": "# Widget inventory\n",
        "native.go": "package fixture\nfunc First() { Second() }\nfunc Second() {}\n",
    }


def composed_sample():
    files = sample()
    root = "backend/widget/"
    files[root + "__init__.py"] = (
        "from pathlib import Path\nfrom flask import Flask as Framework\n"
        "BASE = Path(__file__).resolve().parent\n"
        "def make_site():\n    site = Framework(__name__, static_folder=str(BASE / 'static'),\n"
        "                     template_folder=str(BASE / 'templates'))\n"
        "    if site.config['DEVELOPMENT']:\n        prepare_demo_data()\n"
        "    from .installer import attach\n    attach(site)\n    return site\n"
    )
    files[root + "screens.py"] = files[root + "screens.py"].replace(
        "views =", "from flask_login import login_required\nviews =",
    ).replace("def show", "@views.get('/alternate')\n@login_required\ndef show")
    files[root + "templates/overview.html"] = (
        "{% extends 'frame.html' %}\n{% block content %}<h1>Inventory</h1>{% endblock %}\n"
        "{% block scripts %}\n{% if enhanced %}\n"
        "<script defer src=\"{{ url_for('static', filename='inventory.js') }}\"></script>\n"
        "{% endif %}\n{% endblock %}\n"
    )
    files[root + "templates/frame.html"] = (
        "<!doctype html>\n<script src='/static/shared.js'></script>\n"
        "{% block content %}{% endblock %}\n{% block scripts %}{% endblock %}\n"
    )
    files[root + "static/shared.js"] = "fetch('/entries/elsewhere');\n"
    files[root + "static/inventory.js"] = (
        "(function () {\n  const label = '\\u00aa';\n  function requestStats() {\n"
        "    fetch('/api/inventory').then(response => response.json());\n"
        "    fetch('/computed/' + label);\n  }\n  requestStats();\n})();\n"
    )
    files["backend/Dockerfile"] = files["backend/Dockerfile"].replace(
        '"gunicorn",', '"gunicorn", "-c", "settings/gunicorn.py",',
    )
    files["backend/settings/gunicorn.py"] = ("workers = 2\nloglevel = 'info'\n"
                                               "def on_starting(server):\n    server.log.info('Starting')\n")
    files["backend/.dockerignore"] = ".git\n*.pyc\n__pycache__/\nassets/unused\n"
    return files


def recovery_sample():
    files = composed_sample()
    files["compose.yaml"] += ("    volumes:\n      - data:/application/widget/static/cache\n"
                               "      - ./settings.local:/application/.env:ro\nvolumes:\n  data: {}\n")
    files["backend/Dockerfile"] = files["backend/Dockerfile"].replace(
        "WORKDIR", "RUN apt-get update && apt-get install -y --no-install-recommends \\\n"
        "    ca-certificates curl \\\n    && rm -rf /var/lib/apt/lists/*\n"
        "RUN groupadd --system readers && useradd --system --gid readers reader\nWORKDIR",
    ).replace("COPY . .", "COPY --chown=reader:readers . .\n"
              "RUN chown -R reader:readers /application\nUSER reader:readers")
    files["backend/settings/gunicorn.py"] += (
        "def post_fork(server, worker):\n    import resource\n"
        "    limits = resource.getrlimit(resource.RLIMIT_NOFILE)\n"
        "    worker.resource_limit = limits\n    server.log.info('Prepared worker %s', worker.pid)\n"
    )
    factory = files["backend/widget/__init__.py"]
    files["backend/widget/__init__.py"] = factory.replace("def make_site():", "def make_site(config: dict | None = None) -> Framework:").replace(
        "    if site.config['DEVELOPMENT']:", "    if config is not None:\n        site.config.update(config)\n"
        "    if site.config['DEVELOPMENT']:",
    )
    screens = files["backend/widget/screens.py"]
    files["backend/widget/screens.py"] = screens.replace("    return render_template", "    details = {'rows': 3}\n    return render_template").replace(
        "enhanced=True)", "enhanced=True, details=details)",
    )
    return files


class ApplicationTopologyTests(unittest.TestCase):
    def project(self, changes=None, withheld=None):
        sources = sample()
        sources.update(changes or {})
        withheld = withheld or {}
        base = {"schemaVersion": "1.0", "snapshot": {"repositoryId": "repo:fixture", "commit": "1" * 40},
                "nodes": [], "edges": [], "evidence": []}
        inventory = {path: {"ordinary": True} for path in sources}
        addition, _ = declarations.build(base, "2" * 40, inventory, {})
        data = {path: text.encode() for path, text in sources.items() if path not in withheld}
        graph, summary = topology.build(base, addition, "2" * 40, inventory, (data, withheld))
        return graph, summary, data

    def test_connected_exact_chain_and_citation_rehash(self):
        graph, summary, data = self.project()
        nodes = {node["id"]: node for node in graph["nodes"]}
        citations = {row["id"]: row for row in graph["evidence"]}
        request, = [edge for edge in graph["edges"] if edge["type"] == "PAGE_CALLS_ENDPOINT"]
        deployment, = [edge for edge in graph["edges"] if edge["type"] == "ENDPOINT_RUN_BY"
                       and edge["from"] == request["to"]]
        self.assertEqual([nodes[id_]["name"] for id_ in [request["from"], request["to"], deployment["to"]]],
                         ["/overview", "GET /api/inventory", "inventory"])
        self.assertEqual(summary["runtime"], "unknown")
        self.assertEqual(summary["omissions"], {"ambiguous_or_unsupported_route": 1})
        expected = {"backend/widget/templates/overview.html", "backend/widget/static/inventory.js",
                    "backend/widget/installer.py", "backend/widget/inventory.py", "backend/widget/screens.py"}
        self.assertTrue(expected <= {nodes[citations[id_]["fileId"]]["path"] for id_ in request["evidenceIds"]})
        for item in citations.values():
            path = nodes[item["fileId"]]["path"]
            lines = data[path].splitlines(keepends=True)
            self.assertEqual(item["sha256"], sha256(b"".join(lines[item["startLine"] - 1:item["endLine"]])).hexdigest())
        shifted, _, _ = self.project({"backend/widget/inventory.py": "\n" + sample()["backend/widget/inventory.py"]})
        self.assertEqual({node["id"] for node in graph["nodes"]}, {node["id"] for node in shifted["nodes"]})
        self.assertEqual({edge["id"] for edge in graph["edges"]}, {edge["id"] for edge in shifted["edges"]})
        self.assertNotEqual(graph["revision"], shifted["revision"])

    def test_adjacent_request_negative_controls(self):
        path = "backend/widget/static/inventory.js"
        cases = ("fetch('/api/inventory', {method: 'POST'});", "fetch('https://other.invalid/api/inventory');",
                 "fetch('//other.invalid/api/inventory');", "fetch('/api/' + request);",
                 "const fetch = ownRequest; fetch('/api/inventory');", "window.fetch('/api/inventory');",
                 "function load(fetch) { return fetch('/api/inventory'); }",
                 "const sample = 'fetch(\"/api/inventory\")'; // fetch('/api/inventory')\n")
        for js in cases:
            with self.subTest(js=js):
                graph, _, _ = self.project({path: js})
                self.assertFalse(any(edge["type"] == "PAGE_CALLS_ENDPOINT" for edge in graph["edges"]))
                self.assertTrue(any(edge["type"] == "ENDPOINT_RUN_BY" for edge in graph["edges"]))

    def test_independent_generic_refinements(self):
        files = composed_sample()
        graph, summary, _ = self.project(files)
        nodes = {node["id"]: node for node in graph["nodes"]}
        calls = [edge for edge in graph["edges"] if edge["type"] == "PAGE_CALLS_ENDPOINT"]
        self.assertEqual({nodes[edge["from"]]["name"] for edge in calls}, {"/alternate", "/overview"}, summary)
        self.assertEqual({nodes[edge["to"]]["name"] for edge in calls}, {"GET /api/inventory"})
        self.assertEqual(summary["omissions"]["unsupported_fetch_target_or_options"], 2)
        evidence = {row["id"]: row for row in graph["evidence"]}
        service, = [node for node in nodes.values() if node["kind"] == "Service"]
        self.assertTrue({"backend/.dockerignore", "backend/settings/gunicorn.py"}
                        <= {nodes[evidence[id_]["fileId"]]["path"] for id_ in service["evidenceIds"]})
        for path, replaced in (
            ("backend/.dockerignore", "widget/inventory.py\n"),
            ("backend/.dockerignore", "widget/templates/frame.html\n"),
            ("backend/settings/gunicorn.py", "workers = 2\nwsgi_app = 'other:app'\n"),
            ("backend/widget/templates/frame.html", files["backend/widget/templates/frame.html"].replace("scripts", "other")),
            ("backend/widget/static/shared.js", "window.fetch = overridden;\n"),
            ("backend/widget/static/inventory.js", files["backend/widget/static/inventory.js"].replace("  requestStats();\n", "")),
            ("backend/widget/__init__.py", files["backend/widget/__init__.py"].replace("    attach(site)", "    if flag:\n        attach(site)")),
            ("backend/widget/__init__.py", files["backend/widget/__init__.py"].replace(
                "    return site", "    from flask import Flask as Framework\n    return site")),
            ("backend/settings/gunicorn.py", "workers = 2\ndef on_starting(server):\n    server.cfg.set('chdir', '/elsewhere')\n"),
        ):
            with self.subTest(path=path, replaced=replaced):
                denied, _, _ = self.project({**files, path: replaced})
                self.assertFalse(any(edge["type"] == "PAGE_CALLS_ENDPOINT" for edge in denied["edges"]))

    def test_branch_owner_route_and_launch_negatives(self):
        sources = sample()
        screens, routes, manifest = "backend/widget/screens.py", "backend/widget/inventory.py", "compose.yaml"
        installer = "backend/widget/installer.py"
        for name, replacement in (
                (screens, sources[screens].replace("enhanced=True", "enhanced=False")),
                (screens, sources[screens].replace("enhanced=True", "enhanced=dynamic")),
                (routes, sources[routes].replace("methods=['GET']", "methods=['PUT']")),
                (routes, sources[routes] + "@catalog.get('/api/inventory')\ndef alternate():\n    return []\n"),
                (routes, sources[routes] + "@catalog.get('/api/<name>')\ndef alternate(name):\n    return []\n"),
                (routes, sources[routes].replace("'catalog', __name__", "'catalog', __name__, url_prefix='/other'")),
                (installer, sources[installer].replace("(backend)", "(backend, url_prefix='/other')")),
                (manifest, sources[manifest].replace("    ports:", "    command: override\n    ports:")),
                (manifest, sources[manifest].replace("./backend", "./other")),
                ("backend/startup.py", "from absent import make_site\nserver = make_site()\n"),
                ("backend/Dockerfile", sources["backend/Dockerfile"].replace("startup:server", "startup:wrong")),
                ("backend/widget/templates/overview.html", "<!-- " + sources["backend/widget/templates/overview.html"] + " -->"),
                ("backend/widget/templates/overview.html", sources["backend/widget/templates/overview.html"].replace(
                    "<h1>", "<base href='https://other.invalid'><h1>")),
        ):
            with self.subTest(name=name, replacement=replacement):
                graph, _, _ = self.project({name: replacement})
                self.assertFalse(any(edge["type"] == "PAGE_CALLS_ENDPOINT" for edge in graph["edges"]))
        graph, summary, _ = self.project(withheld={routes: "blob_budget"})
        self.assertFalse(graph["edges"])
        self.assertEqual(summary["omissions"]["blob_budget"], 1)

    def test_budget_withholds_topology_without_legacy_rewrite(self):
        with patch.object(topology, "MAX_RECORDS", 1):
            graph, summary, _ = self.project()
        self.assertEqual((graph["nodes"], graph["edges"], graph["evidence"]), ([], [], []))
        self.assertEqual(summary["omissions"]["application_graph_budget"], 1)

    def test_bounded_recovery_positive_and_exact_mount_citations(self):
        fixture = recovery_sample()
        graph, summary, data = self.project(fixture)
        self.assertEqual(summary["edgeCounts"], {"ENDPOINT_RUN_BY": 2, "PAGE_CALLS_ENDPOINT": 2}, summary)
        self.assertEqual(summary["runtime"], "unknown")
        self.assertNotIn("settings.local", summary["representedFiles"])
        nodes = {row["id"]: row for row in graph["nodes"]}
        evidence = {row["id"]: row for row in graph["evidence"]}
        service, = [row for row in nodes.values() if row["kind"] == "Service"]
        cited = {path: set() for path in ("compose.yaml", "backend/Dockerfile")}
        for id_ in service["evidenceIds"]:
            cite = evidence[id_]
            path = nodes[cite["fileId"]]["path"]
            if path in cited:
                lines = data[path].splitlines(keepends=True)
                fragment = b"".join(lines[cite["startLine"] - 1:cite["endLine"]])
                self.assertEqual(sha256(fragment).hexdigest(), cite["sha256"])
                cited[path].add(fragment.strip())
        self.assertTrue({b"- data:/application/widget/static/cache", b"- ./settings.local:/application/.env:ro",
                         b"data: {}"} <= cited["compose.yaml"])
        self.assertTrue(any(b"apt-get update" in item and b"ca-certificates" in item and b"rm -rf" in item
                            for item in cited["backend/Dockerfile"]))

        # An absolute import works when the entry module is directly under the build-context root.
        root = {name.removeprefix("backend/"): text for name, text in fixture.items()}
        root["compose.yaml"] = root["compose.yaml"].replace("build: ./backend", "build: .")
        _, root_summary, _ = self.project(root)
        self.assertEqual(root_summary["edgeCounts"], summary["edgeCounts"], root_summary)

    def test_mount_shadowing_and_unresolved_source_are_withheld(self):
        fixture = recovery_sample()
        manifest = fixture["compose.yaml"]
        for target in ("/", "/application//./", "/application/startup.py", "/application/startup.py/child",
                       "/application/settings", "/application/settings/gunicorn.py", "/application/widget/static/inventory.js",
                       "/application/widget/static/shared.js", "/application/widget/templates/frame.html", "/usr/local/bin"):
            with self.subTest(target=target):
                denied, summary, _ = self.project({**fixture, "compose.yaml": manifest.replace(
                    "      - ./settings.local:/application/.env:ro\n", "").replace("/application/widget/static/cache", target)})
                self.assertFalse(denied["edges"])
                self.assertEqual(summary["omissions"].get("service_mount_shadows_proof"), 1, summary)
        for alteration in (
                manifest.replace("data: {}", "data:\n    driver_opts:\n      type: nfs"),
                manifest.replace("data: {}", "data:\n    external: true"),
                manifest.replace("data:/", "missing:/"),
                manifest.replace("./settings.local:/application/.env:ro", "./settings.local:/application/.env:rw"),
                manifest.replace("./settings.local", "/host/settings.local"),
                manifest.replace("/application/widget/static/cache", "/application/../run/data"),
                manifest.replace("/application/widget/static/cache", "/application/${CACHE}"),
                manifest.replace("/application/.env:ro", "/application/widget/static/cache/config:ro"),
                manifest.replace("data:/application/widget/static/cache", "type: volume"),
        ):
            with self.subTest(alteration=alteration):
                denied, _, _ = self.project({**fixture, "compose.yaml": alteration})
                self.assertFalse(denied["edges"])

    def test_recovery_rejects_launch_script_flag_and_import_alterations(self):
        fixture = recovery_sample()
        docker, config = "backend/Dockerfile", "backend/settings/gunicorn.py"
        factory, page = "backend/widget/__init__.py", "backend/widget/screens.py"
        changes = (
            (docker, fixture[docker].replace("&& rm -rf /var/lib/apt/lists/*", "&& chmod 777 /application")),
            (docker, fixture[docker].replace("chown -R reader:readers /application", "chown -R reader:readers /usr/local")),
            (docker, fixture[docker].replace("USER reader:readers", "USER unknown")),
            (config, fixture[config].replace("worker.resource_limit", "worker.wsgi")),
            (config, fixture[config].replace("import resource", "import sys")),
            ("backend/resource.py", "value = 'shadow'\n"),
            (factory, fixture[factory].replace("| None = None", "| None = False")),
            (factory, fixture[factory].replace("-> Framework:", "-> compute_annotation():")),
            (page, fixture[page].replace("enhanced=True", "enhanced=details")),
            (page, fixture[page].replace("'overview.html', enhanced", "template_name, enhanced")),
            (page, fixture[page].replace("details = {'rows': 3}", "render_template = other_renderer\n    details = {'rows': 3}")),
        )
        for path, source in changes:
            with self.subTest(path=path, source=source):
                denied, _, _ = self.project({**fixture, path: source})
                self.assertFalse(any(edge["type"] == "PAGE_CALLS_ENDPOINT" for edge in denied["edges"]))

    def test_ordinary_git_build_embeds_optional_addendum(self):
        with TemporaryDirectory() as scratch:
            folder = Path(scratch)
            source = folder / "source"
            source.mkdir()

            def git(*args):
                return subprocess.check_output(["git", "-C", str(source), "-c", "core.autocrlf=false", *args]).decode().strip()

            git("init", "-q", "--template=")
            for path, text in sample().items():
                target = source / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(text.encode())
            # Untracked and working-tree changes must not enter the proof.
            git("add", ".")
            git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.test", "commit", "-qm", "topology")
            commit = git("rev-parse", "HEAD")
            (source / "backend/widget/static/inventory.js").write_text("fetch('/wrong');", encoding="utf-8")
            args = [sys.executable, "-B", "-m", "kge_v5", "go-graph", "build", "--checkout", str(source), "--commit", commit]
            results = []
            for directory in ("one", "two"):
                dest = folder / directory
                subprocess.run([*args, "--output", str(dest)], check=True, capture_output=True)
                result = {file.name: file.read_bytes() for file in dest.iterdir()}
                view = json.loads(result["viewer.html"].decode().split('type="application/json">')[1].split("</script>")[0])
                graph = json.loads(result["topology.json"])
                self.assertEqual(view["topology"], graph)
                self.assertEqual(graph["snapshot"]["commit"], commit)
                self.assertEqual(graph["tree"], git("rev-parse", "HEAD^{tree}"))
                self.assertEqual(graph["baseRevision"], bundle.revision(json.loads(result["bundle.json"])))
                self.assertEqual(graph["declarationsRevision"], json.loads(result["declarations.json"])["revision"])
                self.assertEqual(sum(edge["type"] == "PAGE_CALLS_ENDPOINT" for edge in graph["edges"]), 1)
                results.append(result)
            self.assertEqual(*results)
