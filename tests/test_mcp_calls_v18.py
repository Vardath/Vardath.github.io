import unittest
from deepthort_local.mcp_calls import validate_args
from deepthort_local.mcp_calls_probe import exercise

class MCPCallTests(unittest.TestCase):
    def test_loopback(self):
        result=exercise();self.assertEqual(result['status'],'passed',result)
    def test_closed_schema_subset(self):
        schema={'type':'object','properties':{'count':{'type':'integer','minimum':1,'maximum':3},'mode':{'type':'string','enum':['safe']}},'required':['count']}
        self.assertEqual(validate_args(schema,{'count':2}),{'count':2})
        for args in ({},{'count':True},{'count':4},{'count':2,'extra':1},{'count':2,'mode':'wrong'}):
            with self.assertRaises(ValueError):validate_args(schema,args)
        with self.assertRaises(ValueError):validate_args(dict(schema,allOf=[]),{'count':2})
        with self.assertRaises(ValueError):validate_args({'type':'object','properties':{'x':{'type':'array'}}},{'x':[]})

    def test_slow_approved_call_after_historical_receipt_ceiling(self):
        result=exercise(long_call=True)
        self.assertEqual(result['status'],'passed',result)

    def test_cancel_silent_local_call_without_replay(self):
        import json,threading
        from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
        from deepthort_local.local_mcp import Discovery
        cancel=threading.Event();release=threading.Event();calls=[]
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                msg=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                calls.append(msg['method']);cancel.set()
                release.wait(5)
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            client=Discovery(f'http://127.0.0.1:{server.server_port}/mcp',cancel.is_set)
            with self.assertRaises((OSError,ValueError)):
                client._exchange('tools/call',{'name':'fixture','arguments':{}})
            self.assertEqual(calls,['tools/call'])
        finally:
            release.set();server.shutdown();server.server_close();thread.join(3)
