from pathlib import Path
import sys
r=Path(sys.argv[1])
p=r/'isharescreen/gui/connect.py';s=p.read_text(encoding='utf-8-sig')
a='\ndef _reconnect() -> None:'
n='''
def _owned_hosted_input(proc, line: str, nonce: str, token: str, generation: int) -> bool:
    prefix=f"iShareScreen hosted-input 1 {generation} {nonce} {token} "
    if not line.startswith(prefix):return False
    pid_str=line[len(prefix):]
    if not re.fullmatch(r"[1-9][0-9]{0,9}",pid_str) or int(pid_str)>2**32-1:return False
    with _LOCK:
        if _PROC is not proc or _LAUNCH_N!=generation or not getattr(proc,"_iss_hosted_ready",False) or getattr(proc,"_iss_hosted_input",False):
            return False
        proc._iss_hosted_input=True
        # Native parent separately verifies actual process lineage, executable
        # and client PID. No local input authority from the notice alone.
        if os.environ.get("ISS_NATIVE_WORKSPACE")=="1":
            print(f"iShareScreen native-input 1 {generation} {token} {pid_str}",flush=True)
        return True
'''
assert s.count(a)==1;s=s.replace(a,n+a)
a='''            if line.startswith("iShareScreen owned-bridge "):'''
n='''            if line.startswith("iShareScreen hosted-input "):
                if hosted is not None and hosted_nonce is not None:
                    _owned_hosted_input(proc,line,hosted_nonce,hosted.token,launch_generation)
                continue
'''
assert s.count(a)==1;s=s.replace(a,n+a)
p.write_text(s,encoding='utf-8')
p=r/'isharescreen/frontend/desktop/hosted_surface.py';s=p.read_text(encoding='utf-8-sig')
a='    def close(self):'
n='''    def input_notice(self):
        if not self.ready or self.closed:raise RuntimeError("Hosted input requires actual ready producer")
        return f"iShareScreen hosted-input 1 {self.generation} {self.nonce} {self.cap.token} {os.getpid()}"

'''
assert s.count(a)==1;s=s.replace(a,n+a);p.write_text(s,encoding='utf-8')
p=r/'isharescreen/frontend/desktop/hosted_desktop.py';s=p.read_text(encoding='utf-8-sig')
a='                    self.notice(self.target.ready_notice(),flush=True)'
assert s.count(a)==1;s=s.replace(a,a+'\n                    self.notice(self.target.input_notice(),flush=True)')
p.write_text(s,encoding='utf-8')
