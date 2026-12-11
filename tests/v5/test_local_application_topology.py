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


def declared_sample():
    files = recovery_sample()
    docker = "backend/Dockerfile"
    files[docker] = files[docker].replace("--gid readers reader", "--gid readers --shell /bin/bash reader").replace(
        "RUN chown -R reader:readers /application", "RUN mkdir -p /application/widget/cache && chown reader:readers /application/widget/cache")
    config = "backend/settings/gunicorn.py"
    files[config] = files[config].replace("    import resource", "    from gevent import get_hub\n    import resource").replace(
        "    limits =", "    hub = get_hub()\n    hub.threadpool.maxsize = 8\n    limits =")
    factory = "backend/widget/__init__.py"
    files[factory] = files[factory].replace("from pathlib import Path", "from .extensions import cache\nfrom pathlib import Path").replace(
        "def make_site(", "def unavailable(error):\n    return 'unavailable'\n\ndef make_site(").replace(
        "    from .installer import attach", "    site.config['DISPLAY_FEATURE'] = True\n    for code in (404, 500):\n"
        "        site.register_error_handler(code, unavailable)\n    cache.init_app(site)\n    from .installer import attach")
    files["backend/widget/extensions.py"] = "from cache_package import Cache\ncache = Cache()\n"
    page = "backend/widget/screens.py"
    files[page] = files[page].replace("Blueprint, render_template", "Blueprint, render_template, current_app").replace(
        "from flask_login import login_required", "from flask_login import login_required\nfrom web_types import PageName").replace(
        "def show():", "def show(section: PageName = 'home'):").replace(
        "details = {'rows': 3}", "details = current_app.config.get('DISPLAY_FEATURE', False)")
    template = "backend/widget/templates/overview.html"
    files[template] = files[template].replace("<h1>Inventory</h1>",
        "<h1>Inventory</h1>{% if details %}<p>{{ details.name|forceescape }}</p>{% else %}<p>Welcome</p>{% endif %}")
    script = "backend/widget/static/inventory.js"
    files[script] = files[script].replace("  function requestStats()", "  const labelNode = document.createElement('span');\n"
        "  labelNode.appendChild(document.createTextNode('Inventory'));\n  function requestStats()")
    return files


def consolidated_sample():
    files = declared_sample()
    config = "backend/settings/gunicorn.py"
    files[config] = files[config].replace("    limits =", "    observe_worker(worker)\n    limits =")
    factory = "backend/widget/__init__.py"
    files[factory] = ("from limiter_package import Limiter\n" + files[factory]).replace(
        "    cache.init_app(site)", "    local_limiter = Limiter(app=site, labels=['display'])")
    template = "backend/widget/templates/overview.html"
    files[template] = files[template].replace("<h1>Inventory</h1>",
        "<h1{% if details and details.enabled %} data-display='{{ details|tojson }}'{% endif %}>Inventory</h1>")
    files["backend/widget/static/inventory.js"] = (
        "(function () {\n"
        "  function makeElement(tag, attrs) {\n"
        "    const element = document.createElement(tag);\n"
        "    for (const key in attrs) element.setAttribute(key, attrs[key]);\n"
        "    return element;\n"
        "  }\n"
        "  function render(entry) {\n"
        "    const item = makeElement('a', {href: '/entries/' + entry.id, title: 'Open'});\n"
        "    item.appendChild(document.createTextNode(entry.name));\n"
        "  }\n"
        "  function requestStats() {\n"
        "    fetch('/api/inventory').then(response => response.json()).then(render);\n"
        "    fetch('/computed/' + filter);\n"
        "  }\n"
        "  requestStats();\n"
        "})();\n"
    )
    return files


def final_witness_sample():
    files = consolidated_sample()
    factory = "backend/widget/__init__.py"
    files[factory] = files[factory].replace("    from .installer import attach", "    local_limiter.configure('display')\n"
                                            "    from .installer import attach")
    template = "backend/widget/templates/overview.html"
    files[template] = files[template].replace("data-display='{{ details|tojson }}'", 'data-display="{{ details.label }}"')
    script = "backend/widget/static/inventory.js"
    files[script] = files[script].replace("    for (const key in attrs) element.setAttribute(key, attrs[key]);\n",
        "    if (attrs) {\n"
        "      for (const key in attrs) {\n"
        "        if (key === 'text') {\n"
        "          element.textContent = attrs[key];\n"
        "        } else if (key === 'class') {\n"
        "          element.className = attrs[key];\n"
        "        } else {\n"
        "          element.setAttribute(key, attrs[key]);\n"
        "        }\n      }\n    }\n")
    return files


