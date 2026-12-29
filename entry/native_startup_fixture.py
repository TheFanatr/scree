"""Explicit bounded local-only barrier for onefile supervisor-startup testing."""
import ctypes,json,os,pathlib,sys,time


def root():
    value=os.environ.get('ISS_PARENT_RACE_FIXTURE_DIR')
    if not value:raise SystemExit('startup fixture requires its own directory')
    path=pathlib.Path(value).resolve()
    if not path.is_dir():raise SystemExit('startup fixture directory must already exist')
    return path


def wait_for_file(path):
    deadline=time.monotonic()+60
    while not path.exists():
        if time.monotonic()>deadline:raise SystemExit('startup fixture deadline')
        time.sleep(.02)


def before_watchdog():
    path=root()
    # Only the current test child detaches. This lets its dead supervisor's
    # console and process identity disappear, rather than retaining a handle.
    if sys.platform=='win32':
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        kernel.FreeConsole.argtypes=[];kernel.FreeConsole.restype=ctypes.c_int
        kernel.FreeConsole()
    (path/'ready.json').write_text(json.dumps({'pid':os.getpid(),'parent':os.environ.get('NUITKA_ONEFILE_PARENT'),'argv0':sys.argv[0],'onefile':bool(getattr(globals().get('__compiled__'),'onefile',False))}),encoding='utf-8')
    wait_for_file(path/'release')


def after_watchdog():
    path=root()
    (path/'application-started.json').write_text(json.dumps({'pid':os.getpid(),'monitoring_verified':True}),encoding='utf-8')
    wait_for_file(path/'finish')
