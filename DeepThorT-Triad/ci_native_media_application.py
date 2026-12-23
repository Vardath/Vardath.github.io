"""Actual separate local models author two standalone WebView2-based test apps.

The generic native host is trusted, and only model-authored HTML/JavaScript
controls the app behavior. An independent host checks real navigation/playback.
Synthetic hosted Windows only; no personal profile or external navigation.
"""
from __future__ import annotations
import json,hashlib,os,re,shutil,subprocess,sys,threading,time
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory

ROLES=('janus','implementation','sentinel')
CASES={
 'browser':{'brief':'Build a standalone Windows browser application with actual web navigation, JavaScript, an address field, back and forward, load status and error handling. Use the existing WebView2 engine with isolated profile.',
            'ids':['address','go','back','forward','status'],
            'contract':"""Create the actual browser chrome HTML/JS. A WebView2 browser pane is supplied by the native host. A text input id=address; buttons id=go,back,forward; label id=status. On go click post an object {action:'navigate',url:address.value} with window.chrome.webview.postMessage(object). Back and forward post {action:'back'} and {action:'forward'}. Listen to window.chrome.webview.addEventListener('message', e=>...) state object {type:'state',url,canBack,canForward,status}; update address and status. Show actual error on invalid address; optionally validate locally. User may type an address. No HTML iframe or fake navigation."""},
 'player':{'brief':'Create a Windows audio and video player supporting actual local MP3, FLAC, WAV, MP4 and WebM playback, open file, play, pause, seek, volume and clear error reporting. Use the existing WebView2 HTML5 native media engine.',
           'ids':['file','media','play','pause','seek','volume','status'],
           'contract':"""Create the actual player HTML/JS. File input id=file; video element id=media with audio playback support; buttons id=play and pause; range inputs id=seek (seconds, max set from duration when metadata loads, step .1), id=volume (0 to 1, step .05); label id=status. A global loadMedia(url) sets media.src and loads it, used by file change via URL.createObjectURL(file.files[0]). Play/pause buttons call media.play()/pause(); range input events change currentTime and volume. Show actual playback errors with media error event in status. Use HTML5 media playback, not fake counters or links."""},
}

def independent_app_review(council,client,kind,fixture,proposal,category):
    """Give the reviewer the real supplied host interface, not just the user goal."""
    from deepthort_local.specification_guard import inspect_proposal
    case=CASES[kind]
    focus=f'{kind} application plan' if category=='plan' else f'{kind} actual application implementation'
    context=('\nAVAILABLE TRUSTED HOST INTERFACE (capability fixture, not proof of execution):\n'
             +case['contract']+'\nReview only the proposed app-specific behavior against the original '
             'requirements and this supplied interface. The native host is provided separately; do not require '
             'host source in the app-specific proposal. Reject missing required controls, fake behavior, or '
             'incompatible interface calls. A separate independent runtime test remains mandatory.')
    return inspect_proposal(council,client,original=case['brief'],project=str(fixture),
                            session=kind+'-independent-review',focus=focus,proposal=proposal,
                            kind=category,plan_context=context)

def validate_plan(kind,value):
    ids=CASES[kind]['ids']
    if (not isinstance(value,dict) or set(value)!={'engine','controls','behavior'} or value['engine']!='WebView2'
        or not isinstance(value['controls'],list) or set(value['controls'])!=set(ids) or len(value['controls'])!=len(ids)
        or not isinstance(value['behavior'],str) or not 12<=len(value['behavior'])<=400):
        raise ValueError('Plan must choose the actual local engine, retain control contract and describe the app behavior')
    return value

class AppHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.ids=[];self.scripts=0
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if 'id' in attrs:self.ids.append(attrs['id'])
        if tag=='script':
            if attrs.get('src'):raise ValueError('Remote or external scripts prohibited')
            self.scripts+=1
        if tag in ('iframe','object','embed','link','base','form'):raise ValueError('External or nested content prohibited in app fixture')
        if any(k in attrs for k in ('src','href','action')) and any(str(attrs.get(k,'')).lower().startswith(('http:','https:','file:','//')) for k in ('src','href','action')):
            raise ValueError('App may not load arbitrary remote or file resources')

