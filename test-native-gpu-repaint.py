import sys, pathlib, importlib.util, logging
sys.addaudithook(lambda e,a: (_ for _ in ()).throw(PermissionError('generated no network')) if e in {'socket.connect','socket.bind','socket.sendto','socket.getaddrinfo'} else None)
import glfw,wgpu
from rendercanvas.glfw import RenderCanvas
from isharescreen.frontend.desktop.gpu import Renderer
from isharescreen.frontend.desktop.presentation_frames import FramePresentation
from isharescreen.proxy.media.tiles import TileFrame
path=pathlib.Path(__file__).resolve().parent/'src'/'isharescreen'/'frontend'/'desktop'/'retained_repaint.py'
spec=importlib.util.spec_from_file_location('retained_repaint',path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
# This exact RenderCanvas backend always calls show_window in __init__.
# Keep the synthetic window hidden; never activate or inspect other windows.
show=glfw.show_window;glfw.show_window=lambda w: None
try:window=RenderCanvas(title='Generated retained repaint',size=(256,128),max_fps=120)
finally:glfw.show_window=show
try:
    gw=window._window;assert not glfw.get_window_attrib(gw,glfw.VISIBLE)
    adapter=wgpu.gpu.request_adapter_sync(power_preference='high-performance');device=adapter.request_device_sync()
    ctx=window.get_context('wgpu');fmt=ctx.get_preferred_format(adapter);fmt=fmt.removesuffix('-srgb');ctx.configure(device=device,format=fmt,alpha_mode='opaque')
    renderer=Renderer(device,fmt,256,128);frames=FramePresentation(renderer,128,1)
    y=bytes([80])*256*128;uv=bytes([128])*256*128
    assert frames.upload(0,TileFrame(y,uv,uv,256,128,256,256,256,128),frames.ticket)
    r=m.RetainedRepaint();submissions=[]
    def draw():
        rev=r.requested;target=ctx.get_current_texture();renderer.draw(target.create_view(),target.width,target.height);r.acknowledge_submission(rev);submissions.append((rev,frames.revision))
    window.request_draw(draw);window.force_draw();assert submissions==[(0,1)],submissions
    m.bind_refresh_and_focus(glfw,gw,r,lambda *_: None)
    refresh=glfw.set_window_refresh_callback(gw,None);refresh(gw)
    assert r.requested==1 and r.submitted==0 and not m.drawable(glfw,gw)
    assert not r.due(has_frame=True,drawable=False,now=1)
    # Do not unhide/activate a generated window on the user's busy desktop.
    # Simulate the compositor becoming drawable, but execute the real GPU
    # draw callback and surface presentation via RenderCanvas.force_draw().
    assert r.due(has_frame=True,drawable=True,now=1);r.attempt(1);window.force_draw()
    assert submissions==[(0,1),(1,1)] and r.submitted==1 and frames.revision==1,submissions
    print('PASS real hidden RenderCanvas and WGPU retained tile submitted twice with identical decoded revision; synthetic drawable transition, no physical scan-out assertion or network.')
finally:window.close()
