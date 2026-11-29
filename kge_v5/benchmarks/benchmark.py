"""Score independent expected facts against a repeatable V5 workflow."""

def score_cases(expected, observed, *, evidence_checked=(), context_bytes=0, duration_ms=0):
    """Measure precision and recall by fact class with explicit evidence counts."""
    metrics = {}
    groups = {kind for kind, _ in expected} | {kind for kind, _ in observed}
    for kind in sorted(groups):
        wanted = {item for category, item in expected if category == kind}
        actual = {item for category, item in observed if category == kind}
        matched = wanted & actual
        metrics[kind] = {
            "expected": len(wanted), "observed": len(actual), "matched": len(matched),
            "precision": len(matched) / len(actual) if actual else None,
            "recall": len(matched) / len(wanted) if wanted else None,
            "missing": sorted(wanted - actual),
            "unexpected": sorted(actual - wanted),
        }
    evidence = list(evidence_checked)
    matched = sum(check is True for check in evidence)
    return {
        "facts": metrics,
        "evidence": {"checked": len(evidence), "matched": matched,
                     "accuracy": matched / len(evidence) if evidence else None},
        "contextBytes": context_bytes, "durationMs": duration_ms,
    }
