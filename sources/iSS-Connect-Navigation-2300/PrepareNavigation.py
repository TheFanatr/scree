from pathlib import Path
import ast,hashlib,re,json
home=Path.home();root=home/'iSS-Connect-Navigation-2300';base=home/'iSS-Connect-LocalStatus-build-2234/src/isharescreen/gui/connect.py';prior=home/'iSS-Connect-UX-2223/PrepareConnectUX.py'
assert hashlib.sha256(base.read_bytes()).hexdigest()=='220ef1648746d26f9c44e54f56707af5e2ab2ceeFB587bb2a24abde4b16715ad'.lower()
# Use the prior reviewed pure template computation only; stop before source or fixture writes.
prefix=prior.read_text(encoding='utf8').split('# Preserve exact live Python source outside the two HTML constants.',1)[0]
assert 'write_text' not in prefix and 'write_bytes' not in prefix and 'subprocess' not in prefix
namespace={};exec(compile(prefix,'reviewed-template-computation','exec'),namespace)
form,dash=namespace['form'],namespace['dash'];assert 'class="lab-link"' in dash and 'workspace-header' in form
old=base.read_text(encoding='utf8');tree=ast.parse(old)
const={n.targets[0].id:n.value for n in tree.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in ('_HEAD','_FORM','_DASH')}
assert ast.literal_eval(const['_FORM'])==form and 'lab-link' not in ast.literal_eval(const['_DASH'])
# Shared ordinary GET navigation. No new handler, request action, startup, or connection behavior.
navcss=' .page-nav {display:flex;gap:4px;align-items:center;flex-wrap:wrap;} .page-nav a,.page-nav [aria-current] {padding:6px 10px;border:1px solid #3a414d;border-radius:4px;font-size:12px;text-decoration:none;color:#c6ccd8;} .page-nav [aria-current] {background:#283442;color:#bcdcff;border-color:#526f93;font-weight:600;} .page-nav a:focus-visible {outline:2px solid #8fb8ff;outline-offset:2px;} '
fc='<nav class="page-nav" aria-label="Workspace views"><span aria-current="page">Connect</span><a href="/dashboard">Diagnostics</a></nav>'
dc='<nav class="page-nav" aria-label="Workspace views"><a href="/new">Connect</a><span aria-current="page">Diagnostics</span></nav>'
form=form.replace('.workspace-header h1 { margin:0; }','.workspace-header h1 { margin:0; } .workspace-header {flex-wrap:wrap;} .workspace-header .page-nav {margin-left:auto;} '+navcss,1)
form=form.replace('<small>Connect · current local viewer</small></div></header>','<small>Connect · current local viewer</small></div>'+fc+'</header>',1)
dash=dash.replace(' .lab-link {',navcss+' .lab-link {',1).replace('<b>iShareScreen</b>','<b>iShareScreen</b>'+dc,1)
for v in (form,dash):assert v.count('aria-label="Workspace views"')==1
# Replace exact source spans, not AST-decoded text; inverse must reconstruct all prior bytes.
result=old;spans={k:ast.get_source_segment(old,const[k]) for k in ('_FORM','_DASH')};new={k:repr(v) for k,v in (('_FORM',form),('_DASH',dash))}
for k in spans: assert result.count(spans[k])==1;result=result.replace(spans[k],new[k],1)
back=result
for k in new: assert back.count(new[k])==1;back=back.replace(new[k],spans[k],1)
assert back==old
parsed=ast.parse(result);parsedvals={n.targets[0].id:ast.literal_eval(n.value) for n in parsed.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in ('_HEAD','_FORM','_DASH')}
assert parsedvals['_FORM']==form and parsedvals['_DASH']==dash and 'lab-link' in parsedvals['_DASH']
assert form.split('<script>',1)[1]==ast.literal_eval(const['_FORM']).split('<script>',1)[1]
assert dash.split('<script>',1)[1]==ast.literal_eval(const['_DASH']).split('<script>',1)[1]
(root/'connect.py').write_text(result,encoding='utf8',newline='\n')
# Extract fixtures from the actual persisted source, not computed values alone.
head=parsedvals['_HEAD']
def fixture(s):
 s=s.replace('__HEAD__',head).replace('__HOST__','Studio-Mac.example').replace('__USER__','Demo user').replace('__BROWSER_SEL__','').replace('__DESKTOP_SEL__','selected').replace('__LAUNCH_MATRIX__','<p>Generated advanced settings only.</p><label for="generated-codec">Video codec</label><select id="generated-codec"><option>Auto</option></select>')
 s=re.sub(r'<script(?:\s[^>]*)?>.*?</script>','',s,flags=re.S|re.I).replace('action="/connect" onsubmit="return prepVideo()"','').replace('type="submit"','type="button"')
 s=re.sub(r' onclick="[^"]*"','',s)
 s=s.replace('href="/dashboard"','href="Diagnostics.html"').replace('href="/new"','href="Connect.html"')
 s=re.sub(r' href="/[^"]*"',' href="#"',s)
 return s.replace('<head>','<head><meta http-equiv="Content-Security-Policy" content="default-src &apos;none&apos;; style-src &apos;unsafe-inline&apos;; connect-src &apos;none&apos;; form-action &apos;none&apos;">',1)
for k,name in (('_FORM','Connect.html'),('_DASH','Diagnostics.html')):(root/name).write_text(fixture(parsedvals[k]),encoding='utf8')
print('PASS actual persisted AST roundtrip for both templates, all Python outside two spans and existing action scripts unchanged; both inert generated fixtures extracted from persisted source.')