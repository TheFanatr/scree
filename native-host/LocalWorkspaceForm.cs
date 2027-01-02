using System;
using System.Drawing;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

// Local presentation of the already-launched, owner-controlled dashboard only.
// No remote workflow, host bridge, new backend, or arbitrary URL input.
sealed class LocalWorkspacePanel:UserControl {
    readonly Uri endpoint; readonly string profile; readonly bool generatedTest,viewer,generatedViewportOptIn;
    System.Threading.CancellationTokenSource? geometryStop; Action? unbindGeometry;
    internal bool GeometryBound=>geometryStop!=null;
    void StopGeometry(){var stop=geometryStop;geometryStop=null;stop?.Cancel();var unbind=unbindGeometry;unbindGeometry=null;unbind?.Invoke();stop?.Dispose();}
    bool initialized; int generation; WebView2 view=new(){Dock=DockStyle.Fill};
    readonly Button retry=new(){Dock=DockStyle.Top,Height=32,Text="Retry diagnostics",AccessibleName="Retry only this diagnostics panel",Visible=false,Enabled=false};
    readonly Label notice=new(){Dock=DockStyle.Top,Height=28,Text="Local workspace · Copy URL for browser."};
    internal static bool IsLocalDashboard(Uri? uri)=>uri!=null&&uri.IsAbsoluteUri&&uri.Scheme==Uri.UriSchemeHttp&&
        (uri.IdnHost=="localhost"||uri.IdnHost=="127.0.0.1")&&uri.Port>0&&uri.UserInfo.Length==0&&uri.AbsolutePath=="/"&&uri.Query.Length==0&&uri.Fragment.Length==0;
    internal static bool IsSameOrigin(Uri endpoint,string raw)=>IsLocalDashboard(endpoint)&&Uri.TryCreate(raw,UriKind.Absolute,out var u)&&u.Scheme==endpoint.Scheme&&u.IdnHost==endpoint.IdnHost&&u.Port==endpoint.Port&&u.UserInfo.Length==0;
    internal static bool IsOwnedTransport(Uri endpoint,string raw,string method) =>
        method=="CONNECT"&&endpoint.IdnHost=="127.0.0.1"&&Uri.TryCreate(raw,UriKind.Absolute,out var u)&&u.Scheme=="https"&&u.IdnHost==endpoint.IdnHost&&u.Port==endpoint.Port&&u.UserInfo.Length==0&&u.AbsolutePath=="/wt"&&(u.Query==""||u.Query=="?transport=single")&&u.Fragment.Length==0;
    void LayoutNotice(){
        int width=Math.Max(1,ClientSize.Width);
        if(width<40)return;
        var fit=TextRenderer.MeasureText(notice.Text,notice.Font,new Size(width,int.MaxValue),TextFormatFlags.WordBreak);
        int height=Math.Max(28,fit.Height+6);if(notice.Height!=height)notice.Height=height;
    }
    internal bool ValidateLayout()=>TextRenderer.MeasureText(notice.Text,notice.Font,new Size(Math.Max(1,notice.ClientSize.Width),int.MaxValue),TextFormatFlags.WordBreak).Height<=notice.ClientSize.Height;
    internal LocalWorkspacePanel(Uri source,string profileRoot,bool generatedTest=false,bool viewer=false,bool generatedViewportOptIn=false) {
        if(generatedViewportOptIn&&!generatedTest)throw new ArgumentException("Generated opt-in only.");this.generatedViewportOptIn=generatedViewportOptIn;
        if(!IsLocalDashboard(source))throw new ArgumentException("Expected the existing local dashboard URL.");
        endpoint=source;profile=System.IO.Path.GetFullPath(profileRoot);this.generatedTest=generatedTest;this.viewer=viewer;
        Dock=DockStyle.Fill;AccessibleName=viewer?"Owned viewer":"Local workspace";
        if(viewer)notice.Text="Browser viewer for this workspace only.";
        Controls.Add(view);Controls.Add(retry);Controls.Add(notice);
        Resize+=(_,_)=>LayoutNotice();notice.TextChanged+=(_,_)=>LayoutNotice();LayoutNotice();
        retry.Click+=async(_,_)=>{if(viewer||!retry.Enabled||IsDisposed)return;
            retry.Visible=false;retry.Enabled=false;notice.Text="Reopening this diagnostics panel…";
            StopGeometry();var old=view;generation++;Controls.Remove(old);old.Dispose();
            view=new WebView2{Dock=DockStyle.Fill};Controls.Add(view);view.SendToBack();
            await Initialize(view,generation);
        };
        Load+=async(_,_)=>{if(initialized)return;initialized=true;await Initialize(view,++generation);};
        Disposed+=(_,_)=>StopGeometry();
    }
    bool Current(WebView2 candidate,int epoch)=>!IsDisposed&&!candidate.IsDisposed&&ReferenceEquals(candidate,view)&&epoch==generation;
    void Failed(WebView2 candidate,int epoch,string message){
        if(!Current(candidate,epoch))return;
        StopGeometry();notice.Text=message;candidate.Visible=false;
        // Reopening diagnostics does not launch, stop or reconnect the backend.
        if(!viewer){retry.Visible=true;retry.Enabled=true;retry.BringToFront();notice.BringToFront();}
    }
    async System.Threading.Tasks.Task Initialize(WebView2 candidate,int epoch){try{
            var env=await CoreWebView2Environment.CreateAsync(null,profile);
            if(!Current(candidate,epoch))return;await candidate.EnsureCoreWebView2Async(env);if(!Current(candidate,epoch))return;
            var c=candidate.CoreWebView2;c.Settings.AreHostObjectsAllowed=false;c.Settings.IsWebMessageEnabled=false;c.Settings.AreDevToolsEnabled=false;
            c.ProcessFailed+=(_,e)=>{
                if(viewer)return; // Dashboard recovery never changes the browser-owned video surface.
                if(e.ProcessFailedKind==CoreWebView2ProcessFailedKind.BrowserProcessExited||e.ProcessFailedKind==CoreWebView2ProcessFailedKind.RenderProcessExited||e.ProcessFailedKind==CoreWebView2ProcessFailedKind.RenderProcessUnresponsive){
                    if(!Current(candidate,epoch))return;
                    try{BeginInvoke(()=>Failed(candidate,epoch,viewer?"Browser video unavailable. Use normal disconnect.":"Diagnostics unavailable. Retry only this panel."));}catch(InvalidOperationException){}
                }
            };
            bool SameOrigin(string raw)=>IsSameOrigin(endpoint,raw);
            c.NavigationStarting+=(_,e)=>e.Cancel=!SameOrigin(e.Uri);c.FrameNavigationStarting+=(_,e)=>e.Cancel=!SameOrigin(e.Uri);
            c.NewWindowRequested+=(_,e)=>{e.Handled=true;notice.Text="External windows are unavailable. Use the workspace Viewer tab.";};
            c.LaunchingExternalUriScheme+=(_,e)=>e.Cancel=true;c.PermissionRequested+=(_,e)=>e.State=CoreWebView2PermissionState.Deny;
            c.AddWebResourceRequestedFilter("*",CoreWebView2WebResourceContext.All);
            c.WebResourceRequested+=(_,e)=>{
                if(generatedTest){
                    string html="<!doctype html><html><head><meta charset=utf-8><title>Generated local workspace</title><style>body{font:16px Segoe UI,sans-serif;margin:20px}main{max-width:40em}</style></head><body><main><h1>Local workspace</h1><p>Generated fixture only. No session started.</p><p>Connect / Diagnostics</p><label>Draft <input id=draft autocomplete=off></label></main></body></html>";
                                        if(viewer)html="<!doctype html><html><head><meta charset=utf-8><title>Generated owned viewer</title><style>*{box-sizing:border-box}body{margin:0;height:100vh;overflow:hidden;display:grid;grid-template-rows:30px 1fr;background:#141b24;color:#ecf2f6;font:14px Segoe UI,sans-serif}header{padding:5px 10px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}main{min-height:0;display:grid;place-items:center;padding:4px}#frame{width:min(100%,calc((100vh - 38px)*16/9));aspect-ratio:16/9;background:#24435d;color:white;display:grid;place-items:center;border:1px solid #456176;text-align:center}</style></head><body><header>Generated viewer "+endpoint.Port+" · no real session</header><main><div id=frame>Generated frame "+endpoint.Port+"</div></main></body></html>";
                    if(generatedViewportOptIn)html=html.Replace("</head>","<meta name=nook-viewport content=1><script nonce=nookgenerated>window.applyNookGeometry=f=>{window.__generatedNookFrame=f;return true};</script></head>");
                    if(SameOrigin(e.Request.Uri)&&e.Request.Method=="GET"&&new Uri(e.Request.Uri).AbsolutePath=="/")e.Response=env.CreateWebResourceResponse(new System.IO.MemoryStream(System.Text.Encoding.UTF8.GetBytes(html)),200,"Generated","Content-Type: text/html; charset=utf-8\r\nContent-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; "+(generatedViewportOptIn?"script-src 'nonce-nookgenerated'; ":"")+"connect-src 'none'; form-action 'none'; frame-src 'none'\r\nCache-Control: no-store");
                    else e.Response=env.CreateWebResourceResponse(new System.IO.MemoryStream(),403,"Denied","");
                }else if(!SameOrigin(e.Request.Uri)&&!(viewer&&IsOwnedTransport(endpoint,e.Request.Uri,e.Request.Method)))e.Response=env.CreateWebResourceResponse(new System.IO.MemoryStream(),403,"Denied","");
            };
            if(viewer&&!generatedTest){
                // Embedded viewer only: fit the existing toolbar to the actual
                // viewport. No host objects, input injection, or trust changes.
                string script="""
                    (()=>{if(window.top!==window||location.origin!==OWNED_ORIGIN)return;
                    document.addEventListener("DOMContentLoaded",()=>{
                        const bar=document.querySelector("#topbar"),stage=document.querySelector("#stage"),screen=document.querySelector("#screen");
                        if(!bar||!stage||!screen)return;
                        const css=document.createElement("style");css.id="iss-native-compact-toolbar";
                        css.textContent=`
                          #topbar{box-sizing:border-box;height:auto;min-height:36px;max-height:40vh;overflow-y:auto;overflow-x:hidden;flex-wrap:wrap;gap:4px 6px;padding:4px 8px;}
                          #topbar #status{flex:1 1 160px;min-width:0;}
                          #topbar #res{min-width:0;max-width:min(180px,55vw);}
                          #topbar #resolution-recovery{flex:1 1 auto;min-width:0;max-width:100%;flex-wrap:wrap;}
                          #topbar #resolution-recent{max-width:min(145px,45vw);}
                          #topbar #openall{max-width:100%;overflow:hidden;text-overflow:ellipsis;}
                          #topbar button,#topbar select{max-width:100%;box-sizing:border-box;}
                          #stage{height:calc(100vh - var(--iss-native-bar,36px));margin-top:var(--iss-native-bar,36px);}
                          body.fullscreen #stage{height:100vh;margin-top:0;}
                          @media(max-width:600px){#topbar #status{flex-basis:100%;}#topbar #resolution-recovery{flex-basis:100%;}}
                        `;
                        document.head.appendChild(css);
                        let last=-1;
                        const fit=()=>{const h=Math.ceil(bar.getBoundingClientRect().height);if(h===last)return;last=h;document.documentElement.style.setProperty("--iss-native-bar",h+"px");window.dispatchEvent(new Event("resize"));};
                        new ResizeObserver(fit).observe(bar);fit();
                    },{once:true});})();
                    """;
                script=script.Replace("OWNED_ORIGIN",System.Text.Json.JsonSerializer.Serialize(endpoint.GetLeftPart(UriPartial.Authority)));
                await c.AddScriptToExecuteOnDocumentCreatedAsync(script);
                if(!Current(candidate,epoch))return;
            }
            if(!Current(candidate,epoch))return;
            retry.Enabled=false;retry.Visible=false;candidate.Visible=true;
            notice.Text=viewer?"Browser viewer for this workspace only.":"Local workspace · Copy URL for browser.";
            // Optional geometry-only seam; page must explicitly opt in. No injected opt-in on real pages.
            var owner=FindForm();if(owner!=null){StopGeometry();geometryStop=new();unbindGeometry=NookStockViewport.Bind(owner,candidate,c,endpoint,geometryStop.Token);}
            c.Navigate(endpoint.AbsoluteUri);
        }catch(Exception ex){Failed(candidate,epoch,viewer?"Browser viewer unavailable.":"Diagnostics unavailable. Retry only this panel. ("+ex.GetType().Name+")");}
    }
}