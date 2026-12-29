import {readFileSync} from "node:fs";
const listeners=new Map();
class Element {
  children=[]; textContent=""; className=""; scrollTop=0; clientHeight=50;
  get childElementCount(){return this.children.length;}
  get firstElementChild(){return this.children[0];}
  get scrollHeight(){return this.children.length;}
  before(x){this.previous=x;}
  appendChild(e){e.parent=this;this.children.push(e);}
  replaceChildren(){this.children=[];}
  remove(){this.parent.children.splice(this.parent.children.indexOf(this),1);}
}
const log=new Element(),document={createElement:()=>new Element()};
const $=id=>{if(id!=="log")throw Error("unknown id");return log};
const es={addEventListener:(kind,fn)=>listeners.set(kind,fn)};
const source=readFileSync(new URL("./log-projection.js",import.meta.url),"utf8");
new Function("document","$","es",source)(document,$,es);
const send=(kind,data)=>listeners.get(kind)({data:JSON.stringify(data)});
let maxRows=0,maxChars=0;
for(let i=0;i<60000;i++){
 send("log","TEST "+i+" WARN "+"x".repeat(i%5===0?8100:250));
 if(i%100===0){
  const n=log.childElementCount,c=log.children.reduce((sum,x)=>sum+x.textContent.length,0);
  if(n>600||c>256*1024)throw Error("retention budget");
  maxRows=Math.max(maxRows,n);maxChars=Math.max(maxChars,c);
 }
}
if(!log.previous.textContent.includes("older display lines omitted")||!log.children.at(-1).textContent.includes("59999"))throw Error("latest or notice");
send("diagnostics_gap",{omitted:72});
if(!log.previous.textContent.includes("72 delivery events omitted"))throw Error("gap notice");
send("open",null);if(log.childElementCount!==0||log.previous.textContent.includes("older display lines"))throw Error("reconnect reset");
for(let i=0;i<1000;i++)send("log","backlog "+i);
if(log.childElementCount!==600||!log.children[0].textContent.includes("400"))throw Error("backlog bounded");
console.log(JSON.stringify({pass:true,generatedOnly:true,events:61000,maxRows,maxChars,reconnectReset:true,deliveryGapVisible:true,finalRows:log.childElementCount}));