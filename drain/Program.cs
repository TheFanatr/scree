using System.Diagnostics;
using System.Windows.Forms;
using System.Text.Json;
sealed class Hidden:Form{protected override bool ShowWithoutActivation=>true;protected override CreateParams CreateParams{get{var p=base.CreateParams;p.ExStyle|=0x08000000;return p;}}}
static class Program {
 static async Task Wait(Func<bool> f,Process child){for(int i=0;i<400;i++){if(f())return;if(child.HasExited)throw new Exception("Producer exited early");await Task.Delay(25);}throw new TimeoutException("Native input/render receipt wait");}
 static long Seq(HostedViewerSurface p){using var f=new FileStream(p.StatePath!,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete);using var j=JsonDocument.Parse(f);return j.RootElement.GetProperty("Sequence").GetInt64();}
 [STAThread] static int Main(string[] args){
 if(args.Length!=4||args[0]!="--generated-hosted-drain"||Directory.Exists(args[3]))return 2;
 string root=args[3];Directory.CreateDirectory(root);
 Application.SetHighDpiMode(HighDpiMode.PerMonitorV2);Application.EnableVisualStyles();
 using var form=new Hidden{ShowInTaskbar=false,Opacity=0,ClientSize=new System.Drawing.Size(640,360)};
 var panel=new HostedViewerSurface();form.Controls.Add(panel);int result=1;
 form.Shown+=async(_,_)=>{Process? child=null;Task<string>? stdout=null,stderr=null;OwnedInputPipe? pipe=null;GeneratedProducerIdentity? identity=null;try{
 panel.Prepare(root);panel.SetWorkspaceSelected(true);panel.SetViewerSelected(true);panel.SetRequested(true);
 var psi=new ProcessStartInfo(args[1]){WorkingDirectory=root,UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true};
 psi.ArgumentList.Add(args[2]);psi.ArgumentList.Add(root);psi.Environment["PYTHONDONTWRITEBYTECODE"]="1";psi.Environment["ISS_NATIVE_WORKSPACE"]="1";psi.Environment["ISS_PRESENTATION_TRACE_DIR"]=root;psi.Environment["ISS_HOST_SURFACE_CLAIM"]=panel.ClaimPath!;psi.Environment["ISS_HOST_SURFACE_STATE"]=panel.StatePath!;psi.Environment["ISS_HOSTED_VIEWER_NONCE"]="0123456789abcdef0123456789abcdef";psi.Environment["ISS_HOSTED_VIEWER_GENERATION"]="1";
 child=Process.Start(psi)!;stdout=child.StandardOutput.ReadToEndAsync();stderr=child.StandardError.ReadToEndAsync();
 await Wait(()=>File.Exists(Path.Combine(root,"producer")),child);
 using var doc=JsonDocument.Parse(File.ReadAllText(Path.Combine(root,"producer")));uint pid=doc.RootElement.GetProperty("pid").GetUInt32();if(doc.RootElement.GetProperty("token").GetString()!=panel.AdmissionToken)throw new Exception("Token refused");
 identity=GeneratedProducerIdentity.Bind(child,checked((int)pid),args[1]);
 pipe=new OwnedInputPipe(panel.AdmissionToken!,1,client=>identity.Matches(checked((int)client)));
 await Wait(()=>pipe.Connected,child);long seq=Seq(panel);
 if(!pipe.TryPost(1,seq,"focus")||!pipe.TryPost(1,seq,"key",0x10,42,1,0)||!pipe.TryPost(1,seq,"button",320,180,1,1)||!pipe.TryPost(1,seq,"key",0x12,56,1,0)||!pipe.TryPost(1,seq,"key",0x09,15,1,0)||!pipe.TryPost(1,seq,"key",0x12,56,0,0))throw new Exception("Input post refused");
 await Wait(()=>File.Exists(Path.Combine(root,"first-input")),child);
 panel.SetWorkspaceSelected(false);await Wait(()=>File.Exists(Path.Combine(root,"released")),child);
 if(!pipe.TryPost(1,seq,"blur"))throw new Exception("Blur post refused");
 form.ClientSize=new System.Drawing.Size(320,200);panel.SetWorkspaceSelected(true);await Wait(()=>File.Exists(Path.Combine(root,"resumed")),child);seq=Seq(panel);
 if(!pipe.TryPost(2,seq,"focus")||!pipe.TryPost(2,seq,"move",160,100))throw new Exception("Resume input refused");
 await Wait(()=>File.Exists(Path.Combine(root,"resumed-input")),child);panel.Revoke();pipe.Close();await child.WaitForExitAsync();
 if(child.ExitCode!=0)throw new Exception("Producer failed");
 File.WriteAllText(Path.Combine(root,"host-pass"),"PASS actual host HWND + WGPU + generated owner-only pipe input, tab switch releases, retained resize and exact reactivation, no actual input");result=0;
 }catch(Exception ex){File.WriteAllText(Path.Combine(root,"host-error"),ex.ToString());}
 finally{if(child?.HasExited==true){File.WriteAllText(Path.Combine(root,"child.stdout"),await stdout!);File.WriteAllText(Path.Combine(root,"child.stderr"),await stderr!);}pipe?.Dispose();identity?.Dispose();child?.Dispose();form.Close();}};
 Application.Run(form);return result;
 }
}
