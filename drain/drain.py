from pathlib import Path
import sys
r=Path(sys.argv[1]);p=r/'isharescreen/frontend/desktop/hosted_input.py';s=p.read_text(encoding='utf-8-sig')
s=s.replace('self.sequence=0;self.epoch=0;self.focused=False;self.presentation=None','self.sequence=0;self.epoch=0;self.focused=False;self.presentation=None;self.pending_focus=None')
s=s.replace('self.focused=False;self.presentation=None;self.scroll=0','self.focused=False;self.presentation=None;self.pending_focus=None;self.scroll=0')
s=s.replace('''            if presentation is None or row["StateSequence"]!=presentation[0]:return False
            self.focused=True;self.presentation=presentation;return True
        if epoch!=self.epoch or not self.focused or presentation is None or row["StateSequence"]!=presentation[0]:
            self.release();return False''','''            if presentation is None or row["StateSequence"]!=presentation[0]:
                self.pending_focus=(epoch,row["StateSequence"]);return False
            self.focused=True;self.presentation=presentation;return True
        if epoch==self.epoch and not self.focused and self.pending_focus==(epoch,row["StateSequence"]):
            if presentation is None:return False
            if row["StateSequence"]==presentation[0]:
                self.focused=True;self.presentation=presentation;self.pending_focus=None
        if epoch!=self.epoch or not self.focused or presentation is None or row["StateSequence"]!=presentation[0]:
            self.release();return False''')
p.write_text(s,encoding='utf-8')
p=r/'isharescreen/frontend/desktop/hosted_desktop.py';s=p.read_text(encoding='utf-8-sig')
s=s.replace('from .hosted_surface import HostTarget','from .hosted_surface import HostTarget\nfrom .hosted_input import HostedInput\nfrom .hosted_input_pipe import InputPipe')
s=s.replace('self.dirty=True;self.notified=False;self.crop=None','self.dirty=True;self.notified=False;self.crop=None\n        self.presented=None;self.input=None;self.pipe=None;self.next_pipe_try=0.0')
s=s.replace('    def step(self):','''    def current_presentation(self):
        row=self.presented
        if row is None or not self.target.active or self.target.closed or self.source is None:
            return None
        state,size,ticket,crop=row
        if self.target.state["Sequence"]!=state or self.target.size!=size or self.source.current.ticket is not ticket or self.source.current.renderer.source_rect()!=crop:
            return None
        return (state,*size,crop)

    def _route_input(self):
        if not self.notified:return
        if self.input is None and self.pipe is None:
            sink=getattr(self.session,"input",None)
            if sink is None:return
            self.input=HostedInput(self.target.cap.token,self.target.generation,sink,os.environ.get("ISS_CTRL_AS_CMD")=="1")
            self.pipe=InputPipe(self.target.cap.token,self.target.generation,self.target.cap.owner_pid)
        if self.input is None or self.pipe is None or self.input.closed:return
        try:
            self.target.poll()
            presentation=self.current_presentation()
            self.input.fence(presentation)
            if not self.pipe.handle:
                if time.monotonic()<self.next_pipe_try:return
                self.next_pipe_try=time.monotonic()+.1
                if not self.pipe.connect():return
            for row in self.pipe.drain():
                self.target.poll()
                self.input.accept(row,self.current_presentation())
                if self.input.closed:
                    self.pipe.close();break
        except (ValueError,OSError,RuntimeError):
            self.input.close();self.pipe.close()
            log.warning("Hosted input unavailable or disconnected; held edges released locally")

    def close_input(self):
        if self.input is not None:self.input.close()
        if self.pipe is not None:self.pipe.close()

    def step(self):''')
s=s.replace('if self.target.closed or not self.session.is_connected:return False','if self.target.closed or not self.session.is_connected:\n            self.close_input();return False')
s=s.replace('''        if not self._refresh_canvas():return True''','''        if not self._refresh_canvas():
            self.presented=None;self._route_input();return True''')
s=s.replace('''                self.dirty=False
                if not self.notified:''','''                self.dirty=False
                self.presented=(self.target.state["Sequence"],self.target.size,f.ticket,f.renderer.source_rect())
                if not self.notified:''')
s=s.replace('''        return not self.target.closed

def run_hosted''','''        self._route_input()
        return not self.target.closed

def run_hosted''')
s=s.replace('session=None;audio=None','session=None;audio=None;loop=None')
s=s.replace('''    finally:
        if audio is not None:audio.stop()''','''    finally:
        if loop is not None:loop.close_input()
        if audio is not None:audio.stop()''')
p.write_text(s,encoding='utf-8')
