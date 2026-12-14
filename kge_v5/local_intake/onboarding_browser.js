/* Move from exact input review to plan execution, using only the local server. */
"use strict";

const element = (id) => document.getElementById(id);
const setText = (id, value) => { element(id).textContent = value; };
const messages = {
  INVALID_GITHUB_URL: "Enter the main page URL of a public GitHub repository.",
  PUBLIC_CLONE_FAILED: "KGE could not fetch that public GitHub repository or commit. Check the URL and network connection.",
  REVISION_UNAVAILABLE: "KGE could not pin that commit. Check the full SHA and try again.",
  UNSUPPORTED_LOCAL_DOCUMENT_FORMAT: "Choose a Markdown document (.md or .markdown).",
  UNSUPPORTED_LOCAL_MARKDOWN_ENCODING: "Save the Markdown document as UTF-8 and try again.",
  LOCAL_DOCUMENT_BUDGET_EXCEEDED: "Choose a Markdown document of 64 KiB or less.",
  INVALID_LOCAL_OBJECTIVE: "The goal is invalid or too long. Edit the goal or context and review again.",
  BROWSER_CHECKOUT_BUDGET_EXCEEDED: "The pinned repository exceeds the browser checkout size limit.",
  BROWSER_REVIEW_LIMIT: "This session reached its review limit. Start a fresh browser session to continue.",
  INVALID_ONBOARDING_REVIEW: "That review could not be verified. Review the inputs again.",
  ONBOARDING_STALE: "The review inputs changed. Review them again before starting.",
  BROWSER_REVIEW_ALREADY_USED: "This review already started ingestion. Use Edit inputs to create a fresh review.",
  NEEDS_INPUT: "Select a goal first.",
  BROWSER_BUSY: "KGE is already working. Wait for the current request to finish.",
  BROWSER_DOCUMENT_BATCH_LIMIT: "Choose up to eight graph documents.",
  BROWSER_DUPLICATE_DOCUMENT_NAME: "Give each graph document a distinct filename.",
  BROWSER_REVIEW_DOCUMENTS_CHANGED: "The document list changed. Review the inputs again.",
  BROWSER_SOURCE_SCOPE_CHANGED: "The selected checkout changed. Relaunch KGE with the intended checkout.",
  EXISTING_GRAPH_NOT_CONFIGURED: "Launch KGE with an existing graph package and its revision first.",
  EXISTING_GRAPH_INVALID: "KGE could not verify the existing graph at its configured revision.",
};
const existingGraphReasons = {
  same_repository: "The selected graph describes the same repository.",
  context_note_required: "Add an onboarding note to check for a documented connection.",
  name_only: "Module name alone does not establish an association. Add an exact HTTP method and path.",
  module_reference_required: "The endpoint reference has no exact module name.",
  ambiguous_reference: "The note names multiple modules or endpoints.",
  ambiguous_graph_match: "More than one matching graph relationship has the same module and route.",
  no_exact_graph_match: "The selected graph has no exact owned endpoint for this reference.",
  no_eligible_references: "The note contains no module or HTTP endpoint references that this graph can check.",
  agent_unavailable: "The configured agent did not evaluate this offer.",
  agent_deferred: "The agent deferred this association.",
  agent_skipped: "The agent did not select this association.",
};
const batchReasons = {
  ambiguous_target: "More than one graph module is referenced.",
  target_not_found: "The named module is missing from the graph.",
  module_reference_required: "The passage needs an exact module reference.",
  insufficient_graph_evidence: "KGE could not verify the referenced route or module evidence.",
  reference_metadata_uncertain: "KGE could not verify the reference in this Markdown.",
  agent_uncertain: "The agent left this passage unresolved.",
  agent_unavailable: "The local agent is unavailable.",
  agent_offer_limit: "This passage exceeded the agent offer limit.",
  unsupported_markdown: "KGE could not parse the document as UTF-8 Markdown.",
  unsupported_graph_adapter: "Graph-document attachment is available for the Java graph adapter.",
  passage_limit: "Some passages exceeded the supported extent or document budget.",
  sensitive_passage: "KGE withheld this passage from the agent.",
};
const choices = {
  entered: "Use the goal I entered",
  note: "Use the goal from my notes",
  replacement: "Enter a different goal",
  default: "Continue with the default",
};
let review;
let graphFiles = [];

function status(message, error = false) {
  setText("status", message);
  element("status").toggleAttribute("data-error", error);
}

function step(name) {
  for (const item of document.querySelectorAll(".steps li")) item.removeAttribute("aria-current");
  element("step-" + name).setAttribute("aria-current", "step");
}

async function post(path, body) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const result = await response.json();
  if (!response.ok) {
    throw new Error(messages[result.error] || `KGE could not continue (${result.error}).`);
  }
  return result;
}

