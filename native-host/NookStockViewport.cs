using System;
using System.Threading;
using System.Text.Json;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
internal static class NookStockViewport {
 internal const string NookGeneration="47963475e838cd164da759743a359aa0f099290b163ba957edebd9754345f909";
 internal const string ViewportAbi="nook-viewport-v1";
 [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr hwnd);
        // Geometry only. The page must opt in; no WebMessage or host-object authority.
        internal static Action Bind(Form owner, WebView2 web, CoreWebView2 core, Uri entry, CancellationToken stop) {
            bool scheduled=false, queued=false, active=false, disposed=false;
            long seq=0;
            string expectedOrigin=JsonSerializer.Serialize(entry.AbsoluteUri);
            void Request(){
                queued=true;
                if(disposed||!active||scheduled||stop.IsCancellationRequested||owner.IsDisposed||!owner.IsHandleCreated)return;
                scheduled=true;
                try{owner.BeginInvoke((Action)(async()=>{
                    queued=false;
                    try{
                        if(disposed||stop.IsCancellationRequested||owner.IsDisposed||!active)return;
                        int w=web.Width,h=web.Height;uint dpi=GetDpiForWindow(web.Handle);
                        if(w<=0||h<=0||w>32768||h>32768||dpi<96||dpi>768)return;
                        string frame=JsonSerializer.Serialize(new{v=1,kind="nook-viewport",seq=++seq,scale=dpi/96.0,
                           widthPx=w,heightPx=h,safePx=new{top=0,right=0,bottom=0,left=0}});
                        await core.ExecuteScriptAsync(
                            "(()=>{if(window!==top||location.href!=="+expectedOrigin+
                            "||!document.querySelector('meta[name=nook-viewport][content=\"1\"]')||typeof window.applyNookGeometry!=='function')return false;return window.applyNookGeometry("+frame+");})()");
                    }catch(InvalidOperationException){}
                     catch(System.Runtime.InteropServices.COMException){}
                    finally{scheduled=false;if(queued&&active&&!stop.IsCancellationRequested&&!owner.IsDisposed)Request();}
                }));}catch(InvalidOperationException){scheduled=false;}
            }
            EventHandler size=(_,_)=>Request();
            DpiChangedEventHandler dpiChanged=(_,_)=>Request();
            EventHandler<CoreWebView2NavigationStartingEventArgs> starting=(_,e)=>{if(!e.Cancel){active=false;queued=false;}};
            EventHandler<CoreWebView2NavigationCompletedEventArgs> completed=(_,e)=>{active=e.IsSuccess&&core.Source==entry.AbsoluteUri;if(active)Request();};
            web.SizeChanged+=size;owner.DpiChanged+=dpiChanged;core.NavigationStarting+=starting;core.NavigationCompleted+=completed;
            return ()=>{if(disposed)return;disposed=true;active=false;queued=false;web.SizeChanged-=size;owner.DpiChanged-=dpiChanged;try{core.NavigationStarting-=starting;core.NavigationCompleted-=completed;}catch(InvalidOperationException){}catch(COMException){}};
        }
}
