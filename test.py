import ast,hashlib,logging,threading,unittest
from pathlib import Path
# Only pure bookkeeping and local-write result methods; no app import,
# native input hook, actual socket, protocol or live session is exercised.
keyboard=ast.parse(Path('keyboard_grab.py').read_text(encoding='utf8'))
ledger=next(x for x in keyboard.body if isinstance(x,ast.ClassDef) and x.name=='_ForwardedPresses')
controller=next(x for x in ast.parse(Path('input.py').read_text(encoding='utf8')).body if isinstance(x,ast.ClassDef) and x.name=='InputController')
selected={'key_event','local_write_observation','local_key_release_observation','_record_local_release','_send'}
controller.body=[x for x in controller.body if isinstance(x,ast.FunctionDef) and x.name in selected]
assert {x.name for x in controller.body}==selected
ns={'log':logging.getLogger('generated-only'),'build_key_event':lambda *,down,keysym:bytes([int(down),keysym%256])}
exec(compile(ast.Module(body=[ledger,controller],type_ignores=[]),'generated-only','exec'),ns)
Ledger=ns['_ForwardedPresses'];Controller=ns['InputController']
class FakeSocket:
 def __init__(self):self.fail=False;self.calls=0
 def sendall(self,payload):
  self.calls+=1
  if self.fail:raise OSError('synthetic local writer failure')
  assert len(payload)==2

def setup():
 c=Controller();c._sock=FakeSocket();c._cipher=None;c._closed=False;c._lock=threading.Lock();c._local_write_status=(0,'not observed');c._local_key_release_status=(0,0,'not observed');c.tx_pkts=0;return c
class Tests(unittest.TestCase):
 def test_success_does_not_claim_remote_ack(self):
  c=setup();p=Ledger();p.down(1,101,c.key_event);p.up(1,c.key_event);self.assertEqual(c.local_key_release_observation(),(1,0,'locally written'));self.assertEqual(c._sock.calls,2)
 def test_failed_up_sticky_after_other_success_no_extra_sends(self):
  c=setup();p=Ledger();p.down(1,101,c.key_event);c._sock.fail=True;p.up(1,c.key_event);self.assertEqual(c.local_key_release_observation(),(1,1,'write failed'));c._sock.fail=False;self.assertTrue(c._send(b'xx'));self.assertEqual(c.local_write_observation(),(3,'locally written'));self.assertEqual(c.local_key_release_observation(),(1,1,'write failed'));self.assertEqual(c._sock.calls,3);self.assertFalse(p.has(1));p.release_all(c.key_event);self.assertEqual(c._sock.calls,3)
 def test_focus_cleanup_count_and_closed_no_extra_retry(self):
  c=setup();p=Ledger();p.down(1,101,c.key_event);p.down(2,102,c.key_event);c._sock.fail=True;p.release_all(c.key_event);self.assertEqual(c.local_key_release_observation(),(2,2,'write failed'));p.release_all(c.key_event);self.assertEqual(c._sock.calls,4);c._closed=True;self.assertFalse(c.key_event(False,103));self.assertEqual(c.local_key_release_observation(),(3,3,'closed'));self.assertEqual(c._sock.calls,4)
 def test_fresh_controller_resets_and_invalid_key_no_write(self):
  c=setup();self.assertFalse(c.key_event(False,0));self.assertEqual(c.local_key_release_observation(),(0,0,'not observed'));self.assertEqual(c._sock.calls,0)
 def test_no_interception_change_and_caption_sticky(self):
  self.assertEqual(hashlib.sha256(Path('keyboard_grab.py').read_bytes()).hexdigest().upper(),'755E03EA5C9613F4CBF0F30D4F49574CDAB62A76F59BD42302A87517F129AF42')
  t=Path('app.py').read_text(encoding='utf8');self.assertIn('session.input.local_key_release_observation()',t);self.assertIn('compact(_health_now, _write_observation, _release_observation)',t); health=Path('local_interaction_health.py').read_text(encoding='utf8'); self.assertIn('key-release locally uncertain',health);self.assertIn('Ages are indications of local observation, not remote delivery.',t)
 def test_shared_title(self):
  import runpy
  h=runpy.run_path('local_interaction_health.py')['LocalInteractionHealth']()
  h.note("begin",1);h.note("focus",1);h.note("poll",1);h.note("frame",1)
  clear=h.compact(1,(3,'locally written'),(0,0,'not observed'))
  self.assertNotIn('key-release',clear)
  bad=h.compact(1,(3,'locally written'),(1,1,'write failed'))
  self.assertIn('TX local · key-release locally uncertain 1 · tile',bad)
  for invalid in [None,(0,1,'invalid'),(True,1,'invalid'),(1,-1,'invalid'),(1,True,'invalid')]:
   self.assertEqual(h.compact(1,(3,'locally written'),invalid),clear)
if __name__=='__main__':unittest.main(verbosity=2)
