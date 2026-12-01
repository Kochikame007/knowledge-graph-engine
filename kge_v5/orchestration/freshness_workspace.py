"""One governed before/after refresh for the fabricated local demo."""

from copy import deepcopy
import secrets
from time import monotonic

from kge_v5.cli_host import LocalHost
from kge_v5.graph.conditional_http import LITERAL_GET_RULE
from kge_v5.graph.publication import _atomic, _locked, _read
from kge_v5.orchestration.native_pilot import _check_disclosure, _published_trace
from kge_v5.orchestration.native_workspace import NativeWorkspaceRun
from kge_v5.orchestration.pilot_browser import PilotPairing
from kge_v5.sources.registry import RegistryError, _digest


def _pins(publication):
    return {row["repositoryId"]: row["commit"] for row in publication.get("sources", ())}


def _identity(publication):
    return {key: publication[key] for key in ("publicationId", "revision")}


def _profile_pins(profile):
    return {repo: pin for repo, pin, _, _ in profile.sources}


def _trace(commands, publication):
    graph = commands.store._graph(publication["revision"])
    pins = _pins(publication)
    bindings = [row for row in graph["bindings"].values() if row.get("ruleVersion") == LITERAL_GET_RULE]
    if len(bindings) != 1 or len(pins) != 2:
        return {"available": False}
    result = _published_trace(commands, publication, graph, bindings[0], pins)
    return {**result, "pins": pins} if result["available"] else result


def _impact(before, after):
    if not before["available"] or not after["available"]:
        return []
    comparable = ("method", "callerRoute", "providerRoute", "condition", "handler")
    if any(before[field] != after[field] for field in comparable) or before["caller"] == after["caller"]:
        return []
    return [{"fact": "Caller symbol", "outcome": "Changed", "before": before["caller"], "after": after["caller"]},
            {"fact": "Handler symbol", "outcome": "Stable", "before": before["handler"], "after": after["handler"]}]


