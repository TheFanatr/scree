# SPDX-License-Identifier: AGPL-3.0-or-later
"""Generated partial framed write; no OS input, network, or remote data."""
import pathlib,sys,json
root=pathlib.Path(sys.argv[1]).resolve();sys.path.insert(0,str(root))
from isharescreen.proxy.protocol.enc1103 import StreamCipher
from isharescreen.proxy.input import InputController
from isharescreen.frontend.desktop.local_interaction_health import LocalInteractionHealth
from Crypto.Cipher import AES
mode=sys.argv[2]
key=b"\x01"*16;cbc=b"\x02"*16;iv=b"\x03"*16
blob=b"\x00"*4+AES.new(key,AES.MODE_ECB).encrypt(cbc+iv)
def cipher():return StreamCipher(blob,ecb_key=key)
class FaultSink:
    def __init__(self): self.calls=0;self.wire=bytearray()
    def sendall(self,data):
        self.calls+=1
        if self.calls==1:
            self.wire.extend(data[:3])
            raise TimeoutError("generated partial write")
        self.wire.extend(data)
report=[]
for encrypted in (False,True):
    sink=FaultSink();c=cipher() if encrypted else None
    ctrl=InputController(sink,c,server_width=100,server_height=100)
    assert not ctrl.key_event(True,0xffe1)
    assert ctrl.local_write_observation()==(1,"write failed")
    first=len(sink.wire);ctr=c._enc_ctr if c else None
    second=ctrl.key_event(False,0xffe1)
    if mode=="parent":
        assert second and sink.calls==2 and ctrl.local_write_observation()==(2,"locally written")
    else:
        assert not second and sink.calls==1 and len(sink.wire)==first
        assert ctrl.local_write_observation()==(2,"write fenced")
        assert ctrl.local_key_release_observation()==(1,1,"write fenced")
        if c:
            try:c.encrypt_and_send(sink,b"alternate writer")
            except OSError:pass
            else:raise AssertionError("cross-writer not fenced")
            assert c._enc_ctr==ctr and sink.calls==1
        health=LocalInteractionHealth();health.note("begin",1);health.note("focus",2);health.note("frame",2.1)
        assert "TX fenced; reconnect" in health.compact(3,ctrl.local_write_observation(),ctrl.local_key_release_observation())
    report.append(dict(encrypted=encrypted,second=second,calls=sink.calls,firstBytes=first,finalBytes=len(sink.wire),status=ctrl.local_write_observation()))
# Fresh generation healthy path unaffected, exact cipher framing/decode.
class Sink:
    def __init__(self):self.wire=bytearray()
    def sendall(self,data):self.wire.extend(data)
s=Sink();tx=cipher();rx=cipher();ctrl=InputController(s,tx,server_width=100,server_height=100)
assert ctrl.key_event(True,0xffe1) and ctrl.key_event(False,0xffe1)
msgs,consumed=rx.decrypt_stream(bytes(s.wire))
assert consumed==len(s.wire) and len(msgs)==2 and msgs[0][:2]==b"\x04\x01" and msgs[1][:2]==b"\x04\x00"
print(json.dumps(dict(mode=mode,pass_=True,generatedOnly=True,noRemote=True,results=report,freshGenerationHealthy=True)))
