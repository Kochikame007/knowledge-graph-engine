// Reads the embedded graph and provides search, ontology, the neighborhood view, and shared citation rendering.
"use strict";

// The local artifact is the only source of graph records and evidence.
const byId = id => document.getElementById(id);
const {bundle: base, profile, declarations, topology, trackedEntries, presentation} = JSON.parse(byId("data").textContent);
const bundle = Object.fromEntries(["nodes", "edges", "evidence"].map(key => [
  key, [...base[key], ...(declarations?.[key] ?? []), ...(topology?.[key] ?? [])]
]));
const text = (id, value) => { byId(id).textContent = value; };
function element(parent, tag, content, className) {
  const item = document.createElement(tag);
  if (content !== undefined) item.textContent = content;
  if (className) item.className = className;
  parent.append(item);
  return item;
}
const label = row => row.name ?? row.path;
const category = row => row.category ?? "Go";
const nodes = new Map(bundle.nodes.map(row => [row.id, row]));
const citations = new Map(bundle.evidence.map(row => [row.id, row]));
const outgoing = new Map(), incoming = new Map();
for (const edge of bundle.edges) {
  if (!outgoing.has(edge.from)) outgoing.set(edge.from, []);
  if (!incoming.has(edge.to)) incoming.set(edge.to, []);
  outgoing.get(edge.from).push(edge);
  incoming.get(edge.to).push(edge);
}
let seed;
let selectedEdge, searchPage = 0, relationshipPage = 0, mixed = false, edgeLabels = true;
const canvas = byId("diagram"), ink = canvas.getContext("2d");
const visibleNodes = new Set(), visibleEdges = new Map();
const points = new Map(), hitEdges = [];
const NODE_LIMIT = 24, EDGE_LIMIT = 36, EXPANSION_LIMIT = 12, NODE_HALF_HEIGHT = 23;
const groupColors = {Go:["#e5f3f3","#276878"], Docs:["#fbf0dd","#875823"], Modules:["#ebedfb","#525195"],
  Workflows:["#edf4e6","#426543"], Files:["#edf1f4","#486472"], Application:["#f5eaf5","#774b80"]};
const verbs = {DECLARES:"declares", REFERENCES:"references", CALLS:"calls", DECLARES_DOCUMENT:"contains the document",
  HAS_HEADING:"contains the heading", LINKS_TO:"has a declared link to", DECLARES_MODULE:"declares the module",
  DECLARES_GO_VERSION:"declares the Go version", REQUIRES:"declares a requirement for", REPLACES:"declares a replacement",
  DECLARES_WORKFLOW:"declares the workflow", HAS_JOB:"contains the job", NEEDS:"declares a dependency on",
  USES:"declares use of", PAGE_CALLS_ENDPOINT:"contains a request to", ENDPOINT_RUN_BY:"is bound to the declared launch of",
  DECLARED_PAGE_REQUEST_MATCH:"has a literal request matching the endpoint declaration",
  DECLARED_ENDPOINT_HOSTING:"is declared in the factory named by the service entry",
  DECLARES_SUBMODULE:"declares the submodule", OWNS_ENDPOINT:"owns the endpoint", HANDLED_BY:"is handled by",
  CONTAINS_PAGE:"contains the page", CONTAINS_HANDLER:"contains the handler",
  DECLARED_PAGE_REQUEST:"has a conditional declared request to", MATCHES_DECLARED_HANDLER:"matches the declared handler"};
const authorityLabels = {opaque_application_initializer:"Opaque app initializer", literal_flask_configuration:"Literal Flask configuration",
  opaque_application_constructor:"Opaque extension constructor", opaque_extension_auth_setting:"Declared authentication setting",
  opaque_factory_effect:"Factory behavior outside the declaration proof",
  opaque_blueprint_effect:"Blueprint behavior outside the declaration proof",
  opaque_extension_auth_callback:"Opaque authentication callback",
  opaque_extension_receiver_call:"Opaque extension receiver call",
  opaque_worker_hook:"Opaque worker hook effects", opaque_dom_behavior:"Opaque DOM helper effects",
  fixed_error_handler_registration:"Declared error handler registration", declared_launch_effects_unknown:"Declared launch",
  mounted_configuration_unknown:"Mounted configuration"};
