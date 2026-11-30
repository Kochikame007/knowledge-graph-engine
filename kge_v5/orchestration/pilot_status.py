"""Read-only projection of an authorized local guided session."""

from datetime import datetime, timezone
from html import escape
import re

from kge_v5.graph.ontology import ModelError
from kge_v5.orchestration.lifecycle import _large_assessment
from kge_v5.sources.evidence import redact
from kge_v5.sources.registry import RegistryError, _valid_id


_STAGES = {
    "NEEDS_INPUT": "Input needed", "INTAKE_READY": "Intake saved", "ASSESSING": "Assessing scope",
    "BLOCKED": "Blocked", "PLAN_REVIEW": "Ready for plan review", "RUNNING": "In progress",
    "FAILED": "Job failed", "WAITING_FOR_RESPONSE": "Waiting for a response",
    "AWAITING_APPROVAL": "Staged for approval", "CANCELLED": "Cancelled", "PUBLISHED": "Published",
}
_STALE = {
    "DIRTY_CHECKOUT": "The reviewed checkout has uncommitted changes.",
    "REGISTRY_STALE_BASE": "A source approval belongs to an earlier registry revision.",
    "REVISION_UNAVAILABLE": "The checkout no longer identifies the reviewed commit.",
    "SOURCE_IDENTITY_MISMATCH": "The checkout identity differs from the reviewed source.",
}
_FAILURE = {"EVIDENCE_CHANGED": "Source evidence changed.", "SOURCE_NOT_FOUND": "A checkout was unavailable.",
            "RETRY_LIMIT": "A repository job reached its retry limit.",
            "SOURCE_SCOPE_REQUIRED": "Source approval is required.",
            "OBJECTIVE_REVIEW_REQUIRED": "The proposed requirements need review."}
_PIN = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
_DIGEST = re.compile(r"[0-9a-f]{64}")
_REVISION = re.compile(r"rev:[0-9a-f]{64}")
_SESSION = re.compile(r"session:[0-9a-f]{64}")
_COUNTS = (("requested", "Requested"), ("completedJobs", "Completed"), ("deferredJobs", "Deferred"),
           ("failedJobs", "Failed"))


def _history(store, proposal_id, auth):
    try:
        history = iter(store.history(**auth))
        active = next(history, None)
        if not active or not proposal_id:
            return True, active, None
        if active["proposalId"] == proposal_id:
            return True, active, active
        return True, active, next((item for item in history if item["proposalId"] == proposal_id), None)
    except (RegistryError, OSError):
        return False, None, None


def _objective(intake, protected_values):
    objective = intake.get("objective")
    if (not isinstance(objective, str) or not 1 <= len(objective) <= 240
            or not all(character.isprintable() for character in objective)
            or redact(objective, protected_values) != objective):
        return None
    # A free-text objective can contain operator paths. Keep route words such as
    # /eligibility, and withhold URLs, drive paths and multi-segment paths.
    if re.search(r"://|\\|\b[A-Za-z]:/|/[^\s/]+/|(?:^|\s)\.{1,2}/", objective):
        return None
    if any(row.get("location") and row["location"].casefold() in objective.casefold()
           for row in intake["sources"]):
        return None
    return objective


def _check_plan(ready, active, check_plan):
    try:
        checked = check_plan()
    except (ModelError, RegistryError, OSError):
        return "Unavailable", None, False
    if checked["baseRevision"] != (active["revision"] if active else None):
        return "Unavailable", None, False
    reasons = {row["reason"] for row in checked["checks"] if row.get("reason")}
    if "ACCESS_DENIED" in reasons:
        return "Unavailable", None, False
    if checked == ready:
        return "Current", None, False
    if reasons & _STALE.keys() and not reasons - _STALE.keys() - {"SOURCE_SCOPE_REQUIRED"}:
        return "Stale", next(_STALE[code] for code in _STALE if code in reasons), False
    if reasons:
        return "Unavailable", None, False
    if checked["baseRevision"] != ready["baseRevision"]:
        return "Stale", "The active published revision changed after review.", True
    return "Stale", "The saved plan differs from the current preflight.", True


