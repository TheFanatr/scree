'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),crypto=require('node:crypto');
const {chromium}=require(process.env.OWNED_PLAYWRIGHT);
const html=fs.readFileSync(process.argv[2], 'utf8');
const launched=async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.OWNED_CHROMIUM,chromiumSandbox:true,args:['--disable-background-networking','--no-proxy-server','--host-resolver-rules=MAP * ~NOTFOUND']});
 try {
  const context=await browser.newContext({viewport:{width:1000,height:750},deviceScaleFactor:1,offline:true,serviceWorkers:'block'});
  const page=await context.newPage(), errors=[];
  page.on('pageerror',e=>errors.push(String(e)));
  await page.addInitScript(()=>{
   const get=HTMLCanvasElement.prototype.getContext;
   HTMLCanvasElement.prototype.getContext=function(type,opts){return get.call(this,type,type==="2d"?{...opts,willReadFrequently:true}:opts)};
   const orig=CanvasRenderingContext2D.prototype.fillText;
   globalThis.fixturePaint={markers:[], heartbeat:0};
   CanvasRenderingContext2D.prototype.fillText=function(t,x,y,...rest){
    if (x===33 && y===390) fixturePaint.markers=[];
    if (x===33 && [390,400,410].includes(y)) fixturePaint.markers.push(t);
    if(x===30&&y===420)fixturePaint.heartbeat=+t.split(' ').at(-1);
    return orig.call(this,t,x,y,...rest);
   };
  });
  await page.goto('data:text/html;base64,'+Buffer.from(html).toString('base64'));
  await page.waitForFunction(()=>globalThis.fixturePaint?.markers.length>0,null,{timeout:5000});
  const read=()=>page.evaluate(()=>({markers:fixturePaint.markers.slice(),heartbeat:fixturePaint.heartbeat,pixels:Array.from(ctx.getImageData(27,380,701,33).data),derived:o.clicks.slice(),rows:rows.slice(-12),rectPixel:[...ctx.getImageData(35,35,1,1).data]}));
  const next=async(previous)=>{await page.waitForFunction(n=>fixturePaint.heartbeat>=n+2,previous.heartbeat,{timeout:2500});return read();};
  const hash=s=>crypto.createHash('sha256').update(Buffer.from(s.pixels)).digest('hex');
  const edge=(s,i,type,target,x,y)=>{
   const fields=s.markers[i].split(' | ');
   assert.match(fields[0],/^iss-[a-z0-9]+$/);
   assert.equal(fields[2],type);assert.equal(fields[3],String(target));
   assert.ok(Math.abs(Number(fields[4])-x)<1.1);assert.ok(Math.abs(Number(fields[5])-y)<1.1);assert.equal(fields[6],'trusted');
   return Number(fields[1]);
  };
  const box=await page.locator('canvas').boundingBox();
  assert.equal(box.width,760);assert.equal(box.height,430);
  const at=(x,y)=>page.mouse.move(box.x+x,box.y+y);
  await page.waitForFunction(()=>ctx.getImageData(35,35,1,1).data[3]===255,null,{timeout:2500}); const before=await read(); console.log(JSON.stringify({markers:before.markers, heartbeat:before.heartbeat, errors, pos:box, rect:before.rectPixel, digest:hash(before)}));assert.deepEqual(before.rectPixel,[37,79,119,255]);
  await at(70,60);await page.mouse.down();await page.mouse.up();
  await page.waitForFunction(()=>fixturePaint.markers.length===3,null,{timeout:2500}); const a=await next(before);
  assert.equal(a.markers.length,3);
  assert.deepEqual([edge(a,0,'pointerdown',1,70,60),edge(a,1,'pointerup',1,70,60),edge(a,2,'click',1,70,60)],[1,2,3]);
  assert.deepEqual(a.derived,[1]);assert.notEqual(hash(a),hash(before));
  await at(70,200);await page.mouse.down();await page.mouse.up();await at(70,330);
  await page.waitForFunction(()=>fixturePaint.markers.at(-1)?.includes(" | 6 | click | "),null,{timeout:2500}); const b=await next(a);
  assert.deepEqual([edge(b,0,'pointerdown',5,70,200),edge(b,1,'pointerup',5,70,200),edge(b,2,'click',5,70,200)],[4,5,6]);
  assert.deepEqual(b.derived,[1,5]);assert.notEqual(hash(a),hash(b));
  assert.equal(b.rows.at(-1).target,9);
  const idle=await next(b);assert.equal(hash(b),hash(idle));assert.deepEqual(b.markers,idle.markers);
  await at(620,330);await page.mouse.down();await at(70,330);await page.mouse.up();
  await page.waitForFunction(()=>fixturePaint.markers.some(x=>x.includes(" | 8 | pointerup | ")),null,{timeout:2500}); const drag=await next(idle);
  const active=drag.markers.filter(s=>s.includes(' | pointerdown | ')||s.includes(' | pointerup | '));
  assert.deepEqual([edge({markers:active},0,'pointerdown',12,620,330),edge({markers:active},1,'pointerup',9,70,330)],[7,8]);
  assert.deepEqual(drag.derived,[1,5]);assert.notEqual(hash(idle),hash(drag));assert.deepEqual(errors,[]);
  console.log(JSON.stringify({chromium:browser.version(), scenarios:3, canvasDigests:[before,a,b,idle,drag].map(hash), heartbeats:[before,a,b,idle,drag].map(x=>x.heartbeat), dragDomClick:drag.markers.some(x=>x.includes(' | click | ')),derived:drag.derived,errors}));
  await context.close();
 } finally {await browser.close();}
};
launched().catch(e=>{console.error(e);process.exitCode=1});