const types = {File:"Tracked file", Document:"Markdown document", Heading:"Markdown heading",
  Module:"Go module declaration", GoVersion:"Declared Go version", ModuleVersion:"Declared module requirement",
  Replacement:"Declared module replacement", Workflow:"Actions workflow", Job:"Actions job", Reference:"Recorded reference",
  UIPage:"UI page", APIEndpoint:"API endpoint", Service:"Declared service",
  MavenProject:"Maven project", MavenModule:"Maven module", JavaHandler:"Java handler"};
const typeOf = node => node.kind === "Symbol" ? (node.name.startsWith("(") ? "Go method" : "Go function")
  : node.kind === "Reference" && node.state ? node.state + " reference" : types[node.kind] ?? node.kind;

// Populate the ontology and relationship filter from the embedded graph.
const typeCounts = new Map(), relationshipCounts = new Map();
for (const node of bundle.nodes) {
  const type = typeOf(node);
  typeCounts.set(type, (typeCounts.get(type) ?? 0) + 1);
}
for (const edge of bundle.edges) {
  const signature = [typeOf(nodes.get(edge.from)), edge.type, typeOf(nodes.get(edge.to))];
  const key = JSON.stringify(signature);
  relationshipCounts.set(key, (relationshipCounts.get(key) ?? 0) + 1);
}
for (const [type, count] of [...typeCounts].sort(([a], [b]) => a.localeCompare(b))) {
  element(byId("ontology-kinds"), "span", type + " · " + count, "ontology-kind");
}
for (const [signature, count] of [...relationshipCounts].sort(([a], [b]) => a.localeCompare(b))) {
  const [source, relation, target] = JSON.parse(signature);
  const row = element(byId("ontology-links"), "div", undefined, "ontology-row");
  row.dataset.relation = relation;
  element(row, "strong", source);
  element(row, "span", (verbs[relation] ?? relation) + " →", "relation-name").title = relation;
  element(row, "strong", target);
  element(row, "span", count, "quantity");
}
for (const kind of ["UIPage", "APIEndpoint", "Service"]) {
  if (!topology?.nodes.some(node => node.kind === kind)) continue;
  const item = document.createElement("span");
  item.textContent = types[kind];
  document.querySelector(".legend").append(item);
}
text("profile", presentation?.sourceNote ?? ((profile.target
  ? profile.target + ", Go " + profile.release + ", tags " + (profile.tags.join(", ") || "none") + ", cgo disabled."
  : "Default build context. Conditional files stay outside the graph.")
  + (profile.tests ? " Tests included in separate proof scopes." : " Tests excluded.")
  + " Examples " + (profile.examples ? "included" : "excluded") + "."));
