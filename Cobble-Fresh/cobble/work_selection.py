"""Let a plain model select from actual implementable next steps; scope is not delegated."""
from dataclasses import dataclass
import json
import re

from .requirements_graph import validate_graph


@dataclass(frozen=True)
class Option:
    identifier:str
    gate:str
    description:str
    blocked_by:tuple[str,...]=()


def allowed_steps(gate,options,available):
    if gate not in validate_graph():
        raise ValueError('Unrecognized original requirement gate')
    allowed=tuple(o for o in options if o.gate==gate and set(o.blocked_by)<=set(available))
    ids=tuple(option.identifier for option in allowed)
    if len(set(ids))!=len(ids) or any(not re.fullmatch(r'[a-z][a-z0-9_]{2,50}',x) for x in ids):
        raise ValueError('Ambiguous or invalid step key')
    return allowed


def choose_that_exists(raw,options):
    text=raw.split('</think>')[-1].strip()
    fence=re.fullmatch(r'```(?:json)?\s*(.*?)\s*```',text,re.S|re.I)
    obj=json.loads(fence[1] if fence else text)
    if type(obj) is not dict or set(obj)!=set(('next_step',)):
        raise ValueError('Response is not a scoped step selection')
    match=tuple(o for o in options if o.identifier==obj['next_step'])
    if len(match)!=1:
        raise ValueError('Selected step is not available with current evidence')
    return match[0]
