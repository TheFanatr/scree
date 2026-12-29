from pathlib import Path
import sys
d=Path(sys.argv[1])
p=d/'hosted_desktop.py';s=p.read_text(encoding='utf-8-sig').replace('if any(True for _ in self.pump.drain()): # drain every tile, including after first\n            # replaced below by full drain\n            self.dirty=True','for _ in self.pump.drain():\n            self.dirty=True')
p.write_text(s,encoding='utf-8')
p=d/'app.py';s=p.read_text(encoding='utf-8-sig')
anchor='    log.info("opening desktop frontend → %s", config.host)'
assert s.count(anchor)==1
s=s.replace(anchor,'''    # Host capability is explicit and all-or-nothing. Never fall through to
    # an external GLFW window on a malformed or revoked hosted lease.
    from ...gui.hosted_capability import KEYS as _hosted_keys
    if any(k in os.environ for k in _hosted_keys):
        if not all(k in os.environ for k in _hosted_keys) or local_workspace_preview:
            raise ValueError("Incomplete or incompatible hosted desktop capability")
        from .hosted_desktop import run_hosted
        return run_hosted(config,auto_quit_secs=auto_quit_secs,display=display)
''' + anchor)
p.write_text(s,encoding='utf-8')
