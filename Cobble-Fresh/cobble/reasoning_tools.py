"""Bounded data-only tools shared by local textual roles. No files, shell, or network."""
from fractions import Fraction
import json
import re
from datetime import datetime

PREFIX='COBBLE_TOOL '
RULES={
 'convert_units':(r'\bconvert\b|\bhow many\b.*\b(?:metres|kilometres|miles|hours|seconds|pounds)\b',
                   'value source target'),
 'solve_linear':(r'\blinear system\b|\bcoefficient matrix\b|\bsimultaneous equations\b','matrix rhs'),
 'dependency_order':(r'\bdependency (?:order|graph)\b|\btopological\b','nodes edges'),
 'calendar_occurrence':(r'\brecurrence\b|\bcalendar occurrence\b','anchor cadence index'),
}
UNITS={
 'mm':('length',Fraction(1,1000)),'cm':('length',Fraction(1,100)),
 'm':('length',Fraction(1)),'km':('length',Fraction(1000)),
 'in':('length',Fraction(254,10000)),'ft':('length',Fraction(3048,10000)),
 'mi':('length',Fraction(1609344,1000)),
 'g':('mass',Fraction(1,1000)),'kg':('mass',Fraction(1)),
 'lb':('mass',Fraction(45359237,100000000)),'oz':('mass',Fraction(45359237,1600000000)),
 's':('time',Fraction(1)),'min':('time',Fraction(60)),'h':('time',Fraction(3600)),
}
NAME=re.compile(r'[a-zA-Z0-9][a-zA-Z0-9 _-]{0,39}\Z')
NUMBER=re.compile(r'[+-]?(?:[0-9]{1,13}(?:\.[0-9]{1,10})?|\.[0-9]{1,10})(?:/[0-9]{1,13})?\Z')


def number(value):
    if type(value) not in (str,int,float) or not NUMBER.fullmatch(str(value)):
        raise ValueError('Expected a bounded decimal or rational value')
    out=Fraction(str(value))
    if abs(out)>10**12:
        raise ValueError('Numeric input is too large')
    return out


def numeric(value):
    return {'exact':str(value),'decimal':format(float(value),'.12g')}


def convert_units(value,source,target):
    v=number(value)
    if type(source) is not str or type(target) is not str:
        raise ValueError('Use exact unit abbreviations')
    source,target=source.casefold(),target.casefold()
    if source in ('c','f','k') and target in ('c','f','k'):
        c=(v-32)*Fraction(5,9) if source=='f' else v-Fraction(27315,100) if source=='k' else v
        if c<-Fraction(27315,100):
            raise ValueError('Temperature is below absolute zero')
        result=c*Fraction(9,5)+32 if target=='f' else c+Fraction(27315,100) if target=='k' else c
    else:
        if source not in UNITS or target not in UNITS or UNITS[source][0]!=UNITS[target][0]:
            raise ValueError('The supplied units do not have a supported common dimension')
        result=v*UNITS[source][1]/UNITS[target][1]
    return {'input':str(v),'source':source,'target':target,**numeric(result)}


def solve_linear(matrix,rhs):
    if (type(matrix) is not list or not 1<=len(matrix)<=6 or type(rhs) is not list or
            len(matrix)!=len(rhs) or any(type(row) is not list or len(row)!=len(matrix) for row in matrix)):
        raise ValueError('Use a square coefficient matrix up to six variables and a matching right side')
    a=[[number(x) for x in row]+[number(b)] for row,b in zip(matrix,rhs)]
    n=len(a)
    for col in range(n):
        pivot=next((i for i in range(col,n) if a[i][col]),None)
        if pivot is None:
            raise ValueError('This coefficient matrix does not have a unique solution')
        a[col],a[pivot]=a[pivot],a[col]
        coefficient=a[col][col]
        a[col]=[entry/coefficient for entry in a[col]]
        for i in range(n):
            if i!=col and (factor:=a[i][col]):
                a[i]=[x-factor*y for x,y in zip(a[i],a[col])]
    answer=[row[-1] for row in a]
    if any(sum(number(x)*y for x,y in zip(row,answer))!=number(b) for row,b in zip(matrix,rhs)):
        raise RuntimeError('Linear result failed independent substitution')
    return {'solution':[numeric(x) for x in answer],'verified_by_substitution':True}


