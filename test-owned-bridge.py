# SPDX-License-Identifier: AGPL-3.0-or-later
import asyncio, sys, pathlib, ssl, socket, json, errno
from types import SimpleNamespace
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from aiohttp import web
from aioquic.asyncio.client import connect as quic_connect
from aioquic.asyncio.protocol import QuicConnectionProtocol
from aioquic.quic.configuration import QuicConfiguration
import isharescreen.frontend.wt as wt
import isharescreen.gui as gui
root=pathlib.Path(__file__).resolve().parent
wt.__path__.insert(0,str(root/"frontend"/"wt"))
gui.__path__.insert(0,str(root/"gui"))
from isharescreen.frontend.wt import owned_bridge as b
from isharescreen.frontend.wt.cert import make_self_signed
from isharescreen.gui import connect as c

def deny_external(event,args):
    if event in {"socket.connect","socket.bind","socket.sendto"}:
        addr=args[1]
        if isinstance(addr,tuple) and addr[0] not in ("127.0.0.1","::","::1","::ffff:127.0.0.1"):
            raise PermissionError("generated loopback only")
    if event in {"subprocess.Popen","os.kill","os.startfile"}:
        raise PermissionError("no process or external launch")
sys.addaudithook(deny_external)

def cfg():
    cert,key,digest=make_self_signed()
    server=QuicConfiguration(is_client=False,alpn_protocols=["iss-generated"])
    server.certificate=x509.load_pem_x509_certificate(cert)
    server.private_key=serialization.load_pem_private_key(key,None)
    client=QuicConfiguration(is_client=True,alpn_protocols=["iss-generated"],
                             server_name="localhost",verify_mode=ssl.CERT_REQUIRED,cadata=cert)
    return server,client,digest

def app(label,digest):
    async def response(req):
        return web.json_response({"owner":label,"certificate":digest})
    a=web.Application();a.router.add_get("/",response);return a

def free(port):
    for kind in (socket.SOCK_STREAM,socket.SOCK_DGRAM):
        with socket.socket(socket.AF_INET,kind) as s:
            if hasattr(socket,"SO_EXCLUSIVEADDRUSE"): s.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
            s.bind(("127.0.0.1",port))

async def http(pair,identity,digest):
    r,w=await asyncio.open_connection("127.0.0.1",pair.port)
    try:
        w.write(b"GET / HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")
        await w.drain()
        result=await r.read()
        head,body=result.split(b"\r\n\r\n",1)
        assert b"200 OK" in head and json.loads(body)=={"owner":identity,"certificate":digest}
    finally:
        w.close();await w.wait_closed()

async def tls(pair,client):
    async with quic_connect("127.0.0.1",pair.port,configuration=client,
                            create_protocol=QuicConnectionProtocol) as connection:
        await asyncio.wait_for(connection.ping(),3)

async def main():
    A,clientA,ha=cfg();B,clientB,hb=cfg();assert ha!=hb
    real=b.quic_serve;attempt_ports=[]
    async def collision_once(*args,**kwargs):
        attempt_ports.append(kwargs["port"])
        if len(attempt_ports)==1:raise OSError(errno.EADDRINUSE,"generated collision")
        return await real(*args,**kwargs)
    b.quic_serve=collision_once
    a=z=None
    try:
        a=await b.OwnedBridgePair.bind(lambda:app("a",ha),configuration=A,create_protocol=QuicConnectionProtocol)
        b.quic_serve=real
        z=await b.OwnedBridgePair.bind(lambda:app("b",hb),configuration=B,create_protocol=QuicConnectionProtocol)
        assert len(attempt_ports)==2 and a.port!=z.port
        assert a.url==f"http://127.0.0.1:{a.port}/"
        await asyncio.gather(http(a,"a",ha),http(z,"b",hb))
        await asyncio.gather(tls(a,clientA),tls(z,clientB))
        ap=a.port;zp=z.port
        await a.close();await a.close();a=None
        await asyncio.sleep(.1)
        # TCP connections can remain in TIME_WAIT after clean shutdown,
        # so require no listener and independently reclaim the owned UDP port.
        try: await asyncio.open_connection("127.0.0.1",ap);raise AssertionError("closed HTTP reached")
        except OSError: pass
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as u:
            u.bind(("127.0.0.1",ap))
        await http(z,"b",hb);await tls(z,clientB)
        await z.close();z=None
        try: await asyncio.open_connection("127.0.0.1",zp);raise AssertionError("closed HTTP reached")
        except OSError: pass
        failed=[]
        async def capture(*args,**kwargs):
            failed.append(kwargs["port"]); return await real(*args,**kwargs)
        b.quic_serve=capture
        def fail(): raise RuntimeError("generated app startup refusal")
        try: await b.OwnedBridgePair.bind(fail,configuration=A,create_protocol=QuicConnectionProtocol);raise AssertionError("failure accepted")
        except RuntimeError as e: assert str(e)=="generated app startup refusal"
        await asyncio.sleep(.1);free(failed[0])
        # Actual Connect helper rejects obsolete children and arbitrary URLs.
        owner=SimpleNamespace();stale=SimpleNamespace()
        c._PROC=owner;c._VIDEO_URL=None
        assert not c._owned_video_url(stale,"open this URL in Chrome/Edge/Firefox: http://127.0.0.1:6900/")
        for bad in ("http://localhost:6900/","http://127.0.0.1:65536/","http://127.0.0.1:0/","http://127.0.0.1:6900/?x=1","http://192.0.2.1:6900/"):
            assert not c._owned_video_url(owner,"open this URL in Chrome/Edge/Firefox: "+bad)
        assert c._owned_video_url(owner,"[INFO] open this URL in Chrome/Edge/Firefox: http://127.0.0.1:6900/")
        assert c._VIDEO_URL=="http://127.0.0.1:6900/" and c._BRIDGE_PORT==0
        c._PROC=None;c._VIDEO_URL=None
        print(json.dumps({"generatedOnly":True,"actualTcpAndQuicOwners":2,"tlsVerified":True,"collisionRetried":True,"failedAppPairReleased":True,"closeOneOtherIntact":True,"staleUrlRejected":True,"arbitraryUrlsRejected":5,"pairedPortsDistinct":True}))
    finally:
        b.quic_serve=real
        if a: await a.close()
        if z: await z.close()

asyncio.run(asyncio.wait_for(main(),20))

