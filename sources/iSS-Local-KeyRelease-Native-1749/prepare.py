from pathlib import Path
import sys
r=Path(sys.argv[1])
def replace(path,old,new):
 p=r/path
 t=p.read_text(encoding='utf8')
 if t.count(old)!=1: raise ValueError(f'anchor: {path}')
 p.write_text(t.replace(old,new),encoding='utf8')
replace('src/isharescreen/frontend/desktop/local_interaction_health.py',
'def compact(self, now: float, write_observation=None):',
'def compact(self, now: float, write_observation=None, release_observation=None):')
replace('src/isharescreen/frontend/desktop/local_interaction_health.py',
'        return (f"Local UI · {focus} · {tx} · tile {age(self.last_frame)} · "',
'''        release=""
        if (type(release_observation) is tuple and len(release_observation)==3
                and type(release_observation[0]) is int and type(release_observation[1]) is int
                and 0 < release_observation[1] <= release_observation[0]):
            release=f" · key-release locally uncertain {release_observation[1]}"
        return (f"Local UI · {focus} · {tx}{release} · tile {age(self.last_frame)} · "''')
replace('src/isharescreen/frontend/desktop/app.py',
'''                    _label = _local_health.compact(_health_now, _write_observation)
                    # Retain uncertainty across later successful pointer/keepalive
                    # writes on this controller; never display key identities or
                    # imply remote state. A fresh controller resets the count.
                    try:
                        _, _release_uncertain, _ = session.input.local_key_release_observation()
                        if _release_uncertain:
                            _label += f" · key-release locally uncertain {_release_uncertain}"
                    except (AttributeError, TypeError):
                        pass''',
'''                    _release_observation = None
                    # Local uncertainty is sticky per controller, not remote delivery.
                    try:
                        _release_observation = session.input.local_key_release_observation()
                    except (AttributeError, TypeError):
                        pass
                    _label = _local_health.compact(_health_now, _write_observation, _release_observation)''')
replace('entry/native_ui_health_fixture.py',
'    assert glfw.init(),"GLFW init failed"',
'''    from isharescreen.proxy.input import InputController
    class GeneratedWriter:
        def __init__(self):
            self.fail=False
            self.calls=0
        def sendall(self, data):
            self.calls+=1
            if self.fail: raise OSError("generated local refusal")
    writer=GeneratedWriter()
    controller=InputController(writer,None,server_width=640,server_height=480)
    assert controller.key_event(True,97)
    writer.fail=True
    assert not controller.key_event(False,97)
    writer.fail=False
    assert controller.key_event(True,98)
    assert writer.calls==3
    assert controller.local_write_observation()==(3,"locally written")
    release=controller.local_key_release_observation()
    assert release==(1,1,"write failed")
    clean=InputController(GeneratedWriter(),None,server_width=640,server_height=480)
    assert clean.local_key_release_observation()==(0,0,"not observed")
    assert "key-release" not in h.compact(4.2,clean.local_write_observation(),clean.local_key_release_observation())
    assert "key-release locally uncertain 1" in h.compact(4.2,controller.local_write_observation(),release)
    assert glfw.init(),"GLFW init failed"''')
replace('entry/native_ui_health_fixture.py',
'                    label=h.compact(now,status)+" — iShareScreen (generated)"',
'''                    label=h.compact(now,status,release)+" — iShareScreen (generated)"
                    assert label.index("key-release locally uncertain 1")<label.index("tile")''')
replace('entry/native_ui_health_fixture.py',
'                    assert actual==label and client[0]>0 and client[1]>0',
'''                    assert actual==label and client[0]>0 and client[1]>0
                    assert "key-release locally uncertain 1" in actual''')

