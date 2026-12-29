using System.Diagnostics;
static class OwnedProducerWitness{
 internal static int Run(string[] args){
  if(args.Length==3&&args[0]=="--generated-producer-leaf"){File.WriteAllText(args[1],Environment.ProcessId.ToString());for(int i=0;i<200&&!File.Exists(args[2]);i++)Thread.Sleep(25);return 0;}
  if(args.Length==3&&args[0]=="--generated-producer-parent"){
   string exe=Environment.ProcessPath!,dll=typeof(OwnedProducerWitness).Assembly.Location;var s=new ProcessStartInfo(exe){UseShellExecute=false,CreateNoWindow=true};foreach(string v in new[]{dll,"--generated-producer-leaf",args[1],args[2]})s.ArgumentList.Add(v);using var p=Process.Start(s)!;return p.WaitForExit(7000)?p.ExitCode:4;
  }
  if(args.Length!=1||args[0]!="--generated-producer-self-test")return 3;
  string root=Path.Combine(Environment.CurrentDirectory,"generated-producer-"+Guid.NewGuid().ToString("N"));Directory.CreateDirectory(root);
  string receipt=Path.Combine(root,"pid"),stop=Path.Combine(root,"stop");
  string exePath=Environment.ProcessPath!,assembly=typeof(OwnedProducerWitness).Assembly.Location,token=new string('a',32);
  var pinfo=new ProcessStartInfo(exePath){UseShellExecute=false,CreateNoWindow=true};foreach(string v in new[]{assembly,"--generated-producer-parent",receipt,stop})pinfo.ArgumentList.Add(v);
  using var p0=Process.Start(pinfo)!;try{
   for(int i=0;i<200&&!File.Exists(receipt);i++)Thread.Sleep(25);
   uint pid=uint.Parse(File.ReadAllText(receipt));
   var parser=new OwnedInputAdmission(token,7);
   if(parser.TryClaim($"iShareScreen native-input 1 6 {token} {pid}",out _)||parser.TryClaim($"iShareScreen native-input 1 7 {token} 0",out _)||parser.TryClaim($"iShareScreen native-input 1 7 {new string('b',32)} {pid}",out _)||!parser.TryClaim($"iShareScreen native-input 1 7 {token} {pid}",out uint real)||real!=pid||parser.TryClaim($"iShareScreen native-input 1 7 {token} {pid}",out _))throw new Exception("Input notice admission");
   using var held=OwnedProducerIdentity.Bind(p0,pid,exePath);
   if(!held.Matches(pid)||held.Matches((uint)p0.Id))throw new Exception("Exact identity refused");
   try{using var bad=OwnedProducerIdentity.Bind(p0,(uint)Environment.ProcessId,exePath);throw new Exception("Unrelated producer accepted");}catch(InvalidOperationException){}
   File.WriteAllText(stop,"stop");if(!p0.WaitForExit(7000)||p0.ExitCode!=0||held.Matches(pid))throw new Exception("Exited lineage still admitted");
   File.WriteAllText(Path.Combine(root,"result.txt"),"PASS actual process lineage, exact image and creation times, distinct child PID, wrong generation/token/duplicate, unrelated PID and exited refusal");return 0;
  }catch(Exception e){File.WriteAllText(Path.Combine(root,"error.txt"),e.ToString());return 1;}finally{if(!File.Exists(stop))File.WriteAllText(stop,"stop");}
 }
}
