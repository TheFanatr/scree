import pathlib,sys,os,time
root=pathlib.Path(sys.argv[1]);sys.path.insert(0,str(pathlib.Path(__file__).parent/"src"))
from isharescreen.frontend.desktop import app,hosted_desktop
from isharescreen.proxy import session as session_module
from isharescreen.proxy.media.tiles import TileFrame
from isharescreen.proxy.protocol.negotiation import AdvertiseDims
draws=[];flags={"ended":False,"closed":False,"inactive":False}
class TestTarget(hosted_desktop.HostTarget):
    def poll(self, **kw):
        changed=super().poll(**kw)
        if len(draws)==1 and not self.active and not self.closed and not flags["inactive"]:
            flags["inactive"]=True;(root/"suspended").write_text(str(self.size))
        return changed
    def present(self,draw):
        def wrapped(texture):
            draws.append((texture.width,texture.height));draw(texture)
        ok=super().present(wrapped)
        if ok:
            if len(draws)==1:(root/"initial").write_text(str(self.size))
            elif len(draws)==2:
                self.device.queue.on_submitted_work_done_sync()
                (root/"resumed").write_text(str(self.size))
        return ok
    def close(self):
        super().close();flags["closed"]=True
class GeneratedSession:
    canvas_dims=(160,90);num_tiles=2;display_rects=[];display_content_rect=None;is_connected=True
    def __init__(self,config):
        assert config.host=="generated.invalid" and not config.audio and not config.dynamic_resolution
        assert config.advertise.width==160 and config.advertise.height==90
        self.frames={i:TileFrame(bytes([128+i])*7200,bytes([64])*7200,bytes([192])*7200,160,45,160,160,160,45) for i in range(2)}
    def connect(self):pass
    def get_frame(self,i):return self.frames.pop(i,None)
    def wait_for_fresh_tile(self,timeout):time.sleep(timeout)
    def close(self):
        assert not self.frames;flags["ended"]=True
hosted_desktop.HostTarget=TestTarget
session_module.Session=GeneratedSession
# Any fallback/external-window creation is a hard failure; actual app.run must route hosted.
def forbidden(*a,**kw):raise AssertionError("external window or raw GLFW fallback")
app.RenderCanvas=forbidden;app._auto_advertise_dims=forbidden
cfg=session_module.SessionConfig(host="generated.invalid",username="generated",password="generated",audio=False,advertise=AdvertiseDims(width=160,height=90,hidpi_scale=1),dynamic_resolution=True)
assert app.run(cfg,auto_quit_secs=15,display_all=True)==0
assert flags=={"ended":True,"closed":True,"inactive":True} and draws==[(640,360),(320,200)],(flags,draws)
print("PASS actual app.run routed exact host lease, no GLFW, both native presentations, owned revoke and session close")