async function readDocument(file) {
  if (!file) return null;
  validateDocument(file);
  const bytes = new Uint8Array(await file.arrayBuffer());
  let binary = "";
  for (let offset = 0; offset < bytes.length; offset += 8192) {
    binary += String.fromCharCode(...bytes.subarray(offset, offset + 8192));
  }
  return { name: file.name, base64: btoa(binary) };
}

function showReview() {
  setText("review-repository", review.repository);
  setText("review-commit", review.commit);
  setText("review-document", review.document ? `${review.document} · Context only` : "None");
  setText("review-graph-documents", review.graphDocuments?.join(", ") || "None");
  setText("review-goal", review.goal.entered ? `Entered goal: ${review.goal.entered}`
    : review.goal.candidates.length ? "Proposed from the document"
    : "No explicit goal found. KGE will use its default.");
  const candidates = element("note-goals");
  candidates.replaceChildren();
  for (const candidate of review.goal.candidates) {
    const item = document.createElement("li");
    const citation = document.createElement("small");
    const { path, startLine, endLine } = candidate.citation;
    const lines = startLine === endLine ? startLine : `${startLine}–${endLine}`;
    citation.textContent = `${path}:${lines}`;
    item.append(candidate.value, citation);
    candidates.append(item);
  }
  candidates.hidden = !review.goal.candidates.length;
  showExistingGraph(review.existingGraphContext);
  const options = element("goal-choices");
  element("ingestion-form").reset();
  options.replaceChildren();
  element("replacement-field").hidden = true;
  element("replacement").required = false;
  element("goal-options").hidden = !review.nextQuestion;
  if (review.nextQuestion) {
    setText("goal-question", review.nextQuestion.prompt);
    for (const choice of review.nextQuestion.choices) {
      const label = document.createElement("label");
      const input = document.createElement("input");
      input.type = "radio";
      input.name = "use";
      input.value = choice;
      input.required = true;
      label.append(input, choices[choice]);
      options.append(label);
    }
  }
  element("start-ingestion").disabled = false;
  element("source").hidden = true;
  element("review").hidden = false;
  step("review");
  element("review-title").focus();
}

element("source-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = element("review-button");
  button.disabled = true;
  status(element("repository").disabled ? "Checking the pinned checkout and reviewing the inputs…" :
    "Fetching the Git snapshot and reviewing the inputs…");
  try {
    graphFiles = Array.from(element("graph-documents").files);
    if (graphFiles.length > 8) throw new Error(messages.BROWSER_DOCUMENT_BATCH_LIMIT);
    for (const file of graphFiles) validateDocument(file);
    review = await post("review", {
      repository: element("repository").value,
      document: await readDocument(element("document").files[0]),
      graphDocuments: graphFiles.map(file => file.name),
      commit: element("commit").value,
      goal: element("goal").value,
      useExistingGraph: element("existing-graph-input").checked,
    });
    showReview();
    status("Confirm the reviewed inputs to start ingestion.");
  } catch (error) {
    status(error.message, true);
  } finally {
    button.disabled = false;
  }
});

element("edit-inputs").addEventListener("click", () => {
  review = undefined;
  element("review").hidden = true;
  element("result").hidden = true;
  element("batch-result").hidden = true;
  element("source").hidden = false;
  step("source");
  status("");
  (element("repository").disabled ? element("review-button") : element("repository")).focus();
});

element("goal-choices").addEventListener("change", (event) => {
  const replacing = event.target.value === "replacement";
  element("replacement-field").hidden = !replacing;
  element("replacement").required = replacing;
  if (replacing) element("replacement").focus();
});

element("ingestion-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const start = element("start-ingestion");
  const edit = element("edit-inputs");
  const choice = new FormData(event.currentTarget).get("use");
  start.disabled = edit.disabled = true;
  status(graphFiles.length ? "Building the repository graph and selecting cited passages…" :
    "Planning and ingesting the pinned repository…");
  try {
    const result = await post("build", {
      job: review.job,
      reviewId: review.reviewId,
      use: choice === "replacement" ? null : choice,
      replacement: choice === "replacement" ? element("replacement").value : null,
      documents: await Promise.all(graphFiles.map(readDocument)),
    });
    if (result.status !== "completed") {
      const message = result.status === "ambiguous" ? "KGE could not choose one graph adapter."
        : "KGE could not build a graph for this snapshot.";
      status(`${message} (${result.reason})`, true);
      return;
    }
    const { representedEntries, trackedEntries } = result.coverage;
    const language = { java: "Java", go: "Go" }[result.adapter] || result.adapter;
    setText("result-details", `${language} · ${representedEntries.toLocaleString()} of ${trackedEntries.toLocaleString()} tracked paths represented`);
    element("open-graph").href = result.viewer;
    element("result").hidden = false;
    showExistingGraph(result.existingGraphContext);
    showBatch(result.batch);
    graphFiles = [];
    element("graph-documents").value = "";
    step("graph");
    status("");
    element("result-title").focus();
  } catch (error) {
    status(error.message, true);
    start.disabled = false;
  } finally {
    edit.disabled = false;
  }
});

