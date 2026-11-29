"""Cross-check supported eligibility boundaries using the existing text fixture."""
import json
from test_go_grpc_proof import CALLER, HEADER, STUB, bind, fixture
from kge_v5.source_witness import SourceProof

def check(name, docs, witnesses, full, *, header_passes=False):
    read_paths = []

    def read_source(path):
        read_paths.append(path)
        return full

    if header_passes:
        assert SourceProof(docs).check(witnesses[1]) is None
    native = [SourceProof(docs, read_source=read_source).check(row) for row in witnesses[:2]]
    bindings, gaps = bind(docs, witnesses, read_source=read_source)
    assert native == ["GRPC_CONSUMER_UNPROVED"] * 2 and not bindings and not gaps
    if header_passes:
        assert read_paths
    results.append({"case": name, "native": native, "trustedBindings": bindings,
                    "readFullStub": bool(read_paths)})

results = []
for key, path in (("caller", "console/main.go"), ("stub", "console/wire/service_grpc.pb.go")):
    parent, base = path.rsplit("/", 1)
    for leading in (".", "_"):
        docs, witnesses, full = fixture()
        for doc in docs:
            if doc["path"] == path:
                doc["path"] = f"{parent}/{leading}{base}"
        check(f"{key}Leading{leading}", docs, witnesses, full)

for directive in ("  //go:build integration", "\t// +build integration"):
    docs, witnesses, full = fixture(caller=directive + "\n\n" + CALLER)
    anchor = docs[1]
    anchor["startLine"] += 2
    anchor["endLine"] += 2
    anchor["text"] = docs[0]["text"].splitlines()[anchor["startLine"] - 1]
    check("caller" + directive.strip(), docs, witnesses, full)
    check("stubHeader" + directive.strip(), *fixture(header=directive + "\n\n" + HEADER))

# The narrow header and method extents omit an apparent directive. The full-blob
# guard is conservative even when a line occurs outside the legal Go preamble.
docs, witnesses, _ = fixture()
region = docs[4]
region["startLine"] += 1
region["endLine"] += 1
check("outsideBothStubExcerpts", docs, witnesses, HEADER + "//go:build integration\n" + STUB,
      header_passes=True)
print(json.dumps(results, indent=2))
