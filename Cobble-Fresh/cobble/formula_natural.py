"""Read clear calculator requests without requiring a hand-written JSON file."""
import json
import re

HEADER=re.compile(
    r'''(?ix)^(?:(?:please|could\ you|can\ you)\ )?(?:build|create|make)\ (?:an?\ |the\ )?
        (?:(windows)\ )?(desktop\ calculator(?:\ installer)?|integer\ calculator|integer\ cli|formula\ executable)
        \ (?:called|named)\s+["']?([a-z][a-z0-9_ -]{0,39}?)["']?\s*
        (?:[.!;\n]\s*|\s*[,;]?\s+)(?=inputs?\b)'''
)
RANGE=re.compile(r'(?i)([a-z][a-z0-9_]{0,29})\s*(?:(?:from|is|ranges? from)\s+|[:=]\s*)?'
                 r'([+-]?\d{1,16})\s*(?:to|\.\.|through)\s*([+-]?\d{1,16})')
BODY=re.compile(r'(?is)inputs?\s*:?\s*(.*?)\s*[.;\n]\s*(?:formula|calculate(?: it)? (?:with|using))\s*:?\s*'
                r'(.*?)\s*[.;\n]\s*(?:check|verify|for example|examples?)\s*:?\s*(.*?)\s*[.!]?')
EXAMPLE=re.compile(r'(?i)\(?\s*([+-]?\d{1,16}(?:\s*,\s*[+-]?\d{1,16}){0,5})\s*\)?\s*'
                   r'(?:->|gives?|equals?|should return|=>)\s*([+-]?\d{1,16})')


def natural_formula(request,*,include_packaging=False):
    raw=request.strip()
    match=HEADER.match(raw)
    if not match:
        return None
    body=BODY.fullmatch(raw[match.end():])
    if body is None:
        raise ValueError('Specify the integer input ranges, formula, and at least one input/output example')
    kind=match[2].casefold()
    installer=kind=='desktop calculator installer'
    windows=bool(match[1]) or installer
    desktop=kind.startswith('desktop calculator')
    name=re.sub(r'[- ]+','_',match[3].strip().casefold())
    inputs=[]
    for label in re.split(r'[,;]\s*|\s+and\s+',body[1],flags=re.I):
        rule=RANGE.fullmatch(label.strip())
        if rule is None:
            raise ValueError(f'Input range not understood: {label[:50]}')
        inputs.append({'name':rule[1].casefold(),'min':int(rule[2]),'max':int(rule[3])})
    examples=[]
    for line in re.split(r'\s*;\s*|\s+and\s+',body[3],flags=re.I):
        example=EXAMPLE.fullmatch(line.strip())
        if example is None:
            raise ValueError('An example needs the input values and exact expected answer')
        examples.append({'args':[int(v) for v in example[1].split(',')],'expected':int(example[2])})
    formula=body[2].strip().strip('`').strip()
    specification={'name':name,'inputs':inputs,'formula':formula,'examples':examples}
    form=(json.dumps(specification,ensure_ascii=True,sort_keys=True).encode(),windows,desktop)
    return (*form,installer) if include_packaging else form
