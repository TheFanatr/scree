from pathlib import Path
import sys
root=Path(sys.argv[1]);p=root/'isharescreen/gui/hosted_capability.py';s=p.read_text(encoding='utf-8-sig')
old='''def _read(path):
    _ordinary(path)
    with path.open("rb") as f:
        raw=f.read(4097)
'''
new='''def _read_windows_shared(path):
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
        if info.attributes&0x410 or info.links!=1 or info.size_high or info.size_low>4096:
            raise ValueError("Hosted receipt redirected or invalid")
        buf=C.create_string_buffer(4097);n=W.DWORD()
        if not k.ReadFile(handle,buf,4097,C.byref(n),None):
            raise OSError(C.get_last_error(),"Hosted receipt read failed")
        return buf.raw[:n.value]
    finally:k.CloseHandle(handle)

def _read(path):
    _ordinary(path)
    if os.name=="nt":raw=_read_windows_shared(path)
    else:
        with path.open("rb") as f:raw=f.read(4097)
'''
assert s.count(old)==1
p.write_text(s.replace(old,new),encoding='utf-8')
p=root/'isharescreen/frontend/desktop/hosted_surface.py';s=p.read_text(encoding='utf-8-sig')
s=s.replace('self.context=None;self.device=None;self.previous=None;self.ready=False','self.context=None;self.device=None;self.previous=None;self.ready=False\n        self._format=None;self._configured=False;self._configured_size=(0,0)')
s=s.replace('def poll(self):','def poll(self, *, resize=True):')
s=s.replace('if changed and self.context is not None:self.context.set_physical_size(*size)','if resize and active and self.context is not None and self._configured_size!=size:\n                self.context.set_physical_size(*size);self._configured_size=size')
s=s.replace('if min(self.size)>0:self.context.set_physical_size(*self.size)','if min(self.size)>0:\n            self.context.set_physical_size(*self.size);self._configured_size=self.size')
a=s.index('    def present(self, draw):');b=s.index('    def ready_notice',a)
s=s[:a]+'''    def configure(self,device,format):
        if self.context is None or self.closed:raise RuntimeError("Host target unavailable")
        self.device=device;self._format=format
        self.context.configure(device=device,format=format,alpha_mode="opaque")
        self._configured=True

    def _discard(self):
        # The public unconfigure operation discards the acquired texture; no
        # private WGPU API or presentation of pixels to a newly selected tab.
        if self.context is not None and self._configured:
            self.device.queue.on_submitted_work_done_sync()
            self.context.unconfigure();self._configured=False

    def present(self, draw):
        """Present iff the exact surface and state remain active after draw."""
        self.poll()
        if not self.active or self.closed:return False
        if self.context is None or self.device is None or self._format is None:raise RuntimeError("Host GPU unconfigured")
        if not self._configured:self.configure(self.device,self._format)
        observed=self.state["Sequence"];size=self.size
        texture=self.context.get_current_texture()
        draw(texture)
        self.poll(resize=False)
        if self.closed or not self.active or self.state["Sequence"]!=observed or self.size!=size:
            self._discard();return False
        self.context.present()
        if not self.ready:
            self.device.queue.on_submitted_work_done_sync()
            self.poll()
            if not self.active or self.closed or self.state["Sequence"]!=observed:return False
            self.ready=True
        return True

'''+s[b:]
s=s.replace('if self.context is not None:self.context.unconfigure()','if self.context is not None and self._configured:\n                self.device.queue.on_submitted_work_done_sync();self.context.unconfigure();self._configured=False')
p.write_text(s,encoding='utf-8')
p=root/'isharescreen/frontend/desktop/hosted_desktop.py';s=p.read_text(encoding='utf-8-sig').replace('context.configure(device=device,format=fmt,alpha_mode="opaque")','target.configure(device,fmt)')
p.write_text(s,encoding='utf-8')
