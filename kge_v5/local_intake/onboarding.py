"""Review an explicit local checkout and optional notes before discovery."""

from bisect import bisect_right
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from typing import NamedTuple

from kge_v5.graph.compiler import canonical_json
from kge_v5.local.artifacts import require_empty_output, write_json_record
from kge_v5.local_go import source
from kge_v5.local_go.bundle import _id, _line_bytes
from kge_v5.local_go.declared_text import _CONTAINER, _FENCE, _HTML_BLOCK, _QUOTE
from kge_v5.sources.evidence import reject_sensitive_intake
from kge_v5.sources.registry import RegistryError

from . import build_service, planning


LEGACY_SCHEMA = "kge-local-onboarding/1"
SCHEMA = "kge-local-onboarding/2"
MAX_NOTES_BYTES = 65_536
_OBJECTIVE = re.compile(r" {0,3}Objective:[ \t]*(\S.*)", re.IGNORECASE)
_REQUEST = re.compile(
    r"(?:please|(?:i|we)\s+(?:need|want)\s+to|(?:i|we)['’]d\s+like\s+to|"
    r"(?:our|my)\s+goal\s+is\s+to|(?:can|could)\s+you|let['’]s)\s+"
    r"(?:trace|understand|map|compare|identify|document|find|explain|inspect|see|show|summarize|"
    r"follow|determine|check|verify|describe|locate|review)\s+\S", re.IGNORECASE)
_QUESTION = re.compile(r"(?:how|which|where|what)\s+\S.*\?", re.IGNORECASE)
_SENTENCE = re.compile(r"\S.*?(?:[.!?](?=\s|$)|$)")
_SETEXT = re.compile(r"(?:=+|-+)\s*$")
_BLOCK_LINE = re.compile(r"(?:#{1,6}(?:\s|$)|[<>|]|\[[^\]]+\]:)")
_INLINE_CODE = re.compile(r"(?<!`)(?P<ticks>`+)(?!`).*?(?<!`)(?P=ticks)(?!`)")
_INLINE_LINK = re.compile(
    r"""!?\[[^\[\]]*\]\(\s*(?:<[^<>\\]*>|[^\s<>()'"\\]+)?"""
    r"""(?:\s+(?:"[^"\\]*"|'[^'\\]*'|\([^()\\]*\)))?\s*\)""")
_CHOICES = {"entered": "Use the goal I entered", "note": "Use the goal from my notes",
            "replacement": "Enter a different goal", "default": "Continue with the default"}


class _NoteLine(NamedTuple):
    text: str
    number: int
    start: int
    end: int


def add_commands(commands):
    review = commands.add_parser("onboard", help="Review local repository intent and notes before planning")
    actions = review.add_subparsers(dest="onboarding_action", required=True)
    preview = actions.add_parser("preview", help="Write a reviewable local onboarding record")
    confirm = actions.add_parser("confirm", help="Confirm an exact review and create a pinned plan")
    for command in (preview, confirm):
        command.add_argument("--checkout", type=Path, required=True, help="Explicit local Git checkout")
        command.add_argument("--notes", type=Path, help="Explicit Markdown context file")
        command.add_argument("--output", type=Path, required=True, help="Fresh output directory")
        command.add_argument("--json", action="store_true")
    preview.add_argument("--goal", help="Optional goal to review alongside the notes")
    confirm.add_argument("--review", required=True, type=Path, help="Original review.json")
    confirm.add_argument("--review-id", required=True, help="Exact review ID shown at preview")
    decision = confirm.add_mutually_exclusive_group()
    decision.add_argument("--use", choices=("entered", "note", "default"), help="Select an offered goal or the default")
    decision.add_argument("--goal", help="Explicit replacement for the reviewed goal")
    serve = actions.add_parser("serve", help="Open browser onboarding for public GitHub repositories")
    serve.add_argument("--output", type=Path, required=True, help="Fresh directory for this browser session")
    serve.add_argument("--checkout", type=Path, help="Use one launcher-selected clean local checkout")
    serve.add_argument("--existing-graph", type=Path, help="Read one optional prior graph package")
    serve.add_argument("--existing-graph-revision", help="Require the exact prior package revision")
    serve.add_argument("--agent-ollama-port", type=int, help="Use configured cloud-disabled local Ollama for cited decisions")
    serve.add_argument("--resume", action="store_true", help="Reopen a previously initialized local workspace")
    serve.add_argument("--legacy-ui", action="store_true", help="Open the portable browser onboarding screen")
    serve.add_argument("--read-go-graph", nargs=7, action="append", default=[],
                       metavar=("DIR", "REVISION", "LABEL", "BUNDLE_SHA", "DECLARATIONS_SHA", "SUMMARY_SHA", "HTML_SHA"),
                       help="Enroll a retained Go graph with its exact revision and artifact digests")
    serve.add_argument("--json", action="store_true")


