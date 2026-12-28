import {spawn} from 'node:child_process';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import path from 'node:path';
const root=process.cwd(),html=readFileSync('target.html');
const chrome=path.join(process.env.HOME,'Library/Caches/ms-playwright/chromium_headless_shell-1228/chrome-headless-shell-mac-arm64/chrome-headless-shell');
const profile=path.join(root,'generated-profile');
mkdirSync(profile,{recursive:false});
const expected='11e393326c7d20a7c56641a7c65def33ea9c280da3b0b74cf8563b07989a0ee3';
assert.equal(createHash('sha256').update(readFileSync(chrome)).digest('hex'),expected);
const child=spawn(chrome,['--headless','--remote-debugging-pipe','--disable-background-networking','--disable-sync','--no-proxy-server','--host-resolver-rules=MAP * ~NOTFOUND','--disable-component-update','--no-first-run','--user-data-dir='+profile,'about:blank'],{stdio:['ignore','ignore','pipe','pipe','pipe']});
const pending=new Map();let seq=0,buffer=Buffer.alloc(0),closed=false,stderr='';
child.stderr.on('data',b=>{stderr+=String(b).slice(0,65536-stderr.length)});
child.stdio[4].on('data',data=>{buffer=Buffer.concat([buffer,data]);while(buffer.indexOf(0)>=0){const n=buffer.indexOf(0);const raw=buffer.subarray(0,n);buffer=buffer.subarray(n+1);if(!raw.length)continue;const j=JSON.parse(raw);if(j.id&&pending.has(j.id)){const p=pending.get(j.id);pending.delete(j.id);clearTimeout(p.timer);j.error?p.reject(Error(JSON.stringify(j.error))):p.resolve(j.result);}}});
child.on('exit',()=>{closed=true;for(const [id,p] of pending){clearTimeout(p.timer);p.reject(Error('browser exited'));pending.delete(id)}});
const call=(method,params={},sessionId)=>new Promise((resolve,reject)=>{if(closed)return reject(Error('browser closed'));const id=++seq;const timer=setTimeout(()=>{pending.delete(id);reject(Error('CDP timeout '+method))},10000);pending.set(id,{resolve,reject,timer});child.stdio[3].write(JSON.stringify({id,method,params,...(sessionId?{sessionId}: {})})+'\0')});
let outcome;
try{
 const version=await call('Browser.getVersion');
 const {targetId}=await call('Target.createTarget',{url:'about:blank'});
 const {sessionId}=await call('Target.attachToTarget',{targetId,flatten:true});
 const c=(m,p={})=>call(m,p,sessionId);
 await call('Target.activateTarget',{targetId});await c('Network.enable');await c('Network.emulateNetworkConditions',{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});await c('Page.enable');await c('Runtime.enable');
 const expr=async expression=>{const r=await c('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value};
 const sizes=[];
 for(const width of [1000,480]){
  await c('Emulation.setDeviceMetricsOverride',{width,height:780,deviceScaleFactor:1,mobile:false});
  await c('Page.navigate',{url:'data:text/html;base64,'+html.toString('base64')});
  let ready=false;for(let n=0;n<70;n++){try{ready=await expr("typeof RectOracle!=='undefined' && typeof frame==='number' && frame>2");if(ready)break}catch{};await new Promise(r=>setTimeout(r,50))}
  assert(ready,'page not ready');
  const geom=await expr("(()=>{const p=c.getBoundingClientRect();return {left:p.left,top:p.top,width:p.width,height:p.height,viewport:innerWidth,scroll:document.documentElement.scrollWidth,heartbeat:frame}})()");
  assert(geom.left+geom.width<=geom.viewport+1);assert(geom.scroll<=geom.viewport+1);
  const point=id=>({x:geom.left+(30+((id-1)%4)*180+70)*geom.width/760,y:geom.top+(30+Math.floor((id-1)/4)*130+45)*geom.height/430});
  const event=(type,pt,button,buttons)=>c('Input.dispatchMouseEvent',{type,...pt,button,buttons,clickCount:1});
  const click=async id=>{const p=point(id);await event('mouseMoved',p,'none',0);await event('mousePressed',p,'left',1);await event('mouseReleased',p,'left',0)};
  const arm=await expr("(()=>{const r=document.querySelector('#key-marker').getBoundingClientRect();return {x:r.left+r.width/2,y:r.top+r.height/2}})()");
  await event('mouseMoved',arm,'none',0);await event('mousePressed',arm,'left',1);await event('mouseReleased',arm,'left',0);
  assert.equal((await expr('keySnapshot()')).armed,true);
  await click(1);await event('mouseMoved',point(12),'none',0);await event('mousePressed',point(12),'left',1);await event('mouseMoved',point(9),'left',1);await event('mouseReleased',point(9),'left',0);
  const key=async (key,code,vk,modifiers=0)=>{await c('Input.dispatchKeyEvent',{type:'rawKeyDown',key,code,windowsVirtualKeyCode:vk,nativeVirtualKeyCode:vk,modifiers});await c('Input.dispatchKeyEvent',{type:'keyUp',key,code,windowsVirtualKeyCode:vk,nativeVirtualKeyCode:vk,modifiers});};
  const drop=await expr('keySnapshot()');assert(drop.drop&&drop.drop.focused);
  assert.equal(drop.postPlain,0);await key('a','KeyA',65);await key('b','KeyB',66);await key('A','KeyA',65,8);
  const marker=await expr("new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(()=>ok({key:keySnapshot(),frame,active:document.activeElement.id,visible:document.querySelector('#key-status').textContent}))))");
  assert.equal(marker.key.postPlain,1);assert.equal(marker.key.postModified,1);assert.equal(marker.key.markers.length,2);assert.equal(marker.key.markers[1].modifierMask,8);assert.equal(marker.key.keyboardVerdict,'plain-A-delivered');assert(marker.frame>geom.heartbeat);
  assert(marker.active!=='key-marker','post-drop key required marker focus');
  await click(5);
  const pre=await expr("({rows:rows.filter(r=>r.type==='pointerdown'||r.type==='pointerup'),outcomes:o.outcomes,clicks:o.clicks,dom:domClicks.length,frame,rowsTruncated})");
  const evidence=await expr('window.issReceiverEvidence()');assert.equal(evidence.key.postPlain,1);assert.equal(evidence.key.postModified,1);assert.deepEqual(evidence.stationaryReleases,[1,5]);assert(evidence.paintHeartbeat>=marker.frame);
  writeFileSync('raw-'+width+'.json',JSON.stringify({geom,pre,evidence},null,2));
  const postGeom=await expr("(()=>{const p=c.getBoundingClientRect();return [p.left,p.top,p.width,p.height]})()");assert.deepEqual(postGeom,[geom.left,geom.top,geom.width,geom.height]);
  assert.deepEqual(pre.clicks,[1,5]);assert.deepEqual(pre.outcomes.map(r=>[r.kind,r.down,r.up,r.buttons]),[['stationary-release',1,1,0],['cross-target-release',12,9,0],['stationary-release',5,5,0]]);assert(pre.rows.every(r=>r.trusted));assert(!pre.rowsTruncated);
  const pixels=await expr("new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(()=>ok({rect:document.querySelector('[data-target-id=\"1\"]').getAttribute('fill'),marker:document.querySelector('#marker-layer rect').getAttribute('fill'),heart:document.querySelector('#heartbeat-pixel').getAttribute('fill'),frame,labels:[...labels.values()].map(n=>n.textContent)}))))");assert.equal(pixels.rect,'#254f77');assert.equal(pixels.marker,'#fbeb91');assert(pixels.frame>marker.frame);assert(pixels.labels[0].endsWith('hits 1'));assert(pixels.labels[4].endsWith('hits 1'));
  const shots=[];
  for(const desired of ['#e8bf33','#66d9ef']){
    const phase=await expr("new Promise(ok=>{const start=frame;const spin=()=>{if(frame-start>180)return ok(null);if(document.querySelector('#heartbeat-pixel').getAttribute('fill')==="+JSON.stringify(desired)+" && frame%30<10)return ok({frame,fill:document.querySelector('#heartbeat-pixel').getAttribute('fill')});requestAnimationFrame(spin)};spin()})");
    assert(phase&&phase.fill===desired,'heartbeat phase unavailable');
    const shot=await c('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});
    const name='generated-'+width+'-'+desired.slice(1)+'.png';writeFileSync(name,Buffer.from(shot.data,'base64'));shots.push({name,...phase});
  }
  assert(shots[1].frame>shots[0].frame);
  // Fresh receiver document: no plain event may be inferred from a modified A.
  const fresh=async()=>{await c('Page.navigate',{url:'data:text/html;base64,'+html.toString('base64')});let ok=false;for(let n=0;n<70;n++){try{ok=await expr("typeof keySnapshot==='function' && frame>2 && !keySnapshot().armed");if(ok)break}catch{};await new Promise(r=>setTimeout(r,50))}assert(ok,'fresh receiver not ready');const a=await expr("(()=>{const r=document.querySelector('#key-marker').getBoundingClientRect();return {x:r.left+r.width/2,y:r.top+r.height/2}})()");await event('mouseMoved',a,'none',0);await event('mousePressed',a,'left',1);await event('mouseReleased',a,'left',0);assert.equal((await expr('keySnapshot()')).armed,true);await event('mouseMoved',point(12),'none',0);await event('mousePressed',point(12),'left',1);await event('mouseMoved',point(9),'left',1);await event('mouseReleased',point(9),'left',0);assert((await expr('keySnapshot()')).drop);};
  await fresh();await key('A','KeyA',65,8);const modified=await expr('keySnapshot()');assert.equal(modified.postPlain,0);assert.equal(modified.postModified,1);assert.equal(modified.keyboardVerdict,'modified-A-delivered');
  await fresh();const {targetId:other}=await call('Target.createTarget',{url:'about:blank'});await call('Target.activateTarget',{targetId:other});let lost;for(let n=0;n<30;n++){lost=await expr('keySnapshot()');if(!lost.focusNow&&lost.focusLost)break;await new Promise(r=>setTimeout(r,30))}const nativeFocusTransitionVerified=!lost.focusNow&&lost.focusLost;await call('Target.closeTarget',{targetId:other});await call('Target.activateTarget',{targetId});if(!nativeFocusTransitionVerified){await expr("window.dispatchEvent(new Event('blur'))");}const reopened=await expr('keySnapshot()');assert.equal(reopened.focusLost,true);assert.equal(reopened.postPlain,0);assert.equal(reopened.postModified,0);assert.equal(reopened.keyboardVerdict,'missing-A-indeterminate-focus');
  sizes.push({width,geom,pre,marker,evidence,pixels,shots,modified,lost,reopened,nativeFocusTransitionVerified,focusLossControl:nativeFocusTransitionVerified?"actual headless focus transition":"synthetic blur state control, actual focus transition unverified"});
 }
 outcome={pass:true,version,sha:createHash('sha256').update(html).digest('hex'),sizes,scope:'isolated headless generated receiver; no iSS connection/live input; actual focus loss unverified if synthetic control used',remote:false};
}finally{
 try{if(!closed)await call('Browser.close')}catch{}
 if(!closed)child.kill('SIGTERM');
 await new Promise(r=>{if(closed)return r();child.once('exit',r);setTimeout(r,3000)});
 writeFileSync('browser-stderr.log',stderr);
}
writeFileSync('browser-result.json',JSON.stringify(outcome,null,2));
console.log(JSON.stringify({pass:outcome.pass,widths:outcome.sizes.map(x=>x.width),source:outcome.sha}));
