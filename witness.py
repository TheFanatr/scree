import pathlib,sys,os,time
root=pathlib.Path(sys.argv[1]);sys.path.insert(0,str(pathlib.Path(__file__).parent/"src"))
import wgpu
from isharescreen.frontend.desktop.hosted_surface import HostTarget
from isharescreen.frontend.desktop.gpu import Renderer
from isharescreen.proxy.media.tiles import TileFrame
def wait(predicate):
    for i in range(200):
        target.poll()
        if predicate():return
        time.sleep(.05)
    raise TimeoutError("host transition absent")
def mark(name): (root/name).write_text(str(target.size))
target=HostTarget(os.environ)
try:
    wait(lambda:target.active)
    context=target.create_context(wgpu)
    adapter=wgpu.gpu.request_adapter_sync(canvas=context,power_preference="high-performance")
    device=target.device=adapter.request_device_sync()
    fmt=context.get_preferred_format(adapter)
    context.configure(device=device,format=fmt,alpha_mode="opaque")
    renderer=Renderer(device,fmt,160,90)
    tile=TileFrame(bytes([128])*14400,bytes([64])*14400,bytes([192])*14400,160,90,160,160,160,90)
    renderer.upload_tile(0,tile,90)
    draws=[]
    def draw(texture):
        draws.append((texture.width,texture.height))
        renderer.draw(texture.create_view(),texture.width,texture.height,fit=True)
    assert target.present(draw) and draws==[(640,360)],draws
    assert target.ready_notice().endswith(" ready")
    mark("initial")
    wait(lambda:not target.active)
    assert not target.present(draw) and len(draws)==1
    mark("suspended")
    wait(lambda:target.active and target.size==(320,200))
    assert target.present(draw) and draws==[(640,360),(320,200)],draws
    device.queue.on_submitted_work_done_sync()
    mark("resumed")
    wait(lambda:target.closed)
    assert not target.present(draw)
    print("PASS retained actual Renderer uploaded once and presented twice, inactive and revoked refusal, no network")
finally:target.close()
