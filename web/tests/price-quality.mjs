import test from "node:test";
import assert from "node:assert/strict";
import {inspect,compare,csvBars} from "../app/price-quality.ts";
const stamp=i=>new Date(Date.UTC(2026,0,1,0,i)).toISOString();
const bar=i=>[stamp(i),100,101,99,100];
test("UTC rollover and causal highs",()=>{
 const data=[bar(0),[stamp(1),100,103,98,100],["2026-01-02T01:00:00+01:00",100,101,99,100]];
 assert.deepEqual(inspect(data,[102,97]).map(x=>[x.high,x.low]),[[102,97],[103,97],[101,99]]);
});
test("trailing median, gaps and malformed bars",()=>{
 const data=Array.from({length:20},(_,i)=>bar(i));
 data.push([stamp(20),100,115,99,100],[stamp(21),120,121,119,120],[stamp(22),120,120,120,120],[stamp(23),100,90,90,100]);
 assert.deepEqual(inspect(data).slice(20).map(x=>x.warning),["Extreme range","Large opening gap","Flat candle","Invalid OHLC or time"]);
});
test("align OHLC by exact instant, never nearest",()=>{
 const ref=csvBars("timestamp,open,high,low,close\n2026-01-01T01:00:00+01:00,100,102,99,100","MNQ","5m");
 const result=compare([bar(0),bar(1)],ref,5);
 assert.equal(result.matched,1);assert.equal(result.different,1);assert.equal(result.field,"high");
 assert.equal(compare([bar(0)],ref,100).different,0);
 assert.equal(compare([bar(1)],ref,0).matched,0);
});
test("reject duplicates and mismatched market",()=>{
 const head="timestamp,open,high,low,close,market,timeframe\n",line=bar(0).join(",")+",MNQ,5m";
 for(const input of [line+"\n"+line,line.replace("MNQ","NQ"),line.replace("5m","1h")])
 assert.throws(()=>csvBars(head+input,"MNQ","5m"));
});