def _goal(text):
    value = text.strip()
    if not value or "\0" in value or len(value.encode("utf-8")) > 2048:
        raise RegistryError("INVALID_LOCAL_OBJECTIVE", ("goal",))
    reject_sensitive_intake(value)
    return value


def _visible_lines(data):
    """Yield Markdown lines outside code fences, comments and HTML blocks."""
    try:
        text = data.decode("utf-8-sig")
        if "\0" in text or "\r" in text.replace("\r\n", ""):
            raise ValueError
    except ValueError:
        raise RegistryError("UNSUPPORTED_LOCAL_MARKDOWN_ENCODING", ("notes",)) from None

    fence = block_end = None
    offset = 0
    for number, raw in enumerate(_line_bytes(data), 1):
        start, offset = offset, offset + len(raw)
        line = raw.decode("utf-8-sig" if number == 1 else "utf-8").rstrip("\r\n")
        if fence is not None:
            delimiter, quote_depth, minimum_indent = fence
            quote = _QUOTE.match(line)[0]
            rest = line[len(quote):]
            stripped = rest.lstrip(" ")
            if quote_depth or minimum_indent:
                indent = len(rest) - len(stripped)
                closing = _FENCE.fullmatch(stripped) if quote.count(">") == quote_depth and indent >= minimum_indent else None
            else:
                closing = _FENCE.fullmatch(line)
            if closing and closing[1].startswith(delimiter) and not closing[2].strip():
                fence = None
            continue
        if block_end is not None:
            if block_end in line.lower():
                block_end = None
            continue
        if "<!--" in line:
            if "-->" not in line.split("<!--", 1)[1]:
                block_end = "-->"
            continue
        marker = _CONTAINER.match(line)
        content = line[marker.end():] if marker else line
        if block := _HTML_BLOCK.match(content.lstrip(" \t")):
            close = f"</{block[1].lower()}>"
            if close not in line.lower():
                block_end = close
            continue
        if opening := _FENCE.fullmatch(content.lstrip(" \t") if marker else content):
            quote = _QUOTE.match(line)[0]
            indent = marker.end() - len(quote) if marker else 0
            fence = (opening[1], quote.count(">"), max(0, indent))
            continue
        yield _NoteLine(line, number, start, offset)


def _locator(data, first, last):
    return {"startLine": first.number, "endLine": last.number, "startByte": first.start, "endByte": last.end,
            "sha256": sha256(data[first.start:last.end]).hexdigest()}


def _paragraph_goals(data, paragraph):
    starts, chunks, offset = [], [], 0
    for line in paragraph:
        chunk = line.text.strip()
        starts.append(offset)
        chunks.append(chunk)
        offset += len(chunk) + 1
    text = " ".join(chunks)
    # Keep original offsets and text for citations, while hiding sentence breaks inside Markdown literals.
    masked = text
    for markup in (_INLINE_CODE, _INLINE_LINK):
        masked = markup.sub(lambda match: "x" * len(match[0]), masked)
    for sentence in _SENTENCE.finditer(masked):
        value = text[sentence.start():sentence.end()]
        if not (_REQUEST.match(sentence[0]) or _QUESTION.fullmatch(sentence[0])) or len(value.encode("utf-8")) > 2048:
            continue
        first = paragraph[bisect_right(starts, sentence.start()) - 1]
        last = paragraph[bisect_right(starts, sentence.end() - 1) - 1]
        yield _goal(value), _locator(data, first, last), "prose"


