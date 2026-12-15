"""Synthetic, lane-isolated role evidence; does not pretend to start the worker pool."""
from __future__ import annotations

from deepthort_local.structured_source import strict_json

CASES={
    'active':('memory-native-proof','glossary',[
        {'id':'D3','observation':'The current job will create a separate preview image.'},
        {'id':'A7','observation':'The glossary needs two more verified definitions.'},
    ]),
    'long_term':('observer-native-proof','layout',[
        {'id':'X4','observation':'A completed experiment compared two animation timings.'},
        {'id':'L2','observation':'The accepted print layout uses a larger page margin.'},
    ]),
}


def statement(lane):
    session,query,rows=CASES[lane]
    fragments=' '.join(row['id']+': '+row['observation'] for row in rows)
    prompt=(f'Rank the records against the recall query "{query}". Use only these two '
            f'already scoped records. {fragments} Return only JSON with the key "order": '
            'an array of the two record IDs, most relevant first. Do not alter or write memories.')
    return session,prompt,{'query':query,'records':rows}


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
