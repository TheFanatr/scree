from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text(encoding='utf-8-sig')
s=s.replace('def _read_windows_shared(path):','class _DetachedReceipt(Exception):pass\n\ndef _read_windows_shared(path):',1)
s=s.replace('if info.attributes&0x410 or info.links!=1 or info.size_high or info.size_low>4096:', 'if info.links==0:raise _DetachedReceipt()\n        if info.attributes&0x410 or info.links!=1 or info.size_high or info.size_low>4096:',1)
s=s.replace('return buf.raw[:n.value]','if not k.GetFileInformationByHandle(handle,C.byref(info)):\n            raise OSError(C.get_last_error(),"Hosted receipt post-read stat failed")\n        if info.links==0:raise _DetachedReceipt()\n        if info.links!=1:raise ValueError("Hosted receipt has multiple names")\n        return buf.raw[:n.value]',1)
s=s.replace('''    _ordinary(path)
    if os.name=="nt":raw=_read_windows_shared(path)
    else:
        with path.open("rb") as f:raw=f.read(4097)
''','''    if os.name=="nt":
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
''',1)
p.write_text(s,encoding='utf-8')
