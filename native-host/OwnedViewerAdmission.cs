// SPDX-License-Identifier: AGPL-3.0-or-later
using System;
using System.Globalization;
using System.Text.RegularExpressions;

// Only called for stdout of the exact dashboard child owned by a workspace.
// This type does not start anything, grant permissions, or accept WebView messages.
sealed class OwnedViewerAdmission {
    internal long Generation { get; private set; }
    internal string State { get; private set; } = "idle";
    internal Uri? Endpoint { get; private set; }
    readonly int dashboardPort;readonly string? hostedToken;
    static readonly Regex Line = new(@"\AiShareScreen native-viewer 1 ([1-9][0-9]{0,17}) (pending|ready|external|clear|hosted-pending|hosted-ready) (\S+)\z",RegexOptions.CultureInvariant);
    static readonly Regex Loopback = new(@"\Ahttp://127\.0\.0\.1:([1-9][0-9]{0,4})/\z",RegexOptions.CultureInvariant);
    internal OwnedViewerAdmission(Uri dashboard,string? hostedToken=null) {
        if(!LocalWorkspacePanel.IsLocalDashboard(dashboard))throw new ArgumentException("Expected exact dashboard.");
        dashboardPort=dashboard.Port;if(hostedToken!=null&&!Regex.IsMatch(hostedToken,@"\A[0-9a-f]{32}\z"))throw new ArgumentException("Hosted token invalid");this.hostedToken=hostedToken;
    }
    internal bool Apply(string raw) {
        if(raw.Length>200)return false;
        var m=Line.Match(raw);
        if(!m.Success||!long.TryParse(m.Groups[1].Value,NumberStyles.None,CultureInfo.InvariantCulture,out var gen))return false;
        string state=m.Groups[2].Value, target=m.Groups[3].Value;
        if(state=="pending") {
            if(gen<=Generation||target!="-")return false;
            Generation=gen;State="pending";Endpoint=null;return true;
        }
        if(gen!=Generation||State=="idle"||State=="clear")return false;
        if(state=="clear") {
            if(target!="-")return false;
            State="clear";Endpoint=null;return true;
        }
        if(state=="hosted-pending"){
            if(State!="pending"||hostedToken==null||target!=hostedToken)return false;
            State="hosted-pending";Endpoint=null;return true;
        }
        if(state=="hosted-ready"){
            if(State!="hosted-pending"||hostedToken==null||target!=hostedToken)return false;
            State="hosted-ready";Endpoint=null;return true;
        }
        if(State!="pending")return false;
        if(state=="external"){if(target!="-")return false;State="external";Endpoint=null;return true;}
        var u=Loopback.Match(target);
        if(!u.Success||!int.TryParse(u.Groups[1].Value,NumberStyles.None,CultureInfo.InvariantCulture,out var port)||port>65535||port==dashboardPort)return false;
        Endpoint=new Uri(target,UriKind.Absolute);State="ready";return true;
    }
}

