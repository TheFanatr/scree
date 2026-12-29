"""Per-renderer decoded-frame presentation state shared by the actual desktop
viewer and a native local workspace. No session, network, input or screen
capture APIs. The owner supplies already-decoded tiles and owns the renderer.
"""
from __future__ import annotations

class FramePresentation:
    __slots__=("_renderer","_seen","slot_height","_resolved","ticket","revision")

    def __init__(self, renderer, canvas_height:int, tiles:int):
        if canvas_height<=0 or tiles<0:
            raise ValueError("invalid presentation geometry")
        self._renderer=renderer
        self._seen=[False]*tiles
        self.slot_height=canvas_height//tiles if tiles else canvas_height
        self._resolved=False
        self.ticket=object()
        self.revision=0

    @property
    def has_frame(self):
        return any(self._seen)

    @property
    def tiles(self):
        return len(self._seen)

    def upload(self, index, frame, ticket):
        """Accept only this renderer's exact incarnation; no network reads."""
        if ticket is not self.ticket or not isinstance(index,int) or not 0<=index<len(self._seen) or frame is None:
            return False
        # Preserve the original CTU-padded first-tile slot height rule.
        height=frame.height if not self._resolved else self.slot_height
        self._renderer.upload_tile(index,frame,height)
        self.slot_height=height
        self._resolved=True
        self._seen[index]=True
        self.revision+=1
        return True


    @property
    def renderer(self):
        return self._renderer

    def view_scope(self, crop, ticket):
        """A view shares this decoded source without another renderer/upload.
        The caller must hold the exact current presentation generation.
        """
        if ticket is not self.ticket:
            raise ValueError("stale presentation source")
        return self._renderer.presentation_scope(crop)


class PresentationSource:
    """Stable local owner of successive decoded canvas incarnations.

    Not a session handle. Only the owner may replace its presentation; consumers
    must explicitly rebind crops when the canvas generation changes.
    """
    __slots__=("_current",)
    def __init__(self, frames):
        if not isinstance(frames,FramePresentation):
            raise ValueError("Invalid presentation")
        self._current=frames

    @property
    def current(self):
        return self._current

    def replace(self, expected_ticket, frames):
        old=self._current
        if expected_ticket is not old.ticket or not isinstance(frames,FramePresentation) or frames is old or frames.renderer is old.renderer:
            raise ValueError("Invalid or stale canvas replacement")
        self._current=frames
        return frames

    def view_scope(self,crop,ticket):
        return self._current.view_scope(crop,ticket)

class LocalFramePump:
    """Drain already-decoded local tiles, interleaving existing source owners.

    Pull callbacks are nonblocking local reads supplied by the caller. The pump
    creates no sessions, network connections, threads or input authority.
    """
    def __init__(self):
        self._sources={}

    def attach(self,key,source,pull):
        if key in self._sources or not isinstance(source,PresentationSource) or not callable(pull):
            raise ValueError("Invalid source binding")
        if any(item[0] is source for item in self._sources.values()):
            raise ValueError("Source already registered")
        ticket=object()
        self._sources[key]=(source,pull,ticket)
        return ticket

    def detach(self,key,ticket):
        item=self._sources.get(key)
        if item is None or item[2] is not ticket:return False
        del self._sources[key]
        return True

    def drain(self):
        """Yield exact uploaded (source key, tile index) in tile-first order.

        A local callback may replace or detach its source; do not upload its
        late result to either the old canvas or a new canvas.
        """
        active=[(key,item,item[0].current) for key,item in self._sources.items()]
        for index in range(max((frames.tiles for _,_,frames in active),default=0)):
            for key,item,frames in active:
                source,pull,ticket=item
                if index>=frames.tiles or self._sources.get(key) is not item or source.current is not frames:
                    continue
                frame=pull(index)
                if frame is None or self._sources.get(key) is not item or source.current is not frames:
                    continue
                if frames.upload(index,frame,frames.ticket):
                    yield key,index
