import fs from 'node:fs';import path from 'node:path';import {createHash} from 'node:crypto';
const src=process.argv[2],out=process.argv[3],sha=b=>createHash('sha256').update(b).digest('hex');const raw=fs.readFileSync(path.join(src,'target.html')),browser=fs.readFileSync(path.join(src,'browser-test.mjs')),license=fs.readFileSync(path.join(src,'LICENSE'));if(sha(raw)!=='8ddb156eee361f62755f7d25fe285171455cb16842e2a291f9182c0c23b0c1e1'||sha(browser)!=='1827b6c963aede9ad1de4a970e01fa5bb65ab3afc1197a2f0e84c8add303c5df'||sha(license)!=='0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0')throw Error('parent pin');
let html=raw.toString('utf8').replaceAll('\r\n','\n'),test=browser.toString('utf8').replaceAll('\r\n','\n');
function one(s,old,neu){if(s.split(old).length!==2)throw Error('anchor '+old.slice(0,60));return s.replace(old,()=>neu)}
html=one(html,'<title>iSS rectangle receiver test</title>','<title>iSS rectangle receiver — pre-armed A test</title>');html=one(html,'<h1>iSS rectangle receiver test</h1>','<h1>iSS rectangle receiver — pre-armed A test</h1>');
html=one(html,'Static targets. Open on the remote Mac, then interact ONLY through iSS. Export records before closing. No network or general keyboard logging. Only the dedicated plain-A marker counts a key, without recording key text.','Generated scratch page only. On the receiver, arm once before the remote drag. Drop 12 onto 9, press A immediately (no refocus), then click 5. Plain and modified A are distinct; other keys are ignored. Focus loss makes a missing key inconclusive. The receiver can export locally even if iSS input has failed.');
html=one(html,'Focus this marker, press plain A','Arm receiver A test (90 sec)');
html=one(html,'A markers 0','Not armed · A 0 · modified A 0');
html=one(html,'let frame=0, keyMarkers=0, rowsTruncated=false;','let frame=0, rowsTruncated=false;');
const old=html.slice(html.indexOf("document.querySelector('#key-marker').addEventListener"),html.indexOf("document.querySelector('#save').onclick"));
if(!old.includes("keyMarkers=Math.min"))throw Error('old marker');
const marker=`// AGPL-3.0-or-later. Dedicated bounded test, no general keyboard record.
const armButton=document.querySelector('#key-marker'),keyStatus=document.querySelector('#key-status');
const keyTest={armed:false,expires:0,armFrame:0,armFocus:false,focusLost:false,drop:null,plain:0,modified:0,postPlain:0,postModified:0,markers:[],focusLosses:0,stopReason:'not-armed'};
const isFocused=()=>document.hasFocus()&&document.visibilityState==='visible';
function keySnapshot(){return {armed:keyTest.armed,armFocus:keyTest.armFocus,focusNow:isFocused(),focusLost:keyTest.focusLost,focusLosses:keyTest.focusLosses,drop:keyTest.drop,plain:keyTest.plain,modified:keyTest.modified,postPlain:keyTest.postPlain,postModified:keyTest.postModified,markers:keyTest.markers.slice(),stopReason:keyTest.stopReason,keyboardVerdict:keyTest.postPlain>0?'plain-A-delivered':keyTest.postModified>0?'modified-A-delivered':keyTest.focusLost||!keyTest.armFocus||!isFocused()?'missing-A-indeterminate-focus':keyTest.drop?'no-A-observed-yet':'awaiting-drop'};}
function refreshKeyStatus(){const k=keySnapshot();keyStatus.textContent=(k.armed?'Armed':'Not armed')+' · focus '+(k.focusNow?'yes':'no')+' · A '+k.postPlain+' · modified A '+k.postModified+' · '+k.keyboardVerdict;}
function stopKey(reason){keyTest.armed=false;keyTest.stopReason=reason;clearTimeout(keyTest.timer);refreshKeyStatus();}
armButton.addEventListener('click',e=>{if(!e.isTrusted)return;if(keyTest.armed||keyTest.armFrame!==0)return;keyTest.armFrame=frame||1;keyTest.armFocus=isFocused();keyTest.armed=keyTest.armFocus;keyTest.stopReason=keyTest.armFocus?'armed':'focus-not-verified';if(keyTest.armed){keyTest.expires=performance.now()+90000;keyTest.timer=setTimeout(()=>stopKey('expired'),90000);armButton.disabled=true;}refreshKeyStatus();});
function markFocus(){if(keyTest.armed&&!isFocused()){keyTest.focusLost=true;keyTest.focusLosses=Math.min(8,keyTest.focusLosses+1);}if(keyTest.armFrame)refreshKeyStatus();}
window.addEventListener('blur',()=>{if(keyTest.armed){keyTest.focusLost=true;keyTest.focusLosses=Math.min(8,keyTest.focusLosses+1);}refreshKeyStatus();});
window.addEventListener('focus',markFocus);document.addEventListener('visibilitychange',markFocus);
c.addEventListener('pointerup',()=>{if(!keyTest.armed||keyTest.drop)return;const r=o.outcomes.at(-1);if(r?.kind==='cross-target-release'&&r.down===12&&r.up===9&&r.buttons===0){keyTest.drop={terminalSeq:r.terminalSeq,paint:frame,focused:isFocused()};if(!keyTest.drop.focused)keyTest.focusLost=true;refreshKeyStatus();}});
document.addEventListener('keydown',e=>{if(!keyTest.armed||performance.now()>=keyTest.expires||!e.isTrusted||e.repeat||!isFocused())return;
 if(e.code!=='KeyA'&&e.key.toLowerCase()!=='a')return;
 const mask=(e.altKey?1:0)|(e.ctrlKey?2:0)|(e.metaKey?4:0)|(e.shiftKey?8:0),post=keyTest.drop!==null;
 e.preventDefault();if(mask){keyTest.modified++;if(post)keyTest.postModified++;}else{keyTest.plain++;if(post)keyTest.postPlain++;}
 keyTest.markers.push({kind:mask?'modified-A':'plain-A',modifierMask:mask,afterDrop:post,paint:frame,focus:isFocused()});
 if(keyTest.markers.length>=8)stopKey('marker-limit');else refreshKeyStatus();
},true);
refreshKeyStatus();
window.issReceiverEvidence=()=>({schema:3,scope:'generated pre-armed receiver browser edges; not protocol acknowledgment',key:keySnapshot(),paintHeartbeat:frame,rowsTruncated,oracleOverflow:o.overflow,rows:rows.slice(),stationaryReleases:o.clicks.slice(),edgeOutcomes:o.outcomes.slice(),domClicks:domClicks.slice()});
`;
html=one(html,old,marker);
html=one(html,"JSON.stringify({schema:2,scope:'generated receiver browser edges, not protocol acknowledgment',rowsTruncated,oracleOverflow:o.overflow,keyMarkers,utc:new Date().toISOString(),rects:RectOracle.rects,rows,stationaryReleases:o.clicks,edgeOutcomes:o.outcomes,domClicks},null,2)","JSON.stringify({...window.issReceiverEvidence(),utc:new Date().toISOString(),rects:RectOracle.rects},null,2)");
html=one(html,'#status,#key-status{display:block;height:1.5em;line-height:1.5em;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}','#status{display:block;height:1.5em;line-height:1.5em;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}#key-status{display:block;min-height:3.2em;max-height:3.2em;line-height:1.5em;overflow-wrap:anywhere}');
// Browser test pre-arms with a real local input before dragging, then independently presses A before clicking.
const start=test.indexOf("  await click(1);"),end=test.indexOf("  const pixels=",start);if(start<0||end<0)throw Error('test anchor');
test=test.slice(0,start)+`  const arm=await expr("(()=>{const r=document.querySelector('#key-marker').getBoundingClientRect();return {x:r.left+r.width/2,y:r.top+r.height/2}})()");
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
`+test.slice(end);
test=one(test,"sizes.push({width,geom,pre,marker,pixels,shots});","sizes.push({width,geom,pre,marker,evidence,pixels,shots});");
fs.mkdirSync(out,{recursive:false});fs.writeFileSync(path.join(out,'target.html'),html,{flag:'wx'});fs.writeFileSync(path.join(out,'browser-test.mjs'),test,{flag:'wx'});fs.writeFileSync(path.join(out,'LICENSE'),license,{flag:'wx'});console.log(JSON.stringify({target:sha(Buffer.from(html)),browser:sha(Buffer.from(test))}));
