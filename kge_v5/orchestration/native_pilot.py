"""Role-bound browser entry to the enrolled direct HTTP native lifecycle."""

from copy import deepcopy
import re
import secrets
from time import monotonic
from types import SimpleNamespace

from kge_v5.graph.conditional_http import components
from kge_v5.graph.ontology import ModelError
from kge_v5.graph.publication import _atomic, _file, _locked, _read, _timestamp
from kge_v5.graph.query import GraphQuery, TraversalBudget
from kge_v5.orchestration.lifecycle import pending_guided_jobs, preflight, unfinished_guided_attempt
from kge_v5.orchestration.pilot_browser import PilotPairing, _SHA
from kge_v5.orchestration.pilot_status import _COUNTS, _STAGES, _history, _objective
from kge_v5.sources.evidence import reject_sensitive_intake
from kge_v5.sources.registry import RegistryError, _authorize, _digest


ROLES = {
    "operator": {"preflight", "prepare-native", "advance"},
    "native-reviewer": {"approve-native"},
    "knowledge-reviewer": {"review", "approve"},
    "publisher": {"activate"},
    "reader": set(),
}
_ACTIONS = {
    "preflight": "Check readiness", "prepare-native": "Prepare native candidate",
    "approve-native": "Approve native selection", "advance": "Advance this repository job",
    "review": "Review staged proposal", "approve": "Approve knowledge proposal",
    "activate": "Activate approved proposal",
}
_DENIED_RESULT = {"available": False}
_HISTORY_ACTIONS = {"preflight": "READY", "prepare-native": "NATIVE_PREPARED",
                    "approve-native": "NATIVE_APPROVED", "advance": "JOB_COMPLETED",
                    "review": "PROPOSAL_REVIEWED", "approve": "PROPOSAL_APPROVED", "activate": "PUBLISHED"}


def _call(commands, group, action, identifier, **fields):
    return commands.run(SimpleNamespace(group=group, action=action, id=identifier, **fields))


def _configuration(commands, session, role):
    row = commands.host.config.get("browserNativePilot")
    if (not isinstance(row, dict) or row.keys() != {"sessionId", "sourceApprovals", "roles"}
            or row["sessionId"] != session or not re.fullmatch(r"session:[0-9a-f]{64}", session)):
        raise RegistryError("PILOT_SCOPE_REQUIRED")
    _authorize_role(commands, role, row["roles"], row["sourceApprovals"])
    return row


def _authorize_role(commands, role, roles, approvals):
    if (not isinstance(roles, dict) or roles.keys() != ROLES.keys()
            or not all(isinstance(actor, str) and actor in commands.host.principals for actor in roles.values())
            or len(set(roles.values())) != len(ROLES) or commands.host.service_actor in roles.values()
            or not isinstance(approvals, list) or len(approvals) != 2
            or not all(isinstance(key, str) and re.fullmatch(r"source:[0-9a-f]{64}", key) for key in approvals)
            or approvals[0] == approvals[1]):
        raise RegistryError("PILOT_SCOPE_REQUIRED")
    if roles.get(role) != commands.host.actor:
        raise RegistryError("ACCESS_DENIED")


def _citation(row, pins):
    fields = ("repositoryId", "path", "startLine", "endLine", "contentDigest")
    return {**{field: row[field] for field in fields}, "commit": pins[row["repositoryId"]]}


def _candidate(row, pins):
    return {"caller": row["caller"], "handler": row["handler"], "method": "GET",
            "callerRoute": row["callerRoute"], "providerRoute": row["providerRoute"],
            "condition": row["binding"]["conditions"],
            "citations": [_citation(record, pins) for record in row["citations"]]}


def _check_disclosure(view, commands):
    try:
        reject_sensitive_intake(view, commands.runtime.protected_values)
    except RegistryError:
        raise RegistryError("ACCESS_DENIED") from None


