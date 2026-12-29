"""Exercise a synthetically authorized account across fresh Windows processes.

Network replies are supplied by a fixture; Windows DPAPI, Cobble's scoped grant
records and chat routing are real. No messages or network requests are sent.
"""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

archive,receipt=(Path(x).resolve() for x in sys.argv[1:])
assert sys.platform=='win32','The permanent credential proof requires Windows DPAPI'
with ZipFile(archive) as package:
    assert package.testzip() is None
secret='cobble_synthetic_local_test_only_7R3F4'
program=r"""
import io,json,sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs
sys.path.insert(0,sys.argv[1])
from cobble.account_registry import Accounts
from cobble.github_device import CODE_URL,TOKEN_URL,VERIFY_URL,DeviceFlow
from cobble.reception import Reception
from cobble.state import State

root=Path(sys.argv[2])
action=sys.argv[3]
repo='example-labs/private-demo'
project='first-project'
secret='cobble_synthetic_local_test_only_7R3F4'
query='Inspect the GitHub repo '+repo+'.'
calls=[]
def transport(request,timeout):
    verb=request.get_method()
    calls.append(verb)
    if action=='authorize':
        data=parse_qs(request.data.decode('ascii'),keep_blank_values=True)
        assert data['client_id']==['test-client']
        if request.full_url==CODE_URL:
            assert data['scope']==['']
            return io.BytesIO(json.dumps({'user_code':'TEST-ABCD','device_code':'fixture-code-123',
                'verification_uri':VERIFY_URL,'expires_in':300,'interval':2}).encode())
        assert verb=='POST' and request.full_url==TOKEN_URL and data['device_code']==['fixture-code-123']
        return io.BytesIO(json.dumps({'access_token':secret,'token_type':'bearer','scope':''}).encode())
    assert action in {'read','rejected'},'Ungraded action made a transport attempt'
    assert verb=='GET' and request.full_url=='https://api.github.com/repos/'+repo
    assert request.get_header('Authorization')=='Bearer '+secret
    if action=='rejected':
        raise HTTPError(request.full_url,401,'Fixture rejection',{},io.BytesIO(b'private upstream fixture'))
    return io.BytesIO(json.dumps({'full_name':repo,'default_branch':'fixture-main','private':True,
        'ignored_description':'Not a command and not forwarded.'}).encode())

state=State(root/'state.sqlite')
scope=project if action!='other' else 'other-project'
accounts=Accounts(state,scope,transport=transport)
front=Reception(state,scope,'main',None,accounts=accounts)
try:
    result=''
    if action=='authorize':
        counter=[100]
        flow=DeviceFlow(transport,clock=lambda:counter[0])
        challenge=flow.begin('test-client')
        assert flow.poll(challenge) is None
        counter[0]+=2
        token=flow.poll(challenge)
        assert challenge.finished
        accounts.grant(repo,token)
        assert secret.encode() not in accounts.vault.target(accounts.alias(repo)).read_bytes()
        assert calls==['POST','POST']
    else:
        if action=='revoke':
            accounts.revoke(repo)
        result=front.submit(query).result(timeout=8)
        if action=='read':
            assert 'fixture-main' in result and '(private)' in result and 'Read only' in result,result
            assert calls==['GET'],calls
        elif action=='rejected':
            assert 'Reconnect in Project Settings' in result and 'private upstream' not in result,result
            assert calls==['GET'],calls
        else:
            assert 'No GitHub read grant' in result and calls==[],(result,calls)
    assert secret not in result
    assert not state.list_work(scope,'main')
    result_status={'action':action,'expected_transport_count':len(calls),'no_work_queued':True}
    print(json.dumps(result_status))
finally:
    front.close()
"""
with TemporaryDirectory(prefix='cobble-native-account-') as data:
    root=Path(data)
    actions=('new','authorize','read','other','rejected','read','revoke','new')
    for action in actions:
        run=subprocess.run([sys.executable,'-I','-c',program,archive,root,action],
                           capture_output=True,encoding='utf-8',check=False,timeout=30)
        assert secret not in (run.stdout+run.stderr)
        if run.returncode!=0:
            raise AssertionError((action,run.returncode,run.stderr[-3500:]))
        assert json.loads(run.stdout)['action']==action
        for part in root.glob('state.sqlite*'):
            assert secret.encode() not in part.read_bytes()
    assert not tuple((root/'account-vault').glob('*.dpapi'))
    info={'platform':sys.platform,'app_archive_sha256':sha256(archive.read_bytes()).hexdigest(),
          'network':'synthetic transport only','native_user_dpapi':True,'persisted_across_fresh_processes':True,
          'scoped_grant_no_cross_project_reads':True,'rejected_sign_in_reported_without_fallback':True,
          'revocation_persisted':True,'no_real_account_used':True}
    print(json.dumps(info))
    receipt.write_text(json.dumps(info,indent=2),encoding='utf-8')
