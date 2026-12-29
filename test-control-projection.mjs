// SPDX-License-Identifier: AGPL-3.0-or-later
import assert from "node:assert/strict";
const html=await Bun.file(process.argv[2]).text();
const src=html.slice(html.indexOf("class ControlWriteEvidence"),html.indexOf("const controlWrite = new ControlWriteEvidence()"));
const C=new Function(src+"\nreturn ControlWriteEvidence;")();
const a=new C(); a.observe({generation:0,state:"locally written"});assert.equal(a.warning(),"");assert.match(a.describe(),/remote delivery not verified/);
a.observe({generation:0,state:"write failed"});assert.match(a.warning(),/reconnect/);
a.observe({generation:0,state:"locally written"});assert.match(a.warning(),/reconnect/);
a.observe({generation:1,state:"unavailable"});assert.match(a.warning(),/reconnect/);
a.observe({generation:1,state:"closed"});assert.match(a.warning(),/reconnect/);
a.observe({generation:1,state:"not observed"});assert.equal(a.warning(),"");
a.observe({generation:0,state:"write fenced"});assert.equal(a.warning(),"");
a.observe({generation:1,state:"write fenced"});assert.match(a.warning(),/reconnect/);
assert(html.includes('Control send: ')&&html.includes('controlWrite.warning() + " · "'));
console.log(JSON.stringify({pass:true,actualSourceExtract:true,checks:8,generatedOnly:true,noRemote:true}));