def _note_goals(data, schema):
    lines = list(_visible_lines(data))
    fields = [(_goal(field[1]), _locator(data, line, line), "field") for line in lines
              if (field := _OBJECTIVE.fullmatch(line.text))]
    if fields or schema == LEGACY_SCHEMA:
        yield from fields
        return
    paragraph = []
    container = False
    previous = 0
    for line in lines:
        text = line.text.lstrip(" ")
        gap = previous + 1 != line.number
        previous = line.number
        if gap or not text or _BLOCK_LINE.match(text) and text.startswith("#"):
            container = False
        if _CONTAINER.match(line.text):
            container = True
        if _SETEXT.fullmatch(text):
            if gap:
                yield from _paragraph_goals(data, paragraph)
            paragraph.clear()
            continue
        ordinary = (text and not container and len(line.text) - len(text) <= 3 and not text.startswith("\t")
                    and not _BLOCK_LINE.match(text))
        if gap or not ordinary:
            yield from _paragraph_goals(data, paragraph)
            paragraph.clear()
        if ordinary:
            paragraph.append(line)
    yield from _paragraph_goals(data, paragraph)


def _inputs(checkout, notes):
    pin = source.pin_checkout(planning.local_path(checkout))
    binding, _ = planning.git_binding(*pin)
    if notes is None:
        return binding, None, b""
    if notes.suffix.casefold() not in planning._MARKDOWN_FORMATS:
        raise RegistryError("UNSUPPORTED_LOCAL_DOCUMENT_FORMAT", ("notes",))
    path = planning.local_path(notes)
    data = planning._read_file(path, MAX_NOTES_BYTES, "LOCAL_DOCUMENT_BUDGET_EXCEEDED")
    return binding, {"path": str(path), "role": "context", "sha256": sha256(data).hexdigest(), "bytes": len(data)}, data


def _review(binding, notes, data, entered, *, schema=SCHEMA):
    entered = _goal(entered) if entered is not None else None
    candidates = {}
    for value, locator, form in _note_goals(data, schema):
        candidate = {"value": value, "citation": {"path": notes["path"], "documentSha256": notes["sha256"], **locator}}
        if form == "prose":
            candidate["form"] = form
        candidates.setdefault(value, candidate)
    distinct = set(candidates)
    if entered is not None:
        distinct.add(entered)
    question = None
    goal_status = "unresolved" if notes is not None else "default"
    if candidates:
        goal_status = "proposed"
    if entered is not None:
        goal_status = "entered"
    if len(distinct) > 1:
        choices = (["entered"] if entered is not None else []) + (["note"] if len(candidates) == 1 else [])
        question = {"field": "goal", "prompt": "Which goal should KGE use?", "choices": choices + ["replacement", "default"]}
        goal_status = "conflict"
    payload = {"schemaVersion": schema, "operation": "build-local-graph", "source": binding, "notes": notes,
               "goal": {"entered": entered, "candidates": list(candidates.values()), "status": goal_status},
               "status": "needs-input" if question else "ready", "nextQuestion": question}
    return {**payload, "reviewId": _id("onboarding", payload)}


def _output(args):
    output = planning.local_path(args.output, fresh=True)
    if output.is_relative_to(args.checkout.absolute()):
        raise RegistryError("OUTPUT_WITHIN_SOURCE")
    require_empty_output(output)
    return output


def _preview(args, output):
    review = _review(*_inputs(args.checkout, args.notes), args.goal)
    with TemporaryDirectory(prefix=".kge-onboarding-", dir=output.parent) as directory:
        staged = Path(directory) / "review"
        staged.mkdir()
        write_json_record(staged, "review.json", review)
        (staged / "review.html").write_text(_render(review), encoding="utf-8", newline="\n")
        require_empty_output(output)
        if output.exists():
            output.rmdir()
        staged.rename(output)
    return {**review, "artifacts": {"review": "review.json", "preview": "review.html"}}


