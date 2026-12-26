"""Owned synthetic native audio and book-draft acceptance; no external accounts."""
from __future__ import annotations
import argparse
from array import array
from datetime import datetime,timezone
import hashlib
from io import BytesIO
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import wave

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from deepthort_local.triad_profiles import ALL_PROFILES,MODEL_ID,runtime_path
from deepthort_local import instrumental_synthesis as instrument, musical_arrangement as arrangement
from deepthort_local import acoustic_propagation as acoustic, book_promotion as promotion

MUSIC=('Synthesize custom instruments from score.mid. Design two novel species sounds, one Crystal bell with exactly three inharmonic partials and a crisp attack, '
       'the second resonant flute with harmonic partials and a slow attack. Distinct IDs. Shared_mix true for synchronized stems. '
       'Render complete mix to band.wav. No sampling claim.')
ACOUSTIC=('Render underwater acoustics using band.wav. Use exactly one liquid segment 15 m, density 1030 kg/m3, bulk modulus 2400000000 Pa, pressure 301325 Pa, '
          'low absorption 0 dB/m, high absorption 0.2 dB/m, reference 1 m, crossover 700 Hz, no occlusion, both listener gains 0 dB, no reflections. Save water.wav.')
PROMOTION=('Plan book promotion using research.json. Night Gardens is a fictional guide to nocturnal pollinators and backyard garden design; '
           'draft tailored posts for the two permitted free communities. No paid ads. Do not post anything.')
EXPECTED_SEGMENT={'kind':'liquid','distance_m':15,'density_kg_m3':1030,'bulk_modulus_pa':2400000000,'pressure_pa':301325,
                  'absorption_low_db_m':0,'absorption_high_db_m':.2}
EXPECTED_RULES={'Crystal bell':{'kind':'inharmonic','mode':'exactly','count':3},'Resonant flute':{'kind':'harmonic','mode':'all','count':0}}
LINK='https://books.example.org/night-gardens'

def sha(raw):return hashlib.sha256(raw).hexdigest()

def score_bytes():
    return arrangement.midi({'bpm':100,'parts':[{'name':'Crystal bell','program':0,'notes':[[0,960,72,82]]},
                                       {'name':'Resonant flute','program':0,'notes':[[480,960,64,75]]}]})

def research_fixture(today):
    def outlet(id,name,topics,permission='allowed',cost=0):
        return dict(id=id,name=name,topics=topics,rules_url=f'https://{id}.example.org/rules',
                    rules_excerpt='Local test rule: author promotion accepted' if permission=='allowed' else 'Local test rule: no self-promotion',
                    permission=permission,checked_date=today,retailer_url=LINK,retailer_status='reachable',
                    cost_minor=cost,currency='AUD',copy_limit=280)
    return {'book':'Night Gardens','topics':['gardening','entomology'],'outlets':[
        outlet('o31','Organic gardening',['gardening']),outlet('o44','Moth observers',['entomology']),
        outlet('o58','No ads',['gardening'],'prohibited'),outlet('o73','Paid promotions',['gardening'],cost=2000)]}

def pcm(raw):
    with wave.open(BytesIO(raw),'rb') as f:
        samples=array('h');samples.frombytes(f.readframes(f.getnframes()))
        if sys.byteorder!='little':samples.byteswap()
        if f.getsampwidth()!=2 or not samples:raise ValueError('Expected nonempty 16-bit WAV')
        return samples,f.getframerate(),f.getnchannels(),f.getnframes()

