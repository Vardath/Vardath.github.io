"""Hosted test-only mock transport; no external API, credentials or product changes."""
import json, os, sys, time, threading
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from types import SimpleNamespace
ROOT=Path(sys.argv[1]).resolve(strict=True)
OUT=Path(sys.argv[2]).resolve(strict=True)
assert os.name=='nt' and os.environ.get('GITHUB_ACTIONS')=='true'
TEMP=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
assert ROOT.is_relative_to(TEMP) and OUT.is_relative_to(TEMP)
sys.path.insert(0,str(ROOT))
from deepthort_local import gpt_watchdog as g
KEY='sk-test_only_fixture_12345678901234567890'
MODEL='gpt-4.1-mini'
ADVICE='Simulated advisory only: review diagnostic counts; no changes requested.'
calls=[]
class Response:
    status=200
    def getheader(self,*a):return 'application/json'
    def read(self,n):
        return json.dumps({'status':'completed','output':[{'type':'message','role':'assistant','content':[{'type':'output_text','text':ADVICE}]}],'usage':{'input_tokens':10,'output_tokens':9}}).encode()
class Connection:
    def __init__(self,host,timeout):
        assert host==g.HOST and timeout==60
    def request(self,method,path,body,headers):
        assert method=='POST' and path==g.ENDPOINT and headers['Authorization']=='Bearer '+KEY
        payload=json.loads(body);assert not payload['store'] and 'tools' not in payload and KEY not in body.decode()
        summary=json.loads(payload['input']);g._validate_summary(summary)
        assert 'fixture private' not in body.decode()
        calls.append(summary)
    def getresponse(self): return Response()
    def close(self):pass
def ui_probe():
    import tkinter as tk
    from tkinter import ttk
    from deepthort_local.gpt_watchdog_dialog import show
    from deepthort_local.job_queue import JobStore
    from deepthort_local.conversation_workflow import ConversationStore
    from deepthort_local.developer_status import status
    start=len(calls)
    with TemporaryDirectory(dir=TEMP) as td:
        td=Path(td);jobs=JobStore(td/'jobs.sqlite3');requests=ConversationStore(td/'conversations.sqlite3')
        ident=jobs.submit('fixture-project','fixture-chat','chat','fixture private content')
        assert jobs.change(ident,'running','Fixture active',allowed=('queued',))
        root=tk.Tk()
        try:
            root._project_key=lambda:'fixture-project';root.current_chat='fixture-chat';root.jobs=jobs;root.conversations=requests
            def descendants(w):
                for c in w.winfo_children():
                    yield c;yield from descendants(c)
            with patch('deepthort_local.gpt_watchdog_dialog.messagebox.askyesno',return_value=True),patch.object(g.http.client,'HTTPSConnection',Connection):
                show(root,td);root.update()
                dialog=root._gpt_watchdog_dialog
                btn={w.cget('text'):w for w in descendants(dialog) if isinstance(w,ttk.Button)}
                entry=[w for w in descendants(dialog) if isinstance(w,ttk.Entry)]
                assert str(btn['Check now'].cget('state'))=='disabled' and len(calls)==start
                entry[0].insert(0,KEY);btn['Enable'].invoke();root.update()
                assert entry[0].get()=='' and str(btn['Check now'].cget('state'))=='normal'
                btn['Check now'].invoke()
                deadline=time.monotonic()+10
                while len(calls)==start and time.monotonic()<deadline:root.update();time.sleep(.05)
                assert len(calls)==start+1 and calls[-1]['selected_scope']['jobs']['states']=={'running':1}
                assert jobs.change(ident,'responded','Local task completed','fixture result',allowed=('running',))
                text_widgets=[w for w in descendants(dialog) if isinstance(w,tk.Text)]
                while ADVICE not in text_widgets[0].get('1.0','end') and time.monotonic()<deadline:root.update();time.sleep(.05)
                assert ADVICE in text_widgets[0].get('1.0','end')
                assert jobs.get(ident)['state']=='responded'
                btn['Stop'].invoke();root.update();assert str(btn['Check now'].cget('state'))=='disabled'
                btn['Close'].invoke();root.update();assert root._gpt_watchdog_dialog is None
        finally:root.destroy()
    return {'simulated_http_request':True,'actual_tk_advice_displayed':True,'local_queue_completed':True,'secret_excluded':True}
def main():
    evidence=OUT/'Watchdog-simulated-observations.jsonl';ready=OUT/'Watchdog-simulated-ready.json';stop=OUT/'Watchdog-simulated-stop'
    ui=ui_probe() if '--ui' in sys.argv else None
    session=g.Session(KEY,MODEL,1,1000,reviewer=lambda key,model,summary:g.review(key,model,summary,connection_factory=Connection))
    start=time.time();ticks=0
    with evidence.open('x',encoding='utf8') as stream:
        while True:
            summary=g.snapshot(ROOT/'state')
            result=session.check(summary,manual=True)
            assert result and result['advice']==ADVICE
            ticks+=1
            stream.write(json.dumps({'timestamp':time.time(),'attempt':session.attempts,'diagnostic_counts':summary,'advice_received':True,'external_requests':0})+'\n');stream.flush()
            if ticks==1:ready.write_text(json.dumps({'mode':'simulated-connected','receipt':ui,'external_requests':0}),encoding='utf8')
            # Force a concluding observation even if a short job completes quickly.
            if stop.exists() and ticks>=2:break
            for _ in range(60):
                if stop.exists():break
                time.sleep(.5)
    session.stop()
    (OUT/'Watchdog-simulated-complete.json').write_text(json.dumps({'mode':'simulated-connected','calls':ticks,'start':start,'end':time.time(),'stopped':session.stopped,'real_api_requests':0,'actual_ui_probe':ui}),encoding='utf8')
if __name__=='__main__':main()