def validate_html(kind,source):
    if not isinstance(source,str) or not 100<=len(source)<=2200 or not re.search(r'<(?:html|!doctype\s+html)\b',source,re.I):
        raise ValueError('Return one compact complete HTML application under 2200 characters')
    if re.search(r'\b(?:fetch|XMLHttpRequest|WebSocket|eval|Function|importScripts|serviceWorker|sendBeacon|document\.cookie)\s*(?:\(|\.|=)',source,re.I):
        raise ValueError('Unnecessary network, dynamic execution or cookie access in fixture app')
    p=AppHTML();p.feed(source);p.close()
    if p.scripts<1 or len(p.ids)!=len(set(p.ids)) or not set(CASES[kind]['ids'])<=set(p.ids):
        raise ValueError('Missing unique control IDs or actual JavaScript')
    if kind=='browser' and 'chrome.webview' not in source:raise ValueError('Browser chrome does not use actual native engine bridge')
    if kind=='player' and ('loadMedia' not in source or not re.search(r'<video\b',source,re.I)):raise ValueError('Player lacks real media control')
    return source

def trusted_host(root,work):
    folder=work/'host';folder.mkdir()
    for name in ('CobbleAppAcceptance.csproj','Program.cs'):
        shutil.copyfile(root/'ci_media_app_host'/name,folder/name)
    exe=shutil.which('dotnet')
    if not exe:raise ValueError('Existing hosted .NET 8 SDK unavailable')
    p=subprocess.run([exe,'build',str(folder/'CobbleAppAcceptance.csproj'),'-c','Release','-o',str(work/'built'),
                      '--nologo','--source','https://api.nuget.org/v3/index.json'],cwd=folder,capture_output=True,
                     text=True,timeout=900,check=False)
    if p.returncode:raise ValueError('Trusted host compilation failed: '+(p.stdout+p.stderr)[-1500:])
    executable=work/'built'/'CobbleAppAcceptance.exe'
    if not executable.is_file():raise ValueError('Missing actual Windows app executable')
    return executable

def fixtures(work):
    from deepthort_local.video_tools import find_pair
    ff,_=find_pair() or (None,None)
    if not ff:raise ValueError('Existing reviewed FFmpeg fixture encoder unavailable')
    sites=work/'sites';sites.mkdir()
    for name,label in (('one','first'),('two','second')):
        (sites/(name+'.html')).write_text(f'<html><title>{name}</title><p id="js-proof"></p><script>document.getElementById("js-proof").textContent="{label} actual JavaScript"</script></html>',encoding='utf8')
    for name,args in (
        ('clip.mp4',['-f','lavfi','-i','testsrc2=size=128x96:rate=24:duration=6','-f','lavfi','-i','sine=frequency=440:duration=6','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac']),
        ('clip.webm',['-f','lavfi','-i','testsrc2=size=128x96:rate=24:duration=6','-f','lavfi','-i','sine=frequency=440:duration=6','-c:v','libvpx-vp9','-c:a','libopus']),
        ('song.mp3',['-f','lavfi','-i','sine=frequency=330:duration=6','-c:a','libmp3lame']),
        ('song.flac',['-f','lavfi','-i','sine=frequency=350:duration=6','-c:a','flac']),
        ('song.wav',['-f','lavfi','-i','sine=frequency=370:duration=6','-c:a','pcm_s16le'])):
        p=subprocess.run([ff,'-hide_banner','-loglevel','error','-nostdin','-n',*args,'-threads','1',str(sites/name)],
                         cwd=sites,capture_output=True,timeout=120,check=False)
        if p.returncode or not (sites/name).is_file():raise ValueError('Actual local media fixture generation failed')

def run_host(exe,kind,fixture,profile,log):
    from deepthort_local.triad_job import child_server
    with child_server([str(exe),'--owned-test',kind,str(fixture),str(profile)],fixture,log) as (_,alive):
        deadline=time.monotonic()+180
        while alive():
            if time.monotonic()>deadline:raise ValueError('Actual app test exceeded deadline')
            if log.exists() and log.stat().st_size>65536:raise ValueError('Unexpected app test output')
            time.sleep(.15)
        raw=log.read_text('utf8',errors='replace')
        if alive.code()!=0:raise ValueError('Actual engine behavior failed: '+raw[-1200:])
    result=json.loads(raw.strip().splitlines()[-1])
    expected={'browser':{'navigation','javascript','history_back','history_forward','address_state','error_state'},
              'player':{'video_decoded','audio_decoded','local_file_open','play','pause','seek','volume','error_state','mp4_decoded','webm_decoded','mp3_decoded','flac_decoded','wav_decoded'}}[kind]
    if (result.get('kind')!=kind or result.get('status')!='actual_application_behavior_verified'
        or result.get('isolated_profile') is not True or result.get('local_fixture_only') is not True
        or set(result.get('evidence',{}))!=expected or any(v is not True for v in result['evidence'].values())):
        raise ValueError('Independent app behavior evidence incomplete')
    return result

