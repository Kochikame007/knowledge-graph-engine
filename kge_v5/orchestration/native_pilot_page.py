"""Local browser presentation for the direct native pilot."""

import base64
from hashlib import sha256
from html import escape

from kge_v5.orchestration import native_workspace_view as workspace
from kge_v5.orchestration import freshness_workspace_view as freshness


SCRIPT = r"""
const byId = id => document.getElementById(id);
const form = byId("pair"), notice = byId("notice"), action = byId("action");
function pairingRecovery(fallback) {
  const role = form.dataset.demoRole;
  return role ? "In the demo terminal, type restart " + role + " and open the new URL to pair again." : fallback;
}
const heading = byId("stage"), refresh = byId("refresh");
const conditionText = byId("condition"), citationDisclosure = byId("evidence");
const bindingEndpoints = byId("binding-endpoints");
const base = location.pathname;
let ticket = null, confirmed = null, finding = "", direction = "outgoing", endpointOrigin = null;
const roles = {"operator":"Operator", "native-reviewer":"Native reviewer",
  "knowledge-reviewer":"Knowledge reviewer", "publisher":"Publisher", "reader":"Reader"};
const explanations = {
  READY: "Inspect the scope and confirm the displayed action.",
  NO_ACTION: "Refresh after the next role completes its step.",
  BUSY: "An action is in progress. Refresh to check the persisted outcome.",
  RECONCILE_REQUIRED: "This action has an unresolved outcome. Reconcile it in the CLI before continuing.",
  FAILED: "A repository job failed. Ask the operator to inspect the saved run with guide status.",
  REVIEW_REQUIRED: "This plan or review is out of date. Prepare the current run for review."
};
const knownDenied = {
  ACTION_STALE: "This action is out of date.", SESSION_STALE: "The run advanced elsewhere.",
  PLAN_STALE: explanations.REVIEW_REQUIRED, STALE_BASE: explanations.REVIEW_REQUIRED,
  BUSY: explanations.BUSY, STORE_BUSY: explanations.BUSY,
  RECONCILE_REQUIRED: explanations.RECONCILE_REQUIRED, ACCESS_DENIED: "This run is unavailable in your current scope.",
  SCOPE_UNAVAILABLE: "The approved source scope is unavailable. Refresh after its authority is restored.",
  APPROVAL_REQUIRED: "The required approval is missing.", APPROVAL_MISMATCH: "The displayed approval changed."
};
async function request(route, body, nonce) {
  const headers = {};
  if (body) headers["Content-Type"] = "application/json";
  if (nonce) headers["X-KGE-Action"] = nonce;
  const response = await fetch(base + "/" + route, {
    method: body ? "POST" : "GET", headers, cache: "no-store",
    body: body ? JSON.stringify(body) : undefined
  });
  const payload = await response.json();
  if (!payload || typeof payload !== "object" || Array.isArray(payload)) throw new Error("Unreadable response");
  if (!response.ok) throw new Error(typeof payload.error === "string" ? payload.error : "Unreadable response");
  return payload;
}
function pairRow(container, label, value) {
  if (value == null) return;
  const term = document.createElement("dt"), definition = document.createElement("dd");
  term.textContent = label; definition.textContent = value;
  container.append(term, definition);
}
function evidence(container, citations) {
  container.replaceChildren();
  for (const row of citations) {
    const item = document.createElement("li");
    item.textContent = row.repositoryId + " • " + row.commit + " • " + row.path +
      (row.startLine == null ? " (whole file)" : ":" + row.startLine + "–" + row.endLine) +
      " • SHA-256 " + row.contentDigest;
    container.append(item);
  }
}
function condition(candidate) {
  const {authority, segment} = candidate.condition;
  return "Applies to the approved literal " + authority.scheme + "://" + authority.host + ":" + authority.port +
    " when the ID is one path segment of " + segment.minimum + "–" + segment.maximum +
    " ASCII letters, digits, underscores or hyphens (" + segment.alphabet + ").";
}
function renderCandidate(candidate, published, pins = {}) {
  const nodes = [candidate.caller, candidate.method + " " + candidate.callerRoute,
    candidate.method + " " + candidate.providerRoute, candidate.handler];
  const steps = ["Invokes", "Resolves under condition", "Handled by"];
  const relationships = steps.map((label, index) => [nodes[index], label, nodes[index + 1]]);
  const list = byId("path");
  list.replaceChildren();
  for (const [source, label, destination] of direction === "incoming" ? [...relationships].reverse() : relationships) {
    const item = document.createElement("li");
    const relation = document.createElement("p");
    relation.textContent = source + " · " + label + " · " + destination;
    item.append(relation);
    if (label === "Resolves under condition") {
      bindingEndpoints.hidden = !published;
      item.append(conditionText, citationDisclosure, bindingEndpoints);
    }
    list.append(item);
  }
  conditionText.textContent = condition(candidate);
  evidence(citationDisclosure.querySelector("ul"), candidate.citations);
  const sourcePins = Object.keys(pins).length ? pins :
    Object.fromEntries(candidate.citations.map(row => [row.repositoryId, row.commit]));
  finding = published ? [
    "The published graph conditionally links " + candidate.caller + " to " + candidate.handler + ".",
    condition(candidate), ...nodes.map((node, index) => index ? steps[index - 1] + " · " + node : node),
    "Published revision " + candidate.revision,
    "Publication " + candidate.publicationId,
    ...Object.entries(sourcePins).map(([repo, pin]) => repo + " " + pin),
    ...Array.from(citationDisclosure.querySelector("ul").children, node => node.textContent)
  ].join("\n") + "\n" : "";
}
function handoff(data) {
  if (data.stage === "Conditional candidate awaiting native review") return "Hand off to the native reviewer.";
  if (data.stage === "Native selection approved") return "Native selection approved. The operator can continue eligible jobs.";
  if (data.stage === "Staged for approval") return "Candidate staged. Hand off to the knowledge reviewer.";
  if (data.stage === "Candidate approved. Publication is pending.") return "Hand off to the publisher.";
  if (data.stage === "Published" && data.role !== "reader") return "The reader can now open the authorized publication.";
  return explanations[data.availability] || "";
}
function confirmation(data, request) {
  if (!request) return "";
  switch (request.action) {
    case "preflight": return "Check the approved source scope for this guided session.";
    case "prepare-native": return "Prepare the native candidate for reviewed plan " + request.digest + ".";
    case "approve-native": return "Approve the displayed " + data.nativeCandidate.caller +
      " occurrence under native review " + request.digest + ".";
    case "advance": return "Advance repository " + request.target + " at pin " + data.pins[request.target] +
      " under reviewed plan " + request.digest + ".";
    case "review": return "Review staged proposal " + request.target + ".";
    case "approve": return "Approve proposal " + request.target + " at review digest " + request.digest + ".";
    case "activate": return "Activate proposal " + request.target + " reviewed against " +
      (data.reviewedBase || "an empty workspace") + ".";
    case "expose-refresh": return "Show the approved newer pair. The baseline stays active.";
  }
}
function draw(data) {
  drawFreshness(data);
  if (workspaceIntake(data)) return;
  if (!Object.hasOwn(roles, data.role) || typeof data.stage !== "string" ||
      !Object.hasOwn(explanations, data.availability)) throw new Error("Unreadable status");
  confirmed = data;
  form.hidden = true;
  byId("workflow").hidden = false;
  byId("role").textContent = "Acting as " + roles[data.role];
  heading.textContent = data.stage;
  const info = byId("facts");
  info.replaceChildren();
  renderRunIdentity(data, info);
  renderHistory(data);
  pairRow(info, "Workspace active revision", data.activeRevision);
  pairRow(info, "Completed jobs", data.counts.completedJobs + " of " + data.counts.requested);
  pairRow(info, "Reviewed objective", data.objective);
  for (const [repository, pin] of Object.entries(data.pins || {})) pairRow(info, repository, pin);
  pairRow(info, "Reviewed plan", data.plan);
  pairRow(info, "Native review request", data.requestId);
  pairRow(info, "Mapped provider", data.mappingTarget);
  pairRow(info, "Knowledge proposal", data.proposal);
  pairRow(info, "Review digest", data.reviewDigest);
  pairRow(info, "Reviewed base revision", data.reviewedBase);
  pairRow(info, "Published revision", data.publishedRevision);
  const result = data.result;
  const published = data.role === "reader" && data.stage === "Published" && result?.available === true &&
    /^rev:[a-f0-9]{64}$/.test(data.publishedRevision) && result.revision === data.publishedRevision &&
    (data.activeRevision == null || data.activeRevision === data.publishedRevision) &&
    /^pub:[a-f0-9]{64}$/.test(data.publishedPublicationId) && result.publicationId === data.publishedPublicationId &&
    result.paths?.outgoing && result.paths?.incoming && Array.isArray(result.citations) && result.citations.length === 3;
  const candidate = published ? result : data.role === "reader" ? null : data.nativeCandidate;
  if (published) pairRow(info, "Publication ID", result.publicationId);
  resetEndpoint();
  byId("finding").hidden = !candidate;
  byId("reader-controls").hidden = !published;
  if (candidate) renderCandidate(candidate, published, data.pins);
  else clearFinding();
  ticket = data.action;
  action.hidden = !ticket;
  action.disabled = !ticket;
  if (ticket) action.textContent = data.actionLabel;
  byId("target").textContent = confirmation(data, ticket?.request);
  notice.textContent = data.result && !published
    ? "Published revision " + data.publishedRevision + ". Authorized browser view unavailable."
    : handoff(data);
  if (createdRunPending && data.runId) {
    createdRunPending = false;
    notice.textContent = "Run created. " + notice.textContent;
  }
  heading.focus();
}
function clearFinding() {
  resetEndpoint();
  byId("finding").hidden = true;
  byId("reader-controls").hidden = true;
  bindingEndpoints.hidden = true;
  byId("path").replaceChildren();
  citationDisclosure.querySelector("ul").replaceChildren();
  citationDisclosure.open = false;
  conditionText.textContent = "";
  finding = "";
}
function held(message) {
  drawFreshness({});
  ticket = null;
  action.hidden = true;
  action.disabled = true;
  if (confirmed) {
    if (confirmed.role === "reader") clearFinding();
    notice.textContent = message + " Last confirmed: " + confirmed.stage + ". Refresh status.";
    heading.focus();
  } else {
    notice.textContent = "Pair with the code shown in the launcher.";
  }
}
function statusError(error) {
  drawFreshness({});
  if (["ACCESS_DENIED", "SCOPE_UNAVAILABLE"].includes(error.message) ||
      error.message === "SESSION_REQUIRED" && !byId("workflow").hidden) {
    clearFinding();
    renderHistory({});
    byId("facts").replaceChildren();
    byId("target").textContent = "";
    confirmed = null;
    action.hidden = true;
    ticket = null;
    const expired = error.message === "SESSION_REQUIRED";
    heading.textContent = expired ? "Browser session expired" : "Run unavailable in your current scope";
    notice.textContent = expired ? pairingRecovery("Start a new local launcher and pair again.") : knownDenied[error.message];
    heading.focus();
    return;
  }
  held(knownDenied[error.message] || "Current status unavailable.");
}
async function load() {
  refresh.disabled = true;
  try { draw(await request("status")); }
  finally { refresh.disabled = false; }
}
form.addEventListener("submit", async event => {
  event.preventDefault();
  const input = byId("code"), code = input.value.trim();
  input.value = "";
  try {
    const paired = await request("pair", {code});
    if (paired.paired !== true) throw new Error("Unreadable pairing");
    await load();
  } catch (error) {
    notice.textContent = error.message === "PAIR_UNAVAILABLE" || error.message === "SESSION_REQUIRED"
      ? pairingRecovery("Start a new local launcher and open its pairing page.")
      : "Pairing or status is unavailable. Check the launcher and try again.";
  }
});
refresh.addEventListener("click", () => load().catch(statusError));
action.addEventListener("click", async () => {
  if (!ticket) return;
  const confirmedAction = ticket;
  ticket = null;
  action.hidden = true;
  action.disabled = true;
  refresh.disabled = true;
  notice.textContent = "Action submitted. Waiting for the persisted result.";
  heading.focus();
  try {
    const result = await request("advance", confirmedAction.request, confirmedAction.nonce);
    if (result.advanced !== true || Object.keys(result).length !== 1) throw new Error("Unreadable acknowledgment");
  } catch (error) {
    if (error.message === "JOB_FAILED") {
      try { await load(); }
      catch { held("A repository job failed. Check the saved run with guide status."); }
      refresh.disabled = false;
      return;
    }
    if (error.message === "ACCESS_DENIED" || error.message === "SESSION_REQUIRED") {
      statusError(error);
      if (error.message === "ACCESS_DENIED") {
        try {
          await load();
          notice.textContent = "Action denied. " + notice.textContent;
        } catch (statusFailure) { statusError(statusFailure); }
      }
      refresh.disabled = false;
      return;
    }
    held(knownDenied[error.message] || "Action outcome unconfirmed.");
    refresh.disabled = false;
    return;
  }
  try { await load(); }
  catch (error) {
    if (error.message === "ACCESS_DENIED" || error.message === "SESSION_REQUIRED") statusError(error);
    else held("Action acknowledged. Current status unavailable.");
  }
});
for (const [id, orientation] of [["forward", "outgoing"], ["reverse", "incoming"]]) {
  const control = byId(id);
  control.addEventListener("click", () => {
    if (!finding) return;
    direction = orientation;
    renderCandidate(confirmed.result, true);
    byId("forward").setAttribute("aria-pressed", String(direction === "outgoing"));
    byId("reverse").setAttribute("aria-pressed", String(direction === "incoming"));
    byId("trace-heading").focus();
  });
}
function resetEndpoint() {
  byId("endpoint").hidden = true;
  byId("trace-body").hidden = false;
  byId("endpoint-heading").textContent = "";
  byId("endpoint-route").textContent = "";
  endpointOrigin = null;
}
for (const [id, side] of [["caller-endpoint", "caller"], ["handler-endpoint", "handler"]]) {
  const control = byId(id);
  control.addEventListener("click", () => {
    const result = confirmed?.result;
    if (!finding || !result?.available) return;
    endpointOrigin = control;
    byId("endpoint-heading").textContent = result[side];
    byId("endpoint-route").textContent = result.method + " " +
      result[side === "caller" ? "callerRoute" : "providerRoute"];
    byId("trace-body").hidden = true;
    byId("endpoint").hidden = false;
    byId("endpoint-heading").focus();
  });
}
byId("trace-back").addEventListener("click", () => {
  const origin = endpointOrigin;
  resetEndpoint();
  (origin || byId("trace-heading")).focus();
});
byId("copy").addEventListener("click", async () => {
  if (!finding) return;
  try { await navigator.clipboard.writeText(finding); notice.textContent = "Finding copied."; }
  catch { notice.textContent = "Clipboard unavailable. Download the finding instead."; }
});
byId("download").addEventListener("click", () => {
  if (!finding) return;
  const href = URL.createObjectURL(new Blob([finding], {type:"text/plain;charset=utf-8"}));
  const link = document.createElement("a");
  link.href = href; link.download = "published-finding.txt"; link.click();
  setTimeout(() => URL.revokeObjectURL(href), 0);
});
"""
SCRIPT += workspace.SCRIPT + freshness.SCRIPT + 'load().catch(() => held("Current status unavailable."));\n'
_HASH = base64.b64encode(sha256(SCRIPT.encode()).digest()).decode()
CSP = ("default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; "
       f"style-src 'unsafe-inline'; script-src 'sha256-{_HASH}'; connect-src 'self'")
