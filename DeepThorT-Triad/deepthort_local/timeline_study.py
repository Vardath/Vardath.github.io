"""Reviewed, replayable whole-day timeline comparisons from a bound project dataset."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deepthort_local import typed_project_tool as guard
from deepthort_local.timeline_experiments import Cycle, Observation, compare

SCHEMA = "cobble-timeline-study-v1"
EXTRA = ("dataset", ".json")
MAX_DATASET = 256 * 1024


def checked(spec):
    """Explicit integer days only; do not infer conversions, controls or sources."""
    if type(spec) is not dict or set(spec) != {
        "dataset", "calendar", "start", "split", "stop", "tolerance", "candidate", "controls"
    }:
        raise ValueError("Expected dataset, calendar, start, split, stop, tolerance, candidate and controls")
    if not isinstance(spec["dataset"], str) or not spec["dataset"].endswith(".json"):
        raise ValueError("An existing project JSON dataset is required")
    if not isinstance(spec["calendar"], str) or not spec["calendar"].strip() or len(spec["calendar"]) > 200:
        raise ValueError("Specify the dataset calendar exactly")
    if not all(type(spec[k]) is int for k in ("start", "split", "stop", "tolerance")):
        raise ValueError("Study bounds and tolerance are integers in the dataset's day units")
    if not spec["start"] < spec["split"] < spec["stop"] or not 0 <= spec["tolerance"] <= 366:
        raise ValueError("Invalid study bounds or tolerance")
    if not isinstance(spec["controls"], list) or not 1 <= len(spec["controls"]) <= 8:
        raise ValueError("Supply one to eight predeclared controls")
    for c in [spec["candidate"], *spec["controls"]]:
        if type(c) is not dict or set(c) != {"name", "period", "anchor"}:
            raise ValueError("Cycles need name, positive integer day period and integer day anchor")
        if (not isinstance(c["name"], str) or not c["name"].strip() or len(c["name"]) > 80
                or type(c["period"]) is not int or c["period"] < 1 or type(c["anchor"]) is not int):
            raise ValueError("Invalid cycle")
    return spec


def _dataset(path, binding, calendar):
    data = guard.inspect_spec(guard.exact(path, binding, MAX_DATASET), lambda x: x)
    if type(data) is not dict or set(data) != {"calendar", "observations"} or data["calendar"] != calendar:
        raise ValueError("Dataset calendar must match the reviewed study")
    if not isinstance(data["observations"], list) or not 1 <= len(data["observations"]) <= 256:
        raise ValueError("An explicit bounded list of observations is required")
    if any(type(r) is not dict or set(r) != {"day", "source"} for r in data["observations"]):
        raise ValueError("Each observation needs an exact day and a source")
    return [Observation(**r) for r in data["observations"]]


def validate(root, plan):
    return guard.validate(root, plan, schema=SCHEMA, checked=checked, output_suffix=".json", extra=EXTRA)


def review(root, source, output, exclude=()):
    plan, spec = guard.review(root, source, output, exclude, schema=SCHEMA, checked=checked,
                              output_suffix=".json", extra=EXTRA)
    _, _, path = validate(root, plan)
    rows = _dataset(path, plan["guards"][1], spec["calendar"])
    return plan, dict(spec, dataset_sha256=plan["guards"][1]["expected"],
                      observation_count=len(rows), verifies_history_or_causation=False)


def execute(root, plan):
    spec, output, dataset = validate(root, plan)
    rows = _dataset(dataset, plan["guards"][1], spec["calendar"])
    result = compare(rows, Cycle(**spec["candidate"]), [Cycle(**c) for c in spec["controls"]],
                     **{k: spec[k] for k in ("calendar", "start", "split", "stop", "tolerance")})
    result.update(schema=SCHEMA, dataset=plan["guards"][1]["expected"])
    raw = (json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n").encode()
    digest = guard.publish(raw, output, lambda: validate(root, plan), max_output=4 * 1024 * 1024)
    return dict(status="compared", output=plan["output"], sha256=digest,
                dataset_sha256=result["dataset"], verifies_history_or_causation=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--plan", required=True)
    args = parser.parse_args()
    try:
        result = execute(args.root, json.loads(args.plan))
    except (ValueError, OSError, KeyError, TypeError):
        print(json.dumps(dict(status="blocked", reason="Invalid, changed or unavailable reviewed timeline study")))
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
