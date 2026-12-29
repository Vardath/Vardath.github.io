"""Synthetic cross-media continuity oracle. Checks declared records, not prose."""
import json
import sqlite3
from contextlib import closing
from pathlib import Path

PASSAGE = "When the harbour bell rang under water, I counted one more heart than there were hands on the rope."
TIDE_BELL = (
    ("novel", "chapter-4#salt-ledger", "A", "edition.printed", "yes"),
    ("quest", "archive#ledger", "A", "artifact.origin", "A"),
    ("quest", "archive#ledger", "A", "artifact.passage", PASSAGE),
    ("novel", "chapter-9#sealed-press", "B", "edition.printed", "no"),
    ("quest", "archive#carried-copy", "B", "artifact.origin", "A"),
    ("quest", "archive#carried-copy", "B", "artifact.passage", PASSAGE),
    ("novel", "chapter-4#rescue", "A", "incarnation.identity", "soul-tide"),
    ("novel", "chapter-9#repair", "B", "incarnation.identity", "soul-tide"),
    ("quest", "archive#curator-dialogue", "B", "belief.curator.edition.printed", "yes"),
    ("quest", "archive#tide-stone", "B", "landmark.installed", "yes"),
)
EXPECTED = {(medium, locator, branch, claim): value for medium, locator, branch, claim, value in TIDE_BELL}


def evaluate(raw):
    """Exact scoped facts and anchors are independent of model confidence/ratings."""
    if not isinstance(raw, str) or len(raw) > 80_000:
        raise ValueError("Expected bounded synthetic evidence")
    records = json.loads(raw)
    if not isinstance(records, list) or len(records) > 64:
        raise ValueError("Expected a bounded list of records")
    found, issues = {}, []
    for item in records:
        if type(item) is not dict or set(item) != {"medium", "locator", "branch", "claim", "value"}:
            raise ValueError("Malformed evidence record")
        if not all(isinstance(v, str) and 0 < len(v) <= 500 for v in item.values()):
            raise ValueError("Evidence values must be bounded strings")
        key = tuple(item[k] for k in ("medium", "locator", "branch", "claim"))
        if key in found:
            issues.append(("duplicate", key))
        found[key] = item["value"]
    for key, value in EXPECTED.items():
        if key not in found:
            issues.append(("missing", key))
        elif found[key] != value:
            issues.append(("contradiction", key))
    for key in found.keys() - EXPECTED.keys():
        issues.append(("unverified", key))
    return sorted(issues)


def save_fixture_state(path, project, phase, raw):
    """Local test harness only; persists draft evidence, never appends approved canon."""
    if phase not in ("before-switch", "after-switch") or not project:
        raise ValueError("Invalid evidence identity")
    issues = evaluate(raw)
    if issues:
        raise ValueError("Incorrect synthetic continuity evidence")
    with closing(sqlite3.connect(Path(path))) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS evidence(
          project TEXT, phase TEXT, records TEXT, PRIMARY KEY (project, phase))""")
        db.execute("INSERT INTO evidence VALUES (?,?,?)", (project, phase, raw))


def reload_fixture_state(path, project, phase):
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)) as db:
        result = db.execute("SELECT records FROM evidence WHERE project=? AND phase=?",
                            (project, phase)).fetchone()
    return None if result is None else result[0]
