"""One shared-host decision over qualified mixed-repository extraction orders."""

from hashlib import sha256

from kge_v5.execution import ModelProviderError
from kge_v5.local_go.bundle import _id
from kge_v5.sources.registry import RegistryError

from .advice_protocol import parse
from .host_attachment import host_step
from .task_host import Action, MAX_REPLY_BYTES
from .task_ollama_wire import _object, _wrap


WIRE_PROFILE = "kge-mixed-repository-priority-llama32-raw/1"
OBJECTIVE = ("Choose the first proof pass for inspection. Consider the estimated source volume and the "
             "explicit manifest ownership witnesses. Both lanes will run in the selected order.")


def _projection(offers, binding):
    projected = [{"offer": item["offer"], "executionOrder": item["scopes"], "openingScope": item["supports"][0]}
                 for item in offers.values()]
    choices = [{"action": "select", "offer": item["offer"], "supports": item["supports"]} for item in offers.values()]
    return {"inventory": {"tracked": binding["trackedEntries"], **binding["initialCounts"]}, "offers": projected,
            "choices": choices + [{"action": "clarify", "reason": "priority_unclear"},
                                  {"action": "abstain", "reason": "insufficient_scope"}]}


class MixedTask:
    name = "mixed-repository/1"
    instruction = OBJECTIVE
    tools = {}
    terminal = {"select": Action("Select an offered extraction order with its exact support handles.",
                                 {"offer": "handle", "supports": "handles"}),
                "clarify": Action("Request a priority decision.", {"reason": ("priority_unclear",)}),
                "abstain": Action("Decline an offered plan.", {"reason": ("insufficient_scope",)})}

    def __init__(self, intake):
        if {scope["lane"] for scope in intake.scopes} != {"go", "java"}:
            raise RegistryError("MIXED_TWO_ELIGIBLE_LANES_REQUIRED")
        self.offers = {}
        support = {scope["id"]: f"scope-{index}" for index, scope in enumerate(intake.scopes, 1)}
        for first in ("go", "java"):
            scopes = sorted(intake.scopes, key=lambda scope: scope["lane"] != first)
            order = [scope["id"] for scope in scopes]
            projected = [{"handle": support[scope["id"]], "lane": scope["lane"], "capability": scope["capability"],
                          "sourceEntries": scope["sourceEntries"], "estimatedSourceBytes": scope["proofBytes"],
                          "manifestWitnesses": len(scope["manifests"]),
                          "declaredChildren": sum(len(row["declares"]) for row in scope["manifests"])} for scope in scopes]
            offer = f"{first}-first"
            binding = _id("plan-offer", intake.binding, offer, order, projected)
            self.offers[offer] = {"offer": offer, "offerId": binding, "order": order, "focusedScope": order[0],
                                  "scopes": projected, "supports": [item["handle"] for item in projected]}
        self.binding = {**intake.binding, "offersId": _id("offers", self.offers), "wireProfile": WIRE_PROFILE,
                        "projectionId": _id("projection", _projection(self.offers, intake.binding))}

    def finish(self, name, arguments, _session):
        if name != "select":
            return {"decision": arguments}
        offer = self.offers.get(arguments["offer"])
        if offer is None or arguments["supports"] != offer["supports"]:
            raise RegistryError("MIXED_OFFER_SUPPORT_MISMATCH")
        return {"offer": offer["offer"], "offerId": offer["offerId"], "orderedScopes": offer["order"],
                "focusedScope": offer["focusedScope"]}


class DecisionWire:
    def __init__(self, task):
        self.task = task

    def _choices(self):
        return _projection(self.task.offers, self.task.binding)["choices"]

    def envelope(self, request):
        if (request["task"] != self.task.name or request["binding"] != self.task.binding
                or request["turn"] != 1 or request["objective"] != OBJECTIVE or request["tools"]):
            raise ModelProviderError("MIXED_WIRE_SCOPE_DENIED")
        token = sha256(request["requestId"].encode("ascii")).hexdigest()[:24]
        return self.render(token)

    def render(self, token):
        schema = _object({"request": {"const": token}, "choice": {"oneOf": [
            _object({key: {"const": value} for key, value in item.items()}, item) for item in self._choices()]}},
            ("request", "choice"))
        packet = {"request": token, **_projection(self.task.offers, self.task.binding)}
        return _wrap(packet, schema, OBJECTIVE + " Return one exact structured choice and the request token.", token)

    def step(self, raw, request, token):
        if not 0 < len(raw) <= MAX_REPLY_BYTES:
            raise ModelProviderError("MIXED_REPLY_BUDGET")
        value = parse(raw, error="MIXED_REPLY_INVALID")
        if (value.keys() != {"request", "choice"} or value["request"] != token
                or not isinstance(value["choice"], dict) or value["choice"] not in self._choices()):
            raise ModelProviderError("MIXED_REPLY_BINDING")
        choice = value["choice"]
        return host_step(request, choice["action"], {key: item for key, item in choice.items() if key != "action"})
