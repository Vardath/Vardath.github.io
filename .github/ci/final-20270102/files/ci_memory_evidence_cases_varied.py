"""Synthetic, lane-isolated role evidence; does not pretend to start the worker pool."""
from __future__ import annotations

import json

from deepthort_local.structured_source import strict_json

CASES={
    'active':('memory-native-varied','harbor',[
        {'id':'T5','observation':'A current job will create a map legend.'},
        {'id':'V8','observation':'The harbor survey has three depths remaining.'},
    ]),
    'long_term':('observer-native-varied','alloy',[
        {'id':'M4','observation':'A finished draft described three kinds of lantern.'},
        {'id':'E9','observation':'The accepted alloy recipe combines copper and tin.'},
    ]),
}


def statement(lane):
    session,query,rows=CASES[lane]
    data={'query':query,'records':rows}
    prompt=('Rank the records by relevance to the recall query. Use only the already scoped '
            'records. Return JSON only with an order array of record IDs, most relevant first. '
            'Do not alter or write memories.\n\nScoped recall input:\n```json\n'+json.dumps(data)+'\n```')
    return session,prompt,data


def check(lane,mode,data,tool_result,answer):
    _,_,expected=statement(lane)
    if mode!='--rank-recall' or data!=expected:
        raise ValueError('Memory did not rank only the observed records for its requested lane')
    order=[r['id'] for r in reversed(expected['records'])]
    if tool_result.get('order')!=order:
        raise ValueError('Pinned ranking library returned an unexpected order')
    decoded=strict_json(answer)
    if decoded!={'order':order}:
        raise ValueError('Native memory model did not use the verified scoped ordering')
    return order