def export_status(session, guided, store, auth, policy_version, check_plan, protected_values):
    """Project a status snapshot without changing the session or publication store."""
    ready = session.get("readiness") or {}
    details = not ready or (ready.get("policyVersion") == policy_version and not _large_assessment(ready))
    history_available, active, publication = _history(store, session.get("proposalId"), auth)
    stage = "PUBLISHED" if publication else session["state"]
    saved = {**session, "state": stage}
    status = guided.status(saved, include_details=details)
    intake = session["intake"]
    pilot = (intake.get("mode") == "deterministic" and not intake.get("profile")
             and not intake.get("supervisedExchange"))
    plan = "Unavailable" if ready else "No reviewed plan"
    reason = None
    action = None
    if publication and details and pilot:
        plan = "Published plan"
    elif (details and history_available and pilot and ready.get("readyForGeneration")
          and stage in {"PLAN_REVIEW", "RUNNING", "FAILED", "BLOCKED", "AWAITING_APPROVAL"}):
        plan, reason, can_replan = _check_plan(ready, active, check_plan)
        if can_replan and stage in {"PLAN_REVIEW", "FAILED", "BLOCKED"}:
            action = f'guide preflight {session["id"]}'
        if plan == "Current" and stage in {"PLAN_REVIEW", "RUNNING"}:
            pending = next((job["repositoryId"] for job in ready["jobs"]
                            if job["repositoryId"] not in session.get("completed", {})
                            and job["repositoryId"] not in session.get("deferred", ())), None)
            if pending and session.get("attempts", {}).get(pending, 0) < 3:
                action = f'guide run {session["id"]} {ready["planDigest"]}'
        if plan == "Current" and stage == "AWAITING_APPROVAL":
            proposal_id = session["proposalId"]
            try:
                proposal = store.review(proposal_id, **auth)
                store._check_rejected(proposal_id)
            except RegistryError as error:
                if error.code == "PROPOSAL_REJECTED":
                    reason = "The staged proposal was rejected."
            else:
                if proposal.get("report") == {"guidedSessionId": session["id"], "planDigest": ready["planDigest"]}:
                    action = f"knowledge review {proposal_id}"
    if not reason and details:
        if plan == "Current" and stage == "FAILED":
            reason = _FAILURE.get((session.get("failure") or {}).get("reason"))
        elif ready and not ready.get("readyForGeneration"):
            reason = next((_FAILURE[row["reason"]] for row in status["readiness"]["checks"]
                           if row.get("reason") in _FAILURE), None)

    sources = ()
    if plan in {"Current", "Published plan"}:
        sources = [(job["repositoryId"], job["commit"]) for job in ready.get("jobs", ())
                   if _valid_id(job["repositoryId"], "repo") and _PIN.fullmatch(job["commit"])]
    digest = ready.get("planDigest") if plan in {"Current", "Stale", "Published plan"} else None
    workspace = "No active revision" if not active and history_available else "Unavailable"
    if active and _REVISION.fullmatch(active["revision"]):
        workspace = active["revision"]
    if publication and _REVISION.fullmatch(publication["revision"]):
        relation = "Active" if publication is active else "Historical"
        publication_status = f'{relation} · {publication["revision"]}'
    else:
        publication_status = "No publication" if history_available else "Unavailable"
    return _render(
        session.get("id", ""), _STAGES.get(stage, "Unavailable"), workspace, publication_status,
        status["progress"], plan, digest, sources, reason, action,
        _objective(intake, protected_values) if details and (not ready or plan != "Unavailable") else None,
    )


def _render(session_id, stage, active, publication, progress, plan, digest, sources, reason, action, objective):
    snapshot = datetime.now(timezone.utc).isoformat(timespec="seconds")
    counts = "".join(f"<div><dt>{label}</dt><dd>{progress[key]:d}</dd></div>" for key, label in _COUNTS)
    approved = ("<dl>" + "".join(f"<div><dt>{escape(repo)}</dt><dd><code>{escape(pin)}</code></dd></div>"
                                 for repo, pin in sources) + "</dl>" if sources else "<p>Reviewed scope unavailable.</p>")
    digest_html = f"<p><code>{digest}</code></p>" if digest and _DIGEST.fullmatch(digest) else ""
    reason_html = f"<p>{escape(reason)}</p>" if reason else ""
    action_html = f"<p><code>{escape(action)}</code></p>" if action else "<p>No next command confirmed.</p>"
    objective_html = f'<p class="objective">{escape(objective)}</p>' if objective else ""
    session_html = f"<p><code>{session_id}</code></p>" if _SESSION.fullmatch(session_id) else ""
    return f"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Local pilot run status</title>
<style>
:root {{ color-scheme:light; background:#eff4f7; color:#182b3a; font:1rem/1.5 "Segoe UI",sans-serif; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; }}
header {{ background:#142c43; color:#fff; border-block-end:5px solid #53aa95; }}
header div, main, footer {{ width:min(65rem,100% - 2rem); margin-inline:auto; }}
header div {{ padding:2rem 0 1.6rem; }}
h1 {{ margin:0; font-size:clamp(1.8rem,6vw,2.8rem); line-height:1.16; }}
h2 {{ margin:0 0 .5rem; font-size:1.1rem; }}
p {{ margin:.4rem 0 .65rem; }}
main {{ padding-block:1.25rem; }}
.objective {{ font-size:1.16rem; margin:0 0 1rem; }}
.summary, .detail {{ display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); }}
section {{ padding:1rem 1.2rem; background:#fff; border:1px solid #b9ccd5; min-width:0; }}
.summary section {{ border-block-start:3px solid #168278; }}
.summary h2, dt {{ color:#36566a; }}
.stage {{ font-size:1.4rem; font-weight:650; }}
.counts {{ display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); margin:0; padding:.75rem 1rem; }}
.counts dd {{ font-size:1.35rem; font-weight:650; }}
dl div {{ min-width:0; }}
dd {{ margin:0 0 .45rem; }}
code {{ font-family:Consolas,monospace; overflow-wrap:anywhere; }}
.detail {{ margin-block-start:1rem; }}
footer {{ padding:0 0 1.2rem; color:#36566a; }}
@media (max-width:38rem) {{ .summary,.detail {{ grid-template-columns:1fr; }} .counts {{ grid-template-columns:1fr 1fr; }} }}
</style>
<header><div><h1>Local pilot run status</h1>
<p>Snapshot <time datetime="{snapshot}">{snapshot}</time></p>{session_html}</div></header>
<main>
{objective_html}
<div class="summary">
<section><h2>Last confirmed run stage</h2><p class="stage">{escape(stage)}</p>
<p>Run publication</p><p><code>{escape(publication)}</code></p></section>
<section><h2>Workspace active revision</h2><p><code>{escape(active)}</code></p></section>
</div>
<dl class="counts" aria-label="Job counts">{counts}</dl>
<div class="detail">
<section><h2>Reviewed plan</h2><p>{escape(plan)}</p>{digest_html}{reason_html}</section>
<section><h2>Next CLI step</h2>{action_html}</section>
</div>
<section><h2>Reviewed sources</h2>{approved}</section>
</main>
<footer>Run a new CLI export to refresh this snapshot.</footer>
</html>
"""
