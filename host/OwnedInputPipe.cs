using System.IO.Pipes;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text.Json;
using System.Threading.Channels;
using Microsoft.Win32.SafeHandles;
record HostedInputRow(int Schema,string Token,int Generation,long Sequence,long Epoch,long StateSequence,string Kind,int A,int B,int C,int D);
sealed class OwnedInputPipe:IDisposable {
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool GetNamedPipeClientProcessId(SafePipeHandle pipe,out uint client);
 readonly NamedPipeServerStream pipe;
 readonly CancellationTokenSource stop=new();
 readonly Channel<HostedInputRow> queue=Channel.CreateBounded<HostedInputRow>(new BoundedChannelOptions(256){SingleReader=true,SingleWriter=true,FullMode=BoundedChannelFullMode.Wait});
 readonly string token;readonly int generation;readonly Func<uint,bool> admit;
 readonly Task worker;int connected,closed;long sequence;
 internal bool Connected=>Volatile.Read(ref connected)!=0&&Volatile.Read(ref closed)==0;
 internal bool Closed=>Volatile.Read(ref closed)!=0;
 internal OwnedInputPipe(string token,int generation,Func<uint,bool> admit){
  if(token.Length!=32||!token.All(c=>c>='0'&&c<='9'||c>='a'&&c<='f')||generation<=0)throw new ArgumentException("Input lease scope");
  this.token=token;this.generation=generation;this.admit=admit;
  pipe=new NamedPipeServerStream($"iSS-host-input-{token}-{generation}",PipeDirection.Out,1,PipeTransmissionMode.Byte,PipeOptions.Asynchronous|PipeOptions.CurrentUserOnly,0,16384);
  worker=Run();
 }
 async Task Run(){
  try{
   await pipe.WaitForConnectionAsync(stop.Token).ConfigureAwait(false);
   if(!GetNamedPipeClientProcessId(pipe.SafePipeHandle,out uint client)||client==0||!admit(client))return;
   Volatile.Write(ref connected,1);
   await foreach(var row in queue.Reader.ReadAllAsync(stop.Token).ConfigureAwait(false)){
    var bytes=JsonSerializer.SerializeToUtf8Bytes(row);
    if(bytes.Length>1024)throw new InvalidDataException("Input frame bound");
    await pipe.WriteAsync(bytes,stop.Token).ConfigureAwait(false);
    await pipe.WriteAsync(new byte[]{10},stop.Token).ConfigureAwait(false);
   }
  }catch(OperationCanceledException){}catch(IOException){}catch(UnauthorizedAccessException){}catch(ObjectDisposedException){}catch(InvalidOperationException){}
  finally{Close();}
 }
 // Only the UI thread may publish, never wait for a renderer. On pressure
 // fail closed: EOF releases the consumer instead of silently losing edges.
 internal bool TryPost(long epoch,long state,string kind,int a=0,int b=0,int c=0,int d=0){
  if(!Connected||epoch<=0||state<=0)return false;
  long next=checked(sequence+1);
  if(!queue.Writer.TryWrite(new(1,token,generation,next,epoch,state,kind,a,b,c,d))){Close();return false;}
  sequence=next;return true;
 }
 internal void Close(){
  if(Interlocked.Exchange(ref closed,1)!=0)return;
  Volatile.Write(ref connected,0);queue.Writer.TryComplete();stop.Cancel();pipe.Dispose();
 }
 public void Dispose(){Close();}
}

