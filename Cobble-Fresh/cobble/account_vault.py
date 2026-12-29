"""Cobble-owned, user-level credential storage; no shared or legacy credentials."""
from pathlib import Path
import ctypes as c
import os
import re
import sys
from tempfile import NamedTemporaryFile

ALIAS=re.compile(r'[a-z][a-z0-9-]{1,48}\Z')


class WindowsProtector:
    """DPAPI user-scope encryption, with no plaintext on disk."""
    class Blob(c.Structure):
        _fields_=[('length',c.c_uint32),('data',c.POINTER(c.c_ubyte))]

    def transform(self, payload, decrypt=False):
        if sys.platform!='win32':
            raise OSError('A native Windows credential protector is not available')
        if not isinstance(payload,bytes) or not 0<len(payload)<=65536:
            raise ValueError('Invalid credential length')
        crypt=c.WinDLL('Crypt32',use_last_error=True)
        kernel=c.WinDLL('Kernel32',use_last_error=True)
        release=kernel.LocalFree
        release.argtypes=[c.c_void_p]
        release.restype=c.c_void_p
        buffer=(c.c_ubyte*len(payload)).from_buffer_copy(payload)
        source=self.Blob(len(payload),c.cast(buffer,c.POINTER(c.c_ubyte)))
        output=self.Blob()
        call=crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
        call.argtypes=[c.POINTER(self.Blob),c.c_void_p,c.c_void_p,c.c_void_p,c.c_void_p,c.c_uint32,c.POINTER(self.Blob)]
        call.restype=c.c_int
        try:
            if not call(c.byref(source),None,None,None,None,1,c.byref(output)):
                raise OSError('Windows credential protection did not succeed') from c.WinError(c.get_last_error())
            if not output.length or output.length>65536:
                raise ValueError('Credential record has an invalid length')
            return c.string_at(output.data,output.length)
        finally:
            c.memset(buffer,0,len(payload))
            if output.data:
                c.memset(output.data,0,output.length)
                release(output.data)

    def seal(self, payload):
        return self.transform(payload)

    def unseal(self, payload):
        return self.transform(payload, decrypt=True)


class Vault:
    def __init__(self, state_root, protector=None):
        self.root=Path(state_root).resolve()/'account-vault'
        self.protector=protector or WindowsProtector()

    def target(self, alias):
        if type(alias) is not str or not ALIAS.fullmatch(alias):
            raise ValueError('Unknown credential namespace')
        file=self.root/(alias+'.dpapi')
        if self.root.is_symlink() or file.is_symlink():
            raise ValueError('Credential store may not use links')
        return file

    def put(self, alias, token):
        if type(token) is not str or not token or len(token)>8000 or any(ord(x)<33 or ord(x)>126 for x in token):
            raise ValueError('Invalid credential')
        path=self.target(alias)
        sealed=self.protector.seal(token.encode('ascii'))
        self.root.mkdir(parents=True,exist_ok=True)
        temp=None
        try:
            with NamedTemporaryFile(prefix='credential-',dir=self.root,delete=False) as f:
                temp=Path(f.name)
                f.write(sealed);f.flush();os.fsync(f.fileno())
            os.replace(temp,path)
        finally:
            if temp:
                temp.unlink(missing_ok=True)

    def present(self, alias):
        return self.target(alias).is_file()

    def get(self, alias):
        path=self.target(alias)
        if path.stat().st_size>65536:
            raise ValueError('Credential record is too large')
        return self.protector.unseal(path.read_bytes()).decode('ascii')

    def revoke(self, alias):
        self.target(alias).unlink(missing_ok=True)
