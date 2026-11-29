"""Offline preparation for preserving Ollama diagnostic results before log parsing."""

from argparse import ArgumentParser
import json
from os import fsync
from pathlib import Path
import re
from tempfile import TemporaryDirectory


_CHAT_LINE = re.compile(r'^ *POST +"/api/chat" *$')
_ACCESS = re.compile(r'^\[GIN\][^|\r\n]*\|\s*([1-5][0-9]{2})\s*\|\s*([^|\r\n]+)\|[^|\r\n]*\|'
                     r'\s*POST\s+"/api/chat"\s*$')


def chat_completions(log):
    """Parse plain GIN completion rows. A malformed chat row is an unknown result."""
    completed = []
    for line in log.splitlines():
        if not line.startswith("[GIN]") or not _CHAT_LINE.fullmatch(line.rsplit("|", 1)[-1]):
            continue
        match = _ACCESS.fullmatch(line)
        if not match:
            raise ValueError("Invalid Ollama chat access-log row")
        completed.append({"status": int(match[1]), "daemonDuration": match[2].strip()})
    return completed


def capture_role(path, outcome, telemetry, read_access_log):
    """Create the source-free capture before calling the secondary log reader."""
    with Path(path).open("x", encoding="utf-8") as output:
        json.dump({"roleOutcome": outcome, "telemetry": telemetry}, output, indent=2)
        output.write("\n")
        output.flush()
        fsync(output.fileno())
    return chat_completions(read_access_log())


def check_fixture(retained):
    signals = json.loads(Path(retained).read_text(encoding="utf-8"))["lanes"][0]["logSignals"]
    chat, = [line for line in signals if line.startswith("[GIN]") and '"/api/chat"' in line]
    windows_path = r'time=2026-11-29T15:46:10 level=INFO msg="fixture" path=C:\Windows\Temp\ollama.log'
    log = "\r\n".join((windows_path, chat.replace("| 200 |", "| 500 |", 1), chat)) + "\r\n"
    outcome = {"role": "generation", "exit": 0, "stdout": '{"structuredResponseValid":true,"usage":{"total":11}}',
               "elapsedMs": 110000}
    telemetry = [{"elapsedMs": 1000, "availableRamMiB": 4093}]
    with TemporaryDirectory(prefix="ollama-capture-control-") as name:
        root = Path(name)
        good = root / "success.json"

        def access_log():
            assert json.loads(good.read_text(encoding="utf-8")) == {
                "roleOutcome": outcome, "telemetry": telemetry}
            return log

        completed = capture_role(good, outcome, telemetry, access_log)
        assert completed == [{"status": 500, "daemonDuration": "1m50s"},
                             {"status": 200, "daemonDuration": "1m50s"}]
        bad = root / "malformed.json"
        try:
            capture_role(bad, outcome, telemetry, lambda: chat.replace("| 200 |", "|     |"))
        except ValueError:
            pass
        else:
            raise AssertionError("Malformed log fixture was accepted")
        assert json.loads(bad.read_text(encoding="utf-8")) == json.loads(good.read_text(encoding="utf-8"))
    return {"parsedFixtureCompletions": completed, "capturesPreservedOnMalformedLog": True,
            "providerCalls": 0, "sourceBytes": 0}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("retained_fixture", type=Path)
    print(json.dumps(check_fixture(parser.parse_args().retained_fixture), indent=2))
