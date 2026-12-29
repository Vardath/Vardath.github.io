"""Prepared independent reasoning fixtures; only fixed typed inputs.

No production dispatch changes. Merge profiles into existing registries only
after earlier native verification. These are not model-quality evidence.
"""
def paths(*names):
    return tuple('deepthort_local/'+name+'.py' for name in names)

PROFILES={
    '--unification':(('logical-unification','multipledispatch','toolz'),paths('intelligence_unification')),
    '--boolean-constraints':(('python-sat','six','z3-solver'),paths('intelligence_sat')),
    '--relational-query':(('miniKanren','cons','etuples','logical-unification','multipledispatch','toolz','typing-extensions'),paths('intelligence_relational','intelligence_unification')),
    '--datalog-query':(('pyDatalog',),paths('intelligence_datalog','intelligence_relational','intelligence_unification')),
    '--parse-schedule-time':(('dateparser','pytz','tzlocal','tzdata','regex','python-dateutil'),paths('intelligence_temporal','intelligence_calendar')),
    '--resource-simulation':(('simpy',),paths('intelligence_simulation','intelligence_relational','intelligence_unification')),
}

def require(condition):
    if not condition:raise RuntimeError('Independent reasoning fixture disagrees with expected result')

def unification():
    from .intelligence_unification import bind,expected
    pattern=[['owns',{'var':'owner'},'ship'],['commands',{'var':'owner'},{'var':'fleet'}]]
    ground=[['owns','player','ship'],['commands','player',['A','B']]]
    require(bind(pattern,ground)==expected(pattern,ground)=={'status':'matched','bindings':{'owner':'player','fleet':['A','B']}})
    wrong=[ground[0],['commands','other',['A','B']]]
    require(bind(pattern,wrong)==expected(pattern,wrong)=={'status':'no_match','bindings':{}})

def boolean():
    from .intelligence_sat import solve,checked_result
    def lit(atom,negated=False):return {'atom':atom,'negated':negated}
    for clauses,status in (([[lit('A')],[lit('A',True),lit('B')]],'entailed'),
                           ([], 'contingent'),([[lit('A')],[lit('A',True)]],'inconsistent'),
                           ([[lit('B',True)]],'negation_entailed')):
        spec={'variables':['A','B'],'clauses':clauses,'query':'B'}
        require(checked_result(**spec,result=solve(**spec))['status']==status)

def relational():
    from .intelligence_relational import solve,expected
    query={'relations':{'owns':[['Alice','ship'],['Bob','station']],'located':[['ship','sector'],['station','other']]},
           'goals':[{'relation':'owns','terms':[{'var':'owner'},{'var':'asset'}]},
                    {'relation':'located','terms':[{'var':'asset'},'sector']}],
           'select':['owner','asset']}
    require(solve(**query)==expected(**query)=={'columns':['owner','asset'],'rows':[['Alice','ship']]})
    empty=dict(query,relations=dict(query['relations'],located=[]))
    require(solve(**empty)==expected(**empty)=={'columns':['owner','asset'],'rows':[]})

def datalog():
    from .intelligence_datalog import solve,expected
    def atom(relation,*terms):return {'relation':relation,'terms':list(terms)}
    x,y,z=({'var':name} for name in ('x','y','z'))
    spec={'relations':{'edge':{'arity':2,'facts':[['A','B'],['B','C'],['C','D']]},
                       'reach':{'arity':2,'facts':[]},'empty':{'arity':2,'facts':[]}},
          'rules':[{'head':atom('reach',x,y),'body':[atom('edge',x,y)]},
                   {'head':atom('reach',x,z),'body':[atom('reach',x,y),atom('edge',y,z)]}],
          'query':'reach'}
    wanted={'rows':[['A','B'],['A','C'],['A','D'],['B','C'],['B','D'],['C','D']]}
    require(expected(**spec)==wanted)
    require(solve(**spec)==dict(wanted,independent_closure_checked=True))
    require(solve(**dict(spec,query='empty'))=={'rows':[],'independent_closure_checked':True})

def temporal():
    from .intelligence_temporal import solve,checked
    from .intelligence_calendar import parse_utc_due
    base=parse_utc_due('2026-12-01 00:00')
    for phrase,zone,wanted in (('in 2 hours','UTC','2026-12-01 02:00'),
                                ('tomorrow at 9 AM','Australia/Brisbane','2026-12-01 23:00')):
        result=solve(phrase,base,zone)
        require(result['due_utc']==parse_utc_due(wanted) and checked(phrase,base,zone,result)==result)
    for phrase,zone in (('03/04/2027','UTC'),('2027-03-14 02:30','America/New_York'),
                        ('2027-11-07 01:30','America/New_York')):
        try:solve(phrase,base,zone)
        except ValueError:pass
        else:raise RuntimeError('Ambiguous fixture date was accepted')

def simulation():
    from .intelligence_simulation import solve,expected
    jobs=[{'name':'A','arrival':0,'duration':4},{'name':'B','arrival':1,'duration':2},
          {'name':'C','arrival':1,'duration':3}]
    for capacity,finish,wait in ((1,9,8),(2,6,2)):
        result=solve(capacity,jobs)
        require(result==expected(capacity,jobs) and result['finish']==finish and result['total_wait']==wait)
    require(solve(4,[])=={'jobs':[],'finish':0,'total_wait':0})

def run_fixture(mode):
    handlers=dict(zip(PROFILES,(unification,boolean,relational,datalog,temporal,simulation)))
    if mode not in handlers:raise ValueError('Unknown prepared reasoning profile')
    handlers[mode]()
    return {'mode':mode,'status':'passed','fixture_only':True}
