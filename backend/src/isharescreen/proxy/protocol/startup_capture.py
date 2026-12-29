"""Opt-in, local, redacted witness for initial video parser inputs.

No full packets, RTP identities, parameter bodies, or slice bodies. A header
can be ambiguous across codecs, so even alleged parameter NALs are redacted.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

MAX_BYTES = 96 * 1024
MAX_SAMPLES = 72


def _ap_shape(payload: bytes, start: int, dond: bool = False) -> dict:
    n = len(payload)
    sizes = []
    types = []
    pos = start
    while pos < n and len(sizes) < 8:
        if dond and sizes:
            pos += 1
        if pos + 2 > n:
            return {"sizes": sizes, "types": types, "status": "truncated-length"}
        size = int.from_bytes(payload[pos:pos + 2], "big")
        sizes.append(size)
        pos += 2
        if size < 2 or pos + size > n:
            return {"sizes": sizes, "types": types, "status": "invalid-size"}
        types.append((payload[pos] >> 1) & 63)
        pos += size
    return {"sizes": sizes, "types": types, "status": (
        "empty" if not sizes else "exact" if pos == n else "sample-cap")}


class StartupCapture:
    def __init__(self, path: Path, codec: str):
        self.path = path
        self.codec = codec
        self.samples: list[dict] = []
        self.shape_counts: dict[str, int] = {}

    @classmethod
    def begin(cls, codec: str) -> StartupCapture | None:
        raw = os.environ.get("ISS_STARTUP_CAPTURE_DIR")
        if not raw:
            return None
        try:
            path = Path(raw)
            if path.is_absolute() and path.is_dir():
                return cls(path / "startup-parser.jsonl", codec)
        except (OSError, ValueError):
            pass
        return None

    def payload(self, payload: bytes, marker: bool) -> None:
        if not payload:
            self._count("empty")
            return
        h0 = payload[0]
        htype = (h0 >> 1) & 63
        if self.codec == "avc":
            shape = "apple-config" if h0 == 0x92 else f"avc-type-{h0 & 31}"
        else:
            shape = "hevc-ap" if htype == 48 else "hevc-fu" if htype == 49 else f"hevc-type-{htype}"
        # Sample early packets AND preserve sightings of rare shapes after
        # the early budget fills, without allowing FU floods to drown those out.
        seen = self._count(shape)
        if len(self.samples) >= MAX_SAMPLES or (seen > 2 and len(self.samples) >= 24):
            return
        sample = {"shape": shape, "length": len(payload),
                  "header_byte": h0, "marker": marker}
        if self.codec == "hevc" and htype == 48:
            sample["apple_layout"] = _ap_shape(payload, 4)
            sample["without_donl"] = _ap_shape(payload, 2)
            sample["with_dond"] = _ap_shape(payload, 4, True)
        elif self.codec == "hevc" and htype == 49 and len(payload) >= 3:
            fh = payload[2]
            sample.update(start=bool(fh & 128), end=bool(fh & 64), inner_type=fh & 63)
        elif self.codec == "avc" and h0 == 0x92:
            sample.update(has_avc1=b"avc1" in payload, has_avcc=b"avcC" in payload)
        self.samples.append(sample)

    def _count(self, shape: str) -> int:
        n = self.shape_counts.get(shape, 0) + 1
        self.shape_counts[shape] = n
        return n

    def finish(self, *, packets: int, decrypted: int, selected_groups: int,
               pending_groups: int, vps: bytes | None, sps: bytes | None,
               pps: dict[int, bytes], outcome: str) -> None:
        parameters = {}
        for kind, data in (("vps", vps), ("sps", sps)):
            if data:
                parameters[kind] = {"size": len(data), "header_byte": data[0]}
        parameters["pps"] = [{"size": len(d), "header_byte": d[0]}
                             for d in list(pps.values())[:8] if d]
        report = {"schema": 1, "selected_parser": self.codec, "packets": packets,
                  "decrypted": decrypted, "selected_groups": selected_groups,
                  "pending_groups": pending_groups, "outcome": outcome,
                  "parameters": parameters, "shape_counts": self.shape_counts,
                  "samples": self.samples}
        try:
            line = (json.dumps(report, separators=(",", ":")) + "\n").encode("ascii")
            size = self.path.stat().st_size if self.path.exists() else 0
            if size + len(line) <= MAX_BYTES:
                with self.path.open("ab") as target:
                    target.write(line)
        except OSError:
            # A diagnostic directory failure must not break connection startup.
            pass

