using System;
using System.Drawing;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

// Local presentation of the already-launched, owner-controlled dashboard only.
// No remote workflow, host bridge, new backend, or arbitrary URL input.
sealed class LocalWorkspacePanel:UserControl {
    readonly Uri endpoint; readonly string profile; bool initialized; readonly WebView2 view=new(){Dock=DockStyle.Fill};
    readonly Label notice=new(){Dock=DockStyle.Top,Height=28,Text="Local workspace · Copy URL for browser."};
    internal static bool IsLocalDashboard(Uri? uri)=>uri!=null&&uri.IsAbsoluteUri&&uri.Scheme==Uri.UriSchemeHttp&&
        (uri.IdnHost=="localhost"||uri.IdnHost=="127.0.0.1")&&uri.Port>0&&uri.UserInfo.Length==0&&uri.AbsolutePath=="/"&&uri.Query.Length==0&&uri.Fragment.Length==0;
    internal static bool IsSameOrigin(Uri endpoint,string raw)=>IsLocalDashboard(endpoint)&&Uri.TryCreate(raw,UriKind.Absolute,out var u)&&u.Scheme==endpoint.Scheme&&u.IdnHost==endpoint.IdnHost&&u.Port==endpoint.Port&&u.UserInfo.Length==0;
    internal static bool IsOwnedTransport(Uri endpoint,string raw,string method) =>
        method=="CONNECT"&&endpoint.IdnHost=="127.0.0.1"&&Uri.TryCreate(raw,UriKind.Absolute,out var u)&&u.Scheme=="https"&&u.IdnHost==endpoint.IdnHost&&u.Port==endpoint.Port&&u.UserInfo.Length==0&&u.AbsolutePath=="/wt"&&(u.Query==""||u.Query=="?transport=single")&&u.Fragment.Length==0;
    internal bool ValidateLayout()=>TextRenderer.MeasureText(notice.Text,notice.Font,new Size(Math.Max(1,notice.ClientSize.Width),int.MaxValue),TextFormatFlags.WordBreak).Height<=notice.ClientSize.Height;
    internal LocalWorkspacePanel(Uri source,string profileRoot,bool generatedTest=false,bool viewer=false) {
        if(!IsLocalDashboard(source))throw new ArgumentException("Expected the existing local dashboard URL.");
        endpoint=source;profile=System.IO.Path.GetFullPath(profileRoot);
        Dock=DockStyle.Fill;AccessibleName=viewer?"Owned viewer":"Local workspace";
        if(viewer)notice.Text="Browser viewer for this workspace only.";
        Controls.Add(view);Controls.Add(notice);
        Load+=async(_,_)=>{if(initialized)return;initialized=true;try{
            var env=await CoreWebView2Environment.CreateAsync(null,profile);
            if(IsDisposed)return;await view.EnsureCoreWebView2Async(env);if(IsDisposed)return;
            var c=view.CoreWebView2;c.Settings.AreHostObjectsAllowed=false;c.Settings.IsWebMessageEnabled=false;c.Settings.AreDevToolsEnabled=false;
            bool SameOrigin(string raw)=>IsSameOrigin(endpoint,raw);
            c.NavigationStarting+=(_,e)=>e.Cancel=!SameOrigin(e.Uri);c.FrameNavigationStarting+=(_,e)=>e.Cancel=!SameOrigin(e.Uri);
            c.NewWindowRequested+=(_,e)=>{e.Handled=true;notice.Text="External windows are unavailable. Use the workspace Viewer tab.";};
            c.LaunchingExternalUriScheme+=(_,e)=>e.Cancel=true;c.PermissionRequested+=(_,e)=>e.State=CoreWebView2PermissionState.Deny;
            c.AddWebResourceRequestedFilter("*",CoreWebView2WebResourceContext.All);
            c.WebResourceRequested+=(_,e)=>{
                if(generatedTest){
                    string html="<!doctype html><html><head><meta charset=utf-8><title>Generated local workspace</title><style>body{font:16px Segoe UI,sans-serif;margin:20px}main{max-width:40em}</style></head><body><main><h1>Local workspace</h1><p>Generated fixture only. No session started.</p><p>Connect / Diagnostics</p><label>Draft <input id=draft autocomplete=off></label></main></body></html>";
                                        if(viewer)html="<!doctype html><html><head><meta charset=utf-8><title>Generated owned viewer</title><style>*{box-sizing:border-box}body{margin:0;height:100vh;overflow:hidden;display:grid;grid-template-rows:30px 1fr;background:#141b24;color:#ecf2f6;font:14px Segoe UI,sans-serif}header{padding:5px 10px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}main{min-height:0;display:grid;place-items:center;padding:4px}#frame{width:min(100%,calc((100vh - 38px)*16/9));aspect-ratio:16/9;background:#24435d;color:white;display:grid;place-items:center;border:1px solid #456176;text-align:center}</style></head><body><header>Generated viewer "+endpoint.Port+" · no real session</header><main><div id=frame>Generated frame "+endpoint.Port+"</div></main></body></html>";
                    if(SameOrigin(e.Request.Uri)&&e.Request.Method=="GET"&&new Uri(e.Request.Uri).AbsolutePath=="/")e.Response=env.CreateWebResourceResponse(new System.IO.MemoryStream(System.Text.Encoding.UTF8.GetBytes(html)),200,"Generated","Content-Type: text/html; charset=utf-8\r\nContent-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; connect-src 'none'; form-action 'none'; frame-src 'none'\r\nCache-Control: no-store");
                    else e.Response=env.CreateWebResourceResponse(new System.IO.MemoryStream(),403,"Denied","");
                }else if(!SameOrigin(e.Request.Uri)&&!(viewer&&IsOwnedTransport(endpoint,e.Request.Uri,e.Request.Method)))e.Response=env.CreateWebResourceResponse(new System.IO.MemoryStream(),403,"Denied","");
            };
            c.Navigate(endpoint.AbsoluteUri);
        }catch(Exception ex){if(!IsDisposed)notice.Text="Local workspace unavailable. Copy the local URL instead. ("+ex.GetType().Name+")";}};
    }
}