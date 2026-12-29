"""Actual connect launch boundary with generated child recorder, no network."""
import io,json,os,pathlib,tempfile,threading,time
root=pathlib.Path(tempfile.mkdtemp(prefix="generated-hosted-connect-",dir=pathlib.Path.cwd()))
os.environ["LOCALAPPDATA"]=str(root/"runtime")
from isharescreen.gui import connect as c,hosted_capability as h
from isharescreen.tui import storage
from isharescreen import launcher
scope=root/"metadata";scope.mkdir();surface=scope/"host-surface";surface.mkdir()
claim=surface/"claim.json";state=surface/"state.json";token="a"*32
claim.write_text(json.dumps({"Schema":1,"HostPid":10001,"Window":20001,"Token":token}),encoding="utf-8")
def write_state(**changes):
    s=dict(Schema=1,Token=token,Window=20001,Sequence=1,Width=640,Height=360,Active=False,Revoked=False);s.update(changes);state.write_text(json.dumps(s),encoding="utf-8")
write_state()
os.environ.update(ISS_NATIVE_WORKSPACE="1",ISS_PRESENTATION_TRACE_DIR=str(scope),ISS_HOST_SURFACE_CLAIM=str(claim),ISS_HOST_SURFACE_STATE=str(state),ISS_HOSTED_VIEWER_NONCE="stale-should-not-flow",ISS_HOSTED_VIEWER_GENERATION="666")
base=dict(host="generated.invalid",user="fictional",password="SYNTHETIC-ONLY",frontend="desktop",codec="avc",tiles="1",advertise="1280x720",scale="1.0",decoder="auto",audio="",curtain="")
notices=[];launches=[];kills=[];logs=[]
c._native_view_notice=lambda event,generation,url="-":notices.append((event,generation,url))
c._emit=lambda kind,value:logs.append((kind,value))
c._kill_current=lambda: (kills.append(True),setattr(c,"_PROC",None))
c._control_reader=lambda *a:None
storage._state_dir=lambda:root/"state"
launcher.session_command=lambda:["generated-viewer-never-executed.exe"]
class FakeProcess:
    def __init__(self,cmd,env):
        self.pid=12345;self.stdin=io.StringIO();self.returncode=None
        self.env=dict(env);self.cmd=list(cmd);launches.append(self)
        if self.env.get("ISS_HOSTED_VIEWER_NONCE"):
            nonce=self.env["ISS_HOSTED_VIEWER_NONCE"];g=self.env["ISS_HOSTED_VIEWER_GENERATION"]
            self.line=f"iShareScreen hosted-surface 1 {g} {nonce} {token} ready"
            self.stdout=iter([f"iShareScreen hosted-surface 1 {g} wrong {token} ready",self.line,self.line])
        else:self.stdout=iter([])
    def wait(self,timeout=None):self.returncode=0;return 0
    def poll(self):return self.returncode
c.subprocess.Popen=lambda cmd,**kwargs:FakeProcess(cmd,kwargs["env"])
def wait_clear(g):
    for _ in range(150):
        if ("clear",g,"-") in notices:return
        time.sleep(.01)
    raise RuntimeError("generated child did not clear")
assert h.select(base,os.environ) is None
for values in [dict(base,hosted_surface="on",frontend="browser"),dict(base,hosted_surface="on",local_view_workspace="on")]:
    c._launch_owned(values);assert not kills and not launches
write_state(Revoked=True);c._launch_owned(dict(base,hosted_surface="on"));assert not kills and not launches
write_state();os.environ["ISS_HOST_SURFACE_STATE"]=str(root/"not-owned.json");c._launch_owned(dict(base,hosted_surface="on"));assert not kills and not launches
os.environ["ISS_HOST_SURFACE_STATE"]=str(state)
print("PASS malformed/revoked/browser+hosted/local-view+hosted refused before old connection replacement")
c._launch_owned(dict(base,hosted_surface="on"));assert launches, logs;g=c._LAUNCH_N;wait_clear(g)
child=launches[-1];assert child.env["ISS_HOST_SURFACE_CLAIM"]==str(claim) and child.env["ISS_HOST_SURFACE_STATE"]==str(state) and child.env["ISS_HOSTED_VIEWER_NONCE"]!="stale-should-not-flow" and child.env["ISS_HOSTED_VIEWER_GENERATION"]==str(g)
assert notices.count(("hosted-ready",g,token))==1 and ("hosted-pending",g,token) in notices and ("external",g,"-") not in notices
assert c._owned_hosted_surface(object(),child.line,child.env["ISS_HOSTED_VIEWER_NONCE"],token,g) is False
print("PASS actual hosted desktop launch command recorded only, fresh nonce/claim scoped, wrong nonce and duplicate/stale ready refused, exact clear")
c._launch_owned(base);g2=c._LAUNCH_N;wait_clear(g2);assert all(k not in launches[-1].env for k in h.KEYS) and ("external",g2,"-") in notices
c._launch_owned(dict(base,frontend="browser"));g3=c._LAUNCH_N;wait_clear(g3);assert all(k not in launches[-1].env for k in h.KEYS) and "ISS_NATIVE_VIEWER_NONCE" in launches[-1].env
print("PASS actual external desktop and browser launch recorder strips all hosted capability; browser nonce preserved")
for f in root.rglob("configuration.json"):
    assert "SYNTHETIC-ONLY" not in f.read_text() and token not in f.read_text()
print("PASS generated configuration contains no password or host-surface token, zero actual launches/network")
