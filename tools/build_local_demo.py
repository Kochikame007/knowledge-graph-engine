"""Build a reproducible PO-05 ZIP from an exact local Git checkpoint."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
import tarfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
INPUTS = ("Start-Demo.ps1", "README.md", "launch.py", "fixtures/frontend/catalog.service.ts",
          "fixtures/backend/VolumeController.java")
REFRESH_INPUTS = ("fixtures/refresh/frontend/catalog.service.ts", "fixtures/refresh/backend/VolumeController.java")
# Exact historical pins used the root path. Package the template at its path in each pin.
EXPLORER_TEMPLATES = {"kge_v5/explorer.html", "kge_v5/graph/templates/explorer.html"}


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), "-c", "core.autocrlf=false",
                                    "-c", "core.eol=lf", *args])


def build(commit, output, *, freshness=False):
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Supply a full lowercase Git commit ID.")
    if git("rev-parse", f"{commit}^{{commit}}").decode().strip() != commit:
        raise ValueError("Supply the exact commit ID.")
    engine = git("rev-parse", f"{commit}:kge_v5").decode().strip()
    payload = {}
    inputs = (*INPUTS, *REFRESH_INPUTS, "FRESHNESS.md") if freshness else INPUTS
    with tarfile.open(fileobj=BytesIO(git("archive", commit, "kge_v5", "local_demo")), mode="r:") as records:
        for row in records:
            path = row.name.removeprefix("local_demo/")
            selected = ((row.name.startswith("kge_v5/") and (path.endswith(".py") or path in EXPLORER_TEMPLATES))
                        or (row.name.startswith("local_demo/") and path in inputs))
            if selected:
                if not row.isfile():
                    raise ValueError(f"Archive input must be a regular file: {row.name}")
                payload[path] = records.extractfile(row).read()
    if not {*inputs, "kge_v5/__main__.py"} <= payload.keys() or not EXPLORER_TEMPLATES & payload.keys():
        raise ValueError("The checkpoint is missing runnable demo files.")
    listing = [{"path": path, "bytes": len(data), "sha256": sha256(data).hexdigest()}
               for path, data in sorted(payload.items())]
    manifest = {"engineCommit": commit, "engineTree": engine, "files": listing}
    payload["BUILD.json"] = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode("utf-8")
    with ZipFile(output, "x", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for path, data in sorted(payload.items()):
            info = ZipInfo(path, (2025, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    return {**manifest, "archiveBytes": output.stat().st_size,
            "archiveSha256": sha256(output.read_bytes()).hexdigest(),
            "packageFileCount": len(payload), "buildManifestSha256": sha256(payload["BUILD.json"]).hexdigest()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commit")
    parser.add_argument("output", type=Path)
    parser.add_argument("--freshness", action="store_true")
    arguments = parser.parse_args()
    print(json.dumps(build(arguments.commit, arguments.output, freshness=arguments.freshness), indent=2))
