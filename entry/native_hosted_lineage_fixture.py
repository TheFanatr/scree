import ctypes as C,json,os,subprocess,sys,time
from pathlib import Path
def identity():
    b=C.create_unicode_buffer(32768)
    if not C.windll.kernel32.GetModuleFileNameW(None,b,len(b)):raise RuntimeError("native image unavailable")
    return {"pid":os.getpid(),"parent":os.getppid(),"image":b.value,"exe":sys.executable,"argv0":sys.argv[0]}
def main():
    from isharescreen.launcher import session_command
    args=sys.argv[1:]
    if len(args)!=2 or args[0] not in ("--generated-hosted-lineage-parent","--generated-hosted-lineage-leaf"):return 2
    root=Path(args[1])
    if not root.is_absolute() or not root.is_dir() or root.name.find("generated-hosted-lineage-")!=0:return 3
    role="parent" if args[0].endswith("parent") else "leaf"
    with (root/(role+".json")).open("x",encoding="utf-8") as f:json.dump(identity(),f)
    if role=="parent":
        p=subprocess.Popen(session_command()+["--generated-hosted-lineage-leaf",str(root)],creationflags=0x08000000)
        return p.wait(timeout=20)
    for _ in range(200):
        if (root/"stop").exists():return 0
        time.sleep(.05)
    return 0
