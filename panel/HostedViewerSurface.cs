using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text.Json;
using System.Windows.Forms;
record HostedClaim(int Schema,int HostPid,long Window,string Token);
record HostedState(int Schema,string Token,long Window,long Sequence,int Width,int Height,bool Active,bool Revoked);
sealed class HostedViewerSurface:Panel {
 [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(nint handle,out uint pid);
 [DllImport("user32.dll")] static extern nint GetParent(nint handle);
 [DllImport("user32.dll")] static extern bool IsWindow(nint handle);
 [DllImport("user32.dll")] static extern bool GetClientRect(nint handle,out RECT rect);
 [StructLayout(LayoutKind.Sequential)] struct RECT { public int L,T,R,B; }
 readonly string token=Convert.ToHexString(RandomNumberGenerator.GetBytes(16)).ToLowerInvariant();
 string? claimPath,statePath;long hwnd,sequence;bool requested,revoked,workspaceSelected,viewerSelected;
 HostedState? lastState;OwnedInputPipe? input;long inputEpoch;bool inputFocused;int pressed;char highSurrogate;
 internal void AttachInput(OwnedInputPipe pipe){DetachInput();input=pipe;TabStop=true;}
 internal void DetachInput(){EndInputFocus();input=null;TabStop=false;}
 bool HasInputFocus(){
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
 bool FocusAllowed()=>input?.Connected==true&&lastState?.Active==true&&!revoked&&OwnsCurrent()&&HasInputFocus();
 bool BeginInputFocus(){
  if(!FocusAllowed()){EndInputFocus();return false;}
  if(inputFocused)return true;
  inputFocused=input!.TryPost(++inputEpoch,lastState!.Sequence,"focus");return inputFocused;
 }
 void EndInputFocus(){
  bool was=inputFocused;inputFocused=false;highSurrogate='\0';pressed=0;
  if(was&&lastState!=null)input?.TryPost(inputEpoch,lastState.Sequence,"blur");
  OwnCapture(false);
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
    if(down&&!HasInputFocus())Focus();
    int button=bit==1?1:bit==2?2:3;
    if(SendInput("button",Low(m.LParam),High(m.LParam),button,down?1:0)){
     if(down){pressed|=bit;OwnCapture(true);}else{pressed&=~bit;if(pressed==0)OwnCapture(false);}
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
     else if(char.IsLowSurrogate(ch)&&highSurrogate!='\0'){code=char.ConvertToUtf32(highSurrogate,ch);highSurrogate='\0';}
     else{highSurrogate='\0';if(!char.IsSurrogate(ch))code=ch;}
     if(code>=32&&code!=127)SendInput("char",code);
     m.Result=0;return;
    }
   }
  }
  base.WndProc(ref m);
 }
 internal string DebugState=>$"requested={requested} workspace={workspaceSelected} viewer={viewerSelected} visible={Visible} owned={(IsHandleCreated&&Handle.ToInt64()==hwnd)} revoked={revoked}";
 internal string? AdmissionToken=>!revoked&&claimPath!=null?token:null;
 internal bool OwnsCurrent()=>!revoked&&claimPath!=null&&IsHandleCreated&&Handle.ToInt64()==hwnd&&IsWindow(Handle)&&GetWindowThreadProcessId(Handle,out uint pid)!=0&&pid==Environment.ProcessId&&GetParent(Handle)!=0;
 internal string? ClaimPath=>claimPath;
 internal string? StatePath=>statePath;
 internal HostedViewerSurface(){SetStyle(ControlStyles.Selectable,true);TabStop=false;Dock=DockStyle.Fill;Visible=false;AccessibleName="Native hosted video surface";Resize+=(_,_)=>PublishState();VisibleChanged+=(_,_)=>PublishState();}
 static void WriteAtomic<T>(string path,T row,bool replace) {
  string tmp=path+"."+Guid.NewGuid().ToString("N")+".pending";
  using(var f=new FileStream(tmp,FileMode.CreateNew,FileAccess.Write,FileShare.None)){JsonSerializer.Serialize(f,row);f.Flush(true);}
  if(!replace){File.Move(tmp,path,false);return;}
  ReplaceOpenReceipt(tmp,path);
 }
 // FILE_RENAME_INFO / FileRenameInfoEx (22). POSIX replace preserves the
 // old reader handle and publishes the complete new receipt atomically.
 [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true)]
 static extern Microsoft.Win32.SafeHandles.SafeFileHandle CreateFileW(string name,uint access,uint share,nint security,uint disposition,uint flags,nint template);
 [DllImport("kernel32.dll",SetLastError=true)]
 static extern bool SetFileInformationByHandle(Microsoft.Win32.SafeHandles.SafeFileHandle file,int kind,nint info,uint bytes);
 static void ReplaceOpenReceipt(string tmp,string path){
  using var h=CreateFileW(tmp,0x00010000,7,0,3,0x00200000,0);
  if(h.IsInvalid)throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error(),"Open private receipt staging file");
  byte[] name=System.Text.Encoding.Unicode.GetBytes(Path.GetFullPath(path));
  int rootOffset=IntPtr.Size==8?8:4,lengthOffset=rootOffset+IntPtr.Size,nameOffset=lengthOffset+4;
  int size=nameOffset+name.Length+2;
  nint ptr=Marshal.AllocHGlobal(size);
  try{
   Marshal.Copy(new byte[size],0,ptr,size);Marshal.WriteInt32(ptr,3);Marshal.WriteInt32(ptr,lengthOffset,name.Length);
   Marshal.Copy(name,0,ptr+nameOffset,name.Length);
   if(!SetFileInformationByHandle(h,22,ptr,(uint)size))throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error(),"Publish private receipt atomically");
  }finally{Marshal.FreeHGlobal(ptr);}
 }
 internal void Prepare(string metadata) {
  if(claimPath!=null||revoked||!Path.IsPathFullyQualified(metadata)||!Directory.Exists(metadata))throw new InvalidOperationException("Hosted surface scope invalid");
  var id=Handle;if(!IsWindow(id)||GetWindowThreadProcessId(id,out uint pid)==0||pid!=Environment.ProcessId||GetParent(id)==0)throw new InvalidOperationException("Native surface owner invalid");
  string root=Path.Combine(metadata,"host-surface");if(Directory.Exists(root)||File.Exists(root))throw new InvalidOperationException("Hosted claim already exists");Directory.CreateDirectory(root);
  hwnd=id.ToInt64();claimPath=Path.Combine(root,"claim.json");statePath=Path.Combine(root,"state.json");
  WriteAtomic(claimPath,new HostedClaim(1,Environment.ProcessId,hwnd,token),false);PublishState();
 }
 internal void SetWorkspaceSelected(bool selected){workspaceSelected=selected;PublishState();}
 internal void SetViewerSelected(bool selected){viewerSelected=selected;PublishState();}
 internal void SetRequested(bool active){if(revoked&&active)throw new InvalidOperationException("Revoked hosted surface");requested=active;Visible=active;PublishState();}
 internal void PublishState(){
  if(statePath==null)return;
  bool owns=IsHandleCreated&&Handle.ToInt64()==hwnd&&IsWindow(Handle)&&GetWindowThreadProcessId(Handle,out uint pid)!=0&&pid==Environment.ProcessId&&GetParent(Handle)!=0;
  int w=0,h=0;if(owns&&GetClientRect(Handle,out RECT r)){w=Math.Max(0,r.R-r.L);h=Math.Max(0,r.B-r.T);}
  bool active=!revoked&&requested&&workspaceSelected&&viewerSelected&&Visible&&owns&&w>0&&h>0;
  if(!owns)revoked=true;
  if(lastState!=null&&lastState.Width==w&&lastState.Height==h&&lastState.Active==active&&lastState.Revoked==revoked)return;
  EndInputFocus();
  var state=new HostedState(1,token,hwnd,++sequence,w,h,active,revoked);
  WriteAtomic(statePath,state,File.Exists(statePath));lastState=state;
 }
 internal void Revoke(){if(revoked)return;revoked=true;requested=false;PublishState();Visible=false;}
 protected override void Dispose(bool disposing){if(disposing){DetachInput();Revoke();}base.Dispose(disposing);}
}

