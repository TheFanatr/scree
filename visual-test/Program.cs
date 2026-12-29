using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
using System.Windows.Forms;
sealed class Hidden:Form{protected override bool ShowWithoutActivation=>true;protected override CreateParams CreateParams{get{var p=base.CreateParams;p.ExStyle|=0x08000000;return p;}}}
static class Program{
 [STAThread] static int Main(string[] args){
 if(args.Length!=2||args[0]!="--generated-visual")return 2;string root=args[1];int rc=1;
 Application.SetHighDpiMode(HighDpiMode.PerMonitorV2);Application.EnableVisualStyles();
 using var form=new Hidden{ShowInTaskbar=false,Opacity=0,ClientSize=new System.Drawing.Size(820,670)};
 var web=new WebView2{Dock=DockStyle.Fill};form.Controls.Add(web);
 form.Shown+=async(_,_)=>{try{
 var env=await CoreWebView2Environment.CreateAsync(null,Path.Combine(root,"native-visual-profile"));await web.EnsureCoreWebView2Async(env);
 async Task Load(string file){var loaded=new TaskCompletionSource<bool>();void Done(object? s,CoreWebView2NavigationCompletedEventArgs e){loaded.TrySetResult(e.IsSuccess);}web.NavigationCompleted+=Done;web.NavigateToString(File.ReadAllText(Path.Combine(root,file)));if(!await loaded.Task.WaitAsync(TimeSpan.FromSeconds(10)))throw new Exception("Form navigation failed");web.NavigationCompleted-=Done;}
 await Load("hosted-form.html");
 foreach(var size in new[]{new System.Drawing.Size(820,670),new System.Drawing.Size(450,670)}){
 form.ClientSize=size;await Task.Delay(150);
 var result=await web.CoreWebView2.ExecuteScriptAsync("(()=>{let f=document.getElementById('connect-frontend'),l=document.getElementById('local-view-workspace');f.focus();return f.value==='hosted'&&l.disabled&&document.activeElement===f&&document.documentElement.scrollWidth<=innerWidth+1&&f.getBoundingClientRect().right<=innerWidth&&f.getBoundingClientRect().bottom<=innerHeight;})()");if(result!="true")throw new Exception("Form state/geometry "+size+" "+result);
 using var shot=File.Create(Path.Combine(root,size.Width>500?"native-wide.png":"native-narrow.png"));await web.CoreWebView2.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,shot);
 if(await web.CoreWebView2.ExecuteScriptAsync("(()=>{const b=document.querySelector('button[type=submit]');b.scrollIntoView({block:'center'});b.focus();return document.activeElement===b&&b.getBoundingClientRect().top>=0&&b.getBoundingClientRect().bottom<=innerHeight;})()")!="true")throw new Exception("Connect not reachable");
 using var lower=File.Create(Path.Combine(root,size.Width>500?"native-wide-connect.png":"native-narrow-connect.png"));await web.CoreWebView2.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,lower);
 await web.CoreWebView2.ExecuteScriptAsync("scrollTo(0,0)");
 }
 if(await web.CoreWebView2.ExecuteScriptAsync("(()=>{let f=document.getElementById('connect-frontend'),l=document.getElementById('local-view-workspace');f.value='desktop';f.dispatchEvent(new Event('change'));return !l.disabled;})()")!="true")throw new Exception("External local views not recovered");
 await Load("unavailable-form.html");if(await web.CoreWebView2.ExecuteScriptAsync("!document.querySelector('option[value=hosted]')&&document.body.textContent.includes('Saved in-app viewer unavailable')")!="true")throw new Exception("Unavailable UX");
 File.WriteAllText(Path.Combine(root,"native-visual-pass"),"PASS actual WebView2 normal/narrow form, keyboard focus, hosted selection, incompatible local view disabled, external restored, unavailable message");rc=0;
 }catch(Exception e){File.WriteAllText(Path.Combine(root,"native-visual-error"),e.ToString());}finally{form.Close();}};Application.Run(form);return rc;
 }
}

