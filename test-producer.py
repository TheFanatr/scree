import pathlib,sys,os,io,contextlib
sys.path.insert(0,str(pathlib.Path(__file__).parent/"src"))
from isharescreen.gui import connect as c
os.environ["ISS_NATIVE_WORKSPACE"]="1"
token="a"*32;nonce="b"*32;gen=9;pid=98765
class Child:pass
p=Child();c._PROC=p;c._LAUNCH_N=gen
notice=f"iShareScreen hosted-input 1 {gen} {nonce} {token} {pid}"
ready=f"iShareScreen hosted-surface 1 {gen} {nonce} {token} ready"
with contextlib.redirect_stdout(io.StringIO()) as capture:
    assert not c._owned_hosted_input(p,notice,nonce,token,gen)
    assert c._owned_hosted_surface(p,ready,nonce,token,gen)
    for bad in [notice.replace(nonce,"c"*32),notice.replace(token,"d"*32),notice+" x",notice.replace(str(pid),"0"),notice.replace(str(pid),"4294967296"),notice.replace(str(pid),"0987")]:
        assert not c._owned_hosted_input(p,bad,nonce,token,gen)
    assert not c._owned_hosted_input(Child(),notice,nonce,token,gen)
    assert c._owned_hosted_input(p,notice,nonce,token,gen)
    assert not c._owned_hosted_input(p,notice,nonce,token,gen)
    c._LAUNCH_N=gen+1;assert not c._owned_hosted_input(p,notice,nonce,token,gen)
out=capture.getvalue().splitlines();assert out==[f"iShareScreen native-viewer 1 {gen} hosted-ready {token}",f"iShareScreen native-input 1 {gen} {token} {pid}"],out
print("PASS actual backend nonce/token/exact launch generation and child, ready-before-input, PID bound and replay/stale refusal")