def verify_music(spec,raw,receipt):
    if (spec['midi']!='score.mid' or spec.get('stem') is not None or spec.get('shared_mix') is not True
            or spec.get('spectral_constraints')!=EXPECTED_RULES or len(spec['voices'])!=2
            or any(v['timbre']!='custom' for v in spec['voices'])):
        raise ValueError('Music request was not preserved')
    a,b=[v['profile'] for v in spec['voices']]
    if (a['id']==b['id'] or a['attack_fraction']>=b['attack_fraction'] or
            not instrument.spectral_satisfied(a,EXPECTED_RULES['Crystal bell'],72) or
            not instrument.spectral_satisfied(b,EXPECTED_RULES['Resonant flute'],64)):
        raise ValueError('Native instrument contrast or explicit spectral requirements failed')
    score=score_bytes();mix,expected=instrument.render(score,spec)
    if raw!=mix or receipt['sha256']!=sha(mix) or receipt['spectral_constraints_verified']!=EXPECTED_RULES:
        raise ValueError('Actual instrument WAV or review receipt differs from exact scoped render')
    stems=[instrument.render(score,dict(spec,stem=name)) for name in ('Crystal bell','Resonant flute')]
    x,rate,ch,n=pcm(raw);y,ry,cy,ny=pcm(stems[0][0]);z,rz,cz,nz=pcm(stems[1][0])
    if (rate,ch,n)!=(ry,cy,ny) or (rate,ch,n)!=(rz,cz,nz) or rate!=22050 or n!=39690 or ch!=2:
        raise ValueError('Stem sample rate, channels or synchronization grid differs')
    error=max(abs(a+b-c) for a,b,c in zip(y,z,x))
    if error>1 or not any(y) or not any(z) or y==z or any(j[1]['shared_gain']!=expected['shared_gain'] for j in stems):
        raise ValueError('Independently rendered stems did not reconstruct full mix')
    return {'stem_sum_max_error_pcm':error,'distinct_synthetic_pcm':True,'exact_score_verified':True}

def verify_music_trace(spec,calls):
    """Reconstruct the produced instrument designs and any actual tool choices."""
    from deepthort_local.chat_action_router import typed_model_json
    first=typed_model_json(calls[0]['answer'])
    voices=first.get('spec',{}).get('voices',[]) if isinstance(first,dict) else []
    if any(c['last_prompt_kind']=='COBBLE_TYPED_SINGLE_INSTRUMENT_PROFILE' for c in calls):
        voices=[typed_model_json(c['answer'])['voice'] for c in calls
                if c['last_prompt_kind']=='COBBLE_TYPED_SINGLE_INSTRUMENT_PROFILE']
    if len(voices)!=2:raise ValueError('Native model did not produce two source designs')
    choices=[typed_model_json(c['answer']) for c in calls if c['last_prompt_kind']=='COBBLE_TYPED_SPECTRAL_CHOICE']
    repaired=0
    for part,pitch,original,final in zip(('Crystal bell','Resonant flute'),(72,64),voices,spec['voices']):
        source=original['profile'];dest=final['profile'];rule=EXPECTED_RULES[part]
        if ({k:v for k,v in source.items() if k!='partials'}!={k:v for k,v in dest.items() if k!='partials'}
                 or original['gain_db']!=final['gain_db'] or original['pan']!=final['pan']):
            raise ValueError('Host substituted a model instrument design or mixer settings')
        if instrument.spectral_satisfied(source,rule,pitch):
            if source['partials']!=dest['partials']:raise ValueError('Already feasible source spectrum was changed')
            continue
        if repaired>=len(choices):raise ValueError('Missing actual model spectral decision')
        choice=choices[repaired];repaired+=1
        options=instrument.spectral_candidates(source,rule,pitch)
        chosen=next((o for o in options if o['id']==choice.get('candidate')),None)
        if (chosen is None or chosen['partials']!=dest['partials'] or
                part.casefold() not in choice.get('reason','').casefold()):
            raise ValueError('Final spectrum was not selected by the actual named-part model')
    if repaired!=len(choices):raise ValueError('Unrelated spectral decisions in native trace')
    return {'native_designs_preserved':True,'model_selected_spectral_repairs':repaired}

