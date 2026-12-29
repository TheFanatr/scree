using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text.Json;
using System.Security.Cryptography;
using System.Windows.Forms;
record SurfaceClaim(int HostPid,long Window,string Token,int Generation,int Width,int Height);
internal sealed class NativeViewerSurface:Panel {
 [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(nint handle,out uint pid);
 [DllImport("user32.dll")] static extern nint GetParent(nint handle);
 [DllImport("user32.dll")] static extern bool IsWindow(nint handle);
 [DllImport("user32.dll")] static extern bool GetClientRect(nint handle,out RECT rect);
 [StructLayout(LayoutKind.Sequential)] struct RECT { public int L,T,R,B; }
 internal readonly string Token=Convert.ToHexString(RandomNumberGenerator.GetBytes(16)).ToLowerInvariant();
 internal SurfaceClaim Claim(int generation){if(!IsHandleCreated||!IsWindow(Handle)||GetWindowThreadProcessId(Handle,out uint pid)==0||pid!=Environment.ProcessId||GetParent(Handle)==0||!GetClientRect(Handle,out RECT r)||r.R<=r.L||r.B<=r.T||generation<=0)throw new InvalidOperationException("Host surface unavailable");return new((int)pid,Handle.ToInt64(),Token,generation,r.R-r.L,r.B-r.T);}
 internal bool Owns(SurfaceClaim claim)=>Claim(claim.Generation)==claim;
}
internal sealed class GeneratedHostForm:Form { protected override bool ShowWithoutActivation=>true; protected override CreateParams CreateParams {get {var p=base.CreateParams;p.ExStyle|=0x08000000;return p;}} }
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
static class Program {
 static void Atomic(string path,string json){var temp=path+".tmp";File.WriteAllText(temp,json);File.Move(temp,path,true);}
 static async Task<JsonElement> Wait(string path,Process child){for(int i=0;i<200;i++){if(File.Exists(path)){using var doc=JsonDocument.Parse(File.ReadAllText(path));return doc.RootElement.Clone();}if(child.HasExited)throw new Exception("Generated child exited before receipt");await Task.Delay(50);}throw new TimeoutException("Generated child receipt timeout");}
 static void Match(JsonElement r,SurfaceClaim c,GeneratedProducerIdentity identity){if(r.GetProperty("token").GetString()!=c.Token||r.GetProperty("generation").GetInt32()!=c.Generation||r.GetProperty("window").GetInt64()!=c.Window||r.GetProperty("owner_pid").GetInt32()!=c.HostPid||!identity.Matches(r.GetProperty("producer_pid").GetInt32())||r.GetProperty("width").GetInt32()!=c.Width||r.GetProperty("height").GetInt32()!=c.Height||r.GetProperty("present_submitted").GetBoolean()!=true)throw new Exception("Surface receipt mismatch");}
 [STAThread] static int Main(string[] args){if(args.Length!=4||args[0]!="--generated-hosted-surface")return 2;string python=args[1],script=args[2],dir=args[3];if(!Path.IsPathFullyQualified(python)||!Path.IsPathFullyQualified(script)||!Path.IsPathFullyQualified(dir)||Directory.Exists(dir))return 3;Directory.CreateDirectory(dir);
 Application.SetHighDpiMode(HighDpiMode.PerMonitorV2);Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);using var form=new GeneratedHostForm{Text="Generated iSS owned native surface",ShowInTaskbar=false,Opacity=0,ClientSize=new System.Drawing.Size(640,360)};var panel=new NativeViewerSurface{Dock=DockStyle.Fill};form.Controls.Add(panel);int result=1;Process? child=null;GeneratedProducerIdentity? producer=null;Task<string>? stdout=null,stderr=null;
 form.Shown+=async(_,_)=>{try{await Task.Delay(100);var first=panel.Claim(1);Atomic(Path.Combine(dir,"claim.json"),JsonSerializer.Serialize(first));var psi=new ProcessStartInfo(python){WorkingDirectory=dir,UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true};psi.ArgumentList.Add(script);psi.ArgumentList.Add("--generated-host-surface");psi.ArgumentList.Add(dir);psi.Environment["PYTHONDONTWRITEBYTECODE"]="1";child=Process.Start(psi)??throw new Exception("Child start");stdout=child.StandardOutput.ReadToEndAsync();stderr=child.StandardError.ReadToEndAsync();var a=await Wait(Path.Combine(dir,"present-1.json"),child);producer=GeneratedProducerIdentity.Bind(child,a.GetProperty("producer_pid").GetInt32(),python);File.WriteAllText(Path.Combine(dir,"producer-lineage.json"),JsonSerializer.Serialize(new{Launcher=child.Id,Producer=producer.Pid,Parent=producer.ParentPid,Creation=producer.Started}));Match(a,first,producer);if(!panel.Owns(first))throw new Exception("Host lost ownership");form.ClientSize=new System.Drawing.Size(320,200);await Task.Delay(100);var second=panel.Claim(2);if(second.Window!=first.Window||second.Width==first.Width)throw new Exception("Resize identity mismatch");Atomic(Path.Combine(dir,"resize.json"),JsonSerializer.Serialize(second));var b=await Wait(Path.Combine(dir,"present-2.json"),child);Match(b,second,producer);if(!panel.Owns(second))throw new Exception("Host lost ownership after resize");await child.WaitForExitAsync();File.WriteAllText(Path.Combine(dir,"child.stdout"),await stdout);File.WriteAllText(Path.Combine(dir,"child.stderr"),await stderr);if(child.ExitCode!=0)throw new Exception("Child exit");File.WriteAllText(Path.Combine(dir,"host-result.txt"),"PASS actual native WinForms-owned HWND, scoped child WGPU submitted and presented twice at distinct physical sizes; host retained ownership, wrong PID refused; no SetParent, input, remote session, or screen scanout claim.");result=0;}catch(Exception e){File.WriteAllText(Path.Combine(dir,"host-error.txt"),e.ToString());}finally{if(child?.HasExited==true){File.WriteAllText(Path.Combine(dir,"child-exit.txt"),child.ExitCode.ToString());if(stdout!=null)File.WriteAllText(Path.Combine(dir,"child.stdout"),await stdout);if(stderr!=null)File.WriteAllText(Path.Combine(dir,"child.stderr"),await stderr);}form.Close();}};Application.Run(form);producer?.Dispose();child?.Dispose();return result;
 }
}
