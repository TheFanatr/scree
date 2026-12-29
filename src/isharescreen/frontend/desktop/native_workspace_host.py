"""Same-process native local workspace host for independent GPU renderers.

Only local window chrome and presentation; no session management, transport,
remote input hooks, screen capture, cross-process handles or reparenting.
"""
from __future__ import annotations
import ctypes, os, re, threading
from ctypes import wintypes
from .native_child_surface import api,u,k,owner,create,move,destroy,module,pid,dimensions,iswindow,NativeChildSurface

LRESULT=ctypes.c_ssize_t
WNDPROC=ctypes.WINFUNCTYPE(LRESULT,wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM)
class WNDCLASSW(ctypes.Structure):
    _fields_=[("style",wintypes.UINT),("lpfnWndProc",WNDPROC),("cbClsExtra",ctypes.c_int),("cbWndExtra",ctypes.c_int),
             ("hInstance",wintypes.HINSTANCE),("hIcon",wintypes.HICON),("hCursor",wintypes.HANDLE),("hbrBackground",wintypes.HBRUSH),
             ("lpszMenuName",wintypes.LPCWSTR),("lpszClassName",wintypes.LPCWSTR)]
register=api(u,"RegisterClassW",[ctypes.POINTER(WNDCLASSW)],wintypes.ATOM)
unregister=api(u,"UnregisterClassW",[wintypes.LPCWSTR,wintypes.HINSTANCE],wintypes.BOOL)
default=api(u,"DefWindowProcW",[wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM],LRESULT)
text=api(u,"SetWindowTextW",[wintypes.HWND,wintypes.LPCWSTR],wintypes.BOOL)
enable=api(u,"EnableWindow",[wintypes.HWND,wintypes.BOOL],wintypes.BOOL)
show=api(u,"ShowWindow",[wintypes.HWND,ctypes.c_int],wintypes.BOOL)
msg=api(u,"SendMessageW",[wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM],LRESULT)
client_to_screen=api(u,"ClientToScreen",[wintypes.HWND,ctypes.POINTER(wintypes.POINT)],wintypes.BOOL)
get_window_rect=api(u,"GetWindowRect",[wintypes.HWND,ctypes.POINTER(wintypes.RECT)],wintypes.BOOL)
setfocus=api(u,"SetFocus",[wintypes.HWND],wintypes.HWND)
getfocus=api(u,"GetFocus",[],wintypes.HWND)
next_tab=api(u,"GetNextDlgTabItem",[wintypes.HWND,wintypes.HWND,wintypes.BOOL],wintypes.HWND)
getmessage=api(u,"GetMessageW",[ctypes.POINTER(wintypes.MSG),wintypes.HWND,wintypes.UINT,wintypes.UINT],ctypes.c_int)
postquit=api(u,"PostQuitMessage",[ctypes.c_int],None)
peekmessage=api(u,"PeekMessageW",[ctypes.POINTER(wintypes.MSG),wintypes.HWND,wintypes.UINT,wintypes.UINT,wintypes.UINT],wintypes.BOOL)
dialog_message=api(u,"IsDialogMessageW",[wintypes.HWND,ctypes.POINTER(wintypes.MSG)],wintypes.BOOL)
translate=api(u,"TranslateMessage",[ctypes.POINTER(wintypes.MSG)],wintypes.BOOL)
dispatch=api(u,"DispatchMessageW",[ctypes.POINTER(wintypes.MSG)],LRESULT)
WM_COMMAND=0x111
WM_SIZE=0x5
WM_CLOSE=0x10
WM_GETMINMAXINFO=0x24
class MINMAXINFO(ctypes.Structure):
    _fields_=[(name,wintypes.POINT) for name in ("reserved","maxSize","maxPosition","minTrack","maxTrack")]
WM_DESTROY=0x2
BM_CLICK=0xF5
WS_CHILD=0x40000000
WS_VISIBLE=0x10000000
WS_TABSTOP=0x10000
WS_CLIPCHILDREN=0x02000000
WS_OVERLAPPEDWINDOW=0x00CF0000

