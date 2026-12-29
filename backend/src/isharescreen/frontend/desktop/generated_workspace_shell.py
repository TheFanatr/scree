"""Explicit generated local presentation workspace entry. No real session."""
from __future__ import annotations

def main(*, test=False):
    import sys
    def deny_network(event,args):
        if event in {"socket.connect","socket.bind","socket.sendto","socket.getaddrinfo"}:
            raise PermissionError("generated workspace has no connections")
    sys.addaudithook(deny_network)
    import os,json,ctypes,wgpu
    from ctypes import wintypes
    from .native_workspace_host import WorkspaceHost,get_window_rect,client_to_screen,move,next_tab
    from .native_child_surface import dimensions,iswindow
    from .gpu import Renderer
    from .presentation_frames import FramePresentation
    from ...proxy.media.tiles import TileFrame
    adapter=wgpu.gpu.request_adapter_sync(power_preference="high-performance")
    device=adapter.request_device_sync();host=None
    try:
        host=WorkspaceHost(adapter,device,visible=False)
        frame_states={}
        def make(w,h,colors):
            y=bytes(colors[0] if x<w//2 else colors[1] for x in range(w))*h
            n=bytes([128])*(w*h);r=Renderer(device,host.surface.format,w,h)
            state=FramePresentation(r,h,1)
            tile=TileFrame(y,n,n,w,h,w,w,w,h)
            assert not state.upload(0,tile,object()) and not state.has_frame
            assert state.upload(0,tile,state.ticket) and state.has_frame
            if test:frame_states[id(r)]=state
            return r
        host.source_factory=lambda key: make(256,128,(56,108)) if key=="a" else make(128,256,(165,220))
        a,b=host.source_factory("a"),host.source_factory("b");host.put("a",a);host.put("b",b)
        if not test:
            from .native_workspace_host import show
            show(host.hwnd,5);host.run();return 0
        from .own_chrome import chrome
        assert host.active=="a"
        host.test_click("b");assert host.active=="b"
        host.test_click("a");assert host.active=="a"
        def check_layout():
            w,h=dimensions(host.hwnd);origin=wintypes.POINT()
            assert client_to_screen(host.hwnd,ctypes.byref(origin))
            for x in [*host.controls.values(),host.surface.hwnd]:
                r=wintypes.RECT();assert get_window_rect(x,ctypes.byref(r))
                assert r.left>=origin.x and r.right<=origin.x+w and r.top>=origin.y and r.bottom<=origin.y+h
            return w,h
        wide=check_layout();chrome(host,"generated-workspace-wide.png")
        assert next_tab(host.hwnd,host.controls["a"],False)==host.controls["b"] and next_tab(host.hwnd,host.controls["b"],False)==host.controls["close"]
        assert move(host.hwnd,60,60,480,650,False);host.layout()
        narrow=check_layout();host.test_click("b");chrome(host,"generated-workspace-narrow.png")
        host.test_click("close");assert host.active=="a" and host.sources=={"a":a}
        host.test_click("close");assert host.active is None and not host.sources
        chrome(host,"generated-workspace-empty.png")
        host.test_click("b");assert host.active=="b" and host.sources["b"] is not b
        new_state=frame_states[id(host.sources["b"])]
        assert new_state.ticket is not frame_states[id(b)].ticket and new_state.has_frame
        assert not host.refresh_presentation("b",frame_states[id(b)].ticket)
        # Exercise the exact renderer scope and a selected crop in the actual
        # generated entry. The previous source generation and sibling remain independent.
        prior=a.source_rect();old_cursor=a._cursor_pos;old_scale=a._cursor_scale
        with a.presentation_scope((0,0,128,128)):
            assert a.source_rect()==(0,0,128,128)
            a.set_cursor_pos((3,4));a.set_cursor_scale(2)
        assert a.source_rect()==prior and a._cursor_pos==old_cursor and a._cursor_scale==old_scale
        host.put("a",a,crop=(128,0,128,128));host.test_click("a")
        assert a.source_rect()==prior and host.active=="a" and host.sources["b"] is not b
        chrome(host,"generated-workspace-crop.png")
        assert a.source_rect()==prior
        assert host.error is None and host.present_count>=8
        count=host.present_count;h=host.hwnd;host.close();assert not iswindow(h)
        from .desktop_workspace_binding import DesktopWorkspaceBinding
        from .presentation_frames import PresentationSource
        source=PresentationSource(frame_states[id(a)])
        binding=DesktopWorkspaceBinding(adapter,device,source,(128,0,128,128),visible=False)
        host=binding.host
        try:
            assert host.active=="full" and host.sources["full"] is a
            old=host.presentation_ticket("full")
            host.test_click("close");host.test_click("close");assert not host.sources and host.active is None
            assert binding.update((128,0,128,128))
            assert next_tab(host.hwnd,host.controls["full"],False)==host.controls["primary"]
            chrome(host,"generated-local-views-empty.png")
            host.test_click("full");assert host.active=="full" and host.sources["full"] is a
            assert host.presentation_ticket("full") is not old and not host.refresh_presentation("full",old)
            host.test_click("primary");assert host.active=="primary" and host.sources["primary"] is a
            assert host._view_crops["primary"]==(128,0,128,128)
            chrome(host,"generated-local-views-reopened-wide.png")
            assert move(host.hwnd,60,60,480,650,False);host.layout();check_layout()
            chrome(host,"generated-local-views-reopened-narrow.png")
            host.test_click("close");host.test_click("close");assert not host.sources
            newer=Renderer(device,host.surface.format,256,128);replacement=FramePresentation(newer,128,1)
            source.replace(source.current.ticket,replacement)
            host.test_click("full");assert not host.sources and host.active is None
            assert binding.update((0,0,128,128));host.test_click("primary");assert not host.sources
            y=bytes([120])*(256*128);n=bytes([128])*(256*128)
            assert replacement.upload(0,TileFrame(y,n,n,256,128,256,256,256,128),replacement.ticket)
            assert binding.update((0,0,128,128));host.test_click("primary")
            assert host.active=="primary" and host.sources["primary"] is newer and host._view_crops["primary"]==(0,0,128,128)
            assert not host.refresh_presentation("full",old) and host.error is None
            chrome(host,"generated-local-views-new-canvas.png")
            reopen_count=host.present_count
        finally:binding.close()
        print(json.dumps({"actual_local_view_reopen":True,"reopen_present_count":reopen_count,"actual_entry_generated":True,"native_local_controls":True,"native_button_scoped_selection":True,"retained_renderer":True,"empty_recovery":True,"wide":wide,"narrow":narrow,"actual_gpu_presents":count,"actual_frame_component":True,"actual_view_scope":True,"no_remote":True}),flush=True)
        return 0
    finally:
        if host is not None:host.close()


