using System.Diagnostics;
using System.Runtime.InteropServices;
internal sealed class GeneratedProducerIdentity:IDisposable {
 [StructLayout(LayoutKind.Sequential)] struct BasicInfo {public nint Reserved1,Peb,Reserved2A,Reserved2B,Unique,Parent;}
 [DllImport("kernel32.dll",SetLastError=true)] static extern Microsoft.Win32.SafeHandles.SafeProcessHandle OpenProcess(uint access,bool inherit,uint pid);
 [DllImport("ntdll.dll")] static extern int NtQueryInformationProcess(Microsoft.Win32.SafeHandles.SafeProcessHandle h,int kind,out BasicInfo b,int length,out int returned);
 [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true)] static extern bool QueryFullProcessImageName(Microsoft.Win32.SafeHandles.SafeProcessHandle h,uint flags,System.Text.StringBuilder name,ref uint length);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool GetProcessTimes(Microsoft.Win32.SafeHandles.SafeProcessHandle h,out long created,out long exited,out long kernel,out long user);
 [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true)] static extern uint GetFinalPathNameByHandle(Microsoft.Win32.SafeHandles.SafeFileHandle h,System.Text.StringBuilder name,uint length,uint flags);
 static string CanonicalLocalImage(string path){using var f=File.OpenHandle(path,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete);var b=new System.Text.StringBuilder(32768);uint n=GetFinalPathNameByHandle(f,b,(uint)b.Capacity,0);if(n==0||n>=b.Capacity)throw new Exception("Expected image canonicalization refused");string result=b.ToString();if(result.StartsWith(@"\\?\",StringComparison.Ordinal))result=result.Substring(4);return Path.GetFullPath(result);}
 readonly Microsoft.Win32.SafeHandles.SafeProcessHandle held; internal readonly int Pid;internal readonly int ParentPid;internal readonly long Started;
 GeneratedProducerIdentity(Microsoft.Win32.SafeHandles.SafeProcessHandle h,int pid,int parent,long started){held=h;Pid=pid;ParentPid=parent;Started=started;}
 internal static GeneratedProducerIdentity Bind(Process launcher,int pid,string expectedPython){
  if(pid<=0||launcher.HasExited)throw new Exception("Launcher/producer not live");var expected=Path.GetFullPath(expectedPython);var launcherStart=launcher.StartTime.ToUniversalTime().ToFileTimeUtc();
  var scope=Path.GetDirectoryName(Path.GetDirectoryName(expected)!)!;var cfg=Path.Combine(scope,"pyvenv.cfg");string baseExe=expected;if(File.Exists(cfg)){var home=File.ReadLines(cfg).Single(l=>l.StartsWith("home = ",StringComparison.Ordinal)).Substring(7);baseExe=Path.GetFullPath(Path.Combine(home,"python.exe"));}
  var h=OpenProcess(0x00101400,false,(uint)pid);if(h.IsInvalid){h.Dispose();throw new Exception("Generated producer handle refused");}try{
   if(NtQueryInformationProcess(h,0,out var info,Marshal.SizeOf<BasicInfo>(),out _)!=0||info.Unique.ToInt64()!=pid)throw new Exception("Producer identity refused");
   int parent=checked((int)info.Parent.ToInt64());if(pid!=launcher.Id&&parent!=launcher.Id)throw new Exception("Unrelated producer refused");
   if(!GetProcessTimes(h,out long created,out _,out _,out _)||created<launcherStart)throw new Exception("Producer creation time refused");
   var path=new System.Text.StringBuilder(32768);uint n=(uint)path.Capacity;if(!QueryFullProcessImageName(h,0,path,ref n)||!string.Equals(Path.GetFullPath(path.ToString()),CanonicalLocalImage(pid==launcher.Id?expected:baseExe),StringComparison.OrdinalIgnoreCase))throw new Exception("Producer image refused");
   return new(h,pid,parent,created);
  }catch{h.Dispose();throw;}
 }
 internal bool Matches(int pid)=>pid==Pid&&!held.IsInvalid&&GetProcessTimes(held,out long created,out _,out _,out _)&&created==Started;
 public void Dispose()=>held.Dispose();
}