def _read_review(path, expected):
    if not re.fullmatch(r"onboarding:[0-9a-f]{64}", expected) or path.suffix.casefold() != ".json":
        raise RegistryError("INVALID_ONBOARDING_REVIEW")
    raw = planning._read_file(planning.local_path(path), planning.MAX_PLAN_BYTES, "INVALID_ONBOARDING_REVIEW")
    try:
        review = json.loads(raw)
        if (raw != (canonical_json(review) + "\n").encode() or review["schemaVersion"] not in {SCHEMA, LEGACY_SCHEMA}
                or review["reviewId"] != expected or review["source"]["kind"] != "git"
                or _id("onboarding", {key: value for key, value in review.items() if key != "reviewId"}) != expected
                or not isinstance(review["source"]["path"], str) or "entered" not in review["goal"]
                or review["notes"] is not None and (review["notes"]["role"] != "context"
                                                     or not isinstance(review["notes"]["path"], str))):
            raise ValueError
        return review
    except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
        raise RegistryError("INVALID_ONBOARDING_REVIEW") from None


def _confirmed_goal(review, use, replacement):
    goal = review["goal"]
    if replacement is not None:
        return _goal(replacement), "replacement"
    if use is None:
        if review["nextQuestion"] is not None:
            raise RegistryError("NEEDS_INPUT", ("goal",))
        use = "entered" if goal["entered"] is not None else "note" if goal["candidates"] else "default"
    if use == "entered" and goal["entered"] is not None:
        return goal["entered"], use
    if use == "note" and len(goal["candidates"]) == 1:
        return goal["candidates"][0]["value"], use
    if use == "default":
        return None, use
    raise RegistryError("INVALID_ARGUMENT", ("use",))


def _verified_review(args):
    review = _read_review(args.review, args.review_id)
    saved_notes = review["notes"]["path"] if review["notes"] is not None else None
    supplied_notes = str(args.notes.absolute()) if args.notes is not None else None
    if review["source"]["path"] != str(args.checkout.absolute()) or saved_notes != supplied_notes:
        raise RegistryError("ONBOARDING_STALE", ("freshPreview",))
    try:
        binding, notes, data = _inputs(args.checkout, args.notes)
        if binding != review["source"] or notes != review["notes"]:
            raise RegistryError("ONBOARDING_STALE", ("freshPreview",))
        if review != _review(binding, notes, data, review["goal"]["entered"], schema=review["schemaVersion"]):
            raise RegistryError("INVALID_ONBOARDING_REVIEW")
        goal, resolution = _confirmed_goal(review, args.use, args.goal)
    except (FileNotFoundError, NotADirectoryError):
        raise RegistryError("ONBOARDING_STALE", ("freshPreview",)) from None
    except RegistryError as error:
        if error.code in build_service._STALE:
            raise RegistryError("ONBOARDING_STALE", ("freshPreview",)) from None
        raise
    return review, binding, goal, resolution


def _confirm(args, output):
    review, binding, goal, resolution = _verified_review(args)
    try:
        discovered = planning.discover(Path(binding["path"]), goal, reviewed_source=binding)
    except (FileNotFoundError, NotADirectoryError):
        raise RegistryError("ONBOARDING_STALE", ("freshPreview",)) from None
    except RegistryError as error:
        if error.code in build_service._STALE:
            raise RegistryError("ONBOARDING_STALE", ("freshPreview",)) from None
        raise
    plan = discovered.plan
    if plan["source"] != binding:
        raise RegistryError("ONBOARDING_STALE", ("freshPreview",))
    receipt = {"schemaVersion": "kge-local-onboarding-receipt/1", "reviewId": review["reviewId"],
               "planId": plan["planId"], "resolution": resolution, "objective": goal}
    if resolution == "note":
        selected = review["goal"]["candidates"][0]
        receipt["citation"] = selected["citation"]
        if selected.get("form") == "prose":
            receipt["form"] = "prose"
    context = getattr(args, "existing_graph_context", None)
    if context is not None:
        receipt["existingGraphContextId"] = context["contextId"]
        context = {**context, "planId": plan["planId"]}
    return build_service._write(output, plan, plan["status"], plan["reason"], onboarding_receipt=receipt,
                      existing_graph_context=context)


