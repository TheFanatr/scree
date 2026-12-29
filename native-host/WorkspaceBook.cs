using System.Security.Cryptography;
using System.Text.Json;
using System.Text.Json.Serialization;

internal sealed record SavedWorkspace(string Id,string Name);
internal sealed record WorkspaceBookData(int Schema,SavedWorkspace[] Workspaces,string Selected);
internal sealed class WorkspaceBook {
    readonly string root,path,lockPath;
    static readonly JsonSerializerOptions JsonOptions=new(){UnmappedMemberHandling=JsonUnmappedMemberHandling.Disallow};
    internal WorkspaceBook(string directory){root=Path.GetFullPath(directory);VerifyDirectoryChain(Path.GetDirectoryName(root)!);Directory.CreateDirectory(root);VerifyDirectoryChain(root);path=Path.Combine(root,"workspaces.json");lockPath=Path.Combine(root,"workspaces.lock");}
    internal static bool ValidId(string? s)=>s!=null&&s.Length==32&&Guid.TryParseExact(s,"N",out var g)&&g!=Guid.Empty&&g.ToString("N")==s;
    internal static bool ValidName(string? n)=>n is {Length:>0 and <=24}&&n.Trim()==n&&!n.Any(char.IsControl);
    static void VerifyDirectoryChain(string dir){for(var x=new DirectoryInfo(dir);x!=null;x=x.Parent){if(!x.Exists||x.Attributes.HasFlag(FileAttributes.ReparsePoint))throw new IOException("Workspace settings directory unavailable or redirected");}}
    static void VerifyFile(string path){if(File.Exists(path)){if(File.GetAttributes(path).HasFlag(FileAttributes.ReparsePoint))throw new IOException("Workspace settings file redirected");}else if(Directory.Exists(path))throw new IOException("Workspace settings path is a directory");}
    internal static void Validate(WorkspaceBookData d){if(d is null||d.Schema!=1||d.Workspaces is null||d.Workspaces.Length<1||d.Workspaces.Length>8||!ValidId(d.Selected)||d.Workspaces.Any(w=>w is null||!ValidId(w.Id)||!ValidName(w.Name))||d.Workspaces.Select(x=>x.Id).Distinct(StringComparer.Ordinal).Count()!=d.Workspaces.Length||!d.Workspaces.Any(x=>x.Id==d.Selected))throw new IOException("Invalid workspace list");}
    internal (string Pin,WorkspaceBookData? Data) Read(){VerifyDirectoryChain(root);VerifyFile(path);if(!File.Exists(path))return("missing",null);using var f=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.Read);if(f.Length>16384)throw new IOException("Workspace list too large");byte[] raw=new byte[(int)f.Length];f.ReadExactly(raw);var data=JsonSerializer.Deserialize<WorkspaceBookData>(raw,JsonOptions);if(data is null)throw new IOException("Workspace list absent");Validate(data);return(Convert.ToHexString(SHA256.HashData(raw)),data);}
    internal string Save(string expected,WorkspaceBookData data){Validate(data);var bytes=JsonSerializer.SerializeToUtf8Bytes(data,JsonOptions);if(bytes.Length>16384)throw new IOException("Workspace list too large");VerifyDirectoryChain(root);VerifyFile(lockPath);using var guard=new FileStream(lockPath,FileMode.OpenOrCreate,FileAccess.ReadWrite,FileShare.None);VerifyFile(lockPath);var old=Read();if(old.Pin!=expected)throw new IOException("Workspace list changed; reopen before saving");var pin=Convert.ToHexString(SHA256.HashData(bytes));if(old.Pin==pin)return pin;var tmp=Path.Combine(root,"workspace-"+Guid.NewGuid().ToString("N")+".tmp");try{using(var f=new FileStream(tmp,FileMode.CreateNew,FileAccess.Write,FileShare.None)){f.Write(bytes);f.Flush(true);}VerifyFile(path);File.Move(tmp,path,true);}finally{if(File.Exists(tmp))File.Delete(tmp);}if(Read().Pin!=pin)throw new IOException("Workspace list readback mismatch");return pin;}
    internal string SettingsDirectory(string id){if(!ValidId(id))throw new IOException("Invalid workspace ID");VerifyDirectoryChain(root);var dir=Path.Combine(root,id);Directory.CreateDirectory(dir);VerifyDirectoryChain(dir);return dir;}
}