def prefreeze_authentication_sample():
    files = final_witness_sample()
    factory = "backend/widget/__init__.py"
    files[factory] = files[factory].replace("from limiter_package import Limiter", "from flask_login import LoginManager as SessionAuth")
    files[factory] = files[factory].replace("    local_limiter = Limiter(app=site, labels=['display'])\n"
        "    local_limiter.configure('display')\n", "    sign_in = SessionAuth()\n"
        "    sign_in.init_app(site)\n"
        "    sign_in.login_view = 'accounts.sign_in'\n"
        "    sign_in.login_message = None\n"
        "    @sign_in.user_loader\n"
        "    def load_user(identifier):\n        return lookup_user(identifier)\n")
    files[factory] = "from fixture_users import lookup_user\n" + files[factory]
    return files


def declaration_slice_sample():
    files = prefreeze_authentication_sample()
    factory = "backend/widget/__init__.py"
    files[factory] = files[factory].replace("    from .installer import attach", "    if site.config.get('TASK_MODE', False):\n"
        "        from .background import schedule as start_jobs\n"
        "        start_jobs()\n"
        "    from .installer import attach")
    files["backend/widget/background.py"] = (
        "def schedule():\n"
        "    from .notifications import emit\n"
        "    for item in ('ready', 'waiting'):\n"
        "        emit(item)\n"
        "\n"
        "def dormant():\n"
        "    from flask import current_app\n"
        "    current_app.add_url_rule('/api/inventory')\n"
    )
    files["backend/widget/notifications.py"] = "def emit(value):\n    print(value)\n"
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

    def test_declared_chain_cites_authority_gaps_and_keeps_strict_separate(self):
        graph, summary, source = self.project(declared_sample())
        self.assertEqual(graph["schemaVersion"], "kge-application-topology/2")
        self.assertEqual(summary["edgeCounts"], {"DECLARED_ENDPOINT_HOSTING": 2, "DECLARED_PAGE_REQUEST_MATCH": 2}, summary)
        self.assertEqual(summary["omissions"]["effective_routing_unproved"], 1)
        nodes = {row["id"]: row for row in graph["nodes"]}
        evidence = {row["id"]: row for row in graph["evidence"]}
        for link in graph["edges"]:
            self.assertEqual(link["effectiveRouting"], "unknown")
            self.assertEqual(link["basis"], "explicit_declarations")
            gaps = {item["kind"]: item["evidenceIds"] for item in link["authorityGaps"]}
            self.assertTrue({"opaque_application_initializer", "mounted_configuration_unknown",
                             "declared_launch_effects_unknown"} <= gaps.keys())
            citations = []
            for id_ in gaps["opaque_application_initializer"]:
                cite = evidence[id_]
                self.assertIn(id_, link["evidenceIds"])
                path = nodes[cite["fileId"]]["path"]
                lines = source[path].splitlines(keepends=True)
                fragment = b"".join(lines[cite["startLine"] - 1:cite["endLine"]])
                self.assertEqual(sha256(fragment).hexdigest(), cite["sha256"])
                citations.append(fragment.strip())
            self.assertIn(b"cache.init_app(site)", citations)
            self.assertIn(b"from cache_package import Cache", citations)
        strict, _, _ = self.project(recovery_sample())
        self.assertEqual(strict["schemaVersion"], "kge-application-topology/1")
        self.assertEqual({edge["type"] for edge in strict["edges"]}, {"PAGE_CALLS_ENDPOINT", "ENDPOINT_RUN_BY"})

    def test_opaque_initializer_alone_withholds_strict_edges(self):
        fixture = recovery_sample()
        path = "backend/widget/__init__.py"
        fixture[path] = ("from external_plugin import init_app as init_plugin\n" + fixture[path]).replace(
            "    attach(site)", "    init_plugin(site)\n    attach(site)")
        graph, summary, _ = self.project(fixture)
        self.assertEqual(summary["edgeCounts"], {"DECLARED_ENDPOINT_HOSTING": 2, "DECLARED_PAGE_REQUEST_MATCH": 2}, summary)
        for edge in graph["edges"]:
            self.assertIn("opaque_application_initializer", {gap["kind"] for gap in edge["authorityGaps"]})

    def test_consolidated_declared_fixture_cites_bounded_authority(self):
        graph, summary, text = self.project(consolidated_sample())
        self.assertEqual(summary["edgeCounts"], {"DECLARED_ENDPOINT_HOSTING": 2, "DECLARED_PAGE_REQUEST_MATCH": 2}, summary)
        nodes = {row["id"]: row for row in graph["nodes"]}
        evidence = {row["id"]: row for row in graph["evidence"]}
        for edge in graph["edges"]:
            self.assertEqual(edge["effectiveRouting"], "unknown")
            gaps = {gap["kind"]: gap["evidenceIds"] for gap in edge["authorityGaps"]}
            expected = {"opaque_application_initializer": b"local_limiter = Limiter(app=site",
                        "opaque_worker_hook": b"observe_worker(worker)"}
            if edge["type"] == "DECLARED_PAGE_REQUEST_MATCH":
                expected["opaque_dom_behavior"] = b"element.setAttribute(key, attrs[key])"
            else:
                self.assertNotIn("opaque_dom_behavior", gaps)
            for reason, snippet in expected.items():
                fragments = []
                for id_ in gaps[reason]:
                    self.assertIn(id_, edge["evidenceIds"])
                    cite = evidence[id_]
                    path = nodes[cite["fileId"]]["path"]
                    lines = text[path].splitlines(keepends=True)
                    fragment = b"".join(lines[cite["startLine"] - 1:cite["endLine"]])
                    self.assertEqual(sha256(fragment).hexdigest(), cite["sha256"])
                    fragments.append(fragment)
                self.assertTrue(any(snippet in fragment for fragment in fragments), reason)

    def test_consolidated_guards_reject_authority_changes(self):
        fixture = consolidated_sample()
        config, factory = "backend/settings/gunicorn.py", "backend/widget/__init__.py"
        template = "backend/widget/templates/overview.html"
        script = "backend/widget/static/inventory.js"
        changes = (
            (config, fixture[config] + "wsgi_app = 'other:application'\n"),
            (config, fixture[config] + "workers = 4\n"),
            (config, fixture[config].replace("observe_worker(worker)", "sys.path.insert(0, '/another')")),
            (config, fixture[config].replace("observe_worker(worker)", "worker.cfg.set('wsgi_app', 'other:app')")),
            (factory, fixture[factory].replace("local_limiter =", "site =")),
            (factory, fixture[factory].replace("    from .installer", "    Limiter = another\n    from .installer")),
            (factory, fixture[factory].replace("    from .installer", "    local_limiter = another\n    from .installer")),
            (factory, fixture[factory].replace("from limiter_package import Limiter", "from .extensions import Cache as Limiter")),
            (template, fixture[template].replace("details and details.enabled", "details and call_me()")),
            (template, fixture[template].replace("data-display", "src")),
            (template, fixture[template].replace("'{{ details|tojson }}'", '"{{ details|tojson }}"')),
            (template, fixture[template].replace("{{ details|tojson }}", "{{ details|safe }}")),
            (template, fixture[template].replace("<h1{%", "<h1 title=\"{%")),
            (template, fixture[template].replace("{% endif %}>Inventory", "{% endif %}id='joined'>Inventory")),
            (script, fixture[script].replace("makeElement('a'", "makeElement('script'")),
            (script, fixture[script].replace("makeElement('a'", "makeElement('base'")),
            (script, fixture[script].replace("createElement(tag)", "createElement('script')")),
            (script, fixture[script].replace("createElement(tag)", "createElement(tag = 'base')")),
            (script, fixture[script].replace("setAttribute(key, attrs[key])", "setAttribute('onclick', code)")),
            (script, fixture[script].replace("    fetch('/api/inventory')", "    fetch = other;\n    fetch('/api/inventory')")),
            (script, fixture[script].replace("    fetch('/api/inventory')", "    render(other);\n    fetch('/api/inventory')")),
            (script, fixture[script].replace("    const item = makeElement", "    const alias = makeElement;\n    const item = alias")),
            (script, fixture[script].replace("'/entries/' + entry.id", "'/' + entry.id")),
        )
        for path, value in changes:
            with self.subTest(path=path, value=value):
                graph, _, _ = self.project({**fixture, path: value})
                self.assertFalse(any(edge["type"] in {"DECLARED_PAGE_REQUEST_MATCH", "PAGE_CALLS_ENDPOINT"}
                                     for edge in graph["edges"]))

    def test_final_explicit_witnesses_preserve_exact_opaque_effects(self):
        fixture = final_witness_sample()
        graph, summary, data = self.project(fixture)
        self.assertEqual(summary["edgeCounts"], {"DECLARED_ENDPOINT_HOSTING": 2, "DECLARED_PAGE_REQUEST_MATCH": 2}, summary)
        nodes = {row["id"]: row for row in graph["nodes"]}
        evidence = {row["id"]: row for row in graph["evidence"]}
        for edge in graph["edges"]:
            self.assertEqual(edge["effectiveRouting"], "unknown")
            gaps = {item["kind"]: item["evidenceIds"] for item in edge["authorityGaps"]}
            expected = {"opaque_application_initializer": b"local_limiter = Limiter(app=site",
                        "opaque_extension_receiver_call": b"local_limiter.configure('display')"}
            if edge["type"] == "DECLARED_PAGE_REQUEST_MATCH":
                expected["opaque_dom_behavior"] = b"element.setAttribute(key, attrs[key])"
            for kind, snippet in expected.items():
                fragments = []
                for id_ in gaps[kind]:
                    self.assertIn(id_, edge["evidenceIds"])
                    cite = evidence[id_]
                    path = nodes[cite["fileId"]]["path"]
                    lines = data[path].splitlines(keepends=True)
                    fragment = b"".join(lines[cite["startLine"] - 1:cite["endLine"]])
                    self.assertEqual(sha256(fragment).hexdigest(), cite["sha256"])
                    fragments.append(fragment)
                self.assertTrue(any(snippet in fragment for fragment in fragments), kind)

        path = "backend/widget/static/inventory.js"
        # The same display arms can be ordinary single statements without braces.
        compact = fixture[path].replace("if (attrs) {\n", "if (attrs)\n").replace("=== 'text') {\n", "=== 'text')\n").replace(
            "} else if (key === 'class') {\n", "else if (key === 'class')\n").replace("} else {\n", "else\n").replace(
            "        }\n      }\n    }\n", "      }\n")
        _, compact_summary, _ = self.project({**fixture, path: compact})
        self.assertEqual(compact_summary["edgeCounts"], summary["edgeCounts"], compact_summary)

    def test_final_explicit_witnesses_deny_alias_override_and_conditional_escape(self):
        fixture = final_witness_sample()
        factory, template = "backend/widget/__init__.py", "backend/widget/templates/overview.html"
        script = "backend/widget/static/inventory.js"
        changes = (
            (factory, fixture[factory].replace("local_limiter.configure", "alias = local_limiter\n    alias.configure")),
            (factory, fixture[factory].replace("local_limiter.configure", "local_limiter = replacement\n    local_limiter.configure")),
            (factory, fixture[factory].replace("local_limiter.configure", "from other import replacement as local_limiter\n    local_limiter.configure")),
            (factory, fixture[factory].replace("local_limiter.configure('display')", "site = local_limiter")),
            (factory, fixture[factory].replace("local_limiter.configure", "local_limiter.add_url_rule")),
            (factory, fixture[factory].replace("    local_limiter = Limiter", "    if flag:\n        local_limiter = Limiter")),
            (factory, fixture[factory].replace("    local_limiter.configure", "    site.jinja_env.autoescape = False\n    local_limiter.configure")),
            (template, fixture[template].replace("{{ details.label }}", "{{ details.label|safe }}")),
            (template, fixture[template].replace("{{ details.label }}", "{{ unsafe() }}")),
            (template, fixture[template].replace('data-display="{{ details.label }}"', 'data-display={{ details.label }}')),
            (template, fixture[template].replace('<h1{%', '<h1 title="{%')),
            (template, fixture[template].replace("<h1{%", "{% autoescape false %}<h1{%").replace("Inventory</h1>", "Inventory</h1>{% endautoescape %}")),
            (script, fixture[script].replace("element.className", "element.innerHTML")),
            (script, fixture[script].replace("setAttribute(key, attrs[key])", "setAttribute(key, attrs[other])")),
            (script, fixture[script].replace("setAttribute(key, attrs[key]);", "setAttribute(key, attrs[key]); reload();")),
            (script, fixture[script].replace("key === 'class'", "key === 'onclick'")),
            (script, fixture[script].replace("if (attrs)", "if (other)")),
            (script, fixture[script].replace("if (attrs) {", "if (attrs) { attrs = other;")),
            (script, fixture[script].replace("makeElement('a'", "makeElement('base'")),
            (script, fixture[script].replace("fetch('/api/inventory')", "fetch = fake; fetch('/api/inventory')")),
        )
        for path, value in changes:
            with self.subTest(path=path, value=value):
                graph, _, _ = self.project({**fixture, path: value})
                self.assertFalse(any(edge["type"] in {"DECLARED_PAGE_REQUEST_MATCH", "PAGE_CALLS_ENDPOINT"}
                                     for edge in graph["edges"]))
        parent = fixture["backend/widget/templates/frame.html"].replace("<!doctype html>",
            '<!doctype html><h1{% if details %} data-display="{{ details.label }}"{% endif %}>Heading</h1>')
        graph, _, _ = self.project({**fixture, template: fixture[template].replace("frame.html", "frame.jinja"),
                                    "backend/widget/templates/frame.jinja": parent})
        self.assertFalse(any(edge["type"] == "DECLARED_PAGE_REQUEST_MATCH" for edge in graph["edges"]))

    def test_prefreeze_authentication_binding_cites_each_opaque_operation(self):
        fixture = prefreeze_authentication_sample()
        graph, summary, data = self.project(fixture)
        self.assertEqual(summary["edgeCounts"], {"DECLARED_ENDPOINT_HOSTING": 2, "DECLARED_PAGE_REQUEST_MATCH": 2}, summary)
        nodes = {row["id"]: row for row in graph["nodes"]}
        evidence = {row["id"]: row for row in graph["evidence"]}
        expected = {
            "opaque_application_constructor": {b"from flask_login import LoginManager as SessionAuth", b"sign_in = SessionAuth()"},
            "opaque_application_initializer": {b"sign_in.init_app(site)"},
            "opaque_extension_auth_setting": {b"sign_in.login_view = 'accounts.sign_in'", b"sign_in.login_message = None"},
            "opaque_extension_auth_callback": {b"@sign_in.user_loader"},
        }
        for edge in graph["edges"]:
            self.assertEqual(edge["effectiveRouting"], "unknown")
            fragments = {kind: set() for kind in expected}
            for gap in edge["authorityGaps"]:
                if gap["kind"] not in expected:
                    continue
                for id_ in gap["evidenceIds"]:
                    self.assertIn(id_, edge["evidenceIds"])
                    cite = evidence[id_]
                    path = nodes[cite["fileId"]]["path"]
                    lines = data[path].splitlines(keepends=True)
                    fragment = b"".join(lines[cite["startLine"] - 1:cite["endLine"]])
                    self.assertEqual(sha256(fragment).hexdigest(), cite["sha256"])
                    fragments[gap["kind"]].add(fragment.strip())
            for kind, decisive in expected.items():
                self.assertTrue(decisive <= fragments[kind], (kind, fragments[kind]))

        factory = "backend/widget/__init__.py"
        earlier_constructor = fixture[factory].replace("    sign_in = SessionAuth()\n", "").replace(
            "    site = Framework", "    sign_in = SessionAuth()\n    site = Framework")
        _, earlier_summary, _ = self.project({**fixture, factory: earlier_constructor})
        self.assertEqual(earlier_summary["edgeCounts"], summary["edgeCounts"], earlier_summary)

    def test_prefreeze_authentication_binding_refuses_authority_changes(self):
        fixture = prefreeze_authentication_sample()
        factory = "backend/widget/__init__.py"
        original = fixture[factory]
        changes = (
            (factory, original.replace("sign_in.init_app(site)", "sign_in.init_app(other)")),
            (factory, original.replace("    sign_in.init_app(site)", "    if flag:\n        sign_in.init_app(site)")),
            (factory, original.replace("    sign_in.init_app(site)", "    sign_in.init_app(site)\n    sign_in.init_app(site)")),
            (factory, original.replace("    sign_in.init_app(site)", "    alias = sign_in\n    alias.init_app(site)")),
            (factory, original.replace("    sign_in.init_app(site)", "    sign_in = another\n    sign_in.init_app(site)")),
            (factory, original.replace("    sign_in.init_app(site)", "    from other import manager as sign_in\n    sign_in.init_app(site)")),
            (factory, original.replace("    sign_in.init_app(site)", "    send(sign_in)\n    sign_in.init_app(site)")),
            (factory, original.replace("    sign_in = SessionAuth()", "    if flag:\n        sign_in = SessionAuth()")),
            (factory, original.replace("    sign_in.login_message = None", "    sign_in.login_message = settings()")),
            (factory, original.replace("    sign_in.login_message = None", "    sign_in.login_view = 'changed'")),
            (factory, original.replace("@sign_in.user_loader", "@sign_in.route('/api/inventory')")),
            (factory, original.replace("return lookup_user(identifier)", "site.add_url_rule('/api/inventory')\n        return None")),
            (factory, original.replace("return lookup_user(identifier)", "return sign_in")),
            (factory, original.replace("    return site", "    return sign_in")),
            (factory, original.replace("    sign_in.init_app(site)", "    site = replaced\n    sign_in.init_app(site)")),
            ("backend/flask_login.py", "class LoginManager: pass\n"),
            ("compose.yaml", fixture["compose.yaml"].replace("    build:", "    command: other\n    build:")),
        )
        for path, value in changes:
            with self.subTest(path=path, value=value):
                graph, _, _ = self.project({**fixture, path: value})
                self.assertFalse(graph["edges"])
        namespace = original.replace("from flask_login import LoginManager as SessionAuth", "from lamps.session import SessionAuth")
        graph, _, _ = self.project({**fixture, factory: namespace, "backend/lamps/session.py": "class SessionAuth: pass\n"})
        self.assertFalse(graph["edges"])
        router = "backend/widget/inventory.py"
        graph, _, _ = self.project({**fixture, router: fixture[router] +
                                    "@catalog.get('/api/inventory')\ndef collision():\n    return []\n"})
        self.assertFalse(any(edge["type"] == "DECLARED_PAGE_REQUEST_MATCH" for edge in graph["edges"]))

    def test_declared_slice_cites_guarded_helper_without_admitting_dormant_route(self):
        graph, summary, data = self.project(declaration_slice_sample())
        self.assertEqual(summary["edgeCounts"], {"DECLARED_ENDPOINT_HOSTING": 2, "DECLARED_PAGE_REQUEST_MATCH": 2}, summary)
        nodes = {row["id"]: row for row in graph["nodes"]}
        evidence = {row["id"]: row for row in graph["evidence"]}
        for edge in graph["edges"]:
            self.assertEqual(edge["effectiveRouting"], "unknown")
            effects, = [gap for gap in edge["authorityGaps"] if gap["kind"] == "opaque_factory_effect"]
            fragments = []
            for id_ in effects["evidenceIds"]:
                self.assertIn(id_, edge["evidenceIds"])
                citation = evidence[id_]
                path = nodes[citation["fileId"]]["path"]
                lines = data[path].splitlines(keepends=True)
                fragment = b"".join(lines[citation["startLine"] - 1:citation["endLine"]])
                self.assertEqual(sha256(fragment).hexdigest(), citation["sha256"])
                fragments.append(fragment)
            self.assertTrue(any(b"start_jobs()" in fragment for fragment in fragments))
            self.assertTrue(any(b"emit(item)" in fragment for fragment in fragments))
            self.assertTrue(any(b"print(value)" in fragment for fragment in fragments))
            self.assertFalse(any(b"add_url_rule" in fragment for fragment in fragments))

    def test_declared_slice_denies_authority_changes_and_keeps_wrong_verb_unlinked(self):
        fixture = declaration_slice_sample()
        factory = "backend/widget/__init__.py"
        helper = "backend/widget/background.py"
        imported = "backend/widget/notifications.py"
        changes = (
            (factory, fixture[factory].replace("        start_jobs()", "        saved = site\n        start_jobs()")),
            (factory, fixture[factory].replace("        start_jobs()", "        attach = replacement\n        start_jobs()")),
            (factory, fixture[factory].replace("        start_jobs()", "        locals()['attach'] = replacement\n        start_jobs()")),
            (factory, fixture[factory].replace("        start_jobs()", "        return other\n        start_jobs()")),
            (helper, "def schedule():\n    from flask import current_app as proxy\n    aliased = proxy\n"
                     "    aliased.get('/api/inventory')(something)\n"),
            (helper, "def schedule():\n    from . import installer as installer_module\n    alias = installer_module\n"
                     "    alias.attach = replacement\n"),
            (helper, "def schedule():\n    from .inventory import items as endpoint\n    alias = endpoint\n"
                     "    alias.__code__ = replacement\n"),
            (helper, "def schedule():\n    from . import installer as installer_module\n    alias = installer_module\n"
                     "    setattr(alias, 'attach', replacement)\n"),
            (imported, "from flask import current_app\ncurrent_app.add_url_rule('/api/inventory')\ndef emit(value): pass\n"),
            (imported, "import flask as framework\ndef emit(value):\n    framework.current_app.get('/api/inventory')(other)\n"),
            (imported, "from flask import current_app\ndef emit(value):\n    current_app.config['SERVER_NAME'] = 'other.invalid'\n"),
            ("compose.yaml", fixture["compose.yaml"].replace("    build:", "    command: other\n    build:")),
        )
        for path, value in changes:
            with self.subTest(path=path, value=value):
                graph, _, _ = self.project({**fixture, path: value})
                self.assertFalse(graph["edges"])

        separate = "def schedule():\n    from flask import current_app\n    current_app.get('/healthz')(check)\n"
        _, summary, _ = self.project({**fixture, helper: separate})
        self.assertEqual(summary["edgeCounts"], {"DECLARED_ENDPOINT_HOSTING": 2, "DECLARED_PAGE_REQUEST_MATCH": 2}, summary)

        router = "backend/widget/inventory.py"
        graph, _, _ = self.project({**fixture, router: fixture[router].replace("methods=['GET']", "methods=['PUT']")})
        self.assertFalse(any(edge["type"] == "DECLARED_PAGE_REQUEST_MATCH" for edge in graph["edges"]))

    def test_blueprint_slice_cites_module_effect_and_tracked_route_wrapper(self):
        fixture = declaration_slice_sample()
        router = "backend/widget/inventory.py"
        guards = "backend/widget/access_rules.py"
        fixture[router] = ("from fixture_diagnostics import reporter\nfrom .access_rules import permitted\n"
                           "diagnostic = reporter(__name__)\n" + fixture[router]).replace(
                               "def items(", "@permitted\ndef items(")
        fixture[guards] = "def permitted(handler):\n    return handler\n"
        graph, summary, data = self.project(fixture)
        self.assertEqual(summary["edgeCounts"], {"DECLARED_ENDPOINT_HOSTING": 2, "DECLARED_PAGE_REQUEST_MATCH": 2}, summary)
        nodes = {row["id"]: row for row in graph["nodes"]}
        evidence = {row["id"]: row for row in graph["evidence"]}
        edge = next(edge for edge in graph["edges"] if edge["type"] == "DECLARED_PAGE_REQUEST_MATCH")
        gap = next(gap for gap in edge["authorityGaps"] if gap["kind"] == "opaque_blueprint_effect")
        fragments = set()
        for id_ in gap["evidenceIds"]:
            self.assertIn(id_, edge["evidenceIds"])
            row = evidence[id_]
            lines = data[nodes[row["fileId"]]["path"]].splitlines(keepends=True)
            fragment = b"".join(lines[row["startLine"] - 1:row["endLine"]])
            self.assertEqual(sha256(fragment).hexdigest(), row["sha256"])
            fragments.add(fragment.strip())
        self.assertIn(b"diagnostic = reporter(__name__)", fragments)
        self.assertIn(b"return handler", fragments)
        for path, replacement in (
            (router, fixture[router] + "\nif diagnostic:\n    catalog = replacement\n"),
            (router, fixture[router] + "\nalias = catalog\nalias.add_url_rule('/api/inventory')\n"),
            (router, fixture[router] + "\nif diagnostic:\n    items = replacement\n"),
            (guards, fixture[guards].replace("    return handler", "    from flask import current_app\n"
                                             "    current_app.add_url_rule('/api/inventory')\n    return handler")),
            (guards, "if ready:\n    def permitted(handler):\n        return handler\n"),
        ):
            with self.subTest(path=path, replacement=replacement):
                denied, _, _ = self.project({**fixture, path: replacement})
                self.assertFalse(denied["edges"])

    def test_declared_display_islands_and_factory_route_inventory(self):
        fixture = declaration_slice_sample()
        factory = "backend/widget/__init__.py"
        page = "backend/widget/templates/overview.html"
        display = ("{% with alerts = get_flashed_messages(with_categories=true) %}"
                   "{% if alerts %}<ul>{% for key, notice in alerts %}"
                   "<li class=\"label-{{ key }}\">{{ notice }}</li>{% endfor %}</ul>{% endif %}{% endwith %}")
        fixture[page] = fixture[page].replace("<h1", display + "<h1", 1)
        factory_route = "    @site.get('/healthz')\n    def health():\n        return 'ok'\n"
        fixture[factory] = fixture[factory].replace("    return site\n", factory_route + "    return site\n")
        _, summary, _ = self.project(fixture)
        self.assertEqual(summary["edgeCounts"], {"DECLARED_ENDPOINT_HOSTING": 3, "DECLARED_PAGE_REQUEST_MATCH": 2}, summary)
        for path, replacement in (
            (page, fixture[page].replace("<li class=", "<base href='/different/'><li class=", 1)),
            (page, fixture[page].replace("{{ notice }}", "{{ notice|safe }}")),
            (page, fixture[page].replace('class="label-{{ key }}"', 'class=label-{{ key }}')),
            (factory, fixture[factory].replace("'/healthz'", "'/api/inventory'")),
        ):
            with self.subTest(path=path, replacement=replacement):
                graph, _, _ = self.project({**fixture, path: replacement})
                nodes = {row["id"]: row for row in graph["nodes"]}
                self.assertFalse(any(edge["type"] == "DECLARED_PAGE_REQUEST_MATCH" and
                                     nodes[edge["to"]]["route"] == "/api/inventory" for edge in graph["edges"]))

    def test_declared_controls_preserve_authority_and_ownership_denials(self):
        fixture = declared_sample()
        factory, config, docker = "backend/widget/__init__.py", "backend/settings/gunicorn.py", "backend/Dockerfile"
        page, endpoint = "backend/widget/screens.py", "backend/widget/inventory.py"
        script, html = "backend/widget/static/inventory.js", "backend/widget/templates/overview.html"
        changes = (
            (factory, fixture[factory].replace("cache.init_app(site)", "site.add_url_rule('/api/inventory', view_func=other)")),
            (factory, fixture[factory].replace("cache.init_app(site)", "site = another\n    cache.init_app(site)")),
            (factory, fixture[factory].replace("register_error_handler(code, unavailable)", "add_url_rule(code, unavailable)")),
            (factory, fixture[factory].replace("'DISPLAY_FEATURE'", "'SERVER_NAME'")),
            (config, fixture[config].replace("hub.threadpool.maxsize", "hub.chdir")),
            (docker, fixture[docker].replace("/application/widget/cache", "/application/widget/static")),
            (page, fixture[page].replace("enhanced=True", "enhanced=details")),
            (page, fixture[page].replace("def show(section: PageName = 'home')", "def show(section: PageName)")),
            (endpoint, fixture[endpoint].replace("methods=['GET']", "methods=['POST']")),
            (endpoint, fixture[endpoint] + "@catalog.get('/api/inventory')\ndef duplicate():\n    return []\n"),
            (script, fixture[script].replace("createElement('span')", "createElement('script')")),
            (script, fixture[script].replace("fetch('/api/inventory')", "fetch('/api/' + label)")),
            (html, fixture[html].replace("<p>{{ details.name|forceescape }}</p>", "<script src='/external.js'></script>")),
            (html, fixture[html].replace("<p>{{ details.name|forceescape }}</p>", "<base href='https://other.invalid/'>")),
            (html, fixture[html].replace("|forceescape", "")),
            ("backend/widget/extensions.py", "from cache_package import Cache\ncache = Cache()\ncache.init_app = override\n"),
            ("compose.yaml", fixture["compose.yaml"].replace("    build:", "    command: other\n    build:")),
        )
        for path, value in changes:
            with self.subTest(path=path, value=value):
                graph, _, _ = self.project({**fixture, path: value})
                self.assertFalse(any(edge["type"] in {"DECLARED_PAGE_REQUEST_MATCH", "PAGE_CALLS_ENDPOINT"}
                                     for edge in graph["edges"]))
        child = fixture[html].replace("<script defer src=\"{{ url_for('static', filename='inventory.js') }}\"></script>", "")
        parent = "backend/widget/templates/frame.html"
        graph, _, _ = self.project({**fixture, html: child, parent: fixture[parent].replace("shared.js", "inventory.js")})
        self.assertFalse(any(edge["type"] == "DECLARED_PAGE_REQUEST_MATCH" for edge in graph["edges"]))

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