PAGE = ("""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Local native pilot</title>
<style>
:root{font:1rem/1.55 "Segoe UI",sans-serif;color:#182c39;background:#f6f8fa;color-scheme:light}
body{margin:0} main,header>div{width:min(52rem,100% - 2.25rem);margin:auto}
header{background:#18354a;color:#fff;padding:1.35rem 0;border-bottom:4px solid #45a890}
h1,h2,p{margin:.2rem 0 .7rem} h1{font-size:1.6rem} h2{font-size:1.23rem}
main{padding:1.4rem 0} section,form{background:white;padding:1.1rem;border:1px solid #b9cbd4;margin:1rem 0}
input,button{font:inherit;padding:.45rem .75rem;margin:.2rem .25rem .2rem 0}
button{cursor:pointer} .primary{color:#fff;background:#125d52;border:1px solid #125d52}
:focus-visible,[tabindex="-1"]:focus{outline:3px solid #11645b;outline-offset:3px}
dd,li{overflow-wrap:anywhere} dd{margin:0} dl{display:grid;grid-template-columns:minmax(8rem,1fr) 3fr;gap:.5rem}
dt{font-weight:650} label{display:block} [hidden]{display:none!important}
ol{padding-left:2.25rem} ol>li{padding:.28rem 0 .28rem .3rem;border-inline-start:3px solid #45a890}
summary{cursor:pointer} @media(max-width:32rem){dl{grid-template-columns:1fr}dd{margin-bottom:.4rem}}
""" + workspace.STYLE + """
</style>
<header><div><h1>Local native pilot</h1><p id="role"></p></div></header>
<main>
<p id="notice" role="status" aria-atomic="true"></p>
<form id="pair" autocomplete="off">
  <label for="code">Pairing code from the launcher</label>
  <input id="code" type="password" maxlength="12" required autocomplete="off">
  <button type="submit" class="primary">Pair browser</button>
</form>
""" + freshness.SUMMARY + workspace.INTAKE + """
<div id="workflow" hidden>
  <section><h2 id="stage" tabindex="-1">Last confirmed run stage</h2><dl id="facts"></dl>
    <p id="target"></p>
    <button id="action" type="button" class="primary" hidden disabled></button>
    <button id="refresh" type="button">Refresh status</button>
  </section>
  <section id="finding" hidden>
    <h2 id="trace-heading" tabindex="-1">Conditional trace</h2>
    <div id="trace-body">
    <p id="condition"></p>
    <div id="reader-controls" hidden>
      <button id="forward" type="button" aria-pressed="true">From caller</button>
      <button id="reverse" type="button" aria-pressed="false">From handler</button>
      <button id="copy" type="button">Copy finding</button>
      <button id="download" type="button">Download finding</button>
    </div>
    <ol id="path"></ol>
    <details id="evidence"><summary>Inspect conditional binding evidence</summary><ul id="citations"></ul></details>
    <div id="binding-endpoints" hidden>
      <button id="caller-endpoint" type="button">Open caller</button>
      <button id="handler-endpoint" type="button">Open handler</button>
    </div>
    </div>
    <div id="endpoint" hidden>
      <h2 id="endpoint-heading" tabindex="-1"></h2><p id="endpoint-route"></p>
      <button id="trace-back" type="button">Back to conditional trace</button>
    </div>
  </section>
""" + workspace.HISTORY + """
</div>
""" + freshness.IMPACT + """
</main>
<script>""" + SCRIPT + "</script></html>\n").encode()


def demo_pairing_page(role):
    marker = f'<form id="pair" data-demo-role="{escape(role, quote=True)}"'.encode()
    return PAGE.replace(b'<form id="pair"', marker, 1)
