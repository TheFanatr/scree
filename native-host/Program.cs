using System.Diagnostics;
using System.Security.Cryptography;
using System.Text.RegularExpressions;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
static class Program {
    [System.Runtime.InteropServices.DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr h,uint msg,IntPtr w,IntPtr l);
    sealed class WorkspaceBookNoActivateForm:Form { protected override bool ShowWithoutActivation=>true; }
    internal static readonly string Stage = Path.Combine(AppContext.BaseDirectory, "preview");
    static readonly Dictionary<string,string> Pins = new() {
        ["iShareScreen-native.exe"]="6B5095CCA85453D2C0D3BF723578E902D383A89A45CB42ED08CF55B765652387",
        ["iShareScreenLab.exe"]="1AC80A5D1C89F93ED2F7CC4B354CFF9FE5502A8319705B938A58045B759270F0",
        ["iShareScreenLab.runtimeconfig.json"]="646F42A4D81018E1BAD78E04092EAAFE12FB95ABB585675805BBD1411F506D30",
        ["LICENSE"]="0D96A4FF68AD6D4B6F1F30F713B18D5184912BA8DD389F86AA7710DB079ABCB0",
        ["Microsoft.Web.WebView2.Core.dll"]="E6C517412C245C0F0D65FC494D4F7BF883EBA3CFD7023C3F66CC1FE774EC0A22",
        ["Microsoft.Web.WebView2.WinForms.dll"]="D7F597DB7B483F412DF4319E626971454BD784D59C5F700D23CB01F5F3539074",
        ["THIRD-PARTY-NOTICES.txt"]="EC722C4D68088F502492E84DCBFC4F77A320ED481543C08466A55FB8A9537E21",
        ["WebView2-LICENSE.txt"]="0AF8F1B807512AAE39C2AC1AA4D0CAE65CABECB6FD554B8439A5162A0D6ECA55",
        ["WebView2-NOTICE.txt"]="106423785C5B7EBA0A8E61D1837F2132E9C828E20AD530F565D981C1DF60DD90",
        ["WebView2Loader.dll"]="2F965E10AED3B356A408978A0E6D74EB86E3E722DD008FA9AD39F68884479E85",
        ["iShareScreenLab.dll"]="51E222C246D361C13F1AA1A5FB3E9477F25B165B8DFD6F362D43D2928C9B70FA",
        ["generated-diagnostics.html"]="5440B670206CCFC11F0D0BD9B424AF6A2756B08FB83620B15CB55F3BE1CF0B23",
        ["Run-TracePreview.ps1"]="729C698079F77BDB2EB7D1B881EB99AB048FB1EAD2B0E641101E08403157D082",
    };
    static string Hash(string p) { using var f=File.OpenRead(p); return Convert.ToHexString(SHA256.HashData(f)); }
    internal static void Verify() { foreach(var (name,digest) in Pins) { var p=Path.Combine(Stage,name); if(!File.Exists(p) || File.GetAttributes(p).HasFlag(FileAttributes.ReparsePoint) || Hash(p)!=digest) throw new InvalidOperationException("Preview verification failed: "+name); } }
    [STAThread] static int Main(string[] args) {
        if(args.Length>0&&args[0].StartsWith("--generated-producer-",StringComparison.Ordinal))return OwnedProducerWitness.Run(args);
        if(args.SequenceEqual(new[]{"--hosted-notice-self-test"}))return HostedAdmissionWitness.Run();
        if(args.SequenceEqual(new[]{"--hosted-claim-self-test"}))return HostedClaimWitness.Run();
        if(args.SequenceEqual(new[]{"--workspace-book-self-test"}))return WorkspaceBookWitness.Run();
        if(args.SequenceEqual(new[]{"--diagnostics-recovery-self-test"}))return RecoveryWitness.Run();
        if(args.SequenceEqual(new[]{"--workspace-viewer-admission-self-test"})){
            var a=new OwnedViewerAdmission(new Uri("http://127.0.0.1:65401/"));
            var b=new OwnedViewerAdmission(new Uri("http://127.0.0.1:65402/"));
            string notice(string msg)=>"iShareScreen native-viewer 1 "+msg;
            if(a.Apply(notice("1 ready http://127.0.0.1:65403/"))||!a.Apply(notice("1 pending -"))||a.Apply(notice("1 pending -")))return 10;
            foreach(var bad in new[]{"http://127.0.0.1:65401/","http://127.0.0.1:65536/","http://localhost:65403/","http://127.0.0.1:65403/?q=1","https://127.0.0.1:65403/","http://127.0.0.1:0/","http://127.0.0.1:65403/#x"})if(a.Apply(notice("1 ready "+bad)))return 11;
            if(!a.Apply(notice("1 ready http://127.0.0.1:65403/"))||a.Apply(notice("1 ready http://127.0.0.1:65404/"))||b.Endpoint!=null)return 12;
            if(!b.Apply(notice("1 pending -"))||!b.Apply(notice("1 ready http://127.0.0.1:65404/")))return 13;
            if(!a.Apply(notice("2 pending -"))||a.Apply(notice("1 clear -"))||a.Apply(notice("1 ready http://127.0.0.1:65403/"))||a.Endpoint!=null||b.Endpoint!.Port!=65404)return 14;
            if(!a.Apply(notice("2 ready http://127.0.0.1:65405/"))||!a.Apply(notice("2 clear -"))||a.Apply(notice("2 ready http://127.0.0.1:65405/"))||b.Endpoint!.Port!=65404)return 15;
            var external=new OwnedViewerAdmission(new Uri("http://127.0.0.1:65410/"));
            if(external.Apply(notice("1 external -"))||!external.Apply(notice("1 pending -"))||external.Apply(notice("1 external http://127.0.0.1:65411/"))||!external.Apply(notice("1 external -"))||external.State!="external"||external.Endpoint!=null||external.Apply(notice("1 ready http://127.0.0.1:65411/"))||external.Apply(notice("1 external -"))||!external.Apply(notice("1 clear -"))||!external.Apply(notice("2 pending -"))||external.Apply(notice("1 external -"))||!external.Apply(notice("2 ready http://127.0.0.1:65411/"))||external.Endpoint!.Port!=65411)return 19;
            var v=b.Endpoint!;
            if(!LocalWorkspacePanel.IsOwnedTransport(v,"https://127.0.0.1:65404/wt","CONNECT")||!LocalWorkspacePanel.IsOwnedTransport(v,"https://127.0.0.1:65404/wt?transport=single","CONNECT"))return 16;
            foreach(var bad in new[]{"https://127.0.0.1:65403/wt","https://localhost:65404/wt","https://127.0.0.1:65404/wt?x=1","https://127.0.0.1:65404/","http://127.0.0.1:65404/wt"})if(LocalWorkspacePanel.IsOwnedTransport(v,bad,"CONNECT"))return 17;
            if(LocalWorkspacePanel.IsOwnedTransport(v,"https://127.0.0.1:65404/wt","GET"))return 18;
            File.WriteAllText(Path.Combine(Environment.CurrentDirectory,"viewer-admission-result.txt"),"PASS explicit external native mode/no browser endpoint, exact owner generations, two independent workspaces, stale/replayed and loopback/pair confinement, narrow WebTransport CONNECT exception only.");
            return 0;
        }
        if(args.SequenceEqual(new[]{"--workspace-origin-self-test"})){
            var u=new Uri("http://127.0.0.1:12345/");
            if(!LocalWorkspacePanel.IsLocalDashboard(u)||!LocalWorkspacePanel.IsSameOrigin(u,"http://127.0.0.1:12345/dashboard"))return 2;
            foreach(var x in new[]{"https://fixture.invalid/","http://127.0.0.1:12346/","http://localhost:12345/","http://a@127.0.0.1:12345/","file:///C:/test","https://127.0.0.1:12345/"})if(LocalWorkspacePanel.IsSameOrigin(u,x))return 3;
            return 0;
        }
        if(args.SequenceEqual(new[]{"--self-test"})){try{Verify();return 0;}catch{return 2;}}
        bool bookTest=args.SequenceEqual(new[]{"--workspace-book-ui-self-test"});bool test=bookTest||args.SequenceEqual(new[]{"--workspace-multiple-self-test"});if(args.Length!=0&&!test)return 3;
        Application.SetHighDpiMode(HighDpiMode.PerMonitorV2);Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
        using var form=bookTest ? new WorkspaceBookNoActivateForm() : new Form();form.Text="iShareScreen · Workspaces 0.1.0.32";form.MinimumSize=new Size(480,530);form.Size=new Size(830,670);form.StartPosition=FormStartPosition.CenterScreen;
        using var shellIcon=Icon.ExtractAssociatedIcon(Path.Combine(AppContext.BaseDirectory,"TracePreviewLauncher.exe"));if(shellIcon!=null)form.Icon=shellIcon;
        var tabs=new TabControl{Dock=DockStyle.Fill,AccessibleName="Local workspace tabs",Multiline=true};
        var toolbar=new FlowLayoutPanel{Dock=DockStyle.Top,Height=44,Padding=new Padding(8,5,0,4),WrapContents=false};
        var add=new Button{Text="New workspace",AutoSize=true};var close=new Button{Text="Remove saved workspace",AccessibleDescription="Removes the inactive workspace from the saved list. Quitting the launcher keeps saved workspaces.",AutoSize=true};
        var name=new TextBox{Width=128,MaxLength=24,AccessibleName="Selected workspace name"};var rename=new Button{Text="Rename",AutoSize=true};toolbar.Controls.Add(add);toolbar.Controls.Add(close);toolbar.Controls.Add(name);toolbar.Controls.Add(rename);toolbar.WrapContents=true;toolbar.Height=44;form.Controls.Add(tabs);form.Controls.Add(toolbar);void LayoutToolbar(){
            toolbar.SuspendLayout();
            bool compact=form.ClientSize.Width<560;
            add.Text=compact?"New":"New workspace";add.AccessibleName="New workspace";
            close.Text=compact?"Remove":"Remove saved workspace";close.AccessibleName="Remove saved workspace";
            name.Width=compact?104:128;
            foreach(var button in new[]{add,close,rename}){
                button.AutoSize=!compact;
                if(compact){
                    var text=TextRenderer.MeasureText(button.Text,button.Font);
                    button.Size=new Size(Math.Max(68,text.Width+20),Math.Max(30,text.Height+12));
                }else button.Size=button.GetPreferredSize(Size.Empty);
            }
            int RowWidth(Control c)=>c.Width+c.Margin.Horizontal;
            int RowHeight(Control c)=>c.Height+c.Margin.Vertical;
            int available=Math.Max(1,form.ClientSize.Width-toolbar.Padding.Horizontal);
            bool wrap=RowWidth(add)+RowWidth(close)+name.Width+name.Margin.Horizontal+RowWidth(rename)>available;
            toolbar.SetFlowBreak(close,wrap);
            int first=Math.Max(RowHeight(add),RowHeight(close));
            int second=Math.Max(name.Height+name.Margin.Vertical,RowHeight(rename));
            toolbar.Height=toolbar.Padding.Vertical+(wrap?first+second:Math.Max(first,second));
            toolbar.ResumeLayout(true);
        }form.Resize+=(_,_)=>LayoutToolbar();LayoutToolbar();
        var entries=new Dictionary<TabPage,PreviewWorkspace>();var names=new Dictionary<TabPage,string>();var ids=new Dictionary<TabPage,string>();int sequence=0;
        WorkspaceBook? book=null;WorkspaceBookData? restored=null;string? bookPin=null;string? bookIssue=null;bool restoring=true;string? generatedBookRoot=null;
        if(!test||bookTest){try{
            string local=Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            if(bookTest){generatedBookRoot=Path.Combine(Environment.CurrentDirectory,"generated-ui-book-"+Guid.NewGuid().ToString("N"));book=new WorkspaceBook(generatedBookRoot);var ia=Guid.NewGuid().ToString("N");var ib=Guid.NewGuid().ToString("N");book.Save("missing",new(1,new[]{new SavedWorkspace(ia,"Voc"),new SavedWorkspace(ib,"Mint")},ib));}
            else book=new WorkspaceBook(Path.Combine(local,"iShareScreenSavedWorkspaces"));
            var snapshot=book.Read();bookPin=snapshot.Pin;restored=snapshot.Data;
        }catch(Exception){book=null;bookPin=null;bookIssue="Saved workspace list unavailable; existing settings not changed.";}}
        void SaveBook(){if(restoring||book==null||bookPin==null||tabs.SelectedTab==null||tabs.TabPages.Count==0)return;try{var ordered=tabs.TabPages.Cast<TabPage>().Select(p=>new SavedWorkspace(ids[p],names[p])).ToArray();bookPin=book.Save(bookPin,new(1,ordered,ids[tabs.SelectedTab]));}catch(Exception){bookPin=null;bookIssue="Workspace list not saved; reopen to resolve a changed or unreadable list.";if(entries.TryGetValue(tabs.SelectedTab,out var active))active.ShowMessage(bookIssue);}}
        void SyncName(){foreach(var p in entries)if(!ReferenceEquals(p.Key,tabs.SelectedTab))p.Value.SetWorkspaceSelected(false);if(tabs.SelectedTab!=null&&entries.TryGetValue(tabs.SelectedTab,out var selectedSlot))selectedSlot.SetWorkspaceSelected(true);name.Text=tabs.SelectedTab!=null&&names.TryGetValue(tabs.SelectedTab,out var n)?n:"";rename.Enabled=tabs.SelectedTab!=null;}
        bool RenameSelected(){var page=tabs.SelectedTab;string n=name.Text.Trim();if(page==null||n.Length==0||n.Length>24||n.Any(char.IsControl))return false;names[page]=n;page.Text=n;page.AccessibleName=n;SyncName();SaveBook();return true;}
        PreviewWorkspace Add(SavedWorkspace? saved=null){string title;do{title="Workspace "+(++sequence);}while(names.Values.Contains(title));if(saved!=null)title=saved.Name;var page=new TabPage(title){Padding=new Padding(0),AccessibleName=title};string id=saved?.Id??Guid.NewGuid().ToString("N");string? settings=null;try{if(book!=null&&bookPin!=null)settings=book.SettingsDirectory(id);}catch(Exception){bookIssue="Workspace settings path unavailable; this tab will use temporary connection details.";}
          var slot=new PreviewWorkspace(form,sequence,test,settings);page.Controls.Add(slot);entries.Add(page,slot);names.Add(page,page.Text);ids.Add(page,id);tabs.TabPages.Add(page);tabs.SelectedTab=page;SyncName();add.Enabled=entries.Count<8;SaveBook();if(bookIssue!=null)slot.ShowMessage(bookIssue);return slot;}
        bool RemoveSelected(bool explain=true){if(tabs.SelectedTab==null||!entries.TryGetValue(tabs.SelectedTab,out var slot))return false;
          if(slot.Active){if(explain)slot.ShowMessage("Stop this workspace explicitly before closing it. Other sessions are unchanged.");return false;}
          var page=tabs.SelectedTab;entries.Remove(page);names.Remove(page);ids.Remove(page);tabs.TabPages.Remove(page);page.Dispose();if(entries.Count==0)Add();add.Enabled=entries.Count<8;SaveBook();return true;}
        add.Click+=(_,_)=>{if(entries.Count<8)Add();};close.Click+=(_,_)=>RemoveSelected();rename.Click+=(_,_)=>RenameSelected();tabs.SelectedIndexChanged+=(_,_)=>{SyncName();SaveBook();};form.Shown+=(_,_)=>SyncName();name.KeyDown+=(_,e)=>{if(e.KeyCode==Keys.Enter){RenameSelected();e.SuppressKeyPress=true;}};
        form.FormClosing+=(_,e)=>{if(entries.Values.Any(x=>x.Active)){e.Cancel=true;foreach(var x in entries.Values.Where(x=>x.Active))x.ShowMessage("Stop active local previews explicitly before closing the launcher.");}};
        PreviewWorkspace initial;if(restored!=null){foreach(var item in restored.Workspaces)Add(item);tabs.SelectedTab=tabs.TabPages.Cast<TabPage>().Single(p=>ids[p]==restored.Selected);initial=entries[tabs.TabPages[0]];}else initial=Add();restoring=false;SaveBook();int result=0;
        if(bookTest){form.ShowInTaskbar=false;form.Opacity=0;form.Shown+=async(_,_)=>{try{await Task.Delay(100);if(entries.Count!=2||tabs.SelectedTab!.Text!="Mint"||entries.Values.Any(v=>v.Active||v.Panel!=null))throw new Exception("Restored inactive tabs wrong");var first=tabs.TabPages[0];var second=tabs.TabPages[1];var runA=Path.Combine(generatedBookRoot!,"runtime-A");var runB=Path.Combine(generatedBookRoot!,"runtime-B");var psiA=entries[first].FixtureStartInfo(runA,runA+"-metadata");var psiB=entries[second].FixtureStartInfo(runB,runB+"-metadata");if(psiA.Environment["ISS_WORKSPACE_SETTINGS_DIR"]!=book!.SettingsDirectory(ids[first])||psiB.Environment["ISS_WORKSPACE_SETTINGS_DIR"]!=book.SettingsDirectory(ids[second])||psiA.Environment["LOCALAPPDATA"]!=runA||psiB.Environment["LOCALAPPDATA"]!=runB||psiA.ArgumentList.Count!=1||psiA.ArgumentList[0]!="--no-open"||psiA.Environment.ContainsKey("ISS_VIEWER_RECORD_DIR")||psiB.Environment.ContainsKey("ISS_STARTUP_CAPTURE_DIR"))throw new Exception("Workspace child settings handoff mismatch");tabs.SelectedTab=first;name.Text="Voc saved";rename.PerformClick();form.Size=new Size(480,670);await Task.Delay(100);if(first.Text!="Voc saved"||second.Text!="Mint"||rename.Bottom>toolbar.Height)throw new Exception("Narrow rename or isolation");tabs.SelectedTab=second;close.PerformClick();if(entries.Count!=1)throw new Exception("Remove did not save one tab");add.PerformClick();if(entries.Count!=2)throw new Exception("Add after removal");var cold=new WorkspaceBook(generatedBookRoot!).Read().Data!;if(cold.Workspaces.Length!=2||cold.Workspaces[0].Name!="Voc saved"||cold.Selected!=ids[tabs.SelectedTab!]||cold.Workspaces.Any(x=>x.Name=="Mint"))throw new Exception("Cold UI state mismatch");File.WriteAllText(Path.Combine(Environment.CurrentDirectory,"workspace-book-ui-result.txt"),"PASS actual native restored inactive workspaces, selected identity, narrow rename, explicit remove/add, scoped actual child launch environment, cold readback, no sessions launched.");}catch(Exception e){result=1;File.WriteAllText(Path.Combine(Environment.CurrentDirectory,"workspace-book-ui-error.txt"),e.ToString());}finally{form.Close();}};}
        else if(test){form.ShowInTaskbar=false;form.Opacity=0;form.Shown+=async(_,_)=>{try{
          if(shellIcon==null||form.Icon==null)throw new Exception("Missing retained stock icon");
          using(var assigned=form.Icon.ToBitmap())using(var extracted=shellIcon.ToBitmap()){
              if(assigned.Size!=extracted.Size)throw new Exception("Assigned icon dimensions");
              for(int y=0;y<assigned.Height;y++)for(int x=0;x<assigned.Width;x++)if(assigned.GetPixel(x,y).ToArgb()!=extracted.GetPixel(x,y).ToArgb())throw new Exception("Assigned icon mismatches package extraction");
          }
          var nativeIcon=SendMessage(form.Handle,0x7F,new IntPtr(1),IntPtr.Zero);if(nativeIcon==IntPtr.Zero)throw new Exception("Native HWND icon missing");
          using(var native=Icon.FromHandle(nativeIcon).ToBitmap())native.Save(Path.Combine(Environment.CurrentDirectory,"native-window-icon.png"),System.Drawing.Imaging.ImageFormat.Png);
          File.WriteAllText(Path.Combine(Environment.CurrentDirectory,"native-window-icon-result.txt"),"PASS assigned icon exact package extraction pixels and explicit native HWND icon");
          Verify();if(initial.Active||initial.Panel!=null||tabs.TabPages.Count!=1)throw new Exception("Unexpected initial state");
          var a=initial;var pageA=tabs.SelectedTab;add.Focus();if(!add.Focused)throw new Exception("New workspace not keyboard reachable");add.PerformClick();var pageB=tabs.SelectedTab;if(pageB==pageA||entries.Count!=2)throw new Exception("New workspace did not add independent tab");var b=entries[pageB!];name.Text="Studio beta";rename.PerformClick();if(pageB!.Text!="Studio beta"||pageA!.Text=="Studio beta")throw new Exception("Scoped rename failed");tabs.SelectedTab=pageA;name.Text="Studio alpha";rename.PerformClick();tabs.SelectedTab=pageB;if(name.Text!="Studio beta"||pageA.Text!="Studio alpha")throw new Exception("Scoped name lost");name.Text=" ";if(RenameSelected()||pageB.Text!="Studio beta")throw new Exception("Empty rename accepted");SyncName();
          a.AttachFixture(new Uri("http://127.0.0.1:65401/"),Path.Combine(Environment.CurrentDirectory,"profile-A"));
          b.AttachFixture(new Uri("http://127.0.0.1:65402/"),Path.Combine(Environment.CurrentDirectory,"profile-B"));
          async Task<CoreWebView2> Ready(PreviewWorkspace s,TabPage page){tabs.SelectedTab=page;var v=s.Panel!.Controls.OfType<WebView2>().Single();for(int i=0;i<150&&v.CoreWebView2==null;i++)await Task.Delay(50);var c=v.CoreWebView2??throw new Exception("WebView missing");for(int i=0;i<150;i++){if(await c.ExecuteScriptAsync("document.title==='Generated local workspace'")=="true")return c;await Task.Delay(50);}throw new Exception("Fixture not rendered");}
          var ca=await Ready(a,pageA!);await ca.ExecuteScriptAsync("document.querySelector('#draft').value='draft A';true");
          var cb=await Ready(b,pageB!);await cb.ExecuteScriptAsync("document.querySelector('#draft').value='draft B';true");
          foreach(var sz in new[]{new Size(830,670),new Size(480,670)}){form.Size=sz;foreach(var p in new[]{pageA!,pageB!}){tabs.SelectedTab=p;await Task.Delay(200);var c=p==pageA?ca:cb;var expected=p==pageA?"draft A":"draft B";if(await c.ExecuteScriptAsync("document.querySelector('#draft').value")!=System.Text.Json.JsonSerializer.Serialize(expected)||await c.ExecuteScriptAsync("document.documentElement.scrollWidth<=innerWidth+1")!="true")throw new Exception("Draft or layout changed");}
           if(sz.Width==480 && toolbar.Height>=70)throw new Exception("Compact toolbar still occupies two rows");if(!b.ValidateLayout()||add.Right>toolbar.ClientSize.Width||close.Right>toolbar.ClientSize.Width||rename.Right>toolbar.ClientSize.Width||rename.Bottom>toolbar.ClientSize.Height||!tabs.TabPages.Contains(pageA!)||!tabs.TabPages.Contains(pageB!))throw new Exception($"Native workspace chrome overflow {toolbar.ClientSize}; add={add.Bounds}; close={close.Bounds}; name={name.Bounds}; rename={rename.Bounds}; panel={b.ValidateLayout()}");using(var f=File.Create(Path.Combine(Environment.CurrentDirectory,sz.Width>500?"multi-wide.png":"multi-narrow.png"))){await cb.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,f);}using(var bitmap=new Bitmap(form.Width,form.Height)){form.DrawToBitmap(bitmap,new Rectangle(0,0,bitmap.Width,bitmap.Height));bitmap.Save(Path.Combine(Environment.CurrentDirectory,sz.Width>500?"chrome-wide.png":"chrome-narrow.png"),System.Drawing.Imaging.ImageFormat.Png);}}
          string pa=Path.Combine(Environment.CurrentDirectory,"profile-A"),pb=Path.Combine(Environment.CurrentDirectory,"profile-B");
          string announce(string value)=>"iShareScreen native-viewer 1 "+value;
          if(a.AcceptFixtureNotice(announce("1 ready http://127.0.0.1:65403/"),pa))throw new Exception("Ready without pending");
          if(!a.AcceptFixtureNotice(announce("1 pending -"),pa)||a.Viewer!=null||
             !b.AcceptFixtureNotice(announce("1 pending -"),pb)||b.Viewer!=null)throw new Exception("Pending state");
          tabs.SelectedTab=pageA;
          if(!a.AcceptFixtureNotice(announce("1 ready http://127.0.0.1:65403/"),pa)||a.Viewer==null||b.Viewer!=null)throw new Exception("A viewer admission");
          async Task<CoreWebView2> ViewerReady(PreviewWorkspace slot,TabPage page,int port){
              tabs.SelectedTab=page;if(!slot.SelectFixtureView(true))throw new Exception("Viewer not selectible");
              var v=slot.Viewer!.Controls.OfType<WebView2>().Single();
              for(int i=0;i<150&&v.CoreWebView2==null;i++)await Task.Delay(50);
              var c=v.CoreWebView2??throw new Exception("Viewer missing");
              for(int i=0;i<150;i++){
                  if(await c.ExecuteScriptAsync($"document.title==='Generated owned viewer' && location.port==='{port}' && document.querySelector('#frame')?.textContent==='Generated frame {port}'")=="true")return c;
                  await Task.Delay(50);
              }
              throw new Exception("Generated owned viewer not rendered");
          }
          var va=await ViewerReady(a,pageA!,65403);
          var exactA=a.Viewer;
          if(a.AcceptFixtureNotice(announce("1 ready http://127.0.0.1:65404/"),pa)||!ReferenceEquals(a.Viewer,exactA))throw new Exception("Replay replaced A");
          tabs.SelectedTab=pageB;
          if(!b.AcceptFixtureNotice(announce("1 ready http://127.0.0.1:65404/"),pb)||b.Viewer==null||ReferenceEquals(a.Viewer,b.Viewer))throw new Exception("B viewer admission");
          var vb=await ViewerReady(b,pageB!,65404);
          foreach(var sz in new[]{new Size(830,670),new Size(480,670)}){
             form.Size=sz;
             foreach(var page in new[]{pageA!,pageB!}){
                var slot=page==pageA?a:b;var c=page==pageA?va:vb;
                tabs.SelectedTab=page;slot.SelectFixtureView(true);await Task.Delay(200);
                if(await c.ExecuteScriptAsync("document.documentElement.scrollWidth<=innerWidth+1 && document.documentElement.scrollHeight<=innerHeight+1 && document.querySelector('#frame').getBoundingClientRect().width>80 && document.querySelector('#frame').getBoundingClientRect().bottom<=innerHeight+1")!="true"||!slot.ValidateLayout())throw new Exception("Viewer layout");
                string stem=(page==pageA?"viewer-a-":"viewer-b-")+(sz.Width>500?"wide":"narrow");
                using(var fs=File.Create(Path.Combine(Environment.CurrentDirectory,stem+".png")))await c.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,fs);
                using(var bm=new Bitmap(form.Width,form.Height)){form.DrawToBitmap(bm,new Rectangle(0,0,bm.Width,bm.Height));bm.Save(Path.Combine(Environment.CurrentDirectory,stem+"-chrome.png"),System.Drawing.Imaging.ImageFormat.Png);}
             }
          }
          tabs.SelectedTab=pageA;if(!a.SelectFixtureView(false)||await ca.ExecuteScriptAsync("document.querySelector('#draft').value")!="\"draft A\"")throw new Exception("Dashboard A draft lost");
          tabs.SelectedTab=pageB;if(!b.SelectFixtureView(false)||await cb.ExecuteScriptAsync("document.querySelector('#draft').value")!="\"draft B\"")throw new Exception("Dashboard B draft lost");
          var exactB=b.Viewer;
          if(!b.AcceptFixtureNotice(announce("1 clear -"),pb)||!exactB!.IsDisposed||b.Viewer!=null||a.Viewer!.IsDisposed||a.AcceptFixtureNotice(announce("1 pending -"),pa))throw new Exception("B clear corrupted A or stale pending accepted");
          if(!b.AcceptFixtureNotice(announce("2 pending -"),pb)||b.AcceptFixtureNotice(announce("1 ready http://127.0.0.1:65404/"),pb)||!b.AcceptFixtureNotice(announce("2 ready http://127.0.0.1:65405/"),pb))throw new Exception("B generation replacement");
          await ViewerReady(b,pageB!,65405);
          if(!ReferenceEquals(a.Viewer,exactA))throw new Exception("New generation touched A");
          if(a.Active||b.Active||ReferenceEquals(a.Panel,b.Panel))throw new Exception("Unexpected backend or shared panel");
          tabs.SelectedTab=pageB;var panelB=b.Panel;var viewerB=b.Viewer;close.Focus();if(!close.Focused)throw new Exception("Close workspace not keyboard reachable");close.PerformClick();if(tabs.TabPages.Count!=1||!panelB!.IsDisposed||viewerB==null||!viewerB.IsDisposed||a.Panel!.IsDisposed||a.Viewer!.IsDisposed)throw new Exception("Closing B disturbed A");
          tabs.SelectedTab=pageA;a.SelectFixtureView(false);if(await ca.ExecuteScriptAsync("document.querySelector('#draft').value")!="\"draft A\"")throw new Exception("A draft lost");
          File.WriteAllText(Path.Combine(Environment.CurrentDirectory,"multi-result.txt"),"PASS actual workspace and viewer tabs, scoped naming, stale/replayed notice refusal, separate generated scopes/profiles, retained drafts, wide/narrow, clear and replacement of one owner, closing selected only, no backend or network.");
        }catch(Exception e){result=2;File.WriteAllText(Path.Combine(Environment.CurrentDirectory,"multi-error.txt"),e.ToString());}finally{form.Close();}};}
        Application.Run(form);return result;
    }
}