for (const relation of Object.keys(verbs).slice(3)) {
  if (!bundle.edges.some(edge => edge.type === relation)) continue;
  const option = document.createElement("option");
  option.value = relation;
  option.textContent = verbs[relation];
  byId("relation").append(option);
}
// Inspector fields shared by both canvases.
function evidenceFor(record) {
  const ids = record.evidenceIds ?? (record.evidenceId ? [record.evidenceId] : []);
  return ids.map(id => citations.get(id));
}
const citationPath = cite => cite.path ?? nodes.get(cite.fileId).path;
function citationLocation(cite) {
  const path = citationPath(cite);
  return cite.scope === "whole-file" ? path + " · Whole file" : path + ":" + cite.startLine + "–" + cite.endLine;
}
function evidenceBlock(parent, record) {
  const cites = evidenceFor(record);
  if (!cites.length) return;
  const block = element(parent, "div", undefined, "evidence");
  for (const cite of cites) {
    element(block, "span", citationLocation(cite), "source-locator");
    const details = element(block, "details");
    element(details, "summary", "Citation details");
    element(details, "div", "SHA-256 " + cite.sha256);
    if (record.from) element(details, "div", "Edge " + record.id);
    element(details, "div", "Evidence " + cite.id);
  }
}
function authorityDetail(edge) {
  if (!edge.effectiveRouting) return "";
  const gaps = edge.authorityGaps.map(gap => (authorityLabels[gap.kind] ?? gap.kind) + ": "
    + gap.evidenceIds.map(id => {
      const cite = citations.get(id);
      return citationLocation(cite) + " · SHA-256 " + cite.sha256;
    }).join("; "));
  return " Declaration match only. Effective routing, startup, authentication, and runtime behavior are unknown. " + gaps.join(". ") + ".";
}
function renderNode(id, detail) {
  const node = nodes.get(id);
  const inEdges = (incoming.get(id) ?? []).filter(edge => edge.type !== "CALLS");
  const declaration = inEdges.find(edge => edge.type.startsWith("DECLARES") || edge.type.startsWith("HAS_")
    || edge.type === "REQUIRES" || edge.type === "REPLACES");
  const supporting = declaration ?? inEdges[0];
  const source = node.path ?? (supporting ? citationPath(evidenceFor(supporting)[0]) : null);
  const details = {"Type": typeOf(node), "Source name": label(node), "Source context": source ?? "Pinned repository",
    "Evidence": "Tracked at the displayed commit."};
  if (node.state) details["Reference status"] = node.state;
  if (node.scope) details["Declaration scope"] = node.scope.replaceAll("_", " ");
  if (node.route) details["Registered request"] = node.method + " " + node.route;
  if (node.handler) details["Handler"] = node.handler;
  if (node.template) details["Template"] = node.template;
  if (node.entryPoint) details["Declared launch"] = node.entryPoint + " · build context " + node.buildContext;
  if (node.effectiveRouting) details["Effective routing"] = "Unknown";
  detail.replaceChildren();
  for (const [label, value] of Object.entries(details)) {
    const term = document.createElement("dt"), description = document.createElement("dd");
    term.textContent = label;
    if (label === "Evidence" && (node.evidenceIds || supporting)) evidenceBlock(description, node.evidenceIds ? node : supporting);
    else description.textContent = value;
    detail.append(term, description);
  }
}
function graphConnections(id, direction = "both", relation = "") {
  const matches = new Map();
  for (const [orientation, index] of [["outgoing", outgoing], ["incoming", incoming]]) {
    if (direction !== "both" && direction !== orientation) continue;
    for (const edge of index.get(id) ?? []) {
      if ((relation && relation !== edge.type) || matches.has(edge.id)) continue;
      matches.set(edge.id, {edge, orientation, neighbor: orientation === "outgoing" ? edge.to : edge.from});
    }
  }
  return [...matches.values()];
}
function renderEdge(edge, id, detail) {
  const direction = edge.from === edge.to ? "Returns to this node" : edge.from === id ? "Outgoing from selected node"
    : edge.to === id ? "Incoming to selected node" : "Direction follows source to target";
  detail.replaceChildren();
  element(detail, "p", direction + ". ", "edge-direction");
  element(detail, "p", label(nodes.get(edge.from)) + " " + verbs[edge.type] + " " + label(nodes.get(edge.to)) + ". ", "edge-statement");
  evidenceBlock(detail, edge);
  const authority = authorityDetail(edge).trim();
  if (authority) element(detail, "p", authority, "scope");
}
// Neighborhood selection, bounded expansion, and the keyboard-accessible catalog.
function neighborhoodConnections(direction) {
  return graphConnections(seed, direction, byId("relation").value)
    .sort((a, b) => a.edge.id.localeCompare(b.edge.id));
}

