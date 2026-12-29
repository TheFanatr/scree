using System.Diagnostics;
using System.Windows.Forms;
using System.Text.Json;
sealed class Hidden:Form{protected override bool ShowWithoutActivation=>true;protected override CreateParams CreateParams{get{var p=base.CreateParams;p.ExStyle|=0x08000000;return p;}}}
static class Program {
static async Task Wait(string p,Process child){for(int i=0;i<200;i++){if(File.Exists(p))return;if(child.HasExited)throw new Exception("Producer exited early");await Task.Delay(50);}throw new TimeoutException(p);}
[STAThread] static int Main(string[] args){
if(args.Length!=4||args[0]!="--generated-renderer"||Directory.Exists(args[3]))return 2;
string root=args[3];Directory.CreateDirectory(root);
Application.SetHighDpiMode(HighDpiMode.PerMonitorV2);Application.EnableVisualStyles();
using var form=new Hidden{ShowInTaskbar=false,Opacity=0,ClientSize=new System.Drawing.Size(640,360)};
var panel=new HostedViewerSurface();form.Controls.Add(panel);int result=1;
form.Shown+=async(_,_)=>{Process? child=null;Task<string>? stdout=null,stderr=null;try{
panel.Prepare(root);panel.SetWorkspaceSelected(true);panel.SetViewerSelected(true);panel.SetRequested(true);
var psi=new ProcessStartInfo(args[1]){WorkingDirectory=root,UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true};
psi.ArgumentList.Add(args[2]);psi.ArgumentList.Add(root);psi.Environment["PYTHONDONTWRITEBYTECODE"]="1";psi.Environment["ISS_NATIVE_WORKSPACE"]="1";psi.Environment["ISS_PRESENTATION_TRACE_DIR"]=root;psi.Environment["ISS_HOST_SURFACE_CLAIM"]=panel.ClaimPath!;psi.Environment["ISS_HOST_SURFACE_STATE"]=panel.StatePath!;psi.Environment["ISS_HOSTED_VIEWER_NONCE"]="0123456789abcdef0123456789abcdef";psi.Environment["ISS_HOSTED_VIEWER_GENERATION"]="1";
child=Process.Start(psi)!;stdout=child.StandardOutput.ReadToEndAsync();stderr=child.StandardError.ReadToEndAsync();
await Wait(Path.Combine(root,"draw-begun"),child);
panel.SetWorkspaceSelected(false);await Wait(Path.Combine(root,"stale-refused"),child);for(int i=0;i<100;i++){panel.PublishState();await Task.Delay(1);}File.WriteAllText(Path.Combine(root,"stress-done"),"100 replacements");await Wait(Path.Combine(root,"stress-read"),child);
form.ClientSize=new System.Drawing.Size(320,200);panel.SetWorkspaceSelected(true);await Wait(Path.Combine(root,"resumed"),child);
if(!panel.OwnsCurrent())throw new Exception("Owner changed");
panel.Revoke();await child.WaitForExitAsync();
if(child.ExitCode!=0)throw new Exception("Producer failed");
File.WriteAllText(Path.Combine(root,"host-pass"),"PASS native host transitioned during actual draw; stale refusal, shared receipt replacements, retained resize, revoke");result=0;
}catch(Exception ex){File.WriteAllText(Path.Combine(root,"host-error"),ex.ToString());}
finally{if(child?.HasExited==true){File.WriteAllText(Path.Combine(root,"child.stdout"),await stdout!);File.WriteAllText(Path.Combine(root,"child.stderr"),await stderr!);}child?.Dispose();form.Close();}};
Application.Run(form);return result;}
}

