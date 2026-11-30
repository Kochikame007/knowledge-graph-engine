"""Local browser presentation for the direct native pilot."""

import base64
from hashlib import sha256


SCRIPT = r"""
const byId = id => document.getElementById(id);
const form = byId("pair"), notice = byId("notice"), action = byId("action");
const heading = byId("stage"), refresh = byId("refresh");
const base = location.pathname;
let ticket = null, confirmed = null, finding = "", direction = "outgoing";
const roles = {"operator":"Operator", "native-reviewer":"Native reviewer",
  "knowledge-reviewer":"Knowledge reviewer", "publisher":"Publisher", "reader":"Reader"};
const explanations = {
  READY: "Inspect the scope and confirm the displayed action.",
  NO_ACTION: "Refresh after the next role completes its step.",
  BUSY: "An action is in progress. Refresh to check the persisted outcome.",
  RECONCILE_REQUIRED: "This action has an unresolved outcome. Reconcile it in the CLI before continuing.",
  REVIEW_REQUIRED: "This plan or review is out of date. Prepare the current run for review."
};
const knownDenied = {
  ACTION_STALE: "This action is out of date.", SESSION_STALE: "The run advanced elsewhere.",
  PLAN_STALE: explanations.REVIEW_REQUIRED, STALE_BASE: explanations.REVIEW_REQUIRED,
  BUSY: explanations.BUSY, STORE_BUSY: explanations.BUSY,
  RECONCILE_REQUIRED: explanations.RECONCILE_REQUIRED, ACCESS_DENIED: "This run is unavailable in your current scope.",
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
  const path = direction === "incoming" ? [...nodes].reverse() : nodes;
  const labels = direction === "incoming" ? [...steps].reverse() : steps;
  const list = byId("path");
  list.replaceChildren();
  path.forEach((value, index) => {
    const item = document.createElement("li");
    item.textContent = index ? labels[index - 1] + " · " + value : value;
    list.append(item);
  });
  byId("condition").textContent = condition(candidate);
  evidence(byId("citations"), candidate.citations);
  const sourcePins = Object.keys(pins).length ? pins :
    Object.fromEntries(candidate.citations.map(row => [row.repositoryId, row.commit]));
  finding = published ? [
    "The published graph conditionally links " + candidate.caller + " to " + candidate.handler + ".",
    condition(candidate), ...nodes.map((node, index) => index ? steps[index - 1] + " · " + node : node),
    "Published revision " + candidate.revision,
    ...Object.entries(sourcePins).map(([repo, pin]) => repo + " " + pin),
    ...Array.from(byId("citations").children, node => node.textContent)
  ].join("\n") + "\n" : "";
}
function handoff(data) {
  if (data.stage === "Conditional candidate awaiting native review") return "Hand off to the native reviewer.";
  if (data.stage === "Native selection approved") return "Native selection approved. Knowledge review and publication are pending.";
  if (data.stage === "Staged for approval") return "Candidate staged. Hand off to the knowledge reviewer.";
  if (data.stage === "Candidate approved. Publication is pending.") return "Hand off to the publisher.";
  if (data.stage === "Published" && data.role !== "reader") return "The reader can now open the authorized publication.";
  return explanations[data.availability] || "";
}
function draw(data) {
  if (!Object.hasOwn(roles, data.role) || typeof data.stage !== "string" ||
      !Object.hasOwn(explanations, data.availability)) throw new Error("Unreadable status");
  confirmed = data;
  form.hidden = true;
  byId("workflow").hidden = false;
  byId("role").textContent = "Acting as " + roles[data.role];
  heading.textContent = data.stage;
  const info = byId("facts");
  info.replaceChildren();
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
  const published = data.result?.available === true;
  const candidate = published ? data.result : data.nativeCandidate;
  byId("finding").hidden = !candidate;
  byId("reader-controls").hidden = !published;
  if (candidate) renderCandidate(candidate, published, data.pins);
  else clearFinding();
  ticket = data.action;
  action.hidden = !ticket;
  action.disabled = !ticket;
  if (ticket) action.textContent = data.actionLabel;
  byId("target").textContent = ticket ? "Target " + ticket.request.target : "";
  notice.textContent = data.result && !published
    ? "Published revision " + data.publishedRevision + ". Authorized browser view unavailable."
    : handoff(data);
  heading.focus();
}
function clearFinding() {
  byId("finding").hidden = true;
  byId("reader-controls").hidden = true;
  byId("path").replaceChildren();
  byId("citations").replaceChildren();
  byId("condition").textContent = "";
  finding = "";
}
function held(message) {
  ticket = null;
  action.hidden = true;
  action.disabled = true;
  if (confirmed) {
    notice.textContent = message + " Last confirmed: " + confirmed.stage + ". Refresh status.";
    heading.focus();
  } else {
    notice.textContent = "Pair with the code shown in the launcher.";
  }
}
function statusError(error) {
  if (error.message === "ACCESS_DENIED" || error.message === "SESSION_REQUIRED" && confirmed) {
    clearFinding();
    byId("facts").replaceChildren();
    byId("target").textContent = "";
    confirmed = null;
    action.hidden = true;
    ticket = null;
    heading.textContent = "Run unavailable in your current scope";
    notice.textContent = knownDenied.ACCESS_DENIED;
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
  } catch { notice.textContent = "Pairing or status is unavailable. Check the launcher and try again."; }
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
    if (!confirmed?.result?.available) return;
    direction = orientation;
    renderCandidate(confirmed.result, true);
    byId("forward").setAttribute("aria-pressed", String(direction === "outgoing"));
    byId("reverse").setAttribute("aria-pressed", String(direction === "incoming"));
    byId("trace-heading").focus();
  });
}
byId("copy").addEventListener("click", async () => {
  try { await navigator.clipboard.writeText(finding); notice.textContent = "Finding copied."; }
  catch { notice.textContent = "Clipboard unavailable. Download the finding instead."; }
});
byId("download").addEventListener("click", () => {
  const href = URL.createObjectURL(new Blob([finding], {type:"text/plain;charset=utf-8"}));
  const link = document.createElement("a");
  link.href = href; link.download = "published-finding.txt"; link.click();
  setTimeout(() => URL.revokeObjectURL(href), 0);
});
load().catch(() => held("Current status unavailable."));
"""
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
</style>
<header><div><h1>Local native pilot</h1><p id="role"></p></div></header>
<main>
<p id="notice" role="status" aria-atomic="true"></p>
<form id="pair" autocomplete="off">
  <label for="code">Pairing code from the launcher</label>
  <input id="code" type="password" maxlength="12" required autocomplete="off">
  <button type="submit" class="primary">Pair browser</button>
</form>
<div id="workflow" hidden>
  <section><h2 id="stage" tabindex="-1">Last confirmed run stage</h2><dl id="facts"></dl>
    <p id="target"></p>
    <button id="action" type="button" class="primary" hidden disabled></button>
    <button id="refresh" type="button">Refresh status</button>
  </section>
  <section id="finding" hidden>
    <h2 id="trace-heading" tabindex="-1">Conditional trace</h2>
    <p id="condition"></p>
    <div id="reader-controls" hidden>
      <button id="forward" type="button" aria-pressed="true">From caller</button>
      <button id="reverse" type="button" aria-pressed="false">From handler</button>
      <button id="copy" type="button">Copy finding</button>
      <button id="download" type="button">Download finding</button>
    </div>
    <ol id="path"></ol>
    <details><summary>Inspect conditional binding evidence</summary><ul id="citations"></ul></details>
  </section>
</div>
</main>
<script>""" + SCRIPT + "</script></html>\n").encode()