def run(args):
    if args.onboarding_action == "serve":
        from .onboarding_browser import serve

        return serve(args.output, args.agent_ollama_port, checkout=args.checkout,
                     graph_directory=args.existing_graph, graph_revision=args.existing_graph_revision,
                     resume=args.resume, legacy_ui=args.legacy_ui, read_go_graphs=args.read_go_graph)
    output = _output(args)
    return _preview(args, output) if args.onboarding_action == "preview" else _confirm(args, output)


def _render(review):
    source_binding, notes, goal = review["source"], review["notes"], review["goal"]
    note_label = escape(Path(notes["path"]).name) + " · Context only" if notes else "None"
    entered = escape(goal["entered"]) if goal["entered"] else "None"
    candidates = []
    for item in goal["candidates"]:
        citation = item["citation"]
        locator = f"{escape(Path(citation['path']).name)}:{citation['startLine']}"
        if citation["endLine"] != citation["startLine"]:
            locator += f"–{citation['endLine']}"
        if item.get("form") == "prose":
            locator = "Request in prose · " + locator
        value = "Matches entered goal" if item["value"] == goal["entered"] else escape(item["value"])
        candidates.append(f"<li><p>{value}</p><small>{locator}</small></li>")
    note_goals = "<ul>" + "".join(candidates) + "</ul>" if candidates else (
        "<p>No goal found in notes.</p>" if notes else "<p>No notes supplied.</p>")
    question = review["nextQuestion"]
    if question:
        choices = "".join(f"<li>{_CHOICES[item]}</li>" for item in question["choices"])
        next_step = f"<p>{escape(question['prompt'])}</p><ul>{choices}</ul>"
    else:
        action = {"entered": "your entered goal", "proposed": "the cited goal from your notes",
                  "default": "the default", "unresolved": "the default"}[goal["status"]]
        next_step = f"<p>Confirm this review in the CLI to continue with {action}.</p>"
    return f'''<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>KGE onboarding review</title><style>
:root{{font:1rem/1.5 system-ui,sans-serif;color:#142c34;background:#eaf2f2}}*{{box-sizing:border-box}}
body{{margin:0}}main{{max-width:46rem;margin:auto;padding:clamp(1rem,4vw,2.25rem);overflow-wrap:anywhere}}
section{{padding:1rem 1.25rem;margin:1rem 0;background:white;border:1px solid #b4ccce;border-radius:.65rem}}
h1{{font-size:clamp(1.65rem,5vw,2.3rem);margin:0}}h2{{font-size:1.17rem;margin-top:0}}h3{{font-size:1rem}}
p{{margin:.45rem 0}}small,dt{{color:#405d63}}dd{{margin:0 0 .6rem}}code{{font-size:.87em}}
</style><main><h1>Onboarding review</h1><p id="onboarding-status">{'Goal choice needed' if question else 'Ready to confirm'}</p>
<section><h2>Repository and context</h2><dl><dt>Checkout</dt><dd id="checkout">{escape(source_binding['path'])}</dd>
<dt>Commit</dt><dd><code>{escape(source_binding['commit'])}</code></dd><dt>Notes</dt><dd id="note">{note_label}</dd></dl></section>
<section><h2>Goal</h2><h3>Entered goal</h3><p id="entered-goal">{entered}</p><h3>Proposed from notes</h3>
<div id="note-goals">{note_goals}</div></section>
<section id="next-step"><h2>Next step</h2>{next_step}<p>Operation: Build a local repository graph</p>
<p><small>Review ID</small> <code>{escape(review['reviewId'])}</code></p></section></main></html>
'''
