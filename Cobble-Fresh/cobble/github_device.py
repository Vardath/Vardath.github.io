"""GitHub’s user-mediated device flow, requesting no additional OAuth scopes."""
from dataclasses import dataclass, field
import json
import re
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import build_opener, Request

from .github_reader import NoRedirects

CODE_URL='https://github.com/login/device/code'
TOKEN_URL='https://github.com/login/oauth/access_token'
VERIFY_URL='https://github.com/login/device'
CLIENT=re.compile(r'[A-Za-z0-9_.-]{6,128}\Z')
USER_CODE=re.compile(r'[A-Z0-9]{4,12}(?:-[A-Z0-9]{4,12})?\Z')
MAX_JSON=20000


@dataclass
class Challenge:
    user_code:str
    device_code:str=field(repr=False)
    client_id:str=field(repr=False)
    expires:float=field(repr=False)
    interval:int=field(repr=False)
    next_poll:float=field(repr=False)
    finished:bool=False


class DeviceFlow:
    def __init__(self,transport=None,clock=time.monotonic):
        self.transport=transport or build_opener(NoRedirects()).open
        self.clock=clock

    def _post(self,url,values):
        request=Request(url,data=urlencode(values).encode('ascii'),method='POST',
            headers={'Accept':'application/json','Content-Type':'application/x-www-form-urlencoded','User-Agent':'Cobble'})
        try:
            with self.transport(request,timeout=15) as response:
                raw=response.read(MAX_JSON+1)
        except HTTPError as error:
            raise RuntimeError(f'GitHub device authorization failed with HTTP {error.code}') from None
        if len(raw)>MAX_JSON:
            raise ValueError('GitHub returned an oversized authorization response')
        given=json.loads(raw)
        if type(given) is not dict:
            raise ValueError('GitHub returned an invalid authorization response')
        return given

    def begin(self,client_id):
        if not isinstance(client_id,str) or not CLIENT.fullmatch(client_id):
            raise ValueError('Enter the GitHub OAuth App Client ID, not a password, secret or token')
        info=self._post(CODE_URL,{'client_id':client_id,'scope':''})
        code,private,uri,n,wait=(info.get(k) for k in
                       ('user_code','device_code','verification_uri','expires_in','interval'))
        if (not isinstance(code,str) or not USER_CODE.fullmatch(code) or
                not isinstance(private,str) or not re.fullmatch(r'[A-Za-z0-9_-]{12,256}',private) or uri!=VERIFY_URL or
                type(n) is not int or not 1<=n<=1800 or type(wait) is not int or not 1<=wait<=120):
            raise ValueError('GitHub did not return a usable device code; check that Device Flow is enabled.')
        now=self.clock()
        return Challenge(code,private,client_id,now+n,wait,now+wait)

    def poll(self,challenge):
        now=self.clock()
        if challenge.finished:
            raise RuntimeError('This authorization has already ended')
        if now>=challenge.expires:
            challenge.finished=True
            raise RuntimeError('The GitHub device code expired')
        if now<challenge.next_poll:
            return None
        challenge.next_poll=now+challenge.interval
        answer=self._post(TOKEN_URL,{'client_id':challenge.client_id,'device_code':challenge.device_code,
                                   'grant_type':'urn:ietf:params:oauth:grant-type:device_code'})
        outcome=answer.get('error')
        if outcome=='authorization_pending':
            return None
        if outcome=='slow_down':
            challenge.interval+=5
            challenge.next_poll=self.clock()+challenge.interval
            return None
        challenge.finished=True
        if outcome:
            states={'access_denied':'GitHub authorization was declined',
                    'expired_token':'The GitHub device code expired',
                    'incorrect_client_credentials':'GitHub rejected the OAuth Client ID'}
            raise RuntimeError(states.get(outcome,'GitHub did not authorize this device'))
        token=answer.get('access_token')
        token_type=answer.get('token_type')
        if (not isinstance(token,str) or not re.fullmatch(r'[A-Za-z0-9_]{15,255}',token) or
                not isinstance(token_type,str) or token_type.lower()!='bearer' or answer.get('scope','')!=''):
            raise ValueError('GitHub did not return the expected no-additional-scopes credential')
        return token