class WorkspaceHost:
    """Own one native surface and multiple immutable local presentation sources."""
    def __init__(self, adapter, device, *, visible=False, readonly=False, slots=(("a","Sample A"),("b","Sample B"))):
        slots=tuple(slots)
        if not 1<=len(slots)<=8 or len({k for k,_ in slots})!=len(slots) or any(not re.fullmatch(r"[a-z][a-z0-9_]{0,15}",k) or k in ("close","status") or not isinstance(label,str) or not 1<=len(label)<=16 or any(ord(c)<32 for c in label) for k,label in slots):
            raise ValueError("Invalid local presentation slot descriptors")
        self.labels=dict(slots);self.codes={201+i:k for i,(k,_) in enumerate(slots)};self.codes[230]="close"
        self.sources={};self._tickets={};self._view_crops={};self._view_frames={};self._source_owners={};self.source_factory=None;self.view_reopener=None;self.active=None;self.present_count=0;self.error=None;self.hwnd=None;self.surface=None;self.controls={};self.visible=visible;self.readonly=bool(readonly);self._owner_thread=threading.get_ident()
        self._class=f"iSSLocalWorkspace_{os.getpid()}_{id(self)}"
        self._instance=module(None)
        self._proc=WNDPROC(self._window_proc)
        wc=WNDCLASSW(0,self._proc,0,0,self._instance,None,None,6,None,self._class)
        if not register(ctypes.byref(wc)):raise ctypes.WinError(ctypes.get_last_error())
        try:
            hwnd=create(0x00010000,self._class,"iShareScreen · Local read-only views" if self.readonly else "iShareScreen · Local presentation workspace",WS_OVERLAPPEDWINDOW|WS_CLIPCHILDREN,60,60,830,580,None,None,self._instance,None)
            if not hwnd:raise ctypes.WinError(ctypes.get_last_error())
            self.hwnd=int(hwnd)
            if pid(self.hwnd)!=os.getpid():raise RuntimeError("Not our window")
            # Controls are local chrome only and never forward keyboard/mouse to renderers.
            for code,key in self.codes.items():
                self._control(key,code,"BUTTON",self.labels.get(key,"Close selected"),True)
            self._control("status",231,"STATIC","Generated local content only",False)
            self.surface=NativeChildSurface(self.hwnd,adapter,device)
            self.layout()
            if visible:show(self.hwnd,5)
        except BaseException:
            self.close();raise
    def _control(self,name,code,cls,label,tab):
        w=create(0,cls,label,WS_CHILD|WS_VISIBLE|(WS_TABSTOP if tab else 0),0,0,1,1,self.hwnd,wintypes.HMENU(code),self._instance,None)
        if not w:raise ctypes.WinError(ctypes.get_last_error())
        self.controls[name]=int(w)
    def _window_proc(self,hwnd,message,wparam,lparam):
        try:
            if message==WM_GETMINMAXINFO and lparam:
                info=ctypes.cast(lparam,ctypes.POINTER(MINMAXINFO)).contents;info.minTrack.x=480;info.minTrack.y=420;return 0
            if message==WM_COMMAND and self.hwnd==int(hwnd) and self.surface:
                code=int(wparam)&0xffff
                expected=self.codes.get(code)
                if expected and (int(wparam)>>16)==0 and int(lparam)==self.controls[expected] and pid(int(lparam))==os.getpid():
                    if expected=="close":self.remove_selected()
                    else:self.select(expected)
                    return 0
            if message==WM_SIZE and self.surface and self.hwnd==int(hwnd):
                self.layout();return 0
            if message==WM_CLOSE and self.hwnd==int(hwnd):
                self.close();return 0
        except BaseException as e:
            self.error=e
            return 0
        return default(hwnd,message,wparam,lparam)
    def put(self,key,renderer,*,crop=None):
        if key not in self.labels or key in self.sources:raise ValueError("Invalid or occupied local slot")
        if any(renderer is r for r in self.sources.values()):raise ValueError("Renderer may not cross scopes")
        self._put(key,renderer,crop,None)

    def put_view(self,key,frames,*,crop=None):
        """Explicitly share a current decoded-frame source across named views.
        An independently constructed generation cannot alias a renderer.
        """
        from .presentation_frames import FramePresentation
        if not isinstance(frames,FramePresentation):raise ValueError("Unknown decoded source")
        renderer=frames.renderer
        for other,r in self.sources.items():
            if r is renderer and (self._view_frames.get(other) is not frames or other in self._source_owners):raise ValueError("Conflicting source incarnation")
        self._put(key,renderer,crop,frames)

    def put_source(self,key,source,*,crop=None):
        from .presentation_frames import PresentationSource
        if not isinstance(source,PresentationSource):raise ValueError("Unknown presentation owner")
        frames=source.current;renderer=frames.renderer
        for other,existing in self.sources.items():
            if existing is renderer and (self._view_frames.get(other) is not frames or self._source_owners.get(other) is not source):
                raise ValueError("Conflicting source owner")
        self._put(key,renderer,crop,frames,source)

    def rebind_source(self,source,expected_ticket,crops):
        """Rebind ALL named views atomically after explicit owner replacement.

        Old slot callback tickets cease to be authoritative. Crop association
        is supplied explicitly for the new canvas, never carried over by guess.
        """
        keys={k for k,v in self._source_owners.items() if v is source}
        if not keys or set(crops)!=keys:raise ValueError("Incomplete replacement scope")
        old={self._view_frames[k] for k in keys}
        if len(old)!=1 or next(iter(old)).ticket is not expected_ticket:raise ValueError("Stale source view generation")
        frames=source.current;renderer=frames.renderer
        if frames in old or any(r is renderer for k,r in self.sources.items() if k not in keys):raise ValueError("Conflicting canvas replacement")
        for crop in crops.values():self._validate_crop(crop,renderer)
        # Validate every binding before mutating any view.
        for key in keys:
            self.sources[key]=renderer;self._view_frames[key]=frames;self._view_crops[key]=crops[key];self._tickets[key]=object()
        self._update()

    @staticmethod
    def _validate_crop(crop,renderer=None):
        if crop is not None and (not isinstance(crop,tuple) or len(crop)!=4 or not all(type(x) is int for x in crop) or min(crop[:2])<0 or min(crop[2:])<=0):raise ValueError("Invalid local view crop")

        if crop is not None and renderer is not None:
            w,h=renderer.content_dims()
            if crop[0]+crop[2]>w or crop[1]+crop[3]>h:raise ValueError("Crop outside new canvas")

    def _put(self,key,renderer,crop,frames,owner=None):
        if key not in self.labels or key in self.sources:raise ValueError("Invalid or occupied local slot")
        self._validate_crop(crop,renderer if owner is not None else None)
        if owner is not None:self._source_owners[key]=owner
        self.sources[key]=renderer;self._tickets[key]=object();self._view_crops[key]=crop;self._view_frames[key]=frames
        if self.active is None:self.active=key
        self._update()
    def select(self,key):
        if key not in self.labels:raise ValueError("Unknown local slot")
        if key not in self.sources:
            if self.view_reopener is not None:
                # Reopen an already-owned local view, never create a session.
                if not self.view_reopener(key) or key not in self.sources:return
            elif self.source_factory is not None:
                self.put(key,self.source_factory(key))
            else:return
        self.active=key
        self._update()
    def remove_selected(self):
        if self.active is not None:
            self.sources.pop(self.active,None);self._tickets.pop(self.active,None);self._view_crops.pop(self.active,None);self._view_frames.pop(self.active,None);self._source_owners.pop(self.active,None)
        self.active=next(iter(self.sources),None);self._update()
    def _update(self):
        if not self.hwnd:return
        self._update_status()
        for key in self.labels:
            text(self.controls[key],(("• " if self.active==key else "")+self.labels[key]) if key in self.sources else "Open "+self.labels[key])
            enable(self.controls[key],key in self.sources or self.source_factory is not None or self.view_reopener is not None)
        enable(self.controls["close"],self.active is not None)
        self.redraw()
    def layout(self):
        if not self.surface:return
        w,h=dimensions(self.hwnd)
        if w<180 or h<120:return
        # Bounded wrapping layout, with selected scope separate from status.
        margin=8;row=32
        buttons=[*self.labels,"close"]
        columns=max(1,min(len(buttons),(w-margin)//(130+margin)))
        width=max(1,(w-margin*(columns+1))//columns)
        for idx,key in enumerate(buttons):
            x=margin+(idx%columns)*(width+margin);y=margin+(idx//columns)*(row+4)
            if not move(self.controls[key],x,y,width,row,True):raise ctypes.WinError(ctypes.get_last_error())
        sy=margin+((len(buttons)+columns-1)//columns)*(row+4)
        if not move(self.controls["status"],margin,sy,w-2*margin,row,True):raise ctypes.WinError(ctypes.get_last_error())
        top=sy+row+margin
        if h-top-margin<1:return
        self.surface.resize(margin,top,w-2*margin,h-top-margin);self.redraw()
    def presentation_ticket(self,key):
        """Opaque incarnation of an already-owned local renderer; never a session handle."""
        return self._tickets.get(key)
    def refresh_presentation(self,key,ticket):
        """Reject stale local callbacks across close/reopen or wrong scope."""
        if ticket is None or self._tickets.get(key) is not ticket or not self.surface or not self.hwnd:
            return False
        # An inactive renderer retains its contents; repaint only the selected view.
        source=self._source_owners.get(key)
        if source is not None and source.current is not self._view_frames[key]:
            if self.active==key:self.redraw()
            return False
        if self.active==key:self.redraw()
        return True
    def renderer_for_view(self,key):
        source=self._source_owners.get(key)
        if source is not None and source.current is not self._view_frames[key]:
            return None
        return self.sources.get(key)

    def _update_status(self):
        if not self.hwnd:return
        label=self.labels[self.active] if self.active else ("Open a local view" if self.view_reopener is not None else "No selection")
        if self.active and self.renderer_for_view(self.active) is None:label+=" · Awaiting new canvas binding"
        text(self.controls["status"],("Read-only local view · " if self.readonly else "Generated only · ")+label)

    def redraw(self):
        if not self.surface:return
        key=self.active
        renderer=self.renderer_for_view(key)
        self._update_status()
        if renderer is None:self.surface.present(lambda w,h: [])
        else:
            frames=self._view_frames[key]
            scope=renderer.presentation_scope(self._view_crops[key]) if frames is None else frames.view_scope(self._view_crops[key],frames.ticket)
            with scope:
                self.surface.present(lambda w,h: [(renderer,(0,0,w,h))])
        self.present_count+=1
    def test_click(self,key):
        # Only this host's own generated controls, not an external window.
        b=self.controls[key]
        if not self.hwnd or pid(b)!=os.getpid():raise RuntimeError("Control not local")
        msg(b,BM_CLICK,0,0)
        if self.error:raise self.error
    def poll(self, limit=32):
        """Bounded nonblocking native messages for this own window only.

        Preserve the caller's thread quit message and other windows. An outer
        application loop can now service native workspace chrome and presentation
        without a nested blocking GetMessage loop.
        """
        if threading.get_ident()!=self._owner_thread:raise RuntimeError("Workspace owner thread mismatch")
        if type(limit) is not int or not 1<=limit<=128:raise ValueError("Invalid local poll budget")
        event=wintypes.MSG();count=0
        while self.hwnd and count<limit:
            if self.error:raise self.error
            if not peekmessage(ctypes.byref(event),self.hwnd,0,0,0):break
            if event.message==0x12:return count,True # WM_QUIT stays queued for the owner
            if not peekmessage(ctypes.byref(event),self.hwnd,0,0,1):break
            if event.message==0x12:
                postquit(int(event.wParam));return count,True
            if self.hwnd and not dialog_message(self.hwnd,ctypes.byref(event)):
                translate(ctypes.byref(event));dispatch(ctypes.byref(event))
            count+=1
        if self.error:raise self.error
        return count,False

    def run(self):
        """Standalone own-window message loop; local keyboard traversal only."""
        event=wintypes.MSG()
        while self.hwnd:
            result=getmessage(ctypes.byref(event),self.hwnd,0,0)
            if result<0:raise ctypes.WinError(ctypes.get_last_error())
            if result==0:break
            if self.hwnd and not dialog_message(self.hwnd,ctypes.byref(event)):
                translate(ctypes.byref(event));dispatch(ctypes.byref(event))
            if self.error:raise self.error
    def close(self):
        if self.surface is not None:self.surface.close();self.surface=None
        if self.hwnd and iswindow(self.hwnd) and pid(self.hwnd)==os.getpid():destroy(self.hwnd)
        self.hwnd=None
        self._tickets.clear();self._view_crops.clear();self._view_frames.clear();self._source_owners.clear();self.sources.clear();self.active=None;self.view_reopener=None
        unregister(self._class,self._instance)
