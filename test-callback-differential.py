# SPDX-License-Identifier: AGPL-3.0-or-later
"""Execute exact extracted production callbacks from parent/successor with generated socket input."""
import ast, pathlib, sys, types, socket, struct, json
root = pathlib.Path(__file__).resolve().parent
sys.path.insert(0,str(root/"src"))
from isharescreen.frontend.desktop.keymap import GlfwKeyEdges, GLFW_KEY_TO_X11
from isharescreen.proxy.input import InputController
import glfw
def run(path, successor, kind, blur=False):
    tree=ast.parse(path.read_text())
    name="on_key" if kind=="primary" else "on_key2"
    matches=[n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name==name]
    assert len(matches)==1
    c,p=socket.socketpair()
    try:
        wire=InputController(c,None,server_width=100,server_height=100)
        edges=GlfwKeyEdges()
        ns=dict(glfw=glfw,GLFW_KEY_TO_X11=GLFW_KEY_TO_X11, GlfwKeyEdges=GlfwKeyEdges,
                _local_health=None,ctrl_as_cmd=False,session=types.SimpleNamespace(input=wire),
                key_edges=edges,st=types.SimpleNamespace(key_edges=edges),kbd_grab=None)
        exec(compile(ast.Module(body=matches,type_ignores=[]),str(path),"exec"),ns)
        key=ns[name]
        C=glfw.MOD_CONTROL
        if blur:
            key(None,glfw.KEY_LEFT_SHIFT,0,glfw.PRESS,glfw.MOD_SHIFT)
            fname="on_window_focus" if kind=="primary" else "on_focus2"
            fm=[n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name==fname]
            if fm:
                exec(compile(ast.Module(body=fm,type_ignores=[]),str(path),"exec"),ns)
                # parent primary expects the existing hook object
                if not successor: ns["kbd_grab"]=types.SimpleNamespace(disable=lambda:None)
                ns[fname](None,False)
        else:
            key(None,glfw.KEY_LEFT_CONTROL,0,glfw.PRESS,C)
            key(None,glfw.KEY_W,0,glfw.PRESS,C)
            key(None,glfw.KEY_LEFT_CONTROL,0,glfw.RELEASE,0)
            key(None,glfw.KEY_W,0,glfw.RELEASE,0)
        c.shutdown(socket.SHUT_WR)
        data=bytearray()
        while chunk:=p.recv(4096):data.extend(chunk)
        return [(d,k) for t,d,k in struct.iter_unpack(">BBxxI",data) if t==4]
    finally:c.close();p.close()
parent=pathlib.Path(sys.argv[1]).resolve()
new=root/"src/isharescreen/frontend/desktop/app.py"
assert __import__("hashlib").sha256(parent.read_bytes()).hexdigest()=="4f828b8611d58134d83e6a9b8fdd4f3caaf33788a84e5a715172ef70e086a29a"
report={}
for kind in ["primary","secondary"]:
    old=run(parent,False,kind); nxt=run(new,True,kind)
    assert old==[(1,0xffe3),(1,119),(0,0xffe3)]
    assert nxt==old+[(0,119)]
    old_blur=run(parent,False,kind,True); new_blur=run(new,True,kind,True)
    assert old_blur==[(1,0xffe1)] and new_blur==old_blur+[(0,0xffe1)]
    report[kind]={"parent":old,"successor":nxt,"parentBlur":old_blur,"successorBlur":new_blur}
print(json.dumps({"pass":True,"actualCallbacks":True,"generatedOnly":True,"noNativeHook":True,"cases":report}))
