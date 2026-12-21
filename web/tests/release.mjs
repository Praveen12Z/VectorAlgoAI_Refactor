import test from "node:test";
import assert from "node:assert/strict";
import {nextDashboard} from "../app/release.ts";

const old="111111111111",revision="222222222222";
const marker='<meta name="va-release" content="'+revision+'"/>';
async function check(t,version,html=marker,path="/"){
 const calls=[];
 t.mock.method(globalThis,"fetch",async(url,opts)=>{
  assert.equal(opts.cache,"no-store");
  assert.equal(opts.credentials,"omit");
  calls.push(url);
  return calls.length===1?Response.json({revision:version}):new Response(html);
 });
 const target=await nextDashboard(new URL(path,"https://app.vectoralgoai.com"),old,new AbortController().signal);
 return {target,calls};
}
test("login updates only to a matching same-origin build",async t=>{
 const {target,calls}=await check(t,revision,marker,"/?start=sandbox#resume");
 assert.equal(target.href,"https://app.vectoralgoai.com/?start=sandbox&__va_build="+revision+"#resume");
 assert.equal(calls[0].pathname,"/release.json");
 assert.equal(calls[1].search,"?__va_build="+revision);
});
for(const [name,v,html,path] of [
 ["current",old],["invalid","https://example.com/"],["partial deploy",revision,"old html"],
 ["already retried",revision,marker,"/?__va_build="+revision]
])test("ignore "+name,async t=>assert.equal((await check(t,v,html,path)).target,undefined));
