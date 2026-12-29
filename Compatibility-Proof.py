# SPDX-License-Identifier: AGPL-3.0-or-later
"""Generated-only rollback compatibility and interruption witness."""
import hashlib,importlib.util,json,os,pathlib,sys,types,uuid
root=pathlib.Path(__file__).resolve().parent
parent=root.parent
def load(alias,folder):
    package=types.ModuleType(alias);package.__path__=[str(folder)];sys.modules[alias]=package
    name=alias+'.workspace_settings'
    spec=importlib.util.spec_from_file_location(name,folder/'workspace_settings.py')
    mod=importlib.util.module_from_spec(spec);sys.modules[name]=mod;spec.loader.exec_module(mod)
    return mod
v31=load('legacy31',parent/'Scree-iSS-031-Full-Cold-0029'/'src'/'isharescreen'/'gui')
v32=load('inline32',parent/'Scree-iSS-Hosted-032-Compile-Cold-0018'/'src'/'isharescreen'/'gui')
new=load('compatible',root)
g=root/('generated-'+uuid.uuid4().hex);g.mkdir()
passed=[]
def check(ok,label):
    assert ok,label
    passed.append(label);print('PASS',label)
def refused(fn,exception):
    try:fn()
    except exception:return True
    return False
def fresh(label):
    p=g/label;p.mkdir();return p
def vals(mode='browser',host='generated.invalid'):
    return {'host':host,'user':'fictional','frontend':'browser' if mode=='browser' else 'desktop','hosted_surface':'on' if mode=='hosted' else '', 'local_view_workspace':'','codec':'hevc','tiles':'2','advertise':'2560x1440','scale':'1.5','audio':'on','curtain':'','password':'SYNTHETIC-DO-NOT-PERSIST'}
def base_bytes(p):return (p/'connection.json').read_bytes()
def portable_mode(v):return v.get('hosted_surface','')
for mode in ('browser','separate','hosted'):
    p=fresh('legacy-'+mode);a=v31.Store(p);b=v32.Store(p);n=new.Store(p)
    old=a.save('missing',vals('browser'));legacy=base_bytes(p)
    pin,legacy_fields=n.read();check(legacy_fields['host']=='generated.invalid' and portable_mode(legacy_fields)=='' and base_bytes(p)==legacy,mode+' legacy read no migration')
    n.save(pin,vals(mode))
    fields=a.read()[1];check(fields['host']=='generated.invalid' and fields['frontend']==('browser' if mode=='browser' else 'desktop') and 'hosted_surface' not in fields,mode+' .31 base prefill')
    check(b.read()[1]['host']=='generated.invalid' and b.read()[1]['hosted_surface']=='',mode+' .32 fallback base readable')
    check(n.read()[1]['hosted_surface']==('on' if mode=='hosted' else ''),mode+' compatible viewer reopened')
    check(b'password' not in base_bytes(p) and b'SYNTHETIC' not in (p/'hosted-surface.json').read_bytes(),mode+' no secret fields')
    # Migrate a pre-existing .32 inline record only on explicit save.
    q=fresh('inline-'+mode);old32=v32.Store(q);new32=new.Store(q)
    old32.save('missing',vals(mode));prior=base_bytes(q);r,settings=new32.read()
    check(settings['hosted_surface']==('on' if mode=='hosted' else '') and base_bytes(q)==prior,mode+' old .32 inline read no mutation')
    new32.save(r,vals(mode))
    check(v31.Store(q).read()[1]['host']=='generated.invalid' and new32.read()[1]['hosted_surface']==('on' if mode=='hosted' else ''),mode+' explicit .32 legacy migration')

p=fresh('exact-generation');n=new.Store(p);legacy=v31.Store(p)
pin=n.save('missing',vals('hosted'));prior=base_bytes(p);before_id=new._identity((p/'connection.json').lstat())
oldpin,oldvals=legacy.read();legacy.save(oldpin,oldvals)
check(base_bytes(p)==prior and new._identity((p/'connection.json').lstat())!=before_id,'legacy same-byte atomic rewrite changes base incarnation')
check(n.read()[1]['hosted_surface']=='' and n.read()[0]!=pin,'same-byte legacy rewrite invalidates hosted companion and CAS')
check(refused(lambda:n.save(pin,vals('hosted')),new.SettingsError) and base_bytes(p)==prior,'stale writer refuses without changing base')
pin=n.save(n.read()[0],vals('hosted'))
oldpin,oldvals=legacy.read();legacy.save(oldpin,dict(oldvals,host='changed.invalid'));oldpin,oldvals=legacy.read();legacy.save(oldpin,dict(oldvals,host='generated.invalid'))
check(base_bytes(p)==prior and n.read()[1]['hosted_surface']=='','old bytes restored by legacy writes cannot revive stale hosted')

a=fresh('scope-A');b=fresh('scope-B');na=new.Store(a);nb=new.Store(b)
na.save('missing',vals('hosted'));nb.save('missing',vals('separate'))
(b/'hosted-surface.json').write_bytes((a/'hosted-surface.json').read_bytes())
check(base_bytes(a)==base_bytes(b) and nb.read()[1]['hosted_surface']=='','same content in another workspace cannot reuse hosted companion')
# Sidecar compare-and-swap changes independently.
p=fresh('sidecar-cas');n=new.Store(p);pin=n.save('missing',vals('hosted'))
f=p/'hosted-surface.json';obj=json.loads(f.read_bytes());obj['hosted_surface']='';f.write_text(json.dumps(obj))
before=base_bytes(p)
check(refused(lambda:n.save(pin,vals('hosted')),new.SettingsError) and base_bytes(p)==before,'changed companion invalidates stale CAS')
# Crash/fault boundary: base has committed but companion publication fails.
p=fresh('partial-publication');n=new.Store(p);pin=n.save('missing',vals('hosted'))
atomic=n._atomic
def fail_sidecar(path,raw):
    if path==n.hosted: raise OSError('generated companion write refusal')
    atomic(path,raw)
n._atomic=fail_sidecar
check(refused(lambda:n.save(pin,vals('hosted',host='new.generated.invalid')),OSError),'companion failure is not reported as success')
check(v31.Store(p).read()[1]['host']=='new.generated.invalid' and new.Store(p).read()[1]['hosted_surface']=='','partial publication preserves compatible base, old companion inert')
# Invalid or redirected companion must not become hosted. Base is kept intact.
p=fresh('bad-companion');n=new.Store(p);pin=n.save('missing',vals('hosted'));raw=base_bytes(p)
(p/'hosted-surface.json').write_text('{"schema":true,"secret":"synthetic"}')
check(refused(n.read,new.SettingsError) and base_bytes(p)==raw and v31.Store(p).read()[1]['host']=='generated.invalid','malformed companion refuses without destroying base')
p=fresh('linked-companion');n=new.Store(p);pin=n.save('missing',vals('hosted'));os.link(p/'hosted-surface.json',p/'link-copy.json')
check(refused(n.read,new.SettingsError) and v31.Store(p).read()[1]['host']=='generated.invalid','linked companion refused, legacy still reads base')
# Existing v31 lock convention is respected by new writer.
p=fresh('shared-lock');n=new.Store(p);pin=n.save('missing',vals('hosted'));a=v31.Store(p)
with a._locked():check(refused(lambda:n.save(pin,vals('browser')),new.SettingsError),'legacy lock serializes compatible writer')
print('ALL',len(passed),'version compatibility checks; no real workspace or remote session')
(root/'result.json').write_text(json.dumps({'pass':True,'checks':passed,'remote':False,'actualProfile':False},indent=2)+'\n')
