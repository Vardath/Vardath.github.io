"""Pinned external local intelligence libraries, separate from model weights."""
import json
import subprocess
from pathlib import Path
from .triad_profiles import ROOT,runtime_path

GEPA_VERSION='0.1.4'
Z3_VERSION='4.16.0.0'
RECEIPT={'schema':'triad-intelligence-plugins-v48','gepa':GEPA_VERSION,'z3-solver':Z3_VERSION,
         'sympy':'1.14.0','mpmath':'1.3.0','networkx':'3.5','rank-bm25':'0.2.2','problog':'2.2.10','setuptools':'80.9.0','rapidfuzz':'3.14.3','lark':'1.3.1','jsonschema':'4.25.1',
         'attrs':'25.3.0','referencing':'0.36.2','jsonschema-specifications':'2025.4.1',
         'rpds-py':'0.27.1','typing-extensions':'4.15.0',
         'rdflib':'7.6.0','owlrl':'7.6.2','pyparsing':'3.3.2',
         'isodate-on-python-before-3.11':'0.7.2',
         'logical-unification':'0.4.7','multipledispatch':'1.0.0','toolz':'1.0.0','clingo':'5.8.2','cffi':'1.17.1','pycparser':'2.22','python-sat':'1.8.dev30','six':'1.17.0','miniKanren':'1.0.5','cons':'0.4.7','etuples':'0.3.10','pyDatalog':'0.22.5','pyperplan':'2.1','wheel':'0.45.1','simpy':'4.1.2','jellyfish':'1.2.1','python-dateutil':'2.9.0.post0','croniter':'7.0.0','dateparser':'1.5.1','regex':'2025.11.3','pytz':'2026.2','tzlocal':'5.3.1','tzdata':'2026.2','hypothesis':'6.151.2','sortedcontainers':'2.4.0','exceptiongroup-on-python-before-3.11':'1.3.1','libcst':'1.9.0','PyYAML':'6.0.3','ast-grep-py':'0.51.3','pyshacl':'0.40.2','html5rdf':'1.2.1','prettytable':'3.17.0','wcwidth':'0.2.13','packaging':'26.0','importlib-metadata-on-python-before-3.12':'8.9.0','zipp-on-python-before-3.12':'3.23.0','sqlite-vec':'0.1.9','Pint':'0.24.4','flexcache':'0.3','flexparser':'0.4','platformdirs':'4.4.0','coverage':'7.16.2','bm25s':'0.3.17','pywinauto-on-windows':'0.6.9','pywin32-on-windows':'312','comtypes-on-windows':'1.4.13','scipy-python3.10':'1.15.3','scipy-python3.11-plus':'1.17.1','ruptures':'1.1.10','scikit-learn':'1.7.2','joblib':'1.5.3','threadpoolctl':'3.6.0','unified-planning':'1.3.0','ConfigSpace':'1.2.2','more-itertools':'10.8.0','ortools':'9.15.6755','pandas':'2.3.3','protobuf':'6.33.6','absl-py':'2.3.0','immutabledict':'4.2.1','river':'0.22.0','crosshair-tool':'0.0.115','typing-inspect':'0.9.0','mypy-extensions':'1.1.0','typeshed-client':'2.8.2','importlib-resources':'6.5.2','pygls':'1.3.1','lsprotocol':'2023.0.1','cattrs':'24.1.3','wn':'1.1.1','httpx':'0.28.1','httpcore':'1.0.9','h11':'0.16.0','anyio':'4.11.0','certifi':'2026.11.20','idna':'3.11','sniffio':'1.3.1','tomli-on-python-before-3.11':'2.2.1','pywsd':'1.3.0','nltk':'3.9.4','click':'8.4.2','tqdm':'4.67.3','colorama-on-windows':'0.4.6','optuna':'5.1.0','alembic':'1.16.5','SQLAlchemy':'2.0.44','colorlog':'6.10.1','Mako':'1.3.10','MarkupSafe':'3.0.3','greenlet':'3.2.4','playwright':'1.65.2','pymoo':'0.6.2','moocore':'0.1.10','autograd':'1.8.0','cma':'4.4.0','matplotlib':'3.10.7','alive-progress':'3.3.0','deprecated':'1.2.18','wrapt':'1.17.3','contourpy':'1.3.2','cycler':'0.12.1','fonttools':'4.60.1','kiwisolver':'1.4.9','pillow':'11.3.0','graphemeu':'0.7.2','about-time':'4.2.1','pyagrum':'3.3.2','pydot':'4.0.1','pgmpy':'1.1.2','statsmodels':'0.14.5','patsy':'1.0.1','scikit-base':'0.12.6','opt-einsum':'3.4.0','huggingface-hub':'0.36.0','filelock':'3.20.1','fsspec':'2025.10.0','hf-xet':'1.2.0','requests':'2.32.5','urllib3':'2.5.0','charset-normalizer':'3.4.4','causal-learn':'0.1.4.8','graphviz':'0.21','momentchi2':'0.1.8','google-api-python-client':'2.202.0','google-api-core':'2.28.1','google-auth':'2.43.0','google-auth-httplib2':'0.2.1','httplib2':'0.31.0','uritemplate':'4.2.0','googleapis-common-protos':'1.72.0','proto-plus':'1.26.1','pyasn1':'0.6.1','pyasn1-modules':'0.4.2','rsa':'4.9.1','cachetools':'6.2.1','spacy':'3.8.15','thinc':'8.3.13','weasel':'1.0.0','confection':'1.3.2','blis':'1.3.3','cymem':'2.0.13','murmurhash':'1.0.15','preshed':'3.0.12','srsly':'2.5.3','catalogue':'2.0.10','spacy-legacy':'3.0.12','spacy-loggers':'1.0.5','wasabi':'1.1.3','pydantic':'2.12.5','pydantic-core':'2.41.5','annotated-types':'0.7.0','typing-inspection':'0.4.2','jinja2':'3.1.6','typer':'0.20.0','shellingham':'1.5.4','rich':'14.2.0','markdown-it-py':'4.0.0','mdurl':'0.1.2','pygments':'2.19.2','cloudpathlib':'0.23.0','smart-open':'7.5.0','dspy':'3.5.0','orjson':'3.13.0','diskcache':'5.6.3','json-repair':'0.54.2','cloudpickle':'3.1.2','mutmut':'3.9.0','pytest':'8.4.2','setproctitle':'1.3.8','textual':'6.6.0','toml-on-python-before-3.11':'0.10.2','iniconfig':'2.1.0','pluggy':'1.6.0','mdit-py-plugins':'0.5.0','linkify-it-py':'2.0.3','uc-micro-py':'1.0.3','pyyaml-ft-on-python3.13':'8.0.0','schemathesis':'4.30.1','harfile':'0.7.1','hypothesis-graphql':'0.13.7','jsonschema-rs':'0.58.6','pyrate-limiter':'4.6.0','werkzeug':'3.1.9','graphql-core':'3.2.14','mode':'local-callable-only'}

