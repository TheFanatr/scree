import ast, importlib.util, pathlib, sys
root=pathlib.Path(__file__).resolve().parent/'src'/'isharescreen'
path=root/'frontend'/'desktop'/'retained_repaint.py'
spec=importlib.util.spec_from_file_location('retained_repaint',path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
for source in [root/'frontend'/'desktop'/'app.py', root/'proxy'/'presentation_trace.py']:
    ast.parse(source.read_text(encoding='utf8'))
r=m.RetainedRepaint();assert not r.due(has_frame=True,drawable=True,now=0)
r.request();r.request();assert not r.due(has_frame=False,drawable=True,now=0);assert not r.due(has_frame=True,drawable=False,now=0)
assert r.due(has_frame=True,drawable=True,now=0);revision=r.attempt(0);assert revision==2
assert not r.due(has_frame=True,drawable=True,now=.01);assert r.due(has_frame=True,drawable=True,now=.1)
r.request();r.acknowledge_submission(revision);assert r.requested==3 and r.submitted==2
r.acknowledge_submission(3);assert not r.due(has_frame=True,drawable=True,now=.2)
r.acknowledge_submission(99);assert r.submitted==3
# Real GLFW callback registration, hidden generated window only. Invoke the
# currently installed callback with generated arguments; no OS focus changes.
import glfw
assert glfw.init();glfw.window_hint(glfw.VISIBLE,glfw.FALSE);glfw.window_hint(glfw.CLIENT_API,glfw.NO_API)
w=glfw.create_window(320,240,'Generated retained repaint witness',None,None)
assert w
try:
    calls=[];r=m.RetainedRepaint()
    glfw.set_window_refresh_callback(w,lambda _:calls.append('prior-refresh'))
    glfw.set_window_focus_callback(w,lambda _,f:calls.append(('prior-focus',bool(f))))
    glfw.set_window_iconify_callback(w,lambda _,f:calls.append(('prior-icon',bool(f))))
    m.bind_refresh_and_focus(glfw,w,r,lambda _,f:calls.append(('input-focus',bool(f))),lambda *v:calls.append(v))
    refresh=glfw.set_window_refresh_callback(w,None);focus=glfw.set_window_focus_callback(w,None);icon=glfw.set_window_iconify_callback(w,None)
    refresh(w);focus(w,False);focus(w,True);icon(w,True);icon(w,False)
    assert r.requested==5 and r.submitted==0
    assert calls==[('window_refresh',),'prior-refresh',('window_focus',0),('prior-focus',False),('input-focus',False),('window_focus',1),('prior-focus',True),('input-focus',True),('window_iconify',1),('prior-icon',True),('window_iconify',0),('prior-icon',False)],calls
    assert not m.drawable(glfw,w)
    assert not r.due(has_frame=True,drawable=m.drawable(glfw,w),now=0)
finally:glfw.destroy_window(w);glfw.terminate()
print('PASS actual GLFW hidden callback chaining, five local requests, no focus theft, retained demand coalescing, hidden/no-frame gating, bounded retry, stale submission; AST parses actual app and trace. No real session or physical scanout.')
