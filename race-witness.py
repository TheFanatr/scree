import pathlib,sys,os,time
root=pathlib.Path(sys.argv[1]);sys.path.insert(0,str(pathlib.Path(__file__).parent/"src"))
import wgpu
from isharescreen.frontend.desktop.hosted_surface import HostTarget
from isharescreen.frontend.desktop.gpu import Renderer
from isharescreen.proxy.media.tiles import TileFrame
from isharescreen.gui.hosted_capability import _read
target=HostTarget(os.environ)
def wait(predicate,poll=True):
    for _ in range(300):
        if poll:target.poll()
        if predicate():return
        time.sleep(.01)
    raise TimeoutError("transition absent")
def mark(name):(root/name).write_text(str(target.size))
try:
    wait(lambda:target.active)
    ctx=target.create_context(wgpu)
    a=wgpu.gpu.request_adapter_sync(canvas=ctx,power_preference="high-performance")
    dev=a.request_device_sync();fmt=ctx.get_preferred_format(a);target.configure(dev,fmt)
    renderer=Renderer(dev,fmt,160,90)
    renderer.upload_tile(0,TileFrame(bytes([128])*14400,bytes([64])*14400,bytes([192])*14400,160,90,160,160,160,90),90)
    actual_present=ctx.present;presented=[]
    def record_present():presented.append(target.size);actual_present()
    ctx.present=record_present
    def draw(texture):
        renderer.draw(texture.create_view(),texture.width,texture.height,fit=True)
    def interrupted(texture):
        draw(texture);mark("draw-begun")
        wait(lambda:not _read(pathlib.Path(target.cap.state_path))["Active"],poll=False)
    assert not target.present(interrupted) and not target.ready and presented==[],presented
    assert not target._configured
    mark("stale-refused")
    reads=0
    while not (root/"stress-done").exists():
        target.poll();reads+=1
        assert not target.active
        assert reads<100000
    assert reads>0
    (root/"stress-read").write_text(str(reads))
    wait(lambda:target.active and target.size==(320,200))
    assert target.present(draw) and target.ready and presented==[(320,200)],presented
    mark("resumed");wait(lambda:target.closed)
    assert not target.present(draw)
    print(f"PASS stale present withheld before readiness, {reads} live shared receipt polls, retained re-present and revoke")
finally:target.close()
