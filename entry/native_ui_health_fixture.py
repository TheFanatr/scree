"""Generated native title witness: own hidden GLFW windows only. No session or network."""
import ctypes
from ctypes import wintypes
from pathlib import Path
import sys
from isharescreen.frontend.desktop.local_interaction_health import LocalInteractionHealth
import glfw
u=ctypes.WinDLL("user32",use_last_error=True)
u.GetWindowTextLengthW.argtypes=[wintypes.HWND];u.GetWindowTextLengthW.restype=ctypes.c_int
u.GetWindowTextW.argtypes=[wintypes.HWND,wintypes.LPWSTR,ctypes.c_int];u.GetWindowTextW.restype=ctypes.c_int
u.GetClientRect.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.RECT)];u.GetClientRect.restype=wintypes.BOOL
def actual_title(w):
    hwnd=glfw.get_win32_window(w)
    n=u.GetWindowTextLengthW(hwnd)
    buf=ctypes.create_unicode_buffer(n+1)
    assert u.GetWindowTextW(hwnd,buf,n+1)==n
    rect=wintypes.RECT();assert u.GetClientRect(hwnd,ctypes.byref(rect))
    return buf.value,(rect.right-rect.left,rect.bottom-rect.top)
def proof():
    # Generated branch only: read actual compiled constants and pure dashboard rendering,
    # no persisted form values, server start, connection, or control action.
    import hashlib
    from isharescreen.gui import connect as ui
    assert ui._PROC is None and ui._CTRL_SOCK is None
    digest=lambda x:hashlib.sha256(x.encode("utf8")).hexdigest()
    assert digest(ui._FORM)=="3ee75c6a90102d6b70f001af2ebb73e16cf5e38b4cb9f824a52085cc5be89c75"
    assert digest(ui._DASH)=="a3aa904739cabc5ebb7d4d3d7dc824e4410efadba990f392b44409af2ecd28d3"
    assert 'class="page-nav"' in ui._FORM and 'class="lab-link"' in ui._DASH and '.top .meta:empty' in ui._DASH
    assert "__LOCAL_VIEW_OPTION__" in ui._FORM and "syncLocalViews" in ui._FORM
    assert "__HOSTED_VIEW_OPTION__" in ui._FORM and "__HOSTED_VIEW_HELP__" in ui._FORM
    assert ui._normalize_viewer_choice({"frontend":"hosted"}) == {"frontend":"desktop","hosted_surface":"on"}
    assert ui._normalize_viewer_choice({"frontend":"desktop"}) == {"frontend":"desktop"}
    assert "disabled" in ui._local_view_option("hosted")
    assert "local_view_workspace" in ui._local_view_option("desktop")
    assert "disabled" not in ui._local_view_option("desktop")
    assert "disabled" in ui._local_view_option("browser")
    assert ui._local_view_args({}) == []
    assert ui._local_view_args({"frontend":"desktop","local_view_workspace":"on"}) == ["--local-view-workspace"]
    assert ui._dash_page()==ui._DASH.replace("__HEAD__",ui._HEAD).encode()
    print("PASS exact compiled Connect/Dashboard template anchors and hashes, no normal launch")
    h=LocalInteractionHealth()
    h.note("begin",1);h.note("focus",1);h.note("poll",1);h.note("frame",1)
    assert "tile 0s" in h.compact(1) and "GLFW key —" in h.compact(1)
    h.note("pointer",1.1);h.note("keyboard",1.2);h.note("poll",4);h.note("frame",4)
    assert "tile 0s" in h.compact(4) and "ptr 2s" in h.compact(4) and "GLFW key 2s" in h.compact(4)
    h.note("focus-unknown",4.1);assert "focus ?" in h.compact(4.1)
    h.note("hook",4.2); assert "Hook/cleanup 0s" in h.compact(4.2) and "GLFW key 3s" in h.compact(4.2)
    from isharescreen.proxy.input import InputController
    class GeneratedWriter:
        def __init__(self):
            self.fail=False
            self.calls=0
        def sendall(self, data):
            self.calls+=1
            if self.fail: raise OSError("generated local refusal")
    writer=GeneratedWriter()
    controller=InputController(writer,None,server_width=640,server_height=480)
    assert controller.key_event(True,97)
    writer.fail=True
    assert not controller.key_event(False,97)
    writer.fail=False
    assert not controller.key_event(True,98)
    assert writer.calls==2
    assert controller.local_write_observation()==(3,"write fenced")
    fresh_writer=GeneratedWriter()
    fresh=InputController(fresh_writer,None,server_width=640,server_height=480)
    assert fresh.key_event(True,98) and fresh.key_event(False,98)
    assert fresh_writer.calls==2 and fresh.local_write_observation()==(2,"locally written")
    assert fresh.local_key_release_observation()==(1,0,"locally written")
    release=controller.local_key_release_observation()
    assert release==(1,1,"write failed")
    clean=InputController(GeneratedWriter(),None,server_width=640,server_height=480)
    assert clean.local_key_release_observation()==(0,0,"not observed")
    assert "key-release" not in h.compact(4.2,clean.local_write_observation(),clean.local_key_release_observation())
    assert "key-release locally uncertain 1" in h.compact(4.2,controller.local_write_observation(),release)
    assert glfw.init(),"GLFW init failed"
    try:
        for width,height in [(830,550),(480,670)]:
            glfw.window_hint(glfw.VISIBLE,glfw.FALSE)
            glfw.window_hint(glfw.FOCUSED,glfw.FALSE)
            glfw.window_hint(glfw.CLIENT_API,glfw.NO_API)
            w=glfw.create_window(width,height,"Generated UI health fixture",None,None)
            assert w is not None
            try:
                for now,status in [(4.2,(1,"locally written")),(8,(2,"write failed")),(16,(3,"write fenced")),(66,(3,"closed"))]:
                    label=h.compact(now,status,release)+" — iShareScreen (generated)"
                    assert label.index("key-release locally uncertain 1")<label.index("tile")
                    glfw.set_window_title(w,label)
                    actual,client=actual_title(w)
                    assert actual==label and client[0]>0 and client[1]>0
                    assert "key-release locally uncertain 1" in actual
                    assert {"locally written":"TX local","write failed":"TX failed; reconnect","write fenced":"TX fenced; reconnect","closed":"TX closed"}[status[1]] in label
                    print(f"PASS {width}x{height}, own native caption exact, client={client}, no active window")
            finally:
                glfw.destroy_window(w)
    finally:
        glfw.terminate()
    print("PASS generated-only native title witness; no remote input or capture")
def main():
    proof()
    return 0