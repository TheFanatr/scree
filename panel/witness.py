import pathlib,sys,os,time,json
root=pathlib.Path(sys.argv[1]);sys.path.insert(0,str(pathlib.Path(__file__).parent/"src"))
import wgpu
from isharescreen.frontend.desktop.hosted_surface import HostTarget
from isharescreen.frontend.desktop.hosted_desktop import HostedFrameLoop
from isharescreen.proxy.media.tiles import TileFrame
from isharescreen.proxy.input import InputController
from isharescreen.proxy.protocol.rfb import build_key_event,build_pointer_event
class Socket:
    def __init__(self):self.packets=[]
    def sendall(self,b):self.packets.append(b)
class GeneratedSession:
    canvas_dims=(160,90);num_tiles=2;display_rects=[];display_content_rect=None;is_connected=True
    def __init__(self):
        self.frames={i:TileFrame(bytes([128+i])*7200,bytes([64])*7200,bytes([192])*7200,160,45,160,160,160,45) for i in range(2)}
        self.wire=Socket();self.input=InputController(self.wire,None,server_width=1000,server_height=1000)
    def get_frame(self,i):return self.frames.pop(i,None)
def wait(predicate):
    for i in range(1000):
        loop.step()
        if predicate():return
        time.sleep(.005)
    raise TimeoutError("native drain progress")
def mark(name): (root/name).write_text(str(target.size))
target=HostTarget(os.environ);session=GeneratedSession();loop=None
try:
    for i in range(200):
        target.poll()
        if target.active:break
        time.sleep(.05)
    ctx=target.create_context(wgpu);adapter=wgpu.gpu.request_adapter_sync(canvas=ctx,power_preference="high-performance")
    dev=adapter.request_device_sync();fmt=ctx.get_preferred_format(adapter);target.configure(dev,fmt)
    notices=[]
    def notice(line,**kw):
        notices.append(line)
        if line.startswith("iShareScreen hosted-input "):
            t=root/"producer.tmp";t.write_text(json.dumps({"pid":os.getpid(),"token":target.cap.token}));os.replace(t,root/"producer")
    loop=HostedFrameLoop(target,session,dev,fmt,notice=notice)
    wait(lambda:loop.input is not None and loop.input.sequence==6)
    assert len(notices)==2 and len(session.wire.packets)==5
    mark("first-input")
    wait(lambda:not target.active and len(session.wire.packets)==8)
    mark("released")
    wait(lambda:target.active and target.size==(320,200) and loop.current_presentation() is not None)
    mark("resumed")
    wait(lambda:len(session.wire.packets)==9)
    mark("resumed-input")
    wait(lambda:target.closed)
    assert session.wire.packets==[build_key_event(down=True,keysym=0xffe1),build_pointer_event(buttons=1,x=80,y=45),build_key_event(down=True,keysym=0xffe9),build_key_event(down=True,keysym=0xff09),build_key_event(down=False,keysym=0xffe9),build_key_event(down=False,keysym=0xff09),build_key_event(down=False,keysym=0xffe1),build_pointer_event(buttons=0,x=80,y=45),build_pointer_event(buttons=0,x=80,y=45)],session.wire.packets
    print("PASS actual hosted frame loop and Windows input pipe, eight initial wire packets incl focus release, one resumed pointer, exact retained renderer presentation")
finally:
    if loop:loop.close_input()
    target.close()
