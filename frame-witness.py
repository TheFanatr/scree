import pathlib,sys,os,time
root=pathlib.Path(sys.argv[1]);sys.path.insert(0,str(pathlib.Path(__file__).parent/"src"))
import wgpu
from isharescreen.frontend.desktop.hosted_surface import HostTarget
from isharescreen.frontend.desktop.hosted_desktop import HostedFrameLoop
from isharescreen.proxy.media.tiles import TileFrame
class GeneratedSession:
    canvas_dims=(160,90);num_tiles=2;display_rects=[];display_content_rect=None;is_connected=True
    def __init__(self):
        self.frames={i:TileFrame(bytes([128+i])*7200,bytes([64])*7200,bytes([192])*7200,160,45,160,160,160,45) for i in range(2)}
    def get_frame(self,i):return self.frames.pop(i,None)
def wait(predicate):
    for i in range(200):
        loop.step()
        if predicate():return
        time.sleep(.05)
    raise TimeoutError("host transition absent")
def mark(name):(root/name).write_text(str(target.size))
target=HostTarget(os.environ)
try:
    for _ in range(200):
        target.poll()
        if target.active:break
        time.sleep(.05)
    assert target.active
    context=target.create_context(wgpu);adapter=wgpu.gpu.request_adapter_sync(canvas=context,power_preference="high-performance")
    device=target.device=adapter.request_device_sync();fmt=context.get_preferred_format(adapter);target.configure(device,fmt)
    draws=[];notices=[];original=target.present
    def instrument(draw):
        def wrapped(texture):draws.append((texture.width,texture.height));draw(texture)
        return original(wrapped)
    target.present=instrument
    session=GeneratedSession();loop=HostedFrameLoop(target,session,device,fmt,notice=lambda line,**kw:notices.append(line))
    wait(lambda:len(draws)==1)
    assert loop.source.current.revision==2 and not session.frames and draws==[(640,360)] and len(notices)==2 and notices[1].endswith(str(os.getpid()))
    mark("initial")
    wait(lambda:not target.active)
    for _ in range(4):loop.step()
    assert len(draws)==1 and loop.source.current.revision==2
    mark("suspended")
    wait(lambda:len(draws)==2)
    assert draws==[(640,360),(320,200)] and len(notices)==2 and notices[1].endswith(str(os.getpid())) and loop.source.current.revision==2
    device.queue.on_submitted_work_done_sync()
    mark("resumed")
    wait(lambda:target.closed)
    assert not loop.step()
    print("PASS actual hosted session frame loop: both tiles drained, single ready, inactive refusal, retained resize, revoke")
finally:target.close()


