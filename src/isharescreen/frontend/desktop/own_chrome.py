"""Generated native control rendering. Never captures the system desktop."""
import os,ctypes,struct,zlib
from ctypes import wintypes
from .native_child_surface import api,u,pid,dimensions,getparent
from .native_workspace_host import get_window_rect,client_to_screen,msg
g=ctypes.WinDLL("gdi32",use_last_error=True)
getdc=api(u,"GetDC",[wintypes.HWND],wintypes.HDC)
release=api(u,"ReleaseDC",[wintypes.HWND,wintypes.HDC],ctypes.c_int)
memory_dc=api(g,"CreateCompatibleDC",[wintypes.HDC],wintypes.HDC)
delete_dc=api(g,"DeleteDC",[wintypes.HDC],wintypes.BOOL)
delete_object=api(g,"DeleteObject",[wintypes.HANDLE],wintypes.BOOL)
select_object=api(g,"SelectObject",[wintypes.HDC,wintypes.HANDLE],wintypes.HANDLE)
save=api(g,"SaveDC",[wintypes.HDC],ctypes.c_int)
restore=api(g,"RestoreDC",[wintypes.HDC,ctypes.c_int],wintypes.BOOL)
clip=api(g,"IntersectClipRect",[wintypes.HDC,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int],ctypes.c_int)
viewport=api(g,"SetViewportOrgEx",[wintypes.HDC,ctypes.c_int,ctypes.c_int,ctypes.POINTER(wintypes.POINT)],wintypes.BOOL)
sys_brush=api(u,"GetSysColorBrush",[ctypes.c_int],wintypes.HBRUSH)
fill=api(u,"FillRect",[wintypes.HDC,ctypes.POINTER(wintypes.RECT),wintypes.HBRUSH],ctypes.c_int)
class HEADER(ctypes.Structure):
    _fields_=[("size",wintypes.DWORD),("width",wintypes.LONG),("height",wintypes.LONG),("planes",wintypes.WORD),("bits",wintypes.WORD),("compression",wintypes.DWORD),("sizeImage",wintypes.DWORD),("xppm",wintypes.LONG),("yppm",wintypes.LONG),("clrUsed",wintypes.DWORD),("important",wintypes.DWORD)]
dib=api(g,"CreateDIBSection",[wintypes.HDC,ctypes.POINTER(HEADER),wintypes.UINT,ctypes.POINTER(ctypes.c_void_p),wintypes.HANDLE,wintypes.DWORD],wintypes.HANDLE)
def png(path,bgra,w,h):
    def chunk(kind,payload):return struct.pack(">I",len(payload))+kind+payload+struct.pack(">I",zlib.crc32(kind+payload)&0xffffffff)
    rgb=bytearray()
    for y in range(h):
        rgb.append(0);row=bgra[y*w*4:(y+1)*w*4]
        for x in range(0,len(row),4):rgb.extend((row[x+2],row[x+1],row[x]))
    from pathlib import Path
    Path(path).write_bytes(b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",w,h,8,2,0,0,0))+chunk(b"IDAT",zlib.compress(rgb))+chunk(b"IEND",b""))
def local_rect(parent,child):
    if pid(parent)!=os.getpid() or pid(child)!=os.getpid() or getparent(child)!=parent:raise ValueError("Foreign window")
    origin=wintypes.POINT();r=wintypes.RECT()
    assert client_to_screen(parent,ctypes.byref(origin)) and get_window_rect(child,ctypes.byref(r))
    return r.left-origin.x,r.top-origin.y,r.right-r.left,r.bottom-r.top
def chrome(host,path):
    hwnd=host.hwnd
    if pid(hwnd)!=os.getpid():raise ValueError("Not our own generated HWND")
    w,h=dimensions(hwnd);assert 0<w<=2048 and 0<h<=2048
    dc=getdc(hwnd);mem=memory_dc(dc);bits=ctypes.c_void_p();bitmap=None;prior=None
    try:
        header=HEADER(ctypes.sizeof(HEADER),w,-h,1,32,0,0,0,0,0,0)
        bitmap=dib(mem,ctypes.byref(header),0,ctypes.byref(bits),None,0)
        if not bitmap or not bits.value:raise RuntimeError("Bitmap unavailable")
        prior=select_object(mem,bitmap)
        full=wintypes.RECT(0,0,w,h);assert fill(mem,ctypes.byref(full),sys_brush(5))
        for child in host.controls.values():
            x,y,cw,ch=local_rect(hwnd,child);n=save(mem)
            assert n>0 and clip(mem,x,y,x+cw,y+ch)>0 and viewport(mem,x,y,None)
            # WM_PRINTCLIENT draws the actual local native control to memory.
            msg(child,0x0318,mem,0x4|0x8)
            assert restore(mem,n)
        pixels=bytearray(ctypes.string_at(bits,w*h*4))
        # Render generated content with the exact actual GPU compositor to an
        # offscreen target, not a captured desktop or third-party application.
        x,y,cw,ch=local_rect(hwnd,host.surface.hwnd)
        import wgpu
        from .workspace_render import compose
        device=host.surface.device
        t=device.create_texture(size=(cw,ch,1),format=host.surface.format,usage=wgpu.TextureUsage.RENDER_ATTACHMENT|wgpu.TextureUsage.COPY_SRC)
        active=host.renderer_for_view(host.active)
        if active is None:compose(device,t.create_view(),cw,ch,[])
        else:
            with active.presentation_scope(host._view_crops[host.active]):
                compose(device,t.create_view(),cw,ch,[(active,(0,0,cw,ch))])
        b=bytes(device.queue.read_texture({"texture":t},{"offset":0,"bytes_per_row":cw*4},(cw,ch,1)))
        if host.surface.format.startswith("rgba"):
            b=bytes(v for i in range(0,len(b),4) for v in (b[i+2],b[i+1],b[i],b[i+3]))
        for row in range(ch):pixels[((y+row)*w+x)*4:((y+row)*w+x+cw)*4]=b[row*cw*4:(row+1)*cw*4]
        # At least two actual chrome colors, excluding the compositor viewport.
        colors={bytes(pixels[(yy*w+xx)*4:(yy*w+xx)*4+3]) for yy in range(max(1,y)) for xx in range(w)}
        assert len(colors)>3,("native controls did not render",len(colors))
        png(path,pixels,w,h)
        return w,h
    finally:
        if prior:select_object(mem,prior)
        if bitmap:delete_object(bitmap)
        if mem:delete_dc(mem)
        if dc:release(hwnd,dc)
