from pathlib import Path
import sys
r=Path(sys.argv[1]);p=r/'isharescreen/gui/connect.py';s=p.read_text(encoding='utf-8-sig')
s=s.replace('<option value="desktop" __DESKTOP_SEL__>desktop (native window)</option></select>','<option value="desktop" __DESKTOP_SEL__>Native · separate window</option>__HOSTED_VIEW_OPTION__</select>\n  __HOSTED_VIEW_HELP__')
s=s.replace('browser (WebTransport + WebCodecs)','Browser · embedded WebTransport')
s=s.replace('        profile = LaunchMatrix.parse(values)\n        local_view_args', '        values = _normalize_viewer_choice(values)\n        profile = LaunchMatrix.parse(values)\n        local_view_args',1)
anchor='def _local_view_option(frontend: str) -> str:'
new='''def _normalize_viewer_choice(values):
    out=dict(values)
    if out.get("frontend")=="hosted":
        out["frontend"]="desktop";out["hosted_surface"]="on"
    return out

def _hosted_offer():
    from . import hosted_capability
    try:return hosted_capability.select({"hosted_surface":"on","frontend":"desktop"},os.environ) is not None
    except (ValueError,OSError):return False

'''
assert s.count(anchor)==1;s=s.replace(anchor,new+anchor)
anchor='    local_view = _local_view_option(frontend)'
new='''    offer=_hosted_offer()
    selected_hosted=offer and frontend=="desktop" and values.get("hosted_surface")=="on"
    if offer:
        hosted_option='<option value="hosted"'+(' selected' if selected_hosted else '')+'>Native · in-app viewer (preview)</option>'
        hosted_help='<p class="secondary">In-app native video and keyboard/mouse use this workspace’s Viewer tab. The separate window remains available.</p>'
    else:
        hosted_option=""
        hosted_help=('<p class="secondary" role="status">Saved in-app viewer unavailable in this host; select a supported viewer for this connection.</p>' if values.get("hosted_surface")=="on" else "")
    local_view = _local_view_option("hosted" if selected_hosted else frontend)'''
assert s.count(anchor)==1;s=s.replace(anchor,new)
s=s.replace('if native_scope and frontend == "desktop" and values.get("local_view_workspace") == "on":','if native_scope and frontend == "desktop" and not selected_hosted and values.get("local_view_workspace") == "on":')
s=s.replace('.replace("__DESKTOP_SEL__", "selected" if frontend == "desktop" else "")','.replace("__DESKTOP_SEL__", "selected" if frontend == "desktop" and not selected_hosted else "")\n            .replace("__HOSTED_VIEW_OPTION__",hosted_option)\n            .replace("__HOSTED_VIEW_HELP__",hosted_help)')
s=s.replace('        _persist_workspace(values)','        values=_normalize_viewer_choice(values)\n        _persist_workspace(values)')
# Literal newline is inside repr-form assignment, escape it.
s=s.replace('</select>\n  __HOSTED_VIEW_HELP__','</select>\\n  __HOSTED_VIEW_HELP__')
p.write_text(s,encoding='utf-8')
p=r/'isharescreen/gui/workspace_settings.py';s=p.read_text(encoding='utf-8-sig')
s=s.replace("'local_view_workspace','matrix_qsv'","'local_view_workspace','hosted_surface','matrix_qsv'")
s=s.replace("if frontend!='desktop' and out['local_view_workspace']:","if frontend!='desktop' and (out['local_view_workspace'] or out['hosted_surface']):").replace("raise SettingsError('local views require native desktop')","raise SettingsError('local and hosted views require native desktop')\n    if out['local_view_workspace'] and out['hosted_surface']:raise SettingsError('hosted and extra local views are mutually exclusive')")
s=s.replace("if vals!=d['settings']:raise SettingsError('workspace settings noncanonical or secret fields')","legacy=dict(vals);legacy.pop('hosted_surface',None)\n        if vals!=d['settings'] and not ('hosted_surface' not in d['settings'] and legacy==d['settings']):raise SettingsError('workspace settings noncanonical or secret fields')")
p.write_text(s,encoding='utf-8')
