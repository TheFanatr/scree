"""Run-local hosted native viewer capability; no remote input or rendering here."""
from __future__ import annotations
import json, os, pathlib, re, secrets, stat
from dataclasses import dataclass

KEYS=("ISS_HOST_SURFACE_CLAIM","ISS_HOST_SURFACE_STATE","ISS_HOSTED_VIEWER_NONCE","ISS_HOSTED_VIEWER_GENERATION")
def _ordinary(path, directory=False):
    info=path.lstat()
    if getattr(info,"st_file_attributes",0)&0x400 or path.is_symlink():raise ValueError("Hosted surface path redirected.")
    if directory and not stat.S_ISDIR(info.st_mode):raise ValueError("Hosted scope not a directory.")
    if not directory and (not stat.S_ISREG(info.st_mode) or info.st_size>4096 or info.st_nlink!=1):raise ValueError("Hosted surface receipt not ordinary.")
class _DetachedReceipt(Exception):pass

def _read_windows_shared(path):
    # Atomically replaced host receipts must be readable without denying the
    # host's rename. Open the exact file without following final reparse points,
    # validate identity/size on the handle, and read only the bounded payload.
    import ctypes as C
    from ctypes import wintypes as W
    class Info(C.Structure):
        _fields_=[("attributes",W.DWORD),("creation",W.FILETIME),("access",W.FILETIME),
                  ("write",W.FILETIME),("volume",W.DWORD),("size_high",W.DWORD),
                  ("size_low",W.DWORD),("links",W.DWORD),("index_high",W.DWORD),("index_low",W.DWORD)]
    k=C.WinDLL("kernel32",use_last_error=True)
    k.CreateFileW.argtypes=[W.LPCWSTR,W.DWORD,W.DWORD,C.c_void_p,W.DWORD,W.DWORD,W.HANDLE];k.CreateFileW.restype=W.HANDLE
    k.GetFileInformationByHandle.argtypes=[W.HANDLE,C.POINTER(Info)];k.GetFileInformationByHandle.restype=W.BOOL
    k.ReadFile.argtypes=[W.HANDLE,C.c_void_p,W.DWORD,C.POINTER(W.DWORD),C.c_void_p];k.ReadFile.restype=W.BOOL
    k.CloseHandle.argtypes=[W.HANDLE];k.CloseHandle.restype=W.BOOL
    handle=k.CreateFileW(str(path),0x80000000,7,None,3,0x00200000,None)
    if handle==C.c_void_p(-1).value:raise OSError(C.get_last_error(),"Hosted receipt open failed")
    try:
        info=Info()
        if not k.GetFileInformationByHandle(handle,C.byref(info)):
            raise OSError(C.get_last_error(),"Hosted receipt stat failed")
        if info.links==0:raise _DetachedReceipt()
        if info.attributes&0x410 or info.links!=1 or info.size_high or info.size_low>4096:
            raise ValueError("Hosted receipt redirected or invalid")
        buf=C.create_string_buffer(4097);n=W.DWORD()
        if not k.ReadFile(handle,buf,4097,C.byref(n),None):
            raise OSError(C.get_last_error(),"Hosted receipt read failed")
        if not k.GetFileInformationByHandle(handle,C.byref(info)):
            raise OSError(C.get_last_error(),"Hosted receipt post-read stat failed")
        if info.links==0:raise _DetachedReceipt()
        if info.links!=1:raise ValueError("Hosted receipt has multiple names")
        return buf.raw[:n.value]
    finally:k.CloseHandle(handle)

def _read(path):
    if os.name=="nt":
        import time
        for attempt in range(16):
            try:
                raw=_read_windows_shared(path);break
            except _DetachedReceipt:
                if attempt==15:raise ValueError("Hosted receipt replacement did not settle")
                time.sleep(.001)
    else:
        _ordinary(path)
        with path.open("rb") as f:raw=f.read(4097)
    if len(raw)>4096:raise ValueError("Hosted surface receipt oversized.")
    result=json.loads(raw)
    if not isinstance(result,dict):raise ValueError("Hosted surface receipt invalid.")
    return result
def _integer(v,lo,hi):return type(v) is int and lo<=v<=hi
def _token(v):return isinstance(v,str) and re.fullmatch(r"[0-9a-f]{32}",v) is not None
@dataclass(frozen=True)
class HostedCapability:
    claim_path:str
    state_path:str
    token:str
    owner_pid:int
    window:int
    def child_env(self,env,generation):
        if not _integer(generation,1,2**31-1):raise ValueError("Hosted generation invalid.")
        nonce=secrets.token_hex(16)
        env.update(ISS_HOST_SURFACE_CLAIM=self.claim_path,ISS_HOST_SURFACE_STATE=self.state_path,
                   ISS_HOSTED_VIEWER_NONCE=nonce,ISS_HOSTED_VIEWER_GENERATION=str(generation))
        return nonce

def clean_child_env(env):
    return {k:v for k,v in env.items() if k not in KEYS}

def select(values,env,windows=None):
    """Explicit opt-in only; invalid capability refuses before replacing an old session."""
    if values.get("hosted_surface")!="on":
        return None
    if windows is None:windows=os.name=="nt"
    if not windows or env.get("ISS_NATIVE_WORKSPACE")!="1" or values.get("frontend","browser")!="desktop" or values.get("local_view_workspace")=="on":
        raise ValueError("Native in-app viewer requires the owned Windows desktop workspace; local views are separate.")
    try:
        metadata=pathlib.Path(env["ISS_PRESENTATION_TRACE_DIR"])
        claim=pathlib.Path(env["ISS_HOST_SURFACE_CLAIM"]);state=pathlib.Path(env["ISS_HOST_SURFACE_STATE"])
        root=metadata/"host-surface"
        if not metadata.is_absolute() or claim!=root/"claim.json" or state!=root/"state.json":raise ValueError("Hosted surface not in this run.")
        _ordinary(metadata,True);_ordinary(root,True)
        c=_read(claim);s=_read(state)
        if set(c)!={"Schema","HostPid","Window","Token"} or c["Schema"]!=1 or not _integer(c["HostPid"],1,2**32-1) or not _integer(c["Window"],1,2**63-1) or not _token(c["Token"]):raise ValueError("Hosted claim invalid.")
        if set(s)!={"Schema","Token","Window","Sequence","Width","Height","Active","Revoked"} or s["Schema"]!=1 or s["Token"]!=c["Token"] or s["Window"]!=c["Window"] or not _integer(s["Sequence"],1,2**63-1) or not _integer(s["Width"],0,16384) or not _integer(s["Height"],0,16384) or type(s["Active"]) is not bool or s["Revoked"] is not False:
            raise ValueError("Hosted state invalid or revoked.")
        return HostedCapability(str(claim),str(state),c["Token"],c["HostPid"],c["Window"])
    except (OSError,KeyError,ValueError,TypeError) as e:
        raise ValueError("Native hosted surface claim unavailable or refused.") from e
