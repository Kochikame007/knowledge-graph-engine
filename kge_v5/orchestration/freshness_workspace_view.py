"""Read-only presentation of reviewed pins and published impact."""

SUMMARY = r"""
<section id="freshness-view" hidden aria-labelledby="freshness-heading">
  <h2 id="freshness-heading">Source freshness</h2>
  <p id="freshness-state" role="status"></p>
  <dl id="freshness-pins"></dl>
</section>
"""

IMPACT = r"""
<section id="published-impact" hidden>
    <h3>Published change impact</h3>
    <p id="impact-state"></p>
    <ul id="impact-facts"></ul>
    <div id="impact-views"></div>
</section>
"""

SCRIPT = r"""
function drawFreshness(data) {
  const container = byId("freshness-view");
  const view = data.freshness;
  container.hidden = !view;
  byId("freshness-state").textContent = "";
  byId("freshness-pins").replaceChildren();
  byId("impact-state").textContent = "";
  byId("impact-facts").replaceChildren();
  byId("impact-views").replaceChildren();
  byId("published-impact").hidden = true;
  if (!view) return;
  const messages = {
    Stale: "Stale. The approved pins differ from the active publication. The baseline stays active until refresh is published.",
    Current: "Current. The active publication matches the two approved pins.",
    Unknown: "Freshness unknown. The approved or published scope is unavailable in this view."
  };
  byId("freshness-state").textContent = messages[view.state] || messages.Unknown;
  for (const [label, map] of [["Published pin", view.publishedPins], ["Approved pin", view.approvedPins]]) {
    if (map) for (const [repo, pin] of Object.entries(map)) pairRow(byId("freshness-pins"), label + " " + repo, pin);
  }
  pairRow(byId("freshness-pins"), "Baseline revision", view.baselineRevision);
  if (!view.afterIdentity && !view.historicalBaseline) return;
  const matches = (publication, identity) => publication?.available && identity &&
    /^pub:[a-f0-9]{64}$/.test(identity.publicationId) && /^rev:[a-f0-9]{64}$/.test(identity.revision) &&
    publication.publicationId === identity.publicationId && publication.revision === identity.revision &&
    publication.paths?.outgoing && publication.paths?.incoming && publication.citations?.length === 3;
  const showBefore = matches(view.baseline, view.beforeIdentity);
  const showAfter = matches(view.latest, view.afterIdentity) &&
    data.publishedPublicationId === view.afterIdentity.publicationId && data.publishedRevision === view.afterIdentity.revision;
  const impact = showBefore && showAfter ? view.impact || [] : [];
  byId("published-impact").hidden = false;
  byId("impact-state").textContent = impact.length ?
    "Two authorized publications were compared." : "A complete comparison is unavailable until both cited publications are visible.";
  for (const row of impact) {
    const item = document.createElement("li");
    item.textContent = row.outcome + " · " + row.fact + " · " + row.before + " → " + row.after;
    byId("impact-facts").append(item);
  }
  for (const [label, publication, visible] of [["Before · Baseline publication", view.baseline, showBefore],
                                               ["After · Refreshed publication", view.latest, showAfter]]) {
    if (!visible) continue;
    const details = document.createElement("details");
    const heading = document.createElement("summary");
    heading.textContent = label + " " + publication.revision;
    const pins = document.createElement("dl");
    pairRow(pins, "Publication", publication.publicationId);
    for (const [repo, pin] of Object.entries(publication.pins)) pairRow(pins, repo, pin);
    const relation = document.createElement("p");
    relation.textContent = publication.caller + " invokes " + publication.method + " " + publication.callerRoute +
      " · Resolves under condition to " + publication.method + " " + publication.providerRoute +
      " · Handled by " + publication.handler;
    const rule = document.createElement("p");
    rule.textContent = condition(publication);
    const citations = document.createElement("ul");
    evidence(citations, publication.citations);
    details.append(heading, pins, relation, rule, citations);
    byId("impact-views").append(details);
  }
}
"""
