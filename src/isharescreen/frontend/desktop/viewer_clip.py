"""Opt-in, low-rate video-only witness from the native viewer renderer.

Only renders the primary viewer's existing video surface, not workstation
or desktop UI. The extra render and synchronous GPU readback may perturb
timings; leave disabled for baseline performance measurements.
"""
from __future__ import annotations

from fractions import Fraction
import logging
import os
from pathlib import Path
from queue import Empty, Full, Queue
from threading import Event, Thread
import time

import av
import numpy as np
import wgpu

log = logging.getLogger(__name__)
WIDTH, HEIGHT = 640, 360
FPS, SECONDS = 3, 20
MAX_FRAMES = FPS * SECONDS


class ViewerClip:
    def __init__(self, directory: Path, device, surface_format: str):
        if surface_format not in ("bgra8unorm", "rgba8unorm", "bgra8unorm-srgb", "rgba8unorm-srgb"):
            raise ValueError("unsupported viewer surface format")
        self.directory, self.device = directory, device
        self.bgra = surface_format.startswith("bgra")
        self.texture = device.create_texture(size=(WIDTH, HEIGHT, 1), format=surface_format,
            usage=wgpu.TextureUsage.RENDER_ATTACHMENT | wgpu.TextureUsage.COPY_SRC)
        self.queue: Queue = Queue(maxsize=1)
        self.stop = Event()
        self.started_at: float | None = None
        self.last_tick = -1
        self.worker = Thread(target=self._write, name="iss-viewer-clip", daemon=True)
        self.worker.start()

    @classmethod
    def begin(cls, device, surface_format: str) -> ViewerClip | None:
        raw = os.environ.get("ISS_VIEWER_RECORD_DIR")
        if not raw:
            return None
        try:
            directory = Path(raw)
            if not directory.is_absolute() or not directory.is_dir():
                raise ValueError("expected an existing absolute directory")
            return cls(directory, device, surface_format)
        except Exception as exc:
            log.warning("native viewer clip unavailable (%s)", type(exc).__name__)
            return None

    def sample(self, renderer) -> None:
        if self.stop.is_set() or self.queue.full():
            return
        now = time.monotonic()
        if self.started_at is None:
            self.started_at = now
        tick = int((now - self.started_at) * FPS)
        if tick >= MAX_FRAMES:
            self.stop.set()
            return
        if tick <= self.last_tick:
            return
        self.last_tick = tick
        try:
            renderer.draw(self.texture.create_view(), WIDTH, HEIGHT)
            pixels = self.device.queue.read_texture(
                {"texture": self.texture, "mip_level": 0, "origin": (0, 0, 0)},
                {"offset": 0, "bytes_per_row": WIDTH * 4, "rows_per_image": HEIGHT},
                (WIDTH, HEIGHT, 1))
            self.queue.put_nowait((tick, bytes(pixels)))
        except Full:
            pass
        except Exception as exc:
            log.warning("native viewer clip readback stopped (%s)", type(exc).__name__)
            self.stop.set()

    def close(self) -> None:
        self.stop.set()
        self.worker.join(1.5)
        if self.worker.is_alive():
            log.warning("native viewer clip did not finalize before shutdown")

    def _write(self) -> None:
        output = self.directory / "viewer-clip.mkv"
        partial = self.directory / "viewer-clip.mkv.partial"
        written = 0
        try:
            first = None
            while first is None and not self.stop.is_set():
                try:
                    first = self.queue.get(timeout=0.1)
                except Empty:
                    pass
            if first is None:
                try:
                    first = self.queue.get_nowait()
                except Empty:
                    return
            if output.exists():
                raise FileExistsError("viewer clip already present")
            with partial.open("xb") as file, av.open(file, "w", format="matroska") as container:
                stream = container.add_stream("mjpeg", rate=FPS)
                stream.width, stream.height = WIDTH, HEIGHT
                stream.pix_fmt = "yuvj420p"
                stream.codec_context.thread_count = 1
                while True:
                    tick, raw = first
                    arr = np.frombuffer(raw, dtype=np.uint8).reshape(HEIGHT, WIDTH, 4)
                    frame = av.VideoFrame.from_ndarray(arr, format="bgra" if self.bgra else "rgba")
                    frame = frame.reformat(format="yuvj420p")
                    frame.pts, frame.time_base = tick, Fraction(1, FPS)
                    for packet in stream.encode(frame):
                        container.mux(packet)
                    written += 1
                    while True:
                        try:
                            first = self.queue.get(timeout=0.1)
                            break
                        except Empty:
                            if (self.stop.is_set() or self.started_at is not None and
                                    time.monotonic() - self.started_at >= SECONDS):
                                first = None
                                break
                    if first is None:
                        break
                for packet in stream.encode():
                    container.mux(packet)
            partial.rename(output)
            log.info("native viewer clip finalized: %d sampled frames, video only", written)
        except Exception as exc:
            log.warning("native viewer clip write stopped (%s)", type(exc).__name__)
        finally:
            self.stop.set()



class LiveViewerClip:
    """A single operator-requested clip from the primary renderer, even when idle."""
    def __init__(self, device, surface_format):
        self.device = device
        self.surface_format = surface_format
        raw = os.environ.get("ISS_VIEWER_LIVE_DIR")
        self.directory = Path(raw) if raw and Path(raw).is_absolute() else None
        self.clip = None
        self.consumed = False
        self.next_poll = 0.0

    def wants_draw(self):
        if self.directory is None:
            return False
        now = time.monotonic()
        if now >= self.next_poll:
            self.next_poll = now + 0.25
            try:
                if (self.directory / "live-clip.stop").exists():
                    self.consumed = True
                    if self.clip is not None:
                        self.clip.stop.set()
                if not self.consumed and (self.directory / "live-clip.request").is_file():
                    self.consumed = True
                    output = self.directory / "live-clip"
                    # A pre-existing or redirected directory cannot become an output.
                    output.mkdir(exist_ok=False)
                    self.clip = ViewerClip(output, self.device, self.surface_format)
                    self.clip.started_at = now
                    log.info("live native viewer clip started; video only")
            except Exception as exc:
                self.consumed = True
                log.warning("live native viewer clip unavailable (%s)", type(exc).__name__)
        if self.clip is None or self.clip.stop.is_set():
            return False
        elapsed = now - self.clip.started_at
        if elapsed >= SECONDS:
            self.clip.stop.set()
            return False
        return int(elapsed * FPS) > self.clip.last_tick and not self.clip.queue.full()

    def sample(self, renderer):
        if self.clip is not None:
            self.clip.sample(renderer)

    def close(self):
        if self.clip is not None:
            self.clip.close()
