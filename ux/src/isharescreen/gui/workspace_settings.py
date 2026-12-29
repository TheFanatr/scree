# SPDX-License-Identifier: AGPL-3.0-or-later
"""Optional native-host supplied per-workspace preferences (no credentials)."""
from __future__ import annotations
import contextlib, hashlib, json, os, stat, tempfile
from pathlib import Path
from .matrix import LaunchMatrix, CHOICES, DEFAULTS
MAX_BYTES = 16384
TEXT = ('host','user','frontend','decoder','matrix_qsv_queue_ms',*CHOICES)
FLAGS = ('audio','curtain','local_view_workspace','hosted_surface','matrix_qsv','matrix_qsv_ack')
class SettingsError(ValueError): pass

def safe_scope(path: Path) -> Path:
    if not path.is_absolute(): raise SettingsError('workspace settings directory must be absolute')
    for part in (*reversed(path.parents),path):
        st=part.lstat()
        if not stat.S_ISDIR(st.st_mode) or stat.S_ISLNK(st.st_mode) or getattr(st,'st_file_attributes',0)&0x400:
            raise SettingsError('workspace settings directory is redirected')
    return path

def normalize(values: dict) -> dict[str,str]:
    # Only explicit reusable preferences. No password, record/capture consent,
    # session choice, diagnostics, host tokens or arbitrary submitted form data.
    out={}
    for key,limit in [('host',255),('user',128)]:
        value=values.get(key,'')
        if not isinstance(value,str) or not value.strip() or len(value)>limit or any(ord(c)<32 or ord(c)==127 for c in value):
            raise SettingsError('invalid saved connection fields')
        out[key]=value.strip()
    frontend=values.get('frontend','browser')
    if frontend not in ('browser','desktop'): raise SettingsError('invalid saved viewer')
    out['frontend']=frontend
    policy=LaunchMatrix.parse(values)
    for key in CHOICES:out[key]=getattr(policy,key)
    out['decoder']=policy.decoder
    out['matrix_qsv_queue_ms']=str(policy.qsv_queue_ms)
    for key in FLAGS:
        raw=values.get(key,'')
        if raw not in ('','on'):raise SettingsError('invalid saved option')
        out[key]=raw
    if frontend!='desktop' and (out['local_view_workspace'] or out['hosted_surface']):
        raise SettingsError('local and hosted views require native desktop')
    if out['local_view_workspace'] and out['hosted_surface']:raise SettingsError('hosted and extra local views are mutually exclusive')
    if not policy.qsv_recovery:out['matrix_qsv_ack']=''
    return out

def ordinary_file(path:Path, *, missing:bool=False):
    try:st=path.lstat()
    except FileNotFoundError:
        if missing:return False
        raise
    if not stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode) or getattr(st,'st_file_attributes',0)&0x400 or st.st_nlink!=1:raise SettingsError('redirected workspace settings file')
    return True

class Store:
    def __init__(self,path:Path):self.root=safe_scope(path);self.file=path/'connection.json';self.lock=path/'connection.lock'
    def read(self)->tuple[str,dict[str,str]]:
        safe_scope(self.root)
        if not ordinary_file(self.file,missing=True):return 'missing',{}
        with self.file.open('rb') as f:raw=f.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:raise SettingsError('workspace settings too large')
        try:d=json.loads(raw)
        except (ValueError,UnicodeError) as e:raise SettingsError('workspace settings unreadable') from e
        if not isinstance(d,dict) or set(d)!={'schema','settings'} or d['schema']!=1 or not isinstance(d['settings'],dict):raise SettingsError('workspace settings schema')
        vals=normalize(d['settings'])
        legacy=dict(vals);legacy.pop('hosted_surface',None)
        if vals!=d['settings'] and not ('hosted_surface' not in d['settings'] and legacy==d['settings']):raise SettingsError('workspace settings noncanonical or secret fields')
        return hashlib.sha256(raw).hexdigest(),vals
    @contextlib.contextmanager
    def _locked(self):
        safe_scope(self.root);ordinary_file(self.lock,missing=True)
        with self.lock.open('a+b') as f:
            ordinary_file(self.lock)
            if os.name=='nt':
                import msvcrt
                f.seek(0)
                # OS owns lock lifetime; no stale lock after process exit.
                try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
                except OSError as e:raise SettingsError('workspace settings busy') from e
                try:yield
                finally:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
            else:
                import fcntl
                try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
                except OSError as e:raise SettingsError('workspace settings busy') from e
                try:yield
                finally:fcntl.flock(f,fcntl.LOCK_UN)
    def save(self,expected:str,values:dict)->str:
        vals=normalize(values);raw=(json.dumps({'schema':1,'settings':vals},sort_keys=True,ensure_ascii=True,separators=(',',':'))+'\n').encode('ascii')
        if len(raw)>MAX_BYTES:raise SettingsError('workspace settings too large')
        with self._locked():
            current,_=self.read()
            if expected!=current:raise SettingsError('workspace settings changed; refresh before saving')
            fd,tmp=tempfile.mkstemp(prefix='connection-',suffix='.tmp',dir=self.root)
            try:
                with os.fdopen(fd,'wb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
                ordinary_file(self.file,missing=True);os.replace(tmp,self.file)
            finally:
                if os.path.exists(tmp):os.unlink(tmp)
            got,read=self.read()
            if read!=vals:raise SettingsError('workspace settings readback mismatch')
            return got

def configured()->Store|None:
    raw=os.environ.get('ISS_WORKSPACE_SETTINGS_DIR','')
    if not raw:return None
    return Store(Path(raw))
