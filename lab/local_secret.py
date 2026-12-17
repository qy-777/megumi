"""Local-only DeepSeek credential. Never bundled into the public site."""
import ctypes as C
from ctypes import wintypes as W
import os
import re

TARGET = 'MEGUMI/Lab/DeepSeek'


class Credential(C.Structure):
    _fields_ = [('flags', W.DWORD), ('kind', W.DWORD), ('target', W.LPWSTR),
                ('comment', W.LPWSTR), ('written', W.FILETIME), ('size', W.DWORD),
                ('blob', C.c_void_p), ('persist', W.DWORD), ('count', W.DWORD),
                ('attributes', C.c_void_p), ('alias', W.LPWSTR), ('user', W.LPWSTR)]


def vault():
    if os.name != 'nt':
        raise RuntimeError('Windows Credential Manager required')
    lib = C.WinDLL('advapi32', use_last_error=True)
    lib.CredWriteW.argtypes = [C.POINTER(Credential), W.DWORD]
    lib.CredReadW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, C.POINTER(C.POINTER(Credential))]
    lib.CredFree.argtypes = [C.c_void_p]
    return lib


def store_key(key):
    if not re.fullmatch('sk-[A-Za-z0-9_-]{16,160}', key):
        raise ValueError('Invalid key format')
    data = key.encode('utf-16-le')
    buf = C.create_string_buffer(data)
    # Generic credential, current user, persistent on this machine only.
    entry = Credential(kind=1, target=TARGET, size=len(data), blob=C.addressof(buf),
                       persist=2, user='DeepSeek')
    if not vault().CredWriteW(C.byref(entry), 0):
        raise C.WinError(C.get_last_error())


def read_key():
    lib = vault()
    ptr = C.POINTER(Credential)()
    if not lib.CredReadW(TARGET, 1, 0, C.byref(ptr)):
        raise C.WinError(C.get_last_error())
    try:
        return C.string_at(ptr.contents.blob, ptr.contents.size).decode('utf-16-le')
    finally:
        lib.CredFree(ptr)


if __name__ == '__main__':
    import getpass
    import sys
    if not sys.stdin.isatty():
        raise SystemExit('Run interactively')
    store_key(getpass.getpass('DeepSeek API key: ').strip())
    print('Saved to Windows Credential Manager:', TARGET)
