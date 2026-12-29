import ctypes as C, ctypes.wintypes as W, json, os, pathlib, sys, time
import wgpu
u=C.WinDLL("user32",use_last_error=True)
u.IsWindow.argtypes=[W.HWND];u.IsWindow.restype=W.BOOL
u.GetWindowThreadProcessId.argtypes=[W.HWND,C.POINTER(W.DWORD)];u.GetWindowThreadProcessId.restype=W.DWORD
u.GetClientRect.argtypes=[W.HWND,C.POINTER(W.RECT)];u.GetClientRect.restype=W.BOOL
u.GetParent.argtypes=[W.HWND];u.GetParent.restype=W.HWND
u.GetWindowDpiAwarenessContext.argtypes=[W.HWND];u.GetWindowDpiAwarenessContext.restype=C.c_void_p
u.SetThreadDpiAwarenessContext.argtypes=[C.c_void_p];u.SetThreadDpiAwarenessContext.restype=C.c_void_p
def claim(path):
    d=json.loads(path.read_text(encoding="utf-8"))
    if set(d)!={"HostPid","Window","Token","Generation","Width","Height"} or not isinstance(d["Token"],str) or len(d["Token"])!=32:raise RuntimeError("claim schema")
    return d
def verify(d):
    hwnd=d["Window"];pid=W.DWORD();r=W.RECT()
    if not u.IsWindow(hwnd) or not u.GetWindowThreadProcessId(hwnd,C.byref(pid)) or pid.value!=d["HostPid"] or pid.value==os.getpid() or not u.GetParent(hwnd):raise RuntimeError(f"host identity refused owner={pid.value} expected={d['HostPid']}")
    if not u.GetClientRect(hwnd,C.byref(r)) or (r.right-r.left,r.bottom-r.top)!=(d["Width"],d["Height"]) or min(d["Width"],d["Height"])<=0:raise RuntimeError(f"host size refused actual={(r.right-r.left,r.bottom-r.top)} expected={(d['Width'],d['Height'])}")
def wait(path):
    for _ in range(200):
        if path.exists():return claim(path)
        time.sleep(.05)
    raise TimeoutError("generated host resize absent")
def result(path,d):
    a={"token":d["Token"],"generation":d["Generation"],"window":d["Window"],"owner_pid":d["HostPid"],"producer_pid":os.getpid(),"width":d["Width"],"height":d["Height"],"present_submitted":True}
    t=path.with_suffix(".tmp");t.write_text(json.dumps(a),encoding="utf-8");os.replace(t,path)
def draw(context,device,d,color):
    verify(d);context.set_physical_size(d["Width"],d["Height"])
    texture=context.get_current_texture();encoder=device.create_command_encoder()
    render=encoder.begin_render_pass(color_attachments=[{"view":texture.create_view(),"resolve_target":None,"clear_value":color,"load_op":"clear","store_op":"store"}]);render.end()
    device.queue.submit([encoder.finish()]);context.present();device.queue.on_submitted_work_done_sync()
    verify(d)
def main():
    if len(sys.argv)!=3 or sys.argv[1]!="--generated-host-surface":raise RuntimeError("generated-only")
    root=pathlib.Path(sys.argv[2]);a=claim(root/"claim.json")
    try:verify(dict(a,HostPid=os.getpid()))
    except RuntimeError:print("PASS wrong process refused before GPU")
    else:raise RuntimeError("wrong owner accepted")
    hwnd=a["Window"];pid=W.DWORD()
    if not u.IsWindow(hwnd) or not u.GetWindowThreadProcessId(hwnd,C.byref(pid)) or pid.value!=a["HostPid"] or pid.value==os.getpid():raise RuntimeError("host owner refused before DPI")
    ctx=u.GetWindowDpiAwarenessContext(hwnd);previous=u.SetThreadDpiAwarenessContext(ctx)
    if not previous:raise RuntimeError(f"thread DPI context refused Win32={C.get_last_error()}")
    verify(a);context=wgpu.gpu.get_canvas_context({"window":a["Window"]})
    adapter=wgpu.gpu.request_adapter_sync(power_preference="high-performance",canvas=context);device=adapter.request_device_sync()
    context.set_physical_size(a["Width"],a["Height"]);context.configure(device=device,format=context.get_preferred_format(adapter))
    draw(context,device,a,(.1,.3,.8,1.0));result(root/"present-1.json",a)
    b=wait(root/"resize.json")
    if b["Token"]!=a["Token"] or b["Generation"]!=2 or b["Window"]!=a["Window"] or b["HostPid"]!=a["HostPid"]:raise RuntimeError("resize generation refused")
    draw(context,device,b,(.8,.1,.2,1.0));result(root/"present-2.json",b)
    context.unconfigure();u.SetThreadDpiAwarenessContext(previous);print("PASS direct host-owned surface twice, actual queue completion; no screen scanout claim")
if __name__=="__main__":main()
