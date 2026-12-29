// SPDX-License-Identifier: AGPL-3.0-or-later
using System;
using System.IO;
using System.Text.Json;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
static class Program {
 [STAThread] static int Main(string[] args){
  if(args.Length!=3||args[0]!="--generated-local-video"||
     !ushort.TryParse(args[1],out var pa)||!ushort.TryParse(args[2],out var pb)||pa==0||pb==0||pa==pb)return 2;
  Application.SetHighDpiMode(HighDpiMode.PerMonitorV2);
  Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
  using var form=new Form{Text="Generated local video witness",Size=new System.Drawing.Size(830,670),ShowInTaskbar=false,Opacity=0};
  string root=Environment.CurrentDirectory;
  var tabs=new TabControl{Dock=DockStyle.Fill};form.Controls.Add(tabs);
  var panels=new LocalWorkspacePanel[2];var cores=new CoreWebView2[2];
  var ports=new[]{pa,pb};
  for(int i=0;i<2;i++){
   var admission=new OwnedViewerAdmission(new Uri($"http://127.0.0.1:{(ports[i]==65401?65402:65401)}/"));
   if(!admission.Apply("iShareScreen native-viewer 1 1 pending -")||!admission.Apply($"iShareScreen native-viewer 1 1 ready http://127.0.0.1:{ports[i]}/"))return 3;
   var panel=new LocalWorkspacePanel(admission.Endpoint!,Path.Combine(root,"generated-video-profile-"+i),false,viewer:true);
   panels[i]=panel;var page=new TabPage("Generated "+(i+1));page.Controls.Add(panel);tabs.TabPages.Add(page);
  }
  int code=1;
  form.Shown+=async(_,_)=>{
   try{
    async Task<string> Pixel(int i,CoreWebView2 c){
        string js=i==0?"(()=>{let c=document.querySelector('#screen'),x=c?.getContext('2d');if(!x||c.width!==320||c.height!==192)return false;let a=x.getImageData(80,96,1,1).data,b=x.getImageData(240,96,1,1).data;return a[0]>170&&a[1]<75&&a[2]<75&&b[2]>170&&b[0]<75&&b[1]<75})()":"(()=>{let c=document.querySelector('#screen'),x=c?.getContext('2d');if(!x||c.width!==320||c.height!==192)return false;let a=x.getImageData(80,96,1,1).data,b=x.getImageData(240,96,1,1).data;return a[1]>160&&a[0]<75&&a[2]<75&&b[0]>170&&b[1]>170&&b[2]<75})()";
        return await c.ExecuteScriptAsync(js);
    }
    async Task<string> Wait(int i) {
     tabs.SelectedIndex=i;
     var v=panels[i].Controls.OfType<WebView2>().Single();
     for(int n=0;n<120&&v.CoreWebView2==null;n++)await Task.Delay(100);
     var c=v.CoreWebView2??throw new Exception("WebView missing "+i);cores[i]=c;
     for(int n=0;n<180;n++){
      if(await Pixel(i,c)=="true")return "PASS";
      await Task.Delay(100);
     }
     throw new Exception("Viewer "+i+" video timeout: "+await c.ExecuteScriptAsync("(()=>{let c=document.querySelector('#screen');let x=c?.getContext('2d');return {title:document.title,status:document.querySelector('#status')?.textContent,w:c?.width,h:c?.height,wt:typeof WebTransport,decoder:typeof VideoDecoder,left:x?[...x.getImageData(80,96,1,1).data]:null,right:x?[...x.getImageData(240,96,1,1).data]:null}})()"));
    }
    await Wait(0);await Wait(1);
    for(int i=0;i<2;i++){
      tabs.SelectedIndex=i;
      if(await cores[i].ExecuteScriptAsync("document.querySelector('#status').textContent.includes('Input send uncertain')")!="false")throw new Exception("unexpected initial fault "+i);
      string stimulus="(()=>{let c=document.querySelector('#screen'),r=c.getBoundingClientRect();for(let k of ['mousedown','mouseup'])c.dispatchEvent(new MouseEvent(k,{bubbles:true,cancelable:true,button:0,buttons:k==='mousedown'?1:0,clientX:r.left+r.width*.3,clientY:r.top+r.height*.3}));return true})()";
      if(await cores[i].ExecuteScriptAsync(stimulus)!="true")throw new Exception("generated trigger");
    }
    await Task.Delay(1500);
    foreach(var size in new[]{new System.Drawing.Size(830,670),new System.Drawing.Size(480,670)}){
     form.Size=size;
     for(int i=0;i<2;i++){
      tabs.SelectedIndex=i;await Task.Delay(100);
      if(await Pixel(i,cores[i])!="true"||await cores[i].ExecuteScriptAsync("(()=>{const b=document.querySelector('#topbar'),s=document.querySelector('#stage'),r=b.getBoundingClientRect();return document.documentElement.scrollWidth<=innerWidth+1&&b.scrollWidth<=b.clientWidth+1&&Math.abs(s.getBoundingClientRect().top-r.bottom)<2&&[...b.querySelectorAll('button,select')].filter(x=>x.getClientRects().length).every(x=>{let t=x.getBoundingClientRect();return t.left>=r.left-1&&t.right<=r.right+1})})()")!="true")throw new Exception("Scoped view changed");
      bool warning=i==0;
      if(await cores[i].ExecuteScriptAsync("document.querySelector('#status').textContent.startsWith('Input send uncertain; reconnect')")!=(warning?"true":"false"))throw new Exception("wrong control state "+i);
      if(await cores[i].ExecuteScriptAsync("document.querySelector('#diagnostics-content').textContent.includes('Local control write uncertain; reconnect required (no remote acknowledgement)')")!=(warning?"true":"false"))throw new Exception("wrong diagnostic state "+i);
      if(await cores[i].ExecuteScriptAsync("(()=>{let s=document.querySelector('#status');let range=document.createRange();range.setStart(s.firstChild,0);range.setEnd(s.firstChild,Math.min(s.textContent.length,31));let a=range.getBoundingClientRect(),b=s.getBoundingClientRect();return a.right<=b.right+1})()")!="true")throw new Exception("critical status clipped "+i);
      using var fs=File.Create(Path.Combine(root,$"video-{i}-{size.Width}.png"));await cores[i].CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,fs);
     }
    }
    panels[0].Dispose();tabs.SelectedIndex=1;
    if(panels[1].IsDisposed||await Pixel(1,cores[1])!="true")throw new Exception("Other viewer lost");
    File.WriteAllText(Path.Combine(root,"native-video-result.txt"),"PASS actual production viewer HTML, two real generated H264 decoded canvas colors over independent WebTransport, wide/narrow, other tab retained; generated control fault only in tab A, full visible warning at both widths and diagnostics.");
    code=0;
   }catch(Exception e){File.WriteAllText(Path.Combine(root,"native-video-error.txt"),e.ToString());}
   finally{form.Close();}
  };
  Application.Run(form);return code;
 }
}