def probe(process,health,temp):
    from deepthort_local.client import LocalModelClient
    from deepthort_local.reasoning_council import ReasoningCouncil,sha
    from deepthort_local.specification_guard import inspect_proposal,SpecificationRejected
    from deepthort_local.workspace import strip_single_code_fence
    from deepthort_local.chat_action_router import resolve,typed_model_json
    from deepthort_local.production_intent import is_complete_project_request
    from deepthort_local.triad_job import verify_root_cap
    verify_root_cap(include_cpu=True)
    root=Path(__file__).resolve().parent
    with TemporaryDirectory(prefix='cobble-native-app-authoring-',dir=temp) as directory:
        work=Path(directory);exe=trusted_host(root,work);calls=[]
        class Observed(LocalModelClient):
            def chat_as(self,role,session,prompt,max_tokens=96,**kwargs):
                if role not in ROLES:raise ValueError('Unexpected application development role')
                report=health()
                if report['pid']!=process.pid or process.poll() is not None:raise RuntimeError('Owned broker exited')
                pid=report['models'][role]['pid']
                done=threading.Event();seen=[]
                def observe():
                    while not done.is_set():
                        try:
                            h=health()
                            if h.get('pid')==process.pid and h.get('models',{}).get(role,{}).get('pid')==pid:
                                for row in h.get('active_generations',[]):
                                    if row.get('role')==role and row.get('max_tokens')==max_tokens:
                                        seen.append(row['request_id'])
                        except (OSError,ValueError,RuntimeError,KeyError):
                            pass
                        done.wait(.08)
                observer=threading.Thread(target=observe);observer.start()
                try:answer=super().chat_as(role,session,prompt,max_tokens=max_tokens,**kwargs)
                finally:
                    done.set();observer.join(timeout=5)
                if observer.is_alive() or health()['models'][role]['pid']!=pid:
                    raise RuntimeError('Model identity changed during observed application generation')
                calls.append(dict(role=role,pid=pid,budget=max_tokens,observed=bool(seen),
                                  native_request_ids=sorted(set(seen)),prompt_sha256=sha(prompt),answer=answer))
                return answer


        client=Observed(work/'chat.sqlite3')
        council=ReasoningCouncil(work/'council.sqlite3')
        evidence=[]
        for kind,case in CASES.items():
            brief=case['brief'];contract=case['contract']
            if not is_complete_project_request(brief) or resolve(brief) is not None:raise ValueError('App request did not enter general development lane')
            fixture=work/kind;fixture.mkdir();fixtures(fixture)
            def review(proposal,category):
                return independent_app_review(council,client,kind,fixture,proposal,category)
            prompt=('COBBLE_APP_TEST_PLAN\nPlan the complete small application using the actual available WebView2 engine. '
                   'Output JSON {engine,controls,behavior}; controls must include the requested IDs exactly. '
                   'Explain actual data flow and controls briefly.\nCONTROL IDS: '+json.dumps(case['ids'])+'\nBRIEF: '+brief+'\nENGINE CONTRACT: '+contract)
            feedback='';plan=None
            for attempt in range(3):
                message=prompt+('\nCorrection needed: '+feedback if feedback else '')
                try:
                    answer=council._run(client,role='JANUS_APP_PLAN',session=kind,evidence_sha=sha(message),
                                        prompt=message,max_tokens=512)
                    candidate=validate_plan(kind,typed_model_json(answer))
                    verdict=review(json.dumps(candidate),'plan')
                    if verdict.get('accepted') is not True:raise ValueError('Independent plan review rejected')
                    plan=candidate;break
                except (ValueError,TypeError,KeyError,SpecificationRejected) as exc:feedback=str(exc)[:300]
            if plan is None:raise ValueError('Native app planning did not pass: '+feedback)
            previous='';feedback='';passed=None
            for attempt in range(4):
                message=('Implement the complete small standalone app logic for this actual native engine. '
                         'Return ONLY a complete HTML document, inline JavaScript and minimal CSS, under 2200 characters. '
                         'No external resources, dynamic evaluation, fake status or test-specific shortcuts. Use real engine operations. '
                         '\nOWNER BRIEF: '+brief+'\nAPP PLAN: '+json.dumps(plan)+'\nENGINE CONTRACT: '+contract)
                if feedback:
                    message+='\nFix the actual validation/behavior error: '+feedback+'\nPrior source:\n'+previous
                try:
                    answer=council._run(client,role='GRANITE_ARTIFACTS_MEDIA_APP',session=kind,evidence_sha=sha(message),
                                        prompt=message,max_tokens=2048)
                    candidate=validate_html(kind,strip_single_code_fence(answer))
                    verdict=review(candidate,'code')
                    if verdict.get('accepted') is not True:raise ValueError('Independent source review rejected')
                    (fixture/'app.html').write_text(candidate,'utf8')
                    result=run_host(exe,kind,fixture,fixture/('profile-'+str(attempt)),fixture/('actual-'+str(attempt)+'.log'))
                    passed={'kind':kind,'original_brief':brief,'plan':plan,'source_sha256':sha(candidate),'source':candidate,
                            'actual_app':result,'independent_review':verdict}
                    break
                except (ValueError,TypeError,KeyError,SpecificationRejected) as exc:
                    feedback=str(exc)[:900];previous=str(locals().get('candidate',''))[:2200]
            if passed is None:raise ValueError(kind+' native application did not pass: '+feedback)
            evidence.append(passed)
        if len({c['pid'] for c in calls})!=len(ROLES) or set(c['role'] for c in calls)!=set(ROLES) or not all(c['observed'] for c in calls):
            raise ValueError('Missing distinct observed real model authoring/review')
        return {'scope':'installed-native-model-authored-browser-and-media-player','app_evidence':evidence,
                'actual_model_calls':calls,'native_host_sha256':hashlib.sha256(exe.read_bytes()).hexdigest(),
                'arbitrary_app_authoring_verified':False,'whole_release_verified':False}

