"""Explicit local-only diagnostics for the native packaging spike, not UI features."""
import json,os,pathlib,socket,sys,threading,time

def fixture_root():
    value=os.environ.get('ISS_LIFECYCLE_FIXTURE_DIR')
    if not value:raise RuntimeError('Diagnostic fixture requires its own directory')
    root=pathlib.Path(value).resolve();root.mkdir(parents=True,exist_ok=True)
    return root

def run_child():
    root=fixture_root()
    def arg(name):return sys.argv[sys.argv.index(name)+1]
    if arg('--host')!='127.0.0.1':raise RuntimeError('Fixture only accepts loopback host')
    control=pathlib.Path(arg('--control-socket')).resolve()
    if not control.is_relative_to(root):raise RuntimeError('Fixture control path must stay in its directory')
    control.parent.mkdir(parents=True,exist_ok=True)
    # Consume the synthetic password without saving, logging or transmitting it.
    if not sys.stdin.readline():raise RuntimeError('Missing fixture input')
    listener=socket.socket();listener.bind(('127.0.0.1',0));listener.listen(2)
    port=listener.getsockname()[1]
    pathlib.Path(str(control)+'.port').write_text(str(port),encoding='ascii')
    marker=root/f'fixture-{os.getpid()}.json'
    marker.write_text(json.dumps({'pid':os.getpid(),'port':port,'control':str(control)}),encoding='utf-8')
    print('local lifecycle fixture ready',flush=True)
    try:
        listener.settimeout(.5)
        connections=[]
        while True:
            try:
                conn,_=listener.accept();connections.append(conn)
                conn.sendall(b'{"type":"hello","session":{"fixture":true}}\n')
            except socket.timeout:pass
    finally:listener.close()

def prepare_gui():
    fixture_root()
    from isharescreen import launcher
    from isharescreen.gui import connect as gui
    command=launcher.session_command
    launcher.session_command=lambda:command()+['--lifecycle-fixture-child']
    gui._free_bridge_port=lambda port:None # fixtures own unique ephemeral ports
    gui._warm_decoder_probe=lambda:None
    base=gui._Handler
    class FixtureHandler(base):
        def do_POST(self):
            if self.path in ('/fixture-exit','/fixture-stop'):
                if not self._local_request():self._html(b'forbidden',403);return
                length=int(self.headers.get('Content-Length',0));self.rfile.read(length)
                if self.path=='/fixture-stop':gui._kill_current()
                self._html(b'ok')
                if self.path=='/fixture-exit':threading.Thread(target=self.server.shutdown,daemon=True).start()
                return
            return super().do_POST()
    gui._Handler=FixtureHandler
