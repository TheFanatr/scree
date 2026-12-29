import {spawn} from "node:child_process";
import fs from "node:fs";import path from "node:path";import {createHash} from "node:crypto";import assert from "node:assert/strict";
const root=process.cwd(),html=fs.readFileSync("target.html"),sha=b=>createHash("sha256").update(b).digest("hex");
const chrome="C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",expected="1a7fa2bbad9290770f9dd025122066455ebb41bc960ae8951168d0db9082de33";
assert.equal(sha(html),"d8a06adedcaad01cb20bde89212d733403ddc3d79270bb7a48119ed2451611ac");assert.equal(sha(fs.readFileSync(chrome)),expected);
const profile=path.join(root,"generated-profile");fs.mkdirSync(profile,{recursive:false});
const child=spawn(chrome,["--headless=new","--remote-debugging-port=0","--remote-debugging-address=127.0.0.1","--disable-background-networking","--disable-sync","--no-proxy-server","--host-resolver-rules=MAP * ~NOTFOUND","--disable-component-update","--no-first-run","--no-default-browser-check","--user-data-dir="+profile,"about:blank"],{stdio:["ignore","ignore","pipe"],windowsHide:true});
let closed=false,stderr="",ws;child.stderr.on("data",b=>stderr+=String(b).slice(0,Math.max(0,65536-stderr.length)));child.on("exit",()=>closed=true);
const delay=ms=>new Promise(r=>setTimeout(r,ms));let seq=0;const pending=new Map();
try{
 const portFile=path.join(profile,"DevToolsActivePort");for(let n=0;n<100&&!fs.existsSync(portFile)&&!closed;n++)await delay(100);assert(fs.existsSync(portFile)&&!closed,"isolated browser did not start");
 const lines=fs.readFileSync(portFile,"utf8").trim().split(/\r?\n/),port=Number(lines[0]);assert(Number.isInteger(port)&&port>0&&port<65536&&/^\/devtools\/browser\/[a-f0-9-]+$/.test(lines[1]));ws=new WebSocket("ws://127.0.0.1:"+port+lines[1]);
 await new Promise((resolve,reject)=>{const timer=setTimeout(()=>reject(Error("CDP socket timeout")),10000);ws.onopen=()=>{clearTimeout(timer);resolve()};ws.onerror=()=>{clearTimeout(timer);reject(Error("CDP socket error"))}});
 ws.onmessage=e=>{const j=JSON.parse(e.data);if(j.id&&pending.has(j.id)){const p=pending.get(j.id);pending.delete(j.id);clearTimeout(p.timer);j.error?p.reject(Error(JSON.stringify(j.error))):p.resolve(j.result)}};
 const call=(method,params={},sessionId)=>new Promise((resolve,reject)=>{const id=++seq,timer=setTimeout(()=>{pending.delete(id);reject(Error("CDP timeout "+method))},10000);pending.set(id,{resolve,reject,timer});ws.send(JSON.stringify({id,method,params,...(sessionId?{sessionId}:{})}))});
 const version=await call("Browser.getVersion"),{targetId}=await call("Target.createTarget",{url:"about:blank"}),{sessionId}=await call("Target.attachToTarget",{targetId,flatten:true}),c=(m,p={})=>call(m,p,sessionId);
 await c("Network.enable");await c("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});await c("Page.enable");await c("Runtime.enable");
 const expr=async expression=>{const r=await c("Runtime.evaluate",{expression,awaitPromise:true,returnByValue:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value};
 const sizes=[];
 for(const width of [1000,480]){
  await c("Emulation.setDeviceMetricsOverride",{width,height:780,deviceScaleFactor:1,mobile:false});await c("Page.navigate",{url:"data:text/html;base64,"+html.toString("base64")});
  let ready=false;for(let n=0;n<100;n++){try{ready=await expr("typeof RectOracle!=='undefined' && typeof frame==='number' && frame>2");if(ready)break}catch{}await delay(50)}assert(ready,"canvas fixture not ready");
  const g=await expr("(()=>{const p=c.getBoundingClientRect();return {left:p.left,top:p.top,width:p.width,height:p.height,viewport:innerWidth,scroll:document.documentElement.scrollWidth,heartbeat:frame}})()");assert(g.left+g.width<=g.viewport+1&&g.scroll<=g.viewport+1);
  const point=id=>({x:g.left+(30+((id-1)%4)*180+70)*g.width/760,y:g.top+(30+Math.floor((id-1)/4)*130+45)*g.height/430});
  const ev=(type,pt,button,buttons)=>c("Input.dispatchMouseEvent",{type,...pt,button,buttons,clickCount:1});
  const click=async id=>{const p=point(id);await ev("mouseMoved",p,"none",0);await ev("mousePressed",p,"left",1);await ev("mouseReleased",p,"left",0)};
  await click(1);await ev("mouseMoved",point(12),"none",0);await ev("mousePressed",point(12),"left",1);await ev("mouseMoved",point(9),"left",1);await ev("mouseReleased",point(9),"left",0);await click(5);
  const pre=await expr("({rows:rows.filter(r=>r.type==='pointerdown'||r.type==='pointerup'),outcomes:o.outcomes,clicks:o.clicks,dom:domClicks.length,frame,rowsTruncated})");const actual=await expr("({rows,events:o.events})");assert.deepEqual(pre.clicks,[1,5]);assert.deepEqual(pre.outcomes.map(r=>[r.kind,r.down,r.up,r.buttons]),[["stationary-release",1,1,0],["cross-target-release",12,9,0],["stationary-release",5,5,0]]);assert(pre.rows.every(r=>r.trusted));assert(!pre.rowsTruncated);
  const post=await expr("(()=>{const p=c.getBoundingClientRect();return [p.left,p.top,p.width,p.height]})()");assert.deepEqual(post,[g.left,g.top,g.width,g.height]);
  await expr("document.querySelector('#key-marker').focus()");for(const key of ["a","b"]){const code="Key"+key.toUpperCase(),k=key.toUpperCase().charCodeAt(0);await c("Input.dispatchKeyEvent",{type:"rawKeyDown",key,code,windowsVirtualKeyCode:k,nativeVirtualKeyCode:k});await c("Input.dispatchKeyEvent",{type:"keyUp",key,code,windowsVirtualKeyCode:k,nativeVirtualKeyCode:k})}
  const marker=await expr("new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(()=>ok({count:keyMarkers,frame,focus:document.activeElement.id}))))");assert.equal(marker.count,1);assert.equal(marker.focus,"key-marker");assert(marker.frame>g.heartbeat);
  const shots=[];
  for(let n=0;n<2;n++){await delay(180);const pix=await expr("new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(()=>ok({rect:[...ctx.getImageData(35,35,1,1).data],marker:[...ctx.getImageData(28,381,1,1).data],frame}))))");const shot=await c("Page.captureScreenshot",{format:"png",captureBeyondViewport:false});const name="generated-"+width+"-"+n+".png";fs.writeFileSync(name,Buffer.from(shot.data,"base64"));shots.push({name,...pix});}
  fs.writeFileSync("raw-"+width+".json",JSON.stringify({g,pre,actual,marker,shots},null,2));const visual=shots.every(x=>JSON.stringify(x.rect)===JSON.stringify([37,79,119,255])&&JSON.stringify(x.marker)===JSON.stringify([251,235,145,255]))&&shots[1].frame>shots[0].frame;
  sizes.push({width,geom:g,inputPassed:true,marker,shots,canvasPixelsPassed:visual});
 }
 const result={schema:1,edgeVersion:version,edgeSha:expected,sourceSha:sha(html),sizes,remote:false,scope:"isolated offline headless Edge canvas exact historical fixture; CDP generated events not physical or live iSS",pass:sizes.every(x=>x.canvasPixelsPassed)};
 fs.writeFileSync("browser-result.json",JSON.stringify(result,null,2));console.log(JSON.stringify(result));await call("Browser.close").catch(()=>{});
}finally{if(ws)ws.close();for(let n=0;n<25&&!closed;n++)await delay(100);if(!closed)child.kill();fs.writeFileSync("browser-stderr.log",stderr)}
