"""Actual session-to-hosted-surface desktop path, deliberately input-free until
the owner-scoped input transport is accepted. No GLFW window is created."""
from __future__ import annotations
import dataclasses, logging, os, time
import wgpu
from ...proxy.protocol.negotiation import AdvertiseDims
from .hosted_surface import HostTarget
from .hosted_input import HostedInput
from .hosted_input_pipe import InputPipe
from .gpu import Renderer
from .presentation_frames import FramePresentation, PresentationSource, LocalFramePump
from .audio_sink import make_audio_sink
log=logging.getLogger(__name__)

class HostedFrameLoop:
    def __init__(self,target,session,device,fmt,display=-1,notice=print):
        self.target=target;self.session=session;self.device=device;self.fmt=fmt
        self.display=display;self.notice=notice
        self.source=None;self.geometry=None;self.pump=LocalFramePump()
        self.dirty=True;self.notified=False;self.crop=None
        self.presented=None;self.input=None;self.pipe=None;self.next_pipe_try=0.0
        self._refresh_canvas()

    def _refresh_canvas(self):
        w,h=self.session.canvas_dims; n=self.session.num_tiles
        if not (0<w<=16384 and 0<h<=16384 and 0<n<=256):
            return False
        geometry=(w,h,n)
        if geometry!=self.geometry:
            renderer=Renderer(self.device,self.fmt,w,h,tiled_canvas=n>1)
            frames=FramePresentation(renderer,h,n)
            if self.source is None:
                self.source=PresentationSource(frames)
                self.pump.attach("desktop",self.source,self.session.get_frame)
            else: self.source.replace(self.source.current.ticket,frames)
            self.geometry=geometry;self.crop=None;self.dirty=True
        return True

    def current_presentation(self):
        row=self.presented
        if row is None or not self.target.active or self.target.closed or self.source is None:
            return None
        state,size,ticket,crop=row
        if self.target.state["Sequence"]!=state or self.target.size!=size or self.source.current.ticket is not ticket or self.source.current.renderer.source_rect()!=crop:
            return None
        return (state,*size,crop)

    def _route_input(self):
        if not self.notified:return
        if self.input is None and self.pipe is None:
            sink=getattr(self.session,"input",None)
            if sink is None:return
            self.input=HostedInput(self.target.cap.token,self.target.generation,sink,os.environ.get("ISS_CTRL_AS_CMD")=="1")
            self.pipe=InputPipe(self.target.cap.token,self.target.generation,self.target.cap.owner_pid)
        if self.input is None or self.pipe is None or self.input.closed:return
        try:
            if self.target.poll():self.dirty=True
            presentation=self.current_presentation()
            self.input.fence(presentation)
            if not self.pipe.handle:
                if time.monotonic()<self.next_pipe_try:return
                self.next_pipe_try=time.monotonic()+.1
                if not self.pipe.connect():return
            for row in self.pipe.drain():
                if self.target.poll():self.dirty=True
                self.input.accept(row,self.current_presentation())
                if self.input.closed:
                    self.pipe.close();break
        except (ValueError,OSError,RuntimeError):
            self.input.close();self.pipe.close()
            log.warning("Hosted input unavailable or disconnected; held edges released locally")

    def close_input(self):
        if self.input is not None:self.input.close()
        if self.pipe is not None:self.pipe.close()

    def step(self):
        if self.target.poll(): self.dirty=True
        if self.target.closed or not self.session.is_connected:
            self.close_input();return False
        if not self._refresh_canvas():
            self.presented=None;self._route_input();return True
        f=self.source.current
        if self.target.active and self.current_presentation() is None:self.dirty=True
        rects=self.session.display_rects
        crop=None
        if self.display>=0 and len(rects)>self.display:
            r=rects[self.display];crop=(r.x,r.y,r.w,r.h)
        elif self.display<0 and len(rects)==1:
            r=self.session.display_content_rect
            if r is not None:crop=(r.x,r.y,r.w,r.h)
        if crop!=self.crop:
            f.renderer.set_source_rect(crop);self.crop=crop;self.dirty=True
        for _ in self.pump.drain():
            self.dirty=True
        if self.dirty and f.has_frame and self.target.active:
            def draw(texture):
                f.renderer.draw(texture.create_view(),texture.width,texture.height,fit=True)
            if self.target.present(draw):
                self.dirty=False
                self.presented=(self.target.state["Sequence"],self.target.size,f.ticket,f.renderer.source_rect())
                if not self.notified:
                    self.notice(self.target.ready_notice(),flush=True)
                    self.notice(self.target.input_notice(),flush=True)
                    self.notified=True
        self._route_input()
        return not self.target.closed

def run_hosted(config, *, auto_quit_secs=0, display=-1, session_factory=None):
    """Validate exact host lease before any connection; no input hooks.
    Combined layout is fixed until a later owner resize/input contract."""
    from ...proxy.session import Session
    target=HostTarget(os.environ)
    session=None;audio=None;loop=None
    try:
        # Wait for the host to select the pending viewer tab (bounded).
        stop=time.monotonic()+10
        while not target.active and not target.closed and time.monotonic()<stop:
            time.sleep(.025);target.poll()
        if not target.active or target.closed:raise RuntimeError("Hosted surface not selected")
        from .app import _resolve_hidpi_request
        if config.advertise is None:
            w,h=target.size
            rw,rh,scale=_resolve_hidpi_request(config.hidpi,w,h,1)
            config=dataclasses.replace(config,advertise=AdvertiseDims(width=rw,height=rh,hidpi_scale=scale))
        config=dataclasses.replace(config,dynamic_resolution=False)
        # GPU readiness before opening a network session.
        context=target.create_context(wgpu)
        backend=os.environ.get("ISS_GPU_BACKEND","").strip()
        if backend:os.environ["WGPU_BACKEND_TYPE"]=backend
        adapter=wgpu.gpu.request_adapter_sync(canvas=context,power_preference="high-performance",force_fallback_adapter=os.environ.get("ISS_GPU_FALLBACK")=="1")
        device=target.device=adapter.request_device_sync()
        fmt=context.get_preferred_format(adapter)
        fmt=fmt[:-5] if fmt.endswith("-srgb") else fmt
        target.configure(device,fmt)
        session=(session_factory or Session)(config)
        session.connect()
        if config.audio:
            audio=make_audio_sink()
            if audio is not None:session.set_audio_callback(audio.feed)
        loop=HostedFrameLoop(target,session,device,fmt,display)
        deadline=time.monotonic()+auto_quit_secs if auto_quit_secs>0 else float("inf")
        while time.monotonic()<deadline and loop.step():
            session.wait_for_fresh_tile(timeout=.005)
        return 0
    finally:
        if loop is not None:loop.close_input()
        if audio is not None:audio.stop()
        if session is not None:session.close()
        target.close()

