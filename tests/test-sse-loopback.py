import importlib.util,pathlib,sys,json,threading,http.client,socket,time,http.server
root=pathlib.Path(__file__).parent
spec=importlib.util.spec_from_file_location("isharescreen.gui.connect",root/"src/isharescreen/gui/connect.py")
m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)
server=http.server.ThreadingHTTPServer(("127.0.0.1",0),m._Handler); m._GUI_PORT=server.server_port
threading.Thread(target=server.serve_forever,daemon=True).start()
connections=[]
try:
 for i in range(8):
  c=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=15)
  c.request("GET","/events"); response=c.getresponse(); assert response.status==200
  assert response.readline().strip()==b"event: status"
  response.readline();response.readline()
  connections.append((c,response))
 assert len(m._SUBSCRIBERS)==8
 over=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=3)
 over.request("GET","/events"); rr=over.getresponse();assert rr.status==503;over.close()
 m._emit("log","generated delivery")
 assert connections[0][1].readline().strip()==b"event: log"
 assert json.loads(connections[0][1].readline()[6:])=="generated delivery"
 connections[0][1].readline()
 # Actual keepalive framing. Other clients need not consume their pending log.
 assert connections[0][1].readline()==b": keepalive\n"
 assert connections[0][1].readline()==b"\n"
 for c,r in connections: r.close();c.close()
 connections=[]
 # More than one heartbeat may be needed for TCP close to surface.
 end=time.monotonic()+5
 while m._SUBSCRIBERS and time.monotonic()<end:
  for i in range(50):m._emit("log","generated disconnect "+str(i)+"x"*500)
  time.sleep(.05)
 assert not m._SUBSCRIBERS,len(m._SUBSCRIBERS)
 assert m._PROC is None and m._CTRL_SOCK is None
 print(json.dumps({"pass":True,"actualLoopback":True,"admitted":8,"ninthRefused":True,"keepaliveFrameExact":True,"coldSubscribers":len(m._SUBSCRIBERS),"generatedOnly":True,"noRemote":True}))
finally:
 for c,r in connections:r.close();c.close()
 server.shutdown();server.server_close()