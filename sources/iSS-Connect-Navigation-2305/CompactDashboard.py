from pathlib import Path
import ast,hashlib,re
home=Path.home();old=home/'iSS-Connect-Navigation-2300';out=home/'iSS-Connect-Navigation-2305';p=old/'connect.py'
assert hashlib.sha256(p.read_bytes()).hexdigest()=='e2a3b9af90633ce3b058612a44b0f0d58ddd9c6266fa8e82ccc0faa9ceeb8045'
text=p.read_text(encoding='utf8');t=ast.parse(text);node=next(n.value for n in t.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='_DASH');original=ast.literal_eval(node);raw=ast.get_source_segment(text,node)
css=' .top .meta { min-width:0; overflow-wrap:anywhere; }';cssnew=css+' .top .meta:empty { display:none; }'
link='   <a class="new" href="/new">Change test settings / new connection</a></div>'
assert original.count(css)==1 and original.count(link)==1
dash=original.replace(css,cssnew,1).replace(link,'  </div>',1)
assert original.split('<script>',1)[1]==dash.split('<script>',1)[1] and 'href="/new">Connect</a>' in dash
actual=text.replace(raw,repr(dash),1);assert actual.replace(repr(dash),raw,1)==text
vals={n.targets[0].id:ast.literal_eval(n.value) for n in ast.parse(actual).body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in ('_HEAD','_FORM','_DASH')};assert vals['_DASH']==dash
(out/'connect.py').write_text(actual,encoding='utf8',newline='\n')
# Retain exact previous form fixture and transform actual corrected dashboard to inert HTML.
(out/'web-content/Connect.html').write_bytes((old/'web-content/Connect.html').read_bytes())
s=dash.replace('__HEAD__',vals['_HEAD']);s=re.sub(r'<script(?:\s[^>]*)?>.*?</script>','',s,flags=re.S|re.I);s=re.sub(r' onclick="[^"]*"','',s).replace('href="/new"','href="Connect.html"');s=re.sub(r' href="/[^"]*"',' href="#"',s)
s=s.replace('<head>','<head><meta http-equiv="Content-Security-Policy" content="default-src &apos;none&apos;; style-src &apos;unsafe-inline&apos;; connect-src &apos;none&apos;; form-action &apos;none&apos;">',1)
(out/'web-content/Diagnostics.html').write_text(s,encoding='utf8')
for k in ('_FORM','_DASH'):print(k,hashlib.sha256(vals[k].encode()).hexdigest())
print('PASS actual source AST and inverse check; duplicate navigation removed, absent metadata no longer reserves layout, unchanged script and sole Connect navigation.')