def verify_acoustic(spec,band,raw,receipt):
    if (spec.get('segments')!=[EXPECTED_SEGMENT] or spec.get('audio')!='band.wav'
             or spec.get('reference_distance_m')!=1 or spec.get('crossover_hz')!=700
             or any(spec.get(k)!=0 for k in ('occlusion_db','listener_low_db','listener_high_db'))
             or spec.get('reflections')!=[]):
        raise ValueError('Native acoustic spec did not preserve exact user parameters')
    expected,proof=acoustic.render(band,spec)
    y,rate,ch,n=pcm(raw);_,br,bc,bn=pcm(band)
    delay=round(15/math.sqrt(2400000000/1030)*br)
    if (raw!=expected or sha(raw)!=receipt.get('sha256') or receipt.get('source_sha256')!=sha(band)
            or receipt.get('delay_frames')!=delay or proof['delay_frames']!=delay
            or rate!=br or ch!=bc or n!=bn+delay or any(y[:delay*ch]) or not any(y[delay*ch:])):
        raise ValueError('Acoustic output/identity/delay did not match source and required physics')
    return {'delay_frames':delay,'output_frames':n,'exact_parameters_verified':True}

def verify_promotion(spec,data,preview,receipt):
    expected=promotion.rank(data,spec['drafts'])
    if preview!=expected or spec['research']!='research.json':raise ValueError('Native promotion draft evidence mismatch')
    chosen=[row for row in expected['candidates'] if row['copy']]
    if ({r['outlet'] for r in chosen}!={'o31','o44'} or len(chosen)!=2 or chosen[0]['copy']==chosen[1]['copy']
            or any(r['status']!='free_candidate' or r['blocked'] or LINK not in r['copy'] or len(r['copy'])>280 for r in chosen)
            or any(expected[k] is not False for k in ('publication_authorized','spend_authorized','research_independently_verified'))
            or any(receipt[k] is not False for k in ('publication_authorized','spend_authorized'))):
        raise ValueError('Native promotion copy violates source, outlet, price or publication limits')
    digest=sha((json.dumps(expected,ensure_ascii=False,sort_keys=True)+'\n').encode())
    if receipt.get('sha256')!=digest:raise ValueError('Promotion draft bytes mismatch')
    return {'free_outlets':sorted(r['outlet'] for r in chosen),'publication_authorized':False,'spend_authorized':False}

def prepare_real_role(role,project,work):
    from deepthort_local.client import LocalModelClient
    from deepthort_local.chat_action_router import resolve,prepare_typed
    from triad_openvino_worker import Engine
    engine=Engine(role);calls=[]
    def transport(req,timeout):
        body=json.loads(req.data)
        if body.get('triad_role')!=role or body.get('model')!=MODEL_ID:
            raise ValueError('Wrong native role for synthetic tool')
        answer=engine.generate(body['messages'],body['max_tokens'])
        calls.append({'last_prompt_kind':body['messages'][-1]['content'].splitlines()[0],
                      'answer':answer,'generation':engine.last_generation.copy()})
        return BytesIO(json.dumps({'model':MODEL_ID,'triad_role':role,
               'choices':[{'message':{'content':answer},'finish_reason':'stop'}]}).encode())
    client=LocalModelClient(work/'role.sqlite3',timeout=None,role=role)
    def prepare(request,files,session):
        with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)):
            return prepare_typed(client,session,resolve(request),request,project,paths=files)
    def execute(tool,draft,spec_name):
        (project/spec_name).write_text(json.dumps(draft['spec']),encoding='utf8')
        plan,preview=tool.review(project,spec_name,draft['output'])
        receipt=tool.execute(project,plan)
        return receipt,preview
    if role=='implementation':
        (project/'score.mid').write_bytes(score_bytes())
        draft=prepare(MUSIC,['score.mid'],'music')
        music,preview=execute(instrument,draft,'music-spec.json')
        if draft['output']!='band.wav':raise ValueError('Expected exact requested mix destination')
        verified=verify_music(draft['spec'],(project/'band.wav').read_bytes(),music)
        out={'music_spec':draft['spec'],'music_receipt':music,'music_verified':verified}
    elif role=='janus':
        draft=prepare(ACOUSTIC,['band.wav'],'acoustics')
        rendered,preview=execute(acoustic,draft,'acoustic-spec.json')
        if draft['output']!='water.wav':raise ValueError('Expected exact requested preview destination')
        verified=verify_acoustic(draft['spec'],(project/'band.wav').read_bytes(),(project/'water.wav').read_bytes(),rendered)
        data=research_fixture(datetime.now(timezone.utc).date().isoformat())
        source=project/'research.json';source.write_text(json.dumps(data),encoding='utf8');before=source.read_bytes()
        copy=prepare(PROMOTION,['research.json'],'promotion')
        draft_receipt,draft_preview=execute(promotion,copy,'promotion-spec.json')
        if source.read_bytes()!=before:raise ValueError('Promotion research input modified')
        checked=verify_promotion(copy['spec'],data,draft_preview,draft_receipt)
        out={'acoustic_spec':draft['spec'],'acoustic_receipt':rendered,'acoustic_verified':verified,
            'promotion_spec':copy['spec'],'promotion_data':data,'promotion_preview':draft_preview,
            'promotion_receipt':draft_receipt,'promotion_verified':checked}
    else:raise ValueError('Unsupported isolated role')
    return dict(out,role=role,revision=ALL_PROFILES[role][2],pid=os.getpid(),native_calls=calls,
                external_accounts_used=False,production_broker_verified=False)

