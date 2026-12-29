using System.Drawing;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

static class RecoveryWitness {
    sealed class NoActivateForm:Form {
        protected override bool ShowWithoutActivation=>true;
    }
    internal static int Run(){
        Application.SetHighDpiMode(HighDpiMode.PerMonitorV2);Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
        using var form=new NoActivateForm{Text="Generated diagnostics recovery witness",ShowInTaskbar=false,Opacity=0,StartPosition=FormStartPosition.Manual,Location=new Point(-12000,-12000),Size=new Size(830,670)};
        var a=new LocalWorkspacePanel(new Uri("http://127.0.0.1:65421/"),Path.Combine(Environment.CurrentDirectory,"generated-diagnostics-profile"),true);
        var b=new LocalWorkspacePanel(new Uri("http://127.0.0.1:65422/"),Path.Combine(Environment.CurrentDirectory,"generated-sibling-profile"),true,viewer:true);
        var layout=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=2,RowCount=1};layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,50));layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,50));layout.Controls.Add(a,0,0);layout.Controls.Add(b,1,0);form.Controls.Add(layout);
        int result=1;
        form.Shown+=async(_,_)=>{try{
            async Task<WebView2> WaitPanel(LocalWorkspacePanel panel,string expected){
                for(int i=0;i<160;i++){
                    var v=panel.Controls.OfType<WebView2>().Single();var c=v.CoreWebView2;
                    if(c!=null){try{if(await c.ExecuteScriptAsync("document.title")==System.Text.Json.JsonSerializer.Serialize(expected))return v;}catch{}}
                    await Task.Delay(50);
                }throw new TimeoutException("generated panel did not load");
            }
            var va=await WaitPanel(a,"Generated local workspace");var vb=await WaitPanel(b,"Generated owned viewer");
            if(va.CoreWebView2.BrowserProcessId==vb.CoreWebView2.BrowserProcessId)throw new Exception("Generated profiles share browser process; do not attempt crash.");
            var retry=a.Controls.OfType<Button>().Single();if(retry.Visible||retry.Enabled)throw new Exception("Retry before failure");
            // Scoped CDP hit on this generated renderer only. No external site,
            // user profile, remote session, or process termination command.
            var observed=new TaskCompletionSource<CoreWebView2ProcessFailedKind>(TaskCreationOptions.RunContinuationsAsynchronously);
            va.CoreWebView2.ProcessFailed+=(_,e)=>observed.TrySetResult(e.ProcessFailedKind);
            var crash=va.CoreWebView2.CallDevToolsProtocolMethodAsync("Page.crash","{}");
            _=crash.ContinueWith(t=>{_ = t.Exception;},TaskContinuationOptions.OnlyOnFaulted);
            if(await Task.WhenAny(observed.Task,Task.Delay(10000))!=observed.Task)throw new TimeoutException("Generated isolated renderer did not report process failure");
            for(int i=0;i<120&&!retry.Enabled;i++)await Task.Delay(50);
            if(!retry.Enabled||!retry.Visible||va.Visible)throw new Exception("Failure state missing");
            if(await vb.CoreWebView2.ExecuteScriptAsync("document.title")!="\"Generated owned viewer\"")throw new Exception("Sibling video changed");
            foreach(var width in new[]{830,480}){form.Size=new Size(width,670);await Task.Delay(100);if(retry.Width<100||retry.Height<24||!a.ValidateLayout())throw new Exception("Recovery controls clipped at "+width);}
            retry.PerformClick();var recovered=await WaitPanel(a,"Generated local workspace");if(ReferenceEquals(va,recovered)||!va.IsDisposed||retry.Enabled||retry.Visible)throw new Exception("Recover did not replace only failed panel");
            if(!ReferenceEquals(vb,b.Controls.OfType<WebView2>().Single())||await vb.CoreWebView2.ExecuteScriptAsync("document.title")!="\"Generated owned viewer\"")throw new Exception("Sibling viewer replaced");
            File.WriteAllText(Path.Combine(Environment.CurrentDirectory,"recovery-result.txt"),"PASS isolated actual WebView2 ProcessFailed="+await observed.Task+"; scoped dashboard retry, old control disposed, independent viewer unchanged, controls normal/narrow. Generated-only.");result=0;
        }catch(Exception e){File.WriteAllText(Path.Combine(Environment.CurrentDirectory,"recovery-error.txt"),e.ToString());}finally{form.Close();}};
        Application.Run(form);return result;
    }
}