function validateDocument(file) {
  if (!/\.(md|markdown)$/i.test(file.name)) throw new Error(messages.UNSUPPORTED_LOCAL_DOCUMENT_FORMAT);
  if (file.size > 65536) throw new Error(messages.LOCAL_DOCUMENT_BUDGET_EXCEEDED);
}

function append(parent, tag, text) {
  const item = document.createElement(tag);
  item.textContent = text;
  parent.append(item);
  return item;
}

function citationLabel(citation) {
  if (!citation.startLine) return citation.path;
  const end = citation.endLine === citation.startLine ? "" : `–${citation.endLine}`;
  return `${citation.path}:${citation.startLine}${end}`;
}

function showExistingGraph(context) {
  element("existing-graph-review").hidden = !context;
  if (!context) return;
  setText("existing-graph-source", `${context.existingGraph.repository} · ${context.existingGraph.revision}`);
  setText("existing-graph-status", context.planId ? "Context saved with the confirmed plan." :
    "Documented associations for onboarding review.");
  const linked = element("existing-graph-linked"), unresolved = element("existing-graph-unresolved");
  linked.replaceChildren();
  unresolved.replaceChildren();
  if (!context.linked.length) append(linked, "p", "No agent-linked associations.");
  if (!context.unresolved.length) append(unresolved, "li", "No unresolved references.");
  for (const item of context.linked) {
    const row = append(linked, "article", "");
    row.className = "review-item";
    append(row, "strong", `${context.incoming.repository} → ${item.graph.module} · ${item.graph.endpoint}`);
    append(row, "p", "Documented association");
    append(row, "pre", item.noteExcerpt);
    append(row, "small", `Onboarding note · ${citationLabel(item.noteCitation)}`);
    const citations = append(row, "ul", "");
    citations.className = "citations";
    for (const citation of item.graph.citations) append(citations, "li", `Existing graph · ${citationLabel(citation)}`);
  }
  for (const item of context.unresolved) {
    const label = item.noteCitation ? `${citationLabel(item.noteCitation)} · ` : "";
    append(unresolved, "li", label + (existingGraphReasons[item.reason] || item.reason));
  }
}

async function loadConfiguration() {
  try {
    const response = await fetch("configuration");
    if (!response.ok) return;
    const config = await response.json();
    element("existing-graph-choice").hidden = !config.existingGraph;
    if (config.checkout) {
      element("public-repository-input").hidden = true;
      element("repository").disabled = true;
      element("commit").value = config.checkout.commit;
      element("commit").readOnly = true;
      setText("commit-help", "Pinned by the launcher.");
      element("local-checkout").hidden = false;
      setText("local-checkout", `Local checkout · ${config.checkout.repository}`);
    }
  } catch {
    status("Could not load the launcher configuration.", true);
  }
}

loadConfiguration();

function showBatch(batch) {
  element("batch-result").hidden = !batch;
  if (!batch) return;
  setText("batch-summary", `${batch.attached} attached · ${batch.unresolved.length} unresolved · ${batch.duplicates} duplicates grouped · ${batch.skipped} skipped`);
  const warnings = element("batch-warnings");
  const queue = element("unresolved-list");
  warnings.replaceChildren();
  queue.replaceChildren();
  for (const item of batch.warnings) {
    append(warnings, "li", `${item.file}${item.line ? ":" + item.line : ""} · ${batchReasons[item.reason] || item.reason}`);
  }
  for (const item of batch.unresolved) {
    const row = append(queue, "article", "");
    row.className = "review-item";
    row.dataset.reviewItem = item.id;
    append(row, "h3", item.title);
    append(row, "p", batchReasons[item.reason] || `Agent decision unavailable (${item.reason}).`);
    for (const cite of item.locations) append(row, "small", `${cite.path}:${cite.startLine}–${cite.endLine}`);
    append(row, "pre", item.text);
    let target;
    if (item.targets.length) {
      const label = append(row, "label", "Attach to");
      target = append(label, "select", "");
      for (const option of item.targets) append(target, "option", option.label).value = option.id;
      const attach = append(row, "button", "Attach passage");
      attach.addEventListener("click", () => resolve(row, item, "attach", target.value));
    }
    const dismiss = append(row, "button", "Dismiss");
    dismiss.className = "secondary";
    dismiss.addEventListener("click", () => resolve(row, item, "dismiss", null));
  }
}

async function resolve(row, item, action, target) {
  const buttons = row.querySelectorAll("button");
  for (const button of buttons) button.disabled = true;
  try {
    const result = await post("resolve", {job: review.job, reviewId: review.reviewId, item: item.id, action, target});
    element("open-graph").href = result.viewer;
    showBatch(result.batch);
    element("batch-summary").tabIndex = -1;
    element("batch-summary").focus();
  } catch (error) {
    status(error.message, true);
    for (const button of buttons) button.disabled = false;
  }
}