def child(project,output,role):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import smoke_verified
    verify_root_cap(include_cpu=True)
    work=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    if (sys.platform!='win32' or os.environ.get('GITHUB_ACTIONS')!='true' or not ROOT.is_relative_to(work)
            or not project.resolve(strict=True).is_relative_to(work) or not output.resolve().is_relative_to(work)
            or output.exists() or not smoke_verified(role,ROOT)):
        raise ValueError('Owned hosted fixture/model identity changed')
    result=prepare_real_role(role,project,output.parent)
    with output.open('x',encoding='utf8') as f:json.dump(result,f,indent=2)

def verify_trace(record,role):
    if (record.get('role')!=role or record.get('revision')!=ALL_PROFILES[role][2]
            or type(record.get('pid')) is not int or record['pid']<=0 or not record.get('native_calls')
            or record.get('external_accounts_used') is not False or record.get('production_broker_verified') is not False):
        raise ValueError('Exact native role receipt missing')
    for call in record['native_calls']:
        if not isinstance(call.get('answer'),str) or not call['answer'].strip() or call.get('generation',{}).get('budget_observed') is not True:
            raise ValueError('Native output generation receipt missing')

def verify_tool_roles(roles,project):
    for role in ('implementation','janus'):verify_trace(roles[role],role)
    if roles['implementation']['pid']==roles['janus']['pid']:raise ValueError('Expected separately loaded native processes')
    m=roles['implementation'];p=roles['janus'];band=(project/'band.wav').read_bytes();water=(project/'water.wav').read_bytes()
    music=verify_music(m['music_spec'],band,m['music_receipt'])
    music.update(verify_music_trace(m['music_spec'],m['native_calls']))
    acoustics=verify_acoustic(p['acoustic_spec'],band,water,p['acoustic_receipt'])
    publicity=verify_promotion(p['promotion_spec'],p['promotion_data'],p['promotion_preview'],p['promotion_receipt'])
    from deepthort_local.chat_action_router import typed_model_json
    acalls=[c for c in p['native_calls'] if c['last_prompt_kind']=='COBBLE_TYPED_ACOUSTIC_PROPAGATION']
    if len(acalls)!=1 or typed_model_json(acalls[0]['answer']).get('spec')!=p['acoustic_spec']:
        raise ValueError('Acoustic specification not from actual native model')
    pcalls=[c for c in p['native_calls'] if c['last_prompt_kind']=='COBBLE_TYPED_BOOK_PROMOTION']
    singles=[c for c in p['native_calls'] if c['last_prompt_kind']=='COBBLE_TYPED_SINGLE_PROMOTION_BODY']
    if len(pcalls)!=1:raise ValueError('Missing actual native promotion draft call')
    if singles:
        if len(singles)!=2:raise ValueError('Expected two bounded outlet-specific draft calls')
        bodies=[typed_model_json(c['answer'])['copy'].strip() for c in singles]
    else:
        raw=typed_model_json(pcalls[0]['answer'])['spec']['drafts']
        if [d['outlet'] for d in raw]!=[d['outlet'] for d in p['promotion_spec']['drafts']]:
            raise ValueError('Native proposed outlets changed')
        bodies=[d['copy'].strip() for d in raw]
    for body,draft in zip(bodies,p['promotion_spec']['drafts']):
        if draft['copy'] not in (body,body+' '+LINK):raise ValueError('Promotion body not model-derived')
    publicity['native_copy_verified']=True

    return music,acoustics,publicity,band,water