def _recorded_job_failure(current, saved):
    action = saved.get("pending") or {}
    attempt = saved.get("pendingAttempt")
    failure = current.get("failure") or {}
    if action.get("action") != "advance" or type(attempt) is not int or attempt < 1:
        return None
    repository = action["target"]
    recorded_attempt = failure.get("attempt")
    if (current["id"] != action["sessionId"] or current["state"] != "FAILED"
            or current.get("readiness", {}).get("planDigest") != action["digest"]
            or repository in current.get("completed", {}) or failure.get("repositoryId") != repository
            or failure.get("browserDispatch") != _digest(action)
            or type(recorded_attempt) is not int or recorded_attempt != attempt
            or current.get("attempts", {}).get(repository) != attempt):
        return None
    reason = failure.get("reason")
    return reason if reason and current.get("jobFailures", {}).get(repository) == reason else None


def _reader_result(commands, active, candidate, pins):
    graph = commands._published()
    if graph["revision"] != active["revision"]:
        return _DENIED_RESULT
    binding = graph["bindings"].get(candidate["binding"]["id"])
    if binding != candidate["binding"]:
        return _DENIED_RESULT
    result = _published_trace(commands, active, graph, binding, pins)
    return result if commands.store._pointer() == active else _DENIED_RESULT


def _published_trace(commands, publication, graph, binding, pins):
    if (graph["revision"] != publication["revision"]
            or {row["repositoryId"]: row["commit"] for row in publication.get("sources", ())} != pins):
        return _DENIED_RESULT
    allowed = lambda kind, key: commands.host.policy(
        commands.host.actor, "query_" + kind, (commands.enterprise, graph["revision"], key))
    proof = components(binding, graph["concepts"], graph["assertions"])
    if proof is None:
        return _DENIED_RESULT
    caller, provider = proof
    _, (source, reference, call) = caller
    _, (operation, handler, handled_by) = provider
    query = GraphQuery(graph, allowed=allowed)
    budget = TraversalBudget(depth=3, nodes=12, edges=16, work=48, paths=4)
    results = {}
    try:
        for direction, start, end in (("outgoing", source, handler), ("incoming", handler, source)):
            result = query.paths(start["id"], end["id"], direction=direction, include_conditional=True,
                                 edge_types=("INVOKES", "HANDLED_BY"), budget=budget)
            paths = [path for path in result["paths"]
                     if path["assertionIds"] == ([call["id"], handled_by["id"]] if direction == "outgoing"
                                                 else [handled_by["id"], call["id"]])
                     and any(row["bindingId"] == binding["id"] and row["evidenceIds"] == binding["evidenceIds"]
                             for row in path.get("resolutions", ()))]
            if len(paths) != 1 or result["truncated"]:
                return _DENIED_RESULT
            results[direction] = paths[0]
        for node in (reference, operation):
            query.get(node["id"])
    except ModelError as error:
        if error.code != "NOT_FOUND":
            raise
        return _DENIED_RESULT
    if not all(allowed("evidence", key) for key in binding["evidenceIds"]):
        return _DENIED_RESULT
    visible_candidate = {"caller": source["properties"]["symbol"], "handler": handler["properties"]["symbol"],
                         "callerRoute": reference["properties"]["path"],
                         "providerRoute": operation["properties"]["path"], "binding": binding,
                         "citations": [graph["evidence"][key] for key in binding["evidenceIds"]]}
    return {"available": True, "revision": graph["revision"], "publicationId": publication["publicationId"],
            **_candidate(visible_candidate, pins), "paths": results}


