"""Explicit, bounded Go build constraints without invoking the Go toolchain."""

from dataclasses import dataclass
from itertools import product
from pathlib import PurePosixPath
import re

from kge_v5.sources.registry import RegistryError


OS = frozenset("aix android darwin dragonfly freebsd hurd illumos ios js linux netbsd openbsd plan9 solaris wasip1 windows".split())
ARCH = frozenset("386 amd64 amd64p32 arm arm64 loong64 mips mipsle mips64 mips64le ppc64 ppc64le riscv64 s390x sparc64 wasm".split())
_TARGETS = {
    "linux": {"amd64", "arm64"}, "windows": {"amd64", "arm64"}, "darwin": {"amd64", "arm64"},
    "freebsd": {"amd64", "arm64"}, "android": {"arm64"}, "ios": {"arm64"},
    "js": {"wasm"}, "wasip1": {"wasm"},
}
_OS_ALIAS = {"android": "linux", "ios": "darwin", "illumos": "solaris"}
_UNIX = frozenset("aix android darwin dragonfly freebsd hurd illumos ios linux netbsd openbsd solaris".split())
_TAG = re.compile(r"[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)*")
_RELEASE = re.compile(r"go1\.([1-9][0-9]?)")
_TOKEN = re.compile(r"[A-Za-z0-9_.]+|&&|\|\||[!()]")
_DIRECTIVE = re.compile(rb"^//(?:(go:build)|[ \t]*([+]build))(?=[ \t]|$)[ \t]*(.*)$")


def _tool_tag(name):
    return name in {"race", "asan", "msan", "fuzz", "boringcrypto"} or name.startswith(("go1.", "goexperiment")) or (
        "." in name and name.split(".", 1)[0] in OS | ARCH)


@dataclass(frozen=True)
class Profile:
    target: str | None = None
    release: int | None = None
    tags: tuple = ()
    tests: bool = False
    examples: bool = False

    @classmethod
    def from_args(cls, target, release, tags, tests, examples):
        tags = tuple(sorted(set(tags)))
        if target is None:
            if release is not None or tags:
                raise RegistryError("INVALID_GO_BUILD_PROFILE")
            return cls(tests=tests, examples=examples)
        os, _, arch = target.partition("/")
        if (arch not in _TARGETS.get(os, ()) or release is None or not re.fullmatch(r"1\.(?:1[7-9]|2[0-7])", release)
                or len(tags) > 16 or any(len(tag) > 40 or not _TAG.fullmatch(tag)
                                         or tag in OS | ARCH | {"gc", "gccgo", "cgo", "unix", "boringcrypto"}
                                         or _tool_tag(tag) for tag in tags)):
            raise RegistryError("INVALID_GO_BUILD_PROFILE")
        minor = int(release.split(".")[1])
        if os == "wasip1" and minor < 21:
            raise RegistryError("INVALID_GO_BUILD_PROFILE")
        return cls(target, minor, tags, tests, examples)

    def summary(self):
        return {"target": self.target, "release": f"1.{self.release}" if self.release is not None else None,
                "tags": list(self.tags), "tests": self.tests, "examples": self.examples,
                "compiler": "gc" if self.target else None, "cgo": False if self.target else None}

    def enabled(self, tag):
        if match := _RELEASE.fullmatch(tag):
            return int(match[1]) <= self.release
        if _tool_tag(tag):
            raise ValueError("unsupported toolchain tag")
        os, arch = self.target.split("/")
        active = {os, arch, _OS_ALIAS.get(os), "gc", *self.tags}
        if os in _UNIX:
            active.add("unix")
        return tag in active

    def filename(self, path):
        """Return whether the recognized OS/architecture suffix matches."""
        stem = PurePosixPath(path).stem.removesuffix("_test")
        suffix = stem.split("_", 1)[1].split("_") if "_" in stem else []
        if not suffix:
            return True
        if len(suffix) >= 2 and suffix[-2] in OS and suffix[-1] in ARCH:
            return self.enabled(suffix[-2]) and self.enabled(suffix[-1])
        return suffix[-1] not in OS | ARCH or self.enabled(suffix[-1])


def _expression(text):
    tokens = _TOKEN.findall(text)
    if not tokens or len(tokens) > 96 or "".join(tokens) != re.sub(r"\s+", "", text):
        raise ValueError("invalid constraint")
    pending = iter(tokens)
    current = next(pending, None)

    def take(token):
        nonlocal current
        if current != token:
            return False
        current = next(pending, None)
        return True

    def operand():
        if take("!"):
            if current == "!":
                raise ValueError("invalid negation")
            return ("!", operand())
        if take("("):
            expression = logical("||", conjunct)
            if not take(")"):
                raise ValueError("unbalanced constraint")
            return expression
        if not current or not _TAG.fullmatch(current):
            raise ValueError("expected tag")
        tag = current
        take(tag)
        return tag

    def logical(operator, child):
        result = child()
        while take(operator):
            result = (operator, result, child())
        return result

    def conjunct():
        return logical("&&", operand)

    result = logical("||", conjunct)
    if current is not None:
        raise ValueError("trailing constraint")
    return result


def _legacy(lines):
    # Go's legacy header is AND across lines, OR across space-separated terms,
    # and AND across comma-separated terms.
    if any(not re.fullmatch(r"[A-Za-z0-9_.!, \t]+", line) or not line.strip() for line in lines):
        raise ValueError("invalid legacy constraint")
    return _expression(" && ".join("(" + " || ".join(
        "(" + term.replace(",", " && ") + ")" for term in line.split()) + ")" for line in lines))


def _evaluate(expression, match):
    if isinstance(expression, str):
        return match(expression)
    operation, left, *right = expression
    first = _evaluate(left, match)
    if not right:
        return not first
    # Inspect both operands so unsupported tool tags never become implicit false.
    second = _evaluate(right[0], match)
    return first and second if operation == "&&" else first or second


def header(profile, data, root, package):
    """Evaluate supported genuine leading line directives against one explicit profile."""
    modern, old = [], []
    last = None
    for node in root.named_children:
        if node == package:
            break
        if node.type != "comment":
            continue
        raw = data[node.start_byte:node.end_byte].rstrip(b"\r")
        if match := _DIRECTIVE.fullmatch(raw):
            (modern if match[1] else old).append(match[3].decode("ascii"))
            last = node
    if last is None:
        return True
    if len(modern) > 1 or not re.match(rb"\r?\n[ \t]*\r?\n", data[last.end_byte:package.start_byte]):
        raise ValueError("unsupported constraint placement")
    primary = _expression(modern[0]) if modern else _legacy(old)
    if modern and old:
        legacy = _legacy(old)
        names = set()
        for expression in (primary, legacy):
            _evaluate(expression, lambda tag: (names.add(tag) or False))
        if len(names) > 8:
            raise ValueError("constraint equivalence limit")
        names = sorted(names)
        for values in product((False, True), repeat=len(names)):
            match_tag = dict(zip(names, values)).__getitem__
            if _evaluate(primary, match_tag) != _evaluate(legacy, match_tag):
                raise ValueError("conflicting build directives")
    return _evaluate(primary, profile.enabled)
