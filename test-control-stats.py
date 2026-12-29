# SPDX-License-Identifier: AGPL-3.0-or-later
import asyncio,json,pathlib,sys,types
root=pathlib.Path(__file__).resolve().parent
sys.path.insert(0,str(root/"src"))
from isharescreen.frontend.wt.server import WebTransportBridge
from isharescreen.proxy.input import InputController
class Sink:
 def __init__(self):self.calls=0
 def sendall(self,payload):
  self.calls+=1
  raise TimeoutError("generated partial write")
async def main():
 b=WebTransportBridge(types.SimpleNamespace(dynamic_resolution=False,advertise=None))
 app=b._http_bootstrap_app()
 handler=next(r.handler for r in app.router.routes() if r.method=="GET" and r.resource.canonical=="/stats")
 async def snapshot():
  raw=json.loads((await handler(None)).text)
  assert set(raw["control_write"])=={"generation","state"}
  return raw["control_write"]
 assert await snapshot()=={"generation":0,"state":"unavailable"}
 sock=Sink(); ctrl=InputController(sock,None,server_width=100,server_height=100)
 b._session=types.SimpleNamespace(input=ctrl,hw_accel=None,packet_stats=(0,0),last_publish_age_s=0,lost_pkts_per_tile=[])
 assert await snapshot()=={"generation":0,"state":"not observed"}
 assert not ctrl.key_event(True,0xffe1)
 assert await snapshot()=={"generation":0,"state":"write failed"}
 assert not ctrl.key_event(False,0xffe1)
 assert await snapshot()=={"generation":0,"state":"write fenced"} and sock.calls==1
 b._reconnect_pending=True;b._input_generation=1
 assert await snapshot()=={"generation":1,"state":"unavailable"}
 b._session=types.SimpleNamespace(input=InputController(Sink(),None,server_width=100,server_height=100))
 b._reconnect_pending=False
 assert await snapshot()=={"generation":1,"state":"not observed"}
 print(json.dumps(dict(pass_=True,actualStatsHandler=True,generatedOnly=True,noRemote=True,checks=6)))
asyncio.run(main())