class FreshnessWorkspaceRun(PilotPairing):
    """Pair independently by role and reuse both ordinary guided workspace runs."""

    intake_enabled = True
    action_fields = NativeWorkspaceRun.action_fields

    @staticmethod
    def valid_action(body):
        return NativeWorkspaceRun.valid_action(
            {**body, "action": "create-run"} if body["action"] == "expose-refresh" else body)

    def __init__(self, commands, reload_principal, role, *, clock=monotonic):
        super().__init__(clock)
        self.reload = reload_principal
        self.role = role
        self.baseline = NativeWorkspaceRun(commands, reload_principal, role, clock=clock)
        self.baseline.deadline = self.deadline
        self.enrollment = deepcopy(commands.host.config.get("browserFreshnessDemo"))
        self.target = None
        self.exposure = commands.state / "native-browser-refresh-target.json"
        self._target_commands(commands)

    def _target_commands(self, commands=None):
        commands = commands or self.baseline._commands()
        enrollment = commands.host.config.get("browserFreshnessDemo")
        if (not isinstance(enrollment, dict) or enrollment.keys() != {"catalog", "profile"}
                or enrollment != self.enrollment or commands.host.config.get("models")
                or commands.runtime.direct_native_http is None or not isinstance(enrollment["catalog"], dict)):
            raise RegistryError("SCOPE_UNAVAILABLE")
        catalog = enrollment["catalog"]
        if (catalog.get("roles") != self.baseline.conf["roles"]
                or catalog.get("mappingApproval") != self.baseline.conf["mappingApproval"]
                or catalog.get("catalogId") == self.baseline.conf["catalogId"]):
            raise RegistryError("SCOPE_UNAVAILABLE")
        config = {**commands.host.config, "browserNativeWorkspace": catalog,
                  "syntheticDirectHttp": enrollment["profile"]}
        target = type(commands)(LocalHost(config, commands.workspace), refresh_sources=True)
        baseline_pins = _profile_pins(self.baseline.profile)
        target_pins = _profile_pins(target.runtime.direct_native_http)
        if baseline_pins.keys() != target_pins.keys() or any(
                pin == target_pins[repo] for repo, pin in baseline_pins.items()):
            raise RegistryError("SCOPE_UNAVAILABLE")
        return target

    def _pair_check(self):
        self.baseline._pair_check()

    def page(self):
        return self.baseline.page()

    def _baseline_publication(self, commands):
        current = self.baseline._created(commands, self.baseline._intent())
        if not current or not current.get("proposalId"):
            return None
        workflow = self.baseline._delegate(commands)
        saved = _read(workflow.path, missing=None) or {}
        proposal = current["proposalId"]
        if saved.get("activation") != proposal:
            return None
        for entry in commands.store.history(**commands.auth):
            if entry["proposalId"] == proposal and _pins(entry) == _profile_pins(self.baseline.profile):
                return entry
        return None

    def _target_run(self, commands, baseline):
        target_commands = self._target_commands(commands)
        if self.target is None:
            self.target = NativeWorkspaceRun(target_commands, self._target_commands, self.role,
                                             clock=self.clock, refresh_base=baseline)
            self.target.deadline = self.deadline
        if self.target.refresh_base != baseline:
            raise RegistryError("STALE_BASE")
        return self.target, target_commands

    def _refresh_status(self, commands, baseline, active, target, target_commands):
        target_pins = _profile_pins(target.profile)
        freshness = "Unknown"
        try:
            for repo in target_pins:
                commands._allow("read_freshness", (commands.enterprise, repo))
            target._authority(target_commands, verify_checkout=False)
        except RegistryError:
            view = {"state": freshness}
        else:
            freshness = "Current" if _pins(active) == target_pins else "Stale"
            view = {"state": freshness, "publishedPins": _pins(active), "approvedPins": target_pins,
                    "baselineRevision": baseline["revision"]}
        if self.role == "reader":
            old = _trace(commands, baseline)
            view.update(baseline=old, beforeIdentity=_identity(baseline))
            if active["previousPublicationId"] == baseline["publicationId"]:
                new = _trace(commands, active)
                view.update(latest=new, afterIdentity=_identity(active), impact=_impact(old, new))
        return view

    def _require_target(self, commands, target, target_commands):
        for repo in _profile_pins(target.profile):
            if not commands.host.policy(self.baseline.operator, "read_freshness", (commands.enterprise, repo)):
                raise RegistryError("SCOPE_UNAVAILABLE")
        return target._authority(target_commands, verify_checkout=False)

    def _exposure_record(self, baseline, target):
        return {"baseline": _identity(baseline), "profile": target.profile.digest, "session": target.session}

    def _exposure_offer(self, commands, baseline, target, target_commands):
        authority = self._require_target(commands, target, target_commands)
        return {"action": "expose-refresh", "sessionId": self.baseline.session, "target": target.conf["catalogId"],
                "digest": target.profile.digest, "checkpoint": _digest((baseline, authority))}

    def _before_exposure(self, commands, baseline, active, target, target_commands):
        view = self.baseline.status()
        if self.role not in {"operator", "reader"}:
            return view
        view["freshness"] = {"state": "Unknown"}
        if active != baseline:
            view["action"] = None
            return view
        baseline_pins = _pins(baseline)
        try:
            for repo in baseline_pins:
                commands._allow("read_freshness", (commands.enterprise, repo))
            self.baseline._authority(commands, verify_checkout=False)
        except RegistryError:
            return view
        view["freshness"] = {"state": "Current", "publishedPins": baseline_pins, "approvedPins": baseline_pins,
                             "baselineRevision": baseline["revision"]}
        if self.role == "operator":
            try:
                action = self._exposure_offer(commands, baseline, target, target_commands)
            except RegistryError:
                return view
            if self.ticket is None or self.ticket[0] != action:
                self.ticket = action, secrets.token_urlsafe(24)
            view.update(action={"request": action, "nonce": self.ticket[1]}, actionLabel="Show approved refresh target",
                        availability="READY")
        return view

    def status(self):
        with self.lock:
            commands = self.baseline._commands()
            try:
                baseline = self._baseline_publication(commands)
            except RegistryError as error:
                if error.code != "ACCESS_DENIED":
                    raise
                baseline = None
            if baseline is None:
                return self.baseline.status()
            active = commands.store._pointer()
            try:
                target, target_commands = self._target_run(commands, baseline)
                exposed = _read(self.exposure, missing=None)
                if exposed is None:
                    view = self._before_exposure(commands, baseline, active, target, target_commands)
                    if commands.store._pointer() != active:
                        raise RegistryError("ACTION_STALE")
                    _check_disclosure(view, commands)
                    return view
                if exposed != self._exposure_record(baseline, target):
                    raise RegistryError("STALE_BASE")
                created = target._created(target_commands, target._intent())
                if (active != baseline and (
                        not active or active["previousPublicationId"] != baseline["publicationId"]
                        or not created or active["proposalId"] != created.get("proposalId"))):
                    raise RegistryError("STALE_BASE")
                view = target.status() if created or self.role == "operator" else self.baseline.status()
                if self.role in {"operator", "reader"}:
                    view["freshness"] = self._refresh_status(commands, baseline, active, target, target_commands)
                if "intake" in view and self.role == "operator" and not created:
                    view["intake"]["refresh"] = True
                    if view["intake"]["state"] == "UNAVAILABLE":
                        view["freshness"] = {"state": "Unknown"}
                if self.role == "operator" and view["freshness"]["state"] == "Unknown":
                    view["action"] = None
                    if "intake" in view:
                        view["intake"] = {"state": "UNAVAILABLE", "refresh": True}
            except RegistryError as error:
                if error.code not in {"SCOPE_UNAVAILABLE", "ACCESS_DENIED", "STALE_BASE", "PILOT_SCOPE_REQUIRED"}:
                    raise
                view = self.baseline.status()
                view["freshness"] = {"state": "Unknown"}
                view["action"] = None
                if self.role == "reader":
                    view["freshness"]["baseline"] = _trace(commands, baseline)
                    view["freshness"]["beforeIdentity"] = _identity(baseline)
                    view["freshness"]["historicalBaseline"] = active != baseline
            if commands.store._pointer() != active:
                raise RegistryError("ACTION_STALE")
            _check_disclosure(view, commands)
            return view

    def review_intake(self, body, nonce):
        commands = self.baseline._commands()
        baseline = self._baseline_publication(commands) if self.role == "operator" else None
        if baseline is None:
            return self.baseline.review_intake(body, nonce)
        with self.lock:
            target, target_commands = self._target_run(commands, baseline)
            if _read(self.exposure, missing=None) != self._exposure_record(baseline, target):
                raise RegistryError("ACTION_STALE")
        self._require_target(commands, target, target_commands)
        reviewed = target.review_intake(body, nonce)
        return {**reviewed, "refreshBase": _identity(baseline), "previousPins": _pins(baseline)}

    def advance(self, action, nonce):
        if action["action"] == "expose-refresh":
            with self.lock:
                if self.role != "operator":
                    raise RegistryError("ACCESS_DENIED")
                if (self.clock() >= self.deadline or self.ticket is None or action != self.ticket[0]
                        or not secrets.compare_digest(nonce, self.ticket[1])):
                    raise RegistryError("ACTION_STALE")
                self.ticket = None
                commands = self.baseline._commands()
                baseline = self._baseline_publication(commands)
                if not baseline or commands.store._pointer() != baseline:
                    raise RegistryError("STALE_BASE")
                target, target_commands = self._target_run(commands, baseline)
                with _locked(self.exposure.parent, "native-browser-refresh-target.lock"):
                    if (_read(self.exposure, missing=None) is not None or commands.store._pointer() != baseline
                            or self._exposure_offer(commands, baseline, target, target_commands) != action):
                        raise RegistryError("ACTION_STALE")
                    _atomic(self.exposure, self._exposure_record(baseline, target))
            return
        if action["sessionId"] == self.baseline.session:
            return self.baseline.advance(action, nonce)
        commands = self.baseline._commands()
        # Non-operator roles may act only after their status has resolved the same published baseline.
        with self.lock:
            target = self.target
        if target is None or target.session != action["sessionId"]:
            raise RegistryError("ACTION_STALE")
        if _read(self.exposure, missing=None) != self._exposure_record(target.refresh_base, target):
            raise RegistryError("ACTION_STALE")
        try:
            self._require_target(commands, target, self._target_commands(commands))
        except RegistryError:
            if action["action"] == "create-run":
                with target.lock:
                    target.ticket = None
            raise
        return target.advance(action, nonce)