def exercise(record,proof):
    from deepthort_local.triad_job import verify_root_cap
    verify_root_cap(include_cpu=True)
    with TemporaryDirectory(prefix='cobble-audio-tools-',dir=os.environ['RUNNER_TEMP']) as folder:
        workspace=Path(folder);project=workspace/'project';project.mkdir()
        roles={}
        for role in ('implementation','janus'):
            work=workspace/role;work.mkdir();result=work/'proof.json'
            proc=subprocess.run([str(runtime_path(ROOT)),'-I',__file__,'--child',role,str(project),str(result)],
                cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8',errors='replace',timeout=720)
            print(role,proc.returncode,proc.stdout[-10000:],flush=True)
            if proc.returncode!=0:raise RuntimeError('Installed isolated audio-tool role failed '+role)
            roles[role]=json.loads(result.read_text('utf8'));verify_trace(roles[role],role)
        music,acoustics,publicity,band,water=verify_tool_roles(roles,project)
        for name,raw in [('Varied-native-custom-instrument-mix.wav',band),('Varied-native-acoustic-preview.wav',water)]:
            with proof.with_name(name).open('xb') as f:f.write(raw)
        return {'variant':'crystal-night-garden-v1','platform':'win32','scope':'installed-sequential-native-audio-tools','source_commit':record['source_commit'],
            'source_tree':record['source_tree'],'setup_sha256':record['setup_sha256'],'roles':roles,
            'music_verified':music,'acoustic_verified':acoustics,'promotion_verified':publicity,
            'artifact_sha256':{'Varied-native-custom-instrument-mix.wav':sha(band),'Varied-native-acoustic-preview.wav':sha(water)},
            'production_broker_verified':False,'game_runtime_verified':False,'external_accounts_used':False,'whole_release_verified':False}

def main():
    from ci_native_gemma_midi import hosted_paths
    if len(sys.argv)>1 and sys.argv[1]=='--child':
        if len(sys.argv)!=5:raise ValueError('Expected exact child role, project and proof')
        child(Path(sys.argv[3]),Path(sys.argv[4]),sys.argv[2]);return
    parser=argparse.ArgumentParser();parser.add_argument('build',type=Path);parser.add_argument('proof',type=Path)
    parser.add_argument('--capped',action='store_true');args=parser.parse_args()
    record,build,proof=hosted_paths(ROOT,args.build,args.proof,env=os.environ,platform=sys.platform)
    log=proof.with_suffix('.diagnostics.log')
    if args.capped:
        from contextlib import redirect_stdout,redirect_stderr
        import traceback
        with log.open('x',encoding='utf8',buffering=1) as f,redirect_stdout(f),redirect_stderr(f):
            try:
                result=exercise(record,proof)
                with proof.open('x',encoding='utf8') as out:json.dump(result,out,indent=2)
            except BaseException:
                traceback.print_exc(file=f);raise
        return
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
    if log.exists():raise RuntimeError('Expected new owned synthetic diagnostic log')
    code=run_capped([sys.executable,'-E',__file__,'--capped',str(build),str(proof)],cwd=ROOT,
        percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,
        fixed_ram_ceiling=True,policy_event=lambda m:print(m,flush=True))
    if log.is_file():
        with log.open('rb') as stream:
            stream.seek(max(0,log.stat().st_size-16000))
            print(stream.read().decode('utf8',errors='replace'),flush=True)
    raise SystemExit(code)
if __name__=='__main__':main()
