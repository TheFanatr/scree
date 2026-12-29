"""Opt-in native renderer acceptance. No session, socket, capture, or input forwarding."""
from __future__ import annotations

from time import monotonic

WIDTH = 256
HEIGHT = 242
SLOT = 82
# Three horizontal strips, with distinct visible colour and luminance.
PLANES = ((92, 75, 200), (128, 180, 75), (155, 85, 85))
UPDATE = (120, 75, 200)


def tile_frame(index, ratio, updated=False):
    from ...proxy.media.tiles import TileFrame
    y, u, v = UPDATE if index == 0 and updated else PLANES[index]
    cw, ch = WIDTH // ratio, SLOT // ratio
    # Distinct row padding, never visible in the image.
    return TileFrame(
        y=(bytes([y]) * WIDTH + bytes([9]) * 8) * SLOT,
        u=(bytes([u]) * cw + bytes([13]) * 4) * ch,
        v=(bytes([v]) * cw + bytes([17]) * 4) * ch,
        width=WIDTH, height=SLOT, y_stride=WIDTH + 8, uv_stride=cw + 4,
        chroma_width=cw, chroma_height=ch,
    )


def main():
    import wgpu
    from rendercanvas.glfw import RenderCanvas, loop
    from .gpu import Renderer

    # This separate route never imports the desktop session application.
    adapter = wgpu.gpu.request_adapter_sync(power_preference="high-performance")
    if adapter is None:
        raise RuntimeError("No local WGPU adapter for generated visual acceptance")
    device = adapter.request_device_sync()
    windows = []
    try:
        for ratio, label in ((2, "4:2:0"), (1, "4:4:4")):
            window = RenderCanvas(
                title=f"Generated {label} | Red, blue, green | Top changes once; lower strips idle",
                size=(600, 560), max_fps=12, update_mode="continuous",
            )
            windows.append(window)
            ctx = window.get_context("wgpu")
            preferred = ctx.get_preferred_format(adapter)
            fmt = preferred[:-5] if preferred.endswith("-srgb") else preferred
            ctx.configure(device=device, format=fmt, alpha_mode="opaque")
            renderer = Renderer(device, fmt, WIDTH, HEIGHT, tiled_canvas=True)
            for i in range(3):
                renderer.upload_tile(i, tile_frame(i, ratio), SLOT)
            changed = [False]
            started = monotonic()

            def draw(ctx=ctx, renderer=renderer, ratio=ratio,
                     started=started, changed=changed):
                if not changed[0] and monotonic() - started >= 2:
                    renderer.upload_tile(0, tile_frame(0, ratio, True), SLOT)
                    changed[0] = True
                target = ctx.get_current_texture()
                renderer.draw(target.create_view(), target.width, target.height)

            window.request_draw(draw)
        print("Generated-only native windows; no connection. Open generated-diagnostics.html from this same private package separately.", flush=True)
        loop.run()
    finally:
        for window in windows:
            if not window.get_closed():
                window.close()
    return 0
