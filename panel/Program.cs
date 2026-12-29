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
 await Wait(()=>pipe.Connected,child);panel.AttachInput(pipe);
 // Hidden native control: actual production Focused is false; generated
 // focus and dispatch seams compiled only for this fixture (no real focus).
 panel.FixtureDispatch(0x100,0x10,42<<16);
 await Task.Delay(100);if(File.Exists(Path.Combine(root,"first-input")))throw new Exception("Unfocused native input forwarded");
 panel.FixtureFocus(true);
 panel.FixtureDispatch(0x100,0x10,42<<16);
 panel.FixtureDispatch(0x201,1,(180<<16)|320);
 panel.FixtureDispatch(0x104,0x12,56<<16);
 panel.FixtureDispatch(0x100,0x09,15<<16);
 panel.FixtureDispatch(0x105,0x12,unchecked((int)0xc0380000));

 await Wait(()=>File.Exists(Path.Combine(root,"first-input")),child);
 panel.SetWorkspaceSelected(false);await Wait(()=>File.Exists(Path.Combine(root,"released")),child);
 panel.FixtureFocus(false);
 panel.FixtureDispatch(0x100,0x41,30<<16);
 form.ClientSize=new System.Drawing.Size(320,200);panel.SetWorkspaceSelected(true);await Wait(()=>File.Exists(Path.Combine(root,"resumed")),child);
 panel.FixtureFocus(true);
 panel.FixtureDispatch(0x200,0,(100<<16)|160);
 await Wait(()=>File.Exists(Path.Combine(root,"resumed-input")),child);panel.Revoke();pipe.Close();await child.WaitForExitAsync();
 if(child.ExitCode!=0)throw new Exception("Producer failed");
 File.WriteAllText(Path.Combine(root,"host-pass"),"PASS actual native panel WndProc generated focused dispatch, unfocused refusal, real HWND/WGPU/pipe, tab switch release and resized reactivation; no actual focus or input");result=0;
 }catch(Exception ex){File.WriteAllText(Path.Combine(root,"host-error"),ex.ToString());}
 finally{if(child?.HasExited==true){File.WriteAllText(Path.Combine(root,"child.stdout"),await stdout!);File.WriteAllText(Path.Combine(root,"child.stderr"),await stderr!);}pipe?.Dispose();identity?.Dispose();child?.Dispose();form.Close();}};
 Application.Run(form);return result;
 }
}
