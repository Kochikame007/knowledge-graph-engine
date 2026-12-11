from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic
import unittest
from unittest.mock import Mock, patch

from kge_v5.graph.compiler import canonical_json
from kge_v5.local_go.graph_tool_session import MODEL, NativeChat, Replay, _PROBE_TOOL, _wire, run
from kge_v5.local_go.graph_tools import GraphTools, PAGE, TOOLS
from kge_v5.local_go.reader_explanation import _provider
from kge_v5.local_go.topology_reader import DeclaredTopology, HOSTING, REQUEST
from kge_v5.sources.registry import RegistryError
from test_local_topology_reader import fixture


SESSION = "0a1b2c3d4e5f"
QUESTION = b"Which declared service is connected to the inventory page?\r\n"


def render_roles(*turns):
    return "<|eot_id|>".join(f"<|start_header_id|>{role}<|end_header_id|>\n\n{text}" for role, text in turns)


def native_render(text):
    return {"model": MODEL, "message": {"role": "", "content": ""}, "done": False,
            "_debug_info": {"rendered_template": text}}


def selected(name, args, index=0):
    return {"function": {"index": index, "name": name, "arguments": args}}


class OfflineTransport:
    def __init__(self, replies, render="rendered source-free synthetic prompt" * 15):
        self.replies = iter(replies)
        self.payloads = []
        self.rendered = render

    def render(self, payload, deadline):
        self.payloads.append(deepcopy(payload))
        return self.rendered

    def send(self, payload, deadline, outcome):
        response = next(self.replies)
        if isinstance(response, Exception):
            raise response
        message = {"role": "assistant", "content": response if isinstance(response, str) else ""}
        if not isinstance(response, str):
            message["tool_calls"] = response
        return _wire({"model": MODEL, "done": True, "done_reason": "stop", "message": message,
                      "prompt_eval_count": 64, "eval_count": 14})

    def after(self, deadline, outcome):
        pass


def prepare(root):
    base, addition, graph, _ = fixture()
    inputs = root / "graph"
    inputs.mkdir()
    for name, document in zip(("bundle", "declarations", "topology"), (base, addition, graph)):
        (inputs / f"{name}.json").write_text(canonical_json(document), encoding="utf-8")
    question = root / "question.txt"
    question.write_bytes(QUESTION)
    reader = DeclaredTopology(base, addition, graph, graph["revision"])
    script = OfflineTransport([
        [selected("graph_find", {"kind": "UIPage", "text": "overview"})],
        [selected("graph_path", {"node": f"n1-{SESSION}", "direction": "outgoing"})],
        "The declared inventory service is linked through GET /api/inventory.",
    ])
    capture = root / "captured"
    result = run(reader, QUESTION, capture, script, session=SESSION)
    return inputs, question, reader, capture, script, result


