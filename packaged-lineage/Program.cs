using System.Diagnostics;
using System.Security.Cryptography;
using System.Text.Json;
static class Program{
 static int Main(string[] args){
 if(args.Length!=4||args[0]!="--generated-packaged-lineage"||!Path.IsPathFullyQualified(args[1])||!Path.IsPathFullyQualified(args[3])||Directory.Exists(args[3])||!Path.GetFileName(args[3]).StartsWith("generated-hosted-lineage-",StringComparison.Ordinal))return 2;
 string image=args[1],root=args[3];using(var file=File.OpenRead(image)){if(Convert.ToHexString(SHA256.HashData(file))!=args[2])return 3;}
 Directory.CreateDirectory(root);Process? p=null;try{
  var start=new ProcessStartInfo(image){UseShellExecute=false,CreateNoWindow=true,WorkingDirectory=root};start.ArgumentList.Add("--generated-hosted-lineage-parent");start.ArgumentList.Add(root);p=Process.Start(start)!;
  string target=Path.Combine(root,"leaf.json");for(int i=0;i<200&&!File.Exists(target)&&!p.HasExited;i++)Thread.Sleep(50);
  if(p.HasExited||!File.Exists(target))throw new Exception("Packaged lineage fixture absent");
  using var doc=JsonDocument.Parse(File.ReadAllText(target));uint leaf=doc.RootElement.GetProperty("pid").GetUInt32();
  using var identity=OwnedProducerIdentity.Bind(p,leaf,image);if(!identity.Matches(leaf)||identity.Matches((uint)p.Id))throw new Exception("Packaged exact identity mismatch");
  File.WriteAllText(Path.Combine(root,"stop"),"stop");
  if(!p.WaitForExit(20000)||p.ExitCode!=0||identity.Matches(leaf))throw new Exception("Packaged fixture exit refused");
  File.WriteAllText(Path.Combine(root,"result.txt"),"PASS exact pinned onefile native image ancestry and renderer PID, live owner and exited refusal, no remote session");return 0;
 }catch(Exception e){File.WriteAllText(Path.Combine(root,"error.txt"),e.ToString());return 1;}finally{if(!File.Exists(Path.Combine(root,"stop")))File.WriteAllText(Path.Combine(root,"stop"),"stop");p?.Dispose();}
 }
}
