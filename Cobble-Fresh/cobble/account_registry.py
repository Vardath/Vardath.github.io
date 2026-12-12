"""Explicit owner UI grants for scoped account metadata."""
from concurrent.futures import ThreadPoolExecutor
import re

from .account_vault import Vault
from .gmail_metadata import GmailMetadata
from .github_reader import CredentialUnavailable, GitHubReadError, GitHubReader, REPO

READ=re.compile(r'(?i)(?:please )?(?:inspect|look up|show me metadata for) (?:the )?github (?:repository|repo) ([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)[.!]?')

MAIL_READ=re.compile(r'(?i)(?:please )?(?:show|list) (?:me )?(?:my )?unread Gmail (?:inbox )?subjects[.!?]?')


class Accounts:
    def __init__(self, store, project, vault=None, transport=None, gmail_transport=None):
        self.store,self.project=store,project
        self.vault=vault or Vault(store.filename.parent)
        self.transport=transport
        self.gmail=GmailMetadata(project,self.vault,gmail_transport)
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='cobble-account')
        with store.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS account_read_grants ('
                       'project TEXT NOT NULL,repo TEXT NOT NULL,vault_alias TEXT,PRIMARY KEY(project,repo))')

    def alias(self, repository):
        from hashlib import sha256
        value=sha256((self.project+'\0'+repository.casefold()).encode()).hexdigest()
        return 'github-'+value[:32]

    def grant(self, repository, token=None):
        if not REPO.fullmatch(repository) or repository.split('/')[1] in ('.','..'):
            raise ValueError('Use an exact owner/repository name')
        repo=repository.casefold()
        alias=self.alias(repo)
        if token:
            self.vault.put(alias,token)
        else:
            self.vault.revoke(alias)
        with self.store.db() as db:
            db.execute('INSERT INTO account_read_grants VALUES (?,?,?) ON CONFLICT(project,repo) '
                       'DO UPDATE SET vault_alias=excluded.vault_alias',(self.project,repo,alias if token else None))

    def revoke(self, repository):
        if not REPO.fullmatch(repository):
            raise ValueError('Use an exact owner/repository name')
        repo=repository.casefold()
        self.vault.revoke(self.alias(repo))
        with self.store.db() as db:
            db.execute('DELETE FROM account_read_grants WHERE project=? AND repo=?',(self.project,repo))

    def request(self, text):
        if MAIL_READ.fullmatch(text.strip()):
            return self.pool.submit(self.gmail.unread_subjects)
        match=READ.fullmatch(text.strip().rstrip('.!?'))
        if not match:
            return None
        return self.pool.submit(self.describe,match[1])

    def describe(self, repo):
        normalized=repo.casefold()
        with self.store.db() as db:
            grant=db.execute('SELECT vault_alias FROM account_read_grants WHERE project=? AND repo=?',
                             (self.project,normalized)).fetchone()
        if grant is None:
            return 'No GitHub read grant for that repository. You can grant metadata access in Project Settings.'
        try:
            result=GitHubReader(self.vault,self.project,{(self.project,normalized,'repository_metadata_read')},
                                self.transport).inspect(repo,alias=grant['vault_alias'])
        except CredentialUnavailable:
            return 'The saved GitHub credential is unavailable. No request was sent. Reauthorize from Project Settings.'
        except GitHubReadError as error:
            if error.status==401 and grant['vault_alias']:
                return ('GitHub rejected the saved sign-in. Reconnect in Project Settings. '
                        'No repository metadata was read.')
            if error.status==404:
                return ('GitHub could not find that repository with the current permission. '
                        'Check its name and whether this account can read it.')
            if error.status==403:
                return ('GitHub refused or rate-limited that read. No repository metadata was read. '
                        'Check the account access before retrying.')
            return 'GitHub could not complete that repository read. No repository metadata was read.'
        except (ValueError,OSError,RuntimeError):
            return 'GitHub did not return authorized repository metadata. Check the repository identifier, connectivity and saved permission.'
        name=result['full_name']
        branch=result['default_branch']
        if not isinstance(branch,str) or len(branch)>253 or any(ord(x)<32 for x in branch):
            return f'Repository {name} is reachable; its default branch could not be verified.'
        access='private' if result['private'] is True else 'public' if result['private'] is False else 'visibility unknown'
        return f'GitHub confirmed {name} ({access}). Default branch: {branch}. Read only; nothing was changed.'

    def close(self):
        self.pool.shutdown(wait=False,cancel_futures=True)
