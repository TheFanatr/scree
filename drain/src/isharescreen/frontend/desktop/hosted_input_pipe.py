"""Read-only Windows pipe from the exact HWND owner. Bounded nonblocking
drain; no network, global input capture, or arbitrary file paths."""
from __future__ import annotations
import ctypes as C
from ctypes import wintypes as W
import json
from ...gui.hosted_capability import _token,_integer

class InputPipe:
    def __init__(self,token,generation,owner):
        if not (_token(token) and _integer(generation,1,2**31-1) and _integer(owner,1,2**32-1)):
            raise ValueError("Input pipe scope")
        self.k=C.WinDLL("kernel32",use_last_error=True)
        for name,args,result in (
            ("CreateFileW",[W.LPCWSTR,W.DWORD,W.DWORD,C.c_void_p,W.DWORD,W.DWORD,W.HANDLE],W.HANDLE),
            ("GetNamedPipeServerProcessId",[W.HANDLE,C.POINTER(W.ULONG)],W.BOOL),
            ("PeekNamedPipe",[W.HANDLE,C.c_void_p,W.DWORD,C.c_void_p,C.POINTER(W.DWORD),C.c_void_p],W.BOOL),
            ("ReadFile",[W.HANDLE,C.c_void_p,W.DWORD,C.POINTER(W.DWORD),C.c_void_p],W.BOOL),
            ("CloseHandle",[W.HANDLE],W.BOOL)):
            f=getattr(self.k,name);f.argtypes=args;f.restype=result
        self.handle=None;self.closed=False;self.buffer=bytearray()
        self.owner=owner;self.name=rf"\\.\pipe\iSS-host-input-{token}-{generation}"

    def connect(self):
        if self.closed:return False
        if self.handle is not None:return True
        h=self.k.CreateFileW(self.name,0x80000000,0,None,3,0,None)
        if h==C.c_void_p(-1).value:
            error=C.get_last_error()
            if error in (2,231):return False
            self.close();raise OSError(error,"Input pipe open failed")
        pid=W.ULONG()
        if not self.k.GetNamedPipeServerProcessId(h,C.byref(pid)) or pid.value!=self.owner:
            self.k.CloseHandle(h);self.close();raise ValueError("Wrong input pipe server owner")
        self.handle=h;return True

    def drain(self):
        if self.closed or self.handle is None:return []
        rows=[]
        try:
            available=W.DWORD()
            if not self.k.PeekNamedPipe(self.handle,None,0,None,C.byref(available),None):
                raise OSError(C.get_last_error(),"Input pipe disconnected")
            if available.value>65536:raise ValueError("Input queue bound")
            if available.value:
                n=W.DWORD();buff=C.create_string_buffer(min(available.value,16384))
                if not self.k.ReadFile(self.handle,buff,len(buff),C.byref(n),None) or n.value>len(buff):
                    raise OSError(C.get_last_error(),"Input pipe read failed")
                self.buffer.extend(buff.raw[:n.value])
            while b"\n" in self.buffer:
                i=self.buffer.index(10)
                if not 0<i<=1024 or len(rows)>=256:raise ValueError("Input row bound")
                row=json.loads(self.buffer[:i])
                del self.buffer[:i+1]
                if not isinstance(row,dict):raise ValueError("Input row not object")
                rows.append(row)
            if len(self.buffer)>1024:raise ValueError("Input partial row bound")
            return rows
        except (OSError,ValueError,TypeError):
            self.close();raise

    def close(self):
        self.closed=True;self.buffer.clear()
        if self.handle is not None:
            self.k.CloseHandle(self.handle);self.handle=None
