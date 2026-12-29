# SPDX-License-Identifier: AGPL-3.0-or-later
import asyncio, pathlib, sys, ssl, os, json, socket, hashlib, re
from fractions import Fraction
from types import SimpleNamespace
import av, numpy as np
from aioquic.quic.configuration import QuicConfiguration
from aioquic.h3.connection import H3_ALPN
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from isharescreen.frontend.wt import server as s
from isharescreen.frontend.wt.owned_bridge import OwnedBridgePair
from isharescreen.frontend.wt.cert import make_self_signed
root=pathlib.Path(__file__).resolve().parent
expected=root.parent/"iSS-Input-Repair-Combined-1911"/"src"/"isharescreen"/"frontend"/"wt"/"server.py"
assert pathlib.Path(s.__file__).resolve()==expected
def deny_session(*a,**kw):raise AssertionError("No real remote session or trust")
s.Session=deny_session;s.trust_cert_in_keychain=deny_session
dotnet=r"C:\Program Files\dotnet\dotnet.exe"
dll=root/"bin"/"Release"/"net10.0-windows"/"TracePreviewLauncher.dll"
def denied(event,args):
    if event in {"socket.connect","socket.bind","socket.sendto"}:
        addr=args[1]
        if isinstance(addr,tuple) and addr[0] not in ("127.0.0.1","::1","::ffff:127.0.0.1"):
            raise PermissionError("only generated loopback")
    if event=="subprocess.Popen" and (args[0] is None or pathlib.Path(args[0]).resolve()!=pathlib.Path(dotnet) or str(dll) not in str(args[1]) or "--generated-local-video" not in str(args[1])):
        raise PermissionError("only exact native test")
    if event in {"os.kill","os.startfile"}:raise PermissionError("no arbitrary process action")
sys.addaudithook(denied)

def encode(left,right):
    pixels=np.zeros((192,320,3),dtype=np.uint8)
    pixels[:,:160]=left;pixels[:,160:]=right
    frame=av.VideoFrame.from_ndarray(pixels,format="rgb24")
    ctx=av.CodecContext.create("libx264","w")
    ctx.width=320;ctx.height=192;ctx.pix_fmt="yuv420p"
    ctx.time_base=Fraction(1,10);ctx.framerate=10
    ctx.options={"preset":"ultrafast","tune":"zerolatency","profile":"baseline","x264-params":"keyint=1:repeat-headers=1:annexb=1"}
    frame.pts=0
    packets=ctx.encode(frame)+ctx.encode(None)
    assert len(packets)==1 and packets[0].is_keyframe
    data=bytes(packets[0])
    units=re.split(b"\x00\x00(?:\x00)?\x01",data)
    sps=next(n for n in units if n and n[0]&31==7)
    assert any(n and n[0]&31==5 for n in units)
    return data,"avc1."+sps[1:4].hex()

class GeneratedVideoBridge(s.WebTransportBridge):
    def __init__(self,frame,codec):
        super().__init__(SimpleNamespace(dynamic_resolution=False,advertise=None,hidpi="off"),port=0)
        self.frame=frame;self.codec=codec;self.tasks={};self.connects=0;self.sent=0;self.no_remote=True
        self.events=[];self.delayed={};self.delivered=[]
        self._session=SimpleNamespace(is_connected=True,input=SimpleNamespace(pointer_event=lambda *args:self.events.append(args)))
    def add_viewer(self,viewer):
        self.viewers.append(viewer);self.connects+=1
        self.tasks[viewer]=asyncio.create_task(self.pump(viewer))
    async def pump(self,viewer):
        config={"num_tiles":1,"canvas_w":320,"canvas_h":192,"tile_h":192,"codec":self.codec,"display_rects":[],"content_rect":None,"hidpi_scale":1}
        await asyncio.sleep(.15);viewer.send_frame(s._config_envelope(json.dumps(config).encode()))
        await asyncio.sleep(.2);seq=0
        while viewer in self.viewers and seq<160:
            viewer.send_frame(s._frame_envelope(self.frame,True,int(seq*200000),0,seq))
            self.sent+=1;seq+=1;await asyncio.sleep(.2)
    def remove_viewer(self,viewer):
        if viewer in self.viewers:
            self._release_pointer_owner(viewer)
            self.viewers.remove(viewer)
            self._pointer_state.pop(viewer,None)
        task=self.tasks.pop(viewer,None)
        if task:task.cancel()
    def request_keyframe(self,*a,**kw):pass
    def handle_input_event(self,msg,viewer=None):
        if msg.get("type") != "mouse":return
        super().handle_input_event(msg,viewer)
        if msg.get("edge") is True and msg.get("buttons")==0:
            delayed=self.delayed.pop(viewer,None)
            if delayed is not None:
                before=len(self.events)
                super().handle_input_datagram(viewer,delayed)
                self.delivered.append({"before":before,"after":len(self.events),"up":self.events[-1]})
    def handle_input_datagram(self,viewer,data):
        if len(data)==21 and int.from_bytes(data[9:13],"big")==1 and viewer not in self.delayed:
            self.delayed[viewer]=data
        else:super().handle_input_datagram(viewer,data)

