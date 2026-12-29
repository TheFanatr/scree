using System.Text.Json;
using System.Windows.Forms;
static class HostedAdmissionWitness{
 sealed class HiddenForm:Form{protected override bool ShowWithoutActivation=>true;protected override CreateParams CreateParams{get{var p=base.CreateParams;p.ExStyle|=0x08000000;return p;}}}
 static T Read<T>(string path)=>JsonSerializer.Deserialize<T>(File.ReadAllText(path))??throw new Exception("receipt missing");
 static string Line(int generation,string kind,string target="-")=>$"iShareScreen native-viewer 1 {generation} {kind} {target}";
 internal static int Run(){
 Application.SetHighDpiMode(HighDpiMode.PerMonitorV2);Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
 using var form=new HiddenForm{ShowInTaskbar=false,Opacity=0,ClientSize=new Size(820,640)};var tab=new TabControl{Dock=DockStyle.Fill};var aPage=new TabPage("A");var bPage=new TabPage("B");tab.TabPages.Add(aPage);tab.TabPages.Add(bPage);form.Controls.Add(tab);var a=new PreviewWorkspace(form,1,true);var b=new PreviewWorkspace(form,2,true);aPage.Controls.Add(a);bPage.Controls.Add(b);
 void Sync(){if(tab.SelectedTab==aPage){b.SetWorkspaceSelected(false);a.SetWorkspaceSelected(true);}else if(tab.SelectedTab==bPage){a.SetWorkspaceSelected(false);b.SetWorkspaceSelected(true);}else{a.SetWorkspaceSelected(false);b.SetWorkspaceSelected(false);}}tab.SelectedIndexChanged+=(_,_)=>Sync();Sync();string root=Path.Combine(Environment.CurrentDirectory,"generated-hosted-admission-"+Guid.NewGuid().ToString("N"));Directory.CreateDirectory(root);int result=1;
 form.Shown+=async(_,_)=>{try{await Task.Delay(80);Sync();var ma=Directory.CreateDirectory(Path.Combine(root,"metadata-a")).FullName;var mb=Directory.CreateDirectory(Path.Combine(root,"metadata-b")).FullName;var ea=a.FixtureHostedStartInfo(Path.Combine(root,"state-a"),ma);var eb=b.FixtureHostedStartInfo(Path.Combine(root,"state-b"),mb);string sa=ea.Environment["ISS_HOST_SURFACE_STATE"]!,sb=eb.Environment["ISS_HOST_SURFACE_STATE"]!;var ac=Read<HostedClaim>(ea.Environment["ISS_HOST_SURFACE_CLAIM"]!);var bc=Read<HostedClaim>(eb.Environment["ISS_HOST_SURFACE_CLAIM"]!);a.FixtureAttachHostedAdmission(new Uri("http://127.0.0.1:65401/"));b.FixtureAttachHostedAdmission(new Uri("http://127.0.0.1:65402/"));
 bool A(int g,string kind,string tok="-")=>a.AcceptFixtureNotice(Line(g,kind,tok),ma);bool B(int g,string kind,string tok="-")=>b.AcceptFixtureNotice(Line(g,kind,tok),mb);
 if(A(1,"hosted-ready",ac.Token)||!A(1,"pending")||A(1,"hosted-pending",bc.Token)||A(1,"hosted-ready",ac.Token)||!A(1,"hosted-pending",ac.Token))throw new Exception("pending admission");
 await Task.Delay(100);var first=a.FixtureHostedNoticeState();if(first.State!="hosted-pending"||!first.Overlay||!first.Status.Contains("not verified")||!Read<HostedState>(sa).Active||Read<HostedState>(sb).Active)throw new Exception($"pending A state={first} geometry={Read<HostedState>(sa)}");if(A(1,"external")||A(1,"ready","http://127.0.0.1:65411/")||A(2,"hosted-ready",ac.Token)||!A(1,"hosted-ready",ac.Token)||A(1,"hosted-ready",ac.Token))throw new Exception("ready admission");
 var ready=a.FixtureHostedNoticeState();if(ready.State!="hosted-ready"||ready.Overlay||!ready.Status.Contains("first frame"))throw new Exception("ready visual state");
 if(!B(1,"pending")||!B(1,"hosted-pending",bc.Token)||!B(1,"hosted-ready",bc.Token)||Read<HostedState>(sb).Active)throw new Exception("background B readiness or isolation");
 tab.SelectedTab=bPage;await Task.Delay(80);if(Read<HostedState>(sa).Active||!Read<HostedState>(sb).Active)throw new Exception($"workspace switch A={Read<HostedState>(sa)} {a.FixtureHostedDebug()} B={Read<HostedState>(sb)} {b.FixtureHostedDebug()}");
 if(!A(1,"clear")||A(1,"hosted-ready",ac.Token)||a.FixtureHostedNoticeState().State!="clear"||!Read<HostedState>(sb).Active)throw new Exception("scoped clear");
 if(!A(2,"pending")||A(1,"hosted-pending",ac.Token)||!A(2,"external"))throw new Exception("ordinary external fallback");
 File.WriteAllText(Path.Combine(root,"result.txt"),"PASS actual two-workspace native host notice admission, exact tokens/generation, pending overlay vs ready, background inactive, selection/clear isolated, ordinary external fallback; no renderer or remote connection.");result=0;
 }catch(Exception e){File.WriteAllText(Path.Combine(root,"error.txt"),e.ToString());}finally{form.Close();}};Application.Run(form);return result;
 }
}
