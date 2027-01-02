import sys,pathlib,os,hashlib,json
root=pathlib.Path(__file__).resolve().parent
folder=next((root/'compiled-acceptance'/'settings').glob('generated-workspace-settings-*'))/'compatible'
assert folder.resolve().is_relative_to(root)
version=sys.argv[1]
src={'31':root.parent/'Scree-iSS-031-Full-Cold-0029'/'src','32':root.parent/'Scree-iSS-Hosted-032-Compile-Cold-0018'/'src','combined':root/'public-cold'/'src'}[version]
sys.path.insert(0,str(src))
for k in tuple(os.environ):
    if k.startswith('ISS_'):os.environ.pop(k)
for k in ('LOCALAPPDATA','APPDATA','HOME','USERPROFILE','TEMP','TMP'):os.environ[k]=str(folder)
os.environ['ISS_WORKSPACE_SETTINGS_DIR']=str(folder)
from isharescreen.gui import connect as c,workspace_settings as w
c.load_last=None
c._decoder_options_html=lambda:'<option value="auto" selected>Auto (generated only)</option>'
if version=='combined':c._hosted_offer=lambda:True
before={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir() if p.is_file()}
pin,fields=w.Store(folder).read()
form=c._form_page().decode()
assert fields['host']=='generated-compat.invalid' and fields['user']=='fictional A'
assert 'value="generated-compat.invalid"' in form and 'Saved workspace settings unavailable' not in form
if version=='combined': assert fields['hosted_surface']=='on' and 'value="hosted" selected' in form
else: assert not fields.get('hosted_surface')
assert c._PROC is None and c._CTRL_SOCK is None
after={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir() if p.is_file()}
assert before==after
print(json.dumps({'sourceVersion':version,'read':True,'form':True,'noMutation':True,'hosted':fields.get('hosted_surface',''),'noRemote':True}))