def installed(root=ROOT):
    root=Path(root)
    try:
        return runtime_path(root).is_file() and json.loads(
            (root/'runtime/intelligence-verified.json').read_text('utf-8'))==RECEIPT
    except (OSError,ValueError,TypeError):
        return False

def install(root=ROOT,*,run=subprocess.run):
    from .intelligence_mode_readiness import installation_guard
    with installation_guard(root):
        return _install_locked(root,run=run)

def _install_locked(root=ROOT,*,run=subprocess.run):
    from .triad_job import verify_root_cap
    verify_root_cap()
    root=Path(root).resolve()
    exe=runtime_path(root)
    if not exe.is_file():raise RuntimeError('Install the private native Python runtime first')
    marker=root/'runtime/intelligence-verified.json'
    marker.unlink(missing_ok=True)
    # Same-version reinstalls may change installed bytes without changing
    # metadata identity. Invalidate scoped readiness before any mutation.
    from .intelligence_mode_receipts import ROOTS,receipt_path
    for mode in ROOTS:receipt_path(root,mode).unlink(missing_ok=True)
    run([str(exe),'-I','-m','pip','--isolated','install','--only-binary=:all:',
         '--require-hashes','--no-deps','--index-url','https://pypi.org/simple',
         '-r',str(root/'requirements-intelligence.txt')],check=True,cwd=root)
    # Separate lexical data readiness: a failed optional download must not
    # invalidate the existing verified package operations.
    try:
        lexicon=run([str(exe),'-I',str(root/'intelligence_library_probe.py'),'--prepare-lexicon'],check=False,cwd=root)
        if lexicon.returncode:print('Open English WordNet unavailable; other intelligence libraries retained',flush=True)
    except (OSError,subprocess.SubprocessError):
        print('Open English WordNet provisioning unavailable; other intelligence libraries retained',flush=True)
    run([str(exe),'-I',str(root/'intelligence_library_probe.py'),'--smoke'],check=True,cwd=root)
    temporary=marker.with_suffix('.tmp')
    temporary.write_text(json.dumps(RECEIPT,sort_keys=True),'utf-8')
    temporary.replace(marker)
    return dict(RECEIPT)

