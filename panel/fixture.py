from pathlib import Path
import sys
r=Path(sys.argv[1]);p=r/'HostedViewerSurface.cs';s=p.read_text(encoding='utf-8-sig')
s=s.replace(' bool FocusAllowed()=>',''' bool HasInputFocus(){
#if GENERATED_CAPTURE_WITNESS
  if(generatedFocus.HasValue)return generatedFocus.Value;
#endif
  return Focused;
 }
 void OwnCapture(bool value){
#if GENERATED_CAPTURE_WITNESS
  if(generatedFocus.HasValue)return;
#endif
  if(Capture!=value)Capture=value;
 }
#if GENERATED_CAPTURE_WITNESS
 bool? generatedFocus;
 internal void FixtureFocus(bool? focused){generatedFocus=focused;if(focused!=true)EndInputFocus();}
 internal void FixtureDispatch(int code,int wp,int lp){var m=Message.Create(Handle,code,(nint)wp,(nint)lp);WndProc(ref m);}
#endif
 bool FocusAllowed()=>''')
s=s.replace('&&OwnsCurrent()&&Focused;','&&OwnsCurrent()&&HasInputFocus();').replace('if(Capture)Capture=false;','OwnCapture(false);').replace('if(down&&!Focused)Focus();','if(down&&!HasInputFocus())Focus();').replace('pressed|=bit;Capture=true;','pressed|=bit;OwnCapture(true);').replace('if(pressed==0)Capture=false;','if(pressed==0)OwnCapture(false);')
p.write_text(s,encoding='utf-8')
p=r/'Program.cs';s=p.read_text(encoding='utf-8-sig')
a='''await Wait(()=>pipe.Connected,child);long seq=Seq(panel);
 if(!pipe.TryPost(1,seq,"focus")||!pipe.TryPost(1,seq,"key",0x10,42,1,0)||!pipe.TryPost(1,seq,"button",320,180,1,1)||!pipe.TryPost(1,seq,"key",0x12,56,1,0)||!pipe.TryPost(1,seq,"key",0x09,15,1,0)||!pipe.TryPost(1,seq,"key",0x12,56,0,0))throw new Exception("Input post refused");'''
n='''await Wait(()=>pipe.Connected,child);panel.AttachInput(pipe);
 // Hidden native control: actual production Focused is false; generated
 // focus and dispatch seams compiled only for this fixture (no real focus).
 panel.FixtureDispatch(0x100,0x10,42<<16);
 await Task.Delay(100);if(File.Exists(Path.Combine(root,"first-input")))throw new Exception("Unfocused native input forwarded");
 panel.FixtureFocus(true);
 panel.FixtureDispatch(0x100,0x10,42<<16);
 panel.FixtureDispatch(0x201,1,(180<<16)|320);
 panel.FixtureDispatch(0x104,0x12,56<<16);
 panel.FixtureDispatch(0x100,0x09,15<<16);
 panel.FixtureDispatch(0x105,0x12,unchecked((int)0xc0380000));
'''
assert s.count(a)==1;s=s.replace(a,n)
a='''if(!pipe.TryPost(1,seq,"blur"))throw new Exception("Blur post refused");
 form.ClientSize=new System.Drawing.Size(320,200);panel.SetWorkspaceSelected(true);await Wait(()=>File.Exists(Path.Combine(root,"resumed")),child);seq=Seq(panel);
 if(!pipe.TryPost(2,seq,"focus")||!pipe.TryPost(2,seq,"move",160,100))throw new Exception("Resume input refused");'''
n='''panel.FixtureFocus(false);
 panel.FixtureDispatch(0x100,0x41,30<<16);
 form.ClientSize=new System.Drawing.Size(320,200);panel.SetWorkspaceSelected(true);await Wait(()=>File.Exists(Path.Combine(root,"resumed")),child);
 panel.FixtureFocus(true);
 panel.FixtureDispatch(0x200,0,(100<<16)|160);'''
assert s.count(a)==1;s=s.replace(a,n)
s=s.replace('PASS actual host HWND + WGPU + generated owner-only pipe input, tab switch releases, retained resize and exact reactivation, no actual input','PASS actual native panel WndProc generated focused dispatch, unfocused refusal, real HWND/WGPU/pipe, tab switch release and resized reactivation; no actual focus or input')
p.write_text(s,encoding='utf-8')
