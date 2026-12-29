"""Local GPU workspace presentation; caller supplies already-produced renderers.
No sessions, networking, window reparenting, or input forwarding.
"""
from .gpu import workspace_viewport
import wgpu

def compose(device, target_view, width, height, slots):
    """Clear a shared local surface and draw distinct nonoverlapping regions.

    slots: [(renderer, (x,y,w,h)), ...]. The owner retains renderers separately.
    Validate everything before submission. Always clear before drawing a new
    layout so an old region or unselected workspace never remains visible.
    """
    slots = tuple(slots)
    if len(slots) > 8:
        raise ValueError("too many local workspace regions")
    rects = []
    seen = set()
    workspace_viewport(width, height, 1, 1)
    for renderer, rect in slots:
        if id(renderer) in seen:
            raise ValueError("renderer reused across independent workspace slots")
        seen.add(id(renderer))
        _, _, cw, ch = renderer.source_rect()
        workspace_viewport(width, height, cw, ch, rect, True)
        x,y,w,h = rect
        if any(x < ax+aw and ax < x+w and y < ay+ah and ay < y+h for ax,ay,aw,ah in rects):
            raise ValueError("overlapping workspace regions")
        rects.append(rect)
    encoder = device.create_command_encoder()
    rp = encoder.begin_render_pass(color_attachments=[{
        "view": target_view, "load_op": wgpu.LoadOp.clear,
        "store_op": wgpu.StoreOp.store, "clear_value": (0,0,0,1),
    }])
    rp.end()
    device.queue.submit([encoder.finish()])
    for renderer, rect in slots:
        renderer.draw(target_view, width, height, region=rect, fit=True)