def acceptance_probe(root=ROOT,*,run=None,cancelled=lambda:False):
    """Re-execute actual library smoke in the private runtime; no installation."""
    root=Path(root).resolve()
    if cancelled():return {'status':'cancelled','detail':'User stopped the intelligence check'}
    if not installed(root):
        return {'status':'blocked','detail':'Intelligence library receipt is missing or outdated; use Install Dependencies'}
    if run is None:
        from .triad_job import verify_root_cap
        verify_root_cap()
        run=subprocess.run
    try:
        run([str(runtime_path(root)),'-I',str(root/'intelligence_library_probe.py'),'--smoke'],
            cwd=root,check=True,capture_output=True,text=True,timeout=900)
    except subprocess.TimeoutExpired:
        return {'status':'cancelled' if cancelled() else 'failed','detail':'Intelligence library smoke exceeded the 900-second diagnostic deadline; no pass inferred'}
    except subprocess.CalledProcessError as exc:
        # Fixed synthetic smoke only. Record structural evidence, not raw logs.
        import re
        tail=(exc.stderr or '')[-12000:]
        labels=re.findall(r'(?m)^([A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception|Warning))(?=[:\s]|$)',tail)
        detail='Intelligence library smoke failed: exit '+str(exc.returncode)
        if labels:detail+='; exception '+labels[-1][:100]
        # Fixed smoke fixture labels only; do not export subprocess output,
        # package paths, command lines or configuration values.
        known_failures={
            'GEPA did not exercise candidate improvement':'GEPA candidate improvement',
            'Z3 exact contradiction probe failed':'Z3 contradiction',
            'Z3 exact feasible precedence probe failed':'Z3 precedence',
            'Invalid logic grammar accepted':'logic grammar rejection',
        }
        failure=next((label for message,label in known_failures.items()
                      if ('RuntimeError: '+message) in tail.splitlines()),None)
        from .intelligence_mode_identity import ROOTS
        scoped=re.findall(r'(?m)^RuntimeError: COBBLE_FIXTURE_FAILURE (--[a-z0-9-]+) (refresh|reuse)$',tail)
        scoped=[(mode,phase) for mode,phase in scoped if mode in ROOTS]
        if scoped:
            mode,phase=scoped[-1]
            detail+=f'; failed fixture: {mode[2:]} (receipt {phase})'
        elif failure:detail+='; failed fixture: '+failure
        else:
            frames=re.findall(r'(?m)^\s+File "[^"\r\n]*[\\/]intelligence_library_probe\.py", line (\d{1,5}), in [A-Za-z_][A-Za-z_0-9]*$',tail)
            if frames:detail+='; smoke probe line '+frames[-1]
        return {'status':'failed','detail':detail}
    except (OSError,subprocess.SubprocessError) as exc:
        return {'status':'failed','detail':'Intelligence library smoke failed: '+type(exc).__name__}
    if cancelled():return {'status':'cancelled','detail':'User stopped the intelligence check'}
    return {'status':'passed','detail':'All pinned external library smoke operations executed; native model gains require separate evaluation',
            'evidence':{'intelligence_libraries':dict(RECEIPT)}}