async def create(left,right):
    frame,codec=encode(left,right)
    cert,key,digest=make_self_signed()
    config=QuicConfiguration(is_client=False,alpn_protocols=H3_ALPN,max_datagram_frame_size=65536)
    config.certificate=x509.load_pem_x509_certificate(cert)
    config.private_key=serialization.load_pem_private_key(key,None)
    bridge=GeneratedVideoBridge(frame,codec);bridge.cert_sha256=digest
    pair=await OwnedBridgePair.bind(bridge._http_bootstrap_app,configuration=config,create_protocol=lambda *a,**k:s._BridgeProtocol(*a,bridge=bridge,**k))
    bridge._port=pair.port
    return pair,bridge

async def main():
    assert len(sys.argv)==2 and hashlib.sha256(dll.read_bytes()).hexdigest()==sys.argv[1].lower()
    proof=root/"native-video-proof";proof.mkdir(exist_ok=False)
    a=b=None;child=None;bridges=[]
    try:
        a,p=await create((230,20,20),(20,20,230));bridges.append(p)
        b,q=await create((20,220,20),(230,230,20));bridges.append(q)
        assert a.port!=b.port
        child=await asyncio.create_subprocess_exec(dotnet,str(dll),"--generated-local-video",str(a.port),str(b.port),cwd=proof,executable=dotnet,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE)
        try:stdout,stderr=await asyncio.wait_for(child.communicate(),55)
        except asyncio.TimeoutError:child.kill();await child.wait();raise
        (proof/"native.stdout").write_bytes(stdout);(proof/"native.stderr").write_bytes(stderr)
        (proof/"native.exit").write_text(str(child.returncode))
        counts=[{"connects":x.connects,"framesSent":x.sent,"codec":x.codec,"noRemote":x.no_remote,"pointerEvents":x.events,"delayedDeliveries":x.delivered} for x in bridges]
        print(json.dumps({"generatedOnly":True,"nativeExit":child.returncode,"peerCounts":counts,"distinctPorts":a.port!=b.port,"realViewerHtml":True}))
        if child.returncode:raise AssertionError("Native generated video failed")
        assert all(x.connects==1 and x.sent>0 and x.no_remote for x in bridges)
        exact=json.loads((proof/"stimulus.json").read_text())
        for i,x in enumerate(bridges):
            coords=[json.loads(v) for v in exact[i]]
            assert len(coords)==8
            expected=[]
            for step,xy in enumerate(coords):
                tx,ty=[(64,48),(128,80),(192,120),(240,144)][step%4]
                assert abs(xy[0]-tx)<=2 and abs(xy[1]-ty)<=2
                if step%4!=1:expected.append((1 if step%4==0 else 0,*xy))
            assert len(x.delivered)==2 and all(v["before"]==v["after"] and v["up"]==expected[j*3+1] for j,v in enumerate(x.delivered)),x.delivered
            assert x.events==expected,(x.events,expected)
    finally:
        for p in bridges:
            for viewer in tuple(p.viewers):p.remove_viewer(viewer)
        if a:await a.close()
        if b:await b.close()
asyncio.run(asyncio.wait_for(main(),65))

