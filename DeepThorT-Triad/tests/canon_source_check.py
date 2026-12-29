"""Validate cited bytes against pre-frozen synthetic chapter and quest output."""
import json
from tests.canon_benchmark import evaluate

def distinct(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError("Duplicate JSON key")
        out[k] = v
    return out

def check(raw, sources):
    if type(raw) is not str or len(raw) > 120000:
        raise ValueError("Invalid claim document")
    rows = json.loads(raw, object_pairs_hook=distinct)
    if type(rows) is not list or len(rows) > 64:
        raise ValueError("Invalid claim list")
    claims, problems = [], []
    for row in rows:
        if type(row) is not dict or set(row) != {"medium", "locator", "branch", "claim", "value", "quote"}:
            raise ValueError("A bounded source quote is required")
        if not all(type(v) is str and 0 < len(v) <= 500 for v in row.values()):
            raise ValueError("Claim values must be bounded text")
        anchor = tuple(row[k] for k in ("medium", "locator", "branch"))
        key = (*anchor, row["claim"])
        excerpt = sources.get(anchor)
        if excerpt is None or row["quote"] not in excerpt:
            problems.append(("uncited", key))
        elif row["claim"] == "artifact.passage" and row["quote"] != row["value"]:
            problems.append(("not-verbatim", key))
        claims.append({k: v for k, v in row.items() if k != "quote"})
    return sorted(problems + evaluate(json.dumps(claims)))
