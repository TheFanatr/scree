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

# A compatible connection record is intentionally still schema 1 without
# hosted_surface. Only the generation-bound companion holds that preference.
def _identity(st):
    if not stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode) or getattr(st,'st_file_attributes',0)&0x400 or st.st_nlink!=1 or st.st_ino<=0:
        raise SettingsError('workspace settings file identity unavailable')
    # Windows path-stat and descriptor-stat can report different ctime semantics; use comparable birthtime when exposed.
    birth=getattr(st,'st_birthtime_ns',st.st_ctime_ns)
    return (st.st_dev,st.st_ino,birth,st.st_mtime_ns,st.st_size)

def _read_pinned(path:Path,*,missing:bool=False):
    if not ordinary_file(path,missing=missing):return None
    before=_identity(path.lstat())
    with path.open('rb') as f:
        if _identity(os.fstat(f.fileno()))!=before:raise SettingsError('workspace settings replaced before read')
        raw=f.read(MAX_BYTES+1)
        if _identity(os.fstat(f.fileno()))!=before:raise SettingsError('workspace settings changed while reading')
    if _identity(path.lstat())!=before:raise SettingsError('workspace settings replaced after read')
    if len(raw)>MAX_BYTES:raise SettingsError('workspace settings too large')
    return raw,before,hashlib.sha256(raw).hexdigest()

def _decode(raw):
    try:return json.loads(raw)
    except (ValueError,UnicodeError) as e:raise SettingsError('workspace settings unreadable') from e

def _encoded(value):
    raw=(json.dumps(value,sort_keys=True,ensure_ascii=True,separators=(',',':'))+'\n').encode('ascii')
    if len(raw)>MAX_BYTES:raise SettingsError('workspace settings too large')
    return raw

def _base(raw):
    d=_decode(raw)
    if not isinstance(d,dict) or set(d)!={'schema','settings'} or type(d['schema']) is not int or d['schema']!=1 or not isinstance(d['settings'],dict):raise SettingsError('workspace settings schema')
    vals=normalize(d['settings'])
    legacy=dict(vals);legacy.pop('hosted_surface')
    inline='hosted_surface' in d['settings']
    if (vals if inline else legacy)!=d['settings']:raise SettingsError('workspace settings noncanonical or secret fields')
    return vals,inline

def _binding(mark):
    if mark is None:return None
    raw,identity,digest=mark
    d=_decode(raw)
    if (not isinstance(d,dict) or set(d)!={'schema','base_sha256','base_identity','hosted_surface'}
        or type(d['schema']) is not int or d['schema']!=1
        or not isinstance(d['base_sha256'],str) or len(d['base_sha256'])!=64 or any(c not in '0123456789abcdef' for c in d['base_sha256'])
        or not isinstance(d['base_identity'],list) or len(d['base_identity'])!=5 or any(type(v) is not int for v in d['base_identity'])
        or d['hosted_surface'] not in ('','on')):
        raise SettingsError('hosted workspace preference malformed')
    return d

class Store:
    def __init__(self,path:Path):
        self.root=safe_scope(path)
        self.file=path/'connection.json'
        self.lock=path/'connection.lock'
        self.hosted=path/'hosted-surface.json'

    def read(self)->tuple[str,dict[str,str]]:
        safe_scope(self.root)
        mark=_read_pinned(self.file,missing=True)
        if mark is None:return 'missing',{}
        raw,identity,digest=mark
        vals,inline=_base(raw)
        companion=_read_pinned(self.hosted,missing=True)
        binding=_binding(companion)
        # Legacy .32 inline preference is authoritative until the next explicit
        # compatible save. Otherwise a stale/absent companion never enables hosted.
        if not inline and binding is not None and binding['base_sha256']==digest and tuple(binding['base_identity'])==identity:
            vals=normalize(dict(vals,hosted_surface=binding['hosted_surface']))
        if _identity(self.file.lstat())!=identity:raise SettingsError('workspace settings replaced during read')
        if companion is not None:
            if _identity(self.hosted.lstat())!=companion[1]:raise SettingsError('hosted settings replaced during read')
        elif ordinary_file(self.hosted,missing=True):raise SettingsError('hosted settings appeared during read')
        # A content-only pin cannot distinguish same-byte legacy atomic saves.
        # Include file incarnation and companion revision; old versions still
        # use their original content hash on the compatible base.
        pin=hashlib.sha256(_encoded([digest,identity, None if companion is None else [companion[2],companion[1]]])).hexdigest()
        return pin,vals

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
    def _atomic(self,path,raw):
        safe_scope(self.root);ordinary_file(path,missing=True)
        fd,tmp=tempfile.mkstemp(prefix=path.stem+'-',suffix='.tmp',dir=self.root)
        try:
            with os.fdopen(fd,'wb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
            ordinary_file(path,missing=True);os.replace(tmp,path)
        finally:
            if os.path.exists(tmp):os.unlink(tmp)

    def save(self,expected:str,values:dict)->str:
        vals=normalize(values)
        base=dict(vals);mode=base.pop('hosted_surface')
        raw=_encoded({'schema':1,'settings':base})
        with self._locked():
            current,_=self.read()
            if expected!=current:raise SettingsError('workspace settings changed; refresh before saving')
            # Publish compatible ordinary connection settings first. If companion
            # publication fails, a former hosted preference cannot match the
            # replacement's file incarnation; the base remains readable.
            self._atomic(self.file,raw)
            actual,identity,digest=_read_pinned(self.file)
            if actual!=raw:raise SettingsError('workspace settings readback mismatch')
            companion=_encoded({'schema':1,'base_sha256':digest,'base_identity':identity,'hosted_surface':mode})
            self._atomic(self.hosted,companion)
            got,read=self.read()
            if read!=vals:raise SettingsError('workspace settings readback mismatch')
            return got

def configured()->Store|None:
    raw=os.environ.get('ISS_WORKSPACE_SETTINGS_DIR','')
    if not raw:return None
    return Store(Path(raw))

