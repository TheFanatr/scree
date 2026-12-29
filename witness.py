import pathlib,sys,time,os
root=pathlib.Path(sys.argv[1]);sys.path.insert(0,str(pathlib.Path(__file__).parent/"src"))
from isharescreen.frontend.desktop.hosted_input_pipe import InputPipe
from isharescreen.frontend.desktop.hosted_input import HostedInput
from isharescreen.proxy.input import InputController
from isharescreen.proxy.protocol.rfb import build_key_event,build_pointer_event
class Socket:
    def __init__(self):self.packets=[]
    def sendall(self,b):self.packets.append(b)
token=sys.argv[2];owner=int(sys.argv[3]);wire=Socket()
p=InputPipe(token,7,owner);i=HostedInput(token,7,InputController(wire,None,server_width=1000,server_height=1000))
mode=sys.argv[4]
if mode.endswith("wrong-owner"):
    try:p.connect()
    except ValueError:assert p.closed and wire.packets==[];print("PASS wrong server PID refused before any row")
    else:raise AssertionError("wrong owner accepted")
    sys.exit(0)
if mode.endswith("wrong-client"):
    for _ in range(400):
        if p.connect():break
        time.sleep(.025)
    ended=False
    for _ in range(400):
        try:assert p.drain()==[]
        except OSError:ended=True;break
        time.sleep(.025)
    assert ended and p.closed and wire.packets==[]
    print("PASS unadmitted client received EOF with zero rows")
    sys.exit(0)
try:
    for _ in range(400):
        if p.connect():break
        time.sleep(.025)
    assert not p.closed and p.handle
    for _ in range(400):
        for row in p.drain():assert i.accept(row,(9,640,360,(100,50,160,90))),row
        if i.sequence==6:break
        time.sleep(.025)
    assert i.sequence==6 and i.buttons==1 and len(i.held)==2
    (root/"received").write_text("6 rows")
    ended=False
    for _ in range(400):
        try:p.drain()
        except OSError:ended=True;break
        time.sleep(.025)
    assert ended and p.closed
finally:i.close();p.close()
assert wire.packets==[build_key_event(down=True,keysym=0xffe1),build_pointer_event(buttons=1,x=180,y=95),build_key_event(down=True,keysym=0xffe9),build_key_event(down=True,keysym=0xff09),build_key_event(down=False,keysym=0xffe9),build_key_event(down=False,keysym=0xff09),build_key_event(down=False,keysym=0xffe1),build_pointer_event(buttons=0,x=180,y=95)],wire.packets
print("PASS real cross-process named pipe and exact RFB encoder packets, EOF releases remaining held keys and pointer once")

