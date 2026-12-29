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
def _read(path):
    _ordinary(path)
    with path.open("rb") as f:
        raw=f.read(4097)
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