def main():
    import argparse, contextlib, os, secrets, sys, traceback
    from ci_native_gemma_midi import hosted_paths
    ROOT=Path(__file__).resolve().parent
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('proof',type=Path)
    p.add_argument('--capped',action='store_true');args=p.parse_args()
    record,build,proof=hosted_paths(ROOT,args.build,args.proof,env=os.environ,platform=sys.platform)
    diagnostic=proof.with_suffix('.diagnostics.log')
    if not args.capped:
        from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
        from deepthort_local.win_cpu_cap import run_capped,MAX_RAM_PERCENT
        code=run_capped([sys.executable,'-E',__file__,str(build),str(proof) ,'--capped'],cwd=str(ROOT),
                        percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,
                        fixed_ram_ceiling=True)
        if diagnostic.is_file():print(diagnostic.read_text('utf8')[-10000:],flush=True)
        raise SystemExit(code)
    from ci_live_broker_memory import owned_broker,wait_for_broker
    from deepthort_local.triad_profiles import ALL_PROFILES,smoke_verified
    from deepthort_local.triad_job import verify_root_cap
    from triad_server import request as broker_request
    verify_root_cap(include_cpu=True)
    if not all(smoke_verified(role,ROOT) for role in ALL_PROFILES):
        raise RuntimeError('All existing native broker models must already be provisioned and smoke verified')
    token=secrets.token_hex(32)
    def health():return broker_request(8765,'/health',token)
    def launched(process):
        wait_for_broker(health,pid=process.pid,alive=lambda:process.poll() is None)
        return probe(process,health,Path(os.environ['RUNNER_TEMP']))
    with diagnostic.open('x',encoding='utf8',buffering=1) as log,contextlib.redirect_stdout(log),contextlib.redirect_stderr(log):
        try:
            result=owned_broker([sys.executable,'-E',str(ROOT/'triad_server.py')],ROOT,
                                proof.with_suffix('.broker.log'),token,launched)
            result.update(platform='win32',source_commit=record['source_commit'],source_tree=record['source_tree'],
                          setup_sha256=record['setup_sha256'],model_revisions={role:ALL_PROFILES[role][2] for role in ROLES})
            with proof.open('x',encoding='utf8') as f:json.dump(result,f,indent=2)
        except BaseException:
            traceback.print_exc(file=log);raise


if __name__=='__main__':main()
