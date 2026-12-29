using System.Diagnostics;
using System.Text.RegularExpressions;
using System.Windows.Forms;
sealed class PreviewWorkspace:UserControl {
 readonly Form owner;readonly bool fixture; readonly int number; readonly string? settingsDirectory;
 readonly Button start=new(){Text="Start local preview",AutoSize=true},stop=new(){Text="Stop this preview",AutoSize=true,Enabled=false},copy=new(){Text="Copy URL",AccessibleName="Copy local dashboard URL",AutoSize=true,Enabled=false};
 readonly Label status=new(){Dock=DockStyle.Fill,Text="Not started. No video recorded.",AutoEllipsis=true};
 readonly TextBox uri=new(){Dock=DockStyle.Fill,ReadOnly=true,AccessibleName="Local workspace URL"};
 readonly Label heading=new(){Text="Browser and in-app native video open in Viewer. Native separate window is also available.",Dock=DockStyle.Fill,AutoEllipsis=false};
 readonly Panel body=new(){Dock=DockStyle.Fill};
 readonly TabControl views=new(){Dock=DockStyle.Fill,AccessibleName="Workspace views"};
 readonly TabPage dashboardPage=new("Connect & Diagnostics"),viewerPage=new("Viewer");
 readonly Label viewerState=new(){Dock=DockStyle.Fill,TextAlign=System.Drawing.ContentAlignment.MiddleCenter,Text="Choose browser or in-app native viewer to open video here."};
 OwnedViewerAdmission? viewerAdmission; HostedViewerSurface? hostedSurface; bool workspaceSelected;
 internal LocalWorkspacePanel? Viewer {get;private set;}
 Process? child; bool starting; string? metadata,profile;
 OwnedInputAdmission? inputAdmission; OwnedProducerIdentity? inputIdentity; OwnedInputPipe? inputPipe;
 internal LocalWorkspacePanel? Panel {get;private set;}
 internal bool Active {get {if(starting)return true;try{return child!=null&&!child.HasExited;}catch{return child!=null;}}}
 internal PreviewWorkspace(Form owner,int number,bool fixture,string? settingsDirectory=null) {
  this.owner=owner;this.number=number;this.fixture=fixture;this.settingsDirectory=settingsDirectory;Dock=DockStyle.Fill;
  var root=new TableLayoutPanel{Dock=DockStyle.Fill,Padding=new Padding(10),ColumnCount=1,RowCount=5};root.RowStyles.Add(new RowStyle(SizeType.Absolute,60));root.RowStyles.Add(new RowStyle(SizeType.Absolute,36));root.RowStyles.Add(new RowStyle(SizeType.Absolute,32));root.RowStyles.Add(new RowStyle(SizeType.Absolute,38));root.RowStyles.Add(new RowStyle(SizeType.Percent,100));
  root.Controls.Add(heading,0,0);
  var actions=new FlowLayoutPanel{Dock=DockStyle.Fill,WrapContents=false};actions.Controls.Add(start);actions.Controls.Add(stop);root.Controls.Add(actions,0,1);
  root.Controls.Add(uri,0,2);var info=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=2,RowCount=1,Margin=new Padding(0)};info.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,118));info.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));info.Controls.Add(copy);info.Controls.Add(status);root.Controls.Add(info,0,3);root.Controls.Add(body,0,4);Controls.Add(root);
  views.TabPages.Add(dashboardPage);views.TabPages.Add(viewerPage);viewerPage.Controls.Add(viewerState);body.Controls.Add(views);
  void LayoutView(){bool viewer=views.SelectedTab==viewerPage;hostedSurface?.SetViewerSelected(viewer);root.SuspendLayout();heading.Visible=!viewer;uri.Visible=!viewer;info.Visible=!viewer;root.RowStyles[0].Height=viewer?0:60;root.RowStyles[2].Height=viewer?0:32;root.RowStyles[3].Height=viewer?0:38;root.ResumeLayout(true);}
  views.SelectedIndexChanged+=(_,_)=>LayoutView();LayoutView();
  start.Click+=(_,_)=>StartPreview();stop.Click+=(_,_)=>StopPreview();copy.Click+=(_,_)=>{if(copy.Enabled)Clipboard.SetText(uri.Text);};
 }
 internal bool ValidateLayout()=>(views.SelectedTab==viewerPage||TextRenderer.MeasureText(heading.Text,heading.Font,new System.Drawing.Size(Math.Max(1,heading.ClientSize.Width),int.MaxValue),TextFormatFlags.WordBreak).Height<=heading.ClientSize.Height && copy.PreferredSize.Width<=copy.Width) && (Panel==null||Panel.ValidateLayout())&&(Viewer==null||Viewer.ValidateLayout());
 internal void ShowMessage(string text)=>status.Text=text;
 internal void SetWorkspaceSelected(bool selected){workspaceSelected=selected;if(hostedSurface!=null){if(!selected)hostedSurface.SetWorkspaceSelected(false);hostedSurface.SetViewerSelected(views.SelectedTab==viewerPage);if(selected)hostedSurface.SetWorkspaceSelected(true);}}
 void OnUI(Action a){try{if(!IsDisposed&&IsHandleCreated)BeginInvoke(()=>{if(!IsDisposed)a();});}catch(InvalidOperationException){}}
 void Attach(Uri endpoint,string scopedProfile){if(!LocalWorkspacePanel.IsLocalDashboard(endpoint)||Panel!=null)throw new InvalidOperationException("Unexpected workspace identity");Panel=new LocalWorkspacePanel(endpoint,scopedProfile,fixture);dashboardPage.Controls.Add(Panel);viewerAdmission=new OwnedViewerAdmission(endpoint,hostedSurface?.AdmissionToken);uri.Text=endpoint.AbsoluteUri;copy.Enabled=true;}
 internal void AttachFixture(Uri endpoint,string scopedProfile){if(!fixture||Active||Directory.Exists(scopedProfile))throw new InvalidOperationException("Fixture misuse");Attach(endpoint,scopedProfile);status.Text="Generated local fixture only.";}
 void CloseInput(){hostedSurface?.DetachInput();inputPipe?.Dispose();inputPipe=null;inputIdentity?.Dispose();inputIdentity=null;inputAdmission=null;}
 internal bool AcceptInputNotice(string line,Process exact){
  if(!ReferenceEquals(child,exact)||!Active||hostedSurface?.OwnsCurrent()!=true||viewerAdmission?.State!="hosted-ready"||inputAdmission==null||inputPipe!=null||!inputAdmission.TryClaim(line,out uint pid))return false;
  try{var identity=OwnedProducerIdentity.Bind(exact,pid,Path.Combine(Program.Stage,"iShareScreen-native.exe"));inputIdentity=identity;inputPipe=new OwnedInputPipe(hostedSurface.AdmissionToken!,checked((int)viewerAdmission.Generation),identity.Matches);hostedSurface.AttachInput(inputPipe);return true;}catch(Exception){CloseInput();status.Text="Native video ready; local input identity refused.";return false;}
 }
 void ClearViewer(string message) { CloseInput();
  Viewer?.Dispose();Viewer=null;hostedSurface?.SetRequested(false);viewerState.Text=message;viewerState.Visible=true;viewerState.BringToFront();
 }
 internal bool AcceptViewerNotice(string line,string scopedProfile) {
  if(viewerAdmission==null)return false;
  if((line.Contains(" hosted-pending ",StringComparison.Ordinal)||line.Contains(" hosted-ready ",StringComparison.Ordinal))&&(hostedSurface==null||!hostedSurface.OwnsCurrent()))return false;
  if(!viewerAdmission.Apply(line))return false;
  if(viewerAdmission.State=="pending"){ClearViewer("Waiting for this workspace viewer...");return true;}
  if(viewerAdmission.State=="clear"){ClearViewer("Viewer disconnected.");return true;}
  if(viewerAdmission.State=="external"){ClearViewer("Native desktop mode\nVideo and input use the separate native window.\nChoose the in-app native mode for video in this tab.");status.Text="Native desktop viewer launched separately; video readiness unverified.";return true;}
  if(viewerAdmission.State=="hosted-pending"){
   ClearViewer("Preparing the native in-app surface…");hostedSurface!.SetRequested(true);views.SelectedTab=viewerPage;hostedSurface.SetViewerSelected(views.SelectedTab==viewerPage);viewerState.Visible=true;viewerState.BringToFront();status.Text="Native in-app viewer requested; first frame not verified.";return true;
  }
  if(viewerAdmission.State=="hosted-ready"){
   hostedSurface!.SetRequested(true);viewerState.Visible=false;hostedSurface.BringToFront();status.Text="Native first frame submitted; click the video to focus after input connects.";if(viewerAdmission.Generation<=int.MaxValue)inputAdmission=new OwnedInputAdmission(hostedSurface.AdmissionToken!,checked((int)viewerAdmission.Generation));return true;
  }
  var endpoint=viewerAdmission.Endpoint!;
  ClearViewer("Opening this workspace viewer...");
  Viewer=new LocalWorkspacePanel(endpoint,scopedProfile+"-viewer-"+viewerAdmission.Generation,fixture,viewer:true);
  viewerPage.Controls.Add(Viewer);viewerState.Visible=false;Viewer.BringToFront();views.SelectedTab=viewerPage;return true;
 }
 internal bool SelectFixtureView(bool viewer) {
  if(!fixture||Active)throw new InvalidOperationException("Fixture misuse");
  views.SelectedTab=viewer?viewerPage:dashboardPage;
  return views.SelectedTab==(viewer?viewerPage:dashboardPage);
 }
 internal void FixtureAttachHostedAdmission(Uri endpoint){if(!fixture||Active||viewerAdmission!=null||hostedSurface?.AdmissionToken==null)throw new InvalidOperationException("Fixture misuse");viewerAdmission=new OwnedViewerAdmission(endpoint,hostedSurface.AdmissionToken);}
 internal (string State,bool Overlay,string Status) FixtureHostedNoticeState(){if(!fixture||Active)throw new InvalidOperationException("Fixture misuse");return(viewerAdmission?.State??"idle",viewerState.Visible,status.Text);}
 internal bool AcceptFixtureNotice(string line,string scopedProfile) {
  if(!fixture||Active)throw new InvalidOperationException("Fixture misuse");
  return AcceptViewerNotice(line,scopedProfile);
 }
 void Clear(){if(hostedSurface!=null){hostedSurface.Dispose();hostedSurface=null;}ClearViewer("Choose browser or in-app native viewer to open video here.");viewerAdmission=null;views.SelectedTab=dashboardPage;copy.Enabled=false;uri.Clear();Panel?.Dispose();Panel=null;}
 ProcessStartInfo BuildStartInfo(string state,string metadataPath) {
   var psi=new ProcessStartInfo(Path.Combine(Program.Stage,"iShareScreen-native.exe")){WorkingDirectory=Program.Stage,UseShellExecute=false,RedirectStandardOutput=true,RedirectStandardError=true,CreateNoWindow=true};
   psi.ArgumentList.Add("--no-open");psi.Environment["LOCALAPPDATA"]=state;psi.Environment["ISS_PRESENTATION_TRACE_DIR"]=metadataPath;psi.Environment["ISS_LOCAL_UI_HEALTH"]="1";psi.Environment["ISS_NATIVE_WORKSPACE"]="1";
   psi.Environment.Remove("ISS_WORKSPACE_SETTINGS_DIR");if(settingsDirectory!=null)psi.Environment["ISS_WORKSPACE_SETTINGS_DIR"]=settingsDirectory;
   foreach(var key in new[]{"ISS_VIEWER_RECORD_DIR","ISS_STARTUP_CAPTURE_DIR","ISS_VIEWER_LIVE_DIR","ISS_SESSION_CHOICE_URL"})psi.Environment.Remove(key);
   foreach(var key in new[]{"ISS_HOST_SURFACE_CLAIM","ISS_HOST_SURFACE_STATE"})psi.Environment.Remove(key);if(hostedSurface?.ClaimPath is string claim&&hostedSurface.StatePath is string statePath){psi.Environment["ISS_HOST_SURFACE_CLAIM"]=claim;psi.Environment["ISS_HOST_SURFACE_STATE"]=statePath;}return psi;
 }
 void PrepareHostedSurface(string metadataPath){if(hostedSurface!=null)throw new InvalidOperationException("Hosted surface already prepared");var panel=new HostedViewerSurface();viewerPage.Controls.Add(panel);try{panel.Prepare(metadataPath);hostedSurface=panel;panel.SetWorkspaceSelected(workspaceSelected);panel.SetViewerSelected(views.SelectedTab==viewerPage);}catch{panel.Dispose();throw;}}
 internal ProcessStartInfo FixtureHostedStartInfo(string state,string metadataPath){if(!fixture||Active)throw new InvalidOperationException("Fixture misuse");PrepareHostedSurface(metadataPath);return BuildStartInfo(state,metadataPath);}
 internal void FixtureSelectHosted(bool active){if(!fixture||Active||hostedSurface==null)throw new InvalidOperationException("Fixture misuse");views.SelectedTab=active?viewerPage:dashboardPage;hostedSurface.SetRequested(active);}
 internal string FixtureHostedDebug()=>hostedSurface?.DebugState??"absent";
 internal void FixtureRevokeHosted(){if(!fixture||Active||hostedSurface==null)throw new InvalidOperationException("Fixture misuse");hostedSurface.Revoke();}
 internal ProcessStartInfo FixtureStartInfo(string state,string metadataPath){if(!fixture||Active)throw new InvalidOperationException("Fixture misuse");return BuildStartInfo(state,metadataPath);}
 void StartPreview(){
  if(fixture||Active||child!=null)return;
  if(MessageBox.Show(owner,"Start this isolated local diagnostic workspace? This opens only a local dashboard; other workspaces and sessions are unchanged.","Confirm workspace",MessageBoxButtons.OKCancel,MessageBoxIcon.Information)!=DialogResult.OK)return;
  starting=true;start.Enabled=false;Clear();Process? p=null;bool launched=false;
  try{
   Program.Verify();string run=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"iShareScreen-TracePreview","catalog-owner-trace-"+Guid.NewGuid().ToString("N"));
   string state=Directory.CreateDirectory(Path.Combine(run,"state")).FullName;metadata=Directory.CreateDirectory(Path.Combine(run,"metadata")).FullName;profile=Path.Combine(run,"workspace-profile");
   PrepareHostedSurface(metadata!);var psi=BuildStartInfo(state,metadata!);
   p=new Process{StartInfo=psi,EnableRaisingEvents=true};var exact=p;child=p;
   p.OutputDataReceived+=(_,e)=>{if(e.Data is null)return;
      if(e.Data.StartsWith("iShareScreen native-input ",StringComparison.Ordinal)){
       var line=e.Data;OnUI(()=>{if(ReferenceEquals(child,exact)&&Active)AcceptInputNotice(line,exact);});return;
      }
      if(e.Data.StartsWith("iShareScreen native-viewer ",StringComparison.Ordinal)){
       var line=e.Data;OnUI(()=>{if(ReferenceEquals(child,exact)&&Active&&profile!=null)AcceptViewerNotice(line,profile);});return;
      }var match=Regex.Match(e.Data,@"^iShareScreen\s*→\s*(http://127\.0\.0\.1:[0-9]{1,5}/)$");if(!match.Success||!Uri.TryCreate(match.Groups[1].Value,UriKind.Absolute,out var u)||!LocalWorkspacePanel.IsLocalDashboard(u))return;
      OnUI(()=>{if(!ReferenceEquals(child,exact)||!Active||Panel!=null||profile==null)return;Attach(u,profile);status.Text="Dashboard available; choose browser, in-app native or separate window.";});};
   p.ErrorDataReceived+=(_,_)=>{};
   p.Exited+=(_,_)=>OnUI(()=>{if(!ReferenceEquals(child,exact))return;Clear();child=null;exact.Dispose();start.Enabled=true;stop.Enabled=false;status.Text="Exited. Metadata: "+metadata;});
   if(!p.Start())throw new InvalidOperationException("Could not start preview");launched=true;stop.Enabled=true;p.BeginOutputReadLine();p.BeginErrorReadLine();stop.Enabled=true;status.Text="Starting isolated preview…";
  }catch(Exception e){if(!launched){child=null;p?.Dispose();start.Enabled=true;stop.Enabled=false;}else{stop.Enabled=true;}status.Text=e.Message;}
  finally{starting=false;}
 }
 protected override void Dispose(bool disposing){if(disposing){CloseInput();hostedSurface?.Revoke();}if(disposing&&child is Process p){try{if(p.HasExited){p.Dispose();child=null;}}catch(InvalidOperationException){}}base.Dispose(disposing);}
 void StopPreview(){var p=child;if(p==null||!Active)return;if(MessageBox.Show(owner,"Stop this particular local preview? Other workspaces are untouched.","Confirm stop",MessageBoxButtons.OKCancel,MessageBoxIcon.Warning)!=DialogResult.OK)return;
  try{if(ReferenceEquals(child,p)&&!p.HasExited){p.Kill(entireProcessTree:false);stop.Enabled=false;status.Text="Stopping this preview…";}}catch(InvalidOperationException){status.Text="Preview no longer running; waiting for exit receipt.";}}
}




