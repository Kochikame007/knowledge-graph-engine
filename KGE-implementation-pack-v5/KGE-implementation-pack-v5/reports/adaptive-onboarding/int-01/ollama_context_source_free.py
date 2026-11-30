"""Inspect the pinned Ollama render path with fixed fabricated text and no inference."""

import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import tempfile
import time


MODEL = "qwen3.5-9b-8k:latest"
MODEL_DIGEST = "5852b52876b93f88a1d3b8f6a9888e3f6f904a38dff024a18f28831f6cbc1048"
DAEMON_DIGEST = "4ccefcbfecc50fb6526471adabbc20869dd614e29e351120b15083cb174b0b8a"
RUNNER_DIGEST = "740af7a7897cc7848cc9d8ee58e91889c10341f364c437f9b62bf4e254b4e7ac"
MANIFEST = Path("manifests-v2/ollama.com/library/qwen3.5-9b-8k/latest")
HIDDEN = subprocess.CREATE_NO_WINDOW


def digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def request(port, route, payload=None):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=75)
    try:
        if payload is None:
            connection.request("GET", route)
        else:
            connection.request("POST", route, json.dumps(payload), {"Content-Type": "application/json"})
        with connection.getresponse() as response:
            body = response.read(64 * 1024 + 1)
            if response.status != 200 or len(body) > 64 * 1024:
                raise RuntimeError(f"{route} returned HTTP {response.status}")
            return json.loads(body)
    finally:
        connection.close()


def listener(port):
    raw = subprocess.check_output(["netstat.exe", "-ano", "-p", "tcp"], text=True,
                                  creationflags=HIDDEN, timeout=5)
    matches = re.findall(rf"(?m)^\s*TCP\s+127\.0\.0\.1:{port}\s+\S+\s+LISTENING\s+(\d+)\s*$", raw)
    return int(matches[0]) if len(matches) == 1 else None


def verify_child(pid, parent, executable):
    command = (f"Get-CimInstance -ClassName Win32_Process -Filter 'ProcessId = {pid}' | "
               "Select-Object ParentProcessId,ExecutablePath | ConvertTo-Json -Compress")
    raw = subprocess.check_output(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
                                  text=True, creationflags=HIDDEN, timeout=10)
    child = json.loads(raw)
    assert child["ParentProcessId"] == parent and Path(child["ExecutablePath"]).resolve() == executable


