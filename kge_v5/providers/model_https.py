"""Generic HTTPS role adapter for a deployment-configured model gateway."""

import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from kge_v5.acquisition.adaptive import AdaptiveReply
from kge_v5.agents import RoleAdapter
from kge_v5.sources.registry import RegistryError


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


def transport(request, timeout, *, response_header="Link"):
    try:
        with build_opener(_NoRedirect()).open(request, timeout=timeout) as response:
            raw = response.read(1024 * 1024 + 1)
            if len(raw) > 1024 * 1024:
                raise RegistryError("BUDGET_EXCEEDED")
            return response.status, json.loads(raw), response.headers.get(response_header)
    except HTTPError as error:
        return error.code, None, None
    except (URLError, OSError, ValueError):
        raise RegistryError("HOST_TRANSPORT_FAILED") from None


def adapter(settings, send=transport):
    url = settings["url"]
    address = urlsplit(url)
    if (address.scheme != "https" or not address.hostname or address.username is not None
            or address.password is not None or address.fragment or address.query):
        raise RegistryError("INVALID_HOST_CONFIG")

    def invoke(payload):
        headers = {"Content-Type": "application/json"}
        if token_env := settings.get("tokenEnv"):
            if not (token := os.environ.get(token_env)):
                raise RegistryError("MODEL_ADAPTER_UNAVAILABLE")
            headers["Authorization"] = "Bearer " + token
        data = json.dumps(payload, ensure_ascii=True).encode("ascii")
        adaptive = payload.get("role") in {"adaptive-planner", "adaptive-verifier"}
        status, response, usage = send(Request(url, data=data, headers=headers), 30,
                                       response_header="X-KGE-Total-Tokens" if adaptive else "Link")
        if status != 200:
            raise RegistryError("MODEL_ADAPTER_FAILED")
        if adaptive and isinstance(usage, str) and re.fullmatch(r"[0-9]{1,12}", usage):
            return AdaptiveReply(response, int(usage))
        return response

    return RoleAdapter(settings["identity"], settings["destination"], invoke, settings["version"])
