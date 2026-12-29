"""Reviewed alternative scene drafts. Produces a proposal, never edits canon."""
import argparse
from difflib import SequenceMatcher
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deepthort_local import typed_project_tool as guard

SCHEMA = "cobble-scene-options-v1"
EXTRA = ("canon", ".json")


def checked(spec):
    return checked_shape(spec)


def metadata_echo_fields(option):
    """Reject literal authoring metadata masquerading as narrative, not style itself."""
    words=lambda v:re.findall(r"[^\W_]+",v.casefold())
    prose=" ".join(words(option["prose"]))
    return [key for key in ("voice","viewpoint") if len(words(option[key]))>=5
            and contains_literal(prose," ".join(words(option[key])))]


def checked_shape(spec,*,allow_metadata_echo=False):
    """Canon must be a user-selected project JSON file. Submit exactly two contrasting original drafts.
    Each option: angle, voice, viewpoint, prose (one short scene), facts (map of cited ID to exact known
    value). Use a distinct voice and plot choice in each. Do not invent cited facts. If the given
    attachment doesn't provide any known facts, request the approved canon JSON before drafting.
    """
    def bounded(v, n):
        return type(v) is str and bool(v.strip()) and len(v) <= n
    if type(spec) is not dict or set(spec) != {"canon", "options"} or not bounded(spec["canon"], 300):
        raise ValueError("Supply a canon JSON path and two draft options")
    rows = spec["options"]
    if type(rows) is not list or len(rows) != 2:
        raise ValueError("Supply exactly two draft options")
    for row in rows:
        if type(row) is not dict or set(row) != {"angle", "voice", "viewpoint", "prose", "facts"}:
            raise ValueError("Each option needs its angle, voice, viewpoint, prose and fact citations")
        if not all(bounded(row[k], 1100 if k == "prose" else 120) for k in ("angle","voice","viewpoint","prose")):
            raise ValueError("Scene fields must be nonempty and bounded")
        fs = row["facts"]
        if type(fs) is not dict or not 1 <= len(fs) <= 8:
            raise ValueError("Cite one to eight known facts per draft")
        if any(not bounded(k, 80) or not bounded(v, 300) for k, v in fs.items()):
            raise ValueError("Invalid citation")
        if set(fs)&{'scope-branch','scope-year'}:
            raise ValueError("Canon projection scope metadata is not a story fact")
    def normalized(v):
        return re.sub(r"[\W_]+", "", v.casefold())
    if any(normalized(rows[0][k]) == normalized(rows[1][k]) for k in ("angle", "voice", "prose")):
        raise ValueError("Alternatives must differ in angle, voice and prose")
    # Reject near copies, not shared setting or common names. This is a
    # conservative structural check, never evidence of literary merit.
    prose_words=[re.findall(r"[^\W_]+",row["prose"].casefold()) for row in rows]
    if min(map(len,prose_words))>=12 and SequenceMatcher(
            None,*prose_words,autojunk=False).ratio()>=0.92:
        raise ValueError("Alternatives are near copies; draft contrasting prose")
    if not allow_metadata_echo and any(metadata_echo_fields(row) for row in rows):
        raise ValueError("Scene prose repeats authoring voice/viewpoint metadata instead of enacting the story")
    return spec


def contains_literal(text, value):
    """Conservative word/phrase check, not semantic entailment."""
    return re.search(r'(?<!\w)' + re.escape(value.casefold()) + r'(?!\w)',
                     text.casefold()) is not None


def missing_literal_values(option,*,direct_assertion=False):
    """Exact prose constraints may require an actual present-scene description."""
    from .canon_audit import literal_predicate_choices
    missing={}
    for key,value in option["facts"].items():
        if not contains_literal(option["prose"],value):
            missing[key]=value;continue
        if direct_assertion and re.fullmatch(r'[\w-]+',key) and len(value.split())<=2:
            candidates=literal_predicate_choices(option["prose"],key)
            if not any(c['value'].casefold()==value.casefold() for c in candidates):
                missing[key]=value
    return missing



def validate(root, plan):
    return guard.validate(root, plan, schema=SCHEMA, checked=checked, output_suffix=".json", extra=EXTRA)


def verified(root, plan):
    spec, output, source = validate(root, plan)
    data = guard.inspect_spec(guard.exact(source, plan["guards"][1], 32 * 1024), lambda x: x)
    if type(data) is not dict or set(data) != {"facts"} or type(data["facts"]) is not dict:
        raise ValueError("Expected project canon with a facts map")
    for draft in spec["options"]:
        if any(data["facts"].get(k) != value for k, value in draft["facts"].items()):
            raise ValueError("A draft cites an unknown or conflicting canon fact")
    return spec, output


def review(root, source, output, exclude=()):
    plan, spec = guard.review(root, source, output, exclude, schema=SCHEMA, checked=checked,
                              output_suffix=".json", extra=EXTRA)
    verified(root, plan)
    return plan, dict(spec, draft_only=True, cited_facts_checked=True, prose_reconciled=False)


def execute(root, plan):
    spec, output = verified(root, plan)
    result = dict(schema=SCHEMA, options=spec["options"], canon_sha256=plan["guards"][1]["expected"],
                  draft_only=True, canon_changed=False, prose_reconciled=False)
    raw = (json.dumps(result, ensure_ascii=False, sort_keys=True) + "\n").encode()
    sha = guard.publish(raw, output, lambda: verified(root, plan), max_output=32 * 1024)
    return dict(status="drafted", output=plan["output"], sha256=sha, canon_changed=False)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", required=True)
    p.add_argument("--plan", required=True)
    args = p.parse_args()
    try:
        result = execute(args.root, json.loads(args.plan))
    except (OSError, ValueError, KeyError, TypeError):
        print(json.dumps({"status":"blocked", "reason":"Reviewed scene input is unavailable or inconsistent"}))
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
