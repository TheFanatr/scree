"""Generated-only compiled workspace persistence witness. No remote launch."""
import os, pathlib, tempfile, threading, http.client, urllib.parse, http.server

def main():
    from isharescreen.gui import workspace_settings as w, connect as c
    base=pathlib.Path(tempfile.mkdtemp(prefix='generated-workspace-settings-', dir=pathlib.Path.cwd()))
    a=base/'a'; b=base/'b'; a.mkdir(); b.mkdir()
    vals={'host':'generated-a.invalid','user':'fictional A','password':'SYNTHETIC-DO-NOT-PERSIST','frontend':'desktop','codec':'hevc','tiles':'2','advertise':'2560x1440','scale':'1.5','decoder':'auto','matrix_qsv':'on','matrix_qsv_ack':'on','matrix_qsv_queue_ms':'200','audio':'on','curtain':'','local_view_workspace':'on','matrix_record':'on','matrix_capture':'on','unknown':'not stored'}
    previous=os.environ.get('ISS_WORKSPACE_SETTINGS_DIR'); old_launch=c._launch; old_port=c._GUI_PORT
    launch_event=threading.Event(); launched=[]
    def generated_launch(values):
        assert values.get('host','').endswith('.invalid'); launched.append(values.get('host')); launch_event.set()
    c._launch=generated_launch
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),c._Handler); c._GUI_PORT=server.server_address[1]
    thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start(); threading.Thread(target=c._warm_decoder_probe,daemon=True).start()
    def request(method,path,values=None,origin=None):
        addr='127.0.0.1:'+str(c._GUI_PORT); headers={'Origin':origin or ('http://'+addr)}; body=None
        if values is not None: body=urllib.parse.urlencode(values);headers['Content-Type']='application/x-www-form-urlencoded'
        conn=http.client.HTTPConnection('127.0.0.1',c._GUI_PORT,timeout=20)
        try: conn.request(method,path,body,headers); response=conn.getresponse();return response.status,response.read().decode('utf-8')
        finally:conn.close()
    try:
        os.environ['ISS_WORKSPACE_SETTINGS_DIR']=str(a)
        assert 'name="workspace_pin" value="missing"' in request('GET','/new')[1]
        assert request('POST','/connect',dict(vals,workspace_pin='missing'),origin='http://unrelated.invalid')[0]==403
        assert w.Store(a).read()==('missing',{}) and not launched
        assert request('POST','/connect',dict(vals,workspace_pin='missing'))[0]==200 and launch_event.wait(3)
        pin,saved=w.Store(a).read(); raw=(a/'connection.json').read_bytes(); assert saved['host']==vals['host'] and saved['user']==vals['user'] and saved['frontend']=='desktop' and saved['curtain']==''
        for forbidden in (b'password',b'SYNTHETIC',b'matrix_record',b'matrix_capture',b'unknown'):assert forbidden not in raw
        form=request('GET','/new')[1];assert 'value="generated-a.invalid"' in form and 'value="fictional A"' in form and 'name="workspace_pin" value="'+pin+'"' in form
        assert 'name="audio" id="audio" checked' in form and 'name="curtain" id="curtain" checked' not in form and 'id="local-view-workspace" checked' in form
        assert 'value="2560x1440" selected' in form and 'value="1.5" selected' in form and 'SYNTHETIC' not in form
        os.environ['ISS_WORKSPACE_SETTINGS_DIR']=str(b);assert 'generated-a.invalid' not in request('GET','/new')[1]
        other=dict(vals,host='generated-b.invalid',user='fictional B',frontend='browser',local_view_workspace='',audio='',curtain='on',codec='avc',matrix_qsv='',matrix_qsv_ack='')
        launch_event.clear();assert request('POST','/connect',dict(other,workspace_pin='missing'))[0]==200 and launch_event.wait(3);assert w.Store(b).read()[1]['host']=='generated-b.invalid' and w.Store(a).read()[1]['host']=='generated-a.invalid'
        os.environ['ISS_WORKSPACE_SETTINGS_DIR']=str(a);assert request('POST','/connect',dict(vals,host='edited.invalid',workspace_pin='missing'))[0]==200 and (a/'connection.json').read_bytes()==raw
        assert request('POST','/connect',dict(vals,host='edited.invalid',workspace_pin=pin))[0]==200 and w.Store(a).read()[1]['host']=='edited.invalid'
        (a/'connection.json').write_text('{"bad":true}'); corrupt=(a/'connection.json').read_bytes();assert 'Existing settings will not be overwritten' in request('GET','/new')[1]
        assert request('POST','/connect',dict(vals,workspace_pin='missing'))[0]==200 and (a/'connection.json').read_bytes()==corrupt
        # Extra compiled integration case: real loopback form POST for hosted
        # preference only, using a generated capability offer and a launch recorder.
        # Does not create/claim a hosted surface or remote transport.
        import json
        compat=base/'compatible';compat.mkdir()
        os.environ['ISS_WORKSPACE_SETTINGS_DIR']=str(compat)
        old_offer=c._hosted_offer
        c._hosted_offer=lambda:True
        try:
            hosted=dict(vals,host='generated-compat.invalid',frontend='hosted',local_view_workspace='',workspace_pin='missing')
            launch_event.clear()
            assert request('POST','/connect',hosted)[0]==200 and launch_event.wait(3)
            cp,stored=w.Store(compat).read()
            base_raw=(compat/'connection.json').read_bytes()
            side_raw=(compat/'hosted-surface.json').read_bytes()
            assert stored['hosted_surface']=='on' and stored['frontend']=='desktop'
            assert b'hosted_surface' not in base_raw and b'password' not in base_raw and b'SYNTHETIC' not in side_raw
            assert 'value="hosted" selected' in request('GET','/new')[1]
            # Same-byte atomic base replacement models an old writer: old preference
            # must go inert even with equal content, and stale CAS must reject.
            replacement=compat/'generated-base.tmp';replacement.write_bytes(base_raw)
            os.replace(replacement,compat/'connection.json')
            cp2,recovered=w.Store(compat).read()
            assert cp2!=cp and recovered['hosted_surface']=='' and (compat/'connection.json').read_bytes()==base_raw
            request('POST','/connect',dict(hosted,workspace_pin=cp))
            assert (compat/'connection.json').read_bytes()==base_raw and w.Store(compat).read()[1]['hosted_surface']==''
            # Fresh save makes the newly bound companion active again.
            assert request('POST','/connect',dict(hosted,workspace_pin=cp2))[0]==200
            assert w.Store(compat).read()[1]['hosted_surface']=='on'
            print('PASS compiled compatibility hosted preference, legacy base schema, same-byte generation replacement, stale CAS, explicit resave')
        finally:
            c._hosted_offer=old_offer
        assert c._PROC is None and c._CTRL_SOCK is None
        print('PASS actual loopback connect form and POST persistence across two generated workspaces; exact preferences restored, stale/corrupt/cross-origin refused, no credentials/recording settings saved, remote launch replaced by generated recorder')
        return 0
    finally:
        server.shutdown();server.server_close();thread.join(timeout=20);c._launch=old_launch;c._GUI_PORT=old_port
        if previous is None:os.environ.pop('ISS_WORKSPACE_SETTINGS_DIR',None)
        else:os.environ['ISS_WORKSPACE_SETTINGS_DIR']=previous
