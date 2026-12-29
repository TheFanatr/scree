# SPDX-License-Identifier: AGPL-3.0-or-later
import asyncio, sys, pathlib, ssl, socket, tempfile, json
from types import SimpleNamespace
from aioquic.asyncio.client import connect
from aioquic.asyncio.protocol import QuicConnectionProtocol
from aioquic.quic.configuration import QuicConfiguration
from aioquic.h3.connection import H3_ALPN
import os, io, contextlib
root=pathlib.Path(__file__).resolve().parent
from isharescreen.frontend.wt import server as s
assert pathlib.Path(s.__file__).resolve()==root/"src"/"isharescreen"/"frontend"/"wt"/"server.py"
from isharescreen.frontend.wt.cert import make_self_signed
client_count=0
def deny_external(event,args):
    if event in {"socket.connect","socket.bind","socket.sendto"}:
        addr=args[1]
        if isinstance(addr,tuple) and addr[0] not in ("127.0.0.1","::1","::ffff:127.0.0.1") and not (event=="socket.bind" and addr[0]=="::" and client_count>0):
            raise PermissionError("generated loopback only")
    if event in {"subprocess.Popen","os.kill","os.startfile"}:
        raise PermissionError("no process or external launch")
sys.addaudithook(deny_external)
def refused(*args,**kwargs):raise AssertionError("real session or trust invoked")
s.Session=refused;s.trust_cert_in_keychain=refused;s.is_cert_trusted=lambda _:False

async def http(port,path):
    r,w=await asyncio.open_connection("127.0.0.1",port)
    try:
        w.write(f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n".encode());await w.drain()
        head,body=(await r.read()).split(b"\r\n\r\n",1);assert b"200 OK" in head
        return body
    finally:w.close();await w.wait_closed()
async def ping(port,cert):
    conf=QuicConfiguration(is_client=True,alpn_protocols=H3_ALPN,server_name="localhost",verify_mode=ssl.CERT_REQUIRED,cadata=cert)
    global client_count
    client_count+=1
    try:
        async with connect("127.0.0.1",port,configuration=conf,create_protocol=QuicConnectionProtocol) as p:
            await asyncio.wait_for(p.ping(),3)
    finally:
        client_count-=1
async def stop(task):
    task.cancel()
    try:await task
    except asyncio.CancelledError:pass
async def ready(bridge, task):
    for _ in range(100):
        if task.done():await task;raise AssertionError("early exit")
        if bridge._port>0 and bridge._http_runner is not None:return bridge._port
        await asyncio.sleep(.02)
    raise TimeoutError("actual bridge not ready")
async def main():
    with tempfile.TemporaryDirectory(prefix="generated-bridge-certs-",dir=root) as td:
        records=[]
        for key in ("a","b"):
            cert,pem,digest=make_self_signed()
            cp=pathlib.Path(td)/(key+".cert");kp=pathlib.Path(td)/(key+".key")
            cp.write_bytes(cert);kp.write_bytes(pem);records.append((cp,kp,digest,cert))
        index=iter(records)
        s.write_cert=lambda ignored: next(index)[:3]
        # Actual run_async branch and actual bootstrap route; Session creation
        # is denied above, and no WebTransport CONNECT or real input occurs.
        a=s.WebTransportBridge(SimpleNamespace(dynamic_resolution=False),port=0)
        b=s.WebTransportBridge(SimpleNamespace(dynamic_resolution=False),port=0)
        os.environ["ISS_NATIVE_VIEWER_NONCE"]="a"*32;ta=asyncio.create_task(a.run_async());tb=None
        try:
            pa=await ready(a,ta);os.environ["ISS_NATIVE_VIEWER_NONCE"]="b"*32;tb=asyncio.create_task(b.run_async());pb=await ready(b,tb)
            assert pa!=pb and (await http(pa,"/cert-hash")).decode()==records[0][2]
            assert (await http(pb,"/cert-hash")).decode()==records[1][2]
            expected=(root/"src"/"isharescreen"/"frontend"/"wt"/"static"/"index.html").read_bytes()
            assert await http(pa,"/")==expected and await http(pb,"/")==expected
            await asyncio.gather(ping(pa,records[0][3]),ping(pb,records[1][3]))
            await stop(ta);assert a._http_runner is None
            try:await asyncio.open_connection("127.0.0.1",pa);raise AssertionError("stopped listener")
            except OSError:pass
            await ping(pb,records[1][3]);assert (await http(pb,"/cert-hash")).decode()==records[1][2]
            await stop(tb);assert b._http_runner is None
            assert a._session is None and b._session is None
            print(json.dumps({"actualBridgeRunAsync":2,"pairedTcpQuic":True,"realBootstrapExact":True,"perBridgeCertHashVerified":True,"closeOneOtherIntact":True,"noRemoteSessionOrTrust":True}))
        finally:
            if not ta.done():await stop(ta)
            if tb and not tb.done():await stop(tb)
out=io.StringIO()
with contextlib.redirect_stdout(out):asyncio.run(asyncio.wait_for(main(),20))
lines=out.getvalue().splitlines()
assert len(lines)==3 and lines[0].startswith("iShareScreen owned-bridge "+"a"*32+" http://127.0.0.1:") and lines[1].startswith("iShareScreen owned-bridge "+"b"*32+" http://127.0.0.1:")
assert lines[0].split()[-1]!=lines[1].split()[-1]
print(lines[2])
print(json.dumps({"actualNonceBoundServerNotices":2,"independentPorts":True,"noNoticeTokenInReceipt":True}))

