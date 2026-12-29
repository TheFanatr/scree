# SPDX-License-Identifier: AGPL-3.0-or-later
import asyncio, pathlib, sys, os, json, socket, hashlib
from aiohttp import web
from aioquic.quic.configuration import QuicConfiguration
from aioquic.h3.connection import H3_ALPN
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from isharescreen.frontend.wt import server as s
from isharescreen.frontend.wt.owned_bridge import OwnedBridgePair
from isharescreen.frontend.wt.cert import make_self_signed
root=pathlib.Path(__file__).resolve().parent
expected_server=root.parent/"iSS-Native-Viewer-Backend-1831"/"src"/"isharescreen"/"frontend"/"wt"/"server.py"
assert pathlib.Path(s.__file__).resolve()==expected_server
def deny_session(*a,**kw):raise AssertionError("No real session or trust")
s.Session=deny_session;s.trust_cert_in_keychain=deny_session
dotnet=r"C:\Program Files\dotnet\dotnet.exe"
dll=root/"bin"/"Release"/"net10.0-windows"/"TracePreviewLauncher.dll"
def denied(event,args):
    if event in {"socket.connect","socket.bind","socket.sendto"}:
        addr=args[1]
        if isinstance(addr,tuple) and addr[0] not in ("127.0.0.1","::1","::ffff:127.0.0.1"):
            raise PermissionError("only generated loopback")
    if event=="subprocess.Popen" and (args[0] is None or pathlib.Path(args[0]).resolve()!=pathlib.Path(dotnet) or str(dll) not in str(args[1]) or "--generated-local-wt" not in str(args[1])):
        raise PermissionError("only exact native test")
    if event in {"os.kill","os.startfile"}:raise PermissionError("no arbitrary process action")
sys.addaudithook(denied)

class GeneratedPeer:
    def __init__(self,label,digest):
        self.label=label;self.cert_sha256=digest;self.viewers=[];self.connects=0;self.dgrams=0;self.streams=0;self.refused=0
    def add_viewer(self,viewer):
        self.connects+=1;self.viewers.append(viewer)
    def remove_viewer(self,viewer):
        if viewer in self.viewers:self.viewers.remove(viewer)
    def request_keyframe(self,*a,**kw):raise AssertionError("No real video")
    def handle_input_event(self,msg,viewer):
        if msg != {"type":"generated-probe","value":self.label}:self.refused+=1;return
        self.streams+=1;viewer.send_frame(("stream-"+self.label).encode())
    def handle_input_datagram(self,viewer,data):
        if data != ("probe-"+self.label).encode():self.refused+=1;return
        self.dgrams+=1
        viewer.h3.send_datagram(stream_id=viewer.session_id,data=("datagram-"+self.label).encode())
        viewer.transmit()

HTML="""<!doctype html><meta charset=utf-8><title>Generated transport</title>
<style>body{font:16px Segoe UI,sans-serif;padding:16px;background:#151c24;color:#f2f5f7}main{max-width:40rem}#state{overflow-wrap:anywhere}</style><main><h1>Generated loopback transport</h1><p id=state>Connecting</p><p>Isolated WebTransport echo. No remote session.</p></main>
<script>
(async()=>{ const state=document.querySelector('#state'),label=__LABEL__,hash=__HASH__;
const dec=new TextDecoder(),enc=new TextEncoder(),deadline=(p,n)=>Promise.race([p,new Promise((_,r)=>setTimeout(()=>r(Error('timeout '+n)),8000))]);
let wt;try{
 if(!isSecureContext||typeof WebTransport!=='function')throw Error('WebTransport unavailable');
 const bytes=Uint8Array.from(hash.match(/../g).map(x=>parseInt(x,16)));
 wt=new WebTransport('https://'+location.host+'/wt',{serverCertificateHashes:[{algorithm:'sha-256',value:bytes}]});
 await deadline(wt.ready,'ready');
 const dreader=wt.datagrams.readable.getReader(),dw=wt.datagrams.writable.getWriter();
 await dw.write(enc.encode('probe-'+label)); const dg=await deadline(dreader.read(),'datagram');
 if(dg.done||dec.decode(dg.value)!=='datagram-'+label)throw Error('datagram mismatch');
 const incoming=wt.incomingUnidirectionalStreams.getReader();
 const b=await deadline(wt.createBidirectionalStream(),'outgoing stream'),writer=b.writable.getWriter();
 await writer.write(enc.encode(JSON.stringify({type:'generated-probe',value:label})+'\\n'));await writer.close();
 const msg=await deadline(incoming.read(),'incoming stream');if(msg.done)throw Error('missing stream');
 const sr=msg.value.getReader();let result='';for(;;){let piece=await deadline(sr.read(),'stream data');if(piece.done)break;result+=dec.decode(piece.value,{stream:true});}
 result+=dec.decode();if(result!=='stream-'+label)throw Error('stream mismatch');
 state.textContent='PASS:'+location.port;
 }catch(e){state.textContent='FAIL:'+String(e.name)+':'+String(e.message);}finally{if(wt)try{wt.close()}catch(e){}}
})();
</script>"""

async def create(label):
    cert,key,digest=make_self_signed();config=QuicConfiguration(is_client=False,alpn_protocols=H3_ALPN,max_datagram_frame_size=65536)
    config.certificate=x509.load_pem_x509_certificate(cert)
    config.private_key=serialization.load_pem_private_key(key,None)
    peer=GeneratedPeer(label,digest)
    def make_app():
        async def page(req):
            html=HTML.replace("__LABEL__",json.dumps(label)).replace("__HASH__",json.dumps(digest))
            csp="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src https://127.0.0.1:"+str(req.transport.get_extra_info("sockname")[1])
            return web.Response(text=html,content_type="text/html",headers={"Content-Security-Policy":csp,"Cache-Control":"no-store"})
        a=web.Application();a.router.add_get("/",page);return a
    pair=await OwnedBridgePair.bind(make_app,configuration=config,create_protocol=lambda *a,**k:s._BridgeProtocol(*a,bridge=peer,**k))
    return pair,peer

async def main():
    assert len(sys.argv)==2 and hashlib.sha256(dll.read_bytes()).hexdigest()==sys.argv[1].lower()
    a=b=None;child=None
    proof=root/"native-wt-proof-retry";proof.mkdir(exist_ok=False)
    try:
        a,peerA=await create("alpha");b,peerB=await create("beta")
        assert a.port!=b.port
        child=await asyncio.create_subprocess_exec(dotnet,str(dll),"--generated-local-wt",str(a.port),str(b.port),cwd=proof,executable=dotnet,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE)
        try:
            stdout,stderr=await asyncio.wait_for(child.communicate(),55)
        except asyncio.TimeoutError:
            child.kill();await child.wait();raise
        (proof/"native.stdout").write_bytes(stdout);(proof/"native.stderr").write_bytes(stderr)
        (proof/"native.exit").write_text(str(child.returncode))
        counts=[{"connects":p.connects,"dgrams":p.dgrams,"streams":p.streams,"refused":p.refused} for p in (peerA,peerB)]
        print(json.dumps({"generatedOnly":True,"nativeExit":child.returncode,"peerCounts":counts,"distinctPorts":a.port!=b.port}))
        if child.returncode:raise AssertionError("Native test returned failure")
        assert all(p.connects==1 and p.dgrams==1 and p.streams==1 and p.refused==0 for p in (peerA,peerB))
    finally:
        if a:await a.close()
        if b:await b.close()
asyncio.run(asyncio.wait_for(main(),65))

