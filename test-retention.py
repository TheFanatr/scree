import importlib.util,pathlib,sys,json,threading,hashlib,ast
root=pathlib.Path(__file__).parent
spec=importlib.util.spec_from_file_location("isharescreen.gui.connect",root/"src/isharescreen/gui/connect.py")
m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)
q=m._DiagnosticSubscriber()
q.offer("session_choice",{"console_user":"generated"})
q.offer("status",{"status":"running"})
for i in range(20000):
 q.offer("log","x"*4096+str(i))
 q.offer("snapshot",{"sequence":i})
 assert len(q.items)<=q.MAX_EVENTS and q.bytes<=q.MAX_BYTES
assert q.omitted>0
rows=[]
while q.items or q.omitted:
 rows.append(q.get(.01))
assert rows[0][0]=="diagnostics_gap" and rows[0][1]["omitted"]>39000
assert ("session_choice",{"console_user":"generated"}) in rows and ("status",{"status":"running"}) in rows
assert ("snapshot",{"sequence":19999}) in rows
assert q.bytes==0 and q.get(.001) is None
q.offer("log","x"*(q.MAX_BYTES+1))
assert q.get(.001)==("diagnostics_gap",{"omitted":1})
m._SUBSCRIBERS.append(q)
for i in range(2000): m._emit("log","z"*8192+str(i))
assert len(m._LOG)==1000 and max(map(len,m._LOG))<=4096 and q.bytes<=q.MAX_BYTES
assert m._PROC is None and m._CTRL_SOCK is None
html=m._DASH
start=html.index(" const logEl=$('log');")
end=html.index(" es.addEventListener('video_url'",start)
(root/"log-projection.js").write_text(html[start:end])
print(json.dumps({"pass":True,"generatedOnly":True,"queueEvents":len(rows),"omitted":rows[0][1]["omitted"],"maxQueueBytes":q.MAX_BYTES,"maxQueueEvents":q.MAX_EVENTS,"criticalRetained":True,"liveBacklog":len(m._LOG),"maxLogLine":max(map(len,m._LOG)),"dashSha":hashlib.sha256(html.encode()).hexdigest(),"noSession":True}))