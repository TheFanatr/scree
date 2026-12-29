using System.Globalization;
using System.Text.RegularExpressions;
sealed class OwnedInputAdmission{
 readonly string token;readonly int generation;bool consumed;
 internal OwnedInputAdmission(string token,int generation){this.token=token;this.generation=generation;}
 internal bool TryClaim(string line,out uint pid){
  pid=0;if(consumed)return false;
  var m=Regex.Match(line,@"\AiShareScreen native-input 1 ([1-9][0-9]{0,9}) ([a-f0-9]{32}) ([1-9][0-9]{0,9})\z",RegexOptions.CultureInvariant);
  if(!m.Success||!int.TryParse(m.Groups[1].Value,NumberStyles.None,CultureInfo.InvariantCulture,out int g)||g!=generation||m.Groups[2].Value!=token||!uint.TryParse(m.Groups[3].Value,NumberStyles.None,CultureInfo.InvariantCulture,out pid)||pid==0)return false;
  consumed=true;return true;
 }
}
