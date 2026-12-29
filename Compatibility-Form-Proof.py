# SPDX-License-Identifier: AGPL-3.0-or-later
"""Exercise the unchanged actual versioned form entry using the held compatible Store."""
import pathlib,sys,os,importlib.util,json,subprocess,uuid
root=pathlib.Path(__file__).resolve().parent
if len(sys.argv)>1:
    version,stage,folder=sys.argv[1:];folder=pathlib.Path(folder)
    assert folder.resolve().is_relative_to(root)
    src=root.parent/('Scree-iSS-031-Full-Cold-0029' if version=='31' else 'Scree-iSS-Hosted-032-Compile-Cold-0018')/'src'
    sys.path.insert(0,str(src))
    os.environ['ISS_WORKSPACE_SETTINGS_DIR']=str(folder)
    import isharescreen.gui as gui
    if version=='candidate':
        spec=importlib.util.spec_from_file_location('isharescreen.gui.workspace_settings',root/'workspace_settings.py')
        module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
        gui.workspace_settings=module
    from isharescreen.gui import connect as c,workspace_settings as w
    c.load_last=None
    c._decoder_options_html=lambda:'<option value="auto" selected>Auto (generated only)</option>'
    if version=='candidate':c._hosted_offer=lambda:True  # form-only mock, no capability/remote work
    form=c._form_page().decode()
    if stage=='save':
        pin,old=w.Store(folder).read()
        assert pin=='missing' and 'name="workspace_pin" value="missing"' in form
        vals={'host':'generated-form.invalid','user':'synthetic-form','password':'SYNTHETIC-SECRET','frontend':'desktop','hosted_surface':'on','codec':'hevc','tiles':'2','advertise':'1920x1080','scale':'1.5'}
        c._persist_workspace(dict(vals,workspace_pin=pin))
        assert w.Store(folder).read()[1]['hosted_surface']=='on'
        assert b'password' not in (folder/'connection.json').read_bytes()
    elif stage=='rollback':
        assert 'value="generated-form.invalid"' in form and 'value="synthetic-form"' in form
        assert 'Saved workspace settings unavailable' not in form
        assert w.Store(folder).read()[1]['host']=='generated-form.invalid'
    elif stage=='reopen':
        assert 'value="generated-form.invalid"' in form and 'value="synthetic-form"' in form
        assert 'value="hosted" selected' in form and w.Store(folder).read()[1]['hosted_surface']=='on'
    else:raise AssertionError(stage)
    assert c._PROC is None and c._CTRL_SOCK is None
    print('PASS',version,stage)
else:
    p=root/('generated-form-'+uuid.uuid4().hex);p.mkdir()
    env={k:v for k,v in os.environ.items() if not k.startswith('ISS_')}
    for k in ('LOCALAPPDATA','APPDATA','HOME','USERPROFILE','TEMP','TMP'):
        env[k]=str(p)
    rows=[]
    for version,stage in [('candidate','save'),('31','rollback'),('candidate','reopen')]:
        r=subprocess.run([sys.executable,'-I','-S','-B',str(pathlib.Path(__file__).resolve()),version,stage,str(p)],env=env,cwd=p,timeout=30,text=True,capture_output=True)
        if r.returncode:raise RuntimeError(r.stdout+r.stderr)
        print(r.stdout.strip());rows.append({'version':version,'stage':stage,'pass':True})
    (root/'form-result.json').write_text(json.dumps({'pass':True,'stages':rows,'actual_hosted_claim':False,'remote':False},indent=2))