def dependency_order(nodes,edges):
    if (type(nodes) is not list or not 1<=len(nodes)<=40 or
            any(type(x) is not str or not NAME.fullmatch(x) for x in nodes) or
            len(set(nodes))!=len(nodes) or type(edges) is not list or len(edges)>120):
        raise ValueError('Use distinct short node names and at most 120 explicit edges')
    dependencies={node:set() for node in nodes}
    for edge in edges:
        if (type(edge) is not list or len(edge)!=2 or
                any(type(x) is not str or x not in dependencies for x in edge)):
            raise ValueError('An edge must be [prerequisite, dependant] using named nodes')
        dependencies[edge[1]].add(edge[0])
    observed=[]
    remaining=set(nodes)
    while remaining:
        ready=next((n for n in nodes if n in remaining and not (dependencies[n]&remaining)),None)
        if ready is None:
            return {'acyclic':False,'blocked_nodes':[n for n in nodes if n in remaining]}
        remaining.remove(ready)
        observed.append(ready)
    return {'acyclic':True,'order':observed}


def calendar_occurrence(anchor,cadence,index):
    if (type(anchor) is not str or len(anchor)>45 or type(cadence) is not str or
            cadence not in ('day','week','month') or type(index) is not int or not 0<=index<=1000):
        raise ValueError('A dated timezone-aware anchor, cadence, and bounded ordinal are required')
    base=datetime.fromisoformat(anchor)
    if base.utcoffset() is None:
        raise ValueError('The recurrence timezone is required')
    from .scheduled import occurrence
    return {'occurrence':occurrence(base,cadence,index).isoformat(),'ordinal':index}


HANDLERS={'convert_units':convert_units,'solve_linear':solve_linear,
          'dependency_order':dependency_order,'calendar_occurrence':calendar_occurrence}


def offered(text):
    return tuple(k for k,(rule,_) in RULES.items() if re.search(rule,text[:6000],re.I))


def guidance(options):
    detail='; '.join(f'{name}({RULES[name][1]})' for name in options)
    return ('\nOptional local evidence tools: '+detail+'. To run one, output exactly '+PREFIX+
            '{"tool":"name","input":{...}}. Use only values from the current request. Otherwise answer normally.')


def parse_request(raw,options):
    if len(raw)>2400 or not raw.strip().startswith(PREFIX):
        raise ValueError('The tool request was not valid')
    from .formula_build import unique_mapping
    value=json.loads(raw.strip()[len(PREFIX):],object_pairs_hook=unique_mapping)
    if type(value) is not dict or set(value)!={'tool','input'} or type(value['tool']) is not str:
        raise ValueError('The tool request needs a name and data')
    name=value['tool']
    if name not in options:
        raise ValueError('That local reasoning tool was not offered')
    data=value['input']
    if type(data) is not dict or set(data)!=set(RULES[name][1].split()):
        raise ValueError('The local reasoning input fields did not match')
    return {'tool':name,'result':HANDLERS[name](**data)}


def explicit_evidence(text,options):
    """Skip a model tool round-trip when the owner supplied exact literal inputs."""
    if len(text)>6000:
        return None
    def array(label):
        matched=re.search(r'\b'+label+r'\s*[:=]?\s*(?=\[)',text,re.I)
        if matched is None:
            raise ValueError('No explicit list')
        return json.JSONDecoder().raw_decode(text[matched.end():])[0]
    try:
        if 'convert_units' in options:
            match=re.search(r'\bconvert\s+(?:exactly\s+)?([+-]?[0-9.]{1,24})\s+([a-z]+)(?:\s*\([^)]{1,40}\))?\s+to\s+([a-z]+)\b',text,re.I)
            if match:
                aliases={'miles':'mi','mile':'mi','kilometres':'km','kilometers':'km','metres':'m','meters':'m',
                         'seconds':'s','minutes':'min','hours':'h','pounds':'lb','inches':'in','feet':'ft',
                         'celsius':'c','fahrenheit':'f','kelvin':'k'}
                a,b=(aliases.get(unit.lower(),unit.lower()) for unit in match.groups()[1:])
                return {'tool':'convert_units','result':convert_units(match[1],a,b)}
        if 'solve_linear' in options:
            return {'tool':'solve_linear','result':solve_linear(array(r'(?:coefficient )?matrix'),array(r'(?:rhs|right-hand side)'))}
        if 'dependency_order' in options:
            return {'tool':'dependency_order','result':dependency_order(array('nodes'),array('edges'))}
    except (ValueError,ZeroDivisionError,RuntimeError,OverflowError):
        pass
    return None
