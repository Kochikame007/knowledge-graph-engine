def observation(source, kind, fact, first, last=None):
    lines = source["text"].splitlines()
    start = next(index for index, line in enumerate(lines) if first in line)
    end = next(index for index in range(start, len(lines)) if (last or first) in lines[index])
    return {
        "kind": kind, "fact": fact, "reason": "Observed in the cited source span",
        "witnesses": [{"evidenceId": source["evidenceId"], "startLine": source["startLine"] + start,
                       "endLine": source["startLine"] + end, "quote": "\n".join(lines[start:end + 1])}],
    }
