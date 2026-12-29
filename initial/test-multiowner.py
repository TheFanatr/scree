# SPDX-License-Identifier: AGPL-3.0-or-later
import sys, pathlib, json
def deny(event,args):
    if event in {"socket.connect","socket.bind","socket.sendto","socket.getaddrinfo"}:
        raise PermissionError("generated only")
sys.addaudithook(deny)
import isharescreen.frontend.desktop as desktop
desktop.__path__.insert(0, str(pathlib.Path(__file__).resolve().parent))
import wgpu
from isharescreen.frontend.desktop.native_workspace_host import WorkspaceHost,move
from isharescreen.frontend.desktop.native_child_surface import dimensions
from isharescreen.frontend.desktop.gpu import Renderer
from isharescreen.frontend.desktop.presentation_frames import FramePresentation,PresentationSource
from isharescreen.frontend.desktop.workspace_owner_set import WorkspaceOwnerSet
from isharescreen.frontend.desktop.desktop_workspace_binding import DesktopWorkspaceBinding
from isharescreen.proxy.media.tiles import TileFrame
a=wgpu.gpu.request_adapter_sync(power_preference="high-performance")
d=a.request_device_sync()
host=WorkspaceHost(a,d,readonly=True,slots=(("left","Session 1"),("right","Session 2")))
bridge=None
def make(w,h,y):
    r=Renderer(d,host.surface.format,w,h)
    f=FramePresentation(r,h,1); n=bytes([128])*(w*h)
    assert f.upload(0,TileFrame(bytes([y])*(w*h),n,n,w,h,w,w,w,h),f.ticket)
    return f
try:
    l=PresentationSource(make(128,128,80));r=PresentationSource(make(256,128,170))
    for bad in [(("a",l,{"left":None}),("b",l,{"right":None})),
                (("a",l,{"left":None}),("b",r,{"left":None}))]:
        try: WorkspaceOwnerSet(host,bad);raise AssertionError("accepted invalid")
        except ValueError: pass
        assert not host.sources
    owners=WorkspaceOwnerSet(host,(("a",l,{"left":None}),("b",r,{"right":None})))
    assert host.active=="left"
    old=host.presentation_ticket("left");stable=host.presentation_ticket("right")
    prev=l.current;new=make(192,128,120);l.replace(prev.ticket,new)
    assert host.renderer_for_view("left") is None
    assert owners.update("a",{"left":None})
    assert host.renderer_for_view("left") is new.renderer
    assert not host.refresh_presentation("left",old)
    assert host.presentation_ticket("right") is stable
    host.test_click("right"); host.test_click("close")
    assert list(host.sources)==["left"]
    r.replace(r.current.ticket,make(128,256,145))
    assert owners.update("b",{"right":None})
    host.test_click("right")
    assert host.renderer_for_view("right") is r.current.renderer
    wide=dimensions(host.hwnd);assert move(host.hwnd,60,60,480,650,False)
    host.layout();narrow=dimensions(host.hwnd)
    assert host.renderer_for_view("left") is new.renderer
    bridge=DesktopWorkspaceBinding(a,d,l,(0,0,96,128),visible=False)
    assert bridge.host.renderer_for_view("full") is new.renderer
    bridge.host.test_click("primary")
    assert bridge.update((0,0,96,128))
    print(json.dumps({"generatedOnly":True,"independentOwners":2,"oldTicketRejected":True,"closeReopen":True,"wide":wide,"narrow":narrow,"inheritedWrapper":True,"nativePresents":host.present_count}))
finally:
    if bridge:bridge.close()
    host.close()

