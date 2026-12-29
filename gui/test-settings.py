import os,sys,pathlib,tempfile,json,hashlib,importlib,ast
root=pathlib.Path(__file__).resolve().parent
import isharescreen.gui as gui
gui.__path__.insert(0,str(root/'src/isharescreen/gui'))
from isharescreen.gui import workspace_settings as w,connect as c
assert pathlib.Path(w.__file__).is_relative_to(root) and pathlib.Path(c.__file__).is_relative_to(root)
# Only fresh generated directories, no actual saved profile or credential.
a=root/'generated-A';b=root/'generated-B';a.mkdir();b.mkdir()
assert w.Store(a).read()==('missing',{})
vals={'host':'generated-A.invalid','user':'fictional A','password':'SYNTHETIC-DO-NOT-PERSIST','frontend':'desktop','codec':'hevc','tiles':'2','advertise':'2560x1440','scale':'1.5','decoder':'auto','matrix_qsv':'on','matrix_qsv_ack':'on','matrix_qsv_queue_ms':'200','audio':'on','curtain':'','local_view_workspace':'on','matrix_record':'on','matrix_capture':'on','unknown':'not stored'}
os.environ['ISS_WORKSPACE_SETTINGS_DIR']=str(a)
form=c._form_page().decode();assert 'name="workspace_pin" value="missing"' in form
c._persist_workspace(dict(vals,workspace_pin='missing'));pin,save=w.Store(a).read();raw=(a/'connection.json').read_text();assert save['host']==vals['host'] and save['user']==vals['user'] and save['frontend']=='desktop' and save['audio']=='on' and save['curtain']==''
for secret in ['password','SYNTHETIC','matrix_record','matrix_capture','unknown']:assert secret not in raw
form=c._form_page().decode();assert 'value="generated-A.invalid"' in form and 'value="fictional A"' in form and 'name="workspace_pin" value="'+pin+'"' in form
assert 'name="audio" id="audio" checked' in form and 'name="curtain" id="curtain" checked' not in form
assert 'id="local-view-workspace" checked' in form and 'value="2560x1440" selected' in form and 'value="1.5" selected' in form
assert 'name="matrix_record" checked' not in form and 'SYNTHETIC' not in form
os.environ['ISS_WORKSPACE_SETTINGS_DIR']=str(b);assert 'generated-A.invalid' not in c._form_page().decode()
other=dict(vals,host='generated-B.invalid',user='fictional B',frontend='browser',local_view_workspace='',audio='',curtain='on',codec='avc',matrix_qsv='',matrix_qsv_ack='')
c._persist_workspace(dict(other,workspace_pin='missing'));assert w.Store(b).read()[1]['host']=='generated-B.invalid';assert w.Store(a).read()[1]['host']=='generated-A.invalid'
os.environ['ISS_WORKSPACE_SETTINGS_DIR']=str(a);before=(a/'connection.json').read_bytes();c._persist_workspace(dict(vals,host='edited.invalid',workspace_pin='missing'));assert (a/'connection.json').read_bytes()==before
c._persist_workspace(dict(vals,host='edited.invalid',workspace_pin=pin));assert w.Store(a).read()[1]['host']=='edited.invalid'
(a/'connection.json').write_text('{"bad":true}');raw=(a/'connection.json').read_bytes();assert 'Existing settings will not be overwritten' in c._form_page().decode();c._persist_workspace(dict(vals,workspace_pin='missing'));assert (a/'connection.json').read_bytes()==raw
assert c._PROC is None and c._CTRL_SOCK is None
print('PASS two actual generated workspace stores, form prefill and isolated preferences, no passwords or recording fields in config, stale save and corrupt settings refused, no remote connection')