def main(render_oracle=False):
    daemon = Path(shutil.which("ollama.exe")).resolve()
    runner = daemon.parent / "lib/ollama/llama-server.exe"
    existing_models = Path.home() / ".ollama/models"
    assert digest(daemon) == DAEMON_DIGEST and digest(runner) == RUNNER_DIGEST
    assert digest(existing_models / MANIFEST) == MODEL_DIGEST
    model = json.loads((existing_models / MANIFEST).read_bytes())
    assert model["runner"] == "llamacpp" and model["format"] == "gguf"
    if render_oracle:
        weights, = [layer["digest"] for layer in model["layers"]
                    if layer["mediaType"] == "application/vnd.ollama.image.model"]
        assert digest(existing_models / "blobs" / weights.replace(":", "-")) == weights.removeprefix("sha256:")

    runner_port = None
    with tempfile.TemporaryDirectory(prefix="kge-render-only-") as temporary:
        scratch = Path(temporary)
        models = scratch / "models"
        (models / MANIFEST).parent.mkdir(parents=True)
        shutil.copyfile(existing_models / MANIFEST, models / MANIFEST)
        (models / "blobs").mkdir()
        for row in (model["config"], *model["layers"]):
            assert re.fullmatch(r"sha256:[0-9a-f]{64}", row["digest"])
            blob = Path("blobs") / row["digest"].replace(":", "-")
            assert (existing_models / blob).stat().st_size == row["size"]
            os.link(existing_models / blob, models / blob)

        with socket.socket() as holder:
            holder.bind(("127.0.0.1", 0))
            port = holder.getsockname()[1]
        env = {key: value for key, value in os.environ.items() if not key.upper().startswith("OLLAMA_")}
        env.update(OLLAMA_HOST=f"127.0.0.1:{port}", OLLAMA_MODELS=str(models), OLLAMA_NO_CLOUD="1",
                   OLLAMA_CONTEXT_LENGTH="8192", OLLAMA_NUM_PARALLEL="1", OLLAMA_MAX_LOADED_MODELS="1",
                   TEMP=temporary, TMP=temporary)
        logs = scratch / "daemon.log"
        with logs.open("wb") as output:
            child = subprocess.Popen([str(daemon), "serve"], cwd=scratch, env=env, stdin=subprocess.DEVNULL,
                                     stdout=output, stderr=subprocess.STDOUT, creationflags=HIDDEN)
            try:
                stop = time.monotonic() + 12
                while listener(port) != child.pid:
                    assert child.poll() is None and time.monotonic() < stop, "Disposable listener unavailable"
                    time.sleep(0.2)
                assert request(port, "/api/version")["version"] == "0.40.16"
                assert request(port, "/api/status")["cloud"]["disabled"] is True
                rows = request(port, "/api/tags")["models"]
                assert len(rows) == 1 and rows[0]["name"] == MODEL and rows[0]["digest"] == MODEL_DIGEST
                assert not request(port, "/api/ps")["models"]
                envelope = {"model": MODEL, "_debug_render_only": True, "stream": False, "think": False,
                            "shift": False, "truncate": False, "format": "json",
                            "options": {"num_ctx": 8192, "num_predict": 1536, "temperature": 0},
                            "messages": [{"role": "system", "content": "Source-free rendering control."},
                                         {"role": "user", "content": "Fabricated token-count control."}]}
                result = request(port, "/api/chat", envelope)
                rendered = result["_debug_info"]["rendered_template"]
                assert all(message["content"] in rendered for message in envelope["messages"])
                assert not result.get("message", {}).get("content")
                assert "prompt_eval_count" not in result and "eval_count" not in result
                if render_oracle:
                    from kge_v5.providers.local_http_prompt import prompt_bound, render_text

                    assert rendered == render_text(envelope["messages"]), "Local rendering differs from the daemon"
                    original = dict(envelope)
                    original.pop("_debug_render_only")
                    bounds = [prompt_bound(original)]
                    for text in ("Mixed source-free ASCII and é.\nLine 2.", "x" * 6300 + "\nEnd."):
                        envelope["messages"][1]["content"] = text
                        envelope["format"] = {"type": "object", "properties": {"status": {"type": "string"}},
                                              "required": ["status"], "additionalProperties": False}
                        reply = request(port, "/api/chat", envelope)
                        assert reply["_debug_info"]["rendered_template"] == render_text(envelope["messages"])
                        assert not reply.get("message", {}).get("content")
                        assert "prompt_eval_count" not in reply and "eval_count" not in reply
                        bounds.append(prompt_bound({key: value for key, value in envelope.items()
                                                    if key != "_debug_render_only"}))
                    evidence = {"version": "0.40.16", "modelDigest": MODEL_DIGEST,
                                "renderParityBounds": bounds, "generatedContent": False, "privateRequests": 0}
                    return evidence
                runner_ports = re.findall(r"(?m)starting llama-server[^\r\n]*--port\s+(\d+)",
                                          logs.read_text(encoding="utf-8", errors="replace"))
                assert len(runner_ports) == 1, "Cannot identify one owned runner listener"
                runner_port = int(runner_ports[0])
                runner_pid = listener(runner_port)
                assert runner_pid is not None
                verify_child(runner_pid, child.pid, runner)
                tokenized = request(runner_port, "/tokenize", {"content": rendered, "parse_special": True,
                                                              "add_special": True})
                tokens = tokenized["tokens"]
                assert isinstance(tokens, list) and tokens and all(type(token) is int for token in tokens)
                evidence = {"version": "0.40.16", "modelDigest": MODEL_DIGEST, "cloudDisabled": True,
                            "renderedBytes": len(rendered.encode()), "debugUsageFields": False,
                            "privateRunnerTokensWithSpecial": len(tokens), "generatedContent": False}
            finally:
                if child.poll() is None:
                    subprocess.run(["taskkill.exe", "/PID", str(child.pid), "/T", "/F"], check=True,
                                   capture_output=True, timeout=12, creationflags=HIDDEN)
                child.wait(timeout=8)
                assert listener(port) is None and (runner_port is None or listener(runner_port) is None)
    print(json.dumps({**evidence, "testListenersClosed": True, "scratchRemoved": not scratch.exists()}, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render-oracle", action="store_true")
    result = main(parser.parse_args().render_oracle)
    if result is not None:
        print(json.dumps({**result, "testListenerClosed": True, "scratchRemoved": True}, sort_keys=True))
