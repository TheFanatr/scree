"""Host-owned HWND GPU target. No GLFW window, reparenting or input authority."""
from __future__ import annotations
import ctypes as C
from ctypes import wintypes as W
import os, pathlib
from ...gui.hosted_capability import KEYS, select, _read, _ordinary, _integer, _token

class HostTarget:
    def __init__(self, env):
        self.cap = select({"hosted_surface":"on","frontend":"desktop"}, env)
        self.generation = int(env[KEYS[3]])
        self.nonce = env[KEYS[2]]
        if not (_integer(self.generation,1,2**31-1) and _token(self.nonce)):
            raise ValueError("Hosted viewer generation refused")
        self.u = C.WinDLL("user32",use_last_error=True)
        for name,args,result in (
            ("IsWindow",[W.HWND],W.BOOL),
            ("GetWindowThreadProcessId",[W.HWND,C.POINTER(W.DWORD)],W.DWORD),
            ("GetParent",[W.HWND],W.HWND),
            ("GetClientRect",[W.HWND,C.POINTER(W.RECT)],W.BOOL),
            ("GetWindowDpiAwarenessContext",[W.HWND],C.c_void_p),
            ("SetThreadDpiAwarenessContext",[C.c_void_p],C.c_void_p)):
            f=getattr(self.u,name);f.argtypes=args;f.restype=result
        self.closed=False;self.active=False;self.state=None;self.size=(0,0)
        self.context=None;self.device=None;self.previous=None;self.ready=False
        self._format=None;self._configured=False;self._configured_size=(0,0)
        self._owner()
        dpi=self.u.GetWindowDpiAwarenessContext(self.cap.window)
        if not dpi: raise RuntimeError("Host DPI unavailable")
        self.previous=self.u.SetThreadDpiAwarenessContext(dpi)
        if not self.previous: raise RuntimeError("Host DPI refused")
        try:self.poll()
        except BaseException:
            self.close();raise

    def _owner(self):
        pid=W.DWORD();h=self.cap.window
        if not self.u.IsWindow(h) or not self.u.GetWindowThreadProcessId(h,C.byref(pid)) or pid.value!=self.cap.owner_pid or pid.value==os.getpid() or not self.u.GetParent(h):
            raise RuntimeError("Host HWND ownership refused")

    def poll(self, *, resize=True):
        """Return True on valid activation/geometry transition; zero size suspends."""
        if self.closed:return False
        try:
            self._owner()
            cp=pathlib.Path(self.cap.claim_path);sp=pathlib.Path(self.cap.state_path)
            _ordinary(cp.parent,True);_ordinary(cp.parent.parent,True)
            c=_read(cp);s=_read(sp)
            if c!={"Schema":1,"HostPid":self.cap.owner_pid,"Window":self.cap.window,"Token":self.cap.token}:
                raise ValueError("Changed host claim")
            if set(s)!={"Schema","Token","Window","Sequence","Width","Height","Active","Revoked"} or s["Schema"]!=1 or s["Token"]!=self.cap.token or s["Window"]!=self.cap.window or not _integer(s["Sequence"],1,2**63-1) or not _integer(s["Width"],0,16384) or not _integer(s["Height"],0,16384) or type(s["Active"]) is not bool or type(s["Revoked"]) is not bool:
                raise ValueError("Invalid host state")
            if self.state and (s["Sequence"]<self.state["Sequence"] or (s["Sequence"]==self.state["Sequence"] and s!=self.state)):
                raise ValueError("Stale host state")
            if s["Revoked"]: self.close();return False
            r=W.RECT()
            if not self.u.GetClientRect(self.cap.window,C.byref(r)):raise RuntimeError("Host bounds unavailable")
            size=(s["Width"],s["Height"])
            active=s["Active"] and min(size)>0 and size==(r.right-r.left,r.bottom-r.top)
            changed=active and (not self.active or self.size!=size)
            self.state=s;self.active=active;self.size=size
            if resize and active and self.context is not None and self._configured_size!=size:
                self.context.set_physical_size(*size);self._configured_size=size
            return changed
        except (OSError,ValueError,RuntimeError,KeyError,TypeError):
            self.close();raise

    def create_context(self, wgpu):
        if self.closed or self.context is not None:raise RuntimeError("Host target unavailable")
        self._owner()
        self.context=wgpu.gpu.get_canvas_context({"window":self.cap.window})
        if min(self.size)>0:
            self.context.set_physical_size(*self.size);self._configured_size=self.size
        return self.context

    def configure(self,device,format):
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

    def ready_notice(self):
        if not self.ready or not self.active or self.closed:raise RuntimeError("No active completed present")
        return f"iShareScreen hosted-surface 1 {self.generation} {self.nonce} {self.cap.token} ready"

    def input_notice(self):
        if not self.ready or self.closed:raise RuntimeError("Hosted input requires actual ready producer")
        return f"iShareScreen hosted-input 1 {self.generation} {self.nonce} {self.cap.token} {os.getpid()}"

    def close(self):
        self.closed=True;self.active=False
        try:
            if self.context is not None and self._configured:
                self.device.queue.on_submitted_work_done_sync();self.context.unconfigure();self._configured=False
        finally:
            self.context=None
            if self.previous:
                self.u.SetThreadDpiAwarenessContext(self.previous);self.previous=None
