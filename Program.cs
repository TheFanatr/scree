using System.Diagnostics;
using System.Security.Cryptography;
static class Program{
 static async Task Wait(Func<bool> f,Process p){for(int i=0;i<400;i++){if(f())return;if(p.HasExited)throw new Exception("Generated client exited early");await Task.Delay(25);}throw new TimeoutException("Generated pipe wait");}
 static async Task<int> Main(string[] args){
 if(args.Length!=4||!(args[0]=="--generated-input-pipe"||args[0]=="--generated-input-pipe-wrong-owner"||args[0]=="--generated-input-pipe-wrong-client")||Directory.Exists(args[3]))return 2;
 string python=args[1],root=args[3];Directory.CreateDirectory(root);string token=Convert.ToHexString(RandomNumberGenerator.GetBytes(16)).ToLowerInvariant();
 bool wrongOwner=args[0].EndsWith("wrong-owner"),wrongClient=args[0].EndsWith("wrong-client");Process? launcher=null;GeneratedProducerIdentity? owner=null;Task<string>? stdout=null,stderr=null;
 using var pipe=new OwnedInputPipe(token,7,pid=>{if(wrongClient)return false;try{owner=GeneratedProducerIdentity.Bind(launcher!,checked((int)pid),python);return true;}catch(Exception ex){File.WriteAllText(Path.Combine(root,"admission-error"),ex.ToString());return false;}});
 try{
 var psi=new ProcessStartInfo(python){WorkingDirectory=root,UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true};foreach(string a in new[]{args[2],root,token,(wrongOwner?Environment.ProcessId+1:Environment.ProcessId).ToString(),args[0]})psi.ArgumentList.Add(a);
 psi.Environment["PYTHONDONTWRITEBYTECODE"]="1";launcher=Process.Start(psi)!;stdout=launcher.StandardOutput.ReadToEndAsync();stderr=launcher.StandardError.ReadToEndAsync();
 if(wrongOwner||wrongClient){await launcher.WaitForExitAsync();if(launcher.ExitCode!=0)throw new Exception("Negative client failed");File.WriteAllText(Path.Combine(root,"host-result"),"PASS negative exact pipe owner/client refusal, zero rows posted");return 0;} await Wait(()=>pipe.Connected,launcher);
 if(!pipe.TryPost(1,9,"focus")||!pipe.TryPost(1,9,"key",0x10,42,1,0)||!pipe.TryPost(1,9,"button",320,180,1,1)||!pipe.TryPost(1,9,"key",0x12,56,1,0)||!pipe.TryPost(1,9,"key",0x09,15,1,0)||!pipe.TryPost(1,9,"key",0x12,56,0,0))throw new Exception("Post refused");
 await Wait(()=>File.Exists(Path.Combine(root,"received")),launcher);
 pipe.Close();await launcher.WaitForExitAsync();
 File.WriteAllText(Path.Combine(root,"child.stdout"),await stdout);File.WriteAllText(Path.Combine(root,"child.stderr"),await stderr);
 if(launcher.ExitCode!=0)throw new Exception("Client refused");
 File.WriteAllText(Path.Combine(root,"host-result"),"PASS exact user-only server and process-lineage admitted generated client, six ordered rows, EOF, no actual input");return 0;
 }catch(Exception e){File.WriteAllText(Path.Combine(root,"host-error"),e.ToString());return 1;}finally{if(launcher?.HasExited==true){File.WriteAllText(Path.Combine(root,"child.stdout"),await stdout!);File.WriteAllText(Path.Combine(root,"child.stderr"),await stderr!);}owner?.Dispose();launcher?.Dispose();}
 }
}


