"""Frontend intake and history fragments for the local native pilot."""

INTAKE = r"""
<section id="workspace-intake" hidden aria-labelledby="intake-heading">
  <h2 id="intake-heading" tabindex="-1">Start a run</h2>
  <p id="intake-active-revision" hidden></p>
  <p id="intake-prior" hidden></p>
  <form id="intake-form" autocomplete="off">
    <label for="source-pair">Approved source pair</label>
    <select id="source-pair" required></select>
    <dl id="selected-pins"></dl>
    <label for="objective">Objective</label>
    <p id="objective-hint"></p>
    <textarea id="objective" aria-describedby="objective-hint" required maxlength="240" rows="3"></textarea>
    <button id="review-intake" type="submit" class="primary">Review scope</button>
  </form>
  <div id="scope-review" hidden>
    <h3 id="scope-heading" tabindex="-1">Confirm the reviewed scope</h3>
    <dl id="reviewed-scope"></dl>
    <button id="create-run" type="button" class="primary">Create run</button>
    <button id="edit-scope" type="button">Edit scope</button>
  </div>
  <button id="refresh-intake" type="button" hidden>Refresh status</button>
</section>
"""

HISTORY = r"""
<section id="run-history" aria-labelledby="history-heading" hidden>
  <h2 id="history-heading">Run history</h2>
  <p id="history-limited" hidden>History is limited to the records available in this view.</p>
  <ol id="history-entries"></ol>
</section>
"""

STYLE = """
#intake-form{border:0;padding:0;margin:0}
#intake-form label{font-weight:650;margin-top:.9rem}
#source-pair,#objective{display:block;width:min(100%,34rem);box-sizing:border-box;font:inherit;padding:.5rem}
#intake-form dl,#reviewed-scope{margin-block:.6rem 1rem}
#run-history li{margin-block:.35rem}
"""

