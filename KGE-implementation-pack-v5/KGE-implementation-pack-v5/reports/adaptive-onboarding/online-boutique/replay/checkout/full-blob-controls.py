"""Independently check the compact marker on a full read and the prose control."""
import json
from test_go_grpc_proof import bind, fixture, CALLER, HEADER, STUB
from kge_v5.source_witness import SourceProof

rows = []
docs, witnesses, _ = fixture()
region = docs[4]
region["startLine"] += 1
region["endLine"] += 1
assert all(SourceProof(docs).check(row) is None for row in witnesses[:2])
reads = []

def with_marker(path):
    reads.append(path)
    return HEADER + "//+build integration\n" + STUB

for row in witnesses[:2]:
    assert SourceProof(docs, read_source=with_marker).check(row) == "GRPC_CONSUMER_UNPROVED"
trusted, gaps = bind(docs, witnesses, read_source=with_marker)
assert reads and not trusted and not gaps
rows.append({"case": "compactMarkerOmittedFromBothExcerpts", "fullReads": len(reads),
             "trustedBindings": len(trusted)})

comment = "//+build-notes from the maintainer\n//go:build-notes from the maintainer\n"
docs, witnesses, full = fixture(caller=comment + CALLER, header=comment + HEADER)
site = docs[1]
site["startLine"] += 2
site["endLine"] += 2
site["text"] = docs[0]["text"].splitlines()[site["startLine"] - 1]
assert all(SourceProof(docs, read_source=lambda _: full).check(row) is None for row in witnesses[:2])
trusted, gaps = bind(docs, witnesses, read_source=lambda _: full)
assert set(trusted) == {"0", "1"} and not gaps
rows.append({"case": "markerLikeProse", "trustedBindings": len(trusted)})
print(json.dumps(rows, indent=2))
