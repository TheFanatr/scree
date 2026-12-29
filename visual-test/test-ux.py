import pathlib,sys,os,json,hashlib
r=pathlib.Path(__file__).parent;sys.path.insert(0,str(r/"src"))
root=r/"generated-ux-0011";root.mkdir()
from isharescreen.gui import connect as c,workspace_settings as w
scope=root/"metadata";scope.mkdir();surface=scope/"host-surface";surface.mkdir();store=root/"workspace";store.mkdir()
token="a"*32
claim=surface/"claim.json";state=surface/"state.json"
claim.write_text(json.dumps({"Schema":1,"HostPid":10001,"Window":20001,"Token":token}))
def st(revoked=False):
    state.write_text(json.dumps({"Schema":1,"Token":token,"Window":20001,"Sequence":1,"Width":640,"Height":360,"Active":False,"Revoked":revoked}))
st()
os.environ.update(ISS_NATIVE_WORKSPACE="1",ISS_PRESENTATION_TRACE_DIR=str(scope.resolve()),ISS_HOST_SURFACE_CLAIM=str(claim.resolve()),ISS_HOST_SURFACE_STATE=str(state.resolve()),ISS_WORKSPACE_SETTINGS_DIR=str(store.resolve()))
c._decoder_options_html=lambda:'<option value="auto">Auto</option>'
base=dict(host="generated.invalid",user="fictional",password="SYNTHETIC",frontend="desktop",codec="avc",tiles="1",advertise="1280x720",scale="1.0",decoder="auto",audio="on",curtain="")
# Read exact prior schema-1 workspace without hosted field (no rewrite).
legacy=w.normalize(base);legacy.pop("hosted_surface")
raw=(json.dumps({"schema":1,"settings":legacy},sort_keys=True,separators=(",",":"))+"\n").encode()
(store/"connection.json").write_bytes(raw)
pin,old=w.Store(store.resolve()).read();assert old["hosted_surface"]=="" and (store/"connection.json").read_bytes()==raw
page=c._form_page().decode();assert 'value="hosted"' in page and 'value="desktop" selected' in page and token not in page
new=c._normalize_viewer_choice(dict(base,frontend="hosted"));assert new["frontend"]=="desktop" and new["hosted_surface"]=="on"
pin=w.Store(store.resolve()).save(pin,new);assert w.Store(store.resolve()).read()[1]["hosted_surface"]=="on"
page=c._form_page().decode();assert 'value="hosted" selected' in page and 'id="local-view-workspace" disabled' in page and 'value="desktop" selected' not in page and token not in page and "SYNTHETIC" not in page
(root/"hosted-form.html").write_text(page,encoding="utf-8")
# Host loss: no hosted choice and explicit explanation; saved state unchanged.
st(True);page=c._form_page().decode();assert 'value="hosted"' not in page and 'Saved in-app viewer unavailable' in page and 'value="desktop" selected' in page
(root/"unavailable-form.html").write_text(page,encoding="utf-8")
before=(store/"connection.json").read_bytes()
c._persist_workspace(dict(new,workspace_pin=pin));assert (store/"connection.json").read_bytes()==before
for bad in [dict(new,frontend="browser"),dict(new,local_view_workspace="on")]:
    try:w.normalize(bad)
    except ValueError:pass
    else:raise AssertionError("incompatible mode persisted")
st();assert c._form_page().decode().count('value="hosted" selected')==1
print("PASS actual form scoped hosted choice, legacy saved schema unchanged, canonical selection saved, revoked capability explicit refusal and no secrets")
