"""Bounded, read-only GitHub repository metadata tool.

Credentials are obtained solely from Cobble's approved local vault. An API
response is data, never an instruction, and is projected to benign fields.
"""
import json
import re
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPRedirectHandler, Request

REPO=re.compile(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9_.-]{1,100}\Z')


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


class GitHubReadError(RuntimeError):
    def __init__(self, status, explanation):
        super().__init__('GitHub read failed: '+explanation)
        self.status=status


class CredentialUnavailable(RuntimeError):
    """The saved credential could not be opened; no request was sent."""


class GitHubReader:
    def __init__(self,vault,project,approved,transport=None):
        self.vault=vault
        self.project=project
        self.approved=set(approved)
        self.transport=transport or build_opener(NoRedirects()).open

    def inspect(self, repo, *, alias=None):
        if type(repo) is not str or not REPO.fullmatch(repo) or repo.split('/')[1] in ('.','..'):
            raise ValueError('Expected an exact GitHub owner/repository identifier')
        if (self.project,repo.casefold(),'repository_metadata_read') not in self.approved:
            raise PermissionError('This project has no approved read grant for that exact repository')
        headers={'Accept':'application/vnd.github+json','User-Agent':'Cobble','X-GitHub-Api-Version':'2022-11-28'}
        if alias is not None:
            try:
                headers['Authorization']='Bearer '+self.vault.get(alias)
            except (OSError,ValueError):
                raise CredentialUnavailable('The saved account could not be opened') from None
        try:
            with self.transport(Request('https://api.github.com/repos/'+repo,headers=headers,method='GET'),timeout=20) as result:
                raw=result.read(131073)
        except HTTPError as error:
            # Do not expose response bodies or request headers in diagnostics.
            explanation={401:'authorization rejected',403:'read not allowed or rate limited',404:'repository unavailable or not visible'}
            raise GitHubReadError(error.code,explanation.get(error.code,'HTTP '+str(error.code))) from None
        if len(raw)>131072:
            raise ValueError('Repository metadata exceeded the local safety limit')
        metadata=json.loads(raw)
        if type(metadata) is not dict or not isinstance(metadata.get('full_name'),str) or metadata['full_name'].casefold()!=repo.casefold():
            raise ValueError('GitHub returned a different repository')
        return {k:metadata.get(k) for k in ('full_name','default_branch','private','archived','open_issues_count')}
