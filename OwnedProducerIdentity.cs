using System.Diagnostics;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;
sealed class OwnedProducerIdentity:IDisposable{
 [StructLayout(LayoutKind.Sequential)] struct BasicInfo{public nint Reserved1,Peb,Reserved2A,Reserved2B,Unique,Parent;}
 [DllImport("kernel32.dll",SetLastError=true)]static extern SafeProcessHandle OpenProcess(uint access,bool inherit,uint pid);
 [DllImport("ntdll.dll")]static extern int NtQueryInformationProcess(SafeProcessHandle h,int kind,out BasicInfo b,int length,out int returned);
 [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true)]static extern bool QueryFullProcessImageName(SafeProcessHandle h,uint flags,System.Text.StringBuilder name,ref uint length);
 [DllImport("kernel32.dll",SetLastError=true)]static extern bool GetProcessTimes(SafeProcessHandle h,out long created,out long exited,out long kernel,out long user);
 [DllImport("kernel32.dll",SetLastError=true)]static extern uint WaitForSingleObject(SafeProcessHandle h,uint ms);
 [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true)]static extern uint GetFinalPathNameByHandle(SafeFileHandle h,System.Text.StringBuilder name,uint length,uint flags);
 readonly List<SafeProcessHandle> handles;readonly long born;readonly uint id;
 OwnedProducerIdentity(List<SafeProcessHandle> hs,uint pid,long created){handles=hs;id=pid;born=created;}
 static string Canonical(string p){using var f=File.OpenHandle(p,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete);var b=new System.Text.StringBuilder(32768);uint n=GetFinalPathNameByHandle(f,b,(uint)b.Capacity,0);if(n==0||n>=b.Capacity)throw new InvalidOperationException("Image path refused");string s=b.ToString();if(s.StartsWith(@"\\?\",StringComparison.Ordinal))s=s.Substring(4);return Path.GetFullPath(s);}
 static string Image(SafeProcessHandle h){var b=new System.Text.StringBuilder(32768);uint n=(uint)b.Capacity;if(!QueryFullProcessImageName(h,0,b,ref n))throw new InvalidOperationException("Process image refused");return Path.GetFullPath(b.ToString());}
 internal static OwnedProducerIdentity Bind(Process backend,uint producer,string expectedImage){
  if(producer==0||backend.HasExited||producer==(uint)backend.Id)throw new InvalidOperationException("Producer distinct/current scope refused");
  string expected=Canonical(expectedImage);long rootBorn=backend.StartTime.ToUniversalTime().ToFileTimeUtc();
  var hs=new List<SafeProcessHandle>();long childBorn=long.MaxValue,firstBorn=0;uint pid=producer;
  try{
   for(int hop=0;hop<=4;hop++){
    var h=OpenProcess(0x00101400,false,pid);if(h.IsInvalid){h.Dispose();throw new InvalidOperationException("Producer process unavailable");}hs.Add(h);
    if(WaitForSingleObject(h,0)!=258||!GetProcessTimes(h,out long created,out _,out _,out _)||created<rootBorn||created>childBorn||!string.Equals(Image(h),expected,StringComparison.OrdinalIgnoreCase)||NtQueryInformationProcess(h,0,out var row,Marshal.SizeOf<BasicInfo>(),out _)!=0||row.Unique.ToInt64()!=pid)throw new InvalidOperationException("Producer identity/image/chronology refused");
    if(hop==0)firstBorn=created;
    if(pid==(uint)backend.Id){if(created!=rootBorn)throw new InvalidOperationException("Backend generation changed");return new(hs,producer,firstBorn);}
    childBorn=created;long parent=row.Parent.ToInt64();if(parent<=0||parent>uint.MaxValue||parent==pid)throw new InvalidOperationException("Unrelated producer");pid=checked((uint)parent);
   }
   throw new InvalidOperationException("Producer outside bounded backend lineage");
  }catch{foreach(var h in hs)h.Dispose();throw;}
 }
 internal bool Matches(uint pid)=>pid==id&&handles.Count>0&&handles.All(h=>!h.IsInvalid&&!h.IsClosed&&WaitForSingleObject(h,0)==258)&&GetProcessTimes(handles[0],out long t,out _,out _,out _)&&t==born;
 public void Dispose(){foreach(var h in handles)h.Dispose();}
}
