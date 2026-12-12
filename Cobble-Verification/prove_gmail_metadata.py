"""Verify Gmail metadata wiring and native credential storage with a fake provider."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

app,receipt=(Path(x).resolve() for x in sys.argv[1:])
RUN=r'''
import base64,json,sys
from pathlib import Path
from urllib.parse import parse_qs,urlsplit
app,state,mode=sys.argv[1:]
sys.path.insert(0,app)
from cobble.account_registry import Accounts
from cobble.state import State
from cobble.gmail_metadata import API,TOKEN,SCOPE
calls=[]

def fake_google(url,form=None,token=None):
    calls.append(url)
    if url==TOKEN:
        assert form['grant_type']=='refresh_token' and form['refresh_token']=='synthetic_refresh_only'
        return {'access_token':'synthetic_access_only','scope':SCOPE}
    assert token=='synthetic_access_only'
    parts=urlsplit(url)
    if parts.path.endswith('/profile'):
        return {'emailAddress':'simulated-owner@example.test'}
    params=parse_qs(parts.query)
    if parts.path.endswith('/messages'):
        assert params=={'labelIds':['INBOX','UNREAD'],'maxResults':['5']}
        return {'messages':[{'id':'abc123'}]}
    assert params['format']==['metadata'] and params['metadataHeaders']==['Subject']
    return {'payload':{'headers':[{'name':'Subject','value':'Verified synthetic unread subject'}]}}

accounts=Accounts(State(Path(state)),'project1',gmail_transport=fake_google)
ask='Show unread Gmail subjects.'
try:
    if mode=='save':
        grant={'client_id':'fake-desktop.apps.googleusercontent.com','client_secret':'synthetic_app_secret',
               'refresh_token':'synthetic_refresh_only','identity':'simulated-owner@example.test'}
        accounts.gmail.save(grant)
        secret=accounts.vault.target(accounts.gmail.alias).read_bytes()
        plaintext=base64.urlsafe_b64encode(json.dumps(grant,separators=(',',':'),ensure_ascii=True).encode())
        assert plaintext not in secret and b'synthetic_refresh_only' not in secret
    elif mode=='read':
        separate=Accounts(State(Path(state)),'other-project',gmail_transport=fake_google)
        try:
            assert separate.request(ask).result(timeout=5).startswith('No Gmail') and not calls
        finally:
            separate.close()
        assert accounts.request('Send Gmail') is None
        assert 'Verified synthetic unread subject' in accounts.request(ask).result(timeout=5)
        assert len(calls)==4
        accounts.gmail.revoke()
        assert accounts.request(ask).result(timeout=5).startswith('No Gmail') and len(calls)==4
    else:
        assert accounts.request(ask).result(timeout=5).startswith('No Gmail') and not calls
finally:
    accounts.close()
'''
assert sys.platform=='win32','DPAPI proof requires Windows'
with TemporaryDirectory(prefix='cobble-gmail-synthetic-') as folder:
    root=Path(folder).resolve(); state=root/'state.sqlite'
    for mode in ('save','read','check'):
        result=subprocess.run([sys.executable,'-I','-c',RUN,app,state,mode],capture_output=True,
                              encoding='utf-8',timeout=30)
        if result.returncode:
            raise RuntimeError(result.stderr)
    record={'platform':sys.platform,'synthetic_provider_only':True,'native_dpapi_after_restart':True,
            'fresh_token_used_with_explicit_metadata_only_permission':True,'other_project_rejected':True,
            'revoked_local_grant_blocked_after_restart':True,'real_google_account_not_touched':True,
            'app_archive_sha256':sha256(app.read_bytes()).hexdigest()}
    receipt.write_text(json.dumps(record,indent=2),encoding='utf-8');print(json.dumps(record))
