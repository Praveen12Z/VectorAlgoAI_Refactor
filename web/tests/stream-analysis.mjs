import test from 'node:test';
import assert from 'node:assert/strict';
import {analyzeFeed,updateTick} from '../app/stream-analysis.ts';
const input=Array.from({length:350},(_,i)=>[1700000000+i*300,99,101,100,100,1]);
input[345]=[input[345][0],99,106,100,105,1];
test('Exchange order, confirmed demand, first touch and provisional candle',()=>{
 const rows=analyzeFeed(input.slice().reverse(),'standard');
 assert.ok(rows[345].events.includes('demand formed'));
 assert.deepEqual(rows[346].zones.demand,[99,101]);
 assert.ok(rows[346].events.includes('demand touch'));
 assert.equal(rows[347].zones.demand,undefined);
 assert.deepEqual(rows.at(-1).events,[]);
 assert.ok(rows.at(-1).forming);
});
test('Ticks cannot rewrite closed bars or roll a candle without confirmation',()=>{
 const rows=analyzeFeed(input,'strict'),ms=input.at(-1)[0]*1000;
 const next=updateTick(rows,ms+100,104,300);
 assert.deepEqual(next.at(-1).ohlc,[100,104,99,104]);
 assert.equal(next.at(-2),rows.at(-2));
 assert.deepEqual(next.at(-1).events,[]);
 for(const t of [ms-1,ms+300000,NaN])assert.equal(updateTick(rows,t,110,300),rows);
});
test('Reject duplicate timestamps and invalid prices',()=>{
 assert.throws(()=>analyzeFeed([...input,input[1]],'early'));
 assert.throws(()=>analyzeFeed([...input,[1900000000,1,2,3,4]],'standard'));
});