function inspect(edge, focus = true) {
  selectedEdge = edge.id;
  renderEdge(edge, seed, byId("edge-detail"));
  paint();
  for (const control of byId("links").querySelectorAll("button[data-edge]")) {
    control.setAttribute("aria-pressed", String(control.dataset.edge === selectedEdge));
  }
  if (focus) byId("edge-heading").focus();
}
function expand(direction) {
  if (!seed) return;
  mixed = false;
  const available = neighborhoodConnections(direction).filter(({edge}) => !visibleEdges.has(edge.id));
  let added = 0;
  for (const {edge} of available) {
    const extra = [...new Set([edge.from, edge.to])].filter(id => !visibleNodes.has(id));
    if (added === EXPANSION_LIMIT || visibleEdges.size === EDGE_LIMIT || visibleNodes.size + extra.length > NODE_LIMIT) break;
    extra.forEach(id => visibleNodes.add(id));
    visibleEdges.set(edge.id, edge);
    added++;
  }
  text("graph-status", visibleNodes.size + " of " + NODE_LIMIT + " visible nodes, " + visibleEdges.size
    + " of " + EDGE_LIMIT + " visible links." + (added < available.length ? " More links exist." : "")
    + (!visibleEdges.size ? " No visible links for this selection." : ""));
  paint();
}
function choose(id, stay = false, focus = true) {
  if (!byId("full-graph").hidden) showView("graph", false);
  seed = id;
  relationshipPage = 0;
  text("seed", label(nodes.get(seed)));
  text("seed-id", seed);
  byId("node-identifier").hidden = false;
  byId("search-results").hidden = true;
  if (!stay || !visibleNodes.has(id)) {
    visibleEdges.clear();
    visibleNodes.clear();
    visibleNodes.add(id);
    selectedEdge = undefined;
    text("edge-detail", "Select a connection to inspect its citation.");
    expand(byId("direction").value);
  } else {
    selectedEdge = undefined;
    text("edge-detail", "Select a connection to inspect its citation.");
    paint();
  }
  showLinks();
  renderNode(seed, byId("node-detail"));
  if (focus) byId("seed").focus();
}
function nodeButton(parent, node, select) {
  const control = element(parent, "button", label(node));
  control.type = "button";
  control.addEventListener("click", select);
}
function search() {
  const needle = byId("filter").value.trim().toLowerCase();
  const matches = bundle.nodes.filter(row => label(row).toLowerCase().includes(needle)
    || row.path?.toLowerCase().includes(needle) || row.id.includes(needle));
  const offset = searchPage * 30;
  byId("matches").replaceChildren(...matches.slice(offset, offset + 30).map(row => {
    const result = document.createElement("li");
    nodeButton(result, row, () => {
      if (byId("full-graph").hidden) choose(row.id);
      else selectMapNode(row.id, true);
    });
    result.append(" ", category(row), " · ", row.kind);
    return result;
  }));
  byId("previous").hidden = !searchPage;
  byId("next").hidden = offset + 30 >= matches.length;
  text("search-status", matches.length > 30 ? "Showing " + (offset + 1) + "–" + Math.min(offset + 30, matches.length)
    + " of " + matches.length + " matches." : matches.length + " matches.");
}
function showLinks() {
  if (!seed) return;
  const results = neighborhoodConnections(byId("direction").value);
  const offset = relationshipPage * 80;
  byId("links").replaceChildren(...results.slice(offset, offset + 80).map(({edge, orientation, neighbor}) => {
    const result = document.createElement("li");
    const support = evidenceFor(edge);
    const details = document.createElement("details");
    const summary = document.createElement("summary");
    summary.textContent = support.length === 1 ? "Pinned citation" : "Pinned citations";
    details.append(summary);
    for (const cite of support) {
      details.append(citationLocation(cite), document.createElement("br"), "SHA-256 " + cite.sha256,
        document.createElement("br"));
    }
    details.append(edge.id);
    const evidenceButton = document.createElement("button");
    evidenceButton.type = "button";
    evidenceButton.dataset.edge = edge.id;
    evidenceButton.textContent = "Select connection";
    evidenceButton.setAttribute("aria-pressed", String(edge.id === selectedEdge));
    evidenceButton.addEventListener("click", () => inspect(edge));
    result.append(orientation + " · " + verbs[edge.type] + " ");
    nodeButton(result, nodes.get(neighbor), () => choose(neighbor, true));
    result.append(" ", evidenceButton, details);
    return result;
  }));
  byId("previous-links").hidden = !relationshipPage;
  byId("next-links").hidden = offset + 80 >= results.length;
  text("results-status", results.length > 80 ? "Showing " + (offset + 1) + "–" + Math.min(offset + 80, results.length)
    + " of " + results.length + " links." :
    results.length ? results.length + " links." : "No matching link in this graph.");
}
// Neighborhood geometry and canvas hit testing.
function layoutNeighborhood() {
  const middle = canvas.width / 2;
  const callers = new Set([...visibleEdges.values()].filter(edge => edge.to === seed).map(edge => edge.from));
  const sides = [[], []];
  for (const id of visibleNodes) {
    if (id !== seed) sides[callers.has(id) ? 0 : 1].push(id);
  }
  const maxRows = Math.max(...sides.map(side => Math.ceil(side.length / (side.length > 10 ? 2 : 1))));
  const height = Math.min(610, Math.max(270, 120 + maxRows * 71));
  if (canvas.height !== height) canvas.height = height;
  points.set(seed, [middle, canvas.height / 2]);
  for (const [index, side] of sides.entries()) {
    const direction = index ? 1 : -1;
    const rows = Math.ceil(side.length / (side.length > 10 ? 2 : 1));
    side.forEach((id, position) => {
      const offset = side.length > 10 ? 177 + 222 * Math.floor(position / rows) : 333;
      const row = position % rows;
      const gap = rows > 1 ? Math.min(87, (canvas.height - 104) / (rows - 1)) : 0;
      const y = canvas.height / 2 + (row - (rows - 1) / 2) * gap;
      points.set(id, [middle + direction * offset, y]);
    });
  }
}
function fitLabel(label, maxWidth) {
  if (ink.measureText(label).width <= maxWidth) return label;
  const last = label.split("/").at(-1);
  if (last !== label && ink.measureText("…/" + last).width <= maxWidth) return "…/" + last;
  while (label.length && ink.measureText(label + "…").width > maxWidth) label = label.slice(0, -1);
  return label + "…";
}
function paint() {
  if (!ink || !seed) return;
  ink.clearRect(0, 0, canvas.width, canvas.height);
  points.clear();
  hitEdges.length = 0;
  if (mixed) {
    if (canvas.height !== 610) canvas.height = 610;
    const application = [...visibleNodes].filter(id => category(nodes.get(id)) === "Application");
    application.forEach((id, index) => points.set(id, [canvas.width * (index + .5) / application.length, 65]));
    [...visibleNodes].filter(id => !points.has(id)).forEach((id, index) => points.set(id, [
      index % 2 ? 825 : 275, application.length ? 180 + Math.floor(index / 2) * 120 : 70 + Math.floor(index / 2) * 150
    ]));
  } else {
    layoutNeighborhood();
  }
  const lanes = new Map();
  for (const edge of visibleEdges.values()) {
    const key = [edge.from, edge.to].sort().join(" ");
    if (!lanes.has(key)) lanes.set(key, []);
    lanes.get(key).push(edge);
  }
  for (const lane of lanes.values()) lane.forEach((edge, index) => stroke(edge, index, lane.length));
  ink.textAlign = "left";
  ink.textBaseline = "middle";
  for (const [id, [x, y]] of points) {
    const halfWidth = nodeHalfWidth(id);
    const row = nodes.get(id);
    const [fill, border] = groupColors[category(row)] ?? groupColors.Files;
    const left = x - halfWidth, top = y - NODE_HALF_HEIGHT;
    ink.fillStyle = id === seed ? "#163e48" : fill;
    ink.strokeStyle = border;
    ink.lineWidth = id === seed ? 2.6 : 1.2;
    ink.fillRect(left, top, halfWidth * 2, NODE_HALF_HEIGHT * 2);
    ink.strokeRect(left, top, halfWidth * 2, NODE_HALF_HEIGHT * 2);
    ink.fillStyle = id === seed ? "#bcdfde" : border;
    ink.font = "600 12px system-ui";
    ink.fillText(fitLabel(typeOf(row), halfWidth * 2 - 24), left + 12, y - 9);
    ink.fillStyle = id === seed ? "#ffffff" : "#162f3a";
    ink.font = "600 16px system-ui";
    ink.fillText(fitLabel(label(row), halfWidth * 2 - 24), left + 12, y + 9);
  }
  if (edgeLabels) {
    for (const item of hitEdges) {
      if (mixed || hitEdges.length <= 4 || item.edge.id === selectedEdge) drawEdgeLabel(item);
    }
  }
}
function nodeHalfWidth(id) {
  if (mixed) return category(nodes.get(id)) === "Application" ? 140 : 172;
  return visibleNodes.size > 11 ? (id === seed ? 90 : 83) : 125;
}
function drawEdgeLabel(item) {
  const {edge, hit: [x, y]} = item;
  const active = edge.id === selectedEdge;
  const [fill, border] = groupColors[category(nodes.get(edge.from))] ?? groupColors.Files;
  ink.font = "600 12px system-ui";
  ink.textAlign = "center";
  const caption = fitLabel(verbs[edge.type] ?? edge.type, mixed ? 145 : 96);
  const halfWidth = ink.measureText(caption).width / 2 + 7;
  const top = Math.max(4, y - 22);
  item.tagBounds = [x - halfWidth, top, x + halfWidth, top + 19];
  ink.fillStyle = active ? "#fff" : fill;
  ink.strokeStyle = border;
  ink.lineWidth = active ? 1.6 : 1;
  ink.beginPath();
  ink.roundRect(x - halfWidth, top, halfWidth * 2, 19, 4);
  ink.fill();
  ink.stroke();
  ink.fillStyle = border;
  ink.fillText(caption, x, top + 10);
}
function stroke(edge, index, count) {
  const [fx, fy] = points.get(edge.from), [tx, ty] = points.get(edge.to);
  let x, y, angle, hit;
  const active = edge.id === selectedEdge;
  const [, border] = groupColors[category(nodes.get(edge.from))] ?? groupColors.Files;
  ink.strokeStyle = active ? "#146d9a" : border;
  ink.fillStyle = ink.strokeStyle;
  ink.lineWidth = active ? 3.5 : 1.5;
  ink.beginPath();
  if (edge.from === edge.to) {
    x = tx + 42; y = ty - NODE_HALF_HEIGHT; angle = 2.0;
    ink.moveTo(fx + 30, fy - NODE_HALF_HEIGHT);
    ink.bezierCurveTo(fx + 22, fy - 61 - index * 5, fx + 85, fy - 61 - index * 5, x, y);
    hit = [fx + 50, fy - 47 - index * 4];
  } else {
    const dx = tx - fx, dy = ty - fy, distance = Math.hypot(dx, dy);
    const ux = dx / distance, uy = dy / distance;
    const startRadius = Math.min(nodeHalfWidth(edge.from) / Math.abs(ux), NODE_HALF_HEIGHT / Math.abs(uy));
    const endRadius = Math.min(nodeHalfWidth(edge.to) / Math.abs(ux), NODE_HALF_HEIGHT / Math.abs(uy));
    const offset = (index - (count - 1) / 2) * 23 * (edge.from < edge.to ? 1 : -1);
    const cx = (fx + tx) / 2 - uy * offset, cy = (fy + ty) / 2 + ux * offset;
    const sx = fx + ux * startRadius, sy = fy + uy * startRadius;
    x = tx - ux * endRadius; y = ty - uy * endRadius;
    angle = Math.atan2(y - cy, x - cx);
    ink.moveTo(sx, sy);
    ink.quadraticCurveTo(cx, cy, x, y);
    hit = [(sx + 2 * cx + x) / 4, (sy + 2 * cy + y) / 4];
  }
  ink.stroke();
  ink.beginPath();
  ink.moveTo(x, y);
  ink.lineTo(x - 11 * Math.cos(angle - .48), y - 11 * Math.sin(angle - .48));
  ink.lineTo(x - 11 * Math.cos(angle + .48), y - 11 * Math.sin(angle + .48));
  ink.closePath();
  ink.fill();
  hitEdges.push({edge, hit});
}
function canvasHit(event) {
  const bounds = canvas.getBoundingClientRect();
  const x = (event.clientX - bounds.left) * canvas.width / bounds.width;
  const y = (event.clientY - bounds.top) * canvas.height / bounds.height;
  const node = [...points].find(([id, [a, b]]) => Math.abs(x - a) <= nodeHalfWidth(id) && Math.abs(y - b) <= NODE_HALF_HEIGHT);
  if (node) return {node: node[0]};
  const tag = hitEdges.find(({tagBounds}) => tagBounds && x >= tagBounds[0] && x <= tagBounds[2]
    && y >= tagBounds[1] && y <= tagBounds[3]);
  if (tag) return {edge: tag.edge};
  const hit = hitEdges.map(({edge, hit}) => [Math.hypot(x - hit[0], y - hit[1]), edge])
    .sort((a, b) => a[0] - b[0])[0];
  return hit && hit[0] <= 16 ? {edge: hit[1]} : {};
}
canvas.addEventListener("click", event => {
  const result = canvasHit(event);
  if (result.node) choose(result.node, true, false);
  else if (result.edge) inspect(result.edge, false);
});
canvas.addEventListener("mousemove", event => {
  const result = canvasHit(event);
  canvas.title = result.node ? label(nodes.get(result.node)) : result.edge ? verbs[result.edge.type] : "";
});
// Browser controls and view switching.
const searchResults = byId("search-results"), filter = byId("filter");
filter.addEventListener("focus", () => { searchResults.hidden = false; });
filter.addEventListener("input", () => { searchPage = 0; search(); searchResults.hidden = false; });
byId("catalog").addEventListener("keydown", event => {
  if (event.key === "Escape" && !searchResults.hidden) {
    event.preventDefault();
    filter.focus();
    searchResults.hidden = true;
  }
});
document.addEventListener("focusin", event => {
  if (!byId("catalog").contains(event.target)) searchResults.hidden = true;
});
byId("previous").addEventListener("click", () => { searchPage--; search(); byId("filter").focus(); });
byId("next").addEventListener("click", () => { searchPage++; search(); byId("filter").focus(); });
byId("direction").addEventListener("change", () => { if (seed) choose(seed, false, false); });
byId("relation").addEventListener("change", () => { if (seed) choose(seed, false, false); });
byId("expand-in").addEventListener("click", () => expand("incoming"));
byId("expand-out").addEventListener("click", () => expand("outgoing"));
byId("center").addEventListener("click", () => { if (seed) choose(seed, false, false); });
byId("edge-labels").addEventListener("click", event => {
  edgeLabels = !edgeLabels;
  event.currentTarget.setAttribute("aria-pressed", String(edgeLabels));
  paint();
});
byId("fit").addEventListener("click", event => {
  const fitted = canvas.parentElement.classList.toggle("fit");
  event.currentTarget.setAttribute("aria-pressed", String(fitted));
});
byId("previous-links").addEventListener("click", () => { relationshipPage--; showLinks(); byId("connections-heading").focus(); });
byId("next-links").addEventListener("click", () => { relationshipPage++; showLinks(); byId("connections-heading").focus(); });
function showView(view, focus = true) {
  byId("explorer").hidden = view !== "graph";
  byId("catalog").hidden = view === "ontology";
  byId("ontology").hidden = view !== "ontology";
  byId("full-graph").hidden = view !== "full";
  for (const name of ["graph", "full", "ontology"]) {
    byId(name + "-view").setAttribute("aria-pressed", String(name === view));
  }
  if (view === "full") {
    openFullGraph();
    if (focus) byId("full-heading").focus();
  }
  if (view === "ontology" && focus) byId("ontology-heading").focus();
}
byId("graph-view").addEventListener("click", () => showView("graph"));
byId("full-view").addEventListener("click", () => showView("full"));
byId("ontology-view").addEventListener("click", () => showView("ontology"));
search();
// Pick one real relationship per category for the opening neighborhood.
const initial = bundle.edges.find(edge => edge.type === "CALLS" && edge.from !== edge.to) ?? bundle.edges[0];
const initialNode = initial?.from ?? bundle.nodes[0]?.id;
function overview() {
  byId("direction").value = "both";
  byId("relation").value = "";
  visibleNodes.clear();
  visibleEdges.clear();
  mixed = true;
  selectedEdge = undefined;
  text("edge-detail", "Select a connection to inspect its citation.");
  for (const [lane, preferred] of [["Go", "CALLS"], ["Docs", "LINKS_TO"], ["Modules", "REQUIRES"], ["Workflows", "NEEDS"]]) {
    const candidates = bundle.edges.filter(edge => category(nodes.get(edge.from)) === lane && edge.from !== edge.to);
    const edge = candidates.find(edge => edge.type === preferred && nodes.get(edge.to).kind !== "Reference"
        && nodes.get(edge.from).path !== nodes.get(edge.to).path)
      ?? candidates.find(edge => edge.type === preferred && nodes.get(edge.to).kind !== "Reference")
      ?? candidates.find(edge => nodes.get(edge.to).kind !== "Reference");
    if (!edge) continue;
    visibleEdges.set(edge.id, edge);
    visibleNodes.add(edge.from);
    visibleNodes.add(edge.to);
  }
  const path = applicationPath();
  for (const edge of path) {
    visibleEdges.set(edge.id, edge);
    visibleNodes.add(edge.from);
    visibleNodes.add(edge.to);
  }
  if (!visibleNodes.size) {
    if (initialNode) choose(initialNode, false, false);
    return;
  }
  text("graph-status", visibleNodes.size + " visible nodes, " + visibleEdges.size
    + " visible links in the overview. Select a node to explore up to 24 nodes and 36 links.");
  choose(path[0]?.from ?? visibleNodes.values().next().value, true, false);
}
function applicationPath() {
  const application = topology?.edges ?? [];
  for (const [request, hosting] of [["PAGE_CALLS_ENDPOINT", "ENDPOINT_RUN_BY"],
                                     ["DECLARED_PAGE_REQUEST_MATCH", "DECLARED_ENDPOINT_HOSTING"]]) {
    for (const edge of application) {
      if (edge.type !== request) continue;
      const launch = outgoing.get(edge.to)?.find(item => item.type === hosting);
      if (launch) return [edge, launch];
    }
  }
  return application.slice(0, 1);
}
function navigation(title, action) {
  const control = document.createElement("button");
  control.type = "button";
  control.textContent = title;
  control.setAttribute("aria-pressed", String(title === "Overview" && mixed));
  control.addEventListener("click", () => {
    for (const button of byId("categories").querySelectorAll("button")) {
      button.setAttribute("aria-pressed", String(button === control));
    }
    action();
  });
  byId("categories").append(control);
  return control;
}
navigation("Overview", overview);
for (const lane of ["Go", "Docs", "Modules", "Workflows"]) {
  const edge = bundle.edges.find(edge => category(nodes.get(edge.from)) === lane);
  const node = edge?.from ?? bundle.nodes.find(row => category(row) === lane)?.id;
  navigation(lane, () => {
    byId("direction").value = "both";
    byId("relation").value = "";
    choose(node);
  }).disabled = !node;
}
if (topology?.nodes.length) navigation("Application", () => {
  byId("direction").value = "both";
  byId("relation").value = "";
  choose(applicationPath()[0]?.from ?? topology.nodes.find(row => row.kind !== "File").id);
});
if (declarations?.nodes.length || topology?.nodes.length) {
  overview();
  byId("categories").firstElementChild.setAttribute("aria-pressed", "true");
}
else if (initialNode) choose(initialNode, false, false);
else text("graph-status", "This artifact contains no represented nodes.");

