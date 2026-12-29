# SPDX-License-Identifier: AGPL-3.0-or-later
"""Actual production keysym dispatch with an isolated socketpair; no UI/hook/remote."""
import ast, pathlib, socket, struct, sys
root = pathlib.Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root / "src"))
from isharescreen.frontend.desktop import keymap
from isharescreen.proxy.input import InputController
import glfw as g
assert pathlib.Path(keymap.__file__).resolve().is_relative_to(root)
results = []
def case(label, actions, expected, remap=False, closed=False):
    client, peer = socket.socketpair()
    try:
        wire = InputController(client, None, server_width=100, server_height=100)
        edges = keymap.GlfwKeyEdges(remap)
        if closed:
            wire.close()
        for action in actions:
            if action == "blur":
                edges.release(wire.key_event)
            else:
                edges.event(wire.key_event, *action)
        client.shutdown(socket.SHUT_WR)
        data = bytearray()
        while chunk := peer.recv(4096):
            data.extend(chunk)
        events = [(bool(down), ks) for kind, down, ks in struct.iter_unpack(">BBxxI", data) if kind == 4]
        assert len(data) == len(expected)*8, (label, events)
        assert events == expected, (label, events, expected)
        assert not edges.held, (label, edges.held)
        if closed:
            assert wire.local_key_release_observation() == (1, 1, "closed")
        results.append(label)
    finally:
        client.close(); peer.close()
P,R,T=g.PRESS,g.RELEASE,g.REPEAT
C,A,S=g.MOD_CONTROL,g.MOD_ALT,g.MOD_SHIFT
case("modifier released before letter", [(g.KEY_LEFT_CONTROL,P,C),(g.KEY_W,P,C),(g.KEY_LEFT_CONTROL,R,0),(g.KEY_W,R,0)], [(1,0xffe3),(1,ord("w")),(0,0xffe3),(0,ord("w"))])
case("repeat after modifier change", [(g.KEY_LEFT_ALT,P,A),(g.KEY_W,P,A),(g.KEY_LEFT_ALT,R,0),(g.KEY_W,T,0),(g.KEY_W,R,0)], [(1,0xffe9),(1,119),(0,0xffe9),(1,119),(0,119)])
case("shift blur and synthetic up", [(g.KEY_LEFT_SHIFT,P,S),"blur",(g.KEY_LEFT_SHIFT,R,0),"blur"], [(1,0xffe1),(0,0xffe1)])
case("chord blur reverses exact edges", [(g.KEY_LEFT_CONTROL,P,C),(g.KEY_TAB,P,C),"blur",(g.KEY_TAB,T,0),(g.KEY_TAB,R,0),(g.KEY_LEFT_CONTROL,R,0)], [(1,0xffe3),(1,0xff09),(0,0xff09),(0,0xffe3)])
case("plain character stays character routed", [(g.KEY_W,P,0),(g.KEY_W,T,0),(g.KEY_W,R,0)], [])
case("unowned release ignored", [(g.KEY_RIGHT_SHIFT,R,0),(g.KEY_W,R,C),(g.KEY_TAB,T,C)], [])
case("Ctrl remap and aliases", [(g.KEY_LEFT_CONTROL,P,C),(g.KEY_LEFT_SUPER,P,C),(g.KEY_LEFT_CONTROL,R,0),(g.KEY_LEFT_SUPER,R,0)], [(1,0xffeb),(1,0xffeb),(0,0xffeb)], remap=True)
case("closed local sender is not delivery", [(g.KEY_LEFT_SHIFT,P,S),"blur"], [], closed=True)
case("ordinary new chord after blur", [(g.KEY_LEFT_ALT,P,A),"blur",(g.KEY_LEFT_ALT,P,A),(g.KEY_TAB,P,A),(g.KEY_TAB,R,A),(g.KEY_LEFT_ALT,R,0)], [(1,0xffe9),(0,0xffe9),(1,0xffe9),(1,0xff09),(0,0xff09),(0,0xffe9)])
app=(root/"src/isharescreen/frontend/desktop/app.py").read_text()
ast.parse(app)
assert "bind_refresh_and_focus(glfw, glfw_window, primary_repaint, on_window_focus, note_window)" in app
assert "bind_refresh_and_focus(glfw, gw2, st.repaint, on_focus2, note_window)" in app
assert "key_edges.event(session.input.key_event, key, action, mods)" in app
assert app.count("sv.key_edges.release(session.input.key_event)") == 2
assert "key_edges.release(session.input.key_event)\n    if audio_sink" in app
import json
print(json.dumps({"pass":True,"cases":results,"actualWireDecoder":True,"generatedOnly":True,"remoteAcknowledged":False,"hookInstalled":False}))
