"""Per-path intake and proof accounting for one or more pinned Go profiles."""

from collections import Counter
from pathlib import PurePosixPath

from kge_v5.sources.registry import RegistryError


_STAGES = ("inventoried", "admitted", "parsed", "represented", "linked")


def _category(path):
    if not path.endswith(".go"):
        return "non_go"
    example = "_examples" in PurePosixPath(path).parts[:-1]
    test = path.endswith("_test.go")
    if example and test:
        return "example_test"
    if example:
        return "example"
    return "test" if test else "ordinary"


def _counts(rows):
    groups = {}
    for row in rows.values():
        bucket = groups.setdefault(row["category"], dict.fromkeys(_STAGES, 0))
        for stage in _STAGES:
            bucket[stage] += row[stage]
    return groups


def account(inventory, files, dispositions, audit, document):
    by_id = {node["id"]: node["path"] for node in document["nodes"] if node["kind"] == "File"}
    declarations, calls = Counter(), Counter()
    citations = {row["id"]: row for row in document["evidence"]}
    for edge in document["edges"]:
        path = by_id[citations[edge["evidenceId"]]["fileId"]]
        if edge["type"] == "DECLARES":
            declarations[path] += 1
        elif edge["type"] == "CALLS":
            calls[path] += 1
    rows = {}
    for path, git in inventory.items():
        state = dispositions.get(path, "not_go_source")
        details = audit.get(path, {})
        rows[path] = {**git, **details, "category": _category(path), "outcome": state,
                      "inventoried": True, "admitted": path in files or state in ("parse_error", "unsupported_encoding"),
                      "parsed": details.get("parsed", False), "represented": path in files,
                      "linked": calls[path] > 0, "declarations": declarations[path], "provedCalls": calls[path]}
    return rows, _counts(rows)


def union(summaries):
    """Combine coverage membership, never semantic graphs from different profiles."""
    try:
        first = summaries[0]
        pin = first["snapshot"], first["tree"]
        profiles, rows = [], {}
        for item in summaries:
            if (item["snapshot"], item["tree"]) != pin:
                raise RegistryError("GO_COVERAGE_PIN_MISMATCH")
            inventory = item["coverage"]["pathCoverage"]
            if not isinstance(inventory, dict) or inventory.keys() != first["coverage"]["pathCoverage"].keys():
                raise RegistryError("GO_COVERAGE_INVENTORY_MISMATCH")
            profiles.append({"profile": item["coverage"]["profile"], "revision": item["revision"],
                             "counts": _counts(inventory)})
            for path, record in inventory.items():
                category = _category(path)
                if (record["category"] != category or any(type(record[stage]) is not bool for stage in _STAGES)
                        or record["inventoried"] is not True):
                    raise RegistryError("INVALID_GO_COVERAGE")
                identity = record["kind"], record["bytes"]
                if path not in rows:
                    rows[path] = {"category": category, "kind": identity[0], "bytes": identity[1],
                                  **dict.fromkeys(_STAGES, False)}
                row = rows[path]
                if (row["kind"], row["bytes"]) != identity:
                    raise RegistryError("GO_COVERAGE_INVENTORY_MISMATCH")
                for stage in _STAGES:
                    row[stage] |= record[stage]
        return {"schemaVersion": "1.0", "snapshot": pin[0], "tree": pin[1], "profiles": profiles,
                "uniqueCounts": _counts(rows), "uniquePaths": rows}
    except (KeyError, TypeError, IndexError):
        raise RegistryError("INVALID_GO_COVERAGE") from None
