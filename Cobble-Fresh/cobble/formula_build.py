"""Build independent integer command-line tools from checked project specifications.

Only the documented formula language is compiled. This path never executes arbitrary source
or treats model output as authorization.
"""
from .work_receipt import Submitted
from concurrent.futures import ThreadPoolExecutor
import ast
from dataclasses import dataclass
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread

from .artifact_pipeline import (CommandCase, build_reviewed_c, cross_compile_reviewed_windows,
                                native_binary_name, executable_observation)

MAX=10**15
IDENTIFIER=re.compile(r'[a-z][a-z0-9_]{0,29}')
FILE=re.compile(r'(?i)(?:please )?(?:build|make|create) (?:an? |the )?(?:windows )?(?:integer calculator|integer cli|formula executable) from ["\']?([a-z0-9][a-z0-9_. -]{0,68}\.json)["\']?[.!]?')
DESKTOP=re.compile(r'''(?ix)(?:please\ )?(?:build|make|create)\ (?:a\ |the\ )?(?:windows\ )?desktop\ calculator\ from\ ["']?([a-z0-9][a-z0-9_. -]{0,68}\.json)["']?[.!]?''')
DESKTOP_INSTALL=re.compile(DESKTOP.pattern.replace(r'desktop\ calculator',r'desktop\ calculator\ installer'))
WIN_NAMES={'con','prn','nul','aux',*(f'com{i}' for i in range(1,10)),*(f'lpt{i}' for i in range(1,10))}


@dataclass(frozen=True)
class Expr:
    code:str
    bounds:tuple[int,int]
    fn:object


def expression(source,variables):
    if not isinstance(source,str) or not 1<=len(source)<=1500:
        raise ValueError('Formula must be a short expression')
    try:
        tree=ast.parse(source,mode='eval')
    except (SyntaxError,RecursionError) as e:
        raise ValueError('Formula is not valid') from e
    if sum(1 for _ in ast.walk(tree))>80:
        raise ValueError('Formula is too complex for this calculator')
    cmp={ast.Lt:('<',lambda x,y:x<y),ast.LtE:('<=',lambda x,y:x<=y),
         ast.Gt:('>',lambda x,y:x>y),ast.GtE:('>=',lambda x,y:x>=y),
         ast.Eq:('==',lambda x,y:x==y),ast.NotEq:('!=',lambda x,y:x!=y)}
    def item(n):
        if isinstance(n,ast.Name) and n.id in variables:
            i,lo,hi=variables[n.id]
            return Expr(f'v{i}',(lo,hi),lambda a:a[i])
        if isinstance(n,ast.Constant) and type(n.value) is int and abs(n.value)<=MAX:
            return Expr(f'{n.value}LL',(n.value,n.value),lambda a:n.value)
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,ast.USub):
            x=item(n.operand)
            return Expr(f'(-{x.code})',(-x.bounds[1],-x.bounds[0]),lambda a:-x.fn(a))
        if isinstance(n,ast.BinOp) and type(n.op) in (ast.Add,ast.Sub,ast.Mult):
            x,y=item(n.left),item(n.right)
            op,f={ast.Add:('+',lambda a,b:a+b),ast.Sub:('-',lambda a,b:a-b),ast.Mult:('*',lambda a,b:a*b)}[type(n.op)]
            vals=tuple(f(a,b) for a in x.bounds for b in y.bounds)
            if any(abs(v)>MAX for v in vals):
                raise ValueError('Formula can exceed the safe integer range for declared inputs')
            return Expr(f'({x.code}{op}{y.code})',(min(vals),max(vals)),lambda a:f(x.fn(a),y.fn(a)))
        if isinstance(n,ast.Compare) and len(n.ops)==1 and type(n.ops[0]) in cmp:
            x,y=item(n.left),item(n.comparators[0])
            op,f=cmp[type(n.ops[0])]
            return Expr(f'({x.code}{op}{y.code})',(0,1),lambda a:int(f(x.fn(a),y.fn(a))))
        if isinstance(n,ast.IfExp):
            c,x,y=item(n.test),item(n.body),item(n.orelse)
            return Expr(f'({c.code}?{x.code}:{y.code})',(min(x.bounds[0],y.bounds[0]),max(x.bounds[1],y.bounds[1])),
                        lambda a:x.fn(a) if c.fn(a) else y.fn(a))
        raise ValueError('Only declared inputs, integers, +, -, *, comparisons and conditional expressions are supported')
    return item(tree.body)


