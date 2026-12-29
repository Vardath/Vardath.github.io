"""Exercise the replacement native broker's actual HTTP readiness contract.

Worker transport is a deterministic owned fixture; this does not claim model
inference. The retired Node/ONNX entrypoint must remain nonfunctional.
"""
import json
import shutil
import subprocess
import tempfile
import threading
import unittest
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, ProxyHandler, build_opener
from unittest.mock import patch

import triad_server as broker
from deepthort_local.triad_profiles import MODEL_ID,PROFILES

ROOT=Path(__file__).resolve().parents[1]
TOKEN='a'*32

def call(server,path,body=None,*,token=TOKEN):
    req=Request('http://127.0.0.1:'+str(server.server_port)+path,
                data=json.dumps(body).encode() if body is not None else None,
                headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'})
    with build_opener(ProxyHandler({})).open(req,timeout=8) as response:
        return json.load(response)

@contextmanager
def owned_server(pool):
    with tempfile.TemporaryDirectory() as folder,patch.object(broker,'ROOT',Path(folder)), \
         ThreadingHTTPServer(('127.0.0.1',0),broker.handler(pool,TOKEN,False)) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:yield server
        finally:server.shutdown();thread.join(3)

def body(role='implementation',tokens=8):
    return {'model':MODEL_ID,'triad_role':role,'messages':[{'role':'user','content':'Owned fixture'}],
            'max_tokens':tokens}

def children():
    return {role:(20+i,'worker-key',100+i,lambda:True) for i,role in enumerate(PROFILES)}

class LoaderStatusTests(unittest.TestCase):
    def test_readiness_and_chat_only_after_real_worker_message(self):
        pool=broker.Pool()
        fixture={'model':'implementation','choices':[{'message':{'content':'local test response'}}]}
        with owned_server(pool) as server,patch.object(broker,'request',return_value=fixture) as native:
            self.assertFalse(call(server,'/health')['ready'])
            self.assertEqual(call(server,'/health')['backend'],'native-openvino-ir-cpu')
            self.assertTrue(call(server,'/health')['offline'])
            with self.assertRaises(HTTPError) as denied:call(server,'/health',token='wrong-token')
            self.assertEqual(denied.exception.code,403)
            with self.assertRaises(HTTPError) as denied:call(server,'/v1/chat/completions',body())
            self.assertEqual(denied.exception.code,503)
            pool.children=children();pool.ready=True
            self.assertTrue(call(server,'/health')['ready'])
            native.assert_not_called()
            answer=call(server,'/v1/chat/completions',body())
            self.assertEqual((answer['model'],answer['triad_role']),(MODEL_ID,'implementation'))
            self.assertEqual(answer['choices'][0]['message']['content'],'local test response')
            native.assert_called_once()

    def test_dead_worker_reports_failure_without_inventing_ready_or_retrying(self):
        pool=broker.Pool();pool.ready=True;pool.role_restart_enabled=True
        pool.children=children()
        pool.children['implementation']=(21,'worker-key',101,lambda:False)
        with owned_server(pool) as server,patch.object(broker,'request') as native:
            status=call(server,'/health')
            self.assertFalse(status['ready'])
            self.assertFalse(status['models']['implementation']['resident'])
            with self.assertRaises(HTTPError) as failed:
                call(server,'/v1/chat/completions',body())
            self.assertEqual(failed.exception.code,500)
            self.assertEqual(json.load(failed.exception)['code'],'worker_exit')
            native.assert_not_called()
            self.assertFalse(pool.generating)

    @unittest.skipUnless(shutil.which('node'),'Node is needed only for the retired-entrypoint negative check')
    def test_retired_node_onnx_entrypoint_fails_fast_without_launching_worker(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);shutil.copy2(ROOT/'inference_server.mjs',base/'inference_server.mjs')
            (base/'inference_worker.mjs').write_text("throw new Error('UNEXPECTED OLD WORKER START');")
            result=subprocess.run(['node',str(base/'inference_server.mjs')],cwd=base,
                stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=8)
            self.assertNotEqual(result.returncode,0)
            self.assertIn('native OpenVINO only',result.stdout)
            self.assertNotIn('UNEXPECTED OLD WORKER START',result.stdout)

if __name__=='__main__':unittest.main()
