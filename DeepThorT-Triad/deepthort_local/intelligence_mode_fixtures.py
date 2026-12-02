"""Independent fixed native fixtures for the existing intelligence operations.

No project execution, network, installer changes or readiness marker writes.
A successful return is evidence of this fixed fixture only.
"""
import math

MODES=('--verify-refactoring','--unit-conversion','--vector-search','--google-drive-list-plan',
       '--calendar-recurrence','--cron-recurrence','--structural-source','--api-get-cases')

from .intelligence_mode_reasoning_fixtures import PROFILES as REASONING_PROFILES,run_fixture as reasoning_fixture
MODES+=tuple(REASONING_PROFILES)

from .intelligence_mode_logic_fixtures import PROFILES as LOGIC_PROFILES,run_fixture as logic_fixture
MODES+=tuple(LOGIC_PROFILES)

from .intelligence_mode_planning_fixtures import PROFILES as PLANNING_PROFILES,run_fixture as planning_fixture
MODES+=tuple(PLANNING_PROFILES)

from .intelligence_mode_scientific_fixtures import PROFILES as SCIENTIFIC_PROFILES,run_fixture as scientific_fixture
MODES+=tuple(SCIENTIFIC_PROFILES)

from .intelligence_mode_core_fixtures import PROFILES as CORE_PROFILES,run_fixture as core_fixture
MODES+=tuple(CORE_PROFILES)

from .intelligence_mode_probability_fixtures import PROFILES as PROBABILITY_PROFILES,run_fixture as probability_fixture
MODES+=tuple(PROBABILITY_PROFILES)

from .intelligence_mode_platform_fixtures import PROFILES as PLATFORM_PROFILES,run_fixture as platform_fixture
MODES+=tuple(PLATFORM_PROFILES)

def require(condition):
    if not condition:raise RuntimeError('Independent native fixture disagrees with expected result')

def refactoring():
    from .intelligence_refactoring import solve
    source='def compute(x):\n    total = x + 1\n    return len("é") + total  # total\n'
    locations=[{'line':2,'utf8_column':4},
               {'line':3,'utf8_column':len('    return len("é") + '.encode('utf-8'))}]
    expected=source.replace('    total =','    result =').replace('+ total  # total','+ result  # total')
    require(solve(source,'total','result',locations)=={'source':expected,'matched':2})
    crlf=source.replace('\n','\r\n');wanted=expected.replace('\n','\r\n')
    require(solve(crlf,'total','result',locations)=={'source':wanted,'matched':2})

def units():
    from .intelligence_units import solve
    for value,source,target,expected in [('2','km','m',2000),('32','degF','degC',0),
                                          ('1','kWh','J',3600000)]:
        result=solve(value,source,target)
        require(set(result)=={'status','magnitude'} and result['status']=='converted'
                and type(result['magnitude']) in (int,float)
                and math.isclose(result['magnitude'],expected,rel_tol=2e-12,abs_tol=1e-9))
    require(solve('1','kg','m')=={'status':'incompatible_dimensions'})
    require(solve('1','K','delta_degC')=={'status':'incompatible_dimensions'})
    for value,source,target,u,spread in [('32','degF','degC','9',5),('0','degC','K','1/2',0.5),
                                         ('273.15','K','degF','1',1.8),('2','km','m','1/4',250)]:
        result=solve(value,source,target,u)
        require(result['status']=='converted' and math.isclose(result['uncertainty_magnitude'],spread,rel_tol=2e-12,abs_tol=0.0))

def vectors():
    from .intelligence_vector_search import solve,verified_order
    rows=[{'id':'same','vector':[1.,0.]},{'id':'orthogonal','vector':[0.,1.]},
          {'id':'opposite','vector':[-1.,0.]}]
    query=[1.,0.]
    require(verified_order(query,rows,solve(query,rows))==['same','orthogonal','opposite'])

def google():
    from .intelligence_google import solve,checked
    spec={'folder_id':'root','limit':7}
    result=checked(spec,solve(spec))
    require(result.startswith('/files?') and 'pageSize=7' in result)

def calendar():
    from .intelligence_calendar import solve,expected,parse_utc_due
    anchor=parse_utc_due('2024-01-31 08:00')
    leap=parse_utc_due('2024-02-29 08:00')
    march=parse_utc_due('2024-03-31 08:00')
    for after,due in ((anchor,leap),(leap,march)):
        require(solve(anchor,after,1)=={'next_due_utc':due} and expected(anchor,after,1)==due)

def cron():
    from .intelligence_calendar import parse_utc_due
    from .intelligence_cron import solve,expected
    for expr,after,wanted in (
        ('0 8 * * 1-5','2024-02-02 08:00','2024-02-05 08:00'),
        ('*/15 * * * *','2024-02-01 08:00','2024-02-01 08:15')):
        epoch=parse_utc_due(after);due=parse_utc_due(wanted)
        require(solve(expr,epoch)=={'next_due_utc':due} and expected(expr,epoch)==due)

def structural():
    from .intelligence_structural_source import solve,checked
    source='const text = `function fake() {}`;\nfunction real() { return buy(3); }\n'
    result=solve(source,'.js')
    require({'name':'real','kind':'js_function','line':2,'signature':'js_function real'} in result['symbols'])
    require({'name':'buy','line':2} in result['references'])
    require(not any(row['name']=='fake' for row in result['symbols']))
    crlf=source.replace('\n','\r\n')
    require(solve(crlf,'.js')==result and checked(crlf,'.js',result)['parse']=='js_ast_grep')
    imports='import { buy } from "./provider.js";\nconst s = `import "./fake.js"`;\nexport { buy } from "./other.js";\n'
    wanted=[{'path':'./provider.js','line':1},{'path':'./other.js','line':3}]
    for suffix in ('.js','.ts'):
        parsed=solve(imports,suffix)
        require(parsed['module_paths']==wanted)
        require(checked(imports,suffix,parsed)['module_paths']==['./provider.js','./other.js'])
        require(solve(imports.replace('\n','\r\n'),suffix)==parsed)

def api_get():
    from .intelligence_api_contract import generate_reviewed_get_cases,checked_generated_get
    spec={'title':'Project GET verification','version':'1','endpoints':[
        {'path':'/items/{item}','method':'get','id':'item','summary':'Read item','request':[],
         'response':[{'name':'count','type':'integer','required':True}],'status':200}]}
    options={'endpoint':'item','parameters':{'item':['one','two']},'port':18080}
    result=generate_reviewed_get_cases(spec,**options)
    require(checked_generated_get(spec,result=result,**options)==result['spec'])
    require(result['domain_complete'] and result['generated_cases']==2)

def run_fixture(mode):
    if mode in REASONING_PROFILES:return reasoning_fixture(mode)
    if mode in LOGIC_PROFILES:return logic_fixture(mode)
    if mode in PLANNING_PROFILES:return planning_fixture(mode)
    if mode in SCIENTIFIC_PROFILES:return scientific_fixture(mode)
    if mode in CORE_PROFILES:return core_fixture(mode)
    if mode in PROBABILITY_PROFILES:return probability_fixture(mode)
    if mode in PLATFORM_PROFILES:return platform_fixture(mode)
    handlers=dict(zip(MODES,(refactoring,units,vectors,google,calendar,cron,structural,api_get)))
    if mode not in handlers:raise ValueError('Unknown independent native fixture')
    handlers[mode]()
    return {'mode':mode,'status':'passed','fixture_only':True}
