// SPDX-License-Identifier: AGPL-3.0-or-later
import {readFileSync} from "fs";
import assert from "node:assert/strict";
const html=readFileSync(process.argv[2],"utf8");
const variables = html.slice(html.indexOf("  let buttonMask = 0;"),html.indexOf("  function inWindowToCanvas"));
const snippet=html.slice(html.indexOf("  const dgrams = wt.datagrams;"),html.indexOf('  canvas.addEventListener("contextmenu"'));
assert(variables.includes("pointerEpoch") && snippet.includes("new ArrayBuffer(21)"));
function exercise(useDatagrams){
  const events=[], frames=[], callbacks=new Map();
  const canvas={addEventListener:(name,cb)=>callbacks.set(name,cb)};
  const wt={datagrams:useDatagrams?{writable:{getWriter(){return {write(frame){frames.push([...frame]);return Promise.resolve()}}}}}:null};
  const requestAnimationFrame=()=>{};
  const send=obj=>events.push(obj);
  const inWindowToCanvas=e=>e.xy;
  const srvLog=()=>{};
  const getRunner=new Function("wt","canvas","requestAnimationFrame","send","inWindowToCanvas","srvLog",
    "let transitionPaused=false,disconnected=false,inputGeneration=7;\n"+variables+snippet+"\nreturn {flushMove, pointer:()=>[buttonMask,pointerEpoch]};");
  const runner=getRunner(wt,canvas,requestAnimationFrame,send,inWindowToCanvas,srvLog);
  const ev=(button,xy)=>({button,xy,target:canvas,preventDefault(){}});
  callbacks.get("mousemove")(ev(0,[1,1]));runner.flushMove();
  callbacks.get("mousedown")(ev(0,[10,10]));
  callbacks.get("mousemove")(ev(0,[20,20]));runner.flushMove();
  callbacks.get("mousemove")(ev(0,[24,24])); // should not leak behind up
  callbacks.get("mouseup")(ev(0,[30,30]));runner.flushMove();
  callbacks.get("mouseup")(ev(0,[33,33])); // duplicate release refused
  callbacks.get("mousemove")(ev(0,[40,40]));runner.flushMove();
  const edges=events.filter(e=>e.edge);
  assert.deepEqual(edges,[{type:"mouse",edge:true,epoch:1,buttons:1,x:10,y:10},{type:"mouse",edge:true,epoch:2,buttons:0,x:30,y:30}]);
  const moves=useDatagrams?frames.map(bytes=>{const v=new DataView(Uint8Array.from(bytes).buffer);assert.equal(v.byteLength,21);assert.equal(v.getUint8(0),0x10);assert.equal(v.getUint32(1),7);return [v.getUint32(5),v.getUint32(9),v.getInt32(13),v.getInt32(17)]}):events.filter(e=>!e.edge).map(e=>[e.epoch,e.buttons,e.x,e.y]);
  assert.deepEqual(moves,[[0,0,1,1],[1,1,20,20],[2,0,40,40]]);
  assert.deepEqual(runner.pointer(),[0,2]);
  return {edges,moves,useDatagrams}
}
console.log(JSON.stringify({pass:true,actualSourceExtract:true,generatedOnly:true,results:[exercise(true),exercise(false)]}));
