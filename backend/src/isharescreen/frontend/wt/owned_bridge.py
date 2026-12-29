# SPDX-License-Identifier: AGPL-3.0-or-later
"""One owner-local HTTP/QUIC listener pair, no process discovery or killing."""
from __future__ import annotations

import asyncio
import errno
import socket
from aiohttp import web
from aioquic.asyncio.server import serve as quic_serve

_HOST = "127.0.0.1"


class OwnedBridgePair:
    def __init__(self, port, runner, quic):
        self.port = port
        self.runner = runner
        self.quic = quic

    @property
    def url(self):
        return f"http://{_HOST}:{self.port}/"

    async def close(self):
        if self.quic is not None:
            quic, self.quic = self.quic, None
            quic.close()
        if self.runner is not None:
            runner, self.runner = self.runner, None
            await runner.cleanup()

    @classmethod
    async def bind(cls, make_app, *, configuration, create_protocol,
                   attempts=16):
        if type(attempts) is not int or not 1 <= attempts <= 32:
            raise ValueError("Invalid listener attempt budget")
        for attempt in range(attempts):
            tcp = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            runner = quic = None
            phase = "tcp"
            committed = False
            try:
                if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                    tcp.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                tcp.bind((_HOST, 0))
                port = tcp.getsockname()[1]
                phase = "udp"
                quic = await quic_serve(host=_HOST, port=port,
                                        configuration=configuration,
                                        create_protocol=create_protocol)
                # TCP has remained exclusively reserved; no release/rebind
                # race. The app factory runs only after the paired UDP bind.
                phase = "http"
                runner = web.AppRunner(make_app(), access_log=None)
                await runner.setup()
                site = web.SockSite(runner, tcp)
                await site.start()
                pair = cls(port, runner, quic)
                committed = True
                return pair
            except OSError as exc:
                if phase != "udp" or (exc.errno != errno.EADDRINUSE and
                   getattr(exc, "winerror", None) != 10048) or attempt + 1 == attempts:
                    raise
            finally:
                if not committed:
                    if quic is not None:
                        quic.close()
                    try:
                        if runner is not None:
                            await runner.cleanup()
                    finally:
                        tcp.close()
        raise RuntimeError("Owned bridge allocation exhausted")

