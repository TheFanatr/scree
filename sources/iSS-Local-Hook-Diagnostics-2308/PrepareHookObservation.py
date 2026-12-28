from pathlib import Path
import ast,hashlib
home=Path.home();out=home/'iSS-Local-Hook-Diagnostics-2308';base=home/'iSS-Connect-LocalStatus-build-2234/src/isharescreen/frontend/desktop'
def read(name,h):
 p=base/name;assert hashlib.sha256(p.read_bytes()).hexdigest()==h.lower();return p.read_text(encoding='utf8')
def once(s,a,b):
 assert s.count(a)==1,a
 return s.replace(a,b,1)
original=read('app.py','80DB7A1C96109CFBDEE114AB6673A8C8D458B720F73D3EF7CBAF7BE2258DDFFD');s=original
anchor='        kbd_grab = make_grab(\n            glfw_window,\n            key_sender=lambda is_down, ks: session.input.key_event(is_down, ks),\n        )'
replacement='''        # Local observation only: the existing sender also carries synthetic
        # cleanup on focus loss. This does not prove physical input or delivery.
        def _observed_hook_sender(is_down, ks):
            if _local_health is not None:
                try:
                    _local_health.note("hook", time.monotonic())
                except Exception:
                    pass
            return session.input.key_event(is_down, ks)
        kbd_grab = make_grab(
            glfw_window,
            key_sender=_observed_hook_sender,
        )'''
s=once(s,anchor,replacement);assert once(s,replacement,anchor)==original
(out/'app.py').write_text(s,encoding='utf8',newline='\n')
original=read('local_interaction_health.py','7CA32DEBCBB0A359DF15A5E5E18E6C9B5D3159D3FA2CADCFEC53909D889FF20A');h=original
h=once(h,'EventKind=Literal["poll","frame","pointer","keyboard",','EventKind=Literal["poll","frame","pointer","keyboard","hook",')
h=once(h,'        self.last_keyboard=None','        self.last_keyboard=None\n        self.last_hook=None')
h=once(h,'if kind not in ("poll","frame","pointer","keyboard",','if kind not in ("poll","frame","pointer","keyboard","hook",')
h=once(h,'f"ptr {age(self.last_pointer)} · GLFW key {age(self.last_keyboard)}")','f"ptr {age(self.last_pointer)} · GLFW key {age(self.last_keyboard)} · Hook/cleanup {age(self.last_hook)}")')
(out/'local_interaction_health.py').write_text(h,encoding='utf8',newline='\n');ast.parse(s);ast.parse(h)
print('PASS exact existing hook sender call preserved; local timestamp only, no key identities, hook, cleanup, focus, or transmission behavior changed.')