def unique_mapping(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON key')
        result[key]=value
    return result


def compile_spec(data):
    if len(data)>65536:
        raise ValueError('Calculator specification is too large')
    request=json.loads(data,object_pairs_hook=unique_mapping)
    if type(request) is not dict or set(request)!={'name','inputs','formula','examples'}:
        raise ValueError('Calculator JSON needs name, inputs, formula, and examples')
    name=request['name']
    if not isinstance(name,str) or not IDENTIFIER.fullmatch(name) or name in WIN_NAMES:
        raise ValueError('Use a lowercase local program name')
    entries=request['inputs']
    if type(entries) is not list or not 1<=len(entries)<=6:
        raise ValueError('Declare between one and six integer inputs')
    variables={}
    for i,row in enumerate(entries):
        if type(row) is not dict or set(row)!={'name','min','max'}:
            raise ValueError('Each input needs name, min and max')
        k,lo,hi=row['name'],row['min'],row['max']
        if (not isinstance(k,str) or not IDENTIFIER.fullmatch(k) or k in variables or
                type(lo) is not int or type(hi) is not int or not -MAX<=lo<=hi<=MAX):
            raise ValueError('Input names and integer ranges must be explicit and unique')
        variables[k]=(i,lo,hi)
    expr=expression(request['formula'],variables)
    examples=request['examples']
    if type(examples) is not list or not 1<=len(examples)<=100:
        raise ValueError('Supply at least one independent expected input/output example')
    checks={}
    def check_inputs(vals):
        return (type(vals) is list and len(vals)==len(entries) and all(
            type(v) is int and row['min']<=v<=row['max'] for v,row in zip(vals,entries)))
    for row in examples:
        if type(row) is not dict or set(row)!={'args','expected'} or not check_inputs(row['args']) or type(row['expected']) is not int:
            raise ValueError('Invalid acceptance example')
        if expr.fn(row['args'])!=row['expected']:
            raise ValueError(f'Acceptance example disagrees with formula for {row["args"]}')
        checks[tuple(row['args'])]=row['expected']
    for values in product(*(tuple(dict.fromkeys((row['min'],row['max']))) for row in entries)):
        checks.setdefault(values,expr.fn(values))
    cases=[CommandCase(tuple(map(str,values)),f'{answer}\n') for values,answer in checks.items()]
    bounds=[row['min'] for row in entries]
    cases.extend([CommandCase((),'',2,'Invalid input'),
                  CommandCase(('invalid',*map(str,bounds[1:])),'',2,'Invalid input'),
                  CommandCase((str(bounds[0]-1),*map(str,bounds[1:])),'',2,'Invalid input')])
    reads='\n'.join(f' long long v{i}; if (!parse(argv[{i+1}], {lo}LL, {hi}LL, &v{i})) return fail();'
                     for i,lo,hi in variables.values())
    source=(
        '#include <stdio.h>\n#include <stdlib.h>\n#include <errno.h>\n'
        'static int fail(void){fputs("Invalid input\\n", stderr);return 2;}\n'
        'static int parse(const char* s,long long lo,long long hi,long long* out){'
        'char* e;errno=0;long long n=strtoll(s,&e,10);'
        'if(errno||e==s||*e||n<lo||n>hi)return 0;*out=n;return 1;}\n'
        f'int main(int argc,char** argv){{if(argc!={len(entries)+1})return fail();\n{reads}\n'
        f'printf("%lld\\n",(long long)({expr.code})); return 0;}}\n')
    return name,source,tuple(cases)


class FormulaWorker:
    def __init__(self,store,project,chat,root,compiler,cross=None,nsis=None):
        self.store,self.project,self.chat=store,project,chat
        self.root=Path(root).resolve(strict=True)
        self.compiler,self.cross,self.nsis=compiler,cross,nsis
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='cobble-formula')

    def enqueue(self,request,*,bundle_parent=None,expected_source=None):
        from .formula_natural import natural_formula
        stripped=request.strip()
        installer=bool(DESKTOP_INSTALL.fullmatch(stripped))
        desktop=installer or bool(DESKTOP.fullmatch(stripped))
        match=DESKTOP_INSTALL.fullmatch(stripped) or DESKTOP.fullmatch(stripped) or FILE.fullmatch(stripped)
        windows=bool(re.match(r'(?i)(?:please )?(?:build|make|create) (?:an? |the )?windows ',stripped))
        try:
            if match:
                path=self.root/match[1]
                if not path.is_file() or path.is_symlink():
                    raise ValueError('Specification must be a real file in the selected folder')
                with path.open('rb') as f:
                    raw=f.read(65537)
            else:
                exact=natural_formula(stripped,include_packaging=True)
                if exact is None:
                    return None
                raw,windows,desktop,installer=exact
            if expected_source is not None and sha256(raw).hexdigest()!=expected_source:
                raise ValueError('The calculator specification changed after the bundle review')
            name,source,cases=self._inputs(raw,desktop)
            if installer:
                from .tool_installer import configured_nsis
                if configured_nsis(self.nsis) is None:
                    raise ValueError('No trusted Windows NSIS compiler is configured for the installer')
            if windows and sys.platform!='win32' and not self.cross:
                raise ValueError('No Windows target compiler is configured')
            if not Path(self.compiler).is_file():
                raise ValueError('No local compiler is configured')
            if (self.root/name).exists() or (self.root/name).is_symlink():
                raise ValueError('Output program folder already exists')
        except (ValueError,OSError,UnicodeError) as error:
            return f'I did not queue this build. {error}.'
        try:
            token=self.store.register_work(self.project,self.chat,request,5 if installer else 4 if desktop else 3,
                                           formula_input=raw,bundle_parent=bundle_parent,
                                           installer_path=f'{name}/{name}-Setup.exe' if installer else None)
        except ValueError as error:
            return f'I did not queue this build. {error}.'
        self.pool.submit(self.run,token,name,raw,source,cases,windows,desktop,installer)
        return Submitted(f'Job #{token} is checking the specification for {name}; ask for status while it builds.',token)

    def _inputs(self,raw,desktop):
        if desktop:
            if sys.platform!='win32':
                raise ValueError('I can verify a native desktop window only on Windows')
            from .formula_desktop import compile_desktop_form
            name,cli,ui,cases=compile_desktop_form(raw)
            return name,{'main.c':cli,'form.c':ui},cases
        name,source,cases=compile_spec(raw)
        return name,{'main.c':source},cases

    def _resume_inputs(self,token,*,states=('interrupted',)):
        order=self.store.formula_order(self.project,self.chat,token)
        if not order or order['state'] not in states or order['saved'] or not Path(self.compiler).is_file():
            return None
        request=order['original'].strip()
        installer=bool(DESKTOP_INSTALL.fullmatch(request))
        desktop=installer or bool(DESKTOP.fullmatch(request))
        windows=bool(re.match(r'(?i)(?:please )?(?:build|make|create) (?:an? |the )?windows ',request))
        raw=order['input_bytes']
        try:
            if not desktop and not FILE.fullmatch(request):
                from .formula_natural import natural_formula
                requested=natural_formula(request,include_packaging=True)
                if requested is None or requested[0]!=raw:
                    return None
                _,windows,desktop,installer=requested
            if windows and sys.platform!='win32' and not self.cross:
                return None
            name,source,cases=self._inputs(raw,desktop)
            if installer:
                from .tool_installer import configured_nsis
                if configured_nsis(self.nsis) is None:
                    return None
        except (ValueError,OSError,UnicodeError):
            return None
        target=self.root/name
        if target.exists() or target.is_symlink():
            return None
        return name,raw,source,cases,windows,desktop,installer

    def can_continue(self,token):
        return self._resume_inputs(token) is not None

    def continue_job(self,token):
        inputs=self._resume_inputs(token)
        if inputs is None or not self.store.resolve_interruption(self.project,self.chat,token,proceed=True):
            return False
        self.pool.submit(self.run,token,*inputs)
        return True

    def start_existing_queued(self,token):
        selected=self._resume_inputs(token,states=('queued',))
        if selected is None:
            return False
        self.pool.submit(self.run,token,*selected)
        return True

    def run(self,token,name,raw,sources,cases,windows,desktop=False,installer=False):
        lease=self.store.claim_work(token)
        if not lease:
            return
        halted=Event()
        def renew():
            while not halted.wait(20):
                if not self.store.heartbeat(token,lease):
                    return
        worker=Thread(target=renew,daemon=True)
        worker.start()
        saved=0
        try:
            with TemporaryDirectory(prefix='.formula-build-',dir=self.root) as folder:
                stage=Path(folder)
                proof={}
                for path,content in sources.items():
                    data=content.encode()
                    (stage/path).write_bytes(data)
                    proof[path]=sha256(data).hexdigest()
                self.store.progress(token,'running','running',
                    'Specification validated; compiling and running executable tests.',0,lease=lease)
                native=build_reviewed_c(stage,tuple(sources),native_binary_name(name),cases,
                                       provenance=proof,cc=self.compiler,windows_form=desktop)
                cross=windows and sys.platform!='win32'
                final=(cross_compile_reviewed_windows(stage,tuple(sources),name+'.exe',provenance=proof,zig=self.cross)
                        if cross else native)
                extras=()
                if installer:
                    from .tool_installer import build_checked_installer
                    self.store.progress(token,'running','running',
                        'The desktop program passed, so Cobble is building and reopening its installer.',0,lease=lease)
                    probe=next((criterion for criterion in cases if criterion.arguments[0]=='--gui-smoke'),None)
                    setup=build_checked_installer(stage,name,final.binary,probe,self.nsis,final.sha256)
                    extras=((setup.name,setup.read_bytes()),)
                if not self.store.heartbeat(token,lease):
                    return
                def publish():
                    nonlocal saved
                    output=self.root/name
                    output.mkdir()
                    for filename,data in (('specification.json',raw),*((p,s.encode()) for p,s in sources.items()),(final.binary.name,final.binary.read_bytes()),*extras):
                        target=output/filename
                        with target.open('xb') as f:
                            f.write(data)
                        if target.read_bytes()!=data:
                            raise OSError('Artifact changed after saving')
                        if filename==final.binary.name:
                            target.chmod(0o700)
                        saved+=1
                if not self.store.publish_work(token,lease,publish):
                    return
                detail=executable_observation(native.checked_cases,'windows-cross' if cross else None)
                if desktop:
                    detail+=' Opened and used the native Windows form in checked runs.'
                if installer:
                    detail+=' The generated installer installed into an empty folder and reopened the checked app.'
                self.store.progress(token,'running','waiting_verification',detail,saved,lease=lease)
                if not cross:
                    receipt=(sha256(extras[0][1]).hexdigest(),len(extras[0][1])) if installer else None
                    self.store.progress(token,'waiting_verification','complete',detail,saved,installer_receipt=receipt)
        except Exception as error:
            try:
                self.store.progress(token,'running','failed',str(error)[:260],saved,lease=lease)
            except RuntimeError:
                pass
        finally:
            halted.set()
            worker.join(1)

    def close(self):
        self.pool.shutdown(wait=False)
