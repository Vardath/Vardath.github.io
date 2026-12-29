"""Prepare a blind review of two local Cobble scene-draft reports."""
import hashlib
import json

RUBRIC = (
    "Which has the more distinctive voice?",
    "Which makes the emotional turn feel more earned?",
    "Which offers a more surprising choice that still fits the brief?",
    "Which stays consistent with the established facts?",
)


def _digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def comparison(brief, reports, *, swap=False):
    """Return a reader packet and a separate keeper key. Never score prose automatically."""
    if type(brief) is not str or not brief.strip() or len(brief) > 4000:
        raise ValueError("Expected a bounded common brief")
    if type(reports) not in (list, tuple) or len(reports) != 2 or type(swap) is not bool:
        raise ValueError("Compare exactly two reports")
    parsed = []
    for raw in reports:
        if type(raw) is not str or len(raw) > 16000:
            raise ValueError("Expected a bounded exported draft")
        report = json.loads(raw)
        if (type(report) is not dict or report.get("schema") != "cobble-scene-options-v1"
                or report.get("draft_only") is not True or report.get("canon_changed") is not False
                or type(report.get("canon_sha256")) is not str or len(report["canon_sha256"]) != 64
                or any(c not in "0123456789abcdef" for c in report["canon_sha256"])):
            raise ValueError("Expected a local draft with unchanged canon")
        options = report.get("options")
        if (type(options) is not list or len(options) != 2
                or any(type(o) is not dict or type(o.get("prose")) is not str
                       or not o["prose"].strip() or len(o["prose"]) > 1100 for o in options)):
            raise ValueError("Expected two nonempty bounded scenes in each draft")
        parsed.append((report["canon_sha256"], [o["prose"] for o in options], _digest(raw)))
    if parsed[0][0] != parsed[1][0]:
        raise ValueError("The two reports must use the same exact canon revision")
    if parsed[0][1] == parsed[1][1] or parsed[0][1] == parsed[1][1][::-1]:
        raise ValueError("Identical prose does not make a comparison")
    order = (1, 0) if swap else (0, 1)
    packet = {"brief": brief, "rubric": list(RUBRIC), "automatic_quality_score": False,
              "candidates": {label: parsed[i][1] for label, i in zip(("A", "B"), order)}}
    serialized = json.dumps(packet, sort_keys=True, ensure_ascii=False)
    key = {"packet_sha256": _digest(serialized), "canon_sha256": parsed[0][0],
           "reports": {label: parsed[i][2] for label, i in zip(("A", "B"), order)}}
    return packet, key


def correlate(packet, key, decisions):
    """Check which packet a human ballot reviewed before restoring opaque report identities."""
    if _digest(json.dumps(packet, sort_keys=True, ensure_ascii=False)) != key["packet_sha256"]:
        raise ValueError("This ballot is not for the verified comparison packet")
    if (type(decisions) is not list or len(decisions) != len(RUBRIC)
            or any(choice not in ("A", "B", "tie") for choice in decisions)):
        raise ValueError("Supply one human choice per prompt (A, B, or tie)")
    return [None if choice == "tie" else key["reports"][choice] for choice in decisions]