class NativePilotRun(PilotPairing):
    action_fields = {"action", "sessionId", "checkpoint", "target", "digest"}

    def __init__(self, commands, reload_principal, session, role, *, clock=monotonic, configuration=_configuration,
                 record_history=False):
        super().__init__(clock)
        self.reload_principal = reload_principal
        self.session = session
        self.role = role
        self.configuration = configuration
        self.record_history = record_history
        self.conf = deepcopy(configuration(commands, session, role))
        self.operator = self.conf["roles"]["operator"]
        self.identity = (commands.enterprise, commands.workspace, commands.state)
        self.path = _file(commands.state / "native-browser", session, "session")
        self._current(commands)

    @staticmethod
    def valid_action(body):
        return (body["action"] in _ACTIONS and re.fullmatch(r"session:[0-9a-f]{64}", body["sessionId"])
                and _SHA.fullmatch(body["checkpoint"]) and _SHA.fullmatch(body["digest"])
                and re.fullmatch(r"[A-Za-z0-9._:-]{1,180}", body["target"]))

    def page(self):
        from kge_v5.orchestration.native_pilot_page import PAGE, CSP

        return PAGE, CSP

    def _current(self, commands=None):
        commands = commands or self.reload_principal()
        if ((commands.enterprise, commands.workspace, commands.state) != self.identity
                or self.configuration(commands, self.session, self.role) != self.conf):
            raise RegistryError("ACCESS_DENIED")
        policy = commands.host.policy
        operator_auth = {"actor": self.operator, "policy": policy}
        _authorize(self.operator, policy, "guide_ingestion", commands.enterprise)
        current = commands.guided.read(self.session, **operator_auth)
        intake = current["intake"]
        profile = commands.runtime.paired_native_profile(intake.get("profile"))
        if (not profile or intake.get("operation") != "CREATE_OR_EXTEND"
                or intake.get("sourceMode", "EXPLICIT") != "EXPLICIT"):
            raise RegistryError("PILOT_SCOPE_REQUIRED")
        profile.check_intake(intake)
        ready = current.get("readiness", {})
        if ready.get("readyForGeneration") and (
                {job["approvalId"] for job in ready["jobs"]} != set(self.conf["sourceApprovals"])
                or len(ready["jobs"]) != 2 or ready["mode"] != "deterministic"
                or any(job.get("guidedHttpProfile") != profile.digest for job in ready["jobs"])):
            raise RegistryError("PILOT_SCOPE_REQUIRED")
        scope = _digest((self.conf, profile.digest, commands.enterprise))
        saved = _read(self.path, missing=None)
        if saved is None:
            saved = {"scope": scope}
        if saved["scope"] != scope:
            raise RegistryError("PILOT_SCOPE_REQUIRED")
        if self.role == "reader":
            commands._allow("query_knowledge", commands.enterprise)
        if self.role == "native-reviewer" and saved.get("request"):
            commands._allow("review_native_http_selection", (commands.enterprise, self.session, saved["plan"]))
        if self.role in {"knowledge-reviewer", "publisher"} and current.get("proposalId"):
            operation = "review_change" if self.role == "knowledge-reviewer" else "publish_change"
            commands._allow(operation, (commands.enterprise, current["proposalId"]))
        return commands, current, profile, saved

    def _pair_check(self):
        self._current()

    def _native(self, commands, current, profile, saved):
        if not saved.get("request"):
            return None, None
        ledger = commands.store.verification_ledger
        if self.role == "native-reviewer":
            request = _call(commands, "guide", "review-native", saved["request"])
        else:
            request = ledger._get("native-call-request", saved["request"])
        ready = current["readiness"]
        if (request["operator"] != self.operator or request["sessionId"] != self.session
                or request["proofKind"] != profile.profile or request["profileDigest"] != profile.digest
                or request["planDigest"] != saved["plan"] or request["readyDigest"] != _digest(ready)
                or ready["planDigest"] != saved["plan"] or len(request["candidates"]) != 1):
            raise RegistryError("PLAN_STALE")
        choice, = request["candidates"]
        if saved.get("nativeApproval"):
            approval = ledger._get("native-call-approval", saved["nativeApproval"])
            reviewer = self.conf["roles"]["native-reviewer"]
            if (approval["reviewedBy"] != reviewer or approval["requestId"] != saved["request"]
                    or approval["candidateId"] != choice["id"]):
                raise RegistryError("APPROVAL_MISMATCH")
            if self.role != "reader":
                _authorize(reviewer, commands.host.policy, "approve_native_http_selection",
                           (commands.enterprise, self.session, saved["plan"]))
        return request, choice

    @staticmethod
    def _knowledge_approval(commands, proposal):
        return _read(_file(commands.store.directory / "approvals", proposal["id"], "kcp"), missing=None)

    def _inspect(self, commands, current, profile, saved, active, *, offer=True):
        ready = current.get("readiness", {})
        identifier = current.get("proposalId")
        active_revision = active["revision"] if active else None
        pending = saved.get("pending") or {}
        confirmed = (active and identifier and active["proposalId"] == identifier
                     and active["publishedBy"] == self.conf["roles"]["publisher"]
                     and (saved.get("activation") == identifier
                          or pending.get("action") == "activate" and pending["target"] == identifier))
        _, visible_head, _ = _history(commands.store, None, commands.auth)
        progress = commands.guided.status(current)["progress"]
        view = {"role": self.role, "stage": _STAGES[current["state"]],
                "counts": {key: progress[key] for key, _ in _COUNTS}, "action": None,
                "activeRevision": visible_head["revision"] if visible_head else None}
        if saved.get("plan") and ready.get("planDigest") != saved["plan"]:
            return {**view, "availability": "REVIEW_REQUIRED"}, None
        request, choice = self._native(commands, current, profile, saved)
        pins = dict((repo, commit) for repo, commit, _, _ in profile.sources)
        checkpoint = _digest((current, saved, active))
        action = None
        if self.role == "reader":
            if confirmed and choice and saved.get("knowledgeReview") and saved.get("nativeApproval"):
                result = _reader_result(commands, active, choice, pins)
                view.update(stage="Published", publishedRevision=active_revision,
                            publishedPublicationId=active["publicationId"], result=result)
            else:
                view["stage"] = "Awaiting publication"
            return {**view, "availability": "NO_ACTION"}, None
        if confirmed:
            return {**view, "stage": "Published", "availability": "NO_ACTION"}, None
        if self.conf.get("refreshBase") and self.conf["refreshBase"] != active:
            return {**view, "availability": "REVIEW_REQUIRED"}, None
        if current["state"] == "FAILED":
            return {**view, "availability": "FAILED"}, None
        if ready.get("readyForGeneration") and ready["baseRevision"] != active_revision:
            return {**view, "availability": "REVIEW_REQUIRED"}, None
        objective = _objective(current["intake"], commands.runtime.protected_values)
        if objective is None:
            return {**view, "availability": "REVIEW_REQUIRED"}, None
        if self.role == "operator":
            view.update(objective=objective, pins=pins, plan=saved.get("plan"))
        if not saved.get("plan") and not saved.get("preflightBlocked") and self.role == "operator" and current["state"] in {
                "INTAKE_READY", "ASSESSING", "BLOCKED", "PLAN_REVIEW"} and not current.get("attempts"):
            action = "preflight", self.session, _digest(self.conf["sourceApprovals"])
        elif saved.get("plan") and not request and self.role == "operator" and current["state"] == "PLAN_REVIEW":
            action = "prepare-native", self.session, saved["plan"]
        elif request and not saved.get("nativeApproval"):
            view["stage"] = "Conditional candidate awaiting native review"
            if self.role == "native-reviewer":
                view.update(nativeCandidate=_candidate(choice, pins), reviewDigest=request["digest"],
                            mappingTarget=profile.provider[0],
                            requestId=request["id"], pins=pins)
                if commands.host.policy(commands.host.actor, "approve_native_http_selection",
                                        (commands.enterprise, self.session, saved["plan"])):
                    action = "approve-native", choice["id"], request["digest"]
        elif saved.get("nativeApproval") and current["state"] in {"PLAN_REVIEW", "RUNNING"}:
            view["stage"] = "Native selection approved" if not progress["completedJobs"] else view["stage"]
            job = next(iter(pending_guided_jobs(current).values()), None)
            if job and unfinished_guided_attempt(current, job["repositoryId"]):
                return {**view, "availability": "RECONCILE_REQUIRED"}, None
            if job and self.role == "operator":
                action = "advance", job["repositoryId"], saved["plan"]
        elif identifier and saved.get("nativeApproval") and self.role in {"knowledge-reviewer", "publisher"}:
            proposal = commands.store._proposal(identifier)
            commands.store._check_rejected(identifier)
            if (proposal["baseRevision"] != active_revision or proposal["proposedBy"] != self.operator
                    or proposal["report"]["guidedSessionId"] != self.session
                    or proposal["report"]["planDigest"] != saved["plan"]):
                return {**view, "availability": "REVIEW_REQUIRED"}, None
            approval = self._knowledge_approval(commands, proposal)
            if approval:
                self._check_approval(commands, proposal, saved, approval)
            view.update(proposal=identifier, reviewDigest=proposal["digest"], reviewedBase=proposal["baseRevision"],
                        stage="Candidate approved. Publication is pending." if approval
                        else "Candidate staged. Review and approval are pending.")
            if self.role == "knowledge-reviewer":
                _call(commands, "knowledge", "review", identifier)
                view.update(pins=pins, nativeCandidate=_candidate(choice, pins))
                if not approval:
                    operation = "approve" if saved.get("knowledgeReview") else "review"
                    if operation != "approve" or commands.host.policy(
                            commands.host.actor, "approve_change", (commands.enterprise, identifier)):
                        action = operation, identifier, proposal["digest"]
            elif approval and (saved.get("knowledgeApproval") == identifier
                               or pending.get("action") == "approve" and pending["target"] == identifier):
                action = "activate", identifier, proposal["digest"]
        if not offer or not action:
            return {**view, "availability": "NO_ACTION"}, None
        operation, target, digest = action
        request = {"action": operation, "sessionId": self.session, "target": target,
                   "digest": digest, "checkpoint": checkpoint}
        return {**view, "availability": "READY", "actionLabel": _ACTIONS[operation]}, request

    def _check_approval(self, commands, proposal, saved, approval):
        reviewer = self.conf["roles"]["knowledge-reviewer"]
        if (saved.get("knowledgeReview") != proposal["id"] or approval["actor"] != reviewer
                or approval["proposalId"] != proposal["id"] or approval["candidateDigest"] != proposal["digest"]
                or approval["baseRevision"] != proposal["baseRevision"]):
            raise RegistryError("APPROVAL_MISMATCH")
        _authorize(reviewer, commands.host.policy, "approve_change", (commands.enterprise, proposal["id"]))

    def _confirmed_pending(self, commands, current, saved):
        if not (action := saved.get("pending")):
            return True
        # Only an independently visible lifecycle outcome can clear ambiguity.
        if action["action"] == "advance":
            return action["target"] in current.get("completed", {}) or bool(_recorded_job_failure(current, saved))
        if action["action"] == "activate":
            active = commands.store._pointer()
            return (active is not None and active["proposalId"] == action["target"]
                    and active["publishedBy"] == self.conf["roles"]["publisher"])
        if action["action"] == "approve":
            proposal = commands.store._proposal(action["target"])
            approval = self._knowledge_approval(commands, proposal)
            if approval is not None:
                self._check_approval(commands, proposal, saved, approval)
                return True
        return False

    def status(self):
        with self.lock:
            if self.clock() >= self.deadline:
                raise RegistryError("SESSION_REQUIRED")
            commands, current, profile, saved = self._current()
            confirmed = self._confirmed_pending(commands, current, saved)
            active = commands.store._pointer()
            view, action = self._inspect(commands, current, profile, saved, active, offer=confirmed and not self.busy)
            if not confirmed:
                view["availability"] = "RECONCILE_REQUIRED"
                if current["state"] == "FAILED" and saved["pending"]["action"] == "advance":
                    view["stage"] = "Job outcome unconfirmed"
            if self.busy:
                view["availability"] = "BUSY"
            _check_disclosure(view, commands)
            if action is None:
                self.ticket = None
                return view
            if self.ticket is None or self.ticket[0] != action:
                self.ticket = action, secrets.token_urlsafe(24)
            return {**view, "action": {"request": action, "nonce": self.ticket[1]}}

    def advance(self, action, nonce):
        with self.lock:
            if self.clock() >= self.deadline:
                raise RegistryError("SESSION_REQUIRED")
            if self.busy:
                raise RegistryError("BUSY")
            if (action["action"] not in ROLES[self.role] or self.ticket is None or self.ticket[0] != action
                    or not secrets.compare_digest(nonce, self.ticket[1])):
                raise RegistryError("ACTION_STALE")
            self.ticket = None
            self.busy = True
        try:
            with _locked(self.path.parent, self.path.stem + ".lock"):
                commands, current, profile, saved = self._current()
                if not self._confirmed_pending(commands, current, saved):
                    raise RegistryError("RECONCILE_REQUIRED")
                active = commands.store._pointer()
                view, expected = self._inspect(commands, current, profile, saved, active)
                _check_disclosure(view, commands)
                if expected != action or self.clock() >= self.deadline:
                    raise RegistryError("ACTION_STALE")
                settled = {key: value for key, value in saved.items() if key not in {"pending", "pendingAttempt"}}
                pending = {**settled, "pending": action}
                if action["action"] == "advance":
                    pending["pendingAttempt"] = current.get("attempts", {}).get(action["target"], 0) + 1
                _atomic(self.path, pending)
                try:
                    updated = self._execute(commands, current, settled, action, active)
                except (ModelError, RegistryError) as error:
                    if action["action"] == "advance":
                        persisted = commands.guided.read(self.session, **commands.auth)
                        if _recorded_job_failure(persisted, pending) == error.code:
                            if self.record_history:
                                _atomic(self.path, self._history_entry(pending, "JOB_FAILED", "failed"))
                            raise RegistryError("JOB_FAILED") from None
                    raise
                recorded = {**settled, **updated}
                if self.record_history and self._is_confirmed(commands, current, action, updated):
                    revision = updated.get("activationRevision")
                    recorded = self._history_entry(recorded, _HISTORY_ACTIONS[action["action"]], "confirmed", revision)
                _atomic(self.path, recorded)
        finally:
            with self.lock:
                self.busy = False

    def _history_entry(self, saved, action, outcome, revision=None):
        entry = {"action": action, "outcome": outcome, "role": self.role, "confirmedAt": _timestamp()}
        if revision:
            entry["revision"] = revision
        return {**saved, "history": [*saved.get("history", ())[-15:], entry]}

    def _is_confirmed(self, commands, before, action, updated):
        if action["action"] == "preflight":
            return "plan" in updated
        if action["action"] == "advance":
            current = commands.guided.read(self.session, **commands.auth)
            return action["target"] in current.get("completed", {}) and action["target"] not in before.get("completed", {})
        return True

    def _execute(self, commands, current, saved, action, active):
        operation, target, digest = (action[key] for key in ("action", "target", "digest"))
        if operation == "preflight":
            version = commands._guided_policy_version(self.operator)
            ready = preflight(current, self.conf["sourceApprovals"], commands.runtime,
                              policy_version=version, **commands.auth)
            if self.conf.get("refreshBase") and commands.store._pointer() != self.conf["refreshBase"]:
                raise RegistryError("STALE_BASE")
            commands.guided.save_readiness(current, ready, **commands.auth)
            return {"plan": ready["planDigest"]} if ready["readyForGeneration"] else {"preflightBlocked": True}
        if operation == "prepare-native":
            result = commands.guided.prepare_native(
                current, digest, commands.runtime, policy_version=commands._guided_policy_version(self.operator),
                **commands.auth)
            return {"request": result["id"]}
        if operation == "approve-native":
            ready = current["readiness"]
            with _locked(commands.guided.directory, commands.guided._path(self.session).stem + ".run.lock"):
                if commands.guided.read(self.session, actor=self.operator, policy=commands.host.policy) != current:
                    raise RegistryError("SESSION_STALE")
                if (commands._checked_guided_plan(current, self.operator) != ready
                        or self.clock() >= self.deadline):
                    raise RegistryError("PLAN_STALE")
                result = _call(commands, "guide", "approve-native", saved["request"], digest=digest, candidate=target)
            return {"nativeApproval": result["approvalId"]}
        if operation == "advance":
            commands.guided.run(current, digest, commands.runtime, **commands.auth,
                                policy_version=commands._guided_policy_version(self.operator), repository=target,
                                native_approval=saved["nativeApproval"], expected_checkpoint=_digest(current),
                                dispatch_deadline=self.deadline, browser_dispatch=_digest(action),
                                browser_base=self.conf.get("refreshBase"))
        elif operation == "review":
            _call(commands, "knowledge", "review", target)
            commands._check_guided_proposal(target)
            return {"knowledgeReview": target}
        elif operation == "approve":
            _call(commands, "knowledge", "approve", target, digest=digest, expected_head=active)
            return {"knowledgeApproval": target}
        elif operation == "activate":
            result = _call(commands, "knowledge", "publish", target, expected_head=active)
            return {"activation": target, **({"activationRevision": result["revision"]} if self.record_history else {})}
        return {}