class LocalGraphToolSessionTests(unittest.TestCase):
    def setUp(self):
        base, addition, graph, _ = fixture()
        self.reader = DeclaredTopology(base, addition, graph, graph["revision"])

    def test_scoped_tools_and_canonical_reverse(self):
        tools = GraphTools(self.reader, SESSION)
        page, = tools.execute("graph_find", {"kind": "UIPage", "route": "/overview"})["items"]
        service, = tools.execute("graph_find", {"kind": "Service"})["items"]
        forward = tools.execute("graph_path", {"node": page["handle"], "direction": "outgoing",
                                               "target": service["handle"]})
        reverse = tools.execute("graph_path", {"node": service["handle"], "direction": "incoming",
                                               "target": page["handle"]})
        self.assertEqual(forward["path"], reverse["path"])
        self.assertEqual([edge["type"] for edge in forward["path"]["edges"]], [REQUEST, HOSTING])
        self.assertTrue(any(row["role"] == "literalRequest" for row in forward["path"]["primaryCitations"]))
        post = tools.execute("graph_check", {"page": page["handle"], "method": "POST", "route": "/api/inventory"})
        self.assertEqual(post["status"], "no_match")
        self.assertEqual(post["endpointWithoutPageLink"]["pageLink"], "absent_within_scope")
        self.assertEqual(post["nearby"]["edges"][0]["type"], REQUEST)
        unscoped = tools.execute("graph_runtime", {})
        self.assertEqual(unscoped["status"], "unknown")
        self.assertNotIn("authority", unscoped)
        scoped = tools.execute("graph_runtime", {"node": service["handle"]})
        self.assertEqual(scoped["status"], "unknown")
        self.assertEqual(scoped["subject"]["handle"], service["handle"])
        self.assertIn("startLine", scoped["authority"])
        self.assertEqual(tools.execute("graph_inspect", {"handle": scoped["authority"]["handle"]})["status"], "supported")
        self.assertEqual(tools.execute("graph_find", {"kind": "Service", "method": "GET"})["status"], "unsupported")
        neighbors = tools.execute("graph_neighbors", {"node": service["handle"], "direction": "incoming"})
        self.assertTrue(all(row["to"]["handle"] == service["handle"] for row in neighbors["items"]))

    def test_citation_cursor_denials_and_reachability(self):
        tools = GraphTools(self.reader, SESSION)
        found = tools.execute("graph_find", {"kind": "File"})
        self.assertEqual(found["status"], "incomplete")
        self.assertEqual(len(found["items"]), PAGE)
        self.assertTrue(tools.execute("graph_more", {"cursor": found["cursor"]})["items"])
        page = tools.execute("graph_find", {"kind": "UIPage", "route": "/overview"})["items"][0]["handle"]
        evidence = tools.execute("graph_inspect", {"handle": page})["evidence"]
        cite = evidence["items"][0]
        self.assertEqual(tools.execute("graph_inspect", {"handle": cite["handle"]})["item"], cite)
        self.assertIn("canonicalId", tools.ledger()[cite["handle"]])
        for name, args, reason in (
            ("shell", {}, "GRAPH_TOOL_UNSUPPORTED"),
            ("graph_find", {"kind": "File", "path": "test"}, "GRAPH_TOOL_ARGUMENT_INVALID"),
            ("graph_find", {"kind": "File", "text": "file\n"}, "GRAPH_TOOL_ARGUMENT_INVALID"),
            ("graph_path", {"node": cite["handle"], "direction": "outgoing"}, "GRAPH_TOOL_HANDLE_DENIED"),
            ("graph_inspect", {"handle": "n99-" + SESSION}, "GRAPH_TOOL_HANDLE_DENIED"),
            ("graph_inspect", {"handle": page.replace(SESSION, "0123456789ab")}, "GRAPH_TOOL_HANDLE_DENIED"),
            ("graph_more", {"cursor": page}, "GRAPH_TOOL_HANDLE_DENIED"),
        ):
            with self.subTest(name=name, args=args), self.assertRaisesRegex(RegistryError, reason):
                tools.execute(name, args)

    def test_offline_session_and_ordinary_exact_replay(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            inputs, question, reader, capture, script, result = prepare(root)
            self.assertEqual((result["status"], result["turns"], result["toolCalls"]), ("final", 3, 2))
            first = script.payloads[0]
            self.assertEqual([item["role"] for item in first["messages"]], ["system", "user"])
            self.assertEqual(first["messages"][1]["content"].encode(), QUESTION)
            self.assertNotIn("api/inventory", canonical_json(first))
            self.assertEqual(script.payloads[-1]["messages"][-1]["role"], "tool")
            self.assertFalse(first["truncate"])
            self.assertFalse(first["shift"])
            output = root / "replayed"
            args = [sys.executable, "-B", "-m", "kge_v5", "go-graph", "graph-tool-session", str(inputs),
                    "--revision", reader.graph["revision"], "--question", str(question), "--replay", str(capture),
                    "--output", str(output)]
            replay = subprocess.run(args, check=True, capture_output=True, encoding="utf-8")
            report = json.loads(replay.stdout)
            self.assertEqual((report["status"], report["dispatchAttempts"]), ("final", 0))
            self.assertEqual((output / "raw-final.txt").read_bytes(), (capture / "raw-final.txt").read_bytes())
            self.assertEqual((output / "turn-02.tools.json").read_bytes(), (capture / "turn-02.tools.json").read_bytes())
            with self.assertRaisesRegex(RegistryError, "GRAPH_TOOL_REPLAY_BINDING_MISMATCH"):
                run(reader, b"Changed question", root / "mismatch", Replay(capture), session=SESSION)
            (capture / "turn-01.request.json").write_bytes(b"{}")
            check = run(reader, QUESTION, root / "changed-wire", Replay(capture), session=SESSION)
            self.assertEqual(check["reason"], "GRAPH_TOOL_REPLAY_REQUEST_MISMATCH")

    def test_stop_without_retry_on_bounds_or_invalid_batch(self):
        cases = (
            (OfflineTransport(["never sent"], render="x" * 8000), "GRAPH_TOOL_CONTEXT_LIMIT", 0),
            (OfflineTransport([RegistryError("MODEL_TIMEOUT")]), "MODEL_TIMEOUT", 0),
            (OfflineTransport([[selected("graph_find", {"kind": "UIPage"}),
                                selected("graph_inspect", {"handle": "n1-" + SESSION}, 1)]]),
             "GRAPH_TOOL_HANDLE_DENIED", 1),
            (OfflineTransport([[selected("unknown", {})]]), "GRAPH_TOOL_UNSUPPORTED", 1),
        )
        with TemporaryDirectory() as folder:
            for index, (transport, reason, turns) in enumerate(cases):
                with self.subTest(reason=reason):
                    output = Path(folder) / str(index)
                    result = run(self.reader, QUESTION, output, transport, session=SESSION)
                    self.assertEqual((result["reason"], result["turns"]), (reason, turns))
                    self.assertEqual(len(transport.payloads), 1)
                    self.assertFalse((output / "raw-final.txt").exists())
                    self.assertFalse((output / "turn-01.tools.json").exists())

    def test_capture_exact_transport_response_and_close(self):
        conn, response = Mock(), Mock()
        body = b' { "value" : 1 }\n'
        response.status = 200
        response.read = BytesIO(body).read
        cm = unittest.mock.MagicMock()
        cm.__enter__.return_value = response
        conn.getresponse.return_value = cm
        with patch("http.client.HTTPConnection", return_value=conn):
            capture = Mock()
            provider = _provider("http://127.0.0.1:8123")
            self.assertEqual(provider._request("/api/chat", monotonic() + 2, {"b": 1}, capture=capture), {"value": 1})
            self.assertEqual([call.args for call in capture.call_args_list],
                             [("request", b'{"b": 1}', None), ("response", body, 200)])
            conn.close.assert_called_once()
        conn.reset_mock()
        conn.getresponse.side_effect = TimeoutError
        with patch("http.client.HTTPConnection", return_value=conn):
            with self.assertRaisesRegex(RegistryError, "MODEL_TIMEOUT"):
                provider._request("/api/chat", monotonic() + 2, {"b": 1}, capture=Mock())
            conn.close.assert_called_once()

    def test_native_probe_requires_tools_template_and_render_witness(self):
        metadata = {"template": "approved", "capabilities": ["completion", "tools"],
                    "model_info": {"general.architecture": "llama", "tokenizer.ggml.model": "gpt2"}}
        tools = (*TOOLS, _PROBE_TOOL)
        definitions = deepcopy(tools)
        for tool in definitions:
            parameters = tool["function"]["parameters"]
            if parameters.get("required") == []:
                parameters.pop("required")
            parameters.pop("additionalProperties")
        system = ("system", "graph_probe_systemWhen you receive a tool call response, use the output.")
        user = ("user", "graph_probe_user")
        assistant = ("assistant", '{"name": "kge_probe_tool", "parameters": {"marker":"graph_probe_argument"}}')
        tool_result = ("ipython", "graph_probe_result")
        waiting = ("assistant", "")
        def fresh_render(advertised):
            offers = "\n".join(map(json.dumps, advertised))
            return render_roles(system, ("user", offers + "\n" + user[1]), waiting)

        def change_parameters(index, update):
            advertised = deepcopy(definitions)
            update(advertised[index]["function"]["parameters"])
            return fresh_render(advertised)

        fresh = fresh_render(definitions)
        followup = render_roles(system, user, assistant, tool_result, waiting)
        self.assertEqual(followup.count("kge_probe_tool"), 1)
        with TemporaryDirectory() as folder:
            transport = NativeChat("http://127.0.0.1:8123", Path(folder))
            with (patch("kge_v5.local_go.graph_tool_session._admit"),
                  patch("kge_v5.local_go.graph_tool_session._check_loaded") as check_loaded,
                  patch.object(transport, "_request", side_effect=[metadata, native_render(fresh),
                                                                  native_render(followup)]) as request):
                result = {}
                transport.probe(monotonic() + 2, result)
                self.assertEqual(result["sourceFreeProbe"], "passed")
                self.assertEqual(result["freshToolSchemaCount"], len(tools))
                first, second = [call.args[2] for call in request.call_args_list[1:]]
                self.assertEqual(first["tools"], list(tools))
                self.assertTrue(all(tool["function"]["parameters"]["additionalProperties"] is False
                                    for tool in first["tools"]))
                self.assertEqual([row["role"] for row in first["messages"]], ["system", "user"])
                self.assertEqual([row["role"] for row in second["messages"]], ["system", "user", "assistant", "tool"])
                self.assertTrue(all(wire["_debug_render_only"] and wire["options"]["num_predict"] == 1
                                    for wire in (first, second)))
                check_loaded.assert_called_once()
                for advertised in (fresh_render(tools), change_parameters(0, lambda p: p.update(additionalProperties=False))):
                    request.side_effect = [metadata, native_render(advertised), native_render(followup)]
                    transport.probe(monotonic() + 2, {})
                transport.template_sha = "0" * 64
                request.side_effect = [metadata]
                with self.assertRaisesRegex(RegistryError, "GRAPH_TOOL_NATIVE_TEMPLATE_CHANGED"):
                    transport.probe(monotonic() + 2, {})
                transport.template_sha = None
                variants = (
                    (render_roles(system, user, waiting), followup),
                    (change_parameters(0, lambda p: p.update(additionalProperties=True)), followup),
                    (change_parameters(0, lambda p: p.update(additionalProperties=0)), followup),
                    (change_parameters(0, lambda p: p.update(additionalProperties=None)), followup),
                    (change_parameters(0, lambda p: p.pop("required")), followup),
                    (change_parameters(0, lambda p: p.update(type="array")), followup),
                    (change_parameters(0, lambda p: p.update(minProperties=0)), followup),
                    (fresh_render(definitions[::-1]), followup),
                    (fresh, render_roles(system, user, tool_result, assistant, waiting)),
                    (fresh, followup.replace("graph_probe_argument", "wrong_argument")),
                    (fresh, followup.replace("graph_probe_result", "graph_probe_result unrelated")),
                    (fresh, followup.replace('"name": "kge_probe_tool"', '"name": "wrong", "name": "kge_probe_tool"')),
                    (fresh, followup + "generated prose"),
                )
                for initial, next_turn in variants:
                    with self.subTest(initial=initial == fresh, followup=next_turn[:160]):
                        request.side_effect = [metadata, native_render(initial), native_render(next_turn)]
                        check_loaded.reset_mock()
                        with self.assertRaisesRegex(RegistryError, "GRAPH_TOOL_NATIVE_RENDER_UNSUPPORTED"):
                            transport.probe(monotonic() + 2, {})
                        check_loaded.assert_not_called()
                request.side_effect = [metadata, native_render(fresh + "x" * 7600)]
                with self.assertRaisesRegex(RegistryError, "GRAPH_TOOL_CONTEXT_LIMIT"):
                    transport.probe(monotonic() + 2, {})
                request.side_effect = [{**metadata, "capabilities": ["completion"]}]
                with self.assertRaisesRegex(RegistryError, "GRAPH_TOOL_NATIVE_TEMPLATE_UNSUPPORTED"):
                    transport.probe(monotonic() + 2, {})

    def test_native_renderer_rejects_generated_or_misbound_envelope(self):
        good = native_render("rendered prompt")
        with TemporaryDirectory() as folder:
            transport = NativeChat("http://127.0.0.1:8123", Path(folder))
            with patch.object(transport, "_request", return_value=good) as request:
                self.assertEqual(transport.render({}, monotonic() + 2), "rendered prompt")
                for bad in (
                    {**good, "model": "other"},
                    {**good, "done": True},
                    {**good, "done": 0},
                    {**good, "message": {"role": "assistant", "content": "generated text"}},
                    {**good, "eval_count": 1},
                    {**good, "response": "generated text"},
                    {**good, "_debug_info": {"rendered_template": "rendered prompt", "image_count": 1}},
                    {**good, "debug_info": good["_debug_info"]},
                ):
                    request.return_value = bad
                    with self.subTest(response=bad), self.assertRaisesRegex(
                            RegistryError, "GRAPH_TOOL_NATIVE_RENDER_UNSUPPORTED"):
                        transport.render({}, monotonic() + 2)
