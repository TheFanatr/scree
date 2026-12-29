// SPDX-License-Identifier: AGPL-3.0-or-later
using System;
using System.IO;
using System.Text.Json;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
static class Program {
 [STAThread] static int Main(string[] args){
  if(args.Length!=3||args[0]!="--generated-local-wt"||
     !ushort.TryParse(args[1],out var pa)||!ushort.TryParse(args[2],out var pb)||pa==0||pb==0||pa==pb)return 2;
  Application.SetHighDpiMode(HighDpiMode.PerMonitorV2);
  Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
  using var form=new Form{Text="Generated local WebTransport witness",Size=new System.Drawing.Size(830,670),ShowInTaskbar=false,Opacity=0};
  string root=Environment.CurrentDirectory;
  var tabs=new TabControl{Dock=DockStyle.Fill};form.Controls.Add(tabs);
  var panels=new LocalWorkspacePanel[2];var cores=new CoreWebView2[2];
  var ports=new[]{pa,pb};
  for(int i=0;i<2;i++){
   var admission=new OwnedViewerAdmission(new Uri($"http://127.0.0.1:{(ports[i]==65401?65402:65401)}/"));
   if(!admission.Apply("iShareScreen native-viewer 1 1 pending -")||!admission.Apply($"iShareScreen native-viewer 1 1 ready http://127.0.0.1:{ports[i]}/"))return 3;
   var panel=new LocalWorkspacePanel(admission.Endpoint!,Path.Combine(root,"generated-wt-profile-"+i),false,viewer:true);
   panels[i]=panel;var page=new TabPage("Generated "+(i+1));page.Controls.Add(panel);tabs.TabPages.Add(page);
  }
  int code=1;
  form.Shown+=async(_,_)=>{
   try{
    async Task<string> Wait(int i) {
     tabs.SelectedIndex=i;
     var v=panels[i].Controls.OfType<WebView2>().Single();
     for(int n=0;n<120&&v.CoreWebView2==null;n++)await Task.Delay(100);
     var c=v.CoreWebView2??throw new Exception("WebView missing "+i);cores[i]=c;
     for(int n=0;n<180;n++){
      var json=await c.ExecuteScriptAsync("document.getElementById('state')?.textContent||''");
      var state=JsonSerializer.Deserialize<string>(json)??"";
      if(state.StartsWith("FAIL:"))throw new Exception("Viewer "+i+" "+state);
      if(state=="PASS:"+ports[i])return state;
      await Task.Delay(100);
     }
     throw new Exception("Viewer "+i+" timeout: "+await c.ExecuteScriptAsync("({title:document.title,state:document.getElementById('state')?.textContent,wt:typeof WebTransport,secure:isSecureContext})"));
    }
    await Wait(0);await Wait(1);
    foreach(var size in new[]{new System.Drawing.Size(830,670),new System.Drawing.Size(480,670)}){
     form.Size=size;
     for(int i=0;i<2;i++){
      tabs.SelectedIndex=i;await Task.Delay(100);
      if(await cores[i].ExecuteScriptAsync($"document.getElementById('state').textContent==='PASS:{ports[i]}'&&document.documentElement.scrollWidth<=innerWidth+1")!="true")throw new Exception("Scoped view changed");
      using var fs=File.Create(Path.Combine(root,$"transport-{i}-{size.Width}.png"));await cores[i].CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,fs);
     }
    }
    panels[0].Dispose();tabs.SelectedIndex=1;
    if(panels[1].IsDisposed||await cores[1].ExecuteScriptAsync($"document.getElementById('state').textContent==='PASS:{pb}'")!="true")throw new Exception("Other viewer lost");
    File.WriteAllText(Path.Combine(root,"native-wt-result.txt"),"PASS actual scoped WebView2, two exact owned origins, TLS hash WebTransport stream/datagram handshake and echo, wide/narrow, other tab retained.");
    code=0;
   }catch(Exception e){File.WriteAllText(Path.Combine(root,"native-wt-error.txt"),e.ToString());}
   finally{form.Close();}
  };
  Application.Run(form);return code;
 }
}

