import pathlib,sys
sys.path.insert(0,str(pathlib.Path(__file__).parent/"src"))
from isharescreen.frontend.desktop.hosted_input import HostedInput
TOKEN="a"*32
class Sink:
    def __init__(self):self.events=[]
    def key_event(self,*a):self.events.append(("key",*a))
    def pointer_event(self,*a):self.events.append(("pointer",*a))
    def scroll_event(self,*a):self.events.append(("wheel",*a))
class Driver:
    def __init__(self,remap=False):
        self.s=Sink();self.i=HostedInput(TOKEN,7,self.s,remap)
        self.n=0;self.e=1;self.p=(9,640,360,(100,50,160,90))
    def send(self,kind,a=0,b=0,c=0,d=0,**overrides):
        self.n+=1
        row=dict(Schema=1,Token=TOKEN,Generation=7,Sequence=self.n,Epoch=self.e,StateSequence=self.p[0] if self.p else 9,Kind=kind,A=a,B=b,C=c,D=d)
        row.update(overrides)
        return self.i.accept(row,self.p)
z=Driver()
assert not z.send("key",0x10,42,1,0) and not z.s.events
assert z.send("focus")
# Shift held across drag; release ordering independent of current modifier flags.
assert z.send("key",0x10,42,1,0)
assert z.send("button",320,180,1,1)
assert z.send("move",-20,500)
assert z.send("key",0x12,56,1,0)
assert z.send("key",0x09,15,1,0)
assert z.send("key",0x12,56,0,0)
assert z.send("key",0x09,15,0,0)
assert z.send("blur")
assert z.s.events==[("key",True,0xffe1),("pointer",1,180,95),("pointer",1,100,139),("key",True,0xffe9),("key",True,0xff09),("key",False,0xffe9),("key",False,0xff09),("key",False,0xffe1),("pointer",0,100,139)],z.s.events
assert not z.send("key",0x10,42,0,0) and len(z.s.events)==9
z.e=2;assert z.send("focus")
# Regular text and modifiers: no duplicate char under Ctrl shortcut.
assert z.send("key",0x41,30,1,0);assert z.send("char",ord("A"));assert z.send("key",0x41,30,0,0)
assert z.send("key",0x11,29,1,0);assert z.send("key",0x57,17,1,0);assert z.send("char",ord("w"))
assert z.send("key",0x11,29,0,0);assert z.send("key",0x57,17,0,0)
assert z.s.events[-6:]==[("key",True,65),("key",False,65),("key",True,0xffe3),("key",True,119),("key",False,0xffe3),("key",False,119)]
# Fitted 320x200 image viewport 320x180 with top/bottom bars.
z.p=(10,320,200,(100,50,160,90));z.i.fence(z.p);assert not z.i.focused
z.e=3;assert z.send("focus")
n=len(z.s.events);assert z.send("button",100,0,1,1);assert len(z.s.events)==n
assert z.send("button",160,100,1,1) and z.s.events[-1]==("pointer",1,180,95)
assert z.send("wheel",160,100,0,120) and z.s.events[-1]==("pointer",1,180,95)
assert z.send("button",160,100,1,0)
for _ in range(10):assert z.send("wheel",160,100,0,1)
assert z.s.events[-1]==("wheel",180,95,0,-1),z.s.events
assert z.send("key",0xa3,285,1,0)
assert not z.send("key",0x41,30,1,0,Token="b"*32) and z.i.closed
assert z.s.events[-1]==("key",False,0xffe4)
for bad in [{"Sequence":99},{"Generation":8},{"Epoch":0},{"Kind":"unknown"}]:
    m=Driver();assert m.send("focus");assert m.send("key",0xa0,42,1,0);assert not m.send("key",0x41,30,1,0,**bad);assert m.i.closed and m.s.events[-1]==("key",False,0xffe1)
m=Driver(True);assert m.send("focus");assert m.send("key",0x11,29,1,0);assert m.s.events[-1]==("key",True,0xffeb)
m.i.fence(None);assert m.s.events[-1]==("key",False,0xffeb);m.i.close();assert m.s.events.count(("key",False,0xffeb))==1
print("PASS exact hosted input scope, reverse modifier release, drag release, letterboxing, chord/repeat text separation, focus/geometry fence, bounded wheel and stale refusal")
# Actual RFB InputController encoding, generated socket only.
from isharescreen.proxy.input import InputController
from isharescreen.proxy.protocol.rfb import build_key_event,build_pointer_event
class RecordingSocket:
    def __init__(self):self.packets=[]
    def sendall(self,payload):self.packets.append(payload)
x=Driver();wire=RecordingSocket();x.i.sink=InputController(wire,None,server_width=1000,server_height=1000)
assert x.send("focus")
assert x.send("key",0x10,42,1,0)
assert x.send("button",320,180,1,1)
assert x.send("key",0x12,56,1,0)
assert x.send("key",0x09,15,1,0)
assert x.send("key",0x12,56,0,0)
assert x.send("blur")
assert wire.packets==[
    build_key_event(down=True,keysym=0xffe1),
    build_pointer_event(buttons=1,x=180,y=95),
    build_key_event(down=True,keysym=0xffe9),
    build_key_event(down=True,keysym=0xff09),
    build_key_event(down=False,keysym=0xffe9),
    build_key_event(down=False,keysym=0xff09),
    build_key_event(down=False,keysym=0xffe1),
    build_pointer_event(buttons=0,x=180,y=95)]
print("PASS eight exact real RFB wire packets: held modifier/drag and reverse release on focus loss; no socket opened")
