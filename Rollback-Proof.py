# SPDX-License-Identifier: AGPL-3.0-or-later
"""Use exact source readers/forms and actual compiled synthetic bytes. No network or actual profile."""
import pathlib,sys,os,hashlib,json,re,subprocess,shutil
root=pathlib.Path(__file__).resolve().parent
v31=root.parent/'Scree-iSS-031-Full-Cold-0029'/'src'
v32=root.parent/'Scree-iSS-Hosted-032-Compile-Cold-0018'/'src'
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def check(v,label):
    if not v:raise AssertionError(label)
if len(sys.argv)>1 and sys.argv[1]=='child':
    version,stage,mode,folder=sys.argv[2:];folder=pathlib.Path(folder)
    assert folder.resolve().is_relative_to(root/'generated-transition-r2')
    sys.path.insert(0,str(v31 if version=='31' else v32))
    os.environ['ISS_WORKSPACE_SETTINGS_DIR']=str(folder)
    from isharescreen.gui import workspace_settings as w,connect as c
    c.load_last=None
    # Test form state only, deliberately simulate available hosted UI claim.
    # No actual hosted capability, launch or network.
    if version=='32':c._hosted_offer=lambda:True
    f=folder/'connection.json';before=digest(f)
    form=c._form_page().decode()
    if stage=='legacy-reopen':
        check('value="generated-b.invalid"' in form,'legacy host prefill')
        check('value="fictional B"' in form,'legacy user prefill')
    elif stage=='new-save':
        pin,vals=w.Store(folder).read()
        check('value="generated-b.invalid"' in form and 'value="fictional B"' in form,'upgrade host/user prefill')
        check('name="workspace_pin" value="'+pin+'"' in form,'upgrade pin')
        vals=dict(vals,frontend='browser' if mode=='browser' else 'desktop',hosted_surface='on' if mode=='hosted' else '',local_view_workspace='',password='SYNTHETIC-DO-NOT-PERSIST',workspace_pin=pin)
        c._persist_workspace(vals)
        check(digest(f)!=before,'new save changed bytes')
        check(w.Store(folder).read()[1]['hosted_surface']==('on' if mode=='hosted' else ''),'new saved viewer')
        check(b'SYNTHETIC' not in f.read_bytes() and b'password' not in f.read_bytes(),'secret excluded')
    elif stage=='rollback':
        check('Saved workspace settings unavailable. Existing settings will not be overwritten.' in form,'rollback unavailable')
        check('value="generated-b.invalid"' not in form and 'value="fictional B"' not in form,'prefill lost')
        check('name="workspace_pin"' not in form,'no save pin')
        try:w.Store(folder).read();raise AssertionError('legacy accepted new schema')
        except w.SettingsError:pass
        c._persist_workspace({'host':'changed.invalid','user':'generated','password':'SYNTHETIC','frontend':'browser'})
        check(digest(f)==before,'refused save leaves exact bytes intact')
    elif stage=='new-reopen':
        pin,vals=w.Store(folder).read()
        check('value="generated-b.invalid"' in form and 'value="fictional B"' in form,'new reader recovered prefill')
        check(vals['frontend']==('browser' if mode=='browser' else 'desktop') and vals['hosted_surface']==('on' if mode=='hosted' else ''),'new viewer mode recovered')
        check(digest(f)==before,'reopen unchanged')
    else:raise AssertionError(stage)
    check(c._PROC is None and c._CTRL_SOCK is None,'no session or control channel')
    print(json.dumps({'version':version,'stage':stage,'mode':mode,'before':before,'after':digest(f),'pass':True}))
else:
    d=root/'generated-transition-r2';d.mkdir()
    for name in ('home','local','roam','temp'): (d/name).mkdir()
    env=os.environ.copy()
    env.update(USERPROFILE=str(d/'home'),HOME=str(d/'home'),LOCALAPPDATA=str(d/'local'),APPDATA=str(d/'roam'),TEMP=str(d/'temp'),TMP=str(d/'temp'),PYTHONDONTWRITEBYTECODE='1')
    for k in tuple(env):
        if k.startswith('ISS_'):env.pop(k)
    a=json.loads((root/'v31'/'receipt.json').read_text(encoding='utf-8-sig'));b=json.loads((root/'v32'/'receipt.json').read_text(encoding='utf-8-sig'))
    assert a['browserSavedSha'].lower()==digest(pathlib.Path(a['browserFile'])) and b['browserSavedSha'].lower()==digest(pathlib.Path(b['browserFile']))
    records=[]
    def step(version,stage,mode,folder):
        p=subprocess.run([sys.executable,'-I','-S','-B',str(pathlib.Path(__file__).resolve()),'child',version,stage,mode,str(folder)],capture_output=True,text=True,env=env,cwd=d,timeout=30)
        if p.returncode:raise RuntimeError(p.stderr+p.stdout)
        row=json.loads(p.stdout);records.append(row);print('PASS',version,stage,mode)
    for mode in ('browser','separate','hosted'):
        folder=d/mode;folder.mkdir()
        shutil.copyfile(a['browserFile'],folder/'connection.json')
        step('31','legacy-reopen',mode,folder);step('32','new-save',mode,folder)
        if mode=='browser':check(digest(folder/'connection.json')==b['browserSavedSha'].lower(),'compiled .32 browser bytes exactly match source save')
        step('31','rollback',mode,folder);step('32','new-reopen',mode,folder)
    (root/'source-results.json').write_text(json.dumps({'pass':True,'stages':records,'compiled_browser_match':True,'network':False,'actual_hosted_claim':False},indent=2))
    print('PASS all 12 source form/persistence stages; exact compiled browser bytes; no remote connection')


