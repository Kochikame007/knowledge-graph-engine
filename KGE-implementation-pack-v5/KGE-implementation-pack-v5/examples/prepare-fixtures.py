#!/usr/bin/env python3
"""Create independent synthetic Git checkouts without network access."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", required=True, type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1] / "fixtures"
    dest = args.destination.resolve()
    if dest.exists():
        parser.error("destination must not exist")
    if not shutil.which("git"):
        parser.error("Git is required")
    if dest == root or root in dest.parents:
        parser.error("destination must be outside fixtures")
    dest.mkdir(parents=True)
    bindings = {}
    inputs = {"consumer": root / "consumer", "provider": root / "provider"}
    for directory in sorted((root / "portability").iterdir()):
        if directory.is_dir():
            inputs[directory.name] = directory
    env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_AUTHOR_DATE="2026-01-01T00:00:00+00:00",
               GIT_COMMITTER_DATE="2026-01-01T00:00:00+00:00")
    for name, source in inputs.items():
        target = dest / name
        shutil.copytree(source, target)
        def git(*argv):
            return subprocess.check_output(["git", "-c", "core.hooksPath="+os.devnull,
                "-c", "core.autocrlf=false", "-c", "user.name=KGE Fixture",
                "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false",
                *argv], cwd=target, env=env, text=True).strip()
        git("init", "-q", "-b", "main")
        git("add", "--all")
        git("commit", "-q", "-m", "Synthetic extraction fixture")
        bindings["repo:"+name] = {"path": str(target), "revision": git("rev-parse", "HEAD")}
    (dest / "local-bindings.json").write_text(json.dumps(bindings, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(bindings, indent=2))


if __name__ == "__main__":
    main()
