# SPDX-License-Identifier: AGPL-3.0-or-later
"""Actual bridge dispatch and generation/owner state, inert generated sink."""
import hashlib, pathlib, struct, sys, types, json
root = pathlib.Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from isharescreen.frontend.wt.server import WebTransportBridge, _ViewerSession
mode = sys.argv[2]
import isharescreen.frontend.wt.server as module
assert pathlib.Path(module.__file__).resolve().is_relative_to(root)
class Viewer:
    def __init__(self, ident):
        self.session_id=ident
        self.input_generation=0
        self.closed=False
        self.last_seen_t=0
class Input:
    def __init__(self): self.events=[]
    def pointer_event(self,*args): self.events.append(args)
    def key_event(self,*args): pass
    def scroll_event(self,*args): pass
b=WebTransportBridge(types.SimpleNamespace(dynamic_resolution=False))
a,z=Viewer(1),Viewer(2)
b.viewers=[a,z]
sink=Input()
b._session=types.SimpleNamespace(input=sink,is_connected=True)
b._notify_transition=lambda state: None
def edge(v,n,mask,x,y,generation=0):
    b.handle_input_event(dict(type="mouse",edge=True,epoch=n,buttons=mask,x=x,y=y,generation=generation),viewer=v)
def motion(v,n,mask,x,y,generation=0,legacy=False):
    if mode=="parent" or legacy:
        frame=struct.pack(">BIIii",16,generation,mask,x,y)
    else:
        frame=struct.pack(">BIIIii",16,generation,n,mask,x,y)
    b.handle_input_datagram(v,frame)
edge(a,1,1,10,10)
edge(a,2,0,30,30)
motion(a,1,1,20,20)
if mode=="parent":
    assert sink.events==[(1,10,10),(0,30,30),(1,20,20)],sink.events
    print(json.dumps(dict(mode=mode,actualDispatch=True,reproduced=sink.events,generatedOnly=True)))
    raise SystemExit(0)
assert sink.events==[(1,10,10),(0,30,30)],sink.events
witness={"lateHeldDropped":list(sink.events)}
# New drag motion arrives before its reliable down.
motion(a,3,1,40,40)
assert sink.events==witness["lateHeldDropped"]
edge(a,3,1,35,35)
motion(a,3,1,44,44)
motion(a,2,0,33,33)
assert sink.events[-2:]==[(1,35,35),(1,44,44)]
# A second viewer cannot erase/reassert the first viewer's drag.
motion(z,0,0,200,200)
edge(z,1,1,222,222)
motion(z,1,1,230,230)
assert sink.events[-1]==(1,44,44)
# Reliable fallback shares the fence, with same epoch and mask.
b.handle_input_event(dict(type="mouse",edge=False,epoch=3,buttons=1,x=48,y=48,generation=0),viewer=a)
assert sink.events[-1]==(1,48,48)
edge(a,4,0,50,50)
motion(a,3,1,45,45)
motion(a,4,1,99,99)
motion(a,4,0,99,99,legacy=True)
edge(a,4,1,99,99)
assert sink.events[-1]==(0,50,50)
# New epoch moves normally after release. Interrupted second viewer can release but not reassert.
edge(z,2,0,240,240)
motion(z,2,0,245,245)
assert sink.events[-2:]==[(0,240,240),(0,245,245)]
edge(a,5,1,60,60)
motion(a,5,1,65,65)
b.remove_viewer(a)
assert sink.events[-1]==(0,65,65)
# Late departed viewer refused; new viewer's state survives.
motion(a,5,1,66,66)
assert sink.events[-1]==(0,65,65)
edge(z,3,1,250,250)
b._fence_input_for_restart()
assert sink.events[-1]==(0,250,250) and b._input_generation==1
motion(z,3,1,255,255)
assert sink.events[-1]==(0,250,250)
b.handle_input_event(dict(type="transition_ack",generation=1),viewer=z)
motion(z,0,0,260,260,generation=1)
edge(z,1,1,270,270,generation=1)
edge(z,2,0,280,280,generation=1)
assert sink.events[-3:]==[(0,260,260),(1,270,270),(0,280,280)]
# Old duplicates and malformed masks/epochs rejected.
motion(z,1,1,275,275,generation=1)
edge(z,3,8,300,300,generation=1)
edge(z,4,1,300,300,generation=1)
assert sink.events[-1]==(0,280,280)
print(json.dumps(dict(pass_=True,actualDispatch=True,generatedOnly=True,remote=False,lateHeldDropped=witness["lateHeldDropped"],events=sink.events,checks=["pre-down","normal held","stale hover","other viewer","reliable fallback","exact up","legacy refusal","duplicate refusal","teardown release","generation reset","invalid mask and epoch"])))