SCRIPT = r"""
const intakePanel = byId("workspace-intake"), intakeHeading = byId("intake-heading");
const intakeForm = byId("intake-form"), pairSelect = byId("source-pair"), objectiveInput = byId("objective");
const reviewPanel = byId("scope-review"), createRun = byId("create-run"), refreshIntake = byId("refresh-intake");
let intakeCatalog = null, reviewNonce = null, reviewedCreate = null, intakeBusy = false, createdRunPending = false;
const historyActions = {
  CREATED: "Run created", READY: "Scope ready", NATIVE_PREPARED: "Native candidate prepared",
  NATIVE_APPROVED: "Native selection approved", JOB_COMPLETED: "Repository job completed",
  PROPOSAL_REVIEWED: "Knowledge proposal reviewed", PROPOSAL_APPROVED: "Knowledge proposal approved",
  PUBLISHED: "Publication activated", JOB_FAILED: "Repository job failed"
};
const intakeMessages = {
  UNAVAILABLE: "The approved source scope is unavailable. Refresh after its authority is restored.",
  UNKNOWN: "Run creation is unconfirmed. Refresh to check for a persisted run.",
  WAITING: "Waiting for the operator to create the run. Refresh after handoff.",
  OBJECTIVE_OUT_OF_SCOPE: "The objective is outside the approved fixture scope. Edit it and review again.",
  ACTION_STALE: "The reviewed scope changed. Refresh before reviewing the current scope.",
  INTAKE_REVIEW_REQUIRED: "The reviewed scope changed. Refresh before reviewing the current scope.",
  ACCESS_DENIED: "This workspace is unavailable in your current scope."
};
function renderPins(list, pins) {
  for (const [repository, pin] of Object.entries(pins)) pairRow(list, repository, pin);
}
function renderIntakeRevisions(revision) {
  const visible = /^rev:[a-f0-9]{64}$/.test(revision);
  for (const [id, label] of [["intake-active-revision", "Workspace active revision"],
                            ["intake-prior", "Previously active publication revision"]]) {
    const element = byId(id);
    element.hidden = !visible;
    element.textContent = visible ? label + " " + revision : "";
  }
}
function workspaceIntake(data) {
  const entry = data.intake;
  if (!entry || data.runId) {
    renderIntakeRevisions();
    intakePanel.hidden = true;
    reviewedCreate = null;
    return false;
  }
  if (!Object.hasOwn(roles, data.role) ||
      !["READY", "UNAVAILABLE", "UNKNOWN", "WAITING"].includes(entry.state)) {
    throw new Error("Unreadable workspace status");
  }
  const selected = pairSelect.value;
  confirmed = null;
  ticket = null;
  const operator = data.role === "operator";
  const selecting = operator && entry.state === "READY";
  intakeCatalog = selecting ? entry.catalog : null;
  reviewNonce = selecting ? entry.nonce : null;
  reviewedCreate = null;
  form.hidden = true;
  byId("workflow").hidden = true;
  clearFinding();
  renderHistory(data);
  byId("role").textContent = "Acting as " + roles[data.role];
  intakePanel.hidden = false;
  intakeHeading.textContent = operator ? (entry.refresh ? "Review refresh scope" : "Start a run") : "Awaiting a run";
  createRun.textContent = entry.refresh ? "Start governed refresh" : "Create run";
  renderIntakeRevisions(entry.state === "UNAVAILABLE" ? null : data.activeRevision);
  intakeForm.hidden = !selecting;
  reviewPanel.hidden = true;
  refreshIntake.hidden = false;
  notice.textContent = selecting ? "" : intakeMessages[entry.state];

  pairSelect.replaceChildren();
  for (const row of intakeCatalog || []) {
    const option = document.createElement("option");
    option.value = row.id;
    option.textContent = row.label;
    pairSelect.append(option);
  }
  if (Array.from(pairSelect.options).some(option => option.value === selected)) pairSelect.value = selected;
  showSourcePins();
  byId("reviewed-scope").replaceChildren();
  intakeHeading.focus();
  return true;
}
function showSourcePins() {
  const list = byId("selected-pins");
  list.replaceChildren();
  const selected = intakeCatalog?.find(row => row.id === pairSelect.value);
  byId("objective-hint").textContent = selected ? "Approved objective: " + selected.objective : "";
  if (selected) renderPins(list, selected.pins);
}
function renderHistory(data) {
  const history = data.history;
  const list = byId("history-entries");
  list.replaceChildren();
  byId("run-history").hidden = !data.runId || history?.runId !== data.runId;
  if (byId("run-history").hidden) return;
  byId("history-limited").hidden = history.limited !== true;
  for (const row of history.entries) {
    if (!Object.hasOwn(historyActions, row.action) || !Object.hasOwn(roles, row.role) ||
        !["confirmed", "failed"].includes(row.outcome)) continue;
    const item = document.createElement("li");
    item.textContent = historyActions[row.action] + " · " + roles[row.role] +
      (row.outcome === "failed" ? " · Failed" : " · Confirmed");
    if (typeof row.confirmedAt === "string") item.append(" · " + row.confirmedAt);
    if (/^rev:[a-f0-9]{64}$/.test(row.revision)) item.append(" · " + row.revision);
    list.append(item);
  }
}
function renderRunIdentity(data, info) {
  if (!data.runId) return;
  pairRow(info, "Run", data.runId);
  if (Object.hasOwn(roles, data.handoff?.role)) {
    pairRow(info, "Next role", roles[data.handoff.role]);
    pairRow(info, "Handoff item", data.handoff.target);
  }
}
function holdIntake(message) {
  reviewedCreate = null;
  reviewPanel.hidden = true;
  intakeForm.hidden = true;
  refreshIntake.hidden = false;
  notice.textContent = message;
  intakeHeading.focus();
}
function discardScope(message) {
  drawFreshness({});
  intakeCatalog = reviewNonce = null;
  renderIntakeRevisions();
  pairSelect.replaceChildren();
  byId("reviewed-scope").replaceChildren();
  showSourcePins();
  holdIntake(message);
}
pairSelect.addEventListener("change", showSourcePins);
byId("edit-scope").addEventListener("click", async () => {
  reviewedCreate = null;
  reviewPanel.hidden = true;
  try {
    await load();
    if (!intakeForm.hidden && !intakePanel.hidden) objectiveInput.focus();
  } catch (error) {
    discardScope(intakeMessages[error.message] || "Current scope is unavailable. Refresh status.");
  }
});
intakeForm.addEventListener("submit", async event => {
  event.preventDefault();
  if (intakeBusy || !reviewNonce) return;
  const scope = {catalogId: pairSelect.value, objective: objectiveInput.value.trim()};
  const selection = intakeCatalog.find(row => row.id === scope.catalogId);
  if (!selection || !scope.objective) {
    notice.textContent = "Choose an approved pair and enter an objective.";
    objectiveInput.focus();
    return;
  }
  intakeBusy = true;
  const reviewButton = intakeForm.querySelector("button");
  reviewButton.disabled = true;
  refreshIntake.disabled = true;
  try {
    const reviewed = await request("review-scope", scope, reviewNonce);
    if (reviewed.catalogId !== scope.catalogId || reviewed.objective !== scope.objective ||
        reviewed.action?.request?.action !== "create-run" || !reviewed.action.nonce) {
      throw new Error("Unreadable scope");
    }
    if (Object.keys(reviewed.pins).length !== Object.keys(selection.pins).length ||
        Object.entries(selection.pins).some(([repo, pin]) => reviewed.pins[repo] !== pin)) {
      throw new Error("ACTION_STALE");
    }
    reviewedCreate = reviewed.action;
    const list = byId("reviewed-scope");
    list.replaceChildren();
    renderPins(list, reviewed.pins);
    pairRow(list, "Source approval", reviewed.sourceApproval);
    pairRow(list, "Mapping approval", reviewed.mappingApproval);
    pairRow(list, "Mapped provider", reviewed.mappedProvider);
    pairRow(list, "Reviewed objective", reviewed.objective);
    if (reviewed.refreshBase) {
      pairRow(list, "Active baseline revision", reviewed.refreshBase.revision);
      pairRow(list, "Active baseline publication", reviewed.refreshBase.publicationId);
      for (const [repo, pin] of Object.entries(reviewed.pins)) {
        if (pin !== reviewed.previousPins?.[repo]) pairRow(list, "Changed target pin " + repo, pin);
      }
    }
    intakeForm.hidden = true;
    reviewPanel.hidden = false;
    notice.textContent = "Review the exact pins and objective before creating the run.";
    byId("scope-heading").focus();
  } catch (error) {
    if (["ACTION_STALE", "SCOPE_UNAVAILABLE", "ACCESS_DENIED", "SESSION_REQUIRED"].includes(error.message)) {
      discardScope(intakeMessages[error.message] || (error.message === "SESSION_REQUIRED"
        ? pairingRecovery("Start a new local launcher and pair again.") : intakeMessages.UNAVAILABLE));
    } else {
      notice.textContent = intakeMessages[error.message] || "Scope review is unavailable. Try reviewing again.";
      objectiveInput.focus();
    }
  } finally {
    intakeBusy = false;
    reviewButton.disabled = false;
    refreshIntake.disabled = false;
  }
});
createRun.addEventListener("click", async () => {
  if (intakeBusy || !reviewedCreate) return;
  const current = reviewedCreate;
  intakeBusy = true;
  holdIntake("Creating the run. Waiting for its persisted identity.");
  refreshIntake.disabled = true;
  try {
    createdRunPending = true;
    const result = await request("create-run", current.request, current.nonce);
    if (result.created !== true) throw new Error("Unreadable creation result");
    await load();
    if (!intakePanel.hidden) holdIntake(intakeMessages.UNKNOWN);
  } catch (error) {
    if (["ACCESS_DENIED", "SCOPE_UNAVAILABLE", "SESSION_REQUIRED"].includes(error.message)) {
      discardScope(intakeMessages[error.message] || (error.message === "SESSION_REQUIRED"
        ? pairingRecovery("Start a new local launcher and pair again.") : intakeMessages.UNAVAILABLE));
    } else {
      holdIntake(intakeMessages[error.message] || intakeMessages.UNKNOWN);
    }
  } finally {
    intakeBusy = false;
    refreshIntake.disabled = false;
  }
});
refreshIntake.addEventListener("click", async () => {
  if (intakeBusy) return;
  intakeBusy = true;
  refreshIntake.disabled = true;
  try { await load(); }
  catch (error) {
    discardScope(error.message === "SESSION_REQUIRED" ? pairingRecovery("Start a new local launcher and pair again.") :
      intakeMessages[error.message] || "Current status unavailable. Refresh to check the saved run.");
  } finally {
    intakeBusy = false;
    refreshIntake.disabled = false;
  }
});
"""
