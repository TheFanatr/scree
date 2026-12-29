"""A local same-process Win32 presentation child for the actual WGPU renderer.

No external window enumeration, reparenting, input forwarding, remote session,
screen capture, network or arbitrary handle from a command line. The caller
creates its own native host and owns the child's presentation lifetime.
"""
from __future__ import annotations
import os, sys, ctypes
from ctypes import wintypes
import wgpu
from .workspace_render import compose

if sys.platform != "win32":
    raise RuntimeError("Windows native local presentation only")
u=ctypes.WinDLL("user32",use_last_error=True)
k=ctypes.WinDLL("kernel32",use_last_error=True)
def api(lib,name,args,ret):
    f=getattr(lib,name);f.argtypes=args;f.restype=ret;return f
owner=api(u,"GetWindowThreadProcessId",[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)],wintypes.DWORD)
getparent=api(u,"GetParent",[wintypes.HWND],wintypes.HWND)
iswindow=api(u,"IsWindow",[wintypes.HWND],wintypes.BOOL)
rect=api(u,"GetClientRect",[wintypes.HWND,ctypes.POINTER(wintypes.RECT)],wintypes.BOOL)
create=api(u,"CreateWindowExW",[wintypes.DWORD,wintypes.LPCWSTR,wintypes.LPCWSTR,wintypes.DWORD,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,wintypes.HWND,wintypes.HMENU,wintypes.HINSTANCE,wintypes.LPVOID],wintypes.HWND)
move=api(u,"MoveWindow",[wintypes.HWND,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,wintypes.BOOL],wintypes.BOOL)
destroy=api(u,"DestroyWindow",[wintypes.HWND],wintypes.BOOL)
module=api(k,"GetModuleHandleW",[wintypes.LPCWSTR],wintypes.HMODULE)
def pid(hwnd):
    p=wintypes.DWORD()
    return p.value if not owner(hwnd,ctypes.byref(p)) else p.value
def dimensions(hwnd):
    r=wintypes.RECT()
    if not rect(hwnd,ctypes.byref(r)):raise OSError("Local surface size unavailable")
    return r.right-r.left,r.bottom-r.top

class NativeChildSurface:
    def __init__(self, parent, adapter, device):
        self.parent=int(parent)
        self.device=device;self.hwnd=None;self.ctx=None
        # Only an already-created, same-process native host.
        if not iswindow(self.parent) or pid(self.parent)!=os.getpid():
            raise ValueError("Not our local parent")
        width,height=dimensions(self.parent)
        if width<2 or height<2:raise ValueError("Missing local parent viewport")
        # Own native child; leave the parent/window styles untouched.
        handle=create(0,"STATIC","Generated local presentation",0x40000000|0x10000000|0x04000000,
                      0,0,width,height,self.parent,None,module(None),None)
        if not handle:raise ctypes.WinError(ctypes.get_last_error())
        self.hwnd=int(handle)
        try:
            self._verify()
            self.ctx=wgpu.gpu.get_canvas_context({"platform":"windows","window":self.hwnd})
            self.ctx.set_physical_size(*dimensions(self.hwnd))
            self.format=self.ctx.get_preferred_format(adapter).removesuffix("-srgb")
            self.ctx.configure(device=device,format=self.format,alpha_mode="opaque")
        except BaseException:
            self.close()
            raise
    def _verify(self):
        if not self.hwnd or not iswindow(self.hwnd) or pid(self.hwnd)!=os.getpid() or not iswindow(self.parent) or pid(self.parent)!=os.getpid() or getparent(self.hwnd)!=self.parent:
            raise RuntimeError("Local surface ownership no longer verified")
    def resize(self,x,y,width,height):
        self._verify()
        pw,ph=dimensions(self.parent)
        if not all(type(v) is int for v in (x,y,width,height)) or min(x,y)<0 or min(width,height)<1 or x+width>pw or y+height>ph:
            raise ValueError("Local region outside its parent")
        if not move(self.hwnd,x,y,width,height,False):raise ctypes.WinError(ctypes.get_last_error())
        actual=dimensions(self.hwnd)
        self.ctx.set_physical_size(*actual)
        return actual
    def present(self,slots):
        self._verify()
        width,height=dimensions(self.hwnd)
        if min(width,height)<1:raise ValueError("Local viewport unavailable")
        self.ctx.set_physical_size(width,height)
        target=self.ctx.get_current_texture()
        # Compose into exact surface pixels; no copying of another window.
        compose(self.device,target.create_view(),target.width,target.height,slots(target.width,target.height))
        self.ctx.present()
        return target.width,target.height
    def close(self):
        try:
            if self.ctx is not None:self.ctx.unconfigure()
        finally:
            self.ctx=None
            if self.hwnd and iswindow(self.hwnd) and pid(self.hwnd)==os.getpid() and getparent(self.hwnd)==self.parent:
                destroy(self.hwnd)
            self.hwnd=None
