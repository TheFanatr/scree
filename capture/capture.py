from pathlib import Path
import sys
r=Path(sys.argv[1]);p=r/'HostedViewerSurface.cs';s=p.read_text(encoding='utf-8-sig')
s=s.replace('string? claimPath,statePath;long hwnd,sequence;bool requested,revoked,workspaceSelected,viewerSelected;',
'''string? claimPath,statePath;long hwnd,sequence;bool requested,revoked,workspaceSelected,viewerSelected;
 HostedState? lastState;OwnedInputPipe? input;long inputEpoch;bool inputFocused;int pressed;char highSurrogate;
 internal void AttachInput(OwnedInputPipe pipe){DetachInput();input=pipe;TabStop=true;}
 internal void DetachInput(){EndInputFocus();input=null;TabStop=false;}
 bool FocusAllowed()=>input?.Connected==true&&lastState?.Active==true&&!revoked&&OwnsCurrent()&&Focused;
 bool BeginInputFocus(){
  if(!FocusAllowed()){EndInputFocus();return false;}
  if(inputFocused)return true;
  inputFocused=input!.TryPost(++inputEpoch,lastState!.Sequence,"focus");return inputFocused;
 }
 void EndInputFocus(){
  bool was=inputFocused;inputFocused=false;highSurrogate='\\0';pressed=0;
  if(was&&lastState!=null)input?.TryPost(inputEpoch,lastState.Sequence,"blur");
  if(Capture)Capture=false;
 }
 bool SendInput(string kind,int a=0,int b=0,int c=0,int d=0){
  if(!BeginInputFocus())return false;
  if(input!.TryPost(inputEpoch,lastState!.Sequence,kind,a,b,c,d))return true;
  EndInputFocus();return false;
 }
 protected override bool IsInputKey(Keys keyData)=>FocusAllowed()||base.IsInputKey(keyData);
 static int Low(nint x)=>unchecked((short)((long)x&0xffff));
 static int High(nint x)=>unchecked((short)(((long)x>>16)&0xffff));
 protected override void WndProc(ref Message m){
  int msg=m.Msg;long lp=m.LParam.ToInt64();
  if(msg==0x0008||msg==0x001f||msg==0x0215&&pressed!=0)EndInputFocus();
  if(input!=null&&lastState?.Active==true&&!revoked){
   // Only the panel itself captures. Click focuses; no global hooks or
   // foreground stealing on selection, hover or background workspace.
   int bit=msg switch{0x0201 or 0x0202=>1,0x0204 or 0x0205=>2,0x0207 or 0x0208=>4,_=>0};
   bool down=msg is 0x0201 or 0x0204 or 0x0207;
   if(bit!=0){
    if(down&&!Focused)Focus();
    int button=bit==1?1:bit==2?2:3;
    if(SendInput("button",Low(m.LParam),High(m.LParam),button,down?1:0)){
     if(down){pressed|=bit;Capture=true;}else{pressed&=~bit;if(pressed==0)Capture=false;}
     m.Result=0;return;
    }
   }else if(FocusAllowed()){
    if(msg==0x0200&&SendInput("move",Low(m.LParam),High(m.LParam))){m.Result=0;return;}
    if(msg is 0x020a or 0x020e){
     var pt=PointToClient(new System.Drawing.Point(Low(m.LParam),High(m.LParam)));
     int delta=High(m.WParam);
     if(SendInput("wheel",pt.X,pt.Y,msg==0x020e?delta:0,msg==0x020a?delta:0)){m.Result=0;return;}
    }
    if(msg is 0x0100 or 0x0101 or 0x0104 or 0x0105){
     int vk=(int)m.WParam,physical=(int)((lp>>16)&0x1ff),isDown=msg is 0x0100 or 0x0104?1:0;
     if(physical!=0&&SendInput("key",vk,physical,isDown,isDown!=0&&(lp&(1L<<30))!=0?1:0)){m.Result=0;return;}
    }
    if(msg is 0x0102 or 0x0106){
     char ch=(char)(int)m.WParam;int code=-1;
     if(char.IsHighSurrogate(ch))highSurrogate=ch;
     else if(char.IsLowSurrogate(ch)&&highSurrogate!='\\0'){code=char.ConvertToUtf32(highSurrogate,ch);highSurrogate='\\0';}
     else{highSurrogate='\\0';if(!char.IsSurrogate(ch))code=ch;}
     if(code>=32&&code!=127)SendInput("char",code);
     m.Result=0;return;
    }
   }
  }
  base.WndProc(ref m);
 }''')
s=s.replace('internal HostedViewerSurface(){Dock=DockStyle.Fill;Visible=false;','internal HostedViewerSurface(){SetStyle(ControlStyles.Selectable,true);TabStop=false;Dock=DockStyle.Fill;Visible=false;')
s=s.replace('var state=new HostedState(1,token,hwnd,++sequence,w,h,active,revoked);\n  WriteAtomic(statePath,state,File.Exists(statePath));',
'''if(lastState!=null&&lastState.Width==w&&lastState.Height==h&&lastState.Active==active&&lastState.Revoked==revoked)return;
  EndInputFocus();
  var state=new HostedState(1,token,hwnd,++sequence,w,h,active,revoked);
  WriteAtomic(statePath,state,File.Exists(statePath));lastState=state;''')
s=s.replace('if(disposing)Revoke();base.Dispose(disposing);','if(disposing){DetachInput();Revoke();}base.Dispose(disposing);')
p.write_text(s,encoding='utf-8')
p=r/'PreviewWorkspace.cs';s=p.read_text(encoding='utf-8-sig')
s=s.replace('void CloseInput(){inputPipe?.Dispose();','void CloseInput(){hostedSurface?.DetachInput();inputPipe?.Dispose();')
s=s.replace('identity.Matches);return true;','identity.Matches);hostedSurface.AttachInput(inputPipe);return true;')
p.write_text(s,encoding='utf-8')
