"""Browser-first intake for one reviewed native workspace."""

from copy import deepcopy
import re
import secrets
from time import monotonic

from kge_v5.graph.publication import _atomic, _file, _locked, _read
from kge_v5.orchestration.direct_http_profile import EXACT_DIRECT_HTTP
from kge_v5.orchestration.lifecycle import _revalidate_checkout
from kge_v5.orchestration.native_pilot import NativePilotRun, _HISTORY_ACTIONS, _authorize_role, _check_disclosure
from kge_v5.orchestration.pilot_browser import PilotPairing, _SHA
from kge_v5.orchestration.pilot_status import _history, _objective
from kge_v5.sources.registry import RegistryError, _authorize, _digest, _load


def _configuration(commands, role):
    row = commands.host.config.get("browserNativeWorkspace")
    if (not isinstance(row, dict) or row.keys() != {"catalogId", "sourceApprovals", "mappingApproval", "roles"}
            or not isinstance(row["catalogId"], str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", row["catalogId"])
            or not isinstance(row["mappingApproval"], str)
            or not re.fullmatch(r"approval:[0-9a-f]{64}", row["mappingApproval"])):
        raise RegistryError("PILOT_SCOPE_REQUIRED")
    _authorize_role(commands, role, row["roles"], row["sourceApprovals"])
    profiles = [profile for profile in (commands.runtime.direct_native_http, commands.runtime.exact_native_http)
                if profile is not None]
    if len(profiles) != 1:
        raise RegistryError("PILOT_SCOPE_REQUIRED")
    return row, profiles[0]


class NativeWorkspaceRun(PilotPairing):
    """Resolve every isolated role to one authoritative, browser-created run."""

    intake_enabled = True
    action_fields = NativePilotRun.action_fields

    def __init__(self, commands, reload_principal, role, *, clock=monotonic, refresh_base=None):
        super().__init__(clock)
        self.reload_principal, self.role = reload_principal, role
        self.demo_pairing = commands.host.config.get("demoPairingRecovery") is True
        conf, self.profile = _configuration(commands, role)
        self.conf = deepcopy(conf)
        self.identity = (commands.enterprise, commands.workspace, commands.state)
        self.operator = self.conf["roles"]["operator"]
        self.refresh_base = refresh_base
        slot = ("native-browser-workspace/1",) if refresh_base is None else (
            "native-browser-refresh/1", refresh_base["publicationId"])
        self.session = "session:" + _digest((commands.enterprise, *slot))
        self.path = _file(commands.state / "native-browser-intake", self.session, "session")
        self.enrollment = _digest((self.conf, self.profile.digest))
        self.review_nonce = None
        self.review = None
        self.workflow = None
        self._commands(commands)

    def _commands(self, commands=None):
        commands = commands or self.reload_principal()
        conf, profile = _configuration(commands, self.role)
        if ((commands.enterprise, commands.workspace, commands.state) != self.identity
                or conf != self.conf
                or (profile.profile, profile.digest) != (self.profile.profile, self.profile.digest)):
            raise RegistryError("ACCESS_DENIED")
        if self.role == "reader":
            commands._allow("query_knowledge", commands.enterprise)
        _authorize(self.operator, commands.host.policy, "guide_ingestion", commands.enterprise)
        _authorize(self.operator, commands.host.policy, "use_guided_session", (commands.enterprise, self.session))
        return commands

    def _pair_check(self):
        self._commands()

    def page(self):
        from kge_v5.orchestration.native_pilot_page import PAGE, CSP, demo_pairing_page

        return (demo_pairing_page(self.role) if self.demo_pairing else PAGE), CSP

    def _mapping(self, commands):
        registry = _load(commands.workspace, commands.enterprise)
        approval = self.conf["mappingApproval"]
        matches = [row for row in registry.get("providerMappings", ())
                   if row["serviceKey"] == self.profile.service_key and row.get("protocol") is None
                   and row.get("namespace") is None]
        if (len(matches) != 1 or matches[0].get("approvalId") != approval
                or matches[0].get("repositoryId") != self.profile.provider[0]
                or approval.removeprefix("approval:") not in registry.get("approvals", {})):
            raise RegistryError("SCOPE_UNAVAILABLE")
        return registry["revision"], matches[0]

    def _authority(self, commands, *, verify_checkout=True):
        try:
            return self._approved_scope(commands, verify_checkout)
        except RegistryError as error:
            if error.code == "ACCESS_DENIED":
                raise
            raise RegistryError("SCOPE_UNAVAILABLE") from None

    def _approved_scope(self, commands, verify_checkout):
        revision, mapping = self._mapping(commands)
        approvals = {}
        policy = commands.host.policy
        for approval in self.conf["sourceApprovals"]:
            scope, binding = commands.onboarding.resume(approval, actor=self.operator, policy=policy)
            provider = scope.repository_id == self.profile.provider[0]
            self.profile.authorize(scope, self.operator, policy, provider=provider)
            _authorize(self.operator, policy, "stage_change", (commands.enterprise, scope.repository_id, scope.commit))
            if scope.registry_revision != revision or scope.repository_id in approvals:
                raise RegistryError("SCOPE_UNAVAILABLE")
            if verify_checkout:
                binding_digest = _revalidate_checkout(scope, binding, set(),
                                                     metadata_only=self.profile.profile == EXACT_DIRECT_HTTP)
                self.profile.check_checkout(scope, binding)
            else:
                binding_digest = _digest((str(binding.root.resolve()), binding.expected_origin))
            approvals[scope.repository_id] = [approval, binding_digest]
        if set(approvals) != {self.profile.caller[0], self.profile.provider[0]}:
            raise RegistryError("SCOPE_UNAVAILABLE")
        return revision, _digest((revision, mapping, approvals))

    def _intake(self, commands, objective):
        intake = {"operation": "CREATE_OR_EXTEND", "mode": "deterministic", "profile": self.profile.profile,
                  "sources": [{"repositoryId": repo, "commit": commit, "location": origin}
                              for repo, commit, _, origin in self.profile.sources],
                  "objective": objective,
                  "limits": {"maxFiles": self.profile.max_files, "timeout": self.profile.timeout},
                  "knowledgeRequirements": [{"repositoryId": self.profile.caller[0], "category": "call",
                                             "format": ".ts"}]}
        if _objective(intake, commands.runtime.protected_values) != objective or objective != self.profile.objective:
            raise RegistryError("OBJECTIVE_OUT_OF_SCOPE")
        return commands.guided._intake(intake, {})

    def _intent(self):
        saved = _read(self.path, missing=None)
        if saved is not None and (saved.get("enrollment") != self.enrollment or saved.get("session") != self.session):
            raise RegistryError("SCOPE_UNAVAILABLE")
        return saved

    def _created(self, commands, saved):
        if saved is None:
            return None
        try:
            current = commands.guided.read(self.session, actor=self.operator, policy=commands.host.policy)
        except RegistryError as error:
            if error.code == "NOT_FOUND":
                return None
            raise
        if (current.get("intakeCreation") != saved["review"] or _digest(current["intake"]) != saved["intake"]):
            raise RegistryError("INTAKE_REVIEW_REQUIRED")
        return current

    def _workflow_configuration(self, commands, session, role):
        commands = self._commands(commands)
        if session != self.session or role != self.role:
            raise RegistryError("ACCESS_DENIED")
        saved = self._intent()
        current = self._created(commands, saved)
        if (not current or self._authority(commands, verify_checkout=role != "reader")
                != (saved["registryRevision"], saved["authority"])):
            raise RegistryError("SCOPE_UNAVAILABLE")
        self._check_refresh_base(commands, proposal=current.get("proposalId"))
        result = {"sessionId": self.session, "sourceApprovals": self.conf["sourceApprovals"],
                  "roles": self.conf["roles"]}
        if self.refresh_base is not None:
            result["refreshBase"] = self.refresh_base
        return result

    def _check_refresh_base(self, commands, *, proposal=None):
        if self.refresh_base is None:
            return
        active = commands.store._pointer()
        if active != self.refresh_base and not (
                active and proposal and active["proposalId"] == proposal
                and active["previousPublicationId"] == self.refresh_base["publicationId"]):
            raise RegistryError("STALE_BASE")

    def _delegate(self, commands):
        if self.workflow is None:
            self.workflow = NativePilotRun(commands, self.reload_principal, self.session, self.role, clock=self.clock,
                                           configuration=self._workflow_configuration, record_history=True)
            self.workflow.deadline = self.deadline
        return self.workflow

    def _catalog(self):
        return {"id": self.conf["catalogId"], "label": "Approved frontend and backend pair",
                "pins": {repo: commit for repo, commit, _, _ in self.profile.sources},
                "mappedProvider": self.profile.provider[0], "sourceApproval": "Approved", "mappingApproval": "Approved",
                "objective": self.profile.objective}

    def _run_history(self, commands, current, journal):
        authorized, _, publication = _history(commands.store, current.get("proposalId"), commands.auth)
        if not authorized:
            return None
        first = {"action": "CREATED", "role": "operator", "outcome": "confirmed",
                 "confirmedAt": current.get("intakeCreatedAt")}
        visible = [first]
        for row in journal.get("history", ())[-16:]:
            if row["action"] == "PUBLISHED" and (publication is None or publication["revision"] != row.get("revision")):
                continue
            if row["action"] in {*_HISTORY_ACTIONS.values(), "JOB_FAILED"} and row["role"] in self.conf["roles"]:
                visible.append({key: row[key] for key in ("action", "role", "outcome", "confirmedAt", "revision")
                                if key in row})
        return {"runId": self.session, "entries": visible, "limited": True}

    def _run_view(self, commands, current):
        delegate = self._delegate(commands)
        view = delegate.status()
        journal = _read(delegate.path, missing=None) or {}
        history = self._run_history(commands, current, journal)
        if history is not None:
            view["history"] = history
        stage = view["stage"]
        next_role = ({"Conditional candidate awaiting native review": "native-reviewer",
                      "Staged for approval": "knowledge-reviewer",
                      "Candidate staged. Review and approval are pending.": "knowledge-reviewer",
                      "Candidate approved. Publication is pending.": "publisher",
                      "Published": "reader"}.get(stage, "operator"))
        view["runId"] = self.session
        if self.role != "reader":
            view["handoff"] = {"role": next_role, "target": next(
                (view[key] for key in ("requestId", "proposal", "publishedRevision", "plan") if view.get(key)),
                self.session)}
        if stage == "Intake saved":
            view["stage"] = "Run created"
        _check_disclosure(view, commands)
        return view

    def status(self):
        with self.lock:
            if self.clock() >= self.deadline:
                raise RegistryError("SESSION_REQUIRED")
            commands = self._commands()
            saved = self._intent()
            current = self._created(commands, saved)
            if current is not None:
                return self._run_view(commands, current)
            _, head, _ = _history(commands.store, None, commands.auth)
            view = {"role": self.role, "stage": "Start a run" if self.role == "operator" else "Awaiting run creation",
                    "action": None, "availability": "NO_ACTION", "activeRevision": head["revision"] if head else None,
                    "counts": {"requested": 0, "completedJobs": 0}}
            if saved is not None:
                return {**view, "stage": "Run creation unconfirmed", "intake": {"state": "UNKNOWN"}}
            if self.role != "operator":
                return {**view, "intake": {"state": "WAITING"}}
            try:
                self._authority(commands)
            except RegistryError:
                self.review = self.ticket = self.review_nonce = None
                return {**view, "intake": {"state": "UNAVAILABLE"}}
            catalog = self._catalog()
            _check_disclosure(catalog, commands)
            self.review = self.ticket = None
            self.review_nonce = secrets.token_urlsafe(24)
            return {**view, "intake": {"state": "READY", "catalog": [catalog], "nonce": self.review_nonce}}

    def review_intake(self, body, nonce):
        with self.lock:
            if self.clock() >= self.deadline:
                raise RegistryError("SESSION_REQUIRED")
            commands = self._commands()
            if self.role != "operator":
                raise RegistryError("ACCESS_DENIED")
            self._check_refresh_base(commands)
            if self._intent() is not None:
                raise RegistryError("ACTION_STALE")
            if body.keys() != {"catalogId", "objective"} or not 1 <= len(body["objective"]) <= 240:
                raise RegistryError("INVALID_REQUEST")
            if self.review_nonce is None or not secrets.compare_digest(self.review_nonce, nonce):
                raise RegistryError("ACTION_STALE")
            self.review = self.ticket = None
            if body["catalogId"] != self.conf["catalogId"]:
                raise RegistryError("SCOPE_UNAVAILABLE")
            revision, authority = self._authority(commands)
            intake = self._intake(commands, body["objective"])
            digest = _digest((self.enrollment, self.session, authority, intake))
            action = {"action": "create-run", "sessionId": self.session, "target": self.conf["catalogId"],
                      "checkpoint": authority, "digest": digest}
            self.review = {"intake": intake, "authority": authority, "registryRevision": revision}
            self.ticket = action, secrets.token_urlsafe(24)
            self.review_nonce = None
            catalog = self._catalog()
            reviewed = {**catalog, "catalogId": catalog["id"], "action": {"request": action, "nonce": self.ticket[1]}}
            _check_disclosure(reviewed, commands)
            return reviewed

    @staticmethod
    def valid_action(body):
        if body["action"] != "create-run":
            return NativePilotRun.valid_action(body)
        return (re.fullmatch(r"session:[0-9a-f]{64}", body["sessionId"])
                and re.fullmatch(r"[a-z][a-z0-9-]{0,63}", body["target"])
                and _SHA.fullmatch(body["checkpoint"]) and _SHA.fullmatch(body["digest"]))

    def advance(self, action, nonce):
        if action["action"] != "create-run":
            with self.lock:
                commands = self._commands()
                if not self._created(commands, self._intent()):
                    raise RegistryError("INTAKE_REVIEW_REQUIRED")
                delegate = self._delegate(commands)
            delegate.advance(action, nonce)
            return
        with self.lock:
            if self.clock() >= self.deadline:
                raise RegistryError("SESSION_REQUIRED")
            commands = self._commands()
            if self.role != "operator":
                raise RegistryError("ACCESS_DENIED")
            if (self.ticket is None or action != self.ticket[0]
                    or not secrets.compare_digest(nonce, self.ticket[1])):
                raise RegistryError("ACTION_STALE")
            with _locked(self.path.parent, self.path.stem + ".lock"):
                if self._intent() is not None:
                    raise RegistryError("ACTION_STALE")
                self._check_refresh_base(commands)
                revision, authority = self._authority(commands)
                if ((revision, authority) != (self.review["registryRevision"], self.review["authority"])
                        or self.clock() >= self.deadline):
                    raise RegistryError("INTAKE_REVIEW_REQUIRED")
                # A reserved identity is never retried if the ordinary save has no confirmed record.
                intake = self.review["intake"]
                _atomic(self.path, {"session": self.session, "enrollment": self.enrollment, "authority": authority,
                                    "registryRevision": revision, "intake": _digest(intake),
                                    "review": action["digest"]})
                self.ticket = self.review_nonce = None

                def validate_creation():
                    self._check_refresh_base(commands)
                    if self._authority(self._commands()) != (revision, authority) or self.clock() >= self.deadline:
                        raise RegistryError("INTAKE_REVIEW_REQUIRED")

                commands.guided.save(intake, creation=(self.session, action["digest"], validate_creation), **commands.auth)
