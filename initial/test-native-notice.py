# SPDX-License-Identifier: AGPL-3.0-or-later
import importlib.util,sys,pathlib,os,contextlib,io,json
import isharescreen.gui
p=pathlib.Path(__file__).resolve().parent/"backend"/"connect.py"
name="isharescreen.gui.connect"
spec=importlib.util.spec_from_file_location(name,p);c=importlib.util.module_from_spec(spec)
sys.modules[name]=c;spec.loader.exec_module(c)
assert pathlib.Path(c.__file__)==p
owner=object();stale=object();c._PROC=owner;c._LAUNCH_N=4;c._VIDEO_URL=None
os.environ["ISS_NATIVE_WORKSPACE"]="1"
nonce="0123456789abcdef0123456789abcdef"
def line(n,u):return f"iShareScreen owned-bridge {n} {u}"
out=io.StringIO()
with contextlib.redirect_stdout(out):
    c._native_view_notice("pending",4)
    assert not c._owned_video_url(stale,line(nonce,"http://127.0.0.1:65401/"),nonce)
    assert not c._owned_video_url(owner,line("1"*32,"http://127.0.0.1:65401/"),nonce)
    assert not c._owned_video_url(owner,"open this URL in Chrome/Edge/Firefox: http://127.0.0.1:65401/",nonce)
    assert not c._owned_video_url(owner,line(nonce,"http://127.0.0.1:65401/?x=1"),nonce)
    assert c._owned_video_url(owner,line(nonce,"http://127.0.0.1:65401/"),nonce)
    assert not c._owned_video_url(owner,line(nonce,"http://127.0.0.1:65402/"),nonce)
    c._native_view_notice("clear",4)
assert out.getvalue().splitlines()==["iShareScreen native-viewer 1 4 pending -","iShareScreen native-viewer 1 4 ready http://127.0.0.1:65401/","iShareScreen native-viewer 1 4 clear -"]
assert nonce not in out.getvalue()
print(json.dumps({"exactDashboardChild":True,"generation":True,"nonceBound":True,"legacyAndReplayRefused":True,"noTokenInNativeNotice":True}))

