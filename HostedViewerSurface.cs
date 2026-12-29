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
 internal string DebugState=>$"requested={requested} workspace={workspaceSelected} viewer={viewerSelected} visible={Visible} owned={(IsHandleCreated&&Handle.ToInt64()==hwnd)} revoked={revoked}";
 internal string? AdmissionToken=>!revoked&&claimPath!=null?token:null;
 internal bool OwnsCurrent()=>!revoked&&claimPath!=null&&IsHandleCreated&&Handle.ToInt64()==hwnd&&IsWindow(Handle)&&GetWindowThreadProcessId(Handle,out uint pid)!=0&&pid==Environment.ProcessId&&GetParent(Handle)!=0;
 internal string? ClaimPath=>claimPath;
 internal string? StatePath=>statePath;
 internal HostedViewerSurface(){Dock=DockStyle.Fill;Visible=false;AccessibleName="Native hosted video surface";Resize+=(_,_)=>PublishState();VisibleChanged+=(_,_)=>PublishState();}
 static void WriteAtomic<T>(string path,T row,bool replace) {
  string tmp=path+"."+Guid.NewGuid().ToString("N")+".pending";
  using(var f=new FileStream(tmp,FileMode.CreateNew,FileAccess.Write,FileShare.None)){JsonSerializer.Serialize(f,row);f.Flush(true);}
  File.Move(tmp,path,replace);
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
  var state=new HostedState(1,token,hwnd,++sequence,w,h,active,revoked);
  WriteAtomic(statePath,state,File.Exists(statePath));
 }
 internal void Revoke(){if(revoked)return;revoked=true;requested=false;PublishState();Visible=false;}
 protected override void Dispose(bool disposing){if(disposing)Revoke();base.Dispose(disposing);}
}
