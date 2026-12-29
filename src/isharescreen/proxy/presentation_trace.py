"""Opt-in metadata-only presentation timeline; no media, credentials or input."""
from __future__ import annotations
from collections import deque
import json
import logging
import os
from pathlib import Path
import threading
import time
import uuid

log = logging.getLogger(__name__)
EVENTS = frozenset({
    "window_refresh", "window_focus", "window_iconify", "draw_enter", "draw_submitted", "force_draw_enter",
    "force_draw_return", "tile_upload", "decoded_tile", "keyframe_input",
    "fir_sent", "manual_fir", "mark", "stale_candidate_rejected", "stream_group_adopt"
})
PRE_NS = 60_000_000_000
POST_SECONDS = 20
CAP = 32768

class PresentationTrace:
    """One bounded opt-in trace, one active mark; a timer writes metadata only."""
    def __init__(self, directory: Path, *, clock=time.monotonic_ns, post_seconds=POST_SECONDS):
        if not directory.is_absolute() or not directory.is_dir():
            raise ValueError("an existing absolute output directory is required")
        self.directory = directory
        self.clock = clock
        self.post_seconds = post_seconds
        self.lock = threading.Lock()
        self.rows = deque(maxlen=CAP)
        self.capture = None
        self.timer = None
        self.seq = 0
        self.wall_ns = time.time_ns()
        self.anchor_ns = clock()

    @classmethod
    def begin(cls):
        raw = os.environ.get("ISS_PRESENTATION_TRACE_DIR")
        if not raw:
            return None
        try:
            obj = cls(Path(raw))
            log.info("presentation metadata trace enabled (no screen pixels/packets)")
            return obj
        except (ValueError, OSError):
            log.warning("presentation trace unavailable: configured output directory invalid")
            return None

    def _row(self, kind, tile=-1, a=0, b=0):
        self.seq += 1
        return (self.clock(), self.seq, kind, int(tile), int(a), int(b))

    def record(self, kind, tile=-1, a=0, b=0):
        if kind not in EVENTS:
            return
        with self.lock:
            row = self._row(kind, tile, a, b)
            while self.rows and self.rows[0][0] < row[0] - PRE_NS:
                self.rows.popleft()
            self.rows.append(row)
            if self.capture is not None and len(self.capture) < 2 * CAP:
                self.capture.append(row)

    def mark(self):
        with self.lock:
            if self.capture is not None:
                return False
            row = self._row("mark")
            while self.rows and self.rows[0][0] < row[0] - PRE_NS:
                self.rows.popleft()
            self.rows.append(row)
            self.capture = list(self.rows)
            self.timer = threading.Timer(self.post_seconds, self.flush)
            self.timer.daemon = True
            self.timer.start()
        log.info("presentation metadata trace marked; exporting after %s seconds", self.post_seconds)
        return True

    def flush(self):
        with self.lock:
            if self.capture is None:
                return None
            rows, self.capture = self.capture, None
            timer, self.timer = self.timer, None
        if timer is not None:
            timer.cancel()
        destination = self.directory / ("presentation-" + uuid.uuid4().hex + ".json")
        try:
            with destination.open("x", encoding="utf-8") as f:
                json.dump({"schema":1,"clock":"monotonic_ns","wall_anchor_ns":self.wall_ns,
                    "monotonic_anchor_ns":self.anchor_ns,
                    "fields":["monotonic_ns","sequence","event","tile","a","b"],
                    "limitations":["draw submitted/force return are not physical scan-out",
                        "keyframe input is an assembled AU, not raw wire arrival",
                        "bounded event history; older events or tail may be omitted"],
                    "events":rows}, f, separators=(",",":"))
            log.info("presentation metadata trace saved (%d events)", len(rows))
            return destination
        except OSError:
            log.warning("presentation trace export failed")
            return None