def optimize_role(*,role,seed,train,validation,holdout,ask,score,max_metric_calls,cancelled=lambda:False):
    """Run GEPA against the existing local role callback, never a cloud model ID.

    Caller supplies disjoint synthetic evaluation data and a semantic scoring
    function returning a score in [0,1] and evidence feedback. No production
    instruction change is made by this function. Candidate adoption needs
    a held-out comparison and existing independent approval.
    """
    from importlib.metadata import version
    from gepa.optimize_anything import optimize_anything,GEPAConfig,EngineConfig,ReflectionConfig
    if version('gepa')!=GEPA_VERSION:raise RuntimeError('Unexpected GEPA version')
    if role not in ('janus','sentinel','implementation','multimedia','memory'):
        raise ValueError('Unknown role')
    if not isinstance(seed,str) or not seed.strip() or not all((train,validation,holdout)):
        raise ValueError('Seed and all three datasets required')
    if type(max_metric_calls) is not int or max_metric_calls<1:
        raise ValueError('Explicit evaluation budget required')
    # Reject duplicate evaluation examples across splits.
    def keys(rows):return {json.dumps(r['input'],sort_keys=True,ensure_ascii=False) for r in rows}
    a,b,c=map(keys,(train,validation,holdout))
    if a&b or a&c or b&c:raise ValueError('Evaluation splits must be disjoint')
    def check():
        if cancelled():raise RuntimeError('Intelligence optimization cancelled')
    def evaluate(candidate,example):
        check()
        if not isinstance(candidate,dict) or set(candidate)!={'instruction'} or not isinstance(candidate['instruction'],str) or not candidate['instruction'].strip():
            raise ValueError('Invalid GEPA candidate')
        reply=ask(role,candidate['instruction'],example['input'])
        value,feedback=score(example,reply)
        if type(value) not in (int,float) or not 0<=value<=1:raise ValueError('Invalid semantic score')
        return float(value),{'feedback':str(feedback)}
    def reflect(prompt,**kwargs):
        check()
        # Only local Sentinel; no provider-name strings or external model APIs.
        if not isinstance(prompt,str):prompt=json.dumps(prompt,ensure_ascii=False)
        return ask('sentinel','Propose improved task-specific reasoning instructions from measured failures.',prompt)
    config=GEPAConfig(engine=EngineConfig(max_metric_calls=max_metric_calls,parallel=False,use_cloudpickle=False),
                      reflection=ReflectionConfig(reflection_lm=reflect))
    result=optimize_anything(seed_candidate={'instruction':seed},evaluator=evaluate,
        dataset=list(train),valset=list(validation),config=config,
        objective='Improve semantic accuracy, requirement retention and task interpretation on held-out tests.')
    candidate=result.best_candidate
    if not isinstance(candidate,dict) or set(candidate)!={'instruction'} or not isinstance(candidate['instruction'],str):
        raise ValueError('Unexpected GEPA candidate')
    baseline=[evaluate({'instruction':seed},case)[0] for case in holdout]
    improved=[evaluate(candidate,case)[0] for case in holdout]
    return {'role':role,'seed':seed,'candidate':candidate['instruction'],'baseline':baseline,
            'candidate_scores':improved,'improved_without_regression':sum(improved)>sum(baseline) and all(y>=x for x,y in zip(baseline,improved)),
            'production_changed':False